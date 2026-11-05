/* Khởi động trang Nội dung và làm mới định kỳ: nhanh (3 giây) khi còn việc đang chạy, chậm (20 giây) khi rảnh. */

let ndPollTimer = null;
let ndPolling = false;

async function ndTick() {
  if (ndPolling || document.hidden) return schedulePoll();
  ndPolling = true;
  try {
    await ndLoadOverview();
    if (ND.tab === "bai") {
      if (ND.plans.some((k) => k.trang_thai === "dang_lap") || ND.posts.some((b) => b.trang_thai === "dang_viet" || b.anh_trang_thai === "dang_tao") || (ND.overview && ND.overview.viec_dang_mo)) {
        await ndLoadPlans();
        await ndLoadPosts();
      }
    }
    if (ND.tab === "trang" && ((ND.overview && ND.overview.viec_dang_mo) || ND.pages.some((p) => ["cho", "dang"].includes(p.de_xuat_trang_thai)))) await ndLoadPages();
    if (ND.openId) await ndRefreshOpen();
  } catch { /* mất kết nối tạm thời: lần sau thử lại */ } finally {
    ndPolling = false;
    schedulePoll();
  }
}

function schedulePoll() {
  clearTimeout(ndPollTimer);
  const busy = ND.overview && ND.overview.viec_dang_mo > 0;
  ndPollTimer = setTimeout(ndTick, busy ? 3000 : 20000);
}

document.addEventListener("visibilitychange", () => { if (!document.hidden) ndTick(); });

for (const b of document.querySelectorAll(".lib-tabs .lib-tab")) {
  b.addEventListener("click", () => ndSwitchTab(b.dataset.tab));
  b.addEventListener("keydown", (e) => {
    const tabs = [...document.querySelectorAll(".lib-tabs .lib-tab")];
    const i = tabs.indexOf(b);
    const next = e.key === "ArrowRight" ? tabs[(i + 1) % tabs.length] : e.key === "ArrowLeft" ? tabs[(i + tabs.length - 1) % tabs.length] : null;
    if (next) { e.preventDefault(); next.focus(); ndSwitchTab(next.dataset.tab); }
  });
}

(async function ndInit() {
  try {
    await ndLoadOverview();
    await ndReloadAll();
  } catch (e) {
    const w = $("nd-warn");
    w.textContent = "Không đọc được dữ liệu Nội dung: " + e.message;
  }
  let tab = "bai";
  try { tab = sessionStorage.getItem("nd-tab") || "bai"; } catch { /* bỏ qua */ }
  ndSwitchTab(["bai", "trang", "prompt", "ketnoi", "nhatky"].includes(tab) ? tab : "bai");
  schedulePoll();
})();
