// 우리 아이 정하기 — 알림장에서 찾은 얼굴 확인, 또는 직접 고르기
import { get, img, post, safe } from "../api.js";
import { $, callName, esc, fmt, icon, toast } from "../ui.js";
import { faceGrid } from "./faces.js";

export async function render(el, { app, key }) {
  const kid = app.child(key);
  const name = callName(kid);
  const seed = await safe(get(`/api/child/${encodeURIComponent(key)}/seed`));
  if (!seed) return;

  const ask = () => {
    el.innerHTML = `
    <section class="band" style="max-width:880px;margin:0 auto">
      <div class="stack" style="gap:20px">
        <div class="stack" style="gap:10px">
          <h1 style="font-size:clamp(28px,3.6vw,40px)">알림장에서 이 아이를 찾았어요.<br>${esc(name)} 맞나요?</h1>
          <p class="lead">알림장 사진에 가장 많이 나온 얼굴이에요. 맞으면 이 얼굴로 앨범에서 ${esc(name)} 사진을 골라요.</p>
        </div>
        <div class="faces" style="grid-template-columns:repeat(auto-fill,minmax(130px,1fr))">
          ${seed.preview.map((f) => `<div class="face" style="cursor:default"><img src="${img.face(key, f.j)}" alt=""></div>`).join("")}
        </div>
        <div class="row">
          <button class="big" id="yes">${icon("check")} 네, ${esc(name)} 맞아요</button>
          <button class="ghost big" id="no">아니에요</button>
        </div>
      </div>
    </section>`;
    $("#yes", el).onclick = async () => {
      const r = await safe(post(`/api/child/${encodeURIComponent(key)}/seed`, { answer: "yes" }));
      if (r) { toast(`${name} 사진 ${fmt(r.counts.has_child)}장을 찾았어요`); app.go(`#/child/${encodeURIComponent(key)}`); }
    };
    $("#no", el).onclick = async () => {
      await safe(post(`/api/child/${encodeURIComponent(key)}/seed`, { answer: "no" }));
      pick();
    };
  };

  const pick = async () => {
    const d = await safe(get(`/api/child/${encodeURIComponent(key)}/candidates`));
    if (!d) return;
    el.innerHTML = `
    <section class="band" style="max-width:980px;margin:0 auto">
      <div class="stack" style="gap:20px">
        <div class="stack" style="gap:10px">
          <h1 style="font-size:clamp(28px,3.6vw,40px)">${esc(name)} 얼굴을 모두 눌러 주세요</h1>
          <p class="lead">사진에 자주 나온 얼굴들이에요. ${esc(name)} 얼굴을 눌러 초록 ✓ 표시를 해 주세요.
            다음 화면에서 닮은 얼굴을 더 모아 보여 줄게요.</p>
        </div>
        <div class="faces" id="g"></div>
        <div class="sticky-actions"><span class="small muted" id="cnt">0개 골랐어요</span>
          <button id="next" disabled>${icon("check")} 다음</button></div>
      </div>
    </section>`;
    const grid = faceGrid($("#g", el), key, d.items, () => false);
    const cnt = () => { const n = grid.selected().length; $("#cnt", el).textContent = `${n}개 골랐어요`; $("#next", el).disabled = !n; };
    $("#g", el).addEventListener("pointerup", () => setTimeout(cnt));
    $("#g", el).addEventListener("keyup", () => setTimeout(cnt));
    $("#next", el).onclick = async () => {
      const r = await safe(post(`/api/child/${encodeURIComponent(key)}/faces`, {
        pos: grid.selected().map((f) => f.j), neg: grid.unselected().map((f) => f.j) }));
      grid.destroy();
      if (r) { toast("저장했어요. 이어서 닮은 얼굴을 더 골라 주세요"); app.go(`#/child/${encodeURIComponent(key)}/faces`); }
    };
  };

  if (seed.preview.length && seed.state !== "no") ask(); else pick();
}
