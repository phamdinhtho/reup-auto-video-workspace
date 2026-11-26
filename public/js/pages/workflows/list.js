// Quy trình theo lịch: danh sách quy trình và từng dòng (waRow, waBody, waRender).
function waChip(text, title) {
  const c = document.createElement("span");
  c.className = "wfa-chip";
  c.textContent = text;
  if (title) c.title = title;
  return c;
}

// Mục gập: tiêu đề + danh sách dòng { text, sub, badge }. `khoa` để nhớ người dùng đã mở/đóng qua các lần tự làm mới bảng (giuMo, shared/core.js)
function waDetails(title, rows, emptyText, khoa) {
  const d = document.createElement("details");
  d.className = "wfa-more";
  if (khoa) giuMo(d, khoa);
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
    if (r.action) row.appendChild(r.action);                         // nút riêng của dòng (ví dụ "Chạy video này")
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
       o.auto_edit.trim_start || o.auto_edit.trim_end ? "cắt đầu/cuối" : "", o.auto_edit.crop ? "cắt khung hình" : "", o.auto_edit.logo ? "logo" : "", o.auto_edit.watermark ? "watermark" : "",
       (o.auto_edit.regions || []).length ? `che ${o.auto_edit.regions.length} vùng` : "", (o.auto_edit.cover_texts || []).length ? "che chữ theo nội dung" : "", o.auto_edit.cover_corners ? "che chữ ở góc" : ""].filter(Boolean)
    : [];
  const langs = o.langs || [];
  const label = (l) => (typeof langLabel === "function" ? langLabel(l) : l);
  const orig = o.mode === "original";
  // Ảnh bìa tiếng Việt chạy ngay sau khi lưu thành phẩm (quy_trinh._make_thumb_vi), nên cần lưu thành phẩm; luôn hiện để biết có hay không
  const thumbStep = ["Ảnh bìa tiếng Việt", !o.thumb_vi ? "Không (bật ở Chỉnh sửa → Lưu thành phẩm)"
    : `Thay chữ Trung trên ảnh bìa video gốc bằng tiếng Việt (OCR, hoặc Gemini nếu đã bật ở trang AI dịch)`];
  const steps = orig ? [
    ["Chọn video", `Video có sẵn trong Kho · ${cr.length ? `kênh ${cr.map((p) => p.name_vi || p.name).join(", ")}` : w.sources.length ? "theo nguồn đã chọn" : "cả Kho"} · chưa xử lý thành công · tối đa ${w.limit} video mỗi lần${o.split_over_min ? ` · tự chia video dài hơn ${o.split_over_min} phút thành các phần ~${o.split_part_min || 80} phút` : ""}`],
    ["Giữ video gốc", "Không dịch, không lồng tiếng, không render lại"],
    ["Viết lại tên và mô tả", o.rewrite_meta && o.save_product !== false ? (o.hashtags !== false ? "AI viết lại tên, mô tả và gợi ý hashtag trước khi đăng" : "AI viết lại tên và mô tả trước khi đăng (không hashtag)") : "Không: giữ tên và mô tả gốc"],
    ["Chỉnh sửa tự động", o.auto_edit ? (editParts.join(", ") || "bật") : "Không"],
    ["Lưu thành phẩm", o.save_product !== false ? "Video gốc vào Kho (AutoReup / Thành phẩm)" : "Chỉ đánh dấu đã tải, không lưu bản sao"],
    ["Tạo ảnh bìa mới", o.new_cover && o.save_product !== false
      ? (o.cover_style === "nhan_vat" ? "Ghép 2 đến 3 nhân vật cắt từ video, AI hài hoà và vẽ chữ (giữ nguyên mặt và trang phục)"
        : `AI (Gemini, dự phòng Meta AI) làm mới ảnh bìa gốc (khác ảnh gốc, viết lại chữ, bỏ logo, tên kênh)`) : "Không: dùng ảnh bìa gốc"],
    thumbStep,
  ] : [
    ["Chọn video", `Video có sẵn trong Kho · ${cr.length ? `kênh ${cr.map((p) => p.name_vi || p.name).join(", ")}` : w.sources.length ? "theo nguồn đã chọn" : "cả Kho"} · chưa xử lý thành công · tối đa ${w.limit} video mỗi lần${o.split_over_min ? ` · tự chia video dài hơn ${o.split_over_min} phút thành các phần ~${o.split_part_min || 80} phút` : ""}`],
    ["Dịch và lồng tiếng", `${langs.length} ngôn ngữ (${langs.slice(0, 4).map((l) => l.toUpperCase()).join(", ")}${langs.length > 4 ? `, +${langs.length - 4}` : ""}) · ${o.auto_gender ? "giọng theo người nói" : o.gender === "Male" ? "giọng nam" : "giọng nữ"}${o.rate ? ` · tốc độ ${o.rate > 0 ? "+" : ""}${o.rate}%` : ""}${o.src_lang ? ` · video gốc: ${label(o.src_lang)}` : ""}`],
    ["Dựng video", o.render ? [o.hard_subs ? (o.cover ? "che phụ đề gốc" : "giữ phụ đề gốc") : "", o.burn_subs ? "in phụ đề mới" : "", o.sub_credit ? `ghi công thuyết minh: ${o.sub_credit}` : "", "xuất mp4"].filter(Boolean).join(" · ") : "Không dựng video (chỉ mp3 + phụ đề)"],
    ["Chỉnh sửa tự động", o.render && o.auto_edit ? (editParts.join(", ") || "bật") : "Không"],
    ["Lưu thành phẩm", o.render && o.save_product !== false ? "Vào Kho (AutoReup / Thành phẩm)" : "Không lưu vào Kho"],
    ["Tạo ảnh bìa mới", o.new_cover && o.render && o.save_product !== false
      ? (o.cover_style === "nhan_vat" ? "Ghép 2 đến 3 nhân vật cắt từ video, AI hài hoà và vẽ chữ (tên tiếng Việt mới)" : "AI làm mới ảnh bìa gốc, chữ là tên tiếng Việt mới") : "Không"],
    thumbStep,
  ];
  const STEP_ICONS = { "Chọn video": "ui-filter", "Dịch và lồng tiếng": "ui-globe", "Dựng video": "ui-film",
                       "Chỉnh sửa tự động": "ui-scissors", "Lưu thành phẩm": "ui-package", "Ảnh bìa tiếng Việt": "ui-image", "Giữ video gốc": "ui-archive", "Viết lại tên và mô tả": "ui-wand", "Tạo ảnh bìa mới": "ui-image", "Đăng bằng trình duyệt": "ui-upload" };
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
    warn.textContent = "Quy trình này chạy sau khi lịch lấy video ở trang Kênh đã lưu chạy xong. Đổi sang lịch riêng ở Chỉnh sửa → Nguồn video và lịch nếu muốn nó tự chạy theo giờ.";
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
               stat(st.done, "đã xử lý xong", st.done ? "ok" : ""),
               stat(st.active, st.finishing ? `đang xử lý (${st.finishing} sẽ lưu thành phẩm trước)` : "đang xử lý"),
               stat(st.failed, "lỗi quá số lần", st.failed ? "err" : ""));
  body.appendChild(stats);

  body.appendChild(waDetails(
    `Video sẽ xử lý ở lần chạy tới (${(w.next || []).length}${st.pending > (w.next || []).length ? ` trên ${st.pending}` : ""})`,
    (w.next || []).map((n) => ({
      text: n.title || "(Không có tiêu đề)",
      sub: [n.platform, n.channel, n.duration ? formatDuration(n.duration) : "", n.retry && n.error ? n.error : ""].filter(Boolean).join(" · "),
      badge: n.finishing ? "Lưu thành phẩm trước" : n.retry ? `Lỗi · thử lại ${n.attempts}/${w.max_attempts || 3}` : "Chưa xử lý", state: n.finishing ? "running" : n.retry ? "error" : "none",
    })),
    "Không có video nào chờ xử lý khớp nguồn này. Chỉ lấy video đã có file trong Kho và chưa xử lý thành công (chưa chạy, hoặc lỗi thì thử lại tối đa " + (w.max_attempts || 3) + " lần). Video đã dựng xong mà chưa Hoàn thành thì được làm nốt (đăng, đánh dấu Hoàn thành) trước, không dựng lại.",
    `${w.id}:next`,
  ));
  // Chọn đúng một video để chạy ngay (bỏ qua giới hạn "video mỗi lần"); video khác của quy trình không bị đụng tới
  const busy = !!w.run && w.run.status === "running";
  const pick = waDetails(
    `Chọn video để chạy ngay (${(w.pick || []).length}${st.pending > (w.pick || []).length ? ` trên ${st.pending}` : ""})`,
    (w.pick || []).map((n) => {
      const btn = waBtn("Chạy video này", "secondary", () => waRun(w, [n.id]), "ui-play");
      btn.title = busy ? "Quy trình đang chạy: video này vào hàng đợi, chạy khi lần hiện tại xong" : "Chỉ xử lý video này, không theo giới hạn video mỗi lần";
      return {
        text: n.title || "(Không có tiêu đề)",
        sub: [n.platform, n.channel, n.duration ? formatDuration(n.duration) : "", n.retry && n.error ? n.error : ""].filter(Boolean).join(" · "),
        badge: n.retry ? `Lỗi · thử lại ${n.attempts}/${w.max_attempts || 3}` : "Chưa xử lý", state: n.retry ? "error" : "none",
        action: btn,
      };
    }),
    "Không có video nào chờ xử lý khớp nguồn này để chọn.",
    `${w.id}:pick`,
  );
  pick.classList.add("wfa-pick");
  // Nút chọn 1 video tuỳ ý từ Kho (mở hộp thoại), không giới hạn danh sách w.pick
  const pickFromKhoBtn = waBtn("Chọn từ Kho…", "secondary", async () => {
    const id = await waPickFromKho(w);
    if (!id) return;
    await waRun(w, [id]);
  }, "ui-filter");
  pickFromKhoBtn.title = busy ? "Quy trình đang chạy: video chọn từ Kho vào hàng đợi, chạy khi lần hiện tại xong" : "Mở Kho để chọn 1 video chạy ngay (không theo giới hạn số video mỗi lần)";
  pickFromKhoBtn.className += " wfa-pick-kho-btn";
  pick.appendChild(pickFromKhoBtn);
  body.appendChild(pick);
  body.appendChild(waDetails(
    `Kênh trong Kho khớp nguồn (${(w.channels || []).length})`,
    (w.channels || []).map((c) => ({ text: `${c.platform} / ${c.channel}`, sub: `${c.total} video · ${c.done} đã hoàn thành · ${c.pending} chờ xử lý` })),
    "Chưa có video nào trong Kho khớp nguồn này.",
    `${w.id}:channels`,
  ));
  body.appendChild(waDetails(
    `Lịch sử chạy (${(w.history || []).length})`,
    (w.history || []).map((h) => ({
      text: `${timeLabel(h.started_at)} · ${h.trigger === "auto" ? "tự động" : "thủ công"}`,
      sub: `${WA_STATUS[h.status] || h.status} · xong ${h.ok}${h.failed ? `, lỗi ${h.failed}` : ""}${h.skipped ? `, bỏ qua ${h.skipped}` : ""}${(h.crawl || []).length ? ` · lấy video từ ${h.crawl.length} kênh` : ""}`,
    })),
    "Chưa có lần chạy nào.",
    `${w.id}:history`,
  ));

  const run = waRunBlock(w);
  if (run) body.appendChild(run);
  if (wa.editing.has(w.id)) body.appendChild(waKhungSua(w));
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
  // Kênh lấy video đã bị xoá khỏi Kênh đã lưu (26/11/2026: hai quy trình hiện "(đã xoá)" ở cột này trong khi nguồn thật theo tên kênh vẫn chạy):
  // không hiện như một nguồn, mà hiện nguồn thật và một dòng cảnh báo
  const crCon = cr.filter((p) => !p.missing);
  const crMat = cr.length - crCon.length;
  for (const p of crCon) {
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
  if (!crCon.length) {
    const b = document.createElement("b");
    b.textContent = w.sources.length ? w.sources.map((x) => x.replace("/", " / ")).join(", ") : "Cả Kho";
    srcBox.appendChild(b);
  }
  const srcSub = document.createElement("small");
  srcSub.textContent = `${crCon.length ? "Lấy video từ kênh đã lưu" : "Video có sẵn trong Kho"} · ${w.limit} video mỗi lần`;
  srcBox.appendChild(srcSub);
  if (crMat) {
    const mat = document.createElement("small");
    mat.className = "wa-chan-mat";
    mat.textContent = `${crMat} kênh lấy video đã bị xoá khỏi Kênh đã lưu: mở Chỉnh sửa để bỏ hoặc chọn lại`;
    srcBox.appendChild(mat);
  }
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

  // Video: thanh nhiều đoạn màu theo tỉ lệ + chú giải từng con số. "Xong" là đã dựng xong VÀ có thành phẩm trong Kho (đăng là việc của Studio); dựng xong mà chưa
  // lưu được thành phẩm nằm ở "đang xử lý". Bốn nhóm không giao nhau nên cộng lại là tổng số video khớp nguồn.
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
  const dangHuy = running && (!!w.run.cancel || wa.huy.has(w.id));
  if (dangHuy) {
    state.appendChild(stateBadge("paused", "Đang huỷ..."));
    const t = document.createElement("small");
    t.textContent = "Chờ bước đang làm dừng lại";
    state.appendChild(t);
  } else if (running) {
    const items = (w.run && w.run.items) || [];
    const settled = items.filter((i) => ["done", "error", "paused", "cancelled", "skipped"].includes(i.status)).length;
    state.appendChild(stateBadge("running", w.run.stage ? "Đang lấy video" : `Đang chạy ${settled}/${items.length}`));
  } else if (w.cho) {
    // Bấm chạy khi máy đang chạy quy trình khác: lần này chờ trong hàng đợi, tự chạy khi tới lượt
    state.appendChild(stateBadge("none", `Trong hàng đợi (thứ ${w.cho.vi_tri})`));
    const t = document.createElement("small");
    t.textContent = `${w.cho.so_video ? `${w.cho.so_video} video đã chọn · ` : ""}tự chạy khi quy trình trước xong`;
    state.appendChild(t);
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
    const huy = waBtn(dangHuy ? "Đang huỷ..." : "Huỷ", "secondary", () => waHuy(w), "ui-x");
    huy.disabled = dangHuy;
    huy.title = dangHuy ? "Đã gửi lệnh huỷ, đang chờ bước đang làm dừng lại" : "Dừng lần chạy này (video đang làm dở về chưa xử lý)";
    acts.appendChild(huy);
  } else if (w.cho) {
    const bo = waBtn("Bỏ chờ", "secondary", () => waHuy(w, true), "ui-x");
    bo.title = "Bỏ quy trình này khỏi hàng đợi (không chạy nữa)";
    acts.appendChild(bo);
  } else {
    acts.appendChild(waBtn("Chạy ngay", "", () => waRun(w), "ui-play"));
  }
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
  for (const id of [...wa.khungSua.keys()]) if (!wa.editing.has(id) || !wa.list.some((w) => w.id === id)) wa.khungSua.delete(id);   // khung đã đóng / quy trình đã xoá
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

