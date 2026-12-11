// Định dạng số liệu theo kiểu Việt Nam (dấu phẩy thập phân, giờ 24h).

const nf = new Intl.NumberFormat("vi-VN");

export const so = (n: number | null | undefined) => (n == null || Number.isNaN(n) ? "–" : nf.format(n));

export function phanTram(x: number | null | undefined, chuSo = 0) {
  if (x == null || Number.isNaN(x)) return "–";
  return `${(x * 100).toFixed(chuSo).replace(".", ",")}%`;
}

/** Số giây → "1 giờ 05 phút" / "12 phút 3 giây" / "45 giây". */
export function thoiLuong(giay: number | null | undefined, gon = false): string {
  if (giay == null || Number.isNaN(giay)) return "–";
  const s = Math.max(0, Math.round(giay));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (gon) {
    if (h) return `${h}g${String(m).padStart(2, "0")}`;
    if (m) return `${m}p${sec ? String(sec).padStart(2, "0") : ""}`;
    return `${sec}s`;
  }
  if (h) return `${h} giờ ${String(m).padStart(2, "0")} phút`;
  if (m) return `${m} phút${sec ? ` ${sec} giây` : ""}`;
  return s < 1 && giay > 0 ? "<1 giây" : `${sec} giây`;
}

/** Độ dài video → "1:29:47" / "6:01". */
export function dongHo(giay: number | null | undefined): string {
  if (giay == null || Number.isNaN(giay)) return "";
  const s = Math.max(0, Math.round(giay));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}` : `${m}:${String(sec).padStart(2, "0")}`;
}

/** Kích thước video → nhãn theo CẠNH NGẮN như AutoReup gọi độ phân giải (1080×1920 dọc là "1080p") và "rộng×cao"; thiếu số thì null. */
export function doPhanGiai(rong: number | null | undefined, cao: number | null | undefined): { nhan: string; du: string } | null {
  if (!rong || !cao) return null;
  return { nhan: `${Math.min(rong, cao)}p`, du: `${rong}×${cao}` };
}

export function dungLuong(bytes: number | null | undefined): string {
  if (bytes == null || Number.isNaN(bytes)) return "–";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let v = bytes;
  let i = 0;
  while (v >= 1024 && i < u.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v.toFixed(v >= 100 || i === 0 ? 0 : 1).replace(".", ",")} ${u[i]}`;
}

/** Nhận epoch giây hoặc chuỗi ISO → Date. */
export function ngay(t: number | string | null | undefined): Date | null {
  if (t == null || t === "" || t === 0) return null;
  const d = typeof t === "number" ? new Date(t * 1000) : new Date(t);
  return Number.isNaN(d.getTime()) ? null : d;
}

const p2 = (n: number) => String(n).padStart(2, "0");

/** "18:24" nếu hôm nay, "06:00 27/11" nếu ngày khác. */
export function gio(t: number | string | null | undefined): string {
  const d = ngay(t);
  if (!d) return "–";
  const now = new Date();
  const hm = `${p2(d.getHours())}:${p2(d.getMinutes())}`;
  return d.toDateString() === now.toDateString() ? hm : `${hm} ${p2(d.getDate())}/${p2(d.getMonth() + 1)}`;
}

export function ngayGio(t: number | string | null | undefined): string {
  const d = ngay(t);
  if (!d) return "–";
  return `${p2(d.getHours())}:${p2(d.getMinutes())} ${p2(d.getDate())}/${p2(d.getMonth() + 1)}/${d.getFullYear()}`;
}

/** "3 phút trước" / "sau 2 giờ". */
export function tuongDoi(t: number | string | null | undefined, nowMs = Date.now()): string {
  const d = ngay(t);
  if (!d) return "–";
  const diff = Math.round((d.getTime() - nowMs) / 1000);
  const a = Math.abs(diff);
  let s: string;
  if (a < 45) s = "vài giây";
  else if (a < 3600) s = `${Math.round(a / 60)} phút`;
  else if (a < 86400) s = `${Math.round(a / 3600)} giờ`;
  else s = `${Math.round(a / 86400)} ngày`;
  if (a < 45) return diff >= 0 ? "ngay bây giờ" : "vừa xong";
  return diff >= 0 ? `sau ${s}` : `${s} trước`;
}

export function rutGon(s: string | null | undefined, n = 120): string {
  if (!s) return "";
  return s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s;
}

/** Tên file an toàn: bỏ dấu, đ → d, chữ thường, gạch dưới (giống slugify của giao diện cũ). */
export function slugify(s: string, max = 120) {
  return (s || "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, max)
    .replace(/_+$/g, "");
}
