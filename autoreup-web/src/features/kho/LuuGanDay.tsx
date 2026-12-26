// Khối "Lưu vào Kho gần đây": mọi lượt lưu video vào Kho từ lúc AutoReup khởi động (tải tay, dán nhiều link, quét kênh, các phần còn thiếu của
// video Bilibili nhiều phần), đang chạy / xong / lỗi kèm LÝ DO. Trước đây lý do như "file tải về bị cụt" hay "chỉ dành cho người ủng hộ" chỉ nằm
// trong nhật ký tác vụ, và lô tự xếp hàng không có chỗ nào theo dõi (27/11/2026). Dữ liệu: GET /api/library/jobs (chỉ trong bộ nhớ server).
import { useState } from "react";
import { Link } from "react-router";
import { Archive, ExternalLink, Square } from "lucide-react";
import { useLuuGanDay } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { TacVuLuuKho } from "@/api/types";
import { tuongDoi } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Empty, ErrorBox, Meter, Seg, SkeletonRows, Tag, Xoay } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";

const NHAN_CHAY: Record<string, string> = { queued: "Chờ", analyzing: "Đang phân tích", downloading: "Đang tải", processing: "Đang xử lý" };
/** Lý do "bỏ qua" có chủ đích (không phải lỗi cần sửa): video chỉ dành cho hội viên / người ủng hộ kênh, phần Bilibili trùng nội dung với phần
 *  đã có trong Kho (server `LOI_TRUNG_NOI_DUNG`, 11/12/2026). */
const laBoQua = (loi: string | null) => !!loi && (loi.startsWith("Video chỉ dành cho") || loi.startsWith("Trùng nội dung"));

function trangThai(j: TacVuLuuKho): { nhan: string; tone: Tone } {
  if (j.dang_chay) return { nhan: NHAN_CHAY[j.status] ?? "Đang chạy", tone: "run" };
  if (j.status === "done") return { nhan: "Đã vào Kho", tone: "ok" };
  if (j.status === "cancelled") return { nhan: "Đã huỷ", tone: "idle" };
  if (laBoQua(j.error)) return { nhan: "Bỏ qua", tone: "idle" };
  return { nhan: "Lỗi", tone: "err" };
}

type Loc = "tat_ca" | "chay" | "loi" | "xong";

function Dong({ j }: { j: TacVuLuuKho }) {
  const tt = useThaoTac();
  const s = trangThai(j);
  return (
    <li className="px-4 py-2.5">
      <div className="flex items-start gap-2.5">
        <div className="mt-0.5 w-[92px] shrink-0">
          <Badge tone={s.tone} dot={!j.dang_chay} spin={j.dang_chay}>
            {s.nhan}
          </Badge>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            {j.platform && <Tag>{j.platform}</Tag>}
            <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-fg" title={j.title || j.url}>
              {j.title || j.url}
            </span>
            <span className="shrink-0 text-[11.5px] text-subtle">{j.luc ? tuongDoi(j.luc) : ""}</span>
          </div>
          {j.dang_chay ? (
            <div className="mt-1.5 flex items-center gap-2 text-[11.5px] text-run">
              <Xoay nho />
              <span className="min-w-0 flex-1 truncate">{j.note || NHAN_CHAY[j.status] || "Đang chạy"}</span>
              {j.percent != null && j.percent > 0 && (
                <>
                  <div className="w-24 shrink-0">
                    <Meter value={j.percent / 100} tone="run" />
                  </div>
                  <span className="so w-8 shrink-0 text-right">{Math.round(j.percent)}%</span>
                </>
              )}
            </div>
          ) : j.error && j.status !== "cancelled" ? (
            <p className={laBoQua(j.error) ? "mt-1 line-clamp-2 text-[12px] leading-5 text-muted" : "mt-1 line-clamp-2 text-[12px] leading-5 text-err"} title={j.error}>
              {j.error}
            </p>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {j.item && (
            <Link to={`/kho?mo=${encodeURIComponent(j.item)}`} className="inline-flex h-7 items-center gap-1 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium hover:border-line-strong">
              <Archive className="size-3.5" /> Mở ở Kho
            </Link>
          )}
          {j.dang_chay && (
            <Button size="xs" variant="ghost" icon={<Square className="size-3" />} onClick={() => tt.huyLuuKho(j.id)} title="Huỷ lượt lưu này">
              Huỷ
            </Button>
          )}
          {j.url && /^https?:\/\//.test(j.url) && (
            <a href={j.url} target="_blank" rel="noreferrer" title="Mở link gốc" className="inline-flex size-7 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg">
              <ExternalLink className="size-3.5" />
            </a>
          )}
        </div>
      </div>
    </li>
  );
}

export function LuuGanDay({ soLuong = 30, className }: { soLuong?: number; className?: string }) {
  const q = useLuuGanDay(soLuong);
  const [loc, setLoc] = useState<Loc>("tat_ca");
  const ds = q.data?.jobs ?? [];
  const laLoi = (j: TacVuLuuKho) => !j.dang_chay && j.status !== "done" && j.status !== "cancelled";   // lỗi hoặc bỏ qua có lý do
  const dem = { chay: ds.filter((j) => j.dang_chay).length, loi: ds.filter(laLoi).length, xong: ds.filter((j) => j.status === "done").length };
  const hien = ds.filter((j) => (loc === "tat_ca" ? true : loc === "chay" ? j.dang_chay : loc === "xong" ? j.status === "done" : laLoi(j)));
  return (
    <Card className={className}>
      <CardHeader
        icon={<Archive className="size-4" />}
        title="Lưu vào Kho gần đây"
        goiY="Mọi lượt lưu từ lúc AutoReup khởi động: tải tay, dán link, quét kênh, phần còn thiếu của video nhiều phần"
        actions={
          ds.length > 0 && (
            <Seg
              value={loc}
              onChange={setLoc}
              items={[
                { value: "tat_ca" as Loc, label: "Tất cả", count: ds.length },
                { value: "chay" as Loc, label: "Đang chạy", count: dem.chay, tone: "run" },
                { value: "loi" as Loc, label: "Lỗi / bỏ qua", count: dem.loi, tone: "err" },
                { value: "xong" as Loc, label: "Đã vào Kho", count: dem.xong, tone: "ok" },
              ]}
            />
          )
        }
      />
      {q.isPending ? (
        <SkeletonRows n={3} />
      ) : q.isError && !q.data ? (
        <div className="p-4">
          <ErrorBox error={q.error} onRetry={() => q.refetch()} />
        </div>
      ) : !hien.length ? (
        <Empty icon={<Archive className="size-7" />} title={ds.length ? "Không có lượt lưu nào khớp bộ lọc" : "Chưa có lượt lưu nào từ lúc AutoReup khởi động"} />
      ) : (
        <ul className="max-h-[420px] divide-y divide-line overflow-y-auto">
          {hien.map((j) => (
            <Dong key={j.id} j={j} />
          ))}
        </ul>
      )}
    </Card>
  );
}
