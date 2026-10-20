// Tab Quy trình 1: giọng đọc theo từng ngôn ngữ đã chọn (tên giọng nữ/nam đang dùng, đổi được, nghe thử).
// Dựng bằng buildVoiceRows của shared/settings/voices.js; lựa chọn lưu chung với hộp Cài đặt (settings.voiceBy).
let wfVoicesOpen = false;

function wfRenderVoices() {
  const box = $("wf-voices"), more = $("wf-voices-more");
  if (!box || !more) return;
  if (!dub.status || !setVoices.data) {                      // chưa có danh sách giọng (đang tải, hoặc chưa cài edge-tts)
    box.hidden = true;
    more.hidden = true;
    return;
  }
  const checked = document.querySelector('input[name="wf-gender"]:checked');
  const gender = checked ? checked.value : settings.gender;
  const picked = new Set([...$("wf-langs").querySelectorAll("input:checked")].map((i) => i.value));
  // Tự nhận dạng giới tính thì chưa biết dùng giọng nào: hiện cả hai ô Nữ và Nam cho mỗi ngôn ngữ
  buildVoiceRows(box, dub.status.languages.filter((l) => picked.has(l.code)), $("wf-auto-gender").checked ? ["Female", "Male"] : [gender], "flow");
  box.hidden = false;
  foldVoiceRows(box, more, wfVoicesOpen);
}

for (const r of document.querySelectorAll('input[name="wf-gender"]')) r.addEventListener("change", wfRenderVoices);
$("wf-auto-gender").addEventListener("change", () => {
  settings.autoGender = $("wf-auto-gender").checked;
  $("wf-multi-voice").disabled = !settings.autoGender;       // tách giọng theo từng người nói cần tự nhận dạng giọng
  storeSettings();
  wfRenderVoices();
  wfAccSync();
});
$("wf-multi-voice").addEventListener("change", () => { settings.multiVoice = $("wf-multi-voice").checked; storeSettings(); });
$("wf-cut-outro").addEventListener("change", () => { settings.cutOutro = $("wf-cut-outro").checked; storeSettings(); });
$("wf-langs").addEventListener("change", wfRenderVoices);
$("wf-all").addEventListener("click", wfRenderVoices);
$("wf-none").addEventListener("click", wfRenderVoices);
$("wf-voices-more").addEventListener("click", () => { wfVoicesOpen = !wfVoicesOpen; wfRenderVoices(); });
