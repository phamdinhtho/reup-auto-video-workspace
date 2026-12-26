# AGENTS.md — autoreup-web

Giao diện React của AutoReup (trung tâm điều hành dây chuyền tự động khép kín). Giới thiệu và cách chạy: [README.md](README.md). Quyết định đã chốt và bẫy: [MEMORY.md](MEMORY.md) (đọc trước khi sửa).

## Kiến trúc

- **Chỉ là giao diện.** Không có backend; mọi dữ liệu qua API của AutoReup bằng đường dẫn tương đối `/api/...`. Vite proxy `/api` → `AUTOREUP_API` (mặc định `http://127.0.0.1:8000`, `vite.config.ts`), nên backend không cần CORS và không phải sửa gì ở `autoreup/`. Không import code, không đọc file, không giả định đường dẫn của `autoreup/` (quy tắc workspace). `public/logo.png` là bản chép logo từ giao diện cũ của AutoReup (nay đã gỡ), thuộc hẳn repo này.
- **Cổng điện thoại:** `npm run dev` mở thêm cổng `PHONE_PORT` (5180) CHỈ trên IP Tailscale của máy (`cuaDienThoai` trong `vite.config.ts`), chuyển tiếp sang dev server 127.0.0.1, mặc định chỉ đọc (`PHONE_WRITE=1` cho ghi, `PHONE=0` tắt). Đừng đổi sang nghe `0.0.0.0` hay địa chỉ LAN: AutoReup không có đăng nhập.
- Hợp đồng API do `autoreup/` quyết định; kiểu TypeScript ở `src/api/types.ts` được đo từ phản hồi thật. Backend đổi tên trường thì sửa `types.ts` rồi `npm run build` để TypeScript chỉ ra chỗ hỏng.
- Đây là giao diện DUY NHẤT của AutoReup: giao diện cũ `autoreup/public/` đã gỡ 26/11/2026 (bản cuối ở commit `8fa0eab` của repo autoreup); mở cổng 8000 hay link `*.html` cũ thì `autoreup/backend/dev.py` chuyển sang route tương ứng ở đây. Link do server gợi ý (`href: "ket-qua.html?id=..."`) đi qua `chuyenLienKet()` (`src/lib/lien-ket.ts`): trang có route React thì chuyển sang, link http(s) ngoài giữ nguyên, trang cũ lạ về Trung tâm điều hành. Thêm route mới thì thêm vào cả bảng đó và `TRANG_CU` của `autoreup/backend/dev.py` nếu server có gợi ý link tới nó.

```
src/
├── main.tsx, App.tsx        # QueryClient, Router, Toast/Confirm provider; bảng route (mỗi trang React.lazy một chunk, tải sẵn lúc rảnh)
├── index.css                # hệ thống thiết kế: biến màu sáng/tối, @theme của Tailwind 4, lớp dùng chung (.o-nhap, .nhan-nho, .so)
├── lib/                     # api.ts (fetch + ApiError tiếng Việt), format.ts (số, giờ, thời lượng kiểu VN), env.ts, lien-ket.ts, cn.ts
├── api/
│   ├── types.ts             # kiểu dữ liệu của API
│   ├── queries.ts           # mọi truy vấn GET (TanStack Query) + nhịp tự làm mới
│   ├── thao-tac.ts          # MỌI thao tác ghi (useThaoTac): xác nhận, toast, làm mới truy vấn liên quan
│   └── viec.ts              # diễn giải việc lịch: nhãn loại, lịch, kết quả lần cuối (cùng quy tắc tgKetQua của giao diện cũ)
├── components/
│   ├── ui/                  # core.tsx (Button, Badge, Card, Switch, Seg, Meter...), Dialog.tsx (<dialog> gốc, ngăn kéo), feedback.tsx (toast, confirm), tone.ts (5 sắc thái trạng thái)
│   ├── layout/              # AppShell.tsx (thanh bên tối navy, thu gọn được + thanh trạng thái dây chuyền), KhungTrang.tsx (Suspense + bắt lỗi quanh trang), dieu-huong.tsx (cấu hình menu), TimTrang.tsx (Ctrl K)
│   └── VongKhepKin.tsx      # sơ đồ vòng 4 trạm (dùng ở Tổng quan và Dây chuyền)
├── features/                # khối dùng ở nhiều trang: DongViec (một dòng việc lịch), HopThoaiViec (tạo/sửa việc), KhepKin (trình khép kín), HanhDongNut,
│                            #   KhungDemo (vẽ vùng che / khung cắt của quy trình), AnhNoiDang (ảnh đại diện nơi đăng), AnhKenh (logo kênh nguồn),
│                            #   HangDoiXuLy (khối Hàng đợi xử lý ở tab Xử lý video), ChuanBiTruoc (dải Chuẩn bị trước ở cuối khối đó), AnhBiaNho (ảnh bìa nhỏ của mọi danh sách chờ),
│                            #   video/ (kho-luu.ts: lưu link vào Kho + theo dõi, tìm link đã có; LuoiVideo: lưới video + khung chi tiết; NhapDouyin: dấu trang Douyin),
│                            #   kho/ (ChiTietKho: hộp xem từng video; HopDangKho: đăng từng nơi; AnhBiaViet; ChonQuyTrinh; ThemLink; TaiLenKho + tai-len.ts: tải video từ máy lên, hàng đợi ở module nên đổi trang vẫn tải tiếp; kho-lib.ts: quy tắc của Kho),
│                            #   chinh-sua/ (Timeline, PhuDeChinhSua, theo-doi.ts: vùng che theo thời gian / theo vật thể), phu-de/ (cong-cu.ts, DuyetPhuDe),
│                            #   giong/ (NgheThu: nút loa nghe thử giọng lồng tiếng, bộ phát dùng chung cho Cài đặt và form tuỳ chọn quy trình)
└── pages/                   # mỗi route một file; trang lớn là thư mục: noi-dung/ (chung, BaiViet, CauHinh, NoiDung), quy-trinh/ (kieu, QuyTrinh: DanhSachQuyTrinh nhúng ở tab Xử lý video của ViecLich, SuaQuyTrinh + FormTuyChon dùng chung),
                             #   kho/ (VideoGoc: tab Video gốc, TheCum: thẻ cụm của Thành phẩm / Hoàn thành, LoaiBo: tab Loại bỏ, AnhThe, DanhSachPhat, LinkDaLuu, DonDep), chay-thu-cong/ (TuyChonRieng, GhepTieng)
```

## Quy ước

- Giao diện, thông báo, comment, commit: **tiếng Việt**. Tên biến/hàm tiếng Việt không dấu như `autoreup/` khi là khái niệm nghiệp vụ (`viec`, `khau`, `quyTrinh`), tên kỹ thuật React giữ tiếng Anh (`useQuery`, `onClose`).
- Màu: màu chính là XANH DƯƠNG của logo (`--btn` #2f67f6 tối / #2a62f0 sáng, lấy từ chữ "Reup" #3067fd), nền trung tính ngả navy; thanh bên luôn tối, nền navy của logo (`--nav-*`, `<aside data-theme="dark">`). KHÔNG gradient màu, glow, đổ bóng; không dùng tím. Màu chỉ khai báo ở `src/index.css`, không ghi cứng mã màu trong component. Phân lớp bằng viền 1px và nền `surface` / `surface-2` / `surface-3`. Trạng thái chỉ dùng 5 sắc thái `ok / run / warn / err / idle` (+ `accent`) qua `tone.ts`; viết tên lớp Tailwind đầy đủ (không ghép chuỗi `bg-${x}`) để Tailwind quét được.
- Mọi thao tác ghi đi qua `useThaoTac()` (`src/api/thao-tac.ts`), không gọi `post/put/del` rải rác trong trang (ngoại lệ: `KhepKin.tsx` gom nhiều thao tác thành một lượt và tự hỏi xác nhận đăng công khai; `features/kho/tai-len.ts` gửi file bằng XMLHttpRequest vì cần tiến độ). Việc thuộc `LOAI_CONG_KHAI` (đăng công khai) phải hỏi xác nhận kiểu `danger` khi bật / tạo-và-bật / chạy ngay; bật thì gõ `ĐĂNG`. Thêm loại việc công khai mới thì thêm vào `LOAI_CONG_KHAI`.
- Câu MÔ TẢ cố định của trang / khối (giải thích trang để làm gì, cách hoạt động) đặt ở prop `goiY` của `PageHeader` / `CardHeader` (biểu tượng ⓘ cạnh tiêu đề, rê chuột hoặc bấm mới hiện; component `GoiY`), KHÔNG ở `sub`. `sub` chỉ cho SỐ LIỆU / trạng thái cần thấy ngay ("26 mục · 8,9 GB", "đo lúc 07:00"); cảnh báo nguy hiểm (đăng công khai...) luôn hiện trong thân trang, không giấu sau ⓘ.
- Không dùng `window.alert/confirm` (chặn trang và chặn cả công cụ điều khiển trình duyệt): dùng `useConfirm()` / `useToast()`.
- Không `dangerouslySetInnerHTML`. Chữ từ server (tiêu đề video, lỗi AI) là dữ liệu không tin cậy.
- Truy vấn mới: thêm vào `queries.ts` với `queryKey` trong `khoa` và nhịp `refetchInterval` hợp lý; thao tác ghi xong gọi `lamMoi(<khoá>)` đúng các truy vấn bị ảnh hưởng.
- **Responsive (từ 07/12/2026, thay quyết định cũ "không làm bản điện thoại"):** máy tính ≥ 1280px vẫn là bố cục chính và phải giữ nguyên; dưới `lg` (1024px) thanh bên thành ngăn kéo mở bằng nút ☰, mọi trang phải dùng được ở 390px (điện thoại). Bảng dạng lưới cột cố định (`grid-cols-[...]`) chỉ bật từ `md` / `xl`, dưới đó xếp lại thành thẻ 2 hàng (ẩn hàng tiêu đề cột, đặt ô bằng `max-md:col-start-* / row-start-* / col-span-*`); lưới form trong hộp thoại `grid-cols-1 sm:grid-cols-2` và ô rộng dùng `col-span-full` (KHÔNG `col-span-2`: trong lưới 1 cột nó tự sinh cột thứ hai và tràn). Kiểm bằng `RONG=390 npm run kiem-giao-dien` (xem Kiểm tra).
- Có giao diện sáng / tối (`data-theme` trên `<html>`, khoá `localStorage` `autoreup-web-theme`).

## Kiểm tra

- `npm run build` (= `tsc -b` + `vite build`) phải sạch trước khi commit.
- `npm run kiem-giao-dien` (AutoReup đang chạy ở 8000): build, tự bật `vite preview` CHỈ ĐỌC ở cổng 5174, mở mọi trang (lấy từ `<Route path>` của `App.tsx`) và các hộp thoại chính (danh sách `cacHopThoai` trong script: thêm hộp thoại mới vào đó) ở giao diện sáng và tối, báo lỗi JS, hộp thoại không mở được, tràn ngang và chữ dưới ngưỡng tương phản WCAG (4,5:1); có lỗi thì thoát mã 1, ảnh và báo cáo ở `.kiem-giao-dien/`. Từ chối chạy nếu server không chặn yêu cầu ghi. Chạy sau mỗi đợt sửa giao diện hoặc đổi màu (`scripts/kiem-giao-dien.mjs`). Mặc định 1440px; `RONG=390` giả lập điện thoại (màn chạm), `RONG=768` máy tính bảng, `FULL=1` chụp cả trang; tràn ngang thì in luôn phần tử thò ra (trang) / phần tử làm tràn thân hộp (hộp thoại). Chạy thẳng `node scripts/kiem-giao-dien.mjs` thì KHÔNG build: `npm run build` trước, không thì kiểm bản cũ.
- Xem giao diện trên dữ liệu thật: chạy `NO_OPEN=1 AUTOREUP_READONLY=1 WEB_PORT=5174 npx vite` (proxy trả 403 cho mọi yêu cầu không phải GET), rồi chụp bằng Edge ẩn + CDP. KHÔNG thử thao tác ghi trên AutoReup thật: app thật có thể tự ĐĂNG CÔNG KHAI. Muốn thử thao tác ghi thì trỏ `AUTOREUP_API` vào bản AutoReup cách ly (xem `autoreup/docs/memory/cach-lam-viec.md`, mục Kiểm thử an toàn).
- Không điều khiển trình duyệt của người dùng để kiểm (xem `MEMORY.md` gốc của workspace về trình duyệt "THUYLINH").

## Memory

Memory lưu trong repo ([MEMORY.md](MEMORY.md)), không lưu trong `~/.claude`.

@MEMORY.md
