// 서버와 주고받기. 실패하면 화면 아래에 알림을 띄움.
import { gone, toast } from "./ui.js";

async function call(method, url, body) {
  const opt = { method, headers: {} };
  if (body !== undefined) {
    opt.headers["Content-Type"] = "application/json";
    opt.body = JSON.stringify(body);
  }
  let r;
  try {
    r = await fetch(url, opt);
  } catch {
    throw new ApiErr("프로그램과 연결이 끊겼어요. 함께 열린 검은 창이 켜져 있는지 확인해 주세요.", 0);
  }
  if (r.status === 401 && !url.startsWith("/api/login")) {
    const d = await r.json().catch(() => ({}));
    throw new ApiErr(d.error || "연결이 풀렸어요. 시작.bat을 다시 실행해 주세요.", 401);
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiErr(data.error || `잠시 문제가 생겼어요 (${r.status})`, r.status);
  return data;
}

export class ApiErr extends Error {
  constructor(msg, code) { super(msg); this.code = code; }
}

export const get = (url) => call("GET", url);
export const post = (url, body = {}) => call("POST", url, body);

// 실패를 알림으로 보여 주고 null 을 돌려줌
export async function safe(p) {
  try { return await p; } catch (e) { toast(e.message, true); return null; }
}

// 작업 진행 상황 (SSE)
export function listen(onJobs) {
  let es;
  const open = () => {
    es = new EventSource("/api/events");
    es.onmessage = (ev) => { try { onJobs(JSON.parse(ev.data).jobs); } catch {} };
    es.onopen = () => gone(false);
    es.onerror = () => { es.close(); check(); };
  };
  // 연결이 끊기면 프로그램이 살아 있는지 확인. 꺼졌으면 화면을 덮어 알리고, 다시 살아나면 걷음
  const check = async () => {
    let alive = false;
    try { alive = (await fetch("/api/state", { cache: "no-store" })).ok; } catch {}
    if (alive) { gone(false); open(); } else { gone(true); setTimeout(check, 3000); }
  };
  open();
}

export const img = {
  thumb: (key, i) => `/img/${encodeURIComponent(key)}/thumb/${i}`,
  photo: (key, i) => `/img/${encodeURIComponent(key)}/photo/${i}`,
  big: (key, i) => `/img/${encodeURIComponent(key)}/big/${i}`,
  face: (key, j) => `/img/${encodeURIComponent(key)}/face/${j}`,
};
