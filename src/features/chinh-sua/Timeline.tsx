// Timeline của trình Chỉnh sửa, port gọn features/editor/timeline.js: thước thời gian, đoạn giữ lại (kéo hai đầu để cắt),
// đầu phát (bấm / kéo để tua), làn phụ đề (mỗi dòng một khối, bấm để tua tới dòng đó) và làn vùng che (đoạn áp dụng từng vùng).
// Phím tắt khi đang trỏ vào timeline: I / O đặt điểm bắt đầu / kết thúc tại đầu phát.
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { dongHo } from "@/lib/format";
import type { Cue } from "@/features/phu-de/cong-cu";
import type { VungSua } from "./theo-doi";

interface Props {
  thoiLuong: number;
  tg: number;
  batDau: number;
  ketThuc: number | null;
  cues: Cue[];
  vung: VungSua[];
  onTua: (t: number) => void;
  onCat: (bd: number, kt: number | null) => void;
}

/** Bước vạch thước hợp lý cho độ dài video: tối đa `toiDa` vạch (14 ở khung rộng, ít hơn ở điện thoại để nhãn giờ không đè nhau). */
function buocVach(d: number, toiDa: number) {
  for (const s of [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600]) if (d / s <= toiDa) return s;
  return 7200;
}

export function Timeline({ thoiLuong, tg, batDau, ketThuc, cues, vung, onTua, onCat }: Props) {
  const thanh = useRef<HTMLDivElement>(null);
  const keo = useRef<"dau" | "bd" | "kt" | null>(null);
  // bề rộng thật của thanh: mỗi nhãn giờ cần ~56px
  const [rong, setRong] = useState(0);
  const coThanh = thoiLuong > 0;
  useEffect(() => {
    const el = thanh.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setRong(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, [coThanh]);
  if (!thoiLuong) return null;
  const pct = (t: number) => `${(Math.min(thoiLuong, Math.max(0, t)) / thoiLuong) * 100}%`;
  const kt = ketThuc ?? thoiLuong;
  const giay = (clientX: number) => {
    const r = thanh.current!.getBoundingClientRect();
    return Math.round(Math.min(1, Math.max(0, (clientX - r.left) / r.width)) * thoiLuong * 10) / 10;
  };
  const buoc = buocVach(thoiLuong, rong ? Math.max(3, Math.min(14, Math.floor(rong / 56))) : 14);
  const vach = Array.from({ length: Math.floor(thoiLuong / buoc) + 1 }, (_, i) => i * buoc);
  const datKt = (t: number) => onCat(batDau, t >= thoiLuong - 0.05 ? null : t);

  return (
    <div
      className="space-y-1 px-3 pt-3 pb-2 select-none sm:px-4"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "i" || e.key === "I") onCat(Math.min(tg, kt - 0.1), ketThuc);
        else if (e.key === "o" || e.key === "O") datKt(Math.max(tg, batDau + 0.1));
      }}
      aria-label="Timeline: bấm để tua, kéo hai đầu đoạn xanh để cắt, phím I / O đặt điểm đầu / cuối"
    >
      <div
        ref={thanh}
        className="relative h-14 cursor-pointer touch-none"
        onPointerDown={(e) => {
          const el = (e.target as HTMLElement).closest<HTMLElement>("[data-tay]");
          keo.current = (el?.dataset.tay as "bd" | "kt" | undefined) ?? "dau";
          try {
            thanh.current?.setPointerCapture(e.pointerId);
          } catch {
            /* sự kiện giả */
          }
          if (keo.current === "dau") onTua(giay(e.clientX));
        }}
        onPointerMove={(e) => {
          const k = keo.current;
          if (!k) return;
          const t = giay(e.clientX);
          if (k === "dau") onTua(t);
          else if (k === "bd") onCat(Math.min(t, kt - 0.1), ketThuc);
          else datKt(Math.max(t, batDau + 0.1));
        }}
        onPointerUp={() => (keo.current = null)}
        onPointerCancel={() => (keo.current = null)}
      >
        {/* thước */}
        <div className="absolute inset-x-0 top-0 h-4 border-b border-line">
          {vach.map((t) => (
            <span key={t} className="absolute top-0 h-full border-l border-line-strong/70 pl-1 text-[9.5px] leading-3 text-subtle" style={{ left: pct(t) }}>
              {t <= thoiLuong * 0.94 && dongHo(t)} {/* vạch sát mép phải: chữ sẽ bị cắt, chỉ giữ vạch */}
            </span>
          ))}
        </div>
        {/* đoạn giữ lại */}
        <div className="absolute top-5 h-3 rounded-sm bg-accent/25 ring-1 ring-accent/60" style={{ left: pct(batDau), width: `calc(${pct(kt)} - ${pct(batDau)})` }}>
          <span data-tay="bd" className="absolute -left-1.5 top-1/2 h-5 w-3 -translate-y-1/2 cursor-ew-resize rounded-sm bg-accent pointer-coarse:-left-2.5 pointer-coarse:h-8 pointer-coarse:w-5" title="Kéo để đổi điểm bắt đầu" />
          <span data-tay="kt" className="absolute -right-1.5 top-1/2 h-5 w-3 -translate-y-1/2 cursor-ew-resize rounded-sm bg-accent pointer-coarse:-right-2.5 pointer-coarse:h-8 pointer-coarse:w-5" title="Kéo để đổi điểm kết thúc" />
        </div>
        {/* làn phụ đề */}
        <div className="absolute inset-x-0 top-[34px] h-2">
          {cues.map((c, i) => (
            <span key={i} className="absolute top-0 h-full rounded-[2px] bg-run/60" style={{ left: pct(c[0]), width: `max(2px, calc(${pct(c[0] + c[1])} - ${pct(c[0])}))` }} title={c[2]} />
          ))}
        </div>
        {/* làn vùng che */}
        <div className="absolute inset-x-0 top-[44px] h-2">
          {vung.map((v, i) => {
            const bd = v.track?.length ? v.track[0][0] : v.start || 0;
            const ke = v.track?.length ? v.track[v.track.length - 1][0] : v.end ?? thoiLuong;
            return <span key={i} className={cn("absolute top-0 h-full rounded-[2px]", v.track?.length ? "bg-ok/70" : "bg-warn/60")} style={{ left: pct(bd), width: `max(2px, calc(${pct(ke)} - ${pct(bd)}))` }} title={`Vùng ${i + 1}${v.track?.length ? " (theo vật thể)" : ""}`} />;
          })}
        </div>
        {/* đầu phát */}
        <div className="pointer-events-none absolute top-0 bottom-0 w-px bg-fg" style={{ left: pct(tg) }}>
          <span className="absolute -top-0.5 -left-[3px] size-[7px] rounded-full bg-fg" />
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-subtle">
        <span className="so text-fg">{dongHo(tg)}</span>
        <span className="flex items-center gap-1">
          <i className="inline-block h-2 w-3 rounded-sm bg-accent/40 ring-1 ring-accent/60" /> đoạn giữ lại
        </span>
        {cues.length > 0 && (
          <span className="flex items-center gap-1">
            <i className="inline-block h-2 w-3 rounded-sm bg-run/60" /> phụ đề
          </span>
        )}
        {vung.length > 0 && (
          <span className="flex items-center gap-1">
            <i className="inline-block h-2 w-3 rounded-sm bg-warn/60" /> vùng che <i className="ml-1 inline-block h-2 w-3 rounded-sm bg-ok/70" /> theo vật thể
          </span>
        )}
        <span className="ml-auto pointer-coarse:hidden">Phím I / O: đặt điểm đầu / cuối tại đầu phát</span>
      </div>
    </div>
  );
}
