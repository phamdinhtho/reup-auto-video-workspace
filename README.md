# reup-auto-video-workspace

Workspace chứa ba project độc lập, mỗi project là một repo git riêng:

- [autoreup/](autoreup/): AutoReup, tool tải, lưu kho, chỉnh sửa và lồng tiếng video (YouTube / TikTok / Facebook / Douyin / Bilibili). Chạy local: `cd autoreup && ./run-mac.sh` (Windows: `run-windows.bat`).
- [autoreup-web/](autoreup-web/): giao diện React của AutoReup, trung tâm điều hành dây chuyền tự động khép kín (lấy video → xử lý → đăng → dọn kho). Chỉ gọi API của AutoReup. Khi AutoReup đang chạy: `cd autoreup-web && npm run dev` → http://127.0.0.1:5173.
- [social-content-studio/](social-content-studio/): xưởng nội dung mạng xã hội, hiện dùng cho Facebook Page (repo GitHub: `fb-page-studio`), mỗi page một không gian riêng, code dùng chung ở `core/`.

Ngữ cảnh cho agent: [CLAUDE.md](CLAUDE.md) → [AGENTS.md](AGENTS.md) → [MEMORY.md](MEMORY.md).
