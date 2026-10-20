// Tab Quy trình 1: mẫu cấu hình. Một mẫu = ảnh chụp Cài đặt (giọng, tốc độ, phụ đề, thể loại...) + các lựa chọn đang có ở form
// (ngôn ngữ, giới tính giọng, xuất video, .srt, phụ đề cứng, duyệt phụ đề, giữ tiếng gốc). Lưu ở localStorage của trình duyệt này.
// Không đưa vào mẫu những thứ riêng của từng video: ngôn ngữ nói, phụ đề in trên hình, nhạc nền.
const WF_PRESET_KEY = "autoreup-presets";
const WF_PRESET_MAX = 12;
const WF_PRESET_NAME_MAX = 40;
let wfPresetDelTimer = null;

function wfPresetsLoad() {
  try {
    const arr = JSON.parse(localStorage.getItem(WF_PRESET_KEY));
    return Array.isArray(arr) ? arr.filter((p) => p && typeof p.name === "string" && p.settings && typeof p.settings === "object").slice(0, WF_PRESET_MAX) : [];
  } catch { return []; }
}
function wfPresetsStore(list) {
  try { localStorage.setItem(WF_PRESET_KEY, JSON.stringify(list.slice(0, WF_PRESET_MAX))); return true; } catch { return false; }
}

// Ảnh chụp hiện tại của form + Cài đặt
function wfPresetSnapshot() {
  const s = JSON.parse(JSON.stringify(settings));
  s.langs = [...$("wf-langs").querySelectorAll("input:checked")].map((i) => i.value);
  s.gender = document.querySelector('input[name="wf-gender"]:checked').value;
  s.autoGender = $("wf-auto-gender").checked;
  s.multiVoice = $("wf-multi-voice").checked;
  s.render = $("wf-render").checked;
  s.srt = $("wf-srt").checked;
  s.burn = !$("wf-burn").disabled && $("wf-burn").checked;
  s.review = $("wf-review").checked;
  delete s.voices;                                     // kiểu cũ, đã chuyển sang voiceBy
  return { settings: s, viKeep: $("wf-vi-keep").checked, viDefault: $("wf-vi-default").value || "" };
}

// Áp một mẫu: ghi đè Cài đặt (đây cũng là giá trị mặc định của các trang khác) rồi đồng bộ form
function wfPresetApply(p) {
  Object.assign(settings, cleanSettings(p.settings));
  storeSettings();
  applySettings();                                     // ngôn ngữ, giới tính, xuất video, .srt, duyệt phụ đề, giọng
  $("wf-vi-keep").checked = p.viKeep !== false;
  $("wf-vi-default").value = p.viDefault || "";
  $("wf-vi-default").disabled = $("wf-vi-keep").checked;
  syncGenreSelects();
  wfSyncBed();
  wfSyncHardSub();
  wfSyncRunLabel();
}

function wfPresetRender(selected) {
  const sel = $("wf-preset");
  sel.textContent = "";
  const none = document.createElement("option");
  none.value = "";
  none.textContent = "Không dùng mẫu";
  sel.appendChild(none);
  for (const p of wfPresetsLoad()) {
    const o = document.createElement("option");
    o.value = p.name;
    o.textContent = p.name;
    sel.appendChild(o);
  }
  sel.value = [...sel.options].some((o) => o.value === selected) ? selected : "";
  $("wf-preset-del").hidden = !sel.value;
}

function wfPresetNote(text) { $("wf-preset-note").textContent = text; }

function wfPresetResetDel() {
  clearTimeout(wfPresetDelTimer);
  wfSetBtnIcon($("wf-preset-del"), "ui-trash", "Xoá mẫu đang chọn");
  $("wf-preset-del").dataset.armed = "";
}

$("wf-preset").addEventListener("change", () => {
  wfPresetResetDel();
  const name = $("wf-preset").value;
  $("wf-preset-del").hidden = !name;
  if (!name) return wfPresetNote("");
  const p = wfPresetsLoad().find((x) => x.name === name);
  if (!p) return wfPresetRender("");
  wfPresetApply(p);
  wfPresetNote(`Đã áp dụng mẫu "${name}". Giọng, tốc độ, kiểu phụ đề và thể loại trong Cài đặt cũng đổi theo.`);
});

$("wf-preset-save").addEventListener("click", () => {
  const box = $("wf-preset-new");
  box.hidden = !box.hidden;
  if (box.hidden) return;
  $("wf-preset-name").value = $("wf-preset").value;
  $("wf-preset-name").focus();
});
$("wf-preset-cancel").addEventListener("click", () => { $("wf-preset-new").hidden = true; });

$("wf-preset-ok").addEventListener("click", () => {
  const name = $("wf-preset-name").value.trim().slice(0, WF_PRESET_NAME_MAX);
  if (!name) return wfPresetNote("Hãy đặt tên cho mẫu.");
  if (!$("wf-langs").querySelectorAll("input:checked").length) return wfPresetNote("Hãy chọn ít nhất một ngôn ngữ.");
  const list = wfPresetsLoad();
  const at = list.findIndex((p) => p.name === name);
  if (at < 0 && list.length >= WF_PRESET_MAX) return wfPresetNote(`Tối đa ${WF_PRESET_MAX} mẫu, hãy xoá bớt một mẫu.`);
  const entry = { name, ...wfPresetSnapshot() };
  if (at >= 0) list[at] = entry; else list.push(entry);
  if (!wfPresetsStore(list)) return wfPresetNote("Không lưu được mẫu (trình duyệt chặn lưu trữ).");
  $("wf-preset-new").hidden = true;
  wfPresetRender(name);
  wfPresetNote(`Đã ${at >= 0 ? "cập nhật" : "lưu"} mẫu "${name}".`);
});
$("wf-preset-name").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("wf-preset-ok").click(); } });

// Xoá cần bấm hai lần (lần đầu đổi biểu tượng nút thành cảnh báo "Bấm lại để xoá", tự về nếu không bấm tiếp)
$("wf-preset-del").addEventListener("click", () => {
  const btn = $("wf-preset-del");
  const name = $("wf-preset").value;
  if (!name) return;
  if (!btn.dataset.armed) {
    btn.dataset.armed = "1";
    wfSetBtnIcon(btn, "ui-alert", "Bấm lại để xoá");
    wfPresetNote("Bấm lại nút để xoá mẫu này.");
    wfPresetDelTimer = setTimeout(wfPresetResetDel, 4000);
    return;
  }
  wfPresetResetDel();
  wfPresetsStore(wfPresetsLoad().filter((p) => p.name !== name));
  wfPresetRender("");
  wfPresetNote(`Đã xoá mẫu "${name}".`);
});

wfPresetRender("");
