// 공통 화면 요소

// 문자열 넣을 때 HTML 로 해석되지 않게
export const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function html(strings, ...vals) {
  return strings.reduce((a, s, i) => a + s + (i < vals.length ? (vals[i] && vals[i].__raw ? vals[i].s : esc(vals[i])) : ""), "");
}
export const raw = (s) => ({ __raw: true, s });

// 프로그램(검은 창)이 꺼졌을 때 화면 전체를 덮는 안내
export function gone(on) {
  let el = document.getElementById("gone");
  if (!on) { el?.remove(); return; }
  if (el) return;
  el = document.createElement("div");
  el.id = "gone";
  el.className = "gone";
  el.setAttribute("role", "alertdialog");
  el.setAttribute("aria-modal", "true");
  el.innerHTML = `<div class="card stack" style="max-width:420px;text-align:center;justify-items:center">
    <h2 style="margin:0">프로그램이 꺼졌어요</h2>
    <p class="muted" style="margin:0">이 창은 닫아도 돼요.<br>다시 쓰려면 <b>시작.bat</b>을 실행해 주세요.</p></div>`;
  document.body.append(el);
}

export function toast(msg, err = false) {
  const el = document.createElement("div");
  el.className = "toast" + (err ? " err" : "");
  el.textContent = msg;
  $("#toasts").append(el);
  setTimeout(() => el.remove(), err ? 6000 : 3200);
}

export const fmt = (n) => Number(n || 0).toLocaleString("ko-KR");

// 받침 있는 이름 뒤에는 '이'를 붙여 부르기 (자람 → 자람이, 도담 → 도담이, 하나 → 하나)
export function call(name) {
  const c = (name || "").charCodeAt(name.length - 1);
  return c >= 0xac00 && c <= 0xd7a3 && (c - 0xac00) % 28 ? name + "이" : name;
}
// 화면에서 아이를 부르는 이름. 기본은 성을 떼고 '자람이', 설정에서 '김자람'(성까지)으로 바꿀 수 있음
export function givenName(name) {
  return /^[가-힣]{3}$/.test(name || "") ? name.slice(1) : name || "";   // 한글 세 글자면 첫 글자를 성으로 봄
}
export function callName(kid) {
  if (!kid) return "";
  return kid.call_style === "full" ? kid.name : call(givenName(kid.name));
}
// 은/는, 이/가 고르기
export function josa(word, a, b) {
  const c = (word || "").charCodeAt(word.length - 1);
  return word + (c >= 0xac00 && c <= 0xd7a3 && (c - 0xac00) % 28 ? a : b);
}

export function eta(sec) {
  if (sec == null || !isFinite(sec)) return "";
  if (sec < 60) return "1분 안에 끝나요";
  const m = Math.round(sec / 60);
  if (m < 60) return `약 ${m}분 남았어요`;
  return m % 60 ? `약 ${Math.floor(m / 60)}시간 ${m % 60}분 남았어요` : `약 ${m / 60}시간 남았어요`;
}

export function bytes(n) {
  if (n > 1e9) return (n / 1e9).toFixed(1) + "GB";
  if (n > 1e6) return Math.round(n / 1e6) + "MB";
  return Math.round(n / 1e3) + "KB";
}

export function bar(done, total) {
  if (!total) return `<div class="bar wait"><i></i></div>`;
  const p = Math.max(2, Math.min(100, (100 * done) / total));
  return `<div class="bar" role="progressbar" aria-valuenow="${Math.round(p)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${p}%"></i></div>`;
}

export function confirmBox(title, body, okText = "확인", danger = false) {
  return new Promise((resolve) => {
    const d = document.createElement("dialog");
    d.className = "card";
    d.style.cssText = "border:0;max-width:440px;width:92vw;padding:24px;color:var(--ink);background:var(--card)";
    d.innerHTML = html`<form method="dialog" class="stack"><h3>${title}</h3><p class="muted">${body}</p>
      <div class="row" style="justify-content:flex-end"><button value="no" class="ghost">취소</button>
      <button value="ok" class="${danger ? "danger" : ""}">${okText}</button></div></form>`;
    document.body.append(d);
    d.addEventListener("close", () => { resolve(d.returnValue === "ok"); d.remove(); });
    d.showModal();
  });
}

// 그림 기호 (선 아이콘)
const P = {
  download: '<path d="M12 4v11m0 0l-4.5-4.5M12 15l4.5-4.5M5 19h14"/>',
  folder: '<path d="M3.5 7.5a2 2 0 012-2h4l2 2h7a2 2 0 012 2v8a2 2 0 01-2 2h-13a2 2 0 01-2-2z"/>',
  folderIn: '<path d="M3.5 7.5a2 2 0 012-2h4l2 2h7a2 2 0 012 2v8a2 2 0 01-2 2h-13a2 2 0 01-2-2z"/><path d="M12 10.2v5.6m0 0l-2.3-2.3M12 15.8l2.3-2.3"/>',
  folderOpen: '<path d="M3.5 17.5v-10a2 2 0 012-2h4l2 2h6a2 2 0 012 2v1.2"/><path d="M3.5 17.7l2.2-5.6a2 2 0 011.9-1.3h12a1.6 1.6 0 011.5 2.2l-2 5.2a2 2 0 01-1.9 1.3H5a1.6 1.6 0 01-1.5-1.8z"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z"/>',
  sparkle: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
  check: '<path d="M5 12.5l4.2 4.2L19 7"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  left: '<path d="M15 5l-7 7 7 7"/>',
  right: '<path d="M9 5l7 7-7 7"/>',
  refresh: '<path d="M20 11a8 8 0 10-2.3 5.7M20 5v6h-6"/>',
  lock: '<rect x="5" y="10.5" width="14" height="9.5" rx="2.5"/><path d="M8 10.5V8a4 4 0 018 0v2.5"/>',
  heart: '<path d="M12 20s-7-4.4-7-10a4 4 0 017-2.6A4 4 0 0119 10c0 5.6-7 10-7 10z"/>',
  faces: '<circle cx="8.5" cy="9" r="3"/><circle cx="16.5" cy="9" r="3"/><path d="M3.5 19c.8-3 2.8-4.5 5-4.5s4.2 1.5 5 4.5M13 15.2c1-.5 2.3-.7 3.5-.7 2.2 0 4.2 1.5 5 4.5"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4.5 20c1.2-4 4.2-6 7.5-6s6.3 2 7.5 6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
};
export const icon = (name, size = 20) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || ""}</svg>`;
