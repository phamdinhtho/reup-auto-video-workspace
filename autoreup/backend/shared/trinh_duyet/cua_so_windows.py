"""Phần Win32 của trình duyệt dùng chung: đặt lại chỗ hiện ra của cửa sổ đang thu nhỏ. Không phải Windows thì không làm gì.

Chế độ thu nhỏ (`trinh_duyet_chung.thu_nho`) mở cửa sổ NGOÀI màn hình rồi thu nhỏ ngay, vì mở trong màn hình thì cửa sổ chớp lên một nhịp. Hệ quả: Windows
nhớ chỗ "bình thường" của nó là ngoài màn hình, người dùng bấm vào taskbar thì cửa sổ mở ra ở chỗ không thấy được. DevTools không sửa được (không nhận toạ độ
khi cửa sổ đang thu nhỏ) nên phải gọi SetWindowPlacement."""

import ctypes
import os

VI_TRI_HIEN = (60, 40)         # góc trên trái khi người dùng bấm taskbar, cùng chỗ với cửa sổ đăng nhập
_LOP_CUA_SO = "Chrome_WidgetWin"
_SW_SHOWMINNOACTIVE = 7        # vẫn thu nhỏ, không giành focus


def dua_ve_man_hinh(pid: int | None) -> int:
    """Mọi cửa sổ ĐANG THU NHỎ của tiến trình `pid` mà chỗ hiện ra nằm ngoài mọi màn hình: dời chỗ đó về `VI_TRI_HIEN`, giữ nguyên cỡ và vẫn thu nhỏ.
    Trả số cửa sổ đã dời. Cửa sổ đang mở hoặc đã có chỗ trong màn hình (người dùng tự xếp) không bị đụng."""
    if os.name != "nt" or not pid:
        return 0
    from ctypes import wintypes

    class ViTri(ctypes.Structure):        # WINDOWPLACEMENT
        _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                    ("ptMin", wintypes.POINT), ("ptMax", wintypes.POINT), ("rc", wintypes.RECT)]

    u = ctypes.WinDLL("user32", use_last_error=True)     # bản riêng: đặt argtypes không ảnh hưởng `ctypes.windll.user32` dùng ở chỗ khác
    kieu_duyet = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows.argtypes = (kieu_duyet, wintypes.LPARAM)
    u.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    u.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    for ham in (u.IsWindowVisible, u.IsIconic):
        ham.argtypes = (wintypes.HWND,)
    for ham in (u.GetWindowPlacement, u.SetWindowPlacement):
        ham.argtypes = (wintypes.HWND, ctypes.POINTER(ViTri))
    u.MonitorFromPoint.argtypes = (wintypes.POINT, wintypes.DWORD)
    u.MonitorFromPoint.restype = wintypes.HANDLE
    dem = 0

    def xet(hwnd, _):
        nonlocal dem
        chu = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(chu))
        if chu.value != pid or not u.IsWindowVisible(hwnd) or not u.IsIconic(hwnd):
            return True
        lop = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(hwnd, lop, 64)
        vt = ViTri()
        vt.length = ctypes.sizeof(ViTri)
        if not lop.value.startswith(_LOP_CUA_SO) or not u.GetWindowPlacement(hwnd, ctypes.byref(vt)):
            return True
        if u.MonitorFromPoint(wintypes.POINT(vt.rc.left + 80, vt.rc.top + 15), 0):     # thanh tiêu đề nằm trên một màn hình: thấy và kéo được
            return True
        rong, cao = vt.rc.right - vt.rc.left, vt.rc.bottom - vt.rc.top
        vt.rc.left, vt.rc.top = VI_TRI_HIEN
        vt.rc.right, vt.rc.bottom = vt.rc.left + rong, vt.rc.top + cao
        vt.flags, vt.showCmd = 0, _SW_SHOWMINNOACTIVE
        if u.SetWindowPlacement(hwnd, ctypes.byref(vt)):
            dem += 1
        return True

    u.EnumWindows(kieu_duyet(xet), 0)
    return dem
