# Làm đến đâu lưu đến đó

Quy trình xử lý một video có nhiều việc dài (gọi AI hàng chục lần, ffmpeg cả chục phút). Nguyên tắc: **việc nào chia được thành các đơn vị độc lập và mỗi đơn vị tốn hạn mức AI hoặc nhiều phút
thì lưu từng đơn vị ngay khi xong**, để huỷ, lỗi, mất điện hay server khởi động lại giữa chừng không làm mất phần đã làm: lần chạy sau làm TIẾP phần còn thiếu. Việc nhỏ, hoặc không chia được
thì chỉ lưu kết quả cuối.

Ví dụ đã gặp (12/11/2026): bản dịch nháp 184 dòng chỉ nằm trong bộ nhớ, server khởi động lại thì thẻ "Dịch" quay về "Chưa làm" và phải dịch lại từ đầu.

## Khi nào nên lưu từng lô

Lưu từng lô khi đủ cả ba điều kiện:

1. **Đắt**: mỗi đơn vị tốn hạn mức/tiền (ChatGPT, DeepSeek, Gemini...) hoặc từ vài chục giây tới vài phút.
2. **Độc lập**: kết quả một đơn vị không phụ thuộc trạng thái chạy dở của đơn vị khác (hoặc phụ thuộc theo cách tính lại được từ phần đã lưu).
3. **Nhận ra được bằng nội dung**: có khoá (băm của đầu vào) để lần sau chỉ dùng lại đúng phần khớp, không bao giờ dùng nhầm kết quả của đầu vào khác.

Không lưu từng lô khi: không chia được (một tiến trình duy nhất), chạy tại máy trong thời gian ngắn, hoặc chia ra sẽ làm lệch kết quả ở chỗ nối.

## Bảng từng công đoạn

| Công đoạn | Việc dài | Lưu theo đơn vị? | Cách lưu | Lý do |
|---|---|---|---|---|
| Tải về Kho | tải file | Có (trong một lần chạy) | `.part`, nối tiếp bằng Range | Chưa giữ `.part` qua lần khởi động lại (việc của Kho, ghi ở `MEMORY.md`) |
| Lời gốc: bản đã lưu, phụ đề YouTube, Meta AI | một lượt | Lưu khi xong | `<tiêu đề>.cues.json` | Không chia được; Meta AI lưu ngay khi xong |
| Lời gốc: nghe giọng tại máy (whisper) | một tiến trình | Không | Lưu khi xong | whisper.cpp là một tiến trình, không chia được |
| **Lời gốc: đọc chữ trên hình (DeepSeek)** | nhiều lần hỏi, mỗi lần tối đa 32 ảnh | **Có, mỗi lần hỏi** | `.voice/ck/ocr.json`, khoá từng lần hỏi = băm các ảnh gửi đi | Đắt (hạn mức DeepSeek, vài chục giây tới vài phút mỗi lần); lần hỏi hỏng thì không lưu và lần sau thử lại đúng phần đó |
| **Lời gốc: hiệu đính chữ OCR (DeepSeek)** | nhiều lô | **Có, mỗi lô** | `.voice/ck/hieu_dinh.json`, khoá lô = băm các dòng gửi đi và ngữ cảnh | Như trên |
| Giọng nam/nữ | đo F0 từng dòng, vài giây | Lưu khi xong | `item["gender_detect"]` | Nhanh |
| **Dịch: ChatGPT, lời thoại dài (> 30 dòng)** | dịch nháp từng lô 30 dòng, rồi gom thuật ngữ và rà lại từng đoạn 60 dòng | **Có, mỗi lô nháp, bảng thuật ngữ và mỗi đoạn rà lại** | `<tiêu đề>.tr.json`, mục `partial` theo ngôn ngữ, khoá = băm lời gốc + cách dịch | Đắt nhất (hàng chục lượt ChatGPT). Lô rơi về trình dịch khác (bản kém) KHÔNG được lưu |
| **Dịch: trình dịch khác, nhiều lô 30 dòng** | từng lô, 3 luồng song song | **Có, mỗi lô tốt** | `.voice/ck/dich_<ngôn ngữ>.json`, khoá = băm lời gốc + cách dịch | Như trên; lô rơi về Google hay còn dòng nguyên văn thì không lưu |
| Dịch tên và mô tả | một lượt | Lưu khi xong | bộ nhớ đệm `meta_vi` | Một lượt |
| Lồng tiếng: đọc từng dòng | hàng trăm dòng TTS | Có, mỗi dòng (từ trước) | `.voice/lines/`, khoá = băm giọng, tốc độ, chữ | Đã đủ; ghép tiếng và trộn nhạc dựng lại nhanh từ các dòng |
| Nhiều ngôn ngữ | mỗi ngôn ngữ một bản | Có, mỗi ngôn ngữ xong (từ trước) | `done_langs` trong `job.json` | Đã đủ |
| Dựng video | một lệnh ffmpeg | Lưu khi xong | `.voice/render/dub.mp4` | Một tiến trình, không chia được |
| Chỉnh sửa tự động: dò chữ cần che (OCR tại máy) | tối đa khoảng 10 phút với video dài | Lưu khi xong | cache quét `che_chu/<băm>.json` | **Cố ý chưa chia**: chạy tại máy (không tốn hạn mức), tối đa vài phút; chia đoạn thì trạng thái dò (khung trước, chữ vừa thấy) bị cắt ở chỗ nối, dễ lệch vùng che. Nếu sau này đo thấy mất nhiều thì chia theo đoạn thời gian |
| Chỉnh sửa tự động: ffmpeg | một lệnh | Lưu khi xong | `.voice/render/edit.mp4` | Không chia được |
| Kiểm tra thành phẩm, Lưu thành phẩm | vài giây | — | — | Nhanh |
| Ảnh bìa mới (Gemini/Meta AI) | một lần tạo ảnh (khoảng 1 phút, tốn hạn mức) | Lưu ngay khi có ảnh | `thumb_vi_rel` | Một lượt, lưu ngay |
| Đăng bài | từng nơi đăng | Có, mỗi nơi (từ trước) | dấu `publish` | Đã đủ |

## Cách cài đặt

- **Chỗ lưu chung của Kho**: `kho.get_checkpoint(mã mục, tên việc, khoá) -> {mã đơn vị: kết quả}`, `save_checkpoint(...)`, `clear_checkpoint(...)`. File nằm trong `<tiêu đề>.voice/ck/<tên việc>.json` nên xoá cùng
  bản tiếng khi dọn/xoá/"Làm lại từ bước Lồng tiếng". Đổi `khoá` (đầu vào đổi) thì bản cũ không dùng nữa. Việc xong và kết quả cuối đã lưu nơi khác thì `clear_checkpoint`; việc xong nhưng thiếu
  (ví dụ OCR có lần hỏi hỏng) thì GIỮ lại để lần sau chỉ làm lại phần thiếu.
- **Bản dịch dở của ChatGPT** nằm cùng file với bản dịch xong (`.tr.json`, mục `partial`) vì có thêm trạng thái rà lại; `get_translation` không bao giờ đọc nó, `save_translation` xoá nó khi dịch xong.
- Hàm làm việc nhận tham số `nho = {"doc": ..., "ghi": ...}` (hoặc tương đương) chứ không tự gọi Kho: dễ thử, và chạy không có mục Kho (link, file tải lên) thì không lưu.
- **Chỉ lưu đơn vị SẠCH**: kết quả do trình dịch/đường dự phòng kém làm ra (Google thay cho ChatGPT, dòng giữ nguyên văn) không được lưu, nếu không lần sau sẽ coi là đã xong.
- Lỗi ghi file chỉ bỏ qua (việc dài vẫn chạy), không bao giờ làm hỏng việc chính.

## Thêm việc dài mới

1. Tự hỏi ba điều kiện ở trên. Không đủ thì chỉ lưu kết quả cuối.
2. Chia thành đơn vị, đặt mã đơn vị bằng băm nội dung đầu vào của đơn vị đó.
3. Dùng `get_checkpoint` đầu việc, `save_checkpoint` sau mỗi đơn vị xong, `clear_checkpoint` khi kết quả cuối đã lưu.
4. Viết test: cắt ngang giữa chừng rồi chạy lại phải chỉ làm phần còn thiếu, đổi đầu vào thì không dùng nhầm (xem `LamDenDauLuuDenDoTest`, `DiemLuuChungTest`, `test_doc_chu.py`, `test_hieu_dinh.py`).
