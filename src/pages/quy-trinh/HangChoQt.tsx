// Hàng chờ xử lý của một quy trình (28/11/2026, người dùng: "video sẽ chạy lần tới cần hiển thị ảnh và hiển thị các video khác, chỗ này có thể sắp xếp
// thứ tự video chạy"): video làm nốt (chỉ lưu thành phẩm / cắt bản phụ) đứng trên, rồi MỌI video chờ xử lý theo đúng thứ tự sẽ chạy (`pick` của server,
// tối đa 50) kèm ảnh bìa; kéo thả hoặc ↑ ↓ ⤒ để đổi thứ tự (PUT /api/workflows/{id}/thu-tu, server dùng thứ tự đó ở mọi lần chạy).
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { ArrowDown, ArrowUp, ChevronsUp, Film, GripVertical, RotateCcw } from "lucide-react";
import { enc } from "@/lib/api";
import { cn } from "@/lib/cn";
import { dongHo } from "@/lib/format";
import { useThaoTac } from "@/api/thao-tac";
import { Badge, Button, IconButton } from "@/components/ui/core";
import type { QuyTrinh, VideoKe } from "./kieu";

function AnhBia({ v }: { v: VideoKe }) {
  const [loi, setLoi] = useState(false);
  return v.anh && !loi ? (
    <img src={`/api/library/${enc(v.id)}/thumb${v.anh_vi ? "?lang=vi" : ""}`} alt="" loading="lazy" onError={() => setLoi(true)} className="aspect-video w-20 shrink-0 self-start rounded bg-surface-3 object-cover" />
  ) : (
    <div className="flex aspect-video w-20 shrink-0 items-center justify-center self-start rounded bg-surface-3 text-subtle">
      <Film className="size-4" />
    </div>
  );
}

/** Dời phần tử `tu` sang chỗ của `den` (thả lên một hàng = lấy đúng vị trí của hàng đó). */
function doi<T>(ds: T[], tu: number, den: number): T[] {
  const ra = [...ds];
  const [x] = ra.splice(tu, 1);
  ra.splice(den, 0, x);
  return ra;
}

export function HangChoQt({ w }: { w: QuyTrinh }) {
  const tt = useThaoTac();
  const lamNot = w.next.filter((v) => v.finishing);
  const soLanToi = w.next.filter((v) => !v.finishing).length;
  const [ds, setDs] = useState<VideoKe[]>(w.pick);
  const [keo, setKeo] = useState<string | null>(null);
  const [tren, setTren] = useState<string | null>(null);
  const dangLuu = useRef(false);
  // Dữ liệu server đổi (video xong, video mới về) thì theo server, trừ lúc đang kéo hay đang lưu thứ tự vừa xếp (tránh nháy về thứ tự cũ)
  const khoa = w.pick.map((v) => v.id).join(",");
  useEffect(() => {
    if (!keo && !dangLuu.current) setDs(w.pick);
  }, [khoa]); // eslint-disable-line react-hooks/exhaustive-deps

  const gui = async (ids: string[]) => {
    dangLuu.current = true;
    await tt.xepThuTuVideo(w.id, ids);
    dangLuu.current = false;
  };
  const luu = (moi: VideoKe[]) => {
    setDs(moi);
    gui(moi.map((v) => v.id));
  };
  const dichChuyen = (tu: number, den: number) => {
    if (tu !== den && den >= 0 && den < ds.length) luu(doi(ds, tu, den));
  };

  return (
    <div>
      <div className="flex items-center gap-2">
        <span className="nhan-nho whitespace-nowrap">Hàng chờ xử lý ({w.stats.pending})</span>
        <span className="text-[11.5px] whitespace-nowrap text-subtle">· lần tới chạy {soLanToi + lamNot.length} video</span>
        {w.thu_tu_rieng && (
          <Button size="xs" variant="ghost" className="ml-auto" icon={<RotateCcw className="size-3" />} title="Bỏ thứ tự đã xếp: video làm lại trước, rồi video cũ nhất trước" onClick={() => gui([])}>
            Về thứ tự mặc định
          </Button>
        )}
      </div>
      <p className="mb-1.5 text-[11.5px] text-subtle">
        Kéo thả hoặc dùng mũi tên để đổi thứ tự, video đứng đầu chạy trước{w.thu_tu_rieng ? "; video mới về sau xếp cuối theo thứ tự mặc định" : " (mặc định: video làm lại trước, rồi video cũ nhất)"}.
      </p>
      {lamNot.length > 0 && (
        <ul className="mb-2 divide-y divide-line rounded-lg border border-line">
          {lamNot.map((v) => (
            <li key={v.id} className="flex items-center gap-2.5 px-3 py-1.5 text-[12.5px]">
              <AnhBia v={v} />
              <span className="min-w-0 flex-1 truncate" title={v.title}>{v.title}</span>
              <Badge tone="accent" title="Đã dựng xong: lần tới chỉ lưu thành phẩm / cắt bản phụ, không dựng lại; luôn làm trước video chờ xử lý">
                Làm nốt
              </Badge>
            </li>
          ))}
        </ul>
      )}
      {ds.length ? (
        <ul className="max-h-[460px] divide-y divide-line overflow-y-auto rounded-lg border border-line">
          {ds.map((v, k) => (
            <li
              key={v.id}
              draggable
              onDragStart={(e) => {
                setKeo(v.id);
                e.dataTransfer.effectAllowed = "move";
                e.dataTransfer.setData("text/plain", v.id);
              }}
              onDragOver={(e) => {
                e.preventDefault();
                if (tren !== v.id) setTren(v.id);
              }}
              onDrop={(e) => {
                e.preventDefault();
                const tu = ds.findIndex((x) => x.id === keo);
                setKeo(null);
                setTren(null);
                if (tu >= 0) dichChuyen(tu, k);
              }}
              onDragEnd={() => {
                setKeo(null);
                setTren(null);
              }}
              className={cn(
                "flex items-center gap-2.5 px-2 py-1.5 text-[12.5px]",
                k < soLanToi && "bg-surface-2",
                keo === v.id && "opacity-50",
                tren === v.id && keo && keo !== v.id && "bg-accent/10",
                k === soLanToi && k > 0 && "border-t-2 border-t-line-strong",
              )}
            >
              <GripVertical className="size-3.5 shrink-0 cursor-grab text-subtle" aria-hidden />
              <span className="so w-5 shrink-0 text-right text-[11px] text-subtle">{k + 1}</span>
              <AnhBia v={v} />
              <div className="min-w-0 flex-1">
                <Link to={`/kho?mo=${enc(v.id)}`} className="line-clamp-2 leading-[17px] hover:text-accent" title={v.title} draggable={false}>
                  {v.title}
                </Link>
                <div className="mt-0.5 flex flex-wrap items-center gap-1 text-[11px] text-subtle">
                  {k < soLanToi && <Badge tone="accent">Lần tới</Badge>}
                  {v.retry && <Badge tone="warn" title={v.error ?? undefined}>thử lại {v.attempts}/{w.max_attempts}</Badge>}
                  <span className="truncate">{v.channel}</span>
                  {v.duration ? <span className="so">· {dongHo(v.duration)}</span> : null}
                </div>
              </div>
              <div className="flex shrink-0 items-center">
                <IconButton label="Đưa lên đầu hàng" className="size-7" disabled={k === 0} onClick={() => dichChuyen(k, 0)}>
                  <ChevronsUp className="size-3.5" />
                </IconButton>
                <IconButton label="Lên một bậc" className="size-7" disabled={k === 0} onClick={() => dichChuyen(k, k - 1)}>
                  <ArrowUp className="size-3.5" />
                </IconButton>
                <IconButton label="Xuống một bậc" className="size-7" disabled={k === ds.length - 1} onClick={() => dichChuyen(k, k + 1)}>
                  <ArrowDown className="size-3.5" />
                </IconButton>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        !lamNot.length && <p className="text-[12px] text-subtle">Không có video chờ trong nguồn đã chọn.</p>
      )}
      {w.stats.pending > ds.length && ds.length > 0 && (
        <p className="mt-1 text-[11.5px] text-subtle">Hiện {ds.length} video đầu; {w.stats.pending - ds.length} video sau giữ thứ tự mặc định, đứng sau các video này.</p>
      )}
    </div>
  );
}
