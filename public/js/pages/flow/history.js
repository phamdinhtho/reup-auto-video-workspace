// Tab Quy trình 1: lịch sử tác vụ (nạp, xoá, khôi phục, mở lại, theo dõi) và nút gửi/huỷ của form.
function fmtTime(sec) {
  const d = new Date(sec * 1000);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())} ${p(d.getDate())}/${p(d.getMonth() + 1)}`;
}
async function wfLoadHistory() {
  const box = $("wf-history-list");
  let items = [];
  try {
    const res = await fetch("/api/dub/jobs");
    if (res.ok) items = (await res.json()).items;
  } catch {}
  box.textContent = "";
  $("wf-history").hidden = !items.length;
  const count = {};
  for (const it of items) if (it.url) count[it.url] = (count[it.url] || 0) + 1;
  // Chỉ hiện các lần chạy mới nhất (26/11/2026: danh sách đủ mọi lần chạy làm trang cao 17.500px); "Xem thêm" mở thêm từng nấc, nhớ trong lần mở trang
  const hien = wfLoadHistory.hien || 10;
  for (const it of items.slice(0, hien)) {
    const row = document.createElement("div");
    row.className = "wf-hist-row";
    if (it.url) row.title = it.url;
    const info = document.createElement("div");
    info.className = "wf-hist-info";
    const t = document.createElement("b");
    t.textContent = it.title || it.name || "(không có tên)";
    const sub = document.createElement("small");
    const state = it.status === "done" ? "xong" : it.status === "paused" ? "tạm dừng" : it.status === "error" ? (it.error === "Đã huỷ" ? "đã huỷ" : "lỗi") : "đang chạy";
    const dup = it.url && count[it.url] > 1 ? ` · link này chạy ${count[it.url]} lần` : "";
    sub.textContent = `${it.platform || ""} · ${fmtTime(it.created)} · ${state} · ${it.langs} ngôn ngữ${dup}`;
    info.append(t, sub);
    const open = document.createElement("button");
    open.type = "button";
    open.className = "btn secondary small";
    open.textContent = "Mở";
    open.addEventListener("click", async () => { await wfOpenJob(it.id); $("wf-result").scrollIntoView({ behavior: "smooth", block: "start" }); });
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn secondary small";
    del.textContent = "Xoá";
    del.title = "Xoá quy trình và file của nó";
    del.setAttribute("aria-label", "Xoá quy trình này");
    del.addEventListener("click", () => wfPurge(it.id));
    row.append(info, open, del);
    box.appendChild(row);
  }
  if (items.length > hien) {
    const more = document.createElement("button");
    more.type = "button";
    more.className = "btn secondary small wf-hist-more";
    more.textContent = `Xem thêm (còn ${items.length - hien} lần chạy cũ hơn)`;
    more.addEventListener("click", () => { wfLoadHistory.hien = hien + 20; wfLoadHistory(); });
    box.appendChild(more);
  }
}

async function wfPurge(id) {
  if (!(await confirmDialog("Xoá toàn bộ file đã tạo của quy trình này (mp3, phụ đề, video lồng tiếng)? Không khôi phục được.", { title: "Xoá file của quy trình?", ok: "Xoá file", danger: true }))) return;
  try {
    const res = await fetch(`/api/dub/jobs/${id}`, { method: "DELETE" });
    if (!res.ok && res.status !== 404) throw new Error();
  } catch {
    return toast("Không xoá được, thử lại sau");
  }
  let cur = null;
  try { cur = (JSON.parse(localStorage.getItem(WF_JOB_KEY)) || {}).id; } catch {}
  if (cur === id) {
    try { localStorage.removeItem(WF_JOB_KEY); } catch {}
    if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
    wf.result = wf.edited = wf.sourceId = wf.info = null;
    $("wf-result").textContent = "";
    $("wf-steps").hidden = true;
    setWfError("");
  }
  toast("Đã xoá file của quy trình");
  wfLoadHistory();
}
// Kho mở kết quả một video bằng flow.html?job=<mã tác vụ> (nút "Xem kết quả" ở thẻ video): ưu tiên hơn tác vụ lần trước
function wfJobFromUrl() {
  try {
    const id = (new URLSearchParams(location.search).get("job") || "").trim();
    return /^[A-Za-z0-9_-]{6,64}$/.test(id) ? id : "";
  } catch { return ""; }
}
async function wfRestore() {
  if (wf.busy || wf.restored) return;
  wf.restored = true;
  const asked = wfJobFromUrl();
  // flow.html?lib=<mã mục Kho> (khung "Tác vụ nền"): theo dõi đúng video đó, kể cả lúc nó chưa có tác vụ lồng tiếng
  let lib = "";
  try { lib = (new URLSearchParams(location.search).get("lib") || "").trim(); } catch { /* bỏ qua */ }
  if (lib) {
    wfq.focus = wfq.watch = lib;                          // khung xem trước và dải công đoạn theo video này (xem showPick ở queue-popup.js)
    wfq.watchPick = null;
    wfq.watchOpened = !!asked;                            // đã có `job` trên link thì tác vụ được mở ngay dưới đây
    if (wfq.items.length) wfqRender();                    // Kho đã đọc xong trước trang: dựng lại để áp dụng; chưa thì lần đọc tới sẽ làm
  }
  let id = asked;
  if (!id && !lib) { try { id = (JSON.parse(localStorage.getItem(WF_JOB_KEY)) || {}).id; } catch {} }   // có `lib` thì không mở nhầm kết quả của video lần trước
  if (id) await wfOpenJob(id, { auto: !asked });          // được yêu cầu từ Kho thì mở luôn, kể cả khi đã tick sẵn video trong hàng đợi
  if (asked || lib) {
    try { history.replaceState(null, "", location.pathname); } catch { /* bỏ qua */ }     // tải lại trang thì theo tác vụ lần trước như thường
    const r = $("wf-result");
    if (asked && r && r.firstChild) r.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  wfLoadHistory();
}
// Mở lại một quy trình đã lưu ở server (khi mở trang hoặc chọn trong Lịch sử).
// opts.auto: tự mở lúc vào trang; khi đã có video chọn sẵn từ Kho thì bỏ qua quy trình cũ đã dừng/xong (chỉ nối lại nếu còn chạy)
async function wfOpenJob(id, opts = {}) {
  if (wf.busy) return toast("Đang có quy trình chạy, hãy chờ hoặc huỷ trước");
  let st;
  try {
    const res = await fetch(`/api/edit/jobs/${id}`);
    if (res.status === 404) { try { localStorage.removeItem(WF_JOB_KEY); } catch {} toast("Quy trình này đã bị xoá hoặc hết hạn"); wfLoadHistory(); return; }
    st = await res.json();
  } catch { return; }
  if (opts.auto && wfq.selected.size && st.status !== "running" && st.status !== "queued") return;
  setWfError("");
  $("wf-result").textContent = "";
  wf.result = wf.edited = wf.sourceId = null;
  if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
  try { localStorage.setItem(WF_JOB_KEY, JSON.stringify({ id })); } catch {}
  if (!st.meta) return toast("Quy trình cũ này không có đủ thông tin để mở lại");
  wf.info = st.meta;
  wf.jobId = id;
  if (wf.info.libId) wfq.focus = wf.info.libId;
  wfSyncStepRerun();                                       // icon chạy lại ở Tiến trình theo video vừa mở
  for (let i = 0; i < $("wf-steps").children.length; i++) wfStep(i, "pending", "");   // làm lại từ đầu cho lần xem này
  $("wf-steps").children[WF_STEP.REVIEW].hidden = true;    // mở lại tác vụ cũ: không biết bước duyệt có bật không
  wfPost.edit = false;
  for (const i of [WF_STEP.EDIT, WF_STEP.PUBLISH]) wfStep(i, "pending", "Không có thông tin khi mở lại tác vụ cũ");
  wfPost.seq++;                                            // bỏ theo dõi việc đăng của video khác
  wf.dubStep = WF_STEP.TRANSLATE;
  $("wf-steps").hidden = false;
  const det = wf.info.det;
  wfStep(WF_STEP.SAVE, "done", `${wf.info.platform} · ${wf.info.title || "(không có tiêu đề)"}`);
  wfStep(WF_STEP.TRANSCRIPT, "done", "Đã có lời gốc");
  wfStep(WF_STEP.LANG, "done", det ? `${langLabel(det.lang)} · theo ${det.by}` : "Không xác định được ngôn ngữ");
  wfStep(WF_STEP.META, "done", wf.info.base);
  if (st.status === "done") {
    wfDubDone(st.result ? `${st.result.langs.length} ngôn ngữ, ${st.result.lines} dòng` : "");
    wfStep(WF_STEP.DONE, "done", "Đã lồng tiếng xong, tải về hoặc làm ảnh bìa ở bước kế tiếp");
    wf.result = st;
    wf.jobId = null;
    renderWfResult();
    return;
  }
  if (st.status === "error" || st.status === "paused") {
    wf.jobId = null;
    const js = await wfShowPartial(id);
    wfEndNote(id, st.status === "paused" ? "Đã tạm dừng" : st.error || "Tác vụ lỗi", js || st);
    return;
  }
  await wfFollow(id);          // đang chạy: nối lại theo dõi tiến độ
}
async function wfFollow(id) {
  wf.jobId = id;
  wf.busy = true;
  wf.cancelled = false;
  $("wf-run").disabled = true;
  $("wf-cancel").hidden = false;
  $("wf-pause").hidden = false;
  const prog = wfProgress.start("Đang chạy quy trình...");
  try {
    const done = await pollJob(id, { set: (t, p) => { prog.set(t, p); wfDubProgress(t, p); } }, () => wf.cancelled);
    wfDubDone(`${done.result.langs.length} ngôn ngữ, ${done.result.lines} dòng`);
    wfStep(WF_STEP.DONE, "done", "Đã lồng tiếng xong, tải về hoặc làm ảnh bìa ở bước kế tiếp");
    wf.result = done;
    renderWfResult();
    prog.end("Quy trình hoàn tất");
    if ((done.files || []).some((f) => f.key === "video")) await wfOpenEditor();
  } catch (e) {
    prog.fail();
    wfEndNote(id, e.message, await wfShowPartial(id));
  } finally {
    wf.busy = false;
    wf.jobId = null;
    $("wf-run").disabled = false;
    $("wf-cancel").hidden = true;
    wfPauseReset();
    wfLoadHistory();
    wfSyncStepRerun();
  }
}
$("wf-form").addEventListener("submit", wfRun);
$("wf-cancel").addEventListener("click", () => {
  wf.cancelled = true;
  wfrCancel();
  if (wf.sttJobId) fetch(`/api/edit/jobs/${wf.sttJobId}`, { method: "DELETE" }).catch(() => {});
  if (wf.jobId) fetch(`/api/edit/jobs/${wf.jobId}`, { method: "DELETE" }).catch(() => {});
});

