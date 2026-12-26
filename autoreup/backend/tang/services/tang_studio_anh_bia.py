"""TẦNG 3 — STUDIO: việc lịch «Chuẩn bị ảnh bìa» (`chuan_bi_anh_bia`, 11/12/2026).

Ảnh bìa để đăng là lựa chọn của việc «Đăng thành phẩm» (`tham_so.anh_bia`, xem `tu_dong_hoa/services/anh_bia_dang.py`). Bước đăng không gọi AI, nên với kiểu
ảnh AI ("ai", "nhan_vat") việc này tạo ảnh TRƯỚC giờ đăng cho các thành phẩm SẮP đăng: đi qua các việc đăng đang bật (việc chạy sớm nhất trước), theo đúng
thứ tự hàng chờ của từng việc, xét `HE_SO_TRUOC` x `limit` thành phẩm đăng được đầu hàng; thành phẩm chưa có ảnh riêng thì tạo (tối đa `so_toi_da` ảnh mỗi
lần, mỗi ảnh khoảng 1 phút). Tách khỏi `tang_studio.py` có chủ đích: `test_buoc_dang_khong_goi_ai` quét file đó để chắc bước đăng không gọi AI."""

from fastapi import HTTPException

from backend.he_thong.services import lich_tang
from backend.tang.services import san_sang, tang_studio

TANG = "studio"
LOAI = "chuan_bi_anh_bia"
SO_MAC_DINH = 3
SO_TOI_DA = 10
HE_SO_TRUOC = 2                     # chuẩn bị trước cho chừng này lần chạy của việc đăng (limit x 2 thành phẩm đầu hàng)


def _kiem_tra(tham_so: dict) -> dict:
    try:
        so = tham_so.get("so_toi_da")
        so = SO_MAC_DINH if so in (None, "") else int(so)
    except (TypeError, ValueError):
        raise HTTPException(422, "Số ảnh mỗi lần phải là số nguyên.") from None
    if not 1 <= so <= SO_TOI_DA:
        raise HTTPException(422, f"Số ảnh mỗi lần phải từ 1 đến {SO_TOI_DA} (mỗi ảnh nhờ AI khoảng 1 phút).")
    return {"so_toi_da": so}


def viec_dang_can_anh() -> list:
    """Các việc đăng ĐANG BẬT có kiểu ảnh bìa AI, việc chạy sớm nhất trước: [(việc, kiểu)]."""
    from backend.tu_dong_hoa.services import anh_bia_dang
    ds = [(v, anh_bia_dang.chuan_hoa_kieu(v.get("tham_so"))) for v in lich_tang.danh_sach(TANG) if v.get("loai") == "dang_thanh_pham" and v.get("bat")]
    return sorted(((v, k) for v, k in ds if k in anh_bia_dang.KIEU_AI), key=lambda vk: vk[0].get("lan_toi") or float("inf"))


def co_viec_chuan_bi() -> bool:
    """Có việc «Chuẩn bị ảnh bìa» đang bật không."""
    return any(v.get("loai") == LOAI and v.get("bat") for v in lich_tang.danh_sach(TANG))


def can_chuan_bi() -> list:
    """Thành phẩm sắp đăng còn đợi ảnh bìa: [(mục Kho, kiểu, tên việc đăng)], đúng thứ tự sẽ chuẩn bị. Một thành phẩm thuộc nhiều việc thì lấy việc chạy sớm
    nhất. Chỉ xét thành phẩm việc đăng sẽ đăng được (qua cổng Studio, có nơi đăng hợp)."""
    from backend.tu_dong_hoa.services import anh_bia_dang
    ra, da_xet = [], set()
    for v, kieu in viec_dang_can_anh():
        ts = v.get("tham_so") or {}
        toi_da = max(1, int(ts.get("limit") or tang_studio.GIOI_HAN_MAC_DINH)) * HE_SO_TRUOC
        dem = 0
        for m in tang_studio.xep_theo_thu_tu(tang_studio.ung_vien_dang(ts), tang_studio.thu_tu_cua(v["id"])):
            if dem >= toi_da:
                break
            if not anh_bia_dang.can_tao(m) or not tang_studio.loc_noi_dang(m, ts.get("dich_ids") or []) or not san_sang.kiem_tra(m["id"])[0]:
                continue
            dem += 1
            if m["id"] in da_xet:
                continue
            da_xet.add(m["id"])
            if anh_bia_dang.cho_anh_bia(m, kieu):
                ra.append((m, kieu, v.get("ten") or ""))
    return ra


def _chuan_bi_anh_bia(tham_so: dict) -> dict:
    """Một lượt: {tao, dung_lai, loi: [..], het_luot, con, trang_thai?}. `con` = thành phẩm còn đợi ảnh sau lượt này (để lần sau)."""
    from backend.ai.services import lam_moi_thumbnail
    from backend.kho_video.services import kho
    from backend.tu_dong_hoa.services import anh_bia_dang
    kho.require_library()
    can = can_chuan_bi()
    ra = {"tao": 0, "dung_lai": 0, "loi": [], "het_luot": 0, "con": 0}
    if not can:
        return ra
    ly_do = lam_moi_thumbnail.ly_do_doi()
    if ly_do:                                                    # chưa có AI / Gemini đang nghỉ: đợi, không thử (không tính lần lỗi cho thành phẩm)
        ra.update(trang_thai="doi_ai", ly_do=ly_do[0], con=len(can))
        return ra
    lam = 0
    for muc, kieu, _ten in can:
        if anh_bia_dang.het_luot(muc, kieu):
            ra["het_luot"] += 1
            continue
        if lam >= tham_so["so_toi_da"] or lam_moi_thumbnail.dang_nghi():
            ra["con"] += 1
            continue
        lam += 1
        try:
            kq = anh_bia_dang.chuan_bi(muc["id"], kieu)
        except Exception as e:                                   # một ảnh lỗi không chặn ảnh khác
            ra["loi"].append(f"{(muc.get('title') or muc['id'])[:60]}: {str(e)[:140]}")
            continue
        ra["tao" if kq["cach"] == "tao" else "dung_lai"] += 1
    ra["loi"] = ra["loi"][:5]
    return ra


def dang_ky_viec() -> None:
    lich_tang.dang_ky(TANG, LOAI, _chuan_bi_anh_bia, "Tạo ảnh bìa bằng AI cho thành phẩm sắp đăng (theo kiểu ảnh bìa của từng việc đăng)",
                      kiem_tra=_kiem_tra, tham_so_mau={"so_toi_da": SO_MAC_DINH})
