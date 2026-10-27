// Tab Quy trình: danh sách video trong Kho (#wf-queue) nằm trong popup cho gọn; ngoài trang chỉ còn một nút tóm tắt.
// Chuyển nguyên khối #wf-queue vào <dialog> nên mọi id và listener của queue.js giữ nguyên. Phải nạp SAU queue.js.
(function () {
  const panel = $("wf-queue");
  if (!panel) return;

  const trigger = document.createElement("button");
  trigger.id = "wfq-open";
  trigger.type = "button";
  trigger.className = "btn lg secondary wfq-open";
  trigger.setAttribute("aria-haspopup", "dialog");
  const label = document.createElement("span");
  label.className = "wfq-open-t";
  trigger.append(iconEl("ui-archive"), label);
  // Đặt ngay cạnh nút Chạy trên thanh chạy dính ở đầu trang: chọn video và chạy cùng một chỗ, luôn thấy khi cuộn
  const runBtns = document.querySelector(".wf-runbar-btns");
  if (runBtns) runBtns.prepend(trigger); else panel.before(trigger);

  const dlg = document.createElement("dialog");
  dlg.id = "wfq-dlg";
  dlg.className = "wfq-dlg";
  dlg.setAttribute("aria-labelledby", "wfq-dlg-h");
  const inner = document.createElement("div");
  inner.className = "dlg-inner";
  const close = document.createElement("button");
  close.type = "button";
  close.className = "dlg-close";
  close.setAttribute("aria-label", "Đóng");
  close.textContent = "×";
  const h = document.createElement("h3");
  h.id = "wfq-dlg-h";
  h.textContent = "Chọn video từ Kho";
  const done = document.createElement("button");
  done.type = "button";
  done.className = "btn small wfq-done";
  done.textContent = "Xong";
  inner.append(close, h, panel, done);
  dlg.appendChild(inner);
  document.body.appendChild(dlg);

  function sync() {
    const n = wfq.selected.size;
    label.textContent = n ? `Đã chọn ${n}/${wfq.items.length} video` : `Chọn video từ Kho (${wfq.items.length})`;
    trigger.hidden = !wfq.items.length;
    trigger.classList.toggle("has-pick", n > 0);
    showPick();
  }

  // Video vừa tick (cuối danh sách) hiện ở khung xem trước bên trái kèm thông tin, chưa cần bấm chạy
  let shownId = null;
  function showPick() {
    if (wf.busy) return;
    const ids = [...wfq.selected];
    // Mở từ khung "Tác vụ nền" (flow.html?lib=): theo video đó thay vì video tick cuối (tick từ phiên trước còn nhớ ở sessionStorage),
    // cho tới khi người dùng đổi phần đã tick
    let item = null;
    if (wfq.watch && wfq.items.length) {
      const pick = ids.join(",");
      if (wfq.watchPick === null) wfq.watchPick = pick;
      if (pick === wfq.watchPick) item = wfqById(wfq.watch) || null;
      else wfq.watch = "";
    }
    if (!item) item = ids.length ? wfqById(ids[ids.length - 1]) : null;
    if (item && item.id === wfq.watch && !wfq.watchOpened) {     // video đã có tác vụ lồng tiếng thì mở tiến trình của nó, một lần
      wfq.watchOpened = true;
      const jid = item.flow && item.flow.job_id;
      if (jid && !wf.info) wfOpenJob(jid);
    }
    if (item && item.id !== shownId) {
      shownId = item.id;
      wfShowPreview(wfLibraryAnalysis(item));
      // Tiến trình và kết quả đang hiện là của video khác: bỏ đi, dải công đoạn và icon chạy lại theo video mới chọn
      const viewOf = (wf.info && wf.info.libId) || wfq.focus;
      if (viewOf && viewOf !== item.id) wfResetView();
      wfq.focus = item.id;
      wfPipelineRefresh();
      wfSyncStepRerun();
    }
    else if (!item && shownId) { shownId = null; wfHidePreview(); }
  }

  trigger.addEventListener("click", () => { if (!dlg.open) dlg.showModal(); });
  close.addEventListener("click", () => dlg.close());
  done.addEventListener("click", () => dlg.close());
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });   // bấm ra ngoài khung thì đóng

  // Tóm tắt trên nút theo kịp mọi lần tick/bỏ tick và mỗi lần danh sách được đọc lại
  const render = wfqRender;
  wfqRender = function () { render(); sync(); };            // eslint-disable-line no-global-assign
  const save = wfqSave;
  wfqSave = function () { save(); sync(); };                // eslint-disable-line no-global-assign
  sync();
})();
