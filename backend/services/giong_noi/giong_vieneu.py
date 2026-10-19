"""Giọng đọc tiếng Việt VieNeu-TTS (mô hình AI chạy tại máy bằng CPU, miễn phí, giấy phép Apache 2.0).

`vieneu` cần Python 3.10 đến 3.13 (phụ thuộc `kaldi-native-fbank` chưa có bản dựng sẵn cho 3.14) nên KHÔNG cài vào
`.venv` của dự án mà chạy trong một Python riêng qua tiến trình con (`worker_vieneu.py`), nạp mô hình một lần rồi giữ
cho các dòng sau. Cấu hình bằng biến môi trường (`run-windows.bat` tự đặt nếu thấy `\\Tools\\vieneu-spike` cùng ổ):
  VIENEU_PYTHON     python.exe của môi trường đã `pip install vieneu`
  VIENEU_MODEL_DIR  thư mục có `main/` (VieNeu-TTS-v3-Turbo) và `codec/` (MOSS-Audio-Tokenizer-Nano-ONNX), file thường
  VIENEU=0          tắt hẳn (quay về giọng edge-tts)
Tên giọng trong dự án có tiền tố `vieneu:` (vd. `vieneu:Trúc Ly`) để không lẫn với tên giọng edge-tts.
"""

import atexit
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time

TIEN_TO = "vieneu:"

# Chỉ mở ba giọng người dùng đã chọn sau khi nghe thử (VieNeu có 25 giọng). Thứ tự = thứ tự hiện trong danh sách.
DANH_SACH_GIONG = [
    ("Trúc Ly", "Female"),
    ("Adam bựa", "Male"),
    ("Thiện Minh", "Male"),
]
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
    return [{"name": ma_giong(n), "label": f"{n} (VieNeu)", "locale": "vi-VN", "gender": g} for n, g in DANH_SACH_GIONG]


# ----- Tiến trình con -----
_khoa = threading.Lock()                # một yêu cầu tại một thời điểm (mô hình chạy tuần tự trên CPU)
_tien_trinh: subprocess.Popen | None = None
_hang_doi: "queue.Queue[str | None]" = queue.Queue()
_lan_cuoi_dung = 0.0
_ma_tiep_theo = 0
_thu_gom = None


def _doc_stdout(proc: subprocess.Popen, hang: "queue.Queue[str | None]") -> None:
    try:
        for dong in proc.stdout:
            hang.put(dong)
    except Exception:
        pass
    hang.put(None)                       # hết dòng: tiến trình đã thoát


def _tat_tien_trinh() -> None:
    global _tien_trinh
    proc, _tien_trinh = _tien_trinh, None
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


def _nhan(thoi_gian_cho: float) -> dict:
    """Đọc một dòng JSON từ tiến trình con; quá hạn hoặc tiến trình đã chết thì ném KhongSanSang."""
    try:
        dong = _hang_doi.get(timeout=thoi_gian_cho)
    except queue.Empty:
        _tat_tien_trinh()
        raise KhongSanSang("Giọng VieNeu không phản hồi (quá thời gian chờ).")
    if dong is None:
        _tat_tien_trinh()
        raise KhongSanSang("Tiến trình giọng VieNeu đã dừng bất ngờ.")
    try:
        return json.loads(dong)
    except ValueError:
        return {}                        # dòng rác của thư viện: bỏ qua, vòng gọi đọc tiếp


def _khoi_dong() -> None:
    global _tien_trinh, _hang_doi, _thu_gom
    if not san_sang():
        raise KhongSanSang("Chưa cấu hình giọng VieNeu (VIENEU_PYTHON, VIENEU_MODEL_DIR) hoặc thiếu file mô hình.")
    co_hieu = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen([str(_lay_python()), "-I", str(TEP_WORKER), str(_lay_thu_muc_mo_hinh())],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, encoding="utf-8", bufsize=1, creationflags=co_hieu)
    except OSError as loi:
        raise KhongSanSang(f"Không chạy được Python của VieNeu: {loi.strerror or loi}.")
    _tien_trinh, _hang_doi = proc, queue.Queue()
    threading.Thread(target=_doc_stdout, args=(proc, _hang_doi), daemon=True, name="clipnest-vieneu-read").start()
    han_chot = time.time() + THOI_GIAN_CHO_KHOI_DONG
    while True:
        tin = _nhan(max(han_chot - time.time(), 0.1))
        if "ready" in tin:
            break
    if not tin.get("ready"):
        _tat_tien_trinh()
        raise KhongSanSang(f"Không nạp được mô hình VieNeu: {tin.get('error', 'lỗi không rõ')}")
    if _thu_gom is None:
        _thu_gom = threading.Thread(target=_don_nhan_ro, daemon=True, name="clipnest-vieneu-idle")
        _thu_gom.start()
        atexit.register(_tat_tien_trinh)


def _don_nhan_ro() -> None:
    while True:
        time.sleep(30)
        if _tien_trinh is not None and time.time() - _lan_cuoi_dung > THOI_GIAN_NGHI and _khoa.acquire(blocking=False):
            try:
                if time.time() - _lan_cuoi_dung > THOI_GIAN_NGHI:
                    _tat_tien_trinh()
            finally:
                _khoa.release()


def tong_hop_giong(van_ban: str, giong: str, dich: Path) -> bool:
    """Đọc `van_ban` bằng `giong` (đủ tiền tố) vào file wav `dich`. True khi có âm thanh.
    Lỗi riêng của dòng này trả False; không dùng được VieNeu (chưa cài, tiến trình chết) thì ném KhongSanSang."""
    global _ma_tiep_theo, _lan_cuoi_dung
    ten = giong[len(TIEN_TO):] if giong.startswith(TIEN_TO) else ""
    if ten not in {n for n, _ in DANH_SACH_GIONG}:
        raise KhongSanSang("Giọng VieNeu không hợp lệ.")
    with _khoa:
        if _tien_trinh is None or _tien_trinh.poll() is not None:
            _tat_tien_trinh()
            _khoi_dong()
        _ma_tiep_theo += 1
        ma = _ma_tiep_theo
        try:
            _tien_trinh.stdin.write(json.dumps({"id": ma, "text": van_ban, "voice": ten, "out": str(dich)}, ensure_ascii=True) + "\n")
            _tien_trinh.stdin.flush()
        except OSError:
            _tat_tien_trinh()
            raise KhongSanSang("Tiến trình giọng VieNeu đã dừng bất ngờ.")
        han_chot = time.time() + THOI_GIAN_CHO_DONG
        while True:
            tin = _nhan(max(han_chot - time.time(), 0.1))
            if tin.get("id") == ma:
                break
        _lan_cuoi_dung = time.time()
    return bool(tin.get("ok")) and dich.exists() and dich.stat().st_size > 0


# Tên tương thích chuyển tiếp
PREFIX = TIEN_TO
VOICES = DANH_SACH_GIONG
DEFAULT_BY_GENDER = GIONG_MAC_DINH_THEO_GIOI_TINH
START_TIMEOUT = THOI_GIAN_CHO_KHOI_DONG
LINE_TIMEOUT = THOI_GIAN_CHO_DONG
IDLE_CLOSE = THOI_GIAN_NGHI
WORKER = TEP_WORKER
Unavailable = KhongSanSang
available = san_sang
voice_id = ma_giong
voice_ok = giong_hop_le
default_voice = giong_mac_dinh
label = nhan_giong
catalog = danh_sach_catalog
synthesize = tong_hop_giong
