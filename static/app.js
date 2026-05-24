const state = {
  history: [],
  latest: [],
  loadingMessages: [
    "Extracting paper text...",
    "Reading methods and results...",
    "Generating structured summary...",
    "Saving Markdown, JSON, and CSV outputs..."
  ],
  loadingTimer: null,
  loadingIndex: 0
};

const els = {
  form: document.querySelector("#uploadForm"),
  fileInput: document.querySelector("#fileInput"),
  dropzone: document.querySelector("#dropzone"),
  fileCount: document.querySelector("#fileCount"),
  fileList: document.querySelector("#fileList"),
  button: document.querySelector("#summarizeButton"),
  loading: document.querySelector("#loadingState"),
  loadingText: document.querySelector("#loadingText"),
  loadingTitle: document.querySelector("#loadingTitle"),
  loadingSteps: document.querySelectorAll(".loading-steps li"),
  error: document.querySelector("#errorBox"),
  success: document.querySelector("#successBox"),
  latest: document.querySelector("#latestResults"),
  history: document.querySelector("#historyList"),
  historyCount: document.querySelector("#historyCount"),
  total: document.querySelector("#metricTotal"),
  fields: document.querySelector("#metricFields"),
  latestMetric: document.querySelector("#metricLatest"),
  template: document.querySelector("#summaryCardTemplate")
};

document.addEventListener("DOMContentLoaded", loadHistory);
els.fileInput.addEventListener("change", updateFileDisplay);
els.form.addEventListener("submit", summarizeFiles);

["dragenter", "dragover"].forEach((eventName) => {
  els.dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    els.dropzone.classList.add("dragover");
  });
});

["dragleave", "drop"].forEach((eventName) => {
  els.dropzone.addEventListener(eventName, () => els.dropzone.classList.remove("dragover"));
});

els.dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  els.fileInput.files = event.dataTransfer.files;
  updateFileDisplay();
});

async function loadHistory() {
  try {
    const response = await fetch("/api/history");
    const data = await response.json();
    state.history = data.summaries || [];
    renderHistory();
    renderMetrics();
  } catch (error) {
    showError("Could not load saved history.");
  }
}

async function summarizeFiles(event) {
  event.preventDefault();
  const files = Array.from(els.fileInput.files || []);
  if (!files.length) {
    showError("Choose at least one PDF or TXT file.");
    return;
  }

  const formData = new FormData();
  files.forEach((file) => formData.append("files", file));
  clearNotices();
  setLoading(true, files.length);

  try {
    const response = await fetch("/api/summarize", { method: "POST", body: formData });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(formatApiError(data.detail));
    }

    state.latest = data.results || [];
    state.history = data.history || state.latest.concat(state.history);
    renderCards(state.latest, els.latest);
    renderHistory();
    renderMetrics();
    showSuccess(`Saved ${state.latest.length} research summar${state.latest.length === 1 ? "y" : "ies"}.`);

    if (data.errors && data.errors.length) {
      showError(data.errors.map((item) => `${item.file}: ${item.message}`).join("\n"));
    }
  } catch (error) {
    showError(error.message || "Summarization failed.");
  } finally {
    setLoading(false);
  }
}

function updateFileDisplay() {
  const files = Array.from(els.fileInput.files || []);
  els.fileCount.textContent = files.length ? `${files.length} file${files.length === 1 ? "" : "s"} selected` : "No files selected";
  els.fileList.innerHTML = "";
  files.forEach((file) => {
    const row = document.createElement("div");
    row.className = "file-row";
    row.innerHTML = `
      <span class="file-name">${escapeHtml(file.name)}</span>
      <span class="file-size">${formatBytes(file.size)}</span>
    `;
    els.fileList.appendChild(row);
  });
}

function renderMetrics() {
  const total = state.history.length;
  const fields = new Set(state.history.map((item) => item.field).filter(Boolean));
  const latest = [...state.history].sort((a, b) => new Date(b.created_at) - new Date(a.created_at))[0];

  els.total.textContent = total;
  els.fields.textContent = fields.size;
  els.latestMetric.textContent = latest ? formatShortDate(latest.created_at) : "None";
}

function renderHistory() {
  els.history.innerHTML = "";
  els.historyCount.textContent = `${state.history.length} record${state.history.length === 1 ? "" : "s"}`;

  if (!state.history.length) {
    els.history.innerHTML = '<div class="empty-state">No saved summaries yet.</div>';
    return;
  }

  [...state.history].reverse().forEach((record) => {
    const item = document.createElement("button");
    item.className = "history-item";
    item.type = "button";
    item.innerHTML = `
      <strong>${escapeHtml(record.title || record.source_file)}</strong>
      <span>${escapeHtml(authorLine(record))} - ${escapeHtml(record.year || "n.d.")} - ${formatDate(record.created_at)}</span>
      <small>${escapeHtml(record.field || "Unspecified field")}</small>
    `;
    item.addEventListener("click", () => {
      state.latest = [record];
      renderCards(state.latest, els.latest);
      els.latest.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    els.history.appendChild(item);
  });
}

function renderCards(records, container) {
  container.classList.remove("empty-state");
  container.innerHTML = "";

  if (!records.length) {
    container.classList.add("empty-state");
    container.textContent = "Upload papers to generate structured research summaries.";
    return;
  }

  records.forEach((record) => container.appendChild(buildCard(record)));
}

function buildCard(record) {
  const node = els.template.content.firstElementChild.cloneNode(true);
  const summary = record.summary || {};

  node.querySelector(".record-type").textContent = `${summary.document_type || record.document_type || "Research paper"} - ${summary.field || record.field || "Unspecified"}`;
  node.querySelector("h3").textContent = record.title || summary.title || record.source_file;
  node.querySelector(".record-meta").textContent = `${authorLine(record)} - ${summary.venue || "Venue unknown"} - ${summary.year || "n.d."} - ${formatDate(record.created_at)}`;
  node.querySelector(".plain-summary").textContent = summary.plain_language_summary || "No plain-language summary returned.";

  setText(node, ".problem", summary.problem);
  setText(node, ".method", summary.method);
  setText(node, ".key-result", first(summary.key_results));
  setText(node, ".so-what", summary.so_what || summary.why_it_matters);

  renderListSection(node.querySelector(".contributions"), "Contributions", summary.contributions);
  renderListSection(node.querySelector(".datasets"), "Datasets / Materials", summary.datasets_or_materials);
  renderListSection(node.querySelector(".experiments"), "Experiments", summary.experiments);
  renderListSection(node.querySelector(".limitations"), "Limitations", summary.limitations);
  renderListSection(node.querySelector(".future-work"), "Future Work", summary.future_work);
  renderListSection(node.querySelector(".follow-ups"), "Follow-Up Reading", summary.follow_up_questions);
  renderSectionSummaries(node.querySelector(".section-summaries"), summary.section_summaries);
  renderTerms(node.querySelector(".terms"), summary.important_terms);
  renderCitationNotes(node.querySelector(".citation-notes"), summary.citation_notes);

  const reportLink = node.querySelector(".report-link");
  reportLink.href = `/api/reports/${encodeURIComponent(record.report_file)}`;
  reportLink.setAttribute("download", record.report_file || "aibys-research-summary.md");

  const raw = node.querySelector(".raw-json");
  const rawToggle = node.querySelector(".raw-toggle");
  raw.textContent = JSON.stringify(record, null, 2);
  rawToggle.addEventListener("click", () => {
    const isHidden = raw.classList.toggle("hidden");
    rawToggle.textContent = isHidden ? "Raw JSON" : "Hide JSON";
  });

  return node;
}

function renderListSection(container, title, items) {
  container.innerHTML = `<h4>${escapeHtml(title)}</h4>${listHtml(items)}`;
}

function renderSectionSummaries(container, sections) {
  container.innerHTML = "<h4>Section-by-Section Summary</h4>";
  const list = document.createElement("div");
  list.className = "section-list";
  const values = Array.isArray(sections) && sections.length ? sections : [{ section: "No sections identified", summary: "" }];
  values.forEach((section) => {
    const item = document.createElement("div");
    item.className = "section-item";
    item.innerHTML = `
      <strong>${escapeHtml(section.section || "Untitled section")}</strong>
      <span>${escapeHtml(section.summary || "No summary returned.")}</span>
    `;
    list.appendChild(item);
  });
  container.appendChild(list);
}

function renderTerms(container, terms) {
  container.innerHTML = "<h4>Important Terms</h4>";
  const list = document.createElement("div");
  list.className = "term-list";
  const values = Array.isArray(terms) && terms.length ? terms : [{ term: "None identified", meaning: "" }];
  values.forEach((term) => {
    const item = document.createElement("div");
    item.className = "term";
    item.innerHTML = `
      <strong>${escapeHtml(term.term || "Term")}</strong>
      <span>${escapeHtml(term.meaning || "")}</span>
    `;
    list.appendChild(item);
  });
  container.appendChild(list);
}

function renderCitationNotes(container, notes) {
  container.innerHTML = `
    <h4>Citation Notes</h4>
    <p>${escapeHtml(notes || "Verify important claims against the original paper before citing.")}</p>
  `;
}

function listHtml(items) {
  const values = Array.isArray(items) && items.length ? items : ["None identified"];
  return `<ul>${values.map((item) => `<li>${escapeHtml(formatValue(item))}</li>`).join("")}</ul>`;
}

function setLoading(isLoading, fileCount = 0) {
  els.button.disabled = isLoading;
  els.fileInput.disabled = isLoading;
  els.loading.classList.toggle("hidden", !isLoading);

  if (isLoading) {
    state.loadingIndex = 0;
    updateLoadingMessage(fileCount);
    state.loadingTimer = setInterval(() => {
      state.loadingIndex = (state.loadingIndex + 1) % state.loadingMessages.length;
      updateLoadingMessage(fileCount);
    }, 1800);
  } else {
    clearInterval(state.loadingTimer);
  }
}

function updateLoadingMessage(fileCount) {
  els.loadingTitle.textContent = `Processing ${fileCount} file${fileCount === 1 ? "" : "s"}`;
  els.loadingText.textContent = state.loadingMessages[state.loadingIndex];
  els.loadingSteps.forEach((step, index) => {
    step.classList.toggle("active", index === state.loadingIndex);
  });
}

function showError(message) {
  els.error.textContent = message;
  els.error.classList.remove("hidden");
}

function showSuccess(message) {
  els.success.textContent = message;
  els.success.classList.remove("hidden");
}

function clearNotices() {
  els.error.classList.add("hidden");
  els.success.classList.add("hidden");
  els.error.textContent = "";
  els.success.textContent = "";
}

function formatApiError(detail) {
  if (typeof detail === "string") return detail;
  if (detail && detail.message) {
    const errors = (detail.errors || []).map((item) => `${item.file}: ${item.message}`).join("\n");
    return errors ? `${detail.message}\n${errors}` : detail.message;
  }
  return "Summarization failed.";
}

function setText(node, selector, value) {
  node.querySelector(selector).textContent = value || "Not identified.";
}

function first(items) {
  return Array.isArray(items) && items.length ? items[0] : "";
}

function authorLine(record) {
  const authors = record.authors || (record.summary && record.summary.authors) || [];
  if (!authors.length) return "Authors unknown";
  if (authors.length <= 3) return authors.join(", ");
  return `${authors.slice(0, 3).join(", ")} +${authors.length - 3}`;
}

function formatDate(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

function formatShortDate(value) {
  if (!value) return "None";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date(value));
}

function formatBytes(bytes) {
  if (!bytes) return "0 KB";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** index;
  return `${value.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

function formatValue(value) {
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
