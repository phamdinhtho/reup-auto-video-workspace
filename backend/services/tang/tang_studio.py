"""TẦNG 3 — STUDIO: đưa thành phẩm đã xử lý ra ngoài (đăng bằng trình duyệt, gửi Studio) và tạo/đăng nội dung bài viết (tab Nội dung).
Chỉ ĐỌC thành phẩm từ Kho, không tải và không dựng video.

Việc lịch của tầng này:
- `dang_thanh_pham`: xếp hàng đăng các thành phẩm chưa Hoàn thành lên các nơi đăng đã chọn. ĐĂNG CÔNG KHAI nên không có việc mặc định:
  người dùng phải tự tạo và chọn nơi đăng; mỗi lần tối đa `limit` video; nơi đã có bài thì bỏ qua (không đăng trùng); thành phẩm có lần
  đăng trước lỗi (có thể video đã lên) hoặc đang có việc đăng thì bỏ qua, để người dùng xem ở Kho.
- `quet_noi_dung`: một lượt quét của tab Nội dung (lập kế hoạch, viết bài, tạo ảnh, đăng bài đã duyệt theo cài đặt từng Page)."""

from fastapi import HTTPException

from backend.services.he_thong import lich_tang

TANG = "studio"
GIOI_HAN_MAC_DINH = 2
GIOI_HAN_TOI_DA = 10


def _kiem_tra_dang(tham_so: dict) -> dict:
    from backend.services.tu_dong_hoa import dang_trinh_duyet
    dich = tham_so.get("dich_ids")
    if not isinstance(dich, list) or not dich or not all(isinstance(d, str) and d for d in dich):
        raise HTTPException(422, "Chọn ít nhất một nơi đăng (dich_ids).")
    dich = list(dict.fromkeys(dich))
    ds = [dang_trinh_duyet._tim_dich(d) for d in dich]        # 404 nếu nơi đăng không còn
    if len({d["nen_tang"] for d in ds}) != len(ds):
        raise HTTPException(422, "Mỗi nền tảng chỉ chọn một nơi đăng.")
    try:
        gioi_han = int(tham_so.get("limit") or GIOI_HAN_MAC_DINH)
    except (TypeError, ValueError):
        raise HTTPException(422, "Số video phải là số nguyên.") from None
    if not 1 <= gioi_han <= GIOI_HAN_TOI_DA:
        raise HTTPException(422, f"Số video mỗi lần phải từ 1 đến {GIOI_HAN_TOI_DA} (đăng công khai khó thu hồi).")
    return {"dich_ids": dich, "limit": gioi_han, "nhan_ai": bool(tham_so.get("nhan_ai"))}


def _can_dang(muc: dict) -> bool:
    """Cùng luật với quy trình `_dang_duoc`: chưa Hoàn thành, lần đăng trước không lỗi (trừ lỗi chắc chắn chưa có bài), không còn việc đang xếp."""
    from backend.services.tu_dong_hoa import dang_trinh_duyet
    if muc.get("completed"):
        return False
    pub = muc.get("publish") or {}
    if (pub.get("error") or pub.get("status") == "error") and not dang_trinh_duyet.loi_an_toan(pub):
        return False
    return not dang_trinh_duyet.dang_cho_muc(muc["id"])


def _dang_thanh_pham(tham_so: dict) -> dict:
    from backend.services.kho_video import kho
    from backend.services.tu_dong_hoa import dang_trinh_duyet
    kho.require_library()
    ra = {"xep": 0, "bo_qua": 0, "loi": []}
    ung_vien = sorted((m for m in kho.list_items() if m.get("product") and not kho.public_item(m)["missing"] and _can_dang(m)),
                      key=lambda m: m.get("added_at") or "")
    for muc in ung_vien:
        if ra["xep"] >= tham_so["limit"]:
            break
        try:
            viec = dang_trinh_duyet.xep_hang(muc["id"], tham_so["dich_ids"], nhan_ai=tham_so["nhan_ai"])
        except HTTPException as e:                           # một video không đăng được không chặn video khác
            ra["loi"].append(f"{muc['id']}: {e.detail}"[:160])
            continue
        if viec:
            ra["xep"] += 1
        else:
            ra["bo_qua"] += 1                                # đã đăng đủ các nơi hoặc đang có việc: không tính vào giới hạn
    ra["loi"] = ra["loi"][:5]
    return ra


def _quet_noi_dung(_tham_so: dict) -> dict:
    from backend.services.noi_dung import lich
    return lich.quet()


def dang_ky_viec() -> None:
    lich_tang.dang_ky(TANG, "dang_thanh_pham", _dang_thanh_pham, "Đăng thành phẩm chưa Hoàn thành lên các nơi đăng đã chọn (công khai!)",
                      kiem_tra=_kiem_tra_dang, tham_so_mau={"dich_ids": ["<mã nơi đăng>"], "limit": GIOI_HAN_MAC_DINH, "nhan_ai": False})
    lich_tang.dang_ky(TANG, "quet_noi_dung", _quet_noi_dung, "Một lượt quét tab Nội dung (lập kế hoạch, viết bài, tạo ảnh, đăng bài đã duyệt)")
