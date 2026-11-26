// Chuyển một video gốc vào quy trình (GET/POST/DELETE /api/library/{id}/workflow), port pages/library/quy-trinh.js.
// Dùng cho video tải lẻ mà nguồn của quy trình không lấy được. Video đã có quy trình thì server trả 409 kèm `conflict`:
// hỏi lại rồi mới gửi `force`. Video đã gán tay thì có nút gỡ để trở lại chọn theo nguồn.
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, del, enc, get, post } from "@/lib/api";
import type { MucKho } from "@/api/types";
import { Button, ErrorBox, Field, SkeletonRows } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useConfirm, useToast } from "@/components/ui/feedback";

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
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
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

  const xong = () => {
    qc.invalidateQueries({ queryKey: ["kho"] });
    qc.invalidateQueries({ queryKey: ["kho-quy-trinh", id] });
    onClose();
  };
  const gui = async (force = false): Promise<void> => {
    setBan(true);
    try {
      const d = await post<{ changed?: boolean; message?: string; workflow?: { name?: string } }>(`/api/library/${enc(id)}/workflow`, { workflow_id: chon, force });
      const ten = d.workflow?.name ? `«${d.workflow.name}»` : "quy trình";
      toast(d.changed ? `Đã chuyển video vào ${ten}; quy trình sẽ lấy nó ở lần chạy tới` : d.message || `Video đã thuộc ${ten}`, "ok");
      xong();
    } catch (e) {
      const body = e instanceof ApiError ? (e.body as { conflict?: boolean; detail?: string; workflow?: { name?: string } } | undefined) : undefined;
      if (e instanceof ApiError && e.status === 409 && body?.conflict && !force) {
        setBan(false);
        const ten = body.workflow?.name ? `«${body.workflow.name}»` : "quy trình này";
        if (await confirm({ title: "Video đã có quy trình", body: `${body.detail ?? e.message} Vẫn chuyển video vào ${ten}?`, confirm: "Vẫn chuyển", danger: true })) return gui(true);
        return;
      }
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setBan(false);
  };
  const go = async () => {
    setBan(true);
    try {
      await del(`/api/library/${enc(id)}/workflow`);
      toast("Đã gỡ video khỏi quy trình; video được chọn theo nguồn của các quy trình như trước", "ok");
      xong();
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setBan(false);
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
          <Button variant="primary" loading={ban} disabled={!chon} onClick={() => gui(false)}>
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
