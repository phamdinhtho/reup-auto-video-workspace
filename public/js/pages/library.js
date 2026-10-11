/* Trang Kho: file video thật đã lưu trong thư mục trên máy chạy ClipNest (xem backend/services/library.py). */

const lib = { items: [], jobs: [], crawls: [], dir: "", pollTimer: null, sig: "", selected: new Set(), tab: "source" };
try { lib.tab = localStorage.getItem("clipnest-lib-tab") || "source"; } catch {}
if (!["source", "product", "files"].includes(lib.tab)) lib.tab = "source";

// Thành phẩm: kết quả cuối của quy trình theo lịch và video đã chia/nối (nhóm ClipNest); còn lại là video gốc tải từ nền tảng
const isProduct = (i) => !!i.product || i.platform === "ClipNest";
const flowState = (i) => (i.flow && i.flow.status) || "none";
const scoped = () => lib.items.filter((i) => (lib.tab === "product" ? isProduct(i) : !isProduct(i)));
const PROCESS_MAX = 50;   // số video tối đa mỗi lần chuyển sang Quy trình
const libEmpty = $("lib-empty");

async function loadLibrary() {
  let d;
  try {
    const res = await fetch("/api/library");
    d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error();
  } catch {
    $("lib-summary").textContent = "Không đọc được kho, thử tải lại trang.";
    return;
  }
  $("lib-off").style.display = d.enabled ? "none" : "block";
  $("lib-body").style.display = d.enabled ? "" : "none";
  lib.items = d.items || [];
  lib.jobs = d.jobs || [];
  lib.crawls = d.crawls || [];
  lib.dir = d.dir || "";
  const ids = new Set(lib.items.filter((i) => !i.missing).map((i) => i.id));
  for (const id of [...lib.selected]) if (!ids.has(id)) lib.selected.delete(id);   // mục đã xoá/mất file thì bỏ chọn
  // Chỉ dựng lại danh sách khi nội dung đổi (đang lưu thì thăm dò liên tục, tránh nhấp nháy)
  const sig = lib.items.map((i) => i.id + (i.missing ? "!" : "") + flowState(i)).join(",");
  renderStats();
  if (sig !== lib.sig) {
    lib.sig = sig;
    renderFilters();
    renderLibrary();
  }
  renderJobs();
  updateSelectBar();
  clearTimeout(lib.pollTimer);
  if (lib.jobs.length || lib.crawls.length) lib.pollTimer = setTimeout(loadLibrary, 1500);   // đang lưu: cập nhật tiến độ
}

function fillSelect(sel, values, allLabel) {
  const cur = sel.value;
  sel.textContent = "";
  const all = document.createElement("option");
  all.value = "";
  all.textContent = allLabel;
  sel.appendChild(all);
  for (const n of values) {
    const o = document.createElement("option");
    o.value = n;
    o.textContent = n;
    sel.appendChild(o);
  }
  sel.value = values.includes(cur) ? cur : "";
}

const platformOf = (i) => i.platform || "Khác";
const channelOf = (i) => i.channel || "Không rõ kênh";
const byName = (a, b) => a.localeCompare(b, "vi", { sensitivity: "base" });

// Bộ lọc nền tảng và kênh (danh sách kênh theo nền tảng đang chọn)
function renderFilters() {
  const base = scoped();
  fillSelect($("lib-platform"), [...new Set(base.map(platformOf))].sort(byName), "Tất cả nền tảng");
  const p = $("lib-platform").value;
  const chans = base.filter((i) => !p || platformOf(i) === p).map(channelOf);
  fillSelect($("lib-channel"), [...new Set(chans)].sort(byName), "Tất cả kênh");
}

const STATUS_FILTERS = { todo: ["none", "error"], active: ["running", "paused"], done: ["done"], error: ["error"] };

function visibleItems() {
  const q = $("lib-q").value.trim().toLowerCase();
  const p = $("lib-platform").value;
  const c = $("lib-channel").value;
  const sf = lib.tab === "source" ? STATUS_FILTERS[$("lib-status").value] : null;
  return scoped().filter((i) =>
    (!p || platformOf(i) === p) && (!c || channelOf(i) === c) && (!sf || sf.includes(flowState(i))) &&
    (!q || `${i.title || ""} ${i.channel || ""}`.toLowerCase().includes(q)));
}

// Thống kê đầu trang (bấm một ô để chuyển tới mục và bộ lọc tương ứng) và số lượng trên tab
function renderStats() {
  const ok = lib.items.filter((i) => !i.missing);
  const src = ok.filter((i) => !isProduct(i));
  const prod = ok.filter(isProduct);
  const todo = src.filter((i) => ["none", "error"].includes(flowState(i))).length;
  const done = src.filter((i) => flowState(i) === "done").length;
  $("lib-count-source").textContent = String(src.length);
  $("lib-count-product").textContent = String(prod.length);
  const box = $("lib-stats");
  box.hidden = !lib.items.length;
  box.textContent = "";
  const tiles = [
    ["Video gốc", src.length, "source", "", "", "ui-film"],
    ["Chưa xử lý", todo, "source", "todo", todo ? "todo" : "", "ui-clock"],
    ["Đã xử lý xong", done, "source", "done", done ? "ok" : "", "ui-check"],
    ["Thành phẩm", prod.length, "product", "", prod.length ? "ok" : "", "ui-package"],
    ["Dung lượng", fmtBytes(lib.items.reduce((n, i) => n + (i.size || 0), 0)), "", "", "", "ui-archive"],
  ];
  for (const [label, value, tab, status, tone, icon] of tiles) {
    const t = document.createElement(tab ? "button" : "div");
    t.className = "lib-stat";
    if (tone) t.dataset.tone = tone;
    if (tab) {
      t.type = "button";
      t.addEventListener("click", () => { $("lib-status").value = status; setTab(tab); });
    }
    const v = document.createElement("b");
    v.textContent = String(value);
    const l = document.createElement("span");
    l.textContent = label;
    t.append(iconEl(icon, "lib-stat-ico"), v, l);
    box.appendChild(t);
  }
}

function setTab(tab) {
  lib.tab = tab;
  try { localStorage.setItem("clipnest-lib-tab", tab); } catch {}
  for (const b of document.querySelectorAll(".lib-tab")) b.setAttribute("aria-selected", String(b.dataset.tab === tab));
  const files = tab === "files";
  $("lib-files").hidden = !files;
  for (const id of ["lib-toolbar", "lib-summary", "lib-jobs", "lib-select-bar", "lib-empty", "lib-grid", "lib-folder", "lib-tab-note"]) $(id).style.display = files ? "none" : "";
  $("lib-status").style.display = tab === "source" ? "" : "none";
  $("lib-tab-note").textContent = tab === "product"
    ? "Kết quả cuối của các quy trình (video đã lồng tiếng, chỉnh sửa) và video đã chia/nối. Không bị quy trình nào lấy xử lý lại."
    : "Video tải từ nền tảng về, là nguồn để dịch, lồng tiếng hoặc xử lý. Nhãn trên mỗi video cho biết đã qua quy trình chưa.";
  if (!files) {
    lib.sig = "";
    renderFilters();
    renderLibrary();
    updateSelectBar();
  }
}

function renderJobs() {
  const box = $("lib-jobs");
  box.textContent = "";
  for (const c of lib.crawls) {
    const row = document.createElement("div");
    row.className = "lib-job";
    const t = document.createElement("span");
    t.className = "lj-title";
    t.textContent = `Lưu kênh ${c.name || ""}${c.current ? ": " + c.current : ""}`;
    const s = document.createElement("span");
    s.className = "lj-state";
    s.textContent = c.status === "listing" ? "Đang lấy danh sách..." : `${c.done}/${c.total} · lưu ${c.saved}, bỏ qua ${c.skipped}, lỗi ${c.failed}`;
    const x = iconButton("ui-x", "", "btn secondary small");
    x.setAttribute("aria-label", "Huỷ lưu kênh");
    x.title = "Huỷ lưu kênh";
    x.querySelector("span").remove();
    x.addEventListener("click", async () => {
      try { await fetch(`/api/library/crawls/${c.id}`, { method: "DELETE" }); } catch {}
      loadLibrary();
    });
    row.append(t, s, x);
    box.appendChild(row);
  }
  for (const j of lib.jobs) {
    const row = document.createElement("div");
    row.className = "lib-job";
    const t = document.createElement("span");
    t.className = "lj-title";
    t.textContent = j.title || j.url;
    const s = document.createElement("span");
    s.className = "lj-state";
    s.textContent = j.status === "downloading" ? `Đang lưu ${j.percent || 0}%`
      : j.status === "processing" ? `Đang xử lý ${Math.round(j.percent || 0)}%`
      : j.status === "queued" ? "Đang chờ" : "Đang lấy thông tin...";
    const x = iconButton("ui-x", "", "btn secondary small");
    x.setAttribute("aria-label", "Huỷ");
    x.title = "Huỷ";
    x.querySelector("span").remove();
    x.addEventListener("click", async () => {
      try { await fetch(`/api/library/jobs/${j.id}`, { method: "DELETE" }); } catch {}
      loadLibrary();
    });
    row.append(t, s, x);
    box.appendChild(row);
  }
}

function itemMeta(i) {
  const bits = [i.height ? i.height + "p" : "", i.split ? "hình + tiếng riêng" : "", fmtBytes(i.size)];
  if (i.added_at) bits.push(new Date(i.added_at).toLocaleDateString("vi-VN"));
  return bits.filter(Boolean).join(" · ");
}

// Nhóm đang thu gọn (nhớ qua các lần dựng lại danh sách)
const libClosed = new Set();

function summaryOf(items) {
  const bytes = items.reduce((n, i) => n + (i.size || 0), 0);
  return `${items.length} video · ${fmtBytes(bytes)}`;
}

function groupDetails(key, className, platform) {
  const d = document.createElement("details");
  d.className = className;
  d.open = !libClosed.has(key);
  if (platform) d.dataset.platform = platform.toLowerCase();
  d.addEventListener("toggle", () => { if (d.open) libClosed.delete(key); else libClosed.add(key); });
  return d;
}

function renderLibrary() {
  const all = scoped();
  $("lib-summary").textContent = all.length ? `${summaryOf(all)}${all.length !== visibleItems().length ? ` · đang hiện ${visibleItems().length}` : ""}.` : "";
  $("lib-folder").textContent = lib.dir
    ? `Thư mục lưu: ${lib.dir}/<Nền tảng>/<Kênh>/<tiêu đề>.mp4 (đổi gốc bằng biến môi trường LIBRARY_DIR). Xoá ở đây là xoá file thật; mục "File ClipNest đã tạo" bên dưới không đụng tới kho.`
    : "";
  const items = visibleItems();
  const root = $("lib-grid");
  root.textContent = "";
  libEmpty.style.display = items.length || lib.jobs.length || lib.crawls.length ? "none" : "block";
  libEmpty.textContent = scoped().length ? "Không có video nào khớp bộ lọc."
    : lib.tab === "product" ? "Chưa có thành phẩm. Chạy một quy trình ở tab Lịch (hoặc chia/nối video) để có thành phẩm ở đây."
    : 'Kho còn trống. Bấm "Thêm video bằng link" ở trên, hoặc "Lưu vào kho" ở tab Kênh đã lưu hoặc Tải video.';

  const groups = new Map();   // nền tảng -> (kênh -> video)
  for (const i of items) {
    const p = platformOf(i);
    if (!groups.has(p)) groups.set(p, new Map());
    const chans = groups.get(p);
    const c = channelOf(i);
    if (!chans.has(c)) chans.set(c, []);
    chans.get(c).push(i);
  }
  for (const p of [...groups.keys()].sort(byName)) {
    const chans = groups.get(p);
    const platformItems = [...chans.values()].flat();
    const pd = groupDetails("p:" + p, "lib-plat", p);
    const ps = document.createElement("summary");
    const logo = logoEl(p);
    if (logo) ps.appendChild(logo);
    const pn = document.createElement("b");
    pn.textContent = p;
    const pc = document.createElement("span");
    pc.className = "count";
    pc.textContent = `${chans.size} kênh · ${summaryOf(platformItems)}`;
    ps.append(pn, pc);
    pd.appendChild(ps);

    for (const c of [...chans.keys()].sort(byName)) {
      const list = chans.get(c);
      const cd = groupDetails(`c:${p}/${c}`, "lib-chan");
      const cs = document.createElement("summary");
      const cn = document.createElement("b");
      cn.textContent = c;
      const cc = document.createElement("span");
      cc.className = "count";
      cc.textContent = summaryOf(list);
      cs.append(cn, cc);
      cd.appendChild(cs);
      const grid = document.createElement("div");
      grid.className = "grid";
      for (const i of list) grid.appendChild(buildCard(i));
      cd.appendChild(grid);
      pd.appendChild(cd);
    }
    root.appendChild(pd);
  }
}

function buildCard(i) {
  const wrap = document.createElement("div");
  wrap.className = "vwrap";
  const card = document.createElement("button");
  card.type = "button";
  card.className = "vcard";
  const tb = document.createElement("div");
  tb.className = "tb";
  if (i.has_thumb) {
    const img = document.createElement("img");
    img.alt = "";
    img.loading = "lazy";
    img.src = `/api/library/${i.id}/thumb`;
    tb.appendChild(img);
  } else {
    const n = document.createElement("span");
    n.className = "no-thumb-lib";
    n.textContent = "Không có ảnh";
    tb.appendChild(n);
  }
  if (i.duration) {
    const d = document.createElement("span");
    d.className = "dur";
    d.textContent = formatDuration(i.duration);
    tb.appendChild(d);
  }
  const info = document.createElement("div");
  info.className = "info";
  const t = document.createElement("div");
  t.className = "vt";
  t.textContent = i.title || "(Không có tiêu đề)";
  const m = document.createElement("div");
  m.className = "vm";
  m.textContent = i.missing ? "File không còn trong thư mục kho" : itemMeta(i);
  if (i.missing) m.classList.add("lib-missing");
  info.append(t, m);
  const st = flowState(i);
  let tag;
  if (isProduct(i)) {
    tag = stateBadge("done", i.product ? "Thành phẩm" : "Đã chia/nối", "lib-flow");
    if (i.product) tag.querySelector("svg use").setAttribute("href", "img/icons.svg?v=4#ui-package");
  } else {
    tag = stateBadge(st, { none: "Chưa xử lý", running: "Đang xử lý", paused: "Tạm dừng", done: "Đã xử lý", error: "Lỗi" }[st], "lib-flow");
    if (i.flow && i.flow.by) tag.title = `Quy trình: ${i.flow.by}`;
    if (st === "error" && i.flow.error) tag.title = i.flow.error;
  }
  info.appendChild(tag);
  const pub = studioBadge(i);
  if (pub) info.appendChild(pub);
  card.append(tb, info);
  card.addEventListener("click", () => openPlayer(i));
  wrap.appendChild(card);
  if (!i.missing) {   // ô chọn để xử lý hàng loạt ở tab Quy trình
    const c = document.createElement("input");
    c.type = "checkbox";
    c.className = "vsel";
    c.setAttribute("aria-label", "Chọn video này");
    c.checked = lib.selected.has(i.id);
    c.addEventListener("change", () => {
      if (c.checked) lib.selected.add(i.id);
      else lib.selected.delete(i.id);
      updateSelectBar();
    });
    wrap.appendChild(c);
  }

  const act = document.createElement("div");
  act.className = "vact";
  if (!i.missing) {
    const dl = iconButton("ui-download", i.split ? "Tải hình" : "Tải về", "btn secondary small");
    dl.addEventListener("click", () => downloadItem(i));
    act.appendChild(dl);
    if (i.split) {   // lưu tách riêng: thêm nút tải file tiếng
      const dla = iconButton("ui-volume", "Tải tiếng", "btn secondary small");
      dla.addEventListener("click", () => downloadItem(i, true));
      act.appendChild(dla);
    }
  }
  if (i.product && !i.missing && !i.split && (!i.publish || i.publish.status === "error")) {   // thành phẩm chưa gửi (hoặc gửi lỗi)
    const send = iconButton("ui-upload", i.publish ? "Gửi lại Studio" : "Gửi sang Studio", "btn secondary small");
    send.title = "Gửi video này sang Studio để duyệt và đăng Facebook / YouTube. Page lấy theo quy trình đã tạo ra video (mục Gửi sang Studio), không có thì theo ô Page Studio ở trên.";
    send.addEventListener("click", () => sendToStudio(i));
    act.appendChild(send);
  }
  const del = iconButton("ui-trash", "Xoá", "btn secondary small");
  del.addEventListener("click", () => deleteItem(i));
  act.appendChild(del);
  wrap.appendChild(act);
  return wrap;
}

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

function itemDownloadHref(i, audio) {
  const track = audio ? "&track=audio" : "";
  return `/api/library/${i.id}/file?download=1${track}&name=${encodeURIComponent(slugify(i.title || "") || "video")}`;
}

function downloadItem(i, audio) {
  const a = document.createElement("a");
  a.href = itemDownloadHref(i, audio);
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function deleteItem(i) {
  if (!confirm(`Xoá "${i.title || "video"}" khỏi kho? File trong thư mục kho sẽ bị xoá, không khôi phục được.`)) return;
  try {
    const res = await fetch(`/api/library/${i.id}`, { method: "DELETE" });
    if (!res.ok) throw new Error();
    toast("✓ Đã xoá khỏi kho");
    if (lp.item && lp.item.id === i.id) closePlayer();
  } catch {
    toast("Không xoá được, thử lại sau");
  }
  loadLibrary();
}

/* ----- Xem ngay trong trình duyệt ----- */
const lp = { item: null };
const player = $("lib-player");
const lpVideo = $("lp-video");

function openPlayer(i) {
  if (i.missing) return toast("File không còn trong thư mục kho, hãy xoá mục này và lưu lại");
  lp.item = i;
  $("lp-title").textContent = i.title || "(Không có tiêu đề)";
  setBadge($("lp-platform"), i.platform);
  $("lp-meta").textContent = [i.channel, itemMeta(i)].filter(Boolean).join(" · ");
  $("lp-download").href = itemDownloadHref(i);
  $("lp-download").setAttribute("download", "");
  const open = $("lp-open");
  if (/^https?:\/\//.test(i.url || "")) open.href = i.url;
  else open.removeAttribute("href");
  if (i.platform) player.dataset.platform = i.platform.toLowerCase();
  else delete player.dataset.platform;
  lpVideo.src = `/api/library/${i.id}/file`;
  player.showModal();
  lpVideo.play().catch(() => {});
}

function closePlayer() {
  lpVideo.pause();
  lpVideo.removeAttribute("src");
  lpVideo.load();
  lp.item = null;
  if (player.open) player.close();
}
$("lp-close").addEventListener("click", closePlayer);
player.addEventListener("close", () => { lpVideo.pause(); lpVideo.removeAttribute("src"); lp.item = null; });
$("lp-delete").addEventListener("click", () => { if (lp.item) deleteItem(lp.item); });

/* ----- Chọn nhiều video rồi xử lý ở tab Quy trình (hàng đợi) ----- */
function updateSelectBar() {
  const n = lib.selected.size;
  $("lib-select-bar").hidden = !lib.items.some((i) => !i.missing);
  $("lib-select-count").textContent = n ? `Đã chọn ${n} video` : "Chọn video để dịch và lồng tiếng hàng loạt";
  $("lib-select-none").disabled = !n;
  $("lib-studio-sync").hidden = !lib.items.some((i) => i.publish);
  $("lib-process").disabled = !n;
  $("lib-join").disabled = n < 2;
  $("lib-split").disabled = !n;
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
// Chia/nối: server ghi kết quả ngược vào Kho (nhóm ClipNest / Đã xử lý); tiến độ nằm ở danh sách tác vụ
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
    toast(`Đang nối ${ids.length} video, kết quả sẽ có trong nhóm ClipNest`);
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
  if (ok) toast(`Đang chia ${ok} video thành ${parts} phần, kết quả sẽ có trong nhóm ClipNest`);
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

/* ----- Dán nhiều link: lưu lần lượt vào kho (POST /api/library/batch) ----- */
const BATCH_MAX = 50;   // khớp BATCH_MAX ở backend/services/library.py

function parseLinks(text) {
  const out = [];
  for (const part of text.split(/\s+/)) {
    if (/^https?:\/\//i.test(part) && !out.includes(part)) out.push(part);
  }
  return out;
}

function addResultRow(r) {
  const row = document.createElement("div");
  row.className = "lib-job";
  const t = document.createElement("span");
  t.className = "lj-title";
  t.textContent = r.title || r.url;
  t.title = r.url;
  const s = document.createElement("span");
  s.className = "lj-state";
  if (r.status === "error") {
    s.textContent = r.error || "Lỗi";
    s.classList.add("lib-missing");
  } else {
    s.textContent = r.status === "exists" ? "Đã có trong kho" : "Đã đưa vào hàng đợi";
  }
  row.append(t, s);
  return row;
}

async function addLinks() {
  const box = $("lib-urls");
  const note = $("lib-add-note");
  const list = $("lib-add-result");
  const all = parseLinks(box.value);
  list.textContent = "";
  if (!all.length) {
    note.textContent = "Chưa có link nào (link phải bắt đầu bằng http:// hoặc https://).";
    return;
  }
  const links = all.slice(0, BATCH_MAX);
  $("lib-add-btn").disabled = true;
  note.textContent = "Đang gửi...";
  try {
    const res = await fetch("/api/library/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ urls: links }),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không gửi được danh sách link");
    const results = d.results || [];
    for (const r of results) list.appendChild(addResultRow(r));
    const n = (s) => results.filter((r) => r.status === s).length;
    const bits = [`${n("started")} đang lưu`, `${n("exists")} đã có`];
    if (n("error")) bits.push(`${n("error")} lỗi`);
    if (all.length > BATCH_MAX) bits.push(`bỏ ${all.length - BATCH_MAX} link vượt quá ${BATCH_MAX}`);
    note.textContent = bits.join(" · ") + (n("started") ? ". Các video được lưu lần lượt, theo dõi ở danh sách phía dưới." : ".");
    // Giữ lại các link lỗi để sửa; link đã nhận thì xoá khỏi ô
    const bad = new Set(results.filter((r) => r.status === "error").map((r) => r.url));
    box.value = [...bad, ...all.slice(BATCH_MAX)].join("\n");
    loadLibrary();
  } catch (e) {
    note.textContent = e.message;
  } finally {
    $("lib-add-btn").disabled = false;
  }
}
$("lib-add-btn").addEventListener("click", addLinks);

for (const b of document.querySelectorAll(".lib-tab")) b.addEventListener("click", () => setTab(b.dataset.tab));
$("lib-add-toggle").addEventListener("click", () => {
  const d = $("lib-add");
  d.open = !d.open;
  $("lib-add-toggle").setAttribute("aria-expanded", String(d.open));
  if (d.open) { setTab(lib.tab === "files" ? "source" : lib.tab); $("lib-urls").focus(); }
});
$("lib-status").addEventListener("change", renderLibrary);
$("lib-q").addEventListener("input", renderLibrary);
$("lib-platform").addEventListener("change", () => { renderFilters(); renderLibrary(); });
$("lib-channel").addEventListener("change", renderLibrary);

setTab(lib.tab);
loadLibrary().then(() => {
  // ?open=<mã>: mở ngay trình phát (từ nút "Xem trong kho")
  const id = new URLSearchParams(location.search).get("open");
  const item = id && lib.items.find((i) => i.id === id);
  if (item) openPlayer(item);
});
