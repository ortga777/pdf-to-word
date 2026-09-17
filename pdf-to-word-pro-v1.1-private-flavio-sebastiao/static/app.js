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
const MAX_SIZE = 20 * 1024 * 1024;
const MAX_FILES = 5;
let selectedFiles = [];
let processing = false;

function setStatus(message) {
  statusBox.textContent = message;
}

function setProgress(value, label = "") {
  const safeValue = Math.max(0, Math.min(100, Number(value) || 0));
  progressBar.style.width = `${safeValue}%`;
  progressTrack.setAttribute("aria-valuenow", String(safeValue));
  progressValue.textContent = `${safeValue}%`;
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

function renderFiles() {
  fileList.innerHTML = "";
  selectedFiles.forEach((file, index) => {
    const item = document.createElement("div");
    item.className = "file-item";
    item.innerHTML = `<span title="${escapeHtml(file.name)}">${escapeHtml(file.name)}</span><button type="button" data-index="${index}" aria-label="Remove ${escapeHtml(file.name)}" ${processing ? "disabled" : ""}>Remove</button>`;
    fileList.appendChild(item);
  });
  convertBtn.disabled = processing || selectedFiles.length === 0;
  convertBtn.textContent = selectedFiles.length > 1 ? `Convert ${selectedFiles.length} PDFs` : "Convert PDF";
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
    all.findIndex((other) => other.name === file.name && other.size === file.size && other.lastModified === file.lastModified) === index
  ).slice(0, MAX_FILES);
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

async function convert() {
  if (!selectedFiles.length || processing) return;
  setProcessing(true);
  convertBtn.disabled = true;
  convertBtn.textContent = "Preparing…";
  setProgress(10, "Preparing");
  setStatus("Uploading and preparing your PDF files…");

  const formData = new FormData();
  selectedFiles.forEach((file) => formData.append("files", file));

  try {
    setProgress(30, "Analyzing");
    convertBtn.textContent = "Analyzing…";
    setStatus("Analyzing PDF structure and detecting scanned pages…");
    const infoResponse = await fetch("/api/convert-info", { method: "POST", body: formData });
    if (!infoResponse.ok) throw new Error(await parseErrorResponse(infoResponse, "Could not analyze the PDF files."));
    const info = await infoResponse.json();
    const ocrPages = Array.isArray(info.files) ? info.files.reduce((sum, item) => sum + (Number(item.ocr_pages) || 0), 0) : 0;

    setProgress(55, ocrPages ? "OCR detected" : "Structure ready");
    convertBtn.textContent = "Converting…";
    setStatus(ocrPages ? `OCR required for ${ocrPages} page${ocrPages > 1 ? "s" : ""}. Converting…` : "Extracting content and building DOCX…");

    const convertData = new FormData();
    selectedFiles.forEach((file) => convertData.append("files", file));
    setProgress(70, "Converting");
    const response = await fetch("/api/convert", { method: "POST", body: convertData });
    if (!response.ok) throw new Error(await parseErrorResponse(response, "Conversion failed. Please try again."));

    setProgress(90, "Finalizing");
    const blob = await response.blob();
    if (!blob.size) throw new Error("The conversion returned an empty file. Please try again.");
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const filename = match ? match[1] : (selectedFiles.length > 1 ? "pdf-to-word-converted.zip" : "converted-document.docx");
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);

    setProgress(100, "Complete");
    setStatus("100% complete. Your converted file is ready.");
  } catch (error) {
    setProgress(0, "Ready");
    setStatus(error.message || "Conversion failed. Please try again.");
  } finally {
    setProcessing(false);
    renderFiles();
  }
}

chooseBtn.addEventListener("click", () => {
  if (!processing) fileInput.click();
});

fileInput.addEventListener("change", () => {
  addFiles(fileInput.files);
  fileInput.value = "";
});

fileList.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-index]");
  if (!button || processing) return;
  selectedFiles.splice(Number(button.dataset.index), 1);
  renderFiles();
  setProgress(0, "Ready");
  setStatus(selectedFiles.length ? `${selectedFiles.length} file${selectedFiles.length > 1 ? "s" : ""} ready.` : "No files selected.");
});

convertBtn.addEventListener("click", convert);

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
