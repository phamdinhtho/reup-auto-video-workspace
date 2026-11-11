// Trang Kho: nối bộ lọc và khởi tạo trang. Phải nạp SAU các file khác trong thư mục này.
$("lib-status").addEventListener("change", () => { renderStats(); renderLibrary(); });
$("lib-q").addEventListener("input", renderLibrary);
$("lib-platform").addEventListener("change", () => { renderFilters(); renderLibrary(); });
$("lib-channel").addEventListener("change", renderLibrary);
$("lib-sort").addEventListener("change", () => {
  try { localStorage.setItem("clipnest-lib-sort", $("lib-sort").value); } catch {}
  renderLibrary();
});
for (const id of ["lib-platform", "lib-channel", "lib-sort"]) $(id).addEventListener("change", renderMoreCount);
try { const sv = localStorage.getItem("clipnest-lib-sort"); if (sv && SORTERS[sv]) $("lib-sort").value = sv; } catch {}

// ?q=<từ khoá>: từ ô tìm ở thanh trên của mọi trang
const topQuery = new URLSearchParams(location.search).get("q");
if (topQuery) $("lib-q").value = topQuery;

// Kiểu hiển thị: lưới thẻ hoặc danh sách (nhớ ở localStorage, khoá clipnest-lib-view)
function applyLibView(view) {
  $("lib-grid").classList.toggle("lib-list", view === "list");
  const r = document.querySelector(`input[name="lib-view"][value="${view}"]`);
  if (r) r.checked = true;
}
let libView = "grid";
try { libView = localStorage.getItem("clipnest-lib-view") === "list" ? "list" : "grid"; } catch {}
applyLibView(libView);
$("lib-view").addEventListener("change", (e) => {
  applyLibView(e.target.value);
  try { localStorage.setItem("clipnest-lib-view", e.target.value); } catch {}
});

// Video gốc: chuyển giữa lưới video và danh sách phát theo kênh (nhớ ở localStorage, khoá clipnest-lib-srcview)
$("lib-srcview").addEventListener("change", (e) => {
  lib.srcView = e.target.value === "series" ? "series" : "videos";
  try { localStorage.setItem("clipnest-lib-srcview", lib.srcView); } catch {}
  setTab(lib.tab);
});

renderMoreCount();
setTab(lib.tab);
if (typeof libLogoCount === "function") libLogoCount();
loadLibrary().then(() => {
  // ?open=<mã>: mở ngay trình phát (từ nút "Xem trong kho")
  const id = new URLSearchParams(location.search).get("open");
  const item = id && lib.items.find((i) => i.id === id);
  if (item) openPlayer(item);
});

// Menu "⋯" trên thẻ: bấm ra ngoài hoặc Esc thì đóng
document.addEventListener("click", (e) => {
  for (const m of document.querySelectorAll(".vmenu[open]")) if (!m.contains(e.target)) m.open = false;
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") for (const m of document.querySelectorAll(".vmenu[open]")) m.open = false;
});
