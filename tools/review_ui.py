"""Local blind audio review web UI for verifying flagged ASR references.

Zero external web dependencies (uses Python stdlib http.server).
Features:
- HTML5 audio player with Space (play/pause) and R (replay) shortcuts
- Unlabeled, shuffled model candidates (zero single-model bias)
- Word-level diff highlighting against the original reference
- One-click / hotkey issue tagging (1-6) and Ctrl+Enter to save & advance
- Live resumable CSV persistence directly to patches/<dataset>_verified.csv

Usage:
    python tools/review_ui.py --queue work/perle_queue.json --patch patches/perle_egy_verified.csv --port 8765
"""
import argparse
import csv
import json
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scorer.normalize_egy_tolerant import load_egyptian_doublets

PATCH_FIELDS = ["utt_id", "original_ref", "verified_ref", "issue_type", "notes"]

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Blind Audio Benchmark Reviewer</title>
<style>
  :root {
    --bg: #0f1419; --card: #171e26; --border: #27313d;
    --text: #e6edf3; --muted: #8b949e; --accent: #58a6ff;
    --ok: #3fb950; --warn: #d29922; --bad: #f85149; --purple: #bc8cff;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; background: var(--bg); color: var(--text); }
  .wrap { max-width: 980px; margin: 0 auto; padding: 20px; }
  .top { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
  .title { font-size: 18px; font-weight: 600; }
  .stats { font-size: 13px; color: var(--muted); }
  .bar { height: 6px; background: var(--border); border-radius: 99px; overflow: hidden; margin-bottom: 18px; }
  .bar > div { height: 100%; background: var(--ok); transition: width 0.2s; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px; margin-bottom: 14px; }
  .meta { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; font-size: 13px; color: var(--muted); }
  .tag { display: inline-block; padding: 2px 8px; border-radius: 99px; font-size: 12px; border: 1px solid var(--border); background: #1f2833; color: var(--text); margin-right: 4px; }
  .tag.misaligned { border-color: var(--bad); color: #ff9b95; }
  .tag.translit { border-color: var(--purple); color: #dec4ff; }
  .tag.consensus { border-color: var(--warn); color: #f2cc60; }
  audio { width: 100%; margin: 6px 0 12px; }
  .label { font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); margin-bottom: 6px; }
  .rtl-box {
    direction: rtl; unicode-bidi: plaintext; text-align: right;
    font-size: 20px; line-height: 1.75; padding: 12px 14px;
    background: #10161d; border: 1px solid var(--border); border-radius: 8px;
    font-family: "Noto Sans Arabic", "Segoe UI", Tahoma, sans-serif;
  }
  .cand {
    margin-bottom: 8px;
  }
  .cand-hdr { display: flex; justify-content: space-between; font-size: 12px; color: var(--muted); margin-bottom: 4px; direction: ltr; }
  .diff-ins { background: rgba(63, 185, 80, 0.22); color: #9be9a8; border-radius: 4px; padding: 0 3px; }
  textarea {
    width: 100%; min-height: 82px; direction: rtl; unicode-bidi: plaintext; text-align: right;
    font-size: 20px; line-height: 1.7; padding: 12px 14px;
    background: #0d1218; color: var(--text); border: 1px solid var(--accent); border-radius: 8px;
    font-family: "Noto Sans Arabic", "Segoe UI", Tahoma, sans-serif; resize: vertical;
  }
  input[type="text"] {
    width: 100%; padding: 8px 10px; background: #0d1218; color: var(--text);
    border: 1px solid var(--border); border-radius: 6px; font-size: 14px; margin-top: 8px;
  }
  .btn-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  button {
    padding: 8px 13px; border-radius: 7px; border: 1px solid var(--border);
    background: #212b36; color: var(--text); cursor: pointer; font-size: 13px; font-weight: 500;
  }
  button:hover { border-color: var(--accent); }
  button.active { background: var(--accent); color: #081018; border-color: var(--accent); font-weight: 600; }
  button.primary { background: var(--ok); color: #061409; border-color: var(--ok); font-weight: 600; }
  button.danger { border-color: var(--bad); color: #ff9b95; }
  .nav { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 14px; }
  .hint { font-size: 12px; color: var(--muted); margin-top: 10px; }
  select { background: #212b36; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 6px 10px; font-size: 13px; }
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div class="title" id="hdr-title">Blind Audio Reviewer</div>
    <div class="stats" id="hdr-stats">Loading...</div>
    <div>
      <select id="filter-mode">
        <option value="high_unreviewed">High-signal unreviewed</option>
        <option value="unreviewed">All unreviewed</option>
        <option value="all">All flagged</option>
        <option value="edited">Edited only</option>
      </select>
    </div>
  </div>
  <div class="bar"><div id="prog-bar" style="width:0%"></div></div>

  <div class="card" id="main-card">
    <div class="meta">
      <div><strong id="clip-id"></strong> <span id="clip-pos"></span></div>
      <div id="clip-tags"></div>
    </div>

    <audio id="player" controls preload="auto"></audio>

    <div class="label">Original Reference (Official)</div>
    <div class="rtl-box" id="orig-ref"></div>

    <div class="label" style="margin-top:14px;">Blind Model Candidates (shuffled, unlabeled - reference only, edit minimally below)</div>
    <div id="cand-list"></div>

    <div class="label" style="margin-top:14px;">Verified Transcript (Editable)</div>
    <textarea id="ver-ref"></textarea>
    <input type="text" id="notes" placeholder="Optional note (e.g., speaker says 'system' in English)..." />

    <div class="btn-row" id="issue-btns">
      <button data-type="verified_ok">[1] Keep Original</button>
      <button data-type="typo">[2] Typo / Wrong Word</button>
      <button data-type="en_translit">[3] EN Transliteration</button>
      <button data-type="misaligned">[4] Misaligned</button>
      <button data-type="mixed">[5] Mixed</button>
      <button data-type="drop_corrupted" class="danger">[6] Drop Corrupted</button>
      <button id="btn-reset" style="margin-left:auto;">Reset to Original</button>
    </div>

    <div class="nav">
      <div>
        <button id="btn-prev">Prev</button>
        <button id="btn-next">Skip / Next</button>
      </div>
      <button id="btn-save" class="primary">Save & Next (Ctrl+Enter)</button>
    </div>
    <div class="hint">Shortcuts (outside text box): <b>Space</b> play/pause, <b>R</b> replay, <b>1-6</b> select issue type, <b>Ctrl+Enter</b> save &amp; next.</div>
  </div>
</div>

<script>
let STATE = { queue: null, patches: {}, doublets: {}, filtered: [], pos: 0, issueType: "verified_ok" };

function esc(s) {
  return s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function splitTokens(s) {
  return s.normalize("NFKC")
    .replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه").replace(/ـ/g, "")
    .replace(/[٠-٩]/g, d => String(d.charCodeAt(0) - 0x0660))
    .replace(/[۰-۹]/g, d => String(d.charCodeAt(0) - 0x06F0))
    .toLowerCase()
    .replace(/['’‘`]/g, "")
    .replace(/\p{Mn}/gu, "")
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/([\u0621-\u064A])([a-z])/g, "$1 $2")
    .replace(/([a-z])([\u0621-\u064A])/g, "$1 $2")
    .split(/\s+/)
    .filter(Boolean);
}

function expandDoublet(tok) {
  if (STATE.doublets[tok]) return STATE.doublets[tok].split(/\s+/);
  if (tok.startsWith("و") && STATE.doublets[tok.slice(1)]) return ("و" + STATE.doublets[tok.slice(1)]).split(/\s+/);
  return [tok];
}

function highlightDiff(orig, cand) {
  const oToks = splitTokens(orig).flatMap(expandDoublet);
  const rawWords = cand.split(/\s+/).filter(Boolean);
  const cToks = [];
  const cWordIdx = [];
  rawWords.forEach((w, idx) => {
    const parts = splitTokens(w).flatMap(expandDoublet);
    if (!parts.length) { cToks.push(""); cWordIdx.push(idx); }
    else parts.forEach(p => { cToks.push(p); cWordIdx.push(idx); });
  });
  // Exact LCS alignment between oToks and cToks
  const m = oToks.length, n = cToks.length;
  const dp = Array.from({ length: m + 1 }, () => new Int32Array(n + 1));
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      dp[i][j] = (oToks[i] === cToks[j]) ? 1 + dp[i + 1][j + 1] : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }
  const matchedTok = new Array(n).fill(false);
  let i = 0, j = 0;
  while (i < m && j < n) {
    if (oToks[i] === cToks[j]) { matchedTok[j] = true; i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]) i++;
    else j++;
  }
  const wordDiff = new Array(rawWords.length).fill(false);
  for (let k = 0; k < n; k++) {
    if (cToks[k] && !matchedTok[k]) wordDiff[cWordIdx[k]] = true;
  }
  return rawWords.map((w, idx) => wordDiff[idx] ? `<span class="diff-ins">${esc(w)}</span>` : esc(w)).join(" ");
}

function isHighSignal(it) {
  return it.reasons.some(r => r.startsWith("likely_misaligned") || r.startsWith("en_translit") || r.startsWith("consensus_"));
}

function rebuildFilter(keepId = null) {
  const mode = document.getElementById("filter-mode").value;
  const items = STATE.queue.items;
  STATE.filtered = items.filter(it => {
    const p = STATE.patches[it.utt_id];
    if (mode === "high_unreviewed") return !p && isHighSignal(it);
    if (mode === "unreviewed") return !p;
    if (mode === "edited") return p && p.issue_type !== "verified_ok";
    return true;
  });
  if (keepId) {
    const idx = STATE.filtered.findIndex(x => x.utt_id === keepId);
    STATE.pos = idx >= 0 ? idx : Math.min(STATE.pos, Math.max(0, STATE.filtered.length - 1));
  } else {
    STATE.pos = Math.min(STATE.pos, Math.max(0, STATE.filtered.length - 1));
  }
}

function setIssueType(t) {
  STATE.issueType = t;
  document.querySelectorAll("#issue-btns button[data-type]").forEach(b => {
    b.classList.toggle("active", b.dataset.type === t);
  });
  if (t === "drop_corrupted") {
    document.getElementById("ver-ref").value = "DROP_CORRUPTED";
  }
}

function updateHeader() {
  const total = STATE.queue.flagged_clips;
  const reviewed = Object.keys(STATE.patches).length;
  const edited = Object.values(STATE.patches).filter(p => p.issue_type !== "verified_ok").length;
  document.getElementById("hdr-title").textContent = `Blind Audit: ${STATE.queue.dataset} (${STATE.queue.split})`;
  document.getElementById("hdr-stats").textContent =
    `Reviewed: ${reviewed} / ${total} (${edited} modified) | Auto-skipped clean: ${STATE.queue.skipped_exact_match + STATE.queue.skipped_doublet_only}`;
  document.getElementById("prog-bar").style.width = `${total ? (100 * reviewed / total).toFixed(1) : 100}%`;
}

function render() {
  updateHeader();
  if (!STATE.filtered.length) {
    document.getElementById("clip-id").textContent = "All items in this view are reviewed!";
    document.getElementById("clip-pos").textContent = "";
    document.getElementById("clip-tags").innerHTML = "";
    document.getElementById("orig-ref").textContent = "";
    document.getElementById("cand-list").innerHTML = "";
    document.getElementById("ver-ref").value = "";
    return;
  }
  const it = STATE.filtered[STATE.pos];
  const existing = STATE.patches[it.utt_id];
  document.getElementById("clip-id").textContent = it.utt_id;
  document.getElementById("clip-pos").textContent = `(${STATE.pos + 1} / ${STATE.filtered.length})`;
  document.getElementById("clip-tags").innerHTML = it.reasons.map(r => {
    let cls = "tag";
    if (r.includes("misaligned")) cls += " misaligned";
    else if (r.includes("translit")) cls += " translit";
    else if (r.includes("consensus")) cls += " consensus";
    return `<span class="${cls}">${esc(r)}</span>`;
  }).join("") + `<span class="tag">avg WER ${it.mean_wer_pct}%</span>`;

  const player = document.getElementById("player");
  player.src = `/audio/${encodeURIComponent(it.utt_id)}`;
  player.load();

  document.getElementById("orig-ref").textContent = it.original_ref;
  const verBox = document.getElementById("ver-ref");
  verBox.value = existing ? existing.verified_ref : it.original_ref;
  document.getElementById("notes").value = existing ? existing.notes : "";

  if (existing) {
    setIssueType(existing.issue_type);
  } else if (it.reasons.includes("en_translit")) {
    setIssueType("en_translit");
  } else if (it.reasons.includes("likely_misaligned")) {
    setIssueType("misaligned");
  } else {
    setIssueType("verified_ok");
  }

  const candDiv = document.getElementById("cand-list");
  candDiv.innerHTML = "";
  const letters = "ABCDEFGH";
  it.candidates.forEach((c, idx) => {
    const box = document.createElement("div");
    box.className = "rtl-box cand";
    box.innerHTML = `<div class="cand-hdr"><span>Option ${letters[idx] || idx + 1}</span></div><div>${highlightDiff(it.original_ref, c)}</div>`;
    candDiv.appendChild(box);
  });
}

async function saveCurrent() {
  if (!STATE.filtered.length) return;
  const it = STATE.filtered[STATE.pos];
  const verified_ref = document.getElementById("ver-ref").value.trim();
  const notes = document.getElementById("notes").value.trim();
  let issue_type = STATE.issueType;
  if (verified_ref === it.original_ref && issue_type !== "drop_corrupted") {
    issue_type = "verified_ok";
  }
  const payload = { utt_id: it.utt_id, original_ref: it.original_ref, verified_ref, issue_type, notes };
  const resp = await fetch("/api/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) { alert("Save failed"); return; }
  STATE.patches[it.utt_id] = payload;
  const mode = document.getElementById("filter-mode").value;
  if (mode === "unreviewed" || mode === "high_unreviewed") {
    rebuildFilter();
  } else {
    STATE.pos = Math.min(STATE.pos + 1, STATE.filtered.length - 1);
  }
  render();
}

document.querySelectorAll("#issue-btns button[data-type]").forEach(b => {
  b.onclick = () => setIssueType(b.dataset.type);
});
document.getElementById("btn-reset").onclick = () => {
  if (!STATE.filtered.length) return;
  document.getElementById("ver-ref").value = STATE.filtered[STATE.pos].original_ref;
  setIssueType("verified_ok");
};
document.getElementById("btn-prev").onclick = () => {
  if (STATE.pos > 0) { STATE.pos--; render(); }
};
document.getElementById("btn-next").onclick = () => {
  if (STATE.pos < STATE.filtered.length - 1) { STATE.pos++; render(); }
};
document.getElementById("btn-save").onclick = saveCurrent;
document.getElementById("filter-mode").onchange = () => { rebuildFilter(); render(); };

document.addEventListener("keydown", e => {
  if (e.ctrlKey && e.key === "Enter") { e.preventDefault(); saveCurrent(); return; }
  const tag = document.activeElement.tagName;
  if (tag === "TEXTAREA" || tag === "INPUT") return;
  const player = document.getElementById("player");
  if (e.code === "Space") { e.preventDefault(); player.paused ? player.play() : player.pause(); }
  else if (e.key === "r" || e.key === "R") { e.preventDefault(); player.currentTime = 0; player.play(); }
  else if (e.key === "1") setIssueType("verified_ok");
  else if (e.key === "2") setIssueType("typo");
  else if (e.key === "3") setIssueType("en_translit");
  else if (e.key === "4") setIssueType("misaligned");
  else if (e.key === "5") setIssueType("mixed");
  else if (e.key === "6") setIssueType("drop_corrupted");
});

async function init() {
  const resp = await fetch("/api/state");
  const data = await resp.json();
  STATE.queue = data.queue;
  STATE.patches = data.patches;
  STATE.doublets = data.doublets || {};
  rebuildFilter();
  render();
}
init();
</script>
</body>
</html>
"""


def load_patches(patch_path: Path) -> dict[str, dict]:
    patches = {}
    if not patch_path.is_file():
        return patches
    with patch_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            patches[row["utt_id"]] = row
    return patches


def save_patches(patch_path: Path, patches: dict[str, dict]) -> None:
    patch_path.parent.mkdir(parents=True, exist_ok=True)
    with patch_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=PATCH_FIELDS)
        writer.writeheader()
        for uid in sorted(patches.keys()):
            writer.writerow({k: patches[uid].get(k, "") for k in PATCH_FIELDS})


def make_handler(queue: dict, patch_path: Path):
    audio_by_id = {it["utt_id"]: Path(it["audio_path"]) for it in queue["items"]}
    patches = load_patches(patch_path)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _send_json(self, obj, code=200):
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path == "/":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if parsed.path == "/api/state":
                self._send_json({"queue": queue, "patches": patches, "doublets": load_egyptian_doublets()})
                return

            if parsed.path.startswith("/audio/"):
                from urllib.parse import unquote
                uid = unquote(parsed.path[len("/audio/"):])
                ap = audio_by_id.get(uid)
                if not ap or not ap.is_file():
                    self.send_error(404, "Audio not found")
                    return
                raw = ap.read_bytes()
                ctype = mimetypes.guess_type(str(ap))[0] or "audio/wav"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                self.wfile.write(raw)
                return

            self.send_error(404)

        def do_POST(self):
            if self.path == "/api/save":
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                patches[body["utt_id"]] = {k: str(body.get(k, "")) for k in PATCH_FIELDS}
                save_patches(patch_path, patches)
                self._send_json({"ok": True, "reviewed": len(patches)})
                return
            self.send_error(404)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--patch", type=Path, required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    queue = json.loads(args.queue.read_text(encoding="utf-8"))
    server = ThreadingHTTPServer((args.host, args.port), make_handler(queue, args.patch))
    print(f"Blind Audio Reviewer running at http://{args.host}:{args.port}")
    print(f"Queue: {args.queue} ({queue['flagged_clips']} flagged clips) -> Patch: {args.patch}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
