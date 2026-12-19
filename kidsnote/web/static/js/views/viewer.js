// 사진 크게 보기 + 답하기 (얼굴을 누르면 '우리 아이', 버튼으로 '없음' 등)
// - 휠로 크게/작게, 크게 본 상태에서는 끌어서 옮기기
// - 답은 저장만 하고 바로 다음 사진으로. 다시 분류는 뒤에서 하고, 답하기 중이면
//   그 결과로 남은 사진을 다시 점검해 저절로 정해진 사진은 건너뜀
import { get, img, post, safe } from "../api.js";
import { $, icon } from "../ui.js";

const ANS = { face: "우리 아이로 표시했어요", hidden: "있어요 (얼굴은 안 보여요)", none: "없어요", skip: "모르겠어요" };
// 그냥 사진을 볼 때(답하기가 아닐 때)는 '고치기'로 보이게
const ANS_BROWSE = { face: "우리 아이로 표시했어요", hidden: "우리 아이로 표시했어요 (얼굴은 안 보여요)",
  none: "우리 아이가 아니라고 표시했어요", skip: "모르겠다고 표시했어요" };
const GROUP = { has_child: "우리 아이 사진으로 고른 사진이에요.", uncertain: "우리 아이인지 헷갈리는 사진이에요.",
  no_child: "우리 아이가 안 나온 사진으로 봤어요.", no_face: "얼굴을 찾지 못한 사진이에요." };
const ZMAX = 8;

export function openViewer({ key, items, at = 0, onChange, review = false, onDone, label: group = null }) {
  const said = review ? ANS : ANS_BROWSE;
  const help = review
    ? `우리 아이가 있으면 <b>노란 네모(얼굴)</b>를 눌러 주세요. 얼굴이 가려졌으면 H, 아이가 없으면 N이에요. 마우스 휠로 크게 볼 수 있어요.`
    : `${GROUP[group] || ""} 잘못됐으면 우리 아이 <b>노란 네모(얼굴)</b>를 누르거나 아래 버튼으로 고쳐 주세요. 마우스 휠로 크게 볼 수 있어요.`;
  const k = encodeURIComponent(key);
  let n = at;
  let changed = false;
  let busy = false;             // 답 저장 중
  const answered = new Set();   // 이번에 답한 사진 (뒤늦게 온 점검 결과에서 빼려고)
  const box = document.createElement("div");
  box.className = "viewer";
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-modal", "true");
  box.innerHTML = `
    <div class="bar-top"><button class="quiet icon" id="v-x" aria-label="닫기" title="닫기 (Esc)">${icon("close", 22)}</button>
      <b id="v-t" style="font-size:16px"></b><div style="flex:1"></div>
      <button class="quiet small" id="v-fit" hidden>원래 크기 <kbd>0</kbd></button>
      <span class="small num" id="v-c" style="opacity:.8"></span></div>
    <div class="stage" id="v-stage"><div class="zoom" id="v-zoom"><img id="v-img" alt="" draggable="false"></div></div>
    <div class="stack" style="padding:12px 16px 18px;gap:10px;justify-items:center">
      <p class="small" id="v-help" style="opacity:.85;text-align:center">${help}</p>
      <div class="row" style="justify-content:center">
        <button class="quiet icon" id="v-prev" aria-label="이전 사진" title="이전 사진 (←)">${icon("left", 22)}</button>
        <button class="soft" id="v-none">${review ? "없어요" : "우리 아이가 아니에요"} <kbd>N</kbd></button>
        <button class="soft" id="v-hidden">${review ? "있는데 얼굴이 안 보여요" : "우리 아이인데 얼굴이 안 보여요"} <kbd>H</kbd></button>
        ${review ? `<button class="quiet" id="v-skip">모르겠어요 <kbd>S</kbd></button>` : ""}
        <button class="quiet icon" id="v-next" aria-label="다음 사진" title="다음 사진 (→)">${icon("right", 22)}</button>
      </div>
      <span class="small" id="v-ans" aria-live="polite" style="color:#9FE3B8;min-height:22px"></span>
      <span class="small" id="v-auto" aria-live="polite" style="opacity:.8;min-height:18px"></span>
    </div>`;
  document.body.append(box);
  document.body.style.overflow = "hidden";
  const im = $("#v-img", box), stage = $("#v-stage", box), zoom = $("#v-zoom", box), ansEl = $("#v-ans", box);
  let cur = null;

  const close = () => {
    box.remove();
    document.body.style.overflow = "";
    removeEventListener("keydown", keys);
    removeEventListener("resize", onResize);
    if (changed && onChange) onChange();
    if (review && onDone) onDone();
  };

  // ---------- 확대·옮기기 ----------
  let z = 1, tx = 0, ty = 0;
  const apply = () => {
    const w = zoom.offsetWidth, h = zoom.offsetHeight;
    if (z <= 1.001) { z = 1; tx = 0; ty = 0; }
    tx = Math.min(0, Math.max((1 - z) * w, tx));   // 사진이 원래 자리를 벗어나지 않게
    ty = Math.min(0, Math.max((1 - z) * h, ty));
    zoom.style.transform = `translate(${tx}px, ${ty}px) scale(${z})`;
    zoom.style.setProperty("--z", z);
    stage.classList.toggle("zoomed", z > 1);
    $("#v-fit", box).hidden = z === 1;
    if (z > 1.4) sharpen();
  };
  // 보통은 1600px 사진, 크게 볼 때만 원본에 가까운 사진을 받아 바꿔 끼움 (크기·네모 위치는 그대로)
  let bigFor = null;
  const sharpen = () => {
    const it = items[n];
    if (!it || bigFor === it.i) return;
    bigFor = it.i;
    const pre = new Image();
    pre.onload = () => { if (items[n] === it || items[n]?.i === it.i) im.src = pre.src; };
    pre.src = img.big(key, it.i);
  };
  const zoomAt = (cx, cy, nz) => {
    nz = Math.min(ZMAX, Math.max(1, nz));
    const r = zoom.getBoundingClientRect();          // origin 0 0 이라 r.left = 원래 자리 + tx
    const ox = r.left - tx, oy = r.top - ty;
    const px = (cx - ox - tx) / z, py = (cy - oy - ty) / z;
    tx = cx - ox - nz * px; ty = cy - oy - nz * py; z = nz;
    apply();
  };
  const fit = () => { z = 1; apply(); };
  stage.addEventListener("wheel", (e) => {
    e.preventDefault();
    zoomAt(e.clientX, e.clientY, z * Math.pow(1.0018, -e.deltaY));
  }, { passive: false });
  let drag = null, dragged = false;
  stage.addEventListener("pointerdown", (e) => {
    dragged = false;                                  // 끌기 뒤 첫 클릭이 먹히지 않게 매번 새로
    if (z === 1 || e.button !== 0) return;
    drag = { x: e.clientX, y: e.clientY, tx, ty, id: e.pointerId };
  });
  stage.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!dragged && Math.hypot(dx, dy) < 5) return;
    if (!dragged) { dragged = true; stage.setPointerCapture(e.pointerId); stage.classList.add("dragging"); }
    tx = drag.tx + dx; ty = drag.ty + dy;
    apply();
  });
  const endDrag = () => { drag = null; stage.classList.remove("dragging"); };
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);
  $("#v-fit", box).onclick = fit;

  // ---------- 얼굴 네모 ----------
  const boxes = () => {
    zoom.querySelectorAll(".box").forEach((b) => b.remove());
    if (!cur || !im.naturalWidth) return;
    const s = im.clientWidth / cur.w;                // 확대 전 크기 기준 (네모도 함께 커짐)
    cur.faces.forEach((f, j) => {
      const b = document.createElement("div");
      b.className = "box" + (cur.label?.answer === "face" && cur.label.face === j ? " sel" : "");
      b.dataset.j = j;
      Object.assign(b.style, {
        left: im.offsetLeft + f[0] * s + "px", top: im.offsetTop + f[1] * s + "px",
        width: (f[2] - f[0]) * s + "px", height: (f[3] - f[1]) * s + "px",
      });
      zoom.append(b);
    });
  };

  const counter = () => { $("#v-c", box).textContent = `${n + 1} / ${items.length}`; };
  const preload = (m) => { const it = items[m]; if (it) new Image().src = img.photo(key, it.i); };

  const show = async () => {
    const it = items[n];
    if (!it) return close();
    counter();
    $("#v-t", box).textContent = `${it.date.replace(/-/g, ". ")}${it.kind === "reports" ? " · 알림장" : ""}`;
    fit();
    zoom.querySelectorAll(".box").forEach((b) => b.remove());
    ansEl.textContent = "";
    im.onload = boxes;
    bigFor = null;
    im.src = img.photo(key, it.i);
    cur = null;
    const full = it.faces ? it : { ...it, ...(await safe(get(`/api/child/${k}/photo?i=${it.i}`))) };
    if (items[n] !== it) return;                      // 그사이 다른 사진으로 넘어감
    cur = items[n] = full;
    ansEl.textContent = cur.label ? "✓ " + (said[cur.label.answer] || "") : "";
    if (im.complete && im.naturalWidth) boxes();
    preload(n + 1);
  };

  // ---------- 남은 사진 다시 점검 (답하기 중일 때만) ----------
  let checking = false, again = false;
  const autoDone = new Set();                         // 저절로 정해져 건너뛴 사진
  const recheck = async () => {
    if (!review) return;
    if (checking) { again = true; return; }
    checking = true;
    const d = await safe(get(`/api/child/${k}/review?all=1`));   // 200장 제한 없이 (빠진 걸 '정해짐'으로 잘못 세지 않게)
    checking = false;
    if (d && box.isConnected) {
      const still = new Set(d.items.map((x) => x.i));
      const seen = new Set(items.map((x) => x.i));
      const head = items.slice(0, n + 1);
      const rest = items.slice(n + 1).filter((x) => still.has(x.i) && !answered.has(x.i));
      items.slice(n + 1).forEach((x) => { if (!still.has(x.i) && !answered.has(x.i)) autoDone.add(x.i); });
      still.forEach((i) => autoDone.delete(i));        // 다시 애매해진 사진은 빼고 셈
      const added = d.items.filter((x) => !seen.has(x.i) && !answered.has(x.i));
      items.splice(0, items.length, ...head, ...rest, ...added);
      tally();
      counter();
      preload(n + 1);
    }
    if (again) { again = false; recheck(); }
  };

  const tally = () => {
    if (!review) return;
    const mine = answered.size, auto = autoDone.size;
    $("#v-auto", box).textContent = mine
      ? `직접 확인한 사진 ${mine}장` + (auto ? ` · 자동으로 정리돼 건너뛴 사진 ${auto}장` : "")
      : "";
  };

  // ---------- 답하기 ----------
  const spin = `<span class="spin" aria-hidden="true"></span>`;
  const answer = async (a, face = null, point = null) => {
    if (!cur || busy) return;
    busy = true;
    const it = cur;
    ansEl.innerHTML = `${spin} 저장하는 중…`;
    if (face !== null) {
      zoom.querySelectorAll(".box").forEach((b) => b.classList.remove("sel"));
      const b = zoom.querySelector(`.box[data-j="${face}"]`);
      if (b) { b.classList.add("sel", "busy"); b.innerHTML = spin; }
    }
    const r = await safe(post(`/api/child/${k}/label`, { i: it.i, answer: a, face, point }));
    busy = false;
    if (!r) { boxes(); ansEl.textContent = ""; return; }
    changed = true;
    answered.add(it.i);
    autoDone.delete(it.i);
    tally();
    it.label = { answer: a, face };
    if (cur !== it) return;
    ansEl.textContent = "✓ " + said[a];
    boxes();
    recheck();
    if (!review) return;                              // 그냥 볼 때는 고친 사진에 그대로 머묾
    setTimeout(() => {
      if (cur !== it) return;
      if (n < items.length - 1) { n++; show(); }
      else if (review) { ansEl.textContent = "모두 확인했어요. 수고하셨어요."; setTimeout(close, 700); }
    }, 250);
  };

  zoom.addEventListener("click", (e) => {           // 사진·얼굴 네모 어디를 눌러도 여기로
    if (!cur || dragged) return;
    const hit = e.target.closest?.(".box");
    if (hit) return answer("face", Number(hit.dataset.j));   // 네모를 누르면 바로 그 얼굴
    const r = im.getBoundingClientRect();             // 확대 상태가 반영된 크기
    const s = r.width / cur.w;
    const x = (e.clientX - r.left) / s, y = (e.clientY - r.top) / s;
    let best = -1, bd = 1e9;
    cur.faces.forEach((f, j) => {
      const cx = (f[0] + f[2]) / 2, cy = (f[1] + f[3]) / 2, rr = Math.max(f[2] - f[0], f[3] - f[1]);
      const d = Math.hypot(x - cx, y - cy) / rr;
      if (d < bd) { bd = d; best = j; }
    });
    // 얼굴 네모(조금 넉넉히) 안을 눌렀을 때만 답. 빈 곳은 아무 답도 하지 않고 안내만
    if (best >= 0 && bd < 0.8) answer("face", best);
    else nudge();
  });
  let nudgeT = 0;
  const nudge = () => {
    if (busy) return;
    ansEl.textContent = cur?.faces.length
      ? "노란 네모(얼굴)를 눌러 주세요. 얼굴이 안 보이면 H, 없으면 N이에요."
      : "이 사진에서는 얼굴을 못 찾았어요. 아이가 있으면 H, 없으면 N을 눌러 주세요.";
    clearTimeout(nudgeT);
    const it = cur;
    nudgeT = setTimeout(() => { if (cur === it) ansEl.textContent = it.label ? "✓ " + (said[it.label.answer] || "") : ""; }, 2500);
  };
  $("#v-x", box).onclick = close;
  $("#v-prev", box).onclick = () => { if (n > 0) { n--; show(); } };
  $("#v-next", box).onclick = () => { if (n < items.length - 1) { n++; show(); } };
  $("#v-none", box).onclick = () => answer("none");
  $("#v-hidden", box).onclick = () => answer("hidden");
  if (review) $("#v-skip", box).onclick = () => answer("skip");
  const keys = (e) => {
    const key = e.key.toLowerCase();
    if (key === "escape") { if (z > 1) fit(); else close(); }
    else if (key === "arrowleft" || key === "b") $("#v-prev", box).click();
    else if (key === "arrowright") $("#v-next", box).click();
    else if (key === "n") answer("none");
    else if (key === "h") answer("hidden");
    else if (key === "s" && review) answer("skip");
    else if (key === "0") fit();
    else if (key === "+" || key === "=" || key === "-") {
      const r = stage.getBoundingClientRect();
      zoomAt(r.left + r.width / 2, r.top + r.height / 2, z * (key === "-" ? 0.8 : 1.25));
    }
  };
  addEventListener("keydown", keys);
  const onResize = () => { fit(); boxes(); };
  addEventListener("resize", onResize);
  $("#v-x", box).focus();
  show();
  return { close };
}
