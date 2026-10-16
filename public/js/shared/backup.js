/* Sao lưu và khôi phục cấu hình (hộp Cài đặt, có ở mọi trang; shell.js nạp file này). Phần máy chủ (kênh đã lưu, quy trình theo
   lịch, lịch, Studio) lấy qua GET /api/backup và khôi phục qua POST /api/backup/restore; phần của trình duyệt này (cài đặt giọng
   và mẫu cấu hình trong localStorage) đi kèm trong cùng một file ở khoá `browser`. Không có cookie, khoá API hay video. */
(function () {
  const BROWSER_KEYS = { settings: "clipnest-settings", presets: "autoreup-presets" };
  const $$ = (id) => document.getElementById(id);
  const note = (t) => { const n = $$("bk-note"); if (n) n.textContent = t; };

  function readBrowser() {
    const out = {};
    for (const [name, key] of Object.entries(BROWSER_KEYS)) {
      try { const v = JSON.parse(localStorage.getItem(key)); if (v && typeof v === "object") out[name] = v; } catch {}
    }
    return out;
  }

  // Chỉ nhận đúng hai khoá, đúng dạng đối tượng/mảng; cài đặt và mẫu còn được làm sạch lần nữa khi trang nạp chúng
  function writeBrowser(b) {
    let n = 0;
    if (!b || typeof b !== "object") return n;
    try {
      if (b.settings && typeof b.settings === "object" && !Array.isArray(b.settings)) { localStorage.setItem(BROWSER_KEYS.settings, JSON.stringify(b.settings)); n++; }
      if (Array.isArray(b.presets)) { localStorage.setItem(BROWSER_KEYS.presets, JSON.stringify(b.presets.slice(0, 12))); n++; }
    } catch {}
    return n;
  }

  async function exportBackup() {
    const btn = $$("bk-export");
    btn.disabled = true;
    try {
      const res = await fetch("/api/backup");
      const d = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không tạo được bản sao lưu");
      d.browser = readBrowser();
      const blob = new Blob([JSON.stringify(d, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `autoreup-backup-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      note(`Đã tạo bản sao lưu: ${(d.profiles || []).length} kênh, ${(d.workflows || []).length} quy trình.`);
    } catch (e) {
      note(e.message);
    } finally {
      btn.disabled = false;
    }
  }

  async function restoreBackup(file) {
    if (!file) return;
    let bundle;
    try { bundle = JSON.parse(await file.text()); } catch { return note("File không đọc được: không phải JSON."); }
    if (!bundle || bundle.app !== "AutoReup") return note("Đây không phải file sao lưu của AutoReup.");
    const counts = `${(bundle.profiles || []).length} kênh, ${(bundle.workflows || []).length} quy trình`;
    const ok = await confirmDialog(
      `File này có ${counts}${bundle.created ? `, tạo lúc ${bundle.created.replace("T", " ")}` : ""}.\nKhôi phục sẽ THAY kênh đã lưu, quy trình theo lịch, lịch lấy video và cấu hình Studio hiện có (bản cũ được giữ cạnh file với đuôi .bak). Lịch sử chạy, video và cookie không bị đụng tới.`,
      { title: "Khôi phục cấu hình?", ok: "Khôi phục", danger: true });
    if (!ok) return;
    try {
      const res = await fetch("/api/backup/restore", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ bundle }) });
      const d = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không khôi phục được");
      const hadBrowser = writeBrowser(bundle.browser);
      const parts = Object.entries(d.restored).map(([k, v]) => `${{ profiles: "kênh", workflows: "quy trình", schedule: "kênh trong lịch", studio: "Studio" }[k] || k}: ${v}`).join(", ");
      const skipped = Object.values(d.skipped || {}).reduce((a, b) => a + b, 0);
      note(`✓ Đã khôi phục (${parts}${hadBrowser ? ", cài đặt trình duyệt" : ""})${skipped ? `, bỏ qua ${skipped} mục không hợp lệ` : ""}. ${(d.notes || []).join(" ")} Đang tải lại trang...`);
      setTimeout(() => location.reload(), 1800);
    } catch (e) {
      note(e.message);
    }
  }

  const exportBtn = $$("bk-export");
  if (exportBtn) {
    exportBtn.addEventListener("click", exportBackup);
    $$("bk-file").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; restoreBackup(f); });
  }
})();
