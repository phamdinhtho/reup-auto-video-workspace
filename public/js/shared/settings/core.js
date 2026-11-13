/* Cài đặt (giọng đọc, giá trị mặc định) và quản lý dữ liệu trên máy; lưu ở localStorage, áp dụng cho mọi trang. */

/* ----- Cài đặt (giọng đọc, giá trị mặc định): lưu ở localStorage, áp dụng cho toàn trang ----- */
const SETTINGS_KEY = "clipnest-settings";
// voiceBy = giọng đã chọn theo giới tính rồi ngôn ngữ ({Female: {vi: "vieneu:Trúc Ly"}, Male: {...}}); bỏ trống thì dùng giọng mặc định của server.
// voices là kiểu cũ (một giọng cho cả nữ lẫn nam), tự chuyển sang voiceBy khi danh sách giọng được tải (migrateLegacyVoices).
const SETTINGS_DEFAULT = { gender: "Male", autoGender: true, multiVoice: true, cutOutro: true, rate: 15, voices: {}, voiceBy: { Female: {}, Male: {} }, langs: ["vi", "en", "es", "pt", "id", "fr", "ar", "hi", "th"], render: true, burn: false, srt: true, fbSrt: false, genre: "", styleNote: "", musicVol: 0.25, origVol: 0.2, duck: true, review: false, emotion: false,
  subStyle: { font: "Arial", size: 5.5, color: "#FFFFFF", outlineColor: "#000000", outline: 2, box: false, boxColor: "#000000", boxOpacity: 0.6, bold: true, position: "bottom", margin: 6 } };
const SUB_FONTS = ["Arial", "Arial Black", "Verdana", "Tahoma", "Georgia", "Times New Roman", "Trebuchet MS"];   // khớp FONT_FILES ở backend/services/phu_de/dot_phu_de.py
// Tên trong ô chọn font: font thiếu dấu tiếng Việt (server báo ở /api/edit/status) được ghi chú vì chữ của video sẽ tự vẽ bằng font khác đủ dấu
function subFontText(f) {
  return typeof edStatus !== "undefined" && edStatus && (edStatus.burn_fonts_thieu_dau || []).includes(f) ? `${f} (thiếu dấu tiếng Việt, tự dùng Arial)` : f;
}
const HEX_COLOR = /^#[0-9a-fA-F]{6}$/;
function clampNum(v, lo, hi, d) { return Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : d; }
function cleanVoiceBy(src) {
  const out = { Female: {}, Male: {} };
  for (const g of ["Female", "Male"]) {
    const m = src && typeof src === "object" ? src[g] : null;
    if (m && typeof m === "object") for (const [k, v] of Object.entries(m)) if (typeof v === "string" && v.length <= 80) out[g][k] = v;
  }
  return out;
}
function loadSettings() {
  let o = {};
  try { o = JSON.parse(localStorage.getItem(SETTINGS_KEY)) || {}; } catch {}
  // 20/10/2026: tiếng gốc nhỏ phía sau giọng lồng bật mặc định (20%, tự hạ khi có giọng). Cài đặt đã lưu từ trước mang mặc định cũ (0 = tắt)
  // nên được đưa về mặc định mới đúng một lần (đánh dấu bedV); ai đã chọn mức khác 0 thì giữ nguyên, lần sau chọn tắt thì được giữ.
  if (o.bedV !== 2 && !(o.origVol > 0)) o.origVol = SETTINGS_DEFAULT.origVol;
  const s = cleanSettings(o);
  s.bedV = 2;
  return s;
}
// Đưa một đối tượng bất kỳ (localStorage, mẫu cấu hình đã lưu) về cài đặt hợp lệ: giá trị lạ bị bỏ, thiếu thì lấy mặc định
function cleanSettings(o) {
  if (!o || typeof o !== "object") o = {};
  const s = { ...SETTINGS_DEFAULT, voices: {}, voiceBy: cleanVoiceBy(null), langs: [...SETTINGS_DEFAULT.langs], subStyle: { ...SETTINGS_DEFAULT.subStyle } };
  if (o.gender === "Female" || o.gender === "Male") s.gender = o.gender;
  if (typeof o.autoGender === "boolean") s.autoGender = o.autoGender;
  if (typeof o.multiVoice === "boolean") s.multiVoice = o.multiVoice;
  if (typeof o.cutOutro === "boolean") s.cutOutro = o.cutOutro;
  if (Number.isFinite(o.rate)) s.rate = Math.max(-30, Math.min(30, Math.round(o.rate)));
  if (o.voices && typeof o.voices === "object") for (const [k, v] of Object.entries(o.voices)) if (typeof v === "string") s.voices[k] = v;
  s.voiceBy = cleanVoiceBy(o.voiceBy);
  if (Array.isArray(o.langs) && o.langs.length) { const ok = o.langs.filter((l) => typeof l === "string" && l in LANG_FLAGS && !["yue", "pl", "nl", "ms"].includes(l)); if (ok.length) s.langs = ok; }
  if (typeof o.render === "boolean") s.render = o.render;
  if (typeof o.burn === "boolean") s.burn = o.burn;
  if (typeof o.srt === "boolean") s.srt = o.srt;
  if (typeof o.fbSrt === "boolean") s.fbSrt = o.fbSrt;
  s.musicVol = clampNum(o.musicVol, 0.05, 1, SETTINGS_DEFAULT.musicVol);
  s.origVol = clampNum(o.origVol, 0, 0.6, SETTINGS_DEFAULT.origVol);
  if (typeof o.duck === "boolean") s.duck = o.duck;
  if (typeof o.review === "boolean") s.review = o.review;
  if (typeof o.emotion === "boolean") s.emotion = o.emotion;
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
// Chỉ ghi ra localStorage (không đụng form): dùng khi đổi giọng để không đặt lại ô Nữ/Nam của form Quy trình
function storeSettings() {
  try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch {}
}
function saveSettings() {
  storeSettings();
  applySettings();
  if (typeof syncSettingsSummary === "function") syncSettingsSummary();    // form.js nạp sau core.js
}
// Giọng gửi lên server cho một giới tính ({mã ngôn ngữ: tên giọng}); null khi để server tự chọn giọng mặc định
function settingsVoices(gender) {
  const m = { ...settings.voices, ...(settings.voiceBy[gender] || {}) };
  return Object.keys(m).length ? m : null;
}

// Đưa giá trị cài đặt vào các biểu mẫu có trên trang (quy trình 1 ở trang Quy trình, khung lồng tiếng ở trang Tải video)
function applySettings() {
  if ($("wf-render")) {
    for (const r of document.querySelectorAll('input[name="wf-gender"]')) r.checked = r.value === settings.gender;
    $("wf-auto-gender").checked = settings.autoGender;
    $("wf-multi-voice").checked = settings.multiVoice;
    $("wf-cut-outro").checked = settings.cutOutro;
    $("wf-multi-voice").disabled = !settings.autoGender;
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
  if (typeof wfRenderVoices === "function") wfRenderVoices();      // giọng theo giới tính/ngôn ngữ ở form Quy trình
}

