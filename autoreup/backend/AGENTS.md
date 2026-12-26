# backend/

Backend FastAPI. Ngữ cảnh chung xem [../AGENTS.md](../AGENTS.md). Chạy local bằng `uvicorn backend.dev:app` (`dev.py` = `main.app` + chuyển trang chủ / link `*.html` cũ sang giao diện `autoreup-web`); không còn deploy Vercel/serverless.

**Mỗi module một `AGENTS.md` (09/12/2026, người dùng: "backend mỗi module là 1 file AGENTS.md"):** file này chỉ giữ cấu trúc và quy ước chung cho mọi module. Thành phần, các hàm, bẫy và cách sửa của từng module (10 domain, `database/`, `shared/`) nằm ở `backend/<module>/AGENTS.md` (bảng dưới); mỗi thư mục đó kèm `CLAUDE.md` chỉ chứa `@AGENTS.md`. Đọc file của module trước khi sửa trong module đó. Ghi mục mới vào file của module chứa hàm chính; mục chạm nhiều module thì vẫn đặt ở một chỗ (module chứa hàm chính) và nêu tên hàm để tìm được bằng grep, đừng chép sang nhiều file.

## Cấu trúc

```
backend/
├── main.py          # tạo app, include các router của mọi domain
├── dev.py           # bản chạy local: main.app + chuyển sang giao diện autoreup-web
├── <domain>/        # kiến trúc theo DOMAIN: mỗi domain nghiệp vụ tự có routes và services của nó (bảng bên dưới)
│   ├── __init__.py  #   rỗng (riêng `tang` chứa mã của chính domain: MO_TA, thong_ke, dang_ky_tat_ca)
│   ├── routes/      #   chỉ chứa route: nhận yêu cầu, kiểm tra, gọi service, trả JSON/HTTPException
│   ├── models/      #   mô hình pydantic của domain (yêu cầu gửi lên API, tuỳ chọn): mỗi file `<tên>.py` chứa các lớp (class) của một mảng
│   └── services/    #   logic nghiệp vụ của domain, không phụ thuộc route
├── database/        # CƠ SỞ DỮ LIỆU gom về một chỗ (không có route): database.py (mở kết nối SQLite, chỉ nơi này được sqlite3.connect), csdl_chinh (autoreup.db),
│                    #   csdl_noi_dung (noi_dung.db), csdl_lich_tang (lich_tang.db, dùng SQLModel: thí điểm; mô hình bảng ở models/, kiểu cột ở kieu_cot.py), luu_tru (JSON + định tuyến vào SQLite), dong_bo_firebase (di sản)
└── shared/          # domain DÙNG CHUNG (không có route): chia thư mục theo loại thứ được nhiều domain dùng
    ├── constants/   #   hằng số cấp HỆ THỐNG (cau_hinh.py): THU_MUC_GOC, THU_MUC_DU_LIEU (env DATA_DIR, mặc định data/), CHUOI_DAI_DIEN_BILIBILI, FFMPEG, FFPROBE, CO_BIEN_TAP (env EDITOR), THU_MUC_BIEN_TAP (env EDIT_DIR), hàm so_nguyen_moi_truong (đọc số từ biến môi trường)
    ├── tac_vu/      #   hạ tầng tác vụ nền: co_so_tac_vu (sổ job, nguồn xử lý, ffmpeg; domain đăng ký bộ giải nguồn vào đây)
    └── trinh_duyet/ #   trình duyệt thật qua DevTools: dieu_khien_trinh_duyet (tìm Edge/Chrome, máy khách DevTools), trinh_duyet_chung (một trình duyệt dùng chung)
```

Mười domain nghiệp vụ cộng `shared` (14/11/2026 đổi từ `routes/<nhóm>/` + `services/<nhóm>/` tách riêng sang `<domain>/routes/` + `<domain>/services/`; tên domain giữ nguyên tên nhóm cũ):

| Module | Gồm | Tài liệu |
|---|---|---|
| `he_thong` | Việc hệ thống: engine việc lịch của 3 tầng, sao lưu cấu hình, nhật ký lỗi, "Cần chú ý", số liệu trang Tổng quan, kiểm tra tính năng, thông báo Windows, bản tin buổi sáng. | [he_thong/AGENTS.md](he_thong/AGENTS.md) |
| `tai_ve` | Tải về: nhận diện nền tảng, cookie và đăng nhập nền tảng, phân tích video bằng yt-dlp, tải qua server, khám phá video, snapwc, bài đăng cộng đồng YouTube. | [tai_ve/AGENTS.md](tai_ve/AGENTS.md) |
| `kho_video` | Kho video: chỉ mục Kho, lưu vào Kho, thành phẩm, kênh đã lưu và crawl kênh, link đã lưu, series nhiều phần, bản xem H.264. | [kho_video/AGENTS.md](kho_video/AGENTS.md) |
| `giong_noi` | Giọng nói: lồng tiếng (đọc, trộn âm, dựng thành phẩm), giọng VieNeu, nhận dạng giọng nói, nhận diện giới tính, giọng biểu cảm. | [giong_noi/AGENTS.md](giong_noi/AGENTS.md) |
| `phu_de` | Phụ đề: lấy lời gốc (YouTube, Meta AI, Grok, Qwen, mốc phụ đề in trên hình), dò và đọc phụ đề cứng, che và đốt phụ đề. | [phu_de/AGENTS.md](phu_de/AGENTS.md) |
| `ai` | AI: dịch (API key và AI web chat), các module AI web chat, Claude Code CLI, ảnh bìa tiếng Việt, theo dõi lỗi AI web. | [ai/AGENTS.md](ai/AGENTS.md) |
| `dung_video` | Dựng video: chỉnh sửa bằng ffmpeg, chỉnh sửa tự động (che chữ / góc / vùng, logo, watermark, crop), ảnh bìa mới và ghép nhân vật, chia / nối / cắt, chia video dài. | [dung_video/AGENTS.md](dung_video/AGENTS.md) |
| `tu_dong_hoa` | Tự động hoá: quy trình theo lịch, lịch, đăng bằng trình duyệt, gửi Studio, reup bài đăng, kiểm bài đã đăng, lượt xem, bình luận Facebook, sức khoẻ bài. | [tu_dong_hoa/AGENTS.md](tu_dong_hoa/AGENTS.md) |
| `noi_dung` | Tab Nội dung: Page, kế hoạch, bài, mẫu prompt, sản xuất chữ và ảnh, đăng bài lên Page Facebook (SQLite `noi_dung.db`). | [noi_dung/AGENTS.md](noi_dung/AGENTS.md) |
| `tang` | Ba tầng Lưu trữ / Xử lý video / Studio: đăng ký việc lịch, điều phối theo quy trình, kiểm sẵn sàng, giới hạn kho. | [tang/AGENTS.md](tang/AGENTS.md) |
| `database` | Cơ sở dữ liệu: ba file SQLite (`autoreup.db`, `noi_dung.db`, `lich_tang.db`) và lớp tài liệu JSON; chỉ nơi này được `sqlite3.connect`. | [database/AGENTS.md](database/AGENTS.md) |
| `shared` | Thứ dùng chung, không có route: `constants/`, `tac_vu/`, `trinh_duyet/`. | [shared/AGENTS.md](shared/AGENTS.md) |

### `shared`: thứ được nhiều domain dùng chung (14/11/2026)

Mỗi thư mục của `shared/` chứa gì và khi nào mới lập thư mục mới: [shared/AGENTS.md](shared/AGENTS.md). Quy ước áp dụng cho mọi domain:

**Hằng số có hai cấp (14/11/2026):** hằng số chỉ MỘT service dùng (giới hạn, thời hạn, cỡ lô, công tắc của riêng nó) để trong chính module của service đó; hằng số cấp HỆ THỐNG (môi trường, đường dẫn, công cụ ngoài mà nhiều domain cùng dùng) nằm ở `shared/constants/cau_hinh.py`. Đo bằng script quét: trong 1.120 hằng số IN HOA cấp module chỉ khoảng 50 cái có domain khác dùng, và chỉ bảy cái được từ ba domain trở lên dùng, đều là loại môi trường/đường dẫn/công cụ: `THU_MUC_DU_LIEU` (7 domain), `FFMPEG` (6), `CHUOI_DAI_DIEN_BILIBILI` (5), `THU_MUC_BIEN_TAP` (5), `THU_MUC_GOC` (4), `CO_BIEN_TAP` (4), `FFPROBE` (2, đi cùng `FFMPEG`). Bốn cái cuối nhóm ffmpeg trước nằm trong `co_so_tac_vu`, nay đã chuyển sang `cau_hinh.py`. Hằng số một domain tự sở hữu dù domain khác có đọc (như `kho.LIBRARY_DIR`, `nhan_dang_giong.WHISPER_BIN`, `long_tieng.DUB_LANGS`) vẫn ở service của nó: hai domain dùng chưa đủ thành cấp hệ thống. **Khi chuyển hằng số:** module nào dùng thì nhập THEO TÊN (`from backend.shared.constants.cau_hinh import FFMPEG`) để test patch `module.FFMPEG` vẫn có tác dụng đúng như trước; `co_so_tac_vu` vẫn nhập lại bốn tên này nên `co_so_tac_vu.FFMPEG` còn dùng được (một nơi truy cập kiểu đó: `kiem_tra_tinh_nang`). **Đợt hai (14/11/2026):** chuyển nốt các hằng số chỉ MỘT domain dùng về service của nó: `NEN_TANG` về `tai_ve/services/nen_tang.py`, `GIOI_HAN_CHIEU_CAO_TOI_DA` và `FPS_TOI_DA` về `tai_ve/services/phan_tich_video.py`, năm hằng số `KHO_*` (`KHO_FPS_TOI_DA`, `KHO_SO_KET_NOI`, `KHO_UU_TIEN_1080`, `KHO_CHO_TRUC_TIEP`, `KHO_BILIBILI_MAY_CHU`) về `kho_video/services/luu_vao_kho.py`; hàm đọc số từ môi trường được hai domain dùng nên ở lại `cau_hinh` với tên công khai `so_nguyen_moi_truong`. Test canh `cau_hinh` không nhận lại chúng: `tests/shared/test_cau_hinh.py`.

Lõi nghiệp vụ của một domain thì Ở LẠI domain đó dù nhiều nơi gọi (ví dụ `kho_video.services.kho` được 8 domain dùng, `ai.services.chat_web` 5): `shared` chỉ chứa hạ tầng, không chứa logic nghiệp vụ.

**Chiều phụ thuộc (14/11/2026, đã trả nợ kỹ thuật):** `shared/` và `database/` KHÔNG import domain nghiệp vụ; test `tests/shared/test_shared_khong_import_domain.py` canh quy ước này (quét cả import nằm trong hàm). Trước đó còn sáu chỗ ngược: `tac_vu/co_so_tac_vu.py` import `kho_video.services.kho`, `phu_de.services.dot_phu_de`, `tai_ve.services.ma_tai` và `dung_video.models.chinh_sua`, `trinh_duyet/trinh_duyet_chung.py` import `tai_ve.services.trinh_duyet_bilibili`. Cách sửa: (1) thứ chỉ domain biết thì domain ĐĂNG KÝ vào hạ tầng khi module của nó được nạp, hạ tầng không import domain: cuối `kho.py` đăng ký bộ giải nguồn `library` (`giai_nguon_kho`) và hàm trả tập tác vụ cần giữ (`ma_tac_vu_dang_giu`), cuối `ma_tai.py` đăng ký bộ giải nguồn `token` (`giai_nguon_ma_tai`) và `header_cho_url`, qua `co_so_tac_vu.dang_ky_bo_giai_nguon`/`dang_ky_nguon_giu_tac_vu`/`dang_ky_header_cho_url`. Hệ quả: loại nguồn mà module domain chưa được nạp thì `_giai_nguon` báo 500 "Chưa có bộ giải nguồn" (app thật nạp đủ qua `main.py`; test dùng `_giai_nguon` kiểu library/token phải import `kho`/`ma_tai`); `co_so_tac_vu.header_cho_url` là hàm ủy quyền nên test patch tên đó như cũ. (2) `EditSource` chỉ còn làm kiểu: `co_so_tac_vu.NguonXuLy` (Protocol). (3) `_co_the_dot_phu_de()` chuyển sang `dung_video/services/bien_tap.py`. (4) Phần dùng chung của `trinh_duyet_bilibili` (`tim_trinh_duyet`, `_KhachDevTools`, `_doc_cong_dieu_khien`) chuyển nguyên tên sang `shared/trinh_duyet/dieu_khien_trinh_duyet.py`; mọi AI web, đăng nhập, snapwc, đăng bài gọi thẳng module đó (test patch `X.dieu_khien_trinh_duyet`), `trinh_duyet_bilibili` chỉ còn đường dự phòng Bilibili. `lich_tang` (chỉ `tang` và `main.py` dùng) và `uoc_tinh` (2 domain) ở lại `he_thong`.

### `database/`: cơ sở dữ liệu về một chỗ (14/11/2026)

Chỉ `database/` được gọi `sqlite3.connect`; service chỉ import `ket_noi` của DB mình cần rồi gọi (câu SQL riêng của domain vẫn ở domain), mỗi `ket_noi()` là một kết nối ngắn. Ba DB, lớp JSON và thí điểm SQLModel: [database/AGENTS.md](database/AGENTS.md).

### `models/`: mô hình pydantic theo domain (14/11/2026)

Mỗi domain có `models/` với các file `<tên>.py`, mỗi file chứa các lớp `class X(BaseModel)` của một mảng (94 lớp, trước đây cùng nằm trong `shared/mo_hinh.py` ~900 dòng, nay chia theo domain sở hữu khái niệm). Import: `from backend.dung_video.models.chinh_sua import EditJob`. Lớp được nhiều domain dùng ở lại domain sở hữu khái niệm và domain khác import từ đó: cụm chỉnh sửa video (`EditSource`, `SubStyle`, `EditRegion`, `EditJob`, `AutoEdit`...) ở `dung_video/models/` (`chinh_sua.py`, `tu_dong_chinh_sua.py`); `DubJob`, `TenVietsub` ở `giong_noi/models/long_tieng.py`; `WorkflowOptions` ở `tu_dong_hoa/models/quy_trinh.py`. Đồ thị phụ thuộc giữa các file models là một DAG (`dung_video` → `giong_noi` → `tu_dong_hoa` → `kho_video`), nên không có vòng lặp import; giữ nguyên chiều đó khi thêm lớp. Các domain khác dùng `models/yeu_cau.py` cho mô hình yêu cầu của route. Đo sau khi chia: toàn bộ OpenAPI (246 đường dẫn, 96 schema) giống hệt từng byte. `models/` của domain chỉ có mô hình pydantic (yêu cầu/tuỳ chọn). Mô hình BẢNG cơ sở dữ liệu duy nhất là SQLModel của `lich_tang.db` ở `database/models/lich_tang.py` (thí điểm, xem mục `database/`); lược đồ của hai DB còn lại vẫn viết tay trong `database/`.

Import theo đường đầy đủ: `from backend.kho_video.services import kho`. Thêm file mới thì đặt vào đúng domain (`<domain>/services/` hoặc `<domain>/routes/`); domain mới cần `__init__.py` rỗng ở ba nơi (`<domain>/`, `routes/`, `services/`). Domain `noi_dung` là domain duy nhất dùng SQLite thay cho JSON (nhiều bản ghi, cần lọc/tìm/lịch sử phiên bản); xem AGENTS.md mục "Nội dung".

Quy ước: route mỏng, logic nằm ở `<domain>/services/`; services không import từ `routes/` (của domain nào cũng vậy); `models/` không import service (tránh vòng lặp). Một domain gọi sang domain khác qua `services/` của domain đó (`from backend.kho_video.services import kho`), không import `routes/` của domain khác. Thêm endpoint mới: thêm hàm vào `<domain>/services/`, mô hình vào `<domain>/models/<tên>.py` nếu cần, route vào `<domain>/routes/<tên>.py` rồi `include_router` trong `main.py`. Đường dẫn file dựa vào `cau_hinh.THU_MUC_GOC`, không dùng `__file__` trực tiếp. Kiểm tra nhanh sau khi sửa: `python -m compileall -q backend` (hoặc `pyflakes` nếu đã cài) và so sánh `app.openapi()["paths"]`.

## Khi sửa

- Thêm trường vào response thì cập nhật `render()` ở frontend và mục "Hợp đồng API" trong AGENTS.md gốc và `docs/api.md`.
- Thông báo lỗi và comment bằng tiếng Việt.
- Dependency mới: gói cần cho phần API thêm vào `../requirements.txt`, gói chỉ dùng khi chạy local (giọng đọc, xử lý ảnh/số) thêm vào `../requirements-local.txt`; không ghim yt-dlp.

## Kiểm tra nhanh

```bash
source ../.venv/bin/activate
cd .. && python - <<'EOF'
from backend.tai_ve.services.nen_tang import nhan_dien_nen_tang
print(nhan_dien_nen_tang("https://vm.tiktok.com/x"), nhan_dien_nen_tang("https://evil.com/youtube.com"))
EOF
```

Gọi `/api/analyze` với link thật cần mạng và có thể bị YouTube chặn.
