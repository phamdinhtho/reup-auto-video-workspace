# Kiến trúc 3 tầng và cơ sở dữ liệu

Viết 06/11/2026. Mục tiêu: chia AutoReup thành 3 tầng độc lập, mỗi tầng có việc lịch riêng, và chọn đúng loại lưu trữ (SQL hay Firebase) cho từng loại dữ liệu.

## 1. Ba tầng

| Tầng | Nhiệm vụ | Vào | Ra | Module (hiện có) |
|---|---|---|---|---|
| 1. `luu_tru` | Lấy video về Kho, giữ Kho | link, kênh đã lưu | mục Kho có file | `tai_ve`, `kho_video`, `tu_dong_hoa/services/lich.py` |
| 2. `xu_ly` | Xử lý video chưa xử lý: nhận dạng, dịch, lồng tiếng, phụ đề, dựng (ảnh bìa chuyển sang tầng Studio 11/12/2026) | mục Kho chưa xử lý | thành phẩm trong Kho | `giong_noi`, `phu_de`, `dung_video`, `ai`, `tu_dong_hoa/services/quy_trinh.py` |
| 3. `studio` | Đăng thành phẩm (kèm chọn và chuẩn bị ảnh bìa) và nội dung bài viết | thành phẩm trong Kho | bài đã đăng | `noi_dung`, `tu_dong_hoa/{dang_trinh_duyet,gui_studio,bai_dang}.py` |

**Luật phụ thuộc:** tầng sau chỉ ĐỌC dữ liệu của tầng trước qua Kho (`kho_video.kho`); tầng trước không gọi tầng sau. Ba tầng nói chuyện với nhau chỉ bằng dữ liệu trong Kho (mục có file → mục có `product` → mục `completed`), không gọi hàm của nhau.

**Đã làm (lượt này):** thanh bên và trang Điều phối theo 3 tầng; bộ lịch việc riêng cho mỗi tầng (`he_thong/services/lich_tang.py`, loại việc ở `tang/services/`, API `/api/tang`). Chưa di chuyển file; các module cũ giữ nguyên chỗ, tầng chỉ là lớp đăng ký việc lịch lên chúng.

**Giao diện tầng 2 (06/11/2026):** thanh bên chỉ còn MỘT mục "Quy trình" dưới ② Xử lý video; ba trang Quy trình (`schedule.html`), Chạy thủ công (`flow.html`) và Chỉnh sửa video (`edit.html`) là ba tab của nó, chung một tiêu đề và dải **Kho (chưa xử lý) → Đang xử lý → Thành phẩm → Studio (chờ đăng)** (`js/shared/xu-ly-head.js`). Thành phẩm chỉ được lưu khi xong MỌI bước của quy trình (`_save_product` chạy sau khi tác vụ dựng xong). Mục tiêu đã chốt: tầng 2 chỉ lấy video trong Kho và xử lý theo loại quy trình; lấy video từ kênh là việc của tầng 1, đăng là việc của tầng 3. **Phần cưỡng chế ở backend chưa làm** (xem dưới).

**Đã tách (06/11/2026):** quy trình (tầng 2) chỉ lấy video có sẵn trong Kho, xử lý theo loại quy trình và lưu thành phẩm khi xong mọi bước. Lấy video từ kênh là việc của tầng Lưu trữ (`crawl_mot_kenh`, `quet_kenh`), đăng là việc của tầng Studio (`dang_thanh_pham`, tự Hoàn thành khi đăng đủ). Cấu hình cũ của quy trình (lấy video từ kênh, nơi đăng) được chuyển một lần thành việc lịch TẮT (`tang/services/chuyen_quy_trinh.py`); `crawl.profiles` ở lại làm nguồn. Khung "Lấy video theo lịch" nằm ở trang Kênh đã lưu, "Nơi đăng" có trang riêng ở tầng Studio. Tab "3 · Reup nguyên bản" (một nút xuyên ba tầng) đã gỡ.

**Còn lại (nợ kiến trúc):**
1. `kho_video/services/kho.py` import ngược `tu_dong_hoa` (1 chỗ) và `tai_ve` nhiều chỗ: đúng chiều (tầng 1 dùng tải), nhưng `ai`/`phu_de` cũng gọi `kho_video`, cần gom lối vào Kho thành một mặt phẳng hẹp.
2. Các bộ hẹn giờ cũ (khung lấy video theo lịch, quy trình theo lịch, tab Nội dung, tự đồng bộ Studio) vẫn chạy luồng riêng; việc lịch của tầng là cách thứ hai để kích hoạt cùng chức năng. Hai đường cùng chạy thì khoá sẵn có chặn trùng (quy trình trả 409 khi máy bận, bộ đăng bỏ qua nơi đã có bài).
3. Công đoạn `publish` còn trong `quy_trinh_chuan.STAGES` (luôn tắt với quy trình mới) để dấu cũ không bị mất; có thể gỡ khi không cần xem lịch sử cũ.

## 2. Việc lịch của từng tầng

Mỗi việc = loại việc + tham số + lịch (mỗi N giờ, hoặc hằng ngày lúc HH:MM). Mỗi tầng một luồng hẹn giờ và một khoá: một lúc chỉ chạy một việc của tầng, tầng này bận không chặn tầng kia. Việc mới luôn TẮT. Giữ 50 lần chạy gần nhất cho mỗi việc.

| Tầng | Loại việc | Tham số | Ghi chú |
|---|---|---|---|
| `luu_tru` | `quet_kenh` | không | các kênh bật ở tab Lịch |
| `luu_tru` | `crawl_mot_kenh` | `profile_id`, `limit` (1–200) | một kênh đã lưu |
| `xu_ly` | `chay_quy_trinh` | `workflow_id` | máy đang chạy quy trình khác thì quy trình vào HÀNG ĐỢI của tab Quy trình và việc này chờ tới lượt (từ 20/11/2026, trước đây ghi lỗi 409) |
| `studio` | `dang_thanh_pham` | `dich_ids`, `limit` (1–10), `nhan_ai`, `quy_trinh`, `anh_bia` (kiểu ảnh bìa từ 11/12/2026: `co_san` mặc định = ảnh đang có \| `goc` = nguyên ảnh bìa gốc của video gốc \| `ai` = AI vẽ lại \| `nhan_vat` = ghép nhân vật; hai kiểu AI chỉ đăng thành phẩm đã có ảnh do `chuan_bi_anh_bia` tạo, còn lại bỏ qua `cho_anh_bia`; khoá cũ `anh_bia_goc: true` đọc thành `goc`) | ĐĂNG CÔNG KHAI. Không có việc mặc định. Bỏ qua thành phẩm có lần đăng trước lỗi hoặc đang chờ đăng |
| `studio` | `chuan_bi_anh_bia` | `so_toi_da` (1–10 ảnh mỗi lượt) | Tạo trước ảnh bìa AI cho thành phẩm sắp đăng của các việc đăng kiểu `ai` / `nhan_vat` (11/12/2026, `tang/services/tang_studio_anh_bia.py`); AI chưa dùng được thì `doi_ai`; lỗi 3 lần một thành phẩm thì thôi và báo ở Cần chú ý. Tạo tự động BẬT (mỗi 30 phút) lần đầu chuyển cấu hình cũ khi có việc đăng kiểu AI |
| `studio` | `quet_noi_dung` | không | một lượt quét tab Nội dung (cài đặt từng Page vẫn quyết định làm gì) |

API: `GET /api/tang`, `GET|POST /api/tang/{tang}/viec`, `PUT|DELETE /api/tang/{tang}/viec/{id}`, `POST /api/tang/{tang}/viec/{id}/chay` (tầng đang bận thì xếp hàng, trả `cho` = vị trí), `DELETE /api/tang/{tang}/viec/{id}/cho` (bỏ khỏi hàng đợi), `GET /api/tang/{tang}/lich-su`. Mỗi tầng một lúc chạy một việc; bấm Chạy khi tầng bận thì việc vào hàng đợi chạy tay của tầng (chỉ trong bộ nhớ, mất khi server khởi động lại) và chạy trước lượt hẹn giờ. Việc của tầng Lưu trữ và Xử lý CHỜ việc nền (lấy video, quy trình) xong rồi mới ghi kết quả thật vào lần chạy (`tang/services/cho_xong.py`): lỗi nền thành lần chạy lỗi, hiện ở Điều phối và mục "Cần chú ý"; `crawl_mot_kenh` xong còn báo các quy trình kiểu `after_crawl` (như tab Lịch). Việc đăng của tầng Studio chỉ XẾP HÀNG đăng, kết quả đăng thật ở dấu `publish` của Kho. Thêm loại việc = viết hàm và gọi `lich_tang.dang_ky(...)` trong `tang/services/tang_<tầng>.py`. Tắt hẳn bằng `LICH_TANG=0`. Giao diện: trang `tang.html` (dải 3 tầng kèm số liệu thật từ Kho, bảng việc lịch từng tầng, hộp thoại thêm/sửa theo từng loại việc) và thanh bên xếp mục theo 3 tầng.

## 3. Cơ sở dữ liệu: SQLite là chính (đã chốt 06/11/2026)

Tiêu chí ban đầu: **SQL** khi dữ liệu là bản ghi có quan hệ, cần lọc/đếm/sắp theo cột, nhiều luồng cùng ghi cần giao dịch, hoặc có lịch sử; **Firebase** khi dữ liệu nhỏ, ít đổi, dạng cấu hình và hưởng lợi từ thời gian thực / truy cập từ máy khác. Người dùng chốt: **SQLite làm cơ sở dữ liệu chính**, thay quyết định "Firebase làm DB luôn" của 02/11/2026. Dữ liệu nặng (video) và bí mật (cookie, khoá API, phiên AI web) luôn ở máy.

Vì sao hợp lý (đã đo ở lần dùng Firebase): Firebase chỉ chứa chuỗi JSON, không dùng truy vấn; ghi cả chỉ mục Kho 269 KB mất 666 ms, trần ~10 MB mỗi nút (~4.600 video), mất mạng thì đọc/ghi báo 503, ghi qua hàng đợi nên tắt đột ngột có thể mất thay đổi. SQLite: ghi đồng bộ trong giao dịch, chỉ chạm bản ghi đổi, không cần mạng, không trần dung lượng.

| Dữ liệu | Nơi lưu | Ghi chú |
|---|---|---|
| Chỉ mục Kho (`kho_chi_muc`), kênh đã lưu (`profiles`), quy trình (`workflows`) | **SQLite `data/autoreup.db`**, bảng `ban_ghi` | Mỗi bản ghi một dòng + cột lọc (nền tảng, trạng thái quy trình, thành phẩm, hoàn thành, đã loại bỏ). Code hiện vẫn nạp cả danh sách qua `doc_json` (giữ nguyên `kho.py`); truy vấn theo cột dùng được cho việc mới |
| Cấu hình lịch (`schedule`), nơi đăng (`dich_dang`), cấu hình Studio (`studio`) | **SQLite `data/autoreup.db`**, bảng `khoi` | Tài liệu nhỏ nguyên khối |
| Nội dung (Page, kế hoạch, bài, phiên bản, lần chạy) | SQLite `data/noi_dung.db` | Đã có từ trước |
| Việc lịch của 3 tầng và lịch sử chạy | SQLite `data/lich_tang.db` | |
| `bai_dang.json`, `timings.json`, `snapwc.json`, `bilibili.json` | JSON máy | Rất nhỏ, không đáng đổi |
| Cấu hình AI web, khoá API, cookie, hồ sơ trình duyệt | máy | Bí mật, không bao giờ lên đám mây |
| Tác vụ lồng tiếng/chỉnh sửa, file video | file | Dữ liệu nặng, hết hạn 7 ngày |

**Firebase sau khi chuyển:** không còn được ghi (`dong_bo_firebase._cau_hinh()` trả None khi SQLite chính đang bật), chip Firebase và bộ nghe thời gian thực của trình duyệt tự ẩn. Dữ liệu cũ trên Firebase giữ nguyên như một bản sao cuối tại thời điểm chuyển (không xoá). Muốn dùng lại Firebase làm bản sao đẩy một chiều (để xem từ xa hoặc sao lưu ngoài máy) thì cần làm thêm; chưa làm.

**Chuyển dữ liệu:** tự chạy một lần cho mỗi nơi ở lần nạp đầu. Nguồn là Firebase nếu `data/firebase.json` còn bật chế độ CHÍNH (chỉ ĐỌC), không thì file JSON cũ (được dời sang `data/backup/truoc-sqlite/`, không xoá). Luôn lưu nguyên văn bản cũ vào `data/backup/truoc-sqlite/<nơi>.<ngày giờ>.json` trước khi ghi và đọc lại so khớp; không với tới nguồn thì lỗi 503 chứ không coi là trống. Đã chuyển trên máy này (06/11/2026): 196 mục Kho, 5 kênh, 4 quy trình, lịch, nơi đăng (cấu hình Studio chưa có dữ liệu).

**Sao lưu / quay lại:** `data/backup/autoreup-YYYYMMDD.db` mỗi ngày (7 bản), `POST /api/csdl/sao-luu` để sao lưu ngay, `GET /api/csdl` xem trạng thái. `SQLITE_CHINH=0` quay về cách cũ (JSON/Firebase), nhưng dữ liệu ghi sau lúc chuyển chỉ có trong SQLite.

**Đánh đổi đã chấp nhận:** chỉ mục Kho không còn xem được từ máy khác theo thời gian thực; nếu ổ cứng hỏng thì chỉ còn bản sao lưu cùng máy, nên nên chép `data/backup/` ra ngoài định kỳ.
