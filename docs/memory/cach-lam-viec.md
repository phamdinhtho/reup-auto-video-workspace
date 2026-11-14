# Cách làm việc với người dùng

Sở thích, quy tắc làm việc, kiểm thử an toàn, giao diện chung.

## Cách làm việc với người dùng

### Tự commit khi xong
Làm xong và đã tự kiểm tra một thay đổi thì tự `git commit`, không hỏi lại.
- **Why:** người dùng đã phải nhắc nhiều lần; hỏi lại tốn thêm một lượt.
- **How to apply:** `git add` đúng file liên quan, thông điệp tiếng Việt đúng phong cách repo, kèm Co-Authored-By theo phiên. Không tự `git push`. Không gộp thay đổi của việc khác chưa xong. Báo lại hash và tóm tắt.

### Làm đến đâu lưu đến đó (12/11/2026)
Việc dài chia được thành đơn vị (lô dịch, lần hỏi AI, từng dòng) phải lưu TỪNG đơn vị ngay khi xong, không gom lưu một lần ở cuối.
- **Why:** người dùng bực ("làm đến đâu lưu đến đó chứ? tại sao không lưu lại") khi bản dịch nháp 184 dòng mất sạch lúc server khởi động lại giữa chừng; sau đó họ yêu cầu rà MỌI công đoạn xem cái nào nên lưu từng lô.
- **How to apply:** áp dụng ba điều kiện (đắt, độc lập, nhận ra được bằng khoá nội dung) và cách cài đặt ở [docs/luu-giua-chung.md](../luu-giua-chung.md); chỗ lưu chung là `kho.get/save/clear_checkpoint`. Chỉ lưu đơn vị SẠCH (không lưu kết quả của đường dự phòng kém). Việc mới nhiều lần gọi AI mà quên lưu từng lô là lỗi; thêm test "cắt ngang rồi chạy lại chỉ làm phần thiếu". Sửa file backend khi có lần chạy đang kẹt sẽ cắt nó (server `--reload`): hỏi người dùng trước, hoặc làm trong git worktree.

### Chạy local, không Vercel
Từ 2026-10-04 không deploy Vercel/serverless nữa, chỉ một người dùng chạy local. Gặp mô tả theo Vercel/serverless trong tài liệu thì coi là lỗi thời.
- **How to apply:** tính năng mới mặc định chạy local (ffmpeg, ghi file cục bộ, tiến trình nền), không giữ tương thích serverless.

### Windows, cài mọi thứ vào ổ D
Người dùng chạy trên Windows, muốn phần mềm cài thêm nằm ở `D:\Tools\...` (ffmpeg, whisper, vieneu, bgutil-pot), dữ liệu lớn qua `DATA_DIR` ở ổ D. Máy: i3-10100, 24 GB RAM, UHD 630; Python gốc của `.venv` vẫn ở ổ C (nhẹ, chưa ai yêu cầu chuyển).

### Kiểm thử an toàn
- Kiểm ảnh/video do mình tạo bằng cách MỞ XEM, đừng chỉ tin test (font thiếu dấu và ảnh Gemini cũ đều chỉ lộ khi nhìn ảnh; thời gian trả về quá nhanh là dấu hiệu ảnh cũ).
- Kiểm giao diện bằng bản app cách ly: `DATA_DIR`/`LIBRARY_DIR` trỏ thư mục tạm, cổng khác 8000, kèm `STUDIO_AUTO=0 LOGIN_AUTO_REFRESH=0 DANG_THUC_DAY=0 DANG_DON_MO_COI=0 BILIBILI_PERSIST=0 YTDLP_UPDATE=0`, tạo dữ liệu bằng `POST /api/workflows` (`schedule.enabled=false`); xong dừng đúng tiến trình nghe cổng đó. **Lý do:** `lifespan` khởi động bộ định giờ, đồng bộ Studio, làm mới cookie; trỏ vào `data/` thật thì quy trình đến hạn có thể tự chạy và ĐĂNG CÔNG KHAI.
- Server `--reload` tự khởi động lại khi sửa Python và CẮT NGANG quy trình/việc đăng đang chạy, làm mất hàng đợi đăng và trạng thái trong bộ nhớ (mã tải, tác vụ, file tải lên chưa phục hồi). Trước khi sửa backend kiểm tra `GET /api/activity` không có `runs` đang chạy, hoặc báo người dùng; đừng tự khởi động lại server khi họ đang mở phiên chỉnh sửa.
- Test không được đụng `data/` thật (cô lập `CONFIG_FILE`, `DATA_DIR`). Đừng đọc thư mục `data/`; lấy dữ liệu qua API.
- `tests/browser/golden.json` đã lỗi thời từ trước và chạy trọn bộ kẹt ở `flowRun library-item` (>240 giây, cả ở HEAD). Dùng `BROWSER_TEST_ONLY=<nhóm>`, `BROWSER_TEST_VERBOSE=1`, `BROWSER_TEST_TIMEOUT=<giây>`, `--against HEAD`; đừng `--update-golden` bừa và đừng coi "khác golden" là do thay đổi mới.
- So test với bản gốc bằng `git worktree`, không dùng `git stash` (lệnh bị từ chối vẫn có thể đã chạy; kiểm `git stash list`).
- Vá file bằng heredoc bash làm mất dấu gạch chéo ngược kép (hỏng regex JS); dùng công cụ Write.
- Không bao giờ ghi key/cookie người dùng dán trong chat vào file, memory hay commit.

### Giao diện
- Theme tối: than chì trung tính + nhấn cam đất (`--btn` #bf5a35 qua `--primary*` ở `:root`). Người dùng chê xanh dương/tím "giống theme AI": tránh xanh/tím, gradient, glow, đổ bóng.
- Làm theo mẫu VietFlow Studio chỉ lấy ý tưởng (đã quyết định KHÔNG viết lại bằng React/SQLite); không thêm trang mà AutoReup không có backend. Thêm phần nào của mẫu thì hỏi dữ liệu lấy từ đâu.
- Biểu mẫu Quy trình tối giản bằng biểu tượng; cố ý KHÔNG đổi nhãn ô tick sang icon (mơ hồ).
- Hiển thị thương hiệu là "AutoReup"; đã migrate dữ liệu `ClipNest` → `AutoReup` (xem AGENTS.md). Khoá `localStorage` giữ tiền tố `clipnest-`.
- Đừng gắn đường dẫn tuyệt đối vào dữ liệu lưu (đổi `clipnest/` → `autoreup/` từng làm tác vụ cũ mất file; đã vá bằng `jobs._rebase_job_file`). Đổi tên thư mục thì dừng server và đóng terminal trong thư mục trước.
- Tên code đang chuyển dần sang tiếng Việt không dấu (đã chia 8 nhóm module, gỡ alias tiếng Anh; module lớn như `long_tieng`, `kho`, `quy_trinh`... còn tên bên trong chưa đổi hết). File mới đặt đúng nhóm; test patch phải dùng tên tiếng Việt thật.
- **Backend theo kiến trúc DOMAIN (14/11/2026, người dùng: "sửa lại cấu trúc backend, không tách route với service riêng nữa, mỗi domain có routes and services", "chia backend thành kiến trúc domain"):** trước đó `backend/routes/<nhóm>/` và `backend/services/<nhóm>/` tách riêng; nay `backend/<domain>/routes/` và `backend/<domain>/services/` (10 domain: `he_thong`, `tai_ve`, `kho_video`, `giong_noi`, `phu_de`, `ai`, `dung_video`, `tu_dong_hoa`, `noi_dung`, `tang`). Tên domain giữ nguyên tên nhóm cũ; `shared/mo_hinh.py` và `shared/constants/cau_hinh.py` vẫn dùng chung ở gốc `backend/`. **Why:** gom mọi thứ của một mảng nghiệp vụ vào một thư mục để dễ tìm và dễ gỡ. **How to apply:** import `from backend.<domain>.services import <module>`, route trong `backend/<domain>/routes/`; route chỉ được gọi `services` (của domain mình hay domain khác), không import `routes` của domain khác. Domain `tang` có `__init__.py` chứa mã thật (`MO_TA`, `thong_ke`, `dang_ky_tat_ca`), nên import `from backend.tang import ...` chứ không phải `backend.tang.services`; route `tang.py` từng nằm nhầm ở `he_thong` nay ở `backend/tang/routes/`. Đã kiểm sau khi chuyển: 166 module import được, bảng 303 route giống hệt trước, toàn bộ test chỉ còn các lỗi sẵn có của baseline. **Domain `shared` (14/11/2026, người dùng: "trong backend có thêm domain shared", "trong shared sẽ có nhiều folder nếu có dùng chung"):** `backend/shared/` chứa `cau_hinh.py`, `mo_hinh.py` (trước ở gốc `backend/`) và các thư mục theo loại: `du_lieu/` (`luu_tru`, `csdl_chinh`, `dong_bo_firebase`), `tac_vu/` (`co_so_tac_vu`), `trinh_duyet/` (`trinh_duyet_chung`), chọn bằng số domain khác import (đo bằng script quét `import` trong backend): `mo_hinh` 10, `cau_hinh` 9, `luu_tru` 8, `co_so_tac_vu` 6, `csdl_chinh` 4, `trinh_duyet_chung` 3. **Quy tắc:** chỉ hạ tầng, không logic nghiệp vụ (lõi như `kho_video.services.kho`, `ai.services.chat_web` ở lại domain dù được nhiều nơi gọi); thư mục mới chỉ lập khi có thứ được ≥3 domain dùng. **Nợ kỹ thuật:** `co_so_tac_vu` còn import `kho`, `dot_phu_de`, `ma_tai` và `trinh_duyet_chung` còn import `trinh_duyet_bilibili` (domain), nên `shared` chưa độc lập hoàn toàn; hướng sửa ở `backend/AGENTS.md` mục `shared`. `mo_hinh.py` vẫn là MỘT file ~900 dòng dùng chung, chưa chia theo domain (cần người dùng quyết). **Hằng số hai cấp (người dùng: "constants cấp service riêng, còn constants cấp hệ thống nữa cũng nằm trong shared"):** hằng số chỉ một service dùng ở lại module của nó; hằng số cấp hệ thống (môi trường, đường dẫn, công cụ ngoài, ≥3 domain dùng) ở `shared/constants/cau_hinh.py`. Đo 14/11/2026: 1.120 hằng số IN HOA cấp module, chỉ ~50 có domain khác dùng, 7 cái ≥3 domain; đã chuyển `FFMPEG`, `FFPROBE`, `CO_BIEN_TAP`, `THU_MUC_BIEN_TAP` từ `co_so_tac_vu` sang `cau_hinh.py` (30 file nhập theo tên được đổi nguồn; `co_so_tac_vu` vẫn nhập lại nên test patch như cũ). Hằng số một domain sở hữu dù domain khác đọc (`kho.LIBRARY_DIR`, `nhan_dang_giong.WHISPER_BIN`, `long_tieng.DUB_LANGS`) giữ ở service của nó. 
