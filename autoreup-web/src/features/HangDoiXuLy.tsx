// Khối "Hàng đợi xử lý" ở đầu tab Xử lý video của Việc lịch (12/12/2026, người dùng: "tới lịch thì thêm video đó vào hàng đợi xử lý khi mà xử lý video đang xử lý
// video khác", rồi "ok, làm khối hàng đợi xử lý đi"): máy đang xử lý video nào tới bước mấy, và các lượt đang chờ (lịch đã tới giờ, lượt bấm tay) đúng thứ tự
// sẽ chạy, kèm video mỗi lượt sẽ lấy. Server tính hết (`GET /api/tang/xu_ly/hang-doi`), ở đây chỉ hiện. Chỉ để xem: bỏ / chạy / xếp thứ tự video nằm ở dòng
// quy trình ngay bên dưới (bấm tên lượt). Link tới khối: `/lich?tang=xu_ly#hang-doi`.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { ListOrdered } from "lucide-react";
import { ApiError, enc } from "@/lib/api";
import { dongHo, gio, thoiLuong } from "@/lib/format";
import { useHangDoiXuLy, useTang } from "@/api/queries";
import type { LuotCho, LuotDangChay, VideoDangChay, VideoSeLay } from "@/api/types";
import { Badge, Button, Card, CardHeader, ErrorBox, Meter, SkeletonRows, Xoay } from "@/components/ui/core";
import { NHAN_BUOC, toneBuoc } from "@/components/ui/tone";
import { AnhBiaNho } from "@/features/AnhBiaNho";
import { ChuanBiTruoc } from "@/features/ChuanBiTruoc";

/** Số video hiện sẵn của mỗi lượt chờ; nhiều hơn thì nút "Xem cả N video". */
const HIEN_SAN = 3;

/** Trạng thái video của lần đang chạy → khoá nhãn dùng chung của các bước. */
const KHOA_BUOC: Record<string, string> = { error: "failed", preparing: "running", queued: "pending", skipped: "skip", cancelled: "skip" };

function Dong({ m, children, phai }: { m: { id: string; title: string; anh?: boolean; anh_vi?: boolean }; children?: ReactNode; phai?: ReactNode }) {
  return (
    <li className="flex items-start gap-2.5 py-1.5">
      <AnhBiaNho m={m} />
      <div className="min-w-0 flex-1">
        <Link to={`/ket-qua?id=${enc(m.id)}`} className="line-clamp-2 text-[12.5px] leading-[17px] hover:text-accent" title={m.title}>
          {m.title || "Video chưa có tên"}
        </Link>
        {children}
      </div>
      {phai}
    </li>
  );
}

function DongDangChay({ v }: { v: VideoDangChay }) {
  const chay = v.trang_thai === "running" || v.trang_thai === "preparing";
  const khoa = KHOA_BUOC[v.trang_thai] ?? v.trang_thai;
  // Câu `dang` của server đã có tên bước thì không nhắc lại tên bước phía trước
  const buoc = v.buoc?.label && !(v.dang ?? "").toLowerCase().includes(v.buoc.label.toLowerCase()) ? v.buoc.label : "";
  const cau = [buoc, v.buoc?.tien_do || v.dang].filter(Boolean).join(" · ");
  const phan = v.buoc?.phan_tram ?? v.phan_tram;
  return (
    <Dong m={v} phai={<Badge tone={toneBuoc(khoa)} spin={chay}>{chay && v.tong ? `${Math.min(v.tong, (v.xong ?? 0) + 1)}/${v.tong} bước` : (NHAN_BUOC[khoa] ?? v.trang_thai)}</Badge>}>
      {chay ? (
        <>
          <p className="mt-0.5 truncate text-[11.5px] text-run" title={cau || undefined}>
            {cau || (v.lam_not ? "Đang lưu thành phẩm" : "Đang chuẩn bị")}
            {phan != null && !/\d\s*%/.test(cau) ? ` · ${Math.round(phan)}%` : ""}
          </p>
          {v.tong ? (
            <div className="mt-1.5 max-w-[320px]">
              <Meter tone="run" value={((v.xong ?? 0) + (phan ?? 0) / 100) / v.tong} label={`Đã xong ${v.xong ?? 0} trên ${v.tong} bước`} />
            </div>
          ) : null}
        </>
      ) : v.loi ? (
        <p className="mt-0.5 line-clamp-2 text-[11.5px] text-err">{v.loi}</p>
      ) : v.duration ? (
        <p className="so mt-0.5 text-[11.5px] text-subtle">{dongHo(v.duration)}</p>
      ) : null}
    </Dong>
  );
}

function DongSeLay({ v }: { v: VideoSeLay }) {
  return (
    <Dong m={v}>
      <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-[11.5px] text-subtle">
        {v.duration ? <span className="so">{dongHo(v.duration)}</span> : null}
        {v.channel ? <span className="truncate">· {v.channel}</span> : null}
        {v.finishing && <Badge tone="idle" title="Đã dựng xong, lượt này chỉ lưu hoặc cắt nốt thành phẩm">Làm nốt</Badge>}
        {v.so_phan ? <Badge tone="idle" title="Video dài: lượt này chia thành các phần trước, rồi xử lý từng phần theo giới hạn video mỗi lần của quy trình">Sẽ chia {v.so_phan} phần</Badge> : null}
        {v.retry && (
          <Badge tone="warn" title={v.error ?? undefined}>
            Thử lại lần {v.attempts + 1}
          </Badge>
        )}
      </p>
    </Dong>
  );
}

const Nguon = ({ l }: { l: { nguon: "lich" | "tay"; viec_ten: string | null } }) => (
  <Badge tone="idle" title={l.viec_ten ? `Việc lịch «${l.viec_ten}»` : undefined}>
    {l.nguon === "lich" ? "Theo lịch" : "Bấm tay"}
  </Badge>
);

function TenLuot({ l }: { l: { ten: string; workflow_id: string | null } }) {
  const lop = "min-w-0 text-[13px] font-medium break-words text-fg";
  return l.workflow_id ? (
    <Link to={`/lich?tang=xu_ly&mo=${enc(l.workflow_id)}`} className={`${lop} hover:text-accent`} title="Mở quy trình này ở danh sách bên dưới">
      {l.ten}
    </Link>
  ) : (
    <span className={lop}>{l.ten}</span>
  );
}

function KhoiDangChay({ l }: { l: LuotDangChay }) {
  return (
    <div>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Xoay />
        <TenLuot l={l} />
        <Nguon l={l} />
        {l.dang_huy && <Badge tone="warn">Đang dừng...</Badge>}
        {l.bat_dau ? <span className="text-[11.5px] text-subtle">từ {gio(l.bat_dau)}</span> : null}
      </div>
      {l.loai === "thu_cong" && <p className="mt-0.5 text-[11.5px] text-subtle">Chạy ngoài hàng đợi: không giữ lượt của quy trình nào.</p>}
      {l.ghi_chu && <p className={l.video.length ? "mt-1 text-[11.5px] text-subtle" : "mt-1 text-[12px] text-run"}>{l.ghi_chu}</p>}
      {l.video.length ? (
        <ul className="mt-1">
          {l.video.map((v) => (
            <DongDangChay key={v.id} v={v} />
          ))}
        </ul>
      ) : l.loai === "quy_trinh" && !l.ghi_chu ? (
        <p className="mt-1 text-[12px] text-subtle">Đang chọn video...</p>
      ) : null}
    </div>
  );
}

function KhoiCho({ l, now }: { l: LuotCho; now: number }) {
  const [het, setHet] = useState(false);
  const hien = het ? l.video : l.video.slice(0, HIEN_SAN);
  const doi = l.cho_tu ? now - l.cho_tu : 0;
  return (
    <li className="flex gap-3 py-3 first:pt-0 last:pb-0">
      <span className="so flex size-6 shrink-0 items-center justify-center rounded-md bg-surface-3 text-[12px] font-semibold text-muted">{l.vi_tri}</span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <TenLuot l={l} />
          <Nguon l={l} />
          {l.cho_tu ? (
            <span className="text-[11.5px] text-subtle">
              chờ từ {gio(l.cho_tu)}
              {doi >= 60 ? ` (${thoiLuong(doi, true)})` : ""}
            </span>
          ) : null}
          {l.khung && <span className="text-[11.5px] text-subtle">khung {l.khung}</span>}
        </div>
        {l.bo_qua ? (
          <p className="mt-1 text-[12px] text-warn">{l.bo_qua}</p>
        ) : (
          <>
            {l.ghi_chu && <p className="mt-1 text-[12px] text-warn">{l.ghi_chu}</p>}
            {hien.length ? (
              <ul className="mt-1">
                {hien.map((v) => (
                  <DongSeLay key={v.id} v={v} />
                ))}
              </ul>
            ) : l.loai === "quy_trinh" && !l.ghi_chu ? (
              <p className="mt-1 text-[12px] text-subtle">Hiện không có video nào chờ xử lý: tới lượt sẽ xong ngay.</p>
            ) : null}
            {l.video.length > HIEN_SAN && (
              <Button size="xs" variant="ghost" onClick={() => setHet((x) => !x)} aria-expanded={het}>
                {het ? "Thu gọn" : `Xem cả ${l.video.length} video`}
              </Button>
            )}
          </>
        )}
      </div>
    </li>
  );
}

/** Lịch chạy quy trình sớm nhất sắp tới, để lúc không có lượt nào chờ vẫn biết bao giờ máy làm tiếp. */
function LichKeTiep() {
  const viec = useTang().data?.find((t) => t.tang === "xu_ly")?.viec ?? [];
  const ke = viec.filter((v) => v.loai === "chay_quy_trinh" && v.bat && v.lan_toi && !v.den_han && v.lan_cuoi?.trang_thai !== "chay").sort((a, b) => a.lan_toi! - b.lan_toi!)[0];
  return ke ? (
    <span>
      {" "}
      Lịch kế tiếp: <b className="font-medium text-fg">{ke.ten}</b> lúc {gio(ke.lan_toi)}.
    </span>
  ) : (
    <span> Chưa có lịch chạy quy trình nào đang bật.</span>
  );
}

export function HangDoiXuLy() {
  const q = useHangDoiXuLy();
  const { hash } = useLocation();
  const khung = useRef<HTMLDivElement>(null);
  const co = !!q.data;
  useEffect(() => {
    if (hash === "#hang-doi" && co) khung.current?.scrollIntoView({ block: "start" });
  }, [hash, co]);
  const d = q.data;
  const cu = q.error instanceof ApiError && q.error.status === 404 && q.error.message === "Not Found";
  return (
    <div id="hang-doi" ref={khung} className="mb-5 scroll-mt-[96px] lg:scroll-mt-[72px]">
      <Card>
        <CardHeader
          icon={<ListOrdered className="size-4" />}
          title="Hàng đợi xử lý"
          goiY="Mỗi lúc máy chỉ chạy một quy trình. Lịch tới giờ (hoặc bạn bấm Chạy) khi máy đang bận thì lượt đó đứng chờ ở đây và tự chạy khi tới lượt, từ trên xuống. Video của mỗi lượt là dự kiến theo Kho lúc này, có thể đổi khi tới lượt."
          sub={d ? `${d.dang_chay.length ? "Đang xử lý" : "Máy đang rảnh"} · ${d.cho.length ? `${d.cho.length} lượt chờ` : "không có lượt chờ"}` : undefined}
        />
        {q.isPending ? (
          <SkeletonRows n={2} />
        ) : !d ? (
          <div className="p-4">
            {cu ? (
              <p className="text-[12px] text-warn">AutoReup chưa có hàng đợi xử lý: máy chủ cần nạp bản mới (tự nạp khi máy rảnh, hoặc khởi động lại AutoReup).</p>
            ) : (
              <ErrorBox error={q.error} onRetry={() => q.refetch()} />
            )}
          </div>
        ) : !d.dang_chay.length && !d.cho.length ? (
          <p className="px-4 py-3.5 text-[12.5px] text-muted">
            Không xử lý video nào và không có lượt nào chờ.
            <LichKeTiep />
          </p>
        ) : (
          <div className="grid grid-cols-1 divide-line max-lg:divide-y lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] lg:divide-x">
            <section className="min-w-0 p-4">
              <h3 className="nhan-nho mb-2">Đang xử lý</h3>
              {d.dang_chay.length ? (
                <div className="space-y-4">
                  {d.dang_chay.map((l) => (
                    <KhoiDangChay key={l.workflow_id ?? l.loai} l={l} />
                  ))}
                </div>
              ) : (
                <p className="text-[12.5px] text-muted">Máy đang rảnh, lượt đầu hàng sắp bắt đầu.</p>
              )}
            </section>
            <section className="min-w-0 p-4">
              <h3 className="nhan-nho mb-2">Đang chờ{d.cho.length ? ` (${d.cho.length})` : ""}</h3>
              {d.cho.length ? (
                <ol className="divide-y divide-line lg:max-h-[520px] lg:overflow-y-auto">
                  {d.cho.map((l) => (
                    <KhoiCho key={l.id} l={l} now={d.now} />
                  ))}
                </ol>
              ) : (
                <p className="text-[12.5px] text-muted">
                  Không có lượt nào chờ.
                  <LichKeTiep />
                </p>
              )}
            </section>
          </div>
        )}
        <ChuanBiTruoc />
      </Card>
    </div>
  );
}
