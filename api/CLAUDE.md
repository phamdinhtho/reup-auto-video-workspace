# api/

Backend FastAPI chạy như Vercel Python function. Ngữ cảnh chung xem [../CLAUDE.md](../CLAUDE.md).

## File

- `index.py`: toàn bộ backend. Vercel tìm biến `app`, nên không đổi tên biến hay tên file (`vercel.json` rewrite `/api/*` → `/api/index`).

## Các hàm

- `detect_platform(url)`: nhận diện nền tảng theo hostname và là **whitelist chống SSRF**. Trả `None` nếu không hỗ trợ. Mọi endpoint nhận URL phải gọi hàm này trước khi đưa URL cho yt-dlp.
- `analyze_video(url)`: hàm đồng bộ, gọi yt-dlp `extract_info(download=False)`. Luôn chạy qua `run_in_threadpool` để không chặn event loop.
- `api_analyze`: validate → phân tích → trả JSON. Lỗi: 400 (link không hỗ trợ), 422 (yt-dlp lỗi hoặc không có mp4 gộp sẵn).

## Khi sửa

- Thêm nền tảng: thêm vào `PLATFORMS` **và** vào `PLATFORMS` trong `../public/index.html` (bản frontend chỉ để gợi ý UI).
- Giữ format string không có dấu `+` (không có ffmpeg). Trần 1080p nằm ở `MAX_HEIGHT_LIMIT`.
- Giữ `cachedir: False`; hệ thống file của function chỉ ghi được `/tmp`.
- Không đọc/ghi file video trong function, không thêm cookie hay thông tin đăng nhập.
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
