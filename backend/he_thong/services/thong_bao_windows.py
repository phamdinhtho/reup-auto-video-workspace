"""Thông báo của Windows khi "Cần chú ý" có mục MỚI (27/11/2026, mục D của kế hoạch nâng cấp; người dùng: "ok, làm theo thứ tự đề xuất").

Vì sao: lỗi của dây chuyền (AI mất phiên, việc lịch lỗi, thành phẩm kẹt...) chỉ thấy khi mở giao diện. Luồng nền `start` cứ `NHIP` giây đọc đúng danh
sách "Cần chú ý" của Tổng quan (`chu_y.chup_trang_thai`), mục mức lỗi / cảnh báo nào CHƯA từng báo thì hiện MỘT thông báo (nhiều mục mới cùng lúc gộp
một thông báo); bấm vào thông báo mở giao diện AutoReup. Không dùng dịch vụ ngoài: toast của Windows qua PowerShell (WinRT), chữ đi qua biến môi
trường và được thoát XML trong PowerShell, không bao giờ ghép vào mã lệnh.

- Một mục đã báo thì không báo lại khi nó còn đó; biến mất quá `NHAC_LAI` giây rồi quay lại thì báo lại (mục chập chờn không báo dồn dập).
- Tắt: công tắc ở trang AI & hệ thống (`data/thong_bao.json` `bat`) hoặc `THONG_BAO_WINDOWS=0` (tắt hẳn luồng nền). Máy không phải Windows thì không làm gì.
- Nguồn thông báo hiện tên "Windows PowerShell" (mượn mã ứng dụng của PowerShell để Windows cho hiện toast mà không phải đăng ký ứng dụng riêng).
"""

import base64
import logging
import os
import subprocess
import threading
import time
from urllib.parse import urlsplit

from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

log = logging.getLogger(__name__)

FILE = THU_MUC_DU_LIEU / "thong_bao.json"
NOI_DUNG = "trạng thái thông báo Windows"
NHIP = 120                   # giây giữa hai lần xem "Cần chú ý"
LAN_DAU = 90                 # giây sau khi server khởi động mới xem lần đầu (để các bộ khác nạp xong)
NHAC_LAI = 6 * 3600          # mục biến mất lâu hơn thế rồi quay lại thì báo lại
MUC_BAO = ("error", "warn")  # = chu_y.LOI, chu_y.CANH_BAO; mục "info" (dây chuyền tự gỡ) không báo
HIEN_TOI_DA = 3              # số tiêu đề nêu trong một thông báo gộp
GIAO_DIEN_MAC_DINH = "http://127.0.0.1:5173"

# Mã PowerShell CỐ ĐỊNH (chỉ ASCII): chữ lấy từ biến môi trường TB_*, thoát XML bằng SecurityElement.Escape.
_PS = r"""
$ErrorActionPreference = 'Stop'
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$t = [System.Security.SecurityElement]::Escape($env:TB_TIEU_DE)
$n = [System.Security.SecurityElement]::Escape($env:TB_NOI_DUNG)
$m = [System.Security.SecurityElement]::Escape($env:TB_MO)
$x = "<toast activationType=`"protocol`" launch=`"$m`"><visual><binding template=`"ToastGeneric`"><text>$t</text><text>$n</text></binding></visual></toast>"
$d = New-Object Windows.Data.Xml.Dom.XmlDocument
$d.LoadXml($x)
$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show([Windows.UI.Notifications.ToastNotification]::new($d))
"""
_MA_LENH = base64.b64encode(_PS.encode("utf-16-le")).decode("ascii")

_lock = threading.Lock()
_da_bat_luong = False


def ho_tro() -> bool:
    return os.name == "nt"


def _doc() -> dict:
    st = doc_json(FILE, NOI_DUNG) or {}
    return {"bat": st.get("bat", True) is not False, "da_bao": st.get("da_bao") or {}, "lan_cuoi": st.get("lan_cuoi")}


def _ghi(st: dict) -> None:
    ghi_json(FILE, {"version": 1, **st}, NOI_DUNG)


def bat() -> bool:
    return os.environ.get("THONG_BAO_WINDOWS", "1") != "0" and _doc()["bat"]


def trang_thai() -> dict:
    st = _doc()
    return {"bat": st["bat"], "tat_bang_bien": os.environ.get("THONG_BAO_WINDOWS", "1") == "0", "ho_tro": ho_tro(), "nhip": NHIP,
            "dang_theo_doi": len(st["da_bao"]), "lan_cuoi": st["lan_cuoi"]}


def dat_bat(on: bool) -> dict:
    with _lock:
        st = _doc()
        st["bat"] = bool(on)
        _ghi(st)
    return trang_thai()


def _dia_chi_mo() -> str:
    """Địa chỉ giao diện (cùng quy tắc với `backend/dev.py`: chỉ http(s) tới máy này)."""
    url = (os.environ.get("AUTOREUP_WEB_URL") or GIAO_DIEN_MAC_DINH).strip().rstrip("/")
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or p.hostname not in ("127.0.0.1", "localhost") or p.username or p.password:
        return GIAO_DIEN_MAC_DINH + "/"
    return url + "/"


def chon_moi(cac_muc: list, da_bao: dict, bay_gio: float) -> tuple[list, dict, bool]:
    """(mục mới cần báo, sổ đã báo sau lần này, sổ có đổi không). Sổ: {khoá: {"luc": lúc báo, "mat": lúc biến mất | None}}."""
    so = {k: dict(v) for k, v in (da_bao or {}).items() if isinstance(v, dict)}
    doi = False
    hien = {m["key"]: m for m in cac_muc or [] if m.get("level") in MUC_BAO and m.get("key")}
    moi = []
    for k, m in hien.items():
        if k not in so:
            moi.append(m)
            so[k] = {"luc": bay_gio, "mat": None}
            doi = True
        elif so[k].get("mat"):
            so[k]["mat"] = None                              # quay lại trước NHAC_LAI: không báo lại
            doi = True
    for k in list(so):
        if k in hien:
            continue
        if not so[k].get("mat"):
            so[k]["mat"] = bay_gio
            doi = True
        elif bay_gio - so[k]["mat"] > NHAC_LAI:
            del so[k]
            doi = True
    return moi, so, doi


def soan(moi: list) -> tuple[str, str]:
    """(tiêu đề, nội dung) của MỘT thông báo cho các mục mới."""
    if len(moi) == 1:
        m = moi[0]
        return f"AutoReup · {m.get('title') or 'Việc cần chú ý mới'}"[:120], " ".join(str(m.get("detail") or "").split())[:240]
    ten = [str(m.get("title") or "") for m in moi[:HIEN_TOI_DA]]
    them = f" và {len(moi) - HIEN_TOI_DA} việc khác" if len(moi) > HIEN_TOI_DA else ""
    loi = sum(1 for m in moi if m.get("level") == "error")
    return f"AutoReup · {len(moi)} việc cần chú ý mới" + (f" ({loi} lỗi)" if loi else ""), ("; ".join(ten) + them + ".")[:240]


def _hien(tieu_de: str, noi_dung: str, mo: str) -> tuple[bool, str]:
    """Hiện một toast; (thành công, lỗi). Không bao giờ ném lỗi."""
    if not ho_tro():
        return False, "Chỉ hỗ trợ Windows."
    env = {**os.environ, "TB_TIEU_DE": tieu_de, "TB_NOI_DUNG": noi_dung, "TB_MO": mo}
    lenh = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", _MA_LENH]
    try:
        r = subprocess.run(lenh, env=env, capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"Không chạy được PowerShell ({type(e).__name__})."
    if r.returncode != 0:
        loi = " ".join((r.stderr or b"").decode("utf-8", "replace").split())
        return False, f"PowerShell báo lỗi: {loi[:200]}" if loi else f"PowerShell thoát mã {r.returncode}."
    return True, ""


def mot_vong(bay_gio: float | None = None, chup=None, hien=None) -> dict:
    """Xem "Cần chú ý" một lần, báo mục mới. `chup` / `hien` thay được để test. Trả {moi, ok, loi} hoặc {bo_qua}."""
    if not bat():
        return {"bo_qua": "tat"}
    bay_gio = time.time() if bay_gio is None else bay_gio
    if chup is None:
        from backend.he_thong.services import chu_y           # nhập muộn: chu_y kéo theo Kho, quy trình...
        chup = chu_y.chup_trang_thai
    cac_muc = (chup() or {}).get("entries") or []
    with _lock:
        st = _doc()
        moi, so, doi = chon_moi(cac_muc, st["da_bao"], bay_gio)
        kq = {"moi": len(moi)}
        if moi:
            tieu_de, noi_dung = soan(moi)
            ok, loi = (hien or _hien)(tieu_de, noi_dung, _dia_chi_mo())
            st["lan_cuoi"] = {"luc": bay_gio, "tieu_de": tieu_de, "so": len(moi), "ok": ok, "loi": loi}
            kq.update(ok=ok, loi=loi)
        if doi or moi:
            st["da_bao"] = so
            _ghi(st)
    return kq


def gui_thu() -> dict:
    """Nút "Gửi thông báo thử": không đụng sổ đã báo."""
    ok, loi = _hien("AutoReup · Thông báo thử", "Thông báo của Windows đang hoạt động. Khi có việc cần chú ý mới, AutoReup sẽ báo ở đây; bấm vào để mở giao diện.",
                    _dia_chi_mo())
    return {"ok": ok, "loi": loi}


def hien_ngay(tieu_de: str, noi_dung: str) -> tuple[bool, str]:
    """Hiện một thông báo cho module khác (bản tin buổi sáng); tôn trọng công tắc: tắt thì không hiện, trả (False, "tắt")."""
    if not bat():
        return False, "tắt"
    return _hien(tieu_de[:120], noi_dung[:240], _dia_chi_mo())


def _vong() -> None:
    time.sleep(LAN_DAU)
    while True:
        try:
            mot_vong()
        except Exception:
            log.exception("Thông báo Windows: lỗi khi xem Cần chú ý")
        time.sleep(NHIP)


def start() -> None:
    """Gọi trong `lifespan`. `THONG_BAO_WINDOWS=0` hoặc máy không phải Windows thì không bật luồng."""
    global _da_bat_luong
    if _da_bat_luong or not ho_tro() or os.environ.get("THONG_BAO_WINDOWS", "1") == "0":
        return
    _da_bat_luong = True
    threading.Thread(target=_vong, name="thong-bao-windows", daemon=True).start()
