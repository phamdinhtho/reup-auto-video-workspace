# AutoReup Web

Giao diện React của **AutoReup**: trung tâm điều hành dây chuyền reup tự động khép kín

```
① Lấy video vào Kho  →  ② Xử lý video  →  ③ Đăng thành phẩm  →  ④ Dọn kho  ↺
```

Project này CHỈ là giao diện. Mọi dữ liệu và thao tác đi qua API của AutoReup (`autoreup/`, FastAPI ở cổng 8000); không có backend riêng, không import code của `autoreup/`.

## Chạy

Trên Windows chỉ cần một file: `autoreup\run-windows.bat` bật cả API lẫn giao diện này, `autoreup\stop-windows.bat` tắt cả hai. Chạy riêng giao diện thì:

1. AutoReup (backend) phải đang chạy, mặc định ở http://127.0.0.1:8000 (`autoreup\run-windows.bat`). Giao diện không tự bật backend.
2. Ở thư mục này: `npm install` (lần đầu, cần Node.js 20+) rồi `npm run dev` → mở http://127.0.0.1:5173.

```bash
npm install
npm run dev          # http://127.0.0.1:5173 (tự mở trình duyệt; NO_OPEN=1 để không mở), /api → http://127.0.0.1:8000
                     # + http://<IP Tailscale>:5180 cho điện thoại (chỉ đọc), xem mục "Xem trên điện thoại"
npm run build        # kiểm tra kiểu TypeScript + đóng gói vào dist/
npm run preview      # phục vụ bản dist/ (cùng proxy /api)
```

Biến môi trường (xem `.env.example`): `AUTOREUP_API` (địa chỉ AutoReup), `WEB_PORT`, `AUTOREUP_READONLY=1` (chỉ đọc: proxy chặn mọi thao tác ghi, để xem hay chụp trên dữ liệu thật mà không sợ đăng nhầm), `PHONE_PORT` / `PHONE_WRITE` / `PHONE` (cổng điện thoại, xem dưới).

### Xem trên điện thoại (Tailscale)

1. Cài Tailscale trên máy tính và điện thoại, đăng nhập cùng một tài khoản.
2. `npm run dev` như thường: dòng `➜  Điện thoại (Tailscale): http://100.x.x.x:5180/` là địa chỉ mở trên điện thoại.

Cổng này chỉ nghe trên IP Tailscale của máy (thiết bị trong mạng Tailscale của bạn vào được, Wi-Fi / LAN thì không) và mặc định **chỉ đọc** (mọi thao tác ghi trả 403, giao diện hiện nhãn "Chỉ đọc"). Muốn bấm thao tác từ điện thoại thì chạy với `PHONE_WRITE=1`. Đừng mở AutoReup ra Internet bằng cách mở cổng router hay đường hầm không mật khẩu: app không có đăng nhập, ai có địa chỉ là điều khiển được, kể cả đăng công khai.

## Các trang

| Trang | Đường dẫn | Dữ liệu |
|---|---|---|
| Trung tâm điều hành | `/` | Vòng khép kín 4 trạm, sản lượng 7/30 ngày, Cần chú ý (kèm nút làm lại cả nhóm), quy trình lớn, việc đang chạy, AI, hệ thống, hiệu quả từng công đoạn |
| Dây chuyền khép kín | `/day-chuyen` | Bảng quy trình lớn × 3 khâu; ngăn chi tiết từng khâu (lý do, gợi ý sửa, việc lịch); **Khép kín dây chuyền**: tạo / bật đúng các việc lịch còn thiếu |
| Việc lịch | `/lich?tang=luu_tru\|xu_ly\|studio` | Việc lịch theo 3 tầng: bật / tắt, chạy ngay, sửa, xoá, khung giờ, lịch sử chạy |
| Kết quả video | `/ket-qua?id=&nhom=&qt=` | Mỗi video gốc: dòng thời gian từng bước (bước con, thời gian, lỗi), làm lại bước, thành phẩm vào được hàng chờ đăng chưa, duyệt tay |
| Tải video | `/tai-video?url=` | Lấy thông tin link, tải qua server đúng tên file (tiêu đề chữ Hán tự dịch), video tách hình/tiếng, các bản tiếng, lưu Kho tự động hoặc bằng link tải xuống; tab «Từ máy tính» tải video trong máy lên Kho |
| Khám phá | `/kham-pha` | Tìm theo chủ đề (YouTube Việt Nam, Bilibili Trung Quốc; Douyin qua dấu trang "Lấy từ Douyin" rồi dán danh sách), dịch tiêu đề, xem trước bằng trình phát nhúng, lưu vào Kho, lưu kênh |
| Kênh đã lưu | `/kenh?id=` | Thêm kênh từ link kênh hoặc link video, video của kênh (mới / lượt xem / lượt lưu, theo năm), chọn nhiều để lưu, lưu N video mới nhất / lấy thêm video cũ có tiến độ và huỷ, dịch tên, xoá |
| Kho video | `/kho?mo=` | Video gốc / thành phẩm / Hoàn thành / Loại bỏ, lọc; bấm thẻ mở hộp xem video (phát, so sánh với video gốc, Trước / Sau bằng `[` `]`, thông số ngôn ngữ / phụ đề in hình, các bước, đăng từng nơi: đăng lại, đã lên rồi, dừng việc; chạy thử đăng, gửi Studio, Hoàn thành, ảnh bìa Việt, chuyển vào quy trình, chia phần ~80 phút, loại bỏ, xoá); chọn nhiều để loại bỏ, khôi phục, nối, chia N phần, xoá thành phẩm, dọn Hoàn thành; thêm bằng link (50 link / lần); Danh sách phát (series), Link đã lưu (xoá file giữ link), Dọn dẹp (file gốc đã xử lý, file AutoReup tự tạo) |
| Kết quả video | `/ket-qua?id=&nhom=&qt=` | Mỗi video gốc: dòng thời gian từng bước (bước con, thời gian, lỗi), làm lại bước, thành phẩm vào được hàng chờ đăng chưa, duyệt tay |
| Cấu hình quy trình | `/quy-trinh?sua=` | Danh sách quy trình (bật lịch, chạy / huỷ, bước từng video, video sẽ chạy, lịch sử), tạo theo loại, sửa mọi tuỳ chọn (kèm mục JSON nâng cao), khung demo kéo thả vùng che / khung cắt trên ảnh mẫu (ảnh nền riêng của quy trình hoặc ảnh bìa trong Kho), xoá |
| Chạy thủ công | `/chay-thu-cong?tab=ghep|bai&kieu=rieng&ids=` | Xử lý ngay video chọn từ Kho bằng một quy trình có sẵn (cùng logic chạy theo lịch) hoặc bằng tuỳ chọn riêng từng lần (chép từ một quy trình rồi sửa mọi tuỳ chọn, dừng duyệt phụ đề gốc, nhạc nền, tạm dừng / huỷ, tải file hoặc mở Chỉnh sửa, tác vụ gần đây chạy tiếp / xoá); Ghép tiếng vào video khác; Reup bài đăng ảnh + chữ YouTube → Facebook |
| Chỉnh sửa video | `/chinh-sua?lib=` (hoặc `?tai=&xem=`) | Nguồn từ Kho, file tải lên, hoặc video lồng tiếng / đã ghép của Chạy thủ công; timeline (kéo hai đầu để cắt, phím I / O, làn phụ đề và vùng che); vùng che vẽ bằng chuột có đoạn áp dụng riêng, theo dõi vật thể chuyển động, tự nhận diện chữ / logo, lưu vùng cho video Kho; phụ đề (có sẵn, dịch AI, nhận dạng giọng nói, file .srt / .vtt; sửa, mềm / cứng / file riêng); khung 9:16 / 16:9 / 1:1, logo, watermark, chia phần, xuất có tiến độ, lưu thành phẩm vào Kho |
| Đăng & nơi đăng | `/dang` | Đăng nhập từng nền tảng, thêm / làm mới / xoá nơi đăng, việc đăng tự động, hàng đợi đăng bằng trình duyệt (dừng việc) |
| Reels · đăng tay | `/reels` | Chọn nơi đăng mỗi nền tảng, chọn thành phẩm đủ điều kiện, đăng thật (gõ ĐĂNG) hoặc chạy thử |
| Nội dung | `/noi-dung?tab=&page=` | Kế hoạch bài đăng cho từng Page: bài theo ngày, viết / tạo ảnh hàng loạt, hộp thoại bài (sửa chữ, ảnh, phiên bản, đăng Facebook), Page, Prompt, Kết nối & lịch, Nhật ký |
| Hệ thống | `/he-thong?tab=loi` | Từng AI (vai trò, đăng nhập, lần gọi, đang nghỉ), máy và công cụ, trình duyệt dùng chung, sao lưu CSDL, thông báo Windows, bản tin sáng, lỗi xử lý |
| Quản lý AI | `/ai?tab=` | Dịch & điều phối (Claude CLI: dịch, tên / mô tả, cảm xúc giọng, kiểm ảnh bìa; AI dịch dự phòng mặc định tắt), lấy lời gốc (máy đọc phụ đề trên hình, AI nghe Meta AI → Grok → Qwen), 6 AI web chat (đăng nhập, kiểm tra, dọn chat cũ), API key, lỗi AI web |
| Kiểm tra tính năng | `/kiem-tra` | Chạy thử mọi tính năng song song, so với lần trước, video mẫu từng nền tảng, sao chép báo cáo |
| Nhật ký lỗi (chuyển tiếp) | `/nhat-ky?tab=ai` | Chuyển sang Hệ thống › Lỗi xử lý, hoặc Quản lý AI › Lỗi AI web (`?tab=ai`) |

Thanh trên cùng của mọi trang là **trạng thái dây chuyền**: chờ xử lý → đang xử lý → chờ đăng → hoàn thành, số việc đang chạy, số việc cần chú ý, số AI sẵn sàng.

Đây là giao diện duy nhất của AutoReup: giao diện cũ `autoreup/public/` đã gỡ 26/11/2026 sau khi mọi tính năng của nó có ở đây. Mở thẳng cổng 8000 (hay link `*.html` cũ) thì AutoReup tự chuyển sang trang tương ứng ở đây.

## An toàn

- Việc **đăng công khai** (`dang_thanh_pham`): bật, tạo-và-bật hay chạy ngay đều hỏi xác nhận; bật phải gõ chữ `ĐĂNG`. Việc đăng do "Khép kín" tạo ra luôn để **tắt** trừ khi bạn tự bật.
- Làm lại một bước nói rõ các bước sau bị xoá kết quả theo; duyệt tay thành phẩm hỏi xác nhận.
- Dữ liệu từ server hiển thị qua React (tự thoát ký tự), không dùng `dangerouslySetInnerHTML`.

## Công nghệ

Vite 7 · React 19 · TypeScript 5.9 · React Router 7 · TanStack Query 5 (tự làm mới theo nhịp, không xoá trắng khung khi làm mới) · Tailwind CSS 4 · lucide-react. Chi tiết cho người bảo trì: [AGENTS.md](AGENTS.md).
