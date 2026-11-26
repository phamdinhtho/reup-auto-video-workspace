// Kho video: video gốc / thành phẩm / đã Hoàn thành / đã loại bỏ, lọc theo nền tảng, kênh, trạng thái xử lý.
// Thao tác chi tiết trên từng video (xem, sửa, loại bỏ, đăng tay) vẫn ở trang Kho của giao diện cũ.
import { useDeferredValue, useState } from "react";
import { Link } from "react-router";
import { Archive, ExternalLink, Film, ListChecks, Scissors, Search } from "lucide-react";
import { useKho } from "@/api/queries";
import type { MucKho, TabKho } from "@/api/types";
import { cn } from "@/lib/cn";
import { legacy } from "@/lib/env";
import { dongHo, dungLuong, gio, so } from "@/lib/format";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, Seg, Skeleton } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";

const TAB: { value: TabKho; label: string }[] = [
  { value: "source", label: "Video gốc" },
  { value: "product", label: "Thành phẩm" },
  { value: "completed", label: "Hoàn thành" },
  { value: "excluded", label: "Loại bỏ" },
];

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

function TheVideo({ m, tab }: { m: MucKho; tab: TabKho }) {
  const [anhLoi, setAnhLoi] = useState(false);
  const f = m.flow ? FLOW[m.flow.status] : null;
  const p = m.publish ? PUB[m.publish.status] : null;
  return (
    <Card as="article" className="group flex flex-col overflow-hidden transition-colors hover:border-line-strong">
      <a href={legacy(`library.html?open=${m.id}`)} target="_blank" rel="noreferrer" className="relative block aspect-video bg-[#0a0a0b]">
        {m.has_thumb && !anhLoi ? (
          <img src={`/api/library/${encodeURIComponent(m.id)}/thumb`} alt="" loading="lazy" onError={() => setAnhLoi(true)} className="size-full object-contain" />
        ) : (
          <div className="flex size-full items-center justify-center text-subtle">
            <Film className="size-7" />
          </div>
        )}
        {m.duration ? <span className="so absolute right-1.5 bottom-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[11px] font-medium text-white">{dongHo(m.duration)}</span> : null}
        {m.missing && !m.split_into?.length && <span className="absolute top-1.5 left-1.5 rounded bg-err px-1.5 py-0.5 text-[10.5px] font-semibold text-white">Mất file</span>}
      </a>
      <div className="flex flex-1 flex-col gap-1.5 p-3">
        <a href={legacy(`library.html?open=${m.id}`)} target="_blank" rel="noreferrer" className="line-clamp-2 text-[12.5px] leading-[18px] font-medium text-fg hover:text-accent-fg" title={m.title}>
          {m.flow?.title_vi && tab === "source" ? m.flow.title_vi : m.title}
        </a>
        <div className="truncate text-[11.5px] text-subtle" title={`${m.platform} · ${m.channel}`}>
          {tab === "product" && m.product ? m.product : `${m.platform} · ${m.channel}`}
        </div>
        <div className="mt-auto flex flex-wrap items-center gap-1 pt-1">
          {tab === "source" && (f ? <Badge tone={f.tone}>{f.nhan}</Badge> : m.split_into?.length ? <Badge tone="idle">Đã chia {m.split_into.length} phần</Badge> : <Badge tone="accent">Chờ xử lý</Badge>)}
          {p && <Badge tone={p.tone}>{p.nhan}</Badge>}
          {m.part_of && <Badge tone="idle">Phần {m.part_of.so_phan}/{m.part_of.tong}</Badge>}
          <span className="so ml-auto text-[11px] text-subtle">{dungLuong(m.size)}</span>
        </div>
        <div className="flex items-center gap-1.5 text-[11px] text-subtle">
          <span>Thêm {gio(m.added_at)}</span>
          <Link to={`/chinh-sua?lib=${m.id}`} className="ml-auto inline-flex items-center gap-1 text-muted hover:text-accent">
            <Scissors className="size-3" /> Sửa
          </Link>
          {tab === "source" && m.flow && (
            <Link to={`/ket-qua?id=${m.id}`} className="inline-flex items-center gap-1 text-muted hover:text-accent">
              <ListChecks className="size-3" /> Các bước
            </Link>
          )}
        </div>
      </div>
    </Card>
  );
}

export function Kho() {
  const [tab, setTab] = useState<TabKho>("source");
  const [tim, setTim] = useState("");
  const q = useDeferredValue(tim.trim());
  const [platform, setPlatform] = useState("");
  const [channel, setChannel] = useState("");
  const [status, setStatus] = useState("");
  const [sort, setSort] = useState("");
  const [limit, setLimit] = useState(48);
  const kho = useKho({ tab, q, platform, channel, status: tab === "source" ? status : "", sort, limit });
  const d = kho.data;
  const dem = d?.counts ?? {};
  const sc = d?.status_counts ?? {};
  const doiTab = (t: TabKho) => {
    setTab(t);
    setStatus("");
    setLimit(48);
  };

  return (
    <>
      <PageHeader
        title="Kho video"
        sub={d ? `${so(d.total)} mục · ${dungLuong(d.bytes)} · thư mục ${d.dir}` : "Video gốc tải về, thành phẩm sau xử lý, video đã đăng xong và video đã loại bỏ."}
        actions={
          <a
            href={legacy("library.html")}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-surface-2 px-3.5 text-[13px] font-medium hover:border-line-strong"
          >
            <ExternalLink className="size-3.5" /> Quản lý chi tiết (giao diện cũ)
          </a>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Seg value={tab} onChange={doiTab} size="md" items={TAB.map((t) => ({ ...t, count: dem[t.value] }))} />
        {tab === "source" && (
          <Seg
            value={status}
            onChange={setStatus}
            items={[
              { value: "", label: "Mọi trạng thái" },
              { value: "todo", label: "Chờ xử lý", count: sc.todo, tone: "accent" },
              { value: "active", label: "Đang xử lý", count: sc.active, tone: "run" },
              { value: "done", label: "Đã xử lý", count: sc.done, tone: "ok" },
              { value: "error", label: "Lỗi", count: sc.error, tone: "err" },
            ]}
          />
        )}
      </div>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <label className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" />
          <input className="o-nhap-nho w-72 pl-8" placeholder="Tìm tiêu đề..." value={tim} onChange={(e) => setTim(e.target.value)} />
        </label>
        <select className="o-nhap-nho" value={platform} onChange={(e) => setPlatform(e.target.value)} aria-label="Nền tảng">
          <option value="">Mọi nền tảng</option>
          {(d?.platforms ?? []).map((p) => (
            <option key={p}>{p}</option>
          ))}
        </select>
        <select className="o-nhap-nho max-w-[240px]" value={channel} onChange={(e) => setChannel(e.target.value)} aria-label="Kênh">
          <option value="">Mọi kênh</option>
          {(d?.channels ?? []).map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <select className="o-nhap-nho" value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sắp xếp">
          <option value="">Mới thêm trước</option>
          <option value="title">Theo tên</option>
          <option value="duration">Theo độ dài</option>
          <option value="size">Theo dung lượng</option>
          <option value="status">Theo trạng thái</option>
        </select>
        {d && <span className="ml-auto text-[12px] text-subtle">{`${so(d.tab_total)} mục · ${dungLuong(d.tab_bytes)}`}</span>}
      </div>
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
          <Empty icon={<Archive className="size-8" />} title="Không có video nào khớp bộ lọc" />
        </Card>
      ) : (
        <>
          <div className={cn("grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6", kho.isPlaceholderData && "opacity-70")}>
            {d.items.map((m) => (
              <TheVideo key={m.id} m={m} tab={tab} />
            ))}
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
  );
}
