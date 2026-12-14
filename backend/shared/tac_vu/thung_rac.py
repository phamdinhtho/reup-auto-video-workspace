"""Thùng rác `data/thung-rac/` (14/12/2026, người dùng: "tạo 1 folder thùng rác trong data để đưa các file dọn dẹp vào đó sau mỗi đợt là xóa").

Mỗi đợt dọn: `bo` CHUYỂN từng file / thư mục vào thùng (đổi tên trong cùng ổ đĩa nên tức thì, không chép), hết đợt thì `do` xoá sạch thùng. Nhờ vậy thứ
đã dọn mà chưa xoá được (chương trình khác mở, server tắt giữa đợt) nằm ở ĐÚNG MỘT chỗ chứ không rải trong Kho và thư mục tác vụ; `don_rac` đổ lại
mỗi 10 phút. Đây KHÔNG phải nơi khôi phục: đừng cất gì vào đây.

Chỉ dùng thư viện chuẩn (`rac_kho` và `tools/kiem_rac.py` nhập module này)."""

import os
from pathlib import Path
import shutil
import uuid

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

THUNG = THU_MUC_DU_LIEU / "thung-rac"


def bo(p: Path) -> bool:
    """Chuyển một file / thư mục vào thùng. False khi không chuyển được (đang mở, khác ổ đĩa, không có): nơi gọi tự xoá tại chỗ như trước."""
    p = Path(p)
    try:
        THUNG.mkdir(parents=True, exist_ok=True)
        ten = p.name if len(p.name) <= 80 else p.stem[:60] + p.suffix[:12]
        os.replace(p, THUNG / f"{uuid.uuid4().hex[:8]}-{ten}")      # mã ngẫu nhiên: hai file trùng tên không đè nhau
        return True
    except OSError:
        return False


def do() -> int:
    """Đổ thùng rác: xoá mọi thứ trong thùng. Trả số mục CHƯA xoá được (lần đổ sau thử lại)."""
    try:
        cac_muc = list(THUNG.iterdir())
    except OSError:
        return 0
    con = 0
    for p in cac_muc:
        try:
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
        except OSError:
            pass
        con += p.exists()
    return con


def dung_luong(thung: Path | None = None) -> tuple:
    """(số mục, số byte) đang nằm trong thùng."""
    thung = THUNG if thung is None else thung
    if not thung.is_dir():
        return 0, 0
    tong = 0
    for f in thung.rglob("*"):
        try:
            tong += f.stat().st_size if f.is_file() else 0
        except OSError:
            continue
    return sum(1 for _ in thung.iterdir()), tong
