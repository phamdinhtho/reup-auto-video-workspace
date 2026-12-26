"""Mô hình bảng (SQLModel) của `data/lich_tang.db`: việc lịch của 3 tầng, lịch sử các lần chạy và dấu một lần.

THÍ ĐIỂM SQLModel (14/11/2026), chỉ trên DB này. Mô hình được khai báo để sinh ĐÚNG lược đồ viết tay trước đó (test
`tests/database/test_lich_tang_sqlmodel.py` giữ bản cũ để so từng cột, khoá ngoại, chỉ mục), nên file `lich_tang.db` đã có dùng tiếp được.
Lưu ý khi dùng: lớp `table=True` KHÔNG kiểm tra dữ liệu khi tạo (kiểm ở `he_thong/services/lich_tang.py` như cũ) và `model_dump()` của bản ghi
nạp từ DB không giữ thứ tự khai báo (dùng `model_fields` nếu cần thứ tự). SQLAlchemy không tự sắp thứ tự chèn theo khoá ngoại khi không có
`relationship`: chèn việc cha và lần chạy con trong CÙNG một phiên thì phải `flush()` giữa hai bước.
Nằm trong `database/` (không phải `he_thong/models/`) vì `database/` định nghĩa lược đồ và không được import domain."""
from sqlalchemy import Index, REAL, Text, text
from sqlmodel import Field, SQLModel

from backend.database.kieu_cot import BoolInt, JsonText


class Viec(SQLModel, table=True):
    """Một việc lịch: loại việc đã đăng ký + tham số + lịch (mỗi N giờ hoặc hằng ngày lúc HH:MM)."""
    __tablename__ = "viec"

    id: str = Field(primary_key=True, sa_type=Text)
    tang: str = Field(sa_type=Text)                      # luu_tru | xu_ly | studio
    loai: str = Field(sa_type=Text)
    ten: str = Field(sa_type=Text)
    bat: bool = Field(default=False, sa_type=BoolInt, sa_column_kwargs={"server_default": text("0")})
    che_do: str = Field(default="khoang", sa_type=Text, sa_column_kwargs={"server_default": text("'khoang'")})
    moi_gio: float = Field(default=6, sa_type=REAL, sa_column_kwargs={"server_default": text("6")})
    luc: str = Field(default="08:00", sa_type=Text, sa_column_kwargs={"server_default": text("'08:00'")})
    tham_so: dict = Field(default_factory=dict, sa_type=JsonText, sa_column_kwargs={"server_default": text("'{}'")})
    lan_toi: float | None = Field(default=None, sa_type=REAL)
    tao_luc: float = Field(sa_type=REAL)
    sua_luc: float = Field(sa_type=REAL)
    # Khung giờ chạy (21/11/2026, người dùng: "đăng thành phẩm, thêm trong khung giờ"): thêm SAU cùng vì DB đã có được thêm cột bằng ALTER TABLE
    # (`csdl_lich_tang.COT_THEM`), cột mới luôn nằm cuối bảng. Tắt = không giới hạn (việc cũ chạy như trước).
    khung_bat: bool = Field(default=False, sa_type=BoolInt, sa_column_kwargs={"server_default": text("0")})
    khung_tu: str = Field(default="07:00", sa_type=Text, sa_column_kwargs={"server_default": text("'07:00'")})
    khung_den: str = Field(default="22:00", sa_type=Text, sa_column_kwargs={"server_default": text("'22:00'")})


Index("ix_viec_tang", Viec.tang, Viec.bat, Viec.lan_toi)


class LanChay(SQLModel, table=True):
    """Một lần chạy của một việc (xoá việc thì xoá theo qua khoá ngoại)."""
    __tablename__ = "lan_chay"

    id: str = Field(primary_key=True, sa_type=Text)
    viec_id: str = Field(foreign_key="viec.id", ondelete="CASCADE", sa_type=Text)
    tang: str = Field(sa_type=Text)
    kieu: str = Field(sa_type=Text)                      # auto | tay
    bat_dau: float = Field(sa_type=REAL)
    ket_thuc: float | None = Field(default=None, sa_type=REAL)
    trang_thai: str = Field(default="chay", sa_type=Text, sa_column_kwargs={"server_default": text("'chay'")})
    ket_qua: str = Field(default="", sa_type=Text, sa_column_kwargs={"server_default": text("''")})
    loi: str = Field(default="", sa_type=Text, sa_column_kwargs={"server_default": text("''")})


Index("ix_lan_chay", LanChay.viec_id, LanChay.bat_dau.desc())


class Meta(SQLModel, table=True):
    """Dấu một lần (ví dụ đã chuyển cấu hình cũ của quy trình)."""
    __tablename__ = "meta"

    khoa: str = Field(primary_key=True, sa_type=Text)
    gia_tri: str = Field(sa_type=Text)


# các bảng của DB này: tạo bằng `SQLModel.metadata.create_all(engine, tables=CAC_BANG)` (metadata dùng chung cả ứng dụng nên luôn chỉ rõ bảng)
CAC_BANG = [Viec.__table__, LanChay.__table__, Meta.__table__]
