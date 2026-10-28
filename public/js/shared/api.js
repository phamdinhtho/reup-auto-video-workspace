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

// Cảnh báo khi AI dịch (DeepSeek web hoặc API key) không chạy được và đang dùng Google Translate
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

/* ----- Chạy một mục Kho qua quy trình chuẩn của server (tab Quy trình và khung lồng tiếng ở trang Tải video dùng chung) -----
   Giao diện chỉ điều phối và hiện tiến độ; mọi quyết định (lời gốc từ đâu, ngôn ngữ nói, bỏ tiếng gốc, ngôn ngữ đích, dịch
   tên/mô tả) do server làm bằng backend/services/tu_dong_hoa/quy_trinh.py. hooks: { prog: {set}, isCancelled(), onJob(id | null) }. */
const apiPost = (url, body) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
// Lỗi kiểm tra dữ liệu (422) có `detail` là danh sách: nêu field bị từ chối thay vì chỉ câu chung chung, để biết sửa ở đâu
function apiErr(d, fallback) {
  if (d && typeof d.detail === "string") return d.detail;
  const first = d && Array.isArray(d.detail) ? d.detail[0] : null;
  if (first && Array.isArray(first.loc)) return `${fallback} (dữ liệu "${first.loc.filter((p) => p !== "body").join(".")}" không hợp lệ)`;
  return fallback;
}

// Chi tiết một mục Kho (kèm mô tả); null nếu mục đã mất
async function libraryDetail(id) {
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(id)}`);
    const d = await jsonOrEmpty(res);
    return res.ok && !d.missing ? d : null;
  } catch { return null; }
}

// Lưu một link vào Kho (đã có thì dùng mục có sẵn) rồi trả chi tiết mục
async function librarySaveLink(url, hooks = {}) {
  const res = await apiPost("/api/library", { url });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(apiErr(d, "Không lưu được link vào Kho"));
  let id = d.item && d.item.id;
  if (d.status !== "exists") {
    if (hooks.onJob) hooks.onJob(d.job_id);
    try {
      for (;;) {
        await new Promise((r) => setTimeout(r, 800));
        if (hooks.isCancelled && hooks.isCancelled()) throw new Error("Đã huỷ");
        const st = await jsonOrEmpty(await fetch(`/api/library/jobs/${encodeURIComponent(d.job_id)}`));
        if (!st.status) throw new Error("Tác vụ lưu video vào Kho đã bị xoá");
        if (st.status === "error") throw new Error(st.error || "Không lưu được video vào Kho");
        if (st.status === "cancelled") throw new Error("Đã huỷ");
        if (st.status === "done") { id = st.item && st.item.id; break; }
        if (hooks.prog) hooks.prog.set(`Đang lưu video vào Kho${st.percent ? " " + Math.round(st.percent) + "%" : ""}`, st.percent || null);
      }
    } finally {
      if (hooks.onJob) hooks.onJob(null);
    }
  }
  const detail = id ? await libraryDetail(id) : null;
  if (!detail) throw new Error("Không đọc được video vừa lưu trong Kho");
  return detail;
}

// Lấy lời gốc của một mục: bản đã lưu → phụ đề YouTube → nhận dạng giọng nói. Trả { lang, cues, by }.
// opts: { srcLang (ngôn ngữ nói nếu đã biết), asr (luôn nhận dạng giọng nói), hardSubs (form tick "có phụ đề in trên hình": server
// đọc chữ trên hình bằng DeepSeek; video có thông số đó trong Kho cũng tính), hardPos (chữ nằm ở bottom/middle/top), hardLang }
async function libraryTranscript(itemId, opts = {}, hooks = {}) {
  const res = await apiPost(`/api/library/${encodeURIComponent(itemId)}/transcript`, {
    src_lang: opts.srcLang || null, source: opts.asr ? "asr" : "auto",
    hard_subs: !!opts.hardSubs, hard_pos: opts.hardSubs ? opts.hardPos || null : null, hard_lang: opts.hardSubs ? opts.hardLang || null : null,
  });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(apiErr(d, "Không bắt đầu được việc lấy lời gốc"));
  if (hooks.onJob) hooks.onJob(d.id);
  try {
    const st = await pollJob(d.id, { set: hooks.set || (hooks.prog ? (t, p) => hooks.prog.set(t, p) : () => {}) }, hooks.isCancelled || (() => false));
    return st.result;
  } finally {
    if (hooks.onJob) hooks.onJob(null);
  }
}

// Đọc chữ in sẵn trên hình (phụ đề cứng) của một mục bằng DeepSeek. Trả { lang, cues, by: "ocr" }.
// opts: { position: "bottom" | "middle" | "top" (chỗ chữ nằm), lang (ngôn ngữ của chữ nếu biết) }; hooks như libraryTranscript.
async function libraryOcr(itemId, opts = {}, hooks = {}) {
  const res = await apiPost(`/api/library/${encodeURIComponent(itemId)}/ocr`, { position: opts.position || "bottom", lang: opts.lang || null });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(apiErr(d, "Không bắt đầu được việc đọc chữ trên hình"));
  if (hooks.onJob) hooks.onJob(d.id);
  try {
    const st = await pollJob(d.id, { set: hooks.set || (hooks.prog ? (t, p) => hooks.prog.set(t, p) : () => {}) }, hooks.isCancelled || (() => false));
    return st.result;
  } finally {
    if (hooks.onJob) hooks.onJob(null);
  }
}

// Lấy lời gốc bằng cách gửi video cho Meta AI nghe (cần đăng nhập Meta AI ở trang AI dịch). Trả { lang, cues, by: "meta" }; opts: { lang }.
async function libraryMeta(itemId, opts = {}, hooks = {}) {
  const res = await apiPost(`/api/library/${encodeURIComponent(itemId)}/meta-transcript`, { lang: opts.lang || null });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(apiErr(d, "Không bắt đầu được việc gửi video cho Meta AI"));
  if (hooks.onJob) hooks.onJob(d.id);
  try {
    const st = await pollJob(d.id, { set: hooks.set || (hooks.prog ? (t, p) => hooks.prog.set(t, p) : () => {}) }, hooks.isCancelled || (() => false));
    return st.result;
  } finally {
    if (hooks.onJob) hooks.onJob(null);
  }
}

// Quyết định và tạo tác vụ lồng tiếng cho một mục. body: { options, cues, cues_lang, cues_by, music, music_volume, make_zip, mux_video }.
// Trả { id, info }; tiến độ theo dõi bằng pollJob(id, ...).
async function libraryProcess(itemId, body) {
  const res = await apiPost(`/api/library/${encodeURIComponent(itemId)}/process`, body);
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(apiErr(d, "Không tạo được tác vụ lồng tiếng"));
  if (d.reused) toast("Video đã xử lý xong với đúng các tuỳ chọn này: dùng lại thành phẩm đã có, không làm lại.");
  return d;
}


const dub = { status: null, built: false, jobId: null, cancelled: false, busy: false, cancelHook: null };
const sttReady = (s) => !!(s && (s.stt_api || (s.whisper && s.model)));

async function loadDubStatus() {
  try {
    dub.status = await (await fetch("/api/dub/status")).json();
  } catch {
    dub.status = { enabled: false, languages: [] };
  }
  return dub.status;
}


const LANG_FLAGS = { vi: "🇻🇳", en: "🇬🇧", zh: "🇨🇳", yue: "🇭🇰", ja: "🇯🇵", ko: "🇰🇷", fr: "🇫🇷", de: "🇩🇪", es: "🇪🇸", pt: "🇧🇷", ru: "🇷🇺", th: "🇹🇭", id: "🇮🇩", it: "🇮🇹", ar: "🇸🇦", hi: "🇮🇳", tr: "🇹🇷" };
function langLabel(code) {
  const known = dub.status && dub.status.languages.find((l) => l.code === code);
  return `${LANG_FLAGS[code] || "🌐"} ${known ? known.name : code === "yue" ? "Tiếng Quảng Đông" : code}`;
}

// Ngôn ngữ nói của video trong Kho (mã do server tính: đặt riêng cho video hoặc mặc định theo nền tảng, xem library.src_lang_of)
const SRC_LANG_NAMES = { zh: "Trung", vi: "Việt", en: "Anh", ja: "Nhật", ko: "Hàn", th: "Thái", id: "Indonesia", fr: "Pháp", de: "Đức", es: "Tây Ban Nha", ru: "Nga" };
function srcLangText(item) {
  if (!item || !item.src_lang) return "";
  const name = SRC_LANG_NAMES[item.src_lang] || item.src_lang;
  return `Nói tiếng ${name}${item.src_lang_by === "platform" ? " (theo nền tảng)" : ""}${item.hard_subs ? " · có phụ đề in trên hình" : ""}`;
}

/* ----- Kho: file video thật lưu trong thư mục trên máy chạy ClipNest ----- */
// {link: mã mục trong kho} cho các link đã có file trong kho (lỗi hoặc kho tắt thì coi như chưa có).
// Server nhận tối đa 100 link mỗi lần (LibraryCheck.urls), nên danh sách dài ("Xem thêm" ở Kênh đã lưu không giới hạn) được chia lô.
const LIBRARY_CHECK_CHUNK = 100;
async function libraryCheck(urls) {
  const found = {};
  for (let i = 0; i < urls.length; i += LIBRARY_CHECK_CHUNK) {
    try {
      const res = await fetch("/api/library/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ urls: urls.slice(i, i + LIBRARY_CHECK_CHUNK) }),
      });
      if (res.ok) Object.assign(found, (await res.json()).found || {});
    } catch {}      // lô lỗi thì các link của lô đó coi như chưa có trong kho
  }
  return found;
}

// Trang snapwc.com để lấy link tải xuống theo nền tảng (khoá viết thường: bilibili, youtube, facebook, tiktok)
const SNAPWC_PAGES = { bilibili: "bilibili", youtube: "youtube-v2", facebook: "facebook", tiktok: "tiktok" };

// Khối "Lưu vào kho bằng link tải xuống" dùng chung (hộp thoại xem trước, trang Tải video, Tổng quan).
// els: { link, save, auto, snap, note }; opts: { url (link trang video), key (nền tảng), have (đã có trong kho),
// meta() (title/channel/... hiển thị), onSaved(item) }. Dán link → server tải đúng file đó, không phân tích video;
// "Tự động" là cách cũ (server tự phân tích và tải).
function bindLibraryLinkPanel(els, opts) {
  const { link, save, auto, snap, note } = els;
  const busy = (on) => { link.disabled = save.disabled = auto.disabled = on; };
  link.value = "";
  busy(!!opts.have);
  note.textContent = opts.have ? "Video này đã có trong kho." : "";
  const page = SNAPWC_PAGES[String(opts.key || "").toLowerCase()];
  snap.hidden = !page;
  if (page) snap.href = `https://snapwc.com/vi/${page}`;

  const run = async (extra) => {
    busy(true);
    note.textContent = "Đang bắt đầu...";
    try {
      const item = await librarySave(opts.url, (st) => {
        note.textContent = st.status === "downloading" ? `Đang lưu ${Math.round(st.percent || 0)}%` : "Đang chuẩn bị...";
      }, extra);
      note.textContent = "✓ Đã lưu vào kho.";
      toast("✓ Đã lưu vào kho");
      if (opts.onSaved) opts.onSaved(item);
    } catch (e) {
      note.textContent = e.message;
      busy(false);
    }
  };
  save.onclick = () => {
    const u = link.value.trim();
    if (!/^https:\/\//i.test(u)) {
      note.textContent = "Hãy dán link tải xuống bắt đầu bằng https://";
      link.focus();
      return;
    }
    run({ download_url: u, ...(opts.meta ? opts.meta() : {}) });
  };
  auto.onclick = () => run(null);
}

// Lưu một link vào kho rồi thăm dò tác vụ; onStep({status, percent}) để hiện tiến độ. Trả mục trong kho.
// `extra`: trường thêm gửi kèm (download_url = link tải xuống do người dùng dán, title/channel/... hiển thị trong kho)
async function librarySave(url, onStep, extra) {
  const res = await fetch("/api/library", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url, ...(extra || {}) }),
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
