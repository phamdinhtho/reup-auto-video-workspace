// Trang Kho: gửi thành phẩm sang Studio (nhãn trạng thái, nút gửi tay, chọn page, đồng bộ).
// Huy hiệu "đã gửi sang Studio": chờ duyệt (vàng), đăng một phần, đã đăng đủ, lỗi
const STUDIO_AUTO_MAX = 3;   // khớp AUTO_MAX_RETRIES ở backend/services/tu_dong_hoa/gui_studio.py

// Ghi chú về việc tự gửi lại một mục lỗi (backend tự thử lại, tối đa STUDIO_AUTO_MAX lần, giãn dần)
function studioRetryNote(p) {
  if (p.status !== "error") return "";
  const n = p.attempts || 0;
  if (n >= STUDIO_AUTO_MAX) return `Đã tự gửi lại ${n}/${STUDIO_AUTO_MAX} lần và dừng. Bấm "Cập nhật trạng thái Studio" để thử lại.`;
  if (p.retry_at) {
    const at = new Date(p.retry_at * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
    return `Đã tự gửi lại ${n}/${STUDIO_AUTO_MAX} lần, sẽ thử tiếp lúc ${at}.`;
  }
  return "Sẽ tự gửi lại khi Studio chạy.";
}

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
  const info = p.error || [p.page && `Page: ${p.page}`, ...Object.entries(p.dang || {}).map(([k, v]) => `${names[k] || k}: ${(v && v.link) || ""}`)].filter(Boolean).join("\n");
  const note = studioRetryNote(p);
  b.title = note ? `${info}\n${note}` : info;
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

// Chuyển đổi trạng thái Hoàn thành / Thành phẩm cho một thành phẩm (POST /api/library/{id}/complete hoặc /uncomplete)
async function toggleCompleted(i, complete) {
  try {
    const endpoint = complete ? "complete" : "uncomplete";
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/${endpoint}`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(d.detail || (complete ? "Không đánh dấu được hoàn thành" : "Không chuyển lại được thành phẩm"));
    toast(complete ? "✓ Đã chuyển sang Hoàn thành" : "✓ Đã chuyển lại khỏi Hoàn thành");
    // Cập nhật ngay trong bộ nhớ để không cần tải lại toàn bộ
    const item = lib.items.find((x) => x.id === i.id);
    if (item) { item.completed = complete; item.completed_at = complete ? new Date().toISOString().slice(0, 19) : null; }
    completedReset();
    lib.sig = "";  // buộc dựng lại danh sách
    renderFilters();
    renderLibrary();
    renderStats();
    if (typeof libCompletedLoad === "function") libCompletedLoad();
  } catch (e) {
    toast(e.message);
  }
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

