import csv
import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import fitz
import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles


BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
DATA_DIR = BASE_DIR / "data"
REPORT_DIR = BASE_DIR / "reports"
SUMMARIES_JSON = DATA_DIR / "summaries.json"
SUMMARIES_CSV = DATA_DIR / "summaries.csv"

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma4:31b-cloud")
MAX_CHARS = int(os.getenv("MAX_ANALYSIS_CHARS", "32000"))

CSV_FIELDS = [
    "id",
    "created_at",
    "source_file",
    "stored_file",
    "report_file",
    "document_type",
    "title",
    "authors",
    "year",
    "venue",
    "field",
    "problem",
    "method",
    "key_result",
    "limitation_count",
]

app = FastAPI(title="Aibys Research Summarizer")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


def ensure_storage() -> None:
    for directory in [UPLOAD_DIR, DATA_DIR, REPORT_DIR]:
        directory.mkdir(parents=True, exist_ok=True)
    if not SUMMARIES_JSON.exists():
        SUMMARIES_JSON.write_text("[]\n", encoding="utf-8")
    if not SUMMARIES_CSV.exists():
        with SUMMARIES_CSV.open("w", newline="", encoding="utf-8") as handle:
            csv.DictWriter(handle, fieldnames=CSV_FIELDS).writeheader()


@app.on_event("startup")
def on_startup() -> None:
    ensure_storage()


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html = (BASE_DIR / "templates" / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(html)


@app.get("/api/history")
def get_history() -> dict[str, Any]:
    return {"summaries": load_history()}


@app.post("/api/summarize")
async def summarize(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one PDF or TXT file.")

    ensure_storage()
    results = []
    errors = []

    for upload in files:
        try:
            record = await process_upload(upload)
            append_record(record)
            results.append(record)
        except Exception as exc:
            errors.append({"file": upload.filename, "message": str(exc)})

    if not results and errors:
        raise HTTPException(status_code=502, detail={"message": "Summarization failed.", "errors": errors})

    return {"results": results, "errors": errors, "history": load_history()}


@app.post("/api/analyze")
async def analyze_alias(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    return await summarize(files)


@app.get("/api/export/json")
def export_json() -> FileResponse:
    ensure_storage()
    return FileResponse(
        SUMMARIES_JSON,
        media_type="application/json",
        filename="aibys-research-summaries.json",
    )


@app.get("/api/export/csv")
def export_csv() -> FileResponse:
    ensure_storage()
    return FileResponse(
        SUMMARIES_CSV,
        media_type="text/csv",
        filename="aibys-research-summaries.csv",
    )


@app.get("/api/reports/{filename}")
def download_report(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    report_path = REPORT_DIR / safe_name
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="Report not found.")
    return FileResponse(report_path, media_type="text/markdown", filename=safe_name)


async def process_upload(upload: UploadFile) -> dict[str, Any]:
    source_name = upload.filename or "paper"
    suffix = Path(source_name).suffix.lower()
    if suffix not in {".pdf", ".txt"}:
        raise ValueError("Only PDF and TXT files are supported.")

    summary_id = uuid.uuid4().hex[:12]
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    stored_name = f"{timestamp}_{slugify(Path(source_name).stem)}_{summary_id}{suffix}"
    stored_path = UPLOAD_DIR / stored_name

    with stored_path.open("wb") as handle:
        shutil.copyfileobj(upload.file, handle)

    extracted_text = extract_text(stored_path)
    if not extracted_text.strip():
        raise ValueError("No readable text was found in this file.")

    raw_summary = await summarize_with_ollama(extracted_text[:MAX_CHARS], source_name)
    summary = normalize_summary(raw_summary)

    created_at = datetime.now(timezone.utc).isoformat()
    report_name = f"{timestamp}_research-summary_{summary_id}.md"
    report_path = REPORT_DIR / report_name

    record = {
        "id": summary_id,
        "source_file": source_name,
        "stored_file": stored_name,
        "report_file": report_name,
        "created_at": created_at,
        "document_type": summary["document_type"],
        "title": summary["title"],
        "authors": summary["authors"],
        "year": summary["year"],
        "field": summary["field"],
        "problem": summary["problem"],
        "method": summary["method"],
        "key_result": first_text(summary["key_results"]),
        "limitation_count": len(summary["limitations"]),
        "summary": summary,
    }
    report_path.write_text(render_markdown_report(record), encoding="utf-8")
    return record


def extract_text(path: Path) -> str:
    if path.suffix.lower() == ".txt":
        raw = path.read_bytes()
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("latin-1", errors="replace")

    pages = []
    with fitz.open(path) as document:
        for page in document:
            pages.append(page.get_text("text"))
    return "\n\n".join(pages)


async def summarize_with_ollama(document_text: str, source_name: str) -> dict[str, Any]:
    prompt = build_prompt(document_text, source_name)
    content = await generate_with_ollama(prompt)
    try:
        return parse_json_response(content)
    except ValueError:
        repair_prompt = build_json_repair_prompt(content)
        repaired_content = await generate_with_ollama(repair_prompt)
        try:
            return parse_json_response(repaired_content)
        except ValueError as exc:
            raise RuntimeError("Ollama returned invalid JSON after a repair attempt.") from exc


async def generate_with_ollama(prompt: str) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
    }
    try:
        async with httpx.AsyncClient(timeout=300) as client:
            response = await client.post(f"{OLLAMA_URL}/api/generate", json=payload)
            response.raise_for_status()
    except httpx.ConnectError as exc:
        raise RuntimeError("Ollama is offline. Start Ollama and make sure the model is available.") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Ollama request failed: {exc}") from exc

    body = response.json()
    return str(body.get("response", ""))


def build_prompt(document_text: str, source_name: str) -> str:
    return f"""
You are a first-pass research assistant for students, researchers, engineers, and R&D teams.
Return one valid JSON object and nothing else. Do not wrap it in markdown.
Use double quotes for all strings. Do not add comments or trailing commas.
Summarize the uploaded research document in clear human language while preserving scientific structure.

Match this schema exactly:
{{
  "document_type": "research_paper",
  "title": "",
  "authors": [],
  "year": "",
  "venue": "",
  "field": "",
  "plain_language_summary": "",
  "problem": "",
  "why_it_matters": "",
  "method": "",
  "datasets_or_materials": [],
  "experiments": [],
  "key_results": [],
  "contributions": [],
  "limitations": [],
  "future_work": [],
  "section_summaries": [
    {{"section": "", "summary": ""}}
  ],
  "important_terms": [
    {{"term": "", "meaning": ""}}
  ],
  "so_what": "",
  "follow_up_questions": [],
  "citation_notes": ""
}}

If metadata is not visible, use empty strings or empty arrays. Keep claims cautious and tied to the paper.
Add citation_notes reminding the user to verify important claims against the original before citing.

Source file: {source_name}

Document text:
{document_text}
""".strip()


def build_json_repair_prompt(content: str) -> str:
    return f"""
Convert the following model output into one valid JSON object only.
Do not add markdown, explanations, comments, or trailing commas.
Preserve the intended research summary. If a field is missing, fill it with a safe empty value.

Required top-level keys:
document_type, title, authors, year, venue, field, plain_language_summary, problem,
why_it_matters, method, datasets_or_materials, experiments, key_results, contributions,
limitations, future_work, section_summaries, important_terms, so_what, follow_up_questions,
citation_notes.

Model output to repair:
{content[:20000]}
""".strip()


def parse_json_response(content: str) -> dict[str, Any]:
    cleaned = strip_code_fence(content).strip()
    candidates = [cleaned]
    extracted = extract_first_json_object(cleaned)
    if extracted and extracted != cleaned:
        candidates.append(extracted)

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("No valid JSON object found in Ollama response.")


def strip_code_fence(content: str) -> str:
    fenced = re.match(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", content, re.DOTALL | re.IGNORECASE)
    return fenced.group(1) if fenced else content


def extract_first_json_object(content: str) -> str | None:
    decoder = json.JSONDecoder()
    for index, char in enumerate(content):
        if char != "{":
            continue
        try:
            _, end = decoder.raw_decode(content[index:])
            return content[index : index + end]
        except json.JSONDecodeError:
            continue
    return None


def normalize_summary(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "document_type": text(raw.get("document_type"), "research_paper"),
        "title": text(raw.get("title"), "Untitled research document"),
        "authors": string_list(raw.get("authors")),
        "year": text(raw.get("year")),
        "venue": text(raw.get("venue")),
        "field": text(raw.get("field"), "Unspecified"),
        "plain_language_summary": text(raw.get("plain_language_summary")),
        "problem": text(raw.get("problem")),
        "why_it_matters": text(raw.get("why_it_matters")),
        "method": text(raw.get("method")),
        "datasets_or_materials": string_list(raw.get("datasets_or_materials")),
        "experiments": string_list(raw.get("experiments")),
        "key_results": string_list(raw.get("key_results")),
        "contributions": string_list(raw.get("contributions")),
        "limitations": string_list(raw.get("limitations")),
        "future_work": string_list(raw.get("future_work")),
        "section_summaries": dict_list(raw.get("section_summaries")),
        "important_terms": dict_list(raw.get("important_terms")),
        "so_what": text(raw.get("so_what")),
        "follow_up_questions": string_list(raw.get("follow_up_questions")),
        "citation_notes": text(
            raw.get("citation_notes"),
            "This is an AI-assisted first pass. Verify important claims against the original paper before citing.",
        ),
    }


def append_record(record: dict[str, Any]) -> None:
    history = load_history()
    history.append(record)
    SUMMARIES_JSON.write_text(json.dumps(history, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    row = {field: record.get(field, "") for field in CSV_FIELDS}
    row["authors"] = "; ".join(record.get("authors", []))
    with SUMMARIES_CSV.open("a", newline="", encoding="utf-8") as handle:
        csv.DictWriter(handle, fieldnames=CSV_FIELDS).writerow(row)


def load_history() -> list[dict[str, Any]]:
    ensure_storage()
    try:
        data = json.loads(SUMMARIES_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def render_markdown_report(record: dict[str, Any]) -> str:
    summary = record["summary"]
    lines = [
        f"# {summary['title']}",
        "",
        f"- Source file: {record['source_file']}",
        f"- Created at: {record['created_at']}",
        f"- Document type: {summary['document_type']}",
        f"- Authors: {', '.join(summary['authors']) or 'Not identified'}",
        f"- Year: {summary['year'] or 'Not identified'}",
        f"- Venue: {summary['venue'] or 'Not identified'}",
        f"- Field: {summary['field']}",
        "",
        "> This tool generates AI-assisted summaries. Always verify important claims against the original paper before citing or relying on them.",
        "",
        "## Plain-Language Summary",
        "",
        summary["plain_language_summary"] or "Not identified.",
        "",
        "## Problem",
        "",
        summary["problem"] or "Not identified.",
        "",
        "## Method / Approach",
        "",
        summary["method"] or "Not identified.",
        "",
        "## Key Results",
        "",
    ]
    lines.extend(format_list(summary["key_results"]))
    lines.extend(["", "## Contributions", ""])
    lines.extend(format_list(summary["contributions"]))
    lines.extend(["", "## Datasets or Materials", ""])
    lines.extend(format_list(summary["datasets_or_materials"]))
    lines.extend(["", "## Experiments", ""])
    lines.extend(format_list(summary["experiments"]))
    lines.extend(["", "## Limitations", ""])
    lines.extend(format_list(summary["limitations"]))
    lines.extend(["", "## Future Work", ""])
    lines.extend(format_list(summary["future_work"]))
    lines.extend(["", "## So What?", "", summary["so_what"] or "Not identified.", ""])
    lines.extend(["## Section-by-Section Summary", ""])
    for section in summary["section_summaries"]:
        lines.extend([f"### {section.get('section', 'Untitled section')}", "", str(section.get("summary", "")), ""])
    lines.extend(["## Follow-Up Questions", ""])
    lines.extend(format_list(summary["follow_up_questions"]))
    lines.extend(["", "## Citation Notes", "", summary["citation_notes"]])
    return "\n".join(lines).strip() + "\n"


def format_list(items: Any) -> list[str]:
    values = items if isinstance(items, list) else []
    if not values:
        return ["- None identified"]
    return [f"- {item}" if not isinstance(item, dict) else f"- {json.dumps(item, ensure_ascii=True)}" for item in values]


def text(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned if cleaned else fallback
    return str(value)


def string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [text(item) if not isinstance(item, dict) else json.dumps(item, ensure_ascii=True) for item in value if text(item)]


def dict_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def first_text(items: list[str]) -> str:
    return items[0] if items else ""


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-").lower()
    return cleaned[:60] or "paper"
