// Cài đặt: đồng bộ form với đối tượng settings và mở hộp thoại (openSettings).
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
