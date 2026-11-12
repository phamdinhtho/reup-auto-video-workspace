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
| A2 | Xếp "Chậm nhất" theo thời gian riêng | hiển thị | 0 | nhỏ | chưa |
| B4 | Kiểm thứ tự cắt khung / phụ đề | kiểm chứng | 0 | | **đã kiểm 12/11** |
| B3 | Chuẩn hoá âm lượng bằng mức cố định | CPU | **3 đến 4 phút** | nhỏ / thấp | **đã làm 12/11** (thời gian chưa kiểm trên video thật) |
| B1 | Gộp hai lần mã hoá video (hướng A) | CPU | **20 đến 22 phút** | lớn / vừa | **đã làm 12/11** trong phạm vi hẹp (xem mục B1; thời gian chưa kiểm trên video thật) |
| B2 | Đọc giọng ngay trên bản dịch nháp + dời dò góc | chờ mạng | **3 đến 4 phút** (1 đến 6) | vừa / vừa | chưa |
| N1 | Nối đuôi dò vị trí → Grok → hiệu đính → dịch theo lô | chờ mạng | **8 đến 12 phút** | lớn / cao | chưa |
| C1 | Giảm chờ vô ích khi trang chat không phản hồi | chờ mạng | ~1 phút (kỳ vọng) | nhỏ / vừa | chưa |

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
- **Vẫn hai lượt khi:** có `trim_start`/`trim_end`, `crop` hoặc `format` khác "original", vùng che theo vật thể (`track`/`inpaint`, bước OpenCV riêng), nguồn là link, dò chữ trên video gốc lỗi, hoặc lệnh gộp bị lỗi (ghi cảnh báo "Gộp chỉnh sửa vào bước dựng bị lỗi", dựng lại hai lượt; huỷ hay tạm dừng thì KHÔNG quay lại, dừng như mọi bước khác). Tắt hẳn bằng biến môi trường `DUB_GOP_CHINH_SUA=0`.
- **Cách làm:** (1) `bien_tap._loc_hinh` tách khỏi `_build_ffmpeg` (phần HÌNH: che → cắt → đổi khung → phụ đề → logo/watermark; `_build_ffmpeg` gọi lại nên tab Chỉnh sửa không đổi, 150 test ffmpeg thật của phần chỉnh sửa vẫn đạt); (2) `bien_tap.doi_ten_nhan` thêm tiền tố `e_` cho nhãn trung gian để hai chuỗi lọc (cùng dùng `[r0]`, `[vout]`...) nằm trong một `-filter_complex`; (3) `long_tieng._auto_edit` tách thành `_chuan_bi_chinh_sua` (kiểm tra, dò chữ, dựng `EditJob`, tham số `gop`) và phần chạy ffmpeg; (4) việc dựng lệnh của bước dựng nằm trong hàm lồng `dung_va_chay(gop)`: có `gop` thì chuỗi lọc chỉnh sửa nối sau nhãn hình cuối của bước dựng (`null[gsrc]`), đầu vào phụ đánh số tiếp, chỉ giữ luồng tiếng đầu tiên (đúng như chỉnh sửa riêng vốn chỉ giữ luồng đầu), ghi thẳng `out.mp4`.
- **Bộ nhớ đệm (đánh đổi đã báo trước):** bản gộp chỉ lưu bản chỉnh sửa (`edit`), KHÔNG lưu video dựng riêng (`dub`). Đổi tuỳ chọn chỉnh sửa thì dựng lại cả hai (khoảng 25 phút thay vì 23). Có bản chỉnh sửa đã lưu mà không có bản dựng thì bỏ qua bước dựng, khỏi dựng lại chỉ để vứt đi. Bản đã lưu theo đường hai lượt cũ vẫn dùng được (khoá không đổi). `files["video"]` (bản chưa chỉnh sửa) không còn khi gộp; mọi chỗ dùng đã ưu tiên `video-edited` nên không ảnh hưởng, nút "Xem kết quả" của bước Dựng hiện bản đã gộp (`xem_ket_qua_buoc._video_dung`).
- **Ghi bước:** công đoạn `render` ghi "Đang mã hoá video (ffmpeg, đã gộp chỉnh sửa tự động)", công đoạn `edit` ghi một bước "gộp vào lần mã hoá của bước dựng, không mã hoá thêm lần nào" cùng các bước dò chữ (`scan-*`), nên thời gian làm việc (A1) của `edit` giờ chỉ gồm phần dò chữ.
- **Dò chữ phải xong TRƯỚC khi ffmpeg bắt đầu** (bản gộp cần vùng che để dựng đồ thị lọc): thường đã xong từ lúc dịch (xem A1), không thì dò ngay trước lệnh gộp, tổng thời gian không đổi so với trước.
- **Đã kiểm (ffmpeg thật, 9 test mới ở `tests/test_gop_chinh_sua.py`):** gộp cho đúng MỘT lần mã hoá (`out.mp4` một lần, không có `dub.mp4`); so với đường hai lượt, ba khung hình (0,5 / 2 / 4,5 giây) sai khác trung bình **0,00** và lớn nhất 0, trong khi lệch MỘT khung hình (40 ms) cùng video cho 0,35 đến 0,41 nên ngưỡng test 0,25 bắt được lệch mốc một khung; âm thanh, kích thước, thời lượng khớp (lệch dưới 0,15 giây); vùng che hộp đen ở đúng góc; logo đỏ ở đúng góc dưới phải cùng với dò góc bằng OCR; chạy lại y hệt không mã hoá gì; trim, đổi khung, công tắc tắt và lệnh gộp hỏng đều rơi về hai lượt đúng; huỷ giữa chừng không bị nuốt. 150 test cũ của chỉnh sửa/e2e lồng tiếng vẫn đạt.
- **Chưa kiểm:** thời gian tiết kiệm (ước 20 đến 22 phút) trên video thật; chất lượng hình trên video thật (chỉ so khung trên video mẫu); bản gộp với nguồn HEVC 4K. Cách kiểm: ở video MỚI đầu tiên chạy qua quy trình có logo + che góc, công đoạn Dựng video phải mất khoảng 25 phút và công đoạn Chỉnh sửa tự động chỉ còn phần dò chữ.
- **Việc tiếp theo của B1 (B1b, chưa làm):** mở rộng phạm vi gộp sang cắt đầu/cuối (dùng `trim`/`atrim` sau chuỗi dựng, mốc thời gian của mọi đầu vào phải khớp), cắt khung và đổi khung (vẽ phụ đề theo kích thước đích, đổi dải che sang toạ độ sau khi cắt: sửa tận gốc rủi ro B4), và nguồn là link (tải về một lần). Trước đó, quy trình bật cắt khung cùng in phụ đề vẫn có rủi ro B4.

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

### B2. Đọc giọng ngay trên bản dịch nháp

- Làm: mỗi lô dịch nháp xong (`dich_dai.translate_series`, chỗ đã gọi `nho["ghi"]`) đẩy các dòng vào hàng đọc giọng; VieNeu đọc trong lúc ChatGPT dịch tiếp. Sau bước rà lại, gọi `_tts_co_nho` với chữ CUỐI: dòng không đổi trúng cache, dòng bị sửa đọc lại.
- Đúng theo cấu trúc: cache từng dòng khoá theo chữ, nên dòng nháp bị thay chỉ thành cache thừa, không bao giờ ra tiếng sai. Đây là TÍNH TRƯỚC, không phải "lưu giữa chừng", nên không trái quy tắc "chỉ lưu đơn vị sạch" của [luu-giua-chung.md](luu-giua-chung.md).
- **Bắt buộc đi kèm: dời dò góc** lên khoảng chờ Grok/hiệu đính (khi dò chỉ cần video và tuỳ chọn cắt, không cần ngôn ngữ). Nếu không, dò góc (8 phút OCR) tranh CPU với VieNeu đúng lúc dịch. Kết luận cũ "đừng dời dò góc lên sớm" chỉ đúng khi CHƯA làm B2.
- Ước tính: chồng ~7 phút dịch × ~85% hiệu suất ≈ 6 phút, trừ đọc lại ~10% dòng bị rà sửa (~3 phút) → **3 đến 4 phút**. Rà sửa 20% dòng thì gần hoà vốn: khi đó chỉ đọc trước những lô mà bước rà lại không đụng tới.
- Tác dụng phụ: `.voice/lines/` có thêm dòng thừa và chưa có giới hạn dung lượng; nên dọn dòng không dùng sau khi lưu bản tiếng.

### N1. Nối đuôi lời gốc → dịch theo lô

- Hiện tại bốn khúc chạy tuần tự: dò vị trí (3p19s) → Grok (7p46s) → hiệu đính (6p27s) → dịch (8p13s) = ~26 phút. Ba khúc sau dùng ba trình duyệt khác nhau.
- Làm: dò vị trí xong phần nào gửi Grok phần đó; Grok xong lô nào hiệu đính lô đó (chậm một lô để có ngữ cảnh); hiệu đính xong lô nào dịch nháp lô đó. Thời gian ≈ khúc dài nhất (dịch ~8 phút) + phần mồi của các khúc trước (~3 đến 4 phút) ≈ 12 phút.
- Ước tính: −14 phút trên lý thuyết, **8 đến 12 phút** sau khi trừ trình duyệt tiêu CPU, giới hạn lượt của từng trang và lần Grok rơi về DeepSeek (khi đó đọc chữ và hiệu đính chung một trình duyệt, gần như không lợi).
- Khó: ranh giới hiện nay là `gather_cues` (trong `quy_trinh`, trước khi có tác vụ lồng tiếng) và dịch (trong tác vụ `long_tieng`). Nối đuôi phải cho tác vụ lồng tiếng nhận lời gốc dạng luồng. Giữ quy tắc: `.cues.json` chỉ lưu khi đọc ĐỦ; từng lô vẫn lưu điểm dừng như hiện nay.
- Làm sau B2 vì rủi ro cao nhất và chạm nhiều module nhất.

### C1. Giảm chờ vô ích khi trang chat không phản hồi

- Lần này mất 2p16s chờ ChatGPT (thử lại 3/3) và Grok lỗi rồi chuyển DeepSeek. Xem nhật ký lỗi để biết lặp lại hay ngẫu nhiên trước khi đổi `READ_ATTEMPTS*` / ngân sách chờ. Giảm chờ có nguy cơ bỏ cuộc sớm khi trang chỉ chậm.
- Kỳ vọng ~1 phút mỗi video (lúc có lúc không).

## 6. Hiển thị và kiểm chứng đã làm

**A1. Thời gian công đoạn hiển thị đúng. ĐÃ LÀM 12/11/2026.** Bản ghi công đoạn thêm `work` (hợp các khoảng bước con) và `overlap` (phần chạy chồng); `seconds`/`started` giữ nghĩa KHOẢNG vì `san_sang._tong_giay` hợp chúng ra tổng thời gian thật. Phần trăm chia cho tổng `work` các thẻ. Chi tiết và test ở [backend/CLAUDE.md](../backend/CLAUDE.md) (mục "Giây làm việc thật"). Kết quả trên video này: lồng tiếng 33%, chỉnh sửa 26%, dựng 19%, lời gốc 15%, dịch 7%.

**A2. Xếp "Chậm nhất" theo thời gian riêng (chưa làm).** Để chọn chỗ tối ưu, chỉ số đúng là `work − overlap` (phần thật sự trên đường găng). Chỉnh sửa có work 31 phút nhưng chỉ 23 phút trên đường găng; con số 26% phóng đại phần đóng góp của nó.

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
2. **B1 hướng A**: lợi lớn nhất. **Đã làm 12/11/2026 trong phạm vi hẹp** (không cắt đầu/cuối, không cắt hoặc đổi khung, nguồn là file); phần mở rộng là B1b.
3. **B2** kèm dời dò góc.
4. **N1**: lợi lớn thứ hai nhưng rủi ro cao nhất.
5. **C1**, **A2** khi rảnh.

Kiểm lại (không chạy đo riêng): sau mỗi hạng mục, đọc trang Kết quả của **video MỚI đầu tiên** chạy qua quy trình thật, so `work` từng công đoạn với bảng mục 1 và ghi số thật vào bảng mục 3. Đừng chạy lại video cũ để so: cache lời gốc, bản dịch, từng dòng đọc và bản dựng sẽ trúng và cho số quá đẹp. Đừng dùng bản app cách ly để đo phần chờ mạng: `DATA_DIR` mới không có hồ sơ đăng nhập Grok/DeepSeek/ChatGPT nên sẽ rơi về trình dịch dự phòng.

**Trước khi sửa backend:** server `--reload` sẽ cắt ngang lần chạy đang diễn ra; kiểm `GET /api/activity` không có `runs` đang chạy, hoặc làm trong git worktree.

Việc nhỏ đi kèm: chú thích cạnh `FIT_ENABLED` trong `long_tieng.py` ghi bước rút gọn "CHỈ qua DeepSeek" nhưng `_fit_available()` kiểm `chatgpt_web.van_ban_san_sang()`; sửa chú thích khi chạm file này.
