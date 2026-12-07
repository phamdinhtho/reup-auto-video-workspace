// Sơ đồ vòng khép kín của cả hệ thống: ① Lấy video → ② Xử lý → ③ Đăng → ④ Dọn kho ↺ (giải phóng ổ đĩa để lấy video mới).
// Mỗi trạm: con số chính, số việc lịch đang bật, và tình trạng xấu nhất của trạm đó trên mọi quy trình lớn (theo /api/tang/dieu-phoi).
import type { ReactNode } from "react";
import { Link } from "react-router";
import { Archive, Cog, Download, RotateCcw, Send } from "lucide-react";
import { useDieuPhoi, useQuanTri, useTang } from "@/api/queries";
import type { Khau, ViecLich } from "@/api/types";
import { cn } from "@/lib/cn";
import { gio, so } from "@/lib/format";
import { Badge, Card, GoiY, Skeleton } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";

interface Tram {
  stt: number;
  ten: string;
  icon: ReactNode;
  so: number | undefined;
  nhanSo: string;
  phu: string;
  viec: string;
  tone: Tone;
  tinh: string;
  to: string;
}

function demKhau(ds: Khau[]) {
  const loi = ds.filter((k) => k.trang_thai === "loi").length;
  const cho = ds.filter((k) => k.trang_thai === "cho").length;
  const tuDong = ds.filter((k) => k.tu_dong).length;
  return { loi, cho, tuDong, tong: ds.length };
}

function tinhTram(d: { loi: number; cho: number; tuDong: number; tong: number }): { tone: Tone; tinh: string } {
  if (!d.tong) return { tone: "idle", tinh: "Chưa có quy trình" };
  if (d.loi) return { tone: "err", tinh: `${d.loi} lỗi${d.cho ? ` · ${d.cho} chờ` : ""}` };
  if (d.cho) return { tone: "warn", tinh: `${d.cho}/${d.tong} đang chờ` };
  return { tone: "ok", tinh: "Ổn" };
}

export function useVongKhepKin() {
  const tang = useTang();
  const dp = useDieuPhoi();
  const qt = useQuanTri();
  const tk = (t: string) => tang.data?.find((x) => x.tang === t);
  const lt = tk("luu_tru");
  const xl = tk("xu_ly");
  const st = tk("studio");
  const qts = dp.data?.quy_trinh ?? [];
  const k = (i: number) => demKhau(qts.map((q) => q.khau[i]).filter(Boolean));
  const viecBat = (ds: ViecLich[] | undefined, loai: string[]) => {
    const v = (ds ?? []).filter((x) => loai.includes(x.loai));
    return { bat: v.filter((x) => x.bat).length, tong: v.length, ds: v };
  };
  const vLay = viecBat(lt?.viec, ["crawl_mot_kenh", "quet_kenh"]);
  const vXuLy = viecBat(xl?.viec, ["chay_quy_trinh"]);
  const vDang = viecBat(st?.viec, ["dang_thanh_pham"]);
  const vDon = viecBat(lt?.viec, ["don_hoan_thanh"]);
  const lichQt = qts.filter((q) => q.khau[1]?.viec.some((v) => v.loai === "lich_quy_trinh" && v.bat)).length;
  const oDia = qt.data?.he_thong.find((h) => h.ma === "o_dia");
  const donBat = vDon.ds.find((v) => v.bat);

  const k1 = tinhTram(k(0));
  const k2 = tinhTram(k(1));
  const k3 = tinhTram(k(2));
  const k4: { tone: Tone; tinh: string } = !donBat
    ? { tone: "warn", tinh: vDon.tong ? "Việc dọn đang tắt" : "Chưa có việc dọn" }
    : oDia?.trang_thai === "loi"
      ? { tone: "err", tinh: "Ổ đĩa sắp đầy" }
      : oDia?.trang_thai === "canh_bao"
        ? { tone: "warn", tinh: "Ổ đĩa thấp" }
        : { tone: "ok", tinh: "Ổn" };

  const tram: Tram[] = [
    {
      stt: 1,
      ten: "Lấy video vào Kho",
      icon: <Download />,
      so: lt?.thong_ke?.chua_xu_ly,
      nhanSo: "video chờ xử lý",
      phu: `${so(lt?.thong_ke?.video_goc)} video gốc trong Kho`,
      viec: `${vLay.bat}/${vLay.tong} việc lấy video đang bật`,
      ...k1,
      to: "/lich?tang=luu_tru",
    },
    {
      stt: 2,
      ten: "Xử lý video",
      icon: <Cog />,
      so: xl?.thong_ke?.dang_xu_ly,
      nhanSo: "đang xử lý",
      phu: `${so(xl?.thong_ke?.thanh_pham)} thành phẩm · ${so(xl?.thong_ke?.loi)} lỗi${xl?.thong_ke?.tam_dung ? ` · ${so(xl.thong_ke.tam_dung)} tạm dừng` : ""}`,
      viec: `${lichQt + vXuLy.bat} lịch xử lý đang bật`,
      ...k2,
      to: "/ket-qua",
    },
    {
      stt: 3,
      ten: "Đăng thành phẩm",
      icon: <Send />,
      so: st?.thong_ke?.cho_dang,
      nhanSo: "thành phẩm chờ đăng",
      phu: `${so(st?.thong_ke?.hoan_thanh)} đã Hoàn thành`,
      viec: `${vDang.bat}/${vDang.tong} việc đăng đang bật`,
      ...k3,
      to: "/dang",
    },
    {
      stt: 4,
      ten: "Dọn kho",
      icon: <Archive />,
      so: undefined,
      nhanSo: oDia?.chi_tiet ?? "Ổ đĩa",
      phu: donBat ? `Dọn video Hoàn thành sau ${String(donBat.tham_so.so_ngay ?? 1)} ngày, khi đã thấy đủ bài` : "Video Hoàn thành không tự dọn",
      viec: donBat?.lan_toi ? `Lần dọn kế tiếp ${gio(donBat.lan_toi)}` : `${vDon.bat}/${vDon.tong} việc dọn đang bật`,
      ...k4,
      to: "/lich?tang=luu_tru",
    },
  ];
  const khepKin = qts.length > 0 && qts.every((q) => q.tu_dong.du) && !!donBat;
  const soKhepKin = qts.filter((q) => q.tu_dong.du).length;
  return { tram, khepKin, soKhepKin, tongQt: qts.length, dangTai: tang.isPending || dp.isPending, donBat };
}

function TramO({ t, nhe }: { t: Tram; nhe?: boolean }) {
  return (
    <Link
      to={t.to}
      className={cn(
        "group relative flex min-w-0 flex-1 flex-col rounded-lg border bg-surface-2 p-3.5 transition-colors hover:border-line-strong",
        t.tone === "err" ? "border-err/40" : t.tone === "warn" ? "border-warn/30" : "border-line",
      )}
    >
      <div className="flex items-center gap-2">
        <span className="flex size-7 items-center justify-center rounded-md border border-line bg-surface text-muted group-hover:text-accent [&>svg]:size-4">{t.icon}</span>
        <div className="min-w-0 flex-1">
          <div className="nhan-nho">Trạm {t.stt}</div>
          <div className="truncate text-[13px] font-semibold text-fg">{t.ten}</div>
        </div>
      </div>
      <div className="mt-3 flex items-baseline gap-1.5" title={nhe ? t.phu : undefined}>
        {t.so != null && <span className="so text-[26px] leading-none font-semibold tracking-tight text-fg">{so(t.so)}</span>}
        <span className={cn("text-[12px]", t.so != null ? "text-muted" : "text-[13px] font-medium text-fg")}>{t.nhanSo}</span>
      </div>
      {!nhe && (
        <div className="mt-1 truncate text-[12px] text-subtle" title={t.phu}>
          {t.phu}
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-2.5">
        <span className="min-w-0 truncate text-[11.5px] text-muted" title={t.viec}>
          {t.viec}
        </span>
        <Badge tone={t.tone} dot>
          {t.tinh}
        </Badge>
      </div>
    </Link>
  );
}

/** `nhe` (Trung tâm điều hành, 29/11/2026: "nhiều chữ quá đọc bị lú"): dòng phụ của trạm thành chú thích khi rê chuột, bỏ chú thích vòng về. Đoạn giải thích
 * của khối luôn nằm sau ⓘ (`GoiY`). */
export function VongKhepKin({ gon, nhe }: { gon?: boolean; nhe?: boolean }) {
  const v = useVongKhepKin();
  if (v.dangTai)
    return (
      <Card className="p-4">
        <Skeleton className="h-[150px] w-full" />
      </Card>
    );
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
        <RotateCcw className="size-4 text-accent" />
        <div className="min-w-0 flex-1 max-sm:basis-auto">
          <h2 className="flex items-center gap-1 text-[13.5px] font-semibold">
            Vòng tự động khép kín
            <GoiY>Video tự đi từ kênh nguồn tới bài đăng, video đã đăng được dọn để lấy video mới. Không cần thao tác tay khi mọi trạm đều xanh.</GoiY>
          </h2>
        </div>
        <Badge tone={v.khepKin ? "ok" : "warn"} dot>
          {v.khepKin ? "Đã khép kín" : `${v.soKhepKin}/${v.tongQt} quy trình tự động đủ 3 khâu${v.donBat ? "" : " · chưa tự dọn"}`}
        </Badge>
        {!gon && (
          <Link to="/day-chuyen" className="text-[12.5px] font-medium text-accent hover:underline">
            Mở dây chuyền
          </Link>
        )}
      </div>
      <div className="p-4">
        {/* màn hẹp (< md): 4 trạm thành lưới 2 x 2, không vẽ đường nối và đường quay về */}
        <div className="grid grid-cols-2 gap-2 md:flex md:items-stretch md:gap-0">
          {v.tram.map((t, i) => (
            <div key={t.stt} className="flex min-w-0 items-stretch md:flex-1">
              <TramO t={t} nhe={nhe} />
              {i < v.tram.length - 1 && (
                <div className="flex w-7 shrink-0 items-center justify-center max-md:hidden" aria-hidden>
                  <div className="day-noi h-px w-full" />
                </div>
              )}
            </div>
          ))}
        </div>
        {/* Đường quay về: từ Dọn kho về Lấy video */}
        <div className="relative mx-[11%] mt-0 h-6 max-md:hidden" aria-hidden>
          <div className="absolute inset-x-0 top-0 h-4 rounded-b-lg border-x border-b border-dashed border-line-strong" />
          <span className="absolute -top-0.5 left-0 -translate-x-1/2 text-[10px] leading-none text-subtle">▲</span>
        </div>
        {!nhe && <p className="-mt-1 text-center text-[11.5px] text-subtle max-md:mt-3">Dọn xong giải phóng ổ đĩa → trạm 1 lấy video mới</p>}
      </div>
    </Card>
  );
}
