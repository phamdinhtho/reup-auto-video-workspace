"""Ảnh bìa ĐỂ ĐĂNG do tầng Studio quản lý (11/12/2026, người dùng: "cần chuyển luôn phần ảnh bìa sang studio luôn quản lý chung", chọn "Studio chuẩn bị trước").

Trước đây quy trình (tầng Xử lý) tạo ảnh bìa (`new_cover`, `cover_style`, `thumb_vi`) còn việc đăng chọn "dùng nguyên ảnh bìa gốc": hai chỗ cùng quyết định một
chuyện nên dễ chọn trái nhau. Nay MỌI lựa chọn ảnh bìa nằm ở việc «Đăng thành phẩm» (`tham_so.anh_bia`, xem `KIEU`), quy trình chỉ dựng video:
- "ai": AI (Gemini, dự phòng Meta AI) vẽ lại từ ảnh bìa gốc của video gốc, chữ là tên thành phẩm (`quy_trinh.tao_anh_bia_moi`, kiểu thường).
- "nhan_vat": máy cắt 2 đến 3 nhân vật từ video, AI hài hoà và vẽ chữ (`tao_anh_bia_moi(kieu="nhan_vat")`).
- "goc": nguyên ảnh bìa gốc của video gốc lúc đăng (`dang_trinh_duyet.anh_bia_goc_dang`, không gọi AI).
- "co_san": không tạo gì: đăng bằng ảnh bìa riêng thành phẩm đang có (tạo tay ở Kho, hay quy trình cũ đã tạo), không có thì nền tảng tự chọn.

Bước ĐĂNG vẫn không gọi AI (quy ước 20/11/2026, `test_buoc_dang_khong_goi_ai`): với kiểu AI, việc «Chuẩn bị ảnh bìa» (`tang/services/tang_studio_anh_bia.py`)
tạo ảnh cho các thành phẩm sắp đăng TRƯỚC giờ đăng, còn việc đăng bỏ qua thành phẩm chưa có ảnh (đăng thành phẩm khác, không tính vào giới hạn).
Kết quả lần chuẩn bị gần nhất của từng thành phẩm (lỗi, số lần lỗi) nằm ở `anh_bia_dang` của mục Kho (`kho.set_anh_bia_dang`); lỗi `LOI_TOI_DA` lần thì
thôi tự tạo và "Cần chú ý" nhắc người dùng tạo tay ở Kho hoặc đổi kiểu. File này KHÔNG được bộ đăng import (bộ đăng chỉ đọc ảnh đã có)."""

import time
from pathlib import Path

from backend.kho_video.services import kho as lib

KIEU = ("ai", "nhan_vat", "goc", "co_san")
KIEU_AI = ("ai", "nhan_vat")
KIEU_MAC_DINH = "co_san"           # việc đăng cũ chưa chọn: như trước khi có lựa chọn (ảnh riêng nếu có, không thì nền tảng tự chọn)
NHAN_KIEU = {"ai": "AI vẽ lại từ ảnh bìa gốc", "nhan_vat": "ghép 2–3 nhân vật từ video", "goc": "nguyên ảnh bìa gốc", "co_san": "ảnh đang có"}
LOI_TOI_DA = 3                     # lỗi chừng này lần (không tính lỗi tạm thời phía AI) thì thôi tự tạo, để người dùng xử lý


def chuan_hoa_kieu(tham_so: dict | None) -> str:
    """Kiểu ảnh bìa của một việc đăng: `anh_bia` nếu hợp lệ; việc cũ chỉ có `anh_bia_goc: true` (trước 11/12/2026) là "goc"; còn lại `KIEU_MAC_DINH`."""
    ts = tham_so or {}
    k = ts.get("anh_bia")
    if k in KIEU:
        return k
    return "goc" if ts.get("anh_bia_goc") else KIEU_MAC_DINH


def can_tao(muc: dict | None) -> bool:
    """Thành phẩm này có đặt ảnh bìa riêng khi đăng không: bản Shorts thì không (YouTube không cho đặt ảnh bìa riêng cho Shorts)."""
    return bool(muc and muc.get("product")) and not lib.la_shorts(muc)


def da_co(muc: dict | None) -> bool:
    """Thành phẩm đã có ảnh bìa riêng còn file (ô `thumb_vi_rel`)."""
    return bool(muc) and lib._thumb_vi_path(muc) is not None


def cho_anh_bia(muc: dict | None, kieu: str) -> bool:
    """Việc đăng kiểu `kieu` phải ĐỢI ảnh bìa cho thành phẩm này: kiểu AI, thành phẩm cần ảnh riêng mà chưa có."""
    return kieu in KIEU_AI and can_tao(muc) and not da_co(muc)


def trang_thai(muc: dict | None) -> dict:
    """Kết quả lần chuẩn bị gần nhất ({kieu, so_lan, loi, at, tam_thoi}) hoặc {}."""
    tt = (muc or {}).get("anh_bia_dang")
    return tt if isinstance(tt, dict) else {}


def het_luot(muc: dict | None, kieu: str) -> bool:
    """Đã lỗi `LOI_TOI_DA` lần cho ĐÚNG kiểu này (đổi kiểu thì đếm lại): việc chuẩn bị không tự thử nữa."""
    tt = trang_thai(muc)
    return tt.get("kieu") == kieu and int(tt.get("so_lan") or 0) >= LOI_TOI_DA


def ly_do_cho(muc: dict | None, kieu: str) -> str:
    """Một câu cho hàng chờ đăng: vì sao thành phẩm còn đợi ảnh bìa."""
    tt = trang_thai(muc)
    if het_luot(muc, kieu):
        return (f"Tạo ảnh bìa ({NHAN_KIEU[kieu]}) lỗi {tt.get('so_lan')} lần: {str(tt.get('loi') or '')[:140]}. Tạo ảnh tay ở Kho (Tạo ảnh bìa mới) "
                "hoặc đổi kiểu ảnh bìa của việc đăng")
    cau = f"Chờ việc «Chuẩn bị ảnh bìa» tạo ảnh ({NHAN_KIEU[kieu]})"
    if tt.get("kieu") == kieu and tt.get("loi"):
        cau += f"; lần trước lỗi: {str(tt['loi'])[:120]}"
    return cau


def _thanh_pham_dai(muc: dict) -> dict | None:
    """Thành phẩm dài mà bản rút gọn cho Facebook `muc` được cắt từ đó (`product.cha`), nếu còn."""
    cha = (muc.get("product") or {}).get("cha")
    return lib.get_item(cha) if lib.la_fb_ngan(muc) and cha else None


def chuan_bi(ma_muc: str, kieu: str) -> dict:
    """Chuẩn bị ảnh bìa kiểu `kieu` (AI) cho thành phẩm `ma_muc`, lưu thành ảnh bìa riêng của nó. Theo thứ tự, dừng ở cách đầu tiên được:
    1. bản rút gọn cho Facebook: chép ảnh của thành phẩm dài cùng video;
    2. ảnh bìa mới đã lưu ở VIDEO GỐC (`kho.get_anh_bia_moi`) còn dùng được: tạo tay ở Kho, hoặc cùng chữ in lên ảnh và cùng kiểu, đúng khổ thành phẩm
       (thành phẩm dựng lại / bản cũ đã có ảnh: không gọi AI lần nữa);
    3. nhờ AI tạo (`quy_trinh.tao_anh_bia_moi`, lâu khoảng 1 phút) rồi lưu bản chép ở video gốc cho lần sau.
    Trả {"cach": "chep_ban_dai" | "dung_lai" | "tao", "mo_ta"}. Lỗi thì ghi `anh_bia_dang` (đếm lần, trừ lỗi tạm thời phía AI) rồi ném lại."""
    from backend.ai.services import lam_moi_thumbnail
    from backend.tu_dong_hoa.services import quy_trinh
    if kieu not in KIEU_AI:
        raise ValueError(f"Kiểu ảnh bìa «{kieu}» không cần chuẩn bị")
    muc = lib.get_item(ma_muc)
    if not muc or not can_tao(muc):
        raise ValueError("Không phải thành phẩm cần ảnh bìa riêng")
    nguon_id = (muc.get("product") or {}).get("source_id")
    nguon = lib.get_item(nguon_id) if nguon_id else None
    kieu_anh = "nhan_vat" if kieu == "nhan_vat" else None
    try:
        dai = _thanh_pham_dai(muc)
        anh_dai = lib._thumb_vi_path(dai) if dai else None
        if anh_dai is not None:
            quy_trinh._chep_anh_vao_thanh_pham(anh_dai, ma_muc)
            ket = {"cach": "chep_ban_dai", "mo_ta": "Chép ảnh bìa của video dài"}
        else:
            tieu_de = muc.get("title") or ""
            tieu_de_anh = tieu_de if tieu_de and nguon and tieu_de != nguon.get("title") else None   # tên đã viết lại / dịch thì in lên ảnh
            khung = (muc.get("width"), muc.get("height")) if muc.get("width") and muc.get("height") else None
            da_luu = lib.get_anh_bia_moi(nguon_id) if nguon_id else None
            if da_luu is not None and not quy_trinh._sai_kho(da_luu[0], khung) and (
                    da_luu[1].get("tay") or da_luu[1].get("khoa") == quy_trinh._khoa_anh_bia_moi(tieu_de_anh, kieu_anh)):
                quy_trinh._chep_anh_vao_thanh_pham(Path(da_luu[0]), ma_muc)
                luc = str(da_luu[1].get("at") or "").replace("T", " ")
                ket = {"cach": "dung_lai", "mo_ta": "Dùng lại ảnh bìa đã tạo" + (f" lúc {luc}" if luc else "") + ", không gọi AI lại"}
            else:
                info = quy_trinh.tao_anh_bia_moi(ma_muc, tieu_de=tieu_de_anh, nguon_id=nguon_id, kieu=kieu_anh)
                mo_ta = quy_trinh._mo_ta_anh_bia(info)
                if nguon_id:
                    lib.save_anh_bia_moi(nguon_id, lib._thumb_vi_path(lib.get_item(ma_muc) or {}),
                                         {"khoa": quy_trinh._khoa_anh_bia_moi(tieu_de_anh, kieu_anh), "kieu": kieu_anh, "tay": False, "mo_ta": mo_ta})
                ket = {"cach": "tao", "mo_ta": mo_ta + (f" · {info['ghi_chu']}" if info.get("ghi_chu") else "")}
    except Exception as e:
        loi = (str(e) or type(e).__name__).strip()
        tam_thoi = lam_moi_thumbnail.loi_tam_thoi(loi) or lam_moi_thumbnail.dang_nghi()
        cu = trang_thai(muc)
        so_lan = int(cu.get("so_lan") or 0) if cu.get("kieu") == kieu else 0
        lib.set_anh_bia_dang(ma_muc, {"kieu": kieu, "so_lan": so_lan + (0 if tam_thoi else 1), "loi": loi[:300], "tam_thoi": tam_thoi,
                                      "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        raise
    lib.set_anh_bia_dang(ma_muc, None)
    return ket
