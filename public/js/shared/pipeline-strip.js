/* Dải công đoạn của quy trình chuẩn, dùng chung (Tổng quan, Quy trình): tên ngắn, nhãn trạng thái và hàm dựng dải
   từ danh sách công đoạn server trả về (GET /api/library/{id}/stages). Khoá khớp STAGES ở backend/services/dung_video/quy_trinh_chuan.py;
   khoá lạ dùng nhãn của server. */

const PIPE_SHORT = {
  download: ["Tải về", "ui-download"], transcript: ["Lời gốc", "ui-captions"], translate: ["Dịch", "ui-globe"],
  gender: ["Giọng nam/nữ", "ui-volume"], voice: ["Lồng tiếng", "ui-mic"], render: ["Dựng video", "ui-film"], edit: ["Chỉnh sửa", "ui-scissors"],
  qc: ["Kiểm tra", "ui-eye"], cover: ["Ảnh bìa", "ui-image"], publish: ["Gửi Studio", "ui-upload"],
};
const PIPE_STATE_TEXT = { done: "Hoàn thành", running: "Đang xử lý", pending: "Chờ xử lý", failed: "Lỗi", stale: "Cần làm lại", off: "Không dùng" };

// Dựng dải vào <ol class="pipe">; không có `stages` thì hiện đủ các bước ở trạng thái chờ
function renderPipelineStrip(box, stages) {
  box.textContent = "";
  // "gender" chỉ có khi bật tự nhận dạng giọng nam/nữ nên không nằm trong dải mặc định
  const list = stages || Object.keys(PIPE_SHORT).filter((key) => key !== "gender").map((key) => ({ key, label: PIPE_SHORT[key][0], state: "pending" }));
  list.forEach((s, n) => {
    const [name, icon] = PIPE_SHORT[s.key] || [s.label, "ui-flow"];
    const li = document.createElement("li");
    li.className = "pipe-step";
    li.dataset.state = s.state;
    const badge = document.createElement("span");
    badge.className = "pipe-ico";
    badge.appendChild(iconEl(s.state === "done" ? "ui-check" : s.state === "failed" ? "ui-alert" : icon));
    const t = document.createElement("span");
    t.className = "pipe-t";
    const b = document.createElement("b");
    b.textContent = `${n + 1}. ${name}`;
    const small = document.createElement("small");
    small.textContent = PIPE_STATE_TEXT[s.state] || s.state;
    t.append(b, small);
    li.title = s.label + (s.error ? ": " + s.error : "");
    li.append(badge, t);
    box.appendChild(li);
  });
}
