# Tải video và Kho

Bilibili / YouTube / TikTok / Douyin, giới hạn tải, Kho video, loại bỏ video khỏi Kho.

## Tải video và Kho

### Bilibili 412
- Bilibili chấm điểm rủi ro theo tần suất yêu cầu ẩn danh; gọi dồn thì bị chặn vài chục phút, gọi tiếp khi đang bị chặn chỉ kéo dài thêm.
- Mọi API Bilibili đi qua `_bilibili_json` + `bilibili_cached` (cache, `buvid` dùng lại, nghỉ nhân đôi 10 phút → 2 giờ, dự phòng trình duyệt thật). **Đã đo:** giả vân tay TLS (`curl_cffi impersonate`) và thêm header kiểu Chrome đều bị 412 trong khi `urllib` thường qua; đừng thêm. Đừng mở trang kênh trong trình duyệt dự phòng (tự bắn hàng chục yêu cầu). Muốn bớt 412: cookie tài khoản phụ. Khi thử tay cách nhau ≥ 20 giây.
- Giao diện Kênh đã lưu dùng API ký wbi (`video_kenh_bilibili.py`, tự ký, không dùng hàm nội bộ yt-dlp vì repo tự nâng cấp nó), chạy không đăng nhập, đi hết kênh; `offset` là CON TRỎ (gửi lại `next_offset`). **Crawl/Lịch vẫn chỉ 30 video mới nhất** (`recArchivesByKeywords`), nên dòng "Đã quét hết (30 video)" ở kênh lớn là sai; nối crawl sang wbi chờ người dùng quyết (crawl tải thật, Bilibili nhạy với gọi dồn).
- `LibraryCheck.urls` tối đa 100, `libraryCheck` chia lô 100 (155 link từng trả 422 và mất nhãn "Trong kho").

### Tải Bilibili
- Ưu tiên 1080p trực tiếp (`LIBRARY_PREFER_1080` bật mặc định); snapwc (720p) chỉ là phương án cuối. Đừng thêm đường tự hạ chất lượng. Giới hạn độ phân giải tính theo CẠNH NGẮN.
- CDN ẩn danh rất chậm và hay cắt: đổi luồng khi một luồng bị cắt (`alternates` + `_download_with_fallback`, có thể là HEVC/AV1), đổi tên máy chủ sang mirror đại lục giữ nguyên chữ ký (từ 17/11/2026: `mirror08c`, `mirrorhw`, `estgcos`, `mirrorcos`, cho cả luồng chính lẫn luồng thay thế; xem mục 17/11 cuối file; đã bỏ `mirrorali`; mirror hải ngoại chậm). Đo lại bằng cùng một luồng trước khi đổi danh sách mặc định. `LIBRARY_CONNECTIONS` tải song song mặc định tắt, KHÔNG bao giờ cho Bilibili.
- Video dài vài giờ: tải theo đoạn Range, nối tiếp khi bị cắt, giữ `.part` giữa các lượt thử; `DUB_MAX_CUES` = 6000 (báo lỗi rõ, không cắt im lặng). Khuyên cookie tài khoản phụ để CDN bớt ghìm tốc độ. Chưa lưu `.part` qua các lần chạy lại.
- snapwc.com: người dùng chấp nhận phụ thuộc dịch vụ ngoài; link bị gửi cho bên thứ ba; dịch vụ có lúc không trả kết quả nên luôn có đường lui. Link tải xuống dán tay (CDN Bilibili) chỉ qua allowlist chặt ở AGENTS.md; không lưu link đã ký vào chỉ mục hay memory.
- Lưu vào Kho bằng link: hộp xem trước + dán link tải xuống (Khám phá, Kênh đã lưu, Tải video, Tổng quan); lưu hàng loạt vẫn tự động.
- ffprobe/ffmpeg với URL CDN luôn thêm `_tuy_chon_dau_vao_ffmpeg(url)` (thiếu header → Bilibili/TikTok từ chối). `fit=loop` của Quy trình 2 mở nhiều `-i` cùng URL, chậm; nên tải clip về một lần nếu người dùng than.
- ffmpeg đọc luồng bị cắt vẫn thoát rc=0 nên chỉnh sửa/lồng tiếng có thể xử lý một đoạn ngắn mà báo xong; luồng thay thế phải cùng đuôi với luồng chính.
- Chưa kiểm chứng đổi luồng với YouTube/TikTok thật; chưa đổi luồng theo tốc độ chậm.

### YouTube
- Không đăng nhập và không PO token thì chỉ lấy được 360p và client mặc định bị 403. Đã cài PO token (`bgutil-ytdlp-pot-provider==2.0.2` + script Node cùng thẻ ở `D:\Tools\bgutil-pot`, `fetch_pot=always` BẮT BUỘC); script phải build lại cùng phiên bản khi đổi plugin. Đừng hứa 1080p khi chưa có PO token. Kho dùng cặp luồng hình + tiếng tách riêng (`uu_tien_hd`) vì file gộp chỉ tới 360p.
- googlevideo bóp băng thông theo yêu cầu: đoạn Range ≤ 10 MiB (`STREAM_CHUNK_YOUTUBE`), từ 16 MiB còn ~0,6 MiB/s.
- **"Sign in to confirm you're not a bot" khi lưu video YouTube vào Kho (04/11/2026, người dùng gửi log và hỏi "có thể youtube chưa có cookie phải không"):** đúng, `GET /api/cookies` báo YouTube `file: false`; PO token chỉ sửa 403 ở luồng tải, không thay được đăng nhập. Người dùng gửi ảnh Cài đặt thấy dòng YouTube không có nút Đăng nhập; **tôi hiểu là họ muốn có nút (chưa hỏi lại)** nên thêm YouTube vào `dang_nhap_nen_tang.LOGINS` với cờ `thuong`: đăng nhập HAI GIAI ĐOẠN (`_run_thuong`: cửa sổ thường không cổng gỡ lỗi, `data/login/youtube/`, chờ người dùng ĐÓNG cửa sổ; rồi `_doc_lai` mở ẩn cùng hồ sơ đọc cookie, cũng là đường của nút Làm mới). Giao diện không đổi (đọc danh sách `supported` của server). **CHƯA thử với Google thật** (cần người dùng tự đăng nhập tài khoản phụ); chỉ có test với trình duyệt giả. Rủi ro chưa đo: Google có thể chặn/đòi xác minh khi đọc bằng trình duyệt ẩn, cookie có thể bị YouTube xoay vòng làm file cũ hết hạn sớm, và đã có cookie vẫn chưa chắc hết "not a bot" nếu IP bị đánh dấu nặng. **Chỉ dùng tài khoản Google PHỤ**; KHÔNG dùng phiên Google của trình duyệt chung `data/login/chung` (tài khoản đăng bài lên kênh) cho yt-dlp.
- Video hội viên bị bỏ qua ở danh sách kênh, crawl và có thông báo khi dán link.
- Khi dò lại: `ydl.urlopen(Request(url, headers={**f["http_headers"], "Range": "bytes=0-1023"}))` theo từng `format_id`/`player_client`; không in URL/token.

### TikTok / Douyin
- Khám phá TikTok không làm được (`TikTokTagIE` hỏng, yt-dlp không có tìm kiếm từ khoá); đừng bật chỉ vì có cookie. Cookie chỉ giúp phân tích từng link.
- Khám phá Douyin qua dấu trang "Lấy từ Douyin" (trang tìm kiếm đòi captcha với Edge điều khiển bằng DevTools, đã đo). KHÔNG giải/né captcha, vá stealth, tự ký `a_bogus`, dùng proxy dân cư. Dữ liệu dán vào không tin cậy (link tự dựng từ mã số, ảnh chỉ https từ douyinpic/byteimg/douyinstatic, `textContent`). Douyin đổi giao diện thì sửa `douyinGrab`. Chưa làm trang người dùng `/user/<id>` cho Kênh đã lưu.

### Kho
- Dọn file gốc nhưng giữ hồ sơ (`archived`): xoá hẳn mục làm lần quét sau tải lại và đăng trùng. Muốn xử lý lại video đã dọn thì xoá mục rồi lưu lại từ link. Chỗ mới liệt kê "video có file" dựa vào `missing`.
- Dọn dẹp ở tab Hoàn thành (`kho.clean_completed`) KHÔNG hoàn tác: xoá thành phẩm và mọi dữ liệu, GIỮ link/khoá/tên/kênh/ảnh bìa gốc/`flow` (đặt `archived`). Đừng thêm đường xoá mục Hoàn thành làm mất link.
- `kho.toggle_completed` nhận cả video gốc có `flow` xong; dấu mất khi video làm lại. Tab Hoàn thành của Kho vẫn chỉ liệt kê THÀNH PHẨM.
- Tác vụ lồng tiếng hết hạn sau 7 ngày (`THOI_HAN_TAC_VU_LONG_TIENG`): nút "Xem kết quả ở Quy trình" của video cũ nhận toast hết hạn dù dấu `flow` còn; `title_vi` mục cũ không bù được.

## Loại bỏ video khỏi Kho (02/11/2026)

- Người dùng muốn một video bất kỳ trong Kho mà họ không muốn xử lý thì chuyển vào mục "Loại bỏ" (bỏ qua xử lý) để quy trình theo lịch KHÔNG lưu lại video đó vào Kho. Đã làm theo mô hình `archived` sẵn có (xoá file nặng, giữ hồ sơ để `find_by_key` thấy) thêm cờ `excluded`; chi tiết ở AGENTS.md.
- **Quyết định tôi tự chọn (người dùng chưa xác nhận):** Loại bỏ XOÁ file video (lấy lại dung lượng, giống "Dọn dẹp Hoàn thành") chứ không chỉ đánh dấu; "Khôi phục" chỉ xoá hồ sơ giữ chỗ nên video phải tải lại từ link. Nếu người dùng muốn giữ file khi loại bỏ thì đổi `exclude_items` thành không gọi `_unlink_all` và để `restore_excluded` chỉ bỏ cờ.
- **Bẫy khi kiểm giao diện:** lúc khởi động app tự xoá dấu `running` mồ côi (`reconcile_library_flow`), nên Kho giả có `flow: running` mà không có tác vụ thật sẽ mất dấu đó; muốn kiểm nhánh "đang chạy" thì đặt `lib.items[..].flow` ngay trong trang rồi `lib.sig = ''; renderLibrary()`.

## Lưu Bilibili chậm vì mirror không mở kịp 10 giây (17/11/2026)

- **Đã gặp:** video 26 phút (185 MB hình 1080p) tải ~0,15-0,25 MB/s, mất hơn 15 phút; tối 16/11 các kênh khác vẫn ~3 MB/s. Nhật ký: `estgcos` rồi `mirrorcos` "không phản hồi sau 10 giây" (`HAN_KET_NOI_MAY_CHU`), akamai 0,14 MB/s, rồi kẹt ở luồng 1080p thay thế. KHÔNG phải do kênh hay do code (code tải không đổi hành vi từ 14/11): cùng video đó đo lại vài phút sau thì mirror nhanh.
- **Nguyên nhân:** đường mạng tới mirror Trung Quốc chập chờn theo lúc: `estgcos` IPv6 có lúc treo hẳn (curl `-6` hết 15 giây), IPv4 có lúc bắt tay TLS mất 9 giây; Python thử địa chỉ lần lượt, IPv6 trước, nên chạm hạn 10 giây. Hai mirror hỏng MỘT lần là tác vụ bỏ mirror luôn: luồng thay thế (`alternates`) KHÔNG đi qua `_ung_vien_may_chu` nên chỉ còn host gốc akamai, luồng cuối kiên nhẫn không kiểm tốc độ, và không bao giờ thử lại mirror.
- **Đã đo cùng luồng hình 1080p (17/11/2026, 2 video của 2 kênh, 3 lượt, kết nối như app):** `mirror08c` và `mirrorhw` (chỉ có IPv4) lần nào cũng mở trong 0,3-1,4 giây, 1,8-16 MB/s; `estgcos` 3,3-5,9 MB/s nhưng mở 1,4-9,4 giây, có lần lỗi; `mirrorcos` 1,0-4,6 MB/s, mở tới 11,7 và 22,5 giây; cộng lại 3/8 lần mở của hai mirror cũ quá hạn 10 giây; akamai 0,2-1,6 MB/s (một lần 37 MB/s khi vừa được đọc). `mirror08h` 2,9 MB/s (chưa dùng).
- **Đã sửa (17/11/2026, người dùng cho phép):** (1) `_MAY_CHU_BILIBILI_MAC_DINH` = `mirror08c`, `mirrorhw`, `estgcos`, `mirrorcos` (hai mirror mở nhanh lên đầu); (2) `dau_vao` trong `_run_job` cho MỖI luồng thay thế đi qua `_ung_vien_may_chu` như luồng chính (ứng viên của luồng thay thế nay có `kiem_toc_do`, chậm thì bỏ sang luồng kế; luồng cuối vẫn kiên nhẫn); (3) `_open_co_han` ném `_KhongPhanHoi`, và `_download_with_fallback` bỏ qua máy chủ vừa treo trong cùng tác vụ suốt `BO_QUA_MAY_CHU_TREO` = 300 giây (trừ luồng cuối), để hai mirror treo không tốn thêm 10 giây ở mỗi luồng thay thế và luồng tiếng. Chạy thật trên bản cách ly cùng video: 82 giây (hình 1080p + tiếng, 434 MB) so với 18,7 phút trước khi sửa. Test: `test_bilibili_alternate_stream_also_tries_mirrors_before_the_origin_host` (`test_luu_kho_crawl.py`), `test_host_that_just_hung_is_skipped_for_the_next_stream` và `test_hung_host_is_tried_again_once_the_skip_window_is_over` (`MayChuTreoTest`).
- **How to apply:** thấy "không phản hồi sau 10 giây" là mạng tới mirror đó lúc ấy, không phải do kênh. Mirror đầu danh sách mà chậm/treo kéo dài thì đo lại bằng cùng một luồng (script đo từng máy chủ, không in link) rồi đổi thứ tự; đừng tăng `HAN_KET_NOI_MAY_CHU` thay cho việc đó (Python thử từng địa chỉ IP lần lượt nên IP treo vẫn ăn hết hạn).
