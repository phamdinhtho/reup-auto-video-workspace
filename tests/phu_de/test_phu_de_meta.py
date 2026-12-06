"""Lời gốc bằng Meta AI (ai/services/meta_web.py: parse_lines, to_cues, ask_video; phu_de/services/phu_de_meta.py): không mở trình duyệt thật."""

import json
from pathlib import Path
import subprocess
import unittest
from unittest import mock

from backend.phu_de.services import phu_de_meta as mt
from backend.ai.services import meta_web as mw

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

ANSWER = """Hôm nay
Chuyển ngữ phụ đề video
3.3 | 中秋国庆小长假，假期人群实力排行， | Kỳ nghỉ dài Trung thu Quốc khánh,
[5.5] | 继续上班的， | Nhóm vẫn phải tiếp tục đi làm,
7.2s | 只有这种人群吧， | Chỉ có nhóm người này thôi nhỉ,
dòng thừa không đúng định dạng
start_seconds | original sentence | Vietnamese translation
0.5 | 大家好 | Xin chào
Hỏi Meta AI...
"""


class ParseTest(unittest.TestCase):
    def test_parses_lines_in_any_bracket_style_and_sorts_by_time(self):
        lines = mw.parse_lines(ANSWER)
        self.assertEqual([l[0] for l in lines], [0.5, 3.3, 5.5, 7.2])
        self.assertEqual(lines[1][1:], ("中秋国庆小长假，假期人群实力排行，", "Kỳ nghỉ dài Trung thu Quốc khánh,"))

    def test_the_prompt_echo_and_page_chrome_are_not_lines(self):
        self.assertEqual(mw.parse_lines("start_seconds | original sentence | Vietnamese translation\nTức thì"), [])
        self.assertEqual(mw.parse_lines(""), [])

    def test_cues_run_to_the_next_line_capped_and_the_last_to_the_end(self):
        cues = mw.to_cues([(0.5, "a", "x"), (3.3, "b", "y"), (30.0, "c", "z")], total=36.0)
        self.assertEqual([c[0] for c in cues], [0.5, 3.3, 30.0])
        self.assertEqual(cues[0][1], 2.8)
        self.assertEqual(cues[1][1], mw.to_cues([(3.3, "b", "y"), (30.0, "c", "z")])[0][1])
        self.assertEqual(cues[1][1], 8.0)                                  # câu dài khoảng lặng: trần 8 giây
        self.assertEqual(cues[2][1], 6.0)                                  # câu cuối tới hết video
        self.assertEqual(mw.to_cues([(1.0, "a", "x")])[0][1], 4.0)         # không biết tổng thì 4 giây

    def test_prompt_names_the_language(self):
        self.assertIn("simplified Chinese", mw.prompt_for("zh"))
        self.assertIn("the original language", mw.prompt_for(None))
        self.assertIn("start_seconds | original sentence", mw.prompt_for("zh"))


class MocPhutGiayVaCauGopTest(unittest.TestCase):
    """16/11/2026, video 71 phút (4281 giây): Meta AI ghi mốc phút+giây dính liền (`1328.0` = 13:28, dòng cuối `7111.0` = 71:11) và gộp cả chục câu vào một dòng; app hiểu
    là giây nên chỉnh giờ lệch 36:38, báo thiếu 28%. Chạy lại trên chính câu trả lời đó sau khi sửa: lệch tối đa 4 giây, thiếu 5,2% (phần lớn là nhạc)."""

    def dong(self, *moc):
        return [(float(g), f"câu {g}", "") for g in moc]

    def test_moc_phut_giay_dinh_lien_doi_ra_giay(self):
        lines, kieu = mt.chuan_hoa_phut_giay(self.dong(1, 56, 110, 158, 201, 959, 1001, 1328, 2749, 7111), 4281.0)
        self.assertEqual(kieu, "phut_giay")
        self.assertEqual([g for g, *_ in lines], [1.0, 56.0, 70.0, 118.0, 121.0, 599.0, 601.0, 808.0, 1669.0, 4271.0])
        self.assertEqual(lines[2][1], "câu 110", "chữ đi cùng mốc của nó")

    def test_so_giay_that_khong_bi_doi(self):
        thuong = self.dong(1, 9, 110, 167, 290, 1236, 1807, 4270)        # có mốc 167, 290 (hai số cuối >= 60): chắc chắn là giây
        self.assertEqual(mt.chuan_hoa_phut_giay(thuong, 4281.0), (thuong, None))
        trong_video = self.dong(1, 100, 205, 310, 415, 1520, 2030, 4150)  # hai số cuối đều < 60 nhưng không vượt cuối video: không đủ chứng cứ, giữ nguyên
        self.assertEqual(mt.chuan_hoa_phut_giay(trong_video, 4281.0)[1], None)
        it_moc = self.dong(1, 1328, 7111)                                 # quá ít mốc để kết luận
        self.assertEqual(mt.chuan_hoa_phut_giay(it_moc, 4281.0)[1], None)
        self.assertEqual(mt.chuan_hoa_phut_giay(self.dong(110, 158, 201, 959, 1328, 7111), None)[1], None, "không biết thời lượng thì không đoán")

    def test_gio_phut_giay_cho_video_dai_hon_100_phut(self):
        lines, kieu = mt.chuan_hoa_phut_giay(self.dong(5, 130, 2059, 5930, 10512, 13010), 2 * 3600.0)   # 1:30:10 = 13010
        self.assertEqual(kieu, "gio_phut_giay")
        self.assertEqual(lines[-1][0], 5410.0)

    def test_dong_viet_tiep_dung_cung_kieu_cua_cau_tra_loi_dau(self):
        lines, kieu = mt.chuan_hoa_phut_giay(self.dong(5230, 5302), 4281.0, "phut_giay")
        self.assertEqual((kieu, [g for g, *_ in lines]), ("phut_giay", [3150.0, 3182.0]))

    def test_doc_duoc_moc_kieu_phut_giay_co_dau_hai_cham(self):
        self.assertEqual([l[0] for l in mw.parse_lines("13:28 | 抱着芋头不撒手\n1:05:12.5 | 再见\n12,5 | 你好")], [12.5, 808.0, 3912.5])

    def test_loi_nho_noi_ro_so_giay_va_moi_cau_mot_dong(self):
        p = mw.prompt_for("zh")
        self.assertIn("not 1328", p)
        self.assertIn("Never put several sentences on one line", p)
        self.assertEqual(mw.parse_lines(p), [])

    def test_dong_gop_nhieu_cau_duoc_tach_o_dau_cau_va_rai_moc_theo_so_chu(self):
        gop = "他们有顾虑也不是没道理，毕竟大家不认识，我提一个折中方案，白天你过来帮忙，大家一起干活，一起分配食物，晚上你睡那边，岩石另一侧，隔开视线，怎么样？"
        ra = mt.tach_cau([(43.0, gop, ""), (56.0, "行啊", "")], 600.0)
        cau = [c for _g, c, _v in ra]
        self.assertEqual("".join(cau), gop + "行啊", "không mất chữ nào")
        self.assertGreater(len(ra), 3)
        self.assertTrue(all(len(mt.chinh_gio_ocr.chu_han(c)) <= mt.CAU_MUC for c in cau[:-1]))
        giay = [g for g, *_ in ra]
        self.assertEqual(giay[0], 43.0)
        self.assertEqual(giay, sorted(giay))
        self.assertLess(giay[-2], 56.0, "các câu tách ra nằm trước dòng kế tiếp")
        self.assertEqual(ra[-1][0], 56.0)

    def test_nhieu_dong_cung_moc_duoc_rai_ra_dong_ngan_rieng_moc_giu_nguyen(self):
        ra = mt.tach_cau([(1.0, "她是个男人，肯定对我们图谋不轨。", ""), (1.0, "在这个荒岛上，谁能保证？", ""), (9.0, "我刚花了半小时", "")], 60.0)
        self.assertEqual([round(g, 2) for g, *_ in ra], [1.0, 4.5, 9.0])             # câu đầu 14 chữ Hán ở 4 chữ/giây = 3,5 giây
        cham = mt.tach_cau([(1.0, "一二三四五六七八九十一二三四五六七八九十", ""), (1.0, "一二三四五六七八九十一二三四五六七八九十", ""), (3.0, "后", "")], 60.0)
        self.assertLess(cham[1][0], 3.0, "không đủ chỗ trước mốc kế tiếp thì rải sát hơn")


class FakeAskTest(unittest.TestCase):
    """ask_video với trang giả: chờ tải xong, gửi, chờ nút Gửi hiện lại và chữ đứng yên."""

    @staticmethod
    def cdp_binh_thuong(m, *a, **k):
        return {"root": {"nodeId": 1}} if m == "DOM.getDocument" else {"nodeId": 7} if m == "DOM.querySelector" else {}

    def run_ask(self, bodies, send_states, cdp_call=None):
        cdp = mock.Mock()
        cdp.call.side_effect = cdp_call or self.cdp_binh_thuong
        bodies, send_states = iter(bodies), iter(send_states)
        last = {"b": ""}

        def fake_eval(c, s, expr, timeout=20):
            if expr == mw._SEND_CLICK:
                return True
            if "aria-label" in expr and "disabled" in expr:
                return next(send_states, '{"disabled": false}')
            if "document.body.innerText" in expr:
                last["b"] = next(bodies, last["b"])
                return last["b"]
            return None
        clock = {"t": 0.0}
        with mock.patch.object(mw, "_page", return_value=(cdp, "sid")), mock.patch.object(mw, "_open_chat"), \
                mock.patch.object(mw.chat_web, "_eval", fake_eval), mock.patch.object(mw.time, "sleep", lambda s: clock.update(t=clock["t"] + s)), \
                mock.patch.object(mw.time, "time", lambda: clock["t"]):
            return mw.ask_video("x.mp4", "p", {})

    def test_waits_through_the_thinking_pause_and_returns_the_final_text(self):
        page = "\n".join(["Chuyển ngữ", "đang nghe lại"])
        done = page + "\n1.0 | 你好 | Xin chào\n3.0 | 再见 | Tạm biệt"
        bodies = ["", page] + [page] * 20 + [done] * 40          # lâu không có dòng nào, rồi mới có
        out = self.run_ask(bodies, ['{"disabled": true}', '{"disabled": false}'])
        self.assertIn("再见", out)

    def test_upload_never_finishing_is_a_clear_error(self):
        with self.assertRaises(mw.MetaWebError) as cm:
            self.run_ask(["x"], ['{"disabled": true}'] * 5000)
        self.assertIn("chưa nhận xong", str(cm.exception))

    def test_nodeid_het_hieu_luc_giua_hai_lenh_thi_thu_lai_chu_khong_bo_ca_nguon_meta(self):
        """14/11/2026: trang vừa mở đoạn chat dựng lại giữa DOM.getDocument và DOM.querySelector, DevTools báo "Could not find node with given id" (RuntimeError) và video 75 phút
        bị bỏ sang Grok sau 34 giây. Nay thử lại tới khi ổn định."""
        dem = {"loi": 0, "dat": []}

        def cdp_call(m, params=None, *a, **k):
            if m == "DOM.querySelector" and dem["loi"] < 2:
                dem["loi"] += 1
                raise RuntimeError("Could not find node with given id")
            if m == "DOM.setFileInputFiles":
                dem["dat"].append(params["files"])
            return self.cdp_binh_thuong(m)
        page = "1.0 | 你好"
        out = self.run_ask(["", page] + [page] * 40, ['{"disabled": false}'], cdp_call=cdp_call)
        self.assertIn("你好", out)
        self.assertEqual(dem["loi"], 2)
        self.assertEqual(dem["dat"], [["x.mp4"]], "đặt file đúng một lần sau khi trang ổn định")

    def test_nodeid_cu_ngay_luc_dat_file_cung_duoc_thu_lai(self):
        dem = {"loi": 0}

        def cdp_call(m, params=None, *a, **k):
            if m == "DOM.setFileInputFiles" and dem["loi"] < 1:
                dem["loi"] += 1
                raise RuntimeError("Could not find node with given id")
            return self.cdp_binh_thuong(m)
        page = "1.0 | 你好"
        self.assertIn("你好", self.run_ask(["", page] + [page] * 40, ['{"disabled": false}'], cdp_call=cdp_call))
        self.assertEqual(dem["loi"], 1)

    def test_nodeid_cu_mai_thi_bao_loi_ro_va_loi_runtime_khac_van_bay_thang_ra(self):
        def luon_cu(m, *a, **k):
            if m == "DOM.querySelector":
                raise RuntimeError("Could not find node with given id")
            return self.cdp_binh_thuong(m)
        with self.assertRaises(mw.MetaWebError) as cm:
            self.run_ask([], [], cdp_call=luon_cu)
        self.assertIn("ô chọn file", str(cm.exception))
        self.assertIn("dựng lại", str(cm.exception))

        def loi_khac(m, *a, **k):
            if m == "DOM.querySelector":
                raise RuntimeError("Đã huỷ")
            return self.cdp_binh_thuong(m)
        with self.assertRaises(RuntimeError) as cm2:
            self.run_ask([], [], cdp_call=loi_khac)
        self.assertNotIsInstance(cm2.exception, mw.MetaWebError, "lỗi RuntimeError khác (huỷ...) không bị nuốt thành lỗi trang")
        self.assertIn("huỷ", str(cm2.exception))

    CHAT = "/prompt/aaaaaaaa-1111-2222-3333-444444444444"
    CHAT_MOI = "/prompt/bbbbbbbb-1111-2222-3333-444444444444"
    LOI_NHO = "Transcribe everything spoken in this video in simplified Chinese, exactly as heard.\nOutput one line per spoken sentence and nothing else."
    GIAO_DIEN = "\nHôm nay\nHỏi Meta AI...\nTức thì"

    def ask_trang(self, tra_loi, href=None, dang_viet=False, hrefs_sau=(), khi_dieu_huong=None, het_gio=None):
        """ask_video trên trang giả có đường dẫn và thanh bên: sau khi gửi, trang hiện lời nhờ rồi `tra_loi` (chuỗi, hoặc hàm(giây) -> chuỗi). Trả (kết quả hoặc
        lỗi, các lần điều hướng, giây đồng hồ giả lúc kết thúc)."""
        st = {"href": "https://www.meta.ai" + (href or self.CHAT), "gui": False, "dieu_huong": []}
        clock = {"t": 0.0}

        def fake_eval(c, s, expr, timeout=20):
            if expr == mw._SEND_CLICK:
                st["gui"] = True
                return True
            if expr == mw._SEND_STATE:
                return None if st["gui"] and dang_viet else '{"disabled": false}'
            if expr == "location.href":
                return st["href"]
            if expr == "location.pathname":
                return st["href"].replace("https://www.meta.ai", "")
            if expr == mw._DOAN_CHAT_JS:
                return json.dumps(list(hrefs_sau) + [self.CHAT] if st["gui"] else [self.CHAT])
            if "document.body.innerText" in expr:
                if not st["gui"]:
                    return ""
                phan = tra_loi(clock["t"]) if callable(tra_loi) else tra_loi
                return self.LOI_NHO + ("\n" + phan if phan else "") + self.GIAO_DIEN
            return None

        def cdp_call(m, params=None, *a, **k):
            if m == "Page.navigate":
                st["dieu_huong"].append(params["url"])
                st["href"] = params["url"]
                if khi_dieu_huong:
                    khi_dieu_huong(params["url"])
                return {}
            return self.cdp_binh_thuong(m)
        cdp = mock.Mock()
        cdp.call.side_effect = cdp_call
        vao = [mock.patch.object(mw, "_page", return_value=(cdp, "sid")), mock.patch.object(mw, "_open_chat"),
               mock.patch.object(mw.chat_web, "_eval", fake_eval), mock.patch.object(mw.time, "sleep", lambda s: clock.update(t=clock["t"] + s)),
               mock.patch.object(mw.time, "time", lambda: clock["t"]), mock.patch.object(mw, "set_last_session_url"), mock.patch.object(mw, "clear_last_session_url")]
        if het_gio:
            vao.append(mock.patch.object(mw, "ANSWER_TIMEOUT", het_gio))
        for p in vao:
            p.start()
        try:
            kq = mw.ask_video("x.mp4", self.LOI_NHO, {})
        except mw.MetaWebError as e:
            kq = e
        finally:
            for p in reversed(vao):
                p.stop()
        return kq, st["dieu_huong"], clock["t"]

    def test_meta_bao_loi_thi_bao_ngay_khong_cho_15_phut(self):
        """Lỗi AI web #122 (06/12/2026): Meta không ra dòng lời nào thì trước đây luôn chờ đủ `ANSWER_TIMEOUT` (15 phút) rồi mới sang Grok."""
        kq, dh, t = self.ask_trang("Đã xảy ra lỗi. Vui lòng thử lại.")
        self.assertIsInstance(kq, mw.MetaLoiPhiaMeta)
        self.assertIn("báo lỗi thay vì chép lời video: “Đã xảy ra lỗi. Vui lòng thử lại.”", str(kq))
        self.assertLess(t, 30)
        self.assertEqual(dh, [])

    def test_tra_loi_chu_khong_dung_dinh_dang_thi_bao_sau_mot_phut(self):
        kq, _, t = self.ask_trang("Xin lỗi, tôi không thể xem video này.")
        self.assertIsInstance(kq, mw.MetaWebError)
        self.assertIn("không có dòng lời nào đúng định dạng: “Xin lỗi, tôi không thể xem video này.”", str(kq))
        self.assertLess(t, mw.VIDEO_SAI_DINH_DANG + 10)

    def test_khong_tra_loi_gi_thi_tai_lai_mot_lan_roi_bao_khong_phan_hoi(self):
        kq, dh, t = self.ask_trang("")
        self.assertIsInstance(kq, mw.MetaKhongPhanHoi)
        self.assertIn("không phản hồi: đoạn chat chỉ có video và lời nhờ vừa gửi", str(kq))
        self.assertEqual(dh, ["https://www.meta.ai" + self.CHAT], "tải lại đúng đoạn chat MỘT lần")
        self.assertLess(t, 2 * mw.VIDEO_KHONG_PHAN_HOI + 20)
        from backend.ai.services import loi_ai_web
        self.assertIsNotNone(loi_ai_web.phan_loai(kq), "vẫn ghi bảng lỗi AI web")

    def test_tai_lai_thay_cau_tra_loi_thi_dung_no(self):
        doc = {"xong": False}
        kq, dh, _ = self.ask_trang(lambda t: "1.0 | 你好" if doc["xong"] else "", khi_dieu_huong=lambda url: doc.update(xong=True))
        self.assertIn("你好", kq)
        self.assertEqual(len(dh), 1)

    def test_con_nut_dung_thi_van_cho_nhu_cu(self):
        """Meta đang nghe (còn nút Dừng, chưa có chữ) lâu hơn mọi ngưỡng mới: không báo lỗi sớm, không tải lại."""
        kq, dh, t = self.ask_trang(lambda t: "" if t < 600 else "1.0 | 你好", dang_viet=True)
        self.assertIn("你好", kq)
        self.assertEqual(dh, [])
        self.assertGreater(t, 600)

    def test_trang_khong_tu_chuyen_sang_doan_chat_moi_thi_mo_no(self):
        """Như `generate_cover` (`MO_CHAT_SAU`): trang đứng ở trang chủ trong khi câu trả lời được viết ở đoạn chat mới của thanh bên."""
        doc = {"mo": False}
        kq, dh, _ = self.ask_trang(lambda t: "1.0 | 你好" if doc["mo"] else "", href="/", hrefs_sau=[self.CHAT_MOI],
                                   khi_dieu_huong=lambda url: doc.update(mo=True))
        self.assertIn("你好", kq)
        self.assertEqual(dh, ["https://www.meta.ai" + self.CHAT_MOI], "chỉ mở đoạn chat MỚI xuất hiện sau khi gửi")

    def test_het_gio_thi_loi_co_chan_doan(self):
        kq, _, _ = self.ask_trang("", dang_viet=True, het_gio=60)
        self.assertIn("không trả lời xong", str(kq))
        self.assertIn("không thấy nút Gửi", kq.chan_doan)
        self.assertIn("0 dòng đúng định dạng", kq.chan_doan)
        self.assertNotIn("Chẩn đoán", str(kq))

    def ask_ghi_nho(self, href):
        """Chạy ask_video trên trang giả mà `location.href` sau khi trả lời là `href`; trả (các lần mở chat, các lần ghi nhớ, số lần xoá nhớ)."""
        page = "1.0 | 你好"
        bodies = iter(["", page] + [page] * 40)
        last = {"b": ""}

        def fake_eval(c, s, expr, timeout=20):
            if expr == mw._SEND_CLICK:
                return True
            if expr == "location.href":
                return href
            if "aria-label" in expr and "disabled" in expr:
                return '{"disabled": false}'
            if "document.body.innerText" in expr:
                last["b"] = next(bodies, last["b"])
                return last["b"]
            return None
        cdp = mock.Mock()
        cdp.call.side_effect = self.cdp_binh_thuong
        clock = {"t": 0.0}
        with mock.patch.object(mw, "_page", return_value=(cdp, "sid")), mock.patch.object(mw, "_open_chat") as mo, \
                mock.patch.object(mw, "get_last_session_url", return_value="https://www.meta.ai/prompt/cccccccc-1111-2222-3333-444444444444"), \
                mock.patch.object(mw, "set_last_session_url") as ghi, mock.patch.object(mw, "clear_last_session_url") as xoa, \
                mock.patch.object(mw.chat_web, "_eval", fake_eval), mock.patch.object(mw.time, "sleep", lambda s: clock.update(t=clock["t"] + s)), \
                mock.patch.object(mw.time, "time", lambda: clock["t"]):
            self.assertIn("你好", mw.ask_video("x.mp4", "p", {}))
        return mo.call_args_list, [c.args[0] for c in ghi.call_args_list], xoa.call_count

    def test_moi_video_mot_doan_chat_moi_va_nho_doan_chat_do_cho_viet_tiep(self):
        """29/11/2026: code cũ định dùng lại đoạn chat đã nhớ cho video MỚI (câu trả lời đọc từ cả trang nên lẫn dòng của video trước) nhưng chỉ nhớ địa chỉ có
        "/c/" hoặc "/chat/", mà đoạn chat Meta là `/prompt/<mã>`, nên không bao giờ nhớ được. Nay: luôn chat mới, nhớ đúng `/prompt/<mã>` cho `hoi_tiep`."""
        chat = "https://www.meta.ai/prompt/aaaaaaaa-1111-2222-3333-444444444444"
        mo, ghi, xoa = self.ask_ghi_nho(chat)
        self.assertEqual(len(mo), 1)
        self.assertTrue(mo[0].kwargs.get("force_new"), "không mở lại đoạn chat của video trước dù đã nhớ")
        self.assertIsNone(mo[0].kwargs.get("url"))
        self.assertEqual(ghi, [chat])
        self.assertEqual(xoa, 1, "bỏ đoạn chat của video trước ngay khi bắt đầu video mới")

    def test_dia_chi_khong_phai_doan_chat_meta_thi_khong_nho(self):
        for href in ("https://www.meta.ai/", "https://www.meta.ai/c/123", "https://evil.example/prompt/aaaaaaaa-1111-2222-3333-444444444444",
                     "http://www.meta.ai/prompt/aaaaaaaa-1111-2222-3333-444444444444"):
            _, ghi, _ = self.ask_ghi_nho(href)
            self.assertEqual(ghi, [], href)

    def test_tab_bi_dong_giua_chung_thi_bao_ro_chu_khong_bay_cau_devtools_tho(self):
        """Lỗi AI web #110 (29/11/2026): lỗi DevTools cũng là RuntimeError nên trước đây `except RuntimeError: raise` (để huỷ đi thẳng) cho câu
        "Session with given id not found." bay thẳng lên lời gốc và không đóng phiên đã hỏng."""
        def tab_dong(m, *a, **k):
            if m == "DOM.enable":
                raise RuntimeError("Session with given id not found.")
            return self.cdp_binh_thuong(m)
        with mock.patch.object(mw, "_close_session") as dong, self.assertRaises(mw.MetaWebError) as cm:
            self.run_ask([], [], cdp_call=tab_dong)
        self.assertEqual(str(cm.exception), mw.THONG_BAO_TAB_DONG)
        self.assertIn("Session with given id not found", cm.exception.chan_doan)
        self.assertEqual(dong.call_count, 1, "bỏ cửa sổ đã mất tab để lần sau mở cửa sổ mới")
        self.assertFalse(mw._last["ok"])


class HoiTiepTest(unittest.TestCase):
    """hoi_tiep: gửi MỘT tin chữ vào đoạn chat đang mở rồi lấy phần trả lời mới, với trang giả."""
    TRUOC = "Phiên cũ\n0.5 | 大家好\n3.0 | 再见"

    CHAT_NGHE = "https://www.meta.ai/prompt/aaaaaaaa-1111-2222-3333-444444444444"     # đoạn chat của lần nghe video (đúng dạng `RE_CHAT`)

    def chay(self, bodies, href="https://www.meta.ai/prompt/abc123def456", send_ok=True, last_url="", han_cho_gui=None, mo_den=None):
        """`mo_den`: trang thật sự tới đâu sau khi mở lại đoạn chat (mặc định đúng địa chỉ được mở; đoạn chat đã bị dọn thì về trang chủ)."""
        cdp = mock.Mock()
        bodies = iter(bodies)
        cur = {"b": self.TRUOC, "href": href}
        gui = {"da_gui": False, "mo_lai": None}

        def fake_eval(c, s, expr, timeout=20):
            if expr == "location.href":
                return cur["href"]
            if expr == mw._SEND_CLICK:
                gui["da_gui"] = True
                return send_ok
            if "aria-label" in expr and "disabled" in expr:
                return '{"disabled": false}'
            if "document.body.innerText" in expr:
                if gui["da_gui"]:
                    cur["b"] = next(bodies, cur["b"])
                return cur["b"]
            return None
        clock = {"t": 0.0}

        def mo_lai(c, s, url=None, force_new=False):
            gui["mo_lai"] = url
            cur["href"] = mo_den or url
        with mock.patch.object(mw, "_page", return_value=(cdp, "sid")), mock.patch.object(mw, "_open_chat", mo_lai), \
                mock.patch.object(mw, "get_last_session_url", return_value=last_url), mock.patch.object(mw, "clear_last_session_url") as xoa, \
                mock.patch.object(mw.chat_web, "_eval", fake_eval), mock.patch.object(mw.time, "sleep", lambda s: clock.update(t=clock["t"] + s)), \
                mock.patch.object(mw.time, "time", lambda: clock["t"]):
            try:
                kq = mw.hoi_tiep("viết tiếp đi", {}, do_dai=han_cho_gui)
            except mw.MetaWebError as e:
                kq = e
            gui["xoa_nho"] = xoa.call_count
            return kq, gui

    def test_tra_ve_chi_phan_chu_moi_sau_khi_gui(self):
        moi = self.TRUOC + "\nviết tiếp đi\n1260.0 | 继续\n1320.0 | 然后"
        out, gui = self.chay(["", self.TRUOC + "\nviết tiếp đi", moi] + [moi] * 60)
        self.assertTrue(gui["da_gui"])
        self.assertEqual([l[0] for l in mw.parse_lines(out)], [1260.0, 1320.0], "dòng của lần nghe trước không lẫn vào phần mới")
        self.assertIsNone(gui["mo_lai"], "đang ở trong đoạn chat thì không điều hướng, chỉ gõ tiếp")

    def test_tra_loi_khong_co_dong_lam_thoi_nao_van_la_ket_qua_hop_le(self):
        moi = self.TRUOC + "\nviết tiếp đi\nXin lỗi, không còn gì để thêm."
        out, _ = self.chay(["", moi] + [moi] * 60)
        self.assertEqual(mw.parse_lines(out), [])
        self.assertIn("không còn gì", out)

    def test_trang_khong_con_o_doan_chat_thi_mo_lai_doan_chat_da_nho(self):
        moi = self.TRUOC + "\nviết tiếp đi\n1260.0 | 继续"
        _, gui = self.chay(["", moi] + [moi] * 60, href="https://www.meta.ai/", last_url=self.CHAT_NGHE)
        self.assertEqual(gui["mo_lai"], self.CHAT_NGHE)
        self.assertTrue(gui["da_gui"])

    def test_trang_dang_o_doan_chat_khac_thi_mo_lai_dung_doan_chat_cua_lan_nghe(self):
        """29/11/2026: trước đây trang ở BẤT KỲ đoạn chat nào (đoạn chat dịch, tạo ảnh của lượt chen giữa) cũng được coi là chỗ viết tiếp."""
        moi = self.TRUOC + "\nviết tiếp đi\n1260.0 | 继续"
        _, gui = self.chay(["", moi] + [moi] * 60, href="https://www.meta.ai/prompt/bbbbbbbb-1111-2222-3333-444444444444", last_url=self.CHAT_NGHE)
        self.assertEqual(gui["mo_lai"], self.CHAT_NGHE)
        self.assertTrue(gui["da_gui"])

    def test_dang_o_dung_doan_chat_da_nho_thi_khong_dieu_huong(self):
        moi = self.TRUOC + "\nviết tiếp đi\n1260.0 | 继续"
        _, gui = self.chay(["", moi] + [moi] * 60, href=self.CHAT_NGHE, last_url=self.CHAT_NGHE)
        self.assertIsNone(gui["mo_lai"])
        self.assertTrue(gui["da_gui"])

    def test_doan_chat_da_nho_bi_don_thi_bao_loi_khong_gui_vao_trang_dang_hien(self):
        out, gui = self.chay([], href="https://www.meta.ai/", last_url=self.CHAT_NGHE, mo_den="https://www.meta.ai/")
        self.assertIsInstance(out, mw.MetaWebError)
        self.assertIn("không mở lại được đoạn chat", str(out))
        self.assertFalse(gui["da_gui"], "không gửi lời nhờ viết tiếp vào trang không có video")
        self.assertEqual(gui["xoa_nho"], 1, "bỏ địa chỉ đã nhớ không còn dùng được")

    def test_khong_con_doan_chat_nao_la_loi_ro_rang_khong_mo_chat_moi(self):
        out, gui = self.chay([], href="https://www.meta.ai/", last_url="")
        self.assertIsInstance(out, mw.MetaWebError)
        self.assertIn("không còn đoạn chat", str(out))
        self.assertFalse(gui["da_gui"])

    def test_han_cho_theo_do_dai_va_loi_neu_trang_khong_doi_gi(self):
        out, _ = self.chay([], han_cho_gui=4500.0)                # trang không đổi sau khi gửi: chờ hết hạn rồi báo lỗi
        self.assertIsInstance(out, mw.MetaWebError)
        self.assertIn("37 phút", str(out))

    def test_phan_moi_khi_trang_khong_chi_noi_them(self):
        self.assertEqual(mw._phan_moi("abc", "abcdef", "p"), "def")
        self.assertEqual(mw._phan_moi("khác", "...viết tiếp đi\nnội dung mới", "viết tiếp đi"), "\nnội dung mới")
        self.assertEqual(mw._phan_moi("khác", "toàn bộ", "không có trong trang"), "toàn bộ")

    def test_loi_nho_neu_khoang_thieu_va_khong_giong_dong_loi_thoai(self):
        p = mw.prompt_tiep([(1208.0, 4500.0), (10.0, 20.0)], "zh")
        self.assertIn("1208s to 4500s", p)
        self.assertIn("simplified Chinese", p)
        self.assertEqual(mw.parse_lines(p), [])


def _ff(*a):
    """Chạy ffmpeg tạo tệp mẫu."""
    subprocess.run([mt.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *a], check=True, capture_output=True)


def _probe(path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,height,channels,sample_rate,bit_rate", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    return {"dur": float(d["format"]["duration"]), "streams": {s["codec_type"]: s for s in d["streams"]}}


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class BanNheTest(DubEnvCase):
    """Video lớn (đã gặp: marathon 1080x1920 dài 21 phút, 737 MB) không được làm cả quy trình lỗi: gửi Meta AI bản nhẹ, chỉ cần giọng nói."""

    def setUp(self):
        super().setUp()
        self.work = self.base / "work"
        self.work.mkdir()
        self._p = [mock.patch.object(mt, "THU_MUC_BIEN_TAP", self.base / "edit")]
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        super().tearDown()

    def them_muc_tach_hinh_tieng(self):
        """Mục kiểu Bilibili: hình và tiếng là HAI file (giống video marathon), tiếng dài 5 giây."""
        _ff("-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.root / "Bilibili/K/h.mp4"))
        _ff("-f", "lavfi", "-i", "sine=frequency=330:duration=5", "-c:a", "aac", str(self.root / "Bilibili/K/t.m4a"))
        muc = mt.lib._load_index()
        muc.append({"id": "b1", "key": "k:b1", "url": "", "title": "T", "rel": "Bilibili/K/h.mp4", "ext": "mp4", "audio_rel": "Bilibili/K/t.m4a", "audio_ext": "m4a",
                    "duration": 5, "size": 1, "added_at": "2026-10-01T10:00:00", "platform": "Bilibili"})
        mt.lib._save_index(muc)

    def test_file_nho_cung_gui_ban_nhe_khong_gui_nguyen_file_goc(self):
        """14/11/2026: bỏ nhánh gửi nguyên video gốc; kể cả file nhỏ cũng là bản nhẹ (hình đen + giọng)."""
        item = mt.lib.get_item("a1")
        out = mt._prepare(item, self.work)
        self.assertEqual(Path(out).name, "meta-nhe.mp4")
        self.assertNotEqual(Path(out), Path(mt.lib.source_path("a1")[0]))

    def test_muc_tach_hinh_tieng_nho_cung_ra_ban_nhe_lay_tieng_tu_file_tieng_rieng(self):
        self.them_muc_tach_hinh_tieng()
        out = mt._prepare(mt.lib.get_item("b1"), self.work)
        self.assertEqual(Path(out).name, "meta-nhe.mp4")
        info = _probe(out)
        self.assertEqual(info["streams"]["video"]["height"], 240)      # hình đen, không giữ hình 360p của file hình gốc
        self.assertAlmostEqual(info["dur"], 5, delta=0.6)

    def test_file_lon_thi_tao_ban_nhe_giu_nguyen_thoi_luong_va_tieng(self):
        item = mt.lib.get_item("a1")
        job = {}
        out = mt._prepare(item, self.work, job)
        self.assertEqual(Path(out).name, "meta-nhe.mp4")
        info = _probe(out)
        self.assertEqual(info["streams"]["video"]["codec_name"], "h264")
        self.assertEqual(info["streams"]["video"]["height"], 240)      # thu nhỏ 240p (hình thật hoặc hình đen dự phòng)
        self.assertEqual(info["streams"]["audio"]["codec_name"], "aac")
        self.assertAlmostEqual(info["dur"], 6, delta=0.8)               # mốc thời gian giữ nguyên để lời có mốc giờ vẫn khớp
        self.assertIn("bản nhẹ", job["stage"])

    def test_muc_tach_hinh_tieng_lon_lay_tieng_tu_file_tieng_rieng(self):
        self.them_muc_tach_hinh_tieng()
        out = mt._prepare(mt.lib.get_item("b1"), self.work)
        info = _probe(out)
        self.assertEqual(info["streams"]["audio"]["codec_name"], "aac")
        self.assertAlmostEqual(info["dur"], 5, delta=0.8)

    def lenh_ffmpeg(self, goi):
        return [c.args[0] for c in goi.call_args_list if c.args and str(c.args[0][0]) == str(mt.FFMPEG)]

    def test_ban_nhe_la_hinh_den_va_tieng_aac_32k_mono_chi_mot_lenh_va_giu_thoi_gian(self):
        """Một lệnh ffmpeg duy nhất (không giải mã video gốc): hình đen + tiếng AAC 32 kbps mono 16 kHz; thời lượng tiếng không đổi nên mốc giờ vẫn khớp."""
        goc = _probe(mt.lib.source_path("a1")[0])
        with mock.patch.object(mt.subprocess, "run", wraps=subprocess.run) as goi:
            out = mt._prepare(mt.lib.get_item("a1"), self.work)
        lenh = self.lenh_ffmpeg(goi)
        self.assertEqual(len(lenh), 1)
        self.assertTrue(any("color=c=black" in str(x) for x in lenh[0]))
        self.assertNotIn("nokey", lenh[0])
        info = _probe(out)
        au = info["streams"]["audio"]
        self.assertEqual((au["codec_name"], int(au["channels"]), int(au["sample_rate"])), ("aac", 1, mt.AAC_HZ))
        self.assertLessEqual(int(au["bit_rate"]), mt.AAC_KBPS * 1000 * 1.25)
        self.assertEqual(info["streams"]["video"]["height"], 240)
        self.assertAlmostEqual(info["dur"], goc["dur"], delta=0.3)

    def test_ban_nhe_nho_hon_nhieu_so_voi_tieng_goc_stereo_cao(self):
        """Tiếng gốc stereo 44,1 kHz 128 kbps (như video Bilibili thật) => bản nhẹ 32 kbps mono chỉ còn chừng 1/4."""
        _ff("-f", "lavfi", "-i", "anoisesrc=d=60:c=pink:r=44100", "-ac", "2", "-c:a", "aac", "-b:a", "128k", str(self.root / "Bilibili/K/v.mp4"))
        goc = Path(mt.lib.source_path("a1")[0]).stat().st_size
        out = mt._prepare(mt.lib.get_item("a1"), self.work)
        self.assertLess(Path(out).stat().st_size, goc * 0.3)

    def test_ffmpeg_hong_thi_bao_loi_ro_khong_nem_loi_la(self):
        item = mt.lib.get_item("a1")
        with mock.patch.object(mt.subprocess, "run", return_value=mock.Mock(returncode=1, stderr="boom")):
            with self.assertRaises(RuntimeError) as cm:
                mt._prepare(item, self.work)
        self.assertIn("bản nhẹ", str(cm.exception))

    def test_ca_quy_trinh_voi_file_vuot_gioi_han_van_chay_nho_ban_nhe(self):
        gui = {}
        goc = Path(mt.lib.source_path("a1")[0]).stat().st_size / 1048576

        def hoi(path, prompt, job, **kw):
            gui["path"], gui["size"] = path, Path(path).stat().st_size / 1048576
            return ANSWER
        item = mt.lib.get_item("a1")
        with mock.patch.object(mt, "MAX_MB", goc * 0.9), mock.patch.object(mw, "ask_video", hoi):
            res = mt.run({}, item, "zh")           # file gốc vượt MAX_MB, bản nhẹ thì không
        self.assertEqual(res["by"], "meta")
        self.assertEqual(Path(gui["path"]).name, "meta-nhe.mp4")
        self.assertLess(gui["size"], goc)

    def run_voi_cau_tra_loi(self, tra_loi, **kw):
        """`mt.run` với Meta AI giả trả `tra_loi`; trả (kết quả, lời nhờ đã gửi)."""
        gui = {}

        def hoi(path, prompt, job, **kw):
            gui["prompt"], gui["file"] = prompt, Path(path).name
            return tra_loi
        with mock.patch.object(mw, "ask_video", hoi):
            res = mt.run({}, mt.lib.get_item("a1"), "zh", **kw)
        return res, gui

    def test_meta_chi_chep_loi_khong_dich_loi_nho_khong_doi_hoi_ban_dich(self):
        res, gui = self.run_voi_cau_tra_loi("0.5 | 大家好\n3.3 | 中秋国庆小长假，\n5.5 | 继续上班的，")
        self.assertIn("Do NOT translate", gui["prompt"])
        self.assertNotIn("Vietnamese", gui["prompt"])
        self.assertEqual(gui["file"], "meta-nhe.mp4")
        self.assertEqual((res["by"], res["lang"], [c[2] for c in res["cues"]]), ("meta", "zh", ["大家好", "中秋国庆小长假，", "继续上班的，"]))
        self.assertNotIn("vi", res, "đã bỏ bản dịch kèm theo: bước dịch của quy trình lo")

    def test_cau_tra_loi_van_co_cot_dich_thi_van_doc_duoc_va_bo_cot_dich(self):
        res, _ = self.run_voi_cau_tra_loi(ANSWER)
        self.assertEqual([c[2] for c in res["cues"]], ["大家好", "中秋国庆小长假，假期人群实力排行，", "继续上班的，", "只有这种人群吧，"])
        self.assertTrue(all("Kỳ" not in c[2] and "Xin chào" not in c[2] for c in res["cues"]))

    def test_moc_gio_meta_duoc_ghim_theo_song_am_va_loi_ghim_khong_lam_hong_nguon(self):
        da_goi = {}

        def ghim(dong, pcm=None, db=None):
            da_goi["n"] = len(dong)
            return [(g + 0.25, n, c) for g, n, c in dong], len(dong)
        with mock.patch.object(mt.moc_giong_noi, "doc_muc_db", return_value=object()), mock.patch.object(mt.moc_giong_noi, "ghim_dong", ghim):
            res, _ = self.run_voi_cau_tra_loi("1.0 | 你好\n3.0 | 再见")
        self.assertEqual(da_goi["n"], 2)
        self.assertEqual([c[0] for c in res["cues"]], [1.25, 3.25])
        mt.lib.clear_cues("a1")
        with mock.patch.object(mt.moc_giong_noi, "doc_muc_db", side_effect=RuntimeError("không đọc được âm thanh")):
            res, _ = self.run_voi_cau_tra_loi("1.0 | 你好\n3.0 | 再见")
        self.assertEqual([c[0] for c in res["cues"]], [1.0, 3.0], "ghim lỗi thì giữ nguyên mốc Meta AI chứ không bỏ nguồn")

    def test_video_dai_hon_mot_gio_khong_bi_chan_va_truyen_do_dai_de_keo_dai_han_cho(self):
        """Người dùng 14/11/2026: Meta AI vẫn nhận video dài hơn 1 giờ, nên không còn giới hạn thời lượng; độ dài đi vào `ask_video(do_dai=)`."""
        da_goi = {}

        def hoi(path, prompt, job, force_new=False, do_dai=None):
            da_goi["do_dai"] = do_dai
            return "1.0 | 你好\n4490.0 | 再见"                         # phủ tới gần cuối nên lớp đánh giá độ phủ không phải nhờ viết tiếp
        with mock.patch.object(mt, "_do_file", return_value={"duration": 4500.0, "has_video": True, "has_audio": True}), mock.patch.object(mw, "ask_video", hoi):
            res = mt.run({}, mt.lib.get_item("a1"), "zh")
        self.assertEqual(res["by"], "meta")
        self.assertEqual(da_goi["do_dai"], 4500.0)

    def chay_video_dai(self, cau_dau: str, viet_tiep):
        """`mt.run` với video 4500 giây (1 giờ 15), Meta AI trả `cau_dau` rồi `viet_tiep(prompt, lần)` cho mỗi lần nhờ viết tiếp; trả (kết quả hoặc lỗi, danh sách lời nhờ viết tiếp)."""
        da_nho = []

        def tiep(prompt, job, do_dai=None):
            da_nho.append(prompt)
            return viet_tiep(prompt, len(da_nho))
        with mock.patch.object(mt, "_do_file", return_value={"duration": 4500.0, "has_video": True, "has_audio": True}), \
                mock.patch.object(mw, "ask_video", lambda *a, **kw: cau_dau), mock.patch.object(mw, "hoi_tiep", tiep):
            try:
                return mt.run({}, mt.lib.get_item("a1"), "zh"), da_nho
            except RuntimeError as e:
                return e, da_nho

    def test_tra_loi_cut_o_phut_20_thi_viet_tiep_trong_cung_chat_cho_den_du(self):
        """Người dùng 14/11/2026: video 1 giờ mà AI chỉ trích xuất tới phút 20 thì phải gọi lại đoạn chat đó để viết tiếp phần còn thiếu, rồi đánh giá lại."""
        cau_dau = "\n".join(f"{t}.0 | câu {t}" for t in range(0, 1201, 60))      # tới giây 1200 (phút 20) của 4500 giây
        res, da_nho = self.chay_video_dai(cau_dau, lambda p, lan: "\n".join(f"{t}.0 | câu {t}" for t in range(1260, 4501, 60)))
        self.assertEqual(len(da_nho), 1, "một lần viết tiếp là đủ")
        self.assertIn("1212s to 4500s", da_nho[0], "lời nhờ nêu đúng khoảng còn thiếu, tính từ đầu video")
        self.assertNotRegex(da_nho[0], r"(?m)^\s*\d+(?:\.\d+)?\s*\|", "lời nhờ không được có dòng giống một dòng lời thoại")
        giay = [c[0] for c in res["cues"]]
        self.assertEqual(giay[0], 0.0)
        self.assertEqual(giay[-1], 4500.0)
        self.assertEqual(len(giay), 21 + 55)
        self.assertEqual(giay, sorted(giay))
        self.assertEqual(mt.lib.cues_by("a1"), "meta")

    def test_viet_tiep_lap_lai_dong_cu_thi_khong_bi_nhan_doi(self):
        cau_dau = "\n".join(f"{t}.0 | câu {t}" for t in range(0, 1201, 60))
        res, _ = self.chay_video_dai(cau_dau, lambda p, lan: cau_dau + "\n" + "\n".join(f"{t}.0 | câu {t}" for t in range(1260, 4501, 60)))
        self.assertEqual(len(res["cues"]), 21 + 55, "dòng cũ lặp lại trong câu trả lời mới bị lọc")

    def test_viet_tiep_van_thieu_thi_toi_da_ba_lan_roi_bao_loi_va_khong_luu(self):
        cau_dau = "\n".join(f"{t}.0 | câu {t}" for t in range(0, 1201, 60))
        res, da_nho = self.chay_video_dai(cau_dau, lambda p, lan: f"{1260 + lan * 60}.0 | thêm một câu {lan}")     # mỗi lần chỉ thêm một dòng
        self.assertIsInstance(res, RuntimeError)
        self.assertNotIsInstance(res, mt.MetaGanDu, "thiếu ~70% không phải gần đủ")
        self.assertIn("chép lời chưa đủ", str(res))
        self.assertIn("3 lần nhờ viết tiếp", str(res))
        self.assertEqual(len(da_nho), 3)
        self.assertIsNone(mt.lib.cues_by("a1"), "thiếu quá dung sai thì KHÔNG lưu: quy trình rơi xuống Grok")
        self.assertEqual(mt.lib.get_checkpoint("a1", mt.DIEM_DUNG, "bat-ky"), {})

    def test_thieu_qua_2_phan_tram_nhung_duoi_5_thi_nem_gan_du_mang_san_loi_va_chua_luu(self):
        """16/11/2026: video 71 phút "thiếu" 1:42 (2,4%) sau 3 lần viết tiếp làm cả bước lỗi, mất 7 phút nghe. Nay `MetaGanDu` mang sẵn lời đã ghim giờ để `gather_cues` dùng
        khi không còn nguồn nghe nào khác; ở đây chưa lưu."""
        cau_dau = "\n".join(f"{t}.0 | câu {t}" for t in range(0, 4381, 60))       # đuôi thiếu 4500 - 4392 = 108 giây: quá 90 (2%), dưới 225 (5%)
        res, da_nho = self.chay_video_dai(cau_dau, lambda p, lan: "Xin lỗi, tôi đã chép hết.")
        self.assertIsInstance(res, mt.MetaGanDu)
        self.assertEqual(len(da_nho), 2, "vẫn nhờ viết tiếp như cũ trước khi kết luận")
        self.assertEqual(len(res.cues), 74)
        self.assertEqual((res.cues[0][2], res.cues[-1][0]), ("câu 0", 4380.0))
        self.assertEqual(res.lang, "zh")
        self.assertTrue(res.dg["gan_du"])
        self.assertFalse(res.dg["du"])
        self.assertIsNone(mt.lib.cues_by("a1"), "chưa lưu: nguồn nghe sau có thể đủ hơn")

    def test_viet_tiep_khong_co_dong_nao_hai_lan_lien_thi_dung_som(self):
        cau_dau = "\n".join(f"{t}.0 | câu {t}" for t in range(0, 1201, 60))
        res, da_nho = self.chay_video_dai(cau_dau, lambda p, lan: "Xin lỗi, tôi không thể tiếp tục.")
        self.assertIsInstance(res, RuntimeError)
        self.assertEqual(len(da_nho), 2, "hai lần liền không thêm được dòng nào thì không tốn thêm lượt")

    def test_thieu_trong_dung_sai_thi_khong_nho_viet_tiep(self):
        cau_dau = "\n".join(f"{t}.0 | câu {t}" for t in range(0, 4441, 60))         # dòng cuối ở 4440: đuôi còn 4500 - 4452 = 48 giây, dưới 2% (90 giây)
        res, da_nho = self.chay_video_dai(cau_dau, lambda p, lan: self.fail("đủ rồi, không được viết tiếp"))
        self.assertEqual(da_nho, [])
        self.assertEqual(res["by"], "meta")

    def test_viet_tiep_bao_loi_thi_thoi_nho_va_danh_gia_phan_da_co_khong_vut_ca_cau_tra_loi(self):
        """Trước 16/11/2026 lỗi khi viết tiếp bỏ luôn cả câu trả lời đầu (7 phút nghe). Nay thôi nhờ viết tiếp, đánh giá phần đã có: thiếu nhiều thì vẫn là lỗi (kèm lý do viết
        tiếp hỏng), gần đủ thì là `MetaGanDu`."""
        def hong(p, lan):
            raise mw.MetaWebError("Meta AI không còn đoạn chat của lần nghe trước để viết tiếp.")
        res, da_nho = self.chay_video_dai("0.0 | chỉ một câu", hong)
        self.assertIsInstance(res, RuntimeError)
        self.assertNotIsInstance(res, mw.MetaWebError)
        self.assertIn("chép lời chưa đủ", str(res))
        self.assertIn("viết tiếp bị lỗi: Meta AI không còn đoạn chat", str(res))
        self.assertEqual(len(da_nho), 1, "lỗi một lần là thôi, không chờ thêm lượt viết tiếp nào")
        res, _ = self.chay_video_dai("\n".join(f"{t}.0 | câu {t}" for t in range(0, 4381, 60)), hong)
        self.assertIsInstance(res, mt.MetaGanDu, "câu trả lời gần đủ không bị vứt chỉ vì viết tiếp hỏng")

    def test_huy_luc_viet_tiep_van_bay_thang_ra(self):
        def huy(p, lan):
            raise RuntimeError("Đã huỷ")
        res, _ = self.chay_video_dai("0.0 | chỉ một câu", huy)
        self.assertEqual(str(res), "Đã huỷ")

    def test_cau_tra_loi_luu_lam_diem_dung_bi_cat_ngang_thi_lan_sau_khong_gui_lai_video(self):
        """Làm đến đâu lưu đến đó: huỷ / server khởi động lại trong lúc chờ đọc phụ đề trên hình thì lần sau dùng lại câu trả lời, không gửi lại video cho Meta AI."""
        cau_tra_loi = "\n".join(f"{t}.0 | câu {t}" for t in range(0, 4491, 60)) + "\n4490.0 | câu cuối"
        tep = {"duration": 4500.0, "has_video": True, "has_audio": True}
        with mock.patch.object(mt, "_do_file", return_value=tep), mock.patch.object(mw, "ask_video", lambda *a, **kw: cau_tra_loi), \
                mock.patch.object(mt, "_chinh_gio_theo_phu_de", side_effect=RuntimeError("Đã huỷ")):
            with self.assertRaises(RuntimeError):
                mt.run({}, mt.lib.get_item("a1"), "zh")
        self.assertIsNone(mt.lib.cues_by("a1"))
        with mock.patch.object(mt, "_do_file", return_value=tep), mock.patch.object(mw, "ask_video", lambda *a, **kw: self.fail("không được gửi lại video")):
            res = mt.run({}, mt.lib.get_item("a1"), "zh")
        self.assertEqual(res["by"], "meta")
        self.assertEqual(res["cues"][-1][2], "câu cuối")
        khoa = mt._khoa_diem_dung(mt.lib.get_item("a1"), 4500.0, mw.prompt_for("zh"))
        self.assertEqual(mt.lib.get_checkpoint("a1", mt.DIEM_DUNG, khoa), {}, "đã lưu lời gốc thì bỏ điểm dừng")

    def test_diem_dung_da_chinh_gio_thi_dung_lai_nhung_khong_nho_viet_tiep_vao_doan_chat_dang_mo(self):
        """Câu trả lời lấy từ điểm dừng: đoạn chat đang mở có thể đã là của video khác nên KHÔNG viết tiếp; thiếu thì kết luận ngay (ở đây thiếu nhiều nên là lỗi)."""
        cau_dau = "\n".join(f"{t}.0 | câu {t}" for t in range(0, 1201, 60))
        tep = {"duration": 4500.0, "has_video": True, "has_audio": True}
        with mock.patch.object(mt, "_do_file", return_value=tep), mock.patch.object(mw, "ask_video", lambda *a, **kw: cau_dau), \
                mock.patch.object(mt.do_phu_loi, "bo_sung_den_du", side_effect=RuntimeError("Đã huỷ")):
            with self.assertRaises(RuntimeError):
                mt.run({}, mt.lib.get_item("a1"), "zh")
        khoa = mt._khoa_diem_dung(mt.lib.get_item("a1"), 4500.0, mw.prompt_for("zh"))
        self.assertEqual(len(mt.lib.get_checkpoint("a1", mt.DIEM_DUNG, khoa)["dong"]), 21, "đã lưu cả các dòng đã chỉnh giờ")
        job = {}
        with mock.patch.object(mt, "_do_file", return_value=tep), mock.patch.object(mw, "ask_video", lambda *a, **kw: self.fail("không được gửi lại video")), \
                mock.patch.object(mw, "hoi_tiep", lambda *a, **kw: self.fail("không được viết tiếp vào đoạn chat đang mở")):
            with self.assertRaises(RuntimeError) as cm:
                mt.run(job, mt.lib.get_item("a1"), "zh")
        self.assertIn("chép lời chưa đủ", str(cm.exception))
        self.assertEqual(mt.lib.get_checkpoint("a1", mt.DIEM_DUNG, khoa), {}, "đã kết luận: lần sau hỏi Meta AI lại từ đầu")

    def test_lam_lai_tu_buoc_loi_goc_bo_ca_cau_tra_loi_meta_con_do(self):
        from backend.dung_video.services import quy_trinh_chuan
        mt.lib.save_checkpoint("a1", mt.DIEM_DUNG, "k", {"tra_loi": "0.0 | câu"})
        quy_trinh_chuan.invalidate("a1", "transcript")
        self.assertEqual(mt.lib.get_checkpoint("a1", mt.DIEM_DUNG, "k"), {})

    def test_han_cho_cau_tra_loi_tang_theo_do_dai_video(self):
        """Video 75 phút: mức tối thiểu 900 giây sát giới hạn (~13 phút trả lời đã đo), nên hạn chờ phải lớn hơn khi video dài."""
        def chay(do_dai):
            cdp = mock.Mock()
            cdp.call.side_effect = lambda m, *a, **k: {"root": {"nodeId": 1}} if m == "DOM.getDocument" else {"nodeId": 7} if m == "DOM.querySelector" else {}
            clock = {"t": 0.0}

            def fake_eval(c, s, expr, timeout=20):
                if expr == mw._SEND_CLICK:
                    return True
                if "aria-label" in expr and "disabled" in expr:
                    return '{"disabled": false}'
                if "document.body.innerText" in expr:
                    return "đang nghe " + str(int(clock["t"]))          # chữ đổi liên tục và không có dòng đúng định dạng: không bao giờ xong, chỉ hết hạn chờ
                return None
            with mock.patch.object(mw, "_page", return_value=(cdp, "sid")), mock.patch.object(mw, "_open_chat"), \
                    mock.patch.object(mw.chat_web, "_eval", fake_eval), mock.patch.object(mw.time, "sleep", lambda s: clock.update(t=clock["t"] + s)), \
                    mock.patch.object(mw.time, "time", lambda: clock["t"]):
                with self.assertRaises(mw.MetaWebError) as cm:
                    mw.ask_video("x.mp4", "p", {}, do_dai=do_dai)
            return clock["t"], str(cm.exception)
        t_ngan, _ = chay(None)
        t_dai, loi = chay(4500.0)
        self.assertLess(t_ngan, 1000)
        self.assertGreater(t_dai, 2200, "75 phút x 0,5 = 2250 giây")
        self.assertIn("37 phút", loi)

    def test_tra_loi_sai_dinh_dang_la_loi_ro_va_don_thu_muc_tam(self):
        with mock.patch.object(mw, "ask_video", lambda *a, **kw: "Xin lỗi, tôi không nghe được video này."):
            with self.assertRaises(RuntimeError) as cm:
                mt.run({}, mt.lib.get_item("a1"), "zh")
        self.assertIn("không đúng định dạng", str(cm.exception))
        self.assertFalse(list((self.base / "edit" / "tmp").glob("*")), "phải dọn thư mục tạm")


if __name__ == "__main__":
    unittest.main()
