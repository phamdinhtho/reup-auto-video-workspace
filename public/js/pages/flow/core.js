/* Trang Quy trình, quy trình 1: phân tích → dịch tên/mô tả → lời gốc, dịch, lồng tiếng → (chỉnh sửa) → tải. */

const wfProgress = createProgress($("wf-pbar"));          // thanh ngay trên danh sách bước của quy trình 1

/* ----- Quy trình tự động: phân tích → dịch tên/mô tả → lời gốc, dịch, lồng tiếng → (chỉnh sửa) → tải ----- */
// urlFromJob: ô link đang giữ link do "mở lại quy trình cũ" điền sẵn, không phải link người dùng muốn chạy mới
const wf = { sttJobId: null, saveJobId: null, music: null, built: false, busy: false, cancelled: false, jobId: null, result: null, edited: null, sourceId: null, info: null, urlFromJob: false };

// Phân tích link và hiện video xem trước ngay (khi dán link hoặc bấm chạy) để chắc chắn lấy được dữ liệu; nhớ kết quả theo link
let wfAnalysis = null;   // { url, promise }
function wfAnalyze(url) {
  if (wfAnalysis && wfAnalysis.url === url) return wfAnalysis.promise;
  const promise = (async () => {
    const res = await fetch("/api/analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) });
    const a = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(a.detail || "Không lấy được thông tin link");
    return a;
  })();
  const entry = { url, promise };
  wfAnalysis = entry;
  promise.catch(() => { if (wfAnalysis === entry) wfAnalysis = null; });
  return promise;
}
function wfShowPreview(a) {
  const v = $("wf-pv-video");
  if (!v.dataset.webSafe) { v.dataset.webSafe = "1"; webSafeVideo(v); }
  const src = a.libItem ? `/api/library/${encodeURIComponent(a.libItem.id)}/file`
    : a.proxy_url || (a.split && a.split.video.proxy_url) || "";
  v.poster = a.thumbnail || "";
  v.src = src;
  $("wf-pv-title").textContent = `${a.platform} · ${a.title || "(không có tiêu đề)"}`;
  $("wf-preview").hidden = false;
}
function wfHidePreview() {
  const v = $("wf-pv-video");
  v.pause();
  v.removeAttribute("src");
  v.load();
  $("wf-preview").hidden = true;
}
async function wfPreviewUrl() {
  const url = $("wf-url").value.trim();
  if (wf.busy) return;
  wfHidePreview();
  setWfError("");
  if (!url || !detectPlatform(url)) return;
  $("wf-pv-title").textContent = "";
  try {
    const a = await wfAnalyze(url);
    if ($("wf-url").value.trim() === url && !wf.busy) wfShowPreview(a);
  } catch (e) {
    if ($("wf-url").value.trim() === url && !wf.busy) setWfError(e.message);
  }
}
$("wf-url").addEventListener("paste", () => setTimeout(wfPreviewUrl, 0));
$("wf-url").addEventListener("change", wfPreviewUrl);
$("wf-url").addEventListener("input", () => { wf.urlFromJob = false; });   // người dùng tự gõ/dán thì là link muốn chạy
$("wf-paste").addEventListener("click", async () => {
  try {
    const text = await navigator.clipboard.readText();
    if (!text) return toast("Clipboard trống");
    $("wf-url").value = text.trim();
    wf.urlFromJob = false;
    wfPreviewUrl();
  } catch {
    toast("Không đọc được clipboard, hãy dán thủ công");
    $("wf-url").focus();
  }
});

function setWfError(msg) {
  $("wf-error").textContent = msg;
  $("wf-error").style.display = msg ? "block" : "none";
}

// Thanh tiến độ nhỏ trong từng bước (dùng cho bước lâu như lồng tiếng): chỉ hiện khi đang chạy và có phần trăm
const stripPct = (t) => String(t || "").replace(/\s*\d+%\s*$/, "");
function stepBar(li, state, pct) {
  let bar = li.querySelector(".wf-bar");
  let time = li.querySelector(".wf-time");
  if (!bar) {
    bar = document.createElement("div");
    bar.className = "wf-bar";
    bar.setAttribute("role", "progressbar");
    bar.setAttribute("aria-valuemin", "0");
    bar.setAttribute("aria-valuemax", "100");
    bar.appendChild(document.createElement("div"));
    time = document.createElement("div");
    time.className = "wf-time hint";
    const box = li.querySelector("div");
    box.append(bar, time);
  }
  const on = state === "run" && pct != null;
  bar.hidden = !on;
  if (on) {
    const v = Math.max(0, Math.min(100, pct));
    bar.firstChild.style.width = v + "%";
    bar.setAttribute("aria-valuenow", String(Math.round(v)));
  }
  // Đồng hồ của bước: đang chạy thì đếm giây (và ước tính thời gian còn lại nếu có phần trăm), xong thì giữ tổng thời gian
  const now = Date.now();
  if (state === "run") {
    const t = li._t || (li._t = { t0: now, tp: 0, p0: 0, pct: null });
    if (pct == null) t.tp = 0;
    else if (!t.tp || pct < t.pct) { t.tp = now; t.p0 = pct; }
    t.pct = pct;
  } else {
    const total = li._t ? Math.round((now - li._t.t0) / 1000) : 0;
    li._t = null;
    time.textContent = state === "done" && total >= 2 ? `Mất ${fmtSecs(total)}` : "";
    return;
  }
  paintStepTime(li);
}
function paintStepTime(li) {
  const t = li._t, el = li.querySelector(".wf-time");
  if (!t || !el) return;
  const now = Date.now();
  const s = Math.floor((now - t.t0) / 1000);
  let txt = s >= 1 ? `Đã chạy ${fmtSecs(s)}` : "";
  const sp = (now - t.tp) / 1000;
  if (t.tp && t.pct - t.p0 >= 3 && t.pct < 100 && sp >= 4) txt += `, còn khoảng ${fmtSecs(Math.max(1, Math.round(sp * (100 - t.pct) / (t.pct - t.p0))))}`;
  el.textContent = txt;
}
setInterval(() => {
  for (const li of document.querySelectorAll(".wf-steps li[data-state='run']")) paintStepTime(li);
}, 1000);
function wfStep(i, state, text, pct = null) {
  const li = $("wf-steps").children[i];
  li.dataset.state = state;
  const sm = li.querySelector("small");
  sm.textContent = text || "";
  sm.title = text || "";
  stepBar(li, state, pct);
}

