// Khung demo của mục "Chỉnh sửa tự động", port waAutoEditStage (autoreup/public/js/pages/workflows/edit-video.js):
// một ảnh mẫu, vẽ lên đó các thao tác theo thứ tự chạy thật (che vùng → cắt khung → logo → watermark). Kéo thả được hai thứ:
// vùng che (tối đa 6, mỗi chiều ≥ 2%) và khung cắt (một khung, mỗi chiều ≥ 20%, khớp EditCrop ở server); logo, watermark, ô dò chữ
// ở góc chỉ hiển thị gần đúng vị trí / cỡ đã chọn. Toạ độ luôn theo tỉ lệ 0..1 của khung hình GỐC.
// Nền: ảnh mẫu riêng của quy trình (GET/POST/DELETE /api/workflows/{id}/demo-image) hoặc ảnh bìa một video trong Kho.
// Phụ đề (28/11/2026, người dùng: "hiển thị ảnh preview như chỉnh sửa tự động và Vị trí phụ đề có thể tự canh được trên preview ... hoặc dùng chung"): có `phuDe` thì
// vẽ thêm một dòng phụ đề mẫu đúng kiểu đã chọn (cỡ theo % cạnh ngắn, lề theo % chiều cao, viền = cỡ × viền × 0,04 như `dot_phu_de` ở server) và công cụ "Phụ đề":
// kéo dòng mẫu lên / xuống để đặt Vị trí (thả ở 1/3 trên = Trên, giữa = Giữa, dưới = Dưới) và cách mép. `chiPhuDe`: chỉ mở công cụ này (khung ở mục phụ đề).
// Trạng thái kéo giữ ở useRef (pointermove tới trước khi React vẽ lại thì state cũ sẽ làm mất nét vẽ, xem MEMORY.md).
import { useRef, useState, type PointerEvent as PE } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ImageUp, Trash2, X } from "lucide-react";
import { api, del, enc, get } from "@/lib/api";
import type { MucKho } from "@/api/types";
import { cn } from "@/lib/cn";
import { Button, Seg } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";
import type { AutoEdit, SubStyle, Vi } from "@/pages/quy-trinh/kieu";

export interface ChuDe {
  text: string;
  font: string;
  color: string;
  outline_color: string;
  outline: number;
  bold: boolean;
}
export interface VungChe {
  x: number;
  y: number;
  w: number;
  h: number;
  mode: "blur" | "box" | "delogo";
  replace?: ChuDe;
}
export interface KhungCat {
  x: number;
  y: number;
  w: number;
  h: number;
  scale?: boolean;
}

const TOI_DA_VUNG = 6;
const VUNG_NHO_NHAT = 0.02;
const CAT_NHO_NHAT = 0.2;
const CAT_MAC_DINH: KhungCat = { x: 0.04, y: 0.04, w: 0.92, h: 0.92 };
const TI_LE: [string, number][] = [
  ["Dọc 9:16", 9 / 16],
  ["Ngang 16:9", 16 / 9],
  ["Vuông 1:1", 1],
];
const CACH_CHE: [VungChe["mode"], string][] = [
  ["blur", "Xoá chữ (làm mờ)"],
  ["box", "Hộp đen"],
  ["delogo", "Xoá logo"],
];
const kep = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));

type Keo = {
  loai: "ve" | "doi" | "co";
  ds: "vung" | "cat" | "phude";
  idx: number;
  px: number;
  py: number;
  goc: { x: number; y: number; w: number; h: number };
  truoc: VungChe[] | KhungCat | null;
  /** kết quả của lần di chuột gần nhất (đọc lúc thả chuột, không đọc state có thể chưa kịp vẽ lại) */
  cuoi?: VungChe[] | KhungCat | null;
};

interface Props {
  ae: AutoEdit;
  setAe: (p: Partial<AutoEdit>) => void;
  /** mã quy trình: có thì dùng / tải lên được ảnh nền mẫu riêng */
  wfId?: string;
  /** ảnh nền ưu tiên (vd ảnh bìa video đang chọn ở Chạy thủ công) */
  anhNen?: { src: string; tiLe?: number } | null;
  /** phụ đề in lên hình: vẽ dòng mẫu và cho kéo để đặt vị trí / cách mép */
  phuDe?: { ss: SubStyle; setSs: (p: Partial<SubStyle>) => void; ghiCong?: string | null };
  /** chỉ công cụ Phụ đề (khung ở mục "Kiểu phụ đề in trên hình"): vùng che, khung cắt chỉ để xem */
  chiPhuDe?: boolean;
}

const NHAN_VI_TRI: Record<SubStyle["position"], string> = { top: "Trên", middle: "Giữa", bottom: "Dưới" };

/** Kiểu chữ của dòng phụ đề mẫu, theo cùng tỉ lệ với bộ vẽ phụ đề ở server (`cqmin` = % cạnh ngắn của khung). */
function kieuPhuDe(ss: SubStyle) {
  const vien = ss.size * ss.outline * 0.04 * 2; // CSS vẽ viền nửa trong nửa ngoài nét chữ: nhân đôi để phần ngoài bằng bản in
  return {
    fontFamily: `"${ss.font}", sans-serif`,
    fontSize: `${ss.size}cqmin`,
    fontWeight: ss.bold ? 700 : 400,
    color: ss.color,
    WebkitTextStroke: ss.outline > 0 ? `${vien}cqmin ${ss.outline_color}` : undefined,
    paintOrder: "stroke fill",
    ...(ss.box
      ? { background: `color-mix(in srgb, ${ss.box_color} ${Math.round(ss.box_opacity * 100)}%, transparent)`, padding: `${ss.size * 0.175}cqmin ${ss.size * 0.35}cqmin`, borderRadius: `${ss.size * 0.25}cqmin` }
      : {}),
  } as const;
}

function viTriPhuDe(ss: SubStyle) {
  return ss.position === "top" ? { top: `${ss.margin}%` } : ss.position === "middle" ? { top: "50%", transform: "translateY(-50%)" } : { bottom: `${ss.margin}%` };
}

export function KhungDemo({ ae, setAe, wfId, anhNen, phuDe, chiPhuDe }: Props) {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const vung = (ae.regions ?? []) as VungChe[];
  const cat = (ae.crop ?? null) as KhungCat | null;
  const [cong, setCong] = useState<"vung" | "cat" | "phude">(chiPhuDe ? "phude" : "vung");
  const [chon, setChon] = useState(vung.length ? 0 : -1);
  const [tiLeTay, setTiLeTay] = useState<number | null>(null);
  const khung = useRef<HTMLDivElement>(null);
  const keo = useRef<Keo | null>(null);
  const tep = useRef<HTMLInputElement>(null);

  const mau = useQuery({
    queryKey: ["demo-anh", wfId ?? ""],
    enabled: !!wfId,
    queryFn: ({ signal }) => get<{ co: boolean; rong?: number; cao?: number; v?: number | string }>(`/api/workflows/${enc(wfId!)}/demo-image/info`, signal),
    staleTime: 60_000,
  });
  const kho = useQuery({
    queryKey: ["kho-anh-mau"],
    enabled: !anhNen && !(mau.data?.co ?? false),
    queryFn: ({ signal }) => get<{ items: MucKho[] }>("/api/library?tab=source&limit=24", signal).then((d) => d.items.find((i) => i.has_thumb && !i.missing) ?? null),
    staleTime: 300_000,
  });
  const nen = mau.data?.co
    ? { src: `/api/workflows/${enc(wfId!)}/demo-image?v=${mau.data.v ?? ""}`, tiLe: mau.data.rong && mau.data.cao ? mau.data.rong / mau.data.cao : undefined }
    : anhNen
      ? anhNen
      : kho.data
        ? { src: `/api/library/${enc(kho.data.id)}/thumb`, tiLe: kho.data.width && kho.data.height ? kho.data.width / kho.data.height : undefined }
        : null;
  const tiLe = tiLeTay ?? nen?.tiLe ?? 9 / 16;

  const diem = (e: { clientX: number; clientY: number }) => {
    const r = khung.current!.getBoundingClientRect();
    return { px: kep((e.clientX - r.left) / r.width), py: kep((e.clientY - r.top) / r.height) };
  };
  const datVung = (ds: VungChe[]) => setAe({ regions: ds });
  const datCat = (c: KhungCat | null) => setAe({ crop: c });

  const batDau = (e: PE<HTMLDivElement>) => {
    if (e.button !== 0) return;
    const { px, py } = diem(e);
    const el = (e.target as HTMLElement).closest<HTMLElement>("[data-loai]");
    const loai = el?.dataset.loai;
    const idx = Number(el?.dataset.idx ?? -1);
    const co = !!(e.target as HTMLElement).closest("[data-co]");
    try {
      khung.current?.setPointerCapture(e.pointerId);
    } catch {
      /* sự kiện giả (kiểm thử) không có con trỏ thật */
    }
    if (cong === "phude") {
      if (!phuDe) return;
      keo.current = { loai: "doi", ds: "phude", idx: 0, px, py, goc: { x: 0, y: 0, w: 0, h: 0 }, truoc: null };
      datPhuDe(py);
      return;
    }
    if (cong === "vung") {
      if (loai === "vung" && vung[idx]) {
        setChon(idx);
        const r = vung[idx];
        keo.current = { loai: co ? "co" : "doi", ds: "vung", idx, px, py, goc: { ...r }, truoc: vung };
        return;
      }
      if (vung.length >= TOI_DA_VUNG) return toast(`Tối đa ${TOI_DA_VUNG} vùng che. Bỏ bớt một vùng rồi vẽ tiếp.`, "info");
      const moi: VungChe = { x: px, y: py, w: 0, h: 0, mode: "blur" };
      datVung([...vung, moi]);
      setChon(vung.length);
      keo.current = { loai: "ve", ds: "vung", idx: vung.length, px, py, goc: { ...moi }, truoc: vung };
      return;
    }
    if (loai === "cat" && cat) {
      keo.current = { loai: co ? "co" : "doi", ds: "cat", idx: 0, px, py, goc: { ...cat }, truoc: cat };
      return;
    }
    keo.current = { loai: "ve", ds: "cat", idx: 0, px, py, goc: { x: px, y: py, w: 0, h: 0 }, truoc: cat };
    datCat({ x: px, y: py, w: 0, h: 0, scale: cat?.scale });
  };

  /** Đặt vị trí phụ đề theo điểm thả `py` (0..1 theo chiều cao, là giữa dòng phụ đề): 1/3 trên = Trên, 1/3 dưới = Dưới, còn lại = Giữa. */
  const datPhuDe = (py: number) => {
    if (!phuDe || !khung.current) return;
    const r = khung.current.getBoundingClientRect();
    const nuaCao = ((phuDe.ss.size / 100) * Math.min(r.width, r.height) * 1.2) / r.height / 2;
    const le = (v: number) => Math.round(kep(v, 0, 0.4) * 100);
    if (py < 1 / 3) phuDe.setSs({ position: "top", margin: le(py - nuaCao) });
    else if (py > 2 / 3) phuDe.setSs({ position: "bottom", margin: le(1 - py - nuaCao) });
    else phuDe.setSs({ position: "middle" });
  };

  const di = (e: PE<HTMLDivElement>) => {
    const k = keo.current;
    if (!k) return;
    const { px, py } = diem(e);
    if (k.ds === "phude") {
      datPhuDe(py);
      return;
    }
    const g = k.goc;
    let r: { x: number; y: number; w: number; h: number };
    if (k.loai === "ve") r = { x: Math.min(k.px, px), y: Math.min(k.py, py), w: Math.abs(px - k.px), h: Math.abs(py - k.py) };
    else if (k.loai === "doi") {
      const x = kep(g.x + px - k.px, 0, 1 - g.w);
      const y = kep(g.y + py - k.py, 0, 1 - g.h);
      r = { ...g, x, y };
    } else r = { ...g, w: kep(g.w + px - k.px, 0.005, 1 - g.x), h: kep(g.h + py - k.py, 0.005, 1 - g.y) };
    if (k.ds === "vung") {
      const ds = [...((k.truoc as VungChe[]) ?? [])];
      const cu = k.loai === "ve" ? { mode: "blur" as const } : ds[k.idx];
      ds[k.idx] = { ...cu, ...r } as VungChe;
      k.cuoi = ds;
      datVung(ds);
    } else {
      const c = { ...r, scale: (k.truoc as KhungCat | null)?.scale };
      k.cuoi = c;
      datCat(c);
    }
  };

  const xong = () => {
    const k = keo.current;
    keo.current = null;
    if (!k) return;
    if (k.ds === "vung") {
      // vẽ quá nhỏ (bấm nhầm) thì bỏ vùng vừa vẽ; kéo / đổi cỡ quá nhỏ thì trả lại cỡ cũ
      const ds = (k.cuoi as VungChe[] | undefined) ?? [...((k.truoc as VungChe[]) ?? []), { ...k.goc, mode: "blur" as const }];
      const r = ds[k.idx];
      if (r && (r.w < VUNG_NHO_NHAT || r.h < VUNG_NHO_NHAT)) {
        if (k.loai === "ve") {
          datVung(ds.filter((_, i) => i !== k.idx));
          setChon(-1);
        } else datVung(k.truoc as VungChe[]);
      }
    } else {
      const c = k.cuoi === undefined ? (k.loai === "ve" ? { ...k.goc } : null) : (k.cuoi as KhungCat | null);
      if (c && (c.w < CAT_NHO_NHAT || c.h < CAT_NHO_NHAT)) {
        datCat(k.truoc as KhungCat | null);
        if (k.loai === "ve") toast("Khung cắt quá nhỏ (mỗi chiều phải từ 20% trở lên): giữ khung cũ.", "info");
      }
    }
  };

  const r = vung[chon];
  const suaVung = (p: Partial<VungChe>) => datVung(vung.map((v, i) => (i === chon ? ({ ...v, ...p } as VungChe) : v)));
  const taiAnh = async (f: File) => {
    if (!wfId) return;
    try {
      await api(`/api/workflows/${enc(wfId)}/demo-image`, { method: "POST", headers: { "Content-Type": f.type || "application/octet-stream" }, body: f });
      toast("Đã đặt ảnh nền mẫu cho quy trình", "ok");
      setTiLeTay(null);
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["demo-anh", wfId] });
  };

  const logo = ae.logo;
  const wm = ae.watermark;
  const goc = ae.cover_corners;
  const viTri = (v: Vi) => ({ [v.includes("l") ? "left" : "right"]: "3%", [v.includes("t") ? "top" : "bottom"]: "3%" });

  return (
    <div className="col-span-full grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_260px] rounded-lg border border-line bg-surface-2/40 p-3">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          {!chiPhuDe && (
            <Seg
              value={cong}
              onChange={setCong}
              items={[
                { value: "vung", label: `Vẽ vùng che (${vung.length}/${TOI_DA_VUNG})` },
                { value: "cat", label: cat ? "Khung cắt" : "Khung cắt (tắt)" },
                ...(phuDe ? [{ value: "phude" as const, label: "Phụ đề" }] : []),
              ]}
            />
          )}
          <Seg value={String(tiLe)} onChange={(v) => setTiLeTay(Number(v))} items={TI_LE.map(([nhan, t]) => ({ value: String(t), label: nhan }))} />
        </div>
        <div className="flex justify-center rounded-md bg-[#07080b] p-2">
          <div
            ref={khung}
            onPointerDown={batDau}
            onPointerMove={di}
            onPointerUp={xong}
            onPointerCancel={xong}
            role="application"
            aria-label="Khung demo: kéo để vẽ vùng che hoặc khung cắt, kéo vùng để di chuyển, kéo góc dưới phải để đổi cỡ"
            className="relative max-h-[440px] w-full touch-none overflow-hidden bg-[#111] select-none"
            style={{ aspectRatio: String(tiLe), maxWidth: `${440 * tiLe}px`, containerType: "size" }}
          >
            {nen ? (
              <img src={nen.src} alt="" draggable={false} className="pointer-events-none absolute inset-0 size-full object-cover" />
            ) : (
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-[11px] text-subtle">Chưa có ảnh mẫu</div>
            )}
            {goc?.corners.map((c) => (
              <div key={c} className="pointer-events-none absolute border border-dashed border-warn/80" style={{ width: `${goc.w * 100}%`, height: `${goc.h * 100}%`, [c.includes("l") ? "left" : "right"]: 0, [c.includes("t") ? "top" : "bottom"]: 0 }}>
                <span className="absolute top-0 left-0 bg-warn/80 px-1 text-[9px] text-black">Dò chữ</span>
              </div>
            ))}
            {vung.map((v, i) => (
              <div
                key={i}
                data-loai="vung"
                data-idx={i}
                className={cn(
                  "absolute border-2",
                  cong === "vung" ? "cursor-move" : "pointer-events-none",
                  v.mode === "box" ? "border-white/70 bg-black/80" : v.mode === "delogo" ? "border-warn bg-warn/20" : "border-accent bg-accent/25 backdrop-blur-[3px]",
                  i === chon && cong === "vung" && "ring-2 ring-white",
                )}
                style={{ left: `${v.x * 100}%`, top: `${v.y * 100}%`, width: `${v.w * 100}%`, height: `${v.h * 100}%` }}
              >
                <span className="absolute top-0 left-0 bg-black/70 px-1 text-[9px] text-white">{i + 1}</span>
                {v.replace?.text && (
                  <span className="pointer-events-none absolute inset-0 flex items-center justify-center overflow-hidden text-center text-[10px] font-bold" style={{ color: v.replace.color }}>
                    {v.replace.text}
                  </span>
                )}
                {cong === "vung" && <span data-co className="absolute -right-1 -bottom-1 size-3 cursor-nwse-resize rounded-sm border border-black bg-white" />}
              </div>
            ))}
            {cat && (
              <div
                data-loai="cat"
                className={cn("absolute border-2 border-dashed border-ok", cong === "cat" ? "cursor-move" : "pointer-events-none")}
                style={{ left: `${cat.x * 100}%`, top: `${cat.y * 100}%`, width: `${cat.w * 100}%`, height: `${cat.h * 100}%`, boxShadow: "0 0 0 9999px rgba(0,0,0,.55)" }}
              >
                <span className="absolute top-0 left-0 bg-ok px-1 text-[9px] font-semibold text-black">Giữ lại</span>
                {cong === "cat" && <span data-co className="absolute -right-1 -bottom-1 size-3 cursor-nwse-resize rounded-sm border border-black bg-white" />}
              </div>
            )}
            {phuDe && (
              <div data-loai="phude" className={cn("absolute inset-x-0 flex justify-center", cong === "phude" ? "cursor-ns-resize" : "pointer-events-none")} style={viTriPhuDe(phuDe.ss)}>
                <span className={cn("max-w-[90%] text-center leading-[1.2]", cong === "phude" && "outline-1 outline-offset-2 outline-dashed outline-accent")} style={kieuPhuDe(phuDe.ss)}>
                  {phuDe.ghiCong ? `Phim được thuyết minh bởi ${phuDe.ghiCong}` : "Đây là dòng phụ đề mẫu của video"}
                </span>
              </div>
            )}
            {logo && (
              <div className="pointer-events-none absolute flex aspect-square items-center justify-center rounded-full border border-white/70 bg-white/20 text-[9px] font-bold text-white" style={{ ...viTri(logo.position), width: `${logo.size}%`, opacity: logo.opacity }}>
                LOGO
              </div>
            )}
            {wm && (
              <div
                className="pointer-events-none absolute truncate text-center font-bold"
                style={{ left: `${wm.x * 100}%`, top: `${wm.y * 100}%`, width: `${wm.size}%`, transform: `translate(${wm.x > 0.66 ? "-100%" : wm.x > 0.33 ? "-50%" : "0"}, -100%)`, color: wm.color, opacity: wm.opacity, fontSize: 11, textShadow: `0 0 2px ${wm.outline_color}` }}
              >
                {wm.text}
              </div>
            )}
          </div>
        </div>
        <p className="text-[11px] text-subtle">
          {cong === "phude"
            ? "Kéo dòng phụ đề mẫu lên / xuống (hoặc bấm vào chỗ muốn đặt): thả ở 1/3 trên = Trên, ở giữa = Giữa, 1/3 dưới = Dưới; khoảng cách tới mép tự tính."
            : cong === "vung"
              ? "Kéo trên khung để vẽ vùng che; kéo vùng để di chuyển, kéo ô vuông ở góc dưới phải để đổi cỡ."
              : "Kéo trên khung để vẽ khung giữ lại (bỏ phần ngoài); kéo khung để di chuyển, ô ở góc để đổi cỡ."}{" "}
          Logo, watermark, ô dò chữ và phụ đề mẫu chỉ hiện gần đúng.
        </p>
      </div>

      <div className="space-y-3 text-[12.5px]">
        {cong === "phude" && phuDe ? (
          <div className="space-y-1.5">
            <b>Phụ đề in trên hình</b>
            <p>
              Vị trí: <b>{NHAN_VI_TRI[phuDe.ss.position]}</b>
              {phuDe.ss.position !== "middle" && (
                <>
                  , cách mép <b className="so">{phuDe.ss.margin}%</b> chiều cao
                </>
              )}
            </p>
            <p className="text-[11.5px] text-subtle">Font, cỡ chữ, màu, viền, chữ đậm và nền hộp chỉnh ở các ô {chiPhuDe ? "phía trên" : "của mục Video và phụ đề"}; khung này vẽ theo đúng các ô đó.</p>
          </div>
        ) : cong === "vung" ? (
          r ? (
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <b>Vùng {chon + 1}</b>
                <Button size="xs" variant="ghost" className="ml-auto" icon={<X className="size-3.5" />} onClick={() => { datVung(vung.filter((_, i) => i !== chon)); setChon(-1); }}>
                  Bỏ vùng này
                </Button>
              </div>
              <select className="o-nhap-nho w-full" value={r.mode} onChange={(e) => suaVung({ mode: e.target.value as VungChe["mode"], ...(e.target.value === "delogo" ? { replace: undefined } : {}) })} aria-label="Cách che vùng đang chọn">
                {CACH_CHE.map(([v, nhan]) => (
                  <option key={v} value={v}>
                    {nhan}
                  </option>
                ))}
              </select>
              <div className="flex gap-1.5">
                <input
                  className="o-nhap-nho min-w-0 flex-1"
                  maxLength={80}
                  disabled={r.mode === "delogo"}
                  placeholder={r.mode === "delogo" ? "Xoá logo không đi với chữ đè" : "Chữ đè (tuỳ chọn)"}
                  value={r.replace?.text ?? ""}
                  onChange={(e) => {
                    const t = e.target.value;
                    suaVung({ replace: t.trim() ? { text: t, font: "Arial", color: r.replace?.color ?? "#FFFFFF", outline_color: "#000000", outline: 2, bold: true } : undefined });
                  }}
                  aria-label="Chữ đè lên vùng che"
                />
                <input
                  type="color"
                  className="h-8 w-9 rounded border border-line bg-transparent"
                  value={r.replace?.color ?? "#FFFFFF"}
                  disabled={!r.replace}
                  onChange={(e) => r.replace && suaVung({ replace: { ...r.replace, color: e.target.value.toUpperCase() } })}
                  aria-label="Màu chữ đè"
                />
              </div>
            </div>
          ) : (
            <p className="text-subtle">{vung.length ? "Bấm vào một vùng để chọn." : "Chưa có vùng nào: kéo trên khung để vẽ."}</p>
          )
        ) : (
          <div className="space-y-2">
            <label className="flex items-center gap-2">
              <input type="checkbox" className="accent-[var(--btn)]" checked={!!cat} onChange={(e) => datCat(e.target.checked ? { ...CAT_MAC_DINH } : null)} />
              Cắt khung hình (chỉ giữ một vùng)
            </label>
            {cat && (
              <>
                <label className="flex items-center gap-2">
                  <input type="checkbox" className="accent-[var(--btn)]" checked={cat.scale !== false} onChange={(e) => datCat({ ...cat, scale: e.target.checked })} />
                  Phóng phần giữ lại về cỡ khung gốc
                </label>
                <p className="text-[11.5px] text-subtle">Cắt khung luôn mã hoá lại video. Khung hình xuất khác "Giữ nguyên" thì phần giữ lại được đưa vào khung đó, ô phóng không còn tác dụng.</p>
                <Button size="xs" onClick={() => datCat({ ...CAT_MAC_DINH, scale: cat.scale })}>
                  Đặt lại khung
                </Button>
              </>
            )}
          </div>
        )}
        {wfId && (
          <div className="space-y-1.5 border-t border-line pt-3">
            <p className="text-[11.5px] text-subtle">Ảnh nền mẫu: {mau.data?.co ? "ảnh riêng của quy trình" : "ảnh bìa một video trong Kho"}. Đặt ảnh chụp đúng khung video nguồn để canh vùng chính xác.</p>
            <input ref={tep} type="file" accept="image/*" hidden onChange={(e) => e.target.files?.[0] && taiAnh(e.target.files[0])} />
            <div className="flex gap-1.5">
              <Button size="xs" icon={<ImageUp className="size-3.5" />} onClick={() => tep.current?.click()}>
                {mau.data?.co ? "Đổi ảnh nền" : "Tải ảnh nền mẫu"}
              </Button>
              {mau.data?.co && (
                <Button
                  size="xs"
                  variant="ghost"
                  icon={<Trash2 className="size-3.5" />}
                  onClick={async () => {
                    if (!(await confirm({ title: "Gỡ ảnh nền mẫu", body: "Khung demo quay về dùng ảnh bìa video trong Kho. Không ảnh hưởng tới video.", confirm: "Gỡ ảnh" }))) return;
                    try {
                      await del(`/api/workflows/${enc(wfId)}/demo-image`);
                    } catch (e) {
                      toast(e instanceof Error ? e.message : String(e), "err");
                    }
                    qc.invalidateQueries({ queryKey: ["demo-anh", wfId] });
                  }}
                >
                  Gỡ ảnh
                </Button>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
