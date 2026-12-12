// Một dòng việc lịch: công tắc, tên, lịch, kết quả lần cuối, thao tác. Dùng ở Dây chuyền, Việc lịch và Đăng & nơi đăng.
// Việc đăng thành phẩm có thêm nút "Hàng chờ" mở hàng chờ đăng của riêng việc đó (`HangChoDang`; `?hang=<mã việc>` mở sẵn).
// Màn hẹp (< md, điện thoại): 2 cột, công tắc | tên + lịch, kết quả và nút thao tác xuống các hàng dưới cột tên; từ md trở lên 4 cột.

const LUOI = "grid grid-cols-[44px_minmax(0,1fr)] items-center gap-x-3 gap-y-1.5 px-3.5 py-2.5 md:grid-cols-[44px_minmax(0,1.4fr)_minmax(0,1fr)_auto] md:gap-3";
const DUOI_TEN = "max-md:col-start-2";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { ListOrdered, ListX, Pencil, Play, Trash2 } from "lucide-react";
import { laLichQuyTrinh, type ViecBatKy, type ViecLich } from "@/api/types";
import { useDang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import { boTienToHeThong, hienThiYt, NHAN_LOAI, NHAN_TANG, keTiep, ketQuaViec, LOAI_CONG_KHAI, moTaLich } from "@/api/viec";
import { cn } from "@/lib/cn";
import { gio } from "@/lib/format";
import { Badge, Button, Dot, IconButton, Switch, Xoay } from "@/components/ui/core";
import { HangChoDang } from "@/features/HangChoDang";

export function KetQuaO({ v, className }: { v: ViecBatKy; className?: string }) {
  const kq = laLichQuyTrinh(v)
    ? v.lan_cuoi
      ? v.lan_cuoi.trang_thai === "loi"
        ? { tone: "err" as const, text: `Lỗi ${v.lan_cuoi.ket_qua.failed} video`, msg: "" }
        : { tone: v.lan_cuoi.ket_qua.ok ? ("ok" as const) : ("idle" as const), text: v.lan_cuoi.ket_qua.ok ? `Xong ${v.lan_cuoi.ket_qua.ok} video` : "Không có video", msg: "" }
      : { tone: "idle" as const, text: "Chưa chạy", msg: "" }
    : ketQuaViec(v.loai, v.lan_cuoi);
  // Việc lịch đã bắt đầu nhưng quy trình của nó còn đứng sau một lần chạy khác (`cho_may`): chưa xử lý gì nên không ghi "Đang chạy"
  const choMay = !laLichQuyTrinh(v) && !!v.cho_may;
  const dangChay = !choMay && ((laLichQuyTrinh(v) && v.dang_chay) || (!laLichQuyTrinh(v) && v.lan_cuoi?.trang_thai === "chay"));
  // câu phụ (lý do, chi tiết) chỉ hiện khi kết quả có vấn đề; ổn thì là chú thích khi rê chuột (29/11/2026: trang Việc lịch nhiều chữ)
  const hienMsg = !!kq.msg && (kq.tone === "warn" || kq.tone === "err");
  return (
    <div className={cn("min-w-0", className)} title={kq.msg || undefined}>
      <div className="flex items-center gap-1.5 text-[12.5px]">
        {dangChay ? <Xoay nho /> : <Dot tone={choMay ? "run" : kq.tone} />}
        <span className={cn("font-medium", dangChay ? "text-run" : "text-fg")}>{dangChay ? "Đang chạy" : choMay ? "Chờ máy rảnh" : kq.text}</span>
        {v.lan_cuoi?.bat_dau ? <span className="text-subtle">· {gio(v.lan_cuoi.bat_dau)}</span> : null}
      </div>
      {hienMsg && <div className="mt-0.5 truncate text-[11.5px] text-subtle">{kq.msg}</div>}
    </div>
  );
}

/** `heThong`: dòng nằm trong khối "Việc hệ thống" của trang Việc lịch, bỏ tiền tố "Hệ thống · " vì tiêu đề khối đã nói (tooltip giữ tên đủ). */
export function DongViec({ v, onSua, hienTang, gon, heThong }: { v: ViecBatKy; onSua?: (v: ViecLich) => void; hienTang?: boolean; gon?: boolean; heThong?: boolean }) {
  const tt = useThaoTac();
  const dang = useDang();
  const [thamSo] = useSearchParams();
  const [moHang, setMoHang] = useState(() => thamSo.get("hang") === v.id);
  if (laLichQuyTrinh(v)) {
    return (
      <div className={cn(LUOI, !v.bat && "opacity-75")}>
        <Badge tone={v.bat ? "ok" : "idle"} className="justify-center">
          {v.bat ? "Bật" : "Tắt"}
        </Badge>
        <div className="min-w-0">
          <div className="truncate text-[13px] font-medium text-fg">Lịch tự chạy của quy trình</div>
          <div className="truncate text-[11.5px] text-subtle">
            {moTaLich(v)} · {keTiep(v)}
          </div>
        </div>
        <KetQuaO v={v} className={DUOI_TEN} />
        <div className={cn("flex items-center gap-1", DUOI_TEN)}>
          <Button size="xs" icon={<Play className="size-3.5" />} onClick={() => tt.chayQuyTrinh(v.id, v.ten)}>
            Chạy
          </Button>
          <Link to={`/lich?tang=xu_ly&sua=${encodeURIComponent(v.id)}`} title="Sửa quy trình" className="inline-flex size-8 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg">
            <Pencil className="size-3.5" />
          </Link>
        </div>
      </div>
    );
  }
  const congKhai = LOAI_CONG_KHAI.has(v.loai);
  // Việc đăng để YouTube Riêng tư (12/12/2026): có nhãn riêng; chỉ đăng YouTube thì không còn gì công khai nên bỏ nhãn "Công khai"
  const ntDang = congKhai && hienThiYt(v.tham_so) === "rieng_tu" ? (dang.data?.dich ?? []).filter((d) => ((v.tham_so.dich_ids as string[] | undefined) ?? []).includes(d.id)).map((d) => d.nen_tang) : [];
  const ytRieng = ntDang.includes("youtube");
  const chiRieng = ytRieng && ntDang.every((nt) => nt === "youtube");
  const coHang = v.loai === "dang_thanh_pham";
  const choLuot = !!v.cho || !!v.den_han || !!v.cho_may;
  // Tên tự đặt kiểu "Đăng thành phẩm: Cậu Vàng Review" lặp lại nhãn loại việc đã có ở dòng phụ, mà cột tên hẹp thì cắt mất đúng phần phân biệt: bỏ tiền tố trùng
  const nhanLoai = NHAN_LOAI[v.loai];
  const tenGoc = heThong ? boTienToHeThong(v.ten) : v.ten;
  const tenHien = !gon && nhanLoai && tenGoc.startsWith(`${nhanLoai}:`) && tenGoc.length > nhanLoai.length + 1 ? tenGoc.slice(nhanLoai.length + 1).trim() : tenGoc;
  const dong = (
    <div className={cn(LUOI, !v.bat && "opacity-80")}>
      <div className="flex justify-center">
        <Switch checked={v.bat} onChange={(b) => tt.batTatViec(v, b)} label={v.bat ? `Tắt «${v.ten}»` : `Bật «${v.ten}»`} danger={congKhai} />
      </div>
      <div className="min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="line-clamp-2 text-[13px] leading-[17px] font-medium break-words text-fg" title={v.ten}>
            {tenHien}
          </span>
          {congKhai && !chiRieng && (
            <Badge tone="err" className="h-[18px] px-1.5 text-[10.5px]">
              Công khai
            </Badge>
          )}
          {ytRieng && (
            <Badge tone="idle" title="Video lên YouTube ở chế độ Riêng tư: chỉ chủ kênh xem được" className="h-[18px] px-1.5 text-[10.5px]">
              {chiRieng ? "Riêng tư" : "YouTube: Riêng tư"}
            </Badge>
          )}
          {choLuot && (
            <Badge tone="run" title={`Tầng ${NHAN_TANG[v.tang]} đang chạy việc khác: việc này tự chạy khi tới lượt`} className="h-[18px] px-1.5 text-[10.5px]">
              Chờ tới lượt
            </Badge>
          )}
        </div>
        <div className="truncate text-[11.5px] text-subtle" title={moTaLich(v)}>
          {hienTang ? `${NHAN_TANG[v.tang]} · ` : ""}
          {!gon ? `${NHAN_LOAI[v.loai] ?? v.loai} · ` : ""}
          {moTaLich(v)} · {keTiep(v)}
        </div>
      </div>
      <KetQuaO v={v} className={DUOI_TEN} />
      <div className={cn("flex flex-wrap items-center gap-0.5", DUOI_TEN)}>
        {coHang && (
          <Button
            size="xs"
            variant={moHang ? "secondary" : "ghost"}
            icon={<ListOrdered className="size-3.5" />}
            aria-expanded={moHang}
            title={moHang ? "Đóng hàng chờ đăng" : "Thành phẩm việc này sẽ đăng, theo thứ tự; kéo thả để đổi thứ tự"}
            onClick={() => setMoHang((x) => !x)}
          >
            Hàng chờ
          </Button>
        )}
        <Button size="xs" icon={<Play className="size-3.5" />} onClick={() => tt.chayViecNgay(v)}>
          Chạy
        </Button>
        {v.cho ? (
          <IconButton label="Bỏ khỏi hàng đợi" onClick={() => tt.boKhoiHangCho(v)}>
            <ListX className="size-3.5" />
          </IconButton>
        ) : null}
        {onSua && (
          <IconButton label="Sửa việc" onClick={() => onSua(v)}>
            <Pencil className="size-3.5" />
          </IconButton>
        )}
        {!gon && (
          <IconButton label="Xoá việc" onClick={() => tt.xoaViec(v)} className="hover:text-err">
            <Trash2 className="size-3.5" />
          </IconButton>
        )}
      </div>
    </div>
  );
  if (!coHang) return dong;
  return (
    <div>
      {dong}
      {moHang && (
        <div className="px-3.5 pt-0.5 pb-3">
          <HangChoDang viecId={v.id} />
        </div>
      )}
    </div>
  );
}
