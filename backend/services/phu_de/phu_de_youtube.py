"""Lấy phụ đề YouTube (gốc và bản tiếng Việt của người đăng tải nếu có)."""

import html
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

import yt_dlp
from yt_dlp.networking import Request

from backend.services.tai_ve.nen_tang import tuy_chon_ytdlp


# ---------------------------------------------------------------------------
# Phụ đề (chỉ YouTube): lấy phụ đề gốc, kèm bản tiếng Việt nếu người đăng đã có sẵn.
# Bản tiếng Việt do YouTube tự dịch bị chặn 429 nên không dùng; phần dịch làm ở /api/translate.
# ---------------------------------------------------------------------------
SO_DONG_PHU_DE_TOI_DA = 1500

SO_KY_TU_PHU_DE_TOI_DA = 300


def _doc_phu_de_srv1(van_ban_xml: str) -> list:
    """Đọc phụ đề dạng srv1 (XML) thành danh sách [bắt đầu (giây), độ dài (giây), nội dung]."""
    cac_dong = []
    for nut in ET.fromstring(van_ban_xml).iter("text"):
        noi_dung = html.unescape("".join(nut.itertext())).replace("\n", " ").strip()
        if noi_dung:
            cac_dong.append([
                round(float(nut.get("start", 0)), 2),
                round(float(nut.get("dur", 0)), 2),
                noi_dung[:SO_KY_TU_PHU_DE_TOI_DA],
            ])
    return cac_dong[:SO_DONG_PHU_DE_TOI_DA]


def _tai_ban_phu_de(phien_tai, cac_dinh_dang: list):
    dinh_dang = next((muc for muc in cac_dinh_dang if muc.get("ext") == "srv1"), None)
    if not dinh_dang or not (urlparse(dinh_dang.get("url", "")).hostname or "").endswith("youtube.com"):
        return None
    return _doc_phu_de_srv1(phien_tai.urlopen(Request(dinh_dang["url"])).read().decode("utf-8"))


def _chon_nguon_phu_de(phu_de_thu_cong: dict, phu_de_tu_dong: dict, ngon_ngu: str):
    """Chọn phụ đề gốc: ưu tiên bản người đăng theo ngôn ngữ video, rồi bản tự động gốc."""
    ma_thu_cong = [ma for ma in phu_de_thu_cong if ma != "live_chat"]
    cac_ung_vien = []
    if ngon_ngu:
        cac_ung_vien += [("manual", ma) for ma in ma_thu_cong if ma.split("-")[0] == ngon_ngu]
        cac_ung_vien += [("auto", f"{ngon_ngu}-orig"), ("auto", ngon_ngu)]
    cac_ung_vien += [("manual", "en")] + [("manual", ma) for ma in ma_thu_cong[:1]]
    cac_ung_vien += [("auto", ma) for ma in phu_de_tu_dong if ma.endswith("-orig")]
    for loai, ma in cac_ung_vien:
        cac_dinh_dang = (phu_de_thu_cong if loai == "manual" else phu_de_tu_dong).get(ma)
        if cac_dinh_dang:
            return loai, ma, cac_dinh_dang
    return None


def lay_phu_de_youtube(lien_ket: str) -> dict:
    """Lấy phụ đề gốc và bản tiếng Việt do người đăng tải nếu có."""
    tuy_chon = {
        "quiet": True,
        "skip_download": True,
        "noplaylist": True,
        "cachedir": False,
        "socket_timeout": 25,
        **tuy_chon_ytdlp("YouTube"),
    }
    with yt_dlp.YoutubeDL(tuy_chon) as phien_tai:
        thong_tin = phien_tai.extract_info(lien_ket, download=False)
        phu_de_thu_cong = thong_tin.get("subtitles") or {}
        phu_de_tu_dong = thong_tin.get("automatic_captions") or {}
        ngon_ngu = (thong_tin.get("language") or "").split("-")[0]
        nguon_da_chon = _chon_nguon_phu_de(phu_de_thu_cong, phu_de_tu_dong, ngon_ngu)
        if not nguon_da_chon:
            return {"title": thong_tin.get("title"), "source": None, "vi": None}
        loai, ma, cac_dinh_dang = nguon_da_chon
        cac_dong = _tai_ban_phu_de(phien_tai, cac_dinh_dang)
        nguon = {"lang": ma.replace("-orig", ""), "kind": loai, "cues": cac_dong or []}

        tieng_viet = None
        if nguon["lang"].split("-")[0] != "vi":
            ma_tieng_viet = next((ma for ma in phu_de_thu_cong if ma.split("-")[0] == "vi"), None)
            if ma_tieng_viet:
                cac_dong_tieng_viet = _tai_ban_phu_de(phien_tai, phu_de_thu_cong[ma_tieng_viet])
                if cac_dong_tieng_viet:
                    tieng_viet = {"lang": ma_tieng_viet, "kind": "manual", "cues": cac_dong_tieng_viet}
    return {"title": thong_tin.get("title"), "source": nguon, "vi": tieng_viet}
