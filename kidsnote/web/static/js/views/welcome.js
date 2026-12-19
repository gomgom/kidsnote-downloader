// 처음 안내 — 무엇을 하는 프로그램인지, 동의, 얼굴 모델 받기
import { post, safe } from "../api.js";
import { $, bar, bytes, icon } from "../ui.js";

export const ART = `
<svg viewBox="0 0 520 420" role="img" aria-label="사진 여러 장 가운데 우리 아이 사진에 하트가 붙은 그림" style="width:100%;height:auto">
  <defs>
    <linearGradient id="sky1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#CFE6F3"/><stop offset="1" stop-color="#F6E7D6"/></linearGradient>
    <linearGradient id="sky2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#DDEFE2"/><stop offset="1" stop-color="#F8EFD9"/></linearGradient>
    <linearGradient id="sky3" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FBE3D4"/><stop offset="1" stop-color="#FFF4E8"/></linearGradient>
    <filter id="sh" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="10" stdDeviation="12" flood-color="#3B2F2A" flood-opacity=".14"/></filter>
  </defs>
  <ellipse cx="270" cy="392" rx="210" ry="18" fill="#3B2F2A" opacity=".07"/>
  <g transform="rotate(-11 150 210)" filter="url(#sh)">
    <rect x="40" y="90" width="210" height="250" rx="14" fill="#fff"/>
    <rect x="56" y="106" width="178" height="168" rx="8" fill="url(#sky1)"/>
    <ellipse cx="145" cy="282" rx="110" ry="40" fill="#BFDCB8"/>
    <g transform="translate(110 210)"><circle r="26" fill="#F0CDB2"/><path d="M-26-4a26 22 0 0152 0z" fill="#6E4E3A"/><circle cx="-9" cy="4" r="3" fill="#3B2F2A"/><circle cx="9" cy="4" r="3" fill="#3B2F2A"/><path d="M-7 13q7 6 14 0" stroke="#B5603C" stroke-width="2.5" fill="none" stroke-linecap="round"/></g>
    <g transform="translate(178 222)"><circle r="21" fill="#EBC3A6"/><path d="M-21-3a21 18 0 0142 0z" fill="#2F2A33"/><circle cx="-7" cy="4" r="2.6" fill="#3B2F2A"/><circle cx="7" cy="4" r="2.6" fill="#3B2F2A"/></g>
    <rect x="62" y="294" width="90" height="10" rx="5" fill="#EADFD2"/>
  </g>
  <g transform="rotate(8 380 200)" filter="url(#sh)">
    <rect x="270" y="70" width="210" height="250" rx="14" fill="#fff"/>
    <rect x="286" y="86" width="178" height="168" rx="8" fill="url(#sky2)"/>
    <circle cx="430" cy="118" r="18" fill="#FFF3C9"/>
    <ellipse cx="375" cy="262" rx="120" ry="42" fill="#E9D6B8"/>
    <g transform="translate(340 196)"><circle r="22" fill="#EFC9AC"/><path d="M-22-3a22 19 0 0144 0z" fill="#3A3F5C"/><circle cx="-8" cy="4" r="2.7" fill="#3B2F2A"/><circle cx="8" cy="4" r="2.7" fill="#3B2F2A"/></g>
    <g transform="translate(408 206)"><circle r="20" fill="#F2D0B6"/><path d="M-20-3a20 17 0 0140 0z" fill="#5A4636"/><circle cx="-7" cy="4" r="2.5" fill="#3B2F2A"/><circle cx="7" cy="4" r="2.5" fill="#3B2F2A"/></g>
    <rect x="292" y="274" width="110" height="10" rx="5" fill="#EADFD2"/>
  </g>
  <g filter="url(#sh)">
    <rect x="150" y="128" width="226" height="262" rx="16" fill="#fff"/>
    <rect x="166" y="144" width="194" height="182" rx="9" fill="url(#sky3)"/>
    <path d="M166 290q50-34 98-10t96-8v54H166z" fill="#F2C9A9"/>
    <g transform="translate(263 236)">
      <circle r="44" fill="#F3D3BA"/>
      <path d="M-44-6a44 38 0 0188 0q-14-16-44-16t-44 16z" fill="#7A5038"/>
      <circle cx="30" cy="-30" r="8" fill="#E8956B"/>
      <circle cx="-15" cy="6" r="4.6" fill="#3B2F2A"/><circle cx="15" cy="6" r="4.6" fill="#3B2F2A"/>
      <circle cx="-27" cy="18" r="7" fill="#F5B3A0" opacity=".8"/><circle cx="27" cy="18" r="7" fill="#F5B3A0" opacity=".8"/>
      <path d="M-11 22q11 10 22 0" stroke="#B5603C" stroke-width="3.5" fill="none" stroke-linecap="round"/>
    </g>
    <circle cx="263" cy="236" r="56" fill="none" stroke="#E8956B" stroke-width="4" stroke-dasharray="10 8"/>
    <rect x="172" y="344" width="120" height="12" rx="6" fill="#EADFD2"/>
    <rect x="172" y="364" width="74" height="10" rx="5" fill="#F3ECE3"/>
  </g>
  <g transform="translate(352 120)">
    <circle r="30" fill="#E8956B"/>
    <path d="M0 13s-14-8.8-14-20a8 8 0 0114-5.2A8 8 0 0114-7c0 11.2-14 20-14 20z" fill="#fff"/>
  </g>
</svg>`;

export async function render(el, { app }) {
  const s = app.state;
  el.innerHTML = `
  <section class="band hero">
    <div class="stack" style="gap:22px">
      <h1>키즈노트 사진,<br>우리 아이 것만 골라 담아요</h1>
      <p class="lead">알림장과 앨범을 내 컴퓨터로 내려받고, 우리 아이가 나온 사진만 따로 모아 줘요.
        모든 사진은 이 컴퓨터 안에서만 처리돼요.</p>
      <div class="steps">
        <div class="step"><div><b>키즈노트 로그인</b><p class="muted small">비밀번호는 저장하지 않아요.</p></div></div>
        <div class="step"><div><b>알림장·앨범 받기</b><p class="muted small">날짜별 폴더에 차례대로 받아요. 다음부터는 새 사진만 받아요.</p></div></div>
        <div class="step"><div><b>우리 아이 확인</b><p class="muted small">알림장 사진으로 아이 얼굴을 알아서 찾아요. 잘 검토할수록 정확도가 올라가요.</p></div></div>
        <div class="step"><div><b>폴더로 저장</b><p class="muted small">'우리 아이' 폴더 하나에 모아요.</p></div></div>
      </div>
    </div>
    <div>${ART}</div>
  </section>
  <section class="card stack" id="consent" style="max-width:760px">
    <h2>시작하기 전에</h2>
    <div class="stack small" style="gap:10px">
      <div class="notice"><b>비공식 도구예요.</b> 키즈노트에서 만들거나 인정한 공식 프로그램이 아니에요.
        내 계정으로 우리 아이 자료를 보관하는 개인 용도로만 써 주세요.</div>
      <div class="notice"><b>사진과 얼굴 정보는 이 컴퓨터 안에만 있어요.</b> 얼굴 찾기도 밖으로 보내지 않고 이 컴퓨터에서 처리해요.
        구분을 위해 다른 아이 얼굴 정보도 함께 저장되니, 데이터 폴더는 다른 사람과 나누지 마세요.</div>
      <div class="notice"><b>얼굴을 찾는 데 필요한 모델을 처음 한 번 받아요 (약 360MB).</b> InsightFace에서 공개한 모델이며,
        <b>비상업 용도로만</b> 쓸 수 있어요.</div>
    </div>
    <label class="check"><input type="checkbox" id="agree"> 위 내용을 확인했고 동의해요</label>
    <div class="row"><button class="big" id="go" disabled>${icon("download")} 시작하기</button>
      <span class="muted small" id="hint"></span></div>
    <div id="prog" hidden class="stack" style="gap:8px"></div>
  </section>`;

  const agree = $("#agree", el), go = $("#go", el), prog = $("#prog", el);
  if (s.consent) { agree.checked = true; agree.disabled = true; }
  go.disabled = !agree.checked;
  agree.addEventListener("change", () => (go.disabled = !agree.checked));

  const draw = (jobs) => {
    const j = jobs.find((x) => x.kind === "models" && (x.state === "running" || x.state === "queued"));
    if (!j) return;
    prog.hidden = false;
    go.disabled = true;
    prog.innerHTML = `<div class="row between small"><b>얼굴 모델 받는 중</b><span class="num muted">${bytes(j.done)} / ${bytes(j.total)}</span></div>${bar(j.done, j.total)}`;
  };
  draw(app.jobs);
  const off = app.onJobsChange((jobs, finished) => {
    draw(jobs);
    if (finished.some((j) => j.kind === "models" && j.state === "done")) app.go("#/");
    if (finished.some((j) => j.kind === "models" && j.state !== "done")) { prog.hidden = true; go.disabled = false; }
  });

  go.addEventListener("click", async () => {
    go.disabled = true;
    if (!app.state.consent) { if (!(await safe(post("/api/consent")))) { go.disabled = false; return; } }
    const r = await safe(post("/api/models"));
    await app.refresh();
    if (!r) { go.disabled = false; return; }
    if (!r.job || app.state.models_ready) app.go("#/");
  });
  return { leave: off };
}
