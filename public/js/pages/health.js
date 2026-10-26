/* Trang Kiểm tra tính năng: GET /api/health/checks lấy danh sách, rồi POST /api/health/run/{id} chạy từng kiểm tra (song song
   vài cái một lúc). Chữ từ máy chủ luôn gán bằng textContent. Kết quả lần chạy trước nhớ ở localStorage để báo cái nào mới hỏng. */
const HC_LAST_KEY = "clipnest-health-last";
const HC_SAMPLES_KEY = "clipnest-health-samples";
const HC_CONCURRENCY = 4;
const HC_TIMEOUT_MS = 120000;
const HC_STATUS = {
  idle: { text: "Chưa chạy", icon: "ui-clock" },
  queued: { text: "Đang chờ", icon: "ui-clock" },
  running: { text: "Đang thử", icon: "ui-refresh" },
  ok: { text: "Ổn", icon: "ui-check" },
  warn: { text: "Cần chú ý", icon: "ui-alert" },
  fail: { text: "Lỗi", icon: "ui-x" },
  skip: { text: "Bỏ qua", icon: "ui-info" },
};
const HC_BAD = ["warn", "fail"];

const hc = { groups: [], checks: [], results: {}, running: false, samples: {}, runAt: 0 };

function hcLoadStore(key) {
  try {
    return JSON.parse(localStorage.getItem(key) || "null");
  } catch {
    return null;
  }
}

function hcSaveStore(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {}
}

const hcTime = (ms) => new Date(ms).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
const hcCheck = (id) => hc.checks.find((c) => c.id === id);

function hcBadge(status) {
  const s = HC_STATUS[status] || HC_STATUS.idle;
  const b = document.createElement("span");
  b.className = "hc-badge";
  b.dataset.status = status;
  b.append(iconEl(s.icon, "badge-ico"), document.createTextNode(s.text));
  return b;
}

/* ---------- dựng danh sách ---------- */
function hcBuild() {
  const box = $("hc-groups");
  box.textContent = "";
  for (const g of hc.groups) {
    const items = hc.checks.filter((c) => c.group === g.id);
    if (!items.length) continue;
    const sec = document.createElement("section");
    sec.className = "hc-group";
    sec.dataset.group = g.id;
    const h = document.createElement("h3");
    h.className = "hc-group-h";
    const t = document.createElement("span");
    t.textContent = g.label;
    const n = document.createElement("span");
    n.className = "hc-group-n hint";
    h.append(t, n);
    const ul = document.createElement("ul");
    ul.className = "hc-list";
    for (const c of items) ul.appendChild(hcRowEl(c));
    sec.append(h, ul);
    box.appendChild(sec);
  }
  hcRenderAll();
}

function hcRowEl(c) {
  const li = document.createElement("li");
  li.className = "hc-row";
  li.dataset.id = c.id;
  const head = document.createElement("div");
  head.className = "hc-head";
  const name = document.createElement("b");
  name.className = "hc-name";
  name.textContent = c.name;
  if (c.deep) {
    const tag = document.createElement("span");
    tag.className = "hc-deep-tag hint";
    tag.textContent = "có kiểm tra sâu";
    name.append(" ", tag);
  }
  const ms = document.createElement("span");
  ms.className = "hc-ms hint";
  head.append(hcBadge("idle"), name, ms);
  const detail = document.createElement("div");
  detail.className = "hc-detail";
  const hint = document.createElement("div");
  hint.className = "hc-hint";
  li.append(head, detail, hint);
  return li;
}

function hcStatusOf(id) {
  return hc.results[id]?.status || "idle";
}

function hcRenderRow(id) {
  const li = document.querySelector(`.hc-row[data-id="${CSS.escape(id)}"]`);
  if (!li) return;
  const r = hc.results[id] || {};
  const status = r.status || "idle";
  li.dataset.status = status;
  const head = li.querySelector(".hc-head");
  head.firstElementChild.replaceWith(hcBadge(status));
  li.querySelector(".hc-ms").textContent = r.ms ? (r.ms >= 1000 ? `${(r.ms / 1000).toFixed(1)}s` : `${r.ms}ms`) : "";
  li.querySelector(".hc-detail").textContent = r.detail || "";
  const hint = li.querySelector(".hc-hint");
  hint.textContent = r.hint && HC_BAD.includes(status) ? `Cách xử lý: ${r.hint}` : "";
}

function hcRenderAll() {
  for (const c of hc.checks) hcRenderRow(c.id);
  hcRenderSummary();
}

function hcRenderSummary() {
  const counts = { ok: 0, warn: 0, fail: 0, skip: 0 };
  for (const c of hc.checks) {
    const s = hcStatusOf(c.id);
    if (s in counts) counts[s]++;
  }
  const done = counts.ok + counts.warn + counts.fail + counts.skip;
  const box = $("hc-summary");
  box.hidden = done === 0;
  box.textContent = "";
  for (const [status, n] of Object.entries(counts)) {
    const chip = document.createElement("span");
    chip.className = "hc-chip";
    chip.dataset.status = status;
    chip.textContent = `${HC_STATUS[status].text}: ${n}`;
    box.appendChild(chip);
  }
  for (const g of hc.groups) {
    const bad = hc.checks.filter((c) => c.group === g.id && HC_BAD.includes(hcStatusOf(c.id))).length;
    const el = document.querySelector(`.hc-group[data-group="${g.id}"] .hc-group-n`);
    if (el) el.textContent = bad ? `${bad} mục chưa ổn` : done ? "ổn" : "";
  }
  $("hc-copy").disabled = done === 0 || hc.running;
}

/* ---------- chạy ---------- */
async function hcCall(c) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), HC_TIMEOUT_MS);
  const fail = (detail) => ({ id: c.id, status: "fail", detail, hint: "", ms: 0 });
  try {
    const body = { sau: !!(c.deep && $("hc-deep").checked), url: (c.platform && hc.samples[c.platform]) || "" };
    const res = await fetch(`/api/health/run/${encodeURIComponent(c.id)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: ctl.signal,
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) return fail(typeof d.detail === "string" ? d.detail : `Máy chủ trả mã ${res.status}`);
    return d;
  } catch (e) {
    return fail(e.name === "AbortError" ? "Quá 2 phút không có kết quả: kiểm tra này bị treo." : "Không gọi được máy chủ AutoReup (đã tắt hoặc đang khởi động lại?).");
  } finally {
    clearTimeout(timer);
  }
}

async function hcRun() {
  if (hc.running || !hc.checks.length) return;
  hc.running = true;
  hc.runAt = Date.now();
  const prev = hcLoadStore(HC_LAST_KEY);
  hc.results = {};
  for (const c of hc.checks) hc.results[c.id] = { status: "queued" };
  $("hc-run").disabled = true;
  $("hc-diff").hidden = true;
  $("hc-note").textContent = "";
  hcRenderAll();
  const progress = mainProgress.start("Đang kiểm tra...");
  const queue = [...hc.checks];
  const total = queue.length;
  let finished = 0;
  const worker = async () => {
    for (let c = queue.shift(); c; c = queue.shift()) {
      hc.results[c.id] = { status: "running" };
      hcRenderRow(c.id);
      hc.results[c.id] = await hcCall(c);
      finished++;
      hcRenderRow(c.id);
      hcRenderSummary();
      progress.set(`Đã xong ${finished}/${total} kiểm tra`, (finished / total) * 100);
    }
  };
  await Promise.all(Array.from({ length: Math.min(HC_CONCURRENCY, total) }, worker));
  progress.end("Kiểm tra xong");
  hc.running = false;
  $("hc-run").disabled = false;
  hcRenderSummary();
  const now = {};
  for (const c of hc.checks) now[c.id] = hcStatusOf(c.id);
  hcShowDiff(prev, now);
  hcSaveStore(HC_LAST_KEY, { at: hc.runAt, status: now });
  const bad = Object.values(now).filter((s) => HC_BAD.includes(s)).length;
  $("hc-note").textContent = bad ? `${bad} mục chưa ổn, xem các dòng được tô màu bên dưới.` : "Mọi tính năng đã kiểm tra đều ổn.";
}

function hcShowDiff(prev, now) {
  const box = $("hc-diff");
  if (!prev || !prev.status) {
    box.hidden = true;
    return;
  }
  const isBad = (s) => HC_BAD.includes(s);
  const names = (ids) => ids.map((id) => hcCheck(id)?.name || id).join(", ");
  const worse = Object.keys(now).filter((id) => isBad(now[id]) && prev.status[id] && !isBad(prev.status[id]));
  const fixed = Object.keys(now).filter((id) => !isBad(now[id]) && isBad(prev.status[id]));
  const lines = [`So với lần chạy trước (${hcTime(prev.at)}):`];
  if (worse.length) lines.push(`Mới chưa ổn: ${names(worse)}.`);
  if (fixed.length) lines.push(`Đã ổn lại: ${names(fixed)}.`);
  if (!worse.length && !fixed.length) lines.push("Không có thay đổi.");
  box.textContent = lines.join(" ");
  box.dataset.tone = worse.length ? "bad" : "good";
  box.hidden = false;
}

/* ---------- báo cáo ---------- */
function hcReport() {
  const lines = [`Kiểm tra tính năng AutoReup, ${hcTime(hc.runAt || Date.now())}`];
  const mark = { ok: "ỔN", warn: "CẦN CHÚ Ý", fail: "LỖI", skip: "BỎ QUA" };
  for (const g of hc.groups) {
    const items = hc.checks.filter((c) => c.group === g.id && hc.results[c.id]?.status in mark);
    if (!items.length) continue;
    lines.push("", `## ${g.label}`);
    for (const c of items) {
      const r = hc.results[c.id];
      lines.push(`- [${mark[r.status]}] ${c.name}: ${r.detail}${r.hint && HC_BAD.includes(r.status) ? ` (Cách xử lý: ${r.hint})` : ""}`);
    }
  }
  return lines.join("\n");
}

async function hcCopy() {
  const text = hcReport();
  try {
    await navigator.clipboard.writeText(text);
    toast("✓ Đã sao chép báo cáo");
  } catch {
    // Không có clipboard (trang http thường hoặc bị chặn): chọn sẵn chữ để bấm Ctrl+C
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.className = "log-fallback";
    ta.readOnly = true;
    $("hc-note").after(ta);
    ta.focus();
    ta.select();
    toast("Chọn sẵn báo cáo, bấm Ctrl + C để sao chép");
  }
}

/* ---------- video mẫu ---------- */
function hcBuildSamples() {
  const list = $("hc-sample-list");
  list.textContent = "";
  hc.samples = hcLoadStore(HC_SAMPLES_KEY) || {};
  for (const c of hc.checks.filter((x) => x.platform)) {
    const row = document.createElement("label");
    row.className = "hc-sample";
    const name = document.createElement("span");
    name.textContent = c.platform;
    const input = document.createElement("input");
    input.type = "url";
    input.className = "text-input";
    input.autocomplete = "off";
    input.placeholder = `Link video ${c.platform} (để trống: dùng video trong Kho hoặc mẫu có sẵn)`;
    input.setAttribute("aria-label", `Link video mẫu ${c.platform}`);
    input.value = hc.samples[c.platform] || "";
    input.addEventListener("input", () => {
      const v = input.value.trim();
      if (v) hc.samples[c.platform] = v;
      else delete hc.samples[c.platform];
      hcSaveStore(HC_SAMPLES_KEY, hc.samples);
    });
    row.append(name, input);
    list.appendChild(row);
  }
}

/* ---------- khởi động ---------- */
async function hcInit() {
  try {
    const res = await fetch("/api/health/checks");
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không đọc được danh sách kiểm tra");
    hc.groups = d.groups || [];
    hc.checks = d.checks || [];
  } catch (e) {
    $("hc-note").textContent = e.message;
    $("hc-run").disabled = true;
    return;
  }
  hcBuildSamples();
  hcBuild();
  const last = hcLoadStore(HC_LAST_KEY);
  $("hc-note").textContent = last?.at ? `Lần chạy trước: ${hcTime(last.at)}. Bấm "Chạy kiểm tra" để chạy lại.` : 'Chưa chạy lần nào. Bấm "Chạy kiểm tra".';
}

$("hc-run").addEventListener("click", hcRun);
$("hc-copy").addEventListener("click", hcCopy);
$("hc-only-bad").addEventListener("change", () => $("hc-groups").classList.toggle("only-bad", $("hc-only-bad").checked));
hcInit();
