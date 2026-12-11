"""Ba tầng của AutoReup, mỗi tầng một nhóm việc lịch riêng (engine ở `he_thong/lich_tang.py`).

    1. luu_tru  (tang_luu_tru): lấy video về Kho, giữ Kho. Vào: link/kênh. Ra: mục Kho có file.
    2. xu_ly    (tang_xu_ly):   xử lý video chưa xử lý trong Kho. Vào: mục Kho. Ra: thành phẩm trong Kho.
    3. studio   (tang_studio):  đăng thành phẩm và nội dung. Vào: thành phẩm trong Kho. Ra: bài đã đăng.

Luật phụ thuộc: tầng sau chỉ ĐỌC dữ liệu tầng trước qua Kho (`kho_video.kho`), tầng trước không gọi tầng sau. Xem docs/kien-truc-3-tang.md."""

from backend.tang.services import tang_luu_tru, tang_studio, tang_studio_anh_bia, tang_xu_ly


def dang_ky_tat_ca() -> None:
    for tang in (tang_luu_tru, tang_xu_ly, tang_studio, tang_studio_anh_bia):
        tang.dang_ky_viec()


# Mô tả để giao diện vẽ dải 3 tầng: vào/ra của mỗi tầng và thứ nó trao cho tầng kế (qua Kho)
MO_TA = {
    "luu_tru": {"ten": "Lưu trữ", "tom_tat": "Lấy video về Kho và giữ Kho", "vao": "Link, kênh đã lưu", "ra": "Video gốc có file trong Kho"},
    "xu_ly": {"ten": "Xử lý video", "tom_tat": "Dịch, lồng tiếng, phụ đề, dựng video", "vao": "Video gốc chưa xử lý", "ra": "Thành phẩm trong Kho"},
    "studio": {"ten": "Studio", "tom_tat": "Ảnh bìa, đăng thành phẩm và nội dung bài viết", "vao": "Thành phẩm trong Kho", "ra": "Bài đã đăng"},
}


def thong_ke() -> dict:
    """Số liệu thật của từng tầng, đọc từ Kho (một lượt). Kho tắt hoặc chưa đọc được (Firebase mất mạng) thì trả {} để giao diện hiện "–"."""
    try:
        from backend.kho_video.services import kho
        muc = kho.list_items()
        goc = [m for m in muc if not m.get("product")]
        # kho.mat_file = public_item()["missing"] nhưng chỉ kiểm file hình/tiếng; public_item còn kiểm ảnh bìa Việt, phụ đề... cho MỌI mục
        # (~5 lần đọc ổ đĩa mỗi mục: thanh bên mọi trang từng mất ~1 giây, 20/11/2026)
        mat = {id(m): kho.mat_file(m) for m in muc}
    except Exception:
        return {}
    co_file = [m for m in goc if not mat[id(m)]]
    flow = [(kho._public_flow(m) or {}).get("status") for m in co_file if not m.get("split_into")]       # video gốc đã chia không còn là nguồn xử lý: các PHẦN của nó mới tính
    thanh_pham = [m for m in muc if m.get("product") and not mat[id(m)]]
    return {
        "luu_tru": {"video_goc": len(co_file), "chua_xu_ly": sum(1 for s in flow if s in (None, "error"))},
        # `dang_xu_ly` chỉ đếm video ĐANG CHẠY; tạm dừng đếm riêng (27/11/2026: gộp hai thứ làm thanh trên ghi "Đang xử lý 1" mà không gì chạy)
        "xu_ly": {"dang_xu_ly": flow.count("running"), "tam_dung": flow.count("paused"), "da_xong": flow.count("done"), "loi": flow.count("error"),
                  "thanh_pham": len(thanh_pham)},
        "studio": {"cho_dang": sum(1 for m in thanh_pham if not m.get("completed")), "hoan_thanh": sum(1 for m in thanh_pham if m.get("completed"))},
    }
