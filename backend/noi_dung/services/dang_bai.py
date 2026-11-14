"""Đăng bài của tab Nội dung (chữ + MỘT ảnh) lên Page Facebook bằng bộ đăng có sẵn `tu_dong_hoa/dang_trinh_duyet.dang_bai_anh`.

ĐĂNG CÔNG KHAI KHÓ THU HỒI, nên nhiều lớp chặn (xem cả AGENTS.md "Reup bài đăng", cùng bộ đăng):
- Chỉ đăng bài ĐÃ DUYỆT (người dùng đã đọc). Ngoại lệ DUY NHẤT: công tắc `tu_dang_khong_duyet` của Page (mặc định tắt) cho phép bộ hẹn giờ đăng cả bài `da_viet`.
- Page phải liên kết với một "Nơi đăng" Facebook (loại page) và Facebook phải đang đăng nhập; chỉ nhận MÃ nơi đăng đã lưu, không URL.
- Chạy thử (`chay_thu`): tới nút Đăng rồi dừng, KHÔNG bấm, chụp khung soạn bài. Bật Tự đăng cho Page cần đã chạy thử thành công ít nhất một bài.
- ĐIỂM KHÔNG QUAY LẠI: bộ đăng báo `BUOC_DA_BAM` ngay sau khi bấm nút Đăng cuối; ta ghi bền `da_bam` NGAY. Từ đó bài có thể đã lên dù báo lỗi, nên TUYỆT ĐỐI không tự đăng lại,
  người dùng xem Facebook rồi xác nhận "Đã lên rồi" hoặc "Chưa lên". Server tắt giữa lúc đang đăng thật cũng coi là `da_bam`.
- Không bao giờ tự thử lại sau lỗi: lỗi trước khi bấm Đăng thì ghi `loi` và chờ người dùng bấm đăng lại.
- Lịch chỉ đăng bài tới giờ `gio_du_kien` và trễ không quá `DANG_TRE_TOI_DA_GIO` giờ (server tắt cả ngày rồi bật lại không đổ cả bài cũ lên); mỗi lần quét tối đa MỘT bài, một việc đăng tại một thời điểm.
"""

from datetime import datetime, timedelta
import logging

from fastapi import HTTPException

from backend.noi_dung.services import du_lieu as dl, nhap_facebook, san_xuat as sx
from backend.database import csdl_noi_dung as csdl

log = logging.getLogger("autoreup")

DANG_TRE_TOI_DA_GIO = 6


def _kiem_tra_facebook(dich_id: str) -> None:
    """409 nếu Facebook chưa đăng nhập hoặc nơi đăng đã bị xoá / không còn là page Facebook."""
    da_dang_nhap, _, dich = nhap_facebook._doc_noi_dang()
    if not da_dang_nhap:
        raise HTTPException(409, nhap_facebook.CHU_THICH_CHUA_DANG_NHAP)
    if not any(x["id"] == dich_id for x in dich):
        raise HTTPException(409, "Nơi đăng Facebook của Page này không còn trong mục Nơi đăng của Lịch (đã bị xoá?): nhập lại Page Facebook.")


def xep_dang(bai_id: str, chay_thu: bool, nguon: str = "tay", cho_chua_duyet: bool = False) -> dict:
    """Xếp việc đăng một bài lên Facebook (202). `chay_thu` BẮT BUỘC do người gọi nói rõ: True = chỉ chạy thử, False = ĐĂNG CÔNG KHAI THẬT."""
    r = dl.dat_cho_dang(bai_id, chay_thu, cho_chua_duyet, nguon)
    try:
        _kiem_tra_facebook(r["dich_dang_id"])
    except HTTPException:
        dl.huy_dang(bai_id)                       # chưa làm gì cả: trả bài về trạng thái cũ
        raise
    b = dl.lay_bai(bai_id, day_du=False)
    lc = dl.tao_lan_chay("dang_bai", nguon, trang_id=b["trang_id"], ke_hoach_id=b["ke_hoach_id"], bai_id=bai_id)
    return sx._xep(sx._hang_dang, lc, _chay_dang, bai_id, chay_thu, nguon)


def _chay_dang(bai_id: str, chay_thu: bool, nguon: str) -> str:
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang      # import muộn: không kéo cả bộ đăng bài lúc nạp tab Nội dung
    b = dl.lay_bai(bai_id, day_du=False)
    t = dl.lay_trang(b["trang_id"])
    try:
        anh = [str(dl.duong_dan_anh(b["anh_id"]))] if b["anh_id"] else []
    except HTTPException:
        anh = []
    if not anh:
        dl.ket_qua_dang(bai_id, "loi", "Không còn file ảnh của bài trên máy (có thể đã bị xoá): tạo lại ảnh rồi đăng.")
        raise dang.DangLoi("Không còn file ảnh của bài trên máy.")
    dl.dat_buoc_dang(bai_id, "Đang mở Facebook...")

    def buoc(s: str) -> None:
        dl.dat_buoc_dang(bai_id, s, da_bam=s.startswith(dang.BUOC_DA_BAM) and not chay_thu)   # điểm không quay lại: ghi bền NGAY

    try:
        dang.dang_bai_anh(t["dich_dang_id"], anh, b["noi_dung"], chay_thu=chay_thu, buoc=buoc,
                          chup_thu=dl.duong_dan_chay_thu_moi(bai_id) if chay_thu else None)
    except dang.DangChayThu as e:
        dl.ket_qua_dang(bai_id, "chay_thu", f"Chạy thử xong, CHƯA đăng. {e}")
        return "Chạy thử xong, CHƯA đăng."
    except Exception as e:
        ten = type(e).__name__
        loi = (str(getattr(e, "detail", "") or e) if isinstance(e, (dang.DangLoi, HTTPException)) else
               "Trình duyệt bị đóng giữa chừng." if "ConnectionClosed" in ten else f"Lỗi khi đăng ({ten}): {str(e)[:200]}")
        dl.ket_qua_dang(bai_id, "loi", loi)
        raise
    dl.ket_qua_dang(bai_id, "da_dang")
    return "Đã đăng lên Facebook."


def quet_tu_dong(bay_gio: datetime) -> int:
    """Một lần quét của lịch: đăng TỐI ĐA MỘT bài tới giờ của Page đã bật `tu_dang`. Trả số bài đã xếp (0 hoặc 1)."""
    with csdl.ket_noi() as db:
        if db.execute("SELECT 1 FROM bai WHERE dang_trang_thai IN ('cho', 'dang') LIMIT 1").fetchone():
            return 0                                                  # một việc đăng tại một thời điểm
        now = bay_gio.strftime("%Y-%m-%dT%H:%M")
        tre = (bay_gio - timedelta(hours=DANG_TRE_TOI_DA_GIO)).strftime("%Y-%m-%dT%H:%M")
        rows = csdl.cac_dong(db.execute(
            "SELECT b.id, t.tu_dang_khong_duyet FROM bai b JOIN trang t ON t.id = b.trang_id "
            "WHERE t.luu_tru = 0 AND t.tu_dang = 1 AND t.dich_dang_id <> '' AND b.dang_trang_thai IN ('', 'chay_thu') "
            "AND b.anh_trang_thai = 'xong' AND b.noi_dung <> '' AND b.gio_du_kien <= ? AND b.gio_du_kien >= ? "
            "AND (b.trang_thai = 'da_duyet' OR (t.tu_dang_khong_duyet = 1 AND b.trang_thai = 'da_viet')) ORDER BY b.gio_du_kien LIMIT 5", (now, tre)))
    for r in rows:
        try:
            xep_dang(r["id"], False, "lich", cho_chua_duyet=bool(r["tu_dang_khong_duyet"]))
            return 1
        except HTTPException as e:
            log.warning("Lịch Nội dung: chưa đăng được bài %s (%s)", r["id"], e.detail)
        except Exception:
            log.exception("Lịch Nội dung: lỗi ngoài dự kiến khi xếp việc đăng bài %s", r["id"])
    return 0
