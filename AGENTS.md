# AGENTS.md — autoreup-web

Giao diện React của AutoReup (trung tâm điều hành dây chuyền tự động khép kín). Giới thiệu và cách chạy: [README.md](README.md). Quyết định đã chốt và bẫy: [MEMORY.md](MEMORY.md) (đọc trước khi sửa).

## Kiến trúc

- **Chỉ là giao diện.** Không có backend; mọi dữ liệu qua API của AutoReup bằng đường dẫn tương đối `/api/...`. Vite proxy `/api` → `AUTOREUP_API` (mặc định `http://127.0.0.1:8000`, `vite.config.ts`), nên backend không cần CORS và không phải sửa gì ở `autoreup/`. Không import code, không đọc file, không giả định đường dẫn của `autoreup/` (quy tắc workspace). Ngoại lệ duy nhất là `public/logo.png` được CHÉP từ `autoreup/public/img/logo.png`.
- Hợp đồng API do `autoreup/` quyết định; kiểu TypeScript ở `src/api/types.ts` được đo từ phản hồi thật. Backend đổi tên trường thì sửa `types.ts` rồi `npm run build` để TypeScript chỉ ra chỗ hỏng.
- Mọi tính năng của giao diện cũ đã có bản React (26/11/2026), không trang nào còn link "Bản cũ"; giao diện cũ chỉ còn mở từ nút ↗ ở chân thanh bên. `legacy()` (`src/lib/env.ts`) chỉ dùng cho link server gợi ý mà chưa có route tương ứng. Link do server gợi ý (`href: "ket-qua.html?id=..."`) đi qua `chuyenLienKet()` (`src/lib/lien-ket.ts`): có trang React tương ứng thì chuyển sang, không thì mở giao diện cũ.

```
src/
├── main.tsx, App.tsx        # QueryClient, Router, Toast/Confirm provider; bảng route
├── index.css                # hệ thống thiết kế: biến màu sáng/tối, @theme của Tailwind 4, lớp dùng chung (.o-nhap, .nhan-nho, .so)
├── lib/                     # api.ts (fetch + ApiError tiếng Việt), format.ts (số, giờ, thời lượng kiểu VN), env.ts, lien-ket.ts, cn.ts
├── api/
│   ├── types.ts             # kiểu dữ liệu của API
│   ├── queries.ts           # mọi truy vấn GET (TanStack Query) + nhịp tự làm mới
│   ├── thao-tac.ts          # MỌI thao tác ghi (useThaoTac): xác nhận, toast, làm mới truy vấn liên quan
│   └── viec.ts              # diễn giải việc lịch: nhãn loại, lịch, kết quả lần cuối (cùng quy tắc tgKetQua của giao diện cũ)
├── components/
│   ├── ui/                  # core.tsx (Button, Badge, Card, Switch, Seg, Meter...), Dialog.tsx (<dialog> gốc, ngăn kéo), feedback.tsx (toast, confirm), tone.ts (5 sắc thái trạng thái)
│   ├── layout/              # AppShell.tsx (thanh bên tối navy, thu gọn được + thanh trạng thái dây chuyền), dieu-huong.tsx (cấu hình menu), TimTrang.tsx (Ctrl K)
│   └── VongKhepKin.tsx      # sơ đồ vòng 4 trạm (dùng ở Tổng quan và Dây chuyền)
├── features/                # khối dùng ở nhiều trang: DongViec (một dòng việc lịch), HopThoaiViec (tạo/sửa việc), KhepKin (trình khép kín), HanhDongNut,
│                            #   KhungDemo (vẽ vùng che / khung cắt của quy trình),
│                            #   video/ (kho-luu.ts: lưu link vào Kho + theo dõi, tìm link đã có; LuoiVideo: lưới video + khung chi tiết; NhapDouyin: dấu trang Douyin),
│                            #   kho/ (ChiTietKho: hộp xem từng video; HopDangKho: đăng từng nơi; AnhBiaViet; ChonQuyTrinh; ThemLink; kho-lib.ts: quy tắc của Kho),
│                            #   chinh-sua/ (Timeline, PhuDeChinhSua, theo-doi.ts: vùng che theo thời gian / theo vật thể), phu-de/ (cong-cu.ts, DuyetPhuDe)
└── pages/                   # mỗi route một file; trang lớn là thư mục: noi-dung/ (chung, BaiViet, CauHinh, NoiDung), quy-trinh/ (kieu, QuyTrinh, SuaQuyTrinh + FormTuyChon dùng chung),
                             #   kho/ (DanhSachPhat, LinkDaLuu, DonDep), chay-thu-cong/ (TuyChonRieng, GhepTieng)
```

## Quy ước

- Giao diện, thông báo, comment, commit: **tiếng Việt**. Tên biến/hàm tiếng Việt không dấu như `autoreup/` khi là khái niệm nghiệp vụ (`viec`, `khau`, `quyTrinh`), tên kỹ thuật React giữ tiếng Anh (`useQuery`, `onClose`).
- Màu: màu chính là XANH DƯƠNG của logo (`--btn` #2f67f6 tối / #2a62f0 sáng, lấy từ chữ "Reup" #3067fd), nền trung tính ngả navy; thanh bên luôn tối, nền navy của logo (`--nav-*`, `<aside data-theme="dark">`). KHÔNG gradient màu, glow, đổ bóng; không dùng tím. Màu chỉ khai báo ở `src/index.css`, không ghi cứng mã màu trong component. Phân lớp bằng viền 1px và nền `surface` / `surface-2` / `surface-3`. Trạng thái chỉ dùng 5 sắc thái `ok / run / warn / err / idle` (+ `accent`) qua `tone.ts`; viết tên lớp Tailwind đầy đủ (không ghép chuỗi `bg-${x}`) để Tailwind quét được.
- Mọi thao tác ghi đi qua `useThaoTac()` (`src/api/thao-tac.ts`), không gọi `post/put/del` rải rác trong trang (ngoại lệ: `KhepKin.tsx` gom nhiều thao tác thành một lượt và tự hỏi xác nhận đăng công khai). Việc thuộc `LOAI_CONG_KHAI` (đăng công khai) phải hỏi xác nhận kiểu `danger` khi bật / tạo-và-bật / chạy ngay; bật thì gõ `ĐĂNG`. Thêm loại việc công khai mới thì thêm vào `LOAI_CONG_KHAI`.
- Không dùng `window.alert/confirm` (chặn trang và chặn cả công cụ điều khiển trình duyệt): dùng `useConfirm()` / `useToast()`.
- Không `dangerouslySetInnerHTML`. Chữ từ server (tiêu đề video, lỗi AI) là dữ liệu không tin cậy.
- Truy vấn mới: thêm vào `queries.ts` với `queryKey` trong `khoa` và nhịp `refetchInterval` hợp lý; thao tác ghi xong gọi `lamMoi(<khoá>)` đúng các truy vấn bị ảnh hưởng.
- Tối ưu cho máy tính ≥ 1280px (người dùng đã chốt không làm bản điện thoại), có giao diện sáng / tối (`data-theme` trên `<html>`, khoá `localStorage` `autoreup-web-theme`).

## Kiểm tra

- `npm run build` (= `tsc -b` + `vite build`) phải sạch trước khi commit.
- Xem giao diện trên dữ liệu thật: chạy `AUTOREUP_READONLY=1 WEB_PORT=5174 npx vite` (proxy trả 403 cho mọi yêu cầu không phải GET), rồi chụp bằng Edge ẩn + CDP. KHÔNG thử thao tác ghi trên AutoReup thật: app thật có thể tự ĐĂNG CÔNG KHAI. Muốn thử thao tác ghi thì trỏ `AUTOREUP_API` vào bản AutoReup cách ly (xem `autoreup/docs/memory/cach-lam-viec.md`, mục Kiểm thử an toàn).
- Không điều khiển trình duyệt của người dùng để kiểm (xem `MEMORY.md` gốc của workspace về trình duyệt "THUYLINH").

## Memory

Memory lưu trong repo ([MEMORY.md](MEMORY.md)), không lưu trong `~/.claude`.

@MEMORY.md
