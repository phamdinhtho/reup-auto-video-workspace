"""TẦNG 3 — STUDIO: đưa thành phẩm đã xử lý ra ngoài (đăng bằng trình duyệt, gửi Studio) và tạo/đăng nội dung bài viết (tab Nội dung).
Chỉ ĐỌC thành phẩm từ Kho, không tải và không dựng video. Quy trình (tầng 2) KHÔNG đăng: mọi việc đăng theo lịch đi qua đây.

Việc lịch của tầng này:
- `dang_thanh_pham`: xếp hàng đăng các thành phẩm chưa Hoàn thành lên các nơi đăng đã chọn. ĐĂNG CÔNG KHAI nên không có việc mặc định:
  người dùng phải tự tạo và chọn nơi đăng; mỗi lần tối đa `limit` video; nơi đã có bài thì bỏ qua (không đăng trùng); thành phẩm có lần
  đăng trước lỗi (có thể video đã lên) hoặc đang có việc đăng thì bỏ qua, để người dùng xem ở Kho. Kiểu ảnh bìa (`anh_bia`, 11/12/2026) nằm ở đây:
  kiểu AI thì thành phẩm chưa có ảnh được bỏ qua (đăng thành phẩm khác) cho tới khi việc «Chuẩn bị ảnh bìa» (`tang_studio_anh_bia`) tạo xong.
- `quet_noi_dung`: một lượt quét của tab Nội dung (lập kế hoạch, viết bài, tạo ảnh, đăng bài đã duyệt theo cài đặt từng Page)."""

import threading

from fastapi import HTTPException

from backend.database.luu_tru import doc_json, ghi_json
from backend.he_thong.services import lich_tang
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.tang.services import san_sang
from backend.tu_dong_hoa.services import anh_bia_dang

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
    if tham_so.get("anh_bia") not in (None, "", *anh_bia_dang.KIEU):
        raise HTTPException(422, "Kiểu ảnh bìa không hợp lệ (ai, nhan_vat, goc hoặc co_san).")
    if tham_so.get("yt_hien_thi") not in (None, "", *dang_trinh_duyet.YT_HIEN_THI_CHON):                  # 12/12/2026: chỉ YouTube chọn được
        raise HTTPException(422, "Chế độ hiển thị trên YouTube phải là cong_khai hoặc rieng_tu.")
    # Kiểu ảnh bìa khi đăng (11/12/2026, `anh_bia_dang.KIEU`); việc cũ chỉ có `anh_bia_goc: true` (trước khi có lựa chọn) đọc thành "goc"
    return {"dich_ids": dich, "limit": gioi_han, "nhan_ai": bool(tham_so.get("nhan_ai")), "quy_trinh": quy_trinh,
            "anh_bia": anh_bia_dang.chuan_hoa_kieu(tham_so), "yt_hien_thi": tham_so.get("yt_hien_thi") or "cong_khai"}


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


def dang_mot_thanh_pham(ma_muc: str, dich_ids: list, nhan_ai: bool = False, chay_thu: bool = False, anh_bia: str = anh_bia_dang.KIEU_MAC_DINH,
                        yt_hien_thi: str | None = None) -> list:
    """Xếp hàng đăng MỘT thành phẩm lên các nơi đã chọn và tự chuyển nó (cùng video gốc) sang Hoàn thành khi đăng ĐỦ mọi nơi (một nơi lỗi thì giữ
    nguyên để đăng lại). Nơi đã có link thì bỏ qua nên không đăng trùng; mọi nơi đã có bài từ trước thì hoàn thành luôn. Đặt ảnh bìa riêng của
    thành phẩm khi có, hoặc nguyên ảnh bìa gốc của video gốc khi `anh_bia` = "goc"; kiểu AI ("ai", "nhan_vat") mà thành phẩm chưa có ảnh thì 409 (chạy
    thử vẫn được): bước đăng không tạo ảnh, việc «Chuẩn bị ảnh bìa» tạo trước. `chay_thu`: làm mọi bước tới nút đăng cuối rồi dừng, KHÔNG đăng và KHÔNG đánh dấu Hoàn thành. Trả danh sách việc đã xếp (rỗng = không có gì mới để đăng)."""
    from backend.kho_video.services import kho
    from backend.tu_dong_hoa.services import dang_trinh_duyet
    if not chay_thu:
        san_sang.yeu_cau(ma_muc)                                 # cổng: chỉ thành phẩm của video đã xử lý ĐỦ các bước mới vào hàng chờ (chạy thử không đăng nên không chặn)
    muc = kho.get_item(ma_muc) or {}
    if not chay_thu and anh_bia_dang.cho_anh_bia(muc, anh_bia):
        raise HTTPException(409, "Thành phẩm đang chờ ảnh bìa: " + anh_bia_dang.ly_do_cho(muc, anh_bia))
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

    bia = {"anh_bia_goc": True} if anh_bia == "goc" else {"anh_bia": dang_trinh_duyet.co_anh_bia(ma_muc)}
    if yt_hien_thi:                                              # chế độ hiển thị trên YouTube; không truyền thì `xep_hang` giữ chế độ đã chọn lần trước của video
        bia["yt_hien_thi"] = yt_hien_thi
    if chay_thu:
        return dang_trinh_duyet.xep_hang(ma_muc, list(dich_ids), chay_thu=True, nhan_ai=nhan_ai, **bia)
    viec = dang_trinh_duyet.xep_hang(ma_muc, list(dich_ids), khi_xong=xong, nhan_ai=nhan_ai, **bia)
    dem["can"] = len(viec)                                       # mọi nơi đã đăng rồi thì can = 0: không có gì chờ, hoàn thành luôn
    hoan_thanh_neu_du()
    return viec


def _viec_dang_cua(muc: dict) -> dict | None:
    """Việc «Đăng thành phẩm» sẽ đăng `muc` (đúng quy trình và có nơi đăng hợp): việc đang bật trước, rồi việc ghi đúng tên quy trình; None nếu không việc nào nhận."""
    ten = (muc.get("product") or {}).get("workflow") or ""
    hop = [v for v in lich_tang.danh_sach(TANG) if v.get("loai") == "dang_thanh_pham"
           and ((v.get("tham_so") or {}).get("quy_trinh") or "") in ("", ten) and loc_noi_dang(muc, (v.get("tham_so") or {}).get("dich_ids") or [])]
    return min(hop, key=lambda v: (not v.get("bat"), not (v.get("tham_so") or {}).get("quy_trinh")), default=None)


def anh_bia_khi_dang(muc: dict) -> dict:
    """Ảnh bìa mà tầng Studio đặt cho thành phẩm `muc`, để trang Kết quả video cho xem (12/12/2026, người dùng: "hiển thị thumbnail studio vào /ket-qua?id= luôn").
    Cùng luật chọn ảnh với `dang_mot_thanh_pham`: {anh: {ma, vi} | None (ảnh ở `/api/library/{ma}/thumb`, `vi` = ảnh bìa riêng `?lang=vi`), kieu
    (`anh_bia_dang.KIEU`), viec: {id, ten, bat} | None, ly_do: vì sao không có ảnh | None, ket_qua: {nền tảng: mã kết quả của lần đăng}, doi_sau_dang}.
    Dấu đăng không ghi ảnh nào đã được dùng, nên với bài đã lên đây là ảnh theo cài đặt HIỆN TẠI; `doi_sau_dang` = ảnh đã đặt mà file mới hơn lúc đăng xong,
    tức bài trên nền tảng có thể còn mang ảnh cũ."""
    from backend.dung_video.services.quy_trinh_chuan import iso_sang_giay
    from backend.kho_video.services import kho
    viec = _viec_dang_cua(muc)
    kieu = anh_bia_dang.chuan_hoa_kieu((viec or {}).get("tham_so"))
    dang = (muc.get("publish") or {}).get("dang") or {}
    ket_qua = {nt: v["anh_bia"] for nt, v in dang.items() if (v or {}).get("anh_bia")}
    chu, tep, ly_do = muc, None, None
    if not anh_bia_dang.can_tao(muc):
        ly_do = "YouTube không cho đặt ảnh bìa riêng cho bản Shorts"
    elif kieu == "goc":
        chu = kho.get_item((muc.get("product") or {}).get("source_id") or "")
        tep = kho._thumb_path(chu) if chu else None
        if tep is None:
            ly_do = ("Video gốc không có ảnh bìa trong Kho" if chu else "Không còn video gốc trong Kho") + ", nền tảng tự chọn khung hình"
    else:
        tep = kho._thumb_vi_path(muc)
        if tep is None and kieu in anh_bia_dang.KIEU_AI and not muc.get("completed"):
            ly_do = anh_bia_dang.ly_do_cho(muc, kieu)
        elif tep is None:
            ly_do = "Thành phẩm không có ảnh bìa riêng, nền tảng tự chọn khung hình"
    xong = iso_sang_giay(muc.get("completed_at"))
    return {"anh": {"ma": chu["id"], "vi": kieu != "goc"} if tep else None, "kieu": kieu,
            "viec": {"id": viec["id"], "ten": viec.get("ten") or "", "bat": bool(viec.get("bat"))} if viec else None, "ly_do": ly_do, "ket_qua": ket_qua,
            "doi_sau_dang": bool(tep and xong and "da_dat" in ket_qua.values() and tep.stat().st_mtime > xong)}


def dang_tay(ma_muc_ds: list, dich_ids: list, nhan_ai: bool = False, chay_thu: bool = False, anh_bia_goc: bool = False, yt_hien_thi: str | None = None) -> dict:
    """Trang Reels: đăng CHÍNH các thành phẩm người dùng đã chọn lên các nơi đã chọn (cùng đường và cùng quy tắc Hoàn thành với việc lịch `dang_thanh_pham`,
    nhưng không giới hạn số video và không lọc). Một video lỗi không chặn video khác. `anh_bia_goc`: đặt nguyên ảnh bìa gốc; không thì ảnh riêng đang có (đăng
    tay không đợi ảnh AI). Trả {xep, bo_qua, loi: [{ma, loi}]}."""
    from backend.kho_video.services import kho
    kho.require_library()
    ra = {"xep": 0, "bo_qua": 0, "loi": []}
    for ma in dict.fromkeys(ma_muc_ds):
        try:
            viec = dang_mot_thanh_pham(ma, dich_ids, nhan_ai, chay_thu, "goc" if anh_bia_goc else "co_san", yt_hien_thi)
        except HTTPException as e:
            ra["loi"].append({"ma": ma, "loi": str(e.detail)[:200]})
            continue
        if viec:
            ra["xep"] += 1
        else:
            ra["bo_qua"] += 1                                    # đã đăng đủ các nơi hoặc đang có việc: không có gì mới
    return ra


# ---------------------------------------------------------------- hàng chờ đăng của từng việc (28/11/2026)
# Người dùng (ảnh hàng chờ của quy trình và danh sách việc đăng): "giống như quy trình thì studio cũng cần có hàng chờ cho từng lịch". Thứ tự xếp tay lưu RIÊNG
# theo mã việc ở `FILE_THU_TU` (không trong tham số: `_kiem_tra_dang` bỏ khoá lạ khi sửa việc), việc đăng đọc nó qua `_viec_id` mà `lich_tang` truyền lúc chạy.
FILE_THU_TU = THU_MUC_DU_LIEU / "thu_tu_dang.json"
THU_TU_TOI_DA = 300
HIEN_TOI_DA = 60                    # số thành phẩm trả về cho giao diện (phần sau giữ thứ tự mặc định)
_khoa_thu_tu = threading.Lock()
TEN_NT = {"youtube": "YouTube", "facebook": "Facebook", "tiktok": "TikTok"}


def _doc_thu_tu() -> dict:
    d = doc_json(FILE_THU_TU, "thứ tự đăng xếp tay") or {}
    return d if isinstance(d, dict) else {}


def thu_tu_cua(viec_id: str | None) -> list:
    if not viec_id:
        return []
    with _khoa_thu_tu:
        ds = _doc_thu_tu().get(viec_id)
    return [str(x) for x in ds] if isinstance(ds, list) else []


def ung_vien_dang(tham_so: dict) -> list:
    """Thành phẩm mà việc đăng `tham_so` có thể đăng (đúng quy trình, còn file, chưa Hoàn thành, không lỗi chưa chắc, không đang xếp hàng), cũ nhất trước."""
    from backend.kho_video.services import kho
    quy_trinh = tham_so.get("quy_trinh") or ""
    return sorted((m for m in kho.list_items() if m.get("product") and (not quy_trinh or (m["product"].get("workflow") or "") == quy_trinh)
                   and not kho.public_item(m)["missing"] and _can_dang(m)),
                  key=lambda m: m.get("added_at") or "")


def xep_theo_thu_tu(ds: list, thu_tu: list) -> list:
    """Thành phẩm đã xếp tay đứng trước đúng thứ tự đã xếp; còn lại giữ thứ tự mặc định (cũ nhất trước). Hàm thuần."""
    vi_tri = {m: k for k, m in enumerate(thu_tu or [])}
    return sorted((m for m in ds if m["id"] in vi_tri), key=lambda m: vi_tri[m["id"]]) + [m for m in ds if m["id"] not in vi_tri]


def hang_cho(viec_id: str) -> dict:
    """Hàng chờ đăng của MỘT việc `dang_thanh_pham`: {viec_id, limit, tong, thu_tu_rieng, ds: [{id, title, phu, duration, anh, anh_vi, dich, trang_thai, ly_do, lan_toi}]}
    theo đúng thứ tự việc sẽ đăng. trang_thai: san_sang | chua_du (cổng Studio, kèm lý do) | cho_anh_bia (kiểu ảnh bìa AI mà chưa có ảnh, `anh_bia_dang`) |
    cho_video_dai (bản phụ chờ video dài lên YouTube) | khong_noi (việc này không có nơi đăng hợp với thành phẩm). Kèm `anh_bia` (kiểu ảnh bìa của việc). `lan_toi` = sẽ được xếp đăng ở lần chạy tới (thành phẩm sẵn sàng, trong giới hạn `limit`)."""
    from backend.kho_video.services import kho
    from backend.tu_dong_hoa.services import dang_trinh_duyet
    viec = lich_tang.lay(TANG, viec_id)
    if viec.get("loai") != "dang_thanh_pham":
        raise HTTPException(400, "Chỉ việc đăng thành phẩm mới có hàng chờ đăng.")
    ts = viec.get("tham_so") or {}
    kieu_bia = anh_bia_dang.chuan_hoa_kieu(ts)
    thu_tu = thu_tu_cua(viec_id)
    ds = xep_theo_thu_tu(ung_vien_dang(ts), thu_tu)
    dich = {d.get("id"): d for d in dang_trinh_duyet.danh_sach_dich()}
    ra, so_lan_toi = [], 0
    for m in ds[:HIEN_TOI_DA]:
        pub = kho.public_item(m)
        noi = loc_noi_dang(m, ts.get("dich_ids") or [])
        ok, ly_do = san_sang.kiem_tra(m["id"])
        phu = kho.kieu_phu(m)
        if not noi:
            trang, ly_do = "khong_noi", ["Việc này không có nơi đăng hợp với thành phẩm này (ví dụ bản Facebook mà việc chỉ đăng YouTube)"]
        elif not ok:
            trang = "chua_du"
        elif anh_bia_dang.cho_anh_bia(m, kieu_bia):
            trang, ly_do = "cho_anh_bia", [anh_bia_dang.ly_do_cho(m, kieu_bia)]
        elif phu and not dang_trinh_duyet.video_dai_cua_shorts(m)["da_dang"]:
            trang, ly_do = "cho_video_dai", ["Chờ video dài lên YouTube trước"]
        else:
            trang, ly_do = "san_sang", []
        lan_toi = trang == "san_sang" and so_lan_toi < int(ts.get("limit") or GIOI_HAN_MAC_DINH)
        so_lan_toi += 1 if lan_toi else 0
        ra.append({"id": m["id"], "title": m.get("title") or "", "phu": phu, "duration": m.get("duration"), "anh": bool(pub.get("has_thumb")),
                   "anh_vi": bool(pub.get("has_thumb_vi")),
                   "dich": [f"{TEN_NT.get(dich[d]['nen_tang'], dich[d]['nen_tang'])} · {dich[d].get('ten') or ''}" for d in noi if d in dich],
                   "trang_thai": trang, "ly_do": (ly_do or [])[:2], "lan_toi": lan_toi})
    return {"viec_id": viec_id, "limit": int(ts.get("limit") or GIOI_HAN_MAC_DINH), "tong": len(ds), "ds": ra, "anh_bia": kieu_bia,
            "yt_hien_thi": ts.get("yt_hien_thi") or "cong_khai",
            "thu_tu_rieng": any(m["id"] in set(thu_tu) for m in ds)}


def dat_thu_tu(viec_id: str, ids: list) -> dict:
    """Lưu thứ tự đăng xếp tay của một việc đăng (chỉ giữ mã thành phẩm ĐANG chờ của chính việc đó; rỗng = về mặc định). Trả hàng chờ mới."""
    viec = lich_tang.lay(TANG, viec_id)
    if viec.get("loai") != "dang_thanh_pham":
        raise HTTPException(400, "Chỉ việc đăng thành phẩm mới xếp được thứ tự.")
    cho = {m["id"] for m in ung_vien_dang(viec.get("tham_so") or {})}
    thu_tu = [str(m) for m in dict.fromkeys(ids or []) if str(m) in cho][:THU_TU_TOI_DA]
    with _khoa_thu_tu:
        d = _doc_thu_tu()
        if thu_tu:
            d[viec_id] = thu_tu
        else:
            d.pop(viec_id, None)
        ghi_json(FILE_THU_TU, d, "thứ tự đăng xếp tay")
    return hang_cho(viec_id)


def bo_thu_tu(viec_id: str) -> None:
    """Xoá thứ tự xếp tay của một việc (việc đã bị xoá)."""
    with _khoa_thu_tu:
        d = _doc_thu_tu()
        if d.pop(viec_id, None) is not None:
            ghi_json(FILE_THU_TU, d, "thứ tự đăng xếp tay")


def _dang_thanh_pham(tham_so: dict) -> dict:
    from backend.kho_video.services import kho
    kho.require_library()
    ra = {"xep": 0, "bo_qua": 0, "chua_du": 0, "cho_anh_bia": 0, "loi": []}
    kieu_bia = anh_bia_dang.chuan_hoa_kieu(tham_so)
    ung_vien = xep_theo_thu_tu(ung_vien_dang(tham_so), thu_tu_cua(tham_so.get("_viec_id")))   # thứ tự xếp tay của việc này trước (28/11/2026)
    for muc in ung_vien:
        if ra["xep"] >= tham_so["limit"]:
            break
        if not san_sang.kiem_tra(muc["id"])[0]:
            ra["chua_du"] += 1                                   # chưa xử lý đủ các bước: không vào hàng chờ, không tính là lỗi
            continue
        if anh_bia_dang.cho_anh_bia(muc, kieu_bia):
            ra["cho_anh_bia"] += 1                               # kiểu ảnh AI mà chưa có ảnh: đợi việc «Chuẩn bị ảnh bìa», đăng thành phẩm khác trước
            continue
        try:
            viec = dang_mot_thanh_pham(muc["id"], tham_so["dich_ids"], tham_so["nhan_ai"], anh_bia=kieu_bia, yt_hien_thi=tham_so.get("yt_hien_thi"))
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
                      kiem_tra=_kiem_tra_dang, tham_so_mau={"dich_ids": ["<mã nơi đăng>"], "limit": GIOI_HAN_MAC_DINH, "nhan_ai": False, "quy_trinh": "",
                                   "anh_bia": anh_bia_dang.KIEU_MAC_DINH, "yt_hien_thi": "cong_khai"})
    lich_tang.dang_ky(TANG, "quet_noi_dung", _quet_noi_dung, "Một lượt quét tab Nội dung (lập kế hoạch, viết bài, tạo ảnh, đăng bài đã duyệt)")
