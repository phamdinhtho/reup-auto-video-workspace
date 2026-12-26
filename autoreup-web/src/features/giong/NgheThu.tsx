// Nghe thử giọng lồng tiếng (30/11/2026, người dùng: "nghe thử các giọng lồng tiếng ở màn hình nào", rồi "làm cả hai"). Giao diện cũ có nút loa ở hộp
// Cài đặt › Giọng đọc và ở form Quy trình 1; bản React bị sót. Ở đây là bộ phát DÙNG CHUNG cho cả app (trang Cài đặt, form tuỳ chọn quy trình):
// mỗi lúc một mẫu, bấm loa khác hoặc bấm lại loa đang phát thì mẫu đang phát / đang chờ máy chủ bị bỏ.
// Có "văn bản nghe thử" (ô ở trang Cài đặt, nhớ trên trình duyệt này) thì đọc văn bản đó (POST, mỗi dòng đọc riêng như lúc lồng tiếng, chỉ các dòng đầu),
// không thì đọc câu mẫu của ngôn ngữ (GET). POST /api/dub/sample KHÔNG ghi gì (chỉ tạo âm thanh) nên không đi qua useThaoTac; proxy chỉ đọc vẫn chặn nó (403).
import { useEffect, useSyncExternalStore } from "react";
import { Loader2, Square, Volume2 } from "lucide-react";
import type { GiongDoc } from "@/api/types";
import { useToast } from "@/components/ui/feedback";
import { docLuu, ghiLuu } from "@/lib/clipboard";
import { cn } from "@/lib/cn";

export type GioiTinh = "Female" | "Male";
export interface MauNghe {
  lang: string;
  /** tên giọng; rỗng = máy chủ chọn giọng mặc định của giới tính */
  voice: string;
  gender: GioiTinh;
  /** tốc độ đọc, % trong khoảng ±50 */
  rate: number;
}

// ---------------------------------------------------------------- Văn bản nghe thử
const KHOA_VAN_BAN = "autoreup-web-van-ban-nghe-thu";
/** Khớp `DocThuVanBan.text` của máy chủ (≤ 6000 ký tự; máy chủ chỉ đọc khoảng 1200 ký tự đầu). */
export const VAN_BAN_TOI_DA = 6000;
export const docVanBanNgheThu = (): string => String(docLuu<string>(KHOA_VAN_BAN, "") ?? "").slice(0, VAN_BAN_TOI_DA);
export const ghiVanBanNgheThu = (v: string) => ghiLuu(KHOA_VAN_BAN, v.slice(0, VAN_BAN_TOI_DA));

// ---------------------------------------------------------------- Tên và nhóm giọng
/** "Trúc Ly (VieNeu)" (có nhãn) hoặc "HoaiMy" từ "vi-VN-HoaiMyNeural" (edge-tts). */
export function tenGiong(g: GiongDoc): string {
  if (g.label) return g.label;
  const phan = g.name.split("-");
  if (phan.length < 3) return g.name;
  const ten = phan.slice(2).join("-");
  return ten.endsWith("Neural") ? ten.slice(0, -"Neural".length) : ten;
}
/** "miền Bắc" (VieNeu) hoặc mã vùng "en-AU" (edge-tts). */
export const vungGiong = (g: GiongDoc) => (g.region ? `miền ${g.region}` : g.locale);

const THU_TU_KIEU = ["Kể chuyện", "Đọc truyện", "Tự nhiên", "Tin tức"];
const NHOM_EDGE = "Microsoft (edge-tts, cần mạng)";
/** Gom giọng theo phong cách (máy chủ gửi `style` cho giọng VieNeu); giọng edge-tts vào nhóm cuối. */
export function nhomTheoKieu(ds: GiongDoc[]): { nhom: string; ds: GiongDoc[] }[] {
  const nhom = new Map<string, GiongDoc[]>();
  for (const g of ds) {
    const k = g.style || (g.name.startsWith("vieneu:") ? "Khác" : NHOM_EDGE);
    nhom.set(k, [...(nhom.get(k) ?? []), g]);
  }
  const thuTu = [...THU_TU_KIEU.filter((k) => nhom.has(k)), ...[...nhom.keys()].filter((k) => !THU_TU_KIEU.includes(k) && k !== NHOM_EDGE), ...(nhom.has(NHOM_EDGE) ? [NHOM_EDGE] : [])];
  return thuTu.map((k) => ({ nhom: k, ds: nhom.get(k)! }));
}
/** Giọng máy chủ dùng cho một giới tính khi không chọn riêng. */
export const giongMacDinh = (ds: GiongDoc[] | undefined, gioi: GioiTinh) => (ds ?? []).filter((g) => g.gender === gioi).find((g) => g.default) ?? null;

// ---------------------------------------------------------------- Bộ phát dùng chung
type TrangThaiNghe = { khoa: string | null; dang: "tai" | "phat" | null };
let hienTai: TrangThaiNghe = { khoa: null, dang: null };
const nguoiNghe = new Set<() => void>();
let amThanh: HTMLAudioElement | null = null;
let duongDan: string | null = null;
let luot = 0;   // tăng mỗi lần dừng / phát mới: kết quả máy chủ trả về muộn của lần cũ thì bỏ

function dat(t: TrangThaiNghe) {
  hienTai = t;
  for (const f of nguoiNghe) f();
}

export function dungNgheThu() {
  luot++;
  if (amThanh) {
    amThanh.pause();
    amThanh = null;
  }
  if (duongDan) {
    URL.revokeObjectURL(duongDan);
    duongDan = null;
  }
  if (hienTai.khoa) dat({ khoa: null, dang: null });
}

async function loiTu(res: Response): Promise<string> {
  try {
    const d = await res.json();
    if (typeof d?.detail === "string" && d.detail) return d.detail;
  } catch {
    /* thân không phải JSON */
  }
  return `Không nghe thử được (máy chủ báo ${res.status})`;
}

async function ngheThu(khoa: string, m: MauNghe, bao: (chu: string, loai: "err" | "warn") => void) {
  dungNgheThu();
  const minh = luot;
  dat({ khoa, dang: "tai" });
  const rate = Math.max(-50, Math.min(50, Math.round(m.rate || 0)));
  const vanBan = docVanBanNgheThu().trim();
  try {
    const res = vanBan
      ? await fetch("/api/dub/sample", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ lang: m.lang, voice: m.voice, gender: m.gender, rate, text: vanBan }) })
      : await fetch(`/api/dub/sample?${new URLSearchParams({ lang: m.lang, voice: m.voice, gender: m.gender, rate: String(rate) })}`);
    if (!res.ok) throw new Error(await loiTu(res));
    const blob = await res.blob();
    if (minh !== luot) return;
    duongDan = URL.createObjectURL(blob);
    const a = new Audio(duongDan);
    amThanh = a;
    a.addEventListener("ended", () => {
      if (minh === luot) dungNgheThu();
    });
    const [da, tong] = (res.headers.get("X-Doc-Dong") ?? "").split("/").map(Number);
    if (da && tong && da < tong) bao(`Chỉ đọc thử ${da}/${tong} dòng đầu của văn bản nghe thử (giới hạn độ dài)`, "warn");
    await a.play();
    if (minh === luot) dat({ khoa, dang: "phat" });
  } catch (e) {
    if (minh !== luot) return;
    dungNgheThu();
    const ten = e instanceof Error ? e.name : "";
    bao(
      ten === "NotAllowedError"
        ? "Trình duyệt chặn tự phát âm thanh, hãy bấm loa lần nữa"
        : ten === "NotSupportedError"
          ? "Không phát được âm thanh nghe thử"
          : e instanceof TypeError
            ? "Không kết nối được AutoReup"
            : e instanceof Error
              ? e.message
              : String(e),
      "err",
    );
  }
}

const dangKy = (f: () => void) => {
  nguoiNghe.add(f);
  return () => {
    nguoiNghe.delete(f);
  };
};
const useTrangThaiNghe = () => useSyncExternalStore(dangKy, () => hienTai);

/** Dừng tiếng khi khung chứa (trang Cài đặt, hộp Sửa quy trình) đóng lại. */
export function useDungKhiRoi() {
  useEffect(() => dungNgheThu, []);
}

/** Nút loa: bấm để nghe thử, đang phát thì thành nút dừng. `khoa` phân biệt các nút (cùng khoá = cùng nút). */
export function NutNgheThu({ khoa, mau, nhan, size = "md", className }: { khoa: string; mau: MauNghe; nhan: string; size?: "sm" | "md"; className?: string }) {
  const tt = useTrangThaiNghe();
  const toast = useToast();
  const dang = tt.khoa === khoa ? tt.dang : null;
  const chu = dang === "phat" ? `Dừng nghe ${nhan}` : dang === "tai" ? `Đang tạo giọng mẫu ${nhan}... (bấm để huỷ)` : `Nghe thử ${nhan}`;
  return (
    <button
      type="button"
      aria-label={chu}
      title={chu}
      onClick={() => (dang ? dungNgheThu() : ngheThu(khoa, mau, toast))}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-md border bg-surface-2 transition-colors hover:border-line-strong hover:text-fg",
        size === "md" ? "size-9" : "size-7",
        dang ? "border-accent/60 text-accent" : "border-line text-muted",
        className,
      )}
    >
      {dang === "tai" ? <Loader2 className="size-3.5 animate-spin" /> : dang === "phat" ? <Square className="size-3 fill-current" /> : <Volume2 className="size-3.5" />}
    </button>
  );
}
