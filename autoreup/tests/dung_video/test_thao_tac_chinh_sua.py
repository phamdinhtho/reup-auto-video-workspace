"""Từng thao tác của chỉnh sửa tự động (cắt, che, logo, watermark...) được liệt kê thành bước con của công đoạn Chỉnh sửa, kể cả khi cả chuỗi đã gộp vào lần mã hoá
của bước dựng (lúc đó công đoạn không còn lệnh ffmpeg riêng nên trước đây chỉ có một dòng "gộp vào lần mã hoá"). Test thuần, không cần ffmpeg."""

import unittest

from backend.dung_video.models.chinh_sua import EditJob, EditLogo, EditRegion, EditSource, EditWatermark, SubStyle
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit, AutoEditLogo, CoverCorners, CoverSubs, CoverText
from backend.giong_noi.models.long_tieng import DubJob
from backend.dung_video.services import quy_trinh_chuan
from backend.giong_noi.services import long_tieng
from backend.tu_dong_hoa.services import quy_trinh


def _cau_hinh() -> AutoEdit:
    return AutoEdit(trim_start=3, trim_end=5, logo=AutoEditLogo(position="br", size=20), watermark=EditWatermark(text="Thơ Phạm Review"),
                    regions=[EditRegion(x=0.1, y=0.1, w=0.2, h=0.1, mode="box"), EditRegion(x=0.5, y=0.1, w=0.2, h=0.1, mode="blur")],
                    cover_texts=[CoverText(text="Nâu ReviewPhim")], cover_corners=CoverCorners(corners=["tl", "br"]))


def _yeu_cau(cfg: AutoEdit) -> EditJob:
    logo = EditLogo(source=EditSource(kind="upload", ref="x"), position=cfg.logo.position, size=cfg.logo.size) if cfg.logo else None
    return EditJob(start=cfg.trim_start, end=None, logo=logo, watermark=cfg.watermark, regions=list(cfg.regions), name="t", format=cfg.format, fit=cfg.fit, crop=cfg.crop)


class ThaoTacChinhSuaTest(unittest.TestCase):
    def test_lists_only_what_is_really_done_in_running_order(self):
        cfg = _cau_hinh()
        ops = long_tieng._thao_tac_chinh_sua(cfg, _yeu_cau(cfg))
        self.assertEqual([o["key"] for o in ops], ["trim", "regions", "texts", "corners", "logo", "watermark"])
        mo_ta = {o["key"]: o["detail"] for o in ops}
        self.assertEqual(mo_ta["trim"], "bỏ 3 giây đầu, bỏ 5 giây cuối")
        self.assertEqual(mo_ta["regions"], "2 vùng: 1 hộp đen, 1 xoá chữ (delogo)")
        self.assertIn("«Nâu ReviewPhim»", mo_ta["texts"])
        self.assertEqual(mo_ta["corners"], "góc trái trên, phải dưới · xoá chữ (delogo)")
        self.assertEqual(mo_ta["logo"], "góc phải dưới, cỡ 20% chiều rộng")
        self.assertEqual(mo_ta["watermark"], "«Thơ Phạm Review»")
        self.assertTrue(all(o["status"] == "pending" for o in ops))

    def test_nothing_configured_lists_nothing(self):
        cfg = AutoEdit()
        self.assertEqual(long_tieng._thao_tac_chinh_sua(cfg, _yeu_cau(cfg)), [])

    def test_crop_and_frame_are_listed_when_set(self):
        from backend.dung_video.models.chinh_sua import EditCrop
        cfg = AutoEdit(format="reels", fit="blur", crop=EditCrop(x=0.1, y=0.0, w=0.8, h=0.6))
        ops = {o["key"]: o["detail"] for o in long_tieng._thao_tac_chinh_sua(cfg, _yeu_cau(cfg))}
        self.assertEqual(ops["crop"], "giữ lại 80% × 60% khung hình")
        self.assertEqual(ops["format"], "dọc 9:16, nền mờ")

    def test_cover_steps_follow_the_scan_result(self):
        cfg = _cau_hinh()
        ops = long_tieng._thao_tac_chinh_sua(cfg, _yeu_cau(cfg))
        long_tieng._doi_chieu_ket_qua_do(ops, {"texts": (None, "Dò chữ bị lỗi, bỏ qua bước che này"), "corners": (3, None)})
        theo = {o["key"]: o for o in ops}
        self.assertEqual((theo["texts"]["status"], theo["texts"]["detail"]), ("skip", "Dò chữ bị lỗi, bỏ qua bước che này"))
        self.assertEqual(theo["corners"]["status"], "pending")
        self.assertTrue(theo["corners"]["detail"].endswith("tìm thấy 3 vùng che"))
        self.assertEqual(theo["logo"]["status"], "pending")           # thao tác không phụ thuộc dò chữ thì giữ nguyên
        long_tieng._doi_chieu_ket_qua_do(ops := long_tieng._thao_tac_chinh_sua(cfg, _yeu_cau(cfg)), {"corners": (0, None)})
        self.assertEqual(next(o for o in ops if o["key"] == "corners")["detail"], "Không thấy chữ nào để che")   # dò xong mà không có chữ: bỏ qua, không che gì

    def test_writes_each_operation_as_a_step_without_time(self):
        cfg = _cau_hinh()
        ops = long_tieng._thao_tac_chinh_sua(cfg, _yeu_cau(cfg))
        long_tieng._doi_chieu_ket_qua_do(ops, {"texts": (None, "Chưa cài OCR"), "corners": (2, None)})
        job: dict = {}
        long_tieng._ghi_thao_tac(job, ops, "cho")
        buoc = {b["key"]: b for b in job["steps"]}
        self.assertEqual(list(buoc), [f"sua-{k}" for k in ("trim", "regions", "texts", "corners", "logo", "watermark")])
        self.assertEqual({k: b["status"] for k, b in buoc.items()},
                         {"sua-trim": "pending", "sua-regions": "pending", "sua-texts": "skip", "sua-corners": "pending", "sua-logo": "pending", "sua-watermark": "pending"})
        long_tieng._ghi_thao_tac(job, ops, "xong")
        buoc = {b["key"]: b for b in job["steps"]}
        self.assertEqual(buoc["sua-logo"]["status"], "done")
        self.assertEqual(buoc["sua-texts"]["status"], "skip")           # bước bỏ qua không bị đổi thành xong
        self.assertEqual(buoc["sua-texts"]["detail"], "Chưa cài OCR")
        for b in buoc.values():
            self.assertIsNone(b["seconds"], "không đo riêng được từng thao tác (cùng một lệnh ffmpeg): đừng ghi '<1s'")
            self.assertIsNone(b["started"])

    def test_error_marks_pending_operations_but_keeps_skipped(self):
        cfg = _cau_hinh()
        ops = long_tieng._thao_tac_chinh_sua(cfg, _yeu_cau(cfg))
        long_tieng._doi_chieu_ket_qua_do(ops, {"texts": (None, "Chưa cài OCR")})
        job: dict = {}
        long_tieng._ghi_thao_tac(job, ops, "cho")
        long_tieng._ghi_thao_tac(job, ops, "loi", "ffmpeg lỗi")
        buoc = {b["key"]: b for b in job["steps"]}
        self.assertEqual((buoc["sua-logo"]["status"], buoc["sua-logo"]["detail"]), ("error", "ffmpeg lỗi"))
        self.assertEqual(buoc["sua-texts"]["status"], "skip")

    def test_operations_belong_to_the_edit_stage_and_are_stored_compactly(self):
        chia = quy_trinh._buoc_theo_cong_doan([{"key": "scan-corners", "name": "Dò"}, {"key": "sua-logo", "name": "Chèn logo"}, {"key": "sua-trim", "name": "Cắt"},
                                               {"key": "edit", "name": "Áp dụng"}, {"key": "render", "name": "Dựng"}])
        self.assertEqual([b["name"] for b in chia["edit"]], ["Dò", "Chèn logo", "Cắt", "Áp dụng"])
        gon = quy_trinh_chuan.gon_buoc([{"name": "Chèn logo", "status": "done", "seconds": None, "detail": "góc phải dưới"}])
        self.assertEqual(gon, [{"name": "Chèn logo", "status": "done", "detail": "góc phải dưới"}])     # không có `seconds` để giao diện không hiện giờ

    def test_operations_do_not_count_as_working_time(self):
        """Chỉ bước dò chữ có giờ thật; các thao tác (không `started`) không làm thời gian làm việc của công đoạn phình ra hay nhiễu bằng 0 giây."""
        lam = quy_trinh._giay_lam_theo_cong_doan({"edit": [{"key": "scan-corners", "started": 1000.0, "seconds": 10.0},
                                                           {"key": "sua-logo", "started": None, "seconds": None}]})
        self.assertEqual(lam, {"edit": (10.0, 0.0)})

    def test_many_steps_fit_in_the_stored_limit(self):
        """Cấu hình đầy đủ nhất (2 bước dò + 8 thao tác + bước áp dụng + che theo vật thể) vẫn nằm trong giới hạn bước con lưu bền."""
        self.assertGreaterEqual(quy_trinh_chuan.BUOC_CON_TOI_DA, 2 + 8 + 1 + 1)


class ThaoTacDungVideoTest(unittest.TestCase):
    """Bước Dựng video liệt kê từng việc của nó (29/11/2026, người dùng: "quy trình tôi tắt cháy phụ đề rồi mà vẫn hiển thị là chưa đúng", "cần liệt kê rõ ra"):
    tên bước trước đây luôn là "Dựng video (lồng tiếng + phụ đề)" kể cả khi quy trình tắt in phụ đề lên hình."""

    VI = ("vi", "vie", "Tiếng Việt", None)

    def _job(self, **kw) -> DubJob:
        return DubJob(langs=["vi"], render=True, **kw)

    def test_burn_off_is_named_and_listed_as_off(self):
        req = self._job(burn_subs=False, keep_original=False)
        self.assertEqual(long_tieng._phan_buoc_dung(req, [self.VI]), "lồng tiếng")
        ops = {o["key"]: o for o in long_tieng._thao_tac_dung(req, [self.VI], "zh")}
        self.assertEqual(ops["phu-de"]["status"], "skip")
        self.assertIn("Đang tắt", ops["phu-de"]["detail"])
        self.assertEqual(ops["tieng"]["detail"], "Tiếng Việt (lồng tiếng)")

    def test_burn_on_names_it_and_lists_style(self):
        req = self._job(burn_subs=True, sub_style=SubStyle(font="Tahoma", size=4, position="top"))
        self.assertEqual(long_tieng._phan_buoc_dung(req, [self.VI]), "lồng tiếng + in phụ đề")
        ops = {o["key"]: o for o in long_tieng._thao_tac_dung(req, [self.VI], "zh")}
        self.assertEqual(ops["phu-de"]["status"], "pending")
        self.assertEqual(ops["phu-de"]["detail"], "phụ đề tiếng Việt, chữ Tahoma cỡ 4%, trên khung hình")

    def test_lists_only_what_is_done_in_running_order(self):
        req = self._job(burn_subs=True, keep_original=True, cut_end=3725.4, cover_subs=CoverSubs(mode="blur", windows=[[0, 5, 0.8, 0.9], [6, 9, 0.7, 0.8]]))
        ops = long_tieng._thao_tac_dung(req, [self.VI], "zh")
        self.assertEqual([o["key"] for o in ops], ["che", "phu-de", "tieng", "cat-ket", "ma-hoa"])
        mo_ta = {o["key"]: o["detail"] for o in ops}
        self.assertEqual(mo_ta["che"], "xoá chữ (delogo), theo vị trí phụ đề đã dò (2 đoạn)")
        self.assertEqual(mo_ta["tieng"], "Tiếng Việt (lồng tiếng) là luồng chính, tiếng gốc là luồng phụ")
        self.assertEqual(mo_ta["cat-ket"], "bỏ thẻ kênh ở cuối video gốc, video dừng ở 1:02:05")
        ops = [o["key"] for o in long_tieng._thao_tac_dung(self._job(keep_original=False), [self.VI], "zh")]
        self.assertEqual(ops, ["phu-de", "tieng", "ma-hoa"])            # không che, không cắt đoạn kết: không liệt kê

    def test_mux_only_does_not_mention_subtitles(self):
        req = DubJob(langs=["vi"], render=False, mux_video=True)
        self.assertNotIn("phu-de", [o["key"] for o in long_tieng._thao_tac_dung(req, [self.VI], "zh")])

    def test_merged_edit_keeps_one_audio_track(self):
        self.assertEqual(long_tieng._mo_ta_luong_tieng(["Tiếng Việt (lồng tiếng)", "Tiếng gốc"], True),
                         "Tiếng Việt (lồng tiếng) (bản chỉnh sửa chỉ giữ một luồng tiếng, bỏ tiếng gốc)")

    def test_written_as_render_substeps_without_time(self):
        ops = long_tieng._thao_tac_dung(self._job(burn_subs=False), [self.VI], "zh")
        job: dict = {}
        long_tieng._ghi_thao_tac(job, ops, "cho", tien_to="dung")
        long_tieng._ghi_thao_tac(job, ops, "xong", tien_to="dung")
        buoc = {b["key"]: b for b in job["steps"]}
        self.assertEqual(buoc["dung-phu-de"]["status"], "skip")
        self.assertEqual(buoc["dung-tieng"]["status"], "done")
        self.assertIsNone(buoc["dung-tieng"]["seconds"])
        chia = quy_trinh._buoc_theo_cong_doan([{"key": "render", "name": "Dựng"}] + job["steps"] + [{"key": "sua-logo", "name": "Logo"}])
        self.assertEqual([b["key"] for b in chia["render"]], ["render", "dung-phu-de", "dung-tieng", "dung-ma-hoa"])
        self.assertEqual([b["key"] for b in chia["edit"]], ["sua-logo"])


if __name__ == "__main__":
    unittest.main()
