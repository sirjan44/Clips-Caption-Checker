// TOKEN and NE (English text -> Nepali, from nepali.py) are set in page.html.
const UI_VERSION = 4, $ = id => document.getElementById(id);
let LANG = document.documentElement.lang;
const t = (text, ...a) => (LANG === "ne" && NE[text] || text).replace(/\{(\d)\}/g, (_, i) => a[i]);
let S = null, open_ = null, D = null, flagOn = null, seen = {}, timer, stopAt = null, tab = "issues", filter = "all", media = null;

// ---------------------------------------------------------------- small helpers
function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in e ? e[k] = v : e.setAttribute(k, v);
  e.append(...kids.filter(k => k !== null && k !== undefined && k !== ""));
  return e;
}
function icon(name, more = "") {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), u = document.createElementNS(s.namespaceURI, "use");
  s.setAttribute("class", "i " + more); s.setAttribute("aria-hidden", "true"); u.setAttribute("href", "/ui/icons.svg#" + name);
  s.append(u); return s;
}
function toast(text) {
  $("toast").textContent = text; $("toast").hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => $("toast").hidden = true, 5000);
}
async function api(path, body, raw) {
  let r;
  try {
    r = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "X-Token": TOKEN }, body: raw ? body : JSON.stringify(body) });
  } catch { throw new Error(t("Clips Caption Checker isn't running. Start it again, then reload this page.")); }
  if (r.status === 403) { location.reload(); throw new Error(t("Reloading the page.")); }
  const d = await r.json();
  if (!r.ok) throw new Error(d.error);
  return d;
}
const tryIt = fn => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message); } };
const count = (n, one, many) => t(n === 1 ? one : many, n);
const gloss = n => n === "Main" ? t(n) : n;
const clock = s => `${Math.floor(Math.round(s) / 60)}:${String(Math.round(s) % 60).padStart(2, "0")}`;
const now = () => S?.clips.find(c => c.id === open_);
const issues = c => c.summary ? c.summary.problems + c.summary.review : 0;
const unread = c => !!c.error || !!c.summary?.failed.includes("Read captions (OCR)");
const note = (text, bad) => el("div", { className: "note" + (bad ? " bad" : "") }, icon(bad ? "circle-alert" : "triangle-alert"), el("span", {}, text));
const store = (k, v) => { try { return v === undefined ? localStorage.getItem(k) : localStorage.setItem(k, v); } catch { } };

// ---------------------------------------------------------------- language
function words() {
  document.documentElement.lang = LANG;
  for (const e of document.querySelectorAll("[data-t]")) e.textContent = t(e.dataset.t ||= e.textContent);
  for (const e of document.querySelectorAll(".icon[data-tip]")) { e.dataset.en ||= e.dataset.tip; e.dataset.tip = e.ariaLabel = t(e.dataset.en); }
  $("list").ariaLabel = t("Clips"); $("langBox").ariaLabel = t("Language"); $("fixText").ariaLabel = t("Fix list");
  $("sideGrip").ariaLabel = t("Width of the clip list"); $("issuesGrip").ariaLabel = t("Width of the issue panel");
  $("langEn").ariaPressed = String(LANG === "en"); $("langNe").ariaPressed = String(LANG === "ne");
  $("keys").replaceChildren(...[["J", "Next issue"], ["K", "Previous issue"], ["Space", "Play this part"], ["T", "Mark as a real typo"], ["N", "Mark as not a typo"],
    ["Ctrl Enter", "Check clips"], ["[", "Show or hide the clip list"], ["]", "Show or hide the issue panel"], ["?", "Keyboard shortcuts"]]
    .flatMap(([k, what]) => [el("dt", {}, el("kbd", {}, k)), el("dd", {}, t(what))]));
  rows.clear(); drawList.g = drawGuide.sig = drawEmpty.sig = drawBatch.sig = "";
}
async function setLang(to) {
  if (to === LANG) return;
  await api("/api/settings", { language: to });
  LANG = to; words();
  $("toast").hidden = true;
  const v = $("video"), at = v?.currentTime, keep = flagOn, top = $("panel").scrollTop;
  if (open_ && D) D = await api("/api/clip/" + open_);
  await refresh(); drawView(); notices();
  const f = D && D.flags.find(f => f.key === keep);
  if (f) choose(f, false);
  if (at) jump(at);
  $("panel").scrollTop = top;
}

// ---------------------------------------------------------------- state
async function refresh() {
  clearTimeout(timer);
  try {
    S = await api("/api/state?page");
    if (S.ui !== UI_VERSION) return old();
    offline(false);
    if (open_ && !now()) { open_ = null; D = null; drawView(); }
    drawAll();
    for (const x of S.clips) {          // a check finished: show its new result
      const done = seen[x.id] && !x.status;
      seen[x.id] = x.status;
      if (done && x.id === open_) await openClip(x.id);
    }
    if (!open_ && S.clips.length) await openClip((S.clips.find(c => c.summary) || S.clips[0]).id);
    const c = now();
    if (c && c.duration !== media?.duration) { media = c; drawMap(); }
  } catch (e) { S ? offline(true) : toast(e.message); }
  timer = setTimeout(refresh, S && S.busy ? 800 : 3000);
}
function old() {        // the page is newer than the program behind it
  $("notices").replaceChildren(note("An older version is still running. Close the black Clips Caption Checker window, then start it again.", true));
  timer = setTimeout(refresh, 3000);
}
function offline(yes) {
  if (yes === !!offline.on) return;
  offline.on = yes;
  if (yes) $("notices").replaceChildren(note(t("Clips Caption Checker isn't running. Start it again and this page will carry on."), true));
  else notices();
  drawStatus();
}
async function notices() {
  try { $("notices").replaceChildren(...(await api("/api/notices")).map(n => note(n))); } catch { }
}
function drawAll() { drawList(); drawBatch(); drawEmpty(); drawGuide(); drawStatus(); }
function drawStatus() {
  const end = S.batch && !S.batch.stopped && S.clips.some(c => S.batch.done.includes(c.id));
  const [k, text] = offline.on ? ["off", "Not running"] : S.busy ? ["run", "Processing"] : end ? ["end", "Complete"] : ["", "Ready"];
  $("state").className = k; $("state").lastElementChild.textContent = t(text);
  const checked = S.clips.some(c => c.summary), n = S.clips.reduce((a, c) => a + issues(c) - (c.answered || 0) + (c.typos || 0), 0);      // without the ones marked as not a typo
  $("totals").textContent = [count(S.clips.length, "{0} clip", "{0} clips"), checked ? count(n, "{0} issue", "{0} issues") : ""].filter(Boolean).join(" · ");
}

// ---------------------------------------------------------------- clip queue
const rows = new Map();
function pills(c) {
  const p = (kind, ic, text, spin) => el("span", { className: "pill " + kind }, icon(ic, spin ? "spin" : ""), text);
  if (c.status === "checking") return [p("go", "loader-circle", t("Processing"), true)];
  if (c.status === "stopping") return [p("go", "loader-circle", t("Stopping…"), true)];
  if (c.status === "waiting") return [p("", "clock", t("Waiting"))];
  if (unread(c)) return [p("bad", "circle-x", t("Failed"))];
  if (!c.summary) return [p("", "clock", t("Not checked yet"))];
  // What is left to answer, and what has to be fixed. Issues marked as not a typo are gone.
  const s = c.summary, left = c.left || s, out = [];
  if (c.typos) out.push(p("go", "list-checks", t("{0} to fix", c.typos)));
  if (left.problems) out.push(p("bad", "circle-alert", count(left.problems, "{0} problem", "{0} problems")));
  if (left.review) out.push(p("ask", "triangle-alert", t("{0} to review", left.review)));
  if (!left.problems && !left.review && (c.answered || !s.failed.length)) out.push(p("ok", "circle-check", t(c.answered ? "Reviewed" : "No issues")));
  if (s.failed.length) out.push(p("bad", "circle-x", t("A check failed")));
  return out;
}
function row(c) {
  const live = c.status === "checking" || c.status === "stopping", thumb = el("span", { className: "thumb" });
  c.thumb ? thumb.style.backgroundImage = `url(/thumb/${c.id})` : thumb.append(icon("file-video"));
  return el("li", {},
    el("button", { className: "open", title: c.path, ariaCurrent: String(c.id === open_), "data-focus": "o" + c.id, onclick: tryIt(() => openClip(c.id)) }, thumb,
      el("span", { className: "info" }, el("span", { className: "name" }, c.name),
        el("span", { className: "line" }, c.duration ? el("span", { className: "mono" }, clock(c.duration)) : "", ...pills(c)),
        live ? el("span", { className: "line stage" }) : "", live ? el("span", { className: "bar" }, el("i")) : "",
        c.error ? el("span", { className: "small", style: "color:var(--bad)" }, c.error) : "")),
    c.status ? "" : el("button", { className: "icon x", "data-tip": t("Remove from the list"), ariaLabel: t("Remove {0} from the list", c.name), "data-focus": "x" + c.id,
      onclick: tryIt(() => remove(c)) }, icon("x")));
}
function drawList() {
  const focus = document.activeElement?.dataset?.focus, ids = S.clips.map(c => c.id);
  let changed = ids.join() !== [...rows.keys()].join();
  for (const id of [...rows.keys()]) if (!ids.includes(id)) rows.delete(id);
  for (const c of S.clips) {
    const sig = JSON.stringify([c.name, c.status, c.summary, c.error, c.duration, c.thumb, c.typos, c.left, c.id === open_]);
    if (rows.get(c.id)?.sig !== sig) { rows.set(c.id, { sig, li: row(c) }); changed = true; }
    const li = rows.get(c.id).li, bar = li.querySelector(".bar i");
    if (bar) { bar.style.width = c.progress * 100 + "%"; li.querySelector(".stage").textContent = `${Math.round(c.progress * 100)}% · ${c.stage}`; }
  }
  if (changed) {
    $("list").replaceChildren(...S.clips.map(c => rows.get(c.id).li));
    if (focus) document.querySelector(`[data-focus="${focus}"]`)?.focus({ preventScroll: true });
  }
  const fresh = S.clips.filter(c => !c.summary && !c.status).length, free = S.clips.some(c => !c.status);
  $("clipCount").textContent = S.clips.length;
  $("check").lastElementChild.textContent = t(fresh || !S.clips.length ? "Check clips" : "Check all again");
  $("check").hidden = S.busy && !fresh; $("check").disabled = !free;
  const again = document.querySelector(".again"); if (again) again.disabled = !!now()?.status;
  $("stop").hidden = !S.busy; $("stop").disabled = S.clips.some(c => c.status === "stopping");
  for (const [box, n] of [[$("fixAllN"), S.clips.reduce((a, c) => a + (c.typos || 0), 0)], [$("fixOneN"), now()?.typos || 0]])
    if (box) { box.textContent = n; box.hidden = !n; }
  $("fixAll").disabled = !S.clips.some(c => c.summary);
  $("clear").disabled = !S.clips.length || S.busy;
  $("clear").dataset.tip = t(S.busy ? "Press Stop first" : "Remove every clip from the list");
  const g = JSON.stringify(S.glossaries);
  if (g !== drawList.g) { drawList.g = g; $("glossary").replaceChildren(...S.glossaries.map(n => el("option", { value: n }, gloss(n)))); }
  if (document.activeElement !== $("glossary")) $("glossary").value = S.settings.glossary;
  $("checker").value = S.settings.checker; $("audio").checked = S.settings.audio;
}
async function remove(c) {
  if (c.answered && !await sure(t("Remove this clip?"), t("Your answers for {0} will be lost. The video itself stays where it is.", c.name), t("Remove"))) return;
  await api("/api/remove", { id: c.id }); await refresh();
}

// ---------------------------------------------------------------- batch progress and summary
function drawBatch() {
  const b = S.batch, box = $("batch");
  box.hidden = !b || !S.busy && (!S.clips.some(c => b.done.includes(c.id)) || store("seenBatch") === TOKEN + b.id);
  if (box.hidden) return drawBatch.sig = "";
  if (S.busy) {
    const at = S.clips.find(c => c.status === "checking" || c.status === "stopping"), share = (b.done.length + (at?.progress || 0)) / b.ids.length;
    if (drawBatch.sig !== "run") {
      drawBatch.sig = "run";
      box.replaceChildren(el("div", { className: "row" }, icon("loader-circle", "spin"), el("b"), el("span", { className: "now dim" }), el("span", { className: "mono small" }),
        el("button", { className: "danger", onclick: () => $("stop").click() }, icon("square"), t("Stop"))),
        el("div", { className: "bar", role: "progressbar", ariaLabel: t("Overall progress"), ariaValueMin: "0", ariaValueMax: "100" }, el("i")));
    }
    box.querySelector("b").textContent = t("{0} of {1} clips done", b.done.length, b.ids.length);
    box.querySelector(".now").textContent = at ? `${at.name} · ${at.stage}` : "";
    box.querySelector(".mono").textContent = Math.round(share * 100) + "%";
    box.querySelector(".bar").ariaValueNow = String(Math.round(share * 100));
    box.querySelector(".bar i").style.width = share * 100 + "%";
    box.querySelector("button").disabled = $("stop").disabled;
    return;
  }
  const done = S.clips.filter(c => b.done.includes(c.id)), good = done.filter(c => !unread(c)), bad = done.length - good.length, kinds = {};
  for (const c of good) for (const [k, n] of Object.entries(c.summary?.kinds || {})) kinds[k] = (kinds[k] || 0) + n;
  const total = good.reduce((a, c) => a + issues(c), 0), sig = JSON.stringify([b.id, b.stopped, good.length, bad, kinds]);
  if (sig === drawBatch.sig) return;
  drawBatch.sig = sig;
  box.replaceChildren(el("div", { className: "row" }, icon(b.stopped ? "square" : "circle-check"), el("b", {}, t(b.stopped ? "Stopped" : "Check complete")),
    el("div", { className: "stats" }, el("span", { className: "pill" }, count(good.length, "{0} clip checked", "{0} clips checked")),
      el("span", { className: "pill " + (total ? "bad" : "ok") }, count(total, "{0} issue", "{0} issues")),
      ...Object.entries(kinds).sort((x, y) => y[1] - x[1]).map(([k, n]) => el("span", { className: "pill" }, el("span", { className: "kind" }, t(k)), " " + n)),
      bad ? el("span", { className: "pill bad" }, t("{0} failed", bad)) : ""),
    el("button", { className: "icon", "data-tip": t("Hide this summary"), ariaLabel: t("Hide this summary"), onclick: () => { store("seenBatch", TOKEN + b.id); box.hidden = true; } }, icon("x"))));
}
function drawEmpty() {
  $("empty").hidden = !!S.clips.length;
  if (drawEmpty.sig || S.clips.length) return;
  drawEmpty.sig = 1;
  $("empty").replaceChildren(el("div", { className: "start" }, el("p", { className: "hello" }, t("Welcome"), S.pc ? " " : "", S.pc ? el("b", {}, S.pc) : ""), el("div", { className: "zone", id: "zone" }, icon("file-video"), el("h2", {}, t("Add your first clip")),
    el("p", { className: "dim" }, t("Drag and drop videos here to check your captions.")),
    el("div", { className: "row" }, el("button", { className: "main", onclick: () => $("addFiles").click() }, icon("upload"), t("Browse videos")),
      el("button", { onclick: () => $("addFolder").click() }, icon("folder-plus"), t("Add folder"))),
    el("span", { className: "local" }, icon("lock"), t("Files stay on your device")))));
}

// The guide fills the right side until the first check begins. The issue panel has nothing to show before that.
function drawGuide() {
  const on = !S.busy && !S.clips.some(c => c.summary || c.error), box = $("guide");
  box.hidden = !on; document.body.classList.toggle("guided", on);
  if (!on || drawGuide.sig) return;
  drawGuide.sig = "drawn";
  const tile = (name, more = "") => el("span", { className: "tile " + more }, icon(name));
  const steps = [["folder-plus", "Add clips", "Upload files or drag and drop."], ["book-open", "Select glossary", "Protect names and brand spellings."],
    ["scan-text", "Run caption check", "Scan for potential typos."], ["list-checks", "Review issues", "Confirm or dismiss flagged errors."],
    ["file-down", "Export results", "Save typos with timestamps."]];
  const tips = ["Use clips with clear audio and readable captions.", "Add guest names, brand names, and industry terms to your glossary.",
    "Review flagged errors before exporting.", "Keep your glossary updated for better accuracy."];
  box.ariaLabel = t("Quick start guide");
  box.replaceChildren(
    el("div", { className: "lead" }, tile("scan-text", "go"), el("div", {}, el("h2", {}, "Clips Caption Checker"), el("p", {}, t("Quick start guide")))),
    el("p", { className: "about" }, t("Detect caption errors by comparing on-screen text with spoken audio.")),
    el("p", { className: "safe" }, icon("shield-check"), el("span", {}, t("Your original videos remain untouched."))),
    el("section", {}, el("h3", {}, t("How it works")), el("ol", {}, ...steps.map(([ic, name, text], i) =>
      el("li", {}, tile(ic, i ? "" : "go"), el("div", {}, el("h4", {}, t(name)), el("p", {}, t(text))))))),
    el("section", {}, el("h3", {}, icon("lightbulb"), t("Tips for better results")), el("ul", {}, ...tips.map(x => el("li", {}, icon("check"), el("span", {}, t(x)))))),
    el("section", {}, el("h3", {}, icon("headset"), t("Need help?")),
      el("p", {}, t("For any issues, questions, or suggestions, please open an issue on GitHub.")),
      el("a", { href: "https://github.com/sirjan44/Clips-Caption-Checker/issues", target: "_blank", rel: "noopener noreferrer" }, t("Open an issue"))));
}

// ---------------------------------------------------------------- one clip: the viewer
async function openClip(id) {
  const d = await api("/api/clip/" + id);
  open_ = id; D = d; flagOn = null; stopAt = null;
  drawList(); drawView();
  $("panel").scrollTop = 0;
}
function drawView() {
  const c = media = now();
  $("work").hidden = !c;
  if (!c) return $("viewer").replaceChildren(), $("panel").replaceChildren();
  const meta = D ? [t("{0} captions read in {1} seconds. {2} glossary.", D.captions.length, D.seconds, gloss(D.glossary)),
    D.fps ? t("Times are seconds:frames at {0} per second.", D.fps) : t("Times are seconds:frames.")].join(" ") : t("This clip has not been checked yet.");
  const screen = el("div", { className: "screen" }), flags = D ? D.flags : [];
  $("viewer").replaceChildren(
    el("div", { className: "title" }, el("div", {}, el("h2", {}, c.name), el("p", { className: "dim small" }, meta)),
      el("div", { className: "acts" }, D ? el("button", { onclick: tryIt(() => fixList([c.id])) }, icon("list-checks"), t("Fix list"), el("span", { className: "num2", id: "fixOneN", hidden: true })) : "",
        D ? el("button", { onclick: () => window.open(`/report/${c.id}#${LANG}`, "_blank") }, icon("file-text"), t("Open report")) : "",
        D ? el("button", { className: "again", onclick: tryIt(() => check([c.id])) }, icon("refresh-cw"), t("Check again")) : el("button", { className: "once", onclick: tryIt(() => check([c.id])) }, icon("scan-text"), t("Check this clip")))),
    screen,
    flags.length ? el("div", { className: "moves" }, el("button", { onclick: () => step(-1) }, icon("chevron-left"), t("Previous issue")),
      el("button", { className: "main", id: "part", onclick: playPart }, icon("play"), t("Play this part")),
      el("button", { onclick: () => step(1) }, t("Next issue"), icon("chevron-right"))) : "",
    el("div", { id: "map", className: "map" }), el("div", { className: "clock mono" }, el("span", { id: "at" }), el("span", { id: "length" })));
  drawMap(); drawPanel(); drawList();
  if (D?.gone) still();
  else {
    const video = el("video", { id: "video", controls: true, preload: "auto", playsInline: true, src: "/video/" + c.id });
    video.addEventListener("error", still);
    video.addEventListener("timeupdate", () => { playhead(); if (stopAt !== null && video.currentTime >= stopAt) { stopAt = null; video.pause(); } });
    video.addEventListener("seeked", playhead);
    video.addEventListener("loadedmetadata", () => { if (!video.videoWidth) still(); else drawMap(); });   // sound only: the picture can't be shown
    screen.append(video);
  }
  const first = flags.find(f => f.level === "problem") || flags[0];
  if (first) choose(first, false);
}
function still() {
  // The browser can't play this file, so show the screenshots.
  const p = document.querySelector(".screen");
  if (!p || p.dataset.still) return;
  p.dataset.still = 1;
  const any = !!D?.flags.some(f => f.shot);
  p.classList.toggle("shot", any);
  p.replaceChildren(el("img", { id: "still", alt: t("Frame showing the caption"), hidden: true }),
    el("p", { className: "dim small" }, t(D?.gone ? "The video file is missing." : any ? "This browser can't play this kind of video, so screenshots are shown." : "This browser can't show this video.")));
  if ($("part")) $("part").hidden = true;
  const f = D?.flags.find(f => f.key === flagOn) || D?.flags[0];
  if (f) choose(f, false);
}
const length = () => $("video")?.duration || now()?.duration || 0;
function drawMap() {
  const box = $("map"), all = length();
  if (!box) return;
  box.hidden = box.nextElementSibling.hidden = !all;
  if (!all) return;
  $("length").textContent = clock(all);
  box.title = t("Issues along the clip. Click to jump.");
  box.onclick = e => { if (e.target === box) jump(e.offsetX / box.clientWidth * all); };
  box.replaceChildren(...(D?.screens || []).map(s => el("span", { style: `left:${s.start / all * 100}%;width:${(s.end - s.start) / all * 100}%` })), ...(D ? D.flags : []).map(f => el("button", { className: `${f.level} ${f.answer}` + (f.key === flagOn ? " on" : ""), "data-key": f.key, tabIndex: -1,
    "data-tip": `${f.from} · ${f.text.toUpperCase()}`, ariaLabel: t("{0} to {1}", f.from, f.to), style: `left:${f.start / all * 100}%;width:${(f.end - f.start) / all * 100}%`, onclick: () => choose(f) })),
    el("i", { id: "head" }));
  playhead();
}
function playhead() {
  const v = $("video"), all = length();
  if (!v || !$("head") || !all) return;
  $("head").style.left = v.currentTime / all * 100 + "%";
  const rate = D?.rate || D?.fps;
  if (!rate) return $("at").textContent = clock(v.currentTime);
  const base = Math.max(1, Math.round(rate)), n = Math.round(v.currentTime * rate), s = Math.floor(n / base), two = x => String(x).padStart(2, "0");
  $("at").textContent = (s >= 60 ? Math.floor(s / 60) + ":" : "") + two(s % 60) + ":" + two(n % base);
}
function jump(at) {
  const v = $("video");
  stopAt = null;
  if (!v) return;
  v.pause();
  if (v.readyState) v.currentTime = at; else v.addEventListener("loadedmetadata", () => v.currentTime = at, { once: true });
}
function choose(f, scroll = true) {
  flagOn = f.key;
  document.querySelectorAll(".flag,.map button").forEach(x => x.classList.toggle("on", x.dataset.key === f.key));
  const img = $("still");
  if (img) { img.hidden = !f.shot; if (f.shot) img.src = `/shot/${open_}/${f.shot}`; }
  jump(f.mid);
  if (!scroll) return;
  if (innerWidth <= 860) document.querySelector(".screen").scrollIntoView({ behavior: "smooth", block: "nearest" });
  else document.querySelector(".flag.on")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
}
function step(by) {
  const list = visible();
  if (!list.length) return;
  const i = list.findIndex(f => f.key === flagOn);
  choose(list[i < 0 ? 0 : Math.min(list.length - 1, Math.max(0, i + by))]);
}
function playPart() {
  const f = D?.flags.find(f => f.key === flagOn), v = $("video");
  if (!f || !v) return;
  if (!v.paused) return v.pause();
  v.currentTime = Math.max(0, f.start - 1.5); stopAt = f.end + .7; v.play();
}

// ---------------------------------------------------------------- one clip: the issue panel
const tests = { all: () => true, problem: f => f.level === "problem", review: f => f.level !== "problem", open: f => !f.answer };
const visible = () => {          // in the order the panel shows them
  const list = (D ? D.flags : []).filter(tests[tab === "issues" ? filter : "all"]);
  return [...list.filter(tests.problem), ...list.filter(tests.review)];
};
function drawPanel() {
  const tabs = [["issues", "Issues", D?.flags.length], ["captions", "Captions", D?.captions.length], ["checks", "Checks"]];
  $("tabs").role = "tablist";
  $("tabs").replaceChildren(...tabs.map(([k, name, n]) => el("button", { role: "tab", ariaSelected: String(k === tab), "data-tab": k, tabIndex: k === tab ? 0 : -1,
    onclick: () => { tab = k; drawPanel(); $("panel").scrollTop = 0; },
    onkeydown: e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!d) return; tab = tabs[(tabs.findIndex(x => x[0] === k) + d + 3) % 3][0]; drawPanel(); document.querySelector(`[data-tab=${tab}]`).focus(); } },
    t(name), n ? el("small", {}, String(n)) : "")));
  $("filters").replaceChildren();
  if (!D) {
    const c = now();
    return $("panel").replaceChildren(el("div", { className: "blank" }, icon("scan-text"), el("p", {}, t(c.status ? "The result shows here when the check is done." : "This clip has not been checked yet.")),
      c.status ? "" : el("button", { className: "main", onclick: tryIt(() => check([c.id])) }, icon("scan-text"), t("Check this clip"))));
  }
  if (tab === "captions") return $("panel").replaceChildren(D.captions.length ? el("table", {}, el("tbody", {}, ...D.captions.map(k => el("tr", {},
    el("td", {}, el("button", { className: "time", onclick: () => jump(k.mid) }, k.time)), el("td", { className: "caps" }, k.text),
    el("td", { className: "dim small" }, [k.level === "problem" ? t("Problem.") : k.level ? t("Needs review.") : "", k.note].filter(Boolean).join(" "))))))
    : el("p", { className: "dim" }, t("None found.")));
  if (tab === "checks") return $("panel").replaceChildren(el("table", {}, el("tbody", {}, ...D.steps.map(s => el("tr", {}, el("td", {}, s.name),
    el("td", {}, el("span", { className: "pill " + { ok: "ok", failed: "bad", skipped: "ask" }[s.state] }, t({ ok: "Ran", failed: "Did not run", skipped: "Skipped" }[s.state]))), el("td", { className: "dim small" }, s.detail))))));
  const notes = [];
  if (D.gone) notes.push(note(t("The video is no longer where it was, so it can't be played. The screenshots still work."), true));
  if (D.changed) notes.push(note(t("The video has changed since this check. Press Check again for a fresh result.")));
  for (const s of D.screens || []) notes.push(el("div", { className: "note info" }, icon("file-text"), el("span", {}, t("{0} not checked, {1} to {2}.", t(s.kind), s.from, s.to))));
  // Steps that stopped for the same reason share one message.
  const groups = new Map();
  for (const s of D.steps) if (s.state !== "ok") {
    const why = s.detail.replace(/ \(<.*>\)$/, "").replace(/[.।]$/, ""), k = s.state + why;
    groups.has(k) ? groups.get(k).names.push(s.name) : groups.set(k, { state: s.state, why, names: [s.name] });
  }
  for (const g of groups.values()) notes.push(g.state === "failed"
    ? note(t("Did not run: {0}. Reason: {1}. Mistakes this would find may be missing.", g.names.join(", "), g.why), true)
    : note(t("Skipped: {0}. Reason: {1}.", g.names.join(", "), g.why)));
  if (!D.flags.length) return $("panel").replaceChildren(...notes, D.captions.length
    ? el("div", { className: "blank" }, D.steps.some(s => s.state === "failed") ? "" : icon("circle-check", "ok"), el("p", {}, t("No issues found in {0} captions.", D.captions.length))) : "");
  drawFilters();
  const list = visible(), part = (name, test) => { const x = list.filter(test); return x.length ? [el("h3", {}, t(name)), ...x.map(card)] : []; };
  $("panel").replaceChildren(...notes, ...part("Problems", tests.problem), ...part("Needs review", tests.review),
    list.length ? "" : el("p", { className: "dim" }, t(filter === "open" ? "Every issue is answered." : "Nothing here.")));
}
function drawFilters() {
  $("filters").replaceChildren(...[["all", "All"], ["problem", "Problems"], ["review", "Needs review"], ["open", "Unanswered"]].map(([k, name]) =>
    el("button", { ariaPressed: String(k === filter), onclick: () => { filter = k; drawPanel(); } }, t(name), el("small", {}, String(D.flags.filter(tests[k]).length)))),
    el("span", {}, t("{0} of {1} answered", D.flags.filter(f => f.answer).length, D.flags.length)));
}
async function answer(f, value) {
  const v = f.answer === value ? "" : value, id = open_;
  const sums = await api("/api/answer", { id, key: f.key, value: v }), c = S.clips.find(c => c.id === id);
  f.answer = v;
  if (c) { Object.assign(c, sums); drawList(); drawStatus(); }
  if (id !== open_) return;
  document.querySelector(`.flag[data-key="${CSS.escape(f.key)}"]`)?.replaceWith(card(f));
  const m = document.querySelector(`.map [data-key="${CSS.escape(f.key)}"]`); if (m) m.classList.toggle("fine", v === "fine");
  drawFilters();
}
function card(f) {
  const shown = el("div", { className: "shown", lang: "en" });
  f.shown.forEach((line, i) => {
    if (i) shown.append(" / ");
    line.forEach((w, j) => shown.append(j ? " " : "", w.bad ? el("mark", {}, w.t) : w.t));
  });
  const say = (value, ic, text) => el("button", { ariaPressed: String(f.answer === value), onclick: tryIt(async () => {
    await answer(f, value);
    document.querySelector(`.flag[data-key="${CSS.escape(f.key)}"] .acts button:nth-child(${value === "typo" ? 1 : 2})`)?.focus();
  }) }, icon(ic), text);
  return el("div", { className: `flag ${f.level} ${f.answer}` + (f.key === flagOn ? " on" : ""), "data-key": f.key, onclick: e => { if (!e.target.closest(".acts") && !String(getSelection())) choose(f); } },
    el("div", { className: "line" }, el("button", { className: "time", "data-tip": t("Show this moment") }, t("{0} to {1}", f.from, f.to)),
      el("span", {}, ...f.kind.split(" + ").flatMap((k, i) => [i ? " + " : "", el("span", { className: "kind" }, t(k))]))), shown,
    ...f.why.map((w, i) => el("p", { title: f.english ? f.english[i] : "" }, w)),
    f.hint ? el("p", { className: "dim" }, t("Possibly meant:") + " ", el("b", { lang: "en" }, f.hint)) : "",
    el("div", { className: "acts" }, say("typo", "check", t("Real typo")), say("fine", "x", t("Not a typo")),
      /spelling|name|audio/.test(f.kind) && !/^$|nothing|^\W*$/.test(f.word) && f.word.split(" ").length <= 4
        ? el("button", { className: "text", onclick: tryIt(() => addName(f)) }, icon("book-open"), t("Add to glossary")) : ""));
}
async function addName(f) {
  const name = S.settings.glossary;
  const word = await ask(t("Add to glossary"), t("This goes into the {0} glossary. Spell it the way captions should show it.", gloss(name)), f.word.replace(/^[^\w]+|[^\w]+$/g, ""), t("Add"));
  if (!word) return;
  await api("/api/glossary/add", { name, word });
  toast(t("Added “{0}”. It counts from the next check.", word));
}

// ---------------------------------------------------------------- actions
async function check(ids) { await api("/api/check", { ids }); notices(); await refresh(); if (!D) drawPanel(); }
$("check").onclick = tryIt(() => {
  const free = S.clips.filter(c => !c.status), fresh = free.filter(c => !c.summary);
  return check((fresh.length ? fresh : free).map(c => c.id));
});
$("stop").onclick = tryIt(async () => { await api("/api/stop", {}); await refresh(); if (!D && open_) drawPanel(); });
$("clear").onclick = tryIt(async () => {
  if (!await sure(t("Clear all clips?"), t("This removes every clip from the list, with its results and your answers. Your own videos and the saved reports stay where they are."), t("Clear all"))) return;
  await api("/api/clear", {}); open_ = null; D = null; seen = {}; await refresh(); drawView(); toast(t("All clips cleared."));
});
const pick = kind => tryIt(async () => {
  toast(t("Choose in the window that opens."));
  const r = await api("/api/pick", { kind });
  $("toast").hidden = true;
  if (r.problem) toast(r.problem);
  await refresh();
});
$("addFiles").onclick = pick("files"); $("addFolder").onclick = pick("folder");
$("fixAll").onclick = tryIt(() => fixList(S.clips.map(c => c.id)));
async function fixList(ids) {
  const r = await api("/api/fixlist?" + ids.map(i => "id=" + i).join("&"));
  $("fixInfo").textContent = (r.count ? count(r.count, "{0} caption you marked as a real typo.", "{0} captions you marked as a real typo.") : t("Mark flags as “Real typo” and they appear here."))
    + (r.open ? " " + count(r.open, "{0} flag not answered yet.", "{0} flags not answered yet.") : "");
  $("fixText").value = r.text; $("copyFix").disabled = $("saveFix").disabled = !r.text;
  fixList.name = ids.length === 1 ? S.clips.find(c => c.id === ids[0]).name.replace(/\.\w+$/, "") + " - fix list.txt" : "Fix list.txt";
  $("fixBox").showModal();
  $("fixText").setSelectionRange(0, 0); $("fixText").scrollTop = 0;      // start at the first typo, not the last
}
$("copyFix").onclick = async () => {
  try { await navigator.clipboard.writeText($("fixText").value); } catch { $("fixText").select(); document.execCommand("copy"); }
  $("fixBox").close(); toast(t("Copied."));
};
$("saveFix").onclick = () => {
  const url = URL.createObjectURL(new Blob(["\ufeff" + $("fixText").value.replace(/\n/g, "\r\n")], { type: "text/plain" }));
  el("a", { href: url, download: fixList.name }).click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  $("fixBox").close(); toast(t("Saved to your downloads folder."));
};
const setting = d => tryIt(async () => { try { await api("/api/settings", d()); } finally { await refresh(); notices(); } });
$("glossary").onchange = setting(() => ({ glossary: $("glossary").value }));
$("checker").onchange = setting(() => ({ checker: $("checker").value }));
$("audio").onchange = setting(() => ({ audio: $("audio").checked }));
$("settingsBtn").onclick = tryIt(async () => {
  const { problem: p, review: r } = await api("/api/score");
  $("score").textContent = p[1] + r[1] ? t("Your answers so far: {0} of {1} problems and {2} of {3} review items were real typos.", ...p, ...r)
    : t("Mark flags as “Real typo” or “Not a typo” to see here how accurate the checks are.");
  $("settingsBox").showModal();
});
$("keysBtn").onclick = () => $("keysBox").showModal();
document.querySelectorAll("[data-close]").forEach(b => b.onclick = () => b.closest("dialog").close());

let editing;
$("editGlossary").onclick = tryIt(async () => {
  editing = S.settings.glossary;
  $("glossaryText").value = (await api("/api/glossary?name=" + encodeURIComponent(editing))).text;
  $("glossaryTitle").textContent = t("{0} glossary", gloss(editing)); $("glossaryBox").showModal();
});
$("saveGlossary").onclick = tryIt(async () => {
  await api("/api/glossary", { name: editing, text: $("glossaryText").value });
  $("glossaryBox").close(); toast(t("Saved. It counts from the next check."));
});
$("newGlossary").onclick = tryIt(async () => {
  const name = await ask(t("New glossary"), t("For example, the client's name."), "", t("Create"));
  if (!name) return;
  await api("/api/glossary", { name, text: "", new: true });
  await api("/api/settings", { glossary: name });
  $("glossaryBox").close(); await refresh(); $("editGlossary").onclick();
});
function ask(title, help, value, ok) {
  $("nameTitle").textContent = title; $("nameHelp").textContent = help; $("nameInput").value = value; $("nameOk").textContent = ok;
  $("nameBox").returnValue = ""; $("nameOk").value = "ok"; $("nameBox").showModal(); $("nameInput").select();
  return new Promise(done => $("nameBox").addEventListener("close", () => done($("nameBox").returnValue === "ok" ? $("nameInput").value.trim() : ""), { once: true }));
}
function sure(title, text, ok) {
  const box = $("sureBox");
  $("sureTitle").textContent = title; $("sureText").textContent = text; $("sureOk").textContent = ok;
  box.returnValue = ""; $("sureOk").onclick = () => box.close("ok"); box.showModal();
  return new Promise(done => box.addEventListener("close", () => done(box.returnValue === "ok"), { once: true }));
}

// ---------------------------------------------------------------- panels: width and hiding
for (const [id, side, least, most, usual] of [["side", 1, 264, 420, 304], ["issues", -1, 320, 720, 440]]) {
  const grip = $(id + "Grip"), box = $(id);
  const width = (w, save) => {
    w = Math.round(Math.min(most, Math.max(least, Math.min(w, innerWidth * .5))));
    document.documentElement.style.setProperty(`--${id}-w`, w + "px"); grip.ariaValueNow = String(w);
    if (save) store(id + "Width", w);
  };
  grip.ariaValueMin = String(least); grip.ariaValueMax = String(most);
  width(+store(id + "Width") || (id === "issues" ? Math.max(usual, innerWidth * .27) : usual));
  grip.onpointerdown = e => {
    const x = e.clientX, w = box.offsetWidth;
    grip.setPointerCapture(e.pointerId); grip.classList.add("on");
    grip.onpointermove = m => width(w + (m.clientX - x) * side);
    grip.onpointerup = grip.onpointercancel = () => { grip.onpointermove = null; grip.classList.remove("on"); width(box.offsetWidth, true); };
  };
  grip.ondblclick = () => width(usual, true);
  grip.onkeydown = e => { const d = { ArrowLeft: -16, ArrowRight: 16 }[e.key]; if (d) { e.preventDefault(); width(box.offsetWidth + d * side, true); } };
  const show = yes => { box.hidden = grip.hidden = !yes; $(id + "Rail").hidden = yes; store(id + "Hidden", yes ? "" : "1"); };
  $(id + "Shut").onclick = () => { show(false); $(id + "Open").focus(); };
  $(id + "Open").onclick = () => { show(true); $(id + "Shut").focus(); };
  show(!store(id + "Hidden"));
}

// ---------------------------------------------------------------- tooltips and shortcuts
function tip(e) {
  const on = e.target.closest?.("[data-tip]"), box = $("tip");
  if (!on || e.type === "focusin" && !on.matches(":focus-visible")) return box.hidden = true;
  box.textContent = on.dataset.tip; box.hidden = false;
  const r = on.getBoundingClientRect(), b = box.getBoundingClientRect(), below = r.bottom + 8 + b.height < innerHeight;
  box.style.left = Math.max(8, Math.min(innerWidth - b.width - 8, r.left + r.width / 2 - b.width / 2)) + "px";
  box.style.top = (below ? r.bottom + 6 : r.top - b.height - 6) + "px";
}
addEventListener("mouseover", tip); addEventListener("focusin", tip);
for (const k of ["focusout", "pointerdown", "keydown"]) addEventListener(k, () => $("tip").hidden = true);
addEventListener("keydown", tryIt(async e => {
  if (!S || document.querySelector("dialog[open]") || e.altKey || e.metaKey) return;
  if (e.ctrlKey) { if (e.key === "Enter" && !$("check").disabled && !$("check").hidden) { e.preventDefault(); $("check").click(); } return; }
  const at = e.target;
  if (at.closest("input,textarea,select")) return;
  const f = D?.flags.find(f => f.key === flagOn), k = e.key.toLowerCase();
  if (k === " ") { if (!at.closest("button,video,summary") && f) { e.preventDefault(); playPart(); } return; }
  if (e.repeat && k !== "j" && k !== "k") return;
  if (k === "j") step(1); else if (k === "k") step(-1);
  else if (k === "t" && f) await answer(f, "typo"); else if (k === "n" && f) await answer(f, "fine");
  else if (k === "[") $($("side").hidden ? "sideOpen" : "sideShut").click();
  else if (k === "]" && open_) $($("issues").hidden ? "issuesOpen" : "issuesShut").click();
  else if (k === "?") $("keysBox").showModal();
}));

// ---------------------------------------------------------------- dropping files
const files = e => [...(e.dataTransfer?.types || [])].includes("Files");
let depth = 0;
const hover = yes => { const zone = S && !S.clips.length && $("zone"); zone ? zone.classList.toggle("over", yes) : $("drop").hidden = !yes; if (!yes) $("drop").hidden = true; };
addEventListener("dragenter", e => { if (files(e)) { e.preventDefault(); depth++; hover(true); } });
addEventListener("dragover", e => { if (files(e)) e.preventDefault(); });
addEventListener("dragleave", e => { if (files(e) && --depth <= 0) { depth = 0; hover(false); } });
addEventListener("drop", tryIt(async e => {
  if (!files(e)) return;
  e.preventDefault(); depth = 0; hover(false);
  const entries = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry?.()), loose = [...e.dataTransfer.files], out = [];
  const read = d => new Promise((ok, no) => { const r = d.createReader(), all = []; (function more() { r.readEntries(x => x.length ? (all.push(...x), more()) : ok(all), no); })(); });
  if (entries.some(x => x?.isDirectory)) {
    for (const x of entries) for (const y of x?.isDirectory ? await read(x) : [x]) if (y?.isFile) out.push(await new Promise((ok, no) => y.file(ok, no)));
  } else out.push(...loose);
  const videos = out.filter(f => /\.(mp4|mov|m4v|mkv|webm|avi)$/i.test(f.name) && !f.name.startsWith("._"));
  if (!videos.length) throw new Error(t("There were no videos in what you dropped."));
  for (const [i, f] of videos.entries()) {
    toast(t("Copying {0} ({1} of {2})…", f.name, i + 1, videos.length));
    await api(`/api/upload?name=${encodeURIComponent(f.name)}&stamp=${f.lastModified}`, f, true);
    await refresh();
  }
  toast(count(videos.length, "Added {0} clip.", "Added {0} clips."));
}));

$("langEn").onclick = tryIt(() => setLang("en")); $("langNe").onclick = tryIt(() => setLang("ne"));
words(); refresh(); notices();
