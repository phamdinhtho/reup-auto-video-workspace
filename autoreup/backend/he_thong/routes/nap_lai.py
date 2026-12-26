"""/api/he-thong/ban: máy có đang làm việc gì mà khởi động lại sẽ cắt ngang không (xem he_thong/services/nap_lai.py). Bộ canh `tools/chay_an_toan.py`
hỏi trước khi nạp code mới."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.services import nap_lai


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/he-thong/ban")
async def may_dang_ban():
    return await run_in_threadpool(nap_lai.viec_dang_chay)
