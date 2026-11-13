// Cài đặt: nối các nút và ô của hộp thoại. Phải nạp SAU các file khác trong thư mục này.
$("settings-btn").addEventListener("click", openSettings);
$("reload-btn").addEventListener("click", () => location.reload());
$("set-close").addEventListener("click", () => $("settings").close());
$("settings").addEventListener("close", stopSample);
for (const r of document.querySelectorAll('input[name="set-gender"]')) {
  r.addEventListener("change", () => {
    settings.autoGender = r.value === "Auto";          // tự nhận dạng giữ nguyên nữ/nam gần nhất làm giọng dự phòng
    if (!settings.autoGender) settings.gender = r.value;
    saveSettings();
  });
}
$("set-rate").addEventListener("input", () => {
  settings.rate = Number($("set-rate").value);
  $("set-rate-l").textContent = `${settings.rate > 0 ? "+" : ""}${settings.rate}%`;
  saveSettings();
});
$("set-sample").value = loadSampleText();
$("set-sample").addEventListener("input", () => storeSampleText($("set-sample").value.slice(0, SAMPLE_TEXT_MAX)));
$("set-emotion").addEventListener("change", () => { settings.emotion = $("set-emotion").checked; saveSettings(); });
$("set-render").addEventListener("change", () => { settings.render = $("set-render").checked; saveSettings(); });
$("set-srt").addEventListener("change", () => { settings.srt = $("set-srt").checked; saveSettings(); });
$("set-fbsrt").addEventListener("change", () => { settings.fbSrt = $("set-fbsrt").checked; saveSettings(); });
$("set-burn").addEventListener("change", () => { settings.burn = $("set-burn").checked; saveSettings(); });
$("set-reset").addEventListener("click", () => {
  Object.assign(settings, SETTINGS_DEFAULT, { voices: {}, voiceBy: cleanVoiceBy(null), langs: [...SETTINGS_DEFAULT.langs], subStyle: { ...SETTINGS_DEFAULT.subStyle } });
  saveSettings();
  syncSettingsForm();
  toast("✓ Đã đặt lại mặc định");
});
