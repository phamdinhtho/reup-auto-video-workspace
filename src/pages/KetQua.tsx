// Kết quả video: mỗi video gốc một dòng (ảnh bìa, bước đang kẹt và vì sao, tiến độ), gom theo nhóm; bên phải là dòng thời gian từng bước, lỗi,
// thành phẩm vào được hàng chờ Studio. Chưa chọn video thì bên phải là bảng tổng quan theo quy trình và bước hay kẹt nhất.
import { Fragment, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { AlertTriangle, ArrowLeft, CheckCircle2, ChevronDown, Eye, Film, ListChecks, ListOrdered, PackageCheck, RotateCcw, Search, ShieldCheck, X } from "lucide-react";
import { useKetQua, useKetQuaChiTiet, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { KetQuaChiTiet, KetQuaDong, NhomBuoc, NhomKetQua, ThanhPhamKetQua } from "@/api/types";
import { KIEU_ANH_BIA, TEN_NEN_TANG } from "@/api/viec";
import { cn } from "@/lib/cn";
import { doPhanGiai, dongHo, gio, ngayGio, so, thoiLuong } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, Meter, PageHeader, Seg, Skeleton, SkeletonRows, Tag, Xoay } from "@/components/ui/core";
import { NHAN_BUOC, TONE_TEXT, toneBuoc, type Tone } from "@/components/ui/tone";
import { HopKetQuaBuoc } from "@/features/kho/KetQuaBuoc";

/** Nhãn từng loại thành phẩm (28/11/2026): các bản trùng tên của một video phải phân biệt được là video dài, Shorts hay bản rút gọn cho Facebook. */
const LOAI_THANH_PHAM: Record<string, string> = {
  chinh: "Video dài",
  shorts: "Bản Shorts → YouTube",
  fb_ngan: "Bản rút gọn → Facebook",
};

// "Tạm dừng" là nhóm HIỂN THỊ: server xếp video tạm dừng (kể cả bị server khởi động lại cắt ngang) vào "dang_xu_ly", nên tách theo `flow` để nhóm
// "Đang xử lý" chỉ còn video đang chạy thật (27/11/2026: "đang xử lý phải thấy xoay xoay chớ").
type NhomHien = NhomKetQua | "tam_dung";
const nhomCua = (v: KetQuaDong): NhomHien => (v.nhom === "dang_xu_ly" && v.flow === "paused" ? "tam_dung" : v.nhom);
const NHOM: Record<NhomHien, { nhan: string; tone: Tone }> = {
  dang_xu_ly: { nhan: "Đang xử lý", tone: "run" },
  tam_dung: { nhan: "Tạm dừng", tone: "warn" },
  loi: { nhan: "Lỗi", tone: "err" },
  thieu: { nhan: "Thiếu bước", tone: "warn" },
  chua_co_tp: { nhan: "Chưa có thành phẩm", tone: "warn" },
  san_sang: { nhan: "Sẵn sàng đăng", tone: "ok" },
  da_dang: { nhan: "Đã đăng", tone: "idle" },
};
type Loc = "tat_ca" | NhomHien;
const THU_TU: NhomHien[] = ["dang_xu_ly", "tam_dung", "loi", "thieu", "chua_co_tp", "san_sang", "da_dang"];
/** nhóm cần người xem (bảng tổng quan, "cần xem trước") */
const CAN_XEM: NhomHien[] = ["loi", "tam_dung", "thieu", "chua_co_tp"];
/** nhãn cột của bảng theo quy trình (khung phải hẹp, 7 cột) */
const NHAN_NGAN: Record<NhomHien, string> = { dang_xu_ly: "Đang xử lý", tam_dung: "Tạm dừng", loi: "Lỗi", thieu: "Thiếu bước", chua_co_tp: "Chưa có TP", san_sang: "Sẵn sàng", da_dang: "Đã đăng" };
const MOI_LAN = 120;

/** Tên các quy trình đã xoá (29/11/2026, người dùng: "sort theo các quy trình chưa xoá hiện tại, còn các quy trình xoá rồi thì làm tối màu đi"): server ghi
 * `quy_trinh_hien_co` = false khi tên trên video không còn là quy trình nào. Server cũ chưa có trường thì coi như còn (không làm mờ nhầm). */
function tenDaXoa(ds: KetQuaDong[]): Set<string> {
  const s = new Set<string>();
  for (const x of ds) if (x.quy_trinh && x.quy_trinh_hien_co === false) s.add(x.quy_trinh);
  return s;
}

const anhBia = (ma: string) => `/api/library/${encodeURIComponent(ma)}/thumb`;

/** Ảnh bìa nhỏ của dòng (16:9), thời lượng ở góc dưới (và độ phân giải ở góc trên khi `dp`); không có ảnh hoặc ảnh lỗi thì ô trống có biểu tượng phim. */
function AnhNho({ v, className, dp }: { v: KetQuaDong; className?: string; dp?: boolean }) {
  const [loi, setLoi] = useState(false);
  const pg = dp ? doPhanGiai(v.rong, v.cao) : null;
  return (
    <div className={cn("relative aspect-video shrink-0 self-start overflow-hidden rounded-md border border-line bg-surface-3", className)}>
      {v.anh_bia && !loi ? (
        <img src={anhBia(v.ma)} alt="" loading="lazy" onError={() => setLoi(true)} className="size-full object-cover" />
      ) : (
        <Film className="absolute top-1/2 left-1/2 size-4 -translate-x-1/2 -translate-y-1/2 text-subtle" />
      )}
      {pg && (
        <span title={`Video gốc ${pg.du}`} className="so absolute top-0.5 left-0.5 rounded bg-bg/85 px-1 text-[10.5px] leading-4 text-fg">
          {pg.nhan}
        </span>
      )}
      {v.thoi_luong ? <span className="so absolute right-0.5 bottom-0.5 rounded bg-bg/85 px-1 text-[10.5px] leading-4 text-fg">{dongHo(v.thoi_luong)}</span> : null}
    </div>
  );
}

/** Một câu nói video đang đứng ở đâu: đang chạy bước nào (kèm %), lỗi ở bước nào và vì sao, hay đang chờ bước nào. */
function ChoKet({ v }: { v: KetQuaDong }) {
  const b = v.buoc;
  const nh = nhomCua(v);
  if (!b) {
    if (nh === "san_sang") return <span className="text-ok">Đủ bước · {v.so_san_sang} thành phẩm chờ đăng</span>;
    if (nh === "da_dang") return <span className="text-subtle">Đã đăng · {v.so_thanh_pham} thành phẩm</span>;
    if (nh === "chua_co_tp") return <span className="text-warn">Đủ bước nhưng không còn thành phẩm trong Kho</span>;
    return null;
  }
  if (b.state === "running")
    return (
      <span className="flex min-w-0 items-center gap-1.5 text-run">
        <Xoay nho />
        <span className="truncate">
          {b.label}
          {b.phan_tram != null ? ` · ${Math.round(b.phan_tram)}%` : ""}
          {b.tien_do ? ` · ${b.tien_do}` : ""}
        </span>
      </span>
    );
  if (b.state === "failed")
    return (
      <span className="block truncate text-err" title={b.error ?? undefined}>
        Lỗi ở «{b.label}»{b.error ? `: ${b.error}` : ""}
      </span>
    );
  const tamDung = nh === "tam_dung";
  return (
    <span className={cn("block truncate", tamDung || nh === "thieu" ? "text-warn" : "text-muted")}>
      {tamDung ? "Tạm dừng trước" : b.state === "stale" ? "Cần làm lại" : "Chờ"} «{b.label}»
    </span>
  );
}

function DongVideo({ v, chon, onChon }: { v: KetQuaDong; chon: boolean; onChon: () => void }) {
  const nh = nhomCua(v);
  const n = NHOM[nh] ?? { nhan: v.nhom, tone: "idle" as Tone };
  return (
    <button
      type="button"
      data-ma={v.ma}
      onClick={onChon}
      aria-current={chon || undefined}
      className={cn("flex w-full gap-3 border-l-2 px-3.5 py-2.5 text-left transition-colors", chon ? "border-l-accent bg-surface-3" : "border-l-transparent hover:bg-surface-2")}
    >
      <AnhNho v={v} className="mt-0.5 w-[92px]" dp />
      <div className="min-w-0 flex-1">
        <div className="flex items-start gap-1.5">
          {nh === "dang_xu_ly" ? <Xoay nho className="mt-1" /> : <Dot tone={n.tone} className="mt-[7px] size-1.5" />}
          <div className="line-clamp-2 text-[12.5px] leading-[18px] font-medium text-fg">{v.tieu_de}</div>
        </div>
        {/* dòng đang chọn nằm trên surface-3: --subtle chỉ đủ 4,5:1 tới surface-2 nên dùng --muted */}
        <div className={cn("mt-0.5 flex items-center gap-2 pl-3 text-[11.5px]", chon ? "text-muted" : "text-subtle")}>
          <span className="truncate">{v.quy_trinh ?? "Chưa rõ quy trình"}</span>
          <span className="ml-auto shrink-0">{gio(v.luc)}</span>
        </div>
        <div className="mt-1 flex items-center gap-2 pl-3 text-[11.5px]">
          <div className="min-w-0 flex-1">
            <ChoKet v={v} />
          </div>
          <div className="w-12 shrink-0">
            <Meter value={v.nhom_tong ? v.nhom_xong / v.nhom_tong : 0} tone={n.tone === "idle" ? "ok" : n.tone} />
          </div>
          <span className="so w-7 shrink-0 text-right text-[11px] text-muted">
            {v.nhom_xong}/{v.nhom_tong}
          </span>
        </div>
      </div>
    </button>
  );
}

type XemBuoc = { key: string; label: string };

function BuocO({ b, ma, chay, onXem }: { b: NhomBuoc; ma: string; chay: boolean; onXem: (x: XemBuoc) => void }) {
  const tt = useThaoTac();
  const [mo, setMo] = useState(b.state === "running" || b.state === "failed");
  const daDang = !!b.da_dang;                                    // bản dài đã đăng: bước này không làm lại nữa
  const tone = daDang ? "ok" : toneBuoc(b.state);
  const con = b.thanh_vien.flatMap((t) => t.steps.map((s) => ({ ...s, cha: t.label })));
  const thoiGian = b.work ?? b.seconds;
  // Mọi công đoạn trong nhóm đều xem được kết quả đã lưu, kể cả khi đang ghi "Chờ" (ví dụ bản dịch đã có nhưng công đoạn chưa được ghi nhận)
  const xemDuoc = b.thanh_vien.filter((t) => t.state !== "skip" && t.state !== "off");
  return (
    <li className="relative pl-7">
      <span className={cn("absolute top-1 left-0 flex size-[18px] items-center justify-center rounded-full border-2 bg-surface", tone === "ok" ? "border-ok" : tone === "err" ? "border-err" : tone === "run" ? "border-run" : tone === "warn" ? "border-warn" : "border-line-strong")}>
        {b.state === "running" ? <Xoay nho /> : <Dot tone={tone} className="size-1.5" />}
      </span>
      <div className="rounded-lg border border-line bg-surface-2/50 px-3.5 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[13px] font-medium text-fg">{b.label}</span>
          <Badge tone={tone}>{daDang ? "Đã đăng" : (NHAN_BUOC[b.state] ?? b.state)}</Badge>
          {b.state === "running" && b.phan_tram != null && <span className="so text-[12px] text-run">{Math.round(b.phan_tram)}%</span>}
          <span className="so ml-auto text-[12px] text-muted">{thoiGian ? thoiLuong(thoiGian, true) : ""}</span>
        </div>
        {b.state === "running" && b.tien_do && <p className="mt-1 text-[12px] text-run">{b.tien_do}</p>}
        {daDang && <p className="mt-1 text-[12px] text-muted">Bản dài đã đăng nên bước này không làm lại (tuỳ chọn quy trình đổi sau khi đăng)</p>}
        {b.state === "stale" && !daDang && (
          <p className="mt-1 text-[12px] text-warn">{b.stale_why === "buoc_truoc" ? `Bước đứng trước (${b.stale_by ?? "?"}) cần làm lại` : "Tuỳ chọn của quy trình đã đổi sau lần chạy này"}</p>
        )}
        {b.error && <p className="mt-1 rounded-md bg-err/8 px-2 py-1.5 text-[12px] leading-5 text-err">{b.error}</p>}
        {(b.state === "pending" || b.state === "stale") && !daDang && b.can?.length ? <p className="mt-1 text-[11.5px] text-subtle">Cần xong trước: {b.can.join(", ")}</p> : null}
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          {con.length > 0 && (
            <button type="button" onClick={() => setMo((x) => !x)} className="inline-flex items-center gap-1 text-[12px] text-muted hover:text-fg">
              <ChevronDown className={cn("size-3.5 transition-transform", !mo && "-rotate-90")} />
              Chi tiết {con.length} bước con
            </button>
          )}
          <div className="ml-auto flex flex-wrap justify-end gap-1">
            {xemDuoc.map((t) => (
              <Button key={t.key} size="xs" variant="ghost" icon={<Eye className="size-3" />} onClick={() => onXem({ key: t.key, label: t.label })}>
                {xemDuoc.length > 1 ? `Xem: ${t.label}` : "Xem kết quả"}
              </Button>
            ))}
            {!chay &&
              b.lam_lai.map((l) => (
                <Button key={l.key} size="xs" variant="ghost" icon={<RotateCcw className="size-3" />} onClick={() => tt.lamLaiBuoc(ma, l.key, l.label, l.keo_theo)}>
                  Làm lại{b.lam_lai.length > 1 ? `: ${l.label}` : ""}
                </Button>
              ))}
          </div>
        </div>
        {mo && con.length > 0 && (
          <ul className="mt-2 space-y-1 border-t border-line pt-2">
            {con.map((s, i) => (
              <li key={i} className="text-[12px]">
                <div className="flex items-center gap-2">
                  {s.status === "running" ? <Xoay nho /> : <Dot tone={toneBuoc(s.status)} className="size-1.5" />}
                  <span className={s.status === "skip" ? "text-muted" : "text-fg"}>{s.name}</span>
                  {/* Bước con bỏ qua (việc đang tắt như in phụ đề, che chữ mà không thấy chữ) cùng chấm xám với bước đang chờ: ghi chữ cho khỏi nhầm */}
                  {s.status === "skip" && <span className="text-[11px] text-subtle">· {NHAN_BUOC.skip}</span>}
                  {s.percent != null && s.status === "running" && <span className="so text-run">{Math.round(s.percent)}%</span>}
                  <span className="so ml-auto text-subtle">{s.seconds ? thoiLuong(s.seconds, true) : ""}</span>
                </div>
                {s.detail && <p className="pl-3.5 text-[11.5px] leading-4 text-subtle">{s.detail}</p>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  );
}

/** Độ phân giải của file thành phẩm (khung ra, có thể nhỏ hơn video gốc: nguồn 720p ra khung 720); khác video gốc thì chú thích ghi cả hai. */
function DoPhanGiaiTp({ t, goc }: { t: ThanhPhamKetQua; goc: ReturnType<typeof doPhanGiai> }) {
  const pg = doPhanGiai(t.rong, t.cao);
  if (!pg) return null;
  const chuThich = goc && goc.du !== pg.du ? `Thành phẩm ${pg.du}, video gốc ${goc.du}` : `Độ phân giải thành phẩm ${pg.du} (rộng × cao)`;
  return (
    <span title={chuThich} className="so text-[12px] text-muted">
      {`${pg.nhan} · ${pg.du}`}
    </span>
  );
}

const KQ_ANH_BIA: Record<string, { nhan: string; mau: string }> = {
  da_dat: { nhan: "đã đặt", mau: "text-ok" },
  khong_cho: { nhan: "không cho đặt", mau: "text-warn" },
  chua_thay: { nhan: "đã gửi, chưa thấy nhận", mau: "text-warn" },
  khong_co: { nhan: "đăng không có ảnh bìa riêng", mau: "text-muted" },
  khong_ho_tro: { nhan: "chưa tự đặt được", mau: "text-muted" },
};

/** Ảnh bìa tầng Studio đặt khi đăng (12/12/2026, người dùng: "hiển thị thumbnail studio vào /ket-qua?id= luôn"). Ảnh vừa khung (`object-contain`) vì ảnh bìa của
 * video dọc là ảnh dọc, cắt giữa thì mất chữ; bấm mở ảnh đủ cỡ. Không có ảnh thì ô trống (điện thoại: ẩn), lý do ở dòng chữ bên cạnh. */
function AnhBiaStudio({ t }: { t: ThanhPhamKetQua }) {
  const [loi, setLoi] = useState(false);
  const a = t.anh_bia?.anh;
  const khung = "relative flex aspect-video w-full max-w-[260px] shrink-0 items-center justify-center self-start overflow-hidden rounded-md border border-line bg-surface-3 sm:w-[168px]";
  if (!a || loi)
    return (
      <div className={cn(khung, "max-sm:hidden")} title={t.anh_bia?.ly_do ?? undefined}>
        <Film className="size-4 text-subtle" />
      </div>
    );
  const duong = `${anhBia(a.ma)}${a.vi ? "?lang=vi" : ""}`;
  return (
    <a href={duong} target="_blank" rel="noreferrer" title="Mở ảnh bìa đủ cỡ" className={cn(khung, "hover:border-line-strong")}>
      <img src={duong} alt={`Ảnh bìa khi đăng: ${t.tieu_de}`} loading="lazy" onError={() => setLoi(true)} className="size-full object-contain" />
    </a>
  );
}

/** Dòng chữ của ảnh bìa: kiểu ảnh của việc đăng, kết quả trên từng nền tảng, hoặc vì sao không có ảnh. */
function ChuAnhBiaStudio({ t }: { t: ThanhPhamKetQua }) {
  const b = t.anh_bia;
  if (!b) return null;
  const kieu = KIEU_ANH_BIA.find((k) => k.kieu === b.kieu);
  const kq = Object.entries(b.ket_qua);
  return (
    <div className="mt-1.5 space-y-0.5 text-[12px] leading-5 text-muted">
      <div title={b.viec ? `Theo việc đăng «${b.viec.ten}»${b.viec.bat ? "" : " (đang tắt)"}` : "Chưa việc đăng nào nhận thành phẩm này: đăng tay thì dùng ảnh đang có"}>
        Ảnh bìa khi đăng: {b.ly_do ?? <span className="text-fg">{kieu?.nhan ?? b.kieu}</span>}
        {kq.map(([nt, ma]) => (
          <Fragment key={nt}>
            {" · "}
            {TEN_NEN_TANG[nt] ?? nt} <span className={KQ_ANH_BIA[ma]?.mau}>{KQ_ANH_BIA[ma]?.nhan ?? ma}</span>
          </Fragment>
        ))}
      </div>
      {b.doi_sau_dang && <div className="text-warn">Ảnh này được đổi sau khi đăng: bài đã lên có thể vẫn mang ảnh bìa cũ.</div>}
    </div>
  );
}

function ChiTiet({ d, dong }: { d: KetQuaChiTiet; dong?: KetQuaDong }) {
  const tt = useThaoTac();
  const chay = d.flow === "running";
  const noiTiep = d.nhom.filter((n) => n.doan !== "doc_lap");
  const docLap = d.nhom.filter((n) => n.doan === "doc_lap");
  const [xem, setXem] = useState<XemBuoc | null>(null);
  const [hienBuoc, setHienBuoc] = useState(false);              // video đã dọn: các bước ẩn, bấm mới xem
  const pgGoc = doPhanGiai(d.rong, d.cao);
  return (
    <div className="space-y-4 p-4">
      <HopKetQuaBuoc ma={d.ma} buoc={xem} onClose={() => setXem(null)} />
      <div className="flex gap-3.5">
        {dong && <AnhNho v={dong} className="w-[168px]" />}
        <div className="min-w-0 flex-1">
          <h2 className="text-[15px] leading-6 font-semibold text-fg">{d.tieu_de}</h2>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[12px] text-muted">
            <Tag>{d.nen_tang}</Tag>
            <Tag>{d.kenh}</Tag>
            {d.thoi_luong ? <Tag>{dongHo(d.thoi_luong)}</Tag> : null}
            {pgGoc && <Tag title="Độ phân giải video gốc (rộng × cao)">{`${pgGoc.nhan} · ${pgGoc.du}`}</Tag>}
            {d.quy_trinh && <Tag>{d.quy_trinh}</Tag>}
            {d.da_don ? (
              <Badge tone="idle" dot>
                Đã dọn
              </Badge>
            ) : d.ban_dai_da_dang && !chay ? (
              <Badge tone="ok" dot>
                Đã đăng
              </Badge>
            ) : (
              d.flow && (
                <Badge tone={toneBuoc(d.flow === "done" ? "done" : d.flow === "error" ? "failed" : d.flow)} dot spin={chay}>
                  {NHAN_BUOC[d.flow === "error" ? "failed" : d.flow] ?? d.flow}
                </Badge>
              )
            )}
            <div className="ml-auto flex gap-1.5">
              <Link to={`/kho?mo=${encodeURIComponent(d.ma)}`} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[12.5px] font-medium hover:border-line-strong">
                Mở ở Kho
              </Link>
            </div>
          </div>
        </div>
      </div>
      <div className="grid grid-cols-3 gap-3">
        <div className="rounded-lg border border-line bg-surface-2/60 p-3">
          <div className="text-[11.5px] text-subtle">Tiến độ</div>
          <div className="so mt-1 text-[18px] font-semibold">
            {d.nhom_xong}/{d.nhom_tong} <span className="text-[12px] font-normal text-muted">bước</span>
          </div>
          <Meter value={d.nhom_tong ? d.nhom_xong / d.nhom_tong : 0} tone={d.nhom_loi ? "err" : "ok"} className="mt-2" />
        </div>
        <div className="rounded-lg border border-line bg-surface-2/60 p-3">
          <div className="text-[11.5px] text-subtle">Tổng thời gian máy</div>
          <div className="so mt-1 text-[18px] font-semibold">{d.tong_giay ? thoiLuong(d.tong_giay, true) : "–"}</div>
          <div className="mt-1 text-[11.5px] text-subtle">{d.flow_luc ? `cập nhật ${ngayGio(d.flow_luc)}` : ""}</div>
        </div>
        <div className="rounded-lg border border-line bg-surface-2/60 p-3">
          <div className="text-[11.5px] text-subtle">Thành phẩm</div>
          <div className="so mt-1 text-[18px] font-semibold">
            {d.thanh_pham.filter((t) => t.san_sang).length}/{d.thanh_pham.length} <span className="text-[12px] font-normal text-muted">vào được hàng chờ</span>
          </div>
        </div>
      </div>
      {d.flow_loi && (
        <div className="flex gap-2.5 rounded-lg border border-err/30 bg-err/8 px-3 py-2.5 text-[12.5px] leading-5">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-err" />
          <span>{d.flow_loi}</span>
        </div>
      )}
      {(d.da_don || d.ban_dai_da_dang) && (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border border-ok/25 bg-ok/6 px-3.5 py-2.5 text-[12.5px] leading-5">
          <CheckCircle2 className="size-4 shrink-0 text-ok" />
          <span className="text-fg">
            {d.da_don
              ? `Đã dọn khỏi Kho lúc ${ngayGio(d.da_don.at)} (xoá file, giữ link để không tải lại).`
              : "Bản dài đã đăng: video không làm lại nữa, các bước bên dưới chỉ để xem."}
          </span>
          {d.ban_dai_da_dang?.link && (
            <a href={d.ban_dai_da_dang.link} target="_blank" rel="noreferrer" className="font-medium text-accent hover:underline">
              Mở bài đã đăng
            </a>
          )}
          {d.da_don && (
            <button type="button" onClick={() => setHienBuoc(!hienBuoc)} className="ml-auto text-[12px] font-medium text-muted hover:text-fg">
              {hienBuoc ? "Ẩn các bước" : "Xem các bước đã chạy"}
            </button>
          )}
        </div>
      )}
      {d.ly_do.length > 0 && !d.da_don && (
        <div className="rounded-lg border border-warn/25 bg-warn/6 px-3.5 py-2.5">
          <div className="mb-1 text-[12px] font-medium text-warn">Vì sao chưa vào hàng chờ Studio</div>
          <ul className="space-y-0.5 text-[12.5px] leading-5 text-fg">
            {d.ly_do.map((l, i) => (
              <li key={i}>· {l}</li>
            ))}
          </ul>
        </div>
      )}
      {(!d.da_don || hienBuoc) && (
      <div className={cn("grid gap-4", docLap.length ? "xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]" : "")}>
        <section>
          <div className="nhan-nho mb-2">Các bước nối tiếp nhau</div>
          <ol className="relative space-y-2 before:absolute before:top-3 before:bottom-3 before:left-[8.5px] before:w-px before:bg-line-strong">
            {noiTiep.map((b) => (
              <BuocO key={b.key} b={b} ma={d.ma} chay={chay} onXem={setXem} />
            ))}
          </ol>
        </section>
        {docLap.length > 0 && (
          <section>
            <div className="nhan-nho mb-2">Các bước độc lập</div>
            <ol className="space-y-2">
              {docLap.map((b) => (
                <BuocO key={b.key} b={b} ma={d.ma} chay={chay} onXem={setXem} />
              ))}
            </ol>
          </section>
        )}
      </div>
      )}
      {d.thanh_pham.length > 0 && (
        <section>
          <div className="nhan-nho mb-2">Thành phẩm</div>
          <ul className="space-y-2">
            {d.thanh_pham.map((t) => (
              <li key={t.id} className="rounded-lg border border-line px-3.5 py-2.5">
                <div className={cn("flex items-start gap-2.5", t.anh_bia && "flex-wrap sm:flex-nowrap sm:gap-3.5")}>
                  {t.anh_bia ? <AnhBiaStudio t={t} /> : <PackageCheck className={cn("mt-0.5 size-4 shrink-0", t.san_sang ? "text-ok" : "text-warn")} />}
                  <div className={cn("min-w-0 flex-1", t.anh_bia && "basis-52")}>
                    <div className="text-[13px] font-medium">{t.tieu_de}</div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5">
                      {t.phu !== undefined && <Badge tone="accent">{LOAI_THANH_PHAM[t.phu ?? "chinh"]}</Badge>}
                      {t.thoi_luong ? <span className="so text-[12px] text-muted">{dongHo(t.thoi_luong)}</span> : null}
                      <DoPhanGiaiTp t={t} goc={pgGoc} />
                      <Badge tone={t.da_hoan_thanh ? "idle" : t.san_sang ? "ok" : "warn"}>{t.da_hoan_thanh ? "Đã Hoàn thành" : t.san_sang ? "Vào được hàng chờ Studio" : "Chưa đủ điều kiện"}</Badge>
                      {t.duyet_tay && <Badge tone="accent">Duyệt tay {gio(t.duyet_tay.at)}</Badge>}
                      {t.mat_file && <Badge tone="err">Mất file</Badge>}
                    </div>
                    <ChuAnhBiaStudio t={t} />
                    {t.ly_do.length > 0 && (
                      <ul className="mt-1.5 text-[12px] leading-5 text-muted">
                        {t.ly_do.map((l, i) => (
                          <li key={i}>· {l}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                  {!t.da_hoan_thanh && !t.mat_file && (
                    <Button size="xs" variant={t.duyet_tay ? "ghost" : "secondary"} icon={<ShieldCheck className="size-3.5" />} onClick={() => tt.duyetTay(t.id, !t.duyet_tay)}>
                      {t.duyet_tay ? "Bỏ duyệt tay" : "Duyệt tay"}
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

/** Bước hay kẹt nhất: gom các video chưa xong theo bước đang đứng (không tính video đang chạy, đó là đang làm chứ không kẹt). */
function demBuocKet(ds: KetQuaDong[]) {
  const m = new Map<string, { label: string; n: number; loi: number }>();
  for (const v of ds) {
    const b = v.buoc;
    if (!b || b.state === "running" || nhomCua(v) === "da_dang") continue;
    const x = m.get(b.label) ?? { label: b.label, n: 0, loi: 0 };
    x.n += 1;
    if (b.state === "failed") x.loi += 1;
    m.set(b.label, x);
  }
  return [...m.values()].sort((a, b) => b.n - a.n);
}

/** Chưa chọn video: bảng quy trình × nhóm (bấm ô để lọc), bước hay kẹt nhất, và các video cần xem trước (bấm để mở). */
function TongQuanKhiChuaChon({ ds, onLoc, onMo }: { ds: KetQuaDong[]; onLoc: (nhom: Loc, qt: string | null, buoc?: string) => void; onMo: (ma: string) => void }) {
  const daXoa = useMemo(() => tenDaXoa(ds), [ds]);
  const bang = useMemo(() => {
    const m = new Map<string, Record<NhomHien, number> & { tong: number }>();
    for (const v of ds) {
      const k = v.quy_trinh ?? "";
      const r = m.get(k) ?? ({ ...Object.fromEntries(THU_TU.map((x) => [x, 0])), tong: 0 } as Record<NhomHien, number> & { tong: number });
      r[nhomCua(v)] += 1;
      r.tong += 1;
      m.set(k, r);
    }
    // quy trình đang có trước, rồi quy trình đã xoá, "Chưa rõ quy trình" cuối; trong mỗi phần: nhiều video cần xem trước, rồi nhiều video trước
    const phan = (k: string) => (!k ? 2 : daXoa.has(k) ? 1 : 0);
    return [...m.entries()].sort(
      (a, b) => phan(a[0]) - phan(b[0]) || CAN_XEM.reduce((s, k) => s + b[1][k], 0) - CAN_XEM.reduce((s, k) => s + a[1][k], 0) || b[1].tong - a[1].tong,
    );
  }, [ds, daXoa]);
  const tong = Object.fromEntries(THU_TU.map((k) => [k, ds.filter((x) => nhomCua(x) === k).length])) as Record<NhomHien, number>;
  // Chỉ hiện cột có video (cột toàn 0 không nói gì mà chiếm chỗ của tên quy trình khi khung hẹp)
  const cot = THU_TU.filter((k) => tong[k] > 0);
  const ket = useMemo(() => demBuocKet(ds), [ds]);
  const canXem = ds.filter((x) => CAN_XEM.includes(nhomCua(x))).slice(0, 8);
  return (
    <div className="space-y-5 p-5">
      <div>
        <div className="flex flex-wrap items-baseline gap-x-2">
          <h2 className="shrink-0 text-[14px] font-semibold text-fg">Theo quy trình</h2>
          <span className="text-[12px] text-subtle">bấm một ô để lọc danh sách · chọn video bên trái để xem từng bước</span>
        </div>
        <div className="mt-2.5 overflow-hidden rounded-lg border border-line">
          <table className="w-full table-fixed text-[12.5px]">
            <colgroup>
              <col />
              {cot.map((k) => (
                <col key={k} className="w-[62px]" />
              ))}
            </colgroup>
            <thead>
              <tr className="border-b border-line bg-surface-2/60 text-left align-bottom">
                <th className="px-3 py-2 font-medium text-muted">Quy trình</th>
                {cot.map((k) => (
                  <th key={k} className="px-1.5 py-2 text-right text-[11.5px] leading-4 font-medium text-muted">
                    <span className="flex flex-col items-end gap-1">
                      <Dot tone={NHOM[k].tone} className="size-1.5" />
                      {NHAN_NGAN[k]}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {bang.map(([qt, r], i) => {
                const xoa = daXoa.has(qt);
                return (
                  <Fragment key={qt || "_"}>
                    {xoa && (i === 0 || !daXoa.has(bang[i - 1][0])) && (
                      <tr>
                        <td colSpan={cot.length + 1} className="px-3 pt-2.5 pb-1 text-[11.5px] font-medium text-subtle">
                          Quy trình đã xoá
                        </td>
                      </tr>
                    )}
                    <tr className="hover:bg-surface-2/50">
                      <td className={cn("truncate px-3 py-1.5", xoa ? "text-subtle" : "text-fg")} title={qt ? (xoa ? `${qt} (đã xoá)` : qt) : undefined}>
                        <button type="button" className="max-w-full truncate text-left hover:text-accent-fg" onClick={() => onLoc("tat_ca", qt || null)}>
                          {qt || <span className="text-subtle">Chưa rõ quy trình</span>}
                        </button>
                      </td>
                      {cot.map((k) => (
                        <td key={k} className="px-1 py-1.5 text-right">
                          {r[k] ? (
                            <button
                              type="button"
                              onClick={() => onLoc(k, qt || null)}
                              className={cn("so rounded px-1.5 py-0.5 hover:bg-surface-3", xoa || !qt ? "text-subtle" : k === "da_dang" ? "font-medium text-muted" : cn("font-medium", TONE_TEXT[NHOM[k].tone]))}
                            >
                              {so(r[k])}
                            </button>
                          ) : (
                            <span aria-hidden="true" className="text-subtle/60">·</span>
                          )}
                        </td>
                      ))}
                    </tr>
                  </Fragment>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="border-t border-line-strong bg-surface-2/40">
                <td className="px-3 py-1.5 font-medium text-muted">Tổng {so(ds.length)}</td>
                {cot.map((k) => (
                  <td key={k} className="so px-2.5 py-1.5 text-right font-semibold text-fg">
                    {tong[k] ? so(tong[k]) : <span aria-hidden="true" className="font-normal text-subtle/60">·</span>}
                  </td>
                ))}
              </tr>
            </tfoot>
          </table>
        </div>
      </div>
      {ket.length > 0 && (
        <div>
          <div className="nhan-nho mb-2">Đang kẹt ở bước</div>
          <div className="flex flex-wrap gap-2">
            {ket.map((k) => (
              <button
                key={k.label}
                type="button"
                onClick={() => onLoc("tat_ca", null, k.label)}
                className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface-2/60 px-3 py-1.5 text-[12.5px] hover:border-line-strong"
              >
                <Dot tone={k.loi ? "err" : "warn"} className="size-1.5" />
                <span className="text-fg">{k.label}</span>
                <span className="so text-muted">
                  {k.n} video{k.loi ? ` · ${k.loi} lỗi` : ""}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
      <div>
        <div className="nhan-nho mb-2">Cần xem trước</div>
        {canXem.length ? (
          <ul className="divide-y divide-line overflow-hidden rounded-lg border border-line">
            {canXem.map((v) => (
              <li key={v.ma}>
                <button type="button" onClick={() => onMo(v.ma)} className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-surface-2">
                  <AnhNho v={v} className="w-[64px]" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[12.5px] font-medium text-fg">{v.tieu_de}</div>
                    <div className="mt-0.5 text-[11.5px]">
                      <ChoKet v={v} />
                    </div>
                  </div>
                  <Badge tone={NHOM[nhomCua(v)].tone}>{NHOM[nhomCua(v)].nhan}</Badge>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="flex items-center gap-2 text-[12.5px] text-ok">
            <CheckCircle2 className="size-4" /> Không có video nào lỗi hay kẹt.
          </p>
        )}
      </div>
    </div>
  );
}

/** Đầu một nhóm trong danh sách (dính khi cuộn). */
function DauNhom({ k, n, mo, onBat }: { k: NhomHien; n: number; mo: boolean; onBat?: () => void }) {
  return (
    <div className="sticky top-0 z-[1] flex items-center gap-2 border-b border-line bg-surface/95 px-3.5 py-1.5 backdrop-blur-sm">
      {k === "dang_xu_ly" ? <Xoay nho /> : <Dot tone={NHOM[k].tone} className="size-1.5" />}
      <span className="text-[12px] font-semibold text-fg">{NHOM[k].nhan}</span>
      <span className="so text-[12px] text-subtle">{so(n)}</span>
      {onBat && (
        <button type="button" onClick={onBat} className="ml-auto inline-flex items-center gap-1 text-[12px] text-muted hover:text-fg">
          <ChevronDown className={cn("size-3.5 transition-transform", !mo && "-rotate-90")} />
          {mo ? "Thu gọn" : "Hiện"}
        </button>
      )}
    </div>
  );
}

export function KetQua() {
  const ds = useKetQua();
  const luotCho = useTang().data?.find((t) => t.tang === "xu_ly")?.luot_cho ?? 0;
  const [sp, setSp] = useSearchParams();
  const chon = sp.get("id");
  const loc = (sp.get("nhom") as Loc) || "tat_ca";
  const qt = sp.get("qt") ?? "";
  const locBuoc = sp.get("buoc") ?? "";
  const [tim, setTim] = useState("");
  const timHoan = useDeferredValue(tim);
  const [soHien, setSoHien] = useState(MOI_LAN);
  const [moDaDang, setMoDaDang] = useState(false);
  const ct = useKetQuaChiTiet(chon);
  const tatCa = useMemo(() => ds.data ?? [], [ds.data]);
  const cacQt = useMemo(() => {
    const tat = [...new Set(tatCa.map((x) => x.quy_trinh).filter(Boolean) as string[])].sort();
    const xoa = tenDaXoa(tatCa);
    return { con: tat.filter((q) => !xoa.has(q)), xoa: tat.filter((q) => xoa.has(q)) };
  }, [tatCa]);
  const loc_ = useMemo(() => {
    const t = timHoan.trim().toLowerCase();
    return tatCa.filter(
      (x) =>
        (loc === "tat_ca" || nhomCua(x) === loc) &&
        (!qt || x.quy_trinh === qt) &&
        (!locBuoc || (x.buoc?.label === locBuoc && x.buoc.state !== "running")) &&
        (!t || x.tieu_de.toLowerCase().includes(t) || x.kenh.toLowerCase().includes(t)),
    );
  }, [tatCa, loc, qt, locBuoc, timHoan]);
  // Gom theo nhóm khi xem "Tất cả" (không tìm): việc cần làm lên trên, "Đã đăng" (thường chiếm gần hết) gập lại.
  const gom = loc === "tat_ca" && !timHoan.trim();
  const nhomDs = useMemo(() => (gom ? THU_TU.map((k) => ({ k, ds: loc_.filter((x) => nhomCua(x) === k) })).filter((g) => g.ds.length) : []), [gom, loc_]);
  const chiDaDang = nhomDs.length === 1 && nhomDs[0].k === "da_dang";
  const moNhom = (k: NhomHien) => k !== "da_dang" || moDaDang || chiDaDang;
  /** thứ tự các dòng ĐANG HIỆN (cho phím ↑/↓) */
  const hien = gom ? nhomDs.flatMap((g) => (moNhom(g.k) ? g.ds.slice(0, g.k === "da_dang" ? soHien : undefined) : [])) : loc_.slice(0, soHien);
  const datSp = (doi: Record<string, string | null>) => {
    const s = new URLSearchParams(sp);
    for (const [k, v] of Object.entries(doi)) {
      if (v) s.set(k, v);
      else s.delete(k);
    }
    setSp(s, { replace: true });
  };
  const dem = (k: NhomHien) => tatCa.filter((x) => nhomCua(x) === k && (!qt || x.quy_trinh === qt)).length;
  const dongChon = chon ? tatCa.find((x) => x.ma === chon) : undefined;

  // Phím ↑/↓ (hoặc j/k) chuyển video, Esc bỏ chọn: không áp dụng khi đang gõ chữ hay có hộp thoại mở.
  const dsRef = useRef<HTMLDivElement>(null);
  const hienRef = useRef(hien);
  hienRef.current = hien;
  const chonRef = useRef(chon);
  chonRef.current = chon;
  const datSpRef = useRef(datSp);
  datSpRef.current = datSp;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const el = e.target as HTMLElement | null;
      if (el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))) return;
      if (document.querySelector("dialog[open]")) return;
      const len = hienRef.current.length;
      if (!len) return;
      let buoc = 0;
      if (e.key === "ArrowDown" || e.key === "j") buoc = 1;
      else if (e.key === "ArrowUp" || e.key === "k") buoc = -1;
      else if (e.key === "Escape" && chonRef.current) {
        datSpRef.current({ id: null });
        return;
      } else return;
      e.preventDefault();
      const i = hienRef.current.findIndex((x) => x.ma === chonRef.current);
      const j = i < 0 ? (buoc > 0 ? 0 : len - 1) : Math.min(len - 1, Math.max(0, i + buoc));
      const ma = hienRef.current[j].ma;
      datSpRef.current({ id: ma });
      requestAnimationFrame(() => dsRef.current?.querySelector(`[data-ma="${CSS.escape(ma)}"]`)?.scrollIntoView({ block: "nearest" }));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Màn hẹp (dưới lg) danh sách và chi tiết xếp dọc: chọn video thì ẩn danh sách và cuộn lên đầu phần chi tiết.
  const ctRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (chon && !matchMedia("(min-width: 1024px)").matches) ctRef.current?.scrollIntoView({ block: "start" });
  }, [chon]);

  const xemThem = (con: number) =>
    con > 0 && (
      <div className="p-3 text-center">
        <Button size="sm" onClick={() => setSoHien((n) => n + MOI_LAN)}>
          Xem thêm {so(con)} video
        </Button>
      </div>
    );

  return (
    <>
      <PageHeader
        title="Kết quả video"
        goiY="Mỗi video gốc đi qua những bước nào, kẹt ở đâu và vì sao, thành phẩm nào đủ điều kiện vào hàng chờ đăng."
        actions={
          <Link
            to="/lich?tang=xu_ly#hang-doi"
            title="Máy đang xử lý video nào, và các lượt đang chờ tới lượt"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[13px] font-medium hover:border-line-strong"
          >
            <ListOrdered className="size-4" /> Hàng đợi xử lý
            {luotCho > 0 && <Badge tone="run">{luotCho} lượt chờ</Badge>}
          </Link>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Seg
          value={loc}
          onChange={(v) => datSp({ nhom: v === "tat_ca" ? null : v })}
          items={[
            { value: "tat_ca" as Loc, label: "Tất cả", count: tatCa.filter((x) => !qt || x.quy_trinh === qt).length },
            ...THU_TU.map((k) => ({ value: k as Loc, label: NHOM[k].nhan, count: dem(k), tone: NHOM[k].tone })),
          ]}
        />
        <select className="o-nhap-nho max-w-[260px]" value={qt} onChange={(e) => datSp({ qt: e.target.value || null })} aria-label="Lọc theo quy trình">
          <option value="">Mọi quy trình</option>
          {cacQt.con.map((q) => (
            <option key={q} value={q}>
              {q}
            </option>
          ))}
          {cacQt.xoa.length > 0 && (
            <optgroup label="Quy trình đã xoá">
              {cacQt.xoa.map((q) => (
                <option key={q} value={q}>
                  {q}
                </option>
              ))}
            </optgroup>
          )}
        </select>
        {locBuoc && (
          <span className="inline-flex h-8 items-center gap-1.5 rounded-md border border-warn/30 bg-warn/8 pr-1 pl-2.5 text-[12.5px] text-warn">
            Kẹt ở «{locBuoc}»
            <button type="button" aria-label="Bỏ lọc theo bước" onClick={() => datSp({ buoc: null })} className="rounded p-0.5 hover:bg-warn/15">
              <X className="size-3.5" />
            </button>
          </span>
        )}
        <label className="relative ml-auto">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" />
          <input className="o-nhap-nho w-64 pl-8" placeholder="Tìm tiêu đề, kênh..." value={tim} onChange={(e) => setTim(e.target.value)} />
        </label>
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(420px,36%)_minmax(0,1fr)]">
        <Card className={cn("overflow-hidden lg:sticky lg:top-[76px] lg:max-h-[calc(100dvh-96px)]", chon && "max-lg:hidden")}>
          <CardHeader
            icon={<ListChecks className="size-4" />}
            title={`${so(loc_.length)} video`}
            actions={
              <span className="hidden items-center gap-1 text-[11.5px] text-subtle xl:inline-flex">
                <span className="phim">↑</span>
                <span className="phim">↓</span> chuyển video
              </span>
            }
          />
          {ds.isPending ? (
            <SkeletonRows n={8} />
          ) : ds.isError && !ds.data ? (
            <div className="p-4">
              <ErrorBox error={ds.error} onRetry={() => ds.refetch()} />
            </div>
          ) : !loc_.length ? (
            <Empty icon={<CheckCircle2 className="size-7" />} title="Không có video nào khớp bộ lọc" />
          ) : (
            <div ref={dsRef} className="overflow-y-auto lg:max-h-[calc(100dvh-150px)]">
              {gom
                ? nhomDs.map((g) => {
                    const mo = moNhom(g.k);
                    const hienNhom = g.k === "da_dang" ? g.ds.slice(0, soHien) : g.ds;
                    return (
                      <div key={g.k}>
                        <DauNhom k={g.k} n={g.ds.length} mo={mo} onBat={g.k === "da_dang" && !chiDaDang ? () => setMoDaDang((x) => !x) : undefined} />
                        {mo ? (
                          <div className="divide-y divide-line">
                            {hienNhom.map((v) => (
                              <DongVideo key={v.ma} v={v} chon={v.ma === chon} onChon={() => datSp({ id: v.ma })} />
                            ))}
                            {g.k === "da_dang" && xemThem(g.ds.length - soHien)}
                          </div>
                        ) : (
                          <button type="button" onClick={() => setMoDaDang(true)} className="w-full px-3.5 py-2.5 text-left text-[12px] text-muted hover:bg-surface-2 hover:text-fg">
                            {so(g.ds.length)} video đã đăng xong, không cần làm gì. Bấm để hiện.
                          </button>
                        )}
                      </div>
                    );
                  })
                : (
                  <div className="divide-y divide-line">
                    {loc_.slice(0, soHien).map((v) => (
                      <DongVideo key={v.ma} v={v} chon={v.ma === chon} onChon={() => datSp({ id: v.ma })} />
                    ))}
                    {xemThem(loc_.length - soHien)}
                  </div>
                )}
            </div>
          )}
        </Card>
        <div ref={ctRef} className="min-w-0 max-lg:scroll-mt-28">
          <Card className="min-h-[420px]">
            {chon && (
              <button
                type="button"
                onClick={() => datSp({ id: null })}
                className="flex w-full items-center gap-1.5 border-b border-line px-4 py-2.5 text-[13px] font-medium text-accent hover:bg-surface-2 lg:hidden"
              >
                <ArrowLeft className="size-4" /> Danh sách video
              </button>
            )}
            {!chon ? (
              ds.data ? (
                <TongQuanKhiChuaChon
                  ds={tatCa}
                  onLoc={(nhom, q, buoc) => datSp({ nhom: nhom === "tat_ca" ? null : nhom, qt: q, buoc: buoc ?? null })}
                  onMo={(ma) => datSp({ id: ma })}
                />
              ) : (
                <SkeletonRows n={6} className="p-5" />
              )
            ) : ct.isPending ? (
              <div className="space-y-3 p-4">
                <Skeleton className="h-6 w-3/4" />
                <Skeleton className="h-20 w-full" />
                <SkeletonRows n={5} className="p-0" />
              </div>
            ) : ct.isError ? (
              <div className="p-4">
                <ErrorBox error={ct.error} onRetry={() => ct.refetch()} />
              </div>
            ) : ct.data ? (
              <ChiTiet d={ct.data} dong={dongChon} />
            ) : null}
          </Card>
        </div>
      </div>
    </>
  );
}
