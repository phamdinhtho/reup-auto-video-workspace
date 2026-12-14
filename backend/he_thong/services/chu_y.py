"""Gom việc cần người dùng để mắt tới cho Tổng quan: video lỗi/tạm dừng, gửi Studio lỗi, cookie sắp hết hạn,
quy trình theo lịch lỗi cả lượt, ổ đĩa sắp đầy. `gom_chu_y` là hàm thuần để dễ kiểm tra;
`chup_trang_thai` đọc dữ liệu thật rồi gọi hàm đó."""

from datetime import datetime
import shutil
import time

from backend.he_thong.services import lich_tang
from backend.tai_ve.services import cookie_nen_tang as cookie
from backend.kho_video.services import don_rac, kho
from backend.tu_dong_hoa.services import gui_studio
from backend.tu_dong_hoa.services import quy_trinh

MUC_HIEN_RIENG = 5                   # số video lỗi/tạm dừng/Studio lỗi nêu tên riêng; phần còn lại gộp một dòng
MUC_TOI_DA = 12
LOI_GAN_DAY = 24 * 3600              # chỉ nhắc lượt chạy lỗi trong 24 giờ gần nhất
DUNG_LUONG_CANH_BAO = 10 * 1024 ** 3 # còn dưới 10 GB: cảnh báo
DUNG_LUONG_NGHIEM_TRONG = 3 * 1024 ** 3  # còn dưới 3 GB: lỗi (tải/dựng video có thể hỏng giữa chừng)
CHO_DANG_QUA_GIO = 24                # thành phẩm đủ điều kiện mà chờ đăng quá số giờ này và không có việc đăng nào bật thì nhắc
TEN_TANG = {"luu_tru": "Lưu trữ", "xu_ly": "Xử lý video", "studio": "Studio"}

LOI, CANH_BAO, THONG_TIN = "error", "warn", "info"   # THONG_TIN: dây chuyền sẽ TỰ gỡ (đã có lần tự chạy nhặt), chỉ để biết; giao diện không đếm vào "cần chú ý"


def _muc_chu_y(khoa, muc_do, tieu_de, chi_tiet="", lien_ket=None, hanh_dong=None, lenh=None):
    """Một dòng "cần chú ý"; liên kết mở trang trong app, lệnh là hành động cho giao diện."""
    return {"key": khoa, "level": muc_do, "title": tieu_de, "detail": chi_tiet, "href": lien_ket, "action": hanh_dong, "do": lenh}


def _dung_luong_gb(dung_luong: float) -> str:
    return f"{dung_luong / 1024 ** 3:.1f} GB"


def _mo_muc_kho(ma_muc: str) -> str:
    return "library.html?open=" + ma_muc


def _xu_ly_muc(cac_muc: list) -> list:
    ket_qua = []
    muc_nguon = [muc for muc in cac_muc if not muc.get("missing") and not muc.get("product")]
    muc_loi = [muc for muc in muc_nguon if (muc.get("flow") or {}).get("status") == "error"]
    for muc in muc_loi[:MUC_HIEN_RIENG]:
        dau = muc["flow"]
        so_lan = f"đã thử {dau.get('attempts')} lần" if dau.get("attempts") else "chưa tự thử lại"
        ket_qua.append(_muc_chu_y("flow:" + muc["id"], LOI, "Video xử lý lỗi: " + (muc.get("title") or "(không có tiêu đề)"),
                                  f"{dau.get('error') or 'Không rõ lý do'} ({so_lan})", _mo_muc_kho(muc["id"]), "Mở video"))
    if len(muc_loi) > MUC_HIEN_RIENG:
        ket_qua.append(_muc_chu_y("flow:more", LOI, f"Còn {len(muc_loi) - MUC_HIEN_RIENG} video xử lý lỗi nữa", "Lọc \"Lỗi\" ở Quy trình để xem hết.",
                                  "flow.html", "Mở Quy trình"))
    muc_tam_dung = [muc for muc in muc_nguon if (muc.get("flow") or {}).get("status") == "paused"]
    for muc in muc_tam_dung[:MUC_HIEN_RIENG]:
        bi_cat = bool((muc.get("flow") or {}).get("cat"))
        ket_qua.append(_muc_chu_y("paused:" + muc["id"], CANH_BAO,
                                  ("Video bị cắt ngang khi server khởi động lại: " if bi_cat else "Video đang tạm dừng: ") + (muc.get("title") or "(không có tiêu đề)"),
                                  "Lần chạy tới của quy trình sẽ tự làm tiếp phần còn lại (hoặc bấm Chạy tiếp ngay)." if bi_cat else "Chờ bạn duyệt hoặc bấm tiếp tục.",
                                  _mo_muc_kho(muc["id"]), "Mở video"))
    if len(muc_tam_dung) > MUC_HIEN_RIENG:
        ket_qua.append(_muc_chu_y("paused:more", CANH_BAO, f"Còn {len(muc_tam_dung) - MUC_HIEN_RIENG} video tạm dừng nữa", "", "flow.html", "Mở Quy trình"))
    # Thành phẩm gửi Studio lỗi: tự gửi lại tối đa AUTO_MAX_RETRIES lần, hết lượt mới cần người
    muc_gui_loi = [muc for muc in cac_muc if not muc.get("missing") and (muc.get("publish") or {}).get("status") == "error"]
    for muc in muc_gui_loi[:MUC_HIEN_RIENG]:
        thong_tin_gui = muc["publish"]
        so_lan_con = gui_studio.AUTO_MAX_RETRIES - (thong_tin_gui.get("attempts") or 0)
        goi_y = f"Còn {so_lan_con} lần tự gửi lại." if so_lan_con > 0 else "Hết lượt tự gửi lại, hãy gửi tay."
        ket_qua.append(_muc_chu_y("publish:" + muc["id"], LOI if so_lan_con <= 0 else CANH_BAO, "Gửi Studio lỗi: " + (muc.get("title") or "(không có tiêu đề)"),
                                  f"{thong_tin_gui.get('error') or 'Không rõ lý do'}. {goi_y}", _mo_muc_kho(muc["id"]), "Mở video"))
    if len(muc_gui_loi) > MUC_HIEN_RIENG:
        ket_qua.append(_muc_chu_y("publish:more", CANH_BAO, f"Còn {len(muc_gui_loi) - MUC_HIEN_RIENG} thành phẩm gửi Studio lỗi nữa", "", "library.html", "Mở Kho"))
    return ket_qua


def _cookie(trang_thai: dict) -> list:
    ket_qua = []
    for nen_tang in (trang_thai or {}).get("platforms") or []:
        ten = nen_tang.get("platform")
        if nen_tang.get("expired"):
            ket_qua.append(_muc_chu_y("cookie:" + ten, LOI, f"Cookie {ten} đã hết hạn", "Tải/phân tích video cần đăng nhập sẽ lỗi cho tới khi đăng nhập lại.",
                                      hanh_dong="Mở Cài đặt", lenh="settings"))
        elif nen_tang.get("expiring_soon"):
            ket_qua.append(_muc_chu_y("cookie:" + ten, CANH_BAO, f"Cookie {ten} sắp hết hạn", f"Hết hạn: {(nen_tang.get('expires_at') or '')[:10]}.",
                                      hanh_dong="Mở Cài đặt", lenh="settings"))
    return ket_qua


def _luot_quy_trinh(cac_luot: list, hien_tai: float) -> list:
    ket_qua = []
    for luot in cac_luot or []:
        luc_xong = luot.get("finished_at")
        if luot.get("error") and luc_xong and hien_tai - luc_xong < LOI_GAN_DAY and luot.get("status") not in ("running", "preparing", "queued", "paused"):
            ket_qua.append(_muc_chu_y("run:" + str(luot.get("workflow_id") or luot.get("id")), LOI, f"Quy trình {luot.get('name') or ''} dừng vì lỗi",
                                      str(luot["error"])[:200], "schedule.html", "Mở Lịch"))
    return ket_qua


def _viec_lich_loi(viec_loi: list) -> list:
    """Việc lịch của ba tầng mà lần chạy gần nhất lỗi (xem `lich_tang.viec_loi_gan_day`)."""
    ket_qua = []
    for viec in (viec_loi or [])[:MUC_HIEN_RIENG]:
        ket_qua.append(_muc_chu_y("tang:" + viec["tang"] + ":" + viec["ten"], LOI, f"Việc lịch lỗi: {viec['ten']} (tầng {TEN_TANG.get(viec['tang'], viec['tang'])})",
                                  str(viec["loi"])[:200], "tang.html", "Mở Điều phối"))
    if len(viec_loi or []) > MUC_HIEN_RIENG:
        ket_qua.append(_muc_chu_y("tang:more", LOI, f"Còn {len(viec_loi) - MUC_HIEN_RIENG} việc lịch lỗi nữa", "", "tang.html", "Mở Điều phối"))
    return ket_qua


# Gom thành phẩm kẹt theo NGUYÊN NHÂN (26/11/2026, người dùng muốn "giao diện chuyên nghiệp kiểu quản lý 1 quy trình sản xuất"): Tổng quan từng lặp nguyên đoạn lỗi
# dài cho từng video (3 thành phẩm cùng kẹt ở «Ảnh bìa mới bằng AI» vì Gemini chưa đăng nhập, trong khi Gemini đã đăng nhập lại từ tối hôm trước). Nay các thành phẩm
# cùng kẹt ở một bước thành MỘT dòng: lỗi chung, có ghi khi nguyên nhân đã hết. Lệnh "làm lại cả N" cho bước ảnh bìa (làm lại tại chỗ) đã gỡ 11/12/2026: quy
# trình không còn làm ảnh bìa (tầng Studio chuẩn bị, `anh_bia_dang`; ảnh hỏng hiện ở mục `anh-bia-studio:*` bên dưới).
LOI_CHUNG_TOI_THIEU = 30                          # phần đầu giống nhau ngắn hơn số ký tự này thì không coi là lỗi chung
_AI_DANG_NHAP = (("Gemini", "gemini_web"), ("ChatGPT", "chatgpt_web"), ("Meta AI", "meta_web"), ("Grok", "grok_web"), ("Qwen", "qwen_web"),
                 ("DeepSeek", "chat_web"))


def _epoch(x) -> float | None:
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    try:
        return datetime.fromisoformat(str(x)).timestamp() if x else None
    except ValueError:
        return None


def _loi_chung(cac_loi: list) -> str:
    """Phần lỗi giống nhau của các video (cắt ở cuối câu); không có phần chung đủ dài thì lỗi của video đầu, cắt ngắn."""
    ds = [" ".join(str(x).split()) for x in cac_loi if x]
    if not ds:
        return ""
    chung = ds[0]
    for x in ds[1:]:
        n = 0
        while n < min(len(chung), len(x)) and chung[n] == x[n]:
            n += 1
        chung = chung[:n]
    if len(ds) > 1 and len(chung) >= LOI_CHUNG_TOI_THIEU:
        cat = max(chung.rfind(". "), chung.rfind("; "))
        chung = chung[:cat + 1] if cat >= LOI_CHUNG_TOI_THIEU else chung.rstrip(" :,") + "..."
        return chung.replace("..", ".")
    return ds[0] if len(ds[0]) <= 220 else ds[0][:217].rstrip() + "..."


def _nguyen_nhan_da_het(cac_loi: list, cac_luc: list) -> str:
    """Lỗi kiểu "<AI>: Chưa đăng nhập <AI>" mà AI đó đã đăng nhập lại SAU lần lỗi gần nhất: câu gợi ý làm lại; không thì chuỗi rỗng."""
    chu = " ".join(str(x) for x in cac_loi if x)
    luc = [t for t in (_epoch(x) for x in cac_luc) if t]
    if not chu or not luc:
        return ""
    import importlib
    for ten, mo_dun in _AI_DANG_NHAP:
        if f"Chưa đăng nhập {ten}" not in chu:
            continue
        try:
            dn = _epoch((importlib.import_module(f"backend.ai.services.{mo_dun}").status() or {}).get("logged_in_at"))
        except Exception:
            dn = None
        if dn and dn > max(luc):
            return f"Nguyên nhân có vẻ đã hết: {ten} đã đăng nhập lại lúc {time.strftime('%H:%M %d/%m', time.localtime(dn))}, sau lần lỗi gần nhất."
    return ""


def _nhom_ket(ket: list) -> tuple:
    """Chia thành phẩm kẹt theo bước chặn ĐẦU TIÊN (`chan` do `_thu_thap_thanh_pham` gắn): ({mã bước: [tp...]} theo thứ tự gặp, [tp không rõ bước])."""
    nhom, le = {}, []
    for tp in ket:
        buoc = ((tp.get("chan") or {}).get("buoc") or [])
        if buoc:
            nhom.setdefault(buoc[0]["key"], []).append(tp)
        else:
            le.append(tp)
    return nhom, le


def _gio(ts: float, hien_tai: float | None = None) -> str:
    """"18:07" nếu cùng ngày, "03:00 28/11" nếu khác ngày."""
    hien_tai = time.time() if hien_tai is None else hien_tai
    t = time.localtime(ts)
    return time.strftime("%H:%M" if time.strftime("%d%m", t) == time.strftime("%d%m", time.localtime(hien_tai)) else "%H:%M %d/%m", t)


def _cau_tu_lam(ds: list) -> tuple:
    """(câu nói thành phẩm kẹt sẽ được TỰ làm tiếp lúc nào / vì sao không, có phải mọi cái đều sẽ tự làm không). Dùng `tu_lam` (`quy_trinh.hang_tu_chay`) và
    `loi_cu` (`quy_trinh.loi_lan_cuoi`) do `_thu_thap_thanh_pham` gắn theo video gốc."""
    theo_qt: dict = {}
    khong = []
    for tp in ds:
        h = tp.get("tu_lam")
        if h and h.get("lich"):
            theo_qt.setdefault(h["wf"], []).append(h)
        else:
            khong.append(tp)
    phan, qt = [], []
    for ten, hs in theo_qt.items():
        h, vt = hs[0], sorted(x["vi_tri"] + 1 for x in hs)
        khi = f"chạy kế tiếp {_gio(h['next_run'])}" if h.get("next_run") else "chạy theo việc lịch của tầng Xử lý"
        thu = f"đứng thứ {vt[0]}" if len(vt) == 1 else f"đứng thứ {vt[0]} đến {vt[-1]}"
        qt.append(f"quy trình «{ten}» {khi}, mỗi lần {h['limit']} video ({thu} trong hàng)")
    if qt:
        phan.append("Sẽ tự làm tiếp: " + "; ".join(qt) + ".")
    if khong:
        khong_lich = [tp["tu_lam"] for tp in khong if tp.get("tu_lam") and not tp["tu_lam"].get("lich")]
        tat = sorted({h["wf"] for h in khong_lich if not h.get("tam_dung")})
        dung = sorted({h["wf"] for h in khong_lich if h.get("tam_dung")})
        ly_do = ([f"quy trình «{'», «'.join(dung)}» đang tạm dừng"] if dung else []) + ([f"quy trình «{'», «'.join(tat)}» đang tắt lịch tự chạy"] if tat else [])
        cau = ("Không có lần tự chạy nào làm tiếp" if len(khong) == len(ds) else f"{len(khong)} video không có lần tự chạy nào làm tiếp") \
            + (f" ({'; '.join(ly_do)})" if ly_do else "") + "."
        lois = [tp["loi_cu"][0] for tp in khong if tp.get("loi_cu")]
        if lois:
            cau += " Lỗi lần cuối: " + (_loi_chung(lois) or lois[0])[:160].rstrip(" .") + "."
        phan.append(cau)
    return " ".join(phan), not khong


def _muc_nhom_ket(ma_buoc: str, ds: list) -> dict:
    buoc = [tp["chan"]["buoc"][0] for tp in ds]
    nhan = buoc[0].get("label") or ma_buoc
    cac_loi = [b.get("error") for b in buoc]
    goi_y = _nguyen_nhan_da_het(cac_loi, [b.get("at") for b in buoc])
    tu_lam, tu_het = _cau_tu_lam(ds)
    muc_do = THONG_TIN if tu_het else CANH_BAO
    if len(ds) == 1:
        tp = ds[0]
        chi_tiet = (tu_lam + " " if tu_lam else "") + "; ".join(str(x) for x in tp["ly_do"][:2]) + ". " + (goi_y + " " if goi_y else "") \
            + ("" if tu_het else "Làm lại bước thiếu hoặc duyệt thủ công ở trang Kết quả video.")
        tieu_de = (f"Thành phẩm đang chờ làm lại bước «{nhan}»: " if tu_het else "Thành phẩm chưa vào được hàng chờ Studio: ") + (tp.get("title") or "(không có tiêu đề)")
        return _muc_chu_y("tp-ket:" + tp["id"], muc_do, tieu_de, chi_tiet.strip(), "ket-qua.html", "Mở Kết quả video")
    ten = [(t if len(t) <= 45 else t[:44].rstrip() + "…") for t in (tp.get("title") or "(không có tiêu đề)" for tp in ds)]
    loi = _loi_chung(cac_loi)
    chi_tiet = (tu_lam + " " if tu_lam else "") + (f"Lỗi chung: {loi} " if loi else f"Bước «{nhan}» chưa xong. ") + (goi_y + " " if goi_y else "") \
        + "Video: " + "; ".join(ten[:3]) + (f" và {len(ten) - 3} video khác." if len(ten) > 3 else ".")
    tieu_de = (f"{len(ds)} thành phẩm đang chờ làm lại bước «{nhan}»" if tu_het else f"{len(ds)} thành phẩm kẹt ở bước «{nhan}», chưa vào được hàng chờ Studio")
    return _muc_chu_y("tp-ket:buoc:" + ma_buoc, muc_do, tieu_de, chi_tiet, "ket-qua.html", "Mở Kết quả video")


def _thanh_pham(cac_tp: list) -> list:
    """Thành phẩm chưa đăng cần người để mắt: (1) chưa vào được hàng chờ Studio vì thiếu bước, mà quy trình đã hết lượt tự bù hoặc chưa chạy lại: GOM theo bước chặn
    (`_nhom_ket`, một dòng mỗi bước), thành phẩm không rõ bước thì mỗi cái một dòng; (2) đủ điều kiện nhưng chờ đăng quá `CHO_DANG_QUA_GIO` giờ mà không có việc
    đăng nào đang bật cho quy trình của nó (không ai sẽ đăng nó)."""
    ket_qua = []
    nhom, ket = _nhom_ket([tp for tp in cac_tp or [] if not tp["san_sang"]])
    for ma_buoc, ds in nhom.items():
        ket_qua.append(_muc_nhom_ket(ma_buoc, ds))
    for tp in ket[:MUC_HIEN_RIENG]:
        ket_qua.append(_muc_chu_y("tp-ket:" + tp["id"], CANH_BAO, "Thành phẩm chưa vào được hàng chờ Studio: " + (tp.get("title") or "(không có tiêu đề)"),
                                  "; ".join(str(x) for x in tp["ly_do"][:2]) + ". Làm lại bước thiếu hoặc duyệt thủ công ở trang Kết quả video.", "ket-qua.html", "Mở Kết quả video"))
    if len(ket) > MUC_HIEN_RIENG:
        ket_qua.append(_muc_chu_y("tp-ket:more", CANH_BAO, f"Còn {len(ket) - MUC_HIEN_RIENG} thành phẩm chưa vào được hàng chờ Studio", "", "ket-qua.html", "Mở Kết quả video"))
    cho = [tp for tp in cac_tp or [] if tp["san_sang"] and tp["tuoi_gio"] >= CHO_DANG_QUA_GIO and not tp["co_viec_dang_bat"]]
    for tp in cho[:MUC_HIEN_RIENG]:
        ket_qua.append(_muc_chu_y("tp-cho:" + tp["id"], CANH_BAO, "Thành phẩm chờ đăng nhưng không có việc đăng nào bật: " + (tp.get("title") or "(không có tiêu đề)"),
                                  f"Chờ {int(tp['tuoi_gio'])} giờ, quy trình «{tp.get('quy_trinh') or '?'}». Bật một việc đăng ở Điều phối hoặc đăng tay ở Reels.", "tang.html", "Mở Điều phối"))
    if len(cho) > MUC_HIEN_RIENG:
        ket_qua.append(_muc_chu_y("tp-cho:more", CANH_BAO, f"Còn {len(cho) - MUC_HIEN_RIENG} thành phẩm chờ đăng không có việc đăng nào bật", "", "tang.html", "Mở Điều phối"))
    return ket_qua


def _chua_dang_du(cac_tp: list) -> list:
    """Thành phẩm Hoàn thành mà lần kiểm bài THẬT trên nền tảng gần nhất (`kiem_bai_dang`) chưa thấy đủ bài: việc dọn tự động sẽ không dọn nó, người
    dùng mở video để đăng lại nền tảng còn thiếu. Mỗi phần tử: {id, title, chi_tiet, chi_khong_kiem}."""
    ket_qua = []
    for tp in cac_tp[:MUC_HIEN_RIENG]:
        tieu_de = ("Chưa kiểm được bài đã đăng: " if tp.get("chi_khong_kiem") else "Chưa đăng đủ nền tảng: ") + (tp.get("title") or "(không có tiêu đề)")
        ket_qua.append(_muc_chu_y("kiem-dang:" + tp["id"], CANH_BAO, tieu_de,
                                  f"{tp.get('chi_tiet')}. Video này sẽ KHÔNG được tự dọn cho tới khi lần kiểm sau thấy đủ bài.",
                                  _mo_muc_kho(tp["id"]), "Mở để đăng lại"))
    if len(cac_tp) > MUC_HIEN_RIENG:
        ket_qua.append(_muc_chu_y("kiem-dang:more", CANH_BAO, f"Còn {len(cac_tp) - MUC_HIEN_RIENG} thành phẩm Hoàn thành chưa đăng đủ nền tảng",
                                  "Xem ở tab Hoàn thành của Kho.", "library.html", "Mở Kho"))
    return ket_qua


def _thu_thap_chua_dang_du() -> list:
    from backend.tu_dong_hoa.services import kiem_bai_dang
    con = {m["id"]: m for m in kho.list_items()}
    ra = []
    for ma, x in kiem_bai_dang.ket_qua_da_luu().items():
        muc = con.get(ma)
        if not muc or x.get("du") or not muc.get("completed") or muc.get("archived"):
            continue
        cac_kq = [n.get("kq") for n in (x.get("nen_tang") or {}).values() if n.get("kq") != kiem_bai_dang.CO]
        ra.append({"id": ma, "title": muc.get("title") or x.get("title"), "chi_tiet": kiem_bai_dang.mo_ta_thieu(x),
                   "chi_khong_kiem": bool(cac_kq) and all(k == kiem_bai_dang.KHONG_KIEM for k in cac_kq)})
    return ra


def _o_dia(con_trong: int | None) -> list:
    if con_trong is None or con_trong >= DUNG_LUONG_CANH_BAO:
        return []
    muc_do = LOI if con_trong < DUNG_LUONG_NGHIEM_TRONG else CANH_BAO
    dung = []                                            # việc tự động đã dừng vì ổ (kho.O_DIA_*): nói rõ để người dùng không tưởng dây chuyền hỏng
    if 0 < kho.O_DIA_LAY_TOI_THIEU and con_trong < kho.O_DIA_LAY_TOI_THIEU:
        dung.append("tự lấy video vào Kho")
    if 0 < kho.O_DIA_XU_LY_TOI_THIEU and con_trong < kho.O_DIA_XU_LY_TOI_THIEU:
        dung.append("quy trình tự chạy")
    chi_tiet = ("Đã tạm dừng " + " và ".join(dung) + " cho tới khi giải phóng chỗ. " if dung else "") + "Tải và dựng video cần nhiều chỗ trống; hãy dọn Kho."
    return [_muc_chu_y("disk", muc_do, f"Ổ chứa Kho còn {_dung_luong_gb(con_trong)}", chi_tiet, "library.html", "Mở Kho")]


def _phien_ai(ds: list, hien_tai: float) -> list:
    """AI web không qua lần kiểm đăng nhập gần nhất (`kiem_phien_ai.dang_mat_phien`): mỗi AI một dòng lỗi, tự hết khi đăng nhập lại hoặc AI dùng được lần sau."""
    ket_qua = []
    for x in ds or []:
        ten, loi = x["ten"], " ".join(str(x.get("loi") or "").split())
        thap = loi.lower()
        if "cloudflare" in thap or "con người" in thap:
            # Màn xác minh "bạn là con người": đăng nhập vẫn còn, chỉ cần tick ô xác minh một lần (cách duy nhất, AutoReup không giả dấu hiệu
            # tự động hoá để vượt qua). Câu báo gốc dài (~400 ký tự) nên nêu thẳng các bước thay vì cắt câu đó.
            tieu_de = f"{ten} đòi xác minh «bạn là con người» (Cloudflare)"
            chi_tiet = (f"Lần kiểm lúc {_gio(x['luc'], hien_tai)} gặp màn xác minh Cloudflare. Cách xử lý: ở Quản lý AI › AI web chat, bấm «Đăng nhập lại» "
                        f"ở thẻ {ten}, tick ô xác minh trong cửa sổ vừa mở rồi đóng cửa sổ đó (mỗi lần một AI); mục này tự hết khi AutoReup vào lại được trang. "
                        f"Trong lúc chờ, các bước dùng {ten} báo lỗi hoặc chuyển sang AI khác.")
        else:
            can_dang_nhap = "đăng nhập" in thap or "xác minh" in thap
            tieu_de = f"{ten} cần đăng nhập lại" if can_dang_nhap else f"{ten} không mở được trang chat"
            chi_tiet = (f"Lần kiểm lúc {_gio(x['luc'], hien_tai)}: {loi[:220].rstrip(' .')}. " if loi else f"Lần kiểm lúc {_gio(x['luc'], hien_tai)} không qua. ") \
                + f"Các bước dùng {ten} sẽ lỗi hoặc chuyển sang AI khác cho tới khi sửa; đăng nhập lại rồi bấm Kiểm tra ở thẻ {ten}."
        ket_qua.append(_muc_chu_y("ai-phien:" + x["ma"], LOI, tieu_de, chi_tiet, x.get("href") or "ai.html?tab=web", "Mở Quản lý AI"))
    return ket_qua


def _doi_video(ds: list) -> list:
    """Quy trình sắp hết / đã hết video để xử lý mà khâu Lấy video không tự bù được (`dieu_phoi.cac_quy_trinh_doi_video`): nêu đúng lý do ở khâu Lấy video
    (kênh chưa lưu, đã quét hết kênh, giới hạn tồn, ổ đầy...) và dẫn tới chỗ sửa."""
    ket_qua = []
    for x in ds or []:
        if x["con"] <= 0:
            tieu_de = f"Quy trình «{x['ten']}» đã hết video để xử lý"
        else:
            tieu_de = f"Quy trình «{x['ten']}» sắp hết video: còn {x['con']} video, chưa tới một ngày xử lý (~{x['moi_ngay']:g} video/ngày)"
        ly_do = str(x.get("ly_do") or "").rstrip(" .")
        chi_tiet = (f"Khâu Lấy video: {ly_do}. " if ly_do else "") + "Lịch xử lý vẫn bật nhưng sẽ không có gì để làm cho tới khi có video mới vào Kho."
        hd = x.get("hanh_dong") or {}
        lien_ket, nhan = (hd["href"], hd.get("nhan") or "Mở") if hd.get("kieu") == "lien_ket" and hd.get("href") else ("tang.html", "Mở Dây chuyền")
        ket_qua.append(_muc_chu_y("het-video:" + x["id"], CANH_BAO, tieu_de, chi_tiet, lien_ket, nhan))
    return ket_qua


HAN_CHE_CON_HIEU_LUC = 3 * 86400       # chỉ báo theo lần đọc hạn chế YouTube trong 3 ngày gần nhất


def _han_che_youtube(x: dict | None, hien_tai: float) -> list:
    """Bài YouTube DO AUTOREUP đăng mà YouTube Studio báo hạn chế (bản quyền, bị chặn...) hoặc không công khai (`suc_khoe_bai.da_luu`, 28/11/2026)."""
    if not x or not x.get("luc") or hien_tai - float(x["luc"]) > HAN_CHE_CON_HIEU_LUC:
        return []
    ket_qua = []
    for h in ((x.get("tom_tat") or {}).get("han_che") or [])[:MUC_HIEN_RIENG]:
        ket_qua.append(_muc_chu_y("yt-han-che:" + h.get("kenh", "") + ":" + h.get("tieu_de", "")[:60], CANH_BAO,
                                  f"YouTube ({h.get('kenh')}): «{(h.get('tieu_de') or '')[:70]}» {h.get('van_de')}",
                                  f"Đọc ở YouTube Studio > Nội dung lúc {_gio(float(x['luc']), hien_tai)}. Bài bị hạn chế hay không công khai thì gần như không có "
                                  "lượt xem: mở Studio xem chi tiết (khiếu nại bản quyền thì gỡ đoạn vi phạm hoặc đăng lại video khác).",
                                  "https://studio.youtube.com", "Mở YouTube Studio"))
    return ket_qua


ANH_BIA_CON_HIEU_LUC = 14 * 86400     # chỉ báo theo lần đăng trong 14 ngày gần nhất
SHORTS_GIAY = 180                      # video ngắn hơn: YouTube coi là Shorts, không cho đặt ảnh bìa riêng (không phải lỗi của kênh)
TEN_NEN_TANG = {"youtube": "YouTube", "facebook": "Facebook", "tiktok": "TikTok"}


def _anh_bia_noi_dang(ds: list | None, hien_tai: float) -> list:
    """Nơi đăng mà lần đăng thành công GẦN NHẤT không đặt được ảnh bìa riêng vì nền tảng không hiện ô chọn ảnh (`dang_trinh_duyet._ghi_anh_bia_dich`,
    28/11/2026, mục 3 của kế hoạch tăng độ phủ YouTube). Bài khi đó dùng ảnh nền tảng tự chọn: CTR thường thấp hơn hẳn."""
    ket_qua = []
    for d in ds or []:
        ab = d.get("anh_bia") if isinstance(d.get("anh_bia"), dict) else {}
        if ab.get("kq") != "khong_cho" or not ab.get("luc") or hien_tai - float(ab["luc"]) > ANH_BIA_CON_HIEU_LUC:
            continue
        nt, ten = d.get("nen_tang") or "", d.get("ten") or ""
        if nt == "youtube" and ab.get("giay") and float(ab["giay"]) <= SHORTS_GIAY:
            continue
        luc = _gio(float(ab["luc"]), hien_tai)
        if nt == "youtube":
            ket_qua.append(_muc_chu_y(f"anh-bia:{d.get('id')}", CANH_BAO, f"Kênh YouTube «{ten}» không cho đặt ảnh bìa riêng",
                                      f"Lần đăng {luc}: YouTube không hiện ô chọn ảnh bìa nên bài dùng ảnh YouTube tự chọn. Thường do kênh chưa xác minh số điện "
                                      "thoại: mở youtube.com/verify bằng tài khoản quản lý kênh (mỗi số điện thoại xác minh được tối đa 2 kênh mỗi năm), xong thì "
                                      "các lần đăng sau tự đặt ảnh bìa.", "https://www.youtube.com/verify", "Xác minh kênh"))
        else:
            ket_qua.append(_muc_chu_y(f"anh-bia:{d.get('id')}", CANH_BAO, f"{TEN_NEN_TANG.get(nt, nt)} «{ten}»: bộ đăng không đặt được ảnh bìa riêng",
                                      f"Lần đăng {luc}: không thấy chỗ đặt ảnh bìa trên trang đăng, bài dùng ảnh nền tảng tự chọn. Giao diện đăng có thể đã đổi.",
                                      "noi-dang.html", "Mở Đăng & nơi đăng"))
    return ket_qua


def _binh_luan_fb(x: dict | None, hien_tai: float) -> list:
    """Việc bình luận link YouTube vào bài Facebook của bản rút gọn (`binh_luan_fb.trang_thai`, 28/11/2026): phiên Facebook kẹt ở tư cách Page (chặn đăng tài khoản
    cá nhân), bài đã bấm Đăng bình luận mà chưa thấy bình luận (người dùng xác nhận), bài quá hạn mà chưa bình luận được."""
    if not x:
        return []
    ket_qua = []
    lech = x.get("lech_tu_cach")
    if lech:
        ket_qua.append(_muc_chu_y("binh-luan-fb:tu-cach", LOI, f"Phiên Facebook có thể vẫn ở tư cách Page «{lech.get('dang')}»: đang chặn đăng lên tài khoản cá nhân",
                                  f"Lần bình luận link YouTube lúc {_gio(float(lech.get('luc') or hien_tai), hien_tai)} không chuyển về «{lech.get('can')}» được. Mở Facebook "
                                  "trong trình duyệt của AutoReup, chuyển về tài khoản cá nhân, rồi bấm «Đã chuyển về» ở trang Đăng & nơi đăng.",
                                  "noi-dang.html", "Mở Đăng & nơi đăng"))
    for b in (x.get("bai") or [])[:MUC_HIEN_RIENG]:
        tt = b.get("trang_thai")
        if tt not in ("da_bam", "loi"):
            continue
        ten = (b.get("tieu_de") or "")[:70]
        if tt == "da_bam":
            ket_qua.append(_muc_chu_y(f"binh-luan-fb:{b.get('ma')}", CANH_BAO, f"Facebook: «{ten}» đã bấm Đăng bình luận nhưng chưa thấy bình luận",
                                      "Xem bài trên Facebook: có bình luận link YouTube rồi thì bấm «Đã có», chưa có thì «Chưa có» để thử lại. AutoReup không tự "
                                      "bình luận lại để tránh trùng." + (f" Lỗi: {b.get('loi')}" if b.get("loi") else ""), "noi-dang.html", "Mở Đăng & nơi đăng"))
        else:
            ket_qua.append(_muc_chu_y(f"binh-luan-fb:{b.get('ma')}", CANH_BAO, f"Facebook: chưa bình luận được link YouTube vào «{ten}»",
                                      f"Đã thử {b.get('lan_thu') or 0} lần trong 4 giờ. Lần cuối: {b.get('loi') or 'không rõ'}", "noi-dang.html", "Mở Đăng & nơi đăng"))
    return ket_qua


def _anh_bia_studio(x: dict | None) -> list:
    """Ảnh bìa do tầng Studio chuẩn bị trước giờ đăng (`tang_studio_anh_bia`, 11/12/2026): việc đăng chọn ảnh AI mà không có việc «Chuẩn bị ảnh bìa»
    nào bật (thành phẩm sẽ đợi mãi), thành phẩm tạo ảnh lỗi `anh_bia_dang.LOI_TOI_DA` lần (thôi tự tạo), và AI ảnh đang không dùng được."""
    if not x:
        return []
    ket_qua = []
    if x.get("thieu_viec"):
        ten = ", ".join(f"«{t}»" for t in x["thieu_viec"][:3])
        ket_qua.append(_muc_chu_y("anh-bia-studio:thieu-viec", CANH_BAO, "Việc đăng chọn ảnh bìa AI nhưng không có việc «Chuẩn bị ảnh bìa» nào bật",
                                  f"Việc đăng {ten} chỉ đăng thành phẩm đã có ảnh bìa; ảnh AI do việc «Chuẩn bị ảnh bìa» tạo trước giờ đăng. Bật (hoặc thêm) việc đó "
                                  "ở tab Studio của Việc lịch, hoặc đổi kiểu ảnh bìa của việc đăng.", "lich.html?tang=studio", "Mở Việc lịch › Studio"))
    het = x.get("het_luot") or []
    for m in het[:MUC_HIEN_RIENG]:
        ket_qua.append(_muc_chu_y("anh-bia-studio:" + m["id"], CANH_BAO, "Tạo ảnh bìa lỗi nhiều lần: " + (m.get("title") or "(không có tiêu đề)"),
                                  f"Lỗi {m.get('so_lan')} lần nên việc «Chuẩn bị ảnh bìa» thôi tự tạo, việc đăng bỏ qua thành phẩm này. Lần cuối: "
                                  f"{str(m.get('loi') or 'không rõ')[:200]}. Tạo ảnh tay ở Kho (Tạo ảnh bìa mới) hoặc đổi kiểu ảnh bìa của việc đăng.",
                                  _mo_muc_kho(m["id"]), "Mở trong Kho"))
    if len(het) > MUC_HIEN_RIENG:
        ket_qua.append(_muc_chu_y("anh-bia-studio:more", CANH_BAO, f"Còn {len(het) - MUC_HIEN_RIENG} thành phẩm tạo ảnh bìa lỗi nhiều lần nữa", "",
                                  "lich.html?tang=studio", "Mở Việc lịch › Studio"))
    doi = x.get("doi_ai")
    if doi:
        ket_qua.append(_muc_chu_y("anh-bia-studio:doi-ai", CANH_BAO, f"{doi['so']} thành phẩm đang đợi ảnh bìa AI nhưng AI ảnh chưa dùng được",
                                  f"{doi['ly_do']}. Việc đăng bỏ qua các thành phẩm này tới khi có ảnh.", "ai.html?tab=web", "Mở Quản lý AI"))
    return ket_qua


def _han_muc_claude(x: dict | None, hien_tai: float) -> list:
    """Claude (Claude Code) sắp hết hoặc đang nghỉ vì hạn mức gói (`claude_code.canh_bao_han_muc`)."""
    if not x:
        return []
    if x["kieu"] == "nghi":
        return [_muc_chu_y("claude-han-muc:nghi", CANH_BAO, f"Claude đang nghỉ tới {_gio(x['den'], hien_tai)} vì hạn mức gói",
                           f"Lý do: {x['ly_do']}. Trong lúc đó dịch, viết tên và mô tả chỉ chạy tiếp nếu có AI dự phòng đang bật (Quản lý AI › "
                           "Dịch & điều phối); không có thì các bước đó báo lỗi và chờ Claude.", "ai.html?tab=dich", "Mở Quản lý AI")]
    return [_muc_chu_y("claude-han-muc:tuan", CANH_BAO, f"Claude đã dùng {round(x['ti_le'] * 100)}% hạn mức {x['cua_so']}",
                       f"Tới {round(x['nguong'] * 100)}% sẽ tự nghỉ tới lúc hạn mức đặt lại ({_gio(x['reset'], hien_tai)}); khi đó dịch, viết tên và mô tả "
                       "chỉ chạy tiếp nếu có AI dự phòng đang bật. Còn nhiều việc thì nâng ngưỡng tự nghỉ ở Quản lý AI › Dịch & điều phối.", "ai.html?tab=dich", "Mở Quản lý AI")]


FILE_SOT_CANH_BAO = 1024 ** 3        # file sót trong Kho từ chừng này trở lên mới nhắc


def _file_sot(x: dict | None) -> list:
    """File trong thư mục Kho mà không video nào dùng (`don_rac.lan_quet`): không tự xoá vì có thể là thành phẩm chưa đăng, nên phải nhắc người dùng xem."""
    if not x or (x.get("bytes") or 0) < FILE_SOT_CANH_BAO:
        return []
    return [_muc_chu_y("file-sot", CANH_BAO, f"{len(x.get('tep') or [])} file sót trong Kho, {_dung_luong_gb(x['bytes'])}",
                       "Không video nào trong Kho dùng các file này. AutoReup không tự xoá vì có thể có thành phẩm chưa đăng: xem và chọn file cần xoá ở Kho → Dọn dẹp.",
                       "library.html?khu=don", "Xem file sót")]


def gom_chu_y(cac_muc: list, trang_thai_cookie: dict, cac_luot: list, dung_luong_con: int | None, hien_tai: float | None = None,
              viec_loi: list | None = None, cac_tp: list | None = None, chua_dang_du: list | None = None, phien_ai: list | None = None,
              han_muc_claude: dict | None = None, doi_video: list | None = None, han_che_yt: dict | None = None,
              noi_dang: list | None = None, binh_luan_fb: dict | None = None, anh_bia_studio: dict | None = None, file_sot: dict | None = None) -> list:
    """Danh sách việc cần chú ý, lỗi lên trước, tối đa MUC_TOI_DA. `viec_loi`: việc lịch lỗi (`lich_tang.viec_loi_gan_day`); `cac_tp`: thành phẩm chưa đăng đã
    kiểm cổng Studio (`_thu_thap_thanh_pham`); `chua_dang_du`: thành phẩm Hoàn thành chưa thấy đủ bài trên nền tảng (`_thu_thap_chua_dang_du`);
    `phien_ai`: AI web không qua lần kiểm đăng nhập (`kiem_phien_ai.dang_mat_phien`);
    `han_muc_claude`: `claude_code.canh_bao_han_muc`; `doi_video`: quy trình sắp hết / đã hết video
    (`dieu_phoi.cac_quy_trinh_doi_video`); `anh_bia_studio`: `_thu_thap_anh_bia_studio`. Các tham số cuối tuỳ chọn để phần cũ gọi như trước."""
    hien_tai = time.time() if hien_tai is None else hien_tai
    ket_qua = (_xu_ly_muc(cac_muc) + _phien_ai(phien_ai, hien_tai) + _viec_lich_loi(viec_loi) + _cookie(trang_thai_cookie)
               + _luot_quy_trinh(cac_luot, hien_tai) + _han_muc_claude(han_muc_claude, hien_tai)
               + _doi_video(doi_video) + _han_che_youtube(han_che_yt, hien_tai) + _anh_bia_noi_dang(noi_dang, hien_tai) + _binh_luan_fb(binh_luan_fb, hien_tai) + _anh_bia_studio(anh_bia_studio) + _thanh_pham(cac_tp) + _chua_dang_du(chua_dang_du or [])
               + _o_dia(dung_luong_con) + _file_sot(file_sot))
    ket_qua.sort(key=lambda muc: {LOI: 0, CANH_BAO: 1}.get(muc["level"], 2))   # sort ổn định: giữ thứ tự gom trong cùng mức; mục thông tin xuống cuối
    return ket_qua[:MUC_TOI_DA]


def _dung_luong_con_lai() -> int | None:
    duong_dan = kho.LIBRARY_DIR
    while not duong_dan.exists() and duong_dan != duong_dan.parent:
        duong_dan = duong_dan.parent
    try:
        return shutil.disk_usage(duong_dan).free
    except OSError:
        return None


def _thu_thap_thanh_pham(hien_tai: float) -> list:
    """Thành phẩm CHƯA đăng (chưa Hoàn thành, chưa dọn/loại bỏ, chưa có dấu đăng) kèm kết quả cổng Studio và việc đăng nào đang bật phủ quy trình của nó."""
    from backend.tang.services import san_sang          # nhập muộn: tầng Studio nhập lại các module khác của he_thong
    viec_dang = [viec for viec in lich_tang.danh_sach("studio") if viec["loai"] == "dang_thanh_pham" and viec["bat"]]
    hang = _an_toan(quy_trinh.hang_tu_chay, {})          # video gốc nào sẽ được lần tự chạy nhặt: để nói thành phẩm kẹt có tự hết không
    loi_cu = _an_toan(quy_trinh.loi_lan_cuoi, {})
    ket_qua = []
    for muc in kho.list_items():
        if not muc.get("product") or muc.get("completed") or muc.get("archived") or muc.get("excluded") or muc.get("publish"):
            continue
        ok, ly_do = san_sang.kiem_tra(muc["id"])
        quy_trinh_tp = (muc.get("product") or {}).get("workflow")
        try:
            tuoi_gio = max(0.0, (hien_tai - datetime.fromisoformat(muc["added_at"]).timestamp()) / 3600)
        except (KeyError, TypeError, ValueError):
            tuoi_gio = 0.0
        co_viec = any(not viec["tham_so"].get("quy_trinh") or viec["tham_so"].get("quy_trinh") == quy_trinh_tp for viec in viec_dang)
        chan = None
        if not ok:                                       # bước đang chặn, để Tổng quan gom theo nguyên nhân; lỗi thì để nguyên một dòng như trước
            try:
                chan = san_sang.buoc_chan(muc["id"])
            except Exception:
                chan = None
        nguon = (chan or {}).get("nguon") or (muc.get("product") or {}).get("source_id")
        ket_qua.append({"id": muc["id"], "title": muc.get("title"), "quy_trinh": quy_trinh_tp, "san_sang": ok, "ly_do": ly_do, "tuoi_gio": tuoi_gio, "co_viec_dang_bat": co_viec,
                        "chan": chan, "tu_lam": hang.get(nguon) if nguon and not ok else None, "loi_cu": loi_cu.get(nguon) if nguon and not ok else None})
    return ket_qua


def _thu_thap_phien_ai(hien_tai: float) -> list:
    from backend.ai.services import kiem_phien_ai          # nhập muộn: kéo theo các module AI web
    return kiem_phien_ai.dang_mat_phien(hien_tai)


_doi_video_nho: dict = {"luc": 0.0, "ds": []}
DOI_VIDEO_NHO_GIAY = 60              # bảng Điều phối ~0,3 giây lúc rảnh, vài giây lúc máy bận; Tổng quan và thông báo Windows hỏi Cần chú ý thường xuyên


def _thu_thap_doi_video(hien_tai: float) -> list:
    if hien_tai - _doi_video_nho["luc"] >= DOI_VIDEO_NHO_GIAY:
        from backend.tang.services import dieu_phoi              # nhập muộn: dieu_phoi nhập lại quy trình, Kho
        _doi_video_nho.update(ds=dieu_phoi.cac_quy_trinh_doi_video(), luc=hien_tai)
    return _doi_video_nho["ds"]


def _thu_thap_han_che_yt() -> dict | None:
    from backend.tu_dong_hoa.services import suc_khoe_bai          # nhập muộn: chỉ đọc file kết quả đã lưu, không mở trình duyệt
    return suc_khoe_bai.da_luu()


def _thu_thap_binh_luan_fb() -> dict | None:
    from backend.tu_dong_hoa.services import binh_luan_fb             # nhập muộn: chỉ đọc file trạng thái, không mở trình duyệt
    return binh_luan_fb.trang_thai()


def _thu_thap_noi_dang() -> list:
    from backend.tu_dong_hoa.services import dang_trinh_duyet      # nhập muộn: chỉ đọc danh sách nơi đăng đã lưu
    return dang_trinh_duyet.danh_sach_dich()


def _thu_thap_anh_bia_studio() -> dict | None:
    """Đầu vào của `_anh_bia_studio`; None khi không việc đăng nào đang bật chọn ảnh bìa AI."""
    from backend.ai.services import lam_moi_thumbnail                # nhập muộn: chỉ đọc trạng thái, không gọi AI
    from backend.tang.services import tang_studio_anh_bia
    from backend.tu_dong_hoa.services import anh_bia_dang
    viec = tang_studio_anh_bia.viec_dang_can_anh()
    if not viec:
        return None
    ra = {}
    if not tang_studio_anh_bia.co_viec_chuan_bi():
        ra["thieu_viec"] = [v.get("ten") or v["id"] for v, _k in viec]
    can = tang_studio_anh_bia.can_chuan_bi()
    ra["het_luot"] = [{"id": m["id"], "title": m.get("title"), "so_lan": anh_bia_dang.trang_thai(m).get("so_lan"), "loi": anh_bia_dang.trang_thai(m).get("loi")}
                      for m, k, _t in can if anh_bia_dang.het_luot(m, k)]
    con = [1 for m, k, _t in can if not anh_bia_dang.het_luot(m, k)]
    ly_do = lam_moi_thumbnail.ly_do_doi() if con else None
    if ly_do:
        ra["doi_ai"] = {"so": len(con), "ly_do": ly_do[0]}
    return ra


def _thu_thap_han_muc_claude(hien_tai: float) -> dict | None:
    from backend.ai.services import claude_code
    return claude_code.canh_bao_han_muc(hien_tai)


def _an_toan(ham, mac_dinh):
    """Mục "Cần chú ý" không được làm hỏng cả trang Tổng quan: phần phụ lỗi thì bỏ qua phần đó."""
    try:
        return ham()
    except Exception:
        return mac_dinh


def chup_trang_thai() -> dict:
    cac_muc = [kho.public_item(muc) for muc in kho.list_items()]
    hien_tai = time.time()
    cac_muc_chu_y = gom_chu_y(cac_muc, cookie.trang_thai(), quy_trinh.public_runs(), _dung_luong_con_lai(), hien_tai,
                              viec_loi=_an_toan(lambda: lich_tang.viec_loi_gan_day(LOI_GAN_DAY, hien_tai), []),
                              cac_tp=_an_toan(lambda: _thu_thap_thanh_pham(hien_tai), []),
                              chua_dang_du=_an_toan(_thu_thap_chua_dang_du, []),
                              phien_ai=_an_toan(lambda: _thu_thap_phien_ai(hien_tai), []),
                              han_muc_claude=_an_toan(lambda: _thu_thap_han_muc_claude(hien_tai), None),
                              doi_video=_an_toan(lambda: _thu_thap_doi_video(hien_tai), []),
                              han_che_yt=_an_toan(_thu_thap_han_che_yt, None),
                              noi_dang=_an_toan(_thu_thap_noi_dang, []),
                              binh_luan_fb=_an_toan(_thu_thap_binh_luan_fb, None),
                              anh_bia_studio=_an_toan(_thu_thap_anh_bia_studio, None),
                              file_sot=_an_toan(don_rac.lan_quet, None))
    return {"entries": cac_muc_chu_y, "errors": sum(1 for muc in cac_muc_chu_y if muc["level"] == LOI), "now": time.time()}
