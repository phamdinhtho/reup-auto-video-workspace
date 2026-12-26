"""/api/edit/jobs/{id}: xem tiến độ và huỷ (dùng chung cho chỉnh sửa, nhận dạng giọng, lồng tiếng)"""

import re
import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.shared.tac_vu import co_so_tac_vu as dich_vu_tac_vu, thung_rac
from backend.giong_noi.services.nhan_dang_giong import MODELS_DIR as THU_MUC_MO_HINH


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/edit/jobs/{ma_tac_vu}")
async def lay_tac_vu(ma_tac_vu: str):
    tac_vu = dich_vu_tac_vu._cac_tac_vu.get(ma_tac_vu)
    if not tac_vu:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    return dich_vu_tac_vu._thong_tin_tac_vu_cong_khai(tac_vu)


@bo_dinh_tuyen.delete("/api/edit/jobs/{ma_tac_vu}")
async def huy_tac_vu(ma_tac_vu: str):
    tac_vu = dich_vu_tac_vu._cac_tac_vu.get(ma_tac_vu)
    if not tac_vu:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    tac_vu["cancel"] = True
    tien_trinh = tac_vu.get("proc")
    if tien_trinh and tien_trinh.poll() is None:
        tien_trinh.terminate()
    return {"ok": True}


def _dung_luong_thu_muc(duong_dan: Path) -> int:
    return sum(tep.stat().st_size for tep in duong_dan.rglob("*") if tep.is_file()) if duong_dan.exists() else 0


TEN_LOAI_TAC_VU = {"dub": "Lồng tiếng", "stt": "Nhận dạng giọng nói", "model": "Tải mô hình", "edit": "Chỉnh sửa"}

THU_MUC_TEP_TAI_LEN = dich_vu_tac_vu.THU_MUC_BIEN_TAP / "uploads"

THU_MUC_LOGO = dich_vu_tac_vu.THU_MUC_BIEN_TAP.parent / "logo"

MA_TEP_TAI_LEN_HOP_LE = re.compile(r"^[0-9a-f]{12}$")

TEN_MO_HINH_HOP_LE = re.compile(r"^ggml-[A-Za-z0-9._-]+\.bin$")


def _cac_mo_hinh():
    return sorted(THU_MUC_MO_HINH.glob("ggml-*.bin")) if THU_MUC_MO_HINH.is_dir() else []


def _cac_logo():
    return sorted(THU_MUC_LOGO.glob("default.*")) if THU_MUC_LOGO.is_dir() else []


def _danh_sach_muc_du_lieu() -> list:
    """Từng mục dữ liệu trên máy: nhóm, mã, nhãn và dung lượng."""
    cac_muc = []
    for tac_vu in list(dich_vu_tac_vu._cac_tac_vu.values()):
        thu_muc = tac_vu.get("dir")
        cac_muc.append({
            "group": "job", "id": tac_vu["id"], "label": tac_vu.get("name") or "",
            "kind": TEN_LOAI_TAC_VU.get(tac_vu.get("kind") or "edit", "Chỉnh sửa"),
            "status": tac_vu["status"], "created": tac_vu.get("created"),
            "size": _dung_luong_thu_muc(Path(thu_muc)) if thu_muc else 0,
        })
    if THU_MUC_TEP_TAI_LEN.is_dir():
        for tep in THU_MUC_TEP_TAI_LEN.iterdir():
            if tep.is_file() and MA_TEP_TAI_LEN_HOP_LE.match(tep.stem):
                thong_tin = tep.stat()
                cac_muc.append({"group": "upload", "id": tep.stem, "label": tep.name, "created": thong_tin.st_mtime, "size": thong_tin.st_size})
    dung_luong_tam = _dung_luong_thu_muc(dich_vu_tac_vu.THU_MUC_BIEN_TAP / "tmp")
    if dung_luong_tam:
        cac_muc.append({"group": "tmp", "id": "all", "label": "File tạm", "size": dung_luong_tam})
    for mo_hinh in _cac_mo_hinh():
        cac_muc.append({"group": "model", "id": mo_hinh.name, "label": mo_hinh.name, "created": mo_hinh.stat().st_mtime, "size": mo_hinh.stat().st_size})
    for tep_logo in _cac_logo():
        cac_muc.append({"group": "logo", "id": tep_logo.name, "label": "Logo mặc định", "created": tep_logo.stat().st_mtime, "size": tep_logo.stat().st_size})
    cac_muc.sort(key=lambda muc: muc["size"], reverse=True)
    return cac_muc


@bo_dinh_tuyen.get("/api/data/usage")
async def lay_tinh_hinh_dung_luong():
    """Dung lượng file do ứng dụng tạo ra (tác vụ, file tải lên) và mô hình nhận dạng giọng nói, kèm danh sách
    từng mục (`entries`) để giao diện cho xoá riêng từng cái. Duyệt cả cây thư mục (đã đo ~6 giây trên máy thật) nên chạy ở
    threadpool: chạy thẳng trong hàm async từng chặn MỌI yêu cầu khác của server suốt thời gian đó (trang Kho bị lag, 20/11/2026)."""
    dich_vu_tac_vu._yeu_cau_bien_tap()
    return await run_in_threadpool(_tinh_dung_luong)


def _tinh_dung_luong() -> dict:
    return {
        "jobs": _dung_luong_thu_muc(dich_vu_tac_vu.THU_MUC_BIEN_TAP / "jobs"),
        "uploads": _dung_luong_thu_muc(THU_MUC_TEP_TAI_LEN),
        "tmp": _dung_luong_thu_muc(dich_vu_tac_vu.THU_MUC_BIEN_TAP / "tmp"),
        "models": _dung_luong_thu_muc(THU_MUC_MO_HINH),
        "logo": sum(tep.stat().st_size for tep in _cac_logo()),
        "job_count": len(dich_vu_tac_vu._cac_tac_vu),
        "running": sum(1 for tac_vu in dich_vu_tac_vu._cac_tac_vu.values() if tac_vu["status"] in ("queued", "running")),
        "entries": _danh_sach_muc_du_lieu(),
    }


@bo_dinh_tuyen.delete("/api/data/items/{nhom}/{ma_muc}")
async def xoa_muc_du_lieu(nhom: str, ma_muc: str):
    """Xoá một mục dữ liệu. Chỉ nhận mã/tên có trong danh sách của /api/data/usage, không nhận đường dẫn tuỳ ý."""
    dich_vu_tac_vu._yeu_cau_bien_tap()
    if nhom == "job":
        tac_vu = dich_vu_tac_vu._cac_tac_vu.get(ma_muc)
        if not tac_vu:
            raise HTTPException(404, "Không tìm thấy tác vụ")
        if tac_vu["status"] in ("queued", "running"):
            tac_vu["cancel"] = True
            tac_vu["purge"] = tac_vu.get("kind") == "dub"
            tien_trinh = tac_vu.get("proc")
            if tien_trinh and tien_trinh.poll() is None:
                tien_trinh.terminate()
            return {"ok": True, "stopped": True}
        dich_vu_tac_vu._xoa_tac_vu(tac_vu)
    elif nhom == "upload":
        if not MA_TEP_TAI_LEN_HOP_LE.match(ma_muc):
            raise HTTPException(400, "Mã file không hợp lệ")
        for tep in THU_MUC_TEP_TAI_LEN.glob(ma_muc + ".*"):
            if not thung_rac.bo(tep):
                tep.unlink(missing_ok=True)
        thung_rac.do()
        with dich_vu_tac_vu._khoa_bien_tap:
            dich_vu_tac_vu._cac_tep_tai_len.pop(ma_muc, None)
    elif nhom == "tmp":
        _bo_thu_muc(dich_vu_tac_vu.THU_MUC_BIEN_TAP / "tmp")
        thung_rac.do()
    elif nhom == "model":
        if not TEN_MO_HINH_HOP_LE.match(ma_muc):
            raise HTTPException(400, "Tên mô hình không hợp lệ")
        (THU_MUC_MO_HINH / ma_muc).unlink(missing_ok=True)
    elif nhom == "logo":
        for tep_logo in _cac_logo():
            tep_logo.unlink(missing_ok=True)
    else:
        raise HTTPException(404, "Nhóm dữ liệu không hợp lệ")
    return {"ok": True}


def _bo_thu_muc(d: Path) -> None:
    """Bỏ một thư mục vào thùng rác; đang có file mở thì xoá tại chỗ được chừng nào hay chừng đó."""
    if not thung_rac.bo(d):
        shutil.rmtree(d, ignore_errors=True)


@bo_dinh_tuyen.delete("/api/data/generated")
async def xoa_du_lieu_da_tao(xoa_tat_ca: bool = Query(False, alias="everything")):
    """Xoá file đã tạo (tác vụ, file tải lên, file tạm); bỏ qua tác vụ đang chạy. Giữ nguyên kênh đã lưu và cài đặt.
    Mặc định giữ cả mô hình, logo; `everything=true` xoá luôn hai thứ đó."""
    dich_vu_tac_vu._yeu_cau_bien_tap()
    so_bo_qua = 0
    for tac_vu in list(dich_vu_tac_vu._cac_tac_vu.values()):
        if tac_vu["status"] in ("queued", "running"):
            so_bo_qua += 1
        else:
            dich_vu_tac_vu._xoa_tac_vu(tac_vu)
    cac_thu_muc_duoc_giu = {Path(tac_vu["dir"]).name for tac_vu in dich_vu_tac_vu._cac_tac_vu.values()}
    thu_muc_tac_vu = dich_vu_tac_vu.THU_MUC_BIEN_TAP / "jobs"
    if thu_muc_tac_vu.is_dir():
        for thu_muc in thu_muc_tac_vu.iterdir():
            if thu_muc.name not in cac_thu_muc_duoc_giu:
                _bo_thu_muc(thu_muc)
    if not so_bo_qua:
        with dich_vu_tac_vu._khoa_bien_tap:
            dich_vu_tac_vu._cac_tep_tai_len.clear()
        _bo_thu_muc(dich_vu_tac_vu.THU_MUC_BIEN_TAP / "uploads")
    _bo_thu_muc(dich_vu_tac_vu.THU_MUC_BIEN_TAP / "tmp")
    thung_rac.do()
    if xoa_tat_ca:
        for tep in _cac_mo_hinh() + _cac_logo():
            tep.unlink(missing_ok=True)
    return {"ok": True, "skipped": so_bo_qua}
