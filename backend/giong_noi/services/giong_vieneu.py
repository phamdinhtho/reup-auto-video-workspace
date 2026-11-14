"""Giọng đọc tiếng Việt VieNeu-TTS (mô hình AI chạy tại máy bằng CPU, miễn phí, giấy phép Apache 2.0).

`vieneu` cần Python 3.10 đến 3.13 (phụ thuộc `kaldi-native-fbank` chưa có bản dựng sẵn cho 3.14) nên KHÔNG cài vào
`.venv` của dự án mà chạy trong một Python riêng qua tiến trình con (`worker_vieneu.py`), nạp mô hình một lần rồi giữ
cho các dòng sau. Cấu hình bằng biến môi trường (`run-windows.bat` tự đặt nếu thấy `\\Tools\\vieneu-spike` cùng ổ):
  VIENEU_PYTHON     python.exe của môi trường đã `pip install vieneu`
  VIENEU_MODEL_DIR  thư mục có `main/` (VieNeu-TTS-v3-Turbo) và `codec/` (MOSS-Audio-Tokenizer-Nano-ONNX), file thường
  VIENEU=0          tắt hẳn (quay về giọng edge-tts)
  VIENEU_WORKERS    số tiến trình đọc song song (mặc định 2, tối đa 4; mỗi cái giữ ~1 GB RAM)
Tên giọng trong dự án có tiền tố `vieneu:` (vd. `vieneu:Trúc Ly`) để không lẫn với tên giọng edge-tts.
"""

import atexit
import itertools
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time

TIEN_TO = "vieneu:"

# Cả 25 giọng của mô hình (13/11/2026: người dùng muốn thêm giọng lồng tiếng hay dùng và chia chúng theo thể loại ở ô chọn giọng; trước đó chỉ mở ba giọng đầu, là
# giọng người dùng đã chọn sau khi nghe thử). (tên, giới tính, vùng, phong cách): vùng và phong cách lấy từ mô tả của chính mô hình (`list_preset_voices()`), giao diện gom
# ô chọn giọng theo phong cách. Tên PHẢI đúng từng chữ với mô hình (worker gọi `infer(voice=tên)`). Thứ tự = thứ tự hiện trong danh sách; ba giọng đầu giữ nguyên chỗ.
_BANG_GIONG = [
    ("Trúc Ly", "Female", "Bắc", "Tự nhiên"),
    ("Adam bựa", "Male", "Bắc", "Tự nhiên"),
    ("Thiện Minh", "Male", "Bắc", "Kể chuyện"),
    ("Thiền Tâm Đức", "Male", "Bắc", "Kể chuyện"),
    ("Thanh Bình", "Male", "Bắc", "Kể chuyện"),
    ("Thái Sơn", "Male", "Nam", "Kể chuyện"),
    ("Ngọc Linh", "Female", "Bắc", "Kể chuyện"),
    ("Thục Đoan", "Female", "Nam", "Kể chuyện"),
    ("Đức Trí", "Male", "Nam", "Đọc truyện"),
    ("Mỹ Duyên", "Female", "Nam", "Đọc truyện"),
    ("Quỳnh Anh", "Female", "Bắc", "Đọc truyện"),
    ("Kim Thanh", "Female", "Nam", "Đọc truyện"),
    ("Hải Đăng", "Male", "Bắc", "Tự nhiên"),
    ("Phạm Tuyên", "Male", "Bắc", "Tự nhiên"),
    ("Xuân Vĩnh", "Male", "Bắc", "Tự nhiên"),
    ("Quốc Tuấn", "Male", "Bắc", "Tự nhiên"),
    ("Adam", "Male", "Nam", "Tự nhiên"),
    ("Quang Sơn", "Male", "Trung", "Tự nhiên"),
    ("Ngọc Huyền", "Female", "Bắc", "Tự nhiên"),
    ("Đoan Trang", "Female", "Bắc", "Tự nhiên"),
    ("Ngọc Trân", "Female", "Trung", "Tự nhiên"),
    ("Mai Anh", "Female", "Bắc", "Tin tức"),
    ("Thùy Dung", "Female", "Nam", "Tin tức"),
    ("Minh Đức", "Male", "Bắc", "Tin tức"),
    ("Minh Triết", "Male", "Nam", "Tin tức"),
]
DANH_SACH_GIONG = [(ten, gioi) for ten, gioi, _, _ in _BANG_GIONG]
THONG_TIN_GIONG = {ten: (vung, phong_cach) for ten, _, vung, phong_cach in _BANG_GIONG}
PHONG_CACH = ("Kể chuyện", "Đọc truyện", "Tự nhiên", "Tin tức")      # thứ tự các nhóm ở ô chọn giọng
GIONG_MAC_DINH_THEO_GIOI_TINH = {"Female": "Trúc Ly", "Male": "Adam bựa"}

THOI_GIAN_CHO_KHOI_DONG = 180   # giây: nạp mô hình lần đầu (đo trên i3-10100: ~5 giây khi đã có cache hệ điều hành)
THOI_GIAN_CHO_DONG = 180        # giây cho một dòng đọc (dòng dài nhất ~256 ký tự mất vài giây)
THOI_GIAN_NGHI = 300            # giây rảnh thì tắt tiến trình để nhả bộ nhớ (~1 GB)

TEP_WORKER = Path(__file__).with_name("worker_vieneu.py")


class KhongSanSang(RuntimeError):
    """Không chạy được VieNeu (chưa cài, thiếu mô hình, tiến trình lỗi). Thông báo đã là tiếng Việt, hiển thị được."""


def _lay_python() -> Path | None:
    p = (os.environ.get("VIENEU_PYTHON") or "").strip().strip('"')
    return Path(p) if p else None


def _lay_thu_muc_mo_hinh() -> Path | None:
    p = (os.environ.get("VIENEU_MODEL_DIR") or "").strip().strip('"')
    return Path(p) if p else None


def san_sang() -> bool:
    """Đã cấu hình và đủ file để chạy (chưa khởi động tiến trình)."""
    if (os.environ.get("VIENEU") or "").strip() == "0":
        return False
    py, mo_hinh = _lay_python(), _lay_thu_muc_mo_hinh()
    if not py or not mo_hinh or not py.is_file():
        return False
    return (mo_hinh / "main" / "onnx_update" / "vieneu_prefill.onnx").is_file() and \
        (mo_hinh / "codec" / "moss_audio_tokenizer_decode_full.onnx").is_file()


def ma_giong(ten: str) -> str:
    return TIEN_TO + ten


def giong_hop_le(giong: str) -> bool:
    """Tên giọng (đủ tiền tố) có trong danh sách mở và VieNeu đang dùng được."""
    return giong.startswith(TIEN_TO) and giong[len(TIEN_TO):] in {n for n, _ in DANH_SACH_GIONG} and san_sang()


def giong_mac_dinh(gioi_tinh: str) -> str:
    return ma_giong(GIONG_MAC_DINH_THEO_GIOI_TINH.get(gioi_tinh) or GIONG_MAC_DINH_THEO_GIOI_TINH["Female"])


def nhan_giong(giong: str) -> str:
    return giong[len(TIEN_TO):] if giong.startswith(TIEN_TO) else giong


def danh_sach_catalog() -> list:
    """Danh sách giọng cho `/api/dub/voices` (rỗng khi VieNeu chưa dùng được)."""
    if not san_sang():
        return []
    return [{"name": ma_giong(n), "label": f"{n} (VieNeu)", "locale": "vi-VN", "gender": g, "region": THONG_TIN_GIONG[n][0], "style": THONG_TIN_GIONG[n][1]}
            for n, g in DANH_SACH_GIONG]


# ----- Nhóm tiến trình con -----
# Mô hình ONNX trên CPU chỉ tận dụng một phần các nhân, nên vài tiến trình chạy song song nhanh hơn một tiến trình (đã đo 21/10/2026
# trên i3-10100, 12 câu: 1 tiến trình 28,1s, 2 tiến trình 23,8s, 4 tiến trình 20,0s); mỗi tiến trình giữ ~1 GB RAM.
SO_TIEN_TRINH_MAC_DINH = 2
SO_TIEN_TRINH_TOI_DA = 4

_khoa_nhom = threading.Lock()           # bảo vệ việc dựng nhóm và luồng dọn
_nhom: list = []                        # các _TienTrinh (khởi động lười, tiến trình nào cần mới nạp mô hình)
_ranh: "queue.LifoQueue" = queue.LifoQueue()   # tiến trình đang rảnh; LIFO để dùng lại tiến trình vừa dùng, cái thứ hai chỉ chạy khi cái đầu bận
_ma_tiep_theo = itertools.count(1)
_thu_gom = None


def so_tien_trinh() -> int:
    """Số tiến trình VieNeu chạy song song (biến môi trường VIENEU_WORKERS, mặc định 2, tối đa 4)."""
    try:
        n = int((os.environ.get("VIENEU_WORKERS") or "").strip() or SO_TIEN_TRINH_MAC_DINH)
    except ValueError:
        n = SO_TIEN_TRINH_MAC_DINH
    return max(1, min(SO_TIEN_TRINH_TOI_DA, n))


def _doc_stdout(proc: subprocess.Popen, hang: "queue.Queue[str | None]") -> None:
    try:
        for dong in proc.stdout:
            hang.put(dong)
    except Exception:
        pass
    hang.put(None)                       # hết dòng: tiến trình đã thoát


class _TienTrinh:
    """Một tiến trình VieNeu giữ mô hình trong bộ nhớ. Mỗi lúc chỉ nhận một yêu cầu: người gọi phải lấy nó từ `_ranh`."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.hang: "queue.Queue[str | None]" = queue.Queue()
        self.lan_cuoi_dung = 0.0

    def tat(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None:
            try:
                proc.kill()
                proc.wait(timeout=5)
            except Exception:
                pass
            for ong in (proc.stdin, proc.stdout):    # đóng ống để không rò file và để luồng đọc kết thúc
                try:
                    ong.close()
                except Exception:
                    pass

    def nhan(self, thoi_gian_cho: float) -> dict:
        """Đọc một dòng JSON từ tiến trình con; quá hạn hoặc tiến trình đã chết thì ném KhongSanSang."""
        try:
            dong = self.hang.get(timeout=thoi_gian_cho)
        except queue.Empty:
            self.tat()
            raise KhongSanSang("Giọng VieNeu không phản hồi (quá thời gian chờ).")
        if dong is None:
            self.tat()
            raise KhongSanSang("Tiến trình giọng VieNeu đã dừng bất ngờ.")
        try:
            return json.loads(dong)
        except ValueError:
            return {}                    # dòng rác của thư viện: bỏ qua, vòng gọi đọc tiếp

    def khoi_dong(self) -> None:
        if not san_sang():
            raise KhongSanSang("Chưa cấu hình giọng VieNeu (VIENEU_PYTHON, VIENEU_MODEL_DIR) hoặc thiếu file mô hình.")
        co_hieu = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.Popen([str(_lay_python()), "-I", str(TEP_WORKER), str(_lay_thu_muc_mo_hinh())],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    text=True, encoding="utf-8", bufsize=1, creationflags=co_hieu)
        except OSError as loi:
            raise KhongSanSang(f"Không chạy được Python của VieNeu: {loi.strerror or loi}.")
        self.proc, self.hang = proc, queue.Queue()
        threading.Thread(target=_doc_stdout, args=(proc, self.hang), daemon=True, name="clipnest-vieneu-read").start()
        han_chot = time.time() + THOI_GIAN_CHO_KHOI_DONG
        while True:
            tin = self.nhan(max(han_chot - time.time(), 0.1))
            if "ready" in tin:
                break
        if not tin.get("ready"):
            self.tat()
            raise KhongSanSang(f"Không nạp được mô hình VieNeu: {tin.get('error', 'lỗi không rõ')}")

    def doc(self, ten: str, van_ban: str, dich: Path) -> bool:
        if self.proc is None or self.proc.poll() is not None:
            self.tat()
            self.khoi_dong()
        ma = next(_ma_tiep_theo)
        try:
            self.proc.stdin.write(json.dumps({"id": ma, "text": van_ban, "voice": ten, "out": str(dich)}, ensure_ascii=True) + "\n")
            self.proc.stdin.flush()
        except OSError:
            self.tat()
            raise KhongSanSang("Tiến trình giọng VieNeu đã dừng bất ngờ.")
        han_chot = time.time() + THOI_GIAN_CHO_DONG
        while True:
            tin = self.nhan(max(han_chot - time.time(), 0.1))
            if tin.get("id") == ma:
                break
        self.lan_cuoi_dung = time.time()
        return bool(tin.get("ok"))


def _lay_nhom() -> None:
    """Dựng nhóm tiến trình ở lần dùng đầu (chưa nạp mô hình; mỗi tiến trình nạp khi có yêu cầu đầu tiên) và bật luồng dọn."""
    global _thu_gom
    with _khoa_nhom:
        if not _nhom:
            _nhom.extend(_TienTrinh() for _ in range(so_tien_trinh()))
            for tt in reversed(_nhom):   # LIFO: đẩy cái cuối trước để cái đầu được lấy trước
                _ranh.put(tt)
        if _thu_gom is None:
            _thu_gom = threading.Thread(target=_don_nhan_ro, daemon=True, name="clipnest-vieneu-idle")
            _thu_gom.start()
            atexit.register(_tat_tien_trinh)


def _don_nhan_ro() -> None:
    while True:
        time.sleep(30)
        for tt in list(_nhom):
            if tt.proc is not None and time.time() - tt.lan_cuoi_dung > THOI_GIAN_NGHI:
                try:
                    chiem = _ranh.get_nowait()       # chỉ tắt tiến trình đang rảnh; lấy từ hàng rảnh để không ai dùng giữa chừng
                except queue.Empty:
                    break
                try:
                    if chiem.proc is not None and time.time() - chiem.lan_cuoi_dung > THOI_GIAN_NGHI:
                        chiem.tat()
                finally:
                    _ranh.put(chiem)


def _tat_tien_trinh() -> None:
    """Tắt mọi tiến trình VieNeu (lần dùng sau tự khởi động lại)."""
    for tt in list(_nhom):
        tt.tat()


def tong_hop_giong(van_ban: str, giong: str, dich: Path) -> bool:
    """Đọc `van_ban` bằng `giong` (đủ tiền tố) vào file wav `dich`. True khi có âm thanh.
    Gọi được từ nhiều luồng cùng lúc: mỗi lời gọi lấy một tiến trình rảnh trong nhóm (hết rảnh thì chờ).
    Lỗi riêng của dòng này trả False; không dùng được VieNeu (chưa cài, tiến trình chết) thì ném KhongSanSang."""
    ten = giong[len(TIEN_TO):] if giong.startswith(TIEN_TO) else ""
    if ten not in {n for n, _ in DANH_SACH_GIONG}:
        raise KhongSanSang("Giọng VieNeu không hợp lệ.")
    _lay_nhom()
    tt = _ranh.get()
    try:
        ok = tt.doc(ten, van_ban, dich)
    finally:
        _ranh.put(tt)
    return ok and dich.exists() and dich.stat().st_size > 0
