/* Dropzone + conversion flow. */
"use strict";

(() => {
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("file-input");
  const fileChip = document.getElementById("file-chip");
  const fileName = document.getElementById("file-name");
  const fileSize = document.getElementById("file-size");
  const clearFile = document.getElementById("clear-file");
  const convertBtn = document.getElementById("convert-btn");
  const convertLabel = document.getElementById("convert-label");
  const statusBox = document.getElementById("status");

  const MAX_BYTES = 10 * 1024 * 1024;
  let currentFile = null;
  let busy = false;

  // --- dropzone events ----------------------------------------------------
  for (const ev of ["dragenter", "dragover"]) {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add("drag-over");
    });
  }
  for (const ev of ["dragleave", "drop"]) {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove("drag-over");
    });
  }
  dropzone.addEventListener("drop", (e) => {
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) selectFile(file);
  });
  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
  fileInput.addEventListener("change", () => {
    if (fileInput.files && fileInput.files[0]) selectFile(fileInput.files[0]);
  });
  clearFile.addEventListener("click", resetFile);

  convertBtn.addEventListener("click", () => convert());

  // --- helpers --------------------------------------------------------------
  function isPdf(file) {
    return /\.pdf$/i.test(file.name) || file.type === "application/pdf";
  }

  function humanSize(bytes) {
    if (bytes >= 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + " MB";
    return Math.max(1, Math.round(bytes / 1024)) + " KB";
  }

  // The API dictates the download filename via Content-Disposition; this
  // only parses it (RFC 6266: filename*=UTF-8''… preferred over filename="…").
  function filenameFromResponse(response) {
    const disposition = response.headers.get("Content-Disposition") || "";
    const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
    if (utf8) {
      try {
        return decodeURIComponent(utf8[1].trim());
      } catch (_) { /* malformed escape — fall through */ }
    }
    const quoted = /filename="([^"]+)"/i.exec(disposition);
    if (quoted) return quoted[1];
    const bare = /filename=([^;]+)/i.exec(disposition);
    if (bare) return bare[1].trim().replace(/^("|")|("|")$/g, "");
    return "ticket.pkpass"; // last resort if a proxy stripped the header
  }

  function selectFile(file) {
    if (busy) return;
    if (!isPdf(file)) return showError("not_a_pdf");
    if (file.size > MAX_BYTES) return showError("file_too_large");
    currentFile = file;
    clearStatus();
    fileName.textContent = file.name;
    fileSize.textContent = humanSize(file.size);
    fileChip.classList.remove("hidden");
    fileChip.classList.add("flex", "fade-in");
    convertBtn.disabled = false;
  }

  function resetFile() {
    if (busy) return;
    currentFile = null;
    fileInput.value = "";
    fileChip.classList.add("hidden");
    fileChip.classList.remove("flex");
    convertBtn.disabled = true;
    clearStatus();
  }

  function clearStatus() {
    statusBox.classList.add("hidden");
    statusBox.className = "mt-4 hidden rounded-xl px-4 py-3 text-sm leading-relaxed";
    statusBox.textContent = "";
  }

  function showError(code) {
    statusBox.className =
      "mt-4 fade-in rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm leading-relaxed text-red-200";
    statusBox.textContent = errorText(code);
  }

  function showSuccess() {
    statusBox.className =
      "mt-4 fade-in rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm leading-relaxed text-emerald-200";
    statusBox.textContent = t("success");
  }

  function setBusy(state) {
    busy = state;
    convertBtn.disabled = state;
    let spinner = convertBtn.querySelector(".spinner");
    if (state) {
      if (!spinner) {
        spinner = document.createElement("span");
        spinner.className = "spinner";
        convertBtn.prepend(spinner);
      }
      convertLabel.textContent = t("converting");
    } else {
      if (spinner) spinner.remove();
      convertLabel.textContent = t("convert");
      convertBtn.disabled = !currentFile;
    }
  }

  // --- conversion -----------------------------------------------------------
  async function convert() {
    if (!currentFile || busy) return;
    clearStatus();
    setBusy(true);
    try {
      const formData = new FormData();
      formData.append("file", currentFile, currentFile.name);

      const response = await fetch("/api/convert", { method: "POST", body: formData });
      if (!response.ok) {
        let code = "error_generic";
        try {
          const body = await response.json();
          if (body && body.detail) code = body.detail;
        } catch (_) { /* ignore body parse errors */ }
        showError(code);
        return;
      }

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filenameFromResponse(response);
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
      showSuccess();
    } catch (err) {
      console.error(err);
      showError("network");
    } finally {
      setBusy(false);
    }
  }
})();
