"""Mã tải tạm: đăng ký URL do kết quả phân tích sinh ra để phát lại qua /api/download."""

from collections import OrderedDict
import os
import re
import threading
import time
import uuid

from fastapi import HTTPException
import yt_dlp
from yt_dlp.networking import Request

from backend.shared.constants.cau_hinh import CHUOI_DAI_DIEN_BILIBILI
from backend.shared.tac_vu import co_so_tac_vu


# Tải qua server: ép trình duyệt tải file về và đặt đúng tên.
# Server chỉ tải các URL do chính kết quả phân tích sinh ra, đăng ký bằng mã tạm; không nhận URL tuỳ ý.
# Mặc định bật; đặt PROXY_DOWNLOAD=0 để tắt (khi đó frontend mở link CDN ở tab mới).
TAI_QUA_MAY_CHU = os.environ.get("PROXY_DOWNLOAD", "1") == "1"

THOI_HAN_MA_TAI = 1800

SO_MA_TOI_DA = 500

# mã -> (url, đuôi, thời điểm, header cần gửi lên CDN: User-Agent/Referer/Cookie của phiên phân tích)
_cac_ma_tai: "OrderedDict[str, tuple]" = OrderedDict()

_khoa_ma_tai = threading.Lock()

# mã -> [(url, header)] các luồng thay thế cùng nội dung (cùng video, codec khác) khi luồng chính bị CDN cắt
_cac_luong_thay_the: dict = {}

# mã -> URL đã đọc thử được (trong số luồng chính và thay thế): ffmpeg của tab Chỉnh sửa/Lồng tiếng đọc đúng URL này
_url_da_chon: dict = {}

SO_BYTE_DOC_THU = 1024 * 1024        # đọc thử đầu luồng chính từng này trước khi trả file: CDN có lúc cắt hẳn một luồng ở vài trăm KiB
SO_LAN_NOI_TIEP = 6               # số lần nối tiếp liền nhau mà không nhận thêm byte nào thì bỏ cuộc


def dang_ky_ma_tai(url: str, duoi: str, header: dict | None = None, thay_the: list | None = None) -> str | None:
    """Đăng ký URL tải, trả đường dẫn /api/download?t=...; None nếu tắt hoặc URL không hợp lệ.
    `thay_the`: [(url, header)] các luồng thay thế (chỉ http/https) để đổi sang khi luồng chính bị CDN cắt."""
    if not TAI_QUA_MAY_CHU or not url or not url.lower().startswith(("http://", "https://")):
        return None
    ma = uuid.uuid4().hex
    bay_gio = time.time()
    with _khoa_ma_tai:
        while _cac_ma_tai and (
            len(_cac_ma_tai) >= SO_MA_TOI_DA
            or bay_gio - next(iter(_cac_ma_tai.values()))[2] > THOI_HAN_MA_TAI
        ):
            cu, _ = _cac_ma_tai.popitem(last=False)
            _cac_luong_thay_the.pop(cu, None)
            _url_da_chon.pop(cu, None)
        _cac_ma_tai[ma] = (url, duoi, bay_gio, header or {})
        cac_alt = [(u, h or {}) for u, h in (thay_the or []) if isinstance(u, str) and u.lower().startswith(("http://", "https://"))]
        if cac_alt:
            _cac_luong_thay_the[ma] = cac_alt
    return f"/api/download?t={ma}"


def header_cho_url(url: str) -> dict:
    """Header đã đăng ký cho một URL tải (TikTok cần cookie của phiên phân tích); {} nếu không có."""
    with _khoa_ma_tai:
        for muc in reversed(_cac_ma_tai.values()):
            if muc[0] == url:
                return muc[3]
        for cac_alt in reversed(_cac_luong_thay_the.values()):      # luồng thay thế cũng cần Referer/Cookie của phiên phân tích
            for url_alt, header_alt in cac_alt:
                if url_alt == url:
                    return header_alt
    return {}


def luong_thay_the_cho(ma: str) -> list:
    with _khoa_ma_tai:
        return list(_cac_luong_thay_the.get(ma) or [])


def _doc_thu(luong, gioi_han: int = SO_BYTE_DOC_THU) -> bytes:
    """Đọc tới `gioi_han` byte đầu (hoặc hết luồng); ném lỗi nếu CDN cắt kết nối giữa chừng."""
    bo_dem = bytearray()
    while len(bo_dem) < gioi_han:
        khoi = luong.read(min(64 * 1024, gioi_han - len(bo_dem)))
        if not khoi:
            break
        bo_dem += khoi
    return bytes(bo_dem)


def mo_luong_tot_nhat(cac_ung_vien: list, pham_vi: str = "") -> tuple:
    """Mở luồng đầu tiên trong `cac_ung_vien` ([(url, header)], luồng chính trước) đọc được. Có luồng thay thế thì đọc thử
    SO_BYTE_DOC_THU đầu để phát hiện luồng bị cắt ngay; chỉ có một luồng thì trả thẳng, không đọc trước.
    Trả (upstream, ydl, đã_đọc_trước, url đã dùng, header đã dùng); lỗi của luồng cuối được ném lại."""
    cuoi = None
    for i, (url, bo_sung) in enumerate(cac_ung_vien):
        ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 30})
        cac_header = {"User-Agent": CHUOI_DAI_DIEN_BILIBILI, **(bo_sung or {})}   # bo_sung: Referer/Cookie của phiên phân tích (TikTok cần)
        if pham_vi:
            cac_header["Range"] = pham_vi
        luong = None
        try:
            luong = ydl.urlopen(Request(url, headers=cac_header))
            da_doc = _doc_thu(luong) if len(cac_ung_vien) > 1 and i < len(cac_ung_vien) - 1 else b""
            return luong, ydl, da_doc, url, bo_sung
        except Exception as e:
            cuoi = e
            if luong is not None:
                try:
                    luong.close()
                except Exception:
                    pass
            ydl.close()
    raise cuoi


def doc_pham_vi_bat_dau(pham_vi: str) -> int | None:
    """Vị trí byte bắt đầu của `Range: bytes=a-b` (0 khi không có Range); None khi không tính được (vd. bytes=-500)."""
    if not pham_vi:
        return 0
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", pham_vi)
    return int(m.group(1)) if m and m.group(1) else None


def phat_theo_doi(luong, ydl, da_doc: bytes, url: str, bo_sung: dict, bat_dau: int | None, ket: str = "", ngu=time.sleep):
    """Phát dữ liệu của `luong` từng khối; kết nối bị cắt giữa chừng thì mở lại CÙNG luồng bằng Range từ byte đã gửi
    (không đổi luồng vì hai luồng là hai file khác nhau). Không tính được vị trí (`bat_dau` None) hoặc nguồn không trả 206
    thì ném lỗi như cũ. Luôn đóng `luong` và `ydl` khi xong."""
    da_gui = bat_dau
    so_lan_dung = 0
    try:
        if da_doc:
            yield da_doc
            if da_gui is not None:
                da_gui += len(da_doc)
        while True:
            try:
                while khoi := luong.read(256 * 1024):
                    yield khoi
                    if da_gui is not None:
                        da_gui += len(khoi)
                    so_lan_dung = 0
                return
            except Exception:
                so_lan_dung += 1
                if da_gui is None or so_lan_dung > SO_LAN_NOI_TIEP:
                    raise
                ngu(0.5)
                try:
                    luong.close()
                except Exception:
                    pass
                cac_header = {"User-Agent": CHUOI_DAI_DIEN_BILIBILI, **(bo_sung or {}), "Range": f"bytes={da_gui}-{ket}"}
                luong = ydl.urlopen(Request(url, headers=cac_header))
                if int(getattr(luong, "status", None) or 200) != 206:
                    raise RuntimeError("Nguồn không hỗ trợ nối tiếp (Range).")
    finally:
        try:
            luong.close()
        except Exception:
            pass
        ydl.close()


def url_dang_hoat_dong(ma: str, url: str, bo_sung: dict) -> str:
    """URL nên cho ffmpeg đọc: luồng chính, hoặc luồng thay thế đọc được khi luồng chính bị CDN cắt (ffmpeg gặp luồng bị
    cắt vẫn thoát 'thành công' với file ngắn ngủn nên không tự phát hiện được). Có luồng thay thế thì đọc thử SO_BYTE_DOC_THU
    một lần và nhớ kết quả cho mã này; không có thì trả luôn `url`."""
    cac_alt = luong_thay_the_cho(ma)
    if not cac_alt:
        return url
    with _khoa_ma_tai:
        da_chon = _url_da_chon.get(ma)
    if da_chon:
        return da_chon
    dung = url
    try:
        luong, ydl, _, dung, _ = mo_luong_tot_nhat([(url, bo_sung), *cac_alt])
        luong.close()
        ydl.close()
    except Exception:
        dung = url                                            # không thử được thì giữ luồng chính như trước
    with _khoa_ma_tai:
        if ma in _cac_ma_tai:
            _url_da_chon[ma] = dung
    return dung


def giai_nguon_ma_tai(nguon) -> tuple:
    """Giải nguồn loại `token` của tác vụ xử lý: `ref` là mã tải hoặc cả đường dẫn /api/download?t=<mã>. Trả (URL nên cho ffmpeg đọc, đuôi, None)."""
    ma = nguon.ref.split("t=")[-1].split("&")[0]            # chấp nhận cả /api/download?t=<mã>
    with _khoa_ma_tai:
        muc = _cac_ma_tai.get(ma)
    if not muc or time.time() - muc[2] > THOI_HAN_MA_TAI:
        raise HTTPException(404, "Link nguồn đã hết hạn, hãy bấm Lấy thông tin lại.")
    return url_dang_hoat_dong(ma, muc[0], muc[3]), muc[1], None


# hạ tầng tác vụ (shared) không import domain: ma_tai đăng ký cách giải mã tải và header CDN vào đó khi được nạp
co_so_tac_vu.dang_ky_bo_giai_nguon("token", giai_nguon_ma_tai)
co_so_tac_vu.dang_ky_header_cho_url(lambda url: header_cho_url(url))     # tra tên lúc gọi để test thay `ma_tai.header_cho_url` vẫn có tác dụng
