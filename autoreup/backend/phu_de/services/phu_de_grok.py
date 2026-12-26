"""Lời gốc VÀ cảm xúc từng câu bằng cách gửi ÂM THANH của video cho Grok nghe (ai/services/grok_web.py `nghe_am_thanh`), nguồn đứng đầu trong các nguồn dùng AI (công tắc
`grok_nghe` ở nguon_loi_goc.py, mặc định bật; người dùng 13/11/2026: "Grok nghe được âm thanh"). Trả [bắt đầu, độ dài, chữ gốc] như các nguồn khác; cảm xúc từng câu lưu CẠNH lời gốc
(`kho.save_nhan_cues`) để bước "Gắn nhãn cảm xúc" của lồng tiếng dùng thẳng nhãn nghe được từ giọng nói thay vì nhờ DeepSeek đoán từ chữ.

Video dài được cắt thành các đoạn `DOAN_GIAY` giây gửi lần lượt (các đoạn dùng chung cuộc trò chuyện cũ để tránh spam tài khoản); mốc giờ Grok báo là mốc TRONG đoạn nên cộng thêm điểm bắt đầu của
đoạn. LÀM ĐẾN ĐÂU LƯU ĐẾN ĐÓ: mỗi đoạn nghe xong là lưu ngay (`kho.save_checkpoint`), bị cắt ngang rồi chạy lại thì chỉ nghe tiếp các đoạn còn thiếu."""

import hashlib
import math
import os
import re
import shutil
import subprocess

from backend.ai.services import grok_web, meta_web
from backend.giong_noi.services import cam_xuc
from backend.kho_video.services import kho as lib
from backend.phu_de.services import do_phu_loi, moc_giong_noi
from backend.shared.tac_vu.co_so_tac_vu import _kiem_tra_huy, _do_file
from backend.shared.constants.cau_hinh import THU_MUC_BIEN_TAP, FFMPEG
from backend.database.luu_tru import tao_ma_moi


def _so_nguyen_env(ten: str, mac_dinh: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(os.environ.get(ten, "") or mac_dinh)))
    except ValueError:
        return mac_dinh


DUNG_LUONG_TOI_DA_MB = 150                                   # grok.com cho đính tối đa chừng này MB mỗi lần (người dùng 13/11/2026: "chỉ cần cắt khi file nặng hơn 150 MB")
BYTE_MOI_GIAY = 4000                                         # mp3 mono 16 kHz 32 kbps (`_tach_am_thanh`) = 4000 byte mỗi giây
HE_SO_AN_TOAN = 0.9                                          # chừa 10% dưới giới hạn dung lượng (đầu mp3, sai số bitrate)
DOAN_GIAY = _so_nguyen_env("GROK_NGHE_DOAN", int(DUNG_LUONG_TOI_DA_MB * 1_000_000 * HE_SO_AN_TOAN / BYTE_MOI_GIAY), 60, 86400)   # độ dài tối đa mỗi đoạn gửi một lần (giây); mặc định 33750 giây (~9 giờ 22), tức mọi video <= TOI_DA_GIAY gửi TRỌN MỘT LẦN, chỉ cắt khi file vượt dung lượng; chia đều nên đoạn cuối không bị ngắn cụt
TOI_DA_GIAY = 6 * 3600                                       # cùng mức với DUB_MAX_CUES (≈ 6 giờ, nâng từ 3 giờ 15/12/2026): dài hơn thì khuyên chia video
TACH_DOI_TOI_THIEU = 180.0                                   # câu trả lời bị cụt (thiếu dòng DONE) thì chia đôi đoạn nghe lại, nhưng chỉ khi đoạn dài hơn chừng này giây
TACH_DOI_TOI_DA = 4                                          # chia đôi tối đa chừng này lần liên tiếp (đoạn 3 giờ chia xuống còn ~11 phút)
PHIEN_BAN_LOI_NHAC = "5"                                   # đổi lời nhờ thì tăng số này để đoạn đã nghe theo lời nhờ cũ không bị dùng lại
TEN_DIEM_DUNG = "grok_nghe"                                  # tên điểm dừng ở Kho (`kho.get/save_checkpoint`)
LE_MOC_GIO = 5.0                                             # mốc giờ Grok báo vượt quá độ dài đoạn chừng này giây thì bỏ dòng đó (nhầm đơn vị)
TRUNG_GIAY = 3.0                                             # hai dòng cùng chữ cách nhau dưới chừng này giây (chỗ nối hai đoạn) thì chỉ giữ một
CUE_DAU_QUA_MUON = 10.0                                      # câu đầu tiên xuất hiện muộn hơn chừng này giây: nhờ Grok xem lại (thử lại trong cùng cuộc, không upload file lại)
THU_LAI_TOI_DA = 3                                           # số lần thử lại tối đa khi câu đầu quá muộn
BU_LE = 3.0                                                  # nghe bù phần thiếu: lùi đầu và nới cuối chừng này giây quanh khoảng thiếu
BU_NGAN_TOI_THIEU = 10.0                                     # đoạn nghe bù ngắn hơn chừng này giây thì kéo dài ra cho đủ
BU_TOI_DA_KHOANG = 3                                         # mỗi lần bù nghe lại tối đa chừng này khoảng thiếu (mỗi khoảng một lần hỏi AI)

_DONG_RE = re.compile(r"^[\s>*\-`|\[]*(\d+(?::\d{1,2}){0,2}(?:[.,]\d+)?)\s*s?[\]*`]*\s*\|\s*([A-Za-z_ \-]+?)\s*\|\s*(.+?)\s*$")


def prompt_for(lang: str | None = None) -> str:
    """Lời nhờ Grok nghe: trích xuất nguyên văn lời nói trong âm thanh (không ép một ngôn ngữ duy nhất, giữ nguyên tên riêng, địa danh, tiếng Anh chèn vào; đoạn chỉ có nhạc thì ghi (âm nhạc)).
    Mỗi câu một dòng `giây | cảm xúc | câu gốc` rồi dòng `DONE`. Cảm xúc là một trong tám mã của `cam_xuc.NHAN`."""
    ma = "\n".join(f"- {k}: {v[1]}" for k, v in cam_xuc.NHAN.items())
    return (
        "Listen to the attached audio and transcribe verbatim everything that is spoken, exactly as heard in the original audio.\n"
        "DO NOT force translation and DO NOT restrict to any single language: keep proper nouns, English names, place names, foreign words, or code-switching exactly as spoken.\n"
        "Output ONLY lines in this exact format, one per spoken sentence, no other text:\n"
        "SSS.mmm | emotion | original sentence\n"
        "\n"
        "RULES FOR CONTENT & MUSIC:\n"
        "- If a segment contains only background music, intro/outro music, or instrumental music with no speech, output a line with original sentence as '(âm nhạc)' and emotion as 'binh_thuong'.\n"
        "- Transcribe accurately whatever is actually spoken (including mixed languages, slang, English terms, names, and places) without translating or altering them.\n"
        "\n"
        "TIMESTAMP RULES (the timing must be accurate to the millisecond):\n"
        "- SSS.mmm is the number of seconds since the very first sample of the audio file (0.000 = the start of the file, NOT the first word), written with EXACTLY 3 digits after the dot, e.g. 0.000, 4.380, 12.057, 75.920, 104.500. Never use minutes (write 75.920, not 1:15.9). Never use a comma.\n"
        "- The integer part before the dot MUST be the full count of elapsed seconds (e.g. at 4 seconds write 4.000, NEVER 0.04 or 0.040; at 104 seconds write 104.000, NEVER 1.04; at 240 seconds write 240.000, NEVER 2.40). NEVER divide seconds by 100.\n"
        "- NEVER round to a whole or half second. 7, 7.0, 7.5 and 13.000 are WRONG unless the sentence really starts on that exact millisecond. Real speech almost never starts on a round second, so most of your timestamps must have non-zero millisecond digits.\n"
        "- The time is the instant the first sound of the sentence begins (the onset of the voice or the start of the music segment), NOT the end of the previous sentence and NOT the middle of the pause before it. If there is a silence between two sentences, the later timestamp must be after that whole silence.\n"
        "- Start a new line at every pause, change of speaker or change of sentence; do not merge several sentences into one line, and timestamps must strictly increase.\n"
        "- Estimate each time as precisely as you can (to about 10 ms) by listening closely to where the sound begins; do not copy the same rounded pattern for every line.\n"
        "\n"
        "This conversation may contain earlier audio files and earlier answers: ignore them completely, only the audio file attached to THIS message counts.\n"
        "\n"
        "emotion is exactly one of the codes below, chosen by how the speaker SOUNDS (tone, pitch, pace, volume) as well as by the words (use binh_thuong for '(âm nhạc)'):\n"
        f"{ma}\n"
        "\n"
        "After the last line, output a line containing only DONE."
    )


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


def _chuan_hoa_thang_do_giay(dong: list, dai: float) -> list:
    """Nhận diện và sửa lỗi Grok ghi mốc thời gian dạng Phút.Giây bằng dấu chấm (ví dụ 0.04 = 4s, 1.06 = 1p06s = 66s, 4.17 = 4p17s = 257s)
    hoặc lỗi chia số giây cho 100. Nếu khoảng thời gian trải dài giữa câu đầu và câu cuối quá ngắn (< len(dong) * 0.25 giây, tốc độ nói
    không tưởng đối với người thật), tự động nhận diện định dạng đúng để quy đổi về số giây thực."""
    if len(dong) < 3 or dai < 10.0:
        return dong
    min_g = dong[0][0]
    max_g = dong[-1][0]
    khoang = max_g - min_g
    # Bất thường: mốc cuối cùng chỉ dưới 10% độ dài video (ví dụ 4.17s trong video 260s), hoặc mật độ quá dày (< 0.25 giây/câu)
    if max_g <= dai / 10.0 or khoang < len(dong) * 0.25:
        # 1. Thử dạng Phút.Giây (ví dụ 1.06 = 1 phút 6 giây = 66 giây; phần thập phân x 100 là giây <= 59)
        phan_giay = [round((g - int(g)) * 100) for g, _, _ in dong]
        hop_le_phut_giay = all(0 <= s <= 59 for s in phan_giay)
        chuyen_phut_giay = [(round(int(g) * 60.0 + (g - int(g)) * 100.0, 3), n, c) for g, n, c in dong]
        if hop_le_phut_giay and chuyen_phut_giay[-1][0] <= dai + LE_MOC_GIO and (chuyen_phut_giay[-1][0] - chuyen_phut_giay[0][0]) >= len(dong) * 0.5:
            return chuyen_phut_giay
        # 2. Thử dạng chia 100
        if (max_g * 100.0) <= dai + LE_MOC_GIO:
            return [(round(g * 100.0, 3), n, c) for g, n, c in dong]
    return dong


def ke_hoach(tong: float, doan_giay: int | None = None) -> list:
    """[(bắt đầu, độ dài)] các đoạn gửi lần lượt: chia ĐỀU để đoạn cuối không bị ngắn cụt (tối đa `doan_giay` giây mỗi đoạn, mặc định `DOAN_GIAY`)."""
    n = max(1, math.ceil(tong / (doan_giay or DOAN_GIAY)))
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


def _khoa_diem_dung(item: dict, lang: str | None, so_doan: int, doan_giay: int | None = None) -> str:
    return hashlib.sha1(f"{item.get('size')}|{lang or ''}|{doan_giay or DOAN_GIAY}|{so_doan}|{PHIEN_BAN_LOI_NHAC}".encode("utf-8")).hexdigest()[:16]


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


KHOANG_LANG_DAI = 20.0       # khoảng lặng giữa các câu khi thử file DÀI (`phut`): thưa ra để lấp đủ thời lượng bằng ít câu
PHUT_THU_TOI_DA = 180


def _tao_doan_thu(thu_muc, phut: int | None = None) -> tuple:
    """(đường dẫn mp3, [(giây bắt đầu thật, câu, cảm xúc mong đợi)]) của đoạn tiếng nói thử. Cần edge-tts (internet) và ffmpeg. `phut` (tuỳ chọn): lặp ba câu mẫu cho tới khi đủ chừng đó phút
    (file DÀI để thử giả định "gửi trọn một file"); các đoạn ghép bằng wav (độ dài chính xác từng mẫu) nên mốc thật không trôi dù ghép hàng trăm đoạn."""
    import asyncio
    try:
        import edge_tts
    except ImportError:
        raise RuntimeError("Chưa cài edge-tts nên không tạo được đoạn tiếng nói thử (pip install -r requirements-local.txt).") from None
    from pathlib import Path
    thu_muc = Path(thu_muc)
    khoang = KHOANG_LANG_DAI if phut else KHOANG_LANG_THU

    async def doc_het():
        for k, (chu, tham_so, _n) in enumerate(CAU_THU):
            await edge_tts.Communicate(chu, GIONG_THU, **tham_so).save(str(thu_muc / f"cau-{k}.mp3"))
    asyncio.run(doc_het())
    lang = thu_muc / "lang.wav"
    _chay_ffmpeg([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", f"{khoang}", "-c:a", "pcm_s16le", str(lang)], lang)
    cac_cau = []                                                      # (wav, độ dài, khoảng lặng đầu, chữ, nhãn)
    for k, (chu, _tham_so, nhan) in enumerate(CAU_THU):
        wav = thu_muc / f"cau-{k}.wav"
        _chay_ffmpeg([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(thu_muc / f"cau-{k}.mp3"), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)], wav)
        cac_cau.append((wav, float(_do_file(str(wav)).get("duration") or 0), _lang_dau(wav), chu, nhan))
    chu_ky = sum(d for _w, d, _l, _c, _n in cac_cau) + khoang * len(cac_cau)
    lap = max(1, round(min(max(1, phut), PHUT_THU_TOI_DA) * 60 / chu_ky)) if phut else 1
    danh_sach, moc, ds = [], 0.0, []
    for _ in range(lap):
        for wav, dai, dau, chu, nhan in cac_cau:
            ds.append((round(moc + dau, 3), chu, nhan))               # mốc thật = đầu câu + khoảng lặng đầu của chính câu (edge-tts chừa ~0,18 giây trước tiếng đầu tiên)
            moc += dai + khoang
            danh_sach += [wav, lang]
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


KHOP_TOI_DA_GIAY = 1.5       # một dòng Grok trả được coi là của câu thật nào đó khi cách mốc thật không quá chừng này giây


def _khop_cau(that: list, nghe: list) -> list:
    """Với mỗi câu thật, chỉ số dòng Grok trả gần nhất (trong `KHOP_TOI_DA_GIAY`, mỗi dòng dùng một lần), hoặc None. Khớp theo giờ chứ không theo số thứ tự để một câu sót không làm lệch cả danh sách."""
    dung, ra = set(), []
    for moc, _c, _n in that:
        tot = None
        for j, g in enumerate(nghe):
            if j not in dung and abs(g[0] - moc) <= KHOP_TOI_DA_GIAY and (tot is None or abs(g[0] - moc) < abs(nghe[tot][0] - moc)):
                tot = j
        if tot is not None:
            dung.add(tot)
        ra.append(tot)
    return ra


def kiem_tra(phut: int | None = None) -> dict:
    """Nút "Thử nghe": gửi cho Grok một đoạn tiếng nói TỰ TẠO (xem `CAU_THU`) và so lời Grok nghe được với lời thật. `phut` (tuỳ chọn): thử file DÀI chừng đó phút (lặp ba câu mẫu, cách nhau
    `KHOANG_LANG_DAI` giây) để biết Grok có nghe HẾT cả file gửi trọn một lần không. Trả {ok, giay, cau: [{that, chu_that, nhan_mong_doi, grok_giay, grok_nhan, grok_chu, lech_tho, giay_cuoi,
    lech}], so_dong, so_ghim, so_mong_doi, lech_trung_binh, lech_tho_trung_binh, lech_toi_da, dong_cuoi, tra_loi_tho}. `ok` = Grok trả đúng số câu. Lỗi là GrokWebError / RuntimeError."""
    import time
    work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
    work.mkdir(parents=True, exist_ok=True)
    try:
        tep, that = _tao_doan_thu(work, phut)
        t0 = time.time()
        text = grok_web.nghe_am_thanh(tep, prompt_for("vi"), do_dai=(that[-1][0] + 10.0) if that else None)
        giay = round(time.time() - t0, 1)
        db = moc_giong_noi.doc_muc_db(tep)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    nghe = _chuan_hoa_thang_do_giay(parse(text), (that[-1][0] + 10.0) if that else 0.0)
    ghim, so_ghim = moc_giong_noi.ghim_dong(nghe, db=db)               # cùng bước chỉnh mốc theo sóng âm với `run`
    khop = _khop_cau(that, nghe)
    cau = []
    for (moc, chu, nhan), j in zip(that, khop):
        g = nghe[j] if j is not None else None
        gh = ghim[j] if j is not None else None
        cau.append({"that": moc, "chu_that": chu, "nhan_mong_doi": nhan, "grok_giay": g[0] if g else None, "grok_nhan": g[1] if g else None, "grok_chu": g[2] if g else None,
                    "lech_tho": round(abs(g[0] - moc), 3) if g else None, "giay_cuoi": gh[0] if gh else None,
                    "lech": round(abs(gh[0] - moc), 3) if gh else None})
    lech = [c["lech"] for c in cau if c["lech"] is not None]
    lech_tho = [c["lech_tho"] for c in cau if c["lech_tho"] is not None]
    return {"ok": len(nghe) == len(that), "giay": giay, "cau": cau, "so_dong": len(nghe), "so_mong_doi": len(that), "so_ghim": so_ghim,
            "lech_trung_binh": round(sum(lech) / len(lech), 3) if lech else None, "lech_tho_trung_binh": round(sum(lech_tho) / len(lech_tho), 3) if lech_tho else None,
            "lech_toi_da": round(max(lech), 3) if lech else None, "dong_cuoi": nghe[-1][0] if nghe else None, "cuoi_that": that[-1][0] if that else None,
            "tra_loi_tho": text[-1500:]}


# Nơi nghe âm thanh: Grok (chính) và Qwen (thay Grok khi Grok hết lượt, xem `phu_de_qwen`). Cùng lời nhờ, cùng cách đọc dòng `giây | cảm xúc | câu`, cùng cách cắt đoạn và lưu từng đoạn.
NGUON_GROK = {"engine": None, "ten": "Grok", "by": "grok", "diem_dung": TEN_DIEM_DUNG, "doan_giay": None}   # engine None = `grok_web` (tra lúc gọi để test chặn được)
LOI_CUA_NGUON = ("grok", "qwen")                                  # lời gốc do AI nghe (đã lưu): của nguồn nào cũng dùng lại được


def _bo_sung_phan_thieu(job: dict, ten: str, nguon: str, tong: float, dong: list, nghe_doan) -> list:
    """Lớp đánh giá (`do_phu_loi`, 14/11/2026): AI chép thiếu (câu trả lời bị cụt, bỏ qua cả đoạn) thì nghe lại ĐÚNG khoảng có tiếng nói mà chưa có lời, gộp vào, đánh giá lại, tối đa
    `LAN_TIEP_TOI_DA` lần. Grok/Qwen không có đường viết tiếp trong cùng cuộc chat như Meta AI nên mỗi lần là một lần nghe riêng đoạn thiếu (lùi `BU_LE` giây cho khỏi cắt giữa câu).
    Nghe bù lỗi (không phải huỷ) thì bỏ khoảng đó, kết quả đã có không mất. Vẫn thiếu quá dung sai thì báo lỗi: nguồn sau thử, và lồng tiếng không bị im ở phần thiếu."""
    db = moc_giong_noi.doc_muc_db(nguon, 0.0, tong)

    def nghe_bu(khoang, lan):
        moi: list = []
        for a, b in khoang[:BU_TOI_DA_KHOANG]:
            bd = max(0.0, a - BU_LE)
            kt = min(tong, b + BU_LE)
            if kt - bd < BU_NGAN_TOI_THIEU:
                kt = min(tong, bd + BU_NGAN_TOI_THIEU)
            try:
                moi += nghe_doan(round(bd, 3), round(kt - bd, 3), f"{ten} nghe bù {do_phu_loi.dinh_dang_gio(a)} đến {do_phu_loi.dinh_dang_gio(b)}")
            except RuntimeError:
                if job.get("cancel"):
                    raise
        return [tuple(x) for x in moi]
    dong, dg = do_phu_loi.bo_sung_den_du(dong, tong, db, nghe_bu, vi_tri_chu=2, theo_doi=lambda t: job.__setitem__("stage", t), kiem_tra_huy=lambda: _kiem_tra_huy(job))
    if not dg["du"]:
        raise RuntimeError(do_phu_loi.thong_bao_thieu(ten, dg))
    return dong


def run(job: dict, item: dict, lang: str | None, nguon_ai: dict | None = None) -> dict:
    """Nghe âm thanh của một mục Kho bằng Grok (hoặc nguồn khác trong `nguon_ai`, xem `NGUON_GROK`). Trả {"lang", "cues", "by", "nhan"} (by = "saved" khi dùng lại bản AI đã nghe và lưu).
    Lỗi là RuntimeError (GrokWebError cũng là RuntimeError). Lưu lời gốc (`by="grok"` / `"qwen"`) và nhãn cảm xúc ngay khi xong; chưa xong hết các đoạn thì mỗi đoạn đã nghe vẫn được lưu để lần sau nghe tiếp."""
    ng = {**NGUON_GROK, **(nguon_ai or {})}
    may, ten, by_ai = ng["engine"] or grok_web, ng["ten"], ng["by"]
    ma = item["id"]
    saved = lib.get_cues(ma)
    if saved and lib.cues_by(ma) in LOI_CUA_NGUON:                # AI đã nghe video này rồi (các bước sau hỏng giữa chừng): dùng lại
        job["stage"], job["percent"] = f"Dùng lời gốc {ten} đã nghe", 100.0
        return {"lang": saved[0], "cues": saved[1], "by": "saved", "nhan": lib.get_nhan_cues(ma, saved[1])}
    nguon = _nguon_am_thanh(item)
    tong = float(item.get("duration") or 0) or float(_do_file(nguon).get("duration") or 0)
    if tong <= 0:
        raise RuntimeError(f"Không biết độ dài video để gửi {ten} nghe.")
    if tong > TOI_DA_GIAY:
        raise RuntimeError(f"Video dài hơn {TOI_DA_GIAY // 3600} giờ, hãy chia thành các phần ngắn hơn trước khi nghe.")
    doan = ke_hoach(tong, ng["doan_giay"])
    khoa = _khoa_diem_dung(item, lang, len(doan), ng["doan_giay"])
    xong = dict(lib.get_checkpoint(ma, ng["diem_dung"], khoa) or {})   # {"0": [[giây, nhãn, chữ], ...]} các đoạn đã nghe xong
    work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
    work.mkdir(parents=True, exist_ok=True)
    lenh = prompt_for(lang)

    def nghe_doan(bd: float, dai: float, goc: str, tach: int = 0) -> list:
        """Nghe đoạn [bd, bd + dai) của nguồn; trả [[giây TUYỆT ĐỐI, nhãn, chữ], ...] đã ghim theo sóng âm. Grok trả lời bị cụt (có dòng nhưng thiếu `DONE`, tức nhiều khả năng hết độ dài
        câu trả lời giữa chừng) thì KHÔNG nhận phần thiếu: chia đôi đoạn rồi nghe lại từng nửa (tối đa `TACH_DOI_TOI_DA` lần liên tiếp, đoạn phải dài hơn `TACH_DOI_TOI_THIEU`)."""
        _kiem_tra_huy(job)
        job["stage"] = f"{goc}: đang tách âm thanh..."
        tep = _tach_am_thanh(nguon, bd, dai, work / f"nghe-{int(bd)}-{tach}.mp3")
        text = may.nghe_am_thanh(tep, lenh, kiem_tra_huy=lambda: _kiem_tra_huy(job),
                                      theo_doi=lambda t, _g=goc: job.__setitem__("stage", f"{_g}: {t}"), do_dai=dai,
                                      kiem_tra_cau_dau=CUE_DAU_QUA_MUON)
        if not may.NGHE_DONE_RE.search(text) and parse(text) and dai > TACH_DOI_TOI_THIEU and tach < TACH_DOI_TOI_DA:
            nua = round(dai / 2, 3)
            job["stage"] = f"{goc}: {ten} trả lời bị cụt giữa chừng, chia đôi đoạn rồi nghe lại..."
            return nghe_doan(bd, nua, goc, tach + 1) + nghe_doan(round(bd + nua, 3), round(dai - nua, 3), goc, tach + 1)
        dong = [(g, n, c) for g, n, c in parse(text) if 0 <= g <= dai + LE_MOC_GIO]
        dong = _chuan_hoa_thang_do_giay(dong, dai)
        if not dong and parse(text):
            raise RuntimeError(f"{ten} báo mốc giờ vượt quá độ dài đoạn âm thanh (có thể nhầm đơn vị), thử lại hoặc dùng nguồn khác.")
        job["stage"] = f"{goc}: đang chỉnh mốc giờ theo sóng âm..."
        dong, _so_ghim = moc_giong_noi.ghim_dong(dong, db=moc_giong_noi.doc_muc_db(nguon, bd, dai))   # mốc Grok chỉ là ước lượng thô: kéo về điểm tiếng nói bắt đầu thật (chính xác tới ~10 ms)
        return [[round(bd + g, 3), n, c] for g, n, c in dong]       # đoạn im lặng (có DONE, không dòng nào) cũng là kết quả hợp lệ: rỗng

    try:
        for k, (bd, dai) in enumerate(doan):
            _kiem_tra_huy(job)
            goc = f"{ten} nghe âm thanh (đoạn {k + 1}/{len(doan)})" if len(doan) > 1 else f"{ten} nghe âm thanh"
            job["percent"] = round(3.0 + 92.0 * k / len(doan), 1)
            if str(k) in xong:
                job["stage"] = f"{goc}: dùng bản đã nghe trước đó"
                continue
            xong[str(k)] = nghe_doan(bd, dai, goc)
            lib.save_checkpoint(ma, ng["diem_dung"], khoa, xong)
        dong = _gop([xong[str(k)] for k in range(len(doan))])
        dong = _bo_sung_phan_thieu(job, ten, nguon, tong, dong, nghe_doan)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not dong:
        raise RuntimeError(f"{ten} nghe xong nhưng không thấy lời nào trong âm thanh (video không có người nói?).")
    cues = meta_web.to_cues([(g, c, "") for g, _n, c in dong], tong)  # độ dài = tới câu sau (tối đa 8 giây), cùng cách với Meta AI
    nhan = [n for _g, n, _c in dong]
    lib.save_cues(ma, lang, cues, by=by_ai)                         # lưu ngay: các bước sau hỏng thì lần sau khỏi nhờ AI nghe lại
    lib.save_nhan_cues(ma, cues, nhan)
    lib.clear_checkpoint(ma, ng["diem_dung"])
    job["stage"], job["percent"] = f"{ten} đã nghe xong", 100.0
    return {"lang": lang, "cues": cues, "by": by_ai, "nhan": nhan}
