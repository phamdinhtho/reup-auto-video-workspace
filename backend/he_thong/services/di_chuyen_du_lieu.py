"""Chuyển dữ liệu khi đổi tên nhóm thành phẩm trong Kho từ "ClipNest" sang "AutoReup".

Chạy một lần mỗi lần khởi động (lifespan, trước các luồng nền), idempotent: không còn gì để đổi thì không ghi gì.
Đổi tên thư mục `<kho>/ClipNest/` thành `<kho>/AutoReup/`, sửa các trường đường dẫn tương đối và `platform` trong chỉ mục
Kho, và các nguồn `ClipNest`/`ClipNest/<kênh>` của quy trình theo lịch. Không bao giờ ghi đè file có sẵn: nếu thư mục
mới đã tồn tại thì chuyển từng mục con, mục nào trùng tên thì để nguyên chỗ cũ (đường dẫn của nó giữ như cũ).
"""

import shutil

from backend.kho_video.services import kho
from backend.tu_dong_hoa.services import quy_trinh

NEN_TANG_CU = "ClipNest"
# Các trường của một mục Kho giữ đường dẫn tương đối so với thư mục kho (file hoặc thư mục)
TRUONG_DUONG_DAN = ("rel", "audio_rel", "thumb_rel", "thumb_vi_rel", "srt_rel", "cues_rel", "cues_tho_rel", "tr_rel", "voice_rel", "scan_rel")


def _chuyen_thu_muc(thu_muc_cu, thu_muc_moi) -> None:
    """Chuyển thư mục; nếu đích đã có thì gộp từng mục con, mục trùng tên thì giữ nguyên."""
    if not thu_muc_cu.is_dir():
        return
    if not thu_muc_moi.exists():
        thu_muc_cu.rename(thu_muc_moi)
        return
    for muc_con in list(thu_muc_cu.iterdir()):
        dich = thu_muc_moi / muc_con.name
        if not dich.exists():
            shutil.move(str(muc_con), str(dich))
        elif muc_con.is_dir() and dich.is_dir():
            _chuyen_thu_muc(muc_con, dich)
        # trùng tên file: không ghi đè, giữ chỗ cũ
    try:
        thu_muc_cu.rmdir()                              # chỉ xoá khi đã rỗng
    except OSError:
        pass

def doi_ten_nhom_thanh_pham(ten_nen_tang_cu: str = NEN_TANG_CU, ten_nen_tang_moi: str | None = None) -> dict:
    """Trả số thư mục, mục và nguồn đã đổi; bỏ qua nếu Kho tắt hoặc chưa có dữ liệu cũ."""
    ten_nen_tang_moi = ten_nen_tang_moi or kho.PRODUCT_PLATFORM
    ket_qua = {"moved_dir": False, "items": 0, "sources": 0}
    if ten_nen_tang_cu == ten_nen_tang_moi or not kho.LIBRARY_ENABLED:
        return ket_qua
    thu_muc_kho = kho.LIBRARY_DIR
    thu_muc_cu, thu_muc_moi = thu_muc_kho / ten_nen_tang_cu, thu_muc_kho / ten_nen_tang_moi
    with kho._index_lock:
        cac_muc = kho._load_index()
        muc_can_sua = [muc for muc in cac_muc if muc.get("platform") == ten_nen_tang_cu
                       or any(str(muc.get(truong) or "").startswith(ten_nen_tang_cu + "/") for truong in TRUONG_DUONG_DAN)]
        if thu_muc_cu.is_dir():
            _chuyen_thu_muc(thu_muc_cu, thu_muc_moi)
            ket_qua["moved_dir"] = True
        for muc in muc_can_sua:
            for truong in TRUONG_DUONG_DAN:
                gia_tri = muc.get(truong)
                if isinstance(gia_tri, str) and gia_tri.startswith(ten_nen_tang_cu + "/"):
                    duong_dan_moi = f"{ten_nen_tang_moi}/{gia_tri[len(ten_nen_tang_cu) + 1:]}"
                    if (thu_muc_kho / duong_dan_moi).exists():
                        muc[truong] = duong_dan_moi
            if muc.get("platform") == ten_nen_tang_cu:
                muc["platform"] = ten_nen_tang_moi
        if muc_can_sua:
            kho._save_index(cac_muc)
            ket_qua["items"] = len(muc_can_sua)
    with quy_trinh._lock:
        cac_quy_trinh = quy_trinh._load()
        so_quy_trinh_da_sua = 0
        for muc_quy_trinh in cac_quy_trinh:
            nguon = muc_quy_trinh.get("sources")
            if not isinstance(nguon, list):
                continue
            nguon_moi = [f"{ten_nen_tang_moi}{gia_tri[len(ten_nen_tang_cu):]}" if isinstance(gia_tri, str) and (gia_tri == ten_nen_tang_cu or gia_tri.startswith(ten_nen_tang_cu + "/")) else gia_tri for gia_tri in nguon]
            if nguon_moi != nguon:
                muc_quy_trinh["sources"] = nguon_moi
                so_quy_trinh_da_sua += 1
        if so_quy_trinh_da_sua:
            quy_trinh._save(cac_quy_trinh)
            ket_qua["sources"] = so_quy_trinh_da_sua
    if ket_qua["moved_dir"] or ket_qua["items"] or ket_qua["sources"]:
        print(f"Đã chuyển nhóm Kho '{ten_nen_tang_cu}' sang '{ten_nen_tang_moi}': {ket_qua['items']} mục, {ket_qua['sources']} quy trình.")
    return ket_qua
