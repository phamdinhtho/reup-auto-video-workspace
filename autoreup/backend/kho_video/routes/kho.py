"""/api/library: kho lưu file video thật trên máy chạy ClipNest (xem kho_video/services/kho.py)"""

import re
import shutil
import time
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request as HTTPRequest
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse

from backend.shared.constants.cau_hinh import THU_MUC_GOC
from backend.kho_video.models.kho import LibraryBatch, LibraryChiaDai, LibraryCheck, LibraryCues, LibraryCleanup, LibraryCleanupCompleted, LibraryExclude, LibraryCrawl, LibraryEstimate, LibraryJoin, LibraryNewCover, LibraryOcr, LibraryProcess, LibraryParams, LibrarySave, LibrarySplit, LibrarySrcLang, LibraryTieuDe, LibraryTrackRegions, LibraryTranscript, LibraryTrim, LibraryWorkflow, LibraryXoaFile, LibraryXoaFileSot
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.kho_video.services import chuoi_phan, don_kho, don_rac, link_kho
from backend.he_thong.services import uoc_tinh
from backend.kho_video.services import kho as lib
from backend.kho_video.services import trang_kho
from backend.kho_video.services import crawl_kenh as crawl
from backend.kho_video.services import luu_vao_kho as save
from backend.kho_video.services import tai_len_kho
from backend.dung_video.services import cong_cu_media
from backend.phu_de.services import doc_chu
from backend.dung_video.services import anh_bia_moi, chia_video_dai, quy_trinh_chuan, xem_ket_qua_buoc
from backend.ai.services import anh_bia_viet
from backend.tu_dong_hoa.services import dang_trinh_duyet, kiem_bai_dang, quy_trinh
from backend.kho_video.services import ban_xem_h264 as ban_xem
from backend.tai_ve.services.nen_tang import nhan_dien_nen_tang
from backend.kho_video.services.kenh import PROFILE_LIST_UNSUPPORTED, _load_profiles


router = APIRouter()


def _dir_label() -> str:
    try:
        return str(lib.LIBRARY_DIR.relative_to(THU_MUC_GOC))
    except ValueError:
        return str(lib.LIBRARY_DIR)


def _ca_kho() -> dict:
    items = [lib.public_item(i) for i in lib.list_items()]
    return {"items": items, "count": len(items), "bytes": sum(i["size"] for i in items)}


def _o_trong() -> int | None:
    """Số byte còn trống của ổ chứa Kho (trang Kho cảnh báo khi thấp, 26/11/2026); không đọc được thì None."""
    duong = lib.LIBRARY_DIR
    while not duong.exists() and duong != duong.parent:
        duong = duong.parent
    try:
        return shutil.disk_usage(duong).free
    except OSError:
        return None


@router.get("/api/library")
async def api_library_list(tab: str | None = Query(None, pattern="^(source|product|completed|cho_don|excluded)$"),
                           q: str = Query("", max_length=200), platform: str = Query("", max_length=300),
                           channel: str = Query("", max_length=300), status: str = Query("", pattern="^(todo|active|done|error)?$"),
                           sort: str = Query("", pattern="^(added|title|duration|size|status)?$"), cleaned: bool = Query(False),
                           quy_trinh_loc: str = Query("", alias="quy_trinh", max_length=64),
                           offset: int = Query(0, ge=0, le=1_000_000), limit: int = Query(trang_kho.TRANG_MAC_DINH, ge=1, le=trang_kho.TRANG_TOI_DA)):
    """Không có `tab`: cả Kho (Tổng quan, Quy trình, Lịch... cần cả danh sách). Có `tab`: MỘT TRANG của tab đó, lọc/đếm/sắp xếp bằng SQL
    (trang Kho, xem kho_video/services/trang_kho.py). Cả hai chạy ở threadpool: kiểm file trên đĩa từng mục từng chặn cả server.
    `quy_trinh` (chỉ khi có `tab`): mã một quy trình, hoặc "khac" = video không thuộc quy trình nào đang có (`quy_trinh.ma_muc_theo_quy_trinh`).
    Tab `cho_don` (06/12/2026): cụm Hoàn thành mà lần kiểm bài gần nhất đã thấy đủ trên mọi nền tảng (`kiem_bai_dang.cum_da_len_du`, tính ở đây vì
    Kho không import tầng đăng); tính cho MỌI tab vì số trên các tab Hoàn thành / Chờ dọn phụ thuộc nó."""
    if not lib.LIBRARY_ENABLED:
        return {"enabled": False, "items": [], "jobs": [], "crawls": [], "count": 0, "bytes": 0, "dir": ""}
    if tab is None:
        out = await run_in_threadpool(_ca_kho)
    else:
        chi_ma = await run_in_threadpool(quy_trinh.ma_muc_theo_quy_trinh, quy_trinh_loc.strip()) if quy_trinh_loc.strip() else None
        cum_du = await run_in_threadpool(kiem_bai_dang.cum_da_len_du)
        out = await run_in_threadpool(trang_kho.trang, tab, q, platform, channel, status, sort, cleaned, offset, limit, chi_ma, cum_du)
    return {
        "enabled": True, **out, "jobs": lib.active_jobs(), "dir": _dir_label(), "o_trong": _o_trong(),
        "crawls": [c for c in crawl.list_crawls() if c["status"] in ("listing", "running")],
    }


@router.get("/api/library/summary")
async def api_library_summary():
    """Số video và dung lượng của kho (thanh bên mọi trang); không trả danh sách mục."""
    if not lib.LIBRARY_ENABLED:
        return {"enabled": False, "count": 0, "bytes": 0}
    return {"enabled": True, **await run_in_threadpool(lib.summary)}


@router.post("/api/library")
async def api_library_save(req: LibrarySave):
    meta = {"title": req.title, "channel": req.channel, "channel_url": req.channel_url,
            "description": req.description, "duration": req.duration}
    return save.start_save(req.url.strip(), (req.download_url or "").strip() or None, meta)


@router.post("/api/library/batch")
async def api_library_batch(req: LibraryBatch):
    """Dán nhiều link video, lưu lần lượt vào kho. Chỉ nhận link trang video của nền tảng được hỗ trợ. `workflow_id` (tuỳ chọn): video lưu mới được gán
    vào quy trình đó (chỉ quy trình đó xử lý chúng, như "Chuyển vào quy trình")."""
    wf = (req.workflow_id or "").strip() or None
    if wf and not await run_in_threadpool(quy_trinh.lookup, wf):
        raise HTTPException(422, "Quy trình đã chọn không còn (đã xoá?). Chọn lại quy trình rồi lưu.")
    return {"results": save.start_batch(req.urls, workflow_id=wf), "workflow_id": wf}


@router.post("/api/library/tai-len")
async def api_library_tai_len(request: HTTPRequest, name: str = Query(min_length=1, max_length=300), workflow_id: str = Query("", max_length=64)):
    """Lưu một file video từ máy người dùng vào Kho: thân yêu cầu là nguyên file (không multipart), tiến độ xử lý qua /api/library/jobs/{id}.
    Bắt buộc `Content-Type: application/octet-stream`: trang web lạ gửi kiểu này phải qua bước hỏi trước (CORS preflight) nên không lén nhét video vào Kho được."""
    if (request.headers.get("content-type") or "").split(";")[0].strip().lower() != "application/octet-stream":
        raise HTTPException(415, "Cần gửi file với Content-Type: application/octet-stream.")
    wf = workflow_id.strip() or None
    if wf and not await run_in_threadpool(quy_trinh.lookup, wf):
        raise HTTPException(422, "Quy trình đã chọn không còn (đã xoá?). Chọn lại quy trình rồi lưu.")
    co = request.headers.get("content-length") or ""
    return await tai_len_kho.nhan_tep(request.stream(), name, int(co) if co.isdigit() else None, wf)


@router.post("/api/library/split")
async def api_library_split(req: LibrarySplit):
    """Chia một video trong kho thành N phần bằng nhau; các phần được lưu ngược vào kho."""
    return await run_in_threadpool(cong_cu_media.start_split, req.item_id, req.parts)


@router.post("/api/library/trim")
async def api_library_trim(req: LibraryTrim):
    """Cắt một đoạn (từ giây `start`, dài `seconds`) của video trong kho thành video mới; video gốc giữ nguyên."""
    return await run_in_threadpool(cong_cu_media.start_trim, req.item_id, req.start, req.seconds, req.name or "")


@router.post("/api/library/join")
async def api_library_join(req: LibraryJoin):
    """Nối các video trong kho theo thứ tự gửi lên thành một video; lưu ngược vào kho."""
    return await run_in_threadpool(cong_cu_media.start_join, req.item_ids, req.name or "")


@router.get("/api/library/cleanup")
async def liet_ke_ung_vien_don_kho(unposted: bool = Query(False)):
    """Gợi ý dọn: video gốc đã xử lý xong, có thành phẩm (mặc định chỉ khi đã đăng) và dung lượng sẽ lấy lại được."""
    lib.require_library()
    return await run_in_threadpool(lambda: don_kho.ung_vien_de_don(lib.list_items(), unposted))


@router.post("/api/library/cleanup")
async def don_cac_muc_kho(req: LibraryCleanup):
    """Dọn file gốc của các mục đã chọn (giữ hồ sơ để không tải lại). Máy chủ kiểm lại từng mã còn là ứng viên."""
    lib.require_library()
    return await run_in_threadpool(don_kho.don_file_goc, req.item_ids, req.unposted)


@router.get("/api/library/cleanup-completed")
async def liet_ke_don_hoan_thanh():
    """Video đã Hoàn thành có thể dọn: xoá thành phẩm và mọi dữ liệu, giữ hồ sơ link để không tải lại."""
    lib.require_library()
    return await run_in_threadpool(lambda: don_kho.ung_vien_hoan_thanh(lib.list_items()))


@router.post("/api/library/exclude")
async def loai_bo_cac_muc(req: LibraryExclude):
    """LOẠI BỎ video gốc không muốn xử lý (KHÔNG hoàn tác tại chỗ): xoá file và dữ liệu suy ra, giữ hồ sơ link để lịch / quét kênh không lưu lại.
    Tác vụ lồng tiếng còn lại của chúng sang Kho → Dọn dẹp; `con_lai` {count, bytes} cho giao diện nhắc."""
    lib.require_library()

    def loai_bo() -> dict:
        kq = lib.exclude_items(req.item_ids)
        con = don_kho.ung_vien_loai_bo(lib.list_items(), req.item_ids)
        return {**kq, "con_lai": {"count": con["count"], "bytes": con["bytes"]}}
    return await run_in_threadpool(loai_bo)


@router.get("/api/library/cleanup-excluded")
async def liet_ke_don_loai_bo():
    """Video đã loại bỏ mà tác vụ lồng tiếng còn trên đĩa (`don_kho.ung_vien_loai_bo`)."""
    lib.require_library()
    return await run_in_threadpool(lambda: don_kho.ung_vien_loai_bo(lib.list_items()))


@router.post("/api/library/cleanup-excluded")
async def don_cac_muc_loai_bo(req: LibraryExclude):
    """Xoá tác vụ còn lại của các video đã loại bỏ được chọn (KHÔNG hoàn tác được), giữ hồ sơ link."""
    lib.require_library()
    return await run_in_threadpool(don_kho.don_loai_bo, req.item_ids)


@router.get("/api/library/links")
async def liet_ke_link_da_luu():
    """Tab "Link đã lưu": mọi video gốc đã lưu vào Kho (kể cả đã xoá file), trạng thái file, dung lượng, trạng thái xử lý."""
    lib.require_library()
    return await run_in_threadpool(link_kho.danh_sach)


@router.post("/api/library/links/xoa-file")
async def xoa_file_giu_link(req: LibraryXoaFile):
    """Xoá file video (và tiếng, bản tiếng đã đọc) của các video gốc đã chọn, GIỮ hồ sơ link để quét kênh / lưu link sau không tải lại. Không hoàn tác tại chỗ."""
    lib.require_library()
    return await run_in_threadpool(link_kho.xoa_file_giu_link, req.item_ids)


@router.post("/api/library/restore-excluded")
async def khoi_phuc_cac_muc_loai_bo(req: LibraryExclude):
    """Khôi phục video đã loại bỏ: xoá hồ sơ giữ chỗ để lịch / lưu link có thể lưu lại video (lần quét hoặc lần lưu kế tiếp)."""
    lib.require_library()
    return await run_in_threadpool(lib.restore_excluded, req.item_ids)


@router.post("/api/library/cleanup-completed")
async def don_cac_muc_hoan_thanh(req: LibraryCleanupCompleted):
    """Dọn các video Hoàn thành đã chọn (KHÔNG hoàn tác được). Máy chủ kiểm lại từng mã còn đủ điều kiện, và chỉ dọn video mà lần kiểm bài gần nhất đã thấy
    đủ bài trên nền tảng (`kiem_bai_dang.tach_da_len_du`); video còn lại giữ nguyên, kể trong `chua_dang_du` [{id, title, ly_do}]."""
    lib.require_library()

    def don() -> dict:
        duoc, chua = kiem_bai_dang.tach_da_len_du(req.item_ids)
        return {**lib.clean_completed(duoc), "chua_dang_du": chua}
    return await run_in_threadpool(don)


@router.get("/api/library/file-sot")
async def liet_ke_file_sot():
    """File hình / tiếng trong thư mục Kho mà không video nào dùng (`rac_kho.quet`). Chỉ đọc."""
    lib.require_library()
    return await run_in_threadpool(don_rac.quet_ngay)


@router.post("/api/library/file-sot/xoa")
async def xoa_file_sot(req: LibraryXoaFileSot):
    """Xoá các file sót đã chọn (KHÔNG hoàn tác được). Chỉ nhận đường dẫn mà lần dò lại ngay lúc xoá vẫn coi là file sót."""
    lib.require_library()
    return await run_in_threadpool(don_rac.xoa, req.tep)


@router.post("/api/library/estimate")
async def uoc_tinh_thoi_gian_muc_kho(req: LibraryEstimate):
    """Ước tính thời gian xử lý các mục Kho đã chọn với `langs` ngôn ngữ (học từ các lần chạy thật trên máy này)."""
    lib.require_library()
    return await run_in_threadpool(uoc_tinh.uoc_tinh, req.item_ids, req.langs)


@router.post("/api/library/check")
async def api_library_check(req: LibraryCheck):
    if not lib.LIBRARY_ENABLED:
        return {"found": {}}
    return {"found": lib.check_urls(req.urls)}


@router.post("/api/library/crawl")
async def api_library_crawl(req: LibraryCrawl):
    """Lưu các video mới nhất của một kênh đã lưu vào kho. Chỉ nhận mã kênh đã lưu, không nhận URL tuỳ ý."""
    lib.require_library()
    profile = next((p for p in _load_profiles() if p.get("id") == req.profile_id), None)
    if not profile:
        raise HTTPException(404, "Không tìm thấy kênh đã lưu")
    if profile.get("platform") in PROFILE_LIST_UNSUPPORTED:
        raise HTTPException(501, PROFILE_LIST_UNSUPPORTED[profile["platform"]])
    if nhan_dien_nen_tang(profile.get("url", "")) != profile.get("platform"):   # file bị sửa tay
        raise HTTPException(400, "Profile không hợp lệ")
    return crawl.start_crawl(profile, req.limit, req.offset)


@router.get("/api/library/crawls")
async def api_library_crawls():
    return {"crawls": crawl.list_crawls()}


@router.get("/api/library/crawls/{crawl_id}")
async def api_library_crawl_state(crawl_id: str):
    st = crawl.crawl_state(crawl_id)
    if not st:
        raise HTTPException(404, "Không tìm thấy tác vụ crawl")
    return st


@router.delete("/api/library/crawls/{crawl_id}")
async def api_library_crawl_cancel(crawl_id: str):
    if not crawl.cancel_crawl(crawl_id):
        raise HTTPException(404, "Không tìm thấy tác vụ crawl")
    return {"ok": True}


@router.get("/api/library/jobs")
async def api_library_jobs(limit: int = Query(30, ge=1, le=100)):
    """Tác vụ lưu vào Kho gần đây (đang chạy, xong, lỗi), mới nhất trước: khối "Lưu vào Kho gần đây" của giao diện."""
    return {"jobs": lib.recent_jobs(limit), "now": time.time()}


@router.get("/api/library/jobs/{job_id}")
async def api_library_job(job_id: str):
    st = lib.job_state(job_id)
    if not st:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    return st


@router.delete("/api/library/jobs/{job_id}")
async def api_library_job_cancel(job_id: str):
    if not lib.cancel_job(job_id):
        raise HTTPException(404, "Không tìm thấy tác vụ")
    return {"ok": True}


@router.get("/api/library/{item_id}/file")
async def api_library_file(
    item_id: str, download: bool = False, name: str = Query("", max_length=200),
    track: str = Query("video", pattern="^(video|audio)$"), web: int = Query(0, ge=0, le=1),
):
    lib.require_library()
    item = lib.get_item(item_id)
    audio = track == "audio"
    path = (lib._audio_path(item) if audio else lib._file_path(item)) if item else None
    if not item or path is None or not path.is_file():
        raise HTTPException(404, "Không tìm thấy file trong kho")
    if web and not audio and not download:   # bản H.264 để xem khi hình gốc là HEVC/AV1 (kho_video/services/ban_xem_h264.py)
        return FileResponse(await run_in_threadpool(ban_xem.tao_ban_xem_h264, path), media_type="video/mp4")
    filename = lib.display_name(item, name, audio)
    disposition = "attachment" if download else "inline"
    ext = item.get("audio_ext") if audio else item.get("ext")
    return FileResponse(
        path, media_type=("audio/mp4" if audio and ext == "m4a" else f"video/{ext}") if ext in ("mp4", "webm", "m4a") else None,
        headers={"Content-Disposition": f"{disposition}; filename=\"{re.sub(r'[^A-Za-z0-9._-]', '_', filename)}\"; filename*=UTF-8\'\'{quote(filename)}"},
    )


@router.get("/api/library/{item_id}/voice/{lang}")
async def api_library_voice(item_id: str, lang: str):
    """Nghe lại bản tiếng đã đọc và trộn của một ngôn ngữ (lưu cạnh video khi chạy lồng tiếng từ Kho)."""
    lib.require_library()
    path = lib.get_voice_file(item_id, lang)
    if path is None:
        raise HTTPException(404, "Chưa có bản tiếng này")
    return FileResponse(path, media_type="audio/mpeg")


@router.get("/api/library/{item_id}/render/{kind}")
async def api_library_render(item_id: str, kind: str, web: int = Query(0, ge=0, le=1)):
    """Xem video đã dựng (kind = dub) hoặc bản chỉnh sửa tự động (kind = edit) đang lưu cạnh video. web=1: bản H.264 để xem trong trình duyệt."""
    lib.require_library()
    path = lib.get_render(item_id, kind)
    if path is None:
        raise HTTPException(404, "Chưa có video đã dựng được lưu")
    if web:
        return FileResponse(await run_in_threadpool(ban_xem.tao_ban_xem_h264, path), media_type="video/mp4")
    return FileResponse(path, media_type="video/mp4")


@router.get("/api/library/{item_id}/stages/{key}/result")
async def api_library_stage_result(item_id: str, key: str):
    """Kết quả đã lưu của một công đoạn (lời gốc, bản dịch, tiếng, video...) để xem mà không phải chạy lại; xem xem_ket_qua_buoc.py."""
    lib.require_library()
    if key not in quy_trinh_chuan.BY_KEY:
        raise HTTPException(404, "Không có công đoạn này trong quy trình chuẩn")
    out = await run_in_threadpool(xem_ket_qua_buoc.stage_result, item_id, key)
    if out is None:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    return out


@router.get("/api/library/{item_id}/thumb")
async def api_library_thumb(item_id: str, lang: str = Query("", pattern="^(vi)?$")):
    """Ảnh bìa; lang=vi là ảnh bìa tiếng Việt / ảnh bìa mới do AI làm (`.vi.jpg`)."""
    lib.require_library()
    item = lib.get_item(item_id)
    thumb = (lib._thumb_vi_path(item) if lang == "vi" else lib._thumb_path(item)) if item else None
    if thumb is None:
        raise HTTPException(404, "Không có ảnh xem trước")
    return FileResponse(thumb, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


@router.get("/api/library/{item_id}/split-long")
async def xem_ke_hoach_chia_dai(item_id: str, over_min: int = Query(110, ge=10, le=3000), part_min: int = Query(80, ge=10, le=600)):
    """Xem trước việc chia video dài (không cắt gì): {phan, moi_phan_phut, thoi_luong, da_chia, la_phan}; `phan` = 1 là chưa đủ dài để chia.
    `thoi_luong` đo từ file thật (`chia_video_dai.thoi_luong_that`): số ghi nhỏ hơn hẳn file thì sửa theo file; file ngắn hơn hẳn số ghi là file CỤT, khi đó trả
    `file_cut` (lý do) và không đổi số ghi."""
    lib.require_library()
    return await run_in_threadpool(chia_video_dai.ke_hoach, item_id, over_min, part_min)


@router.post("/api/library/{item_id}/split-long")
async def chia_video_dai_theo_thoi_luong(item_id: str, body: LibraryChiaDai):
    """CHIA video dài thành các phần bằng chép luồng (không mã hoá lại), mỗi phần là một video gốc mới trong Kho. Đã chia rồi thì trả lại các phần có sẵn.
    Video có thể dài hàng giờ nên lời gọi có thể mất vài phút."""
    lib.require_library()
    phan = await run_in_threadpool(chia_video_dai.chia_muc, item_id, body.over_min, body.part_min, body.keep_original)
    if not phan:
        raise HTTPException(422, "Video chưa đủ dài để chia theo ngưỡng này.")
    return {"phan": [{"id": p["id"], "title": p["title"], "duration": p["duration"], "size": p["size"]} for p in phan]}


@router.post("/api/library/{item_id}/thumb/new")
async def api_library_thumb_new(item_id: str, body: LibraryNewCover):
    """Tạo ảnh bìa MỚI bằng tay (cùng bước với quy trình giữ video gốc): AI (Gemini, dự phòng Meta AI) làm mới ảnh bìa gốc cho khác ảnh gốc,
    viết lại chữ trên ảnh (hoặc in `tieu_de` nếu gửi kèm), bỏ logo, tên kênh gốc; `ai` bị bỏ qua (luôn AI) (`nen`: "anh_goc" | "khung_hinh"
    = ảnh AI làm mới từ đâu). Lưu cạnh video thành `.vi.jpg` (thay ảnh bìa tiếng Việt đang có); bộ đăng dùng ảnh này làm
    thumbnail khi đăng (YouTube, TikTok, Facebook Page). Claude kiểm ảnh nếu đã bật (`kiem`: {trang_thai: dat | chua_dat | bo_qua, loi, ly_do}, `kiem_mo_ta`):
    bấm tay thì ảnh chưa đạt cả sau khi vẽ lại vẫn được GIỮ và nêu trong `note` để người dùng tự xem."""
    lib.require_library()
    if not lib.get_item(item_id):
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    try:
        info = await run_in_threadpool(quy_trinh.tao_anh_bia_moi, item_id, kieu=body.kieu,          # luôn bằng AI: `body.ai` bị bỏ qua; `kieu="nhan_vat"`: ghép nhân vật cắt từ video
                                       tieu_de=" ".join((body.tieu_de or "").split()) or None,       # `tieu_de`: chữ duy nhất in lên ảnh (không có thì AI viết lại chữ sẵn có)
                                       khi_chua_dat="giu")
    except anh_bia_moi.LoiAnhBia as e:
        raise HTTPException(422, str(e))
    quy_trinh.mark_cover(item_id)
    quy_trinh.ghi_anh_bia_moi_tay(item_id, body.kieu)     # thành phẩm: lưu cả ở video gốc để lần dựng lại sau giữ đúng ảnh người dùng vừa chọn
    ai = True
    khac = info.get("ai_khac") if info.get("ai_khac") is not None else info.get("khac")        # độ khác là của ảnh AI so với ảnh gốc
    kiem = info.get("kiem")
    return {"ok": True, "giay": round(info["giay"]), "khac": khac, "ai": ai, "nen": info.get("ai_nen"), "nguon": info.get("ai_nguon"), "note": info.get("ghi_chu") or "",
            "so_nhan_vat": info.get("so_nhan_vat"),
            "kiem": {"trang_thai": kiem["trang_thai"], "loi": kiem["loi"], "ly_do": kiem["ly_do"]} if kiem else None, "kiem_mo_ta": info.get("kiem_mo_ta") or ""}


@router.post("/api/library/{item_id}/thumb/check")
async def api_library_thumb_check(item_id: str):
    """Lấy ảnh bìa mà Gemini đã tạo nhưng lượt trước chưa lấy được (treo, hết giờ chờ). Chưa có ảnh thì `found: false`."""
    lib.require_library()
    try:
        result = await run_in_threadpool(anh_bia_viet.kiem_tra_ket_qua, item_id)
    except anh_bia_viet.LoiAnhBiaViet as e:
        raise HTTPException(e.status, str(e))
    if result["found"]:
        quy_trinh.mark_cover(item_id)
    return result


@router.delete("/api/library/{item_id}/thumb/vi")
async def api_library_thumb_vi_delete(item_id: str):
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    path = lib._thumb_vi_path(item)
    if path is not None:
        try:
            path.unlink()
        except OSError:
            raise HTTPException(503, "Không xoá được ảnh bìa tiếng Việt")
    lib.set_thumb_vi(item_id, None)
    quy_trinh.mark_cover(item_id, done=False)
    return {"ok": True}


@router.get("/api/library/{item_id}")
async def api_library_item(item_id: str):
    lib.require_library()
    item = lib.item_detail(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    return {**item, "thumb_pending": anh_bia_viet.dang_cho_ket_qua(item_id)}


@router.get("/api/library/{item_id}/edit")
async def api_library_edit_get(item_id: str):
    """Dấu và thông số lần chỉnh sửa gần nhất (để trình chỉnh sửa hiện lại thông số cũ)."""
    lib.require_library()
    if not lib.get_item(item_id):
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    return {"edit": lib.get_edit(item_id)}


@router.delete("/api/library/{item_id}/edit")
async def api_library_edit_reset(item_id: str):
    """Bỏ dấu "đã chỉnh sửa" và thông số đã lưu (không xoá bản đã lưu vào Kho)."""
    lib.require_library()
    if not lib.get_item(item_id):
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    lib.set_edit(item_id, None)
    quy_trinh_chuan.clear_manual(item_id, "edit")        # dòng "Đã chỉnh sửa (thủ công)" ở Các bước xử lý cũng bỏ theo
    return {"ok": True}


@router.post("/api/library/{item_id}/transcript")
async def api_library_transcript(item_id: str, body: LibraryTranscript):
    """Bắt đầu tác vụ lấy lời gốc của một mục Kho: bản đã lưu, rồi phụ đề YouTube, rồi nhận dạng giọng nói. Tiến độ và huỷ
    qua /api/edit/jobs/{id}; kết quả `{lang, cues, by}` (by: saved | subtitles | asr)."""
    form_hard = {"on": body.hard_subs, "pos": body.hard_pos, "lang": body.hard_lang} if body.hard_subs else None
    return await run_in_threadpool(quy_trinh.start_transcript_job, item_id, body.src_lang, body.source == "asr", form_hard)


@router.put("/api/library/{item_id}/cues")
async def api_library_cues_put(item_id: str, body: LibraryCues):
    """Ghi đè lời gốc đã lưu của một mục (15/11/2026: lưu câu trả lời Meta AI người dùng dán lại, đã chỉnh giờ, để khỏi hỏi lại). Lần chạy sau dùng
    bản này ở bước "Lời gốc đã lưu". Ghi QUA server vì chỉ mục Kho nằm trong bộ nhớ của server: tiến trình khác ghi thẳng sẽ bị ghi đè."""
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    if (item.get("flow") or {}).get("status") == "running":
        raise HTTPException(409, "Video đang được xử lý, chờ xong rồi hãy ghi lời gốc")
    if len(body.cues) > lib.CUES_MAX:
        raise HTTPException(400, f"Quá nhiều dòng (tối đa {lib.CUES_MAX})")
    cues = []
    for n, c in enumerate(body.cues, 1):
        try:
            bd, dd, chu = float(c[0]), float(c[1]), str(c[2]).strip()
        except (TypeError, ValueError, IndexError):
            raise HTTPException(400, f"Dòng {n} sai dạng, cần [bắt đầu, độ dài, chữ]") from None
        if not (0 <= bd < 1e6 and 0 < dd < 3600) or not chu or len(chu) > 2000:
            raise HTTPException(400, f"Dòng {n} có giờ hoặc chữ không hợp lệ")
        cues.append([bd, dd, chu])
    cues.sort(key=lambda c: c[0])
    if not await run_in_threadpool(lib.save_cues, item_id, body.lang, cues, body.by):
        raise HTTPException(500, "Không ghi được lời gốc cạnh file video")
    trang_thai = await run_in_threadpool(quy_trinh.danh_dau_loi_goc_nhap, item_id, len(cues), body.by)   # trang Kết quả hết hiện lỗi cũ của bước Lời gốc
    return {"ok": True, "count": len(cues), "by": body.by, **trang_thai}


@router.post("/api/library/{item_id}/ocr")
async def api_library_ocr(item_id: str, body: LibraryOcr):
    """Bắt đầu tác vụ đọc chữ in trên hình (phụ đề cứng) của một mục Kho bằng DeepSeek (cần bật ở trang AI dịch). Tiến độ và huỷ
    qua /api/edit/jobs/{id}; kết quả `{lang, cues, by: "ocr"}` để đưa vào bước duyệt phụ đề gốc."""
    return await run_in_threadpool(doc_chu.start_ocr_job, item_id, body.position, body.lang)


@router.post("/api/library/{item_id}/process")
async def api_library_process(item_id: str, body: LibraryProcess):
    """Chạy ngay một mục Kho với bộ tuỳ chọn gửi lên: nhận diện ngôn ngữ, dịch tên/mô tả, dựng yêu cầu và tạo tác vụ lồng
    tiếng, bằng đúng các hàm của quy trình theo lịch. Trả `{id, info}`; tiến độ qua /api/edit/jobs/{id}."""
    return await run_in_threadpool(quy_trinh.process_now, item_id, body.options, body.cues, body.cues_lang, body.cues_by,
                                   body.music, body.music_volume, body.make_zip, body.mux_video)


@router.get("/api/library/{item_id}/stages")
async def api_library_stages(item_id: str, workflow: str | None = Query(None, max_length=64)):
    """Các công đoạn của quy trình chuẩn cho một mục (dung_video/services/quy_trinh_chuan.py) kèm trạng thái. Có `workflow` (mã quy trình
    theo lịch) thì tính theo tuỳ chọn của quy trình đó: done / stale (cần làm lại) / pending / failed / off. Không truyền
    thì dùng quy trình đã xử lý mục này (tên ghi ở dấu `flow.by`); không tìm ra thì chỉ báo điều đã ghi nhận."""
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    if workflow:
        found = quy_trinh.lookup(wf_id=workflow)
        if found is None:
            raise HTTPException(404, "Không tìm thấy quy trình")
    else:
        by = (item.get("flow") or {}).get("by")
        found = quy_trinh.lookup(name=by) if by else None
        if found is None and item.get("workflow_id"):           # dấu flow đã bị xoá ("Làm lại", lưu lời gốc từ bên ngoài): theo quy trình video được gán
            found = quy_trinh.lookup(wf_id=item["workflow_id"])
    options = quy_trinh.signature_options(item, WorkflowOptions(**found["options"])) if found else None   # kèm param riêng của video
    return {"workflow": found["id"] if found else None, "workflow_name": found["name"] if found else None,
            "stages": quy_trinh_chuan.describe(item, options),
            "next": quy_trinh_chuan.next_runs(item, options) if options is not None else None}


@router.post("/api/library/{item_id}/stages/{key}/rerun")
async def api_library_stage_rerun(item_id: str, key: str):
    """Bắt công đoạn `key` và mọi công đoạn PHỤ THUỘC nó làm lại: xoá trạng thái và kết quả đã lưu của chúng (lời gốc, bản dịch...) rồi đặt mục về
    "chưa xử lý" để quy trình (chạy tay hay theo lịch) nhặt lại; công đoạn không phụ thuộc giữ nguyên. Ảnh bìa của thành phẩm chưa đăng thì được làm
    lại TẠI CHỖ (`tai_cho`), không dựng lại video (xem `quy_trinh.lam_lai_tu_buoc`)."""
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    if key not in quy_trinh_chuan.BY_KEY:
        raise HTTPException(404, "Không có công đoạn này trong quy trình chuẩn")
    if (item.get("flow") or {}).get("status") == "running":
        raise HTTPException(409, "Video đang trong quy trình, hãy tạm dừng hoặc huỷ trước.")
    kq = quy_trinh.lam_lai_tu_buoc(item_id, key)
    return {"ok": True, **kq}


@router.put("/api/library/{item_id}/tieu-de")
async def api_library_tieu_de(item_id: str, body: LibraryTieuDe):
    """Đổi tiêu đề (tên sẽ đăng) của một thành phẩm chưa gửi đi đăng (`kho.doi_tieu_de`). Thành phẩm chính thì sửa luôn tên đầy đủ của phần đó ở bảng series
    (bản Shorts / rút gọn không có dòng series riêng); tên series (tên danh sách phát) đổi riêng bằng PATCH /api/series/{id}."""
    kq = await run_in_threadpool(lib.doi_tieu_de, item_id, body.title)
    if not kq.get("phu") and kq.get("source_id"):
        try:
            await run_in_threadpool(chuoi_phan.sua_ten_phan, kq["source_id"], kq["moi"], kq["cu"])
        except Exception:                  # noqa: BLE001 - tên ở bảng series chỉ để hiển thị
            pass
    return {"ok": True, "title": kq["moi"], "cu": kq["cu"]}


@router.put("/api/library/{item_id}/src-lang")
async def api_library_src_lang(item_id: str, body: LibrarySrcLang):
    """Đặt ngôn ngữ nói của video (quy trình dùng luôn, không phân tích lại); để trống = theo nền tảng."""
    lib.require_library()
    if not lib.set_src_lang(item_id, body.src_lang):
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    return {"ok": True, **{k: v for k, v in lib.public_item(lib.get_item(item_id)).items() if k in ("src_lang", "src_lang_by")}}


@router.put("/api/library/{item_id}/params")
async def api_library_params(item_id: str, body: LibraryParams):
    """Đặt thông số mô tả video gốc (ngôn ngữ nói, có phụ đề in trên hình, ngôn ngữ và vị trí của nó) và param xử lý riêng
    (giọng đọc, thể loại dịch); quy trình dùng luôn. Đang chạy thì không đổi được để dấu công đoạn không lệch với kết quả."""
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    if (item.get("flow") or {}).get("status") == "running":
        raise HTTPException(409, "Video đang trong quy trình, hãy chờ xong hoặc huỷ trước khi đổi param.")
    patch = {k: getattr(body, k) for k in body.model_fields_set}
    if not lib.set_video_params(item_id, patch):
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    pub = lib.public_item(lib.get_item(item_id))
    return {"ok": True, **{k: pub[k] for k in ("src_lang", "src_lang_by", "hard_subs", "hard_sub_lang", "hard_sub_pos", "gender", "genre")}}


@router.delete("/api/library/{item_id}/flow")
async def api_library_flow_reset(item_id: str):
    """Đặt lại dấu quy trình về "chưa xử lý" (mục đang chạy thì phải tạm dừng hoặc huỷ trước)."""
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    if (item.get("flow") or {}).get("status") == "running":
        raise HTTPException(409, "Video đang trong quy trình, hãy tạm dừng hoặc huỷ trước.")
    san_pham = quy_trinh._product_map().get(item_id) or []
    if quy_trinh._ban_dai_da_dang(san_pham):                          # video đã đăng không đặt lại (dựng lại = bài trùng), 29/11/2026
        raise HTTPException(409, quy_trinh._loi_da_dang(san_pham))
    lib.set_flow(item_id, None)
    # KHÔNG xoá lời gốc đã lưu (cả bản đã hiệu đính lẫn bản chữ OCR thô): chúng là ĐẦU VÀO của lần chạy lại chứ không phải kết quả của nó, lấy lại mất cả chục phút
    # (đọc chữ trên hình qua Grok/DeepSeek) và có thể tốn lượt AI. Muốn lấy lại lời gốc từ đầu: "Làm lại từ bước này" ở bước Lời gốc (trang Kết quả video).
    return {"ok": True}


@router.get("/api/library/{item_id}/workflow")
async def api_library_workflow_info(item_id: str):
    """Quy trình hiện có của video (gán tay, đã xử lý hoặc khớp nguồn; None nếu chưa thuộc quy trình nào) và danh sách quy trình để chuyển vào."""
    return await run_in_threadpool(quy_trinh.thong_tin_gan, item_id)


@router.post("/api/library/{item_id}/workflow")
async def api_library_workflow_assign(item_id: str, req: LibraryWorkflow):
    """Chuyển video vào một quy trình theo lịch (dùng cho video tải lẻ mà nguồn của quy trình không lấy được). Video đã có quy trình thì trả 409
    kèm `conflict` và `message` để cảnh báo, chỉ chuyển khi gửi `force: true`."""
    kq = await run_in_threadpool(quy_trinh.gan_vao_quy_trinh, item_id, req.workflow_id, req.force)
    if not kq["ok"]:
        return JSONResponse(status_code=409, content={"detail": kq["message"], "conflict": kq["conflict"], "workflow": kq["workflow"]})
    return kq


@router.delete("/api/library/{item_id}/workflow")
async def api_library_workflow_unassign(item_id: str):
    """Gỡ gán tay: video trở lại được chọn theo nguồn của các quy trình."""
    return await run_in_threadpool(quy_trinh.bo_gan_quy_trinh, item_id)


@router.get("/api/library/{item_id}/track-regions")
async def api_library_track_regions(item_id: str):
    """Các vùng che theo vật thể đã lưu cho video (param riêng, xem kho.set_track_regions)."""
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    return {"regions": item.get("track_regions") or []}


@router.put("/api/library/{item_id}/track-regions")
async def api_library_track_regions_save(item_id: str, body: LibraryTrackRegions):
    """Lưu các vùng che theo vật thể làm param riêng của video: chỉnh sửa tự động của quy trình (chạy tay hay theo lịch) dùng chúng cho đúng video này khi được
    bật. Ghi đè cả danh sách; danh sách rỗng = xoá. Đang chạy thì không đổi được để dấu công đoạn không lệch với kết quả."""
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    if (item.get("flow") or {}).get("status") == "running":
        raise HTTPException(409, "Video đang trong quy trình, hãy chờ xong hoặc huỷ trước khi đổi vùng che.")
    if any(not r.track for r in body.regions):
        raise HTTPException(400, "Chỉ lưu được vùng đã theo dõi vật thể (vùng cố định thì đặt trong cấu hình chỉnh sửa của quy trình).")
    lib.set_track_regions(item_id, [r.model_dump() for r in body.regions])
    return {"ok": True, "count": len(body.regions)}


@router.post("/api/library/{item_id}/complete")
async def api_library_complete(item_id: str):
    """Đánh dấu một thành phẩm (hoặc video gốc đã xử lý xong) là 'Hoàn thành': thành phẩm thì bỏ qua bước gửi Studio và ẩn ở tab Quy trình."""
    lib.require_library()
    if not lib.toggle_completed(item_id, complete=True):
        item = lib.get_item(item_id)
        if not item:
            raise HTTPException(404, "Không tìm thấy mục trong kho")
        raise HTTPException(400, "Chỉ đánh dấu hoàn thành được cho thành phẩm hoặc video đã xử lý xong")
    return {"ok": True, "completed": True}


@router.post("/api/library/{item_id}/uncomplete")
async def api_library_uncomplete(item_id: str):
    """Bỏ đánh dấu 'Hoàn thành', chuyển mục về trạng thái Thành phẩm bình thường."""
    lib.require_library()
    if not lib.toggle_completed(item_id, complete=False):
        if not lib.get_item(item_id):
            raise HTTPException(404, "Không tìm thấy mục trong kho")
        raise HTTPException(400, "Mục này chưa được đánh dấu hoàn thành")
    return {"ok": True, "completed": False}


@router.delete("/api/library/{item_id}")
async def api_library_delete(item_id: str):
    lib.require_library()
    if dang_trinh_duyet.dang_cho_muc(item_id):               # xoá file đang được tải lên làm việc đăng hỏng giữa chừng (và để lại bài dở trên nền tảng)
        raise HTTPException(409, "Thành phẩm này đang chờ hoặc đang được đăng bằng trình duyệt: hãy dừng việc đăng (nút Dừng ở hộp xem video) rồi mới xoá.")
    if not lib.delete_item(item_id):
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    return {"ok": True}
