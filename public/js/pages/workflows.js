/* Trang Lịch, phần "Quy trình theo lịch": nhiều quy trình, mỗi cái có nguồn video và lịch riêng (backend/services/workflows.py).
   Tuỳ chọn xử lý (ngôn ngữ, giọng...) được lưu từ tab Quy trình; ở đây xem, đặt nguồn, lịch, chạy ngay, huỷ, xoá. */

const wa = { list: [], ready: null, kho: [], timer: null, editing: new Set() };

const WA_STATUS = { queued: "đang chờ", preparing: "đang chuẩn bị", running: "đang lồng tiếng", done: "xong", error: "lỗi", paused: "tạm dừng", cancelled: "đã huỷ", skipped: "bỏ qua" };
const WA_MODES = { after_crawl: "Sau khi tab Lịch lấy video xong", interval: "Cứ sau một khoảng", daily: "Hằng ngày vào giờ" };

async function waLoad() {
  let d;
  try {
    const res = await fetch("/api/workflows");
    d = await jsonOrEmpty(res);
    if (!res.ok) return;
  } catch { return; }
  wa.list = d.workflows;
  wa.ready = d.ready;
  waRender();
  clearTimeout(wa.timer);
  if (wa.list.some((w) => w.run && w.run.status === "running")) wa.timer = setTimeout(waLoad, 2000);
}

// Danh sách nền tảng và kênh trong Kho (cùng cách gọi tên với tab Kho) để chọn nguồn
async function waLoadKho() {
  try {
    const res = await fetch("/api/library");
    const d = await jsonOrEmpty(res);
    wa.kho = res.ok ? (d.items || []).filter((i) => !i.missing) : [];
  } catch { wa.kho = []; }
}

function waSourceOptions(selected) {
  const plats = new Map(), chans = new Map();
  for (const i of wa.kho) {
    const p = i.platform || "Khác", c = `${p}/${i.channel || "Không rõ kênh"}`;
    plats.set(p, (plats.get(p) || 0) + 1);
    chans.set(c, (chans.get(c) || 0) + 1);
  }
  for (const s of selected) if (!plats.has(s) && !chans.has(s)) (s.includes("/") ? chans : plats).set(s, 0);   // nguồn đã chọn nhưng Kho không còn
  const byName = (a, b) => a[0].localeCompare(b[0], "vi", { sensitivity: "base" });
  return [...[...plats].sort(byName).map(([k, n]) => ({ key: k, label: `Tất cả ${k}`, n })),
          ...[...chans].sort(byName).map(([k, n]) => ({ key: k, label: k.replace("/", " / "), n }))];
}

function waScheduleText(w) {
  const s = w.schedule;
  if (!s.enabled) return "Chỉ chạy tay";
  const t = s.mode === "after_crawl" ? "Sau khi lấy video xong" : s.mode === "daily" ? `Hằng ngày lúc ${s.at}` : `Mỗi ${s.every_hours} giờ`;
  return s.next_run ? `${t} · lần tới ${timeLabel(s.next_run)}` : t;
}

function waRunBlock(w) {
  const run = w.run || (w.history && w.history[0]) || null;
  if (!run) return null;
  const box = document.createElement("div");
  box.className = "wfa-run";
  const running = run.status === "running";
  const head = document.createElement("div");
  head.className = "wfa-meta";
  const when = timeLabel(run.started_at);
  const how = run.trigger === "auto" ? "tự động" : "thủ công";
  const counts = [`xong ${run.ok}`, run.failed ? `lỗi ${run.failed}` : "", run.skipped ? `bỏ qua ${run.skipped}` : ""].filter(Boolean).join(", ");
  head.textContent = running ? `Đang chạy (${how}, bắt đầu ${when})` : `Lần chạy gần nhất (${how}, ${when}): ${WA_STATUS[run.status] || run.status} · ${counts}`;
  box.appendChild(head);
  if (running && run.items.length) {
    const settled = run.items.filter((i) => ["done", "error", "paused", "cancelled", "skipped"].includes(i.status)).length;
    const track = document.createElement("div");
    track.className = "wfa-progress";
    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", String(run.items.length));
    track.setAttribute("aria-valuenow", String(settled));
    const fill = document.createElement("i");
    fill.style.width = `${Math.round((settled / run.items.length) * 100)}%`;
    track.appendChild(fill);
    box.appendChild(track);
  }
  const shown = running ? run.items : run.items.filter((i) => i.status !== "done");   // lần đã xong chỉ liệt kê video lỗi/bỏ qua
  for (const i of shown) {
    const row = document.createElement("div");
    row.className = "sc-item";
    const logo = logoEl(i.platform);
    if (logo) row.appendChild(logo);
    const name = document.createElement("b");
    name.textContent = i.title || "(Không có tiêu đề)";
    const st = document.createElement("span");
    st.className = "sc-st";
    const pct = i.status === "running" && i.percent ? ` ${Math.round(i.percent)}%` : "";
    st.textContent = `${WA_STATUS[i.status] || i.status}${pct}`;
    row.append(name, st);
    const sub = i.status === "error" ? i.error : i.status === "preparing" || i.status === "running" ? i.stage : "";
    if (sub) {
      const s = document.createElement("div");
      s.className = "sc-sub hint";
      s.textContent = sub;
      row.appendChild(s);
    }
    box.appendChild(row);
  }
  if (run.error) {
    const e = document.createElement("div");
    e.className = "error";
    e.style.display = "block";
    e.textContent = run.error;
    box.appendChild(e);
  }
  return box;
}

function waToggle(label, checked) {
  const lab = document.createElement("label");
  lab.className = "check";
  const input = document.createElement("input");
  input.type = "checkbox";
  input.checked = !!checked;
  input.autocomplete = "off";
  const t = document.createElement("span");
  t.textContent = label;
  lab.append(input, t);
  return { el: lab, input };
}

function waField(label, control) {
  const f = document.createElement("div");
  f.className = "fgroup";
  const l = document.createElement("span");
  l.className = "flabel";
  l.textContent = label;
  f.append(l, control);
  return f;
}

function waRange(min, max, step, value, fmt) {
  const wrap = document.createElement("div");
  wrap.className = "wfa-row";
  const input = document.createElement("input");
  input.type = "range";
  input.min = String(min);
  input.max = String(max);
  input.step = String(step);
  input.value = String(value);
  input.autocomplete = "off";
  const out = document.createElement("b");
  const sync = () => { out.textContent = fmt(Number(input.value)); };
  input.addEventListener("input", sync);
  sync();
  wrap.append(input, out);
  return { el: wrap, input };
}

function waEditPanel(w) {
  const o = w.options || {};
  const box = document.createElement("div");
  box.className = "wfa-edit";

  const name = document.createElement("input");
  name.className = "text-input";
  name.type = "text";
  name.maxLength = 60;
  name.value = w.name;
  name.setAttribute("aria-label", "Tên quy trình");
  name.autocomplete = "off";
  box.appendChild(waField("Tên quy trình", name));

  /* --- Tuỳ chọn xử lý --- */
  const langsBox = document.createElement("div");
  langsBox.className = "seg";
  const langs = (dub.status && dub.status.languages) || (o.langs || []).map((code) => ({ code, name: code }));
  const langInputs = [];
  for (const l of langs) {
    const lab = document.createElement("label");
    const inp = document.createElement("input");
    inp.type = "checkbox";
    inp.value = l.code;
    inp.checked = (o.langs || []).includes(l.code);
    inp.autocomplete = "off";
    const sp = document.createElement("span");
    sp.textContent = `${LANG_FLAGS[l.code] || ""} ${l.name}`.trim();
    lab.append(inp, sp);
    langsBox.appendChild(lab);
    langInputs.push(inp);
  }
  box.appendChild(waField("Ngôn ngữ lồng tiếng", langsBox));

  const genderBox = document.createElement("div");
  genderBox.className = "seg";
  const gname = `wa-gender-${w.id}`;
  const genderInputs = {};
  for (const [v, label] of [["Female", "Nữ"], ["Male", "Nam"]]) {
    const lab = document.createElement("label");
    const inp = document.createElement("input");
    inp.type = "radio";
    inp.name = gname;
    inp.value = v;
    inp.checked = (o.gender || "Female") === v;
    const sp = document.createElement("span");
    sp.textContent = label;
    lab.append(inp, sp);
    genderBox.appendChild(lab);
    genderInputs[v] = inp;
  }
  box.appendChild(waField("Giọng đọc", genderBox));

  const rate = waRange(-30, 30, 5, o.rate || 0, (v) => `${v > 0 ? "+" : ""}${v}%`);
  box.appendChild(waField("Tốc độ đọc", rate.el));

  const render = waToggle("Xuất video có tiếng lồng", o.render !== false);
  const burn = waToggle("Phụ đề cứng, in lên hình (cần xuất video)", o.burn_subs);
  const srt = waToggle("Xuất file phụ đề .srt", o.export_srt !== false);
  const fb = waToggle("Đặt tên .srt theo chuẩn Facebook (vi_VN)", o.srt_facebook);
  const syncBurn = () => { burn.input.disabled = !render.input.checked; };
  render.input.addEventListener("change", syncBurn);
  syncBurn();
  const toggles = document.createElement("div");
  toggles.className = "wfa-toggles";
  toggles.append(render.el, burn.el, srt.el, fb.el);
  box.appendChild(toggles);

  const genre = document.createElement("select");
  genre.autocomplete = "off";
  const none = document.createElement("option");
  none.value = "";
  none.textContent = "Chung (không chọn thể loại)";
  genre.appendChild(none);
  for (const g of typeof genreList !== "undefined" && genreList ? genreList : []) {
    const op = document.createElement("option");
    op.value = g.code;
    op.textContent = g.label;
    genre.appendChild(op);
  }
  genre.value = o.genre || "";
  box.appendChild(waField("Thể loại dịch", genre));

  const note = document.createElement("input");
  note.className = "text-input";
  note.type = "text";
  note.maxLength = 300;
  note.value = o.style_note || "";
  note.placeholder = "Ghi chú cách dịch (xưng hô, tên nhân vật giữ nguyên...)";
  note.setAttribute("aria-label", "Ghi chú cách dịch");
  note.autocomplete = "off";
  box.appendChild(waField("Ghi chú cách dịch", note));

  const viKeep = waToggle("Video gốc tiếng Việt: giữ tiếng gốc làm tiếng mặc định", o.vi_keep !== false);
  const duck = waToggle("Tự hạ tiếng gốc khi có giọng đọc", o.duck !== false);
  const orig = waRange(0, 60, 5, Math.round((o.orig_volume || 0) * 100), (v) => (v ? `${v}%` : "Tắt tiếng gốc"));
  box.append(viKeep.el, waField("Giữ tiếng gốc nhỏ phía sau giọng đọc", orig.el), duck.el);

  /* --- Nguồn và lịch --- */
  const srcBox = document.createElement("div");
  srcBox.className = "wfa-src";
  const picks = new Set(w.sources);
  const opts = waSourceOptions(w.sources);
  if (!opts.length) {
    const e = document.createElement("span");
    e.className = "hint";
    e.textContent = "Kho còn trống.";
    srcBox.appendChild(e);
  }
  for (const op of opts) {
    const lab = document.createElement("label");
    lab.className = "check";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = picks.has(op.key);
    cb.autocomplete = "off";
    cb.addEventListener("change", () => { if (cb.checked) picks.add(op.key); else picks.delete(op.key); });
    const t = document.createElement("span");
    t.textContent = `${op.label} (${op.n})`;
    lab.append(cb, t);
    srcBox.appendChild(lab);
  }
  box.appendChild(waField("Nguồn video trong Kho (không chọn gì = cả Kho)", srcBox));

  const row = document.createElement("div");
  row.className = "wfa-row";
  const limit = document.createElement("select");
  limit.autocomplete = "off";
  limit.setAttribute("aria-label", "Số video mỗi lần");
  for (const n of [1, 3, 5, 10, 20, 50]) {
    const op = document.createElement("option");
    op.value = String(n);
    op.textContent = `${n} video mỗi lần`;
    limit.appendChild(op);
  }
  limit.value = String([1, 3, 5, 10, 20, 50].includes(w.limit) ? w.limit : 5);

  const mode = document.createElement("select");
  mode.autocomplete = "off";
  mode.setAttribute("aria-label", "Kiểu lịch");
  for (const [k, v] of Object.entries(WA_MODES)) {
    const op = document.createElement("option");
    op.value = k;
    op.textContent = v;
    mode.appendChild(op);
  }
  mode.value = w.schedule.mode;
  const hours = document.createElement("select");
  hours.autocomplete = "off";
  hours.setAttribute("aria-label", "Số giờ");
  for (const n of [1, 2, 3, 6, 12, 24, 48]) {
    const op = document.createElement("option");
    op.value = String(n);
    op.textContent = `mỗi ${n} giờ`;
    hours.appendChild(op);
  }
  hours.value = String([1, 2, 3, 6, 12, 24, 48].includes(w.schedule.every_hours) ? w.schedule.every_hours : 6);
  const at = document.createElement("input");
  at.className = "text-input";
  at.type = "time";
  at.value = w.schedule.at || "08:00";
  at.setAttribute("aria-label", "Giờ chạy");
  const syncMode = () => { hours.hidden = mode.value !== "interval"; at.hidden = mode.value !== "daily"; };
  mode.addEventListener("change", syncMode);
  syncMode();
  row.append(limit, mode, hours, at);
  box.appendChild(waField("Số video và lịch chạy", row));

  const hint = document.createElement("div");
  hint.className = "hint";
  hint.textContent = "Giọng đọc riêng từng ngôn ngữ và kiểu phụ đề cứng lấy theo Cài đặt lúc lưu từ tab Quy trình; nhạc nền và duyệt phụ đề không dùng được ở quy trình theo lịch.";
  box.appendChild(hint);

  const acts = document.createElement("div");
  acts.className = "wfa-row";
  const save = document.createElement("button");
  save.type = "button";
  save.className = "btn small";
  save.textContent = "Lưu";
  save.addEventListener("click", async () => {
    const nm = name.value.trim();
    if (!nm) return toast("Tên quy trình không được để trống");
    const chosen = langInputs.filter((i) => i.checked).map((i) => i.value);
    if (!chosen.length) return toast("Hãy chọn ít nhất một ngôn ngữ");
    const options = {
      ...o,                                            // giữ giọng riêng từng ngôn ngữ, kiểu phụ đề, vi_default...
      langs: chosen,
      gender: genderInputs.Male.checked ? "Male" : "Female",
      rate: Number(rate.input.value),
      render: render.input.checked,
      burn_subs: render.input.checked && burn.input.checked,
      export_srt: srt.input.checked,
      srt_facebook: fb.input.checked,
      genre: genre.value || null,
      style_note: note.value.trim() || null,
      vi_keep: viKeep.input.checked,
      orig_volume: Number(orig.input.value) / 100,
      duck: duck.input.checked,
    };
    const ok = await waSave(w.id, {
      name: nm, options, sources: [...picks], limit: Number(limit.value),
      schedule: { mode: mode.value, every_hours: Number(hours.value), at: at.value || "08:00", enabled: w.schedule.enabled },
    });
    if (ok) { wa.editing.delete(w.id); waRender(); }
  });
  const cancel = document.createElement("button");
  cancel.type = "button";
  cancel.className = "btn secondary small";
  cancel.textContent = "Đóng";
  cancel.addEventListener("click", () => { wa.editing.delete(w.id); waRender(); });
  acts.append(save, cancel);
  box.appendChild(acts);
  return box;
}

function waChip(text, title) {
  const c = document.createElement("span");
  c.className = "wfa-chip";
  c.textContent = text;
  if (title) c.title = title;
  return c;
}

function waFact(k, v) {
  const f = document.createElement("div");
  f.className = "wfa-fact";
  const a = document.createElement("span");
  a.className = "wfa-k";
  a.textContent = k;
  const b = document.createElement("span");
  b.className = "wfa-v";
  b.textContent = v;
  f.append(a, b);
  return f;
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

function waCard(w) {
  const card = document.createElement("div");
  card.className = "wfa";
  const running = !!w.run && w.run.status === "running";
  const o = w.options || {};
  const st = w.stats || { total: 0, pending: 0, fresh: 0, retry: 0, done: 0, active: 0, failed: 0 };

  const head = document.createElement("div");
  head.className = "wfa-head";
  const name = document.createElement("b");
  name.textContent = w.name;
  const pill = document.createElement("span");
  pill.className = "flow-badge";
  pill.dataset.state = running ? "running" : w.schedule.enabled ? "done" : "none";
  pill.textContent = running ? "Đang chạy" : w.schedule.enabled ? "Tự chạy" : "Chỉ chạy tay";
  head.append(name, pill);
  card.appendChild(head);

  const chips = document.createElement("div");
  chips.className = "wfa-chips";
  for (const l of o.langs || []) chips.appendChild(waChip(`${LANG_FLAGS[l] || "🌐"} ${l.toUpperCase()}`, typeof langLabel === "function" ? langLabel(l) : l));
  chips.appendChild(waChip(o.gender === "Male" ? "Giọng nam" : "Giọng nữ"));
  if (o.rate) chips.appendChild(waChip(`Tốc độ ${o.rate > 0 ? "+" : ""}${o.rate}%`));
  chips.appendChild(waChip(o.render ? "Xuất video" : "Chỉ mp3 + phụ đề"));
  if (o.render && o.burn_subs) chips.appendChild(waChip("Phụ đề cứng"));
  if (o.export_srt === false) chips.appendChild(waChip("Không xuất .srt"));
  if (o.genre) chips.appendChild(waChip(`Thể loại: ${o.genre}`));
  card.appendChild(chips);

  // Nguồn: từng nền tảng/kênh đã chọn kèm số video trong Kho và số còn chờ
  const src = document.createElement("div");
  src.className = "wfa-src-info";
  const srcK = document.createElement("span");
  srcK.className = "wfa-k";
  srcK.textContent = "Nguồn video";
  src.appendChild(srcK);
  const srcList = document.createElement("div");
  srcList.className = "wfa-chips";
  if (!w.sources.length) srcList.appendChild(waChip(`Cả Kho · ${st.total} video, ${st.pending} chờ xử lý`));
  for (const si of w.source_info || []) {
    const gone = si.total === 0;
    srcList.appendChild(waChip(`${si.key.replace("/", " / ")} · ${gone ? "không có video trong Kho" : `${si.total} video, ${si.pending} chờ xử lý`}`));
  }
  src.appendChild(srcList);
  card.appendChild(src);

  const rule = document.createElement("div");
  rule.className = "wfa-meta";
  rule.textContent = `Chỉ lấy video đã có file trong Kho và chưa xử lý thành công (chưa chạy, hoặc lỗi thì thử lại tối đa ${w.max_attempts || 3} lần), cũ nhất trước, tối đa ${w.limit} video mỗi lần.`;
  card.appendChild(rule);

  const facts = document.createElement("div");
  facts.className = "wfa-facts";
  const pend = st.retry ? `${st.pending} (chưa chạy ${st.fresh}, lỗi thử lại ${st.retry})` : String(st.pending);
  facts.append(
    waFact("Chờ xử lý", `${pend} video`),
    waFact("Đã xong", `${st.done} video`),
    waFact("Đang xử lý", `${st.active} video`),
    waFact("Lỗi quá số lần thử", `${st.failed} video`),
    waFact("Lịch", waScheduleText(w)),
  );
  card.appendChild(facts);

  card.appendChild(waDetails(
    `Video sẽ xử lý ở lần chạy tới (${(w.next || []).length}${st.pending > (w.next || []).length ? ` trên ${st.pending}` : ""})`,
    (w.next || []).map((n) => ({
      text: n.title || "(Không có tiêu đề)",
      sub: [n.platform, n.channel, n.duration ? formatDuration(n.duration) : "", n.retry && n.error ? n.error : ""].filter(Boolean).join(" · "),
      badge: n.retry ? `Lỗi · thử lại ${n.attempts}/${w.max_attempts || 3}` : "Chưa xử lý", state: n.retry ? "error" : "none",
    })),
    "Không có video nào chờ xử lý khớp nguồn này.",
  ));
  card.appendChild(waDetails(
    `Kênh trong Kho khớp nguồn (${(w.channels || []).length})`,
    (w.channels || []).map((c) => ({ text: `${c.platform} / ${c.channel}`, sub: `${c.total} video · ${c.done} đã xong · ${c.pending} chờ xử lý` })),
    "Chưa có video nào trong Kho khớp nguồn này.",
  ));

  const run = waRunBlock(w);
  if (run) card.appendChild(run);

  const btn = (text, cls, fn) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `btn small ${cls}`.trim();
    b.textContent = text;
    b.addEventListener("click", fn);
    return b;
  };
  const acts = document.createElement("div");
  acts.className = "wfa-acts";
  const auto = document.createElement("label");
  auto.className = "check";
  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.checked = !!w.schedule.enabled;
  cb.autocomplete = "off";
  cb.addEventListener("change", () => waSave(w.id, { schedule: { enabled: cb.checked, mode: w.schedule.mode, every_hours: w.schedule.every_hours, at: w.schedule.at } }));
  const t = document.createElement("span");
  t.textContent = "Tự chạy";
  auto.append(cb, t);
  acts.appendChild(auto);
  const right = document.createElement("div");
  right.className = "wfa-btns";
  if (running) {
    right.appendChild(btn("Huỷ", "secondary", async () => {
      try { await fetch(`/api/workflows/${encodeURIComponent(w.id)}/run`, { method: "DELETE" }); } catch {}
      waLoad();
    }));
  } else {
    right.appendChild(btn("Chạy ngay", "", () => waRun(w)));
  }
  right.appendChild(btn(wa.editing.has(w.id) ? "Đóng" : "Sửa", "secondary", () => {
    if (wa.editing.has(w.id)) wa.editing.delete(w.id); else wa.editing.add(w.id);
    waRender();
  }));
  if (!running) right.appendChild(btn("Xoá", "secondary", () => waDelete(w)));
  acts.appendChild(right);
  card.appendChild(acts);

  if (wa.editing.has(w.id)) card.appendChild(waEditPanel(w));
  return card;
}

function waRender() {
  const box = $("wa-list");
  box.textContent = "";
  $("wa-empty").style.display = wa.list.length ? "none" : "block";
  const r = wa.ready;
  const warn = $("wa-warn");
  warn.textContent = r && !(r.editor && r.tts)
    ? "Quy trình theo lịch cần ffmpeg và edge-tts (xem tab Quy trình), máy chưa đủ nên chưa chạy được."
    : r && !r.stt
      ? "Chưa có bộ nhận dạng giọng nói: chỉ video YouTube có phụ đề chạy được, các video còn lại sẽ báo lỗi."
      : "";
  warn.style.display = warn.textContent ? "block" : "none";
  for (const w of wa.list) box.appendChild(waCard(w));
}

async function waSave(id, patch) {
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được quy trình");
    wa.list = d.workflows;
    wa.ready = d.ready;
    waRender();
    return true;
  } catch (e) {
    toast(e.message);
    waLoad();
    return false;
  }
}

async function waRun(w) {
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(w.id)}/run`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chạy được");
    toast("Đã bắt đầu chạy quy trình");
  } catch (e) {
    toast(e.message);
  }
  waLoad();
}

async function waDelete(w) {
  if (!confirm(`Xoá quy trình "${w.name}"? Video đã xử lý và kết quả đã tạo vẫn được giữ.`)) return;
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(w.id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error((await jsonOrEmpty(res)).detail || "Không xoá được");
  } catch (e) {
    toast(typeof e.message === "string" ? e.message : "Không xoá được");
  }
  waLoad();
}

(async () => {
  await Promise.all([waLoadKho(), typeof loadDubStatus === "function" ? loadDubStatus() : null, typeof loadGenres === "function" ? loadGenres() : null]);
  waLoad();
})();
