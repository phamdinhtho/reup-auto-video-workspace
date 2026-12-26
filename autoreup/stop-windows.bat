@echo off
rem Tắt cả hai server do run-windows.bat mở: API (dừng êm) và giao diện web autoreup-web. Bấm đúp vào file là được.
rem API đang có việc (dựng video, đăng bài...) thì liệt kê và hỏi lại trước khi tắt. Chi tiết: tools\dung_ca_hai.py
rem   stop-windows.bat                                   (cổng 8000 và 5173)
rem   set "PORT=9000" && stop-windows.bat     nếu lúc chạy đã đổi cổng (WEB_PORT tương tự)
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo Chưa có .venv: AutoReup chưa từng chạy bằng run-windows.bat ở thư mục này.
  goto :fail
)
"%VPY%" tools\dung_ca_hai.py
if errorlevel 1 goto :fail
rem Giữ cửa sổ vài giây để đọc kết quả khi bấm đúp
"%VPY%" -c "import time; time.sleep(3)"
exit /b 0

:fail
pause
exit /b 1
