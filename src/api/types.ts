// Kiểu dữ liệu của API AutoReup, đo từ phản hồi thật (26/11/2026). Trường nào backend có thể bỏ thì để tuỳ chọn.

export type Tang = "luu_tru" | "xu_ly" | "studio";
export const CAC_TANG: Tang[] = ["luu_tru", "xu_ly", "studio"];

// ---------------------------------------------------------------- /api/quan-tri
export type TrangThaiAi = "san_sang" | "canh_bao" | "nghi" | "loi" | "tat";
export interface AiTrangThai {
  ma: string;
  ten: string;
  vai_tro: string[];
  bat: boolean;
  dang_nhap: boolean;
  dang_nhap_luc: string;
  nghi_giay: number;
  lan_cuoi: { ok: boolean | null; luc: number | null; loi: string };
  loi_moi: number;
  trang_thai: TrangThaiAi;
  ly_do: string;
  href: string | null;
}
export interface HeThongMuc {
  ma: string;
  ten: string;
  trang_thai: "ok" | "canh_bao" | "loi" | string;
  chi_tiet: string;
  href: string | null;
}
export interface CongDoan {
  ma: string;
  ten: string;
  lan: number;
  loi: number;
  loi_gan: { luc: number; loi: string; video: string; id: string } | null;
  ti_le_loi: number;
  so_do: number;
  tb: number | null;
  trung_vi: number | null;
  lau_nhat: number | null;
  tong: number;
  ty_trong: number;
  cham_nhat: boolean;
  hay_loi_nhat: boolean;
}
export interface SanLuong {
  so_ngay: number;
  lay_ve: number;
  xu_ly_xong: number;
  loi: number;
  thanh_pham: number;
  da_dang: number;
  giay_moi_video: number | null;
}
export interface QuanTri {
  so_ngay: number;
  luc: number;
  ai: AiTrangThai[];
  he_thong: HeThongMuc[];
  cong_doan: { so_ngay: number; cong_doan: CongDoan[]; tong_giay: number };
  san_luong: SanLuong;
  loi: Record<string, string>;
}

// ---------------------------------------------------------------- việc lịch theo tầng (/api/tang)
export interface LanChay {
  id?: string;
  viec_id?: string;
  tang?: Tang;
  kieu?: string;
  bat_dau: number | null;
  ket_thuc?: number | null;
  trang_thai: "xong" | "loi" | "chay" | string;
  ket_qua?: string | Record<string, unknown> | null;
  loi?: string;
}
export interface ViecLich {
  id: string;
  tang: Tang;
  loai: string;
  ten: string;
  bat: boolean;
  che_do: "khoang" | "hang_ngay";
  moi_gio: number;
  luc: string;
  tham_so: Record<string, unknown>;
  lan_toi: number | null;
  tao_luc?: number;
  sua_luc?: number;
  khung_bat: boolean;
  khung_tu: string;
  khung_den: string;
  lan_cuoi: LanChay | null;
  cho: unknown | null;
  /** đã tới giờ mà chưa bắt đầu (tầng đang chạy việc khác); server cũ chưa có */
  den_han?: boolean;
  /** tầng Xử lý: việc "đang chạy" mà quy trình của nó mới chỉ đứng chờ máy rảnh (máy bận một quy trình bấm tay); server cũ chưa có */
  cho_may?: boolean;
}
/** Lịch riêng của một quy trình (khâu Xử lý), dieu_phoi dựng giả thành một "việc". */
export interface LichQuyTrinh {
  id: string;
  ten: string;
  loai: "lich_quy_trinh";
  bat: boolean;
  every_hours: number | null;
  mode: string | null;
  at: string | null;
  lan_toi: number | null;
  dang_chay: boolean;
  lan_cuoi: { trang_thai: string; bat_dau: number | null; ket_qua: { ok: number; failed: number } } | null;
  tang?: Tang;
}
export type ViecBatKy = ViecLich | LichQuyTrinh;
export const laLichQuyTrinh = (v: ViecBatKy): v is LichQuyTrinh => v.loai === "lich_quy_trinh";

export interface LoaiViec {
  loai: string;
  mo_ta: string;
  tham_so_mau: Record<string, unknown>;
}
export interface TangTongQuan {
  tang: Tang;
  ten: string;
  tom_tat: string;
  vao: string;
  ra: string;
  stt: number;
  dang_chay: boolean;
  dang_cho: number;
  /** mọi lượt đang đợi của tầng (bấm tay, lịch đã tới giờ, hàng đợi quy trình); `dang_cho` chỉ là lượt bấm tay. Server cũ chưa có */
  luot_cho?: number;
  thong_ke: Record<string, number> | null;
  loai_viec: LoaiViec[];
  viec: ViecLich[];
}

// ---------------------------------------------------------------- /api/tang/dieu-phoi
export type TrangThaiKhau = "loi" | "cho" | "nghi" | "tot";
export type HanhDong =
  | { kieu: "lien_ket"; nhan: string; href: string }
  | { kieu: "tao_viec"; nhan: string; tang: Tang; loai: string; ten: string; tham_so: Record<string, unknown> }
  | { kieu: "sua_viec"; nhan: string; tang: Tang; id: string };
export interface Khau {
  ma: "lay_video" | "xu_ly" | "dang";
  ten: string;
  trang_thai: TrangThaiKhau;
  ly_do: string[];
  tom_tat: string;
  viec: ViecBatKy[];
  hanh_dong: HanhDong[];
  so: Record<string, number | boolean>;
  tu_dong: boolean;
}
export interface QuyTrinhLon {
  id: string;
  ten: string;
  /** kiểu xử lý của quy trình (server từ 29/11/2026): "dub" | "original"; dùng đặt tên việc «Chạy quy trình» */
  mode?: string;
  nguon: string[];
  kenh: string[];
  trang_thai: "loi" | "cho" | "tot";
  ly_do: string;
  /** Khâu cần sửa trước (server từ 09/12/2026, `dieu_phoi.khau_nghen`): Lỗi trước Đang chờ, cùng mức thì khâu gần đầu ra trước, bỏ khâu đang chạy; null = không có. */
  nghen?: Khau["ma"] | null;
  tu_dong: { du: boolean; thieu: string[] };
  dang_chay: boolean;
  khau: Khau[];
  /** Nhịp TỐI ĐA theo lịch, video/ngày (server từ 27/11/2026): xử lý = lịch x limit; đăng = việc đăng đang bật x số thành phẩm mỗi lần. */
  nhip?: { xu_ly: number; dang: number; dang_chung: boolean };
}
export interface DieuPhoi {
  quy_trinh: QuyTrinhLon[];
  dem: { tot: number; cho: number; loi: number };
  viec_le: ViecLich[];
  luc: number;
}

// ---------------------------------------------------------------- /api/attention, /api/activity
// ---------------------------------------------------------------- /api/kiem-bai-dang (kiểm bài đã đăng THẬT trên nền tảng)
export type KqNenTang = "co" | "khong_thay" | "chua_cong_khai" | "khong_kiem";
export interface KetQuaNenTang {
  kq: KqNenTang;
  chi_tiet: string;
  dich: string | null;
  link: string | null;
  ten_noi?: string | null;
}
export interface KiemThanhPham {
  luc: number;
  title: string;
  /** mã video gốc của thành phẩm */
  nguon?: string | null;
  du: boolean;
  ghi_chu?: string;
  nen_tang: Record<string, KetQuaNenTang>;
}
export interface KiemBaiDang {
  dang_chay: boolean;
  bat_dau: number | null;
  xong_luc: number | null;
  loi: string | null;
  so_tp: number;
  /** mã video gốc của lượt đang kiểm, và của các video bấm kiểm riêng đang chờ lượt kế tiếp */
  muc?: string[];
  cho?: string[];
  ket_qua: Record<string, KiemThanhPham>;
}

export interface ChuY {
  key: string;
  level: "warn" | "error" | "info" | string;
  title: string;
  detail: string;
  href: string | null;
  action: string | null;
  /** lệnh cho giao diện: làm lại một bước, hoặc "settings" = mở trang Cài đặt (cookie sắp / đã hết hạn) */
  do: { kieu: "lam_lai_buoc"; buoc: string; nhan_buoc: string; nguon: string[]; nhan: string } | "settings" | null;
}
export interface ChuYPhanHoi {
  entries: ChuY[];
  errors: number;
  now: number;
}
export interface Crawl {
  id: string;
  name: string;
  platform: string;
  status: string;
  total: number;
  done: number;
  saved: number;
  skipped: number;
  failed: number;
  current: string | null;
  error: string | null;
  created: number;
  finished_at: number | null;
}
export interface TacVu {
  id: string;
  kind?: string;
  status: string;
  title?: string;
  stage?: string;
  percent?: number;
  [k: string]: unknown;
}
export interface LanChayQuyTrinh {
  id?: string;
  wf_id?: string;
  name?: string;
  status: string;
  started_at?: number;
  items?: { id: string; title: string; status: string; stage?: string; job_id?: string | null }[];
  [k: string]: unknown;
}
export interface HoatDong {
  crawls: Crawl[];
  jobs: TacVu[];
  runs: LanChayQuyTrinh[];
  now: number;
}

// ---------------------------------------------------------------- /api/tang/ket-qua
export type NhomKetQua = "dang_xu_ly" | "loi" | "thieu" | "chua_co_tp" | "san_sang" | "da_dang";
export interface KetQuaDong {
  ma: string;
  tieu_de: string;
  nen_tang: string;
  kenh: string;
  quy_trinh: string | null;
  /** tên quy trình còn là một quy trình ĐANG CÓ không (false = đã xoá hoặc tên cũ); null = không rõ quy trình; chưa có trường = server cũ */
  quy_trinh_hien_co?: boolean | null;
  flow: string | null;
  tong: number;
  xong: number;
  loi: number;
  thieu: number;
  nhom_tong: number;
  nhom_xong: number;
  so_thanh_pham: number;
  so_san_sang: number;
  thanh_pham: { id: string; san_sang: boolean; da_hoan_thanh: boolean }[];
  nhom: NhomKetQua;
  luc: string | null;
  /** có ảnh bìa gốc (`/api/library/{ma}/thumb`) */
  anh_bia?: boolean;
  thoi_luong?: number | null;
  /** kích thước video gốc (pixel); chưa đo hoặc server cũ thì không có */
  rong?: number | null;
  cao?: number | null;
  tong_giay?: number | null;
  /** bước video đang đứng: đang chạy → lỗi → chưa xong đầu tiên; null = đủ bước hoặc đã đăng */
  buoc?: BuocKet | null;
}
/** GET /api/library/jobs: một tác vụ lưu vào Kho gần đây (chỉ trong bộ nhớ server, mất khi khởi động lại) */
/** GET /api/workflows/nhe: quy trình bản nhẹ cho ô chọn (không thống kê) */
export interface QuyTrinhNhe {
  id: string;
  name: string;
  mode: "dub" | "original" | string;
  sources: string[];
}
export interface TacVuLuuKho {
  id: string;
  status: string;
  percent: number | null;
  url: string;
  platform: string | null;
  error: string | null;
  note: string | null;
  title: string | null;
  /** mã mục Kho khi đã lưu xong */
  item: string | null;
  created: number | null;
  /** lần ghi nhật ký gần nhất (epoch giây) */
  luc: number | null;
  dang_chay: boolean;
}
export interface BuocKet {
  key: string | null;
  label: string;
  state: string;
  error: string | null;
  tien_do: string | null;
  phan_tram: number | null;
}
export interface BuocCon {
  key?: string;
  name: string;
  status: string;
  detail?: string;
  seconds?: number | null;
  percent?: number | null;
  phases?: { name?: string; text?: string; status?: string; seconds?: number }[];
}
export interface Buoc {
  key: string;
  label: string;
  state: "done" | "failed" | "stale" | "pending" | "running" | "skip" | string;
  needs: string[];
  at: string | null;
  error: string | null;
  job_id: string | null;
  manual: boolean;
  steps: BuocCon[];
  seconds: number | null;
  started: string | null;
  work: number | null;
  overlap: number | null;
  stale_why: "tuy_chon" | "buoc_truoc" | null;
  stale_by: string | null;
  /** bản dài của video đã đăng: bước chưa xong / cần làm lại này không làm lại nữa (server từ 29/11/2026), hiện "Đã đăng" và không có nút làm lại */
  da_dang?: boolean;
  tien_do?: string;
  phan_tram?: number;
}
export interface NhomBuoc extends Buoc {
  thanh_vien: Buoc[];
  lam_lai: { key: string; label: string; keo_theo: boolean }[];
  doan: "noi_tiep" | "doc_lap";
  nhom: string;
  can?: string[];
}
export interface ThanhPhamKetQua {
  id: string;
  tieu_de: string;
  mat_file: boolean;
  da_hoan_thanh: boolean;
  duyet_tay: { at: string; ghi_chu: string } | null;
  /** thành phẩm phụ cắt từ video dài: shorts (đăng YouTube) | fb_ngan (N phút đầu, đăng Facebook); null = video dài (server từ 28/11/2026) */
  phu?: "shorts" | "fb_ngan" | null;
  /** giây */
  thoi_luong?: number | null;
  /** kích thước file thành phẩm (khung ra, có thể khác video gốc: nguồn 720p ra khung 720) */
  rong?: number | null;
  cao?: number | null;
  san_sang: boolean;
  ly_do: string[];
  tao_luc: string | null;
  /** ảnh bìa tầng Studio đặt khi đăng (server từ 12/12/2026); null = server không đọc được */
  anh_bia?: AnhBiaKhiDang | null;
}
export interface AnhBiaKhiDang {
  /** ảnh ở `/api/library/{ma}/thumb`, `vi` = ảnh bìa riêng của thành phẩm (`?lang=vi`); null = không đặt ảnh nào (xem `ly_do`) */
  anh: { ma: string; vi: boolean } | null;
  kieu: KieuAnhBia;
  /** việc «Đăng thành phẩm» quyết định kiểu ảnh; null = chưa việc nào nhận thành phẩm này */
  viec: { id: string; ten: string; bat: boolean } | null;
  ly_do: string | null;
  /** kết quả đặt ảnh bìa của lần đăng, theo nền tảng (cùng các mã với `NoiDang.anh_bia.kq`) */
  ket_qua: Record<string, string>;
  /** ảnh đổi sau khi bài đã lên: bài trên nền tảng có thể còn mang ảnh cũ */
  doi_sau_dang: boolean;
}
export interface KetQuaChiTiet {
  ma: string;
  tieu_de: string;
  nen_tang: string;
  kenh: string;
  thoi_luong: number | null;
  /** kích thước video gốc (pixel) */
  rong?: number | null;
  cao?: number | null;
  flow: string | null;
  flow_loi: string | null;
  flow_luc: string | null;
  buoc: Buoc[];
  quy_trinh: string | null;
  ly_do: string[];
  tong: number;
  xong: number;
  tong_giay: number | null;
  nhom: NhomBuoc[];
  nhom_tong: number;
  nhom_xong: number;
  nhom_loi: number;
  nhom_thieu: number;
  loi: number;
  thieu: number;
  biet_quy_trinh: boolean;
  /** bản dài đã đăng của video (server từ 29/11/2026): video không bao giờ làm lại nữa */
  ban_dai_da_dang?: { id: string; link: string | null; nen_tang: string | null; da_hoan_thanh: boolean } | null;
  /** video gốc đã dọn khỏi Kho (xoá file, giữ link) */
  da_don?: { at: string; reason?: string; freed?: number } | null;
  thanh_pham: ThanhPhamKetQua[];
}

// ---------------------------------------------------------------- /api/library
/** cho_don: cụm Hoàn thành đã kiểm thấy đủ bài trên mọi nền tảng, chờ dọn (server từ 06/12/2026) */
export type TabKho = "source" | "product" | "completed" | "cho_don" | "excluded";
export interface MucKho {
  id: string;
  key: string;
  url: string;
  title: string;
  platform: string;
  channel: string;
  duration: number | null;
  width: number | null;
  height: number | null;
  ext: string;
  size: number;
  added_at: string;
  has_thumb: boolean;
  has_thumb_vi: boolean;
  missing: boolean;
  archived: boolean;
  /** video lưu thành HAI file hình + tiếng riêng (không phải "đã chia phần") */
  split: boolean;
  /** video gốc đã được chia thành các phần (mã các phần) */
  split_into?: string[];
  flow: { status: string; error: string | null; at: string; by: string; attempts: number; title_vi?: string; cat?: boolean } | null;
  publish: DauDang | null;
  product: string | null;
  /** bản Shorts cắt từ thành phẩm dài, đăng riêng lên YouTube (server từ 28/11/2026) */
  shorts?: boolean;
  /** loại thành phẩm phụ: shorts (YouTube) | fb_ngan (N phút đầu cho Facebook) */
  phu?: "shorts" | "fb_ngan" | null;
  source_id?: string | null;
  completed: boolean;
  completed_at: string | null;
  completed_unit?: boolean;
  /** video gốc đã có thành phẩm ở đâu đó trong Kho (server tính) */
  has_product?: boolean;
  excluded: boolean;
  /** lúc loại bỏ (giờ máy, "2026-12-15T23:06:09") */
  excluded_at?: string | null;
  /** lý do máy tự loại bỏ (phần Bilibili TRÙNG nội dung với phần đã có trong Kho); null = người dùng tự loại bỏ */
  excluded_ly_do?: string | null;
  /** mã mục Kho có cùng nội dung (hồ sơ giữ chỗ của phần trùng) */
  trung_voi?: string | null;
  part_of?: { so_phan: number; tong: number } | null;
  /** video gốc: tên phim đã đặt, kèm nhãn phần ("<Tên Phim> | <tình tiết> (Phần 1/3)"); thành phẩm sẽ mang tên này (server từ 13/12/2026) */
  ten_phim?: string | null;
  /** một phần của video Bilibili NHIỀU PHẦN (分P) trên chính nền tảng: phần `p` trên `tong` của mã `bvid`; `chi_phan` = người dùng dán `?p=N` để lấy riêng phần này */
  nhieu_phan?: { bvid: string; p: number; tong: number; ten_phan?: string; chi_phan?: boolean } | null;
  // các trường dưới có ở cả danh sách lẫn chi tiết (GET /api/library/{id})
  edited?: unknown;
  audio_ext?: string | null;
  src_lang?: string | null;
  /** "set" = người dùng đặt, "platform" = đoán theo nền tảng, "detect" = máy nghe */
  src_lang_by?: string | null;
  hard_subs?: boolean;
  hard_sub_lang?: string | null;
  hard_sub_pos?: string;
  workflow_id?: string | null;
  /** thành phẩm: dấu quy trình và tình trạng file của video gốc (server gửi kèm) */
  source?: { flow: MucKho["flow"] & { job_id?: string | null }; missing?: boolean } | null;
  /** chỉ có ở chi tiết: Gemini còn lượt ảnh bìa chưa lấy được */
  thumb_pending?: boolean;
}
/** Một phim trong hộp «Tên phim»: mọi phần của cùng một video nguồn (`GET /api/ten-phim`). */
export interface PhimKho {
  khoa: string;
  /** một video của phim, để mở */
  id: string;
  ten_goc: string;
  ten: string | null;
  so_phan: number;
  quy_trinh: string;
  dang_xu_ly: boolean;
}
/** Danh sách phát đã có trên YouTube mang tên kiểu cũ: người dùng tự sửa trên YouTube rồi xác nhận. */
export interface SuaYoutube {
  chuoi_id: string;
  id: string;
  ten_goc: string;
  ten_youtube: string;
  /** tên các nơi đăng có danh sách phát này */
  noi: string[];
  /** null = AI chưa đề xuất */
  de_xuat: string | null;
}
export interface LuotTenPhim {
  dang_chay: boolean;
  tong: number;
  xong: number;
  da_dat?: number;
  de_xuat?: number;
  khong_ro?: number;
  loi?: number;
  loi_cuoi?: string;
  /** vì sao lượt dừng sớm */
  dung?: string;
}
export interface TenPhimKho {
  /** quy trình đang bật «Đặt tên phim riêng» */
  quy_trinh: { id: string; ten: string }[];
  ai: boolean;
  chua_co: PhimKho[];
  da_co: PhimKho[];
  sua_youtube: SuaYoutube[];
  luot: LuotTenPhim | null;
  /** tên gốc của phim đang hỏi AI */
  dang: string | null;
}
/** Dấu đăng / gửi Studio của một thành phẩm (`publish` trong chỉ mục Kho). */
export interface DauDang {
  status: "sent" | "partial" | "published" | "error" | string;
  via?: string;
  page?: string;
  targets?: string[];
  /** `hien_thi` chỉ có ở bài YouTube đăng Riêng tư (bài công khai không có khoá này) */
  dang?: Record<string, { link?: string; hien_thi?: HienThiYt }>;
  /** chế độ YouTube đã chọn ở lần xếp hàng gần nhất: đăng lại giữ đúng chế độ này */
  yt_hien_thi?: HienThiYt | null;
  error?: string | null;
  sent_at?: string;
  attempts?: number;
  retry_at?: number | null;
  muc_tieu?: Record<string, string>;
  dang_do?: Record<string, { dich?: string; da_bam?: boolean }>;
}
export interface TrangKho {
  enabled: boolean;
  items: MucKho[];
  offset: number;
  limit: number;
  total: number;
  bytes: number;
  has_more: boolean;
  tab_total: number;
  tab_bytes: number;
  counts: Record<string, number>;
  status_counts: Record<string, number>;
  platforms: string[];
  channels: string[];
  groups: { platform: string; channel: string; n: number; bytes: number }[];
  dir: string;
  /** dung lượng còn trống của ổ chứa Kho (byte); null khi server không đo được */
  o_trong?: number | null;
}

// ---------------------------------------------------------------- /api/dang, /api/profiles
export interface NoiDang {
  id: string;
  nen_tang: "youtube" | "facebook" | "tiktok" | string;
  ten: string;
  url?: string;
  ten_kenh?: string;
  anh_luc?: number | null;
  loai?: string;
  /** chỉ YouTube: bộ đăng chọn "Có, video này dành cho trẻ em" (server từ 28/11/2026) */
  tre_em?: boolean;
  /** kết quả ảnh bìa của lần đăng thành công gần nhất lên nơi này (server từ 28/11/2026); giay = thời lượng video */
  anh_bia?: { kq: "da_dat" | "khong_cho" | "chua_thay" | "khong_co" | "khong_ho_tro" | string; luc: number; giay: number | null } | null;
}
export interface ViecDang {
  id: string;
  ma_muc: string;
  dich_id: string;
  nen_tang: string;
  ten: string;
  trang_thai: "queued" | "running" | "done" | "error" | string;
  buoc: string;
  link: string | null;
  loi: string | null;
  luc: number;
  chay_thu: boolean;
  bat_dau: number | null;
  cap_nhat: number | null;
  da_bam: boolean;
}
export interface DangPhanHoi {
  trinh_duyet: boolean;
  dich: NoiDang[];
  nen_tang: Record<string, { ten: string; dang_nhap_luc: string | null; dang_nhap: { state: string; message: string } }>;
  viec: ViecDang[];
}
export interface KenhDaLuu {
  id: string;
  platform: string;
  name: string;
  name_vi?: string;
  url: string;
  avatar?: string;
  crawled_to?: number;
  crawl_complete?: boolean;
}

// ---------------------------------------------------------------- hệ thống khác
export interface TrinhDuyet {
  enabled: boolean;
  visible: boolean;
  /** Cửa sổ mở thu nhỏ ở taskbar (14/12/2026); server cũ chưa có trường này. */
  minimized?: boolean;
  /** Chế độ thu nhỏ do biến môi trường quyết định: công tắc không đổi được. */
  minimized_locked?: boolean;
  profile: string;
  running: boolean;
  windows: { owner: string; host: string }[];
  login_window: boolean;
  /** Chạy trong Docker: xem được màn hình Chrome ở /man-hinh/ (26/12/2026); server cũ chưa có trường này. */
  screen?: boolean;
}
export interface Csdl {
  enabled: boolean;
  file: string;
  bytes: number;
  sao_luu?: { file: string; luc?: string | number; bytes?: number }[] | Record<string, unknown>;
  [k: string]: unknown;
}
/** GET /api/thong-bao: thông báo của Windows khi "Cần chú ý" có mục mới (27/11/2026). */
export interface ThongBaoWindows {
  bat: boolean;
  tat_bang_bien: boolean;
  ho_tro: boolean;
  nhip: number;
  dang_theo_doi: number;
  lan_cuoi: { luc: number; tieu_de: string; so: number; ok: boolean; loi: string } | null;
}
/** Một bản tin buổi sáng (28/11/2026): những gì dây chuyền làm được từ bản tin trước (`tu`) tới lúc tạo (`den`). */
export interface BanTinNoiDung {
  tu: number;
  den: number;
  xu_ly: { ten: string; xong: number; loi: number }[];
  xong: number;
  loi: number;
  loi_ds: { id: string; title: string; loi: string }[];
  thanh_pham_moi: number;
  /** null = bản tin đầu tiên, chưa có ảnh chụp bài đã đăng để so */
  dang: { id: string; title: string; nen_tang: string }[] | null;
  cho_dang: { ten: string; so: number }[];
  tong_cho_dang: number;
  o_dia: number | null;
  can_chu_y: { loi: number; canh_bao: number; tieu_de: string[] };
  tom_tat: string;
  thong_bao?: { ok: boolean; loi: string };
  /** lượt xem (server từ 28/11/2026): chỉ có khi sáng đó đã đo lượt xem */
  luot_xem?: { luc: number; xem: number; tang_24h: number; so_bai: number; quy_trinh: { ten: string; xem: number; tang_24h: number; so_bai: number }[] } | null;
}
/** Lượt xem của MỘT quy trình (GET /api/luot-xem, 28/11/2026) */
export interface LuotXemQuyTrinh {
  ten: string;
  so_bai: number;
  xem: number;
  tang_24h: number;
  tb: number;
  nen_tang: Record<string, number>;
  top: { id: string; title: string; nen_tang: string; xem: number }[];
}
/** GET /api/luot-xem: sổ bài đã đăng + lượt xem đo mỗi ngày (chỉ đọc trên nền tảng) */
export interface LuotXem {
  quy_trinh: LuotXemQuyTrinh[];
  so_bai: number;
  so_luc: number | null;
  lan_cuoi: {
    luc: number;
    do: number;
    loi: number;
    giay: number;
    nen_tang_loi: Record<string, string>;
    chan_doan: Record<string, unknown>;
    /** tên cột Facebook đã đọc ("Lượt xem", hoặc "Số người tiếp cận" khi không có cột lượt xem) */
    cot_dung?: Record<string, string>;
  } | null;
  /** bài / nền tảng lần đo gần nhất không đo được (bài chưa có số liệu, không thấy bài...) */
  loi_ds?: { id: string; title: string; quy_trinh: string; nen_tang: string; loi: string }[];
  ke_tiep: number;
  gio: string;
  giu_ngay: number;
  dang_chay: boolean;
  bat_dau: number | null;
  /** hạn chế / chế độ hiển thị bài YouTube đọc ở YouTube Studio cùng lượt đo (server từ 28/11/2026); null khi server lỗi đọc */
  han_che?: HanCheYoutube | null;
}
/** GET /api/suc-khoe-bai (cũng nằm ở `han_che` của /api/luot-xem): cột "Thông báo" + "Chế độ hiển thị" của YouTube Studio > Nội dung */
export interface HanCheYoutube {
  luc: number | null;
  /** tên kênh → lỗi khi đọc kênh đó */
  loi: Record<string, string> | null;
  tom_tat: {
    so_kenh: number;
    so_bai: number;
    xem: number;
    han_che: { kenh: string; tieu_de: string; van_de: string }[];
    /** số liệu Analytics 28 ngày ("Chế độ nâng cao") đọc cùng lượt (server từ 28/11/2026) */
    hieu_suat?: HieuSuatYoutube;
  } | null;
  dang_chay: boolean;
  bat_dau: number | null;
}
/** Chẩn đoán từng bài theo phễu: có được hiển thị không → có ai bấm không → có xem lâu không */
export type ChanDoanYoutube = "moi" | "khong_ro" | "it_hien_thi" | "ctr_thap" | "giu_chan_thap" | "on";
export interface HieuSuatYoutube {
  kenh: {
    ten: string;
    dang_ky: number | null;
    xem: number | null;
    hien_thi: number | null;
    /** phần trăm, 2.9 = 2,9% */
    ctr: number | null;
    /** thời lượng xem trung bình, giây */
    avd: number | null;
    /** nguồn lưu lượng nhiều lượt xem nhất trước; ty_le là phần trăm */
    nguon: { ten: string; xem: number; ty_le: number | null }[];
    loi: string | null;
  }[];
  bai: {
    kenh: string;
    tieu_de: string;
    ma: string | null;
    hien_thi: number | null;
    ctr: number | null;
    xem: number | null;
    avd: number | null;
    thoi_luong: number | null;
    chan_doan: ChanDoanYoutube;
    cau: string;
  }[];
  dem: Partial<Record<ChanDoanYoutube, number>>;
  /** "9/12 bài YouTube: ..." (rỗng khi chưa có bài đủ tuổi để xét) */
  ket_luan: string;
  /** phần trăm lượt xem 28 ngày của mọi kênh theo nguồn: Shorts ("Trang video ngắn"), Tìm kiếm, đề xuất (trang chủ + video đề xuất) */
  shorts: number | null;
  tim_kiem?: number | null;
  de_xuat?: number | null;
}
/** GET /api/binh-luan-fb: bình luận link YouTube vào bài Facebook (Page) của bản rút gọn (server từ 28/11/2026) */
export interface BinhLuanFb {
  bai: {
    ma: string;
    tieu_de?: string;
    /** cho: chờ tới hạn / thử lại; da_bam: đã bấm Đăng mà chưa thấy bình luận (người dùng xác nhận); xong; loi: quá 4 giờ; bo_qua: không phải Page */
    trang_thai: "cho" | "da_bam" | "xong" | "loi" | "bo_qua" | string;
    thay_luc?: number;
    lan_thu?: number;
    lan_cuoi?: number | null;
    loi?: string | null;
    noi_dung?: string;
    link_yt?: string;
    ma_bai?: string | null;
    xong_luc?: number;
    da_co?: boolean;
  }[];
  /** phiên Facebook có thể kẹt ở tư cách Page (chặn đăng lên tài khoản cá nhân) */
  lech_tu_cach: { luc: number; can: string; dang: string; url?: string } | null;
  ten_ca_nhan: string | null;
  bat: boolean;
  nhip: number;
  dang_chay: boolean;
  bat_dau: number | null;
}
/** GET /api/ban-tin */
export interface BanTin {
  bat: boolean;
  gio: string;
  ke_tiep: number | null;
  gan_nhat: BanTinNoiDung | null;
}
export interface SuKienLoi {
  kind: string;
  at: number;
  title: string;
  detail: string;
  by?: string;
  href?: string | null;
}

/** Một thành phẩm trong hàng chờ đăng của một việc `dang_thanh_pham` (GET /api/tang/studio/viec/{id}/hang-cho), đúng thứ tự việc sẽ đăng. */
export interface MucHangChoDang {
  id: string;
  title: string;
  /** null = video dài; "shorts" | "fb_ngan" = thành phẩm phụ */
  phu: "shorts" | "fb_ngan" | null;
  duration: number | null;
  anh: boolean;
  anh_vi: boolean;
  /** nơi đăng thật sự của thành phẩm này trong việc ("YouTube · tên kênh") */
  dich: string[];
  /** chua_du: chưa qua cổng Studio; cho_anh_bia: việc đăng kiểu ảnh bìa AI mà thành phẩm chưa có ảnh (chờ việc «Chuẩn bị ảnh bìa», 11/12/2026);
   *  cho_video_dai: bản phụ chờ video dài lên YouTube; khong_noi: việc không có nơi đăng hợp */
  trang_thai: "san_sang" | "chua_du" | "cho_anh_bia" | "cho_video_dai" | "khong_noi";
  ly_do: string[];
  /** lần chạy tới của việc sẽ đăng thành phẩm này */
  lan_toi: boolean;
}

// ---------------------------------------------------------------- /api/tang/xu_ly/hang-doi (12/12/2026)
/** Một video của lần đang chạy: `xong`/`tong` bước (cùng số đếm với trang Kết quả video), `buoc` là bước đang đứng. */
export interface VideoDangChay {
  id: string;
  title: string;
  platform: string;
  duration: number | null;
  anh: boolean;
  anh_vi: boolean;
  trang_thai: "queued" | "preparing" | "running" | "done" | "error" | "skipped" | "cancelled" | "paused";
  dang: string | null;
  phan_tram: number | null;
  loi: string | null;
  lam_not: boolean;
  buoc: { key: string | null; label: string; state: string; error: string | null; tien_do: string | null; phan_tram: number | null } | null;
  xong: number | null;
  tong: number | null;
}
export interface LuotDangChay {
  loai: "quy_trinh" | "viec" | "thu_cong";
  nguon: "lich" | "tay";
  ten: string;
  workflow_id: string | null;
  viec_id: string | null;
  viec_ten: string | null;
  bat_dau: number | null;
  dang_huy: boolean;
  ghi_chu: string | null;
  video: VideoDangChay[];
}
/** Video mà một lượt đang chờ sẽ lấy (dự kiến theo Kho lúc này). */
export interface VideoSeLay {
  id: string;
  title: string;
  platform: string;
  channel: string;
  duration: number | null;
  retry: boolean;
  error: string | null;
  attempts: number;
  finishing: boolean;
  anh: boolean;
  anh_vi: boolean;
  /** video dài sẽ được chia thành từng ấy phần trước khi xử lý */
  so_phan: number | null;
}
export interface LuotCho {
  id: string;
  vi_tri: number;
  loai: "quy_trinh" | "viec";
  nguon: "lich" | "tay";
  ten: string;
  workflow_id: string | null;
  viec_id: string | null;
  viec_ten: string | null;
  cho_tu: number | null;
  khung: string | null;
  /** lý do tới lượt sẽ KHÔNG chạy (hết khung giờ, quy trình đang tạm dừng) */
  bo_qua: string | null;
  ghi_chu: string | null;
  video: VideoSeLay[];
}
export interface HangDoiXuLy {
  now: number;
  dang_chay: LuotDangChay[];
  /** đúng thứ tự sẽ chạy */
  cho: LuotCho[];
}

// ---------------------------------------------------------------- /api/tang/xu_ly/chuan-bi (14/12/2026)
/** Một phim đứng đầu hàng; `muc`: `mang` = đã dịch, `doc` = đã dịch và đọc giọng, null = chưa làm. */
export interface PhimChuanBi {
  id: string;
  title: string;
  quy_trinh: string;
  muc: "mang" | "doc" | null;
  loi: string | null;
  so_loi: number;
}
export interface ChuanBiTruoc {
  bat: boolean;
  so_phim: number;
  so_phim_toi_da: number;
  dang: { id: string; title: string; muc: "mang" | "doc"; stage: string | null; percent: number | null; bat_dau: number; dang_dung: boolean } | null;
  /** vì sao lúc này không làm gì ("" khi đang làm hoặc server vừa mở) */
  ly_do: string;
  phim: PhimChuanBi[];
}

// ---------------------------------------------------------------- /api/tang/xu_ly/cho-xu-ly (12/12/2026)
/** Một quy trình nhìn từ tab Video gốc của Kho. */
export interface QuyTrinhCho {
  id: string;
  ten: string;
  /** có việc lịch «Chạy quy trình» đang bật và quy trình không tạm dừng */
  lich: boolean;
  lan_toi: number | null;
  tam_dung: boolean;
  dang_chay: boolean;
  /** mã các video lượt tự chạy tới SẼ lấy (cùng cách chọn với lần chạy thật) */
  luot_toi: string[];
  /** vì sao lượt tới lấy ít hơn (đủ thành phẩm chờ đăng, ổ đầy) */
  ghi_chu: string | null;
}
export interface ChoXuLy {
  quy_trinh: QuyTrinhCho[];
  /** mã video gốc -> quy trình của nó và vị trí trong hàng (0 = đầu hàng, null = không đứng trong hàng nào) */
  video: Record<string, { wf: string | null; vi_tri: number | null }>;
}

export interface HangChoDang {
  viec_id: string;
  limit: number;
  /** tổng số thành phẩm đang chờ (ds chỉ có tối đa 60 cái đầu) */
  tong: number;
  thu_tu_rieng: boolean;
  ds: MucHangChoDang[];
  /** kiểu ảnh bìa của việc (`KIEU_ANH_BIA` ở viec.ts); server cũ chưa có */
  anh_bia?: KieuAnhBia;
  /** chế độ hiển thị trên YouTube của việc; server cũ chưa có */
  yt_hien_thi?: HienThiYt;
}

/** Chế độ hiển thị khi đăng YouTube, `tham_so.yt_hien_thi` của việc `dang_thanh_pham` (12/12/2026). Facebook và TikTok luôn công khai. */
export type HienThiYt = "cong_khai" | "rieng_tu";

/** Kiểu ảnh bìa khi đăng, `tham_so.anh_bia` của việc `dang_thanh_pham` (11/12/2026): ai | nhan_vat cần việc «Chuẩn bị ảnh bìa» tạo trước. */
export type KieuAnhBia = "ai" | "nhan_vat" | "goc" | "co_san";

// ---------------------------------------------------------------- Cài đặt (30/11/2026)
/** Cookie đăng nhập dùng để TẢI / phân tích video (yt-dlp) của một nền tảng. Server không bao giờ trả giá trị cookie. */
export interface CookieNenTang {
  platform: string;
  /** nguồn đang dùng: biến môi trường > file đã nhập > đọc từ trình duyệt; null = chưa có */
  source: "file" | "env" | "browser" | null;
  count: number | null;
  updated_at: string | null;
  file: boolean;
  /** hạn của cookie đăng nhập trong file (không ghi hạn thì null) */
  expires_at: string | null;
  expired: boolean;
  expiring_soon: boolean;
}
export interface TrangThaiCookie {
  platforms: CookieNenTang[];
  /** COOKIES_FROM_BROWSER của server (tên trình duyệt), null = không dùng */
  browser: string | null;
}
/** Cửa sổ đăng nhập riêng để lấy cookie (mỗi lúc một cửa sổ). */
export interface DangNhapCookie {
  platform: string | null;
  state: "idle" | "waiting" | "done" | "failed";
  message: string;
  count: number;
  /** giây (epoch) */
  started_at: number;
  /** nền tảng đăng nhập được bằng cửa sổ riêng; nền tảng khác chỉ nhập bằng file cookies.txt */
  supported: string[];
}
export interface TrangThaiSnapwc {
  enabled: boolean;
  /** false = tắt bằng biến môi trường SNAPWC=0 */
  env_enabled: boolean;
  /** có Edge / Chrome trên máy */
  browser: boolean;
  cooldown_seconds: number;
  last_error: string | null;
  last_ok_at: number | null;
}
export interface KetQuaKhoiPhuc {
  restored: Record<string, number>;
  skipped: Record<string, number>;
  notes: string[];
}

/** Một giọng đọc của `/api/dub/voices` (gom theo mã ngôn ngữ). VieNeu (`vieneu:<tên>`) chạy trên máy, có `label`, `region`, `style`; edge-tts cần mạng. */
export interface GiongDoc {
  name: string;
  label?: string;
  locale: string;
  gender: "Female" | "Male" | string;
  /** miền (Bắc / Nam...) của giọng VieNeu */
  region?: string;
  /** phong cách: Kể chuyện, Đọc truyện, Tự nhiên, Tin tức */
  style?: string;
  /** giọng máy chủ dùng khi không chọn riêng (một giọng mỗi giới tính) */
  default?: boolean;
}
export interface NgonNguLongTieng {
  code: string;
  name: string;
}

/** Một AI trong chuỗi dịch (`GET /api/translate/status` `chain`): Claude CLI → ChatGPT → DeepSeek → Meta AI → Grok → Qwen → API key. */
export interface MatXichDich {
  id: string;
  label: string;
  ten: string;
  state: "active" | "ready" | "off";
  note?: string;
  error?: string;
  switch: { on: boolean; can: boolean };
  test: boolean;
}
export interface TrangThaiDich {
  chain: MatXichDich[];
  current_name: string;
  warning: string | null;
}
/** `GET /api/translate/claude`: Claude qua Claude Code CLI (dịch và điều phối). `nghi_con` / `tam_nghi_con` tính bằng giây. */
export interface ClaudeCli {
  enabled: boolean;
  model: string;
  nguong: number;
  kiem_anh_bia?: boolean;
  cli: string | null;
  nghi_con?: number;
  nghi_ly_do?: string;
  tam_nghi_con?: number;
  tam_nghi_loi?: string;
  han_muc?: { cua_so?: Record<string, { ti_le: number; reset: number; status?: string }>; luc?: number };
  last?: { ok: boolean | null; message?: string; at?: number; giay?: number };
}
/** `GET /api/loi-goc/nguon`: các nguồn lấy lời gốc bật / tắt, kèm tình trạng đăng nhập của AI nghe. */
export interface NguonLoiGoc {
  moc_phu_de: boolean;
  moc_ocr: boolean;
  meta_nghe: boolean;
  grok_nghe: boolean;
  qwen_nghe: boolean;
  ocr_ai: boolean;
  deepseek_cuoi: boolean;
  /** Claude (Claude Code CLI) chuẩn hoá lời gốc đọc từ hình sau khi máy đọc (từ 15/12/2026; server cũ không có). */
  chuan_hoa_claude?: boolean;
  /** Claude Code CLI đang bật và không nghỉ: tắt thì bước chuẩn hoá bị bỏ qua. */
  claude_san_sang?: boolean;
  meta_dang_nhap?: boolean;
  grok_dang_nhap?: boolean;
  qwen_dang_nhap?: boolean;
  deepseek_bat?: boolean;
}

/** Kết quả Claude kiểm ảnh bìa vừa tạo (`POST /api/library/{id}/thumb/new` `kiem`). */
export interface KiemAnhBia {
  trang_thai: "dat" | "chua_dat" | "bo_qua";
  loi: string[];
  ly_do: string;
}
/** `POST /api/library/{id}/thumb/new`: AI làm mới ảnh bìa. */
export interface KetQuaAnhBiaMoi {
  nguon?: string;
  nen?: string;
  ai?: boolean;
  giay?: number;
  so_nhan_vat?: number;
  khac?: number;
  note?: string;
  kiem?: KiemAnhBia | null;
  kiem_mo_ta?: string;
}

/** POST /api/library/batch: kết quả từng link khi lưu nhiều link vào Kho */
export interface KetQuaThemLink {
  url: string;
  title?: string;
  status: "started" | "exists" | "error" | string;
  error?: string;
  excluded?: boolean;
  /** phần Bilibili máy đã bỏ vì trùng nội dung với phần đã có (dán link có ?p=N để lấy) */
  trung_noi_dung?: boolean;
}
