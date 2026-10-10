# backend/

Backend FastAPI. Ngữ cảnh chung xem [../CLAUDE.md](../CLAUDE.md). Chạy local bằng `uvicorn backend.dev:app` (`dev.py` = `main.app` + phục vụ `public/`); không còn deploy Vercel/serverless.

## Cấu trúc

```
backend/
├── main.py          # tạo app, include các router
├── dev.py           # bản chạy local: main.app + phục vụ public/
├── config.py        # hằng số dùng chung: ROOT, PLATFORMS, MAX_HEIGHT_LIMIT, BILIBILI_UA
├── schemas.py       # mô hình pydantic của yêu cầu (AnalyzeRequest, EditJob, DubJob...)
├── routes/          # chỉ chứa route: nhận yêu cầu, kiểm tra, gọi service, trả JSON/HTTPException
│   ├── analyze.py  download.py  discover.py  translate.py  profiles.py  subtitles.py
│   └── edit.py  jobs.py  stt.py  dub.py
└── services/        # logic nghiệp vụ, không phụ thuộc route
    ├── platforms.py  downloads.py  analyze.py  discover.py  translate.py  profiles.py  subtitles.py
    └── jobs.py (hạ tầng job ffmpeg dùng chung)  editor.py  stt.py  dub.py
```

Quy ước: route mỏng, logic nằm ở `services/`; services không import từ `routes/`; `schemas.py` không import service (tránh vòng lặp). Thêm endpoint mới: thêm hàm vào service, mô hình vào `schemas.py` nếu cần, route vào `routes/<tên>.py` rồi `include_router` trong `main.py`. Đường dẫn file dựa vào `config.ROOT`, không dùng `__file__` trực tiếp. Kiểm tra nhanh sau khi sửa: `python -m pyflakes backend` và so sánh `app.openapi()["paths"]`.

## Các hàm

- `services/platforms.py` — `detect_platform(url)`: nhận diện nền tảng theo hostname và là **whitelist chống SSRF**. Trả `None` nếu không hỗ trợ. Mọi endpoint nhận URL phải gọi hàm này trước khi đưa URL cho yt-dlp.
- `services/platforms.py` — `cookie_opts(platform)`: trả tuỳ chọn cookie cho yt-dlp (biến môi trường `COOKIES_<NỀN TẢNG>` → `cookies/<nền tảng>.txt` → `COOKIES_FROM_BROWSER`), ghi bản tạm vào `/tmp` với quyền 600.
- `services/analyze.py` — `analyze_video(url, platform)`: hàm đồng bộ, gọi yt-dlp `extract_info(download=False)`. Luôn chạy qua `run_in_threadpool` để không chặn event loop.
- `youtube_search_url` / `discover_youtube` / `api_discover`: khám phá video theo chủ đề. Sắp xếp và khoảng thời gian dùng tham số `sp` (protobuf base64) của trang kết quả YouTube; mã nằm ở `SORT_CODES`, `PERIOD_CODES`. `REGION_PLATFORMS` và `DISCOVER_UNSUPPORTED` quyết định tổ hợp khu vực/nền tảng nào chạy, nào trả 501. Thêm nền tảng khám phá mới: viết hàm lấy danh sách rồi bỏ nó khỏi `DISCOVER_UNSUPPORTED`.
- `discover_bilibili`: gọi API `search/type` của Bilibili bằng `YoutubeDL.urlopen` (xử lý chứng chỉ/proxy), tự lấy `buvid` ẩn danh qua `finger/spi` khi chưa có cookie Bilibili. Trả `url` dạng `bilibili.com/video/<BV>`.
- `services/cookies.py` + `routes/cookies.py` (`/api/cookies`): `import_cookies` phân tích Netscape (`_parse_line`, chấp nhận dòng `#HttpOnly_`), `_platform_of` so khớp domain theo `PLATFORMS` (+ `COOKIE_EXTRA_DOMAINS`), ghi `cookies/<nền tảng>.txt` qua file tạm và `_write_private`; `status()` trả nguồn đang dùng theo thứ tự của `cookie_opts` (env > file > browser). Không trả/ghi log/đưa giá trị cookie vào lỗi.
- Phụ đề cứng không cần libass: `services/burnsub.py` (`render_overlay` vẽ từng dòng phụ đề bằng Pillow thành PNG trong suốt toàn khung + file `ffconcat`, ffmpeg chồng lên bằng `overlay=eof_action=pass`; `parse_srt`; `available`/`available_fonts`). Kiểu chữ là `SubStyle` (`EditSubtitles.style`, `DubJob.sub_style`; font chỉ nhận tên trong `FONT_FILES`, màu `#RRGGBB`, cỡ chữ theo % cạnh ngắn của khung). Ưu tiên đường Pillow, không có Pillow thì rơi về `subtitles` của libass (kiểu mặc định). `_can_burn()` quyết định `/api/edit/status.burn`; tạo ảnh chạy trong threadpool vì có thể mất vài giây. Chưa có libraqm nên chữ Ả Rập/Hindi có thể không nối nét.
- Thể loại dịch: `GENRES` trong `services/translate.py` (mã → nhãn tiếng Việt + hướng dẫn thêm vào prompt), `TranslateRequest.genre`/`note` và `DubJob.genre`/`style_note` (ghi chú ≤ `STYLE_NOTE_MAX` ký tự); khoá bộ nhớ đệm là `(target, _style_key(genre, note), text)` nên đổi thể loại thì dịch lại; chỉ có tác dụng khi dịch bằng AI (Claude CLI hoặc API), Google Translate bỏ qua. `GET /api/translate/status` trả thêm `genres` cho giao diện.
- Nhạc nền và trộn âm (`dub._mix_bed`): sau khi `_compose_track` ghép giọng đọc ra `.wav`, trộn thêm tiếng gốc của nguồn (`DubJob.orig_volume`, tự hạ bằng `sidechaincompress` khi `duck`) và nhạc nền (`DubJob.music`, file tải lên, `music_volume`, lặp bằng `-stream_loop`, mờ dần 2 giây cuối) rồi mới mã hoá mp3/m4a, nên mọi bản ngôn ngữ và video render đều có nhạc. `amix` chia mỗi lớp cho số lớp nên nhân lại bằng `volume=k` và chặn đỉnh bằng `alimiter`. Mã nhạc được resolve ở route tạo và chạy tiếp (hết hạn thì báo lỗi, phải chọn lại).
- `translate_texts` / `api_translate`: dịch theo lô, có cache trong bộ nhớ. Thứ tự: cache → AI (nếu cấu hình: CLI `claude -p` mặc định bật trừ khi `TRANSLATE_CLAUDE_CLI=0` hoặc đã cấu hình API key, tự tìm bằng `_find_claude`; ngược lại API kiểu OpenAI) → Google Translate → trả nguyên văn kèm `error`. Lỗi CLI báo lên banner `#ai-warn` qua `translate_status`, `GET /api/translate/status` và trường `warning` của `/api/translate`. Ở `api_discover`, tham số `query_lang` quyết định dịch từ khoá: `auto` chỉ dịch tiếng Việt sang tiếng Trung ở khu vực `cn` (tránh làm sai tên riêng như "Genshin Impact"), ngôn ngữ cụ thể thì dịch nếu từ khoá chưa ở ngôn ngữ đó. Thêm ngôn ngữ mới: thêm vào `TARGET_NAMES`, `TranslateRequest.target`, `query_lang` và ô `#d-lang`.
- Profile: `normalize_profile_url` (kiểm tra link kênh, chuẩn hoá), `_load_profiles`/`_save_profiles` (file JSON, ghi nguyên tử qua file tạm, có khoá luồng; file hỏng thì báo lỗi chứ không ghi đè), `fetch_profile_info`, `list_profile_videos`, các endpoint `/api/profiles*`. `PROFILE_LIST_UNSUPPORTED` chứa lý do cho Douyin/Facebook (không xem được danh sách, cũng không crawl/lịch được). Bilibili lấy danh sách qua `_list_bilibili_videos` (`recArchivesByKeywords`, tối đa 30 video mới nhất). `list_profile_videos(profile, limit, offset)` phân trang bằng `playlist_items`; với TikTok, trang hồ sơ thỉnh thoảng không trả "secondary user ID" nên hàm thử lại tối đa `_LIST_ATTEMPTS` lần và nhớ secUid ở `_tiktok_sec_uids` để các lần sau dùng `tiktokuser:<secUid>` (link video được đổi lại về `@tên-kênh`). Không đưa đường dẫn file hay dữ liệu cookie vào response.
- Kho làm nguồn xử lý: `library.source_path(item_id, track)` trả (đường dẫn, đuôi) cho `jobs._resolve_source` khi `EditSource.kind == "library"` (dùng chung cho chỉnh sửa, lồng tiếng, nhận dạng giọng); mục lưu mô tả (`description`, ≤ `DESCRIPTION_MAX`) và `GET /api/library/{id}` trả chi tiết kèm mô tả (danh sách `/api/library` không có mô tả cho gọn).
- Kho: `services/library.py` (`start_save`, `_run_job` chạy thread nền tối đa `LIBRARY_PARALLEL` video, `video_key`, `check_urls`, `delete_item`), `routes/library.py`. Chỉ nhận `url` trang video; `analyze_or_raise` (trong `services/analyze.py`, dùng chung với `/api/analyze`) kiểm tra whitelist và đổi lỗi thành thông báo tiếng Việt. File ghi vào `<Nền tảng>/<Kênh>/<tiêu đề>.<đuôi>` (`_rel_for`, `_safe_name`; trùng tên thì thêm `[mã]`) qua `.part` rồi đổi tên khi xong, xoá `.part` và thư mục rỗng (`_prune_empty_dirs`) khi lỗi/huỷ/xoá; chỉ mục (`rel`, `thumb_rel`) ghi nguyên tử qua file tạm, `_inside` chặn đường dẫn trỏ ra ngoài kho; `_migrate_legacy` chuyển bản cũ `files/<mã>` sang cấu trúc mới. Video chỉ có hình và tiếng tách riêng (`split` của `analyze_video`; nhánh dự phòng "bv*" áp dụng cho YouTube và Bilibili) lưu thành hai file `(hình).mp4` + `(tiếng).m4a` qua `_download_stream`, không ghép: item có `audio_rel`/`audio_ext`, `public_item.split`, `delete_item` xoá cả hai, `GET /api/library/{id}/file?track=audio` trả file tiếng. Dán nhiều link: `start_batch` tạo tác vụ cho từng link (`_check_link` + `_new_job`, trả exists/started/error từng link) rồi `_run_batch` chạy lần lượt trong một luồng nền, nghỉ `CRAWL_PAUSE`. Crawl kênh: `start_crawl`/`_run_crawl`/`cancel_crawl`/`list_crawls` (trạng thái `_crawls` trong bộ nhớ, tối đa 20 mục gần nhất): `list_profile_videos(profile, limit, 0)` một lần rồi `_new_job` + `_run_job` đồng bộ từng video; mỗi kênh một lần chạy; huỷ thì dừng cả tác vụ tải dở (`cancel_job`). `offset` cho "Lấy thêm"; `_remember_crawl_progress` ghi `crawled_to`/`crawl_complete` vào `data/profiles.json` (chỉ bật `crawl_complete` khi quét liền mạch từ mốc cũ mà danh sách hết).
- Lịch: `services/schedule.py` (`run_now`/`_run_routine` đi qua từng kênh bằng `lib.start_crawl` và chờ `crawl_state`, `update`, `get_overview`, `_tick`/`start_scheduler`), `routes/schedule.py`. Cấu hình `data/schedule.json` ghi nguyên tử; `lifespan` trong `main.py` khởi động bộ định giờ (luồng nền, kiểm tra mỗi 20 giây, `next_run` quá hạn thì chạy một lần rồi tính lại từ hiện tại).
- `get_subtitles` / `api_subtitles`: lấy phụ đề YouTube bằng yt-dlp (`_pick_source` chọn bản gốc, `_fetch_track` đọc định dạng `srv1` XML qua `YoutubeDL.urlopen`, `_parse_srv1`). Chỉ nhận link YouTube (qua `detect_platform`) và chỉ tải URL trên `youtube.com`. Không dùng phụ đề `vi` tự dịch của YouTube (429). Việc dịch sang tiếng Việt nằm ở frontend qua `/api/translate`.
- `_audio_tracks`: gom luồng tiếng theo ngôn ngữ (chỉ luồng có trường `language`), trả rỗng nếu dưới 2 ngôn ngữ; kết quả ở `audio_tracks` của `/api/analyze`.
- `_register_download` / `api_download`: tải qua server (xem CLAUDE.md gốc). Giữ kiểm tra mã và TTL; tên file do người dùng đưa vào phải qua bộ lọc `[A-Za-z0-9._-]`; luôn đóng `upstream` và `ydl` trong `finally` của generator.
- `/api/download` hỗ trợ `Range` (chuyển tiếp lên CDN, trả 206 + `Content-Range`) để xem trước tua được trong tab Chỉnh sửa; chỉ nhận tiêu đề dạng `bytes=a-b`.
- Chỉnh sửa (`_probe`, `_build_ffmpeg`, `_run_edit_job`, `/api/edit/*`): job chạy ở thread nền (tối đa 2 job cùng lúc), tiến độ đọc từ `-progress pipe:1`, tự dọn job cũ (`_edit_cleanup`). Trường `mute` bỏ hẳn luồng tiếng (`-an`) và không nạp nguồn tiếng riêng; xuất mp3/m4a khi tắt tiếng trả 400. `_build_ffmpeg` chọn chép luồng khi codec tương thích mp4, mã hoá lại khi cắt chính xác/logo/đốt phụ đề. Che chữ gốc: `EditJob.regions` (tối đa 6; toạ độ 0..1, `mode` blur/box/delogo, `start`/`end` giây của nguồn) dựng bởi `_region_filter` chạy trước phụ đề và logo, dùng `enable=` với thời gian trừ điểm cắt đầu; cần `width`/`height` từ probe. `POST /api/edit/detect-regions` (`services/detect.py: detect_regions`, numpy import lười) lấy 16 khung xám 320px bằng ffmpeg rồi đoán logo (cạnh sắc tĩnh ở rìa khung) và phụ đề cứng (nét trắng viền tối theo dải ngang), nguồn chỉ là mã tải/file tải lên; ngưỡng mới thử trên video mô phỏng, chưa trên video thật. Phụ đề ghi qua `_write_srt` (dời mốc theo điểm cắt). Kiểu xuất `srt` không dùng ffmpeg. Thêm thao tác mới thì thêm trường vào `EditJob` và kiểm thử bằng ffmpeg thật (tạo video mẫu bằng `-f lavfi -i testsrc`).
- `api_analyze`: validate → phân tích → trả JSON. Lỗi: 400 (link không hỗ trợ), 422 (yt-dlp lỗi hoặc không có mp4 gộp sẵn).

## Nhận dạng giọng nói và lồng tiếng

- `services/stt.py`: `_transcribe(job, src, lo, hi)` trích âm thanh 16 kHz bằng ffmpeg rồi chạy whisper.cpp (`whisper-cli -l auto -oj`, đọc tiến độ từ stderr) hoặc API kiểu OpenAI (`_transcribe_api`, cắt 10 phút/đoạn). Ưu tiên API nếu có `TRANSCRIBE_API_KEY`. `_run_model_job` tải mô hình `ggml-<tên>.bin` về `data/models/` (mặc định `small`: đã đo trên máy Intel i7 đời 2014, ~1 lần thời lượng, tiếng Việt chính xác hơn hẳn `base`).
- `services/dub.py`: `_run_dub_job`: lời gốc (có sẵn hoặc `_transcribe`) → các ngôn ngữ chạy song song (`DUB_PARALLEL`, hàm `work`, tiến độ gộp qua `step`), mỗi ngôn ngữ: `translate_texts` theo lô 30 → `_tts_all` (edge-tts, song song 4, thử lại 3 lần) → `_compose_track` (đặt vào mốc, tăng tốc `atempo` tối đa 1,8 lần, cộng tín hiệu khi chồng nhau) → m4a và `.srt` → ghép mp4 nhiều luồng bằng `-map`. Với `render`, tiếng lồng xếp trước tiếng gốc; với `burn_subs` dùng bộ lọc `subtitles` trên `{lang}.srt` (ffmpeg chạy với `cwd=job_dir` để đường dẫn tương đối). Tác vụ lưu ở `data/edit/jobs/<id>/job.json` (`_save_job`/`_load_jobs` trong `services/jobs.py`); mỗi ngôn ngữ xong được công bố ngay vào `files`/`files_public`/`result` (có `partial`), tải file không cần chờ `status == done`; Tạm dừng/chạy tiếp: `POST /api/dub/jobs/{id}/pause|resume`; `job["resume"]` (req không gồm nguồn + lời gốc) và `done_langs` lưu trong job.json, trạng thái `paused`, `_can_resume`; `_run_dub_job(..., resumed=True)` giữ file các ngôn ngữ đã xong. `DubJob.meta` là ngữ cảnh frontend gửi kèm để dựng lại kết quả sau khi tải lại trang. `srt_locale(code, facebook)` đổi mã ngôn ngữ trong tên file .srt sang dạng Facebook (`vi_VN`) khi `DubJob.srt_facebook` hoặc `EditSubtitles.facebook_name` bật. `DUB_LANGS` là bảng ngôn ngữ (mã, vùng giọng, ISO-639-2 cho thẻ ngôn ngữ, tên hiển thị); thêm ngôn ngữ thì thêm vào đây và kiểm tra `edge_tts.list_voices()` có giọng.
- Tất cả job dùng chung kho `_edit_jobs` và API `/api/edit/jobs/{id}` (trường `stage`, `percent`, `result`, `files`); kiểm tra `job["cancel"]` giữa các bước và gán `job["proc"]` cho tiến trình con để huỷ được. `edge-tts` import lười trong hàm, không có trong `requirements.txt` (chỉ trong `requirements-local.txt`) cho gọn (gói chỉ dùng khi chạy local nằm ở file riêng).

## Khi sửa

- Thêm nền tảng: thêm vào `PLATFORMS` trong `config.py` **và** vào `PLATFORMS` trong `../public/js/shared/core.js` (bản frontend chỉ để gợi ý UI).
- Giữ format string không có dấu `+` (không có ffmpeg). Trần 1080p nằm ở `MAX_HEIGHT_LIMIT`.
- Giữ `cachedir: False`; hệ thống file của function chỉ ghi được `/tmp`.
- Không đọc/ghi file video trong function. Cookie chỉ lấy qua `cookie_opts(platform)`; không in, không log, không đưa giá trị cookie vào response hay thông báo lỗi.
- Thêm trường vào response thì cập nhật `render()` ở frontend và mục "Hợp đồng API" trong CLAUDE.md gốc và `docs/api.md`.
- Thông báo lỗi và comment bằng tiếng Việt.
- Dependency mới thêm vào `../requirements.txt`; không ghim yt-dlp.

## Kiểm tra nhanh

```bash
source ../.venv/bin/activate
cd .. && python - <<'EOF'
from backend.services.platforms import detect_platform
print(detect_platform("https://vm.tiktok.com/x"), detect_platform("https://evil.com/youtube.com"))
EOF
```

Gọi `/api/analyze` với link thật cần mạng và có thể bị YouTube chặn.
