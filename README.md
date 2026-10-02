# Video Tool

Công cụ web: dán link YouTube / TikTok / Facebook / Douyin, hệ thống nhận diện nền tảng, phân tích bằng yt-dlp, hiển thị độ phân giải tối đa (tải tối đa 1080p) và cung cấp nút **Tải xuống**.

FastAPI và HTML nằm chung một repo, deploy lên **Vercel**.

## Cách hoạt động

File video **không đi qua server** (chế độ "link trực tiếp"):

```
Trình duyệt ── POST /api/analyze {url} ──► FastAPI (Vercel function)
                                              │ yt-dlp lấy metadata + URL mp4 trực tiếp
◄──────── JSON: platform, max_height, direct_url ─┘
Trình duyệt ── bấm Tải xuống ──► CDN của nền tảng (tải thẳng)
```

Lý do: serverless của Vercel giới hạn thời gian chạy, kích thước response và không có ffmpeg.

### Đánh đổi

- Chỉ chọn được format **đã gộp sẵn video + audio**. TikTok thường có. YouTube/Facebook thường chỉ gộp sẵn ở 360p–720p, bản 1080p tách riêng hình và tiếng nên không tải trực tiếp được.
- Giao diện hiển thị hai con số: độ phân giải tối đa của video và độ phân giải sẽ tải thực tế (≤ 1080p).
- Link CDN có hạn dùng ngắn, có thể gắn với IP hoặc header lúc phân tích, nên có thể lỗi 403 khi tải.
- YouTube hay chặn IP datacenter của Vercel ("Sign in to confirm you're not a bot").
- Cần đủ 1080p ổn định: chạy backend trên VPS/Docker có ffmpeg (xem [Mở rộng](#mở-rộng)).

## Cấu trúc

```
├── api/index.py       # FastAPI app (biến tên là app): POST /api/analyze, GET /api/discover
├── public/index.html  # Giao diện HTML + CSS + JS thuần, một file
├── requirements.txt   # fastapi, yt-dlp (không ghim phiên bản)
└── vercel.json        # rewrite /api/* -> /api/index, maxDuration 30s
```

## API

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
  "capped": false,
  "ext": "mp4",
  "direct_url": "https://..."
}
```

Lỗi: `400` link không thuộc nền tảng hỗ trợ, `422` không phân tích được hoặc không có mp4 gộp sẵn. Nội dung lỗi nằm ở trường `detail`.

`GET /api/discover` — khám phá video theo chủ đề (tab "Khám phá"):

| Tham số | Giá trị | Mặc định |
|---|---|---|
| `q` | chủ đề, 1–100 ký tự (bắt buộc) | |
| `region` | `vn`, `cn` | `vn` |
| `platform` | `youtube`, `tiktok`, `douyin` | `youtube` |
| `sort` | `popular`, `new`, `relevance` | `popular` |
| `period` | `any`, `hour`, `today`, `week`, `month`, `year` | `any` |
| `limit` | 1–24 | 12 |

Response 200: `{ region, platform, query, items: [{ id, title, thumbnail, duration, view_count, channel, url }] }`. Bấm một video trong danh sách sẽ điền `url` vào tab "Dán link" và gọi `/api/analyze`.

Hiện chỉ **YouTube** (khu vực `vn`) hoạt động, dùng tìm kiếm của YouTube qua yt-dlp (không cần API key). `tiktok` và `douyin` trả `501` kèm lý do: yt-dlp không lấy được danh sách TikTok (extractor bị đánh dấu hỏng), và Douyin không có tìm kiếm/hashtag (cookie không giúp phần này). Tổ hợp khu vực/nền tảng không hợp lệ trả `400`. Khu vực chỉ giả lập mã quốc gia khi gọi YouTube nên kết quả theo vùng mang tính tương đối.

## Chạy trên máy

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**Cách 1: chạy cả web lẫn API (giống Vercel)**

```bash
npx vercel dev      # hoặc: npm i -g vercel && vercel dev
```

Lần đầu Vercel CLI hỏi đăng nhập và liên kết project, có thể dùng `npx vercel dev --yes`. Sau đó mở http://localhost:3000.

**Cách 2: chỉ chạy backend, không cần tài khoản Vercel**

```bash
pip install uvicorn
uvicorn api.index:app --reload
```

Mở http://localhost:8000/docs để thử `POST /api/analyze`. Cách này không phục vụ `public/index.html`, muốn xem giao diện thì dùng cách 1.

Xem các format yt-dlp thấy được của một link (dòng không ghi "video only"/"audio only" mới tải trực tiếp được):

```bash
yt-dlp -F "<link video>"
```

## Cookie (tuỳ chọn)

Một số nền tảng chặn yêu cầu từ máy chủ nếu không có cookie: YouTube ("Sign in to confirm you're not a bot") và Douyin ("Fresh cookies are needed"). Cookie chỉ giúp **phân tích từng link**, không giúp khám phá TikTok/Douyin (thiếu extractor tìm kiếm).

Xuất cookie bằng một tiện ích như "Get cookies.txt LOCALLY" (định dạng Netscape), rồi chọn một cách:

| Cách | Dùng khi | Thiết lập |
|---|---|---|
| Biến môi trường `COOKIES_YOUTUBE`, `COOKIES_DOUYIN`, `COOKIES_TIKTOK`, `COOKIES_FACEBOOK` | Deploy trên Vercel | Dán nguyên nội dung cookies.txt vào biến môi trường của project (có thể viết một dòng, dùng `\n` thay dòng mới) |
| File `cookies/<nền tảng>.txt` (chữ thường, ví dụ `cookies/youtube.txt`) | Chạy trên máy | Đặt file vào thư mục `cookies/` (đã nằm trong `.gitignore`) |
| `COOKIES_FROM_BROWSER=chrome` | Chạy trên máy | Đọc thẳng từ Chrome đã đăng nhập, không áp dụng được trên Vercel |

Lưu ý an toàn:
- Cookie tương đương quyền đăng nhập tài khoản. Chỉ dùng **tài khoản phụ**, không dùng tài khoản chính.
- Ai có quyền vào project Vercel đều đọc được biến môi trường. Cookie hết hạn thì phải xuất lại.
- Nền tảng có thể khoá tài khoản khi thấy đăng nhập từ IP datacenter.
- Website công khai nghĩa là mọi người dùng chung phiên đăng nhập của bạn; nên thêm rate limit (xem Mở rộng) trước khi mở rộng rãi.
- Không bao giờ commit cookie. Cookie không được trả về trình duyệt hay ghi vào log.

## Deploy

Đẩy repo lên GitHub rồi import vào Vercel. Mỗi lần push sẽ tự deploy. `maxDuration` phụ thuộc gói Vercel, kiểm tra docs hiện tại và chỉnh trong `vercel.json`.

## Sự cố thường gặp

| Vấn đề | Cách xử lý |
|---|---|
| Đột nhiên lỗi trên một nền tảng | Nền tảng đổi cấu trúc. Deploy lại để lấy yt-dlp mới nhất |
| YouTube báo "Sign in to confirm you're not a bot" | IP Vercel bị chặn. Thử cấu hình cookie YouTube (mục Cookie), hoặc dùng VPS/proxy |
| Timeout | Tăng `maxDuration` theo giới hạn gói |
| Facebook báo cần đăng nhập | Video riêng tư/nhóm kín. Có thể thử cookie Facebook, không đảm bảo |
| Tải ra lỗi 403 | Link gắn IP/header. Phân tích lại, hoặc dùng phương án VPS |
| Chỉ tải được 360p/720p | Do chế độ link trực tiếp, xem phương án VPS |
| TikTok còn watermark | Cập nhật yt-dlp |

## Mở rộng

- Phương án VPS: format tách luồng `bv*[height<=H]+ba`, ghép bằng ffmpeg, thêm `GET /api/download` trả `FileResponse`. Cần ffmpeg trên máy chủ, bật CORS nếu HTML ở domain khác.
- Cache kết quả theo URL, rate limit theo IP.
- Trả danh sách độ phân giải để người dùng chọn; tùy chọn chỉ tải audio (mp3, cần ffmpeg).
- Đóng gói Docker (Python + ffmpeg).

## Lưu ý pháp lý

Điều khoản của YouTube, TikTok, Facebook không cho phép tải nội dung ngoài tính năng chính thức, và video thuộc bản quyền của người đăng. Chỉ dùng cho mục đích cá nhân, nội dung của chính bạn hoặc nội dung được phép tải. Nếu mở công khai, cân nhắc rủi ro bị chặn IP, khiếu nại bản quyền và điều khoản sử dụng của Vercel.
