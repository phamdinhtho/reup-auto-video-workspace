"""Sao lưu và khôi phục cấu hình: kênh đã lưu, quy trình theo lịch, lịch lấy video, cấu hình Studio.

Chỉ gồm cấu hình người dùng đã dựng công phu và khó dựng lại. KHÔNG bao giờ gồm cookie, khoá API, hồ sơ đăng nhập trình
duyệt, trạng thái chống chặn của nền tảng, và không gồm video hay lịch sử chạy. Khôi phục kiểm tra từng phần bằng đúng các
quy tắc của lúc tạo, bỏ phần không hợp lệ và báo lại, ghi đè phần hợp lệ sau khi chép file cũ sang `.bak`."""

import shutil
import time

from fastapi import HTTPException
from pydantic import ValidationError

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions, WorkflowSchedule
from backend.database import csdl_chinh
from backend.kho_video.services import kho
from backend.kho_video.services import kenh as dich_vu_kenh
from backend.tu_dong_hoa.services import lich as dich_vu_lich
from backend.tu_dong_hoa.services import gui_studio as dich_vu_studio
from backend.tu_dong_hoa.services import quy_trinh as dich_vu_quy_trinh

TEN_UNG_DUNG = "AutoReup"
PHIEN_BAN = 1
KICH_THUOC_TOI_DA = 2 * 1024 * 1024   # bản sao lưu hợp lệ chỉ vài chục KB; lớn hơn nhiều là file sai
CAC_PHAN = ("profiles", "workflows", "schedule", "studio")


def tao_ban_sao_cau_hinh() -> dict:
    """Bản sao lưu cấu hình hiện tại (JSON thuần, không có bí mật)."""
    with dich_vu_kenh._profiles_lock:
        cac_kenh = dich_vu_kenh._load_profiles()
    with dich_vu_quy_trinh._lock:
        cac_quy_trinh = [{khoa: gia_tri for khoa, gia_tri in quy_trinh.items() if khoa != "history"} for quy_trinh in dich_vu_quy_trinh._load()]
    with dich_vu_lich._lock:
        trang_thai_lich = dich_vu_lich._load_state()
    return {
        "app": TEN_UNG_DUNG, "version": PHIEN_BAN, "created": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        "profiles": cac_kenh, "workflows": cac_quy_trinh,
        "schedule": {"auto": trang_thai_lich["auto"], "channels": trang_thai_lich["channels"]},
        "studio": dich_vu_studio._load_cfg(),
    }


def _luu_ban_du_phong(duong_dan) -> None:
    """Giữ bản cũ cạnh file (`<tên>.bak`) trước khi ghi đè; lỗi chép không chặn khôi phục."""
    try:
        if duong_dan.is_file():
            shutil.copyfile(duong_dan, duong_dan.with_name(duong_dan.name + ".bak"))
    except OSError:
        pass


def _lam_sach_cac_kenh(du_lieu) -> tuple:
    cac_kenh, so_bo_qua, ma_da_gap, lien_ket_da_gap = [], 0, set(), set()
    for kenh in du_lieu if isinstance(du_lieu, list) else []:
        if len(cac_kenh) >= dich_vu_kenh.PROFILES_MAX:
            so_bo_qua += 1
            continue
        ma_kenh, lien_ket = (kenh or {}).get("id") if isinstance(kenh, dict) else None, (kenh or {}).get("url") if isinstance(kenh, dict) else None
        if not (isinstance(ma_kenh, str) and 0 < len(ma_kenh) <= 64 and isinstance(lien_ket, str)):
            so_bo_qua += 1
            continue
        try:
            nen_tang, lien_ket_chuan = dich_vu_kenh.normalize_profile_url(lien_ket)
        except HTTPException:
            so_bo_qua += 1
            continue
        if ma_kenh in ma_da_gap or lien_ket_chuan in lien_ket_da_gap:
            so_bo_qua += 1
            continue
        ma_da_gap.add(ma_kenh)
        lien_ket_da_gap.add(lien_ket_chuan)
        anh_dai_dien = kenh.get("avatar")
        muc_kenh = {"id": ma_kenh, "platform": nen_tang, "url": lien_ket_chuan, "name": str(kenh.get("name") or "")[:100] or lien_ket_chuan.rstrip("/").rsplit("/", 1)[-1],
                    "avatar": anh_dai_dien if isinstance(anh_dai_dien, str) and anh_dai_dien.startswith("https://") and len(anh_dai_dien) <= 500 else None,
                    "added_at": str(kenh.get("added_at") or "")[:40] or None, "last_checked_at": kenh.get("last_checked_at") if isinstance(kenh.get("last_checked_at"), str) else None,
                    "seen_ids": [str(ma_video)[:100] for ma_video in (kenh.get("seen_ids") or [])[:500]] if isinstance(kenh.get("seen_ids"), list) else []}
        if isinstance(kenh.get("crawled_to"), int) and kenh["crawled_to"] > 0:
            muc_kenh["crawled_to"], muc_kenh["crawl_complete"] = kenh["crawled_to"], bool(kenh.get("crawl_complete"))
        if isinstance(kenh.get("crawled_at"), (int, float)):
            muc_kenh["crawled_at"] = float(kenh["crawled_at"])
        cac_kenh.append(muc_kenh)
    return cac_kenh, so_bo_qua


def _lam_sach_cac_quy_trinh(du_lieu) -> tuple:
    cac_quy_trinh, so_bo_qua, ma_da_gap = [], 0, set()
    for quy_trinh in du_lieu if isinstance(du_lieu, list) else []:
        try:
            if len(cac_quy_trinh) >= dich_vu_quy_trinh.MAX_WORKFLOWS or not isinstance(quy_trinh, dict):
                raise ValueError
            ma_quy_trinh = quy_trinh.get("id")
            if not (isinstance(ma_quy_trinh, str) and 0 < len(ma_quy_trinh) <= 64) or ma_quy_trinh in ma_da_gap:
                raise ValueError
            tuy_chon_goc = WorkflowOptions(**(quy_trinh.get("options") or {}))
            tuy_chon = dich_vu_quy_trinh._options_dict(tuy_chon_goc)
            lich_goc = WorkflowSchedule(**{khoa: gia_tri for khoa, gia_tri in (quy_trinh.get("schedule") or {}).items() if khoa in WorkflowSchedule.model_fields})
            lich = dich_vu_quy_trinh._apply_schedule({}, lich_goc.model_dump(exclude_none=True))
            ten_quy_trinh = str(quy_trinh.get("name") or "").strip()[:60]
            if not ten_quy_trinh:
                raise ValueError
            gioi_han = max(1, min(50, int(quy_trinh.get("limit") or 5)))
        except (ValueError, TypeError, ValidationError, HTTPException):
            so_bo_qua += 1
            continue
        ma_da_gap.add(ma_quy_trinh)
        cac_quy_trinh.append({"id": ma_quy_trinh, "name": ten_quy_trinh, "options": tuy_chon, "sources": dich_vu_quy_trinh._clean_sources(quy_trinh.get("sources")), "limit": gioi_han,
                              "schedule": lich, "crawl": dich_vu_quy_trinh._clean_crawl(quy_trinh.get("crawl")), "created_at": str(quy_trinh.get("created_at") or "")[:30] or None})
    return cac_quy_trinh, so_bo_qua


def _lam_sach_lich(du_lieu, cac_ma_kenh: set) -> dict | None:
    if not isinstance(du_lieu, dict):
        return None
    tu_dong = dich_vu_lich._default_state()["auto"]
    for khoa, gia_tri in (du_lieu.get("auto") or {}).items():
        if khoa in tu_dong and khoa != "next_run":
            tu_dong[khoa] = gia_tri
    if tu_dong.get("mode") not in ("interval", "daily"):
        tu_dong["mode"] = "interval"
    tu_dong["enabled"] = bool(tu_dong.get("enabled"))
    try:
        tu_dong["every_hours"] = max(1, min(168, int(tu_dong.get("every_hours") or 6)))
        gio, phut = (int(moc) for moc in str(tu_dong.get("at") or "08:00").split(":"))
        tu_dong["at"] = f"{gio:02d}:{phut:02d}" if 0 <= gio < 24 and 0 <= phut < 60 else "08:00"
    except (ValueError, TypeError):
        tu_dong["every_hours"], tu_dong["at"] = 6, "08:00"
    tu_dong["next_run"] = dich_vu_lich._next_run(tu_dong, time.time()) if tu_dong["enabled"] else None
    cac_kenh = {}
    for ma_kenh, cau_hinh in (du_lieu.get("channels") or {}).items():
        if ma_kenh in cac_ma_kenh and isinstance(cau_hinh, dict):
            cac_kenh[ma_kenh] = {"enabled": bool(cau_hinh.get("enabled")), "limit": max(1, min(200, int(cau_hinh.get("limit") or dich_vu_lich.DEFAULT_LIMIT)))}
    return {"auto": tu_dong, "channels": cac_kenh}


def _lam_sach_cau_hinh_studio(du_lieu) -> dict | None:
    if not isinstance(du_lieu, dict):
        return None
    lien_ket = str(du_lieu.get("url") or "").strip()
    dich_vu_studio._endpoint(lien_ket)
    return {"url": lien_ket.rstrip("/"), "page": str(du_lieu.get("page") or "")[:40],
            "targets": [dich_dang for dich_dang in dict.fromkeys(du_lieu.get("targets") or []) if dich_dang in dich_vu_studio.TARGETS]}


def khoi_phuc_cau_hinh(ban_sao: dict) -> dict:
    """Khôi phục các phần có trong bản sao lưu, trả số mục đã khôi phục/bỏ qua và ghi chú."""
    kho.require_library()
    if not isinstance(ban_sao, dict) or ban_sao.get("app") != TEN_UNG_DUNG:
        raise HTTPException(400, "Đây không phải file sao lưu của AutoReup.")
    if not isinstance(ban_sao.get("version"), int) or ban_sao["version"] > PHIEN_BAN:
        raise HTTPException(400, "File sao lưu thuộc phiên bản mới hơn bản AutoReup này, hãy cập nhật AutoReup trước.")
    if dich_vu_quy_trinh._active:
        raise HTTPException(409, "Đang có quy trình chạy, hãy chờ xong hoặc huỷ trước khi khôi phục.")
    cac_phan_da_khoi_phuc, cac_phan_bo_qua, ghi_chu = {}, {}, []
    if csdl_chinh.nut_cua(dich_vu_kenh.PROFILES_FILE):                                          # dữ liệu nằm trong SQLite nên không có file để chép `.bak`: chụp cả DB trước khi ghi đè
        try:
            csdl_chinh.sao_luu(time.strftime("autoreup-%Y%m%d-%H%M%S.db"))
        except Exception:
            pass                                                  # lỗi chụp không chặn khôi phục (đã có bản sao lưu hằng ngày)

    if "profiles" in ban_sao:
        cac_kenh, so_bo_qua = _lam_sach_cac_kenh(ban_sao["profiles"])
        with dich_vu_kenh._profiles_lock:
            _luu_ban_du_phong(dich_vu_kenh.PROFILES_FILE)
            dich_vu_kenh._save_profiles(cac_kenh)
        cac_phan_da_khoi_phuc["profiles"], cac_phan_bo_qua["profiles"] = len(cac_kenh), so_bo_qua
    with dich_vu_kenh._profiles_lock:
        cac_ma_kenh_da_luu = {kenh["id"] for kenh in dich_vu_kenh._load_profiles()}

    if "workflows" in ban_sao:
        cac_quy_trinh, so_bo_qua = _lam_sach_cac_quy_trinh(ban_sao["workflows"])
        with dich_vu_quy_trinh._lock:
            _luu_ban_du_phong(dich_vu_quy_trinh.WORKFLOWS_FILE)
            dich_vu_quy_trinh._save(cac_quy_trinh)
        cac_phan_da_khoi_phuc["workflows"], cac_phan_bo_qua["workflows"] = len(cac_quy_trinh), so_bo_qua
        ghi_chu.append("Lịch sử chạy của quy trình không nằm trong bản sao lưu.")

    if "schedule" in ban_sao:
        lich_da_lam_sach = _lam_sach_lich(ban_sao["schedule"], cac_ma_kenh_da_luu)
        if lich_da_lam_sach is not None:
            with dich_vu_lich._lock:
                trang_thai_lich = dich_vu_lich._load_state()
                _luu_ban_du_phong(dich_vu_lich.SCHEDULE_FILE)
                dich_vu_lich._save_state({**trang_thai_lich, "auto": lich_da_lam_sach["auto"], "channels": lich_da_lam_sach["channels"]})
            cac_phan_da_khoi_phuc["schedule"] = len(lich_da_lam_sach["channels"])

    if "studio" in ban_sao:
        try:
            cau_hinh_studio = _lam_sach_cau_hinh_studio(ban_sao["studio"])
        except HTTPException as loi:
            cau_hinh_studio = None
            ghi_chu.append(f"Bỏ qua cấu hình Studio: {loi.detail}")
        if cau_hinh_studio is not None:
            with dich_vu_studio._lock:
                _luu_ban_du_phong(dich_vu_studio.STUDIO_FILE)
                dich_vu_studio._save_cfg(cau_hinh_studio)
            cac_phan_da_khoi_phuc["studio"] = 1
    if not cac_phan_da_khoi_phuc:
        raise HTTPException(400, "File sao lưu không có phần nào khôi phục được.")
    return {"restored": cac_phan_da_khoi_phuc, "skipped": {khoa: gia_tri for khoa, gia_tri in cac_phan_bo_qua.items() if gia_tri}, "notes": ghi_chu}
