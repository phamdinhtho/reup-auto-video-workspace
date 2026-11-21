# Kiểm tra giao diện trên trình duyệt thật

Giao diện là JS thuần chia nhiều file, dùng chung phạm vi toàn cục, không có bước build. Sai một tên hay sai thứ tự
`<script>` chỉ lộ ra khi chạy trang, nên bộ này mở từng trang trên Chrome thật rồi so với kết quả mong đợi. Dùng khi
**tách/sắp xếp lại file JS** hoặc sửa phần lõi dùng chung (`shared/`, `features/`).

## Chạy

```bash
python tests/browser/run.py                      # so với golden.json (~50 giây)
python tests/browser/run.py --against <git ref>  # so với giao diện ở một commit/nhánh khác (~100 giây)
python tests/browser/run.py --update-golden      # ghi lại golden.json sau thay đổi giao diện CÓ CHỦ ĐÍCH
BROWSER_TESTS=1 python -m unittest tests.giao_dien.test_trinh_duyet   # cùng việc với dòng đầu, trong unittest
```

Biến môi trường (đặt trước lệnh, dùng khi gỡ lỗi): `BROWSER_TEST_TIMEOUT=<giây>` (mặc định 240; máy chậm cần hơn),
`BROWSER_TEST_VERBOSE=1` (in tiến độ từng trang/bước để biết bộ kiểm tra kẹt ở đâu), `BROWSER_TEST_ONLY=library,flow`
(chỉ chạy các nhóm kịch bản đó; kết quả thiếu nên bị cấm dùng cùng `--update-golden`).

Cần Node 22+ (có `WebSocket` sẵn, không cài thêm gói nào) và Chrome hoặc Edge. Tìm theo chỗ cài thông thường;
đặt `CHROME_PATH` nếu ở chỗ khác. Thiếu một trong hai thì **bỏ qua** (mã thoát 3), không báo lỗi.

## Cách hoạt động

`run.py` tự làm hết: tạo dữ liệu mẫu cố định trong thư mục tạm (`seed.py`: Kho 6 mục, 2 kênh, 1 quy trình theo lịch;
không đụng `data/` thật), chọn cổng trống, dựng server, gọi `check.mjs`, rồi dọn.

`check.mjs` mở Chrome không giao diện qua Chrome DevTools Protocol và ghi:

- **Mỗi trang** (8 trang): lỗi (exception, `console.error`, HTTP >= 400, request hỏng), tên toàn cục (hàm và `const`
  cấp cao), danh sách `id`, số phần tử (không tính `<script>`, nên đổi cách chia file không làm lệch), số nút, các
  endpoint `/api` được gọi.
- **Kịch bản tương tác** (`scenarios.mjs`: trang Lịch, Quy trình, Chỉnh sửa; riêng `scheduleSave` đo **payload thật** của nút Lưu ở khung chỉnh sửa quy trình, gồm cả các thông báo kiểm tra hợp lệ): bấm công tắc, đổi ô chọn, lọc/tìm hàng
  đợi, thêm vùng che, parse phụ đề... và ghi trạng thái form/DOM sau từng bước. `scheduleRefresh`, `ketQuaRefresh` (trang Kết quả video), `flowRefresh`
  đo lần tự làm mới có hoãn khi người dùng đang thao tác không (`veKhiRanh` ở `shared/core.js`): giả lập nhấn chuột bằng `PointerEvent`; trang trong Chrome
  không giao diện không có focus nên rời ô không phát `focusout`, bước nào cần thì chờ lưới an toàn kiểm lại mỗi giây.

Có lỗi trong trang thì luôn thất bại, kể cả khi golden khớp.

## Hermetic

Bốn endpoint phụ thuộc máy (`/api/edit/status`, `/api/dub/status`, `/api/translate/status`, `/api/studio`) bị chặn ở
trình duyệt và trả dữ liệu cố định trong `fixtures.json`, nên kết quả không đổi giữa máy có/không có ffmpeg, mạng hay
Claude CLI, và không bao giờ gọi thật tới Studio. Biến môi trường ảnh hưởng server (`LIBRARY`, `EDITOR`, `*_FILE`...)
bị bỏ đi khi dựng server kiểm tra.

Dữ liệu cố định (id, thời gian) và các bước chỉ đo **trạng thái cuối** (không đo từng lần bấm khi công tắc kích
hoạt nạp bất đồng bộ) để lần chạy nào cũng ra cùng kết quả. Nếu thêm bước mới, chạy lại vài lần để chắc nó xác định.

## Khi nào cập nhật golden

`golden.json` là ảnh chụp "đúng" hiện tại. Khi lệch:

1. Đọc phần "Khác với golden". Mất tên toàn cục, mất id, `ReferenceError` gần như chắc chắn là lỗi (thiếu thẻ
   `<script>`, đổi tên hàm).
2. Chỉ khi thay đổi là **chủ ý** (thêm trang/nút/hàm, đổi form) thì `--update-golden` rồi commit kèm thay đổi đó.
3. Sau khi tách file, `--against <commit trước khi tách>` là phép so sánh chặt nhất: cùng backend, hai bản giao diện.

## Thêm kiểm tra

Thêm bước vào `scenarios.mjs` (mỗi bước là một biểu thức JS chạy trong trang, trả về giá trị JSON được), hoặc thêm
trang vào `PAGES` ở `check.mjs`. Cần dữ liệu mẫu mới thì sửa `seed.py` (giữ mọi mã và thời gian cố định).
