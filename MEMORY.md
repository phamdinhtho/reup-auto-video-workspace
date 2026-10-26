# MEMORY.md — AutoReup

Memory của project này lưu ở file này (không dùng `~/.claude/projects/.../memory`). Ghi thêm mục mới vào cuối, giữ ngắn, mỗi mục nêu lý do và cách áp dụng.

## Chạy local, không Vercel

Từ 2026-10-04 người dùng nói không deploy Vercel nữa, project chỉ chạy local (`./run-mac.sh`), chỉ một mình họ dùng. Đã dọn xong (2026-10-12): `AGENTS.md`, `backend/CLAUDE.md`, `README.md` và `docs/` không còn ràng buộc/mô tả theo Vercel hay serverless (api/index.py, vercel.json, maxDuration, "chỉ ghi được /tmp", "không có ffmpeg"...), và code cũng không còn nhánh `VERCEL` nào (đã grep). Gặp lại mô tả kiểu đó trong tài liệu thì coi là lỗi thời.

- **Why:** các ràng buộc serverless (không ffmpeg, giới hạn thời gian, chỉ ghi /tmp) không còn áp dụng, nên có thể dùng giải pháp chỉ chạy local (gọi CLI `claude -p` bằng gói đăng ký, ffmpeg, ghi file cục bộ).
- **How to apply:** tính năng mới mặc định chạy local, không cần giữ tương thích Vercel hay serverless.

## Dịch bằng Claude CLI (ĐÃ BỎ 16/10/2026)

Người dùng đã yêu cầu xoá Claude CLI khỏi danh sách trình dịch (mục 3 ở trang AI dịch); `_claude_cli`, `_translate_claude`, `TRANSLATE_CLAUDE_CLI`, `CLAUDE_BIN` không còn. Chuỗi dịch hiện là DeepSeek web → API key → Google. Nội dung bên dưới chỉ còn là lịch sử.

Người dùng muốn dịch tiêu đề/nội dung sang tiếng Việt **tự nhiên**, không sát chữ như Google Translate, và muốn dùng hạn mức gói Claude Code thay vì trừ credit API. Đã làm (commit 43ed739): `translate_texts` gọi `claude -p` mặc định, tự tìm CLI (CLAUDE_BIN → PATH → extension VS Code), lỗi thì hiện banner `#ai-warn` rồi quay về Google.

- **Why:** API key trừ credit; điều khoản không cho dùng token gói đăng ký trong app khác/Agent SDK, nên chọn cách gọi chính CLI cho một người dùng trên máy mình.
- **How to apply:** không đề xuất SDK `anthropic` trừ khi người dùng cần API key; giữ prompt "dịch theo ý, giọng bản xứ".

## Tự commit khi xong

Làm xong và đã tự kiểm tra một thay đổi thì tự `git commit` luôn, không hỏi lại hay chờ người dùng bảo.

- **Why:** người dùng đã phải nhắc nhiều lần ("commit lại các thay đổi", "ok xong rồi thì commit", rồi nói thẳng "làm xong rồi tự commit luôn"); hỏi lại chỉ tốn thêm một lượt.
- **How to apply:** sau mỗi tính năng hoặc sửa lỗi hoàn chỉnh, đã chạy kiểm tra, thì `git add` các file liên quan và commit với thông điệp tiếng Việt, đúng phong cách lịch sử repo, kèm dòng Co-Authored-By theo hướng dẫn của phiên. Không tự `git push`. Không gộp thay đổi của việc khác chưa xong vào cùng commit. Vẫn báo lại hash commit và tóm tắt trong câu trả lời.

## Lộ trình giai đoạn

Lộ trình làm từng giai đoạn, mỗi việc commit riêng (không push). Nguồn: so sánh với AlexDownloadVideo và AlexTransVideo (10/2026).

- **Đã xong (giai đoạn 1 đến 3):** dán nhiều link vào Kho (`/api/library/batch`), chọn từng video của kênh, nhập cookie qua Cài đặt, Kho làm nguồn xử lý (`EditSource.kind="library"`), chọn nhiều mục Kho → hàng đợi Quy trình, phụ đề cứng tự vẽ bằng Pillow (`services/burnsub.py`) có kiểu chữ, thể loại dịch, nhạc nền + trộn tiếng gốc. Đã chạy thật trọn chuỗi trên một video TikTok 25 giây (~100 giây, nhận dạng giọng chiếm ~60 giây). Sau đó thêm "Dừng để duyệt phụ đề gốc" (`wfr*` trong flow.js, `features/cue-tools.js`).
- **Giai đoạn 4 đã xong:** công cụ sửa phụ đề ở tab Chỉnh sửa, chia/nối video trong Kho (`services/mediatools.py`, kết quả ở nhóm ClipNest / Đã xử lý), watermark chữ (`EditJob.watermark`).
- **Còn lại:** danh sách kênh Douyin (rủi ro cao, cần thử nghiệm trước); nhạc nền cho Quy trình 2 và khung lồng tiếng ở trang Tải video.
- **Đã quyết định HOÃN (10/2026): OCR phụ đề cứng**, vì phần cứng (i7 đời 2014) chưa đáp ứng; người dùng bảo ghi lại để làm sau, không đề xuất làm ngay. Đã tìm hiểu API ngoài: Google Video Intelligence đã khai tử (14/9/2026), AWS Rekognition không hỗ trợ tiếng Trung, Alibaba IMM không đọc chữ in trên hình; hướng đã chốt là chạy tại máy (Apple Vision qua `ocrmac` hoặc RapidOCR) rồi đưa vào bước duyệt phụ đề. Chi tiết ở `docs/chua-lam.md`; chỉ mở lại khi có máy mạnh hơn hoặc người dùng yêu cầu.

- **Why:** người dùng chọn đi "từng cái" có quy trình ghép lại, ưu tiên ghép Kho với xử lý.
- **How to apply:** khi người dùng hỏi "làm gì tiếp", đề xuất theo thứ tự trên; Kho là điểm nối, mọi tính năng xử lý mới nên nhận nguồn từ Kho.

**Giới hạn đã biết:**
- ffmpeg Homebrew bản gọn trên máy không có libass/drawtext, nên phụ đề cứng dùng Pillow.
- Danh sách video kênh Bilibili (`recArchivesByKeywords`) bị Bilibili chặn 412 tạm thời khi gọi dồn, chỉ lấy được tối đa 30 video, `pn` và `ps` > 30 bị từ chối; đã kiểm chứng ngày 10/10/2026: một lần gọi `ps=30` cắt theo `offset` chạy được (offset 18 ra 12 video rồi hết); Bilibili chặn tạm vài chục phút nếu gọi dồn.
- Nhận dạng giọng (whisper `small`) sai nhiều khi video là bài hát; cần sửa phụ đề trước khi dịch/lồng tiếng.
- Mã file nhạc tải lên hết hạn sau 6 giờ.

## Bilibili hay trả 412: giảm số lần gọi, không đổi header

Người dùng gặp "Bilibili đang tạm chặn truy cập (412)" ở kênh đã lưu dù vào Bilibili bằng trình duyệt thì bình thường, nên muốn hạn chế tối đa lỗi này. Đã làm (10/2026): lớp bảo vệ trong `services/discover.py` (nhớ kết quả 5 phút, dùng lại `buvid` 1 giờ, nghỉ 10 phút sau 412), dùng chung cho Khám phá và danh sách kênh; một lần mở kênh Bilibili trước đây tốn 2 lời gọi mỗi lần bấm, giờ tối đa 2 lời gọi mỗi 5 phút.

- **Why:** Bilibili chấm điểm rủi ro theo tần suất yêu cầu ẩn danh từ một IP; gọi dồn (mở kênh, "Xem thêm", crawl, Khám phá) dễ bị chặn vài chục phút, còn gọi tiếp khi đang bị chặn chỉ kéo dài thêm. Một lần thử thêm `Origin`/`Accept`/`Accept-Language` giống trình duyệt thì bị 412 ngay (cùng lúc `User-Agent` + `Referer` vẫn ổn); chỉ có một mẫu nên chưa kết luận chắc do header, vì vậy giữ đúng hai header cũ.
- **How to apply:** mọi lời gọi API Bilibili mới phải đi qua `_bilibili_json` + `bilibili_cached`, không gọi thẳng. Muốn bớt 412 hơn nữa thì dùng cookie tài khoản phụ (Cài đặt → Cookie) hoặc tăng `BILIBILI_CACHE_TTL`; đừng thêm header thử.

## Ghép với Social Content Studio (10/2026)

Người dùng muốn ClipNest xử lý video và Studio (repo `social-content-studio`) đăng lên nền tảng theo quy trình, từ reup đến đăng, gồm cả YouTube. Đã làm phía ClipNest: bước "Gửi sang Studio" cuối quy trình (`WorkflowOptions.studio`), nút gửi tay ở Kho, dấu `publish`, đồng bộ trạng thái và link đã đăng. Studio nhận bằng `POST /api/clipnest/nhan` vào page `che_do: "reup"`.

- **Why:** luật của page tự quay trong Studio (luật 53, A2/H50) chặn clip reup, nên Studio có chế độ page riêng; ClipNest làm nhạc trưởng (lịch, thử lại, chống trùng) vì đã có sẵn.
- **How to apply:** Studio là bên duyệt và đăng, ClipNest không tự đăng. Chưa có: caption tự động (Studio còn nhờ Claude xem frame bằng tay), khung giờ đăng. Đã có (12/10/2026): tự đồng bộ và tự gửi lại mục lỗi tối đa 3 lần (`studio.auto_sync`), Studio tắt thì chờ không tốn lượt. Giao diện Kho và Cài đặt đã có bộ kiểm tra trình duyệt thật (`tests/browser/`).

## whisper.cpp đã cài trên máy Windows (13/10/2026)

Quy trình theo lịch báo lỗi "Video không có phụ đề và máy chưa có bộ nhận dạng giọng nói" vì máy Windows chưa có whisper (trên Mac đã `brew install whisper-cpp`). Đã cài theo lựa chọn của người dùng: `D:\Tools\whisper\bin\Release\whisper-cli.exe` (bản `whisper-bin-x64.zip` thẻ `b5454`, SHA-256 đã kiểm) và mô hình `data\models\ggml-small.bin` (487.601.967 byte). `run-windows.bat` tự đặt `WHISPER_BIN` nếu thấy `\Tools\whisper\bin\Release\whisper-cli.exe` cùng ổ; `stt.py` đọc `WHISPER_BIN`. Đã chạy thật: video Bilibili 207 giây nhận dạng xong sau 218 giây, ra tiếng Trung đúng.

- **Why:** video Bilibili không có phụ đề nên mọi mục trong quy trình cần nhận dạng giọng; máy i7 đời 2014 chạy khoảng 1 lần thời lượng nên 18 video dài sẽ mất nhiều giờ (chạy một quy trình tại một thời điểm).
- **How to apply:** mục Kho lưu tách riêng hình và tiếng thì nhận dạng từ file tiếng (`track: "audio"`), file hình không có âm thanh (ffmpeg báo "Output file does not contain any stream"). Muốn nhanh hơn thì cấu hình `TRANSCRIBE_API_KEY` (OpenAI/Groq) thay vì whisper tại máy.

## Chạy trên Windows, cài mọi thứ vào ổ D

Người dùng chạy ClipNest trên Windows và muốn phần mềm cài thêm nằm ở ổ D, không để ổ C. Đã cài ffmpeg 9.0.2 (Gyan.FFmpeg) bằng `winget install --id Gyan.FFmpeg -e --location "D:\Tools\ffmpeg"`; `run-windows.bat` chạy được, `.venv` và `data/` nằm sẵn trong thư mục project trên D.

- **Why:** ổ C hạn chế dung lượng; kho video, mô hình nhận dạng giọng và công cụ đều nặng.
- **How to apply:** khi hướng dẫn hoặc tự cài công cụ cho Windows (ffmpeg, whisper, Python...), dùng `--location` hoặc thư mục dưới `D:\Tools\`; dữ liệu lớn dùng `DATA_DIR` trỏ sang ổ D. Python gốc của `.venv` hiện vẫn ở `C:\Users\Admin\AppData\Local\Programs\Python\Python314` (chỉ nhẹ, chưa ai yêu cầu chuyển).

## Dịch dự phòng Google bị 429 khi gọi bằng yt-dlp (đã sửa 13/10/2026)

Dịch dự phòng của `services/translate.py` trả `error: true` hết vì Google Translate trả 429 cho `ydl.urlopen`, trong khi `urllib` thường cùng URL nhận 200. Đã chuyển `_google_json` sang `urllib` trước, chỉ nhờ yt-dlp khi lỗi kết nối/chứng chỉ (`tests/test_translate_google.py`).

- **Why:** cấu hình AI của người dùng đang sai tên model nên mọi lần dịch rơi về Google; lỗi bị nuốt (`except Exception`) nên giao diện chỉ thấy chữ không đổi.
- **How to apply:** gặp "dịch không đổi chữ" thì kiểm tra `POST /api/translate` có `error: true` không trước khi đổ lỗi cho nội dung. Đừng gọi Google Translate bằng yt-dlp. Người dùng vẫn nên sửa model ở Cài đặt → AI dịch (đang cảnh báo "Không tìm thấy model hoặc địa chỉ API").

## Thay chữ Trung trên ảnh bìa bằng tiếng Việt: ĐÃ LÀM vào app (13/10/2026, nút "Ảnh bìa Việt" ở Kho)

Đã đưa vào app (`services/thumbtext.py`, `pages/library/thumbvi.js`), cài `rapidocr`/`onnxruntime`/`opencv-python-headless` vào `.venv` và `requirements-local.txt`. Đã nối thêm (13/10/2026): công tắc `thumb_vi` trong quy trình theo lịch và gửi kèm sang Studio qua `POST /api/clipnest/anh_bia` (Studio lưu `.bia`, YouTube tự đặt ảnh bìa; Facebook Reels chưa dùng). Bản thử ban đầu:

Người dùng muốn ảnh bìa (thumbnail) chữ Trung được thay bằng tiếng Việt khi qua quy trình. Thử riêng ở `D:\Tools\ocr-spike\venv` (RapidOCR 3.10 + onnxruntime CPU + OpenCV, Python 3.14, không đụng `.venv` dự án): OCR một ảnh 2560×1440 mất khoảng 1,6 đến 2,3 giây, tiêu đề lớn đọc đúng độ tin cậy ~1.0; chữ trắng viền đen xoá bằng `cv2.inpaint` rồi vẽ chữ Việt bằng Pillow cho kết quả tốt; chữ cách điệu màu (tiêu đề cam) và bong bóng thoại nhiều dòng thì chưa đạt.

- **Why:** khác OCR phụ đề cứng của video (hoãn vì hàng trăm khung hình), ảnh bìa chỉ một ảnh nên máy cũ vẫn chịu được.
- **How to apply:** nếu làm: gộp các hộp OCR liền kề thành một cụm trước khi dịch; mặt nạ lấy thành phần trắng không chạm viền rồi giãn đúng độ dày viền (đừng lấy mọi điểm trắng/đen, sẽ làm nhoè mặt và tóc); ép nguồn `zh-CN` khi dịch (tự nhận ngôn ngữ đã dịch "人上人" thành "jonin"); chỉ thay chữ lớn (cao > 4,5% ảnh), giữ chữ in trên bao bì; lưu bản mới cạnh ảnh gốc, không ghi đè. Thư viện OCR là phụ thuộc mới nên phải hỏi người dùng trước khi thêm vào `requirements-local.txt`.

## AI dịch: trang riêng ai.html, model lấy động, key Gemini của người dùng bị Google từ chối (13/10/2026)

Người dùng muốn quản lý key và chọn model tự động thay vì gõ tay, nên làm trang `ai.html` (nhiều key, một key đang dùng, model tải qua `GET {địa chỉ}/models`, nút Kiểm tra kết nối ở form thêm, sửa và từng key). Dùng cả cho model đặt tên mới liên tục: `gemini-2.5-flash` đã "không còn mở cho key mới" (404), nên giá trị gợi ý trong `AI_PROVIDERS` có thể lỗi thời.

- **Why:** liệt kê model qua `/models` thành công không có nghĩa là gọi được: với hai key Gemini khác nhau của người dùng, 18 model đều lỗi khi dịch (403 "project has been denied access" cho model mới, 404 cho model cũ, 429 hạn mức cho vài model); đây là phía Google/tài khoản, không phải lỗi ClipNest.
- **How to apply:** khi người dùng báo lỗi model "chọn từ danh sách mà vẫn lỗi", bảo bấm Kiểm tra kết nối và đọc lý do (đã dịch sẵn trong `_ai_error_message`); gợi ý tạo key ở project mới/tài khoản Google khác hoặc dùng nhà cung cấp khác qua "Khác (tương thích OpenAI)". Đừng đổi `AI_PROVIDERS` model gợi ý mà không thử bằng key thật. Không bao giờ ghi key người dùng dán trong chat vào file, memory hay commit.

## Quy trình chuẩn `pipeline.py` (13/10/2026)

Người dùng muốn "1 flow chuẩn gọn gàng và có thể cải tiến mở rộng", sau khi đánh giá bản đặc tả VietFlow Studio (React/SQLite, đã quyết định KHÔNG viết lại; chỉ lấy ý tưởng đồ thị công đoạn). Đã làm: `services/pipeline.py` (`STAGES`: download → transcript → translate → voice → render → edit → qc, cộng cover và publish), chữ ký công đoạn để tính `stale`, `item["stages"]` trong chỉ mục, `library.update_stages`, bộ nhớ đệm bản dịch `<tiêu đề>.tr.json` (`save_translation`/`get_translation`, chỉ lưu khi mọi dòng dịch được), `dub` ghi `job["phase"]`, `workflows._mark`/`_mark_job_result`, API `GET /api/library/{id}/stages` và `POST …/stages/{key}/rerun`, tài liệu `docs/quy-trinh-chuan.md`.

- **Why:** logic "video qua những bước nào" nằm rải rác ở workflows.py, dub.py và `wfRunOne` (frontend); không có chỗ nào trả lời "đổi giọng thì phải làm lại những gì".
- **How to apply:** thêm công đoạn = một dòng `Stage` + gọi `_mark`, đừng thêm danh sách thủ công ở nơi khác. Giao diện đã có (13/10/2026): mục "Các bước xử lý" trong hộp xem video của trang Kho (`pages/library/stages.js`, nút "Chạy lại từ bước này"); danh sách lấy hết từ API nên thêm công đoạn ở `pipeline.py` là tự hiện; backend tự chọn quy trình theo `flow.by` (`workflows.lookup`). Bản tiếng đã đọc và mix lưu cạnh video (`<tiêu đề>.voice/<ngôn ngữ>.mp3|m4a`, `library.get_voice/save_voice/clear_voice`, khoá `dub._voice_key` = băm lời dịch + giọng + tốc độ + độ dài + trộn tiếng gốc + mức chuẩn hoá; không lưu khi có nhạc nền hoặc còn dòng đọc lỗi) nên đổi tuỳ chọn dựng/chỉnh sửa/ảnh bìa không đọc giọng lại. `tests/test_dub_e2e.py` chạy thật cả tác vụ lồng tiếng (ffmpeg thật, giọng và dịch giả): chạy lại không dịch/đọc lại, đổi tốc độ thì đọc lại nhưng không dịch lại. **Chưa làm:** lưu kết quả trung gian của `render`/`edit` (đổi tuỳ chọn dựng vẫn dựng video lại), luồng chạy tay ở tab Quy trình chưa ghi công đoạn. Đề xuất tiếp: cho tab Quy trình gọi backend để bỏ logic trùng với `wfRunOne`.

## Khung lồng tiếng ở trang Tải video cũng đi cùng đường; Quy trình 2 cố ý để riêng (13/10/2026)

`dubbox.js` giờ: `librarySaveLink` → `libraryTranscript` (`source: "asr"` khi chọn "Luôn nhận dạng giọng nói") → `libraryProcess` (kèm `make_zip`, `mux_video`), cùng ba hàm dùng chung ở `shared/api.js` với tab Quy trình. Đã xoá `viFirst`, `isCnPlatform`, `CN_PLATFORMS` khỏi JS (ngôn ngữ đích và bỏ tiếng gốc do server quyết định theo ngôn ngữ nghe được, không còn đoán theo nền tảng). **Quy trình 2 (`swap.js`) không đưa vào:** nó chỉ tách mp3 và ghép clip bằng `/api/edit/*`, không có quyết định nào trùng với quy trình chuẩn; dẫn nguồn qua Kho chỉ làm Kho đầy clip tạm. Đừng đề xuất lại trừ khi người dùng muốn Quy trình 2 có trạng thái công đoạn.

## Chạy tay và chạy theo lịch là MỘT đường (13/10/2026, "mục 2")

Người dùng chọn hợp nhất luồng chạy tay ở tab Quy trình với quy trình theo lịch. Đã làm: `workflows.gather_cues` (bản đã lưu → phụ đề YouTube → nhận dạng giọng nói), `_build_request` nhận thêm `cues/cues_lang/cues_by`, `start_transcript_job` (tác vụ kind `stt`, kết quả `{lang, cues, by}`) và `process_now`; endpoint `POST /api/library/{id}/transcript` và `/process`; `wfRunOne` (public/js/pages/flow/run.js) chỉ điều phối: link được lưu vào Kho trước (`wfSaveToLibrary`) rồi đi cùng đường với mục Kho. Đã xoá khỏi JS: `splitForTranslate`, `wfTranslate`, `wfTranslateMeta`, `guessLangFromText`, phần nhận diện ngôn ngữ và dựng body.

- **Why:** cùng một quy tắc (ngôn ngữ nguồn, bỏ tiếng gốc, ngôn ngữ đích, dịch tên/mô tả) từng nằm ở hai nơi (JS và Python) phải sửa song song; chạy tay cũng không ghi trạng thái công đoạn nên không hiện ở "Các bước xử lý".
- **How to apply:** đổi quy tắc xử lý thì sửa `_build_request`, đừng thêm logic quyết định vào JS. Video chạy tay giờ có trạng thái công đoạn (watcher `_watch_job`). Phát hiện khi làm: `job["phase"]` bị ngôn ngữ chạy song song ghi đè (đã sửa bằng khoá `_phase_locked`: chỉ lỗi đầu tiên được ghi); `wfLibraryAnalysis` trước đây luôn trỏ ảnh bìa nên 404 với mục không có ảnh. Còn lại: Quy trình 2 (`swap.js`) và khung lồng tiếng ở trang Tải video (`dubbox.js`) vẫn có luồng riêng; `wfResume` còn nhánh phân tích link cho tác vụ cũ không có `libId`.

## Gói 2 của pipeline (13/10/2026): lời gốc lưu theo mục, whisper nhanh hơn, ghép numpy, QC thành phẩm

**Đã xong:** (1) lời gốc nhận dạng lưu cạnh video (`library.save_cues`/`get_cues`, `<tiêu đề>.cues.json`), quy trình theo lịch nhận dạng một lượt ngay trong `_build_request` (`_transcribe_item`, huỷ được qua `run["pre_job"]`) rồi truyền `cues` cho tác vụ lồng tiếng, bỏ lượt `-dl` riêng; (2) whisper.cpp chạy `-bs 1 -bo 1 -sns` và `--vad` khi có `data/models/ggml-silero-v5.1.2.bin` (`WHISPER_FAST=0` tắt); (3) `dub._compose_track` giải mã song song bằng numpy (150 dòng: 8,9s → 3,3s, kết quả giống hệt), bản thuần Python còn làm dự phòng; (4) `dub._qc_video` (ffprobe + volumedetect) chạy trước khi báo xong: thiếu hình/tiếng, câm, lệch thời lượng quá max(5s, 15%) thì tác vụ lỗi.

- **Why:** đo thật trên máy này: whisper small mặc định 35,3s cho 60s âm thanh, còn 22,1s với cờ nhanh (văn bản giống 91 đến 94%); **`h264_qsv` KHÔNG nhanh hơn** `libx264 veryfast` (7,1s so với 6,5s trên 40s video HEVC 1440x1080 → 1080x1920), vì nút thắt là giải mã HEVC và lọc hình trên CPU nên đã bỏ khỏi gói. Đừng đề xuất lại QSV trừ khi nguồn là H.264 và đã đo.
- **How to apply:** gói 3 còn lại: tách giọng (`audio-separator[cpu]`, tuỳ chọn), `rubberband` thay `atempo` (trần 1,8x), dịch theo ngân sách thời lượng; A/B `sherpa-onnx` + SenseVoice cho tiếng Trung. Luồng chạy tay ở tab Quy trình (flow.js) chưa dùng lời đã lưu, mới chỉ quy trình theo lịch và tác vụ lồng tiếng có nguồn là mục Kho.

## Đánh giá pipeline reup và "gói 1" chất lượng đầu ra (13/10/2026)

Người dùng nhờ đánh giá pipeline A → video mới đăng nền tảng B và đề xuất thư viện tốt hơn; đã chốt làm theo gói. **Gói 1 đã xong:** (1) dòng TTS đọc lỗi được đọc lại một lượt, quá `TTS_MAX_FAIL` (10%) thì tác vụ lỗi, ít hơn thì ghi cảnh báo vào `result.warnings` và hiện ở ghi chú của quy trình; (2) `AutoEdit.format`/`fit` (reels 9:16 / youtube / square) để quy trình theo lịch đổi khung hình, chọn ở mục Chỉnh sửa tự động; (3) `loudnorm` (-16 LUFS, `DUB_LOUDNESS=0` tắt) cho từng bản tiếng; (4) `-map_metadata -1` khi dựng video lồng tiếng và khi ghép hình/tiếng; (5) `yt-dlp[default,curl-cffi]` và `platforms.ytdlp_opts` bật JS runtime (node/deno/bun) cho YouTube.

- **Why:** trước đây video thiếu giọng vẫn báo "xong", quy trình theo lịch không ra được 9:16 dù đích là Reels/Shorts, âm lượng lệch giữa các video, metadata nguồn đi theo file. Thử thật: client YouTube không cần JS vẫn chạy (chưa lỗi), nhưng đó là đường dự phòng sắp bị bỏ. Máy Windows đo được: i3-10100, 24 GB RAM, UHD 630 (ffmpeg Gyan full có `h264_qsv`, `librubberband`, `libass`, `loudnorm`).
- **How to apply:** các việc còn lại theo thứ tự đã đề xuất. **Gói 2:** whisper.cpp thêm `--vad`/`-bs 1 -bo 1`/`-sns`/`-mc 0` và bỏ lượt `-dl` riêng, lưu transcript (cues) theo mục Kho để chạy lại không nhận dạng lại, ghép tiếng bằng numpy thay vì mỗi dòng một ffmpeg, `h264_qsv` có fallback, QC đầu ra (thời lượng, `silencedetect`). **Gói 3:** tách giọng bằng `audio-separator[cpu]` (tuỳ chọn, chưa đo tốc độ), `rubberband` thay `atempo` (trần 1,8x hiện quá gấp), dịch theo ngân sách thời lượng. Thử A/B `sherpa-onnx` + SenseVoice cho tiếng Trung trước khi đổi ASR (chưa có số đo). Không đề xuất kỹ thuật né nhận diện bản quyền (lật hình, đổi pitch...).

## Giao diện làm lại theo mẫu VietFlow Studio (13/10/2026)

Người dùng gửi ảnh mẫu VietFlow Studio (dark navy, thanh bên có mô tả, thanh trên có ô tìm, dải 9 bước) và bảo "làm lại theo giao diện mẫu". Đã làm: bảng màu navy/xanh, thanh bên + thanh trên mới, dải công đoạn và "video đang theo dõi" ở Tổng quan (dữ liệu thật từ quy trình chuẩn). **Không** thêm trang mà ClipNest không có backend (Nhận dạng, TTS, Ảnh bìa, YouTube Studio, Đánh giá, chuông, avatar, CPU/RAM trong mẫu); thanh bên chỉ gồm trang thật.

- **Why:** trước đó người dùng đã chốt không viết lại theo đặc tả VietFlow (React/SQLite), chỉ lấy ý tưởng; 9 công đoạn của mẫu trùng đúng 9 `STAGES` của `pipeline.py` nên ánh xạ được.
- **How to apply:** muốn thêm phần nào của mẫu (preview + timeline, nhật ký xử lý, thông tin hệ thống) thì hỏi dữ liệu lấy từ đâu trước; chưa làm lại các trang con (Quy trình, Kho, Chỉnh sửa, Lịch) theo bố cục mẫu, chúng chỉ đổi màu và khung.

- **Theme tối (13/10/2026):** người dùng chê bản navy/xanh "xanh quá, giống theme AI design". Đã đổi sang than chì trung tính + màu nhấn cam đất (`--btn` #bf5a35), bỏ gradient/glow/đổ bóng. Muốn đổi màu nhấn chỉ sửa `--primary`, `--primary-soft`, `--primary-text`, `--btn` ở `:root`. Tránh quay lại xanh dương/tím, gradient, hiệu ứng phát sáng.

## Thương hiệu hiển thị là AutoReup (13/10/2026)

Người dùng bảo "sửa Thương hiệu ClipNest thành AutoReup". Đã đổi chữ hiển thị trên giao diện: tiêu đề trang, thanh bên, mô tả, hộp Cài đặt, trang Kho/Lịch. **Giữ nguyên "ClipNest"** ở: tên nhóm dữ liệu (`platform === "ClipNest"`, thư mục `ClipNest/Thành phẩm`, `ClipNest/Đã xử lý`), khoá `localStorage` `clipnest-*`, tên repo/thư mục/mã, `README.md`, `docs/`, `AGENTS.md`.

- **Why:** đổi tên nhóm dữ liệu hay khoá lưu trữ sẽ làm mất liên kết với thành phẩm và cài đặt đã có (cần migrate); người dùng chỉ yêu cầu thương hiệu.
- **How to apply:** chữ mới hiển thị cho người dùng dùng "AutoReup". Muốn đổi cả tên nhóm Kho thì phải hỏi và viết migrate chỉ mục `index.json` + thư mục; tài liệu và README chưa đổi, hỏi trước khi sửa.

## Thư mục dự án đổi từ clipnest/ sang autoreup/ (13/10/2026)

Người dùng tự đổi tên thư mục `clipnest/` thành `autoreup/` trong workspace (IDE tự thay tham chiếu ở `AGENTS.md`, `MEMORY.md`, `README.md`, `.gitignore` ở gốc). `.venv`, `data/`, `cookies/` đi theo thư mục; server chạy lại bình thường từ đường dẫn mới, 268 test và bộ kiểm tra trình duyệt đều qua. Tên repo GitHub (`video-tool-workspace`) không đổi. Tài liệu trong repo (README, docs/, AGENTS.md, backend/CLAUDE.md) vẫn gọi "ClipNest" cho tới khi người dùng bảo đổi.

- **Why:** `job.json` lưu đường dẫn tuyệt đối của file tác vụ nên đổi thư mục từng làm tác vụ cũ mất file; đã sửa bằng `jobs._rebase_job_file` (nối phần sau thư mục tác vụ vào thư mục hiện tại). Windows chặn đổi tên khi còn tiến trình có thư mục làm việc bên trong (terminal bash của IDE, server, MCP chạy từ thư mục đó).
- **How to apply:** đừng gắn cứng đường dẫn tuyệt đối vào dữ liệu lưu; muốn lưu đường dẫn thì lưu tương đối so với `DATA_DIR`/`LIBRARY_DIR`. Đổi tên thư mục lần nữa thì dừng server và đóng terminal trong thư mục trước.

## Bilibili 412: đã đo, giả vân tay TLS không giúp; giải pháp nhiều lớp (13/10/2026)

Người dùng gặp lại "Bilibili đang tạm chặn truy cập (412)" khi mở kênh và muốn cách triệt để, có thể giả lập trình duyệt. Đã đo trực tiếp: `curl_cffi` `impersonate="chrome"` (cả `chrome131`) bị 412 ở `recArchivesByKeywords` trong khi `urllib` thường cùng lúc qua (30 video); endpoint nhẹ `finger/spi` thì mọi kiểu đều qua. Vì vậy 412 là rủi ro theo tần suất/danh tính, không phải thiếu vân tay. Đã làm: trạng thái bền `data/bilibili.json`, danh sách kênh nhớ 30 phút và dùng lại bản cũ khi bị chặn (`stale_at` + ghi chú ở giao diện), nghỉ lâu dần 10 phút → 2 giờ, giãn cách yêu cầu, và đường dự phòng Edge/Chrome thật không giao diện (`services/trinh_duyet_bilibili.py`). Đã thử thật: hồ sơ trống 4 giây, lấy đủ 30 video, cứu được một 412 giả lập.

- **Why:** trình duyệt thật mở cả trang kênh tự bắn hàng chục yêu cầu tới Bilibili nên chính nó tạo đợt dồn và bị 412 (đo được); dùng `robots.txt` + tự xin `buvid` chỉ tốn 3 yêu cầu. Các đợt 412 kéo vài giây đến vài chục phút, thử lại cách nhau vài giây trong cùng phiên đôi khi qua.
- **How to apply:** mọi API Bilibili mới đi qua `_bilibili_json` + `bilibili_cached`; không thêm header kiểu Chrome hay impersonate vào yêu cầu trực tiếp. Muốn bớt 412 hơn nữa thì nhập cookie đăng nhập tài khoản phụ (Cài đặt, Cookie) để có hạn mức cao hơn ẩn danh. Khi thử tay, cách nhau ít nhất 20 giây và không gọi liên tiếp để khỏi tự gây chặn.

## Video dài vài giờ và tải Bilibili ẩn danh (13/10/2026)

Người dùng dặn video reup về sau có thể dài vài giờ. Đã đo và sửa: (1) lỗi "N bytes read, M more expected" làm crawl Bilibili dừng sau 5 video: `_download_stream` chỉ gửi một GET, không Range/thử lại; nay tải theo đoạn Range 4 MB, đọc khối 16 KiB, nối tiếp khi bị cắt, kiên nhẫn tới ~25 phút không có byte mới. (2) CDN Bilibili ẩn danh cho ~16 MB rồi từ chối kết nối mới ~1,5 phút; bộ tải gốc của yt-dlp cũng tới 96,9% rồi bỏ cuộc; tải thử 21 MB mất 140 giây (~150 KB/s trung bình). (3) `DUB_MAX_CUES` 600 từng cắt IM LẶNG lời thoại sau dòng 600; nay 6000 (≈3 giờ) và vượt thì báo lỗi rõ.

- **Why:** video dài cần nhiều giờ tải ẩn danh (1 GB ≈ 2 giờ, 4 GB ≈ 7 giờ ở tốc độ đo được) và nhiều giờ nhận dạng/đọc giọng trên máy i3; nếu để mặc định thì lỗi lặt vặt giữa chừng làm mất cả công.
- **How to apply:** khuyên nhập cookie tài khoản phụ (Cài đặt, Cookie) để CDN bớt ghìm tốc độ; chưa làm tải song song nhiều kết nối (dễ bị phạt nặng hơn) và chưa lưu `.part` để nối tiếp qua các lần chạy lại (mới nối tiếp trong một lần tải). Chia video dài thành phần ngắn (tab Kho, nút Chia thành) trước khi lồng tiếng nếu vượt 6000 dòng. Cần kiểm tra bộ nhớ ghép tiếng (`_compose_track`, mảng int32 theo cả độ dài) với video 3 giờ trước khi hứa chạy được.

## Thứ tự ưu tiên dịch và công tắc Gemini (14/10/2026)

Người dùng cần công tắc bật/tắt Google AI Studio (Gemini) và muốn thấy trình dịch nào đang được ưu tiên. Đã làm: cờ `enabled` chung cho dịch bằng API key (`translate.set_api_enabled`, `PUT /api/translate/api`), `translator_chain()` trả `current` + `chain[]` kèm `GET /api/translate/status`, khối "Thứ tự ưu tiên dịch" đầu `ai.html`. Thứ tự thật: DeepSeek web → API key → Claude CLI → Google (CLI chỉ chạy khi không có hai cái trên).

- **Why:** trước đó phải tự suy ra từ code (CLI nhường chỗ khi có key, web chat nhường tất cả) và muốn thử DeepSeek thì phải xoá key; người dùng chỉ có một key Gemini nên công tắc nằm ở cấp "API key đang dùng" chứ không theo từng nhà cung cấp.
- **How to apply:** thêm trình dịch mới thì thêm một dòng vào `rows` của `translator_chain` đúng thứ tự mà `translate_texts` thử; giữ hai chỗ khớp nhau (đã có test `tests/test_translator_chain.py`). Công tắc áp dụng cả key ở biến môi trường.

## Dịch bằng web chat DeepSeek qua trình duyệt thật (14/10/2026)

Người dùng muốn thay AI dịch bằng DeepSeek hoặc Meta AI, ý tưởng ban đầu là lấy cookie rồi fetch giả lập trình duyệt để gửi nội dung vào phiên chat. Đã chốt (người dùng chọn): điều khiển **trình duyệt thật** qua DevTools, DeepSeek trước. Đã làm: `services/webchat.py`, khối "DeepSeek bằng tài khoản web" ở `ai.html`, công tắc ưu tiên hơn Claude CLI/API key, lỗi thì quay về Google. Meta AI **chưa làm** (thư viện không chính thức `meta-ai-api` chỉ có bản 2024, chưa kiểm chứng được giao thức hiện tại).

- **Why:** cookie một mình không đủ cho chat.deepseek.com (cần Bearer token, proof-of-work cho mỗi tin, có thể có Cloudflare); HTTP thuần phải bám giao thức hay đổi. Đã đo: headless Edge (UA `HeadlessChrome`) bị CloudFront 403, cửa sổ thường vào được, nên dùng cửa sổ thật đặt ngoài màn hình và giữ qua các lô; `userToken` có cả khi chưa đăng nhập nên không dùng làm dấu hiệu.
- **Đăng nhập (cập nhật 14/10/2026):** cửa sổ đăng nhập ban đầu mở kèm cổng gỡ lỗi nên người dùng bị Google/Apple báo "trình duyệt không an toàn" (`navigator.webdriver` = true, đã đo). Đã sửa: cửa sổ đăng nhập mở như Edge thường (`_launch_plain`), người dùng đóng cửa sổ khi xong rồi app mới kiểm tra phiên. Không dùng "xuất cookie bằng extension": cookie một mình không đủ, DeepSeek giữ phiên ở localStorage nữa.
- **Cửa sổ đăng nhập "không có giao diện" (14/10/2026):** cửa sổ mở ở `x = -870` (ngoài màn hình 1920 rộng) vì cửa sổ dịch đặt ngoài màn hình dùng chung hồ sơ và Edge nhớ vị trí. Đã sửa bằng `--window-position=60,40` cho cửa sổ đăng nhập (đo lại: x=60, y=40, thấy được). Server đổi mã mà cửa sổ Edge cũ còn sót thì tiến trình Edge của hồ sơ `deepseek-web` vẫn chạy; phải đóng nó trước khi đăng nhập lại.
- **How to apply:** **đã chạy thật (14/10/2026, ảnh chụp người dùng gửi):** nút Kiểm tra dịch "Hello, how are you today?" → "Chào bạn, hôm nay bạn thế nào?" trong 5473 ms (gồm cả mở cửa sổ), nên đăng nhập, bộ chọn `textarea` / `.ds-markdown` và cách đọc câu trả lời đều đúng. **Chưa đo:** lô 30 dòng, ký tự đặc biệt trong tiêu đề (`*`, `_`, `#`), nhiều ngôn ngữ lồng tiếng chạy song song xếp hàng, lịch sử tài khoản đầy. Khi người dùng báo lỗi thì chỉnh `WEBCHAT_INPUT_SELECTOR`/`WEBCHAT_MESSAGE_SELECTOR` hoặc đặt `WEBCHAT_SHOW=1` để nhìn cửa sổ, đừng đoán tiếp. Cách rẻ và bền hơn vẫn là API chính thức của DeepSeek (tương thích OpenAI, đã dùng được qua nhà cung cấp "Khác" ở ai.html). Không giả UA hay che dấu hiệu tự động hoá để vượt chặn; chưa xoá cuộc trò chuyện sau mỗi lượt (lịch sử tài khoản sẽ đầy).

## Giọng VieNeu cho tiếng Việt (14/10/2026)

Người dùng thấy nhiều kênh có giọng đọc Việt hay hơn HoaiMy/NamMinh (edge-tts chỉ có 2 giọng Việt, đã liệt kê thật: 322 giọng cho mọi ngôn ngữ, `vi-VN` chỉ 2). Đã thử cài **VieNeu-TTS** (Apache 2.0, CPU, 25 giọng), người dùng nghe 10 giọng nổi bật rồi chọn: **Trúc Ly là giọng nữ chính**, nam giữ **Adam bựa** (mặc định) và **Thiện Minh**. Đã tích hợp: `services/vieneu.py`, chạy trong Python 3.12 riêng ở `D:\Tools\vieneu-spike` (venv + mô hình ~570 MB + mẫu nghe thử), `run-windows.bat` tự đặt `VIENEU_PYTHON`/`VIENEU_MODEL_DIR`; hướng dẫn ở `docs/cai-dat.md`.

- **Why:** `vieneu` kéo `kaldi-native-fbank` chưa có bản dựng sẵn cho Python 3.14 của `.venv` (cài lỗi "Failed to configure"), nên không thể `pip install` vào `.venv`; và cache Hugging Face (symlink) làm onnxruntime báo "External data path escapes model directory" nên mô hình phải tải bằng `local_dir`. Đo trên i3-10100: nạp 5 giây, RTF ≈ 0,65 (8 giây âm thanh mất 5 giây), cần ~1 GB RAM khi chạy.
- **How to apply:** muốn mở thêm giọng thì sửa `VOICES` trong `services/vieneu.py` (VieNeu có 25 giọng, danh sách ở `list_preset_voices()`); đừng mở hết (người dùng đã chọn 3). VieNeu lỗi thì tác vụ báo lỗi rõ ràng, không tự đổi giọng. Chưa chạy thử một tác vụ lồng tiếng trọn vẹn trên video thật bằng giọng này (mới kiểm tra: nghe thử qua route, tuần tự nhiều dòng, ghép vào mốc thời gian, test giả có worker giả). **Phát hiện kèm theo (14/10/2026):** `edge-tts 7.2.8` trong `.venv` bị Microsoft trả 403 khi đọc (WSServerHandshakeError) trong khi `7.3.1` chạy được; `requirements-local.txt` không ghim phiên bản nên `pip install -U edge-tts` là đủ. **Đã nâng lên 7.3.1 trong `.venv` (14/10/2026, người dùng đồng ý) và kiểm tra thật:** HoaiMy, tiếng Anh và VieNeu đều trả 200. Microsoft đổi yêu cầu của dịch vụ đọc mỗi vài tháng nên gặp lại 403/`WSServerHandshakeError` thì nâng `edge-tts` trước khi tìm nguyên nhân khác. `pip install -r` không tự nâng gói đã cài (giống yt-dlp), nên máy khác phải `-U` tay.
- **Giao diện chọn giọng (14/10/2026, người dùng yêu cầu: "giọng nữ của ai, giọng nam của ai, nghe thử, chọn lại được, có mặc định trong Cài đặt"):** giọng lưu theo giới tính × ngôn ngữ (`settings.voiceBy`), hiện ở form Quy trình (dưới nút Nữ/Nam, theo ngôn ngữ đã tick) và ở Cài đặt (mỗi ngôn ngữ hai ô Nữ/Nam); mỗi ô ghi "Mặc định · <tên giọng>" nhờ cờ `default` của `/api/dub/voices`. Khi thêm nơi nào gửi `voices` lên server thì dùng `settingsVoices(gender)`, đừng đọc `settings.voices` (kiểu cũ, chỉ còn để tự chuyển đổi).
- **Server khởi động lại làm mất file tải lên đang chỉnh sửa (14/10/2026):** người dùng gặp "File tải lên đã hết hạn, hãy tải lại." ở tab Chỉnh sửa vì mình tự khởi động lại server khi thử (và `--reload` nạp lại mỗi lần sửa mã backend); `_edit_uploads` chỉ ở bộ nhớ. Đã sửa bằng `_recover_upload` (dựng lại từ file trên đĩa, `tests/test_upload_recover.py`). **Cách làm:** muốn thử giao diện thì không khởi động lại server khi người dùng đang mở phiên chỉnh sửa; sau khi sửa mã backend, `--reload` vẫn có thể làm mất trạng thái trong bộ nhớ khác (mã tải xuống `_download_tokens`, tác vụ đang chạy), nên báo người dùng khi buộc phải khởi động lại.
- **Dịch bằng AI nào (14/10/2026):** người dùng muốn thấy AI nào đang dịch khi chạy quy trình. Đã làm: dòng "Dịch bằng: …" ở form (`current_name`), tiến độ ghi "đang dịch bằng <tên>", kết quả ghi trình dịch thật sự dùng và cảnh báo khi AI lỗi rơi về Google (`translate_texts(..., report=)`, `result.translate`).
- **Phụ đề cứng chỉnh vị trí ở trình chỉnh sửa (14/10/2026):** `#e-burn-pos` (Trên/Giữa/Dưới + cách mép) chỉ hiện khi chọn Phụ đề cứng, dùng chung `settings.subStyle` với Cài đặt, xem trước ở `#pv-sub`. Chưa có kéo thả trực tiếp trên khung video.

## Độ phân giải thật, giới hạn fps; TikTok/Douyin ở Khám phá vẫn chưa làm được (14/10/2026)

Người dùng hỏi vì sao video ra 480p (nghi do video gốc), rồi yêu cầu: hiện độ phân giải ở Kho, Khám phá, Kênh đã lưu; kiểm soát fps tối đa lấy về và lưu vào Kho. Đã làm: Kho ghi kích thước thật bằng ffprobe (`library.probe_size`, mục cũ bù ở `backfill_sizes`), `max_fps`/`download_fps` trong `/api/analyze`, `POST /api/quality` + nút "Độ phân giải & fps" ở khung chi tiết, `MAX_FPS` và `LIBRARY_MAX_FPS` (biến môi trường, 0 = không giới hạn).

- **Why:** danh sách Khám phá/Kênh chỉ có tiêu đề và thời lượng (yt-dlp `extract_flat`), độ phân giải chỉ có sau khi phân tích từng video nên phải hỏi theo yêu cầu. Giới hạn fps chỉ là mức ưu tiên chọn bản (không có bản đủ thấp thì lấy bản tốt nhất, báo `fps_over`); hạ fps thật cần mã hoá lại nên chưa làm. "tốc độ tối đa lưu vào kho" được hiểu là fps, chưa xác nhận lại với người dùng. Nguồn Bilibili ẩn danh chỉ cho ~480p, cần cookie đăng nhập tài khoản phụ để lên 720p/1080p.
- **TikTok/Douyin ở Khám phá (đã đo 14/10/2026, yt-dlp 2026.8.19 là bản mới nhất):** `TikTokTagIE` bị đánh dấu hỏng và lỗi "No working app info is available" dù có cookie; yt-dlp không có tìm kiếm từ khoá TikTok, và Douyin chỉ có `DouyinIE` cho từng video (không user/hashtag/search). Cookie chỉ giúp phân tích từng link. **How to apply:** đừng bật hai nền tảng này ở `DISCOVER_UNSUPPORTED` chỉ vì đã có cookie; muốn làm phải chọn hướng khác (điều khiển trình duyệt thật như `trinh_duyet_bilibili.py`, hoặc chờ yt-dlp sửa) và hỏi người dùng trước.

## Tải vào Kho chậm: lỗi nằm ở code, đã sửa (14/10/2026)

Người dùng hỏi có cần "tải nhanh" để lưu vào Kho vì phải chờ lâu. Đo trên file công khai 30,7 MB (CDN không giới hạn): hàm cũ 6,2 giây (5 MB/s), một kết nối thẳng 2,0 giây, bốn kết nối song song 0,8 giây. Nguyên nhân là `_download_stream` mở một phiên yt-dlp và kết nối mới (bắt tay TLS lại) cho MỖI đoạn 4 MB, tốn ~0,5 giây một đoạn; kích thước khối đọc (16 KiB hay 256 KiB) không ảnh hưởng. Đã sửa: dùng lại một phiên cho cả file + cỡ đoạn gấp đôi dần tới 32 MB: 1,5 giây (20 MB/s), lỗi/cắt kết nối thì mở phiên mới và về đoạn 4 MB (`tests/test_stream_resume.py`).

- **Why:** với CDN chậm theo từng kết nối (Bilibili ẩn danh ~150 KB/s, cho ~16 MB rồi từ chối kết nối mới) thì phần chờ là do nền tảng, không phải HTTP; dùng lại kết nối còn giảm số kết nối MỚI mà Bilibili phạt, nhưng chưa đo lại trên Bilibili thật.
- **Phát hiện lớn (14/10/2026, link Bilibili BV1Z6Vh6pEWW, 5 phút 44 giây, 36 MB):** người dùng hỏi sao trình duyệt tải vài giây mà Kho gần 5 phút. Đo thật: luồng hình app chọn (852p H.264, bitrate cao nhất) bị CDN cắt ở đúng 212.992 byte MỌI lần (đổi header/UA/Range/giả Chrome đều vậy; app kẹt hơn 4 phút), trong khi luồng 852p HEVC cùng video tải ~1,9 MB/s, và cả ba luồng tiếng gần như tức thì. Nghĩa là lỗi theo TỪNG luồng chứ không do vân tay hay header. Đã sửa bằng đổi luồng (`alternates` + `_download_with_fallback`): cùng link tổng 22 giây. Video này DỌC 480x852 nên "480p" người dùng thấy là cạnh ngắn.
- **Tab Tải video cũng lỗi vì cùng nguyên nhân (14/10/2026):** `/api/download` phát lại đúng luồng bị cắt nên trình duyệt nhận thiếu so với Content-Length. Đã sửa: token kèm luồng thay thế, đọc thử 1 MiB đầu rồi mới trả file, nối tiếp bằng Range khi bị cắt giữa chừng (`tests/test_tai_qua_may_chu.py`; thử thật: hình 15,4 MB đủ trong 8,3 giây). Đã làm tiếp (rà soát 14/10/2026): `jobs._resolve_source` dùng `downloads.working_url` nên tab Chỉnh sửa/Lồng tiếng/Nhận dạng cũng nhận luồng khỏe. Phát hiện: ffmpeg đọc luồng bị cắt vẫn thoát rc=0 ("Stream ends prematurely at 228497, should be 27864961") nên chỉnh sửa/lồng tiếng sẽ âm thầm xử lý một đoạn ngắn mà báo xong; luồng thay thế phải cùng đuôi với luồng chính (webm không được lưu thành .mp4); video gộp sẵn có `direct_alternates`; backfill kích thước đánh dấu `size_probed` cho mục không đọc được. Việc chưa làm: đổi luồng khi luồng chỉ chậm (không đứng yên), và chưa kiểm chứng đổi luồng với YouTube/TikTok thật (chỉ Bilibili và máy chủ giả).
- **snapwc.com (14/10/2026, người dùng chọn "ưu tiên" và "làm luôn"):** API của dịch vụ mã hoá trong JS của trang, máy chủ không kết nối được (TLS reset) nên phải điều khiển trình duyệt thật (`services/snapwc.py`). Đã chạy thật: video BV1tmwRzdExn xong trong 61 giây, 67 MB, 720×1280, ffprobe đủ 476,8 giây. Trang chỉ đưa "Original MP4" nên KHÔNG có 1080×1920 (guest). Người dùng muốn ưu tiên 1080×1920: tìm ra lỗi thật là giới hạn 1080 tính theo chiều cao làm video dọc 1080×1920 bị loại; đã đổi sang cạnh ngắn. Luồng trực tiếp 1080×1920 của video này tải được ~70 MB/75 giây rồi bị cắt/chậm nên chuyển sang snapwc. Thử thật `_run_job`: 141 giây (75 giây thử 1080 + ~60 giây snapwc). **Cẩn thận:** dịch vụ có lúc không trả kết quả (đã thấy một lần 60 giây không có nút) nên mọi chỗ gọi phải có đường lui; link người dùng được gửi cho bên thứ ba. Chưa kiểm chứng captcha/giới hạn tần suất khi lưu hàng loạt (crawl): mỗi video mở lại trang, tuần tự một cửa sổ.
- **Link tải trực tiếp (14/10/2026):** người dùng nhận ra snapwc có "Sao chép liên kết tải xuống" và muốn tự dán link thẳng "khỏi các bước rườm rà". Đo: link `upos-sz-mirrorcos.bilivideo.com/…-1-192.mp4` (platform=html5) là mp4 H.264+AAC 720×1280, tải 1,7 MB/s, 63 MB trong ~34 giây; API playurl html5 trả CÙNG file (67.063.375 byte = file snapwc) nhưng ở mirror akamai chậm (0,4 MB/s) và tối đa 720p kể cả có cookie đăng nhập (accept_quality có 80/116 nhưng durl chỉ mp4720). Thử đổi host sang các mirror khác thì không ổn định (cos 0,7, hw 1,0, ali 0, alib treo 120 giây; gốc lúc 2,4 MB/s): KHÔNG nên dựa vào đổi mirror. Đã làm tính năng dán link CDN với allowlist chặt (xem AGENTS.md); không lưu link đã ký vào chỉ mục hay memory. Việc chưa làm: tự lấy link `durl` html5 qua API của Bilibili (không qua bên thứ ba) vì nó vẫn ở mirror chậm và bị 412 khi gọi dồn.
- **Luồng "Lưu vào kho" bằng link (14/10/2026, người dùng mô tả):** nhấn Lưu vào kho → mở hộp thoại xem trước, dán link tải xuống → app tải mp4 đó thay vì tự phân tích; xong thì quy trình sau chạy như cũ. Đã áp dụng (người dùng bảo "áp dụng luôn luồng trên") cho Khám phá (`discoverView.library = true`), Kênh đã lưu, trang Tải video (`#dl-lib`, nút luôn hiện, kể cả video tách hình/tiếng) và Tổng quan (`#ov-lib` + ô tiêu đề tuỳ chọn, không phân tích video); lưu hàng loạt vẫn tự động. Link nhanh tới snapwc.com (bilibili, youtube-v2, facebook) có ở khung Thêm video của Kho, hộp Cài đặt và hộp thoại xem trước. Cẩn thận khi vá file bằng heredoc của bash: dấu gạch chéo ngược kép bị nuốt (làm hỏng regex JS một lần), dùng công cụ Write để ghi script vá.
- **How to apply (đổi luồng):** đừng chọn luồng "tốt nhất" rồi thử lại mãi một luồng; CDN có thể cắt riêng một luồng. Luồng thay thế có thể là HEVC/AV1 (trình duyệt Edge không giải mã HEVC thì xem qua bản H.264 `?web=1`). Chưa làm: đổi luồng theo tốc độ chậm (luồng 50 KB/s vẫn chạy được thì không đổi), và chưa thử cách chọn luồng đã nhớ theo nền tảng.
- **How to apply:** người dùng bảo "làm" nên đã thêm (14/10/2026): (1) `Lookahead`/`Prefetch` phân tích trước video kế trong lúc tải video hiện tại (lô và crawl); (2) `LIBRARY_CONNECTIONS` (mặc định 1, Bilibili luôn 1) tải song song phần còn lại của file ≥ 8 MB. Với (2): đúng từng byte (md5 trùng, có test cắt kết nối từng dải) nhưng ở file 30 MB trên CDN thử chưa thấy nhanh hơn (4 kết nối 14 đến 15,5 MB/s so với 1 kết nối 11 đến 15 MB/s; thử file lớn hơn không được vì máy chủ đóng kết nối), nên mặc định tắt và chưa đo trên nền tảng thật. Đừng bật mặc định cho mọi nền tảng khi chưa đo. Còn lại khi crawl: nghỉ `CRAWL_PAUSE` 1,5 giây giữa các video.

## Gemini web tạo ảnh bìa tiếng Việt (14/10/2026)

Người dùng muốn Gemini (https://gemini.google.com/app, mở bằng trình duyệt thật như DeepSeek) **tự tạo ảnh bìa** thay cho đường OCR + Pillow, và khi lỗi thì **báo lỗi, không tự đổi** sang OCR. Đã làm: `services/geminiweb.py` (hồ sơ riêng `data/login/gemini-web/`, cấu hình `data/geminiweb.json`), công tắc ở `ai.html` (`pages/aigemini.js`, `/api/thumbnail/gemini`), `thumbvi.localize_item` rẽ nhánh theo `geminiweb.enabled()` (kết quả có `engine: gemini|ocr`).

- **Why:** DeepSeek web chỉ dịch chữ, còn ảnh do OCR + Pillow vẽ nên chữ cách điệu trên nền phức tạp bị bỏ qua; Gemini sửa ảnh trực tiếp xử lý được loại này.
- **How to apply:** đã đo trên trang thật: ô nhập `rich-textarea .ql-editor`; dán ảnh bằng sự kiện `paste` có `DataTransfer` (không cần chọn file); ảnh trả về `generated-image img.image`, đổi hậu tố `=s1024-rj` thành `=s0` ra bản đầy đủ; `fetch`/canvas trong trang bị CORS chặn nên đọc bằng `Network.loadNetworkResource` + `IO.read`; đã đăng nhập thì có `a[href*="SignOutOptions"]`. **Chưa chạy trọn một lượt tạo ảnh thật** (cần người dùng đăng nhập hồ sơ riêng ở trang AI dịch rồi bấm "Làm lại ảnh bìa"). Gemini đổi giao diện thì chỉnh `GEMINI_INPUT_SELECTOR`/`GEMINI_IMAGE_SELECTOR`, đừng đoán tiếp. Ảnh Gemini tạo có thể kèm dấu hiệu của Gemini và tốn hạn mức tạo ảnh của tài khoản; quy trình theo lịch có `thumb_vi` bật sẽ gọi Gemini cho từng video.
- **Nút "Kiểm tra kết quả" (21/10/2026, người dùng báo Gemini hay treo):** ảnh chụp cho thấy lỗi "Gemini không tạo ảnh mà trả lời bằng chữ: “Creating your image”": Gemini hiện chữ chờ này trước khi ảnh ra, app đợi `TEXT_ONLY_AFTER` = 25 giây thấy chỉ có chữ thì bỏ, dù ảnh có thể ra sau. Đã làm: lượt lỗi nhớ địa chỉ cuộc trò chuyện (`pending` trong `data/geminiweb.json`, theo mã mục, 24 giờ, tối đa 20); `gemini_web.check_result` mở lại đúng cuộc trò chuyện và lấy ảnh nếu đã có, `POST /api/library/{id}/thumb/check`; nút ở tab Quy trình (`flow/thumb.js`) và hộp Ảnh bìa của Kho (`library/thumbvi.js`, `#lt-check`), hiện khi còn lượt chờ (`thumb_pending` ở `GET /api/library/{id}`) hoặc khi tạo ảnh quá 20 giây. Bấm lúc lượt cũ đang treo thì lượt đó thôi chờ (`_stop_for`) để nhường cửa sổ. **Chưa thử với Gemini thật** (chỉ test giả CDP); chưa đổi `TEXT_ONLY_AFTER`, nếu chữ chờ hay gặp thì cân nhắc coi "Creating your image" là đang tạo và chờ tới `GENERATE_TIMEOUT`.

## Ghi rõ độ phân giải thành phẩm (21/10/2026)

Người dùng nghi video gốc 1080p nhưng bản dựng/xuất ra 720p. Đã đọc code: KHÔNG có bước nào hạ độ phân giải. Dựng lồng tiếng giữ luồng hình (`-c:v copy`, hoặc `libx264` không `scale` khi phải che/đốt chữ), chỉnh sửa tự động và tab Chỉnh sửa chỉ đổi cỡ khi chọn khung YouTube 1920×1080 / Reels 1080×1920 / vuông (`FRAME_SIZES`), còn "giữ nguyên" thì ra đúng kích thước nguồn. Vậy 720p thường là do chính video nguồn trong Kho (snapwc chỉ cho 720×1280, xem mục snapwc ở trên) hoặc do nhìn nhầm bản XEM THỬ 540p (`?web=1`, `ban_xem_h264.py`). Đã làm: `qc.width/height` + `result.source` của tác vụ lồng tiếng, `video` {width,height} của tác vụ chỉnh sửa (`/api/edit/jobs/{id}`), dòng "Độ phân giải: 1080×1920 · 1080p Full HD" ở khung Tải xuống của tab Quy trình và ở kết quả của tab Chỉnh sửa (kèm ghi chú "Thấp hơn video gốc" / "Video gốc chỉ Np nên hình được phóng lên"), nhãn "Xuất ra …" cạnh ô khung hình lấy kích thước THẬT của nguồn (`edSourceSize`) thay vì khung xem trước (`pv.videoWidth` có thể là bản 540p), dòng "Độ phân giải thành phẩm" ở bước QC.

- **Why:** nhãn cũ lấy `pv.videoWidth` nên với video HEVC (Bilibili) hiện kích thước bản xem thử; người dùng cần biết CHẮC thành phẩm đang ở độ phân giải nào.
- **How to apply:** "p" luôn tính theo cạnh ngắn (`resolutionLabel` ở `shared/core.js`), video dọc 1080×1920 là 1080p. Chọn khung Reels/YouTube cho nguồn nhỏ hơn thì hình chỉ bị phóng lên (không rõ hơn), giao diện đã ghi chú; muốn 1080p thật thì nguồn phải ≥ 1080 (cạnh ngắn).

## Dọn file gốc nhưng giữ hồ sơ (`archived`), không xoá hẳn mục (16/10/2026)

Gợi ý dọn ở Kho (`services/don_kho.py`, `library.archive_item`) chỉ xoá file video/tiếng gốc và bản tiếng đã đọc của video gốc đã xong và có thành phẩm, còn mục trong `index.json` được đánh dấu `archived` (`size` = 0, `missing` thành true). `find_by_key` và `check_urls` coi mục `archived` là "đã có".

- **Why:** xoá hẳn mục làm lần quét kênh/lịch sau tải lại đúng video đó (chống trùng dựa vào chỉ mục) rồi xử lý và đăng trùng. Đã chọn giữ hồ sơ thay vì dựng bảng "khoá đã xoá" riêng.
- **How to apply:** code mới đọc `missing` thì mục `archived` cũng bị loại (đúng ý: không chọn xử lý được). Nếu thêm chỗ mới liệt kê "video có file" thì dựa vào `missing`, đừng đếm `archived`. Muốn xử lý lại một video đã dọn thì xoá mục (nút xoá ở Kho) rồi lưu lại từ link. Xoá thủ công một mục vẫn xoá hẳn, có thể bị quét lại: đó là hành vi cũ.

## Giọng khớp thời lượng: rubberband và rút gọn dòng dịch bằng AI (16/10/2026)

Làm theo "gói 3" trong lộ trình: `dub._tempo_filter` dùng `rubberband` (đo trên ffmpeg Gyan full của máy Windows: chạy được, ~129 ms so với 53 ms của `atempo` mỗi dòng 6 giây); `dub._fit_to_slots` + `translate.shorten_texts` nhờ DeepSeek (web chat) rút gọn dòng cần tăng tốc quá 1,3 lần rồi đọc lại riêng dòng đó. Chưa nghe thử chất lượng bằng tai (không đo được bằng máy); công tắc `DUB_FIT=0`, `DUB_STRETCH=atempo` để quay về như cũ.

- **Why:** trần tăng tốc 1,8 lần làm giọng nghe gấp; dịch AI thường dài hơn lời gốc nhất là khi dịch từ tiếng Trung sang Việt.
- **How to apply:** đổi cách rút gọn thì sửa `_shorten_instruction` (translate.py) và ngưỡng `FIT_ABOVE/FIT_TARGET` (dub.py), không thêm logic vào quy trình. Còn lại của gói 3: tách giọng (`audio-separator`, chưa đo tốc độ). Ý OCR phụ đề cứng qua AI web chat (người dùng đề xuất 16/10/2026) đã ghi ở `docs/chua-lam.md`, chưa làm.

## Quy ước AI: Gemini chỉ tạo ảnh bìa, mọi việc AI khác qua DeepSeek (16/10/2026)

Người dùng chốt: Gemini web (`services/geminiweb.py`) chỉ làm đúng một việc là tạo ảnh bìa; dịch, rút gọn dòng cho vừa thời lượng, đọc chữ trên ảnh (OCR phụ đề cứng) đều qua DeepSeek web chat (`services/webchat.py`). Đã làm theo cho việc mới: `translate.shorten_texts` và bước rút gọn của `dub` chỉ dùng DeepSeek (không rơi sang Claude CLI/API key), `webchat.ask(images=...)` dán ảnh vào ô chat và `webchat.ocr_images` đọc chữ trên ảnh (đã thử thật, đọc đúng chữ Trung).

- **Why:** một tài khoản/một kênh AI cho việc chữ giúp dễ kiểm soát hạn mức và hành vi; Gemini web tốn hạn mức tạo ảnh nên để dành cho ảnh bìa.
- **How to apply:** việc AI mới đi qua `webchat`, đừng thêm đường Gemini hay API key. Chuỗi dịch hiện là `translator_chain`: DeepSeek → API key → Google (Claude CLI đã bỏ 16/10/2026 theo yêu cầu); hỏi người dùng trước khi bỏ nốt API key khỏi chuỗi. Cơ chế dán ảnh đã đo: ô `textarea`, dán bằng `ClipboardEvent('paste')` + `DataTransfer`, ảnh hiện thành `img[src^="blob:"]`, đang tải thì ô ảnh có `circle`; DeepSeek hiểu ảnh PNG chữ Trung. Giao diện đổi thì chỉnh `_IMAGES_STATE_SCRIPT`, đừng đoán tiếp.

## OCR phụ đề cứng đã làm, qua DeepSeek (16/10/2026)

`services/ocr.py` + `POST /api/library/{id}/ocr` + tuỳ chọn "Lấy lời từ chữ in trên hình" ở tab Quy trình (ô `#wf-ocr`, chỉ hiện khi tick "có phụ đề in trên hình"). Lấy mẫu 1 khung/giây, cắt dải 30% chiều cao (dưới/giữa/trên), bỏ khung trống và trùng, xếp 4 dải dọc/ảnh, tối đa 8 ảnh/lần hỏi (32 khung); đã đo thật: 21 khung (7 câu tiếng Trung) đọc đúng cả 7 trong 12 giây. Kết quả luôn buộc qua bước duyệt phụ đề gốc; lời lưu cạnh video như lời gốc khác (`cues_by: "ocr"`, `_build_request` lấy ngôn ngữ từ chữ trên hình thay vì nghe âm thanh).

- **Why:** máy chạy OCR tại chỗ quá nặng với phần cứng cũ (đã hoãn 10/2026); DeepSeek web chat đọc ảnh tốt và không tốn máy.
- **How to apply:** chữ sai thì chỉnh `_read_batches`/`ocr_images` (prompt) chứ không thêm OCR tại máy. Dedupe khung dựa vào độ giống của cả dải nên video nền chuyển động thì ít khung bị gộp; muốn nhanh hơn thì tăng `OCR_STEP` hoặc giảm `BAND_H`. Chưa có trong quy trình theo lịch (cần người duyệt chữ).

## Meta AI: khung đăng nhập có, chưa đo tốc độ (16/10/2026)

Người dùng muốn thử Meta AI (gửi mp4, lấy chữ gốc rồi dịch bằng DeepSeek) để so tốc độ với OCR qua DeepSeek và whisper tại máy. Đã làm `services/metaweb.py` + thẻ ở trang AI dịch: đăng nhập bằng cửa sổ riêng, kiểm tra phiên và liệt kê ô chọn file. **Chưa đo gì**: meta.ai bắt buộc đăng nhập (đã xem trang chưa đăng nhập: có nút "Thêm file đính kèm", chưa biết nhận mp4 không), người dùng cần đăng nhập một lần. Đã chọn điều khiển trình duyệt thật thay vì lưu token rồi `fetch` giả lập (token xoay vòng, ngược quy ước không giả UA).

- **How to apply:** sau khi người dùng đăng nhập, chạy `metaweb.check()` để xem kiểu file, rồi thử gửi một video thử có tiếng nói (dán/chọn file qua `DOM.setFileInputFiles`), đo từ lúc gửi đến lúc có chữ và so với OCR (12 giây cho video 21 giây) và whisper (0,4 đến 0,6 lần thời lượng). Cần kiểm: giới hạn dung lượng/độ dài, có mốc thời gian không, có bịa lời không. Dịch phần chữ trả về bằng DeepSeek (quy ước Gemini chỉ ảnh bìa). Phát hiện kèm theo: `login_start` của webchat/geminiweb từng tự khoá chết khi bấm Đăng nhập lần hai lúc cửa sổ đang chờ (đã sửa, có test).

## Meta AI nghe video đã nối vào tab Quy trình (16/10/2026)

Đã đo thật rồi tích hợp: `metaweb.ask_video` (đặt file bằng `DOM.setFileInputFiles`, chờ nút "Gửi" bật, hỏi định dạng `giây | câu gốc | dịch`) + `services/metatranscript.py` + `POST /api/library/{id}/meta-transcript` + ô `#wf-meta`. Video thử 86 giây: ~30 giây, lệch mốc 0,4 giây; video Kho 207 giây: 67–73 giây (so OCR DeepSeek 71 giây nhưng OCR chỉ đọc nhãn trên hình vì video không có phụ đề cứng). Trang có bước "đang nghe lại nội dung" nên chữ đứng yên khi chưa xong: chỉ coi là xong khi đã có dòng đúng định dạng VÀ nút Gửi hiện lại.

- **Why:** nhanh hơn whisper (0,4 đến 0,6 lần) và kèm bản dịch; OCR chỉ hợp video có phụ đề cứng.
- **How to apply:** giao diện Meta đổi thì chỉnh `_SEND_STATE`/`_SEND_CLICK`/`META_INPUT_SELECTOR`. Bản dịch tiếng Việt Meta kèm sẵn (`result.vi`) chưa dùng. Lời Meta trả có thể khác nhau giữa các lần (60 hay 97 dòng cho cùng video) nên luôn cho người duyệt. Chưa có trong quy trình theo lịch. Dịch các ngôn ngữ còn lại vẫn bằng DeepSeek.

## Chuyển đổi tên sang tiếng Việt không dấu (bắt đầu từ luu_tru.py) (18/10/2026)

Người dùng yêu cầu đổi toàn bộ tên biến, tên hàm, tên class và tên file từ tiếng Anh sang tiếng Việt không dấu (`snake_case`, `PascalCase`), cập nhật đồng thời tài liệu docs và tests, đổi lần lượt từ file nhỏ ít phụ thuộc trước.
- **Bước 1:** `backend/services/store.py` -> `backend/services/luu_tru.py` (`doc_json`, `ghi_json`, `ghi_rieng_tu`, `tao_ma_moi`). Đã cập nhật tất cả service/route import, thêm `tests/test_luu_tru.py` và cập nhật `backend/CLAUDE.md`.


## Backend chia nhóm module, đã gỡ alias tiếng Anh (19/10/2026)

`backend/routes/` và `backend/services/` chia thành 8 nhóm cùng tên: `he_thong`, `tai_ve`, `kho_video`, `giong_noi`, `phu_de`, `ai`, `dung_video`, `tu_dong_hoa` (bảng đầy đủ ở `backend/CLAUDE.md`). Import theo đường đầy đủ, vd. `from backend.services.kho_video import kho`. Đã gỡ toàn bộ alias/shim tiếng Anh cuối module (`tai_xuong`, `new_id`, `EDIT_DIR`...); file test đổi sang tiếng Việt, `schemas.py` thành `mo_hinh.py`.
- **Why:** người dùng muốn dễ quan sát cấu trúc (các service đặt ngang hàng khó nhìn) và muốn xoá shim sau khi đổi tên.
- **How to apply:** file mới đặt vào đúng nhóm (nhóm mới cần `__init__.py` rỗng). Test patch hằng/hàm phải dùng tên tiếng Việt thật của module, patch tên cũ không còn tác dụng. Kiểm tra sau khi đổi tên: `pyflakes`, rồi chạy `python -m unittest discover -s tests -t .` (711 test, 1 skip).
- **Còn lại:** tên hàm/biến bên trong các module lớn chưa đổi hết sang tiếng Việt (`long_tieng`, `kho`, `luu_vao_kho`, `quy_trinh`, `dich`, `chat_web`, `gemini_web`, `meta_web`, `snap_wc`, `kenh`, `crawl_kenh`, `bien_tap`, `kham_pha`, `gui_studio`, `lich`...).

## Lưu Bilibili: ưu tiên 1080p trực tiếp, snapwc (720p) chỉ là phương án cuối (19/10/2026)

Người dùng muốn video Bilibili lưu ở **1080p** bằng đường tải trực tiếp, không muốn tự hạ xuống 720p của snapwc dù đường trực tiếp chậm. Mặc định `LIBRARY_PREFER_1080` bật (`cau_hinh.KHO_UU_TIEN_1080`): video có luồng đạt 1080 (cạnh ngắn) thì kiên nhẫn tải trực tiếp, chỉ đổi sang luồng thay thế cũng đạt 1080, snapwc chỉ chạy khi tải trực tiếp hỏng hẳn. Đặt `LIBRARY_PREFER_1080=0` để quay lại kiểu ưu tiên tốc độ (thử trực tiếp `LIBRARY_DIRECT_WAIT` giây rồi snapwc).
- **Why:** chất lượng quan trọng hơn tốc độ với người dùng; thứ tự cũ (trực tiếp 75 giây rồi snapwc) làm mất cả phần đã tải và hạ chất lượng.
- **How to apply:** đừng thêm đường tự hạ chất lượng. Tải trực tiếp giữ file `.part` giữa các lượt thử và tải tiếp từ byte đã có nếu cùng luồng (cùng đường dẫn, cùng dung lượng); link CDN hết hạn thì lấy link mới của đúng luồng đó rồi tải tiếp. Khung tác vụ nền hiện tốc độ, dung lượng và nhật ký từ `GET /api/activity` (trường `speed`, `downloaded`, `total_bytes`, `note`, `log`).

## Tự nhận dạng giọng nam/nữ để chọn giọng lồng tiếng (19/10/2026)

Người dùng yêu cầu thêm bước vào quy trình tự nhận dạng giọng nam hay nữ của video gốc để chọn giọng lồng tiếng. Đã làm: `services/giong_noi/nhan_dien_gioi_tinh.py` (đo cao độ F0 các dòng lời thoại bằng tự tương quan numpy, không thêm thư viện), `WorkflowOptions.auto_gender` + `voices_by`, công đoạn `gender` của quy trình chuẩn, kết quả lưu ở `item["gender_detect"]`, ô tick trên form Quy trình (mặc định bật) và công tắc trong khung Sửa quy trình theo lịch. Chi tiết ở `backend/CLAUDE.md` và `docs/tinh-nang.md`.

- **Why:** chọn nữ/nam tay cho cả lô làm video giọng nam bị đọc bằng giọng nữ; nghe cao độ nhanh (vài giây), chạy được trên máy cũ, không cần mô hình hay mạng.
- **How to apply:** chỉ phân loại một giọng cho cả video (chưa tách từng người nói; nếu cần giọng khác nhau theo người thì phải làm tách người nói, hỏi người dùng trước). Ngưỡng 160 Hz ±8 chỉ đo trên giọng tổng hợp edge-tts (nữ 188 đến 242 Hz, nam tổng hợp 145 đến 163 Hz, nên giọng nam Guy/Yunxi rơi vào vùng không kết luận); **chưa thử giọng người thật**, nên khi người dùng báo đoán sai thì lấy F0 từ `item["gender_detect"]` rồi chỉnh `NGUONG_NAM_NU`/`DO_LECH_CHAC`. Không chắc thì dùng nút Nữ/Nam của form, giao diện báo rõ lý do. Khung hình dải quy trình thêm bước 10 (`gender`, ẩn khi không bật). Khung lồng tiếng ở trang Tải video (`dubbox.js`) chưa có tuỳ chọn này. `tests/browser/golden.json` đã lệch sẵn từ trước thay đổi này (vài kịch bản `flowRun` ném lỗi `body` và trang `saved` trả 422 ở cả bản HEAD), nên chưa cập nhật golden; muốn kiểm tra giao diện thì dùng `--against <commit>`.

## Bilibili: đổi máy chủ CDN (mirror) để tải nhanh, không phải chờ ở akamai (19/10/2026)

Link phân tích của Bilibili trỏ tới `upos-hz-mirrorakam.akamaized.net` (Akamai): nhanh vài MB đầu rồi bị cắt/ghìm, thực tế ~0,1 MB/s. Đổi tên máy chủ trong link (giữ nguyên chữ ký `upsig`/`uipk`/`os`, đường dẫn `/upgcxcode/...`) sang mirror đại lục vẫn được chấp nhận (HTTP 206) và nhanh gấp 15–60 lần: `upos-sz-estgcos`, `mirrorcos` đo được 4–6 MB/s bền từ Việt Nam. **`upos-sz-mirrorali` đã bỏ khỏi danh sách mặc định (19/10/2026):** DNS của nó có IP treo/chậm, người dùng yêu cầu xoá. Mirror hải ngoại (`*ov`, kể cả Singapore/Tencent) chỉ 0,2–0,4 MB/s. Video 1080p 13 phút (418 MB + 19 MB) xong trong ~85 giây.
- **Why:** người dùng lưu video dài (1–5 giờ) và muốn 1080p trực tiếp; ở 0,1 MB/s thì vài giờ video mất cả ngày.
- **How to apply:** `luu_vao_kho._ung_vien_may_chu` đưa các máy chủ ưu tiên (`cau_hinh.KHO_BILIBILI_MAY_CHU`, env `BILIBILI_UPOS_HOSTS`, `0` để tắt) lên trước link gốc; ứng viên có `kiem_toc_do` bị bỏ khi dưới `TOC_DO_TOI_THIEU` sau `TOC_DO_DO_SAU` giây, máy chủ kế tải tiếp từ byte đã có (cùng đường dẫn, kiểm lại dung lượng). Tốc độ phụ thuộc mạng/giờ: đo lại bằng cách thử vài host với cùng một luồng trước khi đổi danh sách mặc định.

## Video có phụ đề cứng tự lấy lời qua DeepSeek OCR; dịch dài có ngữ cảnh và rà lại (20/10/2026)

Người dùng chốt: tick "Video gốc đã có phụ đề in trên hình" thì bước lấy lời gốc tự gửi sang DeepSeek OCR (bỏ ô tick `#wf-ocr` riêng). Làm ở `gather_cues(..., hard={"pos","lang"})`: bản đã lưu → phụ đề YouTube → **chữ trên hình (`doc_chu.run_ocr`)** → whisper → Meta AI; lời nghe được đã lưu từ trước bị bỏ qua khi video có phụ đề cứng (chỉ dùng lại bản `ocr`/`ocr:<vị trí>` đúng vị trí). OCR lỗi thì rơi xuống nguồn nghe, không còn nguồn nào thì báo lỗi OCR; huỷ thì dừng hẳn. Công đoạn `transcript` giờ có `hard_subs`/`hard_sub_lang` trong chữ ký. Cùng đợt: `services/ai/dich_dai.py` (`translate_series`, dùng khi DeepSeek web đang bật và lời dài hơn 30 dòng) dịch nháp từng lô kèm 8 dòng vừa dịch, lô lỗi thì `chat_web.reset_session()` rồi gửi lại cùng ngữ cảnh, 2 lô lỗi liền thì phần còn lại rơi sang API key/Google (`translate_texts(use_web=False)`), sau đó bước rà lại (bảng thuật ngữ mỗi 250 dòng, viết lại mỗi 60 dòng; bản rà bị bỏ nếu dài hơn 1,15 lần nháp hoặc đổi con số; tắt bằng `TRANSLATE_POLISH=0`).

- **Why:** video 1–2 giờ có hàng nghìn dòng; các lô 30 dòng độc lập làm tên riêng/xưng hô lệch giữa các đoạn và lô lỗi âm thầm rơi sang Google dịch từng chữ.
- **How to apply:** chưa đo thật trên video dài (test dùng trang chat giả): khoảng 100 lượt chat cho ~2000 dòng, nên chạy thử một video rồi mới bật cho quy trình theo lịch. Hạn mức chat theo tài khoản thì mở cửa sổ mới không giúp, chỉ chờ hoặc rơi sang trình dịch khác. Quy trình theo lịch tự đi tiếp với chữ OCR chưa duyệt (chạy tay vẫn dừng cho duyệt). Bản dịch chưa rà xong vẫn được lưu; muốn dịch lại thì `POST /api/library/{id}/stages/translate/rerun`. Bài học: lệnh `git stash` bị người dùng từ chối vẫn có thể đã chạy, kiểm tra `git stash list` rồi `git stash pop`; so test với bản gốc bằng `git worktree`, không dùng stash.

## OCR phụ đề cứng: DeepSeek đếm lệch mảng dài toàn chuỗi rỗng, đổi sang đánh số dải (20/10/2026)

Lỗi thật khi chạy video Bilibili 7 phút 56 giây: DeepSeek trả mảng ~32 chuỗi (phần lớn `""`) nhưng sai số phần tử, nên `ocr_images` báo "sai định dạng" sau 45 giây, thử lại cũng lệch, và cả việc đọc chữ bị huỷ. Đã sửa: `stack_strips(strips, first)` in số thứ tự dải ở cột đen bên trái (số liên tục 1..n trong một lần hỏi); `ocr_images` hỏi dạng `[{"n": số dải, "text": chữ}]` chỉ gồm dải CÓ chữ (`_strip_texts` kiểm tra; vẫn nhận mảng chuỗi đúng n phần tử). `_read_batches` thử mỗi lần hỏi tối đa `READ_ATTEMPTS` = 3 lần (lần cuối `chat_web.reset_session()`), vẫn hỏng thì để trống phần đó và đọc tiếp; dừng khi hỏng liên tiếp 2 lần hỏi hoặc hỏng quá 1/3 tổng số lần hỏi. Đọc thiếu thì KHÔNG `save_cues` (kết quả có `failed`, giao diện báo ở bước lấy lời). Dịch dài (`dich_dai.DRAFT_RETRIES` = 2, tức 3 lần thử) theo cùng quy ước.

- **Why:** mô hình ngôn ngữ đếm kém khi phải liệt kê mảng dài toàn phần tử rỗng; viết prompt kỹ hơn không chữa dứt điểm, và một câu trả lời lệch không được phép huỷ cả video 1–2 giờ.
- **How to apply:** đừng quay lại kiểu "đúng n phần tử theo vị trí" cho việc đọc nhiều ảnh/dải; luôn gắn nhãn ngay trong dữ liệu gửi đi (số dải, chỉ số dòng) rồi nhận kết quả theo nhãn. Đổi số lần thử bằng `READ_ATTEMPTS`/`DRAFT_RETRIES`. Chưa thử với DeepSeek thật: lần chạy đầu cần xem DeepSeek có đọc đúng số in ở cột đen không (cỡ chữ `_number_font` 34, bề rộng `GUTTER` 72).

## Hướng tự động hoàn toàn: không bắt người duyệt phụ đề, máy tự hiệu đính lỗi OCR (20/10/2026)

Người dùng chốt: video 1–2 giờ có hàng nghìn dòng, người không duyệt nổi và muốn quy trình tự động hoàn toàn; chấp nhận tạm tin DeepSeek. Làm: (1) nút chạy tay tab Quy trình đi cùng đường `/transcript` → `gather_cues` với quy trình theo lịch (form gửi `hard_subs/hard_pos/hard_lang`; `quy_trinh.hard_plan` là nơi duy nhất quyết định có đọc chữ trên hình không), KHÔNG còn buộc dừng duyệt với OCR (chỉ dừng khi tick "Dừng để duyệt"); (2) `doc_chu.strip_repeated` bỏ dòng chữ lặp ở ≥40% khung (watermark, tên kênh) và prompt OCR dặn chỉ đọc phụ đề; (3) `gather_cues` tự chuyển sang nghe (whisper/Meta AI) nếu chữ đọc được phủ < 5% thời lượng video ≥ 60 giây; (4) **`services/phu_de/hieu_dinh.py`**: sau OCR và trước dịch, DeepSeek chỉ SỬA LỖI NHẬN DẠNG (không viết lại, người dùng nhấn mạnh), chia đoạn 80 dòng, chỉ trả các dòng đã sửa kèm số dòng; bản sửa phải giống bản gốc ≥ 50% ký tự và dài 0,6–1,6 lần, dòng nhiễu được xoá tối đa 15% mỗi đoạn, mỗi đoạn thử 3 lần rồi giữ chữ OCR; kết quả đã sửa lưu cạnh video (`ocr:<vị trí>`) nên lần sau không hiệu đính lại. Bước dịch dài cũng được dặn "chữ gốc có thể sai do nhận dạng".

- **Why:** duyệt tay hàng nghìn dòng là bất khả thi; máy kiểm tra thay người, nhưng chỉ bắt được lỗi lớn và lỗi chữ rõ ràng, không bắt được câu đọc sai mà vẫn đọc xuôi.
- **How to apply:** đừng thêm bước dừng chờ người vào luồng mặc định; thêm kiểm tra tự động hoặc tuỳ chọn. Hiệu đính chỉ chạy cho lời từ OCR (không động vào phụ đề YouTube/lời nghe). Chưa đo với DeepSeek thật: xem tỉ lệ dòng được sửa/xoá trên video thật để chỉnh `MIN_SIMILAR`, `REMOVE_SHARE`. Nếu OCR phủ ít bị chuyển sang nghe, lần sau video đó sẽ OCR lại (bản lưu là lời nghe nên không khớp `ocr`).

## DeepSeek nhận tối đa bao nhiêu ảnh mỗi lần gửi: đã đo, chọn 32 (20/10/2026)

Tài liệu DeepSeek không công bố số ảnh mỗi tin ở web chat (nguồn thứ ba chỉ ghi "50 tệp", có chỗ "20 ảnh", mâu thuẫn). Đo thật bằng `chat_web.ocr_images` (mỗi ảnh 4 dải, ảnh giả chữ trắng viền đen, có đáp án): **8, 16, 24, 32, 40, 45 ảnh đều nhận và đọc đúng 100%** (0,39 giây/dải ở 8 ảnh, 0,18 ở 32, 0,17 ở 45: trên 32 gần như không nhanh thêm), còn **48 ảnh thì mọi thẻ ảnh báo "Máy chủ bận" và nút Gửi bị khoá** (tooltip "Xóa các tệp thất bại để gửi"). Đã đặt `IMAGES_MAX = 32` (128 khung mỗi lượt, còn ~15 ảnh đệm), `doc_chu.MAX_FRAMES` 7200 (video 2 giờ vẫn mỗi giây một khung), `MAX_BATCHES` 60. `_ask_locked` báo lỗi sau `SEND_STUCK_AFTER` = 25 giây khi tin kèm ảnh vẫn nằm trong ô nhập (trước đây chờ hết 240 giây); lần thử thứ 3 của `_read_batches` mở cửa sổ mới và gửi nửa số ảnh.

- **Why:** mỗi lượt chat tốn vài chục giây cố định nên gửi nhiều ảnh mỗi lần giảm mạnh tổng thời gian OCR video 1–2 giờ (hơn 2 lần so với 8 ảnh).
- **How to apply:** số đo dùng ảnh giả sạch; video thật có nền nhiễu nên phải đo lại độ chính xác trên video thật trước khi tin. Ngưỡng 46–47 là suy luận từ hai điểm (45 ổn, 48 lỗi), chưa đo chính xác, và 48 có thể chỉ là quá tải tạm thời. Bẫy khi đo: đừng đếm lỗi bằng class CSS `_183e647` (nó gắn cho MỌI thẻ ảnh kể cả tải thành công, từng làm tôi tự ngắt nhầm 8/32 ảnh ổn); dấu hiệu đáng tin là chữ "Máy chủ bận", nút Gửi bị khoá và ô nhập còn chữ sau khi gửi. Khi thử trực tiếp bằng script riêng, cửa sổ DeepSeek dùng chung hồ sơ với server AutoReup nên phải bảo đảm server rảnh (`/api/activity` trống) và không có `msedge` giữ hồ sơ `deepseek-web`.

## Chạy lại từ bước bất kỳ ở tab Quy trình (20/10/2026)

Người dùng muốn chạy lại video từ một bước bất kỳ, bước trên chạy lại thì mọi bước phụ thuộc phía sau phải chạy lại, và hỏi có icon chạy lại ở "Tiến trình" không. Backend đã có từ trước (`pipeline.invalidate` xoá bước và mọi bước phụ thuộc theo `needs`); thiếu phần giao diện ở tab Quy trình. Đã làm: bước ở dải công đoạn (`renderPipelineStrip(box, stages, {pick, canPick})`) bấm được, icon ↻ ở từng bước của danh sách Tiến trình (`wfSyncStepRerun`, `WF_STEP_RERUN`), cả hai gọi `wfRerunFrom` (queue.js): xác nhận → `POST …/stages/{key}/rerun` → `wfRunOne({lib, quiet: true})` với tuỳ chọn đang ở form.

- **Why:** nút "Chạy lại từ bước này" chỉ có ở hộp xem video của Kho và chỉ đặt lại dấu, chờ quy trình theo lịch nhặt; người dùng muốn chạy ngay từ tab Quy trình.
- **How to apply:** chỉ bước mà `process_now` tự làm (`WF_RERUN_KEYS`) bấm được: ảnh bìa và gửi Studio không chạy ở luồng tay nên không gắn icon. `render`/`edit` chưa lưu kết quả trung gian nên chạy lại từ đó vẫn dựng video lại (tiếng đã đọc được dùng lại). Kịch bản kiểm tra `flowRerun` ở `tests/browser/scenarios.mjs`; `golden.json` đã lệch từ trước (autoGender, flowRun lỗi `reading 'body'`, 422 ở trang saved) nên đừng `--update-golden` bừa, dùng `--against HEAD` để so đúng thay đổi của mình.

## Che phụ đề gốc: canh vị trí bằng dải đỏ xem trước (20/10/2026)

Người dùng hỏi làm sao canh đúng chỗ cần che. Trước đây chỉ có 3 vị trí mẫu (trên/giữa/dưới) và thanh chiều cao, không thấy dải sẽ rơi đâu. Đã làm: `CoverSubs.top` (mép trên, tỉ lệ chiều cao, thay cho `position` khi có; `long_tieng._mep_tren_dai_che` kẹp cho nằm trong khung), thanh "Canh vị trí dải che" `#wf-cover-y` và dải đỏ `#wf-cover-pv` phủ lên video xem trước ở tab Quy trình (`wfPlaceCoverPv` tính theo vùng hình thật, không theo khung video, nên video dọc có viền đen vẫn đúng). Chỉ gửi `top` khi khác vị trí mẫu. Trang Lịch giữ `top` đã lưu nếu không đổi vị trí mẫu (không có video để canh lại ở đó). Test: `tests/test_che_phu_de_gan_chinh.py`.

- **Why:** dải che cố định toàn bộ video; phụ đề cứng mỗi nguồn nằm một chỗ khác nhau nên cần nhìn trực tiếp trên khung hình.
- **How to apply:** chỉ che một dải ngang toàn chiều rộng, một vị trí cho cả video; phụ đề đổi chỗ giữa chừng hoặc nằm lệch một bên thì chưa che được. Chưa đo trên video thật (kiểm cú pháp và test backend, chưa mở giao diện). `detect_regions` ở tab Chỉnh sửa có đoán vùng phụ đề nhưng chỉ thử trên video mô phỏng.

- **Video xem trước thả nổi (20/10/2026, người dùng yêu cầu):** cuộn khung xem trước (`#wf-preview`) lên khỏi màn hình thì `.wf-pv-frame` thành `position: fixed` ở góc phải dưới (`is-float`, IntersectionObserver ở `pages/flow/form.js`), khung giữ `min-height` để không giật. Dùng thả nổi chứ không dùng `sticky` vì bố cục hiện tại xếp form (`.wf-right`) dưới `.wf-left` nên preview không có chỗ để dính suốt chiều cao form. Chưa xem bằng mắt (trình duyệt điều khiển không kết nối); nếu che mất tiến trình ở cột phải thì đổi `right`/`bottom` trong CSS `.wf-pv-frame.is-float`.

- **Tiếng gốc nhỏ phía sau giọng lồng bật mặc định (20/10/2026, người dùng yêu cầu):** `SETTINGS_DEFAULT.origVol` = 0.2 (trước là 0), tự hạ vẫn bật. Cài đặt đã lưu trong `localStorage` có `origVol: 0` (mặc định cũ) được đặt về 0,2 đúng một lần nhờ cờ `bedV: 2` ở `loadSettings`; ai đã chọn mức khác 0 giữ nguyên. Đo thật `_mix_bed`: ở 30% tiếng gốc nhỏ hơn giọng ~10 dB, thêm ~5 dB khi tự hạ lúc có giọng. Mặc định backend (`WorkflowOptions.orig_volume` = 0) và quy trình theo lịch đã lưu không đổi; quy trình mới tạo từ Lịch lấy từ cài đặt này.

- **Có phụ đề in trên hình thì che và in phụ đề mới bật theo (20/10/2026, người dùng yêu cầu):** tick "Video gốc đã có phụ đề in trên hình" ở form Quy trình (`wfHardAuto`, form.js) và ở khung Sửa quy trình trang Lịch (`auto`, edit-video.js) thì "Che phụ đề gốc" và "In phụ đề tiếng Việt mới lên" tự tick (chỉ khi đang bật được: cần dựng video, máy có Pillow/libass); bỏ tick lại thì trả về như cũ cái nào do việc bật tự đặt mà người dùng chưa đụng tới. Chỉ phản ứng khi người dùng tick, không áp lên quy trình đã lưu hay param "có phụ đề cứng" của từng video trong Kho. Chỉ kiểm cú pháp, chưa thử trên giao diện.

- **Mặc định dải che phụ đề gốc (20/10/2026, người dùng chốt): làm mờ, vị trí mẫu Phía dưới, cao 8%, mép trên canh ở 67%** (tức `top: 0.67`, khác vị trí mẫu dưới nên là canh tay). Đặt ở `flow.html` (`#wf-cover-mode/-h/-y`, `wfCover.h`) và ở `edit-video.js` cho quy trình MỚI (quy trình đã lưu giữ giá trị riêng, không có `top` thì theo vị trí mẫu). Mặc định phía backend (`CoverSubs`: hộp đen, 16%) không đổi vì giao diện luôn gửi đủ giá trị.

## Phụ đề cứng tự dò vị trí, che theo từng lúc, cắt đoạn kết Bilibili, giọng theo người nói (21/10/2026)

Người dùng bảo "làm 3 việc luôn" (tự dò vị trí phụ đề để che đúng chỗ, dùng DeepSeek OCR lấy luôn vị trí, đoán nam/nữ theo từng dòng) và đưa video Kho 兰州马拉松 làm mẫu; sau đó thêm yêu cầu cắt thẻ kênh cuối video Bilibili và làm rộng khung kết quả. Đã làm (chi tiết ở `backend/CLAUDE.md`, mục "Phụ đề cứng: dò vị trí..."): `phu_de/vi_tri_chu.py` (dò chữ viền đen bằng numpy, quét một lượt giải mã), `phu_de/che_phu_de.py` (che bằng mặt nạ ảnh + alphamerge), `dung_video/doan_ket.py`, `nhan_dien_gioi_tinh.f0_tung_dong/gan_nguoi_noi` + `long_tieng._tts_theo_giong`. Bố cục tab Quy trình: cấu hình hai cột ở trên, thanh chạy, rồi tiến trình và kết quả full chiều rộng bên dưới (khối CSS cuối `styles.css`).

- **Why / lệch so với yêu cầu:** người dùng muốn DeepSeek trả vị trí chữ và đoán nam/nữ. Mình dùng bộ dò tại máy cho vị trí (đo thật chính xác tới từng dòng, không tốn lượt hỏi, chạy cùng lượt giải mã) và đo cao độ giọng cho nam/nữ, vì DeepSeek chỉ thấy dải chữ, không thấy mặt hay nghe giọng. DeepSeek vẫn đọc chữ. Chưa đo DeepSeek trả toạ độ.
- **How to apply:** đo trên video thật: vị trí phụ đề nhảy 66–85%, bộ dò đúng ở hầu hết khung; bẫy thời gian: khung `i` của `fps=1/bước` là hình ở giây `i + 0,5`. Bán kính làm mờ phải theo chiều cao một dải. Giọng theo người nói chỉ thử bằng giọng tổng hợp và âm giả (video mẫu chỉ có một người nữ, 248/250 dòng nữ), chưa thử cảnh nam nữ thật; ngưỡng ở `nhan_dien_gioi_tinh`. Cần bấm chạy thật một video để xem cả chuỗi (DeepSeek OCR, che, cắt, đọc giọng); chưa chạy trọn chuỗi vì cần đăng nhập DeepSeek. Video Bilibili ở Kho đã được ghi `<tiêu đề>.chu.json` cạnh file khi mình thử (bộ nhớ đệm, xoá được).

- **Biểu mẫu Quy trình tối giản bằng biểu tượng (21/10/2026, người dùng yêu cầu):** nhãn/nút chỉ có icon (tên ở `title` + `aria-label`, chữ ẩn bằng `.vh`), giải thích dài `.hint[data-tip]` thu thành nút (i) (`wfTipify`, `core.js` của flow), `wfSetBtnIcon` đổi icon nút, thêm `ui-info/ui-female/ui-male` vào `icons.svg` (giữ `?v=4`, tệp tĩnh `no-cache`). Các mục gập `.wf-acc` bỏ `name="wf-acc"` để mở nhiều mục cùng lúc (hộp Cài đặt vẫn `name="set-acc"`). Cố ý KHÔNG đổi nhãn ô tick (ví dụ "Che phụ đề gốc") sang icon vì icon đơn lẻ mơ hồ. Chưa chạy kịch bản trình duyệt cho phần này (người dùng ngắt khi chạy); đã kiểm cú pháp.

- **Giới tính từng dòng: số đo thật và sửa luật (21/10/2026):** 8 video Bilibili trong Kho đều là host nữ (F0 trung vị 210–300 Hz) kèm vài dòng giọng nam lẻ (117–131 Hz, ví dụ dòng "这一侧的韧带应该是撕裂了" của người khác). Luật cũ (giới ít cần ≥ 3 dòng và ≥ 8%) chặn đúng các dòng này. Luật mới `gan_nguoi_noi`: giới ít (< 25% số dòng đo chắc) chỉ cần một dòng nhưng phải đo rõ (cách ngưỡng ≥ 15 Hz, ≥ 30 khung có thanh); dòng ngắn đo rõ không bị chống lật lẻ. Chưa nghe lại bằng tai nên chưa biết các dòng 117–131 Hz có đúng là người nam: lần chạy thật đầu tiên cần nghe kiểm. Gợi ý của người dùng (DeepSeek trả giới tính lúc OCR) CHƯA làm: DeepSeek chỉ thấy dải chữ, không nghe được; xem lại nếu bộ đo giọng sai nhiều.

## DeepSeek: mỗi lượt là một cuộc trò chuyện mới, bối cảnh gửi kèm trong lời dặn (21/10/2026)

Người dùng hỏi vì sao mở chat mới mỗi lượt và có gửi kèm context cũ không. `chat_web._ask_locked` luôn `Page.navigate` về trang gốc (= cuộc trò chuyện mới) mỗi lượt. Bối cảnh gửi kèm: dịch dài (> 30 dòng, `dich_dai`) gửi 8 dòng vừa dịch (nguồn + bản dịch) cho lô kế, bảng thuật ngữ + 6 dòng đã rà cho bước rà lại; dịch ngắn không có gì. Đã thêm (21/10/2026): `dich.video_context(title, descOrig)` (≤ 700 ký tự) gửi kèm MỌI lượt dịch lời thoại (nháp, rà lại, dịch ngắn) qua `video=` của `translate_texts/_translate_web/translate_series`; `long_tieng` lấy tên và mô tả gốc từ `req.meta` và chỉ truyền `video` khi có (các bộ dịch giả trong test không nhận tham số này).

- **Why chat mới mỗi lượt (không dùng lại phiên):** các ngôn ngữ và các video chạy song song dùng chung MỘT cửa sổ trình duyệt (`_browser_lock`), dùng chung một cuộc trò chuyện sẽ trộn ngữ cảnh giữa ngôn ngữ/video; hội thoại dài dần làm chậm và vượt cửa sổ ngữ cảnh khi video 1–2 giờ; một câu trả lời lỗi làm bẩn các lượt sau; đếm khối trả lời (`n`) và dựng lại sau lỗi đơn giản hơn. Cái giá: mỗi lượt tạo một cuộc trò chuyện trong lịch sử tài khoản.
- **How to apply:** muốn DeepSeek "hiểu hết" thì bổ sung vào lời dặn (bối cảnh, thuật ngữ, dòng trước) chứ không dựa vào lịch sử chat. Nếu sau này muốn dùng lại một cuộc trò chuyện cho MỘT video + MỘT ngôn ngữ thì cần khoá riêng cho cuộc trò chuyện (không để tác vụ khác xen vào), giới hạn số lượt rồi mở mới, và vẫn gửi lại ngữ cảnh khi mở lại sau lỗi.

## Đọc giọng nhanh hơn: nhóm tiến trình VieNeu và nhớ từng dòng đã đọc (21/10/2026)

Người dùng thấy bước Đọc giọng quá lâu và chạy lại Dựng video vẫn đọc giọng từ đầu, đề nghị tách đoạn chạy song song. Đã đo trên i3-10100 (12 câu, 39 giây âm thanh, VieNeu): 1 tiến trình 28,1s, 2 tiến trình 23,8s, 4 tiến trình 20,0s (lần đo đầu cho 2 tiến trình nhanh gấp đôi nhưng baseline 1 tiến trình hôm đó chậm bất thường 44,9s, đo lại thì không còn). Đã làm: (1) `giong_vieneu` là nhóm tiến trình (`VIENEU_WORKERS`, mặc định 2, tối đa 4, hàng rảnh LIFO), `_tts_all_vieneu` lấy dòng từ hàng đợi chung và xếp lại đúng thứ tự; (2) `long_tieng._tts_co_nho` nhớ TỪNG dòng đã đọc ở `<tiêu đề>.voice/lines/<băm giọng+tốc độ+chữ>.mp3|flac` (`kho.get_line/save_line`, wav của VieNeu nén flac), nên đổi nhạc nền, âm lượng, chuẩn hoá hay độ dài chỉ trộn lại, không đọc lại; (3) nhạc nền nằm trong khoá bản tiếng đã trộn (trước đây có nhạc là không lưu); (4) khi bản trộn không khớp, ghi cảnh báo nêu yếu tố đã đổi (lời dịch, giọng, tốc độ đọc, nhạc nền...).

- **Why:** mô hình ONNX trên CPU đã dùng nhiều nhân cho một tiến trình nên thêm tiến trình chỉ được 1,2 đến 1,4 lần và tốn ~1 GB RAM mỗi cái; phần tiết kiệm lớn hơn là đừng đọc lại thứ đã đọc. Job nhỏ (6 dòng) gần như không nhanh hơn vì mỗi tiến trình mất ~5 giây nạp mô hình.
- **How to apply:** đổi giọng, tốc độ hay chữ của dòng mới làm dòng đó đọc lại; `invalidate(..., "voice")` xoá cả thư mục `.voice` (kể cả `lines/`). Dung lượng `lines/` tăng theo số biến thể lời dịch đã chạy; chưa có giới hạn, `archive_item`/`delete_item` dọn cùng thư mục. Ý chưa làm: vừa dịch vừa đọc (lô dịch xong đọc ngay), dùng giọng edge-tts cho video rất dài. Không đề xuất tăng quá 2 tiến trình trừ khi RAM rộng; 4 tiến trình chỉ nhanh hơn 2 khoảng 1,2 lần.

## Gửi Studio bằng tay cũng hiện xanh ở "Các bước xử lý" (21/10/2026)

Người dùng muốn thêm dòng "Đã gửi Studio (thủ công)" đánh dấu xanh. Trước đó công đoạn `publish` chỉ ghi khi quy trình TỰ gửi, và dấu gửi tay nằm ở mục thành phẩm (trang không hiện bước cho thành phẩm). Đã làm: bấm tay (`send_item(thu_cong=True)`) ghi `quy_trinh_chuan.record_manual` lên video gốc (`product.source_id`); `describe` cho bản ghi `manual` luôn `done`, giữ nhãn riêng và trả `manual: true`; `stages.js` ẩn nút "Chạy lại từ bước này" cho dòng này.

- **Why:** gửi tay là việc đã xảy ra, không thuộc cấu hình quy trình nào, nên không được thành `off` (quy trình không bật Studio) hay "cần làm lại" (video cũ chưa có bản ghi bước trước).
- **How to apply:** việc làm tay khác muốn hiện ở danh sách bước thì dùng `record_manual(item_id, key, nhãn)`. Gửi lỗi không ghi dấu; quy trình tự gửi ghi đè dấu tay bằng bản ghi thường.
- **Cập nhật (21/10/2026):** chỉnh sửa tay ở tab Chỉnh sửa cũng hiện xanh "Đã chỉnh sửa (thủ công)" (công đoạn `edit`, `_mark_library_edit` → `record_manual`; "Bỏ thông số cũ" gọi `clear_manual`).
- **Tab Quy trình (21/10/2026):** chỉnh sửa ngay trong tab Quy trình (trình chỉnh sửa nhúng, nguồn `upload`) cũng đánh dấu bước 7: `EditJob.mark_item` ← `ed.markItem()` (flow/main.js, chỉ khi đang chỉnh đúng video của quy trình). Dải công đoạn ghi "Đã sửa/Đã gửi (thủ công)" (`PIPE_MANUAL_TEXT`), không bấm chạy lại được; mục Kho trả thêm `marks` và danh sách video của tab Quy trình ghi các dấu này.

## Chạy lại video đã xong thì lấy thành phẩm cũ, không làm lại (21/10/2026)

Người dùng nói khởi động lại quy trình cũ vẫn chạy lại các bước ghép dù trước đó đã xử lý thành công hết; muốn lưu thành phẩm rồi lấy ra. Nguyên nhân: `process_now` luôn tạo tác vụ lồng tiếng mới, các lớp nhớ (bản dịch, từng dòng đọc, bản tiếng đã trộn) chỉ làm rẻ hơn nhưng vẫn chạy lại cả chuỗi. Đã làm: `long_tieng.reusable_job` (so `resume.req` + `resume.cues` + file còn đủ + dấu `flow` xong) nên cùng yêu cầu thì trả luôn tác vụ cũ (`reused: true`, giao diện báo); `_don_dep_tac_vu` không xoá tác vụ lồng tiếng đang là kết quả hiện tại của một mục Kho.

- **Why:** tác vụ lồng tiếng bị xoá sau 7 ngày nên thành phẩm "xong rồi" cũng mất; mỗi lần bấm Chạy dựng lại video dù không đổi gì.
- **How to apply:** muốn ép làm lại thì "Đặt lại" hoặc "Chạy lại từ bước này" (xoá dấu `flow`). Mục xử lý TRƯỚC bản sửa này mà tác vụ đã bị xoá thì lần chạy kế vẫn làm lại một lần (rồi mới được giữ). Chưa làm: lưu thành phẩm sau khi tác vụ bị xoá tay hoặc dọn "File AutoReup đã tạo" (khi đó vẫn tái dùng được bản tiếng/từng dòng nếu còn). Dung lượng `data/edit/jobs/` tăng theo số video đã xong.

## Lưu video đã dựng theo khoá và nút Xem từng bước (21/10/2026)

Người dùng hỏi mỗi bước thành công có lưu để dùng ngay không; chốt làm cả hai: (1) video đã dựng và bản chỉnh sửa tự động lưu theo khoá (`<tiêu đề>.voice/render/`), đổi riêng tuỳ chọn chỉnh sửa không dựng lại video; (2) nút "Xem" ở "Các bước xử lý" (trang Kho) xem lời gốc, bản dịch, nghe tiếng, xem video, số đo QC, ảnh bìa, trạng thái Studio.

- **Why:** trước đó chỉ bước đọc giọng có bộ nhớ; dựng video và chỉnh sửa luôn làm lại cả khi chỉ đổi một tuỳ chọn ở bước sau.
- **How to apply:** đổi cách dựng/chỉnh sửa thì tăng `RENDER_VERSION`. **Chưa kiểm chứng trên Chrome thật:** `python tests/browser/run.py` quá thời gian chờ (240 giây) khi chạy cuối phiên này, chưa rõ do thay đổi này hay do máy; kịch bản `stages` đếm nút ở mỗi dòng nên sẽ lệch vì có thêm nút "Xem" (cập nhật golden sau khi chạy lại được). Nút "Xem" chưa có ở dải công đoạn của tab Quy trình (ở đó bấm bước là chạy lại).

## Khám phá Douyin qua dấu trang (21/10/2026)

Trang tìm kiếm Douyin (`/search/<từ khoá>?type=video`) đòi captcha kéo ghép hình (trang 验证码中间页) với Edge do AutoReup điều khiển bằng DevTools, cả chế độ ẩn lẫn cửa sổ thật ngoài màn hình, cả khi hồ sơ `data/login/douyin` đã đăng nhập (đã đo 21/10/2026, đăng nhập lại cũng không hết). Edge thường của người dùng thì không bị (`navigator.webdriver` = false). Tìm kiếm Douyin bắt buộc đăng nhập mới thấy kết quả. Đã làm: dấu trang "Lấy từ Douyin" (`pages/douyin-import.js`, `douyinGrab`) chạy trong trang Douyin của người dùng, đọc thẻ kết quả theo nội dung chữ (lớp CSS bị mã hoá), sao chép JSON vào bộ nhớ tạm; trang Khám phá (khu vực Trung Quốc → Douyin) có nút Dán, kiểm tra bằng `douyinParse`, hiện lưới như Bilibili (`extra` = lượt thích + thời điểm đăng). Phân tích/lưu từng link Douyin vẫn đi đường cũ với cookie.

- **Why:** muốn khám phá Douyin theo từ khoá mà không né captcha; yt-dlp không có tìm kiếm Douyin.
- **How to apply:** KHÔNG làm kiểu giải/né captcha, vá stealth, tự ký `a_bogus` hay dùng proxy dân cư (người dùng đã đồng ý hướng dấu trang; dự án cấm giả dấu hiệu tự động hoá). Dữ liệu dán vào là không tin cậy: link video tự dựng từ mã số, ảnh chỉ nhận https của douyinpic.com/byteimg.com/douyinstatic.com, chỉ gán bằng `textContent`. Douyin đổi giao diện thì sửa `douyinGrab` (kiểm tra bằng cách chạy hàm đó trong Edge thường trên trang tìm kiếm). Chưa làm: trang người dùng (`/user/<id>`) cho Kênh đã lưu; bộ kiểm tra giao diện `tests/browser/` chưa chạy lại nên `golden.json` có thể lệch (thêm id `d-douyin`, `d-dy-*` và hàm `douyin*`), chạy `python tests/browser/run.py` rồi `--update-golden` nếu lệch đúng các tên này.

## Tái dùng session chat cũ, mở session mới khi lỗi, dọn dẹp lúc 8h sáng (24/10/2026)

Người dùng yêu cầu AI web (Meta AI, DeepSeek, Gemini) không mở session mới mỗi lần mà dùng lại session cũ gần nhất; nếu phiên đó báo lỗi hoặc hết hạn mức phiên thì mới mở session mới. Mỗi ngày lúc 8h sáng tự động xóa các đoạn session chat cũ (chừa lại 2 đoạn gần nhất), và có nút xóa trên giao diện web.
- **Đã làm:**
  + `chat_web.py`, `gemini_web.py`, `meta_web.py`: lưu `last_session_url`; khi gửi yêu cầu, mở session cũ gần nhất (hoặc quét session đầu tiên trong sidebar nếu chưa có); nếu phiên cũ báo lỗi/hết hạn mức hoặc ném lỗi thì tự động xóa URL cũ, điều hướng tới trang tạo mới và thử lại một lần; lưu URL mới khi hoàn tất.
  + Thêm hàm `clean_old_sessions(keep=2)` trong mỗi service AI web để xóa các session cũ từ thứ 3 trở đi, chừa lại 2 đoạn chat gần nhất.
  + `don_dep_phien.py`: bộ điều phối dọn dẹp và scheduler nền tự động chạy mỗi ngày lúc 08:00 sáng (`start_cleanup_scheduler` khởi động trong `main.py:lifespan`).
  + API endpoints: `POST /api/ai/clean`, `GET /api/ai/clean/status`, và các endpoint dọn riêng `/api/translate/web/clean`, `/api/thumbnail/gemini/clean`, `/api/meta/clean`.
  + Giao diện `public/ai.html`, `aiweb.js`, `aigemini.js`, `aimeta.js`: thêm nút `#aiw-clean`, `#aig-clean`, `#aim-clean` (icon thùng rác) cho phép xóa session chat cũ chủ động kèm phản hồi thông báo.


## Tái dùng session: chỉ đổi khi session hỏng, xoá bằng API đã đo (26/10/2026)

Rà lại việc tái dùng cuộc trò chuyện (24/10) và sửa: (1) chỉ `SessionUnusable` (trang báo hết hạn mức/quá dài/máy chủ bận, hoặc không còn ô chat vì cuộc đã bị xoá) mới xoá `last_session_url` và mở cuộc mới; timeout, sai định dạng, chưa đăng nhập, trình duyệt hỏng giữ nguyên URL (trước đây `except (WebChatError, Exception)` bắt hết, tốn tới ~480 giây mỗi lô lỗi và xoá oan URL tốt). (2) Cờ `limit` trong `_STATE_SCRIPT` chỉ xét chữ ngắn (≤ 200 ký tự) ngoài khối `.ds-markdown`, vì cuộc dùng lại chứa lời thoại cũ ("server is busy" trong một phụ đề từng gây báo lỗi giả). (3) `clean_old_sessions(keep, dry_run)` dùng API của trang, bỏ nhánh bấm DOM; lỗi HTTP/`code` là `WebChatError` chứ không còn trả `ok: true, deleted: 0`; không xoá session ghim; `dry_run` chỉ đếm. Giao diện (`aiweb.js`, `aigemini.js`, `aimeta.js`) báo lỗi thật khi `ok === false` (trước đó vẫn hiện "✓ xoá 0 đoạn"). (4) Prompt đọc chữ ảnh (`ocr_images`) dặn bỏ qua tin/ảnh cũ trong cuộc trò chuyện và coi chữ trong ảnh là dữ liệu.

- **Đã đo (26/10/2026, chỉ đọc):** `GET /api/v0/chat_session/fetch_page` trả 200, `data.biz_data.chat_sessions` (mỗi mục `id,title,title_type,model_type,pinned,updated_at`), sắp `updated_at` giảm dần (mới nhất đầu), có `has_more`; tham số `page`/`page_size` bị bỏ qua. Lúc đo tài khoản có 19 session, tức bộ dọn chưa từng xoá được gì. **Chưa chạy thật:** `POST /api/v0/chat_session/delete` (script xoá chỉ được kiểm bằng Node với `fetch` giả); lần bấm nút đầu tiên trên giao diện là lần kiểm chứng thật, nếu lỗi sẽ hiện HTTP status.
- **Why:** quyết định 21/10 ("mỗi lượt một cuộc trò chuyện mới") có lý do còn nguyên: các ngôn ngữ/video chạy song song dùng chung MỘT cửa sổ nên dùng chung một cuộc sẽ trộn ngữ cảnh, hội thoại dài dần chậm và vượt cửa sổ ngữ cảnh, một câu trả lời lỗi làm bẩn các lượt sau. Người dùng vẫn chọn tái dùng (24/10, nói rõ 26/10): mục đích là KHÔNG mở một cuộc trò chuyện mới cho mỗi lượt hỏi vì DeepSeek đánh dấu đó là spam; ưu tiên này cao hơn các rủi ro trên.
- **How to apply:** mọi lời dặn vẫn phải tự đủ bối cảnh (không dựa vào lịch sử chat). Nếu thấy dịch chậm dần hoặc lẫn ngữ cảnh giữa video/ngôn ngữ, đề xuất (hỏi trước) đổi cuộc sau N lượt (N lớn, vì mở cuộc mới thường xuyên chính là điều DeepSeek coi là spam) hoặc khoá cuộc theo video + ngôn ngữ như ghi ở mục 21/10; chưa làm vì người dùng chưa đồng ý. Đừng thêm bất kỳ đường nào mở cuộc mới ngoài `SessionUnusable`. Bộ dọn tự chạy 08:00 chỉ khi app đang mở (không bù ngày lỡ) và cũng chạm Gemini/Meta dù tắt; chưa sửa.

- **Lỗi tái dùng session đã đo và sửa (26/10/2026, chạy thật trên giao diện):** cuộc trò chuyện dài chỉ được DeepSeek VẼ vài khối trả lời gần nhất (đo: 7 lượt mà DOM luôn 2 khối `.ds-markdown`, cả khi đã có câu trả lời mới), nên cách cũ "số khối tăng thì là câu trả lời mới" làm MỌI lượt hỏi trên session cũ báo "không phản hồi sau 240 giây" (rồi rơi sang cuộc mới, đúng điều cần tránh). Đã đổi: mỗi lượt gắn mã `(ref-xxxxxxxxxx)` ở đầu prompt, `_STATE_SCRIPT` chỉ đếm các khối nằm SAU tin chứa mã đó (`compareDocumentPosition`), nên đúng cả khi câu trả lời trùng chữ với lượt trước. Thêm: ở cuộc cũ đợi số khối vẽ ra đứng yên (`HISTORY_SETTLE`) rồi mới gõ, và kiểm tra chữ thật sự nằm trong ô (`TYPE_ATTEMPTS`) vì trang dựng lại làm mất chữ vừa gõ. Kết quả: 3 lượt liên tiếp 6–8 giây, số session vẫn 2.
- **Test không được đụng `data/webchat.json` thật:** `tests/test_chat_web*.py` từng gọi `_ask_locked` mà không cô lập `CONFIG_FILE`, `_eval` giả trả `True` nên có thể ghi `last_session_url = "True"` vào file thật. Nay test dùng thư mục tạm, và `set_last_session_url` chỉ nhận URL bắt đầu bằng địa chỉ của nhà cung cấp (giá trị khác thì xoá).

## Hộp thoại "Chọn video từ Kho" ở tab Quy trình có trạng thái Hoàn thành (26/10/2026)

Người dùng báo thiếu trạng thái hoàn thành, và chỉ ra Kho đã có nút chuyển sang Hoàn thành. Dấu `completed` nằm trên THÀNH PHẨM (Kho, tab Thành phẩm, menu ⋯, "Đánh dấu hoàn thành"), còn hộp thoại liệt kê VIDEO GỐC nên trước đây không phản ánh được. Đã làm (`public/js/pages/flow/queue.js`): `wfq.completed` = mã video gốc mà MỌI thành phẩm (nối qua `source_id`) đều `completed`; `wfqState` trả `completed` khi flow `done` và gốc nằm trong tập đó; chip "Hoàn thành (n)" tách khỏi "Đã xong" (hai nhóm loại trừ nhau, tổng vẫn bằng "Tất cả"); dòng hiện nhãn "Hoàn thành" kèm nút "Xem kết quả".

- **Why:** "Đã xong" chỉ nói video đã dựng xong, không nói thành phẩm đã được duyệt/đưa vào nhóm Hoàn thành ở Kho.
- **How to apply:** đã kiểm bằng Node (logic nhóm) và hộp thoại thật (chip hiện, hiện 0 vì chưa thành phẩm nào được đánh dấu); chưa bấm đánh dấu thử để khỏi đổi dữ liệu của người dùng, và chưa chạy `tests/browser/run.py` (golden có thể lệch ở chip mới). Nhãn đã gửi/đã đăng Studio của mỗi dòng (`publish`) CHƯA làm ở hộp thoại này, chỉ có ở Kho (`studioBadge`); nếu người dùng muốn thì nối `publish` của thành phẩm về video gốc qua `source_id` như đã làm cho `completed`.

## Nút "Xem kết quả ở Quy trình" ở thẻ video trong Kho (26/10/2026)

Người dùng muốn một nút icon ở video trong Kho mở thẳng kết quả ở tab Quy trình. Đã làm: `library/render.js` thêm nút mắt (`ui-eye`, class `vact-icon`, chỉ biểu tượng) giữa "Chỉnh sửa" và "⋯" khi video (hoặc video gốc của thành phẩm, qua `source_id`) có `flow.job_id`; bấm thì vào `flow.html?job=<mã tác vụ>`. `flow/history.js` `wfRestore` đọc `?job=` (chỉ nhận `[A-Za-z0-9_-]{6,64}`), mở tác vụ đó thay cho tác vụ lần trước (`auto: false` nên mở cả khi hàng đợi đã tick sẵn), cuộn tới kết quả rồi xoá `?job=` khỏi địa chỉ.

- **Why:** muốn xem lại kết quả một video từ Kho mà không phải vào tab Quy trình rồi mở hộp thoại chọn video.
- **How to apply:** tác vụ lồng tiếng tự hết hạn sau 7 ngày (`DUB_JOB_TTL`) nên video cũ bấm vào sẽ nhận toast "đã bị xoá hoặc hết hạn" dù dấu `flow` ở Kho vẫn còn. Đã bấm thử trên giao diện thật (video đầu tiên mở đúng kết quả); chưa chạy `tests/browser/run.py` nên golden có thể lệch ở nút mới.

## Tab Quy trình: thanh chạy dính ở ĐẦU và lọc theo kênh trong hộp thoại chọn video (26/10/2026)

Người dùng bảo "đưa thanh này lên trên" (thanh `.wf-runbar`: ghi chú, nút "Chọn video từ Kho", "Chạy quy trình") và "phân loại thêm theo kênh nào". Đã làm: `.wf-runbar` dính ở trên (`top: calc(var(--topbar-h) + 10px)`, ngay dưới thanh trên cùng) và vùng lưới `run` đứng đầu mọi `grid-template-areas` của `.wf-work` (cả các luật `!important` ở cuối `styles.css` và luật màn hẹp); màn ≤ 820px vẫn `position: static`. Hộp thoại chọn video có ô `#wfq-channel`: mỗi kênh (khoá = nền tảng + tên kênh) kèm số video theo nhóm trạng thái đang chọn, sắp nhiều video trước, ẩn khi chỉ có một kênh; các chip trạng thái đếm theo kênh đã chọn; "Chọn tất cả đang hiện" cũng theo kênh.

- **Why:** thanh chạy ở đáy bị tách khỏi dải công đoạn và phải cuộn tới; Kho có nhiều kênh (hiện 2: 31 + 30 video) nên cần lọc ra một kênh để chạy lần lượt.
- **How to apply:** thêm một vùng lưới mới của `.wf-work` thì sửa cả 5 chỗ khai báo `grid-template-areas` (đặt `run` đầu). Đã xem trên giao diện thật (thanh dính khi cuộn, chọn kênh 小贝饿了 ra 30 video, chip khớp tổng); chưa chạy `tests/browser/run.py`, golden có thể lệch ở id `wfq-channel`.

## Hộp thoại chọn video: tên tiếng Việt, ảnh lớn, xem trước (26/10/2026)

Người dùng thấy ảnh đại diện (44px) quá nhỏ và muốn video đã xử lý hiện tên tiếng Việt thay tên gốc, kèm icon mở cửa sổ xem trước. Đã làm: `flow.title_vi` trong chỉ mục Kho (`kho.set_flow(..., title_vi=)`, `set_flow_titles` bù hàng loạt), lấy từ `meta.titleVi` của tác vụ lồng tiếng (`long_tieng._title_vi`, ghi ở `_sync_library_flow` khi tác vụ xong/tạm dừng; giữ khi chỉ đổi trạng thái cùng tác vụ, mất khi đổi tác vụ hoặc "Đặt lại"); lúc khởi động `reconcile_library_flow` bù tên cho mục cũ còn tác vụ (đã bù đủ 42/42 video đã xong ở máy này). Giao diện (`flow/queue.js`): dòng hiện `title_vi` (tên gốc ở tooltip, tìm kiếm cả hai), ảnh 84px là nút có biểu tượng phát, bấm mở `wfqPreview`: cửa sổ nổi chồng lên hộp chọn, mặc định phát bản đã dựng (`/render/dub?web=1`) với video đã xong, có tab "Video gốc" (`/file?web=1`), bản đã dựng chưa có thì tự rơi về video gốc.

- **Why:** chữ Trung trên ảnh nhỏ khó đọc; người dùng cần nhận ra video qua tên Việt và xem nhanh mà không rời hộp chọn.
- **How to apply:** tác vụ lồng tiếng hết hạn sau 7 ngày nên mục xử lý lâu mà chưa kịp lưu `title_vi` sẽ không bù được (vẫn hiện tên gốc). Video gốc lưu hình và tiếng riêng (Bilibili) xem ở tab "Video gốc" KHÔNG có tiếng (có ghi chú trong cửa sổ). Lần đầu xem một video HEVC phải đợi dựng bản H.264. Chưa chạy `tests/browser/run.py`. Test: `tests/test_ten_viet_kho.py`, `tests/test_chi_muc_kho.py`.

## Nút "Hoàn thành" ở hộp thoại chọn video, video gốc cũng đánh dấu được (26/10/2026)

Người dùng muốn ở hộp thoại Quy trình cũng có nút chuyển qua Hoàn thành như ở Kho. Ở Kho dấu `completed` chỉ gắn trên thành phẩm, nhưng máy này chỉ có 12 thành phẩm cho 42 video đã xong, nên đã mở rộng: `kho.toggle_completed` nhận cả video gốc có `flow` xong (video chưa xử lý xong thì từ chối; bỏ dấu một mục đang có dấu thì luôn được). Dấu của video gốc mất khi video được làm lại (`set_flow` đặt lại hoặc chạy tác vụ mới); dấu trên thành phẩm không đụng. Giao diện (`flow/queue.js`): nút "Hoàn thành" ở dòng "Đã xong" đánh dấu video gốc VÀ mọi thành phẩm của nó (`wfq.products`), nút "Chuyển lại" ở dòng "Hoàn thành" bỏ dấu cả hai; thẻ video gốc ở Kho hiện nhãn "Hoàn thành" thay "Đã xử lý". Hộp thoại rộng 920px để hàng nút nằm một dòng.

- **Why:** người dùng chuyển video đã xong sang Hoàn thành ngay tại hộp chọn, không phải sang Kho tìm từng thành phẩm.
- **How to apply:** tab "Hoàn thành" của Kho (`isCompleted` ở `library/core.js`) vẫn chỉ liệt kê THÀNH PHẨM, nên video gốc đã đánh dấu mà không có thành phẩm chưa hiện ở tab đó (chỉ có nhãn ở thẻ và chip ở hộp thoại Quy trình); nếu làm nút dọn dẹp ở tab Hoàn thành thì cần quyết định cho cả loại này. Đã thử trên giao diện thật (đánh dấu rồi hoàn lại, dữ liệu của người dùng về như cũ). Test: `tests/test_chi_muc_kho.py`.

## Dọn dẹp ở tab Hoàn thành: xoá thành phẩm và mọi dữ liệu, giữ link (26/10/2026)

Người dùng muốn video đã Hoàn thành được dọn hết dữ liệu nhưng GIỮ link video gốc làm dấu "đã có, đã xong" để quét kênh/lưu link không tải lại và không xử lý lại; đã chốt: xoá luôn thành phẩm (video cuối), giữ ảnh bìa gốc. Đã làm: `kho.clean_completed` (kiểm lại điều kiện bằng `kho.completed_unit`: video gốc flow done, MỌI thành phẩm đã Hoàn thành, có dấu ở video gốc hoặc thành phẩm) xoá thành phẩm (file và hồ sơ) cùng video, tiếng, lời gốc, bản dịch, phụ đề, kết quả quét chữ, ảnh bìa Việt, thư mục bản tiếng/bản dựng của video gốc; GIỮ hồ sơ (link, khoá, tên, kênh, ảnh bìa gốc, `flow` kèm `title_vi`) đặt `archived` (lý do "Hoàn thành") và `completed`. `find_by_key`/`check_urls` thấy `archived` nên crawl và lưu link bỏ qua. Route `GET/POST /api/library/cleanup-completed` (`don_kho.ung_vien_hoan_thanh`), nút "Dọn dẹp Hoàn thành" ở tab Hoàn thành của Kho (`library/cleanup.js`, hộp xác nhận liệt kê xoá gì/giữ gì). Kho coi video gốc là Hoàn thành khi có dấu riêng HOẶC mọi thành phẩm của nó có dấu (`completedSources` ở `library/core.js`, khớp hộp thoại Quy trình); video gốc đã Hoàn thành chuyển khỏi tab Video gốc sang tab Hoàn thành; menu ⋯ của video gốc có "Đánh dấu hoàn thành"/"Chuyển lại video gốc".

- **Why:** cần giải phóng dung lượng mà vẫn không để quét kênh tải lại video đã xong (xoá hẳn mục sẽ mất link).
- **How to apply:** thao tác KHÔNG hoàn tác. Đã thử bằng Kho giả (`DATA_DIR` tạm, cổng 8001, đã xoá): đĩa chỉ còn ảnh bìa gốc, `POST /api/library/check` báo link là đã có; dữ liệu thật chưa dọn (lúc kiểm tra có đúng 1 video đủ điều kiện, ~130 MB). Thành phẩm không có `source_id` (đã chia/nối) hoặc mà video gốc còn thành phẩm chưa Hoàn thành thì không được dọn. Đừng thêm đường xoá mục Hoàn thành làm mất link. Test: `tests/test_don_hoan_thanh.py` (Kho tạm, kiểm file thật trên đĩa).

## Quy trình 2 ghép clip Bilibili báo "Không đọc được file": ffprobe thiếu header (26/10/2026)

Ghép 2 clip Bilibili (luồng hình tách riêng) với tiếng YouTube lỗi 422 ở `/api/edit/compose` dù bước tách mp3 qua. Nguyên nhân: `_do_file` (ffprobe) đọc URL CDN trần, không User-Agent/Referer/Cookie của phiên phân tích; ffmpeg thì có (`_tuy_chon_dau_vao_ffmpeg`) nên chỉ ffprobe bị CDN từ chối. Đã sửa `_do_file` dùng cùng tuỳ chọn đầu vào (`tests/test_do_file_header_cdn.py`); chạy lại đúng link của người dùng thì ghép chạy được.

- **Why:** mọi nơi probe nguồn là link (ghép, chỉnh sửa, phát hiện vùng chữ, lồng tiếng) đều đi qua `_do_file`; lỗi chỉ lộ ở link cần header (Bilibili/TikTok), và `_build_compose` lỗi thì xoá thư mục tác vụ nên không còn dấu vết trong `data/edit/jobs`.
- **How to apply:** gọi ffprobe/ffmpeg với URL thì luôn thêm `_tuy_chon_dau_vao_ffmpeg(url)`. Chưa xử lý: `fit=loop` mở mỗi lần lặp một đầu vào `-i` riêng cùng URL CDN nên clip ngắn lặp nhiều lần (tiếng 50 phút, clip 7 phút) tải CDN nhiều lần, chậm khi Bilibili ẩn danh (~150 KB/s); nên tải clip về một lần hoặc dùng `-stream_loop` nếu người dùng than chậm. Ô link clip của Quy trình 2 nay là một `textarea` (link cách nhau bằng dấu cách/xuống dòng, file tải lên xếp sau); hai ô nhập được nhớ ở `localStorage` khoá `clipnest-swap-inputs` khi bấm chạy. `tests/browser/golden.json` chưa cập nhật (bộ chạy đầy đủ quá 240 giây vì kịch bản `flowRun`, bước `library-item` của Quy trình 1 (`wfRunOne`) treo từ trước, cả ở bản HEAD cũ; các kịch bản khác chạy 5 đến 14 giây, `flowSwap` 19 giây): chạy `--update-golden` khi chạy được.

## Quy trình 2: bước "Kiểm tra các link video" (26/10/2026)

Người dùng muốn một bước kiểm tra link hiển thị rõ ở danh sách bước. Bước 1 của Quy trình 2 (`pages/swap.js`: `swCheckSource`, `swCheckRow`) kiểm tra lần lượt tiếng rồi từng clip (link hoặc file tải lên), mỗi nguồn một dòng `.sw-check` (đang kiểm tra / đạt kèm tên, nền tảng, thời lượng / lỗi kèm lý do), kiểm tra HẾT rồi mới báo `N/M nguồn lỗi` và dừng trước khi tách mp3 và ghép; link lặp chỉ hỏi server một lần; file tải lên phải có tiếng (nguồn tiếng) hoặc có hình (clip).

- **Why:** trước đây bước gộp "Lấy thông tin các link" dừng ở link lỗi đầu tiên và không cho biết link nào ổn, lỗi lộ muộn ở bước ghép.
- **How to apply:** dòng kiểm tra dùng `div`, không dùng `li` vì `.wf-steps li` có kiểu đường nối riêng. Muốn thêm điều kiện kiểm tra thì thêm vào `swCheckSource` (ném `Error` có lý do). Test giao diện: `tests/browser/scenarios.mjs` (`flowSwap`).

## Đăng bằng trình duyệt thật lên YouTube / Facebook (27/10/2026)

Người dùng muốn bước cuối của quy trình không chỉ gửi sang Studio mà AutoReup tự mở trình duyệt, upload và đăng; lưu trước các nơi đăng (kênh YouTube, Facebook page hoặc tài khoản cá nhân). Đã chốt: AutoReup tự làm bằng DevTools (không nhờ Claude in Chrome mỗi lần), đăng **công khai ngay**, giữ Studio làm lựa chọn riêng. Đã làm `services/tu_dong_hoa/dang_trinh_duyet.py`, mục "Nơi đăng" ở trang Lịch, mục "Đăng bằng trình duyệt" trong khung Sửa quy trình, menu "Đăng bằng trình duyệt" / "Chạy thử đăng" ở Kho. Đã đăng thật một video lên YouTube và Facebook cá nhân thành công.

- **Why:** Studio là phần mềm riêng phải chạy kèm; người dùng muốn một luồng duy nhất reup → đăng.
- **How to apply:** đăng công khai khó thu hồi, nên thử bằng `chay_thu` (dừng trước nút đăng cuối) trước khi đăng thật; không tự đăng thật khi chưa được người dùng cho phép đúng video và nơi đăng. Đăng nhập là việc của người dùng (cửa sổ riêng, tự đóng khi xong); không nhập mật khẩu thay. Facebook page (Business Suite) chưa đăng thử thật. Khi báo lỗi mà nghi video đã lên thì kiểm tra trên nền tảng rồi dùng `POST /api/library/{id}/dang/da-dang` để sửa dấu, đừng `force` đăng lại (sẽ trùng).

- **Cập nhật 27/10/2026:** đã thêm TikTok (đăng thật 1 video thành công), tên và logo nơi đăng, gom Nơi đăng theo nền tảng, và **hashtag do AI gợi ý ở bước viết tên/mô tả, tự nối vào mô tả khi đăng** (video cũ chưa có thì gợi ý bù lúc đăng). Đăng thật cần người dùng cho phép đúng video và nơi đăng; Facebook page đã đăng thật 1 lần (Business Suite hiện hộp thoại "Đang xử lý thước phim", AutoReup tự bấm Xong). Bộ test đầy đủ 1083 qua. Mô tả bài TikTok đã đăng thử đầu tiên thiếu dòng tiêu đề (lỗi đã sửa cho lần sau, bài cũ chưa sửa).
