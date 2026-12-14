"""Kiểm ổ đĩa của AutoReup còn rác gì không (14/12/2026). CHỈ ĐỌC, không xoá gì; chạy được cả khi server đang chạy hoặc đã tắt.

    .venv\\Scripts\\python.exe tools\\kiem_rac.py   # báo cáo (trong thư mục autoreup; Python nào cũng được, không cần thư viện ngoài)
    python tools/kiem_rac.py --nguong 5      # chỉ coi là có vấn đề khi rác từ 5 GB (mặc định 1 GB)
    python tools/kiem_rac.py --json          # cho script khác đọc

Mã thoát: 0 = ổn, 1 = rác vượt ngưỡng hoặc có file xoá hụt lâu chưa xoá lại được, 2 = không đọc được dữ liệu.

Sáu nhóm, mỗi nhóm là một cách rác từng sinh ra:
1. File sót: nằm trong thư mục Kho mà không video nào dùng. CÓ THỂ là thành phẩm chưa đăng: kiểm rồi tự xoá ở Kho → Dọn dẹp.
2. File xoá hụt: Kho đã cho xoá nhưng file đang mở; server tự xoá lại mỗi 10 phút. Còn mãi nghĩa là có chương trình giữ file.
3. Tác vụ tạm dừng: không bao giờ tự dọn vì có thể chạy tiếp.
4. Thư mục tạm quá 48 giờ: server tự dọn mỗi giờ; còn nhiều nghĩa là việc dọn không chạy.
5. File tải lên chỉ còn là hard link của nhau: không tự dọn.
6. Thùng rác (`data/thung-rac`) chưa đổ được: mỗi đợt dọn tự đổ, server đổ lại mỗi 10 phút. Còn mãi nghĩa là có chương trình giữ file.

Dùng đúng luật của server (`backend/kho_video/services/rac_kho.py`) nên hai bên không lệch nhau."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import time

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC))

from backend.kho_video.services import rac_kho  # noqa: E402  (module chỉ dùng thư viện chuẩn)
from backend.shared.tac_vu import thung_rac  # noqa: E402

GB = 1024 ** 3
MA = re.compile(r"^[0-9a-f]{12}$")
THU_MUC_DU_LIEU = Path(os.environ.get("DATA_DIR") or GOC / "data")
HUT_QUA_LAU = 24 * 3600              # giây: file xoá hụt mà quá chừng này vẫn chưa xoá lại được
TAM_QUA_HAN = 48 * 3600


def doc_chi_muc(db_file: Path) -> list:
    """Các mục của chỉ mục Kho, mở SQLite ở chế độ CHỈ ĐỌC (không tạo file, không ghi)."""
    db = sqlite3.connect(f"{db_file.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
    try:
        return [json.loads(j) for (j,) in db.execute("SELECT j FROM ban_ghi WHERE nut = 'kho_chi_muc'")]
    finally:
        db.close()


def _cac_tep(d: Path):
    for goc, _con, ten in os.walk(d):
        for t in ten:
            p = Path(goc) / t
            try:
                yield p, p.stat()
            except OSError:
                continue


def tac_vu_tam_dung(jobs: Path) -> list:
    ra = []
    for d in jobs.iterdir() if jobs.is_dir() else []:
        try:
            tv = json.loads((d / "job.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(tv, dict) and tv.get("status") == "paused":
            ra.append({"ma": d.name, "ten": str(tv.get("name") or ""), "bytes": sum(tt.st_size for _p, tt in _cac_tep(d)), "tao_luc": tv.get("created")})
    return sorted(ra, key=lambda x: -x["bytes"])


def thu_muc_tam(tam: Path, bay_gio: float) -> list:
    ra = []
    for d in tam.iterdir() if tam.is_dir() else []:
        if d.is_dir() and MA.match(d.name):
            tep = [tt for _p, tt in _cac_tep(d)]
            if bay_gio - max([d.stat().st_mtime, *(tt.st_mtime for tt in tep)]) > TAM_QUA_HAN:
                ra.append({"ma": d.name, "bytes": sum(tt.st_size for tt in tep)})
    return ra


def tai_len_ke_nhau(tai_len: Path) -> list:
    """File tải lên mà MỌI hard link đều nằm trong thư mục tải lên: bản gốc đã mất, chúng giữ chỗ lẫn nhau."""
    nhom: dict = {}
    for p, tt in _cac_tep(tai_len):
        if tt.st_nlink > 1:
            nhom.setdefault((tt.st_dev, tt.st_ino), []).append((p.name, tt))
    return [{"tep": [t for t, _ in ds], "bytes": ds[0][1].st_size} for ds in nhom.values() if len(ds) >= ds[0][1].st_nlink]


def kiem(du_lieu: Path, kho: Path, bien_tap: Path, db_file: Path, bay_gio: float | None = None) -> dict:
    bay_gio = time.time() if bay_gio is None else bay_gio
    muc = doc_chi_muc(db_file)
    if not muc:                      # chỉ mục trống thì MỌI file đều thành "file sót": báo lỗi còn hơn gợi ý xoá cả Kho
        raise ValueError("chỉ mục Kho trống, không kết luận được file nào là rác")
    so_rac, byte_rac = thung_rac.dung_luong(du_lieu / "thung-rac")
    return {"luc": bay_gio, "con_trong": shutil.disk_usage(du_lieu).free, "so_muc": len(muc), "file_sot": rac_kho.quet(kho, muc, bay_gio),
            "xoa_hut": [{"tep": r, **(g if isinstance(g, dict) else {})} for r, g in rac_kho.doc_so(kho).items()],
            "tam_dung": tac_vu_tam_dung(bien_tap / "jobs"), "tam": thu_muc_tam(bien_tap / "tmp", bay_gio),
            "tai_len": tai_len_ke_nhau(bien_tap / "uploads"), "thung_rac": {"so": so_rac, "bytes": byte_rac}}


def co_van_de(kq: dict, nguong_gb: float) -> bool:
    rac = sum(x["bytes"] for nhom in ("file_sot", "tam", "tai_len") for x in kq[nhom]) + kq["thung_rac"]["bytes"]
    return rac >= nguong_gb * GB or any(kq["luc"] - (x.get("luc") or kq["luc"]) > HUT_QUA_LAU for x in kq["xoa_hut"])


def _gb(n: float) -> str:
    return f"{n / GB:.2f} GB"


def in_bao_cao(kq: dict, nguong_gb: float) -> None:
    def tieu_de(so, ten, ds):
        print(f"\n{so}. {ten}: " + (f"{len(ds)} mục, {_gb(sum(x.get('bytes') or 0 for x in ds))}" if ds else "không có"))

    print(f"Ổ đĩa còn trống {_gb(kq['con_trong'])} · Kho có {kq['so_muc']} mục")
    tieu_de(1, "File sót (có thể là thành phẩm CHƯA ĐĂNG, kiểm trước khi xoá)", kq["file_sot"])
    for x in kq["file_sot"]:
        ghi_chu = (f"  [Kho ghi: {x['video']['ly_do'] or 'đã dọn'}]" if x["video"] else "") + ("" if x["giai_phong"] else "  [còn bản khác, xoá chưa lấy lại chỗ]")
        print(f"   {_gb(x['bytes']):>9}  {time.strftime('%d/%m/%Y', time.localtime(x['sua_luc']))}  {x['tep']}{ghi_chu}")
    print(f"\n2. File xoá hụt đang chờ xoá lại: {len(kq['xoa_hut']) or 'không có'}")
    for x in kq["xoa_hut"]:
        print(f"   thử {x.get('thu', 0)} lần  {x['tep']}  ({x.get('loi', '')})")
    tieu_de(3, "Tác vụ tạm dừng", kq["tam_dung"])
    for x in kq["tam_dung"]:
        print(f"   {_gb(x['bytes']):>9}  {x['ma']}  {x['ten'][:80]}")
    tieu_de(4, "Thư mục tạm quá 48 giờ", kq["tam"])
    tieu_de(5, "File tải lên chỉ còn là hard link của nhau", kq["tai_len"])
    tr = kq["thung_rac"]
    print("\n6. Thùng rác chưa đổ được: " + (f"{tr['so']} mục, {_gb(tr['bytes'])}" if tr["so"] else "không có"))
    print("\n" + (f"CÓ VẤN ĐỀ: rác từ {nguong_gb:g} GB trở lên, hoặc có file xoá hụt quá 24 giờ." if co_van_de(kq, nguong_gb) else "ỔN."))


def main(doi_so: list | None = None) -> int:
    p = argparse.ArgumentParser(description="Kiểm ổ đĩa của AutoReup còn rác gì không (chỉ đọc, không xoá).")
    p.add_argument("--nguong", type=float, default=1.0, help="số GB rác từ đó coi là có vấn đề (mặc định 1)")
    p.add_argument("--json", action="store_true", help="in JSON")
    a = p.parse_args(doi_so)
    for luong in (sys.stdout, sys.stderr):
        if hasattr(luong, "reconfigure"):
            luong.reconfigure(encoding="utf-8", errors="replace")      # cửa sổ lệnh Windows mặc định không in được tiếng Việt
    kho = Path(os.environ.get("LIBRARY_DIR") or THU_MUC_DU_LIEU / "library")
    bien_tap = Path(os.environ.get("EDIT_DIR") or THU_MUC_DU_LIEU / "edit")
    db_file = Path(os.environ.get("AUTOREUP_DB") or THU_MUC_DU_LIEU / "autoreup.db")
    try:
        kq = kiem(THU_MUC_DU_LIEU, kho, bien_tap, db_file)
    except (OSError, ValueError, sqlite3.Error) as e:
        print(f"Không kiểm được: {e}", file=sys.stderr)
        return 2
    print(json.dumps(kq, ensure_ascii=False, indent=1)) if a.json else in_bao_cao(kq, a.nguong)
    return 1 if co_van_de(kq, a.nguong) else 0


if __name__ == "__main__":
    sys.exit(main())
