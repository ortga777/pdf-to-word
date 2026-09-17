const fileInput = document.getElementById("fileInput");
const chooseBtn = document.getElementById("chooseBtn");
const dropzone = document.getElementById("dropzone");
const statusBox = document.getElementById("status");

const MAX_SIZE = 20 * 1024 * 1024;

function setStatus(message) {
  statusBox.textContent = message;
}

function validate(file) {
  if (!file) return false;

  const isPdf =
    file.type === "application/pdf" ||
    file.name.toLowerCase().endsWith(".pdf");

  if (!isPdf) {
    setStatus("Please select a PDF file.");
    return false;
  }

  if (file.size > MAX_SIZE) {
    setStatus("The PDF is larger than 20 MB.");
    return false;
  }

  return true;
}

async function convert(file) {
  if (!validate(file)) return;

  setStatus("Converting your PDF…");

  const formData = new FormData();
  formData.append("file", file);

  try {
    const response = await fetch("/api/convert", {
      method: "POST",
      body: formData
    });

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
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : "converted-document.docx";

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);

    setStatus("Done. Your Word document is ready.");
  } catch (error) {
    setStatus(error.message || "Conversion failed. Please try again.");
  }
}

chooseBtn.addEventListener("click", () => fileInput.click());

fileInput.addEventListener("change", () => {
  convert(fileInput.files[0]);
});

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

dropzone.addEventListener("drop", (event) => {
  const file = event.dataTransfer.files[0];
  convert(file);
});

dropzone.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    fileInput.click();
  }
});
