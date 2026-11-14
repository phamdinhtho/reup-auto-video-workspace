"""Ước tính thời gian xử lý trước khi bấm chạy, học từ các lần chạy thật trên máy này.

Mỗi lần nhận dạng giọng nói hoặc tác vụ lồng tiếng xong, `ghi_lan_chay` lưu (độ dài video, thời gian thực tế) vào
`data/timings.json`. `uoc_tinh` lấy trung vị tỉ lệ xử lý từ các mẫu gần đây; chưa có mẫu thì dùng hệ số khởi điểm.
Chỉ là gợi ý cho người dùng: lỗi đọc/ghi file không bao giờ làm hỏng việc xử lý video.
"""

import os
from pathlib import Path
import statistics
import threading
import time

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.kho_video.services import kho
from backend.shared.du_lieu.luu_tru import doc_json, ghi_json

FILE_THOI_GIAN = Path(os.environ.get("TIMINGS_FILE") or THU_MUC_DU_LIEU / "timings.json")

LOAI_TAC_VU = ("asr", "job")           # asr: nhận dạng giọng nói; job: dịch + đọc + dựng video
SO_MAU_TOI_DA = 40                     # mẫu giữ lại cho mỗi loại (cũ bị bỏ dần)
DO_DAI_VIDEO_TOI_THIEU = 5             # video quá ngắn thì tỉ lệ nhiễu, bỏ qua
TI_LE_TOI_DA = 30                      # tác vụ tạm dừng nhiều giờ rồi chạy tiếp: không ghi mẫu
# Hệ số khởi điểm (giây xử lý cho mỗi giây video): whisper small có cờ nhanh ~0,4 đến 0,6; một ngôn ngữ lồng + dựng ~1,0
HE_SO_MAC_DINH = {"asr": 0.5, "job": 1.0}

_khoa = threading.Lock()


def _doc_mau() -> dict:
    try:
        du_lieu = doc_json(FILE_THOI_GIAN, "file thời gian xử lý") or {}
    except Exception:
        return {}
    return du_lieu if isinstance(du_lieu, dict) else {}


def ghi_lan_chay(loai: str, do_dai_video: float | None, thoi_gian_xu_ly: float, so_ngon_ngu: int = 1) -> None:
    """Ghi một lần chạy thật; số ngôn ngữ bằng 1 với nhận dạng giọng."""
    try:
        if loai not in LOAI_TAC_VU or not do_dai_video or do_dai_video < DO_DAI_VIDEO_TOI_THIEU or thoi_gian_xu_ly <= 0:
            return
        so_ngon_ngu = max(1, int(so_ngon_ngu or 1))
        ti_le = thoi_gian_xu_ly / (do_dai_video * so_ngon_ngu)
        if ti_le > TI_LE_TOI_DA:
            return
        with _khoa:
            du_lieu = _doc_mau()
            cac_mau = [mau for mau in du_lieu.get(loai, []) if isinstance(mau, dict)]
            cac_mau.append({"ratio": round(ti_le, 4), "langs": so_ngon_ngu, "video": round(do_dai_video, 1), "took": round(thoi_gian_xu_ly, 1),
                         "at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())})
            du_lieu[loai] = cac_mau[-SO_MAU_TOI_DA:]
            ghi_json(FILE_THOI_GIAN, du_lieu, "file thời gian xử lý")
    except Exception:
        pass


def ti_le_trung_binh(loai: str) -> tuple:
    """Trả (giây xử lý cho mỗi giây video mỗi ngôn ngữ, số mẫu); chưa có mẫu thì dùng hệ số khởi điểm."""
    cac_ti_le = [mau["ratio"] for mau in _doc_mau().get(loai, []) if isinstance(mau, dict) and isinstance(mau.get("ratio"), (int, float))]
    if not cac_ti_le:
        return HE_SO_MAC_DINH[loai], 0
    return float(statistics.median(cac_ti_le)), len(cac_ti_le)


def _can_nhan_dang(item: dict) -> bool:
    """Chưa có lời gốc lưu sẵn và không phải YouTube (YouTube lấy phụ đề có sẵn, gần như tức thì). Đã có chữ OCR thô thì cũng không phải đọc lại hình."""
    if kho.get_cues(item["id"]) or kho.get_cues_tho(item["id"]):
        return False
    return (item.get("platform") or "") != "YouTube"


def uoc_tinh(ma_muc_kho: list, so_ngon_ngu: int) -> dict:
    """Ước tính cho danh sách mục Kho; dữ liệu trả về giữ nguyên hợp đồng API hiện tại."""
    so_ngon_ngu = max(1, min(int(so_ngon_ngu or 1), 16))
    ti_le_nhan_dang, so_mau_nhan_dang = ti_le_trung_binh("asr")
    ti_le_tac_vu, so_mau_tac_vu = ti_le_trung_binh("job")
    cac_muc, tong_nhan_dang, tong_tac_vu = [], 0.0, 0.0
    for ma_muc in ma_muc_kho:
        muc = kho.get_item(ma_muc)
        if not muc:
            continue
        do_dai = float(muc.get("duration") or 0)
        thoi_gian_nhan_dang = do_dai * ti_le_nhan_dang if _can_nhan_dang(muc) else 0.0
        thoi_gian_tac_vu = do_dai * ti_le_tac_vu * so_ngon_ngu
        tong_nhan_dang += thoi_gian_nhan_dang
        tong_tac_vu += thoi_gian_tac_vu
        cac_muc.append({"id": ma_muc, "sec": round(thoi_gian_nhan_dang + thoi_gian_tac_vu), "asr": thoi_gian_nhan_dang > 0})
    return {"total": round(tong_nhan_dang + tong_tac_vu), "asr": round(tong_nhan_dang), "job": round(tong_tac_vu), "items": cac_muc,
            "samples": {"asr": so_mau_nhan_dang, "job": so_mau_tac_vu}, "learned": bool(so_mau_tac_vu)}
