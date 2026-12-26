// Ảnh đại diện (logo) của một kênh nguồn: link ảnh lưu ở "Kênh đã lưu" (GET /api/profiles, trường `avatar`, ảnh ở máy chủ của nền tảng);
// không có ảnh hoặc ảnh lỗi thì hiện chữ cái đầu của tên. Dùng ở trang Kênh đã lưu và ô chọn nguồn của hộp Sửa quy trình (04/12/2026).
import { useState } from "react";
import { cn } from "@/lib/cn";
import type { KenhDaLuu } from "@/api/types";

export function AnhKenh({ anh, ten, size = 36, className }: { anh?: string | null; ten: string; size?: number; className?: string }) {
  const [loi, setLoi] = useState(false);
  const khung = { width: size, height: size };
  if (!anh || loi)
    return (
      <span aria-hidden="true" style={{ ...khung, fontSize: Math.max(9, Math.round(size * 0.38)) }} className={cn("flex shrink-0 items-center justify-center rounded-full bg-surface-3 font-semibold leading-none text-muted", className)}>
        {(ten || "?").slice(0, 1).toUpperCase()}
      </span>
    );
  // Ảnh Bilibili (hdslb.com) chặn khi có Referer của trang khác: không gửi Referer.
  return <img src={anh} alt="" referrerPolicy="no-referrer" loading="lazy" style={khung} className={cn("shrink-0 rounded-full border border-line object-cover", className)} onError={() => setLoi(true)} />;
}

/** Tra kênh đã lưu theo nền tảng + tên kênh ĐÚNG như Kho ghi (mục Kho chỉ có `platform` / `channel`, không có mã kênh). */
export function traKenh(kenh: KenhDaLuu[] | undefined) {
  const bang = new Map<string, KenhDaLuu>();
  for (const k of kenh ?? []) bang.set(`${k.platform.toLowerCase()}/${k.name}`, k);
  return (nenTang: string, ten: string) => bang.get(`${nenTang.toLowerCase()}/${ten}`);
}
