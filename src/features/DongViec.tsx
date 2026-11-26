// Một dòng việc lịch: công tắc, tên, lịch, kết quả lần cuối, thao tác. Dùng ở Dây chuyền và Việc lịch.
import { Link } from "react-router";
import { ListX, Pencil, Play, Trash2 } from "lucide-react";
import { laLichQuyTrinh, type ViecBatKy, type ViecLich } from "@/api/types";
import { useThaoTac } from "@/api/thao-tac";
import { NHAN_LOAI, NHAN_TANG, keTiep, ketQuaViec, LOAI_CONG_KHAI, moTaLich } from "@/api/viec";
import { cn } from "@/lib/cn";
import { gio } from "@/lib/format";
import { Badge, Button, Dot, IconButton, Switch, Tag, Xoay } from "@/components/ui/core";

export function KetQuaO({ v }: { v: ViecBatKy }) {
  const kq = laLichQuyTrinh(v)
    ? v.lan_cuoi
      ? v.lan_cuoi.trang_thai === "loi"
        ? { tone: "err" as const, text: `Lỗi ${v.lan_cuoi.ket_qua.failed} video`, msg: "" }
        : { tone: v.lan_cuoi.ket_qua.ok ? ("ok" as const) : ("idle" as const), text: v.lan_cuoi.ket_qua.ok ? `Xong ${v.lan_cuoi.ket_qua.ok} video` : "Không có video", msg: "" }
      : { tone: "idle" as const, text: "Chưa chạy", msg: "" }
    : ketQuaViec(v.loai, v.lan_cuoi);
  const dangChay = (laLichQuyTrinh(v) && v.dang_chay) || (!laLichQuyTrinh(v) && v.lan_cuoi?.trang_thai === "chay");
  return (
    <div className="min-w-0">
      <div className="flex items-center gap-1.5 text-[12.5px]">
        {dangChay ? <Xoay nho /> : <Dot tone={kq.tone} />}
        <span className={cn("font-medium", dangChay ? "text-run" : "text-fg")}>{dangChay ? "Đang chạy" : kq.text}</span>
        {v.lan_cuoi?.bat_dau ? <span className="text-subtle">· {gio(v.lan_cuoi.bat_dau)}</span> : null}
      </div>
      {kq.msg && (
        <div className="mt-0.5 truncate text-[11.5px] text-subtle" title={kq.msg}>
          {kq.msg}
        </div>
      )}
    </div>
  );
}

export function DongViec({ v, onSua, hienTang, gon }: { v: ViecBatKy; onSua?: (v: ViecLich) => void; hienTang?: boolean; gon?: boolean }) {
  const tt = useThaoTac();
  if (laLichQuyTrinh(v)) {
    return (
      <div className={cn("grid grid-cols-[44px_minmax(0,1.4fr)_minmax(0,1fr)_auto] items-center gap-3 px-3.5 py-2.5", !v.bat && "opacity-75")}>
        <Badge tone={v.bat ? "ok" : "idle"} className="justify-center">
          {v.bat ? "Bật" : "Tắt"}
        </Badge>
        <div className="min-w-0">
          <div className="truncate text-[13px] font-medium text-fg">Lịch tự chạy của quy trình</div>
          <div className="truncate text-[11.5px] text-subtle">
            {moTaLich(v)} · {keTiep(v)}
          </div>
        </div>
        <KetQuaO v={v} />
        <div className="flex items-center gap-1">
          <Button size="xs" icon={<Play className="size-3.5" />} onClick={() => tt.chayQuyTrinh(v.id, v.ten)}>
            Chạy
          </Button>
          <Link to={`/quy-trinh?sua=${encodeURIComponent(v.id)}`} title="Bật / tắt lịch và sửa quy trình" className="inline-flex size-8 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg">
            <Pencil className="size-3.5" />
          </Link>
        </div>
      </div>
    );
  }
  const congKhai = LOAI_CONG_KHAI.has(v.loai);
  return (
    <div className={cn("grid grid-cols-[44px_minmax(0,1.4fr)_minmax(0,1fr)_auto] items-center gap-3 px-3.5 py-2.5", !v.bat && "opacity-80")}>
      <div className="flex justify-center">
        <Switch checked={v.bat} onChange={(b) => tt.batTatViec(v, b)} label={v.bat ? `Tắt «${v.ten}»` : `Bật «${v.ten}»`} danger={congKhai} />
      </div>
      <div className="min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="truncate text-[13px] font-medium text-fg" title={v.ten}>
            {v.ten}
          </span>
          {congKhai && (
            <Badge tone="err" className="h-[18px] px-1.5 text-[10.5px]">
              Công khai
            </Badge>
          )}
          {v.cho ? <Tag>Trong hàng đợi</Tag> : null}
        </div>
        <div className="truncate text-[11.5px] text-subtle" title={moTaLich(v)}>
          {hienTang ? `${NHAN_TANG[v.tang]} · ` : ""}
          {!gon ? `${NHAN_LOAI[v.loai] ?? v.loai} · ` : ""}
          {moTaLich(v)} · {keTiep(v)}
        </div>
      </div>
      <KetQuaO v={v} />
      <div className="flex items-center gap-0.5">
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
}
