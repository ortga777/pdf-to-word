(() => {
  const state = { documents: new Map(), active: null };
  const CDN_MAMMOTH = "https://unpkg.com/mammoth@1.8.0/mammoth.browser.min.js";

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      if (document.querySelector(`script[src="${src}"]`)) {
        resolve();
        return;
      }
      const script = document.createElement("script");
      script.src = src;
      script.onload = resolve;
      script.onerror = () => reject(new Error("Editor dependency could not be loaded."));
      document.head.appendChild(script);
    });
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>\"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;" }[char]));
  }

  function baseName(filename) {
    return filename.replace(/\.[^.]+$/, "") || "document";
  }

  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function downloadText(text, filename, type) {
    downloadBlob(new Blob([text], { type }), filename);
  }

  function textFromEditor(editor) {
    return editor.innerText.replace(/\u00a0/g, " ").trim();
  }

  function htmlDocument(title, body) {
    return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${escapeHtml(title)}</title><style>body{max-width:820px;margin:40px auto;padding:0 24px;font-family:Arial,sans-serif;line-height:1.55;color:#18202b}img{max-width:100%;height:auto}table{width:100%;border-collapse:collapse}td,th{border:1px solid #cfd5de;padding:7px}</style></head><body>${body}</body></html>`;
  }

  function createUI() {
    if (document.getElementById("editorModal")) return;
    const modal = document.createElement("div");
    modal.id = "editorModal";
    modal.className = "editor-modal";
    modal.hidden = true;
    modal.innerHTML = `
      <section class="editor-panel" role="dialog" aria-modal="true" aria-labelledby="editorTitle">
        <header class="editor-head">
          <div class="editor-title-wrap">
            <div class="editor-kicker">DOCUMENT WORKSPACE</div>
            <h2 id="editorTitle" class="editor-title">Document editor</h2>
          </div>
          <button type="button" class="editor-close" id="editorClose">Close</button>
        </header>
        <div class="editor-toolbar" role="toolbar" aria-label="Document formatting">
          <select class="editor-select" id="editorBlock" aria-label="Text style">
            <option value="p">Paragraph</option><option value="h1">Heading 1</option><option value="h2">Heading 2</option><option value="h3">Heading 3</option>
          </select>
          <button class="editor-tool" type="button" data-command="bold"><strong>B</strong></button>
          <button class="editor-tool" type="button" data-command="italic"><em>I</em></button>
          <button class="editor-tool" type="button" data-command="underline"><u>U</u></button>
          <button class="editor-tool" type="button" data-command="insertUnorderedList">• List</button>
          <button class="editor-tool" type="button" data-command="insertOrderedList">1. List</button>
          <button class="editor-tool" type="button" data-command="justifyLeft">Left</button>
          <button class="editor-tool" type="button" data-command="justifyCenter">Center</button>
          <button class="editor-tool" type="button" data-command="justifyRight">Right</button>
          <button class="editor-tool" type="button" id="editorLink">Link</button>
          <button class="editor-tool" type="button" id="editorUndo">Undo</button>
          <button class="editor-tool" type="button" id="editorRedo">Redo</button>
        </div>
        <main class="editor-body">
          <article id="editorCanvas" class="editor-canvas" contenteditable="true" spellcheck="true"></article>
        </main>
        <footer class="editor-footer">
          <div><span id="editorStatus" class="editor-status">Ready</span><span class="editor-hint"> · Changes are kept in this session.</span></div>
          <div class="editor-actions">
            <button type="button" class="editor-action secondary" id="exportTxt">Export TXT</button>
            <button type="button" class="editor-action secondary" id="exportHtml">Export HTML</button>
            <button type="button" class="editor-action secondary" id="exportPdf">Print / PDF</button>
            <button type="button" class="editor-action primary" id="exportDocx">Download DOCX</button>
          </div>
        </footer>
      </section>`;
    document.body.appendChild(modal);

    const editor = modal.querySelector("#editorCanvas");
    const status = modal.querySelector("#editorStatus");
    const block = modal.querySelector("#editorBlock");

    modal.addEventListener("click", (event) => {
      if (event.target === modal) closeEditor();
    });
    modal.querySelector("#editorClose").addEventListener("click", closeEditor);

    modal.querySelectorAll("[data-command]").forEach((button) => {
      button.addEventListener("click", () => {
        editor.focus();
        document.execCommand(button.dataset.command, false);
        markChanged();
      });
    });

    block.addEventListener("change", () => {
      editor.focus();
      document.execCommand("formatBlock", false, block.value);
      markChanged();
    });

    modal.querySelector("#editorLink").addEventListener("click", () => {
      const url = window.prompt("Link URL");
      if (url) {
        editor.focus();
        document.execCommand("createLink", false, url);
        markChanged();
      }
    });
    modal.querySelector("#editorUndo").addEventListener("click", () => { editor.focus(); document.execCommand("undo"); markChanged(); });
    modal.querySelector("#editorRedo").addEventListener("click", () => { editor.focus(); document.execCommand("redo"); markChanged(); });

    editor.addEventListener("input", markChanged);
    modal.querySelector("#exportTxt").addEventListener("click", () => exportTxt());
    modal.querySelector("#exportHtml").addEventListener("click", () => exportHtml());
    modal.querySelector("#exportPdf").addEventListener("click", () => window.print());
    modal.querySelector("#exportDocx").addEventListener("click", () => exportDocx());

    function markChanged() {
      if (!state.active) return;
      state.active.html = editor.innerHTML;
      status.textContent = "Unsaved changes in this session";
    }

    async function exportDocx() {
      if (!state.active) return;
      status.textContent = "Preparing DOCX…";
      try {
        await loadScript("https://unpkg.com/html-docx-js/dist/html-docx.js");
        if (!window.htmlDocx) throw new Error("DOCX exporter unavailable.");
        const html = htmlDocument(state.active.name, editor.innerHTML);
        const blob = window.htmlDocx.asBlob(html);
        downloadBlob(blob, `${baseName(state.active.name)}-edited.docx`);
        status.textContent = "Edited DOCX downloaded";
      } catch (error) {
        status.textContent = error.message || "DOCX export failed.";
      }
    }

    function exportTxt() {
      if (!state.active) return;
      downloadText(textFromEditor(editor), `${baseName(state.active.name)}-edited.txt`, "text/plain;charset=utf-8");
      status.textContent = "TXT downloaded";
    }

    function exportHtml() {
      if (!state.active) return;
      downloadText(htmlDocument(state.active.name, editor.innerHTML), `${baseName(state.active.name)}-edited.html`, "text/html;charset=utf-8");
      status.textContent = "HTML downloaded";
    }
  }

  async function openEditor(name, blob) {
    createUI();
    const modal = document.getElementById("editorModal");
    const editor = document.getElementById("editorCanvas");
    const status = document.getElementById("editorStatus");
    const title = document.getElementById("editorTitle");
    title.textContent = name;
    modal.hidden = false;
    document.body.classList.add("modal-open");
    editor.innerHTML = "<p>Loading document…</p>";
    status.textContent = "Importing DOCX…";
    try {
      await loadScript(CDN_MAMMOTH);
      if (!window.mammoth) throw new Error("DOCX reader unavailable.");
      const arrayBuffer = await blob.arrayBuffer();
      const result = await window.mammoth.convertToHtml({ arrayBuffer }, { includeDefaultStyleMap: true });
      editor.innerHTML = result.value || "<p>No editable text was found.</p>";
      state.active = { name, blob, html: editor.innerHTML };
      status.textContent = result.messages?.length ? "Imported with layout notes" : "Ready to edit";
      editor.focus();
    } catch (error) {
      editor.innerHTML = `<p>${escapeHtml(error.message || "Could not open this DOCX in the editor.")}</p>`;
      status.textContent = "Editor import failed";
    }
  }

  function closeEditor() {
    const modal = document.getElementById("editorModal");
    if (!modal) return;
    modal.hidden = true;
    document.body.classList.remove("modal-open");
  }

  function injectEditorButtons() {
    document.querySelectorAll(".file-item.complete").forEach((item) => {
      if (item.querySelector(".editor-open-btn")) return;
      const download = item.querySelector(".download-btn");
      if (!download) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "editor-open-btn";
      button.textContent = "Open Editor";
      button.addEventListener("click", () => {
        const key = item.dataset.editorKey;
        const record = key ? state.documents.get(key) : null;
        if (record) openEditor(record.name, record.blob);
      });
      download.parentElement.insertBefore(button, download);
    });
  }

  const originalFetch = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const response = await originalFetch(...args);
    try {
      const input = args[0];
      const url = typeof input === "string" ? input : input?.url || "";
      if (url.includes("/api/convert") && !url.includes("convert-info") && response.ok) {
        const copy = response.clone();
        const blob = await copy.blob();
        const disposition = response.headers.get("Content-Disposition") || "";
        const match = disposition.match(/filename="?([^";]+)"?/i);
        const name = match?.[1] || "converted-document.docx";
        state.documents.set(name, { name, blob });
        setTimeout(() => {
          document.querySelectorAll(".file-item.complete").forEach((item) => {
            if (!item.dataset.editorKey) item.dataset.editorKey = name;
          });
          injectEditorButtons();
        }, 0);
      }
    } catch {}
    return response;
  };

  createUI();
  const observer = new MutationObserver(injectEditorButtons);
  observer.observe(document.body, { childList: true, subtree: true });
  injectEditorButtons();
})();