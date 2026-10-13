// Trang Kho: nối bộ lọc và khởi tạo trang. Phải nạp SAU các file khác trong thư mục này.
$("lib-status").addEventListener("change", renderLibrary);
$("lib-q").addEventListener("input", renderLibrary);
$("lib-platform").addEventListener("change", () => { renderFilters(); renderLibrary(); });
$("lib-channel").addEventListener("change", renderLibrary);

// ?q=<từ khoá>: từ ô tìm ở thanh trên của mọi trang
const topQuery = new URLSearchParams(location.search).get("q");
if (topQuery) $("lib-q").value = topQuery;

setTab(lib.tab);
loadLibrary().then(() => {
  // ?open=<mã>: mở ngay trình phát (từ nút "Xem trong kho")
  const id = new URLSearchParams(location.search).get("open");
  const item = id && lib.items.find((i) => i.id === id);
  if (item) openPlayer(item);
});
