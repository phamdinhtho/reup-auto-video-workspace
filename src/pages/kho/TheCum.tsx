// Thẻ CỤM của Kho (tab Thành phẩm / Hoàn thành / Đã đăng đủ): một thẻ cho video gốc và mọi bản của nó (video dài, Shorts, bản Facebook), mỗi bản một dòng
// ghi đã lên đâu hoặc còn chờ gì. Tách khỏi pages/Kho.tsx 16/12/2026; quy tắc và lý do ở autoreup-web/MEMORY.md (mục "Thẻ Hoàn thành ghi từng bản", "Tab Thành phẩm: mỗi video một thẻ").
import { useState } from "react";
import { Link } from "react-router";
import { ChevronDown, ChevronRight, CircleCheck, CircleDashed, Clock, ListChecks, Scissors, Send, ShieldAlert, ShieldCheck, TriangleAlert } from "lucide-react";
import type { KiemThanhPham, KqNenTang, MucKho, TabKho } from "@/api/types";
import { cn } from "@/lib/cn";
import { dungLuong, gio } from "@/lib/format";
import { Badge, Button, Card, Xoay } from "@/components/ui/core";
import { TONE_TEXT, type Tone } from "@/components/ui/tone";
import { AnhThe, NhanAnh } from "./AnhThe";

export const PUB: Record<string, { nhan: string; tone: Tone }> = {
  sent: { nhan: "Đang đăng", tone: "run" },
  partial: { nhan: "Đăng một phần", tone: "warn" },
  published: { nhan: "Đã đăng", tone: "ok" },
  error: { nhan: "Đăng lỗi", tone: "err" },
};

/** Khoá cụm của một mục: thành phẩm thuộc cụm của video gốc của nó. */
export const khoaCum = (m: MucKho) => (m.product && m.source_id ? m.source_id : m.id);
export const demCum = (items: MucKho[]) => new Set(items.map(khoaCum)).size;

export const TEN_NT: Record<string, string> = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
export const NHAN_KQ: Record<KqNenTang, string> = { co: "đã lên", khong_thay: "không thấy bài", chua_cong_khai: "chưa công khai", khong_kiem: "không kiểm được" };

/** Kết quả kiểm bài đã đăng THẬT trên nền tảng của một cụm Hoàn thành (`/api/kiem-bai-dang`, kết quả theo từng thành phẩm). */
export interface KiemCum {
  tt: "du" | "thieu" | "chua";
  /** từng dòng: nền tảng (nơi đăng): kết quả */
  dong: string[];
  /** tên các nền tảng chưa ổn, để ghi gọn trên nhãn */
  thieuNt: string[];
  /** thành phẩm đầu tiên chưa đủ: nút "Đăng lại" mở đúng thành phẩm này */
  tpThieu?: string;
  luc?: number;
}
export function kiemCum(cacTp: MucKho[], kq: Record<string, KiemThanhPham>): KiemCum {
  if (!cacTp.length) return { tt: "thieu", dong: ["Không có thành phẩm nào để kiểm bài đăng"], thieuNt: [] };
  const ds = cacTp.map((tp) => ({ tp, x: kq[tp.id] }));
  // Có bản đã kiểm mà thiếu bài thì báo thiếu ngay, dù bản khác chưa kiểm (không để chữ "Chưa kiểm" che mất lỗi cần đăng lại)
  if (ds.some((d) => !d.x) && !ds.some((d) => d.x && !d.x.du)) return { tt: "chua", dong: ["Chưa kiểm bài trên nền tảng"], thieuNt: [] };
  const luc = Math.min(...ds.map((d) => d.x?.luc ?? Infinity));
  const thieu = new Set<string>();
  const dong: string[] = [];
  let tpThieu: string | undefined;
  for (const { tp, x } of ds) {
    if (!x) {
      dong.push(`${tenBan(tp)}: chưa kiểm`);
      continue;
    }
    const nt = Object.entries(x.nen_tang);
    // Cụm nhiều bản (video dài, Shorts, bản Facebook) thì ghi dòng nào của bản nào, không thì các dòng "YouTube / Facebook" lẫn vào nhau
    const ban = ds.length > 1 ? `${tenBan(tp)} · ` : "";
    if (!x.du && !tpThieu) tpThieu = tp.id;
    if (!nt.length) dong.push(ban + (x.ghi_chu || "Không biết thành phẩm này phải đăng ở đâu"));
    for (const [k, v] of nt) {
      if (v.kq !== "co") thieu.add(TEN_NT[k] ?? k);
      // "không thấy bài": chi tiết của server đã nói rõ vì sao (chưa ghi nhận đăng, chưa có bản rút gọn...)
      const kq = v.kq === "khong_thay" && v.chi_tiet ? v.chi_tiet : v.kq === "co" && ytRieng(tp, k) ? "đã lên (Riêng tư)" : `${NHAN_KQ[v.kq]}${v.kq !== "co" && v.chi_tiet ? `, ${v.chi_tiet}` : ""}`;
      dong.push(`${ban}${TEN_NT[k] ?? k}${v.ten_noi ? ` (${v.ten_noi})` : ""}: ${kq}`);
    }
  }
  return { tt: ds.every((d) => d.x?.du) ? "du" : "thieu", dong, thieuNt: [...thieu], tpThieu, luc };
}

/** Bài YouTube của bản này đăng ở chế độ Riêng tư (người dùng chọn lúc đăng, 12/12/2026). */
export const ytRieng = (m: MucKho, nt: string) => nt === "youtube" && m.publish?.dang?.youtube?.hien_thi === "rieng_tu";
/** Thứ tự các bản trên thẻ của một video: bản dài, Shorts, bản Facebook, bản phụ khác. */
export const hangBan = (m: MucKho) => (m.shorts ? 1 : m.phu === "fb_ngan" ? 2 : m.phu ? 3 : 0);
export const tenBan = (m: MucKho) => (m.shorts ? "Shorts" : m.phu === "fb_ngan" ? "Bản Facebook" : m.phu ? "Bản phụ" : "Video dài");
/**
 * Tình trạng của một bản chờ đăng, xếp theo mức cần chú ý: chan = không tự đăng được, dang = đang đăng / vừa xếp, luot_toi = lượt tới sẽ đăng,
 * hang = còn xếp sau (hoặc chờ video dài), tay = không việc đăng nào lo, xong = đã đăng đủ, lượt tới mới chuyển sang Hoàn thành.
 */
export type LoaiCho = "chan" | "dang" | "luot_toi" | "hang" | "tay" | "xong";
export const THU_TU_CHO: LoaiCho[] = ["chan", "dang", "luot_toi", "hang", "tay", "xong"];

/** Một bản (video dài, Shorts, bản Facebook) của video trong thẻ cụm: đã lên đâu, hoặc còn chờ gì và bao giờ đăng. */
export interface BanCum {
  m: MucKho;
  tone: Tone;
  chu: string;
  title?: string;
  /** bản CHƯA Hoàn thành (chờ đăng): còn bản này thì video chưa vào «Dọn dẹp» */
  cho?: LoaiCho;
  /** không mời đăng sớm: đã vào hàng đăng, đã đăng đủ, mất file, hoặc phải chờ video dài lên trước */
  khongSom?: boolean;
  /** giờ của lượt đăng tới ("11:21"), chỉ khi `cho` = luot_toi */
  luc?: string;
}
export const BIEU_TUONG_BAN: Partial<Record<Tone, typeof Clock>> = { ok: CircleCheck, run: Clock, warn: TriangleAlert, err: TriangleAlert };
/** số bản hiện sẵn trên thẻ, nhiều hơn thì bấm mới hiện */
export const BAN_HIEN = 4;

/** Dòng trạng thái của một bản ĐÃ Hoàn thành, theo lần kiểm bài gần nhất. */
export function banDaDang(m: MucKho, kq: Record<string, KiemThanhPham>): BanCum {
  const k = kiemCum([m], kq);
  if (k.tt === "chua") return { m, tone: "idle", chu: "Chưa kiểm bài đăng" };
  if (k.tt === "thieu") return { m, tone: "err", chu: k.thieuNt.length ? `Thiếu ${k.thieuNt.join(", ")}` : "Chưa đủ bài đăng", title: k.dong.join("\n") };
  return { m, tone: "ok", chu: `Đã lên ${Object.keys(kq[m.id].nen_tang).map((n) => (TEN_NT[n] ?? n) + (ytRieng(m, n) ? " (Riêng tư)" : "")).join(", ")}`, title: `${k.dong.join("\n")}\nKiểm lúc ${gio(k.luc)}` };
}

/** Ô chọn từng bản (tab Thành phẩm: nối, chia, xoá làm theo từng bản chứ không theo video). */
export interface ChonBan {
  /** số thứ tự chọn, 0 = chưa chọn */
  thuTu: (id: string) => number;
  dat: (id: string, on: boolean) => void;
}

/** Các bản của video trong thẻ cụm, mỗi bản một dòng; bấm để mở bản đó. Bản có tên khác tên thẻ (Shorts có tiêu đề riêng) thì ghi thêm tên. */
export function DanhSachBan({ ban, tenThe, chon, onMoId }: { ban: BanCum[]; tenThe: string; chon?: ChonBan; onMoId: (id: string) => void }) {
  const [moHet, setMoHet] = useState(false);
  const hien = moHet ? ban : ban.slice(0, BAN_HIEN);
  return (
    <ul className="divide-y divide-line rounded-md border border-line">
      {hien.map(({ m, tone, chu, title, cho }) => {
        const Icon = BIEU_TUONG_BAN[tone] ?? CircleDashed;
        const thuTu = chon?.thuTu(m.id) ?? 0;
        return (
          <li key={m.id} className={cn("flex items-stretch", thuTu > 0 && "bg-accent-soft")}>
            <button type="button" onClick={() => onMoId(m.id)} title={`${m.title}${title ? `\n${title}` : ""}\nBấm để mở bản này`} className="flex min-w-0 flex-1 items-start gap-1.5 px-2 py-1.5 text-left text-[11.5px] leading-4 hover:bg-surface-2">
              {cho === "dang" ? <Xoay nho /> : <Icon className={cn("mt-px size-3.5 shrink-0", TONE_TEXT[tone])} aria-hidden />}
              <span className="min-w-0 flex-1">
                <span className="block truncate text-muted">
                  <span className="font-medium text-fg">{tenBan(m)}</span>
                  {m.title !== tenThe && ` · ${m.title}`}
                </span>
                <span className={cn("line-clamp-3", tone === "warn" || tone === "err" ? TONE_TEXT[tone] : "text-muted")}>{chu}</span>
              </span>
              {!chon && <ChevronRight className="mt-px size-3 shrink-0 text-subtle" aria-hidden />}
            </button>
            {chon && cho && (
              <label className="flex min-w-8 cursor-pointer items-center justify-center gap-1 px-2 hover:bg-surface-2" title="Chọn bản này để nối, chia hoặc xoá (thứ tự chọn là thứ tự nối)">
                {thuTu > 0 && <span className="so text-[10.5px] font-semibold text-accent-fg">{thuTu}</span>}
                <input type="checkbox" className="accent-[var(--btn)]" checked={thuTu > 0} onChange={(e) => chon.dat(m.id, e.target.checked)} aria-label={`Chọn ${tenBan(m)}: ${m.title}`} />
              </label>
            )}
          </li>
        );
      })}
      {ban.length > BAN_HIEN && (
        <li>
          <button type="button" onClick={() => setMoHet((x) => !x)} aria-expanded={moHet} className="flex w-full items-center gap-1 px-2 py-1 text-[11.5px] text-muted hover:text-fg">
            <ChevronDown className={cn("size-3 transition-transform", moHet && "rotate-180")} />
            {moHet ? "Thu gọn" : `Xem thêm ${ban.length - BAN_HIEN} bản`}
          </button>
        </li>
      )}
    </ul>
  );
}

/** Tab Thành phẩm / Hoàn thành / Chờ dọn: một thẻ cho cả CỤM (các bản của cùng một video gốc). */
export interface Cum {
  /** mọi bản của video, kể cả bản còn chờ đăng (nằm ở tab Thành phẩm): mỗi bản một dòng trên thẻ */
  ban: BanCum[];
  /** tab Thành phẩm: nhãn của cả video theo bản cần chú ý nhất, và ô chọn từng bản thay cho ô chọn ở góc thẻ */
  nhan?: { tone: Tone; chu: string };
  loai?: LoaiCho;
  chonBan?: ChonBan;
  size: number;
  onDon?: () => void;
  kiem?: KiemCum;
  /** kiểm bài đã đăng của RIÊNG video này trên các nền tảng (12/12/2026, người dùng: "mỗi video thêm nút kiểm tra bài đăng ... để user chủ động tự xử lý") */
  onKiem?: () => void;
  /** video này đang được kiểm, hoặc đang chờ lượt kiểm kế tiếp */
  dangKiem?: "chay" | "cho";
  /** server chưa cho dọn cụm này dù không còn bản nào chờ đăng (video gốc chưa ở trạng thái Đã xử lý) */
  chuaDonDuoc?: boolean;
  /** tab Chờ dọn: lúc việc tự dọn sẽ dọn cụm này (mốc Hoàn thành muộn nhất + số ngày của việc), ms; không có việc tự dọn nào bật thì không có */
  hanDon?: number;
}

export function TheVideo({
  m,
  tab,
  chon,
  thuTu,
  onChon,
  onMo,
  onMoId,
  cum,
}: {
  m: MucKho;
  tab: TabKho;
  chon: boolean;
  thuTu: number;
  onChon: (on: boolean) => void;
  onMo: () => void;
  /** mở hộp chi tiết của một mục khác (thành phẩm trong cụm) */
  onMoId: (id: string) => void;
  cum?: Cum;
}) {
  const banCho = cum?.ban.filter((b) => b.cho) ?? [];
  const dangSom = banCho.find((b) => !b.khongSom);
  const p = m.publish ? PUB[m.publish.status] : null;
  return (
    <Card as="article" className={cn("group relative flex flex-col overflow-hidden transition-colors hover:border-line-strong", chon && "border-accent/60 ring-1 ring-accent/30")}>
      {!cum?.chonBan && (
        <label className="absolute top-1.5 right-1.5 z-10 flex h-6 min-w-6 items-center justify-center gap-1 rounded-md bg-black/60 px-1" title="Chọn để thao tác hàng loạt (thứ tự chọn là thứ tự nối)">
          {chon && thuTu > 0 && <span className="so text-[10.5px] font-semibold text-white">{thuTu}</span>}
          <input type="checkbox" className="accent-[var(--btn)]" checked={chon} onChange={(e) => onChon(e.target.checked)} aria-label={`Chọn ${m.title}`} />
        </label>
      )}
      <AnhThe
        m={m}
        onMo={onMo}
        trai={
          !m.split_into?.length &&
          (m.archived ? <NhanAnh title="Đã xoá file để lấy lại dung lượng, vẫn giữ link để quét kênh không tải lại">Đã dọn</NhanAnh> : m.missing && <NhanAnh do>Mất file</NhanAnh>)
        }
      />
      <div className="flex flex-1 flex-col gap-1.5 p-3">
        <button type="button" onClick={onMo} className="line-clamp-2 text-left text-[12.5px] leading-[18px] font-medium text-fg hover:text-accent-fg" title={m.title}>
          {m.title}
        </button>
        <div className="truncate text-[11.5px] text-subtle" title={`${m.platform} · ${m.channel}`}>
          {tab === "product" && m.product ? m.product : `${m.platform} · ${m.channel}`}
        </div>
        <div className="mt-auto flex flex-wrap items-center gap-1 pt-1">
          {/* thẻ cụm: loại bản và tình trạng đăng đã ghi ở từng dòng bên dưới */}
          {!cum && m.shorts && <Badge tone="accent">Shorts</Badge>}
          {!cum && m.phu === "fb_ngan" && <Badge tone="accent">Bản Facebook</Badge>}
          {!cum && p && <Badge tone={p.tone}>{p.nhan}</Badge>}
          {cum?.nhan && (
            <Badge tone={cum.nhan.tone}>{cum.nhan.chu}</Badge>
          )}
          {m.part_of && <Badge tone="idle">Phần {m.part_of.so_phan}/{m.part_of.tong}</Badge>}
          {m.nhieu_phan && (
            <Badge tone="idle" title={`Phần ${m.nhieu_phan.p} trong ${m.nhieu_phan.tong} phần của video này trên Bilibili; các phần còn thiếu được tự lấy khi quét kênh`}>
              P{m.nhieu_phan.p}/{m.nhieu_phan.tong}
            </Badge>
          )}
          {m.trung_voi && (
            <Badge tone="warn" title={`${m.excluded_ly_do || "Trùng nội dung với phần đã có trong Kho"}. Không tải. Muốn lấy: dán link của phần này có ?p=N vào Kho.`}>
              Trùng nội dung
            </Badge>
          )}
          {cum &&
            !cum.nhan &&
            !m.archived &&
            (banCho.length > 0 && cum.kiem?.tt !== "thieu" ? (
              <Badge tone={banCho.find((b) => b.tone === "err" || b.tone === "warn")?.tone ?? "run"} title="Mọi bản của video phải đăng xong thì video mới vào «Dọn dẹp»: dọn là xoá luôn file của bản chưa đăng.">
                <Clock className="size-3" /> Chờ đăng {[...new Set(banCho.map((b) => tenBan(b.m)))].join(" + ")}
              </Badge>
            ) : !cum.kiem ? null : cum.kiem.tt === "du" ? (
              <Badge tone="ok" title={`${cum.kiem.dong.join("\n")}\nKiểm lúc ${gio(cum.kiem.luc)}`}>
                <ShieldCheck className="size-3" /> Đã lên đủ nền tảng
              </Badge>
            ) : cum.kiem.tt === "thieu" ? (
              <Badge tone="err" title={cum.kiem.dong.join("\n")}>
                <ShieldAlert className="size-3" /> {cum.kiem.thieuNt.length ? `Thiếu: ${cum.kiem.thieuNt.join(", ")}` : "Chưa đủ bài đăng"}
              </Badge>
            ) : (
              <Badge tone="idle" title="Chưa kiểm bài trên nền tảng: bấm «Kiểm tra bài đăng» ở thẻ này. Việc dọn tự động sẽ kiểm trước khi dọn.">
                Chưa kiểm bài đăng
              </Badge>
            ))}
          <span className="so ml-auto text-[11px] text-subtle">{dungLuong(cum ? cum.size : m.size)}</span>
        </div>
        {!!cum?.ban.length && <DanhSachBan ban={cum.ban} tenThe={m.title} chon={cum.chonBan} onMoId={onMoId} />}
        {cum?.kiem?.tt === "thieu" && !m.archived && (
          <div className="space-y-1 rounded-md border border-err/30 bg-err/5 px-2 py-1.5 text-[11.5px] leading-4">
            {cum.kiem.dong.map((d, i) => (
              <div key={i} className={cn(d.includes(": đã lên") ? "text-subtle" : "text-err")}>
                {d}
              </div>
            ))}
            <div className="text-subtle">Sẽ KHÔNG được tự dọn cho tới khi lần kiểm sau thấy đủ bài.</div>
            {cum.kiem.tpThieu && (
              <Button size="xs" variant="secondary" className="mt-1 w-full" icon={<Send className="size-3" />} onClick={() => onMoId(cum.kiem!.tpThieu!)}>
                Mở thành phẩm để đăng lại
              </Button>
            )}
          </div>
        )}
        {cum?.kiem?.tt === "du" && cum.chuaDonDuoc && !banCho.length && !m.archived && (
          <div className="text-[11.5px] text-subtle">Chưa vào «Dọn dẹp»: video gốc chưa ở trạng thái Đã xử lý.</div>
        )}
        {dangSom && (
          <Button size="xs" variant="secondary" className="w-full" icon={<Send className="size-3 shrink-0" />} onClick={() => onMoId(dangSom.m.id)} title="Mở bản này để đăng ngay, không đợi tới lượt. Mở ra chưa đăng gì, còn bước xác nhận.">
            Mở {tenBan(dangSom.m)} để {dangSom.cho === "chan" ? "xem lại" : "đăng sớm"}
          </Button>
        )}
        {cum?.hanDon != null && (
          <div className="text-[11.5px] text-subtle" title="Mốc là lúc thành phẩm cuối cùng của video vào Hoàn thành, cộng số ngày của việc «Dọn video Hoàn thành». Việc dọn kiểm lại bài trên nền tảng trước khi dọn.">
            {cum.hanDon <= Date.now() ? "Đến hạn: việc tự dọn sẽ dọn ở lần chạy tới" : `Tự dọn từ ${gio(cum.hanDon / 1000)}`}
          </div>
        )}
        {cum?.onKiem && (
          <Button
            size="xs"
            className="w-full"
            icon={cum.dangKiem === "chay" ? <Xoay nho /> : <ShieldCheck className="size-3" />}
            disabled={!!cum.dangKiem}
            onClick={cum.onKiem}
            title="Mở YouTube / TikTok Studio / Facebook để xem bài của riêng video này đã lên chưa (chỉ xem, không đăng hay dọn gì)"
          >
            {cum.dangKiem === "chay" ? "Đang kiểm..." : cum.dangKiem === "cho" ? "Chờ kiểm" : !cum.kiem || cum.kiem.tt === "chua" ? "Kiểm tra bài đăng" : "Kiểm tra lại"}
          </Button>
        )}
        {cum?.onDon && (
          <Button size="xs" variant="danger" className="w-full" onClick={cum.onDon} title="Xoá file video gốc và mọi thành phẩm, giữ link để quét kênh không tải lại">
            Dọn (giữ link)
          </Button>
        )}
        <div className="flex items-center gap-1.5 text-[11px] text-subtle">
          <span className="truncate">Thêm {gio(m.added_at)}</span>
          {!m.missing && !m.excluded && (
            <Link to={`/chinh-sua?lib=${m.id}`} className="ml-auto inline-flex items-center gap-1 whitespace-nowrap text-muted hover:text-accent">
              <Scissors className="size-3" /> Sửa
            </Link>
          )}
          {(m.flow || m.product) && (
            <Link to={`/ket-qua?id=${m.id}`} className={cn("inline-flex items-center gap-1 text-muted hover:text-accent", (m.missing || m.excluded) && "ml-auto")}>
              <ListChecks className="size-3" /> Bước
            </Link>
          )}
        </div>
      </div>
    </Card>
  );
}

