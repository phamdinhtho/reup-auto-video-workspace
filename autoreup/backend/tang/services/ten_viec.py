"""Quy ước tên việc lịch của 3 tầng (29/11/2026, người dùng: "sửa lại tên cho chuyên nghiệp và dễ dàng phân biệt và thao tác").

- Việc thuộc một dây chuyền: `<tên quy trình> · <chi tiết>`, cùng tên quy trình ở cả ba tầng để nhìn là biết việc nào đi với việc nào
  (chi tiết: kênh nguồn ở Lưu trữ, kiểu xử lý ở Xử lý, nơi đăng ở Studio). Ví dụ "Trẻ em · Bilibili Rạp Vui Chơi", "Trẻ em · Dịch & lồng tiếng",
  "Trẻ em · YouTube Sân Khấu Vui Nhộn".
- Việc chung của cả hệ thống: `Hệ thống · <việc>`.
Trước đó mỗi chỗ tạo việc đặt một kiểu ("Lấy video: <kênh>", "Xử lý: <quy trình>", "Đăng thành phẩm: <quy trình>"), cộng tên quy trình có sẵn tiền tố
"Xử lý - " nên ra "Xử lý: Xử lý - ...", và ba việc của cùng một dây chuyền mang ba tên không liên quan.

Đổi tên quy trình thì `doi_ten_quy_trinh` đổi theo: tham số `quy_trinh` của việc đăng thành phẩm (việc đăng lọc thành phẩm theo TÊN quy trình; trước đây
đổi tên quy trình làm việc đăng âm thầm không còn thành phẩm nào để đăng) và tên các việc đặt theo quy ước (`<tên cũ> · ...`)."""
import logging

from fastapi import HTTPException

from backend.he_thong.services import lich_tang

log = logging.getLogger("autoreup.tang")

PHAN_CACH = " · "
HE_THONG = "Hệ thống"
TEN_TOI_DA = 80                     # bằng giới hạn tên việc của `lich_tang`
NHAN_CHE_DO = {"dub": "Dịch & lồng tiếng", "original": "Giữ video gốc"}


def ten_viec(quy_trinh: str, chi_tiet: str = "") -> str:
    """`<quy trình> · <chi tiết>`; thiếu phần nào thì chỉ còn phần kia. Không có quy trình (việc chung) thì gọi với `HE_THONG`."""
    return PHAN_CACH.join(x for x in ((quy_trinh or "").strip(), (chi_tiet or "").strip()) if x)[:TEN_TOI_DA]


def _ten_moi(ten: str, ten_cu: str, ten_moi: str) -> str | None:
    """Tên việc sau khi quy trình đổi tên, None nếu tên việc không theo quy ước của quy trình đó (người dùng tự đặt: giữ nguyên)."""
    if ten == ten_cu:
        return ten_moi[:TEN_TOI_DA]
    if ten.startswith(ten_cu + PHAN_CACH):
        return ten_viec(ten_moi, ten[len(ten_cu) + len(PHAN_CACH):])
    return None


def doi_ten_quy_trinh(ten_cu: str, ten_moi: str) -> int:
    """Quy trình `ten_cu` vừa đổi tên thành `ten_moi`: sửa việc lịch của mọi tầng trỏ tới nó. Trả số việc đã sửa. KHÔNG BAO GIỜ ném lỗi (quy trình đã đổi
    tên xong rồi mới gọi): lỗi ở một việc (nơi đăng đã xoá nên tham số không còn hợp lệ...) chỉ bỏ qua việc đó, lỗi khác chỉ ghi log."""
    ten_cu, ten_moi = (ten_cu or "").strip(), (ten_moi or "").strip()
    if not ten_cu or not ten_moi or ten_cu == ten_moi:
        return 0
    try:
        return _doi_ten(ten_cu, ten_moi)
    except Exception:
        log.exception("Đổi tên quy trình «%s» → «%s»: không cập nhật được việc lịch", ten_cu, ten_moi)
        return 0


def _doi_ten(ten_cu: str, ten_moi: str) -> int:
    da_sua = 0
    for tang in lich_tang.TANG:
        for v in lich_tang.danh_sach(tang):
            thay: dict = {}
            ts = v.get("tham_so") or {}
            if v["loai"] == "dang_thanh_pham" and ts.get("quy_trinh") == ten_cu:
                thay["tham_so"] = {**ts, "quy_trinh": ten_moi}
            ten = _ten_moi(v["ten"], ten_cu, ten_moi)
            if ten and ten != v["ten"]:
                thay["ten"] = ten
            if not thay:
                continue
            try:
                lich_tang.sua(tang, v["id"], **thay)
                da_sua += 1
            except HTTPException as loi:
                log.warning("Đổi tên quy trình «%s» → «%s»: không sửa được việc «%s» (%s)", ten_cu, ten_moi, v["ten"], loi.detail)
    return da_sua
