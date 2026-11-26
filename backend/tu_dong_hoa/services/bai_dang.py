"""Quy trình 4: reup BÀI ĐĂNG (ảnh + chữ) của một kênh YouTube lên Facebook.

Khác các quy trình video: đơn vị ở đây là một bài đăng cộng đồng (tab "Bài đăng" của kênh), không có video, không qua Kho video. Sáu bước:
lấy bài đăng mới của kênh (`tai_ve/bai_dang_youtube.py`) → chọn bài chưa đăng (chỉ bài có ảnh) → dịch chữ sang tiếng Việt (tuỳ chọn, bài đã là tiếng Việt
thì giữ) → AI chỉnh sửa chữ (tuỳ chọn, `ai/chinh_sua_bai_dang.py`) → tải ảnh về máy → đăng lên Facebook bằng trình duyệt thật (`dang_trinh_duyet.dang_bai_anh`).

- **Chỉ đăng chữ, KHÔNG link, KHÔNG nguồn** (người dùng yêu cầu 02/11/2026): `chinh_sua_ai.lam_sach` bỏ mọi địa chỉ web và dòng "Nguồn:" bằng mã và LUÔN chạy
  (trước dịch, sau AI và ở bước cuối `noi_dung_dang`), nên kể cả khi AI tắt, lỗi hay lỡ giữ lại link thì bài vẫn sạch. Không còn dòng ghi nguồn do AutoReup thêm.
  AI lỗi / chưa bật DeepSeek thì KHÔNG chặn quy trình: đăng bằng chữ đã lọc bằng mã, bước AI báo lỗi để người dùng biết.

- **Kho bài** (`data/bai_dang.json`, ảnh ở `data/bai_dang/<mã>/`): mỗi bài đăng một mục, khoá `youtube:post:<postId>`; mục `dang` ghi kết quả cho TỪNG nơi
  đăng, nên một bài không bao giờ đăng hai lần lên cùng nơi (trừ khi người dùng đặt lại). File nằm ngoài danh sách đồng bộ Firebase.
- **Điểm không quay lại**: bộ đăng báo `BUOC_DA_BAM` ngay sau khi bấm nút Đăng cuối; từ đó bài có thể đã lên dù việc báo lỗi nên trạng thái là `da_bam` và
  quy trình TUYỆT ĐỐI không tự đăng lại (người dùng kiểm tra Facebook rồi `dat_lai`). Lỗi trước điểm đó thì lần chạy sau tự thử lại.
- **Chạy thử** (`chay_thu`): đi tới nút đăng cuối rồi dừng, KHÔNG bấm, KHÔNG ghi trạng thái đăng. Đăng công khai khó thu hồi.
- Mỗi lúc chỉ MỘT lần chạy. Đăng theo thứ tự cũ → mới (bài cũ lên trước để dòng thời gian của trang giống kênh gốc).
"""

import copy
import hashlib
import os
import threading
import time
from pathlib import Path

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services import chat_web, chinh_sua_bai_dang as chinh_sua_ai, dich
from backend.database.luu_tru import doc_json, ghi_json, tao_ma_moi
from backend.kho_video.services import kenh
from backend.tai_ve.services import bai_dang_youtube as nguon
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang


KHO_FILE = Path(os.environ.get("BAI_DANG_FILE") or THU_MUC_DU_LIEU / "bai_dang.json")
ANH_DIR = Path(os.environ.get("BAI_DANG_ANH_DIR") or THU_MUC_DU_LIEU / "bai_dang")
GIOI_HAN_TOI_DA = 30            # số bài mới nhất QUÉT mỗi lần chạy
LICH_SU_TOI_DA = 10             # số lần chạy giữ lại để hiển thị
TRICH_TOI_DA = 300              # chữ của bài hiện trong tiến trình (đủ nhận ra bài nào)
CHUP_THU_TEN = "chay_thu.png"     # ảnh chụp trình soạn bài của Facebook lúc chạy thử dừng trước nút Đăng (ghi đè mỗi lần)
CHAN_LAI = ("da_dang", "da_bam")  # trạng thái đăng khiến bài KHÔNG được đăng lại lên cùng nơi đăng
DAT_LAI = ("da_dang", "chua")     # người dùng xác nhận bài đã lên Facebook, hoặc cho phép đăng lại
BUOC = (("lay", "Lấy bài đăng mới từ kênh"), ("chon", "Chọn bài chưa đăng"), ("dich", "Dịch chữ sang tiếng Việt"),
        ("ai", "Chỉnh sửa bằng AI, bỏ link và nguồn"), ("anh", "Tải ảnh về máy"), ("dang", "Đăng lên Facebook"))
_DAU_VIET = set("ăâđêôơưàáạảãằắặẳẵầấậẩẫèéẹẻẽềếệểễìíịỉĩòóọỏõồốộổỗờớợởỡùúụủũừứựửữỳýỵỷỹ")

_khoa_kho = threading.RLock()   # đọc-sửa-ghi file kho bài
_khoa_lan = threading.RLock()   # trạng thái các lần chạy trong bộ nhớ
_lan_chay: list = []            # mới nhất ở cuối
_huy: dict = {}                 # mã lần chạy -> Event đã huỷ
_giu: dict = {}                 # mã lần chạy -> {"cs": cửa sổ trình duyệt đang đăng} để nút Huỷ đóng được


class _DaHuy(Exception):
    pass


# ---------------------------------------------------------------- kho bài
def khoa_bai(ma_bai: str) -> str:
    return f"youtube:post:{ma_bai}"


def _thu_muc_anh(khoa: str) -> str:
    """Tên thư mục ảnh của bài: băm từ khoá nên không bao giờ lấy đường dẫn từ dữ liệu của bài."""
    return hashlib.sha1(khoa.encode("utf-8")).hexdigest()[:16]


def _doc_kho() -> dict:
    d = doc_json(KHO_FILE, "file bài đăng")
    bai = d.get("bai") if isinstance(d, dict) else None
    return {"version": 1, "bai": bai if isinstance(bai, dict) else {}}


def _ghi_kho(d: dict) -> None:
    ghi_json(KHO_FILE, d, "file bài đăng")


def _dau_dang(khoa: str, dich_id: str) -> dict:
    with _khoa_kho:
        return dict(((_doc_kho()["bai"].get(khoa) or {}).get("dang") or {}).get(dich_id) or {})


def _ghi_dau_dang(khoa: str, dich_id: str, **kv) -> None:
    with _khoa_kho:
        d = _doc_kho()
        b = d["bai"].get(khoa)
        if b is None:
            return
        cur = dict((b.setdefault("dang", {}).get(dich_id)) or {})
        cur.update(kv, luc=time.time())
        b["dang"][dich_id] = cur
        _ghi_kho(d)


def _luu_bai(khoa: str, b: dict, kenh_info: dict, tep_anh: list, noi_dung_vi: str) -> None:
    with _khoa_kho:
        d = _doc_kho()
        cu = d["bai"].get(khoa) or {}
        d["bai"][khoa] = {
            **cu, "khoa": khoa, "nguon": "youtube", "id": b["id"], "url": b["url"], "kenh_ten": kenh_info["ten"], "kenh_url": kenh_info["url"],
            "noi_dung": b["noi_dung"], "noi_dung_vi": noi_dung_vi, "thoi_gian": b["thoi_gian"], "thu_muc": _thu_muc_anh(khoa), "anh": tep_anh,
            "them_luc": cu.get("them_luc") or time.time(), "dang": cu.get("dang") or {}}
        _ghi_kho(d)


def _duong_dan_anh(muc: dict) -> list:
    """File ảnh còn trên máy của một mục kho, theo thứ tự; chỉ nhận tên file nằm trong thư mục ảnh của bài."""
    goc = (ANH_DIR / str(muc.get("thu_muc") or "_")).resolve()
    out = []
    for a in muc.get("anh") or []:
        p = (goc / str(a.get("tep") or "")).resolve()
        if p.parent == goc and p.is_file():
            out.append(p)
    return out


# ---------------------------------------------------------------- nội dung
def la_tieng_viet(chu: str) -> bool:
    """Chữ đã là tiếng Việt? (đủ nhiều chữ có dấu riêng của tiếng Việt). Bài đã là tiếng Việt thì khỏi dịch, đỡ tốn lượt AI và không bị dịch hỏng."""
    cai = [c for c in (chu or "").lower() if c.isalpha()]
    dem = sum(1 for c in cai if c in _DAU_VIET)
    return dem >= 2 and dem / max(1, len(cai)) >= 0.08


def noi_dung_dang(chu: str) -> str:
    """Chữ của bài Facebook: CHỈ chữ, không link, không nguồn. Lớp lọc cuối cùng bằng mã, chạy cả khi AI tắt hoặc lỗi."""
    return chinh_sua_ai.lam_sach(chu)


def _chinh_sua_cac_bai(chu_ds: list, ten_kenh: str) -> tuple:
    """AI chỉnh sửa chữ từng bài (viết lại gọn, bỏ link, nguồn, lời kêu gọi sang nơi khác). Trả (danh sách chữ, danh sách trạng thái, ghi chú, ok): trạng thái
    "xong" | "giu" (rỗng, hoặc AI trả bản bất thường nên giữ bản đã lọc) | "loi" (AI không chạy được: giữ bản đã lọc bằng mã). AI lỗi KHÔNG làm hỏng quy trình."""
    loc = [chinh_sua_ai.lam_sach(t) for t in chu_ds]
    if not any(loc):                                                 # không bài nào còn chữ (chỉ có link, hoặc vốn không có chữ): khỏi hỏi AI
        return loc, ["giu"] * len(loc), "Không có bài nào còn chữ để AI chỉnh sửa (chỉ đăng ảnh).", True
    try:
        moi, tt = chinh_sua_ai.chinh_sua(chu_ds, ten_kenh)
    except (RuntimeError, chat_web.WebChatError) as e:           # chưa bật ChatGPT (RuntimeError) hoặc trang chat lỗi (WebChatError,
                                                                   # gồm cả ChatGPTWebError vì nó kế thừa chat_web.WebChatError)
        return loc, ["loi" if t else "giu" for t in loc], f"AI không chạy được ({str(e)[:140]}): đăng chữ đã lọc link và nguồn bằng mã.", False
    except Exception as e:
        return loc, ["loi" if t else "giu" for t in loc], f"AI lỗi ({type(e).__name__}): đăng chữ đã lọc link và nguồn bằng mã.", False
    ghi = f"AI đã chỉnh sửa {tt.count('xong')}/{sum(1 for t in loc if t)} bài"
    if "giu" in [x for x, t in zip(tt, loc) if t]:
        ghi += "; bài AI trả bản bất thường thì giữ bản đã lọc"
    return moi, tt, ghi + ".", True


def _dich_cac_bai(chu_ds: list, ten_kenh: str) -> tuple:
    """Dịch từng chữ sang tiếng Việt, bỏ qua chữ rỗng hoặc đã là tiếng Việt. Trả (danh sách chữ mới, danh sách trạng thái, ghi chú):
    trạng thái "xong" | "giu" (rỗng/đã Việt) | "loi" (không dịch được, giữ chữ gốc). Dịch lỗi KHÔNG làm hỏng quy trình."""
    ra, tt = list(chu_ds), ["giu"] * len(chu_ds)
    can = [i for i, t in enumerate(chu_ds) if t.strip() and not la_tieng_viet(t)]
    if not can:
        return ra, tt, "Mọi bài đã là tiếng Việt hoặc không có chữ: giữ nguyên."
    report: dict = {}
    try:
        kq = dich.translate_texts([chu_ds[i] for i in can], "vi", report=report, video=f"Bài đăng cộng đồng YouTube của kênh «{ten_kenh}»")
    except Exception as e:
        return ra, ["loi" if i in can else "giu" for i in range(len(chu_ds))], f"Không dịch được ({str(e)[:120]}): giữ chữ gốc."
    for i, r in zip(can, kq):
        moi = str((r or {}).get("text") or "").strip()
        if moi and not (r or {}).get("error"):
            ra[i], tt[i] = moi, "xong"
        else:
            tt[i] = "loi"
    bang = {"claude": "Claude", "chatgpt": "ChatGPT", "webchat": "DeepSeek", "meta": "Meta AI", "grok": "Grok", "qwen": "Qwen", "api": "AI (API key)", "cache": "bộ nhớ đệm"}.get(report.get("engine"), "")
    ghi = f"Đã dịch {tt.count('xong')}/{len(can)} bài" + (f" bằng {bang}" if bang else "")
    if tt.count("loi"):
        ghi += f"; {tt.count('loi')} bài không dịch được, giữ chữ gốc"
    if report.get("error"):
        ghi += f" (AI lỗi: {str(report.get('error') or '')[:100]})"
    return ra, tt, ghi + "."


# ---------------------------------------------------------------- trạng thái lần chạy
def _dat(run: dict, **kv) -> None:
    with _khoa_lan:
        run.update(kv)


def _buoc(run: dict, ma: str, trang_thai: str, ghi_chu: str = "") -> None:
    with _khoa_lan:
        for b in run["buoc"]:
            if b["ma"] == ma:
                b.update(trang_thai=trang_thai, ghi_chu=ghi_chu)


def _bai_dat(run: dict, ma_bai: str, **kv) -> None:
    with _khoa_lan:
        for b in run["bai"]:
            if b["id"] == ma_bai:
                b.update(kv)


def _kiem_huy(rid: str) -> None:
    ev = _huy.get(rid)
    if ev is not None and ev.is_set():
        raise _DaHuy()


def cong_khai(run: dict) -> dict:
    with _khoa_lan:
        return copy.deepcopy(run)


def _tim_lan(rid: str) -> dict | None:
    with _khoa_lan:
        return next((r for r in _lan_chay if r["id"] == rid), None)


def tong_quan() -> dict:
    """Các lần chạy gần đây (mới nhất trước) và các bài đã lưu (ít trường, để xem bài nào đã đăng / cần kiểm tra)."""
    with _khoa_lan:
        lan = [copy.deepcopy(r) for r in reversed(_lan_chay)]
    with _khoa_kho:
        bai = list(_doc_kho()["bai"].values())
    bai.sort(key=lambda b: b.get("them_luc") or 0, reverse=True)
    gon = [{"khoa": b["khoa"], "id": b.get("id"), "url": b.get("url"), "kenh_ten": b.get("kenh_ten"), "noi_dung": str(b.get("noi_dung") or "")[:TRICH_TOI_DA],
            "so_anh": len(b.get("anh") or []), "dang": b.get("dang") or {}} for b in bai[:100]]
    return {"dang_chay": next((r["id"] for r in lan if r["trang_thai"] == "running"), None), "lan_chay": lan, "bai": gon}


# ---------------------------------------------------------------- một lần chạy
def _chay(run: dict, kenh_url: str, dich_d: dict, ai_chinh_sua: bool, dich_sang_vi: bool) -> None:
    rid, chay_thu, dich_id = run["id"], run["chay_thu"], dich_d["id"]

    def thuc_hien() -> None:
        # 1. lấy bài đăng
        _buoc(run, "lay", "run", "Đang lấy bài đăng từ kênh...")
        kq = nguon.lay_bai_dang(kenh_url, run["gioi_han"])
        kenh_info, goc = kq["kenh"], {b["id"]: b for b in kq["bai"]}
        _dat(run, kenh={**run["kenh"], "ten": kenh_info["ten"] or run["kenh"]["ten"]},
             bai=[{"id": b["id"], "khoa": khoa_bai(b["id"]), "url": b["url"], "noi_dung": b["noi_dung"][:TRICH_TOI_DA], "so_anh": len(b["anh"]),
                   "thoi_gian": b["thoi_gian"], "loai": b["loai"], "chon": False, "ly_do": "", "dich": "", "ai": "", "ket_qua": "", "anh": "", "dang": "", "ghi_chu": "", "loi": ""}
                  for b in kq["bai"]])
        _buoc(run, "lay", "done", f"Quét {len(kq['bai'])} bài đăng mới nhất" if kq["bai"] else "Kênh này chưa có bài đăng nào")
        _kiem_huy(rid)
        # 2. chọn bài chưa đăng
        _buoc(run, "chon", "run")
        chon = []
        for b in kq["bai"]:
            ly_do = b["ly_do_bo_qua"]
            dau = _dau_dang(khoa_bai(b["id"]), dich_id)
            if not ly_do and dau.get("trang_thai") == "da_dang":
                ly_do = "Đã đăng lên nơi này rồi"
            elif not ly_do and dau.get("trang_thai") == "da_bam":
                ly_do = "Lần trước đã bấm Đăng nhưng chưa rõ bài đã lên chưa: kiểm tra Facebook rồi đặt lại"
            if ly_do:
                _bai_dat(run, b["id"], ly_do=ly_do, dang="bo_qua")
            else:
                chon.append(b)
                _bai_dat(run, b["id"], chon=True)
        chon.reverse()                                   # kênh trả mới → cũ, đăng cũ → mới
        _buoc(run, "chon", "done", f"{len(chon)} bài sẽ đăng" if chon else "Không có bài nào cần đăng (đã đăng rồi, hoặc không phải bài ảnh)")
        if not chon:
            for ma in ("dich", "ai", "anh", "dang"):
                _buoc(run, ma, "skip", "Không có gì để làm")
            return
        _kiem_huy(rid)
        for b in chon:                                   # link và dòng nguồn bỏ ngay từ đầu: khỏi dịch và khỏi gửi cho AI những thứ sẽ không đăng
            b["noi_dung_sach"] = chinh_sua_ai.lam_sach(b["noi_dung"])
        # 3. dịch
        if dich_sang_vi:
            _buoc(run, "dich", "run", "Đang dịch chữ của bài...")
            moi, tt, ghi = _dich_cac_bai([b["noi_dung_sach"] for b in chon], kenh_info["ten"])
            for b, m, t in zip(chon, moi, tt):
                b["noi_dung_vi"] = m
                _bai_dat(run, b["id"], dich=t)
            _buoc(run, "dich", "done", ghi)
        else:
            for b in chon:
                b["noi_dung_vi"] = b["noi_dung_sach"]
            _buoc(run, "dich", "skip", "Không bật: giữ ngôn ngữ gốc")
        _kiem_huy(rid)
        # 4. AI chỉnh sửa chữ (tuỳ chọn); dù có bật hay không, bước cuối `noi_dung_dang` vẫn bỏ link và nguồn bằng mã
        if ai_chinh_sua:
            _buoc(run, "ai", "run", "Đang nhờ AI chỉnh sửa chữ của bài...")
            moi, tt, ghi, ok = _chinh_sua_cac_bai([b["noi_dung_vi"] for b in chon], kenh_info["ten"])
            for b, m, t in zip(chon, moi, tt):
                b["noi_dung_vi"] = m
                _bai_dat(run, b["id"], ai=t)
            _buoc(run, "ai", "done" if ok else "error", ghi)
        else:
            for b in chon:
                _bai_dat(run, b["id"], ai="giu")
            _buoc(run, "ai", "skip", "Không bật: đăng chữ đã lọc link và nguồn bằng mã")
        for b in chon:
            b["noi_dung_cuoi"] = noi_dung_dang(b["noi_dung_vi"])
            _bai_dat(run, b["id"], ket_qua=b["noi_dung_cuoi"][:TRICH_TOI_DA])
        _kiem_huy(rid)
        # 5. tải ảnh
        _buoc(run, "anh", "run", "Đang tải ảnh...")
        san_sang = []
        for b in chon:
            _kiem_huy(rid)
            khoa = khoa_bai(b["id"])
            thu_muc = ANH_DIR / _thu_muc_anh(khoa)
            tep = []
            try:
                for i, a in enumerate(b["anh"], 1):
                    p = nguon.tai_anh(a["url"], thu_muc, str(i))
                    tep.append({"tep": p.name, "rong": a.get("rong"), "cao": a.get("cao")})
                if not tep:
                    raise nguon.LoiBaiDang("Bài không có ảnh tải được.")
            except nguon.LoiBaiDang as e:
                _bai_dat(run, b["id"], anh="loi", loi=str(e), dang="bo_qua", ly_do="Không tải được ảnh")
                continue
            except OSError as e:
                _bai_dat(run, b["id"], anh="loi", loi=f"Không ghi được ảnh ra ổ đĩa: {e}", dang="bo_qua", ly_do="Không lưu được ảnh")
                continue
            _luu_bai(khoa, b, kenh_info, tep, b["noi_dung_cuoi"])
            _bai_dat(run, b["id"], anh="xong")
            san_sang.append(b)
        _buoc(run, "anh", "done" if len(san_sang) == len(chon) else "error", f"Đã tải ảnh của {len(san_sang)}/{len(chon)} bài")
        # 6. đăng
        _buoc(run, "dang", "run", f"Đăng lên {dich_d['ten']}...")
        da, loi_dem = 0, 0
        for b in san_sang:
            _kiem_huy(rid)
            khoa = khoa_bai(b["id"])
            muc = (_doc_kho()["bai"].get(khoa)) or {}
            tep_anh = _duong_dan_anh(muc)
            chu = noi_dung_dang(b["noi_dung_cuoi"])
            _bai_dat(run, b["id"], dang="dang", ghi_chu="Đang mở Facebook...")

            def buoc_dang(s: str, _b=b, _khoa=khoa) -> None:
                _bai_dat(run, _b["id"], ghi_chu=s)
                if s.startswith(dang.BUOC_DA_BAM) and not chay_thu:
                    _ghi_dau_dang(_khoa, dich_id, trang_thai="da_bam")          # điểm không quay lại: ghi bền NGAY

            if not chay_thu:
                _ghi_dau_dang(khoa, dich_id, trang_thai="dang", da_bam=False, loi="")
            giu: dict = {}
            _giu[rid] = giu
            try:
                dang.dang_bai_anh(dich_id, tep_anh, chu, chay_thu=chay_thu, buoc=buoc_dang, giu=giu, chup_thu=(ANH_DIR / CHUP_THU_TEN) if chay_thu else None)
            except dang.DangChayThu as e:
                _bai_dat(run, b["id"], dang="chay_thu", ghi_chu=f"Chạy thử xong, CHƯA đăng. {e}")
                da += 1
            except (dang.DangLoi, nguon.LoiBaiDang) as e:
                loi_dem += 1
                _xu_ly_loi_dang(run, b, khoa, dich_id, str(e)[:300], chay_thu)
            except Exception as e:
                loi_dem += 1
                ten = type(e).__name__
                loi = ("Trình duyệt bị đóng giữa chừng." if "ConnectionClosed" in ten else f"Lỗi khi đăng ({ten}): {str(e)[:200]}")
                _xu_ly_loi_dang(run, b, khoa, dich_id, loi, chay_thu)
            else:
                if not chay_thu:
                    _ghi_dau_dang(khoa, dich_id, trang_thai="da_dang", loi="")
                _bai_dat(run, b["id"], dang="xong", ghi_chu="Đã đăng")
                da += 1
            finally:
                _giu.pop(rid, None)
        _buoc(run, "dang", "error" if loi_dem else "done",
              f"{'Chạy thử' if chay_thu else 'Đã đăng'} {da}/{len(san_sang)} bài" + (f", {loi_dem} lỗi" if loi_dem else ""))
    try:
        thuc_hien()
    except _DaHuy:
        _dat(run, trang_thai="cancelled", loi="Đã huỷ lần chạy.")
    except nguon.LoiBaiDang as e:
        _dat(run, trang_thai="error", loi=str(e))
        _buoc(run, "lay", "error", str(e))
    except Exception as e:
        _dat(run, trang_thai="error", loi=f"Lỗi không mong đợi ({type(e).__name__}): {str(e)[:200]}")
    else:
        # done = mọi bước ổn; done_loi = xong nhưng có bài lỗi / cần kiểm tra
        co_loi = any(b["dang"] in ("loi", "kiem_tra") or b["loi"] for b in run["bai"]) or any(b["trang_thai"] == "error" for b in run["buoc"])
        _dat(run, trang_thai="done_loi" if co_loi else "done")
    finally:
        _dat(run, ket_thuc=time.time())
        _huy.pop(rid, None)


def _xu_ly_loi_dang(run: dict, b: dict, khoa: str, dich_id: str, loi: str, chay_thu: bool) -> None:
    """Đăng lỗi: nếu đã bấm Đăng thì bài CÓ THỂ đã lên (kiểm tra Facebook, không tự đăng lại); chưa bấm thì lần chạy sau tự thử lại."""
    if run.get("huy_tay"):
        loi = "Bạn đã huỷ khi bài đang được đăng."
    da_bam = (_dau_dang(khoa, dich_id).get("trang_thai") == "da_bam") and not chay_thu
    if da_bam:
        _ghi_dau_dang(khoa, dich_id, loi=loi)
        _bai_dat(run, b["id"], dang="kiem_tra", loi=loi + " Lúc đó đã bấm Đăng nên chưa chắc bài đã lên Facebook: kiểm tra trên Facebook trước khi đăng lại.")
    else:
        if not chay_thu:
            _ghi_dau_dang(khoa, dich_id, trang_thai="loi", loi=loi)
        _bai_dat(run, b["id"], dang="loi", loi=loi)


# ---------------------------------------------------------------- điểm vào cho route
def bat_dau(ma_kenh: str, gioi_han: int, dich_id: str, dich_sang_vi: bool = True, ai_chinh_sua: bool = True, chay_thu: bool = False) -> dict:
    """Kiểm tra đầu vào rồi chạy quy trình ở luồng nền; trả lần chạy vừa tạo. Mỗi lúc chỉ một lần chạy."""
    if not isinstance(gioi_han, int) or not 1 <= gioi_han <= GIOI_HAN_TOI_DA:
        raise HTTPException(400, f"Số bài mỗi lần chạy phải là số nguyên từ 1 đến {GIOI_HAN_TOI_DA}.")
    ho_so = next((p for p in kenh._load_profiles() if isinstance(p, dict) and p.get("id") == ma_kenh), None)
    if not ho_so:
        raise HTTPException(404, "Không tìm thấy kênh đã lưu này.")
    if str(ho_so.get("platform") or "").lower() != "youtube":
        raise HTTPException(400, "Quy trình này hiện chỉ lấy bài đăng từ kênh YouTube.")
    try:
        kenh_url = nguon.chuan_hoa_kenh(str(ho_so.get("url") or ""))
    except nguon.LoiBaiDang as e:
        raise HTTPException(400, str(e)) from None
    dich_d = dang._tim_dich(dich_id)
    if dich_d["nen_tang"] != "facebook":
        raise HTTPException(400, "Quy trình này hiện chỉ đăng lên Facebook: hãy chọn một nơi đăng Facebook.")
    try:
        dang._can_dang_nhap("facebook")
    except dang.DangLoi as e:
        raise HTTPException(400, str(e)) from None
    with _khoa_lan:
        if any(r["trang_thai"] == "running" for r in _lan_chay):
            raise HTTPException(409, "Đang có một lần chạy bài đăng khác, hãy chờ nó xong hoặc huỷ nó.")
        run = {"id": tao_ma_moi(), "trang_thai": "running", "bat_dau": time.time(), "ket_thuc": None, "loi": None, "chay_thu": bool(chay_thu),
               "gioi_han": gioi_han, "kenh": {"id": ho_so["id"], "ten": str(ho_so.get("name_vi") or ho_so.get("name") or kenh_url), "url": kenh_url},
               "dich": {"id": dich_d["id"], "ten": dich_d["ten"], "loai": dich_d.get("loai") or ""},
               "dich_sang_vi": bool(dich_sang_vi), "ai_chinh_sua": bool(ai_chinh_sua),
               "buoc": [{"ma": ma, "ten": ten, "trang_thai": "pending", "ghi_chu": ""} for ma, ten in BUOC], "bai": []}
        _lan_chay.append(run)
        del _lan_chay[:-LICH_SU_TOI_DA]
        _huy[run["id"]] = threading.Event()
    threading.Thread(target=_chay, args=(run, kenh_url, dich_d, bool(ai_chinh_sua), bool(dich_sang_vi)), daemon=True, name=f"bai-dang-{run['id']}").start()
    return cong_khai(run)


def anh_chup_thu() -> Path:
    """Ảnh chụp trình soạn bài của lần chạy thử gần nhất; 404 nếu chưa có."""
    p = ANH_DIR / CHUP_THU_TEN
    if not p.is_file():
        raise HTTPException(404, "Chưa có ảnh chụp của lần chạy thử nào.")
    return p


def lay_lan_chay(rid: str) -> dict:
    run = _tim_lan(rid)
    if not run:
        raise HTTPException(404, "Không thấy lần chạy này (có thể server đã khởi động lại).")
    return cong_khai(run)


def huy(rid: str) -> dict:
    """Huỷ lần chạy: dừng trước bài kế tiếp; bài đang đăng thì đóng cửa sổ trình duyệt của nó (bài đang dở có thể chưa đăng được)."""
    run = _tim_lan(rid)
    if not run:
        raise HTTPException(404, "Không thấy lần chạy này.")
    ev = _huy.get(rid)
    if ev is None or run["trang_thai"] != "running":
        return cong_khai(run)
    _dat(run, huy_tay=True)
    ev.set()
    dong = getattr((_giu.get(rid) or {}).get("cs"), "dong_cuong_buc", None)
    if dong is not None:
        dong()
    return cong_khai(run)


def dat_lai(khoa: str, dich_id: str, trang_thai: str) -> dict:
    """Người dùng đã kiểm tra Facebook: `da_dang` = bài đã lên (không đăng lại), `chua` = chưa lên, cho phép đăng lại."""
    if trang_thai not in DAT_LAI:
        raise HTTPException(400, "Trạng thái không hợp lệ.")
    with _khoa_kho:
        d = _doc_kho()
        b = d["bai"].get(khoa)
        if b is None:
            raise HTTPException(404, "Không thấy bài này trong kho bài.")
        dang_map = b.setdefault("dang", {})
        if trang_thai == "chua":
            dang_map.pop(dich_id, None)
        else:
            dang_map[dich_id] = {**(dang_map.get(dich_id) or {}), "trang_thai": "da_dang", "loi": "", "luc": time.time(), "tay": True}
        _ghi_kho(d)
    return {"khoa": khoa, "dich_id": dich_id, "dang": b["dang"].get(dich_id) or {}}
