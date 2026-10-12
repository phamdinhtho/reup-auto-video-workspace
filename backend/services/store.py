"""Lưu trữ JSON cục bộ dùng chung (profiles, lịch, quy trình, cấu hình Studio, chỉ mục Kho)."""

import json
import os
from pathlib import Path
import uuid

from fastapi import HTTPException


def new_id() -> str:
    """Mã ngắn (12 ký tự hex) cho mục, tác vụ, lần chạy..."""
    return uuid.uuid4().hex[:12]


def read_json(path: Path, what: str):
    """Đọc file JSON; chưa có file thì trả None. File hỏng thì lỗi 500, không ghi đè để người dùng tự kiểm tra."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise HTTPException(500, f"Không đọc được {what} ({path.name})")


def write_private(path: Path, text: str) -> str:
    """Ghi file chỉ chủ sở hữu đọc được (quyền 600) ngay từ lúc tạo; dùng cho cookie và khoá API."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    return str(path)


def write_json(path: Path, data, what: str, where: str = "thư mục data/") -> None:
    """Ghi JSON nguyên tử (ghi file tạm rồi đổi tên) để mất điện giữa chừng không làm hỏng file cũ."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        raise HTTPException(503, f"Không ghi được {what} (kiểm tra quyền ghi {where}).")
