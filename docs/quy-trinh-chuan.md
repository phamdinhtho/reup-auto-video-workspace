# Quy trình chuẩn

Một danh sách công đoạn duy nhất mà mọi nơi trong AutoReup dùng chung để biết "video đi qua những bước nào, bước nào
phụ thuộc bước nào, bước nào phải làm lại khi đổi cấu hình". Mã nguồn: `backend/dung_video/services/quy_trinh_chuan.py`
(`STAGES`). Trạng thái từng công đoạn của một video lưu ở chỉ mục Kho (`item["stages"]`).

## Các công đoạn

```mermaid
flowchart LR
    D["download<br/>Tải về Kho"] --> T["transcript<br/>Lời gốc"]
    T --> G["gender<br/>Giọng nam/nữ (tuỳ chọn)"]
    T --> TR["translate<br/>Dịch"]
    G --> V
    TR --> V["voice<br/>Lồng tiếng + mix"]
    V --> R["render<br/>Dựng video"]
    R --> E["edit<br/>Chỉnh sửa tự động"]
    R --> Q["qc<br/>Kiểm tra"]
    E --> Q
    T --> M["meta<br/>Viết lại tên và mô tả"]
    Q --> PR["product<br/>Lưu thành phẩm"]
    E --> PR
    M --> PR
    M --> N["newcover<br/>Ảnh bìa mới bằng AI"]
    D --> C["cover<br/>Ảnh bìa Việt"]
    D --> E
    Q --> P["publish<br/>Gửi Studio"]
    E --> P
    C --> P
```

**Ảnh bìa không còn là công đoạn của quy trình (11/12/2026, người dùng: "chuyển luôn phần ảnh bìa sang studio"):** `newcover` và `cover` luôn TẮT (giữ dòng để đọc bản ghi cũ, làm lại từ hai công đoạn này trả 409); kiểu ảnh bìa (`ai`, `nhan_vat`, `goc`, `co_san`) chọn ở việc «Đăng thành phẩm» của tầng Studio và ảnh AI do việc «Chuẩn bị ảnh bìa» tạo trước giờ đăng (`tu_dong_hoa/services/anh_bia_dang.py`, xem `backend/tu_dong_hoa/AGENTS.md`). Sơ đồ và hai dòng `newcover` / `cover` bên dưới là hành vi trước ngày đó.

**Bước độc lập (15/11 và 16/11/2026):** `meta` (viết lại tên, mô tả, hashtag) áp dụng cả chế độ dịch và chỉ cần lời gốc (chế độ giữ video gốc không có lời gốc nên nối về Tải về).
`newcover` chỉ cần video gốc và TÊN in lên ảnh (`meta`), không cần video
đã dựng, nên làm lại Dựng video / Chỉnh sửa / Lưu thành phẩm / Dịch không tạo lại ảnh; ảnh được tạo SỚM (song song lúc dịch / lồng tiếng / dựng), lưu ở video gốc (`<tiêu đề>.voice/anh-bia-moi.jpg`, khoá = tên in
lên ảnh + kiểu ảnh bìa) và được CHÉP sang mỗi thành phẩm mới. `Stage.needs_cu` giữ phụ thuộc của các ĐỒ THỊ CŨ (mỗi phần tử một đồ thị, `signatures(..., cu=v)`)
để bản ghi ghi theo đồ thị cũ vẫn là `done`, không thành "cần làm lại" hàng loạt. Đổi phụ thuộc (kể cả đổi `when` làm đổi phụ thuộc thật của bước khác) của một
công đoạn đã có bản ghi thì làm y như vậy. Trang Kết quả video hiện `meta`, `newcover`, `cover` ở cột "Các bước độc lập" (`san_sang.DOC_LAP`).

| Mã | Làm gì | Tuỳ chọn làm đổi kết quả | Kết quả được giữ lại để dùng lại |
|---|---|---|---|
| `download` | Video nằm trong Kho | (theo file: mã và dung lượng) | file trong Kho |
| `transcript` | Phụ đề YouTube hoặc nhận dạng giọng nói | `src_lang` | `<tiêu đề>.cues.json` |
| `gender` | Nghe cao độ giọng người nói trong video gốc để chọn giọng đọc nam hay nữ, và (bật `multi_voice`) giới tính từng dòng để mỗi người nói một giọng; không chắc thì dùng `gender` của form | `auto_gender`, `multi_voice` | kết quả `gender_detect` trong chỉ mục Kho (khoá theo lời gốc) |
| `translate` | Dịch lời gốc sang từng ngôn ngữ (đã bỏ lời của thẻ kênh cuối video Bilibili khi `cut_outro`) | `langs`, `genre`, `style_note`, `cut_outro` | `<tiêu đề>.tr.json` |
| `voice` | Đọc giọng, ghép theo mốc, trộn tiếng gốc/nhạc, chuẩn hoá âm lượng | `langs`, `gender`, `auto_gender`, `multi_voice`, `voices`, `voices_by`, `rate`, `orig_volume`, `duck`, `vi_keep`, `vi_default` | `<tiêu đề>.voice/<ngôn ngữ>.mp3` và `.m4a`; giọng đọc từng dòng `lines/` và nhãn cảm xúc `ck/cam_xuc.json` (lưu theo nội dung, GIỮ khi làm lại từ Dịch / Nhận dạng giọng, chỉ bỏ khi làm lại chính Lồng tiếng hay Lời gốc) |
| `render` | Che phụ đề cứng, in phụ đề mới, gắn các luồng tiếng | `burn_subs`, `sub_style`, `hard_subs`, `hard_sub_lang`, `cover` | (chưa có) |
| `edit` | Khung hình 9:16, cắt, logo, watermark, che vùng | `auto_edit` | (chưa có) |
| `qc` | Kiểm tra thành phẩm | (không có) | số đo trong kết quả tác vụ |
| `meta` | Viết lại tên, mô tả và hashtag (chế độ dịch: luôn; giữ video gốc: khi bật `rewrite_meta`). Hashtag chỉ gắn vào thành phẩm khi `hashtags` bật (mặc định); `ten_phim` bật thì tên có dạng "<Tên Phim> \| <tình tiết ngắn>". `hashtags` và `ten_phim` cố ý KHÔNG vào chữ ký | `rewrite_meta`, `genre`, `style_note` | `meta_vi` trong chỉ mục Kho |
| `product` | Lưu thành phẩm vào Kho | `save_product` | mục thành phẩm |
| `newcover` | (TẮT từ 11/12/2026, ảnh bìa ở tầng Studio) Ảnh bìa mới bằng AI (bước độc lập, xem trên) | `new_cover`, `cover_style` | `<tiêu đề>.voice/anh-bia-moi.jpg` của video gốc, chép sang thành phẩm |
| `cover` | (TẮT từ 11/12/2026, ảnh bìa ở tầng Studio) Ảnh bìa tiếng Việt | `thumb_vi` | ảnh cạnh ảnh bìa gốc |
| `shorts` | Cắt bản Shorts (28/11/2026): một đoạn dọc 9:16 (đoạn ồn nhất) từ thành phẩm dài, lưu thành THÀNH PHẨM PHỤ (`product.kind = "shorts"`, `product.cha`); bước cuối độc lập nên bật sau vẫn bù tại chỗ; cổng Studio không xét bước này (`san_sang.BO_QUA`) | `shorts`, `shorts_giay` | mục thành phẩm Shorts (`dung_video/services/cat_shorts.py`) |
| `fbngan` | Cắt bản rút gọn cho Facebook (28/11/2026): `fb_ngan_phut` phút đầu, kết thúc ở chỗ lặng gần mốc, chép luồng; thành phẩm phụ `product.kind = "fb_ngan"` (video dài khi đó chỉ lên YouTube, bài Facebook được bình luận link YouTube, `binh_luan_fb`); cùng quy tắc với `shorts` | `fb_ngan`, `fb_ngan_phut` | mục thành phẩm phụ (`cat_shorts.cat_dau`) |
| `publish` | Gửi sang Studio | `dang` (khoá `studio` còn trong danh sách để giữ chữ ký cũ; tuỳ chọn `studio` đã gỡ khỏi quy trình 04/11/2026) | dấu `publish` của mục thành phẩm |

Công đoạn **không áp dụng** với cấu hình hiện tại (ví dụ không bật chỉnh sửa tự động, hay chế độ giữ video gốc) có
trạng thái `off` và được bỏ qua: công đoạn phía sau nối thẳng sang công đoạn đứng trước nó.

**Công đoạn làm bằng tay**: nút "Gửi sang Studio" ở Kho (`POST /api/library/{id}/studio`, `send_item(..., thu_cong=True)`) ghi
vào video GỐC của thành phẩm bản ghi `publish` kèm `manual: true` và nhãn "Đã gửi Studio (thủ công)"
(`quy_trinh_chuan.record_manual`). Chỉnh sửa tay ở tab Chỉnh sửa (xuất từ một mục Kho, `bien_tap._mark_library_edit`) ghi cùng kiểu vào
công đoạn `edit` với nhãn "Đã chỉnh sửa (thủ công)"; trình chỉnh sửa NHÚNG ở tab Quy trình (nguồn là video lồng tiếng đã tải lên) gửi kèm `EditJob.mark_item` = mã mục Kho của quy trình đó (`ed.markItem`), server chỉ dùng nó để ghi cùng dấu này, không lưu thông số; nút "Bỏ thông số cũ" (`DELETE /api/library/{id}/edit`) bỏ dòng này (`clear_manual`,
chỉ bỏ dấu tay, không đụng bản ghi do quy trình ghi). Dòng này luôn `done` (xanh), kể cả khi quy trình không bật Studio hay video cũ chưa có bản ghi các
bước trước, không so chữ ký, và giao diện không có nút "Chạy lại từ bước này" cho nó. Quy trình tự gửi thì ghi như mọi công đoạn khác
(không `manual`) và ghi đè dấu tay.

## Chữ ký và "cần làm lại"

Mỗi công đoạn có một **chữ ký** = băm của (các tuỳ chọn làm đổi kết quả của nó + chữ ký các công đoạn nó cần). Khi một
công đoạn chạy xong, chữ ký được ghi cùng trạng thái. Đổi một tuỳ chọn thì chữ ký của công đoạn đó và mọi công đoạn
phía sau đổi theo, nên "cần làm lại" chỉ là so chữ ký đã ghi với chữ ký hiện tính, không có danh sách thủ công nào để
quên cập nhật.

| Trạng thái | Nghĩa |
|---|---|
| `done` | Đã xong và còn đúng với cấu hình hiện tại |
| `stale` | Đã xong nhưng cấu hình (hoặc bước trước) đã đổi, cần làm lại |
| `pending` | Chưa chạy |
| `running` / `failed` | Đang chạy / lỗi (kèm thông báo) |
| `off` | Không áp dụng với cấu hình này |

Ví dụ: đổi giọng nam/nữ → `voice`, `render`, `edit`, `qc`, `publish` thành `stale`; `transcript` và `translate` vẫn
`done` nên lời gốc và bản dịch được dùng lại, không nhận dạng hay dịch lại.

## Xem trên giao diện

Tab **Kho**, bấm một video gốc để mở hộp xem video: mục **Các bước xử lý** liệt kê công đoạn (chỉ những bước áp dụng
với quy trình đã xử lý video đó), trạng thái từng bước, thông báo lỗi nếu có, và nút **Chạy lại từ bước này**
(có hỏi xác nhận; không hiện khi video đang chạy). Thành phẩm và video chưa qua quy trình nào thì không hiện mục này.
Danh sách lấy hết từ backend nên thêm công đoạn mới ở `backend/dung_video/services/quy_trinh_chuan.py` là tự hiện, không sửa giao diện.

Tab **Quy trình** chạy lại ngay, không chờ quy trình theo lịch: bấm một bước ở dải công đoạn phía trên, hoặc icon ↻ ở bước
tương ứng trong danh sách **Tiến trình** (hiện khi không có video nào đang chạy). Giao diện hỏi xác nhận (liệt kê các bước sẽ
bị làm lại, tính theo `needs` nên chạy lại "Dịch" kéo theo Lồng tiếng, Dựng video... còn "Ảnh bìa" chỉ phụ thuộc "Tải về" thì
giữ nguyên), gọi `POST …/stages/{key}/rerun` rồi chạy video đó ngay bằng đúng đường của nút Chạy, với tuỳ chọn đang chọn ở
form; các bước trước được dùng lại (lời gốc, bản dịch, tiếng đã đọc). Chỉ các bước nút Chạy tự làm (`WF_RERUN_KEYS`: lời gốc,
giọng nam/nữ, dịch, lồng tiếng, dựng video, chỉnh sửa, kiểm tra) bấm được; Ảnh bìa làm bằng nút riêng sau khi xong, Gửi Studio ở
trang Kho hoặc quy trình theo lịch, Tải về không có gì để chạy lại.

## Chỉnh sửa tự động và đăng khi chạy tay

Mục "Chỉnh sửa và đăng" ở form tab **Quy trình** (mặc định tắt) gửi thêm `auto_edit` (khung hình, kiểu lấp phần thừa, cắt đầu/cuối) và
`dang` (nơi đăng đã lưu ở trang Lịch) vào `options` của `POST /api/library/{id}/process`; logo, watermark và vùng che chỉ cấu hình ở
quy trình theo lịch. Chỉnh sửa nằm trong tác vụ lồng tiếng. Khi tác vụ xong, `quy_trinh._watch_job` gọi `_after_manual` (chỉ khi có `dang`
và `save_product`): lưu thành phẩm vào Kho (nhóm "Thành phẩm: Chạy tay") rồi xếp hàng đăng bằng đúng hàm của quy
trình theo lịch. Công đoạn `publish` ghi `running` ngay khi bắt đầu (trước khi xếp hàng, vì việc đăng lỗi tức thì sẽ ghi `failed` ngay) rồi
`done`/`failed` khi từng việc đăng xong, nên dải công đoạn và hai bước "Chỉnh sửa tự động", "Đăng lên nền tảng" ở danh sách Tiến trình
(`pages/flow/post.js`) theo dõi được; hai bước này luôn hiện, không bật thì ghi "Không bật". Đăng công khai luôn hỏi xác nhận trước khi
chạy (cả "Chạy lại từ bước này"). Đăng xong **mọi** nơi đã chọn (hoặc mọi nơi đã có link từ trước) thì `_dang_trinh_duyet` gọi
`kho.toggle_completed` cho thành phẩm và video gốc: chuyển sang Hoàn thành. Một nơi lỗi hoặc còn chờ thì giữ nguyên để đăng lại.

## Chạy tay và chạy theo lịch là một đường

Nút chạy tay ở tab **Quy trình** và khung **Lồng tiếng** ở trang **Tải video** không còn tự quyết định gì: chúng chỉ
điều phối và hiện tiến độ (gọi `POST /api/library`, `/api/library/{id}/transcript`,
`/api/library/{id}/process`; giao diện cũ `public/` đã gỡ, nay là Chạy thủ công của autoreup-web), còn việc "lời gốc lấy từ
đâu, video nói tiếng gì, có bỏ tiếng gốc không, dịch ra những ngôn ngữ nào, tên và mô tả dịch ra sao" do **một** hàm ở
server làm (`quy_trinh._build_request`), cũng là hàm quy trình theo lịch dùng. Chạy tay với link thì link được lưu vào
Kho trước rồi xử lý như mọi mục Kho, nên video chạy tay cũng có trạng thái công đoạn, lời gốc/bản dịch/bản tiếng được lưu
và dùng lại như video chạy theo lịch.

```
link ──► POST /api/library ─┐
mục Kho ────────────────────┴─► POST /api/library/{id}/transcript ─► (duyệt phụ đề) ─► POST /api/library/{id}/process
```

## API

| Endpoint | Việc |
|---|---|
| `POST /api/library/{id}/transcript` | Tác vụ lấy lời gốc của một mục Kho: bản đã lưu → phụ đề YouTube → nhận dạng giọng nói (lưu lại); `source: "asr"` luôn nhận dạng giọng nói. Tiến độ, huỷ qua `/api/edit/jobs/{id}`; kết quả `{lang, cues, by}` với `by` là `saved`/`subtitles`/`asr` |
| `POST /api/library/{id}/process` | Chạy ngay một mục Kho với `options` (cùng dạng `WorkflowOptions` của quy trình theo lịch), tuỳ chọn `cues` đã duyệt (kèm `cues_lang`, `cues_by`), `music`, `make_zip`, `mux_video`: nhận diện ngôn ngữ, dịch tên/mô tả, tạo tác vụ lồng tiếng. Trả `{id, info}`; 409 khi video đang trong quy trình |
| `GET /api/library/{id}/stages?workflow=<mã quy trình>` | Danh sách công đoạn kèm trạng thái. Có `workflow` thì tính theo tuỳ chọn của quy trình đó (`done`/`stale`/…) và trả `next`: các công đoạn sẽ chạy; không truyền thì dùng quy trình đã xử lý mục này (tên ở dấu `flow.by`); không tìm ra thì chỉ báo điều đã ghi nhận |
| `POST /api/library/{id}/stages/{key}/rerun` | Bắt công đoạn `key` và mọi công đoạn PHỤ THUỘC nó làm lại: xoá trạng thái và kết quả đã lưu của chúng (lời gốc, bản dịch), đặt mục về "chưa xử lý" để quy trình nhặt lại. Công đoạn không phụ thuộc giữ nguyên. Riêng ảnh bìa (`cover`, `newcover`) của video đã dựng xong còn thành phẩm chưa đăng: giữ dấu quy trình và bù ảnh TẠI CHỖ ở lần chạy tới (`tai_cho: true`, không dựng lại video); mọi thành phẩm đã đăng thì 409. Trả `{ok, dropped, tai_cho}`. 409 khi video đang chạy |

## Thêm một công đoạn

1. Thêm một dòng `Stage(...)` vào `STAGES` ở `backend/dung_video/services/quy_trinh_chuan.py`, đúng thứ tự (đứng sau mọi công đoạn nó cần; sai thứ tự
   hoặc trùng mã thì lỗi ngay lúc import). Khai báo `needs`, `options` (khoá của `WorkflowOptions` làm đổi kết quả) và
   `when` (khi nào áp dụng).
2. Nếu công đoạn có tuỳ chọn mới, thêm trường vào `WorkflowOptions` (`backend/tu_dong_hoa/models/quy_trinh.py`).
3. Nơi chạy công đoạn gọi `quy_trinh._mark(item_id, opts, "success" | "failed", ("mã",))` khi xong. Không cần sửa chỗ
   nào khác để có trạng thái, `stale` và rerun dây chuyền.
4. Nếu công đoạn tạo kết quả có thể dùng lại, lưu cạnh video như `cues.json`/`tr.json` và thêm bước xoá vào
   `quy_trinh_chuan.invalidate` (cùng `kho.delete_item`).

Mã công đoạn đã lưu trong chỉ mục thì **không đổi tên**.

## Còn thiếu

- `render` và `edit` chưa lưu kết quả trung gian: đổi tuỳ chọn dựng hay chỉnh sửa vẫn dựng lại video từ đầu (nhưng
  không nhận dạng, không dịch, không đọc giọng lại). Bản tiếng đã đọc được lưu theo khoá băm của lời dịch + giọng +
  tốc độ + trộn tiếng gốc, nên đổi tuỳ chọn dựng/chỉnh sửa/ảnh bìa không đụng tới nó; mỗi ngôn ngữ chiếm vài MB cạnh
  video (xoá cùng mục Kho, hoặc "chạy lại từ bước Lồng tiếng").
- **Quy trình 2** (`pages/swap.js`: lấy tiếng từ một video đã có bản Việt, ghép vào các clip hình mới) cố ý **không** đi
  qua quy trình chuẩn: nó không nhận dạng, không dịch, không đọc giọng, chỉ tách mp3 và ghép bằng `/api/edit/jobs` và
  `/api/edit/compose`, nên không có quyết định nào để dùng chung. Dẫn nguồn qua Kho sẽ chỉ làm Kho đầy clip tạm.
- `wfResume` còn nhánh phân tích lại link, chỉ để chạy tiếp tác vụ cũ không có mã mục Kho.

## Chạy lại video đã xử lý xong: lấy thành phẩm cũ ra

Nút Chạy tay (`POST /api/library/{id}/process` → `process_now`) kiểm tra trước khi tạo tác vụ mới: `long_tieng.reusable_job(item, req)`
trả tác vụ lồng tiếng đã xong của mục nếu (1) dấu `flow` của mục là xong và trỏ tới tác vụ đó, (2) mọi file kết quả của tác vụ còn
trên đĩa, (3) yêu cầu mới (`DubJob` bỏ nguồn/lời/ngữ cảnh) giống hệt yêu cầu đã lưu ở `job.resume.req` và (4) lời gốc giống hệt
`job.resume.cues`. Khớp thì trả `{id: tác vụ cũ, reused: true}`: không dịch, không đọc, không ghép tiếng, không dựng video, không chỉnh
sửa lại; giao diện báo "dùng lại thành phẩm đã có". Không khớp (đổi tuỳ chọn, sửa lời, thêm/đổi nhạc nền, tắt zip...) thì chạy như
thường, vẫn dùng lại bản dịch, từng dòng đã đọc và bản tiếng đã trộn. "Đặt lại" và "Chạy lại từ bước này" xoá dấu `flow` nên luôn làm lại.

Thành phẩm không còn bị xoá sau 7 ngày nếu nó đang là kết quả hiện tại của một mục Kho (`co_so_tac_vu._tac_vu_dang_la_thanh_pham`);
đặt lại dấu hoặc xoá mục thì file được dọn như tác vụ thường. Tốn dung lượng `data/edit/jobs/` theo số video đã xử lý: dọn bằng
"Đặt lại" ở tab Quy trình hoặc mục "File AutoReup đã tạo" ở tab Kho.

## Lưu kết quả từng bước và xem lại

- **Video đã dựng** (`long_tieng._render_key`) và **bản chỉnh sửa tự động** (`_edit_key`) được lưu cạnh video ở `<tiêu đề>.voice/render/{dub,edit}.mp4`
  (nối cứng với file của tác vụ, `kho.save_render/get_render`). Khoá bước Dựng = video nguồn + nội dung từng bản tiếng + phụ đề in lên hình
  và kiểu chữ + vùng che + điểm cắt; khoá bước Chỉnh sửa = khoá dựng + tuỳ chọn chỉnh sửa + logo mặc định. Đổi tuỳ chọn của bước SAU
  (vd. khung hình của chỉnh sửa tự động) thì chỉ làm lại bước đó; đổi tuỳ chọn dựng thì dựng lại. Đổi cách dựng trong code thì tăng `RENDER_VERSION`.
  "Chạy lại từ bước này" ở dựng/chỉnh sửa xoá bản đã lưu của bước đó (`invalidate`).
- **Xem kết quả đã lưu**: nút "Xem" ở "Các bước xử lý" (trang Kho) gọi `GET /api/library/{id}/stages/{key}/result`
  (`dung_video/services/xem_ket_qua_buoc.py`): lời gốc, bản dịch theo ngôn ngữ, nghe từng bản tiếng (`/api/library/{id}/voice/{lang}`),
  xem video đã dựng / chỉnh sửa (`/api/library/{id}/render/{dub|edit}`), số đo kiểm tra, ảnh bìa, trạng thái Studio. Mỗi bước có một
  hàm trong `VIEWERS`; thêm công đoạn mới thì thêm hàm xem tương ứng (test kiểm tra mọi công đoạn đều có).
  Bản dịch / bản tiếng chỉ được lưu cạnh video khi sạch (mọi dòng dịch bằng AI, mọi dòng đọc được). Không có bản lưu thì bước Dịch đọc
  lại `<ngôn ngữ>.srt` của tác vụ lồng tiếng hiện tại (xếp theo mốc lời gốc; cho video dựng trước khi gỡ Google Translate) và bước Lồng
  tiếng phát `audio-<ngôn ngữ>` của tác vụ (bản tiếng có dòng không đọc được thì không lưu). Hai đường này còn tới khi tác vụ hết hạn (7 ngày).
