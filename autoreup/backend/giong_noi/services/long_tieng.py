"""Lồng tiếng đa ngôn ngữ: dịch, giọng đọc edge-tts, khớp thời lượng và ghép luồng tiếng."""

import array
import asyncio
from concurrent.futures import ThreadPoolExecutor, as_completed, wait as cho_xong
import hashlib
import json
import math
import os
import queue
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import threading
import time
import wave
import zipfile

from backend.dung_video.models.chinh_sua import EditJob, EditLogo, EditRegion, EditSource, SubStyle
from backend.giong_noi.models.long_tieng import DubJob
from backend.phu_de.services import che_phu_de, dot_phu_de
from backend.dung_video.services.bien_tap import (WM_DOI_CHO_MAC_DINH_PHUT, _build_ffmpeg, _loc_hinh, _region_filter, anh_xa_y_dau_ra, chuan_bi_vung_dong,
                                                  doi_ten_nhan, hinh_hoc_dau_ra, khung_xuat, vung_dong)
from backend.dung_video.services import thu_vien_logo, tim_chu_can_che
from backend.kho_video.services import kho
from backend.giong_noi.services import cam_xuc, giong_vieneu
from fastapi import HTTPException

from backend.shared.tac_vu.co_so_tac_vu import bi_cat_khi_khoi_dong, _co_the_tiep_tuc, _kiem_tra_huy, _cac_tac_vu, _khoa_bien_tap, _cac_tep_tai_len, _tac_vu_moi, _xoa_tac_vu, _yeu_cau_bien_tap, _giai_nguon, _luu_tac_vu, _lay_bo_loc_ffmpeg, _tuy_chon_dau_vao_ffmpeg, _do_file, _chay_tien_trinh, _thoi_gian_srt, tom_tat_loi_ffmpeg
from backend.shared.constants.cau_hinh import THU_MUC_BIEN_TAP, FFMPEG
from backend.database.luu_tru import tao_ma_moi
from backend.giong_noi.services.nhan_dang_giong import WHISPER_BIN, _stt_api_configured, _transcribe, _whisper_model_path
from backend.ai.services import chatgpt_web
from backend.ai.services.dich import GENRES, TRANSLATE_BATCH, TRANSLATE_MAX_ITEMS, TRINH_WEB, current_engine, engine_name, shorten_texts, translate_texts, video_context
from backend.ai.services import chat_web
from backend.ai.services import dich_dai, dich_som
from backend.ai.services.dich_dai import translate_series


DUB_MAX_CUES = 12000         # ~6 giờ thoại dày (15/12/2026 nâng từ 6000 vì có video 5 giờ); vượt thì báo lỗi rõ ràng (không cắt im lặng phần sau)

SAMPLE_RATE = 24000

# mã ngôn ngữ -> (mã cho bộ dịch, vùng giọng đọc ưu tiên, mã ISO-639-2 cho mp4, tên hiển thị)
DUB_LANGS = {
    "vi": ("vi", "vi-VN", "vie", "Tiếng Việt"), "en": ("en", "en-US", "eng", "Tiếng Anh"),
    "es": ("es", "es-ES", "spa", "Tiếng Tây Ban Nha"), "pt": ("pt", "pt-BR", "por", "Tiếng Bồ Đào Nha"),
    "id": ("id", "id-ID", "ind", "Tiếng Indonesia"), "de": ("de", "de-DE", "deu", "Tiếng Đức"),
    "fr": ("fr", "fr-FR", "fra", "Tiếng Pháp"), "it": ("it", "it-IT", "ita", "Tiếng Ý"),
    "tr": ("tr", "tr-TR", "tur", "Tiếng Thổ Nhĩ Kỳ"), "ru": ("ru", "ru-RU", "rus", "Tiếng Nga"),
    "ar": ("ar", "ar-SA", "ara", "Tiếng Ả Rập"), "hi": ("hi", "hi-IN", "hin", "Tiếng Hindi (Ấn Độ)"),
    "th": ("th", "th-TH", "tha", "Tiếng Thái"), "ko": ("ko", "ko-KR", "kor", "Tiếng Hàn"),
    "zh": ("zh-CN", "zh-CN", "zho", "Tiếng Trung (giản thể)"), "ja": ("ja", "ja-JP", "jpn", "Tiếng Nhật"),
}

DUB_MAX_LANGS = len(DUB_LANGS)


def srt_locale(code: str, facebook: bool) -> str:
    """Mã ngôn ngữ đặt trong tên file .srt. Mặc định giữ nguyên (vi, en); kiểu Facebook là ngôn ngữ_QUỐC GIA (vi_VN, en_US).
    Ngôn ngữ ngoài bảng DUB_LANGS không biết mã quốc gia nên giữ nguyên."""
    if not facebook:
        return code
    entry = DUB_LANGS.get(re.split(r"[-_]", code)[0].lower())
    return entry[1].replace("-", "_") if entry else code

# Câu mẫu để nghe thử giọng đọc (mỗi ngôn ngữ một câu)
DUB_SAMPLES = {
    "vi": "Xin chào, đây là giọng đọc mẫu của AutoReup.",
    "en": "Hello, this is a sample voice from AutoReup.",
    "es": "Hola, esta es una voz de ejemplo de AutoReup.",
    "pt": "Olá, esta é uma voz de exemplo do AutoReup.",
    "id": "Halo, ini adalah suara contoh dari AutoReup.",
    "de": "Hallo, dies ist eine Beispielstimme von AutoReup.",
    "fr": "Bonjour, ceci est un exemple de voix de AutoReup.",
    "it": "Ciao, questa è una voce di esempio di AutoReup.",
    "tr": "Merhaba, bu AutoReup'ten bir örnek sestir.",
    "ru": "Здравствуйте, это пример голоса AutoReup.",
    "ar": "مرحبًا، هذا صوت تجريبي من AutoReup.",
    "hi": "नमस्ते, यह AutoReup की नमूना आवाज़ है।",
    "th": "สวัสดี นี่คือเสียงตัวอย่างจาก AutoReup",
    "ko": "안녕하세요, AutoReup의 샘플 음성입니다.",
    "zh": "你好，这是 AutoReup 的示范语音。",
    "ja": "こんにちは、これは AutoReup のサンプル音声です。",
}

# Số ngôn ngữ xử lý song song và số dòng đọc giọng cùng lúc cho mỗi ngôn ngữ (đặt DUB_PARALLEL=1 nếu bị giới hạn tốc độ)
DUB_PARALLEL = max(1, min(6, int(os.environ.get("DUB_PARALLEL", "3") or 3)))
DUB_TTS_CONCURRENCY = max(1, min(10, int(os.environ.get("DUB_TTS_CONCURRENCY", "5") or 5)))

DUB_RATE_LIMIT = 50                     # tốc độ đọc chỉnh trong khoảng ±50%

# Quá tỷ lệ này số dòng không đọc được (sau khi đã thử lại) thì tác vụ lỗi, để video thiếu giọng không bị báo "xong"
TTS_MAX_FAIL = 0.1


def _loudness_target() -> float:
    """Độ to đích (LUFS) của mỗi bản tiếng lồng; DUB_LOUDNESS=0 tắt chuẩn hoá. Giá trị sai thì dùng -16."""
    try:
        v = float(os.environ.get("DUB_LOUDNESS", "-16") or 0)
    except ValueError:
        return -16.0
    return max(-40.0, min(-8.0, v)) if v else 0.0


LOUDNESS_TARGET = _loudness_target()

_voices_cache: list | None = None


def _tts_installed() -> bool:
    try:
        import edge_tts  # noqa: F401
        return True
    except Exception:
        return False


# ----- Lồng tiếng -----
async def _list_voices() -> list:
    global _voices_cache
    if _voices_cache is None:
        import edge_tts
        _voices_cache = await edge_tts.list_voices()
    return _voices_cache


def _voice_ok(voices: list, lang: str, name: str) -> bool:
    """Giọng phải có trong danh sách edge-tts (hoặc VieNeu, chỉ cho tiếng Việt) và thuộc đúng ngôn ngữ (tránh nhận tên giọng tuỳ ý)."""
    if name.startswith(giong_vieneu.TIEN_TO):
        return lang == "vi" and giong_vieneu.giong_hop_le(name)
    prefix = DUB_LANGS[lang][1].split("-")[0]
    return any(v["ShortName"] == name and v["Locale"].split("-")[0] == prefix for v in voices)


def _voice_label(voice: str) -> str:
    """Tên ngắn của giọng để hiện trong tiến độ và lỗi (HoaiMy, Trúc Ly...)."""
    return giong_vieneu.nhan_giong(voice) if voice.startswith(giong_vieneu.TIEN_TO) else voice.split("-")[-1].replace("Neural", "")


def _tempo_filter(tempo: float) -> str:
    """Bộ lọc ffmpeg đổi tốc độ giọng đọc mà giữ cao độ. Dùng rubberband (nghe tự nhiên hơn atempo khi tăng tốc nhiều, đo trên
    máy này: thêm ~75 ms mỗi dòng) nếu ffmpeg có; không có hoặc đặt DUB_STRETCH=atempo thì dùng atempo."""
    if os.environ.get("DUB_STRETCH", "auto").lower() != "atempo" and "rubberband" in _lay_bo_loc_ffmpeg():
        return f"rubberband=tempo={tempo:.3f}:formant=preserved"
    return f"atempo={tempo:.3f}"


def _set_tempo(wav: Path, rate: int) -> None:
    """Chỉnh tốc độ đọc của giọng VieNeu (mô hình không có tham số tốc độ như edge-tts), giữ cao độ."""
    if not rate:
        return
    tmp = wav.with_name(wav.stem + ".t.wav")
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(wav),
                    "-filter:a", _tempo_filter(1 + rate / 100), str(tmp)], check=True, capture_output=True)
    os.replace(tmp, wav)


def _bo_loc_giong(rate: int, cao_do: float, am_luong: float) -> str | None:
    """Chuỗi bộ lọc ffmpeg cho một dòng VieNeu: tốc độ (`rate` %), cao độ (nửa cung) và âm lượng (dB), None khi không có gì phải đổi. Có đổi cao độ và ffmpeg có
    rubberband thì MỘT bộ lọc làm cả tốc độ lẫn cao độ (giữ formant, giọng không bị the thé); không có rubberband thì chỉ đổi tốc độ và âm lượng (cao độ bị bỏ qua).
    Âm lượng tăng thì chặn đỉnh bằng `alimiter` (`level=0` là BẮT BUỘC: mặc định nó tự nâng mức lên 0 dB) để wav ghi ra không bị cắt đỉnh."""
    loc = []
    co_rb = "rubberband" in _lay_bo_loc_ffmpeg()
    if cao_do and co_rb:
        loc.append(f"rubberband=tempo={1 + rate / 100:.3f}:pitch={2 ** (cao_do / 12):.4f}:formant=preserved")
    elif rate:
        loc.append(_tempo_filter(1 + rate / 100))
    if am_luong:
        loc.append(f"volume={am_luong:.2f}dB")
        if am_luong > 0:
            loc.append("alimiter=limit=0.97:level=0")
    return ",".join(loc) or None


def _chinh_giong(wav: Path, rate: int, cao_do: float = 0.0, am_luong: float = 0.0) -> None:
    """Đổi tốc độ, cao độ và âm lượng của một dòng VieNeu đã đọc (một lần ffmpeg). `_set_tempo` là trường hợp chỉ đổi tốc độ."""
    loc = _bo_loc_giong(rate, cao_do, am_luong)
    if not loc:
        return
    tmp = wav.with_name(wav.stem + ".t.wav")
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(wav), "-filter:a", loc, str(tmp)], check=True, capture_output=True)
    os.replace(tmp, wav)


def _vieneu_line(text: str, voice: str, wav: Path, rate: int, nhan: str | None = None) -> bool:
    """Đọc một dòng bằng VieNeu, thử lại một lần khi dòng lỗi. Không dùng được VieNeu thì ném giong_vieneu.KhongSanSang.
    `nhan` = nhãn cảm xúc của dòng (xem `cam_xuc`): khác bình thường thì đổi tốc độ, cao độ, âm lượng bằng MỘT lần ffmpeg (mô hình không có tham số biểu cảm)."""
    for _ in range(2):
        try:
            if giong_vieneu.tong_hop_giong(text, voice, wav):
                if nhan and nhan != cam_xuc.MAC_DINH:
                    toc, nua_cung, db = cam_xuc.thong_so(nhan)
                    _chinh_giong(wav, max(-50, min(50, rate + toc)), nua_cung, db)
                else:
                    _set_tempo(wav, rate)
                return True
        except (subprocess.CalledProcessError, OSError):
            pass
    return False


async def _synthesize_sample(text: str, voice: str, rate: int) -> bytes:
    if voice.startswith(giong_vieneu.TIEN_TO):                 # WAV (edge-tts trả mp3)
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "sample.wav"
            if not await asyncio.to_thread(_vieneu_line, text, voice, wav, rate):
                return b""
            return wav.read_bytes()
    import edge_tts
    out = bytearray()
    async for chunk in edge_tts.Communicate(text, voice, rate=f"{rate:+d}%").stream():
        if chunk["type"] == "audio":
            out += chunk["data"]
    return bytes(out)


def _pick_voice(voices: list, locale: str, gender: str) -> str | None:
    prefix = locale.split("-")[0]
    if prefix == "vi" and giong_vieneu.san_sang():            # tiếng Việt: ưu tiên giọng VieNeu (Trúc Ly nữ, Adam bựa nam)
        return giong_vieneu.giong_mac_dinh(gender)
    pool = [v for v in voices if v["Locale"] == locale] or [v for v in voices if v["Locale"].split("-")[0] == prefix]
    same = [v for v in pool if v["Gender"] == gender]
    pick = (same or pool or [None])[0]
    return pick["ShortName"] if pick else None


async def _tts_all(items: list, voice: str, job: dict, on_progress, rate: int = 0, nhan_dong: list | None = None) -> list:
    """Đọc từng dòng thành file mp3 (song song theo DUB_TTS_CONCURRENCY); dòng lỗi trả None.
    Giọng VieNeu (tiền tố `vieneu:`) chạy tuần tự qua một tiến trình riêng và ghi file wav cạnh đường dẫn mp3 đã định.
    `nhan_dong` (tuỳ chọn, cùng thứ tự `items`) = nhãn cảm xúc từng dòng: edge-tts nhận tốc độ/cao độ/âm lượng theo nhãn; không truyền thì đọc đều như cũ."""
    if voice.startswith(giong_vieneu.TIEN_TO):
        return await _tts_all_vieneu(items, voice, job, on_progress, rate, **({"nhan_dong": nhan_dong} if nhan_dong else {}))
    import edge_tts
    sem = asyncio.Semaphore(DUB_TTS_CONCURRENCY)
    done = 0

    async def one(idx: int, text: str, path: Path):
        nonlocal done
        nhan = nhan_dong[idx] if nhan_dong else None
        tham_so = cam_xuc.cho_edge(nhan, rate) if nhan and nhan != cam_xuc.MAC_DINH else {"rate": f"{rate:+d}%"}
        async with sem:
            if job.get("cancel"):
                return None
            if not _speakable(text):
                done += 1
                on_progress(done / len(items))
                return None
            for attempt in range(3):
                try:
                    await edge_tts.Communicate(text, voice, **tham_so).save(str(path))
                    ok = path.exists() and path.stat().st_size > 0
                    break
                except Exception:
                    ok = False
                    await asyncio.sleep(0.8 * (attempt + 1))
            done += 1
            on_progress(done / len(items))
            return str(path) if ok else None

    return await asyncio.gather(*(one(i, t, p) for i, (t, p) in enumerate(items)))


async def _tts_theo_giong(items: list, giong_tung_dong: list, job: dict, on_progress, rate: int = 0, nhan_dong: list | None = None) -> list:
    """Như `_tts_all` nhưng mỗi dòng có giọng riêng (`giong_tung_dong[i]`): các dòng cùng giọng được đọc chung một lượt, lần lượt từng
    giọng. Chỉ một giọng thì chính là `_tts_all`. Trả đường dẫn theo đúng thứ tự `items`. `nhan_dong` (tuỳ chọn) = nhãn cảm xúc từng dòng, chỉ được truyền
    xuống `_tts_all` khi có (các hàm giả thay `_tts_all` trong test có chữ ký cố định)."""
    nhom: dict = {}
    for i, g in enumerate(giong_tung_dong):
        nhom.setdefault(g, []).append(i)

    def them_nhan(chi_so: list | None = None) -> dict:
        if not nhan_dong:
            return {}
        return {"nhan_dong": list(nhan_dong) if chi_so is None else [nhan_dong[i] for i in chi_so]}
    if len(nhom) <= 1:
        return await _tts_all(items, next(iter(nhom)) if nhom else "", job, on_progress, rate, **them_nhan()) if items else []
    out: list = [None] * len(items)
    xong = 0
    for giong, chi_so in nhom.items():
        phan = await _tts_all([items[i] for i in chi_so], giong, job,
                              lambda f, truoc=xong, n=len(chi_so): on_progress((truoc + f * n) / len(items)), rate, **them_nhan(chi_so))
        for i, p in zip(chi_so, phan):
            out[i] = p
        xong += len(chi_so)
    return out


async def _tts_all_vieneu(items: list, voice: str, job: dict, on_progress, rate: int, nhan_dong: list | None = None) -> list:
    """Các dòng lấy lần lượt từ một hàng đợi chung: mỗi tiến trình VieNeu rảnh nhận dòng kế tiếp (`giong_vieneu.so_tien_trinh()`
    tiến trình chạy song song). Kết quả vẫn xếp đúng thứ tự `items`. `nhan_dong` (tuỳ chọn): nhãn cảm xúc từng dòng, áp bằng ffmpeg sau khi đọc (`_vieneu_line`)."""
    out: list = [None] * len(items)
    sem = asyncio.Semaphore(giong_vieneu.so_tien_trinh())
    done = 0

    async def one(i: int, text: str, path: Path) -> None:
        nonlocal done
        wav = Path(path).with_suffix(".wav")
        ok = False
        async with sem:
            if not job.get("cancel") and _speakable(text):      # dòng chỉ có ♪, … thì không có gì để đọc
                try:
                    nhan = nhan_dong[i] if nhan_dong else None
                    ok = await asyncio.to_thread(_vieneu_line, text, voice, wav, rate, *((nhan,) if nhan and nhan != cam_xuc.MAC_DINH else ()))
                except giong_vieneu.KhongSanSang as e:
                    raise RuntimeError(f"{e} Chọn giọng HoaiMy/NamMinh trong Cài đặt hoặc kiểm tra cấu hình VieNeu.") from e
        out[i] = str(wav) if ok else None
        done += 1
        on_progress(done / len(items))

    await asyncio.gather(*(one(i, t, p) for i, (t, p) in enumerate(items)))
    return out


def _khoa_dong(giong: str, rate: int, text: str, nhan: str | None = None) -> str:
    """Khoá của MỘT dòng đã đọc: cùng giọng, tốc độ, chữ (và nhãn cảm xúc) thì cùng tiếng (không phụ thuộc nhạc nền, âm lượng, độ dài video...). Nhãn chỉ vào khoá khi
    KHÁC bình thường, nên khoá của mọi dòng đã đọc kiểu cũ (không biểu cảm) không đổi và vẫn dùng lại được. Dòng có nhãn còn kèm cường độ cảm xúc (`DUB_CAM_XUC_CUONG_DO`) khi khác 1
    (14/11/2026): trước đó đổi cường độ mà video đã đọc rồi thì dòng cũ vẫn được dùng lại, thử cường độ mới không thấy gì đổi; dòng bình thường không phụ thuộc cường độ nên không đổi khoá."""
    phan = [1, giong, rate, text]
    if nhan and nhan != cam_xuc.MAC_DINH:
        phan.append(nhan)
        cuong = cam_xuc.cuong_do()
        if cuong != 1.0:
            phan.append(cuong)
    return hashlib.sha1(json.dumps(phan, ensure_ascii=False).encode("utf-8")).hexdigest()


def _luu_cac_dong(lib_item: str, cac_dong: list) -> None:
    """Lưu các dòng vừa đọc (danh sách (khoá, đường dẫn)) cạnh video. File wav của VieNeu nén sang flac (nhỏ hơn nhiều, ffmpeg
    giải mã như cũ); lỗi lưu bỏ qua vì chỉ là bộ nhớ đệm."""
    def luu(khoa: str, nguon: str) -> None:
        src = Path(nguon)
        tam = None
        try:
            if src.suffix.lower() == ".wav":
                tam = src.with_name(src.stem + ".luu.flac")
                subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(src), "-c:a", "flac", str(tam)],
                               check=True, capture_output=True)
                src = tam
            kho.save_line(lib_item, khoa, src)
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            if tam is not None:
                tam.unlink(missing_ok=True)
    with ThreadPoolExecutor(DECODE_WORKERS) as ex:
        list(ex.map(lambda kp: luu(*kp), cac_dong))


async def _tts_co_nho(lib_item: str | None, items: list, giong_tung_dong: list, job: dict, on_progress, rate: int = 0, nhan_dong: list | None = None) -> list:
    """Như `_tts_theo_giong` nhưng có bộ nhớ đệm từng dòng cạnh video (mục Kho `lib_item`): dòng đã đọc ở lần trước với đúng giọng,
    tốc độ, chữ (và nhãn cảm xúc) thì lấy lại, chỉ phần còn thiếu mới đưa đi đọc rồi lưu. Không có mục Kho thì đọc hết như thường.
    `nhan_dong` (tuỳ chọn, cùng thứ tự `items`) chỉ được truyền xuống khi có."""
    def them_nhan(chi_so: list | None = None) -> dict:
        if not nhan_dong:
            return {}
        return {"nhan_dong": list(nhan_dong) if chi_so is None else [nhan_dong[i] for i in chi_so]}
    if not lib_item or not items:
        return await _tts_theo_giong(items, giong_tung_dong, job, on_progress, rate, **them_nhan())
    n = len(items)
    khoa = [_khoa_dong(g, rate, t, *((nhan_dong[i],) if nhan_dong else ())) for i, ((t, _), g) in enumerate(zip(items, giong_tung_dong))]
    out: list = [None] * n
    thieu = []
    for i, (_, path) in enumerate(items):
        co = kho.get_line(lib_item, khoa[i])
        if co is not None:
            dich = Path(path).with_suffix(co.suffix)
            shutil.copyfile(co, dich)
            out[i] = str(dich)
        else:
            thieu.append(i)
    if not thieu:
        on_progress(1.0)
        return out
    co_san = n - len(thieu)
    phan = await _tts_theo_giong([items[i] for i in thieu], [giong_tung_dong[i] for i in thieu], job,
                                 lambda f: on_progress((co_san + f * len(thieu)) / n), rate, **them_nhan(thieu))
    moi = []
    for i, p in zip(thieu, phan):
        out[i] = p
        if p:
            moi.append((khoa[i], p))
    if moi:
        await asyncio.to_thread(_luu_cac_dong, lib_item, moi)
    return out


LUOT_CHUAN_BI = 48                           # số dòng mỗi lượt đọc của việc chuẩn bị trước: đọc xong lượt nào lưu lượt đó


async def _tts_tung_luot(lib_item: str | None, items: list, giong_tung_dong: list, job: dict, on_progress, rate: int = 0, nhan_dong: list | None = None) -> list:
    """Như `_tts_co_nho` nhưng đọc từng lượt `LUOT_CHUAN_BI` dòng và kiểm huỷ giữa các lượt: việc chuẩn bị trước phải nhường máy bất cứ lúc nào mà giữ được
    phần đã đọc (`_tts_co_nho` chỉ lưu các dòng mới sau khi cả mẻ xong)."""
    out: list = []
    for lo in range(0, len(items), LUOT_CHUAN_BI):
        _kiem_tra_huy(job)
        hi = lo + LUOT_CHUAN_BI
        out += await _tts_co_nho(lib_item, items[lo:hi], giong_tung_dong[lo:hi], job,
                                 lambda f, lo=lo, n=len(items[lo:hi]): on_progress((lo + f * n) / len(items)), rate,
                                 **({"nhan_dong": list(nhan_dong[lo:hi])} if nhan_dong else {}))
    return out


DOC_SOM = os.environ.get("DUB_DOC_SOM", "1") != "0"                       # tắt (=0) để chỉ đọc giọng sau khi dịch xong như trước


class _NhanCamXuc:
    """Nhãn cảm xúc gắn ở luồng riêng, SONG SONG với dịch (11/12/2026; trước đó `_buoc_cam_xuc` chạy xong mới bắt đầu dịch, ~5 phút nằm thẳng trên đường găng
    của video 3 giờ). `lay(kiem)` chờ tới khi xong, gọi `kiem()` mỗi nhịp chờ (huỷ / tạm dừng / bộ đọc sớm phải dừng thì nó ném lỗi ra ngay), rồi trả nhãn
    (None = đọc đều) hoặc ném lại lỗi của luồng gắn nhãn (chỉ có thể là huỷ / tạm dừng: lỗi khác `_buoc_cam_xuc` đã tự nuốt và trả None)."""

    def __init__(self, ham):
        self._xong = threading.Event()
        self._kq = self._loi = None
        threading.Thread(target=self._chay, args=(ham,), name="clipnest-cam-xuc", daemon=True).start()

    def _chay(self, ham) -> None:
        try:
            self._kq = ham()
        except BaseException as e:
            self._loi = e
        finally:
            self._xong.set()

    def xong(self) -> bool:
        return self._xong.is_set()

    def lay(self, kiem=None) -> list | None:
        while not self._xong.wait(0.3):
            if kiem is not None:
                kiem()
        if self._loi is not None:                # nhiều luồng cùng chờ: mỗi luồng ném một lỗi mới (không ném chung một đối tượng lỗi giữa các luồng)
            raise RuntimeError(str(self._loi) or "Không gắn được nhãn cảm xúc") from self._loi
        return self._kq


class _JobPhu(dict):
    """Tác vụ con của một việc chạy song song trong tác vụ lồng tiếng: giữ `proc` RIÊNG (không ghi đè tiến trình của tác vụ chính) nhưng huỷ theo tác vụ chính,
    kể cả khi tác vụ chính lỗi hoặc tạm dừng."""

    def __init__(self, cha: dict):
        super().__init__()
        self.cha = cha

    def get(self, khoa, mac_dinh=None):
        if khoa == "cancel":
            return bool(self.cha.get("cancel")) or self.cha.get("status") in ("error", "done", "paused")
        return super().get(khoa, mac_dinh)


class _DoViTriPhuDe:
    """Dò vị trí phụ đề gốc từng lúc (`che_phu_de.cua_so_cho_muc`, để che khi dựng) ở luồng riêng SONG SONG với dịch và đọc giọng (14/12/2026; trước đó
    `quy_trinh._build_request` quét xong mới bắt đầu dịch). Chỉ bước dựng video cần kết quả nên `dien` chờ ở đó. Dò lỗi thì che bằng dải cố định như trước; chỉ việc
    huỷ / tạm dừng mới dừng tác vụ. Kết quả quét được lưu cạnh video (`kho.save_scan`) nên chạy tiếp hay chạy lại không phải quét lại."""
    TEN = "Dò vị trí phụ đề gốc từng lúc (để che khi dựng video)"

    def __init__(self, job: dict, item_id: str):
        self.job, self.item_id = job, item_id
        self._xong = threading.Event()
        self.cua_so: list | None = None
        _ghi_buoc(job, "phu-de-goc", self.TEN, status="running", percent=0, detail="Đang quét video tìm chỗ có phụ đề in trên hình (song song với dịch)")
        threading.Thread(target=self._chay, name="clipnest-do-phu-de", daemon=True).start()

    def _chay(self) -> None:
        phu, loi = _JobPhu(self.job), None
        try:
            self.cua_so = che_phu_de.cua_so_cho_muc(
                kho.get_item(self.item_id), phu, tien_do=lambda f: _ghi_buoc(self.job, "phu-de-goc", percent=max(0, min(100, round(f * 100)))))
        except Exception as e:
            loi = str(getattr(e, "detail", None) or e)
        finally:
            if not phu.get("cancel"):               # huỷ / lỗi / tạm dừng: tác vụ tự đóng các bước đang chạy, đừng ghi đè
                _ghi_buoc(self.job, "phu-de-goc", status="done", percent=100, detail=(
                    f"{len(self.cua_so)} đoạn che theo vị trí phụ đề từng lúc" if self.cua_so else
                    "Không dò được vị trí phụ đề: che bằng dải cố định ở đáy khung" + (f" ({loi[:100]})" if loi else "")))
            self._xong.set()

    def cho(self, kiem) -> None:
        while not self._xong.wait(0.3):
            kiem()

    def dien(self, req: DubJob) -> None:
        """Chờ dò xong rồi điền các đoạn che vào yêu cầu và vào bản yêu cầu đã lưu của tác vụ (`reusable_job` so với nó ở lần chạy lại)."""
        if not self._xong.is_set():
            self.job["stage"] = "Đang chờ dò xong vị trí phụ đề gốc..."
        self.cho(lambda: _kiem_tra_huy(self.job))
        _kiem_tra_huy(self.job)
        req.cover_subs = req.cover_subs.model_copy(update={"windows": self.cua_so})
        luu = (self.job.get("resume") or {}).get("req")
        if isinstance(luu, dict):
            luu["cover_subs"] = req.cover_subs.model_dump()
        if isinstance(self.job.get("meta"), dict):
            self.job["meta"]["coverAuto"] = bool(self.cua_so)


def _can_do_vi_tri(req: DubJob, lib_item: str | None) -> bool:
    """Tác vụ phải tự dò vị trí phụ đề gốc: có dựng video, có che phụ đề kiểu tự dò mà chưa có đoạn che nào, và nguồn là mục Kho (nơi lưu kết quả dò)."""
    return bool(lib_item and req.render and req.cover_subs and req.cover_subs.auto and req.cover_subs.windows is None)


class _DocSom:
    """Đọc giọng SỚM những dòng dịch đã ỔN ĐỊNH (chắc chắn là bản cuối, xem `dich_dai.translate_series(on_stable=)`) trong lúc phần còn lại còn đang dịch hay rà
    lại: lúc đó CPU rảnh vì chủ yếu chờ trang chat, trong khi đọc giọng là việc nặng nhất của cả quy trình. Kết quả vào bộ nhớ đệm từng dòng (`_khoa_dong`: giọng +
    tốc độ + chữ), nên lượt đọc chính sau khi dịch xong chỉ phải đọc phần còn thiếu, dòng nào đã đọc thì lấy lại ngay. Không bao giờ làm hỏng tác vụ: lỗi hay huỷ
    chỉ làm bộ đọc dừng, lượt chính đọc nốt như cũ. Chỉ có tác dụng khi có mục Kho (bộ nhớ đệm nằm cạnh video)."""
    LUOT = 24                                    # số dòng mỗi lượt đọc (đủ ngắn để dừng nhanh khi dịch xong)

    def __init__(self, lib_item: str, job: dict, giong_dong: list, rate: int, thu_muc: Path, nhan_dong=None):
        self.lib_item, self.job, self.giong, self.rate, self.thu_muc = lib_item, job, giong_dong, rate, thu_muc
        # nhãn cảm xúc từng dòng (cùng thứ tự `giong_dong`), None = đọc đều; hoặc HÀM chờ nhãn đang gắn song song với dịch (`_NhanCamXuc.lay`, 11/12/2026)
        self.nhan_dong = nhan_dong
        self._hang: "queue.Queue" = queue.Queue()
        self._dung = threading.Event()
        self._khoa = threading.Lock()
        self._da_dua: set = set()                # chỉ số dòng đã đưa vào hàng đợi: nhiều nguồn báo trùng thì chỉ đọc một lần
        self.so_dong_doc = 0
        self._luong = threading.Thread(target=self._chay, name="clipnest-doc-som", daemon=True)
        self._luong.start()

    def them(self, lo: int, dong: list) -> None:
        """Nhận các dòng ổn định bắt đầu từ chỉ số `lo` (gọi được từ nhiều luồng)."""
        if self._dung.is_set():
            return
        moi = []
        with self._khoa:
            for i, t in enumerate(dong):
                k = lo + i
                if 0 <= k < len(self.giong) and k not in self._da_dua and isinstance(t, str) and _speakable(t):
                    self._da_dua.add(k)
                    moi.append((k, t))
        if moi:
            self._hang.put(moi)

    def _het_gio(self) -> bool:
        # tác vụ không còn chạy (lỗi, huỷ, tạm dừng) cũng là lý do dừng: bộ đọc là luồng nền, không có chỗ nào khác báo cho nó
        return self._dung.is_set() or bool(self.job.get("cancel")) or self.job.get("status") != "running"

    def _nhan(self) -> list | None:
        """Nhãn cảm xúc để đọc. Nhãn còn đang gắn (song song với dịch) thì CHỜ: đọc trước khi có nhãn thì dòng có biểu cảm ra giọng đều và nằm sai khoá bộ
        nhớ (`_khoa_dong` có nhãn), lượt đọc chính phải đọc lại. Bộ đọc phải dừng (dịch xong, huỷ...) trong lúc chờ thì ném lỗi để `_chay` dừng."""
        if callable(self.nhan_dong):
            def kiem() -> None:
                if self._het_gio():
                    raise RuntimeError("Bộ đọc sớm đã dừng")
            self.nhan_dong = self.nhan_dong(kiem)
        return self.nhan_dong

    def _chay(self) -> None:
        while True:
            try:
                moi = self._hang.get(timeout=0.4)
            except queue.Empty:
                if self._het_gio():
                    return
                continue
            for lo in range(0, len(moi), self.LUOT):
                if self._het_gio():
                    return                       # phần còn lại để lượt đọc chính làm
                phan = moi[lo:lo + self.LUOT]
                try:
                    items = [(t, self.thu_muc / f"{k:04d}.mp3") for k, t in phan]
                    self.thu_muc.mkdir(exist_ok=True)
                    nhan = self._nhan()
                    them = {"nhan_dong": [nhan[k] for k, _ in phan]} if nhan else {}
                    asyncio.run(_tts_co_nho(self.lib_item, items, [self.giong[k] for k, _ in phan], self.job, lambda f: None, self.rate, **them))
                    self.so_dong_doc += len(phan)
                except BaseException:            # kể cả lỗi giọng đọc hay huỷ giữa chừng: dừng bộ đọc, KHÔNG làm hỏng bản dịch
                    return

    def ket_thuc(self, cho: float = 240.0) -> int:
        """Dừng bộ đọc (đợi lượt đang đọc dở xong, tối đa `cho` giây) rồi dọn thư mục tạm. Trả số dòng đã đọc sớm. Phải gọi TRƯỚC lượt đọc chính để hai bên không
        cùng đọc một dòng."""
        self._dung.set()
        self._luong.join(timeout=cho)
        shutil.rmtree(self.thu_muc, ignore_errors=True)
        return self.so_dong_doc


_KHONG_DOC_RE = re.compile(r"^[\s\(\[\{]*(?:âm\s*nhạc|nhạc|music|instrumental|bgm|♪)[\s\)\]\}]*$", re.IGNORECASE)


def _speakable(text: str) -> bool:
    """Dòng có chữ hoặc số để đọc (dòng chỉ có ♪, …, (âm nhạc), (nhạc) không có gì để đọc nên không tính là lỗi)."""
    t = (text or "").strip()
    if not t or _KHONG_DOC_RE.match(t):
        return False
    return bool(re.search(r"\w", t))


def _tts_failures(texts: list, paths: list) -> tuple:
    """(số dòng đọc lỗi, số dòng đáng lẽ phải có tiếng)."""
    idx = [i for i, t in enumerate(texts) if _speakable(t)]
    return len([i for i in idx if not paths[i]]), len(idx)


def _decode_pcm(path: str, tempo: float | None = None) -> "array.array":
    filt = ["-filter:a", _tempo_filter(tempo)] if tempo and abs(tempo - 1) > 0.01 else []
    out = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", path, *filt,
                          "-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "-"], capture_output=True).stdout
    pcm = array.array("h")
    pcm.frombytes(out[: len(out) // 2 * 2])
    return pcm


DECODE_WORKERS = 4                      # số ffmpeg giải mã các dòng đọc chạy cùng lúc


def _slot_limit(cues: list, i: int, total_sec: float) -> float:
    """Thời gian tối đa (giây) cho dòng đọc thứ i: khoảng của dòng, được tràn sang khoảng lặng phía sau."""
    start, slot = cues[i][0], max(cues[i][1], 0.3)
    nxt = cues[i + 1][0] if i + 1 < len(cues) else total_sec
    return max(slot, min(nxt - start, slot * 1.6))


# Dịch theo ngân sách thời lượng: giọng đọc dài hơn khoảng của dòng thì phải tăng tốc (nghe gấp). Dòng cần tăng tốc quá FIT_ABOVE
# lần được nhờ AI rút gọn cho vừa (còn cần tăng tối đa ~FIT_TARGET lần) rồi đọc lại riêng các dòng đó. CHỈ qua DeepSeek (quy ước
# dự án: AI ngoài ảnh bìa là DeepSeek); chưa bật DeepSeek thì bỏ qua bước này. Tắt hẳn bằng DUB_FIT=0.
FIT_ENABLED = os.environ.get("DUB_FIT", "1") != "0"


def _fit_available() -> bool:
    return FIT_ENABLED and (chatgpt_web.van_ban_san_sang() or chat_web.enabled())
FIT_ABOVE = 1.3
FIT_TARGET = 1.15
FIT_BATCH = 30


def _env_so(ten: str, mac_dinh: float, lo: float, hi: float) -> float:
    try:
        return max(lo, min(hi, float(os.environ.get(ten, "") or mac_dinh)))
    except ValueError:
        return mac_dinh


# Tối đa số dòng rút gọn cho mỗi ngôn ngữ (chặn tốn lượt AI với video dày thoại). 14/11/2026 nâng từ 60 lên 300 (người dùng: giọng "lúc nhanh lúc chậm, như người máy"): với video
# dài hàng trăm dòng, 60 dòng quá nhất được rút gọn còn phần còn lại (cứ dòng nào dài hơn khoảng thời gian gấp 1,3 đến 1,8 lần) vẫn bị nén tới 1,8 lần, xen giữa các dòng đọc đúng tốc độ tự nhiên.
# 300 dòng ~ 10 lượt hỏi AI (`FIT_BATCH` = 30 dòng một lượt). Chỉnh bằng DUB_FIT_MAX_LINES; chưa đo thời gian thật trên video dài.
FIT_MAX_LINES = int(_env_so("DUB_FIT_MAX_LINES", 300, 10, 2000))


def _toc_do_san() -> float:
    """Tốc độ SÀN (lần) áp cho MỌI dòng đọc, mặc định 1 = tắt (14/11/2026). Dòng ngắn đọc 1,0 lần còn dòng dài bị nén tới 1,8 lần nên nghe lúc chậm lúc nhanh; đặt DUB_TOC_DO_SAN=1.1
    (tối đa 1,4) để thu hẹp khoảng chênh đó bằng cách đọc nhanh nhẹ cả những dòng ngắn. Chưa nghe bằng tai nên mặc định tắt; đọc mỗi lần (không giữ trong hằng số) để đổi môi trường là có tác dụng."""
    return _env_so("DUB_TOC_DO_SAN", 1.0, 1.0, 1.4)


def _durations(paths: list) -> list:
    """Độ dài (giây) của từng đoạn đọc (None nếu dòng không có tiếng), giải mã song song."""
    def one(p):
        if not p:
            return None
        n = len(_decode_pcm(p))
        return n / SAMPLE_RATE if n else None
    with ThreadPoolExecutor(DECODE_WORKERS) as ex:
        return list(ex.map(one, paths))


def _fit_candidates(cues: list, texts: list, durs: list, total_sec: float) -> list:
    """[(chỉ số dòng, số ký tự tối đa)] của các dòng đọc quá dài so với khoảng cho phép, dòng quá nhất trước, tối đa FIT_MAX_LINES."""
    out = []
    for i, (text, d) in enumerate(zip(texts, durs)):
        if not d or not text:
            continue
        limit = _slot_limit(cues, i, total_sec)
        if d > limit * FIT_ABOVE:
            budget = max(6, int(len(text) * limit * FIT_TARGET / d))
            if budget < len(text):
                out.append((d / limit, i, budget))
    out.sort(reverse=True)
    return [(i, b) for _, i, b in out[:FIT_MAX_LINES]]


def _fit_to_slots(cues: list, texts: list, paths: list, total_sec: float, shorten, redo_tts) -> int:
    """Rút gọn các dòng quá dài và đọc lại; sửa `texts` và `paths` tại chỗ, trả số dòng đã được rút gọn.
    shorten(items) -> danh sách chữ mới (như translate.shorten_texts); redo_tts([(chữ, đường dẫn)]) -> đường dẫn mới hoặc None.
    Lỗi ở bất kỳ bước nào thì giữ nguyên bản cũ (video vẫn ra, chỉ phải tăng tốc như trước)."""
    durs = _durations(paths)
    cand = _fit_candidates(cues, texts, durs, total_sec)
    if not cand:
        return 0
    new = []
    for k in range(0, len(cand), FIT_BATCH):
        chunk = cand[k:k + FIT_BATCH]
        new += shorten([{"text": texts[i], "max_chars": m} for i, m in chunk])
    changed = [(i, t) for (i, _), t in zip(cand, new) if t and t != texts[i]]
    if not changed:
        return 0
    fresh = redo_tts([(t, i) for i, t in changed])
    new_durs = _durations(fresh)
    n = 0
    for (i, t), p, nd in zip(changed, fresh, new_durs):
        if p and nd and nd < durs[i]:                      # chỉ nhận bản đọc lại nếu thật sự ngắn hơn
            texts[i], paths[i] = t, p
            n += 1
    return n


# ----- Xếp giọng theo lịch giãn, cân bằng âm lượng từng dòng, hạ tiếng gốc theo lịch đọc (17/11/2026) -----
# Người dùng (sau khi so với một kênh thuyết minh khác): "bỏ lúc nhanh lúc chậm, bỏ âm lượng lúc to lúc nhỏ". Đã đo phút 2 đến 5 của một video AutoReup:
# 9,1% đoạn đọc nhanh hơn 6 âm tiết/giây (kênh kia 0%) vì dòng dài bị nén MỘT MÌNH tới 1,8 lần xen giữa các dòng đọc tốc độ tự nhiên; độ chênh to nhỏ
# (LRA) 14,2 LU so với 6,1 vì tiếng gốc phồng lên ở mỗi chỗ ngắt câu (sidechaincompress nhả sau 350 ms, nền giữa câu to hơn lúc đọc ~11,6 dB) và VieNeu
# đọc câu to câu nhỏ (đo 8 câu giọng Hải Đăng: -13,5 đến -18,6 dBFS, câu cảm thán ngắn luôn to hơn).
TOC_DO_TOI_DA = _env_so("DUB_TOC_DO_TOI_DA", 1.2, 1.0, 1.8)    # trần tốc độ THƯỜNG (lần): cả cụm thoại dày đọc chung một tốc độ không quá mức này
TOC_DO_CUNG = 1.8                                               # trần cứng (như cũ), chỉ dùng khi giọng đã trễ quá TRE_CUNG
TRE_TOI_DA = _env_so("DUB_TRE_TOI_DA", 2.0, 0.0, 6.0)           # giây giọng được trễ sau mốc lời gốc trước khi phải đọc nhanh hơn
TRE_CUNG = max(TRE_TOI_DA, 4.0)                                 # trễ quá mức này thì nén riêng dòng đó (tới TOC_DO_CUNG) để giọng không trôi mãi
SOM_TOI_DA = 0.5                                                # giây dòng dài được bắt đầu SỚM hơn mốc, chỉ vào khoảng lặng phía trước
KHE_GIONG = 0.12                                                # giây nghỉ tối thiểu giữa hai dòng: không bao giờ đọc chồng hai dòng
CAN_BANG_GIONG = os.environ.get("DUB_CAN_BANG_GIONG", "1") != "0"   # tắt (=0) để giữ độ to tự nhiên của từng dòng như trước
CAN_BANG_TOI_DA = 8.0                                           # dB tăng/giảm tối đa cho một dòng
DINH_DONG = 0.89                                                # trần đỉnh một dòng sau khi tăng (≈ -1 dBFS): chỉ tăng tới đó, không làm vỡ tiếng
KHUNG_MUC = 1200                                                # mẫu mỗi khung đo độ to (50 ms ở 24 kHz)
NGUONG_KHUNG_DB = 25.0                                          # khung nhỏ hơn khung to nhất quá mức này là chỗ ngắt hơi, không tính vào mức nói
XEP_GIONG_PHIEN_BAN = 2                                         # đổi cách xếp giọng / cân bằng / hạ tiếng gốc thì tăng số này: bản tiếng đã lưu tự không khớp


def _cach_xep_giong() -> list:
    """Các thông số của cách ghép giọng (nằm trong khoá bản tiếng đã lưu): đổi biến môi trường thì bản đã lưu phải làm lại."""
    return [XEP_GIONG_PHIEN_BAN, TOC_DO_TOI_DA, TRE_TOI_DA, CAN_BANG_GIONG]


def _xep_giong(cues: list, durs: list, total_sec: float) -> list:
    """Chọn chỗ đặt và tốc độ cho từng dòng đọc: [(giây bắt đầu, tốc độ) | None] theo thứ tự `cues` (None = dòng không có tiếng), `durs` = độ dài tự nhiên.
    Thay cách cũ (mỗi dòng đúng mốc; dài hơn khoảng thì nén MỘT MÌNH nó tới 1,8 lần, dài nữa thì đọc chồng lên dòng sau), nên tốc độ đều:
    - dòng dài tràn sang chỗ của dòng sau, dòng sau lùi lại (giọng TRỄ sau lời gốc) rồi bắt kịp ở khoảng lặng kế tiếp; được bắt đầu sớm tối đa
      SOM_TOI_DA giây vào khoảng lặng phía trước;
    - một CỤM thoại (từ dòng vào đúng mốc tới trước dòng kế tiếp lại vào đúng mốc) đọc CHUNG một tốc độ, nhỏ nhất trong [`_toc_do_san()`, TOC_DO_TOI_DA]
      mà giữ được độ trễ trong TRE_TOI_DA (tìm nhị phân: chỗ đặt chỉ sớm đi khi tốc độ tăng), nên không có dòng nào nhanh vọt lên giữa các dòng chậm;
    - cụm dày tới mức đọc TOC_DO_TOI_DA vẫn trễ quá TRE_CUNG thì riêng dòng làm trễ quá được nén tới TOC_DO_CUNG; dòng cuối phải xong trước hết video.
    Giữa hai dòng luôn có ít nhất KHE_GIONG giây."""
    co = [i for i, d in enumerate(durs) if d]
    out: list = [None] * len(cues)
    if not co:
        return out
    san = _toc_do_san()
    mem = max(san, TOC_DO_TOI_DA)

    def mo_phong(j0: int, ket: float, k: float) -> tuple:
        """Đặt các dòng từ co[j0] (dòng trước kết thúc ở `ket`) với tốc độ chung k cho tới khi giọng hết trễ.
        Trả (chỗ đặt [(i, bắt đầu, tốc độ)], chỉ số kế tiếp trong `co`, giây kết thúc dòng cuối, trễ lớn nhất, giây tràn quá hết video, số dòng phải nén riêng)."""
        dat, tre, j = [], 0.0, j0
        while j < len(co):
            i = co[j]
            moc = cues[i][0]
            bd = max(moc, ket + KHE_GIONG)
            if j > j0 and bd <= moc + 1e-6:
                break                                           # dòng này vào đúng mốc: hết trễ, cụm kết thúc
            cuoi = j + 1 >= len(co)
            sau = total_sec if cuoi else cues[co[j + 1]][0]
            dai = durs[i] / k
            if dai > sau - KHE_GIONG - bd:                      # dài hơn chỗ tới dòng sau: bắt đầu sớm một chút vào khoảng lặng phía trước
                bd = max(ket + KHE_GIONG, moc - SOM_TOI_DA, 0.0, min(bd, sau - KHE_GIONG - dai))
            toc = k
            han = total_sec if cuoi else sau + TRE_CUNG - KHE_GIONG
            if bd + durs[i] / toc > han:                        # dòng sau sẽ trễ quá TRE_CUNG (hoặc tràn hết video): nén riêng dòng này
                toc = TOC_DO_CUNG if han <= bd else min(TOC_DO_CUNG, durs[i] / (han - bd))
            ket = bd + durs[i] / toc
            tre = max(tre, bd - moc)
            dat.append((i, bd, toc))
            j += 1
        return dat, j, ket, tre, (ket - total_sec if j >= len(co) else 0.0), sum(1 for _, _, t in dat if t > k + 1e-9)

    def dat_yeu_cau(kq: tuple) -> bool:
        """Trễ trong TRE_TOI_DA, không tràn quá hết video và không dòng nào phải nén riêng (cả cụm đọc đúng một tốc độ)."""
        return kq[3] <= TRE_TOI_DA + 1e-6 and kq[4] <= 1e-6 and not kq[5]

    j, ket = 0, -1e9
    while j < len(co):
        kq = mo_phong(j, ket, san)
        if not dat_yeu_cau(kq) and mem > san:
            cao = mo_phong(j, ket, mem)
            if dat_yeu_cau(cao):
                thap, tren = san, mem
                for _ in range(14):
                    giua = (thap + tren) / 2
                    thu = mo_phong(j, ket, giua)
                    if dat_yeu_cau(thu):
                        tren, cao = giua, thu
                    else:
                        thap = giua
            kq = cao
        dat, j, ket = kq[0], kq[1], kq[2]
        for i, bd, toc in dat:
            out[i] = (round(bd, 3), round(toc, 3))
    return out


def _muc_dong(pcm) -> tuple | None:
    """(mức nói dBFS, đỉnh 0..1) của một dòng đã đọc, None khi im lặng. Mức nói = công suất trung bình các khung 50 ms không nhỏ hơn khung to nhất quá
    NGUONG_KHUNG_DB (bỏ chỗ ngắt hơi đầu, giữa, cuối câu, nên câu ngắn và câu dài so được với nhau)."""
    if pcm is None or not len(pcm):
        return None
    try:
        import numpy as np
        x = np.asarray(pcm, dtype=np.float64)
        dinh = float(np.abs(x).max()) / 32768.0
        m = len(x) // KHUNG_MUC
        cs = (x[: m * KHUNG_MUC].reshape(m, KHUNG_MUC) ** 2).mean(axis=1).tolist() if m else [float((x ** 2).mean())]
    except ImportError:
        x = list(pcm)
        dinh = max(abs(v) for v in x) / 32768.0
        m = len(x) // KHUNG_MUC
        cs = [sum(v * v for v in x[k * KHUNG_MUC:(k + 1) * KHUNG_MUC]) / KHUNG_MUC for k in range(m)] or [sum(v * v for v in x) / len(x)]
    lon = max(cs)
    if lon <= 0:
        return None
    giu = [c for c in cs if c >= lon * 10 ** (-NGUONG_KHUNG_DB / 10)]
    return 10 * math.log10(sum(giu) / len(giu) / 32768.0 ** 2), dinh


def _db_cam_xuc(nhan_dong: list | None, i: int) -> float:
    """dB mà nhãn cảm xúc của dòng i CỐ Ý đổi (thì thầm nhỏ đi, quát to lên); 0 khi không có nhãn."""
    nhan = nhan_dong[i] if nhan_dong and i < len(nhan_dong) else None
    return cam_xuc.thong_so(nhan)[2] if nhan and nhan != cam_xuc.MAC_DINH else 0.0


def _he_so_can_bang(pcms: list, nhan_dong: list | None = None) -> list:
    """Hệ số nhân âm lượng của từng dòng để các dòng to đều nhau: mức nói "tự thân" (mức đo trừ phần dB của nhãn cảm xúc, nên thì thầm vẫn nhỏ, quát vẫn to)
    của mọi dòng đưa về trung vị, tối đa ±CAN_BANG_TOI_DA dB; dòng chỉ được TĂNG tới khi đỉnh chạm DINH_DONG (giảm thì không giới hạn bởi đỉnh). Làm tròn 0,1 dB.
    Mức chung của cả bản tiếng vẫn do `_loc_chuan_hoa` đặt sau đó."""
    he_so = [1.0] * len(pcms)
    if not CAN_BANG_GIONG:
        return he_so
    muc = [_muc_dong(p) for p in pcms]
    tu_than = {i: m[0] - _db_cam_xuc(nhan_dong, i) for i, m in enumerate(muc) if m}
    if len(tu_than) < 2:
        return he_so
    dich = statistics.median(tu_than.values())
    for i, goc in tu_than.items():
        g = max(-CAN_BANG_TOI_DA, min(CAN_BANG_TOI_DA, dich - goc))
        if g > 0:
            g = min(g, max(0.0, 20 * math.log10(DINH_DONG / muc[i][1])))
        g = round(g, 1)
        if abs(g) >= 0.1:
            he_so[i] = 10 ** (g / 20)
    return he_so


def _ghi_lich_va_thong_ke(cues: list, dat: list, pcms: list, lich: list | None, thong_ke: dict | None) -> None:
    if lich is not None:
        lich[:] = [[round(d[0], 3), round(d[0] + len(pcms[i]) / SAMPLE_RATE, 3)] if d and pcms[i] is not None and len(pcms[i]) else None
                   for i, d in enumerate(dat)]
    if thong_ke is not None:
        toc = [d[1] for d in dat if d]
        tre = [d[0] - cues[i][0] for i, d in enumerate(dat) if d]
        thong_ke.update(so_dong=len(toc), tang_toc=sum(1 for t in toc if t > 1.02), nhanh=sum(1 for t in toc if t > max(_toc_do_san(), TOC_DO_TOI_DA) + 0.005),
                        toi_da=max(toc) if toc else 1.0, tre_toi_da=round(max(tre), 2) if tre else 0.0)


def _compose_track(cues: list, paths: list, total_sec: float, thong_ke: dict | None = None, nhan_dong: list | None = None, lich: list | None = None):
    """Ghép các dòng đọc thành một bản tiếng. Chỗ đặt và tốc độ do `_xep_giong` chọn (cụm thoại dày đọc chung một tốc độ ≤ TOC_DO_TOI_DA, giọng trễ sau lời
    gốc tối đa TRE_TOI_DA rồi bắt kịp ở khoảng lặng, không đọc chồng), độ to từng dòng do `_he_so_can_bang` cân lại (`nhan_dong` = nhãn cảm xúc để giữ phần to
    nhỏ cố ý). Có numpy thì giải mã song song và cộng bằng vector (nhanh hơn nhiều với hàng trăm dòng).
    `lich` (list, tuỳ chọn) được điền [giây bắt đầu, giây kết thúc] THẬT của từng dòng (None = dòng không có tiếng): phụ đề và hạ tiếng gốc theo đó.
    `thong_ke` (dict, tuỳ chọn): `so_dong` (dòng có tiếng), `tang_toc` (dòng đọc nhanh hơn tự nhiên), `nhanh` (dòng phải nén quá TOC_DO_TOI_DA vì cụm quá dày),
    `toi_da` (tốc độ lớn nhất, lần), `tre_toi_da` (giây giọng trễ nhất sau mốc lời gốc)."""
    try:
        import numpy as np
    except ImportError:
        return _compose_track_py(cues, paths, total_sec, thong_ke=thong_ke, nhan_dong=nhan_dong, lich=lich)
    n = int(total_sec * SAMPLE_RATE) + SAMPLE_RATE
    buf = np.zeros(n, dtype=np.int32)                           # int32 để cộng không bị tràn
    with ThreadPoolExecutor(DECODE_WORKERS) as ex:
        pcms = list(ex.map(lambda p: _decode_pcm(p) if p else None, paths))
        dat = _xep_giong(cues, [len(p) / SAMPLE_RATE if p is not None and len(p) else None for p in pcms], total_sec)
        redo = {i: ex.submit(_decode_pcm, paths[i], d[1]) for i, d in enumerate(dat) if d and d[1] > 1.005}
        for i, fut in redo.items():
            fast = fut.result()
            if len(fast):
                pcms[i] = fast
    he_so = _he_so_can_bang(pcms, nhan_dong)
    for i, d in enumerate(dat):
        off = int(d[0] * SAMPLE_RATE) if d else n
        if off >= n:
            continue
        arr = np.frombuffer(pcms[i], dtype=np.int16)
        if he_so[i] != 1.0:
            arr = (arr.astype(np.float64) * he_so[i]).astype(np.int32)
        end = min(off + len(arr), n)
        buf[off:end] += arr[: end - off]
    np.clip(buf, -32768, 32767, out=buf)
    _ghi_lich_va_thong_ke(cues, dat, pcms, lich, thong_ke)
    return buf.astype(np.int16)


def _compose_track_py(cues: list, paths: list, total_sec: float, thong_ke: dict | None = None, nhan_dong: list | None = None, lich: list | None = None) -> "array.array":
    """Bản không cần numpy của _compose_track (chậm hơn, cùng kết quả)."""
    pcms = [_decode_pcm(p) if p else None for p in paths]
    dat = _xep_giong(cues, [len(p) / SAMPLE_RATE if p is not None and len(p) else None for p in pcms], total_sec)
    for i, d in enumerate(dat):
        if d and d[1] > 1.005:
            fast = _decode_pcm(paths[i], d[1])
            if len(fast):
                pcms[i] = fast
    he_so = _he_so_can_bang(pcms, nhan_dong)
    buf = array.array("h", bytes((int(total_sec * SAMPLE_RATE) + SAMPLE_RATE) * 2))
    filled = 0
    for i, d in enumerate(dat):
        off = int(d[0] * SAMPLE_RATE) if d else len(buf)
        if off >= len(buf):
            continue
        g, pcm = he_so[i], pcms[i]
        end = min(off + len(pcm), len(buf))
        doan = [int(v * g) for v in pcm[: end - off]] if g != 1.0 else pcm[: end - off]
        if off >= filled and g == 1.0:
            buf[off:end] = doan
        else:                                                      # chồng lên đoạn trước hoặc đã đổi âm lượng: cộng tín hiệu và chặn đỉnh
            for j in range(off, end):
                s = buf[j] + doan[j - off]
                buf[j] = 32767 if s > 32767 else -32768 if s < -32768 else s
        filled = max(filled, end)
    _ghi_lich_va_thong_ke(cues, dat, pcms, lich, thong_ke)
    return buf


def _moc_phu_de(cues: list, lich: list | None) -> list:
    """[(giây bắt đầu, giây kết thúc)] của từng dòng phụ đề: theo chỗ giọng THẬT SỰ được đặt (`lich` của `_compose_track`: giọng trễ hay bắt đầu sớm thì
    phụ đề theo giọng), kéo tới hết khoảng lời gốc nếu giọng xong sớm hơn nhưng không đè lên dòng sau. Dòng không có tiếng, hoặc không có lịch (bản tiếng
    lưu từ trước), giữ mốc lời gốc."""
    tho = []
    for i, c in enumerate(cues):
        g = lich[i] if lich and i < len(lich) and lich[i] else None
        bd, kt = (g[0], g[1]) if g else (c[0], c[0])           # dòng không có tiếng: không có phần giọng nào phải giữ
        tho.append((bd, kt, max(kt, c[0] + c[1])))             # (bắt đầu, hết giọng, muốn kéo tới)
    out = []
    for i, (bd, kt, muon) in enumerate(tho):
        sau = tho[i + 1][0] if i + 1 < len(tho) else None
        if sau is not None and sau > bd:
            muon = min(muon, sau - 0.04)
        out.append((bd, max(kt, muon)))
    return out


HA_NEN_DB = 12.0          # dB tiếng gốc hạ xuống trong lúc thuyết minh (sidechaincompress cũ hạ ~11,6 dB, đã đo)
GIU_NEN_GIAY = 2.0        # chỗ nghỉ giữa hai câu ngắn hơn mức này thì tiếng gốc VẪN hạ: không phồng lên rồi hạ xuống ở mỗi chỗ ngắt câu
NEN_XUONG = 0.3           # giây hạ dần ngay trước khi giọng bắt đầu
NEN_LEN = 0.8             # giây nâng dần sau khi hết một đoạn thuyết minh
NEN_MAU = 1000            # mẫu/giây của đường âm lượng (ffmpeg nội suy lên 44,1 kHz)


def _ghi_duong_ha_nen(dich: Path, vung: list, total: float) -> None:
    """Ghi đường âm lượng nhân vào tiếng gốc (wav stereo 16 bit, NEN_MAU mẫu/giây, 32767 = giữ nguyên): hạ HA_NEN_DB trong các đoạn có giọng đọc
    (`vung` = [(bắt đầu, kết thúc)]), gộp các đoạn cách nhau dưới GIU_NEN_GIAY, hạ / nâng dần theo dB. Biết trước giọng nằm ở đâu nên không phải nghe
    giọng để đoán như sidechaincompress (nó nhả sau 350 ms nên nền phồng lên ở mỗi chỗ ngắt câu)."""
    import numpy as np
    n = int(total * NEN_MAU) + NEN_MAU
    db = np.zeros(n)
    t = np.arange(n) / NEN_MAU
    gop: list = []
    for s, e in sorted((float(s), float(e)) for s, e in vung if e > s):
        if gop and s - gop[-1][1] < GIU_NEN_GIAY:
            gop[-1][1] = max(gop[-1][1], e)
        else:
            gop.append([s, e])
    for s, e in gop:
        a, b = max(0, int((s - NEN_XUONG) * NEN_MAU)), min(n, int((e + NEN_LEN) * NEN_MAU) + 1)
        if a >= b:
            continue
        tt = t[a:b]
        muc = np.full(b - a, -HA_NEN_DB)
        truoc, sau = tt < s, tt > e
        muc[truoc] = -HA_NEN_DB * np.clip((tt[truoc] - (s - NEN_XUONG)) / NEN_XUONG, 0, 1)
        muc[sau] = -HA_NEN_DB * np.clip(1 - (tt[sau] - e) / NEN_LEN, 0, 1)
        db[a:b] = np.minimum(db[a:b], muc)
    mau = np.repeat(np.round(10 ** (db / 20) * 32767).astype("<i2"), 2)
    with wave.open(str(dich), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(NEN_MAU)
        w.writeframes(mau.tobytes())


def _mix_bed(wav: Path, out: Path, total: float, orig_src, music_src, orig_vol: float, music_vol: float, duck: bool, vung_giong: list | None = None) -> None:
    """Trộn giọng đọc với tiếng gốc nhỏ phía sau (tự hạ khi có giọng, nếu duck) và nhạc nền (lặp, mờ dần ở cuối).
    Ghi `out` (wav stereo 44,1 kHz). Giọng đọc luôn là lớp to nhất; bộ giới hạn chống vỡ tiếng khi cộng các lớp.
    Có `vung_giong` (chỗ giọng thật sự nằm, từ `lich` của `_compose_track`) thì hạ tiếng gốc theo ĐÚNG lịch đó (`_ghi_duong_ha_nen` + `amultiply`), giữ hạ qua
    các chỗ ngắt câu ngắn; không có (hoặc ffmpeg thiếu amultiply, không có numpy) thì hạ bằng sidechaincompress như trước."""
    use_orig = bool(orig_src) and orig_vol > 0.01
    use_music = bool(music_src) and music_vol > 0.01
    if not (use_orig or use_music):
        shutil.copyfile(wav, out)
        return
    duong = None
    if use_orig and duck and vung_giong is not None and "amultiply" in _lay_bo_loc_ffmpeg():
        try:
            duong = out.with_name(out.stem + ".nen.wav")
            _ghi_duong_ha_nen(duong, vung_giong, total)
        except (ImportError, OSError, ValueError):
            duong = None
    fmt = "aformat=sample_rates=44100:channel_layouts=stereo"
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(wav)]
    chains, parts, n = [], ["[vm]"], 1
    if use_orig and duck and duong is None:
        chains.append(f"[0:a]{fmt},asplit=2[vm][vs]")
    else:
        chains.append(f"[0:a]{fmt}[vm]")
    if use_orig:
        cmd += [*_tuy_chon_dau_vao_ffmpeg(str(orig_src)), "-i", str(orig_src)]
        o = f"[{n}:a:0]{fmt},volume={orig_vol:.3f},atrim=0:{total:.2f},asetpts=PTS-STARTPTS"
        n += 1
        if duong is not None:    # hạ theo lịch đọc đã biết
            cmd += ["-i", str(duong)]
            chains += [f"{o}[ob]", f"[{n}:a]aresample=44100,{fmt}[duong]", "[ob][duong]amultiply[od]"]
            n += 1
        elif duck:    # giọng đọc là tín hiệu điều khiển: có giọng thì tiếng gốc bị nén xuống
            chains += [f"{o}[ob]", "[ob][vs]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[od]"]
        else:
            chains.append(f"{o}[od]")
        parts.append("[od]")
    if use_music:
        cmd += ["-stream_loop", "-1", "-i", str(music_src)]
        chains.append(f"[{n}:a:0]{fmt},volume={music_vol:.3f},atrim=0:{total:.2f},asetpts=PTS-STARTPTS,"
                      f"afade=t=out:st={max(total - 2, 0):.2f}:d=2[mu]")
        parts.append("[mu]")
    k = len(parts)
    # amix chia mỗi lớp cho k nên nhân lại k để giọng đọc giữ nguyên mức
    chains.append("".join(parts) + f"amix=inputs={k}:duration=first:dropout_transition=0,volume={k},alimiter=limit=0.95[mix]")
    cmd += ["-filter_complex", ";".join(chains), "-map", "[mix]", "-ar", "44100", "-ac", "2", str(out)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    finally:
        if duong is not None:
            duong.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError("Không trộn được nhạc nền/tiếng gốc: " + (proc.stderr or "")[-200:])


LOUDNESS_PEAK = 0.84                   # trần đỉnh mẫu ≈ -1,5 dBFS (cùng trần TP=-1,5 của loudnorm cũ)
LOUDNESS_GAIN_MAX = 24.0               # dB: mức tăng/giảm tối đa, chặn khi đo sai hoặc tiếng quá nhỏ
LOUDNESS_IM_LANG = -60.0               # LUFS: đo thấp hơn mức này coi như im lặng, không chuẩn hoá (khuếch đại tiếng ồn nền)
_DO_TO_RE = re.compile(r"^\s+I:\s+(-?\d+(?:\.\d+)?)\s+LUFS", re.M)


def _do_do_to(wav: Path) -> float | None:
    """Độ to tích hợp (LUFS, EBU R128) của một file, đo bằng `ebur128` (nhanh hơn `loudnorm` nhiều: không nâng mẫu lên 192 kHz).
    None khi không đo được (ffmpeg lỗi, không có dòng kết quả, file im lặng hoàn toàn cho `-inf`)."""
    try:
        r = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-nostdin", "-i", str(wav), "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    if r.returncode != 0:
        return None
    kq = _DO_TO_RE.findall(r.stderr or "")
    return float(kq[-1]) if kq else None


def _ma_hoa_song_song(cac_lenh: list) -> None:
    """Chạy các lệnh mã hoá tiếng CÙNG LÚC (mp3 + m4a của một ngôn ngữ, 11/12/2026): mỗi bộ mã hoá (libmp3lame, aac của ffmpeg) chỉ dùng một luồng CPU nên hai
    lệnh chạy song song xong trong khoảng thời gian của lệnh chậm hơn thay vì cộng hai lệnh (đo trên video 3 giờ: ~5 phút nối tiếp). Lỗi như `check=True`
    (`CalledProcessError` kèm stderr); cả hai lệnh đều chạy hết trước khi ném lỗi."""
    if len(cac_lenh) <= 1:
        for lenh in cac_lenh:
            subprocess.run(lenh, check=True, capture_output=True)
        return
    with ThreadPoolExecutor(len(cac_lenh)) as ex:
        for _ in ex.map(lambda lenh: subprocess.run(lenh, check=True, capture_output=True), cac_lenh):
            pass


def _loc_chuan_hoa(wav: Path) -> list:
    """Đối số ffmpeg (`["-af", ...]`) đưa độ to của `wav` về LOUDNESS_TARGET LUFS bằng MỘT mức tăng cố định, để các video cùng mức nhưng giữ nguyên độ
    lên xuống của giọng (không nén động như `loudnorm`). Đo một lần (khoảng nửa phút cho 75 phút tiếng) rồi áp `volume` ngay trong chính các lệnh mã hoá
    mp3/m4a, nên không còn lượt đọc/ghi lại cả file wav. `alimiter` giữ đỉnh dưới `LOUDNESS_PEAK`; **`level=0` là BẮT BUỘC**: mặc định nó tự nâng mức
    lên 0 dB (đã đo: -33,3 → -31,8 LUFS với limit 0,84, lệch đúng 1/limit). Trả [] (giữ nguyên mức) khi tắt chuẩn hoá, không đo được, tiếng im lặng, hoặc
    đã đúng mức: chuẩn hoá chỉ là bước làm đẹp, không được làm hỏng tác vụ."""
    if not LOUDNESS_TARGET:
        return []
    do = _do_do_to(wav)
    if do is None or do <= LOUDNESS_IM_LANG:
        return []
    tang = max(-LOUDNESS_GAIN_MAX, min(LOUDNESS_GAIN_MAX, LOUDNESS_TARGET - do))
    if abs(tang) < 0.05:
        return []
    return ["-af", f"volume={tang:.2f}dB,alimiter=limit={LOUDNESS_PEAK:g}:level=0"]


def _nhan_dang_tep(src) -> list | None:
    """Tên, dung lượng và giờ sửa của một file nguồn: đổi file (hay thay file khác cùng tên) thì giá trị đổi."""
    if not src:
        return None
    try:
        st = Path(src).stat()
        return [Path(src).name, st.st_size, int(st.st_mtime)]
    except OSError:
        return [str(src)]


def _voice_key(texts: list, voice: str, rate: int, total: float, orig_volume: float, duck: bool, orig_src,
               music_src=None, music_volume: float = 0.0) -> str:
    """Khoá của một bản tiếng đã đọc và mix: băm của lời dịch, giọng, tốc độ, độ dài nền, trộn tiếng gốc (kèm nhận dạng
    file tiếng gốc), nhạc nền (kèm nhận dạng file và âm lượng) và mức chuẩn hoá. Đổi bất kỳ thứ nào thì khoá đổi nên bản đã
    lưu tự không khớp. Không có nhạc nền thì khoá giữ nguyên như trước khi có tham số nhạc."""
    parts = [texts, voice, rate, round(float(total), 2), round(float(orig_volume), 3), bool(duck), _nhan_dang_tep(orig_src),
             LOUDNESS_TARGET, SAMPLE_RATE]
    if music_src:
        parts.append([_nhan_dang_tep(music_src), round(float(music_volume), 3)])
    if _toc_do_san() > 1.0:                        # mức sàn tốc độ (DUB_TOC_DO_SAN) đổi tiếng ở bước ghép; mặc định 1 thì khoá giữ nguyên như trước (14/11/2026)
        parts.append(["toc_do_san", _toc_do_san()])
    parts.append(["xep_giong", *_cach_xep_giong()])     # 17/11/2026: ghép giọng kiểu mới (lịch giãn, cân bằng, hạ tiếng gốc theo lịch) nên bản trộn kiểu cũ phải làm lại
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


def _voice_parts(texts: list, voice: str, rate: int, total: float, orig_volume: float, duck: bool, orig_src,
                 music_src=None, music_volume: float = 0.0) -> dict:
    """Từng yếu tố làm đổi tiếng, mỗi thứ một giá trị ngắn, lưu cạnh bản tiếng để lần sau biết CỤ THỂ cái gì đổi khi phải đọc lại."""
    return {"lời dịch": hashlib.sha1(json.dumps(texts, ensure_ascii=False).encode("utf-8")).hexdigest()[:10], "giọng": voice,
            "tốc độ đọc": rate, "độ dài video": round(float(total), 2),
            "tiếng gốc": [round(float(orig_volume), 3), bool(duck), _nhan_dang_tep(orig_src)],
            "nhạc nền": [_nhan_dang_tep(music_src), round(float(music_volume), 3)] if music_src else None,
            "chuẩn hoá âm lượng": [LOUDNESS_TARGET, SAMPLE_RATE], "tốc độ sàn": _toc_do_san() if _toc_do_san() > 1.0 else None,
            "cách ghép giọng": _cach_xep_giong()}


def _translation_key(texts: list, gcode: str, genre, note) -> str:
    """Khoá của một bản dịch đã lưu: băm của lời gốc, ngôn ngữ đích, thể loại và ghi chú dịch. Bản tiếng Việt thêm dấu `vnd`: từ
    02/11/2026 lời dặn dịch đổi tệ sang đồng (`dich.quy_tac_tien_te`), bản đã lưu trước đó còn chữ "tệ" thì tự không khớp để dịch lại."""
    raw = json.dumps([gcode, genre or "", (note or "").strip(), texts] + (["vnd"] if gcode == "vi" else []), ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _nhan_ban_dich_da_luu(by: str | None) -> str:
    """Trường `by` khi dùng lại bản dịch đã lưu (28/11/2026, sau khi thử Tạm dừng / Chạy tiếp: kết quả chỉ ghi "bản dịch đã nhớ", mất tên AI đã dịch)."""
    return f"{by} (bản đã lưu)" if by else engine_name("cache")


QC_SILENT_DB = -50.0                    # tiếng lớn nhất thấp hơn mức này coi như video câm


def _max_volume(path: Path) -> float | None:
    """Mức lớn nhất (dB) của luồng tiếng đầu tiên, bằng bộ lọc volumedetect; None nếu không đo được."""
    try:
        r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", str(path), "-map", "0:a:0", "-vn", "-af", "volumedetect",
                            "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"max_volume:\s*(-?[0-9.]+|-inf)\s*dB", r.stderr or "")
    if not m:
        return None
    return -100.0 if m.group(1) == "-inf" else float(m.group(1))


def _qc_video(path: Path, expect_sec: float | None, strict_audio: bool = True) -> tuple:
    """Kiểm tra thành phẩm: (lỗi, cảnh báo, số đo). Lỗi = video không dùng được (thiếu hình/tiếng, lệch thời lượng nhiều,
    câm); cảnh báo = lệch nhẹ. strict_audio=False (chỉ có tiếng gốc) thì câm chỉ là cảnh báo."""
    errors, warns = [], []
    try:
        info = _do_file(str(path))
    except Exception as e:
        return [f"không đọc được file ({str(e)[:80]})"], [], None
    dur = info.get("duration") or 0.0
    if not info.get("has_video"):
        errors.append("không có hình")
    if not info.get("has_audio"):
        errors.append("không có tiếng")
    if expect_sec and dur:
        diff = abs(dur - expect_sec)
        if diff > max(5.0, expect_sec * 0.15):
            errors.append(f"thời lượng {dur:.0f}s lệch nhiều so với dự kiến {expect_sec:.0f}s")
        elif diff > max(1.5, expect_sec * 0.03):
            warns.append(f"Thời lượng thành phẩm {dur:.0f}s, dự kiến {expect_sec:.0f}s.")
    vol = _max_volume(path) if info.get("has_audio") else None
    if vol is not None and vol < QC_SILENT_DB:
        (errors if strict_audio else warns).append("tiếng gần như im lặng" if strict_audio else "Tiếng của thành phẩm gần như im lặng.")
    return errors, warns, {"duration": round(dur, 1), "expected": round(expect_sec, 1) if expect_sec else None,
                           "max_volume": vol, "width": info.get("width"), "height": info.get("height")}


def _write_wav(path: Path, pcm: "array.array") -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm.tobytes())


DAI_PHU_DE_MAC_DINH = (0.84, 0.95)       # dải (trên, dưới; tỉ lệ chiều cao khung ra) đặt phụ đề mới khi dải phụ đề gốc bị che rơi ra ngoài khung sau cắt/đổi khung


def _mep_tren_dai_che(cover) -> float:
    """Mép trên của dải che phụ đề gốc (tỉ lệ chiều cao khung hình): `top` do người dùng canh tay nếu có, không thì theo
    `position` (cách mép 1%). Luôn giữ cả dải nằm trong khung hình."""
    if cover.top is not None:
        y = cover.top
    else:
        y = {"top": 0.01, "middle": (1 - cover.height) / 2, "bottom": 1 - cover.height - 0.01}[cover.position]
    return min(max(0.0, y), 1 - cover.height)


def _tom_tat_nhan(nhan: list) -> str:
    """"2/3 dòng có biểu cảm: giận 1, buồn 1" cho dòng chi tiết của bước Gắn nhãn cảm xúc."""
    dem = cam_xuc.dem(nhan)
    ten = lambda ma: cam_xuc.NHAN[ma][0].split(",")[0].lower()
    return f"{sum(dem.values())}/{len(nhan)} dòng có biểu cảm" + (": " + ", ".join(f"{ten(m)} {n}" for m, n in sorted(dem.items(), key=lambda p: -p[1])) if dem else "")


def _buoc_cam_xuc(job: dict, req: DubJob, cues: list, lib_item: str | None, boi_canh: str | None, canh_bao: list, khoa: threading.Lock,
                  bao=None) -> list | None:
    """Bước "Gắn nhãn cảm xúc" (luôn bật từ 13/11/2026, `req.emotion`): MỘT lần cho cả video, SAU khi có lời gốc và TRƯỚC khi các ngôn ngữ dịch/đọc (xem `cam_xuc`). Trả nhãn từng
    dòng theo thứ tự `cues`, hoặc None khi không bật / không gắn được. KHÔNG bao giờ làm hỏng việc lồng tiếng: AI gắn nhãn theo chuỗi DeepSeek → ChatGPT → Meta AI → Grok → Qwen
    (`cam_xuc.ai_san_sang`, 21/11/2026), không AI nào dùng được hay mọi AI lỗi thì các dòng đoán theo dấu câu và có cảnh báo; lỗi bất ngờ thì bỏ biểu cảm; chỉ việc huỷ hoặc
    tạm dừng mới dừng cả tác vụ. Có mục Kho thì từng lô lưu ngay khi xong (`kho.save_checkpoint`). Từ 11/12/2026 chạy ở luồng riêng SONG SONG với dịch
    (`_NhanCamXuc`): `bao(chữ | None)` (tuỳ chọn) nhận chữ tiến độ để ghép vào chữ chung của tác vụ cùng chữ của các ngôn ngữ (None = đã xong); không có
    thì ghi thẳng `job["stage"]` như cũ."""
    if bao is None:
        def bao(chu: str | None) -> None:
            if chu:
                job["stage"] = chu
    if not req.emotion or not cues:
        return None
    nghe = kho.get_nhan_cues(lib_item, cues) if lib_item else None   # nhãn Grok nghe được từ chính GIỌNG NÓI (lưu cạnh lời gốc, xem phu_de_grok): dùng thẳng, khỏi nhờ DeepSeek đoán từ chữ
    if nghe is not None:
        nhan = [n if n in cam_xuc.NHAN else cam_xuc.MAC_DINH for n in nghe]
        _ghi_buoc(job, "emotion", "Gắn nhãn cảm xúc", status="done", percent=100, detail=_tom_tat_nhan(nhan) + f" · nhãn do {'Qwen' if kho.cues_by(lib_item) == 'qwen' else 'Grok'} nghe từ giọng nói")
        return nhan
    _ghi_buoc(job, "emotion", "Gắn nhãn cảm xúc", status="running", percent=0, detail="đang chuẩn bị")
    # Chữ tiến độ CHUNG của tác vụ cũng phải đổi: bước này chạy trước khi dịch nên trước 17/11/2026 tác vụ vẫn ghi "Đang chờ đến lượt..." suốt mấy phút gắn nhãn
    bao("Đang gắn nhãn cảm xúc cho giọng đọc...")
    cac_ai = cam_xuc.ai_san_sang()          # DeepSeek → ChatGPT → Meta AI → Grok → Qwen, chỉ AI đang dùng được (21/11/2026: DeepSeek hết lượt thì AI khác làm)
    dung_ai = bool(cac_ai)
    nho = None
    if lib_item:
        nho = {"doc": lambda: kho.get_checkpoint(lib_item, "cam_xuc", cam_xuc.KHOA_CK),
               "ghi": lambda d: kho.save_checkpoint(lib_item, "cam_xuc", cam_xuc.KHOA_CK, d)}

    def tien_do(text: str, f: float) -> None:
        if text:
            bao(text[:1].upper() + text[1:])
        _ghi_buoc(job, "emotion", status="running", percent=round(f * 100), detail=text)
    try:
        nhan, st = cam_xuc.gan_nhan(
            [c[2] for c in cues], boi_canh, GENRES[req.genre][0] if req.genre in GENRES else None, check=lambda: _kiem_tra_huy(job),
            progress=tien_do, nho=nho, dung_ai=dung_ai, cac_ai=cac_ai)
    except Exception as e:
        _kiem_tra_huy(job)                                   # huỷ hay tạm dừng thì ném lại ở đây; còn lại là lỗi bất ngờ
        bao(None)
        _ghi_buoc(job, "emotion", status="error", detail=f"không gắn được nhãn cảm xúc ({str(e)[:100]})")
        with khoa:
            canh_bao.append(f"Biểu cảm: không gắn được nhãn cảm xúc ({str(e)[:100]}), giọng đọc đều như thường.")
        return None
    chi_tiet = _tom_tat_nhan(nhan) + (f" · {st['nho']} dòng dùng lại bản đã lưu" if st["nho"] else "") + cam_xuc.mo_ta_ai(st)
    bao(None)
    _ghi_buoc(job, "emotion", status="done", percent=100, detail=chi_tiet)
    with khoa:
        if not dung_ai:
            ds = ("DeepSeek chưa bật" if not chat_web.enabled() else "DeepSeek đang nghỉ vì hết lượt" if chat_web.dang_het_luot()
                  else "DeepSeek chưa dùng được")
            canh_bao.append(f"Biểu cảm: {ds} và không có AI dự phòng nào (ChatGPT, Meta AI, Grok, Qwen) dùng được nên chỉ đoán theo dấu câu "
                            "(bật ở trang AI dịch để AI gắn nhãn).")
        elif st["dau_cau"]:
            loi = "; ".join(f"{cam_xuc.ten_ai(t)}: {m[:80]}" for t, m in (st.get("loi_ai") or {}).items())
            canh_bao.append(f"Biểu cảm: {st['dau_cau']}/{len(nhan)} dòng đoán theo dấu câu vì các AI chưa trả lời được (đã hỏng {st['loi']} lô"
                            + (f"; {loi}" if loi else "") + ").")
    return nhan


def _buoc_dung_video(job, req, job_dir, base, v, a, done_tracks, src_export, src_lang, total, lib_item, quet_truoc, files, warnings):
    """Bước 6 của `_run_dub_job`: ghép hình + (tiếng gốc) + các luồng lồng tiếng vào một mp4 (có thể gộp luôn chỉnh sửa tự động vào cùng lệnh
    ffmpeg), rồi kiểm tra thành phẩm. Trả `(want_video, qc)`: có dựng video không và kết quả kiểm tra (None khi không dựng).
    `files` và `warnings` được bổ sung TẠI CHỖ (`video`, `video-edited`; cảnh báo của việc gộp chỉnh sửa và của kiểm tra thành phẩm); `job` được
    cập nhật `phase`/`stage`/bước con như khi khối này còn nằm trong `_run_dub_job` (tách ra 14/11/2026 cho hàm gốc ngắn lại, không đổi hành vi).
    Thất bại thì ném ngoại lệ lên cho `_run_dub_job` xử lý (huỷ, tạm dừng, lỗi)."""
    # 6. Tuỳ chọn: ghép hình + (tiếng gốc) + các luồng lồng tiếng vào một mp4
    # Chỉ có tiếng gốc (video tiếng Việt chọn "vi"): vẫn dựng video khi bật render để che/in phụ đề và chỉnh sửa tiếp
    want_video = bool(v is not None and (done_tracks or (src_export and req.render)) and (req.mux_video or req.render))
    qc = None
    if want_video:
        _kiem_tra_huy(job)
        job["phase"] = "render"
        # Tên bước theo đúng việc lần này làm (29/11/2026: trước luôn ghi "(lồng tiếng + phụ đề)" kể cả khi quy trình tắt in phụ đề), và từng việc của
        # bước dựng là một bước con `dung-<việc>` (như `sua-<việc>` của chỉnh sửa tự động) để trang Kết quả liệt kê rõ đã làm gì, việc nào đang tắt
        phan_dung = _phan_buoc_dung(req, done_tracks)
        job["stage"] = f"Đang xuất video ({phan_dung})..." if req.render else "Đang ghép các bản tiếng vào video..."
        _ghi_buoc(job, "render", f"Dựng video ({phan_dung})" if req.render else "Ghép các bản tiếng vào video", status="running", detail=job["stage"])
        thao_tac_dung = _thao_tac_dung(req, done_tracks, src_lang)
        _ghi_thao_tac(job, thao_tac_dung, "cho", tien_to="dung")
        # Đã dựng đúng thứ này ở lần trước (cùng video, tiếng, phụ đề, vùng che): lấy bản đã lưu, khỏi vẽ phụ đề và mã hoá lại
        rkey = _render_key(req, v, a, src_lang, done_tracks, job_dir) if lib_item else None
        cached_video = kho.get_render(lib_item, "dub", rkey) if rkey else None
        ekey = _edit_key(rkey, req.auto_edit) if (rkey and req.render and req.auto_edit) else None
        edit_cached = kho.get_render(lib_item, "edit", ekey) if ekey else None
        gop_xong = False                      # video đã chỉnh sửa dựng XONG bằng một lệnh ffmpeg (không có dub.mp4 riêng)
        if cached_video is not None:
            _giai_doan_buoc(job, "render", "Dùng video đã dựng trước đó...")
            _sua_thao_tac(thao_tac_dung, "ma-hoa", detail="Dùng video đã dựng trước đó (cùng đầu vào), không mã hoá lại")
            _lien_ket_tep(cached_video, job_dir / "dub.mp4")
        elif edit_cached is not None:
            # Bản gộp không giữ video dựng riêng: đã có bản chỉnh sửa đã lưu (cùng đầu vào) thì dựng lại chỉ để vứt đi là phí
            _giai_doan_buoc(job, "render", "Đã có bản chỉnh sửa đã lưu, không dựng lại...")
            _sua_thao_tac(thao_tac_dung, "ma-hoa", detail="Dùng bản chỉnh sửa đã lưu (cùng đầu vào), không dựng lại")
        else:
            def dung_va_chay(gop) -> None:
                """Dựng video bằng MỘT lệnh ffmpeg. `gop` (kết quả `_chuan_bi_chinh_sua(..., gop=True)`) khác None thì lệnh này làm luôn các bộ lọc của
                chỉnh sửa tự động (cùng một lần mã hoá) và ghi `out.mp4`; None thì dựng như cũ ra `dub.mp4`."""
                cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *_tuy_chon_dau_vao_ffmpeg(str(v[0])), "-i", str(v[0])]
                n = 1
                orig_idx = None
                if req.keep_original or not done_tracks:           # không có bản lồng thì phải giữ tiếng gốc, video không được câm
                    if a is not None and a[0] != v[0]:
                        cmd += [*_tuy_chon_dau_vao_ffmpeg(str(a[0])), "-i", str(a[0])]
                        orig_idx, n = 1, 2
                    else:
                        orig_idx = 0
                for _, _, _, m4a in done_tracks:
                    cmd += ["-i", str(m4a)]
                # Render: tiếng lồng đứng trước (mặc định), tiếng gốc xếp sau (trừ video gốc tiếng Việt); bình thường thì ngược lại
                burn_srt = done_tracks[0][0] if done_tracks else src_lang      # phụ đề in lên hình: bản của ngôn ngữ lồng đầu tiên
                burn = req.render and req.burn_subs and bool(burn_srt)
                cover = req.cover_subs if req.render else None
                ov_idx = None
                if burn and dot_phu_de.available():           # tự vẽ phụ đề bằng Pillow: không cần libass, có tuỳ chỉnh kiểu chữ
                    vinfo = v[2] or _do_file(str(v[0]))
                    if not vinfo.get("width") or not vinfo.get("height"):
                        raise RuntimeError("Không đọc được kích thước hình để đốt phụ đề.")
                    _giai_doan_buoc(job, "render", "Đang vẽ phụ đề...")
                    dai = None
                    if cover:                                 # đã che phụ đề gốc thì phụ đề mới nằm đúng dải bị che (từng lúc nếu đã dò)
                        y_che = _mep_tren_dai_che(cover)
                        dai = che_phu_de.dai_dat_phu_de(cover.windows, (y_che, y_che + cover.height))
                    rong_phu_de, cao_phu_de = vinfo["width"], vinfo["height"]
                    if gop is not None:
                        # Phụ đề đốt SAU chuỗi chỉnh sửa nên vẽ theo cỡ khung RA (sau cắt khung và đổi khung xuất), và dải đặt phụ đề (tính theo hình nguồn, nơi phụ đề
                        # gốc bị che) được đổi sang toạ độ khung ra theo đúng các bước cắt/đổi khung; dải rơi ra ngoài khung thì dùng chỗ mặc định ở đáy khung.
                        req_sua = gop["req"]
                        hh_ra = hinh_hoc_dau_ra(req_sua, vinfo["width"], vinfo["height"])
                        rong_phu_de, cao_phu_de = hh_ra["out_w"], hh_ra["out_h"]
                        anh_xa = anh_xa_y_dau_ra(req_sua, vinfo["width"], vinfo["height"]) if dai is not None else None
                        if anh_xa is not None:
                            dai_nguon = dai

                            def dai(bat_dau, ket_thuc, _nguon=dai_nguon, _xa=anh_xa):
                                tren, duoi = _nguon(bat_dau, ket_thuc)
                                tren, duoi = max(0.0, _xa(tren)), min(1.0, _xa(duoi))
                                return (tren, duoi) if duoi - tren > 0.02 else (DAI_PHU_DE_MAC_DINH[0], DAI_PHU_DE_MAC_DINH[1])
                    lst, count = dot_phu_de.render_overlay(dot_phu_de.parse_srt(job_dir / f"{burn_srt}.srt"),
                                                        req.sub_style or SubStyle(), rong_phu_de, cao_phu_de, job_dir / "ov", dai=dai)
                    _kiem_tra_huy(job)
                    if count:
                        cmd += ["-f", "concat", "-safe", "0", "-i", str(lst)]
                        ov_idx = n + len(done_tracks)      # sau các đầu vào tiếng lồng
                    else:
                        burn = False                       # không có dòng phụ đề nào để đốt
                        _sua_thao_tac(thao_tac_dung, "phu-de", status="skip", detail="File phụ đề không có dòng nào để in")
                elif burn and "subtitles" not in _lay_bo_loc_ffmpeg():
                    raise RuntimeError("Máy chưa đốt được phụ đề cứng (thiếu Pillow và libass của ffmpeg).")
                # Chuỗi lọc hình: che dải phụ đề cứng gốc (nếu có) rồi mới in phụ đề mới lên trên
                steps, cur = [], "[0:v:0]"
                if cover:
                    cinfo = v[2] or _do_file(str(v[0]))
                    if not cinfo.get("width") or not cinfo.get("height"):
                        raise RuntimeError("Không đọc được kích thước hình để che phụ đề gốc.")
                    if cover.windows:
                        _giai_doan_buoc(job, "render", "Đang dựng mặt nạ che phụ đề gốc...")
                    mat_na = che_phu_de.dung_mat_na(cover.windows, cinfo["width"], cinfo["height"], job_dir / "che") if cover.windows else None
                    _kiem_tra_huy(job)
                    if mat_na:           # che theo từng đoạn thời gian, đúng vị trí phụ đề lúc đó (đã dò)
                        lst_che, y0_che, cao_che = mat_na
                        cmd += ["-f", "concat", "-safe", "0", "-i", str(lst_che)]
                        steps += che_phu_de.bo_loc(cover.mode, y0_che, cao_che, n + len(done_tracks) + (1 if ov_idx is not None else 0), cur, "[r0]",
                                                   rong=cinfo["width"], cao=cinfo["height"], cua_so=cover.windows)
                    else:                # không dò được: một dải cố định cho cả video
                        region = EditRegion(x=0, y=_mep_tren_dai_che(cover), w=1, h=cover.height, mode=cover.mode)
                        steps.append(_region_filter(region, 0, cur, cinfo["width"], cinfo["height"], 0.0, None))
                    cur = "[r0]"
                # Gộp chỉnh sửa tự động (14/11/2026, người dùng: che, chèn logo/watermark TRƯỚC, đốt phụ đề SAU CÙNG rồi mã hoá một lần): ảnh phụ đề mới (Pillow) được
                # đốt sau chuỗi chỉnh sửa, nên che vùng/góc không đè lên phụ đề mới và logo, watermark nằm dưới phụ đề. Phạm vi gộp không cắt hay đổi khung hình nên cỡ ảnh
                # phụ đề (theo cỡ nguồn) vẫn khớp khung cuối. Bộ lọc `subtitles` của libass (khi thiếu Pillow) tính giờ theo nguồn nên giữ chỗ cũ, trước cắt đầu/cuối.
                dot_cuoi = gop is not None and burn and ov_idx is not None
                if burn and ov_idx is not None and not dot_cuoi:
                    steps.append(f"{cur}[{ov_idx}:v]overlay=0:0:eof_action=pass[vout]")
                    cur = "[vout]"
                elif burn and ov_idx is None:
                    style = "FontSize=18,Outline=2,Shadow=0,MarginV=24"
                    steps.append(f"{cur}subtitles={burn_srt}.srt:force_style='{style}'[vout]")
                    cur = "[vout]"
                # Thứ tự các luồng tiếng tính TRƯỚC khi ghép đồ thị lọc: cắt đầu/cuối khi gộp cần một bước lọc cho luồng tiếng đầu tiên nằm trong cùng đồ thị
                orig = None
                if orig_idx is not None:
                    orig = (f"{orig_idx}:a:0?", DUB_LANGS.get(src_lang or "", ("", "", "und", ""))[2], "Tiếng gốc")
                dubs = [(f"{n + k}:a:0", iso3, f"{label} (lồng tiếng)") for k, (_, iso3, label, _) in enumerate(done_tracks)]
                # Video đã là tiếng Việt thì tiếng gốc vẫn là luồng mặc định, trừ khi người dùng chọn một ngôn ngữ lồng làm mặc định (default_lang)
                dubs_first = req.render and (src_lang != "vi" or bool(req.default_lang))
                order = (dubs + ([orig] if orig else [])) if dubs_first else (([orig] if orig else []) + dubs)
                cat_trong_do_thi = False         # đã cắt đầu/cuối ngay trong đồ thị lọc (khi gộp)? có thì KHÔNG dùng `-t cut_end` ở đầu ra nữa
                _sua_thao_tac(thao_tac_dung, "tieng", detail=_mo_ta_luong_tieng([t for _, _, t in order], gop is not None))
                if gop is not None:
                    order = order[:1]            # bản chỉnh sửa tự động chỉ giữ luồng tiếng đầu tiên (đúng như khi nó chạy riêng trên video đã dựng)
                    # Gộp chỉnh sửa tự động vào CÙNG đồ thị lọc (một lần mã hoá thay vì dựng rồi mã hoá lại): chuỗi lọc của chỉnh sửa nhận nhãn hình cuối của bước
                    # dựng làm đầu vào. Đầu vào phụ của nó (logo, mặt nạ che...) đánh số tiếp sau mọi đầu vào của bước dựng; nhãn trung gian của hai chuỗi
                    # đều đổi tên (cùng dùng `[r0]`, `[vout]`...: nhãn đầu ra phải duy nhất trong cả đồ thị).
                    dau_vao_sua, buoc_sua, nhan_ra, _, _ = _loc_hinh(job_dir, gop["req"], gop["nguon"], gop["info"].get("width"), gop["info"].get("height"),
                                                                       gop["length"], cmd.count("-i"), "[gsrc]", False)
                    # Cắt đầu/cuối (B1b): chuỗi dựng chạy trên TOÀN bộ video nguồn (phụ đề, mặt nạ che phụ đề gốc tính theo giờ của nguồn), rồi hình và luồng tiếng đầu
                    # được cắt [bắt đầu, kết thúc] và đưa mốc về 0 TRƯỚC chuỗi chỉnh sửa. Chuỗi chỉnh sửa vốn tính giờ (vùng che, mặt nạ theo lịch) từ 0 của video đã cắt
                    # nên khớp, đúng như khi nó chạy riêng trên bản dựng đã `-ss`. Không có trim_end mà có đoạn kết bị cắt (`cut_end`) thì kết thúc là `cut_end`.
                    dau_cat = float(gop["req"].start or 0)
                    cuoi_cat = gop["req"].end if gop["req"].end is not None else (float(req.cut_end) if (dau_cat > 0 and req.cut_end) else None)
                    if dau_cat > 0 or gop["req"].end is not None:
                        cat_trong_do_thi = True
                        tham_so = f"start={dau_cat:.3f}" + (f":end={cuoi_cat:.3f}" if cuoi_cat is not None else "")
                        # Trừ ĐÚNG `dau_cat` (như `-ss` của đường hai lượt) chứ không dùng PTS-STARTPTS: STARTPTS là mốc của khung đầu tiên ĐƯỢC GIỮ (ví dụ 1,52 giây khi cắt
                        # ở 1,5 giây, 25 khung/giây) còn tiếng bắt đầu đúng 1,50, nên PTS-STARTPTS làm hình sớm hơn tiếng nửa khung hình (đã đo: 20 ms)
                        dich_gio = f"PTS-{dau_cat:.6f}/TB"
                        steps.append(f"{cur}trim={tham_so},setpts={dich_gio}[gsrc]")
                        nhan_tieng = order[0][0].rstrip("?")
                        steps.append(f"[{nhan_tieng}]atrim={tham_so},asetpts={dich_gio}[gtieng]")
                        order[0] = ("[gtieng]", order[0][1], order[0][2])
                    else:
                        steps.append(f"{cur}null[gsrc]")
                    steps += doi_ten_nhan(buoc_sua, "e_", giu=("gsrc",))
                    cmd += dau_vao_sua
                    cur = doi_ten_nhan([nhan_ra], "e_", giu=("gsrc",))[0]
                    if dot_cuoi:
                        # Ảnh phụ đề tính giờ theo NGUỒN: cắt đầu thì dịch mốc về 0 như hình (không `trim` để khung phụ đề đang hiện lúc điểm cắt không bị mất)
                        nhan_phu_de = f"[{ov_idx}:v]"
                        if cat_trong_do_thi and dau_cat > 0:
                            steps.append(f"{nhan_phu_de}setpts=PTS-{dau_cat:.6f}/TB[gphude]")
                            nhan_phu_de = "[gphude]"
                        steps.append(f"{cur}{nhan_phu_de}overlay=0:0:eof_action=pass[gvout]")
                        cur = "[gvout]"
                if steps:
                    cmd += ["-filter_complex", ";".join(steps), "-map", cur]
                else:
                    cmd += ["-map", "0:v:0"]
                for k, (spec, iso3, title) in enumerate(order):
                    cmd += ["-map", spec, f"-metadata:s:a:{k}", f"language={iso3}", f"-metadata:s:a:{k}", f"title={title}"]
                vok = gop is None and (not burn) and (not cover) and (((v[2] or {}).get("vcodec") in ("h264", "hevc", "av1", "mpeg4")) if v[2] else v[1] == "mp4")
                # Bỏ metadata toàn cục và chương của file nguồn (tiêu đề, comment, mã video của nền tảng gốc)
                cmd += ["-map_metadata", "-1", "-map_chapters", "-1"]
                cmd += ["-c:v", "copy" if vok else "libx264", "-c:a", "aac", "-b:a", "160k"]
                if not vok:
                    cmd += ["-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
                _sua_thao_tac(thao_tac_dung, "ma-hoa", detail="Chép nguyên luồng hình gốc, không mã hoá lại" if vok else
                              "Mã hoá lại hình H.264 (crf 20)" + (", cùng lượt với chỉnh sửa tự động" if gop is not None else ""))
                _ghi_thao_tac(job, thao_tac_dung, "cho", tien_to="dung")       # ghi lại chi tiết đã biết chắc (luồng tiếng, cách mã hoá)
                # Chỉ luồng đầu là mặc định; các luồng khác phải bỏ cờ default (ffmpeg chép cờ từ file m4a đầu vào,
                # nếu để nguyên thì trình phát bật nhiều tiếng cùng lúc)
                for k in range(len(order)):
                    cmd += [f"-disposition:a:{k}", "default" if k == 0 else "0"]
                co_t = bool(req.cut_end and not cat_trong_do_thi)
                if co_t:
                    cmd += ["-t", f"{float(req.cut_end):.3f}"]          # bỏ đoạn kết (các bản tiếng dài hơn điểm cắt ~1 giây nên -shortest không đủ)
                if len(order) >= 2:
                    # Từ hai luồng tiếng trở lên KHÔNG dùng -shortest (20/12/2026, đã đo trên phim 3 giờ): ffmpeg 9 kẹt hàng đợi đồng bộ của -shortest ở giây ~10
                    # (đầu ra đứng yên, khung hình 1080p thô dồn lại ~190 MB/giây tới 28 GB rồi "Cannot allocate memory"). Chỉ một luồng tiếng, hoặc hai luồng
                    # mà bỏ -shortest, đều chạy bình thường (< 2 GB). Cắt theo độ dài hình bằng -t để tiếng dài hơn hình (~1 giây) không kéo dài video.
                    if not co_t and total:
                        cmd += ["-t", f"{float(total):.3f}"]
                else:
                    cmd += ["-shortest"]
                cmd += ["-movflags", "+faststart", str(job_dir / ("out.mp4" if gop is not None else "dub.mp4"))]
                _giai_doan_buoc(job, "render", "Đang mã hoá video (ffmpeg, đã gộp chỉnh sửa tự động)..." if gop is not None
                                else "Đang mã hoá video (ffmpeg)..." if not vok else "Đang ghép hình và tiếng vào video...")
                proc = _chay_tien_trinh(job, cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", cwd=job_dir)
                err = proc.communicate()[1]
                job.pop("proc", None)
                _kiem_tra_huy(job)
                if proc.returncode != 0:
                    if gop is None:                  # lệnh gộp lỗi thì còn dựng lại kiểu cũ, chưa phải lỗi của các việc này
                        _ghi_thao_tac(job, thao_tac_dung, "loi", "ffmpeg lỗi khi ghép", tien_to="dung")
                    raise (_LoiGop if gop is not None else RuntimeError)("ffmpeg lỗi khi ghép: " + tom_tat_loi_ffmpeg(err))
                if rkey and gop is None:
                    kho.save_render(lib_item, "dub", rkey, job_dir / "dub.mp4")

            # Gộp chỉnh sửa tự động vào lệnh dựng khi được: MỘT lần mã hoá thay vì hai (dựng rồi giải mã và mã hoá lại để che góc, logo...), vừa nhanh hơn gần
            # một nửa vừa không mất chất lượng thêm một lần. Không đủ điều kiện (nguồn là link, cắt đầu/cuối, cắt hoặc đổi khung, vùng che theo vật thể...) hoặc
            # lệnh gộp lỗi thì dựng như cũ rồi mới chỉnh sửa. Gộp không giữ video dựng riêng (`dub.mp4`), nên đổi tuỳ chọn chỉnh sửa sau này phải dựng lại cả hai.
            gop = None
            if GOP_CHINH_SUA and req.render and req.auto_edit and v is not None and not str(v[0]).startswith(("http://", "https://")):
                try:
                    prep = _chuan_bi_chinh_sua(job, job_dir, req.auto_edit, Path(str(v[0])), base, v[2] or _do_file(str(v[0])), total, quet_truoc, gop=True)
                    gop = prep if isinstance(prep, dict) else None     # chuỗi/None = thông báo hay không có gì để làm: bước chỉnh sửa riêng xử lý như cũ
                except _KhongGop as e:
                    job.pop("edit_warnings", None)        # bước chỉnh sửa riêng sẽ chuẩn bị lại từ đầu: khỏi ghi trùng cảnh báo
                    if "dò" in str(e):
                        warnings.append(f"Không gộp được chỉnh sửa vào bước dựng ({e}); đã dựng rồi mới chỉnh sửa.")
                except HTTPException:
                    job.pop("edit_warnings", None)
                    gop = None
            if gop is not None:
                try:
                    _ghi_thao_tac(job, gop.get("thao_tac"), "cho")        # liệt kê từng việc chỉnh sửa sẽ làm trong lệnh ffmpeg này
                    dung_va_chay(gop)
                    gop_xong = True
                    files["video-edited"] = (job_dir / "out.mp4", f"{base}.chinh_sua.mp4")
                    _ghi_thao_tac(job, gop.get("thao_tac"), "xong")
                    _ghi_buoc(job, "edit", "Áp dụng (gộp vào lần mã hoá của bước dựng)", status="done", detail="Không mã hoá thêm lần nào")
                    if ekey:
                        kho.save_render(lib_item, "edit", ekey, job_dir / "out.mp4")
                    warnings.extend(job.pop("edit_warnings", []))
                except (_LoiGop, HTTPException) as e:
                    (job_dir / "out.mp4").unlink(missing_ok=True)
                    job.pop("edit_warnings", None)
                    warnings.append(f"Gộp chỉnh sửa vào bước dựng bị lỗi ({str(getattr(e, 'detail', e))[-120:]}); đã dựng rồi mới chỉnh sửa.")
            if not gop_xong:
                dung_va_chay(None)
        if (job_dir / "dub.mp4").is_file():
            files["video"] = (job_dir / "dub.mp4", f"{base}.long_tieng.mp4")
        _ghi_thao_tac(job, thao_tac_dung, "xong", tien_to="dung")
        _ghi_buoc(job, "render", status="done", detail="Dùng bản đã dựng trước đó" if cached_video is not None
                  else "Đã gộp chỉnh sửa tự động vào lần mã hoá này" if gop_xong else "Dùng bản chỉnh sửa đã lưu" if edit_cached is not None else "")
        if req.render and req.auto_edit:
            job["phase"] = "edit"
            if gop_xong:
                pass                          # đã dựng và chỉnh sửa xong trong cùng một lệnh ffmpeg (ghi bước và bộ nhớ đệm ở trên)
            elif edit_cached is not None:
                job["stage"] = "Dùng bản chỉnh sửa đã lưu..."
                _ghi_buoc(job, "edit", "Chỉnh sửa tự động", status="done", detail="Dùng bản chỉnh sửa đã lưu")
                if quet_truoc:
                    quet_truoc["huy"] = True
                _lien_ket_tep(edit_cached, job_dir / "out.mp4")
                files["video-edited"] = (job_dir / "out.mp4", f"{base}.chinh_sua.mp4")
            else:
                note = _auto_edit(job, job_dir, req.auto_edit, job_dir / "dub.mp4", base, files, quet_truoc)
                warnings.extend(job.pop("edit_warnings", []))
                if note:
                    job["edit_error"] = note
                elif ekey and "video-edited" in files:
                    kho.save_render(lib_item, "edit", ekey, Path(files["video-edited"][0]))
        # Kiểm tra thành phẩm trước khi báo xong: video câm, cụt hay lệch thời lượng thì lỗi, không đưa sang Studio
        job["phase"] = "qc"
        job["stage"] = "Đang kiểm tra thành phẩm..."
        _ghi_buoc(job, "qc", "Kiểm tra thành phẩm", status="running")
        final = files.get("video-edited") or files["video"]
        expect = total
        if "video-edited" in files and req.auto_edit and total:
            expect = max(0.0, total - float(req.auto_edit.trim_start or 0) - float(req.auto_edit.trim_end or 0))
        qc_errors, qc_warns, qc = _qc_video(Path(final[0]), expect, strict_audio=bool(done_tracks))
        warnings.extend(qc_warns)
        _ghi_buoc(job, "qc", status="error" if qc_errors else "done", detail="; ".join(qc_errors or qc_warns)[:200])
        if qc_errors:
            raise RuntimeError("Thành phẩm không đạt kiểm tra: " + "; ".join(qc_errors))
    return want_video, qc


CHUAN_BI_MANG = "mang"                       # chỉ việc chờ mạng (dịch, gắn nhãn cảm xúc): chạy được trong lúc máy đang đọc giọng / dựng phim khác
CHUAN_BI_DOC = "doc"                         # thêm đọc giọng, rút gọn dòng quá dài và dò chữ trên hình: chỉ khi máy rảnh


def chuan_bi_truoc(job: dict, req: DubJob) -> None:
    """Làm TRƯỚC các bước của một tác vụ lồng tiếng mà không dựng gì (14/12/2026, `tu_dong_hoa/services/chuan_bi_truoc.py`): chạy chính `_run_dub_job` và dừng
    trước bước ghép tiếng, nên mọi kết quả vào bộ nhớ đệm cạnh video dưới ĐÚNG khoá mà lần chạy thật sẽ tìm. `job` là tác vụ riêng của người gọi, KHÔNG nằm trong sổ
    tác vụ và không đánh dấu `flow`; `job["chuan_bi"]` = `CHUAN_BI_MANG` | `CHUAN_BI_DOC`, `job["dir"]` là thư mục tạm. Kết quả ở `job["status"]`, `job["error"]`."""
    _run_dub_job(job["id"], req, _giai_nguon(req.video), _giai_nguon(req.audio), job=job)


def _cho_quet_truoc(job: dict, quet: dict | None) -> None:
    """Việc chuẩn bị: chờ các lần dò chữ chạy song song xong để kết quả kịp vào bộ nhớ. Dò lỗi thì thôi, lần chạy thật tự dò lại."""
    for fut in ((quet or {}).get("futs") or {}).values():
        while not fut.done():
            _kiem_tra_huy(job)
            time.sleep(0.5)


def _run_dub_job(jid: str, req: DubJob, v, a, resumed: bool = False, music=None, job: dict | None = None) -> None:
    job = _cac_tac_vu[jid] if job is None else job
    chuan_bi = job.get("chuan_bi")               # None = tác vụ thật; xem `chuan_bi_truoc`
    job_dir: Path = job["dir"]
    job.pop("_phase_locked", None)
    try:
        job["status"] = "running"
        files: dict = {}
        results: dict = {}                          # mã ngôn ngữ -> (iso3, tên, m4a)
        if resumed:                                 # chạy tiếp: giữ các ngôn ngữ đã xong, làm lại phần ghép cuối (zip, video)
            files = {k: v_ for k, v_ in (job.get("files") or {}).items() if k not in ("zip", "video")}
            for d in job.get("done_langs") or []:
                m4a = job_dir / f"{d['code']}.m4a"
                if (job_dir / f"{d['code']}.mp3").exists() and (not d.get("m4a") or m4a.exists()):
                    results[d["code"]] = (d["iso3"], d["label"], m4a if d.get("m4a") else None)
        base = re.sub(r"[^A-Za-z0-9._-]+", "_", req.name).strip("._")[:100] or "video"
        # 1. Lời gốc
        cues, src_lang = req.cues, (req.src_lang or "").split("-")[0] or None
        if not cues:
            job["phase"] = "transcript"
            audio_src = (a or v)[0]
            _ghi_buoc(job, "transcript", "Nhận dạng lời gốc", status="running")
            src_lang, cues = _transcribe(job, str(audio_src), 0, 25)   # tự nhận ngôn ngữ: src_lang của yêu cầu có thể chỉ là ước đoán
            _ghi_buoc(job, "transcript", status="done", detail=f"{len(cues)} dòng, ngôn ngữ {src_lang or 'không rõ'}")
            item_id = _library_item_of(req)
            if item_id:                             # lưu cạnh video: chạy lại hay dựng lại không phải nhận dạng lại
                kho.save_cues(item_id, src_lang, cues)
        if req.cues:
            _ghi_buoc(job, "transcript", "Lời gốc", status="done", detail=f"Dùng lời gốc có sẵn ({len(req.cues)} dòng)")
        if len(cues) > DUB_MAX_CUES:
            raise RuntimeError(
                f"Lời thoại có {len(cues)} dòng, vượt giới hạn {DUB_MAX_CUES} dòng của một lần lồng tiếng. "
                "Hãy chia video thành các phần ngắn hơn (tab Kho, nút Chia thành) rồi chạy từng phần.")
        gioi_dong = None                            # giới tính người nói từng dòng (cùng thứ tự `cues` sau khi sắp xếp), nếu có
        if req.cues and req.cue_genders and len(req.cue_genders) == len(req.cues) and any(req.cue_genders):
            gioi_dong = [g for _, g in sorted(zip(req.cues, req.cue_genders), key=lambda p: float(p[0][0]))]
        cues = sorted(([float(c[0]), max(float(c[1]), 0.2), str(c[2])[:300]] for c in cues), key=lambda c: c[0])
        job.setdefault("resume", {}).update(cues=cues, src_lang=src_lang)       # lưu lời gốc để chạy tiếp được
        _luu_tac_vu(job)
        total = req.duration or max(c[0] + c[1] for c in cues) + 1
        if req.duration is None or req.render or req.mux_video:     # không dựng video và đã biết thời lượng thì khỏi mở nguồn để đo lại
            try:
                total = _do_file(str((v or a)[0])).get("duration") or total
            except Exception:
                pass
        if req.cut_end:                             # đoạn kết bị cắt: tiếng và video đều dừng ở đây
            total = min(total, float(req.cut_end))
        # 2-4. Từng ngôn ngữ: dịch, đọc, ghép
        langs = [l for l in dict.fromkeys(req.langs) if l in DUB_LANGS and l != src_lang]
        # Chọn đúng ngôn ngữ gốc của video thì không lồng tiếng, chỉ xuất luôn mp3 và phụ đề của tiếng gốc
        src_export = bool(src_lang in req.langs and src_lang in DUB_LANGS)
        if not langs and not src_export:
            raise RuntimeError("Không có ngôn ngữ đích nào khác với ngôn ngữ gốc của video.")
        if req.default_lang in langs:               # ngôn ngữ mặc định làm trước để đứng đầu danh sách
            langs.remove(req.default_lang)
            langs.insert(0, req.default_lang)
        voices = asyncio.run(_list_voices()) if langs else []
        meta_req = req.meta or {}
        video_ctx = video_context(meta_req.get("title"), meta_req.get("descOrig"))     # tên và mô tả gốc: gửi kèm mọi lượt dịch lời thoại
        video_kw = {"video": video_ctx} if video_ctx else {}
        lib_item = _library_item_of(req)            # mục Kho là nguồn (None khi nguồn là link/file tải lên): chỉ mục Kho mới lưu bản dịch
        lo0 = 25.0 if not req.cues else 0.0
        lock = threading.Lock()
        warnings: list = []                         # cảnh báo không làm hỏng tác vụ (dòng đọc lỗi bị bỏ trống...)
        translators: dict = {}                      # {mã ngôn ngữ: {name, by, fallback}}: trình dịch THẬT SỰ đã dùng, để giao diện hiện
        progress ={l: (1.0 if l in results else 0.0) for l in langs}          # 0..1 cho từng ngôn ngữ
        stages: dict = {}
        for l in langs:                              # kế hoạch hiện sẵn ở trang Quy trình: mỗi ngôn ngữ một bước, chạy song song với nhau
            _ghi_buoc(job, f"lang:{l}", f"Dịch và đọc: {DUB_LANGS[l][3]}", status="done" if l in results else "pending")
        # Dò chữ cần che / chữ ở góc (OCR) chỉ cần HÌNH của video gốc, không cần bản dịch hay giọng đọc: chạy ngay bây giờ, song song với dịch + đọc
        # (lúc đó CPU thường rảnh vì chủ yếu chờ mạng) thay vì đợi dựng xong video rồi mới dò. Không dùng được (nguồn là link, không có OCR) thì
        # `_auto_edit` tự dò như trước trên video đã dựng.
        quet_truoc = None
        if req.render and req.auto_edit and v is not None and (langs or src_export) and chuan_bi != CHUAN_BI_MANG:
            try:
                quet_truoc = _bat_dau_quet_truoc(job, req.auto_edit, v, total)
            except Exception:
                quet_truoc = None
        do_phu_de = _DoViTriPhuDe(job, lib_item) if (
            v is not None and (langs or src_export) and chuan_bi != CHUAN_BI_MANG and _can_do_vi_tri(req, lib_item)) else None

        def chu_chung() -> None:
            """Chữ tiến độ chung = chữ của từng ngôn ngữ, rồi chữ của bước gắn nhãn cảm xúc nếu còn chạy (gọi khi đang giữ `lock`)."""
            job["stage"] = "; ".join([stages[l] for l in langs if l in stages] + ([stages["cam_xuc"]] if "cam_xuc" in stages else [])) or job.get("stage")

        def bao_cx(chu: str | None) -> None:
            with lock:
                if chu:
                    stages["cam_xuc"] = chu
                else:
                    stages.pop("cam_xuc", None)
                chu_chung()

        def step(lang: str, text: str | None, frac: float) -> None:
            _ghi_buoc(job, f"lang:{lang}", status="done" if frac >= 1.0 else "running", percent=round(frac * 100), detail=text or "")
            with lock:
                progress[lang] = frac
                if text:
                    stages[lang] = text
                else:
                    stages.pop(lang, None)
                job["percent"] = lo0 + (92.0 - lo0) * sum(progress.values()) / max(1, len(langs))
                chu_chung()

        # Biểu cảm: gắn nhãn cảm xúc cho từng dòng lời gốc MỘT lần, ở luồng riêng SONG SONG với dịch và bước dò chữ ở trên (11/12/2026; trước đó chạy xong mới
        # bắt đầu dịch). Nhãn chỉ theo lời gốc nên không cần bản dịch. Cả hai thường cùng đi Claude CLI: nó cho `claude_code.GOI_CUNG_LUC` lượt cùng lúc, lượt
        # thừa chờ chỗ trống (không hỏng gì, chỉ bớt lợi). Chỗ nào cần nhãn (đọc sớm, khoá bản tiếng, lượt đọc chính) thì chờ `cx.lay`. Chỉ khi còn ngôn ngữ
        # phải làm (chạy tiếp mà mọi ngôn ngữ đã xong thì khỏi gắn).
        cx = (_NhanCamXuc(lambda: _buoc_cam_xuc(job, req, cues, lib_item, video_ctx, warnings, lock, bao=bao_cx))
              if any(l not in results for l in langs) else None)

        def work(lang: str) -> None:
            """Một ngôn ngữ (chạy song song với các ngôn ngữ khác). Lỗi thì ghi công đoạn đang làm của CHÍNH ngôn ngữ này
            vào job["phase"], để workflows biết bước nào hỏng (không bị ngôn ngữ khác ghi đè)."""
            ph = {"p": "voice"}
            try:
                _work(lang, ph)
            except BaseException:
                if not job.get("_phase_locked"):     # lỗi đầu tiên mới đáng kể; các ngôn ngữ khác bị huỷ theo sau không được ghi đè
                    job["phase"], job["_phase_locked"] = ph["p"], True
                raise

        def _work(lang: str, ph: dict) -> None:
            _kiem_tra_huy(job)
            gcode, locale, iso3, label = DUB_LANGS[lang]
            chosen = (req.voices or {}).get(lang)
            voice = chosen if chosen and _voice_ok(voices, lang, chosen) else _pick_voice(voices, locale, req.gender)
            if not voice:
                raise RuntimeError(f"Không có giọng đọc cho {label}.")
            giong_dong = [voice] * len(cues)          # giọng từng dòng: mặc định một giọng; có giới tính từng dòng thì theo giới của người nói
            if gioi_dong:
                theo_gioi: dict = {req.gender: voice}

                def giong_cua(gioi: str) -> str | None:
                    if gioi not in theo_gioi:
                        rieng = ((req.voices_by or {}).get(gioi) or {}).get(lang)
                        theo_gioi[gioi] = rieng if rieng and _voice_ok(voices, lang, rieng) else _pick_voice(voices, locale, gioi)
                    return theo_gioi[gioi]
                giong_dong = [(giong_cua(g) if g else None) or voice for g in gioi_dong]
            giong_chu_ky = voice if len(set(giong_dong)) <= 1 else voice + "|" + hashlib.sha1(json.dumps(giong_dong).encode("utf-8")).hexdigest()[:12]
            ph["p"] = "translate"
            tr_key = _translation_key([c[2] for c in cues], gcode, req.genre, req.style_note)
            texts = kho.get_translation(lib_item, lang, tr_key, len(cues)) if lib_item else None
            som = None                                   # bộ đọc giọng sớm (xem `_DocSom`): chỉ khi còn phải dịch và có mục Kho để lưu từng dòng đã đọc
            if texts is None:
                eng = current_engine()
                step(lang, f"{label}: đang dịch bằng {engine_name(eng)}", 0.0)
                if DOC_SOM and lib_item and chuan_bi != CHUAN_BI_MANG:
                    som = _DocSom(lib_item, job, giong_dong, req.rate, job_dir / f"tts_som_{lang}", nhan_dong=cx.lay if cx else None)
                if eng in TRINH_WEB and len(cues) > TRANSLATE_MAX_ITEMS:          # mọi AI web chat (ChatGPT, DeepSeek, Meta AI, Grok, Qwen; 20/11/2026)
                    # lời thoại dài: dịch nháp có ngữ cảnh rồi rà lại toàn bộ cho nhất quán (ai/services/dich_dai.py). DeepSeek (16/11/2026) cũng đi đường này vì
                    # lô to bị cụt thì được CHIA ĐÔI dần (500 -> 250 -> 125 -> 60) thay vì cả lô 500 dòng rơi về Google như đường dịch từng lô (đã gặp: video 71 phút
                    # gần như toàn bản Google, đọc như dịch máy); nhưng KHÔNG rà lại (`ra_soat=False`): rà lại gửi thêm khoảng một tin mỗi 60 dòng, gấp nhiều lần
                    # số tin dịch nháp, trong khi lời dặn biên tập phụ đề đã nằm trong lượt dịch nháp.
                    # LÀM ĐẾN ĐÂU LƯU ĐẾN ĐÓ: bản dịch nháp (từng lô) và bước rà lại (bảng thuật ngữ, từng đoạn) lưu cạnh video ngay khi xong, nên server
                    # khởi động lại, huỷ hay lỗi giữa chừng thì lần chạy sau dịch TIẾP chứ không dịch lại từ đầu (dich_dai.translate_series, `nho`)
                    nho = {"doc": lambda: kho.get_partial_translation(lib_item, lang, tr_key, len(cues)),
                           "ghi": lambda ds, pol: kho.save_partial_translation(lib_item, lang, tr_key, ds, pol)} if lib_item else None
                    if nho is not None and dich_som.DICH_SOM:
                        # Dịch nháp SỚM (N1): quy trình đã dịch trước các lô đầu trong lúc hiệu đính chữ OCR (`dich_som.DichSom`), lưu theo CHUỖI khoá nội dung. Dùng lại phần đầu liên
                        # tục khớp từng chữ với lời hiện tại, nếu dài hơn bản dịch dở sẵn có. Không khớp (lời, thể loại, ghi chú đổi...) thì bỏ qua, không bao giờ dùng nhầm.
                        doc_dich_dang = nho["doc"]
                        ten_som, khoa_som = dich_som.ten_diem_dung(gcode), dich_dai.khoa_tham_so(gcode, req.genre, req.style_note, video_ctx)

                        def doc_nhap_som():
                            luu = doc_dich_dang()
                            som = dich_dai.doc_ban_nhap_som(kho.get_checkpoint(lib_item, ten_som, khoa_som), [c[2] for c in cues], khoa_som)
                            return {"drafts": som, "polish": None} if len(som) > len((luu or {}).get("drafts") or []) else luu
                        nho["doc"] = doc_nhap_som
                    res = translate_series([c[2] for c in cues], gcode, req.genre, req.style_note, lambda: _kiem_tra_huy(job),
                                           lambda text, f: step(lang, f"{label}: {text}", 0.14 * f), nho=nho,
                                           **({"on_stable": som.them} if som else {}), **({"ra_soat": False} if eng != "chatgpt" else {}), **video_kw)
                    texts, pol = res["texts"], res["polish"]
                    if res["failed"]:
                        # Chỉ dịch bằng AI (16/11/2026, đã gỡ Google Translate): còn dòng AI không dịch được thì DỪNG bước Dịch, không đọc chữ gốc bằng giọng
                        # tiếng Việt. Phần đầu đã dịch xong đã lưu (`nho`) nên lần chạy sau dịch tiếp từ đó.
                        raise RuntimeError(f"{label}: AI dịch lỗi ({res['error'] or 'không rõ'}), còn {len(res['failed'])}/{len(cues)} dòng chưa dịch được. "
                                           "Phần đã dịch đã được lưu, chạy lại để dịch tiếp (không còn dịch dự phòng bằng Google Translate).")
                    fb = res["error"] and res["degraded"]
                    # AI THẬT SỰ đã dịch (27/11/2026, người dùng: "hiển thị thêm dịch bằng AI nào"): `eng` chỉ là AI đứng đầu lúc bắt đầu, Claude hết lượt hay lỗi
                    # giữa chừng thì phần sau do ChatGPT / DeepSeek... dịch. Không có số liệu (bản dịch giả trong test, dùng lại hết bản cũ) thì như trước.
                    theo_ai = res.get("theo_ai") or {}
                    ten_ai = (next(iter(theo_ai)) if len(theo_ai) == 1 else
                              ", ".join(f"{t} {s} dòng" for t, s in sorted(theo_ai.items(), key=lambda x: -x[1]))) if theo_ai else engine_name(eng)
                    ten_luu = ten_ai                             # tên lưu cạnh bản dịch (không kèm "dùng lại N dòng" của riêng lần này)
                    if res.get("dung_lai") and theo_ai:
                        ten_ai += f" (dùng lại {res['dung_lai']} dòng đã dịch lần trước)"
                    used = ten_ai + (" (đã rà lại cho nhất quán)" if pol and pol["changed"] else "")
                    if fb:
                        used = ten_luu = f"{engine_name(eng)} lỗi, một phần dịch bằng AI qua API key"
                    if lib_item:
                        kho.save_translation(lib_item, lang, tr_key, texts, by=ten_luu)   # 28/11/2026: nhớ AI đã dịch để lần dùng lại vẫn nói được
                        if dich_som.DICH_SOM:
                            kho.clear_checkpoint(lib_item, dich_som.ten_diem_dung(gcode))        # đã có bản dịch đủ: bỏ các lô dịch sớm
                    with lock:
                        if fb:
                            warnings.append(f"{label}: {engine_name(eng)} lỗi ({res['error']}), {res['degraded']} dòng "
                                            "đã dịch bằng AI qua API key và chưa được rà lại; chạy lại công đoạn dịch khi trang chat ổn.")
                        if pol and (pol["failed"] or pol["stopped"]):
                            warnings.append(f"{label}: bước rà lại cho nhất quán chưa xong ({pol['failed']} đoạn lỗi), phần đó giữ bản dịch nháp.")
                        translators[lang] = {"code": lang, "name": label, "by": used, "fallback": bool(fb)}
                    step(lang, f"{label}: đã dịch xong bằng {used}", 0.14)    # giai đoạn cuối của bước Dịch ở trang Kết quả: nói rõ AI nào đã dịch
                else:
                    batches = [[c[2] for c in cues[i:i + TRANSLATE_BATCH]] for i in range(0, len(cues), TRANSLATE_BATCH)]
                    fell_back: list = []                # dòng AI không dịch được (lỗi hoặc chưa bật AI): có thì bước Dịch báo lỗi
                    reports: list = []                  # mỗi lô một báo cáo: trình dịch thật sự dùng, lỗi gì
                    # Làm đến đâu lưu đến đó: nhiều lô thì mỗi lô dịch tốt xong được lưu ngay (lô rơi về nguyên văn thì không), lần chạy sau dùng lại các lô đó.
                    # Khoá = `tr_key` (băm của lời gốc + cách dịch) nên đổi lời gốc hay thể loại thì không dùng nhầm.
                    ten_ck = f"dich_{lang}"
                    ck_khoa = lib_item and len(batches) > 1
                    da_dich: dict = kho.get_checkpoint(lib_item, ten_ck, tr_key) if ck_khoa else {}
                    khoa_ghi = threading.Lock()

                    def translate_batch(ib: tuple) -> list:
                        i, batch = ib
                        _kiem_tra_huy(job)
                        cu = da_dich.get(str(i))
                        if isinstance(cu, list) and len(cu) == len(batch) and all(isinstance(t, str) for t in cu):
                            if som:
                                som.them(i * TRANSLATE_BATCH, cu)    # lô đã dịch sạch ở lần chạy trước cũng đọc sớm được
                            return cu                   # lô này đã dịch xong ở lần chạy trước
                        rep: dict = {}
                        tr = translate_texts(batch, gcode, req.genre, req.style_note, rep, **video_kw)
                        reports.append(rep)
                        out = []
                        loi_lo = False
                        for t, b in zip(tr, batch):
                            if not b.strip():
                                out.append(b)           # dòng nguồn rỗng: không có gì để dịch
                            elif t and not t.get("error") and t.get("text"):
                                out.append(t["text"])
                            else:
                                fell_back.append(b)
                                loi_lo = True
                                out.append(b)
                        if ck_khoa and not loi_lo:
                            with khoa_ghi:
                                da_dich[str(i)] = out
                                kho.save_checkpoint(lib_item, ten_ck, tr_key, dict(da_dich))
                        if som and not loi_lo:
                            som.them(i * TRANSLATE_BATCH, out)       # chỉ lô dịch SẠCH mới đọc sớm
                        return out

                    with ThreadPoolExecutor(3) as ex:
                        texts = [t for part in ex.map(translate_batch, list(enumerate(batches))) for t in part]
                    if fell_back:
                        # Chỉ dịch bằng AI (16/11/2026, đã gỡ Google Translate): không đọc chữ gốc bằng giọng tiếng Việt. Lô đã dịch sạch đã lưu (`ck_khoa`).
                        loi = next((r.get("error") for r in reports if r.get("error")), None) or "không rõ"
                        raise RuntimeError(f"{label}: AI dịch lỗi ({loi}), còn {len(fell_back)}/{len(cues)} dòng chưa dịch được. "
                                           + ("Các lô đã dịch xong đã được lưu, chạy lại để dịch tiếp" if ck_khoa else "Chạy lại để dịch")
                                           + " (không còn dịch dự phòng bằng Google Translate).")
                    seen = [r["engine"] for r in reports if r.get("engine")]
                    chinh = max(set(seen), key=seen.count) if seen else eng
                    used = engine_name(chinh)
                    if lib_item:                        # lưu cạnh video: đổi giọng/dựng lại không phải dịch lại
                        kho.save_translation(lib_item, lang, tr_key, texts, by=None if chinh == "cache" else used)
                        if ck_khoa:
                            kho.clear_checkpoint(lib_item, ten_ck)
                    with lock:
                        translators[lang] = {"code": lang, "name": label, "by": used, "fallback": False}
            else:
                with lock:
                    translators[lang] = {"code": lang, "name": label, "by": _nhan_ban_dich_da_luu(kho.translation_by(lib_item, lang, tr_key) if lib_item else None),
                                         "fallback": False}
            if som is not None:
                # Dịch xong: dừng bộ đọc sớm TRƯỚC lượt đọc chính (hai bên không được cùng đọc một dòng); dòng đã đọc sớm nằm trong bộ nhớ đệm nên lượt chính lấy lại ngay
                so_som = som.ket_thuc()
                if so_som:
                    step(lang, f"{label}: đã đọc sớm {so_som} dòng trong lúc dịch", 0.14)
            # Nhãn cảm xúc (gắn song song với dịch, xem `_NhanCamXuc`): phải có trước khoá bản tiếng và lượt đọc chính
            nhan_dong = None
            if cx is not None:
                if not cx.xong():
                    step(lang, f"{label}: chờ gắn nhãn cảm xúc xong", 0.14)
                nhan_dong = cx.lay(lambda: _kiem_tra_huy(job))
            if chuan_bi == CHUAN_BI_MANG:
                step(lang, f"{label}: đã dịch sẵn", 1.0)
                return
            if nhan_dong:                                # biểu cảm khác nhau thì bản tiếng khác nhau: đưa vào chữ ký giọng của khoá bản tiếng đã lưu
                giong_chu_ky += "|cx:" + hashlib.sha1(",".join(nhan_dong).encode("utf-8")).hexdigest()[:10]
            # Ghi công người thuyết minh (14/11/2026): SAU khi dịch xong, chèn câu "Phim được thuyết minh bởi <tên>" thành MỘT dòng riêng vào khoảng trống không ai nói
            # (không ở đầu video) để giọng đọc luôn câu đó. Chỉ dùng cho bước đọc giọng và phụ đề: bản dịch lưu vào Kho (`texts`) KHÔNG có dòng này, vì nó gắn với đúng
            # danh sách lời gốc (`tr_key`). Các danh sách song song (chữ, mốc, giọng, nhãn cảm xúc) đều thêm đúng một phần tử ở cùng vị trí.
            cues_g, texts_g, giong_g, nhan_g, chi_so_cc = cues, texts, giong_dong, nhan_dong, set()
            if lang == "vi" and req.sub_credit:
                # mỗi 15 phút một lần (28/11/2026, `tim_cac_cho_ghi_cong`); chèn từ CUỐI lên để vị trí (tính theo `cues` gốc) của các chỗ trước không lệch
                cac_cho = dot_phu_de.tim_cac_cho_ghi_cong(cues, texts, total, req.sub_credit, _speakable)
                if cac_cho:
                    dong_cc = dot_phu_de.dong_ghi_cong(req.sub_credit)
                    cues_g, texts_g, giong_g = list(cues), list(texts), list(giong_dong)
                    nhan_g = list(nhan_dong) if nhan_dong else nhan_dong
                    for k, bd, dai in reversed(cac_cho):
                        cues_g.insert(k, [bd, dai, dong_cc])
                        texts_g.insert(k, dong_cc)
                        giong_g.insert(k, voice)
                        if nhan_g:
                            nhan_g.insert(k, cam_xuc.MAC_DINH)
                    chi_so_cc = {k + j for j, (k, _bd, _dai) in enumerate(cac_cho)}   # chỉ số các dòng ghi công trong danh sách đã chèn
                else:
                    with lock:
                        warnings.append(f"{label}: không có khoảng trống đủ dài (sau đoạn đầu video) để chèn câu «{dot_phu_de.dong_ghi_cong(req.sub_credit)}», nên không ghi công.")

            def kw_nhan_g(chi_so: list | None = None) -> dict:
                """Tham số `nhan_dong` cho các hàm đọc giọng (theo danh sách đã thêm dòng ghi công), chỉ khi có biểu cảm: hàm giả thay thế trong test có chữ ký cố định."""
                if not nhan_g:
                    return {}
                return {"nhan_dong": list(nhan_g) if chi_so is None else [nhan_g[i] for i in chi_so]}

            def texts_de_luu() -> list:
                """Bản dịch để lưu vào Kho: bỏ dòng ghi công (nếu có) nhưng giữ các dòng đã rút gọn."""
                return [t for i, t in enumerate(texts_g) if i not in chi_so_cc]
            ph["p"] = "voice"
            voice_name = _voice_label(voice) + (" và giọng theo từng người nói" if len(set(giong_dong)) > 1 else "")
            need_m4a = bool(req.mux_video or req.render)            # mp4 chứa luồng AAC nên cần thêm bản m4a để ghép
            # Bản tiếng đã đọc và mix ở lần chạy trước (cùng lời dịch, giọng, tốc độ, tiếng gốc...) thì dùng lại, khỏi đọc lại.
            # Nhạc nền nằm trong khoá (file và âm lượng), nên chạy lại với CÙNG file nhạc vẫn dùng được; đổi nhạc thì khoá đổi.
            vkey = vparts = None
            orig_src = (a or v)[0] if req.orig_volume > 0.01 else None
            music_src = music[0] if music is not None and req.music_volume > 0.01 else None

            def khoa_tieng() -> tuple:
                return (_voice_key(texts_g, giong_chu_ky, req.rate, total, req.orig_volume, req.duck, orig_src, music_src, req.music_volume),
                        _voice_parts(texts_g, giong_chu_ky, req.rate, total, req.orig_volume, req.duck, orig_src, music_src, req.music_volume))
            if lib_item:
                vkey, vparts = khoa_tieng()
            cached = kho.get_voice(lib_item, lang, vkey, need_m4a) if vkey else None
            if vkey and not cached:             # từng có bản lưu mà không khớp: nói rõ cái gì đổi, khỏi phải đoán vì sao đọc lại
                truoc = kho.get_voice_parts(lib_item, lang)
                doi = [k for k in vparts if truoc and vparts[k] != truoc.get(k)]
                if doi:
                    with lock:
                        warnings.append(f"{label}: làm lại bản tiếng vì {', '.join(doi)} khác với bản đã lưu (dòng nào đã đọc rồi thì dùng lại).")
            mp3 = job_dir / f"{lang}.mp3"
            m4a = job_dir / f"{lang}.m4a" if need_m4a else None
            if chuan_bi and cached:
                step(lang, f"{label}: đã có bản tiếng", 1.0)
                return
            doc_giong = _tts_tung_luot if chuan_bi else _tts_co_nho
            lich_g: list | None = None              # chỗ giọng thật sự nằm từng dòng ([bắt đầu, kết thúc] | None): phụ đề theo đó
            if cached:
                step(lang, f"{label}: dùng bản tiếng đã lưu", 0.9)
                moc_luu = cached.get("moc")
                lich_g = moc_luu if isinstance(moc_luu, list) and len(moc_luu) == len(cues_g) else None
                subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(cached["mp3"]), "-c", "copy",
                                "-metadata", f"language={iso3}", "-metadata", f"title={base} ({label})", str(mp3)],
                               check=True, capture_output=True)       # chép luồng, chỉ ghi lại thẻ tên theo tiêu đề hiện tại
                if m4a is not None:
                    shutil.copyfile(cached["m4a"], m4a)
            else:
                tdir = job_dir / f"tts_{lang}"
                tdir.mkdir(exist_ok=True)
                step(lang, f"{label}: đang đọc bằng giọng {voice_name}", 0.15)
                items = [(t, tdir / f"{i:04d}.mp3") for i, t in enumerate(texts_g)]
                paths = asyncio.run(doc_giong(lib_item, items, giong_g, job,
                                                    lambda f: step(lang, f"{label}: đang đọc bằng giọng {voice_name}", 0.15 + 0.65 * f), req.rate, **kw_nhan_g()))
                _kiem_tra_huy(job)
                retry = [i for i, p in enumerate(paths) if not p and _speakable(texts_g[i])]
                if retry:                           # edge-tts hay rớt lẻ tẻ: đọc lại một lượt những dòng lỗi trước khi tính là lỗi
                    again = asyncio.run(_tts_co_nho(lib_item, [items[i] for i in retry], [giong_g[i] for i in retry], job, lambda f: None, req.rate, **kw_nhan_g(retry)))
                    for i, p in zip(retry, again):
                        paths[i] = p
                    _kiem_tra_huy(job)
                failed, speakable = _tts_failures(texts_g, paths)
                if failed > speakable * TTS_MAX_FAIL:
                    raise RuntimeError(f"{label}: {failed}/{speakable} dòng không đọc được bằng giọng {voice_name}, "
                                       "video sẽ bị thiếu tiếng. Hãy chạy lại sau (dịch vụ đọc có thể đang tạm lỗi).")
                if failed:
                    with lock:
                        warnings.append(f"{label}: {failed}/{speakable} dòng không đọc được nên bị bỏ trống.")
                if _fit_available() and not failed:
                    step(lang, f"{label}: đang rút gọn các dòng đọc quá dài", 0.78)

                    def redo(pairs: list) -> list:
                        extra = [(t, tdir / f"{i:04d}.fit.mp3") for t, i in pairs]
                        return asyncio.run(_tts_co_nho(lib_item, extra, [giong_g[i] for _, i in pairs], job, lambda f: None, req.rate, **kw_nhan_g([i for _, i in pairs])))
                    try:
                        fitted = _fit_to_slots(cues_g, texts_g, paths, total, lambda items: shorten_texts(items, gcode), redo)
                    except Exception as e:             # AI lỗi hay hết lượt: giữ bản cũ, chỉ phải tăng tốc như trước
                        _kiem_tra_huy(job)
                        fitted = 0
                        with lock:
                            warnings.append(f"{label}: không rút gọn được các dòng đọc quá dài ({str(e)[:100]}), giọng sẽ được tăng tốc.")
                    _kiem_tra_huy(job)
                    if fitted:
                        with lock:
                            warnings.append(f"{label}: đã rút gọn {fitted} dòng dịch dài hơn khoảng thời gian của dòng để giọng khỏi bị tăng tốc quá gấp.")
                        if lib_item:                   # lưu bản đã rút gọn: lần chạy sau dùng lại, khoá bản tiếng đổi theo lời mới
                            kho.save_translation(lib_item, lang, tr_key, texts_de_luu())
                        if vkey:
                            vkey, vparts = khoa_tieng()
                if chuan_bi:
                    step(lang, f"{label}: đã đọc giọng sẵn", 1.0)
                    return
                step(lang, f"{label}: đang ghép vào mốc thời gian", 0.8)
                tk: dict = {}
                lich_g = []
                pcm = _compose_track(cues_g, paths, total, thong_ke=tk, lich=lich_g, **({"nhan_dong": list(nhan_g)} if nhan_g else {}))
                if tk.get("nhanh", 0) >= 3 and tk["nhanh"] >= 0.02 * tk.get("so_dong", 0):     # đo độ đều của tốc độ: cụm thoại quá dày vẫn phải nén riêng vài dòng thì nói rõ
                    tran, nhanh_nhat = f"{max(_toc_do_san(), TOC_DO_TOI_DA):g}".replace(".", ","), f"{tk['toi_da']:.2f}".replace(".", ",")
                    with lock:
                        warnings.append(f"{label}: {tk['nhanh']}/{tk['so_dong']} dòng vẫn phải đọc nhanh hơn {tran} lần (nhanh nhất {nhanh_nhat} lần) vì đoạn thoại quá dày, "
                                        f"lời dịch dài hơn hẳn lời gốc dù giọng đã được trễ tới {f'{TRE_CUNG:g}'.replace('.', ',')} giây.")
                wav = job_dir / f"{lang}.wav"
                _write_wav(wav, pcm)
                if music is not None or req.orig_volume > 0.01:
                    step(lang, f"{label}: đang trộn nhạc nền và tiếng gốc", 0.85)
                    mixed = job_dir / f"{lang}.mix.wav"
                    src = (a or v)[0] if req.orig_volume > 0.01 else None
                    _mix_bed(wav, mixed, total, src, music[0] if music else None, req.orig_volume, req.music_volume, req.duck,
                             vung_giong=[(g[0], g[1]) for g in lich_g if g])
                    os.replace(mixed, wav)
                loc_am_luong: list = []
                if LOUDNESS_TARGET:
                    step(lang, f"{label}: đang chuẩn hoá âm lượng", 0.9)
                    loc_am_luong = _loc_chuan_hoa(wav)       # chỉ ĐO; mức tăng được áp ngay trong hai lệnh mã hoá bên dưới (không ghi lại cả file wav)
                ma_hoa = [[FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(wav), *loc_am_luong, "-c:a", "libmp3lame",
                           "-q:a", "3", "-metadata", f"language={iso3}", "-metadata", f"title={base} ({label})", str(mp3)]]
                if m4a is not None:
                    ma_hoa.append([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(wav), *loc_am_luong, "-c:a", "aac",
                                   "-b:a", "128k", str(m4a)])
                step(lang, f"{label}: đang mã hoá {'mp3 và m4a' if m4a is not None else 'mp3'}", 0.92)
                _ma_hoa_song_song(ma_hoa)                # hai lệnh (mỗi lệnh một luồng CPU) chạy cùng lúc, xem `_ma_hoa_song_song`
                wav.unlink(missing_ok=True)
                shutil.rmtree(tdir, ignore_errors=True)
                if vkey and not failed:             # đọc đủ mọi dòng mới lưu (bản thiếu dòng sẽ được thử lại ở lần sau)
                    kho.save_voice(lib_item, lang, vkey, mp3, m4a, vparts, moc=lich_g)
            srt = job_dir / f"{lang}.srt"
            # Mốc phụ đề theo chỗ giọng thật sự nằm (giọng có thể trễ sau lời gốc tới TRE_TOI_DA giây), có luôn dòng ghi công; bản in lên hình dùng chính file này
            srt.write_text("\n".join(f"{i + 1}\n{_thoi_gian_srt(m[0])} --> {_thoi_gian_srt(m[1])}\n{t}\n"
                                     for i, (m, t) in enumerate(zip(_moc_phu_de(cues_g, lich_g), texts_g))), encoding="utf-8")
            with lock:
                files[f"audio-{lang}"] = (mp3, f"{base}.{lang}.mp3")
                if req.export_srt:
                    files[f"srt-{lang}"] = (srt, f"{base}.{srt_locale(lang, req.srt_facebook)}.srt")
                results[lang] = (iso3, label, m4a)
                # Công bố ngay ngôn ngữ vừa xong để tải trước, kể cả khi các ngôn ngữ sau bị lỗi hoặc mất kết nối
                job["files"] = dict(files)
                job["files_public"] = [{"key": k, "name": nm} for k, (_, nm) in files.items()]
                job["result"] = {"src_lang": src_lang, "langs": [{"code": l, "name": results[l][1]} for l in langs if l in results],
                                 "lines": len(cues), "has_video": False, "partial": True}
                job["done_langs"] = [{"code": l, "iso3": r[0], "label": r[1], "m4a": bool(r[2])} for l, r in results.items()]
                _luu_tac_vu(job)
            step(lang, None, 1.0)

        # Nhiều ngôn ngữ chạy song song (phần lớn thời gian là chờ mạng); lỗi ở một ngôn ngữ thì dừng cả tác vụ
        todo = [l for l in langs if l not in results]
        ex = ThreadPoolExecutor(max(1, min(DUB_PARALLEL, len(todo))))
        try:
            futs = [ex.submit(work, l) for l in todo]
            for f in as_completed(futs):
                f.result()
        except BaseException:
            job["cancel"] = True
            ex.shutdown(wait=True, cancel_futures=True)
            raise
        ex.shutdown(wait=True)
        if chuan_bi:                                 # chỉ chuẩn bị: mọi thứ đã nằm trong bộ nhớ đệm cạnh video, không ghép, không dựng, không có file kết quả
            if do_phu_de is not None:
                do_phu_de.cho(lambda: _kiem_tra_huy(job))
            _cho_quet_truoc(job, quet_truoc)
            job.update(status="done", percent=100.0, stage="Đã chuẩn bị xong")
            return
        done_tracks = [(l, results[l][0], results[l][1], results[l][2]) for l in langs]
        # 4b. Tiếng gốc của video (khi người dùng chọn chính ngôn ngữ đó): tách mp3 và ghi phụ đề từ lời gốc
        src_item: list = []
        if src_export:
            _kiem_tra_huy(job)
            job["stage"] = "Đang xuất tiếng gốc..."
            _, _, s_iso3, s_label = DUB_LANGS[src_lang]
            s_src = str((a or v)[0])
            s_mp3 = job_dir / f"{src_lang}.mp3"
            proc = _chay_tien_trinh(job, [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *_tuy_chon_dau_vao_ffmpeg(s_src), "-i", s_src,
                                   "-vn", "-c:a", "libmp3lame", "-q:a", "3", "-metadata", f"language={s_iso3}",
                                   "-metadata", f"title={base} ({s_label}, gốc)", str(s_mp3)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
            err = proc.communicate()[1]
            job.pop("proc", None)
            _kiem_tra_huy(job)
            if proc.returncode != 0:
                raise RuntimeError("Không tách được tiếng gốc: " + (err or "")[-200:])
            files[f"audio-{src_lang}"] = (s_mp3, f"{base}.{src_lang}.mp3")
            if req.export_srt or (req.render and req.burn_subs):     # cần cả khi chỉ để in phụ đề gốc lên video
                s_srt = job_dir / f"{src_lang}.srt"
                s_srt.write_text("\n".join(f"{i + 1}\n{_thoi_gian_srt(c[0])} --> {_thoi_gian_srt(c[0] + c[1])}\n{c[2]}\n"
                                           for i, c in enumerate(cues)), encoding="utf-8")
                if req.export_srt:
                    files[f"srt-{src_lang}"] = (s_srt, f"{base}.{srt_locale(src_lang, req.srt_facebook)}.srt")
            src_item = [{"code": src_lang, "name": f"{s_label} (gốc)"}]
        # 5. Tuỳ chọn: gói tất cả mp3 và phụ đề vào một file zip
        if req.make_zip:
            job["stage"] = "Đang đóng gói..."
            zpath = job_dir / "all.zip"
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
                for k, (p, nm) in files.items():
                    z.write(p, nm)
            files["zip"] = (zpath, f"{base}.mp3_da_ngon_ngu.zip")
        # 6. Tuỳ chọn: ghép hình + (tiếng gốc) + các luồng lồng tiếng vào một mp4, rồi kiểm tra thành phẩm (xem `_buoc_dung_video`)
        if do_phu_de is not None:
            do_phu_de.dien(req)
            _luu_tac_vu(job)
        want_video, qc = _buoc_dung_video(job, req, job_dir, base, v, a, done_tracks, src_export, src_lang, total, lib_item, quet_truoc, files, warnings)
        job["files"] = files
        job["files_public"] = [{"key": k, "name": nm} for k, (_, nm) in files.items()]
        src_probe = (v[2] if v and v[2] else {})       # kích thước video nguồn, để giao diện so với thành phẩm (`qc.width/height`)
        job["result"] = {"src_lang": src_lang, "langs": src_item + [{"code": l, "name": lab} for l, _, lab, _ in done_tracks],
                         "source": {"width": src_probe.get("width"), "height": src_probe.get("height")},
                         "lines": len(cues), "has_video": want_video, "has_edited": "video-edited" in files,
                         "edit_error": job.get("edit_error"), "warnings": list(warnings), "qc": qc,
                         "translate": [translators[l] for l in langs if l in translators]}
        job.update(status="done", percent=100.0, stage="Hoàn tất")
        _luu_tac_vu(job)
    except Exception as e:
        if job.get("pause") and (job.get("resume") or {}).get("cues"):
            _dong_buoc_dang_chay(job, "skip", "Đã tạm dừng")
            job.update(status="paused", error=None, stage="Đã tạm dừng, có thể chạy tiếp")
        else:
            _dong_buoc_dang_chay(job, "error", str(e)[:160] or "Lỗi không rõ")
            job.update(status="error", error=str(e)[:300] or "Lỗi không rõ")
        _luu_tac_vu(job)
    finally:
        if job.get("purge"):                    # người dùng đã yêu cầu xoá khi tác vụ còn chạy
            _xoa_tac_vu(job)


# ---------------------------------------------------------------- chỉnh sửa tự động sau khi dựng video
def _saved_logo_path() -> Path | None:
    return next((p for p in sorted((THU_MUC_BIEN_TAP.parent / "logo").glob("default.*")) if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")), None)


def _saved_logo_upload(ma_thu_vien: str | None = None) -> str | None:
    """Đăng ký logo như một file tải lên: logo riêng của quy trình trong thư viện logo (`ma_thu_vien`) hoặc, không có mã, logo mặc định
    (data/logo/default.*, lưu ở tab Chỉnh sửa); None nếu logo đó không còn."""
    logo = thu_vien_logo.duong_dan(ma_thu_vien) if ma_thu_vien else _saved_logo_path()
    if logo is None:
        return None
    uid = tao_ma_moi()
    dst = THU_MUC_BIEN_TAP / "uploads" / f"{uid}{logo.suffix.lower()}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(logo, dst)
    with _khoa_bien_tap:
        _cac_tep_tai_len[uid] = {"path": str(dst), "created": time.time()}
    return uid


# ---------------------------------------------------------------- các bước của tác vụ (hiện chi tiết ở trang Quy trình)
_khoa_buoc = threading.Lock()
GIAI_DOAN_TOI_DA = 30                                         # giai đoạn nhỏ giữ cho mỗi bước con (chữ tiến độ đổi nhiều lần; chặn phình bộ nhớ)


def _khoa_giai_doan(chu: str) -> str:
    """Khoá nhận ra "cùng một giai đoạn": bỏ số đếm, mốc giờ và phần trăm, nên "đang dịch nháp 12/334 dòng" và "... 80/334 dòng" là MỘT giai đoạn, "cắt mốc
    59:40 / 1:11:45" và "cắt mốc 1:11:40 / 1:11:45" cũng vậy (trước 17/11/2026 mốc có thêm giờ thứ hai thành giai đoạn riêng)."""
    chu = re.sub(r"\d+(?::\d+)+", "", str(chu or ""))
    chu = re.sub(r"\d+\s*/\s*\d+", "", chu)
    chu = re.sub(r"\d+(?:[.,]\d+)?%?", "", chu)
    return re.sub(r"\s+", " ", chu).strip()


def _dong_giai_doan(giai_doan: dict, trang_thai: str, bay_gio: float) -> None:
    """Đóng giai đoạn đang chạy: cộng thời gian của đợt vừa rồi vào `seconds` (một giai đoạn có thể được mở lại nhiều lần)."""
    if giai_doan.get("status") == "running" and giai_doan.get("started"):
        giai_doan["seconds"] = round((giai_doan.get("seconds") or 0.0) + (bay_gio - giai_doan["started"]), 1)
        giai_doan["t1"] = bay_gio
    giai_doan["status"], giai_doan["started"] = trang_thai, None


def _ghi_giai_doan(b: dict, chu: str, bay_gio: float) -> None:
    """Giai đoạn nhỏ (cấp 3 ở trang Kết quả video): mỗi lần chữ tiến độ của bước con đổi sang việc khác thì giai đoạn cũ xong và giai đoạn mới bắt đầu;
    cùng một việc (chỉ khác số đếm) thì chỉ cập nhật chữ. Việc đã làm rồi mà quay lại thì mở lại giai đoạn cũ (cộng dồn thời gian) chứ không thêm dòng."""
    # Chữ tiến độ của ngôn ngữ mở đầu bằng tên ngôn ngữ ("Tiếng Việt: đang dịch ..."): bước con đã mang tên đó nên bỏ đi cho gọn
    dau, phan_cach, con_lai = chu.partition(": ")
    if phan_cach and con_lai and str(b.get("name") or "").endswith(dau):
        chu = con_lai
    khoa = _khoa_giai_doan(chu)
    if not khoa:
        return
    ds = b.setdefault("phases", [])
    dang_chay = next((p for p in ds if p.get("status") == "running"), None)
    if dang_chay is not None and dang_chay["key"] == khoa:
        dang_chay["text"] = chu[:160]
        return
    if dang_chay is not None:
        _dong_giai_doan(dang_chay, "done", bay_gio)
    cu = next((p for p in ds if p["key"] == khoa), None)
    if cu is not None:
        cu["text"], cu["status"], cu["started"] = chu[:160], "running", bay_gio
        return
    if len(ds) < GIAI_DOAN_TOI_DA:
        ds.append({"key": khoa, "text": chu[:160], "status": "running", "started": bay_gio, "t0": bay_gio, "t1": None, "seconds": 0.0})


def _ghi_buoc(job: dict, khoa: str, ten: str | None = None, **gia_tri) -> None:
    """Ghi/cập nhật MỘT bước của tác vụ vào `job["steps"]` (danh sách theo thứ tự xuất hiện; trang Quy trình vẽ nó): trạng thái pending | running | done |
    error | skip, `percent`, `detail` (một dòng chữ), `started` (epoch) và `seconds` (chốt khi bước kết thúc, để thấy bước nào tốn thời gian).
    Bước đang chạy mà `detail` đổi sang việc khác thì ghi thêm một giai đoạn nhỏ vào `phases` (xem `_ghi_giai_doan`); khi bước kết thúc các giai đoạn
    được đóng theo trạng thái của nó (`detail` truyền cùng lúc với trạng thái kết thúc là chữ tổng kết, không phải giai đoạn).
    Nhiều luồng ghi cùng lúc (các ngôn ngữ, bước dò chữ) nên có khoá; chỉ là thông tin hiển thị, không bao giờ làm hỏng tác vụ."""
    try:
        with _khoa_buoc:
            ds = job.setdefault("steps", [])
            b = next((x for x in ds if x["key"] == khoa), None)
            if b is None:
                b = {"key": khoa, "name": ten or khoa, "status": "pending", "percent": None, "detail": "", "started": None, "seconds": None}
                ds.append(b)
            if ten:
                b["name"] = ten
            tt = gia_tri.get("status")
            bay_gio = time.time()
            if tt == "running" and not b["started"]:
                b["started"] = bay_gio
            chu = gia_tri.get("detail")
            if isinstance(chu, str) and chu.strip() and (tt == "running" or (tt is None and b["status"] == "running")):
                _ghi_giai_doan(b, chu.strip(), bay_gio)
            if tt in ("done", "error", "skip") and b["status"] not in ("done", "error", "skip"):
                b["seconds"] = round(bay_gio - b["started"], 1) if b["started"] else 0.0
                if tt == "done":
                    b["percent"] = 100
                for p in b.get("phases") or []:
                    if p.get("status") == "running":
                        _dong_giai_doan(p, tt, bay_gio)
            b.update(gia_tri)
    except Exception:
        pass


def _giai_doan_buoc(job: dict, khoa: str, chu: str) -> None:
    """Đặt chữ tiến độ chung của tác vụ VÀ ghi nó như một giai đoạn nhỏ của bước `khoa` (dùng cho các bước chỉ đổi `job["stage"]`, ví dụ dựng video)."""
    job["stage"] = chu
    _ghi_buoc(job, khoa, detail=chu)


def _dong_buoc_dang_chay(job: dict, trang_thai: str, chi_tiet: str = "") -> None:
    """Lỗi hoặc tạm dừng giữa chừng: mọi bước còn `running` được đóng lại với trạng thái đó."""
    for b in list(job.get("steps") or []):
        if b.get("status") == "running":
            _ghi_buoc(job, b["key"], status=trang_thai, detail=chi_tiet or b.get("detail") or "")


def _chay_buoc_do(job: dict, khoa: str, ten: str, ham, huy, ghi_stage: bool, hau_to: str = "") -> tuple:
    """Chạy MỘT bước dò chữ (`ham(tien_do, huy)` -> (vùng, ghi chú)) và ghi bước `scan-<khoa>` của nó. `ghi_stage`: có ghi dòng "Đang dò ..." vào stage
    của tác vụ không (bước chạy ngầm lúc dịch/đọc thì KHÔNG, để khỏi đè dòng tiến độ của các ngôn ngữ)."""
    ma = f"scan-{khoa}"
    _ghi_buoc(job, ma, f"Dò {ten} trên hình{hau_to}", status="running", percent=0)

    def tien_do(p: float) -> None:
        _ghi_buoc(job, ma, percent=round(p))
        if ghi_stage:
            job["stage"] = f"Đang dò {ten} trên hình ({p:.0f}%)..."

    try:
        vung, ghi_chu = ham(tien_do, huy)
    except BaseException as e:
        _ghi_buoc(job, ma, status="error", detail=str(e)[:160])
        raise
    _ghi_buoc(job, ma, status="done", detail=(f"Tìm thấy chữ, {len(vung)} vùng che" if vung else "Không thấy chữ nào để che"))
    return vung, ghi_chu


def _thoi_gian_hieu_luc(total, start: float, length) -> float | None:
    return (length if length is not None else ((total - start) if total else None))


def _bat_dau_quet_truoc(job: dict, cfg, v, total) -> dict | None:
    """Bắt đầu dò chữ (cần che / ở góc) trên video NGUỒN ngay lúc còn dịch và đọc, trả về các Future để `_auto_edit` nhận. Trả None khi không áp dụng
    được: không bật dò chữ, nguồn không phải file trên máy, chưa biết thời lượng, cắt đầu/cuối vô lý, hoặc chưa cài OCR.

    Khác với dò trên video đã dựng: không thấy phụ đề mới in, chữ cần che nằm trong dải phụ đề gốc đã bị che vẫn dò được, và kết quả dò được lưu cache
    theo video nguồn nên đổi giọng hay dựng lại cũng không phải dò lại."""
    cover_texts = list(getattr(cfg, "cover_texts", None) or [])
    cover_corners = getattr(cfg, "cover_corners", None)
    if not (cover_texts or cover_corners) or not total:
        return None
    nguon = str(v[0])
    if nguon.startswith("http") or not os.path.isfile(nguon):
        return None
    start = float(cfg.trim_start or 0)
    end = (total - float(cfg.trim_end)) if cfg.trim_end else None
    if start >= total or (end is not None and end <= start + 0.5):
        return None
    length = (end - start) if end is not None else ((total - start) if start else None)
    if not tim_chu_can_che.san_sang()[0]:
        return None
    cac_buoc = {}
    if cover_texts:
        cac_buoc["texts"] = ("chữ cần che", lambda tien_do, huy: tim_chu_can_che.dung_vung(nguon, start, length, total, cover_texts, tien_do, huy))
    if cover_corners:
        cac_buoc["corners"] = ("chữ ở các góc", lambda tien_do, huy: tim_chu_can_che.dung_vung_goc(nguon, start, length, total, cover_corners, tien_do, huy))
    ket = {"start": start, "hieu_luc": _thoi_gian_hieu_luc(total, start, length), "huy": False, "futs": {}}

    def huy() -> bool:
        return bool(job.get("cancel")) or ket["huy"] or job.get("status") in ("error", "done", "paused")

    ex = ThreadPoolExecutor(len(cac_buoc), thread_name_prefix="quet-chu")
    for khoa, (ten, ham) in cac_buoc.items():
        _ghi_buoc(job, f"scan-{khoa}", f"Dò {ten} trên hình (video gốc, chạy song song)", status="pending")
        ket["futs"][khoa] = ex.submit(_chay_buoc_do, job, khoa, ten, ham, huy, False, " (video gốc, chạy song song)")
    ex.shutdown(wait=False)
    return ket


class _KhongGop(Exception):
    """Không gộp được chỉnh sửa vào lệnh dựng video (cấu hình ngoài phạm vi gộp, hoặc dò chữ lỗi): bước dựng chạy như cũ, hai lượt mã hoá."""


class _LoiGop(RuntimeError):
    """Lệnh ffmpeg đã gộp chỉnh sửa vào bước dựng bị lỗi. Chỉ lỗi này (không phải huỷ hay tạm dừng) mới cho dựng lại theo hai lượt."""


GOP_CHINH_SUA = os.environ.get("DUB_GOP_CHINH_SUA", "1") != "0"          # tắt (=0) để luôn dựng rồi mới chỉnh sửa như trước

_GOC_VI = {"tl": "trái trên", "tr": "phải trên", "bl": "trái dưới", "br": "phải dưới"}
_CACH_CHE_VI = {"blur": "xoá chữ (delogo)", "box": "hộp đen", "delogo": "xoá logo", "inpaint": "tái tạo nền"}   # "blur" xoá bằng delogo từ 20/11/2026
_KHUNG_VI = {"reels": "dọc 9:16", "youtube": "ngang 16:9", "square": "vuông 1:1"}
_FIT_VI = {"blur": "nền mờ", "crop": "cắt cho vừa khung", "pad": "viền đen"}
_VI_TRI_PHU_DE_VI = {"bottom": "dưới", "middle": "giữa", "top": "trên"}


def _thao_tac_chinh_sua(cfg, req) -> list:
    """Các thao tác chỉnh sửa tự động của lần này theo THỨ TỰ CHẠY THẬT của `_build_ffmpeg`: [{key, name, detail, status}], chỉ liệt kê cái thật sự làm.
    `req` là `EditJob` TRƯỚC khi thêm vùng che do dò chữ (nên `req.regions` chỉ gồm vùng che cố định). Dùng để trang Kết quả video liệt kê "đã làm gì" ngay cả khi
    cả chuỗi bị gộp vào lần mã hoá của bước dựng (lúc đó công đoạn Chỉnh sửa không còn lệnh ffmpeg riêng nên không có gì khác để hiện)."""
    ops: list = []

    def them(khoa: str, ten: str, chi_tiet: str) -> None:
        ops.append({"key": khoa, "name": ten, "detail": chi_tiet, "status": "pending"})

    dau, cuoi = float(cfg.trim_start or 0), float(cfg.trim_end or 0)
    if dau or cuoi:
        them("trim", "Cắt đầu và cuối", ", ".join(x for x in (f"bỏ {dau:g} giây đầu" if dau else "", f"bỏ {cuoi:g} giây cuối" if cuoi else "") if x))
    if req.regions:
        dem: dict = {}
        for r in req.regions:
            dem[r.mode] = dem.get(r.mode, 0) + 1
        them("regions", "Che vùng cố định", f"{len(req.regions)} vùng: " + ", ".join(f"{n} {_CACH_CHE_VI.get(m, m)}" for m, n in dem.items()))
    chu_can_che = list(getattr(cfg, "cover_texts", None) or [])
    if chu_can_che:
        them("texts", "Che chữ theo nội dung", ", ".join(f"«{t.text[:40]}»" for t in chu_can_che) + " · " + ", ".join(sorted({_CACH_CHE_VI.get(t.mode, t.mode) for t in chu_can_che})))
    goc = getattr(cfg, "cover_corners", None)
    if goc:
        them("corners", "Che chữ ở các góc", f"góc {', '.join(_GOC_VI.get(g, g) for g in goc.corners)} · {_CACH_CHE_VI.get(goc.mode, goc.mode)}")
    if req.crop:
        them("crop", "Cắt khung hình", f"giữ lại {round(req.crop.w * 100)}% × {round(req.crop.h * 100)}% khung hình")
    if req.format != "original":
        them("format", "Đổi khung hình", f"{_KHUNG_VI.get(req.format, req.format)}, {_FIT_VI.get(req.fit, req.fit)}")
    if req.logo:
        them("logo", "Chèn logo", f"góc {_GOC_VI.get(req.logo.position, req.logo.position)}, cỡ {req.logo.size:g}% chiều rộng")
    if req.watermark:
        doi = req.watermark.move_every_min
        them("watermark", "Chèn chữ watermark", f"«{req.watermark.text[:40]}»" + (f", dời chỗ ngẫu nhiên mỗi {doi:g} phút" if doi else ""))
    return ops


def _doi_chieu_ket_qua_do(thao_tac: list, ket_do: dict) -> None:
    """Thao tác che chữ phụ thuộc kết quả dò (OCR): không thấy chữ nào, dò lỗi hoặc chưa cài OCR thì thao tác đó là `skip` kèm lý do (không che gì cả);
    thấy thì ghi số vùng che. `ket_do` = {"texts"|"corners": (số vùng che hoặc None, lý do bỏ qua)}."""
    for t in thao_tac:
        r = ket_do.get(t["key"])
        if r is None:
            continue
        so_vung, ly_do = r
        if so_vung:
            t["detail"] += f" · tìm thấy {so_vung} vùng che"
        else:
            t["status"], t["detail"] = "skip", ly_do or "Không thấy chữ nào để che"


def _phan_buoc_dung(req, done_tracks) -> str:
    """Phần trong ngoặc của tên bước Dựng video, theo đúng việc lần này làm: "lồng tiếng" (hay "tiếng gốc" khi không có bản lồng) và "in phụ đề" CHỈ khi
    quy trình bật in phụ đề lên hình (29/11/2026, người dùng: "quy trình tôi tắt cháy phụ đề rồi mà vẫn hiển thị là chưa đúng")."""
    phan = ["lồng tiếng" if done_tracks else "tiếng gốc"]
    if req.render and req.burn_subs:
        phan.append("in phụ đề")
    return " + ".join(phan)


def _moc_gio(giay: float) -> str:
    """Mốc thời gian kiểu đồng hồ cho chữ hiển thị: 1:05:12 hoặc 13:28."""
    g = max(0, int(round(float(giay))))
    return f"{g // 3600}:{g // 60 % 60:02d}:{g % 60:02d}" if g >= 3600 else f"{g // 60}:{g % 60:02d}"


def _thuong_dau(chu: str) -> str:
    """Viết thường CHỈ chữ đầu ("Tiếng Việt" thành "tiếng Việt", không thành "tiếng việt")."""
    return chu[:1].lower() + chu[1:]


def _mo_ta_luong_tieng(ten_luong: list, gop: bool) -> str:
    """Chữ mô tả các luồng tiếng của video dựng ra, theo đúng thứ tự `-map`: luồng đầu là mặc định. Gộp chỉnh sửa tự động chỉ giữ luồng đầu."""
    if not ten_luong:
        return "Không có luồng tiếng"
    if len(ten_luong) == 1:
        return ten_luong[0]
    if gop:
        return f"{ten_luong[0]} (bản chỉnh sửa chỉ giữ một luồng tiếng, bỏ {', '.join(_thuong_dau(t) for t in ten_luong[1:])})"
    return f"{ten_luong[0]} là luồng chính, {', '.join(_thuong_dau(t) for t in ten_luong[1:])} là luồng phụ"


def _thao_tac_dung(req, done_tracks, src_lang) -> list:
    """Các việc của bước Dựng video theo THỨ TỰ CHẠY THẬT của `dung_va_chay`: [{key, name, detail, status}] (cùng dạng `_thao_tac_chinh_sua`, ghi bằng
    `_ghi_thao_tac(..., tien_to="dung")`). In phụ đề lên hình ĐANG TẮT vẫn được liệt kê (`skip` kèm lý do) để thấy rõ video không có phụ đề in lên hình
    (29/11/2026, người dùng: "cần liệt kê rõ ra"); các việc khác chỉ liệt kê khi có làm. Chi tiết luồng tiếng và cách mã hoá được `dung_va_chay` sửa lại
    (`_sua_thao_tac`) khi đã biết chắc (gộp chỉnh sửa tự động chỉ giữ một luồng tiếng; chép luồng hay mã hoá lại)."""
    ops: list = []

    def them(khoa: str, ten: str, chi_tiet: str, trang_thai: str = "pending") -> None:
        ops.append({"key": khoa, "name": ten, "detail": chi_tiet, "status": trang_thai})

    cover = req.cover_subs if req.render else None
    if cover:
        cho = f"theo vị trí phụ đề đã dò ({len(cover.windows)} đoạn)" if cover.windows else f"dải cố định cao {round(cover.height * 100)}% khung hình"
        them("che", "Che phụ đề gốc", f"{_CACH_CHE_VI.get(cover.mode, cover.mode)}, {cho}")
    if req.render:
        burn_srt = done_tracks[0][0] if done_tracks else src_lang
        if not req.burn_subs:
            them("phu-de", "In phụ đề lên hình", "Đang tắt trong quy trình: video không có phụ đề in lên hình, phụ đề chỉ nằm trong file .srt", "skip")
        elif not burn_srt:
            them("phu-de", "In phụ đề lên hình", "Không biết ngôn ngữ phụ đề để in", "skip")
        else:
            ten = done_tracks[0][2] if done_tracks else DUB_LANGS.get(burn_srt, ("", "", "", burn_srt))[3]
            kieu = req.sub_style or SubStyle()
            them("phu-de", "In phụ đề lên hình", f"phụ đề {_thuong_dau(ten)}, chữ {kieu.font} cỡ {kieu.size:g}%, {_VI_TRI_PHU_DE_VI.get(kieu.position, kieu.position)} khung hình")
    tieng = [f"{t[2]} (lồng tiếng)" for t in done_tracks] + (["Tiếng gốc"] if (req.keep_original or not done_tracks) else [])
    them("tieng", "Ghép tiếng", _mo_ta_luong_tieng(tieng, False))
    if req.cut_end:
        them("cat-ket", "Cắt đoạn kết", f"bỏ thẻ kênh ở cuối video gốc, video dừng ở {_moc_gio(req.cut_end)}")
    them("ma-hoa", "Mã hoá video", "")
    return ops


def _sua_thao_tac(thao_tac, khoa: str, **gia_tri) -> None:
    """Sửa chi tiết / trạng thái của một việc trong danh sách `_thao_tac_dung` (chưa ghi vào tác vụ; lần `_ghi_thao_tac` kế tiếp ghi)."""
    for t in thao_tac or []:
        if t["key"] == khoa:
            t.update(gia_tri)


def _ghi_thao_tac(job: dict, thao_tac, giai_doan: str, ly_do: str = "", tien_to: str = "sua") -> None:
    """Ghi từng thao tác chỉnh sửa tự động thành MỘT bước con của công đoạn Chỉnh sửa (khoá `sua-<khoá>`) để trang Kết quả video liệt kê đã làm gì;
    `tien_to="dung"` cho các việc của bước Dựng video (`_thao_tac_dung`, khoá `dung-<khoá>`, thuộc công đoạn Dựng video).
    `giai_doan`: "cho" (sắp làm: bước cần làm là pending, bước không có việc là skip), "xong" (đã làm: pending thành done), "loi" (ffmpeg lỗi: pending thành error).
    KHÔNG ghi `started` và đặt `seconds` = None: các thao tác này chạy chung một lệnh ffmpeg (đã có bước dựng hoặc bước ffmpeg đo thời gian), nên không tính vào
    thời gian làm việc của công đoạn và giao diện không ghi "<1s" cho việc không đo riêng được. Chỉ là thông tin hiển thị, `_ghi_buoc` không bao giờ ném lỗi."""
    for t in thao_tac or []:
        khoa = f"{tien_to}-{t['key']}"
        if t["status"] == "skip":
            _ghi_buoc(job, khoa, t["name"], status="skip", detail=t["detail"], seconds=None)
        elif giai_doan == "cho":
            _ghi_buoc(job, khoa, t["name"], status="pending", detail=t["detail"], seconds=None)
        elif giai_doan == "xong":
            _ghi_buoc(job, khoa, t["name"], status="done", detail=t["detail"], seconds=None)
        else:
            _ghi_buoc(job, khoa, t["name"], status="error", detail=ly_do or t["detail"], seconds=None)


def _chuan_bi_chinh_sua(job: dict, job_dir: Path, cfg, video: Path, base: str, info: dict, total, quet_truoc: dict | None = None, gop: bool = False):
    """Phần CHUẨN BỊ của chỉnh sửa tự động: kiểm tra cắt đầu/cuối, logo, khung hình; dò chữ cần che (OCR); dựng `EditJob`. Trả về:
    một chuỗi (thông báo để hiện ở kết quả, như `_auto_edit` trả), None (không có chỉnh sửa nào để làm), hoặc dict {req, nguon, info, length}.
    `video`/`info`/`total` là video mà chỉnh sửa sẽ áp lên (bản đã dựng; khi `gop` thì chính video NGUỒN vì chưa có bản dựng). `gop=True`: chuẩn bị để gộp vào lệnh
    dựng, chỉ làm khi cấu hình nằm trong phạm vi gộp (không có vùng che theo vật thể; cắt đầu/cuối, cắt khung và đổi khung xuất đều gộp được), ngoài đó ném `_KhongGop`;
    dò chữ trên video gốc lỗi cũng ném `_KhongGop` (không còn bản dựng để dò lại) và bước dựng chạy như cũ."""
    start = float(cfg.trim_start or 0)
    end = (total - float(cfg.trim_end)) if cfg.trim_end and total else None
    if total and (start >= total or (end is not None and end <= start + 0.5)):
        return "Cắt bỏ đầu/cuối quá dài so với video, đã giữ bản gốc."
    length = (end - start) if end is not None else ((total - start) if start and total else None)
    logo = None
    if cfg.logo:
        ma_logo = getattr(cfg.logo, "file", None)
        uid = _saved_logo_upload(ma_logo)
        if uid is None:
            return ("Logo đã chọn cho quy trình này không còn trong thư viện logo nên chưa chèn được logo." if ma_logo
                    else "Chưa lưu logo mặc định ở tab Chỉnh sửa nên chưa chèn được logo.")
        logo = EditLogo(source=EditSource(kind="upload", ref=uid), position=cfg.logo.position, size=cfg.logo.size, opacity=cfg.logo.opacity)
    # Đổi khung hình (9:16 cho Reels/Shorts...): bỏ qua khi video đã đúng khung, khỏi mã hoá lại vô ích
    # (có cắt khung hình thì không bỏ qua: hình sau khi cắt không còn đúng cỡ khung đích)
    crop = getattr(cfg, "crop", None)
    fmt = cfg.format
    if fmt != "original" and not crop and (info.get("width"), info.get("height")) == khung_xuat(fmt, info.get("width"), info.get("height")):
        fmt = "original"
    # Watermark chữ dời chỗ ngẫu nhiên mỗi vài phút (14/11/2026): quy trình chưa lưu `move_every_min` (None) thì dùng mặc định 5 phút, 0 là đứng yên
    wm = cfg.watermark
    if wm is not None and wm.move_every_min is None:
        wm = wm.model_copy(update={"move_every_min": WM_DOI_CHO_MAC_DINH_PHUT})
    req = EditJob(start=start, end=end, logo=logo, watermark=wm, regions=list(cfg.regions), name=base,
                  format=fmt, fit=cfg.fit, crop=crop)
    cover_texts = list(getattr(cfg, "cover_texts", None) or [])
    cover_corners = getattr(cfg, "cover_corners", None)
    if not (start or end or logo or wm or cfg.regions or crop or cover_texts or cover_corners or fmt != "original"):
        return None
    if gop and vung_dong(req.regions):
        # Ngoài phạm vi gộp: vùng che theo vật thể / tái tạo (bước OpenCV riêng, ghi file trung gian TRƯỚC ffmpeg chính) vẫn đi đường hai lượt đã kiểm chứng.
        # Cắt đầu/cuối (B1b) và từ 14/11/2026 cả cắt khung hình lẫn đổi khung xuất (Reels 9:16...) đều gộp được: phụ đề mới đốt SAU CÙNG nên vẽ theo cỡ khung
        # đích (xem `dung_va_chay` trong `_run_dub_job`).
        raise _KhongGop("cấu hình chỉnh sửa nằm ngoài phạm vi gộp")
    thao_tac = _thao_tac_chinh_sua(cfg, req)           # liệt kê từng việc sẽ làm (trang Kết quả video hiện), trước khi `req` nhận thêm vùng che do dò chữ
    ket_do: dict = {}                                  # {"texts"|"corners": (số vùng che hoặc None, lý do bỏ qua)}: thao tác che chữ có làm thật hay không
    nguon = (str(video), "mp4", info)
    # Che chữ theo NỘI DUNG (chữ có thể nhảy vị trí): đọc chữ trên hình (OCR) tìm đúng chỗ và đúng lúc, rồi che trong CÙNG lượt ffmpeg chính (không mã hoá thêm lần nào).
    # Không có chữ nào để che thì không tốn gì; dò lỗi hoặc không thấy chữ chỉ là cảnh báo, các chỉnh sửa còn lại vẫn chạy.
    if cover_texts or cover_corners:
        canh_bao = job.setdefault("edit_warnings", [])
        ok, ly_do = tim_chu_can_che.san_sang()
        if not ok:
            canh_bao.append(ly_do)
            ket_do.update({khoa: (None, ly_do) for khoa in ("texts", "corners")})
        else:
            cac_buoc = []
            if cover_texts:
                cac_buoc.append(("texts", "chữ cần che", lambda tien_do, huy: tim_chu_can_che.dung_vung(str(video), start, length, total, cover_texts, tien_do, huy)))
            if cover_corners:
                cac_buoc.append(("corners", "chữ ở các góc", lambda tien_do, huy: tim_chu_can_che.dung_vung_goc(str(video), start, length, total, cover_corners, tien_do, huy)))
            # Kết quả dò sẵn trên video gốc (chạy lúc dịch/đọc) chỉ dùng được khi cùng đoạn cắt và thời lượng gần bằng (dưới 2 giây lệch); không thì dò lại trên video này.
            hieu_luc = _thoi_gian_hieu_luc(total, start, length)
            truoc = quet_truoc if (quet_truoc and hieu_luc and quet_truoc.get("hieu_luc") and abs(quet_truoc["start"] - start) < 0.01
                                   and abs(quet_truoc["hieu_luc"] - hieu_luc) <= 2.0) else None
            huy = lambda: bool(job.get("cancel"))
            moi = [b for b in cac_buoc if not (truoc and b[0] in truoc["futs"])]
            dang_do = {}
            if moi:                                              # các bước còn lại chạy SONG SONG với nhau (hai lần dò độc lập)
                ex = ThreadPoolExecutor(len(moi), thread_name_prefix="quet-chu")
                dang_do = {khoa: ex.submit(_chay_buoc_do, job, khoa, ten, ham, huy, False) for khoa, ten, ham in moi}
                ex.shutdown(wait=False)
            for khoa, ten, ham in cac_buoc:
                fut = (truoc["futs"][khoa] if (truoc and khoa in truoc["futs"]) else dang_do[khoa])
                while not cho_xong([fut], timeout=0.5).done:
                    _kiem_tra_huy(job)
                    b = next((x for x in (job.get("steps") or []) if x["key"] == f"scan-{khoa}"), None)
                    job["stage"] = f"Đang dò {ten} trên hình ({(b or {}).get('percent') or 0}%)..."
                try:
                    try:
                        vung_chu, ghi_chu = fut.result()
                    except RuntimeError:
                        if job.get("cancel") or fut in dang_do.values():       # huỷ, hoặc đã là lần dò trên video này rồi: không dò lại nữa
                            raise
                        if gop:                                            # chưa có bản dựng để dò lại: để bước dựng chạy như cũ (dựng rồi mới chỉnh sửa)
                            raise _KhongGop(f"dò {ten} trên video gốc bị lỗi")
                        canh_bao.append(f"Dò {ten} trên video gốc bị lỗi, dò lại trên video đã dựng.")
                        vung_chu, ghi_chu = _chay_buoc_do(job, khoa, ten, ham, huy, True)
                except RuntimeError as e:
                    if job.get("cancel"):
                        raise
                    canh_bao.append(f"Dò {ten} bị lỗi ({str(e)[:100]}), đã bỏ qua bước che này.")
                    ket_do[khoa] = (None, "Dò chữ bị lỗi, bỏ qua bước che này")
                else:
                    canh_bao.extend(ghi_chu)
                    req = req.model_copy(update={"regions": [*req.regions, *vung_chu]})
                    ket_do[khoa] = (len(vung_chu), None)
        job["stage"] = "Đang chỉnh sửa tự động (logo, che vùng, cắt, cắt khung hình)..."
        _kiem_tra_huy(job)
    _doi_chieu_ket_qua_do(thao_tac, ket_do)
    return {"req": req, "nguon": nguon, "info": info, "length": length, "thao_tac": thao_tac}


_TEN_KHUNG = {"youtube": "YouTube 16:9", "reels": "Reels 9:16", "square": "vuông 1:1"}


def _ly_do_khong_can_chinh(cfg, info: dict) -> str:
    """Một dòng nói vì sao chỉnh sửa tự động không có việc gì làm (`_chuan_bi_chinh_sua` trả None). Hay gặp nhất: quy trình chỉ đặt đổi khung hình mà video
    đã đúng khung đó (21/11/2026: quy trình «Reup nguyên bản phim AI» chỉ có khung Reels, video YouTube 1080×1920)."""
    w, h, fmt = info.get("width"), info.get("height"), getattr(cfg, "format", "original")
    if fmt != "original" and (w, h) == khung_xuat(fmt, w, h):
        return f"Video đã đúng khung {_TEN_KHUNG.get(fmt, fmt)} ({w}×{h}) và không có việc chỉnh sửa nào khác: giữ nguyên bản gốc."
    return "Không có việc chỉnh sửa nào áp dụng cho video này: giữ nguyên bản gốc."


def _auto_edit(job: dict, job_dir: Path, cfg, video: Path, base: str, files: dict, quet_truoc: dict | None = None) -> str | None:
    """Chỉnh sửa tự động bản video vừa dựng (cắt đầu/cuối, logo, watermark, che vùng cố định) bằng đúng bộ dựng lệnh của tab
    Chỉnh sửa. Lỗi ở bước này không làm hỏng tác vụ: giữ bản vừa dựng và trả thông báo lỗi để hiện ở kết quả."""
    thao_tac = None                                              # từng việc chỉnh sửa (cắt, che, logo...), ghi thành bước con để trang Kết quả video liệt kê
    try:
        _kiem_tra_huy(job)
        job["stage"] = "Đang chỉnh sửa tự động (logo, che vùng, cắt, cắt khung hình)..."
        info = _do_file(str(video))
        prep = _chuan_bi_chinh_sua(job, job_dir, cfg, video, base, info, info.get("duration") or 0, quet_truoc)
        if prep is None:                                         # không có việc gì cần làm: ghi rõ vì sao để trang Kết quả video không trống trơn
            _ghi_buoc(job, "edit", "Chỉnh sửa tự động", status="done", detail=_ly_do_khong_can_chinh(cfg, info))
            return None
        if not isinstance(prep, dict):
            return prep
        req, nguon, info, length = prep["req"], prep["nguon"], prep["info"], prep["length"]
        thao_tac = prep.get("thao_tac")
        _ghi_thao_tac(job, thao_tac, "cho")
        # Vùng che theo vật thể / tái tạo (kể cả vùng riêng của video ghép vào ở quy_trinh.effective_options) đi bước OpenCV riêng trước ffmpeg chính
        req, pre, buoc_truoc = chuan_bi_vung_dong(req, nguon, None, job_dir, length)
        if buoc_truoc is not None:
            job["stage"] = "Đang che vùng theo vật thể..."
            _ghi_buoc(job, "track", "Che vùng theo vật thể (OpenCV)", status="running")
            try:
                buoc_truoc(job, lambda p: _ghi_buoc(job, "track", percent=round(p)), lambda tt: job.__setitem__("proc", tt))
                _ghi_buoc(job, "track", status="done")
            except RuntimeError as e:
                if job.get("cancel"):
                    raise
                _ghi_buoc(job, "track", status="error", detail=str(e)[:160])
                _ghi_thao_tac(job, thao_tac, "loi", str(e)[:160])
                return f"Chỉnh sửa tự động lỗi: {str(e)[:160]}"           # lỗi thật của bước che: giữ bản vừa dựng, không làm hỏng cả tác vụ
            finally:
                job.pop("proc", None)
            _kiem_tra_huy(job)
        them = (pre,) if pre is not None else ()                      # đường không có vùng di động giữ nguyên cách gọi cũ
        cmd = _build_ffmpeg(job_dir, req, nguon, None, length, info.get("width"), info.get("height"), *them)
        _ghi_buoc(job, "edit", "Chỉnh sửa tự động (ffmpeg: logo, che vùng, cắt, khung hình)", status="running")
        proc = _chay_tien_trinh(job, cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", cwd=job_dir)
        err = proc.communicate()[1]
        job.pop("proc", None)
        _kiem_tra_huy(job)
        out = job_dir / "out.mp4"
        if proc.returncode != 0 or not out.exists():
            loi = tom_tat_loi_ffmpeg(err, 160)
            _ghi_buoc(job, "edit", status="error", detail=loi)
            _ghi_thao_tac(job, thao_tac, "loi", loi)
            return "Chỉnh sửa tự động lỗi: " + loi
        files["video-edited"] = (out, f"{base}.chinh_sua.mp4")
        _ghi_buoc(job, "edit", status="done")
        _ghi_thao_tac(job, thao_tac, "xong")
        return None
    except HTTPException as e:
        _ghi_thao_tac(job, thao_tac, "loi", str(e.detail)[:160])
        return f"Chỉnh sửa tự động lỗi: {e.detail}"
    except RuntimeError:
        raise                                                    # huỷ: để _run_dub_job xử lý như mọi bước khác
    except Exception as e:
        _ghi_thao_tac(job, thao_tac, "loi", str(e)[:160])
        return f"Chỉnh sửa tự động lỗi: {str(e)[:160]}"


# ---------------------------------------------------------------- dấu quy trình của mục Kho
def _library_item_of(req: DubJob) -> str | None:
    """Mã mục Kho là nguồn của tác vụ (None khi nguồn là link hoặc file tải lên): chỉ mục Kho mới có dấu."""
    for s in (req.video, req.audio):
        if s is not None and s.kind == "library":
            return s.ref
    return None


def _title_vi(job: dict | None) -> str | None:
    """Tên tiếng Việt do bước dịch tên tạo ra (ở `meta.titleVi` của tác vụ), để danh sách Kho hiện thay tên gốc."""
    meta = (job or {}).get("meta")
    t = meta.get("titleVi") if isinstance(meta, dict) else None
    return t if isinstance(t, str) and t.strip() else None


def _sync_library_flow(item_id: str, jid: str, langs: list) -> None:
    """Ghi trạng thái của tác vụ vào dấu quy trình của mục Kho. Huỷ, hoặc tác vụ bị xoá khi đang chạy: coi như chưa xử lý."""
    job = _cac_tac_vu.get(jid)
    status, error = None, None
    if job is not None and job["status"] in ("done", "paused"):
        status = job["status"]
    elif job is not None and job["status"] == "error" and job.get("error") != "Đã huỷ":
        status, error = "error", job.get("error")
    kho.set_flow(item_id, status, job_id=jid, langs=langs, error=error, only_job=jid,
                 title_vi=_title_vi(job) if status in ("done", "paused") else None, cat=bi_cat_khi_khoi_dong(job))


RENDER_VERSION = 1          # tăng khi đổi cách dựng video/chỉnh sửa để bản đã lưu theo cách cũ tự không khớp


def _hash_tep(path) -> str | None:
    """Băm nội dung một file (vài MB: bản tiếng m4a) để biết bản tiếng có đổi không, kể cả khi file được chép lại mới."""
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except OSError:
        return None


def _lien_ket_tep(nguon: Path, dich: Path) -> None:
    """Đưa file đã lưu vào thư mục tác vụ: nối cứng khi cùng ổ đĩa (không tốn dung lượng, không ai sửa tại chỗ), không được thì chép."""
    dich.unlink(missing_ok=True)
    try:
        os.link(nguon, dich)
    except OSError:
        shutil.copyfile(nguon, dich)


def _render_key(req: DubJob, v, a, src_lang, done_tracks: list, job_dir: Path) -> str:
    """Khoá của video dựng ở bước Dựng video: băm của mọi đầu vào làm đổi hình ảnh hay âm thanh của nó (video nguồn, nội dung từng bản
    tiếng, thứ tự luồng, phụ đề in lên hình và kiểu chữ, vùng che phụ đề gốc, điểm cắt). Đổi tuỳ chọn của bước SAU (chỉnh sửa tự động)
    thì khoá này không đổi nên không phải dựng lại."""
    burn_srt = done_tracks[0][0] if done_tracks else src_lang
    burn = bool(req.render and req.burn_subs and burn_srt)
    srt = None
    if burn:
        try:
            srt = hashlib.sha1((job_dir / f"{burn_srt}.srt").read_bytes()).hexdigest()[:16]
        except OSError:
            srt = None
    parts = [RENDER_VERSION, _nhan_dang_tep(v[0]), _nhan_dang_tep(a[0]) if a else None,
             [[t[0], _hash_tep(t[3])] for t in done_tracks], bool(req.keep_original), req.default_lang, src_lang,
             bool(req.render), bool(req.mux_video), burn, srt, (req.sub_style or SubStyle()).model_dump() if burn else None,
             req.cover_subs.model_dump() if req.render and req.cover_subs else None, req.cut_end, dot_phu_de.available()]
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _edit_key(render_key: str, cfg) -> str:
    """Khoá của bản chỉnh sửa tự động: video đã dựng + mọi tuỳ chọn chỉnh sửa + logo mặc định đang lưu."""
    logo = _nhan_dang_tep(_saved_logo_path()) if cfg.logo else None
    parts = [RENDER_VERSION, render_key, cfg.model_dump(), logo]
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _chuan_hoa(x) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False, default=str)


def _cues_chuan(cues) -> list:
    """Lời gốc ở dạng `_run_dub_job` lưu vào `resume.cues`: sắp theo mốc, độ dài tối thiểu 0,2 giây, chữ cắt 300 ký tự."""
    return sorted(([float(c[0]), max(float(c[1]), 0.2), str(c[2])[:300]] for c in cues), key=lambda c: c[0])


def reusable_job(item_id: str, req: DubJob) -> str | None:
    """Mã tác vụ lồng tiếng ĐÃ XONG của mục Kho `item_id` nếu nó đã làm ra đúng thứ `req` yêu cầu (cùng mọi tuỳ chọn và cùng lời gốc),
    và các file kết quả còn đủ trên đĩa; không thì None. Dùng khi chạy lại một video đã xử lý thành công: lấy thành phẩm cũ ra dùng,
    không dựng yêu cầu mới (không ghép tiếng, không dựng video, không chỉnh sửa lại). Đặt lại dấu của mục, "Chạy lại từ bước này" hoặc
    đổi bất kỳ tuỳ chọn/lời gốc nào thì không khớp nên tác vụ chạy như thường."""
    item = kho.get_item(item_id)
    flow = (item or {}).get("flow") or {}
    job = _cac_tac_vu.get(flow.get("job_id")) if flow.get("status") == "done" else None
    if not job or job.get("kind") != "dub" or job.get("status") != "done":
        return None
    files = job.get("files") or {}
    prev = job.get("resume") or {}
    if not files or "req" not in prev or not prev.get("cues") or not req.cues:
        return None
    try:
        if not all(Path(f[0]).is_file() for f in files.values()):
            return None
        truoc = dict(prev["req"])
        truoc.setdefault("emotion", False)         # tác vụ lưu từ trước khi có trường này là không biểu cảm: không vì thế mà không dùng lại được
        if _chuan_hoa(truoc) != _chuan_hoa(req.model_dump(exclude={"video", "audio", "cues", "meta"})):
            return None
        if _chuan_hoa(_cues_chuan(prev["cues"])) != _chuan_hoa(_cues_chuan(req.cues)):
            return None
    except (TypeError, ValueError, IndexError, OSError):
        return None
    return job["id"]


def chay_tiep_tac_vu(jid: str, video, audio, by: str | None = None) -> str:
    """Chạy tiếp một tác vụ lồng tiếng đã dừng (tạm dừng, lỗi, bị server khởi động lại cắt ngang): bỏ qua nhận dạng giọng nói và các ngôn ngữ đã xong.
    Dùng chung cho nút "Chạy tiếp" (`POST /api/dub/jobs/{mã}/resume`) và quy trình theo lịch (`chay_tiep_neu_bi_cat`). Lỗi là HTTPException."""
    _yeu_cau_bien_tap()
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    tac_vu = _cac_tac_vu.get(jid)
    if not tac_vu or tac_vu.get("kind") != "dub":
        raise HTTPException(404, "Không tìm thấy tác vụ")
    if not _co_the_tiep_tuc(tac_vu):
        raise HTTPException(400, "Tác vụ này không chạy tiếp được (chưa có lời gốc hoặc đã xong)")
    v, a = _giai_nguon(video), _giai_nguon(audio)
    if not v and not a:
        raise HTTPException(400, "Chưa chọn nguồn")
    luu = tac_vu["resume"]
    req = DubJob(**{**luu["req"], "cues": luu["cues"], "src_lang": luu.get("src_lang"), "video": video, "audio": audio, "meta": tac_vu.get("meta")})
    music = _giai_nguon(req.music)
    tac_vu.update(status="queued", error=None, cancel=False, pause=False, purge=False, stage="Đang chờ đến lượt...")
    tac_vu.pop("proc", None)
    _luu_tac_vu(tac_vu)
    start_dub_thread(jid, req, v, a, True, music, by)
    return jid


def chay_tiep_neu_bi_cat(jid: str | None, req: DubJob, by: str | None = None, ca_tam_dung: bool = False) -> str | None:
    """Quy trình theo lịch tới lượt một video có tác vụ bị server khởi động lại cắt ngang (người dùng chốt 27/11/2026: "quy trình tự làm tiếp"):
    nếu yêu cầu mới GIỐNG HỆT yêu cầu cũ (mọi tuỳ chọn và lời gốc) thì chạy tiếp tác vụ cũ, giữ phần đã làm; trả mã tác vụ. Khác (đã đổi tuỳ chọn,
    lời gốc) hoặc không chạy tiếp được thì None để người gọi tạo tác vụ mới như thường. `ca_tam_dung`: nhận cả tác vụ do người dùng tạm dừng (nút "Tạm dừng"
    của quy trình rồi "Chạy tiếp", 27/11/2026); mặc định chỉ tác vụ bị server khởi động lại cắt ngang (video người dùng tạm dừng thì quy trình không tự lấy)."""
    job = _cac_tac_vu.get(jid) if jid else None
    if not (bi_cat_khi_khoi_dong(job) or (ca_tam_dung and job and job.get("status") == "paused")) or not _co_the_tiep_tuc(job):
        return None
    luu = job.get("resume") or {}
    try:
        truoc = dict(luu.get("req") or {})
        truoc.setdefault("emotion", False)
        moi = req.model_dump(exclude={"video", "audio", "cues", "meta"})
        moi["emotion"] = True                      # create_dub_job luôn bật giọng biểu cảm: so như tác vụ sẽ được tạo
        # Đoạn che do tác vụ tự dò (`_DoViTriPhuDe`): tác vụ bị cắt trước khi dò xong thì chưa có đoạn che, lần này lại lấy được bản đã lưu. Không phải đổi tuỳ chọn
        che = [d.get("cover_subs") for d in (truoc, moi)]
        if all(isinstance(c, dict) and c.get("auto") for c in che) and any(c.get("windows") is None for c in che):
            truoc["cover_subs"], moi["cover_subs"] = ({**c, "windows": None} for c in che)
        if _chuan_hoa(truoc) != _chuan_hoa(moi) or not req.cues or _chuan_hoa(_cues_chuan(luu.get("cues") or [])) != _chuan_hoa(_cues_chuan(req.cues)):
            return None
    except (TypeError, ValueError, IndexError):
        return None
    return chay_tiep_tac_vu(jid, req.video, req.audio, by)


def create_dub_job(req: DubJob, by: str | None = None) -> str:
    """Kiểm tra yêu cầu, tạo tác vụ lồng tiếng và chạy ở luồng nền; trả mã tác vụ, lỗi là HTTPException.
    Dùng chung cho POST /api/dub/jobs và quy trình theo lịch (by = tên quy trình, ghi vào dấu của mục Kho)."""
    _yeu_cau_bien_tap()
    req.emotion = True                       # giọng có biểu cảm luôn bật (13/11/2026): yêu cầu gửi false cũng bị bỏ qua, xem `DubJob.emotion`
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    if not req.langs or len(req.langs) > DUB_MAX_LANGS:
        raise HTTPException(400, f"Chọn từ 1 đến {DUB_MAX_LANGS} ngôn ngữ")
    if any(l not in DUB_LANGS for l in req.langs):
        raise HTTPException(400, "Ngôn ngữ không được hỗ trợ")
    if any(k not in DUB_LANGS for k in (req.voices or {})):
        raise HTTPException(400, "Ngôn ngữ của giọng đọc không được hỗ trợ")
    v = _giai_nguon(req.video)
    a = _giai_nguon(req.audio)
    if not v and not a:
        raise HTTPException(400, "Chưa chọn nguồn")
    music = _giai_nguon(req.music)           # nhạc nền (file tải lên); mã hết hạn thì báo lỗi rõ ràng
    if not req.cues and not (_stt_api_configured() or (WHISPER_BIN and _whisper_model_path().exists())):
        raise HTTPException(400, "Video chưa có lời gốc và máy chưa có bộ nhận dạng giọng nói (xem docs/tinh-nang.md, mục Lồng tiếng).")
    if req.meta is not None and len(json.dumps(req.meta, ensure_ascii=False)) > 30000:
        raise HTTPException(400, "Dữ liệu đính kèm quá lớn")
    job = _tac_vu_moi("dub", req.name)
    job["meta"] = req.meta
    job["resume"] = {"req": req.model_dump(exclude={"video", "audio", "cues", "meta"})}      # để chạy tiếp được sau khi tạm dừng
    _luu_tac_vu(job)
    start_dub_thread(job["id"], req, v, a, False, music, by)
    return job["id"]


def start_dub_thread(jid: str, req: DubJob, v, a, resumed: bool = False, music=None, by: str | None = None) -> None:
    """Chạy tác vụ lồng tiếng ở luồng nền; nguồn là mục Kho thì đánh dấu 'đang chạy' ngay và ghi kết quả khi xong."""
    item_id = _library_item_of(req)
    langs = list(req.langs)
    if item_id:
        try:
            kho.set_flow(item_id, "running", job_id=jid, langs=langs, by=by)
        except Exception:
            pass                                       # dấu chỉ là gợi ý cho giao diện, không được làm hỏng tác vụ

    def run() -> None:
        try:
            _run_dub_job(jid, req, v, a, resumed, music)
        finally:
            if item_id:
                try:
                    _sync_library_flow(item_id, jid, langs)
                except Exception:
                    pass

    threading.Thread(target=run, daemon=True, name=f"clipnest-dub-{jid}").start()


def reconcile_library_flow() -> None:
    """Lúc server khởi động: mục còn dấu 'đang chạy' mà tác vụ không còn chạy (server tắt giữa chừng) thì đồng bộ theo tác vụ đã nạp."""
    try:
        for item in kho.list_items():
            f = item.get("flow") or {}
            if f.get("status") != "running":
                continue
            if not f.get("job_id"):                  # quy trình theo lịch đang chuẩn bị (chưa tạo tác vụ) thì server đã tắt
                kho.set_flow(item["id"], None)
                continue
            job = _cac_tac_vu.get(f["job_id"])
            if job is None or job["status"] not in ("queued", "running"):
                _sync_library_flow(item["id"], f["job_id"], f.get("langs") or [])
        # Dấu "tạm dừng" ghi TRƯỚC khi có cờ `cat` (27/11/2026) của tác vụ bị server khởi động lại cắt ngang: gắn cờ để quy trình theo lịch tự làm tiếp
        for item in kho.list_items():
            f = item.get("flow") or {}
            if f.get("status") == "paused" and f.get("job_id") and not f.get("cat") and bi_cat_khi_khoi_dong(_cac_tac_vu.get(f["job_id"])):
                _sync_library_flow(item["id"], f["job_id"], f.get("langs") or [])
        # Mục đã xử lý từ trước khi có `title_vi`: lấy tên từ tác vụ còn lưu (tác vụ hết hạn thì không bù được)
        rows = []
        for i in kho.list_items():
            f = i.get("flow") or {}
            if f.get("status") in ("done", "paused") and f.get("job_id") and not f.get("title_vi"):
                rows.append((i["id"], f["job_id"], _title_vi(_cac_tac_vu.get(f["job_id"]))))
        kho.set_flow_titles([r for r in rows if r[2]])
    except Exception:
        pass
