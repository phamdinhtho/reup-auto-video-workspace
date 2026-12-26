// Kiểu dữ liệu của quy trình theo lịch (/api/workflows), khớp WorkflowOptions / WorkflowSchedule ở backend/tu_dong_hoa/models/quy_trinh.py.
import { useQuery } from "@tanstack/react-query";
import { get } from "@/lib/api";

export type Vi = "tl" | "tr" | "bl" | "br";
export interface SubStyle {
  font: string;
  size: number;
  color: string;
  outline_color: string;
  outline: number;
  box: boolean;
  box_color: string;
  box_opacity: number;
  bold: boolean;
  position: "bottom" | "middle" | "top";
  margin: number;
}
export interface AutoEdit {
  trim_start: number;
  trim_end: number;
  logo?: { position: Vi; size: number; opacity: number; file?: string } | null;
  watermark?: { text: string; font: string; color: string; outline_color: string; outline: number; bold: boolean; x: number; y: number; size: number; opacity: number; move_every_min?: number | null } | null;
  regions: unknown[];
  format: "original" | "youtube" | "reels" | "square";
  fit: "blur" | "crop" | "pad";
  crop?: unknown | null;
  cover_texts?: { text: string; mode: "blur" | "box"; replace?: unknown | null }[];
  cover_corners?: { corners: Vi[]; w: number; h: number; mode: "blur" | "box" } | null;
}
export interface Options {
  mode: "dub" | "original";
  langs: string[];
  gender: "Female" | "Male";
  auto_gender: boolean;
  cut_outro: boolean;
  multi_voice: boolean;
  voices: Record<string, string> | null;
  voices_by: Partial<Record<"Female" | "Male", Record<string, string> | null>> | null;
  rate: number;
  emotion: boolean;
  render: boolean;
  export_srt: boolean;
  burn_subs: boolean;
  sub_credit: string | null;
  split_over_min: number | null;
  split_part_min: number;
  split_keep_original: boolean;
  srt_facebook: boolean;
  sub_style: SubStyle | null;
  genre: string | null;
  style_note: string | null;
  orig_volume: number;
  duck: boolean;
  vi_keep: boolean;
  vi_default: string | null;
  src_lang: string | null;
  hard_subs: boolean;
  hard_sub_lang: string | null;
  cover: { mode: "box" | "blur"; position: "bottom" | "middle" | "top"; height: number; top?: number | null; auto: boolean } | null;
  auto_edit: AutoEdit | null;
  save_product: boolean;
  dang: unknown | null;
  rewrite_meta: boolean;
  /** đặt tên phim riêng: tên thành "Tên Phim | tình tiết ngắn (Phần 1/3)" (server từ 13/12/2026) */
  ten_phim?: boolean;
  hashtags: boolean;
  /** cắt thêm một bản Shorts dọc 9:16 từ thành phẩm dài, đăng riêng lên YouTube (server từ 28/11/2026) */
  shorts?: boolean;
  shorts_giay?: number;
  /** Facebook chỉ đăng N phút đầu (cắt ở chỗ lặng), video dài chỉ lên YouTube */
  fb_ngan?: boolean;
  fb_ngan_phut?: number;
  /** bình luận link YouTube dưới mọi bài Facebook (Page) của quy trình, công tắc riêng từ 29/11/2026; null = quy trình cũ chưa đặt: theo `fb_ngan` (`binhLuanBat`) */
  fb_binh_luan_bat?: boolean | null;
  /** mẫu bình luận, mỗi mẫu phải có {link} */
  fb_binh_luan?: string[];
  fb_binh_luan_cho?: number;
  cover_ai: boolean;
  // `thumb_vi`, `new_cover`, `cover_style` (ảnh bìa) đã gỡ 11/12/2026: ảnh bìa chọn ở việc «Đăng thành phẩm» (`tham_so.anh_bia`, `KIEU_ANH_BIA`)
}
/** Công tắc bình luận link YouTube đang có hiệu lực: giống `binh_luan_fb.binh_luan_bat` của server (chưa đặt thì theo `fb_ngan`). */
export const binhLuanBat = (o: Pick<Options, "fb_binh_luan_bat" | "fb_ngan">): boolean => (o.fb_binh_luan_bat ?? null) === null ? !!o.fb_ngan : !!o.fb_binh_luan_bat;
/** Lịch riêng của quy trình: chỉ còn để đọc dữ liệu cũ. Từ 29/11/2026 server luôn để tắt và không chạy nó; lịch tự chạy là việc «Chạy quy trình». */
export interface LichQt {
  enabled: boolean;
  mode: "interval" | "daily" | "after_crawl";
  every_hours: number;
  at: string;
  next_run?: number | null;
  window_on: boolean;
  window_from: string;
  window_to: string;
  in_window?: boolean;
}
export interface BuocChay {
  key: string;
  name: string;
  status: string;
  percent?: number;
  detail?: string;
  started?: number;
  seconds?: number | null;
}
export interface VideoChay {
  id: string;
  title: string;
  platform?: string;
  status: string;
  job_id?: string | null;
  percent?: number;
  stage?: string;
  error?: string | null;
  attempt?: number;
  steps?: BuocChay[];
}
export interface LanChayQt {
  id: string;
  status: string;
  trigger: string;
  started_at: number;
  finished_at: number | null;
  items: VideoChay[];
  ok: number;
  failed: number;
  skipped?: number;
  error?: string | null;
  stage?: string;
  note?: string;
  cancel?: boolean;
}
export interface VideoKe {
  id: string;
  title: string;
  platform: string;
  channel: string;
  duration: number | null;
  error: string | null;
  attempts: number;
  retry: boolean;
  /** `next`: video đã dựng xong, lần tới chỉ làm nốt (lưu thành phẩm / cắt bản phụ) */
  finishing?: boolean;
  /** có ảnh bìa: GET /api/library/{id}/thumb (`anh_vi`: thêm ?lang=vi) — server từ 28/11/2026 */
  anh?: boolean;
  anh_vi?: boolean;
  /** nằm trong thứ tự người dùng tự xếp (PUT /api/workflows/{id}/thu-tu) */
  da_xep?: boolean;
}
export interface QuyTrinh {
  id: string;
  name: string;
  options: Options;
  sources: string[];
  limit: number;
  schedule: LichQt;
  /** Đang tạm dừng (nút Tạm dừng, server từ 27/11/2026): lịch tự chạy và việc lịch tầng Xử lý không chạy nó cho tới khi bấm Chạy tiếp. */
  tam_dung?: { luc: number } | null;
  created_at: string;
  /** `active` = running + paused + finishing (server gộp); `running` / `paused` có từ 27/11/2026, server cũ không có thì suy từ `active - finishing` */
  stats: { total: number; pending: number; fresh: number; retry: number; done: number; active: number; finishing: number; failed: number; running?: number; paused?: number };
  source_info: { key: string; total: number; pending: number }[];
  next: VideoKe[];
  /** video chờ xử lý theo ĐÚNG thứ tự sẽ chạy (tối đa 50) */
  pick: VideoKe[];
  /** đang dùng thứ tự người dùng tự xếp thay cho mặc định (làm lại trước, rồi cũ nhất trước, các phần của một video liền nhau) */
  thu_tu_rieng?: boolean;
  run: LanChayQt | null;
  history: LanChayQt[];
  cho: { id: string; queued_at: number; so_lan?: number } | null;
  max_attempts: number;
}

export const useQuyTrinh = () =>
  useQuery({
    queryKey: ["quy-trinh"],
    queryFn: ({ signal }) => get<{ workflows: QuyTrinh[]; active: string | null; hang_cho: unknown[]; ready: { editor: boolean; tts: boolean; stt: boolean } }>("/api/workflows", signal),
    refetchInterval: (q) => (q.state.data?.workflows.some((w) => w.run?.status === "running") ? 3_000 : 15_000),
  });

export const SUB_STYLE_MAC_DINH: SubStyle = { font: "Arial", size: 5.5, color: "#FFFFFF", outline_color: "#000000", outline: 2, box: false, box_color: "#000000", box_opacity: 0.6, bold: true, position: "bottom", margin: 6 };
export const AUTO_EDIT_MAC_DINH: AutoEdit = { trim_start: 0, trim_end: 0, logo: null, watermark: null, regions: [], format: "original", fit: "blur" };

/** Tuỳ chọn mặc định của quy trình mới theo loại (giống waKindOptions của giao diện cũ). */
export function tuyChonMoi(loai: "dub" | "original"): Options {
  const goc: Options = {
    mode: "dub",
    langs: ["vi"],
    gender: "Female",
    auto_gender: true,
    cut_outro: true,
    multi_voice: true,
    voices: null,
    voices_by: null,
    rate: 0,
    emotion: true,
    render: true,
    export_srt: true,
    burn_subs: true,
    sub_credit: null,
    split_over_min: null,
    split_part_min: 80,
    split_keep_original: false,
    srt_facebook: false,
    sub_style: null,
    genre: null,
    style_note: null,
    orig_volume: 0,
    duck: true,
    vi_keep: true,
    vi_default: null,
    src_lang: null,
    hard_subs: false,
    hard_sub_lang: null,
    cover: null,
    auto_edit: null,
    save_product: true,
    dang: null,
    rewrite_meta: false,
    ten_phim: false,
    hashtags: true,
    shorts: false,
    shorts_giay: 50,
    fb_ngan: false,
    fb_ngan_phut: 15,
    fb_binh_luan_bat: false,
    fb_binh_luan: ["Xem full ở YouTube nè các đồng đạo: {link}"],
    fb_binh_luan_cho: 15,
    cover_ai: false,
  };
  return loai === "original" ? { ...goc, mode: "original", rewrite_meta: true } : goc;
}
