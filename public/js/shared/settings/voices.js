// Cài đặt: giọng đọc (nghe thử, danh sách theo ngôn ngữ, thu gọn) và danh sách ngôn ngữ lồng tiếng.
// Giọng đọc từng ngôn ngữ và nghe thử
const setVoices = { data: null, audio: null, busyBtn: null };
function voiceLabel(v) {
  // Giọng VieNeu có sẵn nhãn từ server (tên không theo dạng vi-VN-HoaiMyNeural)
  const short = v.label || v.name.split("-").slice(2).join("-").replace(/Neural$/, "");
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

