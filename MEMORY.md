# MEMORY.md — workspace chung

Memory ở cấp workspace (áp dụng cho cả `clipnest/` và `social-content-studio/`). Memory riêng từng project nằm ở `MEMORY.md` trong thư mục project đó. Ghi thêm mục mới vào cuối, giữ ngắn, nêu lý do và cách áp dụng.

## Memory lưu trong file của project, không lưu ngầm

Người dùng muốn memory nằm trong các file `MEMORY.md` của project (có thể xem, sửa, commit), không lưu ngầm trong cache `~/.claude/projects/.../memory`.

- **Why:** cache ngầm gắn với đường dẫn thư mục nên mất khi đổi tên/di chuyển workspace (đã gặp khi chuyển `video-tool-workspace` → `reup-auto-video-workspace/clipnest`), và người dùng không nhìn thấy được.
- **How to apply:** đọc `MEMORY.md` của project trước khi làm; ghi memory mới vào đúng file đó. Không tạo file trong `~/.claude/projects/*/memory`.

## Cấu trúc workspace

Thư mục gốc không phải repo git; `clipnest/` và `social-content-studio/` là hai repo riêng. Không gộp commit hay chạy git ở gốc.

- **Why:** hai project khác nhau hoàn toàn (tool tải video và xưởng đăng bài lên Facebook / YouTube), người dùng gom vào một workspace chỉ để tiện làm việc.
- **How to apply:** chạy git và lệnh chạy app từ bên trong thư mục từng project.
