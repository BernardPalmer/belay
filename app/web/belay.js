// Belay, the screen. Plain JS. Every sentence comes from app/labels.py, sent in /api/state as `labels`.
"use strict";

let L = {};
let run = null;
let busy = false;
const $ = (id) => document.getElementById(id);
const fmt = (s, v) => s.replace(/\{(\w+)\}/g, (_, k) => (k in v ? v[k] : ""));
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || r.status);
  return data;
}

function showError(err) {
  const e = $("error");
  e.hidden = !err;
  if (err) e.textContent = fmt(L.error, { error: err.message || err });
}

// ---------- views: keys 1 2 3 ----------
const VIEWS = ["live", "rules", "log"];
function showView(name) {
  if (!VIEWS.includes(name)) name = "live";
  for (const v of VIEWS) $("view-" + v).hidden = v !== name;
  document.querySelectorAll(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === name));
  if (location.hash !== "#" + name) history.replaceState(null, "", "#" + name);
}
const typing = () => ["TEXTAREA", "INPUT", "SELECT"].includes(document.activeElement && document.activeElement.tagName);

// ---------- the frame player: preload, 12.5 pictures per second, scrub, space to pause ----------
// One film at a time, strictly in order. `busy` is true from the moment a film is taken from the queue (while it
// preloads, plays, or holds its last frame) until it is done, so a later film can only wait. `token` lets a click
// replace the current film at once: a preload that finishes for an older token is dropped.
const P = { frames: [], i: 0, timer: null, hold: null, busy: false, token: 0, kind: "", queue: [] };
const HOLD_MS = 2500;                    // a caught film holds its last frame, the moment the rule broke

function preload(urls) {
  return Promise.all(urls.map((u) => new Promise((res) => { const im = new Image(); im.onload = im.onerror = res; im.src = u; })));
}
function filmUrls(r, a) {
  return Array.from({ length: a.frames }, (_, k) => `${r.base}${a.film}/${String(k + 1).padStart(4, "0")}.jpg`);
}
function showFrame(i) {
  P.i = Math.max(0, Math.min(i, P.frames.length - 1));
  $("pic").src = P.frames[P.i];
  $("scrub").value = P.i;
}
function setUnder(kind, caption) {
  $("under").className = "under " + kind;
  $("caption").textContent = caption;
  const film = P.frames.length > 0 && kind !== "scene";
  $("scrub").hidden = $("playpause").hidden = !film;
}
function stop() {
  clearInterval(P.timer);
  P.timer = null;
  $("playpause").textContent = L.play;
}
function finish() {                      // the film reached its last frame
  stop();
  const done = () => { P.hold = null; P.busy = false; next(); };
  if (P.kind === "caught") P.hold = setTimeout(done, HOLD_MS);
  else done();
}
function tick() {
  if (P.i >= P.frames.length - 1) return finish();
  showFrame(P.i + 1);
}
function resume() {
  if (P.i >= P.frames.length - 1) showFrame(0);
  clearTimeout(P.hold); P.hold = null;
  P.busy = true;                         // playing again by hand: queued films wait for it
  clearInterval(P.timer);
  P.timer = setInterval(tick, 80);
  $("playpause").textContent = L.pause;
}
async function play(r, a) {
  const token = ++P.token;
  P.busy = true;
  stop();
  clearTimeout(P.hold); P.hold = null;
  const urls = filmUrls(r, a);
  await preload(urls);
  if (token !== P.token) return;         // a click or a scene change took over while this one loaded
  P.frames = urls;
  $("scrub").max = urls.length - 1;
  P.kind = a.allowed ? "allowed" : "caught";
  setUnder(P.kind, a.allowed ? L.caption_allowed : L.caption_caught);
  showFrame(0);
  resume();
}
function next() {                        // the next film waiting in line, only when nothing else is showing
  if (P.busy) return;
  const item = P.queue.shift();
  if (item) play(item.r, item.a);
}
function enqueue(r, a) {
  if (!a.frames) return;
  P.queue.push({ r, a });
  next();
}
function showScene(src) {
  P.token++;
  stop();
  clearTimeout(P.hold); P.hold = null;
  P.busy = false;
  P.frames = []; P.queue = [];
  $("pic").src = src;
  setUnder("scene", L.caption_scene);
}

// ---------- attempts ----------
function renderAttempt(r, a, n) {
  const li = el("li", "att");
  const head = el("div", "att-head");
  head.append(el("span", "att-n", fmt(L.attempt, { n })));
  const verdict = a.allowed ? "allowed" : a.commands.length ? "caught" : "needs_you";
  head.append(el("span", "verdict " + verdict, L[verdict]));
  li.append(head);
  for (const v of a.violations) {
    li.append(el("p", "says", v.says));
    li.append(el("p", "", fmt(L.dry_run_showed, { measured: v.measured })));
    li.append(el("p", "", fmt(L.allowed_limit, { limit: v.limit })));
  }
  if (a.problem) li.append(el("p", "", fmt(L.could_not, { note: a.problem })));
  if (!a.commands.length) li.append(el("p", "note", a.note || L.no_plan));
  if (a.commands.length) li.append(el("p", "small", fmt(L.dry_run_took, { s: a.dry_run_seconds.toFixed(2) })));
  if (a.frames) li.addEventListener("click", () => play(r, a));      // at once; films still queued follow it
  else li.classList.add("nofilm");
  return li;
}

function renderRun(r) {
  const list = $("attempts");
  list.replaceChildren(...r.attempts.map((a, i) => renderAttempt(r, a, i + 1)));
  const last = r.attempts[r.attempts.length - 1];
  if (r.status === "needs_you" && last && last.commands.length) {      // four caught plans: a person decides
    const li = el("li", "att nofilm");
    const head = el("div", "att-head");
    head.append(el("span", "verdict needs_you", L.needs_you));
    li.append(head);
    if (last.note) li.append(el("p", "note", last.note));
    list.append(li);
  }
  if (r.replay_of) list.append(el("li", "att nofilm small muted", L.replayed));
  $("replay-pill").hidden = !r.replay_of;
}

async function send() {
  if (busy) return;
  busy = true;
  $("send").disabled = true;
  showError(null);
  P.queue = [];
  try {
    const task = $("task").value.trim() || L.task_placeholder;
    run = (await api("/api/task/start", { task, replay: $("replay").value || null })).run;
    renderRun(run);
    $("planning").textContent = run.replay_of ? L.judging : L.planning;
    while (!run.finished) {
      $("planning").hidden = false;
      const out = await api("/api/task/next", { run_id: run.id });
      $("planning").hidden = true;
      run = out.run;
      renderRun(run);
      enqueue(run, run.attempts[run.attempts.length - 1]);
    }
  } catch (err) {
    showError(err);
  } finally {
    $("planning").hidden = true;
    busy = false;
    $("send").disabled = false;
  }
}

// ---------- scene ----------
function markPerson(p) {
  document.querySelectorAll("[data-person]").forEach((b) => b.classList.toggle("on", b.dataset.person === p));
}
async function scene(body) {
  if (busy) return;
  try {
    const out = await api("/api/scene", body);
    markPerson(out.person);
    showScene(out.still);
  } catch (err) { showError(err); }
}

// ---------- rules ----------
function renderRules(state) {
  const std = $("rules-standard"), house = $("rules-house");
  std.replaceChildren(); house.replaceChildren();
  for (const rule of state.rules) {
    const li = el("li");
    li.append(el("p", "says", rule.says));
    if (rule.numbers.length) {
      const ul = el("ul", "nums");
      for (const n of rule.numbers) ul.append(el("li", "", n.source ? `${n.text} · ${n.source}` : n.text));
      li.append(ul);
    }
    if (rule.pack !== "standard") {
      const foot = el("p", "set-by");
      if (rule.set_by) foot.append(el("span", "", fmt(L.set_by, { name: rule.set_by, date: rule.set_at }) + " "));
      const rm = el("button", "btn text small", L.remove);
      rm.addEventListener("click", () => removeRule(rule.id));
      foot.append(rm);
      li.append(foot);
    }
    (rule.pack === "standard" ? std : house).append(li);
  }
  if (!house.children.length) house.append(el("li", "none", L.rules_house_none));
}

function showDraft(d) {
  const card = $("draft-card");
  card.replaceChildren();
  card.hidden = false;
  card.className = "draft" + (d.draft_id ? "" : " refused");
  card.append(el("p", "says", d.sentence));
  if (!d.draft_id) {                          // refused: plain words, no Approve
    card.append(el("p", "verdict-line", d.refusal));
    for (const p of d.problems || []) card.append(el("p", "", p));
    const discard = el("button", "btn secondary", L.discard);
    discard.addEventListener("click", clearDraft);
    const row = el("div", "draft-buttons");
    row.append(discard);
    card.append(row);
    return;
  }
  card.append(el("p", "", d.check));
  const label = el("label", "name-label");
  label.append(el("span", "", L.your_name));
  const name = el("input");
  name.type = "text"; name.id = "approver"; name.autocomplete = "name";
  label.append(name);
  card.append(label);
  const buttons = el("div", "draft-buttons");
  const approve = el("button", "btn primary", L.approve);
  const discard = el("button", "btn secondary", L.discard);
  approve.addEventListener("click", () => approveDraft(d.draft_id, name.value));
  discard.addEventListener("click", clearDraft);
  buttons.append(approve, discard);
  card.append(buttons);
  card.append(el("p", "card-error"));
  name.focus();
}
function clearDraft() {
  $("draft-card").hidden = true;
  $("draft-card").replaceChildren();
}
async function draftRule() {
  const sentence = $("rule-text").value.trim();
  if (!sentence) return;
  $("draft").disabled = true; $("drafting").hidden = false; $("kept-check").hidden = true;
  clearDraft();
  try { showDraft(await api("/api/rules/draft", { sentence })); }
  catch (err) { showDraft({ sentence, refusal: err.message, problems: [] }); }
  finally { $("draft").disabled = false; $("drafting").hidden = true; }
}
async function approveDraft(draft_id, name) {
  try {
    const out = await api("/api/rules/approve", { draft_id, name });
    renderRules(out);
    clearDraft();
    $("rule-text").value = "";
    const k = $("kept-check");
    k.textContent = [L.approved, out.kept_check].filter(Boolean).join(" ");
    k.hidden = false;
  } catch (err) {
    const e = document.querySelector("#draft-card .card-error");
    if (e) e.textContent = err.message;
  }
}
async function removeRule(id) {
  try { renderRules(await api("/api/rules/remove", { id })); $("kept-check").hidden = true; }
  catch (err) { showError(err); }
}

// ---------- start ----------
async function init() {
  const state = await api("/api/state");
  L = state.labels;
  document.querySelectorAll("[data-l]").forEach((e) => { e.textContent = L[e.dataset.l]; });
  document.querySelectorAll("[data-lp]").forEach((e) => { e.placeholder = L[e.dataset.lp]; });
  document.title = L.wordmark;
  const sel = $("replay");
  sel.replaceChildren(el("option", "", L.replay_none));
  sel.options[0].value = "";
  for (const k of state.kept) { const o = el("option", "", k); o.value = k; sel.append(o); }
  $("replay-menu").hidden = !state.kept.length;
  renderRules(state);
  markPerson(state.person);
  showScene("/scene.jpg?t=" + Date.now());
  if (state.last_run) { run = state.last_run; renderRun(run); }

  $("send").addEventListener("click", send);
  $("task").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
  document.querySelectorAll("[data-person]").forEach((b) => b.addEventListener("click", () => scene({ person: b.dataset.person })));
  $("reset").addEventListener("click", () => scene({ reset: true }));
  $("draft").addEventListener("click", draftRule);
  $("rule-text").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); draftRule(); } });
  $("scrub").addEventListener("input", () => { stop(); showFrame(+$("scrub").value); });
  $("playpause").addEventListener("click", () => (P.timer ? stop() : resume()));
  window.addEventListener("hashchange", () => showView(location.hash.slice(1)));
  document.addEventListener("keydown", (e) => {
    if (typing() || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === "1" || e.key === "2" || e.key === "3") showView(VIEWS[+e.key - 1]);
    if (e.key === " " && P.frames.length) { e.preventDefault(); P.timer ? stop() : resume(); }
  });
  showView(location.hash.slice(1));
}

init().catch(showError);
