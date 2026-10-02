# api/

Backend FastAPI chạy như Vercel Python function. Ngữ cảnh chung xem [../CLAUDE.md](../CLAUDE.md).

## File

- `index.py`: toàn bộ backend. Vercel tìm biến `app`, nên không đổi tên biến hay tên file (`vercel.json` rewrite `/api/*` → `/api/index`).

## Các hàm

- `detect_platform(url)`: nhận diện nền tảng theo hostname và là **whitelist chống SSRF**. Trả `None` nếu không hỗ trợ. Mọi endpoint nhận URL phải gọi hàm này trước khi đưa URL cho yt-dlp.
- `cookie_opts(platform)`: trả tuỳ chọn cookie cho yt-dlp (biến môi trường `COOKIES_<NỀN TẢNG>` → `cookies/<nền tảng>.txt` → `COOKIES_FROM_BROWSER`), ghi bản tạm vào `/tmp` với quyền 600.
- `analyze_video(url, platform)`: hàm đồng bộ, gọi yt-dlp `extract_info(download=False)`. Luôn chạy qua `run_in_threadpool` để không chặn event loop.
- `youtube_search_url` / `discover_youtube` / `api_discover`: khám phá video theo chủ đề. Sắp xếp và khoảng thời gian dùng tham số `sp` (protobuf base64) của trang kết quả YouTube; mã nằm ở `SORT_CODES`, `PERIOD_CODES`. `REGION_PLATFORMS` và `DISCOVER_UNSUPPORTED` quyết định tổ hợp khu vực/nền tảng nào chạy, nào trả 501. Thêm nền tảng khám phá mới: viết hàm lấy danh sách rồi bỏ nó khỏi `DISCOVER_UNSUPPORTED`.
- `discover_bilibili`: gọi API `search/type` của Bilibili bằng `YoutubeDL.urlopen` (xử lý chứng chỉ/proxy), tự lấy `buvid` ẩn danh qua `finger/spi` khi chưa có cookie Bilibili. Trả `url` dạng `bilibili.com/video/<BV>`.
- `translate_texts` / `api_translate`: dịch theo lô, có cache trong bộ nhớ. Thứ tự: cache → AI (nếu cấu hình) → Google Translate → trả nguyên văn kèm `error`. Ở `api_discover`, tham số `query_lang` quyết định dịch từ khoá: `auto` chỉ dịch tiếng Việt sang tiếng Trung ở khu vực `cn` (tránh làm sai tên riêng như "Genshin Impact"), ngôn ngữ cụ thể thì dịch nếu từ khoá chưa ở ngôn ngữ đó. Thêm ngôn ngữ mới: thêm vào `TARGET_NAMES`, `TranslateRequest.target`, `query_lang` và ô `#d-lang`.
- Profile: `normalize_profile_url` (kiểm tra link kênh, chuẩn hoá), `_load_profiles`/`_save_profiles` (file JSON, ghi nguyên tử qua file tạm, có khoá luồng; file hỏng thì báo lỗi chứ không ghi đè), `fetch_profile_info`, `list_profile_videos`, các endpoint `/api/profiles*`. `PROFILE_LIST_UNSUPPORTED` chứa lý do cho Bilibili/Douyin/Facebook. Không đưa đường dẫn file hay dữ liệu cookie vào response.
- `get_subtitles` / `api_subtitles`: lấy phụ đề YouTube bằng yt-dlp (`_pick_source` chọn bản gốc, `_fetch_track` đọc định dạng `srv1` XML qua `YoutubeDL.urlopen`, `_parse_srv1`). Chỉ nhận link YouTube (qua `detect_platform`) và chỉ tải URL trên `youtube.com`. Không dùng phụ đề `vi` tự dịch của YouTube (429). Việc dịch sang tiếng Việt nằm ở frontend qua `/api/translate`.
- `_audio_tracks`: gom luồng tiếng theo ngôn ngữ (chỉ luồng có trường `language`), trả rỗng nếu dưới 2 ngôn ngữ; kết quả ở `audio_tracks` của `/api/analyze`.
- `api_analyze`: validate → phân tích → trả JSON. Lỗi: 400 (link không hỗ trợ), 422 (yt-dlp lỗi hoặc không có mp4 gộp sẵn).

## Khi sửa

- Thêm nền tảng: thêm vào `PLATFORMS` **và** vào `PLATFORMS` trong `../public/index.html` (bản frontend chỉ để gợi ý UI).
- Giữ format string không có dấu `+` (không có ffmpeg). Trần 1080p nằm ở `MAX_HEIGHT_LIMIT`.
- Giữ `cachedir: False`; hệ thống file của function chỉ ghi được `/tmp`.
- Không đọc/ghi file video trong function. Cookie chỉ lấy qua `cookie_opts(platform)`; không in, không log, không đưa giá trị cookie vào response hay thông báo lỗi.
- Thêm trường vào response thì cập nhật `render()` ở frontend và mục "Hợp đồng API" trong README.
- Thông báo lỗi và comment bằng tiếng Việt.
- Dependency mới thêm vào `../requirements.txt`; không ghim yt-dlp.

## Kiểm tra nhanh

```bash
source ../.venv/bin/activate
python - <<'EOF'
import sys; sys.path.insert(0, ".")
from index import detect_platform
print(detect_platform("https://vm.tiktok.com/x"), detect_platform("https://evil.com/youtube.com"))
EOF
```

Gọi `/api/analyze` với link thật cần mạng và có thể bị YouTube chặn.
