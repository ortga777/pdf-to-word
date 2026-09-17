const fileInput = document.getElementById("fileInput");
const chooseBtn = document.getElementById("chooseBtn");
const dropzone = document.getElementById("dropzone");
const statusBox = document.getElementById("status");
const progressTrack = document.querySelector(".progress-track");
const progressBar = document.getElementById("progressBar");
const progressText = document.getElementById("progressText");
const progressValue = document.getElementById("progressValue");
const progressSubtext = document.getElementById("progressSubtext");
const fileList = document.getElementById("fileList");
const queueCount = document.getElementById("queueCount");
const convertBtn = document.getElementById("convertBtn");
const clearBtn = document.getElementById("clearBtn");
const converterCard = document.querySelector(".converter-card");
const downloadModal = document.getElementById("downloadModal");
const modalFileName = document.getElementById("modalFileName");
const cancelDownloadBtn = document.getElementById("cancelDownloadBtn");
const confirmDownloadBtn = document.getElementById("confirmDownloadBtn");
const MAX_SIZE = 20 * 1024 * 1024;
const MAX_FILES = 5;
let selectedFiles = [];
let results = [];
let processing = false;
let pendingDownload = null;
let activeIndex = null;

function setStatus(message) {
  statusBox.textContent = message;
}

function setProgress(value, label = "", subtext = "") {
  const safeValue = Math.max(0, Math.min(100, Number(value) || 0));
  progressBar.style.width = `${safeValue}%`;
  progressTrack.setAttribute("aria-valuenow", String(Math.round(safeValue)));
  progressValue.textContent = `${Math.round(safeValue)}%`;
  if (label) progressText.textContent = label;
  if (subtext) progressSubtext.textContent = subtext;
}

function setProcessing(isProcessing) {
  processing = isProcessing;
  converterCard.classList.toggle("processing", isProcessing);
  convertBtn.classList.toggle("loading", isProcessing);
  convertBtn.setAttribute("aria-busy", isProcessing ? "true" : "false");
  chooseBtn.disabled = isProcessing;
  clearBtn.disabled = isProcessing || !selectedFiles.length;
  dropzone.classList.toggle("locked", isProcessing);
}

function validateFile(file) {
  if (!file) return "No file selected.";
  const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
  if (!isPdf) return `${file.name}: PDF files only.`;
  if (file.size > MAX_SIZE) return `${file.name}: larger than 20 MB.`;
  return null;
}

function fileKey(file) {
  return `${file.name}::${file.size}::${file.lastModified}`;
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes < 1) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** exponent).toFixed(exponent ? 1 : 0)} ${units[exponent]}`;
}

function statusLabel(result, file) {
  if (!result) return `${formatBytes(file.size)} · Ready`;
  if (result.status === "processing") return result.message || "Processing…";
  if (result.status === "complete") return result.message || "Word document ready.";
  if (result.status === "error") return result.message || "Conversion failed.";
  return result.message || "Ready";
}

function renderFiles() {
  fileList.innerHTML = "";
  queueCount.textContent = `${selectedFiles.length} / ${MAX_FILES}`;
  clearBtn.disabled = processing || !selectedFiles.length;

  selectedFiles.forEach((file, index) => {
    const result = results[index];
    const item = document.createElement("div");
    item.className = `file-item ${result?.status || "queued"} ${activeIndex === index ? "active" : ""}`;

    const icon = document.createElement("div");
    icon.className = "file-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = result?.status === "complete" ? "✓" : result?.status === "error" ? "!" : "PDF";

    const details = document.createElement("div");
    details.className = "file-details";

    const name = document.createElement("span");
    name.className = "file-name";
    name.title = file.name;
    name.textContent = file.name;
    details.appendChild(name);

    const meta = document.createElement("span");
    meta.className = "file-meta";
    meta.textContent = statusLabel(result, file);
    details.appendChild(meta);

    if (result?.pages || result?.mode) {
      const analysis = document.createElement("span");
      analysis.className = "file-analysis";
      const modeLabel = result.mode === "ocr" ? "OCR" : result.mode === "mixed" ? "Mixed" : "Native";
      analysis.textContent = `${result.pages || "—"} page${result.pages === 1 ? "" : "s"} · ${modeLabel}`;
      details.appendChild(analysis);
    }

    if (result?.status === "processing") {
      const miniTrack = document.createElement("div");
      miniTrack.className = "file-progress-track";
      const miniBar = document.createElement("div");
      miniBar.className = "file-progress-bar";
      miniBar.style.width = `${result.progress || 0}%`;
      miniTrack.appendChild(miniBar);
      details.appendChild(miniTrack);
    }

    const actions = document.createElement("div");
    actions.className = "file-actions";

    if (result?.status === "complete") {
      const download = document.createElement("button");
      download.type = "button";
      download.className = "download-btn";
      download.dataset.downloadIndex = String(index);
      download.textContent = "Download DOCX";
      actions.appendChild(download);
    } else if (result?.status === "error") {
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "retry-btn";
      retry.dataset.retryIndex = String(index);
      retry.textContent = "Try again";
      retry.disabled = processing;
      actions.appendChild(retry);
    } else if (!processing) {
      const remove = document.createElement("button");
      remove.type = "button";
      remove.dataset.removeIndex = String(index);
      remove.setAttribute("aria-label", `Remove ${file.name}`);
      remove.textContent = "Remove";
      actions.appendChild(remove);
    }

    item.append(icon, details, actions);
    fileList.appendChild(item);
  });

  const readyCount = selectedFiles.filter((_, index) => !results[index] || results[index].status === "error").length;
  convertBtn.disabled = processing || readyCount === 0;
  if (!processing) {
    const completedCount = results.filter((result) => result?.status === "complete").length;
    convertBtn.textContent = completedCount && completedCount === selectedFiles.length
      ? "All files converted"
      : selectedFiles.length > 1 ? `Convert ${readyCount} PDFs` : "Convert PDF";
  }
}

function addFiles(files) {
  if (processing) return;
  const incoming = Array.from(files);
  if (!incoming.length) return;
  const errors = incoming.map(validateFile).filter(Boolean);
  if (errors.length) {
    setStatus(errors[0]);
    return;
  }

  const combined = [...selectedFiles, ...incoming];
  selectedFiles = combined.filter((file, index, all) =>
    all.findIndex((other) => fileKey(other) === fileKey(file)) === index
  ).slice(0, MAX_FILES);

  results = selectedFiles.map((file) => {
    const previousIndex = combined.findIndex((candidate) => fileKey(candidate) === fileKey(file));
    return previousIndex >= 0 && results[previousIndex] ? results[previousIndex] : null;
  });

  if (combined.length > MAX_FILES) setStatus(`Maximum ${MAX_FILES} PDF files per conversion.`);
  renderFiles();
  if (selectedFiles.length) setStatus(`${selectedFiles.length} PDF file${selectedFiles.length > 1 ? "s" : ""} ready for smart analysis.`);
  setProgress(0, "Ready", "Waiting for conversion.");
}

function clearFiles() {
  if (processing) return;
  selectedFiles = [];
  results = [];
  activeIndex = null;
  renderFiles();
  setProgress(0, "Ready", "Waiting for a PDF.");
  setStatus("Select one or more PDF files to begin.");
}

async function parseErrorResponse(response, fallback) {
  try {
    const data = await response.json();
    if (data.detail) return data.detail;
    if (data.message) return data.message;
  } catch {}
  return fallback;
}

function setResult(index, status, message, extra = {}) {
  results[index] = { ...(results[index] || {}), status, message, ...extra };
  renderFiles();
}

async function convertOne(file, index) {
  activeIndex = index;
  setResult(index, "processing", "Preparing document…", { progress: 8 });
  const base = index / selectedFiles.length;
  setProgress(Math.round(base * 100), `Preparing file ${index + 1} of ${selectedFiles.length}`, file.name);

  const formData = new FormData();
  formData.append("files", file);

  try {
    setResult(index, "processing", "Analyzing PDF…", { progress: 28 });
    setProgress(Math.min(35, Math.round((base + 0.25 / selectedFiles.length) * 100)), `Analyzing file ${index + 1} of ${selectedFiles.length}`, "Detecting pages and conversion mode.");
    const infoResponse = await fetch("/api/convert-info", { method: "POST", body: formData });
    if (!infoResponse.ok) throw new Error(await parseErrorResponse(infoResponse, "Could not analyze the PDF file."));

    const info = await infoResponse.json();
    const fileInfo = Array.isArray(info.files) ? info.files[0] : null;
    const ocrPages = Number(fileInfo?.ocr_pages) || 0;
    const pages = Number(fileInfo?.pages) || 0;
    const mode = fileInfo?.mode || (ocrPages ? "mixed" : "native");
    const modeText = mode === "ocr" ? "OCR selected" : mode === "mixed" ? "Mixed conversion selected" : "Native conversion selected";
    setResult(index, "processing", ocrPages ? `${modeText} · ${ocrPages} OCR page${ocrPages > 1 ? "s" : ""}` : modeText, { progress: 52, pages, ocrPages, mode });
    setProgress(Math.min(72, Math.round((base + 0.55 / selectedFiles.length) * 100)), `Converting file ${index + 1} of ${selectedFiles.length}`, `${pages || "PDF"} page${pages === 1 ? "" : "s"} · ${modeText}`);

    const convertData = new FormData();
    convertData.append("files", file);
    const response = await fetch("/api/convert", { method: "POST", body: convertData });
    if (!response.ok) throw new Error(await parseErrorResponse(response, "Conversion failed. Please try again."));

    setResult(index, "processing", "Finalizing Word document…", { progress: 86, pages, ocrPages, mode });
    setProgress(Math.min(94, Math.round((base + 0.82 / selectedFiles.length) * 100)), `Finalizing file ${index + 1} of ${selectedFiles.length}`, "Preparing your DOCX download.");

    const blob = await response.blob();
    if (!blob.size) throw new Error("The conversion returned an empty file. Please try again.");

    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const filename = match ? match[1] : `${file.name.replace(/\.pdf$/i, "")}.docx`;

    setResult(index, "complete", "Word document ready. Download when you are ready.", { blob, filename, progress: 100, pages, ocrPages, mode });
    setProgress(Math.round(((index + 1) / selectedFiles.length) * 100), `File ${index + 1} of ${selectedFiles.length} complete`, `${filename} is ready.`);
    activeIndex = null;
    return true;
  } catch (error) {
    setResult(index, "error", error.message || "Conversion failed. Please try again.", { progress: 0 });
    setProgress(Math.round((index / selectedFiles.length) * 100), `File ${index + 1} needs attention`, "Use Try again to retry this document.");
    activeIndex = null;
    return false;
  }
}

async function convert() {
  if (!selectedFiles.length || processing) return;
  setProcessing(true);
  convertBtn.disabled = true;
  convertBtn.textContent = "Converting…";
  setStatus("Smart analysis is selecting the best conversion path for each PDF.");

  const pendingIndexes = selectedFiles
    .map((_, index) => index)
    .filter((index) => !results[index] || results[index].status === "error");

  for (const index of pendingIndexes) {
    await convertOne(selectedFiles[index], index);
  }

  const completedCount = results.filter((result) => result?.status === "complete").length;
  const errorCount = results.filter((result) => result?.status === "error").length;
  if (errorCount) {
    setStatus(`${completedCount} of ${selectedFiles.length} files converted. ${errorCount} file${errorCount > 1 ? "s" : ""} need${errorCount === 1 ? "s" : ""} another attempt.`);
  } else if (completedCount) {
    setProgress(100, "All files complete", `${completedCount} DOCX file${completedCount > 1 ? "s are" : " is"} ready.`);
    setStatus(`${completedCount} of ${selectedFiles.length} files converted. Choose Download DOCX for any file.`);
  }

  setProcessing(false);
  renderFiles();
}

async function retryFile(index) {
  if (processing || !selectedFiles[index]) return;
  setProcessing(true);
  setStatus(`Retrying ${selectedFiles[index].name}…`);
  await convertOne(selectedFiles[index], index);
  setProcessing(false);
  renderFiles();
  const result = results[index];
  setStatus(result?.status === "complete" ? `${result.filename} is ready to download.` : `${selectedFiles[index].name} could not be converted. Try again when ready.`);
}

function openDownloadConfirmation(index) {
  const result = results[index];
  if (!result?.blob || !result.filename) return;
  pendingDownload = index;
  modalFileName.textContent = result.filename;
  downloadModal.hidden = false;
  document.body.classList.add("modal-open");
  confirmDownloadBtn.focus();
}

function closeDownloadConfirmation() {
  pendingDownload = null;
  downloadModal.hidden = true;
  document.body.classList.remove("modal-open");
}

function confirmDownload() {
  if (pendingDownload === null) return;
  const result = results[pendingDownload];
  if (!result?.blob) {
    closeDownloadConfirmation();
    return;
  }

  const url = URL.createObjectURL(result.blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = result.filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  setStatus(`${result.filename} download started.`);
  closeDownloadConfirmation();
}

chooseBtn.addEventListener("click", () => {
  if (!processing) fileInput.click();
});

clearBtn.addEventListener("click", clearFiles);

fileInput.addEventListener("change", () => {
  addFiles(fileInput.files);
  fileInput.value = "";
});

fileList.addEventListener("click", (event) => {
  const downloadButton = event.target.closest("button[data-download-index]");
  if (downloadButton) {
    openDownloadConfirmation(Number(downloadButton.dataset.downloadIndex));
    return;
  }

  const retryButton = event.target.closest("button[data-retry-index]");
  if (retryButton) {
    retryFile(Number(retryButton.dataset.retryIndex));
    return;
  }

  const removeButton = event.target.closest("button[data-remove-index]");
  if (!removeButton || processing) return;
  const index = Number(removeButton.dataset.removeIndex);
  selectedFiles.splice(index, 1);
  results.splice(index, 1);
  renderFiles();
  setProgress(0, "Ready", "Waiting for a PDF.");
  setStatus(selectedFiles.length ? `${selectedFiles.length} file${selectedFiles.length > 1 ? "s" : ""} ready.` : "No files selected.");
});

convertBtn.addEventListener("click", convert);
cancelDownloadBtn.addEventListener("click", closeDownloadConfirmation);
confirmDownloadBtn.addEventListener("click", confirmDownload);
downloadModal.addEventListener("click", (event) => {
  if (event.target === downloadModal) closeDownloadConfirmation();
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !downloadModal.hidden) closeDownloadConfirmation();
});

["dragenter", "dragover"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    if (!processing) dropzone.classList.add("dragging");
  });
});

["dragleave", "drop"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.remove("dragging");
  });
});

dropzone.addEventListener("drop", (event) => {
  if (!processing) addFiles(event.dataTransfer.files);
});

dropzone.addEventListener("keydown", (event) => {
  if ((event.key === "Enter" || event.key === " ") && !processing) {
    event.preventDefault();
    fileInput.click();
  }
});
