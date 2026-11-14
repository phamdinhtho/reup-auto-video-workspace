/* Trang Kho: file video thật đã lưu trong thư mục trên máy chạy ClipNest (xem backend/kho_video/services/kho.py). */

const lib = { items: [], jobs: [], crawls: [], dir: "", pollTimer: null, sig: "", selected: new Set(), tab: "source" };
try { lib.tab = localStorage.getItem("clipnest-lib-tab") || "source"; } catch {}
// Danh sách phát (series nhiều phần, series.js) nằm TRONG tab Video gốc như một kiểu xem: `lib.srcView` = "videos" (lưới video) | "series" (danh sách phát)
lib.srcView = "videos";
try { lib.srcView = localStorage.getItem("clipnest-lib-srcview") === "series" ? "series" : "videos"; } catch {}
// Tab Hoàn thành: mặc định ẨN video đã dọn dẹp (`archived`: còn hồ sơ link, không còn file); nút bật/tắt `#lib-show-cleaned` nhớ ở localStorage
lib.showCleaned = false;
try { lib.showCleaned = localStorage.getItem("clipnest-lib-show-cleaned") === "1"; } catch {}
if (lib.tab === "series") { lib.tab = "source"; lib.srcView = "series"; }          // khoá cũ từ lúc Danh sách phát còn là tab riêng
if (!["source", "product", "completed", "excluded", "files"].includes(lib.tab)) lib.tab = "source";
if (location.hash.slice(1) === "series") { lib.tab = "source"; lib.srcView = "series"; }       // library.html#series mở thẳng danh sách phát
else if (["source", "product", "completed", "excluded", "files"].includes(location.hash.slice(1))) lib.tab = location.hash.slice(1);   // library.html#product mở thẳng tab Thành phẩm
// Đang ở màn hình có bảng riêng thay cho lưới video (không có lọc, chọn nhiều, trình phát): tab Dọn dẹp (cleanup.js) hoặc Video gốc ở kiểu xem Danh sách phát (series.js)
const isPanelView = () => lib.tab === "files" || (lib.tab === "source" && lib.srcView === "series");

// Thành phẩm: kết quả cuối của quy trình theo lịch và video đã chia/nối (nhóm AutoReup); còn lại là video gốc tải từ nền tảng
const isProduct = (i) => !!i.product || PRODUCT_PLATFORMS.includes(i.platform);
// Đã chuyển sang Hoàn thành: thành phẩm có dấu; video gốc có dấu riêng, hoặc có thành phẩm và MỌI thành phẩm đều có dấu (giống hộp thoại
// chọn video ở tab Quy trình). Tập video gốc kiểu sau tính một lần cho mỗi lần đọc Kho (completedReset khi dấu đổi tại chỗ).
let completedCache = null;
const completedReset = () => { completedCache = null; };
function completedSources() {
  if (!completedCache) {
    const by = new Map();
    for (const p of lib.items) if (p.product && p.source_id) by.set(p.source_id, [...(by.get(p.source_id) || []), p]);
    completedCache = new Set([...by].filter(([, list]) => list.every((p) => p.completed)).map(([id]) => id));
  }
  return completedCache;
}
const isCompleted = (i) => !!i.completed || (!isProduct(i) && flowState(i) === "done" && completedSources().has(i.id));
const flowState = (i) => (i.flow && i.flow.status) || (i.split_into && i.split_into.length ? "split" : "none");     // "split": video gốc đã chia thành các phần (không còn là nguồn xử lý)
// Video đã LOẠI BỎ (xem exclude.js) nằm riêng ở tab Loại bỏ, không lẫn vào các tab khác dù cũng là mục đã dọn file.
const scoped = () => {
  if (lib.tab === "excluded") return lib.items.filter((i) => i.excluded);
  if (lib.tab === "product") return lib.items.filter((i) => isProduct(i) && !isCompleted(i) && !i.excluded);
  if (lib.tab === "completed") return lib.items.filter((i) => isCompleted(i) && !i.excluded && (lib.showCleaned || !i.archived));
  return lib.items.filter((i) => !isProduct(i) && !isCompleted(i) && !i.excluded);
};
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
  completedReset();
  lib.jobs = d.jobs || [];
  lib.crawls = d.crawls || [];
  lib.dir = d.dir || "";
  const ids = new Set(lib.items.filter((i) => !i.missing).map((i) => i.id));
  for (const id of [...lib.selected]) if (!ids.has(id)) lib.selected.delete(id);   // mục đã xoá/mất file thì bỏ chọn
  const dangLive = await kdSync();   // việc đăng bằng trình duyệt (dang-bai.js): chỉ hỏi server khi có thành phẩm đăng chưa đủ
  // Chỉ dựng lại danh sách khi nội dung đổi (đang lưu thì thăm dò liên tục, tránh nhấp nháy)
  const sig = lib.items.map((i) => i.id + (i.missing ? "!" : "") + (i.has_thumb_vi ? "v" : "") + (i.edited ? "e" + (i.edited.count || 1) : "") + flowState(i) + (i.src_lang || "") + (i.src_lang_by || "") + (i.hard_subs ? "h" + (i.hard_sub_lang || "") + i.hard_sub_pos : "") + (i.gender || "") + (i.genre || "") + (i.completed ? "C" : "") + (i.workflow_id ? "w" + i.workflow_id : "") + (i.track_regions ? "t" + i.track_regions : "") + kdSig(i)).join(",");
  renderStats();
  if (sig !== lib.sig) {
    lib.sig = sig;
    renderFilters();
    renderLibrary();
  }
  renderJobs();
  updateSelectBar();
  if (lp.item) kdRenderPanel(lib.items.find((x) => x.id === lp.item.id) || lp.item);   // hộp xem video đang mở: bảng đăng theo dữ liệu mới
  clearTimeout(lib.pollTimer);
  if (lib.jobs.length || lib.crawls.length) lib.pollTimer = setTimeout(loadLibrary, 1500);   // đang lưu: cập nhật tiến độ
  else if (dangLive) lib.pollTimer = setTimeout(loadLibrary, 4000);                          // đang đăng: cập nhật trạng thái từng nền tảng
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

// Lọc nhanh theo trạng thái xử lý (chỉ mục Video gốc) kèm số lượng; số lượng trên tab
const STATUS_CHIPS = [["", "Tất cả"], ["todo", "Chưa xử lý"], ["active", "Đang xử lý"], ["done", "Đã xử lý xong"], ["error", "Lỗi"]];
function renderStats() {
  const ok = lib.items.filter((i) => !i.missing);
  const src = ok.filter((i) => !isProduct(i) && !isCompleted(i));
  const prod = ok.filter((i) => isProduct(i) && !isCompleted(i));
  const daDon = lib.items.filter((i) => isCompleted(i) && !i.excluded && i.archived).length;      // đã dọn file, còn hồ sơ link
  const done = lib.items.filter((i) => isCompleted(i) && !i.excluded && (lib.showCleaned || !i.archived));   // số trên tab = số video đang được liệt kê
  $("lib-show-cleaned").checked = lib.showCleaned;
  $("lib-show-cleaned-t").textContent = `Hiện video đã dọn dẹp (${daDon})`;
  $("lib-show-cleaned-wrap").hidden = !daDon;
  $("lib-count-excluded").textContent = String(lib.items.filter((i) => i.excluded).length);
  $("lib-count-source").textContent = String(src.length);
  $("lib-count-product").textContent = String(prod.length);
  $("lib-count-completed").textContent = String(done.length);
  const box = $("lib-stats");
  box.hidden = lib.tab !== "source" || lib.srcView === "series" || !src.length;
  box.textContent = "";
  const cur = $("lib-status").value;
  for (const [value, label] of STATUS_CHIPS) {
    const n = value ? src.filter((i) => STATUS_FILTERS[value].includes(flowState(i))).length : src.length;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "lib-chip";
    b.setAttribute("aria-pressed", String(cur === value));
    if (value === "error" && n) b.dataset.tone = "err";
    b.append(label + " ", Object.assign(document.createElement("b"), { textContent: String(n) }));
    b.addEventListener("click", () => {
      $("lib-status").value = value;
      renderStats();
      renderLibrary();
    });
    box.appendChild(b);
  }
}

// Số bộ lọc nền tảng/kênh/sắp xếp đang bật, hiện cạnh mục "Lọc theo nền tảng, kênh và sắp xếp"
function renderMoreCount() {
  const n = ["lib-platform", "lib-channel", "lib-sort"].filter((id) => $(id).value).length;
  $("lib-more-n").textContent = n ? String(n) : "";
}

function setTab(tab) {
  lib.tab = tab;
  try { localStorage.setItem("clipnest-lib-tab", tab); } catch {}
  for (const b of document.querySelectorAll(".lib-tab")) b.setAttribute("aria-selected", String(b.dataset.tab === tab));
  const series = tab === "source" && lib.srcView === "series";
  const files = tab === "files" || series || tab === "logo";             // các màn hình có bảng riêng thay cho lưới video
  $("lib-files").hidden = tab !== "files";
  $("lib-series").hidden = !series;
  $("lib-logo").hidden = tab !== "logo";
  $("lib-srcview").hidden = tab !== "source";          // nút chuyển Tất cả video | Danh sách phát chỉ có ở tab Video gốc
  const r = document.querySelector(`input[name="lib-srcview"][value="${lib.srcView}"]`);
  if (r) r.checked = true;
  if (tab === "files" && typeof libCleanLoad === "function") libCleanLoad();      // gợi ý dọn video gốc (pages/library/cleanup.js)
  if (series && typeof libSeriesLoad === "function") libSeriesLoad();             // danh sách phát theo kênh (pages/library/series.js)
  if (tab === "logo" && typeof libLogoLoad === "function") libLogoLoad();        // thư viện logo (pages/library/logo.js)
  for (const id of ["lib-toolbar", "lib-more", "lib-summary", "lib-jobs", "lib-empty", "lib-grid", "lib-folder", "lib-tab-note"]) $(id).style.display = files ? "none" : "";
  if (files) $("lib-select-bar").hidden = true;
  $("lib-studio").hidden = tab !== "product";  // chỉ hiện panel Studio khi ở tab Thành phẩm
  $("lib-completed-bar").hidden = tab !== "completed";
  if (tab === "completed" && typeof libCompletedLoad === "function") libCompletedLoad();      // nút dọn dẹp Hoàn thành (pages/library/cleanup.js)
  if (tab !== "source") $("lib-status").value = "";   // trạng thái xử lý chỉ áp cho video gốc
  renderStats();
  $("lib-tab-note").textContent = tab === "product"
    ? "Kết quả cuối của các quy trình (video đã lồng tiếng, chỉnh sửa) và video đã chia/nối. Không bị quy trình nào lấy xử lý lại."
    : tab === "completed"
    ? "Video đã chuyển sang Hoàn thành (thành phẩm và video gốc đã xử lý xong). Dọn dẹp xoá thành phẩm và mọi dữ liệu, chỉ giữ link để quét kênh sau không tải lại. Dùng menu ⋯ \"Chuyển lại\" nếu muốn xử lý thêm."
    : tab === "excluded"
    ? "Video bạn đã loại bỏ: không xử lý, file nặng đã xoá, chỉ giữ link nên quy trình theo lịch và quét kênh KHÔNG lưu lại. Muốn lưu lại thì bấm Khôi phục (video sẽ được lưu ở lần quét hoặc lần lưu link kế tiếp)."
    : "Video tải từ nền tảng về, là nguồn để dịch, lồng tiếng hoặc xử lý. Nhãn trên mỗi video cho biết đã qua quy trình chưa.";
  if (!files) {
    lib.sig = "";
    renderFilters();
    renderLibrary();
    updateSelectBar();
  }
}

