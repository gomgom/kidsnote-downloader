// 화면 전환과 공통 상태
import { get, listen, post, safe } from "./api.js";
import { $, bar, esc, eta, html, icon, raw, toast, bytes } from "./ui.js";

const views = {
  welcome: () => import("./views/welcome.js"),
  login: () => import("./views/login.js"),
  kids: () => import("./views/kids.js"),
  home: () => import("./views/home.js"),
  start: () => import("./views/start.js"),
  faces: () => import("./views/faces.js"),
  review: () => import("./views/review.js"),
  settings: () => import("./views/settings.js"),
};

export const app = {
  state: null,
  jobs: [],
  jobWatchers: new Set(),
  async refresh() {
    const s = await safe(get("/api/state"));
    if (s) { this.state = s; this.jobs = s.jobs; drawDock(); drawTop(); }
    return s;
  },
  go(hash) {
    if (location.hash === hash) route(); else location.hash = hash;
  },
  child(key) { return this.state?.children.find((c) => c.key === key); },
  onJobsChange(fn) { this.jobWatchers.add(fn); return () => this.jobWatchers.delete(fn); },
  runningFor(key) { return this.jobs.find((j) => j.child === key && (j.state === "running" || j.state === "queued")); },
};
window.app = app;

function parse() {
  const h = location.hash.replace(/^#\/?/, "");
  const p = h.split("/").map(decodeURIComponent);
  if (p[0] === "child" && p[1]) return { view: p[2] || "home", key: p[1] };
  return { view: p[0] || "", key: null };
}

function autoRoute() {
  const s = app.state;
  if (!s.consent || !s.models_ready) return "#/welcome";
  if (!s.children.length) return s.logged_in ? "#/kids" : "#/login";
  const last = localStorage.getItem("kn.child");
  const c = s.children.find((k) => k.key === last) || s.children[0];
  return `#/child/${encodeURIComponent(c.key)}`;
}

let current = null;
async function route() {
  if (!app.state) await app.refresh();
  if (!app.state) return;
  let { view, key } = parse();
  if (!view) return app.go(autoRoute());
  if (key && !app.child(key)) return app.go(autoRoute());
  if (key) localStorage.setItem("kn.child", key);
  const mod = await (views[view] || views.home)();
  if (current?.leave) current.leave();
  const el = $("#view");
  el.innerHTML = "";
  current = (await mod.render(el, { key, app })) || {};
  drawTop();
  window.scrollTo(0, 0);
  el.focus({ preventScroll: true });
}

// ----- 위 막대 -----
function drawTop() {
  const s = app.state;
  const box = $("#topbar");
  if (!s) return;
  const { key } = parse();
  const kids = s.children;
  let h = "";
  if (s.demo) h += `<span class="pill maybe" title="예시 그림으로 둘러보는 중">둘러보기</span>`;
  if (kids.length > 1) {
    h += kids.map((k) => html`<a class="btn ${k.key === key ? "" : "ghost"}" style="min-height:40px;padding:6px 16px" href="#/child/${encodeURIComponent(k.key)}">${k.name}</a>`).join("");
  }
  if (s.consent && s.models_ready) {
    h += `<button class="quiet icon" title="설정" aria-label="설정" id="go-settings">${icon("gear")}</button>`;
  }
  box.innerHTML = h;
  $("#go-settings")?.addEventListener("click", () => app.go("#/settings"));
}
addEventListener("scroll", () => $("#top").classList.toggle("scrolled", scrollY > 4), { passive: true });

// ----- 작업 막대 (오른쪽 아래) -----
const shownDone = new Set();
function drawDock() {
  const dock = $("#dock");
  const now = Date.now() / 1000;
  const show = app.jobs.filter((j) => j.state === "running" || j.state === "queued" ||
    (j.finished && now - j.finished < 6 && !shownDone.has(j.id)));
  const known = new Set([...dock.children].map((c) => c.dataset.id));
  dock.innerHTML = show.map((j) => {
    const unit = j.kind === "models" ? `${bytes(j.done)} / ${bytes(j.total)}` : j.total ? `${j.done.toLocaleString()} / ${j.total.toLocaleString()}` : "";
    const status = j.state === "queued" ? "기다리는 중" : j.state === "done" ? "끝났어요" :
      j.state === "failed" ? "문제가 생겼어요" : j.state === "cancelled" ? "멈췄어요" : j.stage;
    return html`<div class="job ${known.has(String(j.id)) ? "" : "new"}" data-id="${j.id}"><div class="row between"><b>${j.title}</b>
      ${raw(j.state === "running" || j.state === "queued" ? `<button class="quiet small" data-cancel="${j.id}" style="min-height:36px">멈추기</button>` : "")}</div>
      ${raw(j.state === "running" ? bar(j.done, j.total) : "")}
      <div class="row between small muted"><span>${status}</span><span class="num">${unit}</span></div>
      ${raw(j.eta ? `<div class="small muted">${esc(eta(j.eta))}</div>` : "")}
      ${raw(j.error ? `<div class="small" style="color:var(--danger)">${esc(j.error)}</div>` : "")}</div>`;
  }).join("");
  dock.querySelectorAll("[data-cancel]").forEach((b) => b.addEventListener("click", () => post(`/api/jobs/${b.dataset.cancel}/cancel`)));
}

let lastStates = new Map();
listen(async (jobs) => {
  app.jobs = jobs;
  drawDock();
  let finished = [];
  for (const j of jobs) {
    const prev = lastStates.get(j.id);
    if (prev && prev !== j.state && ["done", "failed", "cancelled"].includes(j.state)) finished.push(j);
    lastStates.set(j.id, j.state);
  }
  if (finished.length) {
    await app.refresh();
    for (const j of finished) {
      if (j.state === "done") toast(`${j.title}, 끝났어요`);
      else if (j.state === "failed") toast(`${j.title}: ${j.error}`, true);
      setTimeout(() => { shownDone.add(j.id); drawDock(); }, 6000);
    }
  }
  app.jobWatchers.forEach((fn) => fn(jobs, finished));
});

// 받기처럼 오래 걸리는 일이 도는 중에 창을 닫으려 하면 한 번 묻기
addEventListener("beforeunload", (e) => {
  if ((app.jobs || []).some((j) => j.state === "running" || j.state === "queued")) { e.preventDefault(); e.returnValue = ""; }
});

addEventListener("hashchange", route);
route();
