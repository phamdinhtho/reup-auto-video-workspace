# public/

Giao diện tĩnh, `backend/dev.py` phục vụ trực tiếp (`index.html` ở đường dẫn `/`, các trang khác ở `/<tên>.html`). Ngữ cảnh chung xem [../CLAUDE.md](../CLAUDE.md).

## Cấu trúc thư mục

```
public/
├── index.html        # Quy trình (trang chủ)
├── download.html     # Tải video
├── discover.html     # Khám phá
├── saved.html        # Kênh đã lưu
├── edit.html         # Chỉnh sửa
├── css/styles.css    # toàn bộ CSS
├── img/icons.svg     # sprite biểu tượng
└── js/
    ├── templates/    # HTML dựng bằng JS (chèn vào trang): shell.js, editor-panel.js, detail-dialog.js
    ├── shared/       # mọi trang đều nạp: core.js, api.js, settings.js
    ├── features/     # dùng ở nhiều trang: grid.js, detail.js, subtitles.js, editor.js
    └── pages/        # mỗi trang một (vài) file: flow.js + swap.js, download.js + dubbox.js, discover.js, saved.js, edit.js
```

- Mỗi tab là **một trang HTML riêng**, chuyển trang bằng link `<a>` (thanh bên do `templates/shell.js` dựng, mục đang mở lấy từ `<body data-page="...">`, đánh dấu bằng `aria-current="page"`). Không build, không framework, không thư viện ngoài.
- JS là script thường (không `type="module"`), nạp bằng `<script src>` theo thứ tự `templates → shared → features → pages`; mọi file cùng một phạm vi toàn cục. Mỗi trang chỉ liệt kê đúng file nó cần; thêm file mới thì thêm thẻ `<script>` vào các trang dùng nó. Đừng khai báo `const`/`let` trùng tên giữa các file (lỗi lúc nạp).
- Thanh bên, hộp thoại Cài đặt / Dữ liệu trên máy và `#toast` (mọi trang), khung trình chỉnh sửa `#edit-panel` (trang Quy trình và Chỉnh sửa, chèn thay `<div id="edit-panel-slot">`), khung chi tiết `#detail` (Khám phá, Kênh đã lưu) nằm trong `js/templates/` để không lặp HTML giữa các trang.
- Chuyển dữ liệu giữa các trang: khung chi tiết mở `download.html?url=<link>` (trang Tải video tự lấy thông tin rồi xoá tham số khỏi URL); nút "Chỉnh sửa" ở kết quả lưu `lastAnalysis` vào `sessionStorage` (khoá `EDIT_HANDOFF_KEY`) rồi mở `edit.html`, trang đó nạp lại vào `lastAnalysis`.
- Mã dùng chung giữa các file đặt ở `shared/`: `core.js` (`$`, `detectPlatform`, `toast`, `createProgress`, `setTheme`, `slugify`, `lastAnalysis`...), `api.js` (`translateTexts`, `saveChannel`, `pollJob`, `loadDubStatus`, `loadEditStatus`/`edStatus`...). Tham chiếu tới thứ chỉ có ở một số trang phải bọc kiểm tra (`$("wf-render")`, `typeof resetWorkflowView === "function"` trong `settings.js`).

## Cấu trúc JS

- `detectPlatform`: chỉ để gợi ý UI. Danh sách domain phải khớp `PLATFORMS` trong `../backend/config.py`; server mới là nơi quyết định.
- `analyze()` gọi `POST /api/analyze` (đường dẫn tương đối, cùng domain), `render(data)` đổ dữ liệu ra màn hình.
- Năm trang: "Quy trình", "Tải video", "Khám phá", "Kênh đã lưu", "Chỉnh sửa". `discover()` (`pages/discover.js`) gọi `GET /api/discover`, `renderDiscover()` dựng lưới video; bấm một video mở khung chi tiết, nút "Lấy thông tin & tải" chuyển sang `download.html?url=...`. `REGION_PLATFORMS` ở frontend chỉ để hiển thị danh sách nền tảng theo khu vực, phải khớp backend. Chủ đề gợi ý (`TOPICS`) đổi theo khu vực (khu vực `cn` dùng tiếng Trung).
- Bấm một video trong lưới (Khám phá, Kênh đã lưu) mở khung chi tiết `<dialog id="detail">` (`openDetail`), không tự phân tích. Khung có ảnh, tiêu đề (kèm bản gốc nếu đã dịch), kênh, lượt xem, link, và các nút "Lấy thông tin & tải" (mới chuyển sang tab "Tải video" và gọi `analyze()`), "Mở trên nền tảng", "Sao chép link", "☆ Lưu kênh".
- Nút ▶ trong khung chi tiết nhúng trình phát chính thức của nền tảng (`embedUrl`): YouTube (`youtube-nocookie.com/embed`), Bilibili (`player.bilibili.com`), TikTok (`tiktok.com/embed/v2`, video dọc). Chỉ nhúng khi `id` khớp mẫu chặt chẽ; iframe có `sandbox` và `referrerpolicy="strict-origin-when-cross-origin"` (YouTube cần referrer); đóng khung thì gỡ iframe (`stopPlayer`). Nền tảng chưa có trình phát nhúng (Facebook, Douyin) thì ẩn nút ▶. Video phát từ nền tảng gốc, không đi qua server.
- Thanh tiến trình: `createProgress(bar)` → `start(nhãn)` trả về `{ set(nhãn, phần trăm?), end(), fail() }`; có phần trăm thì chạy theo phần trăm, không thì chạy liên tục kèm số giây đã chờ (server chỉ trả kết quả một lần nên không có phần trăm thật cho phân tích/tìm kiếm). Hai thanh: `mainProgress` (`#pbar`, khung chính) và `dialogProgress` (`#dt-pbar`, khung chi tiết). Chỉ lần `start` mới nhất điều khiển thanh. Gắn vào `analyze`, `discover`, `openProfile`, `loadSubs`, `translateSubs` (phần trăm thật). Thêm tác vụ dài mới thì dùng lại, nhớ gọi `fail()` khi lỗi.
- Nút Tải xuống dùng `data.proxy_url` (đi qua server, ép tải về) khi có, nếu không thì mở `direct_url` ở tab mới. Sau khi có tên file thì nối `&name=` vào các `proxy_url` (nút chính, tải hình/tiếng, từng luồng lồng tiếng).
- Tab "Chỉnh sửa" là trình dựng video cơ bản (`ed` là trạng thái: nguồn, `start`/`end`, `t` là vị trí con trỏ, `cues`, `logo`). Khung xem trước dùng `#pv-video` (+ `#pv-audio` khi tiếng đi riêng: YouTube tách luồng hoặc chọn tiếng lồng), nạp qua `proxy_url` (cần Range) hoặc `URL.createObjectURL` của file tải lên. Timeline tính theo phần trăm thời lượng (`pctOf`), kéo bằng pointer events (`dragTime`); `renderTimeline` = `renderRuler` + `renderRange` (tay nắm cắt) + `renderCues` (khối phụ đề) + `renderPlayhead`. Tắt tiếng: `ed.mute` + `syncMute()` (gọi lại sau mọi chỗ đổi nguồn/tiếng; `pv.muted = ed.mute || useAudioEl()`), gửi `mute` khi xuất. Khi đang kéo tay nắm cắt chỉ được cập nhật tại chỗ (`updateRangeLive`), không dựng lại DOM (sẽ làm mất tay nắm đang kéo và đứt thao tác kéo); `setPointerCapture` luôn bọc try/catch. Logo đặt bằng tỉ lệ `fx`/`fy` (0..1 trên phần còn trống), CSS biến `--fx/--fy/--lsize/--lop`, khớp công thức `(W-w)*fx` ở backend. Nguồn `analysis` dùng `lastAnalysis` và các `proxy_url` làm mã nguồn, `upload` dùng `uploadEditFile`, `subs` là chỉ phụ đề. Phụ đề nạp qua `fetchEditCues` (dùng lại `subsCache`, dịch bằng `translateTexts`) hoặc `parseSubtitleFile`; `ed.cues` là bản sao để sửa. Xuất bằng `runEdit` và thăm dò `/api/edit/jobs/{id}` mỗi 0,7 giây, tiến độ ở `mainProgress`. Khi tab này mở, `body.editor-mode` nới rộng bố cục; rời tab thì `edPause()`. Tab tự ẩn form nếu `/api/edit/status` báo `enabled=false`. Thêm thao tác mới thì thêm vào cả `ed`, `runEdit` và trường tương ứng của `EditJob` ở backend.
- Lồng tiếng (`#dub-box`, nút `#to-dub` ở kết quả lấy thông tin): `initDubBox` đọc `/api/dub/status` để báo thiếu gì (edge-tts, whisper, mô hình) và dựng danh sách ngôn ngữ; `startDub` lấy lời gốc từ `/api/subtitles` (YouTube) hoặc để server nhận dạng giọng nói (`cues: null`), tạo job `/api/dub/jobs` rồi thăm dò bằng `pollJob`; `renderDubResult` hiện link tải theo `st.files`. `analysisSources(a)` đổi kết quả phân tích thành nguồn gửi server (ưu tiên luồng tiếng riêng). Nhận dạng giọng nói còn là nguồn phụ đề `stt` trong tab Chỉnh sửa (`fetchEditCues`).
- Tên file gợi ý ở kết quả phân tích: `slugify` (bỏ dấu, `đ`→`d`, chữ thường, gạch dưới, tối đa 120 ký tự) và `makeFileName` (dịch sang tiếng Việt qua `translateTexts` nếu tiêu đề không phải tiếng Việt; dịch lỗi thì dùng tiêu đề gốc).
- Phụ đề (khung chi tiết, chỉ YouTube): `resetSubs`/`loadSubs`/`renderSubs`/`translateSubs`/`subsTrack`. Dữ liệu cache theo id video trong `subsCache`; bản dịch máy nằm ở `data.viMachine` (tối đa `SUB_TRANSLATE_MAX` dòng, dịch tuần tự từng lô 30 dòng qua `translateTexts`). Bấm dòng phụ đề gọi `startPlayer(start)` (iframe có `&start=`). Xuất `.srt` và sao chép làm hoàn toàn ở trình duyệt. Nội dung phụ đề luôn gán bằng `textContent`.
- Các ô chọn ở tab Khám phá/Kênh đã lưu đặt `autocomplete="off"` để trình duyệt không khôi phục giá trị làm lệch danh sách nền tảng và chủ đề theo khu vực.
- Dịch tiêu đề: `translateTexts()` gọi `POST /api/translate`; `translateDiscoverTitles()`/`applyTitles()` đổi tiêu đề trong lưới (giữ bản gốc ở thuộc tính `title`), nút `#translate-title` dịch tiêu đề kết quả phân tích.
- Trang Kho (`library.html`, `pages/library.js`): danh sách file thật trong kho, nhóm theo nền tảng rồi kênh (`<details>`, trạng thái thu gọn nhớ ở `libClosed`; `renderLibrary`/`buildCard`), tìm/lọc nền tảng và kênh, trình phát `<dialog id="lib-player">` (`/api/library/{id}/file`, có `Range`), "Tải về", "Xoá"; tự thăm dò `GET /api/library` mỗi 1,5 giây khi còn tác vụ đang lưu; `?open=<mã>` mở thẳng trình phát. Ảnh xem trước lấy từ `/api/library/{id}/thumb` (server đã lưu về, không phụ thuộc link CDN hết hạn).
- Crawl kênh (`pages/saved.js`): `#p-crawl-n` + `#p-crawl` gọi `POST /api/library/crawl`, `pollCrawl` thăm dò `/api/library/crawls/{id}` mỗi 1,5 giây, `renderCrawl` hiện tiến độ/huỷ ở `#p-crawl-note`, mỗi lần thăm dò gọi lại `markLibraryRows` để video mới lưu hiện "✓ Trong kho"; `resumeCrawl` nối lại khi mở kênh đang được crawl. Nút `#p-crawl-more` ("Lấy thêm", `updateCrawlMore`) dùng `crawled_to`/`crawl_complete` của kênh (server ghi sau mỗi lần crawl, `refreshSavedProfile` nạp lại) làm `offset`. Trang Kho hiện các crawl đang chạy cùng danh sách tác vụ (`renderJobs`) và chỉ dựng lại lưới khi danh sách mục đổi (`lib.sig`).
- Tab "Kênh đã lưu": danh sách mặc định nhóm theo nền tảng (thứ tự theo `PLATFORM_KEYS`, có tiêu đề nhóm và số kênh), có thanh lọc theo nền tảng (`renderProfileFilter`) và chọn cách sắp xếp (`sortProfiles`: theo nền tảng / mới lưu / tên A–Z; lưu lựa chọn vào localStorage). Biểu tượng nền tảng lấy từ `icons.svg` qua `logoEl`/`setBadge`. `loadProfiles`/`renderProfiles`/`openProfile`/`deleteProfile`. Video của kênh tải theo lô `SAVED_PAGE` qua `fetchProfileVideos(p, offset)`; nút `#p-more` ("Xem thêm") nối thêm lô kế tiếp vào `savedItems` (bỏ trùng id) khi server báo `has_more`; `savedProfile` chặn kết quả của kênh cũ khi đã mở kênh khác. Lưới video dùng chung với Khám phá qua `createView` + `renderGrid` (mỗi view là một lưới + ô dịch + dòng ghi chú). Lưới Kênh đã lưu (YouTube, TikTok) không có ô dịch (`check` là `null`), luôn hiện tiêu đề gốc; chỉ lưới Khám phá gọi `translateView`. Lưới Kênh đã lưu bật `quickDownload`: mỗi thẻ có nút "Tải nhanh" (`quickDownload()` trong `features/grid.js`) gọi `/api/analyze` rồi tải thẳng `proxy_url&name=<tên file>` (không có proxy thì mở `direct_url` ở tab mới; video YouTube tách riêng hình và tiếng thì chuyển sang `download.html?url=` để chọn). Lưới này còn bật `library`: nút "Lưu vào kho" (`saveToLibrary`) gọi `librarySave(url, onStep)` trong `shared/api.js` (POST rồi thăm dò `/api/library/jobs/{id}`); sau khi dựng lưới `markLibraryRows` hỏi `libraryCheck(urls)` để gắn nhãn "✓ Trong kho" và đổi nút thành "Xem trong kho" (trỏ `library.html?open=<mã>`). Khoá video do server tính, JS không tự đoán. `saveChannel(url, name, avatar, btn)` gọi `POST /api/profiles`.
- Lịch sử gần đây lưu ở `localStorage` (khoá `video-tool-history`, tối đa 8 mục).
- Giao diện sáng/tối: mặc định theo hệ thống, nút ở thanh bên ghi đè bằng `data-theme` trên `<html>` và lưu khoá `clipnest-theme`. Màu khai báo **một lần** bằng `light-dark(sáng, tối)` trong `:root` của `css/styles.css` (kết hợp `color-scheme`), không còn hai bản; thêm màu mới thì viết `light-dark()` luôn.

## Giao diện theo nền tảng

- Biểu tượng nền tảng nằm trong `public/img/icons.svg` (sprite, dùng `<svg class="logo"><use href="img/icons.svg#youtube"/></svg>`): YouTube, TikTok, Facebook, Bilibili lấy từ Simple Icons (CC0, ghim phiên bản trong chú thích của file); Douyin không có trong bộ nên dùng chữ "抖". Logo là nhãn hiệu của chủ sở hữu, chỉ dùng để chỉ nền tảng được hỗ trợ; không tự vẽ lại hay sửa logo. Tô màu bằng `currentColor` theo `--p-fg`.

- Phần tử có `data-platform="youtube|tiktok|facebook|douyin|bilibili"` đổi tông màu cho chính nó và các phần tử con qua biến CSS `--p-accent`, `--p-btn`, `--p-btn-hover`, `--p-bg`, `--p-fg`, `--p-stripe` (đầu `css/styles.css`, màu viết bằng `light-dark()`). Không dùng logo, chỉ dùng màu.
- Khung chính `#main-card` đổi theo ngữ cảnh qua `setTheme(platform)`: tab "Tải video" theo link đang nhập/kết quả phân tích, tab "Khám phá" theo nền tảng đang chọn, tab "Kênh đã lưu" theo kênh đang mở. Chip, badge và dòng profile tự đặt `data-platform` riêng.
- Thêm nền tảng mới: thêm một khối `[data-platform="..."]` (màu `light-dark()`) trong `css/styles.css`, một chip trong `index.html` và `download.html` (`<div id="platforms">`) và tên vào `PLATFORMS` (`js/shared/core.js`).

## Khi sửa

- Dữ liệu từ server (tiêu đề, thumbnail, URL) chỉ gán bằng `textContent` hoặc thuộc tính, **không dùng `innerHTML`**.
- `localStorage` và `navigator.clipboard` luôn bọc try/catch; trang phải chạy được khi chúng không dùng được.
- Sửa giao diện thì sửa `css/styles.css`; không thêm `<style>` vào các trang HTML.
- Màu dùng biến CSS ở `:root` (kiểu `light-dark()`). Không hard-code màu mới ngoài hệ biến.
- Bố cục: thanh bên trái (`.sidebar`: thương hiệu, tab, nút tiện ích) và `.content > .wrap`; dưới 820px thanh bên thành thanh trên + thanh tab cố định ở đáy. Mỗi tab có tiêu đề/mô tả ở `.page-head`. Giữ layout dùng được ở màn hình điện thoại (breakpoint 820px và 560px).
- Thành phần dùng chung: `.btn` (+ `.lg`, `.small`, `.secondary`, `.icon-btn`), công tắc là `.check` + checkbox, nhóm chọn dạng viên là `.seg`, thẻ chọn chế độ là `.mode-cards`, khung nhóm tuỳ chọn là `.panel`. Tham chiếu sprite icon dùng `img/icons.svg?v=N#...`; thêm/sửa biểu tượng trong `icons.svg` thì tăng `N` ở mọi nơi để trình duyệt không dùng bản cũ.
- Thuật ngữ hiển thị: "Lấy thông tin" (link), "Xuất video" (thay "render"), "Phụ đề cứng/mềm", "Xoá chữ & logo gốc", "bản âm thanh/tiếng" (thay "luồng"). Giữ nhất quán khi thêm chữ mới.
- Nút Tải xuống là link tới CDN khác domain nên thuộc tính `download` bị bỏ qua; giữ dòng gợi ý "Lưu video". Không thể `fetch` blob vì CDN không bật CORS.
- Ảnh thumbnail dùng `referrerpolicy="no-referrer"` và có fallback khi lỗi; giữ lại.
- Trường response đổi tên ở backend thì sửa `render()` tương ứng.
- Chữ giao diện bằng tiếng Việt.

## Kiểm tra

Mở bằng `./run-mac.sh` (cần API), hoặc mở file trực tiếp để xem giao diện (phân tích sẽ lỗi vì không có `/api`). Kiểm tra cả sáng/tối và màn hình hẹp.
- Nút phụ/tiện ích dùng biểu tượng thay chữ: `<svg class="ico"><use href="img/icons.svg#ui-...">` (nét viền, symbol `ui-*` trong `img/icons.svg`) kèm `aria-label` và `title`. Nút có JS đổi chữ (Dịch, Phân tích, Xuất...) giữ nguyên chữ; nút lưu kênh dùng ☆/★.
- Logo mặc định: lưu ở server (`/api/edit/logo`), tự nạp khi vào tab Chỉnh sửa (`autoLoadLogo`); vị trí/cỡ/độ đậm nhớ ở `localStorage` khoá `clipnest-logo`. Logo đã lưu được đăng ký lại bằng `registerSavedLogo()` mỗi lần xuất vì mã tải lên có hạn.
- Trình chỉnh sửa nhúng trong trang Quy trình: `#edit-panel` được chuyển vào `wfEditSlot` (xem `wfMountEditor`/`wfUnmountEditor` trong `pages/flow.js`); đừng tạo bản sao vì mã JS gắn theo id. `ed.inFlow` cho biết đang nhúng. `features/editor.js` không biết gì về quy trình: trang Quy trình gắn `ed.onEdited`/`ed.isCovered` để nhận bản xuất. Trang Chỉnh sửa (`pages/edit.js`) tự hiện panel và bật `editor-mode`.
- Cài đặt (`<dialog id="settings">`, đối tượng `settings`, `applySettings()`): đọc/ghi `localStorage` khoá `clipnest-settings`; muốn thêm một giá trị mặc định thì thêm vào `SETTINGS_DEFAULT`, `loadSettings`, `applySettings` và `syncSettingsForm`. Danh sách ngôn ngữ/giọng lấy từ `/api/dub/status` và `/api/dub/voices`.
- Kết quả quy trình (`renderWfResult`, `renderSwResult`): thẻ xem trước dùng chung `wfPreviewCard({videoUrl, offset, langs})` (video + `<audio>` mp3 đồng bộ bằng `sync()`, tiếng riêng thì video `muted`; phụ đề dựng thành WebVTT blob gắn bằng `<track>`, dời `offset` giây khi video đã bị cắt đầu), `wfDownloadTop` dựng nút tải chính và mục "Bản khác". `wf.edited = { id, name, offset }`; khung "Hoàn tất" của trình chỉnh sửa tự ẩn (`#e-result.covered`) khi bản xuất đã hiện ở Tải xuống.
