// 설정 — 아이, 저장 위치, 고르는 기준, 로그인, 데이터
import { get, post, safe } from "../api.js";
import { $, $$, callName, confirmBox, esc, fmt, html, icon, josa, raw, toast } from "../ui.js";

export async function render(el, { app }) {
  const s = app.state;
  const st = s.settings;
  el.innerHTML = `
  <section class="band" style="max-width:820px;margin:0 auto">
    <div class="stack" style="gap:18px">
      <h1 style="font-size:clamp(28px,3.6vw,38px)">설정</h1>

      <div class="card stack">
        <div class="row between"><h2>아이</h2>
          <button class="soft" id="add">${icon("plus")} 아이 추가</button></div>
        ${s.children.map((k) => html`<div class="row between" style="border-top:1px solid var(--line);padding-top:14px">
          <div class="row" style="gap:12px"><span class="avatar">${(k.name || "?").slice(0, 1)}</span>
            <div class="stack" style="gap:4px"><b>${k.name}</b><span class="small muted">사진 ${fmt(k.indexed)}장 · ${k.root}</span>
              <span class="row small" style="gap:12px" role="radiogroup" aria-label="화면에서 부르는 이름">부르는 이름
                <label class="check"><input type="radio" name="cs-${k.key}" data-cs="given" data-key="${k.key}" ${k.call_style !== "full" ? "checked" : ""}> ${callName({ ...k, call_style: "given" })}</label>
                <label class="check"><input type="radio" name="cs-${k.key}" data-cs="full" data-key="${k.key}" ${k.call_style === "full" ? "checked" : ""}> ${k.name}</label></span></div></div>
          <div class="row" style="gap:4px">
            <button class="quiet" data-act="rename" data-key="${k.key}">이름 바꾸기</button>
            <button class="quiet" data-act="open" data-key="${k.key}">${raw(icon("folder", 18))} 폴더 열기</button>
            <button class="quiet" data-act="forget" data-key="${k.key}">확인 기록 지우기</button>
            <button class="quiet" data-act="remove" data-key="${k.key}">목록에서 빼기</button>
          </div></div>`).join("") || `<p class="muted">등록된 아이가 아직 없어요.</p>`}
      </div>

      <div class="card stack">
        <h2>고르는 기준</h2>
        <p class="small muted">왼쪽으로 옮기면 '우리 아이' 사진을 더 넉넉하게 찾지만 다른 아이가 섞일 수 있어요.
          오른쪽으로 옮기면 확실한 사진만 골라요. 이 기준은 모든 아이에게 함께 적용되고, 보통은 그대로 두셔도 괜찮아요.</p>
        <label class="field">'우리 아이'로 고를 점수 <span class="num muted" id="hv"></span>
          <input type="range" class="slider" id="high" min="-0.05" max="0.2" step="0.005" value="${st.high}"></label>
        <label class="field">'안 나옴'으로 분류할 점수 <span class="num muted" id="lv"></span>
          <input type="range" class="slider" id="low" min="-0.15" max="0.1" step="0.005" value="${st.low}"></label>
        <p class="small" id="pv"></p>
        <p class="small muted" id="sug"></p>
        <div class="row"><button id="save-th">이 기준으로 저장</button><button class="quiet" id="reset-th">처음 기준으로</button></div>
      </div>

      <div class="card stack">
        <h2>저장 위치</h2>
        <label class="field">'폴더로 저장'을 누르면 여기에 아이 이름 폴더를 만들어요
          <input type="text" id="exdir" value="${esc(st.export_dir)}" spellcheck="false"></label>
        <div><button class="soft" id="save-ex">저장 위치 바꾸기</button></div>
      </div>

      <div class="card stack">
        <h2>키즈노트 로그인</h2>
        <p class="muted">${s.logged_in ? `로그인 중이에요${s.kidsnote_user ? ` (${esc(s.kidsnote_user)})` : ""}.` : "아직 로그인하지 않았어요."}</p>
        <div>${s.logged_in ? `<button class="ghost" id="logout">로그아웃</button>` : `<a class="btn" href="#/login">로그인</a>`}</div>
      </div>

      <div class="card stack">
        <h2>데이터</h2>
        <p class="small muted">받은 사진과 확인 기록, 얼굴 정보는 모두 이 폴더에 들어 있어요: ${esc(st.data_dir)}</p>
        <div class="row"><button class="ghost" id="open-data">${icon("folder")} 데이터 폴더 열기</button></div>
        <p class="small muted">다른 아이 얼굴 정보도 함께 저장되어 있으니, 이 폴더는 다른 사람과 나누지 마세요.</p>
      </div>

      <div class="card stack">
        <h2>이 프로그램</h2>
        <p class="small muted">키즈노트 다운로더 ${esc(s.version)} · 키즈노트와 관련 없는 비공식 도구예요.</p>
        <p class="small muted">만든 사람에게 어떤 정보도 보내지 않아요. 인터넷을 쓰는 때는
          키즈노트 로그인·사진 받기와 처음 한 번 얼굴 모델을 받을 때뿐이에요.</p>
        <div class="row">
          <button class="ghost" id="open-repo">새 버전·사용법 보기</button>
          <button class="quiet" id="open-issues">문제 알리기</button>
        </div>
        <p class="small muted">코드 MIT · 얼굴 모델 InsightFace(비상업 용도로만) · 글꼴 Pretendard(OFL)</p>
      </div>
    </div>
  </section>`;

  const keyOf = (b) => b.dataset.key;
  $("#open-repo", el).onclick = () => safe(post("/api/open", { what: "repo" }));
  $("#open-issues", el).onclick = () => safe(post("/api/open", { what: "issues" }));
  $$("[data-cs]", el).forEach((r) => r.addEventListener("change", async () => {
    const s2 = await safe(post(`/api/child/${encodeURIComponent(r.dataset.key)}/callstyle`, { style: r.dataset.cs }));
    if (s2) { app.state = s2; toast(`이제 화면에 '${callName(app.child(r.dataset.key))}' 이름으로 표시해요`); }
  }));
  $$("[data-act]", el).forEach((b) => b.addEventListener("click", async () => {
    const k = app.child(keyOf(b));
    if (b.dataset.act === "open") return safe(post("/api/open", { what: "child", key: k.key }));
    if (b.dataset.act === "rename") {
      const name = prompt("화면에 표시할 이름을 적어 주세요", k.name);
      if (!name) return;
      const r = await safe(post(`/api/child/${encodeURIComponent(k.key)}/rename`, { name }));
      if (r) { app.state = r; render(el, { app }); }
    }
    if (b.dataset.act === "forget") {
      if (!(await confirmBox(`${callName(k)} 사진의 확인 기록과 얼굴 정보를 지울까요?`, "받은 사진은 그대로 두고, 직접 확인한 내용과 얼굴 찾기 결과만 지워요. 한 번 지우면 되돌릴 수 없어요.", "지우기", true))) return;
      const r = await safe(post(`/api/child/${encodeURIComponent(k.key)}/forget`));
      if (r) { app.state = r; toast("기록을 지웠어요"); render(el, { app }); }
    }
    if (b.dataset.act === "remove") {
      if (!(await confirmBox(`${josa(callName(k), "을", "를")} 목록에서 뺄까요?`, "폴더와 사진은 지워지지 않아요. 원하면 나중에 다시 추가할 수 있어요.", "빼기"))) return;
      const r = await safe(post(`/api/child/${encodeURIComponent(k.key)}/remove`));
      if (r) { app.state = r; render(el, { app }); }
    }
  }));
  $("#add", el).onclick = () => app.go(s.logged_in ? "#/kids" : "#/login");

  // 기준값 미리 보기
  const key = s.children[0]?.key;
  const high = $("#high", el), low = $("#low", el);
  let t = null;
  const preview = () => {
    if (+low.value > +high.value) low.value = high.value;
    $("#hv", el).textContent = (+high.value).toFixed(3);
    $("#lv", el).textContent = (+low.value).toFixed(3);
    clearTimeout(t);
    if (!key) return;
    t = setTimeout(async () => {
      const r = await safe(get(`/api/child/${encodeURIComponent(key)}/preview?high=${high.value}&low=${low.value}`));
      if (r) $("#pv", el).innerHTML = html`이 기준이면 ${callName(app.child(key))} 사진 <b>${fmt(r.has_child)}</b>장, 확인 필요 <b>${fmt(r.uncertain)}</b>장이에요.`;
    }, 150);
  };
  high.oninput = low.oninput = preview;
  preview();
  if (key) {
    safe(get(`/api/child/${encodeURIComponent(key)}/accuracy`)).then((d) => {
      const sg = d?.accuracy?.suggest;
      if (sg) {
        $("#sug", el).innerHTML = html`직접 확인한 사진(우리 아이 ${fmt(sg.answered_pos)}장, 다른 사진 ${fmt(sg.answered_neg)}장)을 바탕으로 보면 ${sg.high} / ${sg.low} 기준을 추천해요. <button class="quiet small" id="use-sug" style="min-height:32px">추천 기준 적용</button>`;
        $("#use-sug", el).onclick = () => { high.value = sg.high; low.value = sg.low; preview(); };
      }
    });
  }
  $("#save-th", el).onclick = async () => {
    const r = await safe(post("/api/settings", { high: +high.value, low: +low.value }));
    if (r) { app.state = r; toast("기준을 저장했어요"); }
  };
  $("#reset-th", el).onclick = () => { high.value = 0.06; low.value = -0.03; preview(); };
  $("#save-ex", el).onclick = async () => {
    const r = await safe(post("/api/settings", { export_dir: $("#exdir", el).value }));
    if (r) { app.state = r; toast("저장 위치를 바꿨어요"); }
  };
  $("#logout", el)?.addEventListener("click", async () => {
    await safe(post("/api/logout"));
    await app.refresh();
    render(el, { app });
  });
  $("#open-data", el).onclick = () => safe(post("/api/open", { what: "data" }));
}

