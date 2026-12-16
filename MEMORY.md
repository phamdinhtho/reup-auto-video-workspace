# MEMORY.md — workspace chung

Memory ở cấp workspace (áp dụng cho cả `autoreup/` và `social-content-studio/`). Memory riêng từng project nằm ở `MEMORY.md` trong thư mục project đó. Ghi thêm mục mới vào cuối, giữ ngắn, nêu lý do và cách áp dụng.

## Memory lưu trong file của project, không lưu ngầm

Người dùng muốn memory nằm trong các file `MEMORY.md` của project (có thể xem, sửa, commit), không lưu ngầm trong cache `~/.claude/projects/.../memory`.

- **Why:** cache ngầm gắn với đường dẫn thư mục nên mất khi đổi tên/di chuyển workspace (đã gặp khi chuyển `video-tool-workspace` → `reup-auto-video-workspace/autoreup`), và người dùng không nhìn thấy được.
- **How to apply:** đọc `MEMORY.md` của project trước khi làm; ghi memory mới vào đúng file đó. Không tạo file trong `~/.claude/projects/*/memory`.

## Cấu trúc workspace

Thư mục gốc có repo git riêng nhưng chỉ theo dõi các file ngữ cảnh chung (README, CLAUDE, AGENTS, MEMORY); `autoreup/`, `autoreup-web/` (từ 26/11/2026) và `social-content-studio/` là các repo riêng, bị `.gitignore` ở gốc. Không gộp code hay commit của project vào repo gốc; commit file ngữ cảnh chung từ thư mục gốc, code từ trong từng project. (Đối chiếu với `.git` và lịch sử commit thật 14/11/2026: câu cũ "gốc không phải repo git" là sai.)

- **Why:** hai project khác nhau hoàn toàn (tool tải video và xưởng đăng bài lên Facebook / YouTube), người dùng gom vào một workspace chỉ để tiện làm việc.
- **How to apply:** chạy git và lệnh chạy app từ bên trong thư mục từng project.

## Điều khiển trình duyệt bằng Claude in Chrome

Trình duyệt của người dùng là Microsoft Edge, kết nối với Claude in Chrome dưới tên **"Personal"**. Trình duyệt tên **"THUYLINH"** cũng đang kết nối nhưng là của người khác (10/2026, từng bị điều khiển nhầm, người dùng đã báo).

- **Why:** có hai trình duyệt cùng kết nối vào một tài khoản; chọn nhầm sẽ thao tác trên máy/profile của người khác, và Studio ở đó báo "không có quyền xem trang này".
- **How to apply:** khi `tabs_context_mcp` báo nhiều trình duyệt thì hỏi người dùng, rồi `select_browser` đúng "Personal" (dùng `list_connected_browsers` để lấy `deviceId`, tên hiển thị có thể là "Browser 1"). Không bao giờ chọn "THUYLINH". `run-windows.bat` tự mở trình duyệt mặc định của Windows, nên đặt `NO_OPEN=1` rồi tự mở `http://127.0.0.1:8000` bằng tool điều khiển.
- **Tên "Browser 1/2" không đủ để biết cái nào là máy này (02/11/2026):** cả hai đều báo `isLocal: true` (chỉ là gợi ý yếu: cùng hệ điều hành). Người dùng chọn "Browser 1" nhưng tab mở `http://127.0.0.1:8000` ra `chrome-error://chromewebdata/`, tức trình duyệt đó KHÔNG thấy server trên máy này (nhiều khả năng là máy khác, có thể là "THUYLINH") hoặc người dùng chọn nhầm. Lần sau: ngay sau `select_browser` hãy mở `http://127.0.0.1:8000` làm phép thử, thấy lỗi thì dừng, đóng tab đã mở, báo người dùng và KHÔNG điều khiển thêm gì trên trình duyệt đó. Muốn xem giao diện mà không chắc trình duyệt nào: dùng bản app cách ly + Edge ẩn riêng qua CDP (xem `autoreup/MEMORY.md`, mục Reup bài đăng).

## Giao diện AutoReup tách thành `autoreup-web/` (React), đặt CẠNH `autoreup/` (26/11/2026)

Người dùng: "nâng cấp giao diện autoreup chuyên nghiệp ... quy trình tự động khép kín ... có thể tách giao diện ra làm autoreup-web", rồi "dùng công nghệ react". `autoreup-web/` là repo riêng (Vite + React + TypeScript), chỉ gọi API của AutoReup qua proxy `/api` → `127.0.0.1:8000`; ban đầu giao diện cũ `autoreup/public/` chạy song song, tới cuối ngày đã chuyển hết tính năng và GỠ hẳn `public/` (người dùng: "vậy xóa giao diện cũ"), nên giờ `autoreup-web` là giao diện duy nhất: AutoReup (API) phải đang chạy, khi đó chỉ cần `npm run dev` ở `autoreup-web` (`.env` / `AUTOREUP_API` chỉ khi API ở địa chỉ khác).

- **Why đặt cạnh mà không đặt trong `autoreup/`:** server `--reload` của AutoReup theo dõi cả thư mục `autoreup/` và từng cắt ngang quy trình đang chạy; `node_modules` trong đó sẽ làm nặng bộ theo dõi và dễ gây khởi động lại.
- **How to apply:** `autoreup\run-windows.bat` bật cả API lẫn giao diện, `autoreup\stop-windows.bat` tắt cả hai (12/12/2026, người dùng: "tôi muốn chạy 1 file run cả 2 source luôn"). Chạy riêng giao diện: API đang chạy rồi `npm run dev` trong `autoreup-web` (cổng 5173; `.env` chỉ khi API ở địa chỉ khác). Sửa hiển thị thì sửa `autoreup-web/`; logic, dữ liệu, API mới thì sửa `autoreup/` (rồi cập nhật `autoreup-web/src/api/types.ts`). Kiểm giao diện trên dữ liệu thật bằng `AUTOREUP_READONLY=1` (proxy chặn mọi thao tác ghi). Chi tiết ở `autoreup-web/MEMORY.md`.

## Việc đăng của dây chuyền KHÔNG cần project Studio (16/12/2026)

Thư mục `social-content-studio/` không còn trên máy (không thấy ở `D:\` lẫn `C:\Users\Admin`, cổng 8787 tắt), dù bảng ở `AGENTS.md` vẫn liệt kê. Việc «Đăng thành phẩm» của tầng Studio trong AutoReup đăng bằng trình duyệt thật, nơi đăng lưu ngay trong AutoReup (`GET /api/dang` → `dich`, mã dùng cho `tham_so.dich_ids`); `/api/studio` báo không kết nối được thì cũng không sao.

- **Why:** lần tạo dây chuyền «哈哈看劇2» suýt dừng lại chờ người dùng bật Studio, trong khi "哈哈看劇2" thật ra là tên một nơi đăng YouTube đã lưu.
- **How to apply:** người dùng nói tên kênh khi tạo dây chuyền thì tra cả Kênh đã lưu (`/api/profiles`, kênh NGUỒN) lẫn nơi đăng (`/api/dang`, kênh ĐÍCH) trước khi hỏi lại.
