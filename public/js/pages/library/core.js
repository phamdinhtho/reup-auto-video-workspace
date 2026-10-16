/* Trang Kho: file video thật đã lưu trong thư mục trên máy chạy ClipNest (xem backend/services/library.py). */

const lib = { items: [], jobs: [], crawls: [], dir: "", pollTimer: null, sig: "", selected: new Set(), tab: "source" };
try { lib.tab = localStorage.getItem("clipnest-lib-tab") || "source"; } catch {}
if (!["source", "product", "files"].includes(lib.tab)) lib.tab = "source";

// Thành phẩm: kết quả cuối của quy trình theo lịch và video đã chia/nối (nhóm AutoReup); còn lại là video gốc tải từ nền tảng
const isProduct = (i) => !!i.product || PRODUCT_PLATFORMS.includes(i.platform);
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
  const sig = lib.items.map((i) => i.id + (i.missing ? "!" : "") + (i.has_thumb_vi ? "v" : "") + (i.edited ? "e" + (i.edited.count || 1) : "") + flowState(i)).join(",");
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
  if (files && typeof libCleanLoad === "function") libCleanLoad();      // gợi ý dọn video gốc (pages/library/cleanup.js)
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

