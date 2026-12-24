// 아이 홈 — 찾은 사진, 달마다 막대, 사진 모아보기, 폴더로 저장
import { get, img, post, safe } from "../api.js";
import { $, $$, bar, callName, esc, eta, fmt, html, icon, josa, raw, toast } from "../ui.js";
import { openViewer } from "./viewer.js";

const TABS = [
  ["has_child", "우리 아이", "yes"],
  ["uncertain", "확인 필요", "maybe"],
  ["no_child", "안 나옴", "no"],
  ["no_face", "얼굴 없음", "no"],
];

function monthName(m) {
  const [y, mm] = m.split("-");
  return `${y}년 ${Number(mm)}월`;
}

const two = (n) => String(n).padStart(2, "0");
// 2026-12-23T14:30:05 → 2026년 12월 23일 오후 2:30
function whenText(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return iso;
  const h = d.getHours();
  return `${d.getFullYear()}년 ${d.getMonth() + 1}월 ${d.getDate()}일 ${h < 12 ? "오전" : "오후"} ${h % 12 || 12}:${two(d.getMinutes())}`;
}
const stampName = (d) => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}-${two(d.getMinutes())}`;

export async function render(el, { app, key }) {
  const kid = app.child(key);
  let tab = sessionStorage.getItem("kn.tab." + key) || "has_child";
  let sum = null;

  const waiting = () => {
    const j = app.runningFor(key);
    el.innerHTML = `
    <section class="band hero">
      <div class="stack" style="gap:18px">
        <h1>${esc(callName(kid))} 사진을<br>받고 있어요</h1>
        <p class="lead">${j ? esc(j.stage || "준비하고 있어요") : "잠시만 기다려 주세요"}</p>
        <div id="wbar">${j ? bar(j.done, j.total) : bar(0, 0)}</div>
        <p class="muted small" id="weta">${j && j.eta ? esc(eta(j.eta)) : "처음에는 사진이 많아 시간이 조금 걸려요. 끝날 때까지 이 창과 검은 창을 닫지 마세요."}</p>
      </div>
      <div>${WAIT_ART}</div>
    </section>`;
  };

  const load = async () => {
    sum = await safe(get(`/api/child/${encodeURIComponent(key)}/summary`));
    if (!sum) return;
    if (!sum.indexed) {
      if (app.runningFor(key)) return waiting();
      return empty();
    }
    if (!sum.info.ready) return app.go(`#/child/${encodeURIComponent(key)}/start`);
    draw();
  };

  const empty = () => {
    el.innerHTML = `<section class="band"><div class="card empty" style="max-width:560px;margin:0 auto">
      <h2>아직 받은 사진이 없어요</h2>
      <p>키즈노트에서 ${esc(callName(kid))} 알림장과 앨범을 받아 올까요?</p>
      <button class="big" id="dl">${icon("download")} 사진 받기</button></div></section>`;
    $("#dl", el).addEventListener("click", () => download(false));
  };

  const download = async (newOnly = true) => {
    if (!app.state.logged_in) { toast("먼저 키즈노트에 로그인해 주세요"); return app.go("#/login"); }
    const body = { new_only: newOnly };
    if (newOnly) {
      const o = await newDialog();
      if (!o) return;
      body.separate = app.state.settings.new_folder = o.separate;
    }
    const r = await safe(post(`/api/child/${encodeURIComponent(key)}/download`, body));
    if (r) { toast(newOnly ? "새 사진을 받기 시작했어요" : "사진을 받기 시작했어요"); app.jobs = [...app.jobs.filter((j) => j.id !== r.job.id), r.job]; }
  };

  const draw = () => {
    const c = sum.counts;
    const total = c.has_child + c.uncertain + c.no_child + c.no_face;
    const lastMonth = sum.months.length ? sum.months[sum.months.length - 1].month : "";
    const maxM = Math.max(1, ...sum.months.map((m) => m.child));
    const askSeed = sum.report_seed === "ask" && sum.info.seed > 0;
    el.innerHTML = `
    <section class="band hero" style="padding-bottom:20px">
      <div class="stack" style="gap:20px">
        <div class="stack" style="gap:12px">
          <h1>${esc(callName(kid))} 사진<br><span class="num">${fmt(c.has_child)}</span>장을 찾았어요</h1>
          <p class="lead">받은 사진 ${fmt(total)}장 중에서 골랐어요${lastMonth ? ` (${esc(monthName(lastMonth))}까지)` : ""}.</p>
        </div>
        <div class="stats" role="tablist">
          ${TABS.slice(0, 3).map(([k, label, tone]) => html`<button class="stat ${k === tab ? "active" : ""}" data-tab="${k}" role="tab" aria-selected="${k === tab}">
            <strong>${fmt(c[k])}</strong><span><i class="dot" style="background:var(--${tone})"></i>${label}</span></button>`).join("")}
        </div>
        <div class="row">
          <button class="big" id="dl">${icon("download")} 새 사진 받기</button>
          <div class="row" style="gap:8px;flex-wrap:nowrap">
            <button class="soft big" id="save">${icon("folderIn")} 폴더로 저장</button>
            <button class="ghost big icon" id="open-ex" title="저장 위치 열기" aria-label="저장 위치 열기">${icon("folderOpen", 22)}</button>
          </div>
        </div>
        ${sum.last_download ? `<p class="small muted" id="last-dl">최근 다운로드 일시: <span class="num">${esc(whenText(sum.last_download))}</span></p>` : ""}
      </div>
      <div class="mosaic" id="mosaic" aria-label="최근 사진"></div>
    </section>

    ${askSeed ? `<section class="card row between" style="margin-bottom:16px;background:var(--accent-soft);box-shadow:none">
      <div class="stack" style="gap:2px"><b>알림장에서 찾은 아이가 ${esc(callName(kid))} 맞나요?</b>
      <span class="small muted">한 번만 확인해 주면 더 정확하게 찾아요.</span></div>
      <a class="btn" href="#/child/${encodeURIComponent(key)}/start">확인하기</a></section>` : ""}

    ${sum.unindexed ? `<section class="notice row between" style="margin-bottom:16px">
      <span>아직 얼굴을 찾지 않은 사진이 <b class="num">${fmt(sum.unindexed)}</b>장 있어요.</span>
      <button class="soft" id="idx">${icon("refresh")} 얼굴 찾기</button></section>` : ""}

    <section class="row" style="gap:16px;align-items:stretch;margin-bottom:8px">
      <div class="card stack" style="flex:2 1 420px;gap:14px">
        <div class="row between"><h3>달마다 ${esc(josa(callName(kid), "이", "가"))} 나온 사진</h3><span class="small muted">장</span></div>
        <div class="months" aria-label="달마다 사진 수">
          ${sum.months.map((m) => html`<div class="m" title="${monthName(m.month)} ${m.child}장 / 전체 ${m.all}장"><div class="col"><i style="height:${Math.max(3, (100 * m.child) / maxM)}%"><b class="num">${m.child}</b></i></div><span>${Number(m.month.slice(5))}월</span></div>`).join("")}
        </div>
      </div>
      <div class="card stack" style="flex:1 1 280px;gap:12px">
        <div class="row" style="gap:8px">${icon("sparkle")}<h3>더 정확하게</h3></div>
        <p class="small muted">직접 확인해 줄수록 더 정확하게 골라요. 꼭 하지 않아도 괜찮아요.</p>
        <a class="btn soft" href="#/child/${encodeURIComponent(key)}/review" ${c.uncertain ? "" : 'aria-disabled="true" style="opacity:.5;pointer-events:none"'}>헷갈리는 사진 ${fmt(c.uncertain)}장 확인하기</a>
        <a class="btn ghost" href="#/child/${encodeURIComponent(key)}/faces">${icon("faces")} 얼굴 모아보기</a>
        <p class="small muted" id="acc"></p>
      </div>
    </section>

    <section id="gallery-sec">
      <div class="row between" style="margin-top:28px">
        <div class="tabs" role="tablist">${TABS.map(([k, label]) => html`<button data-tab="${k}" aria-pressed="${k === tab}">${label} <span class="num">${fmt(c[k])}</span></button>`).join("")}</div>
      </div>
      <div id="gallery"></div>
      <div class="row" style="justify-content:center;margin-top:18px"><button class="ghost" id="more" hidden>더 보기</button></div>
    </section>`;

    $$("[data-tab]", el).forEach((b) => b.addEventListener("click", () => {
      tab = b.dataset.tab;
      sessionStorage.setItem("kn.tab." + key, tab);
      $$("[data-tab]", el).forEach((x) => {
        const on = x.dataset.tab === tab;
        x.classList.toggle("active", on);
        x.setAttribute(x.classList.contains("stat") ? "aria-selected" : "aria-pressed", on);
      });
      gallery(true);
      if (b.classList.contains("stat")) $("#gallery-sec", el).scrollIntoView({ behavior: "smooth", block: "start" });
    }));
    $("#save", el).addEventListener("click", saveDialog);
    $("#dl", el).addEventListener("click", () => download(true));
    $("#open-ex", el).addEventListener("click", () => safe(post("/api/open", { what: "export", key })));
    $("#idx", el)?.addEventListener("click", async () => {
      const r = await safe(post(`/api/child/${encodeURIComponent(key)}/index`));
      if (r) toast("얼굴을 찾기 시작했어요");
    });
    mosaic();
    gallery(true);
    accuracy();
  };

  const mosaic = async () => {
    const d = await safe(get(`/api/child/${encodeURIComponent(key)}/photos?label=has_child&limit=6`));
    if (!d) return;
    const m = $("#mosaic", el);
    m.innerHTML = d.items.map((p) => `<button class="tile" data-i="${p.i}" aria-label="${esc(p.date)} 사진 크게 보기"><img src="${img.thumb(key, p.i)}" alt="" loading="lazy"></button>`).join("");
    $$(".tile", m).forEach((t, n) => t.addEventListener("click", () => openViewer({ key, items: d.items, at: n, label: "has_child", onChange: load })));
  };

  let items = [], total = 0;
  const gallery = async (reset) => {
    if (reset) items = [];
    const d = await safe(get(`/api/child/${encodeURIComponent(key)}/photos?label=${tab}&offset=${items.length}&limit=180`));
    if (!d) return;
    total = d.total;
    const start = items.length;
    items = items.concat(d.items);
    const g = $("#gallery", el);
    if (reset) g.innerHTML = items.length ? "" : `<div class="empty">여기에 해당하는 사진이 없어요.</div>`;
    let month = start ? items[start - 1].date.slice(0, 7) : "";
    let grid = g.lastElementChild?.classList.contains("grid") ? g.lastElementChild : null;
    items.slice(start).forEach((p, n) => {
      const m = p.date.slice(0, 7);
      if (m !== month) {
        month = m;
        g.insertAdjacentHTML("beforeend", `<div class="month-head"><h3>${esc(monthName(m))}</h3></div><div class="grid"></div>`);
        grid = g.lastElementChild;
      }
      const tag = p.kind === "reports" ? "알림장" : "";
      grid.insertAdjacentHTML("beforeend", `<button class="tile" data-n="${start + n}" aria-label="${esc(p.date)} 사진 크게 보기"><img src="${img.thumb(key, p.i)}" alt="" loading="lazy">${tag ? `<span class="tag">${tag}</span>` : ""}</button>`);
    });
    $$(".tile[data-n]", g).forEach((t) => (t.onclick = () => openViewer({ key, items, at: Number(t.dataset.n), label: tab, onChange: load })));
    const more = $("#more", el);
    more.hidden = items.length >= total;
    more.onclick = () => gallery(false);
  };

  const accuracy = async () => {
    const d = await safe(get(`/api/child/${encodeURIComponent(key)}/accuracy`));
    const a = d?.accuracy;
    if (!a) return;
    $("#acc", el).innerHTML = html`직접 확인한 ${callName(kid)} 사진 ${fmt(a.answered_pos)}장 중 ${fmt(a.right)}장을 정확히 찾았고, 다른 아이를 잘못 고른 건 ${fmt(a.wrong)}장이에요.`;
  };

  const newDialog = () => new Promise((resolve) => {
    const d = document.createElement("dialog");
    d.className = "card";
    d.style.cssText = "border:0;max-width:460px;width:92vw;padding:24px;color:var(--ink);background:var(--card)";
    d.innerHTML = html`<form method="dialog" class="stack">
      <h3>새 사진을 받을까요?</h3>
      <label class="check"><input type="checkbox" id="nw-sep" ${app.state.settings.new_folder ? "checked" : ""}> 새로 받은 사진을 별도 폴더로 저장</label>
      <p class="small muted">이번에 새로 받은 ${callName(kid)} 사진만 받은 날짜와 시간 이름의 폴더에 모아요.<br>저장 위치: ${app.state.settings.export_dir}\\${kid.name}\\${stampName(new Date())}</p>
      <div class="row" style="justify-content:flex-end"><button value="no" class="ghost">취소</button><button value="ok">${raw(icon("download"))} 받기</button></div></form>`;
    document.body.append(d);
    d.addEventListener("close", () => {
      resolve(d.returnValue === "ok" ? { separate: $("#nw-sep", d).checked } : null);
      d.remove();
    });
    d.showModal();
  });

  const saveDialog = async () => {
    const d = document.createElement("dialog");
    d.className = "card";
    d.style.cssText = "border:0;max-width:460px;width:92vw;padding:24px;color:var(--ink);background:var(--card)";
    d.innerHTML = html`<form method="dialog" class="stack">
      <h3>${callName(kid)} 사진을 폴더로 저장해요</h3>
      <p class="small muted">저장 위치: ${app.state.settings.export_dir}\\${kid.name}</p>
      <label class="check"><input type="checkbox" id="ex-unc" checked> '확인 필요' 사진도 따로 저장</label>
      <label class="check"><input type="checkbox" id="ex-rep" checked> 알림장 사진도 함께 저장</label>
      <p class="small muted">원본 사진은 그대로 둬요. 같은 드라이브에 저장하면 용량을 추가로 쓰지 않아요.</p>
      <div class="row" style="justify-content:flex-end"><button value="no" class="ghost">취소</button><button value="ok">${raw(icon("folder"))} 저장</button></div></form>`;
    document.body.append(d);
    d.showModal();
    d.addEventListener("close", async () => {
      const ok = d.returnValue === "ok";
      const body = { include_uncertain: $("#ex-unc", d).checked, include_reports: $("#ex-rep", d).checked };
      d.remove();
      if (!ok) return;
      const r = await safe(post(`/api/child/${encodeURIComponent(key)}/export`, body));
      if (r) toast("폴더에 저장하는 중이에요");
    });
  };

  await load();
  const off = app.onJobsChange((jobs, finished) => {
    const j = jobs.find((x) => x.child === key && x.state === "running");
    if (j && $("#wbar", el)) {
      $("#wbar", el).innerHTML = bar(j.done, j.total);
      $(".lead", el).textContent = j.stage || "";
      if (j.eta) $("#weta", el).textContent = eta(j.eta);
    }
    const mine = finished.filter((x) => x.child === key && x.state === "done");
    if (mine.length) {
      load();
      const nf = mine.find((x) => x.kind === "download")?.result?.new_folder;
      if (nf) {
        if (nf.dir) {
          toast(`새 사진을 따로 저장했어요 · 우리 아이 ${fmt(nf.counts["우리 아이"])}장, 확인 필요 ${fmt(nf.counts["확인 필요"])}장`);
          safe(post("/api/open", { what: "new", key }));
        } else toast(nf.photos ? `새 사진 ${fmt(nf.photos)}장을 받았는데 ${josa(callName(kid), "이", "가")} 나온 사진은 없어요` : "새로 올라온 사진이 없어요");
      }
      const ex = mine.find((x) => x.kind === "export");
      if (ex) {
        toast(`저장했어요 · 우리 아이 ${fmt(ex.result.counts?.["우리 아이"])}장`);
        safe(post("/api/open", { what: "export", key }));
      }
    }
  });
  return { leave: off };
}

const WAIT_ART = `<svg viewBox="0 0 480 360" style="width:100%;height:auto" aria-hidden="true">
  <defs><filter id="s2" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="8" stdDeviation="10" flood-color="#3B2F2A" flood-opacity=".13"/></filter></defs>
  <ellipse cx="240" cy="330" rx="180" ry="16" fill="#3B2F2A" opacity=".07"/>
  <g filter="url(#s2)"><path d="M90 140h300v170a18 18 0 01-18 18H108a18 18 0 01-18-18z" fill="#E8956B"/>
  <path d="M90 140l40-46h220l40 46z" fill="#F2B593"/></g>
  <g transform="rotate(-8 190 120)" filter="url(#s2)"><rect x="130" y="40" width="130" height="150" rx="10" fill="#fff"/><rect x="141" y="51" width="108" height="96" rx="6" fill="#CFE6F3"/><circle cx="195" cy="104" r="22" fill="#F0CDB2"/><path d="M173 101a22 19 0 0144 0z" fill="#6E4E3A"/></g>
  <g transform="rotate(7 300 110)" filter="url(#s2)"><rect x="236" y="30" width="130" height="150" rx="10" fill="#fff"/><rect x="247" y="41" width="108" height="96" rx="6" fill="#FBE3D4"/><circle cx="301" cy="94" r="22" fill="#F3D3BA"/><path d="M279 91a22 19 0 0144 0z" fill="#7A5038"/><circle cx="316" cy="78" r="5" fill="#E8956B"/></g>
  <path d="M90 170h300v140a18 18 0 01-18 18H108a18 18 0 01-18-18z" fill="#E8956B"/>
  <rect x="200" y="214" width="80" height="16" rx="8" fill="#fff" opacity=".85"/>
</svg>`;
