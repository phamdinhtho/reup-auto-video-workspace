// Các thao tác GHI lên AutoReup, gom một chỗ để mọi trang dùng chung một quy tắc an toàn:
// - việc ĐĂNG CÔNG KHAI (dang_thanh_pham) hỏi xác nhận kiểu nguy hiểm trước khi bật hoặc chạy;
// - làm lại một bước nói rõ bước nào bị xoá kết quả theo;
// - xong thì làm mới đúng các truy vấn liên quan và báo bằng toast.
import { useCallback } from "react";
import { createElement as h } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { del, enc, get, post, put } from "@/lib/api";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { hienThiYt, LOAI_CONG_KHAI, NHAN_TANG } from "./viec";
import { cauDaLoaiBo } from "@/features/kho/kho-lib";
import { dungLuong, thoiLuong } from "@/lib/format";
import type { DangNhapCookie, KetQuaKhoiPhuc, KiemBaiDang, Tang, TrangThaiCookie, ViecLich } from "./types";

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

  return { loaiBoVideo, luuThongSoVideo, xoaMucKho, chiaVideoDai, datHoanThanh, ghiDaLen, khoiPhucLoaiBo, noiVideo, chiaVideo, xoaThanhPham, donHoanThanh, batTatChuanBi, batTatAiDich, tatHetDuPhongDich, caiDatClaude, caiDatLoiGoc, batTatViec, chayViecNgay, boKhoiHangCho, xoaViec, taoViec, suaViec, suaTuyChonQuyTrinh, chayQuyTrinh, lamLaiBuoc, lamLaiNhom, duyetTay, saoLuuCsdl, dungViecDang, kiemBaiDang, datTenPhim, dungDatTenPhim, suaTenPhim, xacNhanTenYoutube, xepThuTuVideo, xepThuTuDang, huyLuuKho, batTatThongBao, guiThongBaoThu, caiDatBanTin, taoBanTinNgay, capNhatLuotXem, suaNoiDang, binhLuanFbChay, binhLuanFbDatLai, tuCachFbChuyenVe, tuCachFbDaSua, nhapCookie, xoaCookie, dangNhapCookie, huyDangNhapCookie, lamMoiCookie, batTatSnapwc, batTatThuNho, khoiPhucCauHinh, lamMoi, chay };
}
