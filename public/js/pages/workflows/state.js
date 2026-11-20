/* Trang Lịch, phần "Quy trình theo lịch": nhiều quy trình, mỗi cái có nguồn video và lịch riêng (backend/tu_dong_hoa/services/quy_trinh.py).
   Tuỳ chọn xử lý (ngôn ngữ, giọng...) được lưu từ tab Quy trình; ở đây xem, đặt nguồn, lịch, chạy ngay, huỷ, xoá. */

const wa = { list: [], ready: null, kho: [], timer: null, editing: new Set(), open: new Set(), voices: null, profiles: null, dangOpen: new Set(), dangTimer: null,
  huy: new Set(), nhan: false, choVe: false };

const WA_STATUS = { queued: "đang chờ", preparing: "đang chuẩn bị", running: "đang lồng tiếng", done: "xong", error: "lỗi", paused: "tạm dừng", cancelled: "đã huỷ", skipped: "bỏ qua" };
const WA_MODES = { daily: "Hằng ngày vào giờ", interval: "Cứ sau một khoảng", after_crawl: "Sau khi \"Chỉ lấy video về Kho\" chạy xong" };

async function waLoad() {
  let d;
  try {
    const res = await fetch("/api/workflows");
    d = await jsonOrEmpty(res);
    if (!res.ok) return;
  } catch { return; }
  wa.list = d.workflows;
  wa.ready = d.ready;
  for (const id of [...wa.huy]) if (!wa.list.some((w) => w.id === id && w.run && w.run.status === "running")) wa.huy.delete(id);
  waVeKhiRanh();
  clearTimeout(wa.timer);
  if (wa.list.some((w) => (w.run && w.run.status === "running") || w.cho)) wa.timer = setTimeout(waLoad, 2000);   // còn lần chờ: theo dõi tới lúc nó chạy
}

// Bảng được dựng lại mỗi lần thăm dò (2 giây khi có quy trình đang chạy). Dựng lại ĐÚNG lúc đang nhấn chuột thì nút dưới tay bị thay bằng nút mới và
// trình duyệt bỏ cú click (nhấn ở nút cũ, nhả ở nút mới): nút Huỷ, Chạy ngay, công tắc "không nghe lời". Đang nhấn trong bảng thì hoãn tới lúc nhả.
function waVeKhiRanh() {
  if (wa.nhan) { wa.choVe = true; return; }
  waRender();
}

function waNhaChuot() {
  if (!wa.nhan) return;
  wa.nhan = false;
  if (wa.choVe) {
    wa.choVe = false;
    setTimeout(waRender, 0);                                         // sau sự kiện click của chính lần nhả này
  }
}

document.addEventListener("pointerdown", (e) => { if (e.target instanceof Element && e.target.closest("#wa-list")) wa.nhan = true; }, true);
document.addEventListener("pointerup", waNhaChuot, true);
document.addEventListener("pointercancel", waNhaChuot, true);
window.addEventListener("blur", waNhaChuot);

// Danh sách nền tảng và kênh trong Kho (cùng cách gọi tên với tab Kho) để chọn nguồn
async function waLoadKho() {
  try {
    const res = await fetch("/api/library");
    const d = await jsonOrEmpty(res);
    wa.kho = res.ok ? (d.items || []).filter((i) => !i.missing) : [];
  } catch { wa.kho = []; }
}

// Kênh đã lưu (tab Kênh đã lưu) để chọn nguồn crawl; chỉ nền tảng lấy được danh sách video
async function waLoadProfiles() {
  if (wa.profiles) return wa.profiles;
  try {
    const res = await fetch("/api/profiles");
    const d = await jsonOrEmpty(res);
    wa.profiles = res.ok ? (d.profiles || []).filter((p) => ["YouTube", "TikTok", "Bilibili"].includes(p.platform)) : [];
  } catch { wa.profiles = []; }
  return wa.profiles;
}

// Danh sách giọng đọc theo ngôn ngữ (edge-tts, cần mạng); lỗi thì chỉ cho giữ giọng đang đặt hoặc để tự chọn
async function waLoadVoices() {
  if (wa.voices) return wa.voices;
  try {
    const res = await fetch("/api/dub/voices");
    wa.voices = res.ok ? await res.json() : {};
  } catch { wa.voices = {}; }
  return wa.voices;
}

