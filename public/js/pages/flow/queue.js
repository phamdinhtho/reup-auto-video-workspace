// Tab Quy trình 1: hàng đợi các mục Kho (wfq*) và chạy lần lượt (wfRunQueue).
/* ----- Video trong Kho: mọi video của Kho kèm dấu quy trình (server ghi vào chỉ mục Kho), tick để chạy lần lượt ----- */
// items: mục từ GET /api/library (có `flow`: null = chưa xử lý, hoặc {status: running|paused|done|error, job_id, error});
// selected: mã mục đã tick, giữ thứ tự tick (cũng là thứ tự chạy); run: mã -> ghi chú tạm trong phiên này (đang chạy / lỗi trước khi tạo tác vụ)
// focus: mã mục vừa chạy hoặc vừa mở lại (dải công đoạn theo dõi nó khi không có video đang chạy hay đã tick)
// completed: mã video gốc đã chuyển sang Hoàn thành: chính video gốc có dấu, hoặc MỌI thành phẩm của nó đã được "Đánh dấu hoàn thành" ở
// Kho (dấu đó nằm trên thành phẩm nên phải nối ngược về video gốc qua `source_id`). products: mã video gốc -> các thành phẩm của nó.
// watch: mã mục được mở từ khung "Tác vụ nền" (flow.html?lib=): khung xem trước và dải công đoạn theo nó thay vì video tick cuối,
// cho tới khi người dùng đổi phần đã tick (watchPick = chữ ký phần đã tick lúc mở, null = chưa đọc Kho); watchOpened: đã thử mở tác vụ của nó
const wfq = { items: [], selected: new Set(), filter: "all", sig: "", timer: null, run: new Map(), focus: "", completed: new Set(), products: new Map(), channel: "", watch: "", watchPick: null, watchOpened: true };

const WFQ_LABELS = { none: "Chưa xử lý", running: "Đang chạy", paused: "Tạm dừng", done: "Đã xong", completed: "Hoàn thành", error: "Lỗi" };
// Nhóm lọc: "đang trong quy trình" gồm cả video tạm dừng (chạy tiếp được)
const WFQ_FILTERS = [
  ["all", "Tất cả", null],
  ["none", "Chưa xử lý", ["none"]],
  ["active", "Đang xử lý", ["running", "paused"]],
  ["done", "Đã xong", ["done"]],
  ["completed", "Hoàn thành", ["completed"]],
  ["error", "Lỗi", ["error"]],
];
// "completed" = đã xong và thành phẩm đã được chuyển sang Hoàn thành ở Kho (tách khỏi "Đã xong" để hai nhóm không trùng số)
const wfqState = (i) => {
  const s = (i.flow && i.flow.status) || "none";
  return s === "done" && wfq.completed.has(i.id) ? "completed" : s;
};
// Phân loại theo kênh: khoá = nền tảng + tên kênh (hai nền tảng có thể trùng tên kênh)
const wfqChannelOf = (i) => i.channel || "(Không rõ kênh)";
const wfqChannelKey = (i) => `${i.platform || ""}|${wfqChannelOf(i)}`;
const wfqInChannel = (i) => !wfq.channel || wfqChannelKey(i) === wfq.channel;
const wfqById = (id) => wfq.items.find((i) => i.id === id);
// Video chờ chạy: đã tick, còn file và không đang chạy ở tác vụ khác (theo thứ tự tick)
const wfqPending = () => [...wfq.selected].map(wfqById).filter((i) => i && wfqState(i) !== "running");

/* ----- Param riêng của từng video: giọng đọc, thể loại dịch, phụ đề in trên hình ----- */
// Lưu ở mục Kho (PUT /api/library/{id}/params) và server gộp vào tuỳ chọn của form khi chạy (quy_trinh.effective_options), nên
// mỗi video giữ đúng param của nó dù form đang chọn gì; "Theo form" = không đặt, dùng tuỳ chọn ở form bên phải.
const WFQ_GENDERS = [["", "Theo form"], ["auto", "Tự nhận dạng nam/nữ"], ["Female", "Nữ"], ["Male", "Nam"]];
const wfqHasParams = (i) => !!(i.gender || i.genre || i.hard_subs || i.track_regions);
const wfqGenreLabel = (code) => ((genreList || []).find((g) => g.code === code) || {}).label || code;

// Dòng tóm tắt param đã đặt cho video (hiện cả khi chưa tick, để biết video nào chạy khác form)
function wfqParamText(i) {
  const g = WFQ_GENDERS.find((x) => x[0] === i.gender && x[0]);
  return [g ? `giọng: ${g[1]}` : "", i.genre ? `thể loại: ${wfqGenreLabel(i.genre)}` : "", i.track_regions ? `che ${i.track_regions} vùng theo vật thể` : ""].filter(Boolean).join(", ");
}

async function wfqSetParam(i, patch, controls) {
  for (const c of controls) c.disabled = true;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/params`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được param");
    Object.assign(i, d);                                   // giữ bản trong bộ nhớ khớp với server
  } catch (e) {
    toast(e.message);
  }
  wfqRender();
  wfPipelineRefresh();                                     // chữ ký công đoạn đổi theo param
}

// Thanh chọn param của một dòng đã tick
function wfqParamsBar(i) {
  const bar = document.createElement("div");
  bar.className = "wfq-params";
  const mk = (text, ctl) => { const l = document.createElement("label"); l.append(document.createTextNode(text), ctl); return l; };

  const gender = document.createElement("select");
  gender.setAttribute("aria-label", "Giọng đọc của video này");
  for (const [v, t] of WFQ_GENDERS) gender.appendChild(new Option(t, v));
  gender.value = i.gender || "";

  const genre = document.createElement("select");
  genre.setAttribute("aria-label", "Thể loại dịch của video này");
  genre.appendChild(new Option("Theo form", ""));
  for (const g of genreList || []) genre.appendChild(new Option(g.label, g.code));
  genre.value = i.genre || "";
  if (!genreList) loadGenres().then((l) => { if (l.length && bar.isConnected) wfqRender(); });

  const hard = document.createElement("input");
  hard.type = "checkbox";
  hard.checked = !!i.hard_subs;
  hard.setAttribute("aria-label", "Video này có phụ đề in trên hình");

  const all = [gender, genre, hard];
  gender.addEventListener("change", () => wfqSetParam(i, { gender: gender.value || null }, all));
  genre.addEventListener("change", () => wfqSetParam(i, { genre: genre.value || null }, all));
  hard.addEventListener("change", () => wfqSetParam(i, { hard_subs: hard.checked }, all));

  const lead = document.createElement("span");
  lead.className = "wfq-params-t";
  lead.textContent = "Param riêng";
  lead.title = "Đè lên tuỳ chọn ở form, chỉ cho video này. Để \"Theo form\" thì video dùng đúng tuỳ chọn ở form bên phải.";
  const hardLabel = document.createElement("label");
  hardLabel.append(hard, document.createTextNode("Có phụ đề in trên hình"));
  bar.append(lead, mk("Giọng đọc", gender), mk("Thể loại dịch", genre), hardLabel);
  return bar;
}

function wfqSave() {   // nhớ phần đã tick để tải lại trang không mất (cũng là đường nhận từ tab Kho)
  try {
    if (wfq.selected.size) sessionStorage.setItem(FLOW_QUEUE_KEY, JSON.stringify([...wfq.selected]));
    else sessionStorage.removeItem(FLOW_QUEUE_KEY);
  } catch {}
}

// Nhãn nút chạy: có video đã tick thì nút chạy cả hàng đợi (nguồn duy nhất là video trong Kho; muốn thêm video thì thêm vào Kho)
function wfSyncRunLabel() {
  const n = wfqPending().length;
  $("wf-run").querySelector("span").textContent = n > 0 ? `Chạy hàng đợi (${n})` : "Chạy quy trình";
  const own = n > 0 ? wfqPending().filter(wfqHasParams).length : 0;
  $("wf-bar-note").textContent = n > 0 ? `Sẽ chạy ${n} video đã chọn trong Kho, lần lượt từng video với các tuỳ chọn ở bên dưới${own ? `; ${own} video có param riêng nên dùng param của nó thay cho form` : ""}.`
    : "Chọn video trong Kho để bắt đầu. Muốn thêm video mới thì thêm vào Kho (tab Kho).";
  wfEstimate(n > 0 ? wfqPending().map((i) => i.id) : []);
  wfAccSync();     // tóm tắt các mục tuỳ chọn (mẫu cấu hình đổi form bằng mã nên không có sự kiện change)
}

function wfqVisible() {
  const group = WFQ_FILTERS.find((f) => f[0] === wfq.filter);
  const q = $("wfq-q").value.trim().toLowerCase();
  return wfq.items.filter((i) =>
    (!group[2] || group[2].includes(wfqState(i))) && wfqInChannel(i) &&
    (!q || `${i.title || ""} ${(i.flow && i.flow.title_vi) || ""} ${i.channel || ""} ${i.platform || ""}`.toLowerCase().includes(q)));
}

// Ô chọn kênh: mỗi kênh kèm số video theo nhóm trạng thái đang chọn; kênh đang chọn luôn còn trong danh sách dù hết video
function wfqRenderChannels() {
  const sel = $("wfq-channel");
  const group = WFQ_FILTERS.find((f) => f[0] === wfq.filter);
  const rows = new Map();                                   // khoá kênh -> { nhãn, số video }
  for (const i of wfq.items) {
    const k = wfqChannelKey(i);
    const r = rows.get(k) || { label: wfqChannelOf(i) + (i.platform ? ` · ${i.platform}` : ""), n: 0 };
    if (!group[2] || group[2].includes(wfqState(i))) r.n++;
    rows.set(k, r);
  }
  const opts = [...rows].filter(([k, r]) => r.n || k === wfq.channel).sort((a, b) => b[1].n - a[1].n || a[1].label.localeCompare(b[1].label));
  const sig = JSON.stringify(opts.map(([k, r]) => [k, r.n]));
  if (sel.dataset.sig !== sig) {                            // chỉ dựng lại khi đổi, để danh sách đang mở không bị đóng
    sel.textContent = "";
    sel.appendChild(new Option(`Tất cả kênh (${opts.reduce((s, [, r]) => s + r.n, 0)})`, ""));
    for (const [k, r] of opts) sel.appendChild(new Option(`${r.label} (${r.n})`, k));
    sel.dataset.sig = sig;
  }
  sel.value = wfq.channel;
  sel.hidden = opts.length < 2 && !wfq.channel;             // chỉ có một kênh thì không cần lọc
}

function wfqRenderFilters() {
  wfqRenderChannels();
  const box = $("wfq-state");
  box.textContent = "";
  const inChannel = wfq.items.filter(wfqInChannel);
  for (const [key, label, states] of WFQ_FILTERS) {
    const n = states ? inChannel.filter((i) => states.includes(wfqState(i))).length : inChannel.length;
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

// Xem trước video trong cửa sổ nổi (chồng lên hộp chọn video). Đã xử lý xong thì mặc định xem bản đã dựng (có tiếng lồng), chưa có bản
// đó thì rơi về video gốc; luôn là bản H.264 (?web=1) để trình duyệt phát được cả khi hình gốc là HEVC.
let wfqPv = null;
function wfqPreview(i) {
  if (!wfqPv) {
    const dlg = document.createElement("dialog");
    dlg.id = "wfq-pv";
    dlg.className = "wfq-dlg wfq-pv";
    dlg.setAttribute("aria-labelledby", "wfq-pv-h");
    const inner = document.createElement("div");
    inner.className = "dlg-inner";
    const close = document.createElement("button");
    close.type = "button";
    close.className = "dlg-close";
    close.setAttribute("aria-label", "Đóng");
    close.textContent = "×";
    const h = document.createElement("h3");
    h.id = "wfq-pv-h";
    const sub = document.createElement("div");
    sub.className = "hint wfq-pv-sub";
    const video = document.createElement("video");
    video.controls = true;
    video.playsInline = true;
    video.preload = "metadata";
    const tabs = document.createElement("div");
    tabs.className = "wfq-pv-tabs";
    const note = document.createElement("div");
    note.className = "hint";
    inner.append(close, h, sub, video, tabs, note);
    dlg.appendChild(inner);
    document.body.appendChild(dlg);
    close.addEventListener("click", () => dlg.close());
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
    dlg.addEventListener("close", () => { video.onerror = video.onloadedmetadata = null; video.pause(); video.removeAttribute("src"); video.load(); });
    wfqPv = { dlg, h, sub, video, tabs, note };
  }
  const { dlg, h, sub, video, tabs, note } = wfqPv;
  const id = encodeURIComponent(i.id);
  const vi = i.flow && i.flow.title_vi;
  h.textContent = vi || i.title || "(Không có tiêu đề)";
  sub.textContent = vi && i.title && vi !== i.title ? `Tên gốc: ${i.title}` : [i.platform, i.channel, i.duration ? formatDuration(i.duration) : ""].filter(Boolean).join(" · ");
  const sources = [];                                       // [nhãn, địa chỉ, ghi chú]
  if (["done", "completed"].includes(wfqState(i))) sources.push(["Bản đã dựng", `/api/library/${id}/render/dub?web=1`, ""]);
  sources.push(["Video gốc", `/api/library/${id}/file?web=1`, i.split ? "Video gốc lưu hình và tiếng riêng nên xem không có tiếng." : ""]);
  tabs.textContent = "";
  const show = (k, fellBack) => {
    const hint = (fellBack ? "Chưa có bản đã dựng được lưu nên đang xem video gốc. " : "") + sources[k][2];
    note.textContent = "Đang chuẩn bị video để xem (lần đầu có thể mất vài giây)...";
    video.onloadedmetadata = () => { note.textContent = hint; };
    video.onerror = k === 0 && sources.length > 1 ? () => show(1, true) : () => { note.textContent = "Không phát được video này."; };
    video.poster = i.has_thumb ? `/api/library/${id}/thumb` : "";
    video.src = sources[k][1];
    video.play().catch(() => { /* trình duyệt chặn tự phát: người dùng bấm phát */ });
    [...tabs.children].forEach((b, j) => b.setAttribute("aria-pressed", String(j === k)));
  };
  if (sources.length > 1) {
    sources.forEach(([label], k) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn secondary small";
      b.textContent = label;
      b.addEventListener("click", () => show(k, false));
      tabs.appendChild(b);
    });
  }
  if (!dlg.open) dlg.showModal();
  show(0, false);
}

// Chuyển video (và thành phẩm của nó) sang / ra khỏi Hoàn thành, cùng dấu với nút ở Kho (POST /api/library/{id}/complete|uncomplete)
async function wfqSetCompleted(i, complete, btn) {
  btn.disabled = true;
  const products = wfq.products.get(i.id) || [];
  const targets = [i, ...products].filter((x) => (complete ? !x.completed : x.completed));
  try {
    for (const t of targets) {
      const res = await fetch(`/api/library/${encodeURIComponent(t.id)}/${complete ? "complete" : "uncomplete"}`, { method: "POST" });
      if (!res.ok) throw new Error((await jsonOrEmpty(res)).detail || "Không đổi được trạng thái");
    }
    toast(complete ? "✓ Đã chuyển sang Hoàn thành" : "✓ Đã chuyển lại, video không còn ở Hoàn thành");
  } catch (e) {
    toast(e.message);
  }
  await wfqLoad();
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
  // Thanh param chỉ hiện ở dòng đã tick: chọn video nào thì chọn luôn param của video đó
  const syncBar = () => {
    const bar = row.querySelector(".wfq-params");
    const want = wfq.selected.has(i.id) && st !== "running" && !wf.busy;
    if (want && !bar) row.appendChild(wfqParamsBar(i));
    else if (!want && bar) bar.remove();
  };
  tick.addEventListener("change", () => {
    if (tick.checked) wfq.selected.add(i.id); else wfq.selected.delete(i.id);
    syncBar();
    wfqSave();
    wfSyncRunLabel();
  });
  row.appendChild(tick);
  const thumb = document.createElement("button");           // ảnh đại diện lớn, bấm để xem trước video
  thumb.type = "button";
  thumb.className = "wfq-thumb-btn";
  thumb.title = "Xem trước video";
  thumb.setAttribute("aria-label", "Xem trước video");
  if (i.has_thumb) {
    const img = document.createElement("img");
    img.className = "wfq-thumb";
    img.alt = "";
    img.loading = "lazy";
    img.src = `/api/library/${encodeURIComponent(i.id)}/thumb`;
    thumb.appendChild(img);
  }
  const playIco = document.createElement("span");
  playIco.className = "wfq-play";
  playIco.appendChild(iconEl("ui-play"));
  thumb.appendChild(playIco);
  thumb.addEventListener("click", () => wfqPreview(i));
  row.appendChild(thumb);
  const text = document.createElement("div");
  text.className = "dd-text";
  const name = document.createElement("span");
  name.className = "dd-name";
  const titleVi = i.flow && i.flow.title_vi;                // video đã xử lý có tên tiếng Việt thì hiện thay tên gốc
  name.textContent = titleVi || i.title || "(Không có tiêu đề)";
  if (titleVi && i.title && titleVi !== i.title) name.title = `Tên gốc: ${i.title}`;
  const meta = document.createElement("small");
  const extra = local ? local.note : st === "error" && i.flow.error ? i.flow.error : "";
  const by = i.flow && i.flow.by ? `Quy trình theo lịch: ${i.flow.by}` : "";
  const own = wfqParamText(i);
  meta.textContent = [i.platform, i.channel, i.duration ? formatDuration(i.duration) : "", i.split ? "hình + tiếng riêng" : "", srcLangText(i), own ? `param riêng (${own})` : "", ...(i.marks || []), by, extra].filter(Boolean).join(" · ");
  text.append(name, meta);
  row.appendChild(text);

  const shown = local && local.state === "run" ? "running" : st;
  const badge = stateBadge(shown === "completed" ? "done" : shown, WFQ_LABELS[shown]);
  if (shown === "completed") badge.title = "Thành phẩm của video này đã được đánh dấu Hoàn thành ở Kho";
  row.appendChild(badge);
  const finished = st === "done" || st === "completed";

  const jobId = i.flow && i.flow.job_id;
  if (jobId && !wf.busy) {
    const open = document.createElement("button");
    open.type = "button";
    open.className = "btn secondary small";
    open.append(iconEl(finished ? "ui-eye" : st === "running" ? "ui-refresh" : "ui-play"), document.createTextNode(finished ? "Xem kết quả" : st === "running" ? "Theo dõi" : "Mở"));
    open.addEventListener("click", async () => { await wfOpenJob(jobId); $("wf-result").scrollIntoView({ behavior: "smooth", block: "start" }); });
    row.appendChild(open);
  }
  if ((finished) && !wf.busy) {
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "btn secondary small";
    const done = st === "completed";
    toggle.append(iconEl(done ? "ui-package" : "ui-check"), document.createTextNode(done ? "Chuyển lại" : "Hoàn thành"));
    toggle.title = done ? "Bỏ đánh dấu Hoàn thành: video (và thành phẩm của nó) trở lại như đã xử lý xong."
      : "Chuyển video này và thành phẩm của nó sang Hoàn thành (xem ở tab Hoàn thành của Kho).";
    toggle.addEventListener("click", () => wfqSetCompleted(i, !done, toggle));
    row.appendChild(toggle);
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
  syncBar();
  return row;
}

function wfqRender() {
  $("wf-queue").hidden = !wfq.items.length;
  $("wfq-count").textContent = String(wfq.items.length);
  wfqRenderFilters();
  const list = $("wfq-list");
  const top = list.scrollTop;                    // dựng lại sau mỗi lần đổi param: giữ chỗ đang xem
  list.textContent = "";
  const items = wfqVisible();
  for (const i of items) list.appendChild(wfqRow(i));
  list.scrollTop = top;
  if (!items.length && wfq.items.length) {
    const none = document.createElement("div");
    none.className = "hint";
    none.textContent = "Không có video nào khớp bộ lọc.";
    list.appendChild(none);
  }
  $("wfq-pick").disabled = $("wfq-clear").disabled = wf.busy;
  wfSyncRunLabel();
  wfSyncStepRerun();
  wfPipelineRefresh();
}

// Dải công đoạn trên đầu trang: theo dõi video đang chạy, không có thì video đã tick đầu tiên, rồi video mới nhất của Kho.
// Công đoạn lấy từ server (quy trình chuẩn); chỉ hỏi lại khi đổi video/dấu quy trình, hoặc mỗi lần đọc Kho khi đang chạy.
const wfPipe = { sig: "", seq: 0, stages: null };
async function wfPipelineRefresh() {
  const box = $("wf-pipeline");
  const note = $("wf-pipe-focus");
  // Đang chạy ở tab này thì theo dõi đúng video đó ngay từ lúc lưu/nhận dạng (server chưa kịp đánh dấu "đang chạy")
  const focused = wfqById(wfq.focus);
  const running = (wf.busy && focused) || (focused && wfqState(focused) === "running" ? focused : null) || wfq.items.find((i) => wfqState(i) === "running");
  const picked = running || (focused && wfq.watch === focused.id) ? null : wfqPending()[0];   // mở từ khung "Tác vụ nền": theo video đó, không theo video tick
  const last = running || picked ? null : wfqById(wfq.focus);
  const item = running || picked || last || wfq.items[0];
  if (!item) {
    wfPipe.sig = "";
    wfPipe.stages = null;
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
  if (seq !== wfPipe.seq) return;
  wfPipe.stages = stages;
  // Video đang chạy thì không bấm được (server từ chối rerun khi video đang trong quy trình)
  renderPipelineStrip(box, stages, running ? null : { pick: (s) => wfRerunFrom(item, s), canPick: (s) => !s.manual && WF_RERUN_KEYS.includes(s.key) });
}

// Bước mà nút Chạy của tab này tự làm (xem `process_now` ở backend). Ảnh bìa làm bằng nút riêng sau khi xong, gửi Studio ở trang Kho
// hoặc quy trình theo lịch; Tải về không có gì để chạy lại.
const WF_RERUN_KEYS = ["transcript", "gender", "translate", "voice", "render", "edit", "qc"];

// Bấm một bước ở dải công đoạn: chạy lại video từ bước đó. Server xoá kết quả của bước và mọi bước phụ thuộc vào nó (lời gốc,
// bản dịch, tiếng đã đọc) rồi giữ nguyên các bước trước, nên chạy lại ngay sau đó chỉ làm phần bị xoá, với tuỳ chọn đang chọn ở form.
async function wfRerunFrom(item, stage) {
  if (wf.busy) return toast("Đang có quy trình chạy, hãy chờ xong hoặc huỷ trước");
  if (wfqState(item) === "running") return toast("Video này đang trong quy trình, hãy tạm dừng hoặc huỷ trước");
  if (![...$("wf-langs").querySelectorAll("input:checked")].length) return setWfError("Hãy chọn ít nhất một ngôn ngữ.");
  const later = pipeAfter(wfPipe.stages, stage.key).filter((s) => s.state !== "off");
  const manual = later.filter((s) => !WF_RERUN_KEYS.includes(s.key));
  const redo = later.filter((s) => WF_RERUN_KEYS.includes(s.key));
  const from = stage.key === "download" ? "đầu (chỉ giữ video đã lưu trong Kho)" : `bước "${pipeName(stage)}"`;
  let msg = `Chạy lại video "${item.title || "(Không có tiêu đề)"}" từ ${from}. Kết quả của bước này${redo.length ? ` và các bước sau (${redo.map(pipeName).join(", ")})` : ""} sẽ bị xoá và làm lại, các bước trước được giữ và dùng lại. Chạy ngay với tuỳ chọn đang chọn ở form.`;
  if (manual.length) msg += ` ${manual.map(pipeName).join(", ")} không tự chạy ở đây, làm lại bằng nút riêng.`;
  if (!(await confirmDialog(msg, { title: "Chạy lại từ bước này?", ok: "Chạy lại", danger: true }))) return;
  if (!(await wfPostConfirm(1))) return;            // chạy lại cũng dùng tuỳ chọn đăng đang chọn ở form
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(item.id)}/stages/${encodeURIComponent(stage.key)}/rerun`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không đặt lại được");
  } catch (e) {
    return toast(e.message || "Không đặt lại được");
  }
  wfPipe.sig = "";                                  // dải công đoạn đọc lại ngay: các bước bị xoá về "Chờ xử lý"
  const detail = await libraryDetail(item.id);      // chi tiết có mô tả (danh sách Kho không gửi); null nếu mục đã mất
  if (!detail) return toast("Video không còn trong Kho");
  const r = await wfRunOne({ lib: detail, quiet: true });
  if (r && r.ok && window.autoreupNotify) autoreupNotify("✅ Chạy lại xong", item.title || "", false);
}

// Icon chạy lại ở từng bước của danh sách Tiến trình (#wf-steps), cùng việc với bấm bước ở dải công đoạn: bước hiện nằm trong
// công đoạn nào của quy trình chuẩn. Dịch tên/mô tả đi cùng công đoạn dịch; "Lưu video vào Kho" là chạy lại từ đầu (giữ file
// trong Kho); duyệt, hoàn thành, ảnh bìa không có icon.
const WF_STEP_RERUN = {
  [WF_STEP.SAVE]: "download", [WF_STEP.TRANSCRIPT]: "transcript", [WF_STEP.LANG]: "transcript", [WF_STEP.META]: "translate", [WF_STEP.TRANSLATE]: "translate",
  [WF_STEP.VOICE]: "voice", [WF_STEP.RENDER]: "render", [WF_STEP.EDIT]: "edit", [WF_STEP.QC]: "qc",
};

// Tạo icon (một lần) và hiện/ẩn theo trạng thái: chỉ hiện khi không có quy trình nào đang chạy và có video vừa chạy để chạy lại
function wfSyncStepRerun() {
  const lis = $("wf-steps").children;
  const item = wfq.focus ? wfqById(wfq.focus) : null;
  const usable = !!item && !wf.busy && wfqState(item) !== "running";
  for (const [idx, key] of Object.entries(WF_STEP_RERUN)) {
    const li = lis[idx];
    if (!li) continue;
    let b = li.querySelector(".wf-rerun");
    if (!b) {
      b = document.createElement("button");
      b.type = "button";
      b.className = "wf-rerun";
      b.title = key === "download" ? "Chạy lại từ đầu (giữ video trong Kho)" : "Chạy lại từ bước này";
      b.setAttribute("aria-label", b.title);
      b.appendChild(iconEl("ui-refresh"));
      b.addEventListener("click", () => {
        const cur = wfq.focus ? wfqById(wfq.focus) : null;
        if (cur) wfRerunFrom(cur, { key });
      });
      li.appendChild(b);
    }
    b.hidden = !usable;
  }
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
  const products = new Map();                       // mã video gốc -> các thành phẩm của nó
  for (const p of d.items || []) if (p.product && p.source_id) products.set(p.source_id, [...(products.get(p.source_id) || []), p]);
  wfq.products = products;
  wfq.completed = new Set([...products].filter(([, list]) => list.every((p) => p.completed)).map(([id]) => id));
  for (const i of d.items || []) if (!i.product && i.completed) wfq.completed.add(i.id);
  // thành phẩm không phải nguồn quy trình; mục đã hoàn thành mà chưa qua quy trình (vd. video đã chia/nối) cũng không phải nguồn
  wfq.items = (d.items || []).filter((i) => !i.missing && !i.product && !(i.split_into && i.split_into.length) && (!i.completed || (i.flow && i.flow.status === "done")));      // video gốc đã chia thì các PHẦN của nó mới là nguồn xử lý
  const lost = [...wfq.selected].filter((id) => !wfqById(id));
  for (const id of lost) wfq.selected.delete(id);
  wfqSave();
  // Lần đọc Kho này thường là tự làm mới (4 giây khi có video đang chạy): người dùng đang tick / bấm trong bộ lọc hay danh sách thì hoãn dựng lại
  // tới lúc nhả chuột (veKhiRanh, shared/core.js), không thì cú bấm rơi vào phần tử vừa bị thay. Ô tìm và ô chọn kênh không bị dựng lại nên không tính.
  veKhiRanh([$("wfq-state"), $("wfq-list")], wfqRender);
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
$("wfq-channel").addEventListener("change", (e) => { wfq.channel = e.target.value; wfqRender(); });

