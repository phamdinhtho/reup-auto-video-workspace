// Lắng nghe Firebase Realtime Database (module). Chỉ nghe nút nhỏ `<gốc>/_meta` (mỗi nút {updated_at, may, bytes}),
// không tải dữ liệu thật, nên tốn rất ít băng thông. Đổi nút nào thì bắn sự kiện `ar-firebase` trên window
// ({key, label, updated_at, may, mine}) để trang nào cần thì tự tải lại; chip ở thanh trên (#top-fb) hiện trạng thái.
// Server cục bộ chỉ chép bản từ Firebase về lúc khởi động, nên thay đổi từ máy khác được báo nhưng chưa tự áp dụng.
const NHAN = { profiles: "Kênh đã lưu", workflows: "Quy trình", schedule: "Lịch", dich_dang: "Nơi đăng", studio: "Studio", kho_chi_muc: "Kho" };
const chip = document.getElementById("top-fb");
const chu = document.getElementById("top-fb-t");
const thongTin = window.arFirebase || {};

function gio(ms) {
  try {
    return new Date(ms).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return "";
  }
}

function hienThi(trangThai, noiDung, tooltip) {
  if (!chip) return;
  chip.dataset.state = trangThai;
  chu.textContent = noiDung;
  chip.title = tooltip || "";
}

try {
  const fb = await import("./firebase.js");   // thiếu config.js (bị .gitignore) thì lỗi ở đây, không làm hỏng trang
  let daCoNen = false;
  const lanCuoi = {};
  fb.onValue(
    fb.ref(fb.db, `${thongTin.root}/_meta`),
    (snap) => {
      const meta = snap.val() || {};
      let moiNhat = 0;
      let tuMayKhac = null;
      for (const [key, v] of Object.entries(meta)) {
        if (!v || typeof v.updated_at !== "number") continue;
        moiNhat = Math.max(moiNhat, v.updated_at);
        if (daCoNen && lanCuoi[key] !== v.updated_at) {
          const mine = v.may === thongTin.may;
          window.dispatchEvent(new CustomEvent("ar-firebase", { detail: { key, label: NHAN[key] || key, updated_at: v.updated_at, may: v.may, mine } }));
          if (!mine) tuMayKhac = NHAN[key] || key;
        }
        lanCuoi[key] = v.updated_at;
      }
      daCoNen = true;
      if (tuMayKhac) {
        hienThi("wait", "Firebase · máy khác vừa đổi", `Máy khác vừa cập nhật "${tuMayKhac}". Khởi động lại AutoReup để áp dụng.`);
      } else {
        hienThi("ok", "Firebase · đã kết nối", moiNhat ? `Cập nhật gần nhất lúc ${gio(moiNhat)}` : "Chưa có dữ liệu trên Firebase");
      }
    },
    (loi) => hienThi("error", "Firebase · lỗi", String((loi && loi.message) || loi)),
  );
} catch (loi) {
  hienThi("error", "Firebase · lỗi", `Không nạp được Firebase (thiếu public/js/shared/config.js?): ${(loi && loi.message) || loi}`);
}
