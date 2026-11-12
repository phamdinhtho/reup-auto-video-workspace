# Lộ trình tối ưu thời gian Quy trình chuẩn

Kế hoạch chỉnh sửa để rút ngắn thời gian xử lý một video dài và hiển thị thời gian cho đúng. Soạn 12/11/2026 từ số liệu thật của một lần chạy; **chưa làm hạng mục nào**, mỗi hạng mục cần người dùng duyệt trước khi sửa code. Việc đã cân nhắc nhưng hoãn nằm ở [chua-lam.md](chua-lam.md), cách các công đoạn nối nhau ở [quy-trinh-chuan.md](quy-trinh-chuan.md).

## 1. Số liệu gốc

Video Bilibili 75,3 phút (4516 giây), quy trình dịch sang tiếng Việt, lồng tiếng giọng Adam bựa, in phụ đề mới, che chữ ở 2 góc, ghép ảnh bìa AI. Lấy từ `GET /api/tang/ket-qua/{mã}`, chạy 13:01 đến 14:56 ngày 12/11/2026. Máy i3-10100.

Đường găng (các bước nối tiếp nhau, thời gian thật):

| Công đoạn | Bắt đầu | Mất | Tỉ lệ thời gian thật | Chi tiết đáng chú ý |
|---|---|---|---|---|
| Lời gốc (đọc chữ trên hình) | 13:01:29 | 18p43s | 16,4% | dò vị trí 3p19s, Grok 7p46s, sửa lỗi OCR 6p27s |
| Dịch | 13:21:07 | 8p13s | 7,2% | dịch nháp 5p30s, chờ chat không phản hồi 2p16s |
| Lồng tiếng và trộn âm | 13:29:20 | 40p12s | 35,2% | **đọc giọng 33p20s**, chuẩn hoá âm lượng 4p58s |
| Dựng video | 14:09:32 | 22p52s | 20,0% | mã hoá ffmpeg 22p22s |
| Chỉnh sửa tự động (ffmpeg) | 14:32:24 | 23p12s | 20,3% | mã hoá lần hai |
| Kiểm tra, lưu, ảnh bìa AI | 14:55:37 | ~1 phút | ~0,9% | |

Tổng thời gian thật 114 phút. **Hai lần mã hoá video (dựng + chỉnh sửa) chiếm 46 phút, 40%**; đọc giọng chiếm 35%.

Không nằm trên đường găng: dò chữ ở các góc (8p02s) chạy trên video gốc lúc 13:21 đến 13:29, xong hẳn trước khi đọc giọng kết thúc (14:09) một giờ.

## 2. Sửa lại hai nhận định sai

Một bản phân tích đã đưa ra (dựa trên ảnh chụp trang Kết quả video) có hai điểm sai, ghi lại để khỏi lặp:

1. **"Bước chỉnh sửa tự động có khoảng 63 phút không rõ đi đâu" là sai.** 94p29s là thời gian từ lúc bước con đầu tiên (dò góc, 13:21:07) bắt đầu tới lúc bước con cuối (ffmpeg, 14:55:36) xong. Khoảng 63 phút ở giữa chính là đọc giọng (40p12s) cộng dựng video (22p52s), tổng 63p04s: kết quả dò chờ sẵn trong lúc các bước kia chạy. Không có thời gian chết.
2. **"Nên chạy dò chữ ở các góc song song" là đã có.** Nhãn "(video gốc, chạy song song)" nói đúng việc đó (`_bat_dau_quet_truoc`, xem `backend/CLAUDE.md`). Dời nó lên sớm hơn cũng không có lợi vì nó đã nằm ngoài đường găng, còn chạy chung với bước dò vị trí phụ đề sẽ tranh CPU.

Hai điểm đúng: mã hoá hai lần (mục B1) và nguy cơ thứ tự khung hình / phụ đề (mục B4).

## 3. Lộ trình

Thứ tự theo lợi ích trên rủi ro. Ước tính phút là cho video 75 phút như trên và **chưa đo**, trừ khi ghi khác.

### Giai đoạn A: hiển thị đúng thời gian (không đổi cách chạy, rủi ro thấp)

**A1. Thẻ "Chỉnh sửa tự động" và nhãn "Chậm nhất" đang sai. ĐÃ LÀM 12/11/2026.**
- Hiện tượng: thẻ ghi 94p29s, 51% tổng, nhãn "Chậm nhất"; thực tế công việc của nó là 31p15s (dò 8p02s + ffmpeg 23p12s), và công đoạn chậm nhất thật là lồng tiếng (40p12s).
- Nguyên nhân: `quy_trinh._thoi_gian_theo_cong_doan` lấy "từ lúc bước con đầu bắt đầu tới lúc bước con cuối xong"; `ket-qua.js` cộng `seconds` của mọi thẻ (185 phút) làm mẫu số và chọn thẻ chậm nhất theo `seconds`.
- **Đã làm, khác kế hoạch ban đầu ở hai chỗ:**
  1. **Không đổi nghĩa của `seconds`/`started`**: `san_sang._tong_giay` dùng chúng làm KHOẢNG thời gian để lấy hợp ra tổng thời gian thật. Rút `seconds` của thẻ chỉnh sửa xuống 31 phút thì khoảng của nó chỉ phủ 13:21 đến 13:52 chứ không tới 14:55, và tổng sẽ tụt từ 114 xuống khoảng 91 phút. Thay vào đó thêm hai trường mới ở bản ghi công đoạn và ở kết quả của `describe`: `work` (giây làm việc thật = hợp các khoảng của bước con) và `overlap` (phần làm việc trùng với công đoạn khác, chỉ lưu khi > 0). Tính bằng `quy_trinh_chuan.giay_lam_va_chong`, ghi bằng `_mark(..., work_by=)` ở mọi chỗ đã ghi `timing_by`; đường video đang chạy (`san_sang._ap_truc_tiep`) tính cùng cách (bước đang chạy tính tới bây giờ).
  2. **Mẫu số của phần trăm là tổng `work` của các thẻ, không phải `tong_giay`**: các thẻ cộng lại (122 phút) lớn hơn thời gian thật (114 phút) đúng bằng phần chạy chồng (8 phút dò chữ), nên chia cho `tong_giay` thì các thanh cộng quá 100%. Giao diện (`kqGiayLam`) hiện "Mất X · N% tổng" theo `work`, nhãn "Chậm nhất" theo `work`, thêm "· Y chạy chồng với bước khác" khi `overlap` ≥ 5 giây, và ở đầu khung ghi "Tổng thời gian: 114p06s · các bước cộng lại 122p08s vì có bước chạy chồng nhau" khi hai số lệch từ 60 giây.
- **Bản ghi cũ** (như video đã chạy, không có `work`): `describe` lấy `min(tổng giây các bước con, seconds)`; thẻ chỉnh sửa của video này ra đúng 1874,5 giây ngay, không phải chạy lại. Chưa có `overlap` cho bản ghi cũ (bước con đã lưu không còn mốc bắt đầu), chỉ có dòng cộng lại ở đầu khung.
- Kết quả đo lại trên video 75 phút (dữ liệu thật, không chạy lại): lồng tiếng 33% (Chậm nhất), chỉnh sửa 26%, dựng 19%, lời gốc 15%, dịch 7%.
- Test: `ThoiGianBuocTest` (3 test: tính làm việc/chồng, ghi bền và tổng vẫn theo khoảng, bản ghi cũ), `TienDoTrucTiepTest` (1 test), cả file 94 test đạt; trang kiểm bằng Chrome headless riêng trên dữ liệu thật, không lỗi JS.
- Lợi ích: 0 phút; số liệu để quyết định các giai đoạn sau không bị lệch.

### Giai đoạn B: rút ngắn đường găng

**B1. Gộp hai lần mã hoá của dựng video và chỉnh sửa tự động (lớn nhất, ước tính tiết kiệm 18 đến 22 phút, khoảng 18%).**
- Hiện tại: `long_tieng` mã hoá `dub.mp4` (che phụ đề gốc, in phụ đề mới, tiếng lồng) rồi `_auto_edit` giải mã và mã hoá lại để che góc, cắt, logo, đổi khung (long_tieng.py:1104 và :1441). Hai lần đều tốc độ khoảng 3,2 đến 3,4 lần thời gian thật.
- Hướng A (gọn nhất về logic): khi có `auto_edit`, dựng một lệnh duy nhất bằng chính `_build_ffmpeg` (thứ tự đã đúng: che chữ → cắt khung → đổi khung → phụ đề → logo/watermark) với tiếng lồng là đầu vào âm thanh; bỏ `dub.mp4` trung gian.
- Hướng B (ít rủi ro hơn, tiết kiệm ít hơn): giữ hai bước nhưng bản trung gian dùng cấu hình nhanh, chất lượng cao (ví dụ `-preset ultrafast -crf 14`), bản cuối mới mã hoá chất lượng thật. **Chỉ đáng làm nếu đo được nhanh hơn rõ rệt:** MEMORY.md ghi nút thắt là giải mã HEVC trên CPU chứ không phải bộ mã hoá, nên preset nhanh hơn có thể gần như không giúp. Đo trước bằng đoạn 5 phút của video này.
- Phải xử lý nếu chọn hướng A:
  - bộ nhớ đệm `rkey` (bản dựng, `RENDER_VERSION`) và `ekey` (`_edit_key`) hiện tách nhau, đổi tuỳ chọn chỉnh sửa chỉ làm lại 23 phút; gộp thì đổi tuỳ chọn chỉnh sửa làm lại cả phần dựng (khoảng 25 đến 28 phút). Cần chốt đánh đổi này với người dùng.
  - công đoạn `render` và `edit` trong `quy_trinh_chuan.STAGES` đang là hai dòng với chữ ký riêng; hoặc giữ hai dòng nhưng cùng một lệnh ffmpeg ghi cả hai, hoặc gộp thành một công đoạn (cần ghi chú migration vì mã công đoạn đã lưu không được đổi tên).
  - Việc che vùng theo vật thể (`chuan_bi_vung_dong`, OpenCV) vẫn là bước riêng chạy trước ffmpeg, không gộp được.
  - Che chữ theo nội dung đã chạy bằng mặt nạ ffmpeg thuần ("không mã hoá thêm lần nào"), nên không cản trở.
- Test: ffmpeg thật, so khung hình và tiếng với đường hai lần mã hoá trên video mẫu; QC thành phẩm (`_qc_video`) vẫn chạy.
- Quyết định cần người dùng: hướng A hay B, và có chấp nhận đổi tuỳ chọn chỉnh sửa phải dựng lại cả phần dựng không.

**B2. Vừa dịch vừa đọc giọng (ước tính tiết kiệm 3 đến 5 phút).**
- Dịch (8p13s) hiện xong hết rồi mới đọc giọng. MEMORY.md đã ghi "chưa làm: vừa dịch vừa đọc".
- Giới hạn thật: dịch dài có bước rà lại có thể sửa dòng đã dịch (`POLISH`), nên chỉ đọc được các lô đã rà xong; khoảng dịch nháp (5p30s) chưa dùng được. Vì vậy phần tiết kiệm chỉ là đoạn rà lại cộng phần chồng ở cuối, không phải 8 phút.
- Điều kiện làm: theo nguyên tắc "làm đến đâu lưu đến đó" ([luu-giua-chung.md](luu-giua-chung.md)): chỉ đọc lô SẠCH (đã rà xong), có điểm lưu từng lô, test "cắt ngang rồi chạy lại chỉ làm phần thiếu".
- Rủi ro: gây tranh chấp CPU giữa VieNeu (2 tiến trình, ~1 GB RAM mỗi cái) và trình duyệt dịch; đo trước.

**B3. Chuẩn hoá âm lượng 4p58s cho 75 phút tiếng (ước tính tiết kiệm tới 2 đến 3 phút, chưa chắc).**
- Xem `loudnorm` đang chạy một hay hai lượt, có đọc lại cả file wav lớn hay không. Chưa rõ nguyên nhân chậm; bước đầu chỉ là đo từng phần trong `_compose_track`.
- Giữ chuẩn -16 LUFS của thành phẩm (đã chốt), không đổi mục tiêu để lấy tốc độ.

### Giai đoạn C: kiểm tra đúng trước khi tối ưu thêm

**B4 (kiểm chứng). Thứ tự cắt khung và phụ đề. ĐÃ KIỂM 12/11/2026 — không có lỗi với cấu hình hiện tại.**
- Rủi ro nêu ra: phụ đề mới được in lên khung nguồn ở bước dựng; sau đó bước chỉnh sửa cắt khung hoặc đổi khung (`crop`, `format`). Nếu quy trình có cắt thì phụ đề bị cắt, dịch chỗ hoặc phóng theo hình.
- **Đã kiểm:** quy trình "Quy Trình - Thơ Phạm Review" KHÔNG bật `crop` và không đổi `format` (chỉ có logo góc trái trên + che mờ 2 góc trên), nên rủi ro không xảy ra. Trích 3 khung hình của thành phẩm thật (phút 5, 20, 50) qua `/api/library/{id}/file` và mở xem: phụ đề Việt nằm đúng đáy, nguyên vẹn, viền đen rõ; logo tròn đè lên vùng góc đã làm mờ (dấu kênh gốc biến mất); không sót chữ Trung ở góc.
- **Rủi ro vẫn TIỀM ẨN** cho quy trình nào sau này bật `crop`/`format` cùng in phụ đề: đường hai bước in phụ đề ở bước dựng (chưa qua `_build_ffmpeg` của chỉnh sửa) rồi mới cắt, nên phụ đề đã nằm trong điểm ảnh và sẽ bị cắt/phóng theo. B1 hướng A (một lệnh ffmpeg, thứ tự crop → phụ đề đã đúng sẵn trong `_build_ffmpeg`) sửa tận gốc; trước khi có B1 thì đừng bật cắt khung cùng in phụ đề ở quy trình dịch.

**C1. Giảm chờ vô ích ở đọc chữ và dịch (ước tính 2 đến 4 phút, không chắc).**
- Chờ chat ChatGPT không phản hồi 2p16s (thử lại 3/3) và Grok lỗi rồi chuyển DeepSeek: xem `READ_ATTEMPTS*`, ngân sách chờ, và nhật ký lỗi để biết là lỗi lặp lại hay ngẫu nhiên trước khi đổi ngưỡng. Mỗi lần giảm thời gian chờ có nguy cơ bỏ cuộc sớm khi trang chỉ chậm.

## 4. Việc không nên làm (đã có kết luận)

- Dời dò chữ ở góc lên sớm hơn: ngoài đường găng, không tiết kiệm gì (mục 2).
- `h264_qsv` và các kỹ thuật né nhận diện bản quyền: đã loại trong MEMORY.md.
- Tăng số tiến trình VieNeu quá 2 để nhanh hơn: đã đo 4 tiến trình chỉ nhanh hơn 2 khoảng 1,2 lần; chỉ xét lại nếu RAM rộng và người dùng yêu cầu.
- Dựng lại thứ tự "khung hình trước, phụ đề sau" bằng cách thêm bước thứ ba: tốn thêm một lần mã hoá, ngược mục tiêu.
- Thêm bước dừng chờ người duyệt vào luồng mặc định (đã chốt tự động hoàn toàn).

## 5. Thứ tự đề xuất và cách đo

1. **A1** (hiển thị đúng): **đã làm 12/11/2026**, mọi số đo sau dựa vào nó.
2. **B4** (xem thành phẩm thật): **đã kiểm 12/11/2026**, không có lỗi với cấu hình hiện tại; rủi ro chỉ tiềm ẩn khi quy trình bật cắt khung cùng in phụ đề (B1 hướng A sẽ sửa tận gốc).
3. **B1**: đo hướng B trước trên đoạn 5 phút; nếu không nhanh hơn thì làm hướng A.
4. **B3**, **B2**, **C1**: sau khi B1 xong, đo lại đường găng rồi mới chọn tiếp.

Cách đo lại sau mỗi bước: chạy lại cùng video (hoặc đoạn đại diện) trong bản app cách ly, lấy `GET /api/tang/ket-qua/{mã}`, so `tong_giay` và thời gian từng công đoạn với bảng ở mục 1. Mục tiêu tham khảo: từ 114 phút xuống khoảng 90 phút nếu B1 đạt; B2, B3, C1 cộng thêm tối đa vài phút mỗi cái.

**Trước khi sửa backend:** server `--reload` sẽ cắt ngang lần chạy đang diễn ra; kiểm `GET /api/activity` không có `runs` đang chạy, hoặc làm trong git worktree.
