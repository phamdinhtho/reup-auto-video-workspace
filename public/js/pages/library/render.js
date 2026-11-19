// Trang Kho: danh sách tác vụ đang lưu (renderJobs), nhóm nền tảng/kênh và thẻ video (renderLibrary, buildCard).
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

// "1280×720 (720p) · 30 fps": kích thước thật của file; "p" tính theo cạnh ngắn nên video dọc 1080×1920 vẫn là 1080p
function resolutionText(i) {
  const fps = i.fps ? `${i.fps} fps` : "";
  if (i.width && i.height) return [`${i.width}×${i.height} (${Math.min(i.width, i.height)}p)`, fps].filter(Boolean).join(" · ");
  return qualityLabel(i.height, i.fps);
}

function itemMeta(i) {
  const bits = [resolutionText(i), i.split ? "hình + tiếng riêng" : "", fmtBytes(i.size), isProduct(i) ? "" : srcLangText(i)];
  if (i.added_at) bits.push(new Date(i.added_at).toLocaleDateString("vi-VN"));
  return bits.filter(Boolean).join(" · ");
}

// Sắp xếp trong từng kênh theo ô #lib-sort (mặc định giữ thứ tự server trả về)
const SORT_STATUS = { running: 0, error: 1, paused: 2, none: 3, done: 4 };
const SORTERS = {
  added: (a, b) => String(b.added_at || "").localeCompare(String(a.added_at || "")),
  title: (a, b) => byName(a.title || "", b.title || ""),
  duration: (a, b) => (b.duration || 0) - (a.duration || 0),
  size: (a, b) => (b.size || 0) - (a.size || 0),
  status: (a, b) => (SORT_STATUS[flowState(a)] ?? 9) - (SORT_STATUS[flowState(b)] ?? 9),
};
function sortItems(list) {
  const fn = SORTERS[$("lib-sort").value];
  return fn ? [...list].sort(fn) : list;
}

// Nhóm đang thu gọn (nhớ qua các lần dựng lại danh sách)
const libClosed = new Set();

function summaryOf(items) {
  const bytes = items.reduce((n, i) => n + (i.size || 0), 0);
  return `${items.length} video · ${fmtBytes(bytes)}`;
}

// Ô tick ở tiêu đề nhóm (nền tảng hoặc kênh/nhóm "Thành phẩm: <quy trình>"): chọn hoặc bỏ chọn mọi video có ô chọn trong nhóm; trạng thái nửa chọn do `libSyncSelection` (select.js) cập nhật
function groupSelect(list, ten) {
  const ids = list.filter((i) => !i.missing).map((i) => i.id);
  if (!ids.length) return null;
  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.className = "lib-gsel";
  cb._ids = ids;
  cb.checked = ids.every((id) => lib.selected.has(id));
  cb.setAttribute("aria-label", `Chọn cả nhóm ${ten}`);
  cb.title = `Chọn hoặc bỏ chọn cả nhóm "${ten}" (${ids.length} video)`;
  cb.addEventListener("click", (e) => e.stopPropagation());           // bấm ô tick không làm gập/mở nhóm
  cb.addEventListener("change", () => {
    for (const id of ids) cb.checked ? lib.selected.add(id) : lib.selected.delete(id);
    updateSelectBar();
  });
  return cb;
}

function groupDetails(key, className, platform) {
  const d = document.createElement("details");
  d.className = className;
  d.open = !libClosed.has(key);
  if (platform) d.dataset.platform = platform.toLowerCase();
  d.addEventListener("toggle", () => { if (d.open) libClosed.delete(key); else libClosed.add(key); });
  return d;
}

// Tổng số video và dung lượng từng nhóm do server đếm trên KẾT QUẢ ĐÃ LỌC (không chỉ các trang đã tải): "nền tảng\0kênh" -> {n, bytes}
function libGroupTotals() {
  const m = new Map();
  for (const g of (lib.page && lib.page.groups) || []) m.set(`${g.platform}\u0000${g.channel}`, g);
  return m;
}
function groupSummary(loaded, n, bytes) {
  return `${n} video · ${fmtBytes(bytes)}${loaded < n ? ` · đang hiện ${loaded}` : ""}`;
}

function renderLibrary() {
  if (libBangRieng()) {                             // màn hình bảng riêng (Dọn dẹp, Danh sách phát, Logo): không có lưới video
    $("lib-summary").textContent = "";
    $("lib-grid").textContent = "";
    $("lib-more-wrap").hidden = true;
    return;
  }
  const pg = lib.page || {};
  const tabN = pg.tab_total || 0;
  const locN = pg.total || 0;
  const items = visibleItems();
  $("lib-summary").textContent = tabN
    ? `${tabN} video · ${fmtBytes(pg.tab_bytes || 0)}${locN !== tabN ? ` · khớp bộ lọc ${locN}` : ""}${items.length < locN ? ` · đang hiện ${items.length}` : ""}.`
    : "";
  $("lib-folder").textContent = lib.dir
    ? `Thư mục lưu: ${lib.dir}/<Nền tảng>/<Kênh>/<tiêu đề>.mp4 (đổi gốc bằng biến môi trường LIBRARY_DIR). Xoá ở đây là xoá file thật; mục "File AutoReup đã tạo" bên dưới không đụng tới kho.`
    : "";
  const root = $("lib-grid");
  root.textContent = "";
  libEmpty.style.display = items.length || lib.jobs.length || lib.crawls.length ? "none" : "block";
  libEmpty.textContent = tabN ? "Không có video nào khớp bộ lọc."
    : lib.tab === "product" ? "Chưa có thành phẩm. Chạy một quy trình ở tab Lịch (hoặc chia/nối video) để có thành phẩm ở đây."
    : lib.tab === "excluded" ? "Chưa loại bỏ video nào. Ở tab Video gốc, mở menu ⋯ trên thẻ video và chọn \"Loại bỏ\" (hoặc chọn nhiều video rồi bấm Loại bỏ) cho video bạn không muốn xử lý."
    : lib.tab === "completed" ? (!lib.showCleaned && (pg.counts || {}).cleaned
      ? "Các video Hoàn thành đều đã dọn dẹp nên đang được ẩn. Bật \"Hiện video đã dọn dẹp\" ở trên để xem lại danh sách (còn link, không còn file)."
      : "Chưa có video nào được đánh dấu Hoàn thành. Vào tab Thành phẩm, mở menu ⋯ trên thẻ video và chọn \"Đánh dấu hoàn thành\".")
    : 'Kho còn trống. Bấm "Thêm video bằng link" ở trên, hoặc "Lưu vào kho" ở tab Kênh đã lưu hoặc Tải video.';
  // Còn video chưa tải của bộ lọc này: nút Xem thêm (tự bấm khi cuộn tới, xem main.js)
  const con = Math.max(locN - items.length, 0);
  $("lib-more-wrap").hidden = !pg.has_more || !con || libBangRieng();
  setBtnText($("lib-load-more"), `Xem thêm ${Math.min(con, LIB_PAGE)} video (còn ${con})`);
  if (!tabN && lib.tab === "source" && !lib.jobs.length) {   // kho trống: dẫn thẳng tới việc cần làm
    libEmpty.append(" ");
    const go = document.createElement("button");
    go.type = "button";
    go.className = "linkbtn";
    go.textContent = "Thêm video bằng link";
    go.addEventListener("click", () => { const t = $("lib-add-toggle"); if (!$("lib-add").open) t.click(); $("lib-urls").focus(); });
    libEmpty.appendChild(go);
  }

  const groups = new Map();   // nền tảng -> (kênh -> video)
  for (const i of items) {
    const p = platformOf(i);
    if (!groups.has(p)) groups.set(p, new Map());
    const chans = groups.get(p);
    const c = channelOf(i);
    if (!chans.has(c)) chans.set(c, []);
    chans.get(c).push(i);
  }
  const tong = libGroupTotals();
  for (const p of [...groups.keys()].sort(byName)) {
    const chans = groups.get(p);
    const platformItems = [...chans.values()].flat();
    const nhomP = [...tong.values()].filter((g) => g.platform === p);      // mọi kênh của nền tảng trong kết quả đã lọc (kể cả kênh chưa tải tới)
    const pd = groupDetails("p:" + p, "lib-plat", p);
    const ps = document.createElement("summary");
    const pcb = groupSelect(platformItems, p);
    if (pcb) ps.appendChild(pcb);
    const logo = logoEl(p);
    if (logo) ps.appendChild(logo);
    const pn = document.createElement("b");
    pn.textContent = p;
    const pc = document.createElement("span");
    pc.className = "count";
    pc.textContent = nhomP.length
      ? `${nhomP.length} kênh · ${groupSummary(platformItems.length, nhomP.reduce((s, g) => s + g.n, 0), nhomP.reduce((s, g) => s + g.bytes, 0))}`
      : `${chans.size} kênh · ${summaryOf(platformItems)}`;
    ps.append(pn, pc);
    pd.appendChild(ps);

    for (const c of [...chans.keys()].sort(byName)) {
      const list = chans.get(c);
      const cd = groupDetails(`c:${p}/${c}`, "lib-chan");
      const cs = document.createElement("summary");
      const ccb = groupSelect(list, c);
      if (ccb) cs.appendChild(ccb);
      const cn = document.createElement("b");
      cn.textContent = c;
      const cc = document.createElement("span");
      cc.className = "count";
      const g = tong.get(`${p}\u0000${c}`);
      cc.textContent = g ? groupSummary(list.length, g.n, g.bytes) : summaryOf(list);
      cs.append(cn, cc);
      cd.appendChild(cs);
      const grid = document.createElement("div");
      grid.className = "grid";
      for (const i of sortItems(list)) grid.appendChild(buildCard(i));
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
  m.textContent = i.excluded ? "Đã loại bỏ: file đã xoá, lịch và quét kênh sẽ không lưu lại video này"
    : i.archived ? "Đã dọn file gốc để lấy lại dung lượng (còn hồ sơ, quét kênh sau không tải lại)"
    : i.missing ? "File không còn trong thư mục kho" : itemMeta(i);
  if (i.missing) m.classList.add("lib-missing");
  info.append(t, m);
  const st = flowState(i);
  let tag;
  if (i.excluded) {
    tag = stateBadge("none", "Đã loại bỏ", "lib-flow");
    tag.title = i.excluded_at ? `Loại bỏ lúc ${new Date(i.excluded_at).toLocaleString("vi-VN")}` : "Đã loại bỏ";
  } else if (isCompleted(i)) {
    tag = stateBadge("done", "Hoàn thành", "lib-flow");
    tag.querySelector("svg use").setAttribute("href", "img/icons.svg?v=4#ui-check");
    tag.title = i.completed_at ? `Hoàn thành lúc ${new Date(i.completed_at).toLocaleString("vi-VN")}` : "Hoàn thành";
  } else if (isProduct(i)) {
    tag = stateBadge("done", i.product ? "Thành phẩm" : "Đã chia/nối", "lib-flow");
    if (i.product) tag.querySelector("svg use").setAttribute("href", "img/icons.svg?v=4#ui-package");
  } else if (st === "split") {   // video gốc đã chia thành các phần: nhãn bấm để chỉ hiện các phần, tooltip liệt kê trạng thái từng phần
    tag = stateBadge("done", `Đã chia ${i.split_into.length} phần`, "lib-flow");
    tag.style.cursor = "pointer";
    const TEN_TT = { none: "chưa xử lý", running: "đang xử lý", paused: "tạm dừng", done: "xong", error: "lỗi" };
    // Trạng thái từng phần do server gửi kèm (`split_parts`): các phần có thể nằm ở trang chưa tải
    tag.title = "Bấm để chỉ hiện các phần của video này.\n" + (i.split_parts || []).filter((x) => x.part_of).sort((a, b) => a.part_of.so_phan - b.part_of.so_phan)
      .map((x) => `Phần ${x.part_of.so_phan}/${x.part_of.tong}: ${TEN_TT[x.flow || "none"] || x.flow}${x.missing ? " (mất file)" : ""}`).join("\n");
    tag.addEventListener("click", (e) => { e.stopPropagation(); $("lib-q").value = i.title || ""; libReload(); });
  } else {
    tag = stateBadge(st, { none: "Chưa xử lý", running: "Đang xử lý", paused: "Tạm dừng", done: "Đã xử lý", error: "Lỗi" }[st], "lib-flow");
    if (i.flow && i.flow.by) tag.title = `Quy trình: ${i.flow.by}`;
    if (st === "error" && i.flow.error) tag.title = i.flow.error;
  }
  info.appendChild(tag);
  if (i.track_regions && !i.excluded) {   // đã lưu vùng che theo vật thể (tab Chỉnh sửa): chỉnh sửa tự động của quy trình sẽ che chúng khi chạy video này
    const tr = document.createElement("span");
    tr.className = "flow-badge";
    tr.dataset.state = "none";
    tr.textContent = `Che ${i.track_regions} vùng theo vật thể`;
    tr.title = "Vùng che theo vật thể lưu riêng cho video này (tab Chỉnh sửa). Chỉnh sửa tự động của quy trình sẽ che chúng khi chạy video này.";
    info.appendChild(tr);
  }
  const pub = studioBadge(i);
  if (pub && !isCompleted(i)) info.appendChild(pub);  // đã hoàn thành thì không hiện badge Studio
  // Video dài đã chia (backend/dung_video/services/chia_video_dai.py): PHẦN k/n hiện nhãn riêng; video gốc đã chia hiện "Đã chia N phần" (bấm để lọc ra các phần), tooltip liệt kê trạng thái từng phần
  if (i.part_of) {
    const pb = document.createElement("span");
    pb.className = "flow-badge";
    pb.dataset.state = "none";
    pb.textContent = `Phần ${i.part_of.so_phan}/${i.part_of.tong}`;
    const CACH = { im_lang: "cắt đúng chỗ lặng", gan_im_lang: "cắt gần chỗ lặng", khung_khoa: "không tìm thấy chỗ lặng nên cắt tại khung hình khoá gần nhất (có thể giữa câu)", chia_deu: "cắt đúng điểm chia đều (không dò được chỗ lặng)" };
    pb.title = `Một phần của video dài đã chia: từ ${formatDuration(i.part_of.tu)} đến ${formatDuration(i.part_of.den)} của video gốc` + (i.part_of.cach_cat ? `. Điểm bắt đầu: ${CACH[i.part_of.cach_cat] || i.part_of.cach_cat}` : "");
    info.appendChild(pb);
  }
  if (i.edited) {   // đã xuất từ trang Chỉnh sửa: dấu + định dạng; mở lại sẽ hiện thông số lần xuất gần nhất
    const fmt = { original: "giữ khung hình", youtube: "YouTube 16:9", reels: "Reels 9:16", square: "vuông 1:1" }[i.edited.format] || i.edited.format;
    const tag2 = document.createElement("span");
    tag2.className = "flow-badge";
    tag2.dataset.state = "done";
    tag2.textContent = `Đã chỉnh sửa · ${fmt}`;
    tag2.title = `Xuất ${i.edited.count || 1} lần, gần nhất ${i.edited.at ? new Date(i.edited.at).toLocaleString("vi-VN") : ""}`;
    info.appendChild(tag2);
  }
  card.append(tb, info);
  card.addEventListener("click", () => {
    if (!i.excluded) return openPlayer(i);
    if (i.url) window.open(i.url, "_blank", "noopener");       // video đã loại bỏ không còn file để phát: mở link gốc để nhận ra video
  });
  wrap.appendChild(card);
  if (!i.missing) {   // ô chọn để xử lý hàng loạt ở tab Quy trình
    const c = document.createElement("input");
    c.type = "checkbox";
    c.className = "vsel";
    c.dataset.id = i.id;
    c.setAttribute("aria-label", "Chọn video này");
    c.checked = lib.selected.has(i.id);
    c.addEventListener("change", () => {
      if (c.checked) lib.selected.add(i.id);
      else lib.selected.delete(i.id);
      updateSelectBar();
    });
    wrap.appendChild(c);
  }

  // Nút chính: Chỉnh sửa (việc hay làm nhất). Các việc còn lại gom trong menu "⋯"; bấm thẻ để mở hộp xem video.
  const act = document.createElement("div");
  act.className = "vact";
  const menu = document.createElement("details");
  menu.className = "vmenu";
  const mSum = document.createElement("summary");
  mSum.textContent = "⋯";
  mSum.title = "Thêm thao tác";
  mSum.setAttribute("aria-label", "Thêm thao tác");
  const mList = document.createElement("div");
  mList.className = "vmenu-list";
  const addItem = (icon, text, title, fn, danger) => {
    const b = iconButton(icon, text, "vmenu-item" + (danger ? " danger" : ""));
    if (title) b.title = title;
    b.addEventListener("click", () => { menu.open = false; fn(); });
    mList.appendChild(b);
  };
  if (i.excluded) {   // video đã loại bỏ chỉ có hai việc: khôi phục (cho phép lưu lại) và mở link gốc
    addItem("ui-refresh", "Khôi phục", "Bỏ khỏi mục Loại bỏ: lịch / quét kênh / lưu link có thể lưu lại video này ở lần kế tiếp (file đã xoá nên không có gì để phục hồi tại chỗ)",
      () => restoreExcluded([i.id]));
    if (i.url) addItem("ui-link", "Mở link gốc", "", () => window.open(i.url, "_blank", "noopener"));
    menu.append(mSum, mList);
    act.appendChild(menu);
    wrap.appendChild(act);
    return wrap;
  }
  if (!i.missing) {   // mở trang Chỉnh sửa với video này (cắt, đổi khung YouTube/Reels, xoá chữ, phụ đề...)
    const editBtn = iconButton("ui-scissors", i.edited ? "Sửa lại" : "Chỉnh sửa", "btn secondary small");
    editBtn.title = i.edited ? "Mở trang Chỉnh sửa với thông số của lần xuất trước" : "Mở trang Chỉnh sửa với video này";
    editBtn.addEventListener("click", () => { location.href = `edit.html?lib=${encodeURIComponent(i.id)}`; });
    act.appendChild(editBtn);
    // Kết quả của video này ở tab Quy trình (thành phẩm thì theo video gốc của nó); tác vụ hết hạn thì trang Quy trình báo
    const origin = i.product && i.source_id ? (i.source || libItem(i.source_id)) : i;     // `source` = {flow, missing} của video gốc, server gửi kèm thành phẩm
    const flow = origin && origin.flow;
    if (flow && flow.job_id) {
      const label = flow.status === "running" ? "Theo dõi ở Quy trình" : flow.status === "done" ? "Xem kết quả ở Quy trình" : "Mở ở Quy trình";
      const viewBtn = iconButton("ui-eye", label, "btn secondary small vact-icon");
      viewBtn.title = label;
      viewBtn.addEventListener("click", () => { location.href = `flow.html?job=${encodeURIComponent(flow.job_id)}`; });
      act.appendChild(viewBtn);
    }
    addItem("ui-download", i.split ? "Tải hình" : "Tải về", "", () => downloadItem(i));
    if (i.split) addItem("ui-volume", "Tải tiếng", "", () => downloadItem(i, true));   // lưu tách riêng: thêm file tiếng
  }
  if (isProduct(i)) {   // thành phẩm: nút Xoá hiện sẵn (không phải tìm trong menu ⋯), vì chạy lại hay thử nhiều lần dễ để lại bản không dùng nữa
    const delBtn = iconButton("ui-trash", "Xoá thành phẩm", "btn secondary small vact-icon vact-danger");
    delBtn.title = "Xoá thành phẩm này khỏi Kho (xoá file, không khôi phục được; video gốc giữ nguyên)";
    delBtn.addEventListener("click", () => deleteItem(i));
    act.appendChild(delBtn);
  }
  const dangWeb = !!(i.publish && i.publish.via === "browser");          // đã/đang đăng bằng trình duyệt: nút Studio không áp dụng
  const dangThieu = dangWeb ? kdStates(i).filter(kdCanXuLy).map((s) => s.ten) : [];   // nơi lỗi, chưa đăng hoặc cần kiểm tra (dấu partial/sent cũng có)
  if (i.product && !i.missing && !i.split && !i.completed && (!i.publish || i.publish.status === "error" || dangThieu.length)) {
    addItem("ui-upload", dangWeb ? "Đăng lại bằng trình duyệt" : "Đăng bằng trình duyệt",
      dangThieu.length ? `Đăng lại lên: ${dangThieu.join(", ")}. Nơi đã đăng không bị đăng lại.` : "AutoReup tự mở trình duyệt, tải video lên kênh đã lưu và đăng công khai (nơi đăng lưu ở trang Lịch, mục Nơi đăng).",
      () => dangTrinhDuyet(i));
  }
  if (i.product && !i.missing && !i.split && !i.completed) {
    addItem("ui-eye", "Chạy thử đăng (không đăng)", "Mở trình duyệt, tải video lên và dừng trước nút đăng cuối để kiểm tra đăng nhập và các bước. Không đăng và không ghi dấu.", () => dangTrinhDuyet(i, true));
  }
  if (i.product && !i.missing && !i.split && !i.completed && !dangWeb && (!i.publish || i.publish.status === "error")) {
    addItem("ui-upload", i.publish ? "Gửi lại Studio" : "Gửi sang Studio",
      "Gửi video này sang Studio để duyệt và đăng Facebook / YouTube. Page lấy theo quy trình đã tạo ra video (mục Gửi sang Studio), không có thì theo ô Page Studio ở trên.",
      () => sendToStudio(i));
  }
  // Nút chuyển trạng thái Hoàn thành: thành phẩm (Thành phẩm <-> Hoàn thành) và video gốc đã xử lý xong (Video gốc <-> Hoàn thành)
  if (isProduct(i) ? !i.missing && !i.split : i.completed || flowState(i) === "done") {
    const tabName = isProduct(i) ? "Thành phẩm" : "Video gốc";
    if (i.completed) {
      addItem("ui-package", isProduct(i) ? "Chuyển lại thành phẩm" : "Chuyển lại video gốc",
        `Bỏ đánh dấu Hoàn thành: video xuất hiện lại ở tab ${tabName}.`,
        () => toggleCompleted(i, false));
    } else {
      addItem("ui-check", "Đánh dấu hoàn thành",
        isProduct(i) ? "Bỏ qua bước gửi sang Studio và ẩn video khỏi tab Quy trình. Vào mục Hoàn thành để chuyển lại nếu cần."
          : "Chuyển video gốc đã xử lý xong này sang tab Hoàn thành.",
        () => toggleCompleted(i, true));
    }
  }
  if (i.has_thumb) addItem("ui-wand", i.has_thumb_vi ? "Ảnh bìa Việt ✓" : "Ảnh bìa Việt", "Xem, tạo ảnh bìa mới (khung hình khác + tên) hoặc thay chữ Trung trên ảnh bìa bằng tiếng Việt", () => openThumbVi(i));   // thumbvi.js
  if (canAssignWorkflow(i)) {   // quy-trinh.js: video tải lẻ mà nguồn của quy trình không lấy được thì chuyển tay vào một quy trình
    addItem("ui-list", i.workflow_id ? "Đổi quy trình" : "Chuyển vào quy trình", "Chọn quy trình sẽ xử lý video này. Video đã có quy trình thì được cảnh báo trước khi chuyển.", () => assignWorkflow(i));
  }
  if (!i.missing && !isProduct(i) && !i.part_of && !i.archived && !(i.split_into && i.split_into.length) && (i.duration || 0) > 600) {   // chia tay thành các phần ~80 phút (đây cũng là việc quy trình tự làm khi bật "Tự chia video dài")
    addItem("ui-scissors", "Chia thành các phần (~80 phút)", "Cắt video dài thành nhiều phần bằng chép luồng (không mã hoá lại, nhanh); mỗi phần là một video gốc riêng trong Kho để xử lý và gửi Studio từng phần; file gốc được gỡ sau khi chia (giữ link)", () => chiaVideoDai(i));
  }
  if (canExclude(i)) {
    addItem("ui-archive", "Loại bỏ", "Không xử lý video này: xoá file nặng, giữ link để lịch và quét kênh không lưu lại. Khôi phục được ở tab Loại bỏ.", () => excludeItems([i.id]), true);
  }
  addItem("ui-trash", "Xoá", "Xoá video này khỏi kho", () => deleteItem(i), true);
  menu.append(mSum, mList);
  act.appendChild(menu);
  wrap.appendChild(act);
  return wrap;
}

