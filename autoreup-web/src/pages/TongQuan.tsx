// Trung tâm điều hành: vòng khép kín, sản lượng, việc cần chú ý, việc đang chạy, sức khoẻ AI và hệ thống, hiệu quả từng công đoạn.
// Nhìn lướt trước, chi tiết khi cần (29/11/2026, người dùng: "trung tâm điều hành nhiều chữ quá đọc bị lú"): mặc định chỉ số, trạng thái và tiêu đề MỘT dòng;
// đoạn giải thích, cột phụ, bảng phân tích và các mục đang ổn nằm sau nút "Chi tiết" / "▾" (nhớ lựa chọn, `useMo`) hoặc chú thích khi rê chuột.
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  Clock,
  Download,
  Eye,
  Film,
  Gauge,
  HardDrive,
  PackageCheck,
  RotateCcw,
  Send,
  ServerCog,
  Sunrise,
  TriangleAlert,
  Workflow,
} from "lucide-react";
import { useBanTin, useChuY, useDang, useDieuPhoi, useHoatDong, useLuotXem, useQuanTri, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import { NHAN_TANG } from "@/api/viec";
import type { ChanDoanYoutube, ChuY, CongDoan, HanCheYoutube, HieuSuatYoutube } from "@/api/types";
import { cn } from "@/lib/cn";
import { gio, phanTram, rutGon, so, thoiLuong, tuongDoi } from "@/lib/format";
import { chuyenLienKet } from "@/lib/lien-ket";
import { docLuu, ghiLuu } from "@/lib/clipboard";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, Meter, PageHeader, Seg, Skeleton, SkeletonRows } from "@/components/ui/core";
import { NHAN_AI, NHAN_KHAU, toneAi, toneHeThong, toneKhau, type Tone } from "@/components/ui/tone";
import { VongKhepKin } from "@/components/VongKhepKin";

function LinkLienKet({ href, children, className }: { href: string | null; children: ReactNode; className?: string }) {
  const l = chuyenLienKet(href);
  if (l.to)
    return (
      <Link to={l.to} className={className}>
        {children}
      </Link>
    );
  return (
    <a href={l.href} target="_blank" rel="noreferrer" className={className}>
      {children}
    </a>
  );
}

/** Một phần chi tiết mở / thu được, nhớ lựa chọn theo `khoa` (mặc định thu). */
function useMo(khoa: string): [boolean, () => void] {
  const k = `autoreup-web-tq-mo-${khoa}`;
  const [mo, setMo] = useState(() => docLuu(k, false));
  return [
    mo,
    () => {
      ghiLuu(k, !mo);
      setMo(!mo);
    },
  ];
}

function NutMo({ mo, onClick, nhan = "Chi tiết" }: { mo: boolean; onClick: () => void; nhan?: string }) {
  return (
    <button type="button" onClick={onClick} aria-expanded={mo} className="inline-flex items-center gap-1 text-[12px] font-medium text-muted hover:text-fg">
      {mo ? "Thu gọn" : nhan}
      <ChevronDown className={cn("size-3.5 transition-transform", mo && "rotate-180")} />
    </button>
  );
}

/** Ô số: chỉ tên và số; câu giải nghĩa (`phu`) là chú thích khi rê chuột. */
function Kpi({ icon, nhan, gia, phu, tone }: { icon: ReactNode; nhan: string; gia: string; phu?: string; tone?: Tone }) {
  return (
    <Card className="p-4">
      <div title={phu}>
        <div className="flex items-center gap-2 text-muted [&>svg]:size-4">
          {icon}
          <span className="text-[12px]">{nhan}</span>
        </div>
        <div className={cn("so mt-2 text-[24px] leading-none font-semibold tracking-tight", tone === "err" ? "text-err" : "text-fg")}>{gia}</div>
      </div>
    </Card>
  );
}

function SanLuong({ soNgay }: { soNgay: number }) {
  const qt = useQuanTri(soNgay);
  const s = qt.data?.san_luong;
  if (qt.isPending)
    return (
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className="h-[92px]" />
        ))}
      </div>
    );
  if (!s) return qt.isError ? <ErrorBox error={qt.error} onRetry={() => qt.refetch()} /> : null;
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <Kpi icon={<Download />} nhan="Video lấy về" gia={so(s.lay_ve)} phu={`${soNgay} ngày qua`} />
      <Kpi icon={<Film />} nhan="Xử lý xong" gia={so(s.xu_ly_xong)} phu="lượt video qua đủ bước" />
      <Kpi icon={<PackageCheck />} nhan="Thành phẩm" gia={so(s.thanh_pham)} phu="đã lưu vào Kho" />
      <Kpi icon={<Send />} nhan="Đã đăng xong" gia={so(s.da_dang)} phu="Hoàn thành mọi nơi đăng" />
      <Kpi icon={<TriangleAlert />} nhan="Đang lỗi" gia={so(s.loi)} phu="video cần người xem" tone={s.loi ? "err" : undefined} />
      <Kpi
        icon={<Clock />}
        nhan="Thời gian / video"
        gia={s.giay_moi_video ? `${(s.giay_moi_video / 60).toFixed(s.giay_moi_video < 600 ? 1 : 0).replace(".", ",")} phút` : "–"}
        phu={s.giay_moi_video ? `máy làm việc TB · ${thoiLuong(s.giay_moi_video)}` : "thời gian máy làm việc TB"}
      />
    </div>
  );
}

/** Một mục cần chú ý: tiêu đề một dòng + nút xử lý; đoạn giải thích bấm "▾" mới hiện. */
function DongChuY({ e }: { e: ChuY }) {
  const tt = useThaoTac();
  const [mo, setMo] = useState(false);
  const tone: Tone = e.level === "error" ? "err" : e.level === "warn" ? "warn" : e.level === "info" ? "run" : "accent";   // info: đã có lần tự chạy sẽ làm tiếp
  const lamLai = e.do && typeof e.do === "object" && e.do.kieu === "lam_lai_buoc" ? e.do : null;
  return (
    <li className="px-4 py-2.5">
      {/* điện thoại: nút xuống hàng dưới tiêu đề, không thì tiêu đề dài bị ép còn một chữ mỗi dòng */}
      <div className="flex flex-wrap items-start gap-x-3 gap-y-1.5">
        <Dot tone={tone} className="mt-1.5" />
        <div className="min-w-0 flex-1 text-[13px] leading-5 font-medium text-fg">{e.title}</div>
        <div className="flex shrink-0 flex-wrap items-center justify-end gap-1.5 max-sm:w-full max-sm:justify-start max-sm:pl-5">
          {lamLai && (
            <Button size="xs" variant="subtle" icon={<RotateCcw className="size-3.5" />} onClick={() => tt.lamLaiNhom(lamLai.nguon, lamLai.buoc, lamLai.nhan_buoc)}>
              {lamLai.nhan}
            </Button>
          )}
          {/* cookie sắp / đã hết hạn: server gửi lệnh "settings" (không có href) */}
          {e.do === "settings" && (
            <Link
              to="/cai-dat"
              className="inline-flex h-7 items-center gap-1 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium text-fg hover:border-line-strong"
            >
              {e.action || "Mở Cài đặt"} <ArrowUpRight className="size-3.5 text-subtle" />
            </Link>
          )}
          {e.href && (
            <LinkLienKet
              href={e.href}
              className="inline-flex h-7 items-center gap-1 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium text-fg hover:border-line-strong"
            >
              {e.action || "Xem"} <ArrowUpRight className="size-3.5 text-subtle" />
            </LinkLienKet>
          )}
          {e.detail && (
            <button
              type="button"
              onClick={() => setMo(!mo)}
              aria-expanded={mo}
              aria-label={mo ? "Thu gọn chi tiết" : "Xem chi tiết"}
              title={mo ? "Thu gọn" : "Xem chi tiết"}
              className="inline-flex size-7 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg"
            >
              <ChevronDown className={cn("size-4 transition-transform", mo && "rotate-180")} />
            </button>
          )}
        </div>
      </div>
      {mo && e.detail && <p className="mt-1 pl-5 text-[12px] leading-5 text-muted">{e.detail}</p>}
    </li>
  );
}

function CanChuY() {
  const q = useChuY();
  const ds = q.data?.entries ?? [];
  const canLam = ds.filter((e) => e.level !== "info").length;   // mục "info" chỉ để biết: dây chuyền đã xếp lịch tự làm tiếp
  return (
    <Card>
      <CardHeader
        icon={<AlertTriangle className="size-4" />}
        title={
          <span id="chu-y" className="scroll-mt-24">
            Cần chú ý
          </span>
        }
        actions={canLam ? <Badge tone="warn">{canLam}</Badge> : ds.length ? <Badge tone="run">Dây chuyền tự làm tiếp</Badge> : <Badge tone="ok">Không có</Badge>}
      />
      {q.isPending ? (
        <SkeletonRows n={3} />
      ) : !ds.length ? (
        <Empty icon={<CheckCircle2 className="size-7 text-ok" />} title="Dây chuyền không có gì cần bạn can thiệp" />
      ) : (
        <ul className="divide-y divide-line">
          {ds.map((e) => (
            <DongChuY key={e.key} e={e} />
          ))}
        </ul>
      )}
    </Card>
  );
}

function DayChuyenGon() {
  const dp = useDieuPhoi();
  const ds = dp.data?.quy_trinh ?? [];
  return (
    <Card>
      <CardHeader
        icon={<Workflow className="size-4" />}
        title="Quy trình lớn"
        actions={
          <Link to="/day-chuyen" className="text-[12.5px] font-medium text-accent hover:underline">
            Mở bảng
          </Link>
        }
      />
      {dp.isPending ? (
        <SkeletonRows n={4} />
      ) : (
        <ul className="divide-y divide-line">
          {ds.map((q) => (
            <li key={q.id}>
              <Link to={`/day-chuyen?qt=${q.id}`} title={q.ly_do} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-4 py-2.5 hover:bg-surface-2">
                <div className="flex min-w-0 items-center gap-2">
                  <Dot tone={q.dang_chay ? "run" : toneKhau(q.trang_thai)} pulse={q.dang_chay} />
                  <span className="truncate text-[13px] font-medium">{q.ten}</span>
                </div>
                <div className="flex items-center gap-1" aria-label="Ba khâu: Lấy video · Xử lý · Đăng">
                  {q.khau.map((k) => (
                    <span
                      key={k.ma}
                      title={`${k.ten}: ${NHAN_KHAU[k.trang_thai]}`}
                      className={cn(
                        "h-2 w-7 rounded-full",
                        k.trang_thai === "loi" ? "bg-err" : k.trang_thai === "cho" ? "bg-warn" : k.trang_thai === "tot" ? "bg-ok" : "bg-idle/50",
                      )}
                    />
                  ))}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function DangChay() {
  const hd = useHoatDong();
  const tang = useTang();
  const dang = useDang();
  const runs = (hd.data?.runs ?? []).filter((r) => r.status === "running" || r.status === "queued");
  const crawls = (hd.data?.crawls ?? []).filter((c) => c.status === "running" || c.status === "listing");
  const jobs = hd.data?.jobs ?? [];
  const tangChay = (tang.data ?? []).filter((t) => t.dang_chay || (t.luot_cho ?? t.dang_cho));
  const dangBai = (dang.data?.viec ?? []).filter((v) => v.trang_thai === "running" || v.trang_thai === "queued");
  const tong = runs.length + crawls.length + jobs.length + dangBai.length + tangChay.length;
  const ganDay = (hd.data?.runs ?? []).filter((r) => r.status !== "running" && r.status !== "queued").slice(0, 4);
  return (
    <Card>
      <CardHeader icon={<Activity className="size-4" />} title="Đang chạy" actions={<Badge tone={tong ? "run" : "idle"} dot pulse={!!tong}>{tong ? `${tong} việc` : "Rảnh"}</Badge>} />
      <div className="divide-y divide-line">
        {hd.isPending && <SkeletonRows n={2} />}
        {runs.map((r) => {
          const it = r.items?.find((i) => i.status === "running");
          return (
            <div key={String(r.id ?? r.workflow_id)} className="px-4 py-2.5">
              <div className="flex items-center gap-2 text-[13px]">
                <Dot tone="run" pulse />
                <span className="truncate font-medium">{String(r.name ?? "Quy trình")}</span>
                <Badge tone={r.status === "queued" ? "idle" : "run"} className="ml-auto">
                  {r.status === "queued" ? "Chờ lượt" : "Xử lý"}
                </Badge>
              </div>
              {it && (
                <p className="mt-0.5 truncate pl-4 text-[11.5px] text-subtle" title={it.title}>
                  {rutGon(it.title, 70)}
                  {it.stage ? ` · ${it.stage}` : ""}
                </p>
              )}
            </div>
          );
        })}
        {crawls.map((c) => (
          <div key={c.id} className="px-4 py-2.5">
            <div className="flex items-center gap-2 text-[13px]">
              <Dot tone="run" pulse />
              <span className="truncate font-medium">Lấy video: {c.name}</span>
              <span className="so ml-auto text-[12px] text-muted">
                {c.done}/{c.total || "?"}
              </span>
            </div>
            {c.current && <p className="mt-0.5 truncate pl-4 text-[11.5px] text-subtle">{c.current}</p>}
          </div>
        ))}
        {jobs.map((j) => (
          <div key={j.id} className="flex items-center gap-2 px-4 py-2.5 text-[13px]">
            <Dot tone="run" pulse />
            <span className="truncate">{String(j.title ?? j.kind ?? "Tải vào Kho")}</span>
            {j.percent != null && <span className="so ml-auto text-[12px] text-muted">{Math.round(Number(j.percent))}%</span>}
          </div>
        ))}
        {dangBai.map((v) => (
          <div key={v.id} className="px-4 py-2.5">
            <div className="flex items-center gap-2 text-[13px]">
              <Dot tone={v.trang_thai === "queued" ? "idle" : "run"} pulse={v.trang_thai !== "queued"} />
              <span className="truncate font-medium">Đăng {v.nen_tang}: {v.ten}</span>
            </div>
            <p className="mt-0.5 truncate pl-4 text-[11.5px] text-subtle">{v.buoc}</p>
          </div>
        ))}
        {tangChay.map((t) => (
          <div key={t.tang} className="flex items-center gap-2 px-4 py-2.5 text-[13px]">
            <Dot tone="run" pulse={t.dang_chay} />
            <span>Tầng {NHAN_TANG[t.tang]}</span>
            <span className="ml-auto text-[12px] text-muted">{[t.dang_chay ? "đang chạy việc lịch" : "", (t.luot_cho ?? t.dang_cho) ? `${t.luot_cho ?? t.dang_cho} lượt chờ` : ""].filter(Boolean).join(" · ")}</span>
          </div>
        ))}
        {!hd.isPending && !tong && (
          <div className="px-4 py-3 text-[12.5px] text-muted">
            Không có việc nào đang chạy.
            {ganDay.length > 0 && (
              <ul className="mt-2 space-y-1">
                {ganDay.map((r) => (
                  <li key={String(r.id ?? r.workflow_id)} className="flex items-center gap-2 text-[12px]">
                    <Dot tone={r.status === "error" || Number(r.failed) > 0 ? "err" : "ok"} />
                    <span className="truncate">{String(r.name)}</span>
                    <span className="ml-auto text-subtle">{r.finished_at ? tuongDoi(r.finished_at as number) : ""}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

/** Dòng cuối khối AI / Hệ thống: tóm tắt các mục đang ổn (đã ẩn) và nút xem tất cả. */
function DongTomTatOn({ chu, mo, onMo, coAn }: { chu: string; mo: boolean; onMo: () => void; coAn: boolean }) {
  return (
    <div className="flex items-center gap-2 px-4 py-2 text-[12px] text-muted">
      <CheckCircle2 className="size-3.5 text-ok" />
      <span className="min-w-0 flex-1 truncate">{chu}</span>
      {coAn && <NutMo mo={mo} onClick={onMo} nhan="Xem tất cả" />}
    </div>
  );
}

function SucKhoeAi() {
  const qt = useQuanTri();
  const [mo, doiMo] = useMo("ai");
  const tatCa = qt.data?.ai ?? [];
  const vanDe = tatCa.filter((a) => a.trang_thai !== "san_sang" && a.trang_thai !== "tat");
  const ds = mo ? tatCa : vanDe;
  const san = tatCa.filter((a) => a.trang_thai === "san_sang").length;
  const tat = tatCa.filter((a) => a.trang_thai === "tat").length;
  return (
    <Card>
      <CardHeader
        icon={<Bot className="size-4" />}
        title="AI"
        actions={
          vanDe.length ? (
            <Badge tone={vanDe.some((a) => a.trang_thai === "loi") ? "err" : "warn"}>{vanDe.length} cần xem</Badge>
          ) : (
            <Link to="/he-thong" className="text-[12.5px] font-medium text-accent hover:underline">
              Chi tiết
            </Link>
          )
        }
      />
      {qt.isPending ? (
        <SkeletonRows n={4} />
      ) : (
        <ul className="divide-y divide-line">
          {ds.map((a) => (
            <li key={a.ma} className="flex items-center gap-2.5 px-4 py-2" title={a.vai_tro.join(" · ")}>
              <Dot tone={toneAi(a.trang_thai)} />
              <span className="min-w-0 flex-1 truncate text-[13px]">{a.ten}</span>
              <span className={cn("max-w-[55%] truncate text-right text-[11.5px]", a.trang_thai === "san_sang" ? "text-subtle" : "text-muted")} title={a.ly_do}>
                {a.trang_thai === "san_sang" ? (a.vai_tro[0] ?? NHAN_AI[a.trang_thai]) : a.ly_do}
              </span>
            </li>
          ))}
          <li>
            <DongTomTatOn chu={`${san} AI sẵn sàng${tat ? ` · ${tat} đang tắt` : ""}`} mo={mo} onMo={doiMo} coAn={tatCa.length > vanDe.length} />
          </li>
        </ul>
      )}
    </Card>
  );
}

function HeThongGon() {
  const qt = useQuanTri();
  const [mo, doiMo] = useMo("he-thong");
  const tatCa = qt.data?.he_thong ?? [];
  const vanDe = tatCa.filter((h) => h.trang_thai === "loi" || h.trang_thai === "canh_bao");
  const ds = mo ? tatCa : vanDe;
  return (
    <Card>
      <CardHeader
        icon={<ServerCog className="size-4" />}
        title="Hệ thống"
        actions={vanDe.length ? <Badge tone={vanDe.some((h) => h.trang_thai === "loi") ? "err" : "warn"}>{vanDe.length} cần xem</Badge> : null}
      />
      {qt.isPending ? (
        <SkeletonRows n={4} />
      ) : (
        <ul className="divide-y divide-line">
          {ds.map((h) => (
            <li key={h.ma} className="flex items-start gap-2.5 px-4 py-2">
              {h.ma === "o_dia" || h.ma === "du_lieu_tac_vu" ? <HardDrive className={cn("mt-0.5 size-3.5", h.trang_thai === "ok" ? "text-ok" : h.trang_thai === "loi" ? "text-err" : "text-warn")} /> : <Dot tone={toneHeThong(h.trang_thai)} className="mt-1.5" />}
              <div className="min-w-0 flex-1">
                <div className="text-[13px]">{h.ten}</div>
                <div className="truncate text-[11.5px] text-subtle" title={h.chi_tiet}>
                  {h.chi_tiet}
                </div>
              </div>
            </li>
          ))}
          <li>
            <DongTomTatOn
              chu={vanDe.length ? `${tatCa.length - vanDe.length} mục khác ổn` : `Mọi mục ổn (${tatCa.length}): trình duyệt, ổ đĩa, dữ liệu, cookie, đăng nhập`}
              mo={mo}
              onMo={doiMo}
              coAn={tatCa.length > vanDe.length}
            />
          </li>
        </ul>
      )}
    </Card>
  );
}

function HieuQuaCongDoan({ soNgay }: { soNgay: number }) {
  const qt = useQuanTri(soNgay);
  const ds: CongDoan[] = qt.data?.cong_doan.cong_doan.filter((c) => c.lan > 0) ?? [];
  const max = Math.max(1, ...ds.map((c) => c.ty_trong));
  const [mo, doiMo] = useMo("cong-doan");
  const cham = ds.find((c) => c.cham_nhat);
  const hayLoi = ds.find((c) => c.hay_loi_nhat);
  return (
    <Card>
      <CardHeader
        icon={<Gauge className="size-4" />}
        title="Hiệu quả từng công đoạn"
        sub={[cham ? `Chậm nhất: ${cham.ten} (${phanTram(cham.ty_trong)} thời gian)` : "", hayLoi ? `hay lỗi nhất: ${hayLoi.ten}` : ""].filter(Boolean).join(" · ") || undefined}
        actions={ds.length ? <NutMo mo={mo} onClick={doiMo} nhan="Xem bảng" /> : null}
        className={!mo && ds.length ? "border-b-0" : undefined}
      />
      {!mo && ds.length ? null : qt.isPending ? (
        <SkeletonRows n={6} />
      ) : !ds.length ? (
        <Empty title="Chưa có công đoạn nào chạy trong khoảng này" />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="border-b border-line text-left">
                {["Công đoạn", "Tỉ trọng thời gian", "Lượt", "Trung bình", "Trung vị", "Lâu nhất", "Lỗi"].map((h, i) => (
                  <th key={h} className={cn("nhan-nho px-3 py-2 font-semibold whitespace-nowrap first:pl-4 last:pr-4", i > 1 && "text-right")}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {ds.map((c) => (
                <tr key={c.ma} className="hover:bg-surface-2/60">
                  <td className="px-4 py-2.5">
                    <div className="flex items-center gap-2">
                      <span className="text-fg">{c.ten}</span>
                      {c.cham_nhat && <Badge tone="warn">Chậm nhất</Badge>}
                      {c.hay_loi_nhat && <Badge tone="err">Hay lỗi nhất</Badge>}
                    </div>
                    {c.loi_gan && (
                      <p className="mt-0.5 max-w-[520px] truncate text-[11.5px] text-err/90" title={c.loi_gan.loi}>
                        Lỗi gần nhất {gio(c.loi_gan.luc)}: {c.loi_gan.loi}
                      </p>
                    )}
                  </td>
                  <td className="w-[24%] min-w-[150px] px-3 py-2.5">
                    <div className="flex items-center gap-2">
                      <Meter value={c.ty_trong / max} tone={c.cham_nhat ? "warn" : "accent"} className="flex-1" />
                      <span className="so w-10 text-right text-muted">{phanTram(c.ty_trong)}</span>
                    </div>
                  </td>
                  <td className="so px-3 py-2.5 text-right whitespace-nowrap text-muted">{so(c.lan)}</td>
                  <td className="so px-3 py-2.5 text-right whitespace-nowrap">{thoiLuong(c.tb, true)}</td>
                  <td className="so px-3 py-2.5 text-right whitespace-nowrap text-muted">{thoiLuong(c.trung_vi, true)}</td>
                  <td className="so px-3 py-2.5 text-right whitespace-nowrap text-muted">{thoiLuong(c.lau_nhat, true)}</td>
                  <td className={cn("so px-3 py-2.5 pr-4 text-right whitespace-nowrap", c.loi ? "font-semibold text-err" : "text-subtle")}>{c.loi ? `${c.loi} · ${phanTram(c.ti_le_loi)}` : "0"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

const TEN_NT: Record<string, string> = { youtube: "YouTube", tiktok: "TikTok", facebook: "Facebook" };

/** Lượt xem sau khi đăng theo quy trình (28/11/2026): sổ bài đã đăng 30 ngày, đo mỗi sáng (chỉ đọc trên nền tảng). */
function LuotXemQuyTrinh() {
  const lx = useLuotXem();
  const tt = useThaoTac();
  const d = lx.data;
  const loiNt = Object.entries(d?.lan_cuoi?.nen_tang_loi ?? {});
  const loiBai = d?.loi_ds ?? [];
  const cotFb = d?.lan_cuoi?.cot_dung?.facebook;
  const [mo, doiMo] = useMo("luot-xem");
  const soHanChe = d?.han_che?.tom_tat?.han_che?.length ?? 0;
  const nhacThu = [soHanChe ? `${soHanChe} bài YouTube có vấn đề` : "", loiNt.length ? `không đo được ${loiNt.map(([nt]) => TEN_NT[nt] ?? nt).join(", ")}` : ""].filter(Boolean).join(" · ");
  return (
    <Card>
      <CardHeader
        icon={<Eye className="size-4" />}
        title="Lượt xem theo quy trình"
        sub={d ? (d.lan_cuoi ? `${so(d.so_bai)} bài · đo lúc ${gio(d.lan_cuoi.luc)}` : `lần đo đầu ${gio(d.ke_tiep)}`) : undefined}
        actions={
          d ? (
            <>
              <NutMo mo={mo} onClick={doiMo} />
              <Button size="xs" variant="subtle" loading={d.dang_chay} onClick={() => tt.capNhatLuotXem()} title="Đo ngay: mở YouTube, TikTok Studio, Business Suite để ĐỌC số lượt xem, không bấm gì">
                {d.dang_chay ? "Đang đo..." : "Cập nhật"}
              </Button>
            </>
          ) : null
        }
      />
      {lx.isPending ? (
        <SkeletonRows n={3} />
      ) : lx.isError ? (
        <p className="px-4 py-3 text-[12px] text-muted">Server chưa có tính năng này (cần khởi động lại AutoReup bản mới).</p>
      ) : !d?.so_bai ? (
        <Empty title="Chưa có bài nào trong sổ">Sổ ghi các thành phẩm đã đăng từ 28/11/2026; bài đã dọn trước đó không còn dữ liệu để theo dõi.</Empty>
      ) : !d.quy_trinh.length ? (
        <Empty title="Chưa đo lượt xem">Lần đo tới {gio(d.ke_tiep)}, hoặc bấm Cập nhật.</Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="border-b border-line text-left">
                {["Quy trình", "Bài", "Lượt xem", "+24 giờ", ...(mo ? ["TB / bài", "Theo nền tảng", "Bài nhiều lượt xem nhất"] : [])].map((h, i) => (
                  <th key={h} className={cn("nhan-nho px-3 py-2 font-semibold whitespace-nowrap first:pl-4 last:pr-4", i > 0 && i < 5 && "text-right")}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {d.quy_trinh.map((g) => (
                <tr key={g.ten} className="hover:bg-surface-2/60">
                  <td className="max-w-[220px] truncate px-4 py-2.5 text-fg" title={g.ten}>
                    {g.ten}
                  </td>
                  <td className="so px-3 py-2.5 text-right text-muted">{so(g.so_bai)}</td>
                  <td className="so px-3 py-2.5 text-right font-semibold">{so(g.xem)}</td>
                  <td className={cn("so px-3 py-2.5 text-right", g.tang_24h ? "text-ok" : "text-subtle", !mo && "pr-4")}>{g.tang_24h ? `+${so(g.tang_24h)}` : "0"}</td>
                  {mo && (
                    <>
                      <td className="so px-3 py-2.5 text-right text-muted">{so(g.tb)}</td>
                      <td className="px-3 py-2.5 whitespace-nowrap text-muted">
                        {Object.entries(g.nen_tang)
                          .map(([nt, n]) => `${TEN_NT[nt] ?? nt} ${so(n)}`)
                          .join(" · ")}
                      </td>
                      <td className="max-w-[260px] truncate px-3 py-2.5 pr-4" title={g.top[0]?.title}>
                        {g.top[0] ? (
                          <>
                            <span className="so text-muted">{so(g.top[0].xem)}</span> {g.top[0].title}
                          </>
                        ) : (
                          "–"
                        )}
                      </td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!mo && nhacThu && (
        <button type="button" onClick={doiMo} className="flex w-full items-center gap-2 border-t border-line px-4 py-2 text-left text-[12px] text-warn hover:bg-surface-2/60">
          <TriangleAlert className="size-3.5" />
          {nhacThu} · bấm để xem
        </button>
      )}
      {mo && (loiNt.length > 0 || loiBai.length > 0 || (cotFb && cotFb !== "Lượt xem")) && (
        <div className="space-y-0.5 border-t border-line px-4 py-2 text-[11.5px]">
          {loiNt.map(([nt, loi]) => (
            <div key={nt} className="truncate text-warn" title={loi}>
              Không đo được {TEN_NT[nt] ?? nt}: {loi}
            </div>
          ))}
          {loiBai.length > 0 && (
            <div className="truncate text-muted" title={loiBai.map((x) => `${x.nen_tang} · ${x.title}: ${x.loi}`).join("\n")}>
              {loiBai.length} bài chưa có số: {loiBai[0].nen_tang} · {rutGon(loiBai[0].title, 40)} ({loiBai[0].loi})
              {loiBai.length > 1 ? ` và ${loiBai.length - 1} bài khác` : ""}
            </div>
          )}
          {cotFb && cotFb !== "Lượt xem" && <div className="text-muted">Facebook không có cột lượt xem: số Facebook là «{cotFb}».</div>}
        </div>
      )}
      {mo && d?.han_che && <HanCheYoutubeDong hc={d.han_che} />}
    </Card>
  );
}

/** Hạn chế của bài YouTube (28/11/2026): cột "Thông báo" (bản quyền, vi phạm...) và "Chế độ hiển thị" của YouTube Studio, đọc cùng lượt đo lượt xem. */
function HanCheYoutubeDong({ hc }: { hc: HanCheYoutube }) {
  const t = hc.tom_tat;
  const loi = Object.entries(hc.loi ?? {});
  if (hc.dang_chay && !t) return <div className="border-t border-line px-4 py-2 text-[11.5px] text-muted">Đang đọc hạn chế bài đăng trên YouTube Studio...</div>;
  if (!t && !loi.length) return null;
  const ds = t?.han_che ?? [];
  return (
    <div className="space-y-0.5 border-t border-line px-4 py-2 text-[11.5px]">
      {t && (
        <div className={ds.length ? "text-warn" : "text-muted"}>
          YouTube Studio{hc.luc ? ` (đọc ${gio(hc.luc)})` : ""}:{" "}
          {!t.so_bai
            ? "chưa thấy bài nào của AutoReup trong bảng Nội dung."
            : ds.length
              ? `${ds.length}/${so(t.so_bai)} bài có vấn đề`
              : `${so(t.so_bai)} bài, không bài nào bị hạn chế hay chưa công khai: 0 lượt xem là do chưa được đề xuất, không phải bị chặn.`}
        </div>
      )}
      {ds.slice(0, 5).map((x, i) => (
        <div key={i} className="truncate text-warn" title={`${x.kenh} · ${x.tieu_de}: ${x.van_de}`}>
          {x.kenh} · {rutGon(x.tieu_de, 50)}: {x.van_de}
        </div>
      ))}
      {ds.length > 5 && <div className="text-muted">và {ds.length - 5} bài khác (xem ở Cần chú ý)</div>}
      {loi.map(([kenh, l]) => (
        <div key={kenh} className="truncate text-warn" title={l}>
          Không đọc được YouTube Studio của {kenh}: {l}
        </div>
      ))}
      {t?.hieu_suat && <HieuSuatYoutubeKhoi hs={t.hieu_suat} />}
    </div>
  );
}

const NHAN_CHAN_DOAN: Record<ChanDoanYoutube, { nhan: string; tone: string }> = {
  it_hien_thi: { nhan: "Ít hiển thị", tone: "text-warn" },
  ctr_thap: { nhan: "CTR thấp", tone: "text-warn" },
  giu_chan_thap: { nhan: "Bỏ sớm", tone: "text-warn" },
  on: { nhan: "Ổn", tone: "text-ok" },
  moi: { nhan: "Mới đăng", tone: "text-muted" },
  khong_ro: { nhan: "Không rõ", tone: "text-muted" },
};
const pt = (x: number | null | undefined) => (x == null ? "–" : `${String(x).replace(".", ",")}%`);

/** Hiệu suất YouTube 28 ngày (28/11/2026): số lần hiển thị, CTR, thời lượng xem trung bình, nguồn lưu lượng, đọc ở "Chế độ nâng cao" của YouTube Studio
 *  Analytics cùng lượt đo; mỗi bài AutoReup được chẩn đoán theo phễu (hiển thị → bấm → xem). */
function HieuSuatYoutubeKhoi({ hs }: { hs: HieuSuatYoutube }) {
  const [moRong, setMoRong] = useState(false);
  const xet = hs.bai.filter((b) => b.chan_doan !== "moi" && b.chan_doan !== "khong_ro");
  const ds = [...hs.bai].sort((a, b) => Number(a.chan_doan === "on") - Number(b.chan_doan === "on") || (a.hien_thi ?? 0) - (b.hien_thi ?? 0));
  const hien = moRong ? ds : ds.slice(0, 5);
  return (
    <div className="mt-1.5 space-y-1.5 border-t border-dashed border-line pt-1.5">
      <div>
        <span className="font-semibold text-fg">Hiệu suất 28 ngày (Analytics):</span>{" "}
        <span className={hs.ket_luan && !hs.dem.on ? "text-warn" : "text-muted"}>{hs.ket_luan || "chưa có bài đủ 2 ngày để xét."}</span>
      </div>
      {hs.shorts != null && (
        <div className="text-muted">
          Lượt xem 28 ngày theo nguồn: Shorts {pt(hs.shorts)} · Tìm kiếm {pt(hs.tim_kiem)} · Đề xuất (trang chủ + video đề xuất) {pt(hs.de_xuat)}
        </div>
      )}
      {hs.kenh.length > 0 && (
        <table className="w-full">
          <thead>
            <tr className="text-left text-muted">
              {["Kênh", "Đăng ký", "Lượt xem", "Hiển thị", "CTR", "Xem TB", "Nguồn chính"].map((h, i) => (
                <th key={h} className={cn("py-0.5 pr-3 font-medium whitespace-nowrap", i > 0 && i < 6 && "text-right")}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {hs.kenh.map((k) => (
              <tr key={k.ten}>
                <td className="max-w-[180px] truncate py-0.5 pr-3 text-fg" title={k.loi ? `${k.ten}: ${k.loi}` : k.ten}>
                  {k.ten}
                  {k.loi && <span className="text-warn"> (đọc thiếu)</span>}
                </td>
                <td className="so py-0.5 pr-3 text-right">{so(k.dang_ky)}</td>
                <td className="so py-0.5 pr-3 text-right">{so(k.xem)}</td>
                <td className="so py-0.5 pr-3 text-right">{so(k.hien_thi)}</td>
                <td className="so py-0.5 pr-3 text-right">{pt(k.ctr)}</td>
                <td className="so py-0.5 pr-3 text-right">{k.avd == null ? "–" : thoiLuong(k.avd, true)}</td>
                <td className="max-w-[260px] truncate py-0.5 text-muted" title={k.nguon.map((n) => `${n.ten}: ${so(n.xem)} (${pt(n.ty_le)})`).join("\n")}>
                  {k.nguon.length ? k.nguon.slice(0, 2).map((n) => `${n.ten} ${pt(n.ty_le)}`).join(" · ") : "–"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {ds.length > 0 && (
        <div className="space-y-0.5">
          <div className="text-muted">
            Bài AutoReup ({so(xet.length)} bài đủ 2 ngày):{" "}
            {(["it_hien_thi", "ctr_thap", "giu_chan_thap", "on"] as const)
              .filter((m) => hs.dem[m])
              .map((m) => `${NHAN_CHAN_DOAN[m].nhan} ${hs.dem[m]}`)
              .join(" · ") || "chưa có"}
          </div>
          {hien.map((b, i) => (
            <div key={`${b.ma ?? b.tieu_de}-${i}`} className="flex items-baseline gap-2" title={`${b.kenh} · ${b.tieu_de}\n${b.cau}`}>
              <span className={cn("w-[74px] shrink-0 font-medium", NHAN_CHAN_DOAN[b.chan_doan]?.tone)}>{NHAN_CHAN_DOAN[b.chan_doan]?.nhan ?? b.chan_doan}</span>
              <span className="min-w-0 flex-1 truncate">
                <span className="text-muted">{b.kenh} ·</span> {b.tieu_de}
              </span>
              <span className="so shrink-0 text-muted">{b.cau}</span>
            </div>
          ))}
          {ds.length > 5 && (
            <button type="button" className="text-accent hover:underline" onClick={() => setMoRong((x) => !x)}>
              {moRong ? "Thu gọn" : `Xem cả ${ds.length} bài`}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

/** Bản tin buổi sáng (28/11/2026): những gì dây chuyền làm được từ bản tin trước; cài giờ / bật tắt ở trang Hệ thống. */
function BanTinSang() {
  const bt = useBanTin();
  const tt = useThaoTac();
  const [mo, doiMo] = useMo("ban-tin");
  const g = bt.data?.gan_nhat;
  const coChiTiet = !!g && (g.xu_ly.length > 0 || g.loi_ds.length > 0 || (g.dang?.length ?? 0) > 0);
  const o = (nhan: string, gia: ReactNode, tone?: string) => (
    <div className="rounded-md border border-line bg-surface-2 px-2.5 py-1.5">
      <div className="text-[11px] text-muted">{nhan}</div>
      <div className={cn("so text-[15px] font-semibold", tone)}>{gia}</div>
    </div>
  );
  return (
    <Card>
      <CardHeader
        icon={<Sunrise className="size-4" />}
        title="Bản tin sáng"
        sub={bt.data ? (bt.data.bat ? (g ? `Từ ${gio(g.tu)} đến ${gio(g.den)}` : `Lần tới ${gio(bt.data.ke_tiep)}`) : "Đang tắt: bật ở trang Hệ thống") : undefined}
        actions={
          bt.data ? (
            <Button size="xs" variant="subtle" onClick={() => tt.taoBanTinNgay()} title="Tạo bản tin từ bản tin trước tới giờ; bản tin sáng hôm sau sẽ tính từ lúc này">
              Tạo ngay
            </Button>
          ) : null
        }
      />
      {bt.isPending ? (
        <SkeletonRows n={3} />
      ) : bt.isError ? (
        <p className="px-4 py-3 text-[12px] text-muted">Server chưa có tính năng này (cần khởi động lại AutoReup bản mới).</p>
      ) : !g ? (
        <Empty title="Chưa có bản tin nào">Bản tin đầu tiên được tạo lúc {bt.data?.gio} sáng mai, hoặc bấm Tạo ngay.</Empty>
      ) : (
        <div className="space-y-3 px-4 py-3 text-[12.5px]">
          {g.thong_bao && !g.thong_bao.ok && g.thong_bao.loi !== "tắt" && <div className="text-[11.5px] text-warn">Thông báo Windows không hiện được: {g.thong_bao.loi}</div>}
          <div className="grid grid-cols-2 gap-2">
            {o("Xử lý xong", <>{g.xong}{g.loi ? <span className="text-[12px] font-medium text-err"> · {g.loi} lỗi</span> : null}</>)}
            {o("Bài mới lên", g.dang ? g.dang.length : "–")}
            {o("Sẵn sàng đăng", g.tong_cho_dang)}
            {o("Cần chú ý", g.can_chu_y.loi + g.can_chu_y.canh_bao, g.can_chu_y.loi ? "text-err" : g.can_chu_y.canh_bao ? "text-warn" : undefined)}
          </div>
          {g.luot_xem && (
            <div className="text-[12px]">
              <span className="text-muted">Lượt xem 24 giờ qua:</span> <span className="so font-semibold text-ok">+{so(g.luot_xem.tang_24h)}</span>
              <span className="text-muted">
                {" "}
                · tổng {so(g.luot_xem.xem)} trên {so(g.luot_xem.so_bai)} bài
              </span>
            </div>
          )}
          {coChiTiet && (
            <div className="flex justify-end">
              <NutMo mo={mo} onClick={doiMo} />
            </div>
          )}
          {mo && g.xu_ly.length > 0 && (
            <ul className="space-y-1">
              {g.xu_ly.map((x) => (
                <li key={x.ten} className="flex items-center gap-2">
                  <span className="min-w-0 flex-1 truncate" title={x.ten}>
                    {x.ten}
                  </span>
                  <span className="so shrink-0 text-muted">
                    {x.xong} xong{x.loi ? <span className="text-err"> · {x.loi} lỗi</span> : null}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {mo && g.loi_ds.length > 0 && (
            <div className="space-y-1 border-t border-line pt-2">
              {g.loi_ds.map((x) => (
                <Link key={x.id} to={`/ket-qua?id=${encodeURIComponent(x.id)}`} className="block hover:underline">
                  <span className="text-err">Lỗi:</span> <span className="font-medium">{rutGon(x.title, 60)}</span>
                  {x.loi && <span className="block truncate text-[11.5px] text-muted" title={x.loi}>{x.loi}</span>}
                </Link>
              ))}
            </div>
          )}
          {mo && g.dang && g.dang.length > 0 && (
            <div className="space-y-0.5 border-t border-line pt-2 text-[12px]">
              {g.dang.slice(0, 5).map((x) => (
                <div key={`${x.id}-${x.nen_tang}`} className="truncate" title={x.title}>
                  <span className="text-muted">{x.nen_tang} ·</span> {x.title}
                </div>
              ))}
              {g.dang.length > 5 && <div className="text-muted">và {g.dang.length - 5} bài khác</div>}
            </div>
          )}
          {mo && g.dang === null && <p className="text-[11.5px] text-muted">Số bài mới lên có từ bản tin thứ hai (bản tin đầu chụp lại các bài đã đăng để so).</p>}
        </div>
      )}
    </Card>
  );
}

export function TongQuan() {
  const [soNgay, setSoNgay] = useState<"7" | "30">("7");
  const n = Number(soNgay);
  const qt = useQuanTri(n);
  return (
    <>
      <PageHeader
        title="Trung tâm điều hành"
        actions={
          <>
            {qt.data && <span className="text-[12px] text-subtle">Cập nhật {gio(qt.data.luc)}</span>}
            <Seg
              value={soNgay}
              onChange={setSoNgay}
              items={[
                { value: "7", label: "7 ngày" },
                { value: "30", label: "30 ngày" },
              ]}
            />
          </>
        }
      />
      <div className="space-y-5">
        <VongKhepKin nhe />
        <SanLuong soNgay={n} />
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.7fr)_minmax(320px,1fr)]">
          <div className="min-w-0 space-y-5">
            <CanChuY />
            <DayChuyenGon />
            <LuotXemQuyTrinh />
          </div>
          <div className="min-w-0 space-y-5">
            <BanTinSang />
            <DangChay />
            <SucKhoeAi />
            <HeThongGon />
          </div>
        </div>
        <HieuQuaCongDoan soNgay={n} />
      </div>
    </>
  );
}
