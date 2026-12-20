# Tối ưu thời gian Quy trình chuẩn

Trạng thái các hạng mục rút ngắn thời gian xử lý một video dài, mô hình CPU / chờ mạng, cách kiểm lại và những việc không nên làm. Soạn 12/11/2026 (lộ trình gốc đã làm xong và đã xoá khỏi `docs/`, xem lại bằng `git log --diff-filter=D -- docs/lo-trinh-toi-uu-quy-trinh.md`). Cách các công đoạn nối nhau: [../quy-trinh-chuan.md](../quy-trinh-chuan.md).

## Số liệu gốc và mô hình tài nguyên

Video Bilibili 75,3 phút, dịch sang tiếng Việt, giọng VieNeu, in phụ đề mới, che chữ 2 góc, logo, ảnh bìa AI; máy i3-10100 (4 nhân 8 luồng); tổng thời gian thật **114 phút**:

| Công đoạn | Mất | Loại tài nguyên |
|---|---|---|
| Lời gốc (dò vị trí 3p19s, Grok đọc chữ 7p46s, hiệu đính 6p27s) | 18p43s | CPU, mạng, mạng |
| Dịch (ChatGPT, dịch dài) | 8p13s | mạng |
| Lồng tiếng và trộn âm (đọc giọng 33p20s) | 40p12s | CPU |
| Dựng video / Chỉnh sửa tự động (mỗi bên một lần mã hoá libx264) | 22p52s / 23p12s | CPU |
| Kiểm tra, lưu, ảnh bìa | ~1 phút | |

Dò chữ ở góc (8 phút OCR) chạy song song lúc dịch, ngoài đường găng. Đường găng: CPU ≈ 90 phút, chờ mạng ≈ 22 phút.

- **Chồng hai việc CPU lên nhau gần như không lợi** (đã đo: hai lần dò song song 2,9s so với lần lượt 3,0s; VieNeu 4 tiến trình chỉ nhanh hơn 2 tiến trình khoảng 1,2 lần). Chỉ có lợi khi chồng việc CPU lên lúc chờ mạng.
- **Sàn của thời gian thật = tổng việc CPU.** Muốn xuống dưới ~90 phút thì phải GIẢM việc CPU, không phải xếp lại thứ tự.
- Giả định dùng để ước tính: mã hoá video ≈ libx264 `veryfast` ~70%, bộ lọc ~15%, giải mã ~15% (lần 2 giải mã H.264 mà vẫn mất 23 phút, ngang lần 1, nên nút thắt KHÔNG phải giải mã HEVC); trình duyệt chat tiêu ~10 đến 15% CPU khi chạy.
- Phụ thuộc dữ liệu thật: hình video chỉ cần chữ CUỐI (sau rút gọn dòng) + vùng che + video nguồn, không cần tiếng; hình chờ tiếng chỉ vì rút gọn dòng (`long_tieng._work`, đoạn `_fit_available()`) chạy sau đọc giọng và đổi chữ phụ đề. Ba nơi chờ mạng dùng ba trình duyệt khác nhau (Grok, DeepSeek, ChatGPT) nên chạy chồng được, trừ khi Grok lỗi và rơi về DeepSeek (cùng một khoá trình duyệt).
- **Hiển thị:** thẻ "Chỉnh sửa tự động" từng báo ~63 phút "không rõ đi đâu"; thực ra là thời gian chờ lúc lồng tiếng và dựng chạy (63p04s = 40p12s + 22p52s), không phải thời gian chết. Từ A1, bản ghi công đoạn có `work` / `overlap` và trang Kết quả tính phần trăm cùng nhãn "Chậm nhất" theo `work − overlap` (chi tiết ở `backend/giong_noi/AGENTS.md`, mục "Giây làm việc thật").

## Trạng thái các hạng mục (cộng dồn ước tính: 114 → ~75 phút)

Mọi số tiết kiệm là **ƯỚC TÍNH bằng suy luận** (người dùng chọn không chạy đo riêng); **chưa hạng mục nào được kiểm thời gian trên video thật**.

| Mã | Việc | Ước tính | Trạng thái |
|---|---|---|---|
| A1, A2 | Hiển thị đúng thời gian công đoạn; "Chậm nhất" theo thời gian riêng | 0 | đã làm |
| B3 | Chuẩn hoá âm lượng bằng mức cố định (`long_tieng._loc_chuan_hoa`: đo `ebur128` rồi `volume` + `alimiter` ngay trong hai lệnh mã hoá, thay `loudnorm`) | 3 đến 4 phút | đã làm; độ to đã kiểm bằng ffmpeg thật (-33,3 và -8,2 LUFS đều về -16,0 sau mp3) |
| B1 | Gộp hai lần mã hoá video (Dựng + Chỉnh sửa tự động) vào một lệnh ffmpeg | 20 đến 22 phút | đã làm; sau 14/11/2026 gộp cả cắt khung và đổi khung xuất; tắt bằng `DUB_GOP_CHINH_SUA=0` |
| B2 | Đọc giọng SỚM các dòng dịch đã ỔN ĐỊNH (`translate_series(on_stable=)`, `long_tieng._DocSom`) | 3 đến 4 phút | đã làm; tắt bằng `DUB_DOC_SOM=0`; chưa chạy với trang chat thật |
| N1 | Dịch nháp chạy song song với hiệu đính (`dich_som.DichSom`) | ~5 phút | **làm một phần, TẮT mặc định** (`DUB_DICH_SOM=1` để bật) |
| C1 | Giảm chờ vô ích khi trang chat không phản hồi | ~1 phút | **làm một phần**: mới ghi số giây lần hỏi hỏng đã chờ, CHƯA đổi ngưỡng |

**Việc còn mở** (đã ghi cả ở [../chua-lam.md](../chua-lam.md)):
- **N1:** chỉ kiểm bằng ChatGPT / DeepSeek giả. Bật thử trên MỘT video ngắn (~100 dòng, có phụ đề cứng), xem giai đoạn "đang dịch nháp nốt phần còn lại" ở bước Lời gốc và bước Dịch có ngắn lại không, rồi mới bật cho quy trình tự đăng. KHÔNG làm nối đuôi Grok → hiệu đính: hiệu đính XOÁ dòng nhiễu làm dời chỉ số, `doc_chu.build_cues` gộp dòng qua ranh giới lô, và quy tắc "đọc thiếu thì KHÔNG `save_cues`" phải được giữ.
- **C1:** `chatgpt_web.ASK_TIMEOUT` = 300 giây mỗi lần hỏi. Chưa đổi vì chưa phân biệt được "trang treo" với "lô 30 dòng sinh chậm"; giảm nhầm sẽ cắt câu trả lời tốt rồi hỏi lại, tốn gấp đôi. Gom vài video, so thời gian lần hỏng với lần hỏi thành công rồi mới quyết.

**Bẫy đã gặp:**
- `alimiter` mặc định có `level` bật và tự nâng mức lên 0 dB (đã đo +1,5 dB với limit 0,84): luôn đặt `level=0` khi dùng làm bộ giới hạn thuần.
- Cắt đầu/cuối khi gộp mã hoá: trừ ĐÚNG điểm cắt `PTS-<giây>/TB`, không dùng `PTS-STARTPTS`, vì lệch hình/tiếng nửa khung hình.
- Bản gộp không lưu video dựng riêng nên đổi tuỳ chọn chỉnh sửa phải dựng lại cả hai; `files["video"]` không còn (mọi chỗ dùng đã ưu tiên `video-edited`).
- Hàm giả thay `translate_series` trong test phải nhận `on_stable=None`.
- Tên điểm dừng của Kho chỉ nhận `[a-z0-9_]` (`zh-CN` thất bại lặng lẽ): luôn qua `dich_som.ten_diem_dung`. Tham số dịch ở `_build_request` phải trùng `long_tieng._work`, lệch thì khoá không khớp (phí, không sai).

## Cách kiểm lại và việc không nên làm

- Sau mỗi hạng mục, đọc trang Kết quả của **video MỚI đầu tiên** chạy qua quy trình thật, so `work` từng công đoạn với bảng số liệu gốc. Đừng chạy lại video cũ để so (cache lời gốc, bản dịch, từng dòng đọc và bản dựng sẽ trúng và cho số quá đẹp). Đừng dùng bản app cách ly để đo phần chờ mạng (`DATA_DIR` mới không có hồ sơ đăng nhập AI nên rơi về trình dịch dự phòng).
- Trước khi sửa backend: server `--reload` cắt ngang lần chạy đang diễn ra; kiểm `GET /api/activity` không có `runs` đang chạy, hoặc làm trong git worktree.
- **Không làm:** `h264_qsv` và kỹ thuật né nhận diện bản quyền; tăng VieNeu quá 2 tiến trình; mã hoá một lệnh hai đầu ra hoặc mọi cách chồng hai việc CPU lên nhau; thêm bước dừng chờ người duyệt vào luồng mặc định (đã chốt tự động hoàn toàn); hạ chuẩn -16 LUFS, preset hay `crf` của thành phẩm để lấy tốc độ. **Đã đo lại 27/11/2026** (đoạn 3 phút 1080p30 H.264 của video Bilibili thật, tham số y như bước dựng): `superfast` chỉ nhanh hơn `veryfast` 18% (33,7 s so với 41,3 s) mà file TO GẤP 1,86 lần (91 MB so với 49 MB) nên không đáng; `crf` 23 làm file NHỎ đi 32% (33 MB), SSIM 0,9854 → 0,9837, nhìn bằng mắt ở vùng cắt 100% không khác, mã hoá nhanh hơn 7%. Thành phẩm `crf` 20 to hơn bản gốc tải về ~1,7 lần; người dùng đã xem số đo và CHỐT GIỮ `crf` 20 (27/11/2026: "giữ crf 20"), đừng đề xuất lại để đỡ ổ hay lấy tốc độ.
- **Nhận định đã kiểm là sai:** "nên chạy dò chữ ở góc song song" (đã có, `_bat_dau_quet_truoc`); "đọc giọng trên bản nháp tiết kiệm gần trọn 8 phút dịch" (quá lạc quan, quên phần đọc lại dòng bị rà sửa và CPU bị dò góc chiếm); "cho phần hình chạy song song với đọc giọng" (cả hai ăn CPU nên chỉ được ~3 đến 6 phút, không đáng).
- Rủi ro B4 (còn lại sau khi gộp B1): quy trình bật cắt khung/đổi khung cùng in phụ đề ở chế độ dịch thì kiểm khung hình thành phẩm trước khi tin kết quả.

## Đo lại trên video dài thật (11/12/2026)

Người dùng gửi ảnh thẻ "Hiệu quả từng công đoạn" (Lồng tiếng 39%, Dựng 36%), hỏi "có cách nào tối ưu thêm thời gian không". Số liệu 67 video trong 8 ngày qua `GET /api/tang/ket-qua/{mã}` (bước con có `work`):
- **Thời gian tỉ lệ thuận với độ dài video**; trung bình lệch vì 3 mảnh ~3 giờ (Bilibili 帧燃忆漫馆, quy trình "Thơ Phạm Review") chiếm gần hết tổng. Mỗi PHÚT video: đọc giọng ~21 giây làm việc, dựng ~17 giây, dịch ~5, lời gốc ~4. Mảnh 197 phút: ~140 phút làm việc (đọc VieNeu 3817 giây = 0,87 giây/dòng cho 4397 dòng; dựng 3012 giây; gắn nhãn cảm xúc 335 giây; "chuẩn hoá âm lượng" 322 giây).
- **Dựng (lệnh ffmpeg thật của mảnh 3 giờ):** nguồn 1280x720 bị cắt khung rồi PHÓNG lên 1920x1080 (khung xuất `youtube`). Benchmark 1 phút cùng chuỗi lọc (che delogo + phụ đề), libx264 veryfast crf 20, đo bằng CPU (utime, máy đang bận): 1080p 139 đến 147 giây CPU / 37,5 MB; **xuất 720p 84 giây CPU (-40%) / 21,2 MB**. Đổi độ phân giải xuất là quyết định CHẤT LƯỢNG của người dùng (YouTube cấp bitrate cao hơn cho bản tải lên 1080p): người dùng chọn làm (mục ngay dưới).
- **ĐÃ ĐO, KHÔNG LỢI:** cắt ảnh phụ đề (PNG trong suốt phủ kín khung, `dot_phu_de.render_overlay`) thành dải đáy rồi `overlay=0:y`: CPU 127 đến 147 giây so với 139 đến 144 giây, trong vùng nhiễu. Đừng làm.
- **Nhỏ, không đáng sửa:** đổi giọng từng dòng có nhãn cảm xúc (`_chinh_giong`: một ffmpeg + rubberband) 0,09 giây/lần, VieNeu đứng chờ ~1 đến 1,5 phút cho video 3 giờ.
- **Còn có thể làm, không đổi chất lượng:** (1) `_buoc_cam_xuc` (Claude, chờ mạng, ~5,5 phút / 3 giờ video) chạy NỐI TIẾP trước dịch dù chỉ cần lời gốc; Claude CLI cho 2 lượt cùng lúc (`claude_code.GOI_CUNG_LUC`), nhãn ra theo lô 120 dòng ~9 giây/lô nên chạy song song với dịch không làm đọc sớm (B2) phải chờ. (2) Pha "chuẩn hoá âm lượng" thực chất là đo `ebur128` (<5%) + mã hoá m4a (~2/3) + mp3 (~1/3) NỐI TIẾP, mỗi lệnh một luồng CPU; chạy song song hai lệnh mã hoá tiết kiệm ~1,5 đến 2 phút / 3 giờ video (ngoại lệ của quy tắc "không chồng hai việc CPU": đây là hai việc một luồng trên máy 8 luồng, cần người dùng đồng ý). Đã làm cả ba, xem mục ngay dưới.

## Làm cả ba hạng mục trên (11/12/2026)

Người dùng: "làm 1 2 3" (sau bảng ba lựa chọn: xuất 720p khi nguồn 720p, cảm xúc song song với dịch, mã hoá mp3 + m4a song song).
- **Khung xuất theo nguồn** (`dung_video/services/bien_tap.khung_xuat`, dùng ở `hinh_hoc_dau_ra` và hai chỗ "video đã đúng khung" của `long_tieng`): nguồn có cạnh ngắn ≤ 720 ra khung 1280x720 / 720x1280 / 720x720 thay cho 1080. Cạnh ngắn tính trên video THẬT (trước khi cắt khung); nguồn 900p, 1080p vẫn khung 1080. Người dùng chấp nhận YouTube nén bản 720p mạnh hơn. `KHUNG_THEO_NGUON=0` quay về luôn 1080. Format (`youtube`/`reels`/`square`) không đổi nên chữ ký công đoạn không đổi: video đã dựng không bị làm lại, chỉ lần dựng sau mới ra 720. Shorts (`cat_shorts`, 1080x1920) không đổi: chỉ ≤ 60 giây.
- **Cảm xúc song song với dịch** (`long_tieng._NhanCamXuc`): `_buoc_cam_xuc` chạy ở luồng `clipnest-cam-xuc` ngay sau bước dò chữ; mỗi ngôn ngữ dịch xong mới `cx.lay(...)` (chưa xong thì giai đoạn "chờ gắn nhãn cảm xúc xong") rồi mới tính chữ ký giọng (`|cx:`) và đọc; `_DocSom` nhận HÀM chờ nhãn và chỉ đọc khi đã có nhãn (đọc trước sẽ sai khoá bộ nhớ của dòng có nhãn). Huỷ / tạm dừng / ngôn ngữ khác lỗi (`job["cancel"]`) thì luồng gắn nhãn dừng qua `check`. Chữ tiến độ chung ghép chữ của ngôn ngữ với chữ của bước gắn nhãn (`bao`). Chạy tiếp mà mọi ngôn ngữ đã xong thì không gắn nhãn nữa (trước đó vẫn gắn rồi bỏ). Gắn nhãn và dịch thường cùng đi Claude CLI (`cam_xuc.THU_TU_AI` bắt đầu bằng `claude`): `claude_code.GOI_CUNG_LUC` = 2 lượt cùng lúc, nên khi dịch đang dùng cả 2 lượt thì nhãn chờ chỗ, lợi ít hơn con số ~5 phút.
- **Mã hoá mp3 + m4a song song** (`long_tieng._ma_hoa_song_song`, giai đoạn mới "đang mã hoá mp3 và m4a" để trang Kết quả đo riêng được): hai lệnh một luồng chạy cùng lúc. Ngoại lệ có chủ đích của "không chồng hai việc CPU" (người dùng đồng ý).
- **CHƯA đo lại trên video thật** sau khi làm: lần chạy video dài tới thì so `work` của Dựng (kỳ vọng -40% với nguồn 720p), bước Lời gốc → Đọc giọng (kỳ vọng bớt ~5 phút cảm xúc) và giai đoạn mã hoá. Test: `KhungTheoNguonTest` (`tests/dung_video/test_khung_hinh_chinh_sua.py`), `tests/giong_noi/test_cam_xuc_song_song.py`, `tests/giong_noi/test_ma_hoa_song_song.py`.

## Chuẩn bị trước lúc máy rảnh, và dò phụ đề gốc song song với dịch (14/12/2026)

Người dùng: "cần 1 giải pháp sẽ có 1 lớp điều phối ... tránh thời gian máy rảnh thì lớp này sẽ bóc video quăng vào hàng đợi xử lý 1 công đoạn cũng được", rồi duyệt "2 và 3".

**Số liệu trước khi làm** (5 phim ~3,4 giờ, đọc qua API): trung bình 179 phút mỗi phim = lời gốc + dò phụ đề 19, dịch 16, đọc giọng 60, dựng 77, khác 7. Trong 24 giờ máy rảnh ~7 giờ, trong đó ~6 giờ vì ổ chứa Kho dưới mức 5 GB của bước dựng.
- **Dò vị trí phụ đề gốc** (`phu-de-goc`, 3,5 đến 8,4 phút) trước chạy xong mới bắt đầu dịch; nay chạy cùng lúc, chỉ bước dựng chờ nó. Ước tính bớt 4 đến 7 phút mỗi phim.
- **Lớp chuẩn bị trước** (`tu_dong_hoa/services/chuan_bi_truoc.py`): phim đã chuẩn bị đủ thì lần chạy thật còn khoảng phần dựng (~84 phút, **ước tính, CHƯA đo trên video thật**). Nó KHÔNG làm máy nhanh hơn, chỉ lấp lúc rảnh: máy bận suốt thì lợi rất ít.

**Quyết định (đừng đổi nếu không có số đo mới):**
- Vẫn MỘT video chạy thật một lúc. Lúc máy đang đọc giọng / dựng chỉ chuẩn bị việc chờ mạng; đọc giọng hay OCR chồng lên việc CPU thì chỉ làm phim chính chậm lại (quy tắc "không chồng hai việc CPU" ở trên).
- Chỉ 2 phim kế tiếp (`so_phim`): đổi giọng / cách dịch là phần chuẩn bị mất tác dụng, và dịch trước tiêu hạn mức Claude sớm hơn.
- Ngưỡng ổ đĩa riêng 2 GB (`CHUAN_BI_O_DIA_GB`), thấp hơn 5 GB của bước dựng, và bỏ qua giới hạn thành phẩm tồn: đó chính là lúc máy rảnh nhiều nhất.
- Quy trình giữ video gốc, video sắp bị chia thành nhiều phần, quy trình tạm dừng hoặc không có việc lịch đang bật thì không chuẩn bị.
- Lỗi lúc chuẩn bị không ghi vào video (thử lại sau 30, 60 phút, tối đa 3 lần), lần chạy thật mới báo lỗi cho người dùng.

**Đo CPU lúc dựng (14/12/2026, phim thật, 3 lần x 24 giây):** ffmpeg dùng 3,5 đến 3,9 trên 8 luồng, cả máy 61 đến 72%, tức còn dư khoảng một phần ba. Nhưng khi có việc khác đẩy máy lên 95% thì ffmpeg tụt còn 2,8 luồng (chậm ~24%). Vậy đọc giọng trước cho phim sau NGAY trong lúc dựng (một tiến trình VieNeu) CÓ THỂ có lợi, CHƯA làm: cần đo hai kiểu trên cùng một phim rồi mới quyết; khi đó đổi `may()` để bước dựng cho phép mức `doc`.

**Cách kiểm lại:** phim đã có nhãn "Đã đọc giọng" ở `/lich?tang=xu_ly#hang-doi`, lần chạy thật của nó phải ghi "Dùng bản đã lưu" ở Lời gốc, không gọi AI dịch, không đọc lại giọng. Khác đi nghĩa là khoá bộ nhớ đệm lệch: so tham số `_build_request` của hai bên trước.

- **"ffmpeg lỗi khi ghép: Cannot allocate memory" (-12) khi dựng phim ~3 giờ 1080p (20/12/2026, quy trình «Đệ Nhất Review Phim», video 87836c1a4800): NGUYÊN NHÂN là `-shortest` + HAI luồng tiếng (lồng tiếng + tiếng gốc), ĐÃ SỬA.** Đo khi chạy lại (mỗi 5 giây): ffmpeg 3 → 9,6 → 15,9 → 21,6 → 28 GB trong ~3 phút (~190 MB/giây = khung 1080p thô dồn lại), đầu ra đứng yên ở giây ~10 (`dub.mp4` chỉ 3,4 MB), Windows nới bộ nhớ ảo tới 41 GB vẫn hết; lần nào chạy lại cũng thế, KHÔNG phải máy đầy sẵn hay thiếu RAM. Khoanh bằng lệnh thật trên file của tác vụ (ffmpeg 9.0.2, mỗi biến thể ≤ 60 giây): bỏ che hay bỏ phụ đề vẫn phình; bỏ hai luồng tiếng + `-shortest` thì 824 MB; chỉ tiếng Việt + `-shortest` 1,7 GB, chỉ tiếng gốc + `-shortest` 0,9 GB, cả hai tiếng KHÔNG `-shortest` 0,8 GB, đều chạy; lệnh đầy đủ thay `-shortest` bằng `-t <độ dài>` đứng yên 832 MB, ~2x thời gian thực. Dữ liệu giả (testsrc, sine mono, cả mp4 hình + tiếng chung file) KHÔNG tái hiện được, nên gặp lỗi kiểu này thì chạy lệnh thật theo từng biến thể thay vì giả lập. Sửa ở `long_tieng._buoc_dung_video`: từ 2 luồng tiếng trở lên KHÔNG thêm `-shortest`, cắt bằng `-t total` (hoặc `-t cut_end` đã có); một luồng tiếng giữ `-shortest` như cũ (đường cắt đầu/cuối trong đồ thị cần nó). Test: `test_hai_luong_tieng_khong_dung_shortest` (`tests/giong_noi/test_long_tieng_e2e.py`). `tom_tat_loi_ffmpeg` trả `LOI_HET_BO_NHO` (câu tiếng Việt) khi stderr có ENOMEM.
