/* Trang Lịch: một nút "Chạy ngay" lấy video mới của các kênh đã bật về Kho, và tự chạy theo giờ (backend/services/tu_dong_hoa/lich.py). */

const sc = { state: null, timer: null };

async function scLoad() {
  let d;
  try {
    const res = await fetch("/api/schedule");
    d = await jsonOrEmpty(res);
    if (!res.ok) {
      $("sc-off").textContent = typeof d.detail === "string" ? d.detail : "Không đọc được lịch.";
      $("sc-off").style.display = "block";
      $("sc-body").style.display = "none";
      return;
    }
  } catch {
    return;
  }
  $("sc-off").style.display = "none";
  $("sc-body").style.display = "";
  sc.state = d;
  renderSchedule();
  clearTimeout(sc.timer);
  if (d.current && d.current.status === "running") sc.timer = setTimeout(scLoad, 1500);
}

function timeLabel(sec) {
  return new Date(sec * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
}

function countsText(o) {
  const bits = [`lưu ${o.saved}`, `bỏ qua ${o.skipped}`];
  if (o.failed) bits.push(`lỗi ${o.failed}`);
  return bits.join(", ");
}

const SC_STATUS = { queued: "đang chờ", running: "đang chạy", done: "xong", cancelled: "đã huỷ", error: "lỗi" };

function itemRow(i) {
  const row = document.createElement("div");
  row.className = "sc-item";
  const logo = logoEl(i.platform);
  if (logo) row.appendChild(logo);
  const name = document.createElement("b");
  name.textContent = i.name || "(kênh)";
  const st = document.createElement("span");
  st.className = "sc-st";
  const prog = i.status === "running" && i.total ? `${i.done}/${i.total} · ` : "";
  st.textContent = `${SC_STATUS[i.status] || i.status}${i.status === "queued" ? "" : " · " + prog + countsText(i)}`;
  row.append(name, st);
  if (i.error || (i.status === "running" && i.current)) {
    const sub = document.createElement("div");
    sub.className = "sc-sub hint";
    sub.textContent = i.status === "running" ? "Đang xử lý: " + i.current : i.error;
    row.appendChild(sub);
  }
  return row;
}

function renderStatus() {
  const box = $("sc-status");
  box.textContent = "";
  const cur = sc.state.current;
  const running = !!cur && cur.status === "running";
  $("sc-run").disabled = running;
  $("sc-cancel").hidden = !running;
  $("sc-run").querySelector("span").textContent = running ? "Đang chạy..." : "Chạy ngay";
  if (!cur) return;
  const head = document.createElement("div");
  head.className = "sc-head";
  const t = document.createElement("b");
  const when = timeLabel(cur.started_at);
  t.textContent = running
    ? `Đang chạy (${cur.trigger === "auto" ? "tự động" : "thủ công"}, bắt đầu ${when})`
    : `Lần chạy gần nhất: ${SC_STATUS[cur.status] || cur.status}, ${when}`;
  const s = document.createElement("span");
  s.className = "hint";
  s.textContent = countsText(cur);
  head.append(t, s);
  box.appendChild(head);
  for (const i of cur.items) box.appendChild(itemRow(i));
  if (cur.error) {
    const e = document.createElement("div");
    e.className = "error";
    e.style.display = "block";
    e.textContent = cur.error;
    box.appendChild(e);
  }
}

function renderChannels() {
  const box = $("sc-channels");
  box.textContent = "";
  const list = sc.state.channels;
  $("sc-empty").style.display = list.length ? "none" : "block";
  for (const c of list) {
    const row = document.createElement("div");
    row.className = "sc-chan";
    const lab = document.createElement("label");
    lab.className = "check";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = c.enabled;
    cb.autocomplete = "off";
    cb.addEventListener("change", () => scSave({ channels: { [c.profile_id]: { enabled: cb.checked } } }));
    const logo = logoEl(c.platform);
    const name = document.createElement("span");
    name.textContent = c.name || "(kênh)";
    lab.append(cb);
    if (logo) lab.appendChild(logo);
    lab.appendChild(name);
    row.appendChild(lab);
    if (c.platform === "YouTube") {
      const w = document.createElement("small");
      w.className = "hint";
      w.textContent = "YouTube thường chỉ có hình và tiếng tách riêng nên hay lỗi";
      row.appendChild(w);
    }
    const sel = document.createElement("select");
    sel.setAttribute("aria-label", "Số video mới nhất cần kiểm tra");
    sel.autocomplete = "off";
    for (const n of [10, 20, 30, 50]) {
      const o = document.createElement("option");
      o.value = String(n);
      o.textContent = `${n} video mới nhất`;
      sel.appendChild(o);
    }
    sel.value = String([10, 20, 30, 50].includes(c.limit) ? c.limit : 20);
    sel.addEventListener("change", () => scSave({ channels: { [c.profile_id]: { limit: Number(sel.value) } } }));
    row.appendChild(sel);
    box.appendChild(row);
  }
}

function renderAuto() {
  const a = sc.state.auto;
  $("sc-auto").checked = !!a.enabled;
  $("sc-mode").value = a.mode;
  $("sc-hours").value = String(a.every_hours);
  $("sc-at").value = a.at;
  $("sc-hours-l").style.display = a.mode === "interval" ? "" : "none";
  $("sc-at-l").style.display = a.mode === "daily" ? "" : "none";
  $("sc-auto-opts").style.display = "flex";
  $("sc-next").textContent = a.enabled && a.next_run ? `Lần chạy tự động tiếp theo: ${timeLabel(a.next_run)}.` : "";
}

function renderHistory() {
  const box = $("sc-history");
  box.textContent = "";
  const h = sc.state.history;
  $("sc-history-clear").hidden = !h.length;
  if (!h.length) {
    const e = document.createElement("div");
    e.className = "hint";
    e.textContent = "Chưa có lần chạy nào.";
    box.appendChild(e);
    return;
  }
  for (const r of h) {
    const row = document.createElement("div");
    row.className = "sc-hist";
    const when = document.createElement("span");
    when.textContent = timeLabel(r.started_at);
    const how = document.createElement("span");
    how.className = "hint";
    how.textContent = r.trigger === "auto" ? "Tự động" : "Thủ công";
    const res = document.createElement("span");
    res.className = "sc-st";
    res.textContent = `${SC_STATUS[r.status] || r.status} · ${r.items.length} kênh · ${countsText(r)}`;
    const x = iconButton("ui-x", "", "btn secondary small");
    x.setAttribute("aria-label", "Xoá lần chạy này khỏi lịch sử");
    x.title = "Xoá khỏi lịch sử";
    x.querySelector("span").remove();
    x.addEventListener("click", () => scHistoryDelete(r.id));
    row.append(when, how, res, x);
    box.appendChild(row);
  }
}

async function scHistoryDelete(id) {
  try {
    const res = await fetch(id ? `/api/schedule/history/${encodeURIComponent(id)}` : "/api/schedule/history", { method: "DELETE" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không xoá được");
    sc.state = d;
    renderSchedule();
  } catch (e) {
    toast(e.message);
  }
}
$("sc-history-clear").addEventListener("click", async () => {
  if (await confirmDialog("Xoá toàn bộ lịch sử lấy video? Video đã lưu trong Kho không bị ảnh hưởng.", { title: "Xoá lịch sử?", ok: "Xoá lịch sử", danger: true })) scHistoryDelete(null);
});

function renderSchedule() {
  renderStatus();
  renderChannels();
  renderAuto();
  renderHistory();
  if (typeof waRender === "function" && wa.list.length) waRender();   // cảnh báo ở thẻ quy trình phụ thuộc lịch lấy video
}

async function scSave(patch) {
  try {
    const res = await fetch("/api/schedule", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được lịch");
    sc.state = d;
    renderSchedule();
  } catch (e) {
    toast(e.message);
    scLoad();
  }
}

function autoPatch() {
  return {
    auto: {
      enabled: $("sc-auto").checked,
      mode: $("sc-mode").value,
      every_hours: Number($("sc-hours").value),
      at: $("sc-at").value || "08:00",
    },
  };
}
for (const id of ["sc-auto", "sc-mode", "sc-hours", "sc-at"]) $(id).addEventListener("change", () => scSave(autoPatch()));

$("sc-run").addEventListener("click", async () => {
  $("sc-run").disabled = true;
  try {
    const res = await fetch("/api/schedule/run", { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chạy được");
    toast("Đã bắt đầu chạy");
  } catch (e) {
    toast(e.message);
  }
  scLoad();
});

$("sc-cancel").addEventListener("click", async () => {
  try { await fetch("/api/schedule/run", { method: "DELETE" }); } catch {}
  scLoad();
});

scLoad();
