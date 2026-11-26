@echo off
rem Chạy giao diện React autoreup-web trên Windows.
rem   run-windows.bat                           http://127.0.0.1:5173, gọi API AutoReup ở http://127.0.0.1:8000
rem   set "AUTOREUP_API=http://127.0.0.1:8765" && run-windows.bat     trỏ vào bản AutoReup khác (ví dụ bản cách ly để thử)
rem   set "WEB_PORT=5180" && run-windows.bat                          đổi cổng giao diện
rem   set "AUTOREUP_READONLY=1" && run-windows.bat                    chế độ CHỈ ĐỌC: chặn mọi thao tác ghi (để xem / chụp an toàn)
rem   set "NO_OPEN=1" && run-windows.bat                              không tự mở trình duyệt
rem AutoReup (backend) phải đang chạy: chạy run-windows.bat trong thư mục autoreup trước.
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

where node >nul 2>nul
if errorlevel 1 (
  echo Chưa có Node.js 20 trở lên. Cài bằng: winget install OpenJS.NodeJS.LTS  rồi mở lại terminal.
  goto :fail
)

if not exist "node_modules\" (
  echo Đang cài thư viện lần đầu ^(npm install^)...
  call npm install --no-audit --no-fund
  if errorlevel 1 (
    echo Cài thư viện thất bại ^(xem lỗi phía trên^).
    goto :fail
  )
)

if not defined WEB_PORT set "WEB_PORT=5173"
if not defined AUTOREUP_API set "AUTOREUP_API=http://127.0.0.1:8000"
echo AutoReup Web: http://127.0.0.1:!WEB_PORT!  ^(API: !AUTOREUP_API!^)
if not defined NO_OPEN start "" "http://127.0.0.1:!WEB_PORT!"
call npx vite
goto :eof

:fail
echo.
pause
exit /b 1
