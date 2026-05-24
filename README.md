# Aibys Research Summarizer

<img width="1920" height="1080" alt="Screenshot (1100)" src="https://github.com/user-attachments/assets/b3ae3e02-9d64-4225-885a-19dc6390786f" />
<img width="1920" height="1080" alt="Screenshot (1101)" src="https://github.com/user-attachments/assets/4e50202e-6164-4726-84fa-b609cde5a531" />



AI-powered research paper summarizer. Upload academic papers, arXiv preprints, conference papers, thesis excerpts, technical reports, or TXT research notes, then get plain-language summaries, problem and method breakdowns, key results, contribution lists, limitations, future work, section summaries, follow-up reading questions, and exportable research reports.

Part of the Aibys Document Intelligence series.

This tool generates AI-assisted summaries. Always verify important claims against the original paper before citing or relying on them.

## Features

- Upload multiple PDF or TXT files in one batch
- PDF text extraction with PyMuPDF
- TXT document reading
- AI summarizes research documents with Ollama
- Plain-language summary for each paper
- Problem statement, method or approach, and key result extraction
- Dataset or experiment detail sections
- Key contributions list
- Limitations and future work
- "So what?" explanation for practical meaning
- Section-by-section summaries
- Important term glossary
- Suggested follow-up questions for deeper reading
- Structured result view with saved summary history
- Raw JSON output for each record
- Persistent local storage using plain files, no SQL database
- CSV is appended to the same `data/summaries.csv` file across sessions and days
- Markdown report is generated for each summarized document
- Download saved CSV, JSON history, or individual Markdown reports from the UI
- Runs locally with Ollama
- Responsive UI with no frontend build step

## How It Works

1. Upload one or many research PDFs or TXT files.
2. FastAPI validates each file and stores the original upload in `uploads/`.
3. PDF files are extracted into text with PyMuPDF.
4. TXT files are read directly.
5. Extracted text is sent to Ollama with a structured research summarization prompt.
6. Full summary records are saved into `data/summaries.json`.
7. Flattened summary rows are appended into `data/summaries.csv`.
8. A readable Markdown report is saved into `reports/`.
9. The UI renders latest batch results and saved history.

## Quick Start

### Prerequisites

- Python 3.10+
- Ollama running locally
- An Ollama text model, for example:

```bash
ollama pull gemma4:31b-cloud
```

### Install & Run

```bash
git clone https://github.com/Arlchoose-code/aibys-research-summarizer.git
cd aibys-research-summarizer
pip install -r requirements.txt
uvicorn main:app --reload
```

Open:

```text
http://localhost:8000
```

## Configuration

The default settings are configured in `main.py`:

```python
OLLAMA_URL = "http://localhost:11434"
OLLAMA_MODEL = "gemma4:31b-cloud"
MAX_CHARS = 32000
```

You can override the Ollama host and model with environment variables:

```bash
OLLAMA_URL=http://localhost:11434 OLLAMA_MODEL=llama3.1 uvicorn main:app --reload
```

On PowerShell:

```powershell
$env:OLLAMA_URL="http://localhost:11434"
$env:OLLAMA_MODEL="llama3.1"
uvicorn main:app --reload
```

## Local Data Files

The app creates these files and folders automatically:

| Path | Purpose |
| --- | --- |
| `uploads/` | Original uploaded files |
| `data/summaries.json` | Full structured summary history |
| `data/summaries.csv` | Append-only CSV export for spreadsheet use |
| `reports/` | Individual Markdown reports |

This project intentionally uses JSON, CSV, and Markdown files instead of SQL so it stays simple and portable.

## API

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/` | Web UI |
| `GET` | `/api/history` | Return saved JSON summary records |
| `POST` | `/api/summarize` | Summarize one or more files using multipart field `files` |
| `POST` | `/api/analyze` | Alias for `/api/summarize` |
| `GET` | `/api/export/json` | Download saved JSON history |
| `GET` | `/api/export/csv` | Download combined CSV report |
| `GET` | `/api/reports/{filename}` | Download an individual Markdown report |

## Tech Stack

- Backend: FastAPI + Python
- AI: Ollama
- PDF Processing: PyMuPDF
- Storage: JSON + CSV + Markdown files
- Frontend: Vanilla HTML/CSS/JS

## Summarized Fields

| Category | Fields |
| --- | --- |
| Document Info | Document type, title, source file, created date |
| Metadata | Authors, year, venue, research field |
| Summary | Plain-language summary, problem, why it matters |
| Method | Method or approach, datasets or materials, experiments |
| Results | Key results and important claims |
| Contributions | Main contributions and novelty |
| Limitations | Stated or inferred limitations and future work |
| Reading Aid | Section summaries, important terms, follow-up questions |
| Export | Raw JSON, CSV row, Markdown report |

## Research Positioning

Aibys Research Summarizer is a first-pass research assistant, not a replacement for reading the original paper.

It is meant to help users understand papers faster, extract the main ideas, and decide what to read deeply next. Important claims, numbers, citations, and conclusions should always be checked against the original document before being cited or used in research decisions.

## Aibys Document Intelligence Series

| Repo | Description |
| --- | --- |
| Aibys Invoice Extractor | Extract invoice and receipt data |
| Aibys Legal Analyzer | Highlight risky clauses in contracts |
| Aibys Medical Explainer | Explain medical reports in plain language |
| Aibys Research Summarizer | Summarize academic papers |

## Author

Syahril Haryono - github.com/Arlchoose-code

## License

MIT License
