"""Kiểm tra tình trạng các tính năng (trang health.html): chạy thử từng chỗ hay hỏng và báo ổn / cần chú ý / lỗi.

Mọi kiểm tra chỉ ĐỌC: không đăng bài, không tải video về Kho, không đổi cấu hình hay dữ liệu, không in giá trị cookie / key.
Việc gọi mạng chỉ là lấy thông tin (phân tích một video mẫu, dịch một câu, liệt kê giọng đọc). Kiểm tra nặng (mở cửa sổ trình
duyệt thật) chỉ chạy khi người dùng bật "Kiểm tra sâu".

Mỗi kiểm tra là một hàm nhận `boi_canh` ({"url": link mẫu, "sau": bool}) và trả (trạng thái, chi tiết[, gợi ý sửa]). Thêm kiểm tra
mới = viết một hàm có `@_dang_ky(...)`; giao diện lấy danh sách từ `danh_sach()` nên tự hiện.
"""
import asyncio
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services import chat_web, chatgpt_web, chu_anh_bia, dich, gemini_web, meta_web
from backend.giong_noi.services import giong_vieneu, long_tieng, nhan_dang_giong
from backend.he_thong.services import nhat_ky_loi
from backend.shared.tac_vu import co_so_tac_vu
from backend.kho_video.services import kho
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
from backend.tai_ve.services import cookie_nen_tang, kham_pha, snap_wc
from backend.tai_ve.services.nen_tang import nhan_dien_nen_tang
from backend.tai_ve.services.phan_tich_video import phan_tich_hoac_bao_loi
from backend.tu_dong_hoa.services import dang_trinh_duyet, gui_studio, lich, quy_trinh

OK, CANH_BAO, LOI, BO_QUA = "ok", "warn", "fail", "skip"
_MUC_DO = {OK: 0, BO_QUA: 0, CANH_BAO: 1, LOI: 2}

NHOM = [
    ("he_thong", "Máy và công cụ"),
    ("tai_ve", "Tải và phân tích video"),
    ("dich", "Dịch và AI"),
    ("giong", "Giọng nói và ảnh"),
    ("kho", "Kho và tự động hoá"),
]

# Video mẫu có sẵn khi Kho chưa có video của nền tảng đó. Chỉ YouTube và Bilibili có link đủ bền; các nền tảng khác phải có
# video trong Kho hoặc link do người dùng đặt trên trang.
MAU_MAC_DINH = {
    "YouTube": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
    "Bilibili": "https://www.bilibili.com/video/BV1GJ411x7h7",
}
SO_MAU_TRONG_KHO = 2          # thử tối đa chừng này video của Kho (video mẫu có thể đã bị xoá ở nguồn)
YTDLP_CU_SAU_NGAY = 45        # bản yt-dlp cũ hơn thì nền tảng đổi cấu trúc dễ làm hỏng
DUNG_LUONG_LOI_GB = 2
DUNG_LUONG_CANH_BAO_GB = 10
LOI_GAN_DAY_NGAY = 7
CHI_TIET_TOI_DA = 600

_cac_kiem_tra: list = []
_theo_ma: dict = {}


def _dang_ky(ma: str, nhom: str, ten: str, sau: bool = False, nen_tang: str | None = None):
    """Đăng ký hàm kiểm tra. `sau`: hàm có thêm bước nặng khi người dùng bật Kiểm tra sâu. `nen_tang`: kiểm tra phân tích link
    mẫu của nền tảng đó (giao diện hiện ô đặt link mẫu)."""
    def boc(ham):
        muc = {"id": ma, "group": nhom, "name": ten, "deep": sau, "platform": nen_tang, "ham": ham}
        _cac_kiem_tra.append(muc)
        _theo_ma[ma] = muc
        return ham
    return boc


def _mo_ta_loi(e: Exception) -> str:
    chu = str(e.detail) if isinstance(e, HTTPException) else (str(e) or type(e).__name__)
    return re.sub(r"\s+", " ", chu).strip()[:300]


def _tom_tat_xau(cac_trang_thai) -> str:
    return max(cac_trang_thai, key=lambda t: _MUC_DO[t], default=OK)


# ---------------------------------------------------------------- máy và công cụ
@_dang_ky("ffmpeg", "he_thong", "ffmpeg và ffprobe")
def _kt_ffmpeg(_):
    if not co_so_tac_vu.FFMPEG or not co_so_tac_vu.FFPROBE:
        return LOI, "Không tìm thấy ffmpeg / ffprobe trong PATH: chỉnh sửa, lồng tiếng, chia / nối video đều không chạy.", \
            "Cài ffmpeg (bản full), thêm vào PATH rồi khởi động lại AutoReup."
    if os.environ.get("EDITOR", "1") != "1":
        return CANH_BAO, "Biến EDITOR=0 đang tắt chỉnh sửa và lồng tiếng.", "Bỏ EDITOR=0 rồi khởi động lại AutoReup."
    dong = subprocess.run([co_so_tac_vu.FFMPEG, "-hide_banner", "-version"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=15).stdout.splitlines()
    ban = dong[0].replace("ffmpeg version", "").strip().split(" ")[0] if dong else "?"
    bo_loc = co_so_tac_vu._lay_bo_loc_ffmpeg()
    thieu = [f for f in ("ebur128", "alimiter", "overlay", "amix", "sidechaincompress") if f not in bo_loc]
    if thieu:
        return CANH_BAO, f"ffmpeg {ban} thiếu bộ lọc: {', '.join(thieu)}.", "Dùng bản ffmpeg full (ví dụ Gyan.FFmpeg)."
    return OK, f"ffmpeg {ban}"


def _thu_muc_ton_tai(duong_dan: Path) -> Path:
    while not duong_dan.exists() and duong_dan.parent != duong_dan:
        duong_dan = duong_dan.parent
    return duong_dan


@_dang_ky("o_dia", "he_thong", "Ổ đĩa dữ liệu và Kho")
def _kt_o_dia(_):
    cac_noi = {"dữ liệu": THU_MUC_DU_LIEU, "Kho": kho.LIBRARY_DIR}
    dong, xau = [], []
    for ten, duong_dan in cac_noi.items():
        goc = _thu_muc_ton_tai(duong_dan)
        trong_gb = shutil.disk_usage(goc).free / 1024 ** 3
        try:
            with tempfile.TemporaryFile(dir=goc):
                pass
        except OSError as e:
            return LOI, f"Không ghi được vào thư mục {ten}: {_mo_ta_loi(e)}", "Kiểm tra quyền ghi của thư mục."
        xau.append(LOI if trong_gb < DUNG_LUONG_LOI_GB else CANH_BAO if trong_gb < DUNG_LUONG_CANH_BAO_GB else OK)
        dong.append(f"{ten}: còn {trong_gb:.1f} GB")
    tt = _tom_tat_xau(xau)
    return tt, "; ".join(dong), ("Dọn bớt Kho hoặc chuyển DATA_DIR sang ổ lớn hơn." if tt != OK else "")


@_dang_ky("du_lieu_json", "he_thong", "File cấu hình và chỉ mục")
def _kt_du_lieu_json(_):
    cac_file = sorted(THU_MUC_DU_LIEU.glob("*.json")) + [kho.LIBRARY_DIR / "index.json"]
    hong, so_file = [], 0
    for duong_dan in cac_file:
        if not duong_dan.is_file():
            continue
        so_file += 1
        try:
            json.loads(duong_dan.read_text(encoding="utf-8"))   # chỉ kiểm tra đọc được, không đưa nội dung đi đâu
        except (OSError, ValueError):
            hong.append(duong_dan.name)
    if hong:
        return LOI, f"File hỏng, không đọc được: {', '.join(hong)}. Tính năng dùng file đó sẽ báo lỗi.", \
            "Khôi phục từ bản sao lưu (trang Cài đặt) hoặc sửa tay file JSON."
    return OK, f"{so_file} file JSON đều đọc được."


@_dang_ky("thu_vien", "he_thong", "Thư viện Python")
def _kt_thu_vien(_):
    can = {"PIL": "Pillow (phụ đề cứng, watermark)", "numpy": "numpy (ghép tiếng, dò chữ)", "edge_tts": "edge-tts (giọng đọc)"}
    tuy_chon = {"cv2": "OpenCV (ảnh bìa Việt)", "rapidocr": "RapidOCR (ảnh bìa Việt)"}
    thieu_can = [ten for mod, ten in can.items() if importlib.util.find_spec(mod) is None]
    thieu_tuy = [ten for mod, ten in tuy_chon.items() if importlib.util.find_spec(mod) is None]
    if thieu_can:
        return LOI, f"Thiếu thư viện: {', '.join(thieu_can)}.", "Chạy: pip install -r requirements.txt -r requirements-local.txt"
    if thieu_tuy:
        return CANH_BAO, f"Thiếu thư viện tuỳ chọn: {', '.join(thieu_tuy)}.", "Chạy: pip install -r requirements-local.txt"
    return OK, "Pillow, numpy, edge-tts, OpenCV, RapidOCR đều có."


@_dang_ky("yt_dlp", "he_thong", "yt-dlp và JS runtime")
def _kt_yt_dlp(_):
    from yt_dlp.version import __version__ as ban
    xau, dong, goi_y = [OK], [f"yt-dlp {ban}"], ""
    try:
        nam, thang, ngay = (int(x) for x in ban.split(".")[:3])
        tuoi = (date.today() - date(nam, thang, ngay)).days
        if tuoi > YTDLP_CU_SAU_NGAY:
            xau.append(CANH_BAO)
            dong[0] += f" đã {tuoi} ngày tuổi"
            goi_y = "Nâng yt-dlp (chạy lại với YTDLP_UPDATE=now hoặc pip install -U yt-dlp) rồi khởi động lại AutoReup."
    except (ValueError, TypeError):
        pass
    runtime = [t for t in ("node", "deno", "bun") if shutil.which(t)]
    if runtime:
        dong.append(f"JS runtime cho YouTube: {runtime[0]}")
    else:
        xau.append(CANH_BAO)
        dong.append("không có node / deno / bun nên YouTube có thể không lấy được định dạng")
        goi_y = goi_y or "Cài Node.js (hoặc Deno) để yt-dlp giải được chữ ký YouTube."
    return _tom_tat_xau(xau), "; ".join(dong), goi_y


@_dang_ky("trinh_duyet", "he_thong", "Edge / Chrome")
def _kt_trinh_duyet(_):
    duong_dan = dieu_khien_trinh_duyet.tim_trinh_duyet()
    if not duong_dan:
        return LOI, "Không tìm thấy Edge hoặc Chrome: tải Bilibili qua snapwc, đăng bằng trình duyệt, DeepSeek web đều không chạy.", \
            "Cài Microsoft Edge hoặc Google Chrome."
    return OK, f"Dùng {Path(duong_dan).name}"


@_dang_ky("luong_nen", "he_thong", "Bộ định giờ chạy nền")
def _kt_luong_nen(_):
    dang_chay = {t.name for t in threading.enumerate() if t.is_alive()}
    can = {"clipnest-scheduler": "Lịch lấy video", "clipnest-workflows": "Quy trình theo lịch"}
    if gui_studio.AUTO_ENABLED:
        can["clipnest-studio-sync"] = "Tự đồng bộ Studio"
    thieu = [ten for tn, ten in can.items() if tn not in dang_chay]
    if thieu:
        return LOI, f"Không thấy luồng nền: {', '.join(thieu)}. Lịch và quy trình sẽ không tự chạy.", "Khởi động lại AutoReup."
    return OK, f"{len(can)} bộ định giờ đang chạy."


# ---------------------------------------------------------------- tải và phân tích video
@_dang_ky("bilibili_412", "tai_ve", "Bilibili có đang chặn (412)")
def _kt_bilibili_412(_):
    con_lai, so_lan = kham_pha.bilibili_trang_thai_chan()
    if con_lai > 0:
        return CANH_BAO, f"Bilibili đang chặn, AutoReup nghỉ thêm khoảng {max(1, round(con_lai / 60))} phút (bị chặn liên tiếp {so_lan} lần).", \
            "Đợi hết thời gian nghỉ; không bấm Khám phá / mở kênh Bilibili liên tục."
    return OK, "Không bị chặn." if not so_lan else f"Không bị chặn lúc này (từng bị {so_lan} lần liên tiếp)."


def _chon_ung_vien(nen_tang: str, url_dat: str) -> list:
    """Danh sách (link, nguồn) sẽ thử, theo thứ tự: link người dùng đặt > video trong Kho > video mẫu có sẵn."""
    if url_dat:
        return [(url_dat, "link bạn đặt")]
    ung_vien = []
    for muc in kho.list_items():
        if muc.get("platform") == nen_tang and muc.get("url") and len(ung_vien) < SO_MAU_TRONG_KHO:
            ung_vien.append((muc["url"], "video trong Kho"))
    if nen_tang in MAU_MAC_DINH:
        ung_vien.append((MAU_MAC_DINH[nen_tang], "video mẫu có sẵn"))
    return ung_vien


def _tao_kiem_tra_phan_tich(nen_tang: str):
    def ham(boi_canh):
        url_dat = (boi_canh.get("url") or "").strip()
        if url_dat and nhan_dien_nen_tang(url_dat) != nen_tang:
            return LOI, f"Link mẫu bạn đặt không phải link {nen_tang}."
        if nen_tang == "Bilibili" and kham_pha.bilibili_trang_thai_chan()[0] > 0:
            return CANH_BAO, "Bỏ qua vì Bilibili đang chặn (412); gọi thêm chỉ kéo dài thời gian bị chặn.", "Thử lại sau."
        ung_vien = _chon_ung_vien(nen_tang, url_dat)
        if not ung_vien:
            return BO_QUA, f"Chưa có video {nen_tang} để làm mẫu (Kho chưa có video nào của nền tảng này).", \
                f"Đặt một link {nen_tang} ở mục Video mẫu rồi chạy lại."
        loi_cuoi = ""
        so_loi = 0
        for url, nguon in ung_vien:
            try:
                _, du_lieu = phan_tich_hoac_bao_loi(url, 0)
            except Exception as e:
                loi_cuoi = f"{_mo_ta_loi(e)} ({nguon})"
                so_loi += 1
                continue
            cao = du_lieu.get("max_height") or du_lieu.get("download_height")
            cach = "file gộp sẵn" if du_lieu.get("direct_url") else "hình và tiếng tách riêng"
            ghi_chu = f"; đã bỏ qua {so_loi} video mẫu lỗi riêng lẻ (lỗi cuối: {loi_cuoi})" if so_loi else ""
            return OK, f"{(du_lieu.get('title') or '')[:60]} · {cao or '?'}p · {cach} ({nguon}){ghi_chu}"
        return LOI, loi_cuoi, "Nếu video mẫu đã bị xoá thì đặt link khác; nếu không, nền tảng có thể đã đổi: nâng yt-dlp."
    return ham


for _nt in ("YouTube", "TikTok", "Facebook", "Douyin", "Bilibili"):
    _dang_ky(f"phan_tich_{_nt.lower()}", "tai_ve", f"Phân tích video {_nt}", nen_tang=_nt)(_tao_kiem_tra_phan_tich(_nt))


@_dang_ky("kham_pha_youtube", "tai_ve", "Khám phá YouTube")
def _kt_kham_pha_youtube(_):
    cac_video = kham_pha.discover_youtube("music", "relevance", "any", 3, "vn")
    if not cac_video:
        return LOI, "Tìm kiếm YouTube không trả video nào.", "Nâng yt-dlp; nếu vẫn vậy, YouTube có thể đã đổi trang tìm kiếm."
    return OK, f"Lấy được {len(cac_video)} video thử."


@_dang_ky("cookie", "tai_ve", "Cookie và đăng nhập nền tảng")
def _kt_cookie(_):
    dong, xau = [], []
    for p in cookie_nen_tang.trang_thai()["platforms"]:
        ten = p["platform"]
        if p["expired"]:
            xau.append(LOI)
            dong.append(f"{ten}: cookie đã hết hạn")
        elif p["expiring_soon"]:
            xau.append(CANH_BAO)
            dong.append(f"{ten}: cookie sắp hết hạn")
        elif p["source"]:
            dong.append(f"{ten}: đang dùng")
        elif ten == "Douyin":
            xau.append(CANH_BAO)
            dong.append("Douyin: chưa có cookie (cần để phân tích)")
    tt = _tom_tat_xau(xau)
    return tt, "; ".join(dong) or "Chưa dùng cookie nào (tuỳ chọn).", \
        ("Đăng nhập lại ở Cài đặt, mục Cookie." if tt != OK else "")


@_dang_ky("snapwc", "tai_ve", "Tải Bilibili qua snapwc")
def _kt_snapwc(_):
    s = snap_wc.status()
    if not s["enabled"]:
        return BO_QUA, "Đang tắt (Bilibili tải trực tiếp)."
    if not s["browser"]:
        return LOI, "Bật nhưng không có Edge / Chrome để điều khiển.", "Cài Edge hoặc Chrome."
    if s["cooldown_seconds"] > 0:
        return CANH_BAO, f"Đang nghỉ {s['cooldown_seconds']} giây sau nhiều lần lỗi: {s['last_error'] or 'không rõ'}", \
            "Đợi hết thời gian nghỉ; snapwc.com có thể đang đổi giao diện hoặc đòi captcha."
    if s["last_error"]:
        return CANH_BAO, f"Lần dùng gần nhất lỗi: {s['last_error']}", "Kho tự quay về tải trực tiếp; xem snapwc.com có đổi giao diện không."
    return OK, "Sẵn sàng." if s["last_ok_at"] else "Sẵn sàng (chưa dùng lần nào)."


# ---------------------------------------------------------------- dịch và AI
@_dang_ky("dich_google", "dich", "Google Translate (dự phòng)")
def _kt_dich_google(_):
    url = "https://translate.googleapis.com/translate_a/single?" + urlencode(
        {"client": "gtx", "sl": "auto", "tl": "vi", "dt": "t", "q": "Hello, how are you today?"})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
            du_lieu = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return LOI, f"Google Translate trả HTTP {e.code}.", "429 là bị giới hạn tần suất: đợi một lúc rồi thử lại."
    except Exception as e:
        return LOI, f"Không kết nối được tới Google Translate ({type(e).__name__}).", "Kiểm tra mạng / proxy."
    chu = "".join(seg[0] for seg in du_lieu[0] if seg and seg[0])
    if not chu.strip():
        return LOI, "Google trả kết quả rỗng."
    return OK, f"“Hello, how are you today?” → “{chu}”"


@_dang_ky("dich_api", "dich", "AI dịch bằng API key")
def _kt_dich_api(_):
    trang_thai = dich.ai_keys_status()
    if not trang_thai["keys"]:
        return BO_QUA, "Chưa có API key (dùng biến môi trường)." if trang_thai["env"] else "Chưa có API key nào (tuỳ chọn)."
    if not trang_thai["enabled"]:
        return BO_QUA, "Đã tắt công tắc dịch bằng API key."
    if not trang_thai["active"]:
        return CANH_BAO, "Có key nhưng chưa chọn key nào để dùng.", "Chọn một key ở trang AI dịch."
    try:
        ket_qua = dich.test_ai_key(trang_thai["active"])
    except Exception as e:
        return LOI, _mo_ta_loi(e), "Mở trang AI dịch, bấm Kiểm tra kết nối ở key đang dùng; đổi model hoặc key nếu cần."
    return OK, f"{ket_qua.get('model', '')}: “{ket_qua.get('sample', '')}” ({ket_qua.get('ms', '?')} ms)"


def _kiem_tra_chat_web(mo_dun, loi_cls, can_bat: bool, sau: bool, truong: str = "enabled"):
    """Dùng chung cho DeepSeek, ChatGPT, Gemini, Meta AI: xem cấu hình / đăng nhập; chỉ mở cửa sổ trình duyệt khi `sau`.
    `truong`: tên trường công tắc trong `mo_dun.status()` (chatgpt_web có hai công tắc độc lập, "enabled" là "dùng làm dự phòng" của tab
    Nội dung còn "van_ban" là "dùng để dịch và viết nội dung" — kiểm tra ở đây dùng `truong="van_ban"`)."""
    s = mo_dun.status()
    ten = s.get("label") or "Trang web chat"
    if can_bat and not s.get(truong):
        return BO_QUA, f"{ten} đang tắt."
    if not s.get("logged_in_at"):
        if can_bat:
            return CANH_BAO, f"{ten} đã bật nhưng chưa đăng nhập.", "Đăng nhập ở trang AI dịch."
        return BO_QUA, f"{ten} chưa đăng nhập (tuỳ chọn)."
    if not s.get("browser"):
        return LOI, f"{ten}: không có Edge / Chrome để điều khiển.", "Cài Edge hoặc Chrome."
    if sau:
        try:
            ket_qua = mo_dun.check()
        except loi_cls as e:
            return (CANH_BAO if "đang bận" in str(e) else LOI), _mo_ta_loi(e), "Đăng nhập lại ở trang AI dịch nếu phiên hết hạn."
        return OK, f"{ten}: đã đăng nhập, thấy ô chat ({ket_qua.get('ms', '?')} ms)."
    gan_nhat = s.get("last") or {}
    if gan_nhat.get("ok") is False:
        return CANH_BAO, f"{ten}: lượt dùng gần nhất lỗi: {gan_nhat.get('message') or 'không rõ'}", "Bật Kiểm tra sâu để thử lại ngay."
    return OK, f"{ten}: đã đăng nhập (bật Kiểm tra sâu để thử kết nối thật)."


@_dang_ky("deepseek", "dich", "DeepSeek (đọc chữ trên ảnh)", sau=True)
def _kt_deepseek(boi_canh):
    return _kiem_tra_chat_web(chat_web, chat_web.WebChatError, True, bool(boi_canh.get("sau")))


@_dang_ky("chatgpt", "dich", "ChatGPT (dịch và viết nội dung)", sau=True)
def _kt_chatgpt(boi_canh):
    return _kiem_tra_chat_web(chatgpt_web, chatgpt_web.ChatGPTWebError, True, bool(boi_canh.get("sau")), truong="van_ban")


@_dang_ky("gemini", "dich", "Gemini web (ảnh bìa)", sau=True)
def _kt_gemini(boi_canh):
    return _kiem_tra_chat_web(gemini_web, gemini_web.GeminiWebError, True, bool(boi_canh.get("sau")))


@_dang_ky("meta", "dich", "Meta AI (thử nghiệm)", sau=True)
def _kt_meta(boi_canh):
    return _kiem_tra_chat_web(meta_web, meta_web.MetaWebError, False, bool(boi_canh.get("sau")))


# ---------------------------------------------------------------- giọng nói và ảnh
@_dang_ky("edge_tts", "giong", "Giọng đọc edge-tts")
def _kt_edge_tts(_):
    if not long_tieng._tts_installed():
        return LOI, "Chưa cài edge-tts.", "Chạy: pip install -r requirements-local.txt"
    try:
        cac_giong = asyncio.run(long_tieng._list_voices())
    except Exception as e:
        return LOI, f"Không lấy được danh sách giọng ({type(e).__name__}): cần mạng.", "Kiểm tra mạng; Microsoft có thể đã đổi dịch vụ."
    so_viet = sum(1 for g in cac_giong if g.get("Locale", "").startswith("vi-"))
    if not so_viet:
        return CANH_BAO, f"{len(cac_giong)} giọng nhưng không có giọng tiếng Việt."
    return OK, f"{len(cac_giong)} giọng, {so_viet} giọng tiếng Việt."


@_dang_ky("vieneu", "giong", "Giọng VieNeu (tiếng Việt)")
def _kt_vieneu(_):
    if (os.environ.get("VIENEU") or "").strip() == "0" or not giong_vieneu._lay_python() or not giong_vieneu._lay_thu_muc_mo_hinh():
        return BO_QUA, "Chưa cấu hình (tuỳ chọn; xem docs/cai-dat.md)."
    if not giong_vieneu.san_sang():
        return LOI, "Đã cấu hình nhưng thiếu Python riêng hoặc file mô hình.", "Kiểm tra VIENEU_PYTHON và VIENEU_MODEL_DIR."
    return OK, "Python riêng và mô hình đều có."


@_dang_ky("nhan_dang", "giong", "Nhận dạng giọng nói")
def _kt_nhan_dang(_):
    if nhan_dang_giong._stt_api_configured():
        return OK, "Dùng API nhận dạng giọng (TRANSCRIBE_API_KEY)."
    if not nhan_dang_giong.WHISPER_ENABLED:
        return BO_QUA, "whisper.cpp đang tắt (chủ ý): lời gốc lấy từ phụ đề có sẵn hoặc AI."
    if not nhan_dang_giong.WHISPER_BIN:
        return LOI, "Bật whisper nhưng không tìm thấy whisper-cli.", "Đặt WHISPER_BIN."
    mo_hinh = nhan_dang_giong._whisper_model_path()
    if not mo_hinh.is_file():
        return LOI, f"Thiếu mô hình {mo_hinh.name}.", "Tải mô hình ở Cài đặt, mục nhận dạng giọng nói."
    return OK, f"whisper.cpp + {mo_hinh.name}"


@_dang_ky("ocr", "giong", "Đọc chữ trên ảnh (ảnh bìa Việt)")
def _kt_ocr(_):
    san_sang, ly_do = chu_anh_bia.san_sang()
    return (OK, "RapidOCR và font đều có.") if san_sang else (CANH_BAO, ly_do, "Chạy: pip install -r requirements-local.txt")


# ---------------------------------------------------------------- kho và tự động hoá
@_dang_ky("kho", "kho", "Kho video")
def _kt_kho(_):
    if not kho.LIBRARY_ENABLED:
        return BO_QUA, "Kho đang tắt (LIBRARY=0)."
    cac_muc = kho.list_items()
    da_don = [m for m in cac_muc if m.get("archived") or m.get("excluded")]        # đã dọn dẹp / loại bỏ CÓ CHỦ ĐÍCH: còn hồ sơ, không còn file, không phải mất file
    thieu = [m.get("title") or m.get("id") for m in cac_muc if m.get("rel") and not m.get("archived") and not m.get("excluded")
             and not (kho.LIBRARY_DIR / m["rel"]).exists()]
    ghi_chu_don = f" ({len(da_don)} mục đã dọn dẹp hoặc loại bỏ, không tính)" if da_don else ""
    if thieu:
        vi_du = ", ".join(f"“{(t or '')[:30]}”" for t in thieu[:3])
        return CANH_BAO, f"{len(cac_muc)} mục, {len(thieu)} mục mất file (ví dụ {vi_du}){ghi_chu_don}.", "Xoá mục mất file hoặc chép lại file vào Kho."
    return OK, f"{len(cac_muc)} mục, file đều còn{ghi_chu_don}."


@_dang_ky("loi_gan_day", "kho", "Lỗi xử lý gần đây")
def _kt_loi_gan_day(_):
    anh_chup = nhat_ky_loi.chup_nhat_ky_loi()
    moc = time.time() - LOI_GAN_DAY_NGAY * 86400
    gan_day = [e for e in anh_chup["events"] if (e.get("at") or 0) >= moc]
    if not gan_day:
        return OK, f"Không có lỗi nào trong {LOI_GAN_DAY_NGAY} ngày qua."
    theo_loai = Counter(anh_chup["kinds"].get(e["kind"], e["kind"]) for e in gan_day)
    return CANH_BAO, f"{len(gan_day)} lỗi trong {LOI_GAN_DAY_NGAY} ngày: " + ", ".join(f"{k} ×{n}" for k, n in theo_loai.most_common(4)), \
        "Mở trang Nhật ký lỗi để xem từng lỗi."


@_dang_ky("lich", "kho", "Lịch và quy trình theo lịch")
def _kt_lich(_):
    trang_thai_lich = lich._load_state()
    cac_quy_trinh = quy_trinh._load()
    bat = [w for w in cac_quy_trinh if (w.get("schedule") or {}).get("enabled")]
    so_kenh = sum(1 for c in (trang_thai_lich.get("channels") or {}).values() if isinstance(c, dict) and c.get("enabled"))
    return OK, (f"Lịch lấy video: {'bật' if trang_thai_lich['auto'].get('enabled') else 'tắt'}, {so_kenh} kênh được bật; "
                f"{len(cac_quy_trinh)} quy trình ({len(bat)} tự chạy theo lịch).")


@_dang_ky("studio", "kho", "Social Content Studio")
def _kt_studio(_):
    s = gui_studio.get_status()
    if not s["reachable"]:
        return CANH_BAO, f"Studio không trả lời tại {s['url']} ({str(s['error'] or 'không rõ').split(': [')[0]}).", "Bật Studio trước khi gửi video sang."
    if not s["pages"]:
        return CANH_BAO, "Studio chạy nhưng chưa có page nào bật chế độ reup.", "Bật chế độ reup cho một page trong Studio."
    return OK, f"Studio chạy, {len(s['pages'])} page nhận video."


@_dang_ky("dang", "kho", "Đăng bằng trình duyệt")
def _kt_dang(_):
    s = dang_trinh_duyet.trang_thai()
    if not s["dich"]:
        return BO_QUA, "Chưa thêm nơi đăng nào (tuỳ chọn)."
    if not s["trinh_duyet"]:
        return LOI, "Có nơi đăng nhưng không có Edge / Chrome.", "Cài Edge hoặc Chrome."
    theo_nen = Counter(x["nen_tang"] for x in s["dich"])
    dong, xau = [], []
    for ma, thong_tin in s["nen_tang"].items():
        so_noi = theo_nen.get(ma, 0)
        if not so_noi:
            continue
        if thong_tin["dang_nhap_luc"]:
            dong.append(f"{thong_tin['ten']}: đã đăng nhập, {so_noi} nơi đăng")
        else:
            xau.append(CANH_BAO)
            dong.append(f"{thong_tin['ten']}: có {so_noi} nơi đăng nhưng chưa đăng nhập")
    tt = _tom_tat_xau(xau)
    return tt, "; ".join(dong), ("Đăng nhập ở trang Lịch, mục Nơi đăng." if tt != OK else "")


# ---------------------------------------------------------------- giao diện
def danh_sach() -> dict:
    return {
        "groups": [{"id": ma, "label": ten} for ma, ten in NHOM],
        "checks": [{k: m[k] for k in ("id", "group", "name", "deep", "platform")} for m in _cac_kiem_tra],
    }


def co_kiem_tra(ma: str) -> bool:
    return ma in _theo_ma


def chay(ma: str, boi_canh: dict | None = None) -> dict:
    """Chạy một kiểm tra. Mọi lỗi của hàm kiểm tra đều thành trạng thái `fail` kèm lý do, không bao giờ ném ra ngoài."""
    muc = _theo_ma[ma]
    bat_dau = time.perf_counter()
    try:
        trang_thai, chi_tiet, *goi_y = muc["ham"](boi_canh or {})
    except Exception as e:
        trang_thai, chi_tiet, goi_y = LOI, _mo_ta_loi(e), []
    return {"id": ma, "status": trang_thai, "detail": str(chi_tiet)[:CHI_TIET_TOI_DA], "hint": goi_y[0] if goi_y else "",
            "ms": int((time.perf_counter() - bat_dau) * 1000)}
