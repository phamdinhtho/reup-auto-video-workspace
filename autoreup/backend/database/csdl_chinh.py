"""SQLite là CƠ SỞ DỮ LIỆU CHÍNH của AutoReup (người dùng chốt 06/11/2026, thay quyết định "Firebase làm DB luôn" của 02/11/2026).

Sáu nơi lưu dữ liệu nhẹ trước đây do Firebase (hoặc file JSON) giữ nay nằm trong MỘT file `data/autoreup.db` (đổi bằng AUTOREUP_DB):
`profiles` (kênh đã lưu), `workflows` (quy trình), `kho_chi_muc` (chỉ mục Kho), `schedule`, `dich_dang` (nơi đăng), `studio`.
Các module cũ KHÔNG đổi: `luu_tru.doc_json`/`ghi_json`/`chu_ky_file` thấy file thuộc danh sách này thì chuyển vào đây (cùng cách Firebase từng
móc vào), nên `kho.py`, `quy_trinh.py`... vẫn gọi như cũ và vẫn nhận cả danh sách / cả tài liệu.

Cấu trúc: danh sách có `id` (`profiles`, `workflows`, `kho_chi_muc`) mỗi bản ghi MỘT dòng ở bảng `ban_ghi` (JSON nguyên văn ở cột `j`, thứ tự ở `q`, vài cột
để lọc/đếm bằng SQL: nền tảng, trạng thái quy trình, là thành phẩm, hoàn thành, đã loại bỏ...), ghi chỉ chạm các dòng đổi, trong MỘT giao dịch.
Với chỉ mục Kho, thuộc tính và trạng thái của video còn được tách thành cột riêng (`COT_KHO`: khoá, link, tiêu đề, kênh, thời lượng, độ phân giải, fps, dung lượng,
đường dẫn file tương đối, trạng thái đăng, quy trình, mốc hoàn thành/loại bỏ...); cột chỉ là bản suy ra từ `j` (sai thì chỉ lọc sai, không mất dữ liệu) và DB cũ
được thêm cột + tính lại một lần lúc mở (`_nang_cap_cot`, có chép DB sang `backup/truoc-cot-*.db`). Đường dẫn trong cột luôn TƯƠNG ĐỐI so với thư mục Kho. Ba nơi
còn lại là tài liệu nhỏ nguyên khối ở bảng `khoi`. Bản đang dùng giữ trong RAM (`_bo_nho`), đổi ngay khi ghi; ghi xuống đĩa là đồng bộ (commit xong mới
trả), nên tắt đột ngột không mất dữ liệu như hàng đợi gửi Firebase. Chỉ giả định MỘT tiến trình ghi.

Chuyển dữ liệu cũ (một lần cho mỗi nơi, ở lần nạp đầu): nếu `data/firebase.json` còn bật chế độ CHÍNH thì đọc từ Firebase (nguồn thật lúc đó, chỉ ĐỌC, không
xoá gì trên Firebase); không thì đọc file JSON cục bộ cũ rồi chuyển file đó (không xoá) sang `data/backup/truoc-sqlite/`. Trước khi ghi vào SQLite luôn lưu
nguyên văn bản cũ ở `data/backup/truoc-sqlite/<nơi>.<ngày giờ>.json` và đọc lại so khớp. Không đọc được nguồn (mất mạng...) thì lỗi 503, TUYỆT ĐỐI không coi
là "trống" để khỏi ghi đè dữ liệu thật. Sau khi chuyển, Firebase không còn được ghi (dữ liệu cũ trên đó giữ nguyên như bản sao cuối).

`SQLITE_CHINH=0` tắt hẳn (quay về file JSON / Firebase như trước). Sao lưu: mỗi ngày một bản `data/backup/autoreup-YYYYMMDD.db` (giữ 7 bản, `CSDL_SAO_LUU=0` để tắt)."""

import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
import threading
import time

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.database import database
from backend.database import dong_bo_firebase as fb

nhat_ky = logging.getLogger("autoreup.csdl")

DB_FILE = Path(os.environ.get("AUTOREUP_DB") or THU_MUC_DU_LIEU / "autoreup.db")
NUT_DANH_SACH = fb.NUT_DANH_SACH                 # danh sách bản ghi có `id`: mỗi bản ghi một dòng
TAT_CA_NUT = fb.TAT_CA_NUT
SO_BAN_SAO_LUU = 7
MAU_SAO_LUU = re.compile(r"autoreup-\d{8}(?:-\d{6})?\.db")
KHOA_HOP_LE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

_LUOC_DO = """
CREATE TABLE IF NOT EXISTS nut (
    nut TEXT PRIMARY KEY,
    kieu TEXT NOT NULL,                 -- 'ds' (danh sách bản ghi) hoặc 'khoi' (một tài liệu)
    phien_ban INTEGER NOT NULL DEFAULT 0,
    co_du_lieu INTEGER NOT NULL DEFAULT 0,
    nguon TEXT NOT NULL DEFAULT '',     -- 'firebase' | 'tep' | 'trong': đã chuyển từ đâu
    sua_luc REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS khoi (
    nut TEXT PRIMARY KEY REFERENCES nut(nut) ON DELETE CASCADE,
    van_ban TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ban_ghi (
    nut TEXT NOT NULL REFERENCES nut(nut) ON DELETE CASCADE,
    khoa TEXT NOT NULL,
    q INTEGER NOT NULL,                 -- thứ tự trong danh sách
    j TEXT NOT NULL,                    -- JSON nguyên văn của bản ghi
    nen_tang TEXT NOT NULL DEFAULT '',
    quy_trinh TEXT NOT NULL DEFAULT '', -- trạng thái dấu quy trình (flow.status), chỉ có ở chỉ mục Kho
    thanh_pham INTEGER NOT NULL DEFAULT 0,
    hoan_thanh INTEGER NOT NULL DEFAULT 0,
    da_loai INTEGER NOT NULL DEFAULT 0, -- đã loại bỏ hoặc đã dọn (archived)
    them_luc TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (nut, khoa)
);
CREATE INDEX IF NOT EXISTS ix_ban_ghi_thu_tu ON ban_ghi(nut, q);
CREATE INDEX IF NOT EXISTS ix_ban_ghi_loc ON ban_ghi(nut, nen_tang, quy_trinh, thanh_pham, hoan_thanh);
-- Series nhiều phần ("Phần 1", "Phần 2"...) của một KÊNH NGUỒN: một series = một danh sách phát (xem kho_video/services/chuoi_phan.py)
CREATE TABLE IF NOT EXISTS chuoi_phan (
    id TEXT PRIMARY KEY,
    kenh TEXT NOT NULL,                 -- khoá kênh nguồn: "<nền tảng>|<tên kênh>" đã chuẩn hoá
    nen_tang TEXT NOT NULL DEFAULT '',
    ten_kenh TEXT NOT NULL DEFAULT '',  -- tên kênh để hiển thị
    profile_id TEXT,
    ten_goc TEXT NOT NULL,              -- tên gốc đã bỏ "Phần N"
    ten_goc_chuan TEXT NOT NULL,        -- dạng chuẩn hoá của ten_goc, dùng để so khả năng giống
    ten_moi TEXT NOT NULL,              -- tên series mới (đã bỏ "Phần N"); các phần sau nối tiếp tên này
    tao_luc TEXT NOT NULL DEFAULT '',
    sua_luc TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_chuoi_phan_kenh ON chuoi_phan(kenh);
CREATE TABLE IF NOT EXISTS chuoi_phan_muc (
    chuoi_id TEXT NOT NULL REFERENCES chuoi_phan(id) ON DELETE CASCADE,
    so_phan INTEGER NOT NULL,
    muc_id TEXT NOT NULL UNIQUE,        -- mã mục Kho của video gốc (một video chỉ thuộc một series)
    ten_goc_day_du TEXT NOT NULL DEFAULT '',   -- tên gốc nguyên văn, còn "Phần N"
    ten_moi_day_du TEXT NOT NULL DEFAULT '',   -- tên mới đầy đủ đã ghép "Phần N"
    tao_luc TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (chuoi_id, so_phan)
);
-- Danh sách phát THẬT đã có trên YouTube cho một series, theo từng nơi đăng (kênh YouTube đăng lên): mỗi (series, nơi đăng) một danh sách phát
CREATE TABLE IF NOT EXISTS chuoi_phan_ds_phat (
    chuoi_id TEXT NOT NULL REFERENCES chuoi_phan(id) ON DELETE CASCADE,
    dich_id TEXT NOT NULL,              -- mã nơi đăng (data/dich_dang.json)
    ten TEXT NOT NULL,                  -- tên danh sách phát trên YouTube lúc tạo/chọn
    tao_luc TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (chuoi_id, dich_id)
);
-- Tên phim đề xuất cho series ĐÃ có danh sách phát trên YouTube: máy không tự đổi, người dùng sửa trên YouTube rồi xác nhận ở Kho (tu_dong_hoa/services/ten_phim.py). ten rỗng = giữ tên cũ
CREATE TABLE IF NOT EXISTS chuoi_phan_de_xuat (
    chuoi_id TEXT PRIMARY KEY REFERENCES chuoi_phan(id) ON DELETE CASCADE,
    ten TEXT NOT NULL,
    tao_luc TEXT NOT NULL DEFAULT ''
);
-- Lỗi của các AI web chat (DeepSeek, ChatGPT, Claude, Gemini, Grok, Qwen, Meta AI): AI đổi giao diện là lỗi hay gặp nhất (xem ai/services/loi_ai_web.py).
-- Cùng nguồn + thao tác + loại + thông báo (đã chuẩn hoá) thì gộp một dòng và tăng so_lan; đã 'da_sua' mà lỗi lại thì mở lại thành 'moi'.
CREATE TABLE IF NOT EXISTS loi_ai_web (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dau_vet TEXT NOT NULL,             -- khoá gộp lỗi trùng
    nguon TEXT NOT NULL,               -- 'deepseek' | 'chatgpt' | 'claude' | 'gemini' | 'grok' | 'qwen' | 'meta'
    thao_tac TEXT NOT NULL,            -- việc đang làm: 'hỏi', 'đọc chữ trên hình', 'nghe âm thanh', 'tạo ảnh bìa'...
    loai TEXT NOT NULL DEFAULT 'khac', -- 'giao_dien' (nghi giao diện đổi) | 'tra_loi' (không có / sai câu trả lời) | 'khac'
    thong_bao TEXT NOT NULL,           -- câu báo lỗi của app
    chi_tiet TEXT NOT NULL DEFAULT '', -- loại lỗi, dấu vết (traceback rút gọn), đầu lời nhờ, thông số: dán cho Claude để sửa
    trang_thai TEXT NOT NULL DEFAULT 'moi',   -- 'moi' | 'da_sua'
    so_lan INTEGER NOT NULL DEFAULT 1,
    lan_dau REAL NOT NULL,
    lan_cuoi REAL NOT NULL,
    da_sua_luc REAL
);
CREATE INDEX IF NOT EXISTS ix_loi_ai_web_dau_vet ON loi_ai_web(dau_vet);
CREATE INDEX IF NOT EXISTS ix_loi_ai_web_tt ON loi_ai_web(trang_thai, lan_cuoi);
"""

# Cột thuộc tính / trạng thái của video, tách ra từ JSON `j` để lọc, sắp xếp, đếm bằng SQL (chỉ điền cho chỉ mục Kho; `j` vẫn là nguồn thật).
# Thêm cột mới = thêm một dòng ở đây + một khoá ở `_cot_kho`, rồi TĂNG `PB_COT` để dòng cũ được tính lại một lần ở lần mở DB kế tiếp.
# Cột đã có không bao giờ đổi tên hay kiểu (DB cũ chỉ được ALTER ADD COLUMN).
PB_COT = 2                            # 2 (20/11/2026): thêm da_loai_bo, da_don, so_phan_chia cho trang Kho phân trang (kho_video/services/trang_kho.py)
COT_KHO = (
    ("video_key", "TEXT"), ("url", "TEXT"), ("tieu_de", "TEXT"), ("kenh", "TEXT"), ("profile_id", "TEXT"),
    ("thoi_luong", "REAL"), ("rong", "INTEGER"), ("cao", "INTEGER"), ("fps", "REAL"), ("kich_thuoc", "INTEGER"), ("dinh_dang", "TEXT"),
    ("duong_dan", "TEXT"), ("anh_bia", "TEXT"), ("tieng_rel", "TEXT"), ("tach_hinh_tieng", "INTEGER"),
    ("trang_thai_dang", "TEXT"), ("quy_trinh_id", "TEXT"), ("ten_quy_trinh", "TEXT"), ("nguon_id", "TEXT"),
    ("flow_lan_thu", "INTEGER"), ("flow_luc", "TEXT"), ("hoan_thanh_luc", "TEXT"), ("loai_bo_luc", "TEXT"),
    # `da_loai` cũ gộp "loại bỏ" với "đã dọn" nên không tách được tab Loại bỏ và Hoàn thành: hai cờ riêng + số phần đã chia (`split_into`)
    ("da_loai_bo", "INTEGER"), ("da_don", "INTEGER"), ("so_phan_chia", "INTEGER"),
)
# Mọi cột suy ra từ `j`, đúng thứ tự `_cot_loc` trả về (6 cột cũ trước, rồi `COT_KHO`, rồi phiên bản cột).
TEN_COT_LOC = ("nen_tang", "quy_trinh", "thanh_pham", "hoan_thanh", "da_loai", "them_luc") + tuple(t for t, _ in COT_KHO) + ("cot_pb",)
_CAU_GHI_DONG = f"INSERT OR REPLACE INTO ban_ghi (nut, khoa, q, j, {', '.join(TEN_COT_LOC)}) VALUES (?,?,?,?,{','.join('?' * len(TEN_COT_LOC))})"

_khoa_bo_nho = threading.RLock()
_bo_nho: dict = {}                    # nút -> {"van_ban": chuỗi JSON | None, "phien_ban": int, "snap": {khoá: (j, q)}}
_khoi_tao_lock = threading.Lock()
_da_khoi_tao: set = set()


def bat() -> bool:
    return fb.sqlite_chinh_bat()


def nut_cua(duong_dan):
    """Nơi lưu (nút) của một file nếu dữ liệu đó do SQLite giữ, ngược lại None. Chỉ nhận file đúng chỗ trong data/ (và library/index.json),
    nên test ghi vào thư mục tạm không bao giờ vào cơ sở dữ liệu thật."""
    return fb._nut_cua(duong_dan) if bat() else None


# ---------------------------------------------------------------- kết nối
def _mo_ket_noi(duong_dan: Path) -> sqlite3.Connection:
    return database.mo_ket_noi(duong_dan, timeout=10)


def ket_noi() -> sqlite3.Connection:
    """Kết nối ngắn (WAL, chờ khoá tối đa 10 giây); tạo cấu trúc lần đầu. Người gọi tự đóng."""
    khoa = str(DB_FILE)
    with _khoi_tao_lock:
        if khoa not in _da_khoi_tao:
            try:
                DB_FILE.parent.mkdir(parents=True, exist_ok=True)
                db0 = database.mo_ket_noi(khoa, timeout=10, khoa_ngoai=False)
                try:
                    db0.execute("PRAGMA journal_mode=WAL")
                    db0.executescript(_LUOC_DO)
                    _nang_cap_cot(db0)
                finally:
                    db0.close()
            except (OSError, sqlite3.Error) as loi:
                raise HTTPException(503, f"Không mở được cơ sở dữ liệu ({DB_FILE.name}): {loi}") from None
            _da_khoi_tao.add(khoa)
    return _mo_ket_noi(DB_FILE)


# ---------------------------------------------------------------- bản ghi
def _json_gon(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def _xep_khoa(ds: list) -> list:
    """[(khoá, bản ghi, chuỗi JSON)] theo thứ tự danh sách. Khoá = `id` nếu hợp lệ và chưa dùng; trùng / thiếu / lạ thì khoá ổn định theo nội dung
    (`_<sha1>`), nên một bản ghi lỗi `id` không bao giờ làm hỏng danh sách (nội dung vẫn nguyên trong `j`)."""
    da_dung, ra = set(), []
    for b in ds:
        j = _json_gon(b)
        ma = b.get("id") if isinstance(b, dict) else None
        khoa = ma if isinstance(ma, str) and KHOA_HOP_LE.fullmatch(ma) and ma not in da_dung else None
        if khoa is None:
            goc = "_" + hashlib.sha1(j.encode("utf-8")).hexdigest()[:16]
            khoa, n = goc, 1
            while khoa in da_dung:
                n += 1
                khoa = f"{goc}-{n}"
        da_dung.add(khoa)
        ra.append((khoa, b, j))
    return ra


def _chu(x, toi_da: int):
    return None if x is None or x == "" else str(x)[:toi_da]


def _so(x, kieu):
    """Số hợp lệ (kieu = int | float) hoặc None; bool, chuỗi lạ, NaN/vô cực đều thành None để cột không bao giờ chứa rác."""
    if isinstance(x, bool) or not isinstance(x, (int, float, str)):
        return None
    try:
        v = float(x)
    except ValueError:
        return None
    if v != v or v in (float("inf"), float("-inf")):
        return None
    return int(v) if kieu is int else v


def _cot_kho(b: dict) -> tuple:
    """Giá trị các cột `COT_KHO` (đúng thứ tự) của một mục chỉ mục Kho; thiếu hoặc lạ thì None."""
    flow = b.get("flow") if isinstance(b.get("flow"), dict) else {}
    pub = b.get("publish") if isinstance(b.get("publish"), dict) else {}
    sp = b.get("product") if isinstance(b.get("product"), dict) else {}
    loai = b.get("excluded")
    chia = b.get("split_into")
    return (
        _chu(b.get("key"), 200), _chu(b.get("url"), 1000), _chu(b.get("title"), 300), _chu(b.get("channel"), 120), _chu(b.get("profile_id"), 64),
        _so(b.get("duration"), float), _so(b.get("width"), int), _so(b.get("height"), int), _so(b.get("fps"), float), _so(b.get("size"), int), _chu(b.get("ext"), 12),
        _chu(b.get("rel"), 500), _chu(b.get("thumb_rel"), 500), _chu(b.get("audio_rel"), 500), 1 if b.get("audio_rel") else 0,
        _chu(pub.get("status"), 16), _chu(b.get("workflow_id"), 64), _chu(sp.get("workflow"), 80), _chu(sp.get("source_id"), 64),
        _so(flow.get("attempts"), int), _chu(flow.get("at"), 25), _chu(b.get("completed_at"), 25),
        _chu(loai.get("at") if isinstance(loai, dict) else None, 25),
        1 if loai else 0, 1 if b.get("archived") else 0, len(chia) if isinstance(chia, list) else 0,
    )


def _cot_loc(nut: str, b) -> tuple:
    """Các cột để lọc/đếm bằng SQL, đúng thứ tự `TEN_COT_LOC`: nen_tang, quy_trinh, thanh_pham, hoan_thanh, da_loai, them_luc, các cột `COT_KHO`, cot_pb.
    Dữ liệu thật vẫn là `j`; sai lệch ở đây chỉ làm lọc sai chứ không làm mất dữ liệu (dòng được tính lại khi bản ghi đổi hoặc khi tăng `PB_COT`)."""
    trong_kho = (None,) * len(COT_KHO)
    if not isinstance(b, dict):
        return ("", "", 0, 0, 0, "") + trong_kho + (PB_COT,)
    nen_tang = str(b.get("platform") or "")[:40]
    if nut != fb.NUT_CHI_MUC:
        return (nen_tang, "", 0, 0, 0, str(b.get("added_at") or b.get("created_at") or "")[:25]) + trong_kho + (PB_COT,)
    flow = b.get("flow") if isinstance(b.get("flow"), dict) else {}
    return (nen_tang, str(flow.get("status") or "")[:12], 1 if b.get("product") else 0, 1 if b.get("completed") else 0,
            1 if (b.get("excluded") or b.get("archived")) else 0, str(b.get("added_at") or "")[:25]) + _cot_kho(b) + (PB_COT,)


def _nang_cap_cot(db: sqlite3.Connection) -> None:
    """DB cũ chưa có các cột mới: thêm cột (ALTER ADD COLUMN, không đụng `j`), tạo chỉ mục, rồi tính lại cột cho các dòng có `cot_pb` cũ hơn `PB_COT`.
    Chạy một lần lúc mở DB; trước khi tính lại dòng cũ có chép nguyên DB sang `backup/truoc-cot-<ngày giờ>.db`."""
    da_co = {r[1] for r in db.execute("PRAGMA table_info(ban_ghi)")}
    for ten, kieu in COT_KHO:
        if ten not in da_co:
            db.execute(f"ALTER TABLE ban_ghi ADD COLUMN {ten} {kieu}")
    if "cot_pb" not in da_co:
        db.execute("ALTER TABLE ban_ghi ADD COLUMN cot_pb INTEGER NOT NULL DEFAULT 0")
    db.execute("CREATE INDEX IF NOT EXISTS ix_ban_ghi_video_key ON ban_ghi(nut, video_key)")
    db.execute("CREATE INDEX IF NOT EXISTS ix_ban_ghi_kenh ON ban_ghi(nut, nen_tang, kenh)")
    db.execute("CREATE INDEX IF NOT EXISTS ix_ban_ghi_nguon ON ban_ghi(nut, nguon_id)")      # thành phẩm của một video gốc (tab Hoàn thành)
    can_tinh = db.execute("SELECT nut, khoa, j FROM ban_ghi WHERE cot_pb < ?", (PB_COT,)).fetchall()
    if not can_tinh:
        return
    try:                                                  # DB đã có dữ liệu thật: giữ một bản trước khi tính lại cột
        thu_muc = thu_muc_sao_luu()
        thu_muc.mkdir(parents=True, exist_ok=True)
        tep = thu_muc / f"truoc-cot-{time.strftime('%Y%m%d-%H%M%S')}.db"
        db_dich = database.mo_sqlite(tep)
        try:
            db.backup(db_dich)
        finally:
            db_dich.close()
    except (OSError, sqlite3.Error) as loi:
        nhat_ky.warning("Không chép được bản DB trước khi tính lại cột (%s); vẫn tiếp tục vì `j` không bị sửa", loi)
    cot_set = ", ".join(f"{t} = ?" for t in TEN_COT_LOC)
    db.execute("BEGIN IMMEDIATE")
    try:
        for r in can_tinh:
            try:
                b = json.loads(r["j"])
            except ValueError:
                b = None
            db.execute(f"UPDATE ban_ghi SET {cot_set} WHERE nut = ? AND khoa = ?", (*_cot_loc(r["nut"], b), r["nut"], r["khoa"]))
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    nhat_ky.info("Đã tính lại cột thuộc tính cho %d bản ghi (phiên bản cột %d)", len(can_tinh), PB_COT)


# ---------------------------------------------------------------- nạp / chuyển dữ liệu cũ
def _doc_tu_db(nut: str):
    """(văn bản JSON | None, phiên bản, snap) nếu nút đã có trong DB; None nếu chưa từng được chuyển."""
    db = ket_noi()
    try:
        hang = db.execute("SELECT kieu, phien_ban, co_du_lieu FROM nut WHERE nut = ?", (nut,)).fetchone()
        if hang is None:
            return None
        if not hang["co_du_lieu"]:
            return None, hang["phien_ban"], {}
        if hang["kieu"] == "ds":
            cac_dong = db.execute("SELECT khoa, q, j FROM ban_ghi WHERE nut = ? ORDER BY q", (nut,)).fetchall()
            return "[" + ",".join(r["j"] for r in cac_dong) + "]", hang["phien_ban"], {r["khoa"]: (r["j"], r["q"]) for r in cac_dong}
        kq = db.execute("SELECT van_ban FROM khoi WHERE nut = ?", (nut,)).fetchone()
        return (kq["van_ban"] if kq else None), hang["phien_ban"], {}
    except sqlite3.Error as loi:
        raise HTTPException(503, f"Không đọc được dữ liệu '{nut}' từ cơ sở dữ liệu: {loi}") from None
    finally:
        db.close()


def _thu_muc_truoc() -> Path:
    return THU_MUC_DU_LIEU / "backup" / "truoc-sqlite"


def _doc_nguon_cu(nut: str):
    """(văn bản JSON | None, nguồn, đường dẫn file cục bộ cần chuyển đi | None). Ném 503 nếu nguồn thật không với tới được (không bao giờ coi là trống)."""
    cau_hinh = fb._doc_cau_hinh()
    if cau_hinh and cau_hinh["chinh"]:
        try:
            v2 = fb._doc_v2(cau_hinh, nut) if nut in NUT_DANH_SACH else None
            if v2 is not None:
                return v2[0], "firebase", None
            tren_mang = fb._goi(cau_hinh, "GET", f"{cau_hinh['root']}/{nut}", han=fb.HAN_CHO_NAP * 3)
        except fb.LoiFirebase as loi:
            raise HTTPException(503, f"Chưa chuyển được dữ liệu '{nut}' từ Firebase sang SQLite ({loi}). Kiểm tra mạng rồi thử lại.") from None
        van_ban = tren_mang.get("json") if isinstance(tren_mang, dict) and isinstance(tren_mang.get("json"), str) else None
        if van_ban is not None:
            return van_ban, "firebase", None
    tep = fb._duong_dan_cua_nut(nut)       # không dùng Firebase, hoặc Firebase còn trống mà máy còn file cũ: lấy file
    if tep.is_file():
        try:
            return tep.read_text(encoding="utf-8"), "tep", tep
        except OSError as loi:
            raise HTTPException(503, f"Không đọc được file cũ {tep.name}: {loi}") from None
    return None, "trong", None


def _ghi_nut(db: sqlite3.Connection, nut: str, van_ban, snap_cu: dict, nguon: str = "") -> dict:
    """Ghi một nút trong giao dịch ĐANG MỞ; trả snap mới. Danh sách: chỉ chạm dòng đổi."""
    kieu = "ds" if nut in NUT_DANH_SACH else "khoi"
    bay_gio = time.time()
    db.execute("INSERT INTO nut (nut, kieu, phien_ban, co_du_lieu, nguon, sua_luc) VALUES (?,?,0,0,?,?) ON CONFLICT(nut) DO NOTHING", (nut, kieu, nguon, bay_gio))
    snap_moi: dict = {}
    if van_ban is None:
        db.execute("DELETE FROM ban_ghi WHERE nut = ?", (nut,))
        db.execute("DELETE FROM khoi WHERE nut = ?", (nut,))
        db.execute("UPDATE nut SET co_du_lieu = 0, phien_ban = phien_ban + 1, sua_luc = ? WHERE nut = ?", (bay_gio, nut))
        return snap_moi
    if kieu == "ds":
        ds = json.loads(van_ban)
        if not isinstance(ds, list):
            raise HTTPException(500, f"Dữ liệu '{nut}' phải là một danh sách.")
        ban = _xep_khoa(ds)
        for q, (khoa, b, j) in enumerate(ban):
            snap_moi[khoa] = (j, q)
            if snap_cu.get(khoa) != (j, q):
                db.execute(_CAU_GHI_DONG, (nut, khoa, q, j, *_cot_loc(nut, b)))
        for khoa in snap_cu.keys() - snap_moi.keys():
            db.execute("DELETE FROM ban_ghi WHERE nut = ? AND khoa = ?", (nut, khoa))
    else:
        db.execute("INSERT OR REPLACE INTO khoi (nut, van_ban) VALUES (?,?)", (nut, van_ban))
    db.execute("UPDATE nut SET co_du_lieu = 1, phien_ban = phien_ban + 1, sua_luc = ? WHERE nut = ?", (bay_gio, nut))
    return snap_moi


def _giao_dich(ham):
    db = ket_noi()
    try:
        db.execute("BEGIN IMMEDIATE")
        try:
            kq = ham(db)
            db.execute("COMMIT")
            return kq
        except BaseException:
            db.execute("ROLLBACK")
            raise
    except sqlite3.Error as loi:
        raise HTTPException(503, f"Không ghi được cơ sở dữ liệu: {loi}") from None
    finally:
        db.close()


def _chuyen_nut_cu(nut: str) -> None:
    """Chuyển dữ liệu cũ của một nút vào DB (gọi khi nút chưa có trong DB, đang giữ `_khoa_bo_nho`)."""
    van_ban, nguon, tep = _doc_nguon_cu(nut)
    if van_ban is not None:
        try:
            json.loads(van_ban)
        except ValueError:
            raise HTTPException(500, f"Dữ liệu cũ của '{nut}' không phải JSON hợp lệ ({nguon}); không ghi đè, hãy kiểm tra thủ công.") from None
        thu_muc = _thu_muc_truoc()
        thu_muc.mkdir(parents=True, exist_ok=True)
        (thu_muc / f"{nut}.{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(van_ban, encoding="utf-8")   # nguyên văn bản cũ, trước khi ghi
    snap = _giao_dich(lambda db: _ghi_nut(db, nut, van_ban, {}, nguon))
    doc_lai = _doc_tu_db(nut)
    if van_ban is not None and (doc_lai is None or json.loads(doc_lai[0] or "null") != json.loads(van_ban)):
        raise HTTPException(500, f"Chuyển '{nut}' sang SQLite xong nhưng đọc lại không khớp; dữ liệu cũ vẫn nguyên ở nguồn.")
    _bo_nho[nut] = {"van_ban": van_ban, "phien_ban": 1, "snap": snap}
    if tep is not None:
        try:
            thu_muc = _thu_muc_truoc()
            thu_muc.mkdir(parents=True, exist_ok=True)
            shutil.move(str(tep), str(thu_muc / f"{tep.name}.{time.strftime('%Y%m%d-%H%M%S')}"))
        except OSError as loi:
            nhat_ky.warning("Đã chuyển %s vào SQLite nhưng không dời được file cũ %s: %s", nut, tep, loi)
    nhat_ky.info("Đã chuyển '%s' sang SQLite (nguồn: %s)", nut, nguon)


def _nap(nut: str) -> None:
    with _khoa_bo_nho:
        if nut in _bo_nho:
            return
        co = _doc_tu_db(nut)
        if co is None:
            _chuyen_nut_cu(nut)
            return
        van_ban, phien_ban, snap = co
        _bo_nho[nut] = {"van_ban": van_ban, "phien_ban": max(1, phien_ban), "snap": snap}


# ---------------------------------------------------------------- giao diện cho luu_tru
def doc(nut: str):
    """Chuỗi JSON hiện tại của nút (None = chưa có dữ liệu). Ném 503 nếu chưa chuyển/đọc được dữ liệu."""
    with _khoa_bo_nho:
        if nut not in _bo_nho:
            _nap(nut)
        return _bo_nho[nut]["van_ban"]


def ghi(nut: str, van_ban: str) -> None:
    """Đặt chuỗi JSON mới: ghi xuống đĩa NGAY (xong mới trả) rồi đổi bản trong RAM. Lỗi thì bản trong RAM giữ nguyên."""
    with _khoa_bo_nho:
        if nut not in _bo_nho:
            _nap(nut)
        muc = _bo_nho[nut]
        snap = _giao_dich(lambda db: _ghi_nut(db, nut, van_ban, muc["snap"]))
        muc["van_ban"], muc["snap"] = van_ban, snap
        muc["phien_ban"] += 1


def chu_ky(nut: str):
    """(phiên bản, độ dài) trong RAM, đổi mỗi lần ghi; None nếu chưa nạp. Thay cho (mtime, size) của file."""
    with _khoa_bo_nho:
        muc = _bo_nho.get(nut)
        return None if muc is None else (muc["phien_ban"], len(muc["van_ban"] or ""))


def khoi_dong() -> dict:
    """Gọi đầu `lifespan`: nạp (và chuyển lần đầu) mọi nút. Dừng ở nút đầu tiên lỗi (mất mạng) để khỏi chờ nhiều lần; app vẫn mở, đọc/ghi nút chưa nạp báo 503."""
    if not bat():
        return {}
    kq = {"nap": [], "loi": None}
    try:
        for nut in TAT_CA_NUT:
            _nap(nut)
            kq["nap"].append(nut)
    except HTTPException as loi:
        kq["loi"] = str(loi.detail)
        nhat_ky.warning("Nạp dữ liệu từ cơ sở dữ liệu lúc khởi động: %s", loi.detail)
    return kq


# ---------------------------------------------------------------- trạng thái và sao lưu
def thu_muc_sao_luu() -> Path:
    return THU_MUC_DU_LIEU / "backup"


def liet_ke_sao_luu() -> list:
    try:
        return sorted((t.name for t in thu_muc_sao_luu().iterdir() if t.is_file() and MAU_SAO_LUU.fullmatch(t.name)), reverse=True)
    except OSError:
        return []


def thong_tin() -> dict:
    if not bat():
        return {"enabled": False}
    db = ket_noi()
    try:
        cac_nut = {r["nut"]: {"kieu": r["kieu"], "phien_ban": r["phien_ban"], "nguon": r["nguon"], "co_du_lieu": bool(r["co_du_lieu"])}
                   for r in db.execute("SELECT * FROM nut ORDER BY nut")}
        for nut, d in cac_nut.items():
            d["so_ban_ghi"] = db.execute("SELECT COUNT(*) n FROM ban_ghi WHERE nut = ?", (nut,)).fetchone()["n"] if d["kieu"] == "ds" else None
    finally:
        db.close()
    try:
        kich_thuoc = DB_FILE.stat().st_size
    except OSError:
        kich_thuoc = 0
    return {"enabled": True, "file": DB_FILE.name, "bytes": kich_thuoc, "nodes": cac_nut, "backups": liet_ke_sao_luu()}


def sao_luu(ten_tep: str = None) -> dict:
    """Chép nhất quán cả DB ra data/backup/autoreup-YYYYMMDD.db (API sao lưu của SQLite, an toàn khi đang ghi). Giữ SO_BAN_SAO_LUU bản gần nhất."""
    if not bat():
        raise HTTPException(409, "SQLite chính đang tắt (SQLITE_CHINH=0).")
    ten = ten_tep or f"autoreup-{time.strftime('%Y%m%d')}.db"
    if not MAU_SAO_LUU.fullmatch(ten):
        raise HTTPException(400, "Tên file sao lưu không hợp lệ.")
    thu_muc = thu_muc_sao_luu()
    thu_muc.mkdir(parents=True, exist_ok=True)
    dich = thu_muc / ten
    tam = dich.with_name(dich.name + ".tmp")
    nguon = ket_noi()
    try:
        tam.unlink(missing_ok=True)
        db_dich = database.mo_sqlite(tam)
        try:
            nguon.backup(db_dich)
        finally:
            db_dich.close()
    except (OSError, sqlite3.Error) as loi:
        raise HTTPException(503, f"Không sao lưu được: {loi}") from None
    finally:
        nguon.close()
    os.replace(tam, dich)
    for cu in liet_ke_sao_luu()[SO_BAN_SAO_LUU:]:
        try:
            (thu_muc / cu).unlink()
        except OSError:
            pass
    return {"file": ten, "bytes": dich.stat().st_size}


def start_sao_luu_hang_ngay() -> None:
    """Luồng nền: mỗi 30 phút kiểm tra, chưa có bản sao lưu của hôm nay thì tạo (`CSDL_SAO_LUU=0` để tắt)."""
    if os.environ.get("CSDL_SAO_LUU") == "0" or not bat():
        return

    def vong():
        time.sleep(60)
        while True:
            try:
                if not (thu_muc_sao_luu() / f"autoreup-{time.strftime('%Y%m%d')}.db").exists():
                    sao_luu()
            except Exception:   # noqa: BLE001 - sao lưu hỏng thì thử lại ở lượt sau, không làm sập server
                nhat_ky.exception("Sao lưu cơ sở dữ liệu hằng ngày lỗi")
            time.sleep(1800)

    threading.Thread(target=vong, name="csdl-backup", daemon=True).start()
