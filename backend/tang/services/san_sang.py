"""Cổng vào hàng chờ Studio (tầng 3) và dữ liệu cho trang "Kết quả video" dùng chung cho MỌI quy trình.

Một thành phẩm chỉ được vào hàng chờ Studio (đăng theo lịch, trang Reels, nút Đăng ở Kho, gửi sang Studio) khi video gốc của nó đã xử lý ĐỦ các bước:
mọi công đoạn của quy trình chuẩn (`quy_trinh_chuan.STAGES`) mà quy trình đã xử lý video này áp dụng đều ở trạng thái `done` (không `failed`, không `stale`
tức cần làm lại, không `pending`, không `running`), video gốc có dấu quy trình `done`, và thành phẩm còn file. Công đoạn `publish` không tính: đăng là việc của
chính tầng Studio. Không xác định được quy trình đã xử lý video (quy trình bị xoá, chạy tay không lưu) thì KHÔNG kiểm được đủ bước nên chưa đủ điều kiện.

Ngoại lệ có ghi dấu: người dùng "Duyệt thủ công" một thành phẩm (`studio_duyet` ở mục Kho: thời điểm và ghi chú) cho video cũ chưa có bản ghi các bước hoặc
trường hợp đặc biệt; duyệt tay bỏ qua lý do về BƯỚC nhưng KHÔNG bỏ qua việc thành phẩm mất file."""

import logging
import time

from fastapi import HTTPException

from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.kho_video.services import kho

log = logging.getLogger("autoreup.tang")
BO_QUA = ("publish", "shorts", "fbngan")              # đăng không phải điều kiện để vào hàng chờ đăng; cắt Shorts lỗi không được chặn video dài (bản Shorts chỉ có khi đã cắt xong)
TEXT_TRANG_THAI = {chuan.DONE: "xong", chuan.STALE: "cần làm lại (tuỳ chọn hoặc bước trước đã đổi)", chuan.PENDING: "chưa làm", chuan.RUNNING: "đang chạy",
                   chuan.FAILED: "lỗi", chuan.OFF: "không dùng"}
PHU_CUA_BUOC = {"shorts": "shorts", "fbngan": "fb_ngan"}   # công đoạn cắt bản phụ -> loại thành phẩm phụ nó tạo (= quy_trinh.KIEU_CUA_BUOC_PHU)
TEXT_FLOW = {None: "chưa xử lý", "running": "đang xử lý", "paused": "đang tạm dừng", "error": "lỗi", "done": "xong"}
GIOI_HAN_DANH_SACH = 300


# ---------------------------------------------------------------- tìm video gốc, thành phẩm, quy trình
def _nguon_va_thanh_pham(ma: str):
    """(video gốc | None, [thành phẩm thô]) từ mã MỘT video gốc hoặc MỘT thành phẩm; (None, []) nếu không có mục."""
    muc = kho.get_item(ma)
    if not muc:
        return None, []
    if muc.get("product"):
        return kho.get_item((muc["product"] or {}).get("source_id") or ""), [muc]
    return muc, [p for p in kho.list_items() if (p.get("product") or {}).get("source_id") == ma]


def _chuan(ten: str) -> str:
    return " ".join((ten or "").lower().split())


def _tim_quy_trinh(ten: str):
    """Quy trình theo tên đã ghi trên video. Không khớp tên (quy trình đã đổi tên từ trước khi tên được cập nhật cùng) thì lấy quy trình DUY NHẤT mà tên chứa
    hoặc nằm trong tên đã ghi; nhiều hơn một thì không đoán (trả None)."""
    from backend.tu_dong_hoa.services import quy_trinh
    tim = quy_trinh.lookup(name=ten)
    if tim:
        return tim
    can = _chuan(ten)
    with quy_trinh._lock:
        cac_qt = quy_trinh._load()
    ung_vien = [w for w in cac_qt if can and (can in _chuan(w.get("name")) or _chuan(w.get("name")) in can)]
    ung_vien = [w for w in ung_vien if _chuan(w.get("name"))]
    return quy_trinh.lookup(wf_id=ung_vien[0]["id"]) if len(ung_vien) == 1 else None


def _nho_hoac_tra(nho: dict | None, khoa: tuple, tra):
    """Kết quả tra quy trình, nhớ trong `nho` nếu có. `nho` chỉ sống trong MỘT lần dựng danh sách (`tom_tat`): hàng trăm video chỉ thuộc vài quy trình, mà mỗi
    lần tra phải đọc lại cả tài liệu quy trình (đo 25/11/2026: ~25 ms một lần, 306 lần chiếm 8,5 trong 12 giây của danh sách 236 video)."""
    if nho is None:
        return tra()
    if khoa not in nho:
        nho[khoa] = tra()
    return nho[khoa]


def _tuy_chon(nguon: dict, ten_quy_trinh: str | None = None, nho: dict | None = None):
    """(tuỳ chọn tính chữ ký của quy trình đã xử lý video | None, tên quy trình | None). Theo tên truyền vào, rồi tên ghi ở dấu `flow.by`, cuối cùng là quy trình
    video được GÁN (`workflow_id`). Dự phòng cuối cần vì dấu `flow` bị xoá khi "Làm lại từ bước này" hoặc khi lưu lời gốc từ bên ngoài (15/11/2026, người dùng:
    "sao không có tích dấu xanh": không biết quy trình thì công đoạn TẮT như nhận dạng giọng bị coi là "chưa làm" và kéo cả nhóm Lời gốc thành "Chưa làm").
    `nho`: xem `_nho_hoac_tra` (kết quả tra chỉ được đọc, không sửa, nên dùng chung giữa các video được)."""
    from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
    from backend.tu_dong_hoa.services import quy_trinh
    ten = ten_quy_trinh or (nguon.get("flow") or {}).get("by")
    tim = _nho_hoac_tra(nho, ("ten", ten), lambda: _tim_quy_trinh(ten)) if ten else None
    if not tim and not ten_quy_trinh and nguon.get("workflow_id"):
        ma = nguon["workflow_id"]
        tim = _nho_hoac_tra(nho, ("ma", ma), lambda: quy_trinh.lookup(wf_id=ma))
        ten = tim["name"] if tim else ten
    if not tim:
        return None, ten
    return quy_trinh.signature_options(nguon, WorkflowOptions(**tim["options"])), ten


# ---------------------------------------------------------------- đánh giá
def _chu_trang_thai(b: dict) -> str:
    """Chữ nói trạng thái của một bước trong danh sách lý do; bước cần làm lại thì nói rõ vì sao."""
    if b["state"] == chuan.STALE:
        if b.get("stale_why") == "buoc_truoc" and b.get("stale_by"):
            return f"cần làm lại (bước «{b['stale_by']}» phía trước cần làm lại)"
        return "cần làm lại (tuỳ chọn của quy trình đã đổi sau lần chạy này)"
    return TEXT_TRANG_THAI.get(b["state"], b["state"])


def _tong_giay(buoc: list) -> float | None:
    """Tổng thời gian các bước đã chạy mất (xong, lỗi, và cả bước đang chờ làm lại: đó là thời gian của lần chạy trước, vẫn là thời gian đã tốn),
    mỗi đoạn chạy chồng nhau chỉ tính một lần (dò chữ chạy song song với đọc giọng). Bước đã biết giờ bắt đầu thì tính theo khoảng thời gian;
    bước chỉ có số giây (bản ghi cũ) thì cộng thẳng. Không có bước nào có số liệu thì None."""
    khoang, them, co = [], 0.0, False
    for b in buoc:
        g = b.get("seconds")
        if b["state"] not in (chuan.DONE, chuan.FAILED, chuan.STALE, chuan.RUNNING) or not isinstance(g, (int, float)):
            continue
        co = True
        t0 = chuan.iso_sang_giay(b.get("started"))
        if t0 is None:
            them += g
        else:
            khoang.append((t0, t0 + g))
    return round(chuan.hop_khoang(khoang) + them, 1) if co else None


def _trang_thai_tu_buoc_con(ds: list) -> str:
    """Trạng thái của một công đoạn đang chạy suy từ các bước con của nó: có bước đang chạy thì đang chạy; có bước lỗi thì lỗi; mọi bước xong (hoặc bỏ qua) thì xong."""
    tt = [x["status"] for x in ds]
    if "running" in tt:
        return chuan.RUNNING
    if "error" in tt:
        return chuan.FAILED
    return chuan.DONE if tt and all(t in ("done", "skip") for t in tt) else chuan.PENDING


def _ap_truc_tiep(buoc: list, live: dict, bay_gio: float) -> list:
    """Phủ tiến độ đang chạy (`quy_trinh.tien_do_truc_tiep`) lên các công đoạn của video đang xử lý. Công đoạn tác vụ đang ghi bước con thì lấy trạng thái, thời
    gian (đã chạy bao lâu), phần trăm và bước con (kèm giai đoạn nhỏ) từ đó. Các công đoạn khác mà bản ghi cũ nói "cần làm lại"/"lỗi" thì hiện là chờ chạy (lần chạy này
    sẽ làm lại chúng). Chữ tiến độ chung gắn vào công đoạn đang chạy; chưa công đoạn nào chạy (đang nhận dạng giọng, dịch tên) thì gắn vào công đoạn đầu tiên chưa xong."""
    out = []
    # Thời gian LÀM VIỆC thật của từng công đoạn (không tính lúc nằm chờ trong khi bước khác chạy): bước con đang chạy tính tới bây giờ
    lam = chuan.giay_lam_va_chong({k: [(r["started"], bay_gio if r.get("status") == "running" else r["started"] + (r.get("seconds") or 0))
                                       for r in (raw or []) if isinstance(r.get("started"), (int, float))]
                                   for k, raw in live["steps"].items()})
    for b in buoc:
        b = dict(b)
        raw = live["steps"].get(b["key"])
        if raw:
            ds = chuan.gon_buoc(raw, truc_tiep=True, bay_gio=bay_gio)
            b["steps"], b["state"], b["error"] = ds, _trang_thai_tu_buoc_con(ds), None
            if b["key"] == "transcript" and (live["steps"].get("translate") or live["steps"].get("voice")):
                # Dò vị trí phụ đề gốc chạy song song với dịch (14/12/2026): lời gốc đã xong, video đang đứng ở bước Dịch chứ không phải Trích xuất lời thoại.
                # Dòng bước con vẫn hiện đang chạy kèm phần trăm.
                khac = [x for x in raw if x.get("key") != "phu-de-goc"]
                b["state"] = _trang_thai_tu_buoc_con(chuan.gon_buoc(khac, truc_tiep=True, bay_gio=bay_gio)) if khac else chuan.DONE
            moc = [r for r in raw if isinstance(r.get("started"), (int, float))]
            if moc:                                              # từ lúc bước con đầu tiên bắt đầu tới lúc bước con cuối cùng xong (hoặc tới bây giờ)
                t0 = min(r["started"] for r in moc)
                t1 = max(bay_gio if r.get("status") == "running" else r["started"] + (r.get("seconds") or 0) for r in moc)
                b["started"], b["seconds"] = chuan.giay_sang_iso(t0), round(max(0.0, t1 - t0), 1)
                if b["key"] in lam:
                    b["work"], b["overlap"] = lam[b["key"]][0], (lam[b["key"]][1] or None)
            if b["state"] == chuan.RUNNING:
                phan_tram = [x["percent"] for x in ds if "percent" in x]
                if phan_tram:
                    b["phan_tram"] = max(phan_tram)
        elif b["state"] in (chuan.STALE, chuan.FAILED):
            b["state"], b["stale_why"], b["stale_by"], b["error"] = chuan.PENDING, None, None, None
        out.append(b)
    dang = next((b for b in out if b["state"] == chuan.RUNNING), None)
    if dang is None:
        dang = next((b for b in out if b["state"] == chuan.PENDING and b["key"] not in BO_QUA), None)
        if dang is not None:
            dang["state"] = chuan.RUNNING
    if dang is not None and live.get("stage"):
        dang["tien_do"] = str(live["stage"])[:300]
    return out


# Gộp các công đoạn thành ít bước hơn CHO HIỂN THỊ ở trang Kết quả video (13/11/2026, người dùng: video lồng tiếng hiện 6 step, nhiều step không cần tách riêng).
# CHỈ là lớp trình bày: mã công đoạn, chữ ký, STALE và cổng vào hàng chờ Studio vẫn tính trên từng công đoạn (`buoc`), nên gộp không làm video cũ phải làm lại.
NHOM_HIEN_THI = (                         # (mã nhóm, các công đoạn thuộc nhóm) theo 6 yếu tố người dùng nêu 13/11/2026, thêm nhóm thành phẩm (tuỳ chọn) ở cuối
    ("nhan_video", ("download",)),                          # 1. Nhận video gốc
    ("trich_xuat", ("transcript", "gender")),               # 2. Trích xuất lời thoại và mốc thời gian (kèm các bước phân tích khác: nhận dạng giọng nam/nữ)
    ("dich", ("translate",)),                               # 3. Dịch nội dung và biên tập phụ đề (viết lại tên và mô tả là bước độc lập, xem DOC_LAP)
    ("long_tieng", ("voice",)),                             # 4. Lồng tiếng và trộn âm
    ("dung", ("render", "edit")),                           # 5. Chỉnh sửa tự động (nếu có) và dựng video
    ("kiem_tra", ("qc",)),                                  # 6. Kiểm tra thành phẩm
    ("thanh_pham", ("product",)),                           # 7. Lưu thành phẩm vào Kho (chỉ khi quy trình lưu thành phẩm)
)
# Bước ĐỘC LẬP (16/11/2026, người dùng: "thiết kế giao diện thành 2 đoạn, đoạn không phụ thuộc và đoạn phụ thuộc các bước với nhau", chọn hai cột cạnh nhau):
# chạy bên cạnh chuỗi chính, không bước nào của chuỗi cần chúng, làm lại không kéo theo bước khác của chuỗi. Không thuộc nhóm nào: mỗi bước một thẻ ở đoạn
# "Các bước độc lập" (`doan: "doc_lap"`, kèm `can` = bước nó cần). Ảnh bìa mới được tạo sớm ngay khi có tên đã dịch (`quy_trinh._anh_bia_moi_som`).
DOC_LAP = ("meta", "newcover", "cover", "shorts", "fbngan")   # viết lại tên và mô tả: độc lập từ 16/11/2026; cắt thành phẩm phụ (Shorts, bản Facebook) từ 28/11/2026
HIEN_DU_BO_QUA = ("shorts", "fbngan")          # không xét ở cổng Studio (`BO_QUA`) nhưng VẪN hiện ở trang Kết quả video (người dùng 28/11/2026: "không hiểu là đã cắt short or reels chưa")


def _nhan_nhom(nhom: str, khoa: set, nhan_goc: str) -> str:
    """Nhãn hiển thị của nhóm theo các công đoạn ĐANG áp dụng; nhóm lạ thì giữ nhãn gốc / ghép tên ngắn."""
    if nhom == "nhan_video":
        return "Nhận video gốc"
    if nhom == "trich_xuat":
        return "Trích xuất lời thoại và mốc thời gian" + (" (kèm nhận dạng giọng)" if "gender" in khoa else "")
    if nhom == "dich":
        return "Dịch nội dung và biên tập phụ đề" if "translate" in khoa else nhan_goc    # chế độ giữ video gốc chỉ viết lại tên và mô tả
    if nhom == "dung":
        return "Chỉnh sửa tự động và dựng video" if "edit" in khoa and "render" in khoa else nhan_goc
    if nhom == "thanh_pham":
        return "Lưu thành phẩm và ảnh bìa" if len(khoa) > 1 else nhan_goc
    return nhan_goc
_UU_TIEN_TRANG_THAI = (chuan.RUNNING, chuan.FAILED, chuan.STALE, chuan.PENDING, chuan.DONE)    # trạng thái của nhóm = cái đứng đầu danh sách mà một thành viên có


def _ten_ngan(label: str) -> str:
    return label.split(" (")[0]


def _thong_tin_video(nguon: dict) -> str:
    """Dòng thông tin của step "Nhận video gốc": nền tảng, thời lượng, độ phân giải, dung lượng, ngôn ngữ nói (lời gốc đã lấy, không thì thông số của video / mặc định nền tảng) và có file
    tiếng riêng không (có thì ghi tên file, dung lượng, định dạng: xem `_thong_tin_tieng_rieng`). Chỉ đọc chỉ mục Kho và `stat` file tiếng riêng (không mở file); chất lượng âm thanh CHƯA đo."""
    p = []
    if nguon.get("platform"):
        p.append(str(nguon["platform"]))
    if isinstance(nguon.get("duration"), (int, float)) and nguon["duration"] > 0:
        d = int(round(nguon["duration"]))
        p.append(f"{d // 3600}:{d % 3600 // 60:02d}:{d % 60:02d}" if d >= 3600 else f"{d // 60}:{d % 60:02d}")
    if nguon.get("width") and nguon.get("height"):
        p.append(f"{nguon['width']}×{nguon['height']}")
    if isinstance(nguon.get("size"), (int, float)) and nguon["size"] > 0:
        p.append(f"{nguon['size'] / (1024 * 1024):.0f} MB")
    lang = None
    try:
        luu = kho.get_cues(nguon.get("id"))
        lang = (luu[0] if luu else None) or kho.src_lang_of(nguon)[0]
    except Exception:
        pass
    p.append(f"ngôn ngữ nói: {lang}" if lang else "ngôn ngữ nói: chưa rõ")
    p.append(_thong_tin_tieng_rieng(nguon) if nguon.get("audio_rel") else "tiếng ghép trong video")
    return " · ".join(p)


def _thong_tin_tieng_rieng(nguon: dict) -> str:
    """"tiếng lưu riêng: <tên file> · <dung lượng> MB · <định dạng>" (người dùng 13/11/2026: "show ra tên, MB, định dạng"). Tên là tên file trong Kho (không có đường dẫn), dung lượng đọc từ
    file (một lần `stat`), định dạng là `audio_ext` của mục (không có thì lấy đuôi file). File đã mất khỏi Kho thì vẫn ghi tên và định dạng, kèm "file không còn trong Kho"."""
    ten = str(nguon.get("audio_rel") or "").replace("\\", "/").rsplit("/", 1)[-1]
    ext = str(nguon.get("audio_ext") or "").lstrip(".") or (ten.rsplit(".", 1)[-1] if "." in ten else "")
    p = [f"tiếng lưu riêng: {ten}" if ten else "tiếng lưu riêng"]
    try:
        dung_luong = kho._audio_path(nguon).stat().st_size
        mb = dung_luong / (1024 * 1024)
        p.append(f"{mb:.1f} MB" if mb < 10 else f"{mb:.0f} MB")
    except (OSError, AttributeError):
        p.append("file không còn trong Kho")
    if ext:
        p.append(ext.upper())
    return " · ".join(p)


def _lam_lai(tv: list) -> list:
    """Các công đoạn của một thẻ có nút "Làm lại" RIÊNG (15/11/2026): công đoạn không phụ thuộc công đoạn nào khác của cùng thẻ; công đoạn phụ thuộc thì được
    làm lại theo nó. Ví dụ thẻ "Lưu thành phẩm và ảnh bìa" có ba nút vì ảnh bìa không cần thành phẩm; thẻ "Chỉnh sửa tự động và dựng video" chỉ một nút
    (chỉnh sửa cần video đã dựng). Mỗi mục {key, label, keo_theo}: `keo_theo` = làm lại nó kéo theo công đoạn khác. Tải về không làm lại được."""
    khoa = [x["key"] for x in tv]
    return [{"key": x["key"], "label": x["label"], "keo_theo": len([d for d in chuan.descendants(x["key"]) if d not in BO_QUA]) > 1} for x in tv
            if x["key"] != "download" and not any(k not in (x["key"], "download") and k in chuan.ancestors(x["key"]) for k in khoa)]   # Tải về không làm lại được: không tính là bước "đứng trước" trong thẻ


def _can_buoc(key: str, co: set) -> list:
    """Tên các bước đang áp dụng mà công đoạn `key` cần ngay (bước không áp dụng thì đi tiếp lên bước nó cần), cho dòng "Cần: ..." của thẻ bước độc lập."""
    ra: list = []

    def di(k: str) -> None:
        for n in chuan.BY_KEY[k].needs:
            if n in co:
                if n not in ra:
                    ra.append(n)
            else:
                di(n)
    di(key)
    return [chuan.BY_KEY[n].label.split(" (")[0] for n in ra if not any(o != n and n in chuan.ancestors(o) for o in ra)]   # tên ngắn: "Lời gốc"


def gop_hien_thi(ap_dung: list, nguon: dict | None = None) -> list:
    """Gộp các công đoạn đang áp dụng (đã bỏ OFF và `BO_QUA`) thành các nhóm theo `NHOM_HIEN_THI`. Mỗi nhóm là dict như một công đoạn (key = công đoạn đầu, label, state = trạng thái
    "xấu nhất" của thành viên, seconds/work/overlap cộng lại, steps nối lại, tiến độ trực tiếp của thành viên đang chạy) kèm `thanh_vien` (các công đoạn gốc nguyên vẹn, để làm
    lại / xem kết quả từng cái). Công đoạn không thuộc nhóm nào đứng riêng. Giữ thứ tự chạy."""
    nhom_cua = {k: n for n, ks in NHOM_HIEN_THI for k in ks}
    ra: list = []
    cho: dict = {}
    for b in ap_dung:
        n = nhom_cua.get(b["key"])
        if n is None:
            ra.append({**b, "thanh_vien": [b]})
        elif n in cho:
            cho[n]["thanh_vien"].append(b)
        else:
            cho[n] = {"thanh_vien": [b], "nhom": n}
            ra.append(cho[n])
    out = []
    for g in ra:
        tv = g["thanh_vien"]
        if "key" in g:
            rieng = {**g, "lam_lai": _lam_lai(tv), "doan": "doc_lap" if g["key"] in DOC_LAP else "noi_tiep"}
            if rieng["doan"] == "doc_lap":
                rieng["can"] = _can_buoc(g["key"], {x["key"] for x in ap_dung})
            out.append(rieng)
            continue
        dau = tv[0]
        so = lambda khoa: [x[khoa] for x in tv if isinstance(x.get(khoa), (int, float)) and not isinstance(x.get(khoa), bool)]   # noqa: E731
        lam = [x["work"] if isinstance(x.get("work"), (int, float)) else x.get("seconds") for x in tv]
        lam = [v for v in lam if isinstance(v, (int, float))]
        trang_thai = next(s for s in _UU_TIEN_TRANG_THAI if any(x["state"] == s for x in tv))
        khoa_tv = frozenset(x["key"] for x in tv)
        nhan = _nhan_nhom(g["nhom"], set(khoa_tv), dau["label"])
        if nhan == dau["label"] and len(tv) > 1:
            nhan = " + ".join(_ten_ngan(x["label"]) for x in tv)
        chay = next((x for x in tv if x["state"] == chuan.RUNNING), None)
        cu = next((x for x in tv if x["state"] == chuan.STALE), None)
        m = {**dau, "label": nhan, "state": trang_thai, "thanh_vien": tv, "lam_lai": _lam_lai(tv), "doan": "noi_tiep",
             "steps": [s for x in tv for s in (x.get("steps") or [])], "nhom": g["nhom"],
             "error": next((x["error"] for x in tv if x.get("error")), None),
             "at": max((x["at"] for x in tv if x.get("at")), default=None),
             "manual": any(x.get("manual") for x in tv)}
        m["seconds"] = round(sum(so("seconds")), 1) if so("seconds") else None
        m["work"] = round(sum(lam), 1) if lam else None
        m["overlap"] = round(sum(so("overlap")), 1) or None
        if chay:
            m["tien_do"], m["phan_tram"] = chay.get("tien_do"), chay.get("phan_tram")
        else:
            m.pop("tien_do", None)
            m.pop("phan_tram", None)
        m["stale_why"], m["stale_by"] = (cu.get("stale_why"), cu.get("stale_by")) if cu else (None, None)
        if g["nhom"] == "nhan_video" and nguon:                    # step 1 luôn có dòng thông tin video (thời lượng, độ phân giải, ngôn ngữ nói...)
            m["steps"] = [{"key": "thong-tin", "name": "Thông tin video", "status": "done", "detail": _thong_tin_video(nguon)}] + m["steps"]
        out.append(m)
    for m in out:                                                  # bản dài đã đăng (`danh_gia_nguon`): nhóm chỉ còn bước không làm lại nữa thì ghi "Đã đăng", bỏ nút làm lại
        con = [x for x in m["thanh_vien"] if x["state"] not in (chuan.DONE, chuan.OFF)]
        if con and all(x.get("da_dang") for x in con):
            m["da_dang"], m["lam_lai"] = True, []
    return out


def _bo_lam_lai_da_dang(nhom: list) -> list:
    """Video có bản dài đã đăng: chỉ còn làm lại được bản phụ (Shorts, bản Facebook); nút làm lại các bước khác bỏ đi (server cũng từ chối, `quy_trinh._loi_da_dang`)."""
    return [{**g, "lam_lai": [x for x in g.get("lam_lai") or [] if x.get("key") in PHU_CUA_BUOC]} for g in nhom]


def ban_dai_da_dang(nguon: dict | None, san_pham: list | None) -> dict | None:
    """Bản dài đã đăng của video gốc (`quy_trinh.ban_dai_da_dang`: {id, link, nen_tang, da_hoan_thanh}) hoặc None. `san_pham` = thành phẩm thô của video;
    None = không biết (không xét)."""
    if not nguon or san_pham is None:
        return None
    from backend.tu_dong_hoa.services import quy_trinh           # nhập muộn: quy_trinh nhập san_sang
    return quy_trinh.ban_dai_da_dang(nguon["id"], san_pham)


def danh_gia_nguon(nguon: dict, ten_quy_trinh: str | None = None, nho: dict | None = None, chi_tiet: bool = True, san_pham: list | None = None) -> dict:
    """Các bước của video gốc và lý do chưa đủ: {buoc, quy_trinh, ly_do, tong, xong, loi, thieu, tong_giay}. `ly_do` rỗng = đủ mọi bước.
    `tong_giay` = tổng thời gian các bước đã chạy (None khi chưa có số liệu). Video đang chạy thì các bước phản ánh tiến độ trực tiếp (`_ap_truc_tiep`).
    `nho`: xem `_nho_hoac_tra`. `chi_tiet` = False khi người gọi chỉ cần số đếm và lý do (danh sách, cổng Studio): bỏ dòng "Thông tin video" của step đầu, vì nó
    đọc file lời gốc và file tiếng riêng trên đĩa cho TỪNG video (đo 25/11/2026: 1,3 giây cho 236 video) mà chỉ trang chi tiết hiện.
    `san_pham` (thành phẩm thô của video): có bản dài ĐÃ ĐĂNG (29/11/2026, người dùng chốt) thì video không bao giờ làm lại nữa, nên bước chưa xong / cần làm
    lại (thường vì đổi tuỳ chọn SAU khi đăng) và dấu quy trình không còn chặn thành phẩm phụ: các bước đó mang `da_dang` = True (giao diện ghi "Đã đăng"
    thay cho "Cần làm lại", không có nút làm lại) và được đếm như xong; kết quả có `ban_dai_da_dang`."""
    opts, ten = _tuy_chon(nguon, ten_quy_trinh, nho)
    buoc = chuan.describe(nguon, opts)
    if (nguon.get("flow") or {}).get("status") == "running":
        try:
            from backend.tu_dong_hoa.services import quy_trinh
            live = quy_trinh.tien_do_truc_tiep(nguon)
            if live:
                buoc = _ap_truc_tiep(buoc, live, time.time())
        except Exception:
            pass                                                  # tiến độ trực tiếp chỉ để xem: lỗi thì vẫn hiện trạng thái đã ghi
    bd = ban_dai_da_dang(nguon, san_pham)
    if bd:
        co_phu = {kho.kieu_phu(p) for p in san_pham or [] if kho.kieu_phu(p)}
        buoc = [{**b, "da_dang": True} if b["state"] in (chuan.STALE, chuan.PENDING, chuan.FAILED) and b["key"] not in BO_QUA
                # bản phụ đã có, chỉ "cần làm lại" vì bước trước của bản dài đã đăng: nó vẫn đúng (cắt từ chính bản đã đăng)
                else {**b, "state": chuan.DONE, "stale_why": None, "stale_by": None} if b["state"] == chuan.STALE and b.get("stale_why") == "buoc_truoc"
                and PHU_CUA_BUOC.get(b["key"]) in co_phu else b for b in buoc]
    ap_dung = [b for b in buoc if b["state"] != chuan.OFF and b["key"] not in BO_QUA]
    flow = (nguon.get("flow") or {}).get("status")
    ly_do = []
    if bd:
        if flow in ("running", "paused"):
            ly_do.append(f"Video gốc {TEXT_FLOW.get(flow, flow)}")
    elif flow != "done":
        ly_do.append(f"Video gốc {TEXT_FLOW.get(flow, flow)}" + (f": {(nguon.get('flow') or {}).get('error')}" if flow == "error" and (nguon.get("flow") or {}).get("error") else ""))
    if opts is None and not bd:
        ly_do.append("Không xác định được quy trình đã xử lý video này (quy trình đã bị xoá hoặc video chạy tay) nên không kiểm được đủ bước")
    elif not bd:
        for b in ap_dung:
            if b["state"] != chuan.DONE:
                ly_do.append(f"Bước «{b['label']}»: {_chu_trang_thai(b)}" + (f" ({b['error']})" if b.get("error") else ""))
    dem = [{**b, "state": chuan.DONE} if b.get("da_dang") else b for b in ap_dung]   # bản dài đã đăng: bước không còn làm lại được tính là xong
    nhom = gop_hien_thi(dem, None)                                # để ĐẾM (theo cổng Studio); không cần dòng "Thông tin video" (đọc đĩa)
    hien = [b for b in buoc if b["state"] != chuan.OFF and (b["key"] not in BO_QUA or b["key"] in HIEN_DU_BO_QUA)]
    return {"buoc": buoc, "quy_trinh": ten, "ly_do": ly_do, "tong": len(ap_dung), "xong": sum(1 for b in dem if b["state"] == chuan.DONE),
            "tong_giay": _tong_giay(ap_dung), "ban_dai_da_dang": bd,
            # trang chi tiết hiện cả bước cắt thành phẩm phụ; số đếm vẫn theo cổng Studio
            "nhom": _bo_lam_lai_da_dang(gop_hien_thi(hien, nguon)) if chi_tiet and bd else gop_hien_thi(hien, nguon) if chi_tiet else nhom, "nhom_tong": len(nhom), "nhom_xong": sum(1 for g in nhom if g["state"] == chuan.DONE),
            "nhom_loi": sum(1 for g in nhom if g["state"] == chuan.FAILED) + (1 if flow == "error" and not bd else 0),
            "nhom_thieu": sum(1 for g in nhom if g["state"] in (chuan.STALE, chuan.PENDING, chuan.RUNNING)),
            "loi": sum(1 for b in dem if b["state"] == chuan.FAILED) + (1 if flow == "error" and not bd else 0),
            "thieu": sum(1 for b in dem if b["state"] in (chuan.STALE, chuan.PENDING, chuan.RUNNING)), "biet_quy_trinh": opts is not None}


def _thanh_pham(p: dict, ly_do_nguon: list, bd: dict | None = None) -> dict:
    """Một thành phẩm: {id, tieu_de, mat_file, da_hoan_thanh, duyet_tay, san_sang, ly_do}. `bd`: bản dài đã đăng của video gốc (`ban_dai_da_dang`): một bản dài
    KHÁC chưa đăng là bản dựng lại, đăng nó sẽ thành bài trùng nên bị chặn (29/11/2026); duyệt tay vẫn mở được."""
    mat_file = bool(kho.public_item(p)["missing"])
    duyet = p.get("studio_duyet") if isinstance(p.get("studio_duyet"), dict) else None
    ly_do = ([] if duyet else list(ly_do_nguon))
    pub = p.get("publish") if isinstance(p.get("publish"), dict) else {}
    if bd and not duyet and not kho.kieu_phu(p) and p["id"] != bd["id"] and not (p.get("completed") or pub.get("dang") or pub.get("status") in ("published", "partial")):
        ly_do.insert(0, "Video này đã có bản dài khác đã đăng" + (f" ({bd['link']})" if bd.get("link") else "") + ": bản này là bản dựng lại, đăng sẽ thành "
                        "bài TRÙNG. Xoá bản này, hoặc duyệt tay nếu thật sự muốn đăng thêm")
    if mat_file:
        ly_do.insert(0, "Thành phẩm không còn file video trong Kho")
    if p.get("excluded") or p.get("archived"):
        ly_do.insert(0, "Thành phẩm đã bị loại bỏ hoặc dọn dẹp")
    return {"id": p["id"], "tieu_de": p.get("title") or "", "mat_file": mat_file, "da_hoan_thanh": bool(p.get("completed")),
            "phu": kho.kieu_phu(p), "thoi_luong": p.get("duration"),                   # thành phẩm phụ (shorts | fb_ngan) và độ dài, để phân biệt các bản trùng tên
            "rong": p.get("width"), "cao": p.get("height"),                              # độ phân giải của file thành phẩm (đo bằng ffprobe khi lưu)
            "duyet_tay": duyet, "san_sang": not ly_do, "ly_do": ly_do, "tao_luc": p.get("added_at") or ""}


def _anh_bia_studio(p: dict) -> dict | None:
    """Ảnh bìa tầng Studio đặt cho thành phẩm (`tang_studio.anh_bia_khi_dang`). Chỉ để xem: lỗi thì None, không được làm hỏng trang Kết quả video."""
    from backend.tang.services import tang_studio                 # nhập muộn: tang_studio nhập san_sang
    try:
        return tang_studio.anh_bia_khi_dang(p)
    except Exception:
        log.exception("Không đọc được ảnh bìa khi đăng của thành phẩm %s", p.get("id"))
        return None


def danh_gia(ma: str) -> dict | None:
    """Chi tiết cho trang Kết quả video: video gốc, các bước, các thành phẩm (mỗi cái kèm quyết định vào hàng chờ và ảnh bìa khi đăng). None nếu không có mục."""
    nguon, sp = _nguon_va_thanh_pham(ma)
    if not nguon:
        return None
    muc = kho.get_item(ma) or {}
    tat_ca = sp if not muc.get("product") else _nguon_va_thanh_pham(nguon["id"])[1]
    dg = danh_gia_nguon(nguon, (muc.get("product") or {}).get("workflow") if muc.get("product") else None,   # mở từ một thành phẩm thì theo quy trình đã làm ra nó
                        san_pham=tat_ca)
    return {"ma": nguon["id"], "tieu_de": nguon.get("title") or "", "nen_tang": nguon.get("platform") or "", "kenh": nguon.get("channel") or "",
            "thoi_luong": nguon.get("duration"), "rong": nguon.get("width"), "cao": nguon.get("height"), "flow": (nguon.get("flow") or {}).get("status"), "flow_loi": (nguon.get("flow") or {}).get("error"),
            "flow_luc": (nguon.get("flow") or {}).get("at"), **dg,
            "da_don": nguon.get("archived") if isinstance(nguon.get("archived"), dict) else None,
            "thanh_pham": [{**_thanh_pham(p, dg["ly_do"], dg["ban_dai_da_dang"]), "anh_bia": _anh_bia_studio(p)} for p in sorted(sp, key=lambda x: x.get("added_at") or "", reverse=True)]}


def kiem_tra(ma_thanh_pham: str) -> tuple[bool, list]:
    """Cổng: (được vào hàng chờ Studio?, lý do nếu không)."""
    muc = kho.get_item(ma_thanh_pham)
    if not muc:
        return False, ["Không tìm thấy video trong Kho"]
    if not muc.get("product"):
        return False, ["Chỉ thành phẩm (video đã xử lý xong) mới vào hàng chờ Studio"]
    nguon, _ = _nguon_va_thanh_pham(ma_thanh_pham)
    if not nguon:
        tp = _thanh_pham(muc, ["Không còn video gốc của thành phẩm này trong Kho"])
        return tp["san_sang"], tp["ly_do"]
    dg = danh_gia_nguon(nguon, (muc.get("product") or {}).get("workflow"), chi_tiet=False, san_pham=_nguon_va_thanh_pham(nguon["id"])[1])
    tp = _thanh_pham(muc, dg["ly_do"], dg["ban_dai_da_dang"])
    return tp["san_sang"], tp["ly_do"]


def buoc_chan(ma_thanh_pham: str) -> dict:
    """Các bước của video gốc đang chặn một thành phẩm vào hàng chờ Studio, để Tổng quan GOM các thành phẩm kẹt theo nguyên nhân (26/11/2026):
    {"nguon": mã video gốc | None, "buoc": [{key, label, state, error, at}]} theo thứ tự quy trình. Rỗng khi không biết quy trình, mất video gốc hay thành phẩm
    đã duyệt tay (lý do khác: Tổng quan để nguyên từng dòng)."""
    muc = kho.get_item(ma_thanh_pham)
    if not muc or not muc.get("product") or isinstance(muc.get("studio_duyet"), dict):
        return {"nguon": None, "buoc": []}
    nguon, _ = _nguon_va_thanh_pham(ma_thanh_pham)
    if not nguon:
        return {"nguon": None, "buoc": []}
    opts, _ten = _tuy_chon(nguon, (muc.get("product") or {}).get("workflow"), None)
    if opts is None or ban_dai_da_dang(nguon, _nguon_va_thanh_pham(nguon["id"])[1]):   # bản dài đã đăng: bước của video không còn chặn
        return {"nguon": nguon["id"], "buoc": []}
    return {"nguon": nguon["id"], "buoc": [{"key": b["key"], "label": b["label"], "state": b["state"], "error": b.get("error"), "at": b.get("at")}
                                           for b in chuan.describe(nguon, opts) if b["state"] not in (chuan.OFF, chuan.DONE) and b["key"] not in BO_QUA]}


def yeu_cau(ma_thanh_pham: str) -> None:
    """Ném 409 nếu thành phẩm chưa đủ điều kiện vào hàng chờ Studio."""
    ok, ly_do = kiem_tra(ma_thanh_pham)
    if not ok:
        raise HTTPException(409, "Chưa đủ điều kiện vào hàng chờ Studio: " + "; ".join(ly_do[:3]) + ("..." if len(ly_do) > 3 else "") + ". Xem ở trang Kết quả video.")


def duyet_tay(ma_thanh_pham: str, bat: bool, ghi_chu: str = "") -> dict:
    """Ghi dấu (hoặc bỏ dấu) duyệt thủ công của một thành phẩm."""
    muc = kho.get_item(ma_thanh_pham)
    if not muc or not muc.get("product"):
        raise HTTPException(404, "Không tìm thấy thành phẩm trong Kho")
    if not kho.set_studio_duyet(ma_thanh_pham, bat, ghi_chu):
        raise HTTPException(409, "Không đặt được dấu duyệt thủ công")
    return {"ok": True, "duyet": bat}


# ---------------------------------------------------------------- danh sách tổng quan
LOI_NGAN_TOI_DA = 200                       # lỗi trên một dòng danh sách chỉ cần đủ để biết nguyên nhân; đủ chữ xem ở trang chi tiết


def _ngan(chu: str | None) -> str | None:
    chu = " ".join(str(chu or "").split())
    return (chu[:LOI_NGAN_TOI_DA - 1] + "…") if len(chu) > LOI_NGAN_TOI_DA else (chu or None)


def buoc_ket(nhom: list, flow: str | None, flow_loi: str | None) -> dict | None:
    """Bước (nhóm hiển thị) mà video đang đứng ở đó, để danh sách Kết quả video nói được "kẹt ở đâu, vì sao" mà không phải mở chi tiết (27/11/2026):
    bước đang chạy (kèm tiến độ trực tiếp) → bước lỗi → bước đầu tiên chưa xong. Quy trình báo lỗi mà không bước nào lỗi (lỗi trước khi vào bước) thì trả lỗi
    của quy trình. Mọi bước đã xong thì None. {key, label, state, error, tien_do, phan_tram}."""
    def ra(g: dict) -> dict:
        return {"key": g.get("key"), "label": g.get("label") or "", "state": g.get("state"), "error": _ngan(g.get("error")),
                "tien_do": _ngan(g.get("tien_do")), "phan_tram": g.get("phan_tram")}
    for trang_thai in (chuan.RUNNING, chuan.FAILED):
        g = next((x for x in nhom if x.get("state") == trang_thai), None)
        if g:
            return ra(g)
    if flow == "error" and flow_loi:
        return {"key": None, "label": "Quy trình", "state": chuan.FAILED, "error": _ngan(flow_loi), "tien_do": None, "phan_tram": None}
    g = next((x for x in nhom if x.get("state") != chuan.DONE), None)
    return ra(g) if g else None


def _ten_quy_trinh_hien_co() -> set | None:
    """Tên (đã chuẩn hoá) của các quy trình đang có, đọc một lần cho cả danh sách; None khi không đọc được (giao diện coi như không biết, không làm mờ)."""
    from backend.tu_dong_hoa.services import quy_trinh
    try:
        return {_chuan(w["name"]) for w in quy_trinh.lich_cac_quy_trinh() if _chuan(w["name"])}
    except Exception:
        return None


def tom_tat() -> list:
    """Mỗi dòng một video gốc đã/đang xử lý: tiến độ các bước, lỗi, và nhóm để lọc. Mới nhất trước, tối đa GIOI_HAN_DANH_SACH.
    `quy_trinh_hien_co` (29/11/2026, người dùng: "sort theo các quy trình chưa xoá hiện tại, còn các quy trình xoá rồi thì làm tối màu đi"): tên quy trình ghi
    trên video có trùng tên một quy trình ĐANG CÓ không (so ĐÚNG tên, không đoán như `_tim_quy_trinh`: tên cũ của quy trình đã đổi tên cũng tính là không còn);
    None khi video không rõ quy trình hoặc không đọc được danh sách quy trình."""
    muc = kho.list_items()
    hien_co = _ten_quy_trinh_hien_co()
    theo_nguon: dict = {}
    for p in muc:
        sid = (p.get("product") or {}).get("source_id")
        if sid:
            theo_nguon.setdefault(sid, []).append(p)
    ra = []
    nho: dict = {}                                               # tra quy trình một lần cho mỗi tên / mã, dùng chung cho cả danh sách
    for n in muc:
        if n.get("product") or not n.get("flow") or n.get("excluded"):
            continue
        dg = danh_gia_nguon(n, nho=nho, chi_tiet=False, san_pham=theo_nguon.get(n["id"], []))
        sp = [_thanh_pham(p, dg["ly_do"], dg["ban_dai_da_dang"]) for p in theo_nguon.get(n["id"], [])]
        flow = (n.get("flow") or {}).get("status")
        con_cho = [t for t in sp if t["san_sang"] and not t["da_hoan_thanh"]]
        if n.get("completed") or (n.get("archived") and not sp):
            nhom = "da_dang"                                     # đã Hoàn thành hoặc đã dọn thành phẩm có chủ ý: không còn gì để kiểm cho Studio
        elif flow == "running" or flow == "paused":
            nhom = "dang_xu_ly"
        elif dg["loi"]:
            nhom = "loi"
        elif sp and all(t["da_hoan_thanh"] for t in sp):
            nhom = "da_dang"
        elif con_cho:
            nhom = "san_sang"
        elif not dg["ly_do"] and not sp:
            nhom = "chua_co_tp"                                  # đủ các bước nhưng không có thành phẩm trong Kho (chưa lưu, đã xoá hoặc đã dọn)
        else:
            nhom = "thieu"
        ra.append({"ma": n["id"], "tieu_de": n.get("title") or "", "nen_tang": n.get("platform") or "", "kenh": n.get("channel") or "",
                   "quy_trinh": dg["quy_trinh"], "quy_trinh_hien_co": (_chuan(dg["quy_trinh"]) in hien_co) if dg["quy_trinh"] and hien_co is not None else None,
                   "flow": flow, "tong": dg["tong"], "xong": dg["xong"], "loi": dg["loi"], "thieu": dg["thieu"],
                   "nhom_tong": dg["nhom_tong"], "nhom_xong": dg["nhom_xong"],
                   "so_thanh_pham": len(sp), "so_san_sang": len(con_cho), "thanh_pham": [{"id": t["id"], "san_sang": t["san_sang"], "da_hoan_thanh": t["da_hoan_thanh"]} for t in sp], "nhom": nhom, "luc": (n.get("flow") or {}).get("at") or n.get("added_at") or "",
                   # cho danh sách: ảnh bìa (`/api/library/{ma}/thumb`), thời lượng, độ phân giải, tổng thời gian máy, và bước đang đứng (video đã đăng thì không cần)
                   "anh_bia": bool(n.get("thumb_rel")), "thoi_luong": n.get("duration"), "rong": n.get("width"), "cao": n.get("height"), "tong_giay": dg["tong_giay"],
                   "buoc": None if nhom == "da_dang" else buoc_ket(dg["nhom"], flow, (n.get("flow") or {}).get("error"))})
    ra.sort(key=lambda r: r["luc"], reverse=True)
    return ra[:GIOI_HAN_DANH_SACH]
