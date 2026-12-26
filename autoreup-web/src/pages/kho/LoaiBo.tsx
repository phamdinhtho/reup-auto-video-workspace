// Kho → tab Loại bỏ (16/12/2026, người dùng: "toàn bộ page /kho quản lý chưa tốt"). Trước đó mỗi mục là một thẻ ảnh lớn ghi "0 B": 74 thẻ trên dữ liệu thật,
// các phần của cùng một bộ phim Bilibili nằm rải khắp trang, không thấy ai loại bỏ và vì sao. Nay chia hai nhóm theo LÝ DO (bạn loại bỏ / máy tự bỏ vì trùng
// nội dung), trong nhóm mỗi VIDEO một dòng (cùng khoá với tab Video gốc), mỗi phần một chip chọn được. Khôi phục là việc của trang này; trùng nội dung thì
// khôi phục vô ích (lần quét sau lại bỏ), nên nhóm đó nói rõ cách lấy đúng phần: dán link có ?p=N.
import { useState, type ReactNode } from "react";
import { ExternalLink, RotateCcw, UserX, Copy } from "lucide-react";
import type { MucKho } from "@/api/types";
import { useThaoTac } from "@/api/thao-tac";
import { cn } from "@/lib/cn";
import { dongHo, gio, so } from "@/lib/format";
import { Button, Card, CardHeader } from "@/components/ui/core";
import { AnhThe } from "./AnhThe";
import { boDuoi, khoaVideo } from "./VideoGoc";

interface VideoLoai {
  khoa: string;
  ten: string;
  /** mục đại diện: ảnh bìa, link gốc, kênh */
  dai: MucKho;
  phan: MucKho[];
  /** lúc loại bỏ muộn nhất trong các phần */
  luc: string;
}

const soP = (m: MucKho) => m.nhieu_phan?.p ?? m.part_of?.so_phan ?? 0;
/** "P4/8 · 6-7季", "Phần 2/3"; null = video nguyên */
const nhanPhan = (m: MucKho) =>
  m.nhieu_phan ? `P${m.nhieu_phan.p}/${m.nhieu_phan.tong}${m.nhieu_phan.ten_phan ? ` · ${m.nhieu_phan.ten_phan}` : ""}` : m.part_of ? `Phần ${m.part_of.so_phan}/${m.part_of.tong}` : null;

function gom(items: MucKho[]): VideoLoai[] {
  const map = new Map<string, MucKho[]>();
  for (const m of items) {
    const k = khoaVideo(m);
    map.set(k, [...(map.get(k) ?? []), m]);
  }
  return [...map.entries()]
    .map(([khoa, ds]) => {
      const phan = [...ds].sort((a, b) => soP(a) - soP(b));
      const luc = phan.reduce((x, m) => ((m.excluded_at ?? "") > x ? (m.excluded_at ?? "") : x), "");
      return { khoa, ten: boDuoi(phan[0].title), dai: phan.find((m) => m.has_thumb) ?? phan[0], phan, luc };
    })
    .sort((a, b) => (b.luc > a.luc ? 1 : b.luc < a.luc ? -1 : 0));
}

export function LoaiBo({ items, hasMore, tong, onMo }: { items: MucKho[]; hasMore: boolean; tong: number; onMo: (id: string) => void }) {
  const tt = useThaoTac();
  const [chon, setChon] = useState<Set<string>>(new Set());
  const tay = gom(items.filter((m) => !m.trung_voi));
  const trung = gom(items.filter((m) => !!m.trung_voi));
  const dat = (ids: string[], on: boolean) => {
    const x = new Set(chon);
    for (const id of ids) {
      if (on) x.add(id);
      else x.delete(id);
    }
    setChon(x);
  };
  const khoiPhuc = async (ids: string[]) => {
    const soTrung = items.filter((m) => ids.includes(m.id) && m.trung_voi).length;
    if (await tt.khoiPhucLoaiBo(ids, soTrung)) dat(ids, false);
  };

  return (
    <div className="space-y-4">
      {chon.size > 0 && (
        <div className="sticky top-[60px] z-20 flex flex-wrap items-center gap-2 rounded-lg border border-accent/40 bg-surface px-3 py-2">
          <span className="text-[12.5px]">Đã chọn {so(chon.size)} phần</span>
          <Button size="xs" icon={<RotateCcw className="size-3.5" />} onClick={() => khoiPhuc([...chon])}>
            Khôi phục
          </Button>
          <Button size="xs" variant="ghost" className="ml-auto" onClick={() => setChon(new Set())}>
            Bỏ chọn
          </Button>
        </div>
      )}
      {hasMore && <p className="text-[12px] text-warn">Chỉ hiện {so(items.length)} trong {so(tong)} mục: dùng ô tìm hoặc bộ lọc để thấy phần còn lại.</p>}
      {tay.length > 0 && (
        <NhomLoai
          title={`Bạn loại bỏ · ${so(tay.length)} video`}
          icon={<UserX className="size-4" />}
          goiY="Video bạn chọn Loại bỏ: file đã xoá, link được giữ để lịch và quét kênh không tải lại. Khôi phục thì lần quét / lưu link sau tải lại từ link."
          ds={tay}
          chon={chon}
          dat={dat}
          onMo={onMo}
          onKhoiPhuc={khoiPhuc}
        />
      )}
      {trung.length > 0 && (
        <NhomLoai
          title={`Máy tự bỏ vì trùng nội dung · ${so(trung.length)} video`}
          icon={<Copy className="size-4" />}
          goiY="Phần Bilibili cùng kênh, cùng tên phần, cùng thời lượng với một phần đã có trong Kho (video tổng hợp đăng lại). Máy không tải để khỏi xử lý trùng."
          note={
            <>
              Không cần khôi phục: lần quét sau lại bỏ. Muốn lấy đúng một phần, dán link của phần đó có <span className="so">?p=N</span> vào «Thêm bằng link».
            </>
          }
          ds={trung}
          chon={chon}
          dat={dat}
          onMo={onMo}
          onKhoiPhuc={khoiPhuc}
        />
      )}
    </div>
  );
}

function NhomLoai({
  title,
  icon,
  goiY,
  note,
  ds,
  chon,
  dat,
  onMo,
  onKhoiPhuc,
}: {
  title: string;
  icon: ReactNode;
  goiY: string;
  note?: ReactNode;
  ds: VideoLoai[];
  chon: Set<string>;
  dat: (ids: string[], on: boolean) => void;
  onMo: (id: string) => void;
  onKhoiPhuc: (ids: string[]) => void;
}) {
  const [moHet, setMoHet] = useState(false);
  const HIEN = 30;
  const hien = moHet ? ds : ds.slice(0, HIEN);
  const moiMa = ds.flatMap((v) => v.phan.map((m) => m.id));
  const hetChon = moiMa.length > 0 && moiMa.every((id) => chon.has(id));
  return (
    <Card>
      <CardHeader
        title={title}
        icon={icon}
        goiY={goiY}
        sub={note}
        actions={
          <Button size="xs" variant="ghost" onClick={() => dat(moiMa, !hetChon)}>
            {hetChon ? "Bỏ chọn nhóm" : "Chọn cả nhóm"}
          </Button>
        }
      />
      <ul className="divide-y divide-line">
        {hien.map((v) => {
          const ma = v.phan.map((m) => m.id);
          const soChon = ma.filter((id) => chon.has(id)).length;
          return (
            <li key={v.khoa} className={cn("flex items-start gap-3 px-4 py-2.5 max-sm:flex-wrap", soChon > 0 && "bg-accent-soft")}>
              <input
                type="checkbox"
                className="mt-1 accent-[var(--btn)]"
                checked={soChon === ma.length}
                ref={(el) => {
                  if (el) el.indeterminate = soChon > 0 && soChon < ma.length;
                }}
                onChange={(e) => dat(ma, e.target.checked)}
                aria-label={`Chọn ${v.ten}`}
              />
              <div className="w-28 shrink-0 overflow-hidden rounded-md max-sm:w-24">
                <AnhThe m={v.dai} onMo={() => onMo(v.dai.id)} dai={v.phan.length > 1 ? null : v.dai.duration} />
              </div>
              <div className="min-w-0 flex-1 max-sm:basis-[calc(100%-8rem)]">
                <button type="button" onClick={() => onMo(v.dai.id)} className="line-clamp-2 text-left text-[12.5px] leading-[18px] font-medium text-fg hover:text-accent-fg" title={v.dai.title}>
                  {v.ten}
                </button>
                <div className="truncate text-[11.5px] text-subtle">
                  {v.dai.platform} · {v.dai.channel}
                  {v.luc && ` · loại bỏ ${gio(v.luc)}`}
                </div>
                {(v.phan.length > 1 || nhanPhan(v.phan[0])) && (
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {v.phan.map((m) => (
                      <span key={m.id} className={cn("inline-flex h-6 items-center overflow-hidden rounded-md border text-[11px]", chon.has(m.id) ? "border-accent/60 bg-accent-soft" : "border-line bg-surface-2")}>
                        <input type="checkbox" className="ml-1.5 accent-[var(--btn)]" checked={chon.has(m.id)} onChange={(e) => dat([m.id], e.target.checked)} aria-label={`Chọn ${nhanPhan(m) ?? m.title}`} />
                        <button type="button" onClick={() => onMo(m.id)} className="h-full px-1.5 text-muted hover:text-fg" title={`${m.title}${m.duration ? `\nDài ${dongHo(m.duration)}` : ""}${m.excluded_ly_do ? `\n${m.excluded_ly_do}` : ""}\nBấm để mở`}>
                          {nhanPhan(m) ?? "Video"}
                          {m.duration ? <span className="so ml-1 text-subtle">{dongHo(m.duration)}</span> : null}
                        </button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
              <div className="flex shrink-0 items-center gap-1 max-sm:ml-auto">
                {v.dai.url && (
                  <a href={v.dai.url} target="_blank" rel="noreferrer noopener" className="inline-flex h-7 items-center gap-1 rounded-md px-2 text-[12px] text-muted hover:bg-surface-2 hover:text-fg" title="Mở link gốc trên nền tảng">
                    <ExternalLink className="size-3.5" />
                    <span className="max-md:hidden">Link gốc</span>
                  </a>
                )}
                <Button size="xs" icon={<RotateCcw className="size-3.5" />} onClick={() => onKhoiPhuc(ma)} title="Xoá hồ sơ giữ chỗ để lần quét / lưu link sau tải lại từ link">
                  Khôi phục{ma.length > 1 ? ` ${ma.length} phần` : ""}
                </Button>
              </div>
            </li>
          );
        })}
      </ul>
      {ds.length > HIEN && (
        <div className="border-t border-line px-4 py-2 text-center">
          <Button size="xs" variant="ghost" onClick={() => setMoHet((x) => !x)}>
            {moHet ? "Thu gọn" : `Xem thêm ${so(ds.length - HIEN)} video`}
          </Button>
        </div>
      )}
    </Card>
  );
}
