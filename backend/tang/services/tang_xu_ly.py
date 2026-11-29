"""TẦNG 2 — XỬ LÝ VIDEO: lấy video CHƯA XỬ LÝ trong Kho, chạy quy trình chuẩn (nhận dạng, dịch, lồng tiếng, phụ đề, dựng, ảnh bìa) và
trả thành phẩm về Kho. Không tải từ nền tảng, không đăng.

Việc lịch của tầng này: chạy MỘT quy trình đã tạo ở tab Quy trình. Để tầng thật sự tách biệt, quy trình dùng cho tầng này nên để trống
mục lấy video từ kênh (`crawl`, việc của tầng Lưu trữ) và mục đăng (`options.dang`, việc của tầng Studio)."""

import time

from fastapi import HTTPException

from backend.he_thong.services import lich_tang
from backend.tang.services import cho_xong

TANG = "xu_ly"


GIU_THANH_PHAM_TOI_DA = 20


def _kiem_tra(tham_so: dict) -> dict:
    from backend.tu_dong_hoa.services import quy_trinh
    ma = str(tham_so.get("workflow_id") or "").strip()
    if not quy_trinh.lookup(ma):
        raise HTTPException(422, "Quy trình không có ở tab Quy trình.")
    try:
        giu = int(tham_so.get("giu_thanh_pham") or 0)
    except (TypeError, ValueError):
        raise HTTPException(422, "Số thành phẩm cần giữ phải là số nguyên.") from None
    if not 0 <= giu <= GIU_THANH_PHAM_TOI_DA:
        raise HTTPException(422, f"Số thành phẩm cần giữ phải từ 0 đến {GIU_THANH_PHAM_TOI_DA}.")
    return {"workflow_id": ma, "giu_thanh_pham": giu}


def dem_thanh_pham_cho_dang(workflow_id: str | None) -> int:
    """Số thành phẩm đang CHỜ ĐĂNG (đủ điều kiện vào hàng chờ Studio, chưa Hoàn thành) của một quy trình, hoặc của CẢ Kho khi `workflow_id`
    là None (giới hạn tồn `gioi_han_kho`); cùng cách đếm với khâu Đăng của Điều phối."""
    from backend.kho_video.services import kho
    from backend.tang.services import dieu_phoi
    from backend.tu_dong_hoa.services import quy_trinh
    ten = None if workflow_id is None else ((quy_trinh.lookup(workflow_id) or {}).get("name") or "")
    tp = [m for m in kho.list_items() if m.get("product") and (ten is None or (m.get("product") or {}).get("workflow") == ten)
          and not m.get("completed") and not m.get("archived") and not m.get("excluded")]
    return len(dieu_phoi._phan_loai_thanh_pham(tp)["cho_dang"])


def _ngoai_khung(tham_so: dict) -> str | None:
    """Giữ tồn thành phẩm (21/11/2026, người dùng: "Xử lý video ban đêm hoặc luôn đảm bảo trong kho có video thành phẩm"): ngoài khung giờ của việc mà
    thành phẩm chờ đăng của quy trình còn ít hơn `giu_thanh_pham` thì vẫn chạy. 0 = chỉ theo khung giờ."""
    giu = int(tham_so.get("giu_thanh_pham") or 0)
    if giu <= 0:
        return None
    con = dem_thanh_pham_cho_dang(tham_so["workflow_id"])
    return f"chỉ còn {con} thành phẩm chờ đăng (giữ tối thiểu {giu})" if con < giu else None


def _tong_ket(lan: dict) -> dict:
    """Kết quả THẬT của một lần chạy quy trình, tính từ trạng thái từng video (các tổng ok/failed của lần chạy chỉ đủ sau khi nó dọn xong). Lỗi cả lần, hoặc
    mọi video đều lỗi, thì ném HTTPException để lần chạy của việc lịch ghi "lỗi" (Điều phối và mục Cần chú ý thấy)."""
    mat = lan.get("status") not in ("running", "done", "cancelled", "error", "paused")
    if lan.get("status") == "queued" and lan.get("finished_at") is None:
        return {"trang_thai": "van_cho", "ghi_chu": "Quá thời gian chờ, quy trình vẫn trong hàng đợi: xem ở tab Quy trình."}
    if lan.get("status") == "running" and lan.get("finished_at") is None:
        return {"trang_thai": "van_chay", "ghi_chu": "Quá thời gian chờ, quy trình vẫn đang chạy: xem kết quả ở tab Quy trình."}
    if mat:
        return {"trang_thai": "khong_ro", "ghi_chu": "Lần chạy đã bị lần khác thay nên không đọc được kết quả: xem ở tab Quy trình."}
    cac_muc = lan.get("items") or []
    dem = [m.get("status") for m in cac_muc]
    ok, loi = dem.count("done"), dem.count("error")
    bo_qua = len([t for t in dem if t in ("skipped", "paused")])
    loi_video = [f"{(m.get('title') or '')[:50]}: {(m.get('error') or '')[:100]}" for m in cac_muc if m.get("status") == "error"]
    if lan.get("status") == "error" or lan.get("error"):
        raise HTTPException(500, f"Quy trình dừng vì lỗi: {lan.get('error') or 'không rõ'}")
    if loi and not ok:
        raise HTTPException(500, f"{'Video' if loi == 1 else f'Cả {loi} video'} xử lý lỗi: " + "; ".join(loi_video[:3]))
    kq = {"trang_thai": {"cancelled": "da_huy", "paused": "tam_dung"}.get(lan.get("status"), "xong"), "xong": ok, "loi": loi, "bo_qua": bo_qua}
    if loi_video:
        kq["loi_chi_tiet"] = loi_video[:3]
    if lan.get("note"):
        kq["ghi_chu"] = str(lan["note"])[:200]
    return kq


def _chay_quy_trinh(tham_so: dict) -> dict:
    """Chạy quy trình rồi CHỜ nó xong để ghi kết quả thật (trước đây trả ngay "đã bắt đầu" nên Điều phối luôn hiện thành công). Máy đang chạy quy trình
    khác thì quy trình vào hàng đợi của tab Quy trình (20/11/2026, trước đây lỗi 409) và việc này chờ cả lúc nó còn trong hàng: lần chờ mang sẵn mã của
    lần chạy sau này, nên `lan_chay` theo được từ lúc chờ tới lúc xong; bị bỏ khỏi hàng hoặc không bắt đầu được thì kết thúc với trạng thái tương ứng."""
    from backend.tu_dong_hoa.services import quy_trinh
    ma = tham_so["workflow_id"]
    if quy_trinh.dang_tam_dung(ma):
        return {"trang_thai": "tam_dung", "ghi_chu": "Quy trình đang tạm dừng: bấm Chạy tiếp ở Việc lịch › Xử lý video."}
    lan = quy_trinh.run_now(ma, "auto")
    mat = {**lan, "status": "khong_ro", "finished_at": time.time()}
    cuoi = cho_xong.cho(lambda: quy_trinh.lan_chay(ma, lan["id"]) or mat,
                        lambda t: t.get("finished_at") is not None and t.get("ranh", True))
    return _tong_ket(cuoi)


def _kiem_phien_ai(tham_so: dict) -> dict:
    """Kiểm đăng nhập các AI web đang dùng (27/11/2026): AI không qua hiện ở Cần chú ý để đăng nhập lại TRƯỚC giờ chạy đêm."""
    from backend.ai.services import kiem_phien_ai
    return kiem_phien_ai.chay()


def dang_ky_viec() -> None:
    lich_tang.dang_ky(TANG, "chay_quy_trinh", _chay_quy_trinh, "Chạy một quy trình (xử lý video chưa xử lý trong Kho)",
                      kiem_tra=_kiem_tra, tham_so_mau={"workflow_id": "<mã quy trình>", "giu_thanh_pham": 0}, ngoai_khung=_ngoai_khung)
    lich_tang.dang_ky(TANG, "kiem_phien_ai", _kiem_phien_ai,
                      "Kiểm đăng nhập các AI web đang dùng (mở trang từng AI, không gửi gì); AI mất phiên hiện ở Cần chú ý",
                      kiem_tra=lambda tham_so: {}, tham_so_mau={})
