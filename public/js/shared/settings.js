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
  loadDataUsage();
  $("settings").showModal();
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
const fmtBytes = (n) => n <= 0 ? "0 KB" : n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : n >= 1e6 ? Math.round(n / 1e6) + " MB" : Math.max(1, Math.round(n / 1e3)) + " KB";
let dataUsage = null;
async function loadDataUsage() {
  const info = $("set-data-info");
  try {
    const res = await fetch("/api/data/usage");
    if (!res.ok) throw new Error();
    const u = dataUsage = await res.json();
    const gen = u.jobs + u.uploads + u.tmp;
    info.textContent = `File đã tạo: ${fmtBytes(gen)} (${u.job_count} tác vụ). Mô hình nhận dạng giọng nói: ${fmtBytes(u.models)}.`;
    $("set-clear").disabled = $("set-manage").disabled = false;
    if ($("data-dlg").open) renderDataDialog();
  } catch {
    dataUsage = null;
    info.textContent = "Cần cài ffmpeg để dùng (hoặc đang đặt EDITOR=0).";
    $("set-clear").disabled = $("set-manage").disabled = true;
  }
}
// Hộp thoại quản lý: liệt kê từng mục (tác vụ, file tải lên, file tạm, mô hình, logo) kèm nút xoá riêng
const DATA_GROUPS = [
  ["job", "Tác vụ (mp3, phụ đề, video lồng tiếng)"],
  ["upload", "File tải lên"],
  ["tmp", "File tạm"],
  ["model", "Mô hình nhận dạng giọng nói"],
  ["logo", "Logo"],
];
const JOB_STATUS = { queued: "đang chờ", running: "đang chạy", done: "xong", error: "lỗi", paused: "tạm dừng" };
function renderDataDialog() {
  const u = dataUsage;
  const list = $("dd-list");
  list.textContent = "";
  if (!u) return;
  $("dd-summary").textContent = `Tổng ${fmtBytes(u.jobs + u.uploads + u.tmp + u.models + u.logo)}: file đã tạo ${fmtBytes(u.jobs + u.uploads + u.tmp)}, mô hình ${fmtBytes(u.models)}, logo ${fmtBytes(u.logo)}.`;
  let any = false;
  for (const [group, title] of DATA_GROUPS) {
    const items = u.entries.filter((e) => e.group === group);
    if (!items.length) continue;
    any = true;
    const h = document.createElement("div");
    h.className = "dd-title";
    h.textContent = title;
    list.appendChild(h);
    for (const e of items) {
      const row = document.createElement("div");
      row.className = "dd-row";
      const text = document.createElement("div");
      text.className = "dd-text";
      const name = document.createElement("span");
      name.className = "dd-name";
      name.textContent = e.label || "(không tên)";
      const meta = document.createElement("small");
      const when = e.created ? new Date(e.created * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "";
      meta.textContent = [e.kind, e.status && (JOB_STATUS[e.status] || e.status), when].filter(Boolean).join(" · ");
      text.append(name, meta);
      const size = document.createElement("b");
      size.textContent = fmtBytes(e.size);
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn secondary small";
      del.textContent = e.status === "queued" || e.status === "running" ? "Dừng & xoá" : "Xoá";
      del.addEventListener("click", () => deleteDataEntry(e, del));
      row.append(text, size, del);
      list.appendChild(row);
    }
  }
  if (!any) {
    const empty = document.createElement("div");
    empty.className = "hint";
    empty.textContent = "Chưa có dữ liệu nào.";
    list.appendChild(empty);
  }
  $("dd-clear").disabled = !u.entries.some((e) => ["job", "upload", "tmp"].includes(e.group));
  $("dd-clear-all").disabled = !u.entries.length;
}
// Xoá khoá tác vụ quy trình; trang Quy trình (flow.js) còn dọn luôn khung kết quả đang hiển thị
function clearWorkflowJob() {
  try { localStorage.removeItem(WF_JOB_KEY); } catch {}
  if (typeof resetWorkflowView === "function") resetWorkflowView();
}
async function deleteDataEntry(e, btn) {
  const warn = e.group === "model" ? ` Muốn dùng lại phải tải về (${fmtBytes(e.size)}).` : "";
  if (!confirm(`Xoá "${e.label || e.id}"?${warn} Không khôi phục được.`)) return;
  btn.disabled = true;
  try {
    const res = await fetch(`/api/data/items/${e.group}/${encodeURIComponent(e.id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error();
    if (e.group === "job") {
      let cur; try { cur = (JSON.parse(localStorage.getItem(WF_JOB_KEY)) || {}).id; } catch {}
      if (cur === e.id) clearWorkflowJob();
    }
    toast("✓ Đã xoá");
  } catch {
    toast("Không xoá được, thử lại sau");
  }
  loadDataUsage();
}
async function clearData(everything) {
  const what = everything ? "TOÀN BỘ dữ liệu (file đã tạo, mô hình nhận dạng giọng nói, logo)" : "toàn bộ file đã tạo (mp3, phụ đề, video lồng tiếng, file tải lên)";
  if (!confirm(`Xoá ${what}? Không khôi phục được.`)) return;
  try {
    const res = await fetch("/api/data/generated" + (everything ? "?everything=true" : ""), { method: "DELETE" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error();
    clearWorkflowJob();
    toast(d.skipped ? `✓ Đã xoá. Bỏ qua ${d.skipped} tác vụ đang chạy (hãy huỷ rồi xoá lại)` : "✓ Đã xoá");
  } catch {
    toast("Không xoá được, thử lại sau");
  }
  loadDataUsage();
}
$("set-manage").addEventListener("click", () => { renderDataDialog(); $("data-dlg").showModal(); loadDataUsage(); });
$("dd-close").addEventListener("click", () => $("data-dlg").close());
$("dd-clear").addEventListener("click", () => clearData(false));
$("dd-clear-all").addEventListener("click", () => clearData(true));
$("set-clear").addEventListener("click", () => clearData(false));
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
