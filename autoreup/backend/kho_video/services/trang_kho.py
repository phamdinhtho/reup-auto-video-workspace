"""Trang Kho theo TỪNG TRANG: lọc, đếm, sắp xếp và phân trang chỉ mục Kho bằng SQL trên bảng `ban_ghi` (cột suy ra ở database/csdl_chinh.py),
để trình duyệt chỉ nhận các video đang xem thay vì cả Kho (người dùng 20/11/2026: "trang Kho đang bị lag, cần thiết kế là db và phân trang dữ liệu").

Quy tắc chia tab giữ đúng như giao diện Kho trước khi phân trang (giao diện cũ public/, đã gỡ 26/11/2026; autoreup-web dùng cùng quy tắc):
- thành phẩm: có `product` hoặc nền tảng AutoReup / ClipNest;
- hoàn thành: dấu `completed`, hoặc video gốc đã xử lý xong (flow done) có thành phẩm và MỌI thành phẩm đều Hoàn thành;
- chờ dọn (06/12/2026, người dùng: "thêm 1 tab nữa, nếu kiểm xong đã đăng đủ nền tảng và đưa vào đó. bên tab đó sẽ vào hàng đợi dọn dẹp"): CỤM Hoàn thành
  (video gốc + thành phẩm, khoá cụm = `nguon_id` của thành phẩm, mã của video gốc) mà lần kiểm bài gần nhất đã thấy MỌI thành phẩm lên đủ nền tảng
  (`cum_du`: tập mã video gốc do route tính bằng `kiem_bai_dang.cum_da_len_du`, vì Kho không import tầng đăng), mục chưa dọn (`cd`); tab Hoàn thành
  bỏ các mục đó (mục đã dọn luôn ở Hoàn thành);
- tab Video gốc = không phải thành phẩm, chưa hoàn thành, chưa loại bỏ; Thành phẩm tương tự; Video gốc và Hoàn thành ẩn mục đã dọn (`archived`:
  xoá file giữ link, dọn Hoàn thành, video gốc đã chia) trừ khi `cleaned` (nút "Hiện video đã dọn", 28/11/2026: trước đó tab Video gốc vẫn liệt kê
  video đã xoá file kèm nhãn "Mất file" dù số trên tab không đếm chúng); Loại bỏ = có dấu `excluded`. Lọc trạng thái (`status`) chỉ áp cho tab
  Video gốc và luôn bỏ mục đã dọn (khớp `status_counts`).
- Nhóm theo nền tảng rồi kênh (tên rỗng thành "Khác" / "Không rõ kênh"), so tên bỏ dấu và hoa thường; trong kênh theo `sort` rồi mới nhất trước.
Số trên tab không tính mục đã dọn file (`archived`) trừ khi `cleaned`; `counts.cleaned` / `counts.source_cleaned` là số mục đã dọn của tab Hoàn thành / Video gốc.

Chỉ mục Kho không nằm trong SQLite (SQLITE_CHINH=0, test dùng thư mục Kho tạm) thì lọc cùng quy tắc bằng Python trên bản chụp của kho.py
(`_trang_python`); test so hai đường trên cùng dữ liệu. Kiểm file trên đĩa (`public_item`: mất file, ảnh bìa Việt...) chỉ làm cho các mục của
trang, không cho cả Kho: đó là chỗ tốn nhất của `/api/library` cũ (vài lần `stat` mỗi mục)."""

from functools import lru_cache
import json
import unicodedata

from backend.database import csdl_chinh
from backend.database.dong_bo_firebase import NUT_CHI_MUC
from backend.kho_video.services import chuoi_phan, kho

TABS = ("source", "product", "completed", "cho_don", "excluded")
TAB_AN_DA_DON = ("source", "completed")            # tab ẩn mục đã dọn (`archived`) trừ khi `cleaned`
STATUS_FILTERS = {"todo": ("none", "error"), "active": ("running", "paused"), "done": ("done",), "error": ("error",)}
SORTS = ("", "added", "title", "duration", "size", "status")
PRODUCT_PLATFORMS = ("AutoReup", "ClipNest")    # giao diện (autoreup-web) nhận cả hai tên
KHAC = "Khác"
KHONG_RO_KENH = "Không rõ kênh"
TRANG_MAC_DINH = 60
TRANG_TOI_DA = 500
SAP_TRANG_THAI = {"running": 0, "error": 1, "paused": 2, "none": 3, "done": 4}


# ---------------------------------------------------------------- so tên (bỏ dấu, không phân biệt hoa thường), dùng chung SQL và Python
@lru_cache(maxsize=4096)
def khoa_ten(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "").replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in s if not unicodedata.combining(c)).casefold()


def _so_ten(a: str, b: str) -> int:
    ka, kb = khoa_ten(a or ""), khoa_ten(b or "")
    if ka != kb:
        return -1 if ka < kb else 1
    return (a > b) - (a < b)


def _chu_thuong(s):
    return (s or "").lower()


def _xep_ten(ds) -> list:
    return sorted(set(ds), key=lambda x: (khoa_ten(x), x))


# ---------------------------------------------------------------- đường SQL
_CTE = f"""
WITH m AS (
  SELECT b.khoa AS ma,
    CASE WHEN b.nen_tang = '' THEN '{KHAC}' ELSE b.nen_tang END AS nt,
    CASE WHEN COALESCE(b.kenh, '') = '' THEN '{KHONG_RO_KENH}' ELSE b.kenh END AS kn,
    COALESCE(b.kenh, '') AS kr, COALESCE(b.tieu_de, '') AS td,
    COALESCE(b.kich_thuoc, 0) AS kt, COALESCE(b.thoi_luong, 0) AS tl, b.them_luc AS tm,
    CASE WHEN b.quy_trinh <> '' THEN b.quy_trinh WHEN COALESCE(b.so_phan_chia, 0) > 0 THEN 'split' ELSE 'none' END AS tt,
    (b.thanh_pham = 1 OR b.nen_tang IN ('AutoReup', 'ClipNest')) AS la_tp,
    COALESCE(b.da_loai_bo, 0) AS loai, COALESCE(b.da_don, 0) AS don,
    (cho_don(CASE WHEN b.thanh_pham = 1 AND COALESCE(b.nguon_id, '') <> '' THEN b.nguon_id ELSE b.khoa END) AND COALESCE(b.da_don, 0) = 0) AS cd,
    EXISTS (SELECT 1 FROM ban_ghi p WHERE p.nut = b.nut AND p.nguon_id = b.khoa AND p.thanh_pham = 1) AS co_tp,
    (b.hoan_thanh = 1 OR (b.thanh_pham = 0 AND b.nen_tang NOT IN ('AutoReup', 'ClipNest') AND b.quy_trinh = 'done'
      AND EXISTS (SELECT 1 FROM ban_ghi p WHERE p.nut = b.nut AND p.nguon_id = b.khoa AND p.thanh_pham = 1)
      AND NOT EXISTS (SELECT 1 FROM ban_ghi p WHERE p.nut = b.nut AND p.nguon_id = b.khoa AND p.thanh_pham = 1 AND p.hoan_thanh = 0))) AS xong
  FROM ban_ghi b WHERE b.nut = '{NUT_CHI_MUC}'
)
"""

_DK_TAB = {
    "source": "NOT la_tp AND NOT xong AND NOT loai",
    "product": "la_tp AND NOT xong AND NOT loai",
    "completed": "xong AND NOT loai AND NOT cd",
    "cho_don": "xong AND NOT loai AND cd",
    "excluded": "loai",
}

_SAP_SQL = {
    "": "tm DESC", "added": "tm DESC", "title": "td COLLATE TEN", "duration": "tl DESC", "size": "kt DESC",
    "status": "CASE tt " + " ".join(f"WHEN '{k}' THEN {v}" for k, v in SAP_TRANG_THAI.items()) + " ELSE 9 END",
}

_DEM_SQL = """
SELECT
  COALESCE(SUM(NOT la_tp AND NOT xong AND NOT loai AND NOT don), 0) AS source,
  COALESCE(SUM(NOT la_tp AND NOT xong AND NOT loai AND don), 0) AS source_cleaned,
  COALESCE(SUM(la_tp AND NOT xong AND NOT loai AND NOT don), 0) AS product,
  COALESCE(SUM(xong AND NOT loai AND NOT don AND NOT cd), 0) AS completed,
  COALESCE(SUM(xong AND NOT loai AND cd), 0) AS cho_don,
  COALESCE(SUM(xong AND NOT loai AND don), 0) AS cleaned,
  COALESCE(SUM(loai), 0) AS excluded,
""" + ",\n".join(
    f"  COALESCE(SUM(NOT la_tp AND NOT xong AND NOT loai AND NOT don AND tt IN ({', '.join(repr(t) for t in tts)})), 0) AS st_{k}"
    for k, tts in STATUS_FILTERS.items()) + "\nFROM m"


def _dung_sql(tab, q, platform, channel, status, cleaned, chi_ma=None) -> tuple:
    """(điều kiện của tab, tham số), (điều kiện đã lọc, tham số). `chi_ma`: chỉ các mã này (bộ lọc Quy trình, tập do route tính); None = không lọc."""
    tab_dk = _DK_TAB[tab] + (" AND NOT don" if tab in TAB_AN_DA_DON and not cleaned else "")
    dk, ts = [tab_dk], []
    if chi_ma is not None:
        dk.append("ma IN (SELECT value FROM json_each(?))")
        ts.append(json.dumps(sorted(chi_ma)))
    if platform:
        dk.append("nt = ?")
        ts.append(platform)
    if channel:
        dk.append("kn = ?")
        ts.append(channel)
    if tab == "source" and status in STATUS_FILTERS:
        dk.append("NOT don")                              # video đã dọn không còn gì để xử lý: không nằm trong "Chờ xử lý", khớp status_counts
        dk.append(f"tt IN ({', '.join('?' * len(STATUS_FILTERS[status]))})")
        ts.extend(STATUS_FILTERS[status])
    if q:
        tu = q.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        dk.append("chu_thuong(td || ' ' || kr) LIKE ? ESCAPE '\\'")
        ts.append(f"%{tu}%")
    return tab_dk, " AND ".join(dk), ts


def _trang_sql(tab, q, platform, channel, status, sort, cleaned, offset, limit, chi_ma=None, cum_du=None) -> dict:
    tab_dk, dk, ts = _dung_sql(tab, q, platform, channel, status, cleaned, chi_ma)
    cum_du = frozenset(cum_du or ())
    db = csdl_chinh.ket_noi()
    try:
        db.create_collation("TEN", _so_ten)
        db.create_function("chu_thuong", 1, _chu_thuong, deterministic=True)
        db.create_function("cho_don", 1, lambda cum: 1 if cum in cum_du else 0, deterministic=True)
        dem = dict(db.execute(_CTE + _DEM_SQL).fetchone())
        tab_n, tab_b = db.execute(_CTE + f"SELECT COUNT(*), COALESCE(SUM(kt), 0) FROM m WHERE {tab_dk}").fetchone()
        loc_n, loc_b = db.execute(_CTE + f"SELECT COUNT(*), COALESCE(SUM(kt), 0) FROM m WHERE {dk}", ts).fetchone()
        nhom = [{"platform": r["nt"], "channel": r["kn"], "n": r["n"], "bytes": r["b"]}
                for r in db.execute(_CTE + f"SELECT nt, kn, COUNT(*) AS n, COALESCE(SUM(kt), 0) AS b FROM m WHERE {dk} GROUP BY nt, kn", ts)]
        nen_tang = [r[0] for r in db.execute(_CTE + f"SELECT DISTINCT nt FROM m WHERE {tab_dk}")]
        kenh = [r[0] for r in db.execute(_CTE + f"SELECT DISTINCT kn FROM m WHERE {tab_dk}" + (" AND nt = ?" if platform else ""),
                                         [platform] if platform else [])]
        trang = [(r["ma"], bool(r["xong"]), bool(r["co_tp"])) for r in db.execute(
            _CTE + f"SELECT ma, xong, co_tp FROM m WHERE {dk} ORDER BY nt COLLATE TEN, kn COLLATE TEN, {_SAP_SQL[sort]}, tm DESC, ma LIMIT ? OFFSET ?",
            [*ts, limit, offset])]
    finally:
        db.close()
    return _ket_qua(dem, cleaned, (tab_n, tab_b), (loc_n, loc_b), nhom, nen_tang, kenh, trang, offset, limit, "sql")


# ---------------------------------------------------------------- đường Python (chỉ mục không nằm trong SQLite)
def _dong_python(items: list, cum_du=frozenset()) -> list:
    """Mỗi mục một dict cùng các trường với CTE `m` của đường SQL."""
    tp_cua: dict = {}
    for i in items:
        sp = i.get("product") if isinstance(i.get("product"), dict) else None
        if sp and sp.get("source_id"):
            tp_cua.setdefault(sp["source_id"], []).append(bool(i.get("completed")))
    ra = []
    for i in items:
        nen = str(i.get("platform") or "")[:40]
        kenh = str(i.get("channel"))[:120] if i.get("channel") not in (None, "") else ""
        flow = i.get("flow") if isinstance(i.get("flow"), dict) else {}
        qt = str(flow.get("status") or "")[:12]
        chia = i.get("split_into")
        la_tp = bool(i.get("product")) or nen in PRODUCT_PLATFORMS
        tps = tp_cua.get(i.get("id"), [])
        sp = i.get("product") if isinstance(i.get("product"), dict) else None
        cum = sp["source_id"] if i.get("product") and sp and sp.get("source_id") else i.get("id")
        ra.append({
            "ma": i.get("id"), "nt": nen or KHAC, "kn": kenh or KHONG_RO_KENH, "kr": kenh,
            "td": str(i.get("title") or "")[:300], "kt": csdl_chinh._so(i.get("size"), int) or 0,
            "tl": csdl_chinh._so(i.get("duration"), float) or 0, "tm": str(i.get("added_at") or "")[:25],
            "tt": qt or ("split" if isinstance(chia, list) and chia else "none"), "la_tp": la_tp,
            "loai": bool(i.get("excluded")), "don": bool(i.get("archived")), "co_tp": bool(tps),
            "cd": cum in cum_du and not i.get("archived"),
            "xong": bool(i.get("completed")) or (not i.get("product") and nen not in PRODUCT_PLATFORMS and qt == "done" and bool(tps) and all(tps)),
        })
    return ra


def _hop_tab(m: dict, tab: str, cleaned: bool) -> bool:
    if tab == "excluded":
        return m["loai"]
    if tab == "product":
        return m["la_tp"] and not m["xong"] and not m["loai"]
    if tab == "completed":
        return m["xong"] and not m["loai"] and not m["cd"] and (cleaned or not m["don"])
    if tab == "cho_don":
        return m["xong"] and not m["loai"] and m["cd"]
    return not m["la_tp"] and not m["xong"] and not m["loai"] and (cleaned or not m["don"])


def _trang_python(tab, q, platform, channel, status, sort, cleaned, offset, limit, chi_ma=None, cum_du=None) -> dict:
    dong = _dong_python(kho.list_items(), frozenset(cum_du or ()))
    goc = [m for m in dong if not m["la_tp"] and not m["xong"] and not m["loai"] and not m["don"]]
    dem = {"source": len(goc), "source_cleaned": sum(1 for m in dong if not m["la_tp"] and not m["xong"] and not m["loai"] and m["don"]),
           "product": sum(1 for m in dong if m["la_tp"] and not m["xong"] and not m["loai"] and not m["don"]),
           "completed": sum(1 for m in dong if m["xong"] and not m["loai"] and not m["don"] and not m["cd"]),
           "cho_don": sum(1 for m in dong if m["xong"] and not m["loai"] and m["cd"]),
           "cleaned": sum(1 for m in dong if m["xong"] and not m["loai"] and m["don"]), "excluded": sum(1 for m in dong if m["loai"])}
    for k, tts in STATUS_FILTERS.items():
        dem[f"st_{k}"] = sum(1 for m in goc if m["tt"] in tts)
    trong_tab = [m for m in dong if _hop_tab(m, tab, cleaned)]
    tu = q.lower()
    loc = [m for m in trong_tab
           if (chi_ma is None or m["ma"] in chi_ma) and (not platform or m["nt"] == platform) and (not channel or m["kn"] == channel)
           and (tab != "source" or status not in STATUS_FILTERS or (m["tt"] in STATUS_FILTERS[status] and not m["don"]))
           and (not tu or tu in f"{m['td']} {m['kr']}".lower())]
    nhom: dict = {}
    for m in loc:
        g = nhom.setdefault((m["nt"], m["kn"]), [0, 0])
        g[0] += 1
        g[1] += m["kt"]
    # Cùng thứ tự với ORDER BY của đường SQL: sắp từ khoá phụ tới khoá chính (sort của Python giữ thứ tự các mục bằng nhau)
    loc.sort(key=lambda m: m["ma"] or "")
    loc.sort(key=lambda m: m["tm"], reverse=True)
    if sort == "title":
        loc.sort(key=lambda m: (khoa_ten(m["td"]), m["td"]))
    elif sort in ("duration", "size"):
        loc.sort(key=lambda m: m["tl" if sort == "duration" else "kt"], reverse=True)
    elif sort == "status":
        loc.sort(key=lambda m: SAP_TRANG_THAI.get(m["tt"], 9))
    loc.sort(key=lambda m: (khoa_ten(m["kn"]), m["kn"]))
    loc.sort(key=lambda m: (khoa_ten(m["nt"]), m["nt"]))
    trang = [(m["ma"], m["xong"], m["co_tp"]) for m in loc[offset:offset + limit]]
    return _ket_qua(dem, cleaned, (len(trong_tab), sum(m["kt"] for m in trong_tab)), (len(loc), sum(m["kt"] for m in loc)),
                    [{"platform": p, "channel": c, "n": n, "bytes": b} for (p, c), (n, b) in nhom.items()],
                    [m["nt"] for m in trong_tab], [m["kn"] for m in trong_tab if not platform or m["nt"] == platform],
                    trang, offset, limit, "bo_nho")


# ---------------------------------------------------------------- ghép kết quả
def _muc_cua_trang(trang: list) -> list:
    """Mục công khai của các mã trong trang, kèm vài trường mà giao diện trước đây tự tính từ CẢ Kho."""
    ra = []
    ten_phim = chuoi_phan.ten_cua_cac_muc([ma for ma, _, _ in trang])
    for ma, xong, co_tp in trang:
        item = kho.get_item(ma)
        if not item:                                      # vừa bị xoá giữa hai lần đọc
            continue
        pub = kho.public_item(item)
        pub["completed_unit"] = xong                      # thuộc tab Hoàn thành (kể cả video gốc mà mọi thành phẩm đã Hoàn thành)
        pub["has_product"] = co_tp                        # video gốc đã có thành phẩm: không loại bỏ được
        pub["ten_phim"] = ten_phim.get(ma) or item.get("ten_phim") or None   # tên đã đặt cho video gốc (series kèm nhãn phần, hoặc tên phim của video lẻ): quy trình sẽ dùng tên này
        if pub.get("source_id"):                          # thành phẩm: dấu quy trình của video gốc (nút "Xem kết quả ở Quy trình", so sánh)
            src = kho.get_item(pub["source_id"])
            pub["source"] = {"flow": kho._public_flow(src), "missing": kho.public_item(src)["missing"]} if src else None
        if pub.get("split_into"):                         # video gốc đã chia: trạng thái từng phần cho tooltip
            phan = []
            for pid in pub["split_into"]:
                p = kho.get_item(pid)
                if p:
                    pp = kho.public_item(p)
                    phan.append({"id": pid, "part_of": pp.get("part_of"), "flow": (pp.get("flow") or {}).get("status"), "missing": pp["missing"]})
            pub["split_parts"] = phan
        ra.append(pub)
    return ra


def _ket_qua(dem, cleaned, tab_tong, loc_tong, nhom, nen_tang, kenh, trang, offset, limit, nguon) -> dict:
    items = _muc_cua_trang(trang)
    return {
        "items": items, "offset": offset, "limit": limit, "total": loc_tong[0], "bytes": loc_tong[1],
        "has_more": offset + len(trang) < loc_tong[0],
        "tab_total": tab_tong[0], "tab_bytes": tab_tong[1],
        # `cleaned` / `source_cleaned`: số video đã dọn của tab Hoàn thành / Video gốc (nhãn nút "Hiện video đã dọn"); bật `cleaned` thì số trên tab tính cả chúng
        "counts": {"source": dem["source"] + (dem["source_cleaned"] if cleaned else 0), "source_cleaned": dem["source_cleaned"],
                   "product": dem["product"], "excluded": dem["excluded"], "cleaned": dem["cleaned"], "cho_don": dem["cho_don"],
                   "completed": dem["completed"] + (dem["cleaned"] if cleaned else 0)},
        "status_counts": {"": dem["source"], **{k: dem[f"st_{k}"] for k in STATUS_FILTERS}},
        "platforms": _xep_ten(nen_tang), "channels": _xep_ten(kenh), "groups": nhom, "source": nguon,
    }


def dung_sql() -> bool:
    """Chỉ mục Kho đang nằm trong SQLite (app thật) thì lọc bằng SQL; file JSON (test, SQLITE_CHINH=0) thì bằng Python."""
    return csdl_chinh.nut_cua(kho.INDEX_FILE) == NUT_CHI_MUC


def trang(tab: str = "source", q: str = "", platform: str = "", channel: str = "", status: str = "", sort: str = "",
          cleaned: bool = False, offset: int = 0, limit: int = TRANG_MAC_DINH, chi_ma: set | None = None, cum_du: set | None = None) -> dict:
    """Một trang của một tab Kho. Trả {items, offset, limit, total, bytes, has_more, tab_total, tab_bytes, counts, status_counts,
    platforms, channels, groups, source}: `counts` là số trên các tab, `status_counts` số trên các nút lọc trạng thái của tab Video gốc,
    `groups` tổng số video và dung lượng từng nhóm nền tảng/kênh của KẾT QUẢ ĐÃ LỌC (không chỉ trang này). `chi_ma`: chỉ lấy các mục có mã
    trong tập này (bộ lọc Quy trình, 29/11/2026; tập do route tính bằng `quy_trinh.ma_muc_theo_quy_trinh` vì Kho không import tầng quy trình);
    như lọc nền tảng, nó không đổi số trên các tab. `cum_du`: mã video gốc của các cụm Hoàn thành đã thấy đủ bài trên mọi nền tảng (tab Chờ dọn);
    None = chưa kiểm cụm nào, mọi cụm ở tab Hoàn thành."""
    tab = tab if tab in TABS else "source"
    sort = sort if sort in SORTS else ""
    status = status if status in STATUS_FILTERS else ""
    offset = max(0, int(offset))
    limit = max(1, min(int(limit), TRANG_TOI_DA))
    q = (q or "").strip()[:200]
    kho.get_item("")                                      # nạp chỉ mục (lần đầu: chuyển dữ liệu cũ vào SQLite) trước khi hỏi bằng SQL
    lam = _trang_sql if dung_sql() else _trang_python
    return lam(tab, q, platform or "", channel or "", status, sort, bool(cleaned), offset, limit, chi_ma, cum_du)
