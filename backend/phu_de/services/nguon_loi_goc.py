"""Công tắc các nguồn lấy lời gốc dùng AI (trang AI dịch, tab "Lấy lời từ video"), lưu ở `data/loi_goc.json`.

Thứ tự khi NGHE (người dùng 14/11/2026): Meta AI (đứng đầu) → Grok → Qwen → nhận dạng giọng nói tại máy (nếu bật) → DeepSeek chỉ như NGOẠI LỆ CUỐI (đọc chữ in trên hình, xem `deepseek_cuoi`).
Nguồn lỗi hoặc không phản hồi thì tự chuyển xuống nguồn sau.

- `meta_nghe` (MẶC ĐỊNH BẬT, người dùng 14/11/2026: "setup Meta AI lên đầu"): gửi bản nhẹ (hình đen + giọng) cho Meta AI nghe, xem `phu_de_meta`. Cần Meta AI đã đăng nhập; chưa đăng nhập,
  hoặc Meta AI lỗi / không phản hồi thì rơi xuống Grok rồi Qwen. Không giới hạn thời lượng (người dùng 14/11/2026: Meta AI vẫn nhận video dài hơn 1 giờ).
- `grok_nghe` (MẶC ĐỊNH BẬT, người dùng 13/11/2026: "Grok nghe được âm thanh, công tắc mặc định mở"): gửi ÂM THANH của video cho Grok nghe để lấy lời gốc VÀ cảm xúc từng
  câu (xem `phu_de_grok`). Cần Grok đã đăng nhập; chưa đăng nhập hoặc Grok lỗi thì rơi xuống các nguồn sau như cũ.
- `qwen_nghe` (MẶC ĐỊNH BẬT, công tắc RIÊNG từ 14/11/2026, người dùng: "tắt Grok với Qwen, chạy thử Meta AI"): Qwen nghe âm thanh khi Meta AI và Grok không cho ra lời. Trước đó dùng chung công tắc
  với Grok; chưa từng đặt thì theo `grok_nghe`. Tắt cả `grok_nghe` và `qwen_nghe` thì chỉ còn Meta AI (và whisper / DeepSeek nếu bật) nên lỗi của Meta AI hiện thẳng, không bị che bởi nguồn khác.
- `ocr_ai` (MẶC ĐỊNH TẮT, người dùng: "OCR phụ đề qua AI tắt chứ không bỏ"): đọc chữ in trên hình bằng AI (Grok / DeepSeek / Meta AI, xem `doc_chu`) khi tự chọn nguồn lời gốc của
  video có phụ đề cứng. Tắt thì video có phụ đề cứng cũng lấy lời từ âm thanh. KHÔNG ảnh hưởng việc người dùng chủ động bấm đọc chữ trên hình ở các nút riêng.
- `deepseek_cuoi` (MẶC ĐỊNH BẬT, người dùng 14/11/2026: "DeepSeek ngoại lệ on/off nếu toàn bộ đều lỗi"): khi Meta AI, Grok, Qwen (và nhận dạng giọng nói tại máy nếu bật) đều không cho ra lời, mà video CÓ phụ đề
  cứng và DeepSeek (web chat, trang AI dịch) đã bật thì thử đọc chữ in trên hình như cách cuối. DeepSeek không nghe được âm thanh nên video không có chữ in trên hình thì công tắc này không có tác dụng.

- `moc_phu_de` (MẶC ĐỊNH BẬT, người dùng 16/11/2026: "máy cắt sẵn các phụ đề trên video gốc ở các mili giây nào, gửi kèm trong prompt để Meta AI trả về cho đúng"): video có phụ đề
  in trên hình thì lấy lời THEO MỐC của chính phụ đề (`moc_phu_de`), đứng TRƯỚC các nguồn nghe; video không có phụ đề cứng thì bỏ qua.
- `moc_ocr` (MẶC ĐỊNH BẬT từ 20/11/2026; trước đó tắt vì người dùng chọn "làm 2 cách, mặc định Meta điền theo mốc"): chữ của từng mốc do máy tự đọc (OCR) thay vì Meta AI
  điền. Hai lần chạy thật Meta điền 0/1476 và 0/1704 câu (lệch mốc gần hết các lô), còn OCR theo lô chỉ mất ~0,04 giây/câu nên người dùng đồng ý đổi. Tắt thì Meta AI điền; Meta AI tắt hoặc
  chưa đăng nhập thì vẫn dùng OCR. Video KHÔNG có phụ đề cứng không qua bước này, Meta AI vẫn nghe như cũ.

- `chuan_hoa_claude` (MẶC ĐỊNH BẬT, người dùng 15/12/2026 chọn "làm cả hai lớp"): lời đọc từ chữ trên hình (`moc:*`, `ocr*`) được Claude Code CLI chuẩn hoá
  (sửa lỗi máy đọc, bỏ mẩu watermark, đánh dấu câu bị đọc hai lần) trước khi dịch, xem `chuan_hoa_loi_goc`. Cần Claude đã bật ở Quản lý AI; Claude tắt / đang nghỉ
  thì bỏ qua (lời gốc vẫn qua lớp bỏ chữ nền bằng code `cau_lap.bo_chu_nen`, lớp đó không có công tắc).

Biến môi trường ghi đè (ưu tiên hơn file): `LOI_GOC_MOC_PHU_DE=0|1`, `LOI_GOC_MOC_OCR=0|1`, `LOI_GOC_CHUAN_HOA_CLAUDE=0|1`, `LOI_GOC_META_NGHE=0|1`, `LOI_GOC_GROK_NGHE=0|1`, `LOI_GOC_QWEN_NGHE=0|1`, `LOI_GOC_OCR_AI=0|1`, `LOI_GOC_DEEPSEEK_CUOI=0|1`. Tra lúc gọi (không giữ trong biến cấp module) để test chặn được."""

import os

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.database.luu_tru import doc_json, ghi_json

CONFIG_FILE = THU_MUC_DU_LIEU / "loi_goc.json"
MAC_DINH = {"moc_phu_de": True, "moc_ocr": True, "chuan_hoa_claude": True, "meta_nghe": True, "grok_nghe": True, "qwen_nghe": True, "ocr_ai": False, "deepseek_cuoi": True}
_ENV = {"moc_phu_de": "LOI_GOC_MOC_PHU_DE", "moc_ocr": "LOI_GOC_MOC_OCR", "chuan_hoa_claude": "LOI_GOC_CHUAN_HOA_CLAUDE", "meta_nghe": "LOI_GOC_META_NGHE", "grok_nghe": "LOI_GOC_GROK_NGHE", "qwen_nghe": "LOI_GOC_QWEN_NGHE", "ocr_ai": "LOI_GOC_OCR_AI", "deepseek_cuoi": "LOI_GOC_DEEPSEEK_CUOI"}


def _doc_file() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình nguồn lời gốc")
    except HTTPException:
        return {}                                              # file hỏng: dùng mặc định, không ghi đè
    return d if isinstance(d, dict) else {}


def _lay_tu_file(khoa: str, cfg: dict) -> bool:
    """Giá trị của `khoa` trong file cấu hình `cfg`. `qwen_nghe` CHƯA TỪNG được đặt thì THEO `grok_nghe` (trước 14/11/2026 Qwen dùng chung công tắc Grok): ai đã tắt Grok vẫn thấy Qwen tắt,
    không bị bật ngầm sau khi nâng cấp."""
    v = cfg.get(khoa)
    if isinstance(v, bool):
        return v
    if khoa == "qwen_nghe":
        return _lay_tu_file("grok_nghe", cfg)
    return MAC_DINH[khoa]


def _lay(khoa: str) -> bool:
    env = os.environ.get(_ENV[khoa])
    if env in ("0", "1"):
        return env == "1"
    return _lay_tu_file(khoa, _doc_file())


def moc_phu_de_bat() -> bool:
    """Video có phụ đề in trên hình thì lấy lời theo mốc của chính phụ đề (`moc_phu_de`) trước khi nghe (mặc định có)."""
    return _lay("moc_phu_de")


def moc_ocr_bat() -> bool:
    """Chữ của từng mốc phụ đề do máy tự đọc (OCR) thay vì Meta AI điền (mặc định có từ 20/11/2026)."""
    return _lay("moc_ocr")


def chuan_hoa_claude_bat() -> bool:
    """Lời đọc từ chữ trên hình có được Claude chuẩn hoá trước khi dịch không (mặc định có; vẫn cần Claude Code CLI đã bật và sẵn sàng)."""
    return _lay("chuan_hoa_claude")


def meta_nghe_bat() -> bool:
    """Có gửi bản nhẹ (hình đen + giọng) cho Meta AI nghe, nguồn nghe ĐỨNG ĐẦU, không (mặc định có)."""
    return _lay("meta_nghe")


def deepseek_cuoi_bat() -> bool:
    """Có cho DeepSeek đọc chữ in trên hình như ngoại lệ cuối khi mọi nguồn nghe đều không ra lời không (mặc định có; vẫn cần DeepSeek đã bật và video có phụ đề cứng)."""
    return _lay("deepseek_cuoi")


def grok_nghe_bat() -> bool:
    """Có gửi âm thanh cho Grok nghe để lấy lời gốc và cảm xúc không (mặc định có)."""
    return _lay("grok_nghe")


def qwen_nghe_bat() -> bool:
    """Có gửi âm thanh cho Qwen nghe (sau Meta AI và Grok) không (mặc định có). Công tắc RIÊNG với Grok (người dùng 14/11/2026: "thêm công tắc để tắt Grok với Qwen, chạy thử Meta AI");
    chưa từng đặt thì theo `grok_nghe` như trước."""
    return _lay("qwen_nghe")


def ocr_ai_bat() -> bool:
    """Có tự đọc chữ in trên hình bằng AI cho video có phụ đề cứng không (mặc định không)."""
    return _lay("ocr_ai")


def doc() -> dict:
    """{moc_phu_de, moc_ocr, chuan_hoa_claude, meta_nghe, grok_nghe, qwen_nghe, ocr_ai, deepseek_cuoi} đang hiệu lực (đã tính biến môi trường)."""
    return {k: _lay(k) for k in MAC_DINH}


def ghi(**thay_doi) -> dict:
    """Đổi các công tắc (chỉ nhận khoá hợp lệ, giá trị bool) rồi trả `doc()`. Lần đầu có thay đổi mà file chưa có `qwen_nghe` thì CHỐT giá trị Qwen đang theo Grok (từ file, không phải
    biến môi trường) trước khi áp thay đổi, để từ đó hai công tắc độc lập: đổi Grok không kéo theo Qwen."""
    cfg = _doc_file()
    if thay_doi and "qwen_nghe" not in cfg:
        cfg["qwen_nghe"] = _lay_tu_file("qwen_nghe", cfg)
    for k, v in thay_doi.items():
        if k in MAC_DINH and isinstance(v, bool):
            cfg[k] = v
    ghi_json(CONFIG_FILE, cfg, "cấu hình nguồn lời gốc")
    return doc()
