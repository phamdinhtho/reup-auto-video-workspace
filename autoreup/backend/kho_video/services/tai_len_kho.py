"""Kho: lưu video TẢI LÊN TỪ MÁY (26/12/2026, người dùng: "chức năng /tai-video đang tải bằng link, có thể thêm upload trong máy được không").

Trình duyệt gửi thẳng thân file (không multipart) → `nhan_tep` ghi vào file `.part` trong Kho, vừa ghi vừa băm SHA-256 → luồng nền `_dua_vao_kho` kiểm
bằng ffprobe, đổi sang mp4 nếu cần rồi ghi chỉ mục như một video gốc bình thường, nên quy trình phía sau chạy như cũ. Khác video lưu từ link:
không có `url`, khoá chống trùng là `tep:<sha256>` của file người dùng gửi. Tiến độ dùng chung sổ tác vụ của Kho (`_jobs`), nhờ vậy bộ canh nạp code
(`nap_lai`) biết máy đang bận và khối "Lưu vào Kho gần đây" hiện cả lượt tải lên."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from backend.kho_video.services import kho as lib
from backend.kho_video.services import luu_vao_kho as luu
from backend.database.luu_tru import tao_ma_moi

NEN_TANG = "Máy tính"             # hiện ở nhãn nền tảng của Kho; cùng KENH làm nguồn quy trình "Máy tính/Tải lên từ máy"
KENH = "Tải lên từ máy"
DUOI_NHAN = (".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".flv", ".ts", ".wmv")      # khớp DUOI_VIDEO ở autoreup-web/src/features/kho/TaiLenKho.tsx
CO_TOI_DA = 20 * 1024 ** 3        # byte
CHO_TRONG_DU = 512 * 1024 * 1024  # chừa ngần này trống trên ổ
LO_GHI = 4 * 1024 * 1024          # gom từng này byte rồi mới ghi (ở luồng phụ, không chặn server)
DUOI_MP4 = (".mp4", ".m4v")
HINH_CHEP_DUOC = ("h264", "hevc", "av1", "vp9", "mpeg4")     # bỏ được vào mp4 mà không mã hoá lại
TIENG_CHEP_DUOC = ("aac", "mp3")

_khoa_dat_ten = threading.Lock()  # chọn tên + đổi tên file là một bước: hai file trùng tên xong cùng lúc không đè nhau


def _loi_dung_luong(co: int, duoi: str) -> str | None:
    """Câu báo khi ổ chứa Kho không đủ chỗ; file phải đổi sang mp4 thì cần chỗ cho cả hai bản."""
    can = co * (1 if duoi in DUOI_MP4 else 2) + CHO_TRONG_DU
    con = lib.con_trong()
    if con is None or con >= can:
        return None
    return f"Ổ chứa Kho không đủ chỗ: còn {lib._so_gb(con)}, cần {lib._so_gb(can)}."


async def nhan_tep(luong, ten: str, co_khai: int | None = None, workflow_id: str | None = None) -> dict:
    """Nhận file từ `luong` (lặp bất đồng bộ từng khối byte). Trả {"status": "started", job_id} hoặc {"status": "exists", item}."""
    lib.require_library()
    duoi = Path(ten or "").suffix.lower()
    if duoi not in DUOI_NHAN:
        raise HTTPException(400, f"Định dạng file chưa được hỗ trợ (nhận {', '.join(d[1:] for d in DUOI_NHAN)}).")
    if not (shutil.which("ffprobe") and shutil.which("ffmpeg")):
        raise HTTPException(501, "Cần ffmpeg và ffprobe để nhận video từ máy.")
    if (co_khai or 0) > CO_TOI_DA:
        raise HTTPException(413, f"File quá lớn (tối đa {CO_TOI_DA // 1024 ** 3} GB).")
    loi = _loi_dung_luong(co_khai or 0, duoi)
    if loi:
        raise HTTPException(507, loi)

    tieu_de = luu._clean_text(Path(ten).stem.replace("_", " "), 300) or "video"
    job_id, _ = luu._new_job("", NEN_TANG, f"tep:cho:{tao_ma_moi()}", tieu_de, {"gan_quy_trinh": workflow_id} if workflow_id else None)
    job = lib._jobs[job_id]
    job["title"], job["status"] = tieu_de, "downloading"
    luu._ghi_nhat_ky(job, "Đang nhận file từ máy")
    thu_muc = lib.LIBRARY_DIR / lib._safe_name(NEN_TANG, "Khác", 30) / lib._safe_name(KENH, "Khác", 60)
    part = thu_muc / f"tai-len-{job_id}.part"
    bam, tong, dem, giao = hashlib.sha256(), 0, bytearray(), False
    try:
        thu_muc.mkdir(parents=True, exist_ok=True)
        with open(part, "wb") as f:
            def ghi(khoi: bytes) -> None:
                f.write(khoi)
                bam.update(khoi)

            async for khoi in luong:
                if job["cancel"]:
                    raise luu._Cancelled()
                tong += len(khoi)
                if tong > CO_TOI_DA:
                    raise HTTPException(413, f"File quá lớn (tối đa {CO_TOI_DA // 1024 ** 3} GB).")
                dem += khoi
                if len(dem) >= LO_GHI:
                    await run_in_threadpool(ghi, bytes(dem))
                    dem.clear()
                    luu._do_toc_do(job, tong, co_khai or 0)
                    if co_khai:
                        job["percent"] = min(99, round(tong * 100 / co_khai))
            await run_in_threadpool(ghi, bytes(dem))
        if not tong:
            raise HTTPException(400, "File rỗng.")
        if co_khai and tong != co_khai:
            raise HTTPException(400, "File tải lên bị thiếu, hãy thử lại.")
        khoa = f"tep:{bam.hexdigest()}"
        da_co = lib.find_by_key(khoa)
        if da_co:
            lib._jobs.pop(job_id, None)               # không phải lỗi, cũng không có gì được lưu: khỏi hiện ở "Lưu vào Kho gần đây"
            return {"status": "exists", "item": lib.public_item(da_co)}
        job["key"], job["status"] = khoa, "processing"
        threading.Thread(target=_dua_vao_kho, args=(job_id, part, duoi, khoa), daemon=True).start()
        giao = True
        return {"status": "started", "job_id": job_id}
    except (luu._Cancelled, ClientDisconnect):
        job["status"] = "cancelled"
        raise HTTPException(409, "Đã huỷ tải lên.") from None
    except HTTPException as e:
        job["status"], job["error"] = "error", str(e.detail)
        raise
    except OSError as e:
        job["status"], job["error"] = "error", f"Không ghi được file vào Kho: {str(e)[:200]}"
        raise HTTPException(500, job["error"]) from e
    finally:
        if not giao:
            if job["status"] in lib.ACTIVE_STATUSES:      # server tắt giữa chừng (CancelledError): không để tác vụ treo mãi
                job["status"] = "cancelled"
            _xoa(part)


def _xoa(p: Path) -> None:
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass                                              # còn sót thì `rac_kho.quet` thấy (đuôi .part)
    lib._prune_empty_dirs(p.parent)


def _do(path: Path) -> dict:
    """{hinh, tieng, rong, cao, giay, xoay} của file; ném RuntimeError nếu không phải video đọc được."""
    try:
        r = subprocess.run([shutil.which("ffprobe") or "ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=True)
        tt = json.loads(r.stdout)
    except (subprocess.SubprocessError, OSError, ValueError):
        raise RuntimeError("File không phải video hợp lệ hoặc đã hỏng.") from None
    cac = tt.get("streams") or []
    v = next((s for s in cac if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), None)
    a = next((s for s in cac if s.get("codec_type") == "audio"), None)
    if not v or not v.get("width") or not v.get("height"):
        raise RuntimeError("File không có hình (không phải video).")
    xoay = next((d["rotation"] for d in v.get("side_data_list") or [] if d.get("rotation") is not None), (v.get("tags") or {}).get("rotate") or 0)
    try:
        giay = float((tt.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        giay = None
    return {"hinh": v.get("codec_name"), "tieng": a and a.get("codec_name"), "rong": int(v["width"]), "cao": int(v["height"]),
            "giay": giay, "xoay": int(float(xoay))}


def _ffmpeg(doi_so: list, job: dict) -> bool:
    """Chạy ffmpeg, bỏ ngang được khi người dùng huỷ. True nếu thành công."""
    p = subprocess.Popen([shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *doi_so],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while True:
        try:
            return p.wait(timeout=0.5) == 0
        except subprocess.TimeoutExpired:
            if job["cancel"]:
                p.kill()
                p.wait()
                raise luu._Cancelled() from None


def _sang_mp4(part: Path, duoi: str, tt: dict, job: dict) -> Path:
    """File mp4 để đưa vào Kho: chính `part` khi đã là mp4, không thì bản đổi vỏ (chép luồng, nhanh); chỉ mã hoá lại khi mp4 không chứa được luồng hình.
    Video quay dọc bằng điện thoại chỉ ghi dấu xoay 90°, trong khi cỡ hình đọc bằng ffprobe vẫn là khung ngang: xoay thật luôn, không thì
    vùng che, khung cắt và phụ đề của các bước sau tính sai khung."""
    doc = tt["xoay"] % 180 != 0
    if duoi in DUOI_MP4 and not doc:
        return part
    ra = part.with_name(part.stem + ".mp4.part")
    tieng = ["-c:a", "copy"] if tt["tieng"] in TIENG_CHEP_DUOC else ["-c:a", "aac", "-b:a", "192k"]
    chung = ["-i", str(part), "-map", "0:V:0", "-map", "0:a:0?"]
    cuoi = ["-movflags", "+faststart", "-f", "mp4", str(ra)]
    try:
        if not doc and tt["hinh"] in HINH_CHEP_DUOC:
            luu._ghi_nhat_ky(job, "Đang đổi sang mp4")
            if _ffmpeg([*chung, "-c:v", "copy", *tieng, *cuoi], job):
                return ra
        luu._ghi_nhat_ky(job, "Đang mã hoá lại sang mp4 (video dài có thể mất nhiều phút)")
        if _ffmpeg([*chung, "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    *tieng, *cuoi], job):
            return ra
        raise RuntimeError("Không đổi được file sang mp4.")
    except BaseException:
        _xoa(ra)
        raise


def _dua_vao_kho(job_id: str, part: Path, duoi: str, khoa: str) -> None:
    """Kiểm file đã nhận, đổi sang mp4 nếu cần, đặt vào Kho và ghi chỉ mục."""
    job = lib._jobs[job_id]
    tam = {part}
    try:
        luu._ghi_nhat_ky(job, "Đang kiểm tra video")
        mp4 = _sang_mp4(part, duoi, _do(part), job)
        tam.add(mp4)
        tt = _do(mp4)
        if job["cancel"]:
            raise luu._Cancelled()
        item_id = tao_ma_moi()
        with _khoa_dat_ten:
            rel = lib._rel_for(NEN_TANG, KENH, job["title"], "mp4", item_id)
            final = lib.LIBRARY_DIR / rel
            os.replace(mp4, final)
        tam.add(final)                                    # chưa vào chỉ mục thì lỗi phải dọn cả file này
        thumb = final.with_suffix(".jpg")
        co_anh = luu._frame_thumb(final, thumb)
        item = {
            "id": item_id, "key": khoa, "url": "", "platform": NEN_TANG, "title": job["title"], "channel": KENH, "channel_url": None,
            "description": "", "duration": tt["giay"], "width": tt["rong"], "height": tt["cao"], "fps": None,
            "ext": "mp4", "audio_rel": None, "audio_ext": None, "rel": rel,
            "thumb_rel": thumb.relative_to(lib.LIBRARY_DIR).as_posix() if co_anh else None, "size": final.stat().st_size,
            "added_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        }
        luu._gan_quy_trinh_da_chon(item, job)
        try:
            with lib._index_lock:
                items = lib._load_index()
                if any(i.get("key") == khoa for i in items):      # cùng một file được gửi hai lần cùng lúc
                    raise RuntimeError("Video này vừa được lưu vào Kho ở một lượt tải lên khác.")
                items.append(item)
                lib._save_index(items)
        except BaseException:
            tam.add(thumb)
            raise
        tam.discard(final)
        job["item"] = lib.public_item(item)
        job["percent"] = 100
        luu._ghi_nhat_ky(job, "Đã lưu xong")
        job["status"] = "done"
        lib.bao_muc_moi(item_id)
    except luu._Cancelled:
        job["status"] = "cancelled"
    except HTTPException as e:
        job["status"], job["error"] = "error", str(e.detail)
    except Exception as e:
        job["status"], job["error"] = "error", f"Không lưu được video vào Kho: {str(e)[:200]}"
    finally:
        for p in tam:
            _xoa(p)
