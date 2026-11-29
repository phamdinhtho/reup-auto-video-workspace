// Chạy thủ công kiểu TUỲ CHỌN RIÊNG (không cần lưu quy trình), port Quy trình 1 của giao diện cũ (pages/flow/run.js, history.js, music.js):
// giao diện chỉ điều phối và hiện tiến độ; mọi quyết định do server làm bằng đúng các hàm của quy trình theo lịch:
//   POST /api/library/{id}/transcript → tác vụ lấy lời gốc (bản đã lưu, phụ đề có sẵn, chữ trên hình, AI nghe video; server tự dự phòng)
//   (tuỳ chọn) dừng cho người dùng duyệt phụ đề gốc
//   POST /api/library/{id}/process    → ngôn ngữ nguồn, bỏ tiếng gốc, ngôn ngữ đích, dịch tên + tạo tác vụ lồng tiếng / dựng
//   GET  /api/edit/jobs/{id}          → tiến độ (tạm dừng POST /api/dub/jobs/{id}/pause, huỷ DELETE /api/edit/jobs/{id})
// Tuỳ chọn cùng dạng `options` của quy trình nên sửa bằng chính FormTuyChon. Không đăng gì (đăng là việc của tầng Studio).
// Khác bản cũ: không chạy bước "kiểm tra kết nối AI" trước (bản cũ mở cửa sổ AI để thử); AI lỗi thì bước lời gốc / dịch báo lỗi như thường.
import { useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Music, Pause, Play, Save, Scissors, SlidersHorizontal, Square, Trash2, X } from "lucide-react";
import { api, del, enc, get, post, put } from "@/lib/api";
import { tuongDoi } from "@/lib/format";
import { cn } from "@/lib/cn";
import type { MucKho } from "@/api/types";
import { Badge, Button, Card, CardHeader, Empty, Field, Meter, SkeletonRows, Switch, Tag } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useConfirm, useToast } from "@/components/ui/feedback";
import type { Tone } from "@/components/ui/tone";
import { useDuyetPhuDe } from "@/features/phu-de/DuyetPhuDe";
import type { Cue } from "@/features/phu-de/cong-cu";
import { tuyChonMoi, useQuyTrinh, type Options } from "../quy-trinh/kieu";
import { FormTuyChon } from "../quy-trinh/SuaQuyTrinh";

interface TrangThaiViec {
  id: string;
  status: "queued" | "running" | "done" | "error" | "paused" | string;
  percent?: number;
  stage?: string;
  error?: string | null;
  can_resume?: boolean;
  result?: {
    cues?: Cue[];
    lang?: string;
    by?: string;
    failed?: number;
    langs?: { code: string; name: string }[];
    lines?: number;
    has_video?: boolean;
    edit_error?: string | null;
    warnings?: string[];
  };
  files?: { key: string; name: string }[];
  meta?: { libId?: string; libSplit?: boolean; base?: string; titleVi?: string; title?: string };
}
interface DongLichSu {
  id: string;
  can_resume: boolean;
  status: string;
  error: string | null;
  created: number;
  name: string;
  platform?: string;
  title?: string;
  langs?: number;
  has_video?: boolean;
}
type Buoc = "cho" | "loi-goc" | "duyet" | "tao" | "long-tieng" | "xong" | "loi" | "dung";
interface TienDo {
  buoc: Buoc;
  chu: string;
  pct: number | null;
  jobId?: string;
  files?: { key: string; name: string }[];
  ten?: string;
  canhBao?: string[];
}
const NHAN_BUOC: Record<Buoc, { nhan: string; tone: Tone }> = {
  cho: { nhan: "Chờ", tone: "idle" },
  "loi-goc": { nhan: "Lấy lời gốc", tone: "run" },
  duyet: { nhan: "Chờ duyệt phụ đề", tone: "warn" },
  tao: { nhan: "Dịch tên, tạo tác vụ", tone: "run" },
  "long-tieng": { nhan: "Lồng tiếng / dựng", tone: "run" },
  xong: { nhan: "Xong", tone: "ok" },
  loi: { nhan: "Lỗi", tone: "err" },
  dung: { nhan: "Đã dừng", tone: "idle" },
};
const NGUON_LOI_GOC: Record<string, string> = { saved: "bản đã lưu", subtitles: "phụ đề có sẵn", asr: "nhận dạng giọng nói", ocr: "chữ in trên hình", meta: "Meta AI nghe video", grok: "Grok nghe âm thanh" };
const TREO_LOI_GOC_MS = 240_000; // bước lời gốc không tiến triển quá 4 phút thì dừng (bản cũ: WF_META_STALL_MS)
const ngu = (ms: number) => new Promise((r) => setTimeout(r, ms));
const fileUrl = (jobId: string, key: string) => `/api/dub/jobs/${enc(jobId)}/files/${enc(key)}`;

/** Theo dõi một tác vụ nền tới khi xong; ném lỗi khi lỗi / tạm dừng / huỷ. */
async function theoDoi(id: string, onTienDo: (chu: string, pct: number | null) => void, daHuy: () => boolean): Promise<TrangThaiViec> {
  for (;;) {
    await ngu(1000);
    const st = await get<TrangThaiViec>(`/api/edit/jobs/${enc(id)}`);
    if (st.status === "error") throw new Error(daHuy() ? "Đã huỷ" : st.error || "Xử lý lỗi");
    if (st.status === "paused") throw new Error("Đã tạm dừng");
    if (st.status === "done") return st;
    onTienDo(st.stage || "Đang xử lý...", st.status === "running" && (st.percent ?? 0) > 0 ? st.percent! : null);
  }
}

function TepKetQua({ jobId, files, ten }: { jobId: string; files: { key: string; name: string }[]; ten?: string }) {
  const nav = useNavigate();
  const toast = useToast();
  const [mo, setMo] = useState(false);
  const coVideo = files.some((f) => f.key === "video" || f.key === "video-edited");
  return (
    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
      {files.map((f) => (
        <a key={f.key} href={fileUrl(jobId, f.key)} download className="inline-flex h-6 max-w-[220px] items-center gap-1 rounded border border-line bg-surface-2 px-1.5 text-[11.5px] hover:border-line-strong" title={f.name}>
          <Download className="size-3 shrink-0" /> <span className="truncate">{f.key}</span>
        </a>
      ))}
      {coVideo && (
        <Button
          size="xs"
          icon={<Scissors className="size-3" />}
          loading={mo}
          onClick={async () => {
            setMo(true);
            try {
              const up = await post<{ id: string; name?: string }>(`/api/dub/jobs/${enc(jobId)}/files/video/as-source`);
              nav(`/chinh-sua?${new URLSearchParams({ tai: up.id, xem: `/api/dub/jobs/${jobId}/files/video`, ten: ten || up.name || "video" })}`);
            } catch (e) {
              toast(e instanceof Error ? e.message : String(e), "err");
            }
            setMo(false);
          }}
        >
          Mở trong Chỉnh sửa
        </Button>
      )}
    </div>
  );
}

function LichSuLongTieng() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const ls = useQuery({ queryKey: ["dub-jobs"], queryFn: ({ signal }) => get<{ items: DongLichSu[] }>("/api/dub/jobs", signal).then((d) => d.items ?? []), refetchInterval: 15_000 });
  const [moId, setMoId] = useState<string | null>(null);
  const ct = useQuery({ queryKey: ["dub-job", moId], enabled: !!moId, queryFn: ({ signal }) => get<TrangThaiViec>(`/api/edit/jobs/${enc(moId!)}`, signal) });
  const [hien, setHien] = useState(12);
  const chayTiep = async (d: DongLichSu) => {
    try {
      const st = await get<TrangThaiViec>(`/api/edit/jobs/${enc(d.id)}`);
      const lib = st.meta?.libId;
      if (!lib) return toast("Tác vụ cũ này không gắn với video trong Kho: chọn lại video rồi chạy lại.", "err");
      const v = { kind: "library", ref: lib };
      await post(`/api/dub/jobs/${enc(d.id)}/resume`, st.meta?.libSplit ? { video: v, audio: { ...v, track: "audio" } } : { video: v });
      toast("Đã chạy tiếp tác vụ (phần đã xong được giữ)", "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["dub-jobs"] });
  };
  const xoa = async (d: DongLichSu) => {
    if (!(await confirm({ title: "Xoá file của tác vụ?", body: `Xoá toàn bộ file đã tạo của "${d.title || d.name}" (mp3, phụ đề, video lồng tiếng)? Thành phẩm đã lưu vào Kho không bị đụng. Không khôi phục được.`, confirm: "Xoá file", danger: true }))) return;
    try {
      await del(`/api/dub/jobs/${enc(d.id)}`);
      toast("Đã xoá file của tác vụ", "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["dub-jobs"] });
  };
  const ds = ls.data ?? [];
  return (
    <Card>
      <CardHeader title="Tác vụ lồng tiếng gần đây" sub={`${ds.length} tác vụ còn file trên máy`} goiY="Dọn hàng loạt ở Kho → Dọn dẹp." />
      {ls.isPending ? (
        <SkeletonRows n={4} className="p-4" />
      ) : !ds.length ? (
        <Empty title="Chưa có tác vụ nào" />
      ) : (
        <ul className="divide-y divide-line">
          {ds.slice(0, hien).map((d) => (
            <li key={d.id} className="px-4 py-2 text-[12.5px]">
              <div className="flex items-center gap-2">
                <Badge tone={d.status === "done" ? "ok" : d.status === "error" ? "err" : d.status === "paused" ? "warn" : "run"} dot>
                  {d.status === "done" ? "Xong" : d.status === "error" ? "Lỗi" : d.status === "paused" ? "Tạm dừng" : "Đang chạy"}
                </Badge>
                <button type="button" className="min-w-0 flex-1 truncate text-left font-medium hover:text-accent" title={d.title || d.name} onClick={() => setMoId(moId === d.id ? null : d.id)}>
                  {d.title || d.name}
                </button>
                <span className="shrink-0 text-[11.5px] text-subtle">{tuongDoi(d.created)}</span>
                {d.can_resume && (
                  <Button size="xs" onClick={() => chayTiep(d)}>
                    Chạy tiếp
                  </Button>
                )}
                <Button size="xs" variant="ghost" icon={<Trash2 className="size-3" />} onClick={() => xoa(d)} aria-label="Xoá file của tác vụ" />
              </div>
              {d.error && <p className="mt-0.5 truncate text-[11.5px] text-err" title={d.error}>{d.error}</p>}
              {moId === d.id && (ct.data?.files?.length ? <TepKetQua jobId={d.id} files={ct.data.files} ten={d.title} /> : ct.isPending ? <p className="mt-1 text-subtle">Đang tải...</p> : <p className="mt-1 text-subtle">Không có file nào.</p>)}
            </li>
          ))}
        </ul>
      )}
      {ds.length > hien && (
        <div className="border-t border-line p-2 text-center">
          <Button size="xs" variant="ghost" onClick={() => setHien((n) => n + 20)}>
            Xem thêm
          </Button>
        </div>
      )}
    </Card>
  );
}

export function TuyChonRieng({ ids, ds, onXong }: { ids: string[]; ds: MucKho[]; onXong: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const qt = useQuyTrinh();
  const duyet = useDuyetPhuDe();
  const [o, setO] = useState<Options>(() => tuyChonMoi("dub"));
  const [tu, setTu] = useState("");
  const [moForm, setMoForm] = useState(false);
  const [jsonLoi, setJsonLoi] = useState("");
  const [dungDuyet, setDungDuyet] = useState(false);
  const [viTriChu, setViTriChu] = useState("auto");
  const [nhac, setNhac] = useState<{ id: string; name: string } | null>(null);
  const [amNhac, setAmNhac] = useState(0.25);
  const [taiNhac, setTaiNhac] = useState(false);
  const [tienDo, setTienDo] = useState<Record<string, TienDo>>({});
  const [chay, setChay] = useState(false);
  const [tenLuu, setTenLuu] = useState("");
  const huy = useRef(false);
  const viecDangChay = useRef<{ id: string; loai: "stt" | "dub" } | null>(null);
  const tep = useRef<HTMLInputElement>(null);
  const muc = useMemo(() => Object.fromEntries(ds.map((m) => [m.id, m])), [ds]);
  const capNhat = (id: string, p: Partial<TienDo>) => setTienDo((x) => ({ ...x, [id]: { ...(x[id] ?? { buoc: "cho", chu: "", pct: null }), ...p } }));

  const chonMau = (wid: string) => {
    setTu(wid);
    const w = qt.data?.workflows.find((x) => x.id === wid);
    setO(w ? structuredClone({ ...w.options, mode: "dub" as const, dang: null }) : tuyChonMoi("dub"));
  };

  const chayMot = async (id: string) => {
    const m = muc[id];
    const ten = m?.title || id;
    capNhat(id, { buoc: "loi-goc", chu: "Đang lấy lời gốc...", pct: null, ten });
    // 1. lời gốc (server tự chọn nguồn); treo quá 4 phút không tiến triển thì dừng tác vụ
    const tv = await post<{ id: string }>(`/api/library/${enc(id)}/transcript`, {
      src_lang: o.src_lang || null,
      source: "auto",
      hard_subs: !!o.hard_subs,
      hard_pos: o.hard_subs ? viTriChu : null,
      hard_lang: o.hard_subs ? o.hard_sub_lang || null : null,
    });
    viecDangChay.current = { id: tv.id, loai: "stt" };
    let cuoi = Date.now();
    let khoa = "";
    let treo = false;
    const canh = setInterval(() => {
      if (Date.now() - cuoi > TREO_LOI_GOC_MS) {
        treo = true;
        del(`/api/edit/jobs/${enc(tv.id)}`).catch(() => {});
      }
    }, 5000);
    let td: TrangThaiViec;
    try {
      td = await theoDoi(
        tv.id,
        (chu, pct) => {
          const k = `${chu}|${pct}`;
          if (k !== khoa) {
            khoa = k;
            cuoi = Date.now();
          }
          capNhat(id, { chu, pct });
        },
        () => huy.current,
      );
    } catch (e) {
      if (treo && !huy.current) throw new Error(`Bước lấy lời gốc không phản hồi sau ${TREO_LOI_GOC_MS / 60000} phút. Chạy lại để thử tiếp (phần đã xong được giữ).`);
      throw e;
    } finally {
      clearInterval(canh);
      viecDangChay.current = null;
    }
    let cues = td.result?.cues ?? [];
    const nn = (td.result?.lang || "").split("-")[0] || null;
    const by = td.result?.by || "";
    capNhat(id, { chu: `Lời gốc: ${cues.length} dòng${nn ? ` · ${nn}` : ""} · từ ${NGUON_LOI_GOC[by] || by}${td.result?.failed ? ` · ${td.result.failed} lần đọc lỗi` : ""}`, pct: null });
    // 2. duyệt phụ đề (chỉ khi bật)
    if (dungDuyet) {
      capNhat(id, { buoc: "duyet" });
      cues = await duyet.mo(cues, { tieuDe: ten, ngonNgu: nn, video: m && !m.missing ? `/api/library/${enc(id)}/file` : undefined });
    }
    // 3. server quyết định ngôn ngữ / tiếng gốc / dịch tên rồi tạo tác vụ lồng tiếng
    capNhat(id, { buoc: "tao", chu: "Đang dịch tên và mô tả, tạo tác vụ...", pct: null });
    const pj = await post<{ id: string; reused?: boolean; info?: { base?: string } }>(`/api/library/${enc(id)}/process`, {
      options: { ...o, dang: null },
      cues,
      cues_lang: nn,
      cues_by: by,
      music: nhac ? { kind: "upload", ref: nhac.id } : null,
      music_volume: amNhac,
    });
    if (pj.reused) toast("Video đã xử lý xong với đúng các tuỳ chọn này: dùng lại thành phẩm đã có.", "info");
    // 4. lồng tiếng / dựng
    capNhat(id, { buoc: "long-tieng", chu: "Đang bắt đầu...", jobId: pj.id, ten: pj.info?.base || ten });
    viecDangChay.current = { id: pj.id, loai: "dub" };
    try {
      const st = await theoDoi(pj.id, (chu, pct) => capNhat(id, { chu, pct }), () => huy.current);
      const r = st.result;
      capNhat(id, {
        buoc: "xong",
        chu: `${r?.langs?.length ?? 0} ngôn ngữ, ${r?.lines ?? 0} dòng${r?.edit_error ? ` · chỉnh sửa tự động lỗi: ${r.edit_error}` : ""}`,
        pct: 100,
        files: st.files ?? [],
        canhBao: r?.warnings,
      });
    } finally {
      viecDangChay.current = null;
    }
  };

  const batDau = async () => {
    if (!ids.length || chay) return;
    if (!o.langs?.length) return toast("Chọn ít nhất một ngôn ngữ lồng tiếng (Sửa tuỳ chọn → Âm thanh và dịch).", "err");
    huy.current = false;
    setChay(true);
    setTienDo(Object.fromEntries(ids.map((id) => [id, { buoc: "cho" as Buoc, chu: "", pct: null, ten: muc[id]?.title }])));
    for (const id of ids) {
      if (huy.current) {
        capNhat(id, { buoc: "dung", chu: "Không chạy (đã huỷ hàng đợi)" });
        continue;
      }
      try {
        await chayMot(id);
      } catch (e) {
        const msg = e instanceof Error ? e.message : String(e);
        const dung = msg === "Đã huỷ" || msg === "Đã tạm dừng";
        capNhat(id, { buoc: dung ? "dung" : "loi", chu: msg });
      }
      qc.invalidateQueries({ queryKey: ["kho-chay-tay"] });
    }
    setChay(false);
    qc.invalidateQueries({ queryKey: ["dub-jobs"] });
    onXong();
  };
  const huyHet = () => {
    huy.current = true;
    const v = viecDangChay.current;
    if (v) del(`/api/edit/jobs/${enc(v.id)}`).catch(() => {});
  };
  const tamDung = () => {
    const v = viecDangChay.current;
    if (v?.loai === "dub") {
      huy.current = true;
      post(`/api/dub/jobs/${enc(v.id)}/pause`).catch(() => {});
      toast("Đang tạm dừng; chạy tiếp ở mục Tác vụ lồng tiếng gần đây (phần đã xong được giữ).", "info");
    }
  };
  const chonNhac = async (f: File) => {
    setTaiNhac(true);
    try {
      const up = await api<{ id: string; has_audio?: boolean }>(`/api/edit/upload?name=${enc(f.name)}`, { method: "POST", body: f });
      if (up.has_audio === false) throw new Error("File này không có âm thanh.");
      setNhac({ id: up.id, name: f.name });
    } catch (e) {
      setNhac(null);
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setTaiNhac(false);
  };
  const confirm = useConfirm();
  const wMau = qt.data?.workflows.find((x) => x.id === tu);
  const luuQuyTrinh = async (ghiDe: boolean) => {
    const ten = tenLuu.trim();
    try {
      if (ghiDe && wMau) {
        if (!(await confirm({ title: `Ghi đè tuỳ chọn của «${wMau.name}»?`, body: "Các lần chạy sau (kể cả theo lịch) của quy trình đó dùng bộ tuỳ chọn này. Video đã xử lý chỉ làm lại những bước có tuỳ chọn đổi khi được chạy lại.", confirm: "Ghi đè" }))) return;
        await put(`/api/workflows/${enc(wMau.id)}`, { options: { ...o, dang: null } });
        toast(`Đã cập nhật tuỳ chọn của «${wMau.name}»`, "ok");
      } else {
        if (!ten) return;
        await post("/api/workflows", { name: ten, options: { ...o, dang: null }, sources: [], limit: 5, schedule: { mode: "daily", at: "08:00", every_hours: 6 } });
        toast(`Đã tạo quy trình «${ten}» (lịch tắt, nguồn: cả Kho)`, "ok");
        setTenLuu("");
      }
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["quy-trinh"] });
  };

  const vDau = ds.find((m) => m.id === ids[0]);
  const ketQua = Object.entries(tienDo);
  return (
    <div className="space-y-5">
      <Card>
        <CardHeader title="② Tuỳ chọn riêng cho lần chạy này" goiY="Không cần lưu quy trình. Bắt đầu từ bộ tuỳ chọn của một quy trình rồi sửa bất kỳ mục nào." />
        <div className="space-y-3 p-4 text-[13px]">
          <Field label="Bắt đầu từ">
            <select className="o-nhap" value={tu} disabled={chay} onChange={(e) => chonMau(e.target.value)}>
              <option value="">Tuỳ chọn mặc định (dịch & lồng tiếng)</option>
              {(qt.data?.workflows ?? [])
                .filter((w) => w.options.mode !== "original")
                .map((w) => (
                  <option key={w.id} value={w.id}>
                    Chép từ quy trình: {w.name}
                  </option>
                ))}
            </select>
          </Field>
          <div className="flex flex-wrap gap-1.5 text-[12px]">
            <Tag>dịch → {o.langs.join(", ") || "chưa chọn"}</Tag>
            <Tag>{o.render ? "dựng video" : "không dựng"}</Tag>
            {o.burn_subs && <Tag>in phụ đề</Tag>}
            {o.hard_subs && <Tag>đọc chữ trên hình</Tag>}
            {o.auto_edit && <Tag>chỉnh sửa tự động</Tag>}
            {o.save_product && <Tag>lưu thành phẩm</Tag>}
            {o.new_cover && <Tag>ảnh bìa mới</Tag>}
          </div>
          <Button icon={<SlidersHorizontal className="size-3.5" />} disabled={chay} onClick={() => setMoForm(true)}>
            Sửa tuỳ chọn
          </Button>
          <div className="space-y-2.5 border-t border-line pt-3">
            <label className="flex items-center justify-between gap-3">
              <span>
                Dừng để duyệt phụ đề gốc trước khi dịch
                <span className="block text-[11.5px] text-subtle">Sửa chữ, giờ, tách / gộp dòng rồi mới lồng tiếng. Tắt: chạy thẳng, không chờ.</span>
              </span>
              <Switch label="Dừng để duyệt phụ đề gốc" checked={dungDuyet} disabled={chay} onChange={setDungDuyet} />
            </label>
            {o.hard_subs && (
              <Field label="Chữ trên hình nằm ở">
                <select className="o-nhap" value={viTriChu} onChange={(e) => setViTriChu(e.target.value)}>
                  <option value="auto">Tự dò vị trí (khuyên dùng)</option>
                  <option value="bottom">Phía dưới</option>
                  <option value="middle">Giữa</option>
                  <option value="top">Phía trên</option>
                </select>
              </Field>
            )}
            <div className="flex flex-wrap items-center gap-2">
              <Music className="size-4 text-subtle" />
              <span>Nhạc nền</span>
              <span className="min-w-0 flex-1 truncate text-[12px] text-subtle">{nhac ? nhac.name : "Chưa chọn (trộn nhỏ phía sau, lặp cho đủ, mờ dần ở cuối)"}</span>
              <input ref={tep} type="file" accept="audio/*" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) chonNhac(f); }} />
              <Button size="xs" loading={taiNhac} disabled={chay} onClick={() => tep.current?.click()}>
                {nhac ? "Đổi" : "Chọn file nhạc"}
              </Button>
              {nhac && <Button size="xs" variant="ghost" icon={<X className="size-3" />} disabled={chay} onClick={() => setNhac(null)} aria-label="Bỏ nhạc nền" />}
            </div>
            {nhac && (
              <label className="flex items-center gap-2 text-[12px] text-muted">
                Âm lượng nhạc nền
                <input type="range" min={0.05} max={1} step={0.05} value={amNhac} onChange={(e) => setAmNhac(Number(e.target.value))} className="flex-1 accent-[var(--btn)]" />
                <b className="so w-10 text-right text-fg">{Math.round(amNhac * 100)}%</b>
              </label>
            )}
          </div>
          {chay ? (
            <div className="flex gap-2">
              <Button variant="danger" className="flex-1" icon={<Square className="size-3.5" />} onClick={huyHet}>
                Huỷ
              </Button>
              <Button className="flex-1" icon={<Pause className="size-3.5" />} disabled={viecDangChay.current?.loai !== "dub"} onClick={tamDung} title="Chỉ tạm dừng được ở bước lồng tiếng / dựng">
                Tạm dừng
              </Button>
            </div>
          ) : (
            <Button variant="primary" size="md" className="w-full" icon={<Play className="size-4" />} disabled={!ids.length || !!jsonLoi} onClick={batDau}>
              {ids.length ? `Chạy ${ids.length} video với tuỳ chọn này` : "Chọn video ở bên trái"}
            </Button>
          )}
          <div className="flex items-center gap-2 border-t border-line pt-3">
            <input className="o-nhap-nho min-w-0 flex-1" placeholder="Tên quy trình mới" maxLength={60} value={tenLuu} onChange={(e) => setTenLuu(e.target.value)} />
            <Button size="xs" icon={<Save className="size-3.5" />} disabled={!tenLuu.trim() || chay} onClick={() => luuQuyTrinh(false)} title="Lưu thành quy trình mới (lịch tắt)">
              Lưu thành quy trình
            </Button>
            {wMau && (
              <Button size="xs" variant="ghost" disabled={chay} onClick={() => luuQuyTrinh(true)} title={`Ghi tuỳ chọn này vào «${wMau.name}»`}>
                Ghi đè «{wMau.name}»
              </Button>
            )}
          </div>
        </div>
      </Card>

      {ketQua.length > 0 && (
        <Card>
          <CardHeader title={chay ? "Đang chạy" : "Kết quả lần chạy"} />
          <ul className="divide-y divide-line">
            {ketQua.map(([id, t]) => (
              <li key={id} className="px-4 py-2.5 text-[12.5px]">
                <div className="flex items-center gap-2">
                  <Badge tone={NHAN_BUOC[t.buoc].tone} dot pulse={NHAN_BUOC[t.buoc].tone === "run"}>
                    {NHAN_BUOC[t.buoc].nhan}
                  </Badge>
                  <span className="min-w-0 flex-1 truncate font-medium" title={t.ten}>
                    {t.ten || id}
                  </span>
                </div>
                {t.chu && <p className={cn("mt-1", t.buoc === "loi" ? "text-err" : "text-muted")}>{t.chu}</p>}
                {t.pct != null && t.buoc !== "xong" && <Meter className="mt-1.5" value={t.pct / 100} tone="run" />}
                {t.canhBao?.map((c, i) => (
                  <p key={i} className="mt-0.5 text-[11.5px] text-warn">
                    {c}
                  </p>
                ))}
                {t.jobId && t.files && <TepKetQua jobId={t.jobId} files={t.files} ten={t.ten} />}
              </li>
            ))}
          </ul>
        </Card>
      )}

      <LichSuLongTieng />

      <Dialog
        open={moForm}
        onClose={() => setMoForm(false)}
        side
        size="xl"
        title="Tuỳ chọn cho lần chạy này"
        sub="Chỉ dùng cho lần chạy này; muốn dùng lại thì bấm Lưu thành quy trình."
        footer={
          <Button variant="primary" disabled={!!jsonLoi} onClick={() => setMoForm(false)}>
            Xong
          </Button>
        }
      >
        <div className="space-y-3">
          <FormTuyChon
            o={o}
            setO={setO}
            onJsonLoi={setJsonLoi}
            anhNen={vDau?.has_thumb ? { src: `/api/library/${enc(vDau.id)}/thumb`, tiLe: vDau.width && vDau.height ? vDau.width / vDau.height : undefined } : null}
          />
        </div>
      </Dialog>
      {duyet.hop}
    </div>
  );
}
