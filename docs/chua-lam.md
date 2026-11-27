# Việc chưa làm

Danh sách những việc đã cân nhắc nhưng **chưa làm**, kèm lý do và điều kiện để làm lại. Cập nhật lần cuối 14/11/2026.

## OCR phụ đề cứng (lấy chữ in sẵn trên hình)

**Trạng thái:** hoãn, chưa viết dòng code nào.

**Lý do hoãn:** phần cứng hiện tại chưa đáp ứng. Máy chạy AutoReup là Intel i7 đời 2014; nhận dạng giọng nói bằng whisper `small` đã mất khoảng 60 giây cho một video 25 giây. OCR phải đọc hàng trăm khung hình nên sẽ còn nặng hơn, dễ chậm đến mức không dùng được.

**Số đo mới làm lý do trên cần xem lại (15/11/2026, máy hiện tại):** RapidOCR tại máy đọc một dải phụ đề 1920x215 trong ~0,6 giây (448 dải của video 1:14:42 mất 269 giây; lấy khung then chốt bằng ffmpeg 9,5 giây). Trên 126 cặp so sánh, RapidOCR đọc ĐÚNG chữ hơn Meta AI nghe (集装箱/鸡装箱, 塞班/塞单, 花里胡哨/花里胡少), nhưng có lỗi riêng (lẫn phồn thể 銷/緣, mất chữ, chuỗi vô nghĩa). Đọc trọn lời gốc cần ~1 đến 2 khung mỗi giây (4.500 đến 9.000 khung, 45 đến 90 phút cho video 75 phút; chỉ OCR khi dải phụ đề đổi thì ước ~15 đến 20 phút, CHƯA đo). Hiện OCR tại máy chỉ được dùng để CHỈNH GIỜ lời Meta AI (`phu_de/services/chinh_gio_ocr.py`), chưa làm nguồn lời gốc riêng.

**Mục đích:** video (nhất là Douyin, Bilibili) không có lời hoặc lời không đáng tin nhưng có phụ đề in sẵn. Cần lấy chữ đó thành các dòng phụ đề có mốc thời gian để đưa vào bước duyệt phụ đề, dịch và lồng tiếng như bình thường.

### Đã tìm hiểu API bên ngoài (kiểm tra 10/10/2026)

| Phương án | Đọc chữ in trên hình | Tiếng Trung | Kết luận |
|---|---|---|---|
| Google Video Intelligence (Text detection) | Có, trả mốc thời gian và khung chữ | Theo danh sách Cloud Vision | **Đã ngừng hỗ trợ từ 14/9/2026, tắt hẳn 14/9/2027**, Google khuyên chuyển sang Gemini. Không dùng |
| AWS Rekognition Video (`StartTextDetection`) | Có (khoảng 0,10 USD/phút, nguồn thứ ba) | **Không**: chỉ Anh, Ả Rập, Nga, Đức, Pháp, Ý, Bồ Đào Nha, Tây Ban Nha | Loại |
| Alibaba IMM / VOD "字幕提取" | **Không**: chỉ lấy luồng phụ đề có sẵn trong file, tài liệu ghi "不支持提取嵌入视频流图像中的字幕" | — | Loại (tên dễ gây hiểu nhầm) |
| Azure AI Video Indexer | Có OCR từ gói Basic | Chưa xác nhận | Chưa lấy được bảng giá, chưa rõ |
| Gemini API (đưa cả video) | Khả năng cao nhưng tài liệu **không nói chính thức**; lấy mẫu 1 khung/giây, hỏi theo mốc `MM:SS`, tính tiền theo token (~100 token/giây ở độ phân giải thấp) | Thường tốt | Ứng viên đám mây duy nhất hợp lý, cần thử chất lượng; cần API key |
| Apple Vision (qua gói `ocrmac`, chạy tại máy) | Có, đọc từng khung | **Có** (`zh-Hans`, `zh-Hant`) | Miễn phí, offline; chưa thử trên máy này |
| RapidOCR (mô hình PaddleOCR dạng ONNX) | Có | Có | Miễn phí, Apache 2.0; dự phòng, đa nền tảng |
| VideOCR, VideoSubFinder | Công cụ chuyên dụng | Có | Miễn phí, tham khảo cách dò vùng phụ đề và khử dòng trùng |

Kết luận: **không có API đám mây công khai nào phù hợp cho chữ Trung Quốc in trên hình**; hướng hợp lý là chạy tại máy.

### Hướng làm đã chốt khi làm lại

1. Dò dải phụ đề bằng `POST /api/edit/detect-regions` sẵn có (đã đoán được vùng chữ cứng ở rìa khung).
2. Lấy mẫu khung hình trong dải đó (khoảng 2 khung/giây) bằng ffmpeg, OCR bằng Apple Vision (`ocrmac`, import lười, chỉ macOS).
3. Gộp các dòng giống nhau liên tiếp thành dòng phụ đề `[bắt đầu, độ dài, chữ]`.
4. Đưa vào bước duyệt phụ đề (`wfrAsk`, công cụ `features/cue-tools.js`) rồi dịch và lồng tiếng như thường.

Nguồn lời gốc mới sẽ là một lựa chọn bên cạnh phụ đề YouTube và nhận dạng giọng nói (`POST /api/stt/jobs` tương tự).

### Cần làm trước khi bắt tay

- Thử nghiệm ngắn trên video có phụ đề tiếng Trung in sẵn: đo thời gian, độ chính xác (nhất là chữ trên nền hoạt hình, có bóng đổ) của Apple Vision và RapidOCR; kiểm tra `supportedRecognitionLanguages` trên máy.
- Chọn tần số lấy mẫu và cách gộp dòng trùng cho cân bằng giữa tốc độ và bỏ sót.
- Cân nhắc Gemini API như đường dự phòng cho máy yếu (cần khoá, dữ liệu rời khỏi máy).

### Điều kiện để mở lại

Có máy mạnh hơn (hoặc đồng ý dùng dịch vụ đám mây có tính phí), rồi chạy thử nghiệm ở trên.

### Ý tưởng mới (16/10/2026, người dùng đề xuất): đưa khung hình cho AI web chat đọc chữ

Thay vì chạy OCR tại máy (nặng với phần cứng cũ), lấy các khung hình có chữ rồi gửi vào MỘT phiên chat trên web (DeepSeek, hoặc Gemini web đã có sẵn cơ chế dán ảnh ở `ai/services/gemini_web.py`) để AI đọc chữ và trả về, giống cách đang dịch bằng `ai/services/chat_web.py`. Việc cần kiểm chứng trước khi làm:

- DeepSeek web có nhận ảnh và đọc đúng chữ Trung in trên hình không (`chat_web.py` hiện chỉ gửi chữ; cần thêm cách đính ảnh, dựa theo `gemini_web.py` dán ảnh bằng sự kiện `paste`). Gemini web nhận ảnh chắc chắn nhưng đã tốn hạn mức tạo ảnh của tài khoản.
- Số khung hình: không gửi từng khung. Lấy mẫu khoảng 1 khung/giây ở dải phụ đề (`POST /api/edit/detect-regions` đã dò vùng chữ), bỏ khung trùng chữ, ghép nhiều khung đã cắt vùng chữ thành một ảnh lưới có đánh số rồi hỏi một lần. Mốc thời gian lấy từ chỉ số khung (AI chỉ trả chữ theo số), không nhờ AI đoán giờ.
- Chữ trả về vẫn phải qua bước duyệt phụ đề gốc (có thể sai chữ, thiếu dòng), và hạn mức/lịch sử tài khoản chat sẽ đầy nếu chạy hàng loạt.
- Không giả UA hay che dấu hiệu tự động hoá để vượt chặn (đã chốt khi làm DeepSeek/Gemini web).

**ĐÃ LÀM (16/10/2026, xem docs/tinh-nang.md mục "Đọc chữ in trên hình").** Bản đã làm: chỉ dùng DeepSeek (Gemini chỉ để tạo ảnh bìa). **Đã làm cơ chế dán ảnh và đọc chữ:** `webchat.ask(..., images=[...])` dán từng ảnh vào ô chat bằng sự kiện `paste` rồi chờ trang tải xong (hết vòng tròn tiến độ trong ô ảnh), `webchat.ocr_images(images)` trả mỗi ảnh một chuỗi (nhiều dòng nối " / ", rỗng nếu không có chữ). Đã chạy thật: 3 ảnh (chữ Trung hai dòng, một dòng, ảnh trống) đọc đúng trong 8,8 giây. **Chưa làm:** lấy mẫu khung hình, cắt vùng phụ đề, ghép ảnh lưới, gộp thành dòng phụ đề có mốc thời gian, nối vào bước duyệt phụ đề; chờ người dùng bảo.

## Các việc còn lại khác

- **Mở SQLModel sang các DB còn lại (`autoreup.db`, `noi_dung.db`):** thí điểm 14/11/2026 chỉ làm ở `lich_tang.db` (kết quả đo và bẫy ở `docs/memory/csdl-va-ba-tang.md`), chưa mở rộng vì chưa rõ có đáng. Vướng mắc khi làm: `noi_dung.db` có `MIGRATIONS` + `PRAGMA user_version` mà SQLModel không thay được (cần thêm Alembic); `autoreup.db` giữ bản ghi JSON với cột lọc sinh riêng nên mô hình bảng lợi ít; lược đồ phải khớp TỪNG CỘT với file người dùng đang có (kiểu cột, mặc định, chỉ mục); mỗi lần khởi động tốn thêm thời gian nạp SQLAlchemy. Làm lại khi: người dùng thấy thí điểm đáng và muốn mở thêm từng DB một, bắt đầu từ `noi_dung.db` sau khi quyết định chuyện migration.
- **Danh sách video của kênh Douyin:** yt-dlp không có extractor trang cá nhân Douyin, có thể phải tự xử lý chữ ký yêu cầu của Douyin; rủi ro cao, cần thử nghiệm trước.
- **Nhạc nền và trộn tiếng gốc** cho Quy trình 2 (ghép tiếng vào video khác) và khung lồng tiếng ở trang Tải video (hiện chỉ có ở Quy trình 1; backend `long_tieng._mix_bed` dùng lại được).
- **Crawl và Lịch cho kênh Bilibili:** vẫn chỉ lấy 30 video mới nhất (`recArchivesByKeywords`). Danh sách ở trang Kênh đã lưu đã đi hết kênh nhờ API có ký wbi (`video_kenh_bilibili.trang_video`, đã đo 28/10/2026); nối crawl vào cùng hàm đó (và cho crawl theo thứ tự lượt xem/năm) là bước tiếp theo nếu cần, nhớ giữ giãn cách vì gọi dồn vẫn có thể bị chặn tạm vài chục phút.
- **Kuaishou:** đã whitelist nhưng yt-dlp không có extractor nên chưa phân tích được.
- **Watermark chữ** chỉ áp ở xuất mp4 từ trình chỉnh sửa, quy trình lồng tiếng tự động chưa tự gắn.

## Tab Nội dung: đăng bài và kiểm tra trên trang thật

**Trạng thái:** tab Nội dung (kế hoạch, viết bằng Claude, ảnh bằng Gemini/Meta) đã có, nhưng còn các việc sau chưa làm.

- **Đăng bài lên YouTube/TikTok hoặc gửi sang Studio:** chưa có (chỉ có đăng lên Page Facebook, 05/11/2026). Làm lại khi người dùng yêu cầu. **Đăng từ tab Nội dung chưa chạy thật** (bộ đăng đã chạy thật ở Quy trình 4 ngày 02/11; từ tab Nội dung mới có test giả lập và thử giao diện): cần một lần Chạy thử đăng có người xem ảnh chụp, rồi mới nên bật Tự đăng. Nhãn "nội dung do AI tạo" cho Page Facebook cũng chưa có.
- **Kiểm trên trang thật:** bộ chọn của claude.ai đã chạy thật một lần (đề xuất chủ đề Page, 05/11/2026) nhưng kế hoạch 18 bài và viết bài chưa; đường tạo ảnh TỪ CHỮ của Gemini/Meta chưa chạy với tài khoản thật (chỉ có test giả lập); cần một lần chạy có đăng nhập, xem ảnh chụp, rồi chỉnh bộ chọn nếu trang đổi.
- **Dọn cuộc trò chuyện cũ của Claude** (mỗi lượt để lại một cuộc), và đưa `data/noi_dung.db` vào sao lưu cấu hình.
- **Đề xuất Page chính xác hơn:** hiện Claude chỉ biết TÊN Page (và gợi ý người dùng gõ). Đọc mô tả, danh mục, vài bài gần đây của Page Facebook THẬT bằng trình duyệt đã đăng nhập (như `lay_thong_tin` đang đọc tên và logo) rồi đưa vào prompt đề xuất sẽ chính xác hơn, nhưng cần bộ chọn đã kiểm trên giao diện Facebook (chưa có). Tự lập kế hoạch ngay sau khi đề xuất cũng chưa làm.
- **Claude / ChatGPT / Grok khi trang đòi xác minh Cloudflare:** trình duyệt AutoReup điều khiển bị nhận ra nên có thể lặp xác minh; AutoReup chỉ báo rõ nguyên nhân (không né) và chờ người dùng bấm Đăng nhập lại rồi tick xác minh (đã thử được với ChatGPT 21/11/2026, xem `ai/services/cho_xac_minh.py`). Làm tiếp khi tick xác minh không còn giữ được nữa. Các hướng chính đáng chưa làm: dán kết quả thủ công (người dùng chạy prompt ở trình duyệt của mình rồi dán lại), hoặc gọi API chính thức bằng API key.
- **ChatGPT dự phòng:** đã chạy thật 05/11/2026 với việc đề xuất Page (18 giây). Chưa chạy thật với kế hoạch 18 bài và viết bài qua ChatGPT, và chưa gặp lúc Claude THẬT báo hết lượt rồi tự chuyển (đã mô phỏng bằng cách tắt Claude). Giao diện chatgpt.com không có nhãn `data-*`, nên việc đọc câu trả lời dựa vào cấu trúc trang và có thể hỏng khi chatgpt.com đổi giao diện (dùng `POST /api/noi-dung/chatgpt/chan-doan` để xem lại cấu trúc).
- **Kiểu bài ngắn hài hước chưa chạy thật** với Claude (kế hoạch tình huống, bài + phụ đề + cảnh) và Gemini/Meta (ảnh có nhân vật, phụ đề do AI vẽ có đúng dấu tiếng Việt không). Chưa kiểm được: AI có giữ nhân vật đồng nhất giữa các ảnh không (chỉ nhờ mô tả cố định), và có tránh nhân vật có bản quyền / chủ đề nhạy cảm không (chỉ dặn trong prompt).
- **Ảnh mẫu nhân vật chưa thử thật**: chưa biết Gemini / Meta AI có giữ đúng nhân vật khi đính ảnh mẫu kèm lời nhờ tạo ảnh mới không (có thể chúng chỉ "chỉnh sửa" ảnh mẫu thay vì vẽ cảnh mới). Cần chạy thật một bài và xem ảnh; nếu AI cứ trả lại gần như ảnh mẫu thì đổi lời dặn trong `soan_anh` hoặc bỏ đính kèm.
- **Prompt riêng theo Page** chỉ kiểm bằng test và giao diện, chưa có cách so sánh kết quả giữa mẫu chung và bản riêng.
- **Cuộc trò chuyện riêng của Page chưa chạy thật**: cần xem khi một cuộc đã có nhiều lượt, Claude / ChatGPT có đọc đúng câu trả lời mới không (đã làm theo mã lượt, mới chỉ test giả), và Gemini có coi prompt ảnh sau là yêu cầu mới hay chỉnh ảnh trước. Meta AI dự phòng chưa dùng cuộc riêng. Giới hạn lượt (40 / 40 / 20) là số đoán, chỉnh `dl.LUOT_TOI_DA` sau khi chạy thật.

## Tối ưu thời gian Quy trình chuẩn: hai hạng mục còn mở

Các hạng mục tối ưu A1, A2, B1, B2, B3 đã làm; số liệu gốc, mô hình CPU / chờ mạng và những việc không nên làm nằm ở [memory/toi-uu-quy-trinh.md](memory/toi-uu-quy-trinh.md). Còn hai việc, và mọi số tiết kiệm đều là ƯỚC TÍNH chưa đo trên video thật:

- **N1, dịch nháp song song với hiệu đính (~5 phút) đang TẮT mặc định** (27/11/2026 người dùng: "để sau"; cần khởi động lại AutoReup với `DUB_DICH_SOM=1` để thử) (`DUB_DICH_SOM=1` để bật; `ai/services/dich_som.py`). Mới kiểm bằng ChatGPT / DeepSeek giả. Điều kiện để bật mặc định: chạy MỘT video ngắn (~100 dòng, có phụ đề cứng) với trang chat thật, xem giai đoạn "đang dịch nháp nốt phần còn lại" ở bước Lời gốc và bước Dịch có ngắn lại, rồi theo dõi thêm vài video. Nối đuôi Grok → hiệu đính vẫn KHÔNG làm vì vướng `build_cues` (dòng gộp qua ranh giới lô) và quy tắc "đọc thiếu thì không `save_cues`".
- **C1, giảm chờ vô ích khi trang chat không phản hồi (~1 phút):** mới ghi SỐ GIÂY lần hỏi hỏng đã chờ (dòng tiến độ "đã chờ N giây"), CHƯA đổi `chatgpt_web.ASK_TIMEOUT` = 300 giây vì chưa phân biệt được trang treo với lô 30 dòng sinh chậm (rút ngắn nhầm sẽ cắt câu trả lời tốt rồi hỏi lại, tốn gấp đôi). Điều kiện để làm: gom vài video, so thời gian lần hỏng (đã có số liệu) với lần hỏi thành công rồi mới đổi ngưỡng.
