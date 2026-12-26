// Chọn chế độ hiển thị khi đăng YouTube: Công khai | Riêng tư (12/12/2026, người dùng: "youtube có chọn Riêng tư và công khai, còn facebook là mặc định
// công khai không cần sửa"). Dùng ở hộp việc đăng (`HopThoaiViec`), hộp đăng một video ở Kho (`HopDangKho`) và trang Reels; gửi `yt_hien_thi`.
import type { HienThiYt } from "@/api/types";
import { HIEN_THI_YT } from "@/api/viec";
import { Seg } from "@/components/ui/core";

export function ChonHienThiYt({ value, onChange, className }: { value: HienThiYt; onChange: (v: HienThiYt) => void; className?: string }) {
  return (
    <span role="group" aria-label="Chế độ hiển thị trên YouTube" className={className}>
      <Seg value={value} onChange={onChange} items={HIEN_THI_YT} />
    </span>
  );
}

/** Nói rõ Riêng tư nghĩa là gì và khác Công khai ở đâu trong dây chuyền; hiện khi chọn Riêng tư. */
export function GhiChuRiengTu({ className }: { className?: string }) {
  return (
    <p className={className ?? "text-[11.5px] leading-4 text-muted"}>
      Riêng tư: chỉ chủ kênh xem được, muốn công khai thì đổi ở YouTube Studio. AutoReup vẫn tính là đã đăng, không đo lượt xem và không bình luận link này dưới bài Facebook.
    </p>
  );
}
