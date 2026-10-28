/* Lưới video dùng chung của trang Khám phá và Kênh đã lưu: một "view" = lưới + ô dịch + ghi chú. */

function formatViews(n) {
  if (n == null) return "";
  if (n >= 1e9) return (n / 1e9).toFixed(1).replace(/\.0$/, "") + " tỷ lượt xem";
  if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + " triệu lượt xem";
  if (n >= 1e3) return (n / 1e3).toFixed(1).replace(/\.0$/, "") + "K lượt xem";
  return n + " lượt xem";
}

// Ngày đăng (epoch giây) dạng 07/09/2021; không có thì để trống (YouTube không cho ngày ở danh sách kênh)
function formatPublished(ts) {
  return ts ? new Date(ts * 1000).toLocaleDateString("vi-VN") : "";
}


// Mỗi lưới video (Khám phá, Kênh đã lưu) là một "view": phần tử + các dòng đang hiển thị
function createView(gridId, checkId, noteId, emptyId, saveButtons, platform) {
  return {
    grid: $(gridId), check: checkId ? $(checkId) : null, note: $(noteId), empty: $(emptyId), saveButtons, platform,
    rows: [], selectedUrls: new Set(),   // selectedUrls: link các video đang được chọn (chỉ lưới bật `selectable`)
  };
}

function applyTitles(view) {
  const on = !!(view.check && view.check.checked);
  for (const { item, titleEl } of view.rows) {
    const vi = item.titleVi;
    titleEl.textContent = on && vi ? vi : item.title || "(Không có tiêu đề)";
    titleEl.title = on && vi ? item.title || "" : "";
  }
}

async function translateView(view) {
  if (!view.check || !view.check.checked) return applyTitles(view);
  const pending = view.rows.filter(({ item }) => item.titleVi === undefined);
  if (pending.length) {
    const prev = view.note.textContent;
    view.note.textContent = (prev ? prev + " · " : "") + "Đang dịch tiêu đề...";
    try {
      const out = await translateTexts(pending.map(({ item }) => item.title || ""));
      pending.forEach(({ item }, i) => {
        const t = out[i];
        // Đã là tiếng Việt, hoặc dịch lỗi: giữ nguyên bản gốc
        item.titleVi = t && !t.error && (t.src || "").slice(0, 2) !== "vi" ? t.text : null;
      });
    } catch {
      toast("Không dịch được tiêu đề");
    }
    view.note.textContent = prev;
  }
  applyTitles(view);
}

// Nút "Tải nhanh" trên thẻ video: lấy thông tin rồi tải thẳng file gộp sẵn hình và tiếng về trình duyệt
async function quickDownload(v, btn) {
  const label = btn.querySelector("span");
  btn.disabled = true;
  label.textContent = "Đang lấy thông tin...";
  try {
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: v.url }),
    });
    const data = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không lấy được thông tin video");
    if (!data.direct_url) {
      // YouTube tách riêng hình và tiếng: chọn tải từng phần ở trang Tải video
      toast("Video này tách riêng hình và tiếng, mở trang Tải video để chọn");
      location.href = "download.html?url=" + encodeURIComponent(v.url);
      return;
    }
    const a = document.createElement("a");
    if (data.proxy_url) {
      const slug = await makeFileName(data.title || v.title);
      a.href = `${data.proxy_url}&name=${encodeURIComponent(slug)}`;   // tải thẳng về máy với đúng tên
    } else {
      a.href = data.direct_url;                                       // PROXY_DOWNLOAD=0: mở link CDN ở tab mới
      a.target = "_blank";
      a.rel = "noopener noreferrer";
    }
    document.body.appendChild(a);
    a.click();
    a.remove();
    label.textContent = "Đã bắt đầu tải";
    setTimeout(() => { label.textContent = "Tải nhanh"; btn.disabled = false; }, 2500);
  } catch (e) {
    toast(e.message);
    label.textContent = "Tải nhanh";
    btn.disabled = false;
  }
}

// Thẻ đã có file trong kho: nhãn ở góc ảnh, nút "Lưu vào kho" đổi thành "Xem trong kho"
function markInLibrary(row, id) {
  row.libId = id;
  if (row.check && !row.check.disabled) {   // đã có trong kho thì không chọn nữa
    row.check.checked = false;
    row.check.disabled = true;
    row.check.dispatchEvent(new Event("change"));
  }
  if (!row.tb.querySelector(".in-lib")) {
    const b = document.createElement("span");
    b.className = "in-lib";
    b.textContent = "✓ Trong kho";
    row.tb.appendChild(b);
  }
  if (row.libBtn) {
    row.libBtn.querySelector("span").textContent = "Mở kho";
    row.libBtn.disabled = false;
    row.libBtn.removeAttribute("aria-busy");   // đang lưu hàng loạt thì nút từng bận (xem setRowBusy ở saved.js)
  }
}

// Nút "Lưu vào kho": mở hộp thoại xem trước, ở đó dán link tải xuống (hoặc chọn tự động); đã có thì chuyển tới kho
function saveToLibrary(row) {
  if (row.libId) {
    location.href = "library.html?open=" + encodeURIComponent(row.libId);
    return;
  }
  openDetail(row.item, row.platformKey, row.view, { focusLink: true });
}

// Sau khi dựng lưới: hỏi server video nào đã có trong kho để gắn nhãn
async function markLibraryRows(view) {
  const rows = view.rows;
  const withBtn = rows.filter((r) => r.libBtn && r.item.url);
  if (!withBtn.length) return;
  const found = await libraryCheck(withBtn.map((r) => r.item.url));
  if (view.rows !== rows) return;   // lưới đã dựng lại trong lúc chờ
  for (const r of withBtn) if (found[r.item.url]) markInLibrary(r, found[r.item.url]);
}

function renderGrid(view, items) {
  const platformKey = view.platform();   // nền tảng của lưới tại thời điểm hiển thị
  view.rows = [];
  view.grid.textContent = "";
  view.empty.style.display = items.length ? "none" : "block";
  for (const v of items) {
    const wrap = document.createElement("div");
    wrap.className = "vwrap";

    const card = document.createElement("button");
    card.type = "button";
    card.className = "vcard";

    const tb = document.createElement("div");
    tb.className = "tb";
    const img = document.createElement("img");
    img.alt = "";
    img.loading = "lazy";
    img.referrerPolicy = "no-referrer";
    img.src = v.thumbnail || "";
    tb.appendChild(img);
    if (v.duration) {
      const d = document.createElement("span");
      d.className = "dur";
      d.textContent = formatDuration(v.duration);
      tb.appendChild(d);
    }

    const info = document.createElement("div");
    info.className = "info";
    const t = document.createElement("div");
    t.className = "vt";
    t.textContent = v.title || "(Không có tiêu đề)";
    const m = document.createElement("div");
    m.className = "vm";
    // Lưới của MỘT kênh (hideChannel) không lặp tên kênh ở từng thẻ, nhường chỗ cho lượt xem và ngày đăng
    m.textContent = [view.hideChannel ? "" : v.channel, formatViews(v.view_count), formatPublished(v.published), v.extra].filter(Boolean).join(" · ");
    m.title = m.textContent;
    info.append(t, m);

    card.append(tb, info);
    card.addEventListener("click", () => openDetail(v, platformKey, view));
    wrap.appendChild(card);

    const row = { item: v, titleEl: t, tb, libBtn: null, libId: null, view, platformKey };
    if ((view.quickDownload || view.library) && v.url) {
      const act = document.createElement("div");
      act.className = "vact";
      if (view.quickDownload) {
        const q = iconButton("ui-download", "Tải nhanh", "btn secondary small");
        q.addEventListener("click", () => quickDownload(v, q));
        act.appendChild(q);
      }
      if (view.library) {
        row.libBtn = iconButton("ui-archive", "Lưu vào kho", "btn secondary small");
        row.libBtn.addEventListener("click", () => saveToLibrary(row));
        act.appendChild(row.libBtn);
      }
      wrap.appendChild(act);
    }

    if (view.saveButtons && v.channel_url) {
      const s = document.createElement("button");
      s.type = "button";
      s.className = "btn secondary small save-ch";
      s.textContent = "☆";
      s.addEventListener("click", () => saveChannel(v.channel_url, v.channel, v.channel_avatar, s));
      wrap.appendChild(s);
    }

    if (view.selectable && v.url) {   // ô chọn để lưu nhiều video vào kho một lần (nhớ lựa chọn theo link)
      const c = document.createElement("input");
      c.type = "checkbox";
      c.className = "vsel";
      c.setAttribute("aria-label", "Chọn video này");
      c.checked = view.selectedUrls.has(v.url);
      c.addEventListener("change", () => {
        if (c.checked) view.selectedUrls.add(v.url);
        else view.selectedUrls.delete(v.url);
        if (view.onSelect) view.onSelect();
      });
      row.check = c;
      wrap.appendChild(c);
    }

    view.rows.push(row);
    view.grid.appendChild(wrap);
  }
  markLibraryRows(view);
  if (view.onSelect) view.onSelect();
}

// Dưới ô nhập: nghĩa tiếng Việt của từ khoá tiếng Trung (từ điển gợi ý, không có thì nhờ bộ dịch)
