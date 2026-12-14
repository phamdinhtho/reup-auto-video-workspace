"""Lưu trữ dùng chung (profiles, lịch, quy trình, cấu hình Studio, chỉ mục Kho): giao diện đọc/ghi cả tài liệu JSON. Sáu nơi trong `csdl_chinh` nằm trong SQLite
(cơ sở dữ liệu chính từ 06/11/2026); file khác vẫn là JSON cục bộ."""

import json
import os
from pathlib import Path
import threading
import time
import uuid

from fastapi import HTTPException

from backend.database import csdl_chinh, dong_bo_firebase


# Windows từ chối đổi tên đè lên file đang được đọc, và từ chối đọc file đang bị đổi tên (14/12/2026: giao diện hỏi trạng thái Claude đúng lúc Claude trả lời xong,
# ghi cấu hình báo 503 làm hỏng cả bước gắn nhãn cảm xúc). Mỗi file một khoá để trong app đọc và đổi tên lần lượt; chương trình ngoài (diệt virus quét file vừa
# đọc, sao lưu) cũng giữ file vài chục mili giây nên phải thử lại NGAY TRONG khoá: nhả khoá ra thì lượt đọc kế lại khiến file bị quét tiếp.
_khoa_tep: dict[str, threading.Lock] = {}
CHO_FILE_BAN = (0.01, 0.02, 0.05, 0.1, 0.2, 0.4, 0.8)


def _khi_ranh(duong_dan: Path, viec):
    """Chạy `viec()` (đọc hoặc đổi tên đè lên `duong_dan`) trong khoá của file đó; file đang bận (PermissionError) thì thử lại tới hết `CHO_FILE_BAN`."""
    with _khoa_tep.setdefault(os.path.normcase(duong_dan), threading.Lock()):
        for cho in CHO_FILE_BAN:
            try:
                return viec()
            except PermissionError:
                time.sleep(cho)
        return viec()


def tao_ma_moi() -> str:
    """Mã ngắn (12 ký tự hex) cho mục, tác vụ, lần chạy..."""
    return uuid.uuid4().hex[:12]


def doc_json(duong_dan: Path, noi_dung: str):
    """Đọc file JSON; chưa có file thì trả None. File hỏng thì lỗi 500, không ghi đè để người dùng tự kiểm tra.
    Dữ liệu do SQLite giữ (xem csdl_chinh) thì đọc bản trong bộ nhớ; chưa chuyển/đọc được thì lỗi 503, không bao giờ trả None.
    Dữ liệu do Firebase giữ (chế độ CHÍNH cũ, chỉ còn khi SQLITE_CHINH=0) thì làm như trước."""
    nut_sql = csdl_chinh.nut_cua(duong_dan)
    if nut_sql:
        van_ban = csdl_chinh.doc(nut_sql)
        try:
            return None if van_ban is None else json.loads(van_ban)   # mỗi lần một bản mới, như đọc file: người gọi được tự do sửa
        except ValueError:
            raise HTTPException(500, f"Không đọc được {noi_dung} (dữ liệu trong cơ sở dữ liệu hỏng)") from None
    nut = dong_bo_firebase.nut_chinh(duong_dan)
    if nut:
        van_ban = dong_bo_firebase.doc_chinh(nut)
        try:
            return None if van_ban is None else json.loads(van_ban)   # mỗi lần một bản mới, như đọc file: người gọi được tự do sửa
        except ValueError:
            raise HTTPException(500, f"Không đọc được {noi_dung} (dữ liệu trên Firebase hỏng)") from None
    try:
        return json.loads(_khi_ranh(duong_dan, lambda: duong_dan.read_text(encoding="utf-8")))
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
    """Ghi JSON nguyên tử (ghi file tạm rồi đổi tên) để mất điện giữa chừng không làm hỏng file cũ.
    Dữ liệu do SQLite giữ thì ghi vào cơ sở dữ liệu (xong mới trả); do Firebase giữ (chế độ cũ) thì đổi bản trong bộ nhớ rồi xếp hàng gửi lên Firebase."""
    nut_sql = csdl_chinh.nut_cua(duong_dan)
    if nut_sql:
        csdl_chinh.ghi(nut_sql, json.dumps(du_lieu, ensure_ascii=False, separators=(",", ":")))
        return
    nut = dong_bo_firebase.nut_chinh(duong_dan)
    if nut:
        dong_bo_firebase.ghi_chinh(nut, json.dumps(du_lieu, ensure_ascii=False, separators=(",", ":")))
        return
    file_tam = duong_dan.with_name(f"{duong_dan.name}.{uuid.uuid4().hex[:8]}.tmp")      # tên riêng: hai luồng cùng ghi không giẫm lên file tạm của nhau
    try:
        duong_dan.parent.mkdir(parents=True, exist_ok=True)
        file_tam.write_text(json.dumps(du_lieu, ensure_ascii=False, indent=2), encoding="utf-8")
        _khi_ranh(duong_dan, lambda: os.replace(file_tam, duong_dan))
    except OSError:
        try:
            file_tam.unlink(missing_ok=True)
        except OSError:
            pass
        raise HTTPException(503, f"Không ghi được {noi_dung} (kiểm tra quyền ghi {vi_tri}).")
    dong_bo_firebase.sau_khi_ghi(duong_dan)   # bản sao lên Firebase (mặc định tắt, chỉ file trong danh sách trắng, không bao giờ ném lỗi)


def chu_ky_file(duong_dan: Path):
    """Chữ ký đổi mỗi khi dữ liệu đổi, để làm bộ nhớ đệm: (mtime, size) của file; file do Firebase giữ thì (phiên bản, độ dài) trong bộ nhớ.
    None nếu chưa có file / chưa nạp."""
    nut_sql = csdl_chinh.nut_cua(duong_dan)
    if nut_sql:
        return csdl_chinh.chu_ky(nut_sql)
    nut = dong_bo_firebase.nut_chinh(duong_dan)
    if nut:
        return dong_bo_firebase.chu_ky_chinh(nut)
    try:
        st = duong_dan.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


# Tên bí danh để tương thích chuyển tiếp
