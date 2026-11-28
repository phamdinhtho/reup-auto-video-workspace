"""Đốt phụ đề cứng không cần libass: tự vẽ từng dòng phụ đề thành ảnh PNG trong suốt bằng Pillow, ghép thành
một luồng (concat demuxer) rồi để ffmpeg chồng lên hình bằng bộ lọc overlay.

Dùng khi ffmpeg thiếu libass (bản Homebrew gọn không có). Kiểu chữ (font, cỡ, màu, viền, nền, vị trí) do
`SubStyle` quyết định, font tên cố định trong FONT_FILES nên không nhận tên font hay đường dẫn từ trình duyệt.
Pillow import lười (chỉ có trong requirements-local.txt). Không có libraqm nên chữ Ả Rập/Hindi có thể không nối nét.
"""

import importlib.util
import os
from pathlib import Path

# tên hiển thị -> (file thường, file đậm). Arial Black, Georgia, Trebuchet MS KHÔNG đủ dấu tiếng Việt (đã đo 28/10/2026: thiếu 92/146 chữ, như Ơ ơ Ư ư
# và mọi chữ dấu hỏi, ngã, nặng, mũ+dấu...) nên giữ tên để cấu hình cũ còn hợp lệ nhưng `font_path_cho_chu` tự thay font đủ chữ khi vẽ
FONT_FILES = {
    "Arial": ("Arial.ttf", "Arial Bold.ttf"),
    "Arial Black": ("Arial Black.ttf", None),
    "Verdana": ("Verdana.ttf", "Verdana Bold.ttf"),
    "Tahoma": ("Tahoma.ttf", "Tahoma Bold.ttf"),
    "Georgia": ("Georgia.ttf", "Georgia Bold.ttf"),
    "Times New Roman": ("Times New Roman.ttf", "Times New Roman Bold.ttf"),
    "Trebuchet MS": ("Trebuchet MS.ttf", "Trebuchet MS Bold.ttf"),
}
# font thay thế khi font đã chọn thiếu ký tự (đậm sans trước); cả bốn đã đo là đủ 146/146 chữ tiếng Việt
FONT_DU_PHONG = ("Arial", "Tahoma", "Verdana", "Times New Roman")
# mọi chữ cái tiếng Việt có dấu (hoa và thường) để đo font có đủ không
CHU_VIET = ("ĂÂÊÔƠƯĐăâêôơưđ" "ẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴỶỸ" "ạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ"
            "ÁÀẢÃÉÈẺẼÍÌĨÓÒÕÚÙŨÝáàãéèíìĩóòõúùũý")
FONT_DIRS = (
    "/System/Library/Fonts/Supplemental", "/Library/Fonts", "/System/Library/Fonts",
    "/usr/share/fonts/truetype/msttcorefonts", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu",
    str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"),
)
# Windows đặt tên file font khác macOS/Linux (không phân biệt hoa thường nên "Arial.ttf" vẫn khớp "arial.ttf")
WINDOWS_FILE_NAMES = {
    "Arial Bold.ttf": "arialbd.ttf", "Arial Black.ttf": "ariblk.ttf",
    "Verdana Bold.ttf": "verdanab.ttf", "Tahoma Bold.ttf": "tahomabd.ttf", "Georgia Bold.ttf": "georgiab.ttf",
    "Times New Roman.ttf": "times.ttf", "Times New Roman Bold.ttf": "timesbd.ttf",
    "Trebuchet MS.ttf": "trebuc.ttf", "Trebuchet MS Bold.ttf": "trebucbd.ttf",
}
FALLBACK_FONTS = ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")
MAX_CUES = 1500


def _find(filename: str):
    for d in FONT_DIRS:
        for name in (filename, WINDOWS_FILE_NAMES.get(filename)):
            if name and (Path(d) / name).is_file():
                return str(Path(d) / name)
    return None


def font_path(name: str, bold: bool):
    """(đường dẫn font, cần đậm giả bằng viền) cho tên font cho phép; font không có thì rơi về DejaVu."""
    regular, bold_file = FONT_FILES.get(name, FONT_FILES["Arial"])
    if bold and bold_file and (p := _find(bold_file)):
        return p, False
    if p := _find(regular):
        return p, bool(bold)
    if bold and (p := _find(FALLBACK_FONTS[1])):
        return p, False
    return _find(FALLBACK_FONTS[0]), bool(bold)


def glyph_thieu(duong_dan: str, chu: str) -> list:
    """Các ký tự của `chu` mà font không có: Pillow vẽ ô vuông (.notdef) thay thế, nên so hình ký tự với hình của U+FFFF (chắc chắn không có trong font)."""
    from PIL import ImageFont

    font = ImageFont.truetype(duong_dan, 48)
    ngoai = bytes(font.getmask("￿"))
    return sorted({c for c in chu if not c.isspace() and bytes(font.getmask(c)) == ngoai})


def font_path_cho_chu(name: str, bold: bool, chu: str):
    """Như `font_path` nhưng bảo đảm không ra ô vuông: font đã chọn thiếu ký tự của `chu` (Arial Black, Georgia, Trebuchet MS thiếu dấu tiếng Việt)
    thì lấy font đầu tiên trong FONT_DU_PHONG có đủ; không font nào đủ (ví dụ chữ Hán) thì giữ font thiếu ít ký tự nhất, hoà thì giữ font đã chọn."""
    chon = font_path(name, bold)
    if not chon[0] or not chu.strip():
        return chon
    tot = None
    for p, gia_dam in [chon] + [font_path(ten, bold) for ten in FONT_DU_PHONG]:
        if not p:
            continue
        thieu = len(glyph_thieu(p, chu))
        if not thieu:
            return p, gia_dam
        if tot is None or thieu < tot[0]:
            tot = (thieu, p, gia_dam)
    return tot[1], tot[2]


def available_fonts() -> list:
    return [n for n, (reg, _) in FONT_FILES.items() if _find(reg)]


def font_thieu_dau() -> list:
    """Tên các font trong danh sách chọn mà không đủ dấu tiếng Việt (giao diện ghi chú để người dùng biết chữ có dấu sẽ dùng font khác)."""
    out = []
    for ten, (reg, _) in FONT_FILES.items():
        p = _find(reg)
        if p and glyph_thieu(p, CHU_VIET):
            out.append(ten)
    return out


def available() -> bool:
    """Có thể tự vẽ phụ đề: Pillow cài sẵn và tìm được ít nhất một font."""
    if importlib.util.find_spec("PIL") is None:
        return False
    return bool(available_fonts()) or bool(_find(FALLBACK_FONTS[0]))


def _rgb(hex_color: str) -> tuple:
    h = (hex_color or "#FFFFFF").lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _wrap(draw, text: str, font, max_w: int, stroke: int) -> list:
    """Ngắt dòng theo độ rộng: theo từ, từ quá dài (tiếng Trung, không có dấu cách) thì ngắt theo ký tự."""
    def width(s):
        return draw.textlength(s, font=font) + 2 * stroke
    lines = []
    for para in text.replace("\r", "").split("\n"):
        words, cur = para.split(" "), ""
        for w in words:
            trial = (cur + " " + w).strip()
            if width(trial) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
            while width(cur) > max_w and len(cur) > 1:    # từ dài hơn một dòng
                k = len(cur)
                while k > 1 and width(cur[:k]) > max_w:
                    k -= 1
                lines.append(cur[:k])
                cur = cur[k:]
        lines.append(cur)
    return [ln for ln in lines if ln.strip()] or [""]


def render_text_image(text: str, font_name: str, color: str, outline_color: str, outline: float, bold: bool, out: Path) -> Path:
    """Vẽ một dòng chữ (watermark) thành PNG trong suốt, cắt sát chữ; ffmpeg sẽ thu về cỡ mong muốn khi chồng lên hình."""
    from PIL import Image, ImageDraw, ImageFont

    text = " ".join(str(text).split())[:80]
    if not text:
        raise RuntimeError("Chưa có chữ để vẽ watermark.")
    path, fake_bold = font_path_cho_chu(font_name, bold, text)
    if not path:
        raise RuntimeError("Không tìm thấy font để vẽ watermark.")
    px = 110                                            # vẽ lớn rồi thu nhỏ để nét mịn
    font = ImageFont.truetype(path, px)
    stroke = round(px * min(max(outline, 0), 6) * 0.04)
    if fake_bold:
        stroke = max(stroke, 2)
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    l, t, r, b = probe.textbbox((0, 0), text, font=font, stroke_width=stroke)
    pad = stroke + 6
    img = Image.new("RGBA", (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((pad - l, pad - t), text, font=font, fill=_rgb(color),
                             stroke_width=stroke, stroke_fill=_rgb(outline_color))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, compress_level=1)
    return out


def parse_srt(path: Path) -> list:
    """Đọc file .srt thành [[bắt đầu, độ dài, chữ], ...] (giây)."""
    import re

    def sec(h, m, s, ms):
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000
    cues = []
    text = Path(path).read_text(encoding="utf-8", errors="ignore").replace("\r", "")
    for block in re.split(r"\n{2,}", text.strip()):
        lines = block.split("\n")
        for i, ln in enumerate(lines):
            m = re.match(r"\s*(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", ln)
            if m:
                s, e = sec(*m.groups()[:4]), sec(*m.groups()[4:])
                body = re.sub(r"<[^>]+>", "", " ".join(lines[i + 1:])).strip()
                if body and e > s:
                    cues.append([s, e - s, body])
                break
    return cues


GHI_CONG_TOI_THIEU_GIAY = 4.0    # khoảng trống tối thiểu (chưa tính lề) để chèn câu ghi công
GHI_CONG_CHU_MOI_GIAY = 12.0     # ước tốc độ đọc tiếng Việt, để biết câu ghi công cần bao nhiêu giây
GHI_CONG_LE_GIAY = 0.7           # chừa trước và sau câu ghi công
GHI_CONG_BO_DAU_GIAY = 60.0      # không chèn trong khoảng đầu video này (hoặc 10% độ dài nếu video ngắn hơn 10 phút)
GHI_CONG_BO_DAU_TI_LE = 0.1
GHI_CONG_MOI_GIAY = 15 * 60      # đọc lại câu ghi công cách lần trước ít nhất chừng này (28/11/2026, người dùng: "mỗi 15 phút đọc 1 lần")
DOC_TRAN_TOI_DA = 1.6            # giọng đọc được tràn sang khoảng lặng phía sau tới 1,6 lần độ dài dòng (như `long_tieng._compose_track`)


def dong_ghi_cong(ten: str) -> str:
    """Câu thuyết minh ghi công: "Phim được thuyết minh bởi <tên>" ('' nếu tên rỗng)."""
    ten = " ".join(str(ten or "").split())
    return f"Phim được thuyết minh bởi {ten}" if ten else ""


def tim_cac_cho_ghi_cong(cues: list, texts: list, tong: float, ten: str, noi_duoc=None, moi: float = GHI_CONG_MOI_GIAY) -> list:
    """Các chỗ đọc câu ghi công: chỗ đầu như `tim_cho_ghi_cong` (khoảng trống đầu tiên sau đoạn đầu video), rồi mỗi chỗ sau là khoảng trống đầu tiên CÁCH chỗ
    trước ít nhất `moi` giây (28/11/2026, người dùng: "cần 15 phút chọn đoạn trống đọc 1 lần"). Trả [(vị trí chèn trong `cues` GỐC, bắt đầu, độ dài)] theo
    thời gian; rỗng nếu không có chỗ nào. Cùng điều kiện khoảng trống với `tim_cho_ghi_cong`."""
    ra: list = []
    tu = None
    while True:
        cho = tim_cho_ghi_cong(cues, texts, tong, ten, noi_duoc, tu=tu)
        if not cho:
            return ra
        ra.append(cho)
        tu = cho[1] + max(moi, 1.0)
        if tu >= tong:
            return ra


def tim_cho_ghi_cong(cues: list, texts: list, tong: float, ten: str, noi_duoc=None, tu: float | None = None) -> tuple | None:
    """Tìm khoảng TRỐNG (không ai nói) để chèn câu ghi công thuyết minh, KHÔNG chèn ở đầu video (14/11/2026, người dùng yêu cầu: chèn vào đoạn rảnh không có sub,
    lúc dịch xong để giọng đọc luôn câu đó). `cues` = [[bắt đầu, độ dài, ...]] đã sắp theo thời gian, `texts` = chữ đã dịch cùng thứ tự (dòng không đọc được như
    "(âm nhạc)" không tính là bận: `noi_duoc(chữ)` quyết định, không truyền thì mọi dòng có chữ đều bận), `tong` = độ dài video.
    Trả (vị trí chèn trong danh sách, bắt đầu, độ dài) của khoảng trống ĐẦU TIÊN đủ rộng sau khoảng đầu video; không có (lời thoại dày, video quá ngắn) thì None.
    Mỗi dòng nói được chiếm tới `bắt đầu + độ dài * DOC_TRAN_TOI_DA` (giọng được tràn sang khoảng lặng), nên câu ghi công không chồng lên và không làm dòng nào bị tăng tốc."""
    dong = dong_ghi_cong(ten)
    if not dong or len(cues) != len(texts) or tong <= 0:
        return None
    can = max(GHI_CONG_TOI_THIEU_GIAY, len(dong) / GHI_CONG_CHU_MOI_GIAY + 1.0)
    chua = can + 2 * GHI_CONG_LE_GIAY
    ban = sorted((float(c[0]), float(c[0]) + max(float(c[1]), 0.3) * DOC_TRAN_TOI_DA)
                 for c, t in zip(cues, texts) if noi_duoc is None or noi_duoc(t))
    con_tro = min(GHI_CONG_BO_DAU_GIAY, tong * GHI_CONG_BO_DAU_TI_LE) if tu is None else float(tu)   # `tu`: tìm từ mốc này (lần đọc sau của `tim_cac_cho_ghi_cong`)
    cho = None
    for b0, b1 in ban:
        if b1 <= con_tro:
            continue
        if b0 - con_tro >= chua:
            cho = con_tro + GHI_CONG_LE_GIAY
            break
        con_tro = max(con_tro, b1)
    if cho is None and tong - con_tro >= chua:
        cho = con_tro + GHI_CONG_LE_GIAY
    if cho is None:
        return None
    vi_tri = sum(1 for c in cues if float(c[0]) <= cho)
    return vi_tri, round(cho, 3), round(can, 3)


def render_overlay(cues: list, style, width: int, height: int, out_dir: Path, start: float = 0.0, length=None, dai=None):
    """Vẽ phụ đề thành ảnh và trả đường dẫn file danh sách concat (ffmpeg: -f concat -safe 0 -i <file>).
    cues: [[bắt đầu, độ dài, chữ], ...] tính theo giây của video nguồn; start/length: đoạn được cắt.
    dai: hàm (bắt đầu, kết thúc) -> (trên, dưới) tỉ lệ chiều cao; có thì mỗi dòng nằm giữa dải đó (đè `style.position`/`margin`),
    dùng để phụ đề mới trùng đúng chỗ phụ đề gốc bị che (`che_phu_de.dai_dat_phu_de`).
    Trả (list_path, số dòng) hoặc (None, 0) nếu không có dòng nào nằm trong đoạn."""
    from PIL import Image, ImageDraw, ImageFont

    width, height = max(int(width), 16), max(int(height), 16)
    px = max(10, round(min(width, height) * style.size / 100))

    items = []
    for cue in cues[:MAX_CUES]:
        try:
            s, d, text = float(cue[0]) - start, max(float(cue[1]), 1.0), str(cue[2]).strip()
        except (TypeError, ValueError, IndexError):
            continue
        e = s + d
        if not text or e <= 0 or (length is not None and s >= length):
            continue
        s = max(s, 0.0)
        if length is not None:
            e = min(e, length)
        if e > s:
            items.append([s, e, text])
    items.sort(key=lambda c: c[0])
    for a, b in zip(items, items[1:]):          # dòng chồng nhau: cắt dòng trước cho đến khi dòng sau bắt đầu
        if a[1] > b[0]:
            a[1] = b[0]
    items = [c for c in items if c[1] - c[0] > 0.02]
    if not items:
        return None, 0

    # chọn font theo chữ của CẢ video (không theo từng dòng) để mọi dòng cùng một kiểu chữ
    path, fake_bold = font_path_cho_chu(style.font, style.bold, "".join(c[2] for c in items))
    if not path:
        raise RuntimeError("Không tìm thấy font để vẽ phụ đề.")
    font = ImageFont.truetype(path, px)
    stroke = round(px * style.outline * 0.04)
    if fake_bold:
        stroke = max(stroke, 1)
    fill, edge = _rgb(style.color), _rgb(style.outline_color)
    box_rgba = (*_rgb(style.box_color), round(min(max(style.box_opacity, 0), 1) * 255))
    pad = round(px * 0.35)
    max_w = int(width * 0.9) - (2 * pad if style.box else 0)

    out_dir.mkdir(parents=True, exist_ok=True)
    gap = out_dir / "gap.png"
    Image.new("RGBA", (width, height), (0, 0, 0, 0)).save(gap, compress_level=1)
    lines_out = ["ffconcat version 1.0"]
    t = 0.0
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    ascent, descent = font.getmetrics()
    line_h = ascent + descent + stroke
    margin = round(height * style.margin / 100)
    for n, (s, e, text) in enumerate(items):
        if s > t + 0.001:
            lines_out += ["file gap.png", f"duration {s - t:.3f}"]
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        lines = _wrap(probe, text, font, max_w, stroke)
        block_h = line_h * len(lines)
        if dai is not None:
            tren, duoi = dai(s + start, e + start)
            y0 = round((tren + duoi) / 2 * height - block_h / 2)
        elif style.position == "top":
            y0 = margin
        elif style.position == "middle":
            y0 = (height - block_h) // 2
        else:
            y0 = height - margin - block_h
        y0 = max(0, min(y0, height - block_h))
        if style.box:
            bw = max(probe.textlength(ln, font=font) for ln in lines) + 2 * pad
            x0 = (width - bw) / 2
            draw.rounded_rectangle([x0, y0 - pad // 2, x0 + bw, y0 + block_h + pad // 2], radius=round(px * 0.25), fill=box_rgba)
        for i, ln in enumerate(lines):
            w = probe.textlength(ln, font=font)
            draw.text(((width - w) / 2, y0 + i * line_h), ln, font=font, fill=fill,
                      stroke_width=stroke, stroke_fill=edge)
        name = f"c{n:04d}.png"
        img.save(out_dir / name, compress_level=1)
        lines_out += [f"file {name}", f"duration {e - s:.3f}"]
        t = e
    if length is not None and length > t + 0.001:
        lines_out += ["file gap.png", f"duration {length - t:.3f}"]
    lines_out.append("file gap.png" if length is not None and length > t + 0.001 else f"file c{len(items) - 1:04d}.png")
    lst = out_dir / "subs.ffconcat"
    lst.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
    return lst, len(items)
