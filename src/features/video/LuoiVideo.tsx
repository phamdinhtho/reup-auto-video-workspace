// Lưới video (Khám phá, Kênh đã lưu) + khung chi tiết một video. Ảnh bìa lấy thẳng từ CDN nền tảng (referrerPolicy no-referrer).
import { useState } from "react";
import { useNavigate } from "react-router";
import { Check, Copy, Download, ExternalLink, Eye, Film, Loader2, Play, Star } from "lucide-react";
import { post } from "@/lib/api";
import { saoChep } from "@/lib/clipboard";
import { legacy } from "@/lib/env";
import { dongHo, ngayGio, so } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge, Button, Card } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useToast } from "@/components/ui/feedback";
import { linkNhung, type VideoThe } from "./kho-luu";

export interface LuoiProps {
  items: VideoThe[];
  nenTang: string;
  trongKho: Record<string, string>;
  dangLuu: Record<string, { pct: number | null; loi?: string }>;
  onLuu: (v: VideoThe) => void;
  /** chọn nhiều (Kênh đã lưu) */
  chon?: Set<string>;
  onChon?: (url: string, on: boolean) => void;
  tieuDeDich?: Record<string, string>;
}

function NutKho({ v, trongKho, dangLuu, onLuu }: { v: VideoThe; trongKho: Record<string, string>; dangLuu: LuoiProps["dangLuu"]; onLuu: (v: VideoThe) => void }) {
  const id = trongKho[v.url];
  const d = dangLuu[v.url];
  if (id)
    return (
      <a href={legacy(`library.html?open=${id}`)} target="_blank" rel="noreferrer" className="inline-flex h-7 items-center gap-1 rounded-md border border-ok/30 bg-ok/10 px-2 text-[12px] font-medium text-ok">
        <Check className="size-3.5" /> Trong Kho
      </a>
    );
  if (d && !d.loi)
    return (
      <span className="inline-flex h-7 items-center gap-1 rounded-md border border-run/30 bg-run/10 px-2 text-[12px] text-run">
        <Loader2 className="size-3.5 animate-spin" /> {d.pct != null ? `Đang lưu ${d.pct}%` : "Đang gửi..."}
      </span>
    );
  return (
    <Button size="xs" variant={d?.loi ? "danger" : "secondary"} icon={<Download className="size-3.5" />} onClick={() => onLuu(v)} title={d?.loi}>
      {d?.loi ? "Lỗi · thử lại" : "Lưu vào kho"}
    </Button>
  );
}

export function LuoiVideo(p: LuoiProps & { onMo: (v: VideoThe) => void }) {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5">
      {p.items.map((v) => {
        const daChon = p.chon?.has(v.url);
        return (
          <Card as="article" key={v.url} className={cn("group relative flex flex-col overflow-hidden transition-colors hover:border-line-strong", daChon && "border-accent/60 ring-1 ring-accent/30")}>
            <button type="button" onClick={() => p.onMo(v)} className="relative block aspect-video bg-[#0a0a0b]">
              {v.thumbnail ? (
                <img src={v.thumbnail} alt="" loading="lazy" referrerPolicy="no-referrer" className="size-full object-cover" onError={(e) => (e.currentTarget.style.visibility = "hidden")} />
              ) : (
                <Film className="m-auto size-7 text-subtle" />
              )}
              {v.duration ? <span className="so absolute right-1.5 bottom-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[11px] font-medium text-white">{dongHo(v.duration)}</span> : null}
              {p.trongKho[v.url] && <span className="absolute top-1.5 left-1.5 rounded bg-ok px-1.5 py-0.5 text-[10.5px] font-semibold text-white">Trong Kho</span>}
            </button>
            {p.onChon && (
              <label className="absolute top-1.5 right-1.5 flex size-6 items-center justify-center rounded-md bg-black/60" title="Chọn để lưu hàng loạt">
                <input
                  type="checkbox"
                  className="accent-[var(--btn)]"
                  checked={!!daChon}
                  disabled={!!p.trongKho[v.url]}
                  onChange={(e) => p.onChon!(v.url, e.target.checked)}
                  aria-label={`Chọn ${v.title}`}
                />
              </label>
            )}
            <div className="flex flex-1 flex-col gap-1 p-3">
              <button type="button" onClick={() => p.onMo(v)} className="line-clamp-2 text-left text-[12.5px] leading-[18px] font-medium text-fg hover:text-accent-fg" title={v.title}>
                {p.tieuDeDich?.[v.url] ?? v.title}
              </button>
              <div className="flex flex-wrap gap-x-2 text-[11.5px] text-subtle">
                {v.channel && <span className="truncate">{v.channel}</span>}
                {v.view_count != null && <span>{so(v.view_count)} lượt xem</span>}
                {v.extra && <span className="truncate">{v.extra}</span>}
                {v.published ? <span>{ngayGio(v.published).slice(6)}</span> : null}
              </div>
              <div className="mt-auto pt-1.5">
                <NutKho v={v} trongKho={p.trongKho} dangLuu={p.dangLuu} onLuu={p.onLuu} />
              </div>
            </div>
          </Card>
        );
      })}
    </div>
  );
}

/** Khung chi tiết một video: trình phát nhúng, thông tin, Lấy thông tin & tải, lưu kênh, lưu vào Kho. */
export function ChiTietVideo({ v, nenTang, onClose, ...k }: { v: VideoThe | null; nenTang: string; onClose: () => void } & Pick<LuoiProps, "trongKho" | "dangLuu" | "onLuu">) {
  const nav = useNavigate();
  const toast = useToast();
  const [phat, setPhat] = useState(false);
  const nhung = v ? linkNhung(nenTang, v) : null;
  const [luuKenh, setLuuKenh] = useState<"" | "dang" | "xong">("");
  return (
    <Dialog
      open={!!v}
      onClose={() => {
        setPhat(false);
        setLuuKenh("");
        onClose();
      }}
      size="lg"
      title={v?.title ?? ""}
      sub={v ? [v.channel, v.view_count != null ? `${so(v.view_count)} lượt xem` : "", v.duration ? dongHo(v.duration) : ""].filter(Boolean).join(" · ") : ""}
    >
      {v && (
        <div className="space-y-4">
          <div className="relative aspect-video overflow-hidden rounded-lg bg-black">
            {phat && nhung ? (
              <iframe
                src={nhung}
                title="Trình phát video"
                className="size-full"
                allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
                sandbox="allow-scripts allow-same-origin allow-presentation allow-popups"
                referrerPolicy="strict-origin-when-cross-origin"
              />
            ) : (
              <>
                {v.thumbnail && <img src={v.thumbnail} alt="" referrerPolicy="no-referrer" className="size-full object-contain" />}
                {nhung && (
                  <button type="button" onClick={() => setPhat(true)} className="absolute inset-0 m-auto flex size-16 items-center justify-center rounded-full bg-black/60 text-white hover:bg-btn" aria-label="Phát">
                    <Play className="size-7" />
                  </button>
                )}
              </>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" size="md" icon={<Eye className="size-3.5" />} onClick={() => nav(`/tai-video?url=${encodeURIComponent(v.url)}`)}>
              Lấy thông tin & tải
            </Button>
            <NutKho v={v} trongKho={k.trongKho} dangLuu={k.dangLuu} onLuu={k.onLuu} />
            <a href={v.url} target="_blank" rel="noreferrer" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[13px] font-medium hover:border-line-strong">
              <ExternalLink className="size-3.5" /> Mở trên nền tảng
            </a>
            <Button size="md" icon={<Copy className="size-3.5" />} onClick={async () => toast((await saoChep(v.url)) ? "Đã sao chép link" : "Trình duyệt chặn sao chép", "ok")}>
              Sao chép link
            </Button>
            {v.channel_url && (
              <Button
                size="md"
                icon={<Star className={cn("size-3.5", luuKenh === "xong" && "fill-current text-accent")} />}
                loading={luuKenh === "dang"}
                disabled={luuKenh === "xong"}
                onClick={async () => {
                  setLuuKenh("dang");
                  try {
                    await post("/api/profiles", { url: v.channel_url, name: v.channel ?? undefined });
                    setLuuKenh("xong");
                    toast(`Đã lưu kênh ${v.channel ?? ""}`, "ok");
                  } catch (e) {
                    setLuuKenh("");
                    toast(e instanceof Error ? e.message : String(e), "err");
                  }
                }}
              >
                {luuKenh === "xong" ? "Đã lưu kênh" : "Lưu kênh"}
              </Button>
            )}
          </div>
          {v.published ? <p className="text-[12px] text-subtle">Đăng lúc {ngayGio(v.published)}</p> : null}
          <p className="break-all text-[12px] text-subtle">{v.url}</p>
          {k.dangLuu[v.url]?.loi && <Badge tone="err">{k.dangLuu[v.url].loi}</Badge>}
        </div>
      )}
    </Dialog>
  );
}
