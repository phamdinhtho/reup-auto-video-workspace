# MEMORY.md — AutoReup

Memory của project này lưu ở file này (không dùng `~/.claude/projects/.../memory`). Chỉ giữ quyết định đã chốt với người dùng, giới hạn đã đo, "đừng làm X" và bẫy. Chi tiết cách làm nằm ở `AGENTS.md`, `backend/CLAUDE.md`, `public/CLAUDE.md`, `docs/`. Ghi mục mới vào cuối nhóm phù hợp, giữ ngắn, nêu lý do và cách áp dụng. Bản dọn gọn ngày 2026-11-02 (bản đầy đủ nằm trong lịch sử git).

## Cách làm việc với người dùng

### Tự commit khi xong
Làm xong và đã tự kiểm tra một thay đổi thì tự `git commit`, không hỏi lại.
- **Why:** người dùng đã phải nhắc nhiều lần; hỏi lại tốn thêm một lượt.
- **How to apply:** `git add` đúng file liên quan, thông điệp tiếng Việt đúng phong cách repo, kèm Co-Authored-By theo phiên. Không tự `git push`. Không gộp thay đổi của việc khác chưa xong. Báo lại hash và tóm tắt.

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

## Tải video và Kho

### Bilibili 412
- Bilibili chấm điểm rủi ro theo tần suất yêu cầu ẩn danh; gọi dồn thì bị chặn vài chục phút, gọi tiếp khi đang bị chặn chỉ kéo dài thêm.
- Mọi API Bilibili đi qua `_bilibili_json` + `bilibili_cached` (cache, `buvid` dùng lại, nghỉ nhân đôi 10 phút → 2 giờ, dự phòng trình duyệt thật). **Đã đo:** giả vân tay TLS (`curl_cffi impersonate`) và thêm header kiểu Chrome đều bị 412 trong khi `urllib` thường qua; đừng thêm. Đừng mở trang kênh trong trình duyệt dự phòng (tự bắn hàng chục yêu cầu). Muốn bớt 412: cookie tài khoản phụ. Khi thử tay cách nhau ≥ 20 giây.
- Giao diện Kênh đã lưu dùng API ký wbi (`video_kenh_bilibili.py`, tự ký, không dùng hàm nội bộ yt-dlp vì repo tự nâng cấp nó), chạy không đăng nhập, đi hết kênh; `offset` là CON TRỎ (gửi lại `next_offset`). **Crawl/Lịch vẫn chỉ 30 video mới nhất** (`recArchivesByKeywords`), nên dòng "Đã quét hết (30 video)" ở kênh lớn là sai; nối crawl sang wbi chờ người dùng quyết (crawl tải thật, Bilibili nhạy với gọi dồn).
- `LibraryCheck.urls` tối đa 100, `libraryCheck` chia lô 100 (155 link từng trả 422 và mất nhãn "Trong kho").

### Tải Bilibili
- Ưu tiên 1080p trực tiếp (`LIBRARY_PREFER_1080` bật mặc định); snapwc (720p) chỉ là phương án cuối. Đừng thêm đường tự hạ chất lượng. Giới hạn độ phân giải tính theo CẠNH NGẮN.
- CDN ẩn danh rất chậm và hay cắt: đổi luồng khi một luồng bị cắt (`alternates` + `_download_with_fallback`, có thể là HEVC/AV1), đổi tên máy chủ sang mirror đại lục giữ nguyên chữ ký (`upos-sz-estgcos`, `mirrorcos`: 4–6 MB/s so với ~0,1 MB/s ở akamai; đã bỏ `mirrorali`; mirror hải ngoại chậm). Đo lại bằng cùng một luồng trước khi đổi danh sách mặc định. `LIBRARY_CONNECTIONS` tải song song mặc định tắt, KHÔNG bao giờ cho Bilibili.
- Video dài vài giờ: tải theo đoạn Range, nối tiếp khi bị cắt, giữ `.part` giữa các lượt thử; `DUB_MAX_CUES` = 6000 (báo lỗi rõ, không cắt im lặng). Khuyên cookie tài khoản phụ để CDN bớt ghìm tốc độ. Chưa lưu `.part` qua các lần chạy lại.
- snapwc.com: người dùng chấp nhận phụ thuộc dịch vụ ngoài; link bị gửi cho bên thứ ba; dịch vụ có lúc không trả kết quả nên luôn có đường lui. Link tải xuống dán tay (CDN Bilibili) chỉ qua allowlist chặt ở AGENTS.md; không lưu link đã ký vào chỉ mục hay memory.
- Lưu vào Kho bằng link: hộp xem trước + dán link tải xuống (Khám phá, Kênh đã lưu, Tải video, Tổng quan); lưu hàng loạt vẫn tự động.
- ffprobe/ffmpeg với URL CDN luôn thêm `_tuy_chon_dau_vao_ffmpeg(url)` (thiếu header → Bilibili/TikTok từ chối). `fit=loop` của Quy trình 2 mở nhiều `-i` cùng URL, chậm; nên tải clip về một lần nếu người dùng than.
- ffmpeg đọc luồng bị cắt vẫn thoát rc=0 nên chỉnh sửa/lồng tiếng có thể xử lý một đoạn ngắn mà báo xong; luồng thay thế phải cùng đuôi với luồng chính.
- Chưa kiểm chứng đổi luồng với YouTube/TikTok thật; chưa đổi luồng theo tốc độ chậm.

### YouTube
- Không đăng nhập và không PO token thì chỉ lấy được 360p và client mặc định bị 403. Đã cài PO token (`bgutil-ytdlp-pot-provider==2.0.2` + script Node cùng thẻ ở `D:\Tools\bgutil-pot`, `fetch_pot=always` BẮT BUỘC); script phải build lại cùng phiên bản khi đổi plugin. Đừng hứa 1080p khi chưa có PO token. Kho dùng cặp luồng hình + tiếng tách riêng (`uu_tien_hd`) vì file gộp chỉ tới 360p.
- googlevideo bóp băng thông theo yêu cầu: đoạn Range ≤ 10 MiB (`STREAM_CHUNK_YOUTUBE`), từ 16 MiB còn ~0,6 MiB/s.
- Video hội viên bị bỏ qua ở danh sách kênh, crawl và có thông báo khi dán link.
- Khi dò lại: `ydl.urlopen(Request(url, headers={**f["http_headers"], "Range": "bytes=0-1023"}))` theo từng `format_id`/`player_client`; không in URL/token.

### TikTok / Douyin
- Khám phá TikTok không làm được (`TikTokTagIE` hỏng, yt-dlp không có tìm kiếm từ khoá); đừng bật chỉ vì có cookie. Cookie chỉ giúp phân tích từng link.
- Khám phá Douyin qua dấu trang "Lấy từ Douyin" (trang tìm kiếm đòi captcha với Edge điều khiển bằng DevTools, đã đo). KHÔNG giải/né captcha, vá stealth, tự ký `a_bogus`, dùng proxy dân cư. Dữ liệu dán vào không tin cậy (link tự dựng từ mã số, ảnh chỉ https từ douyinpic/byteimg/douyinstatic, `textContent`). Douyin đổi giao diện thì sửa `douyinGrab`. Chưa làm trang người dùng `/user/<id>` cho Kênh đã lưu.

### Kho
- Dọn file gốc nhưng giữ hồ sơ (`archived`): xoá hẳn mục làm lần quét sau tải lại và đăng trùng. Muốn xử lý lại video đã dọn thì xoá mục rồi lưu lại từ link. Chỗ mới liệt kê "video có file" dựa vào `missing`.
- Dọn dẹp ở tab Hoàn thành (`kho.clean_completed`) KHÔNG hoàn tác: xoá thành phẩm và mọi dữ liệu, GIỮ link/khoá/tên/kênh/ảnh bìa gốc/`flow` (đặt `archived`). Đừng thêm đường xoá mục Hoàn thành làm mất link.
- `kho.toggle_completed` nhận cả video gốc có `flow` xong; dấu mất khi video làm lại. Tab Hoàn thành của Kho vẫn chỉ liệt kê THÀNH PHẨM.
- Tác vụ lồng tiếng hết hạn sau 7 ngày (`DUB_JOB_TTL`): nút "Xem kết quả ở Quy trình" của video cũ nhận toast hết hạn dù dấu `flow` còn; `title_vi` mục cũ không bù được.

## Quy trình chuẩn, lồng tiếng, phụ đề

### Pipeline
- `quy_trinh_chuan.STAGES` là nguồn duy nhất cho "video qua bước nào, bước nào phải làm lại"; thêm công đoạn = một dòng `Stage` + gọi `_mark`. Quy tắc xử lý (ngôn ngữ nguồn, bỏ tiếng gốc, ngôn ngữ đích, dịch tên/mô tả) sửa ở `_build_request`, KHÔNG thêm logic quyết định vào JS. Chạy tay và chạy theo lịch là MỘT đường (`gather_cues`, `process_now`).
- Công đoạn `failed` kéo các công đoạn sau thành STALE (`upstream_ok`): ảnh bìa không có chữ Trung là `skip`, không phải `failed`.
- Việc làm tay hiện ở danh sách bước qua `record_manual` (gửi Studio tay, chỉnh sửa tay).
- Nhớ kết quả trung gian theo khoá: bản dịch (`.tr.json`), lời gốc (`.cues.json`), từng dòng đã đọc (`.voice/lines/`), bản tiếng đã trộn, video đã dựng (`.voice/render/`, đổi cách dựng thì tăng `RENDER_VERSION`). Chạy lại video đã xong thì lấy tác vụ cũ (`reusable_job`); muốn ép làm lại: "Đặt lại"/"Chạy lại từ bước này". `lines/` chưa có giới hạn dung lượng.
- Quy trình 2 (`swap.js`) và khung lồng tiếng ở Tải video cố ý để riêng (chỉ ghép clip qua `/api/edit/*`); đừng đề xuất đưa vào pipeline chuẩn trừ khi người dùng muốn trạng thái công đoạn. Quy trình 2 có bước "Kiểm tra các link video" (kiểm HẾT rồi mới dừng).
- Không đề xuất `h264_qsv` (đã đo không nhanh hơn `libx264 veryfast`; nút thắt là giải mã HEVC trên CPU). Không đề xuất kỹ thuật né nhận diện bản quyền (lật hình, đổi pitch...).
- Chưa làm: tách giọng (`audio-separator`), A/B `sherpa-onnx` + SenseVoice cho tiếng Trung, vừa dịch vừa đọc, dùng giọng edge-tts cho video rất dài.
- Thành phẩm: `loudnorm` -16 LUFS, `-map_metadata -1`, ghi độ phân giải thật (nhãn "p" theo cạnh ngắn; không có bước nào hạ độ phân giải, 720p thường do nguồn hoặc bản xem thử 540p); QC thành phẩm trước khi báo xong; dòng TTS lỗi quá `TTS_MAX_FAIL` (10%) thì tác vụ lỗi.
- Tiếng gốc nhỏ phía sau giọng lồng bật mặc định ở giao diện (`origVol` 0,2); mặc định backend `orig_volume` = 0 không đổi.

### Nhận dạng giọng và giọng đọc
- whisper.cpp ở `D:\Tools\whisper` (`run-windows.bat` tự đặt `WHISPER_BIN`), mô hình `ggml-small`; chạy ~1 lần thời lượng trên máy này, whisper sai nhiều với bài hát. Mục Kho tách hình/tiếng thì nhận dạng từ file tiếng. Muốn nhanh: `TRANSCRIBE_API_KEY`.
- Giọng VieNeu (Python 3.12 riêng ở `D:\Tools\vieneu-spike`, không cài được vào `.venv` Python 3.14): người dùng chọn Trúc Ly (nữ chính), Adam bựa (nam mặc định), Thiện Minh; đừng mở hết 25 giọng. VieNeu lỗi thì báo lỗi, không tự đổi giọng. Nhóm tiến trình `VIENEU_WORKERS` mặc định 2 (tối đa 4; mỗi cái ~1 GB RAM, 4 chỉ nhanh hơn 2 khoảng 1,2 lần; không đề xuất quá 2 trừ khi RAM rộng).
- edge-tts: gặp 403/`WSServerHandshakeError` thì `pip install -U edge-tts` trước khi tìm nguyên nhân khác (Microsoft đổi yêu cầu mỗi vài tháng; `pip install -r` không tự nâng gói đã cài).
- Giọng khớp thời lượng: `rubberband` thay `atempo` (trần 1,8x), dòng cần tăng tốc > 1,3 lần được DeepSeek rút gọn (`DUB_FIT=0`, `DUB_STRETCH=atempo` để quay về cũ). Chưa nghe bằng tai.
- Nam/nữ: đo F0 (`nhan_dien_gioi_tinh.py`), ngưỡng 160 Hz ±8 chỉ đo trên giọng tổng hợp; từng dòng (giới ít < 25%: một dòng đo rõ cách ngưỡng ≥ 15 Hz, ≥ 30 khung). Chưa nghe kiểm trên người thật. Gợi ý DeepSeek trả giới tính lúc OCR CHƯA làm (DeepSeek chỉ thấy chữ, không nghe được).
- Font phụ đề cứng/watermark: Arial Black, Georgia, Trebuchet MS thiếu 92/146 ký tự tiếng Việt; GIỮ tên font trong danh sách (xoá thì cấu hình đã lưu bị 422), `font_path_cho_chu` tự thay font đủ chữ.

### Phụ đề cứng (OCR) và che phụ đề
- Hướng đã chốt: tự động hoàn toàn, KHÔNG bắt người duyệt (hàng nghìn dòng); đừng thêm bước dừng chờ người vào luồng mặc định, thêm kiểm tra tự động hoặc tuỳ chọn. Chỉ dừng khi người dùng tick "Dừng để duyệt".
- OCR chữ trên hình qua DeepSeek (`doc_chu.py`), không chạy OCR tại máy cho phụ đề (hoãn vì phần cứng i7 đời 2014 / i3). Luôn gắn nhãn trong dữ liệu gửi đi (số dải, chỉ số dòng) rồi nhận theo nhãn, đừng quay lại kiểu "đúng n phần tử theo vị trí" (DeepSeek đếm lệch mảng dài toàn chuỗi rỗng). Mỗi lần hỏi thử `READ_ATTEMPTS` = 3; đọc thiếu thì KHÔNG `save_cues`.
- DeepSeek nhận tối đa ảnh mỗi lượt: đã đo 45 ổn, 48 lỗi "Máy chủ bận"; chọn `IMAGES_MAX` = 32. Số đo dùng ảnh giả sạch, video thật nền nhiễu phải đo lại độ chính xác. Đừng đếm lỗi bằng class CSS `_183e647`; dấu hiệu đáng tin là chữ "Máy chủ bận", nút Gửi bị khoá, ô nhập còn chữ.
- Hiệu đính (`hieu_dinh.py`) chỉ SỬA LỖI NHẬN DẠNG, không viết lại (người dùng nhấn mạnh); chỉ cho lời từ OCR. OCR phủ < 5% thời lượng (video ≥ 60 giây) thì tự chuyển sang nghe.
- Dịch dài (> 30 dòng, `dich_dai.py`): lô kèm 8 dòng vừa dịch, rà lại (`TRANSLATE_POLISH=0` tắt), lô lỗi thì reset phiên và gửi lại, 2 lô lỗi liền thì rơi sang API key/Google. Chưa đo trên video dài thật (~100 lượt chat cho ~2000 dòng).
- Che phụ đề: mặc định làm mờ, vị trí mẫu Phía dưới, cao 8%, mép trên 67%. Tự dò vị trí bằng numpy (`vi_tri_chu.py`) và che theo từng lúc; tick "có phụ đề in trên hình" thì tự bật Che + In phụ đề mới. Khung `i` của `fps=1/bước` là hình ở giây `i + 0,5`. Chưa chạy trọn chuỗi (OCR → che → cắt → đọc giọng) trên video thật.
- Cắt đoạn kết Bilibili (`doan_ket.py`) có.

### Ảnh bìa
- Ảnh bìa Việt (`thumb_vi`) tạo qua OCR + Pillow hoặc Gemini web; khi Gemini bật mà lỗi thì BÁO LỖI, không tự đổi sang OCR. Quy tắc "có ảnh bìa Việt thì bộ đăng dùng" nằm ở server (`_dang_trinh_duyet`); ảnh phải chép sang thành phẩm (nén nếu > 1,9 MB vì YouTube chặn 2 MB). Gemini dịch ý, kèm logo Gemini nhỏ, mỗi lượt tốn một lần tạo ảnh của tài khoản.
- Thay chữ Trung bằng OCR: gộp hộp liền kề, mặt nạ chữ trắng không chạm viền rồi giãn đúng độ dày viền, ép nguồn `zh-CN` khi dịch, chỉ thay chữ lớn (> 4,5% ảnh), lưu bản mới cạnh ảnh gốc.
- Ảnh bìa mới của Quy trình 3: khung hình khác của video + tên in lên làm tại máy, tự tải lên YouTube khi đăng; `cover_ai` cho Gemini làm sạch khung hình (tên vẫn do máy in). Đã đặt thật qua `#file-loader` trong `ytcp-thumbnail-uploader` (đừng tin tên thẻ đoán, hãy dò thật). Không thấy ô thì ghi "Lưu ý" và VẪN ĐĂNG. Chưa thử Shorts/kênh chưa xác minh. Còn hai bản nháp thử "THU ANH BIA..." trên kênh AI Short Film để người dùng tự xoá.
- Khi Gemini hiện "Creating your image": chờ tới `GENERATE_TIMEOUT`, đừng coi là từ chối; nút "Kiểm tra kết quả" mở lại đúng cuộc trò chuyện (`pending`, 24 giờ).

## AI dịch và AI web

- Quy ước: Gemini web chỉ tạo ảnh bìa; mọi việc AI khác (dịch, rút gọn, OCR chữ ảnh, hiệu đính, viết lại tên/mô tả) qua DeepSeek web (`chat_web.py`). Việc AI mới đi qua `chat_web`, đừng thêm đường Gemini hay API key. Chuỗi dịch: DeepSeek web → API key → Google (Claude CLI đã bỏ 16/10/2026 theo yêu cầu; hỏi trước khi bỏ nốt API key). Thêm trình dịch thì thêm một dòng vào `rows` của `translator_chain` (có test khớp).
- Điều khiển TRÌNH DUYỆT THẬT qua DevTools, không giả UA hay che dấu hiệu tự động hoá để vượt chặn; cửa sổ đăng nhập mở như Edge thường (`_launch_plain`, vị trí `--window-position=60,40`), người dùng đóng khi xong. Cookie một mình không đủ cho DeepSeek (cần token/localStorage). Giao diện đổi thì chỉnh bộ chọn (`WEBCHAT_INPUT_SELECTOR`, `GEMINI_*`, `META_*`, `_IMAGES_STATE_SCRIPT`) hoặc `WEBCHAT_SHOW=1` để nhìn; đừng đoán. Cửa sổ DeepSeek dùng chung hồ sơ với server: khi thử riêng phải bảo đảm server rảnh và không có `msedge` giữ hồ sơ `deepseek-web`.
- Tái dùng cuộc trò chuyện: người dùng chọn tái dùng session cũ vì DeepSeek coi mở chat mới mỗi lượt là spam; ưu tiên này cao hơn rủi ro trộn ngữ cảnh. Chỉ `SessionUnusable` (hết hạn mức/quá dài/bận/cuộc đã bị xoá) mới xoá `last_session_url` và mở cuộc mới; **đừng thêm đường nào mở cuộc mới ngoài đó**. Mọi lời dặn phải tự đủ bối cảnh (video context ≤ 700 ký tự gửi kèm mỗi lượt dịch). Mỗi lượt gắn mã `(ref-xxxxxxxxxx)` và chỉ đếm khối trả lời SAU tin chứa mã (DeepSeek chỉ vẽ vài khối gần nhất). Nếu dịch chậm dần/lẫn ngữ cảnh: đề xuất (hỏi trước) đổi cuộc sau N lượt lớn hoặc khoá cuộc theo video + ngôn ngữ.
- Dọn chat cũ (chừa 2, 08:00 sáng khi app mở, nút ở `ai.html`): không xoá được hoặc không thấy đoạn nào phải là LỖI chứ không `ok: true`. Gemini/Meta dọn bằng giao diện (rê chuột, chuỗi sự kiện chuột đầy đủ vì menu Radix cần `pointerdown`); DeepSeek bằng API (`fetch_page`, `delete`), lệnh xoá của DeepSeek chưa chạy với chat thật. Chạm cả Gemini/Meta dù tắt (chưa sửa).
- Meta AI nghe video (`metaweb.ask_video`) đã nối vào tab Quy trình (~30 giây cho 86 giây video, lời có thể khác giữa các lần nên luôn cho người duyệt); chưa có trong quy trình theo lịch.
- AI dịch: `ai.html` quản lý nhiều key, model lấy động qua `/models` (liệt kê được ≠ gọi được; key Gemini của người dùng bị Google từ chối 403/404/429). Lỗi "chọn từ danh sách mà vẫn lỗi" → bấm Kiểm tra kết nối và đọc lý do; đừng đổi `AI_PROVIDERS` model gợi ý mà không thử bằng key thật.
- Google Translate dự phòng: đừng gọi bằng yt-dlp (429), dùng `urllib`. "Dịch không đổi chữ" → kiểm `POST /api/translate` có `error: true` trước.
- Luôn xem `result.translate`/"Dịch bằng: …" để biết trình dịch nào thật sự dùng.

## Trình duyệt dùng chung (02/11/2026)

- Người dùng không muốn mỗi tính năng mở/đóng một trình duyệt riêng; muốn khi chạy project thì MỞ LUÔN MỘT trình duyệt, giữ, và xử lý trên đó. Đã chốt khi hỏi: một trình duyệt một hồ sơ (không gộp theo tài khoản), không dùng Gemini, và nhắn thêm: "giữ lại YouTube cookie", "tôi sẽ đăng nhập lại các tài khoản web khác nếu cần". => hồ sơ chung CHÍNH LÀ hồ sơ `dang-youtube` cũ đổi tên thành `data/login/chung/` (giữ phiên Google/YouTube, đã kiểm: vào thẳng YouTube Studio và thấy kênh); Facebook, TikTok, DeepSeek phải đăng nhập lại (cookie không chép giữa hồ sơ được vì mã hoá gắn với từng hồ sơ). Thiết kế ở AGENTS.md (mục "Trình duyệt dùng chung").
- **Hiện cho người dùng thao tác (02/11/2026, "một trình duyệt tôi có thể thao tác"):** `data/trinh_duyet.json` có `"hien": true` => cửa sổ chính hiện (trang bắt đầu Edge), cửa sổ tính năng vốn ẩn cũng hiện nhưng ở nền. Chưa làm chế độ "mỗi tính năng một TAB trong một cửa sổ": tab nền bị đánh dấu `visibilityState = hidden` nên trang như DeepSeek/TikTok/Facebook có thể không chạy đúng, và người dùng bấm chuột sẽ tranh focus với tự động hoá; cửa sổ riêng an toàn hơn. Nếu người dùng muốn gom thành tab thì phải đo từng trang trước.
- **"Mỗi tab một tên miền" KHÔNG đúng (đã nói rõ với người dùng 02/11/2026):** mỗi tính năng là một CỬA SỔ riêng (không phải tab); cửa sổ ĐĂNG BÀI (YouTube/Facebook/TikTok) được GIỮ LẠI và dùng lại giữa các việc (người dùng: "giữ luôn tab, không đóng vì video dài upload lâu"), DeepSeek đóng sau ~2 phút rảnh. Đã kiểm "bật dự án → 2 tính năng làm việc → tắt dự án" bằng `lifespan` thật + Edge thật (dữ liệu cách ly): trình duyệt tự mở lúc bật, giữ, đóng lúc tắt. Bẫy: bản đầu để lại cửa sổ `about:blank` trống mỗi lần dùng (đã sửa).
- **Giữ tab + upload dài (02/11/2026):** người dùng chọn cả hai: video dài đừng tự kill khi upload lâu, và mỗi nền tảng một cửa sổ giữ mãi. Đã làm (chi tiết AGENTS.md): `_GiaHan` gia hạn hạn chờ khi chữ ký tiến độ của trang còn đổi (đứng yên >10 phút hoặc >24 giờ mới coi là kẹt), `_canh_het_gio` gia hạn đồng hồ canh theo, `_CuaSoGiu` giữ/dùng lại cửa sổ. Đã chạy thử THẬT hai đợt liên tiếp tới 4 nơi đăng (YouTube AI Short Film, Facebook cá nhân + Page, TikTok): 8/8 dừng đúng trước nút Đăng, đợt 2 dùng lại đúng cửa sổ của đợt 1, lớp chặn nút Đăng chặn 0 lần. **Bản nháp còn lại trên kênh YouTube AI Short Film: 3 bản cùng tên (video Charmander hâm nóng cơm hộp), người dùng tự xoá ở YouTube Studio.** **Chưa đo:** upload nhiều giờ thật (chữ ký tiến độ của từng nền tảng khi upload GB). Nếu một nền tảng không hiện tiến độ trong DOM thì nó vẫn chịu hạn danh nghĩa 1 giờ: lúc đó cân nhắc nâng `TAI_LEN_TOI_DA`.
- **Tab hay cửa sổ? ĐÃ ĐO (02/11/2026, người dùng hỏi "một cửa sổ mở nhiều tab được mà?"):** điều khiển bằng DevTools KHÔNG phụ thuộc cửa sổ hay tab. Tab NỀN (tab khác đang hiện): chuột thật, gõ chữ, đặt tệp upload, chụp màn hình đều được, hẹn giờ đủ nhịp nhờ các cờ không giảm tốc; chỉ khác `visibilityState = hidden`, `hasFocus = false` và requestAnimationFrame dừng (0 khung/giây). MỘT lệnh `Emulation.setFocusEmulationEnabled` cho từng tab sửa hết: visible, hasFocus, 60 khung/giây, giữ nguyên khi người dùng đổi tab qua lại. => nhận định cũ "tab nền chạy sai" trong mục "hiện cho người dùng thao tác" là QUÁ THẬN TRỌNG, đừng dùng làm lý do. Lý do còn lại để giữ cửa sổ riêng: đã chạy thật 8/8 trên 3 nền tảng, nhiều việc chạy song song (DeepSeek dịch trong lúc đăng bài) không tranh tiêu điểm, và RỦI RO CHƯA ĐO: Edge có thể cho tab nền "ngủ"/loại bỏ sau một thời gian, nguy hiểm với upload nhiều giờ (tab là tab đang hiện của cửa sổ riêng thì gần như tránh được). Nếu người dùng muốn gom thành tab: làm thành tuỳ chọn `"tab": true`, bật `setFocusEmulationEnabled` mỗi tab, chạy thử Facebook + TikTok (không để lại bản nháp), và cần một lần thử upload kéo dài vài giờ để kiểm tra tab ngủ.
- **Why một hồ sơ:** Edge chỉ cho một tiến trình trên mỗi hồ sơ, nên "dùng chung trình duyệt" bắt buộc là "dùng chung hồ sơ". Hệ quả đã nói rõ với người dùng: mỗi trang web một tài khoản; đăng nhập thường phải đóng cả trình duyệt chung; một cửa sổ kẹt không được kéo sập cả trình duyệt (vì thế đóng cửa sổ chứ không giết tiến trình).
- **How to apply:** các hồ sơ cũ (`dang-facebook`, `dang-tiktok`, `deepseek-web`, `douyin`, `bilibili`, `tiktok`, ~3 GB) còn nằm trong `data/login/`, không dùng nữa, người dùng tự xoá khi chắc chắn. Muốn tắt: xoá `data/trinh_duyet.json` (nhưng khi đó hồ sơ `dang-youtube` không còn: đổi tên `chung` về `dang-youtube`). Đăng nhập lấy cookie cho yt-dlp (Bilibili/Douyin/TikTok) CHƯA chuyển sang trình duyệt chung vì `dang_nhap_nen_tang` gọi `Storage.clearCookies` + đọc mọi cookie; muốn chuyển phải sửa nó dùng xoá cookie theo tên miền. **Bẫy đo được:** cửa sổ đăng nhập thường mở khoảng 2,6 giây; mở cửa sổ thứ hai trong trình duyệt đang chạy chỉ ~0,3 giây; `Target.createTarget` nhận `left/top/width/height` nên đặt cửa sổ ngoài màn hình (-32000) được; `Browser.close` KHÔNG được chuyển tới trình duyệt chung.

## Loại bỏ video khỏi Kho (02/11/2026)

- Người dùng muốn một video bất kỳ trong Kho mà họ không muốn xử lý thì chuyển vào mục "Loại bỏ" (bỏ qua xử lý) để quy trình theo lịch KHÔNG lưu lại video đó vào Kho. Đã làm theo mô hình `archived` sẵn có (xoá file nặng, giữ hồ sơ để `find_by_key` thấy) thêm cờ `excluded`; chi tiết ở AGENTS.md.
- **Quyết định tôi tự chọn (người dùng chưa xác nhận):** Loại bỏ XOÁ file video (lấy lại dung lượng, giống "Dọn dẹp Hoàn thành") chứ không chỉ đánh dấu; "Khôi phục" chỉ xoá hồ sơ giữ chỗ nên video phải tải lại từ link. Nếu người dùng muốn giữ file khi loại bỏ thì đổi `exclude_items` thành không gọi `_unlink_all` và để `restore_excluded` chỉ bỏ cờ.
- **Bẫy khi kiểm giao diện:** lúc khởi động app tự xoá dấu `running` mồ côi (`reconcile_library_flow`), nên Kho giả có `flow: running` mà không có tác vụ thật sẽ mất dấu đó; muốn kiểm nhánh "đang chạy" thì đặt `lib.items[..].flow` ngay trong trang rồi `lib.sig = ''; renderLibrary()`.

## Lời gốc bằng Meta AI: video lớn gửi bản nhẹ (02/11/2026)

- Quy trình lịch "Ăn gì hôm nay" lỗi "File video lớn hơn 400 MB, hãy chia nhỏ hoặc dùng nhận dạng giọng nói tại máy" ở video Bilibili 1080x1920 dài 21 phút (hình 706 MB + tiếng 31 MB lưu riêng): `phu_de_meta._prepare` ghép bằng `-c copy` nên file vẫn ~740 MB. KHÔNG phải lỗi của whisper hay của trình duyệt chung: whisper.cpp đã TẮT HOÀN TOÀN từ 17/10/2026 theo lựa chọn của người dùng (`WHISPER_ENABLED=1` mới bật), lời gốc lấy bằng AI (phụ đề có sẵn → đọc chữ trên hình → Meta AI nghe video).
- **Đã sửa:** file gửi lớn hơn `NGUONG_BAN_NHE_MB` = 60 thì gửi BẢN NHẸ (`_tao_ban_nhe`): Meta AI chỉ cần giọng nói. Cách 1 chỉ giải mã khung hình then chốt (`-skip_frame nokey`) rồi 240p + tiếng AAC 48k mono; cách 1 có thể ra KHÔNG có luồng hình khi video ít khung then chốt (đã gặp với video mẫu 6 giây) nên kiểm lại bằng `_do_file` rồi tự chuyển sang cách 2 (hình đen nhỏ + tiếng gốc, cắt bằng `-t`, KHÔNG dùng `-shortest` vì ffmpeg bản mới còn đệm 10 giây làm bản nhẹ dài gấp đôi). Đo trên video thật: 12,4 MB, 21 giây, đủ 1297 giây thoại. Chưa biết Meta AI có nghe trọn 21 phút không (ghi chú cũ: chưa thử lớn hơn 28 MB).
- **Bẫy sau khi gộp hồ sơ trình duyệt:** `data/metaweb.json` vẫn ghi `logged_in_at` nhưng phiên Meta AI nằm ở hồ sơ cũ `meta-web`, hồ sơ chung `chung` KHÔNG có => người dùng phải đăng nhập lại Meta AI (trang AI dịch) trước khi quy trình lấy lời gốc chạy được; lỗi báo sau bước tạo bản nhẹ. Quy trình tự thử tối đa 3 lần cho mỗi video (`flow.attempts`).

## Đồng bộ Firebase (02/11/2026)

- Người dùng muốn dùng Firebase Realtime Database (dự án `phong-khap`, vùng asia-southeast1) làm "database" của AutoReup. Đã chốt khi hỏi: chỉ DỮ LIỆU NHẸ (kênh đã lưu, quy trình, lịch, nơi đăng, cấu hình Studio, chỉ mục Kho — không video, không cookie/khoá API/phiên AI web), backend Python ghi/đọc qua REST VÀ trình duyệt nghe thời gian thực, rules để MỞ (`.read/.write: true`) vì "app chỉ chạy local". Thiết kế và ràng buộc ở AGENTS.md (mục "Đồng bộ Firebase").
- **Hai chế độ:** BẢN SAO (file cục bộ là nguồn chính, Firebase là bản sao) rồi người dùng đổi ý cùng ngày: "Firebase làm DB luôn (không lưu ở máy nữa), máy chỉ lưu data nặng" => chế độ CHÍNH (`"primary": true`). Khi hỏi họ chọn: KHÔNG có file local nào cho 6 store (mất mạng thì báo lỗi), chỉ 6 file đó (cookie/khoá API/phiên AI web vẫn ở máy), tự sao lưu mỗi ngày, rules vẫn MỞ. Dữ liệu lưu dạng chuỗi JSON nguyên văn vì Firebase làm rơi mảng rỗng/null.
- **Bẫy đã gặp khi làm chế độ chính:** (1) mất mạng lúc khởi động làm cả app không mở được (`doi_ten_nhom_thanh_pham` đọc chỉ mục Kho => 503 trong `lifespan`); đã sửa bằng thử lại nền. Mọi chỗ mới đọc store lúc khởi động phải chịu được `HTTPException` 503. (2) Test đầu-cuối "giết đột ngột" trên Windows: `venv\Scripts\python.exe` chỉ là vỏ, `Popen.kill()` không giết tiến trình con nên lần "mở lại" thực ra nói chuyện với tiến trình cũ (test giả đạt). Phải `taskkill /F /T /PID` và kiểm cổng đã giải phóng.
- **Đã BẬT chế độ BẢN SAO trên máy này (02/11/2026, người dùng bảo "bật đồng bộ cho dữ liệu thật"), sau đó chuyển sang CHÍNH (xem mục "Hai chế độ" và dòng "Đã chuyển sang CHÍNH" bên dưới):** `data/firebase.json` (gốc `autoreup`), lần đẩy đầu 5 nút (`profiles`, `workflows`, `schedule`, `dich_dang`, `kho_chi_muc` ~348 KB; `studio` chưa có file), kiểm lại từ phía Firebase: JSON hợp lệ, 0 từ khoá nhạy cảm. Tắt bằng `FIREBASE_SYNC=0` hoặc xoá `data/firebase.json`; muốn xoá dữ liệu trên mạng thì xoá nhánh `autoreup` ở Firebase Console.
- **Đã chuyển sang CHÍNH trên máy này (02/11/2026):** `data/firebase.json` có `"primary": true`; 5 file cũ (`profiles`, `workflows`, `schedule`, `dich_dang`, `library/index.json`) đã chuyển sang `data/backup/truoc-firebase/` (đã so: đúng bằng bản trên Firebase), 4 kênh và 153 mục Kho đọc đủ từ Firebase, sao lưu đầu tiên `data/backup/firebase-20261102.json`. Quay về chế độ bản sao: bỏ `"primary"` rồi chép lại các file trong `truoc-firebase/` (bỏ đuôi ngày giờ) về chỗ cũ trong khi app tắt.
- **How to apply:** mặc định TẮT ở máy chưa có `data/firebase.json` (máy mới bật thì hỏi người dùng trước vì lần đầu đẩy cả chỉ mục Kho lên database mở). Đừng đồng bộ thêm file nếu chưa kiểm không có bí mật. Rules mở nghĩa là ai có `databaseURL` đều đọc/ghi/xoá được: đã nói rõ, người dùng chấp nhận; nếu họ đổi ý thì chuyển `auth != null` (trình duyệt đã có sẵn đăng nhập ẩn danh trong `firebase.js`, nhưng backend REST khi đó cần token).
- **Chưa làm (đề xuất):** áp dụng thay đổi từ máy khác khi đang chạy bằng luồng SSE của REST (chỉ cho cấu hình ít đổi; KHÔNG áp cho chỉ mục Kho vì `flow` thay đổi liên tục khi đang xử lý). Hiện chỉ chép về lúc khởi động; chip `#top-fb` báo "máy khác vừa đổi".
- **Đã kiểm thật (02/11/2026):** 21 test với Firebase giả (`tests/test_dong_bo_firebase.py`) và đầu-cuối trên Firebase thật ở nhánh tạm (xoá sau): ghi qua API lên Firebase, Edge thật nhận thay đổi thời gian thực, xoá file cục bộ rồi khởi động lại thì kéo về đúng. Bẫy khi test: `http.server.shutdown()` không đóng socket nên luồng ghi toàn cục của test sau bị treo 10 giây (phải `server_close()`); máy chủ giả phải đọc hết body trước khi trả lỗi.

## Đăng bài và Studio

- Gửi Studio: ClipNest làm nhạc trưởng (lịch, thử lại, chống trùng), Studio duyệt và đăng; luật page tự quay chặn clip reup nên Studio có `che_do: "reup"`. Chưa có: caption tự động, khung giờ đăng.
- Đăng bằng trình duyệt thật (`dang_trinh_duyet.py`, YouTube/Facebook/TikTok): đăng công khai khó thu hồi. Chỉ đăng thật khi người dùng cho phép ĐÚNG video và nơi đăng; thử bằng `chay_thu` (YouTube để lại 1 bản nháp, xoá ở Studio); không nhập mật khẩu thay người dùng.
- **Điểm không quay lại:** `publish.dang_do[nền tảng].da_bam` ghi ngay sau khi bấm nút Đăng cuối (bộ đăng mới phải gọi `buoc(f"{BUOC_DA_BAM}, ...")` đúng sau đó, không sớm hơn). Có `da_bam` thì TUYỆT ĐỐI không tự đăng lại (bộ đăng có lúc báo lỗi dù bài đã lên); khi nghi đã lên thì kiểm trên nền tảng rồi dùng `POST /api/library/{id}/dang/da-dang`, đừng `force`. Chưa bấm Đăng thì tự thử lại tối đa `THU_LAI_TOI_DA` (`loi_an_toan`). Thành phẩm đăng dở trước thay đổi này không có `dang_do` nên chờ người dùng xử lý tay.
- Nhãn "nội dung do AI tạo" (`nhan_ai`, mặc định tắt): không bật được nhãn thì KHÔNG đăng; Facebook Page (Business Suite) không có công tắc nên chỉ ghi "Lưu ý". Hashtag AI gợi ý tự nối vào mô tả.
- Nhiều kênh YouTube cùng tài khoản: hồ sơ chỉ giữ một kênh hoạt động, bộ đăng tự chuyển kênh qua `channel_switcher` (~8,5 giây). Facebook cá nhân (`reels/create`) khác Business Suite: ô mô tả dò theo aria-label/placeholder. `ConnectionClosedError` = người dùng đóng cửa sổ Edge giữa chừng (có thông báo tiếng Việt), `da_bam: false` thì an toàn bấm "Đăng lại".
- Bộ đăng chỉ MỘT luồng: việc kẹt chặn cả hàng đợi (đã có đồng hồ canh, giới hạn vòng Tiếp, nút Dừng/Huỷ, `thuc_day`, dọn Edge mồ côi trên Windows).
- Khi dò giao diện nền tảng bằng script: dùng `_CuaSo` của `dang_trinh_duyet` (`PYTHONPATH` trỏ vào project), nhớ đóng cửa sổ (hồ sơ bị khoá), không chạy khi có việc đăng đang chạy.
- "Xong" của quy trình theo lịch chỉ là Hoàn thành; mỗi lần chạy LÀM NỐT trước (đăng thành phẩm đã có, KHÔNG dựng lại) rồi mới lấy video mới, chung giới hạn `limit`; bỏ qua video có lần đăng trước lỗi hoặc đang xếp hàng đăng (tránh đăng trùng công khai hàng loạt). Muốn một video tồn không bị đăng nữa: "Đánh dấu hoàn thành" ở Kho.
- TikTok flop (tài khoản mới): video dài, 2 giây đầu yếu, phụ đề cắt chữ, hashtag lệch, cảnh AI không khai báo. Chưa làm (người dùng chưa chọn): video 15–45 giây có mở đầu mạnh, sửa phụ đề bị cắt, hashtag khớp nội dung, tạm dừng đăng 1–2 ngày. Không đề xuất kỹ thuật né kiểm tra nội dung của TikTok.
- Quy trình 3 "Reup nguyên bản" (`mode: "original"`, crawl kênh YouTube + đăng trực tiếp, có `rewrite_meta`) là một quy trình theo lịch do giao diện tạo, không có API riêng. "Bước chọn quy trình" ở Lịch (hộp thoại chọn loại rồi đặt tên) là SUY ĐOÁN yêu cầu của người dùng; sửa lại nếu họ muốn khác. Chưa chạy thật trọn chuỗi quy trình 3 (kênh YouTube → đăng công khai), `rewrite_meta` với DeepSeek thật.
- Trang Kiểm tra tính năng (`health.html`, `kiem_tra_tinh_nang.py`): chỉ ĐỌC và thử nhẹ, thêm tính năng mới = thêm một hàm `@_dang_ky`; Bilibili đang 412 thì tự bỏ qua; `luong_nen` chỉ đúng khi chạy trong server thật.
- Chưa xem giao diện đăng bằng mắt trên trình duyệt người dùng. Claude in Chrome chỉ hiện "Browser 1/2": xem MEMORY.md ở gốc workspace, hỏi người dùng chọn.
