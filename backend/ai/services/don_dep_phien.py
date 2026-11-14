"""Dọn dẹp session chat cũ cho Meta AI, DeepSeek, Gemini, ChatGPT và Grok (chừa lại 2 đoạn gần nhất; ChatGPT còn luôn giữ cuộc dịch đang dùng
và cuộc riêng của các Page ở tab Nội dung).

Hỗ trợ:
1. Nút dọn dẹp chủ động trên giao diện web.
2. Tự động dọn dẹp mỗi ngày lúc 08:00 sáng qua bộ định giờ nền.
"""

from datetime import datetime, timedelta
import os
from pathlib import Path
import threading
import time

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services import chat_web
from backend.ai.services import chatgpt_web
from backend.ai.services import gemini_web
from backend.ai.services import grok_web
from backend.ai.services import meta_web
from backend.shared.du_lieu.luu_tru import doc_json, ghi_json

CLEANUP_FILE = Path(os.environ.get("AI_CLEANUP_FILE") or THU_MUC_DU_LIEU / "ai_cleanup.json")
KEEP_DEFAULT = 2
CLEANUP_HOUR = 8
CLEANUP_MINUTE = 0

_lock = threading.Lock()
_scheduler_started = False


def _read_state() -> dict:
    try:
        d = doc_json(CLEANUP_FILE, "trạng thái dọn dẹp session AI")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_state(**changes) -> None:
    st = _read_state()
    st.update(changes)
    ghi_json(CLEANUP_FILE, st, "trạng thái dọn dẹp session AI")


def _calc_next_8am(now: float) -> float:
    dt = datetime.fromtimestamp(now)
    target = dt.replace(hour=CLEANUP_HOUR, minute=CLEANUP_MINUTE, second=0, microsecond=0)
    if target.timestamp() <= now:
        target += timedelta(days=1)
    return target.timestamp()


def get_cleanup_status() -> dict:
    with _lock:
        st = _read_state()
        now = time.time()
        next_run = _calc_next_8am(now)
        return {
            "last_run": st.get("last_run"),
            "next_run": next_run,
            "next_run_str": datetime.fromtimestamp(next_run).strftime("%Y-%m-%d %H:%M:%S"),
            "results": st.get("results") or {},
            "keep": KEEP_DEFAULT,
        }


def _cuoc_chatgpt_can_giu() -> list[str]:
    """Link cuộc riêng của các Page với ChatGPT (tab Nội dung). Không đọc được thì báo lỗi chứ không dọn mù (sẽ xoá mất ngữ cảnh của Page)."""
    try:
        from backend.noi_dung.services import du_lieu as dl       # nhập muộn: ai/services không phụ thuộc tab Nội dung lúc nạp module
        return dl.cac_link_phien_chat("chatgpt")
    except Exception as e:
        raise chatgpt_web.ChatGPTWebError(f"Không đọc được cuộc trò chuyện riêng của các Page nên chưa dọn ({type(e).__name__}).") from None


def clean_ai_sessions(provider: str = "all", keep: int = KEEP_DEFAULT) -> dict:
    """Xóa các đoạn session chat cũ của AI, chừa lại `keep` đoạn chat gần nhất.
    `provider`: 'all' | 'deepseek' | 'gemini' | 'meta' | 'chatgpt' | 'grok' ('all' chỉ dọn ChatGPT và Grok khi đã đăng nhập, khỏi mở trình duyệt vô ích)
    """
    res = {}
    errors = []

    if provider in ("deepseek", "all"):
        try:
            res["deepseek"] = chat_web.clean_old_sessions(keep=keep)
        except Exception as e:
            res["deepseek"] = {"ok": False, "provider": "deepseek", "label": "DeepSeek", "error": str(e)}
            errors.append(f"DeepSeek: {e}")

    if provider in ("gemini", "all"):
        try:
            res["gemini"] = gemini_web.clean_old_sessions(keep=keep)
        except Exception as e:
            res["gemini"] = {"ok": False, "provider": "gemini", "label": "Gemini", "error": str(e)}
            errors.append(f"Gemini: {e}")

    if provider in ("meta", "all"):
        try:
            res["meta"] = meta_web.clean_old_sessions(keep=keep)
        except Exception as e:
            res["meta"] = {"ok": False, "provider": "meta", "label": "Meta AI", "error": str(e)}
            errors.append(f"Meta AI: {e}")

    if provider == "grok" or (provider == "all" and grok_web.da_dang_nhap()):         # 'all' chỉ dọn Grok khi đã đăng nhập, khỏi mở trình duyệt vô ích
        try:
            res["grok"] = grok_web.clean_old_sessions(keep=keep)
        except Exception as e:
            res["grok"] = {"ok": False, "provider": "grok", "label": "Grok", "error": str(e)}
            errors.append(f"Grok: {e}")

    if provider == "chatgpt" or (provider == "all" and chatgpt_web.da_dang_nhap()):
        try:
            res["chatgpt"] = chatgpt_web.clean_old_sessions(keep=keep, giu_lai=_cuoc_chatgpt_can_giu())
        except Exception as e:
            res["chatgpt"] = {"ok": False, "provider": "chatgpt", "label": "ChatGPT", "error": str(e)}
            errors.append(f"ChatGPT: {e}")

    with _lock:
        now_str = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        st = _read_state()
        history_results = st.get("results") or {}
        history_results.update(res)
        _update_state(last_run=now_str, results=history_results)

    return {
        "ok": len(errors) == 0,
        "results": res,
        "errors": errors,
        "message": f"Đã dọn dẹp các session chat cũ (giữ lại {keep} session gần nhất)." if not errors else "; ".join(errors),
    }


def _scheduler_loop() -> None:
    """Luồng nền: kiểm tra mỗi 30 giây, tự động dọn dẹp lúc 08:00 sáng hàng ngày."""
    while True:
        try:
            time.sleep(30)
            now = datetime.now()
            # Kiểm tra xem có đúng mốc 8h sáng không (trong khoảng 08:00 - 08:05)
            if now.hour == CLEANUP_HOUR and now.minute == CLEANUP_MINUTE:
                today_str = now.strftime("%Y-%m-%d")
                with _lock:
                    st = _read_state()
                    last_day = (st.get("last_auto_clean_day") or "")
                if last_day != today_str:
                    with _lock:
                        _update_state(last_auto_clean_day=today_str)
                    clean_ai_sessions("all", keep=KEEP_DEFAULT)
        except Exception:
            pass


def start_cleanup_scheduler() -> None:
    """Khởi động bộ định giờ dọn dẹp lúc 8h sáng hàng ngày (gọi trong main lifespan)."""
    global _scheduler_started
    with _lock:
        if _scheduler_started:
            return
        _scheduler_started = True
        threading.Thread(target=_scheduler_loop, daemon=True, name="ai-cleanup-scheduler").start()
