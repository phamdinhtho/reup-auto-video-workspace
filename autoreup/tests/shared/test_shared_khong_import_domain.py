"""Canh quy ước kiến trúc: `shared/` và `database/` là hạ tầng nên KHÔNG được import domain nghiệp vụ (ai, dung_video, giong_noi, he_thong,
kho_video, noi_dung, phu_de, tai_ve, tang, tu_dong_hoa). Chiều phụ thuộc là domain -> shared/database; thứ chỉ domain biết thì domain
đăng ký vào hạ tầng (xem `co_so_tac_vu.dang_ky_*`). Quét cả import nằm trong hàm. Trước 14/11/2026 còn sáu chỗ vi phạm (co_so_tac_vu,
trinh_duyet_chung)."""

import ast
from pathlib import Path
import unittest
from unittest import mock

GOC = Path(__file__).resolve().parents[2]
BACKEND = GOC / "backend"


def cac_domain() -> list:
    """Thư mục con của backend/ có routes/ hoặc services/ là một domain nghiệp vụ."""
    return sorted(p.name for p in BACKEND.iterdir() if p.is_dir() and ((p / "routes").is_dir() or (p / "services").is_dir()))


def import_domain(duong_dan: Path, domain: list) -> list:
    """[(số dòng, tên module)] các import trỏ vào một domain trong file."""
    cay = ast.parse(duong_dan.read_text(encoding="utf-8"))
    ket_qua = []
    for n in ast.walk(cay):
        if isinstance(n, ast.ImportFrom) and n.module:
            ten = [n.module] if n.module != "backend" else [f"backend.{a.name}" for a in n.names]
        elif isinstance(n, ast.Import):
            ten = [a.name for a in n.names]
        else:
            continue
        for t in ten:
            p = t.split(".")
            if len(p) >= 2 and p[0] == "backend" and p[1] in domain:
                ket_qua.append((n.lineno, t))
    return ket_qua


class KienTrucHaTangTest(unittest.TestCase):
    def test_nhan_ra_cac_domain(self):
        d = cac_domain()
        self.assertGreaterEqual(len(d), 10)
        for ten in ("tai_ve", "kho_video", "ai", "tang"):
            self.assertIn(ten, d)
        self.assertNotIn("shared", d)
        self.assertNotIn("database", d)

    def test_bo_do_biet_import_domain(self):
        tam = Path(self.id() + ".py")
        mau = "import json\nfrom backend.tai_ve.services import ma_tai\n\ndef f():\n    from backend.kho_video.services import kho\n    import backend.ai.services.dich\n"
        with mock.patch.object(Path, "read_text", return_value=mau):
            ket_qua = import_domain(tam, cac_domain())
        self.assertEqual([t for _, t in ket_qua], ["backend.tai_ve.services", "backend.kho_video.services", "backend.ai.services.dich"])

    def test_shared_va_database_khong_import_domain(self):
        domain = cac_domain()
        vi_pham = []
        for thu_muc in ("shared", "database"):
            for f in sorted((BACKEND / thu_muc).rglob("*.py")):
                for dong, ten in import_domain(f, domain):
                    vi_pham.append(f"{f.relative_to(GOC).as_posix()}:{dong} import {ten}")
        self.assertEqual(vi_pham, [], "shared/ và database/ không được import domain nghiệp vụ; hãy để domain đăng ký vào hạ tầng:\n" + "\n".join(vi_pham))


if __name__ == "__main__":
    unittest.main()
