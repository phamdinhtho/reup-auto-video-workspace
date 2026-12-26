# Chạy AutoReup bằng Docker (bản thử)

Mỗi máy chạy độc lập: kênh, lịch, video, cookie và phiên đăng nhập nằm trong volume Docker của máy đó, không nằm trong image hay GitHub.

## Cài trên máy mới

1. Cài Docker Desktop (cần WSL2) và Git.
2. Clone hai repo **cạnh nhau**, thư mục giao diện phải tên `autoreup-web`:

   ```powershell
   git clone https://github.com/phamdinhtho/video-tool-workspace.git autoreup
   git clone https://github.com/phamdinhtho/autoreup-web.git
   git -C autoreup-web switch docker-thu
   cd autoreup
   git switch docker-thu
   docker compose up -d --build
   ```

3. Mở giao diện: <http://127.0.0.1:5273>

## Đăng nhập YouTube, Facebook, AI web

Bấm **Đăng nhập** ở giao diện: màn hình Chrome của container tự hiện ngay trong AutoReup. Đăng nhập xong thì **đóng cửa sổ Chrome** (dấu ✕ của nó), hộp tự đóng.

- Dán mật khẩu: chép ở máy, bấm **Chép clipboard sang Chrome**, bấm vào ô cần nhập rồi Ctrl + V.
- Xem Chrome lúc khác: nút **Chrome** ở thanh trên.
- Màn hình chỉ nhận kết nối từ chính giao diện AutoReup (kiểm Origin), không mở cổng riêng và không cần mật khẩu.

## Lệnh hay dùng

| Việc | Lệnh |
|---|---|
| Tắt (giữ dữ liệu) | `docker compose down` |
| Xem log | `docker compose logs -f api` |
| Cập nhật code | `git pull` ở cả hai repo, rồi `docker compose up -d --build` |

`docker compose down -v` **xoá sạch** dữ liệu, video và phiên đăng nhập.

## Tuỳ chọn (biến môi trường hoặc file `.env` cạnh `compose.yaml`)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `WEB_PORT` | 5273 | Cổng giao diện |
| `API_MEM` | 6g | RAM tối đa của backend |
| `TZ` | Asia/Ho_Chi_Minh | Múi giờ của các lịch |
| `AUTOREUP_WEB_DIR` | `../autoreup-web` | Thư mục giao diện nếu không đặt cạnh |

## Giới hạn đã biết

- Grok: `grok.com` hiện trang xác minh Cloudflare trong container.
- Chưa có trong image: giọng VieNeu, mô hình ghép nhân vật, mô hình theo dõi vật thể, Claude Code.
- Không có thông báo Windows.
- Phiên đăng nhập trong volume không được mã hoá theo tài khoản Windows: ai dùng được Docker trên máy thì đọc được.
