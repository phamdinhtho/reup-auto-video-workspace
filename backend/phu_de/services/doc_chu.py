"""OCR phụ đề cứng: lấy chữ in sẵn trên hình thành các dòng phụ đề có mốc thời gian, bằng DeepSeek (không chạy mô hình tại máy).

Cách làm (xem docs/chua-lam.md):
1. ffmpeg lấy mẫu một khung hình mỗi OCR_STEP giây, chỉ cắt dải hình nơi phụ đề hay nằm (dưới / giữa / trên) và thu nhỏ.
2. Bỏ khung gần như trống (không có nét chữ) và khung giống hệt khung trước (cùng một câu phụ đề); chỉ gửi các khung còn lại.
3. Gửi theo lô tối đa `webchat.IMAGES_MAX` ảnh cho DeepSeek (dán ảnh vào ô chat, `webchat.ocr_images`), nhận một chuỗi cho mỗi ảnh.
4. Gộp các khung liên tiếp có chữ giống nhau thành một dòng phụ đề [bắt đầu, độ dài, chữ].
Mốc thời gian lấy từ vị trí khung, AI chỉ trả chữ. Kết quả có thể sai chữ hoặc dính chữ không phải phụ đề (tên kênh, logo) nên luôn
đi qua bước duyệt phụ đề gốc của tab Quy trình. CHỈ DeepSeek (quy ước dự án: AI ngoài ảnh bìa là DeepSeek)."""

import difflib
import hashlib
import io
import os
import re
import shutil
import subprocess
import threading

from fastapi import HTTPException

from backend.kho_video.services import kho as lib
from backend.ai.services import chat_web, grok_web, meta_web, qwen_web
from backend.phu_de.services import vi_tri_chu
from backend.shared.tac_vu.co_so_tac_vu import _kiem_tra_huy, _tac_vu_moi, _do_file, _yeu_cau_bien_tap, _chay_tien_trinh
from backend.shared.constants.cau_hinh import THU_MUC_BIEN_TAP, FFMPEG
from backend.database.luu_tru import tao_ma_moi

OCR_STEP = 1.0                 # giây giữa hai khung hình lấy mẫu (video dài thì tự giãn ra, xem MAX_FRAMES)
MAX_FRAMES = 7200              # ~2 giờ ở 1 khung/giây (video dài hơn thì giãn bước lấy mẫu)
BAND_H = 0.30                  # chiều cao dải cắt, tính theo chiều cao khung hình
STRIP_WIDTH = 720              # bề rộng dải sau khi thu nhỏ (đủ đọc chữ, ảnh nhẹ)
STACK = 4                      # số dải xếp dọc trong một ảnh gửi đi (cuộc hỏi đọc IMAGES_MAX x STACK khung)
MAX_BATCHES = 60               # trần số lần hỏi DeepSeek cho một video (60 x 32 x 4 = 7680 khung)
SAME_DIFF = 2.5                # chênh lệch trung bình (0..255) dưới mức này thì coi là cùng một khung chữ
EMPTY_STD = 9.0                # độ lệch chuẩn độ sáng dưới mức này thì dải không có nét chữ
SIMILAR = 0.75                 # giống nhau từ mức này thì hai lần đọc là cùng một dòng phụ đề
MIN_CUE = 0.6                  # độ dài tối thiểu của một dòng phụ đề (giây)
POSITIONS = ("auto", "bottom", "middle", "top")      # auto: tự dò vị trí chữ từng khung (vi_tri_chu), không được thì dải dưới
LANG_NAMES = {"zh": "Chinese", "en": "English", "ja": "Japanese", "ko": "Korean", "vi": "Vietnamese", "th": "Thai", "ru": "Russian"}


def band_filter(position: str, step: float) -> str:
    """Bộ lọc ffmpeg: lấy khung hình mỗi `step` giây, cắt dải theo vị trí rồi thu nhỏ."""
    y = {"top": "0", "middle": f"ih*{(1 - BAND_H) / 2:.4f}"}.get(position, f"ih*{1 - BAND_H:.4f}")
    return f"fps=1/{step:g},crop=iw:ih*{BAND_H}:0:{y},scale={STRIP_WIDTH}:-2"


def extract_strips(video: str, out_dir, position: str, step: float, job: dict) -> list:
    """Các dải hình (file JPEG) theo thứ tự thời gian; khung k ứng với giây k*step."""
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", video, "-an", "-vf", band_filter(position, step),
           "-q:v", "4", str(out_dir / "f%05d.jpg")]
    proc = _chay_tien_trinh(job, cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    err = proc.communicate()[1]
    job.pop("proc", None)
    _kiem_tra_huy(job)
    if proc.returncode != 0:
        raise RuntimeError("Không lấy được khung hình từ video: " + (err or "")[-200:])
    return sorted(out_dir.glob("f*.jpg"))


def plan_frames(paths: list) -> tuple:
    """(rep, unique): rep[i] = chỉ số khung đại diện cho khung i (khung i giống khung trước thì dùng chung), hoặc None nếu
    dải không có nét chữ; unique = các chỉ số khung thật sự cần đọc, theo thứ tự."""
    from PIL import Image, ImageChops, ImageStat
    rep, unique, prev_small, prev_idx = [], [], None, None
    for i, p in enumerate(paths):
        if p is None:                                           # khung không có dải chữ (đã dò trước)
            rep.append(None)
            prev_small = prev_idx = None
            continue
        with Image.open(p) as im:
            small = im.convert("L").resize((64, 16))
        if ImageStat.Stat(small).stddev[0] < EMPTY_STD:
            rep.append(None)
            prev_small = prev_idx = None
            continue
        if prev_small is not None and ImageStat.Stat(ImageChops.difference(small, prev_small)).mean[0] < SAME_DIFF:
            rep.append(prev_idx)
            continue
        rep.append(i)
        unique.append(i)
        prev_small, prev_idx = small, i
    return rep, unique


def _clean(text: str) -> str:
    """Một dòng phụ đề: các dòng chữ trên hình nối bằng khoảng trắng, bỏ khoảng trắng thừa."""
    return re.sub(r"\s+", " ", (text or "").replace(" / ", " ")).strip()


def build_cues(texts: list, step: float) -> list:
    """Gộp các khung liên tiếp có chữ giống nhau thành [bắt đầu, độ dài, chữ]. `texts[k]` là chữ của khung k (rỗng = không có)."""
    cues, cur = [], None            # cur = {"start", "last", "variants": [chữ...]}

    def close():
        nonlocal cur
        if cur:
            best = max(set(cur["variants"]), key=lambda t: (cur["variants"].count(t), len(t)))
            cues.append([cur["start"], cur["last"] + step - cur["start"], best])
            cur = None
    for k, raw in enumerate(texts):
        t = _clean(raw)
        if not t or not re.search(r"\w", t):
            close()
            continue
        if cur and difflib.SequenceMatcher(None, cur["variants"][-1], t).ratio() >= SIMILAR:
            cur["last"] = k * step
            cur["variants"].append(t)
        else:
            close()
            cur = {"start": k * step, "last": k * step, "variants": [t]}
    close()
    out = []
    for i, (start, dur, text) in enumerate(cues):
        nxt = cues[i + 1][0] if i + 1 < len(cues) else None
        if nxt is not None:
            dur = min(dur, max(0.0, nxt - start))                 # không chồng sang dòng sau
        out.append([round(start, 3), round(max(MIN_CUE, dur), 3), text])
    return out


GUTTER = 72                    # bề rộng cột đen bên trái mỗi dải, nơi in số thứ tự dải
READ_ATTEMPTS = 3              # số lần thử cho MỖI lần hỏi (tính cả lần đầu); lần cuối mở phiên mới và chia lần hỏi làm đôi (ít ảnh hơn)
READ_ATTEMPTS_CO_META = 2      # DeepSeek còn nơi khác phía sau (Meta AI): chỉ thử chừng này lần (lần cuối mở phiên mới và chia đôi) rồi chuyển sang nơi đó
READ_ATTEMPTS_GROK = 2         # Grok còn nơi khác phía sau (DeepSeek): chỉ thử chừng này lần rồi chuyển sang nơi đó (Grok không chia đôi lần hỏi: nhận tới 100 ảnh)
THAY_NOI_SAU = 2               # một nơi hỏng hẳn chừng này lần hỏi mà nơi sau đọc được: các lần hỏi còn lại của video bỏ qua nơi đó, khỏi chờ nó hỏng lại từng lần
META_THAY_SAU = THAY_NOI_SAU   # (tên cũ)
OCR_GROK_UU_TIEN = os.environ.get("OCR_GROK", "1") != "0"        # GROK là nơi CHÍNH đọc chữ khi đã đăng nhập (người dùng 12/11/2026), DeepSeek phụ; OCR_GROK=0 để tắt
OCR_QWEN_THAY_GROK = os.environ.get("OCR_QWEN", "1") != "0"     # QWEN đọc chữ THAY Grok khi Grok hết lượt (người dùng 13/11/2026), đứng ngay sau Grok, trước DeepSeek; cần Qwen đã đăng nhập; OCR_QWEN=0 để tắt
OCR_META_DU_PHONG = os.environ.get("OCR_META", "0") == "1"      # TUỲ CHỌN, TẮT mặc định (người dùng 12/11/2026: Meta AI quá chậm, đo 38 đến 273 giây cho 10 ảnh): OCR_META=1 thì thêm Meta AI làm nơi cuối (cần đã đăng nhập)
READ_FAILS_MAX = 2             # số lần hỏi hỏng (đã thử hết READ_ATTEMPTS) LIÊN TIẾP thì dừng cả việc đọc (hết lượt hoặc đứt phiên)
READ_FAILS_SHARE = 1 / 3       # tỉ lệ lần hỏi hỏng cả việc vượt mức này thì coi kết quả không dùng được


def _number_font():
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=34)
    except TypeError:                                                 # Pillow cũ chưa có tham số cỡ chữ
        return ImageFont.load_default()


REPEAT_MIN = 6                 # một dòng chữ có mặt ở ít nhất bằng này số khung...
REPEAT_SHARE = 0.4             # ...và ở ít nhất tỉ lệ này các khung có chữ thì là watermark/tên kênh/logo, không phải lời thoại


def strip_repeated(texts: list) -> list:
    """Bỏ khỏi chữ của từng khung các dòng lặp ở phần lớn khung (watermark, tên kênh, logo, tên người đăng): lời thoại đổi theo
    từng câu, còn chữ dán cố định thì khung nào cũng có. Dòng là các đoạn nối bằng " / " trong kết quả của DeepSeek. Ít khung
    có chữ thì không đủ căn cứ, giữ nguyên."""
    def norm(s: str) -> str:
        return re.sub(r"\W+", "", s).lower()
    lines = [[ln for ln in (t or "").split(" / ") if norm(ln)] for t in texts]
    framed = sum(1 for ls in lines if ls)
    if framed < REPEAT_MIN:
        return texts
    seen: dict = {}
    for ls in lines:
        for k in {norm(ln) for ln in ls}:
            seen[k] = seen.get(k, 0) + 1
    drop = {k for k, c in seen.items() if c >= REPEAT_MIN and c >= REPEAT_SHARE * framed}
    if not drop:
        return texts
    return [" / ".join(ln for ln in ls if norm(ln) not in drop) for ls in lines]


def stack_strips(strips: list, first: int = 1) -> bytes:
    """Xếp dọc nhiều dải (byte JPEG) thành một ảnh, cách nhau bằng đường kẻ đỏ để AI tách được từng dải. Mỗi dải có cột đen bên
    trái ghi số thứ tự (từ `first`): AI báo chữ theo SỐ DẢI nên không phải đếm vị trí, không thể lệch."""
    from PIL import Image, ImageDraw
    ims = [Image.open(io.BytesIO(b)).convert("RGB") for b in strips]
    width = max(i.width for i in ims) + GUTTER
    gap = 6
    out = Image.new("RGB", (width, sum(i.height for i in ims) + gap * (len(ims) - 1)), (255, 0, 0))
    draw, font, y = ImageDraw.Draw(out), _number_font(), 0
    for k, i in enumerate(ims):
        draw.rectangle([0, y, GUTTER - 1, y + i.height - 1], fill=(0, 0, 0))
        draw.text((GUTTER // 2, y + i.height // 2), str(first + k), fill=(255, 255, 255), font=font, anchor="mm")
        out.paste(i, (GUTTER, y))
        y += i.height + gap
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _ask_stacks(group: list, names: str, ask=None) -> list:
    """Hỏi DeepSeek chữ của các dải trong `group` (mỗi phần tử là các dải của một ảnh); số dải đánh liên tục từ 1 trong lần hỏi này.
    `ask(ảnh, tên ngôn ngữ, số dải mỗi ảnh)` thay DeepSeek bằng nơi khác (Meta AI dự phòng); không truyền thì `chat_web.ocr_images` (tra lúc gọi)."""
    counts = [len(s) for s in group]
    images = [stack_strips(s, 1 + sum(counts[:j])) for j, s in enumerate(group)]
    return (ask or chat_web.ocr_images)(images, names, counts)


def _meta_san_sang() -> bool:
    """Có dùng Meta AI làm dự phòng cuối không: bật tuỳ chọn (`OCR_META=1`) và Meta AI đã đăng nhập. Tra lúc gọi để test chặn được."""
    return OCR_META_DU_PHONG and meta_web.da_dang_nhap()


def _grok_san_sang() -> bool:
    """Có dùng Grok làm nơi CHÍNH đọc chữ không: bật (`OCR_GROK=0` để tắt) và Grok đã đăng nhập. Tra lúc gọi để test chặn được."""
    return OCR_GROK_UU_TIEN and grok_web.da_dang_nhap() and not grok_web.dang_het_luot()    # Grok vừa hết lượt thì nghỉ một lúc, Qwen đọc thay (xem `grok_web.dang_het_luot`)


def _qwen_san_sang() -> bool:
    """Có dùng Qwen đọc chữ (thay Grok khi Grok hết lượt) không: bật (`OCR_QWEN=0` để tắt), Qwen đã đăng nhập và không đang nghỉ vì hết lượt. Tra lúc gọi để test chặn được."""
    return OCR_QWEN_THAY_GROK and qwen_web.san_sang()


def co_the_doc_chu() -> bool:
    """Đọc chữ trên hình dùng được không: có DeepSeek (đã bật) hoặc Grok (đã đăng nhập). Nơi quyết định có chạy bước đọc chữ ở quy trình."""
    return chat_web.enabled() or _grok_san_sang() or _qwen_san_sang()


def _hoi_theo_khuc(group: list, names: str, hoi, toi_da: int) -> list:
    """Hỏi `hoi` (ảnh, tên ngôn ngữ, số dải mỗi ảnh) cho `group` nhưng không quá `toi_da` ảnh mỗi tin: nhiều hơn thì chia thành nhiều tin liên tiếp, mỗi tin đánh số dải lại từ 1."""
    out: list = []
    for i in range(0, len(group), toi_da):
        out += _ask_stacks(group[i:i + toi_da], names, ask=hoi)
    return out


def _nha_cung_cap(job: dict) -> list:
    """Các nơi đọc chữ theo thứ tự thử: GROK (chính, tin tới 100 ảnh) → QWEN (thay Grok khi Grok hết lượt, tin tới `qwen_web.OCR_IMAGES_MAX` ảnh) → DEEPSEEK (phụ, tin tới `chat_web.IMAGES_MAX` ảnh) → META AI (tuỳ chọn, tin tới 10 ảnh).
    Mỗi phần tử: {ten, toi_da (ảnh mỗi tin), hoi (hàm hỏi, None = `chat_web.ocr_images` tra lúc gọi), loi (loại lỗi bắt để chuyển nơi khác), chia_doi (lượt thử cuối có chia đôi lần
    hỏi không), so_lan_khong_cuoi / so_lan_cuoi (số lượt thử khi còn nơi khác phía sau / khi là nơi cuối), hong (số lần hỏi hỏng hẳn)}. DeepSeek bị tắt mà Grok sẵn sàng thì bỏ DeepSeek;
    không còn nơi nào thì vẫn trả DeepSeek (cách làm cũ: báo lỗi của nó)."""
    huy = lambda: _kiem_tra_huy(job)                                  # noqa: E731
    ds = {"ten": "DeepSeek", "toi_da": chat_web.IMAGES_MAX, "hoi": None, "loi": (chat_web.WebChatError,), "chia_doi": True,
          "so_lan_khong_cuoi": READ_ATTEMPTS_CO_META, "so_lan_cuoi": READ_ATTEMPTS, "hong": 0, "doc": "read_deepseek"}
    ds_bat = chat_web.enabled()
    ds_co = [] if ((_grok_san_sang() or _qwen_san_sang()) and not ds_bat) else [ds]
    grok = [{"ten": "Grok", "toi_da": grok_web.OCR_IMAGES_MAX, "loi": (grok_web.GrokWebError,), "chia_doi": False, "so_lan_khong_cuoi": READ_ATTEMPTS_GROK,
             "so_lan_cuoi": READ_ATTEMPTS, "hong": 0, "doc": "read_grok",
             "hoi": lambda images, nm, counts: grok_web.ocr_images(images, nm, counts, kiem_tra_huy=huy)}] if _grok_san_sang() else []
    qwen = [{"ten": "Qwen", "toi_da": qwen_web.OCR_IMAGES_MAX, "loi": (qwen_web.QwenWebError,), "chia_doi": False, "so_lan_khong_cuoi": READ_ATTEMPTS_GROK,
             "so_lan_cuoi": READ_ATTEMPTS, "hong": 0, "doc": "read_qwen",
             "hoi": lambda images, nm, counts: qwen_web.ocr_images(images, nm, counts, kiem_tra_huy=huy)}] if _qwen_san_sang() else []
    meta = [{"ten": "Meta AI", "toi_da": meta_web.OCR_IMAGES_MAX, "loi": (meta_web.MetaWebError,), "chia_doi": False, "so_lan_khong_cuoi": 1, "so_lan_cuoi": 1,
             "hong": 0, "doc": "read_meta",
             "hoi": lambda images, nm, counts: meta_web.ocr_images(images, nm, counts, kiem_tra_huy=huy)}] if _meta_san_sang() else []
    return grok + qwen + ds_co + meta


def _ma_lan_hoi(group: list, names: str) -> str:
    """Mã nhận ra MỘT lần hỏi DeepSeek từ chính các ảnh nó gửi (và ngôn ngữ chữ): cùng ảnh thì cùng mã, nên kết quả đã đọc dùng lại được ở lần chạy sau."""
    h = hashlib.sha1(names.encode("utf-8"))
    for stack in group:
        for strip in stack:
            h.update(hashlib.sha1(strip).digest())
    return h.hexdigest()


def _read_batches(strips: list, lang: str | None, job: dict, lo: float, hi: float, nho: dict | None = None) -> list:
    """Chữ của từng dải (cùng thứ tự). Mỗi STACK dải xếp dọc thành một ảnh (có đánh số dải), mỗi lần hỏi DeepSeek đính tối đa
    IMAGES_MAX ảnh; lần hỏi lỗi (sai định dạng, ảnh tải lên lỗi) thì thử lại tự động, tối đa READ_ATTEMPTS lần, lần cuối mở cửa sổ
    mới và chia lần hỏi làm đôi (ít ảnh hơn mỗi lần gửi). Vẫn hỏng thì phần đó để trống và đọc tiếp (một câu trả lời lệch không
    được huỷ cả video dài); số lần hỏi hỏng ghi vào job["read_failed"]. Hỏng liên tiếp READ_FAILS_MAX lần hoặc hỏng quá
    READ_FAILS_SHARE tổng số lần hỏi thì dừng với lỗi.
    `nho` = {"doc": () -> {mã lần hỏi: chữ từng dải}, "ghi": (dict) -> None}: LÀM ĐẾN ĐÂU LƯU ĐẾN ĐÓ. Lần hỏi nào đã đọc xong (cùng ảnh) thì dùng lại, không hỏi
    DeepSeek lần nữa; mỗi lần hỏi thành công được lưu ngay (lần hỏi hỏng thì không lưu, lần sau thử lại đúng phần đó).
    DỰ PHÒNG META AI (người dùng yêu cầu 12/11/2026: "lỗi thì chuyển sang gửi qua Meta AI"): khi Meta AI đã đăng nhập (`_meta_san_sang`), DeepSeek chỉ thử `READ_ATTEMPTS_CO_META` lần
    (lần cuối vẫn mở cửa sổ mới và chia đôi) rồi lần hỏi đó đi qua Meta AI; sau `META_THAY_SAU` lần hỏi DeepSeek hỏng mà Meta AI đọc được thì các lần hỏi còn lại của video dùng thẳng
    Meta AI (khỏi chờ DeepSeek hỏng lại từng lần). Số lần hỏi đã đi qua Meta AI ghi vào job["read_meta"]."""
    names = LANG_NAMES.get((lang or "").split("-")[0], "any-language")
    stacks = [strips[i:i + STACK] for i in range(0, len(strips), STACK)]
    out = []
    ncc = _nha_cung_cap(job)                          # các nơi đọc chữ theo thứ tự thử (xem `_nha_cung_cap`)
    n = ncc[0]["toi_da"] if ncc else chat_web.IMAGES_MAX   # số ảnh mỗi lần hỏi theo nơi ĐẦU TIÊN (Grok nhận tới 100 ảnh nên ít lần hỏi hơn)
    total = max(1, -(-len(stacks) // n))
    failed = streak = 0
    job["read_failed"] = 0
    for p in ncc:
        job[p["doc"]] = 0                             # số lần hỏi mỗi nơi đã đọc được (read_grok, read_deepseek, read_meta)
    da_doc: dict = {}
    if nho is not None:
        try:
            da_doc = dict(nho["doc"]() or {})
        except Exception:
            da_doc = {}
    bo: set = set()                                   # tên các nơi đã hỏng đủ nhiều: các lần hỏi còn lại của video không hỏi nữa
    for b in range(0, len(stacks), n):
        _kiem_tra_huy(job)
        group = stacks[b:b + n]
        k = b // n + 1
        size = sum(len(s) for s in group)
        ma = _ma_lan_hoi(group, names) if nho is not None else None
        cu = da_doc.get(ma) if ma else None
        if isinstance(cu, list) and len(cu) == size and all(isinstance(t, str) for t in cu):
            job["stage"] = f"Dùng lại chữ đã đọc ở lần chạy trước (lần {k}/{total})..."
            out += cu
            job["percent"] = lo + (hi - lo) * k / total
            continue
        part, last_error, da_hong = None, None, []
        con_lai = [p for p in ncc if p["ten"] not in bo]
        for vi_tri, p in enumerate(con_lai):
            truoc = f"{da_hong[-1]} lỗi, đang gửi qua " if da_hong else "Đang đọc chữ trên hình bằng "
            job["stage"] = f"{truoc}{p['ten']} (lần {k}/{total})..."
            la_cuoi = vi_tri == len(con_lai) - 1
            so_lan = p["so_lan_cuoi"] if la_cuoi else p["so_lan_khong_cuoi"]
            for attempt in range(1, so_lan + 1):
                _kiem_tra_huy(job)
                chot = attempt == so_lan and attempt > 1
                if chot and p["chia_doi"]:
                    chat_web.reset_session()          # lần cuối: mở cửa sổ mới phòng trang chat bị kẹt (mỗi lần hỏi vốn đã là cuộc trò chuyện mới)
                try:
                    if chot and p["chia_doi"] and len(group) > 1:    # ...và gửi ít ảnh hơn: DeepSeek từng từ chối khi đính quá nhiều ảnh một lượt
                        half = len(group) // 2
                        part = _hoi_theo_khuc(group[:half], names, p["hoi"], p["toi_da"]) + _hoi_theo_khuc(group[half:], names, p["hoi"], p["toi_da"])
                    else:
                        part = _hoi_theo_khuc(group, names, p["hoi"], p["toi_da"])
                    break
                except p["loi"] as e:
                    if job.get("cancel"):
                        raise
                    last_error = e
                    if getattr(e, "het_luot", False) or getattr(e, "tam_nghi", False):     # hết lượt / đang nghỉ gửi file: thử lại cũng vô ích, chuyển ngay sang nơi sau
                        ly_do = "báo hết lượt" if getattr(e, "het_luot", False) else "đang nghỉ gửi file (tải lên bị từ chối)"
                        job["stage"] = f"{p['ten']} {ly_do}, chuyển sang nơi đọc khác (lần hỏi {k}/{total})..."
                        break
                    job["stage"] = f"{p['ten']} trả lỗi, đang thử lại ({attempt}/{so_lan}) lần hỏi {k}/{total}..."
            if part is not None:
                job[p["doc"]] += 1
                for q in con_lai[:vi_tri]:            # nơi đứng trước hỏng hẳn mà nơi này đọc được: hỏng đủ lần thì các lần hỏi sau bỏ qua nó, khỏi chờ nó hỏng lại
                    q["hong"] += 1
                    if q["hong"] >= THAY_NOI_SAU:
                        bo.add(q["ten"])
                break
            da_hong.append(p["ten"])
        if part is None:
            failed += 1
            streak += 1
            job["read_failed"] = failed
            if streak >= READ_FAILS_MAX and last_error is not None:
                raise last_error
            part = [""] * size
        else:
            streak = 0
            if ma:
                da_doc[ma] = list(part)
                try:
                    nho["ghi"](dict(da_doc))                    # xong một lần hỏi là lưu ngay
                except Exception:
                    pass                                         # chỉ để khỏi mất việc: lỗi ghi file không được làm hỏng việc đọc chữ
        out += part
        job["percent"] = lo + (hi - lo) * k / total
    if failed and failed > total * READ_FAILS_SHARE:
        raise chat_web.WebChatError(f"{' / '.join(p['ten'] for p in ncc) or 'DeepSeek'} đọc chữ lỗi {failed}/{total} lần hỏi, kết quả thiếu quá nhiều. Hãy chạy lại sau.")
    return out


def _strips_tu_dong(video: str, info: dict, item: dict, step: float, work, job: dict) -> list | None:
    """Ảnh cắt sát dòng chữ của từng khung (danh sách đường dẫn theo khung, None = khung không có phụ đề) nhờ bộ dò vị trí chữ
    tại máy; lưu kết quả dò cạnh video để bước che phụ đề dùng lại. Trả None khi bộ dò gần như không thấy chữ nào (kiểu chữ lạ):
    người gọi quay về dải cố định."""
    job["stage"], job["percent"] = "Đang dò vị trí phụ đề trên hình...", 3.0
    duration = float(info.get("duration") or item.get("duration") or 0)
    total = int(duration / step) + 1 if duration else 0

    def progress(fraction: float) -> None:
        job["percent"] = 3.0 + 7.0 * fraction
    scan = vi_tri_chu.quet(video, int(info.get("width") or 0) or 720, int(info.get("height") or 0) or 1280, step, job, work, total, progress)
    frames = scan["khung"]
    zones = vi_tri_chu.vung_phu_de(frames)
    pick = vi_tri_chu.chon_dai(frames, zones)
    lib.save_scan(item["id"], vi_tri_chu.khoa_quet(item.get("size"), step), step, frames)
    if vi_tri_chu.do_phu(frames, pick) < vi_tri_chu.DO_PHU_TOI_THIEU:
        return None
    job["vi_tri"] = {"vung": [[round(a, 3), round(b, 3)] for a, b in zones], "khung_co_chu": sum(c is not None for c in pick), "khung": len(frames)}
    return [scan["anh"].get((i, k)) if k is not None else None for i, k in enumerate(pick)]


def run_ocr(job: dict, item: dict, position: str, lang: str | None) -> dict:
    """Chạy trọn quy trình OCR cho một mục Kho; trả {lang, cues, by, frames, requests}."""
    saved = lib.get_cues(item["id"])
    if saved and lib.cues_by(item["id"]) in ("ocr", f"ocr:{position}"):   # đã đọc chữ trên hình của video này (đúng vị trí) và đã hiệu đính hoặc được duyệt: dùng lại
        job["stage"], job["percent"] = "Dùng chữ trên hình đã đọc", 100.0
        return {"lang": saved[0] or lang, "cues": saved[1], "by": "saved", "frames": 0, "requests": 0}
    # Chưa có bản dùng được nhưng đã có bản chữ ĐỌC THÔ (OCR xong rồi hiệu đính bị cắt ngang, hoặc lời gốc bị xoá để làm lại): dùng bản thô, chỉ hiệu đính lại,
    # khỏi đọc lại hình (cả chục phút). `by` là "ocr" (không phải "saved") nên người gọi vẫn hiệu đính nó.
    tho = lib.get_cues_tho(item["id"])
    if tho and lib.cues_tho_by(item["id"]) in ("ocr", f"ocr:{position}"):
        job["stage"], job["percent"] = "Dùng chữ đã đọc từ hình (chưa hiệu đính)", 100.0
        return {"lang": tho[0] or lang, "cues": tho[1], "by": "ocr", "frames": 0, "requests": 0, "failed": 0}
    video, _ = lib.source_path(item["id"])                          # file hình (mục lưu tách hình/tiếng thì là file hình)
    info = _do_file(video)
    duration = float(info.get("duration") or item.get("duration") or 0)
    step = max(OCR_STEP, duration / MAX_FRAMES) if duration else OCR_STEP
    work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
    work.mkdir(parents=True, exist_ok=True)
    try:
        paths = None
        if position == "auto":
            paths = _strips_tu_dong(video, info, item, step, work, job)
        if paths is None:                                           # vị trí do bạn chọn, hoặc bộ dò không nhận ra chữ: dải cố định (mặc định phía dưới)
            job["stage"], job["percent"] = "Đang lấy khung hình có phụ đề...", 3.0
            paths = extract_strips(video, work, "bottom" if position == "auto" else position, step, job)
        if not paths:
            raise RuntimeError("Video không có khung hình để đọc chữ.")
        rep, unique = plan_frames(paths)
        if not unique:
            raise RuntimeError("Không thấy chữ nào trên hình ở vị trí đã chọn (thử đổi vị trí phụ đề: dưới, giữa hoặc trên).")
        per_ask = chat_web.IMAGES_MAX * STACK
        if len(unique) > MAX_BATCHES * per_ask:
            raise RuntimeError(f"Video có quá nhiều khung chữ khác nhau ({len(unique)}); hãy chia video thành các phần ngắn hơn.")
        job["percent"] = 10.0
        images = [paths[i].read_bytes() for i in unique]
        # Làm đến đâu lưu đến đó: mỗi lần hỏi DeepSeek đọc xong là lưu ngay (theo mã của chính các ảnh đã gửi), nên huỷ, lỗi hay server khởi động lại giữa chừng
        # thì lần chạy sau chỉ hỏi tiếp phần chưa đọc. Chỉ dùng cho mục Kho (có chỗ để lưu); chạy với job rời thì không có.
        ma_muc = item.get("id")
        khoa = f"{item.get('size')}|{position}|{lang or ''}|{step:.3f}"
        nho = {"doc": lambda: lib.get_checkpoint(ma_muc, "ocr", khoa), "ghi": lambda d: lib.save_checkpoint(ma_muc, "ocr", khoa, d)} if ma_muc else None
        texts_unique = strip_repeated(_read_batches(images, lang, job, 10.0, 95.0, **({"nho": nho} if nho else {})))
        by_idx = dict(zip(unique, texts_unique))
        per_frame = [by_idx.get(r, "") if r is not None else "" for r in rep]
        cues = build_cues(per_frame, step)
        if not cues:
            raise RuntimeError("DeepSeek không đọc được chữ nào trên hình.")
        failed = int(job.get("read_failed") or 0)
        if not failed:      # đọc thiếu thì KHÔNG lưu như bản đầy đủ (lần sau dùng lại sẽ mất đoạn đó); hiệu đính/duyệt xong thì bước xử lý mới lưu bản dùng được
            # Lưu bản THÔ riêng (không ghi vào `.cues.json`): hiệu đính sau đó ghi đè lời gốc dùng được, và nếu hiệu đính bị cắt ngang thì bản thô nằm ở `.cues.json`
            # sẽ bị coi là đã hiệu đính. Giữ riêng thì chạy lại chỉ cần hiệu đính, không đọc lại hình.
            lib.save_cues_tho(item["id"], lang, cues, by=f"ocr:{position}")
            lib.clear_checkpoint(item["id"], "ocr")                       # đã đủ: các lần hỏi lẻ hết cần (đọc thiếu thì giữ lại để lần sau chỉ hỏi lại phần hỏng)
        return {"lang": lang, "cues": cues, "by": "ocr", "frames": len(unique), "requests": -(-len(unique) // per_ask), "failed": failed}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _run_job(job: dict, item: dict, position: str, lang: str | None) -> None:
    try:
        job["status"] = "running"
        res = run_ocr(job, item, position, lang)
        job.update(status="done", percent=100.0, stage="Hoàn tất", result=res)
    except chat_web.WebChatError as e:
        job.update(status="error", error=str(e)[:300])
    except Exception as e:
        job.update(status="error", error=(str(e) or "Lỗi không rõ")[:300])


def start_ocr_job(item_id: str, position: str = "bottom", lang: str | None = None) -> dict:
    """Tác vụ đọc chữ in trên hình của một mục Kho (tiến độ và huỷ qua /api/edit/jobs/{id}); kết quả {lang, cues, by}."""
    lib.require_library()
    _yeu_cau_bien_tap()
    if not co_the_doc_chu():
        raise HTTPException(409, "Đọc chữ trên hình dùng Grok (chính) hoặc DeepSeek: hãy đăng nhập Grok, hoặc đăng nhập và bật DeepSeek, ở trang AI dịch trước.")
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong kho, hãy chọn lại.")
    lib.source_path(item_id)                                         # 404 sớm nếu file đã mất
    if position not in POSITIONS:
        position = "bottom"
    job = _tac_vu_moi("stt", item.get("title") or "")
    threading.Thread(target=_run_job, args=(job, item, position, lang), daemon=True, name=f"clipnest-ocr-{job['id']}").start()
    return {"id": job["id"]}
