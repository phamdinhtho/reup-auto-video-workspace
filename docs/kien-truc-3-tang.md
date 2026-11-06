# Kiến trúc 3 tầng và cơ sở dữ liệu

Viết 06/11/2026. Mục tiêu: chia AutoReup thành 3 tầng độc lập, mỗi tầng có việc lịch riêng, và chọn đúng loại lưu trữ (SQL hay Firebase) cho từng loại dữ liệu.

## 1. Ba tầng

| Tầng | Nhiệm vụ | Vào | Ra | Module (hiện có) |
|---|---|---|---|---|
| 1. `luu_tru` | Lấy video về Kho, giữ Kho | link, kênh đã lưu | mục Kho có file | `tai_ve`, `kho_video`, `tu_dong_hoa/lich.py` |
| 2. `xu_ly` | Xử lý video chưa xử lý: nhận dạng, dịch, lồng tiếng, phụ đề, dựng, ảnh bìa | mục Kho chưa xử lý | thành phẩm trong Kho | `giong_noi`, `phu_de`, `dung_video`, `ai`, `tu_dong_hoa/quy_trinh.py` |
| 3. `studio` | Đăng thành phẩm và nội dung bài viết | thành phẩm trong Kho | bài đã đăng | `noi_dung`, `tu_dong_hoa/{dang_trinh_duyet,gui_studio,bai_dang}.py` |

**Luật phụ thuộc:** tầng sau chỉ ĐỌC dữ liệu của tầng trước qua Kho (`kho_video.kho`); tầng trước không gọi tầng sau. Ba tầng nói chuyện với nhau chỉ bằng dữ liệu trong Kho (mục có file → mục có `product` → mục `completed`), không gọi hàm của nhau.

**Đã làm (lượt này):** thanh bên và trang Điều phối theo 3 tầng; bộ lịch việc riêng cho mỗi tầng (`services/he_thong/lich_tang.py`, loại việc ở `services/tang/`, API `/api/tang`). Chưa di chuyển file; các module cũ giữ nguyên chỗ, tầng chỉ là lớp đăng ký việc lịch lên chúng.

**Chưa làm (nợ kiến trúc, theo thứ tự nên làm):**
1. `quy_trinh.py` (tầng 2) vẫn tự lấy video từ kênh (`_crawl_step`, thuộc tầng 1) và tự xếp hàng đăng/làm nốt (`_dang_trinh_duyet`, `_lam_not`, thuộc tầng 3). Cách dùng sạch ngay từ giờ không cần sửa code: quy trình cho tầng 2 để trống `crawl` và `options.dang`; lấy video là việc `quet_kenh` / `crawl_mot_kenh` của tầng 1; đăng là việc `dang_thanh_pham` của tầng 3. Muốn cưỡng chế thì tách hai hàm đó ra khỏi `quy_trinh.py`.
2. `kho_video/kho.py` import ngược `tu_dong_hoa` (1 chỗ) và `tai_ve` nhiều chỗ: đúng chiều (tầng 1 dùng tải), nhưng `ai`/`phu_de` cũng gọi `kho_video`, cần gom lối vào Kho thành một mặt phẳng hẹp.
3. Các bộ hẹn giờ cũ (tab Lịch, quy trình theo lịch, tab Nội dung, tự đồng bộ Studio) vẫn chạy luồng riêng của chúng; việc lịch của tầng là cách thứ hai để kích hoạt cùng chức năng, không thay thế chúng. Hai đường cùng chạy thì khoá sẵn có chặn trùng (quy trình trả 409 khi máy bận, bộ đăng bỏ qua nơi đã có bài).

## 2. Việc lịch của từng tầng

Mỗi việc = loại việc + tham số + lịch (mỗi N giờ, hoặc hằng ngày lúc HH:MM). Mỗi tầng một luồng hẹn giờ và một khoá: một lúc chỉ chạy một việc của tầng, tầng này bận không chặn tầng kia. Việc mới luôn TẮT. Giữ 50 lần chạy gần nhất cho mỗi việc.

| Tầng | Loại việc | Tham số | Ghi chú |
|---|---|---|---|
| `luu_tru` | `quet_kenh` | không | các kênh bật ở tab Lịch |
| `luu_tru` | `crawl_mot_kenh` | `profile_id`, `limit` (1–200) | một kênh đã lưu |
| `xu_ly` | `chay_quy_trinh` | `workflow_id` | máy đang chạy quy trình khác thì lần chạy ghi lỗi 409 |
| `studio` | `dang_thanh_pham` | `dich_ids`, `limit` (1–10), `nhan_ai` | ĐĂNG CÔNG KHAI. Không có việc mặc định. Bỏ qua thành phẩm có lần đăng trước lỗi hoặc đang chờ đăng |
| `studio` | `quet_noi_dung` | không | một lượt quét tab Nội dung (cài đặt từng Page vẫn quyết định làm gì) |

API: `GET /api/tang`, `GET|POST /api/tang/{tang}/viec`, `PUT|DELETE /api/tang/{tang}/viec/{id}`, `POST /api/tang/{tang}/viec/{id}/chay`, `GET /api/tang/{tang}/lich-su`. Hàm xử lý chỉ KHỞI ĐỘNG việc nền (quy trình, crawl) thì lần chạy ghi "đã bắt đầu"; kết quả thật xem ở chính chỗ của việc đó (tab Quy trình, tab Lịch, Kho). Thêm loại việc = viết hàm và gọi `lich_tang.dang_ky(...)` trong `services/tang/tang_<tầng>.py`. Tắt hẳn bằng `LICH_TANG=0`. Giao diện: trang `tang.html` (dải 3 tầng kèm số liệu thật từ Kho, bảng việc lịch từng tầng, hộp thoại thêm/sửa theo từng loại việc) và thanh bên xếp mục theo 3 tầng.

## 3. Phân tích cơ sở dữ liệu

Tiêu chí: **SQL (SQLite)** khi dữ liệu là bản ghi có quan hệ, cần lọc/đếm/sắp theo cột, nhiều luồng cùng ghi cần giao dịch, hoặc có lịch sử. **Firebase** khi dữ liệu nhỏ, ít đổi, dạng cấu hình, và hưởng lợi từ việc trình duyệt nghe thời gian thực hoặc đọc được từ máy khác. Dữ liệu nặng (video) và bí mật (cookie, khoá API, phiên AI web) luôn ở máy.

Hiện tại Firebase đang giữ 6 thứ ở chế độ CHÍNH (từ 02/11/2026): `profiles`, `workflows`, `schedule`, `dich_dang`, `studio`, chỉ mục Kho. Nó dùng Firebase như kho chứa chuỗi JSON (`j`), không dùng truy vấn: mọi lọc làm trong Python sau khi nạp cả danh sách vào RAM. Chi phí đã đo: ghi cả chỉ mục Kho 269 KB mất 666 ms (một bản ghi 227 ms), trần ~10 MB mỗi nút (~4.600 video), và phải chạy cả hàng đợi/nền gửi lại khi mất mạng.

| Dữ liệu | Hiện nay | Nên là | Lý do |
|---|---|---|---|
| Chỉ mục Kho (mục video, thành phẩm, dấu `flow`, `stages`, `publish`, `completed`, `archived`) | Firebase v2 | **SQL** | Bản ghi quan hệ (video gốc ↔ thành phẩm theo `source_id`), bị lọc/đếm liên tục (`_snapshot`, `_completed`, tab Hoàn thành, Loại bỏ, dọn kho), nhiều luồng cùng ghi (crawl, lồng tiếng, đăng). SQL cho giao dịch và truy vấn theo cột; không còn trần 10 MB |
| `profiles` (kênh đã lưu) | Firebase v2 | **SQL** | Có mốc quét, danh sách `seen_ids`, được `kho` và `quy_trinh` tham chiếu theo mã: nên cùng DB với Kho để nhất quán |
| `workflows` (quy trình + lịch sử chạy) | Firebase v2 | **SQL** | Lịch sử chạy được ghi từ luồng nền mỗi lần chạy; cần giao dịch, không cần thời gian thực |
| Việc lịch của 3 tầng + lịch sử chạy | (mới) | **SQL** | Đã làm: `data/lich_tang.db` |
| Nội dung (Page, kế hoạch, bài, phiên bản, lần chạy) | SQL | **SQL** | Đã đúng: `data/noi_dung.db` |
| `schedule` (cấu hình tab Lịch) | Firebase | **Firebase** | Nhỏ, ít đổi, trình duyệt nghe thời gian thực |
| `dich_dang` (nơi đăng), `studio` (cấu hình Studio) | Firebase | **Firebase** | Cấu hình nhỏ dùng chung; không có quan hệ |
| Trạng thái chạy của 3 tầng cho giao diện (đang chạy, lần cuối) | chưa có | **Firebase** (đề xuất) | Đây mới là chỗ Firebase hơn hẳn: đẩy một nút `_meta` nhỏ để trình duyệt/điện thoại xem tiến độ không cần hỏi server |
| `bai_dang.json`, `timings.json`, `snapwc.json`, `bilibili.json` | JSON máy | JSON máy | Rất nhỏ (bai_dang 2,7 KB), không đáng đổi |
| Cấu hình AI web, khoá API, cookie, hồ sơ trình duyệt | máy | **máy** | Bí mật, không bao giờ lên Firebase |
| Tác vụ lồng tiếng/chỉnh sửa, file video | file + RAM | **file** | Dữ liệu nặng, hết hạn 7 ngày |

**Đề xuất chưa làm: chuyển 3 danh sách (chỉ mục Kho, `profiles`, `workflows`) từ Firebase sang SQLite.** Đây là dữ liệu thật và đảo ngược quyết định "Firebase làm DB luôn" của 02/11/2026, nên cần người dùng đồng ý trước. Cách làm an toàn nếu đồng ý: (1) giữ nguyên giao diện `doc_json`/`ghi_json` (`luu_tru.py` chuyển hướng sang SQLite cho đúng 3 file, như đã làm với Firebase) nên `kho.py` và `quy_trinh.py` không đổi; (2) lệnh chuyển một lần Firebase → SQLite, so sánh từng bản ghi, giữ nút cũ ở Firebase làm bản dự phòng; (3) sao lưu SQLite mỗi ngày (đã có khung `sao_luu_hang_ngay`), có thể đẩy bản nén lên Firebase để vẫn có bản ngoài máy; (4) cô lập thử trong thư mục tạm trước, không chạy trên `data/` thật.

Đổi lại (cần chấp nhận): chỉ mục Kho không còn xem được từ máy khác theo thời gian thực, và nếu ổ cứng hỏng thì phụ thuộc vào bản sao lưu.
