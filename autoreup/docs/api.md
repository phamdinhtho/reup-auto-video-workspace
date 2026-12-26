# API

Toàn bộ endpoint do FastAPI phục vụ (xem [../backend/AGENTS.md](../backend/AGENTS.md) cho cấu trúc mã). Phần dưới đây mô tả hai endpoint chính; các endpoint còn lại được mô tả cùng tính năng của chúng trong [tinh-nang.md](tinh-nang.md).

| Endpoint | Việc làm | Mô tả chi tiết |
|---|---|---|
| `POST /api/analyze` | Phân tích một link video (`tai_ve/routes/phan_tich.py`) | Bên dưới |
| `GET /api/discover` | Khám phá video theo chủ đề (`tai_ve/routes/kham_pha.py`) | Bên dưới |
| `GET/POST /api/cookies`, `DELETE /api/cookies/{ten_nen_tang}`, `GET/POST/DELETE /api/cookies/login`, `POST /api/cookies/login/{ten_nen_tang}`, `POST /api/cookies/refresh/{ten_nen_tang}` | Nhập, xoá, xem trạng thái cookie hoặc đăng nhập/làm mới cookie bằng cửa sổ riêng; không bao giờ trả giá trị cookie (`tai_ve/routes/quan_ly_cookie.py`) | Cài đặt → Cookie |
| `POST /api/translate` | Dịch văn bản (`ai/routes/quan_ly_ai.py`) | [Dịch](tinh-nang.md#dịch-sang-tiếng-việt) |
| `PUT /api/translate/api` | Bật/tắt dịch bằng API key đang dùng (Google AI Studio/Gemini...) mà không xoá key; `GET /api/translate/status` trả thêm `current` và `chain[]` (thứ tự Claude → ChatGPT → DeepSeek → Meta AI → Grok → Qwen → API key, trạng thái, công tắc và lỗi gần nhất của từng trình dịch) | [Dịch](tinh-nang.md#dịch-sang-tiếng-việt) |
| `GET/PUT /api/translate/claude` {enabled, model, nguong}, `POST /api/translate/claude/test` | Claude qua Claude Code CLI, đứng ĐẦU chuỗi dịch và viết nội dung, tính vào hạn mức gói Claude (Pro/Max), không dùng API key (`ai/services/claude_code.py`): trạng thái (đường dẫn CLI, model, % hạn mức 5 giờ / tuần đã dùng, đang nghỉ / tạm bỏ qua vì lỗi), bật/tắt (409 khi không tìm thấy CLI), đổi model (mặc định opus; sonnet, haiku; Fable bị chặn theo lời dặn của người dùng) và ngưỡng tự nghỉ (10 đến 100 %), dịch thử ba câu thật (502 kèm lý do khi lỗi). Đăng nhập làm trong chính Claude Code (`/login`) | [Dịch](tinh-nang.md#dịch-sang-tiếng-việt) |
| `PUT /api/translate/web-khac/{meta\|grok\|qwen}`, `POST …/test` | Bật/tắt dịch dự phòng bằng Meta AI / Grok / Qwen (`{enabled}`, trả như `GET /api/translate/status`); dịch thử ba câu thật (409 khi chưa đăng nhập, 502 kèm lý do khi lỗi). Đăng nhập các AI này ở tab "Lấy lời từ video" | [Dịch](tinh-nang.md#dịch-sang-tiếng-việt) |
| `GET/PUT /api/translate/chatgpt` {enabled}, `POST /api/translate/chatgpt/login`, `POST …/login/cancel`, `POST …/test` | Dùng ChatGPT (chatgpt.com, cùng phiên đăng nhập với tab Nội dung) viết tên, mô tả và hashtag video thay DeepSeek. `enabled` ở đây là công tắc "viết tên và mô tả" (`video_meta`), độc lập với "dùng làm dự phòng" của tab Nội dung | [Dịch](tinh-nang.md#dịch-sang-tiếng-việt) |
| `GET/PUT /api/translate/web`, `POST /api/translate/web/login`, `POST …/login/cancel`, `POST …/test` | Dịch bằng trang web chat DeepSeek qua cửa sổ trình duyệt đăng nhập sẵn (không cần API key): trạng thái, bật/tắt, đăng nhập một lần, kiểm tra bằng một câu dịch thử | [Dịch](tinh-nang.md#dịch-sang-tiếng-việt) |
| `GET /api/ai-errors/summary`, `GET /api/ai-errors?status=moi\|da_sua`, `POST /api/ai-errors/{id}/fixed?fixed=true\|false`, `POST /api/ai-errors/fixed-all`, `DELETE /api/ai-errors/{id}`, `DELETE /api/ai-errors?scope=fixed\|all` | Lỗi của các AI web chat (DeepSeek, ChatGPT, Claude, Gemini, Grok, Qwen, Meta AI) ghi tự động vào bảng SQLite `loi_ai_web`: biểu tượng cảnh báo ở thanh trên hiện khi có lỗi mới, bấm để xem chi tiết, sao chép gửi Claude sửa, rồi đánh dấu đã sửa hoặc xoá (`ai/routes/loi_ai_web.py`) | [Dịch](tinh-nang.md#dịch-sang-tiếng-việt) |
| `GET/POST /api/translate/keys`, `PATCH/DELETE /api/translate/keys/{id}`, `POST .../activate`, `POST .../test`, `GET .../models`, `POST /api/translate/models` | Quản lý nhiều API key AI dịch (thêm, sửa, xoá, chọn key đang dùng), dịch thử, và tải danh sách model qua địa chỉ API (không bao giờ trả giá trị key) | [Dịch](tinh-nang.md#dịch-sang-tiếng-việt) |
| `GET /api/subtitles` | Phụ đề YouTube (`phu_de/routes/lay_phu_de.py`, query `url`) | [Phụ đề](tinh-nang.md#phụ-đề-và-bản-dịch-tiếng-việt-youtube) |
| `GET /api/activity` (việc đang chạy nền và kết quả vừa xong, cho khung góc phải dưới) | Khung "Tác vụ nền" ở mọi trang | [Tác vụ nền](tinh-nang.md) |
| `GET /api/profiles/stats` | `{stats: {mã kênh: {in_library, unprocessed, errors, last_added_at, crawled_to, crawl_complete, crawled_at, listable, scheduled, crawling}}}`: thống kê từng kênh từ dữ liệu cục bộ (`kho_video/services/thong_ke_kenh.py`), không gọi nền tảng | Dòng thống kê và nút "Lấy mới" ở Kênh đã lưu |
| `GET /api/errors` | `{events[{kind, at, title, detail, by, href}], diagnostics, kinds}`: nhật ký lỗi gom từ Kho, quy trình, lịch, lưu kênh (mới nhất trước, bỏ trùng, tối đa 200; `he_thong/services/nhat_ky_loi.py`) và khối chẩn đoán để sao chép | Trang Nhật ký lỗi |
| `GET/PUT /api/snapwc` | Trạng thái và công tắc tải Bilibili qua snapwc.com (`tai_ve/routes/tich_hop_snapwc.py`) | Cài đặt tải Bilibili |
| `GET /api/meta`, `POST /api/meta/login`, `POST /api/meta/login/cancel`, `POST /api/meta/test` | Meta AI web (thử nghiệm, `ai/services/meta_web.py`): trạng thái, đăng nhập bằng cửa sổ riêng, kiểm tra phiên (trả `{ok, ms, files[{accept, multiple}], attach}`) | Thẻ Meta AI ở trang AI dịch |
| `GET /api/qwen`, `POST /api/qwen/login`, `POST /api/qwen/login/cancel`, `POST /api/qwen/test`, `POST /api/qwen/tai-len/bo` | Qwen (chat.qwen.ai, `ai/services/qwen_web.py`): nơi THAY Grok khi Grok báo hết lượt. Trạng thái (kèm `het_luot_con`, và `tai_len_hong_con` / `tai_len_hong_luc` / `tai_len_hong_loi` khi đang nghỉ gửi file sau một lần tải lên bị từ chối), đăng nhập bằng cửa sổ riêng, kiểm tra phiên (trả `{ok, ms, files}`, không gửi gì), bỏ thời gian nghỉ gửi file (`tai-len/bo`, nút "Thử gửi file cho Qwen ngay") | Thẻ Qwen ở trang AI dịch |
| `POST /api/grok/het-luot/bo` | Bỏ thời gian nghỉ vì Grok hết lượt (Grok thử lại ngay). `GET /api/grok` có thêm `het_luot_con` (giây còn nghỉ) và `het_luot_luc` | Nút "Thử lại Grok ngay" |
| `POST /api/grok/clean?keep=2` | Xoá các đoạn chat cũ trên grok.com (chừa `keep` đoạn gần nhất, không đụng chat gắn sao) | Nút thùng rác ở thẻ Grok |
| `POST /api/grok/clean-files?keep=3&dry_run=` | Xoá file đã tải lên Grok bằng API nội bộ (`/rest/assets`); `dry_run=true` chỉ đếm, trả `{total, would_delete, nguon, khoa_mau, phan_loai}` (không có tên file). Đường xoá bằng API chậm và từng dừng giữa chừng, nên xoá nhiều file dùng đường giao diện bên dưới | Nút thư mục ở thẻ Grok |
| `POST /api/grok/clean-files-ui?keep=3&toi_da=&dry_run=` | Xoá file ở tab "Phương tiện" của grok.com/library bằng giao diện (nhấp chuột thật trong cửa sổ Grok của AutoReup, đưa vào màn hình): thẻ thứ `keep+1` → "⋯" → "Xóa", lặp lại; `toi_da` giới hạn số file xoá lần này, `dry_run` đếm thẻ đã tải. Mất vài giây mỗi file, giữ khoá trình duyệt Grok suốt thời gian đó | Gọi bằng API (chưa có nút) |
| `POST /api/grok/thu-vien/kham?menu=N` | Công cụ dò chỉ đọc trang Thư viện của grok.com: trả các tab, các nút, HTML thẻ đầu; `menu=N` mở thử menu "⋯" của nút thứ N rồi đóng, không bấm mục nào | Gọi bằng API |
| `GET/PUT /api/loi-goc/nguon` {meta_nghe, grok_nghe, ocr_ai, deepseek_cuoi, chuan_hoa_claude} | Công tắc các nguồn lấy lời gốc dùng AI (`phu_de/services/nguon_loi_goc.py`): Meta AI nghe bản nhẹ (đứng đầu, mặc định bật), Grok rồi Qwen nghe (mặc định bật), đọc chữ trên hình bằng AI trước khi nghe (mặc định tắt), DeepSeek đọc chữ như ngoại lệ cuối (mặc định bật); `chuan_hoa_claude` (mặc định bật): Claude Code CLI chuẩn hoá lời gốc đọc từ hình. GET kèm `grok_dang_nhap`, `meta_dang_nhap`, `qwen_dang_nhap`, `deepseek_bat`, `claude_san_sang`. Thứ tự nghe: Meta AI, Grok, Qwen, nhận dạng giọng nói tại máy, DeepSeek. Đã bỏ `POST /api/library/{id}/meta-transcript` | Trang AI dịch, tab "Lấy lời từ video" |
| `GET /api/backup`, `POST /api/backup/restore` `{bundle}` | Xuất cấu hình (kênh, quy trình theo lịch, lịch, Studio; không có cookie/khoá/video) và khôi phục có kiểm tra từng phần, giữ `.bak` (`he_thong/routes/sao_luu.py`, `he_thong/services/sao_luu_cau_hinh.py`). Trả `{restored, skipped, notes}` | Mục "Sao lưu cấu hình" trong Cài đặt |
| `GET/DELETE /api/edit/jobs/{ma_tac_vu}`, `GET /api/data/usage`, `DELETE /api/data/items/{nhom}/{ma_muc}`, `DELETE /api/data/generated?everything=` | Xem/huỷ tác vụ, xem dung lượng, xoá riêng hoặc dọn file do ứng dụng tạo (`he_thong/routes/quan_ly_tac_vu.py`) | Mục dọn dữ liệu trong Kho/Cài đặt |
| `GET /api/attention` | `{entries[{key, level: error\|warn, title, detail, href, action, do}], errors}`: việc cần người để mắt tới (video xử lý lỗi/tạm dừng, gửi Studio lỗi, cookie hết/sắp hết hạn, lượt chạy quy trình lỗi, ổ đĩa dưới 10 GB). Thành phẩm kẹt cùng một bước được GOM một dòng (`tp-ket:buoc:<bước>`: lỗi chung, ghi khi nguyên nhân đã hết); bước làm lại tại chỗ được (ảnh bìa) có `do = {kieu: "lam_lai_buoc", buoc, nhan_buoc, nguon[], nhan}` để giao diện gọi `POST /api/library/{nguon}/stages/{buoc}/rerun` cho từng video. Dữ liệu từ `he_thong/services/chu_y.py`, chỉ đọc | Khối "Cần chú ý" ở Tổng quan |
| `GET /api/quan-tri?so_ngay=7` | Số liệu trang Tổng quan dạng quản trị (`he_thong/services/quan_tri.py`, chỉ đọc, không mở trình duyệt, không gọi mạng): `{ai[{ma, ten, vai_tro[], bat, dang_nhap, dang_nhap_luc, nghi_giay, lan_cuoi{ok, luc, loi}, loi_moi, trang_thai: san_sang\|canh_bao\|nghi\|loi\|tat, ly_do, href}], he_thong[{ma, ten, trang_thai: ok\|canh_bao\|loi\|tat, chi_tiet, href}], cong_doan{so_ngay, tong_giay, cong_doan[{ma, ten, lan, loi, ti_le_loi, tb, trung_vi, lau_nhat, tong, ty_trong, cham_nhat, hay_loi_nhat, loi_gan}]}, san_luong{lay_ve, xu_ly_xong, loi, thanh_pham, da_dang, giay_moi_video}, loi{nhóm: lý do}}`; nhóm đọc lỗi thì trống, không làm hỏng cả trang | Tổng quan |
| `GET/POST/DELETE /api/profiles…`, `POST /api/profiles/resolve` (link video hoặc link kênh → kênh, chưa lưu), `POST /api/profiles/{id}/refresh` (bổ sung avatar/tên còn thiếu) | Kênh đã lưu | [Kênh đã lưu](tinh-nang.md#kênh-đã-lưu-theo-dõi-kênh) |
| `GET /api/download` | Tải qua server (chỉ chạy local, route `backend/tai_ve/routes/tai_qua_may_chu.py`) | [Tải về máy](tinh-nang.md#tải-về-máy-tải-qua-server) |
| `/api/library…` | Kho lưu file video trên máy (chỉ chạy local) | [Kho](tinh-nang.md#kho-lưu-file-video-trên-máy) |
| `GET /api/library?tab=source\|product\|completed\|cho_don\|excluded&q=&platform=&channel=&status=todo\|active\|done\|error&sort=added\|title\|duration\|size\|status&cleaned=&offset=&limit=` | MỘT TRANG của một tab Kho, lọc/đếm/sắp xếp bằng SQL trên bảng `ban_ghi` (`kho_video/services/trang_kho.py`; chỉ mục không nằm trong SQLite thì cùng quy tắc bằng Python): `{items, offset, limit, total, bytes, has_more, tab_total, tab_bytes, counts{source, source_cleaned, product, completed, cho_don, cleaned, excluded} (`cho_don` = cụm Hoàn thành chưa dọn mà lần kiểm bài gần nhất thấy đủ bài trên mọi nền tảng, `kiem_bai_dang.cum_da_len_du`, không nằm ở `completed`; tab Video gốc và Hoàn thành ẩn mục đã dọn `archived` trừ khi `cleaned=true`; `source_cleaned` / `cleaned` = số mục đã dọn của hai tab đó, cho nút "Hiện video đã dọn"), status_counts, platforms, channels, groups[{platform, channel, n, bytes}], jobs, crawls, dir, o_trong}` (`o_trong` = số byte còn trống của ổ chứa Kho, trang Kho cảnh báo khi dưới 10 GB); mục có thêm `completed_unit`, `has_product`, `source{flow, missing}` (thành phẩm), `split_parts` (video đã chia), `excluded_ly_do` + `trung_voi` (mục loại bỏ do máy tự bỏ: phần Bilibili TRÙNG nội dung với phần đã có, xem `backend/kho_video/AGENTS.md`). Không có `tab` thì trả CẢ Kho như cũ (Tổng quan, Quy trình, Lịch dùng) | Trang Kho (phân trang 60 video, "Xem thêm") |
| `POST /api/library/tai-len?name=&workflow_id=` | Tải một video từ máy lên Kho: thân yêu cầu là nguyên file, `Content-Type: application/octet-stream` (khác thì 415). Trả `{status: "started", job_id}` (theo dõi và huỷ như các tác vụ lưu Kho khác, `/api/library/jobs/{id}`) hoặc `{status: "exists", item}` khi Kho đã có đúng file đó. Lỗi: 400 (đuôi không hỗ trợ, file rỗng, nhận thiếu), 413 (quá 20 GB), 507 (ổ đĩa không đủ chỗ) |
| `GET /api/library/cleanup?unposted=`, `POST /api/library/cleanup` `{item_ids, unposted}` | Gợi ý dọn video gốc đã xong và có thành phẩm (`{items[{id, title, size, reason, posted}], count, bytes}`), và dọn file gốc nhưng giữ hồ sơ (`kho_video/services/don_kho.py`, `kho.archive_item`, mục có `archived`; máy chủ kiểm lại ứng viên). Trả `{archived, freed, skipped}` | Gợi ý dọn ở tab "Dọn dẹp và file tạo ra" của Kho |
| `POST /api/library/cleanup-completed` `{item_ids}` | Dọn video Hoàn thành: xoá thành phẩm và file gốc, giữ hồ sơ link. Chỉ dọn video mà lần kiểm bài gần nhất đã thấy đủ bài trên nền tảng. Trả `{cleaned, products, freed, skipped, chua_dang_du[{id, title, ly_do}]}` |
| `GET /api/library/cleanup-excluded`, `POST /api/library/cleanup-excluded` `{item_ids}` | Video đã loại bỏ mà tác vụ lồng tiếng còn trên đĩa (`{items[{id, title, channel, platform, at, jobs[{id, status, size}], size}], count, bytes}`), và xoá các tác vụ đó, giữ hồ sơ link (trả `{cleaned, jobs, freed, skipped}`). `POST /api/library/exclude` trả thêm `con_lai {count, bytes}` |
| `GET /api/library/file-sot`, `POST /api/library/file-sot/xoa` `{tep[]}` | File hình / tiếng trong thư mục Kho mà không video nào dùng (`{tep[{tep, bytes, giai_phong, sua_luc, cho_xoa, video}], bytes, giai_phong, cho_xoa}`), và xoá các file đã chọn (server dò lại trước khi xoá; trả `{xoa, giai_phong, bo_qua[{tep, ly_do}]}`). Có thể có thành phẩm chưa đăng nên app không tự xoá |
| `POST /api/library/{id}/ocr` `{position: bottom\|middle\|top, lang}` | Tác vụ đọc chữ in trên hình bằng DeepSeek (`phu_de/services/doc_chu.py`, cần bật DeepSeek, nếu không 409); tiến độ và huỷ qua `/api/edit/jobs/{id}`, kết quả `{lang, cues, by: "ocr", frames, requests}` | Tuỳ chọn "Lấy lời từ chữ in trên hình" ở tab Quy trình |
| `POST /api/library/estimate` | `{item_ids, langs}` → `{total, asr, job, items[{id, sec, asr}], samples, learned}` (giây): ước tính thời gian xử lý; học từ các lần nhận dạng/lồng tiếng thật, ghi ở `data/timings.json` (`TIMINGS_FILE`, `he_thong/services/uoc_tinh.py`), chưa có mẫu thì dùng hệ số khởi điểm | Dòng ước tính ở thanh chạy tab Quy trình |
| `GET /api/library/links`, `POST /api/library/links/xoa-file` {item_ids} | Tab "Link đã lưu" của Kho (`kho_video/services/link_kho.py`): mọi video GỐC đã lưu, kể cả đã xoá file (`links[{id, tieu_de, tieu_de_vi, nen_tang, kenh, url, luu_luc, co_file, dung_luong, da_xoa{luc, ly_do, giai_phong}, loai_bo, xu_ly, thanh_pham, khong_xoa, phan, da_chia}]`, `dem{tong, con_file, da_xoa_file, loai_bo, dung_luong}`); xoá file video và tiếng của các video đã chọn nhưng GIỮ link, lời gốc, bản dịch, các bước, thành phẩm (`kho.archive_item`, lý do "Xoá file, giữ link"): trả `{xoa, giai_phong, bo_qua[{id, ly_do}]}`, máy chủ tự kiểm từng mã (không nhận thành phẩm, video đang xử lý, video đã hết file) | Trang Kho, tab Link đã lưu |
| `GET /api/library/summary` | `{enabled, count, bytes}`: số video và dung lượng Kho cho thanh bên mọi trang, không trả danh sách mục (dùng thay cho `GET /api/library` ở nơi chỉ cần số liệu) | Thanh bên |
| `PUT /api/library/{id}/cues` `{lang, cues: [[bắt đầu, độ dài, chữ]], by}` | Ghi đè lời gốc đã lưu của một mục (ví dụ câu trả lời Meta AI dán lại, đã chỉnh giờ); `by` là nguồn ghi vào file (`meta`, `ocr`...), mặc định `tay`. Phải ghi QUA server vì chỉ mục Kho nằm trong bộ nhớ server. Đồng thời ghi công đoạn Lời gốc là xong theo quy trình đã xử lý video và đặt dấu `flow` đang LỖI về "chưa xử lý" (`quy_trinh.danh_dau_loi_goc_nhap`); trả thêm `cong_doan`, `flow_dat_lai`. 404 không có mục, 409 video đang xử lý, 400 dòng sai dạng | Lần chạy sau dùng ở bước "Lời gốc đã lưu" |
| `POST /api/library/{id}/transcript`, `POST /api/library/{id}/process` | Nút chạy tay ở tab Quy trình: lấy lời gốc của một mục Kho rồi chạy ngay với bộ tuỳ chọn gửi lên, cùng quy tắc với quy trình theo lịch (chỉ chạy local) | [Quy trình chuẩn](quy-trinh-chuan.md#chạy-tay-và-chạy-theo-lịch-là-một-đường) |
| `GET /api/library/{id}/stages`, `POST /api/library/{id}/stages/{key}/rerun` | Quy trình chuẩn: công đoạn của một video và trạng thái (`done`/`stale`/`pending`/`failed`/`off`), bắt làm lại từ một công đoạn (chỉ chạy local) | [Quy trình chuẩn](quy-trinh-chuan.md) |
| `/api/schedule…` | Lịch (`tu_dong_hoa/routes/lich.py`): một nút lấy video mới về kho, tự chạy theo giờ (chỉ chạy local) | [Lịch](tinh-nang.md#lịch-một-nút-lấy-video-mới-tự-chạy-theo-giờ) |
| `/api/workflows…` | Quy trình theo lịch (`tu_dong_hoa/routes/quy_trinh_theo_lich.py`): nhiều quy trình lồng tiếng, mỗi cái có tuỳ chọn và nguồn trong Kho; lịch tự chạy là việc lịch «Chạy quy trình» của tầng Xử lý (`/api/tang/xu_ly/viec`, từ 29/11/2026; trường `schedule` chỉ còn để đọc dữ liệu cũ, luôn tắt) (chỉ chạy local) | [Quy trình theo lịch](tinh-nang.md#quy-trình-theo-lịch-nhiều-quy-trình-mỗi-cái-một-lịch) |
| `/api/dang…`, `/api/library/{id}/dang[/da-dang]` | Đăng thành phẩm lên YouTube / Facebook (page, tài khoản cá nhân) / TikTok bằng trình duyệt thật: `GET /api/dang` (nơi đăng, trạng thái đăng nhập, việc gần đây), `POST /api/dang/dich` (lưu nơi đăng), `DELETE /api/dang/dich/{id}` (xoá nơi đăng), `POST /api/dang/dich/{id}/thong-tin` (lấy tên và logo), `GET /api/dang/anh/{id}` (logo), `POST /api/dang/dang-nhap/{nền tảng}[/huy]`, `POST /api/library/{id}/dang` `{dich[], force, chay_thu, anh_bia, anh_bia_goc, yt_hien_thi}` (xếp hàng đăng; `chay_thu` dừng trước nút đăng cuối; `anh_bia_goc` đặt nguyên ảnh bìa gốc của video gốc thay ảnh bìa AI; `yt_hien_thi` = `cong_khai` \| `rieng_tu`, chỉ YouTube, bỏ trống thì giữ chế độ đã chọn lần trước của video, chưa có thì công khai), `POST /api/library/{id}/dang/da-dang` (sửa dấu khi đã đăng mà báo lỗi), `GET /api/kiem-bai-dang` (kết quả kiểm bài đã đăng THẬT trên nền tảng của các thành phẩm Hoàn thành: `ket_qua[mã thành phẩm] = {du, nguon, nen_tang: {youtube|tiktok|facebook: {kq: co|khong_thay|chua_cong_khai|khong_kiem, chi_tiet, dich, link}}}`, và lần kiểm bấm tay có đang chạy không, `muc` / `cho` = mã video gốc đang kiểm / chờ kiểm tiếp), `POST /api/kiem-bai-dang` (kiểm ngay ở luồng nền, chỉ xem, không đăng hay dọn; không có thân = mọi video Hoàn thành dọn được, `{item_ids: [mã video gốc]}` = chỉ các video đó, kể cả video còn bản chưa đăng; đang kiểm thì xếp vào `cho`). Chỉ chạy local; route: `backend/tu_dong_hoa/routes/dang_trinh_duyet.py` | [Đăng bằng trình duyệt](tinh-nang.md#đăng-bằng-trình-duyệt) |
| `/api/bai-dang…` | Quy trình 4, reup bài đăng (ảnh + chữ) của một kênh YouTube lên Facebook bằng trình duyệt thật: `GET /api/bai-dang` (lần chạy gần đây, `dang_chay`, bài đã lưu và trạng thái đăng từng nơi), `POST /api/bai-dang/chay` `{kenh_id, dich_id, gioi_han (1-30), dich_sang_vi, ai_chinh_sua, chay_thu}` (kênh và nơi đăng chỉ nhận MÃ đã lưu; `ai_chinh_sua` chỉ tắt bước AI, link và nguồn luôn bị bỏ; `chay_thu` dừng trước nút Đăng; mỗi lúc một lần chạy, trùng thì 409), `GET/DELETE /api/bai-dang/chay/{mã}` (tiến độ sáu bước và từng bài / huỷ), `POST /api/bai-dang/{khoá}/dat-lai` `{dich_id, trang_thai: da_dang \| chua}` (xử lý bài "cần kiểm tra"), `GET /api/bai-dang/chay-thu.png` (ảnh chụp trình soạn lúc chạy thử dừng). Chỉ chạy local; route: `backend/tu_dong_hoa/routes/bai_dang.py` | [Quy trình 4](tinh-nang.md#quy-trình-4-reup-bài-đăng-ảnh-và-chữ-lên-facebook) |
| `/api/studio…`, `/api/library/{id}/studio` | Gửi thành phẩm sang Social Content Studio để duyệt và đăng Facebook / YouTube, đồng bộ trạng thái (chỉ chạy local, Studio phải chạy trên cùng máy; route: `backend/tu_dong_hoa/routes/tich_hop_studio.py`) | [Gửi sang Studio](tinh-nang.md#gửi-sang-studio) |
| `/api/edit/…` | Chỉnh sửa video bằng ffmpeg (chỉ chạy local) | [Chỉnh sửa](tinh-nang.md#chỉnh-sửa-video-tab-chỉnh-sửa) |
| `/api/dub/…`, `/api/stt/…` | Lồng tiếng (`giong_noi/routes/long_tieng.py`) và nhận dạng giọng nói (`giong_noi/routes/nhan_dang_giong_noi.py`; chỉ chạy local) | [Lồng tiếng](tinh-nang.md#lồng-tiếng-đa-ngôn-ngữ) |

`POST /api/analyze`

Request:

```json
{ "url": "https://www.tiktok.com/@user/video/123" }
```

Response 200:

```json
{
  "platform": "TikTok",
  "title": "...",
  "thumbnail": "https://...",
  "duration": 42,
  "max_height": 1080,
  "download_height": 1080,
  "max_fps": 60,
  "download_fps": 30,
  "fps_limit": 30,
  "fps_over": false,
  "capped": false,
  "ext": "mp4",
  "direct_url": "https://...",
  "description": "..."
}
```

`description` là mô tả gốc của video (tối đa 4000 ký tự, có thể rỗng). Ngoài ra còn các trường `split`, `audio_tracks`, `channel`, `channel_url`, `proxy_url`. `max_fps`/`download_fps` là số nguyên hoặc `null` khi nền tảng không khai báo; `fps_limit` là mức `MAX_FPS` đang đặt (`null` = không giới hạn) và `fps_over` là `true` khi không có bản nào ≤ mức đó nên đã lấy bản cao hơn.

`POST /api/quality` — cùng body với `/api/analyze`, chỉ trả `{ max_height, download_height, max_fps, download_fps, fps_limit, fps_over, capped }` và không đăng ký mã tải (dùng cho nút "Độ phân giải & fps" ở Khám phá và Kênh đã lưu). Lỗi giống `/api/analyze`.

Lỗi: `400` link không thuộc nền tảng hỗ trợ, `422` không phân tích được hoặc không có mp4 gộp sẵn. Nội dung lỗi nằm ở trường `detail`.

Logo mặc định (chỉ chạy local, lưu ở `data/logo/`): `GET /api/edit/logo` → `{ exists }`; `POST /api/edit/logo?name=logo.png` (body là ảnh, ≤ 10 MB, kiểm tra là ảnh hợp lệ) lưu và thay logo cũ; `DELETE /api/edit/logo`; `GET /api/edit/logo/file` trả ảnh để xem trước; `POST /api/edit/logo/use` đăng ký bản sao làm nguồn `{ kind: "upload", ref: id }` cho `logo.source` của `/api/edit/jobs` (mã hết hạn sau vài giờ nên đăng ký lại mỗi lần xuất).

`GET /api/dub/voices` — các giọng edge-tts gom theo mã ngôn ngữ của dự án: `{ "vi": [{ name, locale, gender, label?, default }], ... }` (`default` = giọng được dùng khi không chọn riêng, đúng một giọng cho mỗi giới tính; cần mạng; `503` nếu chưa cài edge-tts). Khi đã cấu hình VieNeu (xem [cai-dat.md](cai-dat.md#giọng-vieneu-tiếng-việt-tuỳ-chọn)), danh sách `vi` mở đầu bằng 3 giọng có tên dạng `vieneu:Trúc Ly` kèm `label`. `GET /api/dub/status` có thêm `vieneu` (đã dùng được hay chưa).

`GET /api/dub/sample?lang=vi&voice=<tên giọng>&gender=Female|Male&rate=0` — trả `audio/mpeg` (edge-tts) hoặc `audio/wav` (VieNeu) đọc một câu mẫu để nghe thử (`voice` bỏ trống thì chọn theo `gender`, tiếng Việt ưu tiên giọng VieNeu khi có; giọng phải thuộc đúng ngôn ngữ, nếu không trả `400`; `rate` trong ±50).

`POST /api/dub/sample` — nghe thử bằng VĂN BẢN của người dùng (ô "Văn bản nghe thử" ở Cài đặt). Thân JSON `{"lang": "vi", "voice": "", "gender": "Female|Male", "rate": 0, "text": "..."}` (`text` tối đa 6000 ký tự, `voice` và `rate` như bản GET). Số thứ tự dòng, mốc thời gian .srt, dòng `WEBVTT` và dòng không có chữ (♪, …) bị bỏ; còn lại mỗi dòng đọc riêng bằng đúng đường đọc của lồng tiếng (edge-tts song song, VieNeu qua nhóm tiến trình riêng, cùng cách chỉnh tốc độ) rồi ghép thành một file `audio/wav` có khoảng nghỉ 0,35 giây. Chỉ đọc các dòng đầu (khoảng 1200 ký tự, tối đa 40 dòng, không cắt giữa dòng): header `X-Doc-Dong: <đã đọc>/<tổng số dòng>` cho biết phần bị cắt. Lỗi: `400` (không có chữ nào để đọc, ngôn ngữ hoặc giọng không hợp lệ), `502` (không đọc được dòng nào, thông báo nêu lý do), `503` (thiếu edge-tts).

`POST /api/dub/jobs` nhận thêm `voices` (`{mã ngôn ngữ: tên giọng}`, giọng sai ngôn ngữ thì bỏ qua và tự chọn) và `rate` (tốc độ đọc, % từ −50 đến 50).

`POST /api/edit/jobs/{id}/as-source` — dùng kết quả mp4 của một tác vụ chỉnh sửa/ghép (đã xong) làm nguồn chỉnh sửa tiếp; trả như khi tải file lên.

`POST /api/edit/compose` — body `{ clips: [{kind, ref}, ...] (1–30), audio: {kind, ref}, fit: "audio"|"loop"|"video", name, music?: {kind, ref}, music_volume?: 0–1 (mặc định 0.25) }`: ghép các clip hình (bỏ tiếng) thành mp4 và đặt âm thanh của `audio`. `music` (tuỳ chọn, không có hoặc `music_volume` <= 0.01 là tắt) là nhạc nền trộn nhỏ phía sau, lặp cho đủ độ dài và mờ dần 2 giây ở cuối; file không có âm thanh bị từ chối 400, mã tải lên hết hạn báo 404. Nguồn là mã tải hoặc file tải lên như các API chỉnh sửa khác; tiến độ và tải file qua `/api/edit/jobs/{id}` và `/api/edit/jobs/{id}/file`. Response `{id, audio_duration, video_duration, length, level, message}`: `level` là `warn` (video ngắn hơn âm thanh ở `audio`, hoặc lệch độ dài ở `video`, kết quả bị khuyết), `info` (đã tự cắt hoặc lặp cho vừa) hoặc `null` (khớp, lệch dưới 1 giây); `message` là câu tiếng Việt để hiện cho người dùng.

`POST /api/stt/detect` (`giong_noi/routes/nhan_dang_giong_noi.py`) — body `{ video?, audio? }` (nguồn là mã tải hoặc file tải lên), nghe 30 giây đầu và trả `{ lang, p }` (mã ngôn ngữ, độ tin cậy hoặc `null` khi dùng API). Cần whisper.cpp + mô hình hoặc `TRANSCRIBE_API_KEY`; lỗi trả `422`.

`POST /api/dub/jobs/{id}/files/{key}/as-source` — đăng ký file mp4 kết quả của tác vụ lồng tiếng làm nguồn của tab Chỉnh sửa (chỉ chạy local); trả `{ id, name, size, duration, has_video, ... }` như khi tải file lên, dùng với `{ kind: "upload", ref: id }`.

`GET /api/discover` — khám phá video theo chủ đề (tab "Khám phá"):

| Tham số | Giá trị | Mặc định |
|---|---|---|
| `q` | chủ đề, 1–100 ký tự (bắt buộc) | |
| `region` | `vn`, `cn` | `vn` |
| `platform` | `youtube`, `tiktok`, `douyin`, `bilibili` | `youtube` |
| `sort` | `popular`, `new`, `relevance` | `popular` |
| `period` | `any`, `hour`, `today`, `week`, `month`, `year` | `any` |
| `limit` | 1–24 | 12 |
| `offset` | 0–96, vị trí bắt đầu của lô (nút "Xem thêm") | 0 |
| `query_lang` | `auto`, `none`, `en`, `zh-CN`, `ja`, `ko` | `auto` |

`query_lang` là ngôn ngữ dịch từ khoá trước khi tìm: `auto` chỉ dịch tiếng Việt sang tiếng Trung ở khu vực `cn` (tên riêng/tiếng Anh giữ nguyên), `none` không dịch, các mã còn lại dịch sang ngôn ngữ đó nếu từ khoá chưa ở ngôn ngữ đó. Từ khoá thực sự dùng để tìm nằm ở `search_query`.

Response 200: `{ region, platform, query, search_query, items: [{ id, title, thumbnail, duration, view_count, channel, url }], has_more }`. `has_more` là `true` khi lô đầy (`items` đủ `limit`) và `offset + limit` chưa chạm 96; giao diện lấy 12 video mỗi lần và nút "Xem thêm" gọi tiếp với `offset` bằng số video server đã trả (Bilibili tính trang theo `offset // limit`, nên `offset` nên là bội của `limit`). Bấm một video trong danh sách sẽ điền `url` vào tab "Dán link" và gọi `/api/analyze`.

Hiện **YouTube** (khu vực `vn`) và **Bilibili** (khu vực `cn`) hoạt động. YouTube dùng tìm kiếm qua yt-dlp. Bilibili dùng API tìm kiếm công khai với mã `buvid` ẩn danh (không cần đăng nhập hay API key), hỗ trợ đủ `sort`, `period`. Các video Bilibili trong danh sách chỉ xem/mở được trên Bilibili: video chỉ có luồng hình và tiếng tách riêng, và API chi tiết video bị chặn (412), nên `/api/analyze` trả lỗi giải thích. `tiktok` và `douyin` trả `501` kèm lý do: yt-dlp không lấy được danh sách TikTok (extractor bị đánh dấu hỏng), và Douyin không có tìm kiếm/hashtag (cookie không giúp phần này). Tổ hợp khu vực/nền tảng không hợp lệ trả `400`. Khu vực chỉ giả lập mã quốc gia khi gọi YouTube nên kết quả theo vùng mang tính tương đối.

## Hệ thống, ba tầng, series và các nhóm còn lại

Các endpoint dưới đây đều có thật trong app (đối chiếu với danh sách route của FastAPI ngày 14/11/2026). Ba tầng và cơ sở dữ liệu giải thích ở [kien-truc-3-tang.md](kien-truc-3-tang.md).

| Endpoint | Việc làm |
|---|---|
| `GET /api/tang` | Tổng quan ba tầng (`luu_tru`, `xu_ly`, `studio`): mỗi tầng kèm loại việc lịch và danh sách việc. `luot_cho` = mọi lượt đang đợi của tầng (`dang_cho` chỉ đếm lượt bấm tay). Từng việc có `cho_tu` (lúc bấm Chạy mà phải đợi), `den_han` (đã tới giờ mà tầng đang bận), riêng tầng `xu_ly` có `cho_may` (việc đã bắt đầu nhưng quy trình của nó còn đợi máy rảnh) |
| `GET /api/tang/xu_ly/hang-doi` | Hàng đợi xử lý video (chỉ đọc): `{now, dang_chay[{loai: quy_trinh\|viec\|thu_cong, nguon: lich\|tay, ten, workflow_id, viec_id, viec_ten, bat_dau, dang_huy, ghi_chu, video[{id, title, trang_thai, dang, phan_tram, buoc, xong, tong, loi...}]}], cho[{id, vi_tri, loai, nguon, ten, workflow_id, viec_id, viec_ten, cho_tu, khung, bo_qua, ghi_chu, video[{id, title, channel, duration, retry, attempts, finishing, so_phan...}]}]}`. `cho` đúng thứ tự sẽ chạy; `bo_qua` = lý do tới lượt sẽ không chạy (hết khung giờ, quy trình tạm dừng); video của lượt chờ là dự kiến theo Kho lúc này |
| `GET/PUT /api/tang/xu_ly/chuan-bi` | Lớp chuẩn bị trước (`tu_dong_hoa/services/chuan_bi_truoc.py`): `{bat, so_phim, so_phim_toi_da, dang{id, title, muc: mang\|doc, stage, percent, bat_dau, dang_dung}\|null, ly_do, phim[{id, title, quy_trinh, muc, loi, so_loi}]}`. `PUT {bat?, so_phim? (1 đến 5)}`; tắt thì việc đang làm dừng, phần đã làm vẫn giữ |
| `GET /api/tang/xu_ly/cho-xu-ly` | Video gốc chờ xử lý nhìn từ Kho (chỉ đọc, ~1 giây vì đọc cả Kho): `{quy_trinh[{id, ten, lich, lan_toi, tam_dung, dang_chay, luot_toi[mã video], ghi_chu}], video{mã video gốc: {wf, vi_tri}}}`. `luot_toi` = video lượt tự chạy tới SẼ lấy, `ghi_chu` = vì sao lấy ít hơn (đủ thành phẩm chờ đăng, ổ đầy); `vi_tri` 0 = đầu hàng, null = không đứng trong hàng nào; `wf` null = không thuộc quy trình nào |
| `GET /api/tang/dieu-phoi` | Bảng điều phối theo QUY TRÌNH LỚN (`tang/services/dieu_phoi.py`, chỉ đọc): `{quy_trinh[{id, ten, nguon, kenh, trang_thai: loi\|cho\|tot, ly_do, nghen: lay_video\|xu_ly\|dang\|null, tu_dong{du, thieu}, dang_chay, khau[{ma: lay_video\|xu_ly\|dang, ten, trang_thai: loi\|cho\|nghi\|tot, ly_do[], tom_tat, viec[], hanh_dong[{kieu: lien_ket\|tao_viec, ...}], so, tu_dong}], nhip{xu_ly, dang, dang_chung}}], dem{loi, cho, tot}, viec_le[], luc}`; xếp Lỗi trước. `nghi` = khâu đợi khâu trước, không kéo cả quy trình thành Đang chờ. `nghen` = khâu cần sửa trước (`khau_nghen`: Lỗi trước Đang chờ, cùng mức thì khâu gần đầu ra trước, bỏ khâu đang chạy); `ly_do` của quy trình nói về khâu tệ nhất theo cùng thứ tự. `so.tam_dung` (khâu Xử lý) = quy trình đang tạm dừng, khi đó `nhip.xu_ly` = 0 |
| `GET/POST /api/tang/{tang}/viec` | Liệt kê / tạo việc lịch của một tầng (việc mới luôn TẮT) |
| `PUT/DELETE /api/tang/{tang}/viec/{id}` | Sửa / xoá một việc lịch |
| `POST /api/tang/{tang}/viec/{id}/chay` | Chạy ngay một việc lịch; tầng đang chạy việc khác thì XẾP HÀNG, trả `{ok, viec_id, cho}` (`cho` = vị trí trong hàng, `null` nếu chạy luôn). `GET /api/tang` ghi `cho` ở từng việc và `dang_cho` ở từng tầng |
| `DELETE /api/tang/{tang}/viec/{id}/cho` | Bỏ một việc khỏi hàng đợi chạy tay của tầng (404 nếu nó không còn chờ) |
| `GET /api/tang/{tang}/lich-su` | Lịch sử chạy của tầng |
| `GET /api/tang/ket-qua` | Trang Kết quả video: mỗi video gốc đã/đang xử lý một dòng (tiến độ bước, lỗi, nhóm để lọc) |
| `GET /api/tang/ket-qua/{mã}` | Chi tiết một video (mã video gốc hoặc thành phẩm): các bước, trạng thái, lỗi, thành phẩm nào được vào hàng chờ Studio; `ban_dai_da_dang` (bản dài đã đăng: video không làm lại nữa, bước mang `da_dang`), `da_don` (video gốc đã dọn, giữ link); mỗi `thanh_pham[]` có `anh_bia` = ảnh bìa tầng Studio đặt khi đăng: `anh` {`ma`, `vi`} (ảnh ở `/api/library/{ma}/thumb`, `vi` thì thêm `?lang=vi`) hoặc `null` kèm `ly_do`, `kieu`, `viec` (việc đăng quyết định kiểu ảnh), `ket_qua` theo nền tảng, `doi_sau_dang` (ảnh đổi sau khi bài đã lên) |
| `PUT /api/tang/ket-qua/{mã}/duyet` | Duyệt thủ công một thành phẩm vào hàng chờ Studio (ghi dấu), hoặc bỏ dấu |
| `POST /api/tang/studio/dang` | Trang Reels: đăng các thành phẩm đã chọn lên các nơi đã chọn (`anh_bia_goc`: dùng nguyên ảnh bìa gốc; đăng tay không đợi ảnh bìa AI; `yt_hien_thi`: chế độ trên YouTube `cong_khai` \| `rieng_tu`), tự Hoàn thành khi đăng đủ mọi nơi |
| `GET /api/tang/studio/viec/{id}/hang-cho` | Hàng chờ của một việc `dang_thanh_pham`: thứ tự sẽ đăng, trạng thái từng thành phẩm (`cho_anh_bia` = việc kiểu AI đang đợi việc «Chuẩn bị ảnh bìa»), `anh_bia` = kiểu ảnh bìa của việc, `yt_hien_thi` = chế độ trên YouTube của việc |
| `GET /api/series` | Danh sách phát theo kênh nguồn: mỗi kênh có các series, mỗi series có các phần xếp theo số phần |
| `POST /api/series/quet?thu=` | Quét Kho rồi ghi vào series những video có số phần trong tên gốc và đã được viết lại tên; `thu=true` chỉ đếm, không ghi |
| `PATCH/DELETE /api/series/{id}` | Đổi tên series (các phần viết SAU dùng tên mới) / xoá series (không đụng video trong Kho) |
| `GET /api/ten-phim` | Tên phim ở Kho (quy trình bật «Đặt tên phim riêng»): `chua_co`, `da_co` (chưa đăng), `sua_youtube` (danh sách phát đã có trên YouTube cần người dùng sửa tên, kèm `de_xuat`), `luot` đang chạy / vừa xong |
| `POST /api/ten-phim/dat` | Chạy nền: AI đặt tên mọi phim chưa có tên và đề xuất tên cho phim đã đăng; `{khoa: [...]}` = đặt LẠI các phim đó. 409 nếu đang chạy, chưa AI nào sẵn sàng hoặc không còn phim cần đặt |
| `POST /api/ten-phim/dung` | Dừng lượt sau phim đang hỏi AI |
| `PUT /api/ten-phim` | `{khoa, ten}`: tự sửa tên một phim chưa đăng (cả series và thành phẩm chưa gửi đăng) |
| `PUT /api/ten-phim/youtube/{id series}` | `{ten}`: người dùng ĐÃ tự đổi tên danh sách phát trên YouTube thành `ten`, AutoReup ghi theo; `ten` null = giữ tên cũ. Không gọi YouTube |
| `GET /api/csdl`, `POST /api/csdl/sao-luu` | Trạng thái cơ sở dữ liệu SQLite chính; sao lưu ngay một bản vào `data/backup/` |
| `GET /api/firebase`, `POST /api/firebase/sync`, `POST /api/firebase/backup`, `POST /api/firebase/restore` | Di sản (mặc định tắt, xem [kien-truc-3-tang.md](kien-truc-3-tang.md)): trạng thái; đẩy lại mọi file trong danh sách trắng (chế độ bản sao); tạo bản sao lưu hôm nay; khôi phục từ một bản sao lưu (tự chụp bản hiện tại trước, trả `before`) |
| `GET /api/browser`, `PUT /api/browser` | Trình duyệt dùng chung: bật chưa, có hiện không, có thu nhỏ ở taskbar không (`minimized`; `minimized_locked` = do biến môi trường định), đang chạy không, có xem được màn hình qua web không (`screen`, chỉ khi chạy Docker) và các cửa sổ (`owner` = `autoreup` hoặc `other`, chỉ có tên miền). PUT `{minimized}` bật / tắt thu nhỏ, áp luôn cho cửa sổ đang mở, trả trạng thái như GET (409 khi biến môi trường đã định hoặc file cấu hình hỏng) |
| `GET /api/health/checks`, `POST /api/health/run/{mã}` | Trang Kiểm tra tính năng: danh sách kiểm tra; chạy MỘT kiểm tra (lỗi vẫn trả 200 với `status = fail`) |
| `POST /api/stt/jobs`, `POST /api/stt/model` | Nhận dạng giọng nói: tạo tác vụ từ file tiếng/hình đã chọn; tải mô hình nhận dạng (tiến độ qua `/api/edit/jobs/{id}`) |
| `GET/PUT /api/thumbnail/gemini` | Trạng thái và cấu hình Gemini web (tạo ảnh bìa) |
| `POST /api/thumbnail/gemini/login`, `/login/cancel`, `/test`, `/clean` | Đăng nhập một lần bằng cửa sổ riêng; huỷ đăng nhập; kiểm tra phiên (chỉ mở trang và tìm ô chat, không tốn lượt tạo ảnh); dọn các phiên cũ |
| `POST /api/ai/clean?provider=all&keep=2`, `GET /api/ai/clean/status` | Dọn chat cũ của các AI web (chừa `keep` cuộc mới nhất) và xem kết quả lần dọn gần nhất |

## Nội dung (`/api/noi-dung`)

Route ở `noi_dung/routes/noi_dung.py`, logic ở `noi_dung/services/`. Mã (`ma`) là chuỗi 12 ký tự hex do server sinh. Việc AI (lập kế hoạch, viết bài, tạo ảnh) trả **202** kèm một dòng `lan_chay` (`trang_thai: "cho"`); tiến độ xem ở `GET /lan-chay` hoặc đọc lại bài/kế hoạch. Chưa bật Claude (hoặc chưa có AI tạo ảnh) thì **409** kèm hướng dẫn. `GET /prompt/{loai}` nhận thêm `de_xuat_trang`; `GET /tong-quan` có thêm `facebook: {dang_nhap, tong, chua_nhap}`.

| Endpoint | Việc làm |
|---|---|
| `GET /tong-quan` | Trạng thái Claude, AI tạo ảnh đang dùng, lịch, số việc đang mở, 20 lần chạy gần nhất |
| `GET/POST /trang`, `GET/PUT/DELETE /trang/{ma}` | Page (`GET /trang?ca_luu_tru=true` kèm Page đã lưu trữ; `GET /trang/{ma}` thêm `goi_y_bat_dau`; xoá Page xoá cả kế hoạch, bài, ảnh) |
| `GET /nguon-facebook` | Page Facebook (loại page) của Nơi đăng kèm `trang_id` Page Nội dung đã liên kết; `dang_nhap: false` thì chưa nhập được (kèm `chu_thich`). Không trả link page |
| `POST /nhap-facebook` `{muc: [{id, goi_y}], de_xuat_ai}` | Nhập các nơi đăng đã chọn thành Page Nội dung (201): `{da_tao[], bo_qua[], de_xuat, de_xuat_ghi_chu}`; 409 nếu Facebook chưa đăng nhập |
| `POST /trang/{ma}/de-xuat`, `GET /trang/{ma}/de-xuat-xem-truoc`, `POST /trang/{ma}/xac-nhan` | Nhờ AI đề xuất (lại) chủ đề cho Page (202, ghi đè chủ đề/đối tượng/giọng văn); xem prompt; bỏ nhãn "AI đề xuất, cần xem lại" |
| `POST /trang/{ma}/ke-hoach` `{bat_dau?}` | Lập kế hoạch (202; rỗng thì ngay sau kế hoạch cuối; 409 nếu Page đang lập kế hoạch khác) |
| `GET /trang/{ma}/prompt-xem-truoc` | Prompt lập kế hoạch đã điền thông tin |
| `GET /ke-hoach?trang_id=`, `GET/DELETE /ke-hoach/{ma}` | Kế hoạch (kèm số bài, số bài đã viết, có ảnh, đã đăng); chi tiết kèm `bai[]` |
| `GET /ke-hoach/{ma}/xuat?dinh_dang=csv\|md` | Tải kế hoạch kèm nội dung; CSV chặn công thức Excel |
| `GET /bai?trang_id&ke_hoach_id&trang_thai&ngay&q&anh&gioi_han&bo_qua` | Danh sách bài đã lọc `{tong, bai[]}` |
| `GET/PUT /bai/{ma}` | Chi tiết (kèm `phien_ban[]`, `anh[]`) / sửa tay; sửa `noi_dung` tạo phiên bản "tay" |
| `POST /bai/{ma}/trang-thai` `{trang_thai}` | `chua_viet`, `da_viet`, `da_duyet`, `da_dang`, `bo_qua` (`dang_viet` và `loi` do hệ thống đặt) |
| `POST /bai/{ma}/viet`, `POST /bai/viet-nhieu` `{ids}` | Viết bài bằng Claude (202); `viet-nhieu` trả `{xep_hang, bo_qua[]}` |
| `POST /bai/{ma}/anh`, `POST /bai/anh-nhieu` `{ids}` | Tạo ảnh minh hoạ (202) |
| `GET /bai/{ma}/prompt-xem-truoc?loai=viet_bai\|anh_bai` | Prompt đã điền thông tin của bài |
| `POST /bai/{ma}/khoi-phuc/{so}` | Khôi phục một phiên bản (tạo phiên bản mới) |
| `POST /bai/{ma}/dang` `{chay_thu}` | Đăng bài lên Page Facebook đã liên kết (202). `chay_thu` BẮT BUỘC: `true` = chạy thử (dừng trước nút Đăng, chụp khung soạn, không cần duyệt), `false` = ĐĂNG CÔNG KHAI THẬT (chỉ bài đã duyệt, có ảnh, Facebook đang đăng nhập). 409 kèm lý do khi chưa được; bài đang ở dấu "đã bấm Đăng" thì không đăng lại |
| `POST /bai/{ma}/dang/xac-nhan` `{da_len}` | Sau khi kiểm tra Facebook: bài đã lên (`true`, đánh dấu đã đăng) hay chưa (`false`, cho đăng lại). Chỉ khi bài đang ở dấu `da_bam` |
| `GET /bai/{ma}/chay-thu.png` | Ảnh chụp khung soạn bài lần chạy thử gần nhất (404 nếu chưa có) |
| `GET/PUT/DELETE /prompt/{loai}?trang=<mã Page>` | Bản prompt RIÊNG của Page (rơi về mẫu chung khi chưa có; DELETE bỏ bản riêng). Không có `trang` là mẫu chung. `de_xuat_trang` chỉ có mẫu chung (400 nếu kèm `trang`). Kết quả thêm `pham_vi`, `trang_id`, `chung_tuy_chinh` |
| `GET /trang/{ma}/phien-chat`, `DELETE /trang/{ma}/phien-chat[?ai=claude\|chatgpt\|gemini]` | Nhóm cuộc trò chuyện riêng của Page: `{phien: [{ai, url, so_luot, tao_luc, dung_luc}]}`; DELETE bỏ cuộc đã nhớ (một AI hoặc tất cả) để lượt sau mở cuộc mới, không xoá cuộc trên trang AI. `PUT /trang/{ma}` nhận `phien_rieng` (bật / tắt); `GET /trang` trả thêm `phien_chat` |
| `GET /trang/{ma}/prompt-rieng` | `{loai: [...]}` các loại prompt Page đã có bản riêng |
| `POST /trang/{ma}/anh-mau` | Đặt ảnh mẫu nhân vật: thân yêu cầu là ảnh nguyên bản (JPG/PNG/WEBP, ≤ 8 MB, không multipart); trả Page (`anh_mau` = thời điểm đặt) |
| `GET /trang/{ma}/anh-mau`, `DELETE /trang/{ma}/anh-mau` | Xem (JPEG, 404 khi chưa có) / xoá ảnh mẫu |
| `POST /bai/{ma}/phu-de` | Vẽ lại phụ đề (`phu_de` của bài, đã sửa) lên bản gốc không chữ của ảnh đang chọn, tạo ảnh mới (chỉ ảnh do AutoReup vẽ phụ đề; 409 kèm hướng dẫn nếu ảnh do AI vẽ luôn phụ đề) |
| `GET /anh/{anh_id}`, `PUT /bai/{ma}/anh-chinh` `{anh_id}`, `DELETE /bai/{ma}/anh/{anh_id}`, `PUT /bai/{ma}/bo-qua-anh` `{bo}` | Phục vụ file ảnh (JPEG), chọn ảnh chính, xoá ảnh, bỏ/dùng lại ảnh cho bài |
| `GET /lan-chay`, `POST /lan-chay/{ma}/huy` | Nhật ký chạy; chỉ huỷ được việc đang `cho` |
| `GET/PUT/DELETE /prompt/{loai}` | Mẫu prompt (`ke_hoach`, `viet_bai`, `anh_bai`); `PUT` từ chối biến `{{...}}` lạ; `DELETE` đặt lại mặc định |
| `POST/PUT /trang` `{kieu_bai, nhan_vat, phu_de_do, phong_cach}` | Kiểu bài (`dai` mặc định | `ngan_hai`), mô tả nhân vật cố định, ai vẽ phụ đề (`ai` mặc định | `autoreup`). `PUT /bai/{ma}` nhận thêm `phu_de` (≤ 140 ký tự) và `canh_anh`; `GET /prompt/{loai}` nhận thêm `ke_hoach_hai`, `viet_bai_hai`, `anh_bai_hai` |
| `PUT /trang/{ma}` `{tu_dang?, tu_dang_khong_duyet?}` | Công tắc tự đăng của Page: `tu_dang` cần Page đã liên kết Facebook và đã chạy thử (409 nếu chưa); `tu_dang_khong_duyet` chỉ khi `tu_dang` bật |
| `PUT /cai-dat` `{tam_dung?, tu_nhap_facebook?}`, `POST /lich/quet` | Tạm dừng/tiếp tục lịch tự động; bật/tắt tự nhập Page Facebook mới; quét ngay một lần |
| `GET/PUT /chatgpt`, `POST /chatgpt/login`, `POST /chatgpt/login/cancel`, `POST /chatgpt/check` | Giống `/claude*` nhưng cho ChatGPT (AI dự phòng khi Claude hết lượt); `GET /tong-quan` có thêm `chatgpt` |
| `GET/PUT /claude`, `POST /claude/login`, `POST /claude/login/cancel`, `POST /claude/check` | Claude web: trạng thái, bật/tắt, đăng nhập một lần bằng cửa sổ riêng, kiểm tra nhanh (không gửi gì). Không có endpoint nào trả cookie hay token |
