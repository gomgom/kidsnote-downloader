// 얼굴 모아보기 — 한 번에 60개씩, 우리 아이 얼굴만 초록 ✓
import { get, img, post, safe } from "../api.js";
import { $, callName, esc, fmt, icon, josa, toast } from "../ui.js";

const N = 60;

// 얼굴 격자: 누르면 켜고 끄기, 누른 채 끌면 여러 개를 한 번에
export function faceGrid(box, key, items, on = () => false) {
  box.innerHTML = items.map((f, n) => `<button class="face" data-n="${n}" aria-pressed="false" aria-label="얼굴 ${n + 1}"><img src="${img.face(key, f.j)}" alt="" loading="lazy" draggable="false"></button>`).join("");
  const els = [...box.children];
  const sel = items.map((f, n) => on(f, n));
  const paint = (n, v) => { sel[n] = v; els[n].classList.toggle("on", v); els[n].setAttribute("aria-pressed", v); };
  sel.forEach((v, n) => paint(n, v));
  let drag = null;
  els.forEach((el, n) => {
    el.addEventListener("pointerdown", (e) => { e.preventDefault(); drag = !sel[n]; paint(n, drag); });
    el.addEventListener("pointerenter", () => { if (drag !== null) paint(n, drag); });
    el.addEventListener("keydown", (e) => { if (e.key === " ") { e.preventDefault(); paint(n, !sel[n]); } });
    el.addEventListener("click", (e) => { if (e.detail === 0) paint(n, !sel[n]); });  // 키보드 Enter
  });
  const up = () => (drag = null);
  addEventListener("pointerup", up);
  return {
    selected: () => items.filter((_, n) => sel[n]),
    unselected: () => items.filter((_, n) => !sel[n]),
    setAll: (v) => sel.forEach((_, n) => paint(n, v)),
    invert: () => sel.forEach((v, n) => paint(n, !v)),
    destroy: () => removeEventListener("pointerup", up),
  };
}

export async function render(el, { app, key }) {
  const kid = app.child(key);
  const name = callName(kid);
  let items = [], page = 0, grid = null, done = 0, before = null;

  const load = async () => {
    const d = await safe(get(`/api/child/${encodeURIComponent(key)}/facequeue`));
    if (!d) return;
    items = d.items;
    page = 0;
    draw();
  };

  const draw = () => {
    grid?.destroy();
    const cur = items.slice(page * N, page * N + N);
    el.innerHTML = `
    <section class="band" style="padding-bottom:0">
      <div class="stack" style="gap:14px">
        <a href="#/child/${encodeURIComponent(key)}" class="small">← ${esc(name)} 사진으로</a>
        <h1 style="font-size:clamp(28px,3.6vw,38px)">${esc(name)} 얼굴을 골라 주세요</h1>
        <p class="lead">${esc(josa(name, "과", "와"))} 닮은 얼굴부터 나와요. 처음에는 모두 초록 ✓로 켜져 있으니
          <b>다른 아이 얼굴만 눌러 꺼</b> 주세요. 저장하면 꺼진 얼굴은 다른 아이로 기억해요. 누른 채 끌면 여러 개를 한 번에 바꿀 수 있어요.</p>
      </div>
    </section>
    ${cur.length ? `<div class="faces" id="g" style="margin-top:20px"></div>
    <div class="sticky-actions">
      <div class="row" style="gap:6px">
        <button class="quiet" id="all">모두 선택 <kbd>A</kbd></button>
        <button class="quiet" id="none">모두 해제 <kbd>Z</kbd></button>
        <button class="quiet" id="inv">뒤집기 <kbd>I</kbd></button>
      </div>
      <span class="small muted num">${page + 1} / ${Math.ceil(items.length / N)} 묶음 · 이번에 확인한 얼굴 ${fmt(done)}개</span>
      <button id="save">${icon("check")} 저장하고 다음 <kbd style="background:transparent;color:inherit;box-shadow:none">Enter</kbd></button>
    </div>` : `<div class="card empty" style="margin-top:20px"><h2>더 볼 얼굴이 없어요</h2><p>수고하셨어요. 이제 우리 아이를 더 정확하게 찾을 거예요.</p>
      <a class="btn" href="#/child/${encodeURIComponent(key)}">${esc(name)} 사진 보기</a></div>`}`;
    if (!cur.length) return;
    // 처음엔 모두 켠 상태: 대부분 우리 아이라 아닌 것만 끄면 빠름
    grid = faceGrid($("#g", el), key, cur, () => true);
    $("#all", el).onclick = () => grid.setAll(true);
    $("#none", el).onclick = () => grid.setAll(false);
    $("#inv", el).onclick = () => grid.invert();
    $("#save", el).onclick = save;
  };

  const save = async () => {
    const pos = grid.selected().map((f) => f.j), neg = grid.unselected().map((f) => f.j);
    $("#save", el).disabled = true;
    const r = await safe(post(`/api/child/${encodeURIComponent(key)}/faces`, { pos, neg }));
    if (!r) { $("#save", el).disabled = false; return; }
    done += pos.length + neg.length;
    const now = r.counts.has_child;
    if (before !== null && now !== before) toast(`${name} 사진 ${fmt(before)} → ${fmt(now)}장`);
    before = now;
    if ((page + 1) * N < items.length) { page++; draw(); window.scrollTo(0, 0); }
    else load();
  };

  const keys = (e) => {
    if (!grid || e.target.closest("input,textarea,dialog")) return;
    const k = e.key.toLowerCase();
    if (e.key === "Enter" && !e.target.closest("button")) save();
    else if (k === "a") grid.setAll(true);
    else if (k === "z") grid.setAll(false);
    else if (k === "i") grid.invert();
  };
  addEventListener("keydown", keys);
  const s0 = await safe(get(`/api/child/${encodeURIComponent(key)}/summary`));
  before = s0?.counts.has_child ?? null;
  await load();
  return { leave: () => { removeEventListener("keydown", keys); grid?.destroy(); } };
}
