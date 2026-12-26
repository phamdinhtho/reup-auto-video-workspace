"""Nhập Page Facebook đã đăng nhập từ "Nơi đăng" (mục Lịch → Đăng bằng trình duyệt) thành Page của tab Nội dung, rồi nhờ Claude đề xuất chủ đề.

Nguồn là danh sách nơi đăng đã lưu ở `data/dich_dang.json` (do `tu_dong_hoa/dang_trinh_duyet` quản lý). Chỉ lấy nơi đăng Facebook loại `page` (không
lấy tài khoản cá nhân) và CHỈ khi Facebook đã đăng nhập ở hồ sơ đăng bài: chưa đăng nhập thì không nhập, vì khi đó chưa chắc người dùng còn
quyền với page đó. Module này không đọc cookie hay token, không mở trình duyệt, không nhận URL từ client: chỉ nhận MÃ nơi đăng đã lưu và
trả về mã, tên, có logo hay không (không trả link page).

Đề xuất của AI chỉ dựa trên TÊN Page (và gợi ý người dùng gõ): Claude không xem được trang Facebook thật, nên kết quả được lưu kèm cờ
`de_xuat_ai` ("cần xem lại") cho tới khi người dùng xác nhận hoặc sửa.

Tự động (`quet_tu_dong`, công tắc `tu_nhap_facebook` ở bảng `cai_dat`, MẶC ĐỊNH TẮT): bộ hẹn giờ thấy Page Facebook mới trong Nơi đăng thì tự
nhập và nhờ Claude đề xuất. Page đã bị người dùng xoá ở tab Nội dung (`du_lieu.dich_da_bo`) thì không tự tạo lại.
"""

from fastapi import HTTPException

from backend.noi_dung.services import du_lieu as dl, san_xuat as sx
from backend.database import csdl_noi_dung as csdl

CHU_THICH_CHUA_DANG_NHAP = ("Chưa đăng nhập Facebook cho việc đăng bài: vào Lịch → Chỉnh sửa → Đăng bằng trình duyệt, bấm Đăng nhập Facebook "
                            "và lưu Page ở mục Nơi đăng, rồi quay lại đây.")


def _doc_noi_dang() -> tuple[bool, str, list]:
    """(Facebook đã đăng nhập chưa, thời điểm đăng nhập, các nơi đăng Facebook loại page). Import muộn để tab Nội dung không kéo cả bộ đăng bài lúc nạp."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    tt = dang.trang_thai()
    luc = str(((tt.get("nen_tang") or {}).get("facebook") or {}).get("dang_nhap_luc") or "")
    return bool(luc), luc, [x for x in tt.get("dich") or [] if x.get("nen_tang") == "facebook" and x.get("loai") == "page"]


def _ten(x: dict) -> str:
    return str(x.get("ten_kenh") or x.get("ten") or "Page Facebook")


def ds_nguon() -> dict:
    """Các Page Facebook của Nơi đăng kèm Page Nội dung đã liên kết (nếu có). Không trả link page."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    da_dang_nhap, luc, dich = _doc_noi_dang()
    lien_ket = dl.dich_da_lien_ket()
    return {"dang_nhap": da_dang_nhap, "dang_nhap_luc": luc, "chu_thich": "" if da_dang_nhap else CHU_THICH_CHUA_DANG_NHAP,
            "muc": [{"id": x["id"], "ten": _ten(x), "co_logo": dang.duong_dan_anh(x["id"]) is not None, "trang_id": lien_ket.get(x["id"], "")} for x in dich]}


def tom_tat() -> dict | None:
    """Cho dải trạng thái: Facebook đã đăng nhập chưa và còn bao nhiêu Page chưa nhập. None nếu không đọc được Nơi đăng."""
    try:
        da_dang_nhap, _, dich = _doc_noi_dang()
        lien_ket = dl.dich_da_lien_ket()
    except Exception:
        return None
    return {"dang_nhap": da_dang_nhap, "tong": len(dich), "chua_nhap": sum(1 for x in dich if x["id"] not in lien_ket)}


def nhap(muc: list[dict], de_xuat_ai: bool = True, nguon: str = "tay") -> dict:
    """Tạo Page Nội dung cho các nơi đăng đã chọn (`muc`: [{id, goi_y}]). Có `de_xuat_ai` và Claude đã bật thì xếp việc đề xuất chủ đề cho từng Page.
    Trả {da_tao: [Page], bo_qua: [{id, loi}], de_xuat: số việc đã xếp, de_xuat_ghi_chu}. Chưa đăng nhập Facebook là 409."""
    da_dang_nhap, _, dich = _doc_noi_dang()
    if not da_dang_nhap:
        raise HTTPException(409, CHU_THICH_CHUA_DANG_NHAP)
    theo_ma = {x["id"]: x for x in dich}
    claude_ok = sx.co_ai_chu()
    ra = {"da_tao": [], "bo_qua": [], "de_xuat": 0, "de_xuat_ghi_chu": ""}
    for m in muc:
        x = theo_ma.get(m["id"])
        if x is None:
            ra["bo_qua"].append({"id": m["id"], "loi": "Không thấy Page này trong Nơi đăng (chỉ nhận Page Facebook đã lưu)."})
            continue
        try:
            t = dl.tao_trang_tu_noi_dang(x["id"], _ten(x), m.get("goi_y", ""))
        except HTTPException as e:
            ra["bo_qua"].append({"id": m["id"], "loi": e.detail})
            continue
        ra["da_tao"].append(t)
        if de_xuat_ai and claude_ok:
            try:
                sx.xep_de_xuat(t["id"], nguon)
                ra["de_xuat"] += 1
            except HTTPException as e:
                ra["de_xuat_ghi_chu"] = str(e.detail)
    if de_xuat_ai and not claude_ok and ra["da_tao"]:
        ra["de_xuat_ghi_chu"] = "Chưa bật AI viết chữ (Claude hoặc ChatGPT) nên chưa nhờ AI đề xuất chủ đề: bật ở tab Kết nối & lịch rồi bấm Đề xuất bằng AI trên thẻ Page."
    return ra


def quet_tu_dong() -> int:
    """Một lần quét của lịch: công tắc `tu_nhap_facebook` bật, Facebook đã đăng nhập, Claude sẵn sàng thì nhập các Page Facebook mới. Trả số Page đã tạo."""
    with csdl.ket_noi() as db:
        if csdl.doc_cai_dat(db, "tu_nhap_facebook", "0") != "1":
            return 0
    if not sx.ai_chu_san_sang():
        return 0                                  # chờ AI viết chữ để Page mới có ngay chủ đề, không tạo Page trống rồi để đó
    try:
        da_dang_nhap, _, dich = _doc_noi_dang()
    except Exception:
        return 0
    if not da_dang_nhap:
        return 0
    bo, lien_ket = dl.dich_da_bo(), dl.dich_da_lien_ket()
    moi = [{"id": x["id"]} for x in dich if x["id"] not in lien_ket and x["id"] not in bo]
    if not moi:
        return 0
    return len(nhap(moi[:2], True, "lich")["da_tao"])     # tối đa vài Page mỗi lần quét, để hàng đợi Claude không bị đổ đầy
