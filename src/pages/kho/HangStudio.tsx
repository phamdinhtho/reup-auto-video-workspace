import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { get, post, put } from "@/lib/api";
import { useToast } from "@/components/ui/feedback";
import { Button } from "@/components/ui/core";

/** Tab Thành phẩm: page Studio mặc định cho nút "Gửi sang Studio" và nút cập nhật trạng thái Studio (chỉ hiện khi Studio đang chạy). */
export function HangStudio() {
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

