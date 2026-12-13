# MEMORY.md — AutoReup

Mục lục memory của project. Memory lưu trong repo (không dùng `~/.claude/projects/.../memory`): chỉ giữ quyết định đã chốt với người dùng, giới hạn đã đo, "đừng làm X" và bẫy. Chi tiết cách làm nằm ở [AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md) (cộng `AGENTS.md` của từng module ở `backend/<module>/`) và [docs/](docs/README.md); quy ước giao diện ở `autoreup-web/AGENTS.md`. Khi memory mâu thuẫn với phần mô tả cách làm thì theo memory.

**Cách dùng:** file này được nạp vào mọi phiên nên chỉ giữ quy tắc luôn áp dụng và mục lục. Trước khi sửa một mảng, **đọc file chủ đề tương ứng ở `docs/memory/`**. Ghi mục mới vào cuối file chủ đề phù hợp (không thêm vào file này), giữ ngắn, nêu lý do (Why) và cách áp dụng (How to apply), ghi ngày `dd/mm/yyyy`. Mục đã bị thay thế hay gỡ code thì rút gọn thành vài dòng "đã thay bằng X, đừng làm lại", đừng giữ nhật ký chi tiết. Bản cũ nằm trong lịch sử git.

## Quy tắc luôn áp dụng

- **Tự commit khi xong:** làm xong và đã tự kiểm tra một thay đổi thì tự `git commit` (thông điệp tiếng Việt, `git add` đúng file liên quan, không gộp việc khác chưa xong), không hỏi lại. Không tự `git push`.
- **Làm đến đâu lưu đến đó:** việc dài chia được thành đơn vị (lô dịch, lần hỏi AI, từng dòng) phải lưu TỪNG đơn vị ngay khi xong; xem [docs/luu-giua-chung.md](docs/luu-giua-chung.md).
- **Chạy local, không Vercel;** Windows, phần mềm cài thêm ở `D:\Tools\...`, dữ liệu lớn qua `DATA_DIR`.
- **Kiểm thử an toàn:** dùng bản app cách ly (`DATA_DIR` tạm, cổng khác 8000, tắt các bộ hẹn giờ) vì app thật có thể tự ĐĂNG CÔNG KHAI; không đọc `data/` (lấy dữ liệu qua API); chạy test với `DATA_DIR` tạm và `PYTHONUTF8=1`; test nào chạm AI/thumbnail phải vá cả Gemini LẪN Meta AI. Sửa file backend khi có lần chạy đang diễn ra sẽ cắt nó (server `--reload`): kiểm `GET /api/activity` trước. Chi tiết ở [cach-lam-viec.md](docs/memory/cach-lam-viec.md).
- **Không bao giờ** ghi key/cookie người dùng dán trong chat vào file, memory hay commit. Đăng công khai khó thu hồi: chỉ đăng thật khi người dùng cho phép ĐÚNG video và nơi đăng.
- **Giao diện:** là project `autoreup-web` (React, màu chính xanh dương của logo, quy ước ở `autoreup-web/AGENTS.md`); giao diện cũ `public/` đã gỡ 26/11/2026, tên file `public/js/...` còn trong `docs/memory/` là lịch sử.

## Mục lục chủ đề

| File | Nội dung |
|---|---|
| [cach-lam-viec.md](docs/memory/cach-lam-viec.md) | Sở thích và quy tắc làm việc, kiểm thử an toàn, giao diện chung |
| [tai-video-va-kho.md](docs/memory/tai-video-va-kho.md) | Bilibili 412 / YouTube / TikTok / Douyin, giới hạn tải, Kho, loại bỏ video khỏi Kho |
| [long-tieng-phu-de-anh-bia.md](docs/memory/long-tieng-phu-de-anh-bia.md) | Pipeline lồng tiếng, giọng đọc, phụ đề cứng (OCR), ảnh bìa và prompt thumbnail, giọng biểu cảm |
| [ai-web-va-dich.md](docs/memory/ai-web-va-dich.md) | Claude Code CLI (hạn mức gói, đứng đầu chuỗi dịch) / Grok / Qwen / Meta AI / ChatGPT / DeepSeek, trình duyệt chung, lỗi AI web chat, dịch theo lô, độ phủ lời gốc |
| [csdl-va-ba-tang.md](docs/memory/csdl-va-ba-tang.md) | SQLite là CSDL chính (Firebase đã thay), ba tầng, series, cột trạng thái ở `ban_ghi` |
| [dang-bai-va-studio.md](docs/memory/dang-bai-va-studio.md) | Đăng bằng trình duyệt thật, gửi Studio, reup bài đăng, tab Nội dung, cổng vào hàng chờ Studio |
| [chinh-sua-tu-dong.md](docs/memory/chinh-sua-tu-dong.md) | Che theo vật thể / theo nội dung / ở góc, crop, logo, watermark, thứ tự dựng |
| [quan-ly-quy-trinh.md](docs/memory/quan-ly-quy-trinh.md) | Chạy song song, bước con, chạy lại, xoá thành phẩm, dọn Hoàn thành, ghi công, chia video dài, dây chuyền chỉ nhận link thêm tay |
| [toi-uu-quy-trinh.md](docs/memory/toi-uu-quy-trinh.md) | Số liệu thời gian thật, mô hình CPU / chờ mạng, hạng mục tối ưu đã làm và việc còn mở |
| [giao-dien.md](docs/memory/giao-dien.md) | Các đợt thiết kế lại giao diện, rà UI/UX, quyết định về bản điện thoại |

## Cấu trúc tài liệu của repo

- `AGENTS.md` là nội dung chính của mỗi thư mục có tài liệu cho agent (gốc, `backend/`, từng module `backend/<module>/`); `CLAUDE.md` cùng thư mục chỉ chứa `@AGENTS.md`. Đừng viết nội dung vào `CLAUDE.md`.
- **Backend mỗi module một `AGENTS.md` (09/12/2026, người dùng: "backend mỗi module là 1 file AGENTS.md ví dụ trong backend/ai/AGENTS.md"):** `backend/AGENTS.md` chỉ giữ cấu trúc và quy ước chung; thành phần, hàm, bẫy của một module ghi vào `backend/<module>/AGENTS.md` (10 domain, `database/`, `shared/`). Mục chạm nhiều module đặt ở module chứa hàm chính, không chép sang nhiều file. Thêm module mới thì tạo kèm `AGENTS.md` + `CLAUDE.md` (`@AGENTS.md`) và thêm một dòng vào bảng ở `backend/AGENTS.md`. **Why:** file chung đã 205 KB; Claude Code nạp `CLAUDE.md` của thư mục đang làm việc, tách theo module thì chỉ nạp phần cần.
- `docs/` là tài liệu cho người dùng và người bảo trì (tính năng, API, cài đặt, kiến trúc); [docs/README.md](docs/README.md) là mục lục. `docs/chua-lam.md` giữ việc đã cân nhắc nhưng chưa làm, kèm điều kiện để làm lại.
- Tài liệu kế hoạch (lộ trình, plan) chỉ tồn tại khi còn việc: làm xong thì chuyển phần giá trị lâu dài (số liệu, bẫy, "đừng làm X") vào `docs/memory/`, việc còn mở vào `docs/chua-lam.md`, rồi XOÁ file kế hoạch (người dùng yêu cầu 14/11/2026, lộ trình tối ưu quy trình là ví dụ đầu tiên).
- Tài liệu phải khớp code: mỗi tên file, hàm, endpoint nhắc trong tài liệu phải còn tồn tại; gỡ code thì sửa hay xoá phần tài liệu nhắc tới nó cùng lúc.
