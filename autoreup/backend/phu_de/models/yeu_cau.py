"""Mô hình yêu cầu của nhóm phụ đề / lời gốc."""

from pydantic import BaseModel


class CapNhatNguonLoiGoc(BaseModel):
    """Công tắc nguồn lấy lời gốc dùng AI (xem phu_de/services/nguon_loi_goc.py); trường không gửi thì giữ nguyên."""
    moc_phu_de: bool | None = None      # video có phụ đề in trên hình: lấy lời theo mốc của chính phụ đề, trước khi nghe (mặc định bật)
    moc_ocr: bool | None = None         # chữ của từng mốc do máy tự đọc (OCR) thay vì Meta AI điền (mặc định bật từ 20/11/2026)
    chuan_hoa_claude: bool | None = None  # lời đọc từ chữ trên hình được Claude chuẩn hoá trước khi dịch (mặc định bật, cần Claude đã bật)
    meta_nghe: bool | None = None       # Meta AI nghe bản nhẹ (hình đen + giọng), nguồn nghe đứng đầu (mặc định bật)
    grok_nghe: bool | None = None       # Grok nghe âm thanh lấy lời và cảm xúc (mặc định bật)
    qwen_nghe: bool | None = None       # Qwen nghe âm thanh khi Meta AI và Grok không dùng được (mặc định bật; công tắc riêng, chưa đặt thì theo grok_nghe)
    ocr_ai: bool | None = None          # đọc chữ in trên hình bằng AI cho video có phụ đề cứng (mặc định tắt)
    deepseek_cuoi: bool | None = None   # DeepSeek đọc chữ in trên hình như ngoại lệ cuối khi mọi nguồn nghe đều lỗi (mặc định bật; vẫn cần DeepSeek đã bật)
