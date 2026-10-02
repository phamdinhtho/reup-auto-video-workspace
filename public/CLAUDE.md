# public/

Giao diện tĩnh, Vercel phục vụ trực tiếp (`index.html` ở đường dẫn `/`). Ngữ cảnh chung xem [../CLAUDE.md](../CLAUDE.md).

## File

- `index.html`: HTML + CSS + JS thuần trong **một file**, không build, không framework, không thư viện ngoài.

## Cấu trúc JS

- `detectPlatform`: chỉ để gợi ý UI. Danh sách domain phải khớp `PLATFORMS` trong `../api/index.py`; server mới là nơi quyết định.
- `analyze()` gọi `POST /api/analyze` (đường dẫn tương đối, cùng domain), `render(data)` đổ dữ liệu ra màn hình.
- Có hai tab: "Dán link" và "Khám phá" (`showTab`). `discover()` gọi `GET /api/discover`, `renderDiscover()` dựng lưới video; bấm một video thì điền link, chuyển về tab "Dán link" và gọi `analyze()`. `REGION_PLATFORMS` ở frontend chỉ để hiển thị danh sách nền tảng theo khu vực, phải khớp backend.
- Lịch sử gần đây lưu ở `localStorage` (khoá `video-tool-history`, tối đa 8 mục).

## Khi sửa

- Dữ liệu từ server (tiêu đề, thumbnail, URL) chỉ gán bằng `textContent` hoặc thuộc tính, **không dùng `innerHTML`**.
- `localStorage` và `navigator.clipboard` luôn bọc try/catch; trang phải chạy được khi chúng không dùng được.
- Màu dùng biến CSS ở `:root`, có bản dark mode trong `@media (prefers-color-scheme: dark)`. Không hard-code màu mới ngoài hệ biến.
- Giữ layout dùng được ở màn hình điện thoại (breakpoint 480px).
- Nút Tải xuống là link tới CDN khác domain nên thuộc tính `download` bị bỏ qua; giữ dòng gợi ý "Lưu video". Không thể `fetch` blob vì CDN không bật CORS.
- Ảnh thumbnail dùng `referrerpolicy="no-referrer"` và có fallback khi lỗi; giữ lại.
- Trường response đổi tên ở backend thì sửa `render()` tương ứng.
- Chữ giao diện bằng tiếng Việt.

## Kiểm tra

Mở bằng `vercel dev` (cần API), hoặc mở file trực tiếp để xem giao diện (phân tích sẽ lỗi vì không có `/api`). Kiểm tra cả sáng/tối và màn hình hẹp.
