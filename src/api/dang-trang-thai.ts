// Trạng thái đăng của một thành phẩm trên từng nền tảng, port đúng `kdStates` của giao diện cũ (autoreup/public/js/shared/dang-trang-thai.js):
// done | running | stuck (chạy quá lâu) | check (đã bấm Đăng cuối rồi mới lỗi/mất: chưa chắc bài đã lên) | error (chắc chắn chưa có bài) | missing (việc đã mất).
import type { DauDang, MucKho, NoiDang, ViecDang } from "./types";
import type { Tone } from "@/components/ui/tone";

export const TEN_NEN_TANG: Record<string, string> = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
const TREO_PHUT = 20;
const MOI_GIAY = 20;

export type TrangThaiDang = "done" | "running" | "stuck" | "check" | "error" | "missing";
export const TONE_DANG: Record<TrangThaiDang, Tone> = { done: "ok", running: "run", stuck: "warn", check: "warn", error: "err", missing: "warn" };

export interface DangNoi {
  nt: string;
  ten: string;
  state: TrangThaiDang;
  chip: string;
  detail: string;
  link: string;
  live: boolean;
  viecId: string;
  /** trạng thái việc đang giữ nơi này (queued | running) */
  viecTT: string;
  /** đã có bài nhưng lần "Đăng lại" gần nhất lỗi: bài cũ vẫn còn */
  loiLai: string;
  kenhId: string;
  kenh: string;
  /** bài YouTube đã lên ở chế độ Riêng tư (người dùng chọn lúc đăng) */
  riengTu: boolean;
}

export const quaTrinhDuyet = (i: Pick<MucKho, "publish">) => !!i.publish && (i.publish as { via?: string }).via === "browser";
export const viecDangChay = (v: ViecDang) => v.trang_thai === "queued" || v.trang_thai === "running";
export const canXuLy = (s: DangNoi) => s.state === "error" || s.state === "missing" || s.state === "check";

type Publish = DauDang;

export function noiDinh(i: MucKho, nt: string, dsDich: NoiDang[]): string | null {
  if (!quaTrinhDuyet(i)) return null;
  const p = i.publish as unknown as Publish;
  const theoPage = dsDich.find((x) => x.id === p.page)?.nen_tang === nt ? p.page : null;
  return p.muc_tieu?.[nt] || p.dang_do?.[nt]?.dich || theoPage || null;
}

export function trangThaiDang(i: MucKho, viec: ViecDang[], dsDich: NoiDang[], now = Date.now() / 1000): DangNoi[] {
  if (!quaTrinhDuyet(i)) return [];
  const p = i.publish as unknown as Publish;
  const da = p.dang || {};
  const targets = [...new Set([...(p.targets || []), ...Object.keys(da)])];
  const moi = p.status === "sent" && !!p.sent_at && now - Date.parse(p.sent_at) / 1000 < MOI_GIAY;
  const tinh = (nt: string): Omit<DangNoi, "kenhId" | "kenh" | "riengTu"> => {
    const ten = TEN_NEN_TANG[nt] || nt;
    const out = (state: TrangThaiDang, chip: string, detail: string, more: Partial<DangNoi> = {}) => ({
      nt,
      ten,
      state,
      chip: chip ? `${ten} · ${chip}` : ten,
      detail,
      link: "",
      live: false,
      viecId: "",
      viecTT: "",
      loiLai: "",
      ...more,
    });
    const mine = viec.filter((v) => v.ma_muc === i.id && v.nen_tang === nt);
    const v = mine[mine.length - 1];
    const dangChay = !!v && viecDangChay(v);
    const tienTo = `${ten}: `;
    if (nt in da && !dangChay) {
      const link = da[nt]?.link || "";
      const loiLai = p.error && p.error.startsWith(tienTo) ? p.error.slice(tienTo.length) : v && v.trang_thai === "error" ? v.loi || "" : "";
      return out("done", da[nt]?.hien_thi === "rieng_tu" ? "Riêng tư" : "", link || `Đã đăng lên ${ten} (không đọc được link bài).`, { link, loiLai });
    }
    if (dangChay) {
      const live = { live: true, viecId: v.id, viecTT: v.trang_thai, link: da[nt]?.link || "" };
      const phut = Math.max(0, Math.floor((now - (v.bat_dau || v.luc || now)) / 60));
      if (v.trang_thai === "running" && phut >= TREO_PHUT)
        return out("stuck", "có thể treo", `Đã chạy ${phut} phút, đang ở bước "${v.buoc || "?"}". Có thể đang treo: bấm Dừng để đóng trình duyệt bị kẹt.`, live);
      return out("running", v.trang_thai === "queued" ? "chờ tới lượt" : nt in da ? "đang đăng lại" : "đang đăng", v.buoc || "", live);
    }
    const bam = !!p.dang_do?.[nt]?.da_bam;
    const loi = p.error && p.error.startsWith(tienTo) ? p.error.slice(tienTo.length) : v && v.trang_thai === "error" ? v.loi || "" : "";
    if (loi) return bam ? out("check", "cần kiểm tra", loi) : out("error", "lỗi", loi);
    if (moi) return out("running", "chờ tới lượt", "Vừa xếp hàng đăng.", { live: true });
    const bo = p.status === "sent" || p.status === "partial";
    if (bam) return out("check", "cần kiểm tra", `AutoReup đã bấm Đăng lên ${ten} nhưng chưa xác nhận được bài đã lên (việc bị dừng giữa chừng).`);
    return out("missing", "chưa đăng", bo ? `Chưa đăng lên ${ten} và không thấy việc nào đang chạy (AutoReup có thể đã khởi động lại giữa chừng).` : `Chưa đăng lên ${ten}.`);
  };
  return targets.map((nt) => {
    const kenhId = noiDinh(i, nt, dsDich) || "";
    return { ...tinh(nt), kenhId, kenh: dsDich.find((x) => x.id === kenhId)?.ten ?? "", riengTu: da[nt]?.hien_thi === "rieng_tu" };
  });
}
