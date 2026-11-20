"""Bộ lịch việc DÙNG CHUNG cho 3 tầng của AutoReup: `luu_tru` (kho video), `xu_ly` (dựng video), `studio` (đăng thành phẩm).

Mỗi tầng có danh sách việc lịch RIÊNG và một luồng hẹn giờ RIÊNG (tầng này chậm/lỗi không chặn tầng kia). Một "việc" = một loại việc đã
đăng ký (`dang_ky`) + tham số + lịch (mỗi N giờ hoặc hằng ngày lúc HH:MM). Việc và lịch sử chạy là bản ghi có quan hệ, cần lọc theo tầng /
giờ chạy kế tiếp nên lưu bằng SQLite (`data/lich_tang.db`, đổi bằng LICH_TANG_DB), không đồng bộ Firebase (file này không có bí mật; sao
lưu bằng cách chép file). Truy cập bằng SQLModel (THÍ ĐIỂM 14/11/2026, chỉ DB này): mô hình bảng ở `database/models/lich_tang.py`, mỗi khối
`with phien()` là một phiên trên một kết nối ngắn, COMMIT khi xong (xem `database/csdl_lich_tang.py`). Hàm ở đây vẫn trả dict như trước.

Quy ước: hàm xử lý `ham(tham_so) -> dict | str | None` chạy trong luồng của tầng; ném `HTTPException`/`Exception` thì lần chạy ghi lỗi. Hàm
chỉ XẾP HÀNG việc dài (việc đăng của tầng Studio: bộ đăng chạy riêng và ghi dấu `publish`) thì "xong" nghĩa là đã xếp hàng. Việc của tầng Lưu trữ và Xử lý CHỜ
việc nền (lấy video, quy trình) xong rồi mới trả (`tang/services/cho_xong.py`), nên lần chạy ghi kết quả thật và lỗi nền thành lần chạy lỗi; lần chạy còn "chay"
lúc server khởi động bị đóng bằng lỗi (`don_dep_khoi_dong`).
Mỗi tầng một lúc chỉ chạy một việc (khoá theo tầng); bấm Chạy khi tầng đang bận thì việc XẾP HÀNG (`chay_ngay`, `_cho`) và chạy trước lượt hẹn giờ. Việc đăng công khai KHÔNG có sẵn: người dùng phải tự tạo việc và chọn nơi đăng."""

from datetime import datetime, timedelta
import json
import logging
import os
import threading
import time

from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert as chen_sqlite
from sqlmodel import col, func, select

from backend.database.csdl_lich_tang import phien
from backend.database.luu_tru import tao_ma_moi
from backend.database.models.lich_tang import LanChay, Meta, Viec

log = logging.getLogger("autoreup.tang")

TANG = ("luu_tru", "xu_ly", "studio")
CHE_DO = ("khoang", "hang_ngay")
TICK_GIAY = 20
LICH_SU_TOI_DA = 50          # số lần chạy giữ lại cho mỗi việc
VIEC_TOI_DA_MOI_TANG = 30

NHIP_CHO = 1.0               # giây giữa hai lần việc chạy tay đang chờ hỏi đã tới lượt chưa

_dang_ky: dict[tuple[str, str], dict] = {}
_khoa_tang = {t: threading.Lock() for t in TANG}      # mỗi tầng một lúc một việc
_cho: dict[str, list[str]] = {t: [] for t in TANG}    # hàng đợi chạy tay của từng tầng (mã việc, đầu danh sách chạy trước); chỉ trong bộ nhớ
_cho_lock = threading.Lock()                          # chỉ giữ ngắn, không bao giờ chờ khoá tầng khi đang giữ nó
_da_bat: set[str] = set()
_bat_lock = threading.Lock()


def _ra(ban_ghi) -> dict:
    """Bản ghi (Viec, LanChay) -> dict theo đúng thứ tự cột khai báo (`model_dump()` của bản ghi nạp từ DB không giữ thứ tự)."""
    return {ten: getattr(ban_ghi, ten) for ten in type(ban_ghi).model_fields}


# ---------------------------------------------------------------- đăng ký loại việc
def dang_ky(tang: str, loai: str, ham, mo_ta: str, kiem_tra=None, tham_so_mau: dict | None = None) -> None:
    """Đăng ký một loại việc cho tầng. `kiem_tra(tham_so) -> tham_so sạch` ném HTTPException 422 khi tham số sai (gọi lúc tạo/sửa việc)."""
    if tang not in TANG:
        raise ValueError(f"tầng không có: {tang}")
    _dang_ky[(tang, loai)] = {"ham": ham, "mo_ta": mo_ta, "kiem_tra": kiem_tra, "tham_so_mau": tham_so_mau or {}}


def cac_loai(tang: str) -> list[dict]:
    return [{"loai": loai, "mo_ta": v["mo_ta"], "tham_so_mau": v["tham_so_mau"]} for (t, loai), v in _dang_ky.items() if t == tang]


def _kiem_tang(tang: str) -> None:
    if tang not in TANG:
        raise HTTPException(404, f"Không có tầng «{tang}» (chỉ có: {', '.join(TANG)}).")


# ---------------------------------------------------------------- lịch
def tinh_lan_toi(che_do: str, moi_gio: float, luc: str, bay_gio: float) -> float:
    if che_do == "hang_ngay":
        gio, phut = (int(x) for x in luc.split(":"))
        t = datetime.fromtimestamp(bay_gio).replace(hour=gio, minute=phut, second=0, microsecond=0)
        if t.timestamp() <= bay_gio:
            t += timedelta(days=1)
        return t.timestamp()
    return bay_gio + max(0.05, float(moi_gio)) * 3600


def _sach_lich(che_do: str, moi_gio, luc) -> tuple[str, float, str]:
    if che_do not in CHE_DO:
        raise HTTPException(422, f"Chế độ lịch phải là một trong: {', '.join(CHE_DO)}.")
    try:
        moi_gio = float(moi_gio)
    except (TypeError, ValueError):
        raise HTTPException(422, "Số giờ giữa hai lần chạy phải là số.") from None
    if not 0.05 <= moi_gio <= 24 * 30:
        raise HTTPException(422, "Số giờ giữa hai lần chạy phải từ 0,05 đến 720.")
    luc = str(luc or "08:00")
    try:
        gio, phut = (int(x) for x in luc.split(":"))
        if not (0 <= gio < 24 and 0 <= phut < 60):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Giờ chạy phải dạng HH:MM (00:00 đến 23:59).") from None
    return che_do, moi_gio, f"{gio:02d}:{phut:02d}"


def _tham_so_sach(tang: str, loai: str, tham_so) -> dict:
    dk = _dang_ky.get((tang, loai))
    if not dk:
        raise HTTPException(422, f"Tầng «{tang}» không có loại việc «{loai}».")
    if tham_so is None:
        tham_so = {}
    if not isinstance(tham_so, dict):
        raise HTTPException(422, "Tham số phải là một đối tượng JSON.")
    if dk["kiem_tra"]:
        tham_so = dk["kiem_tra"](dict(tham_so))
    if len(json.dumps(tham_so, ensure_ascii=False)) > 20000:
        raise HTTPException(422, "Tham số quá dài.")
    return tham_so


# ---------------------------------------------------------------- dấu một lần (vd. đã chuyển cấu hình cũ của quy trình)
def lay_meta(khoa: str) -> str | None:
    with phien() as s:
        r = s.get(Meta, khoa)
        return r.gia_tri if r else None


def dat_meta(khoa: str, gia_tri: str) -> None:
    with phien() as s:
        cau = chen_sqlite(Meta).values(khoa=khoa, gia_tri=gia_tri)
        s.exec(cau.on_conflict_do_update(index_elements=["khoa"], set_={"gia_tri": cau.excluded.gia_tri}))


# ---------------------------------------------------------------- CRUD
def danh_sach(tang: str) -> list[dict]:
    _kiem_tang(tang)
    with _cho_lock:
        hang = list(_cho[tang])
    with phien() as s:
        ds = []
        for viec in s.exec(select(Viec).where(Viec.tang == tang).order_by(Viec.tao_luc)).all():
            gan = s.exec(select(LanChay).where(LanChay.viec_id == viec.id).order_by(col(LanChay.bat_dau).desc()).limit(1)).first()
            ds.append({**_ra(viec), "lan_cuoi": _ra(gan) if gan else None,
                       "cho": hang.index(viec.id) + 1 if viec.id in hang else None})      # vị trí trong hàng đợi chạy tay của tầng
        return ds


def viec_loi_gan_day(trong_giay: float = 24 * 3600, bay_gio: float | None = None) -> list[dict]:
    """Việc lịch mà LẦN CHẠY GẦN NHẤT lỗi trong `trong_giay` giây qua: [{tang, ten, loi, luc, bat}]. Lần chạy sau đó thành công thì việc không còn trong danh sách
    (lỗi đã qua). Dùng cho mục "Cần chú ý" ở Tổng quan."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    ket_qua = []
    for tang in TANG:
        for viec in danh_sach(tang):
            lan = viec.get("lan_cuoi")
            luc = (lan or {}).get("ket_thuc") or (lan or {}).get("bat_dau") or 0
            if lan and lan.get("trang_thai") == "loi" and luc >= bay_gio - trong_giay:
                ket_qua.append({"tang": tang, "ten": viec["ten"], "loi": lan.get("loi") or "Không rõ lý do", "luc": luc, "bat": viec["bat"]})
    return ket_qua


def lay(tang: str, viec_id: str) -> dict:
    _kiem_tang(tang)
    with phien() as s:
        r = s.exec(select(Viec).where(Viec.id == viec_id, Viec.tang == tang)).first()
        if not r:
            raise HTTPException(404, "Không tìm thấy việc này trong tầng.")
        return _ra(r)


def tao(tang: str, loai: str, ten: str, bat: bool = False, che_do: str = "khoang", moi_gio: float = 6, luc: str = "08:00", tham_so: dict | None = None) -> dict:
    _kiem_tang(tang)
    ten = (ten or "").strip()[:80]
    if not ten:
        raise HTTPException(422, "Việc cần có tên.")
    che_do, moi_gio, luc = _sach_lich(che_do, moi_gio, luc)
    tham_so = _tham_so_sach(tang, loai, tham_so)
    bay_gio = time.time()
    with phien() as s:
        if s.exec(select(func.count()).select_from(Viec).where(Viec.tang == tang)).one() >= VIEC_TOI_DA_MOI_TANG:
            raise HTTPException(422, f"Mỗi tầng tối đa {VIEC_TOI_DA_MOI_TANG} việc lịch.")
        ma = tao_ma_moi()
        s.add(Viec(id=ma, tang=tang, loai=loai, ten=ten, bat=bool(bat), che_do=che_do, moi_gio=moi_gio, luc=luc, tham_so=tham_so,
                   lan_toi=tinh_lan_toi(che_do, moi_gio, luc, bay_gio) if bat else None, tao_luc=bay_gio, sua_luc=bay_gio))
    return lay(tang, ma)


def sua(tang: str, viec_id: str, **thay: object) -> dict:
    """Sửa một phần (ten, bat, che_do, moi_gio, luc, tham_so); chỉ trường khác None mới đổi. Đổi lịch hoặc bật lại thì tính lại giờ chạy kế tiếp."""
    cu = lay(tang, viec_id)
    moi = {k: v for k, v in thay.items() if v is not None}
    ten = (str(moi.get("ten", cu["ten"])) or "").strip()[:80]
    if not ten:
        raise HTTPException(422, "Việc cần có tên.")
    che_do, moi_gio, luc = _sach_lich(moi.get("che_do", cu["che_do"]), moi.get("moi_gio", cu["moi_gio"]), moi.get("luc", cu["luc"]))
    tham_so = _tham_so_sach(tang, cu["loai"], moi["tham_so"]) if "tham_so" in moi else cu["tham_so"]
    bat = bool(moi.get("bat", cu["bat"]))
    doi_lich = (che_do, moi_gio, luc) != (cu["che_do"], cu["moi_gio"], cu["luc"])
    bay_gio = time.time()
    lan_toi = None if not bat else (tinh_lan_toi(che_do, moi_gio, luc, bay_gio) if (doi_lich or not cu["bat"] or cu["lan_toi"] is None) else cu["lan_toi"])
    with phien() as s:
        v = s.exec(select(Viec).where(Viec.id == viec_id, Viec.tang == tang)).first()
        if v:                                               # việc vừa bị xoá giữa chừng thì không có gì để sửa; `lay` bên dưới báo 404
            v.ten, v.bat, v.che_do, v.moi_gio, v.luc, v.tham_so, v.lan_toi, v.sua_luc = ten, bat, che_do, moi_gio, luc, tham_so, lan_toi, bay_gio
    return lay(tang, viec_id)


def xoa(tang: str, viec_id: str) -> dict:
    lay(tang, viec_id)
    bo_cho(tang, viec_id)
    with phien() as s:
        s.exec(delete(Viec).where(Viec.id == viec_id, Viec.tang == tang))       # các lần chạy của việc xoá theo qua khoá ngoại (ON DELETE CASCADE)
    return {"ok": True}


def lich_su(tang: str, viec_id: str | None = None, gioi_han: int = 30) -> list[dict]:
    _kiem_tang(tang)
    gioi_han = max(1, min(200, int(gioi_han)))
    cau = select(LanChay, Viec.ten, Viec.loai).join(Viec, Viec.id == LanChay.viec_id).where(LanChay.tang == tang)
    if viec_id:
        cau = cau.where(LanChay.viec_id == viec_id)
    with phien() as s:
        return [{**_ra(lan), "ten": ten, "loai": loai} for lan, ten, loai in s.exec(cau.order_by(col(LanChay.bat_dau).desc()).limit(gioi_han)).all()]


# ---------------------------------------------------------------- chạy
def _chay_viec(viec: dict, kieu: str) -> None:
    """Chạy MỘT việc (đã giữ khoá tầng) và ghi lần chạy. Không bao giờ ném lỗi ra ngoài."""
    tang, ma_lan = viec["tang"], tao_ma_moi()
    bat_dau = time.time()
    with phien() as s:
        s.add(LanChay(id=ma_lan, viec_id=viec["id"], tang=tang, kieu=kieu, bat_dau=bat_dau))
    trang_thai, ket_qua, loi = "xong", "", ""
    try:
        kq = _dang_ky[(tang, viec["loai"])]["ham"](dict(viec["tham_so"]))
        ket_qua = kq if isinstance(kq, str) else json.dumps(kq, ensure_ascii=False, default=str) if kq is not None else ""
    except HTTPException as e:
        trang_thai, loi = "loi", str(e.detail)
    except Exception as e:                                  # một việc lỗi không được làm chết luồng của tầng
        log.exception("Việc lịch %s/%s bị lỗi", tang, viec["ten"])
        trang_thai, loi = "loi", f"{type(e).__name__}: {e}"
    ket = time.time()
    with phien() as s:
        lan = s.get(LanChay, ma_lan)
        if lan:
            lan.ket_thuc, lan.trang_thai, lan.ket_qua, lan.loi = ket, trang_thai, ket_qua[:2000], loi[:500]
            s.flush()
        giu = select(LanChay.id).where(LanChay.viec_id == viec["id"]).order_by(col(LanChay.bat_dau).desc()).limit(LICH_SU_TOI_DA)
        s.exec(delete(LanChay).where(LanChay.viec_id == viec["id"], col(LanChay.id).not_in(giu)))
        if kieu == "auto":                                  # chạy tự động thì tính giờ kế tiếp; chạy tay không đổi lịch
            v = s.get(Viec, viec["id"])
            if v and v.bat:
                v.lan_toi = tinh_lan_toi(v.che_do, v.moi_gio, v.luc, ket)


def dang_chay(tang: str) -> bool:
    """Tầng đang chạy một việc (tay hoặc hẹn giờ)?"""
    return _khoa_tang[tang].locked()


def chay_ngay(tang: str, viec_id: str) -> dict:
    """Chạy tay (luồng nền). Tầng rảnh thì chạy ngay; tầng đang bận thì XẾP HÀNG (20/11/2026, người dùng: "nếu đang có quy trình chạy thì quy trình
    khác chạy thì cần thêm vào hàng đợi, đăng thành phẩm cũng tương tự"; trước đây báo 409): tới lượt thì chạy, trước các việc hẹn giờ đến hạn.
    Việc đang chờ rồi thì không xếp thêm. Trả {ok, viec_id, cho}: `cho` = vị trí trong hàng đợi, None nếu đã chạy luôn."""
    viec = lay(tang, viec_id)
    with _cho_lock:
        if viec_id in _cho[tang]:
            return {"ok": True, "viec_id": viec_id, "cho": _cho[tang].index(viec_id) + 1}
        chay_luon = not _cho[tang] and _khoa_tang[tang].acquire(blocking=False)
        if not chay_luon:
            _cho[tang].append(viec_id)
            vi_tri = len(_cho[tang])
    if not chay_luon:
        threading.Thread(target=_cho_toi_luot, args=(tang, viec_id), name=f"tang-{tang}-cho", daemon=True).start()
        return {"ok": True, "viec_id": viec_id, "cho": vi_tri}

    def chay():
        try:
            _chay_viec(viec, "tay")
        finally:
            _khoa_tang[tang].release()

    threading.Thread(target=chay, name=f"tang-{tang}-tay", daemon=True).start()
    return {"ok": True, "viec_id": viec_id, "cho": None}


def _cho_toi_luot(tang: str, viec_id: str) -> None:
    """Luồng của một việc chạy tay đang chờ: đứng đầu hàng VÀ tầng rảnh thì giữ khoá tầng rồi chạy. Bị bỏ khỏi hàng (`bo_cho`, xoá việc) thì thôi.
    Hàng đợi chỉ ở bộ nhớ: server khởi động lại thì mất (bấm Chạy lại)."""
    while True:
        with _cho_lock:
            if viec_id not in _cho[tang]:
                return
            if _cho[tang][0] == viec_id and _khoa_tang[tang].acquire(blocking=False):
                _cho[tang].pop(0)
                break
        time.sleep(NHIP_CHO)
    try:
        _chay_viec(lay(tang, viec_id), "tay")              # đọc lại việc: tham số có thể đã sửa trong lúc chờ
    except HTTPException:
        pass                                              # việc đã bị xoá trong lúc chờ
    finally:
        _khoa_tang[tang].release()


def bo_cho(tang: str, viec_id: str) -> bool:
    """Bỏ một việc khỏi hàng đợi chạy tay của tầng; False nếu nó không đang chờ."""
    _kiem_tang(tang)
    with _cho_lock:
        if viec_id in _cho[tang]:
            _cho[tang].remove(viec_id)
            return True
    return False


def so_dang_cho(tang: str) -> int:
    with _cho_lock:
        return len(_cho[tang])


def quet_den_han(tang: str, bay_gio: float | None = None) -> int:
    """Một lượt hẹn giờ của tầng: chạy các việc bật và đã tới giờ (lần lượt). Việc chạy tay đang xếp hàng được chạy TRƯỚC (người dùng đã bấm chờ
    từ trước), nên còn việc chờ thì lượt hẹn giờ nhường. Trả số việc đã chạy."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    with phien() as s:
        den = [_ra(v) for v in s.exec(select(Viec).where(Viec.tang == tang, col(Viec.bat) == True, col(Viec.lan_toi).is_not(None),  # noqa: E712
                                                         Viec.lan_toi <= bay_gio).order_by(Viec.lan_toi)).all()]
    da_chay = 0
    for viec in den:
        if so_dang_cho(tang) or not _khoa_tang[tang].acquire(blocking=False):
            break                                           # tầng đang bận hoặc còn việc chạy tay xếp hàng: lượt sau
        try:
            _chay_viec(viec, "auto")
            da_chay += 1
        finally:
            _khoa_tang[tang].release()
    return da_chay


def _vong_lap(tang: str) -> None:
    time.sleep(10)                                          # để server khởi động xong rồi mới quét
    while True:
        try:
            quet_den_han(tang)
        except Exception:
            log.exception("Lịch tầng %s bị lỗi ngoài dự kiến", tang)
        time.sleep(TICK_GIAY)


def don_dep_khoi_dong() -> int:
    """Lần chạy còn ở trạng thái "chay" lúc server khởi động là lần bị cắt ngang (server tắt hoặc nạp lại giữa chừng): đóng lại bằng lỗi rõ ràng. Cần vì
    việc của tầng nay chờ việc nền xong (có thể hàng giờ) nên cửa sổ bị cắt ngang không còn ngắn. Trả số lần chạy đã đóng."""
    with phien() as s:
        dang_do = s.exec(select(LanChay).where(LanChay.trang_thai == "chay")).all()
        for lan in dang_do:
            lan.trang_thai, lan.ket_thuc, lan.loi = "loi", time.time(), "Server đã khởi động lại khi việc đang chạy."
        return len(dang_do)


def start_scheduler() -> None:
    """Bật ba luồng hẹn giờ (mỗi tầng một luồng); gọi một lần trong lifespan. LICH_TANG=0 để tắt."""
    if os.environ.get("LICH_TANG") == "0":
        return
    try:
        don_dep_khoi_dong()
    except Exception:
        log.exception("Không dọn được các lần chạy bị cắt ngang của lịch tầng")       # không để chuyện dọn dẹp chặn việc bật lịch
    for tang in TANG:
        with _bat_lock:
            if tang in _da_bat:
                continue
            _da_bat.add(tang)
        threading.Thread(target=_vong_lap, args=(tang,), name=f"tang-{tang}", daemon=True).start()
