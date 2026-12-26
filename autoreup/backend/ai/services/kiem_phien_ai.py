"""Kiểm đăng nhập các AI web chat ĐANG DÙNG trước giờ chạy đêm (27/11/2026, người dùng: "ok, làm theo thứ tự đề xuất", mục B của kế hoạch).

Vì sao: phiên của AI web có thể mất lặng lẽ (Gemini hết phiên đã làm hỏng ảnh bìa ba lần trong một ngày mà không ai biết trước), và chỉ lộ ra lúc
quy trình chạy đêm. Việc lịch `kiem_phien_ai` của tầng Xử lý (mặc định 20:30 mỗi tối) gọi `check()` có sẵn của từng AI: mở trang, xác nhận đã đăng
nhập và có ô chat, KHÔNG gửi gì. AI nào không qua thì thành một dòng lỗi ở "Cần chú ý" (`dang_mat_phien`) cho tới khi người dùng đăng nhập lại hoặc
AI đó dùng được lần sau.

- "Đang dùng" = AI mà dây chuyền sẽ gọi tới: AI có công tắc riêng (DeepSeek, Gemini, ChatGPT) thì theo công tắc; Meta AI / Grok / Qwen
  không có công tắc chung (là nơi dự phòng của nhiều bước) nên theo "đã từng đăng nhập". Grok / Qwen / DeepSeek đang nghỉ vì hết lượt thì không kiểm.
- AI đang bận (khoá cửa sổ của nó đang giữ: một bước đang dùng nó) thì KHÔNG chờ (check của Gemini / Meta có thể chờ tới 15 phút) và không ghi đè kết
  quả cũ: đang dùng được thì lần dùng đó tự cập nhật `last` của AI.
- Claude Code CLI không kiểm ở đây (không phải trang web; gọi thử tốn hạn mức tuần), nó có cảnh báo riêng ở khối "Đang dịch bằng".
- Claude web (tab Nội dung) KHÔNG kiểm nữa (người dùng 29/11/2026: "bỏ kiểm tra claude nội dung", sau khi Cần chú ý báo claude.ai đòi xác minh Cloudflare):
  nó chỉ phục vụ tab Nội dung, không thuộc dây chuyền video. Kết quả đã lưu của nó cũng không còn hiện ở Cần chú ý (`dang_mat_phien` bỏ mã không có trong `_AI`).
- ChatGPT chỉ kiểm khi bật "việc chữ của video" (`van_ban_enabled`), KHÔNG theo công tắc dự phòng tab Nội dung (`enabled`) (09/12/2026, người dùng: "fix lỗi
  xác minh bạn là con người (Cloudflare)"): cùng lý do với Claude web, chatgpt.com hay đòi xác minh Cloudflare mà lúc đó ChatGPT chỉ là dự phòng viết bài
  của tab Nội dung, nên lỗi đỏ mỗi tối ở Cần chú ý chỉ là tiếng ồn. Tab Nội dung dùng tới thì tự báo lỗi xác minh ở đó.
"""

import importlib
import threading
import time
from datetime import datetime

from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

KET_QUA_FILE = THU_MUC_DU_LIEU / "kiem_phien_ai.json"
NOI_DUNG = "kết quả kiểm đăng nhập AI web"
HIEU_LUC = 26 * 3600          # giây: kết quả lỗi cũ hơn thế không còn hiện ở Cần chú ý (lần kiểm tối hôm sau sẽ thay)
CHO_TOI_DA = 180              # giây một lần kiểm; quá thì tính là lỗi "không phản hồi" và sang AI kế (luồng kiểm cũ tự kết thúc sau)

OK, LOI, BAN, NGHI = "ok", "loi", "ban", "nghi"

# (mã, tên, module, AI có đang được dây chuyền dùng không, trang để đăng nhập lại: tab AI web chat của trang Quản lý AI)
_AI = (
    ("chatgpt", "ChatGPT", "chatgpt_web", lambda m: m.van_ban_enabled(), "ai.html?tab=web"),
    ("webchat", "DeepSeek", "chat_web", lambda m: m.enabled(), "ai.html?tab=web"),
    ("gemini", "Gemini", "gemini_web", lambda m: m.enabled(), "ai.html?tab=web"),
    ("meta", "Meta AI", "meta_web", lambda m: m.da_dang_nhap(), "ai.html?tab=web"),
    ("grok", "Grok", "grok_web", lambda m: m.da_dang_nhap(), "ai.html?tab=web"),
    ("qwen", "Qwen", "qwen_web", lambda m: m.da_dang_nhap(), "ai.html?tab=web"),
)
_THEO_MA = {a[0]: a for a in _AI}
_NGHI_HET_LUOT = ("webchat", "grok", "qwen")      # các module có `dang_het_luot()`
_luu_lock = threading.Lock()
_chay_lock = threading.Lock()                     # một lượt kiểm tại một thời điểm (bấm Chạy trong lúc lịch đang kiểm)


def _mo_dun(ten_mo_dun: str):
    return importlib.import_module(f"backend.ai.services.{ten_mo_dun}")


def _epoch(x) -> float | None:
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    try:
        return datetime.fromisoformat(str(x)).timestamp() if x else None
    except ValueError:
        return None


def _dang_dung(ai, mod) -> bool:
    try:
        return bool(ai[3](mod))
    except Exception:
        return False


def cac_ai_dang_dung() -> list:
    """[(mã, tên, module)] các AI dây chuyền sẽ gọi tới, đúng thứ tự kiểm."""
    ra = []
    for ai in _AI:
        try:
            mod = _mo_dun(ai[2])
        except Exception:
            continue
        if _dang_dung(ai, mod):
            ra.append((ai[0], ai[1], mod))
    return ra


def _la_ban(loi: str) -> bool:
    """Lỗi nghĩa là "chưa kiểm được lúc này" chứ không phải phiên hỏng: AI đang bận với lượt khác, hoặc trình duyệt chung đang đóng vì có cửa sổ đăng nhập mở."""
    chu = loi.lower()
    return "đang bận" in chu or "đang mở cửa sổ đăng nhập" in chu or "đang đăng nhập" in chu


def _kiem_mot(ma: str, mod) -> dict:
    """Kiểm MỘT AI: {kq, loi, giay}. Không bao giờ ném lỗi."""
    if ma in _NGHI_HET_LUOT:
        try:
            if mod.dang_het_luot():
                return {"kq": NGHI, "loi": "đang nghỉ vì hết lượt, dây chuyền tạm không dùng nó"}
        except Exception:
            pass
    khoa = getattr(mod, "_browser_lock", None)
    if khoa is not None and khoa.locked():
        return {"kq": BAN, "loi": "đang được dùng (hoặc đang mở cửa sổ đăng nhập), không kiểm lần này"}
    kq: dict = {}

    def chay():
        t0 = time.time()
        try:
            mod.check()
            kq.update(kq=OK, giay=round(time.time() - t0, 1))
        except BaseException as e:                 # noqa: BLE001: mọi lỗi của check() đều là kết quả kiểm
            loi = " ".join(str(e).split())[:300] or type(e).__name__
            kq.update(kq=BAN if _la_ban(loi) else LOI, loi=loi, giay=round(time.time() - t0, 1))

    luong = threading.Thread(target=chay, name=f"kiem-phien-{ma}", daemon=True)
    luong.start()
    luong.join(CHO_TOI_DA)
    if luong.is_alive():
        return {"kq": LOI, "loi": f"Trang không phản hồi sau {CHO_TOI_DA} giây.", "giay": float(CHO_TOI_DA)}
    return kq or {"kq": LOI, "loi": "Không rõ kết quả."}


def _luu(moi: dict, luc: float) -> None:
    """Ghi kết quả OK / LỖI mới vào file; AI bận hay đang nghỉ giữ kết quả cũ."""
    with _luu_lock:
        cu = (doc_json(KET_QUA_FILE, NOI_DUNG) or {}).get("ai") or {}
        for ma, x in moi.items():
            if x["kq"] in (OK, LOI):
                cu[ma] = {**x, "luc": luc}
        ghi_json(KET_QUA_FILE, {"version": 1, "luc": luc, "ai": cu}, NOI_DUNG)


def ket_qua_da_luu() -> dict:
    """{mã AI: {ten, kq, loi, giay, luc, href}} của lần kiểm OK / lỗi gần nhất mỗi AI."""
    return (doc_json(KET_QUA_FILE, NOI_DUNG) or {}).get("ai") or {}


def chay() -> dict:
    """Kiểm lần lượt mọi AI đang dùng; trả kết quả cho lần chạy của việc lịch (trang_thai: xong | mat_phien | khong_co_ai)."""
    if not _chay_lock.acquire(blocking=False):
        return {"trang_thai": "dang_kiem", "ghi_chu": "Đang có một lượt kiểm khác chạy."}
    try:
        luc = time.time()
        ds = cac_ai_dang_dung()
        if not ds:
            return {"trang_thai": "khong_co_ai", "ghi_chu": "Không có AI web nào đang bật hay đã đăng nhập để kiểm."}
        moi = {}
        for ma, ten, mod in ds:
            moi[ma] = {"ten": ten, "href": _THEO_MA[ma][4], **_kiem_mot(ma, mod)}
        _luu(moi, luc)
        loi = [{"ten": x["ten"], "loi": x.get("loi", "")} for x in moi.values() if x["kq"] == LOI]
        bo = [f"{x['ten']} ({x.get('loi', '')})" for x in moi.values() if x["kq"] in (BAN, NGHI)]
        dat = [x["ten"] for x in moi.values() if x["kq"] == OK]
        ghi = ([f"Không qua: {', '.join(x['ten'] for x in loi)}"] if loi else []) + ([f"Đã qua: {', '.join(dat)}"] if dat else []) \
            + ([f"Không kiểm: {'; '.join(bo)}"] if bo else [])
        return {"trang_thai": "mat_phien" if loi else "xong", "ai_dat": dat, "ai_loi": loi, "ai_bo_qua": bo, "ghi_chu": ". ".join(ghi)[:600]}
    finally:
        _chay_lock.release()


def dang_mat_phien(hien_tai: float | None = None) -> list:
    """AI mà lần kiểm gần nhất (trong `HIEU_LUC`) KHÔNG qua, vẫn đang được dùng và chưa có dấu hiệu đã khỏi (đăng nhập lại hoặc một lần dùng thành công
    SAU lần kiểm): [{ma, ten, loi, luc, href}] cho "Cần chú ý"."""
    hien_tai = time.time() if hien_tai is None else hien_tai
    ra = []
    for ma, x in ket_qua_da_luu().items():
        ai = _THEO_MA.get(ma)
        luc = _epoch(x.get("luc"))
        if not ai or x.get("kq") != LOI or not luc or hien_tai - luc > HIEU_LUC:
            continue
        try:
            mod = _mo_dun(ai[2])
        except Exception:
            continue
        if not _dang_dung(ai, mod):
            continue
        try:
            st = mod.status() or {}
        except Exception:
            st = {}
        cuoi = st.get("last") or {}
        if cuoi.get("ok") and (_epoch(cuoi.get("at")) or 0) > luc:
            continue
        dn = _epoch(st.get("logged_in_at"))
        if dn and dn > luc:
            continue
        ra.append({"ma": ma, "ten": ai[1], "loi": x.get("loi") or "", "luc": luc, "href": ai[4]})
    return ra
