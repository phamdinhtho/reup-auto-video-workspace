"""Ứng dụng FastAPI: gom các router. Chạy local qua backend.dev (thêm phục vụ public/)."""
from contextlib import asynccontextmanager
import threading

from fastapi import FastAPI

from backend.routes.activity import router as activity_router
from backend.routes.analyze import router as analyze_router
from backend.routes.attention import router as attention_router
from backend.routes.backup import router as backup_router
from backend.routes.cookies import router as cookies_router
from backend.routes.discover import router as discover_router
from backend.routes.download import router as download_router
from backend.routes.dub import router as dub_router
from backend.routes.edit import router as edit_router
from backend.routes.errors import router as errors_router
from backend.routes.jobs import router as jobs_router
from backend.routes.library import router as library_router
from backend.routes.profiles import router as profiles_router
from backend.routes.schedule import router as schedule_router
from backend.routes.snapwc import router as snapwc_router
from backend.routes.studio import router as studio_router
from backend.routes.stt import router as stt_router
from backend.routes.subtitles import router as subtitles_router
from backend.routes.translate import router as translate_router
from backend.routes.workflows import router as workflows_router
from backend.services.dub import reconcile_library_flow
from backend.services.library import backfill_sizes
from backend.services.migrate import rename_product_platform
from backend.services.platform_login import start_auto_refresh as start_login_refresh
from backend.services.schedule import start_scheduler
from backend.services.studio import start_auto_sync as start_studio_sync
from backend.services.workflows import start_scheduler as start_workflows


@asynccontextmanager
async def lifespan(_app):
    rename_product_platform()   # nhóm Kho "ClipNest" đã đổi tên thành "AutoReup": chuyển dữ liệu cũ (idempotent)
    reconcile_library_flow()   # dấu quy trình của Kho khớp lại với các tác vụ vừa nạp
    threading.Thread(target=backfill_sizes, daemon=True).start()   # mục Kho cũ chưa có độ phân giải thật: đọc bằng ffprobe một lần
    start_scheduler()      # bộ định giờ của tab Lịch: luồng nền chạy cùng server
    start_workflows()      # bộ định giờ của các quy trình theo lịch
    start_login_refresh()  # cookie đăng nhập sắp hết hạn: làm mới êm bằng hồ sơ trình duyệt riêng (LOGIN_AUTO_REFRESH=0 để tắt)
    start_studio_sync()    # tự hỏi Studio các video đã gửi tới đâu và gửi lại mục lỗi (STUDIO_AUTO=0 để tắt)
    yield


app = FastAPI(lifespan=lifespan)

app.include_router(activity_router)
app.include_router(analyze_router)
app.include_router(attention_router)
app.include_router(backup_router)
app.include_router(cookies_router)
app.include_router(discover_router)
app.include_router(download_router)
app.include_router(dub_router)
app.include_router(edit_router)
app.include_router(errors_router)
app.include_router(jobs_router)
app.include_router(library_router)
app.include_router(profiles_router)
app.include_router(schedule_router)
app.include_router(snapwc_router)
app.include_router(studio_router)
app.include_router(stt_router)
app.include_router(subtitles_router)
app.include_router(translate_router)
app.include_router(workflows_router)
