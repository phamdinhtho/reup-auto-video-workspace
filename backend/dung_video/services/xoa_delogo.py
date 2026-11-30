"""Xoá chữ / logo trên hình bằng `delogo` của ffmpeg (lấp vùng bằng cách nội suy từ điểm ảnh NGAY NGOÀI vùng), thay cho làm mờ từ 20/11/2026.

Người dùng: "làm mờ vẫn còn chữ mờ mờ tôi không thích, tôi muốn xử lý như video gốc", rồi "nói chung toàn bộ kỹ thuật che làm mờ thì thay bằng delogo". Đã thử
trên khung thật (docs/memory/chinh-sua-tu-dong.md): delogo xoá sạch logo góc; với dải phụ đề rộng, phần lấp thành vệt sọc dọc (mỗi cột nội suy giữa hàng trên
và hàng dưới), làm mịn nhẹ SAU khi xoá thì hết sọc mà không còn dáng chữ. Chạy trong cùng lệnh ffmpeg nên không chậm thêm như cách OpenCV từng khung.

Giá trị `mode: "blur"` đã lưu trong cấu hình quy trình GIỮ NGUYÊN (đổi giá trị sẽ đổi chữ ký công đoạn Chỉnh sửa/Dựng video và mọi video đã làm thành
"cần làm lại"); chỉ cách dựng của nó đổi sang xoá bằng delogo, giao diện ghi "Xoá"."""

TI_LE_LAM_MIN = 6           # vùng rộng gấp chừng này lần chiều cao (dải phụ đề, dòng chữ dài) thì làm mịn thêm sau delogo để hết vệt sọc
CAO_TOI_THIEU_LAM_MIN = 16  # thấp hơn thì không làm mịn (boxblur trên kênh màu 4:2:0 chỉ còn nửa chiều cao, quá thấp ffmpeg từ chối cả lệnh)
NGANG_SIGMA = 0.25          # `lam_min_ngang`: độ mờ ngang theo chiều cao vùng...
NGANG_SIGMA_DOC = 0.04      # ...và độ mờ dọc (nhẹ, giữ chuyển màu trên xuống)


def vung_delogo(x: int, y: int, w: int, h: int, rong: int, cao: int) -> tuple | None:
    """(x, y, w, h) đưa cho delogo: lọt trong khung và cách mép ít nhất 1 điểm (delogo cần một hàng điểm ảnh bên ngoài để nội suy).
    None nếu sau khi thu vào còn quá nhỏ."""
    x0, y0 = max(1, int(x)), max(1, int(y))
    x1, y1 = min(int(rong) - 1, int(x) + int(w)), min(int(cao) - 1, int(y) + int(h))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return x0, y0, x1 - x0, y1 - y0


def lam_min(w: int, h: int) -> str:
    """`,boxblur=...` làm mịn phần lấp của vùng rộng (hết vệt sọc dọc); chuỗi rỗng với vùng không đủ rộng hoặc quá thấp."""
    if w < TI_LE_LAM_MIN * h or h < CAO_TOI_THIEU_LAM_MIN:
        return ""
    r = min(round(h / 8), h // 4 - 1)                      # kênh màu chỉ cao h/2: bán kính phải dưới h/4
    return f",boxblur=luma_radius={r}:luma_power=2" if r >= 1 else ""


def lam_min_ngang(h: int) -> str:
    """`,gblur=...` làm mờ MẠNH theo chiều ngang, nhẹ theo chiều dọc: xoá vệt sọc dọc của phần lấp (mỗi cột nội suy giữa hàng trên và hàng dưới) mà vẫn giữ
    chuyển màu từ trên xuống. Dùng cho dải phụ đề gốc (`che_phu_de`, 30/11/2026), nơi mặt nạ chỉ để lộ hộp quanh câu nên làm mờ không lan ra ngoài."""
    if h < CAO_TOI_THIEU_LAM_MIN:
        return ""
    return f",gblur=sigma={max(3, round(h * NGANG_SIGMA))}:sigmaV={max(1, round(h * NGANG_SIGMA_DOC))}"


def bo_loc_vung(nguon: str, ra: str, x: int, y: int, w: int, h: int, rong: int, cao: int, min_ngang: bool = False) -> str:
    """Một bước lọc: từ hình ĐẦY ĐỦ `nguon` (rong x cao) ra đúng vùng (x, y, w, h) đã xoá chữ, cỡ w x h, mang nhãn `ra`. Xoá trên hình đầy đủ rồi mới cắt
    để delogo lấy được điểm ảnh thật ngay ngoài vùng; vùng rộng thì làm mịn thêm (`lam_min`), hoặc `min_ngang` thì luôn làm mờ theo chiều ngang
    (`lam_min_ngang`)."""
    v = vung_delogo(x, y, w, h, rong, cao)
    xoa = f"delogo=x={v[0]}:y={v[1]}:w={v[2]}:h={v[3]}," if v else ""
    return f"{nguon}{xoa}crop={w}:{h}:{x}:{y}{lam_min_ngang(h) if min_ngang else lam_min(w, h)}{ra}"


def lap_tu_vien(khung, x1: int, y1: int, x2: int, y2: int) -> None:
    """Bản OpenCV/numpy của cùng ý tưởng cho vùng DI ĐỘNG (che theo vật thể, xử lý từng khung): lấp hộp [x1:x2, y1:y2] bằng nội suy từ hàng/cột điểm ảnh
    ngay ngoài hộp, điểm gần cạnh nào thì nghiêng theo cạnh đó, rồi làm mịn nhẹ. Sửa tại chỗ `khung` (ảnh BGR uint8). Hộp chạm mép khung thì dùng hàng/cột
    sát mép bên trong."""
    import cv2
    import numpy as np

    cao, rong = khung.shape[:2]
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(rong, x2), min(cao, y2)
    w, h = x2 - x1, y2 - y1
    if w < 2 or h < 2:
        return
    trai = khung[y1:y2, max(0, x1 - 1)].astype(np.float32)                 # (h, 3)
    phai = khung[y1:y2, min(rong - 1, x2)].astype(np.float32)
    tren = khung[max(0, y1 - 1), x1:x2].astype(np.float32)                 # (w, 3)
    duoi = khung[min(cao - 1, y2), x1:x2].astype(np.float32)
    u = ((np.arange(w, dtype=np.float32) + 1) / (w + 1))[None, :, None]    # vị trí ngang trong hộp (0..1)
    v = ((np.arange(h, dtype=np.float32) + 1) / (h + 1))[:, None, None]
    ngang = trai[:, None, :] * (1 - u) + phai[:, None, :] * u              # nội suy giữa cột trái và cột phải
    doc = tren[None, :, :] * (1 - v) + duoi[None, :, :] * v                # nội suy giữa hàng trên và hàng dưới
    dx = np.minimum(u, 1 - u) * w                                          # khoảng cách tới cạnh trái/phải gần nhất (điểm ảnh)
    dy = np.minimum(v, 1 - v) * h
    wn, wd = 1.0 / np.maximum(dx, 0.5), 1.0 / np.maximum(dy, 0.5)
    lap = (ngang * wn + doc * wd) / (wn + wd)
    k = max(3, (min(w, h) // 8) | 1)
    khung[y1:y2, x1:x2] = cv2.blur(np.clip(lap, 0, 255).astype(np.uint8), (k, k))
