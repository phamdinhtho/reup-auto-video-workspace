// Cài đặt: đồng bộ form với đối tượng settings và mở hộp thoại (openSettings).
function syncSettingsForm() {
  for (const r of document.querySelectorAll('input[name="set-gender"]')) r.checked = r.value === (settings.autoGender ? "Auto" : settings.gender);
  $("set-rate").value = settings.rate;
  $("set-rate-l").textContent = `${settings.rate > 0 ? "+" : ""}${settings.rate}%`;
  $("set-emotion").checked = settings.emotion;
  $("set-render").checked = settings.render;
  $("set-srt").checked = settings.srt;
  $("set-fbsrt").checked = settings.fbSrt;
  $("set-burn").checked = settings.burn;
  $("set-burn").disabled = !(edStatus && edStatus.burn);
  buildSettingsLangs();
  buildSettingsVoices();
  syncSubStyleForm();
  syncGenreSelects();
  syncSettingsSummary();
}

// Dòng tóm tắt ở đầu mỗi mục thu gọn của hộp Cài đặt: nhìn một dòng là biết đã chọn gì mà không phải mở ra.
// Gọi lại sau mỗi lần lưu cài đặt (saveSettings ở core.js).
function syncSettingsSummary() {
  if (!$("set-acc-voice-s")) return;
  const rate = `${settings.rate > 0 ? "+" : ""}${settings.rate}%`;
  const who = settings.autoGender ? "Tự nhận dạng" : settings.gender === "Female" ? "Giọng nữ" : "Giọng nam";
  $("set-acc-voice-s").textContent = `${who} · ${rate}${settings.emotion ? " · biểu cảm" : ""}`;
  const out = [`${settings.langs.length} ngôn ngữ`, settings.render ? "video có tiếng lồng" : "chỉ mp3"];
  if (settings.srt) out.push(".srt");
  if (settings.burn) out.push("phụ đề cứng");
  $("set-acc-out-s").textContent = out.join(" · ");
  const opt = [...$("set-genre").options].find((o) => o.value === settings.genre);
  const genreText = settings.genre && opt ? opt.textContent : "Dịch chung";
  $("set-acc-tr-s").textContent = settings.styleNote ? `${genreText} + ghi chú` : genreText;
  const st = settings.subStyle;
  $("set-acc-sub-s").textContent = `${st.font} ${st.size}% · ${{ top: "trên", middle: "giữa", bottom: "dưới" }[st.position] || st.position}`;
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
    if (await loadVoiceCatalog()) {
      $("set-voices-note").textContent = "";
      buildSettingsVoices();
    } else {
      $("set-voices-note").textContent = "Không tải được danh sách giọng (cần mạng). Vẫn nghe thử được giọng tự chọn.";
    }
  }
}
