// Tab Quy trình 1: bước sau khi dựng video, chỉnh sửa tự động. Form chỉ chụp lựa chọn (wfPostOptions) rồi gửi cùng `options` của
// POST /api/library/{id}/process; server làm hết: chỉnh sửa nằm trong tác vụ lồng tiếng (DubJob.auto_edit). Ở đây chỉ hiện tiến độ của bước
// "Chỉnh sửa tự động" theo chữ tiến độ của tác vụ. Mặc định TẮT.
// ĐĂNG KHÔNG CÒN Ở ĐÂY (06/11/2026): quy trình chỉ xử lý video; thành phẩm nằm trong Kho rồi tầng Studio mới đăng (trang Điều phối, việc "Đăng thành phẩm").
const wfPost = { seq: 0, edit: false };
const WF_POST_OFF = "Không bật: tick mục \"Chỉnh sửa tự động\" ở form trước khi chạy";

// Bật/tắt ô con và dòng tóm tắt; bước cần dựng lại video nên khoá khi tắt "Xuất video có tiếng lồng"
function wfPostSync() {
  const render = $("wf-render").checked;
  $("wf-edit").disabled = !render;
  const edit = render && $("wf-edit").checked;
  $("wf-edit-sub").hidden = !edit;
  $("wf-acc-post-s").textContent = !render ? "cần xuất video" : edit ? `chỉnh sửa ${$("wf-edit-format").selectedOptions[0].textContent.split(" (")[0].toLowerCase()}` : "tắt";
}

// Phần `options` thêm vào lần chạy tay. Chỉ có khoá khi bước đó được bật: không bật thì server chạy như trước
function wfPostOptions() {
  const out = {};
  if (!$("wf-render").checked) return out;
  if ($("wf-edit").checked) {
    const num = (id) => Math.min(600, Math.max(0, Number($(id).value) || 0));
    out.auto_edit = { trim_start: num("wf-edit-trim-start"), trim_end: num("wf-edit-trim-end"), format: $("wf-edit-format").value, fit: $("wf-edit-fit").value };
  }
  return out;
}

// Không còn gì cần xác nhận trước khi chạy (đăng công khai đã chuyển sang tầng Studio); giữ hàm để chỗ gọi không phải đổi
async function wfPostConfirm() {
  return true;
}

// Đầu mỗi lần chạy một video: bước hiện để quan sát; không bật thì ghi rõ "Không bật" (và dải tiến độ của tác vụ lồng tiếng bỏ qua bước chỉnh sửa,
// xem wfDubProgress). Bước đăng không còn ở quy trình nên luôn ẩn.
function wfPostPrepare(post) {
  wfPost.seq++;
  wfPost.edit = !!post.auto_edit;
  wfStep(WF_STEP.EDIT, "pending", post.auto_edit ? "Sẽ chỉnh sửa tự động sau khi dựng xong" : WF_POST_OFF);
}

// Tác vụ lồng tiếng đã xong. Chỉnh sửa tự động nằm trong tác vụ nên biết kết quả ngay
function wfPostAfterDub(libId, post, st) {
  if (post.auto_edit) {
    const err = st.result && st.result.edit_error;
    wfStep(WF_STEP.EDIT, err ? "error" : "done", err || "Đã chỉnh sửa tự động (khung hình, điểm cắt)");
  }
}

$("wf-form").addEventListener("change", wfPostSync);
$("wf-form").addEventListener("input", wfPostSync);
wfPostSync();
