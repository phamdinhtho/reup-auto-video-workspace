/* Cài đặt (giọng đọc, giá trị mặc định) và quản lý dữ liệu trên máy; lưu ở localStorage, áp dụng cho mọi trang. */

/* ----- Cài đặt (giọng đọc, giá trị mặc định): lưu ở localStorage, áp dụng cho toàn trang ----- */
const SETTINGS_KEY = "clipnest-settings";
const SETTINGS_DEFAULT = { gender: "Male", rate: 15, voices: {}, langs: ["vi", "en", "es", "pt", "id", "fr", "ar", "hi", "th"], render: true, burn: false, srt: true, fbSrt: false, genre: "", styleNote: "", musicVol: 0.25, origVol: 0, duck: true, review: false,
  subStyle: { font: "Arial", size: 5.5, color: "#FFFFFF", outlineColor: "#000000", outline: 2, box: false, boxColor: "#000000", boxOpacity: 0.6, bold: true, position: "bottom", margin: 6 } };
const SUB_FONTS = ["Arial", "Arial Black", "Verdana", "Tahoma", "Georgia", "Times New Roman", "Trebuchet MS"];   // khớp FONT_FILES ở backend/services/burnsub.py
const HEX_COLOR = /^#[0-9a-fA-F]{6}$/;
function clampNum(v, lo, hi, d) { return Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : d; }
function loadSettings() {
  let o = {};
  try { o = JSON.parse(localStorage.getItem(SETTINGS_KEY)) || {}; } catch {}
  const s = { ...SETTINGS_DEFAULT, voices: {}, langs: [...SETTINGS_DEFAULT.langs], subStyle: { ...SETTINGS_DEFAULT.subStyle } };
  if (o.gender === "Female" || o.gender === "Male") s.gender = o.gender;
  if (Number.isFinite(o.rate)) s.rate = Math.max(-30, Math.min(30, Math.round(o.rate)));
  if (o.voices && typeof o.voices === "object") for (const [k, v] of Object.entries(o.voices)) if (typeof v === "string") s.voices[k] = v;
  if (Array.isArray(o.langs) && o.langs.length) { const ok = o.langs.filter((l) => typeof l === "string" && l in LANG_FLAGS && !["yue", "pl", "nl", "ms"].includes(l)); if (ok.length) s.langs = ok; }
  if (typeof o.render === "boolean") s.render = o.render;
  if (typeof o.burn === "boolean") s.burn = o.burn;
  if (typeof o.srt === "boolean") s.srt = o.srt;
  if (typeof o.fbSrt === "boolean") s.fbSrt = o.fbSrt;
  s.musicVol = clampNum(o.musicVol, 0.05, 1, SETTINGS_DEFAULT.musicVol);
  s.origVol = clampNum(o.origVol, 0, 0.6, SETTINGS_DEFAULT.origVol);
  if (typeof o.duck === "boolean") s.duck = o.duck;
  if (typeof o.review === "boolean") s.review = o.review;
  if (typeof o.genre === "string" && /^[a-z_]{0,20}$/.test(o.genre)) s.genre = o.genre;
  if (typeof o.styleNote === "string") s.styleNote = o.styleNote.slice(0, 300);
  const q = o.subStyle && typeof o.subStyle === "object" ? o.subStyle : {}, d = SETTINGS_DEFAULT.subStyle;
  s.subStyle = {
    font: SUB_FONTS.includes(q.font) ? q.font : d.font,
    size: clampNum(q.size, 3, 10, d.size),
    color: HEX_COLOR.test(q.color) ? q.color : d.color,
    outlineColor: HEX_COLOR.test(q.outlineColor) ? q.outlineColor : d.outlineColor,
    outline: clampNum(q.outline, 0, 6, d.outline),
    box: typeof q.box === "boolean" ? q.box : d.box,
    boxColor: HEX_COLOR.test(q.boxColor) ? q.boxColor : d.boxColor,
    boxOpacity: clampNum(q.boxOpacity, 0.1, 1, d.boxOpacity),
    bold: typeof q.bold === "boolean" ? q.bold : d.bold,
    position: ["top", "middle", "bottom"].includes(q.position) ? q.position : d.position,
    margin: clampNum(q.margin, 0, 30, d.margin),
  };
  return s;
}
const settings = loadSettings();
function saveSettings() {
  try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch {}
  applySettings();
}

// Đưa giá trị cài đặt vào các biểu mẫu có trên trang (quy trình 1 ở trang Quy trình, khung lồng tiếng ở trang Tải video)
function applySettings() {
  if ($("wf-render")) {
    for (const r of document.querySelectorAll('input[name="wf-gender"]')) r.checked = r.value === settings.gender;
    $("wf-render").checked = settings.render;
    $("wf-review").checked = settings.review;
    $("wf-srt").checked = settings.srt;
    wfSyncRender();
    if (!$("wf-burn").disabled) $("wf-burn").checked = settings.burn;
    for (const cb of $("wf-langs").querySelectorAll("input")) cb.checked = cb.value === "vi" || settings.langs.includes(cb.value);
  }
  if ($("dub-gender")) {
    $("dub-gender").value = settings.gender;
    let n = 0;                                                    // khung lồng tiếng chỉ cho tối đa 6 ngôn ngữ
    for (const cb of $("dub-langs").querySelectorAll("input")) cb.checked = settings.langs.includes(cb.value) && ++n <= 6;
  }
}

// Giọng đọc từng ngôn ngữ và nghe thử
const setVoices = { data: null, audio: null, busyBtn: null };
function voiceLabel(v) {
  const short = v.name.split("-").slice(2).join("-").replace(/Neural$/, "");
  return `${short} · ${v.locale} · ${v.gender === "Female" ? "nữ" : "nam"}`;
}

function stopSample() {
  if (setVoices.audio) { setVoices.audio.pause(); setVoices.audio = null; }
  if (setVoices.busyBtn) { setVoices.busyBtn.removeAttribute("aria-busy"); setVoices.busyBtn = null; }
}

function playSample(lang, voice, btn) {
  stopSample();
  const params = new URLSearchParams({ lang, voice: voice || "", gender: settings.gender, rate: String(settings.rate) });
  const audio = new Audio(`/api/dub/sample?${params}`);
  setVoices.audio = audio;
  setVoices.busyBtn = btn;
  btn.setAttribute("aria-busy", "true");
  audio.addEventListener("playing", () => btn.removeAttribute("aria-busy"));
  audio.addEventListener("ended", stopSample);
  audio.addEventListener("error", () => { stopSample(); toast("Không nghe thử được (cần mạng và edge-tts)"); });
  audio.play().catch(() => {});
}

function buildSettingsVoices() {
  const box = $("set-voices");
  box.textContent = "";
  const langs = (dub.status && dub.status.languages) || [];
  for (const l of langs) {
    const row = document.createElement("div");
    row.className = "set-voice";
    const name = document.createElement("span");
    name.textContent = langLabel(l.code);
    const sel = document.createElement("select");
    sel.setAttribute("aria-label", `Giọng đọc ${l.name}`);
    const auto = document.createElement("option");
    auto.value = "";
    auto.textContent = "Tự chọn theo giọng nữ/nam";
    sel.appendChild(auto);
    for (const v of (setVoices.data && setVoices.data[l.code]) || []) {
      const o = document.createElement("option");
      o.value = v.name;
      o.textContent = voiceLabel(v);
      sel.appendChild(o);
    }
    sel.value = settings.voices[l.code] || "";
    if (sel.value !== (settings.voices[l.code] || "")) sel.value = "";
    const play = document.createElement("button");
    play.type = "button";
    play.className = "btn secondary small";
    play.setAttribute("aria-label", `Nghe thử ${l.name}`);
    play.title = "Nghe thử";
    const ico = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    ico.setAttribute("class", "ico");
    ico.setAttribute("viewBox", "0 0 24 24");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", "img/icons.svg?v=4#ui-volume");
    ico.appendChild(use);
    play.appendChild(ico);
    sel.addEventListener("change", () => {
      if (sel.value) settings.voices[l.code] = sel.value; else delete settings.voices[l.code];
      saveSettings();
    });
    play.addEventListener("click", () => playSample(l.code, sel.value, play));
    row.append(name, sel, play);
    box.appendChild(row);
  }
  updateVoicesFold();
}

// Mặc định chỉ hiện 2 ngôn ngữ đầu, bấm "Xem thêm" để mở hết
const VOICES_FOLDED = 2;
let voicesOpen = false;
function updateVoicesFold() {
  const rows = [...$("set-voices").children];
  rows.forEach((r, i) => { r.hidden = !voicesOpen && i >= VOICES_FOLDED; });
  const btn = $("set-voices-more");
  btn.hidden = $("set-voices").hidden || rows.length <= VOICES_FOLDED;
  btn.textContent = voicesOpen ? "Thu gọn" : `Xem thêm (${rows.length - VOICES_FOLDED} ngôn ngữ)`;
  btn.setAttribute("aria-expanded", String(voicesOpen));
}
$("set-voices-more").addEventListener("click", () => { voicesOpen = !voicesOpen; updateVoicesFold(); });

function buildSettingsLangs() {
  const box = $("set-langs");
  box.textContent = "";
  for (const [n, l] of ((dub.status && dub.status.languages) || []).entries()) {
    const lab = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.value = l.code;
    cb.checked = settings.langs.includes(l.code);
    cb.addEventListener("change", () => {
      const picked = [...box.querySelectorAll("input:checked")].map((i) => i.value);
      if (!picked.length) { cb.checked = true; toast("Giữ ít nhất một ngôn ngữ"); return; }
      settings.langs = picked;
      saveSettings();
    });
    const sp = document.createElement("span");
    sp.textContent = `${n + 1} · ${l.name}`;
    lab.append(cb, sp);
    box.appendChild(lab);
  }
}

// Kiểu phụ đề cứng gửi lên server (SubStyle ở backend/schemas.py)
function subStyleBody() {
  const s = settings.subStyle;
  return { font: s.font, size: s.size, color: s.color, outline_color: s.outlineColor, outline: s.outline, box: s.box,
           box_color: s.boxColor, box_opacity: s.boxOpacity, bold: s.bold, position: s.position, margin: s.margin };
}

// Khung xem trước: cùng công thức với bản vẽ ở server (cỡ chữ theo % cạnh ngắn của khung hình)
function renderSubPreview() {
  const s = settings.subStyle, box = $("ss-preview"), t = $("ss-sample");
  const px = box.clientHeight * s.size / 100;
  const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)).join(",");
  t.style.fontFamily = `"${s.font}", sans-serif`;
  t.style.fontSize = `${px}px`;
  t.style.fontWeight = s.bold ? "700" : "400";
  t.style.color = s.color;
  const stroke = px * s.outline * 0.04;
  t.style.webkitTextStroke = stroke ? `${stroke * 2}px ${s.outlineColor}` : "0";
  t.style.paintOrder = "stroke fill";
  t.style.background = s.box ? `rgba(${rgb(s.boxColor)},${s.boxOpacity})` : "none";
  t.style.padding = s.box ? `${px * 0.2}px ${px * 0.35}px` : "0";
  t.style.borderRadius = s.box ? `${px * 0.25}px` : "0";
  t.classList.toggle("has-box", s.box);
  const m = box.clientHeight * s.margin / 100;
  t.style.top = s.position === "top" ? `${m}px` : s.position === "middle" ? "50%" : "auto";
  t.style.bottom = s.position === "bottom" ? `${m}px` : "auto";
  t.style.transform = s.position === "middle" ? (s.box ? "translate(-50%, -50%)" : "translateY(-50%)") : (s.box ? "translateX(-50%)" : "none");
}

function syncSubStyleForm() {
  const s = settings.subStyle;
  const fonts = (edStatus && edStatus.burn_fonts && edStatus.burn_fonts.length) ? edStatus.burn_fonts : SUB_FONTS;
  const sel = $("ss-font");
  sel.textContent = "";
  for (const f of fonts) {
    const o = document.createElement("option");
    o.value = f;
    o.textContent = f;
    sel.appendChild(o);
  }
  sel.value = fonts.includes(s.font) ? s.font : fonts[0];
  $("ss-size").value = s.size;
  $("ss-size-l").textContent = `${s.size}%`;
  $("ss-color").value = s.color;
  $("ss-outline-color").value = s.outlineColor;
  $("ss-outline").value = s.outline;
  $("ss-outline-l").textContent = String(s.outline);
  $("ss-margin").value = s.margin;
  $("ss-margin-l").textContent = `${s.margin}%`;
  for (const r of document.querySelectorAll('input[name="ss-pos"]')) r.checked = r.value === s.position;
  $("ss-bold").checked = s.bold;
  $("ss-box").checked = s.box;
  $("ss-box-color").value = s.boxColor;
  $("ss-box-opacity").value = s.boxOpacity;
  $("ss-box-opacity-l").textContent = `${Math.round(s.boxOpacity * 100)}%`;
  $("ss-box-opts").hidden = !s.box;
  const burnOk = !!(edStatus && edStatus.burn);
  $("ss-note").textContent = !burnOk ? "Máy chưa đốt được phụ đề cứng (thiếu Pillow và libass của ffmpeg), kiểu chữ chưa có tác dụng."
    : edStatus.burn_engine === "libass" ? "Đang dùng libass của ffmpeg: chỉ áp dụng kiểu mặc định. Cài Pillow (pip install -r requirements-local.txt) để chỉnh kiểu chữ."
    : "Chữ Ả Rập và Hindi có thể không nối nét khi in lên hình.";
  renderSubPreview();
}

function bindSubStyleForm() {
  const upd = (key, fn) => $(key).addEventListener("input", () => { fn(); saveSettings(); syncSubStyleForm(); });
  const s = () => settings.subStyle;
  $("ss-font").addEventListener("change", () => { s().font = $("ss-font").value; saveSettings(); renderSubPreview(); });
  upd("ss-size", () => { s().size = Number($("ss-size").value); });
  upd("ss-color", () => { s().color = $("ss-color").value; });
  upd("ss-outline-color", () => { s().outlineColor = $("ss-outline-color").value; });
  upd("ss-outline", () => { s().outline = Number($("ss-outline").value); });
  upd("ss-margin", () => { s().margin = Number($("ss-margin").value); });
  upd("ss-box-color", () => { s().boxColor = $("ss-box-color").value; });
  upd("ss-box-opacity", () => { s().boxOpacity = Number($("ss-box-opacity").value); });
  $("ss-bold").addEventListener("change", () => { s().bold = $("ss-bold").checked; saveSettings(); renderSubPreview(); });
  $("ss-box").addEventListener("change", () => { s().box = $("ss-box").checked; saveSettings(); syncSubStyleForm(); });
  for (const r of document.querySelectorAll('input[name="ss-pos"]')) {
    r.addEventListener("change", () => { s().position = r.value; saveSettings(); renderSubPreview(); });
  }
}
bindSubStyleForm();

// Thể loại dịch: danh sách lấy từ backend (GET /api/translate/status), dùng chung cho hộp Cài đặt và form Quy trình
let genreList = null;
async function loadGenres() {
  if (genreList) return genreList;
  try {
    const d = await (await fetch("/api/translate/status")).json();
    genreList = Array.isArray(d.genres) ? d.genres : [];
  } catch { genreList = []; }
  return genreList;
}

async function syncGenreSelects() {
  const list = await loadGenres();
  for (const id of ["set-genre", "wf-genre"]) {
    const sel = $(id);
    if (!sel) continue;
    sel.textContent = "";
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "Chung (không chọn thể loại)";
    sel.appendChild(none);
    for (const g of list) {
      const o = document.createElement("option");
      o.value = g.code;
      o.textContent = g.label;
      sel.appendChild(o);
    }
    sel.value = list.some((g) => g.code === settings.genre) ? settings.genre : "";
  }
  if ($("set-note")) $("set-note").value = settings.styleNote;
}
for (const id of ["set-genre", "wf-genre"]) {
  if ($(id)) $(id).addEventListener("change", () => { settings.genre = $(id).value; saveSettings(); syncGenreSelects(); });
}
if ($("set-note")) $("set-note").addEventListener("input", () => { settings.styleNote = $("set-note").value.slice(0, 300); saveSettings(); });

function syncSettingsForm() {
  for (const r of document.querySelectorAll('input[name="set-gender"]')) r.checked = r.value === settings.gender;
  $("set-rate").value = settings.rate;
  $("set-rate-l").textContent = `${settings.rate > 0 ? "+" : ""}${settings.rate}%`;
  $("set-render").checked = settings.render;
  $("set-srt").checked = settings.srt;
  $("set-fbsrt").checked = settings.fbSrt;
  $("set-burn").checked = settings.burn;
  $("set-burn").disabled = !(edStatus && edStatus.burn);
  buildSettingsLangs();
  buildSettingsVoices();
  syncSubStyleForm();
  syncGenreSelects();
}

async function openSettings() {
  if (!dub.status) await loadDubStatus();
  await loadEditStatus();
  syncSettingsForm();
  $("settings").showModal();
  $("ck-note").textContent = "";
  loadCookies();
  aiLoad();
  const ready = dub.status.enabled && dub.status.tts;
  $("set-voices-note").textContent = ready ? "" : "Nghe thử và chọn giọng chỉ dùng khi chạy trên máy cá nhân, đã cài ffmpeg và edge-tts.";
  $("set-voices").hidden = !ready;
  updateVoicesFold();
  if (ready && !setVoices.data) {
    $("set-voices-note").textContent = "Đang tải danh sách giọng...";
    try {
      const res = await fetch("/api/dub/voices");
      if (!res.ok) throw new Error();
      setVoices.data = await res.json();
      $("set-voices-note").textContent = "";
      buildSettingsVoices();
    } catch {
      $("set-voices-note").textContent = "Không tải được danh sách giọng (cần mạng). Vẫn nghe thử được giọng tự chọn.";
    }
  }
}
/* ----- AI dịch: server giữ API key, không bao giờ trả lại giá trị (xem backend/services/translate.py) ----- */
const AI_SOURCE = { file: "đang dùng key đã lưu ở đây", env: "đang dùng biến môi trường TRANSLATE_API_KEY (ưu tiên hơn key lưu ở đây)" };
let aiCfg = null;

function aiStatusText(d) {
  if (!d.configured) return "Chưa có key: đang dùng Claude CLI hoặc Google Translate.";
  return `Dịch bằng AI: ${AI_SOURCE[d.source] || d.source}.`;
}

function aiSyncProvider() {
  const prov = (aiCfg ? aiCfg.providers : []).find((p) => p.id === $("ai-provider").value);
  $("ai-base-l").hidden = $("ai-provider").value !== "custom";
  $("ai-model").placeholder = prov && prov.model ? `Mặc định: ${prov.model}` : "Tên model";
}

function aiRender(d) {
  aiCfg = d;
  const sel = $("ai-provider");
  if (!sel.options.length) {
    for (const p of d.providers) {
      const o = document.createElement("option");
      o.value = p.id;
      o.textContent = p.label;
      sel.appendChild(o);
    }
  }
  sel.value = d.provider;
  $("ai-model").value = d.model || "";
  $("ai-base").value = d.base || "";
  $("ai-key").value = "";
  $("ai-key").placeholder = d.has_saved_key ? "Đã lưu key (bỏ trống để giữ nguyên)" : "Dán key vào đây";
  $("ai-clear").hidden = !d.has_saved_key;
  $("ai-test").disabled = !d.configured;
  aiSyncProvider();
}

async function aiRequest(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const d = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Yêu cầu không thành công");
  return d;
}

// Banner cảnh báo ở đầu trang phản ánh ngay cấu hình mới
function aiRefreshWarning() {
  fetch("/api/translate/status").then((r) => r.json()).then((d) => showAiWarning(d.warning)).catch(() => {});
}

async function aiLoad() {
  try {
    const d = await aiRequest("GET", "/api/translate/config");
    aiRender(d);
    $("ai-note").textContent = aiStatusText(d);
  } catch {
    $("ai-note").textContent = "Không đọc được cấu hình AI.";
  }
}

async function aiSave() {
  const note = $("ai-note");
  const btn = $("ai-save");
  btn.disabled = true;
  note.textContent = "Đang lưu...";
  try {
    const d = await aiRequest("PUT", "/api/translate/config", {
      provider: $("ai-provider").value,
      api_key: $("ai-key").value.trim() || null,
      model: $("ai-model").value.trim() || null,
      base: $("ai-base").value.trim() || null,
    });
    aiRender(d);
    note.textContent = "Đã lưu. Bấm Dịch thử để kiểm tra key.";
    aiRefreshWarning();
  } catch (e) {
    note.textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

async function aiTest() {
  const note = $("ai-note");
  const btn = $("ai-test");
  btn.disabled = true;
  note.textContent = "Đang dịch thử...";
  try {
    const d = await aiRequest("POST", "/api/translate/config/test");
    note.textContent = `✓ Key dùng được. "Hello, how are you today?" → "${d.sample}"`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = !(aiCfg && aiCfg.configured);
  }
}

async function aiClear() {
  if (!confirm("Xoá API key đã lưu trên máy này?")) return;
  try {
    const d = await aiRequest("DELETE", "/api/translate/config");
    aiRender(d);
    $("ai-note").textContent = "Đã xoá key. " + aiStatusText(d);
    aiRefreshWarning();
  } catch (e) {
    $("ai-note").textContent = e.message;
  }
}

$("ai-provider").addEventListener("change", aiSyncProvider);
$("ai-save").addEventListener("click", aiSave);
$("ai-test").addEventListener("click", aiTest);
$("ai-clear").addEventListener("click", aiClear);

/* ----- Cookie đăng nhập: nhập một file cookies.txt, server tách theo nền tảng (xem backend/services/cookies.py) ----- */
const COOKIE_SOURCE = { file: "đang dùng file đã nhập", env: "đang dùng biến môi trường", browser: "đang đọc từ trình duyệt" };

function renderCookies(d) {
  const list = $("ck-list");
  list.textContent = "";
  for (const p of d.platforms || []) {
    const row = document.createElement("div");
    row.className = "dd-row";
    const name = document.createElement("b");
    name.textContent = p.platform;
    const state = document.createElement("span");
    state.className = "dd-text";
    if (p.source) {
      const when = p.updated_at ? ` · cập nhật ${new Date(p.updated_at).toLocaleDateString("vi-VN")}` : "";
      const n = p.file && p.count != null ? `${p.count} cookie · ` : "";
      state.textContent = `${n}${COOKIE_SOURCE[p.source] || p.source}${p.source === "file" ? when : ""}`;
    } else {
      state.textContent = "chưa có";
    }
    row.append(name, state);
    if (p.file) {
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn secondary small";
      del.textContent = "Xoá";
      del.addEventListener("click", () => deleteCookies(p.platform));
      row.appendChild(del);
    }
    list.appendChild(row);
  }
}

async function loadCookies() {
  try {
    const res = await fetch("/api/cookies");
    if (!res.ok) throw new Error();
    renderCookies(await res.json());
  } catch {
    $("ck-note").textContent = "Không đọc được trạng thái cookie.";
  }
}

async function deleteCookies(platform) {
  if (!confirm(`Xoá cookie ${platform} đã nhập?`)) return;
  try {
    const res = await fetch(`/api/cookies/${encodeURIComponent(platform)}`, { method: "DELETE" });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không xoá được cookie");
    renderCookies(d);
    $("ck-note").textContent = `Đã xoá cookie ${platform}.`;
  } catch (e) {
    $("ck-note").textContent = e.message;
  }
}

$("ck-file").addEventListener("change", async () => {
  const input = $("ck-file");
  const file = input.files && input.files[0];
  input.value = "";   // chọn lại cùng file vẫn kích hoạt được
  if (!file) return;
  const note = $("ck-note");
  if (file.size > 2_000_000) { note.textContent = "File quá lớn (tối đa 2 MB)."; return; }
  note.textContent = "Đang nhập cookie...";
  try {
    const text = await file.text();
    const res = await fetch("/api/cookies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không nhập được cookie");
    const bits = Object.entries(d.imported || {}).map(([p, n]) => `${p} (${n})`);
    note.textContent = `Đã nhập cookie: ${bits.join(", ")}.` + (d.ignored ? ` Bỏ qua ${d.ignored} cookie của trang khác.` : "");
    renderCookies(d);
  } catch (e) {
    note.textContent = e.message;
  }
});

$("settings-btn").addEventListener("click", openSettings);
$("reload-btn").addEventListener("click", () => location.reload());
$("set-close").addEventListener("click", () => $("settings").close());
$("settings").addEventListener("close", stopSample);
for (const r of document.querySelectorAll('input[name="set-gender"]')) {
  r.addEventListener("change", () => { settings.gender = r.value; saveSettings(); });
}
$("set-rate").addEventListener("input", () => {
  settings.rate = Number($("set-rate").value);
  $("set-rate-l").textContent = `${settings.rate > 0 ? "+" : ""}${settings.rate}%`;
  saveSettings();
});
$("set-render").addEventListener("change", () => { settings.render = $("set-render").checked; saveSettings(); });
$("set-srt").addEventListener("change", () => { settings.srt = $("set-srt").checked; saveSettings(); });
$("set-fbsrt").addEventListener("change", () => { settings.fbSrt = $("set-fbsrt").checked; saveSettings(); });
$("set-burn").addEventListener("change", () => { settings.burn = $("set-burn").checked; saveSettings(); });
$("set-reset").addEventListener("click", () => {
  Object.assign(settings, SETTINGS_DEFAULT, { voices: {}, langs: [...SETTINGS_DEFAULT.langs], subStyle: { ...SETTINGS_DEFAULT.subStyle } });
  saveSettings();
  syncSettingsForm();
  toast("✓ Đã đặt lại mặc định");
});
