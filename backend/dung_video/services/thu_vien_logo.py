"""Thư viện LOGO cho chỉnh sửa tự động: tải logo lên một lần, mỗi quy trình chọn logo riêng của nó (`AutoEditLogo.file`).

Logo lưu theo MÃ NỘI DUNG (`data/logo/thu_vien/<sha1 16 ký tự>.png`) nên: tải cùng một ảnh hai lần chỉ có một bản; quy trình đổi sang logo khác thì mã trong tuỳ chọn
đổi theo (chữ ký công đoạn "edit" đổi, video được chỉnh sửa lại với logo mới); không phụ thuộc đường dẫn. Ảnh được kiểm là ảnh thật bằng Pillow, tự động cắt thành hình
tròn (crop vuông ở tâm, mặt nạ tròn siêu mịn khử răng cưa) và đổi sang PNG RGBA (GIỮ nền trong suốt, khác ảnh nền mẫu), thu nhỏ cạnh dài. Logo đang được quy trình dùng
thì không xoá được. Không chọn logo nào = dùng logo mặc định ở tab Chỉnh sửa như trước.
"""

from datetime import datetime
import hashlib
import json
import os
from io import BytesIO
from pathlib import Path
import re

from fastapi import HTTPException

from backend.he_thong.services.co_so_tac_vu import THU_MUC_BIEN_TAP


THU_MUC = THU_MUC_BIEN_TAP.parent / "logo" / "thu_vien"
TOI_DA_BYTE = 10 * 1024 * 1024
CANH_TOI_DA = 1000                                   # logo chỉ chiếm vài phần trăm khung hình, không cần lớn
TOI_DA_LOGO = 60                                     # số logo trong thư viện
_MA = re.compile(r"^[0-9a-f]{16}$")


def _chuan_ma(ma: str) -> str:
    if not _MA.fullmatch(ma or ""):
        raise HTTPException(404, "Không tìm thấy logo")
    return ma


def _doc_chi_muc() -> dict:
    try:
        d = json.loads((THU_MUC / "chi_muc.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _ghi_chi_muc(d: dict) -> None:
    THU_MUC.mkdir(parents=True, exist_ok=True)
    tam = THU_MUC / "chi_muc.json.tmp"
    tam.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tam, THU_MUC / "chi_muc.json")


def duong_dan(ma: str) -> Path | None:
    """Đường dẫn file logo, None khi không có (mã sai dạng cũng là None, không ném lỗi: dùng cho bước chạy)."""
    if not _MA.fullmatch(ma or ""):
        return None
    f = THU_MUC / f"{ma}.png"
    return f if f.is_file() else None


def _thong_tin(ma: str, chi_muc: dict) -> dict | None:
    f = duong_dan(ma)
    if f is None:
        return None
    try:
        from PIL import Image
        with Image.open(f) as im:
            rong, cao = im.size
    except Exception:
        return None
    entry = chi_muc.get(ma) or {}
    return {
        "id": ma,
        "ten": entry.get("ten") or ma,
        "rong": rong,
        "cao": cao,
        "luc": entry.get("luc"),
        "dung_boi": dung_boi(ma),
    }


def danh_sach() -> list:
    """[{id, ten, rong, cao}] mới tải lên đứng trước."""
    chi_muc = _doc_chi_muc()
    ra = [t for t in (_thong_tin(f.stem, chi_muc) for f in THU_MUC.glob("*.png") if _MA.fullmatch(f.stem)) if t]
    ra.sort(key=lambda t: (chi_muc.get(t["id"]) or {}).get("luc", ""), reverse=True)
    return ra


def dung_boi(ma: str) -> list:
    """Tên các quy trình đang chọn logo này."""
    from backend.tu_dong_hoa.services import quy_trinh                     # nhập muộn: tránh vòng nhập
    ra = []
    for w in quy_trinh._load():
        logo = (((w.get("options") or {}).get("auto_edit") or {}).get("logo") or {})
        if logo.get("file") == ma:
            ra.append(w.get("name") or w.get("id") or "")
    return ra


def cat_hinh_tron(im, scale: int = 4):
    """Cắt ảnh thành hình tròn: crop vuông ở tâm theo cạnh nhỏ nhất, tạo mặt nạ tròn siêu mịn (supersampling) khử răng cưa và gán vào kênh alpha."""
    from PIL import Image, ImageChops, ImageDraw
    im = im.convert("RGBA")
    w, h = im.size
    canh = min(w, h)
    trai = (w - canh) // 2
    tren = (h - canh) // 2
    im = im.crop((trai, tren, trai + canh, tren + canh))

    size_high = max(canh * scale, 1)
    mask_high = Image.new("L", (size_high, size_high), 0)
    ImageDraw.Draw(mask_high).ellipse((0, 0, size_high - 1, size_high - 1), fill=255)
    mask = mask_high.resize((canh, canh), Image.Resampling.LANCZOS)

    orig_a = im.split()[3]
    im.putalpha(ImageChops.multiply(orig_a, mask))
    return im


def luu(du_lieu: bytes, ten: str = "") -> dict:
    """Thêm một logo: kiểm là ảnh thật, đổi sang PNG RGBA hình tròn (giữ nền trong suốt), thu nhỏ; ảnh giống hệt đã có thì dùng lại bản cũ."""
    if not du_lieu:
        raise HTTPException(400, "Tệp rỗng.")
    if len(du_lieu) > TOI_DA_BYTE:
        raise HTTPException(413, "Logo quá lớn (tối đa 10 MB).")
    from PIL import Image, ImageOps
    try:
        with Image.open(BytesIO(du_lieu)) as im:
            im.load()
            im = ImageOps.exif_transpose(im).convert("RGBA")
            # Crop vuông ở tâm trước theo cạnh nhỏ nhất để giữ độ nét tối đa
            w, h = im.size
            canh = min(w, h)
            trai = (w - canh) // 2
            tren = (h - canh) // 2
            im = im.crop((trai, tren, trai + canh, tren + canh))
            im.thumbnail((CANH_TOI_DA, CANH_TOI_DA))
            im = cat_hinh_tron(im)
            b = BytesIO()
            im.save(b, "PNG", optimize=True)
    except Exception:
        raise HTTPException(400, "Tệp không phải ảnh hợp lệ (dùng PNG, JPG hoặc WEBP).") from None
    png = b.getvalue()
    ma = hashlib.sha1(png).hexdigest()[:16]
    chi_muc = _doc_chi_muc()
    if duong_dan(ma) is None and len(danh_sach()) >= TOI_DA_LOGO:
        raise HTTPException(409, f"Thư viện đã có {TOI_DA_LOGO} logo, hãy xoá bớt logo không dùng.")
    THU_MUC.mkdir(parents=True, exist_ok=True)
    f = THU_MUC / f"{ma}.png"
    if not f.is_file():
        tam = f.with_suffix(".tmp")
        tam.write_bytes(png)
        os.replace(tam, f)
    ten = " ".join(str(ten or "").replace("\\", "/").rsplit("/", 1)[-1].split())[:80]
    ten = re.sub(r"\.(png|jpe?g|webp)$", "", ten, flags=re.I) or "Logo"
    chi_muc[ma] = {"ten": ten, "luc": datetime.now().isoformat(timespec="seconds")}
    _ghi_chi_muc(chi_muc)
    return _thong_tin(ma, chi_muc)


def xoa(ma: str) -> dict:
    ma = _chuan_ma(ma)
    f = duong_dan(ma)
    if f is None:
        raise HTTPException(404, "Không tìm thấy logo")
    dang_dung = dung_boi(ma)
    if dang_dung:
        raise HTTPException(409, "Logo đang được quy trình dùng: " + ", ".join(dang_dung[:5]) + ". Hãy đổi logo của quy trình đó trước.")
    f.unlink(missing_ok=True)
    chi_muc = _doc_chi_muc()
    if chi_muc.pop(ma, None) is not None:
        _ghi_chi_muc(chi_muc)
    return {"ok": True}
