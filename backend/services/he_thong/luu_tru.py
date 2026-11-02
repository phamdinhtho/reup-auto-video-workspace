"""Lưu trữ JSON cục bộ dùng chung (profiles, lịch, quy trình, cấu hình Studio, chỉ mục Kho)."""

import json
import os
from pathlib import Path
import uuid

from fastapi import HTTPException

from backend.services.he_thong import dong_bo_firebase


def tao_ma_moi() -> str:
    """Mã ngắn (12 ký tự hex) cho mục, tác vụ, lần chạy..."""
    return uuid.uuid4().hex[:12]


def doc_json(duong_dan: Path, noi_dung: str):
    """Đọc file JSON; chưa có file thì trả None. File hỏng thì lỗi 500, không ghi đè để người dùng tự kiểm tra."""
    try:
        return json.loads(duong_dan.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise HTTPException(500, f"Không đọc được {noi_dung} ({duong_dan.name})")


def ghi_rieng_tu(duong_dan: Path, van_ban: str) -> str:
    """Ghi file chỉ chủ sở hữu đọc được (quyền 600) ngay từ lúc tạo; dùng cho cookie và khoá API."""
    ma_tep = os.open(duong_dan, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(ma_tep, "w", encoding="utf-8") as tep:
        tep.write(van_ban)
    return str(duong_dan)


def ghi_json(duong_dan: Path, du_lieu, noi_dung: str, vi_tri: str = "thư mục data/") -> None:
    """Ghi JSON nguyên tử (ghi file tạm rồi đổi tên) để mất điện giữa chừng không làm hỏng file cũ."""
    file_tam = duong_dan.with_name(duong_dan.name + ".tmp")
    try:
        duong_dan.parent.mkdir(parents=True, exist_ok=True)
        file_tam.write_text(json.dumps(du_lieu, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(file_tam, duong_dan)
    except OSError:
        raise HTTPException(503, f"Không ghi được {noi_dung} (kiểm tra quyền ghi {vi_tri}).")
    dong_bo_firebase.sau_khi_ghi(duong_dan)   # bản sao lên Firebase (mặc định tắt, chỉ file trong danh sách trắng, không bao giờ ném lỗi)


# Tên bí danh để tương thích chuyển tiếp
