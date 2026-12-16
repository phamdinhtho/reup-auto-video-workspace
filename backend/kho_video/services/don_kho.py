"""Gợi ý dọn Kho: video gốc đã xử lý xong và đã có thành phẩm thì file gốc (thường là phần nặng nhất) không còn cần nữa.

Dọn = `library.archive_item`: xoá file video/tiếng gốc nhưng giữ hồ sơ để các lần quét kênh sau không tải lại và xử lý
trùng. Máy chủ luôn tính lại danh sách ứng viên lúc dọn, không tin danh sách mã do trình duyệt gửi."""

import time

from backend.kho_video.services import kho
from backend.shared.tac_vu import co_so_tac_vu

# "Đã đăng xong": mọi thành phẩm của video đều có dấu published (Studio báo đã lên Facebook/YouTube)
LY_DO_DA_DANG_XONG = "Đã đăng xong"
LY_DO_CHUA_DANG = "Có thành phẩm, chưa đăng"


def _la_video_goc(muc: dict) -> bool:
    return not muc.get("product") and muc.get("platform") not in (kho.PRODUCT_PLATFORM, "ClipNest")


def _dung_luong_file(muc: dict) -> int:
    """Dung lượng thật trên đĩa của file video và file tiếng riêng (nếu có); khớp số sẽ được giải phóng."""
    tong = 0
    for duong_dan in (kho._file_path(muc), kho._audio_path(muc)):
        if duong_dan is not None and duong_dan.is_file():
            try:
                tong += duong_dan.stat().st_size
            except OSError:
                pass
    return tong


def ung_vien_de_don(cac_muc: list, gom_ca_chua_dang: bool = False) -> dict:
    """Video gốc nên dọn: còn file, quy trình đã xong, có ít nhất một thành phẩm còn file; mặc định chỉ khi mọi thành phẩm đã
    đăng. `gom_ca_chua_dang` thêm video có thành phẩm nhưng chưa đăng (người dùng tự chịu)."""
    thanh_pham_theo_nguon: dict = {}
    for muc in cac_muc:
        ma_nguon = (muc.get("product") or {}).get("source_id")
        if ma_nguon and kho._file_path(muc).is_file():
            thanh_pham_theo_nguon.setdefault(ma_nguon, []).append(muc)
    cac_ung_vien = []
    for muc in cac_muc:
        if not _la_video_goc(muc) or muc.get("archived") or not kho._file_path(muc).is_file():
            continue
        if (kho._public_flow(muc) or {}).get("status") != "done":
            continue
        cac_thanh_pham = thanh_pham_theo_nguon.get(muc["id"])
        if not cac_thanh_pham:
            continue
        da_dang = all((kho._public_publish(thanh_pham) or {}).get("status") == "published" for thanh_pham in cac_thanh_pham)
        if not da_dang and not gom_ca_chua_dang:
            continue
        cac_ung_vien.append({"id": muc["id"], "title": muc.get("title") or "", "platform": muc.get("platform") or "", "channel": muc.get("channel") or "",
                             "size": _dung_luong_file(muc), "added_at": muc.get("added_at"), "reason": LY_DO_DA_DANG_XONG if da_dang else LY_DO_CHUA_DANG,
                             "posted": da_dang, "products": len(cac_thanh_pham)})
    cac_ung_vien.sort(key=lambda ung_vien: (-ung_vien["size"], ung_vien["title"]))
    return {"items": cac_ung_vien, "count": len(cac_ung_vien), "bytes": sum(ung_vien["size"] for ung_vien in cac_ung_vien)}


def cum_hoan_thanh(cac_muc: list) -> dict:
    """{mã video gốc: (video gốc, các thành phẩm)} của các cụm Hoàn thành còn dọn được, theo thứ tự trong Kho: cụm đủ điều kiện `kho.completed_units`,
    bỏ cụm đã dọn rồi (video gốc `archived`, không còn thành phẩm). Không đo dung lượng (đọc đĩa): ai cần số byte thì gọi `ung_vien_hoan_thanh`."""
    ra = {}
    for ma, (nguon, cac_thanh_pham) in kho.completed_units(cac_muc).items():
        if not _la_video_goc(nguon) or (nguon.get("archived") and not cac_thanh_pham):
            continue
        ra[ma] = (nguon, cac_thanh_pham)
    return ra


def _dung_luong_cum(nguon: dict, cac_thanh_pham: list) -> int:
    """Dung lượng sẽ giải phóng khi dọn cụm: file video / tiếng và thư mục bản tiếng của video gốc và mọi thành phẩm."""
    tong = 0
    for m in (nguon, *cac_thanh_pham):
        thu_muc_giong = kho._voice_dir(m)
        tong += _dung_luong_file(m) + (kho._tree_size(thu_muc_giong) if thu_muc_giong is not None else 0)
    return tong


def ung_vien_hoan_thanh(cac_muc: list) -> dict:
    """Video đã Hoàn thành có thể dọn (xoá thành phẩm và mọi dữ liệu, giữ hồ sơ link): xem `kho.clean_completed`."""
    cac_ung_vien = []
    for ma, (nguon, cac_thanh_pham) in cum_hoan_thanh(cac_muc).items():
        cac_ung_vien.append({"id": ma, "title": (nguon.get("flow") or {}).get("title_vi") or nguon.get("title") or "",
                             "platform": nguon.get("platform") or "", "channel": nguon.get("channel") or "",
                             "size": _dung_luong_cum(nguon, cac_thanh_pham), "products": len(cac_thanh_pham)})
    cac_ung_vien.sort(key=lambda ung_vien: (-ung_vien["size"], ung_vien["title"]))
    return {"items": cac_ung_vien, "count": len(cac_ung_vien), "bytes": sum(u["size"] for u in cac_ung_vien),
            "products": sum(u["products"] for u in cac_ung_vien)}


def _giay(moc) -> float | None:
    """'2026-11-21T10:09:46' (giờ máy) -> epoch; hỏng/thiếu -> None."""
    try:
        return time.mktime(time.strptime(str(moc), "%Y-%m-%dT%H:%M:%S"))
    except (TypeError, ValueError, OverflowError):
        return None


def moc_hoan_thanh(cac_muc: list, ma_goc: str) -> float | None:
    """Lúc CẢ CỤM (video gốc và mọi thành phẩm) thành Hoàn thành: `completed_at` muộn nhất trong cụm. None khi cụm chưa đủ điều kiện dọn
    (`kho.completed_unit`) hoặc không có mốc nào (không chứng minh được đã Hoàn thành bao lâu)."""
    don_vi = kho.completed_unit(cac_muc, ma_goc)
    return None if don_vi is None else _moc_cua_cum(*don_vi)


def _moc_cua_cum(nguon: dict, cac_thanh_pham: list) -> float | None:
    """`completed_at` muộn nhất trong cụm (epoch), không có mốc nào thì None."""
    cac_moc = [m for m in (_giay(x.get("completed_at")) for x in (nguon, *cac_thanh_pham)) if m is not None]
    return max(cac_moc) if cac_moc else None


def ung_vien_hoan_thanh_qua(cac_muc: list, so_ngay: float, bay_gio: float | None = None) -> dict:
    """Ứng viên "dọn Hoàn thành" (`ung_vien_hoan_thanh`) đã Hoàn thành từ `so_ngay` ngày trở lên (việc lịch tự dọn, 21/11/2026). Trả
    {"items": [...], "chua_du_ngay": số ứng viên còn mới hơn, "khong_ro_ngay": số ứng viên không có mốc Hoàn thành (không dọn)}."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    han = bay_gio - float(so_ngay) * 86400
    du, chua_du, khong_ro = [], 0, 0
    cac_cum = cum_hoan_thanh(cac_muc)
    for u in ung_vien_hoan_thanh(cac_muc)["items"]:
        moc = _moc_cua_cum(*cac_cum[u["id"]])
        if moc is None:
            khong_ro += 1
        elif moc <= han:
            du.append({**u, "hoan_thanh_luc": moc})
        else:
            chua_du += 1
    return {"items": du, "chua_du_ngay": chua_du, "khong_ro_ngay": khong_ro}


def don_file_goc(ma_cac_muc: list, gom_ca_chua_dang: bool = False) -> dict:
    """Dọn các mã được chọn, nhưng chỉ những mã hiện vẫn là ứng viên (kiểm lại ở máy chủ)."""
    duoc_phep = {ung_vien["id"]: ung_vien for ung_vien in ung_vien_de_don(kho.list_items(), gom_ca_chua_dang)["items"]}
    da_don, bo_qua, da_giai_phong = 0, [], 0
    for ma_muc in dict.fromkeys(ma_cac_muc):              # bỏ mã trùng, giữ thứ tự
        ung_vien = duoc_phep.get(ma_muc)
        dung_luong = kho.archive_item(ma_muc, ung_vien["reason"]) if ung_vien else None
        if dung_luong is None:
            bo_qua.append(ma_muc)
            continue
        da_don += 1
        da_giai_phong += dung_luong
    return {"archived": da_don, "freed": da_giai_phong, "skipped": bo_qua}


# ---------------------------------------------------------------- tác vụ còn lại của video đã Loại bỏ
def _tac_vu_theo_video_loai_bo(cac_muc: list) -> dict:
    """{mã video đã loại bỏ: [tác vụ lồng tiếng không còn chạy]}. Tác vụ nối với video bằng `meta.libId`: loại bỏ đã gỡ `flow` nên không còn đường nào khác."""
    loai_bo = {m["id"] for m in cac_muc if m.get("excluded")}
    ra: dict = {}
    for tv in list(co_so_tac_vu._cac_tac_vu.values()):
        meta = tv.get("meta")
        ma = meta.get("libId") if isinstance(meta, dict) else None
        if ma in loai_bo and tv.get("status") not in ("queued", "running"):
            ra.setdefault(ma, []).append(tv)
    return ra


def ung_vien_loai_bo(cac_muc: list, chi_ma: list | None = None) -> dict:
    """Video đã LOẠI BỎ mà tác vụ lồng tiếng của nó còn trên đĩa (14/12/2026, người dùng: "loại bỏ là đưa qua tab dọn dẹp luôn"). Trước đó loại bỏ xoá file
    trong Kho rồi quên tác vụ: bản đã dựng nằm thêm tới 7 ngày, tác vụ TẠM DỪNG nằm mãi. Chỉ liệt kê, người dùng bấm mới xoá. Trả {items, count, bytes}."""
    theo_ma = {m["id"]: m for m in cac_muc}
    cac_ung_vien = []
    for ma, ds in _tac_vu_theo_video_loai_bo(cac_muc).items():
        if chi_ma is not None and ma not in chi_ma:
            continue
        muc = theo_ma[ma]
        tac_vu = [{"id": tv["id"], "status": tv.get("status"), "size": co_so_tac_vu._tong_dung_luong(co_so_tac_vu.THU_MUC_BIEN_TAP / "jobs" / tv["id"])} for tv in ds]
        cac_ung_vien.append({"id": ma, "title": muc.get("title") or "", "channel": muc.get("channel") or "", "platform": muc.get("platform") or "",
                             "at": (muc.get("excluded") or {}).get("at"), "jobs": tac_vu, "size": sum(t["size"] for t in tac_vu)})
    cac_ung_vien.sort(key=lambda u: -u["size"])
    return {"items": cac_ung_vien, "count": len(cac_ung_vien), "bytes": sum(u["size"] for u in cac_ung_vien)}


def don_loai_bo(ma_cac_muc: list) -> dict:
    """Xoá tác vụ còn lại của các video đã chọn; máy chủ kiểm lại video vẫn đang bị loại bỏ và tác vụ không chạy. Hồ sơ link giữ nguyên.
    Trả {"cleaned", "jobs", "freed", "skipped"}."""
    con = _tac_vu_theo_video_loai_bo(kho.list_items())
    da_don, so_tac_vu, giai_phong, bo_qua = 0, 0, 0, []
    for ma in dict.fromkeys(ma_cac_muc):
        if ma not in con:
            bo_qua.append(ma)
            continue
        for tv in con[ma]:
            thu_muc = co_so_tac_vu.THU_MUC_BIEN_TAP / "jobs" / tv["id"]
            truoc = co_so_tac_vu._tong_dung_luong(thu_muc)
            co_so_tac_vu._xoa_tac_vu(tv)
            giai_phong += truoc - (co_so_tac_vu._tong_dung_luong(thu_muc) if thu_muc.exists() else 0)      # file đang mở thì còn lại, việc dọn định kỳ xoá sau
            so_tac_vu += 1
        da_don += 1
    return {"cleaned": da_don, "jobs": so_tac_vu, "freed": giai_phong, "skipped": bo_qua}
