/* Trang Lịch, phần "Quy trình theo lịch": nhiều quy trình, mỗi cái có nguồn video và lịch riêng (backend/tu_dong_hoa/services/quy_trinh.py).
   Tuỳ chọn xử lý (ngôn ngữ, giọng...) được lưu từ tab Quy trình; ở đây xem, đặt nguồn, lịch, chạy ngay, huỷ, xoá. */

const wa = { list: [], ready: null, kho: [], timer: null, editing: new Set(), open: new Set(), voices: null, profiles: null, dangOpen: new Set(), dangTimer: null,
  huy: new Set(), khungSua: new Map() };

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

// Bảng được dựng lại mỗi lần thăm dò (2 giây khi có quy trình đang chạy). Dựng lại đúng lúc người dùng đang nhấn chuột, gõ trong ô hay bôi đen chữ
// trong bảng thì mất cú bấm (nút Huỷ, Chạy ngay, công tắc "không nghe lời"), mất con trỏ: hoãn tới lúc thôi thao tác (`veKhiRanh`, shared/core.js).
function waVeKhiRanh() {
  veKhiRanh($("wa-list"), waRender);
}

// Khung Chỉnh sửa của từng quy trình được GIỮ NGUYÊN qua các lần dựng lại bảng (không dựng mới từ cấu hình đã lưu): dựng mới mỗi 2 giây từng xoá chữ
// người dùng đang sửa dở chưa bấm Lưu, đóng các mục đang mở và gọi lại các yêu cầu của khung demo. Đóng khung (Lưu, Huỷ, bấm lại nút sửa) thì
// `waRender` bỏ bản giữ, lần mở sau dựng mới từ cấu hình đã lưu.
function waKhungSua(w) {
  let k = wa.khungSua.get(w.id);
  if (!k) { k = waEditPanel(w); wa.khungSua.set(w.id, k); }
  return k;
}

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

