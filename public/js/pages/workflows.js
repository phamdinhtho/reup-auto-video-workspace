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

function waEditPanel(w) {
  const box = document.createElement("div");
  box.className = "wfa-edit";
  const name = document.createElement("input");
  name.className = "text-input";
  name.type = "text";
  name.maxLength = 60;
  name.value = w.name;
  name.setAttribute("aria-label", "Tên quy trình");
  name.autocomplete = "off";

  const srcLabel = document.createElement("div");
  srcLabel.className = "flabel";
  srcLabel.textContent = "Nguồn video trong Kho (không chọn gì = cả Kho)";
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
  for (const o of opts) {
    const lab = document.createElement("label");
    lab.className = "check";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = picks.has(o.key);
    cb.autocomplete = "off";
    cb.addEventListener("change", () => { if (cb.checked) picks.add(o.key); else picks.delete(o.key); });
    const t = document.createElement("span");
    t.textContent = `${o.label} (${o.n})`;
    lab.append(cb, t);
    srcBox.appendChild(lab);
  }

  const row = document.createElement("div");
  row.className = "wfa-row";
  const limitL = document.createElement("label");
  limitL.textContent = "Tối đa ";
  const limit = document.createElement("select");
  limit.autocomplete = "off";
  for (const n of [1, 3, 5, 10, 20, 50]) {
    const o = document.createElement("option");
    o.value = String(n);
    o.textContent = `${n} video mỗi lần`;
    limit.appendChild(o);
  }
  limit.value = String([1, 3, 5, 10, 20, 50].includes(w.limit) ? w.limit : 5);
  limitL.appendChild(limit);

  const mode = document.createElement("select");
  mode.autocomplete = "off";
  mode.setAttribute("aria-label", "Kiểu lịch");
  for (const [k, v] of Object.entries(WA_MODES)) {
    const o = document.createElement("option");
    o.value = k;
    o.textContent = v;
    mode.appendChild(o);
  }
  mode.value = w.schedule.mode;
  const hours = document.createElement("select");
  hours.autocomplete = "off";
  hours.setAttribute("aria-label", "Số giờ");
  for (const n of [1, 2, 3, 6, 12, 24, 48]) {
    const o = document.createElement("option");
    o.value = String(n);
    o.textContent = `mỗi ${n} giờ`;
    hours.appendChild(o);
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
  row.append(limitL, mode, hours, at);

  const acts = document.createElement("div");
  acts.className = "wfa-row";
  const save = document.createElement("button");
  save.type = "button";
  save.className = "btn small";
  save.textContent = "Lưu";
  save.addEventListener("click", async () => {
    const nm = name.value.trim();
    if (!nm) return toast("Tên quy trình không được để trống");
    const ok = await waSave(w.id, {
      name: nm, sources: [...picks], limit: Number(limit.value),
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
  box.append(name, srcLabel, srcBox, row, acts);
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

function waCard(w) {
  const card = document.createElement("div");
  card.className = "wfa";
  const running = !!w.run && w.run.status === "running";
  const o = w.options || {};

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
  chips.appendChild(waChip(o.render ? "Xuất video" : "Chỉ mp3 + phụ đề"));
  if (o.render && o.burn_subs) chips.appendChild(waChip("Phụ đề cứng"));
  if (o.genre) chips.appendChild(waChip(`Thể loại: ${o.genre}`));
  card.appendChild(chips);

  const facts = document.createElement("div");
  facts.className = "wfa-facts";
  facts.append(
    waFact("Nguồn", w.sources.length ? w.sources.map((s) => s.replace("/", " / ")).join(", ") : "Cả Kho"),
    waFact("Mỗi lần", `${w.limit} video`),
    waFact("Chờ xử lý", `${w.pending} video`),
    waFact("Lịch", waScheduleText(w)),
  );
  card.appendChild(facts);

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
  await Promise.all([waLoadKho(), typeof loadDubStatus === "function" ? loadDubStatus() : null]);
  waLoad();
})();
