"""Luồng nền canh phiên trình duyệt của các AI web chat: đóng cửa sổ khi rảnh quá hạn.

Bảy module AI web (`chat_web`, `chatgpt_web`, `claude_web`, `gemini_web`, `grok_web`, `meta_web`, `qwen_web`) giữ MỘT cửa sổ trình duyệt
giữa các lần hỏi cho nhanh, và cần một luồng nền đóng nó khi không ai dùng. Mỗi module có cùng bộ biến (`_session`, `IDLE_CLOSE`,
`_browser_lock`, `_close_session`) nên vòng canh viết một lần ở đây; từng module truyền vào các hàm lấy biến TẠI LÚC CHẠY (không chụp giá trị
lúc khởi động luồng), để việc gán lại `_session` hay đổi `IDLE_CLOSE` trong test vẫn có tác dụng như khi vòng canh nằm trong chính module.
"""
import time

NHIP_KIEM_TRA = 10.0      # giây giữa hai lần xem phiên có rảnh quá hạn chưa


def canh_phien_ranh(lay_phien, lay_han, lay_khoa, dong_phien, nhip: float = NHIP_KIEM_TRA) -> None:
    """Vòng lặp vô hạn (chạy trong luồng nền daemon): phiên rảnh quá `lay_han()` giây thì đóng bằng `dong_phien()`.

    Chỉ đóng khi giành được khoá trình duyệt ngay (`acquire(blocking=False)`): đang dịch hay đang đăng nhập thì khoá bị giữ, không chen vào.
    `lay_phien()` trả dict phiên có khoá `used` (mốc dùng gần nhất) hoặc None khi chưa có cửa sổ.
    """
    while True:
        time.sleep(nhip)
        phien = lay_phien()
        if phien is None or time.time() - phien["used"] <= lay_han():
            continue
        khoa = lay_khoa()
        if khoa.acquire(blocking=False):
            try:
                dong_phien()
            finally:
                khoa.release()
