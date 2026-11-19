// Trang Kho, tab "Dọn dẹp và file tạo ra": gợi ý dọn file gốc của video đã xử lý xong và có thành phẩm
// (GET/POST /api/library/cleanup). Dọn = xoá file video/tiếng gốc, giữ hồ sơ để quét kênh sau không tải lại.
const libClean = { items: [], picked: new Set(), unposted: false, busy: false };

async function libCleanLoad() {
  try {
    const res = await fetch(`/api/library/cleanup?unposted=${libClean.unposted ? "true" : "false"}`);
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error();
    libClean.items = d.items || [];
  } catch {
    libClean.items = [];
    $("lib-clean-sum").textContent = "Không đọc được gợi ý dọn dẹp.";
  }
  const ids = new Set(libClean.items.map((c) => c.id));
  for (const id of [...libClean.picked]) if (!ids.has(id)) libClean.picked.delete(id);   // mục đã đổi trạng thái thì bỏ chọn
  libCleanRender();
}

function libCleanRender() {
  const list = $("lib-clean-list");
  list.textContent = "";
  const items = libClean.items;
  const total = items.reduce((n, c) => n + c.size, 0);
  if (!items.length) {
    $("lib-clean-sum").textContent = libClean.unposted
      ? "Chưa có video gốc nào đủ điều kiện dọn."
      : "Chưa có video gốc nào đã đăng xong. Tick ô trên để xem cả video đã có thành phẩm nhưng chưa đăng.";
  } else {
    const picked = items.filter((c) => libClean.picked.has(c.id));
    $("lib-clean-sum").textContent = `${items.length} video gốc có thể dọn, lấy lại tối đa ${fmtBytes(total)}.`
      + (picked.length ? ` Đã chọn ${picked.length}: ${fmtBytes(picked.reduce((n, c) => n + c.size, 0))}.` : "");
  }
  for (const c of items) {
    const row = document.createElement("label");
    row.className = "dd-row lib-clean-row";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = libClean.picked.has(c.id);
    cb.autocomplete = "off";
    cb.setAttribute("aria-label", `Chọn ${c.title || "video"}`);
    cb.addEventListener("change", () => {
      if (cb.checked) libClean.picked.add(c.id); else libClean.picked.delete(c.id);
      libCleanRender();
    });
    const text = document.createElement("span");
    text.className = "dd-text";
    const name = document.createElement("span");
    name.className = "dd-name";
    name.textContent = c.title || "(Không có tiêu đề)";
    const sub = document.createElement("small");
    sub.textContent = `${c.platform}${c.channel ? " · " + c.channel : ""} · ${c.reason}`;
    text.append(name, sub);
    const size = document.createElement("b");
    size.textContent = fmtBytes(c.size);
    row.append(cb, text, size);
    list.appendChild(row);
  }
  $("lib-clean-all").disabled = !items.length || libClean.busy;
  $("lib-clean-all").textContent = items.length && items.every((c) => libClean.picked.has(c.id)) ? "Bỏ chọn tất cả" : "Chọn tất cả";
  $("lib-clean-go").disabled = !libClean.picked.size || libClean.busy;
}

$("lib-clean-unposted").addEventListener("change", () => { libClean.unposted = $("lib-clean-unposted").checked; libCleanLoad(); });

$("lib-clean-all").addEventListener("click", () => {
  const all = libClean.items.every((c) => libClean.picked.has(c.id));
  libClean.picked.clear();
  if (!all) for (const c of libClean.items) libClean.picked.add(c.id);
  libCleanRender();
});

$("lib-clean-go").addEventListener("click", async () => {
  const chosen = libClean.items.filter((c) => libClean.picked.has(c.id));
  if (!chosen.length || libClean.busy) return;
  const bytes = chosen.reduce((n, c) => n + c.size, 0);
  const unposted = chosen.filter((c) => !c.posted).length;
  const ok = await confirmDialog(
    `Dọn file gốc của ${chosen.length} video, lấy lại khoảng ${fmtBytes(bytes)}?\n`
    + (unposted ? `Trong đó ${unposted} video có thành phẩm CHƯA đăng.\n` : "")
    + "Thành phẩm không bị đụng tới. Hồ sơ video vẫn giữ nên quét kênh sau không tải lại; muốn xử lý lại video nào thì phải xoá mục đó rồi lưu lại từ link. Không khôi phục được file gốc.",
    { title: "Dọn file gốc?", ok: "Dọn file gốc", danger: true });
  if (!ok) return;
  libClean.busy = true;
  libCleanRender();
  try {
    const res = await fetch("/api/library/cleanup", { method: "POST", headers: { "Content-Type": "application/json" },
                                                      body: JSON.stringify({ item_ids: chosen.map((c) => c.id), unposted: libClean.unposted }) });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không dọn được");
    toast(`✓ Đã dọn ${d.archived} video, lấy lại ${fmtBytes(d.freed)}${d.skipped.length ? ` (${d.skipped.length} video không còn đủ điều kiện nên giữ nguyên)` : ""}`);
    libClean.picked.clear();
  } catch (e) {
    toast(e.message);
  }
  libClean.busy = false;
  await Promise.all([libCleanLoad(), loadLibrary()]);          // số liệu Kho và thanh dung lượng ở thanh bên đổi theo
});

/* ----- Tab Hoàn thành: dọn dẹp (GET/POST /api/library/cleanup-completed) -----
   Xoá thành phẩm và mọi dữ liệu của video gốc, chỉ giữ hồ sơ link (kèm tên, kênh, ảnh bìa gốc) để quét kênh/lưu link sau không tải lại.
   Chọn video ngay TRÊN DANH SÁCH (11/11/2026, người dùng: "làm ở ngoài cho gọn"): ô tick từng video, ô tick ở tiêu đề mỗi nhóm (kênh, hoặc nhóm "Thành phẩm: <quy trình>"),
   hoặc lọc kênh rồi "Chọn tất cả"; thanh "Đã chọn" có nút "Dọn dẹp N video". Nút "Dọn dẹp Hoàn thành" ở đầu tab dọn TẤT CẢ video đủ điều kiện.
   Server vẫn tự kiểm lại điều kiện từng mã (`kho.completed_unit`), không tin danh sách của trình duyệt. */
const libDone = { count: 0, products: 0, bytes: 0, items: [], busy: false };
const LIB_DONE_LO = 400;          // server nhận tối đa 500 mã mỗi lần

async function libCompletedLoad() {
  try {
    const res = await fetch("/api/library/cleanup-completed");
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error();
    Object.assign(libDone, { count: d.count || 0, products: d.products || 0, bytes: d.bytes || 0, items: d.items || [] });
  } catch {
    Object.assign(libDone, { count: 0, products: 0, bytes: 0, items: [] });
  }
  $("lib-completed-sum").textContent = libDone.count
    ? `${libDone.count} video có thể dọn (${libDone.products} thành phẩm), lấy lại khoảng ${fmtBytes(libDone.bytes)}. Tick video hoặc cả nhóm bên dưới rồi bấm "Dọn dẹp" ở thanh Đã chọn để chỉ dọn một phần.`
    : "Chưa có video nào cần dọn: video đã dọn vẫn giữ link để không bị tải lại (bật \"Hiện video đã dọn dẹp\" để xem).";
  $("lib-completed-clean").disabled = !libDone.count || libDone.busy;
  if (typeof updateSelectBar === "function") updateSelectBar();       // nút dọn ở thanh Đã chọn cần danh sách ứng viên
}

// Các video gốc dọn được ứng với những mục đang chọn (thành phẩm thì tính theo video gốc của nó); chỉ giữ mã mà server liệt kê là dọn được
function libDoneDaChon() {
  const duoc = new Map(libDone.items.map((c) => [c.id, c]));
  const ids = new Set();
  for (const id of lib.selected) {
    const i = libItem(id);
    const goc = i && i.product && i.source_id ? i.source_id : id;
    if (duoc.has(goc)) ids.add(goc);
  }
  return [...ids].map((id) => duoc.get(id));
}

// Xác nhận rồi dọn các video gốc `cho` (phần tử của libDone.items)
async function libDonVideo(cho) {
  if (!cho.length || libDone.busy) return;
  const bytes = cho.reduce((n, c) => n + c.size, 0);
  const sp = cho.reduce((n, c) => n + c.products, 0);
  const ok = await confirmDialog(
    `Dọn dẹp ${cho.length} video đã Hoàn thành, lấy lại khoảng ${fmtBytes(bytes)}?\n`
    + `SẼ XOÁ VĨNH VIỄN: ${sp} thành phẩm (video cuối), file video và tiếng gốc, lời gốc, bản dịch, bản tiếng đã đọc, phụ đề và các bản dựng.\n`
    + "GIỮ LẠI: link video gốc, tên, kênh, ảnh bìa gốc và dấu Hoàn thành. Quét kênh hay lưu link sau này sẽ bỏ qua video, không tải và không xử lý lại.\n"
    + "Không khôi phục được; muốn làm lại video nào thì phải xoá mục đó rồi lưu lại từ link.",
    { title: "Dọn dẹp video Hoàn thành?", ok: "Xoá và giữ link", danger: true });
  if (!ok) return;
  libDone.busy = true;
  $("lib-completed-clean").disabled = true;
  const ids = cho.map((c) => c.id);
  let cleaned = 0, products = 0, freed = 0, skipped = 0;
  try {
    for (let i = 0; i < ids.length; i += LIB_DONE_LO) {
      const res = await fetch("/api/library/cleanup-completed", { method: "POST", headers: { "Content-Type": "application/json" },
                                                                  body: JSON.stringify({ item_ids: ids.slice(i, i + LIB_DONE_LO) }) });
      const d = await jsonOrEmpty(res);
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không dọn được");
      cleaned += d.cleaned; products += d.products; freed += d.freed; skipped += d.skipped.length;
    }
    toast(`✓ Đã dọn ${cleaned} video (xoá ${products} thành phẩm), lấy lại ${fmtBytes(freed)}${skipped ? `; ${skipped} video không còn đủ điều kiện nên giữ nguyên` : ""}`);
  } catch (e) {
    toast(cleaned ? `Đã dọn ${cleaned} video rồi dừng: ${e.message}` : e.message);
  }
  libDone.busy = false;
  lib.selected.clear();                                               // mã đã chọn có thể là thành phẩm vừa bị xoá
  await Promise.all([libCompletedLoad(), loadLibrary()]);
}

$("lib-completed-clean").addEventListener("click", () => libDonVideo(libDone.items));
$("lib-clean-selected").addEventListener("click", () => libDonVideo(libDoneDaChon()));

// Mặc định ẩn video đã dọn (còn hồ sơ link, không còn file) để tab Hoàn thành chỉ liệt kê video còn gì để xem; bật thì hiện lại, nhớ ở localStorage
$("lib-show-cleaned").addEventListener("change", () => {
  lib.showCleaned = $("lib-show-cleaned").checked;
  try { localStorage.setItem("clipnest-lib-show-cleaned", lib.showCleaned ? "1" : "0"); } catch {}
  renderStats();
  libReload();                                         // danh sách và số trên tab Hoàn thành do server lọc
  updateSelectBar();
});
if (lib.tab === "completed") libCompletedLoad();           // mở thẳng vào tab Hoàn thành (setTab chạy trước khi file này nạp xong)
