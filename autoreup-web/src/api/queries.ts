// Các truy vấn dữ liệu (TanStack Query). Mỗi truy vấn tự làm mới theo nhịp riêng khi tab đang xem;
// structural sharing giữ nguyên đối tượng không đổi nên React chỉ vẽ lại phần dữ liệu đổi, không xoá trắng khung,
// và ô người dùng đang gõ (state cục bộ) không bị mất như kiểu "xoá rồi dựng lại cả khung" của giao diện cũ.
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { enc, get } from "@/lib/api";
import type { BanTin, BinhLuanFb, ChoXuLy, ChuanBiTruoc, ChuYPhanHoi, ClaudeCli, Csdl, DangNhapCookie, DangPhanHoi, DieuPhoi, GiongDoc, HangChoDang, HangDoiXuLy, HoatDong, KenhDaLuu, KetQuaChiTiet, KetQuaDong, KiemBaiDang, LanChay, LuotXem, NgonNguLongTieng, NguonLoiGoc, QuanTri, QuyTrinhNhe, SuKienLoi, TabKho, TacVuLuuKho, Tang, TangTongQuan, TenPhimKho, ThongBaoWindows, TrangKho, TrangThaiCookie, TrangThaiDich, TrangThaiSnapwc, TrinhDuyet } from "./types";

export const khoa = {
  quanTri: (n: number) => ["quan-tri", n] as const,
  tang: ["tang"] as const,
  dieuPhoi: ["dieu-phoi"] as const,
  chuY: ["chu-y"] as const,
  hoatDong: ["hoat-dong"] as const,
  ketQua: ["ket-qua"] as const,
  ketQuaChiTiet: (ma: string) => ["ket-qua", ma] as const,
  kho: (p: Record<string, unknown>) => ["kho", p] as const,
  dang: ["dang"] as const,
  kenh: ["kenh"] as const,
  lichSu: (tang: Tang, viec?: string) => ["lich-su", tang, viec ?? ""] as const,
  trinhDuyet: ["trinh-duyet"] as const,
  csdl: ["csdl"] as const,
  loi: ["loi"] as const,
  loiAi: ["loi-ai"] as const,
  quyTrinhNhe: ["quy-trinh-nhe"] as const,
  kiemBaiDang: ["kiem-bai-dang"] as const,
  luuGanDay: ["luu-gan-day"] as const,
  thongBao: ["thong-bao"] as const,
  banTin: ["ban-tin"] as const,
  luotXem: ["luot-xem"] as const,
  binhLuanFb: ["binh-luan-fb"] as const,
  hangChoDang: (viec: string) => ["hang-cho-dang", viec] as const,
  hangDoiXuLy: ["tang", "hang-doi-xu-ly"] as const, // nằm dưới "tang": thao tác nào làm mới "tang" thì làm mới luôn hàng đợi
  choXuLy: ["tang", "cho-xu-ly"] as const,
  chuanBiTruoc: ["tang", "chuan-bi"] as const,
  cookie: ["cookie"] as const,
  dangNhapCookie: ["cookie-dang-nhap"] as const,
  snapwc: ["snapwc"] as const,
  dichTrangThai: ["dich-trang-thai"] as const,
  claudeCli: ["claude-cli"] as const,
  loiGocNguon: ["loi-goc-nguon"] as const,
  tenPhim: ["ten-phim"] as const,
};

/** Cookie đăng nhập để tải video của từng nền tảng (số lượng, hạn; không có giá trị). Thanh bên cũng đọc để báo cookie hết hạn. */
export const useCookie = () =>
  useQuery({ queryKey: khoa.cookie, queryFn: ({ signal }) => get<TrangThaiCookie>("/api/cookies", signal), refetchInterval: 5 * 60_000 });

/** Cửa sổ đăng nhập lấy cookie: đang chờ người dùng đăng nhập thì hỏi 2 giây một lần. */
export const useDangNhapCookie = () =>
  useQuery({
    queryKey: khoa.dangNhapCookie,
    queryFn: ({ signal }) => get<DangNhapCookie>("/api/cookies/login", signal),
    refetchInterval: (q) => (q.state.data?.state === "waiting" ? 2_000 : 30_000),
  });

/** Danh sách giọng đọc theo mã ngôn ngữ (edge-tts cần mạng nên ít đổi: giữ 5 phút). Dùng ở Cài đặt và form tuỳ chọn quy trình. */
export const useGiongDoc = () =>
  useQuery({ queryKey: ["dub-voices"], queryFn: ({ signal }) => get<Record<string, GiongDoc[]>>("/api/dub/voices", signal), staleTime: 300_000 });

/** Ngôn ngữ lồng tiếng máy chủ hỗ trợ (`/api/dub/status`). */
export const useNgonNguLongTieng = () =>
  useQuery({ queryKey: ["dub-status"], queryFn: ({ signal }) => get<{ languages: NgonNguLongTieng[] }>("/api/dub/status", signal), staleTime: 300_000 });

export const useSnapwc = () =>
  useQuery({ queryKey: khoa.snapwc, queryFn: ({ signal }) => get<TrangThaiSnapwc>("/api/snapwc", signal), refetchInterval: 60_000 });

/** Danh sách quy trình bản nhẹ (mã, tên, loại, nguồn) cho ô chọn quy trình; chỉ hỏi khi `bat` (hộp thoại đang mở). */
export const useQuyTrinhNhe = (bat = true) =>
  useQuery({
    queryKey: khoa.quyTrinhNhe,
    enabled: bat,
    queryFn: async ({ signal }) => (await get<{ workflows: QuyTrinhNhe[] }>("/api/workflows/nhe", signal)).workflows,
    staleTime: 30_000,
  });

/** Tác vụ lưu vào Kho gần đây (tải tay, dán link, quét kênh, các phần của video nhiều phần): hỏi dày khi còn tác vụ đang chạy. */
export const useLuuGanDay = (soLuong = 30) =>
  useQuery({
    queryKey: [...khoa.luuGanDay, soLuong],
    queryFn: ({ signal }) => get<{ jobs: TacVuLuuKho[]; now: number }>(`/api/library/jobs?limit=${soLuong}`, signal),
    refetchInterval: (q) => (q.state.data?.jobs.some((j) => j.dang_chay) ? 2_500 : 20_000),
  });

/** Kết quả kiểm bài đã đăng THẬT trên nền tảng; đang kiểm thì hỏi dày để thấy kết quả ngay khi xong. */
export const useKiemBaiDang = (bat = true) =>
  useQuery({
    queryKey: khoa.kiemBaiDang,
    enabled: bat,
    queryFn: ({ signal }) => get<KiemBaiDang>("/api/kiem-bai-dang", signal),
    refetchInterval: (q) => (q.state.data?.dang_chay ? 3_000 : 60_000),
  });

/** Tên phim ở Kho (hộp «Tên phim»); server cũ chưa có thì lỗi 404 và nút không hiện. */
export const useTenPhim = () =>
  useQuery({
    queryKey: khoa.tenPhim,
    queryFn: ({ signal }) => get<TenPhimKho>("/api/ten-phim", signal),
    refetchInterval: (q) => (q.state.data?.luot?.dang_chay ? 3_000 : 60_000),
    retry: false,
  });

export const useQuanTri = (soNgay = 7) =>
  useQuery({ queryKey: khoa.quanTri(soNgay), queryFn: ({ signal }) => get<QuanTri>(`/api/quan-tri?so_ngay=${soNgay}`, signal), refetchInterval: 30_000 });

export const useTang = () =>
  useQuery({ queryKey: khoa.tang, queryFn: ({ signal }) => get<TangTongQuan[]>("/api/tang", signal), refetchInterval: 12_000 });

export const useDieuPhoi = () =>
  useQuery({ queryKey: khoa.dieuPhoi, queryFn: ({ signal }) => get<DieuPhoi>("/api/tang/dieu-phoi", signal), refetchInterval: 12_000 });

export const useChuY = () =>
  useQuery({ queryKey: khoa.chuY, queryFn: ({ signal }) => get<ChuYPhanHoi>("/api/attention", signal), refetchInterval: 15_000 });

export const useHoatDong = () =>
  useQuery({
    queryKey: khoa.hoatDong,
    queryFn: ({ signal }) => get<HoatDong>("/api/activity", signal),
    // có việc đang chạy thì hỏi dày hơn
    refetchInterval: (q) => {
      const d = q.state.data;
      const dangChay = !!d && (d.runs.some((r) => r.status === "running") || d.jobs.length > 0 || d.crawls.some((c) => c.status === "running" || c.status === "listing"));
      return dangChay ? 4_000 : 10_000;
    },
  });

export const useKetQua = () =>
  useQuery({ queryKey: khoa.ketQua, queryFn: ({ signal }) => get<KetQuaDong[]>("/api/tang/ket-qua", signal), refetchInterval: 15_000 });

export const useKetQuaChiTiet = (ma: string | null) =>
  useQuery({
    queryKey: khoa.ketQuaChiTiet(ma ?? ""),
    enabled: !!ma,
    queryFn: ({ signal }) => get<KetQuaChiTiet>(`/api/tang/ket-qua/${enc(ma!)}`, signal),
    refetchInterval: (q) => (q.state.data?.flow === "running" ? 3_000 : 20_000),
  });

export interface ThamSoKho {
  tab: TabKho;
  q?: string;
  platform?: string;
  channel?: string;
  status?: string;
  sort?: string;
  limit?: number;
  /** hiện cả mục đã dọn (xoá file, giữ link) ở tab Video gốc / Hoàn thành; số trên các tab tính cả chúng */
  cleaned?: boolean;
  /** mã một quy trình, hoặc "khac" = không thuộc quy trình nào (29/11/2026) */
  quyTrinh?: string;
}
export const useKho = (p: ThamSoKho) =>
  useQuery({
    queryKey: khoa.kho(p as unknown as Record<string, unknown>),
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) => {
      const s = new URLSearchParams();
      s.set("tab", p.tab);
      if (p.q) s.set("q", p.q);
      if (p.platform) s.set("platform", p.platform);
      if (p.channel) s.set("channel", p.channel);
      if (p.status) s.set("status", p.status);
      if (p.sort) s.set("sort", p.sort);
      if (p.cleaned) s.set("cleaned", "true");
      if (p.quyTrinh) s.set("quy_trinh", p.quyTrinh);
      s.set("limit", String(p.limit ?? 48));
      return get<TrangKho>(`/api/library?${s}`, signal);
    },
    refetchInterval: 30_000,
  });

export const useDang = () =>
  useQuery({
    queryKey: khoa.dang,
    queryFn: ({ signal }) => get<DangPhanHoi>("/api/dang", signal),
    refetchInterval: (q) => (Object.values(q.state.data?.nen_tang ?? {}).some((n) => n.dang_nhap?.state === "waiting") || (q.state.data?.viec ?? []).some((v) => v.trang_thai === "running") ? 2_000 : 10_000),
  });

export const useKenh = () =>
  useQuery({
    queryKey: khoa.kenh,
    queryFn: async ({ signal }) => (await get<{ profiles: KenhDaLuu[] }>("/api/profiles", signal)).profiles,
    staleTime: 60_000,
  });

export const useLichSu = (tang: Tang, viecId?: string, gioiHan = 30) =>
  useQuery({
    queryKey: khoa.lichSu(tang, viecId),
    queryFn: ({ signal }) => {
      const s = new URLSearchParams({ gioi_han: String(gioiHan) });
      if (viecId) s.set("viec_id", viecId);
      return get<LanChay[]>(`/api/tang/${tang}/lich-su?${s}`, signal);
    },
    refetchInterval: 15_000,
  });

export const useTrinhDuyet = () =>
  useQuery({ queryKey: khoa.trinhDuyet, queryFn: ({ signal }) => get<TrinhDuyet>("/api/browser", signal), refetchInterval: 15_000 });

/** Có màn hình Chrome để nhúng không (chỉ khi chạy Docker). Không đổi trong lúc server chạy nên không tự hỏi lại. */
export const useCoManHinh = () =>
  useQuery({ queryKey: khoa.trinhDuyet, queryFn: ({ signal }) => get<TrinhDuyet>("/api/browser", signal), staleTime: Infinity, select: (d) => !!d.screen }).data ?? false;

export const useCsdl = () => useQuery({ queryKey: khoa.csdl, queryFn: ({ signal }) => get<Csdl>("/api/csdl", signal), refetchInterval: 60_000 });

/** Thông báo của Windows khi "Cần chú ý" có mục mới: công tắc và lần báo gần nhất. */
export const useThongBao = () =>
  useQuery({ queryKey: khoa.thongBao, queryFn: ({ signal }) => get<ThongBaoWindows>("/api/thong-bao", signal), refetchInterval: 60_000, retry: false });

/** Bản tin buổi sáng gần nhất và cài đặt (giờ tạo, bật / tắt). */
export const useBanTin = () =>
  useQuery({ queryKey: khoa.banTin, queryFn: ({ signal }) => get<BanTin>("/api/ban-tin", signal), refetchInterval: 5 * 60_000, retry: false });

/** Lượt xem sau khi đăng theo quy trình; đang đo thì hỏi dày để thấy kết quả ngay khi xong. */
/** Bình luận link YouTube vào bài Facebook của bản rút gọn (28/11/2026): luồng nền 5 phút một lần. */
/** Hàng chờ đăng của một việc đăng thành phẩm (tầng Studio): chỉ hỏi khi khung đang mở. Server cũ chưa có route thì 404, không thử lại. */
export const useHangChoDang = (viecId: string, bat: boolean) =>
  useQuery({
    queryKey: khoa.hangChoDang(viecId),
    enabled: bat,
    queryFn: ({ signal }) => get<HangChoDang>(`/api/tang/studio/viec/${enc(viecId)}/hang-cho`, signal),
    refetchInterval: 30_000,
    retry: false,
  });

/** Hàng đợi xử lý video: lượt đang chạy + các lượt đang chờ (khối ở tab Xử lý video). Máy đang chạy / có lượt chờ thì hỏi dày để thấy tiến độ; server cũ chưa
 * có route thì 404, không thử lại. */
export const useHangDoiXuLy = () =>
  useQuery({
    queryKey: khoa.hangDoiXuLy,
    queryFn: ({ signal }) => get<HangDoiXuLy>("/api/tang/xu_ly/hang-doi", signal),
    refetchInterval: (q) => (q.state.data?.dang_chay.length || q.state.data?.cho.length ? 6_000 : 15_000),
    retry: false,
  });

/** Lớp chuẩn bị trước (dải ở cuối khối Hàng đợi xử lý). Server đọc cả Kho để biết phim nào kế tiếp nên hỏi thưa; server cũ thì 404, không thử lại. */
export const useChuanBiTruoc = () =>
  useQuery({
    queryKey: khoa.chuanBiTruoc,
    queryFn: ({ signal }) => get<ChuanBiTruoc>("/api/tang/xu_ly/chuan-bi", signal),
    refetchInterval: (q) => (q.state.data?.dang ? 10_000 : 30_000),
    retry: false,
  });

/** Mỗi video gốc thuộc quy trình nào, đứng thứ mấy, lượt tới lấy video nào (tab Video gốc của Kho). Server đọc cả Kho (~1 giây) nên chỉ hỏi khi đang xem. */
export const useChoXuLy = (bat: boolean) =>
  useQuery({
    queryKey: khoa.choXuLy,
    enabled: bat,
    queryFn: ({ signal }) => get<ChoXuLy>("/api/tang/xu_ly/cho-xu-ly", signal),
    refetchInterval: 30_000,
    retry: false,
  });

export const useBinhLuanFb = () =>
  useQuery({
    queryKey: khoa.binhLuanFb,
    queryFn: ({ signal }) => get<BinhLuanFb>("/api/binh-luan-fb", signal),
    refetchInterval: (q) => (q.state.data?.dang_chay ? 5_000 : 60_000),
    retry: false,
  });

export const useLuotXem = () =>
  useQuery({
    queryKey: khoa.luotXem,
    queryFn: ({ signal }) => get<LuotXem>("/api/luot-xem", signal),
    refetchInterval: (q) => (q.state.data?.dang_chay ? 5_000 : 5 * 60_000),
    retry: false,
  });

export const useNhatKyLoi = () =>
  useQuery({
    queryKey: khoa.loi,
    queryFn: async ({ signal }) => (await get<{ events: SuKienLoi[] }>("/api/errors", signal)).events,
    refetchInterval: 30_000,
  });

export const useLoiAiTomTat = () =>
  useQuery({
    queryKey: khoa.loiAi,
    queryFn: ({ signal }) => get<{ moi: number; theo_nguon: Record<string, number> }>("/api/ai-errors/summary", signal),
    refetchInterval: 20_000,
  });

/** Chuỗi AI dịch (trang Quản lý AI › Dịch & điều phối). */
export const useTrangThaiDich = () =>
  useQuery({ queryKey: khoa.dichTrangThai, queryFn: ({ signal }) => get<TrangThaiDich>("/api/translate/status", signal), refetchInterval: 15_000 });

/** Claude CLI: model, ngưỡng tự nghỉ, hạn mức gói đã dùng, lần gọi gần nhất. */
export const useClaudeCli = () =>
  useQuery({ queryKey: khoa.claudeCli, queryFn: ({ signal }) => get<ClaudeCli>("/api/translate/claude", signal), refetchInterval: 30_000 });

/** Nguồn lấy lời gốc (trang Quản lý AI › Lấy lời gốc). */
export const useNguonLoiGoc = () =>
  useQuery({ queryKey: khoa.loiGocNguon, queryFn: ({ signal }) => get<NguonLoiGoc>("/api/loi-goc/nguon", signal), refetchInterval: 60_000 });
