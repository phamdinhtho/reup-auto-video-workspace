"""Công tắc các nguồn lấy lời gốc dùng AI (trang AI dịch, tab "Lấy lời từ video"), lưu ở `data/loi_goc.json`.

- `grok_nghe` (MẶC ĐỊNH BẬT, người dùng 13/11/2026: "Grok nghe được âm thanh, công tắc mặc định mở"): gửi ÂM THANH của video cho Grok nghe để lấy lời gốc VÀ cảm xúc từng
  câu (xem `phu_de_grok`). Cần Grok đã đăng nhập; chưa đăng nhập hoặc Grok lỗi thì rơi xuống các nguồn sau như cũ.
- `ocr_ai` (MẶC ĐỊNH TẮT, người dùng: "OCR phụ đề qua AI tắt chứ không bỏ"): đọc chữ in trên hình bằng AI (Grok / DeepSeek / Meta AI, xem `doc_chu`) khi tự chọn nguồn lời gốc của
  video có phụ đề cứng. Tắt thì video có phụ đề cứng cũng lấy lời từ âm thanh. KHÔNG ảnh hưởng việc người dùng chủ động bấm đọc chữ trên hình ở các nút riêng.

Biến môi trường ghi đè (ưu tiên hơn file): `LOI_GOC_GROK_NGHE=0|1`, `LOI_GOC_OCR_AI=0|1`. Tra lúc gọi (không giữ trong biến cấp module) để test chặn được."""

import os

from fastapi import HTTPException

from backend.cau_hinh import THU_MUC_DU_LIEU
from backend.services.he_thong.luu_tru import doc_json, ghi_json

CONFIG_FILE = THU_MUC_DU_LIEU / "loi_goc.json"
MAC_DINH = {"grok_nghe": True, "ocr_ai": False}
_ENV = {"grok_nghe": "LOI_GOC_GROK_NGHE", "ocr_ai": "LOI_GOC_OCR_AI"}


def _doc_file() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình nguồn lời gốc")
    except HTTPException:
        return {}                                              # file hỏng: dùng mặc định, không ghi đè
    return d if isinstance(d, dict) else {}


def _lay(khoa: str) -> bool:
    env = os.environ.get(_ENV[khoa])
    if env in ("0", "1"):
        return env == "1"
    v = _doc_file().get(khoa)
    return v if isinstance(v, bool) else MAC_DINH[khoa]


def grok_nghe_bat() -> bool:
    """Có gửi âm thanh cho Grok nghe để lấy lời gốc và cảm xúc không (mặc định có)."""
    return _lay("grok_nghe")


def ocr_ai_bat() -> bool:
    """Có tự đọc chữ in trên hình bằng AI cho video có phụ đề cứng không (mặc định không)."""
    return _lay("ocr_ai")


def doc() -> dict:
    """{grok_nghe, ocr_ai} đang hiệu lực (đã tính biến môi trường)."""
    return {k: _lay(k) for k in MAC_DINH}


def ghi(**thay_doi) -> dict:
    """Đổi các công tắc (chỉ nhận khoá hợp lệ, giá trị bool) rồi trả `doc()`."""
    cfg = _doc_file()
    for k, v in thay_doi.items():
        if k in MAC_DINH and isinstance(v, bool):
            cfg[k] = v
    ghi_json(CONFIG_FILE, cfg, "cấu hình nguồn lời gốc")
    return doc()
