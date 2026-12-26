"""TẦNG 1 — LƯU TRỮ: lấy video về Kho và giữ Kho (kênh đã lưu, chỉ mục Kho, file video). Không dựng, không đăng.

Việc lịch của tầng này (đăng ký vào `he_thong.lich_tang`): quét các kênh đã bật ở tab Lịch, hoặc lấy video mới của MỘT kênh.
Nhập các module nặng muộn (trong hàm) để import tầng không kéo cả Kho khi khởi động."""

import time

from fastapi import HTTPException

from backend.he_thong.services import lich_tang
from backend.tang.services import cho_xong

TANG = "luu_tru"
NGUONG_MAC_DINH = 2           # "tự lấy thêm video cũ" khi kênh còn ít hơn chừng này video chưa xử lý (người dùng 20/11/2026: "ít hơn 2")
LO_VIDEO_CU = 30              # số video cũ xem mỗi vòng (một trang danh sách Bilibili); dừng ngay khi đã lưu đủ
VONG_VIDEO_CU = 3             # tối đa số vòng mỗi lần chạy (90 video cũ), còn thiếu thì lần chạy sau đi tiếp từ mốc đã quét


def _quet_kenh(_tham_so: dict) -> dict:
    """Lấy video từ các kênh bật ở tab Lịch rồi CHỜ xong để ghi kết quả thật; lỗi 422 nếu chưa có kênh nào bật. Tab Lịch tự báo quy trình `after_crawl`."""
    from backend.tang.services import gioi_han_kho
    from backend.tu_dong_hoa.services import lich
    chan = gioi_han_kho.chan_lay_video()          # ổ chứa Kho gần đầy: không lấy gì
    if chan:
        return chan
    cac_chan = [gioi_han_kho.chan_lay_video(k) for k in lich.kenh_dang_bat()]
    if cac_chan and all(cac_chan):                # mọi kênh bật ở tab Lịch đều đủ video chưa xử lý (theo quy trình của kênh): không lấy gì
        return {**cac_chan[0], "ghi_chu": f"Mọi kênh bật ở tab Lịch đều đã đủ video chưa xử lý, ví dụ: {cac_chan[0]['ghi_chu']}"}
    lan = lich.run_now("auto")
    mat = {**lan, "status": "khong_ro", "finished_at": time.time()}
    cuoi = cho_xong.cho(lambda: lich.lan_chay(lan["id"]) or mat, lambda t: t.get("finished_at") is not None)
    if cuoi.get("status") == "running":
        return {"trang_thai": "van_chay", "ghi_chu": "Quá thời gian chờ, vẫn đang lấy video: xem kết quả ở tab Lịch."}
    if cuoi.get("status") == "khong_ro":
        return {"trang_thai": "khong_ro", "ghi_chu": "Lần lấy đã bị lần khác thay nên không đọc được kết quả: xem ở tab Lịch."}
    cac_kenh = cuoi.get("items") or []
    if cuoi.get("status") == "error":
        raise HTTPException(500, f"Lần lấy video dừng vì lỗi: {cuoi.get('error') or 'không rõ'}")
    if cac_kenh and all(k.get("status") == "error" for k in cac_kenh):
        raise HTTPException(500, "Mọi kênh đều lỗi: " + "; ".join(f"{k.get('name')}: {str(k.get('error'))[:80]}" for k in cac_kenh[:3]))
    kq = {"trang_thai": "da_huy" if cuoi.get("status") == "cancelled" else "xong", "kenh": len(cac_kenh),
          "luu": sum(k.get("saved") or 0 for k in cac_kenh), "bo_qua": sum(k.get("skipped") or 0 for k in cac_kenh), "loi": sum(k.get("failed") or 0 for k in cac_kenh)}
    kenh_loi = [f"{k.get('name')}: {str(k.get('error'))[:80]}" for k in cac_kenh if k.get("status") == "error"]
    if kenh_loi:
        kq["kenh_loi"] = kenh_loi[:3]
    return kq


def _kiem_tra_crawl(tham_so: dict) -> dict:
    from backend.kho_video.services.kenh import PROFILE_LIST_UNSUPPORTED, _load_profiles
    ma = str(tham_so.get("profile_id") or "").strip()
    kenh = next((p for p in _load_profiles() if p.get("id") == ma), None)
    if not kenh:
        raise HTTPException(422, "Kênh không có trong tab Kênh đã lưu.")
    if kenh.get("platform") in PROFILE_LIST_UNSUPPORTED:
        raise HTTPException(422, "Nền tảng này chưa lấy được danh sách video của kênh.")
    try:
        gioi_han = int(tham_so.get("limit") or 20)
    except (TypeError, ValueError):
        raise HTTPException(422, "Số video phải là số nguyên.") from None
    if not 1 <= gioi_han <= 200:
        raise HTTPException(422, "Số video mỗi lần phải từ 1 đến 200.")
    try:
        nguong = NGUONG_MAC_DINH if tham_so.get("nguong") in (None, "") else int(tham_so["nguong"])   # 0 là sai, không thành mặc định
    except (TypeError, ValueError):
        raise HTTPException(422, "Ngưỡng lấy thêm phải là số nguyên.") from None
    if not 1 <= nguong <= 20:
        raise HTTPException(422, "Ngưỡng lấy thêm phải từ 1 đến 20 video.")
    # `bo_qua_khi_du` (21/11/2026, người dùng: "thêm công tắc mặc định bật, nếu video trong kho của kênh hiện tại còn 2 video thì không cần lấy thêm"):
    # thiếu khoá (việc tạo trước ngày này) cũng là BẬT
    return {"profile_id": ma, "limit": gioi_han, "tu_bo_sung": bool(tham_so.get("tu_bo_sung")), "nguong": nguong,
            "bo_qua_khi_du": tham_so.get("bo_qua_khi_du") is not False}


def la_chua_xu_ly(m: dict) -> bool:
    """Video gốc CÒN FILE mà tầng Xử lý còn lấy được (cùng điều kiện quy trình chọn video: chưa có dấu quy trình, hoặc lỗi còn lượt thử;
    không tính thành phẩm, video đã chia / Hoàn thành / dọn / loại bỏ). Dùng chung cho ngưỡng từng kênh và giới hạn tồn theo quy trình (`gioi_han_kho`)."""
    from backend.kho_video.services import kho
    from backend.tu_dong_hoa.services import quy_trinh
    if m.get("product") or m.get("excluded") or m.get("archived") or m.get("completed") or m.get("split_into"):
        return False
    return quy_trinh._eligible(kho._public_flow(m)) and not kho.mat_file(m)


def dem_chua_xu_ly(kenh: dict) -> int:
    """Số video gốc chưa xử lý (`la_chua_xu_ly`) của kênh. Video thuộc kênh khi gắn đúng kênh đã lưu (`profile_id`) hoặc cùng nền tảng
    và tên kênh."""
    from backend.kho_video.services import kho
    n = 0
    for m in kho.list_items():
        cua_kenh = m.get("profile_id") == kenh.get("id") or (
            (m.get("platform") or "") == (kenh.get("platform") or "") and (m.get("channel") or "") == (kenh.get("name") or ""))
        if cua_kenh and la_chua_xu_ly(m):
            n += 1
    return n


def _lay_them_video_cu(kenh: dict, tham_so: dict) -> dict:
    """Kênh còn ít hơn `nguong` video chưa xử lý thì đi tiếp xuống video CŨ (từ mốc `crawled_to` của lần trước) và lưu cho đủ, tối đa
    VONG_VIDEO_CU vòng mỗi lần chạy. Trả {nguong, con, can, luu, het, tu, [loi], [van_chay]}: `het` = đã quét tới cuối kênh."""
    from backend.kho_video.services import crawl_kenh
    from backend.kho_video.services.kenh import _load_profiles
    nguong = int(tham_so.get("nguong") or NGUONG_MAC_DINH)
    con = dem_chua_xu_ly(kenh)
    ra = {"nguong": nguong, "con": con, "can": max(0, nguong - con), "luu": 0, "het": False}
    if con >= nguong:
        return ra
    from backend.tang.services import gioi_han_kho
    con_kho = gioi_han_kho.con_duoc_lay(kenh)      # giới hạn tồn theo quy trình (đỡ tốn ổ cứng) chặt hơn thì chỉ lấy cho vừa nó
    if con_kho is not None and con_kho < ra["can"]:
        ra["can"], ra["gioi_han_kho"] = con_kho, True
        if con_kho <= 0:
            return ra
    for _ in range(VONG_VIDEO_CU):
        moi = next((p for p in _load_profiles() if p.get("id") == kenh["id"]), kenh)    # mốc vừa được lần lấy trước cập nhật
        tu = max(int(moi.get("crawled_to") or 0), int(tham_so.get("limit") or 0))
        ra.setdefault("tu", tu)
        lan = crawl_kenh.start_crawl(moi, LO_VIDEO_CU, tu, cu=True, toi_da_luu=ra["can"] - ra["luu"])
        mat = {**lan, "status": "khong_ro"}
        cuoi = cho_xong.cho(lambda: crawl_kenh.crawl_state(lan["id"]) or mat, lambda t: t.get("status") not in ("listing", "running"))
        ra["luu"] += cuoi.get("saved") or 0
        ra["het"] = bool(cuoi.get("het"))
        if cuoi.get("status") in ("listing", "running"):
            ra["van_chay"] = True
            break
        if cuoi.get("status") != "done":
            ra["loi"] = (cuoi.get("error") or "Lần lấy video cũ bị huỷ hoặc không đọc được kết quả")[:200]
            break
        if ra["luu"] >= ra["can"] or ra["het"] or not cuoi.get("total"):
            break
    return ra


def _crawl_mot_kenh(tham_so: dict) -> dict:
    from backend.kho_video.services import crawl_kenh
    from backend.kho_video.services.kenh import _load_profiles
    kenh = next((p for p in _load_profiles() if p.get("id") == tham_so["profile_id"]), None)
    if not kenh:
        raise HTTPException(404, "Kênh đã bị xoá khỏi tab Kênh đã lưu.")
    from backend.tang.services import gioi_han_kho
    chan = gioi_han_kho.chan_lay_video(kenh)      # ổ gần đầy, hoặc quy trình của kênh đã đủ video chưa xử lý: không lấy gì
    if chan:
        return chan
    if tham_so.get("bo_qua_khi_du") is not False:      # kênh còn đủ video chưa xử lý: không lấy gì (đỡ tốn ổ đĩa và lượt gọi nền tảng)
        nguong = int(tham_so.get("nguong") or NGUONG_MAC_DINH)
        con = dem_chua_xu_ly(kenh)
        if con >= nguong:
            return {"trang_thai": "du_video", "con": con, "nguong": nguong,
                    "ghi_chu": f"Kênh còn {con} video chưa xử lý trong Kho (từ {nguong} trở lên thì không lấy thêm)."}
    con_kho = gioi_han_kho.con_duoc_lay(kenh)      # chỉ lấy cho vừa giới hạn theo quy trình (0 = không giới hạn ở start_crawl)
    lan = crawl_kenh.start_crawl(kenh, int(tham_so["limit"]), 0, toi_da_luu=con_kho or 0) if con_kho else crawl_kenh.start_crawl(kenh, int(tham_so["limit"]), 0)
    mat = {**lan, "status": "khong_ro"}
    cuoi = cho_xong.cho(lambda: crawl_kenh.crawl_state(lan["id"]) or mat, lambda t: t.get("status") not in ("listing", "running"))
    if cuoi.get("status") in ("listing", "running"):
        return {"trang_thai": "van_chay", "ghi_chu": "Quá thời gian chờ, vẫn đang lấy video: xem kết quả ở tab Kênh đã lưu."}
    if cuoi.get("status") == "khong_ro":
        return {"trang_thai": "khong_ro", "ghi_chu": "Lần lấy đã bị đẩy khỏi bộ nhớ nên không đọc được kết quả."}
    if cuoi.get("status") == "error":
        raise HTTPException(500, f"Lấy video từ kênh {kenh.get('name') or ''} lỗi: {cuoi.get('error') or 'không rõ'}")
    kq = {"trang_thai": "da_huy" if cuoi.get("status") == "cancelled" else "xong", "tong": cuoi.get("total"), "luu": cuoi.get("saved"),
          "bo_qua": cuoi.get("skipped"), "loi": cuoi.get("failed")}
    if cuoi.get("o_dia_day"):                            # lượt quét dừng giữa chừng vì ổ gần đầy (crawl_kenh)
        kq.update(trang_thai="o_dia_day", ghi_chu=cuoi["o_dia_day"])
    if cuoi.get("status") == "done":
        if tham_so.get("tu_bo_sung"):                  # kênh sắp hết video để xử lý: lấy thêm video cũ cho đủ ngưỡng
            kq["bo_sung"] = _lay_them_video_cu(kenh, tham_so)
        from backend.tu_dong_hoa.services import quy_trinh
        quy_trinh.notify_crawl_done()      # các quy trình kiểu "sau khi lấy video xong" đến hạn ngay, như khi tab Lịch lấy xong
    return kq


# ---------------------------------------------------------------- tự dọn video Hoàn thành (21/11/2026)
DON_SAU_NGAY_MAC_DINH = 1     # 21/11/2026 là 7 ngày; 27/11/2026 người dùng giảm còn 1 ngày, kèm điều kiện kiểm bài THẬT trên nền tảng trước khi dọn


def _kiem_tra_don(tham_so: dict) -> dict:
    try:
        so_ngay = DON_SAU_NGAY_MAC_DINH if tham_so.get("so_ngay") in (None, "") else int(tham_so["so_ngay"])   # 0 là sai, không thành mặc định
    except (TypeError, ValueError):
        raise HTTPException(422, "Số ngày phải là số nguyên.") from None
    if not 1 <= so_ngay <= 365:
        raise HTTPException(422, "Số ngày phải từ 1 đến 365.")
    return {"so_ngay": so_ngay}


def _don_hoan_thanh(tham_so: dict) -> dict:
    """Dọn các video đã Hoàn thành từ `so_ngay` ngày trở lên, đúng như nút "Dọn dẹp Hoàn thành" của Kho (`kho.clean_completed`): XOÁ thành phẩm và mọi
    file của video gốc, GIỮ hồ sơ video gốc (link, khoá, tên, kênh, ảnh bìa) đánh dấu `archived` nên lấy video về Kho sau này bỏ qua, không tải lại
    (người dùng: "dọn dẹp video nhưng vẫn giữ lại link để sau này crawl video vào kho không bị quét lại"). KHÔNG hoàn tác.
    Từ 27/11/2026 chỉ dọn video mà MỌI thành phẩm đã được thấy THẬT trên mọi nền tảng cần đăng (`kiem_bai_dang`: mở YouTube / TikTok Studio /
    Business Suite để xem bài); thiếu bài, chưa công khai hoặc không kiểm được thì giữ nguyên và kể trong `chua_dang_du_ds` để người dùng đăng lại."""
    from backend.kho_video.services import don_kho
    from backend.kho_video.services import kho
    from backend.tu_dong_hoa.services import kiem_bai_dang
    so_ngay = int(tham_so.get("so_ngay") or DON_SAU_NGAY_MAC_DINH)
    cac_muc = kho.list_items()
    ds = don_kho.ung_vien_hoan_thanh_qua(cac_muc, so_ngay)
    kq = {"trang_thai": "xong", "so_ngay": so_ngay, "don": 0, "thanh_pham": 0, "giai_phong": 0,
          "chua_du_ngay": ds["chua_du_ngay"], "khong_ro_ngay": ds["khong_ro_ngay"], "chua_dang_du": 0, "chua_dang_du_ds": []}
    # Kiểm bài THẬT trên nền tảng (27/11/2026) cho mọi video Hoàn thành, không chỉ video đủ ngày: video còn mới cũng được cảnh báo sớm để người dùng
    # kịp đăng lại. Mỗi nơi đăng chỉ mở trang một lần nên kiểm thêm video không tốn thêm lượt mở trang.
    tp_theo_goc = kiem_bai_dang.thanh_pham_hoan_thanh(cac_muc)
    ket = kiem_bai_dang.kiem([tp for cac_tp in tp_theo_goc.values() for tp in cac_tp]) if tp_theo_goc else {}

    def da_len_du(ma_goc: str) -> bool:
        cac_tp = tp_theo_goc.get(ma_goc) or []
        return bool(cac_tp) and all((ket.get(tp["id"]) or {}).get("du") for tp in cac_tp)

    duoc_don = [u for u in ds["items"] if da_len_du(u["id"])]
    for u in ds["items"]:
        if da_len_du(u["id"]):
            continue
        cac_tp = tp_theo_goc.get(u["id"]) or []
        ly_do = " · ".join(f"«{tp.get('title') or ''}»: {kiem_bai_dang.mo_ta_thieu(ket.get(tp['id']) or {})}"
                           for tp in cac_tp if not (ket.get(tp["id"]) or {}).get("du")) or "không có thành phẩm nào để kiểm bài đăng"
        kq["chua_dang_du"] += 1
        if len(kq["chua_dang_du_ds"]) < 20:
            kq["chua_dang_du_ds"].append({"id": u["id"], "title": u.get("title") or "", "ly_do": ly_do[:400]})
    kq["da_kiem"] = len(ket)
    if duoc_don:
        r = kho.clean_completed([u["id"] for u in duoc_don])
        kq.update(don=r.get("cleaned") or 0, thanh_pham=r.get("products") or 0, giai_phong=r.get("freed") or 0, bo_qua=len(r.get("skipped") or []))
    return kq


def dang_ky_viec() -> None:
    lich_tang.dang_ky(TANG, "quet_kenh", _quet_kenh, "Lấy video mới từ mọi kênh đã bật ở tab Lịch về Kho")
    lich_tang.dang_ky(TANG, "crawl_mot_kenh", _crawl_mot_kenh, "Lấy video mới của MỘT kênh đã lưu về Kho",
                      kiem_tra=_kiem_tra_crawl, tham_so_mau={"profile_id": "<mã kênh>", "limit": 20, "tu_bo_sung": False, "nguong": NGUONG_MAC_DINH,
                                                             "bo_qua_khi_du": True})
    lich_tang.dang_ky(TANG, "don_hoan_thanh", _don_hoan_thanh, "Dọn video đã Hoàn thành sau N ngày (xoá file, giữ link để không tải lại)",
                      kiem_tra=_kiem_tra_don, tham_so_mau={"so_ngay": DON_SAU_NGAY_MAC_DINH})
