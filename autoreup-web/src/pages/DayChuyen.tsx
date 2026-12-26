// Dây chuyền khép kín: mỗi quy trình lớn một hàng, ba khâu Lấy video → Xử lý → Đăng, cột Dự trữ (đủ dùng bao nhiêu ngày + cân bằng xử lý / đăng) và mức tự động.
// Bấm hàng mở ngăn chi tiết: lý do từng khâu, gợi ý sửa của server, việc lịch của khâu (bật / chạy / sửa), nút Khép kín.
// 29/11/2026 (người dùng: "làm nhóm 1 cho trang dây chuyền"): ô khâu chỉ còn trạng thái + số (lý do là chú thích khi rê chuột), điểm nghẽn của hàng có nút xử lý
// một chạm, ảnh đại diện nơi đăng, cột Dự trữ, tiêu đề cột dính khi cuộn, sắp xếp "cần xem trước / sắp cạn / tên" (nhớ ở localStorage).
// 09/12/2026 (người dùng: "trạng thái đang gặp vấn đề"): điểm nghẽn lấy từ server (`q.nghen`), khâu Xử lý của quy trình tạm dừng ghi "Tạm dừng".
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { ArrowRight, ChevronRight, Link2, Play, Plus, RotateCcw, Workflow } from "lucide-react";
import { useDang, useDieuPhoi, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import { laLichQuyTrinh, type HanhDong, type Khau, type NoiDang, type QuyTrinhLon, type Tang, type ViecLich } from "@/api/types";
import { cn } from "@/lib/cn";
import { docLuu, ghiLuu } from "@/lib/clipboard";
import { gio, so } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, Meter, PageHeader, Seg, SkeletonRows, Tag, Xoay } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { NHAN_KHAU, TONE_BORDER_L, TONE_TEXT, toneKhau, type Tone } from "@/components/ui/tone";
import { VongKhepKin } from "@/components/VongKhepKin";
import { AnhNoiDang } from "@/features/AnhNoiDang";
import { DongViec } from "@/features/DongViec";
import { HanhDongNut } from "@/features/HanhDongNut";
import { HopThoaiViec, type MauViec } from "@/features/HopThoaiViec";
import { HopThoaiKhepKin } from "@/features/KhepKin";

type Loc = "tat_ca" | "loi" | "cho" | "tot";
type Xep = "can_xem" | "sap_can" | "ten";
const KHOA_XEP = "autoreup-web-day-chuyen-xep";
const HANG_TT: Record<QuyTrinhLon["trang_thai"], number> = { loi: 0, cho: 1, tot: 2 };

function SoKhau({ k }: { k: Khau }) {
  const s = k.so as Record<string, number>;
  const o: { n: number; nhan: string; tone?: string }[] =
    k.ma === "lay_video"
      ? [
          { n: s.con_cho, nhan: "chờ xử lý" },
          { n: s.luu_gan, nhan: "vừa lưu" },
        ]
      : k.ma === "xu_ly"
        ? [
            { n: s.cho, nhan: "chờ" },
            { n: s.xong, nhan: "xong" },
            ...(s.loi ? [{ n: s.loi, nhan: "lỗi", tone: "text-err" }] : []),
          ]
        : [
            { n: s.cho_dang, nhan: "chờ đăng" },
            ...(s.dang_dang ? [{ n: s.dang_dang, nhan: "đang đăng", tone: "text-run" }] : []),
            ...(s.chua_du ? [{ n: s.chua_du, nhan: "chưa đủ", tone: "text-warn" }] : []),
            ...(s.loi_dang ? [{ n: s.loi_dang, nhan: "lỗi", tone: "text-err" }] : []),
          ];
  return (
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
      {o.map((x) => (
        <span key={x.nhan} className="text-[12px] text-muted">
          <b className={cn("so text-[15px] font-semibold text-fg", x.tone)}>{so(x.n ?? 0)}</b> {x.nhan}
        </span>
      ))}
    </div>
  );
}

// Khâu đang chạy ngay lúc này: Xử lý theo cờ của quy trình / khâu, Đăng khi có video đang đăng, khâu nào cũng tính khi một việc lịch của nó đang chạy.
const NHAN_CHAY: Record<Khau["ma"], string> = { lay_video: "Đang lấy video", xu_ly: "Đang xử lý", dang: "Đang đăng" };
function khauDangChay(k: Khau, q: QuyTrinhLon): boolean {
  if (k.ma === "xu_ly" && (q.dang_chay || k.so.dang_chay === true)) return true;
  if (k.ma === "dang" && Number(k.so.dang_dang) > 0) return true;
  return k.viec.some((v) => (laLichQuyTrinh(v) ? v.dang_chay : v.lan_cuoi?.trang_thai === "chay"));
}
const coKhauChay = (q: QuyTrinhLon) => q.khau.some((k) => khauDangChay(k, q));
/** Khâu Xử lý của quy trình đang tạm dừng (server từ 09/12/2026 ghi `so.tam_dung`). */
const tamDung = (k: Khau) => k.ma === "xu_ly" && k.so.tam_dung === true;
const nhanKhau = (k: Khau, chay: boolean) => (chay ? NHAN_CHAY[k.ma] : tamDung(k) ? "Tạm dừng" : NHAN_KHAU[k.trang_thai]);

/** Lưới cột của bảng (tiêu đề và từng hàng dùng chung), chỉ từ xl (bảng cần ~880px). Hẹp hơn (điện thoại, máy tính bảng, 07/12/2026) mỗi quy trình là
 * một thẻ 3 cột: tên cả hàng, 3 khâu, rồi Dự trữ (2 cột) + Tự động; tiêu đề cột ẩn, mỗi ô khâu tự ghi tên khâu (`NHAN_KHAU_NGAN`). */
const LUOI = "grid-cols-3 xl:grid-cols-[minmax(200px,1.1fr)_repeat(3,minmax(0,1fr))_180px_128px]";
const NHAN_KHAU_NGAN: Record<Khau["ma"], string> = { lay_video: "① Lấy video", xu_ly: "② Xử lý", dang: "③ Đăng" };

/** Ô một khâu: trạng thái + số (lý do / tóm tắt là chú thích khi rê chuột). Khâu là ĐIỂM NGHẼN của hàng thì có nhãn và nút xử lý một chạm (gợi ý đầu tiên của
 * server). Khâu Đăng hiện ảnh đại diện các nơi đăng của việc đăng đang bật. */
function OKhau({ k, chay, nghen, noiDang, onTao, onSua }: { k: Khau; chay: boolean; nghen: boolean; noiDang: NoiDang[]; onTao: (h: Extract<HanhDong, { kieu: "tao_viec" }>) => void; onSua: (h: Extract<HanhDong, { kieu: "sua_viec" }>) => void }) {
  const tone = chay ? "run" : toneKhau(k.trang_thai);
  const goiY = k.trang_thai !== "tot" && k.ly_do.length ? k.ly_do.join("\n") : k.tom_tat;
  const h = nghen ? k.hanh_dong[0] : undefined;
  return (
    // Nền surface-2 (không tô màu run): huy hiệu "đang chạy" đã có nền run riêng, chồng thêm nền run làm chữ dưới ngưỡng tương phản (đo 28/11/2026: 4,25:1)
    <div title={goiY} className={cn("min-w-0 border-l-2 pl-3", TONE_BORDER_L[tone], (chay || nghen) && "-my-1.5 rounded-r-md bg-surface-2 py-1.5 pr-2")}>
      <div className="nhan-nho mb-1 xl:hidden">{NHAN_KHAU_NGAN[k.ma]}</div>
      <div className="mb-1 flex flex-wrap items-center gap-1.5">
        <Badge tone={tone} dot spin={chay} className={cn(chay && "font-semibold")}>
          {nhanKhau(k, chay)}
        </Badge>
        {nghen && <span className={cn("text-[11px] font-semibold", k.trang_thai === "loi" ? "text-err" : "text-warn")}>Điểm nghẽn</span>}
        {!k.tu_dong && !nghen && <Tag title="Khâu này chưa có việc lịch nào đang bật">Chưa tự động</Tag>}
      </div>
      <SoKhau k={k} />
      {noiDang.length > 0 && (
        <div className="mt-1.5 flex items-center -space-x-1.5" aria-label={`Nơi đăng: ${noiDang.map((d) => d.ten).join(", ")}`}>
          {noiDang.slice(0, 5).map((d) => (
            <span key={d.id} title={d.ten} className="rounded-full ring-2 ring-surface">
              <AnhNoiDang id={d.id} ten={d.ten} anhLuc={d.anh_luc} className="size-5" />
            </span>
          ))}
          {noiDang.length > 5 && <span className="so pl-2.5 text-[11px] text-muted">+{noiDang.length - 5}</span>}
        </div>
      )}
      {h && (
        // nút của điểm nghẽn: không để cú bấm mở ngăn chi tiết của hàng; ô hẹp thì chữ trong nút xuống dòng thay vì tràn ra ngoài
        <div
          className="mt-1.5 [&>*]:h-auto [&>*]:min-h-7 [&>*]:max-w-full [&>*]:py-1 [&>*]:text-left [&>*]:whitespace-normal"
          onClick={(e) => e.stopPropagation()}
          onKeyDown={(e) => e.stopPropagation()}
        >
          <HanhDongNut h={h} onTao={onTao} onSua={onSua} />
        </div>
      )}
    </div>
  );
}

const soNgay = (x: number) => String(Math.round(x * 10) / 10).replace(".", ",");

/** Số ngày còn đủ dùng theo nhịp lịch: `con` video / thành phẩm chia `moiNgay`; null khi khâu đó không tự chạy (nhịp 0). */
const duNgay = (con: number, moiNgay: number): number | null => (moiNgay > 0 ? con / moiNgay : null);
const toneNgay = (n: number | null): Tone => (n == null ? "idle" : n < 1 ? "err" : n < 2 ? "warn" : "ok");

/** `tp_xam`: đăng nhanh hơn xử lý thì thành phẩm vừa xong là được đăng, Chờ đăng luôn gần 0 ngày mà không phải lỗi (09/12/2026, người dùng: "đổi sang màu
 * xám cho chờ đăng"), nên tô xám và không tính vào `it_nhat` (sắp xếp "Sắp cạn trước"). */
function duTru(q: QuyTrinhLon) {
  const so_ = (ma: Khau["ma"], khoa: string) => Number(q.khau.find((k) => k.ma === ma)?.so[khoa] ?? 0);
  const n = q.nhip;
  const kho = n ? duNgay(so_("lay_video", "con_cho"), n.xu_ly) : null;
  const tp = n ? duNgay(so_("dang", "cho_dang"), n.dang) : null;
  const tp_xam = !!n && n.dang > n.xu_ly;
  const ngan = [kho, tp_xam ? null : tp].filter((x): x is number => x != null);
  return { kho, tp, tp_xam, it_nhat: ngan.length ? Math.min(...ngan) : null };
}

function DongNgay({ nhan, n, goiY, xam }: { nhan: string; n: number | null; goiY: string; xam?: boolean }) {
  // xám dùng `text-subtle` (màu chữ phụ, đạt 4,5:1), KHÔNG `text-idle`: màu idle cho chấm trạng thái, chữ ở giao diện sáng chỉ 3,95:1 (đo 09/12/2026)
  const mau = xam ? "text-subtle" : TONE_TEXT[toneNgay(n)];
  return (
    <div className="flex items-baseline justify-between gap-2 text-[12px]" title={goiY}>
      <span className="text-muted">{nhan}</span>
      {n == null ? (
        <span className="text-subtle">–</span>
      ) : (
        <span className={mau}>
          <b className="so text-[13.5px] font-semibold">{n >= 10 ? Math.round(n) : soNgay(n)}</b> ngày
        </span>
      )}
    </div>
  );
}

/** Cột Dự trữ: đủ dùng bao nhiêu ngày (video chờ xử lý, thành phẩm chờ đăng) và thanh cân bằng nhịp xử lý / đăng theo lịch. */
function ODuTru({ q }: { q: QuyTrinhLon }) {
  const n = q.nhip;
  const d = duTru(q);
  if (!n) return <span className="text-[12px] text-subtle">–</span>;
  const xl = q.khau.find((k) => k.ma === "xu_ly");
  const khongXuLy = xl && tamDung(xl) ? "Quy trình đang tạm dừng: không xử lý video nào cho tới khi bấm Chạy tiếp" : "Quy trình không tự xử lý theo lịch";
  const max = Math.max(n.xu_ly, n.dang, 0.1);
  const don = n.xu_ly > n.dang + 0.5;
  const giaiThich =
    `Theo lịch: xử lý ~${soNgay(n.xu_ly)}/ngày · đăng ~${soNgay(n.dang)}/ngày${n.dang_chung ? " (việc đăng chung cho nhiều quy trình)" : ""}. ` +
    (don
      ? `Xử lý nhanh hơn đăng: thành phẩm dồn ~${soNgay(n.xu_ly - n.dang)}/ngày tới giới hạn chờ đăng rồi quy trình tạm dừng xử lý video mới. Tăng số lần đăng hoặc thưa lịch xử lý.`
      : "Số tối đa theo lịch; máy chạy một quy trình một lúc, giới hạn tồn Kho và ổ đĩa có thể làm thấp hơn.");
  return (
    <div className="space-y-1">
      <DongNgay nhan="Video chờ" n={d.kho} goiY={d.kho == null ? khongXuLy : `Video chờ xử lý đủ cho khoảng ${soNgay(d.kho)} ngày xử lý theo lịch`} />
      <DongNgay
        nhan="Chờ đăng"
        n={d.tp}
        xam={d.tp_xam}
        goiY={
          d.tp == null
            ? "Không có việc đăng nào đang bật cho quy trình"
            : !d.tp_xam
              ? `Thành phẩm chờ đăng đủ cho khoảng ${soNgay(d.tp)} ngày đăng theo lịch`
              : n.xu_ly > 0
                ? `Đăng nhanh hơn xử lý (đăng ~${soNgay(n.dang)}/ngày, xử lý ~${soNgay(n.xu_ly)}/ngày): thành phẩm vừa xong là được đăng nên số này luôn gần 0, không phải lỗi. Số bài mỗi ngày theo nhịp xử lý.`
                : `${khongXuLy} nên không có thành phẩm mới để đăng (xem khâu Xử lý).`
        }
      />
      <div className="space-y-0.5 pt-1" title={giaiThich}>
        <div className="flex items-center gap-1.5">
          <span className="w-9 text-[11px] text-subtle">Xử lý</span>
          <Meter value={n.xu_ly / max} tone={don ? "warn" : "accent"} className="flex-1" />
          <span className="so w-7 text-right text-[11px] text-muted">{soNgay(n.xu_ly)}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-9 text-[11px] text-subtle">Đăng</span>
          <Meter value={n.dang / max} tone="ok" className="flex-1" />
          <span className="so w-7 text-right text-[11px] text-muted">{soNgay(n.dang)}</span>
        </div>
      </div>
    </div>
  );
}

/** Khâu nghẽn của hàng: server quyết định (`q.nghen`, từ 09/12/2026: Lỗi trước Đang chờ, cùng mức thì khâu GẦN ĐẦU RA trước vì video tồn làm đệm cho
 * khâu đứng trước, không tính khâu đang chạy). Server cũ chưa có trường thì dùng luật cũ: khâu đầu tiên Lỗi, không có thì khâu đầu tiên Đang chờ. */
const khauNghen = (q: QuyTrinhLon): Khau["ma"] | null =>
  q.nghen !== undefined
    ? q.nghen
    : ((q.khau.find((k) => k.trang_thai === "loi" && !khauDangChay(k, q)) ?? q.khau.find((k) => k.trang_thai === "cho" && !khauDangChay(k, q)))?.ma ?? null);

function HangQuyTrinh({ q, noiDang, onMo, onKhepKin, onTao, onSua }: {
  q: QuyTrinhLon;
  noiDang: NoiDang[];
  onMo: () => void;
  onKhepKin: () => void;
  onTao: (h: Extract<HanhDong, { kieu: "tao_viec" }>) => void;
  onSua: (h: Extract<HanhDong, { kieu: "sua_viec" }>) => void;
}) {
  const chay = coKhauChay(q);
  const tone = chay ? "run" : toneKhau(q.trang_thai);
  const nghen = khauNghen(q);
  return (
    <div
      role="button"
      tabIndex={0}
      title={q.ly_do}
      onClick={onMo}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onMo())}
      className={cn(
        "group relative grid cursor-pointer items-start gap-3 px-4 py-3.5 transition-colors xl:gap-4",
        LUOI,
        chay ? "bg-run/5 before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:bg-run hover:bg-run/10" : "hover:bg-surface-2",
      )}
    >
      <div className="col-span-3 min-w-0 xl:col-span-1">
        <div className="flex items-center gap-2">
          {chay ? <Xoay className="-mx-[3px]" /> : <Dot tone={tone} />}
          <span className={cn("truncate text-[13.5px] font-semibold group-hover:text-accent-fg", chay ? "text-run" : "text-fg")}>{q.ten}</span>
        </div>
        {q.kenh.length > 0 && (
          <p className="mt-1 truncate pl-4 text-[11.5px] text-subtle" title={q.kenh.join("\n")}>
            {q.kenh[0]}
            {q.kenh.length > 1 ? ` +${q.kenh.length - 1}` : ""}
          </p>
        )}
      </div>
      {q.khau.map((k) => (
        <OKhau key={k.ma} k={k} chay={khauDangChay(k, q)} nghen={nghen === k.ma} noiDang={k.ma === "dang" ? noiDang : []} onTao={onTao} onSua={onSua} />
      ))}
      <div className="col-span-2 min-w-0 xl:col-span-1">
        <ODuTru q={q} />
      </div>
      <div className="flex flex-col items-end gap-2">
        <Badge tone={q.tu_dong.du ? "ok" : "warn"}>{q.tu_dong.du ? "Đủ 3 khâu" : `Thiếu ${q.tu_dong.thieu.length} khâu`}</Badge>
        {!q.tu_dong.du ? (
          <Button
            size="xs"
            variant="subtle"
            icon={<RotateCcw className="size-3.5" />}
            onClick={(e) => {
              e.stopPropagation();
              onKhepKin();
            }}
          >
            Khép kín
          </Button>
        ) : (
          <span className="inline-flex items-center gap-1 text-[11.5px] text-subtle group-hover:text-muted">
            Chi tiết <ChevronRight className="size-3.5" />
          </span>
        )}
      </div>
    </div>
  );
}

const ICON_STT = ["①", "②", "③"];

function ChiTiet({ q, onTao, onSua, onKhepKin }: { q: QuyTrinhLon; onTao: (tang: Tang, mau: MauViec) => void; onSua: (v: ViecLich) => void; onKhepKin: () => void }) {
  const tt = useThaoTac();
  const tang = useTang();
  const timViec = (h: Extract<HanhDong, { kieu: "sua_viec" }>) => tang.data?.find((t) => t.tang === h.tang)?.viec.find((v) => v.id === h.id);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={coKhauChay(q) ? "run" : toneKhau(q.trang_thai)} dot spin={coKhauChay(q)}>
          {coKhauChay(q) ? q.khau.filter((k) => khauDangChay(k, q)).map((k) => NHAN_CHAY[k.ma]).join(" · ") : NHAN_KHAU[q.trang_thai]}
        </Badge>
        <Badge tone={q.tu_dong.du ? "ok" : "warn"}>{q.tu_dong.du ? "Tự động đủ 3 khâu" : `Chưa tự động: ${q.tu_dong.thieu.join(", ")}`}</Badge>
        <div className="ml-auto flex flex-wrap gap-1.5">
          <Button size="sm" variant="primary" icon={<RotateCcw className="size-3.5" />} onClick={onKhepKin}>
            Khép kín dây chuyền
          </Button>
          <Button size="sm" icon={<Play className="size-3.5" />} onClick={() => tt.chayQuyTrinh(q.id, q.ten)}>
            Xử lý ngay
          </Button>
          <Link to={`/ket-qua?qt=${encodeURIComponent(q.ten)}`} className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2.5 text-[12.5px] font-medium hover:border-line-strong">
            Kết quả video
          </Link>
          <Link to={`/lich?tang=xu_ly&sua=${encodeURIComponent(q.id)}`} className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2.5 text-[12.5px] font-medium hover:border-line-strong">
            Sửa quy trình
          </Link>
        </div>
      </div>
      <p className="rounded-lg border border-line bg-surface-2 px-3.5 py-2.5 text-[13px] leading-5">{q.ly_do}</p>
      {q.nguon.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-[12px] text-muted">
          <Link2 className="size-3.5" /> Nguồn:
          {q.nguon.map((n) => (
            <Tag key={n}>{n}</Tag>
          ))}
        </div>
      )}
      <div className="space-y-3">
        {q.khau.map((k, i) => {
          const chay = khauDangChay(k, q);
          const tone = chay ? "run" : toneKhau(k.trang_thai);
          return (
            <section key={k.ma} className={cn("overflow-hidden rounded-lg border border-l-2 border-line", TONE_BORDER_L[tone])}>
              <header className={cn("flex flex-wrap items-center gap-2.5 border-b border-line px-3.5 py-2.5", chay ? "bg-run/8" : "bg-surface-2")}>
                <span className="text-[13px] text-subtle">{ICON_STT[i]}</span>
                <span className="text-[13.5px] font-semibold">{k.ten}</span>
                <Badge tone={tone} dot spin={chay} className={cn(chay && "font-semibold")}>
                  {nhanKhau(k, chay)}
                </Badge>
                {!k.tu_dong && <Tag>Chưa tự động</Tag>}
                <div className="ml-auto">
                  <SoKhau k={k} />
                </div>
              </header>
              <div className="space-y-2.5 px-3.5 py-3">
                <p className="text-[12.5px] text-muted">{k.tom_tat}</p>
                {k.ly_do.length > 0 && (
                  <ul className="space-y-1">
                    {k.ly_do.map((l, j) => (
                      <li key={j} className="flex gap-2 text-[12.5px] leading-5">
                        <Dot tone={k.trang_thai === "loi" ? "err" : k.trang_thai === "cho" ? "warn" : "idle"} className="mt-1.5" />
                        <span className="text-fg">{l}</span>
                      </li>
                    ))}
                  </ul>
                )}
                {k.hanh_dong.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {k.hanh_dong.map((h, j) => (
                      <HanhDongNut
                        key={j}
                        h={h}
                        onTao={(x) => onTao(x.tang, { loai: x.loai, ten: x.ten, tham_so: x.tham_so, bat: false })}
                        onSua={(x) => {
                          const v = timViec(x);
                          if (v) onSua(v);
                        }}
                      />
                    ))}
                  </div>
                )}
              </div>
              {k.viec.length > 0 ? (
                <div className="divide-y divide-line border-t border-line">
                  {k.viec.map((v) => (
                    <DongViec key={(laLichQuyTrinh(v) ? "wf-" : "") + v.id} v={v} onSua={onSua} />
                  ))}
                </div>
              ) : (
                <div className="border-t border-line px-3.5 py-2.5 text-[12px] text-subtle">Chưa có việc lịch nào cho khâu này.</div>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}

export function DayChuyen() {
  const dp = useDieuPhoi();
  const [sp, setSp] = useSearchParams();
  const [loc, setLoc] = useState<Loc>("tat_ca");
  const [moId, setMoId] = useState<string | null>(sp.get("qt"));
  const [khepKinId, setKhepKinId] = useState<string | null>(null);
  const [hop, setHop] = useState<{ tang: Tang; viec?: ViecLich | null; mau?: MauViec | null } | null>(null);
  const [xep, setXep] = useState<Xep>(() => docLuu<Xep>(KHOA_XEP, "can_xem"));
  const dang = useDang();
  const tang = useTang();
  const ds = dp.data?.quy_trinh ?? [];
  const loc_ = useMemo(() => {
    const l = loc === "tat_ca" ? ds : ds.filter((q) => q.trang_thai === loc);
    const ngay = (q: QuyTrinhLon) => duTru(q).it_nhat ?? Number.POSITIVE_INFINITY;
    return [...l].sort((a, b) =>
      xep === "ten" ? a.ten.localeCompare(b.ten, "vi") : xep === "sap_can" ? ngay(a) - ngay(b) || a.ten.localeCompare(b.ten, "vi") : HANG_TT[a.trang_thai] - HANG_TT[b.trang_thai] || ngay(a) - ngay(b),
    );
  }, [ds, loc, xep]);
  // nơi đăng của các việc ĐĂNG đang bật của từng quy trình (ảnh đại diện ở ô Đăng)
  const noiDangCua = (q: QuyTrinhLon): NoiDang[] => {
    const ids = new Set<string>();
    for (const v of q.khau.find((k) => k.ma === "dang")?.viec ?? [])
      if (!laLichQuyTrinh(v) && v.loai === "dang_thanh_pham" && v.bat) for (const id of (v.tham_so?.dich_ids as string[] | undefined) ?? []) ids.add(id);
    return (dang.data?.dich ?? []).filter((d) => ids.has(d.id));
  };
  const timViec = (h: Extract<HanhDong, { kieu: "sua_viec" }>) => tang.data?.find((t) => t.tang === h.tang)?.viec.find((v) => v.id === h.id);
  const datXep = (x: Xep) => {
    setXep(x);
    ghiLuu(KHOA_XEP, x);
  };
  const mo = ds.find((q) => q.id === moId) ?? null;
  const khepKin = ds.find((q) => q.id === khepKinId) ?? null;
  const dem = dp.data?.dem;
  const soChay = ds.filter(coKhauChay).length;

  const moChiTiet = (id: string | null) => {
    setMoId(id);
    const s = new URLSearchParams(sp);
    if (id) s.set("qt", id);
    else s.delete("qt");
    setSp(s, { replace: true });
  };

  return (
    <>
      <PageHeader
        title="Dây chuyền khép kín"
        goiY="Mỗi quy trình lớn gồm ba khâu nối nhau: lấy video vào Kho → xử lý → đăng thành phẩm; video đã đăng được dọn để giải phóng ổ đĩa. Khâu đỏ chặn cả dây chuyền."
        actions={
          <Button variant="secondary" icon={<Plus className="size-3.5" />} onClick={() => setHop({ tang: "luu_tru" })}>
            Thêm việc lịch
          </Button>
        }
      />
      <div className="space-y-5">
        <VongKhepKin gon nhe />
        <Card>
          <CardHeader
            icon={<Workflow className="size-4" />}
            title="Bảng dây chuyền"
            sub={
              dp.data ? (
                <span className="inline-flex flex-wrap items-center gap-x-1.5">
                  {ds.length} quy trình lớn
                  {soChay > 0 && (
                    <span className="inline-flex items-center gap-1 font-medium text-run">
                      · <Xoay nho /> {soChay} đang chạy
                    </span>
                  )}
                  · cập nhật {gio(dp.data.luc)}
                </span>
              ) : (
                "Đang tải..."
              )
            }
            actions={
              <>
              <select className="o-nhap-nho" value={xep} onChange={(e) => datXep(e.target.value as Xep)} aria-label="Sắp xếp quy trình">
                <option value="can_xem">Cần xem trước</option>
                <option value="sap_can">Sắp cạn trước</option>
                <option value="ten">Theo tên</option>
              </select>
              <Seg
                value={loc}
                onChange={setLoc}
                items={[
                  { value: "tat_ca", label: "Tất cả", count: ds.length },
                  { value: "loi", label: "Lỗi", count: dem?.loi ?? 0, tone: "err" },
                  { value: "cho", label: "Đang chờ", count: dem?.cho ?? 0, tone: "warn" },
                  { value: "tot", label: "Tốt", count: dem?.tot ?? 0, tone: "ok" },
                ]}
              />
              </>
            }
          />
          {dp.isPending ? (
            <SkeletonRows n={5} />
          ) : dp.isError && !dp.data ? (
            <div className="p-4">
              <ErrorBox error={dp.error} onRetry={() => dp.refetch()} />
            </div>
          ) : !loc_.length ? (
            <Empty icon={<Workflow className="size-8" />} title={ds.length ? "Không có quy trình nào ở trạng thái này" : "Chưa có quy trình nào"}>
              {!ds.length && (
                <Link className="text-accent hover:underline" to="/lich?tang=xu_ly">
                  Tạo quy trình ở Việc lịch › Xử lý video
                </Link>
              )}
            </Empty>
          ) : (
            <>
              {/* tiêu đề cột dính ngay dưới thanh trên (cao 57px) khi cuộn bảng dài; màn hẹp hơn xl không có (mỗi hàng là một thẻ) */}
              <div className={cn("z-20 hidden gap-4 border-b border-line bg-surface-2 px-4 py-2 xl:sticky xl:top-[57px] xl:grid", LUOI)}>
                <span className="nhan-nho">Quy trình</span>
                {["① Lấy video vào Kho", "② Xử lý video", "③ Đăng thành phẩm"].map((t, i) => (
                  <span key={t} className="nhan-nho flex items-center gap-1.5">
                    {t} {i < 2 && <ArrowRight className="size-3" />}
                  </span>
                ))}
                <span className="nhan-nho" title="Đủ dùng bao nhiêu ngày theo nhịp lịch, và cân bằng xử lý / đăng (video mỗi ngày)">
                  Dự trữ
                </span>
                <span className="nhan-nho text-right">Tự động</span>
              </div>
              <div className="divide-y divide-line">
                {loc_.map((q) => (
                  <HangQuyTrinh
                    key={q.id}
                    q={q}
                    noiDang={noiDangCua(q)}
                    onMo={() => moChiTiet(q.id)}
                    onKhepKin={() => setKhepKinId(q.id)}
                    onTao={(x) => setHop({ tang: x.tang, mau: { loai: x.loai, ten: x.ten, tham_so: x.tham_so, bat: false } })}
                    onSua={(x) => {
                      const v = timViec(x);
                      if (v) setHop({ tang: v.tang, viec: v });
                    }}
                  />
                ))}
              </div>
            </>
          )}
        </Card>

        {(dp.data?.viec_le.length ?? 0) > 0 && (
          <Card>
            <CardHeader title="Việc lịch không thuộc quy trình nào" goiY="Việc chung của cả hệ thống (dọn kho, quét kênh, nội dung...) hoặc việc của quy trình đã xoá." />
            <div className="divide-y divide-line">
              {dp.data!.viec_le.map((v) => (
                <DongViec key={v.id} v={v} hienTang onSua={(x) => setHop({ tang: x.tang, viec: x })} />
              ))}
            </div>
          </Card>
        )}
      </div>

      <Dialog open={!!mo} onClose={() => moChiTiet(null)} side size="lg" title={mo?.ten ?? ""} sub="Chi tiết ba khâu và việc lịch của dây chuyền">
        {mo && (
          <ChiTiet
            q={mo}
            onTao={(tang, mau) => setHop({ tang, mau })}
            onSua={(v) => setHop({ tang: v.tang, viec: v })}
            onKhepKin={() => setKhepKinId(mo.id)}
          />
        )}
      </Dialog>
      <HopThoaiKhepKin q={khepKin} onClose={() => setKhepKinId(null)} />
      <HopThoaiViec open={!!hop} onClose={() => setHop(null)} tang={hop?.tang ?? "luu_tru"} viec={hop?.viec} mau={hop?.mau} />
    </>
  );
}
