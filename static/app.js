const byId = (id) => document.getElementById(id);
const fileInput = byId("file");
const sampleInput = byId("sample");
const run = byId("run");
const player = byId("player");
const tabs = [...document.querySelectorAll('[role="tab"]')];
const labels = {summary: "Summary", discussion: "Key discussion", decisions: "Decisions",
  actions: "Action items", open_items: "Open items"};
let file;
let result;
let playerUrl;
let processing = false;

function el(tag, text, className) {
  const child = document.createElement(tag);
  if (text !== undefined) child.textContent = text;
  if (className) child.className = className;
  return child;
}

for (let i = 0; i < 62; i++) {
  const bar = el("i");
  const energy = Math.abs(Math.sin(i * 1.91) * Math.cos(i * .19));
  bar.style.setProperty("--height", (8 + 134 * energy * Math.sin(Math.PI * (i + 2) / 66)) + "px");
  bar.style.setProperty("--opacity", .4 + .6 * energy);
  byId("art-wave").append(bar);
}

function status(text, error = false) {
  byId("status").textContent = text;
  byId("status").classList.toggle("error", error);
}

function selectFile(selection) {
  file = selection;
  sampleInput.value = "";
  byId("file-name").textContent = file?.name || "Choose an audio file";
  run.disabled = !file || processing;
  status(file ? "Ready to analyze." : "Select a file or sample to start.");
}
fileInput.addEventListener("change", () => selectFile(fileInput.files[0]));
sampleInput.addEventListener("change", () => {
  file = undefined;
  fileInput.value = "";
  byId("file-name").textContent = "Choose an audio file";
  run.disabled = !sampleInput.value || processing;
  status(sampleInput.value ? "Ready to analyze." : "Select a file or sample to start.");
});
const drop = byId("drop");
for (const event of ["dragenter", "dragover"]) {
  drop.addEventListener(event, (e) => {e.preventDefault(); if (!processing) drop.classList.add("drag");});
}
for (const event of ["dragleave", "drop"]) {
  drop.addEventListener(event, (e) => {
    e.preventDefault();
    drop.classList.remove("drag");
    if (event === "drop" && !processing && e.dataTransfer.files.length) {
      fileInput.value = "";
      selectFile(e.dataTransfer.files[0]);
    }
  });
}
fetch("/api/samples").then((response) => response.json()).then((records) => {
  const groups = new Map();
  for (const record of records) {
    if (!groups.has(record.kind)) {
      const group = el("optgroup");
      group.label = record.kind === "AMI" ? "AMI public meeting excerpts" : "Controlled demonstrations";
      groups.set(record.kind, group);
      sampleInput.append(group);
    }
    const option = el("option", record.label);
    option.value = record.name;
    groups.get(record.kind).append(option);
  }
}).catch(() => {sampleInput.disabled = true;});

function clock(seconds) {
  const minutes = String(Math.floor(seconds / 60)).padStart(2, "0");
  return minutes + ":" + String(Math.floor(seconds % 60)).padStart(2, "0");
}

function activate(tab, focus = false) {
  for (const candidate of tabs) {
    const selected = candidate === tab;
    candidate.setAttribute("aria-selected", selected);
    candidate.tabIndex = selected ? 0 : -1;
    byId(candidate.getAttribute("aria-controls")).hidden = !selected;
  }
  if (focus) tab.focus();
}
tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => activate(tab));
  tab.addEventListener("keydown", (e) => {
    const indices = {ArrowLeft: (index + tabs.length - 1) % tabs.length,
      ArrowRight: (index + 1) % tabs.length, Home: 0, End: tabs.length - 1};
    if (e.key in indices) {
      e.preventDefault();
      activate(tabs[indices[e.key]], true);
    }
  });
});

function seek(turn) {
  player.currentTime = turn.start;
  player.play().catch(() => {});
}
function evidenceButton(turn, openTranscript) {
  const button = el("button", openTranscript ? clock(turn.start) + " · U" + turn.id : clock(turn.start));
  button.type = "button";
  button.setAttribute("aria-label", "Play evidence U" + turn.id + " at " + clock(turn.start));
  button.addEventListener("click", () => {
    if (openTranscript) {
      activate(byId("tab-transcript"));
      const row = byId("evidence-" + turn.id);
      document.querySelector(".highlight")?.classList.remove("highlight");
      row.classList.add("highlight");
      row.focus();
      row.scrollIntoView({block: "nearest", behavior: "smooth"});
    }
    seek(turn);
  });
  return button;
}
function renderSection(panel, key, evidence, title = true) {
  if (title) panel.append(el("h3", labels[key]));
  const items = result.minutes[key];
  if (!items.length) panel.append(el("p", "No supported entries identified.", "empty"));
  for (const item of items) {
    const turn = evidence.get(item.evidence_id);
    const row = el("div", undefined, "evidence-row");
    const copy = el("div");
    copy.append(el("p", item.text));
    if (key === "actions") copy.append(el("small", "Owner: " + (item.owner || "Unclear") + " · Due: " + (item.due || "Unstated")));
    row.append(copy, evidenceButton(turn, true));
    panel.append(row);
  }
}

function render() {
  const evidence = new Map(result.transcript.map((turn) => [turn.id, turn]));
  byId("recording-meta").textContent = result.name + " · " + clock(result.audio_seconds) + " · " +
    new Set(result.speaker_turns.map((turn) => turn.speaker)).size + " estimated speakers";
  const summary = byId("summary");
  const minutes = byId("minutes");
  const transcript = byId("transcript");
  summary.replaceChildren();
  minutes.replaceChildren();
  transcript.replaceChildren();
  renderSection(summary, "summary", evidence, false);
  for (const key of ["discussion", "decisions", "actions", "open_items"]) renderSection(minutes, key, evidence);
  if (result.withheld.length) minutes.append(el("p",
    result.withheld.length + " model selections withheld because the evidence or commitment was unclear.", "empty"));
  for (const turn of result.transcript) {
    const row = el("div", undefined, "transcript-item");
    row.id = "evidence-" + turn.id;
    row.tabIndex = -1;
    row.append(evidenceButton(turn, false), el("small", "U" + turn.id + " · " + (turn.speaker || "Unclear speaker")), el("p", turn.text));
    transcript.append(row);
  }
  activate(byId("tab-summary"));
  byId("result").hidden = false;
}
byId("analysis").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (processing || (!file && !sampleInput.value)) return;
  processing = true;
  run.disabled = fileInput.disabled = sampleInput.disabled = true;
  status("Analyzing locally. Longer recordings may take a few minutes.");
  const chosen = file;
  const name = chosen?.name || sampleInput.value;
  const sampleUrl = "/samples/" + encodeURIComponent(name);
  try {
    let body = chosen;
    if (!body) {
      const recording = await fetch(sampleUrl);
      if (!recording.ok) throw new Error("The sample could not be loaded.");
      body = await recording.blob();
    }
    const response = await fetch("/api/analyze", {method: "POST", body,
      headers: {"Content-Type": "application/octet-stream", "X-Audio-Name": encodeURIComponent(name)}});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    result = data;
    if (playerUrl) URL.revokeObjectURL(playerUrl);
    playerUrl = chosen ? URL.createObjectURL(chosen) : undefined;
    player.src = playerUrl || sampleUrl;
    render();
    status("Analysis complete.");
  } catch (error) {
    status(error.message || "Analysis could not be completed.", true);
  } finally {
    processing = false;
    run.disabled = fileInput.disabled = sampleInput.disabled = false;
  }
});

function download(contents, type, extension) {
  const url = URL.createObjectURL(new Blob([contents], {type}));
  const link = el("a");
  link.href = url;
  link.download = result.name.replace(/\.[^.]+$/, "") + "-minutes." + extension;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
byId("save-md").addEventListener("click", () => download(result.markdown, "text/markdown", "md"));
byId("save-json").addEventListener("click", () => download(JSON.stringify(result, null, 2), "application/json", "json"));
