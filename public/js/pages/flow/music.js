// Tab Quy trình 1: nhạc nền và trộn tiếng gốc (wfSyncBed, các ô âm lượng).
/* ----- Nhạc nền và trộn âm lượng (tuỳ chọn khác của quy trình 1) ----- */
function wfSyncBed() {
  $("wf-music-vol").value = Math.round(settings.musicVol * 100);
  $("wf-music-vol-l").textContent = `${Math.round(settings.musicVol * 100)}%`;
  $("wf-orig-vol").value = Math.round(settings.origVol * 100);
  $("wf-orig-vol-l").textContent = settings.origVol > 0 ? `${Math.round(settings.origVol * 100)}%` : "tắt";
  $("wf-duck").checked = settings.duck;
  $("wf-duck").disabled = settings.origVol <= 0;
  $("wf-music-name").textContent = wf.music ? wf.music.name : "Chưa chọn";
  $("wf-music-clear").hidden = !wf.music;
  $("wf-music-vol").disabled = !wf.music;
}
$("wf-music-vol").addEventListener("input", () => { settings.musicVol = Number($("wf-music-vol").value) / 100; saveSettings(); wfSyncBed(); });
$("wf-orig-vol").addEventListener("input", () => { settings.origVol = Number($("wf-orig-vol").value) / 100; saveSettings(); wfSyncBed(); });
$("wf-duck").addEventListener("change", () => { settings.duck = $("wf-duck").checked; saveSettings(); });
$("wf-music-clear").addEventListener("click", () => { wf.music = null; wfSyncBed(); });
$("wf-music-file").addEventListener("change", async () => {
  const input = $("wf-music-file");
  const file = input.files && input.files[0];
  input.value = "";
  if (!file) return;
  try {
    const up = await uploadEditFile(file);   // dùng chung với trình chỉnh sửa; mã tải lên sống 6 giờ
    if (!up.has_audio) throw new Error("File này không có âm thanh.");
    wf.music = { id: up.id, name: file.name };
  } catch (e) {
    wf.music = null;
    toast(e.message);
  }
  wfSyncBed();
});

