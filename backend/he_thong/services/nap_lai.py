"""Máy có đang làm việc gì mà khởi động lại server sẽ cắt ngang không (28/11/2026, người dùng đồng ý kế hoạch "nạp code mới mà không cắt việc đang chạy").

Server chạy `uvicorn --reload` thì cứ sửa một file .py là khởi động lại NGAY, cắt cả việc đang chạy (sáng 26/11/2026: 16 lần chạy tầng Xử lý lỗi
"Server đã khởi động lại khi việc đang chạy"). Bộ canh `tools/chay_an_toan.py` thay `--reload`: thấy code đổi thì hỏi `GET /api/he-thong/ban`
(`viec_dang_chay`) và chỉ khởi động lại khi danh sách rỗng.

Mỗi nguồn kiểm riêng (`_NGUON`): nguồn nào lỗi khi kiểm thì bỏ qua nguồn đó và ghi vào `loi` (một chỗ hỏng không được chặn việc nạp code mãi).
Chỉ tính việc ĐANG làm: quy trình tạm dừng (bền qua khởi động lại, chạy tiếp được), hàng chờ lưu trên đĩa (quy trình, việc lịch) không tính.
Thêm loại việc nền mới chạy lâu thì thêm một hàm vào `_NGUON`.
Lớp chuẩn bị trước (`tu_dong_hoa/services/chuan_bi_truoc.py`) cố ý KHÔNG tính: nó chạy suốt lúc máy rảnh nên tính thì code mới chờ hàng giờ, còn bị cắt thì chỉ
mất đơn vị đang làm dở (mọi đơn vị xong đã lưu); lúc tắt server `chuan_bi_truoc.dung` tự dừng êm."""

import time


def _quy_trinh() -> list:
    from backend.tu_dong_hoa.services import quy_trinh
    ds = [f"Quy trình «{r.get('name') or 'không tên'}» đang xử lý video" for r in quy_trinh.public_runs() if r.get("status") == "running"]
    if not ds and quy_trinh._active:
        ds.append("Một quy trình đang chạy")
    return ds


def _lay_kenh() -> list:
    from backend.kho_video.services import crawl_kenh
    return [f"Đang lấy video của kênh {c.get('name') or ''}".rstrip() for c in crawl_kenh.list_crawls() if c.get("status") in ("listing", "running")]


def _luu_kho() -> list:
    from backend.kho_video.services import kho
    n = len(kho.active_jobs())
    return [f"{n} video đang lưu vào Kho (tải, chia hay nối video)"] if n else []


def _tac_vu() -> list:
    """Tác vụ lồng tiếng, chỉnh sửa, nhận dạng giọng (chạy tay hoặc của quy trình) đang chạy hay chờ chỗ."""
    from backend.shared.tac_vu import co_so_tac_vu as tv
    with tv._khoa_bien_tap:
        cac = list(tv._cac_tac_vu.values())
    dang = [t for t in cac if t.get("status") in ("queued", "running")]
    ten = {"dub": "lồng tiếng", "edit": "chỉnh sửa", "stt": "nhận dạng giọng", "track": "theo dõi vật thể", "model": "tải mô hình"}   # tác vụ chỉnh sửa không có `kind`
    return [f"Tác vụ {ten.get(t.get('kind') or 'edit', 'xử lý')} đang chạy: {(t.get('name') or '')[:60]}".rstrip(": ") for t in dang]


def _dang_bai() -> list:
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    return [f"Đang đăng bài lên {v.get('nen_tang') or 'nền tảng'}" + (" (chạy thử)" if v.get("chay_thu") else "")
            for v in list(dang._viec) if v.get("trang_thai") in ("queued", "running")]


def _viec_lich() -> list:
    from backend.he_thong.services import lich_tang
    ten = {"luu_tru": "Lưu trữ", "xu_ly": "Xử lý video", "studio": "Studio"}
    return [f"Việc lịch tầng {ten.get(t, t)} đang chạy" for t in lich_tang.TANG if lich_tang.dang_chay(t)]


def _lich_kenh() -> list:
    from backend.tu_dong_hoa.services import lich
    cur = lich._current
    return ["Tab Lịch đang lấy video từ các kênh"] if cur and cur.get("status") == "running" else []


def _bai_dang() -> list:
    from backend.tu_dong_hoa.services import bai_dang
    return ["Đang reup bài đăng (Quy trình 4)"] if any(r.get("trang_thai") == "running" for r in list(bai_dang._lan_chay)) else []


def _noi_dung() -> list:
    from backend.noi_dung.services import du_lieu
    n = du_lieu.dem_viec_mo()
    return [f"{n} việc của tab Nội dung đang chờ hay đang chạy (viết bài, tạo ảnh, đăng)"] if n else []


def _kiem_bai() -> list:
    from backend.tu_dong_hoa.services import kiem_bai_dang
    return ["Đang kiểm bài đã đăng trên nền tảng"] if kiem_bai_dang._trang_thai.get("dang_chay") else []


def _luot_xem() -> list:
    from backend.tu_dong_hoa.services import luot_xem, suc_khoe_bai
    return (["Đang đo lượt xem trên các nền tảng"] if luot_xem._chay.get("dang_chay") else []) + \
        (["Đang đọc hạn chế của bài đăng trên YouTube Studio"] if suc_khoe_bai._chay.get("dang_chay") else [])


def _binh_luan_fb() -> list:
    from backend.tu_dong_hoa.services import binh_luan_fb
    return ["Đang bình luận link YouTube trên Facebook"] if binh_luan_fb._chay.get("dang_chay") else []


def _ten_phim() -> list:
    from backend.tu_dong_hoa.services import ten_phim
    n = ten_phim.dang_lam()
    return [f"Đang đặt tên phim ở Kho ({n} việc)"] if n else []


_NGUON = (("quy_trinh", _quy_trinh), ("lay_kenh", _lay_kenh), ("luu_kho", _luu_kho), ("tac_vu", _tac_vu), ("dang_bai", _dang_bai),
          ("viec_lich", _viec_lich), ("lich_kenh", _lich_kenh), ("bai_dang", _bai_dang), ("noi_dung", _noi_dung), ("kiem_bai", _kiem_bai),
          ("luot_xem", _luot_xem), ("binh_luan_fb", _binh_luan_fb), ("ten_phim", _ten_phim))


def viec_dang_chay() -> dict:
    """{ban, viec: [câu mô tả], loi: [nguồn không kiểm được], luc}. `ban` = còn việc đang chạy (khởi động lại lúc này sẽ cắt nó)."""
    viec, loi = [], []
    for ma, ham in _NGUON:
        try:
            viec += ham()
        except Exception as e:                      # một nguồn hỏng không được chặn việc nạp code mãi: bỏ qua, ghi lại để biết
            loi.append(f"{ma}: {type(e).__name__}: {str(e)[:120]}")
    return {"ban": bool(viec), "viec": viec, "loi": loi, "luc": time.time()}
