"""Cơ sở dữ liệu SQLite của tab Nội dung: Page, kế hoạch 3 ngày, bài viết (kèm các phiên bản), mẫu prompt, lần chạy.

Một file `data/noi_dung.db` (đổi bằng NOI_DUNG_DB), chỉ dùng thư viện chuẩn. Khác các file JSON còn lại của app: dữ liệu ở đây
nhiều bản ghi (mỗi Page vài trăm bài), cần lọc theo trạng thái / ngày / từ khoá và giữ lịch sử phiên bản nên dùng SQL. File này KHÔNG
nằm trong danh sách đồng bộ Firebase (`dong_bo_firebase.CAC_NUT`) và không chứa bí mật; sao lưu bằng cách chép file.

Mỗi lời gọi mở một kết nối ngắn (WAL, khoá ngoại bật, chờ khoá tối đa 5 giây) nên luồng hẹn giờ, luồng viết bài và các route
không dùng chung kết nối. Cấu trúc có số phiên bản (`PRAGMA user_version`); thêm cột/bảng thì thêm một bước vào `MIGRATIONS`.
"""

from contextlib import contextmanager
from datetime import datetime
import os
from pathlib import Path
import sqlite3
import threading

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

DB_FILE = Path(os.environ.get("NOI_DUNG_DB") or THU_MUC_DU_LIEU / "noi_dung.db")

# Trạng thái của bài. Luồng chuẩn: chua_viet → dang_viet → da_viet → da_duyet → da_dang. `loi` = viết lỗi quá số lần cho phép.
TRANG_THAI_BAI = ("chua_viet", "dang_viet", "da_viet", "da_duyet", "da_dang", "bo_qua", "loi")
# Trạng thái ảnh của bài (tách khỏi chữ): ảnh lỗi không làm hỏng bài. `bo_qua` = người dùng không muốn ảnh cho bài này.
TRANG_THAI_ANH = ("chua", "dang_tao", "xong", "loi", "bo_qua")
# Trạng thái ĐĂNG lên Facebook của bài (tách khỏi `trang_thai`): '' (chưa đăng) | cho | dang | da_bam (đã bấm Đăng: bài CÓ THỂ đã lên, tuyệt đối không tự đăng lại) |
# da_dang | loi (lỗi TRƯỚC khi bấm Đăng nên chắc chắn chưa có bài) | chay_thu (đã chạy thử tới nút Đăng, chưa đăng).
TRANG_THAI_DANG = ("", "cho", "dang", "da_bam", "da_dang", "loi", "chay_thu")
# Người dùng được tự đặt các trạng thái này (dang_viet và loi do hệ thống đặt)
TRANG_THAI_TU_DAT = ("chua_viet", "da_viet", "da_duyet", "da_dang", "bo_qua")
# Kiểu bài của Page: dài (bài viết đầy đủ, ảnh minh hoạ) hoặc ngắn hài hước (chữ vài dòng, ảnh có nhân vật + phụ đề). `phu_de_do`: ai (AI vẽ luôn phụ đề lên ảnh, mặc định) hoặc
# autoreup (AI chỉ vẽ nhân vật và cảnh không có chữ, AutoReup vẽ phụ đề bằng font đủ dấu).
KIEU_BAI = ("dai", "ngan_hai")
PHU_DE_DO = ("ai", "autoreup")
NEN_TANG = ("facebook", "youtube", "tiktok", "instagram", "threads", "khac")

_khoi_tao_lock = threading.Lock()
_da_khoi_tao: set[str] = set()

MIGRATIONS = [
    # --- phiên bản 1: cấu trúc đầu tiên
    """
    CREATE TABLE trang (
        id TEXT PRIMARY KEY,
        ten TEXT NOT NULL,
        chu_de TEXT NOT NULL,
        doi_tuong TEXT NOT NULL DEFAULT '',
        giong_van TEXT NOT NULL DEFAULT '',
        nen_tang TEXT NOT NULL DEFAULT 'facebook',
        ngon_ngu TEXT NOT NULL DEFAULT 'vi',
        so_ngay INTEGER NOT NULL DEFAULT 3,
        so_bai_ngay INTEGER NOT NULL DEFAULT 6,
        khung_gio TEXT NOT NULL DEFAULT '07:00,09:30,12:00,15:00,19:00,21:00',
        tu_dong_ke_hoach INTEGER NOT NULL DEFAULT 0,
        gio_lap_ke_hoach TEXT NOT NULL DEFAULT '05:00',
        tu_dong_viet INTEGER NOT NULL DEFAULT 0,
        viet_truoc_phut INTEGER NOT NULL DEFAULT 90,
        tao_anh INTEGER NOT NULL DEFAULT 1,
        ghi_chu TEXT NOT NULL DEFAULT '',
        luu_tru INTEGER NOT NULL DEFAULT 0,
        tao_luc TEXT NOT NULL,
        sua_luc TEXT NOT NULL
    );
    CREATE TABLE ke_hoach (
        id TEXT PRIMARY KEY,
        trang_id TEXT NOT NULL REFERENCES trang(id) ON DELETE CASCADE,
        bat_dau TEXT NOT NULL,
        so_ngay INTEGER NOT NULL,
        so_bai_ngay INTEGER NOT NULL,
        trang_thai TEXT NOT NULL DEFAULT 'dang_lap',
        nguon TEXT NOT NULL DEFAULT 'tay',
        canh_bao TEXT NOT NULL DEFAULT '',
        loi TEXT NOT NULL DEFAULT '',
        chat_url TEXT NOT NULL DEFAULT '',
        tao_luc TEXT NOT NULL,
        xong_luc TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX ix_ke_hoach_trang ON ke_hoach(trang_id, bat_dau);
    CREATE TABLE bai (
        id TEXT PRIMARY KEY,
        ke_hoach_id TEXT NOT NULL REFERENCES ke_hoach(id) ON DELETE CASCADE,
        trang_id TEXT NOT NULL REFERENCES trang(id) ON DELETE CASCADE,
        ma TEXT NOT NULL,
        ngay INTEGER NOT NULL,
        stt INTEGER NOT NULL,
        gio_du_kien TEXT NOT NULL,
        chu_de TEXT NOT NULL,
        tieu_de_du_kien TEXT NOT NULL DEFAULT '',
        goc_trien_khai TEXT NOT NULL DEFAULT '',
        dang_bai TEXT NOT NULL DEFAULT '',
        muc_tieu TEXT NOT NULL DEFAULT '',
        trang_thai TEXT NOT NULL DEFAULT 'chua_viet',
        tieu_de TEXT NOT NULL DEFAULT '',
        noi_dung TEXT NOT NULL DEFAULT '',
        hashtags TEXT NOT NULL DEFAULT '',
        so_lan_viet INTEGER NOT NULL DEFAULT 0,
        so_lan_loi INTEGER NOT NULL DEFAULT 0,
        loi TEXT NOT NULL DEFAULT '',
        thu_lai_luc TEXT NOT NULL DEFAULT '',
        chat_url TEXT NOT NULL DEFAULT '',
        anh_trang_thai TEXT NOT NULL DEFAULT 'chua',
        anh_loi TEXT NOT NULL DEFAULT '',
        anh_so_lan_loi INTEGER NOT NULL DEFAULT 0,
        anh_thu_lai_luc TEXT NOT NULL DEFAULT '',
        ghi_chu TEXT NOT NULL DEFAULT '',
        tao_luc TEXT NOT NULL,
        sua_luc TEXT NOT NULL,
        viet_luc TEXT NOT NULL DEFAULT '',
        duyet_luc TEXT NOT NULL DEFAULT '',
        dang_luc TEXT NOT NULL DEFAULT '',
        UNIQUE (ke_hoach_id, ma)
    );
    CREATE INDEX ix_bai_trang_thai ON bai(trang_id, trang_thai);
    CREATE INDEX ix_bai_gio ON bai(gio_du_kien);
    CREATE INDEX ix_bai_ke_hoach ON bai(ke_hoach_id, ngay, stt);
    CREATE TABLE phien_ban (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bai_id TEXT NOT NULL REFERENCES bai(id) ON DELETE CASCADE,
        so INTEGER NOT NULL,
        tieu_de TEXT NOT NULL DEFAULT '',
        noi_dung TEXT NOT NULL,
        hashtags TEXT NOT NULL DEFAULT '',
        nguon TEXT NOT NULL,
        tao_luc TEXT NOT NULL,
        UNIQUE (bai_id, so)
    );
    CREATE TABLE anh_bai (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bai_id TEXT NOT NULL REFERENCES bai(id) ON DELETE CASCADE,
        so INTEGER NOT NULL,
        tep TEXT NOT NULL,
        nguon TEXT NOT NULL,
        chon INTEGER NOT NULL DEFAULT 1,
        tao_luc TEXT NOT NULL,
        UNIQUE (bai_id, so)
    );
    CREATE TABLE mau_prompt (
        loai TEXT PRIMARY KEY,
        noi_dung TEXT NOT NULL,
        phien_ban INTEGER NOT NULL DEFAULT 1,
        sua_luc TEXT NOT NULL
    );
    CREATE TABLE lan_chay (
        id TEXT PRIMARY KEY,
        loai TEXT NOT NULL,
        trang_id TEXT NOT NULL DEFAULT '',
        ke_hoach_id TEXT NOT NULL DEFAULT '',
        bai_id TEXT NOT NULL DEFAULT '',
        nguon TEXT NOT NULL DEFAULT 'tay',
        trang_thai TEXT NOT NULL DEFAULT 'cho',
        thong_bao TEXT NOT NULL DEFAULT '',
        bat_dau TEXT NOT NULL,
        ket_thuc TEXT NOT NULL DEFAULT '',
        thoi_gian_ms INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX ix_lan_chay_luc ON lan_chay(bat_dau);
    CREATE TABLE cai_dat (khoa TEXT PRIMARY KEY, gia_tri TEXT NOT NULL);
    """,
    # --- phiên bản 2: Page liên kết với "Nơi đăng" Facebook (mục Lịch) và đề xuất chủ đề của AI
    """
    ALTER TABLE trang ADD COLUMN dich_dang_id TEXT NOT NULL DEFAULT '';
    ALTER TABLE trang ADD COLUMN de_xuat_ai INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE trang ADD COLUMN de_xuat_trang_thai TEXT NOT NULL DEFAULT '';
    ALTER TABLE trang ADD COLUMN de_xuat_loi TEXT NOT NULL DEFAULT '';
    CREATE UNIQUE INDEX ux_trang_dich_dang ON trang(dich_dang_id) WHERE dich_dang_id <> '';
    """,
    # --- phiên bản 3: ghi nhận AI nào đã viết (Claude, hoặc ChatGPT khi Claude hết lượt)
    """
    ALTER TABLE bai ADD COLUMN ai_viet TEXT NOT NULL DEFAULT '';
    ALTER TABLE ke_hoach ADD COLUMN ai TEXT NOT NULL DEFAULT '';
    """,
    # --- phiên bản 4: đăng bài lên Facebook (bộ đăng có sẵn của AutoReup) và công tắc tự đăng theo Page
    """
    ALTER TABLE trang ADD COLUMN tu_dang INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE trang ADD COLUMN tu_dang_khong_duyet INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE trang ADD COLUMN chay_thu_luc TEXT NOT NULL DEFAULT '';
    ALTER TABLE bai ADD COLUMN dang_trang_thai TEXT NOT NULL DEFAULT '';
    ALTER TABLE bai ADD COLUMN dang_loi TEXT NOT NULL DEFAULT '';
    ALTER TABLE bai ADD COLUMN dang_buoc TEXT NOT NULL DEFAULT '';
    ALTER TABLE bai ADD COLUMN dang_nguon TEXT NOT NULL DEFAULT '';
    ALTER TABLE bai ADD COLUMN dang_chay_thu INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE bai ADD COLUMN chay_thu_luc TEXT NOT NULL DEFAULT '';
    """,
    # --- phiên bản 5: kiểu bài NGẮN HÀI HƯỚC (ảnh có nhân vật + phụ đề). `kieu_bai` ghi theo từng kế hoạch lúc lập nên đổi kiểu của Page không làm hỏng bài cũ
    """
    ALTER TABLE trang ADD COLUMN kieu_bai TEXT NOT NULL DEFAULT 'dai';
    ALTER TABLE trang ADD COLUMN nhan_vat TEXT NOT NULL DEFAULT '';
    ALTER TABLE trang ADD COLUMN phu_de_do TEXT NOT NULL DEFAULT 'ai';
    ALTER TABLE ke_hoach ADD COLUMN kieu_bai TEXT NOT NULL DEFAULT 'dai';
    ALTER TABLE bai ADD COLUMN phu_de TEXT NOT NULL DEFAULT '';
    ALTER TABLE bai ADD COLUMN canh_anh TEXT NOT NULL DEFAULT '';
    """,
    # --- phiên bản 6: thiết lập RIÊNG TỪNG PAGE: phong cách hài / giọng văn, ảnh mẫu nhân vật (thời điểm đặt; tệp nằm ở thư mục anh_mau), mẫu prompt ghi đè theo Page
    """
    ALTER TABLE trang ADD COLUMN phong_cach TEXT NOT NULL DEFAULT '';
    ALTER TABLE trang ADD COLUMN anh_mau TEXT NOT NULL DEFAULT '';
    CREATE TABLE mau_prompt_trang (
        trang_id TEXT NOT NULL REFERENCES trang(id) ON DELETE CASCADE,
        loai TEXT NOT NULL,
        noi_dung TEXT NOT NULL,
        phien_ban INTEGER NOT NULL DEFAULT 1,
        sua_luc TEXT NOT NULL,
        PRIMARY KEY (trang_id, loai)
    );
    """,
    # --- phiên bản 7: nhóm cuộc trò chuyện RIÊNG của từng Page (mỗi Page, mỗi AI một cuộc, dùng lại nhiều lượt để giữ ngữ cảnh và đỡ tạo cuộc mới liên tục)
    """
    ALTER TABLE trang ADD COLUMN phien_rieng INTEGER NOT NULL DEFAULT 1;
    CREATE TABLE phien_chat (
        trang_id TEXT NOT NULL REFERENCES trang(id) ON DELETE CASCADE,
        ai TEXT NOT NULL,
        url TEXT NOT NULL,
        so_luot INTEGER NOT NULL DEFAULT 1,
        tao_luc TEXT NOT NULL,
        dung_luc TEXT NOT NULL,
        PRIMARY KEY (trang_id, ai)
    );
    """,
]


def bay_gio() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _khoi_tao(ket_noi: sqlite3.Connection) -> None:
    hien_tai = ket_noi.execute("PRAGMA user_version").fetchone()[0]
    for so, buoc in enumerate(MIGRATIONS[hien_tai:], start=hien_tai + 1):
        ket_noi.executescript("BEGIN;" + buoc + f"PRAGMA user_version = {so}; COMMIT;")


@contextmanager
def ket_noi():
    """Kết nối ngắn: commit khi thoát êm, rollback khi lỗi. Dòng trả về truy cập được theo tên cột."""
    khoa = str(DB_FILE)
    try:
        DB_FILE.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(khoa, timeout=5, isolation_level=None)   # tự quản lý giao dịch (executescript ở trên)
    except (OSError, sqlite3.Error):
        raise HTTPException(503, f"Không mở được cơ sở dữ liệu Nội dung ({DB_FILE.name}): kiểm tra quyền ghi thư mục data/.") from None
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA busy_timeout = 5000")
        with _khoi_tao_lock:
            if khoa not in _da_khoi_tao:
                db.execute("PRAGMA journal_mode = WAL")
                _khoi_tao(db)
                _da_khoi_tao.add(khoa)
        db.execute("BEGIN")
        try:
            yield db
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
    except sqlite3.Error as loi:
        raise HTTPException(503, f"Lỗi cơ sở dữ liệu Nội dung ({type(loi).__name__}: {str(loi)[:120]}).") from None
    finally:
        db.close()


def dong(r: sqlite3.Row | None) -> dict | None:
    return None if r is None else {k: r[k] for k in r.keys()}


def cac_dong(rs) -> list[dict]:
    return [{k: r[k] for k in r.keys()} for r in rs]


def doc_cai_dat(db: sqlite3.Connection, khoa: str, mac_dinh: str = "") -> str:
    r = db.execute("SELECT gia_tri FROM cai_dat WHERE khoa = ?", (khoa,)).fetchone()
    return mac_dinh if r is None else r["gia_tri"]


def ghi_cai_dat(db: sqlite3.Connection, khoa: str, gia_tri: str) -> None:
    db.execute("INSERT INTO cai_dat (khoa, gia_tri) VALUES (?, ?) ON CONFLICT(khoa) DO UPDATE SET gia_tri = excluded.gia_tri",
               (khoa, gia_tri))
