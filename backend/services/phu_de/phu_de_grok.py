"""Lời gốc VÀ cảm xúc từng câu bằng cách gửi ÂM THANH của video cho Grok nghe (services/ai/grok_web.py `nghe_am_thanh`), nguồn đứng đầu trong các nguồn dùng AI (công tắc
`grok_nghe` ở nguon_loi_goc.py, mặc định bật; người dùng 13/11/2026: "Grok nghe được âm thanh"). Trả [bắt đầu, độ dài, chữ gốc] như các nguồn khác; cảm xúc từng câu lưu CẠNH lời gốc
(`kho.save_nhan_cues`) để bước "Gắn nhãn cảm xúc" của lồng tiếng dùng thẳng nhãn nghe được từ giọng nói thay vì nhờ DeepSeek đoán từ chữ.

Video dài được cắt thành các đoạn `DOAN_GIAY` giây gửi lần lượt (mỗi đoạn một cuộc trò chuyện mới vì Grok mở mới mỗi lần); mốc giờ Grok báo là mốc TRONG đoạn nên cộng thêm điểm bắt đầu của
đoạn. LÀM ĐẾN ĐÂU LƯU ĐẾN ĐÓ: mỗi đoạn nghe xong là lưu ngay (`kho.save_checkpoint`), bị cắt ngang rồi chạy lại thì chỉ nghe tiếp các đoạn còn thiếu."""

import hashlib
import math
import os
import re
import shutil
import subprocess

from backend.services.ai import grok_web, meta_web
from backend.services.giong_noi import cam_xuc
from backend.services.kho_video import kho as lib
from backend.services.phu_de import moc_giong_noi
from backend.services.he_thong.co_so_tac_vu import THU_MUC_BIEN_TAP, FFMPEG, _kiem_tra_huy, _do_file
from backend.services.he_thong.luu_tru import tao_ma_moi


def _so_nguyen_env(ten: str, mac_dinh: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(os.environ.get(ten, "") or mac_dinh)))
    except ValueError:
        return mac_dinh


DOAN_GIAY = _so_nguyen_env("GROK_NGHE_DOAN", 600, 60, 3600)   # độ dài mỗi đoạn gửi một lần (giây); chia đều nên đoạn cuối không bị ngắn cụt
TOI_DA_GIAY = 3 * 3600                                       # cùng mức với DUB_MAX_CUES (≈ 3 giờ): dài hơn thì khuyên chia video
PHIEN_BAN_LOI_NHAC = "2"                                    # đổi lời nhờ thì tăng số này để đoạn đã nghe theo lời nhờ cũ không bị dùng lại
TEN_DIEM_DUNG = "grok_nghe"                                  # tên điểm dừng ở Kho (`kho.get/save_checkpoint`)
LE_MOC_GIO = 5.0                                             # mốc giờ Grok báo vượt quá độ dài đoạn chừng này giây thì bỏ dòng đó (nhầm đơn vị)
TRUNG_GIAY = 3.0                                             # hai dòng cùng chữ cách nhau dưới chừng này giây (chỗ nối hai đoạn) thì chỉ giữ một

_DONG_RE = re.compile(r"^[\s>*\-`|\[]*(\d+(?::\d{1,2}){0,2}(?:[.,]\d+)?)\s*s?[\]*`]*\s*\|\s*([A-Za-z_ \-]+?)\s*\|\s*(.+?)\s*$")


def prompt_for(lang: str | None) -> str:
    """Lời nhờ Grok nghe: mỗi câu một dòng `giây | cảm xúc | câu gốc` rồi dòng `DONE`. Không dịch (bước dịch của quy trình lo). Cảm xúc là một trong tám mã của `cam_xuc.NHAN`."""
    where = {"zh": "simplified Chinese", "en": "English", "ja": "Japanese", "ko": "Korean", "vi": "Vietnamese"}.get((lang or "").split("-")[0], "the original language")
    ma = "\n".join(f"- {k}: {v[1]}" for k, v in cam_xuc.NHAN.items())
    return (f"Listen to the attached audio and transcribe everything that is spoken, in {where}. Output ONLY lines in this exact format, one per spoken sentence, no other text and no "
            "translation:\n"
            "SSS.mmm | emotion | original sentence\n"
            "TIMESTAMP RULES (the timing must be accurate to the millisecond):\n"
            "- SSS.mmm is the number of seconds since the very first sample of the audio file (0.000 = the start of the file, NOT the first word), written with EXACTLY 3 digits after the "
            "dot, e.g. 0.000, 4.380, 12.057, 75.920. Never use minutes (write 75.920, not 1:15.9). Never use a comma.\n"
            "- NEVER round to a whole or half second. 7, 7.0, 7.5 and 13.000 are WRONG unless the sentence really starts on that exact millisecond. Real speech almost never starts on a "
            "round second, so most of your timestamps must have non-zero millisecond digits.\n"
            "- The time is the instant the first sound of the sentence's first word begins (the onset of the voice), NOT the end of the previous sentence and NOT the middle of the "
            "pause before it. If there is a silence between two sentences, the later timestamp must be after that whole silence.\n"
            "- Start a new line at every pause, change of speaker or change of sentence; do not merge several sentences into one line, and timestamps must strictly increase.\n"
            "- Estimate each time as precisely as you can (to about 10 ms) by listening closely to where the sound begins; do not copy the same rounded pattern for every line.\n"
            "emotion is exactly one of the codes below, chosen by how the speaker SOUNDS (tone, pitch, pace, volume) as well as by the words:\n"
            f"{ma}\n"
            "Ignore music and sound effects. After the last line, output a line containing only DONE.")


def _giay(s: str) -> float:
    """'12.5', '12,5', '1:05', '01:02:03.5' -> số giây."""
    p = s.replace(",", ".").split(":")
    v = 0.0
    for x in p:
        v = v * 60 + float(x)
    return v


def _nhan(raw: str) -> str:
    k = re.sub(r"[\s\-]+", "_", (raw or "").strip().lower())
    return k if k in cam_xuc.NHAN else cam_xuc.MAC_DINH


def parse(text: str) -> list:
    """[(giây bắt đầu, mã cảm xúc, câu gốc)] từ câu trả lời của Grok, sắp theo giờ. Bỏ dòng không đúng định dạng (kể cả lời nhờ bị lặp lại trên trang); chịu được mốc `1:05`, dấu phẩy
    thập phân, bọc markdown (`**`, `-`, `|` đầu dòng); mã cảm xúc lạ thì coi là bình thường."""
    out = []
    for ln in (text or "").splitlines():
        m = _DONG_RE.match(ln)
        if not m:
            continue
        chu = m.group(3).strip().strip("|*` ").strip()
        if not chu:
            continue
        try:
            out.append((_giay(m.group(1)), _nhan(m.group(2)), chu))
        except ValueError:
            continue
    return sorted(out, key=lambda x: x[0])


def ke_hoach(tong: float) -> list:
    """[(bắt đầu, độ dài)] các đoạn gửi lần lượt: chia ĐỀU để đoạn cuối không bị ngắn cụt (tối đa `DOAN_GIAY` giây mỗi đoạn)."""
    n = max(1, math.ceil(tong / DOAN_GIAY))
    dai = tong / n
    return [(round(k * dai, 3), round(dai if k < n - 1 else tong - k * dai, 3)) for k in range(n)]


def _nguon_am_thanh(item: dict) -> str:
    """File dùng để nghe: file tiếng riêng nếu mục lưu tách hình/tiếng, không thì chính video."""
    path, _ = lib.source_path(item["id"])
    return lib.source_path(item["id"], "audio")[0] if item.get("audio_rel") else path


def _tach_am_thanh(nguon: str, bat_dau: float, do_dai: float, out) -> str:
    """Cắt một đoạn âm thanh thành mp3 mono 16 kHz 32 kbps (giọng nói chỉ cần chừng đó; 10 phút ≈ 2,4 MB) để gửi Grok."""
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{bat_dau:.3f}", "-t", f"{do_dai:.3f}", "-i", nguon,
            "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "32k", str(out)]
    try:
        r = subprocess.run(lenh, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Tách âm thanh để gửi Grok quá lâu, đã dừng.") from None
    if r.returncode != 0 or not os.path.isfile(out) or os.path.getsize(out) < 200:
        raise RuntimeError("Không tách được âm thanh để gửi Grok (video có thể không có tiếng): " + (r.stderr or "")[-150:])
    return str(out)


def _khoa_diem_dung(item: dict, lang: str | None, so_doan: int) -> str:
    return hashlib.sha1(f"{item.get('size')}|{lang or ''}|{DOAN_GIAY}|{so_doan}|{PHIEN_BAN_LOI_NHAC}".encode("utf-8")).hexdigest()[:16]


def _gop(cac_doan: list) -> list:
    """Gộp dòng của các đoạn (đã cộng mốc đoạn) thành một danh sách sắp theo giờ, bỏ dòng lặp ở chỗ nối hai đoạn."""
    dong = sorted((tuple(x) for d in cac_doan for x in d), key=lambda x: x[0])
    out: list = []
    for g, n, c in dong:
        if out and out[-1][2] == c and g - out[-1][0] < TRUNG_GIAY:
            continue
        out.append((g, n, c))
    return out


# ---------------------------------------------------------------- thử nghe (không dùng dữ liệu của người dùng)
# Ba câu tiếng Việt TỰ TẠO bằng edge-tts, mỗi câu một kiểu giọng (đều, gắt, trầm buồn), cách nhau `KHOANG_LANG_THU` giây im lặng, nên biết CHÍNH XÁC mốc bắt đầu từng câu để đo Grok báo lệch bao nhiêu
# và có nhận ra cảm xúc không. Mỗi lần thử mở một cuộc trò chuyện mới trên grok.com.
GIONG_THU = "vi-VN-HoaiMyNeural"
KHOANG_LANG_THU = 2.5
CAU_THU = (
    ("Xin chào các bạn, hôm nay trời đẹp lắm, chúng ta cùng đi chơi nhé.", {"rate": "+5%", "pitch": "+8Hz", "volume": "+0%"}, "vui"),
    ("Tôi không thể tin được, anh đã lừa tôi suốt bấy lâu nay!", {"rate": "+12%", "pitch": "+0Hz", "volume": "+25%"}, "gian"),
    ("Mọi chuyện đã kết thúc rồi, tôi buồn lắm, xin đừng hỏi gì thêm.", {"rate": "-18%", "pitch": "-10Hz", "volume": "-10%"}, "buon"),
)


def _tao_doan_thu(thu_muc) -> tuple:
    """(đường dẫn mp3, [(giây bắt đầu thật, câu, cảm xúc mong đợi)]) của đoạn tiếng nói thử. Cần edge-tts (internet) và ffmpeg."""
    import asyncio
    try:
        import edge_tts
    except ImportError:
        raise RuntimeError("Chưa cài edge-tts nên không tạo được đoạn tiếng nói thử (pip install -r requirements-local.txt).") from None
    from pathlib import Path
    thu_muc = Path(thu_muc)

    async def doc_het():
        for k, (chu, tham_so, _n) in enumerate(CAU_THU):
            await edge_tts.Communicate(chu, GIONG_THU, **tham_so).save(str(thu_muc / f"cau-{k}.mp3"))
    asyncio.run(doc_het())
    lang = thu_muc / "lang.mp3"
    _chay_ffmpeg([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{KHOANG_LANG_THU}", "-c:a", "libmp3lame", str(lang)], lang)
    danh_sach, moc, ds = [], 0.0, []
    for k, (chu, _tham_so, nhan) in enumerate(CAU_THU):
        tep = thu_muc / f"cau-{k}.mp3"
        ds.append((round(moc + _lang_dau(tep), 3), chu, nhan))        # mốc thật = đầu câu + khoảng lặng đầu của chính câu (edge-tts chừa ~0,08 giây trước tiếng đầu tiên)
        moc += float(_do_file(str(tep)).get("duration") or 0) + KHOANG_LANG_THU
        danh_sach += [tep, lang]
    (thu_muc / "ds.txt").write_text("".join(f"file '{p.as_posix()}'\n" for p in danh_sach), encoding="utf-8")
    out = thu_muc / "thu.mp3"
    _chay_ffmpeg([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", str(thu_muc / "ds.txt"),
                  "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "32k", str(out)], out)
    return str(out), ds


def _lang_dau(tep) -> float:
    """Khoảng lặng ở đầu file (giây), đo bằng `silencedetect` của ffmpeg, độc lập với bộ ghim mốc (`moc_giong_noi`) để bài thử không tự chấm bài của mình. Không đo được thì 0."""
    try:
        r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", str(tep), "-af", "silencedetect=noise=-38dB:d=0.02", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    except (subprocess.TimeoutExpired, OSError):
        return 0.0
    m = re.search(r"silence_start:\s*(-?[\d.]+)\s*\n?.*?silence_end:\s*([\d.]+)", r.stderr, re.S)
    return float(m.group(2)) if m and float(m.group(1)) <= 0.05 else 0.0


def _chay_ffmpeg(lenh: list, out) -> None:
    r = subprocess.run(lenh, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if r.returncode != 0 or not os.path.isfile(out):
        raise RuntimeError("ffmpeg không tạo được đoạn tiếng nói thử: " + (r.stderr or "")[-150:])


def kiem_tra() -> dict:
    """Nút "Thử nghe": gửi cho Grok một đoạn tiếng nói TỰ TẠO (xem `CAU_THU`) và so lời Grok nghe được với lời thật. Trả {ok, giay, cau: [{that, chu_that, nhan_mong_doi, grok_giay, grok_nhan,
    grok_chu, lech}], so_dong, lech_trung_binh, tra_loi_tho}. `ok` = Grok trả đúng số câu. Lỗi là GrokWebError / RuntimeError (cùng loại lỗi của `run`)."""
    import time
    work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
    work.mkdir(parents=True, exist_ok=True)
    try:
        tep, that = _tao_doan_thu(work)
        t0 = time.time()
        text = grok_web.nghe_am_thanh(tep, prompt_for("vi"))
        giay = round(time.time() - t0, 1)
        pcm = moc_giong_noi.doc_pcm(tep)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    nghe = parse(text)
    ghim, so_ghim = moc_giong_noi.ghim_dong(nghe, pcm)                 # cùng bước chỉnh mốc theo sóng âm với `run`
    cau = []
    for k, (moc, chu, nhan) in enumerate(that):
        g = nghe[k] if k < len(nghe) else None
        gh = ghim[k] if k < len(ghim) else None
        cau.append({"that": moc, "chu_that": chu, "nhan_mong_doi": nhan, "grok_giay": g[0] if g else None, "grok_nhan": g[1] if g else None, "grok_chu": g[2] if g else None,
                    "lech_tho": round(abs(g[0] - moc), 3) if g else None, "giay_cuoi": gh[0] if gh else None,
                    "lech": round(abs(gh[0] - moc), 3) if gh else None})
    lech = [c["lech"] for c in cau if c["lech"] is not None]
    lech_tho = [c["lech_tho"] for c in cau if c["lech_tho"] is not None]
    return {"ok": len(nghe) == len(that), "giay": giay, "cau": cau, "so_dong": len(nghe), "so_ghim": so_ghim,
            "lech_trung_binh": round(sum(lech) / len(lech), 3) if lech else None, "lech_tho_trung_binh": round(sum(lech_tho) / len(lech_tho), 3) if lech_tho else None,
            "tra_loi_tho": text[-1500:]}


def run(job: dict, item: dict, lang: str | None) -> dict:
    """Nghe âm thanh của một mục Kho bằng Grok. Trả {"lang", "cues", "by", "nhan"} (by = "saved" khi dùng lại bản Grok đã lưu). Lỗi là RuntimeError (GrokWebError cũng là RuntimeError).
    Lưu lời gốc (`by="grok"`) và nhãn cảm xúc ngay khi xong; chưa xong hết các đoạn thì mỗi đoạn đã nghe vẫn được lưu để lần sau nghe tiếp."""
    ma = item["id"]
    saved = lib.get_cues(ma)
    if saved and lib.cues_by(ma) == "grok":                       # Grok đã nghe video này rồi (các bước sau hỏng giữa chừng): dùng lại
        job["stage"], job["percent"] = "Dùng lời gốc Grok đã nghe", 100.0
        return {"lang": saved[0], "cues": saved[1], "by": "saved", "nhan": lib.get_nhan_cues(ma, saved[1])}
    nguon = _nguon_am_thanh(item)
    tong = float(item.get("duration") or 0) or float(_do_file(nguon).get("duration") or 0)
    if tong <= 0:
        raise RuntimeError("Không biết độ dài video để gửi Grok nghe.")
    if tong > TOI_DA_GIAY:
        raise RuntimeError(f"Video dài hơn {TOI_DA_GIAY // 3600} giờ, hãy chia thành các phần ngắn hơn trước khi nghe.")
    doan = ke_hoach(tong)
    khoa = _khoa_diem_dung(item, lang, len(doan))
    xong = dict(lib.get_checkpoint(ma, TEN_DIEM_DUNG, khoa) or {})   # {"0": [[giây, nhãn, chữ], ...]} các đoạn đã nghe xong
    work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
    work.mkdir(parents=True, exist_ok=True)
    lenh = prompt_for(lang)
    try:
        for k, (bd, dai) in enumerate(doan):
            _kiem_tra_huy(job)
            goc = f"Grok nghe âm thanh (đoạn {k + 1}/{len(doan)})" if len(doan) > 1 else "Grok nghe âm thanh"
            job["percent"] = round(3.0 + 92.0 * k / len(doan), 1)
            if str(k) in xong:
                job["stage"] = f"{goc}: dùng bản đã nghe trước đó"
                continue
            job["stage"] = f"{goc}: đang tách âm thanh..."
            tep = _tach_am_thanh(nguon, bd, dai, work / f"nghe-{k}.mp3")
            text = grok_web.nghe_am_thanh(tep, lenh, kiem_tra_huy=lambda: _kiem_tra_huy(job),
                                          theo_doi=lambda t, _g=goc: job.__setitem__("stage", f"{_g}: {t}"))
            dong = [(g, n, c) for g, n, c in parse(text) if 0 <= g <= dai + LE_MOC_GIO]
            if not dong and parse(text):
                raise RuntimeError("Grok báo mốc giờ vượt quá độ dài đoạn âm thanh (có thể nhầm đơn vị), thử lại hoặc dùng nguồn khác.")
            job["stage"] = f"{goc}: đang chỉnh mốc giờ theo sóng âm..."
            dong, _so_ghim = moc_giong_noi.ghim_dong(dong, moc_giong_noi.doc_pcm(nguon, bd, dai))   # mốc Grok chỉ là ước lượng thô: kéo về điểm tiếng nói bắt đầu thật (chính xác tới ~10 ms)
            xong[str(k)] = [[round(bd + g, 3), n, c] for g, n, c in dong]   # đoạn im lặng (có DONE, không dòng nào) cũng là kết quả hợp lệ: lưu rỗng
            lib.save_checkpoint(ma, TEN_DIEM_DUNG, khoa, xong)
        dong = _gop([xong[str(k)] for k in range(len(doan))])
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not dong:
        raise RuntimeError("Grok nghe xong nhưng không thấy lời nào trong âm thanh (video không có người nói?).")
    cues = meta_web.to_cues([(g, c, "") for g, _n, c in dong], tong)  # độ dài = tới câu sau (tối đa 8 giây), cùng cách với Meta AI
    nhan = [n for _g, n, _c in dong]
    lib.save_cues(ma, lang, cues, by="grok")                         # lưu ngay: các bước sau hỏng thì lần sau khỏi nhờ Grok nghe lại
    lib.save_nhan_cues(ma, cues, nhan)
    lib.clear_checkpoint(ma, TEN_DIEM_DUNG)
    job["stage"], job["percent"] = "Grok đã nghe xong", 100.0
    return {"lang": lang, "cues": cues, "by": "grok", "nhan": nhan}
