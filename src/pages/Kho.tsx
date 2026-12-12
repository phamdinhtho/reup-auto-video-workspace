// Kho video: video gốc / thành phẩm / Hoàn thành / Chờ dọn / Loại bỏ (lọc nền tảng, kênh, trạng thái), cộng ba khu Danh sách phát, Link đã lưu, Dọn dẹp.
// Bấm một thẻ mở hộp xem video (features/kho/ChiTietKho.tsx: phát, so sánh với video gốc, đăng từng nơi, mọi thao tác của menu "⋯" cũ).
// Thanh chọn nhiều: loại bỏ / khôi phục / xoá thành phẩm / dọn Hoàn thành, nối (theo thứ tự chọn) và chia đều thành N phần.
// ?mo=<mã> mở thẳng một video (link "library.html?open=" của server đi qua chuyenLienKet).
import { useDeferredValue, useEffect, useRef, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { Archive, ChevronDown, ChevronRight, Film, Layers, Link2, ListChecks, ListVideo, Package, Plus, RefreshCw, Scissors, Search, Send, ShieldAlert, ShieldCheck, Trash2 } from "lucide-react";
import { del, get, post, put } from "@/lib/api";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { useKho, useKiemBaiDang, useQuyTrinhNhe, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { KiemThanhPham, KqNenTang, MucKho, TabKho, TrangKho } from "@/api/types";
import { cn } from "@/lib/cn";
import { docLuu, ghiLuu } from "@/lib/clipboard";
import { dongHo, dungLuong, gio, so } from "@/lib/format";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, Seg, Skeleton, Switch, Xoay } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";
import { ChiTietKho } from "@/features/kho/ChiTietKho";
import { ThemLink } from "@/features/kho/ThemLink";
import { DanhSachPhat, useSeries } from "./kho/DanhSachPhat";
import { LinkDaLuu } from "./kho/LinkDaLuu";
import { DonDep } from "./kho/DonDep";

type Khu = TabKho | "series" | "links" | "don";
const TAB: { value: TabKho; label: string }[] = [
  { value: "source", label: "Video gốc" },
  { value: "product", label: "Thành phẩm" },
  { value: "completed", label: "Hoàn thành" },
  // 06/12/2026, người dùng: "thêm 1 tab nữa, nếu kiểm xong đã đăng đủ nền tảng và đưa vào đó. bên tab đó sẽ vào hàng đợi dọn dẹp"
  { value: "cho_don", label: "Chờ dọn" },
  { value: "excluded", label: "Loại bỏ" },
];
const laTab = (k: string): k is TabKho => TAB.some((t) => t.value === k);
/** hai tab xem theo CỤM (video gốc + thành phẩm một thẻ): Hoàn thành và Chờ dọn */
const laTabCum = (t: TabKho) => t === "completed" || t === "cho_don";
const laKhu = (k: string): k is Khu => laTab(k) || k === "series" || k === "links" || k === "don";
/** giá trị hợp lệ của ?trang_thai= và ?xep= (khớp các nút / mục chọn bên dưới) */
const TRANG_THAI = new Set(["todo", "active", "done", "error"]);
const XEP = new Set(["title", "duration", "size", "status"]);

const FLOW: Record<string, { nhan: string; tone: Tone }> = {
  running: { nhan: "Đang xử lý", tone: "run" },
  paused: { nhan: "Tạm dừng", tone: "warn" },
  done: { nhan: "Đã xử lý", tone: "ok" },
  error: { nhan: "Lỗi", tone: "err" },
};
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
  if (ds.some((d) => !d.x)) return { tt: "chua", dong: ["Chưa kiểm bài trên nền tảng"], thieuNt: [] };
  const luc = Math.min(...ds.map((d) => d.x!.luc));
  const thieu = new Set<string>();
  const dong: string[] = [];
  let tpThieu: string | undefined;
  for (const { tp, x } of ds) {
    const nt = Object.entries(x!.nen_tang);
    // Cụm nhiều bản (video dài, Shorts, bản Facebook) thì ghi dòng nào của bản nào, không thì các dòng "YouTube / Facebook" lẫn vào nhau
    const ban = ds.length > 1 ? `${tenBan(tp)} · ` : "";
    if (!x!.du && !tpThieu) tpThieu = tp.id;
    if (!nt.length) dong.push(ban + (x!.ghi_chu || "Không biết thành phẩm này phải đăng ở đâu"));
    for (const [k, v] of nt) {
      if (v.kq !== "co") thieu.add(TEN_NT[k] ?? k);
      // "không thấy bài": chi tiết của server đã nói rõ vì sao (chưa ghi nhận đăng, chưa có bản rút gọn...)
      const kq = v.kq === "khong_thay" && v.chi_tiet ? v.chi_tiet : `${NHAN_KQ[v.kq]}${v.kq !== "co" && v.chi_tiet ? `, ${v.chi_tiet}` : ""}`;
      dong.push(`${ban}${TEN_NT[k] ?? k}${v.ten_noi ? ` (${v.ten_noi})` : ""}: ${kq}`);
    }
  }
  return { tt: ds.every((d) => d.x!.du) ? "du" : "thieu", dong, thieuNt: [...thieu], tpThieu, luc };
}

/** Thứ tự các bản trong khung của một video gốc ở tab Thành phẩm: bản dài, Shorts, bản Facebook, bản phụ khác. */
const hangBan = (m: MucKho) => (m.shorts ? 1 : m.phu === "fb_ngan" ? 2 : m.phu ? 3 : 0);
const tenBan = (m: MucKho) => (m.shorts ? "Shorts" : m.phu === "fb_ngan" ? "Bản Facebook" : m.phu ? "Bản phụ" : "Video dài");
// Tên lớp viết đầy đủ để Tailwind quét được; khung chiếm đúng số cột bằng số bản (tối đa 4)
const KHUNG_SPAN: Record<number, string> = { 2: "col-span-2", 3: "col-span-2 md:col-span-3", 4: "col-span-2 md:col-span-3 xl:col-span-4" };
const KHUNG_COT: Record<number, string> = { 2: "grid-cols-2", 3: "grid-cols-2 md:grid-cols-3", 4: "grid-cols-2 md:grid-cols-3 xl:grid-cols-4" };

/** Tab Thành phẩm (28/11/2026, người dùng: "cần đóng khung cho rõ vì reels and short đều là của 1 video dài"): các bản của CÙNG một video gốc chung một khung. */
function KhungVideoGoc({ ds, children }: { ds: MucKho[]; children: ReactNode }) {
  const n = Math.min(ds.length, 4);
  const dai = ds.find((m) => hangBan(m) === 0) ?? ds[0];
  return (
    <div role="group" aria-label={`Các bản của video «${dai.title}»`} className={cn("rounded-xl border border-line-strong bg-surface-2 p-2", KHUNG_SPAN[n])}>
      <div className="mb-2 flex items-center gap-1.5 px-1 text-[11.5px]">
        <Layers className="size-3.5 shrink-0 text-accent-fg" aria-hidden />
        <span className="min-w-0 truncate font-medium text-fg" title={dai.title}>
          {dai.title}
        </span>
        <span className="so ml-auto shrink-0 text-subtle">
          {ds.map(tenBan).join(" + ")} · {dungLuong(ds.reduce((s, m) => s + (m.size || 0), 0))}
        </span>
      </div>
      <div className={cn("grid gap-2", KHUNG_COT[n])}>{children}</div>
    </div>
  );
}

/** Tab Hoàn thành: một thẻ cho cả CỤM (video gốc + các thành phẩm của nó). */
interface Cum {
  /** các thành phẩm của video gốc (bấm để xem chi tiết từng cái) */
  cacTp: MucKho[];
  size: number;
  onDon?: () => void;
  kiem?: KiemCum;
  /** kiểm bài đã đăng của RIÊNG video này trên các nền tảng (12/12/2026, người dùng: "mỗi video thêm nút kiểm tra bài đăng ... để user chủ động tự xử lý") */
  onKiem?: () => void;
  /** video này đang được kiểm, hoặc đang chờ lượt kiểm kế tiếp */
  dangKiem?: "chay" | "cho";
  /** server chưa cho dọn cụm này: còn bản chưa Hoàn thành (thường là Shorts / bản Facebook chờ đăng, nằm ở tab Thành phẩm) */
  conBanCho?: boolean;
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
  const [anhLoi, setAnhLoi] = useState(false);
  const [moTp, setMoTp] = useState(false);
  const tp = cum?.cacTp ?? [];
  const f = m.flow ? FLOW[m.flow.status] : null;
  const p = m.publish ? PUB[m.publish.status] : null;
  return (
    <Card as="article" className={cn("group relative flex flex-col overflow-hidden transition-colors hover:border-line-strong", chon && "border-accent/60 ring-1 ring-accent/30")}>
      <label className="absolute top-1.5 right-1.5 z-10 flex h-6 min-w-6 items-center justify-center gap-1 rounded-md bg-black/60 px-1" title="Chọn để thao tác hàng loạt (thứ tự chọn là thứ tự nối)">
        {chon && thuTu > 0 && <span className="so text-[10.5px] font-semibold text-white">{thuTu}</span>}
        <input type="checkbox" className="accent-[var(--btn)]" checked={chon} onChange={(e) => onChon(e.target.checked)} aria-label={`Chọn ${m.title}`} />
      </label>
      {/* overflow-hidden: không có thì ảnh dọc 9:16 (bản Shorts) đẩy khung aspect-video cao ra (min-height tự động của aspect-ratio) */}
      <button type="button" onClick={onMo} className="relative block aspect-video overflow-hidden bg-[#0a0a0b]" aria-label={`Mở ${m.title}`}>
        {m.has_thumb && !anhLoi ? (
          <img src={`/api/library/${encodeURIComponent(m.id)}/thumb${m.has_thumb_vi ? "?lang=vi" : ""}`} alt="" loading="lazy" onError={() => setAnhLoi(true)} className="size-full object-contain" />
        ) : (
          <div className="flex size-full items-center justify-center text-subtle">
            <Film className="size-7" />
          </div>
        )}
        {m.duration ? <span className="so absolute right-1.5 bottom-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[11px] font-medium text-white">{dongHo(m.duration)}</span> : null}
        {!m.split_into?.length &&
          (m.archived ? (
            <span className="absolute top-1.5 left-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[10.5px] font-semibold text-white" title="Đã xoá file để lấy lại dung lượng, vẫn giữ link để quét kênh không tải lại">
              Đã dọn
            </span>
          ) : (
            m.missing && <span className="absolute top-1.5 left-1.5 rounded bg-err px-1.5 py-0.5 text-[10.5px] font-semibold text-white">Mất file</span>
          ))}
      </button>
      <div className="flex flex-1 flex-col gap-1.5 p-3">
        <button type="button" onClick={onMo} className="line-clamp-2 text-left text-[12.5px] leading-[18px] font-medium text-fg hover:text-accent-fg" title={m.title}>
          {m.flow?.title_vi && tab === "source" ? m.flow.title_vi : m.title}
        </button>
        <div className="truncate text-[11.5px] text-subtle" title={`${m.platform} · ${m.channel}`}>
          {tab === "product" && m.product ? m.product : `${m.platform} · ${m.channel}`}
        </div>
        <div className="mt-auto flex flex-wrap items-center gap-1 pt-1">
          {tab === "source" &&
            (f ? (
              <Badge tone={f.tone}>{f.nhan}</Badge>
            ) : m.split_into?.length ? (
              <Badge tone="idle">Đã chia {m.split_into.length} phần</Badge>
            ) : m.archived ? (
              <Badge tone="idle">Đã dọn, giữ link</Badge>
            ) : (
              <Badge tone="accent">Chờ xử lý</Badge>
            ))}
          {m.shorts && <Badge tone="accent">Shorts</Badge>}
          {m.phu === "fb_ngan" && <Badge tone="accent">Bản Facebook</Badge>}
          {p && <Badge tone={p.tone}>{p.nhan}</Badge>}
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
          {cum?.kiem &&
            (cum.kiem.tt === "du" ? (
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
          {tp.length > 0 && (
            <button
              type="button"
              onClick={() => (tp.length === 1 ? onMoId(tp[0].id) : setMoTp((x) => !x))}
              aria-expanded={tp.length > 1 ? moTp : undefined}
              title={tp.length === 1 ? "Xem chi tiết thành phẩm" : "Xem các thành phẩm"}
              className="inline-flex h-[22px] items-center gap-1 rounded-md border border-line bg-surface-2 px-1.5 text-[11.5px] font-medium text-muted transition-colors hover:border-accent/60 hover:text-accent-fg"
            >
              <Package className="size-3" />
              kèm {tp.length} thành phẩm
              {tp.length > 1 ? <ChevronDown className={cn("size-3 transition-transform", moTp && "rotate-180")} /> : <ChevronRight className="size-3" />}
            </button>
          )}
          <span className="so ml-auto text-[11px] text-subtle">{dungLuong(cum ? cum.size : m.size)}</span>
        </div>
        {moTp && tp.length > 1 && (
          <ul className="divide-y divide-line rounded-md border border-line">
            {tp.map((x) => (
              <li key={x.id}>
                <button type="button" onClick={() => onMoId(x.id)} className="flex w-full items-center gap-2 px-2 py-1.5 text-left text-[11.5px] hover:bg-surface-2" title={x.title}>
                  <span className="min-w-0 flex-1 truncate">{x.title}</span>
                  <span className="so shrink-0 text-subtle">{dungLuong(x.size)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {cum?.kiem?.tt === "thieu" && (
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
        {cum?.kiem?.tt === "du" && cum.conBanCho && (
          <div className="text-[11.5px] text-subtle" title="Mọi bản phải Hoàn thành thì video mới vào «Chờ dọn». Xem các bản còn lại ở tab Thành phẩm.">
            Còn bản khác (Shorts, bản Facebook) chưa Hoàn thành nên chưa vào «Chờ dọn».
          </div>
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
  const sort = XEP.has(sp.get("xep") ?? "") ? sp.get("xep")! : "";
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
  const kho = useKho({ tab, q, platform, channel, status: tab === "source" ? status : "", sort, limit, cleaned: hienDaDon, quyTrinh });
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
  const lam = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      toast(ok, "ok");
      setChon(new Set());
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    for (const k of ["kho", "kho-ht-cum", "kho-don-hoan-thanh", "tang", "ket-qua", "dieu-phoi"]) qc.invalidateQueries({ queryKey: [k] });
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
  const kbd = useKiemBaiDang(cumTab);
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
  const donChon = [
    ...new Set(
      ids.map((id) => {
        const m = kho.data?.items.find((x) => x.id === id);
        return m?.product && m.source_id ? m.source_id : id;
      }),
    ),
  ]
    .filter((id) => duocDon.has(id))
    .map((id) => duocDon.get(id)!);
  const donDep = async (cho: { id: string; size: number; products: number }[], kiem?: KiemCum) => {
    if (!cho.length) return;
    const bytes = cho.reduce((n, c) => n + (c.size || 0), 0);
    const sp = cho.reduce((n, c) => n + (c.products || 0), 0);
    const chuaChac = kiem && kiem.tt !== "du";
    const ok = await confirm({
      title: chuaChac ? "Dọn video CHƯA thấy đủ bài đăng?" : cho.length === 1 ? "Dọn video này?" : `Dọn ${cho.length} video?`,
      body: (
        <>
          <p>
            Xoá file {cho.length === 1 ? "video gốc" : `${cho.length} video gốc`} và {sp} thành phẩm, lấy lại khoảng {dungLuong(bytes)}. Giữ link để quét kênh không tải
            lại. Không khôi phục được.
          </p>
          {chuaChac && (
            <p className="text-err">
              {kiem.tt === "chua" ? "Video này chưa được kiểm bài trên nền tảng." : `Lần kiểm gần nhất chưa thấy đủ bài: ${kiem.dong.filter((d) => !d.includes(": đã lên")).join("; ")}.`} Dọn
              rồi thì không còn file để đăng lại.
            </p>
          )}
        </>
      ),
      confirm: chuaChac ? "Vẫn dọn" : "Dọn",
      danger: true,
    });
    if (!ok) return;
    try {
      let n = 0;
      let giai = 0;
      for (let i = 0; i < cho.length; i += 400) {
        const r = await post<{ cleaned: number; freed: number }>("/api/library/cleanup-completed", { item_ids: cho.slice(i, i + 400).map((c) => c.id) });
        n += r.cleaned || 0;
        giai += r.freed || 0;
      }
      toast(`Đã dọn ${n} video (kèm thành phẩm), lấy lại ${dungLuong(giai)}`, "ok");
      setChon(new Set());
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    for (const k of ["kho", "kho-ht-cum", "kho-don-hoan-thanh", "tang", "ket-qua", "quan-tri", "gioi-han-kho"]) qc.invalidateQueries({ queryKey: [k] });
  };
  const thanhChon = chon.size > 0 && (
    <div className="sticky top-[60px] z-20 mb-3 flex flex-wrap items-center gap-2 rounded-lg border border-accent/40 bg-surface px-3 py-2">
      <span className="text-[12.5px]">Đã chọn {chon.size}</span>
      <Button size="xs" variant="ghost" onClick={() => setChon(new Set((kho.data?.items ?? []).map((m) => m.id)))}>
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
              lam(() => post("/api/library/exclude", { item_ids: ids }), "Đã loại bỏ")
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
        <Button size="xs" variant="danger" disabled={!donChon.length} title={donChon.length ? undefined : "Các mục đang chọn chưa đủ điều kiện dọn"} onClick={() => donDep(donChon)}>
          Dọn dẹp {donChon.length} video (kèm thành phẩm)
        </Button>
      )}
      <Button size="xs" variant="ghost" className="ml-auto" onClick={() => setChon(new Set())}>
        Bỏ chọn
      </Button>
    </div>
  );
  const d = kho.data;
  // Tab Hoàn thành / Chờ dọn: gom video gốc với các thành phẩm của nó thành MỘT thẻ (thẻ đại diện là video gốc, không có thì thành phẩm đầu)
  const cacThe: { m: MucKho; cum?: Cum }[] = (() => {
    if (!d) return [];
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
      const kiem = kqKiem ? kiemCum(g.tp, kqKiem) : undefined;
      // Mốc của việc tự dọn = lúc mục cuối cùng của cụm vào Hoàn thành (cùng cách tính với server, don_kho.moc_hoan_thanh)
      const moc = Math.max(0, ...[g.goc, ...g.tp].map((x) => (x?.completed_at ? new Date(x.completed_at).getTime() || 0 : 0)));
      const hanDon = tab === "cho_don" && soNgayDon != null && moc ? moc + soNgayDon * 86_400_000 : undefined;
      return {
        m: g.goc ?? g.tp[0],
        cum: {
          cacTp: g.tp,
          size: (g.goc?.size ?? 0) + g.tp.reduce((n, x) => n + (x.size || 0), 0),
          onDon: ung ? () => donDep([ung], kiem) : undefined,
          kiem,
          hanDon,
          onKiem: g.tp.length ? () => tt.kiemBaiDang(k) : undefined,
          dangKiem: kbd.data?.muc?.includes(k) ? "chay" : kbd.data?.cho?.includes(k) ? "cho" : undefined,
          conBanCho: !!donQ.data && !ung,
        },
      };
    });
  })();
  // Tab Thành phẩm: gom các bản theo video gốc (giữ thứ tự xuất hiện đầu tiên của server), trong nhóm bản dài trước rồi Shorts, bản Facebook
  const nhomTp: MucKho[][] = (() => {
    if (tab !== "product" || !d) return [];
    const nhom = new Map<string, MucKho[]>();
    for (const m of d.items) nhom.set(khoaCum(m), [...(nhom.get(khoaCum(m)) ?? []), m]);
    return [...nhom.values()].map((g) => [...g].sort((a, b) => hangBan(a) - hangBan(b)));
  })();
  const veThe = (m: MucKho, cum?: Cum) => (
    <TheVideo
      key={m.id}
      m={m}
      cum={cum}
      tab={tab}
      chon={chon.has(m.id)}
      thuTu={ids.indexOf(m.id) + 1}
      onMo={() => datMo(m.id)}
      onMoId={datMo}
      onChon={(on) => {
        const x = new Set(chon);
        if (on) x.add(m.id);
        else x.delete(m.id);
        setChon(x);
      }}
    />
  );
  // Số trên tab Hoàn thành / Chờ dọn đếm theo VIDEO (mỗi cụm gốc + thành phẩm một thẻ) cho khớp với số thẻ, ở mọi tab: đang xem tab đó thì đếm từ dữ
  // liệu đang hiện, ở tab khác thì đọc nhẹ danh sách của tab đó; danh sách chưa tải đủ (còn trang sau) thì giữ số mục của server.
  // Chờ dọn không có video đã dọn (dọn rồi thì về Hoàn thành) nên không theo công tắc «Hiện video đã dọn».
  const htQ = useQuery({
    queryKey: ["kho-ht-cum", "completed", hienDaDon],
    enabled: tab !== "completed",
    queryFn: ({ signal }) => get<TrangKho>(`/api/library?tab=completed&limit=300${hienDaDon ? "&cleaned=true" : ""}`, signal),
    refetchInterval: 60_000,
  });
  const cdQ = useQuery({
    queryKey: ["kho-ht-cum", "cho_don"],
    enabled: tab !== "cho_don",
    queryFn: ({ signal }) => get<TrangKho>("/api/library?tab=cho_don&limit=300", signal),
    refetchInterval: 60_000,
  });
  const demTheoCum = (t: TabKho, q: typeof htQ) => (tab === t ? (d && !d.has_more ? cacThe.length : null) : q.data && !q.data.has_more ? demCum(q.data.items) : null);
  const soCumTab: Partial<Record<TabKho, number | null>> = { completed: demTheoCum("completed", htQ), cho_don: demTheoCum("cho_don", cdQ) };
  const soCum = soCumTab[tab] ?? null;
  const dem = d?.counts ?? {};
  const sc = d?.status_counts ?? {};
  const doiKhu = (k: Khu) => {
    setChon(new Set());
    datSp({ tab: k === "source" ? null : k, trang_thai: null });
    setLimit(48);
  };
  const soSeries = (series.data ?? []).reduce((n, k) => n + k.series.length, 0);

  return (
    <>
      <PageHeader
        title="Kho video"
        sub={d ? `${so(d.total)} mục · ${dungLuong(d.bytes)} · thư mục ${d.dir}` : undefined}
        goiY="Video gốc tải về, thành phẩm sau xử lý, video đã đăng xong (Hoàn thành), video đã kiểm thấy đủ bài trên mọi nền tảng và đang chờ dọn (Chờ dọn), video đã loại bỏ."
        actions={
          <Button variant="primary" size="md" icon={<Plus className="size-3.5" />} onClick={() => setThem(true)}>
            Thêm bằng link
          </Button>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Seg value={laTab(khu) ? khu : ("" as TabKho)} onChange={doiKhu} size="md" items={TAB.map((t) => ({ ...t, count: soCumTab[t.value] ?? dem[t.value] }))} />
        <Seg
          value={laTab(khu) ? ("" as Khu) : khu}
          onChange={doiKhu}
          size="md"
          items={[
            { value: "series" as Khu, label: <span className="inline-flex items-center gap-1.5"><ListVideo className="size-3.5" />Danh sách phát</span>, count: series.data ? soSeries : undefined },
            { value: "links" as Khu, label: <span className="inline-flex items-center gap-1.5"><Link2 className="size-3.5" />Link đã lưu</span> },
            { value: "don" as Khu, label: <span className="inline-flex items-center gap-1.5"><Archive className="size-3.5" />Dọn dẹp</span> },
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
              <option value="">Mới thêm trước</option>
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
            {d && <span className="ml-auto text-[12px] text-subtle">{cumTab && soCum != null ? `${so(soCum)} video (${so(d.tab_total)} mục gốc + thành phẩm) · ${dungLuong(d.tab_bytes)}` : `${so(d.tab_total)} mục · ${dungLuong(d.tab_bytes)}`}</span>}
          </div>
          {cumTab && d?.enabled && (
            <Card className="mb-3 flex flex-wrap items-center gap-3 px-4 py-3 text-[12.5px]">
              <div className="min-w-0 flex-1 space-y-0.5">
                {tab === "completed" ? (
                  <div className="text-muted">
                    {soCum != null && soCum > 0 ? `${so(soCum)} video chưa kiểm, chưa thấy đủ bài trên nền tảng hoặc còn bản chưa đăng, nên chưa được dọn.` : "Không còn video nào chờ kiểm bài."}
                    {!!soCumTab.cho_don && ` ${so(soCumTab.cho_don)} video đã lên đủ nền tảng đang ở «Chờ dọn».`}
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
                disabled={!!kbd.data?.dang_chay}
                onClick={() => tt.kiemBaiDang()}
                title="Mở YouTube / TikTok Studio / Meta Business Suite để xem bài của các video Hoàn thành đã lên chưa (chỉ xem, không đăng hay dọn gì). Video thấy đủ bài thì chuyển sang «Chờ dọn». Video còn bản chưa đăng (ví dụ Shorts) không nằm trong lượt này: bấm nút kiểm ở thẻ của nó."
              >
                {kbd.data?.dang_chay ? "Đang kiểm trên nền tảng..." : tab === "cho_don" ? "Kiểm tra lại" : "Kiểm tra bài trên nền tảng"}
              </Button>
              {tab === "completed" ? (
                !!soCumTab.cho_don && (
                  <Button size="xs" icon={<ChevronRight className="size-3.5" />} onClick={() => doiKhu("cho_don")}>
                    Xem {so(soCumTab.cho_don)} video chờ dọn
                  </Button>
                )
              ) : (
                <Button size="xs" variant="danger" disabled={!donDuoc.length} onClick={() => donDep(donDuoc)}>
                  Dọn dẹp tất cả ({donDuoc.length})
                </Button>
              )}
            </Card>
          )}
          {kho.isPending ? (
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
              {/* grid-flow-row-dense: khung nhiều cột để lại chỗ trống cuối hàng thì thẻ lẻ phía sau lấp vào */}
              <div className={cn("grid grid-flow-row-dense grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6", kho.isPlaceholderData && "opacity-70")}>
                {tab === "product"
                  ? nhomTp.map((g) => (g.length === 1 ? veThe(g[0]) : <KhungVideoGoc key={khoaCum(g[0])} ds={g}>{g.map((m) => veThe(m))}</KhungVideoGoc>))
                  : cacThe.map(({ m, cum }) => veThe(m, cum))}
              </div>
              {d.has_more && (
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
      <ChiTietKho ds={laTab(khu) ? (d?.items ?? []) : []} id={mo} onChon={datMo} />
      <ThemLink open={them} onClose={() => setThem(false)} />
    </>
  );
}
