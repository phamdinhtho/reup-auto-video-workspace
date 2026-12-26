"""Lớp ĐÁNH GIÁ độ phủ của lời gốc do AI nghe (Meta AI, Grok, Qwen) và bổ sung phần thiếu (14/11/2026).

Vì sao cần (người dùng): video dài 1 giờ mà AI chỉ trích xuất tới phút 20 (câu trả lời bị cụt, mô hình bỏ giữa chừng) thì phần sau không có lời, lồng tiếng im lặng suốt 40 phút. Trước đó
chỉ Grok kiểm "thiếu dòng DONE", không ai so kết quả với độ dài video.

Cách biết "sub cuối cùng ở giây thứ mấy" và thiếu bao nhiêu:
- Giây bắt đầu của dòng cuối trong kết quả AI (`cue_cuoi`).
- Giây tiếng nói còn kéo dài tới (`noi_cuoi`), đo từ SÓNG ÂM của chính video (`moc_giong_noi.doan_noi`, không mạng, không mô hình).
- `thieu_giay` = tổng thời lượng các đoạn CÓ TIẾNG NÓI mà không dòng nào phủ tới (gồm phần đuôi bị cụt và cả lỗ hổng ở giữa). Mỗi dòng phủ `CUA_CAU_TRUOC` giây trước và `CUA_CAU_SAU` giây sau mốc
  bắt đầu của nó (dòng "(âm nhạc)" phủ tới dòng kế tiếp). `du` khi `thieu_giay` không quá dung sai (`dung_sai`: mặc định 2% thời lượng, tối thiểu `DUNG_SAI_TOI_THIEU` giây).
- Âm thanh không có cấu trúc lặng/nói rõ (nhạc nền liên tục) thì không đo được tiếng nói, chỉ so đuôi: khoảng từ dòng cuối tới hết video.

Thiếu thì `bo_sung_den_du` gọi `lay_them(các khoảng thiếu, lần thứ mấy)` do bên dùng đưa vào (Meta AI: viết tiếp trong CHÍNH đoạn chat; Grok/Qwen: nghe lại đúng khoảng thiếu), gộp dòng mới
(bỏ dòng lặp), đánh giá lại, tối đa `LAN_TIEP_TOI_DA` lần; hai lần liền không thêm được dòng nào thì dừng (AI không có gì để thêm).

ĐẦU VIDEO (14/11/2026, người dùng: "có video sau 4 giây mới bắt đầu phụ đề"): dung sai tối thiểu 8 giây và `CUA_CAU_TRUOC` 2 giây khiến tiếng nói bị sót ở ĐẦU video (câu đầu AI trả ở giây 4 trong khi
người kể mở miệng ở giây 0,3: chỉ thiếu 1,7 giây sau khi trừ 2 giây phủ trước, lại dưới `DOAN_THIEU_TOI_THIEU`) không bao giờ bị hỏi lại, còn bước ghim sóng âm chỉ chỉnh các câu ĐÃ CÓ. Nay có luật riêng cho đầu
video (`khoang_thieu_dau`): câu đầu tiên chỉ phủ lùi `CUA_DAU_TRUOC` giây (mốc câu đầu đã bám vào chỗ tiếng bắt đầu) và tiếng nói chưa được phủ dài từ `DAU_THIEU_TOI_THIEU` giây thì phải hỏi lại. Đây là luật
MỀM: chỉ làm `bo_sung_den_du` hỏi thêm (`can_bo_sung`), KHÔNG đổi kết luận `du` (hỏi mà AI không thêm được gì thì nguồn vẫn được nhận, không bị vứt vì đầu video có nhạc hay tiếng động). Chỉ áp dụng khi đo
được sóng âm (`co_song_am`): không có sóng âm thì không biết đầu video có tiếng nói hay không."""

import os
import re

from backend.phu_de.services import moc_giong_noi


def _so_thuc_env(ten: str, mac_dinh: float, lo: float, hi: float) -> float:
    try:
        return max(lo, min(hi, float(os.environ.get(ten, "") or mac_dinh)))
    except ValueError:
        return mac_dinh


DUNG_SAI_TI_LE = _so_thuc_env("LOI_GOC_DUNG_SAI_PHAN_TRAM", 2.0, 0.0, 50.0) / 100.0   # được phép thiếu chừng này phần thời lượng (người dùng: "cho phép thiếu 2%")
# Mức GẦN ĐỦ (16/11/2026, người dùng: "đưa ra 1 giải pháp mới chứ đang chạy mà lỗi làm sao được?"): video 71 phút Meta AI chép đủ cả đoạn video lặp lại, chỉ "thiếu" 1:42 (2,4%,
# phần lớn là nhạc nền bị sóng âm tính là lời) mà cả bước lỗi, mất 7 phút nghe và không lưu gì. Thiếu quá `DUNG_SAI_TI_LE` nhưng không quá mức này thì vẫn thử nguồn nghe sau
# trước (giữ luật 2% của người dùng), KHÔNG nguồn nào ra lời thì dùng bản gần đủ thay vì báo lỗi (`quy_trinh.gather_cues`). Thiếu nhiều hơn (kiểu cụt ở phút 20) vẫn là lỗi.
DUNG_SAI_MEM_TI_LE = _so_thuc_env("LOI_GOC_DUNG_SAI_MEM_PHAN_TRAM", 5.0, 0.0, 50.0) / 100.0
DUNG_SAI_TOI_THIEU = 8.0          # video ngắn thì 2% chỉ còn vài giây, nhỏ hơn cả đoạn nhạc đầu/cuối: không để dung sai thấp hơn mức này (giây)
LAN_TIEP_TOI_DA = 3               # số lần gọi AI viết tiếp tối đa
KHONG_TIEN_TRIEN_TOI_DA = 2       # số lần liền không thêm được dòng nào thì dừng
GOP_KHE = 2.0                     # hai đoạn có tiếng nói cách nhau dưới chừng này giây coi là một đoạn
DOAN_THIEU_TOI_THIEU = 3.0        # đoạn có tiếng nói chưa được phủ phải dài hơn chừng này giây mới tính là thiếu (tiếng động, hơi thở)
CUA_CAU_TRUOC = 2.0               # mốc AI báo có thể sớm hơn lúc nói thật chừng này giây
CUA_DAU_TRUOC = 0.6               # câu ĐẦU TIÊN chỉ phủ lùi chừng này giây khi xét đầu video (mốc của nó đã bám vào chỗ tiếng bắt đầu; 2 giây phủ trước nuốt mất lời bị sót ở đầu)
DAU_THIEU_TOI_THIEU = 2.0         # tiếng nói ở đầu video chưa được phủ dài từ chừng này giây thì hỏi lại (chặt hơn đoạn giữa video vì mất lời ở đầu là lồng tiếng im ngay từ giây đầu)
CUA_CAU_SAU = 12.0               # một dòng phủ chừng này giây sau mốc bắt đầu: câu kể chậm có thể dài hơn 8 giây, phủ ngắn quá thì câu dài bị tính thiếu và cộng dồn vượt dung sai dù AI chép đủ
LE_NGOAI_VIDEO = 5.0              # dòng mới có mốc vượt thời lượng quá chừng này giây là nhầm đơn vị: bỏ
TRUNG_GIAY = 3.0                  # hai dòng cùng chữ cách nhau dưới chừng này giây là một (chỗ nối, hoặc AI chép lại câu đã có)
DB_PHU_TOI_THIEU = 0.9            # mức âm chỉ đáng tin khi phủ ít nhất chừng này thời lượng video
NHAC_RE = re.compile(r"^[\s(\[♪*]*(âm nhạc|nhạc|music|instrumental)[\s)\]♪*.]*$", re.IGNORECASE)


def dung_sai(tong: float) -> float:
    """Số giây tiếng nói được phép thiếu cho video dài `tong` giây."""
    return max(DUNG_SAI_TI_LE * float(tong or 0), DUNG_SAI_TOI_THIEU)


def dung_sai_mem(tong: float) -> float:
    """Số giây tiếng nói được phép thiếu mà vẫn là GẦN ĐỦ (dùng được khi không còn nguồn nào khác); không bao giờ nhỏ hơn `dung_sai`."""
    return max(DUNG_SAI_MEM_TI_LE * float(tong or 0), dung_sai(tong))


def dinh_dang_gio(giay: float) -> str:
    giay = max(0, int(round(giay or 0)))
    return f"{giay // 3600}:{giay % 3600 // 60:02d}:{giay % 60:02d}" if giay >= 3600 else f"{giay // 60}:{giay % 60:02d}"


def la_nhac(chu: str) -> bool:
    return bool(NHAC_RE.match(chu or ""))


def _hop(khoang: list, khe: float = 0.0) -> list:
    """Nối các khoảng (a, b) chồng nhau hoặc cách nhau không quá `khe` giây; trả danh sách đã sắp."""
    ra: list = []
    for a, b in sorted(khoang):
        if b <= a:
            continue
        if ra and a <= ra[-1][1] + khe:
            ra[-1] = (ra[-1][0], max(ra[-1][1], b))
        else:
            ra.append((a, b))
    return ra


def _tru(a: float, b: float, cua: list) -> list:
    """Phần của [a, b] KHÔNG nằm trong các khoảng `cua` (đã nối và sắp)."""
    ra, x = [], a
    for c, d in cua:
        if d <= x:
            continue
        if c >= b:
            break
        if c > x:
            ra.append((x, min(c, b)))
        x = max(x, d)
        if x >= b:
            break
    if x < b:
        ra.append((x, b))
    return ra


def _db_dung_duoc(db, tong: float):
    """`db` nếu là mức âm phủ gần hết video, không thì None (đọc âm thanh hỏng hoặc ngắn hơn video thì không dùng làm bằng chứng)."""
    if db is None:
        return None
    try:
        return db if len(db) * moc_giong_noi.BUOC >= DB_PHU_TOI_THIEU * tong else None
    except Exception:
        return None


def danh_gia(dong: list, tong: float, db=None) -> dict:
    """`dong` = [(giây bắt đầu, chữ)] của kết quả AI (chưa cần sắp), `tong` = thời lượng video (giây), `db` = mức âm của `moc_giong_noi.doc_muc_db` (không bắt buộc). Trả
    {du, gan_du, thieu_giay, khoang_thieu: [(a, b)], cue_dau, cue_cuoi, noi_cuoi, co_song_am, dung_sai, dung_sai_mem, tong, khoang_thieu_dau: [(a, b)], khoang_hoi: [(a, b)], can_bo_sung}.
    `gan_du`: thiếu không quá `dung_sai_mem` (luôn đúng khi `du`), dùng được khi không còn nguồn nào khác.
    `du` và `thieu_giay` chỉ tính phần thiếu (kể cả đuôi và lỗ hổng giữa chừng); đầu video bị sót là luật mềm (`khoang_thieu_dau`) chỉ làm `can_bo_sung` = True và vào `khoang_hoi`."""
    tong = float(tong or 0)
    moc = sorted((float(g), chu or "") for g, chu in dong)
    cua = []
    for i, (g, chu) in enumerate(moc):
        if la_nhac(chu):
            het = moc[i + 1][0] if i + 1 < len(moc) else tong      # dòng "(âm nhạc)": phủ tới dòng kế tiếp
        else:
            het = g + CUA_CAU_SAU
        cua.append((g - CUA_CAU_TRUOC, max(het, g + 1.0)))
    cua = _hop(cua)
    db = _db_dung_duoc(db, tong)
    doan = []
    if db is not None:
        try:
            doan = _hop(moc_giong_noi.doan_noi(db), GOP_KHE)
        except Exception:
            doan = []
    thieu: list = []
    if doan:
        for a, b in doan:
            thieu += [(x, y) for x, y in _tru(a, b, cua) if y - x >= DOAN_THIEU_TOI_THIEU]
    elif not moc:
        thieu = [(0.0, tong)] if tong > 0 else []
    else:
        cuoi = cua[-1][1]
        if tong - cuoi > 0:
            thieu = [(cuoi, tong)]            # không đo được tiếng nói: chỉ biết đuôi từ dòng cuối tới hết video
    thieu = [(round(max(0.0, a), 3), round(min(tong, b), 3)) for a, b in _hop(thieu, 1.0) if min(tong, b) > max(0.0, a)]
    thieu_giay = round(sum(b - a for a, b in thieu), 3)
    ds = dung_sai(tong)
    du = thieu_giay <= ds
    dau: list = []                                          # tiếng nói ở ĐẦU video mà câu đầu tiên không phủ tới (luật mềm, xem docstring đầu file)
    if doan and moc:
        het_dau = moc[0][0] - CUA_DAU_TRUOC
        for a, b in doan:
            if a >= het_dau:
                break
            if min(b, het_dau) - a >= DAU_THIEU_TOI_THIEU:
                dau.append((round(max(0.0, a), 3), round(min(b, het_dau), 3)))
    hoi = thieu if not dau else [(round(a, 3), round(b, 3)) for a, b in _hop(thieu + dau, 1.0)]     # các khoảng đem đi hỏi lại: khoảng thiếu cộng đầu video, đầu video đứng trước
    dsm = dung_sai_mem(tong)
    return {"du": du, "gan_du": thieu_giay <= dsm, "thieu_giay": thieu_giay, "khoang_thieu": thieu, "cue_cuoi": moc[-1][0] if moc else None, "cue_dau": moc[0][0] if moc else None,
            "noi_cuoi": doan[-1][1] if doan else None, "co_song_am": bool(doan), "dung_sai": round(ds, 3), "dung_sai_mem": round(dsm, 3), "tong": tong,
            "khoang_thieu_dau": dau, "khoang_hoi": hoi, "can_bo_sung": (not du) or bool(dau)}


def mo_ta(dg: dict) -> str:
    """Một câu cho người đọc: sub cuối ở giây nào, tiếng nói tới đâu, thiếu bao nhiêu."""
    tong = dg["tong"]
    cuoi = f"dòng cuối ở {dinh_dang_gio(dg['cue_cuoi'])}" if dg.get("cue_cuoi") is not None else "chưa có dòng nào"
    noi = f", tiếng nói còn tới {dinh_dang_gio(dg['noi_cuoi'])}" if dg.get("noi_cuoi") is not None else ""
    ti_le = 100.0 * dg["thieu_giay"] / tong if tong else 0.0
    return f"{cuoi}{noi} (video dài {dinh_dang_gio(tong)}), thiếu khoảng {dinh_dang_gio(dg['thieu_giay'])} ({ti_le:.0f}%)"


def mo_ta_dau(dg: dict) -> str:
    """Một câu cho người đọc khi chỉ đầu video bị sót (luật mềm): tiếng nói bắt đầu ở giây nào, dòng đầu tiên mới ở giây nào."""
    return f"tiếng nói bắt đầu ở {dinh_dang_gio(dg['khoang_thieu_dau'][0][0])} nhưng dòng đầu tiên mới ở {dinh_dang_gio(dg.get('cue_dau') or 0)}"


def mo_ta_khoang(khoang: list, toi_da: int = 4) -> str:
    """"12:03-12:20, 30:15-30:40 và 3 khoảng khác": các khoảng thiếu cho người đọc (rỗng nếu không có)."""
    phan = [f"{dinh_dang_gio(a)}-{dinh_dang_gio(b)}" for a, b in (khoang or [])[:toi_da]]
    con = len(khoang or []) - len(phan)
    return ", ".join(phan) + (f" và {con} khoảng khác" if con > 0 else "")


def mo_ta_gan_du(dg: dict) -> str:
    """Một câu cho bước lời gốc khi dùng bản GẦN ĐỦ: thiếu bao nhiêu, so với dung sai nào, thiếu ở đâu."""
    tong = dg["tong"] or 0
    ti_le = 100.0 * dg["thieu_giay"] / tong if tong else 0.0
    khoang = mo_ta_khoang(dg.get("khoang_thieu"))
    return (f"thiếu {dinh_dang_gio(dg['thieu_giay'])} ({ti_le:.1f}%), quá dung sai {dinh_dang_gio(dg['dung_sai'])} nhưng trong mức gần đủ "
            f"{dinh_dang_gio(dg.get('dung_sai_mem') or dung_sai_mem(tong))}" + (f"; chỗ thiếu: {khoang}" if khoang else ""))


def thong_bao_thieu(ten: str, dg: dict) -> str:
    return (f"{ten} chép lời chưa đủ: {mo_ta(dg)}, quá dung sai {dinh_dang_gio(dg['dung_sai'])}"
            f"{' sau ' + str(dg['so_lan_tiep']) + ' lần nhờ viết tiếp' if dg.get('so_lan_tiep') else ''}. Phần lời thiếu sẽ khiến lồng tiếng bị im.")


def _gop_moi(dong: list, moi: list, vi_tri_chu: int, tong: float) -> tuple:
    """(dòng đã gộp và sắp theo giờ, số dòng THỰC SỰ mới). Bỏ dòng ngoài video, và dòng lặp (cùng chữ, cách dưới `TRUNG_GIAY` giây một dòng đã có)."""
    ra = list(dong)
    them = 0
    for d in moi:
        g = float(d[0])
        if g < 0 or (tong and g > tong + LE_NGOAI_VIDEO):
            continue
        chu = d[vi_tri_chu]
        if any(e[vi_tri_chu] == chu and abs(float(e[0]) - g) < TRUNG_GIAY for e in ra):
            continue
        ra.append(tuple(d))
        them += 1
    return sorted(ra, key=lambda x: float(x[0])), them


def bo_sung_den_du(dong: list, tong: float, db, lay_them, vi_tri_chu: int = 1, lan_toi_da: int | None = None, theo_doi=None, kiem_tra_huy=None) -> tuple:
    """Đánh giá `dong` (các tuple có giây ở [0], chữ ở [vi_tri_chu]) rồi gọi `lay_them(khoang_thieu, lan)` để bổ sung tới khi đủ hoặc hết lượt. `lay_them` trả các dòng MỚI (cùng dạng
    tuple), có thể kèm dòng đã có (được lọc trùng); lỗi của nó cứ ném lên (nguồn hỏng thì nguồn đó bị bỏ). Trả (dòng đã bổ sung, kết quả `danh_gia` cuối kèm `so_lan_tiep`)."""
    lan_toi_da = LAN_TIEP_TOI_DA if lan_toi_da is None else lan_toi_da

    def cham(d):
        return danh_gia([(x[0], x[vi_tri_chu]) for x in d], tong, db)
    dong = sorted((tuple(d) for d in dong), key=lambda x: float(x[0]))
    dg = cham(dong)
    so_lan = khong_tien_trien = 0
    while dg["can_bo_sung"] and so_lan < lan_toi_da and khong_tien_trien < KHONG_TIEN_TRIEN_TOI_DA:
        if kiem_tra_huy:
            kiem_tra_huy()
        so_lan += 1
        if theo_doi:
            if dg["du"]:                                         # chỉ đầu video bị sót: luật mềm, hỏi thêm nhưng không đổi kết luận "đủ"
                theo_doi(f"Đầu video chưa có lời ({mo_ta_dau(dg)}), đang nhờ viết tiếp (lần {so_lan}/{lan_toi_da})...")
            else:
                theo_doi(f"Lời gốc chưa đủ ({mo_ta(dg)}), đang nhờ viết tiếp (lần {so_lan}/{lan_toi_da})...")
        moi = lay_them(dg["khoang_hoi"], so_lan)
        dong, them = _gop_moi(dong, moi or [], vi_tri_chu, tong)
        khong_tien_trien = 0 if them else khong_tien_trien + 1
        dg = cham(dong)
    dg["so_lan_tiep"] = so_lan
    return dong, dg
