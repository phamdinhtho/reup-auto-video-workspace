# reup-auto-video-workspace

AutoReup trong một repo: backend, giao diện và Docker.

**Cài trên máy mới (Docker):** `docker compose up -d --build` rồi mở http://127.0.0.1:5273. Chi tiết: [docker/README.md](docker/README.md).

- [autoreup/](autoreup/): AutoReup, tool tải, lưu kho, chỉnh sửa và lồng tiếng video (YouTube / TikTok / Facebook / Douyin / Bilibili). Chạy local: `cd autoreup && ./run-mac.sh`. Windows: `autoreup\run-windows.bat` bật cả API lẫn giao diện `autoreup-web`, `autoreup\stop-windows.bat` tắt cả hai.
- [autoreup-web/](autoreup-web/): giao diện React của AutoReup, trung tâm điều hành dây chuyền tự động khép kín (lấy video → xử lý → đăng → dọn kho). Chỉ gọi API của AutoReup. Chạy riêng khi AutoReup đang chạy: `cd autoreup-web && npm run dev` → http://127.0.0.1:5173.
- [docker/](docker/) và [compose.yaml](compose.yaml): chạy cả hai bằng Docker.
- `social-content-studio/` (repo riêng, không nằm trong repo này): xưởng nội dung mạng xã hội, hiện dùng cho Facebook Page (repo GitHub: `fb-page-studio`), mỗi page một không gian riêng, code dùng chung ở `core/`.

Ngữ cảnh cho agent: [CLAUDE.md](CLAUDE.md) → [AGENTS.md](AGENTS.md) → [MEMORY.md](MEMORY.md).
