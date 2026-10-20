// Tab Quy trình 1: các mục thu gọn của cột tuỳ chọn (mở được nhiều mục cùng lúc: không đặt thuộc tính name chung cho <details>) và dòng tóm tắt
// ở đầu mỗi mục, để nhìn một dòng là biết đã chọn gì mà không phải mở ra. Chỉ đọc trạng thái form, không đổi giá trị nào.
const WF_LANG_NAMES_SHOWN = 4;

// Tên ngắn của các ngôn ngữ đã tick ("1 · Việt" -> "Việt"), theo thứ tự trong danh sách
function wfLangNames() {
  return [...$("wf-langs").querySelectorAll("input:checked")].map((i) => {
    const t = i.parentElement.querySelector("span");
    return ((t && t.textContent) || i.value).replace(/^\d+\s*·\s*/, "").replace(/\s*\(.*\)$/, "");
  });
}

function wfAccSync() {
  const names = wfLangNames();
  const more = names.length > WF_LANG_NAMES_SHOWN ? `, +${names.length - WF_LANG_NAMES_SHOWN}` : "";
  $("wf-langs-sum").textContent = names.length ? `${names.slice(0, WF_LANG_NAMES_SHOWN).join(" · ")}${more}` : "Chưa chọn";
  const gender = document.querySelector('input[name="wf-gender"]:checked');
  const genre = $("wf-genre");
  const genreText = genre.value && genre.selectedOptions[0] ? ` · ${genre.selectedOptions[0].textContent}` : "";
  const voiceText = $("wf-auto-gender").checked ? "giọng theo người nói" : `giọng ${gender && gender.value === "Female" ? "nữ" : "nam"}`;
  $("wf-acc-voice-s").textContent = `${names.length} ngôn ngữ · ${voiceText}${genreText}`;

  const src = $("wf-src-lang");
  const srcText = src.value && src.selectedOptions[0] ? src.selectedOptions[0].textContent.replace(/^Tiếng /, "") : "theo nền tảng";
  const hard = $("wf-hardsub").checked ? " · lấy lời từ chữ trên hình" : "";
  $("wf-acc-src-s").textContent = `Nói: ${srcText}${hard}`;

  const out = [$("wf-render").checked ? "video có tiếng lồng" : "chỉ mp3 và phụ đề"];
  if ($("wf-review").checked) out.push("duyệt phụ đề");
  $("wf-acc-out-s").textContent = out.join(" · ");
}

// Mở/đóng bảng chọn ngôn ngữ (16 ô); mặc định đóng, chỉ hiện dòng tóm tắt
$("wf-langs-edit").addEventListener("click", () => {
  const box = $("wf-langs-box");
  box.hidden = !box.hidden;
  $("wf-langs-edit").setAttribute("aria-expanded", String(!box.hidden));
  wfSetBtnIcon($("wf-langs-edit"), box.hidden ? "ui-edit" : "ui-check", box.hidden ? "Chọn ngôn ngữ" : "Xong");
});

$("wf-form").addEventListener("change", wfAccSync);
$("wf-form").addEventListener("input", wfAccSync);
// Danh sách ngôn ngữ được dựng bất đồng bộ (initFlowTab) và mẫu cấu hình đổi form bằng mã: cập nhật cả hai trường hợp
new MutationObserver(wfAccSync).observe($("wf-langs"), { childList: true });
wfAccSync();
wfTipify($("wf-form"));
wfTipify($("wf-auto"));
