"""Kết nối cơ sở dữ liệu SQLite của backend: MỘT chỗ duy nhất được gọi `sqlite3.connect`.

Backend có ba file SQLite (`data/autoreup.db` chính, `data/noi_dung.db`, `data/lich_tang.db`), mỗi file do một module trong `backend/database/`
quản (`csdl_chinh`, `csdl_noi_dung`, `csdl_lich_tang`: lược đồ, khởi tạo một lần, hàm `ket_noi()`). Các module đó mở kết nối bằng ba hàm dưới
đây; service/route KHÔNG tự `sqlite3.connect` mà import `ket_noi` của DB tương ứng rồi gọi (test `tests/database/test_database.py` canh quy ước này).
Riêng `csdl_lich_tang` (thí điểm SQLModel) đưa ra `phien()` thay `ket_noi()`: engine của nó nhận `creator` gọi lại `mo_sqlite` + `thiet_lap` ở đây.

KHÔNG có kết nối dùng chung giữ lâu: mỗi lời gọi `ket_noi()` mở một kết nối NGẮN rồi đóng. Lý do: kết nối sqlite3 gắn với luồng tạo ra nó
(backend chạy nhiều luồng: route, luồng hẹn giờ, tác vụ nền) nên chia sẻ một kết nối giữa các luồng phải khoá toàn bộ và dễ lỗi; mở kết nối
SQLite rất rẻ (file cục bộ, đã bật WAL cho phép đọc song song với một người ghi). Nếu sau này cần giảm số lần mở thì thêm bộ nhớ đệm theo luồng ở đây
(một kết nối cho mỗi luồng), không đổi chữ ký các hàm.
"""
import sqlite3

TIMEOUT_MAC_DINH = 5.0      # giây chờ khoá ghi của SQLite (giá trị mặc định của sqlite3)


def mo_sqlite(duong_dan, *, timeout: float = TIMEOUT_MAC_DINH, tu_quan_ly_giao_dich: bool = False) -> sqlite3.Connection:
    """Mở file SQLite, chưa thiết lập gì thêm. `tu_quan_ly_giao_dich=True` => `isolation_level=None` (người gọi tự BEGIN/COMMIT hoặc dùng
    autocommit); False => giữ mặc định của sqlite3 (giao dịch ngầm, cần `commit()`)."""
    if tu_quan_ly_giao_dich:
        return sqlite3.connect(str(duong_dan), timeout=timeout, isolation_level=None)
    return sqlite3.connect(str(duong_dan), timeout=timeout)


def thiet_lap(db: sqlite3.Connection, *, hang_ten: bool = True, khoa_ngoai: bool = True, busy_timeout_ms: int | None = None) -> sqlite3.Connection:
    """Thiết lập chuẩn cho một kết nối đã mở: dòng truy cập được theo tên cột, bật khoá ngoại, (tuỳ chọn) thời gian chờ khi file bị khoá.
    Tách khỏi `mo_sqlite` để module nào cần bắt lỗi MỞ file và lỗi THIẾT LẬP bằng hai thông báo khác nhau vẫn làm được."""
    if hang_ten:
        db.row_factory = sqlite3.Row
    if khoa_ngoai:
        db.execute("PRAGMA foreign_keys=ON")
    if busy_timeout_ms is not None:
        db.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
    return db


def mo_ket_noi(duong_dan, *, timeout: float = TIMEOUT_MAC_DINH, tu_quan_ly_giao_dich: bool = True, hang_ten: bool = True,
               khoa_ngoai: bool = True, busy_timeout_ms: int | None = None) -> sqlite3.Connection:
    """Kết nối làm việc thông thường: `mo_sqlite` + `thiet_lap`. Người gọi tự đóng."""
    db = mo_sqlite(duong_dan, timeout=timeout, tu_quan_ly_giao_dich=tu_quan_ly_giao_dich)
    return thiet_lap(db, hang_ten=hang_ten, khoa_ngoai=khoa_ngoai, busy_timeout_ms=busy_timeout_ms)
