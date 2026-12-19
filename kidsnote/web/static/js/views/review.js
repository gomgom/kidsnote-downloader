// 확인 필요 사진에 답하기
import { get, img, safe } from "../api.js";
import { $, callName, esc, fmt, html, icon } from "../ui.js";
import { openViewer } from "./viewer.js";

export async function render(el, { app, key }) {
  const kid = app.child(key);
  const d = await safe(get(`/api/child/${encodeURIComponent(key)}/review`));
  if (!d) return;
  const items = d.items;
  el.innerHTML = `
  <section class="band" style="max-width:900px;margin:0 auto">
    <div class="stack" style="gap:18px">
      <a href="#/child/${encodeURIComponent(key)}" class="small">← ${esc(callName(kid))} 사진으로</a>
      <h1 style="font-size:clamp(28px,3.6vw,38px)">확인이 필요한 사진 <span class="num">${fmt(items.length)}</span>장</h1>
      <p class="lead">${esc(callName(kid))}인지 헷갈리는 사진들이에요. 사진을 열어 ${esc(callName(kid))} <b>얼굴을 누르거나</b>,
        없으면 <kbd>N</kbd>을 눌러 주세요. 선택하면 바로 다음 사진으로 넘어가요.</p>
      ${items.length ? `<div><button class="big" id="go">${icon("sparkle")} 하나씩 확인하기</button></div>
        <div class="grid">${items.map((p, n) => html`<button class="tile" data-n="${n}" aria-label="${p.date} 사진"><img src="${img.thumb(key, p.i)}" alt="" loading="lazy"></button>`).join("")}</div>`
        : `<div class="card empty"><h2>확인할 사진이 없어요</h2><p>모두 정리됐어요.</p></div>`}
    </div>
  </section>`;
  const open = (at) => openViewer({ key, items, at, review: true, onDone: () => app.go(`#/child/${encodeURIComponent(key)}`) });
  $("#go", el)?.addEventListener("click", () => open(0));
  el.querySelectorAll(".tile").forEach((t) => t.addEventListener("click", () => open(Number(t.dataset.n))));
}
