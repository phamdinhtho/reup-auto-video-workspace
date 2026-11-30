"""Màu CHỮ và màu VIỀN của phụ đề in trên hình, HỌC theo từng video (30/11/2026).

Người dùng: "nếu phụ đề khác dạng, ví dụ màu khác hoặc font chữ khác thì máy không cut được dẫn đến thiếu phụ đề". Bộ dò cũ chỉ nhận chữ TRẮNG sát viền gần ĐEN
(`mat_na_mac_dinh`). Video thật (kênh 超能少年max, 7 phút, dọc 1080x1920): lời chàng trai chữ trắng viền đen, lời cô gái chữ trắng viền HỒNG; cắt mốc cũ bỏ sót 69
câu, 68 câu trong số đó là chữ thật (gần 1/3 lời thoại), bước che phụ đề gốc cũng không thấy các câu đó. Font không phải nguyên nhân: chữ mảnh, chữ nhỏ, đổ bóng
vẫn nhận được, miễn là chữ sáng sát viền tối.

Cách học: điểm MÉP CHỮ = điểm sáng (một kênh màu >= 192) có điểm tối hơn hẳn (độ sáng thấp hơn >= `CHENH`) trong vòng `VIEN` điểm ảnh; CẶP MÀU của nó = (ô màu
điểm sáng, ô màu điểm tối nhất sát bên), 4 mức mỗi kênh (64 ô, 4096 cặp). Trên các khung then chốt, đếm mỗi cặp có mặt ở bao nhiêu (khung, hàng) "dày" (>= 1% bề
rộng). Phụ đề là một cặp màu lặp lại ở CÙNG một dải hàng: tập trung >= `TAP_TRUNG` trong cửa sổ cao `CAO_CUA_SO`. Mép mảng da cạnh tóc, chữ biển hiệu, cảnh nền
rải ra nhiều hàng (đo trên video thật: cặp da/tối 59%, cặp trắng/hồng của phụ đề 97%). Và MẢNH (`HocCap.do_manh` >= `MANH_TOI_THIEU`): nét chữ hoặc viền chữ là
dải hẹp nên phần lớn điểm của màu đó nằm sát màu kia; tường ca-rô xanh/trắng ở đáy một video trẻ em KHÔNG có phụ đề cũng tập trung một dải nhưng là ô lớn (đo:
<= 5%, phụ đề thật 10-75%). Cặp tập trung ở chỗ KHÁC dải phụ đề (chú thích vàng "*主动" ở giữa khung, bàn phím phát sáng) bị bỏ khi lọc theo dải (`HocCap.loc`).

Quy tắc cũ (trắng viền tối) LUÔN được giữ, cặp học được chỉ THÊM điểm chữ (`mat_na`), nên video bộ dò cũ đã nhận đủ không mất câu nào.
Tính độ sáng bằng int32: int16 tràn số với điểm trắng (255 x 150 > 32767), điểm trắng thành "tối" (đã dính khi đo thử)."""

import subprocess

import numpy as np

from backend.shared.constants.cau_hinh import FFMPEG, FFPROBE

SANG = 200                    # quy tắc mặc định: điểm chữ trắng (cả ba kênh màu từ mức này)...
TOI = 60                      # ...có điểm tối (cả ba kênh tới mức này: viền chữ)...
VIEN = 2                      # ...trong vòng chừng này điểm ảnh
CHENH = 60                    # học cặp: điểm viền tối hơn điểm chữ ít nhất chừng này độ sáng (0..255)
SO_O = 64                     # số ô màu: 4 mức mỗi kênh
TAP_TRUNG = 0.75              # cặp phụ đề: tỉ lệ (khung, hàng) dày nằm trong cửa sổ cao `CAO_CUA_SO` tốt nhất
CAO_CUA_SO = 0.16             # cửa sổ dải phụ đề (tỉ lệ chiều cao khung), như `moc_phu_de.CAO_DAI_TOI_DA`
HANG_DAY = 0.01               # một hàng có cặp màu khi số điểm mép của cặp >= tỉ lệ này bề rộng khung
KHUNG_TOI_THIEU = 0.02        # cặp phải có mặt ở ít nhất tỉ lệ này số khung then chốt (và ít nhất 2 khung)
TRONG_DAI = 0.4               # lọc theo dải: ít nhất tỉ lệ này số (khung, hàng) dày của cặp nằm trong dải phụ đề
MANH_TOI_THIEU = 0.10         # cặp phụ đề: độ mảnh (`HocCap.do_manh`) từ mức này (đo: phụ đề 10-75%, ô ca-rô / mảng da / nền <= 5%)
CAP_TOI_DA = 8                # giữ tối đa chừng này cặp học được (mạnh trước)
CO_DINH_TI_LE = 0.5           # điểm chữ có mặt ở hơn tỉ lệ này số khung then chốt là chữ CỐ ĐỊNH (logo)
CO_CHU_TI_LE = 0.004          # một khung có chữ trong dải khi điểm chữ >= tỉ lệ này diện tích dải (như `moc_phu_de`)
CO_PHU_DE_TI_LE = 0.15        # dải có chữ ở ít hơn tỉ lệ này số khung thì không phải dải phụ đề (như `moc_phu_de`)
KHUNG_TOI_DA = 300            # số khung then chốt tối đa khi học
_MAC_DINH = (SO_O - 1) * SO_O  # cặp (trắng, đen) mà quy tắc mặc định đã nhận: không học lại

# ô màu có ít nhất một kênh ở mức cao nhất (>= 192): điểm "sáng" được làm màu chữ
O_SANG = np.array([((o >> 4) == 3) or (((o >> 2) & 3) == 3) or ((o & 3) == 3) for o in range(SO_O)], bool)


def _gan(m: np.ndarray, r: int) -> np.ndarray:
    """Các điểm cách điểm của `m` không quá `r` điểm ảnh theo hàng ngang hoặc dọc (hình chữ thập), cùng cách với bộ dò cũ."""
    out = m.copy()
    for d in range(1, r + 1):
        for truc in (0, 1):
            out |= np.roll(m, d, axis=truc)
            out |= np.roll(m, -d, axis=truc)
    return out


def o_mau(anh: np.ndarray) -> np.ndarray:
    """Ô màu (0..63, uint8) của từng điểm một khung RGB: 4 mức mỗi kênh."""
    return ((anh[..., 0] >> 6) << 4) | ((anh[..., 1] >> 6) << 2) | (anh[..., 2] >> 6)


def do_sang(anh: np.ndarray) -> np.ndarray:
    """Độ sáng 0..255 (int32) của từng điểm."""
    a = anh.astype(np.int32)
    return (a[..., 0] * 77 + a[..., 1] * 150 + a[..., 2] * 29) >> 8


def mat_na_mac_dinh(anh: np.ndarray, vien: int = VIEN) -> np.ndarray:
    """Điểm chữ theo quy tắc cũ: TRẮNG (cả ba kênh >= `SANG`) và có điểm TỐI (cả ba kênh <= `TOI`) trong vòng `vien` điểm ảnh."""
    return (anh >= SANG).all(axis=2) & _gan((anh <= TOI).all(axis=2), vien)


def _nhom(cap) -> dict:
    nhom: dict = {}
    for chu, vien in cap or ():
        nhom.setdefault(int(chu), []).append(int(vien))
    return nhom


def mat_na_cap(o: np.ndarray, cap, vien: int = VIEN) -> np.ndarray:
    """Điểm chữ theo các cặp đã học (`o` = `o_mau` của khung): điểm có ô màu chữ mà trong vòng `vien` điểm ảnh có điểm thuộc ô màu viền của cặp đó."""
    m = np.zeros(o.shape, bool)
    for chu, cac_vien in _nhom(cap).items():
        la_chu = o == chu
        if la_chu.any():
            m |= la_chu & _gan(np.isin(o, cac_vien), vien)
    return m


def mat_na(anh: np.ndarray, cap=(), vien: int = VIEN) -> np.ndarray:
    """Điểm chữ của một khung RGB: quy tắc cũ (trắng viền tối) CỘNG các cặp màu đã học của video (`cap`, rỗng = chỉ quy tắc cũ)."""
    m = mat_na_mac_dinh(anh, vien)
    if cap:
        m |= mat_na_cap(o_mau(anh), cap, vien)
    return m


def chan(x: float) -> int:
    return max(2, int(round(x / 2.0)) * 2)


def khung_then_chot(video: str, rong: int, cao: int, tong: float | None = None, dung=None):
    """Sinh các khung then chốt (RGB, `cao` x `rong`) cách nhau ít nhất tong/`KHUNG_TOI_DA` giây (chỉ giải mã khung khoá nên nhanh). `dung()` True thì thôi."""
    khoang = max(1.0, float(tong or 0) / KHUNG_TOI_DA)
    loc = f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{khoang:g})',scale={rong}:{cao},format=rgb24"
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-skip_frame", "nokey", "-i", str(video), "-vf", loc, "-fps_mode", "vfr", "-f", "rawvideo", "-"]
    p = subprocess.Popen(lenh, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    co = rong * cao * 3
    try:
        while True:
            if dung is not None and dung():
                break
            buf = bytearray()
            while len(buf) < co:
                phan = p.stdout.read(co - len(buf))
                if not phan:
                    break
                buf += phan
            if len(buf) < co:
                break
            yield np.frombuffer(bytes(buf), np.uint8).reshape(cao, rong, 3)
    finally:
        if p.poll() is None:
            p.kill()
        p.stdout.close()
        p.wait()


class HocCap:
    """Học cặp (màu chữ, màu viền) trên các khung then chốt của một video: `them` từng khung, rồi `ung_vien` (cặp có dáng phụ đề) và `loc` (chỉ giữ cặp của dải
    phụ đề). Giữ gọn mỗi khung (mặt nạ quy tắc cũ nén bit + ô màu) để dựng lại mặt nạ chữ với bất kỳ bộ cặp nào (`mat_na`) mà không giải mã lại video."""

    def __init__(self, cao: int, rong: int):
        self.cao, self.rong = cao, rong
        self.dem = np.zeros((SO_O * SO_O, cao), np.int32)    # (cặp, hàng): số khung có hàng đó dày điểm mép của cặp
        self.mep_chu = np.zeros((SO_O * SO_O, cao), np.int32)   # (cặp, hàng): số điểm màu chữ sát màu viền (điểm mép phía chữ)
        self.mep_vien = np.zeros((SO_O * SO_O, cao), np.int32)  # (cặp, hàng): số điểm màu viền sát màu chữ (điểm mép phía viền)
        self.diem = np.zeros((SO_O, cao), np.int64)              # (ô màu, hàng): tổng số điểm của ô màu đó
        self.khung: list = []

    def __len__(self) -> int:
        return len(self.khung)

    def them(self, anh: np.ndarray) -> None:
        L = do_sang(anh)
        o = o_mau(anh)
        L_min, o_min, L_max, o_max = L.copy(), o.copy(), L.copy(), o.copy()   # điểm tối nhất / sáng nhất trong vòng `VIEN` (ngang, dọc) và ô màu của nó
        for d in range(1, VIEN + 1):
            for truc in (0, 1):
                for huong in (d, -d):
                    Ld, od = np.roll(L, huong, axis=truc), np.roll(o, huong, axis=truc)
                    toi_hon, sang_hon = Ld < L_min, Ld > L_max
                    L_min, o_min = np.where(toi_hon, Ld, L_min), np.where(toi_hon, od, o_min)
                    L_max, o_max = np.where(sang_hon, Ld, L_max), np.where(sang_hon, od, o_max)
        n = SO_O * SO_O * self.cao
        ys, xs = np.nonzero(O_SANG[o] & (L - L_min >= CHENH))                    # mép phía chữ: điểm sáng, viền tối hơn hẳn sát bên
        dem = np.bincount((o[ys, xs].astype(np.int64) * SO_O + o_min[ys, xs]) * self.cao + ys, minlength=n).reshape(SO_O * SO_O, self.cao)
        self.dem += dem >= HANG_DAY * self.rong
        self.mep_chu += dem.astype(np.int32)
        ys, xs = np.nonzero(O_SANG[o_max] & (L_max - L >= CHENH))                # mép phía viền: điểm có chữ sáng hơn hẳn sát bên
        self.mep_vien += np.bincount((o_max[ys, xs].astype(np.int64) * SO_O + o[ys, xs]) * self.cao + ys, minlength=n).reshape(SO_O * SO_O, self.cao).astype(np.int32)
        self.diem += np.bincount(o.astype(np.int64).ravel() * self.cao + np.repeat(np.arange(self.cao), self.rong), minlength=SO_O * self.cao).reshape(SO_O, self.cao)
        self.khung.append((np.packbits(mat_na_mac_dinh(anh)), o))

    def do_manh(self, chu: int, vien: int, r0: int, r1: int) -> float:
        """Độ MẢNH của cặp trong các hàng [r0, r1): lớn hơn trong hai tỉ lệ (điểm màu chữ sát màu viền / mọi điểm màu chữ) và (điểm màu viền sát màu chữ / mọi
        điểm màu viền). Nét chữ và viền chữ đều mảnh nên ít nhất một tỉ lệ cao (đo trên video thật: viền hồng 75%, chữ vàng 64%); ô ca-rô, mảng da, mảng nền là
        mảng lớn, chỉ có mép sát nhau (đo: <= 5%)."""
        i = chu * SO_O + vien
        tu_chu = self.mep_chu[i, r0:r1].sum() / max(1, int(self.diem[chu, r0:r1].sum()))
        tu_vien = self.mep_vien[i, r0:r1].sum() / max(1, int(self.diem[vien, r0:r1].sum()))
        return float(max(tu_chu, tu_vien))

    def mat_na(self, i: int, cap=()) -> np.ndarray:
        """Mặt nạ chữ của khung thứ `i`: quy tắc cũ cộng các cặp `cap`."""
        goi, o = self.khung[i]
        m = np.unpackbits(goi, count=self.cao * self.rong).reshape(self.cao, self.rong).astype(bool)
        if cap:
            m |= mat_na_cap(o, cap)
        return m

    def ung_vien(self) -> list:
        """Các cặp có dáng phụ đề, mạnh trước: [(ô chữ, ô viền)]. Dáng phụ đề = có mặt ở đủ khung và tập trung trong một dải hàng (xem đầu module)."""
        n = len(self.khung)
        cua = max(4, int(CAO_CUA_SO * self.cao))
        if not n or self.cao <= cua:
            return []
        tich = np.concatenate([np.zeros((SO_O * SO_O, 1), np.int64), np.cumsum(self.dem, axis=1, dtype=np.int64)], axis=1)
        cua_so = tich[:, cua:] - tich[:, :-cua]
        diem, vi_tri = cua_so.max(axis=1), cua_so.argmax(axis=1)
        tong = tich[:, -1]
        toi_thieu = max(2.0, KHUNG_TOI_THIEU * n) * max(2.0, HANG_DAY * self.cao)
        chon = (diem >= toi_thieu) & (diem >= TAP_TRUNG * np.maximum(tong, 1))
        chon[_MAC_DINH] = False
        chon[np.arange(SO_O) * (SO_O + 1)] = False                # chữ và viền cùng một ô màu: không phải chữ có viền
        cac = [int(c) for c in np.nonzero(chon)[0] if self.do_manh(int(c) // SO_O, int(c) % SO_O, int(vi_tri[c]), int(vi_tri[c]) + cua) >= MANH_TOI_THIEU]
        cac.sort(key=lambda c: -int(diem[c]))
        return [(c // SO_O, c % SO_O) for c in cac]

    def loc(self, cap: list, r0: int, r1: int) -> list:
        """Trong `cap`, giữ cặp mà ít nhất `TRONG_DAI` số (khung, hàng) dày của nó nằm trong dải hàng [r0, r1) (dải phụ đề), tối đa `CAP_TOI_DA` cặp."""
        giu = []
        for chu, vien in cap:
            hang = self.dem[chu * SO_O + vien]
            tong = int(hang.sum())
            if tong and int(hang[max(0, r0):max(0, r1)].sum()) >= TRONG_DAI * tong:
                giu.append((chu, vien))
        return giu[:CAP_TOI_DA]

    def dai_chinh(self, cap=()) -> tuple | None:
        """(r0, r1) dải hàng có chữ thường xuyên nhất (quy tắc cũ cộng `cap`, đã bỏ chữ cố định); None nếu dải đó có chữ ở dưới `CO_PHU_DE_TI_LE` số khung
        (không phải phụ đề, như `moc_phu_de.tim_dai`)."""
        if len(self.khung) < 2:
            return None
        m = np.stack([self.mat_na(i, cap) for i in range(len(self.khung))])
        m &= ~(m.mean(axis=0) > CO_DINH_TI_LE)
        dem_hang = (m.sum(axis=2) >= HANG_DAY * self.rong).sum(axis=0).astype(np.float64)
        cua = max(4, int(CAO_CUA_SO * self.cao))
        if dem_hang.max() <= 0 or len(dem_hang) < cua:
            return None
        a = int(np.convolve(dem_hang, np.ones(cua), "valid").argmax())
        trong = dem_hang[a:a + cua]
        giu = np.nonzero(trong >= 0.25 * trong.max())[0]
        r0, r1 = a + int(giu[0]), a + int(giu[-1]) + 1
        dai = m[:, r0:r1, :]
        if (dai.sum(axis=(1, 2)) >= CO_CHU_TI_LE * dai.shape[1] * dai.shape[2]).mean() < CO_PHU_DE_TI_LE:
            return None
        return r0, r1


def hoc_video(video: str, rong: int, cao: int, tong: float | None = None, dung=None, rong_hoc: int = 480) -> list:
    """Các cặp (màu chữ, màu viền) của phụ đề in trên hình của một video, ngoài cặp trắng/đen của quy tắc cũ: [(ô chữ, ô viền)]. Rỗng khi không học được gì."""
    h = chan(cao * rong_hoc / rong) if rong and cao else 0
    if not h:
        return []
    if not tong:                                              # không biết thời lượng thì mọi khung khoá đều được lấy (video dài: hàng nghìn khung, tốn RAM)
        try:
            r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], capture_output=True, text=True, timeout=60)
            tong = float((r.stdout or "0").strip() or 0)
        except (OSError, ValueError, subprocess.SubprocessError):
            tong = 0
    hoc = HocCap(h, rong_hoc)
    for k in khung_then_chot(video, rong_hoc, h, tong, dung):
        hoc.them(k)
    if len(hoc) < 5:
        return []
    uv = hoc.ung_vien()
    if not uv:
        return []
    dai = hoc.dai_chinh(()) or hoc.dai_chinh(uv)                # dải theo quy tắc cũ trước (video nào bộ dò cũ đã nhận thì giữ đúng dải đó)
    return hoc.loc(uv, *dai) if dai else []
