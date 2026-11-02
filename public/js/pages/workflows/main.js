// Quy trình theo lịch: nút "Quy trình mới" và khởi tạo trang. Phải nạp SAU các file khác trong thư mục này.
$("wa-new").addEventListener("click", async () => {
  const pick = await waPickKind();                  // bước 1: chọn loại quy trình, bước 2: đặt tên
  if (!pick) return;
  try {
    const res = await fetch("/api/workflows", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: pick.name, options: waKindOptions(pick.kind), sources: [], limit: 5, schedule: { mode: "daily", at: "08:00", every_hours: 6 } }),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không tạo được quy trình");
    wa.list = d.workflows;
    wa.ready = d.ready;
    const created = d.workflows[d.workflows.length - 1];
    wa.open.add(created.id);
    wa.editing.add(created.id);
    waRender();
  } catch (e) {
    toast(e.message);
  }
});

(async () => {
  await Promise.all([waLoadKho(), waLoadProfiles(), typeof loadDubStatus === "function" ? loadDubStatus() : null, typeof loadGenres === "function" ? loadGenres() : null,
    typeof loadEditStatus === "function" ? loadEditStatus() : null]);
  await waLoad();
  if (typeof wlMoTheoUrl === "function") await wlMoTheoUrl();        // từ hộp xem video ở trang Kho: schedule.html?wf=<tên quy trình>
})();
