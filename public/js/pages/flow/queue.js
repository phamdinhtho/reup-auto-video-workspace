// Tab Quy trình 1: hàng đợi các mục Kho (wfq*) và chạy lần lượt (wfRunQueue).
/* ----- Video trong Kho: mọi video của Kho kèm dấu quy trình (server ghi vào chỉ mục Kho), tick để chạy lần lượt ----- */
// items: mục từ GET /api/library (có `flow`: null = chưa xử lý, hoặc {status: running|paused|done|error, job_id, error});
// selected: mã mục đã tick, giữ thứ tự tick (cũng là thứ tự chạy); run: mã -> ghi chú tạm trong phiên này (đang chạy / lỗi trước khi tạo tác vụ)
// focus: mã mục vừa chạy hoặc vừa mở lại (dải công đoạn theo dõi nó khi không có video đang chạy hay đã tick)
const wfq = { items: [], selected: new Set(), filter: "all", sig: "", timer: null, run: new Map(), focus: "" };

const WFQ_LABELS = { none: "Chưa xử lý", running: "Đang chạy", paused: "Tạm dừng", done: "Đã xong", error: "Lỗi" };
// Nhóm lọc: "đang trong quy trình" gồm cả video tạm dừng (chạy tiếp được)
const WFQ_FILTERS = [
  ["all", "Tất cả", null],
  ["none", "Chưa xử lý", ["none"]],
  ["active", "Đang xử lý", ["running", "paused"]],
  ["done", "Đã xong", ["done"]],
  ["error", "Lỗi", ["error"]],
];
const wfqState = (i) => (i.flow && i.flow.status) || "none";
const wfqById = (id) => wfq.items.find((i) => i.id === id);
// Video chờ chạy: đã tick, còn file và không đang chạy ở tác vụ khác (theo thứ tự tick)
const wfqPending = () => [...wfq.selected].map(wfqById).filter((i) => i && wfqState(i) !== "running");

function wfqSave() {   // nhớ phần đã tick để tải lại trang không mất (cũng là đường nhận từ tab Kho)
  try {
    if (wfq.selected.size) sessionStorage.setItem(FLOW_QUEUE_KEY, JSON.stringify([...wfq.selected]));
    else sessionStorage.removeItem(FLOW_QUEUE_KEY);
  } catch {}
}

// Link người dùng chủ động nhập/dán; link do mở lại quy trình cũ điền sẵn thì không tính (không được đè hàng đợi)
const wfTypedUrl = () => (wf.urlFromJob ? "" : $("wf-url").value.trim());
// Chọn video trong Kho thì bỏ link cũ điền sẵn để ô link không còn dính video đã chạy trước đó
function wfDropJobUrl() {
  if (!wf.urlFromJob) return;
  wf.urlFromJob = false;
  $("wf-url").value = "";
  wfHidePreview();
}

// Nhãn nút chạy: ô link để trống và có video đã tick thì nút chạy cả hàng đợi, ô link có nội dung thì chạy link
function wfSyncRunLabel() {
  const n = wfqPending().length;
  const hasUrl = !!wfTypedUrl();
  const queueMode = n > 0 && !hasUrl;
  $("wf-url").required = n === 0;
  $("wf-run").querySelector("span").textContent = queueMode ? `Chạy hàng đợi (${n})` : "Chạy quy trình";
  $("wf-bar-note").textContent = queueMode ? `Sẽ chạy ${n} video đã chọn trong Kho, lần lượt từng video với các tuỳ chọn ở bên phải.`
    : hasUrl ? `Sẽ chạy link đã dán${n ? ` (${n} video đã chọn trong Kho không chạy; xoá link để chạy hàng đợi)` : ""}.`
    : "Chọn video trong Kho hoặc dán một link để bắt đầu.";
  wfEstimate(queueMode ? wfqPending().map((i) => i.id) : []);
  wfAccSync();     // tóm tắt các mục tuỳ chọn (mẫu cấu hình đổi form bằng mã nên không có sự kiện change)
}
$("wf-url").addEventListener("input", wfSyncRunLabel);

function wfqVisible() {
  const group = WFQ_FILTERS.find((f) => f[0] === wfq.filter);
  const q = $("wfq-q").value.trim().toLowerCase();
  return wfq.items.filter((i) =>
    (!group[2] || group[2].includes(wfqState(i))) &&
    (!q || `${i.title || ""} ${i.channel || ""} ${i.platform || ""}`.toLowerCase().includes(q)));
}

function wfqRenderFilters() {
  const box = $("wfq-state");
  box.textContent = "";
  for (const [key, label, states] of WFQ_FILTERS) {
    const n = states ? wfq.items.filter((i) => states.includes(wfqState(i))).length : wfq.items.length;
    const lab = document.createElement("label");
    const inp = document.createElement("input");
    inp.type = "radio";
    inp.name = "wfq-state";
    inp.value = key;
    inp.checked = wfq.filter === key;
    inp.addEventListener("change", () => { wfq.filter = key; wfqRender(); });
    const span = document.createElement("span");
    span.textContent = `${label} (${n})`;
    lab.append(inp, span);
    box.appendChild(lab);
  }
}

function wfqRow(i) {
  const st = wfqState(i);
  const local = wfq.run.get(i.id);
  const row = document.createElement("div");
  row.className = "dd-row wfq-row";
  const tick = document.createElement("input");
  tick.type = "checkbox";
  tick.checked = wfq.selected.has(i.id);
  tick.disabled = st === "running" || wf.busy;
  tick.setAttribute("aria-label", "Chọn video này để chạy quy trình");
  tick.addEventListener("change", () => {
    if (tick.checked) { wfq.selected.add(i.id); wfDropJobUrl(); } else wfq.selected.delete(i.id);
    wfqSave();
    wfSyncRunLabel();
  });
  row.appendChild(tick);
  if (i.has_thumb) {
    const img = document.createElement("img");
    img.className = "wfq-thumb";
    img.alt = "";
    img.loading = "lazy";
    img.src = `/api/library/${encodeURIComponent(i.id)}/thumb`;
    row.appendChild(img);
  }
  const text = document.createElement("div");
  text.className = "dd-text";
  const name = document.createElement("span");
  name.className = "dd-name";
  name.textContent = i.title || "(Không có tiêu đề)";
  const meta = document.createElement("small");
  const extra = local ? local.note : st === "error" && i.flow.error ? i.flow.error : "";
  const by = i.flow && i.flow.by ? `Quy trình theo lịch: ${i.flow.by}` : "";
  meta.textContent = [i.platform, i.channel, i.duration ? formatDuration(i.duration) : "", i.split ? "hình + tiếng riêng" : "", srcLangText(i), by, extra].filter(Boolean).join(" · ");
  text.append(name, meta);
  row.appendChild(text);

  const shown = local && local.state === "run" ? "running" : st;
  row.appendChild(stateBadge(shown, WFQ_LABELS[shown]));

  const jobId = i.flow && i.flow.job_id;
  if (jobId && !wf.busy) {
    const open = document.createElement("button");
    open.type = "button";
    open.className = "btn secondary small";
    open.append(iconEl(st === "done" ? "ui-eye" : st === "running" ? "ui-refresh" : "ui-play"), document.createTextNode(st === "done" ? "Xem kết quả" : st === "running" ? "Theo dõi" : "Mở"));
    open.addEventListener("click", async () => { await wfOpenJob(jobId); $("wf-result").scrollIntoView({ behavior: "smooth", block: "start" }); });
    row.appendChild(open);
  }
  if (st !== "none" && st !== "running" && !wf.busy) {
    const reset = document.createElement("button");
    reset.type = "button";
    reset.className = "btn secondary small";
    reset.append(iconEl("ui-refresh"), document.createTextNode("Đặt lại"));
    reset.title = "Làm lại từ đầu: bỏ dấu đã xử lý và xoá lời gốc đã lưu của video này (không xoá kết quả đã tạo). Muốn chạy tiếp thì đừng bấm nút này, chỉ cần chạy lại.";
    reset.addEventListener("click", async () => {
      reset.disabled = true;
      try {
        const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/flow`, { method: "DELETE" });
        if (!res.ok) throw new Error((await jsonOrEmpty(res)).detail || "Không đặt lại được");
        wfq.run.delete(i.id);
        await wfqLoad();
      } catch (e) {
        toast(e.message);
        reset.disabled = false;
      }
    });
    row.appendChild(reset);
  }
  return row;
}

function wfqRender() {
  $("wf-queue").hidden = !wfq.items.length;
  $("wfq-count").textContent = String(wfq.items.length);
  wfqRenderFilters();
  const list = $("wfq-list");
  list.textContent = "";
  const items = wfqVisible();
  for (const i of items) list.appendChild(wfqRow(i));
  if (!items.length && wfq.items.length) {
    const none = document.createElement("div");
    none.className = "hint";
    none.textContent = "Không có video nào khớp bộ lọc.";
    list.appendChild(none);
  }
  $("wfq-pick").disabled = $("wfq-clear").disabled = wf.busy;
  wfSyncRunLabel();
  wfPipelineRefresh();
}

// Dải công đoạn trên đầu trang: theo dõi video đang chạy, không có thì video đã tick đầu tiên, rồi video mới nhất của Kho.
// Công đoạn lấy từ server (quy trình chuẩn); chỉ hỏi lại khi đổi video/dấu quy trình, hoặc mỗi lần đọc Kho khi đang chạy.
const wfPipe = { sig: "", seq: 0 };
async function wfPipelineRefresh() {
  const box = $("wf-pipeline");
  const note = $("wf-pipe-focus");
  // Đang chạy ở tab này thì theo dõi đúng video đó ngay từ lúc lưu/nhận dạng (server chưa kịp đánh dấu "đang chạy")
  const running = (wf.busy && wfqById(wfq.focus)) || wfq.items.find((i) => wfqState(i) === "running");
  const picked = running ? null : wfqPending()[0];
  const last = running || picked ? null : wfqById(wfq.focus);
  const item = running || picked || last || wfq.items[0];
  if (!item) {
    wfPipe.sig = "";
    renderPipelineStrip(box, null);
    note.textContent = "Chọn một video trong Kho để xem các công đoạn của nó.";
    return;
  }
  const sig = `${item.id}|${wfqState(item)}|${(item.flow && item.flow.job_id) || ""}`;
  if (sig === wfPipe.sig && !running) return;
  wfPipe.sig = sig;
  const seq = ++wfPipe.seq;
  note.textContent = `${running ? "Đang chạy" : picked ? "Video đã chọn" : last ? "Video vừa xử lý" : "Video mới nhất trong Kho"}: ${item.title || "(Không có tiêu đề)"}`;
  let stages = null;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(item.id)}/stages`);
    const d = await jsonOrEmpty(res);
    if (res.ok) stages = d.stages;
  } catch {}
  if (seq === wfPipe.seq) renderPipelineStrip(box, stages);
}

// Đọc lại Kho (dấu quy trình do server giữ). Còn video đang chạy thì tự đọc lại sau vài giây để dấu luôn mới.
async function wfqLoad() {
  clearTimeout(wfq.timer);
  let d;
  try {
    const res = await fetch("/api/library");
    d = await jsonOrEmpty(res);
    if (!res.ok) return;
  } catch { return; }
  wfq.items = (d.items || []).filter((i) => !i.missing && !i.product);   // thành phẩm của quy trình không phải nguồn
  const lost = [...wfq.selected].filter((id) => !wfqById(id));
  for (const id of lost) wfq.selected.delete(id);
  wfqSave();
  wfqRender();
  if (lost.length) $("wfq-note").textContent = `${lost.length} video không còn trong Kho nên đã bỏ khỏi hàng đợi.`;
  if (wf.busy || wfq.items.some((i) => wfqState(i) === "running")) wfq.timer = setTimeout(wfqLoad, 4000);
}

// Chạy lần lượt từng video đã tick với cùng một bộ tuỳ chọn đang chọn ở form (ngôn ngữ, giọng, xuất video...).
// Huỷ hoặc tạm dừng thì dừng cả hàng đợi, các video còn lại vẫn được tick để chạy tiếp sau.
async function wfRunQueue() {
  if (wf.busy) return;
  if (![...$("wf-langs").querySelectorAll("input:checked")].length) return setWfError("Hãy chọn ít nhất một ngôn ngữ.");
  const todo = wfqPending();
  if (!todo.length) return;
  let ok = 0, n = 0, stopped = false;
  for (const q of todo) {
    n++;
    wfq.run.set(q.id, { state: "run", note: `Đang chạy (${n}/${todo.length})` });
    wfqRender();
    $("wfq-note").textContent = `Hàng đợi: đang xử lý video ${n}/${todo.length}...`;
    const detail = await libraryDetail(q.id);        // chi tiết (có mô tả, danh sách Kho không gửi); null nếu mục đã mất
    const r = detail ? await wfRunOne({ lib: detail, quiet: true }) : { ok: false, error: "Video không còn trong Kho" };
    const paused = !!r && r.error === "Đã tạm dừng";
    wfq.run.delete(q.id);
    if (r && r.ok) {
      wfq.selected.delete(q.id);
      ok++;
    } else if (!(r && r.error === "Đã huỷ")) {   // huỷ thì không ghi lỗi, video vẫn được tick
      wfq.run.set(q.id, { state: "error", note: (r && r.error) || "Không chạy được" });
    }
    wfqSave();
    await wfqLoad();                              // dấu quy trình mới nhất từ server
    if (wf.cancelled || paused) { stopped = true; break; }   // huỷ/tạm dừng: dừng cả hàng đợi
  }
  if (window.autoreupNotify && !stopped) autoreupNotify(`${ok < todo.length ? "❌" : "✅"} Hàng đợi xong`, `${ok}/${todo.length} video`, ok < todo.length);
  $("wfq-note").textContent = stopped
    ? `Đã dừng hàng đợi: xong ${ok}/${todo.length} video, các video còn lại giữ nguyên để chạy tiếp.`
    : `Hàng đợi xong: ${ok}/${todo.length} video${ok < todo.length ? ", còn lỗi ở các video có ghi chú, bấm chạy lại để thử lại" : ""}. Xem kết quả từng video ở nút bên cạnh hoặc trong Lịch sử quy trình.`;
}

$("wfq-pick").addEventListener("click", () => {
  if (wf.busy) return;
  for (const i of wfqVisible()) if (wfqState(i) !== "running") wfq.selected.add(i.id);
  wfDropJobUrl();
  wfqSave();
  wfqRender();
});
$("wfq-clear").addEventListener("click", () => {
  if (wf.busy) return;
  wfq.selected.clear();
  wfqSave();
  wfqRender();
  $("wfq-note").textContent = "";
});
$("wfq-q").addEventListener("input", wfqRender);

