"""Bộ test AutoReup."""
import os

# Khi chạy test thì KHÔNG bao giờ đồng bộ lên Firebase thật, kể cả khi data/firebase.json đã bật (test riêng của Firebase tự bật lại với máy chủ giả).
os.environ.setdefault("FIREBASE_SYNC", "0")

# Không bật luồng bình luận link YouTube trên Facebook (mở trình duyệt thật) khi chạy test.
os.environ.setdefault("BINH_LUAN_FB", "0")

# Cũng không bao giờ dùng trình duyệt chung / hồ sơ thật khi chạy test, kể cả khi data/trinh_duyet.json đã bật (test riêng tự bật lại với đối tượng giả).
os.environ.setdefault("TRINH_DUYET_CHUNG", "0")
os.environ.setdefault("TRINH_DUYET_HIEN", "0")

# Không tự đọc phụ đề trên hình bằng RapidOCR mỗi lần test gọi `phu_de_meta.run` (chậm, kết quả theo máy); test của `chinh_gio_ocr` tự bật lại.
os.environ.setdefault("META_CHINH_GIO_OCR", "0")

# Không tự lấy lời theo mốc phụ đề in trên hình (`moc_phu_de`, giải mã cả video + RapidOCR) mỗi lần test gọi `gather_cues`; test của nó tự bật lại.
os.environ.setdefault("LOI_GOC_MOC_PHU_DE", "0")

# Không để `gather_cues` gọi Claude Code CLI thật chuẩn hoá lời đọc từ hình (`chuan_hoa_loi_goc`, lớp 2) khi máy có Claude sẵn sàng, và không ghi thêm bước
# `src:chuan` vào các test đếm bước của lời gốc; test của nó (tests/phu_de/test_chuan_hoa_loi_goc.py) tự bật công tắc bằng mock.
os.environ.setdefault("LOI_GOC_CHUAN_HOA_CLAUDE", "0")

# Không tạo ảnh bìa mới SỚM ở luồng nền mỗi lần test chạy một video (`quy_trinh._bat_dau_anh_bia_som` sẽ gọi AI tạo ảnh thật, và luồng nền ghi công đoạn
# lẫn vào thứ tự mà test kiểm); test của ảnh bìa sớm (tests/tu_dong_hoa/test_anh_bia_som.py) tự bật lại.
os.environ.setdefault("ANH_BIA_SOM", "0")

# Ngưỡng ổ đĩa của việc tự động (kho.O_DIA_*) tắt khi chạy test: máy còn ít chỗ thì mọi test lấy video / chạy quy trình sẽ bị chặn; test riêng tự đặt ngưỡng.
os.environ.setdefault("KHO_O_DIA_LAY_GB", "0")
os.environ.setdefault("KHO_O_DIA_XU_LY_GB", "0")

# Không hiện thông báo thật của Windows khi test chạy lifespan hoặc gọi `thong_bao_windows`; test riêng của nó tự bật lại với hàm hiện giả.
os.environ.setdefault("THONG_BAO_WINDOWS", "0")
os.environ.setdefault("BAN_TIN_SANG", "0")     # không bật luồng bản tin buổi sáng khi test chạy lifespan
os.environ.setdefault("LUOT_XEM", "0")         # không bật luồng sổ bài đã đăng / đo lượt xem (mở TikTok Studio, Business Suite) khi test chạy lifespan
os.environ.setdefault("LUOT_XEM_HAN_CHE", "0") # `luot_xem.do` không đọc hạn chế trên YouTube Studio (mở trình duyệt, chuyển kênh); test riêng tự bật

# Cũng không bao giờ đọc/ghi thư mục dữ liệu thật `data/` khi chạy test: cấu hình AI web chat (data/webchat.json, chatgptweb.json...) đang bật trên máy
# làm test dịch/viết nội dung thật sự mở trình duyệt và gọi DeepSeek/ChatGPT (chậm hàng trăm giây, kết quả đổi theo máy). Test nào cần cấu hình
# thì tự patch `CONFIG_FILE` của module như trước. Đồng thời tách luôn cơ sở dữ liệu (lỗi AI web chat được ghi tự động khi hàm AI bị mock cho lỗi).
import tempfile as _tempfile
_THU_MUC_TEST = _tempfile.mkdtemp(prefix="autoreup-test-data-")
os.environ.setdefault("DATA_DIR", _THU_MUC_TEST)
os.environ.setdefault("AUTOREUP_DB", os.path.join(_THU_MUC_TEST, "autoreup.db"))
