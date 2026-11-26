# AutoReup Web

Giao diện React của **AutoReup**: trung tâm điều hành dây chuyền reup tự động khép kín

```
① Lấy video vào Kho  →  ② Xử lý video  →  ③ Đăng thành phẩm  →  ④ Dọn kho  ↺
```

Project này CHỈ là giao diện. Mọi dữ liệu và thao tác đi qua API của AutoReup (`autoreup/`, FastAPI ở cổng 8000); không có backend riêng, không import code của `autoreup/`.

## Chạy

1. Chạy AutoReup trước: `autoreup\run-windows.bat` (http://127.0.0.1:8000).
2. Chạy giao diện: `autoreup-web\run-windows.bat` → mở http://127.0.0.1:5173.

Lần đầu `run-windows.bat` tự `npm install` (cần Node.js 20+). Chạy tay:

```bash
npm install
npm run dev          # http://127.0.0.1:5173, /api → http://127.0.0.1:8000
npm run build        # kiểm tra kiểu TypeScript + đóng gói vào dist/
npm run preview      # phục vụ bản dist/ (cùng proxy /api)
```

Biến môi trường (xem `.env.example`): `AUTOREUP_API` (địa chỉ AutoReup), `WEB_PORT`, `AUTOREUP_PUBLIC_URL` (địa chỉ mở trang công cụ cũ), `AUTOREUP_READONLY=1` (chỉ đọc: proxy chặn mọi thao tác ghi, để xem hay chụp trên dữ liệu thật mà không sợ đăng nhầm).

## Các trang

| Trang | Đường dẫn | Dữ liệu |
|---|---|---|
| Trung tâm điều hành | `/` | Vòng khép kín 4 trạm, sản lượng 7/30 ngày, Cần chú ý (kèm nút làm lại cả nhóm), quy trình lớn, việc đang chạy, AI, hệ thống, hiệu quả từng công đoạn |
| Dây chuyền khép kín | `/day-chuyen` | Bảng quy trình lớn × 3 khâu; ngăn chi tiết từng khâu (lý do, gợi ý sửa, việc lịch); **Khép kín dây chuyền**: tạo / bật đúng các việc lịch còn thiếu |
| Việc lịch | `/lich?tang=luu_tru\|xu_ly\|studio` | Việc lịch theo 3 tầng: bật / tắt, chạy ngay, sửa, xoá, khung giờ, lịch sử chạy |
| Kết quả video | `/ket-qua?id=&nhom=&qt=` | Mỗi video gốc: dòng thời gian từng bước (bước con, thời gian, lỗi), làm lại bước, thành phẩm vào được hàng chờ đăng chưa, duyệt tay |
| Kho video | `/kho` | Video gốc / thành phẩm / Hoàn thành / Loại bỏ, lọc nền tảng, kênh, trạng thái |
| Đăng & nơi đăng | `/dang` | Đăng nhập từng nền tảng, việc đăng tự động, hàng đợi đăng bằng trình duyệt (dừng việc), nơi đăng đã lưu |
| AI & hệ thống | `/he-thong` | Từng AI (vai trò, đăng nhập, lần gọi, đang nghỉ), máy và công cụ, trình duyệt dùng chung, sao lưu CSDL, lỗi gần đây |

Thanh trên cùng của mọi trang là **trạng thái dây chuyền**: chờ xử lý → đang xử lý → chờ đăng → hoàn thành, số việc đang chạy, số việc cần chú ý, số AI sẵn sàng.

Công cụ chưa chuyển sang React (tải video, khám phá, kênh đã lưu, cấu hình quy trình, chạy thủ công, chỉnh sửa, Reels, nội dung, AI dịch, kiểm tra tính năng, nhật ký) mở trang tương ứng của giao diện cũ ở tab mới (nhóm "Công cụ · giao diện cũ" ở thanh bên).

## An toàn

- Việc **đăng công khai** (`dang_thanh_pham`): bật, tạo-và-bật hay chạy ngay đều hỏi xác nhận; bật phải gõ chữ `ĐĂNG`. Việc đăng do "Khép kín" tạo ra luôn để **tắt** trừ khi bạn tự bật.
- Làm lại một bước nói rõ các bước sau bị xoá kết quả theo; duyệt tay thành phẩm hỏi xác nhận.
- Dữ liệu từ server hiển thị qua React (tự thoát ký tự), không dùng `dangerouslySetInnerHTML`.

## Công nghệ

Vite 7 · React 19 · TypeScript 5.9 · React Router 7 · TanStack Query 5 (tự làm mới theo nhịp, không xoá trắng khung khi làm mới) · Tailwind CSS 4 · lucide-react. Chi tiết cho người bảo trì: [AGENTS.md](AGENTS.md).
