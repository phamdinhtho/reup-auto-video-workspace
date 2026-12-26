"""Ảnh bìa MỚI: chọn một khung hình KHÁC ảnh bìa gốc trong video, đưa cho AI (hàm `ai` do người gọi truyền) rồi lưu ảnh AI trả về.

Từ 04/11/2026 mọi ảnh bìa mới đều do AI tạo (`quy_trinh.tao_anh_bia_moi` luôn gọi `tao(..., ai_bat_buoc=True)` với tên rỗng: chữ trên ảnh do AI viết lại,
máy không in tên); đường "khung hình + in tên tại máy" (`ve_tieu_de`) chỉ còn cho test. Khung hình là ảnh đầu vào cho AI khi video không có ảnh bìa gốc dùng được,
và cho biết khổ ảnh. Chọn khung: thử vài mốc rải đều trong video, bỏ khung quá tối/quá sáng, ưu tiên khung NÉT nhất trong số khung khác ảnh bìa gốc đủ xa
(`KHAC_TOI_THIEU`); không khung nào đủ khác thì lấy khung khác nhất. Ảnh ra cạnh dài tối đa `CANH_TOI_DA`, dưới `DUNG_LUONG_TOI_DA` (YouTube chặn ảnh bìa
trên 2 MB). Pillow và numpy chỉ có trong requirements-local.txt nên import lười.
"""

import importlib.util
import shutil
import subprocess
import tempfile
from pathlib import Path

from backend.shared.constants.cau_hinh import FFMPEG
from backend.phu_de.services import dot_phu_de

MOC = (0.12, 0.22, 0.32, 0.42, 0.52, 0.62, 0.72, 0.85)    # tỉ lệ thời lượng thử lấy khung
GIAY_MAC_DINH = (1, 3, 5, 8, 12)                           # không biết thời lượng thì thử các giây này
CANH_TOI_DA = 1280
DUNG_LUONG_TOI_DA = 1_900_000                              # byte; YouTube chặn ảnh bìa trên 2 MB
KHAC_TOI_THIEU = 0.10                                      # độ khác (0..1) so với ảnh bìa gốc để coi là "khác ảnh cũ"
TOI_THIEU, SANG_THIEU = 22, 232                            # độ sáng trung bình (0..255) cho phép: dưới là khung đen, trên là khung cháy
SO_DONG_TOI_DA = 3
# Font đậm bắt đầu từ Arial; thiếu ký tự của tên thì `dot_phu_de.font_path_cho_chu` thử tiếp FONT_DU_PHONG (Tahoma, Verdana, Times New Roman).
# Không dùng Arial Black, Trebuchet MS, Georgia: chúng thiếu ơ, ạ, ầ, ắ, ể, ị, ử, ỵ... nên chữ tiếng Việt thành ô vuông
PHONG_UU_TIEN = ("Arial",)


class LoiAnhBia(Exception):
    """Lỗi tạo ảnh bìa (không lấy được khung hình, thiếu Pillow/numpy/ffmpeg...); thông báo tiếng Việt cho người dùng."""


def san_sang(can_font: bool = True) -> tuple:
    """(có thể tạo ảnh bìa không, lý do nếu không). `can_font`: có tên cần máy in lên ảnh; ảnh do AI làm (tên rỗng, cách dùng từ 04/11/2026) không cần font."""
    if not FFMPEG:
        return False, "Chưa cài ffmpeg."
    if importlib.util.find_spec("PIL") is None or importlib.util.find_spec("numpy") is None:
        return False, "Thiếu thư viện Pillow hoặc numpy (pip install -r requirements-local.txt)."
    if can_font and not dot_phu_de.available():
        return False, "Không tìm thấy font để vẽ tên lên ảnh bìa."
    return True, ""


def _lay_khung(video: Path, giay: float, out: Path) -> bool:
    r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{max(giay, 0):.2f}", "-i", str(video),
                        "-frames:v", "1", "-q:v", "2", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode == 0 and out.is_file() and out.stat().st_size > 0


def _xam(img, size: tuple):
    """Ảnh xám thu nhỏ về `size` dạng mảng float 0..255."""
    import numpy as np
    return np.asarray(img.convert("L").resize(size), dtype="float32")


def do_khac(a, b) -> float:
    """Độ khác (0..1) giữa hai ảnh PIL: chênh lệch tuyệt đối trung bình của hai bản xám thu nhỏ 32x18. 0 = giống hệt."""
    import numpy as np
    return float(np.abs(_xam(a, (32, 18)) - _xam(b, (32, 18))).mean() / 255.0)


def do_net(img) -> float:
    """Độ nét: phương sai của bộ lọc Laplace trên bản xám cạnh dài 320 (khung mờ hoặc phẳng thì thấp)."""
    import numpy as np
    w, h = img.size
    k = 320 / max(w, h)
    g = _xam(img, (max(8, round(w * k)), max(8, round(h * k))))
    lap = 4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    return float(lap.var())


def chon_khung(video: Path, thoi_luong: float | None, anh_goc: Path | None, tmp: Path, mot_khung: bool = False) -> tuple:
    """Lấy các khung ứng viên rồi chọn khung tốt nhất. Trả (ảnh PIL, giây, độ khác với ảnh gốc hoặc None, độ nét).
    `mot_khung`: khung chỉ để biết khổ ảnh (AI làm mới từ ảnh khác, như ảnh bìa gốc): lấy khung ĐẦU TIÊN lấy được, bắt đầu từ giữa video, không chọn.
    Mỗi mốc là một lần ffmpeg (đã đo 06/12/2026, H.264 1080p 5 phút: 8 mốc ~1,9 giây, một mốc ~0,3 giây)."""
    from PIL import Image

    if thoi_luong and thoi_luong > 4:
        mocs = [round(thoi_luong * f, 2) for f in MOC]
    elif thoi_luong:                                            # video rất ngắn: chỉ hai mốc để không vượt quá cuối video
        mocs = [round(thoi_luong * f, 2) for f in (0.3, 0.6)]
    else:
        mocs = list(GIAY_MAC_DINH)
    if mot_khung:                                               # giữa video trước; mốc đó hỏng thì thử tiếp các mốc còn lại
        mocs = mocs[len(mocs) // 2:] + mocs[:len(mocs) // 2]
    goc = None
    if anh_goc is not None:
        try:
            goc = Image.open(anh_goc).convert("RGB")
        except Exception:
            goc = None                                          # ảnh gốc hỏng thì coi như không có để so
    cac = []
    for i, giay in enumerate(mocs):
        f = tmp / f"khung{i}.jpg"
        if not _lay_khung(video, giay, f):
            continue
        img = Image.open(f).convert("RGB")
        sang = float(_xam(img, (32, 18)).mean())
        cac.append({"img": img, "giay": giay, "net": do_net(img), "khac": do_khac(img, goc) if goc is not None else None, "sang": sang})
        if mot_khung:
            break
    if not cac:
        raise LoiAnhBia("Không lấy được khung hình nào từ video (file hỏng hoặc quá ngắn).")
    tot = [c for c in cac if TOI_THIEU <= c["sang"] <= SANG_THIEU] or cac                       # khung đen/cháy chỉ dùng khi không còn khung nào khác
    khac_du = [c for c in tot if c["khac"] is None or c["khac"] >= KHAC_TOI_THIEU]
    pick = max(khac_du, key=lambda c: c["net"]) if khac_du else max(tot, key=lambda c: c["khac"])
    return pick["img"], pick["giay"], pick["khac"], pick["net"]


glyph_thieu = dot_phu_de.glyph_thieu


def chon_font(chu: str) -> tuple:
    """(đường dẫn font, cần đậm giả) đầu tiên trong PHONG_UU_TIEN có đủ mọi ký tự của `chu`; không font nào đủ thì lấy font thiếu ít nhất."""
    duong_dan, gia_dam = dot_phu_de.font_path_cho_chu(PHONG_UU_TIEN[0], True, chu)
    if not duong_dan:
        raise LoiAnhBia("Không tìm thấy font để vẽ tên lên ảnh bìa.")
    return duong_dan, gia_dam


def ve_tieu_de(img, tieu_de: str):
    """Thu ảnh về cạnh dài ≤ CANH_TOI_DA rồi in tên ở dải dưới: chữ trắng viền đen trên nền tối dần, tối đa 3 dòng (dài hơn thì cắt bằng …)."""
    from PIL import Image, ImageDraw, ImageFont

    img = img.copy()
    img.thumbnail((CANH_TOI_DA, CANH_TOI_DA))
    chu = " ".join(str(tieu_de or "").split())
    if not chu:
        return img
    w, h = img.size
    ngan = min(w, h)
    duong_dan, gia_dam = chon_font(chu)
    le = round(w * 0.05)
    draw = ImageDraw.Draw(img)
    font = dong = None
    for ti_le in (0.085, 0.075, 0.065, 0.055, 0.048):
        px = max(14, round(ngan * ti_le))
        stroke = max(2, round(px * 0.10)) if not gia_dam else max(3, round(px * 0.14))
        font = ImageFont.truetype(duong_dan, px)
        dong = dot_phu_de._wrap(draw, chu, font, w - 2 * le, stroke)
        if len(dong) <= SO_DONG_TOI_DA:
            break
    if len(dong) > SO_DONG_TOI_DA:                              # vẫn dài quá ở cỡ nhỏ nhất: giữ ba dòng đầu, dòng cuối kết thúc bằng …
        dong = dong[:SO_DONG_TOI_DA]
        cuoi = dong[-1]
        while cuoi and draw.textlength(cuoi + "…", font=font) + 2 * stroke > w - 2 * le:
            cuoi = cuoi[:-1]
        dong[-1] = cuoi.rstrip() + "…"
    cao_dong = round(font.size * 1.18)
    khoi = cao_dong * len(dong)
    dai = min(h, khoi + round(h * 0.16))                         # dải tối dần phủ khối chữ và chút phía trên
    mat_na = Image.linear_gradient("L").resize((w, dai)).point(lambda v: int(v * 0.78))
    img.paste(Image.new("RGB", (w, dai), (0, 0, 0)), (0, h - dai), mat_na)
    draw = ImageDraw.Draw(img)
    y = h - round(h * 0.05) - khoi
    for ln in dong:
        draw.text((le, y), ln, font=font, fill=(255, 255, 255), stroke_width=stroke, stroke_fill=(0, 0, 0))
        y += cao_dong
    return img


# Lời nhờ AI (một prompt chuẩn: làm ảnh khác ảnh gốc, viết lại chữ trên ảnh, bỏ logo) nằm ở `ai/lam_moi_thumbnail.py`, dùng chung cho mọi quy trình;
# module này không biết gì về AI, chỉ nhận một hàm `ai` từ người gọi.
def tao(video: Path, thoi_luong: float | None, tieu_de: str, anh_goc: Path | None, dich: Path, ai=None, ai_bat_buoc: bool = False, mot_khung: bool = False) -> dict:
    """Tạo ảnh bìa mới của `video` vào `dich` (JPEG). `anh_goc` là ảnh bìa cũ để chọn khung KHÁC nó (None thì chỉ chọn khung nét nhất).
    `ai(khung: Path, dst: Path)`: nhờ AI tạo ảnh (ghi ra `dst`) rồi MỚI in tên lên. `ai_bat_buoc` (cách dùng của quy trình và nút ở Kho từ 04/11/2026: MỌI thumbnail mới
    đều do AI tạo, không tự xử lý tại máy): AI lỗi thì ném LoiAnhBia "AI không tạo được ảnh bìa mới: ...", KHÔNG dùng khung hình thay thế; `ai` tự ném LoiAnhBia
    (bước chuẩn bị ảnh của nó hỏng trước khi gọi AI, như ghép nhân vật) thì ném lại nguyên văn. Không bắt buộc (kiểu cũ, chỉ còn cho test): AI lỗi thì dùng
    khung đã chọn và ghi `ai_loi`. `mot_khung`: hàm `ai` không làm mới từ khung (chỉ đọc khổ của nó), nên lấy một khung thay vì chọn trong 8 (`chon_khung`).
    Tên rỗng thì không cần font. Trả {giay, khac, net, dung_luong, ai, ai_loi}; ném LoiAnhBia khi không làm được."""
    ok, ly_do = san_sang(can_font=bool(" ".join(str(tieu_de or "").split())))
    if not ok:
        raise LoiAnhBia(ly_do)
    from PIL import Image

    tmp = Path(tempfile.mkdtemp(prefix="anhbia-"))
    try:
        img, giay, khac, net = chon_khung(Path(video), thoi_luong, Path(anh_goc) if anh_goc else None, tmp, mot_khung=mot_khung)
        dung_ai, ai_loi = False, None
        if ai is not None:
            khung, ket_qua = tmp / "khung-chon.jpg", tmp / "khung-ai.jpg"
            gui = img.copy()
            gui.thumbnail((CANH_TOI_DA, CANH_TOI_DA))
            gui.save(khung, "JPEG", quality=92)
            try:
                ai(khung, ket_qua)
                with Image.open(ket_qua) as a:
                    img = a.convert("RGB")                   # đọc hẳn vào bộ nhớ trước khi xoá thư mục tạm
                dung_ai = True
            except Exception as e:                           # AI lỗi/treo/hết hạn mức/chưa đăng nhập
                if ai_bat_buoc and isinstance(e, LoiAnhBia):
                    raise                                    # lỗi của bước chuẩn bị ảnh cho AI (ghép nhân vật: không có người rõ mặt...): chưa tới AI, giữ nguyên thông báo
                ai_loi = (str(e) or type(e).__name__)[:800]       # đủ dài để còn thấy [Chẩn đoán] của Meta AI sau lỗi Gemini
                if ai_bat_buoc:
                    raise LoiAnhBia(f"AI không tạo được ảnh bìa mới: {ai_loi}") from e
        out = ve_tieu_de(img, tieu_de)
        dich = Path(dich)
        dich.parent.mkdir(parents=True, exist_ok=True)
        for chat_luong in (90, 84, 78, 70, 60):                  # YouTube chặn trên 2 MB: giảm chất lượng tới khi vừa
            out.save(dich, "JPEG", quality=chat_luong, optimize=True)
            if dich.stat().st_size <= DUNG_LUONG_TOI_DA:
                break
        else:
            raise LoiAnhBia("Ảnh bìa vẫn lớn hơn 2 MB dù đã giảm chất lượng.")
        return {"giay": giay, "khac": khac, "net": net, "dung_luong": dich.stat().st_size, "ai": dung_ai, "ai_loi": ai_loi}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
