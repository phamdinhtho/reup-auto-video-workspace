# Lộ trình tối ưu thời gian Quy trình chuẩn

Kế hoạch rút ngắn thời gian xử lý một video dài. Soạn 12/11/2026 từ số liệu thật của MỘT lần chạy, viết lại cùng ngày theo mô hình tài nguyên (CPU / chờ mạng). **Mọi số tiết kiệm là ƯỚC TÍNH bằng suy luận, không chạy đo riêng** (người dùng chọn 12/11/2026); kiểm lại bằng lần chạy thật đầu tiên sau mỗi hạng mục (mục 6). Mỗi hạng mục cần người dùng duyệt trước khi sửa code. Việc hoãn ở [chua-lam.md](chua-lam.md), cách các công đoạn nối nhau ở [quy-trinh-chuan.md](quy-trinh-chuan.md).

## 1. Số liệu gốc

Video Bilibili 75,3 phút, dịch sang tiếng Việt, giọng Adam bựa (VieNeu), in phụ đề mới, che chữ 2 góc trên, logo, ảnh bìa AI. Lấy từ `GET /api/tang/ket-qua/{mã}`, chạy 13:01 đến 14:56 ngày 12/11/2026, máy i3-10100 (4 nhân 8 luồng).

| Công đoạn | Mất | Thành phần | Loại tài nguyên |
|---|---|---|---|
| Lời gốc | 18p43s | dò vị trí 3p19s · Grok đọc chữ 7p46s · hiệu đính (DeepSeek) 6p27s | CPU · mạng · mạng |
| Dịch (ChatGPT, dịch dài) | 8p13s | dịch nháp 5p30s · chờ chat không phản hồi 2p16s | mạng |
| Lồng tiếng và trộn âm | 40p12s | đọc giọng 33p20s · "chuẩn hoá" 4p58s (gồm cả mã hoá mp3 + m4a) · ghép/trộn/rút gọn ~1p54s | CPU |
| Dựng video | 22p52s | mã hoá libx264 lần 1 22p22s | CPU |
| Chỉnh sửa tự động | 23p12s | mã hoá libx264 lần 2 | CPU |
| Kiểm tra, lưu, ảnh bìa | ~1 phút | | |

Tổng thời gian thật **114 phút**. Dò chữ ở góc (8p02s, OCR tại máy) chạy song song lúc dịch, ngoài đường găng.

## 2. Mô hình kỹ thuật

### 2.1 Tài nguyên

- **CPU trên đường găng ≈ 90 phút**, **chờ mạng trên đường găng ≈ 22 phút** (Grok + hiệu đính + dịch).
- Các việc CPU đều đã ăn hết CPU: đã đo hai lần dò chạy song song 2,9s so với lần lượt 3,0s; VieNeu 4 tiến trình chỉ nhanh hơn 2 khoảng 1,2 lần.
- Suy ra hai quy luật:
  1. **Chồng hai việc CPU lên nhau gần như không lợi.** Chỉ có lợi khi chồng việc CPU lên lúc chờ mạng.
  2. **Sàn của thời gian thật = tổng việc CPU** (cộng phần chờ mạng không giấu được). Muốn xuống dưới ~90 phút thì phải GIẢM việc CPU.

Vì vậy lộ trình có hai nhánh độc lập: **giảm việc CPU** (mục 4) và **giấu chờ mạng** (mục 5).

### 2.2 Phụ thuộc dữ liệu thật (khác thứ tự `STAGES`)

| Việc | Thật sự cần |
|---|---|
| Grok đọc chữ | ảnh cắt từ bước dò vị trí (từng lô) |
| Hiệu đính | lời đã đọc (từng lô + ngữ cảnh dòng bên cạnh) |
| Dịch nháp | lời đã hiệu đính (từng lô + 8 dòng vừa dịch) |
| Đọc giọng | chữ đã dịch, TỪNG DÒNG (cache `.voice/lines/` theo khoá `(giọng, tốc độ, chữ)`) |
| Rút gọn dòng (`_fit_to_slots`) | thời lượng giọng đã đọc + AI; **sửa luôn chữ** |
| `.srt` và phần HÌNH của video | chữ CUỐI (sau rút gọn) + vùng che + video nguồn; KHÔNG cần tiếng |
| Ghép tiếng vào video | file tiếng |

Hình phải đợi tiếng chỉ vì rút gọn dòng chạy SAU đọc giọng và đổi chữ phụ đề ([long_tieng.py](../backend/services/giong_noi/long_tieng.py), đoạn `_fit_available()` trong `_work`). Ba nơi chờ mạng dùng BA trình duyệt khác nhau (Grok, DeepSeek, ChatGPT) nên có thể chạy chồng nhau, trừ khi Grok lỗi và rơi về DeepSeek (khi đó đọc chữ và hiệu đính tranh cùng một khoá trình duyệt).

### 2.3 Giả định dùng để ước tính

- Mỗi lần mã hoá video ≈ libx264 `veryfast` ~70%, bộ lọc (che mờ, chồng ảnh phụ đề/mặt nạ, logo) ~15%, giải mã ~15%. Lý do: lần 2 giải mã H.264 (`dub.mp4`) mà vẫn mất 23p12s, ngang lần 1; nếu nút thắt là giải mã HEVC như ghi chú cũ thì lần 2 phải nhanh hơn rõ.
- `loudnorm` một lượt (chế độ động) nâng mẫu lên 192 kHz bên trong và chạy một luồng: chiếm ~3,5 đến 4 phút trong 4p58s; mp3 ~45s, m4a ~30s.
- Bước rà lại của dịch dài sửa ~10% số dòng (chưa đo; nếu 20% thì B2 gần như hoà vốn).
- Trình duyệt chat tiêu ~10 đến 15% CPU khi đang chạy.

## 3. Bảng tổng hợp (ước tính, video 75 phút)

| Mã | Việc | Nhánh | Tiết kiệm ước tính | Công sức / rủi ro | Trạng thái |
|---|---|---|---|---|---|
| A1 | Hiển thị đúng thời gian công đoạn (`work`/`overlap`) | hiển thị | 0 | nhỏ | **đã làm 12/11** |
| A2 | Xếp "Chậm nhất" theo thời gian riêng | hiển thị | 0 | nhỏ | **đã làm 12/11** |
| B4 | Kiểm thứ tự cắt khung / phụ đề | kiểm chứng | 0 | | **đã kiểm 12/11** |
| B3 | Chuẩn hoá âm lượng bằng mức cố định | CPU | **3 đến 4 phút** | nhỏ / thấp | **đã làm 12/11** (thời gian chưa kiểm trên video thật) |
| B1 | Gộp hai lần mã hoá video (hướng A) | CPU | **20 đến 22 phút** | lớn / vừa | **đã làm 12/11** trong phạm vi hẹp (xem mục B1; thời gian chưa kiểm trên video thật) |
| B2 | Đọc giọng sớm trên các dòng dịch đã ổn định (không dời dò góc) | chờ mạng | **3 đến 4 phút** khi không rà lại (1 đến 6); khi có rà lại có thể nhiều hơn, chưa đo | vừa / vừa | **đã làm 12/11** (đã đổi cách làm, xem mục B2; chưa kiểm với trang chat thật) |
| N1 | Nối đuôi dò vị trí → Grok → hiệu đính → dịch theo lô | chờ mạng | **8 đến 12 phút** | lớn / cao | **đã làm 12/11 một phần (dịch nháp song song với HIỆU ĐÍNH), TẮT mặc định** (`DUB_DICH_SOM=1` để bật; chưa chạy thử với trang chat thật, xem mục N1) |
| C1 | Giảm chờ vô ích khi trang chat không phản hồi | chờ mạng | ~1 phút (kỳ vọng) | nhỏ / vừa | **làm một phần 12/11**: đã ghi thời gian chờ của lần hỏi hỏng để có số liệu; CHƯA đổi ngưỡng chờ (xem mục C1) |

Cộng dồn: 114 → ~93 (B1) → ~89 (B3) → ~86 (B2) → ~76 (N1) → **~75 phút** (C1). Khoảng tin cậy 70 đến 85 phút. Sàn lý thuyết sau B1 + B3: CPU còn ~66 phút, cộng phần chờ mạng không giấu được (lô mồi, trình duyệt tiêu CPU, đọc lại dòng bị sửa) ra ~72 phút.

## 4. Nhánh giảm việc CPU

### B3. Chuẩn hoá âm lượng bằng mức cố định (làm trước: rẻ, chắc) — ĐÃ LÀM 12/11/2026

**Đã làm:** `long_tieng._do_do_to` đo bằng `ebur128=framelog=quiet`, `_loc_chuan_hoa` trả `["-af", "volume=<mức>dB,alimiter=limit=0.84:level=0"]` áp NGAY trong hai lệnh mã hoá mp3/m4a của `_run_dub_job` (hàm `_normalize_loudness` và lượt ghi lại wav đã bỏ); kiểm tra tính năng (`kiem_tra_tinh_nang`) đổi từ `loudnorm` sang `ebur128` + `alimiter`. Giữ nguyên `LOUDNESS_TARGET` (-16, `DUB_LOUDNESS=0` tắt), chặn mức tăng ±24 dB, bỏ qua tiếng im lặng (đo ≤ -60 LUFS), đo hoặc ffmpeg lỗi thì giữ nguyên mức.
- **Bẫy đã gặp khi làm:** `alimiter` mặc định có `level` BẬT, tự nâng mức lên 0 dB. Đã đo trên tín hiệu mẫu: `alimiter=limit=0.84` làm -33,3 → -31,8 LUFS (lệch đúng 1/limit = +1,5 dB); với `level=0` giữ -33,3. Làm theo nguyên văn kế hoạch ("volume + alimiter") thì độ to lệch +1,5 dB so với đích, nên `level=0` là bắt buộc. (`_mix_bed` vẫn dùng `alimiter=limit=0.95` mặc định = +0,45 dB không chủ ý; vô hại vì chuẩn hoá chạy sau, chỉ đáng nhớ khi `DUB_LOUDNESS=0`.)
- **Đã kiểm (ffmpeg thật, tín hiệu mẫu 30 giây, sau cả lượt mã hoá mp3):** tín hiệu nhỏ -33,3 LUFS → bộ lọc `volume=17.30dB` → **-16,0 LUFS**; tín hiệu to -8,2 LUFS → `volume=-7.80dB` → **-16,0 LUFS**. Test: `LocChuanHoaTest` (`tests/test_quy_trinh_chuan_chat_luong.py`: 5 test, một test chạy ffmpeg thật đo lại file mp3, lệch dưới 1 LU); 119 test liên quan (gồm `test_long_tieng_e2e`) đạt.
- **Khác kế hoạch:** không thêm bước đo lại độ to vào QC thành phẩm (như dòng "Kiểm: QC..." ở dưới). Lý do: mức tăng là cố định và đã chứng minh bằng test; thêm một lượt `ebur128` trên video 75 phút mất ~0,5 phút mỗi lần chạy, ăn bớt phần tiết kiệm. Nếu muốn kiểm cả sau khi ghép vào video (aac lần hai) thì thêm cảnh báo (không phải lỗi) vào `_qc_video`.
- **Chưa kiểm trên video thật:** số phút tiết kiệm (ước 3 đến 4) và đo ~0,5 phút còn là suy luận. Cách kiểm: ở video MỚI đầu tiên, mục "Chi tiết" của công đoạn Lồng tiếng, giai đoạn "đang chuẩn hoá âm lượng" phải giảm từ 298 giây xuống khoảng 60 giây hoặc ít hơn (gồm đo + mã hoá mp3/m4a).
- Nghe bằng tai: chưa. Chuẩn hoá mức cố định giữ nguyên độ lên xuống của giọng (khác `loudnorm` có nén động), nên đoạn nhỏ rất nhỏ còn nhỏ nếu video có chỗ to nhỏ chênh nhiều; kiểm bằng cách nghe thử một video thật.

Kế hoạch gốc của hạng mục (giữ để đối chiếu):

- Hiện tại: `_normalize_loudness` chạy `loudnorm` chế độ động trên wav 75 phút rồi mã hoá mp3 và m4a thêm hai lượt.
- Làm: đo độ to bằng bộ lọc `ebur128` (~20 đến 30 giây), tính mức tăng = `LOUDNESS_TARGET` − độ to đo được, rồi áp `volume=<mức>` + `alimiter` NGAY TRONG hai lệnh mã hoá mp3/m4a đang có (bỏ hẳn một lượt đọc/ghi wav).
- Đúng mục tiêu hơn: "các video cùng mức" là chuẩn hoá MỨC, không cần nén động; giữ nguyên độ lên xuống của giọng. Vẫn -16 LUFS (đã chốt).
- Kiểm: QC thành phẩm đo lại độ to, lệch quá ±1 LU thì báo.
- Tiết kiệm ước tính: 3 đến 4 phút.

### B1. Gộp hai lần mã hoá của Dựng video và Chỉnh sửa tự động (lớn nhất) — ĐÃ LÀM 12/11/2026 (phạm vi hẹp)

**Đã làm, khác kế hoạch ở PHẠM VI:** bản gộp chỉ chạy khi cấu hình nằm trong phạm vi an toàn; ngoài phạm vi vẫn đi đường hai lượt cũ (đã kiểm chứng, không đổi hành vi). Lý do: kế hoạch gốc tự ghi mốc thời gian (cắt đầu/cuối) là "chỗ dễ lệch nhất" và khung hình đích (cắt/đổi khung) đòi vẽ lại phụ đề theo kích thước đích; cấu hình đang dùng thật (logo + che chữ ở góc) không cần cả hai, nên tôi lấy phần lợi chắc trước.
- **Gộp khi:** quy trình có `render` + `auto_edit`, nguồn là FILE trên máy (không phải link), chưa có bản dựng hay bản chỉnh sửa đã lưu, và chỉnh sửa chỉ có logo / watermark / vùng che cố định / che chữ theo nội dung / che chữ ở góc.
- **Vẫn hai lượt khi:** có `crop` hoặc `format` khác "original" (phụ đề phải vẽ lại theo cỡ đích, dải che phụ đề gốc đổi toạ độ), vùng che theo vật thể (`track`/`inpaint`, bước OpenCV riêng), nguồn là link, cắt đầu/cuối quá dài so với video, dò chữ trên video gốc lỗi, hoặc lệnh gộp bị lỗi (ghi cảnh báo "Gộp chỉnh sửa vào bước dựng bị lỗi", dựng lại hai lượt; huỷ hay tạm dừng thì KHÔNG quay lại, dừng như mọi bước khác). Tắt hẳn bằng biến môi trường `DUB_GOP_CHINH_SUA=0`. (Cắt đầu/cuối đã gộp được từ B1b, xem dưới.)
- **Cách làm:** (1) `bien_tap._loc_hinh` tách khỏi `_build_ffmpeg` (phần HÌNH: che → cắt → đổi khung → phụ đề → logo/watermark; `_build_ffmpeg` gọi lại nên tab Chỉnh sửa không đổi, 150 test ffmpeg thật của phần chỉnh sửa vẫn đạt); (2) `bien_tap.doi_ten_nhan` thêm tiền tố `e_` cho nhãn trung gian để hai chuỗi lọc (cùng dùng `[r0]`, `[vout]`...) nằm trong một `-filter_complex`; (3) `long_tieng._auto_edit` tách thành `_chuan_bi_chinh_sua` (kiểm tra, dò chữ, dựng `EditJob`, tham số `gop`) và phần chạy ffmpeg; (4) việc dựng lệnh của bước dựng nằm trong hàm lồng `dung_va_chay(gop)`: có `gop` thì chuỗi lọc chỉnh sửa nối sau nhãn hình cuối của bước dựng (`null[gsrc]`), đầu vào phụ đánh số tiếp, chỉ giữ luồng tiếng đầu tiên (đúng như chỉnh sửa riêng vốn chỉ giữ luồng đầu), ghi thẳng `out.mp4`.
- **Bộ nhớ đệm (đánh đổi đã báo trước):** bản gộp chỉ lưu bản chỉnh sửa (`edit`), KHÔNG lưu video dựng riêng (`dub`). Đổi tuỳ chọn chỉnh sửa thì dựng lại cả hai (khoảng 25 phút thay vì 23). Có bản chỉnh sửa đã lưu mà không có bản dựng thì bỏ qua bước dựng, khỏi dựng lại chỉ để vứt đi. Bản đã lưu theo đường hai lượt cũ vẫn dùng được (khoá không đổi). `files["video"]` (bản chưa chỉnh sửa) không còn khi gộp; mọi chỗ dùng đã ưu tiên `video-edited` nên không ảnh hưởng, nút "Xem kết quả" của bước Dựng hiện bản đã gộp (`xem_ket_qua_buoc._video_dung`).
- **Ghi bước (13/11/2026: từng thao tác chỉnh sửa cũng được liệt kê thành bước con `sua-*`, xem `backend/CLAUDE.md`):** công đoạn `render` ghi "Đang mã hoá video (ffmpeg, đã gộp chỉnh sửa tự động)", công đoạn `edit` ghi một bước "gộp vào lần mã hoá của bước dựng, không mã hoá thêm lần nào" cùng các bước dò chữ (`scan-*`), nên thời gian làm việc (A1) của `edit` giờ chỉ gồm phần dò chữ.
- **Dò chữ phải xong TRƯỚC khi ffmpeg bắt đầu** (bản gộp cần vùng che để dựng đồ thị lọc): thường đã xong từ lúc dịch (xem A1), không thì dò ngay trước lệnh gộp, tổng thời gian không đổi so với trước.
- **Đã kiểm (ffmpeg thật, 9 test mới ở `tests/test_gop_chinh_sua.py`):** gộp cho đúng MỘT lần mã hoá (`out.mp4` một lần, không có `dub.mp4`); so với đường hai lượt, ba khung hình (0,5 / 2 / 4,5 giây) sai khác trung bình **0,00** và lớn nhất 0, trong khi lệch MỘT khung hình (40 ms) cùng video cho 0,35 đến 0,41 nên ngưỡng test 0,25 bắt được lệch mốc một khung; âm thanh, kích thước, thời lượng khớp (lệch dưới 0,15 giây); vùng che hộp đen ở đúng góc; logo đỏ ở đúng góc dưới phải cùng với dò góc bằng OCR; chạy lại y hệt không mã hoá gì; trim, đổi khung, công tắc tắt và lệnh gộp hỏng đều rơi về hai lượt đúng; huỷ giữa chừng không bị nuốt. 150 test cũ của chỉnh sửa/e2e lồng tiếng vẫn đạt.
- **Chưa kiểm:** thời gian tiết kiệm (ước 20 đến 22 phút) trên video thật; chất lượng hình trên video thật (chỉ so khung trên video mẫu); bản gộp với nguồn HEVC 4K. Cách kiểm: ở video MỚI đầu tiên chạy qua quy trình có logo + che góc, công đoạn Dựng video phải mất khoảng 25 phút và công đoạn Chỉnh sửa tự động chỉ còn phần dò chữ.
- **B1b: cắt đầu/cuối đã gộp được (12/11/2026).** Chuỗi dựng chạy trên TOÀN video nguồn (phụ đề, mặt nạ che phụ đề gốc tính theo giờ của nguồn), rồi hình (`trim`) và luồng tiếng đầu (`atrim`) được cắt và đưa mốc về 0 TRƯỚC chuỗi chỉnh sửa (vốn tính giờ từ 0 của video đã cắt nên khớp). Không có `trim_end` mà có đoạn kết bị cắt (`cut_end`) thì kết thúc là `cut_end` theo giờ nguồn; khi đã cắt trong đồ thị thì bỏ `-t cut_end` ở đầu ra. **Bẫy đã đo:** dùng `setpts=PTS-STARTPTS` làm hình sớm hơn tiếng NỬA KHUNG HÌNH (20 ms) khi điểm cắt không trùng ranh giới khung (cắt 1,5 giây ở 25 khung/giây: khung đầu được giữ ở 1,52 còn tiếng bắt đầu 1,50); phải trừ đúng điểm cắt (`PTS-<giây>/TB`) như `-ss` của đường hai lượt. Đã kiểm (ffmpeg thật, 5 test mới): cắt cả hai đầu, chỉ cắt đầu, chỉ cắt cuối, cắt đầu cùng đoạn kết bị cắt đều ra video cùng thời lượng, khung hình giống hệt đường hai lượt và tiếng lệch không quá 5 ms (đo bằng tương quan chéo); cắt quá dài vẫn rơi về đường cũ và giữ thông báo. **Chưa làm:** cắt khung và đổi khung (vẫn hai lượt; cần vẽ phụ đề theo cỡ đích và đổi toạ độ dải che phụ đề gốc), và nguồn là link (tải về một lần).

Kế hoạch gốc của hạng mục (giữ để đối chiếu):

Ba hướng, chọn **A** theo giả định ở 2.3 (nút thắt là mã hoá):

| Hướng | Cách | Ước tính | Ghi chú |
|---|---|---|---|
| **A** | Một lệnh ffmpeg: bước dựng nhận thêm bộ lọc của chỉnh sửa | một lượt ~25 phút thay 46, **−20 đến 22 phút** | đúng cả khi nút thắt là mã hoá |
| B | Giữ hai bước, bản trung gian `ultrafast -crf 14` | −12 đến 14 phút | file tạm ~20 GB cho 75 phút 1080p |
| C | Một lệnh, giải mã một lần, `split` ra hai file (`dub.mp4` + bản chỉnh sửa) | −5 đến 7 phút | vẫn mã hoá hai lần; chỉ lợi nếu nút thắt là giải mã |

Thiết kế hướng A:
- **Chiều gộp:** bước dựng (`long_tieng`, đã lo nhiều luồng tiếng, metadata, cờ mặc định, `-t cut_end`) hút bộ lọc của chỉnh sửa, KHÔNG làm ngược lại (`_build_ffmpeg` chỉ nhận một nguồn tiếng). Tách `bien_tap._build_ffmpeg` thành hàm trả `(đầu vào thêm, các bước lọc, nhãn ra)` nhận nhãn bắt đầu và chỉ số đầu vào kế tiếp; tab Chỉnh sửa vẫn dùng bản bọc cũ.
- **Thứ tự bộ lọc phải giữ:** che phụ đề gốc + che góc (toạ độ nguồn) → cắt khung → đổi khung → in phụ đề (kích thước ĐÍCH) → logo/watermark. Hiện phụ đề Pillow vẽ theo kích thước NGUỒN và theo dải che (`dai`); khi quy trình có `crop`/`format` thì phải vẽ lại theo kích thước đích và đổi dải sang toạ độ sau khi cắt. Không có `crop`/`format` (cấu hình hiện tại) thì giữ nguyên cách vẽ.
- **Mốc thời gian:** `trim_start`/`trim_end` của chỉnh sửa phải áp đồng đều cho mọi đầu vào (video, các luồng tiếng, chuỗi ảnh phụ đề, chuỗi mặt nạ); dùng `trim`/`atrim` trong `filter_complex` hoặc dời mốc `.srt`/mặt nạ trước khi vẽ. Đây là chỗ dễ lệch nhất, cần test so khung hình.
- **Dò chữ góc:** đã dò trên video NGUỒN (`_bat_dau_quet_truoc`) nên dùng thẳng; bỏ đường "dò lại trên video đã dựng" khi gộp (không còn `dub.mp4`), nguồn là link thì không gộp.
- **Đồ thị công đoạn:** `edit` phụ thuộc `("render", "download")` ngụ ý làm lại riêng Chỉnh sửa được. Gộp thì giữ hai dòng `render`/`edit` (mã không đổi tên) nhưng "Làm lại từ Chỉnh sửa" phải làm lại cả dựng; ghi cả hai bản ghi từ một lệnh.
- **Bộ nhớ đệm:** khoá mới = băm(đầu vào của `_render_key` + tuỳ chọn chỉnh sửa); tăng `RENDER_VERSION`. Đánh đổi gần như mất: đổi tuỳ chọn chỉnh sửa nay mất ~25 phút thay vì 23; đổi giọng/phụ đề nay mất ~25 thay vì 46.
- **Khi lỗi:** hiện chỉnh sửa lỗi thì giữ bản dựng. Gộp thì lệnh gộp lỗi → chạy lại đường cũ (dựng không chỉnh sửa) và ghi cảnh báo; trường hợp lỗi tốn gấp đôi, chấp nhận được vì hiếm.
- **Lợi phụ:** bỏ một lần mất chất lượng (`crf 20` hai lần).
- **Che vùng theo vật thể** (`chuan_bi_vung_dong`, OpenCV) vẫn là bước riêng trước ffmpeg; quy trình có nó thì giữ đường hai lượt.
- Test: ffmpeg thật trên video mẫu, so khung hình và tiếng với đường hai lượt (có và không có cắt đầu/cuối), `_qc_video` vẫn chạy.

## 5. Nhánh giấu chờ mạng

### B2. Đọc giọng ngay trên bản dịch nháp — ĐÃ LÀM 12/11/2026 (đổi cách làm: đọc theo dòng ổn định, không dời dò góc)

**Đã làm, khác kế hoạch ở HAI chỗ:**
1. **Đọc theo dòng ỔN ĐỊNH, không đọc bản nháp.** Kế hoạch gốc đọc cả bản nháp rồi đọc lại dòng bị rà sửa (ước ~10%, chưa đo, 20% thì hoà vốn). Cách đã làm không phí gì: `dich_dai.translate_series(on_stable=)` chỉ báo các dòng chắc chắn là bản cuối: (a) khi bước rà lại SẼ chạy (bật, > 30 dòng, trang chat sẵn sàng) thì báo từng đoạn 60 dòng ngay sau khi rà xong (đoạn rà lỗi giữ bản nháp cũng được báo); (b) khi KHÔNG rà lại (tắt, danh sách ngắn, trang chat chưa sẵn sàng) thì báo từng lô nháp ngay sau khi dịch; (c) đường dịch từng lô 30 dòng (DeepSeek/API/Google) báo từng lô dịch SẠCH bằng trình dịch chính. Lô có dòng không dịch được (giữ nguyên văn) hoặc lô rơi về trình dịch dự phòng không được báo. Lý do chọn: mọi dòng đọc sớm đều nằm trong bản cuối, nên không bao giờ đọc thừa.
2. **Không dời dò chữ ở góc lên sớm hơn.** Kế hoạch ghi "bắt buộc đi kèm", nhưng phân tích lại thì không: hai việc nặng CPU tranh nhau không làm tổng thời gian dài thêm vì tổng khối lượng CPU không đổi (quy luật 2.1); dò góc (8 phút) đang nằm trong khoảng dịch và vẫn được dùng nó. Dời lên khoảng Grok/hiệu đính chỉ gỡ được ~2 phút tranh CPU ở cuối bước rà lại, mà phải chuyền kết quả dò qua ranh giới "trước khi có tác vụ" → "trong tác vụ" (cùng loại plumbing với N1). Không đáng; để làm cùng N1 nếu N1 cần.
- **Cách làm:** `long_tieng._DocSom` là luồng nền (hàng đợi, mỗi lượt 24 dòng) gọi `_tts_co_nho` (bộ nhớ đệm từng dòng theo giọng + tốc độ + chữ). Khởi tạo khi còn phải dịch và có mục Kho; `ket_thuc()` ngay sau khi dịch xong, TRƯỚC lượt đọc chính (hai bên không cùng đọc một dòng), lượt chính lấy dòng đã đọc từ bộ nhớ đệm và chỉ đọc phần còn thiếu. Báo trùng chỉ đọc một lần; dòng chỉ có ♪ bỏ qua. Luồng tự dừng khi tác vụ không còn `running` (lỗi, huỷ, tạm dừng), lỗi đọc hay huỷ chỉ làm bộ đọc dừng, KHÔNG làm hỏng bản dịch. Tắt bằng `DUB_DOC_SOM=0`. Bước ngôn ngữ ghi thêm giai đoạn "đã đọc sớm N dòng trong lúc dịch".
- **Đã kiểm (ffmpeg thật, giọng và dịch giả, 19 test mới: `OnDinhTest` ở `test_dich_dai.py`, `tests/test_doc_som.py`):** bộ đọc đọc TRONG LÚC bộ dịch còn đang chạy (test chặn bộ dịch cho tới khi đã có dòng được đọc, hết 20 giây là hỏng); mỗi dòng đọc đúng MỘT lần (tổng số dòng đọc bằng tổng số dòng, cả đường series lẫn đường từng lô); lô rơi về dự phòng để lượt chính đọc; tắt công tắc thì đọc một lượt như cũ; dịch lỗi thì luồng đọc sớm dừng; chạy lại khi đã có bản dịch lẫn tiếng thì không đọc lại gì.
- **Chưa kiểm:** thời gian tiết kiệm trên video thật và với trang chat thật (bước rà lại thật có thể dài tới 15 phút, nên khi bật rà lại lợi ích có thể lớn hơn ước tính 3 đến 4 phút, nhưng chưa đo); CPU tranh nhau giữa VieNeu, dò góc và trình duyệt chat (chỉ lý thuyết); tác dụng phụ `.voice/lines/` có thêm dòng (chỉ dòng ổn định nên không có dòng thừa, vẫn chưa có giới hạn dung lượng như trước).

Kế hoạch gốc của hạng mục (giữ để đối chiếu):

- Làm: mỗi lô dịch nháp xong (`dich_dai.translate_series`, chỗ đã gọi `nho["ghi"]`) đẩy các dòng vào hàng đọc giọng; VieNeu đọc trong lúc ChatGPT dịch tiếp. Sau bước rà lại, gọi `_tts_co_nho` với chữ CUỐI: dòng không đổi trúng cache, dòng bị sửa đọc lại.
- Đúng theo cấu trúc: cache từng dòng khoá theo chữ, nên dòng nháp bị thay chỉ thành cache thừa, không bao giờ ra tiếng sai. Đây là TÍNH TRƯỚC, không phải "lưu giữa chừng", nên không trái quy tắc "chỉ lưu đơn vị sạch" của [luu-giua-chung.md](luu-giua-chung.md).
- **Bắt buộc đi kèm: dời dò góc** lên khoảng chờ Grok/hiệu đính (khi dò chỉ cần video và tuỳ chọn cắt, không cần ngôn ngữ). Nếu không, dò góc (8 phút OCR) tranh CPU với VieNeu đúng lúc dịch. Kết luận cũ "đừng dời dò góc lên sớm" chỉ đúng khi CHƯA làm B2.
- Ước tính: chồng ~7 phút dịch × ~85% hiệu suất ≈ 6 phút, trừ đọc lại ~10% dòng bị rà sửa (~3 phút) → **3 đến 4 phút**. Rà sửa 20% dòng thì gần hoà vốn: khi đó chỉ đọc trước những lô mà bước rà lại không đụng tới.
- Tác dụng phụ: `.voice/lines/` có thêm dòng thừa và chưa có giới hạn dung lượng; nên dọn dòng không dùng sau khi lưu bản tiếng.

### N1. Nối đuôi lời gốc → dịch theo lô — ĐÃ LÀM MỘT PHẦN 12/11/2026, TẮT MẶC ĐỊNH

**Đã làm (cập nhật sau khi bạn chọn "theo đề xuất"):** làm theo hướng an toàn đã thiết kế bên dưới, nhưng chỉ phần dịch nháp chạy SONG SONG với hiệu đính, và TẮT mặc định.
- (a) Khoá theo CHUỖI nội dung từng lô 30 dòng: `dich_dai.khoa_tham_so` / `khoa_lo` / `doc_ban_nhap_som` (khoá lô = băm khoá lô trước + chữ của lô, nên lô chỉ khớp khi mọi lô đứng trước khớp), lưu ở điểm dừng Kho tên `dich_som_<ngôn ngữ>` (`dich_som.ten_diem_dung`). Đổi khoá KHÔNG đụng bản dịch dở hay bản dịch đã lưu của video cũ.
- (b) `hieu_dinh.proofread(on_stable=)` báo các dòng ĐÃ CHỐT của từng đoạn (đã trừ dòng nhiễu bị xoá; đoạn hỏng giữ chữ OCR cũng được báo); đoạn sau không bao giờ đổi chữ của đoạn trước.
- (c) `dich_som.DichSom` là luồng nền trong `quy_trinh._read_hard_subs`: đủ 30 dòng đã chốt là dịch nháp bằng ChatGPT và lưu ngay; hiệu đính xong thì `xong()` rồi `cho()` (tối đa 1200 giây) trước khi trả lời gốc; lỗi hay huỷ thì `dung()`.
- (d) `long_tieng._work` đọc lại phần đã dịch qua `nho["doc"]` (chọn phần dài hơn giữa bản dịch dở và bản dịch sớm), chỉ dịch tiếp phần thiếu rồi rà lại như thường; dịch xong thì dọn các lô dịch sớm. Phần còn lại của luồng KHÔNG đổi.
- **Cố ý KHÔNG làm:** nối đuôi Grok → hiệu đính (cần `build_cues` phát dòng đã đóng, vướng chỗ gộp dòng qua ranh giới lô). Lợi ích ước tính vì thế chỉ còn khoảng 5 phút (dịch nháp 5p30s ẩn sau hiệu đính 6p27s), không phải 8 đến 12.
- **Điều kiện chạy:** `DUB_DICH_SOM=1`, ChatGPT là trình dịch đang dùng và sẵn sàng, lời > 30 dòng, quy trình dịch ra tiếng Việt, lời lấy từ chữ trên hình và vừa hiệu đính (không phải bản đã lưu). Tham số dịch (ngôn ngữ đích, thể loại, ghi chú, phần giới thiệu video từ tên + mô tả gốc) do `_build_request` dựng PHẢI trùng bước dịch chính; lệch thì khoá không khớp và phần dịch sớm bị bỏ phí (không sai).
- **An toàn:** lỗi trang chat, huỷ, lời cuối khác phần đã nhận hay quá hạn chờ đều chỉ làm bộ dịch dừng (bản dịch đã làm vẫn nằm đó theo khoá nội dung), phần còn lại do bước dịch chính lo như trước. Nếu `DUB_DICH_SOM` tắt thì không dòng code mới nào chạy trên đường chính.
- **Đã kiểm (30 test mới ở `tests/test_dich_som.py`, ChatGPT và DeepSeek GIẢ, tác vụ lồng tiếng thật):** hiệu đính báo đúng dòng đã chốt theo thứ tự; khoá chuỗi đổi khi đổi một dòng ở lô trước hay một tham số; bộ dịch chỉ dịch lô đủ 30 dòng khi đang nhận, phần đuôi đợi tới `xong`; lô lưu từng cái và chạy lại không hỏi lại; lỗi/huỷ/lời lệch/quá hạn đều dừng êm; `_read_hard_subs` dịch xong cả 3 lô TRƯỚC khi trả lời gốc; tham số do `_build_request` dựng khớp bước dịch chính; tác vụ thật không hỏi ChatGPT lần nào khi đã dịch sớm đủ, chỉ dịch nốt lô cuối khi thiếu, và dịch lại cả khi thể loại khác.
- **CHƯA kiểm, nên tắt mặc định:** chạy với Grok/DeepSeek/ChatGPT thật; thời gian tiết kiệm; hai trình duyệt chat chạy cùng lúc (ChatGPT dịch trong lúc DeepSeek hiệu đính: khác khoá và khác hồ sơ nên về lý thuyết không tranh nhau). **Cách bật thử:** đặt `DUB_DICH_SOM=1`, chạy MỘT video ngắn (khoảng 100 dòng, có phụ đề cứng) rồi xem trang Kết quả: giai đoạn "đang dịch nháp nốt phần còn lại" ở bước Lời gốc, và bước Dịch phải ngắn lại; có lỗi lạ thì đặt lại `=0`.

(Phân tích ban đầu, viết trước khi làm:)

**Quyết định:** không cài N1 trong đợt này. Đọc code thật cho thấy đây không phải "móc thêm một cái hook" như B2 mà là đổi luồng dữ liệu giữa ba module và vòng đời tác vụ, trong khi phần quyết định (Grok, DeepSeek, ChatGPT thật) không chạy được ở đây nên chỉ kiểm bằng hàm giả. Một lỗi ở đây làm hỏng chuỗi lời gốc → dịch của MỌI video, và quy trình này tự đăng công khai. Năm chỗ vướng cụ thể:
1. **Hiệu đính XOÁ dòng nhiễu** (`hieu_dinh.proofread` trả danh sách đã bỏ dòng, tối đa 15% mỗi đoạn): chỉ số dòng của phần sau dời theo số dòng đã xoá. Chỉ phần ĐẦU (các đoạn đã hiệu đính xong) mới có chỉ số chắc chắn; chữ OCR "đoạn sau" còn được dùng làm ngữ cảnh (`CONTEXT_AFTER`) cho đoạn trước.
2. **Dòng lời của OCR gộp qua ranh giới lô**: `doc_chu.build_cues` gộp các khung liên tiếp cùng chữ thành một dòng trên TOÀN video, nên dòng cuối của phần đã đọc có thể còn "mở" tới lô kế; chỉ biết dòng nào đã đóng sau khi xử lý lô sau.
3. **Khoá bản dịch băm TOÀN BỘ lời** (`long_tieng._translation_key`) và bản dịch dở (`kho.get/save_partial_translation`) gắn vào khoá đó: không thể lưu "làm đến đâu lưu đến đó" cho bản dịch của lời chưa đủ. Phải đổi cách khoá (theo từng đoạn nội dung) và đừng làm hỏng bản dịch/bản tiếng đã lưu của video cũ.
4. **Ranh giới tác vụ**: `gather_cues` chạy TRƯỚC `create_dub_job` (trong `quy_trinh._process_item`), còn dịch nằm TRONG tác vụ lồng tiếng; tác vụ cần `DubJob.cues` đầy đủ để biết thời lượng, ngôn ngữ nguồn (`_detect_language`), kiểm độ phủ OCR (`_ocr_covers_too_little`: phủ < 5% thì bỏ OCR và chuyển sang nghe), dịch tên/mô tả, nhận dạng giới tính, cắt đoạn kết. Tất cả đều cần lời đủ trước khi bắt đầu.
5. **Quy tắc đã chốt "đọc thiếu thì KHÔNG `save_cues`"** và "chỉ lưu đơn vị SẠCH" ([luu-giua-chung.md](luu-giua-chung.md)): luồng dịch sớm phải tôn trọng nó, nghĩa là khi OCR đọc thiếu thì phần đã dịch sớm phải bỏ, không được rò vào Kho.
Thêm: khi Grok lỗi và rơi về DeepSeek thì đọc chữ và hiệu đính dùng chung MỘT trình duyệt (cùng khoá), nên lợi ích thật nhỏ hơn 8 đến 12 phút trong đúng lúc quy trình đang gặp sự cố.

**Hướng làm an toàn nếu muốn làm sau (thiết kế, chưa cài):** (a) đổi khoá bản dịch dở sang khoá theo nội dung từng đoạn 30 dòng (băm đúng thứ gửi đi, như hiệu đính đã làm ở `hieu_dinh.proofread`) và giữ khoá cũ đọc được; (b) cho `gather_cues` phát từng đoạn đã hiệu đính xong và đã ĐÓNG (không còn dòng mở) qua một hàng đợi; (c) dịch nháp chạy ở luồng nền trong `quy_trinh._process_item` ngay trước `create_dub_job`, ghi kết quả vào bản dịch dở của Kho; (d) tác vụ lồng tiếng dùng lại bản dịch dở như hiện nay (đã có `nho`), nên phần còn lại của luồng KHÔNG đổi; (e) chỉ bật khi đã chạy thử với Grok/ChatGPT thật trên một video ngắn. Cách này giữ nguyên ranh giới tác vụ và chỉ đổi thứ tự thời gian, nhưng vẫn phải làm (a), (b) cẩn thận và kiểm với dịch vụ thật.

Kế hoạch gốc của hạng mục (giữ để đối chiếu):

- Hiện tại bốn khúc chạy tuần tự: dò vị trí (3p19s) → Grok (7p46s) → hiệu đính (6p27s) → dịch (8p13s) = ~26 phút. Ba khúc sau dùng ba trình duyệt khác nhau.
- Làm: dò vị trí xong phần nào gửi Grok phần đó; Grok xong lô nào hiệu đính lô đó (chậm một lô để có ngữ cảnh); hiệu đính xong lô nào dịch nháp lô đó. Thời gian ≈ khúc dài nhất (dịch ~8 phút) + phần mồi của các khúc trước (~3 đến 4 phút) ≈ 12 phút.
- Ước tính: −14 phút trên lý thuyết, **8 đến 12 phút** sau khi trừ trình duyệt tiêu CPU, giới hạn lượt của từng trang và lần Grok rơi về DeepSeek (khi đó đọc chữ và hiệu đính chung một trình duyệt, gần như không lợi).
- Khó: ranh giới hiện nay là `gather_cues` (trong `quy_trinh`, trước khi có tác vụ lồng tiếng) và dịch (trong tác vụ `long_tieng`). Nối đuôi phải cho tác vụ lồng tiếng nhận lời gốc dạng luồng. Giữ quy tắc: `.cues.json` chỉ lưu khi đọc ĐỦ; từng lô vẫn lưu điểm dừng như hiện nay.
- Làm sau B2 vì rủi ro cao nhất và chạm nhiều module nhất.

### C1. Giảm chờ vô ích khi trang chat không phản hồi — LÀM MỘT PHẦN 12/11/2026 (đo, chưa đổi ngưỡng)

- Lần này mất 2p16s chờ ChatGPT (thử lại 3/3) và Grok lỗi rồi chuyển DeepSeek. Xem nhật ký lỗi để biết lặp lại hay ngẫu nhiên trước khi đổi `READ_ATTEMPTS*` / ngân sách chờ. Giảm chờ có nguy cơ bỏ cuộc sớm khi trang chỉ chậm.
- Kỳ vọng ~1 phút mỗi video (lúc có lúc không).
- **Đã làm:** dòng tiến độ thử lại của bộ dịch nay ghi SỐ GIÂY lần hỏi hỏng đã chờ: "trang chat chưa phản hồi (đã chờ 136 giây), đang thử lại lần 3/3..." (`dich_dai._retrying`, chỉ ghi khi chờ từ 1 giây; test `test_retry_line_says_how_long_the_failed_attempt_waited`). Dòng này nằm trong giai đoạn nhỏ của bước Dịch ở trang Kết quả video nên tự có số liệu sau vài lần chạy.
- **Vì sao chưa đổi ngưỡng:** đọc code thì thời hạn chờ là `chatgpt_web.ASK_TIMEOUT` = 300 giây mỗi lần hỏi (sẵn sàng trang `READY_TIMEOUT` = 45 giây), thử lại `DRAFT_RETRIES` = 2. Nhưng 2p16s đã thấy KHÔNG nói được đó là trang treo (đáng rút ngắn) hay một lô 30 dòng sinh chậm (rút ngắn sẽ cắt nhầm câu trả lời tốt rồi hỏi lại, tốn gấp đôi), và không có nhật ký lỗi nào để phân biệt (không đọc `data/`, server thật đang tắt lúc làm). Muốn quyết: gom vài video rồi xem hai nhóm số: thời gian của lần hỏng (nay có) so với thời gian của lần hỏi THÀNH CÔNG bình thường của cùng một lô; nếu lần thành công hiếm khi quá 90 giây mà lần hỏng chờ 300 giây thì hạ `ASK_TIMEOUT` của dịch nháp xuống khoảng 120 giây.

## 6. Hiển thị và kiểm chứng đã làm

**A1. Thời gian công đoạn hiển thị đúng. ĐÃ LÀM 12/11/2026.** Bản ghi công đoạn thêm `work` (hợp các khoảng bước con) và `overlap` (phần chạy chồng); `seconds`/`started` giữ nghĩa KHOẢNG vì `san_sang._tong_giay` hợp chúng ra tổng thời gian thật. Phần trăm chia cho tổng `work` các thẻ. Chi tiết và test ở [backend/CLAUDE.md](../backend/CLAUDE.md) (mục "Giây làm việc thật"). Kết quả trên video này: lồng tiếng 33%, chỉnh sửa 26%, dựng 19%, lời gốc 15%, dịch 7%.

**A2. Xếp "Chậm nhất" theo thời gian riêng. ĐÃ LÀM 12/11/2026.** Để chọn chỗ tối ưu, chỉ số đúng là `work − overlap` (phần thật sự trên đường găng). Chỉnh sửa có work 31 phút nhưng chỉ 23 phút trên đường găng; con số 26% phóng đại phần đóng góp của nó. Nay `ket-qua.js` chọn nhãn "Chậm nhất" bằng `kqTrenDuongGang(b) = work − overlap` (bản ghi cũ chưa có `overlap` coi như không chồng), nhãn có tooltip giải thích; phần trăm trên thẻ vẫn theo `work` (cộng lại đủ 100%). Đã kiểm hàm trong Chrome headless với ca có phần chồng (làm việc 3000 giây nhưng 2500 chồng thì thua bước làm việc 1000 giây không chồng). Lưu ý: ở video đã chạy trước 12/11 không có `overlap` nên kết quả vẫn giống A1; chỉ bản ghi MỚI mới phân biệt được.

**B4. Thứ tự cắt khung và phụ đề. ĐÃ KIỂM 12/11/2026.** Quy trình "Quy Trình - Thơ Phạm Review" không bật `crop`/`format`; ba khung hình thành phẩm (phút 5, 20, 50) có phụ đề nguyên vẹn đúng đáy, góc đã che, logo đúng chỗ. Rủi ro còn TIỀM ẨN cho quy trình bật `crop`/`format` cùng in phụ đề: trước khi có B1 (kèm vẽ lại phụ đề theo kích thước đích) thì đừng bật hai thứ đó cùng nhau.

## 7. Nhận định đã kiểm là sai (để khỏi lặp)

1. "Chỉnh sửa tự động có ~63 phút không rõ đi đâu": sai. 63p04s = lồng tiếng 40p12s + dựng 22p52s; kết quả dò góc nằm chờ. Đã sửa hiển thị ở A1.
2. "Nên chạy dò chữ ở góc song song": đã có (`_bat_dau_quet_truoc`).
3. "Nút thắt mã hoá video là giải mã HEVC, preset nhanh hơn không giúp": khả năng cao sai cho bước dựng/chỉnh sửa (mục 2.3). Ghi chú gốc đo trong bối cảnh `h264_qsv`.
4. "Đọc giọng trên bản nháp tiết kiệm gần trọn 8 phút dịch": quá lạc quan, quên phần đọc lại dòng bị rà sửa và CPU bị dò góc chiếm (B2).
5. "Cho phần hình chạy song song với đọc giọng": cần đưa bước rút gọn dòng lên TRƯỚC đọc giọng (đổi logic), mà cả hai đều ăn CPU nên chỉ được ~3 đến 6 phút. Không đáng.

## 8. Việc không nên làm

- `h264_qsv` và kỹ thuật né nhận diện bản quyền: đã loại trong MEMORY.md.
- Tăng VieNeu quá 2 tiến trình: 4 chỉ nhanh hơn 2 khoảng 1,2 lần.
- B1 hướng C (một lệnh hai đầu ra) và mọi cách chồng hai việc CPU lên nhau (quy luật 2.1).
- Thêm bước dừng chờ người duyệt vào luồng mặc định (đã chốt tự động hoàn toàn).
- Hạ chuẩn -16 LUFS, preset hay `crf` của thành phẩm để lấy tốc độ.

## 9. Thứ tự làm và cách kiểm lại

1. **B3**: nhỏ, chắc, không đụng video. **Đã làm 12/11/2026** (chờ kiểm thời gian trên video mới).
2. **B1 hướng A**: lợi lớn nhất. **Đã làm 12/11/2026**: gộp được khi nguồn là file và không cắt/đổi khung; cắt đầu/cuối đã gộp được (B1b). Còn lại hai lượt: cắt/đổi khung, nguồn là link.
3. **B2** (đọc giọng sớm): **đã làm 12/11/2026**, không kèm dời dò góc (xem mục B2).
4. **N1**: lợi lớn thứ hai nhưng rủi ro cao nhất. **Đã làm một phần 12/11/2026, TẮT mặc định** (dịch nháp song song với hiệu đính; xem mục N1 để biết cách bật thử).
5. **C1**, **A2** khi rảnh: A2 đã làm 12/11/2026; C1 xem mục C1.

Kiểm lại (không chạy đo riêng): sau mỗi hạng mục, đọc trang Kết quả của **video MỚI đầu tiên** chạy qua quy trình thật, so `work` từng công đoạn với bảng mục 1 và ghi số thật vào bảng mục 3. Đừng chạy lại video cũ để so: cache lời gốc, bản dịch, từng dòng đọc và bản dựng sẽ trúng và cho số quá đẹp. Đừng dùng bản app cách ly để đo phần chờ mạng: `DATA_DIR` mới không có hồ sơ đăng nhập Grok/DeepSeek/ChatGPT nên sẽ rơi về trình dịch dự phòng.

**Trước khi sửa backend:** server `--reload` sẽ cắt ngang lần chạy đang diễn ra; kiểm `GET /api/activity` không có `runs` đang chạy, hoặc làm trong git worktree.

Việc nhỏ đi kèm: chú thích cạnh `FIT_ENABLED` trong `long_tieng.py` ghi bước rút gọn "CHỈ qua DeepSeek" nhưng `_fit_available()` kiểm `chatgpt_web.van_ban_san_sang()`; sửa chú thích khi chạm file này.
