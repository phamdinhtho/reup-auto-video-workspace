# AGENTS.md

`reup-auto-video-workspace` là **MỘT repo git duy nhất** (từ 26/12/2026) chứa cả backend, giao diện và Docker. `autoreup/` và `autoreup-web/` là thư mục thường, không còn repo riêng. Riêng `social-content-studio/` (nếu có trên máy) vẫn là repo độc lập và bị `.gitignore`.

| Thư mục | Repo cũ | Là gì |
|---|---|---|
| `autoreup/` | `phamdinhtho/video-tool-workspace` | AutoReup: tool tải video YouTube / TikTok / Facebook / Douyin / Bilibili, kèm kho video, chỉnh sửa, lồng tiếng, quy trình theo lịch. Backend FastAPI (chỉ API; giao diện cũ `public/` đã gỡ 26/11/2026, mở cổng 8000 thì tự chuyển sang `autoreup-web`), chỉ chạy local. |
| `autoreup-web/` | `phamdinhtho/autoreup-web` | Giao diện React (Vite + TypeScript) của AutoReup: trung tâm điều hành dây chuyền tự động khép kín. Không có backend: gọi API của `autoreup/` qua proxy `/api` → `127.0.0.1:8000`, không import code hay đọc file của `autoreup/`. |
| `social-content-studio/` | `phamdinhtho/fb-page-studio` | Studio: đăng nội dung AutoReup gửi sang lên Facebook / YouTube và quản lý bài đã đăng (xem, sửa, xoá). Mỗi Page / kênh là một nơi đăng trong `khong-gian/<slug>/`, code ở `core/`. Chạy local, không thư viện ngoài. |

## Cách làm việc

- Trước khi sửa trong một project, **đọc `AGENTS.md` và `MEMORY.md` của chính project đó** (`autoreup/AGENTS.md`, `autoreup/MEMORY.md`; `autoreup-web/AGENTS.md`, `autoreup-web/MEMORY.md`; `social-content-studio/AGENTS.md`, `social-content-studio/MEMORY.md`). Ràng buộc kiến trúc và bảo mật nằm ở đó, không lặp lại ở đây.
- Commit chung một repo ở thư mục gốc; thay đổi API kèm giao diện thì để chung một commit. Không `git push` nếu người dùng chưa bảo.
- Ngôn ngữ giao diện, thông báo lỗi, comment và commit: tiếng Việt.
- Không đọc, in hay commit giá trị cookie, token, file `.env`, thư mục `cookies/`, `data/`.
- Chạy bằng Docker: `docker compose up -d --build` ở gốc, xem [docker/README.md](docker/README.md). File mới mà image cần thì thêm vào `.dockerignore` (mặc định bỏ hết).
- Các project độc lập về code: không import chéo, không giả định đường dẫn của project kia. `autoreup-web` chỉ nói chuyện với `autoreup` qua HTTP API (hợp đồng API do `autoreup` quyết định).

## Memory

Memory lưu **trong repo**, không lưu trong `~/.claude/projects/`: `MEMORY.md` của từng project (và file chung bên dưới). Riêng `autoreup/`, `MEMORY.md` chỉ là mục lục kèm quy tắc luôn áp dụng, chi tiết theo chủ đề ở `autoreup/docs/memory/` (đọc file chủ đề trước khi sửa mảng tương ứng). Ghi mục mới vào memory của project đang làm việc; chuyện liên quan cả workspace thì ghi vào file này.

@MEMORY.md
