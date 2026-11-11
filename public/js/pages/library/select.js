// Trang Kho: chọn nhiều video, chia/nối (media tools) và chuyển sang hàng đợi tab Quy trình.
/* ----- Chọn nhiều video rồi xử lý ở tab Quy trình (hàng đợi) ----- */
function updateSelectBar() {
  const n = lib.selected.size;
  $("lib-select-bar").hidden = !n || isPanelView();   // chỉ hiện khi đã chọn video
  $("lib-select-count").textContent = n ? `Đã chọn ${n} video` : "";
  $("lib-select-none").disabled = !n;
  $("lib-studio-sync").hidden = !lib.items.some((i) => i.publish);
  $("lib-process").disabled = !n;
  $("lib-join").disabled = n < 2;
  $("lib-split").disabled = !n;
  $("lib-exclude").disabled = !lib.items.some((i) => lib.selected.has(i.id) && canExclude(i));
  const nTp = lib.items.filter((i) => lib.selected.has(i.id) && isProduct(i)).length;   // xoá hàng loạt chỉ cho thành phẩm
  $("lib-delete").hidden = !nTp;
  $("lib-delete").disabled = !nTp;
  setBtnText($("lib-delete"), nTp > 1 ? `Xoá ${nTp} thành phẩm` : "Xoá thành phẩm");
}

function setLibSelected(on) {
  for (const i of visibleItems()) {
    if (i.missing) continue;
    if (on) lib.selected.add(i.id);
    else lib.selected.delete(i.id);
  }
  for (const c of document.querySelectorAll("#lib-grid .vsel")) c.checked = on;   // chỉ các thẻ đang hiện
  updateSelectBar();
}
// Chia/nối: server ghi kết quả ngược vào Kho (nhóm AutoReup / Đã xử lý); tiến độ nằm ở danh sách tác vụ
async function mediaToolPost(url, body) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không bắt đầu được tác vụ");
  return d;
}
function clearLibSelection() {
  lib.selected.clear();
  for (const c of document.querySelectorAll("#lib-grid .vsel")) c.checked = false;
  updateSelectBar();
}
$("lib-join").addEventListener("click", async () => {
  const ids = [...lib.selected];                         // thứ tự chọn là thứ tự nối
  if (ids.length < 2) return;
  $("lib-join").disabled = true;
  try {
    await mediaToolPost("/api/library/join", { item_ids: ids });
    toast(`Đang nối ${ids.length} video, kết quả sẽ có trong nhóm AutoReup`);
    clearLibSelection();
    loadLibrary();
  } catch (e) {
    toast(e.message);
    updateSelectBar();
  }
});
$("lib-split").addEventListener("click", async () => {
  const ids = [...lib.selected];
  const parts = Math.round(Number($("lib-split-n").value));
  if (!ids.length) return;
  if (!(parts >= 2 && parts <= 20)) return toast("Số phần phải từ 2 đến 20");
  $("lib-split").disabled = true;
  let ok = 0;
  const errors = [];
  for (const id of ids) {
    try { await mediaToolPost("/api/library/split", { item_id: id, parts }); ok++; }
    catch (e) { errors.push(e.message); }
  }
  if (ok) toast(`Đang chia ${ok} video thành ${parts} phần, kết quả sẽ có trong nhóm AutoReup`);
  if (errors.length) toast(errors[0]);
  if (ok) clearLibSelection();
  updateSelectBar();
  loadLibrary();
});

$("lib-select-all").addEventListener("click", () => setLibSelected(true));
$("lib-select-none").addEventListener("click", () => setLibSelected(false));
$("lib-process").addEventListener("click", () => {
  const ids = [...lib.selected].slice(0, PROCESS_MAX);
  if (!ids.length) return;
  if (lib.selected.size > PROCESS_MAX) toast(`Chỉ chuyển ${PROCESS_MAX} video đầu tiên mỗi lần`);
  try { sessionStorage.setItem(FLOW_QUEUE_KEY, JSON.stringify(ids)); } catch {}
  location.href = "flow.html";
});


$("lib-delete").addEventListener("click", () => deleteProducts([...lib.selected]));
