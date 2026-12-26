"""Chờ một việc chạy nền (quy trình, lấy video từ kênh) xong để việc lịch của tầng ghi KẾT QUẢ THẬT.

Trước đây các việc này chỉ KHỞI ĐỘNG việc nền rồi trả ngay, nên lần chạy của việc lịch luôn ghi "xong" dù việc nền lỗi sau đó: trang Điều phối hiện dấu
thành công giả và không việc nào báo lỗi. Hàm của tầng nay chờ việc nền kết thúc (tầng chỉ chạy một việc một lúc, chờ không chặn việc nào khác của tầng
đó) rồi dựng kết quả từ trạng thái cuối."""
import time

CHO_TOI_DA = 12 * 3600        # giây: quá lâu thì thôi chờ, ghi "vẫn đang chạy" (việc nền vẫn chạy tiếp, kết quả thật xem ở chỗ của nó)
NHIP = 2.0                    # giây giữa hai lần hỏi trạng thái


def cho(lay_trang_thai, da_xong, han: float | None = None, nhip: float | None = None) -> dict:
    """Hỏi `lay_trang_thai()` (trả dict trạng thái) cho tới khi `da_xong(trang_thai)` đúng; trả trạng thái cuối cùng đọc được, kể cả khi hết `han` giây
    (khi đó `da_xong` vẫn sai: người gọi tự quyết ghi gì)."""
    han = CHO_TOI_DA if han is None else han
    nhip = NHIP if nhip is None else nhip
    ket_thuc = time.time() + han
    trang_thai = lay_trang_thai()
    while not da_xong(trang_thai) and time.time() < ket_thuc:
        time.sleep(nhip)
        trang_thai = lay_trang_thai()
    return trang_thai
