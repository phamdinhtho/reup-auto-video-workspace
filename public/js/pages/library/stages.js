// Trang Kho: các bước của quy trình chuẩn của một video (GET /api/library/{id}/stages), hiện trong hộp xem video, kèm
// nút "Chạy lại từ bước này" (POST /api/library/{id}/stages/{key}/rerun). Công đoạn nào cũng do backend định nghĩa
// (services/dung_video/quy_trinh_chuan.py): thêm công đoạn mới ở đó là tự hiện ở đây, không phải sửa file này.
const STAGE_BADGE = {
  done: ["done", "Đã xong"], stale: ["paused", "Cần làm lại"], pending: ["none", "Chưa chạy"],
  running: ["running", "Đang chạy"], failed: ["error", "Lỗi"],
};

async function loadStages(i) {
  const box = $("lp-stages");
  const list = $("lp-stages-list");
  list.textContent = "";
  $("lp-stages-note").textContent = "";
  box.hidden = true;
  if (isProduct(i)) return;
  let d;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/stages`);
    d = await jsonOrEmpty(res);
    if (!res.ok) return;
  } catch {
    return;
  }
  if (!lp.item || lp.item.id !== i.id) return;                      // đã đóng hoặc mở video khác trong lúc chờ
  const rows = (d.stages || []).filter((s) => s.state !== "off");   // chỉ hiện bước áp dụng với cấu hình của quy trình
  const touched = rows.some((s) => s.key !== "download" && s.state !== "pending");
  if (!d.workflow && !touched) return;                              // chưa quy trình nào xử lý video này: không có gì để hiện
  $("lp-stages-note").textContent = d.workflow_name
    ? `Theo quy trình «${d.workflow_name}». Chạy lại từ một bước sẽ xoá kết quả của bước đó và các bước phía sau, rồi quy trình tự xử lý lại ở lần chạy tới.`
    : "";
  const running = !!(i.flow && i.flow.status === "running");
  for (const s of rows) {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.className = "ls-name";
    name.textContent = s.label;
    const [state, text] = STAGE_BADGE[s.state] || STAGE_BADGE.pending;
    li.append(name, stateBadge(state, text));
    if (s.key !== "download" && !s.manual && !running) {            // dấu làm tay (đã gửi Studio) không có gì để "chạy lại"
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn secondary small";
      b.textContent = "Chạy lại từ bước này";
      b.addEventListener("click", () => rerunStage(i, s));
      li.appendChild(b);
    }
    if (s.error) {
      const e = document.createElement("div");
      e.className = "ls-err";
      e.textContent = s.error;
      li.appendChild(e);
    }
    list.appendChild(li);
  }
  box.hidden = !rows.length;
}

async function rerunStage(i, s) {
  if (!(await confirmDialog(`Kết quả đã lưu của bước "${s.label}" và các bước phía sau sẽ bị xoá; video được xử lý lại ở lần chạy tới của quy trình.`, { title: "Chạy lại từ bước này?", ok: "Chạy lại", danger: true }))) return;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/stages/${encodeURIComponent(s.key)}/rerun`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(d.detail || "Không đặt lại được");
    toast("✓ Đã đặt video về trước bước này, chờ quy trình chạy tới");
  } catch (e) {
    toast(e.message || "Không đặt lại được");
  }
  await loadLibrary();                                              // dấu "chưa xử lý" của mục đổi theo
  const fresh = lib.items.find((x) => x.id === i.id);
  if (fresh && lp.item && lp.item.id === i.id) { lp.item = fresh; loadStages(fresh); }
}
