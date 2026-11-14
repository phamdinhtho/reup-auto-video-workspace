"""Chuyển cấu hình CŨ của quy trình (trước 06/11/2026 quy trình còn tự lấy video từ kênh và tự đăng) sang đúng tầng:

- "Lấy video từ kênh" (`crawl.profiles`)  -> mỗi kênh một việc lịch TẮT của tầng Lưu trữ (`crawl_mot_kenh`). Danh sách kênh vẫn ở lại quy trình, nhưng chỉ còn
  là NGUỒN (quy trình xử lý các video đã lấy từ những kênh đó), không còn tải gì.
- "Đăng bằng trình duyệt" (`options.dang`) -> một việc lịch TẮT của tầng Studio (`dang_thanh_pham`) chỉ cho thành phẩm của chính quy trình đó (tham số
  `quy_trinh`), đúng các nơi đăng cũ. Việc đăng là công khai nên TẮT sẵn: người dùng tự bật.

Chỉ chạy MỘT lần (dấu `DAU` trong cơ sở dữ liệu lịch; chỉ đặt khi không có ghi chú lỗi, lỗi thì lần khởi động sau thử lại), việc trùng loại và tham số không tạo
lại, và chỉ gỡ cấu hình cũ khi việc mới đã có. Chụp cả cơ sở dữ liệu trước khi sửa (data/backup/autoreup-<ngày giờ>.db)."""

import logging
import time

from fastapi import HTTPException

from backend.he_thong.services import lich_tang
from backend.shared.du_lieu import csdl_chinh

log = logging.getLogger("autoreup.tang")
DAU = "da_chuyen_cau_hinh_quy_trinh_cu"


def _da_co(tang: str, loai: str, tham_so: dict) -> bool:
    return any(v["loai"] == loai and v["tham_so"] == tham_so for v in lich_tang.danh_sach(tang))


def _tao(tang: str, loai: str, ten: str, tham_so: dict) -> str:
    """Tạo việc TẮT nếu chưa có việc y hệt. Trả "moi", "co_san" hoặc ném HTTPException khi tham số không hợp lệ."""
    if _da_co(tang, loai, tham_so):
        return "co_san"
    lich_tang.tao(tang, loai, ten[:80], bat=False, che_do="khoang", moi_gio=6, tham_so=tham_so)
    return "moi"


def chuyen() -> dict:
    """Trả {"kenh": số việc lấy video đã tạo, "dang": số việc đăng đã tạo, "ghi_chu": [...]}; {} nếu không có gì để chuyển."""
    from backend.kho_video.services.kenh import _load_profiles
    from backend.tu_dong_hoa.services import quy_trinh
    if lich_tang.lay_meta(DAU):
        return {}
    with quy_trinh._lock:
        wfs = quy_trinh._load()
    can = [w for w in wfs if ((w.get("options") or {}).get("dang") or {}).get("dich") or (w.get("crawl") or {}).get("profiles")]
    ra = {"kenh": 0, "dang": 0, "ghi_chu": []}
    ghi = ra["ghi_chu"].append
    if not can:
        lich_tang.dat_meta(DAU, time.strftime("%Y-%m-%dT%H:%M:%S"))
        return {}
    if csdl_chinh.nut_cua(quy_trinh.WORKFLOWS_FILE):
        try:
            csdl_chinh.sao_luu(time.strftime("autoreup-%Y%m%d-%H%M%S.db"))
        except HTTPException as loi:
            ghi(f"Không chụp được cơ sở dữ liệu trước khi chuyển: {loi.detail}")
    kenh_theo_ma = {p.get("id"): p for p in _load_profiles()}
    da_xong_dang = set()
    for w in can:
        ten_qt = w.get("name") or "Quy trình"
        # lấy video từ kênh -> tầng Lưu trữ
        cfg = w.get("crawl") or {}
        gioi_han = max(1, min(200, int(cfg.get("limit") or 20)))
        for pid in cfg.get("profiles") or []:
            p = kenh_theo_ma.get(pid)
            if not p:
                ghi(f"«{ten_qt}»: kênh {pid} đã bị xoá khỏi Kênh đã lưu, bỏ qua.")
                continue
            try:
                kq = _tao("luu_tru", "crawl_mot_kenh", f"Lấy video: {p.get('name') or pid} ({ten_qt})", {"profile_id": pid, "limit": gioi_han})
                ra["kenh"] += kq == "moi"
            except HTTPException as loi:
                ghi(f"«{ten_qt}»: chưa tạo được việc lấy video kênh {p.get('name') or pid} ({loi.detail}).")
        # đăng -> tầng Studio
        dang = (w.get("options") or {}).get("dang") or {}
        if dang.get("dich"):
            try:
                kq = _tao("studio", "dang_thanh_pham", f"Đăng thành phẩm: {ten_qt}",
                          {"dich_ids": list(dang["dich"]), "limit": 2, "nhan_ai": bool(dang.get("nhan_ai")), "quy_trinh": ten_qt[:80]})
                ra["dang"] += kq == "moi"
                da_xong_dang.add(w["id"])
            except HTTPException as loi:
                ghi(f"«{ten_qt}»: chưa tạo được việc đăng ({loi.detail}); cấu hình đăng cũ được giữ lại để chuyển lần sau.")
    if da_xong_dang:
        with quy_trinh._lock:                                    # gỡ cấu hình đăng cũ khỏi quy trình CHỈ cho phần đã có việc mới (danh sách kênh ở lại làm nguồn)
            wfs = quy_trinh._load()
            for w in wfs:
                if w.get("id") in da_xong_dang:
                    w["options"] = {**(w.get("options") or {}), "dang": None}
            quy_trinh._save(wfs)
    if not ra["ghi_chu"]:
        lich_tang.dat_meta(DAU, time.strftime("%Y-%m-%dT%H:%M:%S"))
    log.info("Đã chuyển cấu hình cũ của quy trình sang tầng Lưu trữ / Studio: %s", ra)
    return ra
