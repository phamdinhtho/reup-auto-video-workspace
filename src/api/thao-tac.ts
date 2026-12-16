// Các thao tác GHI lên AutoReup, gom một chỗ để mọi trang dùng chung một quy tắc an toàn:
// - việc ĐĂNG CÔNG KHAI (dang_thanh_pham) hỏi xác nhận kiểu nguy hiểm trước khi bật hoặc chạy;
// - làm lại một bước nói rõ bước nào bị xoá kết quả theo;
// - xong thì làm mới đúng các truy vấn liên quan và báo bằng toast.
import { useCallback } from "react";
import { createElement as h } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError, del, enc, get, post, put } from "@/lib/api";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { hienThiYt, LOAI_CONG_KHAI, NHAN_TANG } from "./viec";
import { cauDaLoaiBo } from "@/features/kho/kho-lib";
import { dungLuong, thoiLuong } from "@/lib/format";
import type { DangNhapCookie, HienThiYt, KetQuaAnhBiaMoi, KetQuaKhoiPhuc, KetQuaThemLink, KiemBaiDang, Tang, TrangThaiCookie, ViecLich } from "./types";

export interface ViecMoi {
  loai: string;
  ten: string;
  bat: boolean;
  che_do: "khoang" | "hang_ngay";
  moi_gio: number;
  luc: string;
  tham_so: Record<string, unknown>;
  khung_bat: boolean;
  khung_tu: string;
  khung_den: string;
}

const canhBaoDang = (thamSo: Record<string, unknown> | undefined) =>
  h(
    "div",
    { className: "space-y-2" },
    h("p", null, "Việc này ĐĂNG CÔNG KHAI thành phẩm lên các nơi đăng đã chọn (YouTube / Facebook / TikTok). Bài đã lên rất khó thu hồi."),
    hienThiYt(thamSo) === "rieng_tu" ? h("p", null, "Riêng YouTube đăng ở chế độ Riêng tư (chỉ chủ kênh xem được); Facebook và TikTok vẫn công khai.") : null,
    h("p", null, "Chỉ bật khi đã chạy thử và chắc chắn đúng kênh, đúng quy trình."),
  );

/** Công tắc của từng AI trong chuỗi dịch (`GET /api/translate/status` `chain[].id`); Meta AI / Grok / Qwen chỉ tắt phần DỊCH, vẫn nghe lời gốc được. */
const urlCongTacDich = (id: string) =>
  ({ claude: "/api/translate/claude", chatgpt: "/api/translate/chatgpt", webchat: "/api/translate/web", api: "/api/translate/api" })[id] ?? `/api/translate/web-khac/${enc(id)}`;
/** Hậu quả xoá mô hình nhận dạng giọng nói (Kho → Dọn dẹp → Nâng cao). */
const hauQuaMoHinh = (size: number) =>
  `Video không có phụ đề sẽ KHÔNG lồng tiếng được (kể cả quy trình theo lịch). Không nhận diện được ngôn ngữ, không tạo được phụ đề từ giọng nói. Muốn dùng lại phải tải về ~${dungLuong(size)} và cần mạng. Không khôi phục được.`;
const KHOA_DICH = ["dich-trang-thai", "claude-cli", "quan-tri", "ai-web"];
/** truy vấn bị ảnh hưởng khi một video trong Kho đổi chỗ (loại bỏ, khôi phục, nối, chia, xoá, dọn): danh sách các tab, số trên tab, Dọn dẹp, hàng chờ, giới hạn tồn */
const KHOA_KHO = ["kho", "kho-ht-cum", "kho-don-hoan-thanh", "kho-don-loai-bo", "kho-don", "tang", "ket-qua", "dieu-phoi", "quan-tri", "gioi-han-kho"];
/** thêm truy vấn của hộp chi tiết một video (mục, các bước, việc đăng) */
const KHOA_MUC = [...KHOA_KHO, "kho-muc", "kho-buoc", "dang"];

export function useThaoTac() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();

  const lamMoi = useCallback(
    (...keys: string[]) => {
      const ks = keys.length ? keys : ["tang", "dieu-phoi", "chu-y", "hoat-dong"];
      for (const k of ks) qc.invalidateQueries({ queryKey: [k] });
    },
    [qc],
  );

  const chay = useCallback(
    async <T,>(fn: () => Promise<T>, ok: string | ((r: T) => string), keys: string[] = []): Promise<T | undefined> => {
      try {
        const r = await fn();
        toast(typeof ok === "function" ? ok(r) : ok, "ok");
        lamMoi(...keys);
        return r;
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), "err");
        return undefined;
      }
    },
    [toast, lamMoi],
  );

  /** Bật / tắt một việc lịch. Bật việc đăng công khai phải gõ xác nhận. */
  const batTatViec = useCallback(
    async (v: ViecLich, bat: boolean) => {
      if (bat && LOAI_CONG_KHAI.has(v.loai)) {
        const ok = await confirm({ title: `Bật việc đăng công khai «${v.ten}»?`, body: canhBaoDang(v.tham_so), confirm: "Bật đăng tự động", danger: true, typeToConfirm: "ĐĂNG" });
        if (!ok) return;
      }
      return chay(() => put(`/api/tang/${v.tang}/viec/${enc(v.id)}`, { bat }), bat ? `Đã bật «${v.ten}»` : `Đã tắt «${v.ten}»`);
    },
    [chay, confirm],
  );

  const chayViecNgay = useCallback(
    async (v: ViecLich) => {
      if (LOAI_CONG_KHAI.has(v.loai)) {
        const ok = await confirm({ title: `Chạy ngay «${v.ten}»?`, body: canhBaoDang(v.tham_so), confirm: "Chạy và đăng", danger: true });
        if (!ok) return;
      }
      return chay(() => post(`/api/tang/${v.tang}/viec/${enc(v.id)}/chay`), `Đã xếp «${v.ten}» chạy ngay`);
    },
    [chay, confirm],
  );

  const boKhoiHangCho = useCallback(
    (v: ViecLich) => chay(() => del(`/api/tang/${v.tang}/viec/${enc(v.id)}/cho`), `Đã bỏ «${v.ten}» khỏi hàng đợi`),
    [chay],
  );

  const xoaViec = useCallback(
    async (v: ViecLich) => {
      const ok = await confirm({
        title: `Xoá việc «${v.ten}»?`,
        body: `Việc lịch của tầng ${NHAN_TANG[v.tang]} sẽ bị xoá cùng lịch sử chạy. Video, Kho và quy trình không bị đụng tới.`,
        confirm: "Xoá việc",
        danger: true,
      });
      if (!ok) return;
      return chay(() => del(`/api/tang/${v.tang}/viec/${enc(v.id)}`), `Đã xoá «${v.ten}»`);
    },
    [chay, confirm],
  );

  /** Tạo việc mới. Việc đăng công khai mà bật ngay thì phải xác nhận. */
  const taoViec = useCallback(
    async (tang: Tang, body: ViecMoi, { hoi = true }: { hoi?: boolean } = {}) => {
      if (hoi && body.bat && LOAI_CONG_KHAI.has(body.loai)) {
        const ok = await confirm({ title: `Tạo và BẬT ngay «${body.ten}»?`, body: canhBaoDang(body.tham_so), confirm: "Tạo và bật", danger: true, typeToConfirm: "ĐĂNG" });
        if (!ok) return;
      }
      return chay(() => post<ViecLich>(`/api/tang/${tang}/viec`, body), `Đã tạo «${body.ten}»${body.bat ? " (đang bật)" : " (đang tắt)"}`);
    },
    [chay, confirm],
  );

  const suaViec = useCallback(
    async (v: ViecLich, body: Partial<ViecMoi>) => {
      if (body.bat && !v.bat && LOAI_CONG_KHAI.has(v.loai)) {
        const ok = await confirm({ title: `Bật việc đăng công khai «${v.ten}»?`, body: canhBaoDang(body.tham_so ?? v.tham_so), confirm: "Lưu và bật", danger: true, typeToConfirm: "ĐĂNG" });
        if (!ok) return;
      }
      return chay(() => put<ViecLich>(`/api/tang/${v.tang}/viec/${enc(v.id)}`, body), `Đã lưu «${body.ten ?? v.ten}»`);
    },
    [chay, confirm],
  );

  /** Lưu NGAY vài tuỳ chọn của quy trình từ dòng quy trình (công tắc đăng ngoài hộp Sửa, 29/11/2026): gửi nguyên `options` đã gộp như hộp Sửa (`dang` luôn null). */
  const suaTuyChonQuyTrinh = useCallback(
    (id: string, options: object, ok: string) =>
      chay(() => put(`/api/workflows/${enc(id)}`, { options: { ...options, dang: null } }), ok, ["quy-trinh", "dieu-phoi", "chu-y"]),
    [chay],
  );

  /** Chạy ngay một quy trình (máy bận thì server xếp vào hàng đợi). */
  const chayQuyTrinh = useCallback(
    (id: string, ten: string) =>
      chay(
        () => post<{ status?: string; vi_tri?: number }>(`/api/workflows/${enc(id)}/run`),
        (r) => (r?.status === "queued" ? `Máy đang chạy quy trình khác: «${ten}» đã vào hàng đợi (vị trí ${r.vi_tri ?? "?"})` : `Đã bắt đầu chạy «${ten}»`),
      ),
    [chay],
  );

  /** Làm lại một bước của video: bước sau phụ thuộc nó bị xoá kết quả theo. */
  const lamLaiBuoc = useCallback(
    async (ma: string, key: string, nhan: string, keoTheo: boolean) => {
      const ok = await confirm({
        title: `Làm lại bước «${nhan}»?`,
        body: keoTheo
          ? "Kết quả của bước này VÀ các bước đứng sau phụ thuộc vào nó sẽ bị xoá; lần chạy kế tiếp của quy trình làm lại từ đây. Lời gốc và video gốc không bị xoá."
          : "Chỉ bước này được làm lại tại chỗ, các bước khác giữ nguyên.",
        confirm: "Làm lại",
        danger: keoTheo,
      });
      if (!ok) return;
      return chay(() => post(`/api/library/${enc(ma)}/stages/${enc(key)}/rerun`), `Đã đặt làm lại «${nhan}»`, ["ket-qua", "chu-y", "dieu-phoi"]);
    },
    [chay, confirm],
  );

  /** Làm lại cùng một bước (làm tại chỗ được, ví dụ ảnh bìa) cho cả nhóm thành phẩm kẹt cùng nguyên nhân. */
  const lamLaiNhom = useCallback(
    async (nguon: string[], buoc: string, nhanBuoc: string) => {
      const ok = await confirm({ title: `Làm lại «${nhanBuoc}» cho ${nguon.length} video?`, body: "Bước này làm lại tại chỗ, không dựng lại video.", confirm: `Làm lại cả ${nguon.length}` });
      if (!ok) return;
      let loi = 0;
      for (const ma of nguon) {
        try {
          await post(`/api/library/${enc(ma)}/stages/${enc(buoc)}/rerun`);
        } catch {
          loi++;
        }
      }
      toast(loi ? `Đặt làm lại xong, ${loi}/${nguon.length} video lỗi` : `Đã đặt làm lại ${nguon.length} video`, loi ? "warn" : "ok");
      lamMoi("chu-y", "ket-qua", "dieu-phoi");
    },
    [confirm, toast, lamMoi],
  );

  /** Duyệt tay: bỏ qua lý do về BƯỚC để thành phẩm vào hàng chờ đăng (việc đăng tự động có thể đăng nó công khai). */
  const duyetTay = useCallback(
    async (ma: string, bat: boolean, ghiChu = "Duyệt từ autoreup-web") => {
      if (bat) {
        const ok = await confirm({
          title: "Duyệt tay thành phẩm này?",
          body: "Thành phẩm sẽ vào hàng chờ Studio dù còn bước chưa xong. Nếu có việc đăng tự động đang bật cho quy trình này, nó có thể được ĐĂNG CÔNG KHAI ở lần chạy kế tiếp.",
          confirm: "Duyệt tay",
          danger: true,
        });
        if (!ok) return;
      }
      return chay(() => put(`/api/tang/ket-qua/${enc(ma)}/duyet`, { bat, ghi_chu: ghiChu }), bat ? "Đã duyệt thủ công vào hàng chờ Studio" : "Đã bỏ duyệt thủ công", ["ket-qua", "dieu-phoi"]);
    },
    [chay, confirm],
  );

  const saoLuuCsdl = useCallback(() => chay(() => post("/api/csdl/sao-luu"), "Đã sao lưu cơ sở dữ liệu", ["csdl", "quan-tri"]), [chay]);

  /** Kiểm ngay bài đã đăng THẬT trên YouTube / TikTok / Facebook (luồng nền, chỉ xem, không đăng hay dọn gì): mọi video Hoàn thành, hoặc chỉ video `ma` (mã video gốc). */
  const kiemBaiDang = useCallback(
    (ma?: string) =>
      chay(
        () => post<Partial<KiemBaiDang>>("/api/kiem-bai-dang", ma ? { item_ids: [ma] } : undefined),
        (r) =>
          !ma
            ? "Đang kiểm bài trên các nền tảng, xong sẽ hiện ở từng thẻ"
            : r.cho?.includes(ma)
              ? "Đã xếp hàng: kiểm video này ngay sau lượt đang chạy"
              : "Đang kiểm bài của video này trên các nền tảng, xong sẽ hiện ở thẻ",
        ["kiem-bai-dang"],
      ),
    [chay],
  );

  // ---------------------------------------------------------------- Kho video (16/12/2026: gom từ pages/Kho.tsx, trước đó gọi post/del rải rác trong trang)
  /** Loại bỏ video gốc: xoá file, GIỮ link để lịch không tải lại. Trả true khi server nhận (để trang bỏ chọn). */
  const loaiBoVideo = useCallback(
    async (ids: string[]) => {
      const ok = await confirm({
        title: `Loại bỏ ${ids.length} video gốc?`,
        body: "Xoá file video và dữ liệu đã xử lý, GIỮ link để lịch lấy video không tải lại. Video đang xử lý, đã có thành phẩm thì server bỏ qua. Khôi phục được ở tab Loại bỏ (tải lại từ link).",
        confirm: "Loại bỏ",
        danger: true,
      });
      if (!ok) return false;
      return (await chay(() => post<{ con_lai?: { count: number; bytes: number } }>("/api/library/exclude", { item_ids: ids }), cauDaLoaiBo, KHOA_KHO)) !== undefined;
    },
    [chay, confirm],
  );
  /** Khôi phục video đã loại bỏ: xoá hồ sơ giữ chỗ, lần quét / lưu link sau tải lại từ link. */
  const khoiPhucLoaiBo = useCallback(
    async (ids: string[], trung = 0) => {
      const ok = await confirm({
        title: `Khôi phục ${ids.length} video?`,
        body: h(
          "div",
          { className: "space-y-2" },
          h("p", null, "Xoá hồ sơ giữ chỗ để lịch / lưu link lưu lại được. Video không về ngay: lần quét kênh hoặc lần lưu link sau mới tải lại từ link."),
          trung
            ? h("p", { className: "text-warn" }, `${trung} phần là bản TRÙNG nội dung do máy tự bỏ: khôi phục thì lần quét sau lại bỏ. Muốn lấy đúng phần đó, dán link có ?p=N vào «Thêm bằng link».`)
            : null,
        ),
        confirm: "Khôi phục",
      });
      if (!ok) return false;
      return (await chay(() => post("/api/library/restore-excluded", { item_ids: ids }), `Đã khôi phục ${ids.length} video`, KHOA_KHO)) !== undefined;
    },
    [chay, confirm],
  );
  /** Nối các video theo đúng thứ tự trong `ids` thành một video mới (nhóm AutoReup / Đã xử lý). */
  const noiVideo = useCallback(
    async (ids: string[]) => (await chay(() => post("/api/library/join", { item_ids: ids }), `Đang nối ${ids.length} video, kết quả sẽ có trong nhóm AutoReup`, KHOA_KHO)) !== undefined,
    [chay],
  );
  /** Chia mỗi video thành `n` phần bằng nhau (2–20); video gốc giữ nguyên. */
  const chiaVideo = useCallback(
    async (ids: string[], n: number) => {
      if (!(n >= 2 && n <= 20)) {
        toast("Số phần phải từ 2 đến 20", "err");
        return false;
      }
      const loi: string[] = [];
      for (const id of ids) await post("/api/library/split", { item_id: id, parts: n }).catch((e: Error) => loi.push(e.message));
      lamMoi(...KHOA_KHO);
      if (loi.length) toast(`${ids.length - loi.length}/${ids.length} video đang chia. ${loi[0]}`, "err");
      else toast(`Đang chia ${ids.length} video thành ${n} phần, kết quả sẽ có trong nhóm AutoReup`, "ok");
      return loi.length < ids.length;
    },
    [lamMoi, toast],
  );
  /** Xoá thành phẩm (file + ảnh bìa); video gốc và bài đã đăng giữ nguyên. Phải gõ XOÁ. */
  const xoaThanhPham = useCallback(
    async (ids: string[]) => {
      const ok = await confirm({
        title: `Xoá ${ids.length} thành phẩm?`,
        body: "Xoá file thành phẩm và ảnh bìa; video gốc giữ nguyên. Bài đã đăng trên nền tảng KHÔNG bị xoá theo. Thành phẩm đang chờ / đang đăng thì server từ chối.",
        confirm: "Xoá thành phẩm",
        danger: true,
        typeToConfirm: "XOÁ",
      });
      if (!ok) return false;
      const loi: string[] = [];
      for (const id of ids) await del(`/api/library/${enc(id)}`).catch((e: Error) => loi.push(e.message));
      lamMoi(...KHOA_KHO);
      if (loi.length) toast(`${ids.length - loi.length}/${ids.length} đã xoá. ${loi[0]}`, "err");
      else toast("Đã xoá thành phẩm", "ok");
      return true;
    },
    [confirm, lamMoi, toast],
  );
  /**
   * Dọn video đã đăng đủ THEO CỤM (mã video gốc, server xoá luôn mọi thành phẩm), giữ link. Server chỉ dọn cụm lần kiểm bài gần nhất đã thấy đủ bài
   * (14/12/2026), phần giữ nguyên trả ở `chua_dang_du`. Gửi theo lô 400 mã.
   */
  const donHoanThanh = useCallback(
    async (cho: { id: string; size: number; products: number }[]) => {
      if (!cho.length) return false;
      const bytes = cho.reduce((n, c) => n + (c.size || 0), 0);
      const soTp = cho.reduce((n, c) => n + (c.products || 0), 0);
      const ok = await confirm({
        title: cho.length === 1 ? "Dọn video này?" : `Dọn ${cho.length} video?`,
        body: `Xoá file ${cho.length === 1 ? "video gốc" : `${cho.length} video gốc`} và ${soTp} thành phẩm, lấy lại khoảng ${dungLuong(bytes)}. Giữ link để quét kênh không tải lại. Không khôi phục được.`,
        confirm: "Dọn",
        danger: true,
      });
      if (!ok) return false;
      try {
        let n = 0;
        let giai = 0;
        const giu: { title: string; ly_do: string }[] = [];
        for (let i = 0; i < cho.length; i += 400) {
          const r = await post<{ cleaned: number; freed: number; chua_dang_du?: { title: string; ly_do: string }[] }>("/api/library/cleanup-completed", { item_ids: cho.slice(i, i + 400).map((c) => c.id) });
          n += r.cleaned || 0;
          giai += r.freed || 0;
          giu.push(...(r.chua_dang_du ?? []));
        }
        if (n || !giu.length) toast(`Đã dọn ${n} video (kèm thành phẩm), lấy lại ${dungLuong(giai)}`, "ok");
        if (giu.length) toast(`Giữ nguyên ${giu.length} video chưa thấy đủ bài đăng. ${giu[0].title}: ${giu[0].ly_do}`, "err");
        return true;
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), "err");
        return false;
      } finally {
        lamMoi(...KHOA_KHO);
      }
    },
    [confirm, lamMoi, toast],
  );

  // ---------------------------------------------------------------- hộp chi tiết một video của Kho (16/12/2026: gom từ features/kho/ChiTietKho.tsx)
  /** Ngôn ngữ / thông số tự khai của một video (`PUT /api/library/{id}/params`). */
  const luuThongSoVideo = useCallback(
    (id: string, patch: Record<string, unknown>) => chay(() => put(`/api/library/${enc(id)}/params`, patch), "Đã lưu thông số của video", KHOA_MUC),
    [chay],
  );
  /** Xoá MỘT mục Kho (video gốc hoặc thành phẩm), hỏi xác nhận nói rõ thứ bị xoá. Trả true khi đã xoá. */
  const xoaMucKho = useCallback(
    async (id: string, o: { thanhPham: boolean; size?: number; haiFile?: boolean; daGui?: boolean }) => {
      const what = o.size ? `File (${dungLuong(o.size)}${o.haiFile ? ", gồm cả file hình và file tiếng" : ""})` : "File";
      const ok = await confirm({
        title: o.thanhPham ? "Xoá thành phẩm?" : "Xoá video khỏi Kho?",
        body: o.thanhPham
          ? `${what} và ảnh bìa của thành phẩm sẽ bị xoá, không khôi phục được. Video gốc giữ nguyên.${o.daGui ? " Bài đã gửi hoặc đăng lên nền tảng (nếu có) không bị xoá theo, chỉ mất bản trong Kho." : ""}`
          : `${what} trong thư mục Kho sẽ bị xoá, không khôi phục được.`,
        confirm: o.thanhPham ? "Xoá thành phẩm" : "Xoá video",
        danger: true,
      });
      if (!ok) return false;
      return (await chay(() => del(`/api/library/${enc(id)}`), o.thanhPham ? "Đã xoá thành phẩm" : "Đã xoá khỏi Kho", KHOA_MUC)) !== undefined;
    },
    [chay, confirm],
  );
  /** Chia video dài thành các phần ~80 phút (chép luồng): hỏi server kế hoạch chia trước, rồi xác nhận số phần. */
  const chiaVideoDai = useCallback(
    async (id: string) => {
      let kh: { phan: number; thoi_luong: number; moi_phan_phut: number; file_cut?: string };
      try {
        kh = await get(`/api/library/${enc(id)}/split-long?over_min=10&part_min=80`);
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), "err");
        return false;
      }
      if (kh.file_cut) {
        toast(kh.file_cut, "err");                               // file trong Kho ngắn hơn hẳn video: file cụt, chia vô nghĩa
        return false;
      }
      if (kh.phan < 2) {
        toast("Video chưa đủ dài để chia thành các phần ~80 phút", "info");
        return false;
      }
      const ok = await confirm({
        title: "Chia video dài?",
        body: `Chia (${thoiLuong(kh.thoi_luong)}) thành ${kh.phan} phần, mỗi phần khoảng ${Math.round(kh.moi_phan_phut)} phút? Cắt bằng chép luồng (không mã hoá lại), mỗi phần là một video gốc riêng trong Kho để xử lý từng phần. Chia xong, file video gốc được gỡ để đỡ tốn dung lượng nhưng link vẫn giữ (quét kênh không tải lại).`,
        confirm: `Chia ${kh.phan} phần`,
      });
      if (!ok) return false;
      toast("Đang chia video, video dài có thể mất vài phút...", "info");
      return (await chay(() => post(`/api/library/${enc(id)}/split-long`, { over_min: 10, part_min: 80, keep_original: false }), "Đã chia video", KHOA_MUC)) !== undefined;
    },
    [chay, confirm, toast],
  );
  /** Chuyển một mục sang / khỏi Hoàn thành. */
  const datHoanThanh = useCallback(
    (id: string, on: boolean) =>
      chay(() => post(`/api/library/${enc(id)}/${on ? "complete" : "uncomplete"}`), on ? "Đã chuyển sang Hoàn thành" : "Đã chuyển lại khỏi Hoàn thành", KHOA_MUC),
    [chay],
  );
  /** Ghi nhận bài đã lên một nền tảng (bộ đăng báo lỗi mà bài thật ra đã lên) hoặc thêm link cho bài đã đăng chưa có link. Hộp nhập link do trang tự hỏi. */
  const ghiDaLen = useCallback(
    (id: string, nenTang: string, link: string, ten: string, themLink: boolean) =>
      chay(() => post(`/api/library/${enc(id)}/dang/da-dang`, { nen_tang: nenTang, link }), themLink ? `Đã lưu link bài ${ten}` : `Đã ghi nhận video đã lên ${ten}`, KHOA_MUC),
    [chay],
  );

  /** Ghi rồi làm mới `keys`, KHÔNG toast: lỗi ném ra để nơi gọi tự hiện ngay trong hộp (ảnh bìa, quét series hiện kết quả tại chỗ). */
  const ghiRoiLamMoi = useCallback(
    async <T,>(fn: () => Promise<T>, keys: string[]): Promise<T> => {
      try {
        return await fn();
      } finally {
        lamMoi(...keys);
      }
    },
    [lamMoi],
  );

  // ---------------------------------------------------------------- ảnh bìa tiếng Việt (features/kho/AnhBiaViet.tsx)
  /** AI làm mới ảnh bìa (`kieu` "nhan_vat" = ghép nhân vật cắt từ video). Mất 20 đến 80 giây; kết quả và lỗi hiện trong hộp. */
  const taoAnhBiaMoi = useCallback(
    (id: string, kieu?: "nhan_vat") => ghiRoiLamMoi(() => post<KetQuaAnhBiaMoi>(`/api/library/${enc(id)}/thumb/new`, kieu ? { kieu } : {}), ["kho", "kho-muc"]),
    [ghiRoiLamMoi],
  );
  /** Gemini còn lượt chưa trả ảnh: mở lại cuộc trò chuyện để lấy. */
  const layAnhBiaGemini = useCallback(
    (id: string) => ghiRoiLamMoi(() => post<{ found?: boolean; note?: string }>(`/api/library/${enc(id)}/thumb/check`), ["kho", "kho-muc"]),
    [ghiRoiLamMoi],
  );
  /** Xoá bản tiếng Việt của ảnh bìa (ảnh gốc giữ nguyên). */
  const xoaAnhBiaViet = useCallback((id: string) => ghiRoiLamMoi(() => del(`/api/library/${enc(id)}/thumb/vi`), ["kho", "kho-muc"]), [ghiRoiLamMoi]);

  // ---------------------------------------------------------------- gán video vào quy trình (features/kho/ChonQuyTrinh.tsx)
  /** Chuyển video gốc vào quy trình `wfId`. Video đã có quy trình thì server trả 409 `conflict`: hỏi lại rồi gửi `force`. Trả true khi xong. */
  const chuyenVaoQuyTrinh = useCallback(
    async (id: string, wfId: string): Promise<boolean> => {
      const gui = (force: boolean) => post<{ changed?: boolean; message?: string; workflow?: { name?: string } }>(`/api/library/${enc(id)}/workflow`, { workflow_id: wfId, force });
      const bao = (d: { changed?: boolean; message?: string; workflow?: { name?: string } }) => {
        const ten = d.workflow?.name ? `«${d.workflow.name}»` : "quy trình";
        return d.changed ? `Đã chuyển video vào ${ten}; quy trình sẽ lấy nó ở lần chạy tới` : d.message || `Video đã thuộc ${ten}`;
      };
      try {
        const d = await gui(false);
        toast(bao(d), "ok");
      } catch (e) {
        const body = e instanceof ApiError ? (e.body as { conflict?: boolean; detail?: string; workflow?: { name?: string } } | undefined) : undefined;
        if (!(e instanceof ApiError && e.status === 409 && body?.conflict)) {
          toast(e instanceof Error ? e.message : String(e), "err");
          return false;
        }
        const ten = body.workflow?.name ? `«${body.workflow.name}»` : "quy trình này";
        if (!(await confirm({ title: "Video đã có quy trình", body: `${body.detail ?? e.message} Vẫn chuyển video vào ${ten}?`, confirm: "Vẫn chuyển", danger: true }))) return false;
        if ((await chay(() => gui(true), bao, ["kho", "kho-quy-trinh"])) === undefined) return false;
      }
      lamMoi("kho", "kho-quy-trinh");
      return true;
    },
    [chay, confirm, lamMoi, toast],
  );
  /** Gỡ video khỏi quy trình đã gán tay: trở lại chọn theo nguồn của các quy trình. */
  const goKhoiQuyTrinh = useCallback(
    async (id: string) =>
      (await chay(() => del(`/api/library/${enc(id)}/workflow`), "Đã gỡ video khỏi quy trình; video được chọn theo nguồn của các quy trình như trước", ["kho", "kho-quy-trinh"])) !== undefined,
    [chay],
  );

  // ---------------------------------------------------------------- danh sách phát / series (pages/kho/DanhSachPhat.tsx)
  const doiTenSeries = useCallback(
    async (id: string, ten: string) => {
      if (!ten.trim()) {
        toast("Tên series không được để trống.", "err");
        return false;
      }
      return (await chay(() => api(`/api/series/${enc(id)}`, { method: "PATCH", json: { ten: ten.trim() } }), "Đã đổi tên series. Các phần viết sau sẽ dùng tên mới.", ["series"])) !== undefined;
    },
    [chay, toast],
  );
  /** Xoá series: chỉ xoá danh sách phần và tên series, video trong Kho giữ nguyên. */
  const xoaSeries = useCallback(
    async (s: { id: string; ten: string; soPhan: number }) => {
      const ok = await confirm({
        title: "Xoá series?",
        body: `Xoá series "${s.ten}" (${s.soPhan} phần)? SẼ XOÁ: danh sách phần và tên series trong AutoReup. GIỮ NGUYÊN: các video trong Kho và tên mới đã ghi cho từng video. Phần kế tiếp của truyện này sẽ mở một series mới.`,
        confirm: "Xoá series",
        danger: true,
      });
      if (!ok) return false;
      return (await chay(() => del(`/api/series/${enc(s.id)}`), "Đã xoá series", ["series"])) !== undefined;
    },
    [chay, confirm],
  );
  /** Quét Kho ghi video có số phần vào series. Trả số liệu cho trang hiện tại chỗ; lỗi thì toast và trả undefined. */
  const quetSeries = useCallback(async () => {
    try {
      return await ghiRoiLamMoi(
        () => post<{ quet: number; co_so_phan: number; da_ghi: number; series_moi: number; phan_moi: number; chua_viet_ten?: number; loi?: number }>("/api/series/quet"),
        ["series"],
      );
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
      return undefined;
    }
  }, [ghiRoiLamMoi, toast]);

  // ---------------------------------------------------------------- Kho → Dọn dẹp (pages/kho/DonDep.tsx)
  /**
   * Nút «Dọn» chính: mỗi nhóm một endpoint (video đăng đủ → cleanup-completed, server vẫn kiểm lại bài đăng; video đã loại bỏ → cleanup-excluded; file gốc của
   * video đã đăng → cleanup unposted=false), theo lô 400 mã. Nhóm lỗi thì vẫn dọn nhóm sau. Trả true khi đã gửi (để trang chọn lại từ đầu).
   */
  const donMotLan = useCallback(
    async (nhom: { ma: "du" | "loai" | "goc"; ten: string; moTa: string; ds: { id: string; size?: number }[] }[]) => {
      if (!nhom.length) return false;
      const byte = nhom.reduce((n, x) => n + x.ds.reduce((m, c) => m + (c.size || 0), 0), 0);
      const ok = await confirm({
        title: `Dọn ${dungLuong(byte)}?`,
        body: h(
          "div",
          null,
          h("ul", { className: "list-disc space-y-0.5 pl-4" }, ...nhom.map((n) => h("li", { key: n.ma }, `${n.ten}: ${n.ds.length} video. ${n.moTa}`))),
          h("p", { className: "mt-2" }, "Không khôi phục được."),
        ),
        confirm: "Dọn",
        danger: true,
      });
      if (!ok) return false;
      let freed = 0;
      const giu: string[] = [];
      for (const n of nhom) {
        try {
          for (let i = 0; i < n.ds.length; i += 400) {
            const item_ids = n.ds.slice(i, i + 400).map((m) => m.id);
            if (n.ma === "du") {
              const r = await post<{ freed: number; chua_dang_du?: { title: string; ly_do: string }[] }>("/api/library/cleanup-completed", { item_ids });
              freed += r.freed || 0;
              giu.push(...(r.chua_dang_du ?? []).map((x) => `${x.title}: ${x.ly_do}`));
            } else if (n.ma === "loai") freed += (await post<{ freed: number }>("/api/library/cleanup-excluded", { item_ids })).freed || 0;
            else freed += (await post<{ freed: number }>("/api/library/cleanup", { item_ids, unposted: false })).freed || 0;
          }
        } catch (e) {
          giu.push(`${n.ten}: ${e instanceof Error ? e.message : String(e)}`);
        }
      }
      toast(`Đã dọn, lấy lại ${dungLuong(freed)}`, "ok");
      if (giu.length) toast(`Chưa dọn được ${giu.length} mục. ${giu[0]}`, "err");
      lamMoi(...KHOA_KHO, "du-lieu-tao");
      return true;
    },
    [confirm, lamMoi, toast],
  );
  /** «Nâng cao»: dọn file gốc của video CHƯA đăng (thành phẩm giữ nguyên). */
  const donFileGocChuaDang = useCallback(
    async (ds: { id: string; size: number }[]) => {
      if (!ds.length) return false;
      const ok = await confirm({
        title: "Dọn file gốc?",
        body:
          `Dọn file gốc của ${ds.length} video, lấy lại khoảng ${dungLuong(ds.reduce((n, c) => n + c.size, 0))}? ` +
          "Các video này CHƯA đăng. " +
          "Thành phẩm không bị đụng tới. Hồ sơ video vẫn giữ nên quét kênh sau không tải lại; muốn xử lý lại video nào thì phải xoá mục đó rồi lưu lại từ link. Không khôi phục được file gốc.",
        confirm: "Dọn file gốc",
        danger: true,
      });
      if (!ok) return false;
      return (
        (await chay(
          () => post<{ archived: number; freed: number; skipped: unknown[] }>("/api/library/cleanup", { item_ids: ds.map((c) => c.id), unposted: true }),
          (d) => `Đã dọn ${d.archived} video, lấy lại ${dungLuong(d.freed)}${d.skipped?.length ? ` (${d.skipped.length} video không còn đủ điều kiện nên giữ nguyên)` : ""}`,
          ["kho-don", "kho", "quan-tri"],
        )) !== undefined
      );
    },
    [chay, confirm],
  );
  /** Xoá file lạ người dùng đã CHỌN (server dò lại từng file lúc xoá). Liệt kê đủ tên file trong hộp xác nhận: có thể là thành phẩm chưa đăng. */
  const xoaFileSot = useCallback(
    async (ds: { tep: string; giai_phong: number }[]) => {
      if (!ds.length) return false;
      const ok = await confirm({
        title: `Xoá ${ds.length} file sót?`,
        body: h(
          "div",
          null,
          h(
            "p",
            null,
            `Lấy lại khoảng ${dungLuong(ds.reduce((n, t) => n + t.giai_phong, 0))}. Không khôi phục được. Các file này có thể là thành phẩm CHƯA ĐĂNG: chỉ xoá file bạn chắc đã đăng hoặc không cần nữa.`,
          ),
          h("ul", { className: "mt-2 max-h-48 list-disc space-y-0.5 overflow-y-auto pl-4 text-[12px] text-muted" }, ...ds.map((t) => h("li", { key: t.tep, className: "break-words" }, t.tep))),
        ),
        confirm: "Xoá file",
        danger: true,
      });
      if (!ok) return false;
      try {
        const r = await post<{ xoa: number; giai_phong: number; bo_qua: { tep: string; ly_do: string }[] }>("/api/library/file-sot/xoa", { tep: ds.map((t) => t.tep) });
        toast(`Đã xoá ${r.xoa} file, lấy lại ${dungLuong(r.giai_phong)}`, "ok");
        if (r.bo_qua.length) toast(`${r.bo_qua.length} file chưa xoá. ${r.bo_qua[0].ly_do}`, "err");
        return true;
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), "err");
        return false;
      } finally {
        lamMoi("kho-file-sot", "quan-tri");
      }
    },
    [confirm, lamMoi, toast],
  );
  /** Xoá một mục dữ liệu AutoReup tự tạo (`/api/data/items`); mô hình nhận dạng giọng nói phải gõ đúng tên. */
  const xoaDuLieuTao = useCallback(
    async (e: { group: string; id: string; label: string; status?: string; size: number }) => {
      const ok =
        e.group === "model"
          ? await confirm({ title: `Xoá mô hình nhận dạng giọng nói (${dungLuong(e.size)})?`, body: hauQuaMoHinh(e.size), confirm: "Xoá mô hình", danger: true, typeToConfirm: e.label || e.id })
          : await confirm({ title: "Xoá dữ liệu?", body: `Xoá "${e.label || e.id}" (${dungLuong(e.size)})? Không khôi phục được.`, confirm: e.status === "queued" || e.status === "running" ? "Dừng & xoá" : "Xoá", danger: true });
      if (!ok) return false;
      try {
        await del(`/api/data/items/${enc(e.group)}/${enc(e.id)}`);
        toast("Đã xoá", "ok");
        return true;
      } catch (err) {
        toast(err instanceof Error ? err.message : "Không xoá được, thử lại sau", "err");
        return false;
      } finally {
        lamMoi("du-lieu-tao");
      }
    },
    [confirm, lamMoi, toast],
  );
  /** Xoá hàng loạt file AutoReup tự tạo (`tatCa`: cả mô hình nhận dạng giọng nói và logo). Xoá cả bản dựng của video CHƯA đăng nên chỉ ở «Nâng cao». */
  const xoaHetDuLieuTao = useCallback(
    async (tatCa: boolean, u: { jobs: number; uploads: number; tmp: number; models: number; entries: { group: string; id: string; label: string }[] }) => {
      const moHinh = u.entries.filter((x) => x.group === "model");
      const ok =
        tatCa && u.models
          ? await confirm({
              title: "Xoá TOÀN BỘ dữ liệu, gồm cả mô hình nhận dạng giọng nói?",
              body: `Xoá file đã tạo, mô hình nhận dạng giọng nói (${dungLuong(u.models)}) và logo. ${hauQuaMoHinh(u.models)}`,
              confirm: "Xoá tất cả",
              danger: true,
              typeToConfirm: moHinh.length === 1 ? moHinh[0].label || moHinh[0].id : "XOÁ TẤT CẢ",
            })
          : await confirm({
              title: "Xoá dữ liệu?",
              body: tatCa
                ? "Xoá TOÀN BỘ dữ liệu (file đã tạo, logo)? Không khôi phục được."
                : `Xoá toàn bộ file đã tạo (${dungLuong(u.jobs + u.uploads + u.tmp)}: mp3, phụ đề, video lồng tiếng, file tải lên, file tạm), kể cả bản dựng của video CHƯA đăng? Tác vụ đang chạy được bỏ qua. Không khôi phục được.`,
              confirm: "Xoá",
              danger: true,
            });
      if (!ok) return false;
      try {
        const d = await del<{ skipped?: number }>(`/api/data/generated${tatCa ? "?everything=true" : ""}`);
        toast(d?.skipped ? `Đã xoá. Bỏ qua ${d.skipped} tác vụ đang chạy (hãy huỷ rồi xoá lại)` : "Đã xoá", "ok");
        return true;
      } catch (err) {
        toast(err instanceof Error ? err.message : "Không xoá được, thử lại sau", "err");
        return false;
      } finally {
        lamMoi("du-lieu-tao");
      }
    },
    [confirm, lamMoi, toast],
  );

  /** Đặt tên phim ở Kho (chạy nền). Không truyền `khoa`: mọi phim chưa có tên; có thì nhờ AI đặt lại các phim đó. */
  const datTenPhim = useCallback(
    (khoa?: string[]) => chay(() => post("/api/ten-phim/dat", khoa ? { khoa } : undefined), khoa ? "Đang nhờ AI đặt tên khác" : "Đang đặt tên phim, xong phim nào hiện phim đó", ["ten-phim"]),
    [chay],
  );
  const dungDatTenPhim = useCallback(() => chay(() => post("/api/ten-phim/dung"), "Sẽ dừng sau phim đang hỏi AI", ["ten-phim"]), [chay]);
  const suaTenPhim = useCallback((khoa: string, ten: string) => chay(() => put("/api/ten-phim", { khoa, ten }), "Đã lưu tên phim", ["ten-phim", "kho", "series"]), [chay]);
  /** `ten` = tên danh sách phát sau khi người dùng đã tự sửa trên YouTube; null = giữ tên cũ. Không gọi YouTube. */
  const xacNhanTenYoutube = useCallback(
    (chuoiId: string, ten: string | null) =>
      chay(() => put(`/api/ten-phim/youtube/${enc(chuoiId)}`, { ten }), ten ? "Đã ghi: các phần sau vào danh sách phát theo tên này" : "Đã giữ tên cũ", ["ten-phim", "kho", "series"]),
    [chay],
  );

  /** Dừng việc đăng đang chạy (đóng trình duyệt), hoặc huỷ việc còn chờ khi `dangCho`. */
  const dungViecDang = useCallback(
    async (id: string, ten: string, dangCho = false) => {
      const ok = dangCho
        ? await confirm({ title: "Huỷ việc chờ?", body: `Huỷ việc đăng lên ${ten} đang chờ tới lượt?`, confirm: "Huỷ việc" })
        : await confirm({
            title: `Dừng việc đăng «${ten}»?`,
            body: `Đóng trình duyệt đang đăng lên ${ten}? Việc đăng sẽ báo lỗi và hàng đợi chạy tiếp. Nếu AutoReup đã bấm Đăng rồi thì bài có thể đã lên: kiểm tra trên nền tảng trước khi đăng lại.`,
            confirm: "Dừng việc này",
            danger: true,
          });
      if (!ok) return;
      return chay(() => post(`/api/dang/viec/${enc(id)}/dung`), dangCho ? "Đã huỷ việc chờ" : "Đã đóng trình duyệt, việc đăng sẽ báo lỗi trong giây lát", ["dang", "kho", "kho-muc"]);
    },
    [chay, confirm],
  );

  /**
   * Xếp hàng đăng (hoặc chạy thử) một video Kho bằng trình duyệt (features/kho/HopDangKho.tsx). Hộp đã hỏi gõ `ĐĂNG`
   * trước khi gọi khi đăng thật; `force` chỉ khi người dùng chọn «Đăng lại» nơi đã có bài. Trả true khi server nhận.
   */
  const dangTuKho = useCallback(
    async (id: string, yc: { dich: string[]; force: boolean; chay_thu: boolean; anh_bia_goc: boolean; yt_hien_thi?: HienThiYt }): Promise<boolean> => {
      try {
        const out = await post<{ viec?: unknown[] }>(`/api/library/${enc(id)}/dang`, yc);
        const n = out?.viec?.length ?? 0;
        toast(
          n
            ? yc.chay_thu
              ? "Đã xếp hàng chạy thử, trình duyệt sẽ tự mở (kết quả ở trang Đăng)"
              : yc.force
                ? "Đã xếp hàng đăng lại, trình duyệt sẽ tự mở"
                : "Đã xếp hàng đăng, trình duyệt sẽ tự mở"
            : "Video này đã đăng lên nơi đó rồi",
          n ? "ok" : "info",
        );
        return true;
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), "err");
        return false;
      } finally {
        lamMoi(...KHOA_MUC);
      }
    },
    [toast, lamMoi],
  );

  /** Lưu nhiều link vào Kho (features/kho/ThemLink.tsx), KHÔNG toast: hộp hiện kết quả từng link tại chỗ, lỗi ném ra. */
  const themLinkVaoKho = useCallback(
    (urls: string[], workflowId?: string) =>
      ghiRoiLamMoi(() => post<{ results?: KetQuaThemLink[] }>("/api/library/batch", { urls, ...(workflowId ? { workflow_id: workflowId } : {}) }), ["kho", "kho-link", "luu-gan-day", "hoat-dong"]),
    [ghiRoiLamMoi],
  );

  /** Kho → Link đã lưu: xoá file video, GIỮ link và mọi dữ liệu đã làm (máy chủ tự kiểm từng mã). Trả true khi đã xoá. */
  const xoaFileGiuLink = useCallback(
    async (ds: { id: string; xu_ly: string; dung_luong: number }[]) => {
      if (!ds.length) return false;
      const chua = ds.filter((d) => d.xu_ly !== "done").length;
      const ok = await confirm({
        title: "Xoá file, giữ link?",
        body:
          `Xoá file của ${ds.length} video (lấy lại khoảng ${dungLuong(ds.reduce((n, d) => n + (d.dung_luong || 0), 0))})? Link, lời gốc, bản dịch, các bước đã làm và thành phẩm được GIỮ: lần quét kênh hay lưu link sau sẽ bỏ qua các video này, không tải lại. File video đã xoá không khôi phục tại chỗ được.` +
          (chua ? ` Có ${chua} video chưa xử lý xong: không còn file thì quy trình sẽ không xử lý chúng nữa.` : ""),
        confirm: `Xoá file ${ds.length} video`,
        cancel: "Thôi",
        danger: true,
      });
      if (!ok) return false;
      const r = await chay(
        () => post<{ xoa: number; giai_phong: number; bo_qua?: { ly_do: string }[] }>("/api/library/links/xoa-file", { item_ids: ds.map((d) => d.id) }),
        (r) => `Đã xoá file ${r.xoa} video, lấy lại ${dungLuong(r.giai_phong)}${r.bo_qua?.length ? `; bỏ qua ${r.bo_qua.length}: ${r.bo_qua[0].ly_do}` : ""}`,
        ["kho-link", ...KHOA_KHO],
      );
      return r !== undefined;
    },
    [chay, confirm],
  );

  /** Thứ tự xử lý video chờ của một quy trình (đứng đầu chạy trước); `ids` rỗng = về thứ tự mặc định. Server chỉ giữ mã đang chờ của quy trình. */
  const xepThuTuVideo = useCallback(
    (wfId: string, ids: string[]) =>
      chay(() => put(`/api/workflows/${enc(wfId)}/thu-tu`, { ids }), ids.length ? "Đã lưu thứ tự xử lý video" : "Đã về thứ tự mặc định", ["quy-trinh", "chu-y", "dieu-phoi"]),
    [chay],
  );

  /** Thứ tự đăng xếp tay của một việc đăng thành phẩm (`ids` rỗng = về mặc định: thành phẩm cũ nhất trước). Chỉ đổi thứ tự, không đăng gì. */
  const xepThuTuDang = useCallback(
    (viecId: string, ids: string[]) =>
      chay(() => put(`/api/tang/studio/viec/${enc(viecId)}/thu-tu`, { ids }), ids.length ? "Đã lưu thứ tự đăng" : "Đã về thứ tự mặc định", ["hang-cho-dang"]),
    [chay],
  );

  /** Huỷ một lượt lưu vào Kho đang chạy (phần đã tải dở bị bỏ, không có gì vào Kho). */
  const huyLuuKho = useCallback(
    (id: string) => chay(() => del(`/api/library/jobs/${enc(id)}`), "Đã gửi lệnh huỷ lưu vào Kho", ["luu-gan-day", "hoat-dong"]),
    [chay],
  );

  /** Thông báo của Windows khi "Cần chú ý" có mục mới: bật / tắt (không công khai gì, chỉ hiện trên máy này). */
  const batTatThongBao = useCallback(
    (bat: boolean) => chay(() => put("/api/thong-bao", { bat }), bat ? "Đã bật thông báo của Windows" : "Đã tắt thông báo của Windows", ["thong-bao"]),
    [chay],
  );

  /** Gửi một thông báo thử; server báo được hay không (PowerShell / Windows có thể chặn) chứ không ném lỗi, nên đọc `ok`. */
  const guiThongBaoThu = useCallback(async () => {
    try {
      const r = await post<{ ok: boolean; loi: string }>("/api/thong-bao/thu");
      toast(r.ok ? "Đã gửi thông báo thử: xem góc phải dưới màn hình" : `Không hiện được thông báo: ${r.loi}`, r.ok ? "ok" : "err");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
  }, [toast]);

  /** Bản tin buổi sáng: bật / tắt, đổi giờ tạo. */
  const caiDatBanTin = useCallback(
    (body: { bat?: boolean; gio?: string }) =>
      chay(() => put("/api/ban-tin", body), body.gio ? `Bản tin sẽ tạo lúc ${body.gio} mỗi sáng` : body.bat ? "Đã bật bản tin buổi sáng" : "Đã tắt bản tin buổi sáng", ["ban-tin"]),
    [chay],
  );

  /** Tạo bản tin ngay (từ bản tin trước tới giờ); bản tin sáng hôm sau tính từ lúc này. */
  const taoBanTinNgay = useCallback(() => chay(() => post("/api/ban-tin/tao"), "Đã tạo bản tin", ["ban-tin"]), [chay]);

  /** Đo lượt xem ngay (luồng nền ở server, chỉ ĐỌC trên YouTube / TikTok Studio / Business Suite). */
  const capNhatLuotXem = useCallback(
    () => chay(() => post("/api/luot-xem/cap-nhat"), "Đang đo lượt xem: YouTube, TikTok Studio, Business Suite (chỉ đọc)", ["luot-xem"]),
    [chay],
  );

  /** Cài đặt riêng của một nơi đăng (YouTube: video dành cho trẻ em). Áp dụng cho các lần đăng SAU, bài đã đăng không đổi. */
  const suaNoiDang = useCallback(
    async (id: string, ten: string, caiDat: { tre_em?: boolean }) => {
      if (caiDat.tre_em !== undefined) {
        const ok = await confirm({
          title: caiDat.tre_em ? `Đánh dấu «${ten}» là kênh dành cho trẻ em?` : `Bỏ đánh dấu trẻ em cho «${ten}»?`,
          body: caiDat.tre_em
            ? "Từ lần đăng sau, bộ đăng chọn \"Có, video này dành cho trẻ em\". YouTube khi đó tắt bình luận, thông báo và quảng cáo cá nhân hoá của video; đổi lại video được xếp đúng nhóm khán giả (YouTube Kids). Bài đã đăng không đổi."
            : "Từ lần đăng sau, bộ đăng chọn \"Không, video này không dành cho trẻ em\". Chỉ chọn vậy khi nội dung thật sự không nhắm tới trẻ em: YouTube và luật COPPA bắt buộc khai đúng.",
          confirm: caiDat.tre_em ? "Đánh dấu trẻ em" : "Bỏ đánh dấu",
        });
        if (!ok) return;
      }
      return chay(() => put(`/api/dang/dich/${enc(id)}`, caiDat), "Đã lưu cài đặt nơi đăng", ["dang"]);
    },
    [chay, confirm],
  );

  /** Bình luận link YouTube trên Facebook (28/11/2026). */
  const binhLuanFbChay = useCallback(() => chay(() => post("/api/binh-luan-fb/chay"), "Đang quét bài Facebook cần bình luận", ["binh-luan-fb"]), [chay]);
  const binhLuanFbDatLai = useCallback(
    (ma: string, daLen: boolean) => chay(() => post(`/api/binh-luan-fb/${enc(ma)}/dat-lai`, { da_len: daLen }), daLen ? "Đã ghi: bài đã có bình luận" : "Sẽ thử bình luận lại ở lượt tới", ["binh-luan-fb"]),
    [chay],
  );
  const tuCachFbChuyenVe = useCallback(() => chay(() => post("/api/binh-luan-fb/tu-cach/chuyen-ve", {}), "Đang chuyển phiên Facebook về tài khoản cá nhân", ["binh-luan-fb"]), [chay]);
  const tuCachFbDaSua = useCallback(async () => {
    const ok = await confirm({ title: "Phiên Facebook đã ở tài khoản cá nhân?", body: "Chỉ bấm khi bạn đã tự mở Facebook trong trình duyệt của AutoReup và thấy đang ở tài khoản cá nhân. Sau đó bộ đăng tài khoản cá nhân được đăng lại.", confirm: "Đã chuyển về" });
    if (!ok) return;
    return chay(() => post("/api/binh-luan-fb/tu-cach/da-sua"), "Đã bỏ chặn đăng tài khoản cá nhân", ["binh-luan-fb", "dang"]);
  }, [chay, confirm]);

  // ---- Cài đặt (30/11/2026): cookie để TẢI video, snapwc, sao lưu cấu hình. Không công khai gì; giá trị cookie không bao giờ về trình duyệt.
  /** Nhập MỘT file cookies.txt (Netscape): server tự tách theo nền tảng và ghi đè cookie của các nền tảng có trong file. */
  const nhapCookie = useCallback(
    (text: string) =>
      chay(
        () => post<TrangThaiCookie & { imported: Record<string, number>; ignored: number }>("/api/cookies", { text }),
        (r) => {
          const ds = Object.entries(r.imported ?? {}).map(([p, n]) => `${p} (${n})`);
          return (ds.length ? `Đã nhập cookie: ${ds.join(", ")}` : "File không có cookie của nền tảng nào AutoReup hỗ trợ") + (r.ignored ? `. Bỏ qua ${r.ignored} cookie của trang khác` : "");
        },
        ["cookie", "chu-y"],
      ),
    [chay],
  );

  const xoaCookie = useCallback(
    async (nenTang: string) => {
      const ok = await confirm({
        title: `Xoá cookie ${nenTang}?`,
        body: `Video cần đăng nhập của ${nenTang} sẽ không tải được cho tới khi đăng nhập hoặc nhập cookie lại.`,
        confirm: "Xoá cookie",
        danger: true,
      });
      if (!ok) return;
      return chay(() => del(`/api/cookies/${enc(nenTang)}`), `Đã xoá cookie ${nenTang}`, ["cookie", "chu-y"]);
    },
    [chay, confirm],
  );

  /** Mở cửa sổ trình duyệt riêng của AutoReup để đăng nhập; cookie được lấy và lưu tự động (theo dõi qua useDangNhapCookie). */
  const dangNhapCookie = useCallback(
    (nenTang: string) => chay(() => post<DangNhapCookie>(`/api/cookies/login/${enc(nenTang)}`), (r) => r.message || `Đang mở cửa sổ đăng nhập ${nenTang}`, ["cookie-dang-nhap"]),
    [chay],
  );

  const huyDangNhapCookie = useCallback(() => chay(() => del("/api/cookies/login"), "Đã huỷ cửa sổ đăng nhập", ["cookie-dang-nhap"]), [chay]);

  /** Làm mới êm cookie bằng hồ sơ đã đăng nhập (trình duyệt ẩn, ~10 giây). Server trả `refreshed: false` kèm lý do thay vì ném lỗi. */
  const lamMoiCookie = useCallback(
    async (nenTang: string) => {
      try {
        const r = await post<{ refreshed: boolean; message: string }>(`/api/cookies/refresh/${enc(nenTang)}`);
        toast(r.message || (r.refreshed ? `Đã làm mới cookie ${nenTang}` : `Không làm mới được cookie ${nenTang}`), r.refreshed ? "ok" : "err");
        lamMoi("cookie", "chu-y");
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), "err");
      }
    },
    [toast, lamMoi],
  );

  const batTatSnapwc = useCallback(
    (bat: boolean) => chay(() => put("/api/snapwc", { enabled: bat }), bat ? "Đã bật tải Bilibili qua snapwc.com" : "Đã tắt tải Bilibili qua snapwc.com", ["snapwc"]),
    [chay],
  );

  /** Cửa sổ trình duyệt chung (AI web, đăng bài) mở thu nhỏ ở taskbar hay hiện lên màn hình; áp luôn cho cửa sổ đang mở. */
  const batTatThuNho = useCallback(
    (bat: boolean) => chay(() => put("/api/browser", { minimized: bat }), bat ? "Đã thu nhỏ cửa sổ trình duyệt xuống taskbar" : "Đã tắt thu nhỏ cửa sổ trình duyệt", ["trinh-duyet"]),
    [chay],
  );

  /** Khôi phục cấu hình từ file sao lưu: THAY kênh đã lưu, quy trình, lịch lấy video cũ, cấu hình Studio (server giữ bản cũ `.bak` và chụp CSDL trước). */
  const khoiPhucCauHinh = useCallback(
    async (bundle: Record<string, unknown>) => {
      const dem = (k: string) => (Array.isArray(bundle[k]) ? (bundle[k] as unknown[]).length : 0);
      const tao = typeof bundle.created === "string" ? `, tạo lúc ${bundle.created.replace("T", " ")}` : "";
      const ok = await confirm({
        title: "Khôi phục cấu hình từ file?",
        body: `File có ${dem("profiles")} kênh, ${dem("workflows")} quy trình${tao}. Khôi phục sẽ THAY kênh đã lưu, quy trình, lịch lấy video cũ và cấu hình gửi Studio hiện có (bản cũ được giữ lại). Video, cookie, việc lịch và lịch sử chạy không bị đụng tới.`,
        confirm: "Khôi phục",
        danger: true,
      });
      if (!ok) return;
      const r = await chay(
        () => post<KetQuaKhoiPhuc>("/api/backup/restore", { bundle }),
        (r) => {
          const TEN: Record<string, string> = { profiles: "kênh", workflows: "quy trình", schedule: "kênh trong lịch cũ", studio: "cấu hình Studio" };
          const phan = Object.entries(r.restored).map(([k, n]) => `${TEN[k] ?? k}: ${n}`).join(", ");
          const boQua = Object.values(r.skipped ?? {}).reduce((a, b) => a + b, 0);
          return `Đã khôi phục (${phan})${boQua ? `, bỏ qua ${boQua} mục không hợp lệ` : ""}. ${(r.notes ?? []).join(" ")}`.trim();
        },
      );
      if (r) qc.invalidateQueries();   // kênh, quy trình, Studio đều đổi: làm mới mọi truy vấn
      return r;
    },
    [chay, confirm, qc],
  );

  // ---------------------------------------------------------------- Quản lý AI (09/12/2026: dịch và điều phối chỉ dùng Claude CLI, AI khác là dự phòng, mặc định tắt)
  /** Bật / tắt một AI trong chuỗi dịch. `hoiTruoc` (tắt Claude CLI khi không còn dự phòng...) thì hỏi xác nhận trước. */
  const batTatAiDich = useCallback(
    async (m: { id: string; ten: string }, bat: boolean, hoiTruoc?: { title: string; body: string }) => {
      if (hoiTruoc && !(await confirm({ ...hoiTruoc, confirm: bat ? `Bật ${m.ten}` : `Tắt ${m.ten}`, danger: !bat }))) return;
      return chay(() => put(urlCongTacDich(m.id), { enabled: bat }), bat ? `Đã bật ${m.ten}` : `Đã tắt ${m.ten}`, KHOA_DICH);
    },
    [chay, confirm],
  );

  /** Tắt mọi AI dịch dự phòng đang bật, để dịch chỉ còn Claude CLI. ChatGPT / DeepSeek: công tắc ở đây tắt luôn các việc khác của chúng, nên nói rõ. */
  const tatHetDuPhongDich = useCallback(
    async (ds: { id: string; ten: string }[]) => {
      if (!ds.length) return;
      const khac = ds.filter((m) => m.id === "chatgpt" || m.id === "webchat");
      const ok = await confirm({
        title: `Tắt ${ds.length} AI dịch dự phòng?`,
        body: `Tắt ${ds.map((m) => m.ten).join(", ")}: dịch chỉ còn Claude CLI; Claude lỗi hay đang nghỉ vì hạn mức thì bước dịch báo lỗi và chờ Claude.${
          khac.length ? ` ${khac.map((m) => m.ten).join(" và ")} tắt luôn cả việc chữ khác của chúng (viết tên / mô tả dự phòng, cảm xúc giọng, hiệu đính chữ trên hình).` : ""
        }`,
        confirm: "Tắt hết",
      });
      if (!ok) return;
      const r = await chay(
        async () => {
          for (const m of ds) await put(urlCongTacDich(m.id), { enabled: false });
        },
        `Đã tắt ${ds.map((m) => m.ten).join(", ")}: dịch chỉ dùng Claude CLI`,
        KHOA_DICH,
      );
      if (r === undefined) lamMoi(...KHOA_DICH);   // lỗi giữa chừng: vài AI đã tắt, làm mới để thấy đúng
      return r;
    },
    [chay, confirm, lamMoi],
  );

  /** Đổi model / ngưỡng tự nghỉ / Claude kiểm ảnh bìa (server chỉ đổi khoá có gửi). */
  const caiDatClaude = useCallback(
    (thayDoi: { model?: string; nguong?: number; kiem_anh_bia?: boolean }, ok: string) => chay(() => put("/api/translate/claude", thayDoi), ok, KHOA_DICH),
    [chay],
  );

  /** Bật / tắt nguồn lấy lời gốc (`PUT /api/loi-goc/nguon`, chỉ đổi khoá có gửi). */
  const caiDatLoiGoc = useCallback(
    (thayDoi: Partial<Record<"moc_phu_de" | "moc_ocr" | "meta_nghe" | "grok_nghe" | "qwen_nghe" | "ocr_ai" | "deepseek_cuoi" | "chuan_hoa_claude", boolean>>, ok: string) =>
      chay(() => put("/api/loi-goc/nguon", thayDoi), ok, ["loi-goc-nguon", "quan-tri"]),
    [chay],
  );

  /** Bật / tắt lớp chuẩn bị trước của tầng Xử lý (tắt thì việc đang làm dừng, phần đã làm vẫn giữ). */
  const batTatChuanBi = useCallback(
    (bat: boolean) => chay(() => put("/api/tang/xu_ly/chuan-bi", { bat }), bat ? "Đã bật chuẩn bị trước" : "Đã tắt chuẩn bị trước", ["tang"]),
    [chay],
  );

  return { dangTuKho, themLinkVaoKho, xoaFileGiuLink, taoAnhBiaMoi, layAnhBiaGemini, xoaAnhBiaViet, chuyenVaoQuyTrinh, goKhoiQuyTrinh, doiTenSeries, xoaSeries, quetSeries, donMotLan, donFileGocChuaDang, xoaFileSot, xoaDuLieuTao, xoaHetDuLieuTao, loaiBoVideo, luuThongSoVideo, xoaMucKho, chiaVideoDai, datHoanThanh, ghiDaLen, khoiPhucLoaiBo, noiVideo, chiaVideo, xoaThanhPham, donHoanThanh, batTatChuanBi, batTatAiDich, tatHetDuPhongDich, caiDatClaude, caiDatLoiGoc, batTatViec, chayViecNgay, boKhoiHangCho, xoaViec, taoViec, suaViec, suaTuyChonQuyTrinh, chayQuyTrinh, lamLaiBuoc, lamLaiNhom, duyetTay, saoLuuCsdl, dungViecDang, kiemBaiDang, datTenPhim, dungDatTenPhim, suaTenPhim, xacNhanTenYoutube, xepThuTuVideo, xepThuTuDang, huyLuuKho, batTatThongBao, guiThongBaoThu, caiDatBanTin, taoBanTinNgay, capNhatLuotXem, suaNoiDang, binhLuanFbChay, binhLuanFbDatLai, tuCachFbChuyenVe, tuCachFbDaSua, nhapCookie, xoaCookie, dangNhapCookie, huyDangNhapCookie, lamMoiCookie, batTatSnapwc, batTatThuNho, khoiPhucCauHinh, lamMoi, chay };
}
