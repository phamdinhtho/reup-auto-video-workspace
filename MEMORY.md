# MEMORY.md — autoreup-web

Quyết định đã chốt, giới hạn đã đo và bẫy. Ghi mục mới vào cuối, giữ ngắn, nêu Why / How to apply, ngày `dd/mm/yyyy`.

## Tách giao diện thành project React riêng (26/11/2026)

Người dùng: "nâng cấp giao diện autoreup chuyên nghiệp và xịn nhất với quy trình tự động khép kín ... có thể tách giao diện ra làm autoreup-web", rồi "dùng công nghệ react".
- **Đã làm:** project `autoreup-web/` NẰM CẠNH `autoreup/` trong workspace (repo git riêng), Vite + React 19 + TypeScript + TanStack Query + Tailwind 4. Gọi API AutoReup qua proxy của Vite, KHÔNG sửa backend. Giao diện cũ `autoreup/public/` giữ nguyên và vẫn chạy ở cổng 8000; trang chưa chuyển thì mở trang cũ ở tab mới.
- **Why đặt cạnh, không đặt trong `autoreup/`:** server `--reload` của AutoReup theo dõi cả thư mục `autoreup/` (mọi file .py, đã cắt quy trình đang chạy nhiều lần); `node_modules` có cả file .py và hàng chục nghìn file làm bộ theo dõi nặng và dễ khởi động lại server. Đặt cạnh cũng khớp quy tắc workspace "mỗi project một repo, không import chéo".
- **Why React đổi quyết định cũ "không framework":** quyết định cũ (không React) áp cho `autoreup/public/` và cho việc chép mẫu VietFlow; người dùng chọn React cho giao diện mới này. Đừng đưa React vào `autoreup/public/`.
- **Phạm vi đợt 1:** 7 trang quản trị/điều phối (Trung tâm điều hành, Dây chuyền khép kín, Việc lịch, Kết quả video, Kho, Đăng & nơi đăng, AI & hệ thống) + trình "Khép kín dây chuyền". Chưa chuyển: tải video, khám phá, kênh đã lưu, cấu hình quy trình (form `waEditPanel` rất lớn), chạy thủ công, chỉnh sửa video, Reels, Nội dung, AI dịch, kiểm tra tính năng, nhật ký.
- **How to apply:** thêm trang mới thì đọc API thật trước (GET qua proxy chỉ đọc), thêm kiểu vào `types.ts`; tính năng nghiệp vụ mới thuộc về `autoreup/` (backend), project này chỉ hiển thị.

## "Khép kín dây chuyền" (26/11/2026)

Trình `features/KhepKin.tsx` dựng danh sách việc cần làm TỪ chẩn đoán của server (`/api/tang/dieu-phoi`: `hanh_dong` kiểu `tao_viec` / `sua_viec`, việc đang tắt của từng khâu), cộng hai thứ server không gợi ý: việc `chay_quy_trinh` (khi khâu Xử lý chưa tự động: mỗi 2 giờ, khung đêm 22h–6h, giữ 2 thành phẩm) và việc `don_hoan_thanh` (dọn sau 7 ngày, 03:00) khi chưa có việc dọn nào bật.
- **Mặc định:** việc lấy video / xử lý / dọn kho tạo ra BẬT (người dùng bỏ tick được), việc ĐĂNG CÔNG KHAI tạo ra TẮT, bật thì phải gõ `ĐĂNG`. Khung giờ theo gợi ý từng tầng (`KHUNG_GOI_Y`, giống `TG_KHUNG_GOI_Y` của giao diện cũ).
- **Why:** quy tắc của AutoReup "đăng công khai không bao giờ tự bật"; các việc khác không công khai và tắt được ngay.

## Cách kiểm đã dùng và bẫy (26/11/2026)

- Dev server chỉ đọc `AUTOREUP_READONLY=1 WEB_PORT=5174 npx vite` + Edge ẩn qua CDP (script `chup.mjs`, `tuongtac.mjs` ở thư mục tạm của phiên, không lưu trong repo): 7 trang × tối/sáng × 1280/1536px, không lỗi console, không tràn ngang; thử mở ngăn chi tiết, trình Khép kín, hộp tạo việc, hộp xác nhận đăng công khai (thao tác ghi đều bị proxy trả 403 như mong muốn).
- **Bẫy Git Bash:** tham số dạng `/day-chuyen` bị đổi thành `C:/Program Files/Git/day-chuyen`; đặt `MSYS_NO_PATHCONV=1` khi truyền route cho script.
- **Bẫy kịch bản CDP:** hai cú `click()` trong CÙNG một lần `Runtime.evaluate` thì cú thứ hai chạy với closure cũ của React (state chưa vẽ lại); tách mỗi thao tác một bước có chờ.
- Lần tải đầu của dev server Vite tối ưu thư viện (lucide-react...) rồi tải lại trang, nên ảnh chụp trang đầu tiên có thể còn khung "đang tải"; chụp lại là hết.
- Toast nằm trong một `popover` (lớp trên cùng) và được hiện lại mỗi lần có toast mới, vì `<dialog>` mở bằng `showModal()` che mọi phần tử `z-index` thường.
