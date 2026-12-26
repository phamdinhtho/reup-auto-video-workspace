"""Tắt cả API lẫn giao diện web do run-windows.bat mở (12/12/2026). Gọi từ stop-windows.bat.

1. API: hỏi `GET /api/he-thong/ban` trước, đang có việc (dựng video, đăng bài...) thì liệt kê và hỏi lại, mặc định KHÔNG tắt. Dừng ÊM bằng file báo dừng
   mà bộ canh `chay_an_toan.py` đọc mỗi nhịp (`file_dung`): uvicorn chạy đủ bước tắt của lifespan, không giết ngang.
2. Giao diện web: tìm tiến trình đang giữ cổng WEB_PORT, CHỈ tắt khi đúng là Vite của autoreup-web (5173 là cổng mặc định của mọi project Vite).
   Cửa sổ do run-windows.bat mở thì đóng cả cửa sổ; người dùng tự gõ `npm run dev` thì chỉ tắt Vite, giữ lại terminal của họ.

Biến môi trường: PORT, WEB_PORT, AUTOREUP_WEB_DIR (như run-windows.bat). Chỉ dùng thư viện chuẩn."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

from chay_an_toan import GOC, file_dung, hoi_ban

DAU_WEB = "title AutoReup Web"     # có trong dòng lệnh của cửa sổ web mà run-windows.bat mở (tiêu đề cửa sổ thì npm đổi mất nên không dùng được)
CHO_NHAN = 20.0                    # giây chờ bộ canh nhận file báo dừng (một nhịp 1,5 giây, có thể đang kẹt ở lần hỏi máy bận tối đa 10 giây)
CHO_TAT = 60.0                     # giây chờ API tắt hẳn (bộ canh tự buộc dừng sau 45 giây)


def cong_mo(cong: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", cong)) == 0


def dong_y_tat(cong: int) -> bool:
    """Máy rảnh thì True; đang bận hoặc không hỏi được thì người dùng phải gõ c."""
    ban, viec = hoi_ban(f"http://127.0.0.1:{cong}/api/he-thong/ban")
    if ban is False:
        return True
    print("AutoReup đang làm việc, tắt bây giờ sẽ cắt ngang:" if ban else "Không biết AutoReup có đang làm việc không:")
    for v in viec:
        print(f"  - {v}")
    try:
        return input("Vẫn tắt? (c = có, Enter = không): ").strip().lower() in ("c", "có", "co", "y", "yes")
    except EOFError:
        return False


def tat_api(cong: int) -> bool:
    dang_mo = cong_mo(cong)
    co = file_dung(cong)
    co.write_text("", encoding="utf-8")
    han = time.time() + (CHO_NHAN if dang_mo else 4)          # cổng đóng mà bộ canh vẫn mở (server chết vì lỗi cú pháp): vẫn báo để nó thoát
    while co.exists():
        if time.time() > han:
            co.unlink(missing_ok=True)
            if not dang_mo:
                print(f"API: không chạy ở cổng {cong}.")
                return True
            print(f"API: cổng {cong} đang mở nhưng không do run-windows.bat chạy qua bộ canh (NAP_LAI=ngay, chạy tay, hay chương trình khác). Bấm Ctrl+C ở cửa sổ của nó.")
            return False
        time.sleep(0.3)
    print("API: đang dừng êm...")
    han = time.time() + CHO_TAT
    while cong_mo(cong):
        if time.time() > han:
            print(f"API: quá {int(CHO_TAT)} giây mà cổng {cong} vẫn mở. Đóng cửa sổ run-windows.bat bằng tay.")
            return False
        time.sleep(0.5)
    print("API: đã tắt.")
    return True


def tien_trinh(cong: int) -> tuple:
    """(pid đang nghe cổng hoặc None, mọi tiến trình của máy)."""
    lenh = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
            f"$l = (Get-NetTCPConnection -State Listen -LocalPort {cong} -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess; "
            "@{pid = $l; ds = @(Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId, Name, CommandLine)} | ConvertTo-Json -Depth 3 -Compress")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", lenh], capture_output=True, encoding="utf-8", errors="replace", timeout=60)
    d = json.loads(r.stdout)
    return d["pid"], d["ds"]


def chon_de_tat(ds: list, pid: int, thu_muc_web: str) -> int | None:
    """Tiến trình cần tắt: cửa sổ do run-windows.bat mở, không thì chính Vite của autoreup-web; None = cổng thuộc chương trình khác, không đụng."""
    theo_pid = {p["ProcessId"]: p for p in ds}
    lenh = lambda p: (p.get("CommandLine") or "").lower()
    p, da_qua = theo_pid.get(pid), set()
    while p and p["ProcessId"] not in da_qua:
        da_qua.add(p["ProcessId"])
        if (p.get("Name") or "").lower() == "cmd.exe" and DAU_WEB.lower() in lenh(p):
            return p["ProcessId"]
        p = theo_pid.get(p.get("ParentProcessId"))
    nghe = theo_pid.get(pid)
    goc = os.path.normpath(thu_muc_web).lower() + "\\node_modules\\"
    return pid if nghe and "vite" in lenh(nghe) and goc in lenh(nghe) else None


def tat_web(cong: int, thu_muc_web: str) -> bool:
    if not cong_mo(cong):
        print(f"Giao diện web: không chạy ở cổng {cong}.")
        return True
    pid, ds = tien_trinh(cong)
    can_tat = chon_de_tat(ds, pid, thu_muc_web) if pid else None
    if not can_tat:
        print(f"Giao diện web: cổng {cong} đang do chương trình khác giữ (PID {pid}), không tắt.")
        return False
    subprocess.run(["taskkill", "/PID", str(can_tat), "/T", "/F"], capture_output=True)
    for _ in range(20):
        if not cong_mo(cong):
            print("Giao diện web: đã tắt.")
            return True
        time.sleep(0.3)
    print(f"Giao diện web: chưa tắt được (PID {can_tat}). Đóng cửa sổ npm run dev bằng tay.")
    return False


def main() -> int:
    api, web = int(os.environ.get("PORT") or 8000), int(os.environ.get("WEB_PORT") or 5173)
    thu_muc_web = os.environ.get("AUTOREUP_WEB_DIR") or str(Path(GOC).parent / "autoreup-web")
    if cong_mo(api) and not dong_y_tat(api):
        print("Không tắt gì cả.")
        return 1
    xong_api = tat_api(api)
    return 0 if tat_web(web, thu_muc_web) and xong_api else 1


if __name__ == "__main__":
    sys.exit(main())
