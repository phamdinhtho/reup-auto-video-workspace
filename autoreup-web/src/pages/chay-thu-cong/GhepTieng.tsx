// Ghép tiếng vào video khác (Quy trình 2 của giao diện cũ, pages/swap.js): lấy âm thanh của MỘT video đã có tiếng Việt, ghép vào chuỗi clip hình
// của video khác. Ba bước: kiểm tra từng nguồn (link qua POST /api/analyze, chỉ link nền tảng được hỗ trợ; file qua POST /api/edit/upload)
// → tách âm thanh ra mp3 (POST /api/edit/jobs) → ghép clip bỏ tiếng + tiếng mới (POST /api/edit/compose: fit audio/loop/video, nhạc nền
// tuỳ chọn trộn nhỏ phía sau). Kết quả tải về hoặc mở thẳng trong Chỉnh sửa (POST /api/edit/jobs/{id}/as-source).
// Nguồn kiểu "token" là proxy_url do chính server đăng ký khi phân tích (không nhận URL tuỳ ý).
import { useRef, useState } from "react";
import { useNavigate } from "react-router";
import { Copy, Download, Music, Paperclip, Play, Scissors, Square, X } from "lucide-react";
import { api, del, enc, get, post } from "@/lib/api";
import { docLuu, ghiLuu, saoChep } from "@/lib/clipboard";
import { dongHo, slugify } from "@/lib/format";
import { Badge, Button, Card, CardHeader, ErrorBox, Field, Meter, Seg, Switch } from "@/components/ui/core";
import { useToast } from "@/components/ui/feedback";
import type { Tone } from "@/components/ui/tone";

type Nguon = { kind: "upload" | "token"; ref: string };
interface PhanTich {
  title?: string;
  description?: string;
  duration?: number | null;
  platform?: string;
  proxy_url?: string | null;
  split?: { video?: { proxy_url?: string | null }; audio?: { proxy_url?: string | null } } | null;
}
interface TaiLen {
  id: string;
  has_audio?: boolean;
  has_video?: boolean;
  duration?: number | null;
}
interface ViecEdit {
  id: string;
  status: string;
  percent?: number;
  stage?: string;
  error?: string | null;
  name?: string;
}
type Dong = { vai: string; nhan: string; tt: "cho" | "chay" | "ok" | "loi"; chiTiet: string };
const TONE_DONG: Record<Dong["tt"], Tone> = { cho: "idle", chay: "run", ok: "ok", loi: "err" };
const KHOA = "autoreup-web-ghep-tieng";
const ngu = (ms: number) => new Promise((r) => setTimeout(r, ms));
const ganLink = (u: string) => {
  const s = u.replace(/^https?:\/\/(www\.)?/, "");
  return s.length > 56 ? `${s.slice(0, 55)}…` : s;
};

export function GhepTieng() {
  const nav = useNavigate();
  const toast = useToast();
  const luu = docLuu<{ am?: string; clip?: string; fit?: string }>(KHOA, {});
  const [am, setAm] = useState(luu.am ?? "");
  const [amTep, setAmTep] = useState<File | null>(null);
  const [clip, setClip] = useState(luu.clip ?? "");
  const [clipTep, setClipTep] = useState<File[]>([]);
  const [fit, setFit] = useState<"audio" | "loop" | "video">((luu.fit as "audio") ?? "audio");
  const [coNhac, setCoNhac] = useState(false);
  const [nhac, setNhac] = useState<{ id: string; name: string } | null>(null);
  const [amNhac, setAmNhac] = useState(0.25);
  const [dong, setDong] = useState<Dong[]>([]);
  const [buoc, setBuoc] = useState<{ ten: string; pct: number | null } | null>(null);
  const [loi, setLoi] = useState("");
  const [baoCao, setBaoCao] = useState<{ level?: string; message?: string } | null>(null);
  const [kq, setKq] = useState<{ vid: ViecEdit; mp3: ViecEdit; title: string; desc: string; base: string } | null>(null);
  const [chay, setChay] = useState(false);
  const [moSua, setMoSua] = useState(false);
  const huy = useRef(false);
  const viec = useRef<string[]>([]);
  const tAm = useRef<HTMLInputElement>(null);
  const tClip = useRef<HTMLInputElement>(null);
  const tNhac = useRef<HTMLInputElement>(null);
  const links = clip.split(/\s+/).filter(Boolean);

  const taiLen = (f: File) => api<TaiLen>(`/api/edit/upload?name=${enc(f.name)}`, { method: "POST", body: f });
  const theoDoi = async (id: string, ten: string): Promise<ViecEdit> => {
    for (;;) {
      await ngu(900);
      const st = await get<ViecEdit>(`/api/edit/jobs/${enc(id)}`);
      if (st.status === "error") throw new Error(huy.current ? "Đã huỷ" : st.error || "Xử lý lỗi");
      if (st.status === "done") return st;
      setBuoc({ ten: `${ten}${st.stage ? `: ${st.stage}` : ""}`, pct: st.status === "running" && (st.percent ?? 0) > 0 ? st.percent! : null });
    }
  };
  const kiemTra = async (vai: "audio" | "clip", nguon: { file?: File; url?: string }, daCo: Map<string, PhanTich>) => {
    if (nguon.file) {
      const up = await taiLen(nguon.file);
      if (vai === "audio" && !up.has_audio) throw new Error("File không có âm thanh");
      if (vai === "clip" && !up.has_video) throw new Error("File không có hình");
      return { source: { kind: "upload", ref: up.id } as Nguon, title: nguon.file.name.replace(/\.[^.]+$/, ""), description: "", duration: up.duration ?? null, chiTiet: ["file tải lên", dongHo(up.duration)].filter(Boolean).join(" · ") };
    }
    const url = nguon.url!;
    let a = daCo.get(url);
    if (!a) {
      a = await post<PhanTich>("/api/analyze", { url });
      if (!(a.proxy_url || a.split?.video?.proxy_url)) throw new Error("Chỉ chạy được khi tải qua server (PROXY_DOWNLOAD đang tắt).");
      daCo.set(url, a);
    }
    const phan = a.split ? (vai === "audio" ? a.split.audio : a.split.video) : null;
    if (a.split && !phan?.proxy_url) throw new Error(vai === "audio" ? "Link không có luồng âm thanh" : "Link không có luồng hình");
    return { source: { kind: "token", ref: (phan ? phan.proxy_url : a.proxy_url)! } as Nguon, title: a.title || "", description: a.description || "", duration: a.duration ?? null, chiTiet: [a.title, a.platform, dongHo(a.duration)].filter(Boolean).join(" · ") };
  };

  const batDau = async () => {
    setLoi("");
    setBaoCao(null);
    setKq(null);
    if (!amTep && !am.trim()) return setLoi("Hãy nhập link (hoặc chọn file) video đã có tiếng Việt.");
    if (!links.length && !clipTep.length) return setLoi("Hãy dán link hoặc chọn file ít nhất một clip hình.");
    const sai = links.find((u) => !/^https?:\/\//i.test(u));
    if (sai) return setLoi(`Link clip không hợp lệ (các link cách nhau bằng dấu cách): ${sai}`);
    if (coNhac && !nhac) return setLoi("Hãy chọn file nhạc nền hoặc tắt nhạc nền.");
    ghiLuu(KHOA, { am: amTep ? "" : am.trim(), clip, fit });
    huy.current = false;
    viec.current = [];
    setChay(true);
    const nguon = [
      { vai: "audio" as const, nhan: "Tiếng Việt", file: amTep ?? undefined, url: amTep ? undefined : am.trim() },
      ...links.map((url, i) => ({ vai: "clip" as const, nhan: `Clip ${i + 1}`, url, file: undefined as File | undefined })),
      ...clipTep.map((file, i) => ({ vai: "clip" as const, nhan: `Clip ${links.length + i + 1}`, file, url: undefined as string | undefined })),
    ];
    const ds: Dong[] = nguon.map((n) => ({ vai: n.nhan, nhan: n.file ? `📎 ${n.file.name}` : ganLink(n.url!), tt: "cho", chiTiet: "" }));
    setDong(ds);
    try {
      // 1. kiểm tra từng nguồn (tiếng rồi các clip theo thứ tự ghép); có nguồn lỗi thì dừng TRƯỚC khi tách / ghép
      const daCo = new Map<string, PhanTich>();
      const kqKiem: Awaited<ReturnType<typeof kiemTra>>[] = [];
      let hong = 0;
      for (let i = 0; i < nguon.length; i++) {
        if (huy.current) throw new Error("Đã huỷ");
        setBuoc({ ten: `Đang kiểm tra ${i + 1}/${nguon.length}...`, pct: null });
        ds[i] = { ...ds[i], tt: "chay", chiTiet: "đang kiểm tra..." };
        setDong([...ds]);
        try {
          kqKiem[i] = await kiemTra(nguon[i].vai, nguon[i], daCo);
          ds[i] = { ...ds[i], tt: "ok", chiTiet: kqKiem[i].chiTiet };
        } catch (e) {
          hong++;
          ds[i] = { ...ds[i], tt: "loi", chiTiet: e instanceof Error ? e.message : String(e) };
        }
        setDong([...ds]);
      }
      if (hong) throw new Error(`${hong}/${nguon.length} nguồn không dùng được (xem từng dòng). Sửa hoặc bỏ nguồn lỗi rồi chạy lại.`);
      const [tieng, ...clips] = kqKiem;
      const base = slugify(tieng.title) || "video";
      // 2. tách âm thanh ra mp3
      const j1 = await post<{ id: string }>("/api/edit/jobs", { audio: tieng.source, output: "mp3", name: base, duration: tieng.duration });
      viec.current.push(j1.id);
      const mp3 = await theoDoi(j1.id, "Đang tách âm thanh");
      // 3. ghép clip, thay tiếng
      const body: Record<string, unknown> = { clips: clips.map((c) => c.source), audio: tieng.source, fit, name: base };
      if (coNhac && nhac) {
        body.music = { kind: "upload", ref: nhac.id };
        body.music_volume = amNhac;
      }
      const j2 = await post<{ id: string; level?: string; message?: string }>("/api/edit/compose", body);
      viec.current.push(j2.id);
      if (j2.message) setBaoCao({ level: j2.level, message: j2.message });
      const vid = await theoDoi(j2.id, "Đang ghép video");
      setKq({ vid, mp3, title: tieng.title, desc: tieng.description, base });
      toast("Đã ghép xong video thay tiếng", "ok");
    } catch (e) {
      setLoi(e instanceof Error ? e.message : String(e));
    }
    setBuoc(null);
    setChay(false);
  };
  const huyHet = () => {
    huy.current = true;
    for (const id of viec.current) del(`/api/edit/jobs/${enc(id)}`).catch(() => {});
  };
  const moChinhSua = async () => {
    if (!kq) return;
    setMoSua(true);
    try {
      const up = await post<{ id: string }>(`/api/edit/jobs/${enc(kq.vid.id)}/as-source`);
      nav(`/chinh-sua?${new URLSearchParams({ tai: up.id, xem: `/api/edit/jobs/${kq.vid.id}/file`, ten: kq.title || kq.base })}`);
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setMoSua(false);
  };

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <Card>
        <CardHeader title="Ghép tiếng vào video khác" goiY="Lấy tiếng của một video (đã lồng tiếng Việt) ghép vào các clip hình của video khác, theo thứ tự." />
        <div className="space-y-4 p-4 text-[13px]">
          <Field label="① Video đã có tiếng Việt (lấy âm thanh)">
            <div className="flex gap-2">
              <input className="o-nhap min-w-0 flex-1" placeholder="Link YouTube / TikTok / Facebook / Douyin / Bilibili" value={amTep ? `📎 ${amTep.name}` : am} disabled={!!amTep || chay} onChange={(e) => setAm(e.target.value)} />
              <input ref={tAm} type="file" accept="video/*,audio/*" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) setAmTep(f); }} />
              {amTep ? (
                <Button icon={<X className="size-3.5" />} disabled={chay} onClick={() => setAmTep(null)}>
                  Bỏ file
                </Button>
              ) : (
                <Button icon={<Paperclip className="size-3.5" />} disabled={chay} onClick={() => tAm.current?.click()}>
                  Chọn file
                </Button>
              )}
            </div>
          </Field>
          <Field label="② Clip hình (ghép theo thứ tự, link cách nhau bằng dấu cách hoặc xuống dòng)">
            <textarea className="o-nhap h-24 resize-y py-2" value={clip} disabled={chay} onChange={(e) => setClip(e.target.value)} placeholder="https://... https://..." />
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
              <input ref={tClip} type="file" accept="video/*" multiple hidden onChange={(e) => { const fs = [...(e.target.files ?? [])]; e.target.value = ""; setClipTep((x) => [...x, ...fs]); }} />
              <Button size="xs" icon={<Paperclip className="size-3" />} disabled={chay} onClick={() => tClip.current?.click()}>
                Thêm file clip
              </Button>
              {clipTep.map((f, i) => (
                <span key={i} className="inline-flex h-6 items-center gap-1 rounded border border-line bg-surface-2 px-1.5 text-[11.5px]">
                  {f.name}
                  <button type="button" disabled={chay} onClick={() => setClipTep(clipTep.filter((_, j) => j !== i))} aria-label={`Bỏ ${f.name}`} className="text-subtle hover:text-err">
                    <X className="size-3" />
                  </button>
                </span>
              ))}
              <span className="ml-auto text-[11.5px] text-subtle">{links.length + clipTep.length} clip</span>
            </div>
          </Field>
          <Field label="Độ dài kết quả">
            <Seg
              value={fit}
              onChange={setFit}
              items={[
                { value: "audio", label: "Theo âm thanh" },
                { value: "loop", label: "Lặp video cho đủ tiếng" },
                { value: "video", label: "Theo video" },
              ]}
            />
          </Field>
          <div className="space-y-2 rounded-lg border border-line p-3">
            <label className="flex items-center justify-between gap-3">
              <span className="flex items-center gap-2">
                <Music className="size-4 text-subtle" /> Nhạc nền (trộn nhỏ phía sau, lặp cho đủ, mờ dần ở cuối; mp3 tách ra vẫn là giọng gốc)
              </span>
              <Switch label="Nhạc nền" checked={coNhac} disabled={chay} onChange={setCoNhac} />
            </label>
            {coNhac && (
              <div className="flex flex-wrap items-center gap-2 text-[12px]">
                <input
                  ref={tNhac}
                  type="file"
                  accept="audio/*"
                  hidden
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (!f) return;
                    try {
                      const up = await taiLen(f);
                      if (up.has_audio === false) throw new Error("File này không có âm thanh.");
                      setNhac({ id: up.id, name: f.name });
                    } catch (er) {
                      toast(er instanceof Error ? er.message : String(er), "err");
                    }
                  }}
                />
                <Button size="xs" disabled={chay} onClick={() => tNhac.current?.click()}>
                  {nhac ? "Đổi file nhạc" : "Chọn file nhạc"}
                </Button>
                <span className="min-w-0 flex-1 truncate text-subtle">{nhac?.name ?? "Chưa chọn"}</span>
                <input type="range" min={0.05} max={1} step={0.05} value={amNhac} onChange={(e) => setAmNhac(Number(e.target.value))} className="w-28 accent-[var(--btn)]" aria-label="Âm lượng nhạc nền" />
                <b className="so w-10 text-right">{Math.round(amNhac * 100)}%</b>
              </div>
            )}
          </div>
          {loi && <ErrorBox error={loi} />}
          {chay ? (
            <Button variant="danger" size="md" className="w-full" icon={<Square className="size-3.5" />} onClick={huyHet}>
              Huỷ
            </Button>
          ) : (
            <Button variant="primary" size="md" className="w-full" icon={<Play className="size-4" />} onClick={batDau}>
              Ghép tiếng
            </Button>
          )}
        </div>
      </Card>

      <div className="space-y-5">
        {(dong.length > 0 || buoc) && (
          <Card>
            <CardHeader title="Tiến độ" sub={buoc?.ten} />
            {buoc?.pct != null && <Meter className="mx-4 mt-2 w-auto" value={buoc.pct / 100} tone="run" />}
            <ul className="divide-y divide-line">
              {dong.map((d, i) => (
                <li key={i} className="grid grid-cols-[84px_minmax(0,1fr)] gap-2 px-4 py-2 text-[12.5px]">
                  <Badge tone={TONE_DONG[d.tt]} dot pulse={d.tt === "chay"}>
                    {d.vai}
                  </Badge>
                  <div className="min-w-0">
                    <div className="truncate">{d.nhan}</div>
                    {d.chiTiet && <div className={d.tt === "loi" ? "text-err" : "truncate text-subtle"}>{d.chiTiet}</div>}
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        )}
        {baoCao?.message && <p className={baoCao.level === "warn" ? "text-[12.5px] text-warn" : "text-[12.5px] text-muted"}>{baoCao.message}</p>}
        {kq && (
          <Card>
            <CardHeader title="Kết quả" sub={kq.vid.name} />
            <div className="space-y-3 p-4 text-[12.5px]">
              <video src={`/api/edit/jobs/${enc(kq.vid.id)}/file`} controls preload="metadata" className="aspect-video w-full rounded-lg bg-black" />
              <div className="flex flex-wrap gap-2">
                <a href={`/api/edit/jobs/${enc(kq.vid.id)}/file`} download className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-btn px-3 font-medium text-white hover:bg-btn-hover">
                  <Download className="size-3.5" /> Tải video đã thay tiếng
                </a>
                <a href={`/api/edit/jobs/${enc(kq.mp3.id)}/file`} download className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 font-medium hover:border-line-strong">
                  <Download className="size-3.5" /> Âm thanh đã tách (mp3)
                </a>
                <Button icon={<Scissors className="size-3.5" />} loading={moSua} onClick={moChinhSua}>
                  Chỉnh sửa, xoá chữ / logo...
                </Button>
              </div>
              {[
                ["Tên", kq.title],
                ["Mô tả", kq.desc],
              ]
                .filter(([, v]) => v)
                .map(([t, v]) => (
                  <div key={t} className="rounded-lg border border-line p-2.5">
                    <div className="mb-1 flex items-center gap-2">
                      <span className="nhan-nho">{t}</span>
                      <Button size="xs" variant="ghost" className="ml-auto" icon={<Copy className="size-3" />} onClick={async () => toast((await saoChep(v)) ? `Đã sao chép ${t.toLowerCase()}` : "Không sao chép được", "info")}>
                        Sao chép
                      </Button>
                    </div>
                    <p className="max-h-32 overflow-y-auto whitespace-pre-wrap text-muted">{v}</p>
                  </div>
                ))}
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
