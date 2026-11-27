import { EXAMPLES } from "./examples.js";
import { buildDocx, apparatusNote, siglaKey } from "./docx-export.js";

const DOCX_URL = "https://cdn.jsdelivr.net/npm/docx@9.15.1/+esm";
const JSZIP_URL = "https://cdn.jsdelivr.net/npm/jszip@3.10.1/+esm";

const HINTS = {
  bo: "Tibetan script. Compared syllable by syllable; punctuation and tsheg are ignored.",
  sa: "Devanagari or IAST. Compared akṣara by akṣara; spelling variants (anusvāra, र्म्म, visarga) are ignored.",
  zh: "Compared character by character; variant forms (衆 / 眾), punctuation and simplified / traditional are ignored.",
};

const $ = (id) => document.getElementById(id);
// each language has its own workspace (editions, result, status), so switching
// language shows that language's work and hides the others, without losing them
const newWorkspace = () => ({ editions: [], result: null, running: false, status: "", statusError: false, tab: "text" });
const workspaces = { bo: newWorkspace(), sa: newWorkspace(), zh: newWorkspace() };
const state = { engineReady: false, nextId: 1, pending: new Map() };   // pending: run id -> language
const lang = () => document.querySelector('input[name="lang"]:checked').value;
const ws = () => workspaces[lang()];

// ------------------------------------------------------------ worker

const worker = new Worker("worker.js", { type: "module" });
worker.onmessage = ({ data }) => {
  if (data.type === "status") {
    const running = Object.values(workspaces).find((w) => w.running);
    if (running) setStatus(running, data.text);
    else setEngine(data.text);
  } else if (data.type === "ready") {
    state.engineReady = true;
    setEngine("Ready", "ok");
  } else if (data.type === "result") {
    const l = state.pending.get(data.id);
    state.pending.delete(data.id);
    const w = workspaces[l];
    w.running = false;
    w.result = data.result;
    w.tab = "text";
    setStatus(w, `Done in ${data.result.seconds} s.`);
    if (l === lang()) {
      showResult(true);
      updateRunButton();
    }
  } else if (data.type === "error") {
    if (data.id === undefined) {
      setEngine(`Could not start Python: ${data.message}`, "error");
      for (const w of Object.values(workspaces)) if (w.running) { w.running = false; setStatus(w, `Error: ${data.message}`, true); }
    } else {
      const w = workspaces[state.pending.get(data.id)];
      state.pending.delete(data.id);
      w.running = false;
      setStatus(w, `Error: ${data.message}`, true);
    }
    updateRunButton();
  }
};

// the status line under the Merge button belongs to a workspace; it is shown when
// that workspace's language is the selected one
function setStatus(w, text, error = false) {
  w.status = text;
  w.statusError = error;
  if (w === ws()) renderStatus();
}
function renderStatus() {
  const w = ws();
  const el = $("run-status");
  el.textContent = w.status || (w.editions.length < 2 ? "Add 2 or more editions to merge." : "");
  el.classList.toggle("error", w.statusError);
}
worker.postMessage({ type: "init" });

function setEngine(text, kind = "") {
  const el = $("engine-status");
  el.textContent = text;
  el.className = `engine ${kind}`;
}

// ------------------------------------------------------------ language

function updateLanguage() {
  const l = lang();
  $("lang-hint").textContent = HINTS[l];
  for (const el of document.querySelectorAll(".option-list [data-lang]")) {
    el.hidden = el.dataset.lang !== l;
  }
  document.documentElement.lang = l === "bo" ? "bo" : l === "sa" ? "sa" : "zh-Hant";
  document.body.dataset.lang = l;   // the editions' text uses a font made for the script
  // show this language's workspace
  showPasteForm(false);
  renderEditions();
  if (ws().result) showResult(false);
  else $("results").hidden = true;
}
for (const input of document.querySelectorAll('input[name="lang"]')) input.addEventListener("change", updateLanguage);

function options() {
  return {
    validity: $("opt-validity").checked,
    b_v: $("opt-bv").checked,
    rare_characters: $("opt-rare").checked,
  };
}

// ------------------------------------------------------------ editions

function addEdition(name, text, encoding = null) {
  text = text.replace(/^\uFEFF/, "");
  if (!text.trim()) return;
  ws().editions.push({ id: state.nextId++, name, text, encoding });
  renderEditions();
}

// Files are read as UTF-8. Older Chinese files are often in GB18030 (GBK) or Big5, and some
// Windows files in UTF-16: those are recognized and converted, and the page says so.
const COMMON_HANZI = new Set("之不一是人也而以其有大為为無无所者子中如此於于天下生得心法佛時时說说我聞闻諸诸若菩薩萨見见云何");
function hanziScore(text) {
  let score = 0;
  for (const c of text) {
    if (c === "\uFFFD" || (c >= "\uE000" && c <= "\uF8FF")) score -= 5;          // undecodable, private use
    else if (COMMON_HANZI.has(c)) score += 3;
    else if (c >= "\u4E00" && c <= "\u9FFF") score += 1;
  }
  return score;
}
function decodeText(bytes) {
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return { text: new TextDecoder("utf-16le").decode(bytes), encoding: "UTF-16" };
  if (bytes[0] === 0xfe && bytes[1] === 0xff) return { text: new TextDecoder("utf-16be").decode(bytes), encoding: "UTF-16" };
  try {
    return { text: new TextDecoder("utf-8", { fatal: true }).decode(bytes), encoding: null };
  } catch {
    const candidates = ["gb18030", "big5"].map((encoding) => {
      const text = new TextDecoder(encoding).decode(bytes);
      return { text, encoding: encoding === "big5" ? "Big5" : "GB18030", score: hanziScore(text) };
    });
    const best = candidates.sort((a, b) => b.score - a.score)[0];
    if (best.score > 0) return best;
    return { text: new TextDecoder("utf-8").decode(bytes), encoding: "unknown" };
  }
}
const stem = (name) => name.split("/").pop().replace(/\.[^.]+$/, "");
const isTextOrZip = (name) => /\.(txt|zip)$/i.test(name) && !/(^|\/)(__MACOSX|\.)/.test(name);

// files inside a dropped folder (and its subfolders), as File objects with their path
async function filesInEntry(entry) {
  if (entry.isFile) {
    const file = await new Promise((resolve, reject) => entry.file(resolve, reject));
    return [{ file, path: entry.fullPath }];
  }
  const reader = entry.createReader();
  const children = [];
  for (;;) {   // readEntries returns the entries in batches
    const batch = await new Promise((resolve, reject) => reader.readEntries(resolve, reject));
    if (!batch.length) break;
    children.push(...batch);
  }
  return (await Promise.all(children.map(filesInEntry))).flat();
}

// a folder (dropped or chosen): its .txt and .zip files, in path order
async function addFolderFiles(items) {
  const files = items.filter(({ path }) => isTextOrZip(path)).sort((a, b) => a.path.localeCompare(b.path));
  if (!files.length) {
    alert("No .txt or .zip files in this folder.");
    return;
  }
  await addFiles(files.map(({ file }) => file));
}
// text files, or .zip files of text files (each .txt in the zip is one edition, in name order)
async function addFiles(files) {
  for (const file of files) {
    if (/\.zip$/i.test(file.name)) {
      const { default: JSZip } = await import(JSZIP_URL);
      const zip = await JSZip.loadAsync(await file.arrayBuffer());
      const entries = Object.values(zip.files)
        .filter((f) => !f.dir && /\.txt$/i.test(f.name) && !/(^|\/)(__MACOSX|\.)/.test(f.name))
        .sort((a, b) => a.name.localeCompare(b.name));
      if (!entries.length) alert(`${file.name} has no .txt files.`);
      for (const entry of entries) {
        const { text, encoding } = decodeText(await entry.async("uint8array"));
        addEdition(stem(entry.name), text, encoding);
      }
    } else {
      const { text, encoding } = decodeText(new Uint8Array(await file.arrayBuffer()));
      addEdition(stem(file.name), text, encoding);
    }
  }
}

function renderEditions() {
  const list = $("editions");
  list.replaceChildren();
  ws().editions.forEach((edition, i) => {
    const li = document.createElement("li");
    li.className = "edition";

    const name = document.createElement("input");
    name.type = "text";
    name.value = edition.name;
    name.setAttribute("aria-label", `Name of edition ${i + 1}`);
    name.addEventListener("input", () => { edition.name = name.value; });

    const preview = document.createElement("div");
    preview.className = "preview";
    const chars = edition.text.length.toLocaleString();
    const snippet = document.createElement("span");
    snippet.className = "text";
    snippet.textContent = edition.text.trim().slice(0, 120);
    if (i === 0) {
      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = "base";
      badge.title = "The base edition: its reading is kept when the editions are split evenly";
      preview.append(badge);
    }
    preview.append(`${chars} characters · `);
    if (edition.encoding === "unknown") {
      const bad = document.createElement("strong");
      bad.className = "bad-encoding";
      bad.textContent = "not a UTF-8 text file: open it and save it as UTF-8 · ";
      preview.append(bad);
    } else if (edition.encoding) {
      preview.append(`converted from ${edition.encoding} · `);
    }
    preview.append(snippet);

    const tools = document.createElement("div");
    tools.className = "tools";
    tools.append(
      iconButton("↑", `Move ${edition.name} up`, i === 0, () => move(i, -1)),
      iconButton("↓", `Move ${edition.name} down`, i === ws().editions.length - 1, () => move(i, 1)),
      iconButton("✕", `Remove ${edition.name}`, false, () => { ws().editions.splice(i, 1); renderEditions(); }),
    );
    li.append(name, tools, preview);
    list.append(li);
  });
  $("editions-empty").hidden = ws().editions.length > 0;
  updateRunButton();
}

function iconButton(label, title, disabled, onClick) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "icon";
  b.textContent = label;
  b.title = title;
  b.setAttribute("aria-label", title);
  b.disabled = disabled;
  b.addEventListener("click", onClick);
  return b;
}

function move(i, delta) {
  const [edition] = ws().editions.splice(i, 1);
  ws().editions.splice(i + delta, 0, edition);
  renderEditions();
}

$("file-input").addEventListener("change", async (event) => {
  await addFiles([...event.target.files]);
  event.target.value = "";
});
$("folder-input").addEventListener("change", async (event) => {
  await addFolderFiles([...event.target.files].map((file) => ({ file, path: file.webkitRelativePath || file.name })));
  event.target.value = "";
});

// the empty drop area also opens the file chooser when clicked (or with Enter / Space)
$("editions-empty").addEventListener("click", () => $("file-input").click());
$("editions-empty").addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") { event.preventDefault(); $("file-input").click(); }
});

// drag and drop text files onto the editions card
const dropzone = $("editions-card");
dropzone.addEventListener("dragover", (event) => {
  if (![...event.dataTransfer.types].includes("Files")) return;
  event.preventDefault();
  dropzone.classList.add("dragging");
});
dropzone.addEventListener("dragleave", (event) => {
  if (!dropzone.contains(event.relatedTarget)) dropzone.classList.remove("dragging");
});
dropzone.addEventListener("drop", async (event) => {
  event.preventDefault();
  dropzone.classList.remove("dragging");
  // folders are opened (with their subfolders); plain files are added as they are
  const entries = [...event.dataTransfer.items].map((item) => item.webkitGetAsEntry && item.webkitGetAsEntry()).filter(Boolean);
  if (entries.some((entry) => entry.isDirectory)) {
    await addFolderFiles((await Promise.all(entries.map(filesInEntry))).flat());
  } else {
    await addFiles([...event.dataTransfer.files].sort((a, b) => a.name.localeCompare(b.name)));
  }
});

function showPasteForm(show) {
  $("paste-form").hidden = !show;
  $("paste-toggle").setAttribute("aria-expanded", String(show));
  if (show) {
    $("paste-text").focus();
  } else {
    $("paste-name").value = "";
    $("paste-text").value = "";
  }
}
$("paste-toggle").addEventListener("click", () => showPasteForm($("paste-form").hidden));
$("paste-cancel").addEventListener("click", () => showPasteForm(false));
$("paste-form").addEventListener("keydown", (event) => { if (event.key === "Escape") showPasteForm(false); });

$("paste-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const name = $("paste-name").value.trim() || `Edition ${ws().editions.length + 1}`;
  addEdition(name, $("paste-text").value);
  $("paste-name").value = "";
  $("paste-text").value = "";
});

$("example").addEventListener("click", () => {
  ws().editions = [];
  for (const e of EXAMPLES[lang()]) addEdition(e.name, e.text);
});

// remove the editions and the result of the selected language
$("clear").addEventListener("click", () => {
  workspaces[lang()] = newWorkspace();
  renderEditions();
  $("results").hidden = true;
});

// ------------------------------------------------------------ merge

function updateRunButton() {
  const w = ws();
  $("run").disabled = w.running || w.editions.length < 2;
  renderStatus();
}

$("run").addEventListener("click", () => {
  const w = ws();
  const id = state.nextId++;
  state.pending.set(id, lang());
  w.running = true;
  setStatus(w, state.engineReady ? "Aligning and merging the editions…" : "Waiting for Python to load…");
  updateRunButton();
  worker.postMessage({
    type: "run",
    id,
    lang: lang(),
    texts: ws().editions.map((e) => e.text),
    names: ws().editions.map((e) => e.name),
    options: options(),
  });
});

// ------------------------------------------------------------ result

function showResult(scroll) {
  const result = ws().result;
  $("download-status").textContent = "";
  $("results").hidden = false;
  const stat = (value, label, highlight = false) => {
    const div = document.createElement("div");
    div.className = highlight ? "stat highlight" : "stat";
    const strong = document.createElement("strong");
    strong.textContent = value.toLocaleString();
    const span = document.createElement("span");
    span.textContent = label;
    div.append(strong, span);
    return div;
  };
  const real = result.n_differences - result.n_spelling - result.n_punctuation;
  const plural = (n, one, many) => (n === 1 ? one : many);
  $("stats").replaceChildren(
    stat(result.names.length, `${result.language} editions: ${result.names.join(", ")}`),
    stat(real, plural(real, "place where the readings really differ", "places where the readings really differ"), true),
    stat(result.n_spelling, plural(result.n_spelling, "difference only in spelling", "differences only in spelling")),
    stat(result.n_punctuation, plural(result.n_punctuation, "difference only in punctuation or spacing", "differences only in punctuation or spacing")),
  );
  // what the page did automatically (notes) and what to check (warnings)
  const item = (text, kind) => {
    const li = document.createElement("li");
    li.className = kind;
    li.textContent = text;
    return li;
  };
  const notices = [...(result.notes || []).map((t) => item(t, "info")), ...(result.warnings || []).map((t) => item(t, "warn"))];
  $("warnings").replaceChildren(...notices);
  $("warnings").hidden = !notices.length;
  renderResult();
  selectTab(ws().tab);
  if (scroll) $("results").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderResult() {
  const result = ws().result;
  const show = { real: true, spelling: $("show-spelling").checked, punctuation: $("show-punctuation").checked };
  const shownSegment = (s) => s.note && show[s.kind];

  // merged text, with a mark at each difference
  const merged = $("merged");
  merged.replaceChildren();
  result.segments.forEach((segment, i) => {
    if (!shownSegment(segment)) {
      merged.append(document.createTextNode(segment.text));
      return;
    }
    const mark = document.createElement("mark");
    if (segment.kind !== "real") mark.className = segment.kind;
    mark.textContent = segment.text || "∅";
    mark.tabIndex = 0;
    mark.dataset.i = i;
    mark.title = segment.note;
    merged.append(mark);
  });
  $("note").hidden = true;

  // differences table
  const table = $("diff-table");
  table.replaceChildren();
  const head = table.createTHead().insertRow();
  for (const label of ["#", ...result.names]) {
    const th = document.createElement("th");
    th.textContent = label;
    head.append(th);
  }
  const body = table.createTBody();
  const rows = result.differences.filter((d) => show[d.kind]);
  for (const d of rows) {
    const tr = body.insertRow();
    if (d.kind !== "real") tr.className = d.kind;
    const num = tr.insertCell();
    num.textContent = d.row + 1;
    num.className = "row-num";
    d.readings.forEach((reading, j) => {
      const td = tr.insertCell();
      td.textContent = reading.trim() ? reading : "(nothing)";
      if (!reading.trim()) td.classList.add("gap");
      if (j === d.chosen) td.classList.add("chosen");
    });
  }
  const truncated = result.differences.length < result.n_differences;
  $("diff-hint").textContent = (truncated
    ? `Only the first ${result.differences.length.toLocaleString()} differences are listed here (all of them are in the exports). `
    : "") + (rows.length ? "Highlighted: the reading kept in the merged text." : "No differences to show.");
}
for (const id of ["show-spelling", "show-punctuation"]) {
  $(id).addEventListener("change", () => { if (ws().result) renderResult(); });
}

function showNote(mark) {
  for (const m of document.querySelectorAll("#merged mark.active")) m.classList.remove("active");
  mark.classList.add("active");
  const segment = ws().result.segments[Number(mark.dataset.i)];
  // a note looks like: "kept]A,B: kept; C: other;"
  const [kept, rest = ""] = segment.note.split(/\](.*)/s);
  const note = $("note");
  note.replaceChildren();
  // labels in the page font, readings in the font of the script
  const reading = (text) => {
    const span = document.createElement("span");
    text = text.trim();
    span.className = text ? "reading" : "reading none";
    span.textContent = text || "(nothing)";
    return span;
  };
  const title = document.createElement("p");
  title.className = "kept";
  title.append("Kept in the merged text: ", reading(kept));
  if (segment.kind !== "real") {
    const tag = document.createElement("span");
    tag.className = `kind-tag ${segment.kind}`;
    tag.textContent = segment.kind === "spelling" ? "spelling only" : "punctuation only";
    title.append(tag);
  }
  const list = document.createElement("ul");
  for (const part of rest.split(";").map((p) => p.trim()).filter(Boolean)) {
    const li = document.createElement("li");
    const [names, ...text] = part.split(":");
    const who = document.createElement("span");
    who.className = "who";
    who.textContent = names.trim().replace(/,/g, ", ");
    li.append(who, reading(text.join(":")));
    list.append(li);
  }
  const close = document.createElement("button");
  close.type = "button";
  close.className = "note-close";
  close.textContent = "✕";
  close.setAttribute("aria-label", "Close");
  close.addEventListener("click", hideNote);
  note.append(close, title, list);
  note.hidden = false;
  placeNote(mark);
}

// the note opens as a small card right below the selected highlight (or above it,
// if there is no room below), inside the result panel
function placeNote(mark) {
  const note = $("note");
  const panel = $("panel-text").getBoundingClientRect();
  const rect = mark.getBoundingClientRect();
  const width = note.offsetWidth;
  const left = Math.max(8, Math.min(rect.left - panel.left, panel.width - width - 8));
  let top = rect.bottom - panel.top + 8;
  if (rect.bottom + note.offsetHeight + 16 > window.innerHeight && rect.top - note.offsetHeight - 16 > 0) {
    top = rect.top - panel.top - note.offsetHeight - 8;
  }
  note.style.left = `${left}px`;
  note.style.top = `${top}px`;
}

function hideNote() {
  $("note").hidden = true;
  for (const m of document.querySelectorAll("#merged mark.active")) m.classList.remove("active");
}
document.addEventListener("click", (event) => {
  if (!$("note").hidden && !event.target.closest("#note") && event.target.tagName !== "MARK") hideNote();
});
document.addEventListener("keydown", (event) => { if (event.key === "Escape" && !$("note").hidden) hideNote(); });
$("merged").addEventListener("scroll", () => { if (!$("note").hidden) hideNote(); });
window.addEventListener("resize", () => { if (!$("note").hidden) hideNote(); });

$("merged").addEventListener("click", (e) => { if (e.target.tagName === "MARK") showNote(e.target); });
$("merged").addEventListener("keydown", (e) => {
  if (e.target.tagName === "MARK" && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); showNote(e.target); }
});

function selectTab(which) {
  for (const [tab, panel] of [["tab-text", "panel-text"], ["tab-diff", "panel-diff"]]) {
    const selected = tab === `tab-${which}`;
    $(tab).setAttribute("aria-selected", String(selected));
    $(panel).hidden = !selected;
  }
  ws().tab = which;
}
$("tab-text").addEventListener("click", () => selectTab("text"));
$("tab-diff").addEventListener("click", () => selectTab("diff"));

// ------------------------------------------------------------ export

// after a download: the button turns green with a check for a moment, and a line says
// which file was saved
function confirmDownload(button, filename) {
  const status = $("download-status");
  status.classList.remove("error");
  status.textContent = `✓ Saved “${filename}” in your Downloads folder.`;
  button.classList.add("done");
  clearTimeout(button._doneTimer);
  button._doneTimer = setTimeout(() => button.classList.remove("done"), 2500);
}

function download(content, filename, type) {
  const blob = content instanceof Blob ? content : new Blob([content], { type: `${type};charset=utf-8` });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// Word and Markdown are for reading: they follow the "Also show" boxes (real differences
// only by default). TEI, CSV, CollateX JSON and HFML always have every difference.
function includedInReadingExports(segment) {
  return segment.kind === "real" ||
    (segment.kind === "spelling" && $("show-spelling").checked) ||
    (segment.kind === "punctuation" && $("show-punctuation").checked);
}

// Markdown with footnotes (text[^1] ... [^1]: note), the notes written like a printed
// critical apparatus, with only the differences that are included
function markdownFor(result, include) {
  let body = "", notes = "", n = 0;
  for (const segment of result.segments) {
    body += segment.text;
    if (segment.note && include(segment)) {
      n += 1;
      body += `[^${n}]`;
      notes += `[^${n}]: ${apparatusNote(segment, result.names, { punctuation: $("show-punctuation").checked })}\n`;
    }
  }
  return `**Editions:** ${siglaKey(result.names)}\n\n${body}\n\n${notes}`;
}

function baseName() {
  const first = (ws().result.names[0] || "text").replace(/[^\p{L}\p{N}_-]+/gu, "-").replace(/^-+|-+$/g, "");
  return `pydurma-${first || "merged"}`;
}

for (const button of document.querySelectorAll("[data-export]")) {
  button.addEventListener("click", async () => {
    const r = ws().result;
    if (!r) return;
    const name = baseName();
    const kind = button.dataset.export;
    const simple = {
      txt: () => [r.plain, `${name}.txt`, "text/plain"],
      md: () => [markdownFor(r, includedInReadingExports), `${name}.md`, "text/markdown"],
      hfml: () => [r.hfml, `${name}_hfml.txt`, "text/plain"],
      tei: () => [r.tei, `${name}.tei.xml`, "application/xml"],
      collatex: () => [r.collatex, `${name}.json`, "application/json"],
      csv: () => ["\uFEFF" + r.csv, `${name}.csv`, "text/csv"],
    };
    if (simple[kind]) {
      const [content, filename, type] = simple[kind]();
      download(content, filename, type);
      confirmDownload(button, filename);
    }
    if (kind === "docx") {
      const status = $("download-status");
      status.classList.remove("error");
      status.textContent = "Preparing the Word file…";
      try {
        const docx = await import(DOCX_URL);
        const doc = buildDocx(docx, r, `${r.language} text merged from ${r.names.length} editions`, includedInReadingExports,
                              { punctuation: $("show-punctuation").checked });
        download(await docx.Packer.toBlob(doc), `${name}.docx`);
        confirmDownload(button, `${name}.docx`);
      } catch (error) {
        console.error(error);
        status.classList.add("error");
        status.textContent = `Could not make the Word file: ${error.message}`;
      }
    }
  });
}

// don't lose the editions by closing or reloading the page by mistake
window.addEventListener("beforeunload", (event) => {
  if (Object.values(workspaces).some((w) => w.editions.length)) {
    event.preventDefault();
    event.returnValue = "";
  }
});

updateLanguage();
