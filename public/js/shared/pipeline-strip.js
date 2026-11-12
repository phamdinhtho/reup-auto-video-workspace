/* Dải công đoạn của quy trình chuẩn, dùng chung (Tổng quan, Quy trình): tên ngắn, nhãn trạng thái và hàm dựng dải
   từ danh sách công đoạn server trả về (GET /api/library/{id}/stages). Khoá khớp STAGES ở backend/services/dung_video/quy_trinh_chuan.py;
   khoá lạ dùng nhãn của server. */

const PIPE_SHORT = {
  download: ["Tải về", "ui-download"], transcript: ["Lời gốc", "ui-captions"], translate: ["Dịch", "ui-globe"],
  gender: ["Giọng nam/nữ", "ui-volume"], voice: ["Lồng tiếng", "ui-mic"], render: ["Dựng video", "ui-film"], edit: ["Chỉnh sửa", "ui-scissors"],
  qc: ["Kiểm tra", "ui-eye"], cover: ["Ảnh bìa", "ui-image"], publish: ["Đăng bài", "ui-upload"],
  meta: ["Viết lại tên", "ui-wand"], product: ["Thành phẩm", "ui-package"], newcover: ["Ảnh bìa AI", "ui-image"],
};
const PIPE_STATE_TEXT = { done: "Hoàn thành", running: "Đang xử lý", pending: "Chờ xử lý", failed: "Lỗi", stale: "Cần làm lại", off: "Không dùng" };

// Bước do người dùng làm bằng tay (nút Gửi sang Studio, xuất ở trình chỉnh sửa): xanh như bước đã xong nhưng ghi rõ là làm tay
const PIPE_MANUAL_TEXT = { publish: "Đã gửi (thủ công)", edit: "Đã sửa (thủ công)" };

const pipeName = (s) => (PIPE_SHORT[s.key] || [s.label])[0];

// Các bước phụ thuộc vào `key` (trực tiếp hay gián tiếp, không gồm chính nó), theo thứ tự chạy; tính theo `needs` server trả về
function pipeAfter(stages, key) {
  const hit = new Set([key]);
  const out = [];
  for (const s of stages || []) {
    if (s.key !== key && (s.needs || []).some((n) => hit.has(n))) { hit.add(s.key); out.push(s); }
  }
  return out;
}

// Dựng dải vào <ol class="pipe">; không có `stages` thì hiện đủ các bước ở trạng thái chờ.
// opts.pick(bước) làm các bước bấm được (opts.canPick(bước) chọn bước nào, mặc định mọi bước đang áp dụng)
function renderPipelineStrip(box, stages, opts) {
  box.textContent = "";
  // "gender" chỉ có khi bật tự nhận dạng giọng nam/nữ nên không nằm trong dải mặc định
  const list = stages || Object.keys(PIPE_SHORT).filter((key) => key !== "gender").map((key) => ({ key, label: PIPE_SHORT[key][0], state: "pending" }));
  // Số cột theo số bước THẬT (dải từng có 9 bước nay có 13): CSS dùng để chia dải thành MỘT hàng hoặc hai hàng cân (7 + 6) thay vì 9 + 4 lệch
  box.style.setProperty("--pipe-n", String(list.length));
  box.style.setProperty("--pipe-half", String(Math.ceil(list.length / 2)));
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
    small.textContent = s.manual && s.state === "done" ? (PIPE_MANUAL_TEXT[s.key] || "Làm tay") : (PIPE_STATE_TEXT[s.state] || s.state);
    t.append(b, small);
    li.title = s.label + (s.error ? ": " + s.error : "");
    if (opts && opts.pick && s.state !== "off" && (!opts.canPick || opts.canPick(s))) {
      li.classList.add("pipe-step-act");
      li.tabIndex = 0;
      li.setAttribute("role", "button");
      li.title += " · Bấm để chạy lại từ bước này";
      li.addEventListener("click", () => opts.pick(s));
      li.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); opts.pick(s); }
      });
    }
    li.append(badge, t);
    box.appendChild(li);
  });
}
