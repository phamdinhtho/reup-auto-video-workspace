// "Khép kín dây chuyền": từ chẩn đoán của server (/api/tang/dieu-phoi) dựng danh sách việc cần làm để một quy trình lớn
// tự chạy đủ vòng Lấy video → Xử lý → Đăng → Dọn kho, rồi làm một lượt sau khi người dùng duyệt.
// Quy tắc an toàn: việc ĐĂNG CÔNG KHAI tạo ra mặc định TẮT, bật thì phải gõ xác nhận; việc khác mặc định bật (người dùng bỏ tick được).
// Khâu chưa tự động mà AutoReup không tự sửa được (server chỉ gợi ý một trang, kiểu `lien_ket`) hiện thành việc "Làm tay" kèm nút mở đúng trang,
// để hộp thoại không báo "không còn gì thiếu" trong khi bảng vẫn ghi "Thiếu 1 khâu".
// Lúc chạy: từng việc có trạng thái riêng (đang làm / xong / lỗi kèm lý do); việc đã xong không bị làm lại khi bấm "Thử lại việc lỗi".
import { useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Archive, CheckCircle2, Clock, Cog, Download, Hand, Pencil, Play, Send, XCircle } from "lucide-react";
import { useDang, useQuanTri, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import { enc, post, put } from "@/lib/api";
import { LichChay, loiLich, type GiaTriLich } from "@/features/LichChay";
import { slugify } from "@/lib/format";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { HE_THONG, KHUNG_GOI_Y, moTaLich, NHAN_CHE_DO, tenViec } from "@/api/viec";
import { laLichQuyTrinh, type QuyTrinhLon, type Tang, type ViecLich } from "@/api/types";
import { cn } from "@/lib/cn";
import { Badge, Button, SkeletonRows, Switch, Xoay } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { HanhDongNut } from "@/features/HanhDongNut";

type Kieu = "tao" | "bat" | "sua" | "tay";
interface DeXuat {
  id: string;
  khau: 0 | 1 | 2 | 3;
  kieu: Kieu;
  nhan: string;
  giaiThich: string;
  tang: Tang;
  congKhai?: boolean;
  /** kiểu "tao": thân yêu cầu tạo việc; "bat"/"sua": việc đang có */
  body?: { loai: string; ten: string; tham_so: Record<string, unknown>; che_do: "khoang" | "hang_ngay"; moi_gio: number; luc: string };
  viec?: ViecLich;
  sua?: Record<string, unknown>;
  /** kiểu "tay": trang người dùng phải mở để tự làm (server gợi ý) */
  href?: string;
  macDinhBat: boolean;
}
type KetQua = { tt: "dang" | "xong" | "loi"; loi?: string };

const ICON_KHAU = [<Download key="1" />, <Cog key="2" />, <Send key="3" />, <Archive key="4" />];
const TEN_KHAU = ["Lấy video vào Kho", "Xử lý video", "Đăng thành phẩm", "Dọn kho"];
const STT_KHAU = ["①", "②", "③", "④"];
const TANG_KHAU: Tang[] = ["luu_tru", "xu_ly", "studio"];
const NEN_TANG_TEN: Record<string, string> = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
const XONG_NHAN: Record<Kieu, string> = { tao: "Đã tạo", bat: "Đã bật", sua: "Đã sửa", tay: "" };

function dungDeXuat(q: QuyTrinhLon, viecLuuTru: ViecLich[]): DeXuat[] {
  const ra: DeXuat[] = [];
  const [k1, k2, k3] = q.khau;
  // ① Lấy video
  for (const h of k1?.hanh_dong ?? []) {
    if (h.kieu === "tao_viec")
      ra.push({
        id: `tao-${h.loai}-${JSON.stringify(h.tham_so)}`,
        khau: 0,
        kieu: "tao",
        tang: h.tang,
        nhan: h.nhan,
        giaiThich: "Tự lấy video mới của kênh nguồn về Kho, chỉ lấy khi Kho sắp hết video chờ; hết video mới thì lấy thêm video cũ.",
        body: { loai: h.loai, ten: h.ten, tham_so: h.tham_so, che_do: "khoang", moi_gio: 3, luc: "08:00" },
        macDinhBat: true,
      });
    if (h.kieu === "sua_viec") {
      const v = k1.viec.find((x) => x.id === h.id) as ViecLich | undefined;
      if (v) ra.push({ id: `sua-${v.id}`, khau: 0, kieu: "sua", tang: h.tang, nhan: `${h.nhan}: «${v.ten}»`, giaiThich: "Kênh hết video mới: lấy tiếp video cũ hơn để Kho không cạn.", viec: v, sua: { tham_so: { ...v.tham_so, tu_bo_sung: true } }, macDinhBat: true });
    }
  }
  for (const v of k1?.viec ?? []) {
    if (!laLichQuyTrinh(v) && !v.bat && (v.loai === "crawl_mot_kenh" || v.loai === "quet_kenh"))
      ra.push({ id: `bat-${v.id}`, khau: 0, kieu: "bat", tang: v.tang, nhan: `Bật «${v.ten}»`, giaiThich: "Việc lấy video của kênh nguồn đang tắt.", viec: v, macDinhBat: true });
  }
  // ② Xử lý
  if (k2 && !k2.tu_dong) {
    const tat = k2.viec.find((v) => !laLichQuyTrinh(v) && v.loai === "chay_quy_trinh" && !v.bat) as ViecLich | undefined;
    if (tat) ra.push({ id: `bat-${tat.id}`, khau: 1, kieu: "bat", tang: "xu_ly", nhan: `Bật «${tat.ten}»`, giaiThich: "Việc chạy quy trình đang tắt nên video trong Kho không tự được xử lý.", viec: tat, macDinhBat: true });
    else
      ra.push({
        id: `tao-xuly-${q.id}`,
        khau: 1,
        kieu: "tao",
        tang: "xu_ly",
        nhan: `Tạo việc chạy quy trình «${q.ten}»`,
        giaiThich: "Xử lý video chưa xử lý trong khung ban đêm; còn ít hơn 2 thành phẩm chờ đăng thì xử lý luôn cả ngoài khung.",
        body: { loai: "chay_quy_trinh", ten: tenViec(q.ten, NHAN_CHE_DO[q.mode ?? ""] ?? ""), tham_so: { workflow_id: q.id, giu_thanh_pham: 2 }, che_do: "khoang", moi_gio: 2, luc: "08:00" },
        macDinhBat: true,
      });
  }
  // ③ Đăng
  for (const h of k3?.hanh_dong ?? []) {
    if (h.kieu === "tao_viec")
      ra.push({
        id: `tao-dang-${q.id}`,
        khau: 2,
        kieu: "tao",
        tang: "studio",
        congKhai: true,
        nhan: "Tạo việc đăng thành phẩm",
        giaiThich: "Đăng CÔNG KHAI 1 thành phẩm mỗi lần lên nơi đăng đã chọn, ban ngày. Tạo ở trạng thái TẮT cho tới khi bạn chắc chắn.",
        body: { loai: h.loai, ten: h.ten, tham_so: { ...h.tham_so }, che_do: "khoang", moi_gio: 4, luc: "08:00" },
        macDinhBat: false,
      });
  }
  for (const v of k3?.viec ?? []) {
    if (!laLichQuyTrinh(v) && v.loai === "dang_thanh_pham" && !v.bat)
      ra.push({ id: `bat-${v.id}`, khau: 2, kieu: "bat", tang: "studio", congKhai: true, nhan: `Bật «${v.ten}»`, giaiThich: "Việc đăng đang tắt: thành phẩm chờ đăng sẽ không tự lên.", viec: v, macDinhBat: false });
  }
  // Khâu chưa tự động mà không có việc nào tự tạo / bật được: server chỉ gợi ý trang để người dùng tự làm
  [k1, k2, k3].forEach((k, i) => {
    if (!k || k.tu_dong || ra.some((d) => d.khau === i)) return;
    const lk = k.hanh_dong.filter((h) => h.kieu === "lien_ket");
    const lyDo = k.ly_do[0] || k.tom_tat || "Khâu này chưa có việc lịch nào đang bật.";
    if (!lk.length) ra.push({ id: `tay-${i}`, khau: i as 0 | 1 | 2, kieu: "tay", tang: TANG_KHAU[i], nhan: lyDo, giaiThich: "Mở chi tiết khâu ở bảng dây chuyền để xem cách xử lý.", macDinhBat: false });
    for (const h of lk)
      ra.push({
        id: `tay-${i}-${h.href}`,
        khau: i as 0 | 1 | 2,
        kieu: "tay",
        tang: TANG_KHAU[i],
        nhan: lyDo,
        giaiThich: "AutoReup không tự làm được bước này: mở đúng trang bằng nút bên phải, làm xong quay lại, dây chuyền tự cập nhật.",
        href: h.href,
        macDinhBat: false,
      });
  });
  // ④ Dọn kho (chung cho mọi quy trình)
  const don = viecLuuTru.filter((v) => v.loai === "don_hoan_thanh");
  if (!don.some((v) => v.bat)) {
    if (don[0]) ra.push({ id: `bat-${don[0].id}`, khau: 3, kieu: "bat", tang: "luu_tru", nhan: `Bật «${don[0].ten}»`, giaiThich: "Không tự dọn thì ổ đĩa đầy dần và vòng dừng ở trạm 1.", viec: don[0], macDinhBat: true });
    else
      ra.push({
        id: "tao-don",
        khau: 3,
        kieu: "tao",
        tang: "luu_tru",
        nhan: "Tạo việc dọn video Hoàn thành sau 1 ngày",
        giaiThich:
          "Xoá file của video Hoàn thành từ 1 ngày trước, GIỮ link để không tải lại. Trước khi dọn luôn mở YouTube / TikTok / Facebook xem bài đã lên đủ chưa; chưa đủ thì giữ lại và cảnh báo.",
        body: { loai: "don_hoan_thanh", ten: tenViec(HE_THONG, "Dọn video Hoàn thành sau 1 ngày"), tham_so: { so_ngay: 1 }, che_do: "hang_ngay", moi_gio: 24, luc: "03:00" },
        macDinhBat: true,
      });
  }
  return ra;
}

/** Lịch gợi ý của một việc sẽ tạo: lịch của đề xuất + khung giờ gợi ý của tầng. */
function lichGoiY(d: DeXuat): GiaTriLich {
  const g = KHUNG_GOI_Y[d.tang];
  return { che_do: d.body?.che_do ?? "khoang", moi_gio: String(d.body?.moi_gio ?? 3), luc: d.body?.luc ?? "08:00", khung_bat: g.bat, khung_tu: g.tu, khung_den: g.den };
}

/** Mô tả lịch theo đúng cách viết của trang Việc lịch. */
const moTa = (l: GiaTriLich) => moTaLich({ loai: "", ...l, moi_gio: Number(l.moi_gio) || 0 } as unknown as ViecLich);

function NoiDung({ q, onClose }: { q: QuyTrinhLon; onClose: () => void }) {
  const tang = useTang();
  const dang = useDang();
  const qt = useQuanTri();
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const tt = useThaoTac();
  const viecLuuTru = tang.data?.find((t) => t.tang === "luu_tru")?.viec ?? [];
  const dxSong = useMemo(() => dungDeXuat(q, viecLuuTru), [q, viecLuuTru]);
  // Chốt danh sách khi bắt đầu làm: dữ liệu làm mới sau mỗi việc không được làm biến mất dòng vừa xong hay dòng lỗi đang cần thử lại
  const [chot, setChot] = useState<DeXuat[] | null>(null);
  const dx = chot ?? dxSong;
  const [chon, setChon] = useState<Record<string, boolean>>({});
  const [bat, setBat] = useState<Record<string, boolean>>({});
  const [kq, setKq] = useState<Record<string, KetQua>>({});
  const [noi, setNoi] = useState<string[]>([]);
  const [dangLam, setDangLam] = useState(false);
  // Lịch người dùng chỉnh lại trước khi tạo (không có = lịch gợi ý) và dòng đang mở ô chỉnh lịch
  const [lichRieng, setLichRieng] = useState<Record<string, GiaTriLich>>({});
  const [moLich, setMoLich] = useState<string | null>(null);
  // Việc đã tạo / bật thành công (theo mã đề xuất), để sau khi xong mời "Chạy ngay khâu ①"
  const [viecXong, setViecXong] = useState<Record<string, ViecLich>>({});
  const [daChayNgay, setDaChayNgay] = useState(false);
  const noiDang = dang.data?.dich ?? [];
  const oDia = qt.data?.he_thong.find((h) => h.ma === "o_dia");
  const lichTao = (d: DeXuat) => lichRieng[d.id] ?? lichGoiY(d);
  const lichCua = (d: DeXuat): string | null => (d.kieu === "tao" && d.body ? moTa(lichTao(d)) : d.viec ? moTaLich(d.viec) : null);

  const lamDuoc = (d: DeXuat) => d.kieu !== "tay";
  const daXong = (d: DeXuat) => kq[d.id]?.tt === "xong";
  const duocChon = (d: DeXuat) => lamDuoc(d) && !daXong(d) && (chon[d.id] ?? true);
  const batNgay = (d: DeXuat) => bat[d.id] ?? d.macDinhBat;
  const canLam = dx.filter(duocChon);
  const tongLamDuoc = dx.filter(lamDuoc).length;
  const soTay = dx.filter((d) => d.kieu === "tay").length;
  const soXong = dx.filter(daXong).length;
  const soLoi = dx.filter((d) => kq[d.id]?.tt === "loi").length;
  const thieuNoi = dx.some((d) => d.kieu === "tao" && d.congKhai && duocChon(d)) && !noi.length;
  const lichSai = dx.find((d) => d.kieu === "tao" && duocChon(d) && loiLich(lichTao(d)));
  // Khâu ① vừa được tạo / bật xong: mời chạy ngay để có video luôn, khỏi chờ tới lượt đầu theo lịch
  const viecKhau1 = Object.entries(viecXong).find(([id]) => dx.find((d) => d.id === id)?.khau === 0)?.[1];
  const xongHet = !dangLam && soXong > 0 && soLoi === 0 && !canLam.length;
  // Nơi đăng trùng tên quy trình / kênh nguồn lên đầu (chỉ gợi ý, không chọn sẵn: đăng công khai phải do người dùng chọn)
  const goc = slugify(`${q.ten} ${q.kenh.join(" ")}`, 400);
  const khopTen = (ten: string) => {
    const s = slugify(ten);
    return s.length >= 4 && goc.includes(s);
  };
  const noiXep = [...noiDang].sort((a, b) => Number(khopTen(b.ten)) - Number(khopTen(a.ten)));

  const lam = async () => {
    const viec = canLam;
    if (!viec.length || thieuNoi || lichSai) return;
    setMoLich(null);
    const batCongKhai = viec.filter((d) => d.congKhai && batNgay(d));
    if (batCongKhai.length) {
      const ok = await confirm({
        title: "Bật việc ĐĂNG CÔNG KHAI?",
        body: "Thành phẩm của quy trình này sẽ tự đăng công khai theo lịch. Bài đã lên rất khó thu hồi. Chỉ bật khi đã chạy thử ở trang Reels và chắc chắn đúng kênh.",
        confirm: "Bật đăng tự động",
        danger: true,
        typeToConfirm: "ĐĂNG",
      });
      if (!ok) return;
    }
    setChot(dx);
    setDangLam(true);
    let ok = 0;
    for (const d of viec) {
      setKq((o) => ({ ...o, [d.id]: { tt: "dang" } }));
      try {
        let v: ViecLich | undefined = d.viec;
        if (d.kieu === "tao" && d.body) {
          const l = lichTao(d);
          const tham_so = d.congKhai ? { ...d.body.tham_so, dich_ids: noi } : d.body.tham_so;
          v = await post<ViecLich>(`/api/tang/${d.tang}/viec`, { ...d.body, tham_so, bat: batNgay(d), ...l, moi_gio: Number(l.moi_gio) });
        } else if (d.kieu === "bat" && d.viec) {
          await put(`/api/tang/${d.tang}/viec/${enc(d.viec.id)}`, { bat: true });
        } else if (d.kieu === "sua" && d.viec && d.sua) {
          await put(`/api/tang/${d.tang}/viec/${enc(d.viec.id)}`, d.sua);
        }
        ok++;
        setKq((o) => ({ ...o, [d.id]: { tt: "xong" } }));
        if (v?.id) setViecXong((o) => ({ ...o, [d.id]: v! }));
      } catch (e) {
        setKq((o) => ({ ...o, [d.id]: { tt: "loi", loi: e instanceof Error ? e.message : String(e) } }));
      }
    }
    setDangLam(false);
    for (const k of ["tang", "dieu-phoi", "chu-y"]) qc.invalidateQueries({ queryKey: [k] });
    if (ok === viec.length) {
      toast(`Đã khép kín «${q.ten}»: ${ok} việc đã tạo / bật${soTay ? ` · còn ${soTay} việc cần làm tay` : ""}`, "ok");
      // Còn việc làm tay hoặc vừa có việc khâu ① (mời chạy ngay) thì giữ hộp thoại để người dùng thấy bước tiếp theo
      if (!soTay && !viec.some((d) => d.khau === 0)) onClose();
    } else toast(`Xong ${ok}/${viec.length} việc, ${viec.length - ok} việc lỗi: xem lý do ở từng dòng rồi thử lại`, "err");
  };

  if (tang.isPending || dang.isPending) return <SkeletonRows n={4} />;

  if (!dx.length)
    return (
      <div className="flex items-start gap-3 rounded-lg border border-ok/30 bg-ok/8 p-4 text-[13px]">
        <CheckCircle2 className="mt-0.5 size-5 text-ok" />
        <div>
          <div className="font-medium text-fg">Không còn việc lịch nào thiếu</div>
          <p className="mt-1 text-muted">
            Ba khâu của quy trình và việc dọn kho đều đã có việc lịch. Nếu dây chuyền vẫn báo «Đang chờ», lý do nằm ở dữ liệu (kênh hết video, thành phẩm chưa đủ điều kiện...), xem chi tiết từng khâu.
          </p>
        </div>
      </div>
    );

  return (
    <div className="space-y-4">
      {oDia && oDia.trang_thai !== "ok" && (
        <div className="flex items-start gap-2.5 rounded-lg border border-warn/30 bg-warn/8 px-3 py-2.5 text-[12.5px]">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warn" />
          <span>
            {oDia.ten}: <b>{oDia.chi_tiet}</b>. Bật lấy video tự động khi ổ gần đầy có thể làm tải video lỗi; nên bật cả việc dọn kho.
          </span>
        </div>
      )}
      {xongHet && (
        <div className="flex items-start gap-3 rounded-lg border border-ok/30 bg-ok/8 p-3.5">
          <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-ok" />
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-medium text-fg">Đã khép kín: {soXong} việc đã tạo / bật</div>
            <p className="mt-0.5 text-[12px] leading-5 text-muted">
              {viecKhau1
                ? `Khâu ① sẽ tự chạy theo lịch (${moTaLich(viecKhau1)}). Muốn có video trong Kho ngay thì chạy khâu ① luôn bây giờ.`
                : "Các khâu sẽ tự chạy theo lịch của từng việc."}
              {soTay ? ` Còn ${soTay} việc cần làm tay bên dưới.` : ""}
            </p>
          </div>
          {viecKhau1 &&
            (daChayNgay ? (
              <span className="inline-flex shrink-0 items-center gap-1.5 text-[12.5px] font-medium text-ok">
                <CheckCircle2 className="size-4" /> Đã xếp chạy ngay
              </span>
            ) : (
              <Button
                size="sm"
                variant="primary"
                className="shrink-0"
                icon={<Play className="size-3.5" />}
                onClick={async () => {
                  const r = await tt.chayViecNgay(viecKhau1);
                  if (r !== undefined) setDaChayNgay(true);
                }}
              >
                Chạy ngay khâu ①
              </Button>
            ))}
        </div>
      )}
      {[0, 1, 2, 3].map((k) => {
        const ds = dx.filter((d) => d.khau === k);
        const khau = q.khau[k];
        const tuDong = k < 3 ? !!khau?.tu_dong : !ds.length;
        return (
          <section key={k} className="rounded-lg border border-line">
            <header className="flex items-center gap-2.5 border-b border-line px-3.5 py-2.5">
              <span className="text-[13px] text-subtle">{STT_KHAU[k]}</span>
              <span className="text-muted [&>svg]:size-4">{ICON_KHAU[k]}</span>
              <span className="text-[13px] font-semibold">{TEN_KHAU[k]}</span>
              <Badge tone={tuDong ? "ok" : "warn"} dot className="ml-auto">
                {tuDong ? "Đã tự động" : "Chưa tự động"}
              </Badge>
            </header>
            {!ds.length ? (
              <div className="flex items-center gap-2 px-3.5 py-3 text-[12.5px] text-muted">
                <CheckCircle2 className="size-4 text-ok" /> {k === 3 ? "Đã có việc dọn kho đang bật, không cần thêm gì" : "Khâu này đã tự động, không cần thêm gì"}
              </div>
            ) : (
              <ul className="divide-y divide-line">
                {ds.map((d) => {
                  const r = kq[d.id];
                  const khoa = dangLam || r?.tt === "xong";
                  const lich = lichCua(d);
                  if (d.kieu === "tay")
                    return (
                      <li key={d.id} className="flex items-start gap-3 bg-warn/5 px-3.5 py-3">
                        <Hand className="mt-0.5 size-4 shrink-0 text-warn" aria-hidden />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2 text-[13px] font-medium text-fg">
                            {d.nhan}
                            <Badge tone="warn">Làm tay</Badge>
                          </div>
                          <p className="mt-0.5 text-[12px] leading-5 text-muted">{d.giaiThich}</p>
                        </div>
                        {d.href && (
                          <div className="shrink-0">
                            <HanhDongNut h={{ kieu: "lien_ket", nhan: khau?.hanh_dong.find((h) => h.kieu === "lien_ket" && h.href === d.href)?.nhan ?? "Mở trang", href: d.href }} onTao={() => {}} onSua={() => {}} />
                          </div>
                        )}
                      </li>
                    );
                  return (
                    <li key={d.id} className={cn("px-3.5 py-3", !duocChon(d) && !r && "opacity-60", r?.tt === "xong" && "bg-ok/5", r?.tt === "loi" && "bg-err/5")}>
                      <div className="flex items-start gap-3">
                        <input
                          type="checkbox"
                          className="mt-1 accent-[var(--btn)]"
                          checked={r?.tt === "xong" || (chon[d.id] ?? true)}
                          disabled={khoa}
                          onChange={(e) => setChon((o) => ({ ...o, [d.id]: e.target.checked }))}
                          aria-label={d.nhan}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2 text-[13px] font-medium text-fg">
                            {d.nhan}
                            {d.congKhai && <Badge tone="err">Công khai</Badge>}
                          </div>
                          <p className="mt-0.5 text-[12px] leading-5 text-muted">{d.giaiThich}</p>
                          {lich &&
                            (d.kieu === "tao" && !khoa ? (
                              <button
                                type="button"
                                onClick={() => setMoLich(moLich === d.id ? null : d.id)}
                                title="Chỉnh lịch trước khi tạo"
                                className={cn(
                                  "mt-1.5 inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11.5px] transition-colors",
                                  loiLich(lichTao(d))
                                    ? "border-err/50 text-err"
                                    : moLich === d.id
                                      ? "border-accent/50 bg-accent-soft text-accent-fg"
                                      : "border-line bg-surface-2 text-muted hover:border-line-strong hover:text-fg",
                                )}
                              >
                                <Clock className="size-3" /> {lich}
                                {lichRieng[d.id] && <span className="text-subtle">· đã chỉnh</span>}
                                <Pencil className="size-3 opacity-70" />
                              </button>
                            ) : (
                              <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2 py-0.5 text-[11.5px] text-muted" title={d.kieu === "tao" ? "Lịch của việc đã tạo (sửa ở trang Việc lịch)" : "Lịch hiện có của việc"}>
                                <Clock className="size-3" /> {lich}
                              </div>
                            ))}
                          {moLich === d.id && d.kieu === "tao" && !khoa && (
                            <div className="mt-2 space-y-2.5 rounded-lg border border-line bg-surface-2/60 p-3">
                              <LichChay key={lichRieng[d.id] ? "rieng" : "goi-y"} v={lichTao(d)} onChange={(l) => setLichRieng((o) => ({ ...o, [d.id]: l }))} />
                              <div className="flex items-center gap-2 border-t border-line pt-2.5">
                                <span className="mr-auto text-[11.5px] text-subtle">Đến hạn ngoài khung giờ thì dời tới lúc khung mở; sửa lại được sau ở trang Việc lịch.</span>
                                {lichRieng[d.id] && (
                                  <Button
                                    size="xs"
                                    variant="ghost"
                                    onClick={() =>
                                      setLichRieng((o) => {
                                        const n = { ...o };
                                        delete n[d.id];
                                        return n;
                                      })
                                    }
                                  >
                                    Về lịch gợi ý
                                  </Button>
                                )}
                                <Button size="xs" variant="secondary" disabled={!!loiLich(lichTao(d))} onClick={() => setMoLich(null)}>
                                  Xong
                                </Button>
                              </div>
                            </div>
                          )}
                          {r?.tt === "loi" && <p className="mt-1.5 text-[12px] leading-5 text-err">Lỗi: {r.loi}</p>}
                          {d.kieu === "tao" && d.congKhai && duocChon(d) && (
                            <div className="mt-2.5 space-y-1.5">
                              <div className="text-[12px] font-medium text-muted">Nơi đăng (mỗi nền tảng một nơi)</div>
                              <div className="grid grid-cols-2 gap-1.5">
                                {noiXep.map((n) => {
                                  const on = noi.includes(n.id);
                                  return (
                                    <label key={n.id} className={cn("flex cursor-pointer items-center gap-2 rounded-md border px-2.5 py-1.5 text-[12px]", on ? "border-accent/50 bg-accent-soft" : "border-line bg-surface-2")}>
                                      <input
                                        type="checkbox"
                                        className="accent-[var(--btn)]"
                                        checked={on}
                                        disabled={khoa}
                                        onChange={(e) =>
                                          setNoi((l) => {
                                            const khac = l.filter((x) => x !== n.id && noiDang.find((z) => z.id === x)?.nen_tang !== n.nen_tang);
                                            return e.target.checked ? [...khac, n.id] : l.filter((x) => x !== n.id);
                                          })
                                        }
                                      />
                                      <span className="text-subtle">{NEN_TANG_TEN[n.nen_tang] ?? n.nen_tang}</span>
                                      <span className="truncate">{n.ten}</span>
                                      {khopTen(n.ten) && <span className="ml-auto shrink-0 text-[11px] font-medium text-accent-fg">trùng tên</span>}
                                    </label>
                                  );
                                })}
                              </div>
                              {!noi.length && <p className="text-[11.5px] text-warn">Chọn ít nhất một nơi đăng, hoặc bỏ tick việc này nếu chưa muốn tạo.</p>}
                            </div>
                          )}
                        </div>
                        <div className="flex shrink-0 flex-col items-end gap-1.5">
                          {r?.tt === "dang" && (
                            <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-run">
                              <Xoay nho /> Đang làm
                            </span>
                          )}
                          {r?.tt === "xong" && (
                            <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-ok">
                              <CheckCircle2 className="size-3.5" /> {XONG_NHAN[d.kieu]}
                            </span>
                          )}
                          {r?.tt === "loi" && (
                            <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-err">
                              <XCircle className="size-3.5" /> Lỗi
                            </span>
                          )}
                          {d.kieu === "tao" && r?.tt !== "xong" && (
                            <label className="flex items-center gap-2 text-[12px] text-muted">
                              Bật ngay
                              <Switch size="sm" checked={batNgay(d)} onChange={(v) => setBat((o) => ({ ...o, [d.id]: v }))} label="Bật ngay sau khi tạo" danger={d.congKhai} disabled={!duocChon(d) || khoa} />
                            </label>
                          )}
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        );
      })}
      <div className="sticky -bottom-4 -mx-4 -mb-4 flex items-center gap-2 border-t border-line bg-surface px-4 py-3 sm:-mx-5 sm:px-5">
        <span className={cn("mr-auto text-[12px]", thieuNoi ? "text-warn" : lichSai ? "text-err" : "text-muted")}>
          {dangLam
            ? `Đang làm ${soXong + soLoi + 1}/${soXong + soLoi + canLam.length}...`
            : thieuNoi
              ? "Chọn nơi đăng cho việc đăng (hoặc bỏ tick việc đó) để tiếp tục"
              : lichSai
                ? `Lịch của «${lichSai.nhan}»: ${loiLich(lichTao(lichSai))}`
                : soXong || soLoi
                ? `Đã xong ${soXong} việc${soLoi ? ` · ${soLoi} việc lỗi` : ""}${soTay ? ` · còn ${soTay} việc cần làm tay` : ""}`
                : tongLamDuoc
                  ? `${canLam.length}/${tongLamDuoc} việc sẽ được tạo / bật${soTay ? ` · ${soTay} việc cần làm tay` : ""}`
                  : `${soTay} việc cần làm tay: AutoReup không tự sửa được`}
        </span>
        <Button variant="ghost" onClick={onClose} disabled={dangLam}>
          {(soXong && !canLam.length) || !tongLamDuoc ? "Đóng" : "Để sau"}
        </Button>
        {(canLam.length > 0 || dangLam || (tongLamDuoc > 0 && !soXong && !soLoi)) && (
          <Button variant="primary" loading={dangLam} disabled={!canLam.length || thieuNoi || !!lichSai} onClick={lam}>
            {soLoi && !dangLam ? `Thử lại ${canLam.length} việc` : "Khép kín dây chuyền"}
          </Button>
        )}
      </div>
    </div>
  );
}

export function HopThoaiKhepKin({ q, onClose }: { q: QuyTrinhLon | null; onClose: () => void }) {
  return (
    <Dialog open={!!q} onClose={onClose} sticky size="lg" title={q ? `Khép kín dây chuyền: ${q.ten}` : ""} sub="Các việc còn thiếu để quy trình tự chạy đủ vòng. Bỏ tick việc bạn chưa muốn làm; việc «Làm tay» cần bạn mở trang tương ứng.">
      {q && <NoiDung key={q.id} q={q} onClose={onClose} />}
    </Dialog>
  );
}
