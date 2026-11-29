// Kênh đã lưu: danh sách kênh (GET /api/profiles + /stats), thêm kênh từ link kênh hoặc link video (POST /api/profiles/resolve),
// video của kênh (GET /api/profiles/{id}/videos: con trỏ next_offset, sort, year), chọn nhiều để lưu (POST /api/library/batch, lô 50),
// lưu N video mới nhất / lấy thêm video cũ hơn (POST /api/library/crawl, theo dõi GET /api/library/crawls), dịch tên, xoá kênh.
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, ExternalLink, Languages, Plus, Search, Star, Trash2, X } from "lucide-react";
import { ApiError, del, enc, get, post } from "@/lib/api";
import { gio, ngayGio, so, tuongDoi } from "@/lib/format";
import { cn } from "@/lib/cn";
import type { KenhDaLuu as Kenh, ViecLich } from "@/api/types";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, Meter, PageHeader, Seg, Skeleton, SkeletonRows, Xoay } from "@/components/ui/core";
import { TONE_TEXT, type Tone } from "@/components/ui/tone";
import { useTang } from "@/api/queries";
import { ketQuaViec, moTaLich } from "@/api/viec";
import { LuuGanDay } from "@/features/kho/LuuGanDay";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { khoaNenTang, useLuuKho, useTrongKho, type VideoThe } from "@/features/video/kho-luu";
import { ChiTietVideo, LuoiVideo } from "@/features/video/LuoiVideo";

interface ThongKe {
  in_library: number;
  unprocessed: number;
  errors: number;
  last_added_at: string | null;
  crawled_to: number;
  crawl_complete: boolean;
  listable: boolean;
  scheduled: boolean;
  crawling: boolean;
}
interface LuotLuu {
  id: string;
  profile_id: string;
  name: string;
  status: string;
  total: number;
  done: number;
  saved: number;
  skipped: number;
  failed: number;
  current: string | null;
  error: string | null;
  log?: { title?: string; status?: string; reason?: string; error?: string }[];
  created: number;
  finished_at: number | null;
}
interface TrangVideo {
  items: VideoThe[];
  next_offset: number;
  has_more: boolean;
  total?: number | null;
  server_sort?: boolean;
  can_year?: boolean;
  stale_at?: number | null;
  skipped_members?: number;
}
const LO = 24; // server giới hạn limit ≤ 24 (PROFILE_PAGE)
const tenKenh = (k: Kenh) => k.name_vi || k.name;

function AnhKenh({ k, size = 36 }: { k: Kenh; size?: number }) {
  const [loi, setLoi] = useState(false);
  if (!k.avatar || loi)
    return (
      <span style={{ width: size, height: size }} className="flex shrink-0 items-center justify-center rounded-full bg-surface-3 text-[13px] font-semibold text-muted">
        {tenKenh(k).slice(0, 1).toUpperCase()}
      </span>
    );
  return <img src={k.avatar} alt="" referrerPolicy="no-referrer" style={{ width: size, height: size }} className="shrink-0 rounded-full border border-line object-cover" onError={() => setLoi(true)} />;
}

function ThemKenh({ onThem }: { onThem: (k: Kenh) => void }) {
  const toast = useToast();
  const [url, setUrl] = useState("");
  const [dang, setDang] = useState(false);
  const [timThay, setTimThay] = useState<{ platform: string; url: string; name: string | null; saved: Kenh | null; video: { title?: string } | null } | null>(null);
  const luu = async (u: string, ten?: string | null) => {
    const k = await post<Kenh>("/api/profiles", { url: u, name: ten ?? undefined });
    toast(`Đã lưu kênh ${tenKenh(k)}`, "ok");
    setUrl("");
    setTimThay(null);
    onThem(k);
  };
  return (
    <div className="space-y-2 border-b border-line p-3">
      <form
        className="flex gap-1.5"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!url.trim()) return;
          setDang(true);
          setTimThay(null);
          try {
            const r = await post<{ kind: string; platform: string; url: string; name: string | null; saved: Kenh | null; video: { title?: string } | null }>("/api/profiles/resolve", { url: url.trim() });
            if (r.kind === "channel") await luu(r.url, r.name);
            else setTimThay(r);
          } catch (e2) {
            toast(e2 instanceof Error ? e2.message : String(e2), "err");
          }
          setDang(false);
        }}
      >
        <input className="o-nhap-nho flex-1" placeholder="Dán link kênh hoặc link video..." value={url} onChange={(e) => setUrl(e.target.value)} />
        <Button type="submit" size="sm" variant="primary" loading={dang} icon={<Plus className="size-3.5" />}>
          Lưu
        </Button>
      </form>
      {timThay && (
        <div className="rounded-md border border-accent/30 bg-accent-soft/40 p-2.5 text-[12.5px]">
          <div className="font-medium">{timThay.name || timThay.url}</div>
          <div className="text-[11.5px] text-subtle">Kênh đăng video{timThay.video?.title ? `: ${timThay.video.title}` : ""}</div>
          <div className="mt-2 flex gap-1.5">
            {timThay.saved ? (
              <Badge tone="ok">Đã lưu</Badge>
            ) : (
              <Button size="xs" variant="primary" icon={<Star className="size-3" />} onClick={() => luu(timThay.url, timThay.name).catch((e) => toast(e.message, "err"))}>
                Lưu kênh này
              </Button>
            )}
            <Button size="xs" variant="ghost" icon={<X className="size-3" />} onClick={() => setTimThay(null)}>
              Bỏ
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function VideoCuaKenh({ k, tk, luotDangChay }: { k: Kenh; tk?: ThongKe; luotDangChay?: LuotLuu }) {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const laBili = khoaNenTang(k.platform) === "bilibili";
  const [sort, setSort] = useState("new");
  const [nam, setNam] = useState(0);
  const [ds, setDs] = useState<VideoThe[]>([]);
  const [tt, setTt] = useState<Omit<TrangVideo, "items"> | null>(null);
  const [dang, setDang] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [boHoiVien, setBoHoiVien] = useState(0);
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [mo, setMo] = useState<VideoThe | null>(null);
  const [soLuu, setSoLuu] = useState(20);
  const [guiLo, setGuiLo] = useState(false);
  const lan = useRef(0);
  const { found, danhDau } = useTrongKho(ds.map((v) => v.url));
  const { dang: dangLuu, luu } = useLuuKho((url, item) => item && danhDau(url, item.id));

  const tai = async (moi: boolean) => {
    const seq = ++lan.current;
    setDang(true);
    setLoi(null);
    try {
      const s = new URLSearchParams({ limit: String(LO), offset: String(moi ? 0 : tt?.next_offset ?? 0), sort });
      if (nam) s.set("year", String(nam));
      const r = await get<TrangVideo>(`/api/profiles/${enc(k.id)}/videos?${s}`);
      if (seq !== lan.current) return;
      const { items, ...rest } = r;
      setDs((o) => (moi ? items : [...o, ...items.filter((x) => !o.some((y) => y.url === x.url))]));
      setTt(rest);
      setBoHoiVien((n) => (moi ? 0 : n) + (r.skipped_members || 0));
    } catch (e) {
      if (seq === lan.current) setLoi(e instanceof ApiError ? e.message : String(e));
    } finally {
      if (seq === lan.current) setDang(false);
    }
  };
  useEffect(() => {
    setDs([]);
    setTt(null);
    setChon(new Set());
    tai(true);
  }, [k.id, sort, nam]); // eslint-disable-line react-hooks/exhaustive-deps

  const hien = useMemo(() => (tt && tt.server_sort === false && sort === "popular" ? [...ds].sort((a, b) => (b.view_count ?? 0) - (a.view_count ?? 0)) : ds), [ds, tt, sort]);

  const batDauLuu = async (limit: number, offset: number, cauHoi: string) => {
    if (!(await confirm({ title: cauHoi, body: "Video đã có trong Kho sẽ được bỏ qua. Việc chạy nền trên máy chủ, rời trang không dừng; tiến độ hiện ngay bên dưới.", confirm: "Bắt đầu" }))) return;
    try {
      await post("/api/library/crawl", { profile_id: k.id, limit, offset });
      toast(`Đang lưu video của ${tenKenh(k)} vào Kho`, "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["luot-luu"] });
    qc.invalidateQueries({ queryKey: ["kenh-tk"] });
  };

  const luuDaChon = async () => {
    const urls = [...chon];
    setGuiLo(true);
    let ok = 0;
    try {
      for (let i = 0; i < urls.length; i += 50) {
        const r = await post<{ results?: { url: string; status: string; item_id?: string }[] }>("/api/library/batch", { urls: urls.slice(i, i + 50) });
        ok += (r.results ?? []).filter((x) => x.status !== "error").length || Math.min(50, urls.length - i);
      }
      toast(`Đã gửi ${ok} video vào hàng đợi lưu Kho`, "ok");
      setChon(new Set());
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setGuiLo(false);
    qc.invalidateQueries({ queryKey: ["kho"] });
  };

  const namHienTai = new Date().getFullYear();
  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="flex flex-wrap items-center gap-3">
          <AnhKenh k={k} size={44} />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <h2 className="truncate text-[16px] font-semibold">{tenKenh(k)}</h2>
              <Badge tone="accent">{k.platform}</Badge>
            </div>
            {k.name_vi && <div className="text-[12px] text-subtle">{k.name}</div>}
            <a href={k.url} target="_blank" rel="noreferrer" className="text-[12px] text-muted hover:text-accent">
              {k.url} <ExternalLink className="inline size-3" />
            </a>
          </div>
          <div className="flex flex-wrap gap-2 text-[12px] text-muted">
            <span>
              <b className="so text-[15px] text-fg">{so(tk?.in_library ?? 0)}</b> trong Kho
            </span>
            <span>
              <b className="so text-[15px] text-fg">{so(tk?.unprocessed ?? 0)}</b> chưa xử lý
            </span>
            {tk?.crawled_to ? <span>đã quét {so(tk.crawled_to)} video{tk.crawl_complete ? " (hết kênh)" : ""}</span> : null}
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
          <select className="o-nhap-nho" value={soLuu} onChange={(e) => setSoLuu(Number(e.target.value))} aria-label="Số video">
            {[5, 10, 20, 30, 50, 100].map((n) => (
              <option key={n} value={n}>
                {n} video
              </option>
            ))}
          </select>
          <Button size="sm" variant="primary" icon={<Download className="size-3.5" />} disabled={!!luotDangChay} onClick={() => batDauLuu(soLuu, 0, `Lưu ${soLuu} video mới nhất của «${tenKenh(k)}» vào Kho?`)}>
            Lưu {soLuu} video mới nhất
          </Button>
          {tk && tk.crawled_to > 0 && !tk.crawl_complete && (
            <Button size="sm" disabled={!!luotDangChay} onClick={() => batDauLuu(soLuu, tk.crawled_to, `Lưu thêm ${soLuu} video cũ hơn (từ video ${tk.crawled_to + 1})?`)}>
              Lấy thêm {soLuu} video cũ hơn
            </Button>
          )}
        </div>
        {luotDangChay && (
          <div className="mt-3 rounded-lg border border-run/30 bg-run/6 p-3">
            <div className="flex items-center gap-2 text-[12.5px]">
              <Dot tone="run" pulse />
              <b>Đang lưu vào Kho</b>
              <span className="so text-muted">
                {luotDangChay.done}/{luotDangChay.total || "?"} · lưu {luotDangChay.saved} · bỏ qua {luotDangChay.skipped} · lỗi {luotDangChay.failed}
              </span>
              <Button
                size="xs"
                variant="danger"
                className="ml-auto"
                onClick={async () => {
                  try {
                    await del(`/api/library/crawls/${enc(luotDangChay.id)}`);
                    toast("Đã gửi lệnh huỷ", "ok");
                  } catch (e) {
                    toast(e instanceof Error ? e.message : String(e), "err");
                  }
                  qc.invalidateQueries({ queryKey: ["luot-luu"] });
                }}
              >
                Huỷ
              </Button>
            </div>
            <Meter value={luotDangChay.total ? luotDangChay.done / luotDangChay.total : 0} tone="run" className="mt-2" />
            {luotDangChay.current && <p className="mt-1.5 truncate text-[11.5px] text-subtle">Đang xử lý: {luotDangChay.current}</p>}
          </div>
        )}
      </Card>

      <div className="flex flex-wrap items-center gap-2">
        <Seg
          value={sort}
          onChange={setSort}
          items={[
            { value: "new", label: "Mới nhất" },
            { value: "popular", label: "Nhiều lượt xem" },
            ...(laBili ? [{ value: "saved", label: "Nhiều lượt lưu" }] : []),
          ]}
        />
        <select className="o-nhap-nho" value={nam} disabled={tt ? tt.can_year === false : true} onChange={(e) => setNam(Number(e.target.value))} aria-label="Năm đăng" title={tt?.can_year === false ? "Nền tảng không cho biết ngày đăng trong danh sách" : ""}>
          <option value={0}>Mọi năm</option>
          {Array.from({ length: 8 }, (_, i) => namHienTai - i).map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
        <span className="text-[12px] text-subtle">
          Đang hiện {so(hien.length)}
          {tt?.total ? `/${so(tt.total)}` : ""} video
          {tt?.stale_at ? ` · bản nhớ lúc ${gio(tt.stale_at)} (Bilibili đang chặn)` : ""}
          {boHoiVien ? ` · đã bỏ ${boHoiVien} video chỉ dành cho hội viên` : ""}
          {tt?.server_sort === false && sort === "popular" ? " · nền tảng không xếp theo lượt xem: đang xếp các video đã tải" : ""}
        </span>
        {chon.size > 0 && (
          <div className="ml-auto flex items-center gap-2">
            <span className="text-[12.5px]">Đã chọn {chon.size}</span>
            <Button size="sm" variant="ghost" onClick={() => setChon(new Set())}>
              Bỏ chọn
            </Button>
            <Button size="sm" variant="primary" loading={guiLo} icon={<Download className="size-3.5" />} onClick={luuDaChon}>
              Lưu {chon.size} video đã chọn vào Kho
            </Button>
          </div>
        )}
      </div>

      {loi && <ErrorBox error={loi} onRetry={() => tai(true)} />}
      {!ds.length && dang ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5">
          {Array.from({ length: 10 }, (_, i) => (
            <Skeleton key={i} className="aspect-[4/5]" />
          ))}
        </div>
      ) : !ds.length ? (
        !loi && (
          <Card>
            <Empty title={nam ? `Chưa thấy video năm ${nam} trong phần đã quét` : "Kênh chưa có video nào"} />
          </Card>
        )
      ) : (
        <LuoiVideo
          items={hien}
          nenTang={k.platform}
          trongKho={found}
          dangLuu={dangLuu}
          onLuu={(v) => luu(v.url)}
          onMo={setMo}
          chon={chon}
          onChon={(url, on) => {
            const s = new Set(chon);
            if (on) s.add(url);
            else s.delete(url);
            setChon(s);
          }}
        />
      )}
      {tt?.has_more && (
        <div className="text-center">
          <Button onClick={() => tai(false)} loading={dang}>
            Xem thêm
          </Button>
        </div>
      )}
      <ChiTietVideo v={mo} nenTang={k.platform} onClose={() => setMo(null)} trongKho={found} dangLuu={dangLuu} onLuu={(v) => luu(v.url)} />
    </div>
  );
}

/** Chưa chọn kênh: bảng mọi kênh (số video trong Kho, chưa xử lý, lỗi, lần thêm gần nhất, việc lịch lấy video và kết quả lần cuối), lượt quét gần
 *  đây và các lượt lưu vào Kho. Chỉ dùng dữ liệu AutoReup đã có (/api/profiles/stats, /api/tang, /api/library/crawls): KHÔNG mở danh sách video
 *  của kênh nào (gọi Bilibili dồn dễ bị chặn 412), người dùng bấm vào kênh mới tải. */
function TongQuanKenh({ ds, tk, luot, onChon }: { ds: Kenh[]; tk?: Record<string, ThongKe>; luot: LuotLuu[]; onChon: (id: string) => void }) {
  const tangQ = useTang();
  const viecTheoKenh = useMemo(() => {
    const m = new Map<string, ViecLich[]>();
    for (const v of tangQ.data?.find((t) => t.tang === "luu_tru")?.viec ?? []) {
      const pid = String((v.tham_so as Record<string, unknown>)?.profile_id ?? "");
      if (v.loai === "crawl_mot_kenh" && pid) m.set(pid, [...(m.get(pid) ?? []), v]);
    }
    return m;
  }, [tangQ.data]);
  const xep = [...ds].sort((a, b) => Number(!!tk?.[b.id]?.crawling) - Number(!!tk?.[a.id]?.crawling) || String(tk?.[b.id]?.last_added_at ?? "").localeCompare(String(tk?.[a.id]?.last_added_at ?? "")));
  const tong = ds.reduce((s, k) => ({ kho: s.kho + (tk?.[k.id]?.in_library ?? 0), chua: s.chua + (tk?.[k.id]?.unprocessed ?? 0), loi: s.loi + (tk?.[k.id]?.errors ?? 0) }), { kho: 0, chua: 0, loi: 0 });
  const coLich = ds.filter((k) => (viecTheoKenh.get(k.id) ?? []).some((v) => v.bat)).length;
  const ganDay = luot.filter((c) => c.status !== "running" && c.status !== "listing").slice(0, 6);
  const o = (nhan: string, gia: number | string, tone?: Tone) => (
    <div className="rounded-lg border border-line bg-surface-2/60 px-3 py-2.5">
      <div className="text-[11.5px] text-subtle">{nhan}</div>
      <div className={cn("so mt-0.5 text-[18px] font-semibold", tone ? TONE_TEXT[tone] : "text-fg")}>{gia}</div>
    </div>
  );
  return (
    <div className="space-y-5">
      <Card>
        <CardHeader icon={<Star className="size-4" />} title="Tổng quan các kênh" goiY="Bấm một kênh để xem và lưu video của kênh đó" />
        <div className="grid grid-cols-2 gap-2.5 p-4 xl:grid-cols-4">
          {o("Video trong Kho", so(tong.kho))}
          {o("Chưa xử lý", so(tong.chua), tong.chua ? "accent" : undefined)}
          {o("Đang lỗi", so(tong.loi), tong.loi ? "err" : undefined)}
          {o("Kênh có lịch tự lấy", `${coLich}/${ds.length}`, coLich < ds.length ? "warn" : "ok")}
        </div>
        <div className="overflow-x-auto border-t border-line">
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="border-b border-line bg-surface-2/60 text-left text-[11.5px] text-muted">
                <th className="px-4 py-2 font-medium">Kênh</th>
                <th className="px-2 py-2 text-right font-medium">Trong Kho</th>
                <th className="px-2 py-2 text-right font-medium">Chưa xử lý</th>
                <th className="px-2 py-2 text-right font-medium">Lỗi</th>
                <th className="px-3 py-2 font-medium">Thêm gần nhất</th>
                <th className="px-4 py-2 font-medium">Lịch lấy video</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {xep.map((k) => {
                const s = tk?.[k.id];
                const viec = viecTheoKenh.get(k.id) ?? [];
                const bat = viec.find((v) => v.bat) ?? viec[0];
                const kq = bat ? ketQuaViec(bat.loai, bat.lan_cuoi) : null;
                return (
                  <tr key={k.id} className="cursor-pointer hover:bg-surface-2/50" onClick={() => onChon(k.id)}>
                    <td className="px-4 py-2">
                      <div className="flex min-w-0 items-center gap-2.5">
                        <AnhKenh k={k} size={28} />
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="truncate font-medium text-fg">{tenKenh(k)}</span>
                            {s?.crawling && <Xoay nho />}
                          </div>
                          <div className="text-[11.5px] text-subtle">{k.platform}</div>
                        </div>
                      </div>
                    </td>
                    <td className="so px-2 py-2 text-right">{s ? so(s.in_library) : "–"}</td>
                    <td className={cn("so px-2 py-2 text-right", s?.unprocessed ? "font-semibold text-accent" : "text-subtle")}>{s ? so(s.unprocessed) : "–"}</td>
                    <td className={cn("so px-2 py-2 text-right", s?.errors ? "font-semibold text-err" : "text-subtle")}>{s ? so(s.errors) : "–"}</td>
                    <td className="px-3 py-2 whitespace-nowrap text-muted">{s?.last_added_at ? tuongDoi(s.last_added_at) : "–"}</td>
                    <td className="max-w-[280px] px-4 py-2">
                      {!bat ? (
                        <span className="text-subtle">Chưa có việc lịch</span>
                      ) : (
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <Badge tone={bat.bat ? "ok" : "idle"} dot>
                              {bat.bat ? "Bật" : "Tắt"}
                            </Badge>
                            <span className="truncate text-muted">{moTaLich(bat)}</span>
                          </div>
                          {kq && (
                            <div className={cn("mt-0.5 truncate text-[11.5px]", TONE_TEXT[kq.tone])} title={kq.msg || undefined}>
                              Lần cuối: {kq.text}
                              {kq.msg ? ` · ${kq.msg}` : ""}
                            </div>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
      {ganDay.length > 0 && (
        <Card>
          <CardHeader icon={<Download className="size-4" />} title="Lượt quét kênh gần đây" />
          <ul className="divide-y divide-line">
            {ganDay.map((c) => (
              <li key={c.id} className="flex items-center gap-2.5 px-4 py-2 text-[12.5px]">
                <Dot tone={c.error || c.failed ? "err" : c.saved ? "ok" : "idle"} />
                <span className="min-w-0 flex-1 truncate font-medium">{c.name}</span>
                <span className="shrink-0 text-muted">
                  lưu {c.saved} · bỏ qua {c.skipped}
                  {c.failed ? ` · lỗi ${c.failed}` : ""}
                </span>
                <span className="w-28 shrink-0 text-right text-[11.5px] text-subtle">{c.finished_at ? ngayGio(c.finished_at) : ""}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <LuuGanDay />
    </div>
  );
}

export function KenhDaLuu() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [sp, setSp] = useSearchParams();
  const kenhQ = useQuery({ queryKey: ["kenh"], queryFn: async ({ signal }) => (await get<{ profiles: Kenh[] }>("/api/profiles", signal)).profiles, refetchInterval: 60_000 });
  const tkQ = useQuery({
    queryKey: ["kenh-tk"],
    queryFn: async ({ signal }) => (await get<{ stats: Record<string, ThongKe> }>("/api/profiles/stats", signal)).stats,
    refetchInterval: (q) => (Object.values(q.state.data ?? {}).some((s) => s.crawling) ? 4_000 : 30_000),
  });
  const luotQ = useQuery({
    queryKey: ["luot-luu"],
    queryFn: async ({ signal }) => (await get<{ crawls: LuotLuu[] }>("/api/library/crawls", signal)).crawls,
    refetchInterval: (q) => ((q.state.data ?? []).some((c) => c.status === "running" || c.status === "listing") ? 2_000 : 15_000),
  });
  const [loc, setLoc] = useState("");
  const [tim, setTim] = useState("");
  const ds = kenhQ.data ?? [];
  const chon = ds.find((k) => k.id === sp.get("id")) ?? null;
  const nenTang = [...new Set(ds.map((k) => k.platform))];
  const loc_ = ds.filter((k) => (!loc || k.platform === loc) && (!tim || `${k.name} ${k.name_vi ?? ""}`.toLowerCase().includes(tim.toLowerCase())));
  const luotCua = (id: string) => (luotQ.data ?? []).find((c) => c.profile_id === id && (c.status === "running" || c.status === "listing"));

  return (
    <>
      <PageHeader
        title="Kênh đã lưu"
        goiY="Kênh nguồn của dây chuyền. Xem video của kênh, chọn video để lưu vào Kho, hoặc lưu N video mới nhất; việc lưu chạy nền trên máy chủ."
      />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[320px_minmax(0,1fr)]">
        <Card className="self-start overflow-hidden lg:sticky lg:top-[76px]">
          <CardHeader title={`${ds.length} kênh`} />
          <ThemKenh
            onThem={(k) => {
              qc.invalidateQueries({ queryKey: ["kenh"] });
              setSp({ id: k.id });
            }}
          />
          <div className="flex gap-1.5 border-b border-line p-3">
            <label className="relative flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-2 size-3.5 -translate-y-1/2 text-subtle" />
              <input className="o-nhap-nho w-full pl-7" placeholder="Tìm kênh..." value={tim} onChange={(e) => setTim(e.target.value)} />
            </label>
            <select className="o-nhap-nho" value={loc} onChange={(e) => setLoc(e.target.value)} aria-label="Nền tảng">
              <option value="">Tất cả</option>
              {nenTang.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </div>
          {kenhQ.isPending ? (
            <SkeletonRows n={6} />
          ) : (
            <ul className="max-h-[calc(100dvh-330px)] divide-y divide-line overflow-y-auto">
              {loc_.map((k) => {
                const tk = tkQ.data?.[k.id];
                const chay = !!luotCua(k.id) || tk?.crawling;
                return (
                  <li key={k.id} className={cn("group flex items-center gap-2.5 px-3 py-2.5", chon?.id === k.id ? "bg-surface-3" : "hover:bg-surface-2")}>
                    <button type="button" className="flex min-w-0 flex-1 items-center gap-2.5 text-left" onClick={() => setSp({ id: k.id })}>
                      <AnhKenh k={k} />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          <span className="truncate text-[13px] font-medium">{tenKenh(k)}</span>
                          {chay && <Dot tone="run" pulse />}
                        </div>
                        <div className="truncate text-[11.5px] text-subtle">
                          {k.platform}
                          {tk ? ` · ${tk.in_library} trong Kho · ${tk.unprocessed} chưa xử lý` : ""}
                          {tk?.last_added_at ? ` · ${tuongDoi(tk.last_added_at)}` : ""}
                        </div>
                      </div>
                    </button>
                    <div className="flex opacity-0 transition-opacity group-hover:opacity-100">
                      {!k.name_vi && /[぀-ヿ㐀-鿿가-힯Ѐ-ӿ]/.test(k.name) && (
                        <button
                          type="button"
                          title="Dịch tên kênh sang tiếng Việt"
                          className="rounded p-1 text-subtle hover:text-fg"
                          onClick={async () => {
                            try {
                              await post(`/api/profiles/${enc(k.id)}/translate-name`);
                              qc.invalidateQueries({ queryKey: ["kenh"] });
                            } catch (e) {
                              toast(e instanceof Error ? e.message : String(e), "err");
                            }
                          }}
                        >
                          <Languages className="size-3.5" />
                        </button>
                      )}
                      <button
                        type="button"
                        title="Xoá kênh khỏi danh sách"
                        className="rounded p-1 text-subtle hover:text-err"
                        onClick={async () => {
                          if (!(await confirm({ title: `Xoá kênh «${tenKenh(k)}»?`, body: "Chỉ xoá khỏi danh sách Kênh đã lưu; video đã lưu trong Kho giữ nguyên. Việc lịch lấy video của kênh này sẽ không chạy được nữa.", confirm: "Xoá kênh", danger: true }))) return;
                          try {
                            await del(`/api/profiles/${enc(k.id)}`);
                            toast("Đã xoá kênh", "ok");
                            if (chon?.id === k.id) setSp({});
                          } catch (e) {
                            toast(e instanceof Error ? e.message : String(e), "err");
                          }
                          qc.invalidateQueries({ queryKey: ["kenh"] });
                        }}
                      >
                        <Trash2 className="size-3.5" />
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
        <div className="min-w-0">
          {chon ? (
            <VideoCuaKenh key={chon.id} k={chon} tk={tkQ.data?.[chon.id]} luotDangChay={luotCua(chon.id)} />
          ) : (
            <TongQuanKenh ds={ds} tk={tkQ.data} luot={luotQ.data ?? []} onChon={(id) => setSp({ id })} />
          )}
        </div>
      </div>
    </>
  );
}
