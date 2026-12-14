"""Chuẩn bị trước cho các phim đứng đầu hàng (14/12/2026, người dùng: "cần 1 lớp điều phối ... tránh thời gian máy rảnh thì lớp này sẽ bóc video quăng vào
hàng đợi xử lý 1 công đoạn cũng được, ... khi đến video đó lồng tiếng thì sẽ nhẹ nhàng và nhanh hơn").

Quy trình vẫn chạy MỘT video một lúc. Lớp này làm trước từng công đoạn của `so_phim` video kế tiếp rồi bỏ kết quả vào đúng bộ nhớ đệm cạnh video mà lần chạy
thật sẽ đọc; lần chạy thật không biết gì về nó, chỉ thấy phần lớn việc đã có sẵn. Hai mức:
- `doc` (máy RẢNH): lời gốc, tên, dịch, cảm xúc, dò chữ trên hình, đọc giọng. Dừng trước bước ghép tiếng / dựng video.
- `mang` (máy đang đọc giọng hay dựng phim khác): chỉ việc chờ mạng (tên, dịch, cảm xúc), và chỉ khi phim đó ĐÃ có lời gốc (lấy lời gốc có thể đọc chữ trên
  hình, ăn CPU của phim chính).

Phim chính luôn được ưu tiên: luồng canh xét lại mỗi `NHIP_CANH` giây, máy có việc là nhường ngay; mọi đơn vị đã làm xong (lô dịch, lượt đọc, kết quả dò) đã
lưu nên lần sau làm tiếp. Không đụng `flow`, sổ tác vụ hay công đoạn của video: video vẫn là "chưa xử lý".

Chạy đúng hàm của lần chạy thật (`quy_trinh._build_request`, `long_tieng._run_dub_job`) để khoá bộ nhớ đệm trùng nhau; đừng viết đường dịch / đọc riêng ở đây.
Cấu hình và sổ: `data/chuan_bi_truoc.json`. `CHUAN_BI_TRUOC=0` tắt luồng; `CHUAN_BI_O_DIA_GB` (mặc định 2) là mức ổ đĩa tối thiểu, thấp hơn mức 5 GB của bước
dựng vì một phim chỉ thêm khoảng vài trăm MB: lúc ổ không đủ để dựng thì vẫn chuẩn bị được."""

import hashlib
import json
import logging
import os
import shutil
import threading
import time

from backend.database.luu_tru import doc_json, ghi_json, tao_ma_moi
from backend.giong_noi.services import long_tieng
from backend.kho_video.services import kho as lib
from backend.shared.constants.cau_hinh import CO_BIEN_TAP, THU_MUC_BIEN_TAP, THU_MUC_DU_LIEU
from backend.shared.tac_vu import co_so_tac_vu
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions

log = logging.getLogger(__name__)

FILE = THU_MUC_DU_LIEU / "chuan_bi_truoc.json"
O_DIA_TOI_THIEU = lib._gb_moi_truong("CHUAN_BI_O_DIA_GB", 2)
SO_PHIM_TOI_DA = 5
MAC_DINH = {"bat": True, "so_phim": 2}
CHO_KHOI_DONG = 120             # giây sau khi server mở mới bắt đầu (nhường các bước khởi động)
NHIP = 30                       # giây giữa hai lần tìm việc
NHIP_CANH = 3                   # giây giữa hai lần xét lại "còn được làm không" trong lúc đang làm
RANH_TOI_THIEU = 60             # máy phải rảnh liền chừng này giây mới coi là rảnh thật (giữa hai video / hai lượt có vài giây trống)
THU_LAI_SAU = 1800              # lỗi lần n thì chờ n x chừng này giây
LOI_TOI_DA = 3                  # quá số lần này thì thôi, để lần chạy thật báo lỗi cho người dùng
GIU_SO = 14 * 86400             # mục trong sổ cũ hơn thì bỏ
MANG, DOC = long_tieng.CHUAN_BI_MANG, long_tieng.CHUAN_BI_DOC
_BAC = {None: 0, MANG: 1, DOC: 2}

_khoa = threading.RLock()
_dang: dict | None = None       # việc đang làm: {id, title, muc, stage, percent, bat_dau, huy, run, job, xong (Event)}
_tat = threading.Event()        # server đang tắt
_ranh_tu: float | None = None
_ly_do = ""                     # câu cho giao diện: vì sao lúc này không làm gì


# ---------------------------------------------------------------- cấu hình và sổ
def _doc() -> dict:
    try:
        with _khoa:                                              # Windows không cho thay file đang được luồng khác mở đọc: đọc và ghi không được chồng nhau
            d = doc_json(FILE, "sổ chuẩn bị trước")
    except Exception:
        d = None                                                 # sổ hỏng chỉ làm mất dấu "đã chuẩn bị": kết quả thật nằm cạnh video
    d = d if isinstance(d, dict) else {}
    return {**MAC_DINH, **d, "phim": d.get("phim") if isinstance(d.get("phim"), dict) else {}}


def _ghi_phim(item_id: str, **kw) -> None:
    with _khoa:
        d = _doc()
        moc = time.time() - GIU_SO
        d["phim"] = {k: v for k, v in d["phim"].items() if (v.get("luc") or 0) > moc}
        d["phim"][item_id] = {**kw, "luc": time.time()}
        ghi_json(FILE, d, "sổ chuẩn bị trước")


def dat(bat: bool | None = None, so_phim: int | None = None) -> dict:
    with _khoa:
        d = _doc()
        if bat is not None:
            d["bat"] = bool(bat)
        if so_phim is not None:
            d["so_phim"] = max(1, min(SO_PHIM_TOI_DA, int(so_phim)))
        ghi_json(FILE, d, "sổ chuẩn bị trước")
    if not d["bat"]:
        nhuong()
    return trang_thai()


# ---------------------------------------------------------------- máy đang thế nào
def _da_qua_phan_mang(job: dict) -> bool:
    """Tác vụ lồng tiếng đã xong phần chờ mạng (dịch, gắn cảm xúc), từ đây chỉ còn CPU: làm việc mạng cho phim khác không tranh lượt AI với nó.
    Bước `lang:*` tới 15% là lúc bắt đầu đọc giọng (xem `long_tieng._work`)."""
    buoc = job.get("steps") or []
    lang = [b for b in buoc if str(b.get("key") or "").startswith("lang:")]
    if not lang or any(b.get("status") != "done" and (b.get("percent") or 0) < 15 for b in lang):
        return False
    return not any(b.get("key") == "emotion" and b.get("status") in ("pending", "running") for b in buoc)


def may() -> str:
    """"ranh" | "mang" (bận nhưng phần chờ mạng đã xong) | "ban". Chỉ kể quy trình và tác vụ: tải video hay đăng bài chủ yếu chờ mạng, kể cả hai thì có kênh
    tải vài giờ là không bao giờ được coi là rảnh."""
    from backend.he_thong.services import nap_lai
    from backend.tu_dong_hoa.services import quy_trinh
    with co_so_tac_vu._khoa_bien_tap:
        viec = [t for t in co_so_tac_vu._cac_tac_vu.values() if t.get("status") in ("queued", "running")]
    if not viec and not nap_lai._quy_trinh():
        return "ranh"
    with quy_trinh._lock:
        run = quy_trinh._runs.get(quy_trinh._active) if quy_trinh._active else None
        chuan_bi = any(m.get("status") == "preparing" for m in (run or {}).get("items") or [])
    if viec and not chuan_bi and all(t.get("kind") == "dub" and _da_qua_phan_mang(t) for t in viec):
        return "mang"
    return "ban"


def _muc_lam_duoc() -> str | None:
    """Mức việc được BẮT ĐẦU lúc này (`doc` | `mang` | None); None thì `_ly_do` nói vì sao."""
    global _ranh_tu, _ly_do
    if not _doc()["bat"]:
        _ly_do = "Đang tắt."
        return None
    thieu = lib.thieu_cho(O_DIA_TOI_THIEU)
    if thieu:
        _ly_do = f"{thieu} nên chưa chuẩn bị trước."
        return None
    m = may()
    if m != "ranh":
        _ranh_tu = None
        if m == "mang":
            return MANG
        _ly_do = "Máy đang lấy lời hoặc dịch cho phim khác, chờ tới bước đọc giọng rồi làm tiếp."
        return None
    _ranh_tu = _ranh_tu or time.time()
    if time.time() - _ranh_tu < RANH_TOI_THIEU:
        _ly_do = "Máy vừa rảnh, chờ thêm chút để chắc không có lượt mới."
        return None
    return DOC


def _con_duoc_lam(muc: str) -> bool:
    if _tat.is_set() or not _doc()["bat"] or lib.thieu_cho(O_DIA_TOI_THIEU):
        return False
    m = may()
    return m == "ranh" or (m == "mang" and muc == MANG)


# ---------------------------------------------------------------- phim nào
def _khoa_phim(item: dict, opts: WorkflowOptions) -> str:
    """Đổi bất kỳ tuỳ chọn nào hay file video thì chuẩn bị lại; phần không đổi vẫn lấy từ bộ nhớ đệm nên làm lại gần như không tốn gì."""
    from backend.tu_dong_hoa.services import quy_trinh
    du = {"o": quy_trinh.effective_options(item, opts).model_dump(mode="json"), "f": [item.get("size"), item.get("rel"), item.get("audio_rel")],
          "n": [item.get("title"), item.get("src_lang")]}
    return hashlib.sha1(json.dumps(du, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def _hop_le(item: dict, pub: dict, opts: WorkflowOptions, pm: dict) -> bool:
    from backend.dung_video.services import chia_video_dai
    from backend.tu_dong_hoa.services import quy_trinh
    flow = pub.get("flow")
    if opts.mode == "original" or not quy_trinh._eligible(flow) or (flow or {}).get("status") == "paused":
        return False                                             # tạm dừng vì server khởi động lại: tác vụ cũ đã giữ phần đã làm, lần chạy thật làm tiếp nó
    if quy_trinh._ban_dai_da_dang(pm.get(item["id"]) or []):
        return False
    if opts.split_over_min and not item.get("part_of") and \
            chia_video_dai.so_phan(float(item.get("duration") or 0), opts.split_over_min, opts.split_part_min) >= 2:
        return False                                             # sẽ bị chia thành nhiều phần: mỗi phần là một mục Kho mới, chuẩn bị cho bản gốc là phí
    return True


def ung_vien(toi_da: int) -> list:
    """[(mục Kho, tuỳ chọn, tên quy trình)] theo thứ tự SẼ chạy: video còn chờ của lượt đang chạy → các lượt đang chờ → video mà việc lịch sẽ lấy. Không
    qua `_cat_theo_gioi_han_kho`: ổ sắp đầy hay thành phẩm đang tồn chỉ chặn bước dựng, đó lại đúng là lúc máy rảnh để chuẩn bị."""
    from backend.tu_dong_hoa.services import quy_trinh as qt
    snap = qt._snapshot()
    theo_ma, pm = {i["id"]: (i, pub) for i, pub in snap}, qt._product_map()
    with qt._lock:
        wfs = {w.get("id"): json.loads(json.dumps(w)) for w in qt._load()}
        active = qt._active
        dang = [m["id"] for m in (qt._runs.get(active) or {}).get("items") or [] if m.get("status") == "queued" and not m.get("finishing")] if active else []
        cho = [(m["wf_id"], m.get("only_ids")) for m in qt._doc_hang_cho()]
    hang = [(active, x) for x in dang]
    tu_chay = qt.hang_tu_chay(snap)

    def luot(h: dict) -> int:
        """Video này được lấy ở lượt thứ mấy của quy trình (0 = lượt tới): quy trình mỗi lượt 1 video mà có 20 video chờ thì video thứ hai của nó còn lâu
        mới chạy, sau video đầu của các quy trình khác."""
        return h.get("vi_tri", 0) // max(1, h.get("limit") or 1)
    thu_tu = sorted(tu_chay.items(), key=lambda kv: (luot(kv[1]), kv[1].get("next_run") or float("inf"), kv[1].get("vi_tri", 0)))
    for wf_id, chi in cho:
        hang += [(wf_id, x) for x in (chi or [ma for ma, h in thu_tu if h.get("wf_id") == wf_id and luot(h) == 0])]
    hang += [(h.get("wf_id"), ma) for ma, h in thu_tu if h.get("lich")]
    ra, da = [], set()
    for wf_id, ma in hang:
        wf = wfs.get(wf_id)
        if ma in da or ma not in theo_ma or wf is None or wf.get("tam_dung"):
            continue
        da.add(ma)
        item, pub = theo_ma[ma]
        try:
            opts = WorkflowOptions(**(wf.get("options") or {}))
            if not _hop_le(item, pub, opts, pm):
                continue
        except Exception:
            continue
        ra.append((item, opts, wf.get("name") or ""))
        if len(ra) >= toi_da:
            break
    return ra


def _chon(muc: str) -> tuple | None:
    """Phim đầu tiên còn việc ở mức `muc`. Phim lỗi vẫn chiếm chỗ của nó: không lấn sang phim thứ ba, thứ tư chỉ vì hai phim đầu đang hỏng."""
    global _ly_do
    d = _doc()
    ds = ung_vien(int(d["so_phim"]))
    if not ds:
        _ly_do = "Không có phim nào đang chờ xử lý."
        return None
    thieu_loi = loi = 0
    for item, opts, ten in ds:
        khoa, cu = _khoa_phim(item, opts), d["phim"].get(item["id"]) or {}
        cu = cu if cu.get("khoa") == khoa else {}
        if _BAC.get(cu.get("muc"), 0) >= _BAC[muc]:
            continue
        if cu.get("so_loi") and (cu["so_loi"] >= LOI_TOI_DA or time.time() < (cu.get("thu_lai") or 0)):
            loi += 1
            continue
        if muc == MANG and not lib.get_cues(item["id"]):
            thieu_loi += 1
            continue
        return item, opts, ten, khoa, cu
    _ly_do = (f"{loi} phim chuẩn bị lỗi, chờ thử lại." if loi else "Phim kế tiếp chưa có lời gốc, chờ máy rảnh để lấy." if thieu_loi else
              f"{len(ds)} phim kế tiếp đã chuẩn bị xong" + ("." if muc == DOC else " phần dịch, chờ máy rảnh để đọc giọng."))
    return None


# ---------------------------------------------------------------- làm
def _giet(proc) -> None:
    try:
        if proc is not None and proc.poll() is None:
            proc.terminate()
    except Exception:
        pass


def _dat_huy(viec: dict) -> None:
    """Đặt cờ huỷ ở MỌI chỗ việc chuẩn bị có thể đang đứng và dừng tiến trình con (cùng cách `quy_trinh.cancel_run`)."""
    viec["huy"] = True
    viec["run"]["cancel"] = True
    for j in (viec["run"].get("pre_job"), viec.get("job")):
        if j is not None:
            j["cancel"] = True
            _giet(j.get("proc"))


def nhuong(item_id: str | None = None, cho: float = 0, huy=None) -> None:
    """Dừng việc chuẩn bị đang làm (nếu có). `item_id`: sắp xử lý THẬT video này; nếu đang chuẩn bị đúng nó thì chờ tối đa `cho` giây cho nó dừng hẳn, để hai
    bên không cùng ghi một bộ nhớ đệm (lượt dịch đang gửi dở không cắt được, phải đợi AI trả lời, kết quả vẫn được lưu và dùng lại). `huy()` đúng thì thôi chờ."""
    with _khoa:
        viec = _dang
    if viec is None:
        return
    _dat_huy(viec)
    han = time.time() + cho
    while item_id is not None and item_id == viec["id"] and time.time() < han and not (huy and huy()):
        if viec["xong"].wait(0.5):
            return
        _dat_huy(viec)                                           # tác vụ con có thể vừa được tạo sau lần đặt cờ trước


def _lam(viec: dict, opts: WorkflowOptions) -> None:
    """Chạy các công đoạn của một phim tới mức `viec["muc"]`; ném lỗi khi hỏng hoặc bị huỷ."""
    from backend.tu_dong_hoa.services import quy_trinh
    item = lib.get_item(viec["id"])
    if not item or not quy_trinh._eligible(lib.public_item(item)["flow"]):     # đọc lại SAU khi đã ghi `_dang`: lần chạy thật vừa nhận video này thì thôi
        viec["huy"] = True
        return
    cut = quy_trinh._loi_file_cut(item)
    if cut:
        raise RuntimeError(cut)
    req, info = quy_trinh._build_request(item, opts, viec["run"], buoc_truoc={"steps": [], "bao": lambda chu: viec.__setitem__("stage", chu)})
    if viec["huy"]:
        return
    req.emotion = True                                           # như `create_dub_job`
    ma = tao_ma_moi()
    thu_muc = THU_MUC_BIEN_TAP / "tmp" / ma
    thu_muc.mkdir(parents=True, exist_ok=True)
    job = {"id": ma, "kind": "dub", "status": "queued", "percent": 0.0, "stage": None, "error": None, "created": time.time(), "name": req.name,
           "dir": thu_muc, "chuan_bi": viec["muc"], "meta": info, "resume": {"req": req.model_dump(exclude={"video", "audio", "cues", "meta"})}}
    viec["job"] = job
    if viec["huy"]:
        return
    try:
        long_tieng.chuan_bi_truoc(job, req)
    finally:
        shutil.rmtree(thu_muc, ignore_errors=True)
    if job["status"] != "done" and not viec["huy"]:
        raise RuntimeError(job.get("error") or "Không chuẩn bị được")


def _chay(viec: dict, opts: WorkflowOptions, khoa: str, cu: dict) -> None:
    """Luồng của một việc chuẩn bị: làm rồi ghi sổ. Bị nhường thì không ghi gì (lần sau làm tiếp từ phần đã lưu)."""
    global _dang
    from backend.tu_dong_hoa.services import quy_trinh

    def khoa_moi() -> str:
        """Khoá tính lại theo mục Kho LÚC XONG: chính việc chuẩn bị có thể ghi thêm thông số vào mục, dùng khoá lúc đầu thì lượt sau thấy khác và làm mãi."""
        item = lib.get_item(viec["id"])
        return _khoa_phim(item, opts) if item else khoa
    try:
        _lam(viec, opts)
        if not viec["huy"]:
            _ghi_phim(viec["id"], khoa=khoa_moi(), muc=viec["muc"], title=viec["title"])
    except Exception as e:
        if not viec["huy"]:
            n = int(cu.get("so_loi") or 0) + 1
            loi = quy_trinh._error_text(e)[:200] or "Lỗi không rõ"
            log.warning("Chuẩn bị trước «%s» lỗi lần %s: %s", viec["title"][:60], n, loi)
            try:
                _ghi_phim(viec["id"], khoa=khoa_moi(), muc=cu.get("muc"), title=viec["title"], loi=loi, so_loi=n, thu_lai=time.time() + THU_LAI_SAU * n)
            except Exception:
                log.exception("Không ghi được sổ chuẩn bị trước")
    finally:
        with _khoa:
            _dang = None
        viec["xong"].set()


def mot_luot() -> bool:
    """Tìm một việc và làm tới khi xong hoặc phải nhường. Trả True khi có làm gì đó (gọi lại ngay được)."""
    global _dang
    muc = _muc_lam_duoc()
    chon = _chon(muc) if muc else None
    if not chon:
        return False
    item, opts, _ten, khoa, cu = chon
    viec = {"id": item["id"], "title": item.get("title") or "", "muc": muc, "stage": "", "bat_dau": time.time(), "huy": False,
            "run": {"cancel": False}, "job": None, "xong": threading.Event()}
    with _khoa:
        _dang = viec
    threading.Thread(target=_chay, args=(viec, opts, khoa, cu), daemon=True, name="chuan-bi-truoc-viec").start()
    while not viec["xong"].wait(NHIP_CANH):
        try:
            if viec["huy"] or not _con_duoc_lam(muc):
                _dat_huy(viec)
        except Exception:
            _dat_huy(viec)                                       # không biết máy thế nào thì nhường
    return not viec["huy"]


def trang_thai() -> dict:
    """Cho giao diện: công tắc, đang làm gì, vì sao không làm, và các phim đứng đầu hàng đã chuẩn bị tới đâu."""
    from backend.tu_dong_hoa.services import quy_trinh
    with _khoa:
        d, v = _doc(), _dang
    job = (v or {}).get("job") or {}
    try:
        phim = []
        for item, opts, ten in ung_vien(int(d["so_phim"])):
            cu = d["phim"].get(item["id"]) or {}
            cu = cu if cu.get("khoa") == _khoa_phim(item, opts) else {}
            phim.append({"id": item["id"], "title": item.get("title") or "", "quy_trinh": ten, "muc": cu.get("muc"), "loi": cu.get("loi"), "so_loi": cu.get("so_loi") or 0})
    except Exception as e:
        log.warning("Không liệt kê được phim chuẩn bị trước: %s", quy_trinh._error_text(e)[:200])
        phim = []
    return {"bat": bool(d["bat"]), "so_phim": int(d["so_phim"]), "so_phim_toi_da": SO_PHIM_TOI_DA,
            "dang": {"id": v["id"], "title": v["title"], "muc": v["muc"], "stage": job.get("stage") or v["stage"], "percent": job.get("percent"),
                     "bat_dau": v["bat_dau"], "dang_dung": bool(v["huy"])} if v else None,
            "ly_do": "" if v else _ly_do, "phim": phim}


# ---------------------------------------------------------------- luồng nền
def _vong_lap() -> None:
    if _tat.wait(CHO_KHOI_DONG):
        return
    while not _tat.is_set():
        tiep = False
        try:
            tiep = mot_luot()
        except Exception:
            log.exception("Lớp chuẩn bị trước gặp lỗi")
        if _tat.wait(1 if tiep else NHIP):
            return


def start() -> None:
    if os.environ.get("CHUAN_BI_TRUOC") == "0" or not CO_BIEN_TAP:
        return
    _tat.clear()
    threading.Thread(target=_vong_lap, daemon=True, name="chuan-bi-truoc").start()


def dung(cho: float = 15) -> None:
    """Tắt server: dừng việc đang làm, chờ ngắn (bộ canh giết server sau 45 giây; phần đã lưu không mất)."""
    _tat.set()
    with _khoa:
        viec = _dang
    if viec is not None:
        nhuong(viec["id"], cho=cho)
