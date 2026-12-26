# backend/shared/

Thứ dùng chung, không có route: `constants/`, `tac_vu/`, `trinh_duyet/`.

Thuộc backend AutoReup: cấu trúc domain và quy ước chung (route mỏng, `models/`, hằng số hai cấp, chiều phụ thuộc, `database/`) ở [../AGENTS.md](../AGENTS.md); ngữ cảnh project ở [../../AGENTS.md](../../AGENTS.md). Mục liên quan nhiều module nằm ở module chứa hàm chính: không thấy ở đây thì tìm tên hàm trong `backend/*/AGENTS.md`.

## Thành phần

`backend/shared/` là domain không có route; mỗi LOẠI thứ dùng chung là một thư mục riêng, chỉ lập thư mục mới khi có thứ thực sự được ít nhất ba domain (kể cả `main.py`) dùng. Chọn theo số domain import (đo 14/11/2026): `cau_hinh` 9 domain, `co_so_tac_vu` 6, `trinh_duyet_chung` 3, `dieu_khien_trinh_duyet` 4 (lớp lưu trữ, vốn được 8 domain dùng, có thư mục riêng `backend/database/`, xem [../database/AGENTS.md](../database/AGENTS.md)). Import: `from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU`. Mô hình pydantic không còn ở `shared`: mỗi domain giữ `models/` của mình (xem mục `models/` ở [../AGENTS.md](../AGENTS.md)).

## Thùng rác `data/thung-rac/` (14/12/2026)

`tac_vu/thung_rac.py`: mọi đợt dọn (Kho, tác vụ, file tải lên, "File AutoReup đã tạo") gọi `bo(p)` để chuyển từng file / thư mục vào thùng rồi `do()` MỘT lần khi hết đợt để xoá sạch thùng.

- `bo` trả False khi không chuyển được (file đang mở, khác ổ đĩa vì `LIBRARY_DIR` / `EDIT_DIR` đặt ở ổ khác): nơi gọi phải tự xoá tại chỗ, file của Kho thì vào sổ xoá hụt (`kho_video/services/rac_kho.py`).
- Thứ `do` chưa xoá được nằm lại trong thùng, `don_rac` đổ lại mỗi 10 phút; `tools/kiem_rac.py` liệt kê ở nhóm 6.
- Không phải nơi khôi phục: lần đổ nào cũng xoá mọi thứ trong thùng. Test có dọn file thì vá `thung_rac.THUNG` vào thư mục tạm.

## Trình duyệt chung: chế độ thu nhỏ (14/12/2026)

`trinh_duyet_chung.thu_nho()` (khoá `thu_nho` của `data/trinh_duyet.json`, `TRINH_DUYET_THU_NHO` thắng file, công tắc ở Cài đặt qua `PUT /api/browser`): mọi cửa sổ của trình duyệt chung mở thu nhỏ ở taskbar, trừ cửa sổ đăng nhập (`mo_dang_nhap_thuong`). Ba mảnh, đừng bỏ mảnh nào:

- **Mở:** `THAM_SO_THU_NHO` (ở nền + ngoài màn hình + thu nhỏ sẵn) cho mọi `Target.createTarget`; trình duyệt khởi động bằng `--no-startup-window` rồi `_mo_cua_so_chinh` tạo cửa sổ chính.
- **Bấm taskbar mở ra trong màn hình:** `cua_so_windows.dua_ve_man_hinh` (Win32), vì DevTools không đặt được toạ độ của cửa sổ đang thu nhỏ.
- **Trang không "ngủ":** `_CdpPhamVi._giu_trang_thuc` chạy ở MỌI chế độ ngay sau `Target.attachToTarget`. Tính năng tự gọi `Page.stopScreencast` sẽ làm cửa sổ thu nhỏ chậm còn 1 khung hình mỗi giây và `Page.captureScreenshot` treo.

Số đo và lý do: `docs/memory/ai-web-va-dich.md`, mục cùng ngày.
