const fileInput = document.getElementById("fileInput");
const chooseBtn = document.getElementById("chooseBtn");
const dropzone = document.getElementById("dropzone");
const statusBox = document.getElementById("status");
const progressTrack = document.querySelector(".progress-track");
const progressBar = document.getElementById("progressBar");
const progressText = document.getElementById("progressText");
const progressValue = document.getElementById("progressValue");
const fileList = document.getElementById("fileList");
const convertBtn = document.getElementById("convertBtn");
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

function setStatus(message) {
  statusBox.textContent = message;
}

function setProgress(value, label = "") {
  const safeValue = Math.max(0, Math.min(100, Number(value) || 0));
  progressBar.style.width = `${safeValue}%`;
  progressTrack.setAttribute("aria-valuenow", String(safeValue));
  progressValue.textContent = `${Math.round(safeValue)}%`;
  if (label) progressText.textContent = label;
}

function setProcessing(isProcessing) {
  processing = isProcessing;
  converterCard.classList.toggle("processing", isProcessing);
  convertBtn.classList.toggle("loading", isProcessing);
  convertBtn.setAttribute("aria-busy", isProcessing ? "true" : "false");
  chooseBtn.disabled = isProcessing;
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

function renderFiles() {
  fileList.innerHTML = "";

  selectedFiles.forEach((file, index) => {
    const result = results[index];
    const item = document.createElement("div");
    item.className = `file-item ${result?.status || "queued"}`;

    const details = document.createElement("div");
    details.className = "file-details";

    const name = document.createElement("span");
    name.className = "file-name";
    name.title = file.name;
    name.textContent = file.name;
    details.appendChild(name);

    const meta = document.createElement("span");
    meta.className = "file-meta";
    meta.textContent = result?.message || (processing ? "Waiting" : "Ready");
    details.appendChild(meta);

    const actions = document.createElement("div");
    actions.className = "file-actions";

    if (result?.status === "complete") {
      const download = document.createElement("button");
      download.type = "button";
      download.className = "download-btn";
      download.dataset.index = String(index);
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

    item.append(details, actions);
    fileList.appendChild(item);
  });

  const readyCount = selectedFiles.filter((_, index) => !results[index] || results[index].status === "error").length;
  convertBtn.disabled = processing || readyCount === 0;
  if (!processing) {
    const completedCount = results.filter((result) => result?.status === "complete").length;
    convertBtn.textContent = completedCount && completedCount === selectedFiles.length ? "All files converted" : selectedFiles.length > 1 ? `Convert ${readyCount} PDFs` : "Convert PDF";
  }
}

function escapeHtml(value) {
  return value.replace(/[&<>'"]/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;"
  }[char]));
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
  if (selectedFiles.length) setStatus(`${selectedFiles.length} PDF file${selectedFiles.length > 1 ? "s" : ""} ready.`);
  setProgress(0, "Ready");
}

async function parseErrorResponse(response, fallback) {
  try {
    const data = await response.json();
    if (data.detail) return data.detail;
    if (data.message) return data.message;
  } catch {}
  return fallback;
}

function setResult(index, status, message, blob = null, filename = "") {
  results[index] = { status, message, blob, filename };
  renderFiles();
}

async function convertOne(file, index) {
  setResult(index, "processing", "Preparing…");
  setProgress(Math.round((index / selectedFiles.length) * 100), `Preparing file ${index + 1} of ${selectedFiles.length}`);

  const formData = new FormData();
  formData.append("files", file);

  try {
    setResult(index, "processing", "Analyzing PDF…");
    const infoResponse = await fetch("/api/convert-info", { method: "POST", body: formData });
    if (!infoResponse.ok) throw new Error(await parseErrorResponse(infoResponse, "Could not analyze the PDF file."));

    const info = await infoResponse.json();
    const fileInfo = Array.isArray(info.files) ? info.files[0] : null;
    const ocrPages = Number(fileInfo?.ocr_pages) || 0;
    setResult(index, "processing", ocrPages ? `OCR required for ${ocrPages} page${ocrPages > 1 ? "s" : ""}…` : "Structure ready. Converting…");
    setProgress(Math.min(85, Math.round(((index + 0.55) / selectedFiles.length) * 100)), `Converting file ${index + 1} of ${selectedFiles.length}`);

    const convertData = new FormData();
    convertData.append("files", file);
    const response = await fetch("/api/convert", { method: "POST", body: convertData });
    if (!response.ok) throw new Error(await parseErrorResponse(response, "Conversion failed. Please try again."));

    const blob = await response.blob();
    if (!blob.size) throw new Error("The conversion returned an empty file. Please try again.");

    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const filename = match ? match[1] : `${file.name.replace(/\.pdf$/i, "")}.docx`;

    setResult(index, "complete", "Word document ready. Download when you are ready.", blob, filename);
    setProgress(Math.round(((index + 1) / selectedFiles.length) * 100), `File ${index + 1} of ${selectedFiles.length} complete`);
    return true;
  } catch (error) {
    setResult(index, "error", error.message || "Conversion failed. Please try again.");
    return false;
  }
}

async function convert() {
  if (!selectedFiles.length || processing) return;
  setProcessing(true);
  convertBtn.disabled = true;
  convertBtn.textContent = "Converting…";
  setStatus("Your files are being converted individually. Downloads stay under your control.");

  const pendingIndexes = selectedFiles
    .map((_, index) => index)
    .filter((index) => !results[index] || results[index].status === "error");

  let completedThisRun = 0;
  for (const index of pendingIndexes) {
    const success = await convertOne(selectedFiles[index], index);
    if (success) completedThisRun += 1;
  }

  const completedCount = results.filter((result) => result?.status === "complete").length;
  const errorCount = results.filter((result) => result?.status === "error").length;
  if (errorCount) {
    setStatus(`${completedCount} of ${selectedFiles.length} files converted. ${errorCount} file${errorCount > 1 ? "s" : ""} need${errorCount === 1 ? "s" : ""} another attempt.`);
  } else if (completedThisRun || completedCount) {
    setProgress(100, "All files complete");
    setStatus(`${completedCount} of ${selectedFiles.length} files converted. Choose Download DOCX for any file.`);
  }

  setProcessing(false);
  renderFiles();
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

fileInput.addEventListener("change", () => {
  addFiles(fileInput.files);
  fileInput.value = "";
});

fileList.addEventListener("click", (event) => {
  const downloadButton = event.target.closest("button[data-index]");
  if (downloadButton && downloadButton.classList.contains("download-btn")) {
    openDownloadConfirmation(Number(downloadButton.dataset.index));
    return;
  }

  const retryButton = event.target.closest("button[data-retry-index]");
  if (retryButton && !processing) {
    convertOne(selectedFiles[Number(retryButton.dataset.retryIndex)], Number(retryButton.dataset.retryIndex)).then(() => {
      renderFiles();
    });
    return;
  }

  const removeButton = event.target.closest("button[data-remove-index]");
  if (!removeButton || processing) return;
  const index = Number(removeButton.dataset.removeIndex);
  selectedFiles.splice(index, 1);
  results.splice(index, 1);
  renderFiles();
  setProgress(0, "Ready");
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
