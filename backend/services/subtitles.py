"""Lấy phụ đề YouTube (gốc và bản tiếng Việt của người đăng tải nếu có)."""

import html
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

import yt_dlp
from yt_dlp.networking import Request

from backend.services.platforms import cookie_opts


# ---------------------------------------------------------------------------
# Phụ đề (chỉ YouTube): lấy phụ đề gốc, kèm bản tiếng Việt nếu người đăng đã có sẵn.
# Bản tiếng Việt do YouTube tự dịch bị chặn 429 nên không dùng; phần dịch làm ở /api/translate.
# ---------------------------------------------------------------------------
SUBTITLE_MAX_CUES = 1500

SUBTITLE_MAX_CHARS = 300


def _parse_srv1(xml_text: str) -> list:
    """Đọc phụ đề dạng srv1 (XML) thành danh sách [bắt đầu (giây), độ dài (giây), nội dung]."""
    cues = []
    for node in ET.fromstring(xml_text).iter("text"):
        text = html.unescape("".join(node.itertext())).replace("\n", " ").strip()
        if text:
            cues.append([
                round(float(node.get("start", 0)), 2),
                round(float(node.get("dur", 0)), 2),
                text[:SUBTITLE_MAX_CHARS],
            ])
    return cues[:SUBTITLE_MAX_CUES]


def _fetch_track(ydl, formats: list):
    fmt = next((f for f in formats if f.get("ext") == "srv1"), None)
    if not fmt or not (urlparse(fmt.get("url", "")).hostname or "").endswith("youtube.com"):
        return None
    return _parse_srv1(ydl.urlopen(Request(fmt["url"])).read().decode("utf-8"))


def _pick_source(subs: dict, auto: dict, lang: str):
    """Chọn phụ đề gốc: ưu tiên bản người đăng theo ngôn ngữ video, rồi bản tự động gốc."""
    manual = [k for k in subs if k != "live_chat"]
    cands = []
    if lang:
        cands += [("manual", k) for k in manual if k.split("-")[0] == lang]
        cands += [("auto", f"{lang}-orig"), ("auto", lang)]
    cands += [("manual", "en")] + [("manual", k) for k in manual[:1]]
    cands += [("auto", k) for k in auto if k.endswith("-orig")]
    for kind, key in cands:
        formats = (subs if kind == "manual" else auto).get(key)
        if formats:
            return kind, key, formats
    return None


def get_subtitles(url: str) -> dict:
    opts = {
        "quiet": True,
        "skip_download": True,
        "noplaylist": True,
        "cachedir": False,
        "socket_timeout": 25,
        **cookie_opts("YouTube"),
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        subs = info.get("subtitles") or {}
        auto = info.get("automatic_captions") or {}
        lang = (info.get("language") or "").split("-")[0]
        picked = _pick_source(subs, auto, lang)
        if not picked:
            return {"title": info.get("title"), "source": None, "vi": None}
        kind, key, formats = picked
        cues = _fetch_track(ydl, formats)
        source = {"lang": key.replace("-orig", ""), "kind": kind, "cues": cues or []}

        vi = None
        if source["lang"].split("-")[0] != "vi":
            vi_key = next((k for k in subs if k.split("-")[0] == "vi"), None)
            if vi_key:
                vi_cues = _fetch_track(ydl, subs[vi_key])
                if vi_cues:
                    vi = {"lang": vi_key, "kind": "manual", "cues": vi_cues}
    return {"title": info.get("title"), "source": source, "vi": vi}
