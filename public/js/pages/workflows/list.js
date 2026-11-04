// Quy trình theo lịch: danh sách quy trình và từng dòng (waRow, waBody, waRender).
function waChip(text, title) {
  const c = document.createElement("span");
  c.className = "wfa-chip";
  c.textContent = text;
  if (title) c.title = title;
  return c;
}

// Mục gập: tiêu đề + danh sách dòng { text, sub, badge }
function waDetails(title, rows, emptyText) {
  const d = document.createElement("details");
  d.className = "wfa-more";
  const sum = document.createElement("summary");
  sum.textContent = title;
  d.appendChild(sum);
  const list = document.createElement("div");
  list.className = "wfa-list";
  if (!rows.length) {
    const e = document.createElement("div");
    e.className = "hint";
    e.textContent = emptyText;
    list.appendChild(e);
  }
  for (const r of rows) {
    const row = document.createElement("div");
    row.className = "wfa-li";
    const t = document.createElement("div");
    t.className = "wfa-li-t";
    const n = document.createElement("span");
    n.textContent = r.text;
    t.appendChild(n);
    if (r.sub) {
      const sm = document.createElement("small");
      sm.textContent = r.sub;
      t.appendChild(sm);
    }
    row.appendChild(t);
    if (r.badge) {
      const bd = document.createElement("span");
      bd.className = "flow-badge";
      bd.dataset.state = r.state || "none";
      bd.textContent = r.badge;
      row.appendChild(bd);
    }
    list.appendChild(row);
  }
  d.appendChild(list);
  return d;
}

function waFieldRow(k, node) {
  const f = document.createElement("div");
  f.className = "wfa-src-info";
  const a = document.createElement("span");
  a.className = "wfa-k";
  a.textContent = k;
  f.append(a, node);
  return f;
}

function waBtn(text, cls, fn, icon) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = `btn small ${cls}`.trim();
  if (icon) b.appendChild(iconEl(icon));
  b.appendChild(document.createTextNode(text));
  b.addEventListener("click", (ev) => { ev.stopPropagation(); fn(ev); });
  return b;
}

// Phần mở rộng của một dòng: chuỗi các bước, tuỳ chọn, video sẽ chạy, lần chạy, khung sửa
function waBody(w) {
  const body = document.createElement("div");
  body.className = "wfa";
  const o = w.options || {};
  const st = w.stats || { total: 0, pending: 0, fresh: 0, retry: 0, done: 0, active: 0, failed: 0 };
  const cr = (w.crawl && w.crawl.profiles) || [];

  /* Chuỗi bước của quy trình, đúng thứ tự chạy */
  const flow = document.createElement("ol");
  flow.className = "wfa-steps";
  const editParts = o.auto_edit
    ? [WA_FRAME_NAMES[o.auto_edit.format] ? `khung ${WA_FRAME_NAMES[o.auto_edit.format]}` : "",
       o.auto_edit.trim_start || o.auto_edit.trim_end ? "cắt đầu/cuối" : "", o.auto_edit.logo ? "logo" : "", o.auto_edit.watermark ? "watermark" : "",
       (o.auto_edit.regions || []).length ? `che ${o.auto_edit.regions.length} vùng` : ""].filter(Boolean)
    : [];
  const langs = o.langs || [];
  const label = (l) => (typeof langLabel === "function" ? langLabel(l) : l);
  const orig = o.mode === "original";
  const studioStep = o.studio && o.save_product !== false
    ? [["Gửi sang Studio", `${o.studio.page} · ${o.studio.targets.map((t) => (t === "facebook" ? "Facebook" : "YouTube")).join(" + ")} · chờ bạn duyệt rồi đăng`]] : [];
  // Ảnh bìa tiếng Việt chạy ngay sau khi lưu thành phẩm (quy_trinh._make_thumb_vi), nên cần lưu thành phẩm; luôn hiện để biết có hay không
  const thumbStep = ["Ảnh bìa tiếng Việt", !o.thumb_vi ? "Không (bật ở Chỉnh sửa → Lưu thành phẩm)"
    : `Thay chữ Trung trên ảnh bìa video gốc bằng tiếng Việt (OCR, hoặc Gemini nếu đã bật ở trang AI dịch)${o.studio ? " · gửi kèm sang Studio" : ""}${o.dang && o.dang.dich && o.dang.dich.length ? " · đặt làm ảnh bìa khi đăng" : ""}`];
  const dangNames =(o.dang && o.dang.dich ? o.dang.dich : []).map((id) => (dang.data ? ((dang.data.dich.find((x) => x.id === id)) || {}).ten || "nơi đăng đã xoá" : "nơi đăng"));
  const dangStep = dangNames.length && o.save_product !== false ? [["Đăng bằng trình duyệt", `${dangNames.join(", ")} · đăng công khai ngay${o.dang.nhan_ai ? " · gắn nhãn nội dung do AI tạo" : ""}`]] : [];
  const steps = orig ? [
    ["Lấy video", cr.length ? `${cr.map((p) => p.name_vi || p.name).join(", ")} · ${w.crawl.limit} video mới nhất mỗi kênh` : "Dùng video có sẵn trong Kho"],
    ["Chọn video", `${w.sources.length || cr.length ? "Theo nguồn đã chọn" : "Cả Kho"} · chưa xử lý thành công · tối đa ${w.limit} video mỗi lần`],
    ["Giữ video gốc", "Không dịch, không lồng tiếng, không render lại"],
    ["Viết lại tên và mô tả", o.rewrite_meta && o.save_product !== false ? "AI viết lại tên, mô tả và gợi ý hashtag trước khi đăng" : "Không: giữ tên và mô tả gốc"],
    ["Chỉnh sửa tự động", o.auto_edit ? (editParts.join(", ") || "bật") : "Không"],
    ["Lưu thành phẩm", o.save_product !== false ? "Video gốc vào Kho (AutoReup / Thành phẩm)" : "Chỉ đánh dấu đã tải, không lưu bản sao"],
    ["Tạo ảnh bìa mới", o.new_cover && o.save_product !== false
      ? `Khung hình khác ảnh gốc + tên in lên${o.cover_ai ? " · Gemini làm mới ảnh bìa gốc (khác ảnh gốc, bỏ logo, chữ, tên kênh)" : ""}${o.dang && o.dang.anh_bia ? " · đặt làm ảnh bìa khi đăng (YouTube, TikTok, Facebook Page)" : ""}` : "Không: dùng ảnh bìa gốc"],
    thumbStep,
    ...studioStep,
    ...dangStep,
  ] : [
    ["Lấy video", cr.length ? `${cr.map((p) => p.name_vi || p.name).join(", ")} · ${w.crawl.limit} video mới nhất mỗi kênh` : "Dùng video có sẵn trong Kho"],
    ["Chọn video", `${w.sources.length || cr.length ? "Theo nguồn đã chọn" : "Cả Kho"} · chưa xử lý thành công · tối đa ${w.limit} video mỗi lần`],
    ["Dịch và lồng tiếng", `${langs.length} ngôn ngữ (${langs.slice(0, 4).map((l) => l.toUpperCase()).join(", ")}${langs.length > 4 ? `, +${langs.length - 4}` : ""}) · ${o.auto_gender ? "giọng theo người nói" : o.gender === "Male" ? "giọng nam" : "giọng nữ"}${o.rate ? ` · tốc độ ${o.rate > 0 ? "+" : ""}${o.rate}%` : ""}${o.src_lang ? ` · video gốc: ${label(o.src_lang)}` : ""}`],
    ["Dựng video", o.render ? [o.hard_subs ? (o.cover ? "che phụ đề gốc" : "giữ phụ đề gốc") : "", o.burn_subs ? "in phụ đề mới" : "", "xuất mp4"].filter(Boolean).join(" · ") : "Không dựng video (chỉ mp3 + phụ đề)"],
    ["Chỉnh sửa tự động", o.render && o.auto_edit ? (editParts.join(", ") || "bật") : "Không"],
    ["Lưu thành phẩm", o.render && o.save_product !== false ? "Vào Kho (AutoReup / Thành phẩm)" : "Không lưu vào Kho"],
    thumbStep,
    ...studioStep,
    ...dangStep,
  ];
  const STEP_ICONS = { "Lấy video": "ui-download", "Chọn video": "ui-filter", "Dịch và lồng tiếng": "ui-globe", "Dựng video": "ui-film",
                       "Chỉnh sửa tự động": "ui-scissors", "Lưu thành phẩm": "ui-package", "Ảnh bìa tiếng Việt": "ui-image", "Giữ video gốc": "ui-archive", "Viết lại tên và mô tả": "ui-wand", "Tạo ảnh bìa mới": "ui-image", "Gửi sang Studio": "ui-upload", "Đăng bằng trình duyệt": "ui-upload" };
  for (const [t, d] of steps) {
    const li = document.createElement("li");
    const b = document.createElement("b");
    b.append(iconEl(STEP_ICONS[t] || "ui-check", "step-ico"), document.createTextNode(t));
    const sm = document.createElement("span");
    sm.textContent = d;
    li.append(b, sm);
    flow.appendChild(li);
  }
  body.appendChild(flow);

  if (w.schedule.enabled && w.schedule.mode === "after_crawl") {
    const warn = document.createElement("div");
    warn.className = "wfa-warnline";
    warn.textContent = "Quy trình này chạy sau khi \"Chỉ lấy video về Kho\" (mục cuối trang) lấy xong. Đổi sang lịch riêng ở Chỉnh sửa → Nguồn video và lịch nếu muốn nó tự lấy video.";
    body.appendChild(warn);
  }

  const stats = document.createElement("div");
  stats.className = "wfa-stats";
  const stat = (n, text, tone) => {
    const t = document.createElement("div");
    t.className = "wfa-stat";
    if (tone) t.dataset.tone = tone;
    const v = document.createElement("b");
    v.textContent = String(n);
    const l = document.createElement("span");
    l.textContent = text;
    t.append(v, l);
    return t;
  };
  stats.append(stat(st.pending, st.retry ? `chờ xử lý (${st.retry} lỗi thử lại)` : "chờ xử lý", st.pending ? "todo" : ""),
               stat(st.done, "đã hoàn thành", st.done ? "ok" : ""),
               stat(st.active, st.finishing ? `đang xử lý (${st.finishing} sẽ làm nốt trước)` : "đang xử lý"),
               stat(st.failed, "lỗi quá số lần", st.failed ? "err" : ""));
  body.appendChild(stats);

  if (wa.dangOpen.has(w.id) && typeof wlPanel === "function") body.appendChild(wlPanel(w));      // nút "Kênh đăng" (dang-loi.js): kênh nào lỗi hoặc cần đăng lại

  body.appendChild(waDetails(
    `Video sẽ xử lý ở lần chạy tới (${(w.next || []).length}${st.pending > (w.next || []).length ? ` trên ${st.pending}` : ""})`,
    (w.next || []).map((n) => ({
      text: n.title || "(Không có tiêu đề)",
      sub: [n.platform, n.channel, n.duration ? formatDuration(n.duration) : "", n.retry && n.error ? n.error : ""].filter(Boolean).join(" · "),
      badge: n.finishing ? "Làm nốt trước" : n.retry ? `Lỗi · thử lại ${n.attempts}/${w.max_attempts || 3}` : "Chưa xử lý", state: n.finishing ? "running" : n.retry ? "error" : "none",
    })),
    "Không có video nào chờ xử lý khớp nguồn này. Chỉ lấy video đã có file trong Kho và chưa xử lý thành công (chưa chạy, hoặc lỗi thì thử lại tối đa " + (w.max_attempts || 3) + " lần). Video đã dựng xong mà chưa Hoàn thành thì được làm nốt (đăng, đánh dấu Hoàn thành) trước, không dựng lại.",
  ));
  body.appendChild(waDetails(
    `Kênh trong Kho khớp nguồn (${(w.channels || []).length})`,
    (w.channels || []).map((c) => ({ text: `${c.platform} / ${c.channel}`, sub: `${c.total} video · ${c.done} đã hoàn thành · ${c.pending} chờ xử lý` })),
    "Chưa có video nào trong Kho khớp nguồn này.",
  ));
  body.appendChild(waDetails(
    `Lịch sử chạy (${(w.history || []).length})`,
    (w.history || []).map((h) => ({
      text: `${timeLabel(h.started_at)} · ${h.trigger === "auto" ? "tự động" : "thủ công"}`,
      sub: `${WA_STATUS[h.status] || h.status} · xong ${h.ok}${h.failed ? `, lỗi ${h.failed}` : ""}${h.skipped ? `, bỏ qua ${h.skipped}` : ""}${(h.crawl || []).length ? ` · lấy video từ ${h.crawl.length} kênh` : ""}`,
    })),
    "Chưa có lần chạy nào.",
  ));

  const run = waRunBlock(w);
  if (run) body.appendChild(run);
  if (wa.editing.has(w.id)) body.appendChild(waEditPanel(w));
  return body;
}

function waCell(row, label, node, cls) {
  const td = document.createElement("td");
  td.dataset.label = label;
  if (cls) td.className = cls;
  if (typeof node === "string") td.textContent = node; else if (node) td.appendChild(node);
  row.appendChild(td);
  return td;
}

// Một quy trình = một dòng bảng; bấm dòng để mở chi tiết ngay bên dưới
function waRow(w) {
  const running = !!w.run && w.run.status === "running";
  const st = w.stats || {};
  const cr = (w.crawl && w.crawl.profiles) || [];
  const open = wa.open.has(w.id) || wa.editing.has(w.id);
  const tr = document.createElement("tr");
  tr.className = "wa-row" + (open ? " is-open" : "");
  tr.dataset.id = w.id;                                              // để cuộn tới đúng quy trình khi mở từ trang Kho (wlMoTheoUrl)
  tr.tabIndex = 0;
  tr.setAttribute("aria-expanded", String(open));
  const toggle = () => { if (wa.open.has(w.id)) { wa.open.delete(w.id); wa.editing.delete(w.id); wa.dangOpen.delete(w.id); } else wa.open.add(w.id); waRender(); };
  tr.addEventListener("click", toggle);
  tr.addEventListener("keydown", (e) => { if (e.target === tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggle(); } });

  const o = w.options || {};
  const nameBox = document.createElement("div");
  const nm = document.createElement("b");
  nm.textContent = w.name;
  const sum = document.createElement("small");
  sum.textContent = o.mode === "original"
    ? `Giữ video gốc${o.auto_edit ? " + chỉnh sửa" : ""}${o.save_product !== false ? " · lưu Kho" : ""}`
    : `${(o.langs || []).length} ngôn ngữ · ${o.render ? (o.auto_edit ? "xuất + chỉnh sửa" : "xuất video") : "chỉ mp3"}${o.render && o.save_product !== false ? " · lưu Kho" : ""}`;
  nameBox.append(nm, sum);
  waCell(tr, "Quy trình", nameBox, "wa-name");

  // Ô hai tầng: chữ chính đậm, dòng phụ nhạt (cùng kiểu cho Nguồn, Lịch và Trạng thái)
  const twoLine = (main, sub) => {
    const box = document.createElement("div");
    const b = document.createElement("b");
    b.textContent = main;
    box.appendChild(b);
    if (sub) {
      const s = document.createElement("small");
      s.textContent = sub;
      box.appendChild(s);
    }
    return box;
  };

  const srcBox = document.createElement("div");
  // Kênh nguồn: hiện tên tiếng Việt (`name_vi`, đã dịch và lưu ở kênh) với tên gốc ở dòng phụ; kênh có tên chữ Hán/Hàn/Nhật/Nga mà chưa
  // dịch thì có nút dịch (chuỗi dịch của app, dịch một lần rồi lưu)
  const khacLatin = /[぀-ヿ㐀-鿿가-힯Ѐ-ӿ]/;
  for (const p of cr) {
    const line = document.createElement("div");
    line.className = "wa-chan";
    const nameEl = document.createElement("b");
    nameEl.textContent = p.name_vi || p.name;
    if (p.name_vi) nameEl.title = `Tên gốc: ${p.name}`;
    line.appendChild(nameEl);
    if (!p.name_vi && !p.missing && khacLatin.test(p.name)) {
      const tip = "Dịch tên kênh sang tiếng Việt";
      const dich = waBtn("", "secondary icon-btn wa-chan-dich", async () => {
        dich.disabled = true;
        dich.setAttribute("aria-busy", "true");
        try {
          const res = await fetch(`/api/profiles/${encodeURIComponent(p.id)}/translate-name`, { method: "POST" });
          if (!res.ok) throw new Error((await jsonOrEmpty(res)).detail || "Không dịch được tên kênh");
        } catch (e) { toast(e.message); }
        waLoad();
      }, "ui-globe");
      dich.title = tip;
      dich.setAttribute("aria-label", tip);
      line.appendChild(dich);
    }
    srcBox.appendChild(line);
    if (p.name_vi) {
      const goc = document.createElement("small");
      goc.className = "wa-chan-goc";
      goc.textContent = p.name;
      srcBox.appendChild(goc);
    }
  }
  if (!cr.length) {
    const b = document.createElement("b");
    b.textContent = w.sources.length ? w.sources.map((x) => x.replace("/", " / ")).join(", ") : "Cả Kho";
    srcBox.appendChild(b);
  }
  const srcSub = document.createElement("small");
  srcSub.textContent = `${cr.length ? "Lấy video từ kênh đã lưu" : "Video có sẵn trong Kho"} · ${w.limit} video mỗi lần`;
  srcBox.appendChild(srcSub);
  waCell(tr, "Nguồn", srcBox, "wa-src");

  // Lịch: kiểu chạy ở dòng chính, lần tới ở dòng phụ, khung giờ là một chip (vàng khi đang ngoài khung); câu đầy đủ nằm ở tooltip
  const sc = w.schedule || {};
  const schedBox = twoLine(!sc.enabled ? "Chỉ chạy tay" : sc.mode === "after_crawl" ? "Sau khi lấy video" : sc.mode === "daily" ? `Hằng ngày lúc ${sc.at}` : `Mỗi ${sc.every_hours} giờ`,
    sc.enabled && sc.next_run ? `Lần tới ${timeLabel(sc.next_run)}` : "");
  if (sc.enabled && sc.window_on) {
    const chip = document.createElement("span");
    chip.className = "wa-win";
    chip.dataset.in = sc.in_window ? "1" : "0";
    chip.textContent = `Khung ${sc.window_from}–${sc.window_to}${sc.in_window ? "" : " · đang ngoài"}`;
    schedBox.appendChild(chip);
  }
  const schedTd = waCell(tr, "Lịch", schedBox, "wa-sched");
  schedTd.title = waScheduleText(w);

  // Video: thanh nhiều đoạn màu theo tỉ lệ + chú giải từng con số. "Xong" chỉ đếm video đã Hoàn thành; dựng xong mà chưa Hoàn thành
  // nằm ở "đang xử lý". Bốn nhóm không giao nhau nên cộng lại là tổng số video khớp nguồn.
  const parts = [["xong", st.done || 0, "ok"], ["đang xử lý", st.active || 0, "run"], ["chờ", st.pending || 0, "todo"], ["lỗi", st.failed || 0, "err"]].filter((p) => p[1] > 0);
  const total = parts.reduce((s, p) => s + p[1], 0);
  const vids = document.createElement("div");
  vids.className = "wa-vid";
  if (!total) {
    const none = document.createElement("small");
    none.textContent = "Chưa có video";
    vids.appendChild(none);
  } else {
    const bar = document.createElement("div");
    bar.className = "wa-bar";
    bar.setAttribute("role", "img");
    bar.setAttribute("aria-label", parts.map((p) => `${p[1]} ${p[0]}`).join(", "));
    const legend = document.createElement("div");
    legend.className = "wa-legend";
    for (const [t, n, tone] of parts) {
      const seg = document.createElement("i");
      seg.dataset.tone = tone;
      seg.style.width = `${(n / total) * 100}%`;
      bar.appendChild(seg);
      const item = document.createElement("span");
      const dot = document.createElement("i");
      dot.dataset.tone = tone;
      const num = document.createElement("b");
      num.textContent = String(n);
      item.append(dot, num, document.createTextNode(` ${t}`));
      legend.appendChild(item);
    }
    vids.append(bar, legend);
  }
  waCell(tr, "Video", vids, "wa-vid-td");

  // Trạng thái: huy hiệu có màu + giờ chạy và số video (không lặp chữ "xong" như trước)
  const state = document.createElement("div");
  state.className = "wa-state";
  const last = !running && w.history && w.history[0];
  if (running) {
    const items = (w.run && w.run.items) || [];
    const settled = items.filter((i) => ["done", "error", "paused", "cancelled", "skipped"].includes(i.status)).length;
    state.appendChild(stateBadge("running", w.run.stage ? "Đang lấy video" : `Đang chạy ${settled}/${items.length}`));
  } else if (last) {
    const bad = last.status === "error" || (last.failed || 0) > 0;
    state.appendChild(stateBadge(bad ? "error" : last.status === "cancelled" ? "paused" : "done",
      last.status === "error" ? "Lỗi" : last.status === "cancelled" ? "Đã huỷ" : bad ? "Có lỗi" : "Chạy xong"));
    const t = document.createElement("small");
    t.textContent = `${timeLabel(last.started_at)} · ${last.ok || 0} xong${last.failed ? ` · ${last.failed} lỗi` : ""}`;
    state.appendChild(t);
  } else {
    state.appendChild(stateBadge("none", "Chưa chạy"));
  }
  waCell(tr, "Trạng thái", state, "wa-status");

  const auto = document.createElement("label");
  auto.className = "check";
  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.checked = !!w.schedule.enabled;
  cb.autocomplete = "off";
  cb.setAttribute("aria-label", `Tự chạy: ${w.name}`);
  cb.addEventListener("click", (e) => e.stopPropagation());
  cb.addEventListener("change", () => waSave(w.id, { schedule: { enabled: cb.checked, mode: w.schedule.mode, every_hours: w.schedule.every_hours, at: w.schedule.at } }));
  auto.addEventListener("click", (e) => e.stopPropagation());
  auto.appendChild(cb);
  waCell(tr, "Tự chạy", auto, "wa-auto");

  const acts = document.createElement("div");
  acts.className = "wa-acts";
  if (running) {
    acts.appendChild(waBtn("Huỷ", "secondary", async () => {
      try { await fetch(`/api/workflows/${encodeURIComponent(w.id)}/run`, { method: "DELETE" }); } catch {}
      waLoad();
    }, "ui-x"));
  } else {
    acts.appendChild(waBtn("Chạy ngay", "", () => waRun(w), "ui-play"));
  }
  const kenhDang = typeof wlNut === "function" ? wlNut(w) : null;     // "Kênh đăng": kênh nào lỗi hoặc cần đăng lại (dang-loi.js)
  if (kenhDang) acts.appendChild(kenhDang);
  // Nút chỉ có biểu tượng (tên ở tooltip và aria-label), cùng kiểu với các nút phụ khác của trang
  const editTip = wa.editing.has(w.id) ? "Đóng khung chỉnh sửa" : "Chỉnh sửa quy trình";
  const edit = waBtn("", "secondary icon-btn", () => {
    if (wa.editing.has(w.id)) wa.editing.delete(w.id); else { wa.editing.add(w.id); wa.open.add(w.id); }
    waRender();
  }, wa.editing.has(w.id) ? "ui-x" : "ui-edit");
  edit.title = editTip;
  edit.setAttribute("aria-label", editTip);
  acts.appendChild(edit);
  waCell(tr, "", acts, "wa-actions");
  return tr;
}

function waRender() {
  const box = $("wa-list");
  box.textContent = "";
  $("wa-empty").style.display = wa.list.length ? "none" : "block";
  const r = wa.ready;
  const warn = $("wa-warn");
  const onlyOriginal = wa.list.length > 0 && wa.list.every((w) => (w.options || {}).mode === "original");
  warn.textContent = onlyOriginal ? "" : r && !(r.editor && r.tts)
    ? "Quy trình cần ffmpeg và edge-tts (xem tab Quy trình), máy chưa đủ nên chưa chạy được."
    : r && !r.stt
      ? "Chưa có bộ nhận dạng giọng nói: chỉ video YouTube có phụ đề chạy được, các video còn lại sẽ báo lỗi."
      : "";
  warn.style.display = warn.textContent ? "block" : "none";
  if (!wa.list.length) return;
  const table = document.createElement("table");
  table.className = "wa-table";
  const head = document.createElement("thead");
  const hr = document.createElement("tr");
  for (const h of ["Quy trình", "Nguồn", "Lịch", "Video", "Trạng thái", "Tự chạy", ""]) {
    const th = document.createElement("th");
    th.textContent = h;
    hr.appendChild(th);
  }
  head.appendChild(hr);
  const tbody = document.createElement("tbody");
  for (const w of wa.list) {
    tbody.appendChild(waRow(w));
    if (wa.open.has(w.id) || wa.editing.has(w.id)) {
      const tr = document.createElement("tr");
      tr.className = "wa-detail";
      const td = document.createElement("td");
      td.colSpan = 7;
      td.appendChild(waBody(w));
      tr.appendChild(td);
      tbody.appendChild(tr);
    }
  }
  table.append(head, tbody);
  const wrap = document.createElement("div");
  wrap.className = "wa-tablewrap";
  wrap.appendChild(table);
  box.appendChild(wrap);
}

