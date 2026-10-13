/* Trang Chỉnh sửa: nguồn mặc định là video vừa lấy thông tin ở trang Tải video; mở bằng ?lib=<mã> thì lấy video trong Kho. */

// Mở từ Kho (nút "Chỉnh sửa" trên thẻ video): edit.html?lib=<mã mục>
const EDIT_LIB_ID = (() => {
  try { return new URLSearchParams(location.search).get("lib") || ""; } catch { return ""; }
})();

// Kết quả lấy thông tin được trang Tải video chuyển sang qua sessionStorage
if (!EDIT_LIB_ID) {
  try { lastAnalysis = JSON.parse(sessionStorage.getItem(EDIT_HANDOFF_KEY)); } catch {}
}
// Mã tải của kết quả chỉ sống 30 phút: quá 25 phút thì bỏ, tránh nạp nguồn đã hết hạn (404)
if (lastAnalysis && Date.now() - (lastAnalysis._savedAt || 0) > 25 * 60 * 1000) {
  lastAnalysis = null;
  try { sessionStorage.removeItem(EDIT_HANDOFF_KEY); } catch {}
}

$("edit-panel").style.display = "block";
document.body.classList.add("editor-mode");
if (lastAnalysis) $("e-name").value = slugify(lastAnalysis.title || "") || "video";
initEditTab().then(() => { if (EDIT_LIB_ID) edOpenLibraryById(EDIT_LIB_ID); });
window.addEventListener("pagehide", edPause);
