"""Bộ test AutoReup."""
import os

# Khi chạy test thì KHÔNG bao giờ đồng bộ lên Firebase thật, kể cả khi data/firebase.json đã bật (test riêng của Firebase tự bật lại với máy chủ giả).
os.environ.setdefault("FIREBASE_SYNC", "0")

# Cũng không bao giờ dùng trình duyệt chung / hồ sơ thật khi chạy test, kể cả khi data/trinh_duyet.json đã bật (test riêng tự bật lại với đối tượng giả).
os.environ.setdefault("TRINH_DUYET_CHUNG", "0")
os.environ.setdefault("TRINH_DUYET_HIEN", "0")

# Không tự đọc phụ đề trên hình bằng RapidOCR mỗi lần test gọi `phu_de_meta.run` (chậm, kết quả theo máy); test của `chinh_gio_ocr` tự bật lại.
os.environ.setdefault("META_CHINH_GIO_OCR", "0")

# Cũng không bao giờ đọc/ghi thư mục dữ liệu thật `data/` khi chạy test: cấu hình AI web chat (data/webchat.json, chatgptweb.json...) đang bật trên máy
# làm test dịch/viết nội dung thật sự mở trình duyệt và gọi DeepSeek/ChatGPT (chậm hàng trăm giây, kết quả đổi theo máy). Test nào cần cấu hình
# thì tự patch `CONFIG_FILE` của module như trước. Đồng thời tách luôn cơ sở dữ liệu (lỗi AI web chat được ghi tự động khi hàm AI bị mock cho lỗi).
import tempfile as _tempfile
_THU_MUC_TEST = _tempfile.mkdtemp(prefix="autoreup-test-data-")
os.environ.setdefault("DATA_DIR", _THU_MUC_TEST)
os.environ.setdefault("AUTOREUP_DB", os.path.join(_THU_MUC_TEST, "autoreup.db"))
