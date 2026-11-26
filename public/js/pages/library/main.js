// Trang Kho: nối bộ lọc và khởi tạo trang. Phải nạp SAU các file khác trong thư mục này.
// Bộ lọc nay do SERVER làm (GET /api/library?tab=...): đổi gì cũng đọc lại từ trang đầu; ô tìm chờ người dùng ngừng gõ 250 ms.
$("lib-status").addEventListener("change", () => { renderStats(); libReload(); });
let libTimTimer = 0;
$("lib-q").addEventListener("input", () => { clearTimeout(libTimTimer); libTimTimer = setTimeout(libReload, 250); });
// Kênh đang chọn giữ nguyên nếu vẫn có trong nền tảng mới; không có thì ô kênh tự về "Tất cả" và loadLibrary đọc lại cho khớp
$("lib-platform").addEventListener("change", libReload);
$("lib-channel").addEventListener("change", libReload);
$("lib-sort").addEventListener("change", () => {
  try { localStorage.setItem("clipnest-lib-sort", $("lib-sort").value); } catch {}
  libReload();
});

// Xem thêm: tải trang kế tiếp; tự bấm khi nút cuộn tới gần màn hình (cuộn liền mạch), không bấm chồng khi đang tải
let libDangThem = false;
async function libXemThem() {
  if (libDangThem || !lib.page || !lib.page.has_more) return;
  libDangThem = true;
  $("lib-load-more").disabled = true;
  try { await loadLibrary({ more: true }); }
  finally { libDangThem = false; $("lib-load-more").disabled = false; }
}
$("lib-load-more").addEventListener("click", libXemThem);
try {
  new IntersectionObserver((ds) => { if (ds.some((d) => d.isIntersecting) && !$("lib-more-wrap").hidden) libXemThem(); }, { rootMargin: "600px 0px" })
    .observe($("lib-more-wrap"));
} catch { /* trình duyệt cũ: vẫn còn nút bấm tay */ }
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
// Mặc định DANH SÁCH (26/11/2026, "design lại kho cho chuyên nghiệp": dạng bảng dễ quản lý hơn lưới ảnh); đã chọn Lưới thì giữ
libView = "list";
try { libView = localStorage.getItem("clipnest-lib-view") === "grid" ? "grid" : "list"; } catch {}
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
if (typeof libLogoCount === "function") libLogoCount();
if (typeof libLinksLoad === "function") libLinksLoad(true);      // chỉ để có số trên tab Link đã lưu
setTab(lib.tab).then(async () => {               // setTab đọc trang đầu của tab
  // ?open=<mã>: mở ngay trình phát (từ nút "Xem trong kho"); video có thể không nằm trong trang đầu nên hỏi theo mã
  const id = new URLSearchParams(location.search).get("open");
  const item = id && await libGetItem(id);
  if (item) openPlayer(item);
});

// Menu "⋯" trên thẻ: bấm ra ngoài hoặc Esc thì đóng
document.addEventListener("click", (e) => {
  for (const m of document.querySelectorAll(".vmenu[open]")) if (!m.contains(e.target)) m.open = false;
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") for (const m of document.querySelectorAll(".vmenu[open]")) m.open = false;
});
