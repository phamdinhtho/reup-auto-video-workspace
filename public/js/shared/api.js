/* Gọi backend dùng chung: dịch, lưu kênh, thăm dò tác vụ, trạng thái lồng tiếng và chỉnh sửa. */

// Trạng thái ffmpeg/chỉnh sửa của server, lấy một lần rồi dùng chung
let edStatus = null;   // { enabled, burn } từ /api/edit/status
async function loadEditStatus() {
  if (!edStatus) {
    try { edStatus = await (await fetch("/api/edit/status")).json(); } catch { edStatus = { enabled: false, burn: false }; }
  }
  return edStatus;
}

// Thể loại và ghi chú cách dịch đang chọn ở Cài đặt (chỉ có tác dụng khi dịch bằng AI)
function translateStyle() {
  if (typeof settings === "undefined") return {};
  const s = {};
  if (settings.genre) s.genre = settings.genre;
  if (settings.styleNote) s.note = settings.styleNote;
  return s;
}

async function translateTexts(texts) {
  const res = await fetch("/api/translate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texts, target: "vi", ...translateStyle() }),
  });
  if (!res.ok) throw new Error("translate failed");
  const data = await res.json();
  showAiWarning(data.warning);
  return data.translations;
}

// Cảnh báo khi AI dịch (Claude CLI hoặc API key) không chạy được và đang dùng Google Translate
function showAiWarning(msg) {
  const el = $("ai-warn");
  if (!el) return;                       // trang không dùng dịch (Tổng quan, Kho, Lịch) không có khung này
  el.textContent = msg ? "⚠ Dịch bằng AI không hoạt động: " + msg : "";
  el.style.display = msg ? "block" : "none";
}
if ($("ai-warn")) fetch("/api/translate/status").then((r) => r.json()).then((d) => showAiWarning(d.warning)).catch(() => {});

async function saveChannel(url, name, avatar, btn) {
  if (btn) btn.disabled = true;
  try {
    const res = await fetch("/api/profiles", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, name: name || null, avatar: avatar || null }),
    });
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không lưu được kênh");
    toast(`Đã lưu kênh ${data.name}`);
    if (btn) btn.textContent = "★";
    return true;
  } catch (e) {
    toast(e.message);
    if (btn) btn.disabled = false;
    return false;
  }
}

/* ----- Thăm dò tác vụ nền (dùng cho nhận dạng giọng nói và lồng tiếng) ----- */
async function pollJob(id, prog, isCancelled) {
  for (;;) {
    await new Promise((r) => setTimeout(r, 800));
    const st = await (await fetch(`/api/edit/jobs/${id}`)).json();
    if (st.status === "error") throw new Error(isCancelled() ? "Đã huỷ" : st.error || "Xử lý lỗi");
    if (st.status === "paused") throw new Error("Đã tạm dừng");
    if (st.status === "done") return st;
    const pct = st.status === "running" && st.percent > 0 ? st.percent : null;
    prog.set(`${st.stage || "Đang xử lý..."}${pct != null ? " " + Math.round(pct) + "%" : ""}`, pct);
  }
}

// Nguồn gửi lên server từ kết quả phân tích: ưu tiên luồng tiếng riêng (nhẹ hơn khi nhận dạng)
// Nguồn xử lý từ một mục trong Kho: file gộp sẵn là một nguồn; mục lưu tách riêng có thêm file tiếng
function librarySources(item) {
  const v = { kind: "library", ref: item.id };
  return item.split ? { video: v, audio: { ...v, track: "audio" } } : { video: v };
}

function analysisSources(a) {
  if (a.libItem) return librarySources(a.libItem);
  if (a.split) return { video: { kind: "token", ref: a.split.video.proxy_url }, audio: { kind: "token", ref: a.split.audio.proxy_url } };
  return { video: { kind: "token", ref: a.proxy_url } };
}

async function jsonOrEmpty(res) {
  try { return await res.json(); } catch { return {}; }
}


const dub = { status: null, built: false, jobId: null, cancelled: false, busy: false };
const sttReady = (s) => !!(s && (s.stt_api || (s.whisper && s.model)));

async function loadDubStatus() {
  try {
    dub.status = await (await fetch("/api/dub/status")).json();
  } catch {
    dub.status = { enabled: false, languages: [] };
  }
  return dub.status;
}


// Video từ nền tảng Trung Quốc: bỏ tiếng gốc, chỉ giữ bản lồng tiếng Việt (tiếng Việt luôn đứng đầu)
const CN_PLATFORMS = ["Douyin", "Bilibili", "Kuaishou"];
const isCnPlatform = (p) => CN_PLATFORMS.includes(p);
function viFirst(langs, force) {
  const rest = langs.filter((l) => l !== "vi");
  return force || langs.includes("vi") ? ["vi", ...rest] : rest;
}

const LANG_FLAGS = { vi: "🇻🇳", en: "🇬🇧", zh: "🇨🇳", yue: "🇭🇰", ja: "🇯🇵", ko: "🇰🇷", fr: "🇫🇷", de: "🇩🇪", es: "🇪🇸", pt: "🇧🇷", ru: "🇷🇺", th: "🇹🇭", id: "🇮🇩", it: "🇮🇹", ar: "🇸🇦", hi: "🇮🇳", tr: "🇹🇷" };
function langLabel(code) {
  const known = dub.status && dub.status.languages.find((l) => l.code === code);
  return `${LANG_FLAGS[code] || "🌐"} ${known ? known.name : code === "yue" ? "Tiếng Quảng Đông" : code}`;
}
// Đoán ngôn ngữ theo chữ viết của tiêu đề/mô tả (dự phòng khi chưa có bộ nhận dạng giọng nói)
function guessLangFromText(t) {
  if (/[\u3040-\u30ff]/.test(t)) return "ja";
  if (/[\uac00-\ud7af]/.test(t)) return "ko";
  if (/[\u4e00-\u9fff]/.test(t)) return "zh";
  if (/[ăđơưạảẹẻẽịỉĩọỏõụủũỳỵỷỹầấậẩẫềếệểễồốộổỗờớợởỡừứựửữ]/i.test(t)) return "vi";
  return null;
}

/* ----- Kho: file video thật lưu trong thư mục trên máy chạy ClipNest ----- */
// {link: mã mục trong kho} cho các link đã có file trong kho (lỗi hoặc kho tắt thì coi như chưa có)
async function libraryCheck(urls) {
  try {
    const res = await fetch("/api/library/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ urls }),
    });
    if (!res.ok) return {};
    return (await res.json()).found || {};
  } catch {
    return {};
  }
}

// Lưu một link vào kho rồi thăm dò tác vụ; onStep({status, percent}) để hiện tiến độ. Trả mục trong kho.
async function librarySave(url, onStep) {
  const res = await fetch("/api/library", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được vào kho");
  if (d.status === "exists") return d.item;
  for (;;) {
    await new Promise((r) => setTimeout(r, 1000));
    const r2 = await fetch(`/api/library/jobs/${d.job_id}`);
    const st = await jsonOrEmpty(r2);
    if (!r2.ok) throw new Error(typeof st.detail === "string" ? st.detail : "Mất kết nối với tác vụ lưu");
    if (onStep) onStep(st);
    if (st.status === "done") return st.item;
    if (st.status === "error") throw new Error(st.error || "Không lưu được vào kho");
    if (st.status === "cancelled") throw new Error("Đã huỷ lưu vào kho");
  }
}
