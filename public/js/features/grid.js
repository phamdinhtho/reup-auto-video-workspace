/* Lưới video dùng chung của trang Khám phá và Kênh đã lưu: một "view" = lưới + ô dịch + ghi chú. */

function formatViews(n) {
  if (n == null) return "";
  if (n >= 1e9) return (n / 1e9).toFixed(1).replace(/\.0$/, "") + " tỷ lượt xem";
  if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + " triệu lượt xem";
  if (n >= 1e3) return (n / 1e3).toFixed(1).replace(/\.0$/, "") + "K lượt xem";
  return n + " lượt xem";
}


// Mỗi lưới video (Khám phá, Kênh đã lưu) là một "view": phần tử + các dòng đang hiển thị
function createView(gridId, checkId, noteId, emptyId, saveButtons, platform) {
  return { grid: $(gridId), check: checkId ? $(checkId) : null, note: $(noteId), empty: $(emptyId), saveButtons, platform, rows: [] };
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
    m.textContent = [v.channel, formatViews(v.view_count)].filter(Boolean).join(" · ");
    info.append(t, m);

    card.append(tb, info);
    card.addEventListener("click", () => openDetail(v, platformKey, view));
    wrap.appendChild(card);

    if (view.saveButtons && v.channel_url) {
      const s = document.createElement("button");
      s.type = "button";
      s.className = "btn secondary small save-ch";
      s.textContent = "☆";
      s.addEventListener("click", () => saveChannel(v.channel_url, v.channel, v.channel_avatar, s));
      wrap.appendChild(s);
    }

    view.rows.push({ item: v, titleEl: t });
    view.grid.appendChild(wrap);
  }
}

// Dưới ô nhập: nghĩa tiếng Việt của từ khoá tiếng Trung (từ điển gợi ý, không có thì nhờ bộ dịch)
