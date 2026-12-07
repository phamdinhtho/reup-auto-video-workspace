// Hộp duyệt phụ đề gốc trước khi dịch và lồng tiếng, port pages/flow/editor-review.js (wfrAsk): sửa chữ, giờ bắt đầu / kết thúc,
// tách dòng tại con trỏ, gộp với dòng sau, xoá, tìm & thay, dời cả bộ, chuẩn hoá, hoàn tác; bấm số dòng để tua video tới đoạn đó.
// Cách dùng: `const hoi = useDuyetPhuDe()` → `const cues = await hoi.mo(cues, { tieuDe, video })` (ném "Đã huỷ" khi người dùng huỷ).
import { useCallback, useRef, useState } from "react";
import { ChevronDown, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/core";
import { cn } from "@/lib/cn";
import { Dialog } from "@/components/ui/Dialog";
import { useToast } from "@/components/ui/feedback";
import { chepCue, chuanHoa, CUE_NGAN_NHAT, doiGio, gopDong, tachDong, thayTatCa, type Cue } from "./cong-cu";

interface Hoi {
  cues: Cue[];
  tieuDe: string;
  ngonNgu?: string | null;
  video?: string;
  /** nhãn nút xác nhận / huỷ (mặc định theo luồng Chạy thủ công) */
  nutXong?: string;
  nutHuy?: string;
  resolve: (c: Cue[]) => void;
  reject: (e: Error) => void;
}

export function useDuyetPhuDe() {
  const [hoi, setHoi] = useState<Hoi | null>(null);
  const mo = useCallback(
    (cues: Cue[], tuy: { tieuDe: string; ngonNgu?: string | null; video?: string; nutXong?: string; nutHuy?: string }) =>
      new Promise<Cue[]>((resolve, reject) => setHoi({ cues: chepCue(cues), ...tuy, resolve, reject })),
    [],
  );
  const hop = hoi ? (
    <DuyetPhuDe
      key={hoi.tieuDe + hoi.cues.length}
      hoi={hoi}
      onXong={(c) => {
        hoi.resolve(c);
        setHoi(null);
      }}
      onHuy={() => {
        hoi.reject(new Error("Đã huỷ"));
        setHoi(null);
      }}
    />
  ) : null;
  return { mo, hop };
}

function DuyetPhuDe({ hoi, onXong, onHuy }: { hoi: Hoi; onXong: (c: Cue[]) => void; onHuy: () => void }) {
  const toast = useToast();
  const [cues, setCues] = useState<Cue[]>(hoi.cues);
  const [lichSu, setLichSu] = useState<Cue[][]>([]);
  const [tim, setTim] = useState("");
  const [thay, setThay] = useState("");
  const [doi, setDoi] = useState(0);
  const [loc, setLoc] = useState("");
  const [congCu, setCongCu] = useState(false);   // màn hẹp: công cụ tìm / thay / dời giờ gập lại
  const vid = useRef<HTMLVideoElement>(null);
  const oChu = useRef<Record<number, HTMLInputElement | null>>({});
  const dat = (moi: Cue[]) => {
    setLichSu((h) => [...h.slice(-49), cues]);
    setCues(moi);
  };
  const tua = (t: number) => {
    const v = vid.current;
    if (!v) return;
    v.currentTime = Math.max(0, t);
    v.play().catch(() => {});
    // màn hẹp: video nằm trên danh sách, có thể đã cuộn khuất
    if (!matchMedia("(min-width: 1024px)").matches) v.scrollIntoView({ block: "nearest", behavior: "smooth" });
  };
  const k = loc.trim().toLowerCase();
  const hien = cues.map((c, i) => [c, i] as const).filter(([c]) => !k || c[2].toLowerCase().includes(k));

  return (
    <Dialog
      open
      onClose={onHuy}
      size="xl"
      sticky
      title={`${hoi.nutXong ? "Sửa phụ đề" : "Duyệt phụ đề gốc"} (${cues.length} dòng)`}
      sub={`${hoi.tieuDe}${hoi.ngonNgu ? ` · ngôn ngữ: ${hoi.ngonNgu}` : ""}. Sửa xong bấm ${hoi.nutXong ?? "Tiếp tục để dịch và lồng tiếng"}.`}
      footer={
        <>
          <Button variant="ghost" icon={<Undo2 className="size-3.5" />} disabled={!lichSu.length} onClick={() => { setCues(lichSu[lichSu.length - 1]); setLichSu((h) => h.slice(0, -1)); }}>
            Hoàn tác
          </Button>
          <span className="mr-auto" />
          <Button variant="ghost" onClick={onHuy}>
            {hoi.nutHuy ?? "Huỷ quy trình"}
          </Button>
          <Button variant="primary" disabled={!cues.length} onClick={() => onXong(cues.filter((c) => c[2].trim()))}>
            {hoi.nutXong ?? "Tiếp tục: dịch và lồng tiếng"}
          </Button>
        </>
      }
    >
      {/* Màn rộng: danh sách bên trái (chiếm 2 hàng), video + công cụ bên phải. Màn hẹp: video, danh sách, công cụ (gập) xếp dọc. */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_300px] lg:grid-rows-[auto_1fr]">
        {hoi.video && <video ref={vid} src={hoi.video} controls preload="metadata" className="aspect-video w-full rounded-lg bg-black lg:col-start-2 lg:row-start-1" />}
        <div className="min-w-0 space-y-2 lg:col-start-1 lg:row-span-2 lg:row-start-1">
          <input className="o-nhap-nho w-full" placeholder="Lọc dòng theo chữ..." value={loc} onChange={(e) => setLoc(e.target.value)} />
          <div className="max-h-[50dvh] overflow-y-auto rounded-lg border border-line lg:max-h-[58vh]">
            {hien.map(([c, i]) => (
              <div
                key={i}
                // màn hẹp: hàng trên số dòng + giờ + nút, ô chữ xuống hàng dưới chiếm cả bề rộng
                className="grid grid-cols-[32px_minmax(0,1fr)_minmax(0,1fr)_auto] items-center gap-1.5 border-b border-line px-2 py-1.5 last:border-b-0 md:grid-cols-[36px_74px_74px_minmax(0,1fr)_auto] md:py-1"
              >
                <button type="button" onClick={() => tua(c[0])} title="Xem đoạn này" className="so h-7 rounded text-[11.5px] text-subtle hover:bg-surface-2 hover:text-accent">
                  {i + 1}
                </button>
                <input
                  type="number"
                  step={0.1}
                  min={0}
                  className="o-nhap-nho so h-7 px-1.5"
                  key={`b${i}-${c[0]}`}
                  defaultValue={+c[0].toFixed(2)}
                  aria-label={`Dòng ${i + 1}: bắt đầu`}
                  onBlur={(e) => {
                    const v = Number(e.target.value);
                    if (!Number.isFinite(v) || v < 0 || v === +c[0].toFixed(2)) return;
                    const het = c[0] + c[1];
                    dat(cues.map((x, j): Cue => (j === i ? [v, Math.max(CUE_NGAN_NHAT, +(het - v).toFixed(3)), x[2]] : x)));
                  }}
                />
                <input
                  type="number"
                  step={0.1}
                  min={0}
                  className="o-nhap-nho so h-7 px-1.5"
                  key={`k${i}-${c[0] + c[1]}`}
                  defaultValue={+(c[0] + c[1]).toFixed(2)}
                  aria-label={`Dòng ${i + 1}: kết thúc`}
                  onBlur={(e) => {
                    const v = Number(e.target.value);
                    if (!Number.isFinite(v) || v <= c[0] || v === +(c[0] + c[1]).toFixed(2)) return;
                    dat(cues.map((x, j): Cue => (j === i ? [x[0], +(v - x[0]).toFixed(3), x[2]] : x)));
                  }}
                />
                <input
                  ref={(el) => {
                    oChu.current[i] = el;
                  }}
                  className="o-nhap-nho h-7 min-w-0 max-md:col-span-full max-md:row-start-2 max-md:h-8"
                  key={`t${i}-${c[2]}`}
                  defaultValue={c[2]}
                  maxLength={300}
                  aria-label={`Dòng ${i + 1}: nội dung`}
                  onBlur={(e) => e.target.value !== c[2] && dat(cues.map((x, j): Cue => (j === i ? [x[0], x[1], e.target.value] : x)))}
                />
                <div className="flex gap-0.5">
                  <Button
                    size="xs"
                    variant="ghost"
                    title="Tách dòng tại vị trí con trỏ trong ô chữ"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => {
                      const o = oChu.current[i];
                      const at = o?.selectionStart ?? 0;
                      const cur = cues.map((x, j): Cue => (j === i && o ? [x[0], x[1], o.value] : x));
                      const out = o && at > 0 && at < o.value.length ? tachDong(cur, i, at) : null;
                      if (!out) return toast("Đặt con trỏ vào giữa dòng chữ rồi bấm Tách", "info");
                      dat(out);
                    }}
                  >
                    Tách
                  </Button>
                  <Button size="xs" variant="ghost" title="Gộp với dòng kế tiếp" onClick={() => { const out = gopDong(cues, i); if (!out) return toast("Đây là dòng cuối", "info"); dat(out); }}>
                    Gộp
                  </Button>
                  <Button size="xs" variant="ghost" className="text-err" title="Xoá dòng này" onClick={() => dat(cues.filter((_, j) => j !== i))}>
                    Xoá
                  </Button>
                </div>
              </div>
            ))}
            {!hien.length && <p className="p-4 text-center text-[12.5px] text-subtle">Không có dòng nào khớp.</p>}
          </div>
        </div>
        <div className={cn("space-y-4 text-[12.5px] lg:col-start-2", hoi.video ? "lg:row-start-2" : "lg:row-start-1")}>
          <button type="button" onClick={() => setCongCu((x) => !x)} aria-expanded={congCu} className="flex items-center gap-1 text-[12.5px] font-medium text-muted hover:text-fg lg:hidden">
            Tìm và thay, dời giờ, chuẩn hoá <ChevronDown className={cn("size-3.5 transition-transform", congCu && "rotate-180")} />
          </button>
          <div className={cn("space-y-4", !congCu && "max-lg:hidden")}>
            <div className="space-y-1.5">
              <h4 className="nhan-nho">Tìm và thay</h4>
              <input className="o-nhap-nho w-full" placeholder="Tìm" value={tim} onChange={(e) => setTim(e.target.value)} />
              <input className="o-nhap-nho w-full" placeholder="Thay bằng" value={thay} onChange={(e) => setThay(e.target.value)} />
              <Button size="xs" disabled={!tim} onClick={() => { const r = thayTatCa(cues, tim, thay); if (!r.dem) return toast("Không có dòng nào chứa chữ này", "info"); dat(r.cues); toast(`Đã thay trong ${r.dem} dòng`, "ok"); }}>
                Thay tất cả
              </Button>
            </div>
            <div className="space-y-1.5">
              <h4 className="nhan-nho">Dời cả bộ phụ đề</h4>
              <div className="flex items-center gap-1.5">
                <input type="number" step={0.1} className="o-nhap-nho so w-24" value={doi} onChange={(e) => setDoi(Number(e.target.value))} aria-label="Số giây dời" />
                <span className="text-muted">giây</span>
                <Button size="xs" disabled={!doi} onClick={() => dat(doiGio(cues, doi))}>
                  Dời
                </Button>
              </div>
              <p className="text-[11.5px] text-subtle">Số âm: sớm hơn; số dương: muộn hơn.</p>
            </div>
            <Button size="xs" onClick={() => dat(chuanHoa(cues))} title="Bỏ khoảng trắng thừa, bỏ dấu cách trước dấu câu, viết hoa chữ đầu dòng">
              Chuẩn hoá chữ
            </Button>
          </div>
        </div>
      </div>
    </Dialog>
  );
}
