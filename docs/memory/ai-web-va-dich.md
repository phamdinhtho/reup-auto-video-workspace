# AI web chat và dịch

Grok / Qwen / Meta AI / ChatGPT / DeepSeek / Claude CLI: thứ tự dùng, đăng nhập, trình duyệt chung, lỗi AI web chat, dịch theo lô, độ phủ lời gốc. Bản này bỏ số đo chi tiết, tên test và lịch sử lỗi đã sửa; giữ quy ước, quyết định của người dùng, bẫy còn hiệu lực và việc chưa kiểm.

## Quy ước chung

- Gemini web chỉ tạo ảnh bìa. Việc AI khác (dịch, rút gọn, OCR chữ ảnh, hiệu đính, viết tên/mô tả) đi qua các AI web (`chat_web.py` và các `*_web.py`). Việc AI mới đi qua `chat_web`, đừng thêm đường Gemini hay API key. Ngoại lệ 05/11/2026: tab Nội dung dùng Claude web cho chữ, Gemini/Meta tạo ảnh bài đăng.
- Thêm trình dịch thì thêm một dòng vào `rows` của `translator_chain` (có test khớp). Luôn xem `result.translate` / "Dịch bằng: …" để biết trình dịch nào thật sự dùng.
- Điều khiển TRÌNH DUYỆT THẬT qua DevTools, được phép giả UA và che dấu hiệu tự động hoá để vượt chặn khi cần; cửa sổ đăng nhập mở như Edge thường (`_launch_plain`), người dùng đóng khi xong. Cookie một mình không đủ cho DeepSeek (cần token/localStorage). Giao diện đổi thì chỉnh bộ chọn (`WEBCHAT_INPUT_SELECTOR`, `GEMINI_*`, `META_*`) hoặc `WEBCHAT_SHOW=1` để nhìn; đừng đoán. Thử riêng với DeepSeek phải bảo đảm server rảnh và không có `msedge` giữ hồ sơ.
- **Tái dùng cuộc trò chuyện (mọi AI web chat):** người dùng chọn dùng lại cuộc cũ vì mở chat mới mỗi lượt bị coi là spam; ưu tiên này cao hơn rủi ro trộn ngữ cảnh. Chỉ lỗi báo cuộc không dùng được (hết hạn mức, quá dài, bận, bị xoá, đầy cửa sổ ngữ cảnh) mới bỏ cuộc và mở cuộc mới; **đừng thêm đường nào mở cuộc mới ngoài đó**. Mọi lời nhờ phải tự đủ bối cảnh (video context ≤ 700 ký tự). Mỗi lượt gắn mã `(ref-xxxxxxxxxx)` và chỉ đếm khối trả lời SAU tin chứa mã.
- Dọn chat cũ (chừa 2, 08:00 sáng khi app mở, nút ở `ai.html`): không xoá được hoặc không thấy đoạn nào phải là LỖI, không `ok: true`. Gemini/Meta dọn bằng giao diện (menu Radix cần `pointerdown`); DeepSeek bằng API (lệnh xoá chưa chạy với chat thật).
- Google Translate ĐÃ GỠ (16/11/2026, người dùng: "chỉ có 1 đường làm việc qua AI"): đừng thêm lại trình dịch máy nào làm dự phòng. "Dịch không đổi chữ" → kiểm `POST /api/translate` có `error: true` trước.
- AI dịch: `ai.html` quản lý nhiều key, model lấy động qua `/models` (liệt kê được ≠ gọi được). Đừng đổi model gợi ý trong `AI_PROVIDERS` khi chưa thử bằng key thật.
- **Test không được gọi AI thật** trên máy đã đăng nhập: test chạm `doc_chu._read_batches` patch `OCR_META_DU_PHONG = False`; test cần cấu hình AI thì patch `CONFIG_FILE` / `enabled`. `tests/__init__.py` đã cô lập `DATA_DIR` và `AUTOREUP_DB`. Server `--reload` theo dõi cả `tests/`: sửa `.py` làm server nạp lại (mất ~60 giây) và cắt việc đang chạy.
- Trình duyệt chung đang ở chế độ "hiện": cửa sổ thử mở thật trên màn hình, người dùng thao tác tay được. Thử với dịch vụ thật chỉ dùng ảnh tự tạo, nói trước nếu việc thử để lại đoạn chat trong tài khoản.

### Quy tắc dịch sang tiếng Việt (lời dặn nối vào mọi lời nhờ dịch / viết tên)

- **Tiền tệ (02/11/2026, người dùng: "không dùng tệ nữa, quy đổi sang VND, ví dụ ăn sạch với 200k"):** `dich.quy_tac_tien_te(target)` chỉ có khi đích là `vi`, gắn vào `_ai_instruction`, `dich_dai._polish_system`, `compose_meta`. Số NGUYÊN, không số lẻ ("1,2 triệu", "3 triệu 6", "55,5k" là sai); dưới 1 triệu làm tròn tới 5k, từ 1 triệu làm tròn tới triệu nguyên. `TY_GIA_TE_VND` = 3600 là xấp xỉ do mình chọn; đổi số thì sửa cả ví dụ trong lời dặn. Khoá bộ nhớ đệm đã đổi (`vnd`, tên/mô tả `v3`) nên video chạy lại từ bước dịch tốn thêm lượt. Chưa nghe thử giọng đọc "200k".
- **季 của phim/truyện là "Phần", không "Mùa" (08/12/2026):** `dich.quy_tac_phan(target)`; chỉ mùa thật (春季, 夏季) mới là "mùa".
- **Prompt biên tập phụ đề của người dùng (16/11/2026):** `dich.QUY_TAC_PHU_DE_VI` đi vào mọi lời nhờ dịch lời thoại sang tiếng Việt (`_ai_instruction`, `_draft_system`, `_polish_system`); tên kênh / tiêu đề không có nó.
- Thêm lời dặn dịch mới thì nối cả `quy_tac_tien_te` lẫn `quy_tac_phan`. Thêm AI vào chuỗi viết tên thì thêm ở CẢ `dich.compose_meta` lẫn `quy_trinh._translate_meta`.

## Grok (12/11/2026)

Người dùng: Meta AI thay DeepSeek "quá chậm", "Grok chính, DeepSeek phụ", và khi Cloudflare chặn: "thêm cookie login trước".

- Cloudflare chặn grok.com ngay khi mở bằng DevTools nên đăng nhập bằng COOKIE lấy từ trình duyệt thật của người dùng (cần `cf_clearance` và `sso`; `cf_clearance` gắn với User-Agent và địa chỉ mạng nên phải lấy từ cùng máy, cùng Edge, cùng mạng) hoặc bằng cửa sổ thường không có cổng gỡ lỗi.
- Code: `grok_web.py` (`import_cookies`, `_page()` nạp cookie bằng `Network.setCookie` trước khi mở trang), route `/api/grok*`, thẻ Grok ở `ai.html`. Đọc chữ trên hình: chuỗi Grok → Qwen → DeepSeek → Meta (tuỳ chọn); trần ảnh mỗi tin: Grok 100, DeepSeek 32, Meta 10; một nơi hỏng 2 nhóm liên tiếp thì bị bỏ qua cho phần còn lại của video. Kết quả lưu từng lần hỏi. Đo bằng ảnh giả sạch; video thật nền nhiễu phải đo lại.
- **Mỗi lần hỏi Grok KHÔNG được mở chat mới (13/11/2026):** `_lay_url_cuoc` lưu `last_session_url`, `_mo_cuoc(moi=False)` tìm cuộc gần nhất qua API thay vì tạo mới.
- **GIÁ TRỊ COOKIE KHÔNG BAO GIỜ ra ngoài:** không trả qua API, không ghi log, không nằm trong lỗi; model `NhapCookieGrok` cố ý KHÔNG có ràng buộc nào (pydantic lặp lại giá trị trong lỗi 422). Xoá cookie chỉ xoá bản đã lưu, không xoá cookie cả hồ sơ chung.
- **Dọn chat cũ Grok** (`clean_old_sessions`, chừa 2, chat gắn sao không bị xoá): lệnh `DELETE /rest/app-chat/conversations/<id>` là ĐOÁN theo tên API, chưa chạy thật; sai thì hàm báo lỗi kèm mã HTTP.
- **Dọn FILE đã tải lên Grok, chừa 3 mới nhất (13/11/2026):** mục Files đầy dần vì mỗi lần đọc chữ đính tới 100 ảnh. Đường API xoá (`DELETE /rest/assets/<id>`) KHÔNG đáng tin cho vài trăm file (chạy ~6 phút rồi dừng ở ~79/597). Dùng đường GIAO DIỆN `clean_files_ui` (trang Thư viện, tab "Phương tiện", menu ⋯ → Xóa, nhấp chuột thật trong cửa sổ Grok đã đăng nhập của AutoReup; KHÔNG điều khiển trình duyệt của người dùng): đã xoá 517 file trong ~20 phút, kiểm lại bằng API khớp. Bẫy: cú nhấp đầu vào tab có thể không ăn (kiểm `aria-selected`); so chữ bỏ dấu vì "Xóa"/"Xoá"; sửa `.py` khi việc xoá đang chạy sẽ cắt nó; PowerShell cần `OutputEncoding` UTF8; đọc `data/` bị chặn (đúng quy ước). Chưa nối vào lịch 08:00 vì xoá file không hoàn tác. Chưa có test cho `clean_files_ui`.
- **Grok nghe âm thanh (13/11/2026):** nguồn `src:grok` (`phu_de_grok.py`, `nghe_am_thanh`), chép lời gốc + nhãn cảm xúc (lưu cạnh lời gốc, `long_tieng` dùng thẳng). Grok nhận mp3 qua `input[type=file]`. Mốc giờ Grok chỉ chính xác cỡ 0,1 đến 0,3 giây nên có hai lớp: prompt ép `SSS.mmm` (kèm ví dụ cấm hiểu nhầm "chia 100") và `moc_giong_noi.py` ghim mốc bắt đầu câu vào sóng âm (±0,8 giây; không thấy điểm rõ thì giữ mốc Grok; `_chuan_hoa_thang_do_giay` tự nhân 100 khi mật độ câu dày bất thường). Chỉ dịch điểm BẮT ĐẦU câu. Chưa thử trên video có nhạc nền liên tục / nhiều người nói chồng nhau.
- **Meta AI đọc chữ trên hình (dự phòng, TẮT mặc định, `OCR_META=1`):** nhận tối đa 10 file mỗi tin; Meta dựng JSON thành khung cây nên dùng dòng `số dải | chữ` + `DONE`.

## Trình duyệt dùng chung (02/11/2026)

- Người dùng muốn khi chạy project thì MỞ MỘT trình duyệt, giữ và xử lý trên đó. Một trình duyệt = một hồ sơ (`data/login/chung/`, chính là hồ sơ `dang-youtube` cũ, giữ phiên Google/YouTube); Facebook, TikTok, DeepSeek phải đăng nhập lại. Edge chỉ cho một tiến trình mỗi hồ sơ nên "dùng chung trình duyệt" = "dùng chung hồ sơ": mỗi trang web một tài khoản; đăng nhập thường phải đóng cả trình duyệt chung; một cửa sổ kẹt không được kéo sập cả trình duyệt (đóng cửa sổ, không giết tiến trình).
- Mỗi tính năng một CỬA SỔ riêng (không phải tab). Cửa sổ ĐĂNG BÀI (YouTube/Facebook/TikTok) được GIỮ và dùng lại ("không đóng vì video dài upload lâu"); DeepSeek đóng sau ~2 phút rảnh. Hạn chờ upload gia hạn khi tiến độ trang còn đổi (kẹt khi đứng yên >10 phút hoặc >24 giờ). Chưa đo upload nhiều giờ thật. Còn 3 bản nháp trùng tên trên kênh YouTube AI Short Film, người dùng tự xoá.
- Tab nền KHÔNG chạy sai: một lệnh `Emulation.setFocusEmulationEnabled` mỗi tab sửa hết. Lý do còn lại giữ cửa sổ riêng: đã chạy thật 8/8, việc song song không tranh tiêu điểm, và rủi ro chưa đo là Edge cho tab nền "ngủ" khi upload nhiều giờ. Muốn gom tab thì làm tuỳ chọn `"tab": true` và thử upload vài giờ.
- **Cửa sổ hiện cho người dùng chỉ chiếm ~1/4 màn hình (13/11/2026):** `cua_so_mot_phan_tu()` áp cho cửa sổ đăng nhập thường, cửa sổ đầu của trình duyệt chung (chế độ hiện) và cửa sổ Grok khi đưa vào màn hình. CỐ Ý KHÔNG áp cho cửa sổ tự động hoá (đăng bài, đọc tên/logo kênh, AI web ở chế độ hiện) và cửa sổ đăng nhập lấy cookie của `dang_nhap_nen_tang`: viewport hẹp làm YouTube Studio đổi layout và hỏng việc dò. Chưa xem bằng mắt cửa sổ đăng nhập ở cỡ mới.
- Các hồ sơ cũ (`dang-facebook`, `dang-tiktok`, `deepseek-web`, `douyin`, `bilibili`, `tiktok`, ~3 GB) còn trong `data/login/`, người dùng tự xoá. Đăng nhập lấy cookie cho yt-dlp CHƯA chuyển sang trình duyệt chung (`dang_nhap_nen_tang` gọi `Storage.clearCookies`). `Browser.close` KHÔNG được chuyển tới trình duyệt chung; `Target.createTarget` đặt được cửa sổ ngoài màn hình (-32000).
- **Keepalive DevTools (18/11/2026):** `websockets` dừng đọc khi 16 khung chưa ai lấy nên pong kẹt và kết nối bị cắt sau ~40 giây. Đã sửa bằng `max_queue=None` ở `_KhachDevTools`; **đừng đặt lại `max_queue` có giới hạn.** Nâng `websockets` thì kiểm `_KhachDevTools` trước.
- **Đăng nhập kiểu thường đóng cả trình duyệt chung** nên cắt ngang AI khác đang chạy. Cửa sổ bị đóng mang lý do `LY_DO_DANG_NHAP`; `dich._translate_dong` và `cam_xuc._hoi_ai` bắt `LoiTrinhDuyet` để chuyển AI kế. Chờ cửa sổ đăng nhập đóng rồi dịch tiếp: chưa làm. Lỗi đăng nhập AI web phải nói bước hỏng và nội dung lỗi: dùng `chat_web.loi_dang_nhap(e, da_dong_cua_so)` ở cả 7 module (không áp sang `dang_nhap_nen_tang`, nội dung lỗi có thể chứa dữ liệu nhạy cảm).

## Annamax đã gỡ hẳn (13/11/2026)

Người dùng yêu cầu "xóa bỏ Annamax AI". Đã xoá toàn bộ; **đừng thêm lại** nếu chưa được yêu cầu.

## ChatGPT (09/11 đến 21/11/2026)

- **Viết tên/mô tả video:** công tắc `video_meta` tách khỏi `enabled` (dự phòng viết bài Nội dung); dùng chung phiên đăng nhập. Chuỗi viết tên: Claude → ChatGPT → DeepSeek → dịch thường.
- **Dùng lại cuộc trò chuyện:** việc văn bản gọi `chatgpt_web.ask(..., url=chatgpt_web.CUOC_VAN_BAN)`; việc MỚI phải truyền `url=CUOC_VAN_BAN`. Chỉ sau `LOI_LIEN_TIEP_DOI_CUOC` = 5 lần lỗi liên tiếp mới bỏ cuộc; chưa nhớ cuộc nào thì lấy cuộc đầu thanh bên. Tab Nội dung vẫn mở cuộc mới (link riêng từng Page). Dọn chat cũ: `clean_old_sessions` (giữ cuộc dịch đang dùng và cuộc của Page, bỏ qua cuộc ghim), nút `aic-clean`; API của chatgpt.com là đoán theo cách trang dùng.
- **Cuộc đầy cửa sổ ngữ cảnh:** `_cuoc_day` nhận biểu ngữ, sang cuộc mới rồi gửi lại đúng lời nhờ một lần. Chữ tiếng Việt lấy từ ảnh người dùng; chữ tiếng Anh là ĐOÁN. Biểu ngữ đổi chữ mà kẹt 300 giây thì chụp lại chữ chính xác rồi chỉnh `CUOC_DAY_MAU`.
- **Cách đọc câu trả lời (giao diện app shell):** lượt trả lời là `div[data-content-search-unit-key$=":assistant"]`; không khớp bộ chọn thì đọc "theo cấu trúc" và có thể đọc nhầm thanh bên/chân trang (đã bỏ phần tử sticky/fixed). Tin dài (> ~9.900 ký tự) thành tệp đính kèm "Văn bản đã dán" làm mất mã `ref-` và ChatGPT hỏi lại: đã gõ thêm `GHI_CHU_DINH_KEM` có mã `ref-`; đọc theo mốc chỉ lấy khối SAU tin người dùng mới hơn (`last_user`). Câu trả lời đã xong nhưng sai định dạng không bị coi là pending; còn nút Ngừng thì không kết luận "sai định dạng". Trang không cho chữ (khối `:assistant` rỗng, #48) thì hỏi API của trang (`/backend-api/conversation/<mã>`; chữ là markdown thô). Chẩn đoán ghi `api=<loại>:<trạng thái>:<độ dài>` ở ĐẦU vì bảng lỗi chỉ giữ 400 ký tự. Nút Dọn chat xoá luôn cuộc của lỗi vừa gặp: soi cuộc TRƯỚC khi dọn.
- **Ô góp ý của bảng khảo sát (#56):** `textarea` trơn khớp nhầm ô góp ý đứng trước ô soạn tin. `INPUT_SELECTOR` = `#prompt-textarea, form div.ProseMirror[contenteditable="true"]`; **đừng đưa `textarea` trơn hay bộ chọn ngoài `form` vào lại.** Gặp "nút Gửi=không thấy" thì đo xem bộ chọn đang trúng phần tử nào.
- Cách thử an toàn khi ChatGPT đang TẮT: bật tạm bằng `PUT /api/translate/chatgpt {"enabled": true}`, thử, tắt lại trong `finally`, kiểm `GET /api/activity` trước.
- **Cloudflare (21/11/2026):** người dùng chỉ cần bấm "Đăng nhập lại ChatGPT" là qua xác minh. `cho_xac_minh.py` nhớ dấu xác minh 15 phút (lượt hỏi báo lỗi ngay), xoá khi vào được trang và đánh dấu lỗi đã sửa; đăng nhập thành công ở cả 7 module gọi `_set_last(True)`. **Cố ý KHÔNG tự mở cửa sổ đăng nhập khi gặp xác minh** (làm cắt ngang AI khác). Bẫy Grok chưa gặp: cookie `cf_clearance` cũ đã lưu có thể đè cái mới từ cửa sổ đăng nhập. DeepSeek, Gemini, Meta, Qwen chưa có nhận diện Cloudflare.

## Lỗi AI web chat lưu vào SQLite (14/11/2026)

Người dùng: "AI nào update đổi element là khả năng lỗi rất cao, có lỗi thì hiện icon ở header, xem chi tiết, tôi gửi lỗi cho bạn fix, fix xong đánh dấu đã fix hoặc xoá."

- Bảng `loi_ai_web` (`data/autoreup.db`), `ai/services/loi_ai_web.py` (`@theo_doi` bọc hàm vào của 7 module), route `/api/ai-errors*`, nút `#ai-err-btn` ở thanh trên.
- Quy trình: người dùng bấm "Sao chép lỗi mới" rồi dán cho Claude; sửa xong thì `POST /api/ai-errors/{id}/fixed`. Lỗi cũ tái diễn tự mở lại thành "mới" = bản sửa chưa hiệu quả. Lỗi Cloudflare / đăng nhập không phải lỗi code: không đánh dấu, tự đóng khi vào lại được. Lỗi phía máy chủ của AI (quá tải, từ chối, "đã xảy ra lỗi") không ghi bảng (`_BO_QUA_CAU`, `_BO_QUA_TEN_LOP`).
- **Bài học chung:** "sai định dạng" / "giao diện đổi" thường là nhãn sai. Mở lại cuộc trò chuyện thật (script CHỈ ĐỌC trong cửa sổ riêng, `atexit._clear()` cuối script) trước khi sửa bộ đọc. Lỗi cụm vài phút ở nhiều AI thì tìm lỗi Cloudflare/đăng nhập vừa đánh dấu sửa ngay trước đó. Bẫy: `except RuntimeError: raise` ở các hàm hỏi AI nuốt cả lỗi DevTools lẫn lỗi huỷ (cả hai là RuntimeError); lỗi tạm thời của trang phải bắt trước nhánh đó. Script thử bằng tiến trình riêng phải `atexit._clear()` vì `trinh_duyet_chung` đăng ký `atexit` đóng cả trình duyệt chung.

## Lấy lời gốc từ video

### Thứ tự nguồn và công tắc

- Thứ tự trong `quy_trinh.gather_cues`: đã lưu → phụ đề YouTube → lời theo mốc phụ đề cứng (`src:moc`) → Meta AI nghe (bản nhẹ, công tắc `meta_nghe`) → Grok → Qwen → whisper (TẮT từ 17/10/2026, `WHISPER_ENABLED=1` mới bật) → DeepSeek ngoại lệ cuối (`deepseek_cuoi`, thực chất chỉ đọc chữ in trên hình). Công tắc ở `data/loi_goc.json` / trang AI dịch tab "Lấy lời từ video"; Grok và Qwen có công tắc RIÊNG (`grok_nghe`, `qwen_nghe`; test tắt Grok phải patch cả hai); OCR bằng AI (`ocr_ai`) mặc định TẮT.
- Mọi nguồn (cả bản đã lưu) qua `gop_cau_lap` (xem "Câu lặp"). Lưu lời gốc bằng route (`PUT /api/library/{id}/cues` → `danh_dau_loi_goc_nhap`), KHÔNG ghi file hay `kho.save_cues` từ tiến trình riêng: chỉ mục Kho nằm trong RAM của server, và chỉ ghi file thì trang Kết quả vẫn hiện lỗi cũ / "Làm lại từ bước này" xoá lời vừa lưu. Trang Kết quả rơi về quy trình được GÁN khi không có `flow.by`.
- `kho.CUES_MAX` = 6000 (trước 3000 làm cắt im lặng lời gốc dài). Cờ `hard_subs` của Kho không đáng tin để quyết định OCR.
- Đổi giới hạn nào thì rà chữ giao diện ở `public/js/pages/nguonloigoc.js` và `public/ai.html` (từng ghi sai "không quá 1 giờ", "chia đoạn 10 phút").

### Meta AI nghe video

- **Bản nhẹ (14/11/2026):** file gửi Meta LUÔN là bản nhẹ: hình đen 320x240 + AAC 32 kbps mono 16 kHz (người dùng chốt 32 sau khi thử thật: nghe đúng hơn 16 kbps, đặc biệt từ hiếm và thành ngữ). Bản cũ gửi ~740 MB làm lỗi "File video lớn hơn 400 MB". Tên riêng vẫn hay nghe nhầm.
- Meta AI chép ĐÚNG chữ nhưng mốc giờ thô (số giây nguyên, lệch ~1 đến 3 giây, có thể trôi theo bậc tới vài phút ở video dài, và đôi khi dán mốc phút-giây dính liền kiểu `1328.0` = 13:28, đã có `chuan_hoa_phut_giay` / `tach_cau`). Nên có ghim sóng âm (`CUA_SO_GHIM` 1,1 giây, có thể không sửa hết) và `chinh_gio_ocr.py` chỉnh theo phụ đề in trên hình đọc tại máy (video có phụ đề cứng). Có thể lẫn dòng RÁC ở cuối (lời trợ lý giọng nói), chưa tự lọc.
- **Không có trần thời lượng cho Meta AI** (người dùng: "Meta AI vẫn nhận"): đừng thêm lại `MAX_SECONDS`. Hạn chờ trả lời `max(ANSWER_TIMEOUT 900 giây, 0,5 x thời lượng)`. Chưa đo video vài giờ.
- **Đoạn chat:** `ask_video` LUÔN mở chat mới (đọc chữ cả trang nên dùng lại chat cũ sẽ lẫn dòng của video trước) và nhớ đoạn chat `/prompt/<mã>` sau khi xong (`_la_doan_chat_meta`). `hoi_tiep` mở lại đúng đoạn đã nhớ; không mở được thì báo lỗi, KHÔNG gửi vào trang đang hiện. Chưa kiểm trên meta.ai thật đường dẫn sau khi gửi video có đúng mẫu `RE_CHAT` không.
- **Lỗi trang đã xử lý:** nodeId hết hiệu lực khi trang dựng lại (`_dat_file_vao_o_chon` lấy nodeId và đặt file trong cùng vòng thử lại, tải lại trang một lần khi hết giờ); `_loi_dieu_khien` đổi lỗi tab bị đóng ("Session with given id not found") thành câu rõ ràng + thử lại một lần ở `check()`; sáu AI web còn lại chưa dùng `tab_da_dong`.
- **#122 / #121 / #124 (Meta im lặng):** Meta nhận tin mà không trả lời; `ask_video` nay sau `MO_CHAT_SAU` mở đoạn chat mới ở thanh bên, báo lỗi sớm khi Meta tự báo lỗi, sai định dạng (60 giây) hoặc không có chữ nào sau lời nhờ (120 giây, tải lại một lần rồi `MetaKhongPhanHoi`); ảnh bìa: `GEN_KHONG_PHAN_HOI_SAU` = 180 giây từ lúc gửi rồi thử lại ở đoạn chat mới. **Chưa đo:** Meta có luôn hiện nút Dừng suốt lúc nghe video dài không (nếu không, ngưỡng 120 giây có thể bỏ nhầm). Nguyên nhân thật Meta im lặng chưa biết: đọc dòng Chẩn đoán ("đã tải lại N lần", "chữ trang đổi", "KHÔNG khớp RE_CHAT").
- **Bấm Gửi quá sớm (#72 đến #80, nguyên nhân thật):** bấm Gửi 0,5 giây sau khi gõ làm tin nằm ở đoạn chat không bao giờ có trả lời. `_go_loi_nho` chờ `GUI_CHO_SAU_GO` 5 giây (+1 giây mỗi 1000 ký tự trên 2000, tối đa 15) rồi mới gửi; `_gui_tin` chờ nút Gửi bật, xác nhận ô trống, bấm lại, rồi nhấn Enter một lần (chưa đo Enter có hiệu quả không); `_cho_khung_soan` chờ khung soạn thật có nút Gửi. Trang trả lỗi mạng ("Connection reset") thì tải lại tối đa 2 lần. Bẫy: `execCommand('delete')` không xoá được khung soạn Meta (dùng Ctrl+A rồi Backspace); sau tải lại ảnh gốc có thể mất alt nên chỉ nhận ảnh alt `gallery/`.
- **Meta dịch chữ (`hoi_chu`, #60, #118):** dùng đoạn chat riêng `cuoc_dich` rồi trả trang về chỗ cũ (đừng bỏ: `hoi_tiep` gửi vào đoạn chat ĐANG MỞ). `_phan_moi` bỏ phần lời nhờ trang hiện lại; Meta thu gọn tin dài; trang không tự sang đoạn chat mới thì mở đoạn mới ở thanh bên. Câu Meta tự báo lỗi ("Đã xảy ra lỗi") → `MetaLoiPhiaMeta` + thử lại ở đoạn chat mới, không ghi bảng lỗi. Chưa đổi lời nhờ dịch cho riêng Meta (nó từng nghĩ "chưa thấy nội dung đầu vào").

### Lớp đánh giá độ phủ lời gốc (14/11/2026)

Người dùng: video 1 giờ mà AI mới chép tới 20 phút thì lồng tiếng lỗi; cần lớp đánh giá, cho phép thiếu 2%, thiếu thì gọi viết tiếp trong CHÍNH đoạn chat.

- `do_phu_loi.py`: biết "sub cuối ở giây nào" bằng dòng cuối so với vùng có tiếng nói đo từ sóng âm. Meta viết tiếp trong cùng đoạn chat (`hoi_tiep`); Grok/Qwen nghe lại đúng khoảng thiếu. Tối đa 3 lần, hai lần liền không thêm dòng thì dừng; thiếu thì báo lỗi, không lưu, rơi sang nguồn sau.
- Quyết định mình chọn: dung sai = max(2% thời lượng, 8 giây) tính theo số GIÂY CÓ TIẾNG NÓI không dòng nào phủ (không theo phút thô); mức GẦN ĐỦ 5% (`gan_du`, `MetaGanDu`) dùng khi không còn nguồn nào khác (bản gần đủ đứng trước whisper và DeepSeek cuối); lời đã lưu không bị đánh giá lại; luật mềm cho đầu video (`khoang_thieu_dau`): chỉ hỏi thêm, **đừng biến thành luật cứng**.
- **Bẫy:** sóng âm chỉ tin khi lặng > 15% và chênh nói/lặng ≥ 12 dB; nhạc nền liên tục thì sóng âm tính nhạc là lời (đã thấy "thiếu 7:41" và "thiếu 19:44" phần lớn là nhạc/lỗi định dạng); mỗi dòng chỉ phủ 12 giây sau mốc.
- **Video nguồn có thể LẶP thật** (người đăng ghép nhầm đoạn, ~9 phút): đừng thêm bước lọc "đoạn lặp" vào lời Meta; kiểm bằng OCR phụ đề trước. Chưa có cách tự phát hiện video nguồn bị ghép lặp.
- Việc còn mở: video búp bê trẻ em `9562848d8f76` hỏng ở mọi nguồn nghe (có thể phần cuối chỉ là nhạc, chưa kiểm).

### Lời theo mốc phụ đề cứng: máy tự đọc chữ (16 đến 20/11/2026)

- `moc_phu_de.py` (bước `src:moc`): tự tìm dải phụ đề, cắt mốc từng câu bằng ffmpeg + so khung, rồi đọc chữ. Ý tưởng "gửi mốc cho Meta điền chữ" do người dùng đề xuất và chọn làm mặc định, nhưng **hai lần chạy thật (17/11, 20/11) Meta điền 0 câu** (mốc Meta chỉ chính xác ±1 đến 3 giây trong khi mỗi câu ~2 giây, lệch một câu là cả lô hỏng) và tốn ~5,5 đến 15 phút. Người dùng: "đâu khác nào OCR từ đầu, tốn thời gian mà phí tài nguyên AI".
- **Đã chốt (20/11/2026, "ok"): mặc định `moc_ocr = True`** (máy OCR luôn). OCR nhanh gấp ~10 lần: `doc_nhieu` cắt từng dòng chữ bằng `mat_na_chu` rồi CHỈ chạy `RapidOCR.recognize_txt` theo lô `LO_DOC` = 50 (~0,04 giây/câu; cả video 1704 câu ~1 phút; bước Lời gốc video 1 giờ ~5 phút, phần lớn là cắt mốc). `_ve_gian_the` đổi phồn thể sang giản thể khi video chủ yếu giản thể; `lam_sach_ocr` sửa lỗi hệ thống (vd "了" đọc thành "7") và rác sau dấu câu. `recognize_txt` là của RapidOCR 3.x: nâng thì chạy `test_rapidocr_that_doc_phu_de_hai_dong`.
- **How to apply:** đừng đưa "Meta điền theo mốc" về làm mặc định khi chưa có cách cho Meta khớp mốc; Meta AI vẫn nghe video KHÔNG có phụ đề cứng. Chưa kiểm phụ đề hai dòng trên video thật và kiểu chữ không trắng viền tối (rơi xuống `doc_anh`, chậm như cũ).

### Qwen (13/11/2026)

- Thay Grok khi Grok lỗi / hết lượt (`qwen_web.py`, `phu_de_qwen.py`, hồ sơ `data/login/qwen-web`). `GrokHetLuot` nghỉ Grok 30 phút; chuỗi đọc chữ Grok → Qwen → DeepSeek → Meta (`OCR_QWEN=0` tắt).
- Đính file khó: `input[type=file]` có sẵn KHÔNG đính được; phải bấm chuột thật vào `.mode-select-open` → "Upload attachment", bật `Page.setInterceptFileChooserDialog`, chờ `Page.fileChooserOpened` rồi `DOM.setFileInputFiles`. Chỉ gõ câu hỏi SAU khi thẻ file đủ số và hết dấu đang tải (mp3 nhỏ mất 15 đến 48 giây). Chữ trong `textarea` không nằm trong `innerText` nên mã `ref-` chỉ hiện sau khi gửi.
- **Upload failed (#55, #58):** Qwen tải TRỌN file lần đầu được, lần tải thứ hai trở đi hỏng ("Upload failed...") kể cả ở cuộc mới, trong khi chat chữ vẫn chạy. Nghi Qwen giới hạn số lần tải file, CHƯA kiểm. Đã làm: `QwenTaiLenHong` + nghỉ GỬI FILE 20 phút (`QWEN_NGHI_TAI_LEN`; dịch chữ không bị ảnh hưởng; hạ nếu bỏ qua oan); `_GhiMang` ghi yêu cầu mạng lúc tải lên vào `chan_doan` (không giữ chuỗi truy vấn vì link ký chứa khoá tạm; chưa chạy với chat.qwen.ai thật). Đọc Chẩn đoán lần sau: PUT tới `*.aliyuncs.com` bị huỷ/treo = mạng; API `chat.qwen.ai` mã ≥ 400 hoặc `success: false` = giới hạn (khi đó bỏ nghe bù bằng Qwen sau lần tải đầu, nghỉ lâu hơn).
- Quá tải ("high demand", #83) → `QwenBan` sau 3 giây đứng yên, không ghi bảng lỗi; chưa viết chữ nào thì chờ tới 150 giây (#97). Chưa đo: dung lượng/thời lượng tối đa, số ảnh tối đa mỗi tin (`QWEN_OCR_ANH`=10), câu báo hết lượt của Free (`_GIOI_HAN_RE` là đoán). #120: Qwen dừng giữa câu trả lời gắn nhãn (nguyên nhân chưa biết).

### Grok: trang cắt bớt câu trả lời (#82, 24/11/2026)

grok.com chỉ vẽ 40 dòng rồi "80 more rows not shown." (phần còn lại không có trong DOM). `_tra_loi_qua_api` đọc chữ gốc qua API của trang (`.../response-node` + `load-responses`) ở cả 4 vòng đọc khi trang có dấu cắt bớt và chữ đứng yên 1,5 giây; API đổi thì trả `None` và quay về đọc chữ trang. Có thể là lý do "Grok chép tới 2:59" (chưa kiểm). `grok_web.loi_khong_nhan` trích phần SAU lời nhờ và nói rõ "dừng giữa câu trả lời: mới có X/Y dòng".

### Câu lặp liền nhau (25/11/2026)

Người dùng chốt: ngoại trừ biểu cảm kiểu "ha ha ha", câu bình thường không được lặp liền nhau. Nguồn chính là LỜI GỐC (`moc_phu_de` cắt cùng một câu thành 2 đến 3 dòng) và câu trùng còn làm AI dịch LỆCH DÒNG.

- `cau_lap.py`: `gop_cau_lap` trong `gather_cues` (dòng giống dòng trước cách ≤ `GOP_KHE` 2 giây thì gộp, ≤ `BO_KHE` 10 giây thì bỏ, cảm thán không gộp); `dich._dich_danh_so` nghi lệch khi hai dòng liền nhau cùng bản dịch mà nguồn khác (`nghi_lech_dong`), hỏi lại riêng.
- Video đã có thành phẩm KHÔNG tự sửa: "Làm lại từ bước Dịch". Chưa sửa gốc ở `moc_phu_de.cat_moc`. Kiểm lệch chỉ bắt chỗ lệch có lặp.

## Dịch

### Chuỗi AI dịch

- Chuỗi hiện tại: **Claude CLI → ChatGPT → DeepSeek → Meta AI → Grok → Qwen → API key** (Google đã gỡ). Meta/Grok/Qwen có `hoi_chu` và công tắc `dich` riêng (mặc định bật), dùng dòng thuần `số | bản dịch` (không JSON vì Meta dựng JSON thành khung cây; lời dặn cho ba AI này không được có dòng bắt đầu bằng số). Mình tự chọn: API key đứng cuối; ba AI mới thử lại 1 lần; lô to (> 60 dòng) không gửi sang AI dự phòng mà chia đôi; rà lại / rút gọn / viết tên chỉ ChatGPT → DeepSeek (và Claude); dịch nháp sớm (`dich_som`) chỉ bắt đầu khi ChatGPT/DeepSeek đứng đầu. Grok bị Cloudflare vẫn được coi là sẵn sàng nên mỗi lô thử Grok rồi mới sang Qwen (cân nhắc tạm bỏ khi gặp Cloudflare).
- Trang Kết quả hiện AI đã dịch (`by` theo AI THẬT, `theo_ai`); đường dịch từng lô ngắn vẫn ghi theo `report.engine`.

### Claude qua Claude Code CLI (26/11/2026)

- Người dùng đang dùng gói Claude Max và muốn tận dụng hạn mức tuần (không phải API): `claude -p` của Claude Code, đứng ĐẦU chuỗi. Quyết định đã đổi: từng bị bỏ 16/10/2026, nay được thêm lại; đừng gỡ nữa nếu chưa hỏi. Claude CLI lỗi thì báo lỗi và dùng các trình dịch web khác.
- Không điều khiển Claude Desktop / claude.ai (không có cổng, và tự động hoá giao diện trái điều khoản); không dùng `--bare` (chỉ nhận API key). **Model mặc định Opus** (văn tốt nhất); `PUT /api/translate/claude {"model": "sonnet"}` nếu cần nhanh/tiết kiệm. **Không dùng Fable** (người dùng dặn; chậm gấp đôi, từng dịch sai, cửa sổ hạn mức riêng hết rất nhanh): `MODEL_HOP_LE` không có `fable`, đừng thêm lại khi chưa hỏi. Gói tắt mua thêm; nếu `isUsingOverage` true thì tự nghỉ. Bẫy: chạy CLI từ phiên Claude Code phải bỏ `CLAUDECODE` / `CLAUDE_CODE_ENTRYPOINT`; dùng `--setting-sources ""` + thư mục tạm trống.
- Nhận ảnh qua `--input-format stream-json` (`hoi(..., anh=(bytes, mime))`), dùng cho `kiem_anh_bia` (công tắc riêng, mặc định bật khi Claude bật). Trả lời rỗng thì hỏi lại ngay một lần (trừ `refusal`). Test chạm chuỗi dịch phải vá `claude_code.CONFIG_FILE`.

### Dịch dài theo lô

- `dich.TRANSLATE_BATCH = 500` (người dùng: "gửi nhiều request cùng thể loại quá bị đánh spam"); `TRANSLATE_MAX_ITEMS = 30` GIỮ NGUYÊN (trần của `/api/translate` và ngưỡng đi đường dịch dài). Lô to (> `BATCH_TOI_THIEU` 60) hỏi đúng MỘT lần, lỗi thì chia đôi (500 → 250 → 125 → 60), không đẩy sang AI khác. Đổi cỡ lô làm khoá dịch nháp đổi. Rà lại (`POLISH_CHUNK` 60) và gom thuật ngữ (`GLOSSARY_WINDOW` 250) vẫn nhiều lượt; DeepSeek đi đường dịch dài với `ra_soat=False`.
- **Đánh số dòng (17/11/2026):** mảng chuỗi khớp theo VỊ TRÍ nên ChatGPT gộp/tách dòng làm lệch (lô 500 hỏng ở cả hai AI). Nay gửi `[số, câu]`, đòi `[số, bản dịch]` (`danh_so_dong`, `doc_danh_so`); `done` nhận khi mảng đã đóng và thiếu không quá 10%; dòng sót thì dịch nháp hỏi lại RIÊNG các dòng đó, rà lại giữ bản nháp. Đọc rộng rãi: bỏ dấu phẩy thừa, đọc từng cặp `[số, chữ]` khi mảng hỏng, nhận dấu đóng khối mã thay cho `]` còn thiếu. Nếu AI đánh số LẠI mà vẫn đủ thì không phát hiện được (cân nhắc bắt chép vài chữ đầu của dòng nguồn). Gặp "sai định dạng" lại thì đọc "JSON hỏng ở ký tự ..." và "đọc theo số dòng: X/Y" trước khi sửa.
- Lời nhờ ghi công thuyết minh: xem `backend/giong_noi/AGENTS.md` mục "Ghi công người vietsub".

## DeepSeek hết lượt (21/11/2026)

DeepSeek báo "Usage limit reached ... reset on ..." bị coi là lỗi cuộc trò chuyện nên mỗi lô mở thêm cuộc mới và bước gắn nhãn cảm xúc ra 0 dòng. Nay `DeepSeekHetLuot` nghỉ tới giờ reset (giữ cuộc, không mở cuộc mới, chuỗi dịch bỏ qua DeepSeek); `cam_xuc` thử DeepSeek → ChatGPT → Meta → Grok → Qwen (mình để DeepSeek đứng đầu vì người dùng chỉ nói "thay thế" khi hết lượt); `_retrying` không thử lại lỗi `het_luot`. Giờ reset đọc theo giờ máy (có thể lệch ~1 giờ). Chưa có nút "Thử lại DeepSeek ngay" (`chat_web.bo_het_luot` có sẵn). `quota_after` dựa vào thông báo nằm SAU tin vừa gửi (chưa kiểm thật). Việc AI mới có AI dự phòng thì xét `getattr(e, "het_luot", False)`; Meta/Grok/Qwen đọc cả tin vừa gửi nên lời nhờ không được chứa chuỗi đọc được thành câu trả lời (ví dụ mẫu, chữ DONE).

`cam_xuc` (gắn nhãn cảm xúc): `_hoi_lo` giữ phần AI đã trả (từ 10 dòng) và hỏi lại CÙNG AI các dòng còn thiếu, tối đa 2 lần. DeepSeek dùng lại một cuộc cho mọi việc nên `_DAU` có câu "việc RIÊNG, bỏ qua định dạng của các tin trước".

## Gemini / tạo ảnh bìa

- Gemini từ chối ("can't generate unsafe images", "hard time fulfilling your request") → `GeminiTuChoi`; lỗi máy chủ ("encountered an error", "encountering an error") → `GeminiLoiMayChu`. Cả hai: không thử lại, không nhớ pending, không ghi bảng lỗi; `lam_moi_thumbnail` chuyển sang Meta. Câu Gemini mới thì thêm vào đúng mẫu (`TU_CHOI_MAU`, `LOI_MAY_CHU_MAU`), giữ hẹp. Chưa biết Gemini có khi nào nói "can't generate" rồi vẫn ra ảnh (nếu gặp thì tăng `TU_CHOI_SAU` = 8 giây).
- Bẫy đã sửa: `_generate_locked` đọc `conv` trước khi gán nên che lý do thật (#71).

## Kiểm đăng nhập AI web trước giờ chạy đêm (27/11/2026)

`kiem_phien_ai.py` + việc lịch `kiem_phien_ai` (20:30 hằng ngày): gọi `check()` của từng AI ĐANG DÙNG (không gửi gì); AI đang bận hoặc nghỉ hết lượt thì bỏ, không ghi đè kết quả cũ; không qua thì thành một dòng LỖI ở Cần chú ý (`ai-phien:<mã>`) tới khi đăng nhập mới / lần dùng thành công / lần kiểm sau qua / quá 26 giờ. Kết quả lần chạy dùng khoá `ai_dat` / `ai_loi` / `ai_bo_qua` (KHÔNG dùng `ok`/`failed`/`luu`/`xep`/`don`). **Claude web (tab Nội dung) bỏ khỏi lượt kiểm theo yêu cầu 29/11/2026: đừng thêm lại.** Không kiểm Claude Code CLI (tốn hạn mức). Lỗi Cloudflare của ChatGPT/Grok từ lượt kiểm này là lỗi lần chạy thật cũng sẽ gặp (người dùng bấm Đăng nhập lại và tick xác minh).