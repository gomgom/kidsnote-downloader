// 키즈노트 로그인 (또는 예전에 받아 둔 폴더 연결)
import { post, safe } from "../api.js";
import { $, esc, icon, toast } from "../ui.js";

export async function render(el, { app }) {
  const s = app.state;
  el.innerHTML = `
  <section class="band" style="max-width:560px;margin:0 auto">
    <div class="stack" style="gap:20px">
      <div class="stack" style="gap:10px">
        <h1 style="font-size:clamp(28px,3.6vw,38px)">키즈노트 로그인</h1>
        <p class="lead">키즈노트 앱에서 쓰는 아이디와 비밀번호를 넣어 주세요. 비밀번호는 저장하지 않고,
          로그인 상태만 이 컴퓨터에 암호화해서 보관해요.</p>
      </div>
      ${s.demo ? `<div class="notice"><b>둘러보기 중이에요.</b> 아무 아이디와 비밀번호나 넣어도 로그인할 수 있어요. 키즈노트에는 보내지 않아요.</div>` : ""}
      <form class="card stack" id="f" autocomplete="on">
        <label class="field">아이디<input type="text" id="user" name="username" autocomplete="username" required value="${esc(s.kidsnote_user)}"></label>
        <label class="field">비밀번호<input type="password" id="pw" name="password" autocomplete="current-password" required></label>
        <label class="check"><input type="checkbox" id="remember" checked> 로그인 상태 기억하기</label>
        <button class="big" id="go">${icon("lock")} 로그인</button>
        <p class="small muted" id="msg" role="status"></p>
      </form>
      <details class="card">
        <summary>로그인이 안 되나요? 브라우저 로그인 값 붙여넣기</summary>
        <div class="stack small" style="margin-top:8px">
          <p class="muted" style="margin:0">보통은 위에서 아이디·비밀번호로 로그인하면 돼요. 로그인이 계속 안 될 때만 써 주세요.</p>
          <ol class="muted" style="margin:0;padding-left:20px;display:grid;gap:4px">
            <li>인터넷 브라우저에서 www.kidsnote.com에 로그인해요.</li>
            <li><kbd>F12</kbd>를 누르고 Application(애플리케이션) → Cookies(쿠키) → www.kidsnote.com으로 들어가요.</li>
            <li><b>session_id</b> 값을 복사해 아래 칸에 붙여 넣어요.</li>
          </ol>
          <input type="text" id="sid" placeholder="session_id 값" autocomplete="off" spellcheck="false">
          <div><button class="soft" id="sid-go">이 값으로 로그인</button></div>
        </div>
      </details>
      <details class="card">
        <summary>예전에 받아 둔 사진 폴더가 있어요</summary>
        <div class="stack small" style="margin-top:8px">
          <p class="muted">albums, reports가 들어 있는 폴더 경로를 적어 주세요.
            예) D:\\사진\\키즈노트\\12345_자람</p>
          <input type="text" id="path" placeholder="폴더 경로" spellcheck="false">
          <input type="text" id="pname" placeholder="아이 이름 (예: 자람)">
          <div><button class="soft" id="link">${icon("folder")} 이 폴더 연결하기</button></div>
        </div>
      </details>
    </div>
  </section>`;

  const msg = $("#msg", el);
  $("#f", el).addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("#go", el);
    btn.disabled = true;
    msg.textContent = "로그인하는 중…";
    const r = await safe(post("/api/login", { username: $("#user", el).value, password: $("#pw", el).value, remember: $("#remember", el).checked }));
    btn.disabled = false;
    $("#pw", el).value = "";
    msg.textContent = "";
    if (!r) return;
    app.state = r.state;
    toast("로그인했어요");
    app.go("#/kids");
  });
  $("#sid-go", el).addEventListener("click", async () => {
    const r = await safe(post("/api/login/session", { session_id: $("#sid", el).value, remember: true }));
    if (!r) return;
    app.state = r.state;
    app.go("#/kids");
  });
  $("#link", el).addEventListener("click", async () => {
    const r = await safe(post("/api/children/link", { path: $("#path", el).value, name: $("#pname", el).value }));
    if (!r) return;
    app.state = r;
    toast("폴더를 연결했어요");
    const k = r.children[r.children.length - 1];
    app.go(`#/child/${encodeURIComponent(k.key)}`);
  });
}
