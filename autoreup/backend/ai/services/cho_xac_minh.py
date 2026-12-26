"""Nhớ một AI web chat đang bị Cloudflare đòi xác minh "bạn là con người" (ChatGPT, Claude, Grok), dùng chung cho các module AI web.

Trình duyệt AutoReup điều khiển có cổng gỡ lỗi nên Cloudflare nhận ra và màn xác minh KHÔNG tự qua; AutoReup không giả hay che dấu hiệu tự động hoá
để vượt qua (quy ước của dự án). Cách xử lý, người dùng đã thử được với ChatGPT ngày 21/11/2026: bấm nút Đăng nhập lại của AI đó. Cửa sổ mở ra là
trình duyệt thường (không có cổng gỡ lỗi), người dùng tick ô xác minh rồi đóng cửa sổ, AutoReup mở lại trang để kiểm tra.

Hai lỗi cũ, cùng lỗi AI web #59 (21/11/2026):
- Mỗi lượt hỏi đều mở trang rồi chờ ~25 đến 30 giây mới báo lại đúng lỗi đó. ChatGPT gặp xác minh 34 lần trong 2 giờ, lần nào chuỗi dịch cũng phải
  chờ rồi mới sang AI kế tiếp.
- Đăng nhập lại xong thì thẻ của AI, trạng thái AI ở Tổng quan và bảng lỗi AI web vẫn báo lỗi xác minh.

`ChoXacMinh` giữ dấu "đang chờ xác minh":
- Trong `NGHI` giây sau lần gặp gần nhất, lượt hỏi báo lỗi NGAY, không mở trang. Quá thời gian đó thì lượt kế tiếp thử thật một lần, vì Cloudflare
  có thể đã thôi đòi.
- Kiểm tra kết nối và đăng nhập luôn thử thật.
- Khi trang vào được (đăng nhập lại, kiểm tra, hoặc lượt hỏi thành công), dấu bị xoá và các lỗi Cloudflare của AI đó trong bảng lỗi AI web được
  đánh dấu đã sửa.
- Dấu chỉ nằm trong bộ nhớ: khởi động lại server thì lượt đầu tiên thử thật.
"""
import threading
import time

from backend.ai.services import loi_ai_web

NGHI = 15 * 60          # giây sau lần gặp xác minh gần nhất mà lượt hỏi báo lỗi ngay, không mở trang


def thong_bao(trang: str, ten: str, nut: str = "", them: str = "") -> str:
    """Câu báo lỗi khi gặp màn xác minh. Cách xử lý đứng TRƯỚC lời giải thích vì trạng thái AI ở Tổng quan chỉ hiện ~160 ký tự đầu. `nut`: tên nút
    đăng nhập trên thẻ của AI (mặc định "Đăng nhập lại <tên>"); `them`: câu thêm sau cách xử lý (cách khác riêng của AI đó)."""
    return (f"{trang} đang đòi xác minh \"bạn là con người\" (Cloudflare). Cách xử lý: bấm nút {nut or 'Đăng nhập lại ' + ten}, tick ô xác minh trong "
            f"cửa sổ vừa mở rồi đóng cửa sổ đó, AutoReup sẽ tự kiểm tra lại.{' ' + them if them else ''} Trong lúc chờ, việc cần {ten} báo lỗi ngay "
            "(chuyển sang AI khác nếu có). Cloudflare nhận ra trình duyệt do AutoReup điều khiển, AutoReup không giả dấu hiệu tự động hoá để vượt qua.")


class ChoXacMinh:
    """Dấu "đang chờ xác minh Cloudflare" của MỘT AI (`nguon` là tên nguồn trong bảng lỗi AI web: chatgpt, claude, grok...)."""

    def __init__(self, nguon: str, nghi: float | None = None):
        self.nguon = nguon
        self.nghi = NGHI if nghi is None else nghi
        self._tu = 0.0
        self._khoa = threading.Lock()

    def gap(self) -> None:
        """Vừa mở trang và gặp màn xác minh. Đo bằng `time.monotonic` (không theo đồng hồ hệ thống, không bị đồng hồ giả của test làm lệch)."""
        with self._khoa:
            self._tu = time.monotonic()

    def can_xac_minh(self) -> bool:
        """Lần mở trang gần nhất gặp xác minh và chưa vào lại được trang từ đó: giao diện nhắc người dùng bấm Đăng nhập lại."""
        return self._tu > 0

    def dang_cho(self) -> bool:
        """Còn trong `nghi` giây sau lần gặp gần nhất: lượt hỏi nên báo lỗi ngay thay vì mở trang chờ."""
        tu = self._tu
        return tu > 0 and time.monotonic() - tu < self.nghi

    def thu_lai(self) -> None:
        """Người dùng vừa đổi thứ có thể gỡ xác minh (nhập cookie mới): bỏ dấu để lượt kế tiếp thử thật, KHÔNG đánh dấu lỗi đã sửa (chưa kiểm)."""
        with self._khoa:
            self._tu = 0.0

    def xong(self, dang_nhap_lai: bool = False) -> None:
        """Trang đã vào được. Có dấu, hoặc vừa đăng nhập lại thành công (`dang_nhap_lai`, dấu có thể đã mất do khởi động lại server): xoá dấu và
        đánh dấu đã sửa các lỗi Cloudflare của AI này. Lỗi khi ghi bảng lỗi bị nuốt: không được làm hỏng lượt đã thành công."""
        with self._khoa:
            co_dau, self._tu = self._tu > 0, 0.0
        if co_dau or dang_nhap_lai:
            try:
                loi_ai_web.danh_dau_da_sua_xac_minh(self.nguon)
            except Exception:
                pass
