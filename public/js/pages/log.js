/* Trang Nhật ký lỗi: GET /api/errors (lỗi gom từ Kho, quy trình, lịch, lưu kênh) + khối chẩn đoán để sao chép. Chữ từ máy chủ
   luôn gán bằng textContent. */
const logState = { events: [], kinds: {}, diagnostics: "" };

const logTime = (sec) => (sec ? new Date(sec * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "không rõ giờ");

async function logLoad() {
  $("log-note").textContent = "Đang tải...";
  try {
    const res = await fetch("/api/errors");
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không đọc được nhật ký");
    logState.events = d.events || [];
    logState.kinds = d.kinds || {};
    logState.diagnostics = d.diagnostics || "";
    logFillKinds();
    logRender();
  } catch (e) {
    $("log-note").textContent = e.message;
  }
}

function logFillKinds() {
  const sel = $("log-kind");
  const cur = sel.value;
  sel.textContent = "";
  const all = document.createElement("option");
  all.value = "";
  all.textContent = "Tất cả loại";
  sel.appendChild(all);
  for (const [k, label] of Object.entries(logState.kinds)) {
    const n = logState.events.filter((e) => e.kind === k).length;
    const o = document.createElement("option");
    o.value = k;
    o.textContent = `${label} (${n})`;
    sel.appendChild(o);
  }
  sel.value = [...sel.options].some((o) => o.value === cur) ? cur : "";
}

function logRender() {
  const kind = $("log-kind").value;
  const q = $("log-q").value.trim().toLowerCase();
  const rows = logState.events.filter((e) => (!kind || e.kind === kind) && (!q || `${e.title} ${e.detail} ${e.by}`.toLowerCase().includes(q)));
  const list = $("log-list");
  list.textContent = "";
  for (const e of rows) {
    const li = document.createElement("li");
    li.className = "log-row";
    li.dataset.kind = e.kind;
    const head = document.createElement("div");
    head.className = "log-head";
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = logState.kinds[e.kind] || e.kind;
    const t = document.createElement(e.href ? "a" : "b");
    if (e.href) t.href = e.href;
    t.className = "log-title";
    t.textContent = e.title || "(không có tiêu đề)";
    const when = document.createElement("time");
    when.className = "hint";
    when.textContent = logTime(e.at);
    head.append(badge, t, when);
    const detail = document.createElement("div");
    detail.className = "log-detail";
    detail.textContent = e.by ? `${e.detail} (${e.by})` : e.detail;
    li.append(head, detail);
    list.appendChild(li);
  }
  $("log-empty").hidden = rows.length > 0;
  $("log-note").textContent = logState.events.length ? `${rows.length}/${logState.events.length} lỗi` : "";
}

async function logCopy() {
  const text = logState.diagnostics;
  if (!text) return toast("Chưa có chẩn đoán để sao chép");
  try {
    await navigator.clipboard.writeText(text);
    toast("✓ Đã sao chép chẩn đoán");
  } catch {
    // Trang http (không phải localhost an toàn) hoặc bị chặn clipboard: chọn sẵn chữ để bấm Ctrl+C
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.className = "log-fallback";
    ta.readOnly = true;
    $("log-note").after(ta);
    ta.focus();
    ta.select();
    toast("Chọn sẵn chẩn đoán, bấm Ctrl + C để sao chép");
  }
}

$("log-kind").addEventListener("change", logRender);
$("log-q").addEventListener("input", logRender);
$("log-reload").addEventListener("click", logLoad);
$("log-copy").addEventListener("click", logCopy);
logLoad();
