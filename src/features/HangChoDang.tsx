// Hàng chờ đăng của MỘT việc đăng thành phẩm (tầng Studio) (28/11/2026, người dùng: "giống như quy trình thì studio cũng cần có hàng chờ cho từng lịch"):
// mọi thành phẩm việc này có thể đăng, theo đúng thứ tự việc sẽ đăng (server tính, tối đa 60), kèm ảnh bìa, loại bản, nơi sẽ đăng, trạng thái và nhãn
// "Lần tới" cho các thành phẩm lần chạy tới sẽ đăng; kéo thả hoặc ⤒ ↑ ↓ để đổi thứ tự (PUT /api/tang/studio/viec/{id}/thu-tu, lưu riêng từng việc).
// Giống `pages/quy-trinh/HangChoQt.tsx` của quy trình.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { ArrowDown, ArrowUp, ChevronsUp, Film, GripVertical, RotateCcw } from "lucide-react";
import { ApiError, enc } from "@/lib/api";
import { cn } from "@/lib/cn";
import { dongHo } from "@/lib/format";
import { useHangChoDang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import { KIEU_ANH_BIA } from "@/api/viec";
import type { MucHangChoDang } from "@/api/types";
import { Badge, Button, IconButton, SkeletonRows } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";

const LOAI: Record<string, string> = { chinh: "Video dài", shorts: "Shorts", fb_ngan: "Bản Facebook" };
const TRANG_THAI: Record<MucHangChoDang["trang_thai"], { nhan: string; tone: Tone }> = {
  san_sang: { nhan: "Sẵn sàng", tone: "ok" },
  chua_du: { nhan: "Chưa đủ điều kiện", tone: "warn" },
  cho_anh_bia: { nhan: "Chờ ảnh bìa", tone: "run" },
  cho_video_dai: { nhan: "Chờ video dài lên YouTube", tone: "idle" },
  khong_noi: { nhan: "Không có nơi đăng hợp", tone: "idle" },
};

function AnhBia({ m }: { m: MucHangChoDang }) {
  const [loi, setLoi] = useState(false);
  return m.anh && !loi ? (
    <img src={`/api/library/${enc(m.id)}/thumb${m.anh_vi ? "?lang=vi" : ""}`} alt="" loading="lazy" onError={() => setLoi(true)} className="aspect-video w-20 shrink-0 self-start rounded bg-surface-3 object-cover" />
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

/** "Lần tới" tính lại tại chỗ theo đúng luật của server (thành phẩm sẵn sàng đầu tiên, tối đa `limit`), để vừa đổi thứ tự là thấy ngay. */
function danhDauLanToi(ds: MucHangChoDang[], limit: number): MucHangChoDang[] {
  let n = 0;
  return ds.map((m) => {
    const lanToi = m.trang_thai === "san_sang" && n < limit;
    if (lanToi) n++;
    return lanToi === m.lan_toi ? m : { ...m, lan_toi: lanToi };
  });
}

export function HangChoDang({ viecId }: { viecId: string }) {
  const tt = useThaoTac();
  const q = useHangChoDang(viecId, true);
  const hc = q.data;
  const [ds, setDs] = useState<MucHangChoDang[]>(hc?.ds ?? []);
  const [keo, setKeo] = useState<string | null>(null);
  const [tren, setTren] = useState<string | null>(null);
  const dangLuu = useRef(false);
  // Dữ liệu server đổi (thành phẩm đã đăng, thành phẩm mới về, trạng thái đổi) thì theo server, trừ lúc đang kéo hay đang lưu thứ tự vừa xếp
  const khoa = (hc?.ds ?? []).map((m) => `${m.id}:${m.trang_thai}`).join(",");
  useEffect(() => {
    if (!keo && !dangLuu.current) setDs(hc?.ds ?? []);
  }, [khoa]); // eslint-disable-line react-hooks/exhaustive-deps

  if (q.isPending) return <SkeletonRows n={2} />;
  if (q.isError || !hc) {
    const cu = q.error instanceof ApiError && q.error.status === 404 && q.error.message === "Not Found";
    return (
      <p className="text-[12px] text-warn">
        {cu ? "AutoReup chưa có hàng chờ đăng: máy chủ cần nạp bản mới (tự nạp khi máy rảnh, hoặc khởi động lại AutoReup)." : `Không đọc được hàng chờ: ${q.error instanceof Error ? q.error.message : "không rõ lỗi"}`}
      </p>
    );
  }

  const limit = hc.limit;
  const hien = danhDauLanToi(ds, limit);
  const soLanToi = hien.filter((m) => m.lan_toi).length;
  const gui = async (ids: string[]) => {
    dangLuu.current = true;
    await tt.xepThuTuDang(viecId, ids);
    dangLuu.current = false;
  };
  const luu = (moi: MucHangChoDang[]) => {
    setDs(moi);
    gui(moi.map((m) => m.id));
  };
  const dichChuyen = (tu: number, den: number) => {
    if (tu !== den && den >= 0 && den < ds.length) luu(doi(ds, tu, den));
  };

  return (
    <div>
      <div className="flex items-center gap-2">
        <span className="nhan-nho whitespace-nowrap">Hàng chờ đăng ({hc.tong})</span>
        <span className="text-[11.5px] whitespace-nowrap text-subtle">
          · lần tới đăng {soLanToi}/{limit} thành phẩm
        </span>
        {hc.anh_bia && (
          <span className="min-w-0 truncate text-[11.5px] text-subtle" title={KIEU_ANH_BIA.find((k) => k.kieu === hc.anh_bia)?.mo_ta}>
            · ảnh bìa: {KIEU_ANH_BIA.find((k) => k.kieu === hc.anh_bia)?.nhan ?? hc.anh_bia}
          </span>
        )}
        {hc.thu_tu_rieng && (
          <Button size="xs" variant="ghost" className="ml-auto" icon={<RotateCcw className="size-3" />} title="Bỏ thứ tự đã xếp: thành phẩm cũ nhất đăng trước" onClick={() => gui([])}>
            Về thứ tự mặc định
          </Button>
        )}
      </div>
      <p className="mb-1.5 text-[11.5px] text-subtle">
        Kéo thả hoặc dùng mũi tên để đổi thứ tự, thành phẩm đứng đầu đăng trước; thành phẩm chưa đủ điều kiện được bỏ qua tới khi đủ
        {hc.thu_tu_rieng ? ", thành phẩm mới về sau xếp cuối theo thứ tự mặc định." : " (mặc định: thành phẩm cũ nhất trước)."}
      </p>
      {hien.length ? (
        <ul className="max-h-[460px] divide-y divide-line overflow-y-auto rounded-lg border border-line">
          {hien.map((m, k) => {
            const t = TRANG_THAI[m.trang_thai];
            return (
              <li
                key={m.id}
                draggable
                onDragStart={(e) => {
                  setKeo(m.id);
                  e.dataTransfer.effectAllowed = "move";
                  e.dataTransfer.setData("text/plain", m.id);
                }}
                onDragOver={(e) => {
                  e.preventDefault();
                  if (tren !== m.id) setTren(m.id);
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
                  m.lan_toi && "bg-surface-2",
                  keo === m.id && "opacity-50",
                  tren === m.id && keo && keo !== m.id && "bg-accent/10",
                )}
              >
                <GripVertical className="size-3.5 shrink-0 cursor-grab text-subtle" aria-hidden />
                <span className="so w-5 shrink-0 text-right text-[11px] text-subtle">{k + 1}</span>
                <AnhBia m={m} />
                <div className="min-w-0 flex-1">
                  <Link to={`/kho?mo=${enc(m.id)}`} className="line-clamp-2 leading-[17px] hover:text-accent" title={m.title} draggable={false}>
                    {m.title}
                  </Link>
                  <div className="mt-0.5 flex flex-wrap items-center gap-1 text-[11px] text-subtle">
                    {m.lan_toi && <Badge tone="accent">Lần tới</Badge>}
                    <Badge tone="idle">{LOAI[m.phu ?? "chinh"]}</Badge>
                    {m.trang_thai !== "san_sang" &&
                      (m.trang_thai === "chua_du" ? (
                        <Link to={`/ket-qua?id=${enc(m.id)}`} title={m.ly_do.join("; ") || undefined} draggable={false}>
                          <Badge tone={t.tone}>{t.nhan}</Badge>
                        </Link>
                      ) : (
                        <Badge tone={t.tone} title={m.ly_do.join("; ") || undefined}>
                          {t.nhan}
                        </Badge>
                      ))}
                    {m.duration ? <span className="so">{dongHo(m.duration)}</span> : null}
                    {m.dich.length ? <span className="truncate">· {m.dich.join(", ")}</span> : null}
                  </div>
                  {(m.trang_thai === "chua_du" || m.trang_thai === "cho_anh_bia") && m.ly_do[0] && (
                    <div className="mt-0.5 truncate text-[11px] text-subtle" title={m.ly_do.join("; ")}>
                      {m.ly_do[0]}
                    </div>
                  )}
                </div>
                <div className="flex shrink-0 items-center">
                  <IconButton label="Đưa lên đầu hàng" className="size-7" disabled={k === 0} onClick={() => dichChuyen(k, 0)}>
                    <ChevronsUp className="size-3.5" />
                  </IconButton>
                  <IconButton label="Lên một bậc" className="size-7" disabled={k === 0} onClick={() => dichChuyen(k, k - 1)}>
                    <ArrowUp className="size-3.5" />
                  </IconButton>
                  <IconButton label="Xuống một bậc" className="size-7" disabled={k === hien.length - 1} onClick={() => dichChuyen(k, k + 1)}>
                    <ArrowDown className="size-3.5" />
                  </IconButton>
                </div>
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="text-[12px] text-subtle">Không có thành phẩm nào chờ đăng của việc này.</p>
      )}
      {hc.tong > hien.length && hien.length > 0 && (
        <p className="mt-1 text-[11.5px] text-subtle">
          Hiện {hien.length} thành phẩm đầu; {hc.tong - hien.length} thành phẩm sau giữ thứ tự mặc định, đứng sau các thành phẩm này.
        </p>
      )}
    </div>
  );
}
