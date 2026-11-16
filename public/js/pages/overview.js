/* Trang Tổng quan: dải công đoạn của quy trình chuẩn cho video đang theo dõi, hàng đợi xử lý, trung tâm Thu thập
   (dán link, Tải video, Khám phá, Kênh đã lưu), số liệu, việc đang chạy của lịch và các quy trình, video mới trong Kho
   và lối tắt tới các công cụ xử lý. */

const ov = { lib: null, sch: null, profiles: null, wf: null, timer: null, focus: null, stages: null, sys: null };

const OV_TOOLS = [
  ["flow.html", "ui-flow", "Quy trình", "Dịch, lồng tiếng và phụ đề nhiều ngôn ngữ."],
  ["edit.html", "ui-scissors", "Chỉnh sửa", "Cắt đoạn, xoá chữ, thêm phụ đề và logo."],
  ["library.html", "ui-archive", "Kho", "Video gốc, thành phẩm và dọn dẹp."],
  ["schedule.html", "ui-flow", "Xử lý video", "Xử lý video trong Kho theo loại quy trình, xong thì thành Thành phẩm."],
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
  [ov.lib, ov.sch, ov.profiles, ov.wf] = await Promise.all([ovFetch("/api/library"), ovFetch("/api/schedule"), ovFetch("/api/profiles"), ovFetch("/api/workflows")]);
  renderOverview();
  ovLoadStages();
  clearTimeout(ov.timer);
  const running = (ov.sch && ov.sch.current && ov.sch.current.status === "running")
    || (ov.lib && ((ov.lib.jobs || []).length || (ov.lib.crawls || []).length))
    || (ov.wf && ov.wf.workflows.some((w) => w.run && w.run.status === "running"));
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
  $("ov-run").querySelector("span").textContent = running ? "Đang lấy video..." : "Lấy video mới";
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
    sub.textContent = "Bấm \"Lấy video mới\" để lấy video mới của các kênh đang bật trong Lịch về Kho (không xử lý). Muốn tự động cả lồng tiếng thì dùng quy trình ở tab Lịch.";
  }
}

function renderStats() {
  const box = $("ov-stats");
  box.textContent = "";
  const lib = ov.lib;
  const items = lib ? (lib.items || []).filter((i) => !i.missing) : [];
  const isProd = (i) => !!i.product || PRODUCT_PLATFORMS.includes(i.platform);
  const src = items.filter((i) => !isProd(i));
  const todo = src.filter((i) => !i.flow || i.flow.status === "error").length;
  const wfs = ov.wf ? ov.wf.workflows : null;
  const auto = wfs ? wfs.filter((w) => w.schedule && w.schedule.enabled).length : 0;
  const cards = [
    ["library.html", "ui-film", lib ? String(src.length) : "–", "Video gốc trong Kho" + (lib ? ` · ${fmtBytes(lib.bytes)}` : "")],
    ["library.html", "ui-clock", lib ? String(todo) : "–", "Chưa xử lý thành công"],
    ["library.html", "ui-package", lib ? String(items.filter(isProd).length) : "–", "Thành phẩm"],
    ["schedule.html", "ui-flow", wfs ? `${wfs.length}` : "–", `Quy trình${wfs ? ` · ${auto} tự chạy` : ""}`],
    ["saved.html", "ui-bookmark", ov.profiles ? String(ov.profiles.profiles.length) : "–", "Kênh đã lưu"],
  ];
  for (const [href, icon, n, l] of cards) {
    const a = document.createElement("a");
    a.className = "ov-stat";
    a.href = href;
    a.append(iconEl(icon, "ov-stat-ico"), ovText("span", n, "n"), ovText("span", l, "l"));
    box.appendChild(a);
  }
  const ch = $("ov-ch-count");
  if (ch) ch.textContent = ov.profiles ? `(${ov.profiles.profiles.length})` : "";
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
  for (const w of (ov.wf && ov.wf.workflows) || []) {
    const r = w.run;
    if (!r || r.status !== "running") continue;
    const items = r.items || [];
    const settled = items.filter((i) => ["done", "error", "paused", "cancelled", "skipped"].includes(i.status)).length;
    const cur2 = items.find((i) => ["preparing", "running"].includes(i.status));
    const state = r.stage || (items.length ? `video ${Math.min(settled + 1, items.length)}/${items.length}${cur2 && cur2.stage ? " · " + cur2.stage : ""}` : "đang chuẩn bị");
    rows.push(ovRow([ovText("b", `Quy trình: ${w.name}`), ovText("span", state, "r")]));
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
  const all = [];
  for (const r of (ov.sch && ov.sch.history) || []) {
    all.push({ at: r.started_at, who: r.trigger === "auto" ? "Tự động" : "Thủ công", what: `Lấy video · ${r.items.length} kênh · ${ovCounts(r)}` });
  }
  for (const w of (ov.wf && ov.wf.workflows) || []) {
    for (const h of w.history || []) {
      all.push({ at: h.started_at, who: h.trigger === "auto" ? "Tự động" : "Thủ công",
                 what: `${w.name} · xong ${h.ok}${h.failed ? `, lỗi ${h.failed}` : ""}${h.skipped ? `, bỏ qua ${h.skipped}` : ""}` });
    }
  }
  all.sort((a, b) => b.at - a.at);
  if (!all.length) box.appendChild(ovText("div", "Chưa có lần chạy nào.", "ov-empty"));
  for (const r of all.slice(0, 6)) {
    box.appendChild(ovRow([ovText("span", ovTime(r.at)), ovText("span", r.who, "hint"), ovText("span", r.what, "r")]));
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
    use.setAttribute("href", `img/icons.svg?v=4#${icon}`);
    svg.appendChild(use);
    const t = document.createElement("div");
    t.append(ovText("b", title), ovText("span", desc));
    a.append(svg, t);
    box.appendChild(a);
  }
}

// ---------- Quy trình chuẩn: dải công đoạn + video đang theo dõi + hàng đợi ----------
const OV_FLOW_TEXT = { none: "Chưa xử lý", running: "Đang xử lý", paused: "Tạm dừng", done: "Hoàn thành", error: "Lỗi" };
const ovFlow = (i) => (i.flow && i.flow.status) || "none";

// Video đang theo dõi: đang chạy → tạm dừng → lỗi → xong → video gốc mới nhất của Kho
function ovFocus() {
  const src = ((ov.lib && ov.lib.items) || []).filter((i) => !i.missing && !i.product && !PRODUCT_PLATFORMS.includes(i.platform));
  for (const st of ["running", "paused", "error", "done"]) {
    const hit = src.find((i) => ovFlow(i) === st);
    if (hit) return hit;
  }
  return src[0] || null;
}

async function ovLoadStages() {
  const item = ovFocus();
  ov.focus = item;
  ov.stages = null;
  if (item) {
    const d = await ovFetch(`/api/library/${encodeURIComponent(item.id)}/stages`);
    // Chỉ nhận kết quả nếu video đang theo dõi chưa đổi trong lúc chờ
    if (d && ov.focus === item) ov.stages = d.stages || [];
  }
  renderPipeline();
  renderCurrent();
}

function renderPipeline() {
  renderPipelineStrip($("ov-pipeline"), ov.stages);
}

function renderPreview(item) {
  const box = $("ov-preview-box");
  const pv = $("ov-preview");
  const show = !!item && !item.missing;
  box.hidden = !show;
  if (!show) {
    if (pv.dataset.id) { pv.pause(); pv.removeAttribute("src"); pv.removeAttribute("poster"); pv.load(); pv.dataset.id = ""; }
    return;
  }
  if (pv.dataset.id === item.id) return;
  pv.dataset.id = item.id;
  if (item.has_thumb) pv.poster = `/api/library/${encodeURIComponent(item.id)}/thumb`; else pv.removeAttribute("poster");
  pv.src = `/api/library/${encodeURIComponent(item.id)}/file`;
}

function renderCurrent() {
  renderPreview(ov.focus);
  const cur = $("ov-current");
  const steps = $("ov-steps");
  cur.textContent = "";
  steps.textContent = "";
  const item = ov.focus;
  if (!item) {
    cur.appendChild(ovText("div", ov.lib ? "Kho chưa có video. Dán link ở dưới để bắt đầu." : "Kho đang tắt hoặc không đọc được.", "ov-empty"));
    return;
  }
  const info = document.createElement("div");
  info.className = "ov-cur-info";
  const a = document.createElement("a");
  a.href = "library.html?open=" + encodeURIComponent(item.id);
  a.className = "ov-cur-t";
  a.textContent = item.title || "(Không có tiêu đề)";
  const st = ovFlow(item);
  info.append(a, ovText("span", [item.platform, item.channel, item.duration ? formatDuration(item.duration) : ""].filter(Boolean).join(" · "), "hint"),
              stateBadge(st, OV_FLOW_TEXT[st] || st));
  const stages = pipeGroups(ov.stages);                         // 6 yếu tố (xem pipeline-strip.js), không phải từng công đoạn
  const done = stages.filter((s) => s.state === "done").length;
  const pct = stages.length ? Math.round((done / stages.length) * 100) : 0;
  const bar = document.createElement("div");
  bar.className = "ov-bar";
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-valuenow", String(pct));
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", "100");
  const fill = document.createElement("div");
  fill.style.width = pct + "%";
  bar.appendChild(fill);
  const row = ovText("div", stages.length ? `Tiến độ ${done}/${stages.length} bước` : "Chưa có công đoạn nào được ghi nhận", "ov-bar-l");
  if (stages.length) row.appendChild(ovText("b", pct + "%"));
  cur.append(info, bar, row);
  // Chỉ phô ra các bước CÓ Ý NGHĨA: đã xong, đang chạy, lỗi, cần làm lại, và hai bước chờ kế tiếp. 13 dòng "Chờ xử lý" liền nhau là nhiễu, che mất bước đang cần chú ý;
  // phần còn lại (bước chờ xa hơn, bước không dùng với quy trình này) gập vào một dòng "Xem N bước còn lại".
  const dong = (s) => {
    const li = document.createElement("li");
    li.dataset.state = s.state;
    li.append(ovText("span", s.label), ovText("small", PIPE_STATE_TEXT[s.state] || s.state));
    return li;
  };
  let choHienThi = 2;
  const hien = [], gap = [];
  for (const s of stages) {
    if (["done", "running", "failed", "stale"].includes(s.state) || (s.state === "pending" && choHienThi-- > 0)) hien.push(s); else gap.push(s);
  }
  for (const s of hien) steps.appendChild(dong(s));
  if (gap.length) {
    const li = document.createElement("li");
    li.className = "ov-steps-more";
    const det = document.createElement("details");
    det.open = !!ov.buocConMo;                                   // khung này dựng lại mỗi lần thăm dò (1,5 giây khi có việc chạy): nhớ người dùng đang mở hay đóng
    det.addEventListener("toggle", () => { ov.buocConMo = det.open; });
    const sum = document.createElement("summary");
    sum.textContent = `Xem ${gap.length} bước còn lại`;
    const ul = document.createElement("ul");
    for (const s of gap) ul.appendChild(dong(s));
    det.append(sum, ul);
    li.appendChild(det);
    steps.appendChild(li);
  }
}

function renderQueue() {
  const box = $("ov-queue");
  box.textContent = "";
  const todo = ((ov.lib && ov.lib.items) || []).filter((i) => !i.missing && !i.product && !PRODUCT_PLATFORMS.includes(i.platform) && ovFlow(i) !== "done");
  // đang chạy lên trước, rồi tạm dừng/lỗi, rồi chưa xử lý
  const rank = { running: 0, paused: 1, error: 2, none: 3 };
  todo.sort((a, b) => (rank[ovFlow(a)] ?? 4) - (rank[ovFlow(b)] ?? 4));
  if (!todo.length) {
    box.appendChild(ovText("div", ov.lib ? "Không có video nào đang chờ xử lý." : "Kho đang tắt hoặc không đọc được.", "ov-empty"));
    return;
  }
  for (const i of todo.slice(0, 6)) {
    const a = document.createElement("a");
    a.className = "ov-q-row";
    a.href = "library.html?open=" + encodeURIComponent(i.id);
    const st = ovFlow(i);
    a.append(ovText("span", i.title || "(Không có tiêu đề)", "ov-q-t"), ovText("span", i.channel || i.platform || "", "hint ov-q-c"), stateBadge(st, OV_FLOW_TEXT[st] || st));
    box.appendChild(a);
  }
  if (todo.length > 6) box.appendChild(ovText("div", `và ${todo.length - 6} video khác`, "hint ov-q-more"));
}

// Thông tin hệ thống: công cụ cần cho quy trình đã sẵn sàng chưa (đọc từ các endpoint trạng thái có sẵn)
async function ovLoadSystem() {
  const [edit, dub, tr] = await Promise.all([ovFetch("/api/edit/status"), ovFetch("/api/dub/status"), ovFetch("/api/translate/status")]);
  ov.sys = { edit, dub, tr };
  renderSystem();
}

function renderSystem() {
  if (!ov.sys) return;
  const { edit, dub, tr } = ov.sys;
  const box = $("ov-sys");
  box.textContent = "";
  const trMode = { api: "AI (API key)", chatgpt: "ChatGPT (web chat)", webchat: "DeepSeek (web chat)" };
  const rows = [
    ["ffmpeg (dựng, chỉnh sửa)", edit ? (edit.enabled ? "ok" : "off") : "unknown", edit ? (edit.enabled ? "Sẵn sàng" : "Chưa có") : "Không đọc được"],
    ["Giọng đọc (edge-tts)", dub ? (dub.tts ? "ok" : "off") : "unknown", dub ? (dub.tts ? "Sẵn sàng" : "Chưa cài") : "Không đọc được"],
    ["Giọng tiếng Việt (VieNeu)", dub ? (dub.vieneu ? "ok" : "off") : "unknown", dub ? (dub.vieneu ? "Sẵn sàng" : "Chưa cấu hình (dùng edge-tts)") : "Không đọc được"],
    ["Nhận dạng giọng nói", dub ? (dub.stt_api ? "ok" : dub.whisper && dub.model ? "ok" : "off") : "unknown",
      dub ? (dub.stt_api ? "API ngoài" : dub.whisper && dub.model ? `whisper ${dub.model_name || ""}`.trim() : "Chưa có") : "Không đọc được"],
    ["Dịch", tr ? (tr.mode === "none" ? "off" : tr.warning ? "warn" : "ok") : "unknown", tr ? (tr.mode === "none" ? "Chưa bật AI dịch" : tr.warning ? "AI dịch vừa lỗi" : trMode[tr.mode] || tr.current_name || "AI") : "Không đọc được"],
    ["Dung lượng Kho", "ok", ov.lib ? fmtBytes(ov.lib.bytes) : "–"],
  ];
  for (const [name, state, text] of rows) {
    const dot = ovText("span", "", "ov-sys-dot");
    dot.dataset.state = state;
    box.appendChild(ovRow([dot, ovText("span", name), ovText("span", text, "r")]));
  }
}

function renderOverview() {
  renderSystem();
  renderQueue();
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
// "Lưu vào kho": mở khối dán link tải xuống (không phân tích video); "Tự động" là cách cũ
$("ov-save").addEventListener("click", () => {
  const url = ovUrl();
  if (!url) return;
  const box = $("ov-lib");
  if (!box.hidden) { box.hidden = true; return; }
  $("ov-meta-title").value = "";
  bindLibraryLinkPanel(
    { link: $("ov-link"), save: $("ov-link-save"), auto: $("ov-link-auto"), snap: $("ov-snap"), note: $("ov-lib-note") },
    {
      url, key: detectPlatform(url), have: false,
      meta: () => ({ title: $("ov-meta-title").value.trim() }),
      onSaved: (item) => {
        const note = $("ov-note");
        note.textContent = "";
        note.append("✓ Đã lưu vào kho: ");
        const a = document.createElement("a");
        a.href = "library.html?open=" + encodeURIComponent(item.id);
        a.textContent = item.title || "xem trong kho";
        note.appendChild(a);
        $("ov-url").value = "";
        ovLoad();
      },
    },
  );
  box.hidden = false;
  $("ov-link").focus();
});

// ---------- Cần chú ý: việc cần người để mắt tới (video lỗi/tạm dừng, Studio lỗi, cookie, ổ đĩa) ----------
const OV_ATTN_EVERY = 30000;   // ms

function renderAttention(d) {
  const box = $("ov-attn");
  const list = $("ov-attn-list");
  list.textContent = "";
  const entries = (d && d.entries) || [];
  box.hidden = !entries.length;
  if (!entries.length) return;
  $("ov-attn-n").textContent = d.errors ? `${d.errors} lỗi · ${entries.length} mục` : `${entries.length} mục`;
  for (const e of entries) {
    const li = document.createElement("li");
    li.className = "ov-attn-item";
    li.dataset.level = e.level;
    li.append(ovText("b", e.title));
    if (e.detail) li.append(ovText("span", e.detail));
    if (e.action && (e.href || e.do)) {
      let act;
      if (e.href) {
        act = document.createElement("a");
        act.href = e.href;
      } else {
        act = document.createElement("button");
        act.type = "button";
        // Chỉ có một hành động giao diện: mở hộp Cài đặt (nơi nhập/đăng nhập lại cookie)
        if (e.do === "settings") act.addEventListener("click", () => { const b = $("settings-btn"); if (b) b.click(); });
      }
      act.className = "btn secondary small";
      act.textContent = e.action;
      li.append(act);
    }
    list.appendChild(li);
  }
}

async function ovLoadAttention() {
  const d = await ovFetch("/api/attention");
  if (d) renderAttention(d);          // lỗi mạng thì giữ nguyên khối đang hiện
}
setInterval(() => { if (!document.hidden) ovLoadAttention(); }, OV_ATTN_EVERY);
document.addEventListener("visibilitychange", () => { if (!document.hidden) ovLoadAttention(); });

webSafeVideo($("ov-preview"));
ovLoad();
ovLoadSystem();
ovLoadAttention();
