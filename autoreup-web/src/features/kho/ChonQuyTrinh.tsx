// Chuyển một video gốc vào quy trình (GET/POST/DELETE /api/library/{id}/workflow), port pages/library/quy-trinh.js.
// Dùng cho video tải lẻ mà nguồn của quy trình không lấy được. Video đã có quy trình thì server trả 409 kèm `conflict`:
// hỏi lại rồi mới gửi `force`. Video đã gán tay thì có nút gỡ để trở lại chọn theo nguồn.
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { enc, get } from "@/lib/api";
import { useThaoTac } from "@/api/thao-tac";
import type { MucKho } from "@/api/types";
import { Button, ErrorBox, Field, SkeletonRows } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";

interface HienTai {
  id?: string;
  name?: string;
  reason: "assigned" | "flow" | "source" | string;
  status?: string;
}
interface ThongTin {
  current: HienTai | null;
  workflows: { id: string; name: string; mode: string; sources: string[] }[];
}

function moTaHienTai(c: HienTai) {
  const ten = c.name ? `«${c.name}»` : "";
  if (c.reason === "assigned") return `Đã gán vào quy trình ${ten}.`;
  if (c.reason === "flow") return ten ? `Đã được quy trình ${ten} xử lý.` : "Đã được xử lý bằng tay.";
  return `Nằm trong nguồn của quy trình ${ten}, quy trình này sẽ tự lấy video.`;
}

export function ChonQuyTrinh({ m, onClose }: { m: MucKho | null; onClose: () => void }) {
  const thaoTac = useThaoTac();
  const id = m?.id ?? "";
  const tt = useQuery({ queryKey: ["kho-quy-trinh", id], enabled: !!id, queryFn: ({ signal }) => get<ThongTin>(`/api/library/${enc(id)}/workflow`, signal), staleTime: 0 });
  const [chon, setChon] = useState("");
  const [ban, setBan] = useState(false);
  useEffect(() => {
    const d = tt.data;
    if (!d) return;
    const cur = d.current?.id && d.workflows.some((w) => w.id === d.current?.id) ? d.current.id : d.workflows[0]?.id;
    setChon(cur ?? "");
  }, [tt.data]);
  if (!m) return null;

  const gui = async () => {
    setBan(true);
    const ok = await thaoTac.chuyenVaoQuyTrinh(id, chon);
    setBan(false);
    if (ok) onClose();
  };
  const go = async () => {
    setBan(true);
    const ok = await thaoTac.goKhoiQuyTrinh(id);
    setBan(false);
    if (ok) onClose();
  };

  const cur = tt.data?.current;
  return (
    <Dialog
      open
      onClose={onClose}
      size="sm"
      title="Chuyển vào quy trình"
      sub={m.title}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Huỷ
          </Button>
          {cur?.reason === "assigned" && (
            <Button disabled={ban} onClick={go} title="Video trở lại được chọn theo nguồn của các quy trình">
              Gỡ khỏi quy trình
            </Button>
          )}
          <Button variant="primary" loading={ban} disabled={!chon} onClick={gui}>
            Chuyển vào quy trình
          </Button>
        </>
      }
    >
      {tt.isPending ? (
        <SkeletonRows n={2} />
      ) : tt.isError ? (
        <ErrorBox error={tt.error} onRetry={() => tt.refetch()} />
      ) : !tt.data.workflows.length ? (
        <p className="text-[13px] text-subtle">Chưa có quy trình nào. Tạo quy trình ở trang Cấu hình quy trình trước.</p>
      ) : (
        <div className="space-y-3 text-[13px]">
          <p className="text-muted">Quy trình được chọn sẽ lấy video này ở lần chạy tới, dù kênh của nó không nằm trong nguồn nào. Các quy trình khác không lấy nó nữa.</p>
          {cur && <p className="text-muted">Hiện tại: {moTaHienTai(cur)}</p>}
          <Field label="Quy trình">
            <select className="o-nhap" value={chon} onChange={(e) => setChon(e.target.value)}>
              {tt.data.workflows.map((w) => (
                <option key={w.id} value={w.id}>
                  {(w.name || "(Chưa đặt tên)") + (w.mode === "original" ? " · giữ video gốc" : "") + (cur?.id === w.id ? " (hiện tại)" : "")}
                </option>
              ))}
            </select>
          </Field>
        </div>
      )}
    </Dialog>
  );
}
