"""MỘT trình duyệt (một hồ sơ) dùng chung cho mọi tính năng cần đăng nhập: DeepSeek, đăng YouTube / Facebook / TikTok.

Trước đây mỗi tính năng có hồ sơ riêng, nên mỗi cái một trình duyệt, mở khi cần rồi đóng. Edge/Chrome chỉ cho MỘT tiến trình
trên mỗi hồ sơ, vì vậy muốn dùng chung thì phải dùng chung cả hồ sơ: mỗi tính năng chỉ còn là một CỬA SỔ (target) của trình duyệt
chung, cookie chia theo trang web nên các trang không đụng nhau (mỗi trang một tài khoản).

Cách nối vào code cũ để ít phải sửa chỗ gọi: `chat_web._launch` / `_launch_plain` (các tính năng đều đi qua hai hàm này, rồi
`_shutdown`) gọi `mo_cua_so` / `mo_dang_nhap_thuong` ở đây khi `bat()`. `mo_cua_so` trả cặp (đối tượng giống tiến trình, đối tượng
giống DevTools) nhưng mọi lệnh đều bị giới hạn trong các cửa sổ của chính tính năng đó: `Browser.close` chỉ đóng cửa sổ của nó,
`Target.getTargets` chỉ thấy cửa sổ của nó, `Target.createTarget` luôn mở CỬA SỔ MỚI. Mỗi cửa sổ có kết nối DevTools riêng nên nhiều
tính năng chạy song song được (`_KhachDevTools` không an toàn khi dùng chung giữa các luồng).

Đăng nhập kiểu thường (Google/Apple/Facebook chặn trình duyệt có cổng gỡ lỗi): phải ĐÓNG trình duyệt chung rồi mở cửa sổ thường
không có cổng gỡ lỗi trên cùng hồ sơ (hai tiến trình không dùng chung một hồ sơ); trong lúc đó các tính năng khác báo lỗi
"đang đăng nhập", đóng cửa sổ đăng nhập xong thì tự mở lại trình duyệt chung ở lần dùng kế tiếp.

Trình duyệt chung sống sót khi server khởi động lại (là tiến trình độc lập): lần sau tìm `DevToolsActivePort` trong hồ sơ và kết nối
lại thay vì mở cái mới. Tắt server bình thường thì đóng nó. Mặc định TẮT; bật bằng `data/trinh_duyet.json` ({"chung": true})
hoặc `TRINH_DUYET_CHUNG=1`. Thêm `"hien": true` (hoặc `TRINH_DUYET_HIEN=1`) để người dùng THAO TÁC được: cửa sổ chính của trình duyệt hiện
bình thường trên màn hình (trang bắt đầu của Edge), các cửa sổ tính năng vốn ẩn (DeepSeek...) cũng hiện nhưng mở ở NỀN (`background`) để
không giành focus lúc người dùng đang gõ; cửa sổ tính năng vốn hiện (đăng bài) giữ nguyên. Hồ sơ chung: `data/login/chung/` (`TRINH_DUYET_CHUNG_DIR`)."""

import atexit
import json
import logging
import os
from pathlib import Path
import subprocess
import threading
import time
from urllib.parse import urlparse

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet

nhat_ky = logging.getLogger("autoreup.trinh_duyet")

TEN_FILE_CAU_HINH = "trinh_duyet.json"
AN_CUA_SO_NEO = (-32000, -32000)          # cửa sổ neo (about:blank) giữ trình duyệt sống khi mọi cửa sổ tính năng đã đóng
CHO_THOAT = 10                            # giây chờ trình duyệt thoát hẳn (nhả khoá hồ sơ) trước khi mở cửa sổ đăng nhập thường
SO_LAN_MO = 3
# Lệnh DevTools xoá dữ liệu CẢ HỒ SƠ: ở hồ sơ chung sẽ xoá luôn phiên đăng nhập YouTube/Facebook/... của mọi tính năng khác.
LENH_BI_CHAN = frozenset({"Storage.clearCookies", "Network.clearBrowserCookies"})
# Lỗi của các cửa sổ đang dùng khi đăng nhập kiểu thường đóng trình duyệt chung. Lỗi AI web #93 (25/11/2026): người dùng bấm "Đăng nhập lại ChatGPT" (qua Cloudflare)
# lúc Meta AI đang gắn nhãn cảm xúc, lượt đó báo câu trần "Cửa sổ trình duyệt đã đóng" và bị ghi như lỗi giao diện. Câu này có "đang mở cửa sổ đăng nhập"
# nên bảng lỗi AI web bỏ qua (`loi_ai_web._BO_QUA_CAU`): không phải lỗi của trang AI.
LY_DO_DANG_NHAP = ("Bị cắt ngang vì đang mở cửa sổ đăng nhập (đăng nhập kiểu thường phải đóng trình duyệt chung): đăng nhập xong rồi ĐÓNG cửa sổ đó, "
                   "việc này chạy lại được.")


class LoiTrinhDuyet(RuntimeError):
    """Không mở/dùng được trình duyệt chung (thông báo tiếng Việt, hiện thẳng cho người dùng)."""


def bat() -> bool:
    v = os.environ.get("TRINH_DUYET_CHUNG")
    if v in ("0", "1"):
        return v == "1"
    try:
        d = json.loads((THU_MUC_DU_LIEU / TEN_FILE_CAU_HINH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and d.get("chung") is True


def hien() -> bool:
    """Trình duyệt chung hiện trên màn hình để người dùng thao tác được (mặc định ẩn ngoài màn hình)."""
    v = os.environ.get("TRINH_DUYET_HIEN")
    if v in ("0", "1"):
        return v == "1"
    if os.environ.get("WEBCHAT_SHOW", "0") == "1":
        return True
    try:
        d = json.loads((THU_MUC_DU_LIEU / TEN_FILE_CAU_HINH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and d.get("hien") is True


def ho_so() -> Path:
    return Path(os.environ.get("TRINH_DUYET_CHUNG_DIR") or THU_MUC_DU_LIEU / "login" / "chung")


CUA_SO_TOI_THIEU = (640, 480)   # cửa sổ hiện cho người dùng không nhỏ hơn cỡ này (màn nhỏ thì 1/4 diện tích làm trang khó dùng)


def kich_thuoc_man_hinh() -> tuple:
    """(rộng, cao) vùng làm việc của màn hình chính (trừ thanh tác vụ). Không đọc được (không phải Windows, lỗi) thì 1920x1080."""
    try:
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):      # SPI_GETWORKAREA
            rong, cao = r.right - r.left, r.bottom - r.top
            if rong > 0 and cao > 0:
                return rong, cao
    except Exception:       # noqa: BLE001
        pass
    return 1920, 1080


def cua_so_mot_phan_tu() -> tuple:
    """Cỡ cửa sổ trình duyệt hiện cho người dùng xem hoặc đăng nhập: 1/4 DIỆN TÍCH màn hình = nửa rộng x nửa cao (không nhỏ hơn `CUA_SO_TOI_THIEU`, không lớn hơn màn hình).
    Chỉ dùng cho cửa sổ KHÔNG điều khiển layout trang (đăng nhập, cửa sổ đầu của trình duyệt chung, cửa sổ Grok để xem): cửa sổ tự động hoá đăng bài cần viewport đủ rộng
    (YouTube Studio thu gọn thanh bên khi hẹp, đã làm hỏng việc dò logo)."""
    rong, cao = kich_thuoc_man_hinh()
    return min(rong, max(CUA_SO_TOI_THIEU[0], rong // 2)), min(cao, max(CUA_SO_TOI_THIEU[1], cao // 2))


def chuoi_cua_so_mot_phan_tu() -> str:
    """`cua_so_mot_phan_tu()` dạng "rộng,cao" cho cờ `--window-size`."""
    return "%d,%d" % cua_so_mot_phan_tu()


def _kich_thuoc(size: str) -> tuple:
    try:
        r, c = (int(x) for x in str(size).split(","))
        return max(200, r), max(200, c)
    except (ValueError, TypeError):
        return 1280, 900


class _CdpPhamVi:
    """Giống `_KhachDevTools` nhưng chỉ thao tác trong các cửa sổ do chính nó mở (xem docstring module)."""

    def __init__(self, chung, ket_noi, an: bool, nen: bool = False, size: str = "900,760"):
        self._chung, self._c, self._an, self._nen = chung, ket_noi, an, nen
        self._size = _kich_thuoc(size)
        # Cửa sổ ĐẦU TIÊN do chính lệnh `Target.createTarget` đầu tiên của tính năng tạo (code cũ mở trình duyệt rồi tự tạo tab làm việc;
        # nếu ta mở sẵn một cửa sổ nữa thì mỗi lần dùng để lại một cửa sổ about:blank trống, nhìn thấy được ở chế độ hiện).
        self._cho_dau = True
        self._cua_so: list = []
        self._dong = False
        self._ly_do_dong = ""      # trình duyệt chung bị đóng vì một lý do người dùng cần biết (đăng nhập kiểu thường): lỗi của mọi lệnh sau đó nói lý do này
        self._khoa = threading.Lock()

    def call(self, method: str, params: dict | None = None, session: str | None = None, timeout: float = 30) -> dict:
        if self._dong:
            if self._ly_do_dong:
                raise LoiTrinhDuyet(self._ly_do_dong)
            raise RuntimeError("Cửa sổ trình duyệt đã đóng")
        try:
            return self._goi(method, params, session, timeout)
        except LoiTrinhDuyet:
            raise
        except Exception:
            if self._ly_do_dong:            # lệnh đang chạy dở lúc trình duyệt bị đóng (kết nối đứt): nói lý do thật thay vì lỗi kết nối
                raise LoiTrinhDuyet(self._ly_do_dong) from None
            raise

    def _goi(self, method: str, params: dict | None, session: str | None, timeout: float) -> dict:
        if method in LENH_BI_CHAN:
            raise RuntimeError(f"{method} bị chặn ở trình duyệt chung: sẽ xoá phiên đăng nhập của mọi tính năng khác")
        if method == "Browser.close":
            self.dong_cac_cua_so()
            return {}
        if method == "Target.createTarget":
            p = dict(params or {})
            p.setdefault("newWindow", True)   # tab mới chen vào cửa sổ của tính năng khác là sai: mỗi tính năng một cửa sổ riêng
            if self._cho_dau:                 # cửa sổ đầu: áp cỡ / vị trí ẩn / mở ở nền theo cách mở trình duyệt
                p.setdefault("width", self._size[0])
                p.setdefault("height", self._size[1])
                if self._an:
                    p.setdefault("left", AN_CUA_SO_NEO[0])
                    p.setdefault("top", AN_CUA_SO_NEO[1])
                if self._nen:
                    p.setdefault("background", True)   # cửa sổ hiện nhưng không giành focus (người dùng có thể đang gõ ở cửa sổ khác)
            kq = self._c.call(method, p, session, timeout)
            with self._khoa:
                self._cua_so.append(kq.get("targetId"))
                self._cho_dau = False
            return kq
        if method == "Target.getTargets":
            if self._cho_dau:                 # người gọi đòi xem cửa sổ trước khi tự tạo: tạo cửa sổ đầu cho họ
                self.mo_cua_so_dau("about:blank")
            kq = self._c.call(method, params, session, timeout)
            with self._khoa:
                cua_so = set(self._cua_so)
            kq["targetInfos"] = [t for t in kq.get("targetInfos") or [] if t.get("targetId") in cua_so]
            return kq
        return self._c.call(method, params, session, timeout)

    def xoa_su_kien(self, method: str | None = None) -> None:
        self._c.xoa_su_kien(method)

    def cho_su_kien(self, method: str, timeout: float = 8.0) -> dict | None:
        """Như `_KhachDevTools.cho_su_kien` (kết nối chung giữ sự kiện của mọi cửa sổ; người gọi chỉ chờ đúng `method` ngay sau thao tác của mình)."""
        return self._c.cho_su_kien(method, timeout)

    def lay_su_kien(self, tien_to: str) -> list:
        """Như `_KhachDevTools.lay_su_kien` (người gọi tự lọc theo `sessionId` của tab mình)."""
        return self._c.lay_su_kien(tien_to)

    def mo_cua_so_dau(self, url: str) -> str:
        return self.call("Target.createTarget", {"url": url or "about:blank"})["targetId"]

    def con_song(self) -> bool:
        """Còn ít nhất một cửa sổ của tính năng này (người dùng có thể đã đóng tay, hoặc trình duyệt đã chết)?"""
        if self._dong:
            return False
        with self._khoa:
            cua_so = list(self._cua_so)
            cho_dau = self._cho_dau
        if not cua_so:
            return cho_dau      # chưa tạo cửa sổ nào vì tính năng chưa kịp gọi createTarget: coi là còn sống
        try:
            con = {t.get("targetId") for t in self._c.call("Target.getTargets", timeout=3).get("targetInfos") or []}
        except Exception:
            return False
        return any(t in con for t in cua_so)

    def dong_cac_cua_so(self) -> None:
        """Đóng cửa sổ của tính năng này, KHÔNG đóng trình duyệt. Dùng kết nối MỚI vì kết nối của cửa sổ có thể đang bận chờ
        lệnh ở luồng khác (đồng hồ canh, nút Dừng) và `_KhachDevTools` không an toàn khi hai luồng cùng đọc."""
        with self._khoa:
            cua_so, self._cua_so = list(self._cua_so), []
        if not cua_so:
            return
        url = self._chung._url_dieu_khien()
        if not url:
            return
        try:
            tam = dieu_khien_trinh_duyet._KhachDevTools(url)
        except Exception:
            return
        try:
            for t in cua_so:
                try:
                    tam.call("Target.closeTarget", {"targetId": t}, timeout=5)
                except Exception:
                    pass
        finally:
            tam.close()

    def close(self) -> None:
        if self._dong:
            return
        self.dong_cac_cua_so()
        self._dong = True
        self._c.close()   # luồng khác đang chờ lệnh trên kết nối này sẽ nhận lỗi ngay thay vì treo
        self._chung._bo(self)


class _TienTrinhCuaSo:
    """Giả `subprocess.Popen` đủ dùng cho `chat_web._shutdown` và các vòng `proc.poll()`: một cửa sổ của trình duyệt chung."""

    pid = None
    returncode = None

    def __init__(self, cdp: _CdpPhamVi):
        self._cdp = cdp

    def poll(self):
        return None if self._cdp.con_song() else 0

    def wait(self, timeout=None):
        han = None if timeout is None else time.time() + timeout
        while self.poll() is None:
            if han is not None and time.time() >= han:
                raise subprocess.TimeoutExpired("cua-so-trinh-duyet-chung", timeout)
            time.sleep(0.1)
        return 0

    def terminate(self) -> None:
        self._cdp.close()

    kill = terminate


class TrinhDuyetChung:
    def __init__(self):
        self._khoa = threading.RLock()
        self._tien_trinh = None
        self._thuong = None
        self._cac_cua_so: set = set()

    # ---- hồ sơ / cổng điều khiển
    def _url_dieu_khien(self) -> str | None:
        try:
            dong = (ho_so() / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()
        except OSError:
            return None
        return f"ws://127.0.0.1:{dong[0]}{dong[1]}" if len(dong) >= 2 and dong[0].isdigit() else None

    def _xoa_tep_cong(self) -> None:
        try:
            (ho_so() / "DevToolsActivePort").unlink()
        except OSError:
            pass

    def _bo(self, cdp) -> None:
        self._cac_cua_so.discard(cdp)

    # ---- mở / nối lại trình duyệt
    def _co_dang_nhap_thuong(self) -> None:
        t = self._thuong
        if t is not None:
            if t.poll() is None:
                raise LoiTrinhDuyet("Đang có cửa sổ đăng nhập mở: hãy đăng nhập xong rồi ĐÓNG cửa sổ đó, sau đó thử lại.")
            self._thuong = None

    def _mo(self) -> None:
        exe = dieu_khien_trinh_duyet.tim_trinh_duyet()
        if not exe:
            raise LoiTrinhDuyet("Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).")
        thu_muc = ho_so()
        thu_muc.mkdir(parents=True, exist_ok=True)
        hien_cua_so = hien()
        co = ["--no-first-run", "--no-default-browser-check", "--lang=vi", f"--window-size={chuoi_cua_so_mot_phan_tu() if hien_cua_so else '800,600'}", "--remote-debugging-port=0",
              f"--user-data-dir={thu_muc}", "--mute-audio",
              # cửa sổ ngoài màn hình / bị che không được giảm tốc (nếu không trang không dựng chữ, hẹn giờ chậm)
              "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows",
              "--disable-renderer-backgrounding", "--disable-background-timer-throttling"]
        if not hien_cua_so:
            co.append(f"--window-position={AN_CUA_SO_NEO[0]},{AN_CUA_SO_NEO[1]}")
        loi_cuoi = None
        for lan in range(SO_LAN_MO):
            self._xoa_tep_cong()
            # Hiện cho người dùng: không truyền URL để Edge mở trang bắt đầu; ẩn: about:blank ngoài màn hình
            tien_trinh = subprocess.Popen([exe, *co] + ([] if hien_cua_so else ["about:blank"]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                dieu_khien_trinh_duyet._doc_cong_dieu_khien(thu_muc, tien_trinh)
                self._tien_trinh = tien_trinh
                return
            except Exception as loi:   # noqa: BLE001
                # Thoát ngay thường là hồ sơ còn bị tiến trình cũ giữ khoá (vừa đóng cửa sổ đăng nhập): chờ chút rồi thử lại
                loi_cuoi = loi
                try:
                    tien_trinh.kill()
                except Exception:
                    pass
                time.sleep(1.5)
        raise LoiTrinhDuyet(f"Không mở được trình duyệt chung ({loi_cuoi}).")

    def _ket_noi(self):
        """Kết nối DevTools MỚI tới trình duyệt chung; mở (hoặc nối lại cái đang chạy) nếu cần. Gọi khi đang giữ `_khoa`."""
        url = self._url_dieu_khien()
        if url:
            try:
                return dieu_khien_trinh_duyet._KhachDevTools(url)
            except Exception:
                self._xoa_tep_cong()   # tệp cổng cũ của lần chạy trước, trình duyệt đã chết
        self._mo()
        url = self._url_dieu_khien()
        if not url:
            raise LoiTrinhDuyet("Trình duyệt chung không mở được cổng điều khiển.")
        try:
            return dieu_khien_trinh_duyet._KhachDevTools(url)
        except Exception as loi:   # noqa: BLE001
            raise LoiTrinhDuyet(f"Không kết nối được trình duyệt chung ({type(loi).__name__}).") from None

    def mo_cua_so(self, url: str = "about:blank", size: str = "900,760", an: bool = False):
        """Mở MỘT cửa sổ mới trong trình duyệt chung. Trả (giả-tiến-trình, giả-DevTools) như `chat_web._launch`."""
        with self._khoa:
            self._co_dang_nhap_thuong()
            ket_noi = self._ket_noi()
        hien_ra = hien()
        cdp = _CdpPhamVi(self, ket_noi, an and not hien_ra, nen=an and hien_ra, size=size)
        try:
            if url and url != "about:blank":   # có địa chỉ thật thì mở ngay; about:blank thì chờ lệnh tạo cửa sổ của chính tính năng
                cdp.mo_cua_so_dau(url)
        except Exception:
            cdp.close()
            raise
        self._cac_cua_so.add(cdp)
        return _TienTrinhCuaSo(cdp), cdp

    def mo_dang_nhap_thuong(self, url: str, size: str | None = None):
        """Cửa sổ đăng nhập KHÔNG có cổng gỡ lỗi (Google/Apple/Facebook chặn nếu có): đóng trình duyệt chung rồi mở một
        trình duyệt thường trên cùng hồ sơ. Trả `Popen`; người gọi chờ `poll()` tới khi người dùng đóng cửa sổ. Không truyền `size` thì 1/4 màn hình."""
        size = size or chuoi_cua_so_mot_phan_tu()
        exe = dieu_khien_trinh_duyet.tim_trinh_duyet()
        if not exe:
            raise LoiTrinhDuyet("Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).")
        with self._khoa:
            self._co_dang_nhap_thuong()
            self._dong_het_khong_khoa(LY_DO_DANG_NHAP)
            thu_muc = ho_so()
            thu_muc.mkdir(parents=True, exist_ok=True)
            co = ["--no-first-run", "--no-default-browser-check", "--lang=vi", f"--window-size={size}", "--window-position=60,40", f"--user-data-dir={thu_muc}"]
            self._thuong = subprocess.Popen([exe, *co, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return self._thuong

    # ---- đóng
    def _dong_het_khong_khoa(self, ly_do: str = "") -> None:
        """Đóng trình duyệt chung. `ly_do`: gắn vào mọi cửa sổ đang mở TRƯỚC khi đóng, để lệnh đang chạy dở lẫn lệnh gửi sau đó báo đúng lý do (`LoiTrinhDuyet`)."""
        if ly_do:
            for cdp in list(self._cac_cua_so):
                cdp._ly_do_dong = ly_do
        url = self._url_dieu_khien()
        if url:
            try:
                tam = dieu_khien_trinh_duyet._KhachDevTools(url)
                try:
                    tam.call("Browser.close", timeout=3)
                except Exception:
                    pass
                tam.close()
            except Exception:
                pass
        tien_trinh, self._tien_trinh = self._tien_trinh, None
        if tien_trinh is not None:
            try:
                tien_trinh.wait(timeout=CHO_THOAT)
            except Exception:
                try:
                    tien_trinh.kill()
                except Exception:
                    pass
        # Trình duyệt do lần chạy trước mở (không có Popen): chờ cổng điều khiển biến mất rồi mới coi là đã đóng
        han = time.time() + CHO_THOAT
        while self._url_dieu_khien() and time.time() < han:
            try:
                dieu_khien_trinh_duyet._KhachDevTools(self._url_dieu_khien()).close()
            except Exception:
                break
            time.sleep(0.3)
        self._xoa_tep_cong()
        for cdp in list(self._cac_cua_so):
            cdp._dong = True
            try:
                cdp._c.close()
            except Exception:
                pass
        self._cac_cua_so.clear()

    def dong_het(self) -> None:
        """Đóng trình duyệt chung và mọi cửa sổ (tắt server, hoặc trước khi mở cửa sổ đăng nhập thường)."""
        with self._khoa:
            self._dong_het_khong_khoa()
            t, self._thuong = self._thuong, None
            if t is not None and t.poll() is None:
                try:
                    t.terminate()
                except Exception:
                    pass

    def khoi_dong(self) -> None:
        """Mở sẵn (hoặc nối lại) trình duyệt chung lúc server khởi động để lần dùng đầu không phải chờ. Lỗi chỉ ghi log."""
        if not bat():
            return
        try:
            with self._khoa:
                self._co_dang_nhap_thuong()
                self._ket_noi().close()
        except Exception as loi:   # noqa: BLE001
            nhat_ky.warning("Chưa mở sẵn được trình duyệt chung: %s", loi)

    def liet_ke_cua_so(self) -> list:
        """Mọi cửa sổ/tab đang mở trong trình duyệt chung: {"owner": "autoreup" (cửa sổ của một tính năng) | "other" (cửa sổ chính, tab người dùng
        tự mở), "host"}. CHỈ tên miền: không trả URL (đường dẫn chứa mã cuộc trò chuyện...) hay tiêu đề (có thể là tên cuộc trò chuyện)."""
        url = self._url_dieu_khien()
        if not url:
            return []
        try:
            tam = dieu_khien_trinh_duyet._KhachDevTools(url)
        except Exception:
            return []
        try:
            targets = tam.call("Target.getTargets", timeout=5).get("targetInfos") or []
        except Exception:
            return []
        finally:
            tam.close()
        cua_ta = {t for cdp in list(self._cac_cua_so) for t in list(cdp._cua_so)}
        ra = []
        for t in targets:
            if t.get("type") != "page":
                continue
            dia_chi = t.get("url") or ""
            phan = urlparse(dia_chi)
            if phan.scheme in ("http", "https") and phan.hostname:
                ten_mien = phan.hostname
            elif phan.scheme and phan.hostname:
                ten_mien = f"{phan.scheme}://{phan.hostname}"      # trang nội bộ: edge://newtab
            else:
                ten_mien = dia_chi[:30] or "(trống)"                # about:blank...
            ra.append({"owner": "autoreup" if t.get("targetId") in cua_ta else "other", "host": ten_mien})
        return ra

    def trang_thai(self) -> dict:
        return {"enabled": bat(), "visible": hien(), "profile": ho_so().name, "running": self._url_dieu_khien() is not None,
                "windows": self.liet_ke_cua_so(), "login_window": self._thuong is not None and self._thuong.poll() is None}


chung = TrinhDuyetChung()
mo_cua_so = chung.mo_cua_so
mo_dang_nhap_thuong = chung.mo_dang_nhap_thuong
dong_het = chung.dong_het
khoi_dong = chung.khoi_dong
trang_thai = chung.trang_thai
atexit.register(lambda: chung.dong_het() if bat() else None)
