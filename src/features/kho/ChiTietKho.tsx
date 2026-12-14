// Hộp xem MỘT video của Kho, port trình phát của giao diện cũ (pages/library/player.js, dang-bai.js, studio.js, render.js):
// phát ngay trong trình duyệt, so sánh thành phẩm với video gốc (hai video cùng phát / tua), Trước / Sau theo danh sách đang hiện (phím [ và ]),
// thông số video gốc (ngôn ngữ nói, phụ đề in trên hình), các bước đã xử lý, đăng lên từng nền tảng (đăng lại, đã lên rồi, dừng việc) và mọi thao tác
// của menu "⋯" cũ (đăng / chạy thử / gửi Studio, Hoàn thành, ảnh bìa Việt, chuyển vào quy trình, chia phần, loại bỏ, xoá).
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Columns2,
  Download,
  ExternalLink,
  ImagePlus,
  ListChecks,
  ListPlus,
  PackageOpen,
  Scissors,
  Send,
  SquarePlay,
  Trash2,
  Upload,
  Volume2,
  Workflow,
} from "lucide-react";
import { del, enc, get, post, put } from "@/lib/api";
import { dungLuong, ngayGio, thoiLuong } from "@/lib/format";
import { useDang } from "@/api/queries";
import type { MucKho } from "@/api/types";
import { canXuLy, quaTrinhDuyet, TONE_DANG, trangThaiDang, type DangNoi } from "@/api/dang-trang-thai";
import { hienThiYt } from "@/api/viec";
import { Badge, Button, Tag } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { NHAN_BUOC, toneBuoc } from "@/components/ui/tone";
import { AnhBiaViet } from "./AnhBiaViet";
import { ChonQuyTrinh } from "./ChonQuyTrinh";
import { HopDangKho, type YeuCauDang } from "./HopDangKho";
import {
  coTheChiaDai,
  coTheDang,
  coTheGanQuyTrinh,
  coTheHoanThanh,
  coTheLoaiBo,
  GOI_Y_NGON_NGU,
  laThanhPham,
  linkPhat,
  linkTai,
  moTaMuc,
  TEN_NGON_NGU,
  VI_TRI_PHU_DE,
  cauDaLoaiBo,
} from "./kho-lib";

const LECH_TOI_DA = 0.5; // giây lệch giữa hai video so sánh trước khi kéo về cùng chỗ
const DA_GUI = "Bài đã gửi hoặc đăng lên nền tảng (nếu có) không bị xoá theo, chỉ mất bản trong Kho.";
const linkBaiYoutube = (l: string) =>
  /^https:\/\/(?:youtu\.be\/|(?:www\.|m\.)?youtube\.com\/(?:watch\?(?:[^#]*&)?v=|shorts\/|live\/|embed\/)|studio\.youtube\.com\/video\/)[A-Za-z0-9_-]{11}(?![A-Za-z0-9_-])/.test(l || "");

interface CacBuoc {
  workflow_name?: string;
  stages: { key: string; label: string; state: string; error: string | null; at: string | null }[];
}

/** Tên kênh / page mà một nơi đăng đã / sẽ lên; bài YouTube cũ chưa ghi kênh thì hỏi YouTube (oEmbed) qua server. */
function TenKenh({ s, coDich }: { s: DangNoi; coDich: boolean }) {
  const hoi = !s.kenh && !s.kenhId && s.nt === "youtube" && s.state === "done" && linkBaiYoutube(s.link);
  const kb = useQuery({
    queryKey: ["kenh-bai", s.link],
    enabled: hoi,
    staleTime: Infinity,
    queryFn: ({ signal }) => get<{ ten?: string }>(`/api/dang/kenh-bai?link=${enc(s.link)}`, signal).then((d) => String(d?.ten || "")),
  });
  const mo = (t: string, tip?: string) => (
    <span className="text-[12px] text-subtle italic" title={tip}>
      {t}
    </span>
  );
  if (s.kenh) return <span className="text-[12.5px] font-medium">{s.kenh}</span>;
  if (s.kenhId) return coDich ? mo("nơi đăng đã bị xoá khỏi danh sách") : mo("…");
  if (hoi) return kb.isPending ? mo("đang hỏi YouTube xem bài này ở kênh nào...") : kb.data ? <span className="text-[12.5px] font-medium" title="Kênh thật của bài này, do YouTube trả lời">{kb.data}</span> : mo("chưa ghi kênh");
  return mo("chưa ghi kênh", "Bài đăng trước khi AutoReup ghi lại kênh nên không biết đã lên kênh nào");
}

function Muc({ tieuDe, children, phai }: { tieuDe: ReactNode; children: ReactNode; phai?: ReactNode }) {
  return (
    <section className="space-y-2 border-t border-line pt-3">
      <div className="flex items-center gap-2">
        <h3 className="nhan-nho">{tieuDe}</h3>
        {phai && <div className="ml-auto">{phai}</div>}
      </div>
      {children}
    </section>
  );
}

export function ChiTietKho({ ds, id, onChon }: { ds: MucKho[]; id: string | null; onChon: (id: string | null) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const ct = useQuery({ queryKey: ["kho-muc", id ?? ""], enabled: !!id, queryFn: ({ signal }) => get<MucKho>(`/api/library/${enc(id!)}`, signal), refetchInterval: 15_000 });
  const m = (ct.data?.id === id ? ct.data : null) ?? ds.find((x) => x.id === id) ?? null;
  const sp = !!m && laThanhPham(m);
  // các bước là của VIDEO GỐC: thành phẩm thì hỏi theo video gốc của nó (source_id)
  const maBuoc = m ? (sp ? m.source_id ?? "" : m.id) : "";
  const buoc = useQuery({
    queryKey: ["kho-buoc", maBuoc],
    enabled: !!maBuoc,
    queryFn: ({ signal }) => get<CacBuoc & { workflow?: string | null }>(`/api/library/${enc(maBuoc)}/stages`, signal),
    refetchInterval: 20_000,
  });
  const hangBuoc = (buoc.data?.stages ?? []).filter((s) => s.state !== "off");
  // chưa quy trình nào xử lý video (chỉ có Tải về): không có gì để hiện (giống loadStages của bản cũ)
  const coBuoc = !!buoc.data && (!!buoc.data.workflow || hangBuoc.some((s) => s.key !== "download" && s.state !== "pending"));
  const dangQ = useDang();
  const [soSanh, setSoSanh] = useState(false);
  const [tiengGoc, setTiengGoc] = useState(false);
  const [loiPhat, setLoiPhat] = useState(false);
  const [dang, setDang] = useState<YeuCauDang | null>(null);
  const [anhBia, setAnhBia] = useState<MucKho | null>(null);
  const [ganQt, setGanQt] = useState<MucKho | null>(null);
  // "Đã lên rồi" (nơi đăng lỗi mà bài thật ra đã lên) và "Thêm link" (đã đăng mà chưa có link): dán link bài, không bắt buộc (28/11/2026)
  const [hopDaLen, setHopDaLen] = useState<{ s: DangNoi; themLink: boolean } | null>(null);
  const [linkDaLen, setLinkDaLen] = useState("");
  const [ban, setBan] = useState("");
  const vChinh = useRef<HTMLVideoElement>(null);
  const vGoc = useRef<HTMLVideoElement>(null);

  // danh sách phát được: bỏ video mất file / đã dọn (giống lpPlayable)
  const phat = ds.filter((x) => !x.missing && !x.archived);
  const viTri = id ? phat.findIndex((x) => x.id === id) : -1;
  const buocToi = (d: number) => {
    const t = phat[viTri + d];
    if (viTri >= 0 && t) onChon(t.id);
  };
  useEffect(() => {
    setSoSanh(false);
    setTiengGoc(false);
    setLoiPhat(false);
  }, [id]);
  useEffect(() => {
    if (!id) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test((e.target as HTMLElement)?.tagName)) return;
      if (e.key === "[") {
        e.preventDefault();
        buocToi(-1);
      } else if (e.key === "]") {
        e.preventDefault();
        buocToi(1);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!id || !m) return null;
  const nguon = m.source_id && (m.source ? !m.source.missing : !ds.find((x) => x.id === m.source_id)?.missing) ? m.source_id : null;
  const choPhat = !m.missing && !m.archived;
  const tenQt = (typeof m.product === "string" && m.product.trim()) || m.flow?.by || "";
  const states = dangQ.data ? trangThaiDang(m, dangQ.data.viec, dangQ.data.dich) : [];
  const web = quaTrinhDuyet(m);
  const thieu = web ? states.filter(canXuLy).map((s) => s.ten) : [];

  const lamMoi = () => {
    for (const k of ["kho", "kho-muc", "kho-buoc", "tang", "ket-qua", "dang"]) qc.invalidateQueries({ queryKey: [k] });
  };
  const chay = async (ten: string, fn: () => Promise<unknown>, ok: string | ((r: unknown) => string)) => {
    setBan(ten);
    try {
      const r = await fn();
      toast(typeof ok === "function" ? ok(r) : ok, "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setBan("");
    lamMoi();
  };

  // ---- đồng bộ hai video khi so sánh
  const goc = () => (soSanh ? vGoc.current : null);
  const batSoSanh = (on: boolean) => {
    setSoSanh(on);
    setTiengGoc(false);
    if (vChinh.current) vChinh.current.muted = false;
    if (on)
      requestAnimationFrame(() => {
        const g = vGoc.current;
        const c = vChinh.current;
        if (!g || !c) return;
        g.muted = true;
        g.currentTime = c.currentTime || 0;
        if (!c.paused) g.play().catch(() => {});
      });
  };

  const luuThongSo = (patch: Record<string, unknown>) =>
    chay("thong-so", () => put(`/api/library/${enc(m.id)}/params`, patch), "Đã lưu thông số của video");

  const xoa = async () => {
    const what = m.size ? `File (${dungLuong(m.size)}${m.split ? ", gồm cả file hình và file tiếng" : ""})` : "File";
    const ok = await confirm({
      title: sp ? "Xoá thành phẩm?" : "Xoá video khỏi Kho?",
      body: sp
        ? `${what} và ảnh bìa của thành phẩm sẽ bị xoá, không khôi phục được. Video gốc giữ nguyên.${m.publish ? ` ${DA_GUI}` : ""}`
        : `${what} trong thư mục Kho sẽ bị xoá, không khôi phục được.`,
      confirm: sp ? "Xoá thành phẩm" : "Xoá video",
      danger: true,
    });
    if (!ok) return;
    const sau = phat[viTri + 1] ?? phat[viTri - 1];
    await chay("xoa", () => del(`/api/library/${enc(m.id)}`), sp ? "Đã xoá thành phẩm" : "Đã xoá khỏi Kho");
    onChon(sau?.id ?? null);
  };
  const loaiBo = async () => {
    if (!(await confirm({ title: "Loại bỏ video này?", body: "Không xử lý video này: xoá file nặng và dữ liệu đã xử lý, GIỮ link để lịch và quét kênh không lưu lại. Khôi phục được ở tab Loại bỏ (tải lại từ link).", confirm: "Loại bỏ", danger: true }))) return;
    await chay("loai-bo", () => post("/api/library/exclude", { item_ids: [m.id] }), cauDaLoaiBo);
    onChon(null);
  };
  const chiaDai = async () => {
    setBan("chia");
    try {
      const kh = await get<{ phan: number; thoi_luong: number; moi_phan_phut: number; file_cut?: string }>(`/api/library/${enc(m.id)}/split-long?over_min=10&part_min=80`);
      setBan("");
      if (kh.file_cut) return toast(kh.file_cut, "err");          // file trong Kho ngắn hơn hẳn video: file cụt, chia vô nghĩa
      if (kh.phan < 2) return toast("Video chưa đủ dài để chia thành các phần ~80 phút", "info");
      const ok = await confirm({
        title: "Chia video dài?",
        body: `Chia (${thoiLuong(kh.thoi_luong)}) thành ${kh.phan} phần, mỗi phần khoảng ${Math.round(kh.moi_phan_phut)} phút? Cắt bằng chép luồng (không mã hoá lại), mỗi phần là một video gốc riêng trong Kho để xử lý từng phần. Chia xong, file video gốc được gỡ để đỡ tốn dung lượng nhưng link vẫn giữ (quét kênh không tải lại).`,
        confirm: `Chia ${kh.phan} phần`,
      });
      if (!ok) return;
      toast("Đang chia video, video dài có thể mất vài phút...", "info");
      await chay("chia", () => post(`/api/library/${enc(m.id)}/split-long`, { over_min: 10, part_min: 80, keep_original: false }), "Đã chia video");
    } catch (e) {
      setBan("");
      toast(e instanceof Error ? e.message : String(e), "err");
    }
  };
  const hoanThanh = (on: boolean) =>
    chay("hoan-thanh", () => post(`/api/library/${enc(m.id)}/${on ? "complete" : "uncomplete"}`), on ? "Đã chuyển sang Hoàn thành" : "Đã chuyển lại khỏi Hoàn thành");
  const guiStudio = () => chay("studio", () => post(`/api/library/${enc(m.id)}/studio`, {}), "Đã gửi sang Studio, chờ duyệt ở đó");
  const daLen = (s: DangNoi, themLink = false) => {
    setLinkDaLen("");
    setHopDaLen({ s, themLink });
  };
  const luuDaLen = async () => {
    if (!hopDaLen) return;
    const { s, themLink } = hopDaLen;
    setHopDaLen(null);
    await chay(
      `da-len-${s.nt}`,
      () => post(`/api/library/${enc(m.id)}/dang/da-dang`, { nen_tang: s.nt, link: linkDaLen.trim() }),
      themLink ? `Đã lưu link bài ${s.ten}` : `Đã ghi nhận video đã lên ${s.ten}`,
    );
  };
  const dungViec = async (s: DangNoi) => {
    const dangChay = s.viecTT !== "queued";
    const ok = await confirm({
      title: dangChay ? "Dừng việc đăng?" : "Huỷ việc chờ?",
      body: dangChay
        ? `Đóng trình duyệt đang đăng lên ${s.ten}? Việc đăng sẽ báo lỗi và hàng đợi chạy tiếp. Nếu AutoReup đã bấm Đăng rồi thì bài có thể đã lên ${s.ten}: kiểm tra trước khi đăng lại.`
        : `Huỷ việc đăng lên ${s.ten} đang chờ tới lượt?`,
      confirm: dangChay ? "Dừng việc này" : "Huỷ việc",
      danger: dangChay,
    });
    if (!ok) return;
    await chay(`dung-${s.nt}`, () => post(`/api/dang/viec/${enc(s.viecId)}/dung`), dangChay ? "Đã đóng trình duyệt, việc đăng sẽ báo lỗi trong giây lát" : "Đã huỷ việc chờ");
  };

  const ghiChuDang = states.some((s) => s.state === "stuck")
    ? 'Có việc đăng chạy quá lâu. Bấm "Dừng việc này" để đóng trình duyệt bị kẹt, rồi đăng lại (đăng lại khi việc cũ còn chạy dễ bị đăng trùng).'
    : states.some((s) => s.state === "check")
      ? 'AutoReup đã bấm Đăng nhưng chưa xác nhận được bài đã lên: kiểm tra trên nền tảng trước. Lên rồi thì bấm "Đã lên rồi", chưa thì bấm "Đăng lại".'
      : states.some(canXuLy)
        ? 'Lần đăng này chưa bấm Đăng nên chưa có bài: bấm "Đăng lại" được. Nếu bạn biết bài đã lên nền tảng rồi thì bấm "Đã lên rồi".'
        : "";
  const nn = m.src_lang_by === "set" ? m.src_lang ?? "" : "";
  const tieng = (giaTri: string, dau: string, onDoi: (v: string) => void) => (
    <select className="o-nhap-nho" value={giaTri} disabled={ban === "thong-so"} onChange={(e) => onDoi(e.target.value)}>
      <option value="">{dau}</option>
      {Object.entries(TEN_NGON_NGU).map(([k, v]) => (
        <option key={k} value={k}>
          Tiếng {v}
        </option>
      ))}
    </select>
  );

  return (
    <>
      <Dialog
        open
        onClose={() => onChon(null)}
        size="xl"
        title={<span className="line-clamp-2">{(!sp && (m.flow?.title_vi || m.ten_phim)) || m.title || "(Không có tiêu đề)"}</span>}
        sub={
          <span className="flex flex-wrap items-center gap-1.5">
            <Tag>{m.platform}</Tag>
            <span className="truncate">{[m.channel, m.duration ? thoiLuong(m.duration) : "", dungLuong(m.size), moTaMuc(m), m.added_at ? `thêm ${ngayGio(m.added_at)}` : ""].filter(Boolean).join(" · ")}</span>
          </span>
        }
        footer={
          <>
            <Button size="xs" variant="ghost" icon={<ChevronLeft className="size-3.5" />} disabled={viTri <= 0} onClick={() => buocToi(-1)} title="Video trước (phím [)">
              Trước
            </Button>
            <span className="so text-[12px] text-subtle">{viTri >= 0 ? `${viTri + 1}/${phat.length}` : ""}</span>
            <Button size="xs" variant="ghost" disabled={viTri < 0 || viTri >= phat.length - 1} onClick={() => buocToi(1)} title="Video sau (phím ])">
              Sau <ChevronRight className="size-3.5" />
            </Button>
            <span className="mr-auto" />
            <Button variant="danger" size="xs" icon={<Trash2 className="size-3.5" />} loading={ban === "xoa"} onClick={xoa}>
              {sp ? "Xoá thành phẩm" : "Xoá"}
            </Button>
          </>
        }
      >
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
          {/* ---- cột trái: trình phát */}
          <div className="space-y-2">
            {choPhat ? (
              <div className={soSanh ? "grid grid-cols-2 gap-2" : ""}>
                <figure className="space-y-1">
                  {soSanh && <figcaption className="nhan-nho">Thành phẩm</figcaption>}
                  <video
                    key={m.id}
                    ref={vChinh}
                    src={linkPhat(m.id)}
                    controls
                    autoPlay
                    playsInline
                    preload="metadata"
                    onError={() => setLoiPhat(true)}
                    onPlay={() => {
                      const g = goc();
                      if (g && vChinh.current) {
                        g.currentTime = vChinh.current.currentTime;
                        g.play().catch(() => {});
                      }
                    }}
                    onPause={() => goc()?.pause()}
                    onSeeked={() => {
                      const g = goc();
                      if (g && vChinh.current) g.currentTime = vChinh.current.currentTime;
                    }}
                    onRateChange={() => {
                      const g = goc();
                      if (g && vChinh.current) g.playbackRate = vChinh.current.playbackRate;
                    }}
                    onTimeUpdate={() => {
                      const g = goc();
                      const c = vChinh.current;
                      if (g && c && !c.paused && Math.abs(g.currentTime - c.currentTime) > LECH_TOI_DA) g.currentTime = c.currentTime;
                    }}
                    className="aspect-video w-full rounded-lg bg-black"
                  />
                </figure>
                {soSanh && nguon && (
                  <figure className="space-y-1">
                    <figcaption className="nhan-nho">Video gốc</figcaption>
                    <video ref={vGoc} src={linkPhat(nguon)} muted={!tiengGoc} playsInline preload="metadata" className="aspect-video w-full rounded-lg bg-black" />
                  </figure>
                )}
              </div>
            ) : (
              <div className="flex aspect-video w-full flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-line p-6 text-center text-[12.5px] text-subtle">
                <PackageOpen className="size-7" />
                {m.archived
                  ? "Đã dọn file của video này (hồ sơ link được giữ). Cần xem hoặc xử lý lại thì xoá mục rồi lưu lại từ link."
                  : m.split_into?.length
                    ? `Video đã chia thành ${m.split_into.length} phần; file gốc đã gỡ.`
                    : "File không còn trong thư mục Kho: xoá mục này rồi lưu lại."}
              </div>
            )}
            {loiPhat && <p className="text-[12px] text-warn">Trình duyệt không phát được file này (định dạng như HEVC). Tải về để xem bằng trình phát trên máy.</p>}
            <div className="flex flex-wrap items-center gap-1.5">
              {choPhat && (
                <a href={linkTai(m)} download className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium hover:border-line-strong">
                  <Download className="size-3.5" /> {m.split ? "Tải hình" : "Tải về"}
                </a>
              )}
              {choPhat && m.split && (
                <a href={linkTai(m, true)} download className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium hover:border-line-strong">
                  <Volume2 className="size-3.5" /> Tải tiếng
                </a>
              )}
              {/^https?:\/\//.test(m.url || "") && (
                <a href={m.url} target="_blank" rel="noreferrer" className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium hover:border-line-strong">
                  <ExternalLink className="size-3.5" /> Link gốc
                </a>
              )}
              {choPhat && (
                <Link to={`/chinh-sua?lib=${enc(m.id)}`} className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium hover:border-line-strong">
                  <Scissors className="size-3.5" /> {m.edited ? "Sửa lại" : "Chỉnh sửa"}
                </Link>
              )}
              {choPhat && nguon && (
                <Button size="xs" variant={soSanh ? "subtle" : "secondary"} icon={<Columns2 className="size-3.5" />} aria-pressed={soSanh} onClick={() => batSoSanh(!soSanh)}>
                  {soSanh ? "Ẩn video gốc" : "So sánh với video gốc"}
                </Button>
              )}
              {soSanh && (
                <label className="flex items-center gap-1.5 text-[12px] text-muted">
                  <input
                    type="checkbox"
                    className="accent-[var(--btn)]"
                    checked={tiengGoc}
                    onChange={(e) => {
                      setTiengGoc(e.target.checked);
                      if (vChinh.current) vChinh.current.muted = e.target.checked;
                    }}
                  />
                  Nghe tiếng video gốc
                </label>
              )}
            </div>
          </div>

          {/* ---- cột phải: thông tin và thao tác */}
          <div className="min-w-0 space-y-3 text-[13px]">
            <div className="flex flex-wrap gap-1.5">
              {(m.product || m.flow?.status) && (
                <Link to={`/ket-qua?id=${enc(m.id)}`} className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line px-2 text-[12px] text-muted hover:text-fg">
                  <ListChecks className="size-3.5" /> Kết quả các bước
                </Link>
              )}
              {tenQt && (
                <Link to={`/lich?tang=xu_ly&ten=${enc(tenQt)}`} className="inline-flex h-7 max-w-full items-center gap-1.5 rounded-md border border-line px-2 text-[12px] text-muted hover:text-fg" title={`Mở quy trình "${tenQt}"`}>
                  <Workflow className="size-3.5 shrink-0" /> <span className="truncate">{tenQt}</span>
                </Link>
              )}
            </div>

            {!sp && !m.excluded && (
              <Muc tieuDe="Thông số video gốc">
                <p className="text-[12px] text-subtle">Đặt ở đây thì quy trình dùng luôn, không hỏi hay phân tích lại.</p>
                <div className="flex flex-wrap items-center gap-2">
                  {tieng(nn, `Theo nền tảng (${GOI_Y_NGON_NGU[m.platform] ?? "tự nhận diện"})`, (v) => luuThongSo({ src_lang: v || null }))}
                  <label className="flex items-center gap-1.5 text-[12.5px]">
                    <input type="checkbox" className="accent-[var(--btn)]" checked={!!m.hard_subs} disabled={ban === "thong-so"} onChange={(e) => luuThongSo({ hard_subs: e.target.checked })} />
                    Có phụ đề in trên hình
                  </label>
                </div>
                {m.hard_subs && (
                  <div className="flex flex-wrap gap-2">
                    {tieng(m.hard_sub_lang ?? "", "Phụ đề giống tiếng nói", (v) => luuThongSo({ hard_sub_lang: v || null }))}
                    <select className="o-nhap-nho" value={m.hard_sub_pos || "auto"} disabled={ban === "thong-so"} onChange={(e) => luuThongSo({ hard_sub_pos: e.target.value })} aria-label="Vị trí phụ đề trên hình">
                      {VI_TRI_PHU_DE.map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </Muc>
            )}

            {coBuoc && (
              <Muc tieuDe={`${sp ? "Các bước của video gốc" : "Các bước"}${buoc.data?.workflow_name ? ` · ${buoc.data.workflow_name}` : ""}`} phai={<Link to={`/ket-qua?id=${enc(maBuoc)}`} className="text-[11.5px] text-accent hover:underline">Làm lại một bước</Link>}>
                <ul className="flex flex-wrap gap-1">
                  {hangBuoc.map((s) => (
                      <li key={s.key} title={s.error || s.label}>
                        <Badge tone={toneBuoc(s.state)} dot>
                          <span className="max-w-[180px] truncate">{s.label}</span>
                          {s.state !== "done" && <span className="text-subtle">· {NHAN_BUOC[s.state] ?? s.state}</span>}
                        </Badge>
                      </li>
                  ))}
                </ul>
              </Muc>
            )}

            {states.length > 0 && (
              <Muc tieuDe={`Đăng lên nền tảng · đã đăng ${states.filter((s) => s.state === "done").length}/${states.length} nơi`}>
                <ul className="space-y-2">
                  {states.map((s) => (
                    <li key={s.nt} className="rounded-lg border border-line p-2.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone={TONE_DANG[s.state]} dot pulse={s.state === "running"}>
                          {s.chip}
                        </Badge>
                        <TenKenh s={s} coDich={!!dangQ.data?.dich.length} />
                      </div>
                      <div className="mt-1 text-[12px] break-words text-muted">
                        {s.state === "done" && /^https:\/\//.test(s.link) ? (
                          <a href={s.link} target="_blank" rel="noreferrer" className="text-accent hover:underline">
                            Mở bài đã đăng
                          </a>
                        ) : (
                          s.detail
                        )}
                        {s.state === "done" && s.loiLai && <span className="mt-0.5 block text-err">Lần đăng lại gần nhất lỗi: {s.loiLai}</span>}
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {s.live && s.viecId && (
                          <Button size="xs" variant={s.state === "stuck" ? "danger" : "secondary"} loading={ban === `dung-${s.nt}`} onClick={() => dungViec(s)}>
                            {s.viecTT === "queued" ? "Huỷ việc chờ" : "Dừng việc này"}
                          </Button>
                        )}
                        {canXuLy(s) && (
                          <>
                            <Button size="xs" onClick={() => setDang({ m, chiNenTang: s.nt })}>
                              Đăng lại
                            </Button>
                            <Button size="xs" variant="ghost" loading={ban === `da-len-${s.nt}`} onClick={() => daLen(s)}>
                              Đã lên rồi
                            </Button>
                          </>
                        )}
                        {s.state === "done" && !s.link && (s.nt === "youtube" || s.nt === "tiktok") && (
                          <Button size="xs" variant="ghost" loading={ban === `da-len-${s.nt}`} onClick={() => daLen(s, true)} title="Chưa có link bài: dán link để AutoReup kiểm được bài trước khi dọn và đo lượt xem">
                            Thêm link
                          </Button>
                        )}
                        {s.state === "done" && (
                          <Button size="xs" variant="ghost" onClick={() => setDang({ m, chiNenTang: s.nt, dangLai: true })} title={`Đăng THÊM một bài nữa lên ${s.ten}. Bài đã đăng KHÔNG bị xoá.`}>
                            Đăng lại
                          </Button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
                {ghiChuDang && <p className="text-[12px] text-warn">{ghiChuDang}</p>}
              </Muc>
            )}

            <Muc tieuDe="Thao tác">
              <div className="flex flex-wrap gap-1.5">
                {coTheDang(m) && (!m.publish || m.publish.status === "error" || thieu.length > 0) && (
                  <Button size="xs" variant="primary" icon={<Upload className="size-3.5" />} onClick={() => setDang({ m })} title={thieu.length ? `Đăng lại lên: ${thieu.join(", ")}. Nơi đã đăng không bị đăng lại.` : "Mở trình duyệt, tải video lên nơi đăng đã lưu và đăng công khai"}>
                    {web ? "Đăng lại bằng trình duyệt" : "Đăng bằng trình duyệt"}
                  </Button>
                )}
                {coTheDang(m) && (
                  <Button size="xs" icon={<SquarePlay className="size-3.5" />} onClick={() => setDang({ m, chayThu: true })} title="Mở trình duyệt, tải video lên và dừng trước nút đăng cuối. Không đăng và không ghi dấu.">
                    Chạy thử đăng
                  </Button>
                )}
                {coTheDang(m) && !web && (!m.publish || m.publish.status === "error") && (
                  <Button size="xs" icon={<Send className="size-3.5" />} loading={ban === "studio"} onClick={guiStudio} title="Gửi sang Social Content Studio để duyệt và đăng">
                    {m.publish ? "Gửi lại Studio" : "Gửi sang Studio"}
                  </Button>
                )}
                {coTheHoanThanh(m) && (
                  <Button size="xs" icon={<CheckCircle2 className="size-3.5" />} loading={ban === "hoan-thanh"} onClick={() => hoanThanh(!m.completed)}>
                    {m.completed ? (sp ? "Chuyển lại thành phẩm" : "Chuyển lại video gốc") : "Đánh dấu hoàn thành"}
                  </Button>
                )}
                {m.has_thumb && (
                  <Button size="xs" icon={<ImagePlus className="size-3.5" />} onClick={() => setAnhBia(m)} title="Xem ảnh bìa, tạo ảnh bìa mới bằng AI">
                    {m.has_thumb_vi ? "Ảnh bìa Việt ✓" : "Ảnh bìa Việt"}
                  </Button>
                )}
                {coTheGanQuyTrinh(m) && (
                  <Button size="xs" icon={<ListPlus className="size-3.5" />} onClick={() => setGanQt(m)}>
                    {m.workflow_id ? "Đổi quy trình" : "Chuyển vào quy trình"}
                  </Button>
                )}
                {coTheChiaDai(m) && (
                  <Button size="xs" icon={<Scissors className="size-3.5" />} loading={ban === "chia"} onClick={chiaDai} title="Cắt video dài thành các phần ~80 phút bằng chép luồng; mỗi phần là một video gốc riêng">
                    Chia các phần ~80 phút
                  </Button>
                )}
                {coTheLoaiBo(m) && (
                  <Button size="xs" variant="danger" icon={<Archive className="size-3.5" />} loading={ban === "loai-bo"} onClick={loaiBo}>
                    Loại bỏ
                  </Button>
                )}
              </div>
              {m.excluded &&
                (m.trung_voi ? (
                  <p className="text-[12px] text-subtle">
                    {m.excluded_ly_do || "Trùng nội dung với phần đã có trong Kho"}: máy tự bỏ qua, không tải. Muốn lấy phần này thì dán link của nó có <code className="font-mono">?p=N</code> vào Kho (Thêm bằng link).
                  </p>
                ) : (
                  <p className="text-[12px] text-subtle">Video đã loại bỏ: khôi phục ở tab Loại bỏ (chọn rồi bấm Khôi phục).</p>
                ))}
              {m.publish && !web && m.publish.status === "error" && m.publish.error && <p className="text-[12px] text-err">Studio: {m.publish.error}</p>}
            </Muc>
          </div>
        </div>
      </Dialog>
      <HopDangKho yc={dang} onClose={() => setDang(null)} />
      <Dialog
        open={!!hopDaLen}
        onClose={() => setHopDaLen(null)}
        size="sm"
        title={hopDaLen?.themLink ? `Thêm link bài ${hopDaLen.s.ten}` : `Đã lên ${hopDaLen?.s.ten ?? ""} rồi?`}
        footer={
          <>
            <Button variant="ghost" onClick={() => setHopDaLen(null)}>
              Huỷ
            </Button>
            <Button variant="primary" disabled={!!hopDaLen?.themLink && !linkDaLen.trim()} onClick={luuDaLen}>
              {hopDaLen?.themLink ? "Lưu link" : "Đã lên rồi"}
            </Button>
          </>
        }
      >
        {hopDaLen && (
          <div className="space-y-3 text-[13px] leading-5 text-muted">
            {!hopDaLen.themLink && (
              <p>
                Ghi nhận video này ĐÃ đăng lên {hopDaLen.s.ten}? AutoReup sẽ không đăng lên {hopDaLen.s.ten} nữa. Chỉ bấm khi bạn đã thấy video{" "}
                {hopDaLen.s.nt === "youtube" && hienThiYt(m.publish) === "rieng_tu" ? (
                  <>
                    ở chế độ <b className="text-fg">Riêng tư</b> trong YouTube Studio, đúng chế độ đã chọn cho video này (bản nháp thì chưa phải đã lên).
                  </>
                ) : (
                  <>
                    <b className="text-fg">công khai</b> trên {hopDaLen.s.ten} (bản nháp hay riêng tư thì chưa phải đã lên).
                  </>
                )}
              </p>
            )}
            <label className="block space-y-1.5">
              <span className="block text-[12px]">
                Link bài {hopDaLen.s.ten}
                {hopDaLen.themLink ? "" : " (không bắt buộc)"}
              </span>
              <input
                autoFocus
                className="o-nhap"
                value={linkDaLen}
                onChange={(e) => setLinkDaLen(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && (!hopDaLen.themLink || linkDaLen.trim()) && luuDaLen()}
                placeholder={
                  hopDaLen.s.nt === "youtube" ? "https://youtu.be/..." : hopDaLen.s.nt === "tiktok" ? "https://www.tiktok.com/@.../video/..." : "https://www.facebook.com/reel/..."
                }
              />
            </label>
            <p className="text-[12px]">
              Có link thì AutoReup kiểm được bài trước khi dọn video và đo được lượt xem.
              {hopDaLen.s.nt === "youtube" ? " Không dán thì lần kiểm bài đăng sẽ tự tìm bài theo tiêu đề trên trang kênh." : ""}
            </p>
          </div>
        )}
      </Dialog>
      <AnhBiaViet m={anhBia} onClose={() => setAnhBia(null)} />
      <ChonQuyTrinh m={ganQt} onClose={() => setGanQt(null)} />
    </>
  );
}
