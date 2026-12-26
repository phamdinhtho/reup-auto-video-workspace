"""Ghi lỗi của các AI web chat (DeepSeek, ChatGPT, Claude, Gemini, Grok, Qwen, Meta AI) vào bảng SQLite `loi_ai_web` (data/autoreup.db).

Vì sao có: các AI này được điều khiển qua trang web thật bằng bộ chọn phần tử (selector), nên mỗi lần AI đổi giao diện là khả năng cao
lỗi (không thấy ô chat, không thấy nút gửi, câu trả lời không đọc được...). Lỗi được ghi lại để biểu tượng ở thanh trên hiện ngay,
người dùng mở xem chi tiết, sao chép gửi cho Claude sửa, rồi đánh dấu "đã sửa" hoặc xoá.

Cách gắn: `@theo_doi("deepseek", "hỏi")` bọc quanh hàm vào của từng module (ask, ocr_images, nghe_am_thanh...). Bọc chỉ GHI RỒI NÉM LẠI
đúng lỗi cũ, không đổi hành vi nào của hàm; ghi lỗi hỏng thì bỏ qua lặng lẽ (không bao giờ làm hỏng việc đang chạy).

Không ghi: hết lượt / hết hạn mức (không phải lỗi code), AI từ chối vì chính sách nội dung (`GeminiTuChoi`), đang bận / đang nghỉ / đang mở cửa sổ đăng nhập, chưa đăng nhập hoặc phiên hết hạn (người dùng
tự đăng nhập lại), người dùng huỷ hoặc tạm dừng. Lỗi trùng (cùng nguồn, thao tác, loại, thông báo) gộp một dòng và tăng `so_lan`; dòng
đã đánh dấu "đã sửa" mà lỗi lại thì mở lại thành "mới" (để biết bản sửa chưa hiệu quả)."""

import functools
import inspect
import logging
import re
import threading
import time
import traceback
from pathlib import Path

nhat_ky = logging.getLogger("autoreup.loi_ai_web")

NGUON_HOP_LE = ("deepseek", "chatgpt", "claude", "gemini", "grok", "qwen", "meta")
TRANG_THAI = ("moi", "da_sua")
THONG_BAO_TOI_DA = 400
CHI_TIET_TOI_DA = 4000
CHAN_DOAN_TOI_DA = 1500        # dòng "Chẩn đoán" (thuộc tính `chan_doan` của lỗi) trong chi tiết
SO_DONG_TOI_DA = 300           # quá số này thì xoá bớt dòng "đã sửa" cũ nhất, rồi dòng cũ nhất
GOC = Path(__file__).resolve().parents[3]     # thư mục dự án, để rút đường dẫn trong dấu vết về dạng tương đối

_khoa = threading.Lock()

# Lỗi KHÔNG phải do giao diện đổi / lỗi code: bỏ qua (so khớp trên chữ thường của câu báo lỗi hoặc tên lớp lỗi).
_BO_QUA_TEN_LOP = ("hethanmuc", "hetluot", "pending", "tuchoi")   # tuchoi: AI từ chối vì chính sách nội dung (GeminiTuChoi, lỗi #57), sửa code không giúp được
_BO_QUA_CAU = (
    "hết lượt", "hết hạn mức", "đang nghỉ", "đang bận", "đang mở cửa sổ đăng nhập", "chưa đăng nhập", "phiên đã hết hạn",
    "đã huỷ", "đã hủy", "bị huỷ", "bị hủy", "tạm dừng", "cancel",
    # AI tự báo lỗi của máy chủ nó thay cho câu trả lời (Meta "Đã xảy ra lỗi. Vui lòng thử lại.", Gemini "I seem to be encountering an error", lỗi #98, #99),
    # sau khi đã thử lại ở cuộc trò chuyện mới: như Qwen quá tải ("đang bận"), sửa code không giúp được
    "lỗi phía máy chủ",
)
_GIAO_DIEN = ("giao diện", "không thấy ô chat", "không thấy nút", "không đặt được con trỏ", "không gõ được",
              "không tìm thấy nút", "không tìm thấy ô", "không bấm được", "không dán được", "selector", "phần tử")
_TRA_LOI = ("sai định dạng", "không phản hồi", "câu trả lời", "trả về", "không đọc được", "rỗng")


def phan_loai(loi: BaseException) -> str | None:
    """'giao_dien' | 'tra_loi' | 'khac', hoặc None nếu lỗi không đáng ghi (hết lượt, bận, chưa đăng nhập, huỷ).
    Chỉ xét phần ĐỨNG TRƯỚC đoạn trích câu trả lời ("nhận được ..."): chữ trong đó là của AI hoặc của bản tóm tắt, không nói gì về loại lỗi.
    Đã gặp 17/11/2026: "ChatGPT trả về kết quả sai định dạng (nhận được ..., mảng JSON: 498 phần tử ...)" bị xếp "nghi giao diện đổi" vì chữ
    "phần tử"; một câu thoại có chữ "đã huỷ" / "tạm dừng" trong đoạn trích cũng sẽ làm lỗi bị bỏ qua không ghi."""
    cau = str(loi or "").lower().split("nhận được", 1)[0]
    ten = type(loi).__name__.lower()
    if any(k in ten for k in _BO_QUA_TEN_LOP) or any(k in cau for k in _BO_QUA_CAU):
        return None
    if any(k in cau for k in _GIAO_DIEN):
        return "giao_dien"
    if any(k in cau for k in _TRA_LOI):
        return "tra_loi"
    return "khac"


def _dau_vet(nguon: str, thao_tac: str, loai: str, thong_bao: str) -> str:
    """Khoá gộp lỗi trùng: số (giây chờ, thứ tự ảnh...) và khoảng trắng thừa không làm thành lỗi khác."""
    chuan = re.sub(r"\d+", "#", " ".join(thong_bao.lower().split()))[:160]
    return f"{nguon}|{thao_tac}|{loai}|{chuan}"


def _dau_vet_goi(loi: BaseException, toi_da: int = 6) -> str:
    """Vài khung cuối của traceback dạng `đường/dẫn.py:dòng trong hàm`, đường dẫn tương đối dự án (không lộ tên người dùng)."""
    dong = []
    for kh in traceback.extract_tb(loi.__traceback__)[-toi_da:]:
        try:
            duong = str(Path(kh.filename).resolve().relative_to(GOC)).replace("\\", "/")
        except Exception:                                    # noqa: BLE001  (khung ngoài dự án: chỉ lấy tên file)
            duong = Path(kh.filename).name
        dong.append(f"{duong}:{kh.lineno} trong {kh.name}")
    return "\n".join(dong)


def _chi_tiet(loi: BaseException, bo_canh: dict | None) -> str:
    phan = [f"Lỗi: {type(loi).__name__}"]
    for k, v in (bo_canh or {}).items():
        if v not in (None, ""):
            phan.append(f"{k}: {v}")
    chan_doan = getattr(loi, "chan_doan", None)            # module AI gắn thêm điều nó đo được lúc hỏng (ví dụ yêu cầu mạng lúc tải file lên Qwen), không vào thông báo
    if isinstance(chan_doan, str) and chan_doan.strip():
        phan.append("Chẩn đoán: " + chan_doan.strip()[:CHAN_DOAN_TOI_DA])
    vet = _dau_vet_goi(loi)
    if vet:
        phan.append("Dấu vết:\n" + vet)
    return "\n".join(phan)[:CHI_TIET_TOI_DA]


def _bo_canh_tu_tham_so(args: tuple, kwargs: dict, chu_ky: inspect.Signature | None = None) -> dict:
    """Thông tin vừa đủ để tái hiện mà không lưu cả nội dung: độ dài + đầu lời nhờ, số ảnh, tên file.
    Có `chu_ky` thì đọc tham số theo ĐÚNG TÊN. Lỗi #58 (21/11/2026): `nghe_am_thanh(path, prompt)` nhận đường dẫn file ở vị trí đầu nên cách cũ
    (lấy chuỗi ở vị trí đầu làm lời nhờ) ghi "Lời nhờ" là đường dẫn TUYỆT ĐỐI của file âm thanh (lộ thư mục máy) còn lời nhờ thật thì mất."""
    ten: dict = {}
    if chu_ky is not None:
        try:
            ten = dict(chu_ky.bind_partial(*args, **kwargs).arguments)
        except TypeError:
            ten = {}
    if not ten:                                            # không có / không khớp chữ ký: chỉ đoán ở vị trí đầu như trước
        ten = dict(kwargs)
        if args and isinstance(args[0], str):
            ten.setdefault("prompt", args[0])
        if args and isinstance(args[0], list):
            ten.setdefault("images", args[0])
    ngc = {}
    prompt = ten.get("prompt")
    if isinstance(prompt, str):
        ngc["Lời nhờ"] = f"{len(prompt)} ký tự, mở đầu: {' '.join(prompt.split())[:80]!r}"
    images = ten.get("images")
    if isinstance(images, list):
        ngc["Số ảnh"] = len(images)
    for k in ("path", "src", "dst"):
        v = ten.get(k)
        if isinstance(v, (str, Path)) and str(v):
            ngc[k] = Path(str(v)).name                     # chỉ tên file, không đường dẫn
    return ngc


def ghi_loi(nguon: str, thao_tac: str, loi: BaseException, bo_canh: dict | None = None) -> int | None:
    """Ghi (hoặc gộp) một lỗi, trả `id` dòng; None nếu lỗi không đáng ghi hoặc ghi hỏng. KHÔNG BAO GIỜ ném lỗi."""
    try:
        if getattr(loi, "_loi_ai_da_ghi", False):            # lỗi đi qua nhiều hàm bọc lồng nhau: chỉ ghi ở hàm trong cùng
            return None
        loai = phan_loai(loi)
        if loai is None:
            return None
        try:
            loi._loi_ai_da_ghi = True
        except Exception:                                    # noqa: BLE001
            pass
        thong_bao = " ".join(str(loi).split())[:THONG_BAO_TOI_DA] or type(loi).__name__
        dau = _dau_vet(nguon, thao_tac, loai, thong_bao)
        chi_tiet = _chi_tiet(loi, bo_canh)
        bay_gio = time.time()
        from backend.database import csdl_chinh
        with _khoa:
            db = csdl_chinh.ket_noi()
            try:
                db.execute("BEGIN IMMEDIATE")
                try:
                    dong = db.execute("SELECT id FROM loi_ai_web WHERE dau_vet=? ORDER BY id DESC LIMIT 1", (dau,)).fetchone()
                    if dong:
                        db.execute("UPDATE loi_ai_web SET so_lan=so_lan+1, lan_cuoi=?, trang_thai='moi', da_sua_luc=NULL, chi_tiet=?, thong_bao=? WHERE id=?",
                                   (bay_gio, chi_tiet, thong_bao, dong["id"]))
                        ma = dong["id"]
                    else:
                        ma = db.execute(
                            "INSERT INTO loi_ai_web (dau_vet, nguon, thao_tac, loai, thong_bao, chi_tiet, lan_dau, lan_cuoi) VALUES (?,?,?,?,?,?,?,?)",
                            (dau, nguon, thao_tac, loai, thong_bao, chi_tiet, bay_gio, bay_gio)).lastrowid
                        db.execute("DELETE FROM loi_ai_web WHERE id IN (SELECT id FROM loi_ai_web ORDER BY (trang_thai='da_sua') DESC, lan_cuoi ASC "
                                   "LIMIT MAX(0, (SELECT COUNT(*) FROM loi_ai_web) - ?))", (SO_DONG_TOI_DA,))
                    db.execute("COMMIT")
                except Exception:
                    db.execute("ROLLBACK")
                    raise
            finally:
                db.close()
        return ma
    except Exception as e:                                   # noqa: BLE001
        nhat_ky.warning("Không ghi được lỗi AI web chat: %s", e)
        return None


def theo_doi(nguon: str, thao_tac: str):
    """Bọc một hàm vào của module AI web chat: lỗi bay ra được ghi vào bảng rồi NÉM LẠI nguyên vẹn."""
    def boc(ham):
        try:
            chu_ky = inspect.signature(ham)
        except (TypeError, ValueError):
            chu_ky = None

        @functools.wraps(ham)
        def chay(*args, **kwargs):
            try:
                return ham(*args, **kwargs)
            except Exception as loi:
                ghi_loi(nguon, thao_tac, loi, _bo_canh_tu_tham_so(args, kwargs, chu_ky))
                raise
        return chay
    return boc


# ---------------------------------------------------------------- đọc / sửa (cho route)
def _dong_ra(r) -> dict:
    return {"id": r["id"], "nguon": r["nguon"], "thao_tac": r["thao_tac"], "loai": r["loai"], "thong_bao": r["thong_bao"],
            "chi_tiet": r["chi_tiet"], "trang_thai": r["trang_thai"], "so_lan": r["so_lan"], "lan_dau": r["lan_dau"],
            "lan_cuoi": r["lan_cuoi"], "da_sua_luc": r["da_sua_luc"]}


def _ket_noi():
    from backend.database import csdl_chinh
    return csdl_chinh.ket_noi()


def dem_moi() -> int:
    db = _ket_noi()
    try:
        return int(db.execute("SELECT COUNT(*) FROM loi_ai_web WHERE trang_thai='moi'").fetchone()[0])
    finally:
        db.close()


def tom_tat() -> dict:
    """Nhẹ, để thanh trên hỏi định kỳ: số lỗi mới và nguồn nào đang lỗi."""
    db = _ket_noi()
    try:
        ds = db.execute("SELECT nguon, COUNT(*) n FROM loi_ai_web WHERE trang_thai='moi' GROUP BY nguon ORDER BY nguon").fetchall()
    finally:
        db.close()
    return {"moi": sum(r["n"] for r in ds), "theo_nguon": {r["nguon"]: r["n"] for r in ds}}


def liet_ke(trang_thai: str | None = None) -> list:
    db = _ket_noi()
    try:
        if trang_thai in TRANG_THAI:
            ds = db.execute("SELECT * FROM loi_ai_web WHERE trang_thai=? ORDER BY lan_cuoi DESC", (trang_thai,)).fetchall()
        else:
            ds = db.execute("SELECT * FROM loi_ai_web ORDER BY (trang_thai='moi') DESC, lan_cuoi DESC").fetchall()
        return [_dong_ra(r) for r in ds]
    finally:
        db.close()


def danh_dau_da_sua(ma: int, da_sua: bool = True) -> bool:
    """Đặt 'da_sua' (hoặc mở lại 'moi'). False nếu không có dòng đó."""
    db = _ket_noi()
    try:
        c = db.execute("UPDATE loi_ai_web SET trang_thai=?, da_sua_luc=? WHERE id=?",
                       ("da_sua" if da_sua else "moi", time.time() if da_sua else None, int(ma)))
        return c.rowcount > 0
    finally:
        db.close()


def danh_dau_het_da_sua() -> int:
    db = _ket_noi()
    try:
        return db.execute("UPDATE loi_ai_web SET trang_thai='da_sua', da_sua_luc=? WHERE trang_thai='moi'", (time.time(),)).rowcount
    finally:
        db.close()


def danh_dau_da_sua_xac_minh(nguon: str) -> int:
    """Đặt 'da_sua' cho các lỗi 'moi' của `nguon` là màn xác minh Cloudflare: gọi khi trang của AI đó đã vào lại được (người dùng Đăng nhập lại và tick
    xác minh, xem `cho_xac_minh`). Gặp lại thì `ghi_loi` tự mở lại dòng đó như mọi lỗi lặp lại. Trả số dòng đã đổi."""
    db = _ket_noi()
    try:
        return db.execute("UPDATE loi_ai_web SET trang_thai='da_sua', da_sua_luc=? WHERE nguon=? AND trang_thai='moi' AND thong_bao LIKE '%Cloudflare%'",
                          (time.time(), str(nguon))).rowcount
    finally:
        db.close()


def xoa(ma: int) -> bool:
    db = _ket_noi()
    try:
        return db.execute("DELETE FROM loi_ai_web WHERE id=?", (int(ma),)).rowcount > 0
    finally:
        db.close()


def xoa_da_sua() -> int:
    db = _ket_noi()
    try:
        return db.execute("DELETE FROM loi_ai_web WHERE trang_thai='da_sua'").rowcount
    finally:
        db.close()


def xoa_het() -> int:
    db = _ket_noi()
    try:
        return db.execute("DELETE FROM loi_ai_web").rowcount
    finally:
        db.close()


def tao_van_ban_gui(ds: list) -> str:
    """Khối chữ để sao chép gửi Claude: mỗi lỗi một đoạn, đủ để tìm đúng chỗ sửa."""
    if not ds:
        return "Không có lỗi AI web chat nào."
    nhan = {"giao_dien": "nghi giao diện đổi", "tra_loi": "câu trả lời", "khac": "khác"}
    dong = ["AutoReup · lỗi AI web chat (sửa selector/luồng tương ứng trong backend/ai/services/<nguồn>_web.py hoặc chat_web.py)", ""]
    for i, e in enumerate(ds, 1):
        luc = time.strftime("%d/%m %H:%M", time.localtime(e["lan_cuoi"]))
        dong.append(f"#{e['id']} [{e['nguon']}] {e['thao_tac']} · {nhan.get(e['loai'], e['loai'])} · {e['so_lan']} lần, gần nhất {luc}")
        dong.append(f"  {e['thong_bao']}")
        dong.extend("  " + ln for ln in e["chi_tiet"].splitlines())
        dong.append("")
    return "\n".join(dong).rstrip()
