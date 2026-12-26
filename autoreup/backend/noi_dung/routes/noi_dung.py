"""/api/noi-dung: Page, kế hoạch bài viết, bài (chữ + ảnh), mẫu prompt, Claude web và lịch (xem noi_dung/services/)."""

import csv
import io

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, PlainTextResponse

from backend.ai.models.yeu_cau import CapNhatWebChat
from backend.noi_dung.models.yeu_cau import NdBoQuaAnh, NdCaiDat, NdChonAnh, NdMauPrompt, NdNhieuBai, NdSuaBai, NdSuaTrang, NdTrang, NdTrangThaiBai, NdDangBai, NdNhapFacebook, NdXacNhanDang, NdYeuCauKeHoach
from backend.ai.services import chatgpt_web, claude_web, gemini_web, meta_web
from backend.noi_dung.services import dang_bai, du_lieu as dl, lich, nhap_facebook, san_xuat as sx

bo_dinh_tuyen = APIRouter(prefix="/api/noi-dung")


# ---------------------------------------------------------------- tổng quan

@bo_dinh_tuyen.get("/tong-quan")
async def tong_quan():
    def doc():
        return {
            "claude": claude_web.status(),
            "chatgpt": chatgpt_web.status(),
            "anh": {"nguon": sx.nguon_anh(), "gemini": gemini_web.enabled(), "meta": meta_web.da_dang_nhap()},
            "lich": lich.tong_quan_lich(),
            "facebook": nhap_facebook.tom_tat(),
            "viec_dang_mo": dl.dem_viec_mo(),
            "lan_chay": dl.ds_lan_chay(20),
        }
    return await run_in_threadpool(doc)


# ---------------------------------------------------------------- Page

@bo_dinh_tuyen.get("/trang")
async def ds_trang(ca_luu_tru: bool = False):
    return await run_in_threadpool(dl.ds_trang, ca_luu_tru)


@bo_dinh_tuyen.post("/trang", status_code=201)
async def tao_trang(yeu_cau: NdTrang):
    return await run_in_threadpool(dl.tao_trang, yeu_cau.model_dump())


@bo_dinh_tuyen.get("/trang/{ma}")
async def lay_trang(ma: str):
    def doc():
        return {**dl.lay_trang(ma), "goi_y_bat_dau": dl.goi_y_bat_dau(ma)}
    return await run_in_threadpool(doc)


@bo_dinh_tuyen.put("/trang/{ma}")
async def sua_trang(ma: str, yeu_cau: NdSuaTrang):
    return await run_in_threadpool(dl.sua_trang, ma, yeu_cau.model_dump(exclude_none=True))


@bo_dinh_tuyen.delete("/trang/{ma}")
async def xoa_trang(ma: str):
    await run_in_threadpool(dl.xoa_trang, ma)
    return {"ok": True}


@bo_dinh_tuyen.get("/nguon-facebook")
async def nguon_facebook():
    """Page Facebook đã lưu ở Nơi đăng (mục Lịch) để nhập thành Page Nội dung; `dang_nhap` false thì chưa nhập được."""
    return await run_in_threadpool(nhap_facebook.ds_nguon)


@bo_dinh_tuyen.post("/nhap-facebook", status_code=201)
async def nhap_tu_facebook(yeu_cau: NdNhapFacebook):
    """Tạo Page Nội dung từ các Page Facebook đã chọn, rồi (nếu bật Claude) nhờ AI đề xuất chủ đề cho từng Page."""
    return await run_in_threadpool(nhap_facebook.nhap, [m.model_dump() for m in yeu_cau.muc], yeu_cau.de_xuat_ai, "tay")


@bo_dinh_tuyen.post("/trang/{ma}/de-xuat", status_code=202)
async def de_xuat_trang(ma: str):
    """Nhờ AI đề xuất (lại) chủ đề, đối tượng, giọng văn cho Page; ghi đè các ô đó."""
    return await run_in_threadpool(sx.xep_de_xuat, ma, "tay")


@bo_dinh_tuyen.get("/trang/{ma}/de-xuat-xem-truoc")
async def xem_truoc_de_xuat(ma: str):
    return {"prompt": await run_in_threadpool(sx.soan_de_xuat, ma)}


@bo_dinh_tuyen.post("/trang/{ma}/xac-nhan")
async def xac_nhan_trang(ma: str):
    """Người dùng đã xem đề xuất của AI và đồng ý: bỏ cờ "cần xem lại"."""
    return await run_in_threadpool(dl.xac_nhan_de_xuat, ma)


@bo_dinh_tuyen.post("/trang/{ma}/ke-hoach", status_code=202)
async def lap_ke_hoach(ma: str, yeu_cau: NdYeuCauKeHoach):
    def chay():
        return sx.xep_ke_hoach(ma, yeu_cau.bat_dau or dl.goi_y_bat_dau(ma), "tay")
    return await run_in_threadpool(chay)


@bo_dinh_tuyen.get("/trang/{ma}/prompt-xem-truoc")
async def xem_truoc_ke_hoach(ma: str):
    return {"prompt": await run_in_threadpool(sx.soan_ke_hoach, ma)}


# ---------------------------------------------------------------- kế hoạch

@bo_dinh_tuyen.get("/ke-hoach")
async def ds_ke_hoach(trang_id: str = ""):
    return await run_in_threadpool(dl.ds_ke_hoach, trang_id or None)


@bo_dinh_tuyen.get("/ke-hoach/{ma}")
async def lay_ke_hoach(ma: str):
    return await run_in_threadpool(dl.lay_ke_hoach, ma)


@bo_dinh_tuyen.delete("/ke-hoach/{ma}")
async def xoa_ke_hoach(ma: str):
    await run_in_threadpool(dl.xoa_ke_hoach, ma)
    return {"ok": True}


def _an_toan_csv(v) -> str:
    """Ô bắt đầu bằng = + - @ được thêm dấu nháy để Excel không coi là công thức (chữ trong bài là dữ liệu không tin cậy)."""
    v = str(v if v is not None else "")
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


@bo_dinh_tuyen.get("/ke-hoach/{ma}/xuat")
async def xuat_ke_hoach(ma: str, dinh_dang: str = "csv"):
    """Tải kế hoạch kèm nội dung đã viết: CSV (mở bằng Excel) hoặc Markdown."""
    if dinh_dang not in ("csv", "md"):
        raise HTTPException(400, "Định dạng xuất chỉ nhận csv hoặc md.")
    k = await run_in_threadpool(dl.lay_ke_hoach, ma)
    ten_tep = f"ke-hoach-{k['bat_dau']}"
    if dinh_dang == "md":
        dong = [f"# Kế hoạch {k['bat_dau']}", ""]
        for b in k["bai"]:
            dong += [f"## {b['ma']} · {b['gio_du_kien'].replace('T', ' ')} · {b['chu_de']}", "", b["noi_dung"] or "_(chưa viết)_", ""]
        return PlainTextResponse("\n".join(dong), media_type="text/markdown; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{ten_tep}.md"'})
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Mã", "Giờ đăng dự kiến", "Chủ đề", "Dạng bài", "Mục tiêu", "Trạng thái", "Tiêu đề", "Nội dung", "Hashtag", "Có ảnh"])
    for b in k["bai"]:
        w.writerow([_an_toan_csv(x) for x in (b["ma"], b["gio_du_kien"], b["chu_de"], b["dang_bai"], b["muc_tieu"], b["trang_thai"], b["tieu_de"],
                                              b["noi_dung"], b["hashtags"], "có" if b["anh_trang_thai"] == "xong" else "không")])
    return PlainTextResponse("﻿" + out.getvalue(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{ten_tep}.csv"'})


# ---------------------------------------------------------------- bài

@bo_dinh_tuyen.get("/bai")
async def ds_bai(trang_id: str = "", ke_hoach_id: str = "", trang_thai: str = "", ngay: str = "", q: str = "", anh: str = "",
                 gioi_han: int = 200, bo_qua: int = 0):
    return await run_in_threadpool(dl.ds_bai, trang_id, ke_hoach_id, trang_thai, ngay, q, anh, gioi_han, bo_qua)


# Các đường dẫn cố định phải đứng TRƯỚC /bai/{ma} để "viet-nhieu", "anh-nhieu" không bị coi là mã bài

@bo_dinh_tuyen.post("/bai/viet-nhieu", status_code=202)
async def viet_nhieu(yeu_cau: NdNhieuBai):
    return await run_in_threadpool(_xep_nhieu, sx.xep_viet_bai, yeu_cau.ids)


@bo_dinh_tuyen.post("/bai/anh-nhieu", status_code=202)
async def tao_anh_nhieu(yeu_cau: NdNhieuBai):
    return await run_in_threadpool(_xep_nhieu, sx.xep_anh, yeu_cau.ids)


def _xep_nhieu(ham, ids: list[str]) -> dict:
    ok, bo_qua = [], []
    for ma in ids:
        try:
            ok.append(ham(ma, "tay")["id"])
        except HTTPException as e:
            bo_qua.append({"id": ma, "loi": e.detail})
    return {"xep_hang": ok, "bo_qua": bo_qua}


@bo_dinh_tuyen.get("/bai/{ma}")
async def lay_bai(ma: str):
    return await run_in_threadpool(dl.lay_bai, ma)


@bo_dinh_tuyen.put("/bai/{ma}")
async def sua_bai(ma: str, yeu_cau: NdSuaBai):
    return await run_in_threadpool(dl.sua_bai, ma, yeu_cau.model_dump(exclude_none=True))


@bo_dinh_tuyen.post("/bai/{ma}/trang-thai")
async def doi_trang_thai(ma: str, yeu_cau: NdTrangThaiBai):
    return await run_in_threadpool(dl.doi_trang_thai, ma, yeu_cau.trang_thai)


@bo_dinh_tuyen.post("/bai/{ma}/viet", status_code=202)
async def viet_bai(ma: str):
    return await run_in_threadpool(sx.xep_viet_bai, ma, "tay")


@bo_dinh_tuyen.get("/bai/{ma}/prompt-xem-truoc")
async def xem_truoc_bai(ma: str, loai: str = "viet_bai"):
    if loai not in ("viet_bai", "anh_bai"):
        raise HTTPException(400, "loai chỉ nhận viet_bai hoặc anh_bai.")
    return {"prompt": await run_in_threadpool(sx.soan_viet_bai if loai == "viet_bai" else sx.soan_anh, ma)}


@bo_dinh_tuyen.post("/bai/{ma}/khoi-phuc/{so}")
async def khoi_phuc(ma: str, so: int):
    return await run_in_threadpool(dl.khoi_phuc_phien_ban, ma, so)


# ---------------------------------------------------------------- đăng lên Facebook

@bo_dinh_tuyen.post("/bai/{ma}/dang", status_code=202)
async def dang_bai_len_facebook(ma: str, yeu_cau: NdDangBai):
    """Đăng bài lên Page Facebook đã liên kết. `chay_thu` bắt buộc: true = chạy thử (dừng trước nút Đăng, chụp khung soạn), false = ĐĂNG CÔNG KHAI THẬT
    (chỉ bài đã duyệt; Facebook phải đang đăng nhập)."""
    return await run_in_threadpool(dang_bai.xep_dang, ma, yeu_cau.chay_thu, "tay")


@bo_dinh_tuyen.post("/bai/{ma}/dang/xac-nhan")
async def xac_nhan_dang(ma: str, yeu_cau: NdXacNhanDang):
    """Sau khi bộ đăng đã bấm Đăng mà không rõ kết quả: người dùng xem Facebook rồi báo bài đã lên (da_len) hay chưa."""
    return await run_in_threadpool(dl.xac_nhan_dang, ma, yeu_cau.da_len)


@bo_dinh_tuyen.get("/bai/{ma}/chay-thu.png")
async def anh_chay_thu(ma: str):
    duong_dan = await run_in_threadpool(dl.duong_dan_chay_thu, ma)
    if duong_dan is None:
        raise HTTPException(404, "Chưa có ảnh chụp lần chạy thử.")
    return FileResponse(duong_dan, media_type="image/png", headers={"Cache-Control": "no-cache"})


# ---------------------------------------------------------------- ảnh

@bo_dinh_tuyen.post("/bai/{ma}/anh", status_code=202)
async def tao_anh(ma: str):
    return await run_in_threadpool(sx.xep_anh, ma, "tay")


@bo_dinh_tuyen.post("/bai/{ma}/phu-de")
async def ve_lai_phu_de(ma: str):
    """Vẽ lại phụ đề (đã sửa) lên bản gốc không chữ của ảnh đang chọn (chỉ ảnh do AutoReup vẽ phụ đề). Nhanh, không dùng AI."""
    return await run_in_threadpool(sx.ve_lai_phu_de, ma)


@bo_dinh_tuyen.get("/anh/{anh_id}")
async def lay_anh(anh_id: int):
    duong_dan = await run_in_threadpool(dl.duong_dan_anh, anh_id)
    return FileResponse(duong_dan, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@bo_dinh_tuyen.put("/bai/{ma}/anh-chinh")
async def chon_anh(ma: str, yeu_cau: NdChonAnh):
    return await run_in_threadpool(dl.chon_anh, ma, yeu_cau.anh_id)


@bo_dinh_tuyen.delete("/bai/{ma}/anh/{anh_id}")
async def xoa_anh(ma: str, anh_id: int):
    return await run_in_threadpool(dl.xoa_anh, ma, anh_id)


@bo_dinh_tuyen.put("/bai/{ma}/bo-qua-anh")
async def bo_qua_anh(ma: str, yeu_cau: NdBoQuaAnh):
    return await run_in_threadpool(dl.bo_qua_anh, ma, yeu_cau.bo)


# ---------------------------------------------------------------- lần chạy

@bo_dinh_tuyen.get("/lan-chay")
async def ds_lan_chay(gioi_han: int = 50):
    return await run_in_threadpool(dl.ds_lan_chay, gioi_han)


@bo_dinh_tuyen.post("/lan-chay/{ma}/huy")
async def huy_lan_chay(ma: str):
    return await run_in_threadpool(sx.huy_lan_chay, ma)


# ---------------------------------------------------------------- mẫu prompt

@bo_dinh_tuyen.get("/prompt/{loai}")
async def lay_mau(loai: str, trang: str = Query("", max_length=40)):
    """Mẫu prompt. `?trang=<mã Page>`: bản riêng của Page (rơi về mẫu chung khi chưa có)."""
    return await run_in_threadpool(dl.lay_mau, loai, trang)


@bo_dinh_tuyen.put("/prompt/{loai}")
async def luu_mau(loai: str, yeu_cau: NdMauPrompt, trang: str = Query("", max_length=40)):
    return await run_in_threadpool(dl.luu_mau, loai, yeu_cau.noi_dung, trang)


@bo_dinh_tuyen.delete("/prompt/{loai}")
async def dat_lai_mau(loai: str, trang: str = Query("", max_length=40)):
    """Mẫu chung: về mặc định. `?trang=`: bỏ bản riêng của Page, quay về dùng mẫu chung."""
    return await run_in_threadpool(dl.dat_lai_mau, loai, trang)


@bo_dinh_tuyen.get("/trang/{ma}/prompt-rieng")
async def ds_mau_rieng(ma: str):
    return {"loai": await run_in_threadpool(dl.ds_mau_rieng, ma)}


# ---------------------------------------------------------------- nhóm cuộc trò chuyện riêng của Page

@bo_dinh_tuyen.get("/trang/{ma}/phien-chat")
async def ds_phien_chat(ma: str):
    return {"phien": await run_in_threadpool(dl.ds_phien_chat, ma)}


@bo_dinh_tuyen.delete("/trang/{ma}/phien-chat")
async def xoa_phien_chat(ma: str, ai: str = Query("", max_length=20)):
    """Bỏ cuộc trò chuyện riêng đã nhớ để lượt sau mở cuộc mới (không xoá cuộc trên trang của AI). `?ai=claude|chatgpt|gemini`, bỏ trống là bỏ hết."""
    return {"phien": await run_in_threadpool(dl.xoa_phien_chat, ma, ai)}


# ---------------------------------------------------------------- ảnh mẫu nhân vật của Page

@bo_dinh_tuyen.post("/trang/{ma}/anh-mau")
async def dat_anh_mau(ma: str, request: Request):
    """Nhận ảnh nguyên bản trong thân yêu cầu (không multipart). Đủ lớn thì dừng sớm, không đọc hết."""
    du_lieu = bytearray()
    async for manh in request.stream():
        du_lieu += manh
        if len(du_lieu) > dl.ANH_MAU_TOI_DA_BYTE:
            raise HTTPException(413, "Ảnh quá lớn (tối đa 8 MB).")
    return await run_in_threadpool(dl.luu_anh_mau, ma, bytes(du_lieu))


@bo_dinh_tuyen.get("/trang/{ma}/anh-mau")
async def lay_anh_mau(ma: str):
    duong_dan = await run_in_threadpool(dl.duong_dan_anh_mau, ma)
    if duong_dan is None:
        raise HTTPException(404, "Page chưa có ảnh mẫu nhân vật.")
    return FileResponse(duong_dan, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


@bo_dinh_tuyen.delete("/trang/{ma}/anh-mau")
async def xoa_anh_mau(ma: str):
    return await run_in_threadpool(dl.xoa_anh_mau, ma)


# ---------------------------------------------------------------- lịch

@bo_dinh_tuyen.put("/cai-dat")
async def cai_dat(yeu_cau: NdCaiDat):
    return await run_in_threadpool(lich.dat_cai_dat, yeu_cau.tam_dung, yeu_cau.tu_nhap_facebook)


@bo_dinh_tuyen.post("/lich/quet")
async def quet_ngay():
    """Chạy ngay một lần quét của bộ hẹn giờ (không đợi 30 giây): xếp các việc tới hạn."""
    return await run_in_threadpool(lich.quet)


# ---------------------------------------------------------------- Claude web

@bo_dinh_tuyen.get("/claude")
async def trang_thai_claude():
    return claude_web.status()


@bo_dinh_tuyen.put("/claude")
async def bat_tat_claude(yeu_cau: CapNhatWebChat):
    return claude_web.set_enabled(yeu_cau.enabled)


@bo_dinh_tuyen.post("/claude/login")
async def dang_nhap_claude():
    return claude_web.login_start()


@bo_dinh_tuyen.post("/claude/login/cancel")
async def huy_dang_nhap_claude():
    return claude_web.login_cancel()


@bo_dinh_tuyen.post("/claude/check")
async def kiem_tra_claude():
    try:
        return await run_in_threadpool(claude_web.check)
    except claude_web.ClaudeWebError as e:
        raise HTTPException(502, str(e))


# ---------------------------------------------------------------- ChatGPT web (AI dự phòng khi Claude hết lượt)

@bo_dinh_tuyen.get("/chatgpt")
async def trang_thai_chatgpt():
    return chatgpt_web.status()


@bo_dinh_tuyen.put("/chatgpt")
async def bat_tat_chatgpt(yeu_cau: CapNhatWebChat):
    return chatgpt_web.set_enabled(yeu_cau.enabled)


@bo_dinh_tuyen.post("/chatgpt/login")
async def dang_nhap_chatgpt():
    return chatgpt_web.login_start()


@bo_dinh_tuyen.post("/chatgpt/login/cancel")
async def huy_dang_nhap_chatgpt():
    return chatgpt_web.login_cancel()


@bo_dinh_tuyen.post("/chatgpt/chan-doan")
async def chan_doan_chatgpt():
    """Sơ đồ cấu trúc (không có nội dung) của cuộc trò chuyện gần nhất trên chatgpt.com, để chỉnh bộ chọn khi giao diện đổi."""
    try:
        return await run_in_threadpool(chatgpt_web.chan_doan_cuoc_gan_nhat)
    except chatgpt_web.ChatGPTWebError as e:
        raise HTTPException(502, str(e))


@bo_dinh_tuyen.post("/chatgpt/check")
async def kiem_tra_chatgpt():
    try:
        return await run_in_threadpool(chatgpt_web.check)
    except chatgpt_web.ChatGPTWebError as e:
        raise HTTPException(502, str(e))
