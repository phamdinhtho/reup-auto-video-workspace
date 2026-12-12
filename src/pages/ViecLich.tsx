// Việc lịch theo ba tầng: Lưu trữ → Xử lý video → Studio. Mỗi tầng một danh sách việc (bật / chạy / sửa / xoá) và lịch sử chạy. Tab Xử lý video có
// thêm danh sách QUY TRÌNH (29/11/2026, chuyển từ trang "Cấu hình quy trình" cũ): lịch tự chạy của quy trình chính là việc «Chạy quy trình» của tầng này.
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { CalendarClock, History, Plus, Settings2 } from "lucide-react";
import { useLichSu, useTang } from "@/api/queries";
import { CAC_TANG, type LanChay, type Tang, type ViecLich } from "@/api/types";
import { ketQuaViec, LOAI_HE_THONG, NHAN_LOAI, NHAN_TANG, STT_TANG, xepTheoTen } from "@/api/viec";
import { cn } from "@/lib/cn";
import { gio, so, thoiLuong } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, PageHeader, SkeletonRows } from "@/components/ui/core";
import { DongViec } from "@/features/DongViec";
import { HopThoaiViec } from "@/features/HopThoaiViec";
import { GioiHanKho } from "@/features/GioiHanKho";
import { HangDoiXuLy } from "@/features/HangDoiXuLy";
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

/** Lịch sử chạy của tầng. Các lần của CÙNG một việc mà cùng kết quả (vd. "Đủ video, không lấy" mỗi 36 phút, các kênh chạy xen kẽ nhau) gộp thành một dòng
 * "×N · từ HH:MM" ở vị trí lần gần nhất (29/11/2026: trang Việc lịch nhiều chữ); kết quả khác thì tách dòng nên thay đổi vẫn thấy. Câu phụ chỉ hiện khi kết quả
 * có vấn đề, còn lại là chú thích khi rê chuột. */
function LichSu({ tang, viec }: { tang: Tang; viec: ViecLich[] }) {
  const q = useLichSu(tang, undefined, 25);
  const ten = useMemo(() => Object.fromEntries(viec.map((v) => [v.id, v])), [viec]);
  const nhom = useMemo(() => {
    const ra: { l: LanChay; kq: ReturnType<typeof ketQuaViec>; v?: ViecLich; n: number; cuNhat: number | null }[] = [];
    const theoKhoa = new Map<string, (typeof ra)[number]>();
    for (const l of q.data ?? []) {                              // mới nhất trước
      const v = l.viec_id ? ten[l.viec_id] : undefined;
      const kq = ketQuaViec(v?.loai ?? "", l);
      const khoa = l.trang_thai === "chay" ? null : [l.viec_id ?? "", kq.text, kq.msg, l.kieu ?? "auto"].join("\u0001");
      const co = khoa ? theoKhoa.get(khoa) : undefined;
      if (co) {
        co.n += 1;
        co.cuNhat = l.bat_dau ?? co.cuNhat;
        continue;
      }
      const g = { l, kq, v, n: 1, cuNhat: null };
      ra.push(g);
      if (khoa) theoKhoa.set(khoa, g);
    }
    return ra;
  }, [q.data, ten]);
  return (
    <Card>
      <CardHeader icon={<History className="size-4" />} title="Lịch sử chạy" sub={`25 lần gần nhất của tầng ${NHAN_TANG[tang]}`} />
      {q.isPending ? (
        <SkeletonRows n={5} />
      ) : !q.data?.length ? (
        <Empty title="Chưa có lần chạy nào" />
      ) : (
        <ul className="max-h-[720px] divide-y divide-line overflow-y-auto">
          {nhom.map(({ l, kq, v, n, cuNhat }, i) => {
            const dai = l.ket_thuc && l.bat_dau ? l.ket_thuc - l.bat_dau : null;
            const coVanDe = kq.tone === "warn" || kq.tone === "err";
            return (
              <li key={l.id ?? i} className="grid grid-cols-[88px_minmax(0,1fr)_auto] items-start gap-3 px-4 py-2.5" title={kq.msg || undefined}>
                <span className="so pt-0.5 text-[12px] text-subtle" title={n > 1 && cuNhat ? `${n} lần, từ ${gio(cuNhat)} đến ${gio(l.bat_dau)}` : undefined}>
                  {gio(l.bat_dau)}
                </span>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-[13px]">
                    <Dot tone={l.trang_thai === "chay" ? "run" : kq.tone} pulse={l.trang_thai === "chay"} />
                    <span className="truncate font-medium">{v?.ten ?? "Việc đã xoá"}</span>
                    {n > 1 && <Badge tone="idle">×{n}</Badge>}
                    {l.kieu && l.kieu !== "auto" && <Badge tone="accent">bấm tay</Badge>}
                  </div>
                  <p className="truncate pl-4 text-[11.5px] text-muted">
                    {kq.text}
                    {coVanDe && kq.msg ? ` · ${kq.msg}` : ""}
                    {n > 1 && cuNhat ? ` · từ ${gio(cuNhat)}` : ""}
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
  // Việc của dây chuyền xếp theo tên (cùng dây chuyền đứng cùng vị trí ở cả ba tầng); việc hệ thống (dọn kho, kiểm đăng nhập AI) tách khối riêng (29/11/2026)
  const [viecDayChuyen, viecHeThong] = useMemo(() => {
    const ds = (t?.viec ?? []).map((v) => ({ ...v, tang }));
    return [xepTheoTen(ds.filter((v) => !LOAI_HE_THONG.has(v.loai))), xepTheoTen(ds.filter((v) => LOAI_HE_THONG.has(v.loai)))];
  }, [t, tang]);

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
              title={d?.tom_tat}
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
                {(d?.luot_cho ?? d?.dang_cho ?? 0) > 0 && <Badge tone="idle">{d!.luot_cho ?? d!.dang_cho} chờ lượt</Badge>}
              </div>
            </button>
          );
        })}
      </div>

      {tang === "xu_ly" && <HangDoiXuLy />}
      {(tang === "luu_tru" || tang === "xu_ly") && <GioiHanKho tang={tang} />}
      {tang === "xu_ly" && <DanhSachQuyTrinh />}
      <div className="grid grid-cols-1 gap-5 2xl:grid-cols-[minmax(0,1.6fr)_minmax(360px,1fr)]">
        <div className="flex min-w-0 flex-col gap-5">
          <Card>
            <CardHeader
              icon={<CalendarClock className="size-4" />}
              title={`Việc của tầng ${NHAN_TANG[tang]}`}
              goiY={t ? `Vào: ${t.vao} · Ra: ${t.ra}. Tên việc: «<dây chuyền> · <chi tiết>», cùng tên dây chuyền ở cả ba tầng.` : undefined}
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
            ) : !viecDayChuyen.length ? (
              <Empty title="Chưa có việc nào của dây chuyền" />
            ) : (
              <div className="divide-y divide-line">
                {viecDayChuyen.map((v) => (
                  <DongViec key={v.id} v={v} onSua={(x) => setHop({ viec: x })} />
                ))}
              </div>
            )}
          </Card>
          {viecHeThong.length > 0 && (
            <Card>
              <CardHeader
                icon={<Settings2 className="size-4" />}
                title="Việc hệ thống"
                goiY="Việc chung của cả hệ thống, không thuộc dây chuyền nào (dọn kho, kiểm đăng nhập AI web...)."
              />
              <div className="divide-y divide-line">
                {viecHeThong.map((v) => (
                  <DongViec key={v.id} v={v} heThong onSua={(x) => setHop({ viec: x })} />
                ))}
              </div>
            </Card>
          )}
        </div>
        <LichSu tang={tang} viec={t?.viec ?? []} />
      </div>
      <HopThoaiViec open={!!hop} onClose={() => setHop(null)} tang={tang} viec={hop?.viec} />
    </>
  );
}
