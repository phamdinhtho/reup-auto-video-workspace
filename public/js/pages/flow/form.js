// Tab Quy trình 1: khởi tạo form (initFlowTab) và các ô phụ thuộc nhau (dựng video, phụ đề cứng).
async function initFlowTab() {
  if (!dub.status) await loadDubStatus();
  await loadEditStatus();
  const s = dub.status;
  if (!wf.built && s.languages.length) {
    wf.built = true;
    const sel = $("wf-vi-default");
    const auto = document.createElement("option");
    auto.value = "";
    auto.textContent = "Ngôn ngữ đầu tiên đã chọn";
    sel.appendChild(auto);
    for (const l of s.languages) {
      if (l.code === "vi") continue;
      const o = document.createElement("option");
      o.value = l.code;
      o.textContent = l.name;
      sel.appendChild(o);
    }
    for (const id of ["wf-src-lang", "wf-hardsub-lang"]) {            // ngôn ngữ nói / ngôn ngữ phụ đề trên hình
      for (const l of [...s.languages, { code: "yue", name: "Tiếng Quảng Đông" }]) {
        const o = document.createElement("option");
        o.value = l.code;
        o.textContent = l.name;
        $(id).appendChild(o);
      }
    }
    for (const [n, l] of s.languages.entries()) {
      const lab = document.createElement("label");
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.value = l.code;
      cb.checked = l.code === "vi" || settings.langs.includes(l.code);
      if (l.code === "vi") { cb.disabled = true; lab.title = "Luôn xuất audio tiếng Việt (dịch và lồng tiếng, hoặc tách từ tiếng gốc nếu video đã là tiếng Việt)"; }
      const sp = document.createElement("span");
      sp.textContent = `${n + 1} · ${l.name.replace(/^Tiếng /, "")}`;
      lab.append(cb, sp);
      $("wf-langs").appendChild(lab);
    }
  }
  const notes = [];
  if (!s.enabled) notes.push("Chỉ chạy được trên máy cá nhân có ffmpeg.");
  else if (!s.tts) notes.push("Chưa cài giọng đọc (pip install -r requirements-local.txt).");
  if (s.enabled && !sttReady(s)) notes.push("Chưa có bộ nhận dạng giọng nói: video không có phụ đề sẽ không chạy được.");
  if (!edStatus.burn) {
    $("wf-burn").checked = false;
  }
  $("wf-burn-note").hidden = !!edStatus.burn;
  wfSyncRender();
  $("wf-notes").textContent = notes.join(" ");
  $("wf-work").style.display = s.enabled && s.tts ? "" : "none";
  applySettings();
  if (!wf.hardDefault) { wf.hardDefault = true; wfHardAutoTick(); }   // "phụ đề in trên hình" mặc định tick (flow.html): che và in phụ đề mới bật theo như khi tự tick
  wfSyncHardSub();
  syncGenreSelects();
  wfSyncBed();
  if (wf.result) renderWfResult();
  wfRestore();
  if (s.enabled && s.tts) loadVoiceCatalog().then(wfRenderVoices);          // tên giọng nữ/nam theo ngôn ngữ đã chọn
  wfRenderTranslator();
}

// Ghi rõ AI nào sẽ dịch (GET /api/translate/status: current_name; lỗi thì server báo đang dùng Google). Gọi lại sau mỗi lần chạy xong.
async function wfRenderTranslator() {
  const box = $("wf-translator");
  if (!box) return;
  try {
    const res = await fetch("/api/translate/status");
    if (!res.ok) throw new Error();
    const d = await res.json();
    const label = `Dịch bằng: ${d.current_name || "Google Translate"}` + (d.warning ? " · AI vừa lỗi, đang dùng Google Translate" : "") + " · Bấm để đổi AI dịch";
    box.title = label;
    box.setAttribute("aria-label", label);
    box.classList.toggle("warn", !!d.warning);
    box.hidden = false;
  } catch { box.hidden = true; }
}

// Tắt render thì chỉ xuất mp3 + phụ đề: hiện ghi chú và khoá tuỳ chọn đốt phụ đề (cần dựng lại video)
function wfSyncRender() {
  const on = $("wf-render").checked;
  $("wf-render-note").hidden = on;
  $("wf-burn").disabled = !on || !(edStatus && edStatus.burn);
  if (typeof wfSyncHardSub === "function") wfSyncHardSub();
}
$("wf-render").addEventListener("change", wfSyncRender);

// Vị trí mẫu của dải che (% từ mép trên), cùng công thức với backend (`_mep_tren_dai_che`): cách mép 1%
const wfCoverPresetY = (pos, h) => ({ top: 1, middle: (100 - h) / 2, bottom: 100 - h - 1 })[pos];
const wfCover = { h: 8, pos: "bottom" };           // chiều cao và vị trí mẫu lần trước, để biết thanh canh đang ở vị trí mẫu hay đã canh tay

// Đổi vị trí mẫu thì thanh canh về vị trí mẫu; đổi chiều cao thì dải đang ở vị trí mẫu giữ nguyên kiểu (dưới vẫn sát đáy),
// còn dải đã canh tay giữ nguyên chỗ (chỉ bị kẹp lại cho nằm trong khung hình)
function wfSyncCoverY(trigger) {
  const y = $("wf-cover-y");
  const h = Number($("wf-cover-h").value), pos = $("wf-cover-pos").value;
  const wasPreset = Number(y.value) === wfCoverPresetY(wfCover.pos, wfCover.h);
  y.max = String(100 - h);
  if (trigger === "pos" || (trigger === "h" && wasPreset)) y.value = String(Math.round(wfCoverPresetY(pos, h)));
  wfCover.h = h;
  wfCover.pos = pos;
}
$("wf-cover-pos").addEventListener("change", () => { wfSyncCoverY("pos"); wfSyncHardSub(); });
$("wf-cover-h").addEventListener("input", () => wfSyncCoverY("h"));

// Dải che phủ lên video xem trước đúng chỗ sẽ che (hình có thể nhỏ hơn khung video vì chừa viền đen hai bên hoặc trên dưới)
function wfPlaceCoverPv() {
  const pv = $("wf-cover-pv"), v = $("wf-pv-video");
  const on = !$("wf-cover-sub").hidden && !$("wf-cover-fixed").hidden && !$("wf-preview").hidden && v.videoWidth > 0;
  pv.hidden = !on;
  if (!on) return;
  const cw = v.clientWidth, ch = v.clientHeight, k = Math.min(cw / v.videoWidth, ch / v.videoHeight);
  const pw = v.videoWidth * k, ph = v.videoHeight * k;
  const h = Number($("wf-cover-h").value) / 100, y = Number($("wf-cover-y").value) / 100;
  Object.assign(pv.style, { left: `${v.offsetLeft + (cw - pw) / 2}px`, width: `${pw}px`, top: `${v.offsetTop + (ch - ph) / 2 + y * ph}px`, height: `${h * ph}px` });
}
// Video xem trước thả nổi: cuộn khung xem trước lên khỏi màn hình thì video thu nhỏ ra góc phải dưới để vẫn nhìn được khi chỉnh form
// (nhất là lúc canh dải che). Khung giữ nguyên chiều cao nên không bị giật khi video bay ra; cuộn lại thì trả về chỗ cũ.
(function () {
  const box = $("wf-preview"), frame = box.querySelector(".wf-pv-frame");
  if (typeof IntersectionObserver !== "function") return;
  let floating = false;
  const set = (on) => {
    if (on === floating) return;
    floating = on;
    box.style.minHeight = on ? `${box.offsetHeight}px` : "";
    frame.classList.toggle("is-float", on);
    wfPlaceCoverPv();
  };
  new IntersectionObserver(([e]) => set(!box.hidden && !e.isIntersecting && e.boundingClientRect.top < 0), { threshold: 0 }).observe(box);
})();
$("wf-pv-video").addEventListener("loadedmetadata", wfPlaceCoverPv);
window.addEventListener("resize", wfPlaceCoverPv);
if (typeof ResizeObserver === "function") new ResizeObserver(wfPlaceCoverPv).observe($("wf-pv-video"));

// Dải che phủ lên server (null khi không che hoặc không dựng lại video). `top` chỉ gửi khi đã canh tay khác vị trí mẫu
function wfCoverBody() {
  if (!($("wf-hardsub").checked && $("wf-cover").checked && $("wf-render").checked)) return null;
  const h = Number($("wf-cover-h").value), pos = $("wf-cover-pos").value, y = Number($("wf-cover-y").value);
  return { mode: $("wf-cover-mode").value, position: pos, height: h / 100, top: y === Math.round(wfCoverPresetY(pos, h)) ? null : y / 100, auto: $("wf-cover-auto").checked };
}

// Video gốc có phụ đề in trên hình: hỏi tiếp có che không, có in phụ đề tiếng Việt mới lên không
function wfSyncHardSub() {
  const has = $("wf-hardsub").checked, render = $("wf-render").checked;
  $("wf-hardsub-sub").hidden = !has;
  $("wf-ocr-sub").hidden = !has;                                   // có phụ đề in trên hình thì lời gốc lấy từ chữ đó: hỏi vị trí chữ
  $("wf-cover").disabled = !render;
  const cover = has && render && $("wf-cover").checked;
  $("wf-cover-sub").hidden = !cover;
  $("wf-cover-fixed").hidden = $("wf-cover-auto").checked;           // dải cố định chỉ canh tay khi tắt tự dò
  $("wf-cover-h-l").textContent = `${$("wf-cover-h").value}%`;
  $("wf-cover-y-l").textContent = `${$("wf-cover-y").value}%`;
  wfPlaceCoverPv();
  const hsBurn = $("wf-hs-burn");
  hsBurn.checked = $("wf-burn").checked;
  hsBurn.disabled = $("wf-burn").disabled;
  const note = $("wf-hs-note");
  note.hidden = !has;
  note.textContent = !render ? "Che và in phụ đề cần bật \"Xuất video có tiếng lồng\" (dựng lại video)."
    : $("wf-burn").disabled ? "Chưa in được phụ đề lên hình: máy thiếu Pillow và libass."
    : cover && !hsBurn.checked ? "Đang che phụ đề gốc nhưng không in phụ đề mới: video sẽ có một dải đen/mờ không có chữ."
    : !cover && hsBurn.checked ? "Phụ đề mới sẽ in đè lên phụ đề cũ, nhìn dễ rối. Nên bật che phụ đề gốc."
    : "";
}
for (const id of ["wf-hardsub", "wf-cover", "wf-cover-h", "wf-cover-y", "wf-cover-auto"]) $(id).addEventListener("input", wfSyncHardSub);
// Bật "Video gốc đã có phụ đề in trên hình" thì che phụ đề gốc và in phụ đề tiếng Việt mới bật theo (tắt từng cái vẫn được);
// bỏ tick lại thì trả về như cũ những cái do việc bật tự đặt mà bạn chưa đụng tới
const wfHardAuto = { cover: false, burn: false };
function wfHardAutoTick() {
  const on = $("wf-hardsub").checked;
  for (const [key, box] of [["cover", $("wf-cover")], ["burn", $("wf-burn")]]) {
    if (on && !box.checked && !box.disabled) { box.checked = true; wfHardAuto[key] = true; }
    else if (!on && wfHardAuto[key]) { box.checked = false; wfHardAuto[key] = false; }
  }
  wfSyncHardSub();
}
$("wf-hardsub").addEventListener("change", wfHardAutoTick);
for (const [key, id] of [["cover", "wf-cover"], ["burn", "wf-burn"], ["burn", "wf-hs-burn"]]) $(id).addEventListener("change", () => { wfHardAuto[key] = false; });
$("wf-hs-burn").addEventListener("change", () => { $("wf-burn").checked = $("wf-hs-burn").checked; wfSyncHardSub(); });
$("wf-burn").addEventListener("change", wfSyncHardSub);
$("wf-render").addEventListener("change", wfSyncHardSub);
$("wf-vi-keep").addEventListener("change", () => { $("wf-vi-default").disabled = $("wf-vi-keep").checked; });
$("wf-all").addEventListener("click", () => { for (const i of $("wf-langs").querySelectorAll("input")) i.checked = true; });
$("wf-none").addEventListener("click", () => { for (const i of $("wf-langs").querySelectorAll("input")) i.checked = i.value === "vi"; });

