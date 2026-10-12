// Trang Kho: gửi thành phẩm sang Studio (nhãn trạng thái, nút gửi tay, chọn page, đồng bộ).
// Huy hiệu "đã gửi sang Studio": chờ duyệt (vàng), đăng một phần, đã đăng đủ, lỗi
function studioBadge(i) {
  const p = i.publish;
  if (!p) return null;
  const names = { facebook: "Facebook", youtube: "YouTube" };
  const done = Object.keys(p.dang || {}).map((k) => names[k] || k);
  const [state, text] = {
    sent: ["paused", "Chờ duyệt ở Studio"],
    partial: ["running", `Đã đăng ${done.join(", ")}`],
    published: ["done", `Đã đăng ${done.join(", ")}`],
    error: ["error", "Gửi Studio lỗi"],
  }[p.status] || ["none", "Studio"];
  const b = stateBadge(state, text, "lib-flow");
  b.title = p.error || [p.page && `Page: ${p.page}`, ...Object.entries(p.dang || {}).map(([k, v]) => `${names[k] || k}: ${(v && v.link) || ""}`)].filter(Boolean).join("\n");
  return b;
}

async function sendToStudio(i) {
  try {
    const res = await fetch(`/api/library/${i.id}/studio`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(d.detail || "Không gửi được");
    toast("✓ Đã gửi sang Studio, chờ bạn duyệt ở đó");
  } catch (e) {
    toast(e.message || "Không gửi được sang Studio");
  }
  loadLibrary();
}

// Page mặc định cho nút "Gửi sang Studio" (quy trình đã đặt page riêng thì ưu tiên theo quy trình đó)
async function loadStudioPick() {
  try {
    const res = await fetch("/api/studio");
    const d = await jsonOrEmpty(res);
    if (!res.ok || !d.reachable || !(d.pages || []).length) return;
    const sel = $("lib-studio-page");
    sel.textContent = "";
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "(chưa chọn)";
    sel.appendChild(none);
    for (const p of d.pages) {
      const op = document.createElement("option");
      op.value = p.slug;
      op.textContent = p.name || p.slug;
      sel.appendChild(op);
    }
    sel.value = d.page || "";
    $("lib-studio-pick").hidden = false;
  } catch { /* Studio chưa chạy: không hiện ô chọn */ }
}
$("lib-studio-page").addEventListener("change", async (e) => {
  try {
    const res = await fetch("/api/studio", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ page: e.target.value }) });
    if (!res.ok) throw new Error();
    toast(e.target.value ? "✓ Đã chọn page Studio" : "Đã bỏ chọn page Studio");
  } catch { toast("Không lưu được page Studio"); }
});
loadStudioPick();

$("lib-studio-sync").addEventListener("click", async () => {
  const btn = $("lib-studio-sync");
  btn.disabled = true;
  try {
    const res = await fetch("/api/studio/sync", { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(d.detail || "Không cập nhật được");
    toast(d.errors && d.errors.length ? `Studio: ${d.errors[0]}` : `✓ Đã cập nhật ${d.updated} video${d.retried ? `, gửi lại ${d.retried}` : ""}`);
  } catch (e) {
    toast(e.message || "Không cập nhật được");
  }
  btn.disabled = false;
  loadLibrary();
});

