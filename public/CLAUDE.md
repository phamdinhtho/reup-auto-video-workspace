# public/

Giao diện tĩnh, Vercel phục vụ trực tiếp (`index.html` ở đường dẫn `/`). Ngữ cảnh chung xem [../CLAUDE.md](../CLAUDE.md).

## File

- `index.html`: HTML + JS thuần, không build, không framework, không thư viện ngoài.
- `styles.css`: toàn bộ CSS, nối vào bằng `<link rel="stylesheet" href="styles.css">` (đường dẫn tương đối, Vercel phục vụ như file tĩnh).

## Cấu trúc JS

- `detectPlatform`: chỉ để gợi ý UI. Danh sách domain phải khớp `PLATFORMS` trong `../api/index.py`; server mới là nơi quyết định.
- `analyze()` gọi `POST /api/analyze` (đường dẫn tương đối, cùng domain), `render(data)` đổ dữ liệu ra màn hình.
- Có hai tab: "Dán link" và "Khám phá" (`showTab`). `discover()` gọi `GET /api/discover`, `renderDiscover()` dựng lưới video; bấm một video thì điền link, chuyển về tab "Dán link" và gọi `analyze()`. `REGION_PLATFORMS` ở frontend chỉ để hiển thị danh sách nền tảng theo khu vực, phải khớp backend. Chủ đề gợi ý (`TOPICS`) đổi theo khu vực (khu vực `cn` dùng tiếng Trung).
- Bấm một video trong lưới (Khám phá, Kênh đã lưu) mở khung chi tiết `<dialog id="detail">` (`openDetail`), không tự phân tích. Khung có ảnh, tiêu đề (kèm bản gốc nếu đã dịch), kênh, lượt xem, link, và các nút "Phân tích & tải" (mới chuyển sang tab "Dán link" và gọi `analyze()`), "Mở trên nền tảng", "Sao chép link", "☆ Lưu kênh".
- Nút ▶ trong khung chi tiết nhúng trình phát chính thức của nền tảng (`embedUrl`): YouTube (`youtube-nocookie.com/embed`), Bilibili (`player.bilibili.com`), TikTok (`tiktok.com/embed/v2`, video dọc). Chỉ nhúng khi `id` khớp mẫu chặt chẽ; iframe có `sandbox` và `referrerpolicy="strict-origin-when-cross-origin"` (YouTube cần referrer); đóng khung thì gỡ iframe (`stopPlayer`). Nền tảng chưa có trình phát nhúng (Facebook, Douyin) thì ẩn nút ▶. Video phát từ nền tảng gốc, không đi qua server.
- Thanh tiến trình: `createProgress(bar)` → `start(nhãn)` trả về `{ set(nhãn, phần trăm?), end(), fail() }`; có phần trăm thì chạy theo phần trăm, không thì chạy liên tục kèm số giây đã chờ (server chỉ trả kết quả một lần nên không có phần trăm thật cho phân tích/tìm kiếm). Hai thanh: `mainProgress` (`#pbar`, khung chính) và `dialogProgress` (`#dt-pbar`, khung chi tiết). Chỉ lần `start` mới nhất điều khiển thanh. Gắn vào `analyze`, `discover`, `openProfile`, `loadSubs`, `translateSubs` (phần trăm thật). Thêm tác vụ dài mới thì dùng lại, nhớ gọi `fail()` khi lỗi.
- Tên file gợi ý ở kết quả phân tích: `slugify` (bỏ dấu, `đ`→`d`, chữ thường, gạch dưới, tối đa 120 ký tự) và `makeFileName` (dịch sang tiếng Việt qua `translateTexts` nếu tiêu đề không phải tiếng Việt; dịch lỗi thì dùng tiêu đề gốc).
- Phụ đề (khung chi tiết, chỉ YouTube): `resetSubs`/`loadSubs`/`renderSubs`/`translateSubs`/`subsTrack`. Dữ liệu cache theo id video trong `subsCache`; bản dịch máy nằm ở `data.viMachine` (tối đa `SUB_TRANSLATE_MAX` dòng, dịch tuần tự từng lô 30 dòng qua `translateTexts`). Bấm dòng phụ đề gọi `startPlayer(start)` (iframe có `&start=`). Xuất `.srt` và sao chép làm hoàn toàn ở trình duyệt. Nội dung phụ đề luôn gán bằng `textContent`.
- Các ô chọn ở tab Khám phá/Kênh đã lưu đặt `autocomplete="off"` để trình duyệt không khôi phục giá trị làm lệch danh sách nền tảng và chủ đề theo khu vực.
- Dịch tiêu đề: `translateTexts()` gọi `POST /api/translate`; `translateDiscoverTitles()`/`applyTitles()` đổi tiêu đề trong lưới (giữ bản gốc ở thuộc tính `title`), nút `#translate-title` dịch tiêu đề kết quả phân tích.
- Tab "Kênh đã lưu": danh sách mặc định nhóm theo nền tảng (thứ tự theo `PLATFORM_KEYS`, có tiêu đề nhóm và số kênh), có thanh lọc theo nền tảng (`renderProfileFilter`) và chọn cách sắp xếp (`sortProfiles`: theo nền tảng / mới lưu / tên A–Z; lưu lựa chọn vào localStorage). Biểu tượng nền tảng lấy từ `icons.svg` qua `logoEl`/`setBadge`. `loadProfiles`/`renderProfiles`/`openProfile`/`deleteProfile`. Lưới video dùng chung với Khám phá qua `createView` + `renderGrid` + `translateView` (mỗi view là một lưới + ô dịch + dòng ghi chú). `saveChannel(url, name, avatar, btn)` gọi `POST /api/profiles`.
- Lịch sử gần đây lưu ở `localStorage` (khoá `video-tool-history`, tối đa 8 mục).

## Giao diện theo nền tảng

- Biểu tượng nền tảng nằm trong `public/icons.svg` (sprite, dùng `<svg class="logo"><use href="icons.svg#youtube"/></svg>`): YouTube, TikTok, Facebook, Bilibili lấy từ Simple Icons (CC0, ghim phiên bản trong chú thích của file); Douyin không có trong bộ nên dùng chữ "抖". Logo là nhãn hiệu của chủ sở hữu, chỉ dùng để chỉ nền tảng được hỗ trợ; không tự vẽ lại hay sửa logo. Tô màu bằng `currentColor` theo `--p-fg`.

- Phần tử có `data-platform="youtube|tiktok|facebook|douyin|bilibili"` đổi tông màu cho chính nó và các phần tử con qua biến CSS `--p-accent`, `--p-btn`, `--p-btn-hover`, `--p-bg`, `--p-fg`, `--p-stripe` (cuối `styles.css`, có bản dark mode). Không dùng logo, chỉ dùng màu.
- Khung chính `#main-card` đổi theo ngữ cảnh qua `setTheme(platform)`: tab "Dán link" theo link đang nhập/kết quả phân tích, tab "Khám phá" theo nền tảng đang chọn, tab "Kênh đã lưu" theo kênh đang mở. Chip, badge và dòng profile tự đặt `data-platform` riêng.
- Thêm nền tảng mới: thêm một khối `[data-platform="..."]` (light + dark) trong `styles.css`, một chip trong `index.html` và tên vào `PLATFORMS`.

## Khi sửa

- Dữ liệu từ server (tiêu đề, thumbnail, URL) chỉ gán bằng `textContent` hoặc thuộc tính, **không dùng `innerHTML`**.
- `localStorage` và `navigator.clipboard` luôn bọc try/catch; trang phải chạy được khi chúng không dùng được.
- Sửa giao diện thì sửa `styles.css`; không thêm `<style>` vào `index.html`.
- Màu dùng biến CSS ở `:root`, có bản dark mode trong `@media (prefers-color-scheme: dark)`. Không hard-code màu mới ngoài hệ biến.
- Giữ layout dùng được ở màn hình điện thoại (breakpoint 480px).
- Nút Tải xuống là link tới CDN khác domain nên thuộc tính `download` bị bỏ qua; giữ dòng gợi ý "Lưu video". Không thể `fetch` blob vì CDN không bật CORS.
- Ảnh thumbnail dùng `referrerpolicy="no-referrer"` và có fallback khi lỗi; giữ lại.
- Trường response đổi tên ở backend thì sửa `render()` tương ứng.
- Chữ giao diện bằng tiếng Việt.

## Kiểm tra

Mở bằng `vercel dev` (cần API), hoặc mở file trực tiếp để xem giao diện (phân tích sẽ lỗi vì không có `/api`). Kiểm tra cả sáng/tối và màn hình hẹp.
