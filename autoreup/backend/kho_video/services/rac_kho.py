"""File rác của Kho (14/12/2026): sổ file xoá không được để xoá lại, và dò file nằm trong thư mục Kho mà không video nào dùng ("file sót").

Vì sao có: trên Windows, file đang được chương trình khác mở thì `unlink` báo lỗi. Các hàm xoá của Kho từng nuốt lỗi đó rồi vẫn gỡ hồ sơ, nên file nằm lại
mãi mà không nơi nào biết (đo trên máy người dùng: 18 file, 30 GB). Nay mọi lần xoá hụt được ghi vào sổ `<kho>/.cho-xoa.json` và `don_rac` xoá lại.

Hai loại KHÁC NHAU, đừng gộp:
- File trong sổ: Kho ĐÃ quyết định xoá (người dùng bấm, hoặc việc dọn đã kiểm bài đăng), chỉ là xoá hụt. Tự xoá lại được.
- File sót: không rõ từ đâu ra, có thể là thành phẩm CHƯA ĐĂNG. Chỉ liệt kê; KHÔNG BAO GIỜ tự xoá (người dùng chốt: "đã làm xong nhưng chưa đăng thì không
  được xóa").

Module chỉ dùng thư viện chuẩn và nhận thư mục Kho + danh sách mục qua tham số: `kho` gọi được (không vòng lặp import) và `tools/kiem_rac.py` dùng lại đúng
luật này khi server không chạy."""

import json
import logging
import os
from pathlib import Path
import shutil
import threading
import time

from backend.shared.tac_vu import thung_rac

TEN_SO = ".cho-xoa.json"
TUOI_TOI_THIEU = 24 * 3600          # giây: file mới hơn có thể đang tải / đang dựng, chưa kịp ghi vào chỉ mục
CO_TOI_THIEU = 1024 * 1024          # byte: bỏ qua ảnh bìa, lời gốc, phụ đề... (hồ sơ đã dọn vẫn giữ ảnh bìa có chủ đích)
DUOI_MEDIA = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".flv", ".m4a", ".mp3", ".aac", ".opus", ".ogg", ".flac", ".wav", ".part"}

_khoa_so = threading.Lock()
_log = logging.getLogger(__name__)


def _chuan(rel: str) -> str:
    """Đường dẫn tương đối để so khớp: Windows không phân biệt hoa thường."""
    return str(rel).replace("\\", "/").strip("/").casefold()


def _rel(goc: Path, p: Path) -> str | None:
    try:
        return Path(p).resolve().relative_to(Path(goc).resolve()).as_posix()
    except (ValueError, OSError):
        return None


def doc_so(goc: Path) -> dict:
    """{đường dẫn tương đối: {"luc", "thu", "loi", "dau"}}; sổ thiếu hoặc hỏng thì coi như trống."""
    try:
        so = json.loads((Path(goc) / TEN_SO).read_text(encoding="utf-8"))
        return so if isinstance(so, dict) else {}
    except (OSError, ValueError):
        return {}


def _ghi_so(goc: Path, so: dict) -> None:
    tep = Path(goc) / TEN_SO
    if not so:
        tep.unlink(missing_ok=True)
        return
    tam = tep.with_name(TEN_SO + ".tmp")
    tam.write_text(json.dumps(so, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tam, tep)


def _dau(p: Path) -> list | None:
    """Dấu nhận ra đúng file cũ (cỡ, lúc sửa). Thư mục và file không đọc được thì None."""
    try:
        tt = p.stat()
        return None if p.is_dir() else [tt.st_size, tt.st_mtime_ns]
    except OSError:
        return None


def _ghi_hut(goc: Path, p: Path, loi: Exception | str) -> None:
    """Ghi một lần xoá hụt vào sổ. Không ném lỗi: sổ hỏng không được làm hỏng việc dọn."""
    rel = _rel(goc, p)
    if not rel:
        return
    _log.warning("Kho: chưa xoá được %s (%s), sẽ thử lại", rel, loi)
    try:
        with _khoa_so:
            so = doc_so(goc)
            cu = so.get(rel) or {}
            so[rel] = {"luc": cu.get("luc") or time.time(), "thu": int(cu.get("thu") or 0) + 1, "loi": str(loi)[:200], "dau": _dau(p)}
            _ghi_so(goc, so)
    except OSError as e:
        _log.warning("Kho: không ghi được sổ chờ xoá (%s)", e)


def xoa_tep(goc: Path, p: Path | None) -> int:
    """Bỏ một file vào thùng rác (`thung_rac`; nơi gọi `do` khi hết đợt), trả số byte THẬT được giải phóng. File còn hard link khác (thành phẩm và `out.mp4` của tác vụ) thì xoá tên này chưa lấy lại chỗ nên trả 0.
    Xoá hụt (file đang mở) thì ghi vào sổ để `thu_lai` và trả 0."""
    if p is None:
        return 0
    try:
        tt = p.stat()
        if not thung_rac.bo(p):
            p.unlink()
        return tt.st_size if tt.st_nlink <= 1 else 0
    except FileNotFoundError:
        return 0
    except OSError as e:
        _ghi_hut(goc, p, e)
        return 0


def xoa_cay(goc: Path, d: Path | None) -> int:
    """Xoá cả thư mục bản tiếng (`<tiêu đề>.voice/`), trả số byte thật được giải phóng; còn file nào chưa xoá được thì ghi cả thư mục vào sổ."""
    if d is None or not d.is_dir():
        return 0
    tong = _bo_cay(d)
    if d.exists():
        _ghi_hut(goc, d, "còn file đang mở trong thư mục")
    return tong


def _bo_cay(d: Path) -> int:
    """Chuyển cả thư mục vào thùng rác một lần; có file đang mở thì bỏ từng file được file nào hay file đó."""
    tong = 0
    for f in d.rglob("*"):
        try:
            tt = f.stat()
            tong += tt.st_size if f.is_file() and tt.st_nlink <= 1 else 0
        except OSError:
            continue
    if thung_rac.bo(d):
        return tong
    tong = sum(xoa_tep_im(f) for f in list(d.rglob("*")) if f.is_file())
    shutil.rmtree(d, ignore_errors=True)
    return tong


def xoa_tep_im(p: Path) -> int:
    """Như `xoa_tep` nhưng không ghi sổ (file nằm trong thư mục được ghi sổ cả cụm)."""
    try:
        tt = p.stat()
        if not thung_rac.bo(p):
            p.unlink()
        return tt.st_size if tt.st_nlink <= 1 else 0
    except OSError:
        return 0


def dang_dung(cac_muc: list) -> set:
    """Đường dẫn (đã `_chuan`) mà chỉ mục còn dùng. Mục đã dọn (`archived`) chỉ còn giữ ảnh bìa, lời gốc...: `rel` / `audio_rel` của nó là file đã cho xoá."""
    ra = set()
    for m in cac_muc:
        for khoa, rel in m.items():
            if khoa != "rel" and not khoa.endswith("_rel"):
                continue
            if not isinstance(rel, str) or not rel or (m.get("archived") and khoa in ("rel", "audio_rel")):
                continue
            ra.add(_chuan(rel))
    return ra


def _duoc_dung(rel: str, dung: set) -> bool:
    """`rel` hoặc một thư mục cha của nó (thư mục bản tiếng) đang được chỉ mục dùng."""
    phan = _chuan(rel).split("/")
    return any("/".join(phan[:k]) in dung for k in range(1, len(phan) + 1))


def thu_lai(goc: Path, cac_muc: list) -> dict:
    """Xoá lại các file trong sổ. Đường dẫn nay lại có video dùng, hoặc nay là FILE KHÁC (video mới vừa ghi vào đúng tên cũ mà chưa kịp vào chỉ mục) thì bỏ
    khỏi sổ, KHÔNG xoá. Trả {"xoa", "giai_phong", "con"}."""
    goc = Path(goc)
    dung = dang_dung(cac_muc)
    xoa = giai = 0
    with _khoa_so:
        so = doc_so(goc)
        if not so:
            return {"xoa": 0, "giai_phong": 0, "con": 0}
        con = {}
        for rel, ghi in so.items():
            ghi = ghi if isinstance(ghi, dict) else {}
            p = goc / rel
            if _rel(goc, p) is None or _rel(goc, p) == "." or _duoc_dung(rel, dung) or not p.exists():
                continue                                   # sổ bị sửa tay trỏ ra ngoài kho, file đã có chủ, hoặc đã mất: bỏ khỏi sổ
            if p.is_dir():
                luc = ghi.get("luc") or 0
                tep = [f for f in p.rglob("*") if f.is_file()]
                if any(f.stat().st_mtime > luc for f in tep if f.exists()):
                    continue                               # thư mục bản tiếng đã có file mới: của video khác
                giai += _bo_cay(p)
            elif _dau(p) != ghi.get("dau"):
                continue                                   # đã là file khác
            else:
                giai += xoa_tep_im(p)
            if p.exists():
                con[rel] = {**ghi, "thu": int(ghi.get("thu") or 0) + 1}
            else:
                xoa += 1
        _ghi_so(goc, con)
    thung_rac.do()
    return {"xoa": xoa, "giai_phong": giai, "con": len(con)}


def quet(goc: Path, cac_muc: list, bay_gio: float | None = None, tuoi: float = TUOI_TOI_THIEU) -> list:
    """File hình / tiếng trong Kho mà không video nào dùng, lớn trước. CHỈ ĐỌC. Mỗi dòng: {"tep" (đường dẫn tương đối), "bytes", "giai_phong" (0 khi còn hard
    link khác), "sua_luc", "cho_xoa" (đã nằm trong sổ xoá lại), "video" ({"id", "title", "ly_do"} của mục đã dọn từng giữ file này, hoặc None)}."""
    goc = Path(goc)
    bay_gio = time.time() if bay_gio is None else bay_gio
    dung = dang_dung(cac_muc)
    so = {_chuan(r) for r in doc_so(goc)}
    da_don = {}
    for m in cac_muc:
        if m.get("archived"):
            ly_do = m["archived"].get("reason") if isinstance(m["archived"], dict) else ""
            for khoa in ("rel", "audio_rel"):
                if m.get(khoa):
                    da_don[_chuan(m[khoa])] = {"id": m.get("id"), "title": m.get("title") or "", "ly_do": ly_do or ""}
    ra = []
    for thu_muc, _con, cac_tep in os.walk(goc):
        for ten in cac_tep:
            p = Path(thu_muc) / ten
            if p.suffix.lower() not in DUOI_MEDIA:
                continue
            rel = p.relative_to(goc).as_posix()
            if _duoc_dung(rel, dung):
                continue
            try:
                tt = p.stat()
            except OSError:
                continue
            if tt.st_size < CO_TOI_THIEU or bay_gio - tt.st_mtime < tuoi:
                continue
            ra.append({"tep": rel, "bytes": tt.st_size, "giai_phong": tt.st_size if tt.st_nlink <= 1 else 0, "sua_luc": tt.st_mtime,
                       "cho_xoa": _duoc_dung(rel, so), "video": da_don.get(_chuan(rel))})
    ra.sort(key=lambda x: (-x["bytes"], x["tep"]))
    return ra
