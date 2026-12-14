// Kho video: video gốc / thành phẩm / Hoàn thành / Chờ dọn / Loại bỏ (lọc nền tảng, kênh, trạng thái), cộng ba khu Danh sách phát, Link đã lưu, Dọn dẹp.
// Bấm một thẻ mở hộp xem video (features/kho/ChiTietKho.tsx: phát, so sánh với video gốc, đăng từng nơi, mọi thao tác của menu "⋯" cũ).
// Thanh chọn nhiều: loại bỏ / khôi phục / xoá thành phẩm / dọn Hoàn thành, nối (theo thứ tự chọn) và chia đều thành N phần.
// ?mo=<mã> mở thẳng một video (link "library.html?open=" của server đi qua chuyenLienKet).
import { useDeferredValue, useEffect, useRef, useState } from "react";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { Archive, ChevronDown, ChevronLeft, ChevronRight, CircleCheck, CircleDashed, Clock, Link2, ListChecks, ListVideo, Plus, RefreshCw, Scissors, Search, Send, ShieldAlert, ShieldCheck, Trash2, TriangleAlert } from "lucide-react";
import { del, enc, get, post, put } from "@/lib/api";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { khoa, useChoXuLy, useDang, useKho, useKiemBaiDang, useQuyTrinhNhe, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { HangChoDang, KiemThanhPham, KqNenTang, MucHangChoDang, MucKho, TabKho, TrangKho } from "@/api/types";
import { cn } from "@/lib/cn";
import { docLuu, ghiLuu } from "@/lib/clipboard";
import { dungLuong, gio, so } from "@/lib/format";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, Seg, Skeleton, Switch, Xoay } from "@/components/ui/core";
import { TONE_TEXT, type Tone } from "@/components/ui/tone";
import { ChiTietKho } from "@/features/kho/ChiTietKho";
import { NutTenPhim } from "@/features/kho/TenPhim";
import { ThemLink } from "@/features/kho/ThemLink";
import { DanhSachPhat, useSeries } from "./kho/DanhSachPhat";
import { LinkDaLuu } from "./kho/LinkDaLuu";
import { DonDep, useCanDon } from "./kho/DonDep";
import { cauDaLoaiBo } from "@/features/kho/kho-lib";
import { AnhThe, NhanAnh } from "./kho/AnhThe";
import { gomVideoGoc, MucLucNhom, NhomVideoGoc, videoHien } from "./kho/VideoGoc";

type Khu = TabKho | "series" | "links" | "don";
const TAB: { value: TabKho; label: string }[] = [
  { value: "source", label: "Video gốc" },
  { value: "product", label: "Thành phẩm" },
  { value: "completed", label: "Hoàn thành" },
  // 06/12/2026, người dùng: "thêm 1 tab nữa, nếu kiểm xong đã đăng đủ nền tảng và đưa vào đó. bên tab đó sẽ vào hàng đợi dọn dẹp"
  // 14/12/2026 gộp vào Dọn dẹp cho dễ dùng (hai tên gần giống nhau, người dùng hỏi "là cái nào"): không còn nút tab, chỉ mở từ Dọn dẹp để xem từng video
  { value: "cho_don", label: "Đã đăng đủ" },
  { value: "excluded", label: "Loại bỏ" },
];
const laTab = (k: string): k is TabKho => TAB.some((t) => t.value === k);
/** hai tab xem theo CỤM (video gốc + thành phẩm một thẻ): Hoàn thành và Chờ dọn */
const laTabCum = (t: TabKho) => t === "completed" || t === "cho_don";
const laKhu = (k: string): k is Khu => laTab(k) || k === "series" || k === "links" || k === "don";
/** giá trị hợp lệ của ?trang_thai= và ?xep= (khớp các nút / mục chọn bên dưới) */
const TRANG_THAI = new Set(["todo", "active", "done", "error"]);
const XEP = new Set(["added", "title", "duration", "size", "status"]);

const PUB: Record<string, { nhan: string; tone: Tone }> = {
  sent: { nhan: "Đang đăng", tone: "run" },
  partial: { nhan: "Đăng một phần", tone: "warn" },
  published: { nhan: "Đã đăng", tone: "ok" },
  error: { nhan: "Đăng lỗi", tone: "err" },
};

/** Khoá cụm của một mục: thành phẩm thuộc cụm của video gốc của nó. */
const khoaCum = (m: MucKho) => (m.product && m.source_id ? m.source_id : m.id);
const demCum = (items: MucKho[]) => new Set(items.map(khoaCum)).size;

const TEN_NT: Record<string, string> = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
const NHAN_KQ: Record<KqNenTang, string> = { co: "đã lên", khong_thay: "không thấy bài", chua_cong_khai: "chưa công khai", khong_kiem: "không kiểm được" };

/** Kết quả kiểm bài đã đăng THẬT trên nền tảng của một cụm Hoàn thành (`/api/kiem-bai-dang`, kết quả theo từng thành phẩm). */
interface KiemCum {
  tt: "du" | "thieu" | "chua";
  /** từng dòng: nền tảng (nơi đăng): kết quả */
  dong: string[];
  /** tên các nền tảng chưa ổn, để ghi gọn trên nhãn */
  thieuNt: string[];
  /** thành phẩm đầu tiên chưa đủ: nút "Đăng lại" mở đúng thành phẩm này */
  tpThieu?: string;
  luc?: number;
}
function kiemCum(cacTp: MucKho[], kq: Record<string, KiemThanhPham>): KiemCum {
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
const ytRieng = (m: MucKho, nt: string) => nt === "youtube" && m.publish?.dang?.youtube?.hien_thi === "rieng_tu";
/** Thứ tự các bản trên thẻ của một video: bản dài, Shorts, bản Facebook, bản phụ khác. */
const hangBan = (m: MucKho) => (m.shorts ? 1 : m.phu === "fb_ngan" ? 2 : m.phu ? 3 : 0);
const tenBan = (m: MucKho) => (m.shorts ? "Shorts" : m.phu === "fb_ngan" ? "Bản Facebook" : m.phu ? "Bản phụ" : "Video dài");
/**
 * Tình trạng của một bản chờ đăng, xếp theo mức cần chú ý: chan = không tự đăng được, dang = đang đăng / vừa xếp, luot_toi = lượt tới sẽ đăng,
 * hang = còn xếp sau (hoặc chờ video dài), tay = không việc đăng nào lo, xong = đã đăng đủ, lượt tới mới chuyển sang Hoàn thành.
 */
type LoaiCho = "chan" | "dang" | "luot_toi" | "hang" | "tay" | "xong";
const THU_TU_CHO: LoaiCho[] = ["chan", "dang", "luot_toi", "hang", "tay", "xong"];

/** Một bản (video dài, Shorts, bản Facebook) của video trong thẻ cụm: đã lên đâu, hoặc còn chờ gì và bao giờ đăng. */
interface BanCum {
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
const BIEU_TUONG_BAN: Partial<Record<Tone, typeof Clock>> = { ok: CircleCheck, run: Clock, warn: TriangleAlert, err: TriangleAlert };
/** số bản hiện sẵn trên thẻ, nhiều hơn thì bấm mới hiện */
const BAN_HIEN = 4;

/** Dòng trạng thái của một bản ĐÃ Hoàn thành, theo lần kiểm bài gần nhất. */
function banDaDang(m: MucKho, kq: Record<string, KiemThanhPham>): BanCum {
  const k = kiemCum([m], kq);
  if (k.tt === "chua") return { m, tone: "idle", chu: "Chưa kiểm bài đăng" };
  if (k.tt === "thieu") return { m, tone: "err", chu: k.thieuNt.length ? `Thiếu ${k.thieuNt.join(", ")}` : "Chưa đủ bài đăng", title: k.dong.join("\n") };
  return { m, tone: "ok", chu: `Đã lên ${Object.keys(kq[m.id].nen_tang).map((n) => (TEN_NT[n] ?? n) + (ytRieng(m, n) ? " (Riêng tư)" : "")).join(", ")}`, title: `${k.dong.join("\n")}\nKiểm lúc ${gio(k.luc)}` };
}

/** Ô chọn từng bản (tab Thành phẩm: nối, chia, xoá làm theo từng bản chứ không theo video). */
interface ChonBan {
  /** số thứ tự chọn, 0 = chưa chọn */
  thuTu: (id: string) => number;
  dat: (id: string, on: boolean) => void;
}

/** Các bản của video trong thẻ cụm, mỗi bản một dòng; bấm để mở bản đó. Bản có tên khác tên thẻ (Shorts có tiêu đề riêng) thì ghi thêm tên. */
function DanhSachBan({ ban, tenThe, chon, onMoId }: { ban: BanCum[]; tenThe: string; chon?: ChonBan; onMoId: (id: string) => void }) {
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
interface Cum {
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

function TheVideo({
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

/** Tab Thành phẩm: page Studio mặc định cho nút "Gửi sang Studio" và nút cập nhật trạng thái Studio (chỉ hiện khi Studio đang chạy). */
function HangStudio() {
  const toast = useToast();
  const qc = useQueryClient();
  const st = useQuery({
    queryKey: ["studio"],
    queryFn: ({ signal }) => get<{ reachable?: boolean; pages?: { slug: string; name?: string }[]; page?: string }>("/api/studio", signal),
    staleTime: 60_000,
    retry: false,
  });
  const [ban, setBan] = useState(false);
  if (!st.data?.reachable || !st.data.pages?.length) return null;
  return (
    <div className="flex items-center gap-2 text-[12px] text-muted">
      Page Studio
      <select
        className="o-nhap-nho"
        value={st.data.page ?? ""}
        onChange={async (e) => {
          try {
            await put("/api/studio", { page: e.target.value });
            toast(e.target.value ? "Đã chọn page Studio" : "Đã bỏ chọn page Studio", "ok");
          } catch {
            toast("Không lưu được page Studio", "err");
          }
          qc.invalidateQueries({ queryKey: ["studio"] });
        }}
      >
        <option value="">(chưa chọn)</option>
        {st.data.pages.map((p) => (
          <option key={p.slug} value={p.slug}>
            {p.name || p.slug}
          </option>
        ))}
      </select>
      <Button
        size="xs"
        icon={<RefreshCw className="size-3.5" />}
        loading={ban}
        onClick={async () => {
          setBan(true);
          try {
            const d = await post<{ updated: number; retried?: number; errors?: string[] }>("/api/studio/sync");
            toast(d.errors?.length ? `Studio: ${d.errors[0]}` : `Đã cập nhật ${d.updated} video${d.retried ? `, gửi lại ${d.retried}` : ""}`, d.errors?.length ? "warn" : "ok");
          } catch (e) {
            toast(e instanceof Error ? e.message : String(e), "err");
          }
          setBan(false);
          qc.invalidateQueries({ queryKey: ["kho"] });
        }}
      >
        Cập nhật trạng thái Studio
      </Button>
    </div>
  );
}

export function Kho() {
  const [sp, setSp] = useSearchParams();
  // Mọi bộ lọc nằm trên URL (người dùng 29/11/2026: "đưa các filter lên param url luôn") để tải lại trang, gửi link hay mở tab mới vẫn đúng chỗ:
  // ?tab= (THAM_SO_KHO.tab) &q= tìm tiêu đề &nen_tang= &kenh= &trang_thai= (chỉ tab Video gốc) &xep= &da_don=1 (hiện video đã dọn) &mo= (hộp chi tiết)
  // &quy_trinh= (mã quy trình, hoặc "khac" = không thuộc quy trình nào; 29/11/2026, người dùng: "cho lọc theo quy trình", "cái nào không có trong quy trình
  // thì ở mục khác"; server tính video nào thuộc quy trình nào: gán tay → quy trình đã xử lý → nguồn, thành phẩm theo quy trình ghi trên nó).
  // Ghi bằng `replace` như trang Kết quả: đổi bộ lọc không chồng thêm lịch sử trình duyệt. Giá trị lạ trên URL thì coi như không lọc.
  const datSp = (doi: Record<string, string | null>) => {
    const s = new URLSearchParams(sp);
    for (const [k, v] of Object.entries(doi)) {
      if (v) s.set(k, v);
      else s.delete(k);
    }
    setSp(s, { replace: true });
  };
  const t = sp.get("tab") ?? "";
  const khu: Khu = laKhu(t) ? t : "source";
  const tab: TabKho = laTab(khu) ? khu : "source";
  const platform = sp.get("nen_tang") ?? "";
  const channel = sp.get("kenh") ?? "";
  const status = TRANG_THAI.has(sp.get("trang_thai") ?? "") ? sp.get("trang_thai")! : "";
  // Tab Video gốc mặc định xếp theo thứ tự sẽ chạy nên "Mới thêm trước" của nó là một lựa chọn riêng (added); ở tab khác đó là mặc định
  const xep = XEP.has(sp.get("xep") ?? "") ? sp.get("xep")! : "";
  const sort = xep === "added" && khu !== "source" ? "" : xep;
  const quyTrinh = sp.get("quy_trinh") ?? "";
  const dsQt = useQuyTrinhNhe();
  // Ô tìm giữ chữ đang gõ ở state (gõ không giật), chữ đã ổn định mới ghi lên URL; URL đổi từ ngoài (bấm "Kho video" ở thanh bên) thì ô tìm theo URL.
  const qUrl = sp.get("q") ?? "";
  const [tim, setTim] = useState(qUrl);
  const q = useDeferredValue(tim.trim());
  useEffect(() => {
    if (q !== qUrl) datSp({ q: q || null });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);
  useEffect(() => {
    setTim((cu) => (cu.trim() === qUrl ? cu : qUrl));
  }, [qUrl]);
  const [limit, setLimit] = useState(48);
  // Video đã dọn (xoá file, giữ link) ẩn ở Video gốc và Hoàn thành, bật công tắc mới hiện; nhớ lựa chọn như bản cũ (quyết định 11/11/2026). URL có `da_don` thì theo URL,
  // không có thì theo lựa chọn đã nhớ và ghi lên URL cho link đầy đủ.
  const daDonUrl = sp.get("da_don");
  const hienDaDon = daDonUrl != null ? daDonUrl === "1" : docLuu("autoreup-web-kho-hien-da-don", false);
  useEffect(() => {
    if (daDonUrl == null && hienDaDon) datSp({ da_don: "1" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [daDonUrl]);
  const setHienDaDon = (v: boolean) => {
    ghiLuu("autoreup-web-kho-hien-da-don", v);
    datSp({ da_don: v ? "1" : null });
  };
  // Tab Video gốc lấy hết một lần (tối đa 500 mục) để các phần của cùng một video luôn nằm chung thẻ, mỗi quy trình tự hiện 12 thẻ đầu
  const gocTab = khu === "source";
  const kho = useKho({ tab, q, platform, channel, status: gocTab ? status : "", sort, limit: gocTab ? 500 : limit, cleaned: hienDaDon, quyTrinh });
  const choXl = useChoXuLy(gocTab);
  const [moNhom, setMoNhom] = useState<Set<string>>(new Set());
  const nhomGoc = gocTab && kho.data && !choXl.isPending ? gomVideoGoc(kho.data.items, choXl.data, !sort) : [];
  const series = useSeries();
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [soPhan, setSoPhan] = useState(2);
  const [them, setThem] = useState(false);
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const ids = [...chon];
  const mo = sp.get("mo");
  const datMo = (id: string | null) => datSp({ mo: id });
  const lam = async (fn: () => Promise<unknown>, ok: string | ((r: unknown) => string)) => {
    try {
      const r = await fn();
      toast(typeof ok === "function" ? ok(r) : ok, "ok");
      setChon(new Set());
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    for (const k of ["kho", "kho-ht-cum", "kho-don-hoan-thanh", "tang", "ket-qua", "dieu-phoi", "kho-don-loai-bo"]) qc.invalidateQueries({ queryKey: [k] });
  };
  // Dọn video Hoàn thành THEO CỤM (video gốc + mọi thành phẩm của nó): server nhận mã video gốc (`kho.clean_completed`), nên thẻ thành phẩm đang chọn
  // được quy về video gốc của nó; chỉ giữ mã server liệt kê là dọn được (GET /api/library/cleanup-completed), server vẫn tự kiểm lại từng mã.
  const cumTab = laTabCum(tab);
  const donQ = useQuery({
    queryKey: ["kho-don-hoan-thanh"],
    enabled: cumTab,
    queryFn: ({ signal }) => get<{ count: number; products: number; bytes: number; items: { id: string; title: string; size: number; products: number }[] }>("/api/library/cleanup-completed", signal),
    refetchInterval: 60_000,
  });
  const duocDon = new Map((donQ.data?.items ?? []).map((c) => [c.id, c]));
  // Kiểm bài đã đăng THẬT trên nền tảng (27/11/2026): chỉ cụm có MỌI thành phẩm đã thấy đủ bài mới vào "Dọn dẹp tất cả"
  const tt = useThaoTac();
  const tpTab = tab === "product";
  const kbd = useKiemBaiDang(cumTab || tpTab);
  const kqKiem = kbd.data?.ket_qua;
  const cumDaLenDu = (ma: string, soTp: number) => {
    const cua = Object.values(kqKiem ?? {}).filter((x) => x.nguon === ma);
    return soTp > 0 && cua.length >= soTp && cua.every((x) => x.du);
  };
  const donDuoc = (donQ.data?.items ?? []).filter((c) => cumDaLenDu(c.id, c.products));
  const lanKiem = Math.max(0, ...Object.values(kqKiem ?? {}).map((x) => x.luc));
  // Lần kiểm mới xong thì server chia lại hai tab Hoàn thành / Chờ dọn theo kết quả mới: tải lại danh sách và số trên tab
  const lanKiemTruoc = useRef(lanKiem);
  useEffect(() => {
    if (lanKiem !== lanKiemTruoc.current && lanKiemTruoc.current) for (const k of ["kho", "kho-ht-cum", "kho-don-hoan-thanh"]) qc.invalidateQueries({ queryKey: [k] });
    lanKiemTruoc.current = lanKiem;
  }, [lanKiem, qc]);
  // Việc lịch «Dọn video Hoàn thành» (tầng Lưu trữ) là thứ tự dọn tab Chờ dọn: hiện việc đang bật, số ngày và lần chạy tới
  const tang = useTang();
  const viecDon = (tang.data?.find((x) => x.tang === "luu_tru")?.viec ?? []).filter((v) => v.loai === "don_hoan_thanh");
  const viecDonBat = viecDon.filter((v) => v.bat);
  const soNgayDon = viecDonBat.length ? Math.min(...viecDonBat.map((v) => Number(v.tham_so.so_ngay ?? 1))) : null;
  const lanToiDon = viecDonBat.reduce<number | null>((n, v) => (v.lan_toi != null && (n == null || v.lan_toi < n) ? v.lan_toi : n), null);
  // Bản CÒN CHỜ ĐĂNG của các video ở Hoàn thành (12/12/2026, người dùng: "đã lên đủ nền tảng sao không nhảy qua chờ dọn"): chúng nằm ở tab Thành phẩm nên
  // trước đó thẻ chỉ nói "còn bản khác". Lấy kèm hàng chờ của đúng việc đăng sẽ đăng chúng để ghi bao giờ đăng / vì sao chưa.
  // Tab Thành phẩm cũng dùng danh sách ĐỦ này: thẻ luôn có mọi bản của video dù bộ lọc hay phân trang chỉ trúng một bản.
  const choDangQ = useQuery({
    queryKey: ["kho", "cho-dang"],
    enabled: tab === "completed" || tpTab,
    queryFn: ({ signal }) => get<TrangKho>("/api/library?tab=product&limit=500", signal),
    refetchInterval: 30_000,
  });
  const maGoc = new Set((kho.data?.items ?? []).filter((m) => !m.archived).map(khoaCum));
  const choDang = tab === "completed" || tpTab ? (choDangQ.data?.items ?? []).filter((m) => maGoc.has(khoaCum(m))) : [];
  const viecDang = (tang.data?.find((x) => x.tang === "studio")?.viec ?? []).filter(
    (v) => v.loai === "dang_thanh_pham" && (!v.tham_so.quy_trinh || choDang.some((m) => m.product === v.tham_so.quy_trinh)),
  );
  const hangDang = useQueries({
    queries: viecDang.map((v) => ({
      queryKey: khoa.hangChoDang(v.id),
      enabled: choDang.length > 0,
      queryFn: ({ signal }: { signal: AbortSignal }) => get<HangChoDang>(`/api/tang/studio/viec/${enc(v.id)}/hang-cho`, signal),
      refetchInterval: 30_000,
      retry: false,
    })),
  });
  const dangQ = useDang();
  const tpTheoMa = new Map((choDangQ.data?.items ?? []).map((m) => [m.id, m]));
  /** bản đã có bài ở MỌI nơi việc đăng nhắm tới: việc đăng bỏ qua nó (không đăng trùng, không tính vào số video mỗi lượt), chỉ chuyển sang Hoàn thành */
  const daDangDu = (x: MucHangChoDang) => {
    const p = tpTheoMa.get(x.id)?.publish;
    const co = Object.keys(p?.dang ?? {}).map((n) => `${TEN_NT[n] ?? n} ·`);
    return p?.status === "published" && x.dich.length > 0 && x.dich.every((noi) => co.some((n) => noi.startsWith(n)));
  };
  const banChoDang = (m: MucKho): BanCum => {
    const ra = (cho: LoaiCho, tone: Tone, chu: string, them?: Partial<BanCum>): BanCum => ({ m, tone, chu, cho, ...them });
    const viecCua = dangQ.data?.viec.filter((v) => v.ma_muc === m.id && !v.chay_thu) ?? [];
    const dangLam = viecCua.find((v) => v.trang_thai === "running");
    if (dangLam) return ra("dang", "run", `Đang đăng lên ${TEN_NT[dangLam.nen_tang] ?? dangLam.nen_tang}`, { title: dangLam.buoc, khongSom: true });
    if (viecCua.some((v) => v.trang_thai === "queued")) return ra("dang", "run", "Đã xếp hàng, sắp đăng", { khongSom: true });
    if (m.missing) return ra("chan", "err", "Mất file, không đăng được", { khongSom: true });
    const nhan = viecDang
      .flatMap((v, i) => {
        const hc = hangDang[i]?.data;
        const x = hc?.ds.find((y) => y.id === m.id);
        return hc && x && x.trang_thai !== "khong_noi" ? [{ v, x, hc, thu: hc.ds.filter((y) => y.trang_thai === "san_sang" && !daDangDu(y)).indexOf(x) + 1 }] : [];
      })
      .sort((a, b) => Number(b.v.bat) - Number(a.v.bat) || (a.v.lan_toi ?? Infinity) - (b.v.lan_toi ?? Infinity))[0];
    if (nhan) {
      const { v, x, hc, thu } = nhan;
      const daCo = Object.keys(m.publish?.dang ?? {}).map((n) => TEN_NT[n] ?? n);
      const title = [`Việc đăng «${v.ten}»: ${x.dich.join(", ")}`, daCo.length ? `Đã có bài trên ${daCo.join(", ")}` : "", m.publish?.error ? `Lần đăng trước lỗi: ${m.publish.error}` : ""].filter(Boolean).join("\n");
      if (daDangDu(x)) return ra("xong", "ok", `Đã đăng ${daCo.join(", ")}, ${v.bat ? "lượt đăng tới sẽ chuyển sang Hoàn thành" : "chưa chuyển sang Hoàn thành"}`, { title, khongSom: true });
      if (!v.bat) return ra("chan", "warn", "Việc đăng đang tắt", { title });
      if (x.trang_thai === "cho_video_dai") return ra("hang", "idle", "Đăng sau khi video dài lên YouTube", { title, khongSom: true });
      if (x.trang_thai !== "san_sang") return ra("chan", "warn", x.ly_do[0] ?? "Chưa đủ điều kiện đăng", { title });
      const luc = v.lan_toi == null ? "" : v.lan_toi * 1000 <= Date.now() ? "sắp tới" : gio(v.lan_toi);
      if (thu <= hc.limit) return ra("luot_toi", "run", luc ? `Tự đăng lượt tới: ${luc}` : "Tự đăng ở lượt tới", { title, luc });
      return ra("hang", "idle", `Thứ ${thu} trong hàng chờ đăng${luc ? `, lượt tới ${luc}` : ""}`, { title });
    }
    if (m.publish?.error) return ra("chan", "err", `Đăng lỗi: ${m.publish.error}`);
    // đăng xong rồi mà danh sách Kho chưa kịp tải lại
    if (viecCua.length && viecCua.every((v) => v.trang_thai === "done")) return ra("dang", "run", "Vừa đăng xong, đang cập nhật", { khongSom: true });
    // video nối / chia / chỉnh sửa tay, không thuộc quy trình nào: vốn không có việc đăng tự động
    if (!m.product) return ra("tay", "idle", "Không thuộc quy trình nào, đăng tay");
    // chưa tải xong, hoặc hàng chờ dài hơn phần server trả về (60 bản đầu): không kết luận là không việc nào nhận
    if (!tang.data || hangDang.some((h) => !h.data || h.data.tong > h.data.ds.length)) return ra("hang", "idle", "Chờ đăng");
    return ra("chan", "warn", "Chưa có việc đăng nào nhận bản này");
  };
  const donChon = [
    ...new Set(
      ids.map((id) => {
        const m = kho.data?.items.find((x) => x.id === id);
        return m?.product && m.source_id ? m.source_id : id;
      }),
    ),
  ]
    .filter((id) => duocDon.has(id))
    .map((id) => duocDon.get(id)!)
    .filter((c) => cumDaLenDu(c.id, c.products));
  // Chỉ video đã thấy đủ bài trên nền tảng mới dọn được (14/12/2026); server cũng kiểm lại và trả phần giữ nguyên ở `chua_dang_du`
  const donDep = async (cho: { id: string; size: number; products: number }[]) => {
    if (!cho.length) return;
    const bytes = cho.reduce((n, c) => n + (c.size || 0), 0);
    const sp = cho.reduce((n, c) => n + (c.products || 0), 0);
    const ok = await confirm({
      title: cho.length === 1 ? "Dọn video này?" : `Dọn ${cho.length} video?`,
      body: (
        <>
          <p>
            Xoá file {cho.length === 1 ? "video gốc" : `${cho.length} video gốc`} và {sp} thành phẩm, lấy lại khoảng {dungLuong(bytes)}. Giữ link để quét kênh không tải
            lại. Không khôi phục được.
          </p>
        </>
      ),
      confirm: "Dọn",
      danger: true,
    });
    if (!ok) return;
    try {
      let n = 0;
      let giai = 0;
      const giu: { title: string; ly_do: string }[] = [];
      for (let i = 0; i < cho.length; i += 400) {
        const r = await post<{ cleaned: number; freed: number; chua_dang_du?: { title: string; ly_do: string }[] }>("/api/library/cleanup-completed", { item_ids: cho.slice(i, i + 400).map((c) => c.id) });
        n += r.cleaned || 0;
        giai += r.freed || 0;
        giu.push(...(r.chua_dang_du ?? []));
      }
      if (n || !giu.length) toast(`Đã dọn ${n} video (kèm thành phẩm), lấy lại ${dungLuong(giai)}`, "ok");
      if (giu.length) toast(`Giữ nguyên ${giu.length} video chưa thấy đủ bài đăng. ${giu[0].title}: ${giu[0].ly_do}`, "err");
      setChon(new Set());
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    for (const k of ["kho", "kho-ht-cum", "kho-don-hoan-thanh", "tang", "ket-qua", "quan-tri", "gioi-han-kho"]) qc.invalidateQueries({ queryKey: [k] });
  };
  const thanhChon = chon.size > 0 && (
    <div className="sticky top-[60px] z-20 mb-3 flex flex-wrap items-center gap-2 rounded-lg border border-accent/40 bg-surface px-3 py-2">
      <span className="text-[12.5px]">Đã chọn {chon.size}</span>
      <Button
        size="xs"
        variant="ghost"
        onClick={() => setChon(new Set(gocTab ? nhomGoc.flatMap((n) => videoHien(n, moNhom)).flatMap((v) => v.phan.map((p) => p.m.id)) : (kho.data?.items ?? []).map((m) => m.id)))}
        title={gocTab ? "Chọn mọi phần của các thẻ đang hiện (không gồm thẻ còn ẩn sau «Xem thêm»)" : undefined}
      >
        Chọn cả trang
      </Button>
      {tab === "source" && (
        <>
          <Link to={`/chay-thu-cong?ids=${ids.slice(0, 50).join(",")}`} className="inline-flex h-7 items-center rounded-md border border-line px-2 text-[12px] text-muted hover:text-fg">
            Xử lý ở Chạy thủ công
          </Link>
          <Button
            size="xs"
            variant="danger"
            onClick={async () =>
              (await confirm({ title: `Loại bỏ ${chon.size} video gốc?`, body: "Xoá file video và dữ liệu đã xử lý, GIỮ link để lịch lấy video không tải lại. Video đang xử lý, đã có thành phẩm thì server bỏ qua. Khôi phục được ở tab Loại bỏ (tải lại từ link).", confirm: "Loại bỏ", danger: true })) &&
              lam(() => post("/api/library/exclude", { item_ids: ids }), cauDaLoaiBo)
            }
          >
            Loại bỏ
          </Button>
        </>
      )}
      {(tab === "source" || tab === "product") && (
        <>
          <span className="mx-1 h-5 w-px bg-line" />
          <Button
            size="xs"
            disabled={chon.size < 2}
            title="Nối các video đã chọn thành một video mới, theo thứ tự chọn (số trên thẻ). Kết quả vào nhóm AutoReup / Đã xử lý."
            onClick={() => lam(() => post("/api/library/join", { item_ids: ids }), `Đang nối ${ids.length} video, kết quả sẽ có trong nhóm AutoReup`)}
          >
            Nối {chon.size >= 2 ? chon.size : ""} video
          </Button>
          <span className="flex items-center gap-1 text-[12px] text-muted">
            Chia đều
            <input type="number" min={2} max={20} className="o-nhap-nho h-7 w-14" value={soPhan} onChange={(e) => setSoPhan(Number(e.target.value))} aria-label="Số phần" />
            phần
          </span>
          <Button
            size="xs"
            title="Chia mỗi video đã chọn thành N phần bằng nhau; video gốc giữ nguyên, các phần vào nhóm AutoReup / Đã xử lý."
            onClick={() => {
              const n = Math.round(soPhan);
              if (!(n >= 2 && n <= 20)) return toast("Số phần phải từ 2 đến 20", "err");
              lam(async () => {
                const loi: string[] = [];
                for (const id of ids) await post("/api/library/split", { item_id: id, parts: n }).catch((e) => loi.push(e.message));
                if (loi.length) throw new Error(`${ids.length - loi.length}/${ids.length} video đang chia. ${loi[0]}`);
              }, `Đang chia ${ids.length} video thành ${n} phần, kết quả sẽ có trong nhóm AutoReup`);
            }}
          >
            Chia
          </Button>
        </>
      )}
      {tab === "excluded" && (
        <Button size="xs" onClick={async () => (await confirm({ title: `Khôi phục ${chon.size} video?`, body: "Xoá hồ sơ giữ chỗ để lịch / lưu link lưu lại được (video tải lại từ link).", confirm: "Khôi phục" })) && lam(() => post("/api/library/restore-excluded", { item_ids: ids }), "Đã khôi phục")}>
          Khôi phục
        </Button>
      )}
      {tab === "product" && (
        <Button
          size="xs"
          variant="danger"
          icon={<Trash2 className="size-3.5" />}
          onClick={async () =>
            (await confirm({ title: `Xoá ${chon.size} thành phẩm?`, body: "Xoá file thành phẩm và ảnh bìa; video gốc giữ nguyên. Bài đã đăng trên nền tảng KHÔNG bị xoá theo. Thành phẩm đang chờ / đang đăng thì server từ chối.", confirm: "Xoá thành phẩm", danger: true, typeToConfirm: "XOÁ" })) &&
            lam(async () => {
              const loi: string[] = [];
              for (const id of ids) await del(`/api/library/${encodeURIComponent(id)}`).catch((e) => loi.push(e.message));
              if (loi.length) throw new Error(`${ids.length - loi.length}/${ids.length} đã xoá. ${loi[0]}`);
            }, "Đã xoá thành phẩm")
          }
        >
          Xoá thành phẩm
        </Button>
      )}
      {cumTab && (
        <Button size="xs" variant="danger" disabled={!donChon.length} title={donChon.length ? undefined : "Các mục đang chọn chưa đủ điều kiện dọn: chỉ dọn video đã kiểm thấy đủ bài trên nền tảng"} onClick={() => donDep(donChon)}>
          Dọn dẹp {donChon.length} video (kèm thành phẩm)
        </Button>
      )}
      <Button size="xs" variant="ghost" className="ml-auto" onClick={() => setChon(new Set())}>
        Bỏ chọn
      </Button>
    </div>
  );
  const d = kho.data;
  // Danh sách nhẹ của tab Hoàn thành khi đang ở tab khác: đếm số trên tab (xem `soCumTab`) và lấy bản đã đăng cho thẻ ở tab Thành phẩm
  const htQ = useQuery({
    queryKey: ["kho-ht-cum", "completed", hienDaDon],
    enabled: tab !== "completed",
    queryFn: ({ signal }) => get<TrangKho>(`/api/library?tab=completed&limit=300${hienDaDon ? "&cleaned=true" : ""}`, signal),
    refetchInterval: 60_000,
  });
  const datNhieu = (cac: string[], on: boolean) => {
    const x = new Set(chon);
    for (const id of cac) {
      if (on) x.add(id);
      else x.delete(id);
    }
    setChon(x);
  };
  const datChon = (id: string, on: boolean) => datNhieu([id], on);
  // Tab Thành phẩm: mỗi VIDEO một thẻ, mỗi bản một dòng (12/12/2026, người dùng: "làm tiếp tab Thành phẩm giống vậy luôn"; thay khung nhiều thẻ của 28/11).
  // Bản đã Hoàn thành của cùng video (bản dài đăng trước, Shorts còn chờ) cũng có một dòng để thấy đủ, nhưng không chọn được vì nó thuộc tab Hoàn thành.
  const theThanhPham = (items: MucKho[]): { m: MucKho; cum?: Cum }[] =>
    [...new Set(items.map(khoaCum))].map((k) => {
      const tai = items.filter((x) => khoaCum(x) === k);
      const cho = choDang.filter((x) => khoaCum(x) === k);
      const tp = cho.length ? cho : tai;
      const xong = (htQ.data?.items ?? []).filter((x) => x.product && x.source_id === k && !x.archived && !tp.some((y) => y.id === x.id));
      const ban = [...tp, ...xong].sort((a, b) => hangBan(a) - hangBan(b)).map((x) => (tp.includes(x) ? banChoDang(x) : { ...banDaDang(x, kqKiem ?? {}), cho: undefined }));
      const chinh = [...ban].filter((b) => b.cho).sort((a, b) => THU_TU_CHO.indexOf(a.cho!) - THU_TU_CHO.indexOf(b.cho!))[0];
      const nhan: Cum["nhan"] =
        chinh.cho === "chan"
          ? { tone: chinh.tone, chu: "Cần xem lại" }
          : chinh.cho === "dang"
            ? { tone: "run", chu: "Đang đăng" }
            : chinh.cho === "luot_toi"
              ? { tone: "run", chu: `Lượt tới${chinh.luc ? ` ${chinh.luc}` : ""}` }
              : chinh.cho === "hang"
                ? { tone: "idle", chu: "Đang xếp hàng" }
                : chinh.cho === "tay"
                  ? { tone: "idle", chu: "Đăng tay" }
                  : { tone: "ok", chu: "Đã đăng" };
      return {
        m: [...tp].sort((a, b) => hangBan(a) - hangBan(b))[0],
        cum: { ban, nhan, loai: chinh.cho, size: tp.reduce((n, x) => n + (x.size || 0), 0), chonBan: { thuTu: (id) => ids.indexOf(id) + 1, dat: datChon } },
      };
    });
  // Tab Hoàn thành / Chờ dọn: gom video gốc với các thành phẩm của nó thành MỘT thẻ (thẻ đại diện là video gốc, không có thì thành phẩm đầu)
  const cacThe: { m: MucKho; cum?: Cum }[] = (() => {
    if (!d) return [];
    if (tpTab) return theThanhPham(d.items);
    if (!cumTab) return d.items.map((m) => ({ m }));
    const nhom = new Map<string, { goc?: MucKho; tp: MucKho[] }>();
    for (const m of d.items) {
      const k = khoaCum(m);
      const g = nhom.get(k) ?? { tp: [] };
      if (m.product && m.source_id) g.tp.push(m);
      else g.goc = m;
      nhom.set(k, g);
    }
    return [...nhom.entries()].map(([k, g]) => {
      const ung = duocDon.get(k);
      const cho = choDang.filter((x) => x.source_id === k);
      const kiem = kqKiem ? kiemCum(g.tp, kqKiem) : undefined;
      // Mốc của việc tự dọn = lúc mục cuối cùng của cụm vào Hoàn thành (cùng cách tính với server, don_kho.moc_hoan_thanh)
      const moc = Math.max(0, ...[g.goc, ...g.tp].map((x) => (x?.completed_at ? new Date(x.completed_at).getTime() || 0 : 0)));
      const hanDon = tab === "cho_don" && soNgayDon != null && moc ? moc + soNgayDon * 86_400_000 : undefined;
      return {
        m: g.goc ?? g.tp[0],
        cum: {
          ban: [...g.tp, ...cho]
            .sort((a, b) => hangBan(a) - hangBan(b))
            .map((x) => (cho.includes(x) ? banChoDang(x) : kqKiem ? banDaDang(x, kqKiem) : { m: x, tone: "idle", chu: "Đang đọc kết quả kiểm..." })),
          size: (g.goc?.size ?? 0) + g.tp.reduce((n, x) => n + (x.size || 0), 0),
          onDon: ung && kiem?.tt === "du" ? () => donDep([ung]) : undefined,
          kiem,
          hanDon,
          onKiem: g.tp.length ? () => tt.kiemBaiDang(k) : undefined,
          dangKiem: kbd.data?.muc?.includes(k) ? "chay" : kbd.data?.cho?.includes(k) ? "cho" : undefined,
          chuaDonDuoc: !!donQ.data && !!choDangQ.data && !ung,
        },
      };
    });
  })();
  const veThe = (m: MucKho, cum?: Cum) => (
    <TheVideo
      key={m.id}
      m={m}
      cum={cum}
      tab={tab}
      chon={cum?.chonBan ? cum.ban.some((b) => chon.has(b.m.id)) : chon.has(m.id)}
      thuTu={ids.indexOf(m.id) + 1}
      onMo={() => datMo(m.id)}
      onMoId={datMo}
      onChon={(on) => datChon(m.id, on)}
    />
  );
  // Số trên tab Hoàn thành / Chờ dọn đếm theo VIDEO (mỗi cụm gốc + thành phẩm một thẻ) cho khớp với số thẻ, ở mọi tab: đang xem tab đó thì đếm từ dữ
  // liệu đang hiện, ở tab khác thì đọc nhẹ danh sách của tab đó; danh sách chưa tải đủ (còn trang sau) thì giữ số mục của server.
  // Chờ dọn không có video đã dọn (dọn rồi thì về Hoàn thành) nên không theo công tắc «Hiện video đã dọn».
  const cdQ = useQuery({
    queryKey: ["kho-ht-cum", "cho_don"],
    enabled: tab !== "cho_don",
    queryFn: ({ signal }) => get<TrangKho>("/api/library?tab=cho_don&limit=300", signal),
    refetchInterval: 60_000,
  });
  const demTheoCum = (t: TabKho, q: typeof htQ) => (tab === t ? (d && !d.has_more ? cacThe.length : null) : q.data && !q.data.has_more ? demCum(q.data.items) : null);
  const soCumTab: Partial<Record<TabKho, number | null>> = { completed: demTheoCum("completed", htQ), cho_don: demTheoCum("cho_don", cdQ) };
  const soCum = soCumTab[tab] ?? null;
  // Việc còn lại của từng video ở Hoàn thành, mỗi video đếm một lần theo đúng nhãn trên thẻ của nó
  const viecCon = { thieu: 0, choDang: 0, chuaKiem: 0 };
  if (tab === "completed")
    for (const { m, cum } of cacThe) {
      if (!cum || m.archived) continue;
      if (cum.kiem?.tt === "thieu") viecCon.thieu++;
      else if (cum.ban.some((b) => b.cho)) viecCon.choDang++;
      else if (cum.kiem?.tt === "chua") viecCon.chuaKiem++;
    }
  const coViecCon = viecCon.thieu + viecCon.choDang + viecCon.chuaKiem > 0;
  // Tab Thành phẩm: mỗi video đếm một lần theo nhãn trên thẻ của nó, và lượt đăng sớm nhất của các việc đăng có bản sẵn sàng
  const demCho = (l: LoaiCho) => (tpTab ? cacThe.filter((x) => x.cum?.loai === l).length : 0);
  const viecToi = tpTab
    ? viecDang
        .filter((v, i) => v.bat && v.lan_toi != null && hangDang[i]?.data?.ds.some((x) => x.trang_thai === "san_sang" && !daDangDu(x)))
        .sort((x, y) => x.lan_toi! - y.lan_toi!)[0]
    : undefined;
  /** không video nào đủ điều kiện dọn thì nút kiểm chung không có gì để kiểm (server chỉ kiểm video không còn bản chờ đăng) */
  const khongCoGiKiem = !!donQ.data && donQ.data.items.length === 0;
  const dem = d?.counts ?? {};
  const sc = d?.status_counts ?? {};
  const doiKhu = (k: Khu) => {
    setChon(new Set());
    datSp({ tab: k === "source" ? null : k, trang_thai: null });
    setLimit(48);
  };
  const canDon = useCanDon();
  const soSeries = (series.data ?? []).reduce((n, k) => n + k.series.length, 0);

  return (
    <>
      <PageHeader
        title="Kho video"
        sub={d ? `${so(d.total)} mục · ${dungLuong(d.bytes)} · thư mục ${d.dir}` : undefined}
        goiY="Video gốc tải về, thành phẩm sau xử lý, video đã đăng xong (Hoàn thành), video đã loại bỏ. Lấy lại chỗ trống ở Dọn dẹp."
        actions={
          <>
            {gocTab && <NutTenPhim onMo={datMo} />}
            <Button variant="primary" size="md" icon={<Plus className="size-3.5" />} onClick={() => setThem(true)}>
              Thêm bằng link
            </Button>
          </>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Seg value={laTab(khu) && khu !== "cho_don" ? khu : ("" as TabKho)} onChange={doiKhu} size="md" items={TAB.filter((t) => t.value !== "cho_don").map((t) => ({ ...t, count: soCumTab[t.value] ?? dem[t.value] }))} />
        <Seg
          value={khu === "cho_don" ? "don" : laTab(khu) ? ("" as Khu) : khu}
          onChange={doiKhu}
          size="md"
          items={[
            { value: "series" as Khu, label: <span className="inline-flex items-center gap-1.5"><ListVideo className="size-3.5" />Danh sách phát</span>, count: series.data ? soSeries : undefined },
            { value: "links" as Khu, label: <span className="inline-flex items-center gap-1.5"><Link2 className="size-3.5" />Link đã lưu</span> },
            { value: "don" as Khu, label: <span className="inline-flex items-center gap-1.5"><Archive className="size-3.5" />Dọn dẹp</span>, count: canDon.so || undefined },
          ]}
        />
        {khu === "source" && (
          <Seg
            value={status}
            onChange={(v) => datSp({ trang_thai: v || null })}
            items={[
              { value: "", label: "Mọi trạng thái" },
              { value: "todo", label: "Chờ xử lý", count: sc.todo, tone: "accent" },
              { value: "active", label: "Đang xử lý", count: sc.active, tone: "run" },
              { value: "done", label: "Đã xử lý", count: sc.done, tone: "ok" },
              { value: "error", label: "Lỗi", count: sc.error, tone: "err" },
            ]}
          />
        )}
        {khu === "product" && <div className="ml-auto"><HangStudio /></div>}
      </div>

      {khu === "series" ? (
        <DanhSachPhat onMo={datMo} />
      ) : khu === "links" ? (
        <LinkDaLuu />
      ) : khu === "don" ? (
        <DonDep />
      ) : (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <label className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" />
              <input className="o-nhap-nho w-72 pl-8" placeholder="Tìm tiêu đề..." value={tim} onChange={(e) => setTim(e.target.value)} />
            </label>
            <select className="o-nhap-nho" value={platform} onChange={(e) => datSp({ nen_tang: e.target.value || null })} aria-label="Nền tảng">
              <option value="">Mọi nền tảng</option>
              {[...new Set([...(d?.platforms ?? []), ...(platform ? [platform] : [])])].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
            <select className="o-nhap-nho max-w-[240px]" value={channel} onChange={(e) => datSp({ kenh: e.target.value || null })} aria-label="Kênh">
              <option value="">Mọi kênh</option>
              {[...new Set([...(d?.channels ?? []), ...(channel ? [channel] : [])])].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <select className="o-nhap-nho max-w-[260px]" value={quyTrinh} onChange={(e) => datSp({ quy_trinh: e.target.value || null })} aria-label="Quy trình">
              <option value="">Mọi quy trình</option>
              {(dsQt.data ?? []).map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name || w.id}
                </option>
              ))}
              {quyTrinh && quyTrinh !== "khac" && dsQt.data && !dsQt.data.some((w) => w.id === quyTrinh) && <option value={quyTrinh}>Quy trình đã xoá</option>}
              <option value="khac">Khác (không thuộc quy trình nào)</option>
            </select>
            <select className="o-nhap-nho" value={sort} onChange={(e) => datSp({ xep: e.target.value || null })} aria-label="Sắp xếp">
              <option value="">{gocTab ? "Theo thứ tự sẽ chạy" : "Mới thêm trước"}</option>
              {gocTab && <option value="added">Mới thêm trước</option>}
              <option value="title">Theo tên</option>
              <option value="duration">Theo độ dài</option>
              <option value="size">Theo dung lượng</option>
              <option value="status">Theo trạng thái</option>
            </select>
            {(tab === "source" || tab === "completed") && (
              <label className="flex items-center gap-2 text-[12px] text-muted" title="Video đã xoá file để lấy lại dung lượng, vẫn giữ link để quét kênh không tải lại">
                Hiện video đã dọn{dem[tab === "source" ? "source_cleaned" : "cleaned"] != null && ` (${so(dem[tab === "source" ? "source_cleaned" : "cleaned"])})`}
                <Switch size="sm" checked={hienDaDon} label="Hiện video đã dọn" onChange={setHienDaDon} />
              </label>
            )}
            {d && !gocTab && <span className="ml-auto text-[12px] text-subtle">{cumTab && soCum != null ? `${so(soCum)} video (${so(d.tab_total)} mục gốc + thành phẩm) · ${dungLuong(d.tab_bytes)}` : `${so(d.tab_total)} mục · ${dungLuong(d.tab_bytes)}`}</span>}
          </div>
          {tpTab && d?.enabled && cacThe.length > 0 && (
            <Card className="mb-3 space-y-0.5 px-4 py-3 text-[12.5px]">
              <div className="flex flex-wrap items-center gap-1.5 text-muted">
                <span>
                  {so(cacThe.length)} video chờ đăng ({so(cacThe.reduce((n, x) => n + (x.cum?.ban.filter((b) => b.cho).length ?? 0), 0))} bản):
                </span>
                {demCho("chan") > 0 && <Badge tone="warn">{so(demCho("chan"))} cần xem lại</Badge>}
                {demCho("dang") > 0 && <Badge tone="run">{so(demCho("dang"))} đang đăng</Badge>}
                {demCho("luot_toi") > 0 && <Badge tone="run">{so(demCho("luot_toi"))} đăng ở lượt tới</Badge>}
                {demCho("hang") > 0 && <Badge tone="idle">{so(demCho("hang"))} đang xếp hàng</Badge>}
                {demCho("tay") > 0 && <Badge tone="idle">{so(demCho("tay"))} đăng tay</Badge>}
                {demCho("xong") > 0 && <Badge tone="ok">{so(demCho("xong"))} đã đăng, chờ vào Hoàn thành</Badge>}
                {d.has_more && <span className="text-subtle">(tính trên các video đang hiện)</span>}
              </div>
              <div className="text-[11.5px] text-subtle">
                {viecToi ? `Lượt đăng gần nhất: ${viecToi.lan_toi! * 1000 <= Date.now() ? "sắp tới" : gio(viecToi.lan_toi)}, việc «${viecToi.ten}». ` : ""}
                <Link to="/lich?tang=studio" className="underline hover:text-fg">
                  Đổi giờ hoặc thứ tự đăng ở Việc lịch
                </Link>
              </div>
            </Card>
          )}
          {tab === "cho_don" && (
            <Button size="xs" variant="ghost" className="mb-2" icon={<ChevronLeft className="size-3.5" />} onClick={() => doiKhu("don")}>
              Về Dọn dẹp
            </Button>
          )}
          {cumTab && d?.enabled && (
            <Card className="mb-3 flex flex-wrap items-center gap-3 px-4 py-3 text-[12.5px]">
              <div className="min-w-0 flex-1 basis-full space-y-0.5 sm:basis-0">
                {tab === "completed" ? (
                  <div className="flex flex-wrap items-center gap-1.5 text-muted">
                    {coViecCon ? "Chưa dọn được, còn:" : "Không còn video nào chờ kiểm bài."}
                    {viecCon.thieu > 0 && <Badge tone="err">{so(viecCon.thieu)} video thiếu bài đăng</Badge>}
                    {viecCon.choDang > 0 && <Badge tone="run">{so(viecCon.choDang)} video chờ đăng nốt Shorts / bản Facebook</Badge>}
                    {viecCon.chuaKiem > 0 && <Badge tone="idle">{so(viecCon.chuaKiem)} video chưa kiểm bài</Badge>}
                    {!!d.has_more && coViecCon && <span className="text-subtle">(tính trên các video đang hiện)</span>}
                    {!!soCumTab.cho_don && <span>{so(soCumTab.cho_don)} video đã đăng đủ, đang ở «Dọn dẹp».</span>}
                  </div>
                ) : (
                  <>
                    <div className="text-muted">
                      {donDuoc.length
                        ? `${so(donDuoc.length)} video đã lên đủ nền tảng, dọn thì lấy lại khoảng ${dungLuong(donDuoc.reduce((n, c) => n + (c.size || 0), 0))} (giữ link để quét kênh không tải lại).`
                        : "Chưa có video nào chờ dọn: video Hoàn thành được kiểm thấy đủ bài trên mọi nền tảng sẽ vào đây."}
                    </div>
                    {viecDonBat.length ? (
                      <div className="text-[11.5px] text-subtle">
                        Việc «{viecDonBat[0].ten}» đang bật: tự dọn video sau {so(soNgayDon)} ngày ở Hoàn thành{lanToiDon ? `, lần chạy tới ${gio(lanToiDon)}` : ""}. Trước khi dọn, việc này kiểm lại bài trên nền tảng.
                      </div>
                    ) : (
                      <div className="text-[11.5px] text-warn">
                        Chưa bật việc tự dọn: video nằm ở đây tới khi bấm «Dọn dẹp tất cả».{" "}
                        <Link to="/lich?tang=luu_tru" className="underline hover:text-fg">
                          {viecDon.length ? "Bật việc «Dọn video Hoàn thành»" : "Tạo việc dọn ở Việc lịch"}
                        </Link>
                      </div>
                    )}
                  </>
                )}
                <div className="text-[11.5px] text-subtle">
                  {kbd.data?.dang_chay
                    ? "Đang mở YouTube / TikTok Studio / Facebook để xem bài đã đăng..."
                    : lanKiem
                      ? `Kiểm bài trên nền tảng lần gần nhất ${gio(lanKiem)}.`
                      : "Chưa kiểm bài trên nền tảng."}
                  {kbd.data?.loi && <span className="text-err"> Lần kiểm gần nhất lỗi: {kbd.data.loi}</span>}
                </div>
              </div>
              <Button
                size="xs"
                icon={kbd.data?.dang_chay ? <Xoay nho /> : <ShieldCheck className="size-3.5" />}
                disabled={!!kbd.data?.dang_chay || khongCoGiKiem}
                onClick={() => tt.kiemBaiDang()}
                title={khongCoGiKiem ? "Video nào ở đây cũng còn bản chờ đăng nên nút này chưa có gì để kiểm. Muốn xem bài đã đăng của từng video thì bấm nút kiểm ở thẻ của nó." : "Mở YouTube / TikTok Studio / Meta Business Suite để xem bài của các video Hoàn thành đã lên chưa (chỉ xem, không đăng hay dọn gì). Video thấy đủ bài thì chuyển sang «Dọn dẹp». Video còn bản chưa đăng (ví dụ Shorts) không nằm trong lượt này: bấm nút kiểm ở thẻ của nó."}
              >
                {kbd.data?.dang_chay ? "Đang kiểm trên nền tảng..." : tab === "cho_don" ? "Kiểm tra lại" : "Kiểm tra bài trên nền tảng"}
              </Button>
              {tab === "completed" ? (
                !!soCumTab.cho_don && (
                  <Button size="xs" icon={<ChevronRight className="size-3.5" />} onClick={() => doiKhu("don")}>
                    Dọn {so(soCumTab.cho_don)} video đã đăng đủ
                  </Button>
                )
              ) : (
                <Button size="xs" variant="danger" disabled={!donDuoc.length} onClick={() => donDep(donDuoc)}>
                  Dọn dẹp tất cả ({donDuoc.length})
                </Button>
              )}
            </Card>
          )}
          {kho.isPending || (gocTab && choXl.isPending) ? (
            <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6">
              {Array.from({ length: 12 }, (_, i) => (
                <Skeleton key={i} className="aspect-[4/5]" />
              ))}
            </div>
          ) : kho.isError && !d ? (
            <ErrorBox error={kho.error} onRetry={() => kho.refetch()} />
          ) : d && !d.enabled ? (
            <Card>
              <Empty icon={<Archive className="size-8" />} title="Kho đang tắt (LIBRARY=0)" />
            </Card>
          ) : !d?.items.length ? (
            <Card>
              <Empty
                icon={<Archive className="size-8" />}
                title={tab === "cho_don" && !q && !platform && !channel && !quyTrinh ? "Chưa có video nào đã lên đủ nền tảng đang chờ dọn" : "Không có video nào khớp bộ lọc"}
              />
            </Card>
          ) : (
            <>
              {thanhChon}
              {gocTab ? (
                <div className={cn(kho.isPlaceholderData && "opacity-70")}>
                  <MucLucNhom nhom={nhomGoc} />
                  {choXl.isError && !choXl.data && <p className="mb-3 text-[12px] text-warn">Chưa đọc được hàng chờ của các quy trình nên không biết video nào chạy trước: {choXl.error.message}</p>}
                  {nhomGoc.map((n) => (
                    <NhomVideoGoc key={n.khoa} n={n} moHet={moNhom} onMoHet={() => setMoNhom(new Set([...moNhom, n.khoa]))} chon={chon} thuTu={(id) => ids.indexOf(id) + 1} onChon={datNhieu} onMo={datMo} />
                  ))}
                  {d.has_more && <p className="mt-4 text-center text-[12px] text-subtle">Chỉ hiện 500 mục đầu trong {so(d.tab_total)} mục: dùng ô tìm hoặc bộ lọc để thấy phần còn lại.</p>}
                </div>
              ) : (
                <div className={cn("grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6", kho.isPlaceholderData && "opacity-70")}>
                  {cacThe.map(({ m, cum }) => veThe(m, cum))}
                </div>
              )}
              {!gocTab && d.has_more && (
                <div className="mt-5 text-center">
                  <Button onClick={() => setLimit((n) => Math.min(500, n + 48))} loading={kho.isFetching}>
                    Xem thêm ({so(d.tab_total - d.items.length)} mục)
                  </Button>
                </div>
              )}
            </>
          )}
        </>
      )}
      <ChiTietKho ds={!laTab(khu) ? [] : gocTab && nhomGoc.length ? nhomGoc.flatMap((n) => n.ds.flatMap((v) => v.phan.map((p) => p.m))) : (d?.items ?? [])} id={mo} onChon={datMo} />
      <ThemLink open={them} onClose={() => setThem(false)} />
    </>
  );
}
