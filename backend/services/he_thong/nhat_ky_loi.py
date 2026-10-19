"""Nhật ký lỗi tập trung, kèm khối chẩn đoán có thể sao chép. Chỉ đọc dữ liệu đã có;
`gom_su_kien` là hàm thuần để dễ kiểm tra."""

import platform
import time

from backend.services.kho_video import kho
from backend.services.kho_video import crawl_kenh as luu_kenh
from backend.services.tu_dong_hoa import lich
from backend.services.tu_dong_hoa import quy_trinh

SO_SU_KIEN_TOI_DA = 200
CHI_TIET_TOI_DA = 300

LOAI_SU_KIEN = {"video": "Video", "studio": "Studio", "quy trình": "Quy trình", "lịch": "Lịch", "lưu kênh": "Lưu kênh"}


def _doi_sang_moc_thoi_gian(gia_tri) -> float:
    """Đổi giờ ISO hoặc epoch giây sang epoch; không đọc được thì trả 0 để xếp cuối danh sách."""
    if isinstance(gia_tri, (int, float)):
        return float(gia_tri)
    try:
        return time.mktime(time.strptime(str(gia_tri)[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return 0.0


def _tao_su_kien(loai, thoi_diem, tieu_de, chi_tiet, boi="", lien_ket=None):
    return {"kind": loai, "at": thoi_diem, "title": (tieu_de or "")[:200], "detail": (chi_tiet or "Không rõ lý do")[:CHI_TIET_TOI_DA], "by": boi or "", "href": lien_ket}


def gom_su_kien(cac_muc: list, lich_su_quy_trinh: list, lich_su_lich: list, cac_luot_luu_kenh: list) -> list:
    """Gom sự kiện lỗi mới nhất trước từ Kho, lịch sử quy trình, lịch và lưu kênh."""
    cac_su_kien = []
    for muc in cac_muc:
        if muc.get("missing") or muc.get("product"):
            continue
        dau_quy_trinh = muc.get("flow") or {}
        if dau_quy_trinh.get("status") == "error":
            cac_su_kien.append(_tao_su_kien("video", _doi_sang_moc_thoi_gian(dau_quy_trinh.get("at")), muc.get("title"), dau_quy_trinh.get("error"), dau_quy_trinh.get("by") or "", "library.html?open=" + muc["id"]))
    for muc in cac_muc:
        dau_gui = muc.get("publish") or {}
        if dau_gui.get("status") == "error" and not muc.get("missing"):
            cac_su_kien.append(_tao_su_kien("studio", _doi_sang_moc_thoi_gian(dau_gui.get("sent_at")), muc.get("title"), dau_gui.get("error"), dau_gui.get("page") or "", "library.html?open=" + muc["id"]))
    for ten_quy_trinh, cac_luot in lich_su_quy_trinh:
        for luot in cac_luot or []:
            thoi_diem = _doi_sang_moc_thoi_gian(luot.get("finished_at") or luot.get("started_at"))
            if luot.get("error"):
                cac_su_kien.append(_tao_su_kien("quy trình", thoi_diem, f"Quy trình {ten_quy_trinh} dừng vì lỗi", luot["error"], ten_quy_trinh, "schedule.html"))
            for muc in luot.get("items") or []:
                if muc.get("status") == "error":
                    cac_su_kien.append(_tao_su_kien("quy trình", thoi_diem, muc.get("title"), muc.get("error"), ten_quy_trinh, "schedule.html"))
    for luot in lich_su_lich or []:
        thoi_diem = _doi_sang_moc_thoi_gian(luot.get("finished_at") or luot.get("started_at"))
        if luot.get("error"):
            cac_su_kien.append(_tao_su_kien("lịch", thoi_diem, "Lấy video theo lịch dừng vì lỗi", luot["error"], "", "schedule.html"))
        for muc in luot.get("items") or []:
            if muc.get("status") == "error" and muc.get("error"):
                cac_su_kien.append(_tao_su_kien("lịch", thoi_diem, f"Lấy video từ kênh {muc.get('name') or ''}", muc["error"], "", "schedule.html"))
    for luot in cac_luot_luu_kenh or []:
        thoi_diem = _doi_sang_moc_thoi_gian(luot.get("finished_at") or luot.get("created"))
        for loi in luot.get("errors") or []:
            cac_su_kien.append(_tao_su_kien("lưu kênh", thoi_diem, loi.get("title") or f"Lưu kênh {luot.get('name') or ''}", loi.get("error"), luot.get("name") or "", "saved.html"))
    cac_su_kien.sort(key=lambda su_kien: su_kien["at"], reverse=True)
    cac_khoa, ket_qua = set(), []
    for su_kien in cac_su_kien:                              # cùng video, cùng lý do thì chỉ giữ lần mới nhất
        khoa = (su_kien["title"], su_kien["detail"][:80])
        if khoa in cac_khoa:
            continue
        cac_khoa.add(khoa)
        ket_qua.append(su_kien)
    return ket_qua[:SO_SU_KIEN_TOI_DA]


def _phien_ban_cong_cu() -> list:
    """Phiên bản và khả năng của máy chạy: đủ để đoán nguyên nhân, không có đường dẫn hay tên người dùng."""
    cac_dong = [f"Python {platform.python_version()} · {platform.system()} {platform.release()}"]
    try:
        import yt_dlp
        cac_dong.append(f"yt-dlp {yt_dlp.version.__version__}")
    except Exception:
        cac_dong.append("yt-dlp: không đọc được phiên bản")
    try:
        from backend.services.giong_noi import long_tieng
        from backend.services.he_thong.co_so_tac_vu import EDITOR_ENABLED
        cac_dong.append(f"ffmpeg (dựng, chỉnh sửa): {'sẵn sàng' if EDITOR_ENABLED else 'chưa có'}")
        cac_dong.append(f"Giọng đọc edge-tts: {'đã cài' if long_tieng._tts_installed() else 'chưa cài'} · nhận dạng giọng nói: {'sẵn sàng' if quy_trinh._stt_ready() else 'chưa có'}")
    except Exception:
        pass
    return cac_dong


def tao_chan_doan(cac_su_kien: list, gioi_han: int = 10, hien_tai: float | None = None) -> str:
    """Khối chữ để sao chép: thông tin máy và vài lỗi gần nhất."""
    hien_tai = time.time() if hien_tai is None else hien_tai
    cac_dong = ["AutoReup · chẩn đoán", time.strftime("Lúc %Y-%m-%d %H:%M:%S", time.localtime(hien_tai)), *_phien_ban_cong_cu(), ""]
    if not cac_su_kien:
        cac_dong.append("Không có lỗi nào được ghi nhận.")
    else:
        cac_dong.append(f"{min(gioi_han, len(cac_su_kien))} lỗi gần nhất (trên tổng {len(cac_su_kien)}):")
        for su_kien in cac_su_kien[:gioi_han]:
            luc_xay_ra = time.strftime("%d/%m %H:%M", time.localtime(su_kien["at"])) if su_kien["at"] else "--"
            boi = f" [{su_kien['by']}]" if su_kien["by"] else ""
            cac_dong.append(f"- {luc_xay_ra} {LOAI_SU_KIEN.get(su_kien['kind'], su_kien['kind'])}{boi}: {su_kien['title']} -> {su_kien['detail']}")
    return "\n".join(cac_dong)


def chup_nhat_ky_loi() -> dict:
    cac_muc = [kho.public_item(muc) for muc in kho.list_items()]
    lich_su_quy_trinh = [(mot_quy_trinh.get("name") or "", mot_quy_trinh.get("history") or []) for mot_quy_trinh in quy_trinh._load()]
    cac_su_kien = gom_su_kien(cac_muc, lich_su_quy_trinh, lich._load_state().get("history") or [], luu_kenh.list_crawls())
    return {"events": cac_su_kien, "diagnostics": tao_chan_doan(cac_su_kien), "kinds": LOAI_SU_KIEN, "now": time.time()}
