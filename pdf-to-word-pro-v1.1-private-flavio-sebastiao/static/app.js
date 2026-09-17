const fileInput = document.getElementById("fileInput");
const chooseBtn = document.getElementById("chooseBtn");
const dropzone = document.getElementById("dropzone");
const statusBox = document.getElementById("status");
const fileList = document.getElementById("fileList");
const convertBtn = document.getElementById("convertBtn");
const converterCard = document.querySelector(".converter-card");
const MAX_SIZE = 20 * 1024 * 1024;
const MAX_FILES = 5;
let selectedFiles = [];

function setStatus(message) {
  statusBox.textContent = message;
}

function setProcessing(isProcessing) {
  converterCard.classList.toggle("processing", isProcessing);
  convertBtn.classList.toggle("loading", isProcessing);
  convertBtn.setAttribute("aria-busy", isProcessing ? "true" : "false");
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
    item.innerHTML = `<span>${escapeHtml(file.name)}</span><button type="button" data-index="${index}" aria-label="Remove ${escapeHtml(file.name)}">Remove</button>`;
    fileList.appendChild(item);
  });
  convertBtn.disabled = selectedFiles.length === 0;
  convertBtn.textContent = selectedFiles.length > 1 ? `Convert ${selectedFiles.length} PDFs` : "Convert PDF";
}

function escapeHtml(value) {
  return value.replace(/[&<>'"]/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;"
  }[char]));
}

function addFiles(files) {
  const incoming = Array.from(files);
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
}

async function convert() {
  if (!selectedFiles.length) return;
  convertBtn.disabled = true;
  setProcessing(true);
  convertBtn.textContent = "Preparing…";
  setStatus("Uploading and preparing your PDF…");
  const formData = new FormData();
  selectedFiles.forEach((file) => formData.append("files", file));

  try {
    convertBtn.textContent = "Analyzing…";
    setStatus("Analyzing PDF structure and detecting scanned pages…");
    const infoResponse = await fetch("/api/convert-info", { method: "POST", body: formData });
    if (!infoResponse.ok) throw new Error("Could not analyze the PDF files.");
    const info = await infoResponse.json();
    const ocrPages = info.files.reduce((sum, item) => sum + item.ocr_pages, 0);
    convertBtn.textContent = "Converting…";
    setStatus(ocrPages ? `OCR required for ${ocrPages} page${ocrPages > 1 ? "s" : ""}. Converting…` : "Extracting content and building DOCX…");

    const convertData = new FormData();
    selectedFiles.forEach((file) => convertData.append("files", file));
    const response = await fetch("/api/convert", { method: "POST", body: convertData });
    if (!response.ok) {
      let message = "Conversion failed.";
      try {
        const data = await response.json();
        if (data.detail) message = data.detail;
      } catch {}
      throw new Error(message);
    }

    const blob = await response.blob();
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

    setStatus("100% complete. Your converted file is ready.");
  } catch (error) {
    setStatus(error.message || "Conversion failed. Please try again.");
  } finally {
    setProcessing(false);
    convertBtn.disabled = selectedFiles.length === 0;
    convertBtn.textContent = selectedFiles.length > 1 ? `Convert ${selectedFiles.length} PDFs` : "Convert PDF";
  }
}

chooseBtn.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => {
  addFiles(fileInput.files);
  fileInput.value = "";
});
fileList.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-index]");
  if (!button) return;
  selectedFiles.splice(Number(button.dataset.index), 1);
  renderFiles();
  setStatus(selectedFiles.length ? `${selectedFiles.length} file${selectedFiles.length > 1 ? "s" : ""} ready.` : "No files selected.");
});
convertBtn.addEventListener("click", convert);

["dragenter", "dragover"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.add("dragging");
  });
});
["dragleave", "drop"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.remove("dragging");
  });
});
dropzone.addEventListener("drop", (event) => addFiles(event.dataTransfer.files));
dropzone.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    fileInput.click();
  }
});
