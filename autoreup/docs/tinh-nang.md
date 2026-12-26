# Tính năng

Mô tả chi tiết từng tính năng của giao diện và API tương ứng. Cài đặt và gỡ cài đặt xem [cai-dat.md](cai-dat.md).

- [Nhóm gợi ý thịnh hành](#nhóm-gợi-ý-thịnh-hành-抖音-快手-红果短剧)
- [Cài đặt (giọng đọc, giá trị mặc định)](#cài-đặt-giọng-đọc-giá-trị-mặc-định)
- [Quy trình tự động (2 quy trình)](#quy-trình-tự-động-tab-quy-trình)
- [Xem chi tiết và phát video](#xem-chi-tiết-và-phát-video)
- [Kênh đã lưu (theo dõi kênh)](#kênh-đã-lưu-theo-dõi-kênh)
- [Tổng quan (trang chủ)](#tổng-quan-trang-chủ)
- [Kho (lưu file video trên máy)](#kho-lưu-file-video-trên-máy)
- [Quy trình theo lịch](#quy-trình-theo-lịch-nhiều-quy-trình-mỗi-cái-một-lịch)
- [Lịch (một nút lấy video mới, tự chạy theo giờ)](#lịch-một-nút-lấy-video-mới-tự-chạy-theo-giờ)
- [Dịch sang tiếng Việt](#dịch-sang-tiếng-việt)
- [Phụ đề và bản dịch tiếng Việt (YouTube)](#phụ-đề-và-bản-dịch-tiếng-việt-youtube)
- [Tên file gợi ý](#tên-file-gợi-ý)
- [Video nhiều lồng tiếng](#video-nhiều-lồng-tiếng)
- [Tải về máy (tải qua server)](#tải-về-máy-tải-qua-server)
- [Lồng tiếng đa ngôn ngữ](#lồng-tiếng-đa-ngôn-ngữ)
- [Chỉnh sửa video (tab "Chỉnh sửa")](#chỉnh-sửa-video-tab-chỉnh-sửa)

## Nhóm gợi ý thịnh hành (抖音, 快手, 红果短剧)

Dưới các chủ đề ở tab Khám phá có ba nhóm: 抖音, 快手, 红果短剧. Bấm một nhóm sẽ hiện các từ khoá gợi ý (phim AI, AI短剧, AI电影...). Bấm một từ khoá thì chuyển sang khu vực Trung Quốc, nền tảng Bilibili và tìm luôn, vì Douyin/Kuaishou/Hongguo chưa lấy được danh sách video. Nhóm 抖音 và 快手 có thêm nút "Mở ... ↗" để mở trang tìm kiếm gốc trong tab mới. Danh sách từ khoá là hằng `SUGGEST_GROUPS` trong `public/index.html`, tự chỉnh được.

## Cài đặt (giọng đọc, giá trị mặc định)

Nút bánh răng ở header mở hộp **Cài đặt**, lưu ngay trong trình duyệt (`localStorage`, khoá `clipnest-settings`) và áp dụng cho toàn trang:

- **Tự nhận dạng giọng nam/nữ:** ô "Tự nhận dạng giọng nam/nữ của người nói trong video gốc" (mặc định bật, ở form Quy trình và trong khung Sửa quy trình theo lịch) nghe cao độ giọng nói gốc ở các dòng lời thoại (`giong_noi/services/nhan_dien_gioi_tinh.py`, tự tương quan bằng numpy, không thêm thư viện) rồi chọn giọng đọc cùng giới: F0 trung vị dưới 152 Hz là nam, trên 168 Hz là nữ; sát ngưỡng (giọng nam cao, nữ trầm, trẻ em), video không có lời hoặc toàn nhạc thì không kết luận và dùng nút Nữ/Nam của form. Một video chỉ có một kết quả (giọng chiếm ưu thế), chưa tách từng người nói. Khi bật, form hiện cả ô giọng Nữ và Nam cho mỗi ngôn ngữ (`voices_by`), kết quả hiện ở phần kết quả ("Giọng người nói trong video gốc: nam (~118 Hz) → đọc bằng giọng nam") và là công đoạn `gender` của quy trình chuẩn; lưu cạnh mục Kho nên chạy lại không phải nghe lại.
- **Giọng đọc:** giọng mặc định nữ/nam (mặc định: nam), tốc độ đọc từ −30% đến +30% (mặc định: +15%), và giọng nữ, giọng nam chọn sẵn cho từng ngôn ngữ (danh sách giọng của edge-tts, để "Mặc định" thì dùng giọng được ghi tên ngay trong ô chọn). Form Quy trình cũng hiện giọng đang dùng cho từng ngôn ngữ đã chọn, đổi và nghe thử ngay tại đó. Tiếng Việt có thêm 3 giọng AI chạy tại máy của VieNeu-TTS khi đã cài ([cai-dat.md](cai-dat.md#giọng-vieneu-tiếng-việt-tuỳ-chọn)): Trúc Ly (nữ, mặc định của giọng nữ), Adam bựa (nam, mặc định của giọng nam) và Thiện Minh (nam); chưa cài thì dùng HoaiMy/NamMinh của edge-tts. Nút loa cạnh mỗi ngôn ngữ **nghe thử** một câu mẫu bằng đúng giọng và tốc độ đang chọn (cần mạng và chạy trên máy cá nhân).
- **Tên file phụ đề kiểu Facebook:** bật "Đặt tên file .srt theo chuẩn Facebook" thì file .srt được đặt tên `tên.vi_VN.srt`, `tên.en_US.srt`... (ngôn ngữ viết thường, quốc gia viết hoa, nối bằng `_`) để tải thẳng lên Facebook; áp dụng cho các file .srt của quy trình, lồng tiếng và xuất từ tab Chỉnh sửa. Mã quốc gia lấy từ bảng ngôn ngữ lồng tiếng (`srt_locale` trong `backend/giong_noi/services/long_tieng.py`); mã của tiếng Ả Rập (`ar_SA`) và Bồ Đào Nha (`pt_BR`) chưa kiểm chứng với Facebook.
- **Mặc định cho toàn trang:** các ngôn ngữ lồng tiếng và phụ đề được tick sẵn (mặc định: Việt, Anh, Tây Ban Nha, Bồ Đào Nha, Indonesia, Pháp, Ả Rập, Hindi, Thái), render video có tiếng lồng, xuất file .srt (tắt được), phụ đề cố định trên video. Các giá trị này điền sẵn vào tab Quy trình và khung lồng tiếng ở tab Dán link; khung lồng tiếng ở tab Dán link vẫn chỉ cho tối đa 6 ngôn ngữ.
- Giọng và tốc độ trong cài đặt được gửi kèm mọi tác vụ lồng tiếng. Nút "Đặt lại mặc định" xoá các tuỳ chỉnh.

## Quy trình tự động (tab "Quy trình")

Tab có hai quy trình, chọn bằng công tắc ở đầu tab.

### Quy trình 1: reup nhiều ngôn ngữ

Dán một link rồi bấm "Chạy quy trình" để làm liền một mạch (chỉ chạy khi dùng trên máy cá nhân, cùng điều kiện với lồng tiếng):

1. **Lấy thông tin video** (như tab Tải video).
2. **Phát hiện ngôn ngữ của video** bằng cách nghe 30 giây đầu của âm thanh (whisper.cpp hoặc API, cần bộ nhận dạng giọng nói; chính xác vì đo từ tiếng nói thật). Chưa có bộ nhận dạng thì lấy theo phụ đề, rồi đoán theo chữ trong tiêu đề/mô tả (chỉ là ước đoán). Kết quả hiện dạng "✓ Ngôn ngữ video: 🇨🇳 Tiếng Trung". Lưu ý: đó là **ngôn ngữ**, không chắc là quốc gia (tiếng Trung có thể từ Đài Loan, tiếng Anh từ nhiều nước), và TikTok/YouTube/Facebook là nền tảng quốc tế nên không suy ra nước từ nền tảng.
3. **Dịch tên và mô tả sang tiếng Việt** và đặt tên file gạch dưới theo tên tiếng Việt (video đã là tiếng Việt thì giữ nguyên).
4. **Lời gốc, dịch và lồng tiếng** các ngôn ngữ đã chọn (mặc định theo Cài đặt: Việt, Anh, Tây Ban Nha, Bồ Đào Nha, Indonesia, Pháp, Ả Rập, Hindi, Thái; có nút "Chọn tất cả"; không giới hạn số ngôn ngữ nhưng càng nhiều càng lâu). Lời gốc lấy từ phụ đề YouTube, không có thì nhận dạng giọng nói. Tuỳ chọn render mp4 có tiếng lồng và phụ đề cố định (xem mục Lồng tiếng). **Theo ngôn ngữ phát hiện:** video tiếng Trung (hoặc không xác định được nhưng đến từ Douyin/Bilibili/Kuaishou) thì bỏ tiếng gốc, bản render chỉ có tiếng lồng, tiếng Việt luôn được thêm và đứng đầu. Video đã là tiếng Việt thì giữ tiếng gốc làm luồng mặc định và không lồng tiếng Việt; nếu chỉ chọn tiếng Việt thì quy trình bỏ qua bước lồng tiếng. Video ngôn ngữ khác: tiếng lồng là mặc định, tiếng gốc làm luồng phụ. Nút lồng tiếng ở tab Dán link vẫn chỉ xét theo nền tảng.
**Kết quả của quy trình** gồm các mục theo thứ tự: **Xem trước**, **Tải xuống**, **Chỉnh sửa**, **Tên và mô tả để đăng**.
- **Xem trước** phát video cuối cùng (bản đã chỉnh sửa nếu có). Chọn **Tiếng** (theo video hoặc mp3 của từng ngôn ngữ, đồng bộ với hình) và **Phụ đề** (từng ngôn ngữ, hiện ngay trên video) để xem giống như khi đăng. Phụ đề ở đây chỉ để xem thử, muốn in lên hình thì bật "Phụ đề cứng". Nút "Xem trước" ở từng dòng ngôn ngữ chọn cả tiếng lẫn phụ đề của ngôn ngữ đó.
- **Tải xuống**: nút lớn là bản cuối cùng (đã chỉnh sửa nếu có), kèm zip; bản chưa chỉnh sửa nằm trong mục "Bản khác". Mỗi ngôn ngữ có mp3 và .srt.

4. **Chỉnh sửa:** khi quy trình xong (có video render), trình chỉnh sửa **tự mở** ngay trong tab Quy trình (nếu đã đóng thì nút "Chỉnh sửa, chèn logo..." mở lại), với video đã lồng tiếng, không phải chuyển tab: chèn logo (logo mặc định tự nạp), cắt đoạn, sửa phụ đề rồi bấm Xuất. Bản đã chỉnh sửa tự hiện ở mục Tải xuống. Bấm tab "Chỉnh sửa" thì trình chỉnh sửa trở về chỗ cũ.
5. **Tải xuống:** video đã chỉnh sửa (nếu có), video lồng tiếng, file zip (tất cả mp3 và phụ đề), và từng mp3, từng phụ đề `.srt` theo ngôn ngữ.
6. **Tên và mô tả để đăng:** tên tiếng Việt, tên gốc, tên file và mô tả tiếng Việt (nếu video có), mỗi mục có nút sao chép. Mô tả dài chỉ dịch phần đầu; nếu bộ dịch lỗi thì giữ nguyên văn.

### Quy trình 2: thay tiếng vào video mới

Dùng khi đã có một video **đã được dịch tiếng Việt** và muốn lấy tiếng đó đặt vào video hình khác:

1. **Nguồn âm thanh:** link (hoặc file tải lên) của video đã có tiếng Việt.
2. **Video hình mới:** một hoặc nhiều clip (link hoặc file tải lên, tối đa 30), ghép theo thứ tự. Tiếng gốc của các clip bị bỏ (tắt tiếng). Khung hình theo clip đầu tiên (tối đa 1920 cạnh dài), clip khác tỉ lệ được đệm viền đen, 30 khung/giây.
3. **Độ dài kết quả:** theo âm thanh (mặc định: video ngắn hơn thì giữ khung hình cuối, dài hơn thì cắt), lặp video cho đủ âm thanh, hoặc theo video.
4. **Nhạc nền (tuỳ chọn, tắt mặc định):** bật công tắc **Thêm nhạc nền vào video**, chọn file nhạc và âm lượng (5–100%, mặc định 25% so với âm thanh chính). Nhạc lặp cho đủ độ dài video, mờ dần 2 giây ở cuối và chỉ trộn vào **video**; file mp3 tách ra vẫn là âm thanh gốc. Giọng giữ nguyên mức, và nhạc vẫn chạy tiếp khi giọng ngắn hơn video. File nhạc tải lên hết hạn sau 6 giờ nên không nhớ qua phiên. Tắt công tắc thì video chỉ có âm thanh của nguồn.
5. **Chỉnh sửa:** ghép xong, trình chỉnh sửa tự mở ngay trong tab (như quy trình 1) với video đã ghép để chèn logo, cắt đoạn... Bản đã chỉnh sửa hiện ở mục Tải xuống.
6. **Kết quả:** tải video đã thay tiếng (mp4) và âm thanh đã tách (mp3), kèm tên và mô tả của video tiếng Việt để sao chép. Chỉ chạy trên máy cá nhân (cần ffmpeg).

### Quy trình 4: reup bài đăng (ảnh và chữ) lên Facebook

Khác ba quy trình trên (đều xử lý **video**), quy trình này reup **bài đăng cộng đồng** (tab "Bài đăng" của kênh YouTube: một hoặc nhiều ảnh kèm chữ) lên Facebook. Hiện chỉ có nguồn **một kênh YouTube** (ô Nguồn có TikTok và Bilibili ở dạng "sắp có") và đích là **một nơi đăng Facebook** đã lưu ở trang Lịch (Page hoặc tài khoản cá nhân, đã đăng nhập).

1. **Lấy bài đăng:** chọn kênh YouTube đã lưu (hoặc dán link kênh, kể cả link tab Bài đăng) và số bài mới nhất cần quét (1 đến 30, mặc định 5). yt-dlp chỉ lấy được video trong bài đăng nên AutoReup tự đọc trang `/posts` của kênh, không cần đăng nhập. Link trong chữ được lấy lại thành địa chỉ đầy đủ (YouTube chỉ hiện bản rút gọn).
2. **Chọn bài:** chỉ bài **có ảnh**. Bài chỉ có chữ, bài gắn video, bài thăm dò ý kiến và bài đã đăng lên đúng nơi đăng này bị bỏ qua, kèm lý do ở từng dòng.
3. **Dịch chữ** (tuỳ chọn, mặc định bật): cùng bộ dịch của các quy trình khác (ChatGPT, DeepSeek hoặc API key; chỉ dịch bằng AI). Bài đã là tiếng Việt hoặc không có chữ thì giữ nguyên, không tốn lượt dịch; dịch lỗi thì đăng bằng chữ gốc.
4. **Chỉnh sửa bằng AI** (tuỳ chọn, mặc định bật): DeepSeek (bật ở trang AI dịch) viết lại chữ gọn gàng bằng tiếng Việt tự nhiên, bỏ tên kênh nguồn và các lời kêu gọi sang nơi khác ("xem video", "đăng ký kênh", "bấm link"). Bước này hiện luôn đoạn chữ cuối cùng sẽ đăng để bạn xem. **Bài chỉ đăng chữ, không link, không nguồn:** mọi địa chỉ web và dòng «Nguồn:» luôn bị bỏ bằng mã, kể cả khi tắt AI hoặc AI lỗi; AutoReup không tự thêm dòng nguồn nào. Chưa bật DeepSeek hoặc AI lỗi thì bài vẫn đăng bằng chữ đã lọc link và nguồn, bước này báo lỗi để bạn biết AI không chạy.
5. **Tải ảnh:** bản lớn nhất, ảnh WebP của YouTube được đổi sang JPEG (Facebook có thể không nhận WebP). Lưu ở `data/bai_dang/`.
6. **Đăng:** mở trình soạn bài của Facebook trong cửa sổ trình duyệt của AutoReup, đặt ảnh, điền chữ rồi bấm Đăng CÔNG KHAI, mỗi lần một bài, bài cũ lên trước. Bài đã đăng được ghi nhớ theo từng nơi đăng nên chạy lại không đăng trùng.

- **Chạy thử:** tick "Chạy thử" thì mở Facebook, đặt ảnh, điền chữ rồi dừng ngay trước nút Đăng; ảnh chụp trình soạn lúc dừng xem ở `GET /api/bai-dang/chay-thu.png`. Đăng thật luôn hỏi xác nhận.
- **Bài "cần kiểm tra":** nếu lỗi xảy ra sau khi đã bấm Đăng thì bài có thể đã lên; AutoReup **không tự đăng lại**. Bấm "Bài đã lên Facebook" hoặc "Chưa lên, cho đăng lại" ngay trong dòng đó sau khi xem Facebook. Lỗi trước khi bấm Đăng thì lần chạy sau tự thử lại.
- Giới hạn hiện tại: chưa có lịch tự chạy (chỉ chạy tay), chưa đăng được bài chỉ có chữ, bài đăng nhiều ảnh và nơi đăng là tài khoản cá nhân chưa chạy thử trên Facebook thật, và bước AI chưa kiểm với DeepSeek thật (chỉ kiểm bằng trang chat giả).

## Xem chi tiết và phát video

Bấm một video trong tab Khám phá hoặc Kênh đã lưu sẽ mở khung chi tiết (ảnh, tiêu đề, kênh, lượt xem, link) thay vì chuyển sang phân tích ngay. Nút "Phân tích & tải" trong khung đó mới chuyển sang tab "Dán link" và phân tích. Nút ▶ phát video ngay trong khung bằng trình phát nhúng chính thức của YouTube, Bilibili và TikTok; video phát trực tiếp từ nền tảng, không đi qua server của bạn. Facebook và Douyin chưa có trình phát nhúng.

## Kênh đã lưu (theo dõi kênh)

Mỗi kênh trong danh sách có một dòng thống kê lấy từ dữ liệu cục bộ (không gọi nền tảng nên không tăng nguy cơ bị chặn): số video của kênh trong Kho (kèm số chưa xử lý và lỗi), đã quét tới video thứ mấy, lần lấy cuối, kênh có nằm trong Lịch không. Nút **Lấy mới** lưu 20 video mới nhất của kênh vào Kho ngay tại dòng (`GET /api/profiles/stats`, `POST /api/library/crawl`); nền tảng chưa lấy được danh sách (Douyin, Facebook) thì nút bị khoá và có chú thích.

Tab "Kênh đã lưu" lưu lại kênh/tác giả của các nền tảng để mở lại và xem video của họ. Mỗi video trong lưới có nút "Tải nhanh": lấy thông tin và tải thẳng file về máy (đặt tên theo tiêu đề) mà không phải sang tab "Tải video"; video YouTube chỉ có hình và tiếng tách riêng thì chuyển sang tab "Tải video" để chọn. Nút "Lưu vào kho" ghi file thật vào [Kho](#kho-lưu-file-video-trên-máy) (video đã có trong kho thì hiện "✓ Trong kho" và nút đổi thành "Xem trong kho"). Có thể dán link kênh vào ô lưu, hoặc bấm "☆" ở một video (Khám phá hoặc kết quả phân tích). **Tìm kênh từ link video:** dán link một video (YouTube, TikTok, Bilibili...) vào cùng ô đó rồi bấm "Lưu kênh": AutoReup lấy người đăng của video, hiện khung "Kênh đăng video" (tên, link kênh, tiêu đề video) với nút "Lưu kênh này" (hoặc "Mở kênh" nếu đã lưu). Chỉ khi bạn bấm lưu thì kênh mới được thêm; nền tảng không cho biết người đăng (một số video Douyin/Facebook) thì báo không xác định được kênh.

Dữ liệu lưu trong **SQLite cục bộ** (`data/autoreup.db`, nơi `profiles`; thư mục `data/` nằm trong `.gitignore`, đổi vị trí bằng `DATA_DIR`). Không ghi được thì lưu báo lỗi 503.

| Endpoint | Việc làm |
|---|---|
| `GET /api/profiles` | Danh sách profile |
| `POST /api/profiles` | Lưu kênh: `{ url, name?, avatar? }`; link phải là link kênh, không phải link video; trùng link thì trả lại profile cũ |
| `DELETE /api/profiles/{id}` | Xoá profile |
| `GET /api/profiles/{id}/videos?limit=&offset=&sort=&year=` | Video của kênh (`limit` mặc định 12, tối đa 24), cùng dạng với `/api/discover` kèm `published` (ngày đăng, epoch giây, nếu nền tảng cho biết). `sort`: `new` (mặc định), `popular` (nhiều lượt xem), `saved` (nhiều lượt lưu, chỉ Bilibili); `year`: chỉ lấy video đăng năm đó (0 = mọi năm). `offset` là **con trỏ** (0 hoặc `next_offset` của lần trước), không phải số video. Trả thêm `next_offset`, `has_more`, `total` (Bilibili), `server_sort` (false: nền tảng không xếp được cách đó, danh sách vẫn mới nhất trước), `can_year` (false: nền tảng không cho biết ngày đăng, `year` bị từ chối 400). Giao diện lấy 18 video mỗi lần, nút "Xem thêm" gọi tiếp bằng `next_offset` tới hết kênh |

Link kênh hợp lệ: YouTube `/@tên`, `/channel/ID`, `/c/tên`, `/user/tên`; TikTok `/@tên`; Douyin `/user/ID`; Bilibili `space.bilibili.com/ID`; Facebook trang cá nhân (không phải link video/reel).

Xem video của kênh chạy được với **YouTube**, **TikTok** và **Bilibili**. Avatar và tên kênh Bilibili lấy qua API thẻ người dùng (kênh lưu từ trước chưa có avatar được bổ sung tự động khi mở trang Kênh đã lưu). Ở trang Kênh đã lưu, **sắp xếp** (mới nhất / nhiều lượt xem / nhiều lượt lưu), **lọc theo năm** và "Xem thêm" chạy trên cả kênh, không giới hạn: Bilibili dùng API danh sách có ký wbi (kênh thử 525 video lấy đủ, 30 video mỗi trang, mỗi trang nhớ 30 phút; "nhiều lượt lưu" chính là tab 最多收藏 của Bilibili); YouTube xếp lượt xem bằng playlist "Phổ biến" của kênh nhưng không lọc được theo năm (danh sách của YouTube không có ngày đăng); TikTok chỉ có mới nhất (xếp theo lượt xem chỉ trong các video đã tải). Lọc theo năm phải quét qua các video, nên với năm xa có thể mất vài chục giây, giao diện hiện dần kết quả. **Lưu cả kênh (crawl) và Lịch vẫn chỉ lấy 30 video mới nhất của kênh Bilibili.** Mở liên tục có thể bị Bilibili tạm chặn (412). AutoReup đã giảm tối đa: danh sách kênh được nhớ 30 phút (và nhớ cả khi khởi động lại), các yêu cầu cách nhau, bị chặn thì tự thử một lần qua Edge/Chrome thật chạy ẩn (hồ sơ riêng ở `data/bilibili-browser/`, tắt bằng `BILIBILI_BROWSER=0`), và nếu vẫn bị chặn thì hiện lại danh sách đã lưu kèm ghi chú giờ lưu, rồi nghỉ 10 phút (gấp đôi nếu bị liên tiếp, tối đa 2 giờ). Video Bilibili (và YouTube chất lượng cao) chỉ có hình và tiếng tách riêng nên khi lưu vào Kho sẽ thành hai file `(hình).mp4` và `(tiếng).m4a`, không ghép; thẻ trong Kho có thêm nút tải tiếng. Douyin (không có extractor) và Facebook (không lấy được danh sách) vẫn lưu được nhưng nút "Xem video" báo lý do.

Mỗi profile gồm `id, platform, name, url, avatar, added_at` và hai trường dành sẵn cho luồng theo dõi video mới sau này: `last_checked_at` (lần kiểm tra gần nhất) và `seen_ids` (id video đã thấy). Hiện chưa có luồng tự kiểm tra, các trường này chưa được dùng.

## Tổng quan (trang chủ)

Trang đầu tiên khi mở AutoReup, gom những việc hay làm vào một chỗ:

- Nút **Chạy ngay** (cùng cơ chế với tab [Lịch](#lịch-một-nút-lấy-video-mới-tự-chạy-theo-giờ)) và trạng thái lần chạy gần nhất.
- Ô **dán link**: "Lấy thông tin" mở tab Tải video, "Lưu vào kho" lưu thẳng file vào Kho.
- 4 số liệu: số video và dung lượng kho, kênh đang bật trong lịch, lần tự chạy tiếp theo, số kênh đã lưu.
- Việc đang chạy (từng kênh của lần chạy, tác vụ lưu video lẻ), 5 lần chạy gần đây, video mới lưu (bấm để xem ngay trong Kho) và lối tắt tới mọi công cụ.

Giao diện mặc định **tối**; bấm nút mặt trăng/mặt trời ở thanh bên để đổi sang sáng (nhớ lựa chọn). Thanh bên có Tổng quan, nhóm Thu thập (Tải video, Khám phá, Kênh đã lưu), nhóm Xử lý (Quy trình, Chỉnh sửa), nhóm Lưu trữ (Kho, Lịch) và Cấu hình (AI dịch); mỗi trang sáng đúng mục của nó.

## Kho (lưu file video trên máy)

**Tải video từ máy lên** (trang Tải video, tab "Từ máy tính"): kéo thả hoặc chọn nhiều file (mp4, m4v, mov, mkv, webm, avi, flv, ts, wmv, tối đa 20 GB mỗi file). Các file gửi lần lượt, có tiến độ, huỷ và thử lại được; sang trang khác vẫn tải tiếp, nhưng đóng hay tải lại trình duyệt thì dừng. File không phải mp4 được đổi sang mp4. Video nằm ở Kho với nền tảng "Máy tính"; có thể chọn sẵn quy trình xử lý. Tải lại đúng file đã có thì không lưu thêm bản nữa.

**Gợi ý dọn video gốc** (tab "Dọn dẹp và file tạo ra"): liệt kê video gốc đã xử lý xong và có thành phẩm còn file (mặc định chỉ khi mọi thành phẩm đã đăng xong; tick ô "Gồm cả video đã có thành phẩm nhưng chưa đăng" để xem thêm), kèm dung lượng lấy lại được. "Dọn" xoá file video/tiếng gốc và bản tiếng đã đọc nhưng **giữ hồ sơ** trong chỉ mục (đánh dấu `archived`, dung lượng về 0) nên lần quét kênh hay lưu link sau vẫn thấy video "đã có" và không tải lại rồi xử lý trùng; thành phẩm không bị đụng tới. Mục đã dọn hiện "Đã dọn file gốc" và không chọn xử lý được nữa; muốn xử lý lại thì xoá mục rồi lưu lại từ link. Máy chủ kiểm lại từng mã còn là ứng viên lúc dọn (`GET/POST /api/library/cleanup`, `kho_video/services/don_kho.py`).

**Dọn dẹp** (trang Kho, tab "Dọn dẹp"): một nút "Dọn X" xoá những thứ đã chọn sẵn: file của video đã lên đủ nền tảng, phần còn lại của video đã loại bỏ, file gốc của video đã đăng. Bỏ tick thứ muốn giữ; link luôn được giữ. Video chưa đăng không nằm trong nút này, file của chúng ở phần "Nâng cao" đóng sẵn.

**File lạ, cần bạn xem** (cùng tab): file nằm trong thư mục Kho mà không video nào dùng, thường do lúc dọn file đang được chương trình khác mở. Có thể là thành phẩm chưa đăng nên AutoReup không tự xoá: xem tên rồi chọn từng file. Muốn kiểm nhanh cả ổ đĩa (file sót, file chờ xoá lại, tác vụ tạm dừng, thư mục tạm cũ, thùng rác chưa đổ được) thì chạy `.venv\Scripts\python.exe tools\kiem_rac.py`: chỉ đọc, không xoá gì.

**Thùng rác** (`data/thung-rac`): mỗi đợt dọn chuyển file vào đây rồi xoá sạch ngay khi hết đợt, nên bình thường thư mục này trống. File nào đang bị chương trình khác giữ thì nằm lại và được xoá ở lần sau (mỗi 10 phút). Đây không phải nơi khôi phục, đừng để file của bạn vào đó.

**Duyệt nhanh thành phẩm**: ở hộp xem video của Kho, thành phẩm của quy trình có nút **So sánh với video gốc** hiện thêm video gốc bên dưới, hai video cùng phát/tạm dừng/tua (mặc định tắt tiếng bản gốc; tick "Nghe tiếng gốc" để nghe bản gốc thay cho tiếng thành phẩm). Nút **Trước / Sau** (hoặc phím `[` và `]`) chuyển qua các video đang hiện trong danh sách mà không phải đóng mở hộp, ghi "3/12". Video gốc đã được dọn file thì không so sánh được.

Tab "Kho" là nơi lưu **file video thật** trên máy chạy AutoReup, khác với nút "Tải xuống" (trình duyệt tự lưu vào thư mục Tải xuống, AutoReup không biết file ở đâu). Có hai cách đưa video vào kho: nút "Lưu vào kho" trên mỗi video ở tab Kênh đã lưu, và nút "Lưu vào kho" ở kết quả của tab Tải video.

- **Nơi lưu:** thư mục `data/library/` (đổi bằng `LIBRARY_DIR`), xếp sẵn theo nền tảng và kênh để mở Finder là thấy: `data/library/<Nền tảng>/<Kênh>/<tiêu đề>.mp4`, ảnh xem trước cùng tên `.jpg`, (chỉ mục nằm trong SQLite, không còn file `index.json`). Tên thư mục/file giữ chữ có dấu, bỏ ký tự cấm và emoji; trùng tên thì thêm mã ngắn `[abc123]`. Bản cũ lưu theo mã trong `files/` được tự chuyển sang cấu trúc này khi mở kho. `data/` nằm trong `.gitignore`. Tắt tính năng bằng `LIBRARY=0`.
- **Chống tải trùng:** mỗi video có khoá theo nền tảng và mã video (các dạng link `youtu.be`, `watch?v=`, `shorts`, link TikTok có tham số... cho cùng khoá). Đã có file trong kho thì "Lưu vào kho" không tải lại mà chuyển tới kho; lưới video hiện "✓ Trong kho". Khoá kiểm tra ở server nên dùng chung mọi trình duyệt và biết file còn hay mất (mục bị mất file hiện cảnh báo, xoá rồi lưu lại).
- **Các mục của trang Kho:** đầu trang có 5 ô thống kê (video gốc, chưa xử lý, đã xử lý xong, thành phẩm, dung lượng; bấm ô để lọc), rồi 3 mục: **Video gốc** (tải từ nền tảng, kèm nhãn Chưa xử lý / Đang xử lý / Đã xử lý / Lỗi và bộ lọc theo trạng thái), **Thành phẩm** (kết quả cuối của quy trình theo lịch và video đã chia/nối, nhóm AutoReup) và **Dọn dẹp và file tạo ra** (mp3, phụ đề, video tạm, mô hình nhận dạng giọng nói, logo). Nút "＋ Thêm video bằng link" mở khung dán link. Mục đang xem được nhớ lại ở lần mở sau.
- **Xoá mô hình nhận dạng giọng nói:** mô hình (~488 MB) cần cho video không có phụ đề, nhận diện ngôn ngữ và quy trình theo lịch, nên dòng của nó được đánh dấu cảnh báo và bấm "Xoá mô hình" (hoặc "Xoá tất cả") sẽ hiện hộp thoại nêu rõ hậu quả và dung lượng phải tải lại, và **phải gõ đúng tên file mô hình** (ví dụ `ggml-small.bin`) thì nút Xoá mới bấm được.
- **Quản lý:** tab Kho liệt kê (ảnh, tiêu đề, nền tảng, dung lượng, ngày lưu), tìm theo tiêu đề/kênh, lọc theo nền tảng và kênh, nhóm theo nền tảng rồi kênh (thu gọn/mở rộng, có số video và dung lượng từng nhóm), bấm để xem ngay trong trình duyệt (tua được), "Tải về" máy, "Xoá" (xoá file thật). Tác vụ đang lưu hiện ở đầu danh sách kèm nút huỷ.
- **Sửa cả bản phụ đề ở tab Chỉnh sửa:** khi đã có phụ đề, mục Phụ đề hiện thanh công cụ: tìm và thay tất cả, dời mốc cả bản, chuẩn hoá, hoàn tác; dòng đang chọn có thêm "Tách" (tại con trỏ) và "Gộp với dòng sau". Cùng bộ công cụ với bước duyệt phụ đề ở Quy trình 1.
- **Duyệt phụ đề gốc:** tick "Dừng để duyệt và sửa phụ đề gốc trước khi dịch" ở form Quy trình 1. Quy trình nhận dạng giọng nói xong thì dừng lại, hiện từng dòng để bạn sửa: tìm và thay tất cả, sửa chữ và mốc thời gian từng dòng, tách/gộp/xoá dòng, dời mốc cả bản, chuẩn hoá, hoàn tác; bấm số thứ tự để xem đoạn đó ở video. Bấm "Tiếp tục" thì mới dịch và lồng tiếng bằng lời đã sửa. Rất nên bật với video bài hát hoặc nhiều tên riêng vì nhận dạng giọng hay sai. Khi chạy hàng đợi nhiều video, mỗi video dừng chờ duyệt một lần.
- **Nhạc nền và tiếng gốc:** ở "Tuỳ chọn khác" của quy trình 1: chọn một file nhạc (lặp lại cho đủ độ dài, mờ dần ở cuối), chỉnh âm lượng nhạc, và giữ tiếng gốc nhỏ phía sau giọng đọc (có thể tự hạ xuống khi có giọng). Trộn vào từng bản tiếng lồng nên cả file mp3 và video xuất ra đều có nhạc. Tiếng gốc có cả lời nói của video, chỉ nên để nhỏ (10 đến 20%). Mặc định bật 20% và tự hạ khi có giọng đọc; kéo về 0% để tắt. File nhạc phải chọn lại sau 6 giờ.
- **Thể loại dịch:** chọn ở form Quy trình 1 hoặc bánh răng → "Cách dịch": Review phim, Động vật/thực vật, Thể thao, Vlog, Khoa học/công nghệ, Review sản phẩm, Bán hàng, Hài, Giáo dục. Kèm một ô ghi chú riêng cho kênh (ví dụ cách xưng hô, tên nhân vật giữ nguyên). Áp dụng khi dịch tên, mô tả và lời thoại bằng AI.
- **Tự dò vị trí phụ đề cứng và che đúng chỗ, đúng lúc:** video gốc có phụ đề in trên hình thường nhảy lên xuống. Với "Chữ nằm ở: Tự dò vị trí" (mặc định) máy tìm chữ trắng/vàng viền đen ở từng khung hình (`phu_de/services/vi_tri_chu.py`, chạy tại máy, không tốn lượt hỏi AI), chỉ gửi DeepSeek những khung có phụ đề, cắt ảnh sát dòng chữ. Khi bật "Che phụ đề gốc" + "Tự dò vị trí phụ đề từng lúc" thì mỗi lúc che đúng chỗ chữ đang nằm (xoá bằng delogo hoặc hộp đen), và từ 30/11/2026 chỉ che hộp vừa câu phụ đề đang hiện (máy đo cả bề ngang dòng chữ, mép hộp mờ dần), không che hết chiều ngang khung; tắt tự dò thì che một dải cố định canh tay (thanh kéo và dải đỏ xem trước trên video). Phụ đề có nhiều kiểu chữ trong cùng một video (ví dụ lời hai người hai màu: chữ trắng viền đen và chữ trắng viền hồng) thì máy tự học các cặp màu chữ/viền của chính video đó nên dò và che được cả câu khác màu (30/11/2026). Kiểu chữ lạ (không có viền) thì tự quay về dải cố định. Kết quả dò lưu cạnh video (`<tiêu đề>.chu.json`) nên chạy lại không quét lại; quét video 13 phút mất khoảng 46 giây.
- **Cắt đoạn kết của Bilibili:** mọi video Bilibili có thẻ kênh nền đen dài 1 đến 1,5 giây ở cuối; "Cắt đoạn kết của Bilibili" (mặc định bật, cần xuất video) tự dò điểm cắt (`dung_video/services/doan_ket.py`), bỏ luôn lời dịch của thẻ kênh và dừng video, tiếng ở đó. Đã dò đúng ở 18/18 video Bilibili trong Kho.
- **Mỗi người nói một giọng:** ô "Mỗi người nói một giọng (nam/nữ theo từng dòng)" (mặc định bật, cần tự nhận dạng giọng): nghe cao độ giọng ở từng dòng lời thoại rồi đọc dòng đó bằng giọng đúng giới; cùng giới thì cùng một giọng. Video chỉ nam hoặc chỉ nữ thì dùng một giọng cho cả video. Không phân biệt già hay trẻ (cao độ không đủ tin).
- **Kiểu phụ đề cứng:** nút bánh răng → "Kiểu phụ đề cứng": font, cỡ chữ, màu chữ, màu và độ dày viền, nền hộp (màu, độ đậm), vị trí trên/giữa/dưới và khoảng cách mép, có khung xem trước. Áp dụng khi in phụ đề lên hình ở trình chỉnh sửa và quy trình lồng tiếng. AutoReup tự vẽ phụ đề bằng Pillow nên **không cần ffmpeg có libass**; chữ Ả Rập và Hindi có thể không nối nét.
- **Chọn từng video của kênh:** ở lưới video của kênh (tab Kênh đã lưu) mỗi thẻ có ô tick ở góc ảnh; bấm "Chọn tất cả" / "Bỏ chọn" hoặc tick từng video rồi "Lưu đã chọn vào kho". Video đã có trong kho thì khoá ô tick. Các video được lưu lần lượt, video nào xong thì thẻ hiện "✓ Trong kho" ngay; lựa chọn được giữ khi bấm "Xem thêm" hoặc đổi cách sắp xếp.
- **Chữ watermark:** tab Chỉnh sửa → mục "Chữ watermark": nhập dòng chữ (ví dụ tên kênh), chọn font, màu chữ, màu viền, đậm/thường, kích thước và độ đậm; kéo chữ trên khung xem trước để đặt vị trí. Dùng được cùng lúc với logo ảnh, phụ đề cứng và che chữ gốc. Chữ được vẽ bằng Pillow nên không cần ffmpeg có `drawtext`; lựa chọn được nhớ cho lần sau. Chỉ áp dụng khi xuất mp4.
- **Che theo vật thể và tái tạo (inpaint):** tab Chỉnh sửa → "Xoá chữ & logo gốc" (bấm "Hiện tuỳ chọn nâng cao" nếu đang ở chế độ gọn) → "Vật thể (theo dõi)": tua tới lúc vật thể hiện rõ, kéo khung cho khít, bấm "Theo dõi vật thể từ đây". Máy bám theo vật thể từ lúc đang xem về sau và dừng (nói rõ lý do) khi mất vật thể, vật thể ra khỏi khung hình hoặc video đổi cảnh; phần sau đó chưa được che, khoanh lại ở khung hình đó rồi theo dõi tiếp (tối đa 6 vùng). Kiểm tra bằng các nút "đầu / 25% / 50% / 75% / cuối" hoặc tua video: khung trên xem trước đi theo vật thể đúng như khi xuất; chỗ lệch thì "Bỏ theo dõi" và khoanh lại. Cách che: Xoá chữ (lấp từ viền quanh vùng, như delogo), Che đen, Tái tạo (dựng lại vùng từ nền quanh nó, hợp với vùng nhỏ trên nền đơn giản, xuất chậm hơn vì xử lý từng khung hình). Chỉ che bằng khung chữ nhật (nới 6% mỗi cạnh), không tách đúng đường viền vật thể. **Dùng cho quy trình:** với video mở từ Kho, bấm "Lưu vùng theo vật thể cho video này" để lưu các vùng đã theo dõi làm thông số riêng của video (thẻ video ở Kho hiện nhãn "Che N vùng theo vật thể"; mở lại video ở tab Chỉnh sửa thì vùng tự nạp lại; "Xoá vùng đã lưu" để bỏ). Khi quy trình (Chạy thủ công hoặc theo lịch) chạy đúng video đó với "Chỉnh sửa tự động" đang BẬT, các vùng này được che thêm cùng các vùng cố định của quy trình (video đứng trước, tối đa 6 vùng cả hai loại); không bật chỉnh sửa tự động thì không áp dụng. Cách cài mô hình: [cai-dat.md](cai-dat.md#theo-dõi-vật-thể-tab-chỉnh-sửa-tuỳ-chọn).
- **Chia và nối video:** chọn video trong Kho rồi bấm **Nối video** (từ 2 clip, nối theo thứ tự bạn tick, tối đa 20; các clip khác kích thước hoặc không có tiếng đều nối được, khung hình theo clip đầu) hoặc **Chia thành N phần** (2 đến 20, chia đều theo thời lượng, áp cho từng video đã chọn). Kết quả là video mới nằm ngay trong Kho ở nhóm **AutoReup / Đã xử lý**, có thể đưa tiếp vào hàng đợi lồng tiếng. Video chỉ có hình và tiếng tách riêng cũng chia/nối được, tiếng được ghép lại.
- **Chọn nhiều video để xử lý:** mỗi thẻ trong Kho có ô tick (cạnh "Chọn tất cả" / "Bỏ chọn" theo bộ lọc đang chọn); "Xử lý các video đã chọn" (tối đa 50) chuyển sang tab Quy trình, các video đó được tick sẵn trong danh sách "Video trong Kho" ở đầu quy trình 1. Bấm "Chạy hàng đợi" (tab Quy trình không còn ô dán link: nguồn duy nhất là video trong Kho, muốn thêm video thì thêm vào Kho): các video được dịch và lồng tiếng **lần lượt**, dùng chung ngôn ngữ, giọng và tuỳ chọn xuất đang chọn ở form (như "Apply to ALL"). Mỗi video là một tác vụ riêng trong Lịch sử quy trình (nút "Xem kết quả" cạnh từng mục). Video lỗi (ví dụ không có phụ đề và chưa cài nhận dạng giọng nói) không chặn các video sau; huỷ hoặc tạm dừng thì dừng cả hàng đợi. Mục lưu tách riêng hình/tiếng được đọc thẳng từ Kho, không phải tải lại từ nền tảng.
- **Dấu quy trình (đã xử lý hay chưa):** đầu quy trình 1 liệt kê **mọi video của Kho** (ảnh, tiêu đề, kênh, thời lượng) kèm dấu: *Chưa xử lý*, *Đang chạy*, *Tạm dừng*, *Đã xong* hoặc *Lỗi* (có lý do). Lọc theo dấu (kèm số lượng), tìm theo tiêu đề/kênh, tick từng video hoặc "Chọn tất cả đang hiện" (theo bộ lọc) rồi "Chạy hàng đợi"; video đang chạy không tick được. Mỗi dòng có "Xem kết quả"/"Mở"/"Theo dõi" (mở tác vụ trong Lịch sử) và "Đặt lại" (đưa về *Chưa xử lý*, không xoá kết quả đã tạo). Dấu do server ghi vào chỉ mục Kho (trường `flow` của mục, chỉ mục Kho trong SQLite) khi tác vụ lồng tiếng có nguồn là mục Kho bắt đầu, tạm dừng, xong hoặc lỗi; huỷ thì quay về *Chưa xử lý*. Nhờ đó dấu còn nguyên sau khi tác vụ hết hạn (tác vụ giữ 7 ngày) và đúng với mọi trình duyệt/lần mở trang. Đây là nền cho việc chạy tự động sau này: bước tự động chỉ việc lấy các mục chưa có dấu.
- **Dán nhiều link:** ở đầu trang Kho, mục "Thêm video bằng link": dán mỗi dòng một link (tối đa 50, lẫn nhiều nền tảng), bấm "Lưu vào kho". Mỗi link báo ngay kết quả (đang lưu / đã có trong kho / lỗi), link lỗi được giữ lại trong ô để sửa. Các video được lưu lần lượt, tiến độ hiện ở danh sách bên dưới (có nút huỷ).
- **Lưu cả kênh (crawl):** mở một kênh ở tab Kênh đã lưu, chọn số video (20/50/100/200 video mới nhất) rồi bấm "Lưu kênh vào kho". Server lấy danh sách video của kênh rồi lưu **lần lượt từng video** (nghỉ ~1,5 giây giữa hai video để nền tảng không chặn), bỏ qua video đã có trong kho. Chạy nền: chuyển tab hay tải lại trang vẫn tiếp tục, tiến độ hiện ở tab Kênh đã lưu và tab Kho (có nút huỷ); video nào đã lưu xong thì có trong kho ngay. **Lấy thêm:** kênh nhớ đã quét đến video thứ mấy (`crawled_to`, lưu cùng kênh trong SQLite (nơi `profiles`)); nút "Lấy thêm N video cũ hơn (từ video X)" lấy tiếp các video cũ hơn, bấm lặp lại để lấy hết kênh (mỗi lần tối đa 200). Khi danh sách hết thì hiện "Đã quét hết video của kênh"; muốn lấy video mới đăng thì bấm lại "Lưu kênh vào kho" (quét từ đầu, bỏ qua video đã có). Mỗi kênh chỉ chạy một lần cùng lúc. Dừng tự động sau 5 video lỗi liên tiếp (thường do nền tảng chặn, hoặc YouTube không có file gộp sẵn). Chạy với kênh đã lưu của YouTube, TikTok và Bilibili (Bilibili chỉ lấy được 30 video mới nhất, khác với danh sách ở trang Kênh đã lưu).
- **Giới hạn:** video chỉ có hình và tiếng tách riêng (Bilibili, YouTube chất lượng cao) được lưu thành hai file `(hình).mp4` và `(tiếng).m4a`, không ghép; chỉ video không có luồng tải trực tiếp nào mới không lưu được. Mục "File AutoReup đã tạo" cùng trang (xoá file lồng tiếng, chỉnh sửa, tải lên, mô hình, logo) **không** đụng tới kho video.

| Endpoint | Việc làm |
|---|---|
| `GET /api/library` | Danh sách mục, tác vụ đang lưu, dung lượng, thư mục |
| `POST /api/library` | `{ url }`: lưu một link; trả `{status: "exists", item}` hoặc `{status: "started", job_id}` |
| `POST /api/library/batch` | `{ urls }` (1..50 link trang video): lưu lần lượt từng link (nghỉ giữa các video); trả `{results: [{url, status: "exists"/"started"/"error", job_id?, item_id?, title?, error?}]}`. Link trùng trong lô được gộp, link đã có hoặc đang lưu thì không tải lại, link lỗi không chặn các link còn lại |
| `GET /api/library/jobs/{id}` | Tiến độ (`analyzing`/`downloading`/`done`/`error`), `DELETE` để huỷ |
| `POST /api/library/crawl` | `{ profile_id, limit, offset }` (`limit` 1..200, `offset` mặc định 0): lưu `limit` video của kênh đã lưu bắt đầu từ video thứ `offset`+1 ("Lấy thêm" dùng `offset` = `crawled_to`); trả trạng thái crawl, đang chạy thì trả lại lần chạy đó |
| `GET /api/library/crawls`, `GET`/`DELETE /api/library/crawls/{id}` | Danh sách / tiến độ (`listing`, `running`, `done`, `cancelled`, `error`; `total`, `done`, `saved`, `skipped`, `failed`, `errors`) / huỷ |
| `POST /api/library/check` | `{ urls }` → `{found: {link: mã}}` cho các link đã có trong kho |
| `GET /api/library/{id}/file` | Phát hoặc tải file (hỗ trợ `Range`; `?download=1&name=` để ép tải) |
| `GET /api/library/{id}/thumb` | Ảnh xem trước; `?lang=vi` là bản ảnh bìa tiếng Việt do AI làm (`<ảnh>.vi.jpg`) |
| `POST /api/library/{id}/thumb/new` | `{ kieu?: "nhan_vat", tieu_de? }`: AI (Gemini, dự phòng Meta AI) làm mới ảnh bìa gốc cho khác ảnh gốc và viết lại chữ, lưu `<ảnh>.vi.jpg` (thay bản đang có). Trả `{ giay, khac, nguon, nen, note, kiem, kiem_mo_ta }`; `kiem` = kết quả Claude kiểm ảnh (`{trang_thai: dat \| chua_dat \| bo_qua, loi, ly_do}`, `null` khi tắt): bấm tay thì ảnh chưa đạt (cả sau khi AI vẽ lại một lần) vẫn được giữ và nêu lỗi trong `note`. `422` khi không tạo được. (`POST …/thumb/localize`, thay chữ Trung bằng OCR tại máy, đã gỡ 09/12/2026: ảnh bìa luôn do AI làm.) |
| `POST /api/library/{id}/thumb/check` | Lấy ảnh bìa mà Gemini đã tạo nhưng lượt trước chưa lấy được (treo, hết giờ chờ, mới trả "Creating your image"): mở lại đúng cuộc trò chuyện đã nhớ, có ảnh thì lưu `<ảnh>.vi.jpg`. Trả `{ found: true, has_thumb_vi }` hoặc `{ found: false, note }`; `502` khi không có lượt nào đang chờ, chưa đăng nhập hoặc không điều khiển được trình duyệt. `GET /api/library/{id}` có thêm `thumb_pending` (còn lượt chờ kết quả) |
| `DELETE /api/library/{id}/thumb/vi` | Xoá bản ảnh bìa tiếng Việt (ảnh gốc giữ nguyên) |
| `DELETE /api/library/{id}` | Xoá mục và file |

**Ảnh bìa tiếng Việt** (nút "Ảnh bìa Việt" trên thẻ video ở Kho): ảnh bìa luôn do AI làm. "Tạo ảnh bìa mới bằng AI" nhờ Gemini (dự phòng Meta AI) làm mới ảnh bìa gốc cho khác ảnh gốc và viết lại chữ bằng tiếng Việt (khoảng 20 đến 60 giây); "Ghép nhân vật từ video + AI" cắt nhân vật từ video rồi để AI hài hoà và vẽ chữ. Bật **Claude kiểm ảnh bìa** (AI & hệ thống › Thứ tự dịch, cần Claude Code CLI đang bật) thì Claude xem ảnh vừa tạo: còn chữ Trung, sai dấu tiếng Việt, chữ bị cắt, logo... thì AI vẽ lại một lần theo lời Claude dặn; vẫn chưa đạt thì hộp thoại giữ ảnh và ghi lỗi Claude thấy để bạn tự quyết. Claude lỗi hay hết hạn mức thì ảnh đi tiếp không kiểm. Hộp thoại cho xem ảnh gốc cạnh bản tiếng Việt, tải về hoặc xoá. (Nút "Thay chữ Trung bằng tiếng Việt" đọc chữ bằng OCR và vẽ lại tại máy đã gỡ 09/12/2026.)

**Tự động trong quy trình theo lịch:** khung sửa quy trình, mục *Thành phẩm* có công tắc "Ảnh bìa tiếng Việt bằng AI" (`options.thumb_vi`, cần lưu thành phẩm vào Kho). Sau khi lưu thành phẩm, quy trình nhờ AI tạo ảnh bìa tiếng Việt cho video nguồn (có rồi thì dùng lại) và chép sang thành phẩm; Claude kiểm nếu đã bật (bước con "Claude kiểm ảnh bìa" ở trang Kết quả video). Lỗi (chưa có AI tạo ảnh, AI lỗi, Claude vẫn thấy chưa đạt sau khi vẽ lại) không làm hỏng việc xử lý video, nhưng công đoạn ảnh bìa ghi lỗi nên thành phẩm chưa vào hàng chờ đăng cho tới khi quy trình tự bù được ảnh. **Gửi kèm sang Studio:** khi gửi thành phẩm, AutoReup gọi thêm `POST /api/clipnest/anh_bia` (ảnh của thành phẩm trước, rồi của video nguồn, tối đa 2MB). Studio lưu cạnh video (`.bia`) và YouTube tự đặt làm ảnh bìa khi đăng; Facebook Reels chưa dùng ảnh này. Studio bản cũ chưa có cổng này sẽ trả 404, AutoReup chỉ ghi chú "chưa gửi được ảnh bìa".

## Lịch (một nút lấy video mới, tự chạy theo giờ)

Tab "Lịch" gom các bước làm tay thành **một nút**: bấm "Chạy ngay" thì AutoReup đi qua các kênh đã bật, lấy video mới nhất của từng kênh và lưu vào [Kho](#kho-lưu-file-video-trên-máy), bỏ qua video đã có (nên chạy lại rất nhanh).

- **Kênh trong lịch:** là các kênh YouTube/TikTok đã lưu ở tab Kênh đã lưu. Mỗi kênh có công tắc bật/tắt và số video mới nhất cần kiểm tra mỗi lần (10/20/30/50). Kênh YouTube mặc định tắt vì thường không có file gộp sẵn hình và tiếng.
- **Tiến độ:** lần lượt từng kênh, hiện ngay số video đã lưu / bỏ qua / lỗi và video đang xử lý; có nút Huỷ. Chuyển tab hay tải lại trang không làm dừng.
- **Tự động chạy:** bật "Tự chạy theo lịch" rồi chọn cứ sau 1–48 giờ, hoặc hằng ngày vào giờ cố định (giờ của máy chạy AutoReup). Chạy bằng luồng nền của server nên chỉ hoạt động khi AutoReup đang mở; tắt máy rồi mở lại thì lịch tính tiếp từ lúc đó. Lần tự chạy bị bỏ qua nếu một lần chạy khác đang diễn ra.
- **Lịch sử:** 30 lần chạy gần nhất (thủ công hay tự động, số kênh, kết quả).
- Cấu hình lưu ở `data/schedule.json` (đổi bằng `SCHEDULE_FILE`, không commit). Tắt Kho (`LIBRARY=0`) thì lịch cũng tắt.

| Endpoint | Việc làm |
|---|---|
| `GET /api/schedule` | Kênh trong lịch, cấu hình tự chạy (`auto`), lần chạy hiện tại (`current`), lịch sử |
| `PUT /api/schedule` | Cập nhật một phần: `{auto: {enabled, mode, every_hours, at}, channels: {<id kênh>: {enabled, limit}}}` |
| `POST /api/schedule/run` | Chạy ngay (đang chạy thì trả lại lần đó) |
| `DELETE /api/schedule/run` | Huỷ lần chạy hiện tại |

## Quy trình theo lịch (nhiều quy trình, mỗi cái một lịch)

Tab **Lịch** là một **bảng các quy trình**, mỗi dòng là một quy trình trọn vẹn tự chạy theo lịch riêng (bấm dòng để xem các bước và chỉnh sửa; "＋ Tạo quy trình" để thêm):

1. **Lấy video:** các kênh đã lưu (tab Kênh đã lưu) được lấy N video mới nhất về Kho, bỏ qua video đã có.
2. **Chọn video:** video đã có file trong Kho và chưa xử lý thành công, khớp nguồn của quy trình.
3. **Dịch và lồng tiếng:** lấy lời (phụ đề YouTube, lời đã nhận dạng lần trước, hoặc nhận dạng giọng nói một lượt, ngôn ngữ được nhận ra từ chính lượt đó), dịch tên và mô tả, dịch lời, đọc giọng. Lời gốc nhận dạng xong được lưu cạnh video (`<tiêu đề>.cues.json`) nên video lỗi chạy lại, hoặc dựng lại với tuỳ chọn khác, không phải nhận dạng lại; nút "đặt lại" của mục trong Kho xoá bản lưu này. Dòng đọc lỗi được đọc lại một lượt; quá 10% số dòng vẫn lỗi thì tác vụ lỗi (video thiếu tiếng không bị báo "xong").
4. **Dựng video:** che phụ đề cứng gốc (nếu có), in phụ đề mới, gắn các luồng tiếng; mỗi bản tiếng được chuẩn hoá độ to về -16 LUFS. Trước khi báo xong có bước **kiểm tra thành phẩm**: thiếu hình/tiếng, câm hoặc lệch thời lượng nhiều thì tác vụ lỗi (không lưu và không gửi sang Studio), lệch nhẹ chỉ ghi chú.
5. **Chỉnh sửa tự động:** đổi khung hình xuất (dọc 9:16 cho Facebook Reels / YouTube Shorts, ngang 16:9, vuông 1:1; khác tỉ lệ nguồn thì giữ đủ hình trên nền mờ, cắt giữa hoặc viền đen), cắt đầu/cuối, chèn logo đã lưu, chữ watermark, che vùng cố định.
6. **Lưu thành phẩm:** bản cuối cùng được lưu vào Kho, nhóm AutoReup / "Thành phẩm: <tên quy trình>", kèm ảnh xem trước (không bị quy trình nào lấy xử lý lại).

**Câu hỏi đầu tiên của mỗi quy trình là "Cách xử lý"** (mục đầu khung Chỉnh sửa): *Dịch, lồng tiếng và dựng lại video* (6 bước trên) hoặc *Giữ video gốc, không render lại*. Chế độ giữ video gốc chỉ có: lấy video → chọn video → (tuỳ chọn) chỉnh sửa tự động → lưu thành phẩm; không dịch, không lồng tiếng, không cần giọng đọc, coi như chỉ tải video gốc về và lưu vào Kho (video lưu tách riêng hình/tiếng được ghép lại bằng `-c copy`, không mã hoá lại). Chọn chế độ này thì các mục giọng đọc, video gốc, xuất video, .srt, dịch, tiếng gốc được ẩn.

Mục "Chỉ lấy video về Kho (không xử lý)" ở cuối trang là chức năng lấy video cũ của tab Lịch (kênh, lịch, lịch sử lấy video) cho khi chỉ cần tải về mà chưa lồng tiếng.

Mỗi quy trình gồm ba phần độc lập:

- **Tuỳ chọn xử lý:** đặt ngay trong khung **Chỉnh sửa** của dòng, chia mục gập: thông tin chung, lấy video từ kênh, giọng đọc, video gốc (ngôn ngữ nói, phụ đề cứng có sẵn), video xuất ra, chỉnh sửa tự động, thành phẩm, phụ đề .srt, dịch, tiếng gốc, nguồn và lịch. Công tắc bật thì mới hỏi tiếp chi tiết. Cũng có thể ở tab **Quy trình** chọn tuỳ chọn như khi chạy tay rồi bấm **Lưu tuỳ chọn** (không đụng tới các phần chỉnh sửa tự động, thành phẩm đã đặt). Không có nhạc nền và bước duyệt phụ đề.
- **Video gốc đã có phụ đề:** ở khung tuỳ chọn (tab Quy trình, và mục "Video gốc" khi Sửa quy trình theo lịch) có "Ngôn ngữ nói của video gốc" (mặc định tự nhận diện; chọn thì bỏ bước nghe để đoán) và công tắc "Video gốc đã có phụ đề in trên hình". Bật công tắc thì hỏi tiếp: phụ đề trên hình là tiếng gì, có **che phụ đề gốc** không (hộp đen hoặc xoá bằng delogo, dải phía dưới/giữa/trên, chiều cao chọn được; chỉ dùng khi xuất video) và có **in phụ đề tiếng Việt mới lên chỗ đã che** không (chính là "Phụ đề cứng"). Server che dải đó rồi mới in phụ đề mới lên trên; dải ngang cố định, không tự dò vị trí chữ, và chưa đọc chữ trên hình để lấy lời (lời vẫn lấy từ âm thanh).
- **Nguồn video:** ở tab **Lịch**, dòng quy trình → Chỉnh sửa → "Nguồn video và lịch" (và "Lấy video từ kênh" cho các kênh tự lấy về mỗi lần chạy, video của những kênh này luôn được tính vào nguồn): tick cả nền tảng ("Tất cả TikTok") hoặc từng kênh trong Kho; không tick gì là cả Kho. Mỗi lần chạy chỉ lấy video **đã có file trong Kho và chưa xử lý thành công**: chưa chạy bao giờ, hoặc đã lỗi mà chưa thử quá 3 lần (xem "Dấu quy trình" ở mục Kho). Video đang chạy, tạm dừng hoặc đã xong thì không lấy, nên một video không bị xử lý hai lần kể cả khi hai quy trình cùng nguồn. Lấy tối đa N video mỗi lần (1–50), **cũ nhất trước**.
- **Lịch:** bật "Tự chạy" rồi chọn kiểu: *hằng ngày vào giờ* (mặc định), *cứ sau N giờ*, hoặc *sau khi "Chỉ lấy video về Kho" chạy xong* (chỉ dành cho ai vẫn dùng mục lấy video riêng; quy trình có bước lấy video từ kênh của chính nó thì không cần). Nút **Chạy ngay** chạy tay một lần, **Huỷ** dừng cả video đang lồng dở (video đó quay về chưa xử lý); **Xoá quy trình** nằm cuối khung Chỉnh sửa. Quy trình kiểu "sau khi lấy video xong" mà bước 1 không tự chạy thì thẻ có cảnh báo.

Mỗi lần chạy làm lần lượt từng video giống quy trình 1: nhận diện ngôn ngữ (nghe 30 giây đầu; YouTube ưu tiên phụ đề có sẵn) → dịch tên và mô tả → lồng tiếng các ngôn ngữ đã chọn. Kết quả nằm trong **Lịch sử quy trình** ở tab Quy trình như mọi tác vụ khác; video trong danh sách "Video trong Kho" ghi "Quy trình theo lịch: <tên>". **Mỗi lúc chỉ một quy trình chạy** (máy cá nhân, ffmpeg và nhận dạng giọng nặng); quy trình đến hạn lúc máy bận thì chờ tới lượt.

- Video lỗi (không có phụ đề và chưa cài nhận dạng giọng nói, dịch/giọng đọc lỗi...) được ghi dấu *Lỗi* kèm số lần đã thử và **tự thử lại ở các lần chạy sau, tối đa 3 lần**; quá số đó thì dừng để bạn xem (vào danh sách "Video trong Kho" ở tab Quy trình, lọc "Lỗi", bấm "Đặt lại" để cho thử lại từ đầu).
- **Thẻ quy trình ở tab Lịch** cho biết rõ nó sẽ lấy gì: tuỳ chọn xử lý, từng nguồn kèm số video trong Kho và số còn chờ, số chờ xử lý (chưa chạy / lỗi sẽ thử lại), đã xong, đang xử lý, lỗi quá số lần thử, danh sách video sẽ xử lý ở lần chạy tới và các kênh trong Kho khớp nguồn. **Sửa** mở khung chia thành các mục gập, mỗi mục có dòng tóm tắt trạng thái hiện tại, và các lựa chọn phụ chỉ hiện khi bật công tắc tương ứng (ví dụ bật "Dựng lại video" thì hỏi tiếp "In phụ đề lên hình?", bật tiếp thì mới hiện kiểu phụ đề). Sửa được **mọi** thông tin ngay tại đó: tên, ngôn ngữ, giọng nam/nữ, giọng riêng từng ngôn ngữ (danh sách giọng edge-tts), tốc độ, xuất video/phụ đề cứng/.srt/tên .srt kiểu Facebook, kiểu phụ đề cứng (font, cỡ, màu chữ/viền/nền, vị trí), thể loại và ghi chú dịch, tiếng lồng mặc định khi video gốc là tiếng Việt, tiếng gốc nhỏ phía sau và tự hạ, nguồn, số video mỗi lần và lịch. Chỉ nhạc nền và duyệt phụ đề là không dùng được.
- Chỉ chạy khi server đang mở: bật máy rồi mở lại thì quy trình quá hạn chạy một lần rồi tính lại từ lúc đó.
- **Thứ tự xử lý video (28/11/2026):** khối **Hàng chờ xử lý** khi mở dòng quy trình (Việc lịch › Xử lý video, trước 29/11/2026 là trang Cấu hình quy trình) liệt kê mọi video chờ (tối đa 50, kèm ảnh bìa) theo đúng thứ tự sẽ chạy; video "làm nốt" (chỉ lưu thành phẩm / cắt bản phụ) đứng trên và luôn làm trước. Kéo thả hoặc dùng ⤒ ↑ ↓ để đổi thứ tự (`PUT /api/workflows/{id}/thu-tu {ids}`, lưu ở `thu_tu` của quy trình, không đổi chữ ký công đoạn): mọi lần chạy (lịch, Chạy ngay, việc lịch tầng Xử lý) lấy video theo thứ tự đó; video về sau lần xếp đứng sau theo thứ tự mặc định (video làm lại trước, rồi cũ nhất trước; các phần của một video nhiều phần đứng liền nhau, làm hết video này mới sang video khác). **Về thứ tự mặc định** bỏ thứ tự đã xếp.
- **Hàng đợi:** máy chạy một quy trình một lúc. Bấm **Chạy ngay** (hay *Chạy video này*, *Chọn từ Kho…*, nút Chạy ở trang Điều phối) khi máy đang chạy quy trình khác thì quy trình được **thêm vào hàng đợi** (dòng ghi *Trong hàng đợi (thứ N)*) và tự chạy khi quy trình trước xong, lần lượt theo thứ tự bấm, trước các quy trình đến hạn theo lịch. Nút **Bỏ chờ** bỏ nó khỏi hàng. Hàng đợi lưu ở `data/hang_cho_quy_trinh.json` nên không mất khi khởi động lại server; lần chờ tới lượt mà không chạy được (quy trình đã xoá, video đã chọn đã xử lý xong) thì bị bỏ, lý do ghi ở lịch sử chạy. Việc đăng thành phẩm vốn đã xếp hàng (đăng lần lượt từng video), nút Chạy của các việc lịch ở trang Điều phối cũng xếp hàng khi tầng đang bận.
- **Khung giờ chạy** (tuỳ chọn, mục "Nguồn video và lịch" khi sửa quy trình): bật "Chỉ tự chạy trong khung giờ" rồi chọn từ giờ nào đến giờ nào trong ngày (có thể qua nửa đêm, ví dụ 22:00 đến 06:00) để máy rảnh lúc bạn làm việc. Quy trình đến hạn ngoài khung thì chờ khung mở (thẻ ghi "đang ngoài khung giờ", lần tới được dời tới lúc mở). Hết khung giờ giữa lúc đang chạy thì không nhận video mới (video đang dở vẫn chạy xong), phần còn lại chờ lần tới và lần chạy ghi chú lý do. Chỉ áp cho lần tự chạy theo lịch (kể cả "Sau khi lấy video"); "Chạy ngay" luôn chạy.
- Cấu hình lưu ở `data/quy_trinh.json` (đổi bằng `WORKFLOWS_FILE`, không commit); không cần cơ sở dữ liệu ngoài.

## Dịch sang tiếng Việt

Giao diện có nút dịch tiêu đề video (tab Khám phá có ô "Dịch tiêu đề sang tiếng Việt", kết quả phân tích có nút "Dịch sang tiếng Việt"). Tab Khám phá có ô "Dịch từ khoá tìm kiếm" (Tự động, Không dịch, Anh, Trung, Nhật, Hàn); mặc định ở khu vực Trung Quốc chủ đề tiếng Việt được tự dịch sang tiếng Trung, tên riêng hoặc tiếng Anh giữ nguyên. Dịch bằng AI đang bật ở trang AI dịch (chưa bật AI nào thì từ khoá giữ nguyên).

`POST /api/translate` nhận `{ "texts": [...], "target": "vi" | "zh-CN" | "en" | "ja" | "ko" }` (tối đa 30 đoạn, mỗi đoạn tối đa 300 ký tự) và trả `{ "translations": [{ "text", "src" }] }`.

Chỉ dịch bằng AI (đã gỡ Google Translate 16/11/2026). Ngoài ChatGPT / DeepSeek qua trang web chat, có thể cấu hình một nhà cung cấp AI tương thích giao thức chat completions kiểu OpenAI, **ngay trên giao diện**: trang **AI dịch** (thanh bên, mục Cấu hình). Chọn Google AI Studio (Gemini) / OpenAI / Khác (địa chỉ sửa được), dán key rồi bấm *Lấy danh sách model*: AutoReup gọi `GET {địa chỉ}/models` bằng key đó, giữ lại model dùng để dịch (bỏ embedding, ảnh, giọng) và hiện thành ô chọn, không phải gõ tay tên model. Lưu được nhiều key; một key *Đang dùng* (bấm *Dùng key này* để đổi), mỗi key có *Dịch thử*, *Sửa* (tên, địa chỉ, key mới, model) và *Xoá*. Key lưu ở `data/dich.json` (quyền 600, không commit), server không bao giờ trả lại giá trị key cho trình duyệt. Model của nhà cung cấp đổi theo thời gian (ví dụ `gemini-2.5-flash` đã "không còn mở cho key mới"), nên luôn chọn từ danh sách tải về.

Hoặc cấu hình bằng biến môi trường (được ưu tiên hơn key lưu ở giao diện):

| Biến | Ý nghĩa |
|---|---|
| `TRANSLATE_API_KEY` | Khoá API của nhà cung cấp (bắt buộc để bật AI) |
| `TRANSLATE_MODEL` | Tên model (bắt buộc), ví dụ `gpt-4o-mini` |
| `TRANSLATE_API_BASE` | Địa chỉ API, mặc định `https://api.openai.com/v1` (đổi cho OpenRouter, Groq, DeepSeek, Ollama...) |

Chỉ dịch bằng AI, cấu hình ở trang **AI dịch** (không bật AI nào thì không dịch được; đã gỡ Google Translate 16/11/2026): **DeepSeek qua trang web chat** (ưu tiên cao nhất khi bật) hoặc **API key** (Google AI Studio/Gemini, OpenAI...; có thể đặt `TRANSLATE_API_KEY` + `TRANSLATE_MODEL`). **Claude qua Claude Code CLI** (bỏ 16/10/2026, thêm lại 26/11/2026) đứng đầu chuỗi khi bật: tính vào hạn mức gói Claude (Pro/Max) đã đăng nhập trong Claude Code, không dùng API key; tự nghỉ khi một hạn mức (5 giờ hoặc tuần) đã dùng tới 90% và tạm bỏ qua vài phút khi lỗi, lúc đó ChatGPT, DeepSeek, Meta AI, Grok, Qwen làm thay. Khi AI dịch lỗi (hết hạn mức, mất phiên đăng nhập...), giao diện hiện cảnh báo vàng ở đầu trang, dòng chưa dịch được giữ nguyên chữ gốc (riêng lồng tiếng thì bước Dịch báo lỗi để chạy lại); `GET /api/translate/status` trả `{ mode, warning, current, chain }`, và `POST /api/translate` có thêm trường `warning`. Chỉ dùng cho một người trên máy của chính mình.

AI lỗi hoặc trả sai định dạng thì dòng đó giữ nguyên chữ gốc và hiện cảnh báo ở đầu trang (ví dụ "API key không hợp lệ", "hết hạn mức"; chỉ nêu loại lỗi, không đưa nội dung phản hồi). Khoá API chỉ nằm phía server. Endpoint dịch là công khai nên mỗi lượt dịch tốn quota/tiền của bạn; nên thêm rate limit trước khi mở rộng rãi.

## Phụ đề và bản dịch tiếng Việt (YouTube)

Trong khung chi tiết video YouTube có nút "📝 Phụ đề & bản dịch". Bấm vào sẽ lấy phụ đề gốc (ưu tiên bản người đăng tải theo ngôn ngữ video, nếu không có thì bản YouTube tự nhận dạng) và hiện hai tab:

- **Tiếng Việt:** dùng phụ đề tiếng Việt do người đăng tải nếu có; nếu chưa có thì bấm "Dịch sang tiếng Việt" để dịch máy bằng bộ dịch của dự án (Google, hoặc AI nếu đã cấu hình). Chỉ dịch tối đa 300 dòng đầu mỗi video.
- **Bản gốc:** phụ đề nguyên bản.

Bấm vào một dòng để phát video từ mốc thời gian đó. Có nút "Tải .srt" và "Sao chép" cho tab đang xem. Kết quả được nhớ trong trang nên mở lại cùng video không phải tải/dịch lại.

`GET /api/subtitles?url=` (chỉ link YouTube) trả `{ title, source: { lang, kind: "manual" | "auto", cues }, vi: { lang, kind: "manual", cues } | null }`; mỗi dòng phụ đề là `[bắt đầu (giây), độ dài (giây), nội dung]`, tối đa 1500 dòng. Bản tiếng Việt do chính YouTube tự dịch bị YouTube chặn (429) nên không dùng.

Giới hạn: chỉ YouTube (Bilibili cần đăng nhập mới có phụ đề, TikTok hầu như không có). Video không có phụ đề thì báo "Video này không có phụ đề". YouTube có thể chặn hoặc giới hạn lượt lấy phụ đề từ máy chủ (xem [Cookie](cai-dat.md#cookie-tuỳ-chọn)). Dịch máy theo từng dòng nên kém tự nhiên hơn dịch bằng AI.

## Tên file gợi ý

Sau khi phân tích link, kết quả có dòng "Tên file": tiêu đề được đổi sang dạng chữ thường, bỏ dấu, nối bằng gạch dưới, ví dụ `[TRUYỆN AUDIO FULL] TÔI BỊ SA THẢI, NĂM PHÚT SAU CÔNG TY MẤT MỘT TỶ` thành `truyen_audio_full_toi_bi_sa_thai_nam_phut_sau_cong_ty_mat_mot_ty.mp4`. Tiêu đề không phải tiếng Việt sẽ được dịch sang tiếng Việt trước khi đổi. Có nút "Sao chép" để dán vào hộp thoại lưu file. Thuộc tính `download` của nút Tải xuống cũng được đặt theo tên này, nhưng trình duyệt bỏ qua với link khác domain nên thường vẫn phải đặt tên thủ công.

## Video nhiều lồng tiếng

Nếu video có nhiều luồng tiếng và mỗi luồng có khai báo ngôn ngữ (ví dụ video YouTube lồng tiếng tự động), kết quả phân tích có thêm mục "Video này có nhiều luồng lồng tiếng" với một nút tải cho mỗi ngôn ngữ (luồng m4a tốt nhất, luồng gốc xếp đầu). Dữ liệu nằm ở trường `audio_tracks` của `/api/analyze`: `[{ lang, ext, abr, default, url }]`, chỉ có khi từ 2 ngôn ngữ trở lên. Facebook thường không khai báo ngôn ngữ cho luồng tiếng nên mục này không hiện; link tiếng tải riêng có thể cần ghép lại với hình bằng ffmpeg.

## Tải về máy (tải qua server)

Link tải của CDN nằm ở domain khác nên trình duyệt bỏ qua thuộc tính `download` và chỉ mở file ở tab mới. Khi chạy trên máy cá nhân, kết quả phân tích có thêm `proxy_url`: nút Tải xuống trỏ tới `GET /api/download?t=<mã>&name=<tên>`, server phát lại file từ CDN kèm `Content-Disposition: attachment` nên trình duyệt tải thẳng về máy và lưu đúng tên gạch dưới. Áp dụng cả cho link tải hình/tiếng riêng và từng luồng lồng tiếng.

- Mã tải chỉ đăng ký từ URL do kết quả phân tích sinh ra, hết hạn sau 30 phút; server không nhận URL tuỳ ý. Mã nằm trong bộ nhớ nên mất khi khởi động lại server (phân tích lại để lấy mã mới).
- Mặc định bật. Đặt `PROXY_DOWNLOAD=0` để tắt, khi đó nút Tải xuống mở link CDN ở tab mới.
- File đi qua máy chạy server nên tốn băng thông và thời gian của máy đó. Link YouTube vẫn gắn với IP nên chỉ tải được từ IP của máy phân tích.

## Độ phân giải và tốc độ khung hình (fps)

- Kết quả phân tích có `max_height`/`max_fps` (bản cao nhất của video) và `download_height`/`download_fps` (bản sẽ tải); tab Tải video hiện dạng "1080p · 60 fps".
- Kho ghi **kích thước thật của file** (đọc bằng ffprobe sau khi tải, ví dụ `1280×720 (720p) · 30 fps`), không phải độ cao lúc phân tích. Mục cũ chưa có thì được bù một lần ở luồng nền khi server khởi động.
- Khám phá và Kênh đã lưu chỉ có tiêu đề, thời lượng nên không có sẵn độ phân giải: mở một video rồi bấm "Độ phân giải & fps" (`POST /api/quality`, một lần phân tích cho video đó, không đăng ký mã tải).
- Giới hạn fps (mặc định không giới hạn, đặt bằng biến môi trường): `MAX_FPS` cho tab Tải video và quy trình, `LIBRARY_MAX_FPS` riêng cho việc lưu vào Kho (ví dụ `LIBRARY_MAX_FPS=30` để Kho không giữ bản 60 fps). Đây là mức **ưu tiên**: chọn bản cao nhất không vượt mức; video không có bản nào đủ thấp thì vẫn lấy bản tốt nhất còn lại và báo `fps_over` (giao diện ghi chú). Không mã hoá lại để hạ fps.

## Bilibili qua snapwc.com (ưu tiên)

- Với Bilibili, AutoReup ưu tiên lấy video qua dịch vụ ngoài **snapwc.com**: app mở một cửa sổ Edge/Chrome riêng (ngoài màn hình), dán link rồi nhận một file mp4 H.264 + AAC gộp sẵn. Đã đo: video 8 phút, 64 MB trong ~60 giây, 720×1280, đủ độ dài; trong khi tải trực tiếp bị CDN cắt/ghìm.
- Nếu luồng trực tiếp có chất lượng 1080 (cạnh ngắn, ví dụ 1080×1920) thì **ưu tiên 1080**: kiên nhẫn tải đúng luồng đó (CDN cắt thì tải tiếp, link hết hạn thì lấy link mới), snapwc (720p) chỉ là phương án cuối khi tải trực tiếp hỏng hẳn. Muốn ưu tiên tốc độ như trước (thử trực tiếp tối đa `LIBRARY_DIRECT_WAIT` giây, mặc định 75, rồi chuyển snapwc) thì đặt `LIBRARY_PREFER_1080=0`.
- **Máy chủ CDN Bilibili:** link phân tích thường trỏ tới `upos-hz-mirrorakam.akamaized.net`, nhanh vài MB đầu rồi bị cắt/ghìm (~0,1 MB/s). Khi tải trực tiếp, app thử cùng luồng đó ở các mirror khác trước (`upos-sz-mirror08c`, `mirrorhw`, `estgcos`, `mirrorcos`; chỉ đổi tên máy chủ trong link, giữ nguyên chữ ký; luồng thay thế cũng thử các mirror này trước máy chủ gốc), máy chủ chạy dưới 0,5 MB/s thì bỏ và tải tiếp từ byte đã có ở máy chủ kế; máy chủ không trả lời trong 10 giây thì các luồng sau của cùng lần lưu bỏ qua nó 5 phút. Đo 17/11/2026: `estgcos`/`mirrorcos` có lúc mở mất hơn 10 giây (IPv6 treo), `mirror08c`/`mirrorhw` luôn mở dưới 1,5 giây; một video 26 phút lưu xong trong 82 giây thay vì 18,7 phút. Đã đo 19/10/2026 từ Việt Nam: video 1080p 13 phút (418 MB hình + 19 MB tiếng) xong trong ~85 giây, so với hơn 30 phút trước đó; mirror hải ngoại (`*ov`) chỉ 0,2–0,4 MB/s. Đổi danh sách bằng `BILIBILI_UPOS_HOSTS="a.bilivideo.com,b.bilivideo.com"`, tắt bằng `BILIBILI_UPOS_HOSTS=0`.
- snapwc chỉ đưa "Original MP4" (với khách chưa đăng nhập là 720p); app chọn dòng có 1080 nếu dịch vụ có. Link video bạn lưu được gửi cho dịch vụ này; dịch vụ có thể bật captcha hoặc đổi giao diện, khi đó app tự quay về tải trực tiếp.
- Công tắc ở **Cài đặt → Tải Bilibili qua snapwc.com**; tắt hẳn bằng `SNAPWC=0`; hiện cửa sổ để xem bằng `SNAPWC_SHOW=1`; chọn trình duyệt bằng `CHROME_PATH`.

## Lưu vào kho bằng link tải xuống (Kênh đã lưu)

- Áp dụng ở **Khám phá**, **Kênh đã lưu**, **Tải video** và **Tổng quan**. Lưu hàng loạt (chọn nhiều video, crawl kênh, lịch, quy trình) vẫn tự động.
- Bấm **Lưu vào kho** trên thẻ video mở hộp thoại xem trước. Ở đó có ô **dán link tải xuống (mp4)**: AutoReup tải đúng file đó và lưu vào Kho, không tự phân tích video; sau đó quy trình chạy như bình thường.
- Có nút **Lấy link tải ở snapwc.com** (Bilibili, YouTube, Facebook, TikTok) mở trang lấy link ở tab mới, và nút **Tự động, không cần link** (cách cũ).
- Chỉ nhận link https của các máy chủ video đã biết (Bilibili, YouTube, Facebook, TikTok, snapwc...); máy chủ khác thêm bằng biến môi trường `LIBRARY_LINK_HOSTS` (cách nhau dấu phẩy). Link quá hạn hoặc trỏ tới địa chỉ nội bộ bị từ chối.

## Dán link tải trực tiếp của Bilibili

- Ở tab Kho, ô "Thêm video bằng link" nhận cả **link tải trực tiếp** của CDN Bilibili (dạng `https://…bilivideo.com/upgcxcode/…-1-192.mp4?…`), ví dụ lấy từ nút "Sao chép liên kết tải xuống" của snapwc.com. App tải thẳng đúng file đó (đã đo: 63 MB trong ~34 giây), không phân tích, không mở trình duyệt.
- Link không mang thông tin video: thêm tiêu đề sau link trên cùng một dòng (`<link> <tiêu đề>`), không thì đặt tên "Bilibili <số>". Video vào nhóm Bilibili / Link tải trực tiếp.
- Link đã ký có hạn (`deadline`, thường vài giờ) và gắn với IP của máy bạn: hết hạn thì app báo rõ để bạn lấy link mới. Chỉ host của Bilibili được nhận; mọi thứ khác bị từ chối.

## Giới hạn 1080p theo cạnh ngắn

Giới hạn 1080p tính theo cạnh ngắn của khung hình, nên video dọc 1080×1920 được lấy đủ (trước đây bị loại vì cao 1920 và rơi xuống 852p). `max_height`/`download_height` của `/api/analyze` là cạnh ngắn.

## Tốc độ lưu vào Kho

- Một video dùng lại **một kết nối** cho cả file và xin đoạn lớn dần khi nền tảng không cắt kết nối (file 30 MB: 6,2 giây xuống ~1,5 giây trên CDN thử). Nền tảng hay cắt (Bilibili) vẫn nối tiếp từng đoạn nhỏ như cũ.
- Lưu nhiều link hoặc crawl cả kênh: trong lúc tải video hiện tại, app **phân tích trước** video kế tiếp nên không phải chờ yt-dlp giữa các video.
- Tuỳ chọn `LIBRARY_CONNECTIONS` (1 đến 8, mặc định 1): file lớn được tải bằng nhiều kết nối song song. **Bilibili luôn dùng 1 kết nối** vì đã ghi nhận bị phạt nặng. Đã kiểm tra tải đúng từng byte, nhưng chưa đo được lợi ích trên nền tảng thật (trên CDN thử với file 30 MB chưa khác biệt rõ), nên mặc định tắt; hãy thử với một kênh trước khi bật cho lịch tự chạy.

## Lồng tiếng đa ngôn ngữ

Nút micro 🎙 (Lồng tiếng mp3) ở kết quả phân tích (mặc định chọn sẵn tiếng Việt) tạo các file mp3 lồng tiếng sang tối đa 6 ngôn ngữ (Việt, Anh, Trung, Nhật, Hàn, Pháp, Đức, Tây Ban Nha, Bồ Đào Nha, Nga, Thái, Indonesia, Ý, Ả Rập, Hindi, Thổ Nhĩ Kỳ, Ba Lan, Hà Lan, Mã Lai). Chỉ chạy khi dùng trên máy cá nhân (cùng điều kiện với chỉnh sửa video).

Chuỗi xử lý: **lời gốc → dịch → đọc thành tiếng → khớp thời lượng → ghép**.

1. **Lời gốc:** dùng phụ đề YouTube nếu có; không thì **nhận dạng giọng nói** (xem bên dưới). Có thể buộc luôn nhận dạng giọng nói.
2. **Dịch:** dùng lại bộ dịch của dự án (Google hoặc AI đã cấu hình, xem mục Dịch).
3. **Đọc:** giọng tổng hợp `edge-tts` (giọng neural của Microsoft Edge, miễn phí, không chính thức, cần mạng), chọn giọng nữ hoặc nam.
4. **Khớp thời lượng:** mỗi câu được đặt đúng mốc của lời gốc; câu đọc dài hơn khoảng cho phép thì được tăng tốc tối đa 1,8 lần và được tràn sang khoảng lặng phía sau.
5. **Kết quả:** mỗi ngôn ngữ một file **mp3** riêng (gắn thẻ ngôn ngữ) kèm phụ đề `.srt` đã dịch. Tuỳ chọn (không bật sẵn): đóng gói tất cả vào một file `.zip`, và/hoặc ghép thêm các luồng tiếng vào một file mp4 (luồng gốc đứng đầu, mỗi ngôn ngữ một luồng gắn mã ngôn ngữ và tên). File lưu 3 giờ.
6. **Xuất video hoàn chỉnh (bật sẵn):** ghép thành một file mp4 trong đó luồng tiếng lồng của ngôn ngữ đầu tiên là luồng mặc định, các ngôn ngữ khác và tiếng gốc là luồng phụ. Kèm tuỳ chọn **phụ đề cố định** đã dịch của ngôn ngữ đầu tiên lên hình (mã hoá lại bằng x264, cần ffmpeg có bộ lọc `subtitles`/libass; thiếu thì báo lỗi, bỏ tick ô phụ đề cố định để vẫn render lồng tiếng). Trường API: `render`, `burn_subs` của `POST /api/dub/jobs`.

**Cài đặt:**
- Giọng đọc: `pip install -r requirements-local.txt` (thêm `edge-tts`).
- Nhận dạng giọng nói (chỉ cần cho video không có phụ đề), chọn một:
  - Tại máy: `brew install whisper-cpp`, rồi bấm "Tải mô hình nhận dạng giọng nói" trong giao diện (mô hình `small`, khoảng 470 MB, lưu ở `data/models/`). Đo thật trên máy Intel i7 đời 2014: `small` chạy xấp xỉ 1 lần thời lượng video (53 giây âm thanh mất 51 giây) và nhận dạng tiếng Việt khá chính xác; `base` (150 MB) nhanh gấp 3 nhưng sai nhiều với tiếng Việt ("Xin chào" thành "Phim chào"). Đặt `WHISPER_MODEL_NAME=base|tiny|small` để đổi, hoặc `WHISPER_MODEL=/đường/dẫn/ggml-xxx.bin` để dùng mô hình có sẵn.
  - Tải mô hình bằng lệnh (thay cho nút trong giao diện): `curl -X POST http://127.0.0.1:8000/api/stt/model -H 'Content-Type: application/json' -d '{"name":"small"}'`; theo dõi bằng `GET /api/edit/jobs/{id}` (id trả về), xong thì `GET /api/dub/status` có `"model": true`. Chưa có mô hình thì quy trình dừng với lỗi "Video không có phụ đề và máy chưa có bộ nhận dạng giọng nói" (video Facebook/TikTok thường không có phụ đề), và bước phát hiện ngôn ngữ chỉ đoán theo tiêu đề nên có thể sai (ví dụ video tiếng Trung tiêu đề tiếng Việt bị đoán là tiếng Việt).
  - API kiểu OpenAI: đặt `TRANSCRIBE_API_KEY` (tuỳ chọn `TRANSCRIBE_MODEL`, mặc định `whisper-1`, và `TRANSCRIBE_API_BASE`). Âm thanh được cắt thành các đoạn 10 phút để gửi.

Nhận dạng giọng nói còn dùng được ở tab Chỉnh sửa: chọn nguồn phụ đề "Nhận dạng giọng nói (tự động)", sửa lại lỗi nhận dạng trên timeline rồi mới xuất.

Hạn chế: tiếng Việt thường dài hơn tiếng gốc nên đọc sẽ nhanh hơn; giọng đọc chung chung, không giữ giọng người gốc; nhạc nền và tiếng động của luồng gốc chỉ còn ở luồng gốc (các luồng lồng tiếng chỉ có giọng đọc); chất lượng nhận dạng phụ thuộc độ rõ của giọng; bản dịch từng dòng bằng Google kém tự nhiên hơn AI; tối đa 600 dòng mỗi video. Hãy cân nhắc bản quyền của video gốc.

API (đều trả 503 nếu tắt): `GET /api/dub/status`, `POST /api/dub/jobs`, `GET /api/dub/jobs/{id}/files/{key}`, `POST /api/stt/jobs`, `POST /api/stt/model`; tiến độ và huỷ dùng chung `GET|DELETE /api/edit/jobs/{id}`.

**Lưu tác vụ và mất kết nối:** trạng thái mỗi tác vụ lồng tiếng lưu ở `data/edit/jobs/<mã>/job.json` (thư mục `data/` đóng vai trò cơ sở dữ liệu cục bộ, không commit). Mỗi ngôn ngữ xong là công bố ngay mp3 và `.srt` của ngôn ngữ đó, tải được trong lúc các ngôn ngữ sau còn chạy hoặc bị lỗi. Tải lại trang thì tab Quy trình tự nối lại tác vụ đang chạy (mã tác vụ nhớ ở `localStorage` khoá `clipnest-wf-job`) hoặc hiện lại kết quả. Khởi động lại server khi tác vụ đang chạy thì tác vụ bị đánh dấu lỗi nhưng các ngôn ngữ đã xong vẫn tải được; tác vụ chuyển sang trạng thái tạm dừng nếu đã có lời gốc và chạy tiếp được (xem bên dưới). Dừng giữa chừng bằng nút Huỷ (các ngôn ngữ đã xong vẫn giữ). Dọn dẹp bằng nút "Xoá file đã tạo" ở mục Tải xuống (gọi `DELETE /api/dub/jobs/{id}`: dừng tác vụ nếu đang chạy rồi xoá cả thư mục `data/edit/jobs/<mã>`). Dọn dẹp: mục "File AutoReup đã tạo" ở cuối tab Kho (trước đây nằm trong hộp Cài đặt) hiện dung lượng (`GET /api/data/usage`, kèm danh sách từng mục `entries`) và liệt kê từng tác vụ, file tải lên, file tạm, mô hình nhận dạng giọng nói và logo, mỗi mục có nút xoá riêng (`DELETE /api/data/items/{group}/{id}`, `group` là `job`/`upload`/`tmp`/`model`/`logo`; chỉ nhận mã có trong danh sách, không nhận đường dẫn tuỳ ý; tác vụ đang chạy thì dừng rồi xoá). Nút "Xoá file đã tạo" (`DELETE /api/data/generated`: tác vụ, file tải lên, file tạm; giữ mô hình, logo; bỏ qua tác vụ đang chạy) và "Xoá tất cả" (`?everything=true`: thêm mô hình và logo). Không bao giờ xoá kênh đã lưu, kho video và cài đặt. **Tốc độ:** các ngôn ngữ chạy song song (mặc định 3 ngôn ngữ cùng lúc, `DUB_PARALLEL=1..6`), mỗi ngôn ngữ dịch song song các lô và đọc giọng 5 dòng cùng lúc (`DUB_TTS_CONCURRENCY=1..10`). Nếu thấy nhiều dòng báo lỗi đọc giọng hoặc bị Microsoft giới hạn tốc độ thì đặt `DUB_PARALLEL=1` hoặc giảm `DUB_TTS_CONCURRENCY`. Một ngôn ngữ lỗi thì cả tác vụ dừng, các ngôn ngữ đã xong vẫn giữ.

**Video gốc tiếng Việt:** form quy trình có mục "Khi video gốc là tiếng Việt": tick (mặc định) thì dùng luôn tiếng gốc làm luồng mặc định khi render; bỏ tick thì chọn một ngôn ngữ lồng làm tiếng mặc định (`default_lang`, tiếng gốc xếp sau). Bước phát hiện ngôn ngữ ghi rõ lựa chọn đang áp dụng.

**Lịch sử quy trình:** tab Quy trình liệt kê các lần chạy còn lưu (`GET /api/dub/jobs`): tên, nền tảng, giờ, trạng thái, số ngôn ngữ, báo khi cùng một link chạy nhiều lần; nút "Mở" dựng lại kết quả để tải, nút 🗑 xoá. **Tạm dừng và chạy tiếp:** nút "⏸ Tạm dừng" (`POST /api/dub/jobs/{id}/pause`) dừng xử lý ngay, giữ các ngôn ngữ đã xong và lời gốc (lưu trong `job.json`), phần ngôn ngữ đang làm dở sẽ làm lại. Mở quy trình đó trong Lịch sử (hôm khác cũng được) rồi bấm "▶ Chạy tiếp" (`POST /api/dub/jobs/{id}/resume`): trang phân tích lại link để lấy nguồn video mới, bỏ qua nhận dạng giọng nói và các ngôn ngữ đã xong, chỉ làm phần còn lại rồi render video. Cũng chạy tiếp được sau khi huỷ, lỗi giữa chừng hoặc server khởi động lại (miễn đã có lời gốc). Quy trình cũ không lưu link thì không chạy tiếp được; tác vụ đang tạm dừng không tự bị dọn.

**Mỗi link một quy trình:** chạy lại cùng link (so khớp bỏ `www.`, `#`, tham số theo dõi và dấu `/` cuối) thì hỏi có thay thế không; đồng ý thì bản cũ bị xoá sau khi bản mới bắt đầu chạy (lỗi giữa chừng không làm mất bản cũ), không đồng ý thì không chạy. Link đang có quy trình chạy thì chặn. Quy trình cũ không lưu link thì không được nhận ra. Tác vụ lồng tiếng giữ 7 ngày rồi tự dọn (`THOI_HAN_TAC_VU_LONG_TIENG`), muốn dọn sớm thì xoá tay. Quy trình chạy trước khi có tính năng này không có link nên không báo trùng.

Cách gỡ whisper.cpp, mô hình và `edge-tts` khi không dùng nữa: xem [cai-dat.md](cai-dat.md#gỡ-cài-đặt-các-thành-phần-của-lồng-tiếng).

## Chỉnh sửa video (tab "Chỉnh sửa")

Giao diện kiểu trình dựng video cơ bản, xử lý bằng **ffmpeg trên máy bạn**; cần đã cài ffmpeg (đặt `EDITOR=0` để tắt).

- **Nguồn:** video vừa phân tích (nút kéo ✂ (Chỉnh sửa) ở kết quả), file bạn tải lên (tối đa 2 GB), **video trong Kho** (nút "Chọn từ Kho", hoặc nút "Chỉnh sửa" trên thẻ video ở trang Kho mở `edit.html?lib=<mã>`), hoặc chỉ phụ đề không cần video. Video Bilibili lưu tách hình và tiếng được ghép tiếng riêng khi xem trước và xuất.
- **Khung hình & nền tảng** (chỉ ở trang Chỉnh sửa, không hiện ở tab Quy trình): xuất theo dạng xem **YouTube 16:9 (1920×1080)**, **Facebook Reels / YouTube Shorts 9:16 (1080×1920)** hoặc **vuông 1:1 (1080×1080)**. Khi khác tỉ lệ với video gốc chọn cách xử lý: **giữ đủ hình trên nền mờ** (mặc định), **cắt giữa lấp đầy khung** hoặc **viền đen**. Phụ đề cứng, logo và watermark được vẽ trên khung đã đổi; vùng che chữ gốc dùng toạ độ của video gốc nên vẫn đúng. Nút **30 / 60 / 90 giây / Cả video** cắt nhanh độ dài từ điểm đầu (Reels thường nên ngắn hơn 90 giây). **Chia thành nhiều phần** (mỗi phần tối đa 30 / 60 / 90 giây / 3 phút) cắt đoạn đã chọn thành nhiều tập bằng một lệnh ffmpeg (cắt đúng mốc, mã hoá lại); kết quả là một file zip kèm danh sách tải từng phần, và khi xuất từ Kho thì mỗi phần được lưu thành một mục *Thành phẩm: Chỉnh sửa* (thay các phần của lần xuất trước). Không dùng được với phụ đề mềm hay file `.srt` riêng (phụ đề cứng hoặc không phụ đề thì chia được).
- **Đã chỉnh sửa + thông số cũ:** xuất từ video trong Kho xong thì mục đó được **đánh dấu "Đã chỉnh sửa"** (nhãn ở thẻ Kho kèm định dạng và số lần xuất) và **lưu toàn bộ thông số** (đoạn cắt, bỏ tiếng, vùng che, phụ đề, logo, watermark, khung hình, tên file). Mở lại video đó ở trang Chỉnh sửa sẽ **hiện lại đúng thông số lần xuất gần nhất**; nút "Bỏ thông số cũ" xoá dấu và đưa form về mặc định. Ô "Lưu bản xuất vào Kho" (mặc định bật) lưu bản xuất thành mục *AutoReup / Thành phẩm: Chỉnh sửa* và thay bản của lần xuất trước.
- **Khung xem trước:** phát/tạm dừng, tua; video vừa phân tích xem trước được nhờ đường tải qua server có hỗ trợ tua (Range). Video YouTube tách hình/tiếng được phát bằng hai luồng đồng bộ.
- **Timeline:** thước thời gian, track Video (có hai tay nắm kéo để cắt đầu/cuối, vùng bị cắt bỏ được làm tối), track Tiếng, track Phụ đề (các khối vàng, bấm để chọn và sửa chữ/thời gian). Bấm hoặc kéo trên timeline để tua. Phím tắt: Space phát/dừng, `I` đặt đầu, `O` đặt cuối, ←/→ tua 0,5 giây (Shift: 5 giây).
- **Phụ đề:** nguồn là tiếng Việt (có sẵn/dịch máy), bản gốc (YouTube) hoặc file `.srt`/`.vtt`; sửa trực tiếp từng dòng, thêm dòng tại vị trí đang xem; chữ hiện ngay trên khung xem trước. Cách dùng: phụ đề tuỳ chọn trong mp4 (bật/tắt được), phụ đề cố định trên video (không tắt được), hoặc xuất file `.srt` riêng (đã dời mốc theo đoạn cắt). Nguồn "Chỉ phụ đề" xuất `.srt` mà không cần video.
- **Xoá chữ & logo gốc:** che phụ đề/logo có sẵn trong hình (tối đa 6 vùng). Kéo khung trên khung xem trước để đặt vùng, kéo góc để đổi cỡ; mỗi vùng chọn cách che: **xoá chữ** (`delogo` nội suy từ viền rồi làm mịn thêm khi vùng là dòng chữ dài), **hộp đen**, hoặc **xoá logo** (`delogo` không làm mịn, hợp logo nhỏ ở góc). Từ 20/11/2026 mọi chỗ trước đây "làm mờ" đều xoá bằng delogo (làm mờ còn dáng chữ mờ mờ); cấu hình cũ chọn làm mờ tự dùng cách mới, video đã làm không phải dựng lại. Mỗi vùng có thể đặt đoạn áp dụng **Từ / Đến (giây)** để từng đoạn video che một chỗ khác nhau (trống = cả clip). Bước này chạy trước khi đốt phụ đề và chèn logo nên phụ đề/logo mới nằm đè lên vùng đã che. Nút **Tự nhận diện** lấy 16 khung hình mẫu rồi đoán vùng phụ đề cứng (dải nét chữ trắng viền tối ở nửa dưới) và logo cố định ở rìa khung; chỉ là gợi ý (không phải OCR, không đoán đoạn thời gian), cần kéo chỉnh lại. Cần `numpy` (có trong `requirements-local.txt`). Chỉ áp dụng khi xuất mp4.
- **Logo:** tải PNG/JPG/WebP, **kéo thả trên khung xem trước** để đặt vị trí (khớp với kết quả xuất), chỉnh kích thước (5–40% chiều rộng video) và độ đậm.
- **Bỏ âm thanh:** nút 🔊/🔇 cạnh nút phát (phím `M`) hoặc ô "Bỏ âm thanh" trong mục Đoạn cắt & âm thanh; áp dụng cho cả xem trước và file xuất (mp4 không có âm thanh, track Tiếng hiện "Đã tắt tiếng"). Không dùng được khi xuất mp3/m4a.
- **Tiếng lồng:** với video có nhiều ngôn ngữ, chọn tiếng muốn dùng (xem trước và xuất đúng tiếng đó).
- **Xuất:** mp4, hoặc chỉ âm thanh mp3/m4a; có thanh phần trăm thật và nút Huỷ. Mặc định cắt nhanh bằng cách chép luồng (mốc cắt có thể lệch theo khung hình khoá); tick "Cắt chính xác" để mã hoá lại.

**Logo mặc định:** tải ảnh logo (png, jpg, webp, tối đa 10 MB) một lần ở mục Logo của tab Chỉnh sửa; logo được lưu ở `data/logo/` và tự thêm vào mọi video ở lần sau, không phải tải lại. Vị trí kéo thả, kích thước và độ đậm được nhớ trong trình duyệt. Nút ✕ bỏ logo khỏi video đang sửa (logo đã lưu vẫn còn), nút thùng rác xoá logo đã lưu. Tải ảnh khác sẽ thay logo cũ.

Lưu ý: phụ đề cố định trên video cần ffmpeg có libass (`ffmpeg -filters | grep subtitles`); nếu thiếu, giao diện tự khoá tuỳ chọn này (nhúng mềm và file `.srt` riêng vẫn dùng được). Chèn logo, phụ đề cố định hoặc cắt chính xác sẽ mã hoá lại video nên chậm và tốn CPU. File kết quả lưu ở `data/edit/` và được giữ 1 giờ (file tải lên 6 giờ).

API (đều trả 503 nếu tắt): `GET /api/edit/status`, `POST /api/edit/upload?name=` (thân là nội dung file), `POST /api/edit/jobs`, `GET|DELETE /api/edit/jobs/{id}`, `GET /api/edit/jobs/{id}/file`, `GET /api/edit/jobs/{id}/subtitles`. Logo nhận `x`, `y` (0..1) để đặt vị trí tuỳ ý, hoặc `position` (4 góc). `POST /api/edit/jobs` nhận thêm `format` (`original`, `youtube`, `reels`, `square`), `fit` (`blur`, `crop`, `pad`), `split_seconds` (10..600, chia phần; trạng thái tác vụ có thêm `parts`, tải từng phần ở `GET /api/edit/jobs/{id}/part/{n}`) và `save_to_library`; nguồn `{ kind: "library", ref, track }` là mục Kho. Xuất xong từ nguồn Kho thì server ghi dấu qua `GET|DELETE /api/library/{id}/edit` (`edit.params` là thông số lần gần nhất, `edited` có trong từng mục của `GET /api/library`).

## Gửi sang Studio

Thành phẩm trong Kho (nhóm AutoReup / Thành phẩm) gửi được sang **Social Content Studio**, nơi bạn duyệt, viết caption rồi đăng Facebook Reels và YouTube. AutoReup không tự đăng.

**Đây là tuỳ chọn, không bắt buộc.** Quy trình chỉ gửi sang Studio khi bạn bật mục **Gửi sang Studio** của quy trình đó (mặc định tắt) hoặc bấm gửi tay ở tab Kho. Không dùng thì AutoReup không bao giờ gọi Studio: không có mục nào đã gửi thì cả bước tự đồng bộ ở dưới cũng không làm gì.

1. Mở Studio (`bash core/dashboard/start.sh` trong `social-content-studio`) và có một page bật chế độ reup (`page.json`: `"che_do": "reup"`).
2. Ở trang Lịch → quy trình → mục **Gửi sang Studio**: bật, chọn page và nơi đăng. Mỗi video thành phẩm mới tự được gửi sau khi lưu vào Kho.
3. Hoặc ở tab Kho → **Thành phẩm**, bấm **Gửi sang Studio** trên một video. Page lấy theo quy trình đã tạo ra video đó; không có thì theo ô **Page Studio** ở đầu tab.
4. Huy hiệu trên video cho biết: chờ duyệt ở Studio, đã đăng một nơi, đã đăng đủ (di chuột để xem link). **Cập nhật trạng thái Studio** hỏi lại Studio và gửi lại những video bị lỗi ngay, không giới hạn lượt. Khi AutoReup đang mở, nó cũng tự làm việc này mỗi 5 phút: cập nhật trạng thái các video đã gửi và tự gửi lại video lỗi tối đa 3 lần (cách 5 phút, rồi 15 phút). Studio đang tắt thì chờ, không tính lượt. Hết lượt thì huy hiệu ghi "đã tự gửi lại 3/3 lần và dừng", bấm nút trên để thử lại. Tắt tự động bằng biến môi trường `STUDIO_AUTO=0`.

Caption lấy từ AutoReup: dòng đầu là tiêu đề đã dịch, phần sau là mô tả đã dịch của thành phẩm; Studio không ghi đè nếu bạn đã sửa. Phụ đề `.srt` của ngôn ngữ đầu tiên đi kèm.

Studio chỉ nhận video qua địa chỉ trên chính máy này (mặc định `http://127.0.0.1:8787`, đổi ở `data/gui_studio.json`). Gửi lại cùng một video không tạo bản thứ hai; link gốc, kênh gốc và mô tả được gửi kèm để Studio ghi nguồn và chặn đăng trùng.

## Đăng bằng trình duyệt

AutoReup tự mở Edge/Chrome (hồ sơ riêng `data/login/dang-<nền tảng>/`, không đụng hồ sơ trình duyệt của bạn), vào đúng kênh/tài khoản đã lưu, tải thành phẩm lên và **đăng công khai ngay**: **YouTube** (kênh), **Facebook** (page qua Meta Business Suite hoặc tài khoản cá nhân, đăng Reels) và **TikTok** (tài khoản đang đăng nhập). Khác "Gửi sang Studio": không cần phần mềm nào chạy kèm và không có bước duyệt, nên **đăng công khai khó thu hồi**; hãy thử bằng "Chạy thử" trước.

**Riêng tư hay Công khai (chỉ YouTube):** chọn ở việc «Đăng thành phẩm» (trang Việc lịch, tầng Studio), ở trang Reels và ở hộp đăng của Kho; mặc định Công khai. Video Riêng tư chỉ chủ kênh xem được, AutoReup vẫn tính là đã đăng (vào Hoàn thành, kiểm bài coi là đủ), không đo lượt xem, không bình luận link của nó dưới bài Facebook. Muốn công khai thì đổi ở YouTube Studio, lần kiểm bài sau AutoReup tự nhận ra. Facebook và TikTok luôn công khai.

**Thiết lập (trang Lịch, mục "Nơi đăng"):**
1. Mỗi nền tảng bấm **Đăng nhập**: cửa sổ trình duyệt mở ra, bạn đăng nhập (nên dùng tài khoản phụ) rồi **đóng cửa sổ**; AutoReup kiểm tra phiên. Làm một lần.
2. Lưu nơi đăng: YouTube = link kênh trong YouTube Studio (`https://studio.youtube.com/channel/UC...`); Facebook page = địa chỉ page trong Meta Business Suite (có `asset_id`); Facebook cá nhân = không cần link; TikTok = link trang cá nhân (`https://www.tiktok.com/@ten`). TikTok và Facebook cá nhân đăng lên **tài khoản đang đăng nhập** ở hồ sơ, link chỉ để hiện tên và logo.
3. AutoReup tự lấy **tên kênh/page và logo** (chụp ảnh đại diện, lưu `data/dich_dang/`); bấm "Làm mới tên và logo" khi đổi. Tên bạn tự đặt được giữ.

**Dùng (từ 06/11/2026):** quy trình không còn đăng. Tạo việc **Đăng thành phẩm** ở trang Điều phối (tầng Studio), chọn nơi đăng (mỗi nền tảng một nơi), số video tối đa mỗi lần và (tuỳ chọn) chỉ thành phẩm của một quy trình; việc luôn TẮT cho tới khi bạn bật, hoặc đăng tay từng video ở trang Kho. Khi đăng đủ mọi nơi, thành phẩm tự chuyển sang Hoàn thành. Sau khi lưu thành phẩm, việc đăng xếp hàng ở nền sau, **lần lượt từng nơi** và độc lập: một nền tảng lỗi không chặn nền tảng khác; lỗi được giữ trên huy hiệu của video, thử lại chỉ đăng nơi chưa lên. Hoặc ở tab Kho, menu video thành phẩm: **Đăng bằng trình duyệt** hoặc **Chạy thử đăng** (làm mọi bước tới nút đăng cuối rồi dừng, không đăng và không ghi dấu). Trình duyệt hiện trên màn hình trong lúc đăng.

**Đặt tên phim riêng:** công tắc ở mục Thành phẩm của quy trình, mặc định tắt. Tắt thì tên video là một câu tình tiết. Bật thì AI nghĩ thêm một tên phim ngắn và tên video có dạng `Tên Phim | tình tiết ngắn (Phần 1/3)`, ví dụ `Chủ Trọ Tận Thế | Ai cũng đánh zombie, anh mở cho thuê (Phần 1/3)`; ảnh bìa do AI vẽ chỉ in tên phim. Chỉ áp dụng cho video xử lý từ lúc bật; bộ nhiều phần đã có phần được đặt tên thì các phần sau giữ tên cũ. Ở chế độ giữ video gốc cần bật cả "Viết lại tên và mô tả bằng AI".

**Tên phim đặt ngay ở Kho:** với quy trình bật «Đặt tên phim riêng», video vừa lưu xong vào Kho được AI đặt tên từ tiêu đề gốc. Mọi phần của phim dùng chung tên, hiện ngay trên thẻ và ở tab Danh sách phát; thành phẩm mang đúng tên đó. Nút **Tên phim** ở Kho → Video gốc làm luôn các video đã có trong Kho mà chưa đăng; trong hộp có thể tự sửa hoặc nhờ AI đặt lại. Tiêu đề gốc không nói phim kể gì thì để trống, bước xử lý sẽ đặt khi có lời thoại. Phim **đã đăng** không bị đổi: hộp liệt kê tên danh sách phát đang có trên YouTube và tên đề xuất, bạn sửa trên YouTube rồi bấm **Đã sửa trên YouTube** để các phần sau vào đúng danh sách phát.

**Hashtag:** ở bước "Viết lại tên, mô tả và hashtag" của quy trình, AI (ChatGPT, dự phòng DeepSeek) gợi ý luôn tối đa 4 hashtag cùng lần viết tên; video không có hashtag sau lần đó (video tiếng Việt giữ tên gốc, dịch thường dự phòng, bản lưu cũ) thì AI gợi ý riêng ngay trong bước này. Hashtag lưu cùng thành phẩm và **nối vào cuối mô tả/caption khi đăng** (cắt mô tả trước, giữ nguyên hashtag). Bước đăng không gọi AI: thành phẩm chưa có hashtag (làm trước 20/11/2026, quy trình tắt Viết lại tên, AI chưa bật hoặc lỗi) thì đăng không có hashtag.

**Lưu ý:** TikTok để bài ở trạng thái "đang xét duyệt" và quyền riêng tư tạm "Chỉ mình tôi" trong danh sách cho tới khi duyệt xong. YouTube xếp video dọc ngắn vào tab Shorts. Facebook/TikTok/YouTube đổi giao diện thì bước đăng có thể báo lỗi rõ chỗ kẹt, cần chỉnh bộ chọn (xem `backend/tu_dong_hoa/AGENTS.md`). Báo lỗi mà video thực ra đã lên thì kiểm tra trên nền tảng rồi dùng `da-dang`, đừng bắt đăng lại (sẽ trùng).

## Tác vụ nền (khung ở góc phải dưới)

Việc chạy nền trên máy chủ (lưu cả kênh vào Kho, lưu video, quy trình theo lịch) hiện ở một khung nhỏ nổi ở **góc phải dưới của mọi trang**, nên bạn không phải ở lại trang đã bấm. Mỗi việc là một thẻ: thanh tiến độ, số video **đã lưu / đã có trong Kho / lỗi**, video đang xử lý, và dòng kết quả của vài video gần nhất (kèm giờ và lý do lỗi khi rê chuột). Bấm ▼ để thu gọn thành một dòng tóm tắt (lựa chọn được nhớ), **Huỷ** để dừng việc đang chạy, **Ẩn** để bỏ một kết quả đã xong; kết quả tự bỏ sau 15 phút. Khi một việc xong sẽ có thông báo ngắn.

### Mẫu cấu hình và ước tính thời gian (tab Quy trình)

- **Mẫu cấu hình**: ở đầu cột tuỳ chọn có ô "Mẫu cấu hình". "Lưu mẫu" chụp lại ngôn ngữ, giới tính giọng, giọng từng ngôn ngữ, tốc độ, xuất video/.srt/phụ đề cứng, duyệt phụ đề, thể loại dịch, kiểu phụ đề và giữ tiếng gốc (không gồm ngôn ngữ nói, phụ đề in trên hình, nhạc nền vì riêng từng video). Chọn một mẫu thì áp ngay; vì giọng, tốc độ, kiểu phụ đề và thể loại nằm trong Cài đặt nên chúng đổi theo. Tối đa 12 mẫu, lưu ở trình duyệt này (`autoreup-presets`); xoá cần bấm hai lần.
- **Ước tính thời gian**: khi đã tick video trong Kho, thanh chạy hiện "Ước tính ≈ 2 giờ 10 phút cho 12 video × 4 ngôn ngữ, nhận dạng giọng nói ~40 phút". Số liệu học từ các lần nhận dạng và lồng tiếng thật trên máy này (trung vị của giây xử lý trên mỗi giây video mỗi ngôn ngữ, ghi ở `data/timings.json`); chưa có lần nào thì dùng hệ số khởi điểm và ghi rõ "ước tính ban đầu". YouTube và video đã có lời gốc lưu sẵn không tính thời gian nhận dạng giọng.
- **Cột tuỳ chọn thu gọn**: gồm các mục "Ngôn ngữ và giọng đọc", "Video gốc", "Đầu ra" và "Tuỳ chọn khác"; mở được nhiều mục cùng lúc, mục đang đóng có một dòng tóm tắt bên phải (ví dụ "9 ngôn ngữ · giọng nam"). Ngôn ngữ lồng tiếng hiện thành một dòng tóm tắt, bấm nút bút chì mới mở bảng 16 ô.

## Sao lưu và khôi phục cấu hình (Cài đặt)

Hộp Cài đặt có mục **Sao lưu cấu hình**. "Tải bản sao lưu" lưu vào một file JSON: kênh đã lưu, quy trình theo lịch, lịch lấy video (giờ chạy và kênh nào bật), cấu hình Studio và cài đặt của trình duyệt này (giọng, mẫu cấu hình). **Không gồm** cookie, khoá API, hồ sơ đăng nhập trình duyệt, video, lịch sử chạy. "Khôi phục từ file" hỏi xác nhận rồi THAY các phần có trong file: mỗi mục được kiểm tra lại bằng đúng quy tắc lúc tạo (link kênh phải thuộc nền tảng hỗ trợ, quy trình phải hợp lệ, địa chỉ Studio chỉ nhận máy này), mục sai bị bỏ qua và báo lại; bản cũ của từng file cấu hình được giữ cạnh với đuôi `.bak`. Không khôi phục khi đang có quy trình chạy. Dùng để chuyển sang máy khác hoặc cứu cấu hình khi mất thư mục `data/`.

## Phím tắt

Bấm `?` (hoặc nút `?` ở thanh trên) để xem bảng phím tắt. `Ctrl + K` hoặc `/` tìm video trong Kho; `n` nhảy tới ô dán link của trang đang mở (ở trang không có ô link thì mở Tải video); `g` rồi một phím chuyển trang: `o` Tổng quan, `t` Tải video, `d` Khám phá, `s` Kênh đã lưu, `q` Quy trình, `e` Chỉnh sửa, `k` Kho, `l` Lịch, `a` AI dịch. Phím tắt không chạy khi đang gõ trong ô nhập hoặc đang mở hộp thoại (`shared/shortcuts.js`).

## Nhật ký lỗi

Trang **Nhật ký lỗi** (thanh bên, nhóm Cấu hình; phím `g` rồi `j`) gom lỗi đã xảy ra từ mọi nơi vào một danh sách mới nhất trước: video xử lý lỗi (kèm tên quy trình), gửi Studio lỗi, lỗi của quy trình theo lịch, lấy video theo lịch và lưu kênh. Lọc theo loại, tìm trong tiêu đề hoặc lý do; bấm tên video để mở nó trong Kho. Cùng video và cùng lý do chỉ hiện một lần. Nút **Sao chép chẩn đoán** chép một khối chữ gồm phiên bản Python, yt-dlp, tình trạng ffmpeg/giọng đọc/nhận dạng giọng nói và 10 lỗi gần nhất (không có đường dẫn, cookie hay khoá) để dán khi cần hỏi nhờ. Dữ liệu lấy từ lịch sử đã lưu nên chỉ có lỗi còn trong lịch sử (`GET /api/errors`, `he_thong/services/nhat_ky_loi.py`).

## Giọng lồng khớp thời lượng (xếp giọng đều tốc độ, rút gọn dòng dịch, co giãn bằng rubberband)

Bản dịch tiếng Việt thường dài hơn lời gốc. Từ 17/11/2026 giọng không còn bị nén riêng từng dòng (lúc đọc thường, lúc gấp tới 1,8 lần) mà được **xếp theo lịch giãn**: dòng dài được đọc tràn sang chỗ của dòng sau, dòng sau lùi lại (giọng trễ sau lời gốc tối đa 2 giây, `DUB_TRE_TOI_DA`) rồi bắt kịp ở chỗ lặng; cả một đoạn thoại dày đọc chung một tốc độ, không quá 1,2 lần (`DUB_TOC_DO_TOI_DA`); chỉ đoạn dày tới mức vẫn trễ quá 4 giây mới nén riêng vài dòng tới 1,8 lần (kết quả có cảnh báo). Hai dòng không bao giờ đọc chồng lên nhau. Phụ đề (cả phụ đề in lên hình) hiện đúng lúc giọng đọc. Cùng lúc đó **âm lượng được làm đều**: từng câu được cân về cùng độ to (giữ phần to nhỏ cố ý của giọng có biểu cảm; `DUB_CAN_BANG_GIONG=0` để tắt), và khi giữ tiếng gốc nhỏ phía sau thì tiếng gốc được hạ theo đúng chỗ có giọng, giữ hạ qua các chỗ ngắt câu ngắn hơn 2 giây (trước đây nó phồng lên ở mỗi chỗ ngắt câu); ở khoảng dài không thoại tiếng gốc vẫn lên lại mức đã chọn. Video đã lồng tiếng từ trước muốn ghép lại theo cách mới thì "Đặt lại" rồi chạy lại (các dòng đã đọc được dùng lại, không đọc lại). Thêm hai việc nữa:

- **Rút gọn dòng dịch**: sau khi đọc thử, dòng nào cần tăng tốc quá 1,3 lần được nhờ **DeepSeek** (qua trang web chat, cần bật ở trang AI dịch) viết lại ngắn hơn theo số ký tự tối đa tính từ thời lượng, rồi chỉ đọc lại các dòng đó (tối đa 300 dòng mỗi ngôn ngữ, chỉnh bằng `DUB_FIT_MAX_LINES`; trước 14/11/2026 là 60). Chỉ nhận bản đọc lại nếu thật sự ngắn hơn. Bản đã rút gọn được lưu cạnh video nên lần chạy lại không phải làm lại; phụ đề cũng theo bản rút gọn. Chưa bật DeepSeek thì bỏ qua bước này (không dùng Claude CLI hay API key cho việc này); DeepSeek lỗi thì giữ bản cũ và ghi chú trong kết quả. Tắt hẳn bằng `DUB_FIT=0`. Đoạn thoại quá dày vẫn phải nén riêng vài dòng thì kết quả ghi cảnh báo "N/M dòng vẫn phải đọc nhanh hơn 1,2 lần (nhanh nhất X lần)...". `DUB_TOC_DO_SAN` (1 tới 1,4, mặc định 1 = tắt) đặt tốc độ sàn cho mọi dòng.
- **Co giãn bằng rubberband**: phần còn phải tăng tốc (và tốc độ đọc +/-% của giọng VieNeu) dùng bộ lọc `rubberband` của ffmpeg (giữ giọng tự nhiên hơn `atempo`, thêm khoảng 75 ms mỗi dòng cần tăng tốc) nếu ffmpeg có; không có hoặc đặt `DUB_STRETCH=atempo` thì dùng `atempo` như trước.

## Đọc chữ in trên hình (OCR phụ đề cứng, qua DeepSeek)

Video không có lời hoặc lời không đáng tin nhưng có phụ đề in sẵn (Douyin, Bilibili...): ở tab Quy trình, mục **Video gốc**, tick "Video gốc đã có phụ đề in trên hình" rồi "Lấy lời từ chữ in trên hình thay vì nghe giọng (qua DeepSeek)" và chọn chữ nằm ở dưới, giữa hay trên. Cần đăng nhập và bật DeepSeek ở trang AI dịch. Cách làm (`phu_de/services/doc_chu.py`): lấy mẫu một khung hình mỗi giây, chỉ cắt dải hình nơi phụ đề nằm, bỏ khung trống và khung trùng, xếp 4 dải dọc trong một ảnh rồi dán tối đa 8 ảnh (32 khung) vào một cuộc trò chuyện DeepSeek mỗi lần hỏi; chữ được gộp thành các dòng phụ đề có mốc thời gian (mốc lấy từ vị trí khung nên lệch tối đa khoảng 1 giây). Đo thật: video thử 21 giây có 7 câu tiếng Trung đọc đúng cả 7 trong 12 giây (một lần hỏi). Kết quả **luôn dừng ở bước Duyệt phụ đề gốc** dù bạn không tick "Dừng để duyệt", vì chữ có thể sai hoặc dính tên kênh, logo; duyệt xong mới dịch và lồng tiếng, và lời được lưu cạnh video như mọi lời gốc khác. Chưa có trong quy trình theo lịch (cần người duyệt).

## Meta AI qua trang web (thử nghiệm)

Trang **AI dịch** có thẻ "Meta AI (thử nghiệm, tài khoản web)": đăng nhập meta.ai một lần bằng cửa sổ riêng (hồ sơ `data/login/meta-web/`, nên dùng tài khoản phụ) rồi bấm **Kiểm tra** để xem trang có nhận file video không (hiện kiểu file của ô chọn file). Mục đích là đo xem gửi mp4 cho Meta AI để lấy chữ gốc có nhanh và chính xác hơn đọc chữ trên hình (OCR qua DeepSeek) hoặc nhận dạng giọng nói tại máy không; chưa nối vào quy trình nào. Cùng cách với DeepSeek và Gemini: điều khiển trình duyệt thật, không lưu hay gửi token ra ngoài, không giả User-Agent (`ai/services/meta_web.py`, `/api/meta`).

### Lấy lời gốc: Meta AI nghe đứng đầu (14/11/2026)

Khi quy trình cần lời gốc của một video (không có phụ đề sẵn), AutoReup NGHE theo thứ tự **Meta AI → Grok → Qwen → nhận dạng giọng nói tại máy (nếu bật) → DeepSeek (ngoại lệ cuối)**; nguồn nào lỗi, không phản hồi hoặc chưa đăng nhập thì tự chuyển xuống nguồn sau. Các công tắc nằm ở trang **AI dịch**, tab "Lấy lời từ video" (`data/loi_goc.json`).

- **Meta AI (đứng đầu, mặc định bật, cần đăng nhập Meta AI):** server tạo **bản nhẹ** = hình đen + tiếng AAC 32 kbps mono 16 kHz (luôn dùng bản nhẹ, không gửi nguyên video gốc nữa), tải lên Meta AI và hỏi từng câu kèm mốc giây. Meta AI **chỉ chép lời, không dịch** (bước dịch của quy trình lo); mốc giây Meta AI trả thô nên được kéo về điểm tiếng nói bắt đầu thật trong sóng âm như Grok/Qwen. Video dài quá 1 giờ thì bỏ qua Meta AI, đi thẳng sang Grok. Đã đo: video 75 phút cho bản nhẹ ~19 MB, tạo trong ~19 giây; 4 phút đầu Meta AI trả lời sau 44 đến 53 giây và giống lời Qwen 95% ở 32 kbps (90% ở 16 kbps).
- **Grok rồi Qwen (mặc định bật):** Qwen nghe thay khi Grok lỗi, hết lượt hoặc chưa đăng nhập (cùng công tắc với Grok).
- **DeepSeek (ngoại lệ cuối, mặc định bật):** chỉ khi mọi nguồn nghe đều không ra lời, video CÓ phụ đề in trên hình và DeepSeek đã bật thì DeepSeek đọc chữ trên hình. DeepSeek không nghe được âm thanh nên video không có chữ in trên hình thì công tắc này không có tác dụng.
- Đã bỏ: ô "Lấy lời bằng cách gửi video cho Meta AI nghe (kèm sẵn bản dịch)" ở tab Quy trình và route `POST /api/library/{id}/meta-transcript` (cách cũ gửi nguyên video, Meta AI vừa nghe vừa dịch).

- **Biểu mẫu Quy trình tối giản bằng biểu tượng:** nhãn và nút ở mục "Ngôn ngữ và giọng đọc" chỉ còn biểu tượng (tên nằm ở tooltip khi rê chuột và ở `aria-label`): lưu/xoá mẫu, ngôn ngữ (một dòng tóm tắt kèm nút bút chì), thể loại dịch (kèm nút bánh răng "Đổi AI dịch", chuyển màu cảnh báo khi AI vừa lỗi), giọng nữ/nam (♀/♂, cả ở các ô chọn giọng và Cài đặt). Các đoạn giải thích dài thu thành biểu tượng (i) cạnh tuỳ chọn: rê chuột để xem nhanh, bấm để mở/đóng ngay dưới (thêm `data-tip` vào `.hint` để dùng). Các mục gập mở được nhiều mục cùng lúc.

## Nội dung (tab "Nội dung")

Quy trình sản xuất bài đăng chữ + ảnh cho từng **Page** (Facebook, YouTube, TikTok...): nhập chủ đề của Page, Claude lên kế hoạch, viết từng bài, rồi Gemini tạo ảnh minh hoạ. Bạn xem, sửa, duyệt rồi **đăng lên Page Facebook** ngay trong AutoReup (bằng tay, hoặc tự đăng đúng giờ nếu bật cho từng Page); với YouTube/TikTok thì sao chép chữ, tải ảnh rồi tự đăng.

Ba prompt chạy lần lượt (xem và sửa ở tab Prompt; prompt "0. Đề xuất Page" chỉ dùng khi nhập Page Facebook):

1. **Lập kế hoạch**: từ chủ đề Page, Claude lập `số ngày x số bài mỗi ngày` chủ đề (mặc định 3 ngày x 6 bài = 18 bài), mỗi bài có tiêu đề dự kiến, góc triển khai, dạng bài, mục tiêu. Kế hoạch mới tránh các chủ đề đã dùng gần đây; hai chủ đề quá giống nhau thì có cảnh báo.
2. **Viết bài**: viết đúng một chủ đề thành bài hoàn chỉnh (tiêu đề, nội dung, câu hỏi tương tác, hashtag). Mỗi lần viết và mỗi lần bạn sửa tay là một phiên bản, khôi phục được.
3. **Tạo ảnh**: từ tiêu đề và nội dung bài, Gemini tạo một ảnh minh hoạ (tỉ lệ mặc định 4:5); Gemini lỗi hoặc hết hạn mức thì Meta AI làm phụ. Tạo lại được nhiều lần, giữ các ảnh cũ để chọn.

**Các tab**

- **Bài viết**: chọn Page và kế hoạch, bài xếp theo ngày với giờ đăng dự kiến, lọc theo trạng thái (chưa viết, đã viết, đã duyệt, đã đăng, lỗi, thiếu ảnh...), tìm theo mã/chủ đề/nội dung, chọn nhiều bài để viết hoặc tạo ảnh hàng loạt, xuất kế hoạch kèm nội dung ra CSV. Bấm một bài để mở khung chi tiết: sửa chủ đề, góc triển khai, tiêu đề, nội dung, hashtag; Viết/Viết lại; Duyệt; Đã đăng; Bỏ qua; xem prompt sẽ gửi; sao chép bài; tải ảnh; mở cuộc trò chuyện Claude đã viết bài đó.
- **Page**: thẻ cho từng Page (chủ đề, đối tượng, giọng văn, nền tảng, số ngày, số bài mỗi ngày, khung giờ đăng) và ba công tắc: Tự lập kế hoạch, Tự viết bài, Tự tạo ảnh. Lưu trữ để ẩn Page mà giữ dữ liệu; Xoá thì mất hết bài và ảnh.
- **Prompt**: sửa ba mẫu, chèn biến như `{{TEN_PAGE}}`, `{{CHU_DE_BAI}}`, đặt lại mặc định. Phần định dạng trả lời được AutoReup giữ cố định để đọc được kết quả.
- **Kết nối & lịch**: đăng nhập Claude một lần (cửa sổ riêng, nên dùng tài khoản phụ), Kiểm tra, bật "Dùng để viết nội dung"; xem AI tạo ảnh đang dùng (cấu hình ở trang AI dịch); Tạm dừng lịch hoặc Quét ngay.
- **Nhật ký**: các lần chạy (lập kế hoạch, viết bài, tạo ảnh), nguồn (lịch hay bấm tay), kết quả, thời gian; huỷ được việc đang chờ.

**Kiểu bài ngắn hài hước** (chọn ở form Page, ô **Kiểu bài**): thay vì bài dài, mỗi bài là một tình huống gây cười ngắn: chữ bài đăng chỉ 1 đến 3 dòng kèm hashtag, ảnh có **nhân vật** và **phụ đề** là câu chốt gây cười. Ô **Nhân vật cố định** mô tả nhân vật chính của Page (ví dụ "chú mèo cam mập, đeo kính tròn, hay ngáp") để các ảnh đồng nhất với nhau; nên mô tả kỹ. Kiểu này có bộ prompt riêng (tab Prompt, mục "Ngắn hài hước"): kế hoạch là các tình huống gây cười (tránh chủ đề nhạy cảm, nhân vật có bản quyền và người thật), bài viết gồm chữ bài đăng, câu **phụ đề** (tối đa 12 từ) và **cảnh** để vẽ ảnh.

- **Phụ đề do AI vẽ luôn trên ảnh** (mặc định): một bước, nhưng AI tạo ảnh thỉnh thoảng vẽ sai dấu tiếng Việt, nên hãy xem kỹ từng ảnh trước khi duyệt.
- **Phụ đề do AutoReup vẽ** (ô "Phụ đề trên ảnh do ai vẽ?"): AI chỉ vẽ nhân vật và cảnh, không có chữ; AutoReup vẽ phụ đề kiểu phụ đề phim (chữ trắng viền đen) bằng font đủ dấu nên chữ luôn đúng. Trong khung bài, sửa câu phụ đề rồi bấm **Vẽ lại phụ đề** (nhanh, không dùng AI, ảnh cũ vẫn còn). Gặp AI hay vẽ sai dấu thì đổi Page sang chế độ này rồi tạo lại ảnh.

Đổi kiểu bài của Page chỉ áp dụng cho kế hoạch lập sau đó; bài của kế hoạch cũ giữ kiểu cũ.

**Cuộc trò chuyện riêng của từng Page**: mỗi Page có MỘT cuộc trò chuyện riêng với mỗi AI (Claude, ChatGPT dự phòng, Gemini tạo ảnh), dùng lại cho mọi lần gọi thay vì mở cuộc mới mỗi lần. Lợi ích: AI nhớ ngữ cảnh của Page (kế hoạch, bài đã viết, nhân vật) và trên claude.ai / chatgpt.com / gemini không xuất hiện hàng loạt cuộc trò chuyện mới liên tục (dễ bị coi là spam). Thẻ Page hiện link từng cuộc và số lượt đã dùng; bấm **Mở cuộc mới** để bỏ cuộc đã nhớ (lần gọi sau mở cuộc mới, cuộc cũ vẫn còn trên trang của AI). Mỗi cuộc dùng tối đa 40 lượt (Gemini ảnh: 20) rồi tự mở cuộc mới thay thế. Tắt bằng ô "Dùng cuộc trò chuyện riêng của Page này với AI" trong form Page. Meta AI dự phòng vẫn mở cuộc mới mỗi lần.

**Thiết lập riêng từng Page** (mỗi Page một bộ, không ảnh hưởng Page khác):

- **Phong cách hài / giọng văn** (form Page, ô "Phong cách hài / giọng văn của Page này"): ví dụ "châm biếm nhẹ chuyện công sở, tự trào, câu chốt bất ngờ". Tự nối vào prompt Kế hoạch và Viết bài của kiểu ngắn hài hước.
- **Ảnh mẫu nhân vật** (form Page, bấm Sửa Page rồi Chọn ảnh; Page mới thì lưu trước): ảnh được đính kèm cho Gemini (hoặc Meta AI khi Gemini lỗi) mỗi lần tạo ảnh để nhân vật giống nhau giữa các bài; mô tả chữ ở ô Nhân vật vẫn được kèm thêm. Chỉ dùng cho bài kiểu ngắn hài hước. Tải lên là lưu ngay; ảnh được thu nhỏ còn tối đa 1280 px.
- **Prompt riêng** (tab Prompt, ô "Áp dụng cho"): chọn một Page rồi sửa và bấm **Lưu bản riêng cho Page**; chỉ Page đó dùng bản này, Page khác và mẫu chung giữ nguyên. Page chưa có bản riêng dùng mẫu chung. Dấu • ở tên loại prompt cho biết Page đã có bản riêng loại đó; **Bỏ bản riêng** để quay về mẫu chung. Prompt "Đề xuất Page" luôn là mẫu chung.

**Nhập Page Facebook từ Nơi đăng**: ở tab **Page**, bấm **Nhập Page Facebook** để chọn các Page Facebook bạn đã lưu và đăng nhập ở mục Nơi đăng của Lịch (Chỉnh sửa → Đăng bằng trình duyệt). Chỉ hiện Page (không phải tài khoản cá nhân) và chỉ nhập được khi Facebook đã đăng nhập. Mỗi Page chỉ nhập một lần; ô gợi ý (tuỳ chọn) giúp AI hiểu đúng Page, ví dụ "quán cà phê trứng ở phố cổ". Nếu để bật "Nhờ Claude đề xuất", Claude đề xuất **chủ đề, đối tượng, giọng văn và 4 đến 6 trụ cột nội dung** rồi lưu vào Page (mỗi Page khoảng 1 phút). Claude **không xem được trang Facebook thật**, chỉ suy ra từ tên Page và gợi ý của bạn, nên thẻ Page hiện nhãn "AI đề xuất từ tên Page, chưa xem trang thật" cho tới khi bạn bấm **Xác nhận** hoặc sửa và lưu. Bấm **Đề xuất lại** để AI làm lại (ghi đè các ô đó). Page chưa có chủ đề thì chưa lập được kế hoạch. Ở tab **Kết nối & lịch** có công tắc **tự thêm Page Facebook mới** từ Nơi đăng (mặc định tắt, cần Claude đang bật); Page bạn đã xoá sẽ không bị tự tạo lại.

**Đăng lên Page Facebook** (cần Page đã liên kết Facebook từ Nơi đăng và Facebook đang đăng nhập): trong khung bài có khối **Đăng lên Facebook**. Đăng công khai không thu hồi được nên có nhiều lớp chặn:

- **Chạy thử đăng:** mở trình soạn bài của Facebook, điền chữ và ảnh rồi **dừng trước nút Đăng** (không đăng gì), kèm ảnh chụp để xem. Không cần duyệt bài.
- **Đăng lên Facebook:** chỉ bài **đã duyệt**, có ảnh. Luôn hỏi xác nhận ("Đăng công khai").
- **Tự đăng** (công tắc trên thẻ Page, mặc định tắt): chỉ bật được khi Page đã chạy thử thành công ít nhất một bài. Bật rồi, đúng giờ đăng dự kiến AutoReup tự đăng các bài **đã duyệt** (trễ không quá 6 giờ, mỗi lần một bài). Bài chưa duyệt không bao giờ tự lên.
- **Cả bài CHƯA duyệt** (công tắc nguy hiểm, chỉ bật khi Tự đăng đang bật): cho phép tự đăng cả bài đã viết mà chưa ai đọc lại. AI có thể sai số liệu hoặc giọng văn; chỉ bật khi bạn tin chất lượng bài.
- **Không bao giờ tự đăng lại:** nếu lỗi xảy ra sau khi đã bấm Đăng thì bài có thể đã lên, bài hiện "Kiểm tra Facebook" và chờ bạn xác nhận "Đã lên rồi" hoặc "Chưa lên, cho đăng lại". Lỗi trước khi bấm Đăng thì chờ bạn bấm lại (lịch không tự thử lại).

Chưa có: nhãn "nội dung do AI tạo" cho Page Facebook, đăng lên YouTube/TikTok.

**Trạng thái bài**: Chưa viết → Đang viết → Đã viết → Đã duyệt → Đã đăng (cộng Bỏ qua, Lỗi). Trạng thái ảnh tách riêng (Chưa có ảnh, Đang tạo, Có ảnh, Ảnh lỗi, Không dùng ảnh), nên ảnh lỗi không làm hỏng bài.

**Lịch tự động** (mặc định tắt, bật theo từng Page; chỉ chạy khi AutoReup đang mở): tự lập kế hoạch mới khi ngày mai chưa có bài (sau giờ đã đặt, mặc định 05:00), tự viết bài trước giờ đăng dự kiến (mặc định 90 phút), tự tạo ảnh cho bài đã viết. Lỗi thì thử lại tối đa 3 lần, giãn 10, 30, 60 phút; Claude hết lượt hoặc Gemini hết hạn mức thì nghỉ rồi thử lại, không tính vào số lần lỗi.

**ChatGPT dự phòng khi Claude hết lượt**: ở tab **Kết nối & lịch**, thẻ ChatGPT: đăng nhập một lần (cửa sổ riêng, nên dùng tài khoản phụ), Kiểm tra, rồi bật **Dùng làm dự phòng**. Từ đó, khi Claude báo hết lượt nhắn (hoặc đang nghỉ vì hết lượt), AutoReup tự chuyển việc viết sang ChatGPT; Claude dùng được lại thì quay về Claude. Chỉ chuyển khi **hết lượt**: lỗi khác của Claude vẫn được báo, không âm thầm đổi AI. Cả hai cùng hết lượt thì chờ rồi thử lại (không tính là lỗi). Bài và kế hoạch do ChatGPT viết có ghi "viết bởi ChatGPT". ChatGPT cho chat ẩn danh nên AutoReup chỉ nhận khi bạn đã đăng nhập.

**Lưu ý**: mỗi lần viết hoặc lập kế hoạch mở một cuộc trò chuyện mới trên claude.ai (hoặc chatgpt.com), nên lịch sử tài khoản Claude sẽ có nhiều cuộc (xoá bớt trên claude.ai). Chữ do Claude viết là nội dung AI: hãy đọc lại, đặc biệt các số liệu, trước khi đăng. Dữ liệu ở `data/noi_dung.db` và `data/noi_dung/anh/` (không đồng bộ Firebase; sao lưu bằng cách chép hai chỗ này).
