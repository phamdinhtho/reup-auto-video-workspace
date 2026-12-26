// Quy tắc của trang Kho, port từ giao diện cũ (autoreup/public/js/pages/library/core.js, exclude.js, quy-trinh.js, player.js):
// video nào là thành phẩm, đã Hoàn thành chưa, được loại bỏ / gán quy trình / chia phần không. Máy chủ vẫn kiểm lại từng điều kiện.
import { enc } from "@/lib/api";
import { dungLuong, slugify } from "@/lib/format";
import type { MucKho } from "@/api/types";

const NHOM_THANH_PHAM = ["AutoReup", "ClipNest"];
export const laThanhPham = (m: MucKho) => !!m.product || NHOM_THANH_PHAM.includes(m.platform);
export const daHoanThanh = (m: MucKho) => !!m.completed || !!m.completed_unit;
/** running | paused | done | error | split (đã chia phần, không còn là nguồn xử lý) | none */
export const trangThaiXuLy = (m: MucKho) => m.flow?.status || (m.split_into?.length ? "split" : "none");

/** Link tải file về máy (đúng tên file); `tieng` = file tiếng của video lưu tách hình / tiếng. */
export const linkTai = (m: MucKho, tieng = false) =>
  `/api/library/${enc(m.id)}/file?download=1${tieng ? "&track=audio" : ""}&name=${enc(slugify(m.title || "") || "video")}`;
export const linkPhat = (id: string) => `/api/library/${enc(id)}/file`;

/** Loại bỏ: chỉ video gốc chưa có thành phẩm, không đang xử lý (exclude.js `canExclude`). */
export const coTheLoaiBo = (m: MucKho) => !laThanhPham(m) && !m.excluded && trangThaiXuLy(m) !== "running" && !m.has_product;
/** Câu báo sau khi loại bỏ: server trả `con_lai` = tác vụ lồng tiếng còn trên đĩa, dọn ở Kho → Dọn dẹp (14/12/2026). */
export const cauDaLoaiBo = (r: unknown) => {
  const con = (r as { con_lai?: { count: number; bytes: number } } | null)?.con_lai;
  return con?.count ? `Đã loại bỏ. Còn ${dungLuong(con.bytes)} tác vụ lồng tiếng, xoá ở Kho → Dọn dẹp` : "Đã loại bỏ";
};
/** Gán tay vào quy trình: video gốc còn file, chưa loại bỏ, không đang xử lý (quy-trinh.js `canAssignWorkflow`). */
export const coTheGanQuyTrinh = (m: MucKho) => !laThanhPham(m) && !m.excluded && !m.missing && trangThaiXuLy(m) !== "running";
/** Chia video dài thành các phần ~80 phút: video gốc > 10 phút, chưa chia, không phải một phần. */
export const coTheChiaDai = (m: MucKho) => !m.missing && !laThanhPham(m) && !m.part_of && !m.archived && !m.split_into?.length && (m.duration || 0) > 600;
/** Đăng bằng trình duyệt / chạy thử: thành phẩm còn file, một file (không tách hình / tiếng), chưa Hoàn thành. */
export const coTheDang = (m: MucKho) => laThanhPham(m) && !!m.product && !m.missing && !m.split && !m.completed;
/** Có nút Hoàn thành / chuyển lại không (render.js). */
export const coTheHoanThanh = (m: MucKho) => (laThanhPham(m) ? !m.missing && !m.split : m.completed || trangThaiXuLy(m) === "done");

export const TEN_NGON_NGU: Record<string, string> = {
  zh: "Trung",
  vi: "Việt",
  en: "Anh",
  ja: "Nhật",
  ko: "Hàn",
  th: "Thái",
  id: "Indonesia",
  fr: "Pháp",
  de: "Đức",
  es: "Tây Ban Nha",
  ru: "Nga",
};
export const GOI_Y_NGON_NGU: Record<string, string> = { Douyin: "Trung", Bilibili: "Trung", YouTube: "Việt", Facebook: "Việt" };
export const VI_TRI_PHU_DE: [string, string][] = [
  ["auto", "Chữ tự dò vị trí"],
  ["bottom", "Chữ ở phía dưới"],
  ["middle", "Chữ ở giữa"],
  ["top", "Chữ ở phía trên"],
];

/** Mô tả ngắn một mục: độ phân giải, tách hình / tiếng, dung lượng, ngôn ngữ nói. */
export function moTaMuc(m: MucKho): string {
  const nn = !laThanhPham(m) && m.src_lang ? `Nói tiếng ${TEN_NGON_NGU[m.src_lang] || m.src_lang}${m.src_lang_by === "platform" ? " (theo nền tảng)" : ""}${m.hard_subs ? " · có phụ đề in trên hình" : ""}` : "";
  const dp = m.width && m.height ? `${m.width}×${m.height}` : "";
  return [dp, m.split ? "hình + tiếng riêng" : "", nn].filter(Boolean).join(" · ");
}
