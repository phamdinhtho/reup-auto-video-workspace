"""Lời gốc VÀ cảm xúc từng câu bằng cách gửi ÂM THANH của video cho Qwen nghe (ai/services/qwen_web.py `nghe_am_thanh`), nơi THAY Grok khi Grok báo hết lượt (người dùng 13/11/2026:
"tích hợp chat.qwen.ai thay cho Grok nếu Grok đến giới hạn, thông báo"). Dùng chung toàn bộ cách làm của `phu_de_grok` (lời nhờ, đọc dòng `giây | cảm xúc | câu`, ghim mốc theo sóng
âm, cắt đoạn, lưu từng đoạn); chỉ khác nơi nghe, độ dài đoạn (`qwen_web.NGHE_DOAN_GIAY`, mặc định None = như Grok: gửi trọn một file), tên điểm dừng và nhãn nguồn lưu ở Kho (`by="qwen"`)."""

from backend.ai.services import qwen_web
from backend.phu_de.services import phu_de_grok


def nguon() -> dict:
    return {"engine": qwen_web, "ten": "Qwen", "by": "qwen", "diem_dung": "qwen_nghe", "doan_giay": qwen_web.NGHE_DOAN_GIAY}


def run(job: dict, item: dict, lang: str | None) -> dict:
    """Nghe âm thanh của một mục Kho bằng Qwen. Trả {"lang", "cues", "by", "nhan"} như `phu_de_grok.run`. Lỗi là RuntimeError (QwenWebError cũng là RuntimeError)."""
    return phu_de_grok.run(job, item, lang, nguon())
