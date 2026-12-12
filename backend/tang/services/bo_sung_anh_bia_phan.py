"""Bù ảnh bìa gốc cho các PHẦN của video dài đã chia trước 12/12/2026 (người dùng: "video mà bị tách thành nhiều phần hình như không gắn được ảnh bìa gốc").

Trước ngày đó `kho.add_part` lấy khung hình giây 0,5 của phần làm ảnh bìa, nên việc đăng kiểu "nguyên ảnh bìa gốc" (và kiểu AI vẽ lại từ ảnh bìa gốc) dùng một khung
hình bất kỳ. Ở đây chép ảnh bìa của video gốc đè lên khung hình đó, đúng tên file cũ nên không phải sửa chỉ mục. Video gốc đã bị xoá hẳn hoặc không có ảnh thì để
nguyên. Chạy MỘT lần lúc khởi động (dấu `DAU` trong `lich_tang.db`); có phần chép lỗi (ổ đĩa đầy, file đang bị giữ) thì không đặt dấu để lần khởi động sau thử lại."""

import logging
import time

from backend.he_thong.services import lich_tang
from backend.kho_video.services import kho

log = logging.getLogger("autoreup.tang")
DAU = "da_bo_sung_anh_bia_goc_cho_phan"


def bo_sung() -> dict:
    """Trả {"phan": số phần được bù, "bo_qua": số phần không còn ảnh của video gốc, "loi": số phần chép lỗi}; {} nếu đã chạy trước đó."""
    if lich_tang.lay_meta(DAU):
        return {}
    ra = {"phan": 0, "bo_qua": 0, "loi": 0}
    for phan in kho.list_items():
        if not isinstance(phan.get("part_of"), dict):
            continue
        goc = kho.get_item(phan["part_of"].get("source_id") or "")
        dich = kho._thumb_path(phan)
        if goc is None or kho._thumb_path(goc) is None or dich is None:
            ra["bo_qua"] += 1
        elif kho.chep_anh_bia_goc(goc, dich):
            ra["phan"] += 1
        else:
            ra["loi"] += 1
    if not ra["loi"]:
        lich_tang.dat_meta(DAU, time.strftime("%Y-%m-%dT%H:%M:%S"))
    if ra["phan"] or ra["loi"]:
        log.info("Đã bù ảnh bìa gốc cho các phần của video dài: %s", ra)
    return ra
