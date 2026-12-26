"""Chuyển lựa chọn ẢNH BÌA từ quy trình sang việc đăng của tầng Studio (11/12/2026, người dùng: "cần chuyển luôn phần ảnh bìa sang studio luôn quản lý chung",
chọn "Studio chuẩn bị trước"). Chạy MỘT lần lúc khởi động (dấu `DAU` trong `lich_tang.db`):

- Mỗi việc «Đăng thành phẩm» chưa có `anh_bia` nhận kiểu ảnh bìa từ cấu hình cũ: `anh_bia_goc: true` → "goc"; không thì theo quy trình nó đăng (`quy_trinh` =
  tên quy trình): `new_cover` → "nhan_vat" nếu `cover_style` = "nhan_vat", không thì "ai"; `thumb_vi` (ảnh bìa tiếng Việt, cũng do AI vẽ lại) → "ai"; không
  bật gì → "co_san" (như trước: ảnh riêng nếu có). Việc đăng mọi quy trình (`quy_trinh` rỗng) lấy kiểu chung khi mọi quy trình cùng một kiểu, khác nhau thì
  "co_san" và ghi lại để người dùng tự chọn.
- Có việc đăng nào ra kiểu AI mà chưa có việc «Chuẩn bị ảnh bìa» thì tạo một việc BẬT ("Hệ thống · Chuẩn bị ảnh bìa", mỗi 30 phút, 3 ảnh mỗi lần): không có
  nó thì việc đăng kiểu AI đợi ảnh mãi. Việc này không đăng gì nên được bật sẵn (khác việc đăng công khai).
- Cấu hình ảnh bìa cũ trong quy trình được GIỮ nguyên (mô hình bỏ qua các khoá đó) để đọc lại khi cần.

Đọc cấu hình quy trình THÔ (`quy_trinh._load`) vì `WorkflowOptions` đã bỏ các trường ảnh bìa. Lỗi ở một việc (tham số không còn hợp lệ, nơi đăng đã xoá)
thì giữ nguyên việc đó, ghi chú và không đặt dấu: lần khởi động sau thử lại."""

import logging
import time

from fastapi import HTTPException

from backend.he_thong.services import lich_tang

log = logging.getLogger("autoreup.tang")
DAU = "da_chuyen_anh_bia_sang_studio"
TEN_VIEC_CHUAN_BI = "Hệ thống · Chuẩn bị ảnh bìa"


def kieu_cua_quy_trinh(options: dict | None) -> str:
    """Kiểu ảnh bìa tương ứng cấu hình ảnh bìa cũ của một quy trình (dict thô)."""
    o = options or {}
    if not o.get("save_product", True):
        return "co_san"
    if o.get("new_cover"):
        return "nhan_vat" if o.get("cover_style") == "nhan_vat" else "ai"
    if o.get("thumb_vi"):
        return "ai"
    return "co_san"


def chuyen() -> dict:
    """Trả {"doi": [(tên việc, kiểu)], "tao": [tên việc đã tạo], "ghi_chu": [...]}; {} nếu đã chuyển rồi."""
    from backend.tang.services import tang_studio_anh_bia
    from backend.tu_dong_hoa.services import quy_trinh
    if lich_tang.lay_meta(DAU):
        return {}
    with quy_trinh._lock:
        wfs = quy_trinh._load()
    theo_ten = {(w.get("name") or ""): kieu_cua_quy_trinh(w.get("options")) for w in wfs}
    ra: dict = {"doi": [], "tao": [], "ghi_chu": []}
    can_chuan_bi = False
    for v in lich_tang.danh_sach("studio"):
        if v.get("loai") != "dang_thanh_pham":
            continue
        ts = dict(v.get("tham_so") or {})
        if ts.get("anh_bia"):
            kieu = ts["anh_bia"]
        else:
            ten_qt = str(ts.get("quy_trinh") or "")
            if ts.get("anh_bia_goc"):
                kieu = "goc"
            elif ten_qt:
                kieu = theo_ten.get(ten_qt, "co_san")
            else:
                cac = set(theo_ten.values())
                kieu = next(iter(cac)) if len(cac) == 1 else "co_san"
                if len(cac) > 1:
                    ra["ghi_chu"].append(f"«{v.get('ten')}» đăng thành phẩm của mọi quy trình mà các quy trình dùng ảnh bìa khác nhau: đặt «ảnh đang có», "
                                         "hãy tự chọn kiểu ảnh bìa ở việc đăng.")
            ts.pop("anh_bia_goc", None)
            ts.pop("_viec_id", None)
            try:
                lich_tang.sua("studio", v["id"], tham_so={**ts, "anh_bia": kieu})
                ra["doi"].append((v.get("ten"), kieu))
            except HTTPException as loi:
                ra["ghi_chu"].append(f"«{v.get('ten')}»: chưa đặt được kiểu ảnh bìa ({loi.detail}); lần khởi động sau thử lại.")
                ra.setdefault("loi", True)
                continue
        if kieu in ("ai", "nhan_vat"):
            can_chuan_bi = True
    if can_chuan_bi and not any(v.get("loai") == tang_studio_anh_bia.LOAI for v in lich_tang.danh_sach("studio")):
        try:
            lich_tang.tao("studio", tang_studio_anh_bia.LOAI, TEN_VIEC_CHUAN_BI, bat=True, che_do="khoang", moi_gio=0.5,
                          tham_so={"so_toi_da": tang_studio_anh_bia.SO_MAC_DINH})
            ra["tao"].append(TEN_VIEC_CHUAN_BI)
        except HTTPException as loi:
            ra["ghi_chu"].append(f"Chưa tạo được việc «{TEN_VIEC_CHUAN_BI}» ({loi.detail}); lần khởi động sau thử lại.")
            ra["loi"] = True
    if not ra.pop("loi", False):
        lich_tang.dat_meta(DAU, time.strftime("%Y-%m-%dT%H:%M:%S"))
    if ra["doi"] or ra["tao"] or ra["ghi_chu"]:
        log.info("Đã chuyển lựa chọn ảnh bìa sang việc đăng của Studio: %s", ra)
    return ra
