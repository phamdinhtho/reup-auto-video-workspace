// Ảnh đại diện của một nơi đăng (kênh YouTube / Page Facebook / tài khoản TikTok): ảnh server đã chụp lúc đọc thông tin nơi đăng (GET /api/dang/anh/{id});
// chưa có ảnh hoặc ảnh lỗi thì hiện chữ cái đầu của tên. Dùng ở trang Đăng & nơi đăng và hộp tạo / sửa việc đăng (29/11/2026).
import { useState } from "react";
import { cn } from "@/lib/cn";

export function AnhNoiDang({ id, ten, anhLuc, className = "size-8" }: { id: string; ten: string; anhLuc?: number | null; className?: string }) {
  const [loi, setLoi] = useState(false);
  if (loi)
    return (
      <span aria-hidden="true" className={cn("flex shrink-0 items-center justify-center rounded-full bg-surface-3 text-[11px] font-semibold text-muted", className)}>
        {(ten || "?").slice(0, 1).toUpperCase()}
      </span>
    );
  return (
    <img
      src={`/api/dang/anh/${encodeURIComponent(id)}${anhLuc ? `?v=${anhLuc}` : ""}`}
      alt=""
      className={cn("shrink-0 rounded-full border border-line object-cover", className)}
      onError={() => setLoi(true)}
    />
  );
}
