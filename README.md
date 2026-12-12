# AutoReup

Công cụ web: dán link **YouTube / TikTok / Facebook / Douyin / Bilibili** (Kuaishou sắp có), hệ thống nhận diện nền tảng, phân tích bằng yt-dlp, hiển thị độ phân giải tối đa (tải tối đa 1080p) và cung cấp nút **Tải xuống**. FastAPI và HTML nằm chung một repo, chạy trên máy cá nhân.

Ngoài việc tải video, công cụ còn có: khám phá video theo chủ đề (YouTube, Bilibili), lưu kênh để theo dõi, dịch tiêu đề và phụ đề sang tiếng Việt, tạo tên file gạch dưới, và chỉnh sửa video bằng ffmpeg (cần cài ffmpeg) cùng lồng tiếng ra file mp3 theo từng ngôn ngữ.

## Cách hoạt động

```
Trình duyệt ── POST /api/analyze {url} ──► FastAPI (máy bạn)
                                              │ yt-dlp lấy metadata + URL mp4 trực tiếp
◄──────── JSON: platform, max_height, direct_url, proxy_url ─┘
Trình duyệt ── bấm Tải xuống ──► /api/download (server phát lại file từ CDN, đặt đúng tên)
```

Mặc định file đi qua server của bạn để ép tải về với đúng tên. Đặt `PROXY_DOWNLOAD=0` để trình duyệt tải thẳng từ CDN của nền tảng (mở tab mới).

### Đánh đổi

- Chỉ chọn được format **đã gộp sẵn video + audio**. TikTok thường có. YouTube/Facebook thường chỉ gộp sẵn ở 360p–720p, bản 1080p tách riêng hình và tiếng nên không tải trực tiếp được.
- Giao diện hiển thị hai con số: độ phân giải tối đa của video và độ phân giải sẽ tải thực tế (≤ 1080p).
- Link CDN có hạn dùng ngắn, có thể gắn với IP hoặc header lúc phân tích, nên có thể lỗi 403 khi tải.
- YouTube đôi khi hỏi "Sign in to confirm you're not a bot": cấu hình cookie YouTube (xem [docs/cai-dat.md](docs/cai-dat.md)).

### Có ffmpeg thì mở thêm gì

Khi máy có ffmpeg, server xử lý file: dựng video (cắt, ghép hình và tiếng, chèn logo, phụ đề), nhận dạng giọng nói và tạo bản lồng tiếng. Đặt `EDITOR=0` để tắt các tính năng này.

## Yêu cầu cấu hình máy Mac

| Hạng mục | Tối thiểu (tải video) | Khuyến nghị (chỉnh sửa, lồng tiếng) |
|---|---|---|
| Hệ điều hành | macOS 11 Big Sur trở lên | macOS 13 Ventura trở lên |
| Chip | Intel hoặc Apple Silicon (M1/M2/M3/M4) | Apple Silicon (dựng video và nhận dạng giọng nói nhanh hơn rõ rệt) |
| RAM | 4 GB | 8 GB trở lên |
| Ổ đĩa trống | 1 GB (Python, thư viện) | 5 GB trở lên (file video tạm, mô hình nhận dạng giọng nói small ~470 MB hoặc base ~150 MB) |
| Python | 3.10 trở lên (khuyến nghị 3.12 hoặc 3.13) | như cột trái |
| Phần mềm khác | `git` | `git`, `ffmpeg` (kèm `ffprobe`, có bộ lọc `subtitles`/libass nếu muốn đốt phụ đề lên hình), tuỳ chọn `whisper-cpp` |
| Mạng | Cần kết nối Internet ổn định (phân tích link, tải video, dịch, giọng đọc edge-tts) | như cột trái |
| Trình duyệt | Safari, Chrome hoặc Edge bản mới | như cột trái |

Ghi chú:

- Chỉ tải video thì máy rất nhẹ vì file video đi thẳng từ CDN về trình duyệt, không qua server.
- Tab Chỉnh sửa, Lồng tiếng và nhận dạng giọng nói chạy ffmpeg và whisper.cpp ngay trên máy nên cần RAM, CPU và ổ đĩa như cột khuyến nghị. Thiếu `ffmpeg` thì các tab này tự tắt, phần còn lại vẫn dùng bình thường.
- Cổng `8000` phải còn trống (đổi bằng `PORT=9000 ./run-mac.sh`).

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

Script tự tạo môi trường ảo `.venv`, cài thư viện, rồi mở trình duyệt tại **http://127.0.0.1:8000** (trang này tự chuyển sang giao diện `autoreup-web` ở cổng 5173: chạy `npm run dev` trong `autoreup-web` cùng lúc) (dừng bằng `Ctrl + C`). Lần đầu có thể mất vài phút để cài thư viện.

- Script tự tìm Python 3.10+ trên máy và báo rõ nếu không có.
- Không có `ffmpeg` vẫn chạy được, chỉ tab Chỉnh sửa và lồng tiếng bị tắt.
- Đổi cổng: `PORT=9000 ./run-mac.sh`. Báo "permission denied": `chmod +x run-mac.sh`.
- Hãy mở bằng `127.0.0.1`, không dùng `localhost`.
- Chạy thủ công, nhận dạng giọng nói (whisper.cpp), cookie và xử lý lỗi: xem [docs/cai-dat.md](docs/cai-dat.md).

## Chạy thử trên máy (Windows)

Cần **Python 3.10 trở lên** và tuỳ chọn `ffmpeg`. Cài một lần bằng `winget` (có sẵn trên Windows 10/11):

```bat
winget install Python.Python.3.13
winget install Gyan.FFmpeg
```

Rồi bấm đúp `run-windows.bat`, hoặc chạy trong Terminal:

```bat
run-windows.bat
```

Một file chạy cả hai project: script tự tạo `.venv`, cài thư viện, mở API ở cửa sổ đang chạy và giao diện `autoreup-web` (`npm run dev`, lần đầu tự `npm install`; cần Node.js 20+) ở một cửa sổ thu nhỏ, rồi mở trình duyệt khi cả hai sẵn sàng.

**Tắt cả hai:** bấm đúp `stop-windows.bat`. API dừng êm; đang có việc (dựng video, đăng bài...) thì script liệt kê và hỏi lại trước khi tắt. `Ctrl + C` ở cửa sổ `run-windows.bat` chỉ dừng API.

- Đổi cổng: `set "PORT=9000" && run-windows.bat`. Không tự mở trình duyệt: `set "NO_OPEN=1" && run-windows.bat`. Chỉ chạy API: `set "NO_WEB=1" && run-windows.bat`. Đổi cổng giao diện: `WEB_PORT`; `autoreup-web` không nằm cạnh thư mục này: `AUTOREUP_WEB_DIR`. Đã đổi cổng thì đặt đúng `PORT` / `WEB_PORT` đó khi chạy `stop-windows.bat`. Chỉ định Python: `set "PYTHON=py -3.12" && run-windows.bat`.
- Mọi dữ liệu sinh ra khi chạy (kho video, tác vụ, mô hình nhận dạng giọng nói, logo, cấu hình) mặc định nằm ở `data/` trong dự án. Ổ C: ít chỗ thì đặt biến môi trường `DATA_DIR` sang ổ khác. Chỉ cho lần chạy này: `set "DATA_DIR=D:\clipnest-data" && run-windows.bat`. Đặt lâu dài: `setx DATA_DIR D:\clipnest-data` rồi mở lại Terminal. Dữ liệu cũ ở `data/` không tự chuyển; muốn giữ thì chép sang thư mục mới.
- Cài `ffmpeg` xong cần mở lại cửa sổ Terminal để `PATH` có hiệu lực.

## Cấu trúc

```
├── backend/           # toàn bộ backend FastAPI
│   ├── main.py        #   tạo app, gom các router
│   ├── dev.py         #   bản chạy local: chuyển trang chủ sang giao diện autoreup-web
│   ├── <domain>/      #   kiến trúc theo domain: tai_ve, kho_video, giong_noi, phu_de, ai, dung_video, tu_dong_hoa, noi_dung, he_thong, tang
│   │   ├── routes/    #     route mỏng của domain
│   │   ├── models/    #     mô hình pydantic của domain (yêu cầu, tuỳ chọn)
│   │   └── services/  #     logic nghiệp vụ của domain
│   ├── database/      #   cơ sở dữ liệu về một chỗ: database.py (mở kết nối), csdl_chinh / csdl_noi_dung / csdl_lich_tang (dùng SQLModel, thí điểm; mô hình bảng ở models/), luu_tru, dong_bo_firebase
│   └── shared/        #   domain dùng chung, chia thư mục theo loại
│       ├── constants/                  # hằng số cấp hệ thống (môi trường, đường dẫn, công cụ ngoài)
│       ├── tac_vu/                     # hạ tầng tác vụ nền (ffmpeg, sổ job)
│       └── trinh_duyet/                # trình duyệt dùng chung
├── docs/              # tài liệu (mục lục: docs/README.md); docs/memory/ là memory của project
├── tests/             # unittest chia theo domain (tests/<domain>/test_*.py; python -m unittest discover -s tests -t .)
├── tools/             # script phụ trợ (cập nhật yt-dlp...)
├── run-mac.sh         # chạy local trên macOS bằng một lệnh
├── run-windows.bat    # chạy local trên Windows bằng một lệnh (API + giao diện autoreup-web)
├── stop-windows.bat   # tắt cả API lẫn giao diện
├── data/autoreup.db   # cơ sở dữ liệu chính SQLite: kênh đã lưu, quy trình, chỉ mục Kho, lịch, nơi đăng (tự tạo, không commit)
├── data/library/      # Kho: file video đã lưu (tự tạo, không commit)
├── requirements.txt   # fastapi, yt-dlp[default,curl-cffi] (không ghim phiên bản), sqlmodel (thí điểm ở lich_tang.db)
└── requirements-local.txt # thêm gói chỉ dùng khi chạy local (edge-tts cho lồng tiếng...)
```

## Gỡ project (khi chủ sở hữu không dùng nữa)

Chọn phần theo hệ điều hành bạn đã chạy AutoReup.

### macOS

Mọi thứ của dự án nằm trong thư mục này; ngoài ra chỉ có vài gói Homebrew cài kèm. Làm theo thứ tự:

1. **Dừng server**: bấm Ctrl+C ở cửa sổ Terminal đang chạy `./run-mac.sh`.
2. **Sao lưu nếu cần** trước khi xoá, vì xoá thư mục là mất hết: `data/autoreup.db` (kênh đã lưu, quy trình, chỉ mục Kho), `data/edit/` (video đã chỉnh sửa, tự dọn sau 1–6 giờ), `cookies/` (nếu có dùng cookie).
3. **Gỡ các gói Homebrew** (bỏ qua gói nào bạn còn dùng cho việc khác):

   ```bash
   brew uninstall whisper-cpp            # chỉ khi đã cài để nhận dạng giọng nói
   brew uninstall ffmpeg                 # chỉ khi không dùng ffmpeg cho việc khác
   brew autoremove --dry-run             # xem trước các gói phụ thuộc không còn ai cần
   brew autoremove && brew cleanup       # dọn thật sau khi đã xem danh sách
   ```

   `brew autoremove` có thể xoá cả gói bạn từng cài riêng mà không gói nào khác dùng, nên hãy xem kết quả của `--dry-run` trước. Python và git thường là của máy, không cần gỡ.
4. **Xoá thư mục dự án**: `rm -rf <đường dẫn tới thư mục này>`. Lệnh này xoá luôn `.venv/` (thư viện Python, gồm yt-dlp và edge-tts), `data/` (kể cả mô hình nhận dạng giọng nói `data/models`, 150–470 MB) và `cookies/`.
5. **Nếu từng đẩy lên GitHub**: xoá hoặc lưu trữ (archive) kho mã ở trang Settings của kho đó. Bước này không tự làm được từ máy.
6. **Nếu từng dùng cookie**: cookie là quyền đăng nhập, nên hãy đăng xuất tài khoản phụ đã dùng ở trình duyệt đã xuất cookie (hoặc đổi mật khẩu) để cookie cũ hết hiệu lực.
7. **Nếu từng đặt khoá API** (`TRANSLATE_API_KEY`, `TRANSCRIBE_API_KEY`) trong biến môi trường hoặc file cấu hình shell (`~/.zshrc`...): xoá các dòng đó và thu hồi khoá ở trang của nhà cung cấp.

Không còn gì khác cần gỡ: AutoReup không cài dịch vụ nền và không tự chạy khi khởi động. Chỉ có file tạm trong `/tmp` (bản cookie tạm `cookies_*.txt`, file xử lý giọng nói), macOS tự dọn khi khởi động lại. Chi tiết gỡ riêng phần lồng tiếng xem [docs/cai-dat.md](docs/cai-dat.md).

### Windows

Mọi thứ của dự án nằm trong thư mục này (và thư mục `DATA_DIR` nếu bạn đã đặt); ngoài ra chỉ có vài công cụ cài bằng `winget` và các biến môi trường bạn tự đặt. AutoReup không cài dịch vụ nền, không tạo tác vụ định kỳ, không ghi registry và không tự chạy khi khởi động Windows trừ khi bạn tự đặt shortcut vào thư mục Startup (`run-windows.bat` chỉ thêm `PATH` cho riêng cửa sổ đang chạy). Mở **PowerShell** và làm theo thứ tự:

1. **Dừng server**: chạy `stop-windows.bat` (tắt cả API lẫn giao diện). Nếu đã đặt tự chạy cùng Windows: `Win + R` → `shell:startup` rồi xoá shortcut `AutoReup`. Nếu cổng vẫn bị giữ: `netstat -ano | findstr :8000` rồi `taskkill /PID <PID> /F`.
2. **Xem dữ liệu nằm ở đâu và sao lưu nếu cần** trước khi xoá, vì xoá là mất hết:

   ```powershell
   $env:DATA_DIR                                         # trống = thư mục data\ trong dự án
   [Environment]::GetEnvironmentVariable("DATA_DIR", "User")   # giá trị đã đặt lâu dài bằng setx (nếu có)
   ```

   Cần giữ gì thì chép ra trước: `library\` (video đã lưu là file mp4 thường, xếp `<Nền tảng>\<Kênh>\<tiêu đề>.mp4`), `autoreup.db` (kênh đã lưu, quy trình theo lịch, chỉ mục Kho; SQLite) trong thư mục dữ liệu, và `cookies\` (luôn nằm trong dự án, nếu có dùng cookie).
3. **Studio (chỉ khi từng bật)**: gửi sang Studio là tuỳ chọn của từng quy trình; chưa từng bật thì bỏ qua bước này. Nếu đã gửi, các video đó nằm trong hộp thư của page ở Studio (dự án riêng), gỡ AutoReup không xoá chúng; muốn xoá thì làm ở Studio.
4. **Gỡ công cụ cài bằng winget** (bỏ qua cái nào bạn còn dùng cho việc khác):

   ```powershell
   winget uninstall --id Gyan.FFmpeg -e            # chỉ khi đã cài ffmpeg cho tab Chỉnh sửa và lồng tiếng
   winget uninstall --id Python.Python.3.13 -e     # chỉ khi không dùng Python cho việc khác
   ```

   Nếu từng cài ffmpeg bằng `--location` sang thư mục riêng (ví dụ `D:\Tools\ffmpeg`), kiểm tra thư mục đó sau khi gỡ và xoá phần còn sót. whisper.cpp (nếu từng tải thủ công) không có trình gỡ: xoá `whisper-cli.exe` cùng các file `.dll` đi kèm ở thư mục bạn đã đặt; nếu từng thêm thư mục đó vào `PATH` thì gỡ dòng đó: `rundll32 sysdm.cpl,EditEnvironmentVariables` rồi sửa `Path` của tài khoản.
5. **Xoá file tạm**: bản cookie tạm `cookies_*.txt` ở `%TEMP%` chứa cookie đăng nhập dạng văn bản và Windows **không** tự dọn:

   ```powershell
   Remove-Item "$env:TEMP\cookies_*.txt" -ErrorAction SilentlyContinue
   ```
6. **Xoá biến môi trường bạn đã đặt**. Xem trước biến nào còn (chỉ in tên, không in giá trị), rồi xoá từng biến:

   ```powershell
   [Environment]::GetEnvironmentVariables("User").Keys | Where-Object { $_ -match '^(DATA_DIR|LIBRARY|EDIT_DIR|PROFILES_FILE|SCHEDULE_FILE|WORKFLOWS_FILE|STUDIO_|TRANSLATE_|TRANSCRIBE_|COOKIES_|CLAUDE_BIN|WHISPER_|YTDLP_|PROXY_DOWNLOAD|DUB_)' }
   [Environment]::SetEnvironmentVariable("DATA_DIR", $null, "User")      # lặp lại cho từng tên ở trên
   ```

   Cửa sổ Terminal đang mở vẫn giữ giá trị cũ cho tới khi mở lại.
7. **Xoá thư mục dự án** và thư mục `DATA_DIR` nếu nằm ngoài dự án (đã sao lưu ở bước 2):

   ```powershell
   Remove-Item -Recurse -Force "<đường dẫn tới thư mục này>"
   Remove-Item -Recurse -Force "<giá trị DATA_DIR>"      # chỉ khi có đặt DATA_DIR
   ```

   Lệnh đầu xoá luôn `.venv\` (thư viện Python, gồm yt-dlp và edge-tts), `data\` (kể cả mô hình nhận dạng giọng nói `data\models`, 150–470 MB) và `cookies\`. Báo "đang được sử dụng" thì kiểm tra lại bước 1.
8. **Nếu từng đẩy lên GitHub**: xoá hoặc lưu trữ (archive) kho mã ở trang Settings của kho đó. Bước này không tự làm được từ máy.
9. **Nếu từng dùng cookie**: cookie là quyền đăng nhập, nên hãy đăng xuất tài khoản phụ đã dùng ở trình duyệt đã xuất cookie (hoặc đổi mật khẩu) để cookie cũ hết hiệu lực.
10. **Nếu từng đặt khoá API** (`TRANSLATE_API_KEY`, `TRANSCRIBE_API_KEY` ở bước 6, hoặc nhập trong hộp Cài đặt, lưu ở `translate.json` trong thư mục dữ liệu và bị xoá ở bước 7): thu hồi khoá ở trang của nhà cung cấp.

Không còn gì khác cần gỡ.
## Lưu ý

Điều khoản của YouTube, TikTok, Facebook không cho phép tải nội dung ngoài tính năng chính thức, và video thuộc bản quyền của người đăng. Chỉ dùng cho mục đích cá nhân, nội dung của chính bạn hoặc nội dung được phép tải.

## Tài liệu chi tiết

Mục lục đầy đủ ở [docs/README.md](docs/README.md).

- [docs/cai-dat.md](docs/cai-dat.md): chạy trên macOS và Windows, lỗi thường gặp khi chạy, cookie, gỡ các thành phần của lồng tiếng, sự cố thường gặp
- [docs/tinh-nang.md](docs/tinh-nang.md): mô tả từng tính năng
- [docs/quy-trinh-chuan.md](docs/quy-trinh-chuan.md): quy trình chuẩn (danh sách công đoạn, chữ ký "cần làm lại", cách thêm một công đoạn)
- [docs/api.md](docs/api.md): các endpoint
- [docs/kien-truc-3-tang.md](docs/kien-truc-3-tang.md): ba tầng (Lưu trữ, Xử lý video, Studio) và cơ sở dữ liệu
- [docs/chua-lam.md](docs/chua-lam.md): việc đã cân nhắc nhưng chưa làm (OCR phụ đề cứng và các việc còn lại), kèm lý do
