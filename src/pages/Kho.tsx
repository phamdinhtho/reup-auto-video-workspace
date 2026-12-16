// Kho video: video gốc / thành phẩm / Hoàn thành / Chờ dọn / Loại bỏ (lọc nền tảng, kênh, trạng thái), cộng ba khu Danh sách phát, Link đã lưu, Dọn dẹp.
// Bấm một thẻ mở hộp xem video (features/kho/ChiTietKho.tsx: phát, so sánh với video gốc, đăng từng nơi, mọi thao tác của menu "⋯" cũ).
// Thanh chọn nhiều: loại bỏ / xoá thành phẩm / dọn Hoàn thành, nối (theo thứ tự chọn) và chia đều thành N phần; mọi lệnh ghi qua useThaoTac.
// Thẻ cụm ở kho/TheCum.tsx, tab Loại bỏ ở kho/LoaiBo.tsx (khôi phục), tab Video gốc ở kho/VideoGoc.tsx.
// ?mo=<mã> mở thẳng một video (link "library.html?open=" của server đi qua chuyenLienKet).
import { useDeferredValue, useEffect, useRef, useState } from "react";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { Archive, ChevronLeft, ChevronRight, Link2, ListVideo, Plus, Search, ShieldCheck, Trash2 } from "lucide-react";
import { enc, get } from "@/lib/api";
import { khoa, useChoXuLy, useDang, useKho, useKiemBaiDang, useQuyTrinhNhe, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { HangChoDang, MucHangChoDang, MucKho, TabKho, TrangKho } from "@/api/types";
import { cn } from "@/lib/cn";
import { docLuu, ghiLuu } from "@/lib/clipboard";
import { dungLuong, gio, so } from "@/lib/format";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, Seg, Skeleton, Switch, Xoay } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";
import { ChiTietKho } from "@/features/kho/ChiTietKho";
import { NutTenPhim } from "@/features/kho/TenPhim";
import { ThemLink } from "@/features/kho/ThemLink";
import { DanhSachPhat, useSeries } from "./kho/DanhSachPhat";
import { LinkDaLuu } from "./kho/LinkDaLuu";
import { DonDep, useCanDon } from "./kho/DonDep";
import { gomVideoGoc, MucLucNhom, NhomVideoGoc, videoHien } from "./kho/VideoGoc";
import { LoaiBo } from "./kho/LoaiBo";
import { HangStudio } from "./kho/HangStudio";
import { banDaDang, khoaCum, demCum, kiemCum, hangBan, TEN_NT, THU_TU_CHO, TheVideo, type BanCum, type Cum, type LoaiCho } from "./kho/TheCum";

type Khu = TabKho | "series" | "links" | "don";
const TAB: { value: TabKho; label: string }[] = [
  { value: "source", label: "Video gốc" },
  { value: "product", label: "Thành phẩm" },
  { value: "completed", label: "Hoàn thành" },
  // 06/12/2026, người dùng: "thêm 1 tab nữa, nếu kiểm xong đã đăng đủ nền tảng và đưa vào đó. bên tab đó sẽ vào hàng đợi dọn dẹp"
  // 14/12/2026 gộp vào Dọn dẹp cho dễ dùng (hai tên gần giống nhau, người dùng hỏi "là cái nào"): không còn nút tab, chỉ mở từ Dọn dẹp để xem từng video
  { value: "cho_don", label: "Đã đăng đủ" },
  { value: "excluded", label: "Loại bỏ" },
];
const laTab = (k: string): k is TabKho => TAB.some((t) => t.value === k);
/** hai tab xem theo CỤM (video gốc + thành phẩm một thẻ): Hoàn thành và Chờ dọn */
const laTabCum = (t: TabKho) => t === "completed" || t === "cho_don";
const laKhu = (k: string): k is Khu => laTab(k) || k === "series" || k === "links" || k === "don";
/** giá trị hợp lệ của ?trang_thai= và ?xep= (khớp các nút / mục chọn bên dưới) */
const TRANG_THAI = new Set(["todo", "active", "done", "error"]);
const XEP = new Set(["added", "title", "duration", "size", "status"]);

/** ổ còn trống dưới mức này thì dòng dưới tiêu đề chuyển màu cảnh báo: một video gốc Bilibili dài thường 3 đến 15 GB */
const O_TRONG_THAP = 20 * 1024 ** 3;

export function Kho() {
  const [sp, setSp] = useSearchParams();
  // Mọi bộ lọc nằm trên URL (người dùng 29/11/2026: "đưa các filter lên param url luôn") để tải lại trang, gửi link hay mở tab mới vẫn đúng chỗ:
  // ?tab= (THAM_SO_KHO.tab) &q= tìm tiêu đề &nen_tang= &kenh= &trang_thai= (chỉ tab Video gốc) &xep= &da_don=1 (hiện video đã dọn) &mo= (hộp chi tiết)
  // &quy_trinh= (mã quy trình, hoặc "khac" = không thuộc quy trình nào; 29/11/2026, người dùng: "cho lọc theo quy trình", "cái nào không có trong quy trình
  // thì ở mục khác"; server tính video nào thuộc quy trình nào: gán tay → quy trình đã xử lý → nguồn, thành phẩm theo quy trình ghi trên nó).
  // Ghi bằng `replace` như trang Kết quả: đổi bộ lọc không chồng thêm lịch sử trình duyệt. Giá trị lạ trên URL thì coi như không lọc.
  const datSp = (doi: Record<string, string | null>) => {
    const s = new URLSearchParams(sp);
    for (const [k, v] of Object.entries(doi)) {
      if (v) s.set(k, v);
      else s.delete(k);
    }
    setSp(s, { replace: true });
  };
  const t = sp.get("tab") ?? "";
  const khu: Khu = laKhu(t) ? t : "source";
  const tab: TabKho = laTab(khu) ? khu : "source";
  const platform = sp.get("nen_tang") ?? "";
  const channel = sp.get("kenh") ?? "";
  const status = TRANG_THAI.has(sp.get("trang_thai") ?? "") ? sp.get("trang_thai")! : "";
  // Tab Video gốc mặc định xếp theo thứ tự sẽ chạy nên "Mới thêm trước" của nó là một lựa chọn riêng (added); ở tab khác đó là mặc định
  const xep = XEP.has(sp.get("xep") ?? "") ? sp.get("xep")! : "";
  const sort = xep === "added" && khu !== "source" ? "" : xep;
  const quyTrinh = sp.get("quy_trinh") ?? "";
  const dsQt = useQuyTrinhNhe();
  // Ô tìm giữ chữ đang gõ ở state (gõ không giật), chữ đã ổn định mới ghi lên URL; URL đổi từ ngoài (bấm "Kho video" ở thanh bên) thì ô tìm theo URL.
  const qUrl = sp.get("q") ?? "";
  const [tim, setTim] = useState(qUrl);
  const q = useDeferredValue(tim.trim());
  useEffect(() => {
    if (q !== qUrl) datSp({ q: q || null });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);
  useEffect(() => {
    setTim((cu) => (cu.trim() === qUrl ? cu : qUrl));
  }, [qUrl]);
  const [limit, setLimit] = useState(48);
  // Video đã dọn (xoá file, giữ link) ẩn ở Video gốc và Hoàn thành, bật công tắc mới hiện; nhớ lựa chọn như bản cũ (quyết định 11/11/2026). URL có `da_don` thì theo URL,
  // không có thì theo lựa chọn đã nhớ và ghi lên URL cho link đầy đủ.
  const daDonUrl = sp.get("da_don");
  const hienDaDon = daDonUrl != null ? daDonUrl === "1" : docLuu("autoreup-web-kho-hien-da-don", false);
  useEffect(() => {
    if (daDonUrl == null && hienDaDon) datSp({ da_don: "1" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [daDonUrl]);
  const setHienDaDon = (v: boolean) => {
    ghiLuu("autoreup-web-kho-hien-da-don", v);
    datSp({ da_don: v ? "1" : null });
  };
  // Tab Video gốc lấy hết một lần (tối đa 500 mục) để các phần của cùng một video luôn nằm chung thẻ, mỗi quy trình tự hiện 12 thẻ đầu
  const gocTab = khu === "source";
  // Tab Loại bỏ cũng lấy hết một lần: gom các phần của một video thành một dòng (pages/kho/LoaiBo.tsx)
  const loaiTab = khu === "excluded";
  const kho = useKho({ tab, q, platform, channel, status: gocTab ? status : "", sort, limit: gocTab || loaiTab ? 500 : limit, cleaned: hienDaDon, quyTrinh });
  const choXl = useChoXuLy(gocTab);
  const [moNhom, setMoNhom] = useState<Set<string>>(new Set());
  const nhomGoc = gocTab && kho.data && !choXl.isPending ? gomVideoGoc(kho.data.items, choXl.data, !sort) : [];
  const series = useSeries();
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [soPhan, setSoPhan] = useState(2);
  const [them, setThem] = useState(false);
  const qc = useQueryClient();
  const ids = [...chon];
  const mo = sp.get("mo");
  const datMo = (id: string | null) => datSp({ mo: id });
  /** thao tác ghi (useThaoTac) xong mà server nhận thì bỏ chọn */
  const xong = (ok: boolean | undefined) => {
    if (ok) setChon(new Set());
  };
  // Dọn video Hoàn thành THEO CỤM (video gốc + mọi thành phẩm của nó): server nhận mã video gốc (`kho.clean_completed`), nên thẻ thành phẩm đang chọn
  // được quy về video gốc của nó; chỉ giữ mã server liệt kê là dọn được (GET /api/library/cleanup-completed), server vẫn tự kiểm lại từng mã.
  const cumTab = laTabCum(tab);
  const donQ = useQuery({
    queryKey: ["kho-don-hoan-thanh"],
    enabled: cumTab,
    queryFn: ({ signal }) => get<{ count: number; products: number; bytes: number; items: { id: string; title: string; size: number; products: number }[] }>("/api/library/cleanup-completed", signal),
    refetchInterval: 60_000,
  });
  const duocDon = new Map((donQ.data?.items ?? []).map((c) => [c.id, c]));
  // Kiểm bài đã đăng THẬT trên nền tảng (27/11/2026): chỉ cụm có MỌI thành phẩm đã thấy đủ bài mới vào "Dọn dẹp tất cả"
  const tt = useThaoTac();
  const tpTab = tab === "product";
  const kbd = useKiemBaiDang(cumTab || tpTab);
  const kqKiem = kbd.data?.ket_qua;
  const cumDaLenDu = (ma: string, soTp: number) => {
    const cua = Object.values(kqKiem ?? {}).filter((x) => x.nguon === ma);
    return soTp > 0 && cua.length >= soTp && cua.every((x) => x.du);
  };
  const donDuoc = (donQ.data?.items ?? []).filter((c) => cumDaLenDu(c.id, c.products));
  const lanKiem = Math.max(0, ...Object.values(kqKiem ?? {}).map((x) => x.luc));
  // Lần kiểm mới xong thì server chia lại hai tab Hoàn thành / Chờ dọn theo kết quả mới: tải lại danh sách và số trên tab
  const lanKiemTruoc = useRef(lanKiem);
  useEffect(() => {
    if (lanKiem !== lanKiemTruoc.current && lanKiemTruoc.current) for (const k of ["kho", "kho-ht-cum", "kho-don-hoan-thanh"]) qc.invalidateQueries({ queryKey: [k] });
    lanKiemTruoc.current = lanKiem;
  }, [lanKiem, qc]);
  // Việc lịch «Dọn video Hoàn thành» (tầng Lưu trữ) là thứ tự dọn tab Chờ dọn: hiện việc đang bật, số ngày và lần chạy tới
  const tang = useTang();
  const viecDon = (tang.data?.find((x) => x.tang === "luu_tru")?.viec ?? []).filter((v) => v.loai === "don_hoan_thanh");
  const viecDonBat = viecDon.filter((v) => v.bat);
  const soNgayDon = viecDonBat.length ? Math.min(...viecDonBat.map((v) => Number(v.tham_so.so_ngay ?? 1))) : null;
  const lanToiDon = viecDonBat.reduce<number | null>((n, v) => (v.lan_toi != null && (n == null || v.lan_toi < n) ? v.lan_toi : n), null);
  // Bản CÒN CHỜ ĐĂNG của các video ở Hoàn thành (12/12/2026, người dùng: "đã lên đủ nền tảng sao không nhảy qua chờ dọn"): chúng nằm ở tab Thành phẩm nên
  // trước đó thẻ chỉ nói "còn bản khác". Lấy kèm hàng chờ của đúng việc đăng sẽ đăng chúng để ghi bao giờ đăng / vì sao chưa.
  // Tab Thành phẩm cũng dùng danh sách ĐỦ này: thẻ luôn có mọi bản của video dù bộ lọc hay phân trang chỉ trúng một bản.
  const choDangQ = useQuery({
    queryKey: ["kho", "cho-dang"],
    enabled: tab === "completed" || tpTab,
    queryFn: ({ signal }) => get<TrangKho>("/api/library?tab=product&limit=500", signal),
    refetchInterval: 30_000,
  });
  const maGoc = new Set((kho.data?.items ?? []).filter((m) => !m.archived).map(khoaCum));
  const choDang = tab === "completed" || tpTab ? (choDangQ.data?.items ?? []).filter((m) => maGoc.has(khoaCum(m))) : [];
  const viecDang = (tang.data?.find((x) => x.tang === "studio")?.viec ?? []).filter(
    (v) => v.loai === "dang_thanh_pham" && (!v.tham_so.quy_trinh || choDang.some((m) => m.product === v.tham_so.quy_trinh)),
  );
  const hangDang = useQueries({
    queries: viecDang.map((v) => ({
      queryKey: khoa.hangChoDang(v.id),
      enabled: choDang.length > 0,
      queryFn: ({ signal }: { signal: AbortSignal }) => get<HangChoDang>(`/api/tang/studio/viec/${enc(v.id)}/hang-cho`, signal),
      refetchInterval: 30_000,
      retry: false,
    })),
  });
  const dangQ = useDang();
  const tpTheoMa = new Map((choDangQ.data?.items ?? []).map((m) => [m.id, m]));
  /** bản đã có bài ở MỌI nơi việc đăng nhắm tới: việc đăng bỏ qua nó (không đăng trùng, không tính vào số video mỗi lượt), chỉ chuyển sang Hoàn thành */
  const daDangDu = (x: MucHangChoDang) => {
    const p = tpTheoMa.get(x.id)?.publish;
    const co = Object.keys(p?.dang ?? {}).map((n) => `${TEN_NT[n] ?? n} ·`);
    return p?.status === "published" && x.dich.length > 0 && x.dich.every((noi) => co.some((n) => noi.startsWith(n)));
  };
  const banChoDang = (m: MucKho): BanCum => {
    const ra = (cho: LoaiCho, tone: Tone, chu: string, them?: Partial<BanCum>): BanCum => ({ m, tone, chu, cho, ...them });
    const viecCua = dangQ.data?.viec.filter((v) => v.ma_muc === m.id && !v.chay_thu) ?? [];
    const dangLam = viecCua.find((v) => v.trang_thai === "running");
    if (dangLam) return ra("dang", "run", `Đang đăng lên ${TEN_NT[dangLam.nen_tang] ?? dangLam.nen_tang}`, { title: dangLam.buoc, khongSom: true });
    if (viecCua.some((v) => v.trang_thai === "queued")) return ra("dang", "run", "Đã xếp hàng, sắp đăng", { khongSom: true });
    if (m.missing) return ra("chan", "err", "Mất file, không đăng được", { khongSom: true });
    const nhan = viecDang
      .flatMap((v, i) => {
        const hc = hangDang[i]?.data;
        const x = hc?.ds.find((y) => y.id === m.id);
        return hc && x && x.trang_thai !== "khong_noi" ? [{ v, x, hc, thu: hc.ds.filter((y) => y.trang_thai === "san_sang" && !daDangDu(y)).indexOf(x) + 1 }] : [];
      })
      .sort((a, b) => Number(b.v.bat) - Number(a.v.bat) || (a.v.lan_toi ?? Infinity) - (b.v.lan_toi ?? Infinity))[0];
    if (nhan) {
      const { v, x, hc, thu } = nhan;
      const daCo = Object.keys(m.publish?.dang ?? {}).map((n) => TEN_NT[n] ?? n);
      const title = [`Việc đăng «${v.ten}»: ${x.dich.join(", ")}`, daCo.length ? `Đã có bài trên ${daCo.join(", ")}` : "", m.publish?.error ? `Lần đăng trước lỗi: ${m.publish.error}` : ""].filter(Boolean).join("\n");
      if (daDangDu(x)) return ra("xong", "ok", `Đã đăng ${daCo.join(", ")}, ${v.bat ? "lượt đăng tới sẽ chuyển sang Hoàn thành" : "chưa chuyển sang Hoàn thành"}`, { title, khongSom: true });
      if (!v.bat) return ra("chan", "warn", "Việc đăng đang tắt", { title });
      if (x.trang_thai === "cho_video_dai") return ra("hang", "idle", "Đăng sau khi video dài lên YouTube", { title, khongSom: true });
      if (x.trang_thai !== "san_sang") return ra("chan", "warn", x.ly_do[0] ?? "Chưa đủ điều kiện đăng", { title });
      const luc = v.lan_toi == null ? "" : v.lan_toi * 1000 <= Date.now() ? "sắp tới" : gio(v.lan_toi);
      if (thu <= hc.limit) return ra("luot_toi", "run", luc ? `Tự đăng lượt tới: ${luc}` : "Tự đăng ở lượt tới", { title, luc });
      return ra("hang", "idle", `Thứ ${thu} trong hàng chờ đăng${luc ? `, lượt tới ${luc}` : ""}`, { title });
    }
    if (m.publish?.error) return ra("chan", "err", `Đăng lỗi: ${m.publish.error}`);
    // đăng xong rồi mà danh sách Kho chưa kịp tải lại
    if (viecCua.length && viecCua.every((v) => v.trang_thai === "done")) return ra("dang", "run", "Vừa đăng xong, đang cập nhật", { khongSom: true });
    // video nối / chia / chỉnh sửa tay, không thuộc quy trình nào: vốn không có việc đăng tự động
    if (!m.product) return ra("tay", "idle", "Không thuộc quy trình nào, đăng tay");
    // chưa tải xong, hoặc hàng chờ dài hơn phần server trả về (60 bản đầu): không kết luận là không việc nào nhận
    if (!tang.data || hangDang.some((h) => !h.data || h.data.tong > h.data.ds.length)) return ra("hang", "idle", "Chờ đăng");
    return ra("chan", "warn", "Chưa có việc đăng nào nhận bản này");
  };
  const donChon = [
    ...new Set(
      ids.map((id) => {
        const m = kho.data?.items.find((x) => x.id === id);
        return m?.product && m.source_id ? m.source_id : id;
      }),
    ),
  ]
    .filter((id) => duocDon.has(id))
    .map((id) => duocDon.get(id)!)
    .filter((c) => cumDaLenDu(c.id, c.products));
  // Chỉ video đã thấy đủ bài trên nền tảng mới dọn được (14/12/2026); server cũng kiểm lại và trả phần giữ nguyên ở `chua_dang_du`
  const donDep = async (cho: { id: string; size: number; products: number }[]) => xong(await tt.donHoanThanh(cho));
  const thanhChon = chon.size > 0 && (
    <div className="sticky top-[60px] z-20 mb-3 flex flex-wrap items-center gap-2 rounded-lg border border-accent/40 bg-surface px-3 py-2">
      <span className="text-[12.5px]">Đã chọn {chon.size}</span>
      <Button
        size="xs"
        variant="ghost"
        onClick={() => setChon(new Set(gocTab ? nhomGoc.flatMap((n) => videoHien(n, moNhom)).flatMap((v) => v.phan.map((p) => p.m.id)) : (kho.data?.items ?? []).map((m) => m.id)))}
        title={gocTab ? "Chọn mọi phần của các thẻ đang hiện (không gồm thẻ còn ẩn sau «Xem thêm»)" : undefined}
      >
        Chọn cả trang
      </Button>
      {tab === "source" && (
        <>
          <Link to={`/chay-thu-cong?ids=${ids.slice(0, 50).join(",")}`} className="inline-flex h-7 items-center rounded-md border border-line px-2 text-[12px] text-muted hover:text-fg">
            Xử lý ở Chạy thủ công
          </Link>
          <Button size="xs" variant="danger" onClick={async () => xong(await tt.loaiBoVideo(ids))}>
            Loại bỏ
          </Button>
        </>
      )}
      {(tab === "source" || tab === "product") && (
        <>
          <span className="mx-1 h-5 w-px bg-line" />
          <Button
            size="xs"
            disabled={chon.size < 2}
            title="Nối các video đã chọn thành một video mới, theo thứ tự chọn (số trên thẻ). Kết quả vào nhóm AutoReup / Đã xử lý."
            onClick={async () => xong(await tt.noiVideo(ids))}
          >
            Nối {chon.size >= 2 ? chon.size : ""} video
          </Button>
          <span className="flex items-center gap-1 text-[12px] text-muted">
            Chia đều
            <input type="number" min={2} max={20} className="o-nhap-nho h-7 w-14" value={soPhan} onChange={(e) => setSoPhan(Number(e.target.value))} aria-label="Số phần" />
            phần
          </span>
          <Button
            size="xs"
            title="Chia mỗi video đã chọn thành N phần bằng nhau; video gốc giữ nguyên, các phần vào nhóm AutoReup / Đã xử lý."
            onClick={async () => xong(await tt.chiaVideo(ids, Math.round(soPhan)))}
          >
            Chia
          </Button>
        </>
      )}
      {tab === "product" && (
        <Button size="xs" variant="danger" icon={<Trash2 className="size-3.5" />} onClick={async () => xong(await tt.xoaThanhPham(ids))}>
          Xoá thành phẩm
        </Button>
      )}
      {cumTab && (
        <Button size="xs" variant="danger" disabled={!donChon.length} title={donChon.length ? undefined : "Các mục đang chọn chưa đủ điều kiện dọn: chỉ dọn video đã kiểm thấy đủ bài trên nền tảng"} onClick={() => donDep(donChon)}>
          Dọn dẹp {donChon.length} video (kèm thành phẩm)
        </Button>
      )}
      <Button size="xs" variant="ghost" className="ml-auto" onClick={() => setChon(new Set())}>
        Bỏ chọn
      </Button>
    </div>
  );
  const d = kho.data;
  // Danh sách nhẹ của tab Hoàn thành khi đang ở tab khác: đếm số trên tab (xem `soCumTab`) và lấy bản đã đăng cho thẻ ở tab Thành phẩm
  const htQ = useQuery({
    queryKey: ["kho-ht-cum", "completed", hienDaDon],
    enabled: tab !== "completed",
    queryFn: ({ signal }) => get<TrangKho>(`/api/library?tab=completed&limit=300${hienDaDon ? "&cleaned=true" : ""}`, signal),
    refetchInterval: 60_000,
  });
  const datNhieu = (cac: string[], on: boolean) => {
    const x = new Set(chon);
    for (const id of cac) {
      if (on) x.add(id);
      else x.delete(id);
    }
    setChon(x);
  };
  const datChon = (id: string, on: boolean) => datNhieu([id], on);
  // Tab Thành phẩm: mỗi VIDEO một thẻ, mỗi bản một dòng (12/12/2026, người dùng: "làm tiếp tab Thành phẩm giống vậy luôn"; thay khung nhiều thẻ của 28/11).
  // Bản đã Hoàn thành của cùng video (bản dài đăng trước, Shorts còn chờ) cũng có một dòng để thấy đủ, nhưng không chọn được vì nó thuộc tab Hoàn thành.
  const theThanhPham = (items: MucKho[]): { m: MucKho; cum?: Cum }[] =>
    [...new Set(items.map(khoaCum))].map((k) => {
      const tai = items.filter((x) => khoaCum(x) === k);
      const cho = choDang.filter((x) => khoaCum(x) === k);
      const tp = cho.length ? cho : tai;
      const xong = (htQ.data?.items ?? []).filter((x) => x.product && x.source_id === k && !x.archived && !tp.some((y) => y.id === x.id));
      const ban = [...tp, ...xong].sort((a, b) => hangBan(a) - hangBan(b)).map((x) => (tp.includes(x) ? banChoDang(x) : { ...banDaDang(x, kqKiem ?? {}), cho: undefined }));
      const chinh = [...ban].filter((b) => b.cho).sort((a, b) => THU_TU_CHO.indexOf(a.cho!) - THU_TU_CHO.indexOf(b.cho!))[0];
      const nhan: Cum["nhan"] =
        chinh.cho === "chan"
          ? { tone: chinh.tone, chu: "Cần xem lại" }
          : chinh.cho === "dang"
            ? { tone: "run", chu: "Đang đăng" }
            : chinh.cho === "luot_toi"
              ? { tone: "run", chu: `Lượt tới${chinh.luc ? ` ${chinh.luc}` : ""}` }
              : chinh.cho === "hang"
                ? { tone: "idle", chu: "Đang xếp hàng" }
                : chinh.cho === "tay"
                  ? { tone: "idle", chu: "Đăng tay" }
                  : { tone: "ok", chu: "Đã đăng" };
      return {
        m: [...tp].sort((a, b) => hangBan(a) - hangBan(b))[0],
        cum: { ban, nhan, loai: chinh.cho, size: tp.reduce((n, x) => n + (x.size || 0), 0), chonBan: { thuTu: (id) => ids.indexOf(id) + 1, dat: datChon } },
      };
    });
  // Tab Hoàn thành / Chờ dọn: gom video gốc với các thành phẩm của nó thành MỘT thẻ (thẻ đại diện là video gốc, không có thì thành phẩm đầu)
  const cacThe: { m: MucKho; cum?: Cum }[] = (() => {
    if (!d) return [];
    if (tpTab) return theThanhPham(d.items);
    if (!cumTab) return d.items.map((m) => ({ m }));
    const nhom = new Map<string, { goc?: MucKho; tp: MucKho[] }>();
    for (const m of d.items) {
      const k = khoaCum(m);
      const g = nhom.get(k) ?? { tp: [] };
      if (m.product && m.source_id) g.tp.push(m);
      else g.goc = m;
      nhom.set(k, g);
    }
    return [...nhom.entries()].map(([k, g]) => {
      const ung = duocDon.get(k);
      const cho = choDang.filter((x) => x.source_id === k);
      const kiem = kqKiem ? kiemCum(g.tp, kqKiem) : undefined;
      // Mốc của việc tự dọn = lúc mục cuối cùng của cụm vào Hoàn thành (cùng cách tính với server, don_kho.moc_hoan_thanh)
      const moc = Math.max(0, ...[g.goc, ...g.tp].map((x) => (x?.completed_at ? new Date(x.completed_at).getTime() || 0 : 0)));
      const hanDon = tab === "cho_don" && soNgayDon != null && moc ? moc + soNgayDon * 86_400_000 : undefined;
      return {
        m: g.goc ?? g.tp[0],
        cum: {
          ban: [...g.tp, ...cho]
            .sort((a, b) => hangBan(a) - hangBan(b))
            .map((x) => (cho.includes(x) ? banChoDang(x) : kqKiem ? banDaDang(x, kqKiem) : { m: x, tone: "idle", chu: "Đang đọc kết quả kiểm..." })),
          size: (g.goc?.size ?? 0) + g.tp.reduce((n, x) => n + (x.size || 0), 0),
          onDon: ung && kiem?.tt === "du" ? () => donDep([ung]) : undefined,
          kiem,
          hanDon,
          onKiem: g.tp.length ? () => tt.kiemBaiDang(k) : undefined,
          dangKiem: kbd.data?.muc?.includes(k) ? "chay" : kbd.data?.cho?.includes(k) ? "cho" : undefined,
          chuaDonDuoc: !!donQ.data && !!choDangQ.data && !ung,
        },
      };
    });
  })();
  const veThe = (m: MucKho, cum?: Cum) => (
    <TheVideo
      key={m.id}
      m={m}
      cum={cum}
      tab={tab}
      chon={cum?.chonBan ? cum.ban.some((b) => chon.has(b.m.id)) : chon.has(m.id)}
      thuTu={ids.indexOf(m.id) + 1}
      onMo={() => datMo(m.id)}
      onMoId={datMo}
      onChon={(on) => datChon(m.id, on)}
    />
  );
  // Số trên tab Hoàn thành / Chờ dọn đếm theo VIDEO (mỗi cụm gốc + thành phẩm một thẻ) cho khớp với số thẻ, ở mọi tab: đang xem tab đó thì đếm từ dữ
  // liệu đang hiện, ở tab khác thì đọc nhẹ danh sách của tab đó; danh sách chưa tải đủ (còn trang sau) thì giữ số mục của server.
  // Chờ dọn không có video đã dọn (dọn rồi thì về Hoàn thành) nên không theo công tắc «Hiện video đã dọn».
  const cdQ = useQuery({
    queryKey: ["kho-ht-cum", "cho_don"],
    enabled: tab !== "cho_don",
    queryFn: ({ signal }) => get<TrangKho>("/api/library?tab=cho_don&limit=300", signal),
    refetchInterval: 60_000,
  });
  const demTheoCum = (t: TabKho, q: typeof htQ) => (tab === t ? (d && !d.has_more ? cacThe.length : null) : q.data && !q.data.has_more ? demCum(q.data.items) : null);
  const soCumTab: Partial<Record<TabKho, number | null>> = { completed: demTheoCum("completed", htQ), cho_don: demTheoCum("cho_don", cdQ) };
  const soCum = soCumTab[tab] ?? null;
  // Việc còn lại của từng video ở Hoàn thành, mỗi video đếm một lần theo đúng nhãn trên thẻ của nó
  const viecCon = { thieu: 0, choDang: 0, chuaKiem: 0 };
  if (tab === "completed")
    for (const { m, cum } of cacThe) {
      if (!cum || m.archived) continue;
      if (cum.kiem?.tt === "thieu") viecCon.thieu++;
      else if (cum.ban.some((b) => b.cho)) viecCon.choDang++;
      else if (cum.kiem?.tt === "chua") viecCon.chuaKiem++;
    }
  const coViecCon = viecCon.thieu + viecCon.choDang + viecCon.chuaKiem > 0;
  // Trang gọi nhiều API song song (vài cái mất 2 đến 3 giây): chỉ kết luận khi đủ dữ liệu, không thì đang tải lại nói "chưa có video nào chờ dọn",
  // "chưa bật việc tự dọn" (16/12/2026, đo trên dữ liệu thật: 13 video đăng đủ, việc tự dọn đang bật)
  const htSan = !!kbd.data && !!choDangQ.data && !!tang.data && !!dangQ.data;
  const donSan = !!donQ.data && !!kbd.data;
  // Tab Thành phẩm: mỗi video đếm một lần theo nhãn trên thẻ của nó, và lượt đăng sớm nhất của các việc đăng có bản sẵn sàng
  const demCho = (l: LoaiCho) => (tpTab ? cacThe.filter((x) => x.cum?.loai === l).length : 0);
  const viecToi = tpTab
    ? viecDang
        .filter((v, i) => v.bat && v.lan_toi != null && hangDang[i]?.data?.ds.some((x) => x.trang_thai === "san_sang" && !daDangDu(x)))
        .sort((x, y) => x.lan_toi! - y.lan_toi!)[0]
    : undefined;
  /** không video nào đủ điều kiện dọn thì nút kiểm chung không có gì để kiểm (server chỉ kiểm video không còn bản chờ đăng) */
  const khongCoGiKiem = !!donQ.data && donQ.data.items.length === 0;
  const dem = d?.counts ?? {};
  const sc = d?.status_counts ?? {};
  const doiKhu = (k: Khu) => {
    setChon(new Set());
    datSp({ tab: k === "source" ? null : k, trang_thai: null });
    setLimit(48);
  };
  const canDon = useCanDon();
  const soSeries = (series.data ?? []).reduce((n, k) => n + k.series.length, 0);

  return (
    <>
      <PageHeader
        title="Kho video"
        sub={
          d ? (
            // 16/12/2026: dòng này từng lặp lại số của tab đang xem (đã có ở cuối hàng lọc); ổ còn trống mới là thứ cần thấy khi quản lý Kho (video vài GB mỗi cái)
            <span title={`Thư mục Kho: ${d.dir}`}>
              {d.o_trong != null ? (
                <span className={d.o_trong < O_TRONG_THAP ? "text-warn" : undefined}>Ổ chứa Kho còn trống {dungLuong(d.o_trong)}</span>
              ) : (
                `Thư mục ${d.dir}`
              )}
            </span>
          ) : undefined
        }
        goiY="Video gốc tải về, thành phẩm sau xử lý, video đã đăng xong (Hoàn thành), video đã loại bỏ. Lấy lại chỗ trống ở Dọn dẹp."
        actions={
          <>
            {gocTab && <NutTenPhim onMo={datMo} />}
            <Button variant="primary" size="md" icon={<Plus className="size-3.5" />} onClick={() => setThem(true)}>
              Thêm bằng link
            </Button>
          </>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Seg value={laTab(khu) && khu !== "cho_don" ? khu : ("" as TabKho)} onChange={doiKhu} size="md" items={TAB.filter((t) => t.value !== "cho_don").map((t) => ({ ...t, count: soCumTab[t.value] ?? dem[t.value] }))} />
        <Seg
          value={khu === "cho_don" ? "don" : laTab(khu) ? ("" as Khu) : khu}
          onChange={doiKhu}
          size="md"
          items={[
            { value: "series" as Khu, label: <span className="inline-flex items-center gap-1.5"><ListVideo className="size-3.5" />Danh sách phát</span>, count: series.data ? soSeries : undefined },
            { value: "links" as Khu, label: <span className="inline-flex items-center gap-1.5"><Link2 className="size-3.5" />Link đã lưu</span> },
            { value: "don" as Khu, label: <span className="inline-flex items-center gap-1.5"><Archive className="size-3.5" />Dọn dẹp</span>, count: canDon.dangDoc ? undefined : canDon.so || undefined },
          ]}
        />
        {khu === "source" && (
          <Seg
            value={status}
            onChange={(v) => datSp({ trang_thai: v || null })}
            items={[
              { value: "", label: "Mọi trạng thái" },
              { value: "todo", label: "Chờ xử lý", count: sc.todo, tone: "accent" },
              { value: "active", label: "Đang xử lý", count: sc.active, tone: "run" },
              { value: "done", label: "Đã xử lý", count: sc.done, tone: "ok" },
              { value: "error", label: "Lỗi", count: sc.error, tone: "err" },
            ]}
          />
        )}
        {khu === "product" && <div className="ml-auto"><HangStudio /></div>}
      </div>

      {khu === "series" ? (
        <DanhSachPhat onMo={datMo} />
      ) : khu === "links" ? (
        <LinkDaLuu />
      ) : khu === "don" ? (
        <DonDep />
      ) : (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <label className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" />
              <input className="o-nhap-nho w-72 pl-8" placeholder="Tìm tiêu đề..." value={tim} onChange={(e) => setTim(e.target.value)} />
            </label>
            <select className="o-nhap-nho" value={platform} onChange={(e) => datSp({ nen_tang: e.target.value || null })} aria-label="Nền tảng">
              <option value="">Mọi nền tảng</option>
              {[...new Set([...(d?.platforms ?? []), ...(platform ? [platform] : [])])].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
            <select className="o-nhap-nho max-w-[240px]" value={channel} onChange={(e) => datSp({ kenh: e.target.value || null })} aria-label="Kênh">
              <option value="">Mọi kênh</option>
              {[...new Set([...(d?.channels ?? []), ...(channel ? [channel] : [])])].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <select className="o-nhap-nho max-w-[260px]" value={quyTrinh} onChange={(e) => datSp({ quy_trinh: e.target.value || null })} aria-label="Quy trình">
              <option value="">Mọi quy trình</option>
              {(dsQt.data ?? []).map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name || w.id}
                </option>
              ))}
              {quyTrinh && quyTrinh !== "khac" && dsQt.data && !dsQt.data.some((w) => w.id === quyTrinh) && <option value={quyTrinh}>Quy trình đã xoá</option>}
              <option value="khac">Khác (không thuộc quy trình nào)</option>
            </select>
            <select className="o-nhap-nho" value={sort} onChange={(e) => datSp({ xep: e.target.value || null })} aria-label="Sắp xếp">
              <option value="">{gocTab ? "Theo thứ tự sẽ chạy" : "Mới thêm trước"}</option>
              {gocTab && <option value="added">Mới thêm trước</option>}
              <option value="title">Theo tên</option>
              <option value="duration">Theo độ dài</option>
              <option value="size">Theo dung lượng</option>
              <option value="status">Theo trạng thái</option>
            </select>
            {(tab === "source" || tab === "completed") && (
              <label className="flex items-center gap-2 text-[12px] text-muted" title="Video đã xoá file để lấy lại dung lượng, vẫn giữ link để quét kênh không tải lại">
                Hiện video đã dọn{dem[tab === "source" ? "source_cleaned" : "cleaned"] != null && ` (${so(dem[tab === "source" ? "source_cleaned" : "cleaned"])})`}
                <Switch size="sm" checked={hienDaDon} label="Hiện video đã dọn" onChange={setHienDaDon} />
              </label>
            )}
            {d && <span className="ml-auto text-[12px] text-subtle">{cumTab && soCum != null ? `${so(soCum)} video (${so(d.tab_total)} mục gốc + thành phẩm) · ${dungLuong(d.tab_bytes)}` : `${so(d.tab_total)} mục · ${dungLuong(d.tab_bytes)}`}</span>}
          </div>
          {tpTab && d?.enabled && cacThe.length > 0 && (
            <Card className="mb-3 space-y-0.5 px-4 py-3 text-[12.5px]">
              <div className="flex flex-wrap items-center gap-1.5 text-muted">
                <span>
                  {so(cacThe.length)} video chờ đăng ({so(cacThe.reduce((n, x) => n + (x.cum?.ban.filter((b) => b.cho).length ?? 0), 0))} bản):
                </span>
                {demCho("chan") > 0 && <Badge tone="warn">{so(demCho("chan"))} cần xem lại</Badge>}
                {demCho("dang") > 0 && <Badge tone="run">{so(demCho("dang"))} đang đăng</Badge>}
                {demCho("luot_toi") > 0 && <Badge tone="run">{so(demCho("luot_toi"))} đăng ở lượt tới</Badge>}
                {demCho("hang") > 0 && <Badge tone="idle">{so(demCho("hang"))} đang xếp hàng</Badge>}
                {demCho("tay") > 0 && <Badge tone="idle">{so(demCho("tay"))} đăng tay</Badge>}
                {demCho("xong") > 0 && <Badge tone="ok">{so(demCho("xong"))} đã đăng, chờ vào Hoàn thành</Badge>}
                {d.has_more && <span className="text-subtle">(tính trên các video đang hiện)</span>}
              </div>
              <div className="text-[11.5px] text-subtle">
                {viecToi ? `Lượt đăng gần nhất: ${viecToi.lan_toi! * 1000 <= Date.now() ? "sắp tới" : gio(viecToi.lan_toi)}, việc «${viecToi.ten}». ` : ""}
                <Link to="/lich?tang=studio" className="underline hover:text-fg">
                  Đổi giờ hoặc thứ tự đăng ở Việc lịch
                </Link>
              </div>
            </Card>
          )}
          {tab === "cho_don" && (
            <Button size="xs" variant="ghost" className="mb-2" icon={<ChevronLeft className="size-3.5" />} onClick={() => doiKhu("don")}>
              Về Dọn dẹp
            </Button>
          )}
          {cumTab && d?.enabled && (
            <Card className="mb-3 flex flex-wrap items-center gap-3 px-4 py-3 text-[12.5px]">
              <div className="min-w-0 flex-1 basis-full space-y-0.5 sm:basis-0">
                {tab === "completed" ? (
                  <div className="flex flex-wrap items-center gap-1.5 text-muted">
                    {!htSan ? "Đang đọc kết quả kiểm bài và hàng chờ đăng..." : coViecCon ? "Chưa dọn được, còn:" : "Không còn video nào chờ kiểm bài."}
                    {htSan && viecCon.thieu > 0 && <Badge tone="err">{so(viecCon.thieu)} video thiếu bài đăng</Badge>}
                    {htSan && viecCon.choDang > 0 && <Badge tone="run">{so(viecCon.choDang)} video chờ đăng nốt Shorts / bản Facebook</Badge>}
                    {htSan && viecCon.chuaKiem > 0 && <Badge tone="idle">{so(viecCon.chuaKiem)} video chưa kiểm bài</Badge>}
                    {htSan && !!d.has_more && coViecCon && <span className="text-subtle">(tính trên các video đang hiện)</span>}
                    {!!soCumTab.cho_don && <span>{so(soCumTab.cho_don)} video đã đăng đủ, đang ở «Dọn dẹp».</span>}
                  </div>
                ) : (
                  <>
                    <div className="text-muted">
                      {!donSan
                        ? "Đang đọc kết quả kiểm bài..."
                        : donDuoc.length
                        ? `${so(donDuoc.length)} video đã lên đủ nền tảng, dọn thì lấy lại khoảng ${dungLuong(donDuoc.reduce((n, c) => n + (c.size || 0), 0))} (giữ link để quét kênh không tải lại).`
                        : "Chưa có video nào chờ dọn: video Hoàn thành được kiểm thấy đủ bài trên mọi nền tảng sẽ vào đây."}
                    </div>
                    {!tang.data ? null : viecDonBat.length ? (
                      <div className="text-[11.5px] text-subtle">
                        Việc «{viecDonBat[0].ten}» đang bật: tự dọn video sau {so(soNgayDon)} ngày ở Hoàn thành{lanToiDon ? `, lần chạy tới ${gio(lanToiDon)}` : ""}. Trước khi dọn, việc này kiểm lại bài trên nền tảng.
                      </div>
                    ) : (
                      <div className="text-[11.5px] text-warn">
                        Chưa bật việc tự dọn: video nằm ở đây tới khi bấm «Dọn dẹp tất cả».{" "}
                        <Link to="/lich?tang=luu_tru" className="underline hover:text-fg">
                          {viecDon.length ? "Bật việc «Dọn video Hoàn thành»" : "Tạo việc dọn ở Việc lịch"}
                        </Link>
                      </div>
                    )}
                  </>
                )}
                <div className="text-[11.5px] text-subtle">
                  {!kbd.data
                    ? ""
                    : kbd.data.dang_chay
                    ? "Đang mở YouTube / TikTok Studio / Facebook để xem bài đã đăng..."
                    : lanKiem
                      ? `Kiểm bài trên nền tảng lần gần nhất ${gio(lanKiem)}.`
                      : "Chưa kiểm bài trên nền tảng."}
                  {kbd.data?.loi && <span className="text-err"> Lần kiểm gần nhất lỗi: {kbd.data.loi}</span>}
                </div>
              </div>
              <Button
                size="xs"
                icon={kbd.data?.dang_chay ? <Xoay nho /> : <ShieldCheck className="size-3.5" />}
                disabled={!!kbd.data?.dang_chay || khongCoGiKiem}
                onClick={() => tt.kiemBaiDang()}
                title={khongCoGiKiem ? "Video nào ở đây cũng còn bản chờ đăng nên nút này chưa có gì để kiểm. Muốn xem bài đã đăng của từng video thì bấm nút kiểm ở thẻ của nó." : "Mở YouTube / TikTok Studio / Meta Business Suite để xem bài của các video Hoàn thành đã lên chưa (chỉ xem, không đăng hay dọn gì). Video thấy đủ bài thì chuyển sang «Dọn dẹp». Video còn bản chưa đăng (ví dụ Shorts) không nằm trong lượt này: bấm nút kiểm ở thẻ của nó."}
              >
                {kbd.data?.dang_chay ? "Đang kiểm trên nền tảng..." : tab === "cho_don" ? "Kiểm tra lại" : "Kiểm tra bài trên nền tảng"}
              </Button>
              {tab === "completed" ? (
                !!soCumTab.cho_don && (
                  <Button size="xs" icon={<ChevronRight className="size-3.5" />} onClick={() => doiKhu("don")}>
                    Dọn {so(soCumTab.cho_don)} video đã đăng đủ
                  </Button>
                )
              ) : (
                <Button size="xs" variant="danger" disabled={!donSan || !donDuoc.length} onClick={() => donDep(donDuoc)}>
                  Dọn dẹp tất cả ({donDuoc.length})
                </Button>
              )}
            </Card>
          )}
          {kho.isPending || (gocTab && choXl.isPending) ? (
            <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6">
              {Array.from({ length: 12 }, (_, i) => (
                <Skeleton key={i} className="aspect-[4/5]" />
              ))}
            </div>
          ) : kho.isError && !d ? (
            <ErrorBox error={kho.error} onRetry={() => kho.refetch()} />
          ) : d && !d.enabled ? (
            <Card>
              <Empty icon={<Archive className="size-8" />} title="Kho đang tắt (LIBRARY=0)" />
            </Card>
          ) : !d?.items.length ? (
            <Card>
              <Empty
                icon={<Archive className="size-8" />}
                title={tab === "cho_don" && !q && !platform && !channel && !quyTrinh ? "Chưa có video nào đã lên đủ nền tảng đang chờ dọn" : "Không có video nào khớp bộ lọc"}
              />
            </Card>
          ) : (
            <>
              {thanhChon}
              {gocTab ? (
                <div className={cn(kho.isPlaceholderData && "opacity-70")}>
                  <MucLucNhom nhom={nhomGoc} />
                  {choXl.isError && !choXl.data && <p className="mb-3 text-[12px] text-warn">Chưa đọc được hàng chờ của các quy trình nên không biết video nào chạy trước: {choXl.error.message}</p>}
                  {nhomGoc.map((n) => (
                    <NhomVideoGoc key={n.khoa} n={n} moHet={moNhom} onMoHet={() => setMoNhom(new Set([...moNhom, n.khoa]))} chon={chon} thuTu={(id) => ids.indexOf(id) + 1} onChon={datNhieu} onMo={datMo} />
                  ))}
                  {d.has_more && <p className="mt-4 text-center text-[12px] text-subtle">Chỉ hiện 500 mục đầu trong {so(d.tab_total)} mục: dùng ô tìm hoặc bộ lọc để thấy phần còn lại.</p>}
                </div>
              ) : loaiTab ? (
                <div className={cn(kho.isPlaceholderData && "opacity-70")}>
                  <LoaiBo items={d.items} hasMore={d.has_more} tong={d.tab_total} onMo={datMo} />
                </div>
              ) : (
                <div className={cn("grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6", kho.isPlaceholderData && "opacity-70")}>
                  {cacThe.map(({ m, cum }) => veThe(m, cum))}
                </div>
              )}
              {!gocTab && !loaiTab && d.has_more && (
                <div className="mt-5 text-center">
                  <Button onClick={() => setLimit((n) => Math.min(500, n + 48))} loading={kho.isFetching}>
                    Xem thêm ({so(d.tab_total - d.items.length)} mục)
                  </Button>
                </div>
              )}
            </>
          )}
        </>
      )}
      <ChiTietKho ds={!laTab(khu) ? [] : gocTab && nhomGoc.length ? nhomGoc.flatMap((n) => n.ds.flatMap((v) => v.phan.map((p) => p.m))) : (d?.items ?? [])} id={mo} onChon={datMo} />
      <ThemLink open={them} onClose={() => setThem(false)} />
    </>
  );
}
