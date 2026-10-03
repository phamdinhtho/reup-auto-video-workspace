# ClipNest

Công cụ web: dán link **YouTube / TikTok / Facebook / Douyin / Bilibili** (Kuaishou sắp có), hệ thống nhận diện nền tảng, phân tích bằng yt-dlp, hiển thị độ phân giải tối đa (tải tối đa 1080p) và cung cấp nút **Tải xuống**. FastAPI và HTML nằm chung một repo, deploy lên **Vercel**.

Ngoài việc tải video, công cụ còn có: khám phá video theo chủ đề (YouTube, Bilibili), lưu kênh để theo dõi, dịch tiêu đề và phụ đề sang tiếng Việt, tạo tên file gạch dưới, và (khi chạy trên máy cá nhân) chỉnh sửa video bằng ffmpeg cùng lồng tiếng ra file mp3 theo từng ngôn ngữ.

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
- Cần đủ 1080p ổn định: chạy backend trên VPS/Docker có ffmpeg (xem [Mở rộng](docs/cai-dat.md#mở-rộng)).

### Chạy trên máy cá nhân mở thêm gì

Khi chạy trên máy (có ffmpeg), server được phép xử lý file: phát lại file từ CDN để ép tải về với đúng tên, dựng video (cắt, ghép hình và tiếng, chèn logo, phụ đề), nhận dạng giọng nói và tạo bản lồng tiếng. Các tính năng này tự tắt trên Vercel vì không phù hợp với serverless.

## Chạy thử trên máy (macOS)

Cần **Python 3.10 trở lên** (bản `python3` có sẵn của macOS thường chỉ là 3.9, quá cũ), `git`, và tuỳ chọn `ffmpeg`. Cài một lần theo một trong hai cách:

**Cách A: dùng Homebrew (khuyến nghị).** Nếu chưa có, cài Homebrew trước bằng lệnh trên https://brew.sh (cần quyền quản trị, mất vài phút), rồi:

```bash
brew install python git ffmpeg
```

**Cách B: không dùng Homebrew.**
- Python: tải bộ cài macOS tại https://www.python.org/downloads/ (chọn bản 3.12 hoặc 3.13), cài như app thông thường, rồi mở lại Terminal.
- git: chạy `xcode-select --install` trong Terminal (cài Command Line Tools, có kèm git).
- ffmpeg (tuỳ chọn): tải bản dựng sẵn cho macOS tại https://ffmpeg.org/download.html (mục macOS) và đặt `ffmpeg`, `ffprobe` vào `/usr/local/bin`. Bỏ qua cũng được, chỉ tab Chỉnh sửa và lồng tiếng bị tắt.

Lấy mã nguồn và chạy:

```bash
git clone <địa-chỉ-repo> video-tool-workspace
cd video-tool-workspace
./run-mac.sh
```

Script tự tạo môi trường ảo `.venv`, cài thư viện, rồi mở trình duyệt tại **http://127.0.0.1:8000** (dừng bằng `Ctrl + C`). Lần đầu có thể mất vài phút để cài thư viện.

- Script tự tìm Python 3.10+ trên máy và báo rõ nếu không có.
- Không có `ffmpeg` vẫn chạy được, chỉ tab Chỉnh sửa và lồng tiếng bị tắt.
- Đổi cổng: `PORT=9000 ./run-mac.sh`. Báo "permission denied": `chmod +x run-mac.sh`.
- Hãy mở bằng `127.0.0.1`, không dùng `localhost`.
- Chạy thủ công, nhận dạng giọng nói (whisper.cpp), cookie, deploy lên Vercel và xử lý lỗi: xem [docs/cai-dat.md](docs/cai-dat.md).

## Cấu trúc

```
├── api/index.py       # điểm vào mỏng cho Vercel (import backend.main:app)
├── backend/           # toàn bộ backend FastAPI
│   ├── main.py        #   tạo app, gom các router
│   ├── dev.py         #   bản chạy local: thêm phục vụ giao diện public/
│   ├── routes/        #   các route (analyze, download, discover, translate, profiles, subtitles, edit, jobs, stt, dub)
│   ├── services/      #   logic nghiệp vụ (yt-dlp, dịch, ffmpeg, nhận dạng giọng nói, lồng tiếng...)
│   ├── schemas.py     #   mô hình dữ liệu của yêu cầu
│   └── config.py      #   hằng số dùng chung
├── run-mac.sh         # chạy local trên macOS bằng một lệnh
├── public/index.html  # Giao diện HTML + JS thuần
├── public/styles.css  # CSS của giao diện
├── public/icons.svg   # biểu tượng nền tảng (Simple Icons, CC0)
├── data/profiles.json # kênh đã lưu (tự tạo, không commit)
├── requirements.txt   # fastapi, yt-dlp (không ghim phiên bản)
├── requirements-local.txt # thêm gói chỉ dùng khi chạy local (edge-tts cho lồng tiếng)
└── vercel.json        # rewrite /api/* -> /api/index, maxDuration 30s
```

## Lưu ý

Điều khoản của YouTube, TikTok, Facebook không cho phép tải nội dung ngoài tính năng chính thức, và video thuộc bản quyền của người đăng. Chỉ dùng cho mục đích cá nhân, nội dung của chính bạn hoặc nội dung được phép tải.

## Tài liệu chi tiết

- [docs/cai-dat.md](docs/cai-dat.md): chạy trên macOS chi tiết và lỗi thường gặp, cài đặt, cookie, deploy, gỡ cài đặt, sự cố thường gặp
- [docs/tinh-nang.md](docs/tinh-nang.md): mô tả từng tính năng
- [docs/api.md](docs/api.md): các endpoint
