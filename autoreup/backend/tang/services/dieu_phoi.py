"""Bảng điều phối theo QUY TRÌNH LỚN (người dùng 20/11/2026: "1 quy trình lớn gồm 3 quy trình nhỏ là lấy video vào kho, xử lý video và
đăng thành phẩm; màn hình hiện tại nếu 1 quy trình lỗi không biết được? làm sao mà tự động hoá").

Mỗi quy trình theo lịch (tầng 2) là MỘT quy trình lớn, ghép với:
- khâu Lấy video: việc `crawl_mot_kenh` của tầng Lưu trữ có kênh thuộc NGUỒN của quy trình (nguồn "Nền tảng/Kênh" khớp kênh đã lưu theo tên, hoặc
  theo kênh đã lưu của các video trong Kho thuộc nguồn đó; nguồn "Nền tảng" = mọi kênh đã lưu của nền tảng) và việc `quet_kenh` (mọi kênh bật ở tab Lịch);
- khâu Xử lý: lịch riêng của quy trình và việc `chay_quy_trinh` trỏ tới nó;
- khâu Đăng: việc `dang_thanh_pham` lọc đúng tên quy trình (hoặc không lọc = mọi quy trình) và các thành phẩm của quy trình.
Mỗi khâu có trạng thái `loi` | `cho` | `nghi` | `tot` kèm lý do (một câu đủ để biết phải làm gì) và gợi ý hành động. `nghi` = khâu đang đợi khâu TRƯỚC
(không có video để xử lý, không có thành phẩm để đăng): vẫn hiện lý do nhưng KHÔNG kéo cả quy trình thành "Đang chờ", vì nguyên nhân gốc (kênh hết video
mới, chưa có việc lấy video...) đã được báo ở khâu gây ra nó; nếu khâu trước vẫn có việc thì chuỗi vẫn đang chạy bình thường. `ly_do` có thể kèm ghi chú
không đổi trạng thái (kênh nguồn cũ không còn trong Kênh đã lưu). Trạng thái quy trình lớn là khâu tệ nhất trong loi > cho > tot (`nghi` tính như tot);
`nghen` là khâu cần sửa trước (`khau_nghen`), `tu_dong` cho biết cả ba khâu đã có lịch bật chưa. Việc lịch không thuộc quy trình nào nằm ở `viec_le`.
CHỈ ĐỌC: không chạy, không bật, không sửa gì (hành động `tao_viec` chỉ là gợi ý để giao diện mở sẵn hộp thoại, người dùng tự lưu)."""

import json
import time
from urllib.parse import quote

from backend.he_thong.services import lich_tang
from backend.tang.services import ten_viec

MUC = {"tot": 0, "cho": 1, "loi": 2}
MUC_KHAU = {"tot": 0, "nghi": 0, "cho": 1, "loi": 2}
GAN_DAU_RA = {"dang": 0, "xu_ly": 1, "lay_video": 2}   # thứ tự xét khâu nghẽn cùng mức: khâu gần đầu ra (bài đăng) trước
LAY_MAC_DINH = 2                     # số video mỗi lần của việc lấy video gợi ý tạo


def _gio(t) -> str:
    if not t:
        return ""
    lt = time.localtime(float(t))
    return time.strftime("%H:%M", lt) + ("" if time.strftime("%Y%m%d", lt) == time.strftime("%Y%m%d") else time.strftime(" %d/%m", lt))


def _ket_qua(lan: dict | None) -> dict:
    """`ket_qua` của một lần chạy việc lịch (lưu dạng chuỗi JSON) thành dict; không đọc được thì {}."""
    raw = (lan or {}).get("ket_qua")
    if isinstance(raw, dict):
        return raw
    try:
        o = json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        return {}
    return o if isinstance(o, dict) else {}


def _khau(ma: str, ten: str, loi: list, cho: list, tom_tat: str, viec: list, hanh_dong: list, so: dict | None = None, nghi: list | None = None,
          ghi_chu: list | None = None) -> dict:
    """`ghi_chu`: điều nên biết nhưng không làm khâu thành Đang chờ (đứng cuối `ly_do`)."""
    nghi = nghi or []
    trang_thai = "loi" if loi else "cho" if cho else "nghi" if nghi else "tot"
    return {"ma": ma, "ten": ten, "trang_thai": trang_thai, "ly_do": loi + cho + nghi + (ghi_chu or []), "tom_tat": tom_tat, "viec": viec,
            "hanh_dong": hanh_dong, "so": so or {}, "tu_dong": any(v.get("bat") for v in viec)}


def _ten_kenh_hien(p: dict) -> str:
    return p.get("name_vi") or p.get("name") or p.get("id") or "kênh"


# ---------------------------------------------------------------- khâu 1: lấy video vào Kho
def kenh_nguon(w: dict, profiles: list, items: list) -> list:
    """[{nguon, profile}] các kênh nguồn của quy trình; `profile` None khi kênh chưa có trong Kênh đã lưu (không tự lấy video được)."""
    from backend.tu_dong_hoa.services import quy_trinh
    ra, da = [], set()

    def them(nguon, p):
        khoa = p["id"] if p else nguon
        if khoa not in da:
            da.add(khoa)
            ra.append({"nguon": nguon, "profile": p})

    for s in w.get("sources") or []:
        nt, _, kn = str(s).partition("/")
        if not kn:                                        # cả một nền tảng: mọi kênh đã lưu của nó
            for p in profiles:
                if (p.get("platform") or "") == nt:
                    them(f"{nt}/{p.get('name') or ''}", p)
            continue
        p = next((p for p in profiles if (p.get("platform") or "") == nt and (p.get("name") or "") == kn), None)
        if p is None:                                     # kênh đổi tên: tìm theo kênh đã lưu của video trong Kho thuộc nguồn này
            pid = next((i.get("profile_id") for i in items if i.get("profile_id") and (i.get("platform") or "Khác") == nt
                        and quy_trinh._ten_kenh(i) == kn), None)
            p = next((x for x in profiles if x.get("id") == pid), None)
        them(s, p)
    for c in (w.get("crawl") or {}).get("profiles") or []:   # danh sách kênh cũ của quy trình (chỉ còn là nguồn); kênh đã xoá thì bỏ
        pid = c.get("id") if isinstance(c, dict) else c
        p = next((x for x in profiles if x.get("id") == pid), None)
        if p:
            them(f"{p.get('platform') or ''}/{p.get('name') or ''}", p)
    return ra


def _khau_lay(w: dict, kenh: list, viec_luu_tru: list) -> dict:
    loi, cho, hd, viec, ghi_chu = [], [], [], [], []
    quet = [v for v in viec_luu_tru if v["loai"] == "quet_kenh"]
    tu_dong = bool(kenh) or any(v["bat"] for v in quet)       # mọi kênh nguồn ĐÃ LƯU đều có việc lấy video đang bật
    co_tu_lay = False                                          # ít nhất một kênh nguồn đã lưu đang tự lấy video mới
    chua_luu = []
    con = (w.get("stats") or {}).get("pending") or 0
    luu_gan, da_chay, bi_chan = 0, False, []
    if not kenh and not quet:
        cho.append("Quy trình chưa có kênh nguồn nào trong Kênh đã lưu: không có gì để tự lấy video")
        hd.append({"kieu": "lien_ket", "nhan": "Mở Kênh đã lưu", "href": "saved.html"})
    for k in kenh:
        p = k["profile"]
        if p is None:
            chua_luu.append(k["nguon"])
            continue
        ten = _ten_kenh_hien(p)
        vs = [v for v in viec_luu_tru if v["loai"] == "crawl_mot_kenh" and (v.get("tham_so") or {}).get("profile_id") == p["id"]]
        viec += [v for v in vs if v not in viec]
        if any(v["bat"] for v in vs + quet):
            co_tu_lay = True
        else:
            tu_dong = False
        if not vs and not any(v["bat"] for v in quet):
            cho.append(f"Chưa có việc lấy video cho kênh {ten}")
            hd.append({"kieu": "tao_viec", "tang": "luu_tru", "loai": "crawl_mot_kenh",
                       "ten": ten_viec.ten_viec(w.get("name") or "", f"{p.get('platform') or ''} {ten}"),
                       "tham_so": {"profile_id": p["id"], "limit": LAY_MAC_DINH, "tu_bo_sung": True, "nguong": 2, "bo_qua_khi_du": True},
                       "nhan": f"Tạo việc lấy video cho {ten}"})
        elif vs and not any(v["bat"] for v in vs) and not any(v["bat"] for v in quet):
            cho.append(f"Việc lấy video của kênh {ten} đang tắt")
    # Kênh nguồn không có trong Kênh đã lưu thì không tự lấy video mới được. Quy trình còn kênh khác đang tự lấy thì dây chuyền vẫn khép kín: thường là
    # kênh nguồn CŨ đã xoá khỏi Kênh đã lưu, chỉ còn để xử lý nốt video của nó trong Kho (09/12/2026, «Thơ Phạm Review»: kênh 我ai动漫_ đã thay bằng
    # 帧燃忆漫馆, video cũ đã xử lý và dọn hết, mà khâu vẫn "Đang chờ" và "Thiếu 1 khâu"), nên chỉ ghi chú. Không còn kênh nào tự lấy thì là Đang chờ.
    if chua_luu and co_tu_lay:
        ghi_chu.append(f"Kênh {', '.join(chua_luu)} không có trong Kênh đã lưu nên không tự lấy video mới (video sẵn có trong Kho vẫn được xử lý); "
                       "không dùng kênh này nữa thì bỏ khỏi Nguồn của quy trình")
    elif chua_luu:
        tu_dong = False
        cho += [f"Kênh {n} chưa có trong Kênh đã lưu nên không tự lấy video được" for n in chua_luu]
        hd.append({"kieu": "lien_ket", "nhan": "Mở Kênh đã lưu", "href": "saved.html"})
    for v in viec + quet:
        lc = v.get("lan_cuoi")
        if not lc:
            continue
        if lc.get("trang_thai") == "loi":
            loi.append(f"«{v['ten']}» lỗi lúc {_gio(lc.get('bat_dau'))}: {(lc.get('loi') or 'không rõ')[:200]}")
        elif lc.get("trang_thai") == "xong":
            da_chay = True
            kq = _ket_qua(lc)
            luu_gan += (kq.get("luu") or 0) + ((kq.get("bo_sung") or {}).get("luu") or 0)
            if kq.get("trang_thai") in ("du_video_kho", "o_dia_day"):     # lần lấy bị giới hạn tồn / ổ gần đầy chặn, không phải kênh hết video
                bi_chan.append((kq["trang_thai"], kq.get("ghi_chu") or ""))
            if (kq.get("bo_sung") or {}).get("loi"):
                loi.append(f"«{v['ten']}» lấy thêm video cũ lỗi: {kq['bo_sung']['loi'][:200]}")
    viec += [v for v in quet if v not in viec]
    if not loi and da_chay and not luu_gan and not con:
        chua_bat = [v for v in viec if v["loai"] == "crawl_mot_kenh" and v["bat"] and not (v.get("tham_so") or {}).get("tu_bo_sung")]
        het = [v for v in viec if (_ket_qua(v.get("lan_cuoi")).get("bo_sung") or {}).get("het")]
        if bi_chan and bi_chan[0][0] == "o_dia_day":
            cho.append(f"Lần lấy gần nhất không lấy video vì ổ chứa Kho gần đầy: {bi_chan[0][1]}")
        elif bi_chan:
            cho.append(f"Lần lấy gần nhất không lấy video vì giới hạn tồn Kho: {bi_chan[0][1]} "
                       "Lần lấy sau sẽ tự lấy khi số video chờ xuống dưới giới hạn")
        elif chua_bat:
            cho.append("Kênh không có video mới: lần lấy gần nhất lưu 0 video và Kho đã hết video chờ xử lý. "
                       "Bật «Tự lấy thêm video cũ» để lấy tiếp các video cũ hơn của kênh")
            hd.append({"kieu": "sua_viec", "tang": "luu_tru", "id": chua_bat[0]["id"], "nhan": "Bật tự lấy thêm video cũ"})
        elif het:
            cho.append("Kênh không còn video mới hay cũ nào chưa lấy: đã quét hết kênh. Thêm kênh nguồn khác cho quy trình")
            hd.append({"kieu": "lien_ket", "nhan": "Mở quy trình", "href": f"schedule.html?wf={quote(w.get('name') or '')}"})
        else:
            cho.append("Kênh không có video mới: lần lấy gần nhất lưu 0 video và Kho đã hết video chờ xử lý")
    tom = f"Kho còn {con} video chờ xử lý" + (f" · lần lấy gần nhất lưu {luu_gan} video" if da_chay else "")
    k = _khau("lay_video", "Lấy video vào Kho", loi, cho, tom, viec, hd, {"con_cho": con, "luu_gan": luu_gan}, ghi_chu=ghi_chu)
    k["tu_dong"] = tu_dong
    return k


# ---------------------------------------------------------------- khâu 2: xử lý video
def _khau_xu_ly(w: dict, active: str | None, viec_xu_ly: list) -> dict:
    loi, cho, hd, nghi = [], [], [], []
    st = w.get("stats") or {}
    vs = [v for v in viec_xu_ly if v["loai"] == "chay_quy_trinh" and (v.get("tham_so") or {}).get("workflow_id") == w["id"]]
    # Từ 29/11/2026 lịch tự chạy của quy trình CHỈ là việc «Chạy quy trình» (lịch riêng đã chuyển sang và không còn chạy, `quy_trinh._tick`)
    tu_chay = any(v["bat"] for v in vs)
    ke_tiep = min((v["lan_toi"] for v in vs if v["bat"] and v.get("lan_toi")), default=None)
    # `run` là lần chạy GẦN NHẤT kể cả đã xong (status done / cancelled...), nên chỉ tính khi nó còn "running"; trước 26/11/2026 có `run` là coi
    # đang chạy, nên một lần chạy tự động vừa kết thúc ngay (đủ thành phẩm chờ đăng) vẫn hiện "Đang xử lý" ở Dây chuyền mãi.
    dang_chay = active == w["id"] or (w.get("run") or {}).get("status") == "running"
    h = next((x for x in w.get("history") or [] if x.get("status") not in ("running",)), None)
    tam_dung = w.get("tam_dung")                               # {luc} khi người dùng bấm Tạm dừng (`quy_trinh.tam_dung`)
    if (st.get("failed") or 0) > 0:
        loi.append(f"{st['failed']} video lỗi đã hết lượt thử: xem lý do ở trang Kết quả video rồi làm lại hoặc loại bỏ")
        hd.append({"kieu": "lien_ket", "nhan": "Xem video lỗi", "href": "ket-qua.html#loi"})
    if h and h.get("status") == "error":
        loi.append(f"Lần chạy {_gio(h.get('started_at'))} dừng vì lỗi: {(h.get('error') or 'không rõ')[:200]}")
    elif h and (h.get("failed") or 0) > 0:
        e = next((i.get("error") for i in h.get("items") or [] if i.get("status") == "error" and i.get("error")), "")
        loi.append(f"Lần chạy {_gio(h.get('started_at'))} lỗi {h['failed']} video" + (f": {e[:200]}" if e else ""))
        hd.append({"kieu": "lien_ket", "nhan": "Xem video lỗi", "href": "ket-qua.html#loi"})
    if tam_dung:
        cho.append("Quy trình đang tạm dừng: lịch tự chạy dừng cho tới khi bấm Chạy tiếp (Việc lịch › Xử lý video)")
        hd.append({"kieu": "lien_ket", "nhan": "Mở quy trình", "href": f"schedule.html?wf={quote(w.get('name') or '')}"})
    if not tu_chay:
        if vs:
            cho.append("Việc lịch «Chạy quy trình» của quy trình này đang tắt")
            hd.append({"kieu": "sua_viec", "tang": "xu_ly", "id": vs[0]["id"], "nhan": "Bật việc lịch"})
        else:
            cho.append("Quy trình chưa có việc lịch «Chạy quy trình» nên không tự chạy")
            hd.append({"kieu": "lien_ket", "nhan": "Mở quy trình", "href": f"schedule.html?wf={quote(w.get('name') or '')}"})
    if not dang_chay and not (st.get("pending") or 0):
        nghi.append("Không có video chờ xử lý: đang chờ khâu Lấy video đưa video mới vào Kho")
    if dang_chay:
        it = next((i for i in (w.get("run") or {}).get("items") or [] if i.get("status") == "running"), None)
        tom = "Đang xử lý" + (f": {(it.get('title') or '')[:60]}" + (f" · {it['stage'][:60]}" if it.get("stage") else "") if it else "")
    else:
        bits = [f"Còn {st.get('pending') or 0} video chờ"]
        if tam_dung:                                            # việc lịch vẫn có giờ chạy kế tiếp nhưng tới giờ sẽ không xử lý gì (`tang_xu_ly`)
            luc = tam_dung.get("luc") if isinstance(tam_dung, dict) else None
            bits.append("tạm dừng" + (f" từ {_gio(luc)}" if luc else ""))
        elif tu_chay and ke_tiep:
            bits.append(f"chạy kế tiếp {_gio(ke_tiep)}")
        if h:
            bits.append(f"lần trước {_gio(h.get('started_at'))} xong {h.get('ok') or 0} video")
        tom = " · ".join(bits)
    k = _khau("xu_ly", "Xử lý video", loi, cho, tom, vs, hd,
              {"cho": st.get("pending") or 0, "loi": st.get("failed") or 0, "thu_lai": st.get("retry") or 0, "xong": st.get("done") or 0, "dang_chay": dang_chay,
               "tam_dung": bool(tam_dung)}, nghi)
    k["tu_dong"] = tu_chay
    return k


# ---------------------------------------------------------------- khâu 3: đăng thành phẩm
def _phan_loai_thanh_pham(tp: list) -> dict:
    """Chia thành phẩm CHƯA Hoàn thành của một quy trình: đăng lỗi cần người xem / đang đăng / chờ đăng (đủ điều kiện) / chưa đủ điều kiện."""
    from backend.kho_video.services import kho
    from backend.tang.services import san_sang, tang_studio
    from backend.tu_dong_hoa.services import dang_trinh_duyet
    ra = {"loi_dang": [], "dang_dang": [], "cho_dang": [], "chua_du": []}
    for m in tp:
        pub = m.get("publish") or {}
        if dang_trinh_duyet.dang_cho_muc(m["id"]):
            ra["dang_dang"].append(m)
        elif (pub.get("error") or pub.get("status") == "error") and not dang_trinh_duyet.loi_an_toan(pub):
            ra["loi_dang"].append(m)
        elif kho.mat_file(m) or not tang_studio._can_dang(m):
            continue
        else:
            ok, ly_do = san_sang.kiem_tra(m["id"])
            if ok:
                ra["cho_dang"].append(m)
            else:
                ra["chua_du"].append((m, ly_do))
    return ra


def _khau_dang(w: dict, viec_studio: list, items: list) -> dict:
    loi, cho, hd, nghi = [], [], [], []
    ten_qt = w.get("name") or ""
    vs = [v for v in viec_studio if v["loai"] == "dang_thanh_pham" and (not (v.get("tham_so") or {}).get("quy_trinh") or v["tham_so"]["quy_trinh"] == ten_qt)]
    bat = [v for v in vs if v["bat"]]
    tp = [m for m in items if (m.get("product") or {}).get("workflow") == ten_qt and not m.get("completed") and not m.get("archived") and not m.get("excluded")]
    pl = _phan_loai_thanh_pham(tp)
    for v in vs:
        lc = v.get("lan_cuoi") or {}
        if lc.get("trang_thai") == "loi":
            loi.append(f"«{v['ten']}» lỗi lúc {_gio(lc.get('bat_dau'))}: {(lc.get('loi') or 'không rõ')[:200]}")
        elif lc.get("trang_thai") == "xong" and _ket_qua(lc).get("loi"):
            loi.append(f"«{v['ten']}» lúc {_gio(lc.get('bat_dau'))} không đăng được: {str(_ket_qua(lc)['loi'][0])[:200]}")
    if pl["loi_dang"]:
        loi.append(f"{len(pl['loi_dang'])} thành phẩm đăng lỗi, cần kiểm tra ở Kho (bài có thể đã lên): «{(pl['loi_dang'][0].get('title') or '')[:60]}»")
        hd.append({"kieu": "lien_ket", "nhan": "Mở thành phẩm ở Kho", "href": f"library.html?open={pl['loi_dang'][0]['id']}#product"})
    if not vs:
        cho.append(f"Chưa có việc đăng cho quy trình này" + (f": {len(pl['cho_dang'])} thành phẩm đang chờ mà không ai đăng" if pl["cho_dang"] else ""))
        hd.append({"kieu": "tao_viec", "tang": "studio", "loai": "dang_thanh_pham", "ten": ten_viec.ten_viec(ten_qt) or "Đăng thành phẩm",
                   "tham_so": {"quy_trinh": ten_qt, "limit": 1, "dich_ids": [], "nhan_ai": False}, "nhan": "Tạo việc đăng"})
    elif not bat:
        cho.append("Việc đăng của quy trình này đang tắt")
    if pl["chua_du"]:
        m, ly_do = pl["chua_du"][0]
        cho.append(f"{len(pl['chua_du'])} thành phẩm chưa đủ điều kiện vào hàng chờ Studio" + (f": {str(ly_do[0])[:160]}" if ly_do else ""))
        hd.append({"kieu": "lien_ket", "nhan": "Xem các bước còn thiếu", "href": f"ket-qua.html?id={m['id']}"})
    if not pl["cho_dang"] and not pl["dang_dang"] and not pl["chua_du"] and not pl["loi_dang"]:
        nghi.append("Không có thành phẩm chờ đăng: đang chờ khâu Xử lý làm xong video mới")
    bits = [f"{len(pl['cho_dang'])} thành phẩm chờ đăng"]
    if pl["dang_dang"]:
        bits.append(f"{len(pl['dang_dang'])} đang đăng")
    ke = sorted(v["lan_toi"] for v in bat if v.get("lan_toi"))
    if ke:
        bits.append(f"đăng kế tiếp {_gio(ke[0])}")
    lc = max((v.get("lan_cuoi") for v in vs if v.get("lan_cuoi")), key=lambda l: l.get("bat_dau") or 0, default=None)
    if lc and lc.get("trang_thai") == "xong":
        bits.append(f"lần trước {_gio(lc.get('bat_dau'))} xếp đăng {_ket_qua(lc).get('xep') or 0} video")
    return _khau("dang", "Đăng thành phẩm", loi, cho, " · ".join(bits), vs, hd,
                 {"cho_dang": len(pl["cho_dang"]), "dang_dang": len(pl["dang_dang"]), "chua_du": len(pl["chua_du"]), "loi_dang": len(pl["loi_dang"])}, nghi)


# ---------------------------------------------------------------- nhịp xử lý / đăng
def _gio_khung(bat, tu, den) -> float:
    """Số giờ mỗi ngày của khung giờ chạy ("06:00" đến "21:00" = 15; qua nửa đêm được); không bật / sai thì 24."""
    if not bat or not tu or not den:
        return 24.0
    try:
        a = int(tu[:2]) * 60 + int(tu[3:5])
        b = int(den[:2]) * 60 + int(den[3:5])
    except (TypeError, ValueError):
        return 24.0
    return ((b - a) % 1440 or 1440) / 60


def _lan_moi_ngay_viec(v: dict) -> float:
    """Số lần chạy mỗi ngày của một việc lịch theo tầng đang BẬT (hằng ngày = 1; mỗi N giờ = số giờ khung / N, ít nhất 1)."""
    if not v.get("bat"):
        return 0.0
    if v.get("che_do") == "hang_ngay":
        return 1.0
    moi = float(v.get("moi_gio") or 0)
    return max(1.0, _gio_khung(v.get("khung_bat"), v.get("khung_tu"), v.get("khung_den")) / moi) if moi > 0 else 0.0


def nhip(w: dict, viec_xu_ly: list, viec_studio: list) -> dict:
    """Nhịp TỐI ĐA theo lịch (27/11/2026, người dùng muốn thấy cân bằng xử lý / đăng): {xu_ly, dang} video mỗi ngày, `dang_chung` = có việc đăng không lọc
    quy trình (đăng cho mọi quy trình, nên số đăng là chia chung). Xử lý = các việc "Chạy quy trình" của tầng Xử lý x `limit` (lịch riêng của quy trình không
    còn chạy từ 29/11/2026, `quy_trinh._tick`); đăng = các việc "Đăng thành phẩm" đang bật của quy trình x số thành phẩm mỗi lần. Là trần theo lịch: máy chạy
    một quy trình một lúc, giới hạn tồn Kho và ổ đĩa có thể làm thấp hơn. Quy trình đang tạm dừng thì xử lý = 0: việc lịch tới giờ vẫn chạy nhưng không xử lý
    video nào (`tang_xu_ly`), nên Dự trữ ở Dây chuyền không tính video chờ như đang bị dùng hết."""
    limit = int(w.get("limit") or 5)
    lan = 0.0 if w.get("tam_dung") else sum(_lan_moi_ngay_viec(v) for v in viec_xu_ly
                                            if v["loai"] == "chay_quy_trinh" and (v.get("tham_so") or {}).get("workflow_id") == w["id"])
    ten = w.get("name") or ""
    dang, chung = 0.0, False
    for v in viec_studio:
        ts = v.get("tham_so") or {}
        if v["loai"] != "dang_thanh_pham" or (ts.get("quy_trinh") and ts["quy_trinh"] != ten):
            continue
        dang += _lan_moi_ngay_viec(v) * int(ts.get("limit") or 1)
        chung = chung or (bool(v.get("bat")) and not ts.get("quy_trinh"))
    return {"xu_ly": round(lan * limit, 1), "dang": round(dang, 1), "dang_chung": chung}


# ---------------------------------------------------------------- ghép
def _khau_dang_chay(k: dict) -> bool:
    """Khâu đang làm việc ngay lúc này (cùng luật với `khauDangChay` của autoreup-web): Xử lý đang chạy quy trình, Đăng có video đang đăng, hoặc một
    việc lịch của khâu đang chạy."""
    if k["ma"] == "xu_ly" and k["so"].get("dang_chay"):
        return True
    if k["ma"] == "dang" and (k["so"].get("dang_dang") or 0) > 0:
        return True
    return any((v.get("lan_cuoi") or {}).get("trang_thai") == "chay" for v in k["viec"])


def khau_nghen(khau: list, bo_dang_chay: bool = True) -> dict | None:
    """Khâu cần sửa trước của một quy trình lớn, None khi không khâu nào Lỗi / Đang chờ. Lỗi trước Đang chờ; CÙNG MỨC thì khâu gần đầu ra trước
    (Đăng → Xử lý → Lấy video): video tồn giữa các khâu làm đệm cho khâu đứng trước, còn khâu sau đứng là hết thành phẩm / bài đăng ngay. Trước 09/12/2026
    lấy khâu ĐẦU TIÊN nên «Thơ Phạm Review» tạm dừng xử lý (9 video chờ, 0 thành phẩm chờ đăng) mà nhãn "Điểm nghẽn" lại nằm ở khâu Lấy video.
    `bo_dang_chay`: bỏ khâu đang chạy (nhãn Điểm nghẽn ở Dây chuyền); lý do của cả quy trình thì xét mọi khâu."""
    ung = [k for k in khau if k["trang_thai"] in ("loi", "cho") and not (bo_dang_chay and _khau_dang_chay(k))]
    return min(ung, key=lambda k: (-MUC_KHAU[k["trang_thai"]], GAN_DAU_RA[k["ma"]]), default=None)


def danh_gia_quy_trinh(w: dict, active, profiles: list, items: list, viec: dict) -> dict:
    kenh = kenh_nguon(w, profiles, items)
    khau = [_khau_lay(w, kenh, viec["luu_tru"]), _khau_xu_ly(w, active, viec["xu_ly"]), _khau_dang(w, viec["studio"], items)]
    te = khau_nghen(khau, bo_dang_chay=False)                  # khâu quyết định trạng thái và lý do của cả quy trình (khâu tệ nhất)
    muc = te["trang_thai"] if te else "tot"
    nghen = khau_nghen(khau)
    return {
        "id": w["id"], "ten": w.get("name") or "", "mode": (w.get("options") or {}).get("mode") or "dub",
        "nguon": w.get("sources") or [], "kenh": [k["nguon"] for k in kenh],
        "trang_thai": muc,
        "nghen": nghen["ma"] if nghen else None,
        "ly_do": f"{te['ten']}: {te['ly_do'][0]}" if te else f"Đang chạy tốt: {khau[1]['tom_tat']}",
        "tu_dong": {"du": all(k["tu_dong"] for k in khau), "thieu": [k["ten"] for k in khau if not k["tu_dong"]]},
        "dang_chay": bool(khau[1]["so"].get("dang_chay")),
        "khau": khau,
        "nhip": nhip(w, viec["xu_ly"], viec["studio"]),
    }


def doi_video(q: dict) -> dict | None:
    """Quy trình lớn (kết quả `danh_gia_quy_trinh`) SẮP HẾT hoặc ĐÃ HẾT video để xử lý mà khâu Lấy video không tự bù được (28/11/2026: "Trẻ em" hết
    video mà không đâu nhắc, chỉ Dây chuyền ghi ở khâu Lấy video). Chỉ xét quy trình có lịch xử lý tự chạy; "sắp hết" = còn ít hơn một ngày xử lý
    theo nhịp lịch (`nhip.xu_ly`, tối thiểu 1 video). Khâu Lấy video đang Tốt thì không báo (lần lấy kế tiếp sẽ bù). None nếu không cần báo."""
    lay, xl = q["khau"][0], q["khau"][1]
    if not xl.get("tu_dong") or lay["trang_thai"] == "tot":
        return None
    con = int(lay["so"].get("con_cho") or 0)
    moi_ngay = float((q.get("nhip") or {}).get("xu_ly") or 0)
    if con >= max(1.0, moi_ngay):
        return None
    return {"id": q["id"], "ten": q["ten"], "con": con, "moi_ngay": moi_ngay, "ly_do": (lay["ly_do"] or [""])[0],
            "hanh_dong": next(iter(lay.get("hanh_dong") or []), None)}


def cac_quy_trinh_doi_video() -> list:
    """Mọi quy trình sắp hết / đã hết video để xử lý (`doi_video`), cho Cần chú ý và bản tin sáng."""
    return [x for q in bang()["quy_trinh"] if (x := doi_video(q))]


def bang() -> dict:
    """Mọi quy trình lớn, xếp Lỗi trước rồi Đang chờ rồi Tốt; kèm số đếm và việc lịch không thuộc quy trình nào."""
    from backend.kho_video.services import kho
    from backend.kho_video.services.kenh import _load_profiles
    from backend.tu_dong_hoa.services import quy_trinh
    ov = quy_trinh.get_overview()
    viec = {t: lich_tang.danh_sach(t) for t in lich_tang.TANG}
    for t, ds in viec.items():
        for v in ds:
            v["tang"] = t
    profiles = _load_profiles()
    items = kho.list_items()
    ds = [danh_gia_quy_trinh(w, ov.get("active"), profiles, items, viec) for w in ov.get("workflows") or []]
    ds.sort(key=lambda q: (-MUC[q["trang_thai"]], q["ten"].casefold()))
    dung = {v["id"] for q in ds for k in q["khau"] for v in k["viec"]}
    le = [v for t in lich_tang.TANG for v in viec[t] if v["id"] not in dung]
    return {"quy_trinh": ds, "dem": {m: sum(1 for q in ds if q["trang_thai"] == m) for m in MUC}, "viec_le": le, "luc": time.time()}
