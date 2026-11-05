"""Chạy các việc AI của tab Nội dung: lập kế hoạch, viết bài (Claude web) rồi tạo ảnh minh hoạ (Gemini chính, Meta AI phụ).

Hai hàng đợi, mỗi hàng một luồng nền (nên viết chữ và tạo ảnh chạy song song vì dùng hai trình duyệt khác nhau):
- hàng CHỮ: `de_xuat_trang`, `ke_hoach`, `viet_bai` (Claude; Claude hết lượt hoặc đang nghỉ thì tự chuyển sang ChatGPT nếu đã bật làm dự phòng);
- hàng ẢNH: `anh_bai` (Gemini, lỗi thì Meta AI).
Hàng đợi nằm trong bộ nhớ; mỗi việc có một dòng `lan_chay` trong CSDL để giao diện theo dõi. Khởi động lại server thì việc dở bị
đánh dấu lỗi (`du_lieu.don_dep_khoi_dong`). Sau khi viết bài xong, nếu Page bật `tao_anh` và có AI tạo ảnh dùng được thì tự xếp việc
tạo ảnh cho bài đó; ảnh lỗi KHÔNG làm hỏng bài (trạng thái ảnh tách riêng).
"""

import logging
import os
from pathlib import Path
import queue
import shutil
import threading
import time

from fastapi import HTTPException

from backend.services.ai import chatgpt_web, claude_web, gemini_web, meta_web
from backend.services.noi_dung import anh_phu_de, du_lieu as dl, prompt as pr

log = logging.getLogger("autoreup")

LOI_TOI_DA = 3                       # lần lỗi tự động tối đa cho một bài / một ảnh trước khi dừng (chờ người dùng bấm thử lại)
NGHI_SAU_LOI_PHUT = (10, 30, 60)     # nghỉ giữa các lần thử lại tự động
ANH_TOI_THIEU_BYTE = 8000
META_DU_PHONG = os.environ.get("NOI_DUNG_ANH_META", "1") != "0"

_hang_chu: queue.Queue = queue.Queue()
_hang_anh: queue.Queue = queue.Queue()
_hang_dang: queue.Queue = queue.Queue()      # đăng bài lên Facebook (dang_bai.py): MỘT việc tại một thời điểm, tách khỏi viết chữ và tạo ảnh
_khoi_dong_lock = threading.Lock()
_da_khoi_dong = False
_huy: set[str] = set()               # mã lần chạy người dùng huỷ khi còn đang chờ


# ---------------------------------------------------------------- điều kiện

class HetLuotAI(claude_web.ClaudeHetHanMuc):
    """Mọi AI viết chữ đang bật đều hết lượt (hoặc đang nghỉ vì hết lượt): nghỉ rồi thử lại."""


def _ai_chu_da_bat() -> list:
    """[(tên, module)] các AI viết chữ đã bật và đăng nhập, THEO THỨ TỰ THỬ: Claude (chính) rồi ChatGPT (dự phòng)."""
    return [(ten, mod) for ten, mod in (("claude", claude_web), ("chatgpt", chatgpt_web)) if mod.enabled() and mod.da_dang_nhap()]


def co_ai_chu() -> bool:
    return bool(_ai_chu_da_bat())


def ai_chu_san_sang() -> bool:
    """Có ít nhất một AI viết chữ bật, đăng nhập và không đang nghỉ vì hết lượt."""
    return any(mod.san_sang() for _, mod in _ai_chu_da_bat())


def nghi_phut_ai_chu() -> int:
    """Số phút (làm tròn lên) tới khi AI viết chữ sớm nhất hết nghỉ."""
    giay = [mod.con_nghi_giay() for _, mod in _ai_chu_da_bat()]
    return (min(giay) // 60 + 1) if giay else 1


TEN_AI = {"claude": "Claude", "chatgpt": "ChatGPT"}


def hoi_ai_chu(prompt: str, done, trang_id: str = "") -> tuple[str, str, str]:
    """Hỏi AI viết chữ, trả (chữ, link cuộc trò chuyện, tên AI: "claude" | "chatgpt"). Thử Claude trước; Claude hết lượt (hoặc đang nghỉ vì hết lượt) thì
    chuyển sang ChatGPT nếu đã bật. CHỈ chuyển khi hết lượt: lỗi khác (sai định dạng, bị xác minh, mất kết nối) của một AI là lỗi thật và được báo ra, không âm thầm
    đổi AI. Cả hai đều hết lượt thì `HetLuotAI`. Có `trang_id`: dùng lại cuộc trò chuyện RIÊNG của Page với AI đó (xem `dl.phien_chat_dang_dung`) để giữ ngữ cảnh và không tạo cuộc mới mỗi lần."""
    thu = _ai_chu_da_bat()
    if not thu:
        raise HTTPException(409, "Chưa bật AI viết chữ: bật Claude (hoặc ChatGPT dự phòng) ở tab Kết nối & lịch.")
    het_luot = None
    for ten, mod in thu:
        if mod.con_nghi_giay() > 0:
            het_luot = het_luot or f"{TEN_AI[ten]} đang nghỉ vì hết lượt (còn khoảng {mod.con_nghi_giay() // 60 + 1} phút)"
            continue
        try:
            url = dl.phien_chat_dang_dung(trang_id, ten) if trang_id else ""
            text, link = mod.ask(prompt, done, url=url) if url else mod.ask(prompt, done)
            if trang_id:
                dl.ghi_phien_chat(trang_id, ten, link)
            return text, link, ten
        except (claude_web.ClaudeHetHanMuc, chatgpt_web.ChatGPTHetHanMuc) as e:
            het_luot = f"{TEN_AI[ten]} hết lượt nhắn"
            log.info("AI viết chữ %s hết lượt (%s): thử AI kế tiếp nếu có", ten, e)
    ten_ai = " và ".join(TEN_AI[t] for t, _ in thu)
    raise HetLuotAI(f"{ten_ai} đều hết lượt hoặc đang nghỉ ({het_luot}). AutoReup sẽ thử lại khi hết nghỉ."
                    + ("" if len(thu) > 1 else " Bật ChatGPT dự phòng ở tab Kết nối & lịch để tiếp tục khi Claude hết lượt."))


def claude_san_sang() -> bool:
    return ai_chu_san_sang()


def nguon_anh() -> list[str]:
    """AI tạo ảnh dùng được, theo thứ tự thử: Gemini (chính) rồi Meta AI (phụ)."""
    return [t for t, ok in (("gemini", gemini_web.enabled()), ("meta", META_DU_PHONG and meta_web.da_dang_nhap())) if ok]


def _can_claude() -> None:
    if not co_ai_chu():
        raise HTTPException(409, "Chưa bật AI viết chữ: vào tab Kết nối & lịch của trang Nội dung, đăng nhập Claude (hoặc ChatGPT) rồi bật \"Dùng để viết nội dung\".")


def _can_anh() -> None:
    if not nguon_anh():
        raise HTTPException(409, "Chưa có AI tạo ảnh: hãy đăng nhập và bật Gemini (hoặc đăng nhập Meta AI) ở trang AI dịch.")


# ---------------------------------------------------------------- xếp hàng

def _khoi_dong() -> None:
    global _da_khoi_dong
    with _khoi_dong_lock:
        if _da_khoi_dong:
            return
        _da_khoi_dong = True
        threading.Thread(target=_vong_lap, args=(_hang_chu,), name="noi-dung-chu", daemon=True).start()
        threading.Thread(target=_vong_lap, args=(_hang_anh,), name="noi-dung-anh", daemon=True).start()
        threading.Thread(target=_vong_lap, args=(_hang_dang,), name="noi-dung-dang", daemon=True).start()


def _xep(hang: queue.Queue, lan_chay: dict, ham, *args) -> dict:
    _khoi_dong()
    hang.put((lan_chay["id"], ham, args))
    return lan_chay


def _vong_lap(hang: queue.Queue) -> None:
    while True:
        ma, ham, args = hang.get()
        try:
            chay_mot_viec(ma, ham, *args)
        except Exception:
            log.exception("Việc của tab Nội dung bị lỗi ngoài dự kiến (%s)", ma)


def chay_mot_viec(ma: str, ham, *args) -> None:
    """Chạy MỘT việc đã xếp hàng và ghi kết quả vào `lan_chay`. Việc đã bị huỷ khi còn chờ thì bỏ qua. Tách ra để test chạy đồng bộ."""
    if ma in _huy:
        _huy.discard(ma)
        return
    dl.cap_nhat_lan_chay(ma, "chay")
    t0 = time.time()
    try:
        thong_bao = ham(*args) or ""
        dl.cap_nhat_lan_chay(ma, "xong", thong_bao, int((time.time() - t0) * 1000))
    except Exception as e:
        dl.cap_nhat_lan_chay(ma, "loi", str(e) or type(e).__name__, int((time.time() - t0) * 1000))


def huy_lan_chay(ma: str) -> dict:
    lc = dl.lay_lan_chay(ma)
    if lc["trang_thai"] != "cho":
        raise HTTPException(409, "Chỉ huỷ được việc đang chờ; việc đang chạy phải đợi xong.")
    _huy.add(ma)
    if lc["loai"] == "viet_bai" and lc["bai_id"]:
        dl.huy_viet_bai(lc["bai_id"])
    if lc["loai"] == "anh_bai" and lc["bai_id"]:
        dl.huy_anh(lc["bai_id"])
    if lc["loai"] == "ke_hoach" and lc["ke_hoach_id"]:
        dl.loi_ke_hoach(lc["ke_hoach_id"], "Đã huỷ.")
    if lc["loai"] == "dang_bai" and lc["bai_id"]:
        dl.huy_dang(lc["bai_id"])
    if lc["loai"] == "de_xuat_trang" and lc["trang_id"]:
        dl.dat_de_xuat(lc["trang_id"], "")
    dl.cap_nhat_lan_chay(ma, "huy", "Đã huỷ khi còn chờ.")
    return dl.lay_lan_chay(ma)


def _ghi_chu_ai(ai: str) -> str:
    """Thêm vào thông báo kết quả khi bài do AI dự phòng viết (để người dùng biết vì sao không phải Claude)."""
    return " (bằng ChatGPT vì Claude hết lượt hoặc đang nghỉ)" if ai == "chatgpt" else ""


# ---------------------------------------------------------------- kế hoạch

def xep_ke_hoach(trang_id: str, bat_dau: str, nguon: str = "tay") -> dict:
    _can_claude()
    t = dl.lay_trang(trang_id)
    if t["de_xuat_trang_thai"] in ("cho", "dang"):
        raise HTTPException(409, "AI đang đề xuất chủ đề cho Page này, hãy chờ xong rồi lập kế hoạch.")
    if not t["chu_de"].strip():
        raise HTTPException(409, "Page chưa có chủ đề: bấm Đề xuất bằng AI hoặc Sửa để nhập chủ đề trước.")
    kh = dl.tao_ke_hoach(trang_id, bat_dau, nguon)
    lc = dl.tao_lan_chay("ke_hoach", nguon, trang_id=trang_id, ke_hoach_id=kh["id"])
    return _xep(_hang_chu, lc, _chay_ke_hoach, kh["id"])


def gia_tri_trang(t: dict) -> dict:
    return {"TEN_PAGE": t["ten"], "CHU_DE_PAGE": t["chu_de"], "DOI_TUONG": t["doi_tuong"] or "Công chúng quan tâm đến chủ đề của Page",
            "GIONG_VAN": t["giong_van"] or "Tự nhiên, gần gũi, phù hợp với độc giả", "NEN_TANG": pr.TEN_NEN_TANG.get(t["nen_tang"], "mạng xã hội"),
            "NGON_NGU": "Tiếng Việt" if t["ngon_ngu"] == "vi" else t["ngon_ngu"],
            "NHAN_VAT": t["nhan_vat"] or "(chưa có mô tả: hãy tạo MỘT nhân vật gốc dễ thương, đặc điểm rõ ràng và dùng nhất quán)"}


def _them_phong_cach(t: dict, loai: str) -> str:
    """Phong cách hài / giọng văn riêng của Page, nối vào prompt chữ của kiểu ngắn hài hước. Chèn nguyên văn nên sửa mẫu prompt thế nào cũng không mất."""
    pc = (t.get("phong_cach") or "").strip()
    return ("\n\nPHONG CÁCH RIÊNG CỦA PAGE NÀY (bắt buộc tuân theo, về giọng văn và kiểu hài): " + pc) if pc and loai.endswith("_hai") else ""


def _chu_de_gan_day(trang_id: str, gioi_han: int = 40) -> str:
    from backend.services.noi_dung import csdl
    with csdl.ket_noi() as db:
        ds = [r["chu_de"] for r in db.execute("SELECT chu_de FROM bai WHERE trang_id = ? ORDER BY tao_luc DESC, gio_du_kien DESC LIMIT ?", (trang_id, gioi_han))]
    return "\n".join("- " + c for c in ds) if ds else "(chưa có)"


def soan_ke_hoach(trang_id: str) -> str:
    t = dl.lay_trang(trang_id)
    gt = {**gia_tri_trang(t), "SO_NGAY": t["so_ngay"], "SO_BAI_NGAY": t["so_bai_ngay"], "TONG_BAI": t["so_ngay"] * t["so_bai_ngay"],
          "CHU_DE_DA_DUNG": _chu_de_gan_day(trang_id)}
    loai = "ke_hoach_hai" if t["kieu_bai"] == "ngan_hai" else "ke_hoach"
    return pr.soan(loai, dl.mau_dang_dung(loai, t["id"]), gt, _them_phong_cach(t, loai))


def _chay_ke_hoach(ke_hoach_id: str) -> str:
    kh = dl.lay_ke_hoach(ke_hoach_id, voi_bai=False)
    so_ngay, so_bai = kh["so_ngay"], kh["so_bai_ngay"]
    prompt = soan_ke_hoach(kh["trang_id"])
    done = lambda text: pr.doc_ke_hoach(text, so_ngay, so_bai) is not None
    try:
        text, link, ai = hoi_ai_chu(prompt, done, kh["trang_id"])
        bai = pr.doc_ke_hoach(text, so_ngay, so_bai)
        if bai is None:
            raise claude_web.ClaudeWebError(f"{TEN_AI[ai]} không trả đủ {so_ngay * so_bai} bài đúng định dạng.")
    except Exception as e:
        dl.loi_ke_hoach(ke_hoach_id, str(e))
        raise
    dl.luu_ke_hoach(ke_hoach_id, bai, pr.canh_bao_trung(bai), link, ai)
    return f"Đã lập {len(bai)} bài" + _ghi_chu_ai(ai) + "."


# ---------------------------------------------------------------- đề xuất chủ đề cho Page

def xep_de_xuat(trang_id: str, nguon: str = "tay") -> dict:
    """Nhờ Claude đề xuất chủ đề, đối tượng, giọng văn cho Page (chỉ dựa vào tên Page và ô Ghi chú), lưu vào Page kèm cờ `de_xuat_ai`."""
    _can_claude()
    dl.dat_cho_de_xuat(trang_id)
    lc = dl.tao_lan_chay("de_xuat_trang", nguon, trang_id=trang_id)
    return _xep(_hang_chu, lc, _chay_de_xuat, trang_id)


def soan_de_xuat(trang_id: str) -> str:
    t = dl.lay_trang(trang_id)
    gt = {**gia_tri_trang(t), "GOI_Y": t["ghi_chu"] or "(không có)"}
    return pr.soan("de_xuat_trang", dl.mau_dang_dung("de_xuat_trang"), gt)


def _chay_de_xuat(trang_id: str) -> str:
    dl.dat_de_xuat(trang_id, "dang")
    try:
        text, _, ai = hoi_ai_chu(soan_de_xuat(trang_id), lambda x: pr.doc_de_xuat(x) is not None, trang_id)
        kq = pr.doc_de_xuat(text)
        if kq is None:
            raise claude_web.ClaudeWebError(f"{TEN_AI[ai]} không trả đề xuất đúng định dạng.")
    except Exception as e:
        dl.dat_de_xuat(trang_id, "loi", str(e))
        raise
    dl.luu_de_xuat(trang_id, kq)
    return "Đã đề xuất chủ đề cho Page (cần xem lại)" + _ghi_chu_ai(ai) + "."


# ---------------------------------------------------------------- viết bài

def xep_viet_bai(bai_id: str, nguon: str = "tay") -> dict:
    _can_claude()
    b = dl.lay_bai(bai_id, day_du=False)
    dl.dat_dang_viet(bai_id)
    lc = dl.tao_lan_chay("viet_bai", nguon, trang_id=b["trang_id"], ke_hoach_id=b["ke_hoach_id"], bai_id=bai_id)
    return _xep(_hang_chu, lc, _chay_viet_bai, bai_id, nguon)


def soan_viet_bai(bai_id: str) -> str:
    b = dl.lay_bai(bai_id, day_du=False)
    t = dl.lay_trang(b["trang_id"])
    gt = {**gia_tri_trang(t), "MA_BAI": b["ma"], "CHU_DE_BAI": b["chu_de"], "TIEU_DE_DU_KIEN": b["tieu_de_du_kien"] or "(tự đặt)",
          "GOC_TRIEN_KHAI": b["goc_trien_khai"] or "(tự chọn góc phù hợp)", "DANG_BAI": b["dang_bai"] or "(tự chọn)", "MUC_TIEU": b["muc_tieu"] or "(tự chọn)"}
    loai = "viet_bai_hai" if b["kieu_bai"] == "ngan_hai" else "viet_bai"
    return pr.soan(loai, dl.mau_dang_dung(loai, t["id"]), gt, _them_phong_cach(t, loai))


def _chay_viet_bai(bai_id: str, nguon: str) -> str:
    prompt = soan_viet_bai(bai_id)
    doc = pr.doc_bai_ngan if dl.lay_bai(bai_id, day_du=False)["kieu_bai"] == "ngan_hai" else pr.doc_bai_viet
    try:
        text, link, ai = hoi_ai_chu(prompt, lambda x: doc(x) is not None, dl.lay_bai(bai_id, day_du=False)["trang_id"])
        kq = doc(text)
        if kq is None:
            raise claude_web.ClaudeWebError(f"{TEN_AI[ai]} không trả bài đúng định dạng.")
    except claude_web.ClaudeHetHanMuc as e:
        dl.loi_viet_bai(bai_id, str(e), tu_dong=nguon == "lich", toi_da=LOI_TOI_DA, nghi_phut=nghi_phut_ai_chu(), dem=False)
        raise
    except Exception as e:
        n = dl.lay_bai(bai_id, day_du=False)["so_lan_loi"]
        dl.loi_viet_bai(bai_id, str(e), tu_dong=nguon == "lich", toi_da=LOI_TOI_DA, nghi_phut=NGHI_SAU_LOI_PHUT[min(n, len(NGHI_SAU_LOI_PHUT) - 1)])
        raise
    dl.luu_bai_viet(bai_id, kq, link, ai)
    b = dl.lay_bai(bai_id, day_du=False)
    if dl.lay_trang(b["trang_id"])["tao_anh"] and b["anh_trang_thai"] in ("chua", "loi") and nguon_anh():
        try:
            xep_anh(bai_id, nguon)              # nối tiếp: có nội dung rồi thì tạo ảnh
        except HTTPException:
            pass                                # đã có việc ảnh đang chạy: bỏ qua
    return "Đã viết xong" + _ghi_chu_ai(ai) + "."


# ---------------------------------------------------------------- ảnh

def xep_anh(bai_id: str, nguon: str = "tay") -> dict:
    _can_anh()
    b = dl.lay_bai(bai_id, day_du=False)
    if b["kieu_bai"] == "ngan_hai" and not b["phu_de"].strip():
        raise HTTPException(409, "Bài chưa có phụ đề: hãy viết bài (hoặc nhập câu phụ đề) trước khi tạo ảnh.")
    dl.dat_dang_tao_anh(bai_id)
    lc = dl.tao_lan_chay("anh_bai", nguon, trang_id=b["trang_id"], ke_hoach_id=b["ke_hoach_id"], bai_id=bai_id)
    return _xep(_hang_anh, lc, _chay_anh, bai_id, nguon)


# Yêu cầu về phụ đề trong prompt ảnh kiểu ngắn hài hước (biến {{PHU_DE_YEU_CAU}}): AI vẽ luôn phụ đề (mặc định) hoặc KHÔNG có chữ để AutoReup tự vẽ
YEU_CAU_PHU_DE_AI = ('Vẽ phụ đề (subtitle) vào phần dưới ảnh, NGUYÊN VĂN từng chữ: "{phu_de}". Kiểu phụ đề phim: chữ trắng đậm, viền đen dày, căn giữa, tối đa 2 đến 3 dòng, dễ đọc. '
                     'Tiếng Việt phải ĐỦ DẤU và đúng chính tả từng ký tự: không thêm, bớt hay đổi chữ. KHÔNG có chữ nào khác trong ảnh (không logo, watermark, bong bóng thoại).')
YEU_CAU_KHONG_CHU = ("TUYỆT ĐỐI KHÔNG có chữ, số, logo, watermark hay bong bóng thoại trong ảnh. Phụ đề sẽ được AutoReup thêm bằng phần mềm để đúng dấu tiếng Việt.")


def soan_anh(bai_id: str) -> str:
    b = dl.lay_bai(bai_id, day_du=False)
    t = dl.lay_trang(b["trang_id"])
    gt = {"TEN_PAGE": t["ten"], "CHU_DE_PAGE": t["chu_de"], "NEN_TANG": pr.TEN_NEN_TANG.get(t["nen_tang"], "mạng xã hội"),
          "TIEU_DE_BAI": b["tieu_de"] or b["chu_de"], "NOI_DUNG_BAI": b["noi_dung"][:pr.GIOI_HAN_NOI_DUNG_ANH]}
    if b["kieu_bai"] != "ngan_hai":
        return pr.soan("anh_bai", dl.mau_dang_dung("anh_bai", t["id"]), gt)
    phu_de = b["phu_de"].strip()
    nhan_vat = gia_tri_trang(t)["NHAN_VAT"]
    if anh_mau_cua_bai(b) is not None:
        nhan_vat = ("GIỐNG HỆT nhân vật trong ảnh mẫu đính kèm (giữ nguyên khuôn mặt, màu sắc, trang phục và phong cách vẽ; chỉ đổi tư thế, biểu cảm và bối cảnh theo cảnh bên dưới)."
                    + (" Mô tả thêm: " + t["nhan_vat"] if t["nhan_vat"] else ""))
    gt.update({"NHAN_VAT": nhan_vat, "CANH": b["canh_anh"] or "(tự chọn cảnh phù hợp với bài)", "PHU_DE": phu_de or "(không có)",
               "PHU_DE_YEU_CAU": YEU_CAU_KHONG_CHU if t["phu_de_do"] == "autoreup" else (YEU_CAU_PHU_DE_AI.format(phu_de=phu_de.replace('"', "'")) if phu_de else "Không vẽ chữ nào trong ảnh.")})
    return pr.soan("anh_bai_hai", dl.mau_dang_dung("anh_bai_hai", t["id"]), gt)


def anh_mau_cua_bai(b: dict) -> Path | None:
    """Ảnh mẫu nhân vật của Page, chỉ dùng cho bài kiểu ngắn hài hước (kiểu dài không có nhân vật)."""
    return dl.duong_dan_anh_mau(b["trang_id"]) if b["kieu_bai"] == "ngan_hai" else None


def tao_anh_bang_ai(prompt: str, dst: Path, src: Path | None = None, trang_id: str = "") -> str:
    """Tạo ảnh từ chữ: Gemini trước, Gemini chưa bật / lỗi / hết hạn mức thì Meta AI (nếu đã đăng nhập). Trả "gemini" | "meta".
    Ném `gemini_web.GeminiWebError` (kèm lý do của cả hai) khi không AI nào tạo được. Mỗi lần mở cuộc trò chuyện MỚI để ảnh các bài không dính nhau."""
    loi_gemini = None
    if gemini_web.enabled():
        try:
            if trang_id:                                  # cuộc trò chuyện ảnh riêng của Page (Meta dự phòng vẫn mở cuộc mới mỗi lần)
                url = dl.phien_chat_dang_dung(trang_id, "gemini")
                dl.ghi_phien_chat(trang_id, "gemini", gemini_web.generate_cover(src, dst, prompt=prompt, force_new=not url, url=url or None, rieng=True))
            else:
                gemini_web.generate_cover(src, dst, prompt=prompt, force_new=True)
            return "gemini"
        except gemini_web.GeminiWebError as e:
            if not (META_DU_PHONG and meta_web.da_dang_nhap()):
                raise
            loi_gemini = str(e)
    if not (META_DU_PHONG and meta_web.da_dang_nhap()):
        raise gemini_web.GeminiWebError("Chưa có AI tạo ảnh: hãy bật Gemini hoặc đăng nhập Meta AI ở trang AI dịch.")
    try:
        meta_web.generate_cover(src, dst, prompt)
        return "meta"
    except meta_web.MetaWebError as e:
        raise gemini_web.GeminiWebError((f"Gemini: {loi_gemini}. " if loi_gemini else "") + f"Meta AI: {e}") from None


def _kiem_tra_anh(duong_dan: Path) -> None:
    if not duong_dan.is_file() or duong_dan.stat().st_size < ANH_TOI_THIEU_BYTE:
        raise gemini_web.GeminiWebError("AI trả về file ảnh rỗng hoặc quá nhỏ.")
    try:
        from PIL import Image
        with Image.open(duong_dan) as a:
            a.verify()
    except ImportError:
        pass
    except Exception:
        raise gemini_web.GeminiWebError("AI trả về file không phải ảnh hợp lệ.") from None


def _chay_anh(bai_id: str, nguon: str) -> str:
    prompt = soan_anh(bai_id)
    b = dl.lay_bai(bai_id, day_du=False)
    tu_ve = b["kieu_bai"] == "ngan_hai" and b["trang_phu_de_do"] == "autoreup"      # chế độ AutoReup vẽ phụ đề: AI vẽ ảnh KHÔNG có chữ rồi ta vẽ chữ đủ dấu
    dst, tuong_doi, so = dl.duong_dan_anh_moi(bai_id)
    tho = dst.with_name(anh_phu_de.ten_anh_goc(dst.name)) if tu_ve else dst
    tu_dong = nguon == "lich"
    try:
        ai = tao_anh_bang_ai(prompt, tho, anh_mau_cua_bai(b), b["trang_id"])      # có ảnh mẫu nhân vật thì đính kèm cho AI
        _kiem_tra_anh(tho)
        if tu_ve:
            anh_phu_de.ve(tho, dst, b["phu_de"])
    except Exception as e:
        for f in (dst, tho):
            try:
                f.unlink()
            except OSError:
                pass
        het_muc = isinstance(e, gemini_web.GeminiHetHanMuc)
        n = dl.lay_bai(bai_id, day_du=False)["anh_so_lan_loi"]
        dl.loi_anh(bai_id, str(e), tu_dong=tu_dong, toi_da=LOI_TOI_DA, dem=not het_muc,
                   nghi_phut=20 if het_muc else NGHI_SAU_LOI_PHUT[min(n, len(NGHI_SAU_LOI_PHUT) - 1)])
        raise
    dl.luu_anh(bai_id, tuong_doi, so, ai)
    return "Ảnh từ " + ("Gemini." if ai == "gemini" else "Meta AI (Gemini không tạo được).")


def ve_lai_phu_de(bai_id: str) -> dict:
    """Vẽ lại phụ đề (sau khi người dùng sửa câu phụ đề) lên bản gốc KHÔNG chữ của ảnh đang chọn: tạo một ảnh mới (đổi địa chỉ nên trình duyệt không giữ ảnh cũ), ảnh cũ còn trong danh sách.
    Chỉ có với ảnh do AutoReup vẽ phụ đề; ảnh AI vẽ luôn phụ đề thì phải tạo lại ảnh."""
    b = dl.lay_bai(bai_id)
    hien_tai = next((a for a in b["anh"] if a["chon"]), None)
    if hien_tai is None:
        raise HTTPException(409, "Bài chưa có ảnh.")
    if not b["phu_de"].strip():
        raise HTTPException(409, "Bài chưa có phụ đề: hãy nhập câu phụ đề rồi lưu.")
    goc = dl.duong_dan_anh_goc(hien_tai["id"])
    if goc is None:
        raise HTTPException(409, "Ảnh này không có bản gốc không chữ (AI đã vẽ luôn phụ đề): hãy bấm Tạo ảnh khác, hoặc đổi Page sang \"AutoReup vẽ phụ đề\" rồi tạo lại ảnh.")
    dst, tuong_doi, so = dl.duong_dan_anh_moi(bai_id)
    ban_goc = dst.with_name(anh_phu_de.ten_anh_goc(dst.name))
    shutil.copyfile(goc, ban_goc)
    try:
        anh_phu_de.ve(goc, dst, b["phu_de"])
    except anh_phu_de.LoiPhuDe as e:
        for f in (dst, ban_goc):
            try:
                f.unlink()
            except OSError:
                pass
        raise HTTPException(409, str(e)) from None
    dl.luu_anh(bai_id, tuong_doi, so, hien_tai["nguon"])
    return dl.lay_bai(bai_id)
