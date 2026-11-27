"""Giới hạn tồn trong CẢ Kho để đỡ tốn ổ cứng (26/11/2026, người dùng: "nếu trong kho chưa xử lý đã có 2 video rồi thì không cần lấy thêm
nữa, vì hiện tại ổ cứng đang ít dung lượng", rồi "tương tự cho các quy trình khác như tầng xử lý").

- `chua_xu_ly`: tầng Lưu trữ KHÔNG lấy video mới khi cả Kho (mọi kênh cộng lại) đã có từ N video gốc chưa xử lý, và mỗi lần lấy chỉ lấy
  cho đủ N. Khác ngưỡng `nguong` / `bo_qua_khi_du` của từng việc "Lấy video một kênh" (chỉ đếm video của MỘT kênh: 5 kênh ngưỡng 2 vẫn có
  thể dồn 10 video chưa xử lý). Cả hai cùng áp dụng.
- `cho_dang`: lần chạy TỰ ĐỘNG của quy trình (việc lịch tầng Xử lý và lịch riêng của quy trình) KHÔNG xử lý video mới khi cả Kho (mọi quy
  trình cộng lại) đã có từ N thành phẩm chờ đăng, và mỗi lần chỉ xử lý cho đủ N. Chạy tay (tab Chạy thủ công, nút Chạy) không bị chặn vì là
  người dùng tự chọn; làm nốt thành phẩm dở cũng không bị chặn.

0 = tắt (mặc định, để máy khác và test không đổi hành vi). Cấu hình ở `data/gioi_han_kho.json`, API `GET/PUT /api/tang/gioi-han-kho`."""

from fastapi import HTTPException

from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

FILE = THU_MUC_DU_LIEU / "gioi_han_kho.json"
KHOA = ("chua_xu_ly", "cho_dang")
MAC_DINH = {"chua_xu_ly": 0, "cho_dang": 0}
TOI_DA = 50


def doc() -> dict:
    try:
        d = doc_json(FILE, "giới hạn tồn Kho") or {}
    except HTTPException:
        d = {}                                  # file hỏng: coi như tắt, không chặn việc lấy / xử lý video
    out = dict(MAC_DINH)
    for k in KHOA:
        try:
            v = int(d.get(k, 0))
        except (TypeError, ValueError):
            v = 0
        out[k] = v if 0 <= v <= TOI_DA else 0
    return out


def ghi(patch: dict) -> dict:
    cu = doc()
    for k in KHOA:
        if k not in patch or patch[k] is None:
            continue
        try:
            v = int(patch[k])
        except (TypeError, ValueError):
            raise HTTPException(422, "Giới hạn phải là số nguyên.") from None
        if not 0 <= v <= TOI_DA:
            raise HTTPException(422, f"Giới hạn phải từ 0 (tắt) đến {TOI_DA}.")
        cu[k] = v
    ghi_json(FILE, cu, "giới hạn tồn Kho")
    return cu


def dem_chua_xu_ly() -> int:
    """Số video gốc chưa xử lý của CẢ Kho, cùng điều kiện với ngưỡng từng kênh (`tang_luu_tru.la_chua_xu_ly`)."""
    from backend.kho_video.services import kho
    from backend.tang.services import tang_luu_tru
    return sum(1 for m in kho.list_items() if tang_luu_tru.la_chua_xu_ly(m))


def dem_cho_dang() -> int:
    """Số thành phẩm CHỜ ĐĂNG của CẢ Kho (mọi quy trình), cùng cách đếm với khâu Đăng của Điều phối."""
    from backend.tang.services import tang_xu_ly
    return tang_xu_ly.dem_thanh_pham_cho_dang(None)


def con_duoc_lay() -> int | None:
    """Còn được lấy thêm bao nhiêu video (None = không giới hạn)."""
    n = doc()["chua_xu_ly"]
    return None if n <= 0 else max(0, n - dem_chua_xu_ly())


def con_duoc_xu_ly() -> int | None:
    """Lần chạy tự động còn được xử lý thêm bao nhiêu video mới (None = không giới hạn)."""
    n = doc()["cho_dang"]
    return None if n <= 0 else max(0, n - dem_cho_dang())


def chan_lay_video() -> dict | None:
    """Kết quả "không lấy" cho việc lấy video khi ổ chứa Kho gần đầy (`kho.O_DIA_LAY_TOI_THIEU`) hoặc cả Kho đã đủ video chưa xử lý, None nếu còn được lấy."""
    from backend.kho_video.services import kho
    het = kho.thieu_cho(kho.O_DIA_LAY_TOI_THIEU)
    if het:
        return {"trang_thai": "o_dia_day", "ghi_chu": f"{het}: không lấy video mới. Giải phóng chỗ bằng cách đăng rồi dọn video Hoàn thành, hoặc loại bỏ video không dùng."}
    n = doc()["chua_xu_ly"]
    if n <= 0:
        return None
    con = dem_chua_xu_ly()
    if con < n:
        return None
    return {"trang_thai": "du_video_kho", "con": con, "gioi_han": n,
            "ghi_chu": f"Cả Kho còn {con} video chưa xử lý (từ {n} trở lên thì không lấy thêm, để đỡ tốn ổ cứng)."}


def trang_thai() -> dict:
    cfg = doc()
    return {**cfg, "dang_chua_xu_ly": dem_chua_xu_ly(), "dang_cho_dang": dem_cho_dang(), "toi_da": TOI_DA}
