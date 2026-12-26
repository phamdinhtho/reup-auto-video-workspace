// Diễn giải việc lịch: tên loại, lịch chạy, kết quả lần chạy cuối (giữ đúng nghĩa với tgKetQua của giao diện cũ).
import { docJson } from "@/lib/api";
import { gio } from "@/lib/format";
import type { Tone } from "@/components/ui/tone";
import { laLichQuyTrinh, type HienThiYt, type KieuAnhBia, type LanChay, type Tang, type ViecBatKy, type ViecLich } from "./types";

export const NHAN_TANG: Record<Tang, string> = { luu_tru: "Lưu trữ", xu_ly: "Xử lý video", studio: "Studio" };
export const STT_TANG: Record<Tang, number> = { luu_tru: 1, xu_ly: 2, studio: 3 };

export const NHAN_LOAI: Record<string, string> = {
  quet_kenh: "Quét kênh đã bật",
  crawl_mot_kenh: "Lấy video một kênh",
  don_hoan_thanh: "Dọn video Hoàn thành",
  chay_quy_trinh: "Chạy quy trình",
  kiem_phien_ai: "Kiểm đăng nhập AI web",
  dang_thanh_pham: "Đăng thành phẩm",
  chuan_bi_anh_bia: "Chuẩn bị ảnh bìa",
  quet_noi_dung: "Quét tab Nội dung",
  lich_quy_trinh: "Lịch của quy trình",
};

/** Loại việc ĐĂNG CÔNG KHAI: bật / chạy phải hỏi xác nhận kiểu nguy hiểm. */
export const LOAI_CONG_KHAI = new Set(["dang_thanh_pham"]);

// ---------------------------------------------------------------- quy ước tên việc (29/11/2026)
// Giống `autoreup/backend/tang/services/ten_viec.py`: việc của một dây chuyền "<tên quy trình> · <chi tiết>" (cùng tên quy trình ở cả ba tầng; chi tiết:
// kênh nguồn / kiểu xử lý / nơi đăng), việc chung "Hệ thống · <việc>". Server đổi tên quy trình thì đổi theo các tên có tiền tố "<tên cũ> · ".
export const PHAN_CACH_TEN = " · ";
export const HE_THONG = "Hệ thống";
const TEN_TOI_DA = 80;
/** Loại việc không thuộc dây chuyền nào: trang Việc lịch tách thành khối "Hệ thống" riêng. */
export const LOAI_HE_THONG = new Set(["don_hoan_thanh", "kiem_phien_ai", "quet_kenh", "quet_noi_dung", "chuan_bi_anh_bia"]);

// ---------------------------------------------------------------- ảnh bìa khi đăng (11/12/2026)
// Người dùng: "cần chuyển luôn phần ảnh bìa sang studio luôn quản lý chung": mọi lựa chọn ảnh bìa nằm ở việc «Đăng thành phẩm» (`tham_so.anh_bia`,
// server `anh_bia_dang.KIEU`), quy trình chỉ dựng video. Kiểu AI do việc «Chuẩn bị ảnh bìa» tạo TRƯỚC giờ đăng (bước đăng không gọi AI).
export const KIEU_ANH_BIA: { kieu: KieuAnhBia; nhan: string; mo_ta: string }[] = [
  { kieu: "co_san", nhan: "Ảnh đang có", mo_ta: "Ảnh bìa riêng của thành phẩm nếu có (tạo tay ở Kho), không có thì nền tảng tự chọn. Không gọi AI." },
  { kieu: "goc", nhan: "Nguyên ảnh bìa gốc", mo_ta: "Đúng ảnh bìa của video nguồn, không qua AI. Video gốc không có ảnh bìa thì nền tảng tự chọn." },
  { kieu: "ai", nhan: "AI vẽ lại ảnh gốc", mo_ta: "AI vẽ lại từ ảnh bìa gốc, in tên tiếng Việt. Việc «Chuẩn bị ảnh bìa» tạo trước giờ đăng." },
  { kieu: "nhan_vat", nhan: "Ghép nhân vật", mo_ta: "Máy cắt 2–3 nhân vật từ video, AI ghép thành ảnh bìa có tên. Việc «Chuẩn bị ảnh bìa» tạo trước giờ đăng." },
];
export const KIEU_ANH_BIA_AI = new Set<string>(["ai", "nhan_vat"]);

/** Kiểu ảnh bìa của một việc đăng: `anh_bia` nếu hợp lệ; việc cũ chỉ có `anh_bia_goc: true` là "goc"; còn lại "co_san" (giống `anh_bia_dang.chuan_hoa_kieu`). */
export function kieuAnhBia(ts: Record<string, unknown> | null | undefined): KieuAnhBia {
  const k = ts?.anh_bia;
  if (typeof k === "string" && KIEU_ANH_BIA.some((x) => x.kieu === k)) return k as KieuAnhBia;
  return ts?.anh_bia_goc ? "goc" : "co_san";
}

// ---------------------------------------------------------------- chế độ hiển thị trên YouTube (12/12/2026)
export const HIEN_THI_YT: { value: HienThiYt; label: string }[] = [
  { value: "cong_khai", label: "Công khai" },
  { value: "rieng_tu", label: "Riêng tư" },
];
/** Chế độ YouTube của một việc đăng (`tham_so`) hay dấu đăng (`publish`); chưa chọn là công khai. */
export const hienThiYt = (x: { yt_hien_thi?: unknown } | null | undefined): HienThiYt => (x?.yt_hien_thi === "rieng_tu" ? "rieng_tu" : "cong_khai");
export const NHAN_CHE_DO: Record<string, string> = { dub: "Dịch & lồng tiếng", original: "Giữ video gốc" };
export const TEN_NEN_TANG: Record<string, string> = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
const THU_TU_NEN_TANG = ["youtube", "facebook", "tiktok"];

export function tenViec(quyTrinh: string | null | undefined, chiTiet = ""): string {
  return [quyTrinh ?? "", chiTiet]
    .map((x) => x.trim())
    .filter(Boolean)
    .join(PHAN_CACH_TEN)
    .slice(0, TEN_TOI_DA);
}

/** Chi tiết nơi đăng của việc đăng: một nơi "YouTube Sân Khấu Vui Nhộn", nhiều nơi chỉ nền tảng "YouTube + Facebook" (tên đủ dài quá cột tên). */
export function chiTietNoiDang(noi: { ten: string; nen_tang: string }[]): string {
  const thu = (nt: string) => (THU_TU_NEN_TANG.includes(nt) ? THU_TU_NEN_TANG.indexOf(nt) : THU_TU_NEN_TANG.length);
  const ds = [...noi].sort((a, b) => thu(a.nen_tang) - thu(b.nen_tang));
  const ten = (nt: string) => TEN_NEN_TANG[nt] ?? nt;
  if (ds.length === 1) return `${ten(ds[0].nen_tang)} ${ds[0].ten}`;
  return [...new Set(ds.map((d) => ten(d.nen_tang)))].join(" + ");
}

/** Tên bỏ tiền tố "Hệ thống · " (dùng trong khối Hệ thống, nơi tiền tố chỉ lặp lại tiêu đề khối). */
export function boTienToHeThong(ten: string): string {
  const tt = HE_THONG + PHAN_CACH_TEN;
  return ten.startsWith(tt) && ten.length > tt.length ? ten.slice(tt.length) : ten;
}

/** Xếp theo tên (tiếng Việt) để cùng một dây chuyền nằm cùng vị trí ở cả ba tầng. */
export function xepTheoTen<T extends { ten: string }>(ds: T[]): T[] {
  return [...ds].sort((a, b) => a.ten.localeCompare(b.ten, "vi"));
}

/** Khung giờ gợi ý theo tầng (giữ đúng TG_KHUNG_GOI_Y của giao diện cũ). */
export const KHUNG_GOI_Y: Record<Tang, { bat: boolean; tu: string; den: string }> = {
  luu_tru: { bat: false, tu: "06:00", den: "21:00" },
  xu_ly: { bat: true, tu: "22:00", den: "06:00" },
  studio: { bat: true, tu: "06:00", den: "21:00" },
};

export const KHUNG_NHANH = [
  { id: "ca_ngay", nhan: "Cả ngày", bat: false, tu: "06:00", den: "21:00" },
  { id: "ngay", nhan: "Ban ngày 6h–21h", bat: true, tu: "06:00", den: "21:00" },
  { id: "dem", nhan: "Ban đêm 22h–6h", bat: true, tu: "22:00", den: "06:00" },
] as const;

export function moTaLich(v: ViecBatKy): string {
  if (v.loai === "lich_quy_trinh") {
    const w = v as Extract<ViecBatKy, { loai: "lich_quy_trinh" }>;
    if (w.mode === "daily" && w.at) return `Hằng ngày lúc ${w.at}`;
    if (w.mode === "after_crawl") return "Sau mỗi lần lấy video xong";
    if (w.every_hours) return `Mỗi ${w.every_hours} giờ`;
    return "Theo lịch của quy trình";
  }
  const x = v as ViecLich;
  const khung = x.khung_bat ? ` · chỉ ${x.khung_tu}–${x.khung_den}` : "";
  if (x.che_do === "hang_ngay") return `Hằng ngày lúc ${x.luc}${khung}`;
  const g = Number(x.moi_gio);
  const s = g < 1 ? `Mỗi ${Math.round(g * 60)} phút` : `Mỗi ${g % 1 ? g.toFixed(1).replace(".", ",") : g} giờ`;
  return s + khung;
}

export interface KetQuaViec {
  tone: Tone;
  text: string;
  msg: string;
}

function tomTatChuoi(raw: unknown): string {
  const o = docJson<Record<string, unknown>>(raw);
  if (o && "ke_hoach" in o) {
    const parts = (
      [
        ["ke_hoach", "kế hoạch"],
        ["viet_bai", "viết bài"],
        ["anh", "ảnh"],
        ["dang", "đăng bài"],
        ["trang_moi", "Page mới"],
      ] as const
    )
      .filter(([k]) => o[k])
      .map(([k, t]) => `${t} ${o[k]}`);
    return parts.length ? `Đã xếp: ${parts.join(", ")}` : "Không có việc nào tới hạn";
  }
  if (typeof raw === "string") return raw.length > 160 ? `${raw.slice(0, 159)}…` : raw;
  return "";
}

/** Kết quả lần chạy cuối → nhãn ngắn + ghi chú, cùng quy tắc với tgKetQua (public/js/pages/tang.js). */
export function ketQuaViec(loai: string, l: LanChay | ViecBatKy["lan_cuoi"] | null | undefined): KetQuaViec {
  if (!l) return { tone: "idle", text: "Chưa chạy", msg: "" };
  const lc = l as LanChay;
  if (lc.trang_thai === "loi") return { tone: "err", text: "Lỗi", msg: lc.loi || "" };
  if (lc.trang_thai === "chay") return { tone: "run", text: "Đang chạy", msg: "" };
  const o = docJson<Record<string, any>>(lc.ket_qua);
  if (!o) return { tone: "ok", text: "Xong", msg: tomTatChuoi(lc.ket_qua) };
  if (o.trang_thai === "van_chay") return { tone: "run", text: "Vẫn đang chạy", msg: o.ghi_chu || "" };
  if (o.trang_thai === "van_cho") return { tone: "idle", text: "Vẫn trong hàng đợi", msg: o.ghi_chu || "" };
  if (o.trang_thai === "du_video") return { tone: "ok", text: "Đủ video, không lấy", msg: o.ghi_chu || "" };
  if (o.trang_thai === "du_video_kho") return { tone: "ok", text: "Kho đủ video, không lấy", msg: o.ghi_chu || "" };
  if (o.trang_thai === "o_dia_day") return { tone: "warn", text: "Ổ gần đầy, không lấy", msg: o.ghi_chu || "" };
  if (o.trang_thai === "tam_dung") return { tone: "idle", text: "Quy trình tạm dừng", msg: o.ghi_chu || "" };
  if (o.trang_thai === "da_huy") return { tone: "idle", text: "Đã huỷ", msg: o.ghi_chu || "" };
  if (o.trang_thai === "khong_ro") return { tone: "idle", text: "Không rõ kết quả", msg: o.ghi_chu || "" };
  // Chạy quy trình (`tang_xu_ly._tong_ket`: trang_thai, xong, loi, bo_qua, loi_chi_tiet?, ghi_chu?): trước 29/11/2026 rơi xuống "Xong" kèm nguyên JSON
  if ("xong" in o && "bo_qua" in o) {
    const xong = Number(o.xong) || 0;
    const loi = Number(o.loi) || 0;
    const dung = Number(o.bo_qua) || 0;
    const chiTiet = Array.isArray(o.loi_chi_tiet) && o.loi_chi_tiet.length ? String(o.loi_chi_tiet[0]) : "";
    if (loi) return { tone: "warn", text: `Xử lý xong ${xong}, lỗi ${loi} video`, msg: chiTiet || o.ghi_chu || "" };
    if (xong) return { tone: "ok", text: `Xử lý xong ${xong} video`, msg: [dung ? `${dung} video dừng giữa chừng` : "", o.ghi_chu || ""].filter(Boolean).join(" · ") };
    return { tone: "idle", text: "Không có video để xử lý", msg: [dung ? `${dung} video dừng giữa chừng` : "", o.ghi_chu || ""].filter(Boolean).join(" · ") };
  }
  // Kiểm đăng nhập AI web (27/11/2026): AI không qua cũng hiện ở Cần chú ý, mỗi AI một dòng
  if (loai === "kiem_phien_ai") {
    const loi = Array.isArray(o.ai_loi) ? (o.ai_loi as { ten?: string }[]) : [];
    const dat = Array.isArray(o.ai_dat) ? o.ai_dat.length : 0;
    if (o.trang_thai === "mat_phien") return { tone: "err", text: `${loi.length} AI cần đăng nhập lại`, msg: o.ghi_chu || loi.map((x) => x.ten).join(", ") };
    if (o.trang_thai === "khong_co_ai" || o.trang_thai === "dang_kiem") return { tone: "idle", text: "Không kiểm", msg: o.ghi_chu || "" };
    return { tone: "ok", text: dat ? `${dat} AI đăng nhập tốt` : "Không AI nào kiểm được", msg: o.ghi_chu || "" };
  }
  if (loai === "don_hoan_thanh" && "don" in o) {
    const gb = (Number(o.giai_phong) || 0) / 1e9;
    const con = [o.chua_du_ngay ? `${o.chua_du_ngay} video chưa đủ ${o.so_ngay} ngày` : "", o.khong_ro_ngay ? `${o.khong_ro_ngay} video không rõ ngày Hoàn thành` : ""]
      .filter(Boolean)
      .join(" · ");
    // Từ 27/11/2026 video phải được thấy đủ bài THẬT trên nền tảng mới được dọn: video bị giữ lại vì chưa thấy đủ bài là việc người dùng cần làm
    const giu = Number(o.chua_dang_du) || 0;
    const lyDo = Array.isArray(o.chua_dang_du_ds) ? (o.chua_dang_du_ds as { title?: string; ly_do?: string }[]).slice(0, 2).map((x) => `«${x.title}»: ${x.ly_do}`).join(" · ") : "";
    if (giu)
      return {
        tone: "warn",
        text: o.don ? `Dọn ${o.don} video, giữ ${giu} video chưa đăng đủ` : `Giữ ${giu} video chưa đăng đủ`,
        msg: [o.don ? `giải phóng ${gb.toFixed(1).replace(".", ",")} GB` : "", lyDo, "đăng lại rồi lần sau sẽ dọn"].filter(Boolean).join(" · "),
      };
    return o.don
      ? { tone: "ok", text: `Dọn ${o.don} video`, msg: [`giải phóng ${gb.toFixed(1).replace(".", ",")} GB`, con].filter(Boolean).join(" · ") }
      : { tone: "idle", text: "Chưa có gì để dọn", msg: con };
  }
  if (o.status === "running") return { tone: "idle", text: "Đã bắt đầu", msg: "Kết quả của lần đó xem ở trang Quy trình" };
  if (loai === "crawl_mot_kenh" || loai === "quet_kenh" || "luu" in o) {
    const bs = o.bo_sung && typeof o.bo_sung === "object" ? o.bo_sung : null;
    const cu = bs ? bs.luu || 0 : 0;
    const ghiBs = bs ? (bs.loi ? `lấy thêm video cũ lỗi: ${bs.loi}` : cu ? `lấy thêm ${cu} video cũ` : bs.het ? "đã quét hết kênh" : "") : "";
    if (o.loi) return { tone: "err", text: `Lỗi ${o.loi} video`, msg: [`lưu ${o.luu || 0}, bỏ qua ${o.bo_qua || 0}`, ghiBs].filter(Boolean).join(" · ") };
    if (o.luu || cu) return { tone: "ok", text: `Lưu ${(o.luu || 0) + cu} video`, msg: [o.luu ? `${o.luu} video mới` : "", ghiBs].filter(Boolean).join(" · ") };
    return { tone: "idle", text: "Không có video mới", msg: ghiBs || (o.bo_qua ? `${o.bo_qua} video mới nhất đã có trong Kho` : "") };
  }
  // Chuẩn bị ảnh bìa (`tang_studio_anh_bia`, 11/12/2026): {tao, dung_lai, loi[], het_luot, con, trang_thai?: "doi_ai", ly_do?}
  if (loai === "chuan_bi_anh_bia" || ("tao" in o && "dung_lai" in o && "het_luot" in o)) {
    const tao = Number(o.tao) || 0;
    const dung = Number(o.dung_lai) || 0;
    const con = Number(o.con) || 0;
    const het = Number(o.het_luot) || 0;
    const loi = Array.isArray(o.loi) ? (o.loi as string[]) : [];
    if (o.trang_thai === "doi_ai") return { tone: "warn", text: "Đợi AI ảnh", msg: [con ? `${con} thành phẩm đang đợi` : "", o.ly_do || ""].filter(Boolean).join(" · ") };
    const phu = [tao ? `AI tạo ${tao}` : "", dung ? `dùng lại ${dung}` : "", con ? `còn ${con} cho lần sau` : "", het ? `${het} thành phẩm lỗi quá số lần, cần tạo tay ở Kho` : ""];
    if (loi.length) return { tone: tao + dung ? "warn" : "err", text: `Lỗi ${loi.length} ảnh bìa`, msg: [String(loi[0]), ...phu].filter(Boolean).join(" · ") };
    if (tao + dung) return { tone: het ? "warn" : "ok", text: `Chuẩn bị ${tao + dung} ảnh bìa`, msg: phu.filter(Boolean).join(" · ") };
    if (het) return { tone: "warn", text: `${het} thành phẩm cần tạo ảnh tay`, msg: "Tự tạo lỗi quá số lần: tạo ảnh bìa ở Kho, hoặc đổi kiểu ảnh bìa của việc đăng" };
    return { tone: "idle", text: "Không có ảnh cần tạo", msg: con ? `còn ${con} cho lần sau` : "" };
  }
  if ("xep" in o) {
    // `cho_anh_bia` (11/12/2026): kiểu ảnh bìa AI mà thành phẩm chưa có ảnh, việc đăng bỏ qua (đăng thành phẩm khác) tới khi «Chuẩn bị ảnh bìa» tạo xong
    const choBia = Number(o.cho_anh_bia) || 0;
    const ghiBia = choBia ? `${choBia} thành phẩm chờ ảnh bìa` : "";
    if (o.loi && o.loi.length) return { tone: "err", text: "Lỗi đăng", msg: String(o.loi[0]) };
    if (o.xep) return { tone: "ok", text: `Xếp đăng ${o.xep} video`, msg: [o.chua_du ? `${o.chua_du} thành phẩm chưa đủ điều kiện` : "", ghiBia].filter(Boolean).join(" · ") };
    if (choBia) return { tone: "warn", text: "Chờ ảnh bìa", msg: `${ghiBia} (việc «Chuẩn bị ảnh bìa» tạo trước giờ đăng)` };
    if (o.chua_du) return { tone: "warn", text: "Chưa đủ điều kiện", msg: `${o.chua_du} thành phẩm chưa xử lý đủ các bước` };
    return { tone: "idle", text: "Không có gì để đăng", msg: o.bo_qua ? `${o.bo_qua} thành phẩm đã đăng hoặc đang đăng` : "Không có thành phẩm chờ đăng" };
  }
  if ("ok" in o && "failed" in o) {
    if (o.failed) return { tone: "err", text: `Lỗi ${o.failed} video`, msg: o.ok ? `xong ${o.ok} video` : "" };
    return o.ok ? { tone: "ok", text: `Xong ${o.ok} video`, msg: "" } : { tone: "idle", text: "Không có video", msg: "" };
  }
  return { tone: "ok", text: "Xong", msg: tomTatChuoi(lc.ket_qua) };
}

export function keTiep(v: ViecBatKy): string {
  if (!v.bat) return "Đang tắt";
  if (!laLichQuyTrinh(v) && v.den_han) return `Chờ lượt từ ${gio(v.lan_toi)}`;
  return v.lan_toi ? `Kế tiếp ${gio(v.lan_toi)}` : "Chờ lịch";
}
