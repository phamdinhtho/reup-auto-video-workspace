// Cài đặt: giọng đọc (chọn giọng nữ/nam theo ngôn ngữ, nghe thử, thu gọn) và danh sách ngôn ngữ lồng tiếng.
// Phần chọn giọng dùng chung với form Quy trình (pages/flow/voices.js): loadVoiceCatalog, buildVoiceRows, foldVoiceRows.
// Danh sách giọng của server: { vi: [{ name, label?, locale, gender, default }], ... }
// `seq` đánh số lần nghe thử: bấm loa khác hoặc dừng thì lần đang chờ server (văn bản dài mất vài giây đến vài chục giây) bị bỏ; `url` là blob đang phát (phải thu hồi).
const setVoices = { data: null, loading: null, audio: null, busyBtn: null, seq: 0, url: null };
const GENDER_VI = { Female: "nữ", Male: "nam" };

// Văn bản nghe thử (ô `#set-sample` ở Cài đặt): lưu RIÊNG ở localStorage, không nằm trong `settings` vì `settings` được chép vào mẫu cấu hình đã lưu
// (lời thoại dán thử không nên đi theo). Khớp `DocThuVanBan.text` (≤ 6000 ký tự) ở backend.
const SAMPLE_TEXT_KEY = "autoreup-sample-text";
const SAMPLE_TEXT_MAX = 6000;
function loadSampleText() {
  try { return (localStorage.getItem(SAMPLE_TEXT_KEY) || "").slice(0, SAMPLE_TEXT_MAX); } catch { return ""; }
}
function storeSampleText(v) {
  try { if (v) localStorage.setItem(SAMPLE_TEXT_KEY, v); else localStorage.removeItem(SAMPLE_TEXT_KEY); } catch {}
}
function sampleText() {
  const el = $("set-sample");
  return (el ? el.value : loadSampleText()).slice(0, SAMPLE_TEXT_MAX);
}

function voiceName(v) {
  return v.label || v.name.split("-").slice(2).join("-").replace(/Neural$/, "");
}
function voiceLabel(v) {
  return `${voiceName(v)} · ${v.region ? `miền ${v.region}` : v.locale}`;
}
// Giọng của một ngôn ngữ theo giới tính; giọng `default` là giọng server sẽ dùng khi không chọn riêng
function voiceList(lang, gender) {
  return ((setVoices.data && setVoices.data[lang]) || []).filter((v) => v.gender === gender);
}
function voiceDefault(lang, gender) {
  const list = voiceList(lang, gender);
  return list.find((v) => v.default) || list[0] || null;
}

// Thêm các giọng vào ô chọn, GOM THEO THỂ LOẠI (phong cách: Kể chuyện, Đọc truyện, Tự nhiên, Tin tức, do server gửi ở `style`) để dễ chọn khi có nhiều giọng. Giọng không có
// phong cách (edge-tts) vào nhóm cuối. Chỉ có một nhóm (ngôn ngữ chỉ có giọng edge-tts) thì liệt kê phẳng, không bọc nhóm. `textOf(v)` = chữ hiện của từng giọng.
// Dùng chung cho Cài đặt, form Quy trình 1 và khung Sửa quy trình theo lịch.
const VOICE_STYLES = ["Kể chuyện", "Đọc truyện", "Tự nhiên", "Tin tức"];
const VOICE_GROUP_EDGE = "Microsoft (edge-tts, cần mạng)";
function appendVoiceOptions(sel, voices, textOf) {
  const groups = new Map();
  for (const v of voices) {
    const g = v.style || (String(v.name).startsWith("vieneu:") ? "Khác" : VOICE_GROUP_EDGE);
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push(v);
  }
  const order = [...VOICE_STYLES.filter((g) => groups.has(g)), ...[...groups.keys()].filter((g) => !VOICE_STYLES.includes(g))];
  for (const g of order) {
    let parent = sel;
    if (groups.size > 1) {
      parent = document.createElement("optgroup");
      parent.label = `${g} (${groups.get(g).length})`;
    }
    for (const v of groups.get(g)) {
      const o = document.createElement("option");
      o.value = v.name;
      o.textContent = textOf(v);
      parent.appendChild(o);
    }
    if (parent !== sel) sel.appendChild(parent);
  }
}

// Giọng lưu kiểu cũ (một giọng cho cả nữ lẫn nam) chuyển sang đúng giới tính của giọng đó; giọng không còn trong danh sách thì bỏ
function migrateLegacyVoices() {
  const legacy = Object.entries(settings.voices);
  if (!legacy.length || !setVoices.data) return;
  for (const [lang, name] of legacy) {
    const v = (setVoices.data[lang] || []).find((x) => x.name === name);
    if (v && v.gender in settings.voiceBy) settings.voiceBy[v.gender][lang] = name;
  }
  settings.voices = {};
  storeSettings();
}

function loadVoiceCatalog() {
  if (setVoices.data) return Promise.resolve(setVoices.data);
  if (!setVoices.loading) {
    setVoices.loading = fetch("/api/dub/voices")
      .then((res) => (res.ok ? res.json() : null))
      .catch(() => null)
      .then((d) => {
        setVoices.loading = null;
        if (d && typeof d === "object") { setVoices.data = d; migrateLegacyVoices(); }
        return setVoices.data;
      });
  }
  return setVoices.loading;
}

function stopSample() {
  setVoices.seq++;                                               // bỏ lần nghe thử đang chờ server (nếu có)
  if (setVoices.audio) { setVoices.audio.pause(); setVoices.audio = null; }
  if (setVoices.url) { URL.revokeObjectURL(setVoices.url); setVoices.url = null; }
  if (setVoices.busyBtn) { setVoices.busyBtn.removeAttribute("aria-busy"); setVoices.busyBtn = null; }
}

// Nghe thử bằng văn bản của người dùng: POST rồi phát file wav server trả về (đọc từng dòng nên chờ lâu hơn câu mẫu). Server chỉ đọc các dòng đầu
// (header `X-Doc-Dong: đã đọc/tổng`) thì báo cho người dùng biết phần bị cắt.
async function playCustomSample(lang, voice, btn, gender, text) {
  const mine = setVoices.seq;                                    // `stopSample()` (lần bấm khác, đóng hộp) tăng số này: kết quả về muộn thì bỏ
  setVoices.busyBtn = btn;
  btn.setAttribute("aria-busy", "true");
  try {
    const res = await fetch("/api/dub/sample", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lang, voice: voice || "", gender: gender || settings.gender, rate: settings.rate, text }),
    });
    if (!res.ok) {
      let msg = "Không nghe thử được văn bản này";
      try { const d = await res.json(); if (typeof d.detail === "string") msg = d.detail; } catch {}
      throw new Error(msg);
    }
    const blob = await res.blob();
    if (mine !== setVoices.seq) return;
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    setVoices.url = url;
    setVoices.audio = audio;
    audio.addEventListener("playing", () => btn.removeAttribute("aria-busy"));
    audio.addEventListener("ended", stopSample);
    audio.addEventListener("error", () => { stopSample(); toast("Không phát được âm thanh nghe thử"); });
    const [da, tong] = (res.headers.get("X-Doc-Dong") || "").split("/").map(Number);
    if (da && tong && da < tong) toast(`Chỉ đọc thử ${da}/${tong} dòng đầu (giới hạn độ dài)`);
    await audio.play();
  } catch (e) {
    if (mine !== setVoices.seq) return;
    stopSample();
    toast(e && e.name === "NotAllowedError" ? "Trình duyệt chặn tự phát âm thanh, hãy bấm loa lần nữa" : e && e.message ? e.message : "Không nghe thử được");
  }
}

function playSample(lang, voice, btn, gender) {
  stopSample();
  const text = sampleText().trim();
  if (text) { playCustomSample(lang, voice, btn, gender, text); return; }
  const params = new URLSearchParams({ lang, voice: voice || "", gender: gender || settings.gender, rate: String(settings.rate) });
  const audio = new Audio(`/api/dub/sample?${params}`);
  setVoices.audio = audio;
  setVoices.busyBtn = btn;
  btn.setAttribute("aria-busy", "true");
  audio.addEventListener("playing", () => btn.removeAttribute("aria-busy"));
  audio.addEventListener("ended", stopSample);
  audio.addEventListener("error", () => { stopSample(); toast("Không nghe thử được (giọng VieNeu cần cấu hình, giọng edge-tts cần mạng)"); });
  audio.play().catch(() => {});
}

// Sau khi đổi giọng ở một nơi thì dựng lại nơi kia (nơi vừa đổi giữ nguyên để không mất tiêu điểm)
function refreshVoiceUIs(origin) {
  if (origin !== "settings") buildSettingsVoices();
  if (origin !== "flow" && typeof wfRenderVoices === "function") wfRenderVoices();
}

// Một ô chọn giọng (nữ hoặc nam) của một ngôn ngữ, kèm nút nghe thử. Bỏ trống = giọng mặc định (ghi rõ tên).
function buildVoicePicker(lang, langName, gender, origin) {
  const wrap = document.createElement("div");
  wrap.className = "vpick";
  const sel = document.createElement("select");
  sel.setAttribute("aria-label", `Giọng ${GENDER_VI[gender]} · ${langName}`);
  sel.autocomplete = "off";
  const def = voiceDefault(lang, gender);
  const auto = document.createElement("option");
  auto.value = "";
  auto.textContent = def ? `Mặc định · ${voiceName(def)}` : "Tự chọn";
  sel.appendChild(auto);
  appendVoiceOptions(sel, voiceList(lang, gender), voiceLabel);
  const cur = (settings.voiceBy[gender] || {})[lang] || "";
  sel.value = cur;
  if (sel.value !== cur) sel.value = "";                         // giọng đã lưu không còn trong danh sách
  const play = document.createElement("button");
  play.type = "button";
  play.className = "btn secondary small";
  play.setAttribute("aria-label", `Nghe thử giọng ${GENDER_VI[gender]} ${langName}`);
  play.title = "Nghe thử";
  const ico = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  ico.setAttribute("class", "ico");
  ico.setAttribute("viewBox", "0 0 24 24");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", "img/icons.svg?v=4#ui-volume");
  ico.appendChild(use);
  play.appendChild(ico);
  sel.addEventListener("change", () => {
    const m = settings.voiceBy[gender];
    if (sel.value) m[lang] = sel.value; else delete m[lang];
    storeSettings();
    refreshVoiceUIs(origin);
  });
  play.addEventListener("click", () => playSample(lang, sel.value || (def ? def.name : ""), play, gender));
  wrap.append(sel, play);
  return wrap;
}

// Mỗi ngôn ngữ một hàng; mỗi giới tính trong `genders` một ô chọn (có nhãn Nữ/Nam khi hiện cả hai)
function buildVoiceRows(box, langs, genders, origin) {
  box.textContent = "";
  for (const l of langs) {
    const row = document.createElement("div");
    row.className = "set-voice";
    const name = document.createElement("span");
    name.textContent = langLabel(l.code);
    const picks = document.createElement("div");
    picks.className = "vpicks";
    for (const g of genders) {
      const p = buildVoicePicker(l.code, l.name, g, origin);
      if (genders.length > 1) {
        const tag = document.createElement("span");
        tag.className = "vpick-g";
        tag.appendChild(iconEl(g === "Female" ? "ui-female" : "ui-male"));
        tag.title = g === "Female" ? "Giọng nữ" : "Giọng nam";
        tag.setAttribute("aria-label", tag.title);
        p.prepend(tag);
        p.classList.add("tagged");
      }
      picks.appendChild(p);
    }
    row.append(name, picks);
    box.appendChild(row);
  }
}

// Mặc định chỉ hiện 2 ngôn ngữ đầu, bấm "Xem thêm" để mở hết
const VOICES_FOLDED = 2;
function foldVoiceRows(box, btn, open) {
  const rows = [...box.children];
  rows.forEach((r, i) => { r.hidden = !open && i >= VOICES_FOLDED; });
  btn.hidden = box.hidden || rows.length <= VOICES_FOLDED;
  btn.textContent = open ? "Thu gọn" : `Xem thêm (${rows.length - VOICES_FOLDED} ngôn ngữ)`;
  btn.setAttribute("aria-expanded", String(open));
}

let voicesOpen = false;
function buildSettingsVoices() {
  buildVoiceRows($("set-voices"), (dub.status && dub.status.languages) || [], ["Female", "Male"], "settings");
  updateVoicesFold();
}
function updateVoicesFold() {
  foldVoiceRows($("set-voices"), $("set-voices-more"), voicesOpen);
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

