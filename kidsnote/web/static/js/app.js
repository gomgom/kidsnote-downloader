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
  // 작업마다 칸을 한 번만 만들고 글자·막대만 바꾼다.
  // 받는 중에는 1초에 여러 번 다시 그리는데, 칸을 통째로 새로 만들면 '멈추기'를 누르는 사이
  // 단추가 바뀌어 눌림이 사라졌다(눌러도 안 멈춤).
  const keep = new Set(show.map((j) => String(j.id)));
  [...dock.children].forEach((c) => { if (!keep.has(c.dataset.id)) c.remove(); });
  show.forEach((j, n) => {
    let el = dock.querySelector(`.job[data-id="${j.id}"]`);
    if (!el) {
      el = document.createElement("div");
      el.className = "job new";
      el.dataset.id = j.id;
      el.innerHTML = html`<div class="row between"><b>${j.title}</b>
        <button class="quiet small" data-cancel="${j.id}" style="min-height:36px">멈추기</button></div>
        <div data-bar></div>
        <div class="row between small muted"><span data-status></span><span class="num" data-unit></span></div>
        <div class="small muted" data-eta></div>
        <div class="small" data-error style="color:var(--danger)"></div>`;
      $("[data-cancel]", el).addEventListener("click", async (e) => {
        const b = e.currentTarget;
        stopping.add(j.id);
        b.disabled = true;
        b.textContent = "멈추는 중…";
        if (!(await safe(post(`/api/jobs/${j.id}/cancel`)))) { stopping.delete(j.id); b.disabled = false; b.textContent = "멈추기"; }
      });
    }
    if (dock.children[n] !== el) dock.insertBefore(el, dock.children[n] || null);
    const live = j.state === "running" || j.state === "queued";
    const btn = $("[data-cancel]", el);
    btn.style.display = live ? "" : "none";   // hidden 속성은 button 의 display 규칙에 덮여 안 먹음
    if (live && stopping.has(j.id)) { btn.disabled = true; btn.textContent = "멈추는 중…"; }
    $("[data-bar]", el).innerHTML = j.state === "running" ? bar(j.done, j.total) : "";
    $("[data-status]", el).textContent = j.state === "queued" ? "기다리는 중" : j.state === "done" ? "끝났어요" :
      j.state === "failed" ? "문제가 생겼어요" : j.state === "cancelled" ? "멈췄어요" :
      stopping.has(j.id) ? "멈추는 중이에요" : j.stage;
    $("[data-unit]", el).textContent = j.kind === "models" ? `${bytes(j.done)} / ${bytes(j.total)}` :
      j.total ? `${j.done.toLocaleString()} / ${j.total.toLocaleString()}` : "";
    $("[data-eta]", el).textContent = j.eta && live && !stopping.has(j.id) ? eta(j.eta) : "";
    $("[data-error]", el).textContent = j.error || "";
  });
}
const stopping = new Set();   // '멈추기'를 누른 작업 (실제로 멈출 때까지 표시)

let lastStates = null;   // 처음 받은 목록은 지난 일이라 알리지 않음
listen(async (jobs) => {
  app.jobs = jobs;
  drawDock();
  let finished = [];
  const first = !lastStates;
  lastStates ??= new Map();
  for (const j of jobs) {
    // 폴더 저장처럼 순식간에 끝나는 일은 '하는 중'을 거치지 않고 바로 '끝남'으로 올 수 있음
    const prev = lastStates.get(j.id);
    if (!first && prev !== j.state && ["done", "failed", "cancelled"].includes(j.state)) finished.push(j);
    lastStates.set(j.id, j.state);
  }
  if (finished.length) {
    await app.refresh();
    for (const j of finished) {
      if (j.state === "done") toast(`${j.title}, 끝났어요`);
      else if (j.state === "failed") toast(`${j.title}: ${j.error}`, true);
      if (j.state === "failed" && j.action === "login") app.go("#/login");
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
