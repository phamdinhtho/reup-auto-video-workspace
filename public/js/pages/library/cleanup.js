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
