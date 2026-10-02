# CLAUDE.md

Tool tải video YouTube / TikTok / Facebook. Người dùng dán URL, backend phân tích bằng yt-dlp, trình duyệt tải thẳng từ CDN. Chi tiết xem [README.md](README.md).

## Kiến trúc

- `api/index.py`: FastAPI, biến `app`, một endpoint `POST /api/analyze`. Chạy dưới dạng Vercel Python function.
- `public/index.html`: toàn bộ giao diện (HTML + CSS + JS thuần, một file, không build, không framework).
- `vercel.json`: rewrite `/api/*` → `/api/index`, `maxDuration` 30.
- Deploy qua git: push lên GitHub, Vercel tự build. Không dùng Vercel CLI để deploy.

## Ràng buộc quan trọng

- **Chế độ link trực tiếp**: file video không đi qua server. Không thêm logic stream/tải file vào function Vercel (giới hạn thời gian, dung lượng, không có ffmpeg).
- Chỉ chọn format **gộp sẵn video+audio** (`b[height<=1080]...`). Không dùng dấu `+` trong format string vì không có ffmpeg.
- Trần độ phân giải là `MAX_HEIGHT_LIMIT = 1080`.
- **Whitelist domain bắt buộc** qua `detect_platform` (chống SSRF). Mọi endpoint nhận URL đều phải gọi nó trước khi cho yt-dlp truy cập. Không nới lỏng bằng `in`/regex lỏng; so khớp `host == d or host.endswith("." + d)` và chỉ cho http/https.
- `cachedir: False` cho yt-dlp vì serverless chỉ ghi được `/tmp`.
- `requirements.txt` **không ghim phiên bản** yt-dlp để deploy lại là có bản mới (nền tảng hay đổi cấu trúc).
- Format `m3u8`/`dash` bị loại (`direct_url = None`) vì không tải trực tiếp được.

## Hợp đồng API (frontend phụ thuộc)

Response `/api/analyze`: `platform, title, thumbnail, duration, max_height, download_height, capped, ext, direct_url`. Lỗi trả `{"detail": "..."}` với 400 (link không hỗ trợ) hoặc 422 (phân tích thất bại / không có mp4 gộp sẵn). Đổi tên trường phải sửa cả `render()` trong `index.html`.

## Quy ước

- Ngôn ngữ giao diện, thông báo lỗi và comment: **tiếng Việt**.
- Frontend: dữ liệu từ server luôn gán bằng `textContent`, không dùng `innerHTML` (tránh XSS từ tiêu đề video). `localStorage` luôn bọc try/catch.
- Giữ `index.html` là một file tự chứa, không thêm thư viện ngoài nếu không cần.
- Frontend có bản `detectPlatform` riêng chỉ để gợi ý UI. Danh sách domain phải khớp `PLATFORMS` trong `api/index.py`; server mới là nơi quyết định.
- Giữ code đơn giản, bám theo phong cách hiện có.

## Chạy và kiểm tra

```bash
source .venv/bin/activate          # .venv đã có, không commit
uvicorn api.index:app --reload     # cần: pip install uvicorn
```

`vercel dev` chạy cả web và API (cần cài Vercel CLI). Không có bộ test tự động; kiểm tra nhanh `detect_platform` và `/api/analyze` bằng `fastapi.testclient`. Việc phân tích video thật cần mạng và có thể bị YouTube chặn.

## Không nên làm

- Không thêm endpoint tải file qua server trên Vercel. Nhu cầu 1080p đầy đủ → phương án VPS/Docker có ffmpeg (xem README, mục Mở rộng), tách khỏi bản Vercel.
- Không commit `.venv/`, `.vercel/`, cookie hay thông tin tài khoản.
- Không hỗ trợ video riêng tư/cần đăng nhập bằng cookie.
