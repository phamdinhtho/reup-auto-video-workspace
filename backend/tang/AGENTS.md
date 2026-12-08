# backend/tang/

Ba tầng Lưu trữ / Xử lý video / Studio: đăng ký việc lịch, điều phối theo quy trình, kiểm sẵn sàng, giới hạn kho.

Thuộc backend AutoReup: cấu trúc domain và quy ước chung (route mỏng, `models/`, hằng số hai cấp, chiều phụ thuộc, `database/`) ở [../AGENTS.md](../AGENTS.md); ngữ cảnh project ở [../../AGENTS.md](../../AGENTS.md). Mục liên quan nhiều module nằm ở module chứa hàm chính: không thấy ở đây thì tìm tên hàm trong `backend/*/AGENTS.md`.

## Thành phần

- **services:** `tang_luu_tru`, `tang_xu_ly`, `tang_studio`: đăng ký loại việc lịch của 3 tầng (Lưu trữ / Xử lý video / Studio) vào `he_thong/services/lich_tang.py` (engine việc lịch, SQLite `data/lich_tang.db`, mỗi tầng một luồng hẹn giờ và một khoá). Tầng sau chỉ đọc dữ liệu tầng trước qua Kho. Việc của tầng Lưu trữ và Xử lý chờ việc nền xong (`cho_xong`) để ghi kết quả thật. `ten_viec`: quy ước tên việc lịch ("<quy trình> · <chi tiết>", việc chung "Hệ thống · <việc>") và đổi theo khi quy trình đổi tên. `dieu_phoi`: bảng điều phối theo quy trình lớn (mỗi quy trình ghép việc lấy video của kênh nguồn + lịch quy trình + việc đăng lọc đúng tên, trạng thái và lý do từng khâu, chỉ đọc; trang `tang.html`). Xem `docs/kien-truc-3-tang.md`
- **routes:** `tang` (`/api/tang`, `/api/tang/dieu-phoi`)
