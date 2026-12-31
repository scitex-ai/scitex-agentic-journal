/* Navigation uses shared SDK tab chrome; intake is explicit and never auto-runs. */
const tabs = [...document.querySelectorAll('[data-journal-tabs] [role="tab"]')];
const selected = tabs.find(tab => tab.getAttribute("aria-selected") === "true");
if (selected) {
  const bar = selected.parentElement;
  // Scroll only the tab strip, leaving the reader's focus and page position alone.
  const revealTab = tab => {
    const bounds = bar.getBoundingClientRect();
    const rect = tab.getBoundingClientRect();
    if (rect.left < bounds.left) bar.scrollLeft += Math.floor(rect.left - bounds.left);
    else if (rect.right > bounds.right) bar.scrollLeft += Math.ceil(rect.right - bounds.right);
  };
  // Keep a single tab stop while exploring. Re-enter on the selected section.
  const setTabStop = target => {
    for (const tab of tabs) tab.tabIndex = tab === target ? 0 : -1;
  };
  bar.addEventListener("focusin", event => {
    if (tabs.includes(event.target)) setTabStop(event.target);
  });
  bar.addEventListener("focusout", event => {
    if (!bar.contains(event.relatedTarget)) {
      setTabStop(selected);
      revealTab(selected);
    }
  });
  revealTab(selected);
  if (typeof ResizeObserver !== "undefined") {
    const observer = new ResizeObserver(() => {
      const focused = document.activeElement;
      revealTab(tabs.includes(focused) ? focused : selected);
    });
    observer.observe(bar);
    observer.observe(selected);
  }
}
for (const tab of tabs) tab.addEventListener("keydown", (event) => {
  const index = tabs.indexOf(tab);
  const next = event.key === "ArrowRight" ? (index + 1) % tabs.length : event.key === "ArrowLeft" ? (index - 1 + tabs.length) % tabs.length : event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : null;
  if (next !== null) { event.preventDefault(); tabs[next].focus(); }
  if (event.key === " ") { event.preventDefault(); tab.click(); }
});
function showIntakeReceipt(status, submissionId) {
  for (const tab of tabs) {
    const query = new URLSearchParams(tab.getAttribute("href"));
    query.set("submission", submissionId);
    tab.setAttribute("href", `?${query}`);
  }
  status.textContent = `Structural intake recorded: ${submissionId}`;
  const link = document.createElement("a");
  link.textContent = " View your submission";
  link.href = `?section=review&submission=${encodeURIComponent(submissionId)}`;
  status.append(link);
}

function showUnconfirmedIntake(status) {
  status.textContent = "We could not confirm whether your submission was saved. ";
  const link = document.createElement("a");
  link.href = "?section=archive";
  link.target = "_blank";
  link.rel = "noopener";
  link.textContent = "Check your submissions in a new tab";
  status.append(link, " before retrying.");
}

async function showIntakeResponse(status, response) {
  const type = response.headers.get("content-type") || "";
  if (!type.includes("application/json")) return showUnconfirmedIntake(status);
  const result = await response.json().catch(() => null);
  if (response.status >= 400 && response.status < 500 && result?.ok === false &&
      typeof result.reason === "string" && result.reason.trim()) {
    status.textContent = result.reason;
    return;
  }
  if (!response.ok || result?.ok !== true || typeof result.submission_id !== "string" ||
      !/^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/.test(result.submission_id)) {
    return showUnconfirmedIntake(status);
  }
  showIntakeReceipt(status, result.submission_id);
}

const form = document.querySelector("[data-journal-submit]");
const manifest = form?.elements.namedItem("bundle_yaml");
const field = form?.elements.namedItem("files");
const encoder = new TextEncoder();
const byteLength = text => encoder.encode(text).byteLength;
const selectedFiles = new Map();
let sending = false;
let readingFiles = false;
let readingManifest = false;
let fileError = "";
let manifestError = "";

async function readText(file) {
  try {
    const decoder = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
    const text = decoder.decode(await file.arrayBuffer());
    if (!text.includes("\0")) return text;
  } catch {
    // Report the name without exposing the file contents.
  }
  throw new Error("Choose a UTF-8 text file instead of " + file.name + ".");
}

function checkSizes(entries, manifestBytes = byteLength(manifest.value)) {
  const maxFiles = Number(field.dataset.maxFiles);
  const maxBytes = Number(field.dataset.maxBytes);
  const totalLimit = Number(field.dataset.totalBytes);
  const errors = [];
  let total = manifestBytes;
  const names = new Set();
  for (const [name, bytes] of entries) {
    if (name === "bundle.yaml") errors.push("Choose bundle.yaml in the first field.");
    if (names.has(name)) errors.push("Duplicate file name: " + name);
    names.add(name);
    if (names.size === maxFiles + 1)
      errors.push("Too many files. The first extra file beyond " + maxFiles + " is " + name + ".");
    if (bytes > maxBytes) errors.push(name + " exceeds " + maxBytes / 1024 + " KiB.");
    if (total <= totalLimit && total + bytes > totalLimit)
      errors.push(name + " exceeds the total of " + totalLimit / 1024 ** 2 + " MiB including bundle.yaml.");
    total += bytes;
  }
  return errors.join("\n");
}

function advancedFiles() {
  let files;
  try {
    files = JSON.parse(field.value.trim() || "{}");
  } catch {
    files = null;
  }
  if (!files || Array.isArray(files) || typeof files !== "object" ||
      Object.values(files).some(value => typeof value !== "string")) {
    throw new Error('Enter file names and text as a JSON object, e.g. {"note.txt": "Example"}.');
  }
  return Object.entries(files);
}

function submissionFiles() {
  if (readingFiles || readingManifest) throw new Error("Wait for the files to finish loading.");
  if (fileError) throw new Error(fileError);
  const current = Array.from(form.querySelector("#journal-extra-picker").files);
  // A restored file input may have changed without firing a change event.
  if (current.length !== selectedFiles.size || current.some(file => !selectedFiles.has(file))) {
    fileError = "The selection changed. Choose the files again or clear the selection.";
    form.querySelector("#journal-file-list").hidden = true;
    form.querySelector("#journal-clear-files").hidden = false;
    throw new Error(fileError);
  }
  const entries = current.map(file => [file.name, selectedFiles.get(file)]).concat(advancedFiles());
  const problem = checkSizes(entries.map(([name, text]) => [name, byteLength(text)]));
  if (problem) throw new Error(problem);
  return Object.fromEntries(entries);
}

function repositoryAddress(value) {
  if (!/^https:\/\/[^\s/]/i.test(value) || /\s/.test(value)) return false;
  try {
    const url = new URL(value);
    return !url.username && !url.password && url.pathname !== "/";
  } catch {
    return false;
  }
}

// Give line hints for simple YAML scalars. The journal parses the full document.
function showLineErrors() {
  const notes = form.querySelector("#journal-line-errors");
  notes.replaceChildren();
  if (manifestError) notes.textContent = manifestError;
  let offset = 0;
  manifest.value.split("\n").forEach((line, index) => {
    const start = offset;
    offset += line.length + 1;
    const match = /^(["']?)(orcid_id|code_repo_url)\1\s*:\s*(.*)$/.exec(line);
    if (!match) return;
    const raw = match[3].trim();
    // A value can start on the next line or need YAML decoding.
    if (!raw || /^[#|>*&!]/.test(raw) || raw.includes("\\")) return;
    const quoted = /^(["'])(.*?)\1(?:\s+#.*)?$/.exec(raw);
    if (!quoted && /^["']/.test(raw)) return; // Possibly a multiline scalar.
    const value = (quoted ? quoted[2] : raw.replace(/\s+#.*$/, "")).trim();
    const orcid = match[2] === "orcid_id";
    const id = value.replace(/^https?:\/\//i, "").replace(/^(?:sandbox\.)?orcid\.org\//i, "");
    const valid = orcid
      ? /^(?:\d{4}-){3}\d{3}[\dX]$/.test(id.replace(/\/+$/, ""))
      : repositoryAddress(value);
    if (valid || notes.childElementCount >= 5) return;
    const jump = document.createElement("button");
    jump.type = "button";
    jump.textContent = "Line " + (index + 1) + " — " + (orcid
      ? "Use an ORCID like 0000-0000-0000-000X."
      : "Enter a public HTTPS repository URL, e.g. https://example.org/owner/repo.");
    jump.addEventListener("click", () => {
      manifest.focus();
      manifest.setSelectionRange(start, start + line.length);
    });
    notes.append(jump);
  });
  manifest.setAttribute("aria-invalid", String(Boolean(manifestError)));
}

if (form) {
  const yaml = form.querySelector("#journal-yaml-picker");
  const picker = form.querySelector("#journal-extra-picker");
  const clear = form.querySelector("#journal-clear-files");
  const list = form.querySelector("#journal-file-list");
  const errors = form.querySelector("#journal-file-error");
  const status = form.querySelector("[data-journal-submit-status]");
  const submit = form.querySelector('button[type="submit"]');
  const refresh = () => {
    if (!sending) status.replaceChildren();
    errors.textContent = fileError;
    if (!fileError) {
      try {
        const entries = Array.from(picker.files, file => [file.name, file.size]);
        const extra = advancedFiles().map(([name, text]) => [name, byteLength(text)]);
        errors.textContent = checkSizes([...entries, ...extra]);
      } catch (error) {
        errors.textContent = error.message;
      }
    }
    list.hidden = Boolean(errors.textContent);
    submit.disabled = sending || readingFiles || readingManifest;
  };
  yaml.addEventListener("change", async () => {
    const file = yaml.files[0];
    if (!file) return;
    manifestError = "";
    readingManifest = true;
    yaml.disabled = manifest.readOnly = true;
    refresh();
    try {
      const limit = Number(manifest.dataset.maxBytes);
      if (file.size > limit) throw new Error(file.name + " exceeds " + limit / 1024 + " KiB.");
      manifest.value = (await readText(file)).replace(/^\uFEFF/, "");
    } catch (error) {
      manifestError = error.message + " Choose another file or edit the text.";
    } finally {
      yaml.disabled = manifest.readOnly = readingManifest = false;
      showLineErrors();
      refresh();
    }
  });
  manifest.addEventListener("input", () => {
    yaml.value = "";
    manifestError = "";
    showLineErrors();
    refresh();
  });
  field.addEventListener("input", refresh);
  clear.addEventListener("click", () => {
    picker.value = "";
    selectedFiles.clear();
    clear.hidden = true;
    fileError = list.textContent = "";
    refresh();
  });
  picker.addEventListener("change", async () => {
    const files = Array.from(picker.files);
    selectedFiles.clear();
    clear.hidden = !files.length;
    list.textContent = "";
    // Only reject a selection that cannot fit even with an empty manifest.
    // Recheck the combined size on every edit while retaining readable files.
    fileError = checkSizes(files.map(file => [file.name, file.size]), 0);
    if (fileError || !files.length) {
      if (fileError) fileError += " Choose files again or clear the selection.";
      return refresh();
    }
    picker.disabled = clear.disabled = readingFiles = true;
    refresh();
    try {
      for (const file of files) selectedFiles.set(file, await readText(file));
      list.textContent = files.length + (files.length === 1 ? " file ready — " : " files ready — ") +
        files.map(file => file.name).join(", ");
    } catch (error) {
      selectedFiles.clear();
      fileError = error.message;
    } finally {
      picker.disabled = clear.disabled = readingFiles = false;
      refresh();
    }
  });
}

if (form) form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!form.reportValidity()) return;
  const status = form.querySelector("[data-journal-submit-status]");
  const button = form.querySelector('button[type="submit"]');
  if (button.disabled) return;
  const limit = Number(manifest.dataset.maxBytes);
  if (!manifest.value.trim() || byteLength(manifest.value) > limit) {
    status.textContent = !manifest.value.trim()
      ? "Enter the contents of bundle.yaml before submitting."
      : `bundle.yaml exceeds ${limit / 1024} KiB. Shorten it before submitting.`;
    manifest.focus();
    return;
  }
  // Only a failed file read blocks submission. The server validates YAML.
  if (manifestError) {
    manifest.focus();
    return;
  }
  let files;
  try {
    files = submissionFiles();
  } catch (error) {
    status.textContent = error.message;
    if (fileError) {
      form.querySelector("#journal-extra-picker").focus();
    } else {
      form.querySelector("#journal-advanced").open = true;
      field.focus();
    }
    return;
  }
  const token = form.querySelector('[name="csrfmiddlewaretoken"]')?.value;
  if (!token) { status.textContent = "Reload the page before submitting."; return; }
  // Keep the visible draft in sync with the request until its receipt arrives.
  const controls = form.querySelectorAll(
    'input:not([type="hidden"]):enabled, textarea:enabled, button:enabled'
  );
  sending = true;
  for (const control of controls) control.disabled = true;
  status.textContent = "Checking your files and submitting…";
  try {
    const response = await fetch(form.action, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-CSRFToken": token }, body: JSON.stringify({ bundle_yaml: manifest.value, files }) });
    await showIntakeResponse(status, response);
  } catch {
    showUnconfirmedIntake(status);
  } finally {
    sending = false;
    for (const control of controls) control.disabled = false;
  }
});
