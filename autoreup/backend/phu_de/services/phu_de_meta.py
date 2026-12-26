"""Lời gốc bằng cách gửi một bản NHẸ (hình đen + giọng nói) cho Meta AI nghe (ai/services/meta_web.py): nguồn nghe ĐỨNG ĐẦU của `quy_trinh.gather_cues` (14/11/2026), lỗi hoặc không
phản hồi thì rơi xuống Grok rồi Qwen. Trả [bắt đầu, độ dài, chữ gốc] như các nguồn khác; luôn đi qua bước duyệt phụ đề ở tab Quy trình. CHỈ chép lời, không dịch (bước dịch của quy trình lo);
đã bỏ cách cũ "gửi nguyên video gốc nghe kèm dịch" và tác vụ riêng `meta-transcript`."""

import hashlib
import os
import re
import shutil
import subprocess

from backend.kho_video.services import kho as lib
from backend.ai.services import meta_web
from backend.shared.tac_vu.co_so_tac_vu import _kiem_tra_huy, _do_file
from backend.shared.constants.cau_hinh import THU_MUC_BIEN_TAP, FFMPEG
from backend.database.luu_tru import tao_ma_moi
from backend.phu_de.services import chinh_gio_ocr, do_phu_loi, moc_giong_noi

MAX_MB = 400            # trên mức này không gửi (chưa thử lớn hơn 28 MB; trang có thể từ chối sớm hơn)
# Không giới hạn thời lượng (14/11/2026, người dùng: "Meta AI vẫn nhận" video dài hơn 1 giờ; trước đó `MAX_SECONDS` = 3600 chặn và đẩy thẳng sang Grok). Video dài chỉ làm Meta AI
# trả lời lâu hơn: `meta_web.ask_video(do_dai=)` kéo dài hạn chờ theo thời lượng. Meta AI từ chối thật thì lỗi của nó rơi xuống Grok như mọi lỗi khác.
# Meta AI chỉ cần GIỌNG NÓI nên LUÔN gửi bản nhẹ (hình đen nhỏ + tiếng), kể cả video nhỏ (14/11/2026: bỏ nhánh gửi nguyên video gốc). Đã đo trên video Bilibili 1080x1920
# dài 21 phút (hình 706 MB + tiếng 31 MB): file ghép ~740 MB từng bị từ chối ("lớn hơn 400 MB") và cả quy trình lỗi.
# Bản nhẹ = hình đen nhỏ + tiếng AAC 32 kbps mono 16 kHz (người dùng 14/11/2026: tối ưu dung lượng, "chỉ cần gắn giọng vào nền đen"; thời gian là trên hết).
# Đã đo trên video 75 phút (tiếng gốc AAC 142 kbps stereo, 81 MB): bản 32 kbps ~18,6 MB, chuyển đổi chừng 15 đến 20 giây; mốc giờ lệch 0 ms. GỬI THẬT cho Meta AI (4 phút đầu,
# n = 1): 32 kbps giống lời Qwen đã lưu 95%, 16 kbps chỉ 90% (nghe sai từ hiếm và thành ngữ), nên chọn 32. Chép nguyên tiếng gốc nhanh hơn (1 giây) nhưng 81 MB: chỉ có lợi khi
# upload từ khoảng 42 Mbps trở lên, còn đường chậm thì mất hơn 40 giây. Muốn nhẹ hơn nữa thì hạ hằng số này, nhưng phải thử lại với Meta AI.
AAC_KBPS = 32
AAC_HZ = 16000
# Câu trả lời của Meta AI là MỘT đơn vị việc tốn ~7 phút (video 71 phút): lưu ngay làm điểm dừng của Kho (quy tắc "làm đến đâu lưu đến đó"), để server khởi động lại hay huỷ giữa
# lúc chờ đọc phụ đề / viết tiếp thì lần sau KHÔNG gửi lại video. Xoá khi bước Meta AI đã có kết luận (lưu lời gốc, gần đủ, hoặc thiếu nhiều: lần sau hỏi lại từ đầu vì Meta trả
# lời mỗi lần một khác).
DIEM_DUNG = "meta_nghe"


LE_MOC = 5.0                # giây được vượt cuối video khi kiểm một cách đọc mốc giờ
MOC_PHUT_GIAY_TOI_THIEU = 5  # cần ít nhất chừng này mốc >= 100 (đều có hai chữ số cuối < 60) mới tin là kiểu phút+giây dính liền
CAU_DAI = 26                # dòng có nhiều chữ Hán hơn chừng này là Meta GỘP nhiều câu: tách ở dấu câu
CAU_MUC = 20                # mỗi đoạn tách ra tối đa chừng này chữ Hán (gộp các vế ngắn cho tới mức này)
CHU_MOI_GIAY = 4.0          # tốc độ nói ước lượng (chữ Hán mỗi giây) để rải mốc các câu tách ra / các dòng trùng mốc
DAU_CAU_RE = re.compile(r"(?<=[，。！？；、,!?;…])")


def chuan_hoa_phut_giay(lines: list, tong: float | None, kieu: str | None = None) -> tuple:
    """(dòng đã đổi mốc ra giây, kiểu đã nhận ra hoặc None). 16/11/2026, video 71 phút: Meta AI ghi mốc kiểu PHÚT+GIÂY DÍNH LIỀN (`1328.0` = 13:28, `7111.0` = 71:11)
    thay vì số giây; app hiểu là giây nên chỉnh giờ theo phụ đề lệch tới 36:38 và báo thiếu 28%, dù mốc thật của câu trả lời đó còn khớp phụ đề trong ~2 giây. Nhận ra
    khi: có ít nhất `MOC_PHUT_GIAY_TOI_THIEU` mốc >= 100 và MỌI mốc đó có hai chữ số cuối < 60 (số giây thật thì ~40% rơi vào 60-99), mốc lớn nhất vượt cuối video,
    và sau khi đổi thì nằm gọn trong video. Thử `phut_giay` (MMSS, phút có thể > 59) rồi `gio_phut_giay` (HMMSS). `kieu` (của câu trả lời đầu) thì áp thẳng cho các dòng
    viết tiếp nếu hợp lệ. Không chắc thì giữ nguyên."""
    if not lines:
        return lines, None
    gia = [float(d[0]) for d in lines]
    lon = [int(g) for g in gia if g >= 100]
    if any(v % 100 >= 60 for v in lon):
        return lines, None

    def doi(g: float, k: str) -> float:
        n, le = int(g), g - int(g)
        if k == "phut_giay":
            return n // 100 * 60 + n % 100 + le
        return n // 10000 * 3600 + (n // 100) % 100 * 60 + n % 100 + le

    if kieu is None:
        if len(lon) < MOC_PHUT_GIAY_TOI_THIEU or not tong or max(gia) <= tong + LE_MOC:
            return lines, None
        thu = ["phut_giay"] + (["gio_phut_giay"] if all((v // 100) % 100 < 60 for v in lon) else [])
    else:
        thu = [kieu]
    for k in thu:
        moi = [round(doi(g, k), 3) for g in gia]
        if not tong or max(moi) <= tong + LE_MOC:
            return sorted(((m, *tuple(d)[1:]) for m, d in zip(moi, lines)), key=lambda x: x[0]), k
    return lines, None


def _so_chu(s: str) -> int:
    return len(chinh_gio_ocr.chu_han(s)) or len((s or "").strip())


def _tach_doan(chu: str) -> list:
    """Cắt một dòng dài ở dấu câu thành các đoạn tối đa ~`CAU_MUC` chữ Hán (vế ngắn được gộp với vế kế)."""
    ve = [v for v in DAU_CAU_RE.split(chu) if v.strip()]
    ra, cur = [], ""
    for v in ve:
        if cur and _so_chu(cur) + _so_chu(v) > CAU_MUC:
            ra.append(cur)
            cur = v
        else:
            cur += v
    if cur:
        ra.append(cur)
    return [x.strip() for x in ra if x.strip()]


def tach_cau(lines: list, tong: float | None) -> list:
    """Meta AI hay GỘP nhiều câu vào một dòng (đã gặp dòng ~200 chữ = ~45 giây lời) và ghi nhiều dòng cùng một mốc. Dòng gộp vừa làm lớp độ phủ tính phần sau
    của nó là "thiếu" (mỗi dòng chỉ phủ 12 giây), vừa làm giọng đọc phải nhồi cả đoạn vào một ô tối đa 8 giây. Nay: dòng dài hơn `CAU_DAI` chữ Hán được tách ở dấu
    câu; các dòng cùng mốc (kể cả phần vừa tách) được rải mốc theo số chữ, ở tốc độ `CHU_MOI_GIAY`, co lại nếu không đủ chỗ trước mốc kế tiếp. Bước ghim sóng âm sau
    đó kéo từng mốc về chỗ tiếng nói bắt đầu thật. Dòng ngắn có mốc riêng giữ nguyên."""
    if not lines:
        return lines
    nhom: list = []                                       # [[mốc, [các phần tử (chữ, phần còn lại của tuple)]]]
    for d in sorted(lines, key=lambda x: float(x[0])):
        g, chu, du = float(d[0]), d[1], tuple(d)[2:]
        doan = _tach_doan(chu) if _so_chu(chu) > CAU_DAI else [chu]
        if nhom and abs(g - nhom[-1][0]) < 0.05:
            nhom[-1][1] += [(x, du) for x in doan]
        else:
            nhom.append([g, [(x, du) for x in doan]])
    ra = []
    for i, (g, cac) in enumerate(nhom):
        if len(cac) == 1:
            ra.append((g, cac[0][0], *cac[0][1]))
            continue
        sau = nhom[i + 1][0] if i + 1 < len(nhom) else (float(tong) if tong and tong > g else None)
        so = [max(1, _so_chu(x)) for x, _ in cac]
        can = sum(so) / CHU_MOI_GIAY
        co = (sau - g) / can if sau is not None and sau - g < can else 1.0   # không đủ chỗ trước mốc kế tiếp: rải sát hơn
        cong = 0
        for (x, du), n in zip(cac, so):
            ra.append((round(g + cong / CHU_MOI_GIAY * co, 3), x, *du))
            cong += n
    return ra


class MetaGanDu(RuntimeError):
    """Meta AI chép GẦN ĐỦ: thiếu quá dung sai (`do_phu_loi.dung_sai`, 2%) nhưng không quá mức gần đủ (`do_phu_loi.dung_sai_mem`, 5%). Mang sẵn lời gốc đã chỉnh giờ (`lang`,
    `cues`, cùng dạng kết quả của `run`) và kết quả đánh giá (`dg`). KHÔNG lưu ở đây: `quy_trinh.gather_cues` thử các nguồn nghe sau trước (giữ luật 2%), không nguồn nào ra lời thì
    lưu và dùng bản này thay vì báo lỗi (người dùng 16/11/2026: "đang chạy mà lỗi làm sao được?")."""

    def __init__(self, thong_bao: str, lang: str | None, cues: list, dg: dict):
        super().__init__(thong_bao)
        self.lang, self.cues, self.dg = lang, cues, dg


def _chay_ffmpeg(lenh: list, out) -> None:
    try:
        r = subprocess.run(lenh, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Tạo bản nhẹ để gửi Meta AI quá lâu, đã dừng.") from None
    if r.returncode != 0 or not os.path.isfile(out):
        raise RuntimeError("Không tạo được bản nhẹ để gửi Meta AI: " + (r.stderr or "")[-150:])


def _ban_nhe_dung_duoc(out, thoi_luong: float | None) -> bool:
    """Bản nhẹ có cả hình lẫn tiếng và đủ thời lượng (>= 90% nguồn)?"""
    try:
        info = _do_file(str(out))
    except Exception:
        return False
    if not (info.get("has_video") and info.get("has_audio")):
        return False
    return not thoi_luong or (info.get("duration") or 0) >= thoi_luong * 0.9


def _tao_ban_nhe(video: str, audio: str | None, out) -> str:
    """Bản nhẹ để Meta AI nghe (nó chỉ cần giọng nói): mp4 nhỏ có hình đen và tiếng AAC `AAC_KBPS` kbps mono `AAC_HZ` Hz, mốc thời gian giữ nguyên nên lời có mốc giờ
    vẫn khớp. Tiếng lấy từ file tiếng riêng nếu có (mục lưu tách hình/tiếng) hoặc từ chính video; không giải mã video gốc nên video 1080p dài cũng chỉ mất chừng 15 giây.
    Hình đen không có độ dài nên phải cắt đúng bằng thời lượng tiếng. KHÔNG dùng `-shortest` khi biết thời lượng: ffmpeg bản mới còn đệm tới 10 giây
    (`-shortest_buf_duration`) nên bản nhẹ dài gấp đôi với video ngắn (đã gặp khi thử). (Trước 14/11/2026 còn một cách giữ hình thật từ các khung then chốt, bỏ vì
    có lúc ra không có hình và người dùng chỉ cần giọng.)"""
    nguon_tieng = audio or video
    thoi_luong = None
    try:
        thoi_luong = _do_file(nguon_tieng).get("duration")
    except Exception:
        pass
    cat = ["-t", f"{thoi_luong:.3f}"] if thoi_luong else ["-shortest", "-shortest_buf_duration", "0.5"]
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x240:r=2", "-i", nguon_tieng,
            "-map", "0:v:0", "-map", "1:a:0", *cat, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "40", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", f"{AAC_KBPS}k", "-ac", "1", "-ar", str(AAC_HZ), "-movflags", "+faststart", str(out)]
    _chay_ffmpeg(lenh, out)
    if not _ban_nhe_dung_duoc(out, thoi_luong):
        raise RuntimeError("Bản nhẹ để gửi Meta AI tạo ra thiếu hình hoặc tiếng.")
    return str(out)


def _prepare(item: dict, work, job: dict | None = None) -> str:
    """File mp4 để gửi Meta AI: LUÔN là bản nhẹ (hình đen + giọng, xem `_tao_ban_nhe`), tiếng lấy từ file tiếng riêng nếu mục lưu tách hình/tiếng."""
    video, _ = lib.source_path(item["id"])
    audio = lib.source_path(item["id"], "audio")[0] if item.get("audio_rel") else None
    if job is not None:
        job["stage"], job["percent"] = "Đang tạo bản nhẹ (hình đen + giọng) để gửi Meta AI...", 4.0
    return _tao_ban_nhe(video, audio, work / "meta-nhe.mp4")


def _doc_muc_db(item: dict, tong: float | None):
    """Mức âm (dB) của cả video gốc (`moc_giong_noi.doc_muc_db`), đọc MỘT lần dùng cho cả đánh giá độ phủ (`do_phu_loi`) lẫn ghim mốc. None khi không đọc được."""
    try:
        video, _ = lib.source_path(item["id"])
        nguon = lib.source_path(item["id"], "audio")[0] if item.get("audio_rel") else video
        return moc_giong_noi.doc_muc_db(nguon, 0.0, tong)
    except Exception:
        return None


def _ghim_theo_song_am(lines: list, db) -> list:
    """Meta AI chỉ trả mốc giây gần đúng (số nguyên, lệch trung vị ~1 giây): kéo mỗi mốc về điểm tiếng nói BẮT ĐẦU thật trong sóng âm của video gốc
    (cùng `moc_giong_noi.ghim_dong` mà Grok/Qwen dùng). Lỗi hay âm thanh không đủ rõ (`db` None) thì giữ nguyên mốc Meta AI. Trả cùng dạng `lines`."""
    try:
        dong, _so_ghim = moc_giong_noi.ghim_dong([(g, "", zh) for g, zh, _vi in lines], db=db)
        return [(g, zh, vi) for (g, _n, zh), (_g0, _z0, vi) in zip(dong, lines)]
    except Exception:
        return lines


def _bat_dau_doc_phu_de(item: dict, tong: float | None):
    """Bắt đầu đọc phụ đề in trên hình của video GỐC ở luồng nền (`chinh_gio_ocr`), chạy song song lúc chờ Meta AI. None khi tắt/không dùng được."""
    try:
        return chinh_gio_ocr.bat_dau_doc(str(lib.source_path(item["id"])[0]), tong)
    except Exception:
        return None


def _chinh_gio_theo_phu_de(lines: list, doc_nen, job: dict, tong: float | None) -> list:
    """Chỉnh mốc giờ câu trả lời ĐẦU của Meta AI theo phụ đề in trên hình (15/11/2026: Meta AI chép đúng chữ nhưng mốc trôi tới +6,6 phút ở cuối
    video 75 phút). Video không có phụ đề cứng hay lỗi bất kỳ thì giữ nguyên `lines`; chỉ huỷ mới bay ra."""
    if doc_nen is None:
        return lines
    try:
        job["stage"] = "Đang chờ đọc xong phụ đề in trên hình để chỉnh mốc giờ của Meta AI..."
        khung = doc_nen.ket_qua(kiem_tra_huy=lambda: _kiem_tra_huy(job))
        moi, tt = chinh_gio_ocr.chinh_moc(lines, chinh_gio_ocr.ghep_neo(khung, lines), tong)
        if tt.get("chinh"):
            job["stage"] = (f"Đã chỉnh mốc giờ Meta AI theo phụ đề in trên hình ({tt['neo']} mốc neo, lệch lớn nhất "
                            f"{do_phu_loi.dinh_dang_gio(tt['lech_lon_nhat'])})")
            return moi
        job["stage"] = f"Không chỉnh mốc giờ theo phụ đề in trên hình (chỉ {tt['neo']} mốc neo, video có thể không có phụ đề cứng)"
        return lines
    except Exception:
        _kiem_tra_huy(job)
        return lines


def _khoa_diem_dung(item: dict, tong: float | None, prompt: str) -> str:
    """Khoá điểm dừng câu trả lời Meta AI: đổi file video, thời lượng hay lời nhờ thì không dùng lại câu trả lời cũ."""
    return f"{item.get('size')}|{round(float(tong or 0))}|{hashlib.sha1(prompt.encode('utf-8')).hexdigest()[:12]}"


def run(job: dict, item: dict, lang: str | None) -> dict:
    """Lời gốc bằng Meta AI. Trả {lang, cues, by} và LƯU khi đủ; thiếu quá dung sai nhưng còn trong mức gần đủ thì ném `MetaGanDu` (mang sẵn lời, chưa lưu); thiếu
    nhiều hơn thì ném RuntimeError và không lưu gì."""
    saved = lib.get_cues(item["id"])
    if saved and lib.cues_by(item["id"]) == "meta":        # Meta AI đã nghe video này rồi (lần chạy trước hỏng giữa chừng): dùng lại
        job["stage"], job["percent"] = "Dùng lời gốc Meta AI đã lưu", 100.0
        return {"lang": saved[0], "cues": saved[1], "by": "saved"}
    work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
    work.mkdir(parents=True, exist_ok=True)
    doc_nen = None
    ma = item["id"]
    try:
        job["stage"], job["percent"] = "Đang chuẩn bị video...", 2.0
        path = _prepare(item, work, job)
        info = _do_file(path)
        if os.path.getsize(path) > MAX_MB * 1024 * 1024:
            raise RuntimeError(f"File video lớn hơn {MAX_MB} MB, hãy chia nhỏ hoặc dùng nhận dạng giọng nói tại máy.")
        _kiem_tra_huy(job)
        tong = info.get("duration")
        prompt = meta_web.prompt_for(lang)
        khoa = _khoa_diem_dung(item, tong, prompt)
        ck = lib.get_checkpoint(ma, DIEM_DUNG, khoa)
        tu_diem_dung = bool(ck.get("tra_loi") or ck.get("dong"))
        kieu_moc = None                                           # Meta ghi mốc kiểu phút+giây dính liền (xem `chuan_hoa_phut_giay`): áp cùng kiểu cho dòng viết tiếp
        if ck.get("dong"):                                        # lần trước đã nghe VÀ chỉnh giờ xong: khỏi gửi lại video, khỏi đọc lại phụ đề
            job["stage"], job["percent"] = "Dùng câu trả lời Meta AI đã lưu ở lần chạy trước (đã chỉnh giờ, không gửi lại video)", 80.0
            text, lines = ck.get("tra_loi") or "", [tuple(x) for x in ck["dong"]]
        else:
            doc_nen = _bat_dau_doc_phu_de(item, tong)           # đọc phụ đề trên hình TRONG LÚC chờ Meta AI (~0,6 giây mỗi khung, 10 giây video một khung)
            text = ck.get("tra_loi")
            if text:
                job["stage"], job["percent"] = "Dùng câu trả lời Meta AI đã lưu ở lần chạy trước (không gửi lại video)", 80.0
            else:
                text = meta_web.ask_video(path, prompt, job, do_dai=info.get("duration"))
                lib.save_checkpoint(ma, DIEM_DUNG, khoa, {"tra_loi": text})
            lines = meta_web.parse_lines(text)
            if not lines:
                lib.clear_checkpoint(ma, DIEM_DUNG)
                raise RuntimeError("Meta AI trả lời nhưng không đúng định dạng từng câu có mốc giờ; thử lại hoặc dùng nhận dạng giọng nói tại máy.")
            lines, kieu_moc = chuan_hoa_phut_giay(lines, tong)
            if kieu_moc:
                job["stage"] = "Meta AI ghi mốc kiểu phút+giây dính liền (1328 = 13:28): đã đổi ra số giây"
            lines = tach_cau(lines, tong)                        # TRƯỚC khi chỉnh giờ: mốc neo phụ đề ghép vào từng câu chứ không vào cả đoạn gộp
            lines = _chinh_gio_theo_phu_de(lines, doc_nen, job, tong)
            lib.save_checkpoint(ma, DIEM_DUNG, khoa, {"tra_loi": text, "dong": lines})
        job["stage"], job["percent"] = "Đang đối chiếu lời chép với sóng âm...", 92.0
        db = _doc_muc_db(item, tong)
        loi_viet_tiep: list = []

        def viet_tiep(khoang, lan):
            """Nhờ Meta AI viết tiếp trong CHÍNH đoạn chat vừa nghe: trả các dòng của câu trả lời mới (đã gộp và lọc trùng ở `do_phu_loi`). Viết tiếp LỖI (trang hỏng, hết
            giờ, mất đoạn chat) thì thôi không nhờ nữa và giữ những gì đã có để đánh giá, KHÔNG vứt cả câu trả lời đầu (trước 16/11/2026 lỗi này bỏ luôn nguồn Meta AI).
            Huỷ vẫn bay thẳng ra."""
            if loi_viet_tiep:
                return []
            try:
                moi = meta_web.parse_lines(meta_web.hoi_tiep(meta_web.prompt_tiep(khoang, lang), job, do_dai=tong))
                return tach_cau(chuan_hoa_phut_giay(moi, tong, kieu_moc)[0], tong)
            except meta_web.MetaWebError as e:
                loi_viet_tiep.append(str(e))
                return []
        # Câu trả lời lấy từ điểm dừng: KHÔNG nhờ viết tiếp, vì đoạn chat đang mở / nhớ trong trình duyệt có thể đã là của video khác (lần chạy trước bị cắt ngang).
        lines, dg = do_phu_loi.bo_sung_den_du(lines, tong, db, viet_tiep, vi_tri_chu=1, lan_toi_da=0 if tu_diem_dung else None,
                                              theo_doi=lambda t: job.__setitem__("stage", t), kiem_tra_huy=lambda: _kiem_tra_huy(job))
        if dg["so_lan_tiep"]:
            lib.save_checkpoint(ma, DIEM_DUNG, khoa, {"tra_loi": text, "dong": lines})
        if not dg["du"]:
            them = f" (viết tiếp bị lỗi: {loi_viet_tiep[0][:80]})" if loi_viet_tiep else ""
            lib.clear_checkpoint(ma, DIEM_DUNG)                  # đã có kết luận: lần sau hỏi Meta AI lại từ đầu (mỗi lần trả lời một khác)
            if dg["gan_du"]:                                      # gần đủ: chưa lưu, để `gather_cues` thử nguồn nghe sau trước, không nguồn nào ra lời thì dùng bản này
                job["stage"], job["percent"] = "Đang chỉnh mốc giờ theo sóng âm...", 95.0
                cues = meta_web.to_cues(_ghim_theo_song_am(lines, db), tong)
                raise MetaGanDu(do_phu_loi.thong_bao_thieu("Meta AI", dg) + them, lang, cues, dg)
            raise RuntimeError(do_phu_loi.thong_bao_thieu("Meta AI", dg) + them)   # thiếu nhiều: KHÔNG lưu, quy trình rơi xuống Grok (lồng tiếng im cả đoạn dài thì tệ hơn)
        job["stage"], job["percent"] = "Đang chỉnh mốc giờ theo sóng âm...", 95.0
        lines = _ghim_theo_song_am(lines, db)
        cues = meta_web.to_cues(lines, tong)
        lib.save_cues(ma, lang, cues, by="meta")              # lưu ngay: các bước sau hỏng thì lần sau khỏi hỏi Meta AI lại
        lib.clear_checkpoint(ma, DIEM_DUNG)
        return {"lang": lang, "cues": cues, "by": "meta"}
    finally:
        if doc_nen is not None:
            doc_nen.dung()
        shutil.rmtree(work, ignore_errors=True)
