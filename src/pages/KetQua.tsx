// Kết quả video: mỗi video gốc một dòng (tiến độ bước, nhóm), bên phải là dòng thời gian từng bước, lỗi, thành phẩm vào được hàng chờ Studio.
import { useDeferredValue, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { AlertTriangle, CheckCircle2, ChevronDown, Eye, ListChecks, PackageCheck, RotateCcw, Search, ShieldCheck } from "lucide-react";
import { useKetQua, useKetQuaChiTiet } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { KetQuaChiTiet, KetQuaDong, NhomBuoc, NhomKetQua } from "@/api/types";
import { cn } from "@/lib/cn";
import { dongHo, gio, ngayGio, so, thoiLuong } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, Meter, PageHeader, Seg, Skeleton, SkeletonRows, Tag, Xoay } from "@/components/ui/core";
import { NHAN_BUOC, toneBuoc, type Tone } from "@/components/ui/tone";
import { HopKetQuaBuoc } from "@/features/kho/KetQuaBuoc";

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

function DongVideo({ v, chon, onChon }: { v: KetQuaDong; chon: boolean; onChon: () => void }) {
  const nh = nhomCua(v);
  const n = NHOM[nh] ?? { nhan: v.nhom, tone: "idle" as Tone };
  return (
    <button
      type="button"
      onClick={onChon}
      className={cn("block w-full border-l-2 px-4 py-2.5 text-left transition-colors", chon ? "border-l-accent bg-surface-3" : "border-l-transparent hover:bg-surface-2")}
    >
      <div className="flex items-start gap-2">
        {nh === "dang_xu_ly" ? <Xoay className="mt-0.5" /> : <Dot tone={n.tone} className="mt-1.5" />}
        <div className="min-w-0 flex-1">
          <div className="line-clamp-2 text-[12.5px] leading-[18px] font-medium text-fg">{v.tieu_de}</div>
          <div className="mt-1 flex items-center gap-2 text-[11.5px] text-subtle">
            <span className="truncate">{v.quy_trinh ?? "Chưa rõ quy trình"}</span>
            <span className="ml-auto shrink-0">{gio(v.luc)}</span>
          </div>
          <div className="mt-1.5 flex items-center gap-2">
            <Meter value={v.nhom_tong ? v.nhom_xong / v.nhom_tong : 0} tone={n.tone === "idle" ? "ok" : n.tone} className="flex-1" />
            <span className="so text-[11px] text-muted">
              {v.nhom_xong}/{v.nhom_tong}
            </span>
          </div>
        </div>
      </div>
    </button>
  );
}

type XemBuoc = { key: string; label: string };

function BuocO({ b, ma, chay, onXem }: { b: NhomBuoc; ma: string; chay: boolean; onXem: (x: XemBuoc) => void }) {
  const tt = useThaoTac();
  const [mo, setMo] = useState(b.state === "running" || b.state === "failed");
  const tone = toneBuoc(b.state);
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
          <Badge tone={tone}>{NHAN_BUOC[b.state] ?? b.state}</Badge>
          {b.state === "running" && b.phan_tram != null && <span className="so text-[12px] text-run">{Math.round(b.phan_tram)}%</span>}
          <span className="so ml-auto text-[12px] text-muted">{thoiGian ? thoiLuong(thoiGian, true) : ""}</span>
        </div>
        {b.state === "running" && b.tien_do && <p className="mt-1 text-[12px] text-run">{b.tien_do}</p>}
        {b.state === "stale" && (
          <p className="mt-1 text-[12px] text-warn">{b.stale_why === "buoc_truoc" ? `Bước đứng trước (${b.stale_by ?? "?"}) cần làm lại` : "Tuỳ chọn của quy trình đã đổi sau lần chạy này"}</p>
        )}
        {b.error && <p className="mt-1 rounded-md bg-err/8 px-2 py-1.5 text-[12px] leading-5 text-err">{b.error}</p>}
        {(b.state === "pending" || b.state === "stale") && b.can?.length ? <p className="mt-1 text-[11.5px] text-subtle">Cần xong trước: {b.can.join(", ")}</p> : null}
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
                  <span className="text-fg">{s.name}</span>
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

function ChiTiet({ d }: { d: KetQuaChiTiet }) {
  const tt = useThaoTac();
  const chay = d.flow === "running";
  const noiTiep = d.nhom.filter((n) => n.doan !== "doc_lap");
  const docLap = d.nhom.filter((n) => n.doan === "doc_lap");
  const [xem, setXem] = useState<XemBuoc | null>(null);
  return (
    <div className="space-y-4 p-4">
      <HopKetQuaBuoc ma={d.ma} buoc={xem} onClose={() => setXem(null)} />
      <div>
        <h2 className="text-[15px] leading-6 font-semibold text-fg">{d.tieu_de}</h2>
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[12px] text-muted">
          <Tag>{d.nen_tang}</Tag>
          <Tag>{d.kenh}</Tag>
          {d.thoi_luong ? <Tag>{dongHo(d.thoi_luong)}</Tag> : null}
          {d.quy_trinh && <Tag>{d.quy_trinh}</Tag>}
          {d.flow && (
            <Badge tone={toneBuoc(d.flow === "done" ? "done" : d.flow === "error" ? "failed" : d.flow)} dot spin={chay}>
              {NHAN_BUOC[d.flow === "error" ? "failed" : d.flow] ?? d.flow}
            </Badge>
          )}
          <div className="ml-auto flex gap-1.5">
            <Link to={`/kho?mo=${encodeURIComponent(d.ma)}`} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[12.5px] font-medium hover:border-line-strong">
              Mở ở Kho
            </Link>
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
      {d.ly_do.length > 0 && (
        <div className="rounded-lg border border-warn/25 bg-warn/6 px-3.5 py-2.5">
          <div className="mb-1 text-[12px] font-medium text-warn">Vì sao chưa vào hàng chờ Studio</div>
          <ul className="space-y-0.5 text-[12.5px] leading-5 text-fg">
            {d.ly_do.map((l, i) => (
              <li key={i}>· {l}</li>
            ))}
          </ul>
        </div>
      )}
      <div className={cn("grid gap-4", docLap.length ? "lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]" : "")}>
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
      {d.thanh_pham.length > 0 && (
        <section>
          <div className="nhan-nho mb-2">Thành phẩm</div>
          <ul className="space-y-2">
            {d.thanh_pham.map((t) => (
              <li key={t.id} className="rounded-lg border border-line px-3.5 py-2.5">
                <div className="flex items-start gap-2.5">
                  <PackageCheck className={cn("mt-0.5 size-4 shrink-0", t.san_sang ? "text-ok" : "text-warn")} />
                  <div className="min-w-0 flex-1">
                    <div className="text-[13px] font-medium">{t.tieu_de}</div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5">
                      <Badge tone={t.da_hoan_thanh ? "idle" : t.san_sang ? "ok" : "warn"}>{t.da_hoan_thanh ? "Đã Hoàn thành" : t.san_sang ? "Vào được hàng chờ Studio" : "Chưa đủ điều kiện"}</Badge>
                      {t.duyet_tay && <Badge tone="accent">Duyệt tay {gio(t.duyet_tay.at)}</Badge>}
                      {t.mat_file && <Badge tone="err">Mất file</Badge>}
                    </div>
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

function TomTatKhiChuaChon({ ds }: { ds: KetQuaDong[] }) {
  const dem = Object.fromEntries(THU_TU.map((k) => [k, ds.filter((x) => nhomCua(x) === k).length]));
  const loi = ds.filter((x) => x.nhom === "loi" || x.nhom === "thieu").slice(0, 6);
  return (
    <div className="space-y-4 p-5">
      <p className="text-[13px] text-muted">Chọn một video bên trái để xem từng bước, lỗi và thành phẩm. Tổng quan hiện tại:</p>
      <div className="grid grid-cols-3 gap-2.5">
        {THU_TU.map((k) => (
          <div key={k} className="rounded-lg border border-line bg-surface-2/60 p-3">
            <div className="flex items-center gap-1.5 text-[12px] text-muted">
              <Dot tone={NHOM[k].tone} /> {NHOM[k].nhan}
            </div>
            <div className="so mt-1 text-[20px] font-semibold">{so(dem[k])}</div>
          </div>
        ))}
      </div>
      {loi.length > 0 && (
        <div>
          <div className="nhan-nho mb-2">Video cần xem trước</div>
          <ul className="space-y-1 text-[12.5px]">
            {loi.map((v) => (
              <li key={v.ma} className="flex items-center gap-2">
                <Dot tone={NHOM[nhomCua(v)].tone} />
                <span className="truncate">{v.tieu_de}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function KetQua() {
  const ds = useKetQua();
  const [sp, setSp] = useSearchParams();
  const chon = sp.get("id");
  const loc = (sp.get("nhom") as Loc) || "tat_ca";
  const qt = sp.get("qt") ?? "";
  const [tim, setTim] = useState("");
  const timHoan = useDeferredValue(tim);
  const [soHien, setSoHien] = useState(120);
  const ct = useKetQuaChiTiet(chon);
  const tatCa = ds.data ?? [];
  const cacQt = useMemo(() => [...new Set(tatCa.map((x) => x.quy_trinh).filter(Boolean) as string[])].sort(), [tatCa]);
  const loc_ = useMemo(() => {
    const t = timHoan.trim().toLowerCase();
    return tatCa.filter((x) => (loc === "tat_ca" || nhomCua(x) === loc) && (!qt || x.quy_trinh === qt) && (!t || x.tieu_de.toLowerCase().includes(t) || x.kenh.toLowerCase().includes(t)));
  }, [tatCa, loc, qt, timHoan]);
  const datSp = (k: string, v: string | null) => {
    const s = new URLSearchParams(sp);
    if (v) s.set(k, v);
    else s.delete(k);
    setSp(s, { replace: true });
  };
  const dem = (k: NhomHien) => tatCa.filter((x) => nhomCua(x) === k && (!qt || x.quy_trinh === qt)).length;

  return (
    <>
      <PageHeader title="Kết quả video" sub="Mỗi video gốc đi qua những bước nào, bước nào lỗi hay cần làm lại, thành phẩm nào đủ điều kiện vào hàng chờ đăng." />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Seg
          value={loc}
          onChange={(v) => datSp("nhom", v === "tat_ca" ? null : v)}
          items={[
            { value: "tat_ca" as Loc, label: "Tất cả", count: tatCa.filter((x) => !qt || x.quy_trinh === qt).length },
            ...THU_TU.map((k) => ({ value: k as Loc, label: NHOM[k].nhan, count: dem(k), tone: NHOM[k].tone })),
          ]}
        />
        <select className="o-nhap-nho max-w-[260px]" value={qt} onChange={(e) => datSp("qt", e.target.value || null)} aria-label="Lọc theo quy trình">
          <option value="">Mọi quy trình</option>
          {cacQt.map((q) => (
            <option key={q} value={q}>
              {q}
            </option>
          ))}
        </select>
        <label className="relative ml-auto">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" />
          <input className="o-nhap-nho w-64 pl-8" placeholder="Tìm tiêu đề, kênh..." value={tim} onChange={(e) => setTim(e.target.value)} />
        </label>
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[400px_minmax(0,1fr)]">
        <Card className="overflow-hidden lg:sticky lg:top-[76px] lg:max-h-[calc(100dvh-96px)]">
          <CardHeader icon={<ListChecks className="size-4" />} title={`${so(loc_.length)} video`} />
          {ds.isPending ? (
            <SkeletonRows n={8} />
          ) : ds.isError && !ds.data ? (
            <div className="p-4">
              <ErrorBox error={ds.error} onRetry={() => ds.refetch()} />
            </div>
          ) : !loc_.length ? (
            <Empty icon={<CheckCircle2 className="size-7" />} title="Không có video nào khớp bộ lọc" />
          ) : (
            <div className="divide-y divide-line overflow-y-auto lg:max-h-[calc(100dvh-150px)]">
              {loc_.slice(0, soHien).map((v) => (
                <DongVideo key={v.ma} v={v} chon={v.ma === chon} onChon={() => datSp("id", v.ma)} />
              ))}
              {loc_.length > soHien && (
                <div className="p-3 text-center">
                  <Button size="sm" onClick={() => setSoHien((n) => n + 120)}>
                    Xem thêm {so(loc_.length - soHien)} video
                  </Button>
                </div>
              )}
            </div>
          )}
        </Card>
        <Card className="min-h-[420px]">
          {!chon ? (
            <TomTatKhiChuaChon ds={tatCa} />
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
            <ChiTiet d={ct.data} />
          ) : null}
        </Card>
      </div>
    </>
  );
}
