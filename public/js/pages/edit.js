/* Trang Chỉnh sửa: nguồn mặc định là video vừa lấy thông tin ở trang Tải video. */

// Kết quả lấy thông tin được trang Tải video chuyển sang qua sessionStorage
try { lastAnalysis = JSON.parse(sessionStorage.getItem(EDIT_HANDOFF_KEY)); } catch {}
// Mã tải của kết quả chỉ sống 30 phút: quá 25 phút thì bỏ, tránh nạp nguồn đã hết hạn (404)
if (lastAnalysis && Date.now() - (lastAnalysis._savedAt || 0) > 25 * 60 * 1000) {
  lastAnalysis = null;
  try { sessionStorage.removeItem(EDIT_HANDOFF_KEY); } catch {}
}

$("edit-panel").style.display = "block";
document.body.classList.add("editor-mode");
if (lastAnalysis) $("e-name").value = slugify(lastAnalysis.title || "") || "video";
initEditTab();
window.addEventListener("pagehide", edPause);
