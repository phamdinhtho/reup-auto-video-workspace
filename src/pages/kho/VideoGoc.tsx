// Kho → tab Video gốc (12/12/2026, người dùng: "xem giao diện video gốc có cần thay đổi không", "vì đang khá rời rạc"). Trước đó mỗi MỤC là một thẻ: 85 trong 124 thẻ
// chỉ là các phần của 16 video Bilibili, nằm lẫn khắp trang, và 114 thẻ cùng ghi "Chờ xử lý" mà không nói chờ quy trình nào, bao giờ tới.
// Nay: gom theo QUY TRÌNH (đúng thứ tự sẽ chạy), mỗi VIDEO một thẻ, mỗi phần một dòng có trạng thái riêng. Server tính hết thứ tự và lượt tới
// (`GET /api/tang/xu_ly/cho-xu-ly`), ở đây không tự suy từ vị trí: giới hạn tồn thành phẩm cắt video mới nhưng vẫn cho làm lại.
import { useState } from "react";
import { Link } from "react-router";
import { ChevronDown, CircleCheck, CircleDashed, Clock, ListChecks, ListOrdered, Scissors, TriangleAlert } from "lucide-react";
import { enc } from "@/lib/api";
import { cn } from "@/lib/cn";
import { dongHo, dungLuong, gio, so } from "@/lib/format";
import type { ChoXuLy, MucKho, QuyTrinhCho } from "@/api/types";
import { Badge, Button, Card, Xoay } from "@/components/ui/core";
import { TONE_TEXT, type Tone } from "@/components/ui/tone";
import { AnhThe, NhanAnh } from "./AnhThe";

/**
 * Tình trạng của một phần, xếp theo mức cần thấy trước: chay = đang xử lý, loi = lỗi và không tự thử lại, dung = tạm dừng giữa chừng, luot_toi = lượt tự chạy tới
 * sẽ lấy, hang = còn xếp sau, khong = không quy trình nào lấy, xong = đã xử lý, don = đã xoá file chỉ giữ link.
 */
type Loai = "chay" | "loi" | "dung" | "luot_toi" | "hang" | "khong" | "xong" | "don";
const THU_TU: Loai[] = ["chay", "loi", "dung", "luot_toi", "hang", "khong", "xong", "don"];

interface Phan {
  m: MucKho;
  /** "Phần 3 (2/2)"; null = video nguyên, không chia */
  ten: string | null;
  loai: Loai;
  tone: Tone;
  chu: string;
  title?: string;
  /** lỗi của lần xử lý gần nhất */
  loi?: string | null;
  /** vị trí trong hàng của quy trình, 0 = đầu hàng */
  viTri: number | null;
}
export interface VideoGoc {
  khoa: string;
  ten: string;
  phan: Phan[];
  /** phần cần chú ý nhất: nhãn và ảnh bìa của thẻ lấy theo nó */
  chinh: Phan;
}
export interface NhomGoc {
  khoa: string;
  qt: QuyTrinhCho | null;
  ds: VideoGoc[];
}

/** nhóm duy nhất khi chưa đọc được hàng chờ của server: chưa biết video thuộc quy trình nào, đừng nói là không thuộc */
const CHUA_RO = "chua-ro";

const thamSoP = (key: string) => Number(new URLSearchParams(key.split("#")[0].split("?")[1] ?? "").get("p")) || null;

/** Các phần của một video (phần trên Bilibili `?p=`, mảnh máy chia `#p`) có cùng khoá này. */
export function khoaVideo(m: MucKho) {
  const k = m.key.split("#")[0];
  return (k.startsWith("bilibili.com/video/") ? k.split("?")[0] : k) || m.id;
}

/** Bỏ đuôi phần mà server ghép vào tên ("... p03 6-7季 (2/2)"; bản dịch "... (Phần 1 - 2/3)"): số phần đã có ở từng dòng. */
export const boDuoi = (t: string) =>
  t
    .replace(/\s*\((Phần [^()]*|\d+\/\d+)\)$/, "")
    .replace(/ p\d{2,}( .*)?$/, "")
    .trim() || t;

const luc = (t: number | null | undefined) => (t == null ? "" : t * 1000 <= Date.now() ? "sắp tới" : gio(t));

function trangThai(m: MucKho, cho: ChoXuLy | undefined): Omit<Phan, "m" | "ten"> {
  const v = cho?.video[m.id];
  const qt = cho?.quy_trinh.find((w) => w.id === v?.wf);
  const viTri = v?.vi_tri ?? null;
  const toi = !!qt?.luot_toi.includes(m.id);
  const khi = toi ? `Lượt tới ${luc(qt!.lan_toi)}`.trim() : viTri != null ? `Thứ ${viTri + 1}` : "";
  const ra = (loai: Loai, tone: Tone, chu: string, title?: string) => ({ loai, tone, chu, title, viTri, loi: m.flow?.status === "error" ? m.flow.error : null });
  if (m.archived) return ra("don", "idle", "Đã dọn", "Đã xoá file để lấy lại dung lượng, vẫn giữ link để quét kênh không tải lại");
  if (m.split_into?.length) return ra("xong", "idle", `Đã chia ${m.split_into.length} phần`);
  if (m.missing) return ra("loi", "err", "Mất file", "File video không còn trên đĩa");
  const s = m.flow?.status;
  if (s === "running") return ra("chay", "run", "Đang xử lý");
  if (s === "paused" && viTri == null) return ra("dung", "warn", "Tạm dừng", "Đang làm dở thì tạm dừng: bấm «Chạy tiếp» ở quy trình để làm tiếp, phần đã làm vẫn giữ");
  if (s === "error" && viTri == null) return ra("loi", "err", "Lỗi", "Đã hết số lần tự thử lại");
  if (s === "done" && viTri == null) return ra("xong", "ok", "Đã xử lý", "Thành phẩm đã có trong Kho (tab Thành phẩm)");
  if (!cho) return ra("hang", "accent", "Chờ xử lý");
  if (viTri == null) return ra("khong", "warn", v?.wf ? "Không vào hàng" : "Chưa có quy trình", v?.wf ? "Thuộc quy trình này nhưng không đủ điều kiện để nó lấy" : "Không quy trình nào lấy video này: mở video để gán quy trình, hoặc chọn rồi «Xử lý ở Chạy thủ công»");
  const them = s === "error" ? "Lần trước lỗi, sẽ tự thử lại" : s === "done" ? "Đã dựng xong, còn lưu hoặc cắt bản phụ" : s === "paused" ? "Bị cắt ngang, sẽ làm tiếp" : undefined;
  return ra(toi ? "luot_toi" : "hang", s === "error" ? "warn" : toi ? "run" : "idle", khi, them);
}

/** Gom các mục của tab Video gốc: quy trình → video → phần. `theoHang` = xếp theo thứ tự sẽ chạy, không thì giữ thứ tự server đã xếp. */
export function gomVideoGoc(items: MucKho[], cho: ChoXuLy | undefined, theoHang: boolean): NhomGoc[] {
  const nhom = new Map<string, Map<string, MucKho[]>>();
  for (const m of items) {
    const wf = cho?.video[m.id]?.wf ?? "";
    const videos = nhom.get(wf) ?? new Map<string, MucKho[]>();
    nhom.set(wf, videos);
    const k = khoaVideo(m);
    videos.set(k, [...(videos.get(k) ?? []), m]);
  }
  const ds = [...nhom.entries()].map(([wf, videos]): NhomGoc => {
    const v = [...videos.entries()].map(([khoa, cac]): VideoGoc => {
      const nhieu = cac.some((m) => m.nhieu_phan || thamSoP(m.key));
      const phan = cac
        .map((m) => ({ m, p: nhieu ? (m.nhieu_phan?.p ?? thamSoP(m.key) ?? 1) : null, manh: m.part_of }))
        .sort((a, b) => (a.p ?? 0) - (b.p ?? 0) || (a.manh?.so_phan ?? 0) - (b.manh?.so_phan ?? 0))
        .map(({ m, p, manh }): Phan => ({ m, ten: p ? `Phần ${p}${manh ? ` (${manh.so_phan}/${manh.tong})` : ""}` : manh ? `Phần ${manh.so_phan}/${manh.tong}` : null, ...trangThai(m, cho) }));
      const chinh = [...phan].sort((a, b) => THU_TU.indexOf(a.loai) - THU_TU.indexOf(b.loai) || (a.viTri ?? 1e9) - (b.viTri ?? 1e9))[0];
      const dich = phan.find((x) => x.m.flow?.title_vi)?.m.flow?.title_vi ?? phan.find((x) => x.m.ten_phim)?.m.ten_phim;
      const goc = dich ?? phan[0].m.title;
      return { khoa, ten: phan[0].ten ? boDuoi(goc) : goc, phan, chinh };
    });
    // "lượt tới" và "thứ N" cùng một hàng: xếp chung theo vị trí
    const hang = (x: VideoGoc) => (x.chinh.loai === "luot_toi" ? THU_TU.indexOf("hang") : THU_TU.indexOf(x.chinh.loai));
    if (theoHang) v.sort((a, b) => hang(a) - hang(b) || (a.chinh.viTri ?? 1e9) - (b.chinh.viTri ?? 1e9));
    return { khoa: !cho ? CHUA_RO : wf || "khac", qt: cho?.quy_trinh.find((w) => w.id === wf) ?? null, ds: v };
  });
  // Quy trình đang chạy, rồi quy trình sắp chạy trước; tạm dừng / không có lịch ở sau, video không thuộc quy trình nào ở cuối
  const hangNhom = (n: NhomGoc) => (!n.qt ? 3 : n.qt.dang_chay ? 0 : n.qt.lich ? 1 : 2);
  return ds.sort((a, b) => hangNhom(a) - hangNhom(b) || (a.qt?.lan_toi ?? Infinity) - (b.qt?.lan_toi ?? Infinity));
}

/** số thẻ hiện sẵn của mỗi quy trình (chia hết cho 2, 3, 4, 6 cột) */
const THE_HIEN = 12;
export const videoHien = (n: NhomGoc, moHet: Set<string>) => (moHet.has(n.khoa) ? n.ds : n.ds.slice(0, THE_HIEN));

/** Nhãn của quy trình ở tiêu đề nhóm và ở hàng mục lục. */
function nhanNhom(n: NhomGoc): { tone: Tone; chu: string; chay?: boolean; y?: string | null } {
  const qt = n.qt;
  if (n.khoa === CHUA_RO) return { tone: "idle", chu: "Chưa rõ thứ tự" };
  if (n.ds.every((v) => v.phan.every((p) => p.loai === "don"))) return { tone: "idle", chu: "Đã dọn hết" };
  if (!qt) return { tone: "warn", chu: "Không tự xử lý", y: "Mở video để gán vào một quy trình, hoặc chọn video rồi bấm «Xử lý ở Chạy thủ công»." };
  if (qt.dang_chay) return { tone: "run", chu: "Đang chạy", chay: true };
  if (qt.tam_dung) return { tone: "warn", chu: "Đang tạm dừng", y: "Lịch không chạy quy trình này cho tới khi bấm «Chạy tiếp»." };
  if (!qt.lich) return { tone: "warn", chu: "Chưa có lịch tự chạy", y: "Video ở đây chỉ chạy khi bấm tay." };
  if (!n.ds.some((v) => v.phan.some((p) => p.viTri != null))) return { tone: "idle", chu: "Không còn video chờ" };
  if (!qt.luot_toi.length) return { tone: "warn", chu: "Chưa lấy video mới", y: qt.ghi_chu };
  return { tone: "run", chu: `Lượt tới ${luc(qt.lan_toi)}`.trim(), y: qt.ghi_chu };
}

const tenNhom = (n: NhomGoc) => n.qt?.ten || (n.khoa === CHUA_RO ? "Mọi video gốc" : "Chưa thuộc quy trình nào");
const demPhan = (n: NhomGoc) => n.ds.reduce((t, v) => t + v.phan.length, 0);

/** Mục lục: mỗi quy trình còn mấy video và đang thế nào, bấm để cuộn tới nhóm đó. */
export function MucLucNhom({ nhom }: { nhom: NhomGoc[] }) {
  const tongVideo = nhom.reduce((t, n) => t + n.ds.length, 0);
  const tongPhan = nhom.reduce((t, n) => t + demPhan(n), 0);
  return (
    <Card className="mb-4 flex flex-wrap items-center gap-1.5 px-4 py-3 text-[12.5px] text-muted">
      <span className="mr-1">
        {so(tongVideo)} video{tongPhan > tongVideo && ` (${so(tongPhan)} phần)`}:
      </span>
      {nhom.map((n) => {
        const t = nhanNhom(n);
        return (
          <button
            key={n.khoa}
            type="button"
            onClick={() => document.getElementById(`nhom-${n.khoa}`)?.scrollIntoView({ behavior: "smooth", block: "start" })}
            title={`${tenNhom(n)}: ${t.chu}${t.y ? `\n${t.y}` : ""}\nBấm để cuộn tới`}
            className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2 text-[12px] text-fg hover:border-line-strong"
          >
            {tenNhom(n)} <span className="so text-subtle">{so(n.ds.length)}</span>
            <span className={cn("text-[11.5px]", t.tone === "idle" ? "text-subtle" : TONE_TEXT[t.tone])}>{t.chu}</span>
          </button>
        );
      })}
    </Card>
  );
}

interface ThaoTacThe {
  chon: Set<string>;
  /** số thứ tự chọn (thứ tự nối video), 0 = chưa chọn */
  thuTu: (id: string) => number;
  onChon: (ids: string[], on: boolean) => void;
  onMo: (id: string) => void;
}

export function NhomVideoGoc({ n, moHet, onMoHet, ...tt }: ThaoTacThe & { n: NhomGoc; moHet: Set<string>; onMoHet: () => void }) {
  const t = nhanNhom(n);
  const hien = videoHien(n, moHet);
  const soPhan = demPhan(n);
  const soCho = n.ds.reduce((x, v) => x + v.phan.filter((p) => p.viTri != null).length, 0);
  return (
    <section id={`nhom-${n.khoa}`} aria-label={tenNhom(n)} className="mb-7 scroll-mt-[110px] lg:scroll-mt-[72px]">
      <div className="mb-3 border-b border-line pb-2">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
          <h2 className="text-[14px] font-semibold">{tenNhom(n)}</h2>
          <Badge tone={t.tone} spin={t.chay}>
            {t.chu}
          </Badge>
          <span className="text-[12px] text-subtle">
            {so(n.ds.length)} video{soPhan > n.ds.length && ` (${so(soPhan)} phần)`}
            {soCho > 0 && (soCho === soPhan ? " chờ xử lý" : `, ${so(soCho)} ${soPhan > n.ds.length ? "phần" : "video"} chờ xử lý`)}
          </span>
          {n.qt && (
            <Link to={`/lich?tang=xu_ly&mo=${enc(n.qt.id)}`} title="Mở quy trình ở Việc lịch: chạy, tạm dừng, xếp thứ tự video" className="ml-auto inline-flex items-center gap-1 text-[12px] text-muted hover:text-accent">
              <ListOrdered className="size-3.5" /> Mở quy trình
            </Link>
          )}
        </div>
        {t.y && <p className="mt-1 text-[11.5px] text-subtle">{t.y}</p>}
      </div>
      <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6">
        {hien.map((v) => (
          <TheVideoGoc key={v.khoa} v={v} {...tt} />
        ))}
      </div>
      {hien.length < n.ds.length && (
        <div className="mt-3 text-center">
          <Button size="xs" onClick={onMoHet}>
            Xem thêm {so(n.ds.length - hien.length)} video của {tenNhom(n)}
          </Button>
        </div>
      )}
    </section>
  );
}

const BIEU_TUONG: Partial<Record<Tone, typeof Clock>> = { ok: CircleCheck, run: Clock, warn: TriangleAlert, err: TriangleAlert };
/** số phần hiện sẵn trên thẻ, nhiều hơn thì bấm mới hiện */
const PHAN_HIEN = 4;

function TheVideoGoc({ v, chon, thuTu, onChon, onMo }: ThaoTacThe & { v: VideoGoc }) {
  const [moHet, setMoHet] = useState(false);
  const { chinh, phan } = v;
  const m = chinh.m;
  const ids = phan.map((p) => p.m.id);
  const daChon = ids.filter((id) => chon.has(id)).length;
  const nhieu = phan.length > 1;
  const hien = moHet ? phan : phan.slice(0, PHAN_HIEN);
  const coLoi = phan.find((p) => p.loi);
  return (
    <Card as="article" className={cn("relative flex flex-col overflow-hidden transition-colors hover:border-line-strong", daChon > 0 && "border-accent/60 ring-1 ring-accent/30")}>
      <label className="absolute top-1.5 right-1.5 z-10 flex h-6 min-w-6 items-center justify-center gap-1 rounded-md bg-black/60 px-1" title={nhieu ? `Chọn cả ${phan.length} phần của video này` : "Chọn để thao tác hàng loạt (thứ tự chọn là thứ tự nối)"}>
        {daChon > 0 && <span className="so text-[10.5px] font-semibold text-white">{nhieu ? `${daChon}/${phan.length}` : thuTu(m.id)}</span>}
        <input
          type="checkbox"
          className="accent-[var(--btn)]"
          checked={daChon === ids.length}
          ref={(el) => {
            if (el) el.indeterminate = daChon > 0 && daChon < ids.length;
          }}
          onChange={(e) => onChon(ids, e.target.checked)}
          aria-label={nhieu ? `Chọn cả ${phan.length} phần: ${v.ten}` : `Chọn ${v.ten}`}
        />
      </label>
      <AnhThe m={m} onMo={() => onMo(m.id)} dai={phan.reduce((t, p) => t + (p.m.duration ?? 0), 0)} trai={nhieu && <NhanAnh title="Các phần của cùng một video đang có ở tab này">{phan.length} phần</NhanAnh>} />
      <div className="flex flex-1 flex-col gap-1.5 p-3">
        <button type="button" onClick={() => onMo(m.id)} className="line-clamp-2 text-left text-[12.5px] leading-[18px] font-medium text-fg hover:text-accent-fg" title={`${v.ten}\n${m.title}`}>
          {v.ten}
        </button>
        <div className="truncate text-[11.5px] text-subtle" title={`${m.platform} · ${m.channel}`}>
          {!nhieu && chinh.ten && `${chinh.ten} · `}
          {m.platform} · {m.channel}
        </div>
        <div className="flex flex-wrap items-center gap-1 pt-1">
          <Badge tone={chinh.tone} spin={chinh.loai === "chay"} title={[nhieu && chinh.ten, chinh.title].filter(Boolean).join(": ") || undefined}>
            {/* còn xếp hàng thì từng dòng bên dưới đã ghi số, nhãn chỉ nói phần sớm nhất; việc cần chú ý thì nói rõ phần nào */}
            {chinh.loai === "hang" ? (chinh.viTri == null ? chinh.chu : `${chinh.chu} trong hàng`) : nhieu && chinh.ten && chinh.loai !== "luot_toi" && chinh.loai !== "xong" ? `${chinh.ten}: ${chinh.chu}` : chinh.chu}
          </Badge>
          <span className="so ml-auto text-[11px] text-subtle">{dungLuong(phan.reduce((t, p) => t + (p.m.size || 0), 0))}</span>
        </div>
        {coLoi && (
          <p className="line-clamp-2 text-[11.5px] leading-4 text-err" title={coLoi.loi ?? undefined}>
            {nhieu && coLoi.ten ? `${coLoi.ten}: ` : ""}
            {coLoi.loi}
          </p>
        )}
        {nhieu && (
          <ul className="divide-y divide-line rounded-md border border-line">
            {hien.map((p) => {
              const Icon = BIEU_TUONG[p.tone] ?? CircleDashed;
              const so_ = thuTu(p.m.id);
              return (
                <li key={p.m.id} className={cn("flex items-stretch", so_ > 0 && "bg-accent-soft")}>
                  <button
                    type="button"
                    onClick={() => onMo(p.m.id)}
                    title={`${p.m.title}\n${dongHo(p.m.duration)} · ${dungLuong(p.m.size)}${p.title ? `\n${p.title}` : ""}\nBấm để mở phần này`}
                    className="flex min-w-0 flex-1 items-center gap-1.5 py-1.5 pl-2 text-left text-[11.5px] leading-4 hover:bg-surface-2"
                  >
                    {p.loai === "chay" ? <Xoay nho /> : <Icon className={cn("size-3 shrink-0", TONE_TEXT[p.tone])} aria-hidden />}
                    <span className="min-w-0 truncate font-medium text-fg">{p.ten ?? "Cả video"}</span>
                    <span className={cn("ml-auto whitespace-nowrap", p.tone === "idle" ? "text-muted" : TONE_TEXT[p.tone])}>{p.chu}</span>
                  </button>
                  <label className="flex min-w-7 cursor-pointer items-center justify-center gap-1 px-1.5 hover:bg-surface-2" title="Chọn phần này (thứ tự chọn là thứ tự nối)">
                    {so_ > 0 && <span className="so text-[10.5px] font-semibold text-accent-fg">{so_}</span>}
                    <input type="checkbox" className="accent-[var(--btn)]" checked={so_ > 0} onChange={(e) => onChon([p.m.id], e.target.checked)} aria-label={`Chọn ${p.ten ?? "video"}: ${v.ten}`} />
                  </label>
                </li>
              );
            })}
            {phan.length > PHAN_HIEN && (
              <li>
                <button type="button" onClick={() => setMoHet((x) => !x)} aria-expanded={moHet} className="flex w-full items-center gap-1 px-2 py-1 text-[11.5px] text-muted hover:text-fg">
                  <ChevronDown className={cn("size-3 transition-transform", moHet && "rotate-180")} />
                  {moHet ? "Thu gọn" : `Xem thêm ${phan.length - PHAN_HIEN} phần`}
                </button>
              </li>
            )}
          </ul>
        )}
        <div className="mt-auto flex items-center gap-1.5 text-[11px] text-subtle">
          <span className="truncate">Thêm {gio(m.added_at)}</span>
          {!nhieu && !m.missing && (
            <Link to={`/chinh-sua?lib=${m.id}`} className="ml-auto inline-flex items-center gap-1 whitespace-nowrap text-muted hover:text-accent">
              <Scissors className="size-3" /> Sửa
            </Link>
          )}
          {m.flow && (
            <Link to={`/ket-qua?id=${m.id}`} title={nhieu ? `Các bước đã chạy của ${chinh.ten}` : "Các bước đã chạy"} className={cn("inline-flex items-center gap-1 text-muted hover:text-accent", (nhieu || m.missing) && "ml-auto")}>
              <ListChecks className="size-3" /> Bước
            </Link>
          )}
        </div>
      </div>
    </Card>
  );
}
