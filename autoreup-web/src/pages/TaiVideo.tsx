// Tải video: dán link → POST /api/analyze → tải qua server (proxy_url, đặt đúng tên file) hoặc link CDN; video tách hình/tiếng thì tải hai file.
// Lưu vào Kho: server tự phân tích và tải, hoặc dán link tải xuống (mp4) để server tải đúng file đó. `?url=` tự lấy thông tin.
// Tab "Từ máy tính": tải file video của máy lên Kho (features/kho/TaiLenKho.tsx).
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { AlertTriangle, ArrowDownToLine, Check, Clock, Copy, ExternalLink, Film, HardDriveUpload, Languages, Link2, Search, Star, Trash2 } from "lucide-react";
import { ApiError, post } from "@/lib/api";
import { docLuu, ghiLuu, saoChep } from "@/lib/clipboard";
import { dongHo, slugify, tuongDoi } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge, Button, Card, CardHeader, ErrorBox, PageHeader, Seg, Skeleton, Tag } from "@/components/ui/core";
import { useToast } from "@/components/ui/feedback";
import { khoaNenTang, luuVaoKho, SNAPWC, timTrongKho } from "@/features/video/kho-luu";
import { LuuGanDay } from "@/features/kho/LuuGanDay";
import { TaiLenKho } from "@/features/kho/TaiLenKho";

interface Luong {
  url: string;
  proxy_url: string | null;
  ext: string;
  height?: number;
}
interface PhanTich {
  platform: string;
  title: string;
  thumbnail: string | null;
  duration: number | null;
  max_height: number | null;
  download_height: number | null;
  max_fps: number | null;
  download_fps: number | null;
  fps_limit: number | null;
  fps_over: boolean;
  capped: boolean;
  ext: string;
  direct_url: string | null;
  proxy_url: string | null;
  channel?: string | null;
  channel_url?: string | null;
  description?: string;
  split?: { video: Luong; audio: Luong } | null;
  audio_tracks?: { lang: string; ext: string; abr?: number; default?: boolean; url: string; proxy_url: string | null }[];
}
interface LichSu {
  url: string;
  title: string;
  platform: string;
  at: number;
}

const NEN_TANG: [RegExp, string][] = [
  [/(^|\.)(youtube\.com|youtu\.be)$/i, "YouTube"],
  [/(^|\.)tiktok\.com$/i, "TikTok"],
  [/(^|\.)(facebook\.com|fb\.watch|fb\.com)$/i, "Facebook"],
  [/(^|\.)(douyin\.com|iesdouyin\.com)$/i, "Douyin"],
  [/(^|\.)(bilibili\.com|b23\.tv)$/i, "Bilibili"],
  [/(^|\.)(kuaishou\.com|kwai\.com)$/i, "Kuaishou"],
];
/** Chỉ để gợi ý giao diện; server mới quyết định (nhan_dien_nen_tang). */
function doanNenTang(url: string): string | null {
  try {
    const h = new URL(url).hostname;
    return NEN_TANG.find(([r]) => r.test(h))?.[1] ?? null;
  } catch {
    return null;
  }
}
const chatLuong = (h: number | null, fps: number | null) => (h ? `${h}p${fps && fps > 30 ? fps : ""}` : "");
const K_LS = "video-tool-history";

export function TaiVideo() {
  const [sp, setSp] = useSearchParams();
  const toast = useToast();
  const [nguon, setNguon] = useState<"link" | "may">("link");
  const [url, setUrl] = useState(sp.get("url") ?? "");
  const [dangTai, setDangTai] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [d, setD] = useState<PhanTich | null>(null);
  const [linkGoc, setLinkGoc] = useState("");
  const [ten, setTen] = useState("video");
  const [dichTen, setDichTen] = useState(false);
  const [khoId, setKhoId] = useState<string | null>(null);
  const [luu, setLuu] = useState<{ pct: number | null; loi?: string; dang: boolean }>({ pct: null, dang: false });
  const [linkTai, setLinkTai] = useState("");
  const [kenh, setKenh] = useState<"" | "dang" | "xong">("");
  const [lichSu, setLichSu] = useState<LichSu[]>(() => docLuu(K_LS, []));
  const lan = useRef(0);

  const layThongTin = async (u = url) => {
    const link = u.trim();
    setLoi(null);
    if (!link) return;
    const nt = doanNenTang(link);
    if (!nt) return setLoi("Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili.");
    if (nt === "Kuaishou") return setLoi("Kuaishou (快手) sắp được hỗ trợ, hiện chưa lấy được thông tin link này.");
    const seq = ++lan.current;
    setDangTai(true);
    setD(null);
    setKhoId(null);
    setLuu({ pct: null, dang: false });
    setLinkTai("");
    setKenh("");
    try {
      const r = await post<PhanTich>("/api/analyze", { url: link });
      if (seq !== lan.current) return;
      setD(r);
      setLinkGoc(link);
      setTen(slugify(r.title) || "video");
      setDichTen(false);
      const ls = [{ url: link, title: r.title || "", platform: r.platform, at: Date.now() }, ...lichSu.filter((x) => x.url !== link)].slice(0, 8);
      setLichSu(ls);
      ghiLuu(K_LS, ls);
      timTrongKho([link]).then((f) => seq === lan.current && f[link] && setKhoId(f[link]));
      if (/[぀-ヿ㐀-鿿가-힯Ѐ-ӿ]/.test(r.title || "")) dichTenFile(r.title, seq);
    } catch (e) {
      if (seq === lan.current) setLoi(e instanceof ApiError ? e.message : String(e));
    } finally {
      if (seq === lan.current) setDangTai(false);
    }
  };

  useEffect(() => {
    const u = sp.get("url");
    if (u) {
      setUrl(u);
      layThongTin(u);
      setSp({}, { replace: true });
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  /** Dịch tiêu đề sang tiếng Việt bằng AI rồi đặt tên file (tiêu đề chữ Hán/Nhật/Hàn/Nga thì tự gọi, như bản cũ). */
  const dichTenFile = async (tieuDe: string, seq?: number) => {
    setDichTen(true);
    try {
      const r = await post<{ translations: { text: string; error?: boolean }[] }>("/api/translate", { texts: [tieuDe], target: "vi" });
      const t = r.translations?.[0];
      if (seq != null && seq !== lan.current) return;
      if (t && !t.error && t.text) setTen(slugify(t.text) || "video");
      else toast("AI dịch chưa dùng được, giữ tên theo tiêu đề gốc", "warn");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setDichTen(false);
  };

  const voiTen = (proxy: string | null, hauTo = "") => (proxy ? `${proxy}&name=${encodeURIComponent(ten + hauTo)}` : null);
  const tach = d && !d.direct_url ? d.split : null;
  const ghiChu: string[] = [];
  if (d?.fps_over) ghiChu.push(`Không có bản nào từ ${d.fps_limit} fps trở xuống nên lấy bản ${d.download_fps} fps.`);
  if (d?.capped) ghiChu.push("Video gốc cao hơn 1080p, đã giới hạn tối đa 1080p.");
  if (d?.max_height && d.download_height && d.download_height < Math.min(d.max_height, 1080))
    ghiChu.push(`Chỉ có bản ${d.download_height}p gộp sẵn hình và tiếng; bản cao hơn tách riêng nên tải thành hai file.`);
  const snap = d ? SNAPWC[khoaNenTang(d.platform)] : undefined;

  const luuKho = async (them?: { download_url: string }) => {
    if (!d) return;
    setLuu({ pct: null, dang: true });
    try {
      const item = await luuVaoKho(
        linkGoc,
        (st) => setLuu({ pct: st.status === "downloading" ? Math.round(st.percent || 0) : null, dang: true }),
        them ? { ...them, title: d.title, channel: d.channel ?? "", channel_url: d.channel_url ?? "", description: d.description ?? "", duration: d.duration ?? undefined } : undefined,
      );
      setLuu({ pct: null, dang: false });
      setKhoId(item?.id ?? "x");
      toast("Đã lưu vào Kho", "ok");
    } catch (e) {
      setLuu({ pct: null, dang: false, loi: e instanceof Error ? e.message : String(e) });
    }
  };

  return (
    <>
      <PageHeader
        title="Tải video"
        goiY="Dán link video YouTube, TikTok, Facebook, Douyin hoặc Bilibili để xem thông tin, tải về máy (tối đa 1080p) hoặc lưu vào Kho để dây chuyền xử lý. Video có sẵn trong máy thì chọn «Từ máy tính» để đưa thẳng vào Kho."
      />
      <Card className="mb-5 p-4">
        <Seg
          className="mb-4"
          size="md"
          value={nguon}
          onChange={setNguon}
          items={[
            { value: "link", label: <><Link2 className="size-3.5" /> Bằng link</> },
            { value: "may", label: <><HardDriveUpload className="size-3.5" /> Từ máy tính</> },
          ]}
        />
        {nguon === "may" && <TaiLenKho />}
        <form
          className={cn("flex gap-2", nguon === "may" && "hidden")}
          onSubmit={(e) => {
            e.preventDefault();
            layThongTin();
          }}
        >
          <label className="relative flex-1">
            <Link2 className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" />
            <input className="o-nhap h-11 pl-9 text-[14px]" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.youtube.com/watch?v=..." autoFocus />
          </label>
          <Button type="submit" variant="primary" size="md" className="h-11 px-5" loading={dangTai} icon={<Search className="size-4" />}>
            Lấy thông tin
          </Button>
        </form>
        {nguon === "link" && url && doanNenTang(url) && <p className="mt-2 text-[12px] text-subtle">Nền tảng: {doanNenTang(url)}</p>}
      </Card>

      {nguon === "link" && loi && <ErrorBox error={loi} className="mb-5" />}
      {nguon === "link" && dangTai && (
        <Card className="grid grid-cols-1 gap-5 p-5 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
          <Skeleton className="aspect-video" />
          <div className="space-y-3">
            <Skeleton className="h-6 w-3/4" />
            <Skeleton className="h-4 w-1/2" />
            <Skeleton className="h-10 w-48" />
          </div>
        </Card>
      )}

      {nguon === "link" && d && !dangTai && (
        <Card className="mb-5 overflow-hidden">
          <div className="grid grid-cols-1 gap-5 p-5 lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
            <div className="relative overflow-hidden rounded-lg bg-black">
              {d.thumbnail ? (
                <img src={d.thumbnail} alt="" referrerPolicy="no-referrer" className="mx-auto max-h-[420px] w-full object-contain" onError={(e) => (e.currentTarget.style.display = "none")} />
              ) : (
                <div className="flex aspect-video items-center justify-center text-subtle">
                  <Film className="size-8" />
                </div>
              )}
              {d.duration ? <span className="so absolute right-2 bottom-2 rounded bg-black/75 px-1.5 py-0.5 text-[12px] text-white">{dongHo(d.duration)}</span> : null}
            </div>
            <div className="min-w-0 space-y-4">
              <div>
                <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
                  <Badge tone="accent">{d.platform}</Badge>
                  <Tag>{(d.ext || "mp4").toUpperCase()}</Tag>
                  <Tag>Gốc tối đa {chatLuong(d.max_height, d.max_fps) || "không rõ"}</Tag>
                  <Tag>Tải {chatLuong(d.download_height, d.download_fps) || "tự động"}</Tag>
                  {khoId && <Badge tone="ok">Đã có trong Kho</Badge>}
                </div>
                <h2 className="text-[16px] leading-6 font-semibold">{d.title || "(Không có tiêu đề)"}</h2>
                {d.channel && (
                  <div className="mt-1 flex items-center gap-2 text-[12.5px] text-muted">
                    {d.channel}
                    {d.channel_url && (
                      <Button
                        size="xs"
                        variant="ghost"
                        icon={<Star className={cn("size-3.5", kenh === "xong" && "fill-current text-accent")} />}
                        loading={kenh === "dang"}
                        disabled={kenh === "xong"}
                        onClick={async () => {
                          setKenh("dang");
                          try {
                            await post("/api/profiles", { url: d.channel_url, name: d.channel });
                            setKenh("xong");
                            toast("Đã lưu kênh", "ok");
                          } catch (e) {
                            setKenh("");
                            toast(e instanceof Error ? e.message : String(e), "err");
                          }
                        }}
                      >
                        {kenh === "xong" ? "Đã lưu kênh" : "Lưu kênh"}
                      </Button>
                    )}
                  </div>
                )}
                {ghiChu.length > 0 && (
                  <p className="mt-2 flex gap-2 rounded-md bg-warn/8 px-3 py-2 text-[12.5px] text-warn">
                    <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
                    {ghiChu.join(" ")}
                  </p>
                )}
              </div>

              <div className="space-y-2">
                <div className="text-[12px] font-medium text-muted">Tên file</div>
                <div className="flex gap-2">
                  <input className="o-nhap so" value={ten} onChange={(e) => setTen(slugify(e.target.value) || "video")} />
                  <Button
                    size="md"
                    icon={<Languages className="size-3.5" />}
                    loading={dichTen}
                    title="Dịch tiêu đề sang tiếng Việt bằng AI rồi đặt tên file"
                    onClick={() => dichTenFile(d.title)}
                  >
                    Dịch tên
                  </Button>
                  <Button size="md" icon={<Copy className="size-3.5" />} onClick={async () => toast((await saoChep(`${ten}.${d.ext || "mp4"}`)) ? "Đã sao chép tên file" : "Trình duyệt chặn sao chép", "ok")}>
                    Chép
                  </Button>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                {tach ? (
                  <>
                    <a href={voiTen(tach.video.proxy_url, "_hinh") ?? tach.video.url} target={tach.video.proxy_url ? undefined : "_blank"} rel="noreferrer" className="inline-flex h-10 items-center gap-2 rounded-lg bg-btn px-4 text-[13.5px] font-medium text-white hover:bg-btn-hover">
                      <ArrowDownToLine className="size-4" /> Tải hình ({tach.video.height}p, không tiếng)
                    </a>
                    <a href={voiTen(tach.audio.proxy_url, "_tieng") ?? tach.audio.url} target={tach.audio.proxy_url ? undefined : "_blank"} rel="noreferrer" className="inline-flex h-10 items-center gap-2 rounded-lg border border-line bg-surface-2 px-4 text-[13.5px] font-medium hover:border-line-strong">
                      <ArrowDownToLine className="size-4" /> Tải tiếng
                    </a>
                  </>
                ) : (
                  <a href={voiTen(d.proxy_url) ?? d.direct_url ?? "#"} target={d.proxy_url ? undefined : "_blank"} rel="noreferrer" className="inline-flex h-10 items-center gap-2 rounded-lg bg-btn px-4 text-[13.5px] font-medium text-white hover:bg-btn-hover">
                    <ArrowDownToLine className="size-4" /> Tải xuống {chatLuong(d.download_height, d.download_fps)}
                  </a>
                )}
                {khoId ? (
                  <Link to={`/kho?mo=${encodeURIComponent(khoId)}`} className="inline-flex h-10 items-center gap-2 rounded-lg border border-ok/30 bg-ok/10 px-4 text-[13.5px] font-medium text-ok">
                    <Check className="size-4" /> Xem trong Kho
                  </Link>
                ) : (
                  <Button size="md" className="h-10" loading={luu.dang} onClick={() => luuKho()}>
                    {luu.dang ? (luu.pct != null ? `Đang lưu ${luu.pct}%` : "Đang chuẩn bị...") : "Lưu vào Kho (tự động)"}
                  </Button>
                )}
              </div>
              {tach && (
                <p className="text-[12px] text-subtle">
                  Video chỉ có hình và tiếng tách riêng. Ghép bằng ffmpeg: <code className="font-mono text-muted">ffmpeg -i video.{tach.video.ext} -i audio.{tach.audio.ext} -c copy ghep.mp4</code> (Kho tự ghép khi xử lý).
                </p>
              )}
              {(d.audio_tracks?.length ?? 0) > 0 && (
                <div>
                  <div className="mb-1.5 text-[12px] font-medium text-muted">Các bản tiếng</div>
                  <div className="flex flex-wrap gap-1.5">
                    {d.audio_tracks!.map((t) => (
                      <a
                        key={t.lang + t.ext}
                        href={voiTen(t.proxy_url, `_${t.lang.replace(/[^A-Za-z0-9-]/g, "")}`) ?? (/^https:\/\//.test(t.url) ? t.url : "#")}
                        target={t.proxy_url ? undefined : "_blank"}
                        rel="noreferrer"
                        className="inline-flex h-7 items-center rounded-md border border-line bg-surface-2 px-2 text-[12px] hover:border-line-strong"
                      >
                        {t.lang}
                        {t.default ? " (gốc)" : ""} · {t.ext}
                        {t.abr ? ` ${t.abr}k` : ""}
                      </a>
                    ))}
                  </div>
                </div>
              )}
              {!khoId && (
                <details className="rounded-lg border border-line px-3.5 py-2.5">
                  <summary className="cursor-pointer text-[12.5px] font-medium text-muted hover:text-fg">Lưu vào Kho bằng link tải xuống (khi tải tự động bị chặn)</summary>
                  <div className="mt-2.5 space-y-2">
                    <p className="text-[12px] text-subtle">
                      Dán link tải xuống (mp4){snap && (
                        <>
                          {" "}lấy từ{" "}
                          <a className="text-accent hover:underline" href={`https://snapwc.com/vi/${snap}`} target="_blank" rel="noreferrer">
                            snapwc.com <ExternalLink className="inline size-3" />
                          </a>
                        </>
                      )}
                      ; server tải đúng file đó, không phân tích lại.
                    </p>
                    <div className="flex gap-2">
                      <input className="o-nhap" placeholder="https://..." value={linkTai} onChange={(e) => setLinkTai(e.target.value)} />
                      <Button size="md" disabled={!/^https:\/\//i.test(linkTai.trim()) || luu.dang} onClick={() => luuKho({ download_url: linkTai.trim() })}>
                        Lưu bằng link này
                      </Button>
                    </div>
                  </div>
                </details>
              )}
              {luu.loi && <ErrorBox error={luu.loi} />}
            </div>
          </div>
        </Card>
      )}

      {nguon === "link" && lichSu.length > 0 && (
        <Card>
          <CardHeader
            icon={<Clock className="size-4" />}
            title="Gần đây"
            actions={
              <Button
                size="xs"
                variant="ghost"
                icon={<Trash2 className="size-3.5" />}
                onClick={() => {
                  setLichSu([]);
                  ghiLuu(K_LS, []);
                }}
              >
                Xoá
              </Button>
            }
          />
          <ul className="divide-y divide-line">
            {lichSu.map((h) => (
              <li key={h.url}>
                <button
                  type="button"
                  className="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-surface-2"
                  onClick={() => {
                    setUrl(h.url);
                    layThongTin(h.url);
                  }}
                >
                  <Tag>{h.platform}</Tag>
                  <span className="min-w-0 flex-1 truncate text-[13px]">{h.title || h.url}</span>
                  <span className="text-[11.5px] text-subtle">{h.at ? tuongDoi(h.at / 1000) : ""}</span>
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <LuuGanDay className="mt-5" />
    </>
  );
}
