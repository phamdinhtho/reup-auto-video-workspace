# Cài đặt và chạy

## Cách dùng

AutoReup chỉ chạy trên máy cá nhân (một người dùng), không deploy lên serverless/Vercel. Cần `requirements-local.txt` (`./run-mac.sh` tự cài), cộng thêm tuỳ chọn: ffmpeg (chỉnh sửa video, lồng tiếng) và whisper.cpp (nhận dạng giọng nói, chỉ cần cho video không có phụ đề).

### Cài đủ để dùng mọi tính năng

```bash
brew install ffmpeg                          # chỉnh sửa video, lồng tiếng, ghép luồng
pip install -r requirements-local.txt        # gồm edge-tts (giọng đọc); ./run-mac.sh tự làm bước này
brew install whisper-cpp                     # tuỳ chọn: nhận dạng giọng nói tại máy
```

Hướng dẫn từng bước trên macOS ở mục [Chạy trên macOS](#chạy-trên-macos).

Mô hình nhận dạng giọng nói tải ngay trong giao diện (nút "Tải mô hình nhận dạng giọng nói"), xem [tinh-nang.md](tinh-nang.md#lồng-tiếng-đa-ngôn-ngữ). Nút này tải kèm mô hình VAD Silero (~0,9 MB, `data/models/ggml-silero-v5.1.2.bin`; muốn thì tải tay file đó từ `huggingface.co/ggml-org/whisper-vad` vào cùng thư mục): có nó whisper.cpp chạy kèm VAD, giải mã beam 1 và bỏ token không phải lời nói, nhanh hơn khoảng 35% (đo 10/2026: 60 giây tiếng Trung, 35s → 22s) với văn bản gần như giữ nguyên. `WHISPER_FAST=0` quay về cấu hình mặc định của whisper-cli, `WHISPER_VAD_MODEL` đổi đường dẫn mô hình VAD.

### Giọng VieNeu (tiếng Việt, tuỳ chọn)

Giọng edge-tts tiếng Việt chỉ có 2 giọng (HoaiMy, NamMinh). **VieNeu-TTS** là mô hình AI chạy tại máy bằng CPU (Apache 2.0, miễn phí) cho giọng tự nhiên hơn; AutoReup mở 3 giọng: **Trúc Ly** (nữ, mặc định), **Adam bựa** (nam, mặc định) và **Thiện Minh** (nam). Đã đo trên i3-10100: nạp mô hình ~5 giây, đọc nhanh hơn thời gian thực (RTF ≈ 0,65); cần khoảng 1 GB RAM khi đang chạy (tự tắt sau 5 phút rảnh).

`vieneu` cần Python 3.10 đến 3.13 (phụ thuộc `kaldi-native-fbank` chưa có bản dựng sẵn cho 3.14) nên **không cài vào `.venv`** mà chạy trong một Python riêng, AutoReup gọi qua tiến trình con. Cài trên Windows (mọi thứ nằm ở một thư mục, vd. ổ D):

```bat
uv venv --python 3.12 D:\Tools\vieneu-spike\venv
uv pip install --python D:\Tools\vieneu-spike\venv\Scripts\python.exe vieneu
D:\Tools\vieneu-spike\venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download as d; b=r'D:\Tools\vieneu-spike\model'; d('pnnbao-ump/VieNeu-TTS-v3-Turbo', local_dir=b+r'\main', allow_patterns=['*.json','denoiser.onnx','speaker_encoder.onnx','onnx_update/*']); d('OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX', local_dir=b+r'\codec')"
```

Mô hình tải vào thư mục thường (`local_dir`, ~570 MB), **không** dùng cache Hugging Face vì onnxruntime không nhận symlink của cache. `run-windows.bat` tự đặt `VIENEU_PYTHON` và `VIENEU_MODEL_DIR` nếu thấy `\Tools\vieneu-spike` cùng ổ với dự án; nơi khác thì tự đặt hai biến đó (đường dẫn `python.exe` và thư mục có `main\`, `codec\`). `VIENEU=0` tắt hẳn (tiếng Việt quay về edge-tts). `VIENEU_WORKERS` (mặc định 2, tối đa 4) là số tiến trình đọc song song, mỗi tiến trình giữ khoảng 1 GB RAM; trên i3-10100 hai tiến trình nhanh hơn một khoảng 1,2 lần, bốn tiến trình khoảng 1,4 lần. Trạng thái hiện ở Tổng quan, mục "Thông tin hệ thống".

### Theo dõi vật thể (tab Chỉnh sửa, tuỳ chọn)

Nút "Vật thể (theo dõi)" ở mục "Xoá chữ & logo gốc" cho khoanh một vật thể rồi che theo nó (xoá chữ bằng cách lấp từ viền, che đen hoặc tái tạo bằng OpenCV). Cần `opencv-python-headless` và `numpy` (có sẵn trong `requirements-local.txt`) và nên có **mô hình theo dõi ViT** của OpenCV Zoo (~0,7 MB, một file ONNX). Không có file này vẫn chạy được bằng bộ theo dõi dự phòng `TrackerMIL` của OpenCV nhưng kém chính xác hơn, giao diện sẽ ghi rõ. Tải trên Windows (ổ D cùng ổ với dự án như các công cụ khác):

```powershell
New-Item -ItemType Directory -Force D:\Tools\tracker
Invoke-WebRequest https://huggingface.co/opencv/object_tracking_vittrack/resolve/main/object_tracking_vittrack_2023sep.onnx -OutFile D:\Tools\tracker\vittrack.onnx
```

AutoReup tìm `<ổ của dự án>\Tools\tracker\vittrack.onnx`; nơi khác thì đặt `TRACKER_MODEL_DIR` là thư mục chứa file `vittrack.onnx`. Trạng thái nằm ở trường `track` của `GET /api/edit/status`. Đã đo (video thử 640×360, i3-10100): ViT theo dõi ~240 khung/giây, sai số tâm trung bình 1,5 px.

### Ghép nhân vật cho ảnh bìa (tuỳ chọn)

Kiểu ảnh bìa "Ghép nhân vật cắt từ video" (công tắc dưới "Làm ảnh bìa mới" ở khung Sửa quy trình, hoặc nút "Ghép nhân vật từ video + AI" ở hộp ảnh bìa của Kho) tự tìm 2 đến 3 nhân vật khác nhau, rõ mặt trong video, cắt khỏi nền rồi ghép cạnh nhau; sau đó Gemini (dự phòng Meta AI) chỉ hài hoà ánh sáng, dựng nền và vẽ chữ, giữ nguyên mặt và trang phục. Không cần thư viện Python mới (`opencv-python-headless`, `onnxruntime`, `numpy`, `Pillow` đã có trong `requirements-local.txt`) nhưng cần **ba mô hình ONNX** (~215 MB) trong MỘT thư mục. Tải trên Windows (ổ D cùng ổ với dự án như các công cụ khác):

```powershell
New-Item -ItemType Directory -Force D:\Tools\tach-nhan-vat
cd D:\Tools\tach-nhan-vat
Invoke-WebRequest https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx -OutFile face_detection_yunet_2023mar.onnx          # dò mặt, ~0,2 MB
Invoke-WebRequest https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx -OutFile face_recognition_sface_2021dec.onnx    # nhận dạng mặt để loại trùng người, ~37 MB
Invoke-WebRequest https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net_human_seg.onnx -OutFile u2net_human_seg.onnx                                                   # tách người khỏi nền, ~176 MB
```

AutoReup tìm `<ổ của dự án>\Tools\tach-nhan-vat`; nơi khác thì đặt `NHAN_VAT_MODEL_DIR`. Thiếu file thì kiểu này báo lỗi nêu đúng file thiếu (không tự đổi sang kiểu AI vẽ lại nhân vật). Đã đo (video 2 giờ 06, 36 khung mẫu, i3-10100): lấy khung 7 đến 9 giây, dò mặt + tách người 6 đến 8 giây, ghép 0,4 giây, cộng khoảng 20 giây trước khi gọi AI. Video không có người rõ mặt (hoạt hình ít chi tiết, toàn cảnh xa) thì báo "không thấy nhân vật nào rõ mặt".

## Chạy trên macOS

### 1. Chuẩn bị (làm một lần)

Mở **Terminal** (Cmd + Space, gõ "Terminal").

**Có Homebrew** (hoặc cài theo hướng dẫn tại https://brew.sh):

```bash
brew install python git ffmpeg
```

**Không dùng Homebrew:** cài Python từ https://www.python.org/downloads/ (bộ cài macOS, bản 3.12 hoặc 3.13); chạy `xcode-select --install` để có git; ffmpeg là tuỳ chọn, tải bản dựng sẵn cho macOS tại https://ffmpeg.org/download.html và đặt `ffmpeg`, `ffprobe` vào `/usr/local/bin`.

- `python`: cần Python 3.10 trở lên (kiểm tra bằng `python3 --version`). Bản `python3` có sẵn của macOS thường là 3.9, quá cũ; `./run-mac.sh` sẽ tự tìm bản mới hơn và báo rõ nếu không thấy.
- `ffmpeg`: cần cho tab Chỉnh sửa và lồng tiếng. Không có ffmpeg thì các tính năng đó tự tắt, phần còn lại vẫn chạy.
- Nếu hệ thống hỏi cài "Command Line Tools", hãy đồng ý.

### 2. Lấy mã nguồn

```bash
git clone <địa-chỉ-repo> video-tool-workspace
cd video-tool-workspace
```

(Nếu đã có thư mục dự án thì chỉ cần `cd` vào đó.)

### 3. Chạy bằng một lệnh

```bash
./run-mac.sh
```

Script tự tạo môi trường ảo `.venv` nếu chưa có, cài thư viện (`requirements-local.txt`), mở server và tự bật trình duyệt tại **http://127.0.0.1:8000**. Dừng bằng `Ctrl + C`. Lần đầu có thể mất vài phút để cài thư viện.

Tuỳ chọn: `PORT=9000 ./run-mac.sh` để đổi cổng, `NO_OPEN=1 ./run-mac.sh` để không tự mở trình duyệt. Nếu báo "permission denied", chạy `chmod +x run-mac.sh` một lần.

Hãy mở trang bằng `127.0.0.1`, không dùng `localhost`: trên một số máy `localhost` trỏ nhầm sang một server khác đang chạy ở cổng đó.

### Windows

Dùng `run-windows.bat` thay cho `./run-mac.sh` (cùng cách hoạt động: tìm Python 3.10+ bằng `py` launcher, tạo `.venv`, cài thư viện, mở server), và mở luôn giao diện `autoreup-web` đặt cạnh (`npm run dev` ở cửa sổ thu nhỏ; `NO_WEB=1` để chỉ chạy API). Tắt cả hai bằng `stop-windows.bat`. Cài Python và ffmpeg bằng `winget install Python.Python.3.13` và `winget install Gyan.FFmpeg`. Nhận dạng giọng nói tại máy (tuỳ chọn): tải bản dựng sẵn `whisper-bin-x64.zip` của whisper.cpp ở trang Releases của dự án (bản có file dựng sẵn mới nhất, ví dụ thẻ `b5454`; kiểm tra SHA-256 theo trang Releases) và giải nén vào `<ổ dự án>:\Tools\whisper\bin`; `run-windows.bat` tự tìm `whisper-cli.exe` ở `\Tools\whisper\bin\Release` cùng ổ với dự án (hoặc đặt biến `WHISPER_BIN` là đường dẫn tới file, hoặc để trong `PATH`). Mô hình `ggml-small.bin` (~488 MB) đặt ở `data\models\` hoặc bấm "Tải mô hình nhận dạng giọng nói" trong giao diện. Đã thử trên máy Intel i7 đời 2014: video 207 giây mất khoảng 218 giây. Video lưu tách riêng hình và tiếng (Bilibili) được nhận dạng từ file tiếng. Chạy thủ công:

```bat
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-local.txt
set PYTHONUTF8=1
.venv\Scripts\python -m uvicorn backend.dev:app --host 127.0.0.1 --port 8000 --reload
```

`PYTHONUTF8=1` giữ cho file JSON/phụ đề tiếng Việt luôn đọc ghi bằng UTF-8 (script đã tự đặt).

**Đổi nơi lưu dữ liệu** (khi ổ C: ít chỗ): biến môi trường `DATA_DIR` thay cho thư mục `data/` của dự án, áp dụng cho kho video, tác vụ chỉnh sửa/lồng tiếng, mô hình whisper, logo và cơ sở dữ liệu SQLite `autoreup.db` (kênh đã lưu, quy trình, lịch, chỉ mục Kho, nơi đăng) cùng các file cấu hình khác. Biến riêng lẻ (`LIBRARY_DIR`, `EDIT_DIR`, `PROFILES_FILE`...) vẫn ghi đè được và thắng `DATA_DIR`. `cookies/` không đổi (nằm trong dự án). Chỉ lần chạy này: `set "DATA_DIR=D:\clipnest-data" && run-windows.bat`; lâu dài: `setx DATA_DIR D:\clipnest-data` (mở lại Terminal). Thư mục chưa có thì script tự tạo, ổ không tồn tại thì báo lỗi và dừng. Cổng bị chiếm: `netstat -ano | findstr :8000` rồi `taskkill /PID <PID> /F`.

**Tự chạy khi đăng nhập Windows (tuỳ chọn).** Lịch lấy video, quy trình và việc đăng chỉ chạy khi server đang mở, nên máy không bật hoặc quên chạy `run-windows.bat` thì không có gì chạy. Muốn tự mở khi đăng nhập, đặt một shortcut của `run-windows.bat` vào thư mục Startup của Windows. Chạy trong PowerShell (đổi `$thuMuc` thành thư mục chứa `run-windows.bat`; cửa sổ mở thu nhỏ, `NO_OPEN=1` để không bật trình duyệt mỗi lần):

```powershell
$thuMuc = "D:\duong\dan\autoreup"
$s = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Startup'))\AutoReup.lnk")
$s.TargetPath = "$env:SystemRoot\System32\cmd.exe"
$s.Arguments = "/c `"set NO_OPEN=1&& `"$thuMuc\run-windows.bat`"`""
$s.WorkingDirectory = $thuMuc
$s.WindowStyle = 7          # thu nhỏ
$s.Save()
# gỡ: Remove-Item "$([Environment]::GetFolderPath('Startup'))\AutoReup.lnk"
```

Làm tay cũng được: `Win + R` → `shell:startup`, giữ `Alt` và kéo `run-windows.bat` vào đó (cách này có mở trình duyệt). App chỉ chạy sau khi đăng nhập Windows, và các lịch đang bật chạy theo ngay, kể cả việc đăng công khai. Không dùng Task Scheduler với thiết lập mặc định: nó tự tắt tác vụ sau 72 giờ (`ExecutionTimeLimit`), server đang chạy sẽ bị cắt. Máy ngủ thì lịch cũng ngủ; việc đến hạn trong lúc ngủ chạy bù một lần khi máy dậy.

### 4. Chạy thủ công (nếu không dùng script)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-local.txt
uvicorn backend.dev:app --host 127.0.0.1 --port 8000 --reload
```

`backend.dev` là bản chạy local: API (tự nạp lại khi bạn sửa mã) và chuyển trang chủ sang giao diện `autoreup-web` (project riêng, cổng 5173; đổi địa chỉ bằng `AUTOREUP_WEB_URL`).

### 5. Kiểm tra nhanh

- Mở http://127.0.0.1:8000, dán một link video rồi bấm "Lấy thông tin".
- http://127.0.0.1:8000/docs là trang thử API tự động của FastAPI.
- `curl http://127.0.0.1:8000/api/edit/status` trả `{"enabled":true,...}` nếu ffmpeg đã sẵn sàng.

### 6. Lỗi thường gặp khi chạy

| Hiện tượng | Cách xử lý |
|---|---|
| `Address already in use` | Cổng đã bị chiếm: `PORT=8001 ./run-mac.sh`, hoặc tìm tiến trình bằng `lsof -i :8000` rồi `kill <PID>` |
| `Không tìm thấy Python 3.10 trở lên` hoặc `python3: command not found` | `brew install python`, hoặc cài từ python.org, rồi mở lại Terminal |
| `pip` báo lỗi khi cài thư viện | Dùng Python 3.12 hoặc 3.13: `PYTHON=python3.13 ./run-mac.sh` (xoá thư mục `.venv` cũ trước) |
| Tab Chỉnh sửa báo "chỉ dùng khi chạy trên máy cá nhân và đã cài ffmpeg" | `brew install ffmpeg`, rồi khởi động lại server |
| Lồng tiếng báo chưa cài giọng đọc | Chạy lại `./run-mac.sh` (script cài `edge-tts`) hoặc `pip install -r requirements-local.txt` |
| Lồng tiếng báo chưa có bộ nhận dạng giọng nói | Chỉ cần cho video không có phụ đề: `brew install whisper-cpp` rồi bấm "Tải mô hình nhận dạng giọng nói" trong giao diện |
| Trình duyệt hỏi quyền đọc clipboard khi bấm "Dán" | Chọn "Cho phép" |

Xem các format yt-dlp thấy được của một link (dòng không ghi "video only"/"audio only" mới tải trực tiếp được):

```bash
source .venv/bin/activate
yt-dlp -F "<link video>"
```

## Cookie (tuỳ chọn)

Một số nền tảng chặn yêu cầu từ máy chủ nếu không có cookie: YouTube ("Sign in to confirm you're not a bot") và Douyin ("Fresh cookies are needed"). Cookie chỉ giúp **phân tích từng link**, không giúp khám phá TikTok/Douyin (thiếu extractor tìm kiếm).

Xuất cookie bằng một tiện ích như "Get cookies.txt LOCALLY" (định dạng Netscape), rồi chọn một cách:

| Cách | Dùng khi | Thiết lập |
|---|---|---|
| Biến môi trường `COOKIES_YOUTUBE`, `COOKIES_DOUYIN`, `COOKIES_TIKTOK`, `COOKIES_FACEBOOK` | Không muốn để file | Đặt nội dung cookies.txt vào biến môi trường khi chạy (có thể viết một dòng, dùng `\n` thay dòng mới) |
| **Xuất bằng tiện ích trong trình duyệt đang đăng nhập** (Edge/Chrome) | Đã đăng nhập sẵn và không muốn đăng nhập lại | Cài "Get cookies.txt LOCALLY" (có trên Chrome Web Store, cài được vào Edge), mở trang nền tảng, xuất cookies.txt rồi chọn file ở "Cookie đăng nhập". AutoReup **không tự đọc** được cookie Edge/Chrome vì chúng mã hoá gắn ứng dụng |
| **Đăng nhập bằng cửa sổ riêng** (Bilibili, Douyin, TikTok): nút bánh răng → "Cookie đăng nhập" → bấm **Đăng nhập** ở hàng nền tảng | Không muốn cài tiện ích xuất cookie | AutoReup mở một cửa sổ Edge/Chrome riêng (hồ sơ `data/login/<nền tảng>/`, không đụng trình duyệt của bạn); bạn đăng nhập (quét QR cũng được), cookie được lấy qua DevTools và lưu vào `cookies/<nền tảng>.txt`. Dùng **tài khoản phụ** |
| **Nhập trên giao diện**: nút bánh răng → "Cookie đăng nhập" → chọn một file cookies.txt chung | Dễ nhất, không phải sửa file | AutoReup tự tách theo nền tảng và ghi vào `cookies/<nền tảng>.txt` (quyền 600); chỉ nhận cookie của YouTube (kèm google.com), TikTok, Facebook, Douyin, Bilibili, bỏ cookie trang khác. Nhập lại sẽ ghi đè cookie của các nền tảng có trong file, có nút Xoá từng nền tảng. Biến môi trường vẫn được ưu tiên hơn file |
| File `cookies/<nền tảng>.txt` (chữ thường, ví dụ `cookies/youtube.txt`) | Cách thông dụng nhất | Đặt file vào thư mục `cookies/` (đã nằm trong `.gitignore`) |
| `COOKIES_FROM_BROWSER=chrome` | Muốn khỏi xuất file | Đọc thẳng từ Chrome đã đăng nhập. **Thường không dùng được trên Windows** với Chrome/Edge mới (cookie mã hoá gắn ứng dụng, file bị khoá khi trình duyệt mở); Firefox thì được |

Lưu ý an toàn:
- Cookie tương đương quyền đăng nhập tài khoản. Chỉ dùng **tài khoản phụ**, không dùng tài khoản chính.
- **Cookie hết hạn:** Cài đặt hiện hạn đăng nhập của từng nền tảng (xanh: còn lâu; vàng: dưới 7 ngày; đỏ: đã hết hạn). Với nền tảng đã đăng nhập bằng cửa sổ riêng (Bilibili, Douyin, TikTok), AutoReup **tự làm mới êm** (mỗi 6 giờ, và nút **Làm mới** ở từng hàng): mở trình duyệt ẨN bằng phiên đã đăng nhập, để nền tảng gia hạn cookie rồi lưu lại, không cần thao tác. Phiên đã hết hạn hẳn thì báo cần **Đăng nhập lại**. Cookie nhập bằng file cookies.txt thì phải xuất lại tay. Tắt tự làm mới bằng `LOGIN_AUTO_REFRESH=0`.
- Không bao giờ commit cookie. Cookie không được trả về trình duyệt hay ghi vào log.

## YouTube 1080p (PO token, tuỳ chọn nhưng cần để tải YouTube)

Từ cuối 2026 YouTube đòi **PO token** cho phần lớn luồng tải. Thiếu nó, client mặc định của yt-dlp bị `HTTP 403` ở mọi định dạng (kể cả 360p), chỉ vài client như `android_vr` tải được và chỉ có bản 360p. AutoReup dùng plugin yt-dlp [bgutil-ytdlp-pot-provider](https://github.com/Brainicism/bgutil-ytdlp-pot-provider) ở chế độ chạy bằng script Node để tự sinh token (không cần bật server riêng, không cần Docker).

1. Cài plugin (đã nằm trong `requirements-local.txt`, `run-windows.bat`/`run-mac.sh` cài sẵn): `pip install bgutil-ytdlp-pot-provider==2.0.2`.
2. Lấy script **đúng cùng phiên bản** và build (cần Node 22+ và git). Trên Windows đặt ở ổ của dự án: `<ổ>:\Tools\bgutil-pot` (ví dụ `D:\Tools\bgutil-pot`); máy khác đặt ở đâu cũng được rồi trỏ biến môi trường `BGUTIL_SERVER_HOME` tới thư mục `server`:
   ```bash
   git clone --depth 1 --branch 2.0.2 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git /d/Tools/bgutil-pot
   cd /d/Tools/bgutil-pot/server && npm ci && npx tsc     # ra build/generate_once.js
   ```
3. Khởi động lại AutoReup. App tự bật PO token cho YouTube khi thấy `server/build/generate_once.js` (`nen_tang.tuy_chon_pot`, kèm `fetch_pot=always`: thiếu tham số này client `tv` vẫn 403 vì yt-dlp không tự đính token cho nó). Mỗi video mất thêm vài giây để sinh token.

Kho và quy trình reup lấy **luồng hình + luồng tiếng tách riêng** (1080p H.264 + m4a) vì YouTube chỉ có file gộp sẵn tới 360p; tab Tải video vẫn dùng file gộp. Nâng yt-dlp hoặc đổi phiên bản plugin thì build lại script cùng phiên bản. Client `web` bị YouTube ép SABR (không có URL tải) nên PO token không giúp được client đó.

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


**Trên Windows** (PowerShell, trong thư mục dự án). Khác macOS ở chỗ whisper.cpp không có trình gỡ vì bạn tự tải bản dựng sẵn về:

```powershell
Remove-Item -Recurse -Force data\models                      # mô hình đã tải (hoặc "$env:DATA_DIR\models" nếu đã đặt DATA_DIR)
.venv\Scripts\python -m pip uninstall -y edge-tts             # gỡ giọng đọc (chỉ nằm trong .venv của dự án)
Remove-Item "<thư mục whisper>\whisper-cli.exe"               # cùng các file .dll đi kèm; hoặc xoá cả thư mục đã giải nén
```

Nếu từng thêm thư mục whisper vào `PATH` thì gỡ dòng đó (`rundll32 sysdm.cpl,EditEnvironmentVariables`). Cũng như macOS, sau khi gỡ dự án vẫn chạy bình thường. Gỡ toàn bộ dự án trên Windows xem mục "Gỡ project" ở [README](../README.md).
## Sự cố thường gặp

| Vấn đề | Cách xử lý |
|---|---|
| Đột nhiên lỗi trên một nền tảng | Nền tảng đổi cấu trúc. Cập nhật yt-dlp. `run-mac.sh`/`run-windows.bat` tự làm tối đa một lần mỗi 24 giờ khi mở (cần mạng; tắt bằng `YTDLP_UPDATE=0`, ép ngay bằng `YTDLP_UPDATE=now`). Chạy tay: macOS `.venv/bin/pip install -U yt-dlp`, Windows `.venv\Scripts\python -m pip install -U yt-dlp`. Khởi động lại AutoReup để dùng bản mới |
| YouTube báo "Sign in to confirm you're not a bot" | Cấu hình cookie YouTube (mục Cookie) |
| Facebook báo cần đăng nhập | Video riêng tư/nhóm kín. Có thể thử cookie Facebook, không đảm bảo |
| Tải ra lỗi 403 | Link gắn IP/header. Phân tích lại để lấy link mới |
| Chỉ tải được 360p/720p | Chỉ chọn format đã gộp sẵn video + audio; bản 1080p tách luồng chưa hỗ trợ (xem Mở rộng) |
| TikTok còn watermark | Cập nhật yt-dlp |

## Mở rộng

- Tải 1080p đầy đủ: format tách luồng `bv*[height<=H]+ba` rồi ghép bằng ffmpeg (máy đã có ffmpeg).
- Cache kết quả phân tích theo URL.
- Trả danh sách độ phân giải để người dùng chọn.
- Đóng gói Docker (Python + ffmpeg) nếu muốn chạy trên máy khác.
