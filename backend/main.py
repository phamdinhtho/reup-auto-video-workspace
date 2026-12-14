"""Ứng dụng FastAPI: gom các router. Chạy local qua backend.dev (chuyển trang chủ sang giao diện autoreup-web)."""
from contextlib import asynccontextmanager
import logging
import threading
import time

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.routes.tac_vu_nen import bo_dinh_tuyen as tac_vu_nen_bo_dinh_tuyen
from backend.tai_ve.routes.phan_tich import bo_dinh_tuyen as phan_tich_bo_dinh_tuyen
from backend.he_thong.routes.chu_y import bo_dinh_tuyen as chu_y_bo_dinh_tuyen
from backend.he_thong.routes.thong_bao import bo_dinh_tuyen as thong_bao_bo_dinh_tuyen
from backend.he_thong.routes.ban_tin import bo_dinh_tuyen as ban_tin_bo_dinh_tuyen
from backend.he_thong.routes.nap_lai import bo_dinh_tuyen as nap_lai_bo_dinh_tuyen
from backend.he_thong.services import ban_tin, thong_bao_windows
from backend.tu_dong_hoa.routes.luot_xem import bo_dinh_tuyen as luot_xem_bo_dinh_tuyen
from backend.tu_dong_hoa.routes.suc_khoe_bai import bo_dinh_tuyen as suc_khoe_bai_bo_dinh_tuyen
from backend.tu_dong_hoa.routes.binh_luan_fb import bo_dinh_tuyen as binh_luan_fb_bo_dinh_tuyen
from backend.tu_dong_hoa.routes.ten_phim import bo_dinh_tuyen as ten_phim_bo_dinh_tuyen
from backend.tu_dong_hoa.services import binh_luan_fb, chuan_bi_truoc, luot_xem, ten_phim
from backend.he_thong.routes.quan_tri import bo_dinh_tuyen as quan_tri_bo_dinh_tuyen
from backend.he_thong.routes.sao_luu import bo_dinh_tuyen as sao_luu_bo_dinh_tuyen
from backend.he_thong.routes.dong_bo_firebase import bo_dinh_tuyen as dong_bo_firebase_bo_dinh_tuyen
from backend.he_thong.routes.trinh_duyet import bo_dinh_tuyen as trinh_duyet_bo_dinh_tuyen
from backend.tang.routes.tang import bo_dinh_tuyen as tang_bo_dinh_tuyen
from backend.he_thong.routes.csdl import bo_dinh_tuyen as csdl_bo_dinh_tuyen
from backend.he_thong.services import lich_tang
from backend.database import csdl_chinh, dong_bo_firebase
from backend.shared.trinh_duyet import trinh_duyet_chung
from backend.tang import dang_ky_tat_ca as dang_ky_viec_cac_tang
from backend.tang.services import bo_sung_anh_bia_phan, bo_sung_cong_doan, chuyen_anh_bia_studio, chuyen_lich_quy_trinh, chuyen_quy_trinh
from backend.tai_ve.routes.quan_ly_cookie import bo_dinh_tuyen as quan_ly_cookie_bo_dinh_tuyen
from backend.tai_ve.routes.kham_pha import bo_dinh_tuyen as kham_pha_bo_dinh_tuyen
from backend.tai_ve.routes.tai_qua_may_chu import bo_dinh_tuyen as tai_qua_may_chu_bo_dinh_tuyen
from backend.giong_noi.routes.long_tieng import bo_dinh_tuyen as long_tieng_bo_dinh_tuyen
from backend.dung_video.routes.chinh_sua import router as edit_router
from backend.he_thong.routes.nhat_ky_loi import bo_dinh_tuyen as nhat_ky_loi_bo_dinh_tuyen
from backend.he_thong.routes.kiem_tra_tinh_nang import bo_dinh_tuyen as kiem_tra_tinh_nang_bo_dinh_tuyen
from backend.he_thong.routes.quan_ly_tac_vu import bo_dinh_tuyen as quan_ly_tac_vu_bo_dinh_tuyen
from backend.kho_video.routes.kho import router as library_router
from backend.kho_video.routes.kenh import router as profiles_router
from backend.kho_video.routes.chuoi_phan import router as chuoi_phan_router
from backend.tu_dong_hoa.routes.lich import bo_dinh_tuyen as lich_bo_dinh_tuyen
from backend.tai_ve.routes.tich_hop_snapwc import bo_dinh_tuyen as tich_hop_snapwc_bo_dinh_tuyen
from backend.tu_dong_hoa.routes.tich_hop_studio import bo_dinh_tuyen as tich_hop_studio_bo_dinh_tuyen
from backend.tu_dong_hoa.routes.dang_trinh_duyet import bo_dinh_tuyen as dang_trinh_duyet_bo_dinh_tuyen
from backend.tu_dong_hoa.routes.bai_dang import bo_dinh_tuyen as bai_dang_bo_dinh_tuyen
from backend.giong_noi.routes.nhan_dang_giong_noi import bo_dinh_tuyen as nhan_dang_giong_noi_bo_dinh_tuyen
from backend.phu_de.routes.lay_phu_de import bo_dinh_tuyen as phu_de_bo_dinh_tuyen
from backend.ai.routes.quan_ly_ai import bo_dinh_tuyen as quan_ly_ai_bo_dinh_tuyen
from backend.ai.routes.loi_ai_web import bo_dinh_tuyen as loi_ai_web_bo_dinh_tuyen
from backend.tu_dong_hoa.routes.quy_trinh_theo_lich import bo_dinh_tuyen as quy_trinh_theo_lich_bo_dinh_tuyen
from backend.noi_dung.routes.noi_dung import bo_dinh_tuyen as noi_dung_bo_dinh_tuyen
from backend.giong_noi.services.long_tieng import reconcile_library_flow
from backend.kho_video.services.kho import backfill_sizes
from backend.he_thong.services.di_chuyen_du_lieu import doi_ten_nhom_thanh_pham
from backend.tai_ve.services.dang_nhap_nen_tang import start_auto_refresh as start_login_refresh
from backend.kho_video.services import don_rac
from backend.tu_dong_hoa.services.lich import start_scheduler
from backend.tu_dong_hoa.services.gui_studio import start_auto_sync as start_studio_sync
from backend.tu_dong_hoa.services.dang_trinh_duyet import start_thuc_day as start_dang_thuc_day
from backend.tu_dong_hoa.services.quy_trinh import khoi_phuc_video_da_dang, start_scheduler as start_workflows
from backend.ai.services.don_dep_phien import start_cleanup_scheduler as start_ai_cleaner
from backend.shared.tac_vu import co_so_tac_vu
from backend.noi_dung.services.lich import start_scheduler as start_noi_dung


def _buoc_khoi_dong_kho() -> bool:
    """Các bước khởi động một lần đụng tới chỉ mục Kho (đều chạy lặp an toàn). False nếu chưa đọc được dữ liệu (503 khi Firebase là nguồn chính
    mà đang mất mạng): lúc đó app vẫn phải mở được, các bước này thử lại ở luồng nền."""
    try:
        doi_ten_nhom_thanh_pham()   # nhóm Kho "ClipNest" đã đổi tên thành "AutoReup": chuyển dữ liệu cũ
        reconcile_library_flow()    # dấu quy trình của Kho khớp lại với các tác vụ vừa nạp
        try:
            bo_sung_cong_doan.bo_sung()   # một lần: bù bản ghi công đoạn meta/product/newcover cho video đã xử lý trước đó (xem bo_sung_cong_doan.py)
            bo_sung_cong_doan.bo_sung_meta_che_do_dich()   # một lần: bước Viết lại tên và mô tả của chế độ dịch (ghi nhận từ 16/11/2026)
            chuyen_quy_trinh.chuyen()   # một lần: cấu hình lấy video / đăng cũ của quy trình thành việc lịch TẮT ở tầng Lưu trữ / Studio (xem chuyen_quy_trinh.py)
            chuyen_lich_quy_trinh.chuyen()   # một lần: lịch riêng đang bật của quy trình thành việc «Chạy quy trình» BẬT ở tầng Xử lý (xem chuyen_lich_quy_trinh.py)
            chuyen_anh_bia_studio.chuyen()   # một lần: ảnh bìa của quy trình thành kiểu ảnh bìa của việc đăng + việc «Chuẩn bị ảnh bìa» (xem chuyen_anh_bia_studio.py)
            bo_sung_anh_bia_phan.bo_sung()   # một lần: các phần của video dài đã chia nhận ảnh bìa gốc thay cho khung hình (xem bo_sung_anh_bia_phan.py)
            khoi_phuc_video_da_dang()   # mỗi lần: video có bản dài đã đăng mà bị đặt về "chưa xử lý" thì về "xong", không dựng lại (quy_trinh.khoi_phuc_video_da_dang)
        except HTTPException:
            raise
        except Exception:           # việc phụ: lỗi bất ngờ không được chặn app khởi động (lần sau thử lại vì chưa đặt dấu "đã chuyển")
            logging.getLogger("autoreup").exception("Không chuyển được cấu hình cũ của quy trình sang tầng Lưu trữ / Studio")
    except HTTPException as loi:
        logging.getLogger("autoreup").warning("Chưa chạy được bước khởi động của Kho (%s), sẽ thử lại sau", loi.detail)
        return False
    threading.Thread(target=backfill_sizes, daemon=True).start()   # mục Kho cũ chưa có độ phân giải thật: đọc bằng ffprobe một lần
    return True


def _thu_lai_buoc_khoi_dong_kho() -> None:
    while True:
        time.sleep(30)
        if _buoc_khoi_dong_kho():
            return


@asynccontextmanager
async def lifespan(_app):
    dang_ky_viec_cac_tang()   # loại việc của 3 tầng (phải có trước bước khởi động của Kho vì việc chuyển cấu hình cũ tạo việc lịch)
    await run_in_threadpool(csdl_chinh.khoi_dong)   # SQLite là cơ sở dữ liệu chính: nạp (lần đầu: chuyển từ Firebase/file cũ) TRƯỚC khi các bộ định giờ đọc; mất mạng khi đang chuyển thì đọc/ghi báo 503 chứ không coi là trống
    await run_in_threadpool(dong_bo_firebase.khoi_dong)   # chỉ còn tác dụng khi SQLITE_CHINH=0: nạp dữ liệu nhẹ từ Firebase TRƯỚC khi các bộ định giờ đọc (tắt thì bỏ qua; mất mạng thì đọc/ghi báo 503 chứ không coi là trống)
    if not _buoc_khoi_dong_kho():   # Firebase (nguồn chính) chưa với tới được: vẫn mở app, thử lại nền thay vì sập
        threading.Thread(target=_thu_lai_buoc_khoi_dong_kho, name="khoi-dong-kho", daemon=True).start()
    ten_phim.khoi_dong()   # đặt tên phim ngay khi Kho có video mới (quy trình bật «Đặt tên phim riêng»); trước các bộ định giờ lấy video
    start_scheduler()      # bộ định giờ của tab Lịch: luồng nền chạy cùng server
    start_workflows()      # bộ định giờ của các quy trình theo lịch
    start_login_refresh()  # cookie đăng nhập sắp hết hạn: làm mới êm bằng hồ sơ trình duyệt riêng (LOGIN_AUTO_REFRESH=0 để tắt)
    start_studio_sync()    # tự hỏi Studio các video đã gửi tới đâu và gửi lại mục lỗi (STUDIO_AUTO=0 để tắt)
    start_dang_thuc_day()  # đóng trình duyệt đăng bị sót và đánh dấu việc đăng bị mất khi khởi động lại; quét lại mỗi 5 phút (DANG_THUC_DAY=0 để tắt)
    start_ai_cleaner()     # bộ định giờ tự động dọn session chat cũ của AI lúc 8h sáng hàng ngày
    co_so_tac_vu.start_don_dep_dinh_ky()   # dọn tác vụ / file tải lên quá hạn mỗi giờ (DON_TAC_VU=0 để tắt); trước đây chỉ dọn khi có người mở tab Chỉnh sửa
    don_rac.start()        # xoá lại file Kho xoá hụt (file đang mở) và dò file không video nào dùng (DON_RAC_KHO=0 để tắt)
    lich_tang.start_scheduler()   # mỗi tầng một luồng hẹn giờ riêng (LICH_TANG=0 để tắt)
    start_noi_dung()       # tab Nội dung: dọn việc dở rồi tự lập kế hoạch / viết bài / tạo ảnh theo lịch từng Page (mặc định tắt từng Page)
    threading.Thread(target=trinh_duyet_chung.khoi_dong, name="trinh-duyet-chung", daemon=True).start()   # mở sẵn (hoặc nối lại) MỘT trình duyệt dùng chung khi đã bật; xem trinh_duyet_chung.py
    csdl_chinh.start_sao_luu_hang_ngay()   # mỗi ngày một bản sao lưu SQLite về data/backup/ (CSDL_SAO_LUU=0 để tắt)
    dong_bo_firebase.start_sao_luu_hang_ngay()   # chế độ Firebase CHÍNH: mỗi ngày một bản sao lưu về data/backup/ (FIREBASE_BACKUP=0 để tắt)
    thong_bao_windows.start()   # thông báo của Windows khi "Cần chú ý" có mục mới (THONG_BAO_WINDOWS=0 để tắt hẳn; công tắc ở trang AI & hệ thống)
    ban_tin.start()             # bản tin buổi sáng (mặc định 07:30): thẻ ở Tổng quan + thông báo Windows (BAN_TIN_SANG=0 để tắt luồng)
    luot_xem.start()            # sổ bài đã đăng (30 phút) + đo lượt xem mỗi ngày 07:00, chỉ đọc (LUOT_XEM=0 để tắt luồng)
    binh_luan_fb.start()        # bình luận link YouTube vào bài Facebook của bản rút gọn, 5 phút một lần (BINH_LUAN_FB=0 để tắt)
    chuan_bi_truoc.start()      # lúc máy rảnh: làm trước lời gốc, dịch, đọc giọng cho các phim đứng đầu hàng (CHUAN_BI_TRUOC=0 để tắt)
    yield
    await run_in_threadpool(chuan_bi_truoc.dung)   # trước khi đóng trình duyệt: việc chuẩn bị có thể đang hỏi AI web (phần đã làm đã lưu)
    await run_in_threadpool(trinh_duyet_chung.dong_het)   # tắt server bình thường thì đóng luôn trình duyệt chung (bị giết đột ngột thì lần sau tự nối lại)
    await run_in_threadpool(dong_bo_firebase.xa_het)   # tắt server: đẩy nốt các thay đổi còn chờ (ở chế độ CHÍNH chúng chỉ còn trong RAM)


app = FastAPI(lifespan=lifespan)

app.include_router(tac_vu_nen_bo_dinh_tuyen)
app.include_router(phan_tich_bo_dinh_tuyen)
app.include_router(chu_y_bo_dinh_tuyen)
app.include_router(thong_bao_bo_dinh_tuyen)
app.include_router(ban_tin_bo_dinh_tuyen)
app.include_router(nap_lai_bo_dinh_tuyen)
app.include_router(luot_xem_bo_dinh_tuyen)
app.include_router(suc_khoe_bai_bo_dinh_tuyen)
app.include_router(binh_luan_fb_bo_dinh_tuyen)
app.include_router(ten_phim_bo_dinh_tuyen)
app.include_router(quan_tri_bo_dinh_tuyen)
app.include_router(sao_luu_bo_dinh_tuyen)
app.include_router(dong_bo_firebase_bo_dinh_tuyen)
app.include_router(trinh_duyet_bo_dinh_tuyen)
app.include_router(tang_bo_dinh_tuyen)
app.include_router(csdl_bo_dinh_tuyen)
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
app.include_router(chuoi_phan_router)
app.include_router(lich_bo_dinh_tuyen)
app.include_router(tich_hop_snapwc_bo_dinh_tuyen)
app.include_router(tich_hop_studio_bo_dinh_tuyen)
app.include_router(dang_trinh_duyet_bo_dinh_tuyen)
app.include_router(bai_dang_bo_dinh_tuyen)
app.include_router(nhan_dang_giong_noi_bo_dinh_tuyen)
app.include_router(phu_de_bo_dinh_tuyen)
app.include_router(quan_ly_ai_bo_dinh_tuyen)
app.include_router(loi_ai_web_bo_dinh_tuyen)
app.include_router(noi_dung_bo_dinh_tuyen)
app.include_router(quy_trinh_theo_lich_bo_dinh_tuyen)
