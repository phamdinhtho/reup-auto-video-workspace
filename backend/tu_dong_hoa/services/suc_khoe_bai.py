"""Hạn chế và chế độ hiển thị của bài YouTube đã đăng (28/11/2026, người dùng đồng ý mục 2 của kế hoạch nâng cấp: Facebook có hàng nghìn lượt xem trong
khi YouTube và TikTok đều 0, cần biết có bị chặn không). CHỈ ĐỌC, không bấm hay gõ gì trên nền tảng.

Đọc bảng YouTube Studio > Nội dung của từng kênh nơi đăng (cột "Thông báo" = hạn chế, "Chế độ hiển thị", "Lượt xem"). Phiên YouTube chỉ có MỘT kênh đang
hoạt động nên phải chuyển kênh như bộ đăng (`dang_trinh_duyet._yt_mo_kenh`): chạy TRONG server, giữ khoá trình duyệt YouTube
(`kiem_bai_dang._khoa_nen_tang`) để không giẫm lên việc đăng. Chạy cùng lần đo lượt xem mỗi sáng (`luot_xem.do`) hoặc bấm tay.

Đã dò thật 28/11/2026 (5 kênh): cột là `tablecell-video` ("thời lượng / tiêu đề / mô tả"), `tablecell-restrictions` ("—" = không có; "Bị chặn một phần",
"Quá trình kiểm tra sắp bắt đầu"...), `tablecell-visibility` ("Công khai", "Bản nháp", "Đang chờ xử lý"...), `tablecell-views`. Mọi bài AutoReup đăng lúc đó
đều "—" + "Công khai" + 0 lượt xem: không bị chặn, chỉ là chưa được đề xuất. TikTok Studio KHÔNG có trường hạn chế nào trong danh sách bài (chỉ `status`,
`visibility`, `in_review` mà `kiem_bai_dang` đã dùng) nên không đọc ở đây.

BẪY (lượt chạy thật đầu tiên 28/11/2026): chữ YouTube Studio trả về ở dạng NFD (dấu tách rời: "a" + U+0301), nên "kiểm tra" viết NFC không bao giờ khớp và
"Quá trình kiểm tra sắp bắt đầu" bị báo thành hạn chế. Mọi chữ đọc từ trang đi qua `_nfc` trước khi so.

HIỆU SUẤT (28/11/2026, mục 1 của kế hoạch tăng độ phủ YouTube: phân biệt "YouTube không hiển thị" với "hiển thị mà không ai bấm"): cùng cửa sổ, sau khi đã
chuyển đúng kênh, đọc thêm "Chế độ nâng cao" của Analytics (`URL_PHAN_TICH`, 28 ngày) theo hai chiều: VIDEO (lượt xem, số lần hiển thị hình thu nhỏ, CTR, thời
lượng xem trung bình) và TRAFFIC_SOURCE_TYPE (nguồn lưu lượng), cộng số người đăng ký ở trang tổng quan. Đã dò thật trên "Sân Khấu Vui Nhộn": địa chỉ
`.../analytics/tab-overview/period-default/explore?...` tự đổi sang `.../analytics/hub_overview/explore?...` nhưng giữ tham số; bảng là
`yta-explore-table-row` (`total-row` = Tổng, `breakdown-row` = từng video / nguồn), số ở `.debug-metric-value` theo ĐÚNG thứ tự `t_metrics` đã xin, mã video
lấy từ ảnh `i9.ytimg.com/vi/<mã>/`; video không có số liệu nào trong 28 ngày thì không có hàng (coi là 0 lần hiển thị). Kết quả lúc dò: kênh 964 lần hiển
thị / 28 ngày, 92,9% lượt xem từ "Trang video ngắn" (Shorts), video dài 23–26 phút chỉ 7–72 lần hiển thị. `LUOT_XEM_PHAN_TICH=0` tắt phần này."""

import json
import logging
import os
import re
import threading
import time
import unicodedata
from urllib.parse import urlparse

from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

log = logging.getLogger(__name__)

FILE = THU_MUC_DU_LIEU / "suc_khoe_bai.json"
NOI_DUNG = "hạn chế của bài YouTube đã đăng"
TRANG_CHO = 45                 # giây chờ bảng Nội dung có hàng sau khi đã mở đúng kênh
HANG_TOI_DA = 30               # số hàng đầu (mới nhất) đọc ở mỗi kênh
URL_NOI_DUNG = ("https://studio.youtube.com/channel/{kenh}/videos/upload?filter=%5B%5D"
                "&sort=%7B%22columnType%22%3A%22date%22%2C%22sortOrder%22%3A%22DESCENDING%22%7D")
YT_JS_CO_BANG = ("!!document.querySelector('ytcp-video-row') || /Không có nội dung|No content|chưa tải video/i.test((document.body && document.body.innerText) || '')")
_JS_DOC = r"""(() => {
  const gon = e => (e.innerText || '').replace(/​/g, '').trim();
  const rows = [...document.querySelectorAll('ytcp-video-row')].slice(0, %d).map(r =>
    [...r.querySelectorAll('[class*=tablecell-]')].map(c => [((c.className + '').match(/tablecell-[a-z-]+/) || [''])[0], gon(c).replace(/\n+/g, ' / ').slice(0, 200)]));
  return JSON.stringify({ rows, url: location.host + location.pathname });
})()""" % HANG_TOI_DA
KHONG_CO = ("", "—", "-", "–", "không có", "none")
TB_DANG_KIEM = re.compile(r"kiểm tra|checking|check", re.I)                 # "Quá trình kiểm tra sắp bắt đầu", "Đang kiểm tra": chưa phải hạn chế
CHE_DO_CONG_KHAI = ("công khai", "public")
CHE_DO_TAM = re.compile(r"đang chờ xử lý|đang xử lý|đã lên lịch|processing|scheduled", re.I)   # sẽ tự công khai: chưa báo

DOC_PHAN_TICH = os.environ.get("LUOT_XEM_PHAN_TICH", "1") != "0"
URL_PHAN_TICH = ("https://studio.youtube.com/channel/{kenh}/analytics/tab-overview/period-default/explore?entity_type=CHANNEL&entity_id={kenh}"
                 "&time_period=4_weeks&explore_type=TABLE_AND_CHART&metric=VIEWS&granularity=DAY{cot}&dimension={chieu}&o_column={xep}"
                 "&o_direction=ANALYTICS_ORDER_DIRECTION_DESC")
URL_TONG_QUAN = "https://studio.youtube.com/channel/{kenh}"
COT_VIDEO = ("VIEWS", "VIDEO_THUMBNAIL_IMPRESSIONS", "VIDEO_THUMBNAIL_IMPRESSIONS_VTR", "AVERAGE_WATCH_TIME")
COT_NGUON = ("VIEWS",)
BANG_TOI_DA = 80               # số hàng đọc ở mỗi bảng Analytics; đủ hàng này thì video không có trong bảng là "không rõ" (có thể nằm ở trang sau)
DANG_KY_CHO = 20               # giây chờ số người đăng ký ở trang tổng quan
HIEN_THI_IT = 100              # lần hiển thị / 28 ngày dưới mức này: YouTube hầu như chưa đưa video tới ai
CTR_THAP = 2.0                 # %: YouTube nói đa số kênh có CTR 2–10%
GIU_THAP = 0.10                # thời lượng xem trung bình / thời lượng video dưới mức này: người xem bỏ sớm
MOI_NGAY = 2                   # bài vào sổ chưa tới 2 ngày: Analytics (trễ 1–2 ngày) chưa đủ số liệu
NGUON_SHORTS = re.compile(r"video ngắn|shorts", re.I)
NGUON_TIM_KIEM = re.compile(r"tìm kiếm|search", re.I)
NGUON_DE_XUAT = re.compile(r"duyệt xem|video đề xuất|browse|suggested", re.I)   # trang chủ / đăng ký ("Các tính năng duyệt xem") + "Video đề xuất"
DE_XUAT_IT = 10.0              # %: đề xuất mang về ít hơn mức này = YouTube gần như chưa đề xuất video của kênh
_JS_BANG = r"""(() => {
  const gon = e => (e.innerText || '').replace(/​/g, '').normalize('NFC').trim();
  const bang = document.querySelector('yta-explore-table');
  const rows = [...document.querySelectorAll('yta-explore-table-row')];
  return JSON.stringify({ url: location.pathname, trong: !!bang && /Không có dữ liệu|No data/i.test(gon(bang)), rows: rows.slice(0, %d).map(r => {
    const a = r.querySelector('img[src*="/vi/"]');
    const m = a && (a.getAttribute('src') || '').match(/\/vi\/([A-Za-z0-9_-]{11})\//);
    return { tong: r.classList.contains('total-row'), ma: m ? m[1] : null,
             dong: gon(r).split('\n').map(s => s.trim()).filter(Boolean).slice(0, 12), so: [...r.querySelectorAll('.debug-metric-value')].map(gon) };
  }) });
})()""" % BANG_TOI_DA
_JS_DANG_KY = r"""(() => { const t = ((document.body && document.body.innerText) || '').normalize('NFC');
  const m = t.match(/(?:Số người đăng ký hiện tại|Current subscribers)\s*\n\s*([\d.,]+(?:\s*(?:N|Tr|K|M))?)/i); return m ? m[1] : ''; })()"""

_lock = threading.Lock()
_chay = {"dang_chay": False, "bat_dau": None}


# ---------------------------------------------------------------- hàm thuần
def _nfc(s) -> str:
    return unicodedata.normalize("NFC", str(s or "")).strip()


def tach_hang(o: list) -> dict:
    """Một hàng của bảng Nội dung ([[lớp ô, chữ], ...]) thành {tieu_de, thong_bao, che_do, xem}; `thong_bao` rỗng = không có hạn chế."""
    from backend.tu_dong_hoa.services.luot_xem import so_tu_chu
    m = {c: _nfc(t) for c, t in o or [] if c}
    phan = [p.strip() for p in (m.get("tablecell-video") or "").split(" / ")]
    tieu_de = phan[1] if len(phan) > 1 and re.match(r"^\d+(:\d{2})+$", phan[0]) else phan[0]
    tb = (m.get("tablecell-restrictions") or "").strip()
    return {"tieu_de": tieu_de, "thong_bao": "" if tb.lower() in KHONG_CO else tb, "che_do": (m.get("tablecell-visibility") or "").strip(),
            "xem": so_tu_chu(m.get("tablecell-views"))}


def van_de(h: dict) -> str | None:
    """Câu nói vấn đề của một hàng (đã `tach_hang`), None nếu ổn: có hạn chế thật, hoặc chế độ hiển thị không công khai mà cũng không phải trạng thái tạm."""
    tb = _nfc(h.get("thong_bao"))
    if tb and not TB_DANG_KIEM.search(tb):
        return f"bị hạn chế: {tb}"
    cd = _nfc(h.get("che_do"))
    if cd and cd.lower() not in CHE_DO_CONG_KHAI and not CHE_DO_TAM.search(cd):
        return f"chưa công khai ({cd})"
    return None


def tong_hop(kenh: list, tieu_de_autoreup: list, tieu_de_rieng_tu: list = ()) -> dict:
    """{so_kenh, so_bai, han_che: [{kenh, tieu_de, van_de}], xem}: chỉ xét hàng của bài DO AUTOREUP đăng (khớp tiêu đề như kiểm bài đăng), bài cũ của kênh
    không tính. `tieu_de_rieng_tu`: bài người dùng CHỌN đăng Riêng tư, "chưa công khai" của nó không phải vấn đề (hạn chế thật thì vẫn báo). Hàm thuần."""
    from backend.tu_dong_hoa.services import kiem_bai_dang
    khoa = [k for k in (kiem_bai_dang.khoa_tieu_de(t) for t in tieu_de_autoreup) if k]
    khoa_rieng = [k for k in (kiem_bai_dang.khoa_tieu_de(t) for t in tieu_de_rieng_tu) if k]
    so_bai, ds, xem = 0, [], 0
    for k in kenh:
        for h in k.get("hang") or []:
            c = kiem_bai_dang.chuan(h.get("tieu_de"))
            if not any(x in c or (c and c in x) for x in khoa):
                continue
            so_bai += 1
            xem += int(h.get("xem") or 0)
            v = van_de({**h, "che_do": ""} if any(x in c or c in x for x in khoa_rieng) else h)
            if v:
                ds.append({"kenh": k.get("ten") or "", "tieu_de": h.get("tieu_de") or "", "van_de": v})
    return {"so_kenh": len(kenh), "so_bai": so_bai, "han_che": ds, "xem": xem}


def _ty_le(chu) -> float | None:
    """"2,9%" -> 2.9; "—" -> None."""
    m = re.match(r"^\s*([\d.,]+)\s*%", _nfc(chu))
    try:
        return float(m.group(1).replace(",", ".")) if m else None
    except ValueError:
        return None


def _giay(chu) -> int | None:
    """"0:27" -> 27, "1:02:03" -> 3723; không phải thời lượng -> None."""
    s = _nfc(chu)
    if not re.match(r"^\d+(:\d{2}){1,2}$", s):
        return None
    tong = 0
    for p in s.split(":"):
        tong = tong * 60 + int(p)
    return tong


def tach_bang(tt: dict, cot: tuple) -> dict:
    """Bảng "Chế độ nâng cao" đã đọc bằng `_JS_BANG` thành {tong, hang: [{ma, ten, thoi_luong, xem, hien_thi, ctr, avd}], du}. `cot` = các `t_metrics` đã xin,
    đúng thứ tự cột của bảng. Tên = các dòng chữ đứng trước số đầu tiên (video: "thời lượng", "tiêu đề"; nguồn: "Trang video ngắn"). `du` = bảng đã đầy
    `BANG_TOI_DA` hàng (có thể còn hàng ở trang sau). Hàm thuần."""
    from backend.tu_dong_hoa.services.luot_xem import so_tu_chu
    tong, hang = None, []
    rows = tt.get("rows") or []
    for r in rows:
        dong = [_nfc(x) for x in r.get("dong") or []]
        so = [_nfc(x) for x in r.get("so") or []]
        cat = next((i for i in range(1, len(dong)) if so and dong[i] == so[0]), len(dong))
        ten = dong[:cat]
        thoi_luong = _giay(ten[0]) if ten else None
        if thoi_luong is not None and len(ten) > 1:
            ten = ten[1:]
        gt = dict(zip(cot, so))
        x = {"ma": r.get("ma"), "ten": ten[0] if ten else "", "thoi_luong": thoi_luong, "xem": so_tu_chu(gt.get("VIEWS")),
             "hien_thi": so_tu_chu(gt.get("VIDEO_THUMBNAIL_IMPRESSIONS")), "ctr": _ty_le(gt.get("VIDEO_THUMBNAIL_IMPRESSIONS_VTR")),
             "avd": _giay(gt.get("AVERAGE_WATCH_TIME"))}
        if r.get("tong"):
            tong = {k: x[k] for k in ("xem", "hien_thi", "ctr", "avd")}
        else:
            hang.append(x)
    return {"tong": tong, "hang": hang, "du": len(rows) >= BANG_TOI_DA}


def _phan_tram(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def _mm_ss(giay: int) -> str:
    h, m, s = giay // 3600, giay % 3600 // 60, giay % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def chan_doan(v: dict | None, tuoi_ngay: float | None) -> tuple:
    """(mã, câu) cho một bài YouTube từ số liệu Analytics 28 ngày `v` (None = không rõ). Mã: moi | khong_ro | it_hien_thi | ctr_thap | giu_chan_thap | on.
    Thứ tự xét đúng thứ tự phễu: có được hiển thị không, có ai bấm không, có xem lâu không. Hàm thuần."""
    if tuoi_ngay is not None and tuoi_ngay < MOI_NGAY:
        return "moi", "mới đăng, Analytics chưa đủ số liệu"
    if v is None:
        return "khong_ro", "không thấy trong bảng Analytics"
    ht = int(v.get("hien_thi") or 0)
    if ht < HIEN_THI_IT:
        return "it_hien_thi", f"YouTube hầu như chưa hiển thị ({ht} lần trong 28 ngày)"
    ctr = v.get("ctr")
    if ctr is not None and ctr < CTR_THAP:
        return "ctr_thap", f"{ht} lần hiển thị nhưng ít người bấm (CTR {_phan_tram(ctr)}): xem lại tiêu đề, ảnh bìa"
    tl, avd = v.get("thoi_luong"), v.get("avd")
    if tl and avd is not None and avd / tl < GIU_THAP:
        return "giu_chan_thap", f"người xem bỏ sớm (xem trung bình {_mm_ss(avd)} / {_mm_ss(tl)})"
    return "on", f"{ht} lần hiển thị" + (f", CTR {_phan_tram(ctr)}" if ctr is not None else "")


KET_LUAN = {
    "it_hien_thi": "YouTube hầu như chưa hiển thị: vấn đề ở phân phối (độ khác biệt của nội dung, kênh còn nhỏ, chưa có Shorts), chưa phải tiêu đề hay ảnh bìa.",
    "ctr_thap": "có hiển thị nhưng ít người bấm: sửa tiêu đề và ảnh bìa trước.",
    "giu_chan_thap": "người xem bấm vào nhưng bỏ sớm: xem lại đoạn mở đầu và độ dài video.",
    "on": "số liệu ổn: giữ cách làm hiện tại.",
}


def hieu_suat(kenh: list, bai: list, bay_gio: float) -> dict:
    """{kenh: [{ten, dang_ky, xem, hien_thi, ctr, avd, nguon, loi}], bai: [{kenh, tieu_de, ma, hien_thi, ctr, xem, avd, thoi_luong, chan_doan, cau}], dem, ket_luan,
    shorts, tim_kiem, de_xuat} (ba số cuối: phần trăm lượt xem 28 ngày của mọi kênh theo nguồn). Chưa có bài nào đủ tuổi để xét mà đề xuất < `DE_XUAT_IT` thì
    kết luận theo nguồn của kênh. `kenh` như `kiem` lưu (mỗi kênh có `hang` của bảng Nội dung và `phan_tich`); `bai` = bài AutoReup đã đăng YouTube [{title, link, dich, luc}].
    Bài thuộc kênh theo nơi đăng đã ghi (`dich`), không có thì theo tiêu đề trong bảng Nội dung của kênh; số liệu tìm theo mã video, không có mã thì theo
    tiêu đề. Hàm thuần."""
    from backend.tu_dong_hoa.services import kiem_bai_dang
    kenh_ra, bai_ra, dem = [], [], {}
    xem_tong, xem_nguon = 0, {"shorts": 0, "tim_kiem": 0, "de_xuat": 0}
    for k in kenh:
        pt = k.get("phan_tich")
        if not isinstance(pt, dict):
            continue
        tong = pt.get("tong") or {}
        nguon = [n for n in pt.get("nguon") or [] if n.get("xem")]
        tx = sum(n["xem"] for n in nguon)
        xem_tong += tx
        for khoa_nguon, mau in (("shorts", NGUON_SHORTS), ("tim_kiem", NGUON_TIM_KIEM), ("de_xuat", NGUON_DE_XUAT)):
            xem_nguon[khoa_nguon] += sum(n["xem"] for n in nguon if mau.search(n.get("ten") or ""))
        kenh_ra.append({"ten": k.get("ten") or "", "dang_ky": pt.get("dang_ky"), **{x: tong.get(x) for x in ("xem", "hien_thi", "ctr", "avd")},
                        "nguon": [{"ten": n["ten"], "xem": n["xem"], "ty_le": round(100 * n["xem"] / tx, 1) if tx else None} for n in nguon[:4]],
                        "loi": pt.get("loi")})
        if pt.get("loi") and not pt.get("video"):
            continue
        tieu_de_kenh = [kiem_bai_dang.chuan(h.get("tieu_de")) for h in k.get("hang") or []]
        theo_ma = {v["ma"]: v for v in pt.get("video") or [] if v.get("ma")}
        for b in bai:
            if b.get("rieng_tu"):                                # để Riêng tư theo ý người dùng: YouTube không hiển thị là đúng, không chẩn đoán
                continue
            khoa = kiem_bai_dang.khoa_tieu_de(b.get("title"))
            khop = lambda c: bool(khoa and c and (khoa in c or c in khoa))
            if b.get("dich") and b.get("dich") != k.get("dich"):
                continue
            if not b.get("dich") and not any(khop(c) for c in tieu_de_kenh):
                continue
            ma = kiem_bai_dang.ma_youtube(b.get("link"))
            v = theo_ma.get(ma) if ma else next((x for x in pt.get("video") or [] if khop(kiem_bai_dang.chuan(x.get("ten")))), None)
            if v is None and not pt.get("du") and not pt.get("loi"):
                v = {"hien_thi": 0, "xem": 0, "ctr": None, "avd": None, "thoi_luong": None}    # không có hàng = không có số liệu nào trong 28 ngày
            tuoi = (bay_gio - float(b["luc"])) / 86400 if b.get("luc") else None
            ma_cd, cau = chan_doan(v, tuoi)
            dem[ma_cd] = dem.get(ma_cd, 0) + 1
            bai_ra.append({"kenh": k.get("ten") or "", "tieu_de": b.get("title") or "", "ma": ma, "chan_doan": ma_cd, "cau": cau,
                           **{x: (v or {}).get(x) for x in ("hien_thi", "ctr", "xem", "avd", "thoi_luong")}})
    xet = {m: n for m, n in dem.items() if m not in ("moi", "khong_ro")}
    chinh = max(("it_hien_thi", "ctr_thap", "giu_chan_thap", "on"), key=lambda m: xet.get(m, 0)) if xet else None
    so_xet = sum(xet.values())
    ty_le = {k: (round(100 * v / xem_tong, 1) if xem_tong else None) for k, v in xem_nguon.items()}
    ket_luan = f"{xet[chinh]}/{so_xet} bài YouTube: {KET_LUAN[chinh]}" if chinh and xet.get(chinh) else ""
    if not ket_luan and xem_tong and ty_le["de_xuat"] is not None and ty_le["de_xuat"] < DE_XUAT_IT:
        ket_luan = (f"Lượt xem 28 ngày của {len(kenh_ra)} kênh: Shorts {_phan_tram(ty_le['shorts'])}, Tìm kiếm {_phan_tram(ty_le['tim_kiem'])}, "
                    f"đề xuất (trang chủ + video đề xuất) chỉ {_phan_tram(ty_le['de_xuat'])}: YouTube gần như chưa đề xuất video của các kênh.")
    return {"kenh": kenh_ra, "bai": bai_ra, "dem": dem, "ket_luan": ket_luan, **ty_le}


# ---------------------------------------------------------------- đọc trên YouTube Studio
def _cho_bang(cs, url: str, kenh: str, cot: tuple) -> dict:
    """Mở một bảng "Chế độ nâng cao" của kênh `kenh` (đã chuyển đúng kênh) và đọc (`tach_bang`). Trang mở ra kênh khác thì báo lỗi, không đọc."""
    cs.di_den(url)
    han, tt = time.time() + TRANG_CHO, {}
    while time.time() < han:
        tt = json.loads(cs.js(_JS_BANG) or "{}")
        if tt.get("rows") or tt.get("trong"):
            time.sleep(2.0)                                      # số liệu điền sau hàng
            tt = json.loads(cs.js(_JS_BANG) or "{}")
            break
        time.sleep(1.5)
    else:
        raise TimeoutError("hết giờ chờ bảng Analytics")
    if kenh not in (tt.get("url") or ""):
        raise RuntimeError("trang Analytics mở ra kênh khác")
    return tach_bang(tt, cot)


def _doc_phan_tich(cs, kenh: str) -> dict:
    """{tong, video, du, nguon, dang_ky, loi} của kênh `kenh` trong 28 ngày. Lỗi từng phần chỉ ghi vào `loi`, không ném."""
    from backend.tu_dong_hoa.services.luot_xem import so_tu_chu
    pt, loi = {"tong": None, "video": [], "du": False, "nguon": [], "dang_ky": None}, []
    cot = lambda c: "".join(f"&t_metrics={x}" for x in c)
    try:
        b = _cho_bang(cs, URL_PHAN_TICH.format(kenh=kenh, cot=cot(COT_VIDEO), chieu="VIDEO", xep="VIDEO_THUMBNAIL_IMPRESSIONS"), kenh, COT_VIDEO)
        pt.update(tong=b["tong"], video=b["hang"], du=b["du"])
    except Exception as e:
        loi.append(f"bảng video: {e}"[:160])
    try:
        pt["nguon"] = _cho_bang(cs, URL_PHAN_TICH.format(kenh=kenh, cot=cot(COT_NGUON), chieu="TRAFFIC_SOURCE_TYPE", xep="VIEWS"), kenh, COT_NGUON)["hang"]
    except Exception as e:
        loi.append(f"nguồn lưu lượng: {e}"[:160])
    try:
        cs.di_den(URL_TONG_QUAN.format(kenh=kenh))
        han = time.time() + DANG_KY_CHO
        while time.time() < han and pt["dang_ky"] is None:
            pt["dang_ky"] = so_tu_chu(cs.js(_JS_DANG_KY))
            time.sleep(1.5)
    except Exception as e:
        loi.append(f"người đăng ký: {e}"[:160])
    pt["loi"] = "; ".join(loi) or None
    return pt


def _doc_youtube(dich: dict) -> dict:
    """{hang, phan_tich} của một kênh YouTube nơi đăng: các hàng (đã `tach_hang`) của bảng Nội dung, và số liệu Analytics (`_doc_phan_tich`, None khi tắt)."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    from backend.tu_dong_hoa.services import kiem_bai_dang
    m = dang.YT_KENH.match(urlparse(dich.get("url") or "").path)
    if not m:
        raise kiem_bai_dang._KhongKiem("link kênh YouTube đã lưu không hợp lệ")
    dang._can_dang_nhap("youtube")
    pt = None
    with kiem_bai_dang._khoa_nen_tang("youtube"):
        with dang._CuaSo("youtube") as cs:
            dang._yt_mo_kenh(cs, dich, URL_NOI_DUNG.format(kenh=m.group(1)), YT_JS_CO_BANG,
                             "Không mở được trang Nội dung của YouTube Studio (mạng chậm hoặc giao diện đã đổi).")
            han, tt = time.time() + TRANG_CHO, {}
            while time.time() < han:
                tt = json.loads(cs.js(_JS_DOC) or "{}")
                if tt.get("rows"):
                    time.sleep(2.0)                              # các cột số liệu điền sau hàng
                    tt = json.loads(cs.js(_JS_DOC) or "{}")
                    break
                time.sleep(1.5)
            if DOC_PHAN_TICH:
                pt = _doc_phan_tich(cs, m.group(1))
    return {"hang": [tach_hang(o) for o in tt.get("rows") or []], "phan_tich": pt}


def _chuan_bai(bai) -> list:
    """Danh sách bài AutoReup: nhận cả tiêu đề trơn (cách gọi cũ) lẫn {title, link, dich, luc}."""
    return [{"title": b} if isinstance(b, str) else dict(b) for b in bai or [] if isinstance(b, (str, dict))]


def kiem(bai_autoreup: list | None = None) -> dict:
    """Đọc mọi kênh YouTube nơi đăng, lưu và trả {luc, kenh: [{dich, ten, hang, phan_tich}], loi, tom_tat}. Lỗi của một kênh không làm hỏng kênh khác.
    `bai_autoreup`: các bài AutoReup đã đăng YouTube [{title, link, dich, luc}] hoặc chỉ tiêu đề (mặc định lấy từ sổ bài của `luot_xem`)."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    bai = _chuan_bai(_bai_tu_so() if bai_autoreup is None else bai_autoreup)
    kq = {"luc": time.time(), "kenh": [], "loi": {}}
    for d in dang.danh_sach_dich():
        if d.get("nen_tang") != "youtube":
            continue
        try:
            kq["kenh"].append({"dich": d.get("id"), "ten": d.get("ten") or "", **_doc_youtube(d)})
        except Exception as e:
            kq["loi"][d.get("ten") or d.get("id") or "?"] = f"{type(e).__name__}: {str(e)[:700]}"     # đủ dài để giữ đoạn [Chẩn đoán: ...] của bộ chuyển kênh
    kq["tom_tat"] = tong_hop(kq["kenh"], [b.get("title") or "" for b in bai], [b.get("title") or "" for b in bai if b.get("rieng_tu")])
    if any(k.get("phan_tich") for k in kq["kenh"]):
        kq["tom_tat"]["hieu_suat"] = hieu_suat(kq["kenh"], bai, kq["luc"])
    with _lock:
        ghi_json(FILE, {"version": 1, **kq}, NOI_DUNG)
    return kq


def bai_youtube_trong_so(so: dict) -> list:
    """[{title, link, dich, luc}] các bài đã đăng YouTube trong sổ của `luot_xem` (`so` = nội dung sổ). Hàm thuần."""
    ra = []
    for x in (so.get("bai") or {}).values():
        n = (x.get("nen_tang") or {}).get("youtube")
        if isinstance(n, dict):
            ra.append({"title": x.get("title") or "", "link": n.get("link"), "dich": n.get("dich"), "luc": x.get("thay_luc"),
                       **({"rieng_tu": True} if n.get("rieng_tu") else {})})
    return ra


def _bai_tu_so() -> list:
    try:
        from backend.tu_dong_hoa.services import luot_xem
        return bai_youtube_trong_so(luot_xem._doc())
    except Exception:
        return []


def da_luu() -> dict:
    """Lần đọc gần nhất đã lưu ({} nếu chưa có), kèm trạng thái đang chạy."""
    with _lock:
        d = doc_json(FILE, NOI_DUNG) or {}
        return {**{k: d.get(k) for k in ("luc", "loi", "tom_tat")}, **_chay}


def chay_nen() -> dict:
    """Bấm tay: đọc ở luồng nền; đang đọc thì không chạy thêm."""
    with _lock:
        if _chay["dang_chay"]:
            return dict(_chay)
        _chay.update(dang_chay=True, bat_dau=time.time())

    def chay():
        try:
            kiem()
        except Exception:
            log.exception("Hạn chế bài YouTube: lỗi")
        finally:
            with _lock:
                _chay["dang_chay"] = False
    threading.Thread(target=chay, name="suc-khoe-bai", daemon=True).start()
    return dict(_chay)
