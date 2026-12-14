"""Chạy `rac_kho` trên Kho thật (14/12/2026): luồng nền xoá lại file xoá hụt, dò file sót cho "Cần chú ý" và trang Kho → Dọn dẹp.

File sót chỉ bị xoá khi người dùng chọn từng file (`xoa`); luồng nền KHÔNG BAO GIỜ xoá chúng vì có thể là thành phẩm chưa đăng."""

import os
import threading
import time

from backend.kho_video.services import kho, rac_kho
from backend.shared.tac_vu import thung_rac

NHIP = 600                          # giây giữa hai lần xoá lại file xoá hụt
NHIP_QUET = 6 * 3600                # giây giữa hai lần dò file sót (duyệt cả thư mục Kho)
LAN_DAU = 150                       # sau khi server khởi động: không tranh ổ đĩa với lúc nạp

_lan_quet: dict = {}


def quet_ngay() -> dict:
    """Dò file sót và nhớ lại cho `lan_quet`. Trả {"luc", "tep": [...], "bytes", "giai_phong", "cho_xoa"} (`cho_xoa` = số mục trong sổ xoá lại)."""
    tep = rac_kho.quet(kho.LIBRARY_DIR, kho.list_items())
    kq = {"luc": time.time(), "tep": tep, "bytes": sum(t["bytes"] for t in tep), "giai_phong": sum(t["giai_phong"] for t in tep),
          "cho_xoa": len(rac_kho.doc_so(kho.LIBRARY_DIR))}
    _lan_quet.clear()
    _lan_quet.update(kq)
    return kq


def lan_quet() -> dict:
    """Kết quả lần dò gần nhất (rỗng nếu chưa dò từ lúc server khởi động); đọc nhanh, không duyệt thư mục."""
    return dict(_lan_quet)


def xoa(cac_tep: list) -> dict:
    """Xoá các file sót người dùng đã chọn. Máy chủ dò LẠI rồi mới xoá: chỉ nhận đường dẫn đang là file sót, nên file của video trong Kho hay đường dẫn ngoài
    Kho đều bị bỏ qua. Trả {"xoa", "giai_phong", "bo_qua": [{"tep", "ly_do"}]}."""
    hien = {t["tep"] for t in quet_ngay()["tep"]}
    n, giai, bo_qua = 0, 0, []
    for tep in dict.fromkeys(cac_tep):
        if tep not in hien:
            bo_qua.append({"tep": tep, "ly_do": "Không còn là file sót (đã xoá, hoặc đang có video dùng)."})
            continue
        p = kho.LIBRARY_DIR / tep
        giai += rac_kho.xoa_tep(kho.LIBRARY_DIR, p)
        if p.exists():
            bo_qua.append({"tep": tep, "ly_do": "File đang được chương trình khác mở: AutoReup sẽ tự xoá lại sau."})
            continue
        n += 1
        kho._prune_empty_dirs(p.parent)
    thung_rac.do()
    quet_ngay()
    return {"xoa": n, "giai_phong": giai, "bo_qua": bo_qua}


def start() -> None:
    """Luồng nền, tắt bằng `DON_RAC_KHO=0`."""
    if not kho.LIBRARY_ENABLED or os.environ.get("DON_RAC_KHO", "1") == "0":
        return

    def vong() -> None:
        time.sleep(LAN_DAU)
        while True:
            try:
                thung_rac.do()                           # phần đợt dọn trước chưa xoá được
                kq = rac_kho.thu_lai(kho.LIBRARY_DIR, kho.list_items())
                if kq["xoa"] or time.time() - (_lan_quet.get("luc") or 0) >= NHIP_QUET:
                    quet_ngay()
            except Exception:                            # một lần lỗi không được làm chết luồng
                pass
            time.sleep(NHIP)

    threading.Thread(target=vong, name="don-rac-kho", daemon=True).start()
