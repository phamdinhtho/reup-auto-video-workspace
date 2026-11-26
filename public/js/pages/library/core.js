/* Trang Kho: file video thật đã lưu trong thư mục trên máy chạy ClipNest (xem backend/kho_video/services/kho.py).
   PHÂN TRANG (20/11/2026): server lọc, đếm, sắp xếp bằng SQL (GET /api/library?tab=..., kho_video/services/trang_kho.py) và trả từng trang
   LIB_PAGE video; `lib.items` chỉ là các trang đã tải của tab và bộ lọc đang chọn, `lib.page` giữ số liệu của cả tab (số trên tab, nút lọc
   trạng thái, danh sách nền tảng/kênh, tổng từng nhóm). Mục đã từng thấy nằm ở `lib.known` để các thao tác theo mã (chọn nhiều qua nhiều
   trang, mở trình phát) không cần cả Kho; mục chưa thấy thì `libGetItem` hỏi GET /api/library/{id}. */

const LIB_PAGE = 60;            // số video mỗi trang (server cho tới 500)
const LIB_PAGE_MAX = 500;
const lib = { items: [], jobs: [], crawls: [], dir: "", pollTimer: null, sig: "", selected: new Set(), tab: "source",
  page: null, known: new Map(), seq: 0, busy: null, studioPicked: false };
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
const libBangRieng = () => isPanelView() || lib.tab === "logo" || lib.tab === "links";     // tab Logo, Link đã lưu: không có lưới video nên chỉ đọc số liệu

// Thành phẩm: kết quả cuối của quy trình theo lịch và video đã chia/nối (nhóm AutoReup); còn lại là video gốc tải từ nền tảng
const isProduct = (i) => !!i.product || PRODUCT_PLATFORMS.includes(i.platform);
// Đã chuyển sang Hoàn thành: thành phẩm có dấu; video gốc có dấu riêng, hoặc có thành phẩm và MỌI thành phẩm đều có dấu. Phần sau cần cả Kho
// nên SERVER tính và gửi `completed_unit` (trang_kho.py); mục lấy theo mã (GET /api/library/{id}) không có trường này thì chỉ xét dấu riêng.
const isCompleted = (i) => !!i.completed || !!i.completed_unit;
const completedReset = () => {};     // giữ tên cho mã cũ: Hoàn thành nay do server tính
const flowState = (i) => (i.flow && i.flow.status) || (i.split_into && i.split_into.length ? "split" : "none");     // "split": video gốc đã chia thành các phần (không còn là nguồn xử lý)
// Server đã lọc theo tab và bộ lọc: danh sách đang hiện chính là các trang đã tải (giữ tên cũ cho player.js, select.js)
const visibleItems = () => lib.items;
const libItem = (id) => lib.known.get(id) || null;
const PROCESS_MAX = 50;   // số video tối đa mỗi lần chuyển sang Quy trình
const libEmpty = $("lib-empty");

// Một mục theo mã: đã thấy thì dùng luôn, chưa thấy (trang khác, tab khác) hoặc cần bản mới thì hỏi server. Trả null nếu không còn.
async function libGetItem(id, moi = false) {
  if (!moi && lib.known.has(id)) return lib.known.get(id);
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(id)}`);
    if (!res.ok) return moi ? lib.known.get(id) || null : null;
    const it = await res.json();
    lib.known.set(id, { ...(lib.known.get(id) || {}), ...it });
    return lib.known.get(id);
  } catch {
    return lib.known.get(id) || null;
  }
}

// Tham số GET /api/library cho tab và bộ lọc đang chọn (màn hình bảng riêng: chỉ cần số liệu nên hỏi tab Video gốc, 1 video)
function libQuery(offset, limit) {
  const tab = ["source", "product", "completed", "excluded"].includes(lib.tab) && !libBangRieng() ? lib.tab : "source";
  const p = new URLSearchParams({ tab, offset: String(offset), limit: String(limit), cleaned: lib.showCleaned ? "true" : "false" });
  if (!libBangRieng()) {
    const q = $("lib-q").value.trim();
    if (q) p.set("q", q.slice(0, 200));
    for (const [k, id] of [["platform", "lib-platform"], ["channel", "lib-channel"], ["sort", "lib-sort"]]) if ($(id).value) p.set(k, $(id).value);
    if (tab === "source" && $("lib-status").value) p.set("status", $("lib-status").value);
  }
  return p;
}

// Đọc Kho từ server. opts.more: tải trang kế tiếp (opts.all: tải nốt mọi video còn lại của bộ lọc, tối đa LIB_PAGE_MAX);
// opts.keep: làm mới mà giữ số video đang hiện (thăm dò khi đang lưu/đăng, sau một thao tác). Lần đọc cũ về sau lần mới thì bỏ.
function loadLibrary(opts = {}) {
  const p = libLoad(opts);
  lib.busy = p;
  return p;
}
async function libLoad(opts) {
  const seq = ++lib.seq;
  const panel = libBangRieng();
  const da = lib.items.length;
  let offset = 0, limit = LIB_PAGE;
  if (panel) limit = 1;
  else if (opts.more) {
    offset = da;
    const conLai = Math.max(((lib.page && lib.page.total) || 0) - da, 1);
    limit = opts.all ? Math.min(conLai, LIB_PAGE_MAX) : LIB_PAGE;
  } else if (opts.keep) limit = Math.min(Math.max(da, LIB_PAGE), LIB_PAGE_MAX);
  const sent = { platform: $("lib-platform").value, channel: $("lib-channel").value };
  let d;
  try {
    const res = await fetch(`/api/library?${libQuery(offset, limit)}`);
    d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error();
  } catch {
    if (seq === lib.seq) $("lib-summary").textContent = "Không đọc được kho, thử tải lại trang.";
    return;
  }
  if (seq !== lib.seq) return;                      // đã đổi tab/bộ lọc giữa chừng: kết quả này cũ
  $("lib-off").style.display = d.enabled ? "none" : "block";
  $("lib-body").style.display = d.enabled ? "" : "none";
  const moi = d.items || [];
  for (const i of moi) lib.known.set(i.id, i);
  if (panel) lib.items = [];
  else if (opts.more) {
    const co = new Set(lib.items.map((i) => i.id));
    lib.items = [...lib.items, ...moi.filter((i) => !co.has(i.id))];
  } else lib.items = moi;
  lib.page = d;
  lib.jobs = d.jobs || [];
  lib.crawls = d.crawls || [];
  lib.dir = d.dir || "";
  for (const i of moi) if (i.missing) lib.selected.delete(i.id);   // mục mất file thì bỏ chọn (mục ở trang khác giữ nguyên lựa chọn)
  const dangLive = await kdSync();   // việc đăng bằng trình duyệt (dang-bai.js): chỉ hỏi server khi có thành phẩm đăng chưa đủ
  if (seq !== lib.seq) return;
  // Chỉ dựng lại danh sách khi nội dung đổi (đang lưu thì thăm dò liên tục, tránh nhấp nháy)
  const sig = JSON.stringify([d.total, d.tab_total, d.counts, d.status_counts, d.platforms, d.channels]) + lib.items.map((i) => i.id + (i.missing ? "!" : "") + (i.has_thumb_vi ? "v" : "") + (i.edited ? "e" + (i.edited.count || 1) : "") + flowState(i) + (i.src_lang || "") + (i.src_lang_by || "") + (i.hard_subs ? "h" + (i.hard_sub_lang || "") + i.hard_sub_pos : "") + (i.gender || "") + (i.genre || "") + (i.completed ? "C" : "") + (i.completed_unit ? "U" : "") + (i.workflow_id ? "w" + i.workflow_id : "") + (i.track_regions ? "t" + i.track_regions : "") + kdSig(i)).join(",");
  renderStats();
  if (sig !== lib.sig) {
    lib.sig = sig;
    renderFilters();
    renderLibrary();
  }
  renderJobs();
  updateSelectBar();
  if (lp.item) kdRenderPanel(libItem(lp.item.id) || lp.item);   // hộp xem video đang mở: bảng đăng theo dữ liệu mới
  clearTimeout(lib.pollTimer);
  if (lib.jobs.length || lib.crawls.length) lib.pollTimer = setTimeout(() => loadLibrary({ keep: true }), 1500);   // đang lưu: cập nhật tiến độ
  else if (dangLive) lib.pollTimer = setTimeout(() => loadLibrary({ keep: true }), 4000);                          // đang đăng: cập nhật trạng thái từng nền tảng
  // Nền tảng / kênh đã gửi đi không còn trong tab này (vừa đổi tab): ô chọn đã tự về "Tất cả", đọc lại cho khớp
  if (!panel && (sent.platform !== $("lib-platform").value || sent.channel !== $("lib-channel").value)) return libLoad({});
}

// Đổi tab, bộ lọc, ô tìm, cách sắp xếp: đọc lại từ trang đầu
function libReload() {
  lib.sig = "";
  return loadLibrary();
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

// Bộ lọc nền tảng và kênh: server gửi danh sách của cả tab (kênh theo nền tảng đang chọn)
function renderFilters() {
  const pg = lib.page || {};
  fillSelect($("lib-platform"), pg.platforms || [], "Tất cả nền tảng");
  fillSelect($("lib-channel"), pg.channels || [], "Tất cả kênh");
}

// Lọc nhanh theo trạng thái xử lý (chỉ mục Video gốc) kèm số lượng; số lượng trên tab. Mọi số do server đếm trên cả Kho (không tính
// video đã dọn file), không phải trên các trang đã tải.
const STATUS_CHIPS = [["", "Tất cả"], ["todo", "Chưa xử lý"], ["active", "Đang xử lý"], ["done", "Đã xử lý xong"], ["error", "Lỗi"]];
// Băng cảnh báo ổ chứa Kho sắp đầy (26/11/2026): tải và dựng video cần chỗ trống; chỉ ra cách lấy lại dung lượng mà không mất link
const LIB_DISK_CANH_BAO = 10 * 1024 ** 3;
function libDisk() {
  const box = $("lib-disk");
  const free = (lib.page || {}).o_trong;
  box.hidden = !(typeof free === "number" && free < LIB_DISK_CANH_BAO);
  if (box.hidden) return;
  box.textContent = "";
  box.dataset.level = free < 3 * 1024 ** 3 ? "err" : "warn";
  const t = document.createElement("span");
  t.textContent = `Ổ chứa Kho chỉ còn ${fmtBytes(free)} trống: tải và dựng video có thể hỏng giữa chừng. Xoá file của video đã xử lý xong mà vẫn giữ link (quét kênh sau không tải lại).`;
  const b = document.createElement("button");
  b.type = "button";
  b.className = "btn small";
  b.textContent = "Mở Link đã lưu";
  b.addEventListener("click", () => setTab("links"));
  box.append(iconEl("ui-alert"), t, b);
}

function renderStats() {
  libDisk();
  const pg = lib.page || {};
  const c = pg.counts || {};
  const st = pg.status_counts || {};
  const daDon = c.cleaned || 0;                     // Hoàn thành đã dọn file, còn hồ sơ link
  $("lib-show-cleaned").checked = lib.showCleaned;
  $("lib-show-cleaned-t").textContent = `Hiện video đã dọn dẹp (${daDon})`;
  $("lib-show-cleaned-wrap").hidden = !daDon;
  $("lib-count-excluded").textContent = String(c.excluded || 0);
  $("lib-count-source").textContent = String(c.source || 0);
  $("lib-count-product").textContent = String(c.product || 0);
  $("lib-count-completed").textContent = String(c.completed || 0);   // số trên tab = số video đang được liệt kê (theo "Hiện video đã dọn dẹp")
  const box = $("lib-stats");
  box.hidden = lib.tab !== "source" || lib.srcView === "series" || !c.source;
  box.textContent = "";
  const cur = $("lib-status").value;
  for (const [value, label] of STATUS_CHIPS) {
    const n = st[value] || 0;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "lib-chip";
    b.setAttribute("aria-pressed", String(cur === value));
    if (value === "error" && n) b.dataset.tone = "err";
    b.append(label + " ", Object.assign(document.createElement("b"), { textContent: String(n) }));
    b.addEventListener("click", () => {
      $("lib-status").value = value;
      renderStats();
      libReload();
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
  const files = tab === "files" || series || tab === "logo" || tab === "links";             // các màn hình có bảng riêng thay cho lưới video
  $("lib-files").hidden = tab !== "files";
  $("lib-series").hidden = !series;
  $("lib-logo").hidden = tab !== "logo";
  $("lib-links").hidden = tab !== "links";
  $("lib-srcview").hidden = tab !== "source";          // nút chuyển Tất cả video | Danh sách phát chỉ có ở tab Video gốc
  const r = document.querySelector(`input[name="lib-srcview"][value="${lib.srcView}"]`);
  if (r) r.checked = true;
  if (tab === "files" && typeof libCleanLoad === "function") libCleanLoad();      // gợi ý dọn video gốc (pages/library/cleanup.js)
  if (tab === "files" && typeof loadDataUsage === "function") loadDataUsage();    // dung lượng file AutoReup đã tạo: duyệt cả thư mục, chỉ hỏi khi mở tab này (features/data-files.js)
  if (tab === "product" && !lib.studioPicked && typeof loadStudioPick === "function") { lib.studioPicked = true; loadStudioPick(); }   // ô chọn page Studio: hỏi Studio mất ~2 giây khi nó không chạy
  if (series && typeof libSeriesLoad === "function") libSeriesLoad();             // danh sách phát theo kênh (pages/library/series.js)
  if (tab === "logo" && typeof libLogoLoad === "function") libLogoLoad();        // thư viện logo (pages/library/logo.js)
  if (tab === "links" && typeof libLinksLoad === "function") libLinksLoad();     // link đã lưu, xoá file giữ link (pages/library/links.js)
  for (const id of ["lib-toolbar", "lib-more", "lib-summary", "lib-jobs", "lib-empty", "lib-grid", "lib-folder", "lib-tab-note", "lib-more-wrap"]) $(id).style.display = files ? "none" : "";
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
  if (!files) {                                     // dọn lưới cũ ngay để không thấy video của tab trước trong lúc chờ server
    lib.items = [];
    lib.sig = "";
    $("lib-grid").textContent = "";
    $("lib-more-wrap").hidden = true;
    updateSelectBar();
  }
  return loadLibrary();                             // màn hình bảng riêng vẫn đọc để có số trên tab và việc đang lưu
}

