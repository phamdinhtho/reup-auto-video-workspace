// Loại bỏ video khỏi Kho: không xử lý, lịch / quét kênh không lưu lại (POST /api/library/exclude, /restore-excluded). Máy chủ tự kiểm lại điều kiện.

// Video gốc có thể loại bỏ: không phải thành phẩm, chưa loại bỏ, không đang xử lý, chưa có thành phẩm (đã có thì dùng Hoàn thành rồi dọn dẹp).
function canExclude(i) {
  if (isProduct(i) || i.excluded || flowState(i) === "running") return false;
  if (typeof i.has_product === "boolean") return !i.has_product;   // server tính trên cả Kho (thành phẩm có thể ở tab khác)
  return !lib.items.some((p) => p.source_id === i.id);
}

async function excludeItems(ids) {
  const chon = ids.map(libItem).filter((i) => i && canExclude(i));
  if (!chon.length) {
    toast("Không có video nào loại bỏ được (thành phẩm, video đang xử lý hoặc đã có thành phẩm thì không loại bỏ).");
    return;
  }
  const dung = chon.reduce((s, i) => s + (i.size || 0), 0);
  const ten = chon.length === 1 ? `"${chon[0].title || "video"}"` : `${chon.length} video`;
  const ok = await confirmDialog(
    `Loại bỏ ${ten}${dung ? `, lấy lại khoảng ${fmtBytes(dung)}` : ""}?\n`
    + "SẼ KHÔNG XỬ LÝ: quy trình theo lịch không lấy video này ra dịch hay lồng tiếng.\n"
    + "SẼ XOÁ: file video và tiếng, lời gốc, bản dịch, phụ đề và các bản dựng của video.\n"
    + "GIỮ LẠI: link, tên, kênh, ảnh bìa gốc. Lịch, quét kênh và lưu link sau này sẽ bỏ qua video, không lưu lại.\n"
    + "Muốn lưu lại sau này: tab Loại bỏ, bấm Khôi phục (file đã xoá nên video sẽ được tải lại ở lần quét kế tiếp).",
    { title: "Loại bỏ video?", ok: "Loại bỏ", danger: true });
  if (!ok) return;
  try {
    const res = await fetch("/api/library/exclude", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ item_ids: chon.map((i) => i.id) }) });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không loại bỏ được");
    const bo = (d.skipped || []).length;
    toast(`✓ Đã loại bỏ ${d.excluded} video, lấy lại ${fmtBytes(d.freed || 0)}${bo ? `; ${bo} video giữ nguyên (${d.skipped[0].reason})` : ""}`);
    for (const id of chon.map((i) => i.id)) lib.selected.delete(id);
  } catch (e) {
    toast(e.message);
  }
  await loadLibrary();
}

async function restoreExcluded(ids) {
  const ten = ids.length === 1 ? "video này" : `${ids.length} video`;
  const ok = await confirmDialog(
    `Khôi phục ${ten}?\nVideo ra khỏi mục Loại bỏ. Lịch, quét kênh hoặc lưu link có thể lưu lại video ở lần kế tiếp (file đã bị xoá khi loại bỏ nên sẽ tải lại từ link).`,
    { title: "Khôi phục video?", ok: "Khôi phục" });
  if (!ok) return;
  try {
    const res = await fetch("/api/library/restore-excluded", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ item_ids: ids }) });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không khôi phục được");
    toast(`✓ Đã khôi phục ${d.restored} video: sẽ được lưu lại ở lần quét hoặc lần lưu link kế tiếp`);
  } catch (e) {
    toast(e.message);
  }
  await loadLibrary();
}

$("lib-exclude").addEventListener("click", () => excludeItems([...lib.selected]));
