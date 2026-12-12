"""Hàng đợi xử lý video: máy đang xử lý gì, lượt nào đang đợi và mỗi lượt sẽ lấy video nào (chỉ đọc).

12/12/2026, người dùng: "ý là ví dụ tới lịch thì thêm video đó vào hàng đợi xử lý khi mà xử lý video đang xử lý video khác", rồi "ok, làm khối hàng đợi xử lý
đi". Lượt chờ vốn đã được giữ và tự chạy, nhưng nằm ở BA chỗ nên không màn hình nào cho thấy đủ. Thứ tự sẽ chạy, đúng như máy làm thật:
1. Hàng đợi quy trình (`quy_trinh`, file `hang_cho_quy_trinh.json`): lần chạy nào kết thúc là lần đầu hàng này chạy ngay. Gồm cả việc lịch đã bắt đầu mà máy đang
   bận một quy trình bấm tay (việc lịch khi đó ở trạng thái "đang chạy" nhưng thật ra là đang chờ).
2. Việc lịch của tầng Xử lý do người dùng bấm Chạy khi tầng đang bận (`lich_tang._cho`).
3. Việc lịch đã TỚI GIỜ mà tầng đang bận (`lan_toi` đã qua): trước đây chờ ngầm, giao diện vẫn ghi "Kế tiếp 22:20".

Video của từng lượt là dự kiến theo Kho lúc xem (`quy_trinh.xem_truoc_hang`, cùng cách chọn với lần chạy thật), có thể đổi khi tới lượt: video mới về, video lỗi..."""

from datetime import datetime
import time

from backend.he_thong.services import lich_tang

TANG = "xu_ly"
CHAY_QUY_TRINH = "chay_quy_trinh"


def _ma_quy_trinh(viec: dict | None) -> str | None:
    return (viec["tham_so"] or {}).get("workflow_id") if viec and viec["loai"] == CHAY_QUY_TRINH else None


def _viec(v: dict | None) -> dict:
    return {"viec_id": v["id"] if v else None, "viec_ten": v["ten"] if v else None}


def _nguon(trigger: str | None, viec: dict | None) -> str:
    """"lich" = tới giờ thì tự chạy, "tay" = người dùng bấm. Việc lịch bấm Chạy tay vẫn chạy quy trình với `trigger` "auto", nên phải xem kiểu của lần chạy việc."""
    if trigger != "auto" or (viec and (viec["lan_cuoi"] or {}).get("kieu") == "tay"):
        return "tay"
    return "lich"


def _gio(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M")


# ---------------------------------------------------------------- video đang xử lý
def _dong_chay(item: dict | None, muc: dict, san_pham: list, nho: dict) -> dict:
    """Một video của lần đang chạy: tên, ảnh bìa, trạng thái, và với video đang làm thì đang ở bước nào, xong mấy bước (cùng số đếm với trang Kết quả video)."""
    from backend.kho_video.services import kho
    from backend.tang.services import san_sang
    ra = {"id": muc.get("id"), "title": muc.get("title") or (item or {}).get("title") or "", "platform": muc.get("platform") or (item or {}).get("platform") or "",
          "duration": (item or {}).get("duration"), "anh": bool((item or {}).get("thumb_rel")), "anh_vi": bool(item and kho._thumb_vi_path(item)),
          "trang_thai": muc.get("status"), "dang": muc.get("stage"), "phan_tram": muc.get("percent"), "loi": muc.get("error"), "lam_not": bool(muc.get("finishing")),
          "buoc": None, "xong": None, "tong": None}
    if item and muc.get("status") in ("preparing", "running") and not muc.get("finishing"):
        try:
            dg = san_sang.danh_gia_nguon(item, nho=nho, chi_tiet=False, san_pham=san_pham)
            flow = item.get("flow") or {}
            ra.update(xong=dg["nhom_xong"], tong=dg["nhom_tong"], buoc=san_sang.buoc_ket(dg["nhom"], flow.get("status"), flow.get("error")))
        except Exception:
            pass                                                 # tiến độ từng bước chỉ để xem: lỗi thì vẫn hiện video và câu `dang`
    return ra


def _dang_chay(dang: dict | None, viec_chay: dict | None, viec_cua_lan_chay: dict | None) -> list:
    from backend.kho_video.services import kho
    muc_kho = kho.list_items()
    dang_lam = [i for i in muc_kho if (i.get("flow") or {}).get("status") == "running" and not i.get("product")]
    theo_ma = {i["id"]: i for i in muc_kho} if dang or dang_lam else {}
    san_pham: dict = {}
    for p in muc_kho if theo_ma else []:
        san_pham.setdefault((p.get("product") or {}).get("source_id"), []).append(p)
    nho: dict = {}

    def dong(muc):
        return _dong_chay(theo_ma.get(muc.get("id")), muc, san_pham.get(muc.get("id")) or [], nho)
    ra = []
    if dang:
        ra.append({"loai": "quy_trinh", "nguon": _nguon(dang["trigger"], viec_cua_lan_chay), "ten": dang["name"], "workflow_id": dang["workflow_id"],
                   **_viec(viec_cua_lan_chay), "bat_dau": dang["started_at"], "dang_huy": dang["cancel"], "ghi_chu": dang["note"],
                   "video": [dong(m) for m in dang["items"] or []]})
    elif viec_chay and viec_chay["loai"] != CHAY_QUY_TRINH:
        ra.append({"loai": "viec", "nguon": _nguon("auto", viec_chay), "ten": viec_chay["ten"], "workflow_id": None, **_viec(viec_chay),
                   "bat_dau": viec_chay["lan_cuoi"]["bat_dau"], "dang_huy": False, "ghi_chu": None, "video": []})
    # Video làm ở Chạy thủ công (tuỳ chọn riêng) chạy NGOÀI hàng đợi: không giữ lượt của ai, nhưng máy đang bận vì nó nên vẫn phải thấy
    trong_lan = {m.get("id") for m in (dang or {}).get("items") or []}
    ngoai = [i for i in dang_lam if i["id"] not in trong_lan]
    if ngoai:
        ra.append({"loai": "thu_cong", "nguon": "tay", "ten": "Chạy thủ công", "workflow_id": None, **_viec(None), "bat_dau": None, "dang_huy": False,
                   "ghi_chu": None, "video": [dong({"id": i["id"], "status": "running"}) for i in ngoai]})
    return ra


# ---------------------------------------------------------------- lượt đang chờ
def _khung_cua(v: dict) -> str | None:
    return f"{v['khung_tu']}–{v['khung_den']}" if v.get("khung_bat") else None


def _luot_viec(v: dict, nguon: str, cho_tu: float | None) -> dict:
    """Lượt chờ của một việc lịch (mục 2 và 3 của docstring đầu file)."""
    ma = _ma_quy_trinh(v)
    return {"id": f"{nguon}:{v['id']}", "loai": "quy_trinh" if ma else "viec", "nguon": nguon, "ten": v["ten"], "workflow_id": ma, **_viec(v), "cho_tu": cho_tu,
            "khung": _khung_cua(v) if nguon == "lich" else None, "bo_qua": None, "ghi_chu": None, "video": [], "trigger": "auto", "only_ids": None}


def _cac_luot(tang: dict, cho: list, viec_trong_hang: dict | None, bay_gio: float) -> list:
    from backend.tu_dong_hoa.services import quy_trinh
    ten = {w["id"]: w["name"] for w in quy_trinh.danh_sach_nhe()}
    ra = []
    for m in cho:
        v = viec_trong_hang if viec_trong_hang and m["trigger"] == "auto" and m["workflow_id"] == _ma_quy_trinh(viec_trong_hang) else None
        ra.append({"id": m["id"], "loai": "quy_trinh", "nguon": _nguon(m["trigger"], v), "ten": m["name"], "workflow_id": m["workflow_id"], **_viec(v),
                   "cho_tu": m["queued_at"], "khung": None, "bo_qua": None, "ghi_chu": None, "video": [], "trigger": m["trigger"], "only_ids": m["only_ids"]})
    ra += [_luot_viec(v, "tay", v["cho_tu"]) for v in tang["tay"]]
    for v in tang["den_han"]:
        l = _luot_viec(v, "lich", v["lan_toi"])
        if not lich_tang.trong_khung(v, bay_gio) and not lich_tang.ly_do_ngoai_khung(v):
            l["bo_qua"] = f"Đã hết khung giờ {l['khung']}: tới lượt sẽ dời sang {_gio(lich_tang.vao_khung(v, bay_gio))}, không chạy ngay."
        ra.append(l)
    for l in ra:
        if l["workflow_id"]:
            l["ten"] = ten.get(l["workflow_id"]) or l["ten"]     # tên quy trình thay cho tên việc ("Thơ Phạm Review · Xử lý"), tên việc vẫn ở `viec_ten`
            if l["viec_id"] and not l["bo_qua"] and quy_trinh.dang_tam_dung(l["workflow_id"]):
                l["bo_qua"] = "Quy trình đang tạm dừng: tới lượt sẽ bỏ qua cho tới khi bấm Chạy tiếp."
    return ra


def _dang_cho_trong_hang(viec_chay: dict | None, cho: list) -> bool:
    """Việc lịch đang "chạy" (giữ khoá tầng) mà quy trình của nó mới chỉ đứng chờ trong hàng đợi quy trình, vì máy đang bận một quy trình bấm tay."""
    ma = _ma_quy_trinh(viec_chay)
    return bool(ma) and any(m["trigger"] == "auto" and m["workflow_id"] == ma for m in cho)


def danh_dau(viec: list) -> int:
    """Ghi `cho_may` = True vào việc lịch đang chờ trong hàng đợi quy trình (`viec` = `lich_tang.danh_sach("xu_ly")`, sửa tại chỗ) để giao diện không ghi "Đang chạy",
    và trả số lượt đang chờ của tầng, cùng cách đếm với `xem()`. Nhẹ (không đọc Kho): `GET /api/tang` gọi mỗi lần."""
    from backend.tu_dong_hoa.services import quy_trinh
    cho = quy_trinh.hang_doi()["cho"]
    for v in viec:
        v["cho_may"] = (v["lan_cuoi"] or {}).get("trang_thai") == "chay" and _dang_cho_trong_hang(v, cho)
    return len(cho) + sum(1 for v in viec if v["cho"]) + sum(1 for v in viec if v["den_han"])


def xem() -> dict:
    """{now, dang_chay: [...], cho: [...]}. Mỗi mục đang chạy: {loai: quy_trinh | viec | thu_cong, nguon: lich | tay, ten, workflow_id, viec_id, viec_ten, bat_dau,
    dang_huy, ghi_chu, video: [`_dong_chay`]}. Mỗi lượt chờ (đúng thứ tự sẽ chạy): {id, vi_tri, loai: quy_trinh | viec, nguon, ten, workflow_id, viec_id, viec_ten, cho_tu,
    khung, bo_qua: lý do tới lượt sẽ KHÔNG chạy, ghi_chu: giới hạn cắt bớt video, video: [dự kiến, `quy_trinh._dong_video` + `so_phan`]}."""
    from backend.tu_dong_hoa.services import quy_trinh
    bay_gio = time.time()
    tang, qt = lich_tang.hang_doi(TANG, bay_gio), quy_trinh.hang_doi()
    viec_chay, dang = tang["dang_chay"], qt["dang_chay"]
    ma = _ma_quy_trinh(viec_chay)
    # Việc lịch "đang chạy" thuộc về lần chờ trong hàng (máy bận quy trình khác) hay thuộc về lần đang chạy thật
    trong_hang = viec_chay if _dang_cho_trong_hang(viec_chay, qt["cho"]) else None
    cua_lan_chay = viec_chay if ma and not trong_hang and dang and dang["workflow_id"] == ma else None
    luot = _cac_luot(tang, qt["cho"], trong_hang, bay_gio)
    can = [l for l in luot if l["workflow_id"] and not l["bo_qua"]]
    for l, xem_truoc in zip(can, quy_trinh.xem_truoc_hang(can)):
        l.update(xem_truoc)
    cho = [{"vi_tri": n + 1, **{k: v for k, v in l.items() if k not in ("trigger", "only_ids")}} for n, l in enumerate(luot)]
    return {"now": bay_gio, "dang_chay": _dang_chay(dang, viec_chay, cua_lan_chay), "cho": cho}


# ---------------------------------------------------------------- video gốc chờ xử lý, nhìn từ Kho
def cho_theo_quy_trinh() -> dict:
    """Mỗi video gốc thuộc quy trình nào, đứng thứ mấy trong hàng của quy trình đó, và lượt tự chạy tới sẽ lấy video nào (tab Video gốc của trang Kho, 12/12/2026,
    người dùng: "xem giao diện video gốc có cần thay đổi không", "vì đang khá rời rạc": 114 thẻ cùng ghi "Chờ xử lý", không thẻ nào nói chờ ai và bao giờ).

    {quy_trinh: [{id, ten, lich: có việc lịch đang bật và không tạm dừng, lan_toi, tam_dung, dang_chay, luot_toi: [mã video lượt tự chạy tới sẽ lấy],
    ghi_chu: lý do lượt tới lấy ít hơn (đủ thành phẩm chờ đăng, ổ đầy)}], video: {mã video gốc: {wf: mã quy trình | None, vi_tri: 0 = đầu hàng | None = không
    đứng trong hàng nào}}}. Chỉ đọc; không có video đã Hoàn thành / Loại bỏ và thành phẩm. Thứ tự lấy từ `quy_trinh.hang_tu_chay`, `luot_toi` từ
    `quy_trinh.xem_truoc_hang` (cùng cách chọn với lần chạy thật), nên đừng tự tính lại ở giao diện từ `vi_tri` và số video mỗi lượt: giới hạn tồn thành phẩm chỉ cắt
    video MỚI, video làm lại vẫn được lấy."""
    from backend.kho_video.services import kho
    from backend.tu_dong_hoa.services import quy_trinh
    snap = quy_trinh._snapshot()                                 # đọc cả Kho (~0,4 giây với 600 mục): một lần cho cả hai hàm bên dưới
    hang, lich, cua = quy_trinh.hang_tu_chay(snap), quy_trinh.lich_viec_tu_chay(), quy_trinh.quy_trinh_theo_muc()
    dang = (quy_trinh.hang_doi()["dang_chay"] or {}).get("workflow_id")
    ra = []
    for w in quy_trinh.danh_sach_nhe():
        tam_dung = quy_trinh.dang_tam_dung(w["id"])
        ra.append({"id": w["id"], "ten": w["name"], "lich": w["id"] in lich and not tam_dung, "lan_toi": lich.get(w["id"]),
                   "tam_dung": tam_dung, "dang_chay": w["id"] == dang, "luot_toi": [], "ghi_chu": None})
    # Xem trước mọi quy trình trong MỘT lần gọi, lượt sớm hơn đứng trước: video khớp hai quy trình thì lượt sớm lấy
    tu_chay = sorted((w for w in ra if w["lich"]), key=lambda w: w["lan_toi"] or float("inf"))
    for w, xem_truoc in zip(tu_chay, quy_trinh.xem_truoc_hang([{"workflow_id": w["id"], "trigger": "auto", "only_ids": None} for w in tu_chay], snap)):
        w.update(luot_toi=[v["id"] for v in xem_truoc["video"]], ghi_chu=xem_truoc["ghi_chu"])
    goc = (i["id"] for i in kho.list_items() if i.get("id") and not (i.get("product") or i.get("completed") or i.get("excluded")))
    return {"quy_trinh": ra, "video": {ma: {"wf": hang[ma]["wf_id"] if ma in hang else cua.get(ma), "vi_tri": hang[ma]["vi_tri"] if ma in hang else None} for ma in goc}}
