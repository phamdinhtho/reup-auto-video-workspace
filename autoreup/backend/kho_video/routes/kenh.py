"""/api/profiles: kênh đã lưu"""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.kho_video.models.kho import ProfileCreate
from backend.ai.services.dich import translate_texts
from backend.tai_ve.services.nen_tang import nhan_dien_nen_tang
from backend.kho_video.services.kenh import PROFILES_MAX, PROFILE_LIST_UNSUPPORTED, PROFILE_OFFSET_MAX, PROFILE_VIDEOS_MAX, _load_profiles, _profiles_lock, _save_profiles, browse_profile_videos, fetch_profile_info, normalize_profile_url, resolve_video_channel
from backend.database.luu_tru import tao_ma_moi


router = APIRouter()


@router.get("/api/profiles")
async def api_profiles_list():
    return {"profiles": _load_profiles()}


@router.get("/api/profiles/stats")
async def lay_thong_ke_kenh():
    """Thống kê từng kênh (video trong Kho, chưa xử lý/lỗi, đã quét tới đâu, lần lấy cuối, có trong Lịch không).
    Chỉ đọc dữ liệu cục bộ, không gọi nền tảng."""
    from backend.kho_video.services import kho, thong_ke_kenh
    if not kho.LIBRARY_ENABLED:
        return {"stats": {}}
    return {"stats": await run_in_threadpool(thong_ke_kenh.chup_thong_ke)}


@router.post("/api/profiles")
async def api_profiles_create(req: ProfileCreate):
    platform, url = normalize_profile_url(req.url.strip())
    with _profiles_lock:
        existing = next((p for p in _load_profiles() if p.get("url") == url), None)
    if existing:
        return existing

    name = (req.name or "").strip()[:100]
    avatar = (req.avatar or "").strip()
    if not name or not avatar:
        info = await run_in_threadpool(fetch_profile_info, platform, url)
        name = name or (info.get("name") or "").strip()[:100]
        avatar = avatar or info.get("avatar") or ""
    if not name:
        name = url.rstrip("/").rsplit("/", 1)[-1]           # tạm lấy phần cuối của link
    profile = {
        "id": tao_ma_moi(),
        "platform": platform,
        "name": name,
        "url": url,
        "avatar": avatar if avatar.startswith("https://") and len(avatar) <= 500 else None,
        "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "last_checked_at": None,
        "seen_ids": [],
    }
    with _profiles_lock:
        profiles = _load_profiles()
        existing = next((p for p in profiles if p.get("url") == url), None)
        if existing:
            return existing
        if len(profiles) >= PROFILES_MAX:
            raise HTTPException(400, f"Tối đa {PROFILES_MAX} profile")
        profiles.append(profile)
        _save_profiles(profiles)
    return profile


@router.post("/api/profiles/resolve")
async def api_profiles_resolve(req: ProfileCreate):
    """Tìm kênh từ một link bất kỳ: link kênh thì trả lại luôn (kind=channel, không gọi mạng); link video thì lấy người
    đăng qua yt-dlp (kind=video). `saved` là profile đã lưu cùng link kênh, nếu có. Chưa lưu gì."""
    url = req.url.strip()
    platform = nhan_dien_nen_tang(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc nền tảng được hỗ trợ")
    kind, name, video = "channel", None, None
    try:
        platform, canon = normalize_profile_url(url)
    except HTTPException:
        found = await run_in_threadpool(resolve_video_channel, platform, url)
        canon, name, kind = found["url"], found["name"], "video"
        video = {"title": found.get("title"), "thumbnail": found.get("thumbnail")}
    with _profiles_lock:
        saved = next((p for p in _load_profiles() if p.get("url") == canon), None)
    return {"kind": kind, "platform": platform, "url": canon, "name": name or (saved or {}).get("name"), "saved": saved, "video": video}


@router.post("/api/profiles/{pid}/refresh")
async def api_profiles_refresh(pid: str):
    """Bổ sung avatar (và tên, nếu tên chỉ là phần cuối của link) cho một kênh đã lưu còn thiếu. Không đổi gì khi
    nền tảng không cho lấy hoặc đang bị chặn; luôn trả về profile hiện tại."""
    with _profiles_lock:
        profile = next((p for p in _load_profiles() if p.get("id") == pid), None)
    if not profile:
        raise HTTPException(404, "Không tìm thấy profile")
    if profile.get("avatar"):
        return profile
    if nhan_dien_nen_tang(profile.get("url", "")) != profile.get("platform"):   # file bị sửa tay
        raise HTTPException(400, "Profile không hợp lệ")
    info = await run_in_threadpool(fetch_profile_info, profile["platform"], profile["url"])
    avatar = (info.get("avatar") or "").strip()
    if not (avatar.startswith("https://") and len(avatar) <= 500):
        return profile
    with _profiles_lock:
        profiles = _load_profiles()
        cur = next((p for p in profiles if p.get("id") == pid), None)
        if not cur:
            raise HTTPException(404, "Không tìm thấy profile")
        cur["avatar"] = avatar
        tail = cur.get("url", "").rstrip("/").rsplit("/", 1)[-1]
        name = (info.get("name") or "").strip()[:100]
        if name and (not cur.get("name") or cur.get("name") == tail):
            cur["name"] = name
        _save_profiles(profiles)
        return cur


@router.post("/api/profiles/{pid}/translate-name")
async def api_profiles_translate_name(pid: str):
    """Dịch tên kênh sang tiếng Việt (chuỗi dịch của app: DeepSeek web → API key → Google) rồi lưu ở `name_vi` cạnh tên gốc, để giao diện
    hiện tên Việt mà vẫn giữ tên gốc. Tên đã là tiếng Việt/giữ nguyên sau khi dịch thì không lưu gì. Trả profile hiện tại."""
    with _profiles_lock:
        profile = next((p for p in _load_profiles() if p.get("id") == pid), None)
    if not profile:
        raise HTTPException(404, "Không tìm thấy profile")
    name = (profile.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "Kênh chưa có tên để dịch")
    # note chỉ có tác dụng khi dịch bằng AI: tên riêng thì dịch theo nghĩa, ngắn gọn, không giải thích
    kq = (await run_in_threadpool(translate_texts, [name], "vi", None, "Đây là TÊN một kênh/tài khoản mạng xã hội: dịch theo nghĩa, tự nhiên, ngắn gọn, giữ nguyên chữ AI và tên riêng, không giải thích."))[0]
    if kq.get("error"):
        raise HTTPException(422, "Không dịch được tên kênh lúc này (chưa có trình dịch nào dùng được), thử lại sau")
    name_vi = " ".join(str(kq.get("text") or "").split())[:100]
    if not name_vi or name_vi.casefold() == name.casefold():
        return profile                                           # đã là tiếng Việt hoặc không có gì để đổi
    with _profiles_lock:
        profiles = _load_profiles()
        cur = next((p for p in profiles if p.get("id") == pid), None)
        if not cur:
            raise HTTPException(404, "Không tìm thấy profile")
        cur["name_vi"] = name_vi
        _save_profiles(profiles)
        return cur


@router.delete("/api/profiles/{pid}")
async def api_profiles_delete(pid: str):
    with _profiles_lock:
        profiles = _load_profiles()
        kept = [p for p in profiles if p.get("id") != pid]
        if len(kept) == len(profiles):
            raise HTTPException(404, "Không tìm thấy profile")
        _save_profiles(kept)
    return {"ok": True}


@router.get("/api/profiles/{pid}/videos")
async def api_profile_videos(
    pid: str,
    limit: int = Query(12, ge=1, le=PROFILE_VIDEOS_MAX),
    offset: int = Query(0, ge=0, le=PROFILE_OFFSET_MAX),   # con trỏ: 0 hoặc `next_offset` của lần trước
    sort: str = Query("new", pattern="^(new|popular|saved)$"),
    year: int = Query(0, ge=0, le=2100),                   # 0 = mọi năm
):
    profile = next((p for p in _load_profiles() if p.get("id") == pid), None)
    if not profile:
        raise HTTPException(404, "Không tìm thấy profile")
    if profile.get("platform") in PROFILE_LIST_UNSUPPORTED:
        raise HTTPException(501, PROFILE_LIST_UNSUPPORTED[profile["platform"]])
    if nhan_dien_nen_tang(profile.get("url", "")) != profile.get("platform"):   # file bị sửa tay
        raise HTTPException(400, "Profile không hợp lệ")
    try:
        result = await run_in_threadpool(browse_profile_videos, profile, limit, offset, sort, year)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(422, f"Không lấy được video của kênh: {e}")
    # `has_more`, `next_offset` do service tính (con trỏ vào danh sách thô); `stale_at`: Bilibili đang chặn, danh sách là bản nhớ cũ
    return {"profile": profile, **result}
