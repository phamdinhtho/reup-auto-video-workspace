"""/api/tang: ba tầng (luu_tru, xu_ly, studio), mỗi tầng có danh sách việc lịch riêng (xem services/he_thong/lich_tang.py)."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.mo_hinh import ViecTangSua, ViecTangTao
from backend.services.he_thong import lich_tang
from backend.services.tang import MO_TA, thong_ke

bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/tang")
async def tong_quan_cac_tang():
    def lam():
        so_lieu = thong_ke()
        return [{"tang": t, **MO_TA[t], "stt": i + 1, "dang_chay": lich_tang.dang_chay(t), "thong_ke": so_lieu.get(t),
                 "loai_viec": lich_tang.cac_loai(t), "viec": lich_tang.danh_sach(t)} for i, t in enumerate(lich_tang.TANG)]
    return await run_in_threadpool(lam)


@bo_dinh_tuyen.get("/api/tang/{tang}/viec")
async def danh_sach_viec(tang: str):
    return await run_in_threadpool(lich_tang.danh_sach, tang)


@bo_dinh_tuyen.post("/api/tang/{tang}/viec")
async def tao_viec(tang: str, yeu_cau: ViecTangTao):
    return await run_in_threadpool(lambda: lich_tang.tao(tang, **yeu_cau.model_dump()))


@bo_dinh_tuyen.put("/api/tang/{tang}/viec/{viec_id}")
async def sua_viec(tang: str, viec_id: str, yeu_cau: ViecTangSua):
    return await run_in_threadpool(lambda: lich_tang.sua(tang, viec_id, **yeu_cau.model_dump(exclude_none=True)))


@bo_dinh_tuyen.delete("/api/tang/{tang}/viec/{viec_id}")
async def xoa_viec(tang: str, viec_id: str):
    return await run_in_threadpool(lich_tang.xoa, tang, viec_id)


@bo_dinh_tuyen.post("/api/tang/{tang}/viec/{viec_id}/chay")
async def chay_viec_ngay(tang: str, viec_id: str):
    return await run_in_threadpool(lich_tang.chay_ngay, tang, viec_id)


@bo_dinh_tuyen.get("/api/tang/{tang}/lich-su")
async def lich_su_chay(tang: str, viec_id: str | None = None, gioi_han: int = 30):
    return await run_in_threadpool(lich_tang.lich_su, tang, viec_id, gioi_han)
