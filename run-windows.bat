@echo off
rem Chạy AutoReup trên Windows, một file cho cả hai project: API (thư mục này) và giao diện web (autoreup-web đặt cạnh, npm run dev).
rem Tự tìm Python 3.10+, tạo .venv nếu chưa có, cài thư viện, mở API ở cửa sổ này và giao diện ở một cửa sổ thu nhỏ. Tắt cả hai: stop-windows.bat
rem   run-windows.bat                  (API http://127.0.0.1:8000, giao diện http://127.0.0.1:5173; hoặc bấm đúp vào file)
rem   set "PORT=9000" && run-windows.bat     đổi cổng
rem   set "NO_OPEN=1" && run-windows.bat     không tự mở trình duyệt
rem   set "NO_WEB=1" && run-windows.bat      chỉ chạy API, không chạy giao diện web
rem   set "WEB_PORT=5174" && run-windows.bat     đổi cổng giao diện; AUTOREUP_WEB_DIR = thư mục autoreup-web nếu không đặt cạnh
rem   set "PYTHON=py -3.12" && run-windows.bat    chỉ định Python muốn dùng
rem   set "DATA_DIR=D:\clipnest-data" && run-windows.bat    lưu mọi dữ liệu (kho video, tác vụ, mô hình) ở ổ khác
rem   (đặt vĩnh viễn: setx DATA_DIR D:\clipnest-data, rồi mở lại Terminal)
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

if not defined PORT set "PORT=8000"
if not defined WEB_PORT set "WEB_PORT=5173"
if not defined AUTOREUP_WEB_DIR set "AUTOREUP_WEB_DIR=%~dp0..\autoreup-web"
rem Hai bên trỏ đúng vào nhau kể cả khi đổi cổng (biến của cửa sổ này thắng file .env của autoreup-web)
if not defined AUTOREUP_API set "AUTOREUP_API=http://127.0.0.1:%PORT%"
if not defined AUTOREUP_WEB_URL set "AUTOREUP_WEB_URL=http://127.0.0.1:%WEB_PORT%"
set "PYTHONUTF8=1"

if defined DATA_DIR (
  if not exist "!DATA_DIR!\" mkdir "!DATA_DIR!" 2>nul
  if not exist "!DATA_DIR!\" (
    echo Không tạo được thư mục dữ liệu: !DATA_DIR!
    goto :fail
  )
  echo Dữ liệu lưu tại: !DATA_DIR!
)

if not exist ".venv\Scripts\python.exe" (
  call :find_python
  if not defined PY (
    echo Không tìm thấy Python 3.10 trở lên.
    echo Cài một trong hai cách rồi chạy lại run-windows.bat:
    echo   - winget install Python.Python.3.13
    echo   - Hoặc tải bộ cài tại https://www.python.org/downloads/ ^(nhớ tick "Add python.exe to PATH"^)
    goto :fail
  )
  echo Đang tạo môi trường .venv bằng: !PY!
  !PY! -m venv .venv
  if errorlevel 1 (
    echo Không tạo được .venv. Xoá thư mục .venv ^(nếu có^) rồi chạy lại.
    goto :fail
  )
)

set "VPY=.venv\Scripts\python.exe"
"%VPY%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
  echo Thư mục .venv được tạo bằng Python cũ ^(< 3.10^). Hãy xoá nó ^(rmdir /s /q .venv^) rồi chạy lại.
  goto :fail
)

"%VPY%" -m pip install -q -r requirements-local.txt
if errorlevel 1 (
  echo Cài thư viện thất bại ^(xem lỗi phía trên^).
  goto :fail
)

where ffmpeg >nul 2>nul
rem Terminal mở trước khi cài ffmpeg bằng winget chưa nhận PATH mới: bù thư mục Links của winget (không cần mở lại terminal).
if errorlevel 1 if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
where ffmpeg >nul 2>nul
if errorlevel 1 echo Lưu ý: chưa có ffmpeg nên tab Chỉnh sửa và lồng tiếng bị tắt ^(cài bằng: winget install Gyan.FFmpeg^).

rem whisper.cpp (nhận dạng giọng nói tại máy): tự tìm whisper-cli.exe ở \Tools\whisper\bin\Release cùng ổ với dự án,
rem hoặc đặt sẵn WHISPER_BIN. Không có thì dùng whisper-cli trong PATH (nếu có).
rem (17/10/2026) whisper.cpp TẮT HOÀN TOÀN, quy trình lấy lời gốc bằng AI (phụ đề có sẵn, Meta AI). Muốn bật lại: set "WHISPER_ENABLED=1" trước khi chạy.
if not defined WHISPER_BIN if exist "%~d0\Tools\whisper\bin\Release\whisper-cli.exe" set "WHISPER_BIN=%~d0\Tools\whisper\bin\Release\whisper-cli.exe"

rem Giọng VieNeu (tiếng Việt, mô hình AI chạy tại máy): tự tìm Python 3.12 riêng và mô hình ở \Tools\vieneu-spike cùng ổ với dự án,
rem hoặc đặt sẵn VIENEU_PYTHON và VIENEU_MODEL_DIR. Không có thì tiếng Việt dùng edge-tts (HoaiMy, NamMinh). Tắt hẳn: set "VIENEU=0"
if not defined VIENEU_PYTHON if exist "%~d0\Tools\vieneu-spike\venv\Scripts\python.exe" set "VIENEU_PYTHON=%~d0\Tools\vieneu-spike\venv\Scripts\python.exe"
if not defined VIENEU_MODEL_DIR if exist "%~d0\Tools\vieneu-spike\model\main\" set "VIENEU_MODEL_DIR=%~d0\Tools\vieneu-spike\model"

rem Cập nhật yt-dlp (tối đa một lần mỗi 24 giờ, không bao giờ chặn việc khởi động). Tắt: set "YTDLP_UPDATE=0"; ép ngay: set "YTDLP_UPDATE=now"
"%VPY%" tools\update_ytdlp.py

set "CHO_CONG=%PORT%"
call :mo_web
if not errorlevel 1 set "CHO_CONG=%PORT%,%WEB_PORT%"

rem Đợi các cổng sẵn sàng rồi mới mở MỘT tab (cổng API tự chuyển sang giao diện), tránh trang lỗi vì mở quá sớm.
if not defined NO_OPEN (
  start "" /b powershell -NoProfile -WindowStyle Hidden -Command "foreach ($p in %CHO_CONG%) { for ($i = 0; $i -lt 90; $i++) { try { (New-Object Net.Sockets.TcpClient('127.0.0.1', $p)).Close(); break } catch { Start-Sleep -Seconds 1 } } }; Start-Process 'http://127.0.0.1:%PORT%'"
)
echo API đang chạy tại http://127.0.0.1:%PORT% ^(tắt cả API lẫn giao diện: chạy stop-windows.bat; Ctrl + C ở đây chỉ dừng API^)
rem Sửa code backend thì server tự nạp lại, nhưng CHỈ KHI MÁY RẢNH (tools\chay_an_toan.py, 28/11/2026): --reload cũ khởi động lại ngay
rem và cắt cả quy trình / việc đăng đang chạy. Muốn nạp lại ngay như cũ: set "NAP_LAI=ngay" trước khi chạy.
if /i "%NAP_LAI%"=="ngay" (
  "%VPY%" -m uvicorn backend.dev:app --host 127.0.0.1 --port %PORT% --reload
) else (
  "%VPY%" tools\chay_an_toan.py --host 127.0.0.1 --port %PORT%
)
exit /b %errorlevel%

:mo_web
rem Mở giao diện autoreup-web ở cửa sổ riêng. Trả 0 = đang / sẽ chạy, 1 = không có. Không bao giờ chặn API: thiếu gì thì chỉ báo rồi đi tiếp
rem (npm install lần đầu cũng chạy trong cửa sổ riêng đó, vì lịch và việc đăng chỉ cần API).
setlocal
if defined NO_WEB (
  echo Giao diện web: bỏ qua ^(NO_WEB^).
  exit /b 1
)
if not exist "!AUTOREUP_WEB_DIR!\package.json" (
  echo Lưu ý: không thấy autoreup-web tại !AUTOREUP_WEB_DIR! nên chỉ chạy API ^(đặt AUTOREUP_WEB_DIR nếu để chỗ khác^).
  exit /b 1
)
"%VPY%" -c "import socket, sys; s = socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(('127.0.0.1', %WEB_PORT%)) == 0 else 1)"
if not errorlevel 1 (
  echo Giao diện web: cổng %WEB_PORT% đang được dùng, coi như đã chạy sẵn nên không mở thêm.
  exit /b 0
)
where npm >nul 2>nul
if errorlevel 1 (
  echo Lưu ý: chưa có Node.js nên chỉ chạy API ^(cài bằng: winget install OpenJS.NodeJS.LTS, rồi mở lại cửa sổ^).
  exit /b 1
)
set "LENH_WEB=npm run dev"
if not exist "!AUTOREUP_WEB_DIR!\node_modules\vite\" (
  echo Giao diện web: chạy lần đầu, đang npm install ở cửa sổ thu nhỏ ^(mất vài phút^).
  set "LENH_WEB=npm install && npm run dev"
)
rem NO_OPEN chỉ cho cửa sổ này: trình duyệt do phần trên mở, không để Vite mở thêm tab thứ hai. Lỗi thì cửa sổ dừng lại để đọc.
rem "title AutoReup Web" là dấu để stop-windows.bat tìm đúng cửa sổ (tools\dung_ca_hai.py, DAU_WEB): đổi thì đổi cả hai nơi.
set "NO_OPEN=1"
start "AutoReup Web" /min /d "!AUTOREUP_WEB_DIR!" cmd /c "title AutoReup Web& (!LENH_WEB!) || pause"
echo Giao diện web: http://127.0.0.1:%WEB_PORT% ^(chạy ở cửa sổ thu nhỏ dưới thanh tác vụ^)
exit /b 0

:find_python
rem Python phải từ 3.10 trở lên. Ưu tiên py launcher (bản Microsoft Store/python.exe giả thường không dùng được).
set "PY="
if defined PYTHON call :try "%PYTHON%"
if not defined PY if defined PYTHON call :try %PYTHON%
if not defined PY for %%V in (3.14 3.13 3.12 3.11 3.10) do if not defined PY call :try py -%%V
if not defined PY call :try py -3
if not defined PY call :try python
if not defined PY call :try python3
exit /b 0

:try
%* -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=%*"
exit /b 0

:fail
pause
exit /b 1
