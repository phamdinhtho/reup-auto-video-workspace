"""Tab "Link đã lưu" của Kho (26/11/2026, người dùng: "trong library.html chưa có 1 nơi quản lý các link (video đã lưu) với chức năng xóa nhưng giữ lại link").

Liệt kê MỌI video gốc đã lưu vào Kho, kể cả video đã xoá file (dọn Hoàn thành, Loại bỏ, đã chia phần, xoá file giữ link), và cho xoá file của video bất kỳ
mà GIỮ hồ sơ link (`kho.archive_item`): lấy lại dung lượng nhưng `find_by_key` vẫn thấy video nên lần quét kênh / lưu link sau không tải lại và không xử lý trùng.
Khác "Loại bỏ" (`kho.exclude_items`, ý là "không muốn xử lý", xoá cả lời gốc, bản dịch) và "Dọn Hoàn thành" (xoá cả thành phẩm): ở đây chỉ xoá file video và
file tiếng (kèm bản tiếng đã đọc), giữ lời gốc, bản dịch, các bước đã làm và thành phẩm. Máy chủ tự kiểm từng mã, không tin danh sách của trình duyệt."""

from backend.kho_video.services import kho

LY_DO_XOA = "Xoá file, giữ link"
_KHONG_PHAI_GOC = (kho.PRODUCT_PLATFORM, "ClipNest")


def _la_video_goc(muc: dict) -> bool:
    return not muc.get("product") and muc.get("platform") not in _KHONG_PHAI_GOC


def _dung_luong(muc: dict) -> int:
    tong = 0
    for duong_dan in (kho._file_path(muc), kho._audio_path(muc)):
        if duong_dan is not None and duong_dan.is_file():
            try:
                tong += duong_dan.stat().st_size
            except OSError:
                pass
    return tong


def _link(muc: dict) -> str:
    url = str(muc.get("url") or "")
    return url if url.startswith(("https://", "http://")) else ""          # link tự dựng (local:...) hay hỏng thì không đưa ra href


def _khong_xoa_duoc(muc: dict, co_file: bool) -> str:
    """Lý do không xoá file được (chuỗi rỗng = xoá được)."""
    if not co_file:
        return "Đã không còn file video."
    if (muc.get("flow") or {}).get("status") == "running":
        return "Video đang được xử lý."
    return ""


def danh_sach() -> dict:
    """{"links": [...], "dem": {...}}: mỗi video gốc một dòng, mới lưu trước. Dòng: id, tieu_de, tieu_de_vi, nen_tang, kenh, url, luu_luc, co_file, dung_luong,
    da_xoa ({luc, ly_do, giai_phong} hoặc None), loai_bo, xu_ly (trạng thái quy trình), thanh_pham (số thành phẩm), khong_xoa (lý do không xoá file được),
    phan ("Phần k/n" nếu là một phần của video dài đã chia), da_chia (số phần nếu video này đã được chia)."""
    cac_muc = kho.list_items()
    so_tp: dict = {}
    for muc in cac_muc:
        ma_goc = (muc.get("product") or {}).get("source_id")
        if ma_goc:
            so_tp[ma_goc] = so_tp.get(ma_goc, 0) + 1
    ra = []
    for muc in cac_muc:
        if not _la_video_goc(muc):
            continue
        da_don = muc.get("archived") if isinstance(muc.get("archived"), dict) else None
        co_file = not da_don and not kho.mat_file(muc)
        ra.append({
            "id": muc["id"], "tieu_de": muc.get("title") or "", "tieu_de_vi": muc.get("title_vi") or "", "nen_tang": muc.get("platform") or "",
            "kenh": muc.get("channel") or "", "url": _link(muc), "luu_luc": muc.get("added_at") or "", "co_file": co_file,
            "dung_luong": _dung_luong(muc) if co_file else 0,
            "da_xoa": {"luc": da_don.get("at"), "ly_do": da_don.get("reason") or "", "giai_phong": int(da_don.get("freed") or 0)} if da_don else None,
            "loai_bo": bool(muc.get("excluded")), "xu_ly": (muc.get("flow") or {}).get("status") or "none", "thanh_pham": so_tp.get(muc["id"], 0),
            "khong_xoa": _khong_xoa_duoc(muc, co_file),
            # video dài đã chia: các phần có CÙNG link với video gốc nên ghi rõ phần mấy, video gốc ghi đã chia mấy phần (không phải link trùng)
            "phan": f"Phần {(muc.get('part_of') or {}).get('so_phan')}/{(muc.get('part_of') or {}).get('tong')}" if isinstance(muc.get("part_of"), dict) else "",
            "da_chia": len(muc.get("split_into") or []),
        })
    ra.sort(key=lambda d: d["luu_luc"], reverse=True)
    dem = {"tong": len(ra), "con_file": sum(1 for d in ra if d["co_file"]), "da_xoa_file": sum(1 for d in ra if not d["co_file"] and not d["loai_bo"]),
           "loai_bo": sum(1 for d in ra if d["loai_bo"]), "dung_luong": sum(d["dung_luong"] for d in ra)}
    return {"links": ra, "dem": dem}


def xoa_file_giu_link(ma_cac_muc: list) -> dict:
    """Xoá file video (và file tiếng, bản tiếng đã đọc) của các video gốc đã chọn, GIỮ hồ sơ link. Trả {xoa, giai_phong, bo_qua: [{id, ly_do}]}."""
    if not kho.LIBRARY_ENABLED:
        return {"xoa": 0, "giai_phong": 0, "bo_qua": [{"id": m, "ly_do": "Kho đang tắt."} for m in ma_cac_muc]}
    xoa, giai_phong, bo_qua = 0, 0, []
    for ma in dict.fromkeys(ma_cac_muc):
        muc = kho.get_item(ma)
        if muc is None:
            bo_qua.append({"id": ma, "ly_do": "Không thấy video trong Kho."})
            continue
        if not _la_video_goc(muc):
            bo_qua.append({"id": ma, "ly_do": "Đây là thành phẩm, không phải video đã lưu từ link."})
            continue
        co_file = not isinstance(muc.get("archived"), dict) and not kho.mat_file(muc)
        ly_do = _khong_xoa_duoc(muc, co_file)
        if ly_do:
            bo_qua.append({"id": ma, "ly_do": ly_do})
            continue
        duoc = kho.archive_item(ma, LY_DO_XOA)
        if duoc is None:
            bo_qua.append({"id": ma, "ly_do": "Đã không còn file video."})
            continue
        xoa += 1
        giai_phong += duoc
    return {"xoa": xoa, "giai_phong": giai_phong, "bo_qua": bo_qua}
