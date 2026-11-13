/* Trang Quy trình, quy trình 1: phân tích → dịch tên/mô tả → lời gốc, dịch, lồng tiếng → (chỉnh sửa) → tải. */

const wfProgress = createProgress($("wf-pbar"));          // thanh ngay trên danh sách bước của quy trình 1

/* ----- Quy trình tự động: phân tích → dịch tên/mô tả → lời gốc, dịch, lồng tiếng → (chỉnh sửa) → tải ----- */
const wf = { sttJobId: null, music: null, built: false, busy: false, cancelled: false, jobId: null, result: null, edited: null, sourceId: null, info: null };

// Khung hình theo tỉ lệ rộng:cao ("9:16 · dọc")
function wfAspectText(w, h) {
  if (!w || !h) return "";
  const g = (x, y) => (y ? g(y, x % y) : x);
  const d = g(w, h);
  const r = `${w / d}:${h / d}`;
  const shown = ["16:9", "9:16", "4:3", "3:4", "1:1", "21:9"].includes(r) ? r : (w / h).toFixed(2) + ":1";
  return `${shown} · ${w > h ? "ngang" : w < h ? "dọc" : "vuông"}`;
}

// Thẻ thông tin video: ảnh bìa, tên, rồi bảng thuộc tính. Dữ liệu từ Kho (a.libItem) hoặc từ kết quả phân tích link.
function wfFillPreviewCard(a) {
  const q = a.libItem || {};
  const thumb = $("wf-pv-thumb");
  thumb.hidden = !a.thumbnail;
  if (a.thumbnail) thumb.src = a.thumbnail;
  $("wf-pv-title").textContent = a.title || "(không có tiêu đề)";
  const w = q.width || null, h = q.height || null;
  const short = w && h ? Math.min(w, h) : a.download_height || null;
  const facts = [
    ["Nền tảng", a.platform],
    ["Kênh", q.channel],
    ["Thời lượng", (a.duration || q.duration) ? formatDuration(a.duration || q.duration) : ""],
    ["Khung hình", wfAspectText(w, h)],
    ["Độ phân giải", w && h ? `${w}×${h} (${short}p)` : short ? `${short}p` : ""],
    ["Lời gốc", q.src_lang ? `Tiếng ${SRC_LANG_NAMES[q.src_lang] || q.src_lang}${q.src_lang_by === "platform" ? " (theo nền tảng)" : ""}` : ""],
    ["Phụ đề trên hình", q.hard_subs ? "Có" + (q.hard_sub_lang ? ` · tiếng ${SRC_LANG_NAMES[q.hard_sub_lang] || q.hard_sub_lang}` : "") : ""],
    ["Dung lượng", q.size ? fmtBytes(q.size) : ""],
  ].filter(([, v]) => v);
  const dl = $("wf-pv-facts");
  dl.textContent = "";
  for (const [k, v] of facts) {
    const row = document.createElement("div");
    const dt = document.createElement("dt");
    dt.textContent = k;
    const dd = document.createElement("dd");
    dd.textContent = v;
    row.append(dt, dd);
    dl.appendChild(row);
  }
}

function wfShowPreview(a) {
  const v = $("wf-pv-video");
  if (!v.dataset.webSafe) { v.dataset.webSafe = "1"; webSafeVideo(v); }
  const src = a.libItem ? `/api/library/${encodeURIComponent(a.libItem.id)}/file`
    : a.proxy_url || (a.split && a.split.video.proxy_url) || "";
  v.poster = a.thumbnail || "";
  v.src = src;
  wfFillPreviewCard(a);
  $("wf-preview").hidden = false;
}
function wfHidePreview() {
  const v = $("wf-pv-video");
  v.pause();
  v.removeAttribute("src");
  v.load();
  $("wf-preview").hidden = true;
}
// Nút chỉ có biểu tượng: đổi biểu tượng và tên (tooltip + aria-label) cùng lúc
function wfSetBtnIcon(btn, icon, label) {
  btn.textContent = "";
  btn.appendChild(iconEl(icon));
  btn.title = label;
  btn.setAttribute("aria-label", label);
}

// Giải thích dài của các tuỳ chọn (.hint[data-tip]) thu thành biểu tượng (i) cạnh nhãn: rê chuột để xem nhanh, bấm để mở/đóng đoạn giải thích
// ngay dưới tuỳ chọn. Không có JS thì giải thích vẫn hiện đủ.
function wfTipify(root) {
  for (const hint of (root || document).querySelectorAll(".hint[data-tip]")) {
    if (hint.dataset.tipDone) continue;
    hint.dataset.tipDone = "1";
    const host = hint.previousElementSibling;
    if (!host) continue;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "tip";
    b.title = hint.textContent.trim();
    b.setAttribute("aria-label", "Giải thích");
    b.setAttribute("aria-expanded", "false");
    b.appendChild(iconEl("ui-info"));
    b.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      hint.hidden = !hint.hidden;
      b.setAttribute("aria-expanded", String(!hint.hidden));
    });
    (host.querySelector(".flabel") || host).appendChild(b);
    hint.hidden = true;
  }
}

function setWfError(msg) {
  $("wf-error").textContent = msg;
  $("wf-error").style.display = msg ? "block" : "none";
}

// Bỏ tiến trình, kết quả và lỗi của video trước (khi người dùng chọn video khác chưa chạy) để dữ liệu cũ không nằm lại.
// Chỉ làm khi không có quy trình nào đang chạy.
function wfResetView() {
  if (wf.busy) return;
  if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
  wf.result = wf.edited = wf.sourceId = wf.info = null;
  $("wf-result").textContent = "";
  for (let i = 0; i < $("wf-steps").children.length; i++) wfStep(i, "pending", "");
  $("wf-steps").hidden = true;
  $("wf-pbar").hidden = true;
  setWfError("");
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
    const giu = state === "done" && !li._t;                 // dòng gộp nhiều bước: bước sau xong mà chưa chạy đoạn nào thì giữ thời gian của bước trước
    li._t = null;
    if (!giu) time.textContent = state === "done" && total >= 2 ? `Mất ${fmtSecs(total)}` : "";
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
// Vị trí các bước trong #wf-steps (flow.html). Lồng tiếng chạy một tác vụ trên server nhưng hiện thành bốn bước con
// (dịch lời → đọc giọng → dựng video → kiểm tra) theo chữ tiến độ của tác vụ.
// 13/11/2026: gộp 13 bước thành 8 dòng (+ Đăng ẩn). Các bước chung một dòng chạy NỐI TIẾP nhau nên dòng hiện trạng thái và chữ của bước ghi sau cùng:
// SAVE + TRANSCRIPT + LANG = "Nhận video và lấy lời thoại", META + TRANSLATE = "Dịch tên, mô tả và lời thoại" (cây con của dịch nằm ở dòng này), QC + DONE = "Kiểm tra và hoàn thành".
// Mọi chỗ dùng chỉ số bước PHẢI đi qua bảng này, không viết số cứng.
const WF_STEP = { SAVE: 0, TRANSCRIPT: 0, LANG: 0, REVIEW: 1, META: 2, TRANSLATE: 2, VOICE: 3, RENDER: 4, EDIT: 5, QC: 6, DONE: 6, THUMB: 7, PUBLISH: 8 };

function wfDubIndex(text) {
  const t = String(text || "").toLowerCase();
  if (t.includes("kiểm tra thành phẩm")) return WF_STEP.QC;
  if (/chỉnh sửa tự động|bản chỉnh sửa đã lưu/.test(t)) return WF_STEP.EDIT;
  if (/xuất video|ghép các bản|ghép hình|mặt nạ che|vẽ phụ đề|mã hoá video|đóng gói|xuất tiếng gốc|đã dựng trước/.test(t)) return WF_STEP.RENDER;
  if (/đọc bằng giọng|rút gọn|ghép vào mốc|trộn nhạc|chuẩn hoá/.test(t)) return WF_STEP.VOICE;
  if (t.includes("dịch")) return WF_STEP.TRANSLATE;
  return null;
}

// Bước con: mỗi bước chính hiện thêm cây con dựng từ chữ tiến độ server gửi về (không cần server đổi gì):
// bước → ngôn ngữ (cấp 2, khi chạy nhiều ngôn ngữ song song) → giai đoạn nhỏ như "đang dịch nháp 120/334 dòng" (cấp 3, có thanh nhỏ khi có n/N).
// Giai đoạn mới xuất hiện thì giai đoạn trước đánh dấu xong. Chữ chỉ gán bằng textContent.
const wfSubs = {};   // {chỉ số bước: [{name, state, phases: [{key, text, state, frac}]}]}; name = null khi không có ngôn ngữ

const wfSubKey = (t) => String(t || "").replace(/\d+\s*\/\s*\d+/g, "").replace(/\d+(?:[.,]\d+)?%?/g, "").replace(/\s+/g, " ").trim();

function wfSubNote(i, name, text) {
  const t = stripPct(text);
  if (!t) return;
  const list = wfSubs[i] || (wfSubs[i] = []);
  let g = list.find((x) => x.name === name);
  if (!g) { g = { name, state: "run", phases: [] }; list.push(g); }
  g.state = "run";
  const key = wfSubKey(t);
  const last = g.phases[g.phases.length - 1];
  const m = /(\d+)\s*\/\s*(\d+)/.exec(t);
  const frac = m && +m[2] > 0 ? Math.min(1, +m[1] / +m[2]) : null;
  if (last && last.key === key) { last.text = t; last.frac = frac; last.state = "run"; }
  else {
    if (last) last.state = "done";
    g.phases.push({ key, text: t, state: "run", frac });
  }
  wfSubsPaint(i);
}

// Đổi trạng thái mọi nhóm/giai đoạn đang chạy của một bước (xong hoặc lỗi), giữ danh sách để xem lại
function wfSubsSettle(i, state) {
  const list = wfSubs[i];
  if (!list) return;
  for (const g of list) {
    if (g.state === "run") g.state = state;
    for (const p of g.phases) if (p.state === "run") p.state = state;
  }
  wfSubsPaint(i);
}

function wfSubsClear(i) {
  if (!wfSubs[i]) return;
  delete wfSubs[i];
  const li = $("wf-steps").children[i];
  const ul = li && li.querySelector(".wf-subs");
  if (ul) ul.remove();
}

function wfSubsPaint(i) {
  const li = $("wf-steps").children[i];
  const list = wfSubs[i];
  if (!li || !list || !list.length) return;
  const box = li.querySelector("div");
  let ul = box.querySelector(".wf-subs");
  if (!ul) { ul = document.createElement("div"); ul.className = "wf-subs"; }
  box.appendChild(ul);                       // luôn nằm cuối khối (thanh tiến độ và đồng hồ của bước tạo lười sau)
  ul.textContent = "";
  const phaseRows = (parent, phases) => {
    for (const p of phases) {
      const row = document.createElement("div");
      row.dataset.state = p.state;
      row.className = "wf-sub-phase";
      const dot = document.createElement("span");
      dot.className = "wf-sub-dot";
      const txt = document.createElement("span");
      txt.className = "wf-sub-t";
      txt.textContent = p.text;
      row.append(dot, txt);
      if (p.state === "run" && p.frac != null) {
        const bar = document.createElement("span");
        bar.className = "wf-sub-bar";
        const fill = document.createElement("i");
        fill.style.width = Math.round(p.frac * 100) + "%";
        bar.appendChild(fill);
        row.appendChild(bar);
      }
      parent.appendChild(row);
    }
  };
  for (const g of list) {
    if (g.name == null) { phaseRows(ul, g.phases); continue; }
    const row = document.createElement("div");
    row.dataset.state = g.state;
    row.className = "wf-sub-lang";
    const head = document.createElement("div");
    head.className = "wf-sub-head";
    const dot = document.createElement("span");
    dot.className = "wf-sub-dot";
    const nm = document.createElement("b");
    nm.textContent = g.name;
    head.append(dot, nm);
    row.appendChild(head);
    const inner = document.createElement("div");
    inner.className = "wf-subs wf-subs-in";
    phaseRows(inner, g.phases);
    row.appendChild(inner);
    ul.appendChild(row);
  }
}

// Chữ tiến độ của tác vụ lồng tiếng là các mục "<Ngôn ngữ>: <việc đang làm>" nối bằng "; " (mỗi ngôn ngữ một mục)
function wfDubEntries(text) {
  return String(text || "").split(/;\s+/).map((part) => {
    const m = /^([^:;]{1,40}):\s+(.+)$/.exec(part.trim());
    const name = m ? m[1].trim() : null, what = m ? m[2].trim() : part.trim();
    return { name, what, idx: wfDubIndex(what) };
  }).filter((e) => e.what);
}

// Tiến độ của tác vụ lồng tiếng: chỉ đi tới, bước trước đó đánh dấu xong
function wfDubProgress(text, pct) {
  const idx = wfDubIndex(text);
  if (idx !== null && idx > wf.dubStep) {
    for (let i = wf.dubStep; i < idx; i++) if (i !== WF_STEP.EDIT || wfPost.edit) wfStep(i, "done", "");   // chỉnh sửa tự động không bật thì giữ nguyên dòng "Không bật"
    wf.dubStep = idx;
  }
  wfStep(wf.dubStep, "run", stripPct(text), pct);
  // Cây con: mỗi ngôn ngữ nằm dưới bước nó đang làm; ngôn ngữ đã sang bước sau thì xong ở bước này
  const entries = wfDubEntries(text);
  for (const e of entries) wfSubNote(e.idx !== null ? e.idx : wf.dubStep, e.name, e.what);
  for (const key of Object.keys(wfSubs)) {
    const i = +key;
    if (i < WF_STEP.TRANSLATE || i > WF_STEP.QC) continue;
    for (const g of wfSubs[i]) {
      if (g.state === "run" && !entries.some((e) => e.name === g.name && (e.idx !== null ? e.idx : wf.dubStep) === i)) {
        g.state = "done";
        for (const p of g.phases) if (p.state === "run") p.state = "done";
      }
    }
    wfSubsPaint(i);
  }
}

function wfDubDone(summary) {
  for (let i = WF_STEP.TRANSLATE; i <= WF_STEP.QC; i++) if (i !== WF_STEP.EDIT || wfPost.edit) wfStep(i, "done", i === WF_STEP.RENDER ? summary : "");
}

function wfStep(i, state, text, pct = null) {
  const li = $("wf-steps").children[i];
  li.dataset.state = state;
  const sm = li.querySelector("small");
  sm.textContent = text || "";
  sm.title = text || "";
  stepBar(li, state, pct);
  if (state === "pending" && !text) wfSubsClear(i);          // làm lại từ đầu: bỏ bước con của lần trước
  else if (state === "done" || state === "error") wfSubsSettle(i, state);
}

