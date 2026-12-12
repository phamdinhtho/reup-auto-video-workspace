// Ảnh bìa nhỏ của một mục Kho trong các danh sách chờ (hàng chờ quy trình, hàng chờ đăng, hàng đợi xử lý); không có ảnh hoặc ảnh hỏng thì ô xám có biểu tượng phim.
import { useState } from "react";
import { Film } from "lucide-react";
import { enc } from "@/lib/api";

export function AnhBiaNho({ m }: { m: { id: string; anh?: boolean; anh_vi?: boolean } }) {
  const [loi, setLoi] = useState(false);
  return m.anh && !loi ? (
    <img src={`/api/library/${enc(m.id)}/thumb${m.anh_vi ? "?lang=vi" : ""}`} alt="" loading="lazy" onError={() => setLoi(true)} className="aspect-video w-20 shrink-0 self-start rounded bg-surface-3 object-cover" />
  ) : (
    <div className="flex aspect-video w-20 shrink-0 items-center justify-center self-start rounded bg-surface-3 text-subtle">
      <Film className="size-4" />
    </div>
  );
}
