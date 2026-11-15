"""Bù bản ghi cho các công đoạn mới (`meta`, `product`, `newcover` của quy trình chuẩn, thêm 07/11/2026) trên video ĐÃ xử lý trước đó.

Các công đoạn này trước đây không được ghi nhận, nên video cũ không có bản ghi và trang Kết quả video / cổng vào hàng chờ Studio sẽ coi là "chưa làm". Ở đây
SUY RA từ dữ liệu đang có và chỉ ghi khi có bằng chứng:
- `product`: video gốc có thành phẩm trong Kho.
- `meta`: video gốc có tên/mô tả đã viết lại (`meta_vi`), hoặc thành phẩm mang tên khác video gốc (đã được viết lại).
- `newcover`: có thành phẩm của video đang có ảnh bìa riêng.
Không có bằng chứng thì để nguyên (công đoạn hiện "chưa làm", người dùng chạy lại hoặc duyệt thủ công). Chỉ chạy MỘT lần (dấu `DAU` ở cơ sở dữ liệu lịch)."""

import logging
import time

from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.he_thong.services import lich_tang
from backend.kho_video.services import kho
from backend.tang.services import san_sang

log = logging.getLogger("autoreup.tang")
DAU = "da_bo_sung_cong_doan_meta_product_newcover"
CAC_BUOC = ("meta", "product", "newcover")


def bo_sung() -> dict:
    """Trả {"video": số video được bù, "buoc": {mã: số lần ghi}}; {} nếu đã chạy trước đó."""
    if lich_tang.lay_meta(DAU):
        return {}
    muc = kho.list_items()
    theo_nguon: dict = {}
    for p in muc:
        sid = (p.get("product") or {}).get("source_id")
        if sid:
            theo_nguon.setdefault(sid, []).append(p)
    ra = {"video": 0, "buoc": {k: 0 for k in CAC_BUOC}}
    for n in muc:
        if n.get("product") or (n.get("flow") or {}).get("status") != "done":
            continue
        opts, _ten = san_sang._tuy_chon(n)
        if opts is None:                                          # không biết quy trình: không biết công đoạn nào áp dụng, để người dùng duyệt tay
            continue
        sigs = chuan.signatures(n, opts)
        da_co = n.get("stages") if isinstance(n.get("stages"), dict) else {}
        sp = theo_nguon.get(n["id"], [])
        suy = {}
        if "product" in sigs and "product" not in da_co and sp:
            suy["product"] = True
        if "meta" in sigs and "meta" not in da_co and (isinstance(n.get("meta_vi"), dict) or any((p.get("title") or "") != (n.get("title") or "") for p in sp)):
            suy["meta"] = True
        if "newcover" in sigs and "newcover" not in da_co and any(kho.public_item(p).get("has_thumb_vi") for p in sp):
            suy["newcover"] = True
        if suy:
            chuan.record(n["id"], {k: chuan.make_record("success", sigs[k]) for k in suy})
            ra["video"] += 1
            for k in suy:
                ra["buoc"][k] += 1
    lich_tang.dat_meta(DAU, time.strftime("%Y-%m-%dT%H:%M:%S"))
    log.info("Đã bù bản ghi công đoạn mới cho video cũ: %s", ra)
    return ra


DAU_META_DICH = "da_bo_sung_meta_che_do_dich"
BANG_CHUNG_META_DICH = ("translate", "voice", "render", "edit", "qc", "product")


def bo_sung_meta_che_do_dich() -> int:
    """Từ 16/11/2026 bước "Viết lại tên và mô tả" (`meta`) áp dụng cả chế độ dịch và là bước bắt buộc của thành phẩm, nhưng trước đó ở chế độ này nó chạy mà KHÔNG
    được ghi nhận (`quy_trinh._build_request` luôn viết lại tên ngay trước khi tạo tác vụ lồng tiếng). Video đã qua bước đó mà thiếu bản ghi sẽ bị coi là chưa làm:
    cổng Studio chặn và quy trình tự đặt lại rồi xử lý lại hàng loạt. Bằng chứng đã qua: có bản ghi của một công đoạn sau nó (`BANG_CHUNG_META_DICH`), có tác vụ
    lồng tiếng (`flow.job_id`) hoặc có thành phẩm. Chỉ chạy MỘT lần (dấu `DAU_META_DICH`). Trả số video được bù."""
    if lich_tang.lay_meta(DAU_META_DICH):
        return 0
    muc = kho.list_items()
    co_thanh_pham = {(p.get("product") or {}).get("source_id") for p in muc if p.get("product")}
    so = 0
    for n in muc:
        if n.get("product"):
            continue
        da_co = n.get("stages") if isinstance(n.get("stages"), dict) else {}
        if "meta" in da_co:
            continue
        if not (any(k in da_co for k in BANG_CHUNG_META_DICH) or (n.get("flow") or {}).get("job_id") or n["id"] in co_thanh_pham):
            continue
        opts, _ten = san_sang._tuy_chon(n)
        if opts is None or opts.get("mode", "dub") != "dub":      # không biết quy trình, hoặc chế độ giữ video gốc (đã ghi nhận `meta` từ trước): để nguyên
            continue
        sig = chuan.signatures(n, opts).get("meta")
        if sig:
            chuan.record(n["id"], {"meta": chuan.make_record("success", sig, steps=[{"name": "Viết lại tên, mô tả và hashtag", "status": "done",
                                                                                    "detail": "Bù bản ghi: video xử lý trước khi bước này được ghi nhận"}])})
            so += 1
    lich_tang.dat_meta(DAU_META_DICH, time.strftime("%Y-%m-%dT%H:%M:%S"))
    log.info("Đã bù bản ghi bước Viết lại tên và mô tả (chế độ dịch) cho %d video", so)
    return so
