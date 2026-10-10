/* Trang Kho: file ClipNest tự tạo trên máy (tác vụ lồng tiếng/chỉnh sửa, file tải lên, mô hình giọng nói, logo): dung lượng, xoá từng mục hoặc hàng loạt. Không đụng tới kho video. */

let dataUsage = null;
async function loadDataUsage() {
  const info = $("lib-data-info");
  try {
    const res = await fetch("/api/data/usage");
    if (!res.ok) throw new Error();
    const u = dataUsage = await res.json();
    const gen = u.jobs + u.uploads + u.tmp;
    info.textContent = `File đã tạo: ${fmtBytes(gen)} (${u.job_count} tác vụ). Mô hình nhận dạng giọng nói: ${fmtBytes(u.models)}.`;
    $("lib-clear").disabled = false;
    renderDataEntries();
  } catch {
    dataUsage = null;
    info.textContent = "Cần cài ffmpeg để dùng (hoặc đang đặt EDITOR=0).";
    $("lib-clear").disabled = $("lib-clear-all").disabled = true;
    $("lib-data-list").textContent = "";
    $("lib-data-summary").textContent = "";
  }
}
// Liệt kê từng mục (tác vụ, file tải lên, file tạm, mô hình, logo) kèm nút xoá riêng
const DATA_GROUPS = [
  ["job", "Tác vụ (mp3, phụ đề, video lồng tiếng)"],
  ["upload", "File tải lên"],
  ["tmp", "File tạm"],
  ["model", "Mô hình nhận dạng giọng nói"],
  ["logo", "Logo"],
];
const JOB_STATUS = { queued: "đang chờ", running: "đang chạy", done: "xong", error: "lỗi", paused: "tạm dừng" };
function renderDataEntries() {
  const u = dataUsage;
  const list = $("lib-data-list");
  list.textContent = "";
  if (!u) return;
  $("lib-data-summary").textContent = `Tổng ${fmtBytes(u.jobs + u.uploads + u.tmp + u.models + u.logo)}: file đã tạo ${fmtBytes(u.jobs + u.uploads + u.tmp)}, mô hình ${fmtBytes(u.models)}, logo ${fmtBytes(u.logo)}.`;
  let any = false;
  for (const [group, title] of DATA_GROUPS) {
    const items = u.entries.filter((e) => e.group === group);
    if (!items.length) continue;
    any = true;
    const h = document.createElement("div");
    h.className = "dd-title";
    h.textContent = title;
    list.appendChild(h);
    for (const e of items) {
      const row = document.createElement("div");
      row.className = "dd-row";
      const text = document.createElement("div");
      text.className = "dd-text";
      const name = document.createElement("span");
      name.className = "dd-name";
      name.textContent = e.label || "(không tên)";
      const meta = document.createElement("small");
      const when = e.created ? new Date(e.created * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "";
      meta.textContent = [e.kind, e.status && (JOB_STATUS[e.status] || e.status), when].filter(Boolean).join(" · ");
      text.append(name, meta);
      const size = document.createElement("b");
      size.textContent = fmtBytes(e.size);
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn secondary small";
      del.textContent = e.status === "queued" || e.status === "running" ? "Dừng & xoá" : "Xoá";
      del.addEventListener("click", () => deleteDataEntry(e, del));
      row.append(text, size, del);
      list.appendChild(row);
    }
  }
  if (!any) {
    const empty = document.createElement("div");
    empty.className = "hint";
    empty.textContent = "Chưa có dữ liệu nào.";
    list.appendChild(empty);
  }
  $("lib-clear").disabled = !u.entries.some((e) => ["job", "upload", "tmp"].includes(e.group));
  $("lib-clear-all").disabled = !u.entries.length;
}
// Xoá khoá tác vụ quy trình; trang Quy trình (flow.js) còn dọn luôn khung kết quả đang hiển thị
function clearWorkflowJob() {
  try { localStorage.removeItem(WF_JOB_KEY); } catch {}
  if (typeof resetWorkflowView === "function") resetWorkflowView();
}
async function deleteDataEntry(e, btn) {
  const warn = e.group === "model" ? ` Muốn dùng lại phải tải về (${fmtBytes(e.size)}).` : "";
  if (!confirm(`Xoá "${e.label || e.id}"?${warn} Không khôi phục được.`)) return;
  btn.disabled = true;
  try {
    const res = await fetch(`/api/data/items/${e.group}/${encodeURIComponent(e.id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error();
    if (e.group === "job") {
      let cur; try { cur = (JSON.parse(localStorage.getItem(WF_JOB_KEY)) || {}).id; } catch {}
      if (cur === e.id) clearWorkflowJob();
    }
    toast("✓ Đã xoá");
  } catch {
    toast("Không xoá được, thử lại sau");
  }
  loadDataUsage();
}
async function clearData(everything) {
  const what = everything ? "TOÀN BỘ dữ liệu (file đã tạo, mô hình nhận dạng giọng nói, logo)" : "toàn bộ file đã tạo (mp3, phụ đề, video lồng tiếng, file tải lên)";
  if (!confirm(`Xoá ${what}? Không khôi phục được.`)) return;
  try {
    const res = await fetch("/api/data/generated" + (everything ? "?everything=true" : ""), { method: "DELETE" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error();
    clearWorkflowJob();
    toast(d.skipped ? `✓ Đã xoá. Bỏ qua ${d.skipped} tác vụ đang chạy (hãy huỷ rồi xoá lại)` : "✓ Đã xoá");
  } catch {
    toast("Không xoá được, thử lại sau");
  }
  loadDataUsage();
}

$("lib-clear").addEventListener("click", () => clearData(false));
$("lib-clear-all").addEventListener("click", () => clearData(true));
loadDataUsage();
