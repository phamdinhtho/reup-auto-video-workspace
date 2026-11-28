"""TẦNG 3 — STUDIO: đưa thành phẩm đã xử lý ra ngoài (đăng bằng trình duyệt, gửi Studio) và tạo/đăng nội dung bài viết (tab Nội dung).
Chỉ ĐỌC thành phẩm từ Kho, không tải và không dựng video. Quy trình (tầng 2) KHÔNG đăng: mọi việc đăng theo lịch đi qua đây.

Việc lịch của tầng này:
- `dang_thanh_pham`: xếp hàng đăng các thành phẩm chưa Hoàn thành lên các nơi đăng đã chọn. ĐĂNG CÔNG KHAI nên không có việc mặc định:
  người dùng phải tự tạo và chọn nơi đăng; mỗi lần tối đa `limit` video; nơi đã có bài thì bỏ qua (không đăng trùng); thành phẩm có lần
  đăng trước lỗi (có thể video đã lên) hoặc đang có việc đăng thì bỏ qua, để người dùng xem ở Kho.
- `quet_noi_dung`: một lượt quét của tab Nội dung (lập kế hoạch, viết bài, tạo ảnh, đăng bài đã duyệt theo cài đặt từng Page)."""

from fastapi import HTTPException

from backend.he_thong.services import lich_tang
from backend.tang.services import san_sang

TANG = "studio"
GIOI_HAN_MAC_DINH = 2
GIOI_HAN_TOI_DA = 10


def _kiem_tra_dang(tham_so: dict) -> dict:
    from backend.tu_dong_hoa.services import dang_trinh_duyet
    dich = tham_so.get("dich_ids")
    if not isinstance(dich, list) or not dich or not all(isinstance(d, str) and d for d in dich):
        raise HTTPException(422, "Chọn ít nhất một nơi đăng (dich_ids).")
    dich = list(dict.fromkeys(dich))
    ds = [dang_trinh_duyet._tim_dich(d) for d in dich]        # 404 nếu nơi đăng không còn
    if len({d["nen_tang"] for d in ds}) != len(ds):
        raise HTTPException(422, "Mỗi nền tảng chỉ chọn một nơi đăng.")
    try:
        gioi_han = int(tham_so.get("limit") or GIOI_HAN_MAC_DINH)
    except (TypeError, ValueError):
        raise HTTPException(422, "Số video phải là số nguyên.") from None
    if not 1 <= gioi_han <= GIOI_HAN_TOI_DA:
        raise HTTPException(422, f"Số video mỗi lần phải từ 1 đến {GIOI_HAN_TOI_DA} (đăng công khai khó thu hồi).")
    quy_trinh = str(tham_so.get("quy_trinh") or "").strip()[:80]         # rỗng = thành phẩm của mọi quy trình
    return {"dich_ids": dich, "limit": gioi_han, "nhan_ai": bool(tham_so.get("nhan_ai")), "quy_trinh": quy_trinh}


def _can_dang(muc: dict) -> bool:
    """Cùng luật với quy trình `_dang_duoc`: chưa Hoàn thành, lần đăng trước không lỗi (trừ lỗi chắc chắn chưa có bài), không còn việc đang xếp."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet
    if muc.get("completed"):
        return False
    pub = muc.get("publish") or {}
    if (pub.get("error") or pub.get("status") == "error") and not dang_trinh_duyet.loi_an_toan(pub):
        return False
    return not dang_trinh_duyet.dang_cho_muc(muc["id"])


NEN_TANG_PHU = {"shorts": "youtube", "fb_ngan": "facebook"}     # nền tảng DUY NHẤT của từng loại thành phẩm phụ (`kho.KIEU_PHU`)


def loc_noi_dang(muc: dict, dich_ids: list) -> list:
    """Nơi đăng thật sự của thành phẩm `muc` trong `dich_ids` (28/11/2026): thành phẩm phụ chỉ lên nền tảng của nó (`NEN_TANG_PHU`); thành phẩm CHÍNH của quy trình
    bật `fb_ngan` thì bỏ Facebook (Facebook nhận bản rút gọn), trừ khi video không dài hơn mốc cắt đủ nhiều (bản rút gọn không được cắt, đăng nguyên video)."""
    from backend.dung_video.services import cat_shorts
    from backend.kho_video.services import kho
    from backend.tu_dong_hoa.services import dang_trinh_duyet, quy_trinh
    nt = {x.get("id"): x.get("nen_tang") for x in dang_trinh_duyet.danh_sach_dich()}
    phu = kho.kieu_phu(muc)
    if phu:
        return [d for d in dich_ids if nt.get(d) == NEN_TANG_PHU[phu]]
    if not muc.get("product"):
        return list(dich_ids)
    try:
        qt = quy_trinh.lookup(name=(muc.get("product") or {}).get("workflow") or "")
    except Exception:
        qt = None
    o = (qt or {}).get("options") or {}
    if o.get("fb_ngan") and o.get("save_product", True) and float(muc.get("duration") or 0) >= int(o.get("fb_ngan_phut") or 15) * 60 + cat_shorts.DU_DAI_TOI_THIEU:
        return [d for d in dich_ids if nt.get(d) != "facebook"]
    return list(dich_ids)


def cho_ban_facebook(muc: dict) -> bool:
    """Thành phẩm CHÍNH mà Facebook nhận bản rút gọn thay nó (`loc_noi_dang` bỏ Facebook): đăng xong nó thì CHƯA Hoàn thành video gốc, để video gốc còn
    file cho tới khi bản rút gọn được cắt và đăng (dọn Hoàn thành xoá file video gốc)."""
    from backend.kho_video.services import kho
    from backend.tu_dong_hoa.services import dang_trinh_duyet
    if kho.kieu_phu(muc) or not muc.get("product"):
        return False
    fb = [d.get("id") for d in dang_trinh_duyet.danh_sach_dich() if d.get("nen_tang") == "facebook"]
    return bool(fb) and not any(d in loc_noi_dang(muc, fb) for d in fb)


def dang_mot_thanh_pham(ma_muc: str, dich_ids: list, nhan_ai: bool = False, chay_thu: bool = False) -> list:
    """Xếp hàng đăng MỘT thành phẩm lên các nơi đã chọn và tự chuyển nó (cùng video gốc) sang Hoàn thành khi đăng ĐỦ mọi nơi (một nơi lỗi thì giữ
    nguyên để đăng lại). Nơi đã có link thì bỏ qua nên không đăng trùng; mọi nơi đã có bài từ trước thì hoàn thành luôn. Đặt ảnh bìa riêng của
    thành phẩm khi có. `chay_thu`: làm mọi bước tới nút đăng cuối rồi dừng, KHÔNG đăng và KHÔNG đánh dấu Hoàn thành. Trả danh sách việc đã xếp (rỗng = không có gì mới để đăng)."""
    from backend.kho_video.services import kho
    from backend.tu_dong_hoa.services import dang_trinh_duyet
    if not chay_thu:
        san_sang.yeu_cau(ma_muc)                                 # cổng: chỉ thành phẩm của video đã xử lý ĐỦ các bước mới vào hàng chờ (chạy thử không đăng nên không chặn)
    muc = kho.get_item(ma_muc) or {}
    nguon = (muc.get("product") or {}).get("source_id")
    dich_ids = loc_noi_dang(muc, dich_ids)
    if not dich_ids:                                             # không còn nơi nào hợp với thành phẩm này: KHÔNG coi là đã đăng đủ (không đánh dấu Hoàn thành)
        return []
    phu = kho.kieu_phu(muc)
    if phu:                                                      # thành phẩm phụ chỉ đăng SAU khi video dài đã lên YouTube (Shorts: gắn "Video có liên quan"; bản Facebook: bình luận link)
        if not dich_ids or (not chay_thu and not dang_trinh_duyet.video_dai_cua_shorts(muc)["da_dang"]):
            return []
    dem = {"can": None, "ok": 0, "hong": False}
    giu_nguon = cho_ban_facebook(muc)                            # video dài khi Facebook nhận bản rút gọn: video gốc Hoàn thành khi bản rút gọn đăng xong

    def hoan_thanh_neu_du() -> None:
        if dem["can"] is not None and not dem["hong"] and dem["ok"] >= dem["can"]:
            for ma in ((ma_muc,) if giu_nguon else (ma_muc, nguon)):
                try:
                    if ma:
                        kho.toggle_completed(ma, True)
                except Exception:
                    pass                                         # dấu chỉ để sắp xếp, không được làm hỏng việc đăng

    def xong(ok: bool, loi: str | None) -> None:
        if ok:
            dem["ok"] += 1
        else:
            dem["hong"] = True
        hoan_thanh_neu_du()

    if chay_thu:
        return dang_trinh_duyet.xep_hang(ma_muc, list(dich_ids), chay_thu=True, nhan_ai=nhan_ai, anh_bia=dang_trinh_duyet.co_anh_bia(ma_muc))
    viec = dang_trinh_duyet.xep_hang(ma_muc, list(dich_ids), khi_xong=xong, nhan_ai=nhan_ai, anh_bia=dang_trinh_duyet.co_anh_bia(ma_muc))
    dem["can"] = len(viec)                                       # mọi nơi đã đăng rồi thì can = 0: không có gì chờ, hoàn thành luôn
    hoan_thanh_neu_du()
    return viec


def dang_tay(ma_muc_ds: list, dich_ids: list, nhan_ai: bool = False, chay_thu: bool = False) -> dict:
    """Trang Reels: đăng CHÍNH các thành phẩm người dùng đã chọn lên các nơi đã chọn (cùng đường và cùng quy tắc Hoàn thành với việc lịch `dang_thanh_pham`,
    nhưng không giới hạn số video và không lọc). Một video lỗi không chặn video khác. Trả {xep, bo_qua, loi: [{ma, loi}]}."""
    from backend.kho_video.services import kho
    kho.require_library()
    ra = {"xep": 0, "bo_qua": 0, "loi": []}
    for ma in dict.fromkeys(ma_muc_ds):
        try:
            viec = dang_mot_thanh_pham(ma, dich_ids, nhan_ai, chay_thu)
        except HTTPException as e:
            ra["loi"].append({"ma": ma, "loi": str(e.detail)[:200]})
            continue
        if viec:
            ra["xep"] += 1
        else:
            ra["bo_qua"] += 1                                    # đã đăng đủ các nơi hoặc đang có việc: không có gì mới
    return ra


def _dang_thanh_pham(tham_so: dict) -> dict:
    from backend.kho_video.services import kho
    kho.require_library()
    ra = {"xep": 0, "bo_qua": 0, "chua_du": 0, "loi": []}
    quy_trinh = tham_so.get("quy_trinh") or ""
    ung_vien = sorted((m for m in kho.list_items() if m.get("product") and (not quy_trinh or (m["product"].get("workflow") or "") == quy_trinh)
                       and not kho.public_item(m)["missing"] and _can_dang(m)),
                      key=lambda m: m.get("added_at") or "")
    for muc in ung_vien:
        if ra["xep"] >= tham_so["limit"]:
            break
        if not san_sang.kiem_tra(muc["id"])[0]:
            ra["chua_du"] += 1                                   # chưa xử lý đủ các bước: không vào hàng chờ, không tính là lỗi
            continue
        try:
            viec = dang_mot_thanh_pham(muc["id"], tham_so["dich_ids"], tham_so["nhan_ai"])
        except HTTPException as e:                           # một video không đăng được không chặn video khác
            ra["loi"].append(f"{muc['id']}: {e.detail}"[:160])
            continue
        if viec:
            ra["xep"] += 1
        else:
            ra["bo_qua"] += 1                                # đã đăng đủ các nơi hoặc đang có việc: không tính vào giới hạn
    ra["loi"] = ra["loi"][:5]
    return ra


def _quet_noi_dung(_tham_so: dict) -> dict:
    from backend.noi_dung.services import lich
    return lich.quet()


def dang_ky_viec() -> None:
    lich_tang.dang_ky(TANG, "dang_thanh_pham", _dang_thanh_pham, "Đăng thành phẩm chưa Hoàn thành lên các nơi đăng đã chọn (công khai!)",
                      kiem_tra=_kiem_tra_dang, tham_so_mau={"dich_ids": ["<mã nơi đăng>"], "limit": GIOI_HAN_MAC_DINH, "nhan_ai": False, "quy_trinh": ""})
    lich_tang.dang_ky(TANG, "quet_noi_dung", _quet_noi_dung, "Một lượt quét tab Nội dung (lập kế hoạch, viết bài, tạo ảnh, đăng bài đã duyệt)")
