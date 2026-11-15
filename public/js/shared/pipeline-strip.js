/* Dải công đoạn của quy trình chuẩn, dùng chung (Tổng quan, Quy trình): tên ngắn, nhãn trạng thái và hàm dựng dải
   từ danh sách công đoạn server trả về (GET /api/library/{id}/stages). Khoá khớp STAGES ở backend/dung_video/services/quy_trinh_chuan.py;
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

// Dải gộp các công đoạn thành 6 yếu tố (cộng nhóm Thành phẩm và Đăng bài khi có), cùng cách gộp với trang Kết quả video (`san_sang.NHOM_HIEN_THI` ở backend):
// 1 Nhận video gốc, 2 Trích xuất lời thoại và mốc thời gian, 3 Dịch nội dung và biên tập phụ đề, 4 Lồng tiếng và trộn âm, 5 Chỉnh sửa tự động và dựng video,
// 6 Kiểm tra thành phẩm. CHỈ là lớp trình bày: mã công đoạn, chữ ký và việc chạy lại vẫn theo từng công đoạn (`members`).
const PIPE_DOC_LAP_TEN = { meta: "Viết lại tên và mô tả", newcover: "Ảnh bìa mới bằng AI", cover: "Ảnh bìa tiếng Việt" };
const PIPE_NHOM = [
  { id: "nhan_video", ten: () => "Nhận video gốc", ngan: "Nhận video", icon: "ui-download", keys: ["download"] },
  { id: "trich_xuat", ten: () => "Trích xuất lời thoại và mốc thời gian", ngan: "Lời thoại", icon: "ui-captions", keys: ["transcript", "gender"] },
  { id: "dich", ten: (k) => (k.includes("translate") ? "Dịch nội dung và biên tập phụ đề" : "Viết lại tên và mô tả"), ngan: "Dịch", icon: "ui-globe", keys: ["translate"] },
  { id: "long_tieng", ten: () => "Lồng tiếng và trộn âm", ngan: "Lồng tiếng", icon: "ui-mic", keys: ["voice"] },
  { id: "dung", ten: (k) => (k.includes("edit") && k.includes("render") ? "Chỉnh sửa tự động và dựng video" : k.includes("render") ? "Dựng video" : "Chỉnh sửa tự động"), ngan: "Dựng video", icon: "ui-film", keys: ["render", "edit"] },
  { id: "kiem_tra", ten: () => "Kiểm tra thành phẩm", ngan: "Kiểm tra", icon: "ui-eye", keys: ["qc"] },
  { id: "thanh_pham", ten: () => "Lưu thành phẩm vào Kho", ngan: "Thành phẩm", icon: "ui-package", keys: ["product"] },
  // Bước ĐỘC LẬP (16/11/2026, khớp DOC_LAP ở backend/tang/services/san_sang.py): chạy song song với chuỗi, làm lại không kéo theo bước khác
  { id: "doc_lap", ten: (k) => (k.length > 1 ? "Bước độc lập: tên, mô tả và ảnh bìa" : PIPE_DOC_LAP_TEN[k[0]]), ngan: "Độc lập", icon: "ui-image", keys: ["meta", "newcover", "cover"] },
  { id: "publish", ten: () => "Gửi sang Studio", ngan: "Đăng bài", icon: "ui-upload", keys: ["publish"] },
];
const PIPE_UU_TIEN = ["running", "failed", "stale", "pending", "done"];   // trạng thái của nhóm = trạng thái "xấu nhất" của các công đoạn đang dùng trong nhóm

// Gộp danh sách công đoạn server trả về thành các nhóm: [{key (công đoạn đầu), label, short, icon, state, manual, error, members}]. Công đoạn "off" không tính; nhóm không còn công
// đoạn nào đang dùng thì bỏ. Công đoạn lạ (không thuộc nhóm nào) đứng riêng ở cuối với nhãn của server.
function pipeGroups(stages) {
  const list = stages || [];
  const out = [];
  for (const g of PIPE_NHOM) {
    const members = list.filter((s) => g.keys.includes(s.key) && s.state !== "off");
    if (!members.length) continue;
    const state = PIPE_UU_TIEN.find((st) => members.some((m) => m.state === st)) || "pending";
    out.push({ key: members[0].key, label: g.ten(members.map((m) => m.key)), short: g.ngan, icon: g.icon, state, members,
      manual: state === "done" && members.every((m) => m.manual), error: (members.find((m) => m.error) || {}).error });
  }
  for (const s of list) {
    if (s.state === "off" || PIPE_NHOM.some((g) => g.keys.includes(s.key))) continue;
    out.push({ key: s.key, label: s.label, short: pipeName(s), icon: (PIPE_SHORT[s.key] || [0, "ui-flow"])[1], state: s.state, members: [s], manual: !!s.manual, error: s.error });
  }
  return out;
}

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
  // Chưa có video: hiện đúng 6 yếu tố của quy trình, đang chờ
  const goc = stages || ["download", "transcript", "translate", "voice", "render", "qc"].map((key) => ({ key, label: PIPE_SHORT[key][0], state: "pending" }));
  const list = pipeGroups(goc);
  // Số cột theo số bước THẬT: CSS dùng để chia dải thành MỘT hàng hoặc hai hàng cân
  box.style.setProperty("--pipe-n", String(list.length));
  box.style.setProperty("--pipe-half", String(Math.ceil(list.length / 2)));
  list.forEach((s, n) => {
    const name = s.short;
    const icon = s.icon;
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
    li.title = s.label + (s.error ? ": " + s.error : "")
      + (s.members.length > 1 ? "\n" + s.members.map((m) => `• ${m.label}: ${PIPE_STATE_TEXT[m.state] || m.state}`).join("\n") : "");
    // Bấm nhóm = chạy lại từ công đoạn ĐẦU TIÊN của nhóm mà người gọi cho phép (ví dụ nhóm "Nhận video gốc" chỉ có Tải về nên không bấm được)
    const chon = opts && opts.pick ? s.members.find((m) => !opts.canPick || opts.canPick(m)) : null;
    if (chon) {
      li.classList.add("pipe-step-act");
      li.tabIndex = 0;
      li.setAttribute("role", "button");
      li.title += `\nBấm để chạy lại từ «${chon.label}»`;
      li.addEventListener("click", () => opts.pick(chon));
      li.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); opts.pick(chon); }
      });
    }
    li.append(badge, t);
    box.appendChild(li);
  });
}
