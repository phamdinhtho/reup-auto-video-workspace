"""Kiểu cột SQLAlchemy dùng chung cho các mô hình bảng (SQLModel) trong `database/models/`.

Mục đích: mô hình bảng sinh ra ĐÚNG lược đồ SQLite mà code cũ viết tay (cột `INTEGER` 0/1 cho bool, cột `TEXT` chứa JSON), nên file
`data/*.db` đã có dùng lại được không cần chuyển dữ liệu, và dữ liệu ghi ra giống từng byte với trước khi dùng SQLModel."""
import json

from sqlalchemy import Integer, Text, TypeDecorator


class BoolInt(TypeDecorator):
    """Cột `INTEGER` lưu 0/1, đọc ra là `bool` (kiểu `Boolean` có sẵn của SQLAlchemy sẽ sinh cột `BOOLEAN`, khác lược đồ cũ)."""
    impl = Integer
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else int(bool(value))

    def process_result_value(self, value, dialect):
        return None if value is None else bool(value)


class JsonText(TypeDecorator):
    """Cột `TEXT` chứa JSON của một đối tượng. Giữ nguyên chữ có dấu (`ensure_ascii=False`, kiểu `JSON` có sẵn sẽ thoát thành \\uXXXX) và
    đọc chữ hỏng ra `{}` thay vì ném lỗi, như hàm đọc viết tay trước đây."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else json.dumps(value, ensure_ascii=False)

    def process_result_value(self, value, dialect):
        try:
            return json.loads(value or "{}")
        except ValueError:
            return {}
