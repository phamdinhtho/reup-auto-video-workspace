"""Ứng dụng FastAPI: gom các router. Chạy local qua backend.dev (thêm phục vụ public/)."""
from contextlib import asynccontextmanager
import threading

from fastapi import FastAPI

from backend.routes.tac_vu_nen import bo_dinh_tuyen as tac_vu_nen_bo_dinh_tuyen
from backend.routes.phan_tich import bo_dinh_tuyen as phan_tich_bo_dinh_tuyen
from backend.routes.chu_y import bo_dinh_tuyen as chu_y_bo_dinh_tuyen
from backend.routes.sao_luu import bo_dinh_tuyen as sao_luu_bo_dinh_tuyen
from backend.routes.quan_ly_cookie import bo_dinh_tuyen as quan_ly_cookie_bo_dinh_tuyen
from backend.routes.kham_pha import bo_dinh_tuyen as kham_pha_bo_dinh_tuyen
from backend.routes.tai_qua_may_chu import bo_dinh_tuyen as tai_qua_may_chu_bo_dinh_tuyen
from backend.routes.long_tieng import bo_dinh_tuyen as long_tieng_bo_dinh_tuyen
from backend.routes.edit import router as edit_router
from backend.routes.nhat_ky_loi import bo_dinh_tuyen as nhat_ky_loi_bo_dinh_tuyen
from backend.routes.quan_ly_tac_vu import bo_dinh_tuyen as quan_ly_tac_vu_bo_dinh_tuyen
from backend.routes.library import router as library_router
from backend.routes.profiles import router as profiles_router
from backend.routes.lich import bo_dinh_tuyen as lich_bo_dinh_tuyen
from backend.routes.tich_hop_snapwc import bo_dinh_tuyen as tich_hop_snapwc_bo_dinh_tuyen
from backend.routes.tich_hop_studio import bo_dinh_tuyen as tich_hop_studio_bo_dinh_tuyen
from backend.routes.nhan_dang_giong_noi import bo_dinh_tuyen as nhan_dang_giong_noi_bo_dinh_tuyen
from backend.routes.lay_phu_de import bo_dinh_tuyen as phu_de_bo_dinh_tuyen
from backend.routes.quan_ly_ai import bo_dinh_tuyen as quan_ly_ai_bo_dinh_tuyen
from backend.routes.quy_trinh_theo_lich import bo_dinh_tuyen as quy_trinh_theo_lich_bo_dinh_tuyen
from backend.services.dub import reconcile_library_flow
from backend.services.library import backfill_sizes
from backend.services.di_chuyen_du_lieu import doi_ten_nhom_thanh_pham
from backend.services.platform_login import start_auto_refresh as start_login_refresh
from backend.services.schedule import start_scheduler
from backend.services.studio import start_auto_sync as start_studio_sync
from backend.services.workflows import start_scheduler as start_workflows


@asynccontextmanager
async def lifespan(_app):
    doi_ten_nhom_thanh_pham()   # nhóm Kho "ClipNest" đã đổi tên thành "AutoReup": chuyển dữ liệu cũ, chạy lặp an toàn
    reconcile_library_flow()   # dấu quy trình của Kho khớp lại với các tác vụ vừa nạp
    threading.Thread(target=backfill_sizes, daemon=True).start()   # mục Kho cũ chưa có độ phân giải thật: đọc bằng ffprobe một lần
    start_scheduler()      # bộ định giờ của tab Lịch: luồng nền chạy cùng server
    start_workflows()      # bộ định giờ của các quy trình theo lịch
    start_login_refresh()  # cookie đăng nhập sắp hết hạn: làm mới êm bằng hồ sơ trình duyệt riêng (LOGIN_AUTO_REFRESH=0 để tắt)
    start_studio_sync()    # tự hỏi Studio các video đã gửi tới đâu và gửi lại mục lỗi (STUDIO_AUTO=0 để tắt)
    yield


app = FastAPI(lifespan=lifespan)

app.include_router(tac_vu_nen_bo_dinh_tuyen)
app.include_router(phan_tich_bo_dinh_tuyen)
app.include_router(chu_y_bo_dinh_tuyen)
app.include_router(sao_luu_bo_dinh_tuyen)
app.include_router(quan_ly_cookie_bo_dinh_tuyen)
app.include_router(kham_pha_bo_dinh_tuyen)
app.include_router(tai_qua_may_chu_bo_dinh_tuyen)
app.include_router(long_tieng_bo_dinh_tuyen)
app.include_router(edit_router)
app.include_router(nhat_ky_loi_bo_dinh_tuyen)
app.include_router(quan_ly_tac_vu_bo_dinh_tuyen)
app.include_router(library_router)
app.include_router(profiles_router)
app.include_router(lich_bo_dinh_tuyen)
app.include_router(tich_hop_snapwc_bo_dinh_tuyen)
app.include_router(tich_hop_studio_bo_dinh_tuyen)
app.include_router(nhan_dang_giong_noi_bo_dinh_tuyen)
app.include_router(phu_de_bo_dinh_tuyen)
app.include_router(quan_ly_ai_bo_dinh_tuyen)
app.include_router(quy_trinh_theo_lich_bo_dinh_tuyen)
