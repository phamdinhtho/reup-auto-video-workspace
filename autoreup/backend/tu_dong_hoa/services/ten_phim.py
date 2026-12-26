"""Tên phim đặt NGAY Ở KHO (13/12/2026, người dùng: "làm tiêu đề phim ở /kho luôn vì đa số tiêu đề gốc đã có sẵn tên rồi ... sau khi video lưu tải vào kho thành công và đồng bộ
với danh sách phát").

Chỉ cho video thuộc quy trình bật công tắc «Đặt tên phim riêng» (`WorkflowOptions.ten_phim`). Một PHIM = mọi phần của cùng một video nguồn: khoá `bili:<BV>` (video Bilibili nhiều
phần, kể cả mảnh đã chia), `chia:<mã video gốc>` (video dài đã chia), `so:<kênh>|<tên>` (tên gốc có số phần), `don:<mã>` (video lẻ). Mỗi phim hỏi AI MỘT lần, tên lưu ở đúng chỗ quy
trình và bộ đăng đọc, nên không có bản thứ hai để lệch nhau:
- phim nhiều phần: series của `chuoi_phan` (= tên danh sách phát YouTube), các phần vào series ngay;
- video lẻ: trường `ten_phim` của mục Kho (`kho.dat_ten_phim`; không tạo series để YouTube khỏi có danh sách phát một video); chia ra sau thì các mảnh lấy tên này.

Hai đường chạy, chung MỘT luồng nền nên không bao giờ hỏi AI song song: (1) tự động sau mỗi lần Kho có video mới (`kho.bao_muc_moi`); phim đã có tên thì phần mới chỉ vào series, không
hỏi AI; (2) nút ở trang Kho (`bat_dau`) làm mọi phim chưa có tên. Tên và mô tả gốc không cho biết phim nói về gì thì để trống: bước xử lý đặt sau, có lời thoại.

Phim ĐÃ ĐĂNG không bị đổi tên (người dùng: "nếu video nào đăng rồi thì nói tôi để tôi sửa danh sách phát ở youtube"): máy chỉ ghi tên ĐỀ XUẤT (`chuoi_phan.ghi_de_xuat`); người dùng tự
sửa danh sách phát trên YouTube rồi xác nhận (`xac_nhan_youtube`), lúc đó tên trong AutoReup mới đổi theo."""

import logging
import threading
import time

from fastapi import HTTPException

from backend.ai.services import chat_web, chatgpt_web, claude_code, dich
from backend.kho_video.services import chuoi_phan
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import quy_trinh

nhat_ky = logging.getLogger("autoreup.ten_phim")

CUNG_PHIM = 0.9              # tên gốc giống từ mức này trong cùng kênh = cùng một phim đăng lại ("1-7季" rồi "1-8季"): dùng chung một tên, vào chung một danh sách phát
LOI_LIEN_TIEP = 3            # AI lỗi liền chừng này phim thì dừng lượt (hết hạn mức, mất mạng): các phim còn lại bấm lại sau

_khoa = threading.Lock()
_hang: list = []             # việc chờ: ("muc", mã video vừa lưu) | ("dat" | "dat_lai" | "de_xuat", khoá phim)
_luong: threading.Thread | None = None
_dang: str | None = None     # tên gốc của phim đang hỏi AI
_luot: dict | None = None    # lượt bấm nút gần nhất (chỉ trong bộ nhớ: khởi động lại thì mất, tên đã đặt vẫn còn)


# ---------------------------------------------------------------- gom Kho thành phim
def _vi_tri(item: dict) -> tuple:
    """(khoá phim, số phần trong bảng series hoặc None, nhãn phần) của một video gốc; cùng cách đánh số với bước viết tên của quy trình."""
    bili = quy_trinh._phan_bilibili(item)
    if bili:
        return (chuoi_phan.TIEN_TO_BILI + bili[0], *quy_trinh._nhan_bilibili(item, bili[1]))
    manh = quy_trinh._manh_cua(item)
    if manh:
        return f"chia:{manh['source_id']}", int(manh["so_phan"]), f"Phần {int(manh['so_phan'])}/{int(manh['tong'])}"
    if item.get("split_into"):
        return f"chia:{item['id']}", None, ""
    ten, so = chuoi_phan.tach_phan(item.get("title"))
    if so is not None:
        return f"so:{chuoi_phan.khoa_kenh(item)}|{chuoi_phan._chuan(ten)}", so, f"Phần {so}"
    return f"don:{item['id']}", None, ""


def _ten_goc(item: dict) -> str:
    """Tên gốc của cả phim: bỏ nhãn "(k/n)", đuôi " pNN <tên phần>" và số phần; giữ 【...】 và 《...》."""
    ten = chuoi_phan.bnp.bo_duoi_tieu_de(quy_trinh._bo_nhan_phan_cu(item.get("title") or ""))
    return ten if quy_trinh._phan_bilibili(item) else chuoi_phan.tach_phan(ten)[0]


def _cac_phim() -> list:
    """Mọi phim của các quy trình đang bật công tắc, theo thứ tự trong Kho. Mỗi phim: khoa, ten_goc, muc [(số phần, nhãn, mục)] (mọi mục, kể cả video đã chia), con (các mục
    sẽ thành thành phẩm), wf, ten (tên đang có hoặc None), chuoi (các series), yt (series có danh sách phát trên YouTube, xem `chuoi_phan.ds_phat_da_co`), da_dang, dang_xu_ly, con_viec."""
    with quy_trinh._lock:
        wfs = quy_trinh._load()
    bat = {w["id"]: w for w in wfs if (w.get("options") or {}).get("ten_phim")}
    if not bat:
        return []
    nhom, tp, wf_cua = {}, {}, {}
    for i in lib.list_items():
        sp = i.get("product") if isinstance(i.get("product"), dict) else None
        if sp:
            tp.setdefault(sp.get("source_id"), []).append(i)
        elif not i.get("product") and not i.get("excluded") and i.get("platform") not in (lib.PRODUCT_PLATFORM, "ClipNest"):
            khoa, so, nhan = _vi_tri(i)
            nhom.setdefault(khoa, []).append((so, nhan, i))
            wf = (quy_trinh._quy_trinh_cua_muc(i, wfs) or {}).get("id")
            if wf in bat:
                wf_cua.setdefault(khoa, wf)
    yt = {s["chuoi_id"]: s for s in chuoi_phan.ds_phat_da_co()}
    ra = []
    for khoa, muc in nhom.items():
        if khoa not in wf_cua:
            continue
        muc.sort(key=lambda x: x[0] or 0)
        cac = [i for _, _, i in muc]
        ids = [i["id"] for i in cac]
        chuoi = chuoi_phan.chuoi_cua_cac_muc(ids) or [c for c in (chuoi_phan.tim_theo_khoa(khoa),) if c]
        con = [x for x in muc if not x[2].get("split_into")]
        san_pham = [p for m in ids for p in tp.get(m) or []]
        ra.append({
            "khoa": khoa, "ten_goc": _ten_goc(cac[0]), "muc": muc, "con": con, "wf": bat[wf_cua[khoa]], "kenh": chuoi_phan.khoa_kenh(cac[0]), "san_pham": san_pham, "chuoi": chuoi,
            "ten": chuoi[0]["ten_moi"] if chuoi else next((i["ten_phim"] for i in cac if i.get("ten_phim")), None),
            "yt": [yt[c["id"]] for c in chuoi if c["id"] in yt],
            "da_dang": any(c["id"] in yt for c in chuoi) or any(i.get("completed") for i in cac) or any(p.get("publish") or p.get("completed") for p in san_pham),
            "dang_xu_ly": any((i.get("flow") or {}).get("status") == "running" for i in cac),
            "con_viec": any(not i.get("archived") and not i.get("completed") for _, _, i in con),
        })
    return ra


def _can_de_xuat(phim: dict) -> bool:
    """Phim đã có danh sách phát trên YouTube mang tên kiểu cũ (một câu dài) và chưa có tên đề xuất."""
    return any(s["de_xuat"] is None and dich.NGAN_TEN_PHIM not in s["ten"] for s in phim["yt"])


def _can_dat(phim: dict) -> bool:
    return not phim["ten"] and not phim["da_dang"] and phim["con_viec"]


# ---------------------------------------------------------------- đặt và ghi tên
def _cung_phim(phim: dict, khac: dict) -> bool:
    a, b = (quy_trinh._bo_nhan_ngoac(x["ten_goc"]) for x in (phim, khac))
    return khac["khoa"] != phim["khoa"] and khac["kenh"] == phim["kenh"] and chuoi_phan.do_giong(a, b) >= CUNG_PHIM


def _hoi_ten(phim: dict, tat_ca: list) -> str:
    """Tên mới của phim từ AI; "" = tên gốc không cho biết phim nói về gì. Lỗi AI thì ném."""
    global _dang
    muc = phim["muc"][0][2]
    tuy_chon = phim["wf"].get("options") or {}
    mo_ta = muc.get("description") or ""
    if phim["yt"]:                         # tên đang dùng được viết khi đã có lời thoại: nói rõ nội dung hơn tên gốc
        mo_ta = f"{mo_ta}\nVietnamese title now used for this same story (written with the transcript): {phim['ten']}".strip()
    da_dung = {t.split(dich.NGAN_TEN_PHIM)[0] for p in tat_ca if p["khoa"] != phim["khoa"] or not p["yt"] for t in (p["ten"], *(s["de_xuat"] for s in p["yt"])) if t and dich.NGAN_TEN_PHIM in t}
    _dang = phim["ten_goc"]
    try:
        return dich.dat_ten_phim(phim["ten_goc"], mo_ta, muc.get("genre") or tuy_chon.get("genre"), tuy_chon.get("style_note"), sorted(da_dung))
    finally:
        _dang = None


def _ghi_ten(phim: dict, ten: str, doi: bool = False) -> None:
    """Ghi tên cho mọi phần. Phần đã có trong series thì giữ nguyên dòng của nó, trừ khi `doi` (đổi tên phim CHƯA đăng): đổi tên series, tên các thành phẩm chưa gửi đăng, và bỏ
    tên / mô tả đã nhớ để lần xử lý sau viết theo tên mới. Ảnh bìa đã làm không đổi theo."""
    ids = [i["id"] for _, _, i in phim["muc"]]
    da_co = chuoi_phan.ten_cua_cac_muc(ids)
    for so, nhan, i in phim["con"]:
        if so is None:
            lib.dat_ten_phim(i["id"], ten)
        elif doi or i["id"] not in da_co:
            theo_ten = phim["khoa"].startswith("so:")
            chuoi_phan.ghi_phan(i, i.get("title") or "" if theo_ten else phim["khoa"], so, ten, chuoi_phan.ghep_ten(ten, so, nhan),
                                anh_em=None if theo_ten else [] if phim["khoa"].startswith(chuoi_phan.TIEN_TO_BILI) else ids)
        if doi and i.get("meta_vi"):
            lib.clear_meta_vi(i["id"])
    if not doi:
        return
    for c in chuoi_phan.chuoi_cua_cac_muc(ids):
        if c["ten_moi"] != ten:
            chuoi_phan.doi_ten(c["id"], ten)
    vi_tri = {i["id"]: (so, nhan) for so, nhan, i in phim["muc"]}
    for p in phim["san_pham"]:
        if p.get("publish") or p.get("completed") or p.get("archived") or lib.kieu_phu(p):
            continue                       # bản Shorts / bản Facebook có tiêu đề riêng
        so, nhan = vi_tri[p["product"]["source_id"]]
        try:
            lib.doi_tieu_de(p["id"], ten if so is None else chuoi_phan.ghep_ten(ten, so, nhan))
        except HTTPException:              # vừa được gửi đăng: giữ tên đã gửi
            pass


def _lam(viec: tuple) -> dict:
    """Làm một việc của hàng chờ. Trả {kq: "co_ten" | "da_dat" | "de_xuat" | "khong_ro" | "bo_qua", ten_goc}; lỗi AI thì ném."""
    loai, ma = viec
    tat_ca = _cac_phim()
    phim = next((p for p in tat_ca if (any(i["id"] == ma for _, _, i in p["muc"]) if loai == "muc" else p["khoa"] == ma)), None)
    if phim is None:
        return {"kq": "bo_qua", "ten_goc": ""}
    ra = {"kq": "co_ten", "ten_goc": phim["ten_goc"]}
    if loai == "de_xuat":
        if not _can_de_xuat(phim):
            return ra
        ten = next((s["de_xuat"] for p in tat_ca if _cung_phim(phim, p) for s in p["yt"] if s["de_xuat"]), None) or _hoi_ten(phim, tat_ca)
        for s in phim["yt"] if ten else ():
            chuoi_phan.ghi_de_xuat(s["chuoi_id"], ten)
        return {**ra, "kq": "de_xuat" if ten else "khong_ro"}
    if loai == "dat_lai":
        if phim["da_dang"] or phim["dang_xu_ly"]:
            return {**ra, "kq": "bo_qua"}
        ten = _hoi_ten(phim, tat_ca)
        if ten:
            _ghi_ten(phim, ten, doi=True)
        return {**ra, "kq": "da_dat" if ten else "khong_ro"}
    if phim["ten"]:                        # phần mới của phim đã có tên (kể cả phim đã đăng): vào cùng series, không hỏi AI
        _ghi_ten(phim, phim["ten"])
        return ra
    if phim["dang_xu_ly"] or (loai == "dat" and not _can_dat(phim)):      # đang xử lý: bước viết tên của quy trình đang tự đặt, có lời thoại
        return {**ra, "kq": "bo_qua"}
    ten = next((p["ten"] for p in tat_ca if p["ten"] and _cung_phim(phim, p)), None) or _hoi_ten(phim, tat_ca)
    if not ten:
        return {**ra, "kq": "khong_ro"}
    _ghi_ten(phim, ten)
    return {**ra, "kq": "da_dat"}


# ---------------------------------------------------------------- luồng nền
def _chay() -> None:
    global _luong
    loi_lien = 0
    while True:
        with _khoa:
            if not _hang:
                if _luot and _luot["dang_chay"]:
                    _luot.update(dang_chay=False, xong_luc=time.time())
                _luong = None
                return
            viec = _hang.pop(0)
        kq = {"kq": "loi", "ten_goc": ""}
        try:
            kq = _lam(viec)
            loi_lien = 0 if kq["kq"] in ("da_dat", "de_xuat", "khong_ro") else loi_lien
        except Exception as e:             # noqa: BLE001 - một phim lỗi không dừng các phim sau
            loi_lien += 1
            kq["loi"] = str(getattr(e, "detail", None) or e)[:200] or type(e).__name__
            nhat_ky.warning("Đặt tên phim (%s %s) lỗi: %s", *viec, kq["loi"])
        with _khoa:
            if _luot and viec[0] != "muc":
                _luot["xong"] += 1
                _luot[kq["kq"]] = _luot.get(kq["kq"], 0) + 1
                if kq.get("loi"):
                    _luot["loi_cuoi"] = kq["loi"]
            if loi_lien >= LOI_LIEN_TIEP:
                bo = [v for v in _hang if v[0] != "muc"]
                _hang.clear()
                loi_lien = 0
                if _luot and bo:
                    _luot["dung"] = f"AI lỗi {LOI_LIEN_TIEP} lần liền nên dừng, còn {len(bo)} phim chưa làm."


def _them(viec: list) -> None:
    """Xếp việc và bật luồng nền nếu chưa chạy. Gọi khi ĐANG giữ `_khoa`."""
    global _luong
    _hang.extend(v for v in viec if v not in _hang)
    if _hang and _luong is None:
        _luong = threading.Thread(target=_chay, name="ten-phim", daemon=True)
        _luong.start()


def _co_muc_moi(item_id: str) -> None:
    with _khoa:
        _them([("muc", item_id)])


def khoi_dong() -> None:
    """Gọi lúc server khởi động: nhận tin Kho có video mới."""
    lib.dang_ky_muc_moi(_co_muc_moi)


def dang_lam() -> int:
    """Số việc đang chờ hoặc đang làm (`he_thong/nap_lai.py`: không khởi động lại server giữa chừng)."""
    with _khoa:
        return len(_hang) + (1 if _luong is not None else 0)


# ---------------------------------------------------------------- cho API
def _ai_san_sang() -> bool:
    return bool(claude_code.san_sang() or chatgpt_web.van_ban_san_sang() or chat_web.enabled())


def trang_thai() -> dict:
    """Cho hộp «Tên phim» ở trang Kho: các quy trình đang bật, phim chưa có tên / đã có tên (chưa đăng) / đã đăng mà danh sách phát YouTube cần sửa tay, và lượt đang chạy."""
    with quy_trinh._lock:
        bat = [{"id": w["id"], "ten": w.get("name") or ""} for w in quy_trinh._load() if (w.get("options") or {}).get("ten_phim")]
    phim = _cac_phim()

    def gon(p: dict) -> dict:
        return {"khoa": p["khoa"], "id": p["con"][0][2]["id"] if p["con"] else p["muc"][0][2]["id"], "ten_goc": p["ten_goc"], "ten": p["ten"], "so_phan": len(p["con"]),
                "quy_trinh": p["wf"].get("name") or "", "dang_xu_ly": p["dang_xu_ly"]}

    noi = {}
    if any(p["yt"] for p in phim):
        from backend.tu_dong_hoa.services import dang_trinh_duyet
        noi = {d.get("id"): d.get("ten") or "" for d in dang_trinh_duyet.danh_sach_dich()}
    can_sua = [{"chuoi_id": s["chuoi_id"], "id": gon(p)["id"], "ten_goc": p["ten_goc"], "ten_youtube": s["noi"][0]["ten"], "noi": [noi.get(n["dich_id"]) or "" for n in s["noi"]],
                "de_xuat": s["de_xuat"]}
               for p in phim for s in p["yt"] if s["de_xuat"] or (s["de_xuat"] is None and dich.NGAN_TEN_PHIM not in s["ten"])]
    with _khoa:
        luot, dang = dict(_luot) if _luot else None, _dang
    return {"quy_trinh": bat, "ai": _ai_san_sang(), "chua_co": [gon(p) for p in phim if _can_dat(p)], "da_co": [gon(p) for p in phim if p["ten"] and not p["da_dang"] and p["con_viec"]],
            "sua_youtube": can_sua, "luot": luot, "dang": dang}


def bat_dau(khoa: list | None = None) -> dict:
    """Nút ở trang Kho. `khoa` None: đặt tên mọi phim chưa có tên và chưa đăng, kèm tên đề xuất cho phim đã có danh sách phát trên YouTube. Có `khoa`: nhờ AI đặt LẠI các phim đó."""
    global _luot
    if not _ai_san_sang():
        raise HTTPException(409, "Chưa AI nào sẵn sàng (Claude, ChatGPT hoặc DeepSeek ở trang AI dịch) để đặt tên phim.")
    phim = _cac_phim()
    if khoa:
        viec = [("dat_lai", p["khoa"]) for p in phim if p["khoa"] in set(khoa) and not p["da_dang"] and not p["dang_xu_ly"]]
    else:
        viec = [("dat", p["khoa"]) for p in phim if _can_dat(p)] + [("de_xuat", p["khoa"]) for p in phim if _can_de_xuat(p)]
    if not viec:
        raise HTTPException(409, "Phim này đang xử lý hoặc đã đăng nên không đặt lại tên được." if khoa else "Không còn phim nào cần đặt tên.")
    with _khoa:
        if _luot and _luot["dang_chay"]:
            raise HTTPException(409, "Đang đặt tên phim rồi, đợi xong lượt này.")
        _luot = {"dang_chay": True, "tong": len(viec), "xong": 0, "bat_dau": time.time(), "xong_luc": None}
        _them(viec)
        return dict(_luot)


def dung() -> None:
    """Dừng lượt đang chạy sau phim đang hỏi AI; tên đã đặt giữ nguyên."""
    with _khoa:
        if _luot and _luot["dang_chay"]:
            _hang[:] = [v for v in _hang if v[0] == "muc"]
            _luot["dung"] = "Đã dừng theo yêu cầu."


def sua_ten(khoa: str, ten: str) -> str:
    """Người dùng tự sửa tên một phim chưa đăng. Trả tên đã lưu."""
    ten = " ".join(str(ten or "").split()).strip(" |")[:lib.TIEU_DE_TOI_DA]
    if not ten:
        raise HTTPException(400, "Tên phim không được để trống.")
    phim = next((p for p in _cac_phim() if p["khoa"] == khoa), None)
    if phim is None:
        raise HTTPException(404, "Không tìm thấy phim này trong Kho.")
    if phim["da_dang"]:
        raise HTTPException(409, "Phim đã đăng: sửa tên danh sách phát trên YouTube rồi xác nhận ở đây.")
    if phim["dang_xu_ly"]:
        raise HTTPException(409, "Phim đang được xử lý, đợi xong rồi sửa tên.")
    _ghi_ten(phim, ten, doi=True)
    return ten


def xac_nhan_youtube(chuoi_id: str, ten: str | None) -> None:
    """`ten`: người dùng đã đổi tên danh sách phát trên YouTube thành tên này, AutoReup ghi theo. None: giữ tên cũ, không đề xuất nữa."""
    if ten is None:
        chuoi_phan.ghi_de_xuat(chuoi_id, "")
        return
    try:
        co = chuoi_phan.da_doi_ds_phat(chuoi_id, ten)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not co:
        raise HTTPException(404, "Không tìm thấy danh sách phát này.")
