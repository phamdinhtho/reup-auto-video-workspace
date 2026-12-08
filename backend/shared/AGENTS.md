# backend/shared/

Thứ dùng chung, không có route: `constants/`, `tac_vu/`, `trinh_duyet/`.

Thuộc backend AutoReup: cấu trúc domain và quy ước chung (route mỏng, `models/`, hằng số hai cấp, chiều phụ thuộc, `database/`) ở [../AGENTS.md](../AGENTS.md); ngữ cảnh project ở [../../AGENTS.md](../../AGENTS.md). Mục liên quan nhiều module nằm ở module chứa hàm chính: không thấy ở đây thì tìm tên hàm trong `backend/*/AGENTS.md`.

## Thành phần

`backend/shared/` là domain không có route; mỗi LOẠI thứ dùng chung là một thư mục riêng, chỉ lập thư mục mới khi có thứ thực sự được ít nhất ba domain (kể cả `main.py`) dùng. Chọn theo số domain import (đo 14/11/2026): `cau_hinh` 9 domain, `co_so_tac_vu` 6, `trinh_duyet_chung` 3, `dieu_khien_trinh_duyet` 4 (lớp lưu trữ, vốn được 8 domain dùng, có thư mục riêng `backend/database/`, xem [../database/AGENTS.md](../database/AGENTS.md)). Import: `from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU`. Mô hình pydantic không còn ở `shared`: mỗi domain giữ `models/` của mình (xem mục `models/` ở [../AGENTS.md](../AGENTS.md)).
