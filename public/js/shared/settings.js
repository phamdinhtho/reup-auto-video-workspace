/* Cài đặt (giọng đọc, giá trị mặc định) và quản lý dữ liệu trên máy; lưu ở localStorage, áp dụng cho mọi trang. */

/* ----- Cài đặt (giọng đọc, giá trị mặc định): lưu ở localStorage, áp dụng cho toàn trang ----- */
const SETTINGS_KEY = "clipnest-settings";
const SETTINGS_DEFAULT = { gender: "Male", rate: 15, voices: {}, langs: ["vi", "en", "es", "pt", "id", "fr", "ar", "hi", "th"], render: true, burn: false, srt: true, fbSrt: false };
function loadSettings() {
  let o = {};
  try { o = JSON.parse(localStorage.getItem(SETTINGS_KEY)) || {}; } catch {}
  const s = { ...SETTINGS_DEFAULT, voices: {}, langs: [...SETTINGS_DEFAULT.langs] };
  if (o.gender === "Female" || o.gender === "Male") s.gender = o.gender;
  if (Number.isFinite(o.rate)) s.rate = Math.max(-30, Math.min(30, Math.round(o.rate)));
  if (o.voices && typeof o.voices === "object") for (const [k, v] of Object.entries(o.voices)) if (typeof v === "string") s.voices[k] = v;
  if (Array.isArray(o.langs) && o.langs.length) { const ok = o.langs.filter((l) => typeof l === "string" && l in LANG_FLAGS && !["yue", "pl", "nl", "ms"].includes(l)); if (ok.length) s.langs = ok; }
  if (typeof o.render === "boolean") s.render = o.render;
  if (typeof o.burn === "boolean") s.burn = o.burn;
  if (typeof o.srt === "boolean") s.srt = o.srt;
  if (typeof o.fbSrt === "boolean") s.fbSrt = o.fbSrt;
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
    use.setAttribute("href", "img/icons.svg?v=3#ui-volume");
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
}

async function openSettings() {
  if (!dub.status) await loadDubStatus();
  await loadEditStatus();
  syncSettingsForm();
  $("settings").showModal();
  $("ck-note").textContent = "";
  loadCookies();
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
  Object.assign(settings, SETTINGS_DEFAULT, { voices: {}, langs: [...SETTINGS_DEFAULT.langs] });
  saveSettings();
  syncSettingsForm();
  toast("✓ Đã đặt lại mặc định");
});
