"""Kết quả đã lưu của từng công đoạn trong quy trình chuẩn, để xem ngay ở "Các bước xử lý" mà không phải chạy lại.

Mỗi công đoạn trả một dict có `kind` để giao diện biết cách hiện: `cues` (lời gốc), `translation` (bản dịch theo ngôn ngữ), `audio` (nghe từng
bản tiếng), `video` (xem video), `image`, `info` (bảng nhãn/giá trị) hoặc `empty` (chưa có gì lưu). Chỉ đọc những thứ đã nằm cạnh video trong Kho
hoặc trong tác vụ lồng tiếng hiện tại của mục; không chạy gì và không nhận đường dẫn từ ngoài (mọi file đi qua mã mục Kho).
"""

from backend.giong_noi.services.long_tieng import DUB_LANGS
from backend.shared.tac_vu.co_so_tac_vu import _cac_tac_vu
from backend.kho_video.services import kho as lib
from pathlib import Path

BY_SOURCE = {"asr": "nhận dạng giọng nói", "meta": "Meta AI nghe video", "subtitles": "phụ đề của nền tảng", "moc:meta": "mốc phụ đề in trên hình, Meta AI điền chữ",
             "moc:ocr": "mốc phụ đề in trên hình, máy đọc chữ"}
PUBLISH_TEXT = {"sent": "Chờ duyệt ở Studio", "partial": "Đã đăng một phần", "published": "Đã đăng đủ", "error": "Gửi lỗi"}


def _empty(message: str) -> dict:
    return {"kind": "empty", "message": message}


def _lang_name(code: str) -> str:
    return (DUB_LANGS.get(code) or ("", "", "", code))[3]


def _job_of(item: dict) -> dict | None:
    """Tác vụ lồng tiếng hiện tại của mục (dấu `flow`), nếu còn trong bộ nhớ."""
    jid = (item.get("flow") or {}).get("job_id")
    job = _cac_tac_vu.get(jid) if jid else None
    return job if job and job.get("kind") == "dub" else None


def _job_file(item: dict, key: str) -> str | None:
    """Đường dẫn tải file `key` của tác vụ lồng tiếng hiện tại nếu file còn trên đĩa."""
    job = _job_of(item)
    f = ((job or {}).get("files") or {}).get(key)
    return f"/api/dub/jobs/{job['id']}/files/{key}" if f and Path(f[0]).is_file() else None


def _transcript(item: dict) -> dict:
    saved = lib.get_cues(item["id"])
    tho = False
    if not saved:
        saved = lib.get_cues_tho(item["id"])          # chưa có bản dùng được (hiệu đính chưa xong hoặc đã bị xoá) nhưng đã có chữ đọc thô từ hình: cho xem
        tho = bool(saved)
    if not saved:
        return _empty("Chưa có lời gốc được lưu cho video này.")
    lang, cues = saved
    by = (lib.cues_tho_by(item["id"]) if tho else lib.cues_by(item["id"])) or ""
    nguon = BY_SOURCE.get(by) or BY_SOURCE.get(by.split(":")[0], "chữ in trên hình" if by.startswith("ocr") else by)
    return {"kind": "cues", "lang": lang, "lang_name": _lang_name(lang) if lang else "", "by": nguon + (" (chưa hiệu đính)" if tho else ""), "cues": cues}


def _gender(item: dict) -> dict:
    info = lib.get_gender_info(item["id"])
    g, sp = info["gender"], info["speakers"]
    if not g and not sp:
        return _empty("Chưa có kết quả nhận dạng giọng nam/nữ.")
    rows = []
    if g:
        name = {"Female": "Nữ", "Male": "Nam"}.get(g.get("gender"), "Không chắc")
        rows += [["Giọng chủ đạo", name + ("" if g.get("sure") else " (chưa chắc)")],
                 ["Cao độ trung vị", f"{g['f0']} Hz" if g.get("f0") else "—"], ["Số khung có thanh", str(g.get("frames") or 0)]]
    if sp:
        counts = sp.get("counts") or {}
        rows += [["Tách giọng theo từng người nói", "Có" if sp.get("split") else "Không (cả video một giọng)"],
                 ["Số dòng giọng nữ / nam", f"{counts.get('Female', 0)} / {counts.get('Male', 0)}"]]
    return {"kind": "info", "rows": rows}


def _translate(item: dict) -> dict:
    texts = lib.list_translations(item["id"])
    if not texts:
        return _empty("Chưa có bản dịch được lưu (chỉ lưu khi dịch được mọi dòng).")
    saved = lib.get_cues(item["id"])
    return {"kind": "translation", "source": saved[1] if saved else [],
            "langs": [{"code": c, "name": _lang_name(c), "texts": t} for c, t in texts.items()]}


def _voice(item: dict) -> dict:
    langs = lib.list_voice_langs(item["id"])
    if not langs:
        return _empty("Chưa có bản tiếng nào được lưu.")
    return {"kind": "audio", "tracks": [{"code": c, "name": _lang_name(c), "url": f"/api/library/{item['id']}/voice/{c}"} for c in langs]}


def _video(item: dict, kind: str, job_key: str, label: str) -> dict:
    if lib.get_render(item["id"], kind) is not None:
        return {"kind": "video", "title": label, "url": f"/api/library/{item['id']}/render/{kind}"}
    url = _job_file(item, job_key)
    if url:
        return {"kind": "video", "title": label, "url": url}
    prod = (item.get("edit") or {}).get("product_id") if kind == "edit" else None
    if prod and lib.get_item(prod):
        return {"kind": "video", "title": label + " (bản đã lưu vào Kho)", "url": f"/api/library/{prod}/file"}
    return _empty(f"Chưa có {label.lower()} được lưu: sẽ có sau lần chạy tới của bước này.")


def _qc(item: dict) -> dict:
    job = _job_of(item)
    res = (job or {}).get("result") or {}
    qc = res.get("qc")
    if not qc:
        return _empty("Không còn số đo kiểm tra (tác vụ đã bị dọn). Chạy lại bước này để đo lại.")
    rows = [["Thời lượng thành phẩm", f"{qc.get('duration')} giây"]]
    if qc.get("width") and qc.get("height"):
        rows.append(["Độ phân giải thành phẩm", f"{qc['width']}×{qc['height']} ({min(qc['width'], qc['height'])}p)"])
    if qc.get("expected"):
        rows.append(["Thời lượng dự kiến", f"{qc['expected']} giây"])
    rows.append(["Âm lượng lớn nhất", f"{qc['max_volume']} dB" if qc.get("max_volume") is not None else "—"])
    rows += [["Cảnh báo", w] for w in (res.get("warnings") or [])]
    return {"kind": "info", "rows": rows}


def _cover(item: dict) -> dict:
    if not lib.public_item(item).get("has_thumb_vi"):
        return _empty("Chưa tạo ảnh bìa tiếng Việt cho video này.")
    return {"kind": "image", "url": f"/api/library/{item['id']}/thumb?lang=vi"}


def _publish(item: dict) -> dict:
    rows = []
    for p in lib.list_items():
        if (p.get("product") or {}).get("source_id") != item["id"]:
            continue
        pub = lib.public_item(p).get("publish")
        if pub:
            rows.append([p.get("title") or "(thành phẩm)", PUBLISH_TEXT.get(pub.get("status"), str(pub.get("status"))) +
                         (f" · {pub['page']}" if pub.get("page") else "") + (f" · {', '.join(pub['targets'])}" if pub.get("targets") else "")])
    return {"kind": "info", "rows": rows} if rows else _empty("Chưa có thành phẩm nào của video này được gửi sang Studio.")


def _san_pham_cua(item: dict) -> list:
    return [p for p in lib.list_items() if (p.get("product") or {}).get("source_id") == item["id"]]


def _meta(item: dict) -> dict:
    mv = item.get("meta_vi") if isinstance(item.get("meta_vi"), dict) else None
    if not mv:
        return _empty("Chưa có tên và mô tả đã viết lại cho video này.")
    return {"kind": "info", "rows": [["Tên gốc", item.get("title") or "—"], ["Tên đã viết lại", mv.get("title") or "—"], ["Mô tả đã viết lại", (mv.get("desc") or "—")[:600]]]}


def _product(item: dict) -> dict:
    sp = _san_pham_cua(item)
    if not sp:
        return _empty("Chưa có thành phẩm nào của video này trong Kho.")
    pub = lib.public_item(sp[0])
    return {"kind": "video", "title": pub.get("title") or "Thành phẩm", "url": f"/api/library/{sp[0]['id']}/file"}


def _newcover(item: dict) -> dict:
    for p in _san_pham_cua(item):
        if lib.public_item(p).get("has_thumb_vi"):
            return {"kind": "image", "url": f"/api/library/{p['id']}/thumb?lang=vi"}
    return _empty("Chưa có ảnh bìa mới của thành phẩm.")


def _download(item: dict) -> dict:
    return {"kind": "video", "title": "Video đã tải về Kho", "url": f"/api/library/{item['id']}/file"}


def _video_dung(item: dict) -> dict:
    """Video đã dựng. Khi chỉnh sửa tự động được gộp vào lần mã hoá của bước dựng thì không có bản dựng riêng: hiện bản đã gộp (đã chỉnh sửa)."""
    kq = _video(item, "dub", "video", "Video đã dựng")
    if kq.get("kind") != "video" and lib.get_render(item["id"], "edit") is not None:
        return {"kind": "video", "title": "Video đã dựng (đã gộp chỉnh sửa tự động)", "url": f"/api/library/{item['id']}/render/edit"}
    return kq


VIEWERS = {
    "download": _download, "transcript": _transcript, "gender": _gender, "translate": _translate, "voice": _voice,
    "render": _video_dung, "edit": lambda i: _video(i, "edit", "video-edited", "Bản chỉnh sửa"),
    "qc": _qc, "cover": _cover, "publish": _publish, "meta": _meta, "product": _product, "newcover": _newcover,
}


def stage_result(item_id: str, key: str) -> dict | None:
    """Kết quả đã lưu của công đoạn `key` của một mục Kho; None nếu không có mục."""
    item = lib.get_item(item_id)
    if not item:
        return None
    fn = VIEWERS.get(key)
    return fn(item) if fn else _empty("Bước này không có kết quả để xem.")
