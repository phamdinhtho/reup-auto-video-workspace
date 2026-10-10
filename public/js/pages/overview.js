/* Trang Tổng quan: một nút "Chạy ngay", số liệu kho, việc đang chạy, video mới lưu và lối tắt tới các công cụ. */

const ov = { lib: null, sch: null, profiles: null, timer: null };

const OV_TOOLS = [
  ["download.html", "ui-download", "Tải video", "Dán link để xem thông tin và tải về máy."],
  ["discover.html", "ui-compass", "Khám phá", "Tìm video theo chủ đề ở Việt Nam và Trung Quốc."],
  ["saved.html", "ui-bookmark", "Kênh đã lưu", "Video mới nhất của các kênh, lưu cả kênh vào kho."],
  ["flow.html", "ui-flow", "Quy trình", "Dịch, lồng tiếng và phụ đề nhiều ngôn ngữ."],
  ["edit.html", "ui-scissors", "Chỉnh sửa", "Cắt đoạn, xoá chữ, thêm phụ đề và logo."],
  ["library.html", "ui-archive", "Kho", "File video đã lưu, xem lại, tải về, xoá."],
  ["schedule.html", "ui-clock", "Lịch", "Chạy một nút và đặt giờ tự chạy."],
];

async function ovFetch(url) {
  try {
    const res = await fetch(url);
    const d = await jsonOrEmpty(res);
    return res.ok ? d : null;
  } catch {
    return null;
  }
}

async function ovLoad() {
  [ov.lib, ov.sch, ov.profiles] = await Promise.all([ovFetch("/api/library"), ovFetch("/api/schedule"), ovFetch("/api/profiles")]);
  renderOverview();
  clearTimeout(ov.timer);
  const running = (ov.sch && ov.sch.current && ov.sch.current.status === "running")
    || (ov.lib && ((ov.lib.jobs || []).length || (ov.lib.crawls || []).length));
  if (running) ov.timer = setTimeout(ovLoad, 1500);
}

const ovTime = (sec) => new Date(sec * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
const ovCounts = (o) => `lưu ${o.saved}, bỏ qua ${o.skipped}${o.failed ? ", lỗi " + o.failed : ""}`;

function ovRow(parts) {
  const row = document.createElement("div");
  row.className = "ov-row";
  for (const p of parts) row.appendChild(p);
  return row;
}
const ovText = (tag, text, cls) => {
  const el = document.createElement(tag);
  el.textContent = text;
  if (cls) el.className = cls;
  return el;
};

function renderHero() {
  const cur = ov.sch && ov.sch.current;
  const running = !!cur && cur.status === "running";
  $("ov-dot").classList.toggle("run", running);
  $("ov-run").disabled = running || !ov.sch;
  $("ov-cancel").hidden = !running;
  $("ov-run").querySelector("span").textContent = running ? "Đang chạy..." : "Chạy ngay";
  const title = $("ov-title");
  const sub = $("ov-sub");
  if (!ov.sch) {
    title.textContent = "Lịch chưa sẵn sàng";
    sub.textContent = "Kho đang tắt (LIBRARY=0) hoặc không đọc được lịch.";
  } else if (running) {
    const done = cur.items.filter((i) => i.status === "done" || i.status === "cancelled" || i.status === "error").length;
    title.textContent = `Đang lấy video mới (${done}/${cur.items.length} kênh)`;
    sub.textContent = ovCounts(cur);
  } else if (cur) {
    title.textContent = "Sẵn sàng";
    sub.textContent = `Lần chạy gần nhất ${ovTime(cur.started_at)}: ${ovCounts(cur)}.`;
  } else if (ov.sch.history.length) {
    const h = ov.sch.history[0];
    title.textContent = "Sẵn sàng";
    sub.textContent = `Lần chạy gần nhất ${ovTime(h.started_at)}: ${ovCounts(h)}.`;
  } else {
    title.textContent = "Sẵn sàng";
    sub.textContent = "Chưa chạy lần nào. Bấm \"Chạy ngay\" để lấy video mới của các kênh đã lưu về kho.";
  }
}

function renderStats() {
  const box = $("ov-stats");
  box.textContent = "";
  const lib = ov.lib;
  const sch = ov.sch;
  const enabled = sch ? sch.channels.filter((c) => c.enabled).length : 0;
  const cards = [
    ["library.html", lib ? String(lib.count) : "–", "Video trong kho" + (lib ? ` · ${fmtBytes(lib.bytes)}` : "")],
    ["schedule.html", sch ? `${enabled}/${sch.channels.length}` : "–", "Kênh bật trong lịch"],
    ["schedule.html", sch && sch.auto.enabled && sch.auto.next_run ? ovTime(sch.auto.next_run) : "Tắt", "Lần tự chạy tiếp theo"],
    ["saved.html", ov.profiles ? String(ov.profiles.profiles.length) : "–", "Kênh đã lưu"],
  ];
  for (const [href, n, l] of cards) {
    const a = document.createElement("a");
    a.className = "ov-stat";
    a.href = href;
    a.append(ovText("span", n, "n"), ovText("span", l, "l"));
    box.appendChild(a);
  }
}

function renderRunning() {
  const box = $("ov-running");
  box.textContent = "";
  const rows = [];
  const cur = ov.sch && ov.sch.current;
  if (cur && cur.status === "running") {
    for (const i of cur.items) {
      const logo = logoEl(i.platform);
      const state = i.status === "running" ? (i.total ? `${i.done}/${i.total} · ` : "") + ovCounts(i) : i.status === "queued" ? "đang chờ" : ovCounts(i);
      rows.push(ovRow([...(logo ? [logo] : []), ovText("b", i.name || "(kênh)"), ovText("span", state, "r")]));
    }
  }
  const lib = ov.lib;
  const inRoutine = cur && cur.status === "running";
  if (lib && !inRoutine) {
    for (const c of lib.crawls || []) {
      rows.push(ovRow([ovText("b", `Lưu kênh ${c.name || ""}`), ovText("span", `${c.done}/${c.total} · ${ovCounts(c)}`, "r")]));
    }
  }
  if (lib) {
    for (const j of lib.jobs || []) {
      rows.push(ovRow([ovText("span", j.title || j.url), ovText("span", j.status === "downloading" ? `${j.percent || 0}%` : "đang lấy thông tin", "r")]));
    }
  }
  if (!rows.length) box.appendChild(ovText("div", "Không có việc nào đang chạy.", "ov-empty"));
  for (const r of rows) box.appendChild(r);
}

function renderHistoryBox() {
  const box = $("ov-history");
  box.textContent = "";
  const h = (ov.sch && ov.sch.history) || [];
  if (!h.length) box.appendChild(ovText("div", "Chưa có lần chạy nào.", "ov-empty"));
  for (const r of h.slice(0, 5)) {
    box.appendChild(ovRow([
      ovText("span", ovTime(r.started_at)),
      ovText("span", r.trigger === "auto" ? "Tự động" : "Thủ công", "hint"),
      ovText("span", `${r.items.length} kênh · ${ovCounts(r)}`, "r"),
    ]));
  }
}

function renderRecent() {
  const box = $("ov-recent");
  box.textContent = "";
  const items = ((ov.lib && ov.lib.items) || []).filter((i) => !i.missing).slice(0, 8);
  $("ov-recent-empty").style.display = items.length ? "none" : "block";
  for (const i of items) {
    const a = document.createElement("a");
    a.className = "vcard";
    a.style.textDecoration = "none";
    a.href = "library.html?open=" + encodeURIComponent(i.id);
    const tb = document.createElement("div");
    tb.className = "tb";
    if (i.has_thumb) {
      const img = document.createElement("img");
      img.alt = "";
      img.loading = "lazy";
      img.src = `/api/library/${i.id}/thumb`;
      tb.appendChild(img);
    }
    if (i.duration) tb.appendChild(ovText("span", formatDuration(i.duration), "dur"));
    const info = document.createElement("div");
    info.className = "info";
    info.append(ovText("div", i.title || "(Không có tiêu đề)", "vt"), ovText("div", [i.channel, fmtBytes(i.size)].filter(Boolean).join(" · "), "vm"));
    a.append(tb, info);
    box.appendChild(a);
  }
}

function renderTools() {
  const box = $("ov-tools");
  if (box.children.length) return;
  for (const [href, icon, title, desc] of OV_TOOLS) {
    const a = document.createElement("a");
    a.className = "ov-tool";
    a.href = href;
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "ico");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(NS, "use");
    use.setAttribute("href", `img/icons.svg?v=3#${icon}`);
    svg.appendChild(use);
    const t = document.createElement("div");
    t.append(ovText("b", title), ovText("span", desc));
    a.append(svg, t);
    box.appendChild(a);
  }
}

function renderOverview() {
  renderHero();
  renderStats();
  renderRunning();
  renderHistoryBox();
  renderRecent();
  renderTools();
}

$("ov-run").addEventListener("click", async () => {
  $("ov-run").disabled = true;
  try {
    const res = await fetch("/api/schedule/run", { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chạy được");
  } catch (e) {
    toast(e.message);
  }
  ovLoad();
});

$("ov-cancel").addEventListener("click", async () => {
  try { await fetch("/api/schedule/run", { method: "DELETE" }); } catch {}
  ovLoad();
});

// Dán link: lấy thông tin ở trang Tải video, hoặc lưu thẳng vào kho
function ovUrl() {
  const url = $("ov-url").value.trim();
  if (!url) { $("ov-url").focus(); return ""; }
  if (!detectPlatform(url)) { toast("Link chưa được hỗ trợ"); return ""; }
  return url;
}
$("ov-paste").addEventListener("submit", (e) => {
  e.preventDefault();
  const url = ovUrl();
  if (url) location.href = "download.html?url=" + encodeURIComponent(url);
});
$("ov-save").addEventListener("click", async () => {
  const url = ovUrl();
  if (!url) return;
  const btn = $("ov-save");
  const note = $("ov-note");
  btn.disabled = true;
  note.textContent = "Đang lấy thông tin...";
  try {
    const item = await librarySave(url, (st) => {
      note.textContent = st.status === "downloading" ? `Đang lưu vào kho: ${st.percent || 0}%` : "Đang lấy thông tin...";
    });
    note.textContent = "";
    note.append("✓ Đã lưu vào kho: ");
    const a = document.createElement("a");
    a.href = "library.html?open=" + encodeURIComponent(item.id);
    a.textContent = item.title || "xem trong kho";
    note.appendChild(a);
    $("ov-url").value = "";
    ovLoad();
  } catch (e) {
    note.textContent = e.message;
  } finally {
    btn.disabled = false;
  }
});

ovLoad();
