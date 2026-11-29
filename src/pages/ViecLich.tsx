// Việc lịch theo ba tầng: Lưu trữ → Xử lý video → Studio. Mỗi tầng một danh sách việc (bật / chạy / sửa / xoá) và lịch sử chạy. Tab Xử lý video có
// thêm danh sách QUY TRÌNH (29/11/2026, chuyển từ trang "Cấu hình quy trình" cũ): lịch tự chạy của quy trình chính là việc «Chạy quy trình» của tầng này.
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { CalendarClock, History, Plus } from "lucide-react";
import { useLichSu, useTang } from "@/api/queries";
import { CAC_TANG, type Tang, type ViecLich } from "@/api/types";
import { ketQuaViec, NHAN_LOAI, NHAN_TANG, STT_TANG } from "@/api/viec";
import { cn } from "@/lib/cn";
import { gio, so, thoiLuong } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, PageHeader, SkeletonRows } from "@/components/ui/core";
import { DongViec } from "@/features/DongViec";
import { HopThoaiViec } from "@/features/HopThoaiViec";
import { GioiHanKho } from "@/features/GioiHanKho";
import { DanhSachQuyTrinh } from "@/pages/quy-trinh/QuyTrinh";

const NHAN_TK: Record<string, string> = {
  video_goc: "video gốc",
  chua_xu_ly: "chờ xử lý",
  dang_xu_ly: "đang xử lý",
  tam_dung: "tạm dừng",
  da_xong: "đã xong",
  loi: "lỗi",
  thanh_pham: "thành phẩm",
  cho_dang: "chờ đăng",
  hoan_thanh: "hoàn thành",
};

function LichSu({ tang, viec }: { tang: Tang; viec: ViecLich[] }) {
  const q = useLichSu(tang, undefined, 25);
  const ten = useMemo(() => Object.fromEntries(viec.map((v) => [v.id, v])), [viec]);
  return (
    <Card>
      <CardHeader icon={<History className="size-4" />} title="Lịch sử chạy" sub={`25 lần gần nhất của tầng ${NHAN_TANG[tang]}`} />
      {q.isPending ? (
        <SkeletonRows n={5} />
      ) : !q.data?.length ? (
        <Empty title="Chưa có lần chạy nào" />
      ) : (
        <ul className="max-h-[720px] divide-y divide-line overflow-y-auto">
          {q.data.map((l, i) => {
            const v = l.viec_id ? ten[l.viec_id] : undefined;
            const kq = ketQuaViec(v?.loai ?? "", l);
            const dai = l.ket_thuc && l.bat_dau ? l.ket_thuc - l.bat_dau : null;
            return (
              <li key={l.id ?? i} className="grid grid-cols-[88px_minmax(0,1fr)_auto] items-start gap-3 px-4 py-2.5">
                <span className="so pt-0.5 text-[12px] text-subtle">{gio(l.bat_dau)}</span>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-[13px]">
                    <Dot tone={l.trang_thai === "chay" ? "run" : kq.tone} pulse={l.trang_thai === "chay"} />
                    <span className="truncate font-medium">{v?.ten ?? "Việc đã xoá"}</span>
                    {l.kieu && l.kieu !== "auto" && <Badge tone="accent">bấm tay</Badge>}
                  </div>
                  <p className="truncate pl-4 text-[11.5px] text-muted" title={kq.msg}>
                    {kq.text}
                    {kq.msg ? ` · ${kq.msg}` : ""}
                  </p>
                </div>
                <span className="so text-[12px] text-subtle">{dai != null ? thoiLuong(dai, true) : ""}</span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export function ViecLichTrang() {
  const tangQ = useTang();
  const [sp, setSp] = useSearchParams();
  const tang = (CAC_TANG.includes(sp.get("tang") as Tang) ? sp.get("tang") : "luu_tru") as Tang;
  const [hop, setHop] = useState<{ viec?: ViecLich | null } | null>(null);
  const t = tangQ.data?.find((x) => x.tang === tang);
  const chon = (x: Tang) => setSp({ tang: x }, { replace: true });

  return (
    <>
      <PageHeader
        title="Việc lịch"
        goiY="Mỗi tầng có bộ hẹn giờ riêng; tầng sau chỉ đọc kết quả của tầng trước qua Kho. Việc mới luôn tắt cho tới khi bạn bật."
        actions={
          <Button variant="primary" icon={<Plus className="size-3.5" />} onClick={() => setHop({})}>
            Thêm việc · {NHAN_TANG[tang]}
          </Button>
        }
      />
      <div className="mb-5 grid grid-cols-1 gap-3 md:grid-cols-3">
        {CAC_TANG.map((x) => {
          const d = tangQ.data?.find((y) => y.tang === x);
          const bat = d?.viec.filter((v) => v.bat).length ?? 0;
          const loi = d?.viec.filter((v) => v.lan_cuoi?.trang_thai === "loi").length ?? 0;
          const on = x === tang;
          return (
            <button
              key={x}
              type="button"
              onClick={() => chon(x)}
              className={cn("rounded-xl border bg-surface p-4 text-left transition-colors", on ? "border-accent/60 ring-1 ring-accent/40" : "border-line hover:border-line-strong")}
            >
              <div className="flex items-center gap-2">
                <span className={cn("so flex size-6 items-center justify-center rounded-md text-[12px] font-semibold", on ? "bg-btn text-white" : "bg-surface-3 text-muted")}>{STT_TANG[x]}</span>
                <span className="text-[14px] font-semibold">{NHAN_TANG[x]}</span>
                {d?.dang_chay && (
                  <Badge tone="run" dot pulse className="ml-auto">
                    Đang chạy
                  </Badge>
                )}
              </div>
              <p className="mt-1.5 line-clamp-1 text-[12px] text-muted">{d?.tom_tat ?? " "}</p>
              <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1">
                {Object.entries(d?.thong_ke ?? {}).map(([k, n]) => (
                  <span key={k} className="text-[12px] text-muted">
                    <b className="so text-[15px] font-semibold text-fg">{so(n)}</b> {NHAN_TK[k] ?? k}
                  </span>
                ))}
              </div>
              <div className="mt-3 flex items-center gap-2 border-t border-line pt-2.5 text-[11.5px] text-subtle">
                <span>
                  {bat}/{d?.viec.length ?? 0} việc đang bật
                </span>
                {loi > 0 && <Badge tone="err">{loi} lỗi lần cuối</Badge>}
                {(d?.dang_cho ?? 0) > 0 && <Badge tone="idle">{d!.dang_cho} chờ lượt</Badge>}
              </div>
            </button>
          );
        })}
      </div>

      {(tang === "luu_tru" || tang === "xu_ly") && <GioiHanKho tang={tang} />}
      {tang === "xu_ly" && <DanhSachQuyTrinh />}
      <div className="grid grid-cols-1 gap-5 2xl:grid-cols-[minmax(0,1.6fr)_minmax(360px,1fr)]">
        <Card>
          <CardHeader
            icon={<CalendarClock className="size-4" />}
            title={`Việc của tầng ${NHAN_TANG[tang]}`}
            sub={t ? `Vào: ${t.vao} · Ra: ${t.ra}` : undefined}
          />
          {tangQ.isPending ? (
            <SkeletonRows n={5} />
          ) : tangQ.isError && !tangQ.data ? (
            <div className="p-4">
              <ErrorBox error={tangQ.error} onRetry={() => tangQ.refetch()} />
            </div>
          ) : !t?.viec.length ? (
            <Empty icon={<CalendarClock className="size-8" />} title="Tầng này chưa có việc lịch nào">
              Các loại việc: {t?.loai_viec.map((l) => NHAN_LOAI[l.loai] ?? l.loai).join(", ")}
            </Empty>
          ) : (
            <div className="divide-y divide-line">
              {t.viec.map((v) => (
                <DongViec key={v.id} v={{ ...v, tang }} onSua={(x) => setHop({ viec: x })} />
              ))}
            </div>
          )}
        </Card>
        <LichSu tang={tang} viec={t?.viec ?? []} />
      </div>
      <HopThoaiViec open={!!hop} onClose={() => setHop(null)} tang={tang} viec={hop?.viec} />
    </>
  );
}
