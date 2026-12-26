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

- Dev server chỉ đọc `NO_OPEN=1 AUTOREUP_READONLY=1 WEB_PORT=5174 npx vite` + Edge ẩn qua CDP (script `chup.mjs`, `tuongtac.mjs` ở thư mục tạm của phiên, không lưu trong repo): 7 trang × tối/sáng × 1280/1536px, không lỗi console, không tràn ngang; thử mở ngăn chi tiết, trình Khép kín, hộp tạo việc, hộp xác nhận đăng công khai (thao tác ghi đều bị proxy trả 403 như mong muốn).
- **Bẫy Git Bash:** tham số dạng `/day-chuyen` bị đổi thành `C:/Program Files/Git/day-chuyen`; đặt `MSYS_NO_PATHCONV=1` khi truyền route cho script.
- **Bẫy kịch bản CDP:** hai cú `click()` trong CÙNG một lần `Runtime.evaluate` thì cú thứ hai chạy với closure cũ của React (state chưa vẽ lại); tách mỗi thao tác một bước có chờ.
- Lần tải đầu của dev server Vite tối ưu thư viện (lucide-react...) rồi tải lại trang, nên ảnh chụp trang đầu tiên có thể còn khung "đang tải"; chụp lại là hết.
- Toast nằm trong một `popover` (lớp trên cùng) và được hiện lại mỗi lần có toast mới, vì `<dialog>` mở bằng `showModal()` che mọi phần tử `z-index` thường.

## Chuyển nốt mọi trang sang React (26/11/2026, cùng ngày)

Người dùng: "chuyển tiếp các trang còn lại sang React". Đã chuyển: Tải video, Khám phá, Kênh đã lưu, Cấu hình quy trình, Chạy thủ công, Chỉnh sửa video, Reels, Nội dung, AI dịch, Kiểm tra tính năng, Nhật ký lỗi (kèm lỗi AI web); trang Đăng thêm quản lý nơi đăng, Kho thêm thao tác hàng loạt. Thanh bên không còn mục nào mở bản cũ.
- **(Đã chuyển nốt cùng ngày, xem mục "Chuyển nốt phần chỉ bản cũ có" bên dưới.) Lúc đầu để lại:**** Chạy thủ công kiểu tuỳ chọn tự do + duyệt phụ đề tay + nhạc nền + ghép tiếng (bản mới chạy video đã chọn bằng MỘT quy trình có sẵn: `POST /api/workflows/{id}/run {item_ids}`, cùng logic với chạy theo lịch); phụ đề / timeline / theo dõi vật thể / khung cắt của Chỉnh sửa; khung demo kéo thả vùng che của quy trình (bản mới sửa mọi trường qua form + mục JSON); dấu trang nhập Douyin; thao tác từng video ở Kho (trình phát, ảnh bìa Việt, chia / nối, đăng lại từng nơi, tab Link đã lưu, danh sách phát).
- **Why:** các phần trên là trình soạn tương tác lớn (mỗi phần vài trăm tới cả nghìn dòng ở bản cũ), chuyển vội dễ sai hành vi đã chốt; việc thường ngày của dây chuyền đã đủ ở bản mới.
- **How to apply:** chuyển tiếp phần nào thì đọc đúng file của bản cũ (`autoreup/public/js/...`) và `autoreup/public/AGENTS.md` trước, giữ nguyên quy tắc an toàn (xác nhận đăng công khai, không tự đăng lại sau "đã bấm Đăng").

## Bẫy gặp khi chuyển đợt này (26/11/2026)

- **`split` của mục Kho là "video lưu thành 2 file hình + tiếng riêng", KHÔNG phải "đã chia phần"** (đó là `split_into`, danh sách mã các phần). Từng hiểu nhầm làm Chạy thủ công ẩn hết video Bilibili chưa xử lý và Kho gắn nhãn "Đã chia phần" sai.
- `GET /api/profiles/{id}/videos` chỉ nhận `limit` ≤ 24 (422 nếu lớn hơn).
- Trạng thái việc đăng bằng trình duyệt (`/api/dang` `viec[].trang_thai`) là `queued` / `running` / `done` / `error`, không phải `cho` / `chay`.
- Kéo chuột (vẽ vùng che) phải giữ trạng thái kéo ở `useRef`: pointermove / pointerup đến trước khi React vẽ lại thì đọc state cũ và mất vùng vừa vẽ (lộ ra khi thử bằng sự kiện giả qua CDP).
- Vá file bằng heredoc / chuỗi JS trong bash làm mất dấu gạch chéo ngược của regex (regex `^https:` + hai dấu `\/` bị đổi thành ba dấu `/` liền nhau, vỡ cú pháp JSX): sửa regex bằng công cụ Edit, hoặc tránh regex khi so tiền tố (`startsWith`).
- Backend bận (quy trình đang dịch / dựng) thì `/api/tang/dieu-phoi` mất ~3 giây và `/api/workflows` (~570 KB vì kèm lịch sử) chậm hơn; ảnh chụp kiểm thử cần chờ 15 đến 20 giây, khung "đang tải" lúc đó không phải lỗi.

## Màu chính đổi sang xanh dương của logo, thanh bên tối navy (26/11/2026)

Người dùng: "design menu navbar tối màu chuyên nghiệp hơn xịn hơn", rồi "màu chính là màu xanh giống logo". Thay quyết định cũ "than chì + nhấn cam đất, không xanh dương" CHO RIÊNG `autoreup-web` (giao diện cũ `autoreup/public/` giữ nguyên màu cũ, chưa ai yêu cầu đổi).
- **Đã làm:** token ở `src/index.css` lấy màu đo từ `public/logo.png` (nền navy #0d1335, chữ "Reup" #3067fd, mũi tên #2b99fd–#33d3fe); nút #2f67f6, nhấn #4d8dff (tối) / #2459e8 (sáng), "đang chạy" xanh sáng #44aefc để khác màu nút. Thanh bên luôn tối (`--nav-bg` navy, cả khi giao diện sáng) bằng cách đặt `data-theme="dark"` trên `<aside>`; số liệu từng trạm trên tiêu đề nhóm 1-2-3, thu gọn còn icon (`autoreup-web-nav-gon`), ô tìm trang Ctrl K (`components/layout/TimTrang.tsx`, cấu hình menu chung ở `dieu-huong.tsx`).
- **Why:** đồng bộ nhận diện với logo; thanh bên tối tách vùng điều hướng khỏi nội dung.
- **How to apply:** vẫn KHÔNG gradient / glow / đổ bóng và không tím (logo có chuyển màu xanh → tím nhưng giao diện dùng màu đặc). Biến `--nav-*` phải khai báo ở `:root`, KHÔNG trong khối `[data-theme]`, nếu không `<aside data-theme="dark">` sẽ tự đè giá trị navy của giao diện sáng.

## Chuyển nốt phần chỉ bản cũ có (26/11/2026, cùng ngày)

Người dùng: "chuyển nốt các phần còn ở bản cũ sang React". Đã chuyển: thao tác từng video ở Kho (hộp xem: phát, so sánh với video gốc, Trước / Sau, thông số ngôn ngữ / phụ đề in hình, đăng từng nơi, ảnh bìa Việt, gán quy trình, chia phần; nối / chia N phần; thêm bằng link; Danh sách phát; Link đã lưu; Dọn dẹp kèm file AutoReup tự tạo), nhập Douyin bằng dấu trang, khung demo vùng che / khung cắt của quy trình, Chạy thủ công kiểu tuỳ chọn riêng (duyệt phụ đề, nhạc nền, tạm dừng / chạy tiếp) và Ghép tiếng, Chỉnh sửa (timeline, phụ đề, vùng che theo đoạn, theo dõi vật thể, tự nhận diện, lưu vùng). Không còn link "Bản cũ".
- **Khác bản cũ có chủ đích:** hộp đăng từng video chọn nơi đăng theo từng nền tảng trong MỘT hộp (mặc định đúng nơi đã định, không có thì không chọn sẵn) và gõ `ĐĂNG`, thay vì hỏi lần lượt từng nơi; Chạy thủ công tuỳ chọn riêng KHÔNG chạy bước "kiểm tra kết nối AI" trước (bản cũ mở cửa sổ AI để thử); thành phẩm ở hộp xem Kho hiện các bước của VIDEO GỐC (bản cũ ẩn).
- **Why:** người dùng muốn bỏ hẳn giao diện cũ trong việc thường ngày; các luồng ghi đều gọi đúng API mà bản cũ gọi, không đổi backend.
- **How to apply:** thao tác ghi của các phần này CHƯA chạy thật lần nào (chỉ thử ở chế độ chỉ đọc, bước lời gốc được giả lập trong trang). Lần đầu dùng thật nên thử thao tác vô hại trước (chạy thử đăng, gán quy trình, theo dõi vật thể một vùng ngắn).
- **Bẫy:** React 19 chặn `href="javascript:..."` trong JSX (dấu trang Douyin): gắn `href` bằng DOM trong `useEffect`; mã dấu trang giữ ở CHUỖI cố định (không `Function.toString`, bản build rút gọn tên biến). Vá file qua heredoc / chuỗi JS vẫn làm mất `\` của regex (lần này ở `ChinhSua.tsx`): dùng công cụ Edit hoặc tránh regex. Trang tải ~200 ảnh bìa cùng lúc có thể gặp `ERR_NO_BUFFER_SPACE` (giới hạn socket của Windows), không phải lỗi JS.

## Đã gỡ giao diện cũ autoreup/public/ (26/11/2026, cùng ngày)

Người dùng: "vậy xóa giao diện cũ" (ngay sau khi được báo autoreup-web đủ tính năng nhưng thao tác ghi chưa chạy thật). Repo autoreup xoá `public/` và các bộ test giao diện cũ; `backend/dev.py` chuyển `/` và `<trang>.html` sang route tương ứng ở đây (`AUTOREUP_WEB_URL`, mặc định cổng 5173). Ở repo này: bỏ `legacy()`, `AUTOREUP_PUBLIC_URL`, nút ↗ "giao diện cũ" ở chân thanh bên.
- **Why:** một giao diện duy nhất.
- **How to apply:** không còn đường lui sang giao diện cũ trên máy: tính năng nào hỏng ở đây thì sửa ở đây (hoặc xem bản cũ bằng `git show 8fa0eab:public/...` trong repo autoreup). Giao diện cần AutoReup (API) ĐANG CHẠY; nếu nó đã chạy sẵn (nên luôn bật để lịch tự chạy) thì chỉ cần `npm run dev` ở đây, `.env` chỉ cần khi API không ở `http://127.0.0.1:8000` (`AUTOREUP_API`). `.env` chỉ chỉ ĐỊA CHỈ, không bật backend.

## Dọn video Hoàn thành theo CỤM (26/11/2026)

Người dùng: "mỗi lần dọn phải chọn video gốc với video thành phẩm hoàn thành? rất cồng kềnh". `POST /api/library/cleanup-completed` nhận MÃ VIDEO GỐC và xoá luôn mọi thành phẩm của nó (`kho.clean_completed`); mã thành phẩm gửi riêng bị bỏ qua, nên bản đầu (gửi nguyên các mục đang chọn) buộc người dùng tick cả hai thẻ.
- **Đã làm:** tab Hoàn thành của Kho đọc `GET /api/library/cleanup-completed` (danh sách cụm dọn được, dung lượng); thẻ thành phẩm đang chọn được quy về `source_id`, chỉ giữ mã có trong danh sách đó; nút "Dọn dẹp N video (kèm thành phẩm)" và "Dọn dẹp tất cả" (gửi theo lô 400 mã), giống `cleanup.js` của bản cũ.
- **How to apply:** thao tác hàng loạt nào mà server làm theo video gốc thì quy thẻ thành phẩm về `source_id` trước khi gửi.
- **Gọn hơn nữa (cùng ngày, người dùng: "thao tác dọn dẹp ở hoàn thành quá rờm rà"):** tab Hoàn thành gom video gốc + các thành phẩm thành MỘT thẻ (`cacThe` ở `pages/Kho.tsx`: thẻ đại diện là video gốc, ghi "kèm N thành phẩm" và tổng dung lượng), mỗi thẻ có nút "Dọn (giữ link)" một lần bấm; hộp xác nhận một câu, không bắt gõ chữ. Đừng quay lại kiểu bắt tick từng thẻ rời.
- **Thành phẩm trong thẻ cụm bấm được, số tab đếm theo video (cùng ngày):** "kèm N thành phẩm" là nút: 1 thành phẩm thì mở thẳng hộp chi tiết, nhiều thì xổ danh sách để chọn. Số trên tab Hoàn thành đếm theo VIDEO (`demCum`) ở mọi tab (tab khác đọc nhẹ `/api/library?tab=completed&limit=300`, khoá `kho-ht-cum`), vì số mục của server (gốc + thành phẩm tính riêng) lệch với số thẻ.

## Đang chạy có vòng xoay; trình Khép kín rõ từng bước (26/11/2026)

Người dùng: "cái nào đang chạy thì làm rõ lên thêm icon xoay xoay", rồi "kiểm tra lại quy trình khép kín xem đã chuyên nghiệp chưa? sử dụng mượt mà các bước thể hiện rõ ràng thao tác chưa".
- **Đang chạy:** `Xoay` (core.tsx, tắt khi giảm chuyển động) + `Badge spin`. Dây chuyền tính đang chạy theo TỪNG khâu (`khauDangChay`: Xử lý theo cờ quy trình, Đăng khi `dang_dang` > 0, khâu nào cũng tính khi việc lịch của nó đang chạy). Lúc làm lộ ra lỗi backend: `dieu_phoi` coi "có lần chạy gần nhất" là đang chạy (đã sửa ở repo autoreup, commit f9891bd); làm nổi trạng thái thì phải chắc server báo đúng, đối chiếu với chip "N đang chạy" ở thanh trên.
- **Khép kín:** khâu chưa tự động mà server chỉ gợi ý trang (`lien_ket`) hiện thành việc "Làm tay" kèm nút mở trang (trước đó bị bỏ qua nên hộp thoại báo xanh "không còn gì thiếu" trong khi bảng ghi "Thiếu 1 khâu"). Mỗi việc hiện lịch sẽ áp (`moTaLich` + `KHUNG_GOI_Y`), trạng thái đang làm / xong / lỗi kèm lý do; danh sách được CHỐT khi bắt đầu làm và việc đã xong không làm lại khi "Thử lại N việc" (trước đó lỗi một phần mà bấm lại có thể tạo trùng việc).
- **Đổi hành vi có chủ đích:** KHÔNG cho tạo việc đăng công khai khi chưa chọn nơi đăng (trước đó tạo ra một việc không đăng được gì); nơi đăng trùng tên quy trình / kênh nguồn xếp lên đầu kèm chữ "trùng tên" nhưng KHÔNG chọn sẵn.
- **Cách kiểm thao tác ghi an toàn:** ở dev server chỉ đọc, bấm thật nút "Khép kín dây chuyền": proxy trả 403 cho từng việc nên thấy được đường lỗi từng dòng mà không tạo gì.
- **Thêm cùng ngày (người dùng dán lại hai gợi ý "chỉnh lịch trong hộp thoại" và "Chạy ngay khâu ①"):** mỗi việc sẽ tạo có nút lịch, bấm mở `LichChay` (khối chọn lịch DÙNG CHUNG với `HopThoaiViec`, `src/features/LichChay.tsx`) để chỉnh trước khi tạo; lịch sai (khoảng < 0,05 giờ) khoá nút làm. Xong mà có việc của khâu ① thì GIỮ hộp thoại và hiện "Chạy ngay khâu ①" (`chayViecNgay` với việc vừa tạo / bật, `POST /api/tang/{tầng}/viec` trả về việc có `id`). `LichChay` sửa luôn lỗi cũ: bấm "Tự chọn" khi giờ đang trùng một khung có sẵn thì ô giờ không hiện.
- **Kiểm đường THÀNH CÔNG mà không ghi gì:** Edge ẩn qua CDP bật `Fetch.enable` (`requestStage: "Request"`) cho `*/api/*`, GET cho đi tiếp, mọi POST/PUT/DELETE trả kết quả giả bằng `Fetch.fulfillRequest` (yêu cầu không tới proxy hay server). Trong script chèn bằng `node -e`, dùng `split("/")` thay regex (bẫy mất dấu `\`). Dừng dev server chỉ đọc bằng cách giết tiến trình đang nghe cổng 5174: dừng tác vụ nền chỉ tắt lớp `npx`, vite con vẫn giữ cổng.

## Nút xoá quy trình nằm trên hàng (26/11/2026)

Người dùng: "/quy-trinh thêm nút xóa quy trình". Nút cũ có sẵn nhưng nằm cuối phần mở rộng (dưới Lịch sử chạy, kiểu ghost) nên không ai thấy. Nay nút "Xoá" ở hàng thao tác cạnh "Sửa", khoá khi quy trình đang chạy (server cũng trả 409); hộp xác nhận kiểu danger, KHÔNG bắt gõ tên (tên tiếng Việt dài, gõ khác cách dựng dấu là không khớp), thay vào đó liệt kê việc lịch đang trỏ tới quy trình (`tham_so.workflow_id` hoặc `tham_so.quy_trinh` = tên) sẽ không chạy được nữa và lần chạy đang chờ sẽ bị bỏ.

## Kiểm bài đã đăng THẬT trước khi dọn Hoàn thành (27/11/2026)

Backend (repo autoreup, `kiem_bai_dang`) mở YouTube / TikTok Studio / Business Suite để xem bài; việc dọn chỉ dọn cụm đã thấy đủ bài. Ở đây: tab Hoàn thành của Kho có nhãn mỗi thẻ (Đã lên đủ nền tảng / Thiếu: … / Chưa kiểm bài đăng), các dòng nền tảng chưa ổn + nút "Mở thành phẩm để đăng lại", nút "Kiểm tra bài trên nền tảng" (`useThaoTac().kiemBaiDang`, `useKiemBaiDang` hỏi 3 giây/lần khi đang kiểm); "Dọn dẹp tất cả" chỉ gồm cụm đã kiểm đủ (gom kết quả theo `nguon` = mã video gốc, đủ khi số kết quả ≥ số thành phẩm và mọi kết quả `du`), cụm chưa đủ thì không có nút dọn (từ 14/12/2026, trước đó có "Vẫn dọn"). Kết quả việc `don_hoan_thanh` ở Việc lịch: tone warn "Giữ N video chưa đăng đủ". Mặc định dọn 1 ngày (Khép kín, HopThoaiViec, VongKhepKin).
- **Kiểm giao diện không ghi gì:** Edge ẩn chặn `GET /api/kiem-bai-dang` và trả bản sửa (một cụm "thiếu TikTok") để xem phần cảnh báo; mọi lệnh ghi trả 403 ngay trong trình duyệt.

## Đang xử lý phải thấy xoay; xem kết quả từng bước (27/11/2026)

Người dùng: thanh trên ghi "Đang xử lý 1" mà không có gì xoay, rồi "có xem luôn được kết quả của từng bước".
- **Tạm dừng tách khỏi Đang xử lý:** server đếm riêng `xu_ly.tam_dung` (trước đó gộp vào `dang_xu_ly`); trang Kết quả có nhóm hiển thị `tam_dung` (`nhomCua`: nhóm `dang_xu_ly` mà `flow` = paused), thanh trên thêm chip "Tạm dừng", Trạm 2 ghi "N tạm dừng". Dòng / bước / bước con đang chạy có `Xoay`.
- **Chip "N đang chạy":** `/api/activity` `jobs` chỉ là việc TẢI vào Kho, không gồm tác vụ lồng tiếng chạy tay; chip lấy `max(lần chạy quy trình đang chạy, xu_ly.dang_xu_ly)` để không đếm trùng.
- **Xem kết quả:** `features/kho/KetQuaBuoc.tsx` (`HopKetQuaBuoc`) đọc `GET /api/library/{mã}/stages/{khoá}/result` (kind empty / cues / translation / audio / video / image / info; bảng lời hiện 200 dòng mỗi lần vì video dài có vài nghìn dòng). Mỗi công đoạn trong nhóm của trang Kết quả có nút "Xem kết quả" (nhóm nhiều công đoạn: "Xem: <tên>"), kể cả khi công đoạn đang "Chờ": kết quả đã lưu (bản dịch) có thể có trước khi công đoạn được ghi nhận.
- **How to apply:** trạng thái "đang chạy" phải đến từ tín hiệu thật của server; số lệch giữa các chỗ (chip, trạm, trang Kết quả) là dấu hiệu server đếm sai, sửa ở server.

## Nâng cấp giao diện đợt 27/11/2026 (có sửa backend)

Người dùng: "hôm nay nâng cấp giao diện, có thể sửa backend để đáp ứng" (không chỉ trang cụ thể). Dò 17 trang trên dữ liệu thật (chỉ đọc), chọn chỗ yếu nhất để làm.
- **Kết quả video làm lại:** backend (repo autoreup, `san_sang.buoc_ket`, commit 541afdf) thêm cho mỗi dòng `/api/tang/ket-qua` `anh_bia`, `thoi_luong`, `tong_giay`, `buoc` (bước đang đứng: đang chạy → lỗi → chưa xong đầu tiên). Danh sách: ảnh bìa + câu "kẹt ở đâu, vì sao" trên từng dòng, gom theo nhóm khi xem "Tất cả" (nhóm "Đã đăng" chiếm ~95% nên GẬP mặc định), phím ↑/↓ (j/k) chuyển video, Esc bỏ chọn. Chưa chọn video thì bên phải là bảng quy trình × nhóm (bấm ô để lọc; chỉ hiện cột có số, cột toàn 0 ẩn để vừa khung 1280px), "Đang kẹt ở bước" (lọc `?buoc=<tên bước>`), "Cần xem trước" bấm được.
- **Chỉnh sửa video:** chưa có nguồn thì hiện lưới "Chọn nhanh từ Kho" (12 video mới nhất, gốc / thành phẩm) thay cho khung trống.
- **Sửa lỗi:** Việc lịch lộ khoá thô `tam_dung`; tiêu đề cột của Cấu hình quy trình lệch vì cột thao tác là `auto` (hàng tiêu đề rỗng nên rộng 0, hàng thật chứa nút): cột cuối phải rộng CỐ ĐỊNH ở cả hai lưới; **giao diện sáng mất sau mỗi lần tải lại**: `ghiLuu` lưu JSON (`"light"` có ngoặc kép) mà script đầu `index.html` so chuỗi thô, nay đọc qua `JSON.parse`.
- **Bẫy:** `cn` là `clsx` (không gộp lớp trùng), nên `className="w-12"` truyền vào `Meter` (đã có `w-full`) KHÔNG thắng: bọc trong khung rộng cố định. Ảnh trong hàng `flex` cần `self-start`, không thì bị kéo cao theo hàng dù có `aspect-video`. Script chụp đo cả vùng cuộn bên trong (`cuon`) nên ảnh "cả trang" của trang có danh sách cuộn riêng trông dài bất thường: không phải trang dài thật.

## Lượt lưu gần đây, tổng quan kênh, nhãn quy trình; BẤM THẬT các nút ghi trên bản cách ly (27/11/2026)

Người dùng: "ok, làm theo thứ tự đề xuất" (kế hoạch: 1 kết quả tải video, 2 nhãn "đang làm", 3 Kênh đã lưu, 7 thử thật nút ghi).
- **`features/kho/LuuGanDay.tsx`** (Tải video, Kênh đã lưu): `GET /api/library/jobs` (backend mới), lọc Đang chạy / Lỗi · bỏ qua / Đã vào Kho, lỗi kèm lý do, "Mở ở Kho", Huỷ (`useThaoTac().huyLuuKho`). Lỗi bắt đầu bằng "Video chỉ dành cho" là "Bỏ qua" (xám), không phải lỗi.
- **Kênh đã lưu chưa chọn kênh** (`TongQuanKenh`): số liệu từ `/api/profiles/stats` + việc lịch `crawl_mot_kenh` của từng kênh từ `useTang()`; KHÔNG mở danh sách video kênh nào (Bilibili 412).
- **Cấu hình quy trình:** "đang chạy" / "tạm dừng" / "chờ lưu thành phẩm" thay cho "N đang làm" (`stats.running/paused/finishing`, server cũ thì suy từ `active - finishing`).
- **Việc lịch:** để trống tên thì dùng tên gợi ý ("Lấy video: <kênh>", "Xử lý: <quy trình>"), trước đó nút "Tạo việc" khoá vì "Nhập tên việc" mà ô chỉ có chữ mờ trông như đã có tên.
- **Bấm thật (lần đầu từ khi gỡ giao diện cũ):** bản AutoReup cách ly cổng 8765 (dữ liệu mẫu tạo bằng script ngoài trước khi server chạy) + dev server 5174 `AUTOREUP_API=http://127.0.0.1:8765` (KHÔNG chỉ đọc) + Edge ẩn CDP bấm theo chữ trên nút (`tuongtac.mjs`, `cac-buoc.mjs` ở thư mục tạm của phiên; chốt an toàn: chỉ chạy khi `/api/library/<mã mẫu>` trả link `example.invalid`). 22 yêu cầu ghi (20 loại thao tác) đều 200: tạo / sửa / bật-tắt lịch / xoá quy trình, tạo / bật / sửa / xoá việc lịch, giới hạn tồn Kho, loại bỏ / khôi phục, chuyển vào quy trình, Hoàn thành / chuyển lại, duyệt tay / bỏ duyệt, xoá kênh, thêm / xoá nơi đăng. Lộ ra 1 lỗi thật: "Tạo và sửa tiếp" không mở khung sửa (backend trả bảng tổng quan, không có `id`; đã sửa ở autoreup 06a29a5). CHƯA thử: đăng thật / chạy thử đăng, lưu link (cần mạng), chạy quy trình.
- **Bẫy:** chuỗi JS chèn qua heredoc có `\n` thành xuống dòng thật trong mã trang (SyntaxError): dùng `String.fromCharCode(10)`. Kiểm giao diện ở trạng thái khó tạo thật: `Fetch.enable` + trả JSON giả cho riêng một GET (ví dụ `/api/library/jobs`).

## Tách code theo trang, đo tương phản giao diện sáng, nhãn series video nhiều phần (27/11/2026)

Người dùng: "ok, làm tiếp 4, 5, 6" (4 series video Bilibili nhiều phần, 5 tách code, 6 rà giao diện sáng cả 17 trang).
- **Tách code:** mọi trang `React.lazy` trong `App.tsx` (bảng `TRANG`, trang export theo tên nên bọc `then(m => ({ default: m.X }))`); `components/layout/KhungTrang.tsx` = Suspense (khung chờ) + bộ bắt lỗi quanh `<Outlet />` (lỗi tải chunk / lỗi vẽ chỉ hỏng vùng nội dung, thanh bên vẫn dùng được, đổi trang thì thử lại); trang đầu hiện xong thì tải sẵn mọi trang lúc rảnh (`requestIdleCallback`), nên chuyển trang vẫn tức thì; `vite.config.ts` tách thư viện thành `react` / `query` / `icons` / `vendor`. **Đo build:** trước MỘT file 827 KB; sau lần mở đầu ~370 KB (react 261, khung 42, query 34, icons 32) + chunk trang 0,4 đến 82 KB (Kho lớn nhất). `chunkSizeWarningLimit` hạ về 300 KB để chunk phình lại thì build báo.
- **Tương phản (WCAG 2, đo bằng script Edge ẩn + CDP: mọi chữ đang hiện, màu quy về sRGB qua canvas nên đúng cả `oklch`, nền chồng lớp theo alpha, bỏ chữ trên ảnh và thành phần bị khoá):** bản đầu có ~1.000 chữ dưới ngưỡng ở giao diện sáng, gần hết do 4 biến: `--subtle` sáng #8790a0 (3,2 trên trắng, 2,8 trên `surface-2`) → #656e80; `--subtle` tối #687387 (3,6 đến 3,8 trên thanh bên, vốn luôn tối) → #808ba0; `--ok` / `--warn` / `--run` sáng → #127035 / #8a5306 / #0966a6 vì chữ huy hiệu nằm trên nền chính màu đó 12% (`TONE_SOFT`). Sau khi sửa: 0 chữ dưới ngưỡng ở 18 trang và 4 hộp thoại, cả sáng lẫn tối (dấu "·" mờ ở Kết quả video là trang trí, đã `aria-hidden`).
- **How to apply:** thêm màu chữ mới thì kiểm ≥ 4,5:1 trên `surface-2` (nền thẻ / ô thấp nhất hay chứa chữ), không chỉ trên trắng. Trang mới phải thêm vào `TRANG` của `App.tsx`.
- **Danh sách phát (Kho):** phần của video Bilibili nhiều phần hiện nhãn server trả (`nhan`: "Phần 2", "Phần 1 (2/4)" cho mảnh đã chia, số trong bảng là `p * 1000 + k`), "Chưa có: Phần N" tính theo `p`; series `bili:<BV>` ghi "Các phần của video Bilibili nhiều phần".
- **Bẫy khi kiểm:** Git Bash đổi đối số "/day-chuyen" thành "C:/Program Files/Git/day-chuyen" (chụp nhầm trang 404): chạy script chụp với `MSYS_NO_PATHCONV=1`. Chụp CẢ TRANG `/kho` (cao tới 6000 px, nhiều ảnh) làm `Page.captureScreenshot` treo: trang nặng thì `FULL=0`.

## Lệnh kiểm giao diện `npm run kiem-giao-dien` (27/11/2026)

Mục 5 của kế hoạch nâng cấp: hai script chụp trang và đo tương phản trước đó chỉ nằm ở thư mục tạm của phiên làm việc. Nay là `scripts/kiem-giao-dien.mjs` (xem AGENTS.md, mục Kiểm tra); lần chạy đầu: 36/36 lượt (18 trang x sáng/tối) không lỗi.
- **An toàn:** phép thử chỉ đọc là POST vào `/api/__kiem-chi-doc__` (đường dẫn không có ở AutoReup): proxy chỉ đọc trả 403, lọt tới backend thật thì chỉ 404 nên không ghi gì. Bản đầu thử bằng `POST /api/workflows` là SAI (trỏ nhầm `BASE` vào server thường sẽ gửi yêu cầu tạo quy trình thật).
- **Bẫy:** dừng `npx vite preview` (tác vụ nền) KHÔNG giết tiến trình node con, cổng 5174 vẫn bị chiếm (đã gặp): script tự `spawn` thẳng `node node_modules/vite/bin/vite.js` nên tắt sạch; còn sót thì tìm theo cổng (`Get-NetTCPConnection -LocalPort 5174`) rồi kiểm dòng lệnh trước khi tắt.
- **Hộp thoại (thêm cùng ngày):** chi tiết video ở Kho (`?mo=`), sửa quy trình (`?sua=`), tạo việc lịch (bấm "Thêm việc", chỉ MỞ hộp), chi tiết ở Kết quả (`?id=`); mã lấy qua API GET, chỉ đo bên trong `dialog[open]`, hộp không mở được tính là lỗi. Lần đầu: 8/8 đạt. Chưa phủ: trạng thái sau khi bấm nút trong hộp.

## Nhịp xử lý / đăng, giới hạn chờ đăng theo quy trình, nút Tạm dừng quy trình (27/11/2026)

- **Dây chuyền:** dòng "Theo lịch: xử lý ~X/ngày · đăng ~Y/ngày" dưới tên mỗi quy trình (`NhipQuyTrinh`, dữ liệu `nhip` của `/api/tang/dieu-phoi`); xử lý nhanh hơn đăng thì màu cảnh báo kèm "thành phẩm dồn ~Z/ngày". Là trần theo lịch, không phải số thật.
- **Khối giới hạn (tầng Xử lý):** server đếm chờ đăng THEO TỪNG QUY TRÌNH (`cho_dang_theo: "quy_trinh"`, `cho_dang_theo_quy_trinh`): hiện mỗi quy trình một huy hiệu `số/giới hạn`; server cũ thì như trước (cả Kho).
- **Cấu hình quy trình:** đang chạy có nút "Tạm dừng" cạnh "Huỷ" (`POST /api/workflows/{id}/pause`); đang tạm dừng (`w.tam_dung`) có nhãn "Tạm dừng từ HH:MM" và nút "Chạy tiếp" thay "Chạy" (`/resume`). Lúc đang dừng, lần chạy có cả `cancel` nên nút Huỷ phải xét `!w.tam_dung` mới ghi "Đang huỷ..." (đã gặp: ghi nhầm "Đang huỷ..." khi tạm dừng). Cột thao tác 300px (trước 228px) ở CẢ hàng tiêu đề lẫn từng hàng.
- **Kiểm trạng thái khó tạo thật** (tạm dừng, đang dừng) mà không đụng app thật: lấy JSON `/api/workflows` thật, sửa vài quy trình, trả giả bằng `Fetch.fulfillRequest` trong Edge ẩn (script ở scratchpad), dev/preview vẫn chỉ đọc.

## Việc lịch "Kiểm đăng nhập AI web" (27/11/2026)

Backend (repo autoreup, `kiem_phien_ai`) thêm loại việc `kiem_phien_ai` ở tầng Xử lý; AI không qua hiện ở Cần chú ý (khoá `ai-phien:<mã>`, mức lỗi, link trang AI). Ở đây: nhãn loại ở `NHAN_LOAI`, `ketQuaViec` đọc `ai_dat` / `ai_loi` / `ai_bo_qua` ("N AI cần đăng nhập lại" tone err), hộp tạo việc chọn loại này thì đặt sẵn hằng ngày 20:30 và tắt khung giờ (khung đêm 22h–6h mặc định của tầng Xử lý sẽ dời nó sang 22:00, sau giờ cần kiểm).

## Thẻ "Thông báo của Windows" ở AI & hệ thống (27/11/2026)

Backend (repo autoreup, `thong_bao_windows`) hiện toast của Windows khi "Cần chú ý" có lỗi / cảnh báo mới. Ở đây: `useThongBao` (`GET /api/thong-bao`, `retry: false` để server cũ chưa có route thì hiện ngay câu "cần khởi động lại" thay vì thử lại mãi), công tắc (`batTatThongBao`), nút "Gửi thông báo thử" (`guiThongBaoThu`: server trả `{ok, loi}` chứ không ném lỗi, nên toast đọc `ok`), dòng lần báo gần nhất.

## Thẻ "Bản tin sáng" ở Tổng quan, cài đặt ở AI & hệ thống (28/11/2026)

Backend (repo autoreup, `ban_tin`) tạo bản tin mỗi sáng (mặc định 07:30) từ bản tin trước. Ở đây: `BanTinSang` (cột phải Tổng quan, trên "Đang chạy"): 4 ô số (xử lý xong + lỗi, bài mới lên, sẵn sàng đăng = chỉ thành phẩm đủ điều kiện, khác "chờ đăng" của thanh trên, cần chú ý), từng quy trình, video lỗi (link `/ket-qua?id=`), 5 bài mới lên; `dang === null` (bản tin đầu tiên) thì ô "Bài mới lên" là "–" kèm câu giải thích. Nút "Tạo ngay" (`taoBanTinNgay`; bản tin sáng hôm sau tính từ lúc này). Cài đặt `CaiDatBanTin` trong thẻ Thông báo của AI & hệ thống: ô giờ (lưu khi rời ô / Enter, không lưu mỗi lần gõ để khỏi bắn nhiều toast) + công tắc. Cảnh báo mới ở Cần chú ý (lịch trùng `lich-trung:*`, hạn mức Claude `claude-han-muc:*`) đi qua `CanChuY` có sẵn, không cần code riêng.

## Giới hạn "video chưa xử lý" theo từng quy trình (28/11/2026)

Backend (repo autoreup, `gioi_han_kho.dem_cho_kenh`) đổi giới hạn tồn của tầng Lưu trữ từ "cả Kho" sang "theo quy trình của kênh" (lỗi thật: 13 video của quy trình khác chặn quy trình Trẻ em đã hết video). Ở đây: `GioiHanKho` (tầng Lưu trữ) đọc `chua_xu_ly_theo` = "quy_trinh" thì hiện mỗi quy trình một huy hiệu `số/giới hạn` (giống tầng Xử lý) cộng huy hiệu "N video không thuộc quy trình nào" (`chua_xu_ly_ngoai_quy_trinh`); server cũ thì như trước. Cảnh báo "quy trình sắp hết / đã hết video" (`het-video:*`) đi qua `CanChuY` có sẵn.

## Thẻ "Lượt xem theo quy trình" ở Tổng quan (28/11/2026)

Backend (repo autoreup, `luot_xem`): sổ bài đã đăng + đo lượt xem mỗi ngày 07:00, chỉ đọc. Ở đây: `LuotXemQuyTrinh` (cột trái Tổng quan, dưới Dây chuyền): bảng quy trình × (bài, lượt xem, +24 giờ, TB / bài, theo nền tảng, bài nhiều lượt xem nhất), nút "Cập nhật" (`capNhatLuotXem`; `useLuotXem` hỏi 5 giây/lần khi `dang_chay`), dòng bài chưa có số (`loi_ds`) và ghi chú khi số Facebook là cột khác "Lượt xem" (`cot_dung`). Thẻ Bản tin sáng có dòng "Lượt xem 24 giờ qua" khi `gan_nhat.luot_xem`.
- **Bẫy tương phản ở Dây chuyền:** ô khâu ĐANG CHẠY từng tô `bg-run/8`, huy hiệu run bên trong có nền run riêng nên chữ còn 4,25:1 (chỉ lộ ra khi bộ kiểm chạy đúng lúc có khâu đang chạy). Nay nền `surface-2`. Đừng chồng nền tô màu dưới huy hiệu `TONE_SOFT`.

## Hộp "Đã lên rồi" có ô link, nút "Thêm link" (28/11/2026)

Backend (repo autoreup) chuẩn hoá link bài (`chuan_hoa_link_bai`) và tự tìm link YouTube theo tiêu đề khi kiểm bài đăng. Ở đây (`features/kho/ChiTietKho.tsx`): "Đã lên rồi" mở hộp riêng (không dùng `useConfirm` vì hộp chung không trả chữ đã gõ) có ô link không bắt buộc, nhắc "bản nháp / riêng tư thì chưa phải đã lên"; nơi đã đăng YouTube / TikTok mà `link` rỗng có nút "Thêm link" (bắt buộc nhập). `npm run kiem-giao-dien` thêm ca `kho-them-link` (thành phẩm Hoàn thành chưa có link, bấm "Thêm link" chỉ để MỞ hộp, đo hộp con bằng `dialog[open] ~ dialog[open]`; không có dữ liệu như vậy thì bỏ qua ca này).
- **Bẫy:** chạy `TRANG=/kho npm run kiem-giao-dien` trong Git Bash phải kèm `MSYS_NO_PATHCONV=1`, không thì script nhận đường dẫn Windows và lặng lẽ không kiểm trang nào.

## Dòng "YouTube Studio" (hạn chế bài đăng) trong thẻ Lượt xem (28/11/2026)

Backend (repo autoreup, `suc_khoe_bai`) đọc cột "Thông báo" và "Chế độ hiển thị" của YouTube Studio > Nội dung cuối mỗi lượt đo lượt xem, trả ở `han_che` của `/api/luot-xem` (và `GET /api/suc-khoe-bai`). Ở đây: `HanCheYoutubeDong` dưới bảng của `LuotXemQuyTrinh`: không có vấn đề thì một dòng xám "N bài, không bài nào bị hạn chế hay chưa công khai: 0 lượt xem là do chưa được đề xuất, không phải bị chặn"; có thì tối đa 5 dòng cảnh báo `kênh · tiêu đề: vấn đề` (phần còn lại ở Cần chú ý, khoá `yt-han-che:*`), kênh đọc lỗi thì một dòng riêng. Không có nút riêng: nút "Cập nhật" của thẻ đã chạy cả bước này.
- **Why:** người dùng hỏi vì sao YouTube / TikTok 0 lượt xem; cần phân biệt "bị chặn" với "chưa được đề xuất". TikTok Studio không có trường hạn chế trong dữ liệu danh sách bài nên chỉ có YouTube.

## Hiệu suất YouTube, "Trẻ em" và ảnh bìa của nơi đăng (28/11/2026)

Kế hoạch tăng độ phủ YouTube (người dùng: "làm 1 → 2 → 3 → 4 5 6"). Thẻ Lượt xem: `HieuSuatYoutubeKhoi` dưới dòng YouTube Studio, từ `han_che.tom_tat.hieu_suat` (Analytics 28 ngày: kết luận, tỉ lệ lượt xem theo nguồn Shorts / Tìm kiếm / Đề xuất, bảng từng kênh, chẩn đoán từng bài AutoReup theo phễu, 5 bài đầu rồi "Xem cả N bài"). Trang Đăng & nơi đăng: nơi đăng YouTube có công tắc "Trẻ em" (`tt.suaNoiDang`, hỏi xác nhận, `PUT /api/dang/dich/{mã}`), và mọi nơi đăng có dòng `AnhBiaGanNhat` (kết quả ảnh bìa của lần đăng gần nhất; YouTube "không cho đặt" thì gợi ý xác minh số điện thoại, video ≤ 3 phút là Shorts nên không báo).
- **Why:** số lượt xem không đủ để biết sửa gì; cần biết YouTube có hiển thị không, có ai bấm không. Kênh trẻ em từng bị khai "không dành cho trẻ em".
- **How to apply:** CTR, tỉ lệ nguồn server trả ở dạng phần trăm (2.9 = 2,9%), không dùng `phanTram()` (hàm đó nhân 100). Kiểu ở `HieuSuatYoutube`, `NoiDang.tre_em`, `NoiDang.anh_bia`.

## Bản Shorts trong form quy trình và Kho (28/11/2026)

Mục 6 của kế hoạch tăng độ phủ YouTube. Form quy trình (khối Thành phẩm): công tắc "Cắt thêm bản Shorts để đăng YouTube" (`shorts`) và ô độ dài 15–60 giây (`shorts_giay`, mặc định 50), cả hai là trường tuỳ chọn ở `TuyChonQt` vì quy trình cũ chưa có. Kho: thẻ thành phẩm có huy hiệu "Shorts" khi `MucKho.shorts` (server: `kho.la_shorts`).
- **How to apply:** bản Shorts là thành phẩm PHỤ của cùng video gốc (cùng `source_id`), đăng riêng lên YouTube sau video dài; đừng gộp nó với thành phẩm chính khi đếm "thành phẩm chờ đăng" mà không xem cờ `shorts`.

## Facebook chỉ đăng bản rút gọn + bình luận link YouTube (28/11/2026)

Form quy trình (khối Thành phẩm): "Facebook chỉ đăng bản rút gọn, bình luận link YouTube" (`fb_ngan`), số phút (`fb_ngan_phut`), số phút chờ trước khi bình luận (`fb_binh_luan_cho`), mẫu bình luận mỗi dòng một mẫu (`fb_binh_luan`, phải có `{link}`; tách dòng bằng `XUONG_DONG` vì chuỗi "\n" từng bị công cụ ghi thành xuống dòng thật làm hỏng JSX). Kho: huy hiệu "Bản Facebook" khi `MucKho.phu === "fb_ngan"`. Trang Đăng & nơi đăng: thẻ `BinhLuanFbThe` (`useBinhLuanFb`, `GET /api/binh-luan-fb`): trạng thái từng bài, "Đã có" / "Chưa có" cho bài đã bấm Đăng mà chưa thấy bình luận, khối đỏ "Tự chuyển về" / "Tôi đã chuyển về" khi phiên Facebook kẹt ở tư cách Page.
- **Trang Kết quả video (28/11/2026, người dùng gửi ảnh: "tôi không hiểu là đã cắt short or reels chưa"):** ba thành phẩm cùng tên không phân biệt được, và hai bước cắt bị ẩn (server loại khỏi `nhom` cùng cổng Studio). Nay mỗi thành phẩm có huy hiệu `LOAI_THANH_PHAM` (Video dài / Bản Shorts → YouTube / Bản rút gọn → Facebook) và độ dài (`ThanhPhamKetQua.phu`, `thoi_luong`); hai bước "Cắt bản Shorts", "Cắt bản rút gọn cho Facebook" hiện ở cột "Các bước độc lập" (server `san_sang.HIEN_DU_BO_QUA`).

## Xem trước phụ đề dùng chung khung "Chỉnh sửa tự động" (28/11/2026)

Người dùng (ảnh mục "Kiểu phụ đề in trên hình"): "cũng hiển thị ảnh preview như chỉnh sửa tự động và Vị trí phụ đề có thể tự canh được trên preview", rồi "hoặc dùng chung với chỉnh sửa tự động". `KhungDemo` nhận thêm `phuDe` ({ss, setSs, ghiCong}) và `chiPhuDe`: vẽ một dòng phụ đề mẫu theo đúng tỉ lệ của bộ vẽ ở server (`dot_phu_de`: cỡ chữ = % cạnh ngắn → `cqmin` với `containerType: "size"` trên khung; lề = % chiều cao; viền = cỡ × viền × 0,04, nhân đôi vì CSS vẽ nửa trong nửa ngoài; hộp nền lề ngang 0,35 cỡ chữ, rộng tối đa 90%), công cụ "Phụ đề": bấm / kéo đặt vị trí (1/3 trên = Trên, giữa = Giữa, 1/3 dưới = Dưới, lề tự tính từ điểm thả trừ nửa chiều cao dòng). Mục phụ đề hiện cùng khung (ảnh nền mẫu, vùng che, khung cắt chỉ để xem) với `chiPhuDe`; mục Chỉnh sửa tự động có thêm nút "Phụ đề" khi in phụ đề.
- **Lưu ý kiểm:** lúc làm, `npm run kiem-giao-dien` báo hộp "Quy trình: sửa" KHÔNG mở được trong 6 giây (không lỗi JS, ảnh chụp còn khung chờ dữ liệu) trong khi server đang bận lồng tiếng và `/api/workflows` trả 1,5–2,6 giây; người dùng dừng lượt kiểm lại với `WAIT=15000` và cho commit. Lần sau kiểm lại khi server rảnh; nếu vẫn không mở được thì xem `/api/workflows` có chậm đi vì `_ke_hoach_lam_not` nay tính công đoạn cho video đã đăng khi quy trình bật Shorts / bản Facebook.

## Công tắc "Hiện video đã dọn" ở Kho (28/11/2026)

Người dùng: "cần thêm nút hiển thị video đã dọn" (video đã xoá file giữ link vẫn hiện ở Video gốc kèm nhãn "Mất file"). Bản cũ có công tắc này ở tab Hoàn thành (chốt 11/11/2026) nhưng lúc chuyển sang React bị sót. Nay một công tắc chung cho tab Video gốc và Hoàn thành, nhớ ở `localStorage` `autoreup-web-kho-hien-da-don`, gửi `cleaned=true` ở MỌI tab (số trên các tab tính cả video đã dọn khi bật, server `counts.source_cleaned` / `counts.cleaned` cho nhãn nút). Thẻ đã dọn ghi "Đã dọn" (nền tối như nhãn thời lượng) thay cho "Mất file" đỏ, và "Đã dọn, giữ link" thay cho "Chờ xử lý".
- **Sửa kèm:** dòng tóm tắt bên phải hàng lọc ghi "N video (… mục gốc + thành phẩm)" ở MỌI tab với N là số cụm của tab Hoàn thành; nay chỉ ở tab Hoàn thành.
- **Kiểm trạng thái công tắc đang bật:** `kiem-giao-dien` nhận `LUU` (JSON các khoá localStorage đặt trước khi mở trang), ví dụ `MSYS_NO_PATHCONV=1 TRANG=/kho LUU='{"autoreup-web-kho-hien-da-don":true}' npm run kiem-giao-dien`.

## Hàng chờ xử lý có ảnh bìa, kéo thả xếp thứ tự (28/11/2026)

Người dùng (ảnh khối "Video sẽ chạy lần tới"): "cần hiển thị ảnh và hiển thị các video khác, chỗ này có thể sắp xếp thứ tự video chạy". `pages/quy-trinh/HangChoQt.tsx` thay khối cũ trong hàng mở rộng của Cấu hình quy trình: video làm nốt (từ `next`, `finishing`) ở trên; MỌI video chờ (`pick`, server trả đúng thứ tự sẽ chạy, tối đa 50) có ảnh bìa, số thứ tự, nhãn "Lần tới" cho các video lần chạy tới sẽ lấy (= số mục không phải làm nốt trong `next`); kéo thả (HTML5 drag, thả lên một hàng = lấy vị trí hàng đó) hoặc ⤒ ↑ ↓ gửi CẢ danh sách qua `useThaoTac().xepThuTuVideo` (`PUT /api/workflows/{id}/thu-tu`); "Về thứ tự mặc định" gửi rỗng. Đang lưu thì không đồng bộ lại theo server để khỏi nháy về thứ tự cũ (`dangLuu` ref). Trang nhận `?mo=<mã>` để mở sẵn một quy trình (dùng cho `kiem-giao-dien`).

## Tab Thành phẩm: khung chung cho các bản của một video gốc (28/11/2026)

**Đã thay 12/12/2026:** khung nhiều thẻ (`KhungVideoGoc`) thành MỘT thẻ mỗi video, xem mục "Tab Thành phẩm: mỗi video một thẻ". Đoạn dưới là lịch sử, trừ bẫy ảnh dọc trong khung `aspect-*` vẫn đúng.

Người dùng (ảnh ba thẻ rời: bản dài, Shorts, bản Facebook): "biết là tách riêng ra rồi nhưng trên giao diện cần đóng khung cho rõ vì reels and short đều là của 1 video dài". `KhungVideoGoc` (pages/Kho.tsx) gom thẻ theo `khoaCum` (= `source_id`), thứ tự bản dài → Shorts → bản Facebook (`hangBan`), đầu khung ghi tên + "Video dài + Shorts + Bản Facebook · dung lượng"; khung chiếm đúng số cột bằng số bản (`KHUNG_SPAN` / `KHUNG_COT`, tối đa 4), lưới `grid-flow-row-dense` để thẻ lẻ lấp chỗ trống cuối hàng. Video chỉ có một bản trong trang thì vẽ như cũ.
- **Sửa kèm:** thẻ Shorts cao vọt vì ảnh 9:16 đẩy khung `aspect-video` (min-height tự động của `aspect-ratio` khi overflow visible): thêm `overflow-hidden` cho khung ảnh. Gặp lại ở chỗ khác có ảnh dọc trong khung `aspect-*` thì sửa y như vậy.
- Trang Kho nhận `?tab=product|completed|excluded` (kiểm bằng `TRANG="/kho?tab=product"`); từ 29/11/2026 mọi bộ lọc đều trên URL, xem mục "Bộ lọc trang Kho nằm trên URL".

## Hàng chờ đăng của từng việc đăng thành phẩm (28/11/2026)

Người dùng: "giống như quy trình thì studio cũng cần có hàng chờ cho từng lịch". `features/HangChoDang.tsx` (giống `HangChoQt`): mỗi dòng việc `dang_thanh_pham` của `DongViec` có nút "Hàng chờ" mở hàng chờ của riêng việc đó (`useHangChoDang`, chỉ hỏi khi mở; `?hang=<mã việc>` mở sẵn, dùng cho `kiem-giao-dien`): ảnh bìa, loại bản (Video dài / Shorts / Bản Facebook), nơi đăng, trạng thái (Chưa đủ điều kiện bấm được sang Kết quả video), "Lần tới"; kéo thả hoặc ⤒ ↑ ↓ gửi cả danh sách qua `useThaoTac().xepThuTuDang`, "Về thứ tự mặc định" gửi rỗng. "Lần tới" tính lại tại chỗ theo đúng luật server (sẵn sàng đầu tiên, tối đa `limit`) để vừa xếp là thấy. Server chưa nạp bản mới (404 "Not Found") thì hiện câu nhắc nạp lại thay vì lỗi.
- **Sửa kèm:** `DongViec` hiện tên việc tối đa 2 dòng và bỏ tiền tố trùng với nhãn loại việc ("Đăng thành phẩm: Cậu Vàng Review" hiện "Cậu Vàng Review", dòng phụ đã ghi "Đăng thành phẩm ·"; tooltip giữ tên đủ): cột tên hẹp ở trang Đăng (1280px) từng cắt còn "Đăng thành phẩm: ..." nên không biết việc của Page nào.
- **Kiểm:** Edge ẩn + `Fetch.fulfillRequest` trả JSON giả cho riêng GET `/hang-cho` (dev server chỉ đọc), bấm ↑ thấy thứ tự đổi tại chỗ và PUT bị chặn 403.

## Bộ lọc trang Kho nằm trên URL (29/11/2026)

Người dùng (ảnh trang `/kho`, mũi tên chỉ thanh địa chỉ): "đưa các filter lên param url luôn". `pages/Kho.tsx` đọc mọi bộ lọc từ URL (nguồn duy nhất, ghi bằng `replace` như trang Kết quả nên không chồng lịch sử): `tab` (source mặc định, không ghi; product | completed | excluded | series | links | don), `q` (tìm tiêu đề), `nen_tang`, `kenh`, `trang_thai` (todo | active | done | error, chỉ tab Video gốc, đổi tab thì bỏ), `xep` (title | duration | size | status), `da_don=1`, cùng `mo` (hộp chi tiết) có sẵn. Giá trị lạ của `tab` / `trang_thai` / `xep` coi như không lọc.
- **Ô tìm** giữ chữ đang gõ ở state, chữ đã ổn định (`useDeferredValue`) mới ghi `q`; `q` trên URL đổi từ ngoài (bấm "Kho video" ở thanh bên ra `/kho` trơn) thì ô tìm theo URL. `da_don`: URL có thì theo URL, không có thì theo lựa chọn đã nhớ ở `localStorage` (quyết định 11/11/2026) và ghi `da_don=1` lên URL. Ô chọn nền tảng / kênh luôn có giá trị đang lọc dù danh sách server trả chưa có (đang tải, hay giá trị từ link cũ).
- **Bẫy:** hai lần `setSearchParams` trong CÙNG một nhịp đều dựng từ `sp` cũ nên lần sau đè lần trước; các effect ghi URL ở đây chỉ chạy khi thật sự khác URL nên lúc mở trang nhiều nhất một effect ghi. Thêm effect ghi URL nữa thì gộp vào một lần `datSp`.
- **Đã kiểm:** `kiem-giao-dien` với `TRANG='/kho?nen_tang=Bilibili&trang_thai=todo&xep=size&q=...'` (sáng / tối, 0 lỗi) và kịch bản thao tác ở scratchpad (preview CHỈ ĐỌC + Edge ẩn, mọi /api không phải GET bị chặn trong trình duyệt): đổi tab / nền tảng / xếp / gõ tìm / trạng thái đều hiện lên URL, tải lại giữ nguyên, bấm "Kho video" ở thanh bên xoá hết, `?tab=series` mở Danh sách phát.

## Kết quả video: quy trình đang có trước, quy trình đã xoá tối màu (29/11/2026)

Người dùng: "sort theo các quy trình chưa xoá hiện tại, còn các quy trình xoá rồi thì làm tối màu đi". Bảng "Theo quy trình" xếp quy trình đang có trước, rồi phần "Quy trình đã xoá" (chữ và số `text-subtle`), "Chưa rõ quy trình" cuối; ô lọc quy trình để quy trình đã xoá trong `<optgroup>` riêng.

- **Why lấy từ server:** biết quy trình nào còn phải có danh sách quy trình; `/api/workflows` nặng (~1,2 giây, 400 KB, đo 29/11/2026) nên không tải ở trang này. AutoReup trả `quy_trinh_hien_co` trên từng dòng `/api/tang/ket-qua` (so ĐÚNG tên, không đoán theo tên gần giống: tên cũ của quy trình đã đổi tên như "Ăn gì hôm nay" cũng tính là đã xoá).
- **How to apply:** chỉ `=== false` mới làm mờ (`tenDaXoa` ở `KetQua.tsx`); server cũ chưa có trường thì không mờ gì. Đã kiểm bằng phản hồi giả đánh dấu theo danh sách quy trình thật (preview CHỈ ĐỌC + Edge ẩn) và `kiem-giao-dien TRANG=/ket-qua` (sáng / tối, 0 lỗi).

## Cấu hình quy trình dời vào Việc lịch › Xử lý video; lịch tự chạy = việc lịch (29/11/2026)

Người dùng: "chuyển auto run job ở quy trình vào bên màn hình này luôn cho đồng bộ", "chuyển luôn cấu hình quy trình qua luôn" (chọn chuyển cả trang). Trang "Cấu hình quy trình" (`/quy-trinh`) và mục của nó ở thanh bên đã gỡ: `DanhSachQuyTrinh` (`pages/quy-trinh/QuyTrinh.tsx`) nằm trong tab Xử lý video của `ViecLich.tsx`; `/quy-trinh` (component `QuyTrinh`) chỉ chuyển tiếp sang `/lich?tang=xu_ly` giữ `sua` / `ten` / `mo` (và `wf` của link server cũ thành `mo`, nhận cả mã lẫn tên). Cột "Lịch tự chạy" (`OLich`) đọc việc `chay_quy_trinh` của quy trình từ `useTang()`: công tắc bật / tắt đúng việc đó, bấm chữ mở `HopThoaiViec` sửa việc, chưa có việc thì mở hộp tạo việc điền sẵn ("Xử lý: <tên>", bật). Hộp sửa quy trình bỏ phần lịch, không gửi `schedule` nữa (server luôn tắt lịch riêng).

- **Why:** hai bộ hẹn giờ song song từng chạy một quy trình gấp đôi; server nay chỉ còn việc lịch (xem `autoreup/docs/memory/quan-ly-quy-trinh.md`).
- **How to apply:** link tới quy trình dùng `/lich?tang=xu_ly&sua=<mã>` (hoặc `ten=`, `mo=`). `datSua` giữ các tham số khác của URL (đừng `setSp({sua})` trơn: mất `tang`). `kiem-giao-dien` có hộp "Quy trình: sửa" và "Quy trình: lịch tự chạy".

## Hộp "Thêm video vào Kho bằng link" chọn được quy trình (29/11/2026)

Người dùng: "chỗ này thêm chọn Quy trình". `ThemLink.tsx` có ô "Quy trình xử lý" (mặc định "Theo nguồn của quy trình (không gán)"), gửi `workflow_id` kèm `POST /api/library/batch`; nhớ lựa chọn ở localStorage `autoreup-web-them-link-quy-trinh` (quy trình đã xoá thì về mặc định). Danh sách lấy bằng `useQuyTrinhNhe` (`GET /api/workflows/nhe`, chỉ hỏi khi hộp mở) chứ không `useQuyTrinh` (`/api/workflows` ~1,2 giây). Video đã có trong Kho không bị đổi quy trình (ghi chú sau khi lưu nhắc dùng "Chuyển vào quy trình").

## Trang Kho lọc theo quy trình (29/11/2026)

Người dùng: "/kho cho lọc theo quy trình", "cái nào không có trong quy trình thì ở mục khác". Ô "Mọi quy trình" cạnh ô kênh, tham số URL `quy_trinh` (mã quy trình, hoặc `khac` = "Khác (không thuộc quy trình nào)"), gửi sang `GET /api/library` cùng tên; danh sách từ `useQuyTrinhNhe`. Mã trên URL không còn trong danh sách thì hiện "Quy trình đã xoá" thay vì mất lựa chọn. Server quyết định video thuộc quy trình nào (xem `autoreup/docs/memory/tai-video-va-kho.md`). Đã kiểm `kiem-giao-dien` với `/kho?quy_trinh=khac` và `/kho?tab=product&quy_trinh=<mã>` (sáng / tối, 0 lỗi).

## Công tắc đăng ngay trên dòng quy trình; bình luận link YouTube tách riêng (29/11/2026)

Người dùng: "Bình luận link youtube tách ra thành chức năng riêng", rồi "đưa ra bên ngoài luôn cho dễ thấy, mỗi lần tìm và thao tác phải vào edit quy trình (phiền)". Dòng quy trình mở rộng (`TuyChonDang` trong `pages/quy-trinh/QuyTrinh.tsx`) có khối "Đăng thành phẩm": Shorts (giây), Facebook chỉ đăng bản rút gọn (phút đầu), Bình luận link YouTube dưới bài Facebook (phút chờ, mẫu bình luận sửa tại chỗ); đổi là lưu ngay qua `useThaoTac().suaTuyChonQuyTrinh` (PUT nguyên `options` đã gộp, như hộp Sửa); ô số lưu khi rời ô / Enter (`SoLuu`), bật bình luận phải xác nhận vì là công khai. Dòng thu gọn có một dòng tóm tắt các tuỳ chọn đăng đang bật. Hộp Sửa tách hai công tắc; `binhLuanBat` (`kieu.ts`) = `fb_binh_luan_bat`, chưa đặt thì theo `fb_ngan` (giống server).

- **Bẫy:** đừng chạy `npx prettier --write` trên file của repo này: không có cấu hình prettier và code không theo một độ rộng dòng cố định, prettier mặc định (80 cột) viết lại cả file (đã gặp 29/11/2026: +695 dòng, phải dựng lại từ HEAD).

## Hộp việc đăng: nơi đăng gom theo nền tảng, có ảnh đại diện (29/11/2026)

Người dùng (ở `/lich?tang=studio`, hộp sửa việc đăng): "sort theo nền tảng và hiển thị thêm avatar hình như đã có lưu". Ô "Nơi đăng" của `HopThoaiViec` gom theo nền tảng (YouTube → Facebook → TikTok → nền tảng lạ, `THU_TU_NEN_TANG`), mỗi nhóm có tiêu đề, trong nhóm xếp theo tên (`localeCompare` "vi"); mỗi nơi có ảnh đại diện server đã chụp (`GET /api/dang/anh/{id}`, `?v=anh_luc` để đổi ảnh là thấy ngay), lỗi / chưa có ảnh thì chữ cái đầu. Component dùng chung `features/AnhNoiDang.tsx` (trang Đăng & nơi đăng dùng lại, thay `AnhNoi` riêng của nó).

## Trung tâm điều hành: nhìn lướt trước, chi tiết khi cần (29/11/2026)

Người dùng: "trung tâm điều hành nhiều chữ quá đọc bị lú". Trang dài 2780 px → 1356 px mà không bỏ thông tin: bỏ dòng mô tả dưới tiêu đề trang và các khối; `VongKhepKin nhe` (bỏ đoạn giải thích, dòng phụ của trạm thành chú thích khi rê chuột, chú thích vòng về); ô số chỉ tên + số (giải nghĩa ở `title`); "Cần chú ý" mỗi mục một dòng + nút xử lý + "▾" mở đoạn giải thích; "Quy trình lớn" tên + 3 vạch (lý do ở `title`); "Lượt xem" 4 cột, cột phụ + cảnh báo + khối YouTube Studio / Analytics sau "Chi tiết", thu gọn vẫn có một dòng nhắc vấn đề; Bản tin sáng 4 ô số + lượt xem, danh sách sau "Chi tiết"; AI / Hệ thống chỉ hiện mục có vấn đề, mục ổn gộp một dòng "Xem tất cả"; Hiệu quả công đoạn thu gọn, tiêu đề phụ chỉ "Chậm nhất / hay lỗi nhất".

- **How to apply:** thêm khối mới vào trang này thì giữ đúng kiểu: mặc định chỉ số / trạng thái / tiêu đề một dòng, chi tiết sau `useMo(khoa)` + `NutMo` (nhớ ở localStorage `autoreup-web-tq-mo-<khoá>`) hoặc `title`; việc cần người làm thì luôn hiện (dòng nhắc, huy hiệu "N cần xem"), không giấu sau nút.

## Câu mô tả trang / khối nằm sau ⓘ (29/11/2026)

Người dùng (về câu dưới tiêu đề trang Dây chuyền): "mấy câu này nên để vào icon chấm than ai muốn xem thì xem tránh tốn diện tích, sửa cho các page khác luôn". `GoiY` (`components/ui/core.tsx`): nút ⓘ cạnh tiêu đề, rê chuột / Tab tới thì hiện, bấm thì ghim, bấm ra ngoài hoặc Esc để đóng; `PageHeader` / `CardHeader` nhận `goiY`. Đã đổi 43 câu `sub="..."` cố định ở 21 file (script chỉ đổi bên trong thẻ `PageHeader` / `CardHeader`, không đụng `sub` của `Dialog`) và tách 4 chỗ trộn mô tả + số liệu (Kho, Thứ tự dịch, Bình luận link YouTube, Tác vụ lồng tiếng gần đây); đoạn giải thích của "Vòng tự động khép kín" cũng vào ⓘ.

- **Why ⓘ chứ không "!":** người dùng nói "icon chấm than", nhưng dấu "!" trong app đang mang nghĩa cảnh báo (Cần chú ý, lỗi); ⓘ là dấu chuẩn cho "giải thích". Muốn đổi thì chỉ sửa icon trong `GoiY`.
- **How to apply:** quy ước ghi ở `AGENTS.md` (Quy ước): mô tả cố định → `goiY`, số liệu → `sub`, cảnh báo nguy hiểm không giấu.

## Dây chuyền: nhóm 1 (gọn chữ, Dự trữ, điểm nghẽn, avatar, sắp xếp) (29/11/2026)

Người dùng xin gợi ý "cho chuyên nghiệp", rồi "làm nhóm 1 cho trang dây chuyền". Bảng (`pages/DayChuyen.tsx`): ô khâu chỉ trạng thái + số (lý do ở `title`); **điểm nghẽn** = khâu đầu tiên Lỗi, không có thì khâu đầu tiên Đang chờ (không tính khâu đang chạy; từ 09/12/2026 server quyết, xem mục "Điểm nghẽn do server quyết"), có nhãn "Điểm nghẽn" và nút gợi ý đầu tiên của server (`hanh_dong[0]`, `HanhDongNut`, chữ xuống dòng khi ô hẹp, không mở ngăn chi tiết); ô Đăng có ảnh đại diện nơi đăng của việc đăng ĐANG BẬT; cột **Dự trữ** = video chờ ÷ nhịp xử lý/ngày và thành phẩm chờ đăng ÷ nhịp đăng/ngày (`q.nhip`, đỏ < 1 ngày, vàng < 2) + thanh cân bằng xử lý / đăng (vàng khi xử lý nhanh hơn đăng > 0,5/ngày); tiêu đề cột dính dưới thanh trên (`sticky top-[57px]`, thanh trên `h-14` + viền); sắp xếp "Cần xem trước / Sắp cạn trước / Theo tên" (localStorage `autoreup-web-day-chuyen-xep`); vòng khép kín bản `nhe`. Ngăn chi tiết giữ đủ chữ.

- **Đo trên dữ liệu thật lúc làm:** Reup trực tiếp còn 0,8 ngày, Thơ Phạm 0,4 ngày video chờ xử lý (đỏ).

## Việc lịch: gọn chữ, lịch sử gộp lần lặp, sửa kết quả "Chạy quy trình" in JSON (29/11/2026)

Người dùng gửi `/lich` ngay sau khi làm nhóm 1 cho Dây chuyền (hiểu là làm tương tự). Thẻ 3 tầng bỏ dòng mô tả (thành `title` của thẻ); "Giới hạn để đỡ tốn ổ cứng" đưa đoạn giải thích vào ⓘ; "Việc của tầng" đưa "Vào / Ra" vào ⓘ; `DongViec` (dùng cả ở Dây chuyền, Đăng) chỉ hiện câu kết quả phụ khi kết quả vàng / đỏ, còn lại là chú thích; Lịch sử chạy gộp các lần của CÙNG việc + cùng kết quả (kể cả xen kẽ với việc khác) thành "×N · từ HH:MM" ở vị trí lần gần nhất (25 dòng → 7 dòng trên dữ liệu thật).

- **Lỗi đã sửa:** kết quả việc `chay_quy_trinh` (`tang_xu_ly._tong_ket`: `trang_thai, xong, loi, bo_qua`) không có nhánh trong `ketQuaViec` nên hiện "Xong · {"trang_thai": ...}" (danh sách việc + lịch sử, cả ngăn chi tiết Dây chuyền); nay "Xử lý xong N video" / "Xử lý xong N, lỗi M video" / "Không có video để xử lý", thêm `khong_ro`. Nhận theo khoá (`xong` + `bo_qua`) chứ không theo loại việc, để lịch sử của việc đã xoá cũng đọc được.

## AI & hệ thống: gọn chữ (29/11/2026)

Người dùng gửi link `/he-thong` (cùng loạt "nhiều chữ quá"). 1787 px → 1250 px: AI đang dùng thành bảng một dòng mỗi AI (giờ đăng nhập ở `title`; lý do không sẵn sàng, đang nghỉ, lỗi lần gọi vẫn hiện), AI đang tắt gộp một dòng mở được; Máy và công cụ một dòng mỗi mục (chi tiết đỏ / vàng khi có vấn đề); Cơ sở dữ liệu bỏ dòng lặp (chi tiết lên `sub`); câu giải thích của Thông báo Windows và Bản tin sáng vào ⓘ; Lỗi gần đây hai dòng (nguồn nối sau tiêu đề, chi tiết một dòng, đủ chữ ở `title`).

## Trang "AI dịch" gộp vào AI & hệ thống (29/11/2026)

**Đã đảo lại 09/12/2026:** các tab AI tách ra trang Quản lý AI (`/ai`), xem mục "Quản lý AI tách khỏi Hệ thống". Đoạn dưới là lịch sử.

Người dùng: "gộp /ai vào quản lý chung luôn". `HeThong.tsx` có hàng tab "Tổng quan | Thứ tự dịch | AI web chat | API key | Lấy lời từ video" (`?tab=` thu_tu | web | key | loi_goc, không có = Tổng quan); nội dung các tab AI là `NoiDungAi` của `pages/AiDich.tsx` (tách khỏi trang cũ, `CAC_TAB_AI`, `laTabAi`). `/ai` (component `AiDich`) chỉ còn chuyển tiếp sang `/he-thong?tab=<tab cũ hoặc thu_tu>`; link server `ai.html` → `/he-thong?tab=thu_tu` (trước là tab mặc định của trang cũ). Mục "AI dịch" ở thanh bên đã gỡ; tìm trang (Ctrl K) bằng "ai dich", "key", "web chat" ra AI & hệ thống.

## Trang "Nhật ký lỗi" gộp vào AI & hệ thống (29/11/2026)

**Từ 09/12/2026:** tab "Lỗi AI web" nằm ở Quản lý AI (`/ai?tab=loi_ai`), "Lỗi xử lý" vẫn ở Hệ thống (`/he-thong?tab=loi`).

Người dùng gửi link `/nhat-ky` ngay sau "gộp /ai vào quản lý chung luôn" (hiểu là gộp tương tự). AI & hệ thống thêm hai tab "Lỗi xử lý" (`?tab=loi`) và "Lỗi AI web" (`?tab=loi_ai`, có số lỗi mới màu vàng trên tab), nội dung là `LoiXuLy` / `LoiAiWeb` của `pages/NhatKy.tsx`; `/nhat-ky` (component `NhatKy`) chỉ còn chuyển tiếp (`?tab=ai` → loi_ai, còn lại → loi), link server `log.html` (`?tab=ai` / `#ai` → loi_ai). Mục "Nhật ký lỗi" ở thanh bên đã gỡ, số lỗi AI web mới chuyển sang mục AI & hệ thống; dòng "Lỗi AI web chưa xem" của Máy và công cụ (server trỏ `log.html` trơn) mở thẳng tab Lỗi AI web. Mỗi lỗi xử lý gọn còn hai dòng (giờ + loại một hàng, nguồn nối sau tiêu đề, lý do 2 dòng, bấm lý do để xem đủ).
- **Bẫy khi kiểm:** `TRANG` của `kiem-giao-dien` tách bằng DẤU CÁCH (`TRANG="/a /b"`), dấu phẩy làm cả chuỗi thành một trang và chỉ kiểm trang đầu.

## Kết quả video: "Đã đăng" thay cho "Cần làm lại"; video đã dọn ẩn các bước (29/11/2026)

Người dùng gửi trang Kết quả của một bản Shorts ("Cắt bản Shorts: Cần làm lại", bấm Làm lại báo "có thể đã dọn khỏi Kho"), rồi "nếu đã dọn khỏi kho thì hiển thị đã dọn khỏi kho, chứ sao lại còn bước". Lỗi thật ở server: video ĐÃ ĐĂNG bị đặt lại và dựng lại thành bản dài thứ hai (xem `autoreup/docs/memory/quan-ly-quy-trinh.md`, mục "Video đã đăng không bao giờ bị đặt lại"). Ở đây: chi tiết có `ban_dai_da_dang` thì đầu trang có huy hiệu "Đã đăng" + dải xanh "Bản dài đã đăng ... Mở bài đã đăng"; bước mang `da_dang` hiện huy hiệu "Đã đăng" (tone ok) thay cho "Cần làm lại", không có dòng "Cần xong trước", server bỏ sẵn nút Làm lại (trừ Shorts / bản Facebook). `da_don` thì huy hiệu "Đã dọn", dải "Đã dọn khỏi Kho lúc ..." và các bước ẩn sau nút "Xem các bước đã chạy".

## Quy ước tên việc lịch; khối "Việc hệ thống" riêng (29/11/2026)

Người dùng: "sửa lại tên cho chuyên nghiệp và dễ dàng phân biệt và thao tác", rồi "hệ thống dọn tách div ra". Quy ước tên `<tên quy trình> · <chi tiết>` / `Hệ thống · <việc>` (giống `autoreup/backend/tang/services/ten_viec.py`, xem `autoreup/docs/memory/csdl-va-ba-tang.md`): `tenViec`, `chiTietNoiDang`, `NHAN_CHE_DO` ở `src/api/viec.ts`, dùng cho tên gợi ý của `HopThoaiViec`, việc do `KhepKin` tạo và nút tạo lịch của quy trình. Việc lấy video tìm dây chuyền theo `QuyTrinhLon.kenh` (`"<Nền tảng>/<tên kênh>"`); việc chạy quy trình lấy `QuyTrinhLon.mode` (server mới có từ hôm nay).
- **Trang Việc lịch:** việc dây chuyền xếp theo tên (`xepTheoTen`) để cùng một dây chuyền nằm cùng vị trí ở cả ba tầng; loại việc trong `LOAI_HE_THONG` (dọn Hoàn thành, kiểm đăng nhập AI, quét kênh, quét Nội dung) nằm ở Card riêng "Việc hệ thống" bên dưới, dòng bỏ tiền tố "Hệ thống · " (`DongViec heThong`, tooltip giữ tên đủ).
- **Kiểm:** `npm run build`, `kiem-giao-dien` với `TRANG="/lich?tang=luu_tru /lich?tang=xu_ly /lich?tang=studio"` (0 lỗi, ảnh chụp đúng hai khối).

## Trang Cài đặt `/cai-dat` (30/11/2026)

Người dùng: "còn thiếu menu setting". Hộp Cài đặt (bánh răng) của giao diện cũ bị sót khi chuyển sang React: phần AI, thông báo, sao lưu CSDL đã có chỗ ở AI & hệ thống, còn ba phần KHÔNG có ở đâu: cookie đăng nhập để TẢI video (`/api/cookies*`: nhập cookies.txt, đăng nhập bằng cửa sổ riêng, làm mới, xoá, hạn), công tắc tải Bilibili qua snapwc.com (`/api/snapwc`), sao lưu / khôi phục cấu hình (`GET /api/backup`, `POST /api/backup/restore`). Nay là trang `pages/CaiDat.tsx` (mục cuối nhóm Hệ thống của thanh bên, số đỏ / vàng khi cookie đã / sắp hết hạn) kèm khối lối tắt tới các cài đặt ở trang khác; thao tác ghi ở `useThaoTac()` (`nhapCookie`, `xoaCookie`, `dangNhapCookie`, `huyDangNhapCookie`, `lamMoiCookie`, `batTatSnapwc`, `khoiPhucCauHinh`).
- **Sửa kèm:** mục "Cần chú ý" cookie hết hạn có `do: "settings"` (chuỗi, không có `href`) mà Tổng quan chỉ hiểu `do.kieu === "lam_lai_buoc"`, nên mục đó không có nút nào; nay hiện "Mở Cài đặt" → `/cai-dat`.
- **Cố ý không chuyển:** giọng đọc, đầu ra, thể loại dịch, kiểu phụ đề của hộp cũ (mặc định lưu ở trình duyệt, khoá `clipnest-settings`, cho form cũ): nay là tuỳ chọn của từng quy trình. Bản sao lưu cũng không còn khoá `browser`.
- **How to apply:** đăng nhập để TẢI video (cookie yt-dlp, trang này) khác đăng nhập để ĐĂNG bài (hồ sơ trình duyệt `dang-*`, trang Đăng & nơi đăng). Các thao tác ghi của trang CHƯA bấm thật (chỉ build, `kiem-giao-dien` chỉ đọc và mở hộp xác nhận xoá cookie): "Đăng nhập" mở cửa sổ trình duyệt thật trên máy, đừng bấm khi kiểm tự động.

## Nghe thử giọng lồng tiếng (30/11/2026)

Người dùng: "nghe thử các giọng lồng tiếng ở màn hình nào", rồi "làm cả hai". Giao diện cũ có nút loa ở hộp Cài đặt › Giọng đọc và form Quy trình 1; bản React bị sót (không màn hình nào nghe thử được). Nay `features/giong/NgheThu.tsx`: bộ phát DÙNG CHUNG (mỗi lúc một mẫu, bấm loa khác / bấm lại thì dừng; `useDungKhiRoi` dừng khi rời trang / đóng hộp), `NutNgheThu`, `tenGiong`, `nhomTheoKieu` (gom theo phong cách Kể chuyện / Đọc truyện / Tự nhiên / Tin tức, edge-tts cuối). Dùng ở: khối "Nghe thử giọng lồng tiếng" của trang Cài đặt (mọi giọng theo ngôn ngữ, lọc Nữ / Nam, tốc độ, ô "Văn bản nghe thử" nhớ ở localStorage `autoreup-web-van-ban-nghe-thu`) và `FormTuyChon` (hộp Sửa quy trình + Chạy thủ công tuỳ chọn riêng): nút loa cạnh ô chọn giọng; bật "Tự nhận giọng nam/nữ" thì mỗi ngôn ngữ một dòng loa Nữ / Nam.
- **Phát đúng giọng máy chủ sẽ dùng:** `giongCho` chép luật `quy_trinh._build_request` (trùng `gender` mà không có `voices_by` thì `voices`, không thì `voices_by[giới tính]`, rỗng = máy chủ tự chọn giọng `default`).
- **Có văn bản nghe thử** thì mọi nút loa (kể cả trong hộp Sửa quy trình) đọc văn bản đó bằng POST; không thì GET câu mẫu. POST /api/dub/sample không ghi gì nên không qua `useThaoTac`, nhưng proxy chỉ đọc vẫn chặn nó (đường lỗi hiện toast).
- **Đã đo (máy này):** VieNeu lần đầu ~12 giây (khởi động), sau đó 1,8 đến 3 giây; edge-tts dưới 1 giây. Thử bấm thật bằng Edge ẩn + CDP trên preview chỉ đọc (cờ `--autoplay-policy=no-user-gesture-required`, script ở scratchpad): 13/13 bước đạt. `kiem-giao-dien` thêm ca "Quy trình: giọng đọc" (mở mục Âm thanh và dịch).
- **Bẫy:** gửi JSON có dấu tiếng Việt bằng `curl --data '...'` trong Git Bash ra 400 "error parsing the body" (sai mã hoá dòng lệnh Windows): ghi thân yêu cầu ra file rồi `--data-binary @file`.

## Logo kênh ở ô chọn nguồn của hộp Sửa quy trình (04/12/2026)

Người dùng (ảnh mục "Nguồn (video gốc trong Kho)"): "các kênh hiển thị thêm logo". Mỗi chip "Nền tảng/Kênh" có ảnh kênh nhỏ (`features/AnhKenh.tsx`, dùng chung với trang Kênh đã lưu); chip chỉ có nền tảng thì không có ảnh; rê chuột thấy tên tiếng Việt (`name_vi`) nếu có.
- **Nguồn ảnh:** chỉ "Kênh đã lưu" (`GET /api/profiles`, trường `avatar`) có ảnh; mục Kho không có ảnh hay mã kênh (`channel_url` của Bilibili là null), nên ghép theo nền tảng + tên kênh ĐÚNG như Kho ghi (`traKenh`). Kênh chưa lưu hoặc đã đổi tên thì hiện chữ cái đầu (lúc làm: 5/8 kênh trong Kho có ảnh). Muốn đủ ảnh thì lưu kênh ở Kênh đã lưu, hoặc backend phải trả ảnh kênh trong `groups` của `/api/library`.
- Ảnh Bilibili (hdslb.com) cần `referrerPolicy="no-referrer"`.

## Kết quả kiểm bài ghi rõ của bản nào (06/12/2026)

Người dùng: "fix bug kiểm tra bài trên nền tảng đang có vấn đề" (`/kho?tab=completed`). Lỗi chính ở backend (bản Shorts / bản Facebook bị đòi bài trên nền tảng không bao giờ đăng, xem `autoreup/docs/memory/tai-video-va-kho.md`); ở đây `kiemCum` ghi tiền tố `tenBan` ("Video dài · ", "Shorts · ", "Bản Facebook · ") khi cụm có hơn một bản, và kết quả `khong_thay` hiện `chi_tiet` của server (chưa ghi nhận đăng, chưa có bản rút gọn...) thay cho chữ chung "không thấy bài".
- **Why:** trước đó cụm 3 bản ra 6 dòng "YouTube… / Facebook…" không biết của bản nào, nên không nhận ra lỗi bản Shorts bị đòi bài trên Facebook.

## Tab "Chờ dọn" của Kho (06/12/2026)

**Từ 14/12/2026 không còn trên thanh tab**, đã gộp vào Dọn dẹp (mục "Dọn dẹp: một danh sách, một nút" cuối file). URL `?tab=cho_don` vẫn mở được để xem từng video và bài đã đăng.

Người dùng: "thêm 1 tab nữa, nếu kiểm xong đã đăng đủ nền tảng và đưa vào đó. bên tab đó sẽ vào hàng đợi dọn dẹp". Server chia cụm Hoàn thành thành hai tab (`tab=completed` | `tab=cho_don`, xem `autoreup/docs/memory/tai-video-va-kho.md`). Kho.tsx: cả hai tab xem theo CỤM (`laTabCum`), số trên tab đếm theo cụm (`soCumTab`, tab khác đọc nhẹ `limit=300`), khung trên lưới hiện cả khi tab trống (để vẫn bấm được "Kiểm tra bài trên nền tảng"). Hoàn thành: nút kiểm + "Xem N video chờ dọn". Chờ dọn: "Dọn dẹp tất cả", việc `don_hoan_thanh` đang bật (từ `useTang`, chưa bật thì cảnh báo kèm link Việc lịch) và ngày tự dọn từng cụm (`completed_at` muộn nhất của cụm + `so_ngay`, cùng cách tính với `don_kho.moc_hoan_thanh`).
- **Why:** trước đó cụm đủ bài và cụm còn thiếu lẫn trong Hoàn thành, không thấy video nào sắp bị dọn.
- **How to apply:** lần kiểm bài mới xong (`lanKiem` đổi) thì làm mới `kho`, `kho-ht-cum`, `kho-don-hoan-thanh` vì server chia lại hai tab. Thêm tab theo cụm khác thì thêm vào `laTabCum` và `soCumTab`.

## Xem trên điện thoại qua Tailscale (07/12/2026)

Người dùng: "web giờ cài server gì vào để public 1 địa chỉ ip ra bên ngoài được không? vì tôi muốn xem web trên điện thoại", được tư vấn KHÔNG mở public IP và dùng Tailscale, tự cài + đăng nhập, rồi "giờ sửa trên lệnh npm run dev".
- **Đã làm:** `vite.config.ts` có plugin `cuaDienThoai`: lúc dev server nghe xong thì mở thêm một máy chủ HTTP nhỏ ở `<IP Tailscale>:PHONE_PORT` (mặc định 5180) chuyển tiếp nguyên yêu cầu (cả WebSocket HMR, đổi `Host` về 127.0.0.1 để bộ kiểm Host của Vite nhận cả tên `*.ts.net`) sang dev server ở 127.0.0.1. Mặc định CHỈ ĐỌC (chặn bằng cùng `laGhi` như `AUTOREUP_READONLY`), `PHONE_WRITE=1` cho ghi, `PHONE=0` tắt; không áp cho build / preview. Giao diện hiện nhãn "Chỉ đọc" khi mở qua cổng đó (`__CONG_DT_CHI_DOC__` + `location.port` ở `src/lib/env.ts`).
- **Why:** AutoReup không có đăng nhập và tự đăng công khai được; nghe `0.0.0.0` thì cả mạng Wi-Fi / LAN (và các card ảo Hyper-V / WSL) điều khiển được. IP Tailscale chỉ thiết bị của người dùng tới được. `ipTailscale()` chỉ nhận card mạng tên có "Tailscale" VÀ dải 100.64.0.0/10 (địa chỉ dùng chung của nhà mạng cũng nằm trong dải này).
- **Đã kiểm (máy này, IP Tailscale 100.94.224.60):** trang, GET /api, WebSocket HMR (`{"type":"connected"}`), Host MagicDNS đều qua; POST bị 403; 192.168.1.2:5191 không kết nối được. Windows Firewall không cần sửa: card Tailscale là mạng Private và Tailscale tự có luật "Tailscale-In" cho mọi kết nối vào IP Tailscale của máy. CHƯA thử từ điện thoại thật.
- **How to apply:** sửa cấu hình Vite khi người dùng đang chạy `npm run dev` thì dev server tự khởi động lại; thử trước bằng file cấu hình tạm `--config` ở thư mục gốc và chạy `node node_modules/vite/bin/vite.js` (tắt theo cổng). Bản tạm có cấu hình khác thì Vite tối ưu lại thư viện ở `node_modules/.vite` dùng chung với dev server đang chạy.

## Responsive toàn bộ giao diện (07/12/2026)

Người dùng (ngay sau khi mở được giao diện trên điện thoại qua Tailscale): "giờ cần responsive toàn bộ giao diện". Thay quyết định cũ "không làm bản điện thoại" (13/11/2026, `autoreup/docs/memory/giao-dien.md`); quy ước mới ghi ở `AGENTS.md` (Quy ước, mục Responsive).
- **Khung:** dưới `lg` (1024px) thanh bên là ngăn kéo (`AppShell`: nút ☰ trên thanh trên, nền mờ, Esc / bấm link / bấm nền để đóng, khoá cuộn trang khi mở; `useManRong` theo `matchMedia`, nút thu gọn thanh bên chỉ có ở màn rộng). Thanh trên xuống 2 hàng: hàng 1 ☰ + logo + chip, hàng 2 các trạm cuộn ngang; chip chỉ còn số + icon (`max-sm:hidden` chữ).
- **Bảng lưới cột cố định** (Dây chuyền, Việc lịch / DongViec, Quy trình, AI đang dùng, Cookie ở Cài đặt, Lỗi gần đây, bài Nội dung): cột chỉ bật từ `md` / `xl`, dưới đó ẩn hàng tiêu đề và xếp thành thẻ 2 hàng bằng `max-md:col-start-* / row-start-* / col-span-*`; Dây chuyền ghi tên khâu trong từng ô (`NHAN_KHAU_NGAN`) vì không còn hàng tiêu đề. Vòng khép kín 4 trạm thành lưới 2x2, ẩn đường nối.
- **Kết quả video:** dưới `lg` chọn một video thì ẨN danh sách, cuộn tới phần chi tiết, có nút "← Danh sách video" (trước đó chi tiết nằm dưới cả 300 dòng).
- **Hộp thoại:** lưới form `grid-cols-1 sm:grid-cols-2` + `col-span-full` (đã đổi hết `col-span-2` trong `SuaQuyTrinh`, `KhungDemo`, form Page của Nội dung). Thân hộp `px-4` trên điện thoại, nên chân dính (`sticky -bottom-4`) phải `-mx-4 sm:-mx-5` cho khớp: lệch thì thân hộp tràn ngang 4px (đã gặp ở 4 hộp).
- **`kiem-giao-dien`** thêm `RONG` (390 = giả lập điện thoại có chạm), `CAO`, `FULL=1`; tràn ngang thì in phần tử thò ra; hộp thoại có thêm lỗi "thân hộp tràn ngang" kèm phần tử gây tràn.
- **Đã kiểm:** 390px mọi trang + 8 hộp thoại (tối) 0 lỗi; 1440px sáng + tối 0 lỗi (ảnh desktop giữ nguyên bố cục cũ); xem ảnh cả trang 390px từng trang.
- **Bẫy:** `node scripts/kiem-giao-dien.mjs` không tự build (chỉ `npm run kiem-giao-dien` build), quên `npm run build` là chụp bản cũ và tưởng sửa không ăn. Edge headless có bề rộng tối thiểu nên KHÔNG chụp 390px bằng `--window-size`; script dùng `Emulation.setDeviceMetricsOverride` (`mobile: true`).
- **How to apply:** thêm bảng / lưới mới thì viết bản hẹp trước (1 cột hoặc thẻ 2 hàng) rồi bật cột từ `md` / `xl`; chữ mô tả vị trí ("ở bên trái") sai trên điện thoại, dùng tên mục (①, ②). Chạy `RONG=390` cùng lượt kiểm mặc định sau mỗi đợt sửa giao diện.
- **Timeline Chỉnh sửa và hộp Sửa / Duyệt phụ đề (cùng ngày, người dùng: "làm tiếp timeline chỉnh sửa và hộp duyệt phụ đề"):** thước timeline tính số vạch theo bề rộng thật (`ResizeObserver`, ~56px mỗi nhãn; trước đó 14 nhãn đè nhau ở 360px), chữ của vạch sát mép phải bị ẩn; tay kéo cắt to hơn trên màn cảm ứng (`pointer-coarse:` của Tailwind 4), câu "Phím I / O" ẩn khi không có chuột. Lớp vẽ vùng che có `touch-none` khi đang vẽ: thiếu nó thì kéo ngón tay là cuộn trang (pointercancel), không vẽ được. Hộp duyệt phụ đề: màn hẹp xếp video → danh sách → công cụ (gập sau nút "Tìm và thay, dời giờ, chuẩn hoá"), mỗi dòng 2 hàng (số + giờ + nút / ô chữ rộng hết khung); màn rộng giữ hai cột như cũ bằng `lg:col-start / row-start / row-span`; bấm số dòng thì cuộn video vào khung.
- **Kiểm luồng này không ghi gì:** preview chỉ đọc + Edge ẩn mở `/chinh-sua?lib=<mã thành phẩm>` (thành phẩm là H.264 nên khỏi xin bản xem thử `?web=1`), chọn "File của tôi" rồi nạp một `.srt` mẫu bằng `DOM.setFileInputFiles` (đọc ngay trong trình duyệt), vẽ / kéo bằng `Input.dispatchTouchEvent` khi giả lập chạm, mở "Sửa phụ đề". Script ở scratchpad của phiên (không lưu trong repo); đạt 8/8 bước ở 390px và 1440px, không yêu cầu ghi nào.

## Ảnh bìa: bỏ nút thay chữ Trung tại máy, hiện kết quả Claude kiểm (09/12/2026)

Người dùng: "gắn Claude vào dây chuyền để kiểm ảnh bìa và bỏ (Thay chữ Trung bằng tiếng Việt ... OCR + Pillow ...) vì luôn luôn sử dụng AI". Backend (repo autoreup, `kiem_anh_bia`) gỡ `POST thumb/localize`. Ở đây: hộp Ảnh bìa (`features/kho/AnhBiaViet.tsx`) bỏ nút "Thay chữ Trung bằng tiếng Việt" và danh sách cụm chữ; sau "Tạo ảnh bìa mới" hiện một dòng kết quả Claude kiểm (`kiem_mo_ta`: xanh đạt / vàng chưa đạt kèm "Ảnh vẫn được giữ" / xám chưa kiểm), bỏ câu đó khỏi `note` để không lặp (`boCauKiem`). Thẻ "Claude qua Claude Code CLI" (AI & hệ thống › Thứ tự dịch) có công tắc "Claude kiểm ảnh bìa" (`PUT /api/translate/claude {kiem_anh_bia}`, chỉ gửi đúng khoá đó), nhắc vàng khi bật mà Claude đang tắt.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` `/he-thong?tab=thu_tu` và `/kho` (sáng / tối, 1440 và 390px, 0 lỗi). CHƯA bấm thật nút tạo ảnh (tốn lượt AI, ghi đè ảnh bìa của mục thật).

## Quản lý AI tách khỏi Hệ thống; dịch và điều phối chỉ dùng Claude CLI (09/12/2026)

Người dùng: "sửa lại giao diện dịch là chỉ dùng Claude CLI (còn lại off) thêm 1 màn hình lấy lời gốc nếu có phụ đề trên hình thì dùng tại máy còn lại lấy lời gốc bằng nghe âm thanh thì Meta AI -> Grok -> Qwen có on off", "tách ra menu quản lý AI riêng", "dịch và điều phối thì dùng Claude CLI".
- **Trang `pages/QuanLyAi.tsx` (`/ai`, đổi tên từ `AiDich.tsx`), mục "Quản lý AI" ở nhóm Hệ thống của thanh bên (số lỗi AI web mới chuyển sang mục này).** Tab `?tab=`: `dich` (mặc định, không ghi) "Dịch & điều phối", `loi_goc`, `web`, `key`, `loi_ai`; `thu_tu` cũ tự chuyển sang `dich`. Trang `/he-thong` đổi tên "Hệ thống", chỉ còn Tổng quan + Lỗi xử lý (bảng "AI đang dùng" vẫn ở đây, có link "Quản lý AI"); `?tab=` AI cũ của nó `<Navigate>` sang `/ai`.
- **Dịch & điều phối:** thẻ Claude Code CLI là chính (trạng thái, đường dẫn CLI, dịch thử, model, ngưỡng tự nghỉ, hạn mức, "Claude làm: ..." , kiểm ảnh bìa); lỗi lần gọi gần nhất hiện kèm GIỜ và câu "sửa xong bấm Dịch thử để kiểm lại" (lỗi chỉ xoá khi có lần gọi mới: người dùng từng thấy lỗi OAuth của 01:19 lúc 10:45 và tưởng Claude đang hỏng). Thẻ "AI dịch dự phòng" gập sẵn, chỉ hiện dải vàng + nút "Tắt hết dự phòng" khi còn AI dự phòng đang bật (`tatHetDuPhongDich`; ChatGPT / DeepSeek tắt luôn việc chữ khác của chúng, hộp xác nhận nói rõ).
- **Lấy lời gốc:** ① có phụ đề in trên hình → máy đọc (một công tắc = `moc_phu_de` + `moc_ocr`; `moc_ocr` tắt thì cảnh báo "Meta AI điền chữ"), ② không có → AI nghe Meta AI → Grok → Qwen (mỗi AI một công tắc, huy hiệu đăng nhập, chưa đăng nhập thì link sang tab AI web chat); "Cách khác" (`ocr_ai`, `deepseek_cuoi`) nên để tắt.
- **Thao tác ghi** mới ở `useThaoTac`: `batTatAiDich`, `tatHetDuPhongDich`, `caiDatClaude`, `caiDatLoiGoc`; truy vấn `useTrangThaiDich`, `useClaudeCli`, `useNguonLoiGoc` (khoá `dich-trang-thai`, `claude-cli`, `loi-goc-nguon`). Thẻ AI web chat và API key vẫn gọi `post/put` trực tiếp (code cũ chuyển nguyên).
- **Link server:** `ai.html?tab=<tab>` → `/ai?tab=<tab>` (server autoreup trỏ đúng tab từ 09/12/2026: `?tab=web` cho lỗi đăng nhập AI web, `dich` cho Claude, `key` cho API key), `log.html?tab=ai` → `/ai?tab=loi_ai`.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` 8 trang sáng / tối 1440px và 4 trang 390px, 0 lỗi. Công tắc CHƯA bấm qua giao diện (chỉ đọc); cùng ngày đã tắt dịch dự phòng Meta AI / Grok / Qwen của AutoReup thật bằng API theo yêu cầu "còn lại off" (ChatGPT, DeepSeek vốn tắt; API key chưa có key nên công tắc khoá: trang không tính nó là "đang bật", nếu không dải cảnh báo hiện mãi mà không tắt được).
- **Thẻ AI đòi xác minh Cloudflare (09/12/2026, người dùng: "fix lỗi xác minh "bạn là con người" (Cloudflare)"):** khi `xac_minh` thì nút «Đăng nhập lại» thành nút chính (primary) và thân thẻ hiện một dòng đỏ ngắn "Cách xử lý: bấm «Đăng nhập lại», tick ô xác minh ... (mỗi lần một AI)" thay cho câu lỗi dài của server. `xac_minh` chỉ nằm trong bộ nhớ của AutoReup (15 phút, mất khi server nạp lại), nên lúc kiểm không có thẻ nào ở trạng thái này: phần đó CHƯA nhìn bằng mắt, chỉ qua `npm run build` và `kiem-giao-dien` `/ai?tab=web` (1440 / 390px, 0 lỗi).

## Điểm nghẽn do server quyết; khâu Xử lý "Tạm dừng" (09/12/2026)

Người dùng gửi ảnh Bảng dây chuyền: "trạng thái đang gặp vấn đề". Lỗi ở luật của `dieu_phoi` (repo autoreup, commit a54a6e1, xem `autoreup/docs/memory/csdl-va-ba-tang.md` mục cùng ngày): «Thơ Phạm Review» tạm dừng xử lý (9 video chờ, 0 chờ đăng) mà "Điểm nghẽn" nằm ở khâu Lấy video vì giao diện lấy khâu ĐẦU TIÊN Đang chờ; khâu Xử lý ghi "Đang chờ" thay vì "Tạm dừng"; kênh nguồn cũ đã xoá khỏi Kênh đã lưu làm cả hàng "Đang chờ / Thiếu 1 khâu".
- **Đã làm:** `khauNghen` dùng `q.nghen` của server (Lỗi trước Đang chờ, cùng mức thì khâu gần đầu ra trước), server cũ chưa có trường thì giữ luật cũ; `nhanKhau` ghi "Tạm dừng" cho khâu Xử lý có `so.tam_dung`; Dự trữ "Video chờ" là "–" kèm chú thích "đang tạm dừng" (server đặt `nhip.xu_ly` = 0).
- **Why:** luật chọn khâu và lý do của cả quy trình phải là MỘT (server), nếu không nhãn trên bảng và câu `q.ly_do` nói hai khâu khác nhau.
- **Đã kiểm:** `npm run build`; `kiem-giao-dien` `/day-chuyen` và ngăn chi tiết (sáng / tối, 0 lỗi, dữ liệu thật qua server cũ); preview chỉ đọc + Edge ẩn trả JSON giả định dạng mới cho riêng GET `/api/tang/dieu-phoi` (dựng từ bảng thật lúc quy trình đang tạm dừng): hàng hiện "Tạm dừng" + "Điểm nghẽn" ở ô Xử lý, Lấy video "Tốt", "Đủ 3 khâu", không lỗi JS.
- **Chờ đăng xám khi đăng nhanh hơn xử lý (cùng ngày, người dùng: "ok đổi sang màu xám cho chờ đăng"):** `nhip.dang > nhip.xu_ly` thì thành phẩm vừa xong là được đăng, Chờ đăng luôn gần 0 ngày (4/6 hàng Tốt từng đỏ "0 ngày"): số hiện xám kèm chú thích giải thích (`duTru().tp_xam`) và KHÔNG tính vào "Sắp cạn trước". Bằng nhau hoặc xử lý nhanh hơn thì vẫn đỏ / vàng / xanh như cũ. **Bẫy:** chữ xám phải là `text-subtle`, không phải `TONE_TEXT.idle` (`text-idle` là màu chấm trạng thái, chữ ở giao diện sáng chỉ 3,95 đến 4,27:1, `kiem-giao-dien` báo 10 lỗi). Đã kiểm `kiem-giao-dien` `/day-chuyen` 1440px và 390px, sáng / tối, 0 lỗi.

## "Dùng nguyên ảnh bìa gốc" là lựa chọn của phần ĐĂNG (11/12/2026)

Người dùng (ảnh mục Thành phẩm của hộp Sửa quy trình): "có mode dùng lại ảnh bìa gốc của video không", rồi "thêm mode dùng nguyên ảnh bìa gốc, nhưng tôi muốn chuyển phần này sang phần đăng sẽ đúng hơn". Backend (repo autoreup, `dang_trinh_duyet.anh_bia_goc_dang`, xem `autoreup/docs/memory/dang-bai-va-studio.md`) nhận cờ `anh_bia_goc` khi đăng. Ở đây có ba chỗ bật: `HopThoaiViec` (việc `dang_thanh_pham`, `tham_so.anh_bia_goc`, dưới công tắc nhãn AI), chân trang Reels (Switch, gửi kèm `POST /api/tang/studio/dang`), hộp đăng từng video ở Kho (`HopDangKho`, ô tick, gửi kèm `POST /api/library/{id}/dang`, mở hộp là về tắt). Mục "Tạo ảnh bìa mới bằng AI" của form quy trình chỉ thêm câu ⓘ chỉ sang công tắc ở việc đăng.
- **Why không đặt trong quy trình:** quy trình chỉ xử lý (ảnh bìa AI vẫn ở đó); bước đăng không được gọi AI nên ảnh gốc chỉ có thể là lựa chọn lúc đăng.
- **Đã kiểm:** `npm run build`; `kiem-giao-dien` 1440px sáng / tối (`/reels`, `/lich?tang=studio`, `/kho`), 390px, `HOP=1` với hai ca mới `lich-tao-viec-dang` (bấm "Thêm việc" ở tab Studio) và `kho-dang` (`/kho?tab=product&mo=<mã thành phẩm>`, bấm "Chạy thử đăng" chỉ để MỞ hộp con), 0 lỗi. Chưa đăng thật lần nào với cờ này.

## Phần Bilibili "Trùng nội dung"; dán `?p=N` lấy đúng phần (11/12/2026)

Người dùng: hai video tổng hợp 【1-10季】 và 【1-11季】 của cùng kênh chung các phần, "tôi muốn chỉ lấy phần 11 thôi". Backend (repo autoreup, commit a3b771b, xem `autoreup/docs/memory/tai-video-va-kho.md`) tự bỏ phần trùng nội dung (cùng kênh, cùng tên phần, thời lượng lệch ≤ 3 giây) thành hồ sơ giữ chỗ ở tab Loại bỏ, và link có `?p=N` chỉ lưu đúng phần đó. Ở đây: `MucKho.trung_voi` / `excluded_ly_do` (thẻ Kho có huy hiệu vàng "Trùng nội dung", hộp chi tiết thay câu "khôi phục ở tab Loại bỏ" bằng hướng dẫn dán `?p=N`), `ThemLink` có dòng hướng dẫn dưới ô dán link và huy hiệu "Trùng nội dung, không lưu" khi kết quả `exists` có `trung_noi_dung`. Tác vụ lưu bị bỏ vì trùng có `status: "error"` kèm lỗi bắt đầu bằng "Trùng nội dung": `LuuGanDay.laBoQua` tính nó là "Bỏ qua" (xám), như video chỉ dành cho hội viên.
- **How to apply:** hồ sơ trùng KHÔNG khôi phục bằng nút Khôi phục để lấy video (khôi phục xoá hồ sơ, lần quét sau lại thành trùng); cách lấy là dán link phần đó có `?p=N`.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` `/kho` và `/kho?tab=excluded` (sáng / tối, 0 lỗi). Lúc làm chưa có hồ sơ trùng thật nào nên huy hiệu chưa nhìn bằng mắt.

## Ảnh bìa chọn ở việc đăng của tab Studio, không còn ở quy trình (11/12/2026)

Người dùng: "ý là cần chuyển luôn phần ảnh bìa sang studio luôn quản lý chung cho ok", chọn "Studio chuẩn bị trước". Backend (repo autoreup, `anh_bia_dang`, việc `chuan_bi_anh_bia`, xem `autoreup/backend/tu_dong_hoa/AGENTS.md`) đè mục "Dùng nguyên ảnh bìa gốc" ngay trên: cờ `anh_bia_goc` của việc đăng thành kiểu `goc` của `tham_so.anh_bia`.
- **Đã làm:** `HopThoaiViec` (việc `dang_thanh_pham`) thay công tắc bằng ô "Ảnh bìa khi đăng" bốn thẻ chọn (`KIEU_ANH_BIA` ở `src/api/viec.ts`: Ảnh đang có / Nguyên ảnh bìa gốc / AI vẽ lại ảnh gốc / Ghép nhân vật; `kieuAnhBia()` đọc cả việc cũ `anh_bia_goc`); chọn kiểu AI mà chưa có việc «Chuẩn bị ảnh bìa» bật thì hiện cảnh báo + nút "Bật việc đó" / "Tạo việc (mỗi 30 phút)". Loại việc mới `chuan_bi_anh_bia` (nhãn "Chuẩn bị ảnh bìa", thuộc `LOAI_HE_THONG`, ô "Số ảnh mỗi lần (1–10)", việc mới đặt sẵn mỗi 30 phút, không khung giờ); `ketQuaViec` đọc `tao` / `loi` / `het_luot` / `doi_ai`, việc đăng có thêm `cho_anh_bia` ("Chờ ảnh bìa" khi không đăng gì chỉ vì đợi ảnh). Hàng chờ đăng: trạng thái `cho_anh_bia`, đầu hộp ghi "· ảnh bìa: <kiểu>". Form quy trình bỏ công tắc ảnh bìa (`new_cover`, `cover_style`, `thumb_vi` khỏi `kieu.ts`), thay bằng một câu chỉ sang tab Studio; Chạy thủ công bỏ nhãn "ảnh bìa mới". Link server `lich.html?tang=studio` (Cần chú ý) → `/lich?tang=studio` (`lien-ket.ts`, kèm `TRANG_CU` của `autoreup/backend/dev.py`).
- **Bẫy tương phản:** mô tả `text-subtle` trên thẻ chọn đang chọn (`bg-accent-soft`, giao diện sáng) chỉ 4,41:1: thẻ đang chọn dùng `text-muted`.
- **Đã kiểm:** `npm run build`; `kiem-giao-dien` `/lich?tang=studio`, `/lich?tang=xu_ly`, `/chay-thu-cong` 1440px sáng / tối, `HOP=1` (thêm ca `lich-hang-cho-dang`: `/lich?tang=studio&hang=<mã việc đăng>`) và 390px, 0 lỗi. Hộp thoại và nút "Bật việc đó" CHƯA bấm thật (chỉ đọc).

## Kết quả video hiện độ phân giải (11/12/2026)

Người dùng (ảnh trang Kết quả video): "hiển thị thêm độ phân giải". Backend (repo autoreup, `san_sang`) trả `rong` / `cao` ở mỗi dòng `/api/tang/ket-qua`, ở chi tiết (video gốc) và ở TỪNG thành phẩm. Ở đây: `doPhanGiai` (`src/lib/format.ts`) ra nhãn theo CẠNH NGẮN ("720p", video dọc 1080×1920 là "1080p", cùng cách AutoReup gọi độ phân giải) + "rộng×cao"; danh sách có nhãn ở góc TRÊN trái ảnh bìa (chỉ ô 92px, ô 64px của "Cần xem trước" không có vì chật), đầu chi tiết có Tag "720p · 1280×720", mỗi thành phẩm có "1080p · 1920×1080" (chú thích ghi cả video gốc khi khác).
- **Why thành phẩm riêng:** khung ra có thể khác nguồn (từ 11/12/2026 nguồn ≤ 720p ra khung 720), đây là chỗ xem bước Dựng đã xuất đúng khung chưa.
- Số lạ như "1076p" (1920×1076) là kích thước thật của file Bilibili, không làm tròn.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` `/ket-qua` và `/ket-qua?id=<mã>` (1440 / 390px, sáng / tối, 0 lỗi), xem ảnh cả trang.

## Nút kiểm bài đăng ở từng thẻ Hoàn thành / Chờ dọn (12/12/2026)

Người dùng: "mỗi video thêm nút kiểm tra bài đăng trên nền tảng riêng (mục đích để user chủ động tự xử lý)". Mỗi thẻ cụm có thành phẩm có nút "Kiểm tra bài đăng" ("Kiểm tra lại" khi đã có kết quả) → `useThaoTac().kiemBaiDang(<mã video gốc>)`; "Đang kiểm..." / "Chờ kiểm" lấy từ `muc` / `cho` của `GET /api/kiem-bai-dang`, không giữ trạng thái riêng ở trình duyệt. Bấm nhiều thẻ liên tiếp được: server xếp hàng.
- **Thẻ "Đã lên đủ nền tảng" mà vẫn ở Hoàn thành:** đã thay bằng danh sách từng bản trên thẻ, xem mục "Thẻ Hoàn thành ghi từng bản" bên dưới.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` (1440 / 390px, sáng / tối, 0 lỗi), bấm thử hai thẻ liên tiếp trên bản dựng với API kiểm bài giả lập (dữ liệu Kho thật, chỉ đọc). CHƯA bấm kiểm thật trên nền tảng.

## Khối "Hàng đợi xử lý" ở tab Xử lý video (12/12/2026)

Người dùng: "tới lịch thì thêm video đó vào hàng đợi xử lý khi mà xử lý video đang xử lý video khác", rồi "ok, làm khối hàng đợi xử lý đi". `features/HangDoiXuLy.tsx` ở đầu `/lich?tang=xu_ly` (link thẳng: `#hang-doi`), đọc `GET /api/tang/xu_ly/hang-doi` (repo autoreup, `hang_doi_xu_ly`, xem `autoreup/docs/memory/quan-ly-quy-trinh.md`): cột Đang xử lý (quy trình, từng video, đang ở bước nào) và cột Đang chờ (đúng thứ tự sẽ chạy, chờ từ lúc nào, Theo lịch / Bấm tay, video mỗi lượt sẽ lấy, lý do sẽ bỏ qua). Không có lượt chờ thì ghi lịch kế tiếp.
- **Nhãn chờ ở chỗ khác:** lịch đã quá giờ ghi "Chờ lượt từ HH:MM" thay cho "Kế tiếp" (`keTiep`, `den_han`); việc lịch có huy hiệu "Chờ tới lượt" (thay nhãn cũ "Trong hàng đợi" chỉ có ở lượt bấm tay); việc đã bắt đầu mà quy trình còn đợi (`cho_may`) ghi "Chờ máy rảnh", không ghi "Đang chạy". Số "N chờ lượt" / "N lượt chờ" của thẻ tầng và Tổng quan dùng `luot_cho` (server cũ: `dang_cho`). Trang Kết quả video có nút "Hàng đợi xử lý" kèm số lượt chờ.
- **Khối chỉ để XEM:** xếp thứ tự video, chạy, bỏ khỏi hàng vẫn ở dòng quy trình bên dưới (bấm tên lượt). Video của lượt chờ là dự kiến, đừng hứa chắc.
- **Khoá truy vấn** `["tang", "hang-doi-xu-ly"]` nằm dưới `tang` để mọi thao tác làm mới `tang` làm mới luôn khối này.
- **Đã kiểm:** `npm run build`; `kiem-giao-dien` dữ liệu thật (máy rảnh, sáng / tối, kèm mọi hộp thoại, 0 lỗi); bản tạm của bộ kiểm trả JSON giả cho riêng hai GET `/api/tang` và `/hang-doi` (1440 / 390px: đang chạy + 6 lượt chờ, chỉ đang chạy, trống). CHƯA thấy lượt chờ thật nào vì lúc làm máy rảnh.
- **How to apply:** trong khung hai cột, danh sách cuộn riêng chỉ bật từ `lg` (`lg:max-h-... lg:overflow-y-auto`); trên điện thoại cuộn lồng nhau rất khó dùng.

## Thẻ Hoàn thành ghi từng bản, bản nào chờ đăng và bao giờ đăng (12/12/2026)

Người dùng (ảnh thẻ ghi xanh "Đã lên đủ nền tảng"): "đã lên đủ nền tảng sao không nhảy qua chờ dọn", rồi "giao diện hiện tại khó xử lý và quản lý quá?". Luật server đúng (bản Shorts chưa đăng, dọn là xoá luôn file của nó), nhưng thẻ chỉ kiểm bản ĐÃ đăng rồi báo xanh cho cả video, và không nói bản nào còn chờ.
- **Đã làm (`pages/Kho.tsx`):** mỗi bản một dòng (`DanhSachBan`, thay nút "kèm N thành phẩm"), bấm để mở bản đó: bản đã đăng ghi "Đã lên YouTube, Facebook" / "Thiếu ..." / "Chưa kiểm bài đăng"; bản chờ ghi "Tự đăng lượt tới: HH:MM", "Thứ N trong hàng chờ đăng", "Đang đăng", hoặc lý do bị chặn (`banChoDang`). Nhãn thẻ là "Chờ đăng Shorts", chỉ xanh khi MỌI bản đã lên đủ. Nút "Mở Shorts để đăng sớm" chỉ mở hộp chi tiết, không tự đăng. Khung trên lưới đếm số video theo việc còn lại; nút kiểm chung khoá khi không video nào đủ điều kiện (trước đó bấm vào kiểm 0 bài).
- **Nguồn:** bản chờ nằm ở tab Thành phẩm nên đọc thêm `/api/library?tab=product&limit=500` (khoá `["kho", "cho-dang"]`) và `hang-cho` của các việc đăng có quy trình trùng (`useQueries`), chỉ ở tab Hoàn thành. Server chỉ trả 60 bản đầu của hàng chờ: không thấy thì ghi "Chờ đăng", đừng kết luận là không việc nào nhận.
- **How to apply:** nhãn tổng của một video phải tính cả bản CHƯA đăng; lỗi (thiếu bài) đứng trước "chưa kiểm" và "chờ đăng".
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` (1440 / 390px, sáng / tối, 0 lỗi); dữ liệu thật gặp đủ "Tự đăng lượt tới", "Đã xếp hàng", "Đang đăng" rồi "Chưa kiểm bài đăng"; "Thiếu", "Chưa có việc đăng nào nhận" qua API giả. CHƯA nhìn bằng mắt: "Việc đăng đang tắt", "Đăng lỗi".

## Tab Thành phẩm: mỗi video một thẻ, mỗi bản ghi bao giờ đăng (12/12/2026)

Người dùng: "làm tiếp tab Thành phẩm giống vậy luôn" (ngay sau khi sửa thẻ Hoàn thành). Trước đó 21 bản là 21 thẻ trong khung, không thẻ nào nói bao giờ đăng hay vì sao chưa.
- **Đã làm (`theThanhPham` ở `pages/Kho.tsx`):** dùng chung `DanhSachBan` / `banChoDang` với tab Hoàn thành; nhãn thẻ theo bản cần chú ý nhất (`LoaiCho`, `THU_TU_CHO`: bị chặn → đang đăng → lượt tới → xếp hàng → đăng tay → đã đăng); khung trên lưới đếm video theo nhãn và ghi lượt đăng gần nhất kèm link Việc lịch. Bản đã Hoàn thành của cùng video (lấy từ `htQ`) cũng có dòng nhưng không chọn được.
- **Ô chọn ở TỪNG BẢN, không ở góc thẻ:** nối / chia / xoá làm theo từng bản; chọn cả thẻ thì nối sẽ lẫn Shorts vào video dài, xoá thì mất cả hai.
- **Thẻ luôn đủ bản** dù tìm kiếm hay phân trang chỉ trúng một bản: bản lấy từ `["kho", "cho-dang"]` (cả tab), `d.items` chỉ quyết định thẻ nào hiện.
- **Số trên tab vẫn đếm theo BẢN** (21) để khớp "Chờ đăng" ở thanh trên; số video ghi ở khung tóm tắt.
- **Bẫy `daDangDu`:** server nạp lại giữa lúc đăng thì bản đã lên đủ nơi mà không được đánh dấu Hoàn thành; `hang-cho` vẫn xếp nó đầu hàng với `lan_toi: true`, nhưng việc đăng bỏ qua nó (không đăng trùng, không tính vào `limit`) và chỉ chuyển nó sang Hoàn thành. Vì vậy giao diện tự tính lại thứ tự và "lượt tới" sau khi bỏ các bản này, đừng dùng thẳng `lan_toi` của server.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` (1440 / 390px, sáng / tối, 0 lỗi); bấm thử trên bản chỉ đọc: chọn từng bản theo thứ tự, "Chọn cả trang", "Bỏ chọn", tìm kiếm trúng một bản, nút mở hộp; trạng thái việc đăng tắt / lỗi đăng / chờ ảnh bìa / đang đăng qua API giả. CHƯA bấm thật nối / chia / xoá (không đổi phần gọi API).

## Tab Video gốc: gom theo quy trình, mỗi video một thẻ (12/12/2026)

Người dùng: "xem giao diện video gốc có cần thay đổi không", "vì đang khá rời rạc". Đo trên dữ liệu thật: 85 trong 124 thẻ chỉ là các phần của 16 video Bilibili, nằm lẫn khắp trang; 114 thẻ cùng ghi "Chờ xử lý" mà không nói chờ quy trình nào, bao giờ tới.
- **Đã làm (`pages/kho/VideoGoc.tsx`):** nhóm theo quy trình (đang chạy → sắp chạy trước → tạm dừng / không lịch → chưa thuộc quy trình nào), tiêu đề nhóm ghi lượt tới hoặc vì sao không chạy; mỗi video một thẻ, mỗi phần một dòng ("Phần 2 (1/3)", "Lượt tới 22:20" / "Thứ 16" / "Đang xử lý" / "Đã xử lý"); thẻ lỗi hiện luôn lý do. Hàng mục lục trên cùng để cuộn tới nhóm. Còn 55 thẻ. Mặc định xếp "Theo thứ tự sẽ chạy", "Mới thêm trước" là lựa chọn riêng (`xep=added`, chỉ tab này).
- **Nguồn:** `useChoXuLy` (`GET /api/tang/xu_ly/cho-xu-ly`, repo autoreup). Trạng thái "Lượt tới" chỉ lấy từ `luot_toi` của server, không tự suy từ vị trí. Không đọc được thì một nhóm "Mọi video gốc" kèm câu báo, đừng ghi là "chưa thuộc quy trình nào".
- **Tải một lần tối đa 500 mục** (thay vì 48) để các phần của một video không bị cắt sang trang sau; mỗi nhóm hiện 12 thẻ rồi "Xem thêm".
- **Chọn:** ô ở góc thẻ chọn cả video (mọi phần, đúng thứ tự phần để nối), ô ở từng dòng chọn một phần. "Chọn cả trang" chỉ chọn thẻ ĐANG HIỆN, không lấy thẻ còn ẩn sau "Xem thêm" (nút Loại bỏ dùng cùng danh sách này).
- **Số trên tab vẫn đếm theo mục** (124) để khớp "Chờ xử lý" ở thanh trên; số video ghi ở hàng mục lục. Phần đã Hoàn thành / Loại bỏ không ở tab này nên thẻ có thể thiếu phần 1.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` mọi tab của Kho (1440 sáng / tối kèm hộp thoại, 390px, 0 lỗi); bấm thử trên bản chỉ đọc: chọn cả video, bỏ một phần, "Chọn cả trang", "Xem thêm", mở một phần, lọc theo quy trình / trạng thái / đã dọn; trạng thái đang chạy, lỗi, thử lại, mất file, không lịch, không quy trình, route 404 qua API giả. CHƯA bấm thật Loại bỏ / Nối / Chia (không đổi phần gọi API).

## Đăng YouTube chọn Công khai / Riêng tư (12/12/2026)

Người dùng (ảnh hộp sửa việc đăng): "sửa lại youtube có chọn chọn Riêng tư và công khai, còn facebook là mặc định công khai không cần sửa". `features/HienThiYt.tsx` (`ChonHienThiYt`, `GhiChuRiengTu`) dùng ở `HopThoaiViec` (ngay hàng tiêu đề YouTube của "Nơi đăng"; Facebook / TikTok ghi "Luôn công khai"), `HopDangKho` (chọn sẵn chế độ đã dùng cho video) và Reels (không nhớ qua lần mở trang, như nơi đăng); gửi `yt_hien_thi`, đọc bằng `hienThiYt()` ở `src/api/viec.ts`.
- **Nhãn:** dòng việc thêm "YouTube: Riêng tư"; việc chỉ đăng YouTube Riêng tư thì nhãn "Riêng tư" thay cho "Công khai". Bài đã lên hiện "YouTube · Riêng tư" (`publish.dang.youtube.hien_thi`) ở hộp chi tiết, Reels, thẻ Hoàn thành; hàng chờ đăng ghi ở đầu hộp.
- **Vẫn bắt gõ `ĐĂNG` kể cả khi chỉ đăng Riêng tư** (`LOAI_CONG_KHAI` xét theo loại việc): câu xác nhận nói rõ nơi nào công khai, nơi nào riêng tư.
- **How to apply:** câu nào ghi "đăng công khai" cho cả lượt đăng phải xét YouTube Riêng tư trước.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` (1440 / 390px, sáng / tối, kèm ca mới `lich-dang-rieng-tu`, 0 lỗi); bấm đủ ba màn hình với API giả chặn mọi lệnh ghi: thân yêu cầu đều có `yt_hien_thi`. CHƯA đăng thật.

## Kết quả video: ảnh bìa khi đăng của từng thành phẩm (12/12/2026)

Người dùng: "hiển thị thumbnail studio vào /ket-qua?id= luôn". Hiểu là: ở chi tiết video, mỗi dòng Thành phẩm có ảnh bìa mà tầng Studio sẽ đặt (hoặc đã đặt) khi đăng, kèm kiểu ảnh và kết quả trên từng nền tảng. Ảnh ở đầu trang vẫn là ảnh bìa của video gốc.
- **Nguồn:** `thanh_pham[].anh_bia` của `GET /api/tang/ket-qua/{mã}` (repo autoreup, `tang_studio.anh_bia_khi_dang`). Giao diện KHÔNG tự suy kiểu ảnh từ việc đăng: luật chọn ảnh (kiểu của việc, Shorts, còn chờ ảnh AI) nằm ở server, cùng chỗ với lúc đăng thật.
- **Ảnh là theo cài đặt hiện tại:** dấu đăng không ghi ảnh nào đã dùng. `doi_sau_dang` (file ảnh mới hơn lúc đăng xong) thì hiện dòng vàng "Ảnh này được đổi sau khi đăng: bài đã lên có thể vẫn mang ảnh bìa cũ"; đừng bỏ dòng này, không có nó thì trang khẳng định sai về bài đã đăng.
- **`object-contain`, không `object-cover`:** ảnh bìa của video dọc là ảnh dọc, cắt giữa thì mất chữ in trên ảnh.
- Server cũ chưa có trường (hoặc `null` khi đọc lỗi) thì dòng như trước, chỉ có biểu tượng.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` ba video thật (ảnh bìa gốc đã đăng, ghép nhân vật ảnh dọc, không có ảnh; 1440 / 390px, sáng / tối, 0 lỗi), xem ảnh chụp. CHƯA gặp video thật nào đang chờ ảnh AI (dòng "Chờ việc «Chuẩn bị ảnh bìa»..." mới chỉ có test ở server).

## Công tắc "Đặt tên phim riêng" ở form quy trình (13/12/2026)

Người dùng muốn video review phim có tên phim riêng, bật theo từng quy trình, mặc định tắt. `FormTuyChon` (mục Thành phẩm, dùng chung với Chạy thủ công) có công tắc `ten_phim`, chỉ hiện khi tên được viết lại (`save_product && (!goc || rewrite_meta)`); dòng tóm tắt của mục thêm "tên phim riêng". Luật đặt tên nằm ở server (repo autoreup, `docs/memory/csdl-va-ba-tang.md`, mục cùng ngày).
- `ten_phim` là trường tuỳ chọn ở `Options`: quy trình lưu trước ngày này không có khoá, đọc là tắt.

## Hộp «Tên phim» ở Kho → Video gốc (13/12/2026)

Người dùng: "làm tiêu đề phim ở /kho luôn ... làm thêm nút ở /kho để làm luôn các video gốc trong kho (chưa đăng) nếu video nào đăng rồi thì nói tôi để tôi sửa danh sách phát ở youtube". `features/kho/TenPhim.tsx`: nút cạnh «Thêm bằng link» (ẩn khi không quy trình nào bật «Đặt tên phim riêng» hoặc server cũ chưa có `/api/ten-phim`), hộp có ba nhóm: chưa có tên, đã đăng cần sửa danh sách phát trên YouTube, đã có tên chưa đăng.
- Nút không dùng `loading` khi đang chạy (nó khoá nút): người dùng vẫn phải mở được hộp để xem tiến độ và bấm Dừng.
- «Đã sửa trên YouTube» bắt nhập lại tên đang hiện trên YouTube (điền sẵn tên đề xuất): bộ đăng tìm danh sách phát theo đúng tên này.
- Thẻ video gốc hiện `flow.title_vi`, chưa có thì `ten_phim` (tên sẽ dùng, kèm nhãn phần; `boDuoi` bỏ nhãn khi gom thẻ), rồi mới tới tên gốc.
- **Không đặt `GoiY` ở tiêu đề `Dialog`:** `showModal` đưa focus vào nút đầu tiên của hộp nên chú giải tự bật ra. Để trong thân hộp.
- `Dialog` thân cao `calc(88dvh - 2px)`: trước đó hai viền làm hộp cao hết cỡ có hai thanh cuộn.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` `/kho` kèm các hộp (sáng, tối, 390px: 0 lỗi), xem ảnh chụp.

## Công tắc "Thu nhỏ cửa sổ trình duyệt" ở Cài đặt (14/12/2026)

Người dùng muốn cửa sổ trình duyệt (AI web, đăng bài) nằm ở taskbar thay vì bật lên. Thẻ `CuaSoTrinhDuyet` đầu trang Cài đặt, `batTatThuNho` → `PUT /api/browser {minimized}`; trang AI & hệ thống ghi "Thu nhỏ ở taskbar". Cách làm và số đo ở repo autoreup (`docs/memory/ai-web-va-dich.md`, mục cùng ngày).
- Công tắc bị khoá kèm lý do khi: server cũ chưa có trường `minimized`, biến môi trường đã định (`minimized_locked`), hoặc trình duyệt dùng chung đang tắt.

## Dải "Chuẩn bị trước" ở cuối khối Hàng đợi xử lý (14/12/2026)

Người dùng muốn máy rảnh thì làm sẵn từng công đoạn cho phim kế tiếp. `features/ChuanBiTruoc.tsx` đọc `GET /api/tang/xu_ly/chuan-bi` (30 giây, đang làm thì 10 giây vì server phải đọc cả Kho), công tắc `batTatChuanBi`. Cách làm ở repo autoreup (`docs/memory/toi-uu-quy-trinh.md`, mục cùng ngày).
- Server cũ chưa có API thì cả dải ẩn, khối Hàng đợi vẫn bình thường.
- `so_phim` (1 đến 5) đổi được qua API nhưng chưa có ô ở giao diện: mặc định 2 là con số đã chốt, có người cần mới thêm.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` trang Việc lịch (sáng, tối, 390px: 0 lỗi) với trạng thái giả qua proxy chỉ GET. Chưa thấy với dữ liệu thật của server mới.

## File sót trong Kho, gỡ nút "Vẫn dọn" (14/12/2026)

Người dùng: video "đã làm xong nhưng chưa đăng thì không được xóa". Hai video dài không thấy trên kênh đã bị dọn bằng nút "Vẫn dọn" hoặc đường tương tự.
- Tab Hoàn thành: nút Dọn (từng thẻ, chọn nhiều, tất cả) chỉ nhận cụm đã kiểm thấy đủ bài; server cũng chặn, phần giữ nguyên trả ở `chua_dang_du` và hiện trong toast.
- Kho → Dọn dẹp có thẻ "File lạ, cần bạn xem" (trước tên "File sót trong Kho"; `FileSot` ở `pages/kho/DonDep.tsx`, `GET /api/library/file-sot`). **Đừng thêm "Chọn tất cả"** ở thẻ này: file có thể là thành phẩm chưa đăng, phải xem tên từng file.
- Mục "file sót" của Cần chú ý trỏ `library.html?khu=don`, `lien-ket.ts` chuyển sang `/kho?tab=don`.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` với server cách ly có file giả (1440px sáng / tối: 0 lỗi; 390px đọc được, trang tràn ngang vì đường dẫn thư mục tạm dài ở đầu trang Kho).

## Loại bỏ thì phần còn lại sang tab Dọn dẹp (14/12/2026)

Người dùng: "loại bỏ là đưa qua tab dọn dẹp luôn". Nhóm "Video đã loại bỏ" ở Kho → Dọn dẹp (`GET/POST /api/library/cleanup-excluded`, trong `DonMotLan`): tác vụ lồng tiếng còn lại của video đã loại bỏ, trống thì ẩn nhóm. Toast sau khi loại bỏ nói còn bao nhiêu (`cauDaLoaiBo`, server trả `con_lai`). Tab Loại bỏ giữ nguyên (nơi khôi phục).

## Dọn dẹp: một danh sách, một nút (14/12/2026)

Người dùng hỏi "/kho?tab=cho_don /kho?tab=don là cái nào", rồi "tôi cần tính năng dễ sử dụng". Hai tab tên gần giống nhau và năm thẻ, mỗi thẻ một nút xoá riêng, nên không biết bấm đâu. Nay Kho → Dọn dẹp (`pages/kho/DonDep.tsx`) là:
- `DonMotLan`: "Dọn được X" + MỘT nút "Dọn X", ba nhóm chọn sẵn hết (`useCanDon`, cũng là số trên tab): video đã đăng đủ (`tab=cho_don` giao `cleanup-completed`), video đã loại bỏ (`cleanup-excluded`), file gốc của video đã đăng (`cleanup?unposted=false`). Dòng phụ ghi lịch tự dọn.
- "File lạ, cần bạn xem": không chọn sẵn, không "Chọn tất cả", trống thì ẩn.
- "Nâng cao" đóng sẵn: file gốc của video CHƯA đăng, file AutoReup tự tạo.
- **Why:** video làm xong mà chưa đăng không được mất vì một cú bấm nhanh.
- **How to apply:** chỉ đưa vào `DonMotLan` thứ SERVER đã xác nhận là đăng đủ hoặc người dùng đã loại bỏ. Thứ gì có thể chứa video chưa đăng thì để ở "Nâng cao" hay "File lạ". Đừng tách lại thành nhiều thẻ, nhiều nút.
- **Đã kiểm:** bấm dọn thật trên server cách ly có file giả (video chưa đăng và file lạ còn nguyên); `kiem-giao-dien` trên dữ liệu thật 1440px sáng / tối và 390px không lỗi.

## Công tắc "Claude chuẩn hoá lời gốc sau khi máy đọc" (15/12/2026)

Người dùng hỏi vì sao một video lồng tiếng lặp nhiều đoạn (watermark lẫn vào lời đọc từ hình), rồi chọn "làm cả hai lớp". Backend (repo autoreup, `chuan_hoa_loi_goc`, xem `autoreup/docs/memory/ai-web-va-dich.md` mục cùng ngày) luôn bỏ chữ watermark bằng mã, và nếu bật thì Claude Code CLI chuẩn hoá thêm. Ở đây: khung con trong mục ① của Quản lý AI › Lấy lời gốc, chỉ hiện khi máy đọc phụ đề đang bật VÀ server có trường `chuan_hoa_claude` (server cũ thì ẩn); huy hiệu "Claude chưa sẵn sàng" + link tab Dịch & điều phối khi `claude_san_sang` = false. Ghi qua `caiDatLoiGoc({ chuan_hoa_claude })`.
- **Đã kiểm:** `npm run build`, `kiem-giao-dien` `/ai?tab=loi_goc` 1440px và 390px, sáng / tối, 0 lỗi. Công tắc CHƯA bấm qua giao diện (chỉ đọc).

## Rà lại trang Kho: tab Loại bỏ, chờ đủ dữ liệu mới kết luận, thao tác ghi về useThaoTac (16/12/2026)

Người dùng: "toàn bộ page /kho quản lý chưa tốt ... cho phép sửa toàn bộ giao diện và API". Rà trên dữ liệu thật (chỉ đọc), làm bốn việc, không sửa backend:
- **Trang nói sai trong lúc đang tải:** `/api/library/cleanup-completed` mất ~2 giây, `/api/tang/xu_ly/cho-xu-ly` ~1,4 giây, nên trang từng ghi "Chưa có video nào chờ dọn", "Chưa bật việc tự dọn", "Chưa kiểm bài", tab Dọn dẹp "1" (thật là 14) trước khi dữ liệu về. Nay `htSan` / `donSan` ở `pages/Kho.tsx`: chưa đủ truy vấn thì ghi "Đang đọc ..." và khoá "Dọn dẹp tất cả"; số tab Dọn dẹp ẩn khi `useCanDon().dangDoc`. **How to apply:** câu phủ định ("chưa có", "chưa bật") chỉ hiện khi truy vấn tương ứng đã có `data`.
- **Tab Loại bỏ (`pages/kho/LoaiBo.tsx`):** 74 hồ sơ giữ chỗ (0 B) từng là 74 thẻ ảnh to, phần lớn là các phần của cùng video Bilibili. Nay hai nhóm theo lý do: "Bạn loại bỏ" và "Máy tự bỏ vì trùng nội dung" (ghi chú: không cần khôi phục, dán link `?p=N`); mỗi video một dòng (ảnh nhỏ, kênh, giờ loại bỏ, chip từng phần có ô chọn riêng, "Link gốc", "Khôi phục N phần"), "Chọn cả nhóm", 30 dòng rồi "Xem thêm", thanh chọn dính "Khôi phục". Tab này tải 500 mục một lần như Video gốc.
- **Thao tác ghi về `useThaoTac`:** `loaiBoVideo`, `khoiPhucLoaiBo` (cảnh báo khi có phần trùng nội dung), `noiVideo`, `chiaVideo` (2–20), `xoaThanhPham` (gõ `XOÁ`), `donHoanThanh` (lô 400, toast `chua_dang_du`); làm mới chung `KHOA_KHO`. Kho.tsx không còn gọi `post/del` trực tiếp (trừ `HangStudio` cũ).
- **Tách file:** Kho.tsx 1104 → ~690 dòng; thẻ cụm và luật bản / chờ đăng sang `pages/kho/TheCum.tsx`, khối Studio sang `HangStudio.tsx` (Studio không còn trên máy, khối giữ nguyên chờ quyết định gỡ). Đầu trang ghi "Ổ chứa Kho còn trống X" (`TrangKho.o_trong`, vàng dưới 20 GB).
- **Backend (cùng ngày, repo autoreup a2c642e):** `GET /api/library/cleanup-completed` 0,78 → 0,075 giây (gom cụm một lượt, đo thư mục bằng scandir), nên "Đang đọc..." ở tab Hoàn thành / Dọn dẹp giờ chỉ thoáng qua; giữ các guard vì máy bận vẫn có thể chậm.
- **Hộp chi tiết và Studio (cùng ngày):** `ChiTietKho` không còn gọi `post/put/del`: lưu thông số, xoá, chia video dài, Hoàn thành, «Đã lên rồi» qua `luuThongSoVideo`, `xoaMucKho`, `chiaVideoDai`, `datHoanThanh`, `ghiDaLen` (làm mới `KHOA_MUC` = `KHOA_KHO` + `kho-muc`, `kho-buoc`, `dang`); Loại bỏ dùng `loaiBoVideo`; Dừng / Huỷ việc đăng dùng `dungViecDang(id, ten, dangCho)`. Gỡ `HangStudio` (chọn page Studio, cập nhật trạng thái Studio) và nút «Gửi sang Studio» trong hộp chi tiết: project Studio không còn trên máy, đăng là việc của bộ đăng bằng trình duyệt. Dòng lỗi `publish.error` của Studio cũ vẫn hiện cho dữ liệu cũ. Backend `/api/studio` giữ nguyên.
- **Bốn khối còn lại (cùng ngày):** `AnhBiaViet` (`taoAnhBiaMoi`, `layAnhBiaGemini`, `xoaAnhBiaViet`), `ChonQuyTrinh` (`chuyenVaoQuyTrinh`: 409 thì hỏi rồi gửi `force`; `goKhoiQuyTrinh`), `DanhSachPhat` (`doiTenSeries`, `xoaSeries`, `quetSeries`), `DonDep` (`donMotLan` gửi theo nhóm, lô 400; `donFileGocChuaDang`, `xoaFileSot`, `xoaDuLieuTao`, `xoaHetDuLieuTao`) qua `useThaoTac`. Ba thao tác ảnh bìa dùng `ghiRoiLamMoi`: KHÔNG toast, ném lỗi lại cho hộp hiện kết quả / lỗi ngay trong hộp (kết quả Claude kiểm ảnh), làm mới truy vấn trong `finally`. Kiểu `KiemAnhBia`, `KetQuaAnhBiaMoi` chuyển vào `types.ts`.
- **Ba khối cuối (cùng ngày):** `HopDangKho` → `dangTuKho` (toast "info" khi server không xếp việc nào vì đã đăng rồi; hộp chỉ đóng khi server nhận; gõ `ĐĂNG` vẫn hỏi trong hộp), `ThemLink` → `themLinkVaoKho` (`ghiRoiLamMoi`, kết quả từng link hiện trong hộp; kiểu `KetQuaThemLink` ở `types.ts`), `LinkDaLuu` → `xoaFileGiuLink` (hộp xác nhận chuyển vào `thao-tac.ts`). Từ đây `features/kho`, `pages/kho` và `pages/Kho.tsx` không còn gọi `post/put/del`, chỉ còn GET.
- **Đã kiểm:** `npm run build`; `kiem-giao-dien` 6 tab Kho kèm hộp thoại (1440px sáng / tối) và 4 tab ở 390px, 0 lỗi; xem ảnh tab Loại bỏ. Các nút ghi mới CHƯA bấm thật (chỉ đọc); phần gọi API giữ đúng endpoint và thân yêu cầu cũ.

## Màn hình Chrome nhúng khi chạy Docker (26/12/2026)

Người dùng: "nhúng màn hình Chrome vào giao diện AutoReup luôn". `features/ManHinhChrome.tsx` nhúng noVNC ở `/man-hinh/` (`docker/nginx.conf` ở gốc repo), chỉ khi `GET /api/browser` trả `screen: true`; chạy thẳng trên Windows thì không hiện gì.

- **Why:** trong Docker, Chrome nằm ở màn hình ảo của container nên cửa sổ đăng nhập không hiện trên máy.
- **How to apply:** chỗ nào có nút đăng nhập mới thì gọi `useManHinhKhiDangNhap(ten đang chờ | null | undefined)`: tự mở hộp khi bắt đầu chờ, tự đóng khi xong. Không có mật khẩu: websockify kiểm Origin, nên đổi cổng giao diện phải đổi `WEB_PORT` của compose (kéo theo `MAN_HINH_NGUON`), đừng mở cổng 6080 ra ngoài.

## Tải video từ máy lên (26/12/2026)

Tab "Từ máy tính" ở `/tai-video` (`features/kho/TaiLenKho.tsx`, `tai-len.ts`). Danh sách đuôi và cỡ tối đa phải khớp `tai_len_kho.py` ở backend.

- **Why hàng đợi nằm ở module:** file vài GB tải lâu, người dùng đổi trang thì component bị gỡ, để trong state là mất lượt tải.
- **Đã kiểm:** Edge ẩn trên app cách ly: mp4, webm, file hỏng, file trùng, file 627 MB (tiến độ, đổi tab, huỷ, thử lại), sáng / tối, 390px, 0 lỗi JS. Chưa thử kéo thả bằng chuột thật và chưa chạy trong Docker.
