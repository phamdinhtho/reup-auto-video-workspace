// Dùng chung cho trang Nội dung (/api/noi-dung): kiểu dữ liệu, nhãn trạng thái, truy vấn.
import { useQuery } from "@tanstack/react-query";
import { get } from "@/lib/api";
import type { Tone } from "@/components/ui/tone";

export const ND = (p: string) => `/api/noi-dung${p}`;

export interface Trang {
  id: string;
  ten: string;
  chu_de: string;
  doi_tuong: string;
  giong_van: string;
  nen_tang: string;
  ngon_ngu: string;
  so_ngay: number;
  so_bai_ngay: number;
  khung_gio: string;
  tu_dong_ke_hoach: number;
  gio_lap_ke_hoach: string;
  tu_dong_viet: number;
  viet_truoc_phut: number;
  tao_anh: number;
  ghi_chu: string;
  dich_dang_id: string | null;
  de_xuat_ai: number;
  de_xuat_trang_thai: string;
  de_xuat_loi: string;
  tu_dang: number;
  tu_dang_khong_duyet: number;
  chay_thu_luc: string;
  kieu_bai: "dai" | "ngan_hai";
  nhan_vat: string;
  phu_de_do: "ai" | "autoreup";
  phong_cach: string;
  anh_mau: string | null;
  phien_rieng: number;
  tong: number;
  anh: number;
  theo_trang_thai: Record<string, number>;
  ngay_cuoi_ke_hoach: string | null;
  phien_chat: { ai: string; url: string; so_luot: number; dung_luc: string }[];
}

export interface Bai {
  id: string;
  ke_hoach_id: string;
  trang_id: string;
  ma: string;
  ngay: number;
  stt: number;
  gio_du_kien: string;
  chu_de: string;
  tieu_de_du_kien: string;
  goc_trien_khai: string;
  dang_bai: string;
  muc_tieu: string;
  trang_thai: string;
  tieu_de: string;
  noi_dung: string;
  hashtags: string;
  so_lan_viet: number;
  loi: string;
  chat_url: string;
  anh_trang_thai: string;
  anh_loi: string;
  ghi_chu: string;
  viet_luc: string;
  duyet_luc: string;
  dang_luc: string;
  ai_viet: string;
  dang_trang_thai: string;
  dang_loi: string;
  dang_buoc: string;
  chay_thu_luc: string;
  phu_de: string;
  canh_anh: string;
  ten_trang: string;
  nen_tang: string;
  ke_hoach_bat_dau: string;
  anh_id: number | null;
  dich_dang_id: string | null;
  trang_tu_dang: number;
  kieu_bai: "dai" | "ngan_hai";
  trang_phu_de_do: string;
  phien_ban?: { id: number; so: number; tieu_de: string; noi_dung: string; nguon?: string; tao_luc: string }[];
  anh?: { id: number; so: number; nguon: string; chon: number; tao_luc: string; co_goc: boolean }[];
}

export interface LanChayNd {
  id: string;
  loai: string;
  trang_id: string;
  bai_id: string | null;
  nguon: string;
  trang_thai: "cho" | "chay" | "xong" | "loi" | "huy" | string;
  thong_bao: string;
  bat_dau: string;
  ket_thuc: string;
  thoi_gian_ms: number;
  ten_trang: string;
  ma_bai: string;
}

export const TT_BAI: Record<string, { nhan: string; tone: Tone }> = {
  chua_viet: { nhan: "Chưa viết", tone: "idle" },
  dang_viet: { nhan: "Đang viết", tone: "run" },
  da_viet: { nhan: "Đã viết", tone: "accent" },
  da_duyet: { nhan: "Đã duyệt", tone: "ok" },
  da_dang: { nhan: "Đã đăng", tone: "ok" },
  bo_qua: { nhan: "Bỏ qua", tone: "idle" },
  loi: { nhan: "Lỗi", tone: "err" },
};
export const TT_ANH: Record<string, { nhan: string; tone: Tone }> = {
  chua: { nhan: "Chưa có ảnh", tone: "idle" },
  dang_tao: { nhan: "Đang tạo ảnh", tone: "run" },
  xong: { nhan: "Có ảnh", tone: "ok" },
  loi: { nhan: "Ảnh lỗi", tone: "err" },
  bo_qua: { nhan: "Không cần ảnh", tone: "idle" },
};
export const TT_DANG: Record<string, { nhan: string; tone: Tone }> = {
  cho: { nhan: "Chờ đăng", tone: "idle" },
  dang: { nhan: "Đang đăng", tone: "run" },
  da_bam: { nhan: "Đã bấm Đăng, cần kiểm tra", tone: "warn" },
  da_dang: { nhan: "Đã lên Facebook", tone: "ok" },
  loi: { nhan: "Đăng lỗi", tone: "err" },
  chay_thu: { nhan: "Đã chạy thử", tone: "accent" },
};
export const LOAI_VIEC: Record<string, string> = {
  ke_hoach: "Lập kế hoạch",
  viet_bai: "Viết bài",
  anh_bai: "Tạo ảnh",
  de_xuat_trang: "Đề xuất Page",
  dang_bai: "Đăng bài",
};

export const useTrangNd = () => useQuery({ queryKey: ["nd-trang"], queryFn: ({ signal }) => get<Trang[]>(ND("/trang"), signal), refetchInterval: 20_000 });
export const useTongQuanNd = () =>
  useQuery({
    queryKey: ["nd-tong-quan"],
    queryFn: ({ signal }) =>
      get<{
        lich: { tam_dung: boolean; tu_nhap_facebook: boolean; trang_tu_dang: number; bai_tiep_theo: { ma: string; gio_du_kien: string; ten_trang: string } | null };
        facebook: { dang_nhap: boolean; tong: number; chua_nhap: number };
        anh: { nguon: string[]; gemini: boolean; meta: boolean };
        viec_dang_mo: number;
        lan_chay: LanChayNd[];
      }>(ND("/tong-quan"), signal),
    refetchInterval: (q) => ((q.state.data?.viec_dang_mo ?? 0) > 0 ? 3_000 : 20_000),
  });
