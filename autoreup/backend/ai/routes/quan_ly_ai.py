"""POST /api/translate, /api/translate/keys (key AI nhập qua giao diện, không bao giờ trả giá trị key)"""

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.ai.models.yeu_cau import (YeuCauKiemTraKetNoiAI, BatTatDichBangKhoa, TaoKhoaAI, CapNhatKhoaAI, YeuCauXemTruocModelAI, YeuCauDichVanBan, CapNhatWebChat,
                                      CapNhatClaudeCode, NhapCookieGrok)
from backend.ai.services import chatgpt_web
from backend.ai.services import claude_code
from backend.ai.services import gemini_web
from backend.ai.services import grok_web
from backend.ai.services import qwen_web
from backend.ai.services import meta_web
from backend.ai.services import dich as tr
from backend.ai.services import chat_web
from backend.ai.services import don_dep_phien
from backend.ai.services.dich import TRANSLATE_MAX_ITEMS, translate_status, translate_texts
from backend.phu_de.services import phu_de_grok


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.post("/api/translate")
async def dich_van_ban(yeu_cau: YeuCauDichVanBan):
    if len(yeu_cau.texts) > TRANSLATE_MAX_ITEMS:
        raise HTTPException(400, f"Tối đa {TRANSLATE_MAX_ITEMS} đoạn mỗi lần dịch")
    cac_ban_dich = await run_in_threadpool(translate_texts, yeu_cau.texts, yeu_cau.target, yeu_cau.genre, yeu_cau.note)
    return {"target": yeu_cau.target, "translations": cac_ban_dich, "warning": translate_status()["warning"]}


@bo_dinh_tuyen.get("/api/translate/status")
async def lay_trang_thai_dich():
    return translate_status()


# DeepSeek: trích xuất và hiệu đính sub gốc (đọc chữ trên ảnh, phu_de/services/doc_chu.py + hieu_dinh.py), và CÓ THỂ thay ChatGPT dịch / viết
# nội dung (tên, mô tả, hashtag, rút gọn dòng, chỉnh bài đăng) khi được bật: ChatGPT bật thì ưu tiên, tắt hoặc lỗi thì DeepSeek làm (xem
# ai/services/dich.py). Route này quản lý đăng nhập/kiểm tra phiên và bật-tắt; không có key nào đi qua các route này.
@bo_dinh_tuyen.get("/api/translate/web")
async def lay_trang_thai_webchat():
    return chat_web.status()


@bo_dinh_tuyen.put("/api/translate/web")
async def cap_nhat_webchat(yeu_cau: CapNhatWebChat):
    return chat_web.set_enabled(yeu_cau.enabled)


@bo_dinh_tuyen.post("/api/translate/web/login")
async def bat_dau_dang_nhap_webchat():
    return chat_web.login_start()


@bo_dinh_tuyen.post("/api/translate/web/login/cancel")
async def huy_dang_nhap_webchat():
    return chat_web.login_cancel()


@bo_dinh_tuyen.post("/api/translate/web/check")
async def kiem_tra_webchat():
    """Kiểm tra kết nối nhanh (không đọc ảnh nào): đã đăng nhập và thấy ô chat. Lỗi thì 502 kèm lý do."""
    try:
        return await run_in_threadpool(chat_web.check)
    except chat_web.WebChatError as loi:
        raise HTTPException(502, str(loi))


# ChatGPT: dịch lời thoại/văn bản VÀ viết tên/mô tả/hashtag/chỉnh bài đăng thay DeepSeek (09/11/2026, cùng phiên đăng nhập với tab
# Nội dung, ai/services/chatgpt_web.py). `enabled` ở route PUT nghĩa là `van_ban` (công tắc "Dùng để dịch và viết nội dung", riêng với
# công tắc "dùng làm dự phòng" của tab Nội dung).
@bo_dinh_tuyen.get("/api/translate/chatgpt")
async def lay_trang_thai_chatgpt():
    return chatgpt_web.status()


@bo_dinh_tuyen.put("/api/translate/chatgpt")
async def cap_nhat_chatgpt(yeu_cau: CapNhatWebChat):
    return chatgpt_web.set_van_ban(yeu_cau.enabled)


@bo_dinh_tuyen.post("/api/translate/chatgpt/login")
async def bat_dau_dang_nhap_chatgpt():
    return chatgpt_web.login_start()


@bo_dinh_tuyen.post("/api/translate/chatgpt/login/cancel")
async def huy_dang_nhap_chatgpt():
    return chatgpt_web.login_cancel()


@bo_dinh_tuyen.post("/api/translate/chatgpt/check")
async def kiem_tra_chatgpt():
    """Kiểm tra kết nối nhanh (không dịch thử): mở trang, xác nhận đã đăng nhập và thấy ô chat. Lỗi thì 502 kèm lý do."""
    try:
        return await run_in_threadpool(chatgpt_web.check)
    except chatgpt_web.ChatGPTWebError as loi:
        raise HTTPException(502, str(loi))


@bo_dinh_tuyen.post("/api/translate/chatgpt/test")
async def thu_dich_chatgpt():
    """Dịch thử một câu thật bằng ChatGPT. Lỗi thì 502 kèm lý do."""
    return await run_in_threadpool(tr.test_chatgpt_translate)


# Claude qua Claude Code CLI (26/11/2026): đứng ĐẦU chuỗi dịch và viết nội dung, tính vào hạn mức gói Claude (Pro/Max) của người dùng, KHÔNG dùng API key
# (ai/services/claude_code.py). Không có đăng nhập ở đây: đăng nhập bằng chính Claude Code (/login).
@bo_dinh_tuyen.get("/api/translate/claude")
async def lay_trang_thai_claude():
    return await run_in_threadpool(claude_code.status)


@bo_dinh_tuyen.put("/api/translate/claude")
async def cap_nhat_claude(yeu_cau: CapNhatClaudeCode):
    """Bật/tắt, đổi model (sonnet | opus | haiku; Fable bị chặn: 400), đổi ngưỡng tự nghỉ (% hạn mức), bật/tắt Claude kiểm ảnh bìa (`kiem_anh_bia`).
    Trả trạng thái dịch (như GET /api/translate/status). Không tìm thấy CLI thì 409."""
    return await run_in_threadpool(tr.set_dich_claude, yeu_cau.enabled, yeu_cau.model, yeu_cau.nguong, yeu_cau.kiem_anh_bia)


@bo_dinh_tuyen.post("/api/translate/claude/test")
async def thu_dich_claude():
    """Dịch thử ba câu thật bằng Claude (một lần gọi CLI, tính vào hạn mức gói). Chưa bật / không có CLI thì 409, lỗi thì 502 kèm lý do."""
    return await run_in_threadpool(tr.test_claude_translate)


# Dịch dự phòng bằng Meta AI / Grok / Qwen (20/11/2026, chuỗi ChatGPT -> DeepSeek -> Meta AI -> Grok -> Qwen -> API key, xem ai/services/dich.py).
# `trinh` là meta | grok | qwen; đăng nhập các AI này ở tab "Lấy lời từ video".
@bo_dinh_tuyen.put("/api/translate/web-khac/{trinh}")
async def bat_tat_dich_web_khac(trinh: str, yeu_cau: CapNhatWebChat):
    """Bật/tắt dùng AI này để dịch khi các AI đứng trước lỗi. Trả lại trạng thái dịch (như GET /api/translate/status)."""
    return tr.set_dich_web_khac(trinh, yeu_cau.enabled)


@bo_dinh_tuyen.post("/api/translate/web-khac/{trinh}/test")
async def thu_dich_web_khac(trinh: str):
    """Dịch thử một câu thật bằng AI này (gửi một tin vào đoạn chat dịch của nó). Chưa đăng nhập thì 409, lỗi thì 502 kèm lý do."""
    return await run_in_threadpool(tr.test_dich_web_khac, trinh)


# Tạo ảnh bìa tiếng Việt bằng trang web Gemini (cửa sổ trình duyệt đăng nhập sẵn, hồ sơ riêng với DeepSeek)
@bo_dinh_tuyen.get("/api/thumbnail/gemini")
async def lay_trang_thai_gemini():
    return gemini_web.status()


@bo_dinh_tuyen.put("/api/thumbnail/gemini")
async def cap_nhat_gemini(yeu_cau: CapNhatWebChat):
    return gemini_web.set_enabled(yeu_cau.enabled)


@bo_dinh_tuyen.post("/api/thumbnail/gemini/login")
async def bat_dau_dang_nhap_gemini():
    return gemini_web.login_start()


@bo_dinh_tuyen.post("/api/thumbnail/gemini/login/cancel")
async def huy_dang_nhap_gemini():
    return gemini_web.login_cancel()


@bo_dinh_tuyen.post("/api/thumbnail/gemini/test")
async def kiem_tra_gemini():
    """Kiểm tra phiên đăng nhập: chỉ mở trang và tìm ô chat, không gửi gì và không tốn lượt tạo ảnh."""
    try:
        return await run_in_threadpool(gemini_web.check)
    except gemini_web.GeminiWebError as loi:
        raise HTTPException(502, str(loi))


@bo_dinh_tuyen.get("/api/translate/keys")
async def lay_cac_khoa_ai():
    return tr.ai_keys_status()


# Công tắc dịch bằng API key (Google AI Studio/Gemini...): tắt thì key vẫn được giữ nhưng không dùng
@bo_dinh_tuyen.put("/api/translate/api")
async def bat_tat_dich_bang_khoa(yeu_cau: BatTatDichBangKhoa):
    return tr.set_api_enabled(yeu_cau.enabled)


@bo_dinh_tuyen.post("/api/translate/keys")
async def them_khoa_ai(yeu_cau: TaoKhoaAI):
    return tr.add_ai_key(yeu_cau.provider, yeu_cau.api_key, yeu_cau.model, yeu_cau.base, yeu_cau.label)


# Liệt kê model cho key chưa lưu: key nằm trong body (không đưa lên URL), server không ghi log
@bo_dinh_tuyen.post("/api/translate/models")
async def xem_truoc_model_ai(yeu_cau: YeuCauXemTruocModelAI):
    return await run_in_threadpool(tr.preview_ai_models, yeu_cau.provider, yeu_cau.api_key, yeu_cau.base, yeu_cau.key_id)


# Kiểm tra kết nối bằng giá trị đang nhập trong form (thêm hoặc sửa), chưa cần lưu
@bo_dinh_tuyen.post("/api/translate/test")
async def kiem_tra_ket_noi_ai(yeu_cau: YeuCauKiemTraKetNoiAI):
    return await run_in_threadpool(tr.test_ai_connection, yeu_cau.provider, yeu_cau.api_key, yeu_cau.base, yeu_cau.model, yeu_cau.key_id)


@bo_dinh_tuyen.patch("/api/translate/keys/{ma_khoa}")
async def cap_nhat_khoa_ai(ma_khoa: str, yeu_cau: CapNhatKhoaAI):
    return tr.update_ai_key(ma_khoa, yeu_cau.label, yeu_cau.model, yeu_cau.api_key, yeu_cau.base)


@bo_dinh_tuyen.delete("/api/translate/keys/{ma_khoa}")
async def xoa_khoa_ai(ma_khoa: str):
    return tr.delete_ai_key(ma_khoa)


@bo_dinh_tuyen.post("/api/translate/keys/{ma_khoa}/activate")
async def kich_hoat_khoa_ai(ma_khoa: str):
    return tr.activate_ai_key(ma_khoa)


@bo_dinh_tuyen.get("/api/translate/keys/{ma_khoa}/models")
async def liet_ke_model_khoa_ai(ma_khoa: str):
    return await run_in_threadpool(tr.list_ai_models, ma_khoa)


@bo_dinh_tuyen.post("/api/translate/keys/{ma_khoa}/test")
async def kiem_tra_khoa_ai(ma_khoa: str):
    return await run_in_threadpool(tr.test_ai_key, ma_khoa)


# Meta AI qua trang web (thử nghiệm: phân tích video, chưa nối vào quy trình): đăng nhập và kiểm tra phiên, hồ sơ riêng
@bo_dinh_tuyen.get("/api/meta")
async def lay_trang_thai_meta():
    return meta_web.status()


@bo_dinh_tuyen.post("/api/meta/login")
async def bat_dau_dang_nhap_meta():
    return meta_web.login_start()


@bo_dinh_tuyen.post("/api/meta/login/cancel")
async def huy_dang_nhap_meta():
    return meta_web.login_cancel()


@bo_dinh_tuyen.post("/api/meta/test")
async def kiem_tra_meta():
    """Kiểm tra phiên đăng nhập: chỉ mở trang và tìm ô nhập, không gửi gì."""
    try:
        return await run_in_threadpool(meta_web.check)
    except meta_web.MetaWebError as loi:
        raise HTTPException(502, str(loi))


# Grok (grok.com): nơi CHÍNH đọc chữ in trên hình, DeepSeek phụ. Đăng nhập bằng COOKIE dán vào (qua màn xác minh Cloudflare), hoặc bằng cửa sổ thường. Không route nào trả giá trị cookie.
@bo_dinh_tuyen.get("/api/grok")
async def lay_trang_thai_grok():
    return grok_web.status()


@bo_dinh_tuyen.post("/api/grok/cookies")
async def nhap_cookie_grok(yeu_cau: NhapCookieGrok):
    try:
        thong_tin = await run_in_threadpool(grok_web.import_cookies, yeu_cau.text)
    except grok_web.GrokWebError as loi:
        raise HTTPException(400, str(loi))
    return {"cookies": thong_tin, "status": grok_web.status()}


@bo_dinh_tuyen.delete("/api/grok/cookies")
async def xoa_cookie_grok():
    return await run_in_threadpool(grok_web.delete_cookies)


@bo_dinh_tuyen.post("/api/grok/login")
async def bat_dau_dang_nhap_grok():
    return grok_web.login_start()


@bo_dinh_tuyen.post("/api/grok/login/cancel")
async def huy_dang_nhap_grok():
    return grok_web.login_cancel()


@bo_dinh_tuyen.post("/api/grok/test")
async def kiem_tra_grok():
    """Kiểm tra phiên: nạp cookie, mở trang và tìm ô nhập, không gửi gì."""
    try:
        return await run_in_threadpool(grok_web.check)
    except grok_web.GrokWebError as loi:
        raise HTTPException(502, str(loi))


@bo_dinh_tuyen.post("/api/grok/het-luot/bo")
async def bo_het_luot_grok():
    """Bỏ thời gian nghỉ vì Grok hết lượt (ví dụ vừa nâng cấp gói): các nguồn dùng AI thử Grok lại ngay thay vì đi thẳng sang Qwen."""
    return grok_web.bo_het_luot()


# Qwen (chat.qwen.ai): THAY Grok khi Grok báo hết lượt (đọc chữ trên hình và nghe âm thanh). Đăng nhập một lần bằng cửa sổ riêng (nên dùng tài khoản phụ), hồ sơ trình duyệt riêng.
@bo_dinh_tuyen.get("/api/qwen")
async def lay_trang_thai_qwen():
    return qwen_web.status()


@bo_dinh_tuyen.post("/api/qwen/login")
async def bat_dau_dang_nhap_qwen():
    return qwen_web.login_start()


@bo_dinh_tuyen.post("/api/qwen/login/cancel")
async def huy_dang_nhap_qwen():
    return qwen_web.login_cancel()


@bo_dinh_tuyen.post("/api/qwen/tai-len/bo")
async def bo_nghi_tai_len_qwen():
    """Bỏ thời gian nghỉ gửi file cho Qwen (sau một lần tải lên bị từ chối "Upload failed"): lần nghe âm thanh / đọc chữ kế tiếp thử Qwen lại ngay."""
    qwen_web.xoa_tai_len_hong()
    return qwen_web.status()


@bo_dinh_tuyen.post("/api/qwen/test")
async def kiem_tra_qwen():
    """Kiểm tra phiên đăng nhập: chỉ mở trang và tìm ô nhập, không gửi gì."""
    try:
        return await run_in_threadpool(qwen_web.check)
    except qwen_web.QwenWebError as loi:
        raise HTTPException(502, str(loi))


@bo_dinh_tuyen.post("/api/grok/nghe-thu")
async def thu_nghe_grok(phut: int | None = Query(None, ge=1, le=phu_de_grok.PHUT_THU_TOI_DA)):
    """Thử cho Grok NGHE một đoạn tiếng nói tự tạo (không dùng dữ liệu của bạn) và so mốc giờ, cảm xúc Grok báo với đáp án. Mất một lượt chat trên grok.com, có thể vài chục giây tới vài phút.
    `phut` (tuỳ chọn): thử file dài chừng đó phút để biết Grok có nghe hết cả file gửi trọn một lần không."""
    try:
        return await run_in_threadpool(phu_de_grok.kiem_tra, phut)
    except grok_web.GrokWebError as loi:
        raise HTTPException(502, str(loi))
    except RuntimeError as loi:
        raise HTTPException(422, str(loi))


# Dọn dẹp session chat cũ cho Meta AI, DeepSeek, Gemini, ChatGPT (chừa lại 2 đoạn gần nhất)
@bo_dinh_tuyen.get("/api/ai/clean/status")
async def lay_trang_thai_don_dep_ai():
    return don_dep_phien.get_cleanup_status()


@bo_dinh_tuyen.post("/api/ai/clean")
async def don_dep_cac_phien_ai(provider: str = "all", keep: int = 2):
    return await run_in_threadpool(don_dep_phien.clean_ai_sessions, provider, keep)


@bo_dinh_tuyen.post("/api/translate/web/clean")
async def don_dep_phien_deepseek(keep: int = 2):
    return await run_in_threadpool(don_dep_phien.clean_ai_sessions, "deepseek", keep)


@bo_dinh_tuyen.post("/api/translate/chatgpt/clean")
async def don_dep_phien_chatgpt(keep: int = 2):
    return await run_in_threadpool(don_dep_phien.clean_ai_sessions, "chatgpt", keep)


@bo_dinh_tuyen.post("/api/grok/clean")
async def don_dep_phien_grok(keep: int = 2):
    return await run_in_threadpool(don_dep_phien.clean_ai_sessions, "grok", keep)


@bo_dinh_tuyen.post("/api/grok/clean-files")
async def don_dep_file_grok(keep: int = 3, dry_run: bool = False):
    """Xoá các file đã tải lên Grok (ảnh/mp3 đính vào khi đọc chữ hoặc nghe), chừa `keep` file mới nhất. `dry_run=true` chỉ liệt kê và đếm, không xoá."""
    try:
        return await run_in_threadpool(grok_web.clean_old_files, keep, dry_run)
    except grok_web.GrokWebError as loi:
        raise HTTPException(502, str(loi))


@bo_dinh_tuyen.post("/api/grok/thu-vien/kham")
async def kham_thu_vien_grok(menu: int | None = None):
    """Công cụ dò (chỉ đọc): mở trang Thư viện grok.com trong cửa sổ Grok của AutoReup, trả cấu trúc tab/nút; `menu=N` mở thử menu "⋯" của thẻ thứ N rồi đóng, không bấm mục nào."""
    try:
        return await run_in_threadpool(grok_web.kham_thu_vien, menu)
    except grok_web.GrokWebError as loi:
        raise HTTPException(502, str(loi))


@bo_dinh_tuyen.post("/api/grok/clean-files-ui")
async def don_dep_file_grok_giao_dien(keep: int = 3, toi_da: int | None = None, dry_run: bool = False):
    """Xoá file đã tải lên Grok bằng giao diện trang Thư viện (nhấp chuột thật ở cửa sổ Grok của AutoReup, đưa vào màn hình): chừa `keep` file mới nhất, `toi_da` giới hạn số file xoá lần này."""
    try:
        return await run_in_threadpool(grok_web.clean_files_ui, keep, toi_da, dry_run)
    except grok_web.GrokWebError as loi:
        raise HTTPException(502, str(loi))


@bo_dinh_tuyen.post("/api/thumbnail/gemini/clean")
async def don_dep_phien_gemini(keep: int = 2):
    return await run_in_threadpool(don_dep_phien.clean_ai_sessions, "gemini", keep)


@bo_dinh_tuyen.post("/api/meta/clean")
async def don_dep_phien_meta(keep: int = 2):
    return await run_in_threadpool(don_dep_phien.clean_ai_sessions, "meta", keep)

