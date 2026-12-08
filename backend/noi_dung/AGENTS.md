# backend/noi_dung/

Tab Nội dung: Page, kế hoạch, bài, mẫu prompt, sản xuất chữ và ảnh, đăng bài lên Page Facebook (SQLite `noi_dung.db`).

Thuộc backend AutoReup: cấu trúc domain và quy ước chung (route mỏng, `models/`, hằng số hai cấp, chiều phụ thuộc, `database/`) ở [../AGENTS.md](../AGENTS.md); ngữ cảnh project ở [../../AGENTS.md](../../AGENTS.md). Mục liên quan nhiều module nằm ở module chứa hàm chính: không thấy ở đây thì tìm tên hàm trong `backend/*/AGENTS.md`.

## Thành phần

- **services:** `du_lieu` (SQL: Page, kế hoạch, bài, phiên bản, ảnh, mẫu prompt, lần chạy), `prompt` (3 mẫu + định dạng trả lời cố định + đọc kết quả), `san_xuat` (hai hàng đợi: chữ qua Claude, ảnh qua Gemini rồi Meta), `lich` (bộ hẹn giờ theo Page), `nhap_facebook` (nhập Page Facebook từ Nơi đăng + AI đề xuất chủ đề), `dang_bai` (đăng bài lên Page Facebook bằng bộ đăng có sẵn, nhiều lớp chặn, xem AGENTS.md gốc), `prompt_hai` (mẫu prompt kiểu ngắn hài hước), `anh_phu_de` (vẽ phụ đề tiếng Việt đủ dấu lên ảnh)
- **routes:** `noi_dung` (`/api/noi-dung`)
