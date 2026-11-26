// Chỉnh sửa video: nguồn là mục Kho (?lib=<mã>) hoặc file tải lên (POST /api/edit/upload); cắt đoạn, tắt tiếng, vẽ vùng che trên khung hình
// (kéo chuột), khung xuất 9:16 / 16:9 / 1:1, logo, chữ watermark, chia phần; xuất bằng POST /api/edit/jobs rồi theo dõi /api/edit/jobs/{id}.
// Server dựng lệnh ffmpeg bằng danh sách đối số; nguồn chỉ là mã Kho / mã file tải lên, không bao giờ là URL hay đường dẫn tuỳ ý.
import { useEffect, useRef, useState, type PointerEvent as PE } from "react";
import { useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownToLine, Film, FolderOpen, Scissors, Square, Trash2, Upload } from "lucide-react";
import { ApiError, api, enc, get, post } from "@/lib/api";
import { legacy } from "@/lib/env";
import { dongHo, dungLuong, slugify } from "@/lib/format";
import { cn } from "@/lib/cn";
import type { MucKho } from "@/api/types";
import { Badge, Button, Card, CardHeader, Empty, ErrorBox, Field, Meter, PageHeader, Seg, SkeletonRows, Switch } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useToast } from "@/components/ui/feedback";

type Nguon = { kind: "library"; id: string; title: string; split: boolean } | { kind: "upload"; id: string; title: string; url: string };
interface Vung {
  x: number;
  y: number;
  w: number;
  h: number;
  mode: "blur" | "box" | "delogo";
}
interface TacVu {
  id: string;
  status: string;
  percent: number;
  error: string | null;
  name?: string;
  size?: number;
}
const GOC = [
  { v: "tl", nhan: "Trái trên" },
  { v: "tr", nhan: "Phải trên" },
  { v: "bl", nhan: "Trái dưới" },
  { v: "br", nhan: "Phải dưới" },
] as const;

function ChonTuKho({ open, onClose, onChon }: { open: boolean; onClose: () => void; onChon: (m: MucKho) => void }) {
  const [tab, setTab] = useState<"source" | "product">("source");
  const [q, setQ] = useState("");
  const kho = useQuery({ queryKey: ["kho-chon", tab, q], enabled: open, queryFn: ({ signal }) => get<{ items: MucKho[] }>(`/api/library?${new URLSearchParams({ tab, q, limit: "120" })}`, signal) });
  return (
    <Dialog open={open} onClose={onClose} size="lg" title="Chọn video từ Kho">
      <div className="mb-3 flex gap-2">
        <Seg value={tab} onChange={setTab} items={[{ value: "source", label: "Video gốc" }, { value: "product", label: "Thành phẩm" }]} />
        <input className="o-nhap-nho flex-1" placeholder="Tìm tiêu đề..." value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {kho.isPending ? (
        <SkeletonRows n={5} className="p-0" />
      ) : (
        <ul className="max-h-[60dvh] divide-y divide-line overflow-y-auto rounded-lg border border-line">
          {(kho.data?.items ?? [])
            .filter((m) => !m.missing)
            .map((m) => (
              <li key={m.id}>
                <button type="button" className="grid w-full grid-cols-[96px_minmax(0,1fr)] items-center gap-3 px-3 py-2 text-left hover:bg-surface-2" onClick={() => (onChon(m), onClose())}>
                  <div className="aspect-video overflow-hidden rounded bg-black">{m.has_thumb && <img src={`/api/library/${enc(m.id)}/thumb`} alt="" loading="lazy" className="size-full object-contain" />}</div>
                  <div className="min-w-0">
                    <div className="truncate text-[13px] font-medium">{m.title}</div>
                    <div className="text-[11.5px] text-subtle">
                      {m.product ?? `${m.platform} · ${m.channel}`} · {dongHo(m.duration)} · {dungLuong(m.size)}
                    </div>
                  </div>
                </button>
              </li>
            ))}
        </ul>
      )}
    </Dialog>
  );
}

export function ChinhSua() {
  const toast = useToast();
  const qc = useQueryClient();
  const [sp, setSp] = useSearchParams();
  const status = useQuery({ queryKey: ["edit-status"], queryFn: ({ signal }) => get<{ enabled: boolean }>("/api/edit/status", signal), staleTime: 300_000 });
  const logoDaLuu = useQuery({ queryKey: ["edit-logo"], queryFn: ({ signal }) => get<{ exists: boolean }>("/api/edit/logo", signal), staleTime: 60_000 });
  const [nguon, setNguon] = useState<Nguon | null>(null);
  const [moKho, setMoKho] = useState(false);
  const [dangTai, setDangTai] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const [thoiLuong, setThoiLuong] = useState(0);
  const [kt, setKt] = useState<{ w: number; h: number } | null>(null);
  const [batDau, setBatDau] = useState(0);
  const [ketThuc, setKetThuc] = useState<number | null>(null);
  const [chinhXac, setChinhXac] = useState(false);
  const [tatTieng, setTatTieng] = useState(false);
  const [dau, setDau] = useState<"mp4" | "mp3" | "m4a">("mp4");
  const [khung, setKhung] = useState<"original" | "youtube" | "reels" | "square">("original");
  const [fit, setFit] = useState<"blur" | "crop" | "pad">("blur");
  const [vung, setVung] = useState<Vung[]>([]);
  const [veVung, setVeVung] = useState(false);
  const [keo, setKeoState] = useState<{ x0: number; y0: number; x: number; y: number } | null>(null);
  // trạng thái kéo giữ ở ref: pointermove / pointerup đọc được ngay, không phụ thuộc lần vẽ lại của React
  const keoRef = useRef<{ x0: number; y0: number; x: number; y: number } | null>(null);
  const setKeo = (k: { x0: number; y0: number; x: number; y: number } | null) => {
    keoRef.current = k;
    setKeoState(k);
  };
  const [logo, setLogo] = useState<"" | "da_luu" | "file">("");
  const [logoFile, setLogoFile] = useState<{ id: string; url: string } | null>(null);
  const [logoCfg, setLogoCfg] = useState({ position: "br" as (typeof GOC)[number]["v"], size: 15, opacity: 1 });
  const [wm, setWm] = useState<{ bat: boolean; text: string; size: number; opacity: number; x: number; y: number }>({ bat: false, text: "", size: 25, opacity: 0.8, x: 0.04, y: 0.95 });
  const [chiaPhan, setChiaPhan] = useState<number | null>(null);
  const [luuKho, setLuuKho] = useState(true);
  const [ten, setTen] = useState("video");
  const [tv, setTv] = useState<TacVu | null>(null);
  const [loi, setLoi] = useState<string | null>(null);

  // ?lib=<mã>: mở thẳng một mục Kho
  useEffect(() => {
    const id = sp.get("lib");
    if (id && (!nguon || nguon.id !== id))
      get<MucKho>(`/api/library/${enc(id)}`)
        .then((m) => chonKho(m))
        .catch((e) => setLoi(e instanceof Error ? e.message : String(e)));
  }, [sp]); // eslint-disable-line react-hooks/exhaustive-deps

  // ?tai=<mã file tải lên>&xem=<đường dẫn /api/...>&ten=: mở video lồng tiếng của Chạy thủ công
  // (POST /api/dub/jobs/{id}/files/video/as-source đã chép nó thành file tải lên của trình chỉnh sửa)
  useEffect(() => {
    const id = sp.get("tai");
    const xem = sp.get("xem") ?? "";
    if (!id || nguon?.id === id || !xem.startsWith("/api/")) return;
    datLai();
    const t = sp.get("ten") || "video";
    setNguon({ kind: "upload", id, title: t, url: xem });
    setTen(slugify(t) || "video");
    setLuuKho(false);
  }, [sp]); // eslint-disable-line react-hooks/exhaustive-deps

  const datLai = () => {
    setBatDau(0);
    setKetThuc(null);
    setVung([]);
    setTv(null);
    setLoi(null);
    setKt(null);
  };
  const chonKho = (m: MucKho) => {
    datLai();
    setNguon({ kind: "library", id: m.id, title: m.title, split: m.split });
    setTen(slugify(m.title) || "video");
    setLuuKho(true);
    if (sp.get("lib") !== m.id) setSp({ lib: m.id }, { replace: true });
  };
  const taiLen = async (f: File) => {
    setDangTai(true);
    try {
      const r = await api<{ id: string }>(`/api/edit/upload?name=${encodeURIComponent(f.name)}`, { method: "POST", body: f });
      datLai();
      setNguon({ kind: "upload", id: r.id, title: f.name, url: URL.createObjectURL(f) });
      setTen(slugify(f.name.replace(/\.[^.]+$/, "")) || "video");
      setLuuKho(false);
      setSp({}, { replace: true });
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setDangTai(false);
  };
  const srcVideo = nguon ? (nguon.kind === "library" ? `/api/library/${enc(nguon.id)}/file` : nguon.url) : "";

  // Vẽ vùng che: kéo chuột trên khung video, toạ độ 0..1 theo khung hình thật (object-contain)
  const khungRef = useRef<HTMLDivElement>(null);
  const toaDo = (e: PE) => {
    const el = khungRef.current!;
    const r = el.getBoundingClientRect();
    const tl = kt ? kt.w / kt.h : 16 / 9;
    let w = r.width;
    let h = r.width / tl;
    if (h > r.height) {
      h = r.height;
      w = h * tl;
    }
    const ox = r.left + (r.width - w) / 2;
    const oy = r.top + (r.height - h) / 2;
    return { x: Math.min(1, Math.max(0, (e.clientX - ox) / w)), y: Math.min(1, Math.max(0, (e.clientY - oy) / h)), ox: ox - r.left, oy: oy - r.top, w, h };
  };
  const khungVe = (() => {
    const el = khungRef.current;
    if (!el || !kt) return null;
    const r = el.getBoundingClientRect();
    const tl = kt.w / kt.h;
    let w = r.width;
    let h = r.width / tl;
    if (h > r.height) {
      h = r.height;
      w = h * tl;
    }
    return { left: (r.width - w) / 2, top: (r.height - h) / 2, w, h };
  })();

  const xuat = async () => {
    if (!nguon) return;
    setLoi(null);
    try {
      let logoBody = null;
      if (logo === "da_luu") {
        const r = await post<{ id: string }>("/api/edit/logo/use");
        logoBody = { source: { kind: "upload", ref: r.id }, ...logoCfg };
      } else if (logo === "file" && logoFile) logoBody = { source: { kind: "upload", ref: logoFile.id }, ...logoCfg };
      const body = {
        video: nguon.kind === "library" ? { kind: "library", ref: nguon.id } : { kind: "upload", ref: nguon.id },
        audio: nguon.kind === "library" && nguon.split ? { kind: "library", ref: nguon.id, track: "audio" } : null,
        start: batDau,
        end: ketThuc,
        duration: thoiLuong || null,
        output: dau,
        precise: chinhXac,
        mute: dau === "mp4" && tatTieng,
        logo: dau === "mp4" ? logoBody : null,
        watermark: dau === "mp4" && wm.bat && wm.text.trim() ? { text: wm.text.trim(), font: "Arial", color: "#FFFFFF", outline_color: "#000000", outline: 2, bold: true, x: wm.x, y: wm.y, size: wm.size, opacity: wm.opacity } : null,
        regions: dau === "mp4" ? vung.map((v) => ({ ...v, start: 0, end: null })) : [],
        name: ten,
        format: dau === "mp4" ? khung : "original",
        fit,
        save_to_library: nguon.kind === "library" && luuKho,
        split_seconds: dau === "mp4" ? chiaPhan : null,
      };
      const r = await post<{ id: string }>("/api/edit/jobs", body);
      setTv({ id: r.id, status: "queued", percent: 0, error: null });
    } catch (e) {
      setLoi(e instanceof ApiError || e instanceof Error ? e.message : String(e));
    }
  };
  // theo dõi tác vụ
  useEffect(() => {
    if (!tv || ["done", "error", "cancelled"].includes(tv.status)) return;
    const t = setTimeout(async () => {
      try {
        const st = await get<TacVu>(`/api/edit/jobs/${enc(tv.id)}`);
        setTv(st);
        if (st.status === "done") {
          toast(luuKho && nguon?.kind === "library" ? "Xuất xong, đã lưu vào Kho (Thành phẩm: Chỉnh sửa)" : "Xuất xong", "ok");
          qc.invalidateQueries({ queryKey: ["kho"] });
        }
      } catch (e) {
        setTv({ ...tv, status: "error", error: e instanceof Error ? e.message : String(e) });
      }
    }, 800);
    return () => clearTimeout(t);
  }, [tv]); // eslint-disable-line react-hooks/exhaustive-deps

  const chay = !!tv && !["done", "error", "cancelled"].includes(tv.status);
  return (
    <>
      <PageHeader
        title="Chỉnh sửa video"
        sub="Cắt đoạn, che chữ / logo gốc, đổi khung hình cho Reels / Shorts, chèn logo và watermark, xuất ra file hoặc lưu thành phẩm vào Kho."
        actions={
          <>
            <a href={legacy(nguon?.kind === "library" ? `edit.html?lib=${nguon.id}` : "edit.html")} target="_blank" rel="noreferrer" className="text-[12px] text-subtle hover:text-muted" title="Bản cũ có thêm: phụ đề (nạp, dịch, sửa, đốt lên hình), timeline, theo dõi vật thể, khung cắt">
              Bản cũ (phụ đề, timeline, theo dõi vật thể)
            </a>
            <Button icon={<FolderOpen className="size-3.5" />} onClick={() => setMoKho(true)}>
              Chọn từ Kho
            </Button>
            <label className={cn("inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2.5 text-[12.5px] font-medium hover:border-line-strong", dangTai && "opacity-50")}>
              <Upload className="size-3.5" /> {dangTai ? "Đang tải lên..." : "Tải file lên"}
              <input type="file" accept="video/*,audio/*" className="hidden" disabled={dangTai} onChange={(e) => e.target.files?.[0] && taiLen(e.target.files[0])} />
            </label>
          </>
        }
      />
      {status.data && !status.data.enabled && <ErrorBox className="mb-4" error="Máy chưa có ffmpeg nên chưa chỉnh sửa được (cài: winget install Gyan.FFmpeg rồi khởi động lại AutoReup)." />}
      {!nguon ? (
        <Card>
          <Empty icon={<Film className="size-8" />} title="Chọn một video từ Kho hoặc tải file lên để bắt đầu">
            Mở từ trang Kho bằng đường dẫn <code className="font-mono">/chinh-sua?lib=&lt;mã&gt;</code>.
          </Empty>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(340px,1fr)]">
          <div className="space-y-3">
            <Card className="overflow-hidden">
              <div className="flex items-center gap-2 border-b border-line px-4 py-2.5">
                <span className="min-w-0 flex-1 truncate text-[13px] font-medium" title={nguon.title}>
                  {nguon.title}
                </span>
                {kt && <Badge tone="idle">{kt.w}×{kt.h}</Badge>}
                {thoiLuong > 0 && <Badge tone="idle">{dongHo(thoiLuong)}</Badge>}
                <Button size="xs" variant={veVung ? "primary" : "secondary"} icon={<Square className="size-3" />} disabled={dau !== "mp4" || vung.length >= 6} onClick={() => setVeVung((x) => !x)}>
                  {veVung ? "Đang vẽ vùng che: kéo trên hình" : "Vẽ vùng che"}
                </Button>
              </div>
              <div ref={khungRef} className="relative aspect-video bg-black select-none">
                <video
                  ref={video}
                  key={srcVideo}
                  src={srcVideo}
                  controls={!veVung}
                  className="size-full object-contain"
                  onLoadedMetadata={(e) => {
                    const v = e.currentTarget;
                    setThoiLuong(v.duration || 0);
                    if (v.videoWidth) setKt({ w: v.videoWidth, h: v.videoHeight });
                    else if (nguon.kind === "library" && !v.src.includes("web=1")) v.src = `${srcVideo}?web=1`; // HEVC/AV1: xin bản xem thử H.264
                  }}
                />
                {khungVe && (
                  <div
                    className={cn("absolute", veVung ? "cursor-crosshair" : "pointer-events-none")}
                    style={{ left: khungVe.left, top: khungVe.top, width: khungVe.w, height: khungVe.h }}
                    onPointerDown={(e) => {
                      if (!veVung) return;
                      const p = toaDo(e);
                      try {
                        e.currentTarget.setPointerCapture(e.pointerId);
                      } catch {
                        /* sự kiện giả hoặc con trỏ đã nhả */
                      }
                      setKeo({ x0: p.x, y0: p.y, x: p.x, y: p.y });
                    }}
                    onPointerMove={(e) => {
                      const k = keoRef.current;
                      if (k) {
                        const p = toaDo(e);
                        setKeo({ ...k, x: p.x, y: p.y });
                      }
                    }}
                    onPointerUp={(e) => {
                      const keo = keoRef.current;
                      if (keo) {
                        const p = toaDo(e);
                        keo.x = p.x;
                        keo.y = p.y;
                        const x = Math.min(keo.x0, keo.x);
                        const y = Math.min(keo.y0, keo.y);
                        const w = Math.abs(keo.x - keo.x0);
                        const h = Math.abs(keo.y - keo.y0);
                        if (w > 0.01 && h > 0.01) setVung((l) => [...l, { x, y, w, h, mode: "delogo" as const }].slice(0, 6));
                        setKeo(null);
                        setVeVung(false);
                      }
                    }}
                  >
                    {[...vung, ...(keo ? [{ x: Math.min(keo.x0, keo.x), y: Math.min(keo.y0, keo.y), w: Math.abs(keo.x - keo.x0), h: Math.abs(keo.y - keo.y0), mode: "box" as const }] : [])].map((v, i) => (
                      <div key={i} className={cn("absolute border-2", v.mode === "box" ? "border-err bg-black/70" : "border-warn bg-warn/15")} style={{ left: `${v.x * 100}%`, top: `${v.y * 100}%`, width: `${v.w * 100}%`, height: `${v.h * 100}%` }}>
                        <span className="absolute -top-5 left-0 rounded bg-black/80 px-1 text-[10px] text-white">{i + 1}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div className="grid grid-cols-2 gap-3 border-t border-line p-4">
                <Field label="Bắt đầu (giây)">
                  <div className="flex gap-1.5">
                    <input type="number" min={0} step={0.1} className="o-nhap so" value={batDau} onChange={(e) => setBatDau(Math.max(0, Number(e.target.value)))} />
                    <Button size="md" title="Lấy vị trí đang xem" onClick={() => setBatDau(Math.round((video.current?.currentTime ?? 0) * 10) / 10)}>
                      Lấy
                    </Button>
                  </div>
                </Field>
                <Field label="Kết thúc (giây, trống = hết video)">
                  <div className="flex gap-1.5">
                    <input type="number" min={0} step={0.1} className="o-nhap so" value={ketThuc ?? ""} onChange={(e) => setKetThuc(e.target.value === "" ? null : Number(e.target.value))} />
                    <Button size="md" title="Lấy vị trí đang xem" onClick={() => setKetThuc(Math.round((video.current?.currentTime ?? 0) * 10) / 10)}>
                      Lấy
                    </Button>
                  </div>
                </Field>
                <p className="col-span-2 text-[12px] text-subtle">
                  <Scissors className="mr-1 inline size-3.5" />
                  Đoạn giữ lại: {dongHo(batDau)} → {ketThuc != null ? dongHo(ketThuc) : "hết"} ({dongHo((ketThuc ?? thoiLuong) - batDau)})
                </p>
              </div>
            </Card>
            {vung.length > 0 && (
              <Card>
                <CardHeader title={`Vùng che (${vung.length}/6)`} sub="Áp dụng suốt đoạn video; toạ độ theo khung hình gốc." />
                <ul className="divide-y divide-line">
                  {vung.map((v, i) => (
                    <li key={i} className="flex items-center gap-3 px-4 py-2 text-[12.5px]">
                      <b className="so">{i + 1}</b>
                      <span className="so text-subtle">
                        {Math.round(v.x * 100)}%, {Math.round(v.y * 100)}% · {Math.round(v.w * 100)}×{Math.round(v.h * 100)}%
                      </span>
                      <select className="o-nhap-nho ml-auto" value={v.mode} onChange={(e) => setVung(vung.map((x, j) => (j === i ? { ...x, mode: e.target.value as Vung["mode"] } : x)))}>
                        <option value="delogo">Xoá (nội suy từ viền)</option>
                        <option value="blur">Làm mờ</option>
                        <option value="box">Hộp đen</option>
                      </select>
                      <button type="button" className="text-subtle hover:text-err" onClick={() => setVung(vung.filter((_, j) => j !== i))} aria-label="Xoá vùng">
                        <Trash2 className="size-3.5" />
                      </button>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>

          <div className="space-y-3">
            <Card className="space-y-3 p-4">
              <Field label="Đầu ra">
                <Seg value={dau} onChange={setDau} items={[{ value: "mp4", label: "Video MP4" }, { value: "mp3", label: "Âm thanh MP3" }, { value: "m4a", label: "Âm thanh M4A" }]} />
              </Field>
              {dau === "mp4" && (
                <>
                  <Field label="Khung hình xuất">
                    <select className="o-nhap" value={khung} onChange={(e) => setKhung(e.target.value as typeof khung)}>
                      <option value="original">Giữ nguyên</option>
                      <option value="reels">Dọc 9:16 (Reels / Shorts / TikTok)</option>
                      <option value="youtube">Ngang 16:9</option>
                      <option value="square">Vuông 1:1</option>
                    </select>
                  </Field>
                  {khung !== "original" && (
                    <Field label="Cách lấp khung">
                      <Seg value={fit} onChange={setFit} items={[{ value: "blur", label: "Nền mờ" }, { value: "crop", label: "Cắt cho đầy" }, { value: "pad", label: "Viền đen" }]} />
                    </Field>
                  )}
                  <label className="flex items-center justify-between text-[13px]">
                    Tắt tiếng <Switch checked={tatTieng} onChange={setTatTieng} label="Tắt tiếng" />
                  </label>
                  <label className="flex items-center justify-between text-[13px]">
                    Cắt chính xác từng khung hình (mã hoá lại) <Switch checked={chinhXac} onChange={setChinhXac} label="Cắt chính xác" />
                  </label>
                  <label className="flex items-center justify-between text-[13px]">
                    Chia thành các phần
                    <Switch checked={chiaPhan != null} onChange={(v) => setChiaPhan(v ? 60 : null)} label="Chia phần" />
                  </label>
                  {chiaPhan != null && (
                    <Field label="Mỗi phần dài tối đa (giây, 10–600)">
                      <input type="number" min={10} max={600} className="o-nhap so" value={chiaPhan} onChange={(e) => setChiaPhan(Math.max(10, Math.min(600, Number(e.target.value))))} />
                    </Field>
                  )}
                </>
              )}
            </Card>
            {dau === "mp4" && (
              <Card className="space-y-3 p-4">
                <Field label="Logo">
                  <select className="o-nhap" value={logo} onChange={(e) => setLogo(e.target.value as typeof logo)}>
                    <option value="">Không chèn</option>
                    <option value="da_luu" disabled={!logoDaLuu.data?.exists}>
                      Logo mặc định đã lưu{logoDaLuu.data?.exists ? "" : " (chưa có)"}
                    </option>
                    <option value="file">Tải ảnh logo lên</option>
                  </select>
                </Field>
                {logo === "file" && (
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="text-[12px]"
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      try {
                        const r = await api<{ id: string }>(`/api/edit/upload?name=${encodeURIComponent(f.name)}`, { method: "POST", body: f });
                        setLogoFile({ id: r.id, url: URL.createObjectURL(f) });
                      } catch (er) {
                        toast(er instanceof Error ? er.message : String(er), "err");
                      }
                    }}
                  />
                )}
                {logo && (
                  <div className="grid grid-cols-3 gap-2">
                    <select className="o-nhap-nho" value={logoCfg.position} onChange={(e) => setLogoCfg({ ...logoCfg, position: e.target.value as typeof logoCfg.position })}>
                      {GOC.map((g) => (
                        <option key={g.v} value={g.v}>
                          {g.nhan}
                        </option>
                      ))}
                    </select>
                    <label className="text-[11.5px] text-muted">
                      Cỡ {logoCfg.size}%
                      <input type="range" min={3} max={60} value={logoCfg.size} onChange={(e) => setLogoCfg({ ...logoCfg, size: Number(e.target.value) })} className="w-full accent-[var(--btn)]" />
                    </label>
                    <label className="text-[11.5px] text-muted">
                      Đậm {Math.round(logoCfg.opacity * 100)}%
                      <input type="range" min={0.1} max={1} step={0.05} value={logoCfg.opacity} onChange={(e) => setLogoCfg({ ...logoCfg, opacity: Number(e.target.value) })} className="w-full accent-[var(--btn)]" />
                    </label>
                  </div>
                )}
                <label className="flex items-center justify-between text-[13px]">
                  Chữ watermark <Switch checked={wm.bat} onChange={(v) => setWm({ ...wm, bat: v })} label="Watermark" />
                </label>
                {wm.bat && (
                  <div className="grid grid-cols-2 gap-2">
                    <input className="o-nhap col-span-2" placeholder="Nội dung watermark" maxLength={80} value={wm.text} onChange={(e) => setWm({ ...wm, text: e.target.value })} />
                    <label className="text-[11.5px] text-muted">
                      Cỡ {wm.size}%
                      <input type="range" min={3} max={80} value={wm.size} onChange={(e) => setWm({ ...wm, size: Number(e.target.value) })} className="w-full accent-[var(--btn)]" />
                    </label>
                    <label className="text-[11.5px] text-muted">
                      Đậm {Math.round(wm.opacity * 100)}%
                      <input type="range" min={0.1} max={1} step={0.05} value={wm.opacity} onChange={(e) => setWm({ ...wm, opacity: Number(e.target.value) })} className="w-full accent-[var(--btn)]" />
                    </label>
                    <label className="text-[11.5px] text-muted">
                      Ngang {Math.round(wm.x * 100)}%
                      <input type="range" min={0} max={1} step={0.01} value={wm.x} onChange={(e) => setWm({ ...wm, x: Number(e.target.value) })} className="w-full accent-[var(--btn)]" />
                    </label>
                    <label className="text-[11.5px] text-muted">
                      Dọc {Math.round(wm.y * 100)}%
                      <input type="range" min={0} max={1} step={0.01} value={wm.y} onChange={(e) => setWm({ ...wm, y: Number(e.target.value) })} className="w-full accent-[var(--btn)]" />
                    </label>
                  </div>
                )}
              </Card>
            )}
            <Card className="space-y-3 p-4">
              <Field label="Tên file">
                <input className="o-nhap so" value={ten} onChange={(e) => setTen(slugify(e.target.value) || "video")} />
              </Field>
              {nguon.kind === "library" && (
                <label className="flex items-center justify-between text-[13px]">
                  Lưu bản xuất vào Kho (Thành phẩm: Chỉnh sửa) <Switch checked={luuKho} onChange={setLuuKho} label="Lưu vào Kho" />
                </label>
              )}
              <Button variant="primary" size="md" className="w-full" loading={chay} disabled={!status.data?.enabled} icon={<ArrowDownToLine className="size-4" />} onClick={xuat}>
                Xuất {dau.toUpperCase()}
              </Button>
              {loi && <ErrorBox error={loi} />}
              {tv && (
                <div className="space-y-2">
                  <div className="flex items-center gap-2 text-[12.5px]">
                    <Badge tone={tv.status === "done" ? "ok" : tv.status === "error" ? "err" : "run"} dot pulse={chay}>
                      {tv.status === "done" ? "Xong" : tv.status === "error" ? "Lỗi" : tv.status === "cancelled" ? "Đã huỷ" : `Đang xuất ${Math.round(tv.percent || 0)}%`}
                    </Badge>
                    {chay && (
                      <Button size="xs" variant="ghost" onClick={() => api(`/api/edit/jobs/${enc(tv.id)}`, { method: "DELETE" }).then(() => setTv({ ...tv, status: "cancelled" }))}>
                        Huỷ
                      </Button>
                    )}
                  </div>
                  {chay && <Meter value={(tv.percent || 0) / 100} tone="run" />}
                  {tv.error && <p className="text-[12px] text-err">{tv.error}</p>}
                  {tv.status === "done" && (
                    <a href={`/api/edit/jobs/${enc(tv.id)}/file`} className="inline-flex h-9 items-center gap-2 rounded-lg border border-ok/30 bg-ok/10 px-3 text-[13px] font-medium text-ok">
                      <ArrowDownToLine className="size-4" /> Tải về {tv.name ?? ""}
                      {tv.size ? ` (${dungLuong(tv.size)})` : ""}
                    </a>
                  )}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
      <ChonTuKho open={moKho} onClose={() => setMoKho(false)} onChon={chonKho} />
    </>
  );
}
