// Dây chuyền khép kín: mỗi quy trình lớn một hàng, ba khâu Lấy video → Xử lý → Đăng, cột cuối là mức tự động.
// Bấm hàng mở ngăn chi tiết: lý do từng khâu, gợi ý sửa của server, việc lịch của khâu (bật / chạy / sửa), nút Khép kín.
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { ArrowRight, ChevronRight, Link2, Play, Plus, RotateCcw, Workflow } from "lucide-react";
import { useDieuPhoi, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import { laLichQuyTrinh, type HanhDong, type Khau, type QuyTrinhLon, type Tang, type ViecLich } from "@/api/types";
import { cn } from "@/lib/cn";
import { gio, so } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, PageHeader, Seg, SkeletonRows, Tag, Xoay } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { NHAN_KHAU, TONE_BORDER_L, toneKhau } from "@/components/ui/tone";
import { VongKhepKin } from "@/components/VongKhepKin";
import { DongViec } from "@/features/DongViec";
import { HanhDongNut } from "@/features/HanhDongNut";
import { HopThoaiViec, type MauViec } from "@/features/HopThoaiViec";
import { HopThoaiKhepKin } from "@/features/KhepKin";

type Loc = "tat_ca" | "loi" | "cho" | "tot";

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

function OKhau({ k, chay }: { k: Khau; chay: boolean }) {
  const tone = chay ? "run" : toneKhau(k.trang_thai);
  return (
    // Nền surface-2 (không tô màu run): huy hiệu "đang chạy" đã có nền run riêng, chồng thêm nền run làm chữ dưới ngưỡng tương phản (đo 28/11/2026: 4,25:1)
    <div className={cn("min-w-0 border-l-2 pl-3", TONE_BORDER_L[tone], chay && "-my-1.5 rounded-r-md bg-surface-2 py-1.5 pr-2")}>
      <div className="mb-1 flex items-center gap-1.5">
        <Badge tone={tone} dot spin={chay} className={cn(chay && "font-semibold")}>
          {chay ? NHAN_CHAY[k.ma] : NHAN_KHAU[k.trang_thai]}
        </Badge>
        {!k.tu_dong && <Tag title="Khâu này chưa có việc lịch nào đang bật">Chưa tự động</Tag>}
      </div>
      <SoKhau k={k} />
      <p className="mt-1 line-clamp-2 text-[11.5px] leading-4 text-subtle" title={k.ly_do[0] || k.tom_tat}>
        {k.trang_thai !== "tot" && k.ly_do[0] ? k.ly_do[0] : k.tom_tat}
      </p>
    </div>
  );
}

const soNgay = (x: number) => String(Math.round(x * 10) / 10).replace(".", ",");

/** Cân bằng xử lý / đăng theo lịch: xử lý nhanh hơn đăng thì thành phẩm dồn tới giới hạn chờ đăng rồi quy trình tạm dừng xử lý video mới. */
function NhipQuyTrinh({ n }: { n: NonNullable<QuyTrinhLon["nhip"]> }) {
  const don = n.xu_ly > n.dang + 0.5;
  const giaiThich = don
    ? "Theo lịch, quy trình xử lý nhiều video hơn số bài được đăng mỗi ngày: thành phẩm chờ đăng sẽ tăng tới giới hạn rồi quy trình tạm dừng xử lý video mới. Tăng số lần đăng (Điều phối) hoặc thưa lịch xử lý."
    : "Số tối đa theo lịch; máy chỉ chạy một quy trình một lúc, giới hạn tồn Kho và ổ đĩa có thể làm thấp hơn.";
  return (
    <p className={cn("mt-1.5 pl-4 text-[11.5px] leading-4", don ? "text-warn" : "text-subtle")} title={giaiThich}>
      Theo lịch: xử lý ~{soNgay(n.xu_ly)}/ngày · đăng ~{soNgay(n.dang)}/ngày{n.dang_chung ? " (việc đăng chung)" : ""}
      {don && ` · thành phẩm dồn ~${soNgay(n.xu_ly - n.dang)}/ngày`}
    </p>
  );
}

function HangQuyTrinh({ q, onMo, onKhepKin }: { q: QuyTrinhLon; onMo: () => void; onKhepKin: () => void }) {
  const chay = coKhauChay(q);
  const tone = chay ? "run" : toneKhau(q.trang_thai);
  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onMo}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onMo())}
      className={cn(
        "group relative grid cursor-pointer grid-cols-[minmax(220px,1.25fr)_repeat(3,minmax(0,1fr))_150px] items-start gap-4 px-4 py-3.5 transition-colors",
        chay ? "bg-run/5 before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:bg-run hover:bg-run/10" : "hover:bg-surface-2",
      )}
    >
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          {chay ? <Xoay className="-mx-[3px]" /> : <Dot tone={tone} />}
          <span className={cn("truncate text-[13.5px] font-semibold group-hover:text-accent-fg", chay ? "text-run" : "text-fg")} title={q.ten}>
            {q.ten}
          </span>
        </div>
        <p className="mt-1 line-clamp-2 pl-4 text-[12px] leading-4 text-muted" title={q.ly_do}>
          {q.ly_do}
        </p>
        {q.kenh.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1 pl-4">
            {q.kenh.slice(0, 2).map((k) => (
              <Tag key={k} title={k}>
                <span className="max-w-[160px] truncate">{k}</span>
              </Tag>
            ))}
            {q.kenh.length > 2 && <Tag>+{q.kenh.length - 2}</Tag>}
          </div>
        )}
        {q.nhip && <NhipQuyTrinh n={q.nhip} />}
      </div>
      {q.khau.map((k) => (
        <OKhau key={k.ma} k={k} chay={khauDangChay(k, q)} />
      ))}
      <div className="flex flex-col items-end gap-2">
        <Badge tone={q.tu_dong.du ? "ok" : "warn"}>{q.tu_dong.du ? "Tự động đủ 3 khâu" : `Thiếu ${q.tu_dong.thieu.length} khâu`}</Badge>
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
                  {chay ? NHAN_CHAY[k.ma] : NHAN_KHAU[k.trang_thai]}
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
  const ds = dp.data?.quy_trinh ?? [];
  const loc_ = useMemo(() => (loc === "tat_ca" ? ds : ds.filter((q) => q.trang_thai === loc)), [ds, loc]);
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
        <VongKhepKin gon />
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
              <div className="grid grid-cols-[minmax(220px,1.25fr)_repeat(3,minmax(0,1fr))_150px] gap-4 border-b border-line bg-surface-2/60 px-4 py-2">
                <span className="nhan-nho">Quy trình</span>
                {["① Lấy video vào Kho", "② Xử lý video", "③ Đăng thành phẩm"].map((t, i) => (
                  <span key={t} className="nhan-nho flex items-center gap-1.5">
                    {t} {i < 2 && <ArrowRight className="size-3" />}
                  </span>
                ))}
                <span className="nhan-nho text-right">Tự động</span>
              </div>
              <div className="divide-y divide-line">
                {loc_.map((q) => (
                  <HangQuyTrinh key={q.id} q={q} onMo={() => moChiTiet(q.id)} onKhepKin={() => setKhepKinId(q.id)} />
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
