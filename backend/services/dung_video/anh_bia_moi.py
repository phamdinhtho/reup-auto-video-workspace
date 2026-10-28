"""Ảnh bìa MỚI cho thành phẩm giữ video gốc: lấy một khung hình KHÁC ảnh bìa gốc trong video rồi in tên (đã viết lại) lên.

Làm hoàn toàn tại máy (ffmpeg lấy khung, Pillow vẽ chữ, numpy chấm điểm), không cần AI. Chọn khung: thử vài mốc rải đều trong video,
bỏ khung quá tối/quá sáng, ưu tiên khung NÉT nhất trong số khung khác ảnh bìa gốc đủ xa (`KHAC_TOI_THIEU`); không khung nào đủ khác
thì lấy khung khác nhất. Ảnh ra giữ tỉ lệ của khung (ngang hoặc dọc), cạnh dài tối đa `CANH_TOI_DA`, dưới `DUNG_LUONG_TOI_DA` (YouTube
chặn ảnh bìa trên 2 MB). Pillow và numpy chỉ có trong requirements-local.txt nên import lười.
"""

import importlib.util
import shutil
import subprocess
import tempfile
from pathlib import Path

from backend.services.he_thong.co_so_tac_vu import FFMPEG
from backend.services.phu_de import dot_phu_de

MOC = (0.12, 0.22, 0.32, 0.42, 0.52, 0.62, 0.72, 0.85)    # tỉ lệ thời lượng thử lấy khung
GIAY_MAC_DINH = (1, 3, 5, 8, 12)                           # không biết thời lượng thì thử các giây này
CANH_TOI_DA = 1280
DUNG_LUONG_TOI_DA = 1_900_000                              # byte; YouTube chặn ảnh bìa trên 2 MB
KHAC_TOI_THIEU = 0.10                                      # độ khác (0..1) so với ảnh bìa gốc để coi là "khác ảnh cũ"
TOI_THIEU, SANG_THIEU = 22, 232                            # độ sáng trung bình (0..255) cho phép: dưới là khung đen, trên là khung cháy
SO_DONG_TOI_DA = 3
# Font thử lần lượt (đậm, sans trước): lấy font đầu tiên có ĐỦ mọi ký tự của tên. Không dùng Arial Black, Trebuchet MS, Georgia: đã đo trên máy Windows
# này chúng thiếu ơ, ạ, ầ, ắ, ể, ị, ử, ỵ... nên chữ tiếng Việt thành ô vuông (dù `dot_phu_de.FONT_FILES` liệt kê chúng là "đủ dấu")
PHONG_UU_TIEN = ("Arial", "Tahoma", "Verdana", "Times New Roman")


class LoiAnhBia(Exception):
    """Lỗi tạo ảnh bìa (không lấy được khung hình, thiếu Pillow/numpy/ffmpeg...); thông báo tiếng Việt cho người dùng."""


def san_sang() -> tuple:
    """(có thể tạo ảnh bìa không, lý do nếu không)."""
    if not FFMPEG:
        return False, "Chưa cài ffmpeg."
    if importlib.util.find_spec("PIL") is None or importlib.util.find_spec("numpy") is None:
        return False, "Thiếu thư viện Pillow hoặc numpy (pip install -r requirements-local.txt)."
    if not dot_phu_de.available():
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


def chon_khung(video: Path, thoi_luong: float | None, anh_goc: Path | None, tmp: Path) -> tuple:
    """Lấy các khung ứng viên rồi chọn khung tốt nhất. Trả (ảnh PIL, giây, độ khác với ảnh gốc hoặc None, độ nét)."""
    from PIL import Image

    if thoi_luong and thoi_luong > 4:
        mocs = [round(thoi_luong * f, 2) for f in MOC]
    elif thoi_luong:                                            # video rất ngắn: chỉ hai mốc để không vượt quá cuối video
        mocs = [round(thoi_luong * f, 2) for f in (0.3, 0.6)]
    else:
        mocs = list(GIAY_MAC_DINH)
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
    if not cac:
        raise LoiAnhBia("Không lấy được khung hình nào từ video (file hỏng hoặc quá ngắn).")
    tot = [c for c in cac if TOI_THIEU <= c["sang"] <= SANG_THIEU] or cac                       # khung đen/cháy chỉ dùng khi không còn khung nào khác
    khac_du = [c for c in tot if c["khac"] is None or c["khac"] >= KHAC_TOI_THIEU]
    pick = max(khac_du, key=lambda c: c["net"]) if khac_du else max(tot, key=lambda c: c["khac"])
    return pick["img"], pick["giay"], pick["khac"], pick["net"]


def glyph_thieu(duong_dan: str, chu: str) -> list:
    """Các ký tự của `chu` mà font không có: Pillow vẽ ô vuông (.notdef) thay thế, nên so hình ký tự với hình của U+FFFF (chắc chắn không có trong font)."""
    from PIL import ImageFont

    font = ImageFont.truetype(duong_dan, 48)
    ngoai = bytes(font.getmask("￿"))
    return sorted({c for c in chu if not c.isspace() and bytes(font.getmask(c)) == ngoai})


def chon_font(chu: str) -> tuple:
    """(đường dẫn font, cần đậm giả) đầu tiên trong PHONG_UU_TIEN có đủ mọi ký tự của `chu`; không font nào đủ thì lấy font thiếu ít nhất."""
    tot = None
    for ten in PHONG_UU_TIEN:
        duong_dan, gia_dam = dot_phu_de.font_path(ten, True)
        if not duong_dan:
            continue
        thieu = glyph_thieu(duong_dan, chu)
        if not thieu:
            return duong_dan, gia_dam
        if tot is None or len(thieu) < tot[0]:
            tot = (len(thieu), duong_dan, gia_dam)
    if tot is None:
        raise LoiAnhBia("Không tìm thấy font để vẽ tên lên ảnh bìa.")
    return tot[1], tot[2]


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


# Lời nhờ Gemini khi bật "dùng AI": chỉ làm sạch và làm nét khung hình, KHÔNG thêm chữ (tên do máy in sau để dấu tiếng Việt luôn đúng; mô hình ảnh hay viết sai dấu)
PROMPT_AI = (
    "Edit this image into a clean, eye-catching YouTube thumbnail background. Keep the same people, scene, composition and the exact aspect ratio, "
    "and slightly boost contrast, color and sharpness. REMOVE every piece of text, subtitle, logo, watermark, channel name, username, platform "
    "name or icon, filling those areas naturally with the surrounding background so no trace is left. Do not add any new text, logo or watermark. "
    "Keep the lower fifth of the image uncluttered. Reply with only the edited image."
)


def tao(video: Path, thoi_luong: float | None, tieu_de: str, anh_goc: Path | None, dich: Path, ai=None) -> dict:
    """Tạo ảnh bìa mới của `video` vào `dich` (JPEG). `anh_goc` là ảnh bìa cũ để chọn khung KHÁC nó (None thì chỉ chọn khung nét nhất).
    `ai(khung: Path, dst: Path)`: tuỳ chọn, nhờ AI làm sạch khung đã chọn (ghi ảnh ra `dst`) rồi MỚI in tên lên; lỗi thì dùng khung gốc và ghi `ai_loi`
    (ảnh bìa mới luôn có). Trả {giay, khac, net, dung_luong, ai, ai_loi}; ném LoiAnhBia khi không làm được."""
    ok, ly_do = san_sang()
    if not ok:
        raise LoiAnhBia(ly_do)
    from PIL import Image

    tmp = Path(tempfile.mkdtemp(prefix="anhbia-"))
    try:
        img, giay, khac, net = chon_khung(Path(video), thoi_luong, Path(anh_goc) if anh_goc else None, tmp)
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
            except Exception as e:                           # AI lỗi/treo/chưa đăng nhập: không bỏ ảnh bìa, dùng khung gốc
                ai_loi = (str(e) or type(e).__name__)[:200]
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
