// 계정의 아이 고르기 → 받기 시작
import { get, post, safe } from "../api.js";
import { $, $$, esc, html, icon } from "../ui.js";

export async function render(el, { app }) {
  el.innerHTML = `<section class="band" style="max-width:640px;margin:0 auto"><div class="empty">불러오는 중…</div></section>`;
  const d = await safe(get("/api/kidsnote/children"));
  if (!d) { app.go("#/login"); return; }
  const kids = d.children;
  el.innerHTML = `
  <section class="band" style="max-width:640px;margin:0 auto">
    <div class="stack" style="gap:20px">
      <div class="stack" style="gap:10px">
        <h1 style="font-size:clamp(28px,3.6vw,38px)">어느 아이 사진을 받을까요?</h1>
        <p class="lead">선택한 아이의 알림장과 앨범을 모두 내려받아요. 처음에는 사진이 많아 시간이 조금 걸려요.</p>
      </div>
      <div class="stack" style="gap:10px" id="list">
        ${kids.map((k) => html`<label class="kid"><input type="checkbox" value="${k.id}" ${k.added ? "" : "checked"}>
          <span class="avatar">${(k.name || "?").slice(0, 1)}</span>
          <span class="stack" style="gap:0"><b>${k.name}</b><span class="small muted">${k.added ? "이미 추가한 아이예요" : "알림장 · 앨범"}</span></span></label>`).join("") ||
          `<div class="empty">이 계정에 등록된 아이가 없어요.</div>`}
      </div>
      <div class="card stack" style="gap:6px">
        <label class="check"><input type="checkbox" id="reports" checked> 알림장 사진·글</label>
        <label class="check"><input type="checkbox" id="albums" checked> 앨범 사진·동영상</label>
      </div>
      <div class="row"><button class="big" id="go">${icon("download")} 받기 시작</button>
        <button class="quiet" id="out">다른 계정으로 로그인</button></div>
    </div>
  </section>`;

  $("#go", el).addEventListener("click", async () => {
    const ids = $$("#list input:checked", el).map((i) => Number(i.value));
    if (!ids.length) return;
    const st = await safe(post("/api/children", { ids }));
    if (!st) return;
    app.state = st;
    for (const id of ids) {
      await safe(post(`/api/child/${id}/download`, { reports: $("#reports", el).checked, albums: $("#albums", el).checked, new_only: false }));
    }
    await app.refresh();
    app.go(`#/child/${ids[0]}`);
  });
  $("#out", el).addEventListener("click", async () => {
    await safe(post("/api/logout"));
    await app.refresh();
    app.go("#/login");
  });
}
