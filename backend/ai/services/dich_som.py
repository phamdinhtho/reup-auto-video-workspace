"""Dịch nháp SỚM (N1 của docs/memory/toi-uu-quy-trinh.md): bắt đầu dịch nháp trong lúc chữ OCR còn đang hiệu đính.

Lời gốc từ chữ trên hình đi qua BỐN khúc tuần tự, mỗi khúc chờ một trang chat KHÁC nhau (dò vị trí, Grok đọc chữ, DeepSeek hiệu đính, ChatGPT dịch), nên chúng không tranh nhau và
chỉ nối đuôi vì dữ liệu phải đi theo thứ tự. Hiệu đính xong từng đoạn thì các dòng của đoạn đó đã CHỐT (đoạn sau không bao giờ đổi chữ của đoạn trước), nên dịch nháp được phép bắt
đầu ngay thay vì đợi hết hiệu đính. `DichSom` là luồng nền nhận các dòng đã chốt, cứ đủ một lô (`dich_dai.BATCH` dòng) là dịch bằng ChatGPT và lưu ngay theo CHUỖI khoá nội dung
(`dich_dai.khoa_lo`). Khi tác vụ lồng tiếng chạy, bước dịch chính (`translate_series`) đọc phần đã có qua `dich_dai.doc_ban_nhap_som` và chỉ dịch tiếp phần thiếu, rồi rà lại như thường.

An toàn theo thiết kế: khoá theo NỘI DUNG nên chỉ khi lô khớp từng chữ (kể cả mọi lô đứng trước và các tham số dịch) mới được dùng lại, còn lại bị bỏ qua chứ không dùng nhầm; mọi
lỗi (trang chat lỗi, huỷ, lời đổi) chỉ làm bộ dịch dừng, phần còn lại do bước dịch chính lo như trước. TẮT mặc định: bật bằng `DUB_DICH_SOM=1` sau khi đã chạy thử với ChatGPT thật
(đến nay chỉ kiểm bằng hàm giả: không chạy được trang chat thật trong lúc phát triển).
"""

import os
import threading

from backend.ai.services import chat_web, chatgpt_web, claude_code, dich_dai
from backend.ai.services.dich import TRANSLATE_MAX_ITEMS, current_engine

DICH_SOM = os.environ.get("DUB_DICH_SOM", "0") == "1"                    # tắt mặc định (xem đầu file)
CHU_TOI_DA = 300                      # lời thoại cắt ở 300 ký tự trước khi dịch (như `long_tieng._run_dub_job`): khoá phải tính trên đúng chữ đó
CHO_TOI_DA = 1200.0                   # giây chờ bộ dịch xong phần còn lại trước khi bỏ (quá lâu thì để bước dịch chính tự dịch)


def _chuan(dong) -> list:
    return [str(t)[:CHU_TOI_DA] for t in dong]


def ten_diem_dung(target: str) -> str:
    """Tên điểm dừng của Kho (`kho.get/save_checkpoint`) cho ngôn ngữ đích `target`. Kho chỉ nhận chữ thường, số và gạch dưới (`CK_TEN_RE`), mà mã như `zh-CN` có dấu gạch ngang và
    chữ hoa: bỏ ký tự lạ thay vì để việc lưu lặng lẽ thất bại. Cả quy trình (bên lưu) và tác vụ lồng tiếng (bên đọc) PHẢI gọi hàm này để ra cùng một tên."""
    return "dich_som_" + "".join(c for c in (target or "").lower() if c.isalnum())[:20]


class DichSom:
    """Luồng nền dịch nháp các dòng đã chốt. `nho` = {"doc": (khoá tham số) -> {khoá lô: các dòng dịch}, "ghi": (khoá tham số, dict) -> None}: chỗ lưu từng lô (thường là
    điểm dừng của Kho), để chạy lại hay server khởi động lại giữa chừng thì lô đã dịch được dùng lại. `check()` ném lỗi khi người dùng huỷ."""

    def __init__(self, target: str, genre, note, video: str | None, nho: dict, check=lambda: None):
        self.target, self.genre, self.note, self.video, self.nho, self.check = target, genre, note, video, nho, check
        self.khoa_goc = dich_dai.khoa_tham_so(target, genre, note, video)
        try:
            self.da_luu = dict(nho["doc"](self.khoa_goc) or {})
        except Exception:
            self.da_luu = {}
        self._dong: list = []                  # các dòng đã chốt nhận được, theo thứ tự (chỉ được nối thêm vào cuối)
        self.out: list = []                    # bản dịch của `_dong[:len(out)]`
        self._truoc = self.khoa_goc            # khoá của lô vừa xong (đầu chuỗi: khoá tham số)
        self._xong = False
        self._dung = False
        self.so_lo_moi = 0                     # số lô thật sự dịch (không tính lô lấy lại từ bản đã lưu)
        self.so_lo_dung_lai = 0
        self.ly_do_dung: str | None = None
        self._cho = threading.Condition()
        self._luong = threading.Thread(target=self._chay, name="clipnest-dich-som", daemon=True)
        self._luong.start()

    # ---- phía người gọi
    def them(self, dong: list) -> None:
        """Nhận các dòng đã chốt tiếp theo (gọi từ luồng hiệu đính)."""
        with self._cho:
            if self._xong or self._dung:
                return
            self._dong.extend(_chuan(dong))
            self._cho.notify_all()

    def xong(self, tat_ca: list) -> None:
        """Báo đã đủ lời: `tat_ca` là các dòng CUỐI CÙNG (kết quả hiệu đính). Phần chưa nhận qua `them` được thêm vào; nếu phần đã nhận lệch với kết quả cuối thì dừng (bản dịch
        đã làm vẫn nằm trong bộ nhớ theo khoá nội dung nên không gây hại, chỉ là không dùng được)."""
        cuoi = _chuan(tat_ca)
        with self._cho:
            if self._dung:
                return
            if cuoi[:len(self._dong)] != self._dong:
                self.ly_do_dung = "lời cuối khác phần đã nhận"
                self._dung = True
            else:
                self._dong = cuoi
                self._xong = True
            self._cho.notify_all()

    def dung(self) -> None:
        with self._cho:
            self._dung = True
            self._cho.notify_all()

    def cho(self, giay: float = CHO_TOI_DA) -> bool:
        """Chờ bộ dịch xử lý hết các dòng đã báo; hết `giay` mà chưa xong thì dừng nó (bước dịch chính dịch nốt). True nếu xong trước hạn."""
        self._luong.join(timeout=giay)
        if self._luong.is_alive():
            self.ly_do_dung = self.ly_do_dung or "quá hạn chờ"
            self.dung()
            self._luong.join(timeout=5)
            return False
        return True

    # ---- luồng nền
    def _chay(self) -> None:
        while True:
            with self._cho:
                while not self._dung:
                    con = len(self._dong) - len(self.out)
                    if con >= dich_dai.BATCH or (self._xong and con > 0):
                        break
                    if self._xong:
                        return                                       # đã dịch hết
                    self._cho.wait(0.5)
                if self._dung:
                    return
                lo = len(self.out)
                dong = list(self._dong)                              # ảnh chụp: phần đầu không bao giờ đổi, chỉ có thêm ở cuối
            lo_chu = dong[lo:lo + dich_dai.BATCH]
            khoa = dich_dai.khoa_lo(self._truoc, lo_chu)
            cu = self.da_luu.get(khoa)
            if isinstance(cu, list) and len(cu) == len(lo_chu) and all(isinstance(x, str) for x in cu):
                kq = cu                                             # lô này đã dịch ở lần chạy trước
                self.so_lo_dung_lai += 1
            else:
                try:
                    kq = dich_dai.dich_nhap_mot_lo(dong, self.out, lo, self.target, self.genre, self.note, self.check, self.video)
                except BaseException as e:                          # huỷ hay lỗi lạ: dừng, KHÔNG làm hỏng việc hiệu đính đang chạy cạnh nó
                    self.ly_do_dung = f"{type(e).__name__}"
                    return
                if kq is None or len(kq) != len(lo_chu):
                    self.ly_do_dung = "trang chat lỗi"
                    return
                self.so_lo_moi += 1
                self.da_luu[khoa] = kq
                try:
                    self.nho["ghi"](self.khoa_goc, dict(self.da_luu))   # xong một lô là lưu ngay (làm đến đâu lưu đến đó)
                except Exception:
                    pass
            self.out.extend(kq)
            self._truoc = khoa


def bat_dau(cfg: dict | None, so_dong: int, nho: dict | None, check=lambda: None) -> "DichSom | None":
    """Tạo bộ dịch sớm khi ĐỦ điều kiện, không thì None (việc dịch chạy y như trước). Điều kiện: bật `DUB_DICH_SOM`, có chỗ lưu, lời đủ dài để đi đường dịch dài (`translate_series`)
    và Claude / ChatGPT / DeepSeek là trình dịch đang dùng và sẵn sàng. `cfg` = {"target", "genre", "note", "video"}: PHẢI giống tham số mà bước dịch chính dùng, nếu không khoá không khớp."""
    if not (DICH_SOM and cfg and cfg.get("target") and nho):
        return None
    if so_dong <= TRANSLATE_MAX_ITEMS:
        return None
    try:
        eng = current_engine()
        if eng == "claude" and claude_code.san_sang():          # Claude (Claude Code) đứng đầu chuỗi dịch từ 26/11/2026
            pass
        elif eng == "chatgpt" and chatgpt_web.van_ban_san_sang():
            pass
        elif eng == "webchat" and chat_web.enabled():
            pass
        else:
            return None
    except Exception:
        return None
    return DichSom(cfg["target"], cfg.get("genre"), cfg.get("note"), cfg.get("video"), nho, check)
