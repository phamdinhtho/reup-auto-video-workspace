# Video Tool

Công cụ web: dán link YouTube / TikTok / Facebook / Douyin / Bilibili, hệ thống nhận diện nền tảng, phân tích bằng yt-dlp, hiển thị độ phân giải tối đa (tải tối đa 1080p) và cung cấp nút **Tải xuống**.

FastAPI và HTML nằm chung một repo, deploy lên **Vercel**.

## Cách hoạt động

File video **không đi qua server** (chế độ "link trực tiếp"):

```
Trình duyệt ── POST /api/analyze {url} ──► FastAPI (Vercel function)
                                              │ yt-dlp lấy metadata + URL mp4 trực tiếp
◄──────── JSON: platform, max_height, direct_url ─┘
Trình duyệt ── bấm Tải xuống ──► CDN của nền tảng (tải thẳng)
```

Lý do: serverless của Vercel giới hạn thời gian chạy, kích thước response và không có ffmpeg.

### Đánh đổi

- Chỉ chọn được format **đã gộp sẵn video + audio**. TikTok thường có. YouTube/Facebook thường chỉ gộp sẵn ở 360p–720p, bản 1080p tách riêng hình và tiếng nên không tải trực tiếp được.
- Giao diện hiển thị hai con số: độ phân giải tối đa của video và độ phân giải sẽ tải thực tế (≤ 1080p).
- Link CDN có hạn dùng ngắn, có thể gắn với IP hoặc header lúc phân tích, nên có thể lỗi 403 khi tải.
- YouTube hay chặn IP datacenter của Vercel ("Sign in to confirm you're not a bot").
- Cần đủ 1080p ổn định: chạy backend trên VPS/Docker có ffmpeg (xem [Mở rộng](#mở-rộng)).

## Cấu trúc

```
├── api/index.py       # điểm vào mỏng cho Vercel (import backend.main:app)
├── backend/           # toàn bộ backend FastAPI
│   ├── main.py        #   tạo app, gom các router
│   ├── routes/        #   các route (analyze, download, discover, translate, profiles, subtitles, edit, jobs, stt, dub)
│   ├── services/      #   logic nghiệp vụ (yt-dlp, dịch, ffmpeg, nhận dạng giọng nói, lồng tiếng...)
│   ├── schemas.py     #   mô hình dữ liệu của yêu cầu
│   └── config.py      #   hằng số dùng chung
├── public/index.html  # Giao diện HTML + JS thuần
├── public/styles.css  # CSS của giao diện
├── public/icons.svg   # biểu tượng nền tảng (Simple Icons, CC0)
├── data/profiles.json # kênh đã lưu (tự tạo, không commit)
├── requirements.txt   # fastapi, yt-dlp (không ghim phiên bản)
├── requirements-local.txt # thêm gói chỉ dùng khi chạy local (edge-tts cho lồng tiếng)
└── vercel.json        # rewrite /api/* -> /api/index, maxDuration 30s
```

## API

`POST /api/analyze`

Request:

```json
{ "url": "https://www.tiktok.com/@user/video/123" }
```

Response 200:

```json
{
  "platform": "TikTok",
  "title": "...",
  "thumbnail": "https://...",
  "duration": 42,
  "max_height": 1080,
  "download_height": 1080,
  "capped": false,
  "ext": "mp4",
  "direct_url": "https://..."
}
```

Lỗi: `400` link không thuộc nền tảng hỗ trợ, `422` không phân tích được hoặc không có mp4 gộp sẵn. Nội dung lỗi nằm ở trường `detail`.

`GET /api/discover` — khám phá video theo chủ đề (tab "Khám phá"):

| Tham số | Giá trị | Mặc định |
|---|---|---|
| `q` | chủ đề, 1–100 ký tự (bắt buộc) | |
| `region` | `vn`, `cn` | `vn` |
| `platform` | `youtube`, `tiktok`, `douyin`, `bilibili` | `youtube` |
| `sort` | `popular`, `new`, `relevance` | `popular` |
| `period` | `any`, `hour`, `today`, `week`, `month`, `year` | `any` |
| `limit` | 1–24 | 12 |
| `query_lang` | `auto`, `none`, `en`, `zh-CN`, `ja`, `ko` | `auto` |

`query_lang` là ngôn ngữ dịch từ khoá trước khi tìm: `auto` chỉ dịch tiếng Việt sang tiếng Trung ở khu vực `cn` (tên riêng/tiếng Anh giữ nguyên), `none` không dịch, các mã còn lại dịch sang ngôn ngữ đó nếu từ khoá chưa ở ngôn ngữ đó. Từ khoá thực sự dùng để tìm nằm ở `search_query`.

Response 200: `{ region, platform, query, search_query, items: [{ id, title, thumbnail, duration, view_count, channel, url }] }`. Bấm một video trong danh sách sẽ điền `url` vào tab "Dán link" và gọi `/api/analyze`.

Hiện **YouTube** (khu vực `vn`) và **Bilibili** (khu vực `cn`) hoạt động. YouTube dùng tìm kiếm qua yt-dlp. Bilibili dùng API tìm kiếm công khai với mã `buvid` ẩn danh (không cần đăng nhập hay API key), hỗ trợ đủ `sort`, `period`. Các video Bilibili trong danh sách chỉ xem/mở được trên Bilibili: video chỉ có luồng hình và tiếng tách riêng, và API chi tiết video bị chặn (412), nên `/api/analyze` trả lỗi giải thích. `tiktok` và `douyin` trả `501` kèm lý do: yt-dlp không lấy được danh sách TikTok (extractor bị đánh dấu hỏng), và Douyin không có tìm kiếm/hashtag (cookie không giúp phần này). Tổ hợp khu vực/nền tảng không hợp lệ trả `400`. Khu vực chỉ giả lập mã quốc gia khi gọi YouTube nên kết quả theo vùng mang tính tương đối.

## Chạy trên máy

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**Cách 1: chạy cả web lẫn API (giống Vercel)**

```bash
npx vercel dev      # hoặc: npm i -g vercel && vercel dev
```

Lần đầu Vercel CLI hỏi đăng nhập và liên kết project, có thể dùng `npx vercel dev --yes`. Sau đó mở http://localhost:3000.

**Cách 2: chỉ chạy backend, không cần tài khoản Vercel**

```bash
pip install uvicorn
uvicorn api.index:app --reload
```

Mở http://localhost:8000/docs để thử `POST /api/analyze`. Cách này không phục vụ `public/index.html`, muốn xem giao diện thì dùng cách 1.

Xem các format yt-dlp thấy được của một link (dòng không ghi "video only"/"audio only" mới tải trực tiếp được):

```bash
yt-dlp -F "<link video>"
```

## Kênh đã lưu (theo dõi kênh)

Tab "Kênh đã lưu" lưu lại kênh/tác giả của các nền tảng để mở lại và xem video của họ. Có thể dán link kênh vào ô lưu, hoặc bấm "☆ Lưu kênh" ở một video (Khám phá hoặc kết quả phân tích).

Dữ liệu lưu trong **file JSON cục bộ** `data/profiles.json` (đường dẫn đổi được bằng biến môi trường `PROFILES_FILE`; thư mục `data/` nằm trong `.gitignore`). Vì vậy tính năng chỉ dùng khi chạy trên máy cá nhân: trên Vercel hệ thống file không bền, lưu sẽ báo lỗi 503.

| Endpoint | Việc làm |
|---|---|
| `GET /api/profiles` | Danh sách profile |
| `POST /api/profiles` | Lưu kênh: `{ url, name?, avatar? }`; link phải là link kênh, không phải link video; trùng link thì trả lại profile cũ |
| `DELETE /api/profiles/{id}` | Xoá profile |
| `GET /api/profiles/{id}/videos?limit=` | Video mới nhất của kênh (mặc định 12, tối đa 24), cùng dạng với `/api/discover` |

Link kênh hợp lệ: YouTube `/@tên`, `/channel/ID`, `/c/tên`, `/user/tên`; TikTok `/@tên`; Douyin `/user/ID`; Bilibili `space.bilibili.com/ID`; Facebook trang cá nhân (không phải link video/reel).

Xem video của kênh chạy được với **YouTube** và **TikTok**. Bilibili (API bị chặn 412), Douyin (không có extractor) và Facebook (không lấy được danh sách) vẫn lưu được nhưng nút "Xem video" báo lý do.

Mỗi profile gồm `id, platform, name, url, avatar, added_at` và hai trường dành sẵn cho luồng theo dõi video mới sau này: `last_checked_at` (lần kiểm tra gần nhất) và `seen_ids` (id video đã thấy). Hiện chưa có luồng tự kiểm tra, các trường này chưa được dùng.

## Cookie (tuỳ chọn)

Một số nền tảng chặn yêu cầu từ máy chủ nếu không có cookie: YouTube ("Sign in to confirm you're not a bot") và Douyin ("Fresh cookies are needed"). Cookie chỉ giúp **phân tích từng link**, không giúp khám phá TikTok/Douyin (thiếu extractor tìm kiếm).

Xuất cookie bằng một tiện ích như "Get cookies.txt LOCALLY" (định dạng Netscape), rồi chọn một cách:

| Cách | Dùng khi | Thiết lập |
|---|---|---|
| Biến môi trường `COOKIES_YOUTUBE`, `COOKIES_DOUYIN`, `COOKIES_TIKTOK`, `COOKIES_FACEBOOK` | Deploy trên Vercel | Dán nguyên nội dung cookies.txt vào biến môi trường của project (có thể viết một dòng, dùng `\n` thay dòng mới) |
| File `cookies/<nền tảng>.txt` (chữ thường, ví dụ `cookies/youtube.txt`) | Chạy trên máy | Đặt file vào thư mục `cookies/` (đã nằm trong `.gitignore`) |
| `COOKIES_FROM_BROWSER=chrome` | Chạy trên máy | Đọc thẳng từ Chrome đã đăng nhập, không áp dụng được trên Vercel |

Lưu ý an toàn:
- Cookie tương đương quyền đăng nhập tài khoản. Chỉ dùng **tài khoản phụ**, không dùng tài khoản chính.
- Ai có quyền vào project Vercel đều đọc được biến môi trường. Cookie hết hạn thì phải xuất lại.
- Nền tảng có thể khoá tài khoản khi thấy đăng nhập từ IP datacenter.
- Website công khai nghĩa là mọi người dùng chung phiên đăng nhập của bạn; nên thêm rate limit (xem Mở rộng) trước khi mở rộng rãi.
- Không bao giờ commit cookie. Cookie không được trả về trình duyệt hay ghi vào log.

## Xem chi tiết và phát video

Bấm một video trong tab Khám phá hoặc Kênh đã lưu sẽ mở khung chi tiết (ảnh, tiêu đề, kênh, lượt xem, link) thay vì chuyển sang phân tích ngay. Nút "Phân tích & tải" trong khung đó mới chuyển sang tab "Dán link" và phân tích. Nút ▶ phát video ngay trong khung bằng trình phát nhúng chính thức của YouTube, Bilibili và TikTok; video phát trực tiếp từ nền tảng, không đi qua server của bạn. Facebook và Douyin chưa có trình phát nhúng.

## Lồng tiếng đa ngôn ngữ

Nút "🎙 Lồng tiếng mp3" ở kết quả phân tích tạo các file mp3 lồng tiếng sang tối đa 6 ngôn ngữ (Việt, Anh, Trung, Nhật, Hàn, Pháp, Đức, Tây Ban Nha, Bồ Đào Nha, Nga, Thái, Indonesia, Ý, Ả Rập, Hindi, Thổ Nhĩ Kỳ, Ba Lan, Hà Lan, Mã Lai). Chỉ chạy khi dùng trên máy cá nhân (cùng điều kiện với chỉnh sửa video).

Chuỗi xử lý: **lời gốc → dịch → đọc thành tiếng → khớp thời lượng → ghép**.

1. **Lời gốc:** dùng phụ đề YouTube nếu có; không thì **nhận dạng giọng nói** (xem bên dưới). Có thể buộc luôn nhận dạng giọng nói.
2. **Dịch:** dùng lại bộ dịch của dự án (Google hoặc AI đã cấu hình, xem mục Dịch).
3. **Đọc:** giọng tổng hợp `edge-tts` (giọng neural của Microsoft Edge, miễn phí, không chính thức, cần mạng), chọn giọng nữ hoặc nam.
4. **Khớp thời lượng:** mỗi câu được đặt đúng mốc của lời gốc; câu đọc dài hơn khoảng cho phép thì được tăng tốc tối đa 1,8 lần và được tràn sang khoảng lặng phía sau.
5. **Kết quả:** mỗi ngôn ngữ một file **mp3** riêng (gắn thẻ ngôn ngữ) kèm phụ đề `.srt` đã dịch. Tuỳ chọn (không bật sẵn): đóng gói tất cả vào một file `.zip`, và/hoặc ghép thêm các luồng tiếng vào một file mp4 (luồng gốc đứng đầu, mỗi ngôn ngữ một luồng gắn mã ngôn ngữ và tên). File lưu 3 giờ.

**Cài đặt:**
- Giọng đọc: `pip install -r requirements-local.txt` (thêm `edge-tts`).
- Nhận dạng giọng nói (chỉ cần cho video không có phụ đề), chọn một:
  - Tại máy: `brew install whisper-cpp`, rồi bấm "Tải mô hình nhận dạng giọng nói" trong giao diện (mô hình `small`, khoảng 470 MB, lưu ở `data/models/`). Đo thật trên máy Intel i7 đời 2014: `small` chạy xấp xỉ 1 lần thời lượng video (53 giây âm thanh mất 51 giây) và nhận dạng tiếng Việt khá chính xác; `base` (150 MB) nhanh gấp 3 nhưng sai nhiều với tiếng Việt ("Xin chào" thành "Phim chào"). Đặt `WHISPER_MODEL_NAME=base|tiny|small` để đổi, hoặc `WHISPER_MODEL=/đường/dẫn/ggml-xxx.bin` để dùng mô hình có sẵn.
  - API kiểu OpenAI: đặt `TRANSCRIBE_API_KEY` (tuỳ chọn `TRANSCRIBE_MODEL`, mặc định `whisper-1`, và `TRANSCRIBE_API_BASE`). Âm thanh được cắt thành các đoạn 10 phút để gửi.

Nhận dạng giọng nói còn dùng được ở tab Chỉnh sửa: chọn nguồn phụ đề "Nhận dạng giọng nói (tự động)", sửa lại lỗi nhận dạng trên timeline rồi mới xuất.

Hạn chế: tiếng Việt thường dài hơn tiếng gốc nên đọc sẽ nhanh hơn; giọng đọc chung chung, không giữ giọng người gốc; nhạc nền và tiếng động của luồng gốc chỉ còn ở luồng gốc (các luồng lồng tiếng chỉ có giọng đọc); chất lượng nhận dạng phụ thuộc độ rõ của giọng; bản dịch từng dòng bằng Google kém tự nhiên hơn AI; tối đa 600 dòng mỗi video. Hãy cân nhắc bản quyền của video gốc.

API (đều trả 503 nếu tắt): `GET /api/dub/status`, `POST /api/dub/jobs`, `GET /api/dub/jobs/{id}/files/{key}`, `POST /api/stt/jobs`, `POST /api/stt/model`; tiến độ và huỷ dùng chung `GET|DELETE /api/edit/jobs/{id}`.

### Gỡ cài đặt các thành phần của lồng tiếng

whisper.cpp là **công cụ dòng lệnh** do Homebrew cài (không phải ứng dụng có giao diện nên không có trong Launchpad hay thư mục Applications); các lệnh nằm ở `/usr/local/bin/whisper-*`. Khi không dùng nữa:

```bash
brew uninstall whisper.cpp                       # gỡ whisper-cli, whisper-server...
brew autoremove --dry-run                        # xem trước các gói phụ thuộc không còn cần (ggml, llama.cpp...)
brew autoremove && brew cleanup                  # dọn thật sau khi đã xem danh sách
rm -rf data/models                               # xoá mô hình đã tải (small ~470 MB, base ~150 MB)
.venv/bin/pip uninstall edge-tts                 # gỡ giọng đọc (chỉ nằm trong .venv của dự án)
```

Sau khi gỡ, dự án vẫn chạy bình thường: tab Chỉnh sửa và lồng tiếng vẫn mở được, chỉ báo chưa có bộ nhận dạng giọng nói và gợi ý cài lại. Video YouTube có phụ đề vẫn lồng tiếng được vì không cần nhận dạng. `brew autoremove` có thể xoá cả gói bạn từng cài riêng mà không gói nào khác dùng, nên hãy xem kết quả của `--dry-run` trước.

## Chỉnh sửa video (tab "Chỉnh sửa")

Giao diện kiểu trình dựng video cơ bản, xử lý bằng **ffmpeg trên máy bạn**; chỉ dùng khi chạy local và đã cài ffmpeg (tự tắt khi có biến `VERCEL`, hoặc đặt `EDITOR=0`).

- **Nguồn:** video vừa phân tích (nút "✂ Chỉnh sửa" ở kết quả), file bạn tải lên (tối đa 2 GB), hoặc chỉ phụ đề không cần video.
- **Khung xem trước:** phát/tạm dừng, tua; video vừa phân tích xem trước được nhờ đường tải qua server có hỗ trợ tua (Range). Video YouTube tách hình/tiếng được phát bằng hai luồng đồng bộ.
- **Timeline:** thước thời gian, track Video (có hai tay nắm kéo để cắt đầu/cuối, vùng bị cắt bỏ được làm tối), track Tiếng, track Phụ đề (các khối vàng, bấm để chọn và sửa chữ/thời gian). Bấm hoặc kéo trên timeline để tua. Phím tắt: Space phát/dừng, `I` đặt đầu, `O` đặt cuối, ←/→ tua 0,5 giây (Shift: 5 giây).
- **Phụ đề:** nguồn là tiếng Việt (có sẵn/dịch máy), bản gốc (YouTube) hoặc file `.srt`/`.vtt`; sửa trực tiếp từng dòng, thêm dòng tại vị trí đang xem; chữ hiện ngay trên khung xem trước. Cách dùng: nhúng mềm vào mp4 (bật/tắt được), đốt lên hình, hoặc xuất file `.srt` riêng (đã dời mốc theo đoạn cắt). Nguồn "Chỉ phụ đề" xuất `.srt` mà không cần video.
- **Logo:** tải PNG/JPG/WebP, **kéo thả trên khung xem trước** để đặt vị trí (khớp với kết quả xuất), chỉnh kích thước (5–40% chiều rộng video) và độ đậm.
- **Tắt tiếng:** nút 🔊/🔇 cạnh nút phát (phím `M`) hoặc ô "Tắt tiếng" trong bảng Clip; áp dụng cho cả xem trước và file xuất (mp4 không có âm thanh, track Tiếng hiện "Đã tắt tiếng"). Không dùng được khi xuất mp3/m4a.
- **Tiếng lồng:** với video có nhiều ngôn ngữ, chọn tiếng muốn dùng (xem trước và xuất đúng tiếng đó).
- **Xuất:** mp4, hoặc chỉ âm thanh mp3/m4a; có thanh phần trăm thật và nút Huỷ. Mặc định cắt nhanh bằng cách chép luồng (mốc cắt có thể lệch theo khung hình khoá); tick "Cắt chính xác" để mã hoá lại.

Lưu ý: đốt phụ đề lên hình cần ffmpeg có libass (`ffmpeg -filters | grep subtitles`); nếu thiếu, giao diện tự khoá tuỳ chọn này (nhúng mềm và file `.srt` riêng vẫn dùng được). Chèn logo, đốt phụ đề hoặc cắt chính xác sẽ mã hoá lại video nên chậm và tốn CPU. File kết quả lưu ở `data/edit/` và được giữ 1 giờ (file tải lên 6 giờ).

API (đều trả 503 nếu tắt): `GET /api/edit/status`, `POST /api/edit/upload?name=` (thân là nội dung file), `POST /api/edit/jobs`, `GET|DELETE /api/edit/jobs/{id}`, `GET /api/edit/jobs/{id}/file`, `GET /api/edit/jobs/{id}/subtitles`. Logo nhận `x`, `y` (0..1) để đặt vị trí tuỳ ý, hoặc `position` (4 góc).

## Tải về máy (tải qua server)

Link tải của CDN nằm ở domain khác nên trình duyệt bỏ qua thuộc tính `download` và chỉ mở file ở tab mới. Khi chạy trên máy cá nhân, kết quả phân tích có thêm `proxy_url`: nút Tải xuống trỏ tới `GET /api/download?t=<mã>&name=<tên>`, server phát lại file từ CDN kèm `Content-Disposition: attachment` nên trình duyệt tải thẳng về máy và lưu đúng tên gạch dưới. Áp dụng cả cho link tải hình/tiếng riêng và từng luồng lồng tiếng.

- Mã tải chỉ đăng ký từ URL do kết quả phân tích sinh ra, hết hạn sau 30 phút; server không nhận URL tuỳ ý. Mã nằm trong bộ nhớ nên mất khi khởi động lại server (phân tích lại để lấy mã mới).
- Tự tắt khi chạy trên Vercel (có biến `VERCEL`), khi đó nút Tải xuống mở link CDN như trước. Đặt `PROXY_DOWNLOAD=1` hoặc `0` để ép bật/tắt.
- File đi qua máy chạy server nên tốn băng thông và thời gian của máy đó. Link YouTube vẫn gắn với IP nên chỉ tải được từ IP của máy phân tích.

## Video nhiều lồng tiếng

Nếu video có nhiều luồng tiếng và mỗi luồng có khai báo ngôn ngữ (ví dụ video YouTube lồng tiếng tự động), kết quả phân tích có thêm mục "Video này có nhiều luồng lồng tiếng" với một nút tải cho mỗi ngôn ngữ (luồng m4a tốt nhất, luồng gốc xếp đầu). Dữ liệu nằm ở trường `audio_tracks` của `/api/analyze`: `[{ lang, ext, abr, default, url }]`, chỉ có khi từ 2 ngôn ngữ trở lên. Facebook thường không khai báo ngôn ngữ cho luồng tiếng nên mục này không hiện; link tiếng tải riêng có thể cần ghép lại với hình bằng ffmpeg.

## Tên file gợi ý

Sau khi phân tích link, kết quả có dòng "Tên file": tiêu đề được đổi sang dạng chữ thường, bỏ dấu, nối bằng gạch dưới, ví dụ `[TRUYỆN AUDIO FULL] TÔI BỊ SA THẢI, NĂM PHÚT SAU CÔNG TY MẤT MỘT TỶ` thành `truyen_audio_full_toi_bi_sa_thai_nam_phut_sau_cong_ty_mat_mot_ty.mp4`. Tiêu đề không phải tiếng Việt sẽ được dịch sang tiếng Việt trước khi đổi. Có nút "Sao chép" để dán vào hộp thoại lưu file. Thuộc tính `download` của nút Tải xuống cũng được đặt theo tên này, nhưng trình duyệt bỏ qua với link khác domain nên thường vẫn phải đặt tên thủ công.

## Phụ đề và bản dịch tiếng Việt (YouTube)

Trong khung chi tiết video YouTube có nút "📝 Phụ đề & bản dịch". Bấm vào sẽ lấy phụ đề gốc (ưu tiên bản người đăng tải theo ngôn ngữ video, nếu không có thì bản YouTube tự nhận dạng) và hiện hai tab:

- **Tiếng Việt:** dùng phụ đề tiếng Việt do người đăng tải nếu có; nếu chưa có thì bấm "Dịch sang tiếng Việt" để dịch máy bằng bộ dịch của dự án (Google, hoặc AI nếu đã cấu hình). Chỉ dịch tối đa 300 dòng đầu mỗi video.
- **Bản gốc:** phụ đề nguyên bản.

Bấm vào một dòng để phát video từ mốc thời gian đó. Có nút "Tải .srt" và "Sao chép" cho tab đang xem. Kết quả được nhớ trong trang nên mở lại cùng video không phải tải/dịch lại.

`GET /api/subtitles?url=` (chỉ link YouTube) trả `{ title, source: { lang, kind: "manual" | "auto", cues }, vi: { lang, kind: "manual", cues } | null }`; mỗi dòng phụ đề là `[bắt đầu (giây), độ dài (giây), nội dung]`, tối đa 1500 dòng. Bản tiếng Việt do chính YouTube tự dịch bị YouTube chặn (429) nên không dùng.

Giới hạn: chỉ YouTube (Bilibili cần đăng nhập mới có phụ đề, TikTok hầu như không có). Video không có phụ đề thì báo "Video này không có phụ đề". YouTube có thể chặn hoặc giới hạn lượt lấy phụ đề từ máy chủ (xem mục Cookie). Dịch máy theo từng dòng nên kém tự nhiên hơn dịch bằng AI.

## Dịch sang tiếng Việt

Giao diện có nút dịch tiêu đề video (tab Khám phá có ô "Dịch tiêu đề sang tiếng Việt", kết quả phân tích có nút "Dịch sang tiếng Việt"). Tab Khám phá có ô "Dịch từ khoá tìm kiếm" (Tự động, Không dịch, Anh, Trung, Nhật, Hàn); mặc định ở khu vực Trung Quốc chủ đề tiếng Việt được tự dịch sang tiếng Trung, tên riêng hoặc tiếng Anh giữ nguyên. Dịch bằng Google Translate dịch sát chữ (ví dụ "nhạc trẻ" thành "youth music"); muốn sát ngữ cảnh hơn hãy cấu hình nhà cung cấp AI bên dưới.

`POST /api/translate` nhận `{ "texts": [...], "target": "vi" | "zh-CN" | "en" | "ja" | "ko" }` (tối đa 30 đoạn, mỗi đoạn tối đa 300 ký tự) và trả `{ "translations": [{ "text", "src" }] }`.

Mặc định dùng endpoint công khai của Google Translate, không cần key (không chính thức nên có thể bị giới hạn lượt dùng). Muốn dịch tự nhiên hơn, cấu hình một nhà cung cấp AI tương thích giao thức chat completions kiểu OpenAI bằng biến môi trường:

| Biến | Ý nghĩa |
|---|---|
| `TRANSLATE_API_KEY` | Khoá API của nhà cung cấp (bắt buộc để bật AI) |
| `TRANSLATE_MODEL` | Tên model (bắt buộc), ví dụ `gpt-4o-mini` |
| `TRANSLATE_API_BASE` | Địa chỉ API, mặc định `https://api.openai.com/v1` (đổi cho OpenRouter, Groq, DeepSeek, Ollama...) |

AI lỗi hoặc trả sai định dạng thì tự quay về Google Translate. Khoá API chỉ nằm phía server. Endpoint dịch là công khai nên mỗi lượt dịch tốn quota/tiền của bạn; nên thêm rate limit trước khi mở rộng rãi.

## Deploy

Đẩy repo lên GitHub rồi import vào Vercel. Mỗi lần push sẽ tự deploy. `maxDuration` phụ thuộc gói Vercel, kiểm tra docs hiện tại và chỉnh trong `vercel.json`.

## Sự cố thường gặp

| Vấn đề | Cách xử lý |
|---|---|
| Đột nhiên lỗi trên một nền tảng | Nền tảng đổi cấu trúc. Deploy lại để lấy yt-dlp mới nhất |
| YouTube báo "Sign in to confirm you're not a bot" | IP Vercel bị chặn. Thử cấu hình cookie YouTube (mục Cookie), hoặc dùng VPS/proxy |
| Timeout | Tăng `maxDuration` theo giới hạn gói |
| Facebook báo cần đăng nhập | Video riêng tư/nhóm kín. Có thể thử cookie Facebook, không đảm bảo |
| Tải ra lỗi 403 | Link gắn IP/header. Phân tích lại, hoặc dùng phương án VPS |
| Chỉ tải được 360p/720p | Do chế độ link trực tiếp, xem phương án VPS |
| TikTok còn watermark | Cập nhật yt-dlp |

## Mở rộng

- Phương án VPS: format tách luồng `bv*[height<=H]+ba`, ghép bằng ffmpeg, thêm `GET /api/download` trả `FileResponse`. Cần ffmpeg trên máy chủ, bật CORS nếu HTML ở domain khác.
- Cache kết quả theo URL, rate limit theo IP.
- Trả danh sách độ phân giải để người dùng chọn; tùy chọn chỉ tải audio (mp3, cần ffmpeg).
- Đóng gói Docker (Python + ffmpeg).

## Lưu ý pháp lý

Biểu tượng YouTube, TikTok, Facebook, Bilibili trong `public/icons.svg` lấy từ [Simple Icons](https://simpleicons.org) (CC0 1.0). Logo là nhãn hiệu của chủ sở hữu, chỉ dùng để chỉ ra nền tảng được hỗ trợ và không hàm ý được các nền tảng này bảo trợ. Douyin không có trong bộ icon nên dùng chữ "抖".

Điều khoản của YouTube, TikTok, Facebook không cho phép tải nội dung ngoài tính năng chính thức, và video thuộc bản quyền của người đăng. Chỉ dùng cho mục đích cá nhân, nội dung của chính bạn hoặc nội dung được phép tải. Nếu mở công khai, cân nhắc rủi ro bị chặn IP, khiếu nại bản quyền và điều khoản sử dụng của Vercel.
