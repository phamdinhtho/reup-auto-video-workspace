# CLAUDE.md

ClipNest: tool tải video YouTube / TikTok / Facebook / Douyin / Bilibili (Kuaishou: đã whitelist và có chip "sắp có", chưa phân tích được vì yt-dlp không có extractor). Người dùng dán URL, backend phân tích bằng yt-dlp, trình duyệt tải thẳng từ CDN. Giới thiệu xem [README.md](README.md); cài đặt, tính năng và API chi tiết ở [docs/](docs/).

## Kiến trúc

- `backend/`: toàn bộ backend FastAPI, chia `routes/` (route mỏng), `services/` (logic), `schemas.py`, `config.py`. Chi tiết và quy ước xem [backend/CLAUDE.md](backend/CLAUDE.md).
- `public/`: mỗi tab là một trang HTML riêng (`index.html` = Tổng quan, `flow.html` = Quy trình, `download.html`, `discover.html`, `saved.html`, `edit.html`, `library.html` = Kho, `schedule.html` = Lịch); JS thuần chia module trong `public/js/{templates,shared,features,pages}`, CSS ở `public/css/styles.css`, biểu tượng ở `public/img/icons.svg`. Không build, không framework. Chi tiết xem [public/CLAUDE.md](public/CLAUDE.md).
- Chỉ chạy local trên máy cá nhân của một người dùng (`./run-mac.sh`), không deploy lên serverless/Vercel. `backend/main.py` là app API, `backend/dev.py` thêm phục vụ `public/`.

## Ràng buộc quan trọng

- **Tải qua server (mặc định bật)**: `GET /api/download?t=<mã>&name=<tên>` phát lại file từ CDN với `Content-Disposition: attachment` để ép tải về và đặt đúng tên. Mã đăng ký bằng `_register_download` từ URL do kết quả phân tích sinh ra (hết hạn sau 30 phút, tối đa 500 mã trong bộ nhớ); tuyệt đối không nhận URL tuỳ ý (tránh biến server thành proxy mở/SSRF). Tắt bằng `PROXY_DOWNLOAD=0`. Trường `proxy_url` trong `/api/analyze` (và `split.*.proxy_url`, `audio_tracks[].proxy_url`) là `null` khi tắt; frontend khi đó rơi về link CDN mở tab mới. CDN TikTok từ chối (403) nếu thiếu cookie của phiên phân tích, nên `analyze_video` trả thêm `_dl` (`{url: {User-Agent, Referer, Cookie}}`, nội bộ, `/api/analyze` luôn `pop` trước khi trả) và `_register_download(url, ext, headers)` lưu kèm; `/api/download`, ffmpeg (`_ffmpeg_in` qua `headers_for_url`) và Kho dùng lại header này. Không bao giờ để `_dl`/Cookie lọt vào response.
- **Kho (`/api/library`, chỉ chạy local)**: ghi file thật vào `data/library/` (`LIBRARY_DIR`, tắt bằng `LIBRARY=0`), chỉ mục `index.json`. Nguồn duy nhất là link trang video của nền tảng được hỗ trợ: server tự `detect_platform` + `analyze_or_raise` rồi tải `direct_url` (không nhận URL CDN, đường dẫn hay mã tải từ trình duyệt); file xếp `<Nền tảng>/<Kênh>/<tiêu đề>.mp4`; tên thư mục/file do server tự dựng từ dữ liệu phân tích qua `_safe_name` (bỏ `/`, ký tự cấm, emoji), không dùng tên do client gửi làm đường dẫn, và mọi đường dẫn đọc từ `index.json` phải qua `_inside` (nằm trong thư mục kho). Video chỉ có luồng hình và tiếng tách riêng (Bilibili, YouTube chất lượng cao) được lưu thành **hai file** `<tiêu đề> (hình).mp4` + `<tiêu đề> (tiếng).m4a`, không ghép (chỉ mục có `audio_rel`/`audio_ext`; tải bằng `?track=audio`); bước xử lý sau này tự ghép. Dán nhiều link (`POST /api/library/batch`, tối đa `BATCH_MAX` = 50): mỗi link đi qua `_check_link` (whitelist) rồi lưu lần lượt trong một luồng nền, nghỉ `CRAWL_PAUSE` giữa các video, link đã có hoặc đang lưu thì bỏ qua. Chống trùng theo `video_key` (server tính). Crawl cả kênh (`POST /api/library/crawl`): chỉ nhận `profile_id` của kênh đã lưu (qua `PROFILE_LIST_UNSUPPORTED` và kiểm tra `detect_platform` giống `/api/profiles/{id}/videos`), tối đa `CRAWL_MAX` video, lưu tuần tự từng video trong một luồng nền, bỏ qua video đã có, nghỉ `CRAWL_PAUSE` giữa các video và dừng sau `CRAWL_STOP_AFTER` lỗi liên tiếp; không chạy song song nhiều video của cùng một kênh để tránh bị nền tảng chặn. Trường `crawled_to` và `crawl_complete` của profile là mốc "đã quét đến video thứ mấy" cho nút Lấy thêm (không dùng chung với `last_checked_at`/`seen_ids` của luồng theo dõi video mới). Mục dọn dữ liệu "File ClipNest đã tạo" (tab Kho, `/api/data/*`) không được đụng tới kho video.
- **Lịch (`/api/schedule`, chỉ chạy local)**: `services/schedule.py` chạy một "routine" lần lượt từng kênh đã bật bằng `lib.start_crawl` (không có đường tắt nào khác để tải); cấu hình ở `data/schedule.json` (`SCHEDULE_FILE`). Bộ định giờ là luồng nền khởi động trong `lifespan` của `backend/main.py` (`start_scheduler`), chỉ tự chạy khi server đang mở và một lần chạy tại một thời điểm. Chỉ nhận mã kênh đã lưu, không nhận URL.
- Chỉ chọn format **gộp sẵn video+audio** (`b[height<=1080]...`). Không dùng dấu `+` trong format string vì không có ffmpeg.
- Trần độ phân giải là `MAX_HEIGHT_LIMIT = 1080`.
- **Whitelist domain bắt buộc** qua `detect_platform` (chống SSRF). Mọi endpoint nhận URL đều phải gọi nó trước khi cho yt-dlp truy cập. Không nới lỏng bằng `in`/regex lỏng; so khớp `host == d or host.endswith("." + d)` và chỉ cho http/https.
- `cachedir: False` cho yt-dlp (không để yt-dlp ghi cache ra đĩa).
- **Cookie (được phép, tuỳ chọn)**: `cookie_opts(platform)` đọc biến môi trường `COOKIES_<NỀN TẢNG>` (nội dung cookies.txt dạng Netscape), hoặc file `cookies/<nền tảng>.txt`, hoặc `COOKIES_FROM_BROWSER` (chỉ chạy máy cá nhân). Cookie chỉ dùng phía server: không trả về trình duyệt, không ghi log, không đưa vào thông báo lỗi, không commit (`cookies/` đã nằm trong `.gitignore`). Mọi lệnh gọi yt-dlp tới nền tảng cần đăng nhập phải đi qua `cookie_opts`.
- `requirements.txt` **không ghim phiên bản** yt-dlp để deploy lại là có bản mới (nền tảng hay đổi cấu trúc).
- Format `m3u8`/`dash` bị loại (`direct_url = None`) vì không tải trực tiếp được.

## Hợp đồng API (frontend phụ thuộc)

Response `/api/analyze`: `platform, title, thumbnail, duration, max_height, download_height, capped, ext, direct_url`. Lỗi trả `{"detail": "..."}` với 400 (link không hỗ trợ) hoặc 422 (phân tích thất bại / không có mp4 gộp sẵn). Đổi tên trường phải sửa cả `render()` trong `public/js/pages/download.js`.

Response `/api/discover`: `region, platform, query, items[{id,title,thumbnail,duration,view_count,channel,url}]`; frontend phụ thuộc qua `renderDiscover()`. Chỉ YouTube (vn) và Bilibili (cn) hoạt động; TikTok/Douyin trả 501 có chủ đích (xem docs/api.md). Bilibili khám phá được nhưng không phân tích/tải được (chỉ có luồng DASH tách riêng, API chi tiết trả 412). URL tìm kiếm do server tự dựng với domain cố định, không nhận URL từ người dùng, nên không cần `detect_platform` ở endpoint này. Dịch: `POST /api/translate` (`translate_texts`) dùng Google Translate mặc định, hoặc AI tương thích OpenAI nếu có `TRANSLATE_API_KEY` + `TRANSLATE_MODEL`; khoá chỉ ở server, văn bản cần dịch là dữ liệu không tin cậy, luôn gán bằng `textContent`. Cookie không giúp lấy danh sách Douyin/TikTok (thiếu extractor tìm kiếm), chỉ giúp phân tích từng link.

Profile (kênh đã lưu): `GET/POST /api/profiles`, `DELETE /api/profiles/{id}`, `GET /api/profiles/{id}/videos`. Lưu ở file JSON cục bộ `data/profiles.json` (`PROFILES_FILE`), không commit. Link luôn qua `normalize_profile_url` (whitelist + đúng dạng link kênh) cả khi lưu lẫn khi dùng. `last_checked_at` và `seen_ids` là trường dành sẵn cho luồng theo dõi video mới; khi làm luồng đó hãy dùng lại `list_profile_videos` và các trường này. Danh sách video của kênh chạy cho YouTube, TikTok và Bilibili (Bilibili qua `recArchivesByKeywords` + `buvid` ẩn danh, không dùng `space/arc/search` vì bị 412; chỉ lấy được 30 video mới nhất vì `pn` và `ps` > 30 bị 412, gọi dồn dập sẽ bị tạm chặn vài chục phút). Bilibili xem được danh sách và lưu được vào kho (xem mục Kho: hai file hình/tiếng riêng); trong Lịch kênh Bilibili mặc định tắt như YouTube.

Chỉnh sửa video (`/api/edit/*`): ffmpeg chạy trên máy cá nhân, tắt bằng `EDITOR=0` (hoặc khi chưa cài ffmpeg). Nguồn chỉ là mã tải đã đăng ký (`_download_tokens`) hoặc file do chính người dùng tải lên (`data/edit/uploads`); không bao giờ nhận URL hay đường dẫn tuỳ ý, lệnh ffmpeg dựng bằng danh sách đối số (không qua shell), nội dung phụ đề chỉ đi vào file `.srt`. Đốt phụ đề cần bộ lọc `subtitles` (libass), kiểm tra bằng `_ffmpeg_filters()`.

Lồng tiếng và nhận dạng giọng nói (`/api/dub/*`, `/api/stt/*`): cùng điều kiện chạy local như chỉnh sửa; giọng đọc là `edge-tts` (chỉ trong `requirements-local.txt`, import lười), nhận dạng giọng bằng whisper.cpp tại máy hoặc API kiểu OpenAI (`TRANSCRIBE_API_KEY`). Nguồn chỉ là mã tải đã đăng ký hoặc file tải lên, không nhận URL tuỳ ý. Tiến độ/huỷ dùng chung `/api/edit/jobs/{id}`. Tab Quy trình có 2 quy trình. Quy trình 2 (phần `sw`): `/api/analyze` từng link → `/api/edit/jobs` (mp3 tách tiếng) và `POST /api/edit/compose` (`_build_compose`: ghép clip bỏ tiếng + âm thanh mới, `fit` audio/loop/video) → tự mở chỉnh sửa nhúng qua `POST /api/edit/jobs/{id}/as-source` (`_upload_from_file` dùng chung với dub). Quy trình 1 (phần `wf`) nối: `/api/analyze` → dịch tên/mô tả qua `/api/translate` → `/api/dub/jobs` (`render`, `make_zip`) → tuỳ chọn `POST /api/dub/jobs/{id}/files/video/as-source` để dùng video lồng tiếng làm nguồn chỉnh sửa; `#edit-panel` được chuyển nguyên khối vào khung kết quả (`wfMountEditor`, giữ tham chiếu `edPanelEl` vì khi khung bị gỡ khỏi trang thì `getElementById` không thấy) (trang Chỉnh sửa là trang riêng, có `#edit-panel` của chính nó). `/api/analyze` có thêm `description` (≤ 4000 ký tự); Tab Quy trình gọi `POST /api/stt/detect` (30 giây đầu, `_detect_language`) để biết ngôn ngữ: `zh`/`yue` (hoặc không rõ mà nền tảng là Douyin/Bilibili/Kuaishou) thì gửi `keep_original: false` và đặt `vi` đầu `langs`; `vi` thì giữ tiếng gốc làm mặc định (server xếp tiếng gốc trước khi `src_lang == "vi"`) và không lồng `vi`. Cài đặt (nút bánh răng, `settings` ở frontend, `localStorage` khoá `clipnest-settings`) điền sẵn giá trị cho form và gửi `voices`/`rate` vào `/api/dub/jobs`; nghe thử qua `GET /api/dub/sample` (`DUB_SAMPLES`, `_voice_ok` chỉ nhận tên giọng có trong edge-tts đúng ngôn ngữ). `DUB_MAX_LANGS` bằng số ngôn ngữ trong `DUB_LANGS`. `DubJob.render` ghép mp4 với tiếng lồng của ngôn ngữ đầu tiên làm luồng mặc định (tiếng gốc xếp sau); `burn_subs` đốt phụ đề ngôn ngữ đó lên hình (cần libass, kiểm tra bằng `_ffmpeg_filters()`).

## Quy ước

- Ngôn ngữ giao diện, thông báo lỗi và comment: **tiếng Việt**.
- Frontend: dữ liệu từ server luôn gán bằng `textContent`, không dùng `innerHTML` (tránh XSS từ tiêu đề video). `localStorage` luôn bọc try/catch.
- CSS nằm ở `public/css/styles.css`, không viết `<style>` hay style inline mới trong các trang HTML (trừ giá trị đặt bằng JS). Không thêm thư viện ngoài nếu không cần.
- Frontend có bản `detectPlatform` riêng (`public/js/shared/core.js`) chỉ để gợi ý UI. Danh sách domain phải khớp `PLATFORMS` trong `backend/config.py`; server mới là nơi quyết định.
- Giữ code đơn giản, bám theo phong cách hiện có.

## Chạy và kiểm tra

```bash
./run-mac.sh                       # một lệnh: tạo .venv, cài thư viện, chạy http://127.0.0.1:8000
# hoặc thủ công (từ thư mục gốc):
source .venv/bin/activate
uvicorn backend.dev:app --reload   # backend.dev = app + phục vụ public/
```

Không có bộ test tự động; kiểm tra nhanh `detect_platform` và `/api/analyze` bằng `fastapi.testclient`. Việc phân tích video thật cần mạng và có thể bị YouTube chặn.

## Không nên làm

- Không commit `.venv/`, `cookies/`, giá trị cookie hay thông tin tài khoản.
- Không dùng tài khoản chính cho cookie; chỉ dùng tài khoản phụ. Không hứa hỗ trợ video riêng tư/nhóm kín.
