"""Nghe thử giọng đọc bằng văn bản người dùng dán vào (trong Cài đặt, bấm loa cạnh ô chọn giọng).

Văn bản thường là vài dòng lời thoại copy từ một bảng phụ đề nên có số thứ tự dòng và mốc thời gian .srt xen giữa: các dòng đó bị bỏ. Phần còn lại chia
thành từng dòng, mỗi dòng đọc riêng bằng ĐÚNG đường đọc của lồng tiếng (`long_tieng._tts_all`: edge-tts đọc song song, VieNeu qua nhóm tiến trình riêng,
cùng cách chỉnh tốc độ), nên nghe thử giống hệt lúc chạy thật. Các dòng ghép lại thành một file wav có khoảng nghỉ ngắn giữa các dòng.
"""

import array
import asyncio
import io
from pathlib import Path
import re
import sys
import tempfile
import textwrap
import wave

from backend.services.giong_noi import long_tieng

TOI_DA_KY_TU = 1200            # tổng ký tự đọc thử (cắt ở ranh giới dòng): VieNeu mất ~2 giây một dòng, nghe thử không cần đọc cả bài
TOI_DA_DONG = 40
TOI_DA_MOT_DONG = 300          # dòng dài hơn thì chia ở khoảng trắng (VieNeu đọc dòng dài nhất ~256 ký tự, xem giong_vieneu)
NGHI_GIUA_DONG = 0.35          # giây lặng chèn giữa hai dòng

_DONG_SO = re.compile(r"^\d+$")                                                                     # số thứ tự dòng (copy từ bảng phụ đề)
_DONG_MOC = re.compile(r"^\d{1,2}:\d{2}:\d{2}[.,]\d{1,3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[.,]\d{1,3}.*$")   # mốc thời gian .srt
_KY_TU_DIEU_KHIEN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def chuan_bi_van_ban(van_ban: str) -> tuple:
    """(các dòng sẽ đọc, tổng số dòng có chữ): bỏ dòng trống, dòng chỉ có số, mốc thời gian .srt, tiêu đề WEBVTT và dòng không có chữ hay số nào (♪, …);
    gộp khoảng trắng, chia dòng quá dài; chỉ lấy các dòng đầu cho tới khi đủ `TOI_DA_KY_TU` ký tự hoặc `TOI_DA_DONG` dòng (không bao giờ cắt giữa dòng)."""
    dong: list = []
    for tho in str(van_ban or "").splitlines():
        s = " ".join(_KY_TU_DIEU_KHIEN.sub(" ", tho).split())
        if not s or _DONG_SO.match(s) or _DONG_MOC.match(s) or s.upper() == "WEBVTT" or not long_tieng._speakable(s):
            continue
        dong.extend(textwrap.wrap(s, TOI_DA_MOT_DONG) or [s])
    chon: list = []
    so_ky_tu = 0
    for d in dong:
        if chon and (so_ky_tu + len(d) > TOI_DA_KY_TU or len(chon) >= TOI_DA_DONG):
            break
        chon.append(d)
        so_ky_tu += len(d)
    return chon, len(dong)


async def doc_thu(cac_dong: list, giong: str, toc_do: int) -> tuple:
    """Đọc từng dòng bằng `giong` rồi ghép thành MỘT file wav (đơn âm, `long_tieng.SAMPLE_RATE`) có khoảng nghỉ giữa các dòng. Trả (wav, số dòng đã đọc được).
    Dòng đọc lỗi thì bỏ qua; không đọc được dòng nào thì ném RuntimeError (thông báo tiếng Việt, hiển thị được; VieNeu chưa cấu hình cũng ra đây)."""
    toc = long_tieng.SAMPLE_RATE
    with tempfile.TemporaryDirectory() as td:
        muc = [(d, Path(td) / f"{i}.mp3") for i, d in enumerate(cac_dong)]
        duong_dan = await long_tieng._tts_all(muc, giong, {}, lambda _tien_do: None, toc_do)
        pcm = array.array("h")
        nghi = array.array("h", bytes(2 * int(toc * NGHI_GIUA_DONG)))
        so_doc = 0
        for p in duong_dan:
            if not p:
                continue
            doan = await asyncio.to_thread(long_tieng._decode_pcm, p)
            if not len(doan):
                continue
            if so_doc:
                pcm.extend(nghi)
            pcm.extend(doan)
            so_doc += 1
    if not so_doc:
        raise RuntimeError("Không đọc được dòng nào (giọng edge-tts cần mạng, giọng VieNeu cần cấu hình).")
    if sys.byteorder == "big":
        pcm.byteswap()                                           # wav lưu little-endian
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(toc)
        w.writeframes(pcm.tobytes())
    return out.getvalue(), so_doc
