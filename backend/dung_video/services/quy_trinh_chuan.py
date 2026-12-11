"""Quy trình chuẩn của ClipNest: MỘT danh sách công đoạn có phụ thuộc.

Mọi nơi cần biết "video đi qua những bước nào, bước nào phụ thuộc bước nào, bước nào phải làm lại khi đổi cấu hình"
đều hỏi ở đây. Thêm một công đoạn = thêm một dòng vào STAGES (khai báo `needs`, `options`, `when`); phần ghi nhận
trạng thái, tính "cần làm lại" và xoá kết quả dây chuyền không phải sửa ở chỗ khác.

Chữ ký (`sig`) của một công đoạn = băm của (các tuỳ chọn làm đổi kết quả của nó + chữ ký các công đoạn nó cần). Đổi một
tuỳ chọn thì chữ ký của công đoạn đó và mọi công đoạn phía sau đổi theo, nên "cần làm lại" là so chữ ký đã lưu với
chữ ký hiện tính, không cần danh sách thủ công. Trạng thái từng công đoạn lưu ở chỉ mục Kho (`item["stages"]`).

Công đoạn không áp dụng với cấu hình hiện tại (`when` trả False, ví dụ không bật chỉnh sửa tự động) có trạng thái
"off" và được bỏ qua khi tính phụ thuộc: công đoạn phía sau nối thẳng sang công đoạn phía trước của nó.
"""

from dataclasses import dataclass
import hashlib
import json
import time
from typing import Callable

from backend.kho_video.services import kho as lib


# Trạng thái công đoạn của một video theo cấu hình hiện tại
DONE, STALE, PENDING, RUNNING, FAILED, OFF = "done", "stale", "pending", "running", "failed", "off"
# Trạng thái ghi vào chỉ mục (sự kiện đã xảy ra); "stale" luôn được tính lúc đọc chứ không lưu
RECORDED = ("success", "running", "failed")


def _dub(o: dict) -> bool:
    return o.get("mode", "dub") == "dub"


def _original(o: dict) -> bool:
    return o.get("mode") == "original"


def _renders(o: dict) -> bool:
    return _dub(o) and bool(o.get("render", True))


def _makes_video(o: dict) -> bool:
    return _renders(o) or _original(o)


def _edits(o: dict) -> bool:
    return bool(o.get("auto_edit")) and _makes_video(o)


def _saves(o: dict) -> bool:
    return bool(o.get("save_product", True)) and _makes_video(o)


@dataclass(frozen=True)
class Stage:
    key: str                                   # mã ổn định, lưu trong chỉ mục: không đổi tên sau khi đã dùng
    label: str                                 # tên hiển thị
    needs: tuple = ()                          # công đoạn phải xong trước
    options: tuple = ()                        # khoá tuỳ chọn quy trình làm đổi kết quả của công đoạn này
    when: Callable[[dict], bool] = lambda o: True   # công đoạn có áp dụng với tuỳ chọn này không
    optional: bool = False                     # bật riêng theo quy trình: video xong mà chưa từng ghi nhận thì coi là không dùng
    # Phụ thuộc CŨ, mỗi phần tử là `needs` của một ĐỒ THỊ CŨ (đồ thị cũ thứ v dùng `needs_cu[v]`, công đoạn có ít phần tử hơn dùng phần tử cuối, không có thì
    # dùng `needs`): bản ghi ghi theo một đồ thị cũ vẫn là "xong" khi chữ ký của nó khớp chữ ký tính theo đồ thị đó (`signatures(..., cu=v)`). Không có thì đổi
    # phụ thuộc làm chữ ký đổi theo và MỌI video đã xử lý thành "cần làm lại" (cổng Studio chặn hàng loạt, quy trình tự làm lại hàng loạt). Bản ghi mới luôn
    # ghi theo đồ thị hiện tại. Đổi `when` của một công đoạn làm đổi phụ thuộc thật của công đoạn khác thì ghi phụ thuộc hiệu lực cũ của công đoạn kia vào đây.
    needs_cu: tuple = ()


# Thứ tự trong danh sách cũng là thứ tự chạy (mỗi công đoạn chỉ cần công đoạn đứng trước nó).
STAGES = (
    Stage("download", "Tải về Kho"),
    # 07/11/2026: ba công đoạn trước đây không được ghi nhận nên quy trình giữ video gốc chỉ thấy MỘT bước (Tải về) và cổng vào hàng chờ Studio không kiểm được gì.
    # `meta` chỉ có ở chế độ giữ video gốc (chế độ dịch viết lại tên/mô tả ngay trong công đoạn `translate`). Thêm công đoạn mới KHÔNG đổi chữ ký của công đoạn cũ
    # (chữ ký chỉ gồm tuỳ chọn riêng và công đoạn đứng trước), nên dấu đã ghi không bị STALE.
    Stage("transcript", "Lời gốc (phụ đề / chữ trên hình / nhận dạng giọng)", ("download",), ("src_lang", "hard_subs", "hard_sub_lang"), _dub),
    # 16/11/2026 (người dùng: "bước biên tập tên video và mô tả đâu", "bước đó cũng là độc lập"): chế độ dịch cũng có bước này (trước đó tên/mô tả vẫn được viết
    # lại trong `quy_trinh._build_request` nhưng không ghi nhận, trang Kết quả còn ghi "không dùng"). Cần LỜI GỐC (tên viết theo lời thoại, không theo bản dịch);
    # chế độ giữ video gốc không có lời gốc nên nối thẳng về Tải về như trước (chữ ký không đổi).
    Stage("meta", "Viết lại tên và mô tả", ("transcript",), ("rewrite_meta", "genre", "style_note"),
          lambda o: (_dub(o) or (_original(o) and bool(o.get("rewrite_meta")))) and _saves(o), optional=True),
    Stage("gender", "Nhận dạng giọng nam/nữ", ("transcript",), ("auto_gender", "multi_voice"),
          lambda o: _dub(o) and bool(o.get("auto_gender")), optional=True),
    Stage("translate", "Dịch", ("transcript",), ("langs", "genre", "style_note", "cut_outro"), _dub),
    Stage("voice", "Lồng tiếng và trộn âm", ("translate", "gender"),
          ("langs", "gender", "auto_gender", "multi_voice", "voices", "voices_by", "rate", "orig_volume", "duck", "vi_keep", "vi_default"), _dub),   # kết quả: .voice/
    Stage("render", "Dựng video", ("voice",), ("burn_subs", "sub_credit", "sub_style", "hard_subs", "hard_sub_lang", "cover"), _renders),
    Stage("edit", "Chỉnh sửa tự động", ("render", "download"), ("auto_edit",), _edits, optional=True),
    Stage("qc", "Kiểm tra thành phẩm", ("render", "edit"), (), _renders),
    # Đồ thị cũ (trước 16/11/2026): chế độ dịch chưa có `meta` nên thành phẩm chỉ nối về kiểm tra / chỉnh sửa
    Stage("product", "Lưu thành phẩm vào Kho", ("edit", "qc", "meta"), ("save_product",), _saves, optional=True, needs_cu=(("edit", "qc"),)),
    # Ảnh bìa mới chỉ cần video gốc và TÊN in lên ảnh (tên đã dịch ở `translate`, hoặc đã viết lại ở `meta`), KHÔNG cần video đã dựng: tách khỏi `product`
    # (15/11/2026, người dùng: "ảnh bìa đã làm xong thì làm lại làm gì? nó không lệ thuộc vào các quy trình trước"). Ảnh lưu ở video GỐC rồi chép sang mỗi
    # thành phẩm mới (trước 11/12/2026 `quy_trinh._make_new_cover`, nay `anh_bia_dang.chuan_bi`), nên dựng lại video không gọi AI tạo ảnh lại.
    # Đồ thị cũ: trước 15/11/2026 cần `product`; 15/11 cần tên đã dịch (`translate`, chế độ dịch chưa có `meta`); từ 16/11 cần `meta` ở cả hai chế độ.
    # TẮT từ 11/12/2026 (người dùng: "chuyển luôn phần ảnh bìa sang studio"): ảnh bìa (`newcover`, `cover`) không còn là việc của quy trình mà do việc «Chuẩn bị
    # ảnh bìa» của tầng Studio làm trước giờ đăng (`tu_dong_hoa/services/anh_bia_dang.py`). Giữ hai dòng (mã, tuỳ chọn, phụ thuộc) để đọc bản ghi cũ và để
    # chữ ký của các công đoạn khác không đổi; `when` luôn False nên cổng Studio và việc tự bù của quy trình không còn đòi ảnh bìa.
    Stage("newcover", "Ảnh bìa mới bằng AI", ("meta",), ("new_cover", "cover_style"),
          lambda o: False, optional=True, needs_cu=(("product",), ("translate",))),   # cả chế độ dịch/lồng tiếng (11/11/2026) chứ không chỉ giữ video gốc
    Stage("cover", "Ảnh bìa tiếng Việt", ("download",), ("thumb_vi",),
          lambda o: False, optional=True),
    # Bản Shorts (28/11/2026): cắt từ thành phẩm đã lưu, là THÀNH PHẨM PHỤ (`kho.la_shorts`) chứ không thay thành phẩm chính; bước cuối độc lập nên bật SAU khi
    # đã có thành phẩm thì quy trình cắt bù tại chỗ (`quy_trinh.BUOC_CUOI_BU_TAI_CHO`), không dựng lại video. Cổng Studio KHÔNG xét bước này (`san_sang.BO_QUA`):
    # cắt lỗi không được chặn video dài đi đăng.
    Stage("shorts", "Cắt bản Shorts", ("product",), ("shorts", "shorts_giay"), lambda o: bool(o.get("shorts")) and _saves(o), optional=True),
    # Bản rút gọn cho Facebook (28/11/2026): N phút đầu của thành phẩm, cắt ở chỗ lặng; cũng là thành phẩm phụ, cùng quy tắc với `shorts`.
    Stage("fbngan", "Cắt bản rút gọn cho Facebook", ("product",), ("fb_ngan", "fb_ngan_phut"), lambda o: bool(o.get("fb_ngan")) and _saves(o), optional=True),
    # "studio" còn trong danh sách khoá dù quy trình không còn tuỳ chọn đó: bỏ khoá thì chữ ký đổi và mọi dấu "publish" đã ghi thành STALE
    Stage("publish", "Gửi sang Studio", ("qc", "edit", "cover"), ("studio", "dang"),
          lambda o: bool(o.get("dang")) and _saves(o), optional=True),
)

BY_KEY = {s.key: s for s in STAGES}
KHOA_MOI = frozenset({"cover_style", "sub_credit"})        # tuỳ chọn thêm sau khi đã có dấu công đoạn: rỗng/None thì không vào chữ ký (xem `signatures`); thêm khoá mới kiểu này vào đây
# `emotion` (giọng có biểu cảm) CỐ Ý không nằm ở đâu trong chữ ký: từ 13/11/2026 nó luôn bật, là một phần cố định của công đoạn `voice` chứ không còn là tuỳ chọn.
# Đưa nó vào chữ ký (kể cả dạng KHOA_MOI) sẽ đổi chữ ký `voice` của MỌI video đã xử lý, kéo cả `render`...`publish` thành STALE và cổng vào hàng chờ Studio chặn hàng loạt.


def _check_graph() -> None:
    """Danh sách phải sắp theo thứ tự phụ thuộc và không trùng mã (lỗi khai báo thì báo ngay lúc import); phụ thuộc cũ (`needs_cu`) cũng vậy."""
    seen: set = set()
    for s in STAGES:
        if s.key in seen:
            raise ValueError(f"Trùng mã công đoạn: {s.key}")
        missing = [n for n in (*s.needs, *(n for bien in s.needs_cu for n in bien)) if n not in seen]
        if missing:
            raise ValueError(f"Công đoạn {s.key} cần {missing} nhưng chúng chưa đứng trước nó")
        seen.add(s.key)


_check_graph()
SO_DO_THI_CU = max((len(s.needs_cu) for s in STAGES), default=0)      # số đồ thị cũ còn phải nhận bản ghi


# ---------------------------------------------------------------- đồ thị
def enabled(options: dict) -> list:
    """Các công đoạn áp dụng với cấu hình này, theo thứ tự chạy."""
    return [s for s in STAGES if s.when(options)]


def _can(key: str, cu: int | None = None) -> tuple:
    """Các công đoạn `key` cần trực tiếp: theo đồ thị hiện tại (`cu` None), hoặc theo đồ thị CŨ thứ `cu` (xem `Stage.needs_cu`)."""
    s = BY_KEY[key]
    if cu is None or not s.needs_cu:
        return s.needs
    return s.needs_cu[min(cu, len(s.needs_cu) - 1)]


def ancestors(key: str, cu: int | None = None) -> set:
    """Mọi công đoạn mà `key` phụ thuộc (trực tiếp hay gián tiếp), tính trên đồ thị đầy đủ."""
    out: set = set()
    for n in _can(key, cu):
        out.add(n)
        out |= ancestors(n, cu)
    return out


def deps(key: str, options: dict, cu: int | None = None) -> list:
    """Công đoạn đứng ngay trước `key` theo cấu hình: công đoạn bị tắt được bỏ qua và thay bằng phụ thuộc của nó;
    công đoạn đã nằm sau một công đoạn khác trong danh sách thì bỏ (chỉ giữ phụ thuộc trực tiếp, không thừa)."""
    out: list = []

    def walk(k: str) -> None:
        for n in _can(k, cu):
            if BY_KEY[n].when(options):
                if n not in out:
                    out.append(n)
            else:
                walk(n)
    walk(key)
    return [d for d in out if not any(d in ancestors(o, cu) for o in out if o != d)]


def descendants(key: str) -> list:
    """`key` và mọi công đoạn phụ thuộc vào nó (trực tiếp hay gián tiếp), theo thứ tự chạy; tính trên đồ thị đầy đủ."""
    hit = {key}
    for s in STAGES:
        if any(n in hit for n in s.needs):
            hit.add(s.key)
    return [s.key for s in STAGES if s.key in hit]


# ---------------------------------------------------------------- chữ ký
def signatures(item: dict, options: dict, cu: int | None = None) -> dict:
    """{mã công đoạn: chữ ký} của các công đoạn áp dụng. Công đoạn tải về ký theo chính mục Kho (mã và dung lượng). `cu`: tính theo đồ thị CŨ thứ `cu`
    (`Stage.needs_cu`), chỉ để nhận bản ghi ghi trước khi đổi phụ thuộc; bản ghi mới luôn ghi chữ ký theo đồ thị hiện tại."""
    sigs: dict = {}
    for s in enabled(options):
        sigs[s.key] = _ky(s, item, options, [sigs[d] for d in deps(s.key, options, cu) if d in sigs])
    return sigs


def _ky(s: Stage, item: dict, options: dict, up: list) -> str:
    """Chữ ký của công đoạn `s`: băm (mã, tuỳ chọn riêng, chữ ký các công đoạn đứng ngay trước `up`)."""
    if s.key == "download":
        own = {"id": item.get("id"), "size": item.get("size")}
    else:
        # Khoá thêm SAU này chỉ vào chữ ký khi có giá trị: quy trình cũ (không có khoá) giữ nguyên chữ ký, các dấu đã ghi không thành STALE hàng loạt
        own = {k: options.get(k) for k in s.options if k not in KHOA_MOI or options.get(k)}
    raw = json.dumps({"k": s.key, "o": own, "up": up}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _ky_cu_theo_ban_ghi(s: Stage, item: dict, options: dict, recorded: dict, cu: int = 0) -> str | None:
    """Chữ ký theo đồ thị CŨ tính từ chữ ký ĐÃ GHI của các công đoạn nó từng cần (ghi cùng lần chạy), không theo tuỳ chọn HIỆN TẠI của chúng: bản ghi cũ
    khớp thì tuỳ chọn riêng của nó chưa đổi, dù tuỳ chọn của công đoạn nó từng cần đã đổi sau đó (đổi kiểu phụ đề làm Dựng video cần làm lại nhưng không
    đụng ảnh bìa mới). Thiếu bản ghi của công đoạn nào thì None (không kiểm được)."""
    up = []
    for d in deps(s.key, options, cu=cu):
        sig = (recorded.get(d) or {}).get("sig")
        if not sig:
            return None
        up.append(sig)
    return _ky(s, item, options, up)


# ---------------------------------------------------------------- trạng thái
def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


BUOC_CON_TOI_DA = 18                                          # số bước con giữ lại cho mỗi công đoạn (đủ cho dò chữ + từng thao tác chỉnh sửa + dựng; chỉ mục Kho không phình)
_TRANG_THAI_BUOC_CON = ("pending", "running", "done", "error", "skip")


GIAI_DOAN_TOI_DA = 10                                         # giai đoạn nhỏ (cấp 3) giữ lại cho mỗi bước con


def gon_giai_doan(giai_doan, trang_thai_buoc: str = "done", truc_tiep: bool = False, bay_gio: float | None = None) -> list:
    """Giai đoạn nhỏ của một bước con (cấp 3): [{text, status, seconds}] theo thứ tự xuất hiện, `seconds` = tổng thời gian đã chạy giai đoạn đó.
    Giai đoạn còn `running` khi ghi bền (tác vụ lỗi hay tạm dừng giữa chừng) lấy theo trạng thái của bước (lỗi thì `error`, còn lại `done`);
    ở chế độ trực tiếp thì giữ `running` và cộng thêm thời gian của đợt đang chạy."""
    out: list = []
    for p in list(giai_doan or []):
        if not isinstance(p, dict) or len(out) >= GIAI_DOAN_TOI_DA:
            continue
        chu = str(p.get("text") or "").strip()[:160]
        if not chu:
            continue
        tt = p.get("status") if p.get("status") in _TRANG_THAI_BUOC_CON else "done"
        giay = p.get("seconds") if _la_so(p.get("seconds")) else 0.0
        if tt == "running":
            if truc_tiep:
                if _la_so(p.get("started")) and bay_gio is not None:
                    giay += max(0.0, bay_gio - p["started"])
            else:
                tt = "error" if trang_thai_buoc == "error" else "done"
        out.append({"text": chu, "status": tt, "seconds": round(float(giay), 1)})
    return out


def gon_buoc(steps, truc_tiep: bool = False, bay_gio: float | None = None) -> list:
    """Bước con của một công đoạn, gọn để lưu bền trong chỉ mục: [{name, status, seconds, detail, phases}]. Nhận dạng dict của `long_tieng._ghi_buoc`
    (`name`, `status`, `seconds`, `detail`, `phases`, kèm `key`/`percent`/`started` mà ở đây bỏ đi) hoặc dict tự dựng. `phases` = giai đoạn nhỏ (cấp 3,
    xem `gon_giai_doan`), chỉ có khi bước có ghi. `truc_tiep=True` (đang chạy, trang Kết quả video): bước đang chạy giữ thêm `percent` và `seconds` là
    thời gian ĐÃ CHẠY tính tới `bay_gio`. Chỉ là thông tin hiển thị: phần tử sai dạng bị bỏ qua, không bao giờ ném lỗi."""
    out: list = []
    for b in list(steps or []):
        if not isinstance(b, dict) or len(out) >= BUOC_CON_TOI_DA:
            continue
        ten = str(b.get("name") or b.get("key") or "").strip()[:120]
        if not ten:
            continue
        tt = b.get("status") if b.get("status") in _TRANG_THAI_BUOC_CON else "done"
        r = {"name": ten, "status": tt}
        giay = b.get("seconds")
        if truc_tiep and tt == "running" and _la_so(b.get("started")) and bay_gio is not None:
            giay = max(0.0, bay_gio - b["started"])
        if _la_so(giay):
            r["seconds"] = round(float(giay), 1)
        if truc_tiep and tt == "running" and _la_so(b.get("percent")):
            r["percent"] = max(0, min(100, round(b["percent"])))
        chi_tiet = str(b.get("detail") or "").strip()[:200]
        if chi_tiet:
            r["detail"] = chi_tiet
        gd = gon_giai_doan(b.get("phases"), tt, truc_tiep, bay_gio)
        if gd:
            r["phases"] = gd
        out.append(r)
    return out


def iso_sang_giay(iso) -> float | None:
    """Chuỗi giờ địa phương của `now_iso` (hoặc `giay_sang_iso`) thành epoch; không đọc được thì None."""
    try:
        return time.mktime(time.strptime(str(iso), "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError, TypeError):
        return None


def giay_sang_iso(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(epoch))


def hop_khoang(khoang) -> float:
    """Tổng độ dài của các khoảng (bắt đầu, kết thúc) tính CHỒNG NHAU MỘT LẦN (dò chữ chạy song song với dịch/đọc giọng thì không cộng hai lần)."""
    tong, cuoi = 0.0, None
    for a, b in sorted(k for k in khoang if k[1] > k[0]):
        if cuoi is None or a > cuoi:
            tong += b - a
            cuoi = b
        elif b > cuoi:
            tong += b - cuoi
            cuoi = b
    return tong


def _gop_khoang(khoang) -> list:
    """Các khoảng (bắt đầu, kết thúc) gộp lại thành danh sách không chồng nhau, xếp theo thời gian."""
    out: list = []
    for a, b in sorted(k for k in khoang if k[1] > k[0]):
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def _do_giao(xs: list, ys: list) -> float:
    """Tổng độ dài phần giao của hai danh sách khoảng đã `_gop_khoang`."""
    tong, i, j = 0.0, 0, 0
    while i < len(xs) and j < len(ys):
        lo, hi = max(xs[i][0], ys[j][0]), min(xs[i][1], ys[j][1])
        if hi > lo:
            tong += hi - lo
        if xs[i][1] < ys[j][1]:
            i += 1
        else:
            j += 1
    return tong


def giay_lam_va_chong(khoang_theo_cd: dict) -> dict:
    """{mã công đoạn: (giây làm việc, giây chạy chồng)} từ các khoảng (bắt đầu, kết thúc) của BƯỚC CON thô (epoch) theo công đoạn.
    Giây làm việc = tổng các khoảng của chính công đoạn, chỗ chồng nhau tính một lần; KHÔNG tính lúc công đoạn chỉ nằm chờ trong khi bước khác chạy
    (khác `seconds` của bản ghi là từ lúc bước con đầu bắt đầu tới lúc bước con cuối xong: dò chữ chạy sớm lúc dịch thì cả quãng đọc giọng và dựng
    nằm giữa hai bước con của công đoạn chỉnh sửa). Giây chạy chồng = phần làm việc đó trùng với việc của công đoạn KHÁC (chạy song song nên không
    kéo dài thời gian thật). Công đoạn không có khoảng nào thì bỏ."""
    gop = {k: _gop_khoang(v) for k, v in (khoang_theo_cd or {}).items()}
    out: dict = {}
    for k, xs in gop.items():
        if not xs:
            continue
        khac = _gop_khoang([r for j, ys in gop.items() if j != k for r in ys])
        out[k] = (round(sum(b - a for a, b in xs), 1), round(_do_giao(xs, khac), 1))
    return out


def _la_so(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def make_record(status: str, sig: str | None = None, error: str | None = None, job_id: str | None = None, steps=None,
                seconds: float | None = None, started: str | None = None, work: tuple | None = None) -> dict:
    """`seconds` = công đoạn chạy mất bao lâu, `started` = giờ bắt đầu (giờ địa phương như `at`); chỉ là số liệu hiển thị, không vào chữ ký.
    Không truyền thì `record` tự suy từ bản ghi `running` đứng trước (nếu có). `work` = (giây làm việc, giây chạy chồng) từ `giay_lam_va_chong`: lưu thành
    `work`/`overlap` để trang Kết quả hiện thời gian thật của công đoạn; `seconds`/`started` vẫn là khoảng thời gian để cộng ra tổng thời gian."""
    rec = {"status": status, "sig": sig, "at": now_iso(), "error": (error or "")[:300] or None, "job_id": job_id}
    buoc = gon_buoc(steps)
    if buoc:                                                   # chi tiết từng bước con, lưu cùng bản ghi nên còn sau khi tác vụ lồng tiếng hết hạn (7 ngày)
        rec["steps"] = buoc
    if _la_so(seconds) and seconds >= 0:
        rec["seconds"] = round(float(seconds), 1)
        if started:
            rec["started"] = started
    if isinstance(work, (tuple, list)) and len(work) == 2 and _la_so(work[0]) and work[0] >= 0:
        rec["work"] = round(float(work[0]), 1)
        if _la_so(work[1]) and work[1] > 0:
            rec["overlap"] = round(float(work[1]), 1)
    return rec


def record(item_id: str, entries: dict) -> bool:
    """Ghi trạng thái nhiều công đoạn của một mục trong một lần (một lần ghi chỉ mục). entries: {mã: make_record(...)};
    giá trị None xoá bản ghi của công đoạn đó. Công đoạn xong hoặc lỗi mà chưa có `seconds` thì lấy thời gian từ lúc bản ghi `running` đứng trước
    được ghi (các công đoạn không ghi `running` trước thì không có số liệu này)."""
    bad = [k for k in entries if k not in BY_KEY]
    if bad:
        raise KeyError(f"Công đoạn không có trong quy trình chuẩn: {bad}")

    def apply(stages: dict) -> None:
        for k, rec in entries.items():
            if rec is None:
                stages.pop(k, None)
            else:
                cu = stages.get(k)
                if "seconds" not in rec and rec.get("status") in ("success", "failed") and isinstance(cu, dict) and cu.get("status") == "running":
                    t0, t1 = iso_sang_giay(cu.get("at")), iso_sang_giay(rec.get("at"))
                    if t0 is not None and t1 is not None and t1 >= t0:
                        rec["seconds"] = round(t1 - t0, 1)
                        rec["started"] = cu["at"]
                stages[k] = rec
    return lib.update_stages(item_id, apply)


def _khop_cu(s: Stage, sig, item: dict, options: dict, recorded: dict, sigs_cu: list) -> bool:
    """Chữ ký đã ghi `sig` khớp một đồ thị CŨ: theo tuỳ chọn hiện tại, hoặc (công đoạn đã đổi phụ thuộc) theo chữ ký đã ghi của các công đoạn nó từng cần."""
    if not sig:
        return False
    for v, sc in enumerate(sigs_cu):
        if sig == sc.get(s.key) or (s.needs_cu and s.key in sc and sig == _ky_cu_theo_ban_ghi(s, item, options, recorded, v)):
            return True
    return False


def describe(item: dict, options: dict | None = None) -> list:
    """Danh sách công đoạn kèm trạng thái cho giao diện. Không truyền `options` thì chỉ báo điều đã ghi nhận
    (không biết "cần làm lại"); có `options` thì tính đủ done / stale / pending / off."""
    recorded = item.get("stages") if isinstance(item.get("stages"), dict) else {}
    sigs = signatures(item, options) if options is not None else {}
    # Chữ ký theo các đồ thị CŨ: chỉ khác `sigs` ở công đoạn đã đổi phụ thuộc (và các công đoạn sau nó); bản ghi ghi trước khi đổi vẫn được nhận
    sigs_cu = [signatures(item, options, cu=v) for v in range(SO_DO_THI_CU)] if options is not None else []
    # Không biết cấu hình (chạy tay): video đã xong mà công đoạn tuỳ chọn chưa từng được ghi nhận thì là không dùng,
    # nếu không thanh tiến độ kẹt ở 6/9 dù video đã "Hoàn thành".
    finished = options is None and (item.get("flow") or {}).get("status") == "done"
    state: dict = {}
    out = []
    for s in STAGES:
        rec = recorded.get(s.key) or {}
        ly_do_cu = buoc_truoc = None                       # vì sao STALE: "tuy_chon" (tuỳ chọn của quy trình đã đổi) | "buoc_truoc" (bước phía trước chưa xong)
        # Dấu làm bằng tay (nút "Gửi sang Studio" ở Kho): không thuộc cấu hình quy trình nào nên vẫn hiện (xanh) khi quy trình không
        # bật công đoạn này, và không so chữ ký hay bước phía trước (gửi rồi là việc đã xảy ra, kể cả video cũ chưa có bản ghi bước)
        manual = bool(rec.get("manual")) and rec.get("status") == "success"
        if options is not None and not s.when(options) and not manual:
            st = OFF
        elif s.key == "download":                          # mục đã nằm trong Kho thì chắc chắn đã tải về
            st = DONE
        elif rec.get("status") == "running":
            st = RUNNING
        elif rec.get("status") == "failed":
            st = FAILED
        elif rec.get("status") == "success":
            if options is None or manual:
                st = DONE
            else:
                chua_xong = [d for d in deps(s.key, options) if state.get(d) != DONE]
                khop = rec.get("sig") == sigs.get(s.key) or _khop_cu(s, rec.get("sig"), item, options, recorded, sigs_cu)
                st = DONE if khop and not chua_xong else STALE
                if st == STALE:
                    # Bước phía trước chưa xong thì đó là nguyên nhân (chữ ký của bước này gồm cả chữ ký bước trước); không thì chính tuỳ chọn của bước đã đổi
                    ly_do_cu = "buoc_truoc" if chua_xong else "tuy_chon"
                    buoc_truoc = BY_KEY[chua_xong[0]].label if chua_xong else None
        elif finished and s.optional:
            st = OFF
        else:
            st = PENDING
        state[s.key] = st
        buoc_con = gon_buoc(rec.get("steps"))
        cs = [b["seconds"] for b in buoc_con if "seconds" in b]
        tong_con = round(sum(cs), 1) if cs else None
        giay = rec.get("seconds") if _la_so(rec.get("seconds")) else None
        if giay is None:                                   # bản ghi cũ chưa có thời gian của cả công đoạn: cộng thời gian các bước con (nếu có)
            giay = tong_con
        # Thời gian LÀM VIỆC thật (không tính lúc chờ trong khi bước khác chạy). Bản ghi mới lưu sẵn `work`; bản ghi cũ chưa có thì lấy tổng các bước con
        # nhưng không vượt khoảng thời gian của cả công đoạn (các ngôn ngữ chạy song song cộng lại có thể vượt).
        if _la_so(rec.get("work")):
            lam = rec["work"]
        elif giay is not None and tong_con is not None:
            lam = min(tong_con, giay)
        else:
            lam = giay
        out.append({"key": s.key, "label": rec.get("label") if manual and rec.get("label") else s.label, "state": st, "needs": list(s.needs),
                    "at": rec.get("at"), "error": rec.get("error"), "job_id": rec.get("job_id"), "manual": manual,
                    "steps": buoc_con, "seconds": giay, "started": rec.get("started") if rec.get("seconds") is not None else None,
                    "work": lam, "overlap": rec.get("overlap") if _la_so(rec.get("overlap")) else None,
                    "stale_why": ly_do_cu, "stale_by": buoc_truoc})
    return out


def clear_manual(item_id: str, key: str) -> bool:
    """Bỏ dấu làm bằng tay của công đoạn `key` (không đụng bản ghi do quy trình tự chạy ghi). True nếu có dấu để bỏ."""
    item = lib.get_item(item_id)
    rec = ((item or {}).get("stages") or {}).get(key)
    if not (isinstance(rec, dict) and rec.get("manual")):
        return False
    return record(item_id, {key: None})


def record_manual(item_id: str, key: str, label: str) -> bool:
    """Ghi một công đoạn là đã làm xong bằng tay (không do quy trình chạy), kèm nhãn riêng để giao diện nói rõ. Hiện xanh dù
    cấu hình quy trình không có công đoạn này."""
    return record(item_id, {key: {**make_record("success"), "manual": True, "label": label}})


def next_runs(item: dict, options: dict) -> list:
    """Mã các công đoạn cần chạy (chưa xong, lỗi hoặc cần làm lại) theo cấu hình, theo thứ tự chạy."""
    return [d["key"] for d in describe(item, options) if d["state"] in (PENDING, STALE, FAILED)]


def nang_chu_ky(item_id: str, options: dict) -> list:
    """Bản ghi của công đoạn đã đổi phụ thuộc (`needs_cu`) mà còn `done` NHỜ chữ ký cũ: ghi lại bằng chữ ký mới. Gọi TRƯỚC khi xoá bản ghi các công đoạn
    phía trước (`invalidate`): chữ ký cũ được kiểm bằng bản ghi của chính các công đoạn đó (`_ky_cu_theo_ban_ghi`), xoá rồi thì không kiểm được nữa và ảnh bìa
    đã làm bị coi là cần làm lại. Trả mã các công đoạn đã ghi lại; lỗi chỉ bỏ qua."""
    try:
        item = lib.get_item(item_id)
        if not item or not SO_DO_THI_CU:
            return []
        recorded = item.get("stages") if isinstance(item.get("stages"), dict) else {}
        sigs = signatures(item, options)
        trang_thai = {d["key"]: d["state"] for d in describe(item, options)}
        moi = {k: {**recorded[k], "sig": sigs[k]} for k in sigs if BY_KEY[k].needs_cu and trang_thai.get(k) == DONE
               and isinstance(recorded.get(k), dict) and recorded[k].get("sig") != sigs[k]}
        if moi:
            record(item_id, moi)
        return list(moi)
    except Exception:
        return []


def invalidate(item_id: str, key: str) -> list:
    """Bắt công đoạn `key` và mọi công đoạn phía sau phải làm lại: xoá bản ghi và các kết quả đã lưu của chúng
    (lời gốc, bản dịch). Trả danh sách mã đã xoá. Việc chạy lại do quy trình (chạy tay hay theo lịch) tự nhặt."""
    if key not in BY_KEY:
        raise KeyError(f"Công đoạn không có trong quy trình chuẩn: {key}")
    dropped = descendants(key)
    if "transcript" in dropped:
        lib.clear_cues(item_id, ca_ban_tho=True)          # làm lại hẳn từ bước Lời gốc: bỏ cả chữ OCR thô, đọc lại từ hình (khác "Đặt lại" ở tab Quy trình: giữ lời gốc)
        lib.clear_checkpoint(item_id, "meta_nghe")        # và câu trả lời Meta AI còn dở của lần bị cắt ngang (`phu_de_meta.DIEM_DUNG`): người dùng muốn nghe lại thật
    if "gender" in dropped:
        lib.clear_gender(item_id)
        lib.clear_speakers(item_id)
    if "translate" in dropped:
        lib.clear_translations(item_id)
    if "voice" in dropped:
        # Thư mục `.voice` còn giữ kết quả của việc KHÔNG phụ thuộc bước đang làm lại (15/11/2026): ảnh bìa mới (chỉ cần video gốc và tên) luôn giữ; nhãn
        # cảm xúc (chỉ cần lời gốc) và giọng đọc từng dòng (khoá = giọng + chữ của dòng) giữ khi Lồng tiếng bị KÉO THEO vì làm lại Dịch / Nhận dạng giọng:
        # dòng có chữ không đổi thì không đọc lại, nhãn không phải nhờ DeepSeek gắn lại. Làm lại chính Lời gốc hay Lồng tiếng thì bỏ cả hai.
        giu = list(lib.GIU_ANH_BIA_MOI)
        if key not in ("transcript", "voice"):
            giu += list(lib.GIU_KHI_LAM_LAI_TRUOC_GIONG)
        lib.clear_voice(item_id, giu=tuple(giu))
    elif "render" in dropped:
        lib.clear_render(item_id)
    elif "edit" in dropped:
        lib.clear_render(item_id, ("edit",))
    if key == "meta":
        lib.clear_meta_vi(item_id)                      # bấm làm lại bước này: AI viết tên / mô tả mới (không dùng lại bản đã lưu)
    if key == "newcover":
        lib.clear_anh_bia_moi(item_id)                  # bấm làm lại đúng bước này: tạo ảnh mới bằng AI (các bước khác không bao giờ xoá ảnh này)
    if key == "cover":
        lib.xoa_thumb_vi(item_id)                       # như vậy với ảnh bìa tiếng Việt (nằm ở video gốc; thành phẩm có bản chép riêng)
    record(item_id, {k: None for k in dropped})
    return dropped
