"""/api/tang: ba tầng (luu_tru, xu_ly, studio), mỗi tầng có danh sách việc lịch riêng (xem he_thong/services/lich_tang.py)."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from fastapi import HTTPException

from backend.tang.models.yeu_cau import ChuanBiTruoc, DangThanhPhamTay, DuyetStudioTay, ThuTuDang, ViecTangSua, ViecTangTao
from backend.he_thong.services import lich_tang
from backend.tang import MO_TA, thong_ke
from backend.tang.services import dieu_phoi, hang_doi_xu_ly, san_sang, tang_studio
from backend.tu_dong_hoa.services import chuan_bi_truoc

bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/tang")
async def tong_quan_cac_tang():
    def lam():
        so_lieu = thong_ke()
        ra = []
        for i, t in enumerate(lich_tang.TANG):
            viec = lich_tang.danh_sach(t)
            # `luot_cho`: mọi lượt đang đợi (bấm tay, tới giờ theo lịch; tầng Xử lý còn cả hàng đợi quy trình); `dang_cho` chỉ là lượt bấm tay
            luot_cho = hang_doi_xu_ly.danh_dau(viec) if t == hang_doi_xu_ly.TANG else sum(bool(v["cho"]) + v["den_han"] for v in viec)
            ra.append({"tang": t, **MO_TA[t], "stt": i + 1, "dang_chay": lich_tang.dang_chay(t), "dang_cho": lich_tang.so_dang_cho(t), "luot_cho": luot_cho,
                       "thong_ke": so_lieu.get(t), "loai_viec": lich_tang.cac_loai(t), "viec": viec})
        return ra
    return await run_in_threadpool(lam)


@bo_dinh_tuyen.get("/api/tang/gioi-han-kho")
async def xem_gioi_han_kho():
    from backend.tang.services import gioi_han_kho
    return await run_in_threadpool(gioi_han_kho.trang_thai)


@bo_dinh_tuyen.put("/api/tang/gioi-han-kho")
async def sua_gioi_han_kho(body: dict):
    """{chua_xu_ly, cho_dang}: số nguyên 0 (tắt) .. 50; thiếu khoá thì giữ giá trị cũ."""
    from backend.tang.services import gioi_han_kho

    def lam():
        gioi_han_kho.ghi(body if isinstance(body, dict) else {})
        return gioi_han_kho.trang_thai()
    return await run_in_threadpool(lam)


@bo_dinh_tuyen.get("/api/tang/dieu-phoi")
async def bang_dieu_phoi():
    """Mỗi quy trình lớn (lấy video → xử lý → đăng) với trạng thái Lỗi / Đang chờ / Tốt của từng khâu và lý do (tang/services/dieu_phoi.py). Chỉ đọc."""
    return await run_in_threadpool(dieu_phoi.bang)


@bo_dinh_tuyen.get("/api/tang/xu_ly/hang-doi")
async def xem_hang_doi_xu_ly():
    """Hàng đợi xử lý: lượt đang chạy (video nào, tới bước mấy) và các lượt đang chờ đúng thứ tự sẽ chạy, kèm video mỗi lượt sẽ lấy
    (tang/services/hang_doi_xu_ly.py). Chỉ đọc."""
    return await run_in_threadpool(hang_doi_xu_ly.xem)


@bo_dinh_tuyen.get("/api/tang/xu_ly/cho-xu-ly")
async def xem_cho_xu_ly():
    """Mỗi video gốc thuộc quy trình nào, đứng thứ mấy trong hàng và lượt tự chạy tới lấy video nào (`hang_doi_xu_ly.cho_theo_quy_trinh`, tab Video gốc của
    trang Kho). Chỉ đọc."""
    return await run_in_threadpool(hang_doi_xu_ly.cho_theo_quy_trinh)


@bo_dinh_tuyen.get("/api/tang/xu_ly/chuan-bi")
async def xem_chuan_bi_truoc():
    """Lớp chuẩn bị trước: đang làm phim nào, tới đâu, vì sao không làm, các phim đứng đầu hàng đã chuẩn bị tới mức nào
    (tu_dong_hoa/services/chuan_bi_truoc.py). Chỉ đọc."""
    return await run_in_threadpool(chuan_bi_truoc.trang_thai)


@bo_dinh_tuyen.put("/api/tang/xu_ly/chuan-bi")
async def sua_chuan_bi_truoc(yeu_cau: ChuanBiTruoc):
    return await run_in_threadpool(chuan_bi_truoc.dat, yeu_cau.bat, yeu_cau.so_phim)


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
    kq = await run_in_threadpool(lich_tang.xoa, tang, viec_id)
    if tang == tang_studio.TANG:
        await run_in_threadpool(tang_studio.bo_thu_tu, viec_id)      # thứ tự đăng xếp tay của việc vừa xoá
    return kq


@bo_dinh_tuyen.post("/api/tang/{tang}/viec/{viec_id}/chay")
async def chay_viec_ngay(tang: str, viec_id: str):
    return await run_in_threadpool(lich_tang.chay_ngay, tang, viec_id)


@bo_dinh_tuyen.delete("/api/tang/{tang}/viec/{viec_id}/cho")
async def bo_viec_khoi_hang_cho(tang: str, viec_id: str):
    if not await run_in_threadpool(lich_tang.bo_cho, tang, viec_id):
        raise HTTPException(404, "Việc này không còn trong hàng đợi (có thể đã bắt đầu chạy).")
    return {"ok": True}


@bo_dinh_tuyen.get("/api/tang/{tang}/lich-su")
async def lich_su_chay(tang: str, viec_id: str | None = None, gioi_han: int = 30):
    return await run_in_threadpool(lich_tang.lich_su, tang, viec_id, gioi_han)


@bo_dinh_tuyen.get("/api/tang/studio/viec/{viec_id}/hang-cho")
async def hang_cho_dang(viec_id: str):
    """Hàng chờ đăng của một việc `dang_thanh_pham`: thành phẩm theo đúng thứ tự việc sẽ đăng, trạng thái từng cái, cái nào lần tới sẽ đăng."""
    return await run_in_threadpool(tang_studio.hang_cho, viec_id)


@bo_dinh_tuyen.put("/api/tang/studio/viec/{viec_id}/thu-tu")
async def xep_thu_tu_dang(viec_id: str, yeu_cau: ThuTuDang):
    """Lưu thứ tự đăng xếp tay của một việc đăng (rỗng = về thứ tự mặc định). Trả hàng chờ mới."""
    return await run_in_threadpool(tang_studio.dat_thu_tu, viec_id, yeu_cau.ids)


@bo_dinh_tuyen.post("/api/tang/studio/dang")
async def dang_thanh_pham_da_chon(yeu_cau: DangThanhPhamTay):
    """Trang Reels: đăng các thành phẩm đã chọn lên các nơi đã chọn, tự Hoàn thành khi đăng đủ mọi nơi."""
    return await run_in_threadpool(tang_studio.dang_tay, yeu_cau.ma_muc, yeu_cau.dich_ids, yeu_cau.nhan_ai, yeu_cau.chay_thu, yeu_cau.anh_bia_goc, yeu_cau.yt_hien_thi)


@bo_dinh_tuyen.get("/api/tang/ket-qua")
async def danh_sach_ket_qua_video():
    """Trang Kết quả video: mỗi video gốc đã/đang xử lý một dòng (tiến độ bước, lỗi, nhóm để lọc)."""
    return await run_in_threadpool(san_sang.tom_tat)


@bo_dinh_tuyen.get("/api/tang/ket-qua/{ma}")
async def ket_qua_mot_video(ma: str):
    """Chi tiết một video (mã video gốc hoặc mã thành phẩm): các bước, trạng thái, lỗi, và thành phẩm nào được vào hàng chờ Studio."""
    kq = await run_in_threadpool(san_sang.danh_gia, ma)
    if kq is None:
        raise HTTPException(404, "Không tìm thấy video trong Kho")
    return kq


@bo_dinh_tuyen.put("/api/tang/ket-qua/{ma}/duyet")
async def duyet_thanh_pham_tay(ma: str, yeu_cau: DuyetStudioTay):
    """Duyệt thủ công một thành phẩm vào hàng chờ Studio (ghi dấu), hoặc bỏ dấu."""
    return await run_in_threadpool(san_sang.duyet_tay, ma, yeu_cau.bat, yeu_cau.ghi_chu)
