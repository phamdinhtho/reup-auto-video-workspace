"""Ứng dụng FastAPI: gom các router. Chạy local qua backend.dev (thêm phục vụ public/)."""
from contextlib import asynccontextmanager
import threading

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool

from backend.routes.he_thong.tac_vu_nen import bo_dinh_tuyen as tac_vu_nen_bo_dinh_tuyen
from backend.routes.tai_ve.phan_tich import bo_dinh_tuyen as phan_tich_bo_dinh_tuyen
from backend.routes.he_thong.chu_y import bo_dinh_tuyen as chu_y_bo_dinh_tuyen
from backend.routes.he_thong.sao_luu import bo_dinh_tuyen as sao_luu_bo_dinh_tuyen
from backend.routes.he_thong.dong_bo_firebase import bo_dinh_tuyen as dong_bo_firebase_bo_dinh_tuyen
from backend.services.he_thong import dong_bo_firebase
from backend.routes.tai_ve.quan_ly_cookie import bo_dinh_tuyen as quan_ly_cookie_bo_dinh_tuyen
from backend.routes.tai_ve.kham_pha import bo_dinh_tuyen as kham_pha_bo_dinh_tuyen
from backend.routes.tai_ve.tai_qua_may_chu import bo_dinh_tuyen as tai_qua_may_chu_bo_dinh_tuyen
from backend.routes.giong_noi.long_tieng import bo_dinh_tuyen as long_tieng_bo_dinh_tuyen
from backend.routes.dung_video.chinh_sua import router as edit_router
from backend.routes.he_thong.nhat_ky_loi import bo_dinh_tuyen as nhat_ky_loi_bo_dinh_tuyen
from backend.routes.he_thong.kiem_tra_tinh_nang import bo_dinh_tuyen as kiem_tra_tinh_nang_bo_dinh_tuyen
from backend.routes.he_thong.quan_ly_tac_vu import bo_dinh_tuyen as quan_ly_tac_vu_bo_dinh_tuyen
from backend.routes.kho_video.kho import router as library_router
from backend.routes.kho_video.kenh import router as profiles_router
from backend.routes.tu_dong_hoa.lich import bo_dinh_tuyen as lich_bo_dinh_tuyen
from backend.routes.tai_ve.tich_hop_snapwc import bo_dinh_tuyen as tich_hop_snapwc_bo_dinh_tuyen
from backend.routes.tu_dong_hoa.tich_hop_studio import bo_dinh_tuyen as tich_hop_studio_bo_dinh_tuyen
from backend.routes.tu_dong_hoa.dang_trinh_duyet import bo_dinh_tuyen as dang_trinh_duyet_bo_dinh_tuyen
from backend.routes.giong_noi.nhan_dang_giong_noi import bo_dinh_tuyen as nhan_dang_giong_noi_bo_dinh_tuyen
from backend.routes.phu_de.lay_phu_de import bo_dinh_tuyen as phu_de_bo_dinh_tuyen
from backend.routes.ai.quan_ly_ai import bo_dinh_tuyen as quan_ly_ai_bo_dinh_tuyen
from backend.routes.tu_dong_hoa.quy_trinh_theo_lich import bo_dinh_tuyen as quy_trinh_theo_lich_bo_dinh_tuyen
from backend.services.giong_noi.long_tieng import reconcile_library_flow
from backend.services.kho_video.kho import backfill_sizes
from backend.services.he_thong.di_chuyen_du_lieu import doi_ten_nhom_thanh_pham
from backend.services.tai_ve.dang_nhap_nen_tang import start_auto_refresh as start_login_refresh
from backend.services.tu_dong_hoa.lich import start_scheduler
from backend.services.tu_dong_hoa.gui_studio import start_auto_sync as start_studio_sync
from backend.services.tu_dong_hoa.dang_trinh_duyet import start_thuc_day as start_dang_thuc_day
from backend.services.tu_dong_hoa.quy_trinh import start_scheduler as start_workflows
from backend.services.ai.don_dep_phien import start_cleanup_scheduler as start_ai_cleaner


@asynccontextmanager
async def lifespan(_app):
    await run_in_threadpool(dong_bo_firebase.keo_ve_khi_khoi_dong)   # Firebase có bản mới hơn thì chép về TRƯỚC khi các bộ định giờ đọc file (tắt/mất mạng thì bỏ qua)
    doi_ten_nhom_thanh_pham()   # nhóm Kho "ClipNest" đã đổi tên thành "AutoReup": chuyển dữ liệu cũ, chạy lặp an toàn
    reconcile_library_flow()   # dấu quy trình của Kho khớp lại với các tác vụ vừa nạp
    threading.Thread(target=backfill_sizes, daemon=True).start()   # mục Kho cũ chưa có độ phân giải thật: đọc bằng ffprobe một lần
    start_scheduler()      # bộ định giờ của tab Lịch: luồng nền chạy cùng server
    start_workflows()      # bộ định giờ của các quy trình theo lịch
    start_login_refresh()  # cookie đăng nhập sắp hết hạn: làm mới êm bằng hồ sơ trình duyệt riêng (LOGIN_AUTO_REFRESH=0 để tắt)
    start_studio_sync()    # tự hỏi Studio các video đã gửi tới đâu và gửi lại mục lỗi (STUDIO_AUTO=0 để tắt)
    start_dang_thuc_day()  # đóng trình duyệt đăng bị sót và đánh dấu việc đăng bị mất khi khởi động lại; quét lại mỗi 5 phút (DANG_THUC_DAY=0 để tắt)
    start_ai_cleaner()     # bộ định giờ tự động dọn session chat cũ của AI lúc 8h sáng hàng ngày
    yield


app = FastAPI(lifespan=lifespan)

app.include_router(tac_vu_nen_bo_dinh_tuyen)
app.include_router(phan_tich_bo_dinh_tuyen)
app.include_router(chu_y_bo_dinh_tuyen)
app.include_router(sao_luu_bo_dinh_tuyen)
app.include_router(dong_bo_firebase_bo_dinh_tuyen)
app.include_router(quan_ly_cookie_bo_dinh_tuyen)
app.include_router(kham_pha_bo_dinh_tuyen)
app.include_router(tai_qua_may_chu_bo_dinh_tuyen)
app.include_router(long_tieng_bo_dinh_tuyen)
app.include_router(edit_router)
app.include_router(nhat_ky_loi_bo_dinh_tuyen)
app.include_router(kiem_tra_tinh_nang_bo_dinh_tuyen)
app.include_router(quan_ly_tac_vu_bo_dinh_tuyen)
app.include_router(library_router)
app.include_router(profiles_router)
app.include_router(lich_bo_dinh_tuyen)
app.include_router(tich_hop_snapwc_bo_dinh_tuyen)
app.include_router(tich_hop_studio_bo_dinh_tuyen)
app.include_router(dang_trinh_duyet_bo_dinh_tuyen)
app.include_router(nhan_dang_giong_noi_bo_dinh_tuyen)
app.include_router(phu_de_bo_dinh_tuyen)
app.include_router(quan_ly_ai_bo_dinh_tuyen)
app.include_router(quy_trinh_theo_lich_bo_dinh_tuyen)
