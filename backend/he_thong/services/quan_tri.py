"""Trang Tổng quan dạng QUẢN TRỊ (người dùng 20/11/2026: "chuyển index về giao diện quản trị và điều phối, xem được công đoạn nào hiệu quả và không
hiệu quả, trạng thái AI có sẵn sàng hay không, các trạng thái khác của phần mềm"). GET /api/quan-tri gom bốn nhóm, CHỈ ĐỌC và NHANH (không mở trình
duyệt, không gọi mạng; mỗi nhóm lỗi thì chỉ nhóm đó trống, `loi` ghi lý do):
- `ai`: từng AI web / API key: đang dùng cho việc gì, đã đăng nhập chưa, đang nghỉ vì hết lượt, lần gọi gần nhất (từ lúc server chạy), lỗi mới;
- `he_thong`: trình duyệt, ổ đĩa, Kho, cơ sở dữ liệu và sao lưu, cookie nền tảng, đăng nhập nơi đăng, Bilibili đang chặn, yt-dlp, lỗi AI chưa xem;
- `cong_doan`: hiệu quả từng công đoạn của quy trình chuẩn trong `so_ngay` ngày (số lần, lỗi, thời gian làm việc), đánh dấu chậm nhất / hay lỗi nhất;
- `san_luong`: video lấy về, xử lý xong, lỗi, thành phẩm, đã đăng trong `so_ngay` ngày và thời gian làm việc trung bình mỗi video.
Công cụ dựng / giọng đọc / nhận dạng giọng trang lấy thẳng từ /api/edit/status và /api/dub/status (logic nằm ở route của chúng)."""

from datetime import datetime, timedelta
import logging
import shutil
import statistics
import time

nhat_ky = logging.getLogger("autoreup.quan_tri")

GIAY_LOI_GAN = 24 * 3600            # lần gọi AI lỗi trong chừng này giây thì coi là AI đang lỗi
O_DIA_CANH_BAO = 30 * 1024 ** 3     # ổ chứa Kho còn dưới 30 GB: cảnh báo
O_DIA_LOI = 10 * 1024 ** 3          # dưới 10 GB: lỗi (tải video dài và dựng có thể hết chỗ giữa chừng)
SAO_LUU_CU_NGAY = 2                 # bản sao lưu cơ sở dữ liệu mới nhất cũ hơn chừng này ngày: cảnh báo


def _an_toan(ten: str, ham, mac_dinh):
    try:
        return ham(), None
    except Exception as e:                                # một nhóm hỏng không làm hỏng cả trang
        nhat_ky.warning("Không đọc được %s: %s", ten, e)
        return mac_dinh, f"{type(e).__name__}: {str(e)[:200]}"


def _thoi_diem(chu) -> float | None:
    """Giờ ISO địa phương (`2026-11-20T10:00:00`, của quy_trinh_chuan.now_iso / added_at) thành epoch; sai thì None."""
    if not chu:
        return None
    try:
        return datetime.fromisoformat(str(chu)[:19]).timestamp()
    except ValueError:
        return None


# ---------------------------------------------------------------- AI
def _ai_mot(ma: str, ten: str, st: dict, vai_tro: list, bat: bool, loi_moi: int, nghi: int = 0, href: str = "ai.html?tab=web") -> dict:
    da_dn = bool(st.get("logged_in_at") or st.get("cookies_at"))
    last = st.get("last") or {}
    gan = last.get("at") and time.time() - float(last["at"]) < GIAY_LOI_GAN
    if not bat:
        tt, ly_do = "tat", "Không dùng cho việc nào (đang tắt)"
    elif not da_dn:
        tt, ly_do = "loi", "Đang dùng nhưng CHƯA đăng nhập: các việc cần AI này sẽ lỗi"
    elif nghi > 0:
        tt, ly_do = "nghi", f"Hết lượt, nghỉ thêm khoảng {max(1, round(nghi / 60))} phút (các việc chuyển sang AI dự phòng nếu có)"
    elif gan and last.get("ok") is False:
        tt, ly_do = "loi", f"Lần gọi gần nhất lỗi: {str(last.get('message') or 'không rõ')[:160]}"
    elif loi_moi:
        tt, ly_do = "canh_bao", f"{loi_moi} lỗi chưa xem ở mục Lỗi AI web"
    else:
        tt, ly_do = "san_sang", "Sẵn sàng"
    return {"ma": ma, "ten": ten, "vai_tro": vai_tro, "bat": bat, "dang_nhap": da_dn, "dang_nhap_luc": st.get("logged_in_at") or st.get("cookies_at") or "",
            "nghi_giay": int(nghi or 0), "lan_cuoi": {"ok": last.get("ok"), "luc": last.get("at"), "loi": (last.get("message") or "")[:200] if last.get("ok") is False else ""},
            "loi_moi": loi_moi, "trang_thai": tt, "ly_do": ly_do, "href": href}


def _vai_dich(dang_dich, du_phong_dich, ma: str) -> list:
    """Việc dịch của Meta AI / Grok / Qwen trong chuỗi AI dịch (20/11/2026: ChatGPT -> DeepSeek -> Meta AI -> Grok -> Qwen)."""
    return ["Dịch (đang dùng)"] if dang_dich(ma) else ["Dịch (dự phòng)"] if du_phong_dich(ma) else []


def ai() -> list:
    from backend.ai.services import chat_web, chatgpt_web, claude_code, claude_web, dich, gemini_web, grok_web, loi_ai_web, meta_web, qwen_web
    from backend.phu_de.services import nguon_loi_goc as ng
    loi = (loi_ai_web.tom_tat() or {}).get("theo_nguon") or {}
    chuoi = {c.get("id"): c for c in (dich.translator_chain() or {}).get("chain") or []}
    dang_dich = lambda ma: (chuoi.get(ma) or {}).get("state") == "active"            # noqa: E731
    du_phong_dich = lambda ma: (chuoi.get(ma) or {}).get("state") == "ready"         # noqa: E731
    ra = []

    # Claude qua Claude Code CLI (26/11/2026, hạn mức gói, đứng đầu chuỗi dịch): "đăng nhập" ở đây là có CLI (đăng nhập gói làm trong chính Claude Code)
    st = claude_code.status()
    vt = (["Dịch (đang dùng)"] if dang_dich("claude") else ["Dịch (dự phòng)"] if du_phong_dich("claude") else []) \
        + (["Tên, mô tả, hashtag, rút gọn dòng", "Cảm xúc giọng đọc"] if st["enabled"] else [])
    muc = _ai_mot("claude_code", f"Claude Code ({st['model']})", {"logged_in_at": "CLI" if st["cli"] else "", "last": st["last"]}, vt, bool(st["enabled"]), 0,
                  st["nghi_con"] or st["tam_nghi_con"], href="ai.html?tab=dich")
    if st["enabled"] and not st["cli"]:
        muc["ly_do"] = claude_code.KHONG_CO_CLI
    elif st["enabled"] and not st["nghi_con"] and st["tam_nghi_con"]:
        muc["ly_do"] = f"Tạm bỏ qua vì vừa lỗi: {st['tam_nghi_loi'][:160]}"
    ra.append(muc)

    st = chatgpt_web.status()
    vt = (["Dịch (đang dùng)"] if dang_dich("chatgpt") else ["Dịch (dự phòng)"] if du_phong_dich("chatgpt") else []) \
        + (["Tên, mô tả, hashtag, rút gọn dòng"] if chatgpt_web.van_ban_enabled() else []) + (["Viết nội dung (dự phòng Claude)"] if st.get("enabled") else [])
    ra.append(_ai_mot("chatgpt", "ChatGPT", st, vt, bool(vt), int(loi.get("chatgpt") or 0), st.get("nghi_giay") or 0))

    st = chat_web.status()
    vt = (["Dịch (đang dùng)"] if dang_dich("webchat") else ["Dịch (dự phòng)"] if du_phong_dich("webchat") else []) \
        + (["Cảm xúc giọng đọc", "Hiệu đính chữ trên hình"] if st.get("enabled") else []) + (["Đọc chữ trên hình (cuối cùng)"] if ng.deepseek_cuoi_bat() else [])
    ra.append(_ai_mot("deepseek", st.get("label") or "DeepSeek", st, vt, bool(st.get("enabled")), int(loi.get("deepseek") or 0)))

    st = meta_web.status()
    vt = (["Nghe lời gốc (chính)"] if ng.meta_nghe_bat() else []) + ["Ảnh bìa (dự phòng Gemini)"] + _vai_dich(dang_dich, du_phong_dich, "meta")
    ra.append(_ai_mot("meta", "Meta AI", st, vt, True, int(loi.get("meta") or 0)))

    st = grok_web.status()
    vt = (["Nghe lời gốc"] if ng.grok_nghe_bat() else []) + (["Đọc chữ trên hình"] if ng.ocr_ai_bat() else []) + _vai_dich(dang_dich, du_phong_dich, "grok")
    ra.append(_ai_mot("grok", "Grok", st, vt, bool(vt), int(loi.get("grok") or 0), st.get("het_luot_con") or 0))

    st = qwen_web.status()
    vt = (["Nghe lời gốc khi Grok hết lượt"] if ng.qwen_nghe_bat() else []) + _vai_dich(dang_dich, du_phong_dich, "qwen")
    ra.append(_ai_mot("qwen", "Qwen", st, vt, bool(vt), int(loi.get("qwen") or 0), st.get("het_luot_con") or 0))

    st = gemini_web.status()
    ra.append(_ai_mot("gemini", "Gemini", st, ["Ảnh bìa mới (chính)"], bool(st.get("enabled")), int(loi.get("gemini") or 0)))

    st = claude_web.status()
    ra.append(_ai_mot("claude", "Claude", st, ["Viết nội dung (tab Nội dung)"], bool(st.get("enabled")), int(loi.get("claude") or 0),
                      st.get("nghi_giay") or 0, href="noi-dung.html"))

    api = chuoi.get("api") or {}
    co_key = api.get("state") in ("active", "ready")
    ra.append({"ma": "api", "ten": "API key dịch", "vai_tro": ["Dịch (đang dùng)"] if api.get("state") == "active" else ["Dịch (dự phòng)"] if co_key else [],
               "bat": co_key, "dang_nhap": co_key, "dang_nhap_luc": "", "nghi_giay": 0,
               "lan_cuoi": {"ok": None if not api.get("error") else False, "luc": None, "loi": str(api.get("error") or "")[:200]},
               "loi_moi": 0, "trang_thai": ("loi" if api.get("error") else "san_sang") if co_key else "tat",
               "ly_do": (f"Lỗi gần nhất: {str(api['error'])[:160]}" if api.get("error") else str(api.get("label") or "Sẵn sàng")) if co_key else "Chưa có key hoặc đang tắt",
               "href": "ai.html?tab=key"})
    return ra


# ---------------------------------------------------------------- hệ thống
def _muc(ma, ten, trang_thai, chi_tiet, href=None) -> dict:
    return {"ma": ma, "ten": ten, "trang_thai": trang_thai, "chi_tiet": chi_tiet, "href": href}


TAC_VU_CANH_BAO = 40 * 1024 ** 3      # kết quả tác vụ trên mức này, lớn hơn cả Kho VÀ ổ đang thiếu chỗ: cảnh báo (27/11/2026 từng tới 151 GB mà không ai thấy)


def _dung_luong_tac_vu(kho_byte: int, con_trong: int | None = None) -> dict:
    """Dòng "Kết quả tác vụ và file tải lên": số đo của luồng dọn định kỳ (`co_so_tac_vu.dung_luong_da_do`, không duyệt thư mục lúc trang hỏi) và lần dọn
    gần nhất. Trước 27/11/2026 khối Hệ thống chỉ có dung lượng Kho, nên 151 GB kết quả lồng tiếng bị giữ mãi không ai thấy."""
    from backend.shared.tac_vu import co_so_tac_vu
    dl, ld = co_so_tac_vu.dung_luong_da_do(), co_so_tac_vu.lan_don_gan_nhat()
    if not dl:
        return _muc("du_lieu_tac_vu", "Kết quả tác vụ và file tải lên", "ok", "Chưa đo: đo sau lần dọn đầu, vài phút sau khi AutoReup khởi động", "library.html#files")
    gb = lambda n: f"{(n or 0) / 1024 ** 3:.1f} GB"
    chi_tiet = f"Kết quả tác vụ {gb(dl.get('tac_vu'))} ({dl.get('so_tac_vu') or 0} tác vụ) · file tải lên {gb(dl.get('tai_len'))}"
    if ld.get("luc"):
        chi_tiet += f" · lần dọn {time.strftime('%H:%M', time.localtime(ld['luc']))} xoá {(ld.get('tac_vu') or 0) + (ld.get('tep') or 0)} mục, {gb(ld.get('byte'))}"
    # Tác vụ của video vừa xong được giữ 7 ngày theo thiết kế nên vài chục GB là bình thường khi dây chuyền chạy đều: chỉ cảnh báo khi ổ đang thiếu chỗ
    # (dưới O_DIA_CANH_BAO, cùng ngưỡng dòng "Ổ đĩa chứa Kho"), lúc đó đáng xem có nên xoá bớt ở Kho → Dọn dẹp không
    nhieu = (dl.get("tac_vu") or 0) > max(TAC_VU_CANH_BAO, kho_byte) and con_trong is not None and con_trong < O_DIA_CANH_BAO
    if nhieu:
        chi_tiet += ": chiếm nhiều chỗ trong lúc ổ sắp đầy, xem Kho → Dọn dẹp"
    return _muc("du_lieu_tac_vu", "Kết quả tác vụ và file tải lên", "canh_bao" if nhieu else "ok", chi_tiet, "library.html#files")


def he_thong() -> list:
    from backend.ai.services import loi_ai_web
    from backend.database import csdl_chinh
    from backend.kho_video.services import kho
    from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
    ra = []

    co = dieu_khien_trinh_duyet.tim_trinh_duyet() is not None
    ra.append(_muc("trinh_duyet", "Trình duyệt Edge / Chrome", "ok" if co else "loi",
                   "Có, dùng cho AI web, đăng bài, đăng nhập" if co else "Không tìm thấy: AI web, đăng bài và đăng nhập không chạy được"))

    duong = kho.LIBRARY_DIR
    while not duong.exists() and duong != duong.parent:
        duong = duong.parent
    con = shutil.disk_usage(duong).free
    ra.append(_muc("o_dia", "Ổ đĩa chứa Kho", "loi" if con < O_DIA_LOI else "canh_bao" if con < O_DIA_CANH_BAO else "ok",
                   f"Còn trống {con / 1024 ** 3:.1f} GB", "library.html#files"))

    muc = kho.list_items()
    co_file = [m for m in muc if not m.get("archived") and not m.get("excluded")]
    kho_byte = sum(int(m.get('size') or 0) for m in co_file)
    ra.append(_muc("kho", "Kho video", "ok", f"{len(co_file)} video còn file · {kho_byte / 1024 ** 3:.1f} GB", "library.html"))
    ra.append(_dung_luong_tac_vu(kho_byte, con))

    tt = csdl_chinh.thong_tin()
    if tt.get("enabled"):
        bl = tt.get("backups") or []
        moi = _thoi_diem_sao_luu(bl[0]) if bl else None
        cu = moi is None or time.time() - moi > SAO_LUU_CU_NGAY * 86400
        ra.append(_muc("csdl", "Cơ sở dữ liệu", "canh_bao" if cu else "ok",
                       f"{tt.get('file')} · {int(tt.get('bytes') or 0) / 1024 ** 2:.1f} MB · " + (f"sao lưu gần nhất {bl[0]}" if bl else "chưa có bản sao lưu nào")))

    from backend.tai_ve.services import cookie_nen_tang
    het, sap = [], []
    ds_ck = cookie_nen_tang.trang_thai().get("platforms") or []
    for p in ds_ck:
        if p.get("expired"):
            het.append(p["platform"])
        elif p.get("expiring_soon"):
            sap.append(p["platform"])
    co_ck = [p["platform"] for p in ds_ck if p.get("file") or p.get("source")]
    ra.append(_muc("cookie", "Cookie nền tảng", "loi" if het else "canh_bao" if sap else "ok",
                   (f"Hết hạn: {', '.join(het)}. " if het else "") + (f"Sắp hết hạn: {', '.join(sap)}. " if sap else "")
                   + (f"Đang có: {', '.join(co_ck)}" if co_ck else "Chưa nhập cookie nền tảng nào")))

    from backend.tu_dong_hoa.services import dang_trinh_duyet
    dtd = dang_trinh_duyet.trang_thai()
    nt = dtd.get("nen_tang") or {}
    da = [v["ten"] for v in nt.values() if v.get("dang_nhap_luc")]
    chua = [v["ten"] for k, v in nt.items() if not v.get("dang_nhap_luc") and any(d.get("nen_tang") == k for d in dtd.get("dich") or [])]
    ra.append(_muc("dang_bai", "Đăng nhập nơi đăng", "loi" if chua else "ok",
                   (f"Có nơi đăng nhưng chưa đăng nhập: {', '.join(chua)}. " if chua else "") + (f"Đã đăng nhập: {', '.join(da)}" if da else "Chưa đăng nhập nền tảng nào"),
                   "noi-dang.html"))

    from backend.tai_ve.services import kham_pha
    chan, lan = kham_pha.bilibili_trang_thai_chan()
    ra.append(_muc("bilibili", "Bilibili", "canh_bao" if chan > 0 else "ok",
                   f"Đang bị chặn (412), nghỉ thêm khoảng {max(1, round(chan / 60))} phút" if chan > 0 else "Không bị chặn"))

    try:
        from yt_dlp.version import __version__ as ban
    except Exception:
        ban = ""
    ra.append(_muc("yt_dlp", "yt-dlp (phân tích, tải video)", "ok" if ban else "loi", f"Bản {ban}" if ban else "Không nạp được yt-dlp"))

    n = loi_ai_web.dem_moi()
    ra.append(_muc("loi_ai", "Lỗi AI web chưa xem", "canh_bao" if n else "ok", f"{n} lỗi mới" if n else "Không có lỗi mới", "log.html"))
    return ra


def _thoi_diem_sao_luu(ten: str) -> float | None:
    """Tên `autoreup-YYYYMMDD[-HHMMSS].db` thành epoch."""
    try:
        so = ten.split("-", 1)[1].rsplit(".", 1)[0]
        return datetime.strptime(so, "%Y%m%d-%H%M%S" if "-" in so else "%Y%m%d").timestamp()
    except (IndexError, ValueError):
        return None


# ---------------------------------------------------------------- hiệu quả từng công đoạn
def cong_doan(so_ngay: int = 7, items: list | None = None) -> dict:
    """Mỗi công đoạn của quy trình chuẩn trong `so_ngay` ngày, từ bản ghi công đoạn lưu ở từng video (`item["stages"]`): số lần (bản ghi xong hoặc
    lỗi có mốc trong khoảng), số lỗi, thời gian làm việc (`work`, không có thì `seconds`) trung bình / trung vị / lâu nhất / tổng, lỗi gần nhất.
    LƯU Ý: mỗi video chỉ giữ bản ghi MỚI NHẤT của mỗi công đoạn, nên lỗi rồi làm lại thành công chỉ còn tính là thành công."""
    from backend.dung_video.services import quy_trinh_chuan
    from backend.kho_video.services import kho
    tu = time.time() - so_ngay * 86400
    theo = {s.key: {"ma": s.key, "ten": s.label, "lan": 0, "loi": 0, "giay": [], "loi_gan": None} for s in quy_trinh_chuan.STAGES}
    for m in kho.list_items() if items is None else items:
        for key, rec in (m.get("stages") or {}).items():
            g = theo.get(key)
            if g is None or not isinstance(rec, dict) or rec.get("status") not in ("success", "failed"):
                continue
            luc = _thoi_diem(rec.get("at"))
            if luc is None or luc < tu:
                continue
            g["lan"] += 1
            if rec["status"] == "failed":
                g["loi"] += 1
                if not g["loi_gan"] or luc > g["loi_gan"]["luc"]:
                    g["loi_gan"] = {"luc": luc, "loi": str(rec.get("error") or "")[:200], "video": str(m.get("title") or "")[:120], "id": m.get("id")}
            giay = rec.get("work") if isinstance(rec.get("work"), (int, float)) else rec.get("seconds")
            if rec["status"] == "success" and isinstance(giay, (int, float)) and not isinstance(giay, bool) and giay >= 0:
                g["giay"].append(float(giay))
    ds = []
    for g in theo.values():
        giay = g.pop("giay")
        g.update({"ti_le_loi": round(g["loi"] / g["lan"], 3) if g["lan"] else 0, "so_do": len(giay),
                  "tb": round(statistics.fmean(giay), 1) if giay else None, "trung_vi": round(statistics.median(giay), 1) if giay else None,
                  "lau_nhat": round(max(giay), 1) if giay else None, "tong": round(sum(giay), 1)})
        if g["lan"]:
            ds.append(g)
    tong = sum(g["tong"] for g in ds) or 0
    for g in ds:
        g["ty_trong"] = round(g["tong"] / tong, 3) if tong else 0
    cham = max((g for g in ds if g["so_do"]), key=lambda g: g["tong"], default=None)
    hay_loi = max((g for g in ds if g["loi"]), key=lambda g: (g["ti_le_loi"], g["loi"]), default=None)
    for g in ds:
        g["cham_nhat"] = g is cham
        g["hay_loi_nhat"] = g is hay_loi
    return {"so_ngay": so_ngay, "cong_doan": ds, "tong_giay": round(tong, 1)}


def san_luong(so_ngay: int = 7, items: list | None = None) -> dict:
    """Đầu ra của cả chuỗi trong `so_ngay` ngày: video gốc lấy về, xử lý xong, đang lỗi, thành phẩm làm ra, thành phẩm đã đăng xong (Hoàn thành),
    và thời gian làm việc trung bình của MỘT video xử lý xong (cộng `work` các công đoạn của nó)."""
    from backend.kho_video.services import kho
    tu = time.time() - so_ngay * 86400
    trong = lambda chu: (_thoi_diem(chu) or 0) >= tu                     # noqa: E731
    lay = xong = loi = tp = dang = 0
    giay_video = []
    for m in kho.list_items() if items is None else items:
        flow = m.get("flow") if isinstance(m.get("flow"), dict) else {}
        if m.get("product"):
            tp += trong(m.get("added_at"))
            dang += bool(m.get("completed")) and trong(m.get("completed_at"))
            continue
        lay += trong(m.get("added_at"))
        if flow.get("status") == "done" and trong(flow.get("at")):
            xong += 1
            g = [r.get("work") if isinstance(r.get("work"), (int, float)) else r.get("seconds") for r in (m.get("stages") or {}).values() if isinstance(r, dict)]
            g = [float(x) for x in g if isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0]
            if g:
                giay_video.append(sum(g))
        elif flow.get("status") == "error" and trong(flow.get("at")):
            loi += 1
    return {"so_ngay": so_ngay, "lay_ve": lay, "xu_ly_xong": xong, "loi": loi, "thanh_pham": tp, "da_dang": dang,
            "giay_moi_video": round(statistics.fmean(giay_video), 1) if giay_video else None}


def tong_hop(so_ngay: int = 7) -> dict:
    so_ngay = max(1, min(int(so_ngay), 90))
    loi = {}
    ra = {"so_ngay": so_ngay, "luc": time.time()}
    for khoa, ham, mac_dinh in (("ai", ai, []), ("he_thong", he_thong, []), ("cong_doan", lambda: cong_doan(so_ngay), {}),
                                ("san_luong", lambda: san_luong(so_ngay), {})):
        ra[khoa], e = _an_toan(khoa, ham, mac_dinh)
        if e:
            loi[khoa] = e
    ra["loi"] = loi
    return ra
