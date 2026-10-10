/* Trang Chỉnh sửa: nguồn mặc định là video vừa lấy thông tin ở trang Tải video. */

// Kết quả lấy thông tin được trang Tải video chuyển sang qua sessionStorage
try { lastAnalysis = JSON.parse(sessionStorage.getItem(EDIT_HANDOFF_KEY)); } catch {}

$("edit-panel").style.display = "block";
document.body.classList.add("editor-mode");
if (lastAnalysis) $("e-name").value = slugify(lastAnalysis.title || "") || "video";
initEditTab();
window.addEventListener("pagehide", edPause);
