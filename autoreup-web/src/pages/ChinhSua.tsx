// Chỉnh sửa video: nguồn là mục Kho (?lib=<mã>), file tải lên (POST /api/edit/upload) hoặc video lồng tiếng / ghép của Chạy thủ công (?tai=&xem=);
// cắt đoạn trên timeline, tắt tiếng, vẽ vùng che trên khung hình (đoạn áp dụng riêng, theo dõi vật thể, tự nhận diện chữ / logo, lưu vùng cho video Kho),
// phụ đề (có sẵn / dịch / nhận dạng giọng / file; mềm, cứng hoặc file riêng), khung xuất 9:16 / 16:9 / 1:1, logo, chữ watermark, chia phần;
// xuất bằng POST /api/edit/jobs rồi theo dõi /api/edit/jobs/{id}.
// Server dựng lệnh ffmpeg bằng danh sách đối số; nguồn chỉ là mã Kho / mã file tải lên, không bao giờ là URL hay đường dẫn tuỳ ý.
import { useEffect, useRef, useState, type PointerEvent as PE } from "react";
import { useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownToLine, Crosshair, Film, FolderOpen, Save, Scissors, Square, Trash2, Upload, Wand2, X } from "lucide-react";
import { ApiError, api, del, enc, get, post } from "@/lib/api";
import { dongHo, dungLuong, slugify } from "@/lib/format";
import { cn } from "@/lib/cn";
import type { MucKho } from "@/api/types";
import { useKho } from "@/api/queries";
import { Badge, Button, Card, CardHeader, Empty, ErrorBox, Field, Meter, PageHeader, Seg, SkeletonRows, Switch } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { SUB_STYLE_MAC_DINH } from "./quy-trinh/kieu";
import { Timeline } from "@/features/chinh-sua/Timeline";
import { PhuDeChinhSua, type PhuDe } from "@/features/chinh-sua/PhuDeChinhSua";
import { khungLuc, theoDoiVatThe, vungGui, type VungSua } from "@/features/chinh-sua/theo-doi";

type Nguon = { kind: "library"; id: string; title: string; split: boolean; trang?: string } | { kind: "upload"; id: string; title: string; url: string };
type Vung = VungSua;
const PD_MOI: PhuDe = { cues: [], lang: "vi", mode: "soft", style: SUB_STYLE_MAC_DINH };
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

/** Chưa có nguồn: các video mới nhất của Kho (gốc hoặc thành phẩm) để bấm là mở luôn, thay cho một khung trống. */
function ChonNhanh({ onChon, onMoKho }: { onChon: (m: MucKho) => void; onMoKho: () => void }) {
  const [tab, setTab] = useState<"source" | "product">("source");
  const kho = useKho({ tab, limit: 12 });
  const ds = (kho.data?.items ?? []).filter((m) => !m.missing);
  return (
    <Card>
      <CardHeader
        icon={<Film className="size-4" />}
        title="Chọn nhanh từ Kho"
        goiY="Video mới vào Kho gần đây: bấm để mở trong trình chỉnh sửa. Hoặc tải file lên ở góc trên."
        actions={
          <div className="flex items-center gap-2">
            <Seg value={tab} onChange={setTab} items={[{ value: "source", label: "Video gốc" }, { value: "product", label: "Thành phẩm" }]} />
            <Button size="sm" icon={<FolderOpen className="size-3.5" />} onClick={onMoKho}>
              Tìm trong Kho
            </Button>
          </div>
        }
      />
      {kho.isPending ? (
        <SkeletonRows n={3} />
      ) : kho.isError && !kho.data ? (
        <div className="p-4">
          <ErrorBox error={kho.error} onRetry={() => kho.refetch()} />
        </div>
      ) : !ds.length ? (
        <Empty icon={<Film className="size-8" />} title={tab === "source" ? "Kho chưa có video gốc nào còn file" : "Kho chưa có thành phẩm nào còn file"} />
      ) : (
        <ul className="grid grid-cols-3 gap-3 p-4 xl:grid-cols-4 2xl:grid-cols-6">
          {ds.map((m) => (
            <li key={m.id}>
              <button type="button" onClick={() => onChon(m)} className="group block w-full overflow-hidden rounded-lg border border-line bg-surface-2/40 text-left transition-colors hover:border-accent/60">
                <div className="relative aspect-video bg-black">
                  {m.has_thumb && <img src={`/api/library/${enc(m.id)}/thumb`} alt="" loading="lazy" className="size-full object-contain" />}
                  {m.duration ? <span className="so absolute right-1 bottom-1 rounded bg-bg/85 px-1 text-[11px] text-fg">{dongHo(m.duration)}</span> : null}
                  <span className="absolute inset-0 flex items-center justify-center bg-bg/55 opacity-0 transition-opacity group-hover:opacity-100">
                    <span className="inline-flex items-center gap-1.5 rounded-md bg-btn px-2.5 py-1 text-[12px] font-medium text-white">
                      <Scissors className="size-3.5" /> Mở để chỉnh sửa
                    </span>
                  </span>
                </div>
                <div className="px-2.5 py-2">
                  <div className="line-clamp-2 text-[12.5px] leading-[18px] font-medium text-fg">{m.title}</div>
                  <div className="mt-1 truncate text-[11.5px] text-subtle">
                    {m.product ?? `${m.platform} · ${m.channel}`} · {dungLuong(m.size)}
                  </div>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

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
  const confirm = useConfirm();
  const qc = useQueryClient();
  const [sp, setSp] = useSearchParams();
  const [tg, setTg] = useState(0);
  const [pd, setPd] = useState<PhuDe>(PD_MOI);
  const [dangTheo, setDangTheo] = useState<{ idx: number; jobId?: string; chu: string; pct: number | null } | null>(null);
  const [ghiChuVung, setGhiChuVung] = useState("");
  const [dangDo, setDangDo] = useState(false);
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
    setPd(PD_MOI);
    setTg(0);
    setGhiChuVung("");
  };
  const chonKho = (m: MucKho) => {
    datLai();
    setNguon({ kind: "library", id: m.id, title: m.title, split: m.split, trang: (m.url || "").startsWith("http") ? m.url : undefined });
    // vùng che theo vật thể đã lưu cho video này (GET /api/library/{id}/track-regions)
    get<{ regions: Vung[] }>(`/api/library/${enc(m.id)}/track-regions`)
      .then((d) => {
        const ds = (d.regions ?? []).filter((r) => r.track?.length);
        if (ds.length) {
          setVung(ds.slice(0, 6));
          setGhiChuVung(`Đã nạp ${ds.length} vùng che theo vật thể đã lưu cho video này.`);
        }
      })
      .catch(() => {});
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

  const nguonVideo = () => (nguon ? { kind: nguon.kind, ref: nguon.id } : null);
  // Tự nhận diện vùng chữ / logo từ khung hình mẫu (POST /api/edit/detect-regions): chỉ là gợi ý, người dùng chỉnh lại
  const tuNhanDien = async () => {
    const v = nguonVideo();
    if (!v) return;
    setDangDo(true);
    try {
      const d = await post<{ regions: { x: number; y: number; w: number; h: number; mode: Vung["mode"]; label?: string }[] }>("/api/edit/detect-regions", { video: v });
      const them = (d.regions ?? []).slice(0, 6 - vung.length).map((r): Vung => ({ x: r.x, y: r.y, w: r.w, h: r.h, mode: r.mode, label: r.label, start: 0, end: null }));
      setVung((l) => [...l, ...them]);
      setGhiChuVung(them.length ? `Đã thêm ${them.length} vùng đoán được (chữ / logo). Kiểm tra và chỉnh lại nếu lệch.` : "Không thấy vùng chữ / logo nào rõ ràng.");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setDangDo(false);
  };
  const batTheoDoi = async (i: number) => {
    const v = nguonVideo();
    const r = vung[i];
    if (!v || !r) return;
    if (thoiLuong && tg >= thoiLuong - 0.4) return toast("Đang ở cuối video, không còn gì để theo dõi. Tua về lúc vật thể xuất hiện rồi bấm lại.", "info");
    video.current?.pause();
    setDangTheo({ idx: i, chu: "Đang bắt đầu theo dõi...", pct: null });
    try {
      const kq = await theoDoiVatThe(
        v,
        r,
        tg,
        (chu, pct) => setDangTheo((x) => (x ? { ...x, chu, pct } : x)),
        (jobId) => setDangTheo((x) => (x ? { ...x, jobId } : x)),
      );
      setVung((l) => l.map((x, j) => (j === i ? kq.vung : x)));
      setGhiChuVung(kq.ghiChu);
      if (video.current) video.current.currentTime = kq.vung.start;
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setDangTheo(null);
  };
  const huyTheoDoi = () => {
    const id = dangTheo?.jobId;
    if (id) del(`/api/edit/jobs/${enc(id)}`).catch(() => {});
  };
  // Lưu vùng theo vật thể cho video Kho (PUT /api/library/{id}/track-regions): lần sau mở lại tự nạp
  const luuVungTheoDoi = async () => {
    if (nguon?.kind !== "library") return;
    const ds = vung.filter((v) => v.track?.length);
    if (!(await confirm({ title: "Lưu vùng theo vật thể?", body: `Lưu ${ds.length} vùng che theo vật thể cho video này; lần sau mở video trong Chỉnh sửa sẽ tự nạp. Vùng đã lưu trước đó bị thay.`, confirm: "Lưu" }))) return;
    try {
      const d = await api<{ count?: number }>(`/api/library/${enc(nguon.id)}/track-regions`, { method: "PUT", json: { regions: vungGui(ds) } });
      setGhiChuVung(`Đã lưu ${d.count ?? ds.length} vùng cho video này.`);
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
  };

  const xuat = async () => {
    if (!nguon) return;
    setLoi(null);
    try {
      let logoBody = null;
      if (logo === "da_luu") {
        const r = await post<{ id: string }>("/api/edit/logo/use");
        logoBody = { source: { kind: "upload", ref: r.id }, ...logoCfg };
      } else if (logo === "file" && logoFile) logoBody = { source: { kind: "upload", ref: logoFile.id }, ...logoCfg };
      if (chiaPhan && dau === "mp4" && pd.cues.length && pd.mode !== "burn") throw new Error("Chia thành nhiều phần chỉ dùng với phụ đề cứng (in lên hình) hoặc không phụ đề. Đổi cách dùng phụ đề hoặc bỏ chia phần.");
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
        regions: dau === "mp4" ? vungGui(vung) : [],
        subtitles: pd.cues.length ? { mode: pd.mode, lang: pd.lang, facebook_name: false, cues: pd.cues, ...(pd.mode === "burn" ? { style: pd.style } : {}) } : null,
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
        goiY="Cắt đoạn, che chữ / logo gốc, đổi khung hình cho Reels / Shorts, chèn logo và watermark, xuất ra file hoặc lưu thành phẩm vào Kho."
        actions={
          <>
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
        <ChonNhanh onChon={chonKho} onMoKho={() => setMoKho(true)} />
      ) : (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(340px,1fr)]">
          <div className="space-y-3">
            <Card className="overflow-hidden">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5 border-b border-line px-4 py-2.5">
                <span className="min-w-0 flex-1 truncate text-[13px] font-medium max-sm:basis-full" title={nguon.title}>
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
                  onTimeUpdate={(e) => setTg(e.currentTarget.currentTime)}
                  onSeeked={(e) => setTg(e.currentTarget.currentTime)}
                  onLoadedMetadata={(e) => {
                    const v = e.currentTarget;
                    setThoiLuong(v.duration || 0);
                    if (v.videoWidth) setKt({ w: v.videoWidth, h: v.videoHeight });
                    else if (nguon.kind === "library" && !v.src.includes("web=1")) v.src = `${srcVideo}?web=1`; // HEVC/AV1: xin bản xem thử H.264
                  }}
                />
                {khungVe && (
                  <div
                    className={cn("absolute", veVung ? "cursor-crosshair touch-none" /* kéo bằng ngón tay là vẽ, không cuộn trang */ : "pointer-events-none")}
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
                        if (w > 0.01 && h > 0.01) setVung((l) => [...l, { x, y, w, h, mode: "delogo" as const, start: 0, end: null }].slice(0, 6));
                        setKeo(null);
                        setVeVung(false);
                      }
                    }}
                  >
                    {[...vung, ...(keo ? [{ x: Math.min(keo.x0, keo.x), y: Math.min(keo.y0, keo.y), w: Math.abs(keo.x - keo.x0), h: Math.abs(keo.y - keo.y0), mode: "box" as const, start: 0, end: null }] : [])].map((v, i) => {
                      const k = khungLuc(v, tg);
                      const r = k ?? v;
                      return (
                        <div
                          key={i}
                          className={cn("absolute border-2", !k ? "border-dashed border-subtle/60" : v.track?.length ? "border-ok bg-ok/15" : v.mode === "box" ? "border-err bg-black/70" : "border-warn bg-warn/15")}
                          style={{ left: `${r.x * 100}%`, top: `${r.y * 100}%`, width: `${r.w * 100}%`, height: `${r.h * 100}%` }}
                          title={!k ? "Vùng này không có tác dụng ở thời điểm đang xem" : undefined}
                        >
                          <span className="absolute -top-5 left-0 rounded bg-black/80 px-1 text-[10px] text-white">{i + 1}</span>
                        </div>
                      );
                    })}
                    {pd.cues.length > 0 && dau === "mp4" && (() => {
                      const c = pd.cues.find((x) => tg >= x[0] && tg < x[0] + x[1]);
                      if (!c) return null;
                      const ss = pd.style;
                      const cao = (khungVe?.h ?? 360) * (pd.mode === "burn" ? ss.size : 5.5) / 100;
                      return (
                        <div
                          className={cn("pointer-events-none absolute inset-x-[6%] text-center leading-tight", ss.position === "top" ? "top-[6%]" : ss.position === "middle" ? "top-1/2 -translate-y-1/2" : "bottom-[6%]")}
                          style={{ fontSize: cao, fontWeight: pd.mode === "burn" && !ss.bold ? 400 : 700, color: pd.mode === "burn" ? ss.color : "#fff", textShadow: `0 0 3px ${pd.mode === "burn" ? ss.outline_color : "#000"}` }}
                        >
                          <span className={pd.mode === "burn" && ss.box ? "bg-black/60 px-1" : undefined}>{c[2]}</span>
                        </div>
                      );
                    })()}
                  </div>
                )}
              </div>
              <div className="border-t border-line">
                <Timeline
                  thoiLuong={thoiLuong}
                  tg={tg}
                  batDau={batDau}
                  ketThuc={ketThuc}
                  cues={pd.cues}
                  vung={vung}
                  onTua={(t) => {
                    if (video.current) video.current.currentTime = t;
                    setTg(t);
                  }}
                  onCat={(bd, k) => {
                    setBatDau(Math.max(0, bd));
                    setKetThuc(k);
                  }}
                />
              </div>
              <div className="grid grid-cols-1 gap-3 border-t border-line p-4 sm:grid-cols-2">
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
                <p className="col-span-full text-[12px] text-subtle">
                  <Scissors className="mr-1 inline size-3.5" />
                  Đoạn giữ lại: {dongHo(batDau)} → {ketThuc != null ? dongHo(ketThuc) : "hết"} ({dongHo((ketThuc ?? thoiLuong) - batDau)})
                </p>
              </div>
            </Card>
            {dau === "mp4" && (
              <Card>
                <CardHeader
                  title={`Vùng che (${vung.length}/6)`}
                  goiY="Mỗi vùng có đoạn áp dụng riêng; bấm Theo dõi để khung che bám theo vật thể chuyển động (bắt đầu từ vị trí đang xem)."
                  actions={
                    <div className="flex gap-1.5">
                      <Button size="xs" icon={<Wand2 className="size-3.5" />} loading={dangDo} disabled={vung.length >= 6} onClick={tuNhanDien} title="Đoán vùng chữ / logo từ khung hình mẫu; chỉ là gợi ý, kéo chỉnh lại sau">
                        Tự nhận diện
                      </Button>
                      {nguon.kind === "library" && vung.some((v) => v.track?.length) && (
                        <Button size="xs" icon={<Save className="size-3.5" />} onClick={luuVungTheoDoi} title="Lưu các vùng theo vật thể cho video này: lần sau mở lại tự nạp">
                          Lưu vùng theo vật thể
                        </Button>
                      )}
                    </div>
                  }
                />
                {!vung.length ? (
                  <p className="px-4 py-3 text-[12.5px] text-subtle">Chưa có vùng nào. Bấm "Vẽ vùng che" trên khung video rồi kéo, hoặc "Tự nhận diện".</p>
                ) : (
                  <ul className="divide-y divide-line">
                    {vung.map((v, i) => {
                      const theo = dangTheo?.idx === i;
                      const doi = (p: Partial<Vung>) => setVung(vung.map((x, j) => (j === i ? { ...x, ...p } : x)));
                      return (
                        <li key={i} className="space-y-1.5 px-4 py-2.5 text-[12.5px]">
                          <div className="flex flex-wrap items-center gap-2">
                            <b className="so">{i + 1}</b>
                            {v.track?.length ? (
                              <Badge tone="ok">theo vật thể · {v.track.length} điểm</Badge>
                            ) : (
                              <span className="so text-subtle">
                                {Math.round(v.x * 100)}%, {Math.round(v.y * 100)}% · {Math.round(v.w * 100)}×{Math.round(v.h * 100)}%
                              </span>
                            )}
                            {v.label && <span className="text-subtle">{v.label}</span>}
                            <select className="o-nhap-nho ml-auto" value={v.mode} onChange={(e) => doi({ mode: e.target.value as Vung["mode"] })}>
                              <option value="delogo">Xoá (nội suy từ viền)</option>
                              <option value="blur">Làm mờ</option>
                              <option value="box">Hộp đen</option>
                            </select>
                            <button type="button" className="text-subtle hover:text-err" onClick={() => setVung(vung.filter((_, j) => j !== i))} aria-label="Xoá vùng">
                              <Trash2 className="size-3.5" />
                            </button>
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5 text-muted">
                            Từ
                            <input type="number" min={0} step={0.1} className="o-nhap-nho so h-7 w-20" value={v.start} disabled={!!v.track?.length} onChange={(e) => doi({ start: Math.max(0, Number(e.target.value)) })} aria-label={`Vùng ${i + 1}: bắt đầu`} />
                            <Button size="xs" variant="ghost" disabled={!!v.track?.length} onClick={() => doi({ start: Math.round(tg * 10) / 10 })} title="Lấy vị trí đang xem">
                              Lấy
                            </Button>
                            đến
                            <input type="number" min={0} step={0.1} className="o-nhap-nho so h-7 w-20" value={v.end ?? ""} placeholder="hết" disabled={!!v.track?.length} onChange={(e) => doi({ end: e.target.value === "" ? null : Number(e.target.value) })} aria-label={`Vùng ${i + 1}: kết thúc`} />
                            <Button size="xs" variant="ghost" disabled={!!v.track?.length} onClick={() => doi({ end: Math.round(tg * 10) / 10 })} title="Lấy vị trí đang xem">
                              Lấy
                            </Button>
                            <span className="ml-auto" />
                            {theo ? (
                              <Button size="xs" variant="danger" icon={<X className="size-3" />} onClick={huyTheoDoi}>
                                Huỷ theo dõi
                              </Button>
                            ) : v.track?.length ? (
                              <Button size="xs" variant="ghost" onClick={() => doi({ track: undefined, trackInfo: undefined })} title="Bỏ dấu vết, vùng trở lại đứng yên ở khung ban đầu">
                                Bỏ theo dõi
                              </Button>
                            ) : (
                              <Button size="xs" icon={<Crosshair className="size-3" />} disabled={!!dangTheo} onClick={() => batTheoDoi(i)} title="Bám theo vật thể trong khung này, bắt đầu từ vị trí đang xem">
                                Theo dõi vật thể
                              </Button>
                            )}
                          </div>
                          {theo && (
                            <div className="space-y-1">
                              <p className="text-run">{dangTheo?.chu}</p>
                              {dangTheo?.pct != null && <Meter value={dangTheo.pct / 100} tone="run" />}
                            </div>
                          )}
                          {v.trackInfo?.weak && <p className="text-warn">Dấu vết yếu: kiểm tra kỹ đoạn cuối, chỗ lệch thì bỏ theo dõi và khoanh lại.</p>}
                        </li>
                      );
                    })}
                  </ul>
                )}
                {ghiChuVung && <p className="border-t border-line px-4 py-2 text-[12px] text-muted">{ghiChuVung}</p>}
              </Card>
            )}
          </div>

          <div className="space-y-3">
            {dau === "mp4" && (
              <Card className="p-4">
                <PhuDeChinhSua
                  pd={pd}
                  setPd={setPd}
                  video={nguon.kind === "library" ? (nguon.split ? { audio: { kind: "library", ref: nguon.id, track: "audio" } } : { video: { kind: "library", ref: nguon.id } }) : { video: { kind: "upload", ref: nguon.id } }}
                  trang={nguon.kind === "library" ? nguon.trang : undefined}
                  xem={srcVideo}
                  ten={nguon.title}
                />
              </Card>
            )}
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
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                    <select className="o-nhap-nho max-sm:col-span-full" value={logoCfg.position} onChange={(e) => setLogoCfg({ ...logoCfg, position: e.target.value as typeof logoCfg.position })}>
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
