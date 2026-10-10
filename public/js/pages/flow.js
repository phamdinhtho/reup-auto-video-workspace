/* Trang Quy trình, quy trình 1: phân tích → dịch tên/mô tả → lời gốc, dịch, lồng tiếng → (chỉnh sửa) → tải. */

const wfProgress = createProgress($("wf-pbar"));          // thanh ngay trên danh sách bước của quy trình 1

/* ----- Quy trình tự động: phân tích → dịch tên/mô tả → lời gốc, dịch, lồng tiếng → (chỉnh sửa) → tải ----- */
const wf = { sttJobId: null, music: null, built: false, busy: false, cancelled: false, jobId: null, result: null, edited: null, sourceId: null, info: null };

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
$("wf-paste").addEventListener("click", async () => {
  try {
    const text = await navigator.clipboard.readText();
    if (!text) return toast("Clipboard trống");
    $("wf-url").value = text.trim();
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

async function initFlowTab() {
  if (!dub.status) await loadDubStatus();
  await loadEditStatus();
  const s = dub.status;
  if (!wf.built && s.languages.length) {
    wf.built = true;
    const sel = $("wf-vi-default");
    const auto = document.createElement("option");
    auto.value = "";
    auto.textContent = "Ngôn ngữ đầu tiên đã chọn";
    sel.appendChild(auto);
    for (const l of s.languages) {
      if (l.code === "vi") continue;
      const o = document.createElement("option");
      o.value = l.code;
      o.textContent = l.name;
      sel.appendChild(o);
    }
    for (const id of ["wf-src-lang", "wf-hardsub-lang"]) {            // ngôn ngữ nói / ngôn ngữ phụ đề trên hình
      for (const l of [...s.languages, { code: "yue", name: "Tiếng Quảng Đông" }]) {
        const o = document.createElement("option");
        o.value = l.code;
        o.textContent = l.name;
        $(id).appendChild(o);
      }
    }
    for (const [n, l] of s.languages.entries()) {
      const lab = document.createElement("label");
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.value = l.code;
      cb.checked = l.code === "vi" || settings.langs.includes(l.code);
      if (l.code === "vi") { cb.disabled = true; lab.title = "Luôn xuất audio tiếng Việt (dịch và lồng tiếng, hoặc tách từ tiếng gốc nếu video đã là tiếng Việt)"; }
      const sp = document.createElement("span");
      sp.textContent = `${n + 1} · ${l.name.replace(/^Tiếng /, "")}`;
      lab.append(cb, sp);
      $("wf-langs").appendChild(lab);
    }
  }
  const notes = [];
  if (!s.enabled) notes.push("Chỉ chạy được trên máy cá nhân có ffmpeg.");
  else if (!s.tts) notes.push("Chưa cài giọng đọc (pip install -r requirements-local.txt).");
  if (s.enabled && !sttReady(s)) notes.push("Chưa có bộ nhận dạng giọng nói: video không có phụ đề sẽ không chạy được.");
  if (!edStatus.burn) {
    $("wf-burn").checked = false;
  }
  $("wf-burn-note").hidden = !!edStatus.burn;
  wfSyncRender();
  $("wf-notes").textContent = notes.join(" ");
  $("wf-work").style.display = s.enabled && s.tts ? "" : "none";
  applySettings();
  wfSyncHardSub();
  syncGenreSelects();
  wfSyncBed();
  if (wf.result) renderWfResult();
  wfRestore();
}

// Tắt render thì chỉ xuất mp3 + phụ đề: hiện ghi chú và khoá tuỳ chọn đốt phụ đề (cần dựng lại video)
function wfSyncRender() {
  const on = $("wf-render").checked;
  $("wf-render-note").hidden = on;
  $("wf-burn").disabled = !on || !(edStatus && edStatus.burn);
  if (typeof wfSyncHardSub === "function") wfSyncHardSub();
}
$("wf-render").addEventListener("change", wfSyncRender);

// Dải che phụ đề gốc gửi lên server (null khi không che hoặc không dựng lại video)
function wfCoverBody() {
  if (!($("wf-hardsub").checked && $("wf-cover").checked && $("wf-render").checked)) return null;
  return { mode: $("wf-cover-mode").value, position: $("wf-cover-pos").value, height: Number($("wf-cover-h").value) / 100 };
}

// Video gốc có phụ đề in trên hình: hỏi tiếp có che không, có in phụ đề tiếng Việt mới lên không
function wfSyncHardSub() {
  const has = $("wf-hardsub").checked, render = $("wf-render").checked;
  $("wf-hardsub-sub").hidden = !has;
  $("wf-cover").disabled = !render;
  const cover = has && render && $("wf-cover").checked;
  $("wf-cover-sub").hidden = !cover;
  $("wf-cover-h-l").textContent = `${$("wf-cover-h").value}%`;
  const hsBurn = $("wf-hs-burn");
  hsBurn.checked = $("wf-burn").checked;
  hsBurn.disabled = $("wf-burn").disabled;
  const note = $("wf-hs-note");
  note.hidden = !has;
  note.textContent = !render ? "Che và in phụ đề cần bật \"Xuất video có tiếng lồng\" (dựng lại video)."
    : $("wf-burn").disabled ? "Chưa in được phụ đề lên hình: máy thiếu Pillow và libass."
    : cover && !hsBurn.checked ? "Đang che phụ đề gốc nhưng không in phụ đề mới: video sẽ có một dải đen/mờ không có chữ."
    : !cover && hsBurn.checked ? "Phụ đề mới sẽ in đè lên phụ đề cũ, nhìn dễ rối. Nên bật che phụ đề gốc."
    : "";
}
for (const id of ["wf-hardsub", "wf-cover", "wf-cover-h"]) $(id).addEventListener("input", wfSyncHardSub);
$("wf-hs-burn").addEventListener("change", () => { $("wf-burn").checked = $("wf-hs-burn").checked; wfSyncHardSub(); });
$("wf-burn").addEventListener("change", wfSyncHardSub);
$("wf-render").addEventListener("change", wfSyncHardSub);
$("wf-vi-keep").addEventListener("change", () => { $("wf-vi-default").disabled = $("wf-vi-keep").checked; });
$("wf-all").addEventListener("click", () => { for (const i of $("wf-langs").querySelectorAll("input")) i.checked = true; });
$("wf-none").addEventListener("click", () => { for (const i of $("wf-langs").querySelectorAll("input")) i.checked = i.value === "vi"; });

// Chia dòng dài thành các đoạn ≤ max ký tự (bộ dịch cắt ở 300 ký tự)
function splitForTranslate(line, max = 280) {
  if (line.length <= max) return [line];
  const out = [];
  let cur = "";
  for (const part of line.split(/(?<=[.!?。！？])\s+/)) {
    if (cur && (cur + " " + part).length > max) { out.push(cur); cur = part; }
    else cur = cur ? cur + " " + part : part;
    while (cur.length > max) { out.push(cur.slice(0, max)); cur = cur.slice(max); }
  }
  if (cur) out.push(cur);
  return out;
}

async function wfTranslate(pieces) {
  const out = [];
  for (let i = 0; i < pieces.length; i += 30) {
    const batch = pieces.slice(i, i + 30);
    let tr = [];
    try { tr = await translateTexts(batch); } catch {}
    out.push(...batch.map((b, k) => (tr[k] && tr[k].text) || b));
  }
  return out;
}

// Dịch tên và mô tả (giữ nguyên xuống dòng); lỗi dịch thì giữ nguyên văn
async function wfTranslateMeta(title, description) {
  const lines = (description || "").split("\n");
  const pieces = [title || ""];
  const map = [];                       // vị trí các đoạn của từng dòng
  for (const ln of lines) {
    const parts = ln.trim() ? splitForTranslate(ln.trim()) : [];
    map.push([pieces.length, parts.length]);
    pieces.push(...parts);
    if (pieces.length > 220) break;     // mô tả quá dài thì dịch phần đầu
  }
  const tr = await wfTranslate(pieces);
  const desc = map.map(([at, n]) => tr.slice(at, at + n).join(" ")).join("\n").trim();
  return { title: tr[0], description: desc };
}

// Mỗi link chỉ giữ một quy trình: so khớp link đã bỏ phần #, www., tham số theo dõi và dấu / cuối
function wfNormUrl(u) {
  try {
    const x = new URL(u);
    for (const k of [...x.searchParams.keys()]) if (/^(utm_|fbclid$|igshid$|si$|mibextid$)/i.test(k)) x.searchParams.delete(k);
    const path = x.pathname.replace(/\/+$/, "");
    return `${x.hostname.replace(/^www\./i, "").toLowerCase()}${path}${x.search}`;
  } catch { return u; }
}
async function wfFindDuplicates(url) {
  try {
    const res = await fetch("/api/dub/jobs");
    if (!res.ok) return [];
    const key = wfNormUrl(url);
    return (await res.json()).items.filter((it) => it.url && wfNormUrl(it.url) === key);
  } catch { return []; }
}

// Bấm "Chạy": ô link có nội dung thì chạy link đó; để trống mà có hàng đợi từ Kho thì chạy cả hàng đợi
async function wfRun(ev) {
  ev.preventDefault();
  if (wf.busy) return;
  const url = $("wf-url").value.trim();
  if (!url && wfqPending().length) return wfRunQueue();
  return wfRunOne({ url });
}

// Giống một lần phân tích link nhưng nguồn là mục trong Kho: không gọi nền tảng, đọc file trong thư mục kho
function wfLibraryAnalysis(q) {
  return { libItem: q, platform: q.platform || "", title: q.title || "", description: q.description || "",
           duration: q.duration || null, thumbnail: `/api/library/${encodeURIComponent(q.id)}/thumb`, proxy_url: "", split: null };
}

// src: { url } (chạy theo link) hoặc { lib: mục trong hàng đợi, quiet: true } (không tự mở trình chỉnh sửa).
// Trả { ok, jobId, error }; các lỗi kiểm tra đầu vào chỉ hiện ở ô lỗi và trả undefined.
async function wfRunOne(src) {
  if (wf.busy) return { ok: false, error: "Đang có quy trình chạy" };
  const url = src.lib ? src.lib.url || "" : src.url;
  const langs = [...$("wf-langs").querySelectorAll("input:checked")].map((i) => i.value);
  // Link đã có quy trình: hỏi thay thế (bản cũ chỉ bị xoá sau khi bản mới bắt đầu chạy được)
  const dups = !src.lib && url && detectPlatform(url) && langs.length ? await wfFindDuplicates(url) : [];
  if (dups.some((d) => d.status === "running" || d.status === "queued")) return toast("Link này đang có quy trình chạy, hãy chờ hoặc huỷ trước");
  if (dups.length) {
    const d = dups[0];
    const state = d.status === "done" ? "đã xong" : d.status === "paused" ? "đang tạm dừng, chạy tiếp được" : d.error === "Đã huỷ" ? "đã huỷ" : "bị lỗi";
    const more = dups.length > 1 ? `, còn ${dups.length - 1} bản khác nữa` : "";
    if (!confirm(`Link này đã có quy trình lúc ${fmtTime(d.created)} (${state}, ${d.langs} ngôn ngữ${more}).\n\nOK: chạy lại và xoá bản cũ để đỡ tốn dung lượng.\nHuỷ: không chạy (mở bản cũ trong Lịch sử, có thể chạy tiếp nếu đang tạm dừng).`)) return;
  }
  setWfError("");
  $("wf-result").textContent = "";
  wf.result = wf.edited = wf.sourceId = wf.info = null;
  if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
  if (!src.lib && !url) return;
  if (!src.lib && !detectPlatform(url)) return setWfError("Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili");
  if (!langs.length) return setWfError("Hãy chọn ít nhất một ngôn ngữ.");
  wf.busy = true;
  wf.cancelled = false;
  wfqRender();    // khoá ô tick và nút trong danh sách Kho khi đang chạy
  $("wf-run").disabled = true;
  $("wf-cancel").hidden = false;
  $("wf-steps").hidden = false;
  for (let i = 0; i < 4; i++) wfStep(i, "pending", "");
  const prog = wfProgress.start("Đang chạy quy trình...");
  let step = 0;
  try {
    // 1. Phân tích
    wfStep(0, "run", "Đang lấy thông tin...");
    const a = src.lib ? wfLibraryAnalysis(src.lib) : await wfAnalyze(url);
    if (!(a.libItem || a.proxy_url || (a.split && a.split.video.proxy_url))) throw new Error("Quy trình chỉ chạy được khi dùng trên máy cá nhân (cần tải qua server).");
    wfShowPreview(a);
    wfStep(0, "done", `${a.platform} · ${a.title || "(không có tiêu đề)"}`);
    // 2. Phát hiện ngôn ngữ: nghe âm thanh; không có bộ nhận dạng thì theo phụ đề, rồi đoán theo tiêu đề/mô tả
    step = 1;
    wfStep(1, "run", "Đang tìm phụ đề và nghe âm thanh...");
    prog.set("Đang phát hiện ngôn ngữ của video...");
    let cues = null, srcLang = null;
    if (a.platform === "YouTube" && url) {
      try {
        const r = await fetch("/api/subtitles?" + new URLSearchParams({ url }));
        const d = await jsonOrEmpty(r);
        if (r.ok && d.source && d.source.cues.length) { cues = d.source.cues; srcLang = d.source.lang; }
      } catch {}
    }
    let det = null;
    const forcedLang = $("wf-src-lang").value;
    if (forcedLang) {
      det = { lang: forcedLang, by: "bạn chọn" };
    } else if (sttReady(dub.status)) {
      try {
        const r = await fetch("/api/stt/detect", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(analysisSources(a)) });
        const d = await jsonOrEmpty(r);
        if (r.ok && d.lang) det = { lang: d.lang.split("-")[0], by: "âm thanh", p: d.p };
      } catch {}
    }
    if (!det && srcLang) det = { lang: srcLang.split("-")[0], by: "phụ đề" };
    if (!det) {
      const g = guessLangFromText(`${a.title || ""} ${a.description || ""}`);
      if (g) det = { lang: g, by: "tiêu đề/mô tả (chỉ là ước đoán)" };
    }
    const known = det ? det.lang : null;
    const isVi = known === "vi";
    // Video tiếng Trung (hoặc không rõ nhưng đến từ nền tảng Trung Quốc): bỏ tiếng gốc, thay bằng tiếng Việt
    const dropOrig = known ? ["zh", "yue"].includes(known) : isCnPlatform(a.platform);
    wfStep(1, "done", det ? `${langLabel(det.lang)} · theo ${det.by}${det.p ? `, tin cậy ${Math.round(det.p * 100)}%` : ""}${isVi ? ($("wf-vi-keep").checked ? " · video tiếng Việt: dùng luôn tiếng gốc làm tiếng mặc định" : " · video tiếng Việt: dùng tiếng lồng khác làm mặc định") : ""}` : "Không xác định được ngôn ngữ");
    // 3. Tên và mô tả tiếng Việt, tên file (video đã là tiếng Việt thì giữ nguyên)
    step = 2;
    wfStep(2, "run", "Đang dịch...");
    prog.set("Đang dịch tên và mô tả...");
    const meta = isVi ? { title: a.title || "", description: a.description || "" } : await wfTranslateMeta(a.title, a.description);
    const base = slugify(meta.title) || slugify(a.title || "") || "video";
    wf.info = { det, dropOrig, isVi, platform: a.platform, title: a.title || "", titleVi: meta.title, descOrig: a.description || "", descVi: meta.description, base, url,
                hardSubs: $("wf-hardsub").checked, hardSubLang: $("wf-hardsub").checked ? $("wf-hardsub-lang").value || null : null, coverSubs: !!wfCoverBody() };
    if (a.libItem) Object.assign(wf.info, { libId: a.libItem.id, libSplit: !!a.libItem.split });   // để chạy tiếp từ Kho
    wfStep(2, "done", base);
    // 4. Lời gốc → dịch → lồng tiếng
    step = 3;
    // Video đã là tiếng Việt mà vẫn chọn "vi": server không lồng mà xuất luôn mp3 + phụ đề của tiếng gốc
    const targets = isVi ? [...langs] : viFirst(langs, dropOrig);
    // Video tiếng Việt: mặc định giữ tiếng gốc; bỏ tick thì một ngôn ngữ lồng làm tiếng mặc định
    let defLang = null;
    if (isVi && !$("wf-vi-keep").checked) {
      defLang = $("wf-vi-default").value || targets.find((l) => l !== "vi") || null;
      if (defLang && !targets.includes(defLang)) targets.unshift(defLang);
    }
    wf.info.defLang = defLang;
    if (!cues && !sttReady(dub.status)) throw new Error("Video không có phụ đề và máy chưa có bộ nhận dạng giọng nói (xem docs/tinh-nang.md, mục Lồng tiếng).");
    if ($("wf-review").checked) {
      // Duyệt phụ đề gốc: nếu chưa có thì nhận dạng giọng nói trước, rồi chờ người dùng sửa xong mới dịch và lồng tiếng
      if (!cues) {
        wfStep(3, "run", "Đang nhận dạng giọng nói để duyệt...");
        prog.set("Đang nhận dạng giọng nói...");
        const sr = await fetch("/api/stt/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(analysisSources(a)) });
        const sj = await jsonOrEmpty(sr);
        if (!sr.ok) throw new Error(typeof sj.detail === "string" ? sj.detail : "Không bắt đầu được nhận dạng giọng nói");
        wf.sttJobId = sj.id;
        const sd = await pollJob(sj.id, { set: (t, p) => { prog.set(t, p); wfStep(3, "run", stripPct(t), p); } }, () => wf.cancelled);
        wf.sttJobId = null;
        cues = sd.result.cues;
        srcLang = (sd.result.lang || "").split("-")[0] || srcLang;
        if (!cues.length) throw new Error("Không nhận dạng được lời nào trong video này.");
      }
      wfStep(3, "run", "Chờ bạn duyệt phụ đề gốc...");
      prog.set("Chờ bạn duyệt phụ đề gốc...");
      cues = await wfrAsk(cues, srcLang || known, a.title);
    }
    const render = $("wf-render").checked;
    if (dropOrig) wfStep(3, "run", "Video tiếng Trung: sẽ bỏ tiếng gốc, thay bằng tiếng Việt...");
    const body = {
      ...analysisSources(a),
      cues,
      src_lang: srcLang || known,
      langs: targets,
      gender: document.querySelector('input[name="wf-gender"]:checked').value,
      voices: settings.voices,
      rate: settings.rate,
      keep_original: !dropOrig,
      make_zip: true,
      srt_facebook: settings.fbSrt,
      render,
      default_lang: defLang,
      export_srt: $("wf-srt").checked,
      burn_subs: render && $("wf-burn").checked,
      cover_subs: wfCoverBody(),
      sub_style: subStyleBody(),
      genre: settings.genre || null,
      style_note: settings.styleNote || null,
      music: wf.music ? { kind: "upload", ref: wf.music.id } : null,
      music_volume: settings.musicVol,
      orig_volume: settings.origVol,
      duck: settings.duck,
      duration: a.duration || null,
      name: base,
      meta: wf.info,
    };
    wfStep(3, "run", "Đang bắt đầu...");
    const jr = await fetch("/api/dub/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const job = await jsonOrEmpty(jr);
    if (!jr.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không tạo được tác vụ lồng tiếng");
    wf.jobId = job.id;
    try { localStorage.setItem(WF_JOB_KEY, JSON.stringify({ id: job.id })); } catch {}
    await Promise.all(dups.map((d) => fetch(`/api/dub/jobs/${d.id}`, { method: "DELETE" }).catch(() => {})));
    wfLoadHistory();
    $("wf-pause").hidden = false;
    const st = await pollJob(job.id, { set: (t, p) => { prog.set(t, p); wfStep(3, "run", stripPct(t), p); } }, () => wf.cancelled);
    wfStep(3, "done", `${st.result.langs.length} ngôn ngữ, ${st.result.lines} dòng`);
    wf.result = st;
    renderWfResult();
    prog.end("Quy trình hoàn tất");
    if (!src.quiet && (st.files || []).some((f) => f.key === "video")) await wfOpenEditor();   // tự mở chỉnh sửa
    return { ok: true, jobId: job.id };
  } catch (e) {
    prog.fail();
    const jid = wf.jobId;
    if (step === 3 && jid) {
      wfEndNote(jid, e.message, await wfShowPartial(jid));
    } else {
      wfStep(step, "error", "");
      setWfError(e.message);
    }
    return { ok: false, error: e.message, jobId: jid };
  } finally {
    wf.busy = false;
    wf.jobId = wf.sttJobId = null;
    wfrClose();
    wfLoadHistory();
    wfqLoad();      // dấu quy trình của video trong Kho vừa đổi ở server
    $("wf-run").disabled = false;
    $("wf-cancel").hidden = true;
    wfPauseReset();
  }
}
// Tác vụ lồng tiếng lưu ở server (data/edit/jobs): mở lại trang vẫn thấy tiến độ và các ngôn ngữ đã xong
// Huỷ hoặc tạm dừng không phải lỗi: hiện trung tính (không tô đỏ). js là trạng thái tác vụ từ server (có can_resume)
function wfEndNote(id, msg, js) {
  const paused = msg === "Đã tạm dừng", cancelled = msg === "Đã huỷ";
  if (paused || cancelled) wfStep(3, "pending", msg); else wfStep(3, "error", "");
  setWfError(paused || cancelled ? "" : msg);
  const hasLangs = !!(wf.result && wf.result.result && wf.result.result.langs.length);
  const canResume = !!(js && js.can_resume);
  if (!canResume && !(cancelled && !hasLangs)) return;
  const box = document.createElement("div");
  box.className = "wf-empty";
  const t = document.createElement("span");
  t.className = "hint";
  t.textContent = canResume
    ? (hasLangs ? "Đã giữ các ngôn ngữ đã xong. Có thể chạy tiếp phần còn lại, kể cả hôm khác." : "Đã giữ lời gốc. Có thể chạy tiếp, không cần nhận dạng giọng nói lại.")
    : "Quy trình đã dừng, chưa có ngôn ngữ nào hoàn tất.";
  const acts = document.createElement("div");
  acts.className = "wf-empty-acts";
  if (canResume) {
    const go = document.createElement("button");
    go.type = "button";
    go.className = "btn small";
    go.textContent = "Chạy tiếp";
    go.addEventListener("click", () => wfResume(id, go));
    acts.appendChild(go);
  }
  const del = document.createElement("button");
  del.type = "button";
  del.className = "btn secondary small";
  del.textContent = "Xoá quy trình này";
  del.addEventListener("click", () => wfPurge(id));
  acts.appendChild(del);
  box.append(t, acts);
  $("wf-result").appendChild(box);
}
function wfPauseReset() {
  $("wf-pause").hidden = true;
  $("wf-pause").disabled = false;
  $("wf-pause").querySelector("span").textContent = "Tạm dừng";
}
$("wf-pause").addEventListener("click", () => {
  if (!wf.jobId) return;
  $("wf-pause").disabled = true;
  $("wf-pause").querySelector("span").textContent = "Đang dừng...";
  fetch(`/api/dub/jobs/${wf.jobId}/pause`, { method: "POST" }).catch(() => {});
});
// Chạy tiếp tác vụ đã dừng: phân tích lại link để lấy nguồn video mới (link tải cũ đã hết hạn)
async function wfResume(id, btn) {
  if (wf.busy) return;
  const url = (wf.info && wf.info.url) || $("wf-url").value.trim();
  const libId = wf.info && wf.info.libId;
  if (!url && !libId) return toast("Quy trình cũ không lưu link, hãy dán lại link rồi chạy lại");
  btn.disabled = true;
  setWfError("");
  wfStep(3, "run", libId ? "Đang đọc lại video trong Kho..." : "Đang lấy thông tin lại link...");
  try {
    let sources;
    if (libId) {
      sources = librarySources({ id: libId, split: !!wf.info.libSplit });   // file trong Kho không hết hạn như link tải
    } else {
      wfAnalysis = null;
      const a = await wfAnalyze(url);
      if (!(a.proxy_url || (a.split && a.split.video.proxy_url))) throw new Error("Chỉ chạy được khi dùng trên máy cá nhân (cần tải qua server).");
      sources = analysisSources(a);
    }
    const res = await fetch(`/api/dub/jobs/${id}/resume`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(sources) });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chạy tiếp được");
  } catch (e) {
    btn.disabled = false;
    wfStep(3, "pending", "Đã tạm dừng");
    return setWfError(e.message);
  }
  $("wf-result").textContent = "";
  wf.result = null;
  await wfFollow(id);
}
async function wfShowPartial(id) {
  try {
    const res = await fetch(`/api/edit/jobs/${id}`);
    if (!res.ok) return;
    const st = await res.json();
    if (!st.result || !st.result.langs.length || !wf.info) return st;
    wf.result = st;
    renderWfResult();
    return st;
  } catch { return null; }
}
function fmtTime(sec) {
  const d = new Date(sec * 1000);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())} ${p(d.getDate())}/${p(d.getMonth() + 1)}`;
}
async function wfLoadHistory() {
  const box = $("wf-history-list");
  let items = [];
  try {
    const res = await fetch("/api/dub/jobs");
    if (res.ok) items = (await res.json()).items;
  } catch {}
  box.textContent = "";
  $("wf-history").hidden = !items.length;
  const count = {};
  for (const it of items) if (it.url) count[it.url] = (count[it.url] || 0) + 1;
  for (const it of items) {
    const row = document.createElement("div");
    row.className = "wf-hist-row";
    if (it.url) row.title = it.url;
    const info = document.createElement("div");
    info.className = "wf-hist-info";
    const t = document.createElement("b");
    t.textContent = it.title || it.name || "(không có tên)";
    const sub = document.createElement("small");
    const state = it.status === "done" ? "xong" : it.status === "paused" ? "tạm dừng" : it.status === "error" ? (it.error === "Đã huỷ" ? "đã huỷ" : "lỗi") : "đang chạy";
    const dup = it.url && count[it.url] > 1 ? ` · link này chạy ${count[it.url]} lần` : "";
    sub.textContent = `${it.platform || ""} · ${fmtTime(it.created)} · ${state} · ${it.langs} ngôn ngữ${dup}`;
    info.append(t, sub);
    const open = document.createElement("button");
    open.type = "button";
    open.className = "btn secondary small";
    open.textContent = "Mở";
    open.addEventListener("click", async () => { await wfOpenJob(it.id); $("wf-result").scrollIntoView({ behavior: "smooth", block: "start" }); });
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn secondary small";
    del.textContent = "Xoá";
    del.title = "Xoá quy trình và file của nó";
    del.setAttribute("aria-label", "Xoá quy trình này");
    del.addEventListener("click", () => wfPurge(it.id));
    row.append(info, open, del);
    box.appendChild(row);
  }
}

async function wfPurge(id) {
  if (!confirm("Xoá toàn bộ file đã tạo của quy trình này (mp3, phụ đề, video lồng tiếng)? Không khôi phục được.")) return;
  try {
    const res = await fetch(`/api/dub/jobs/${id}`, { method: "DELETE" });
    if (!res.ok && res.status !== 404) throw new Error();
  } catch {
    return toast("Không xoá được, thử lại sau");
  }
  let cur = null;
  try { cur = (JSON.parse(localStorage.getItem(WF_JOB_KEY)) || {}).id; } catch {}
  if (cur === id) {
    try { localStorage.removeItem(WF_JOB_KEY); } catch {}
    if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
    wf.result = wf.edited = wf.sourceId = wf.info = null;
    $("wf-result").textContent = "";
    $("wf-steps").hidden = true;
    setWfError("");
  }
  toast("Đã xoá file của quy trình");
  wfLoadHistory();
}
async function wfRestore() {
  if (wf.busy || wf.restored) return;
  wf.restored = true;
  let id = null;
  try { id = (JSON.parse(localStorage.getItem(WF_JOB_KEY)) || {}).id; } catch {}
  if (id) await wfOpenJob(id);
  wfLoadHistory();
}
// Mở lại một quy trình đã lưu ở server (khi mở trang hoặc chọn trong Lịch sử)
async function wfOpenJob(id) {
  if (wf.busy) return toast("Đang có quy trình chạy, hãy chờ hoặc huỷ trước");
  let st;
  try {
    const res = await fetch(`/api/edit/jobs/${id}`);
    if (res.status === 404) { try { localStorage.removeItem(WF_JOB_KEY); } catch {} toast("Quy trình này đã bị xoá hoặc hết hạn"); wfLoadHistory(); return; }
    st = await res.json();
  } catch { return; }
  setWfError("");
  $("wf-result").textContent = "";
  wf.result = wf.edited = wf.sourceId = null;
  if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
  try { localStorage.setItem(WF_JOB_KEY, JSON.stringify({ id })); } catch {}
  if (!st.meta) return toast("Quy trình cũ này không có đủ thông tin để mở lại");
  wf.info = st.meta;
  wf.jobId = id;
  if (wf.info.url) $("wf-url").value = wf.info.url;      // hiện lại link của quy trình đang xem
  $("wf-steps").hidden = false;
  const det = wf.info.det;
  wfStep(0, "done", `${wf.info.platform} · ${wf.info.title || "(không có tiêu đề)"}`);
  wfStep(1, "done", det ? `${langLabel(det.lang)} · theo ${det.by}` : "Không xác định được ngôn ngữ");
  wfStep(2, "done", wf.info.base);
  if (st.status === "done") {
    wfStep(3, "done", st.result ? `${st.result.langs.length} ngôn ngữ, ${st.result.lines} dòng` : "");
    wf.result = st;
    wf.jobId = null;
    renderWfResult();
    return;
  }
  if (st.status === "error" || st.status === "paused") {
    wf.jobId = null;
    const js = await wfShowPartial(id);
    wfEndNote(id, st.status === "paused" ? "Đã tạm dừng" : st.error || "Tác vụ lỗi", js || st);
    return;
  }
  await wfFollow(id);          // đang chạy: nối lại theo dõi tiến độ
}
async function wfFollow(id) {
  wf.jobId = id;
  wf.busy = true;
  wf.cancelled = false;
  $("wf-run").disabled = true;
  $("wf-cancel").hidden = false;
  $("wf-pause").hidden = false;
  const prog = wfProgress.start("Đang chạy quy trình...");
  try {
    const done = await pollJob(id, { set: (t, p) => { prog.set(t, p); wfStep(3, "run", stripPct(t), p); } }, () => wf.cancelled);
    wfStep(3, "done", `${done.result.langs.length} ngôn ngữ, ${done.result.lines} dòng`);
    wf.result = done;
    renderWfResult();
    prog.end("Quy trình hoàn tất");
    if ((done.files || []).some((f) => f.key === "video")) await wfOpenEditor();
  } catch (e) {
    prog.fail();
    wfEndNote(id, e.message, await wfShowPartial(id));
  } finally {
    wf.busy = false;
    wf.jobId = null;
    $("wf-run").disabled = false;
    $("wf-cancel").hidden = true;
    wfPauseReset();
    wfLoadHistory();
  }
}
$("wf-form").addEventListener("submit", wfRun);
$("wf-cancel").addEventListener("click", () => {
  wf.cancelled = true;
  wfrCancel();
  if (wf.sttJobId) fetch(`/api/edit/jobs/${wf.sttJobId}`, { method: "DELETE" }).catch(() => {});
  if (wf.jobId) fetch(`/api/edit/jobs/${wf.jobId}`, { method: "DELETE" }).catch(() => {});
});

// Hàng "nhãn + nội dung + nút sao chép"
function wfCopyBlock(label, text, multiline) {
  const box = document.createElement("div");
  box.className = "wf-copy";
  const head = document.createElement("div");
  head.className = "wf-copy-head";
  const l = document.createElement("span");
  l.className = "flabel";
  l.textContent = label;
  const b = document.createElement("button");
  b.type = "button";
  b.className = "btn secondary small";
  b.setAttribute("aria-label", `Sao chép ${label.toLowerCase()}`);
  b.title = "Sao chép";
  const ico = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  ico.setAttribute("class", "ico");
  ico.setAttribute("viewBox", "0 0 24 24");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", "img/icons.svg?v=4#ui-copy");
  ico.appendChild(use);
  b.appendChild(ico);
  b.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(text); toast("Đã sao chép"); } catch { toast("Không sao chép được"); }
  });
  head.append(l, b);
  const body = document.createElement(multiline ? "pre" : "div");
  body.className = "wf-copy-body";
  body.textContent = text;
  box.append(head, body);
  return box;
}

function wfSection(title) {
  const sec = document.createElement("section");
  sec.className = "wf-sec";
  const h = document.createElement("h4");
  h.textContent = title;
  sec.appendChild(h);
  return sec;
}

function wfLink(href, text, name) {
  const a = document.createElement("a");
  a.className = "btn secondary small";
  a.href = href;
  a.textContent = text;
  if (name) a.setAttribute("download", name);
  return a;
}

// ----- Xem trước kết quả: video + chọn bản tiếng + chọn phụ đề, áp dụng ngay trên video -----
// opts: { videoUrl, offset (giây bị cắt đầu), langs: [{ code, name, audioUrl, srtUrl }], nativeLabel }
function wfPreviewCard(opts) {
  const el = document.createElement("div");
  el.className = "wf-pv2";
  const hasVideo = !!opts.videoUrl;
  const offset = opts.offset || 0;
  const video = document.createElement("video");
  video.controls = true;
  video.playsInline = true;
  video.preload = "metadata";
  video.hidden = !hasVideo;
  const audio = document.createElement("audio");
  audio.preload = "auto";
  audio.controls = !hasVideo;                              // chỉ có âm thanh thì dùng thanh điều khiển của chính nó
  audio.hidden = hasVideo;
  let ext = false;                                         // đang dùng tiếng riêng (mp3) thay cho tiếng trong video
  let subUrl = null;

  const sync = (force) => {
    if (!ext || !hasVideo) return;
    const t = video.currentTime + offset;
    if (force || Math.abs(audio.currentTime - t) > 0.25) { try { audio.currentTime = t; } catch {} }
  };
  const playAudio = () => { if (ext && hasVideo) { sync(true); audio.play().catch(() => {}); } };
  if (hasVideo) {
    video.addEventListener("play", playAudio);
    video.addEventListener("playing", () => { if (ext && audio.paused) playAudio(); });
    video.addEventListener("pause", () => audio.pause());
    video.addEventListener("waiting", () => audio.pause());
    video.addEventListener("seeking", () => sync(true));
    video.addEventListener("timeupdate", () => sync(false));
    video.addEventListener("ratechange", () => { audio.playbackRate = video.playbackRate; });
    video.addEventListener("ended", () => audio.pause());
    video.addEventListener("volumechange", () => {         // tiếng riêng: âm lượng/tắt tiếng của khung video điều khiển mp3
      if (!ext) return;
      audio.volume = video.volume;
      if (!video.muted) { video.muted = true; audio.muted = false; } else if (audio.muted === false && video.volume === 0) audio.muted = true;
    });
    video.src = `${opts.videoUrl}#t=0.1`;                  // hiện khung hình đầu thay vì màn hình đen
  }

  // --- Chọn tiếng / phụ đề ---
  const mkChips = (label, items, onPick) => {
    const row = document.createElement("div");
    row.className = "wf-pv2-row";
    const lab = document.createElement("span");
    lab.className = "flabel";
    lab.textContent = label;
    const chips = document.createElement("div");
    chips.className = "wf-pv2-chips";
    chips.setAttribute("role", "group");
    chips.setAttribute("aria-label", label);
    const btns = new Map();
    for (const it of items) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "topic";
      b.textContent = it.label;
      b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", () => onPick(it.value));
      chips.appendChild(b);
      btns.set(it.value, b);
    }
    row.append(lab, chips);
    return { row, mark(v) { for (const [k, b] of btns) b.setAttribute("aria-pressed", String(k === v)); } };
  };
  const withAudio = opts.langs.filter((l) => l.audioUrl);
  const withSrt = opts.langs.filter((l) => l.srtUrl);
  let curAudio = "", curSub = "";
  const audioChips = mkChips("Tiếng", [...(hasVideo ? [{ value: "", label: opts.nativeLabel || "Theo video" }] : []), ...withAudio.map((l) => ({ value: l.code, label: l.name.replace(/^Tiếng /, "") }))], (v) => setAudio(v, true));
  const subChips = mkChips("Phụ đề", [{ value: "", label: "Tắt" }, ...withSrt.map((l) => ({ value: l.code, label: l.name.replace(/^Tiếng /, "") }))], (v) => setSub(v));

  function setAudio(code, play) {
    curAudio = code;
    audioChips.mark(code);
    const l = withAudio.find((x) => x.code === code);
    const was = hasVideo ? !video.paused : false;
    ext = !!l && hasVideo;
    video.muted = ext;
    video.classList.toggle("ext-audio", ext);
    if (l) { if (audio.getAttribute("src") !== l.audioUrl) audio.src = l.audioUrl; audio.muted = false; audio.volume = video.volume; }
    else { audio.pause(); audio.removeAttribute("src"); audio.load(); }
    if (!hasVideo) { if (l && play) audio.play().catch(() => {}); return; }
    if (ext) { sync(true); if (was || play) { video.play().catch(() => {}); playAudio(); } }
    else if (play) video.play().catch(() => {});
  }
  async function setSub(code) {
    curSub = code;
    subChips.mark(code);
    for (const t of video.querySelectorAll("track")) t.remove();
    if (subUrl) { URL.revokeObjectURL(subUrl); subUrl = null; }
    const l = withSrt.find((x) => x.code === code);
    if (!l || !hasVideo) return;
    try {
      const cues = parseSubtitleFile(await (await fetch(l.srtUrl)).text());
      if (curSub !== code) return;                          // người dùng đã chọn mục khác trong lúc tải
      const ts = (x) => { const ms = Math.round(Math.max(0, x) * 1000); const p = (n, w = 2) => String(n).padStart(w, "0"); return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)}.${p(ms % 1000, 3)}`; };
      const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
      const body = cues.map(([st, d, t]) => [st - offset, d, t]).filter(([st, d]) => st + d > 0)
        .map(([st, d, t]) => `${ts(st)} --> ${ts(st + d)}\n${esc(t)}`).join("\n\n");
      subUrl = URL.createObjectURL(new Blob([`WEBVTT\n\n${body}\n`], { type: "text/vtt" }));
      const tr = document.createElement("track");
      tr.kind = "subtitles";
      tr.label = l.name;
      tr.srclang = code;
      tr.src = subUrl;
      tr.default = true;
      video.appendChild(tr);
      tr.track.mode = "showing";
    } catch { toast("Không đọc được phụ đề để xem trước"); }
  }

  const hint = document.createElement("div");
  hint.className = "hint";
  hint.textContent = hasVideo
    ? "Chọn tiếng và phụ đề để xem video giống như khi đăng. Phụ đề ở đây chỉ để xem thử, chưa in lên hình (muốn in lên hình hãy bật \"Phụ đề cứng\")."
    : "Chọn một ngôn ngữ để nghe thử.";
  el.append(...(hasVideo ? [video] : []), audio, audioChips.row, ...(hasVideo && withSrt.length ? [subChips.row] : []), hint);
  if (hasVideo) audioChips.mark("");
  subChips.mark("");
  return {
    el,
    // Chọn một ngôn ngữ (tiếng + phụ đề cùng ngôn ngữ) rồi phát
    preview(code) {
      setAudio(code, true);
      if (withSrt.some((l) => l.code === code)) setSub(code); else setSub("");
      el.scrollIntoView({ block: "nearest", behavior: "smooth" });
    },
    stop() {
      video.pause(); audio.pause();
      video.removeAttribute("src"); audio.removeAttribute("src");
      if (subUrl) URL.revokeObjectURL(subUrl);
      video.load(); audio.load();
    },
  };
}

// Nút tải xuống chính + các bản phụ gọn lại: đã có bản chỉnh sửa thì bản chưa chỉnh sửa chỉ nằm trong mục "Bản khác"
function wfDownloadTop({ main, others }) {
  const box = document.createElement("div");
  const row = document.createElement("div");
  row.className = "result-actions";
  const a = wfLink(main.href, main.label, main.name);
  a.className = "dl";
  row.appendChild(a);
  for (const o of others.filter((x) => x.primary)) row.appendChild(wfLink(o.href, o.label, o.name));
  box.appendChild(row);
  const rest = others.filter((x) => !x.primary);
  if (rest.length) {
    const d = document.createElement("details");
    d.className = "wf-more-files";
    const sm = document.createElement("summary");
    sm.textContent = "Bản khác";
    const inner = document.createElement("div");
    inner.className = "result-actions";
    for (const o of rest) inner.appendChild(wfLink(o.href, o.label, o.name));
    d.append(sm, inner);
    box.appendChild(d);
  }
  return box;
}

function renderWfResult() {
  const box = $("wf-result");
  const st = wf.result;
  if (wf.preview) wf.preview.stop();                      // dựng lại kết quả thì dừng xem trước cũ
  wf.preview = null;
  box.textContent = "";
  if (!st || !wf.info) return;
  const files = Object.fromEntries((st.files || []).map((f) => [f.key, f.name]));
  const det = wf.info.det;
  const chip = document.createElement("div");
  chip.className = "wf-detect";
  chip.textContent = det ? `✓ Ngôn ngữ video: ${langLabel(det.lang)} (theo ${det.by})` : "Chưa xác định được ngôn ngữ của video";
  box.appendChild(chip);
  const note = wf.info.isVi ? (wf.info.defLang ? `Video đã là tiếng Việt: dùng tiếng lồng ${langLabel(wf.info.defLang)} làm tiếng mặc định, tiếng gốc xếp sau.` : "Video đã là tiếng Việt: giữ nguyên tiếng gốc làm tiếng mặc định.") : wf.info.dropOrig ? "Video tiếng Trung: đã bỏ tiếng gốc, chỉ còn tiếng Việt." : "";
  if (note) { const n = document.createElement("div"); n.className = "hint"; n.textContent = note; box.appendChild(n); }
  const url = (key) => `/api/dub/jobs/${st.id}/files/${encodeURIComponent(key)}`;
  // Bản cuối: bản bạn chỉnh tay > bản chỉnh sửa tự động của quy trình theo lịch > bản lồng tiếng
  const finalVideo = wf.edited ? { href: `/api/edit/jobs/${wf.edited.id}/file`, name: wf.edited.name }
    : files["video-edited"] ? { href: url("video-edited"), name: files["video-edited"] }
    : files.video ? { href: url("video"), name: files.video } : null;
  if (st.result && st.result.edit_error) {
    const w = document.createElement("div");
    w.className = "wfa-warnline";
    w.textContent = st.result.edit_error;
    box.appendChild(w);
  }
  const langs = (st.result.langs || []).map((l) => ({
    code: l.code, name: l.name,
    audioUrl: files[`audio-${l.code}`] ? url(`audio-${l.code}`) : "",
    srtUrl: files[`srt-${l.code}`] ? url(`srt-${l.code}`) : "",
  }));

  // 1. Xem trước (bản video cuối cùng nếu có, không thì chỉ nghe)
  if (st.id && (finalVideo || langs.some((l) => l.audioUrl))) {
    const sec = wfSection("Xem trước");
    wf.preview = wfPreviewCard({ videoUrl: finalVideo ? finalVideo.href : "", offset: wf.edited ? wf.edited.offset || 0 : 0, langs, nativeLabel: wf.edited ? "Theo video đã chỉnh sửa" : "Theo video" });
    sec.appendChild(wf.preview.el);
    box.appendChild(sec);
  }

  // 2. Tải xuống: bản cuối cùng là nút chính
  const dl = st.id ? wfSection("Tải xuống") : document.createElement("div");
  if (finalVideo || files.zip) {
    const others = [];
    if ((wf.edited || files["video-edited"]) && files.video) others.push({ href: url("video"), label: "Video lồng tiếng (chưa chỉnh sửa)", name: files.video });
    if (files.zip) others.push({ href: url("zip"), label: "Tất cả (zip: mp3 + phụ đề)", name: files.zip, primary: !!finalVideo });
    const main = finalVideo ? { ...finalVideo, label: wf.edited ? "Tải video đã chỉnh sửa" : "Tải video lồng tiếng" } : { href: url("zip"), name: files.zip, label: "Tải tất cả (zip: mp3 + phụ đề)" };
    dl.appendChild(wfDownloadTop({ main, others: finalVideo ? others : [] }));
  }
  const list = document.createElement("div");
  list.className = "wf-langs";
  for (const l of langs) {
    const row = document.createElement("div");
    row.className = "wf-lang";
    const n = document.createElement("span");
    n.textContent = l.name;
    const acts = document.createElement("div");
    acts.className = "wf-lang-acts";
    if (wf.preview && (l.audioUrl || l.srtUrl)) {
      const pv = document.createElement("button");
      pv.type = "button";
      pv.className = "btn secondary small";
      pv.textContent = finalVideo ? "Xem trước" : "Nghe thử";
      pv.title = finalVideo ? "Xem video với tiếng và phụ đề của ngôn ngữ này" : "Nghe thử bản lồng tiếng này";
      pv.addEventListener("click", () => wf.preview.preview(l.code));
      acts.appendChild(pv);
    }
    if (l.audioUrl) acts.appendChild(wfLink(l.audioUrl, "mp3", files[`audio-${l.code}`]));
    if (l.srtUrl) acts.appendChild(wfLink(l.srtUrl, ".srt", files[`srt-${l.code}`]));
    row.append(n, acts);
    list.appendChild(row);
  }
  dl.appendChild(list);
  if (st.id) {
    const clean = document.createElement("button");
    clean.type = "button";
    clean.className = "btn secondary small";
    clean.textContent = "Xoá file đã tạo";
    clean.title = "Xoá tác vụ và toàn bộ file mp3, phụ đề, video của quy trình này khỏi máy";
    clean.addEventListener("click", () => wfPurge(st.id));
    dl.appendChild(clean);
    box.appendChild(dl);
  }

  // 3. Chỉnh sửa (chèn logo, xoá chữ gốc...)
  if (st.id && files.video) {
    const sec = wfSection(wf.edited ? "Chỉnh sửa lại" : "Chỉnh sửa");
    const hint = document.createElement("div");
    hint.className = "hint";
    hint.textContent = "Mở trình chỉnh sửa ngay tại đây để xoá chữ/logo gốc, chèn logo, cắt đoạn, sửa phụ đề... rồi xuất.";
    if (ed.inFlow) {
      hint.textContent = "Chỉnh sửa ngay bên dưới rồi bấm Xuất. Bản đã chỉnh sửa sẽ thành bản chính ở mục Xem trước và Tải xuống.";
      sec.append(hint, wfEditSlot);
    } else {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn";
      b.textContent = wf.edited ? "Chỉnh sửa lại" : "Chỉnh sửa, xoá chữ/logo...";
      b.addEventListener("click", wfOpenEditor);
      sec.append(hint, b);
    }
    box.appendChild(sec);
  }

  // 4. Tên và mô tả tiếng Việt để sao chép
  const meta = wfSection("Tên và mô tả để đăng");
  meta.appendChild(wfCopyBlock("Tên tiếng Việt", wf.info.titleVi || wf.info.title));
  if (wf.info.titleVi && wf.info.titleVi !== wf.info.title) meta.appendChild(wfCopyBlock("Tên gốc", wf.info.title));
  meta.appendChild(wfCopyBlock("Tên file", wf.info.base));
  if (wf.info.descVi) meta.appendChild(wfCopyBlock("Mô tả tiếng Việt", wf.info.descVi, true));
  box.appendChild(meta);
}

// Đưa video lồng tiếng sang tab Chỉnh sửa
async function wfOpenEditor() {
  setWfError("");
  try {
    const res = await fetch(`/api/dub/jobs/${wf.result.id}/files/video/as-source`, { method: "POST" });
    const up = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof up.detail === "string" ? up.detail : "Không mở được video trong tab Chỉnh sửa");
    wf.sourceId = up.id;
    wf.edited = null;
    wf.mount = "reup";
    await loadEditStatus();
    if (!dub.status) await loadDubStatus();
    useUploadSource(up, `/api/dub/jobs/${wf.result.id}/files/video`, wf.info.base, false);
    wfMountEditor();
  } catch (e) {
    setWfError(e.message);
  }
}

// Trình chỉnh sửa nhúng ngay trong quy trình: chuyển nguyên khối #edit-panel vào khung kết quả
const wfEditSlot = document.createElement("div");
wfEditSlot.className = "wf-edit-slot";
const edPanelEl = $("edit-panel");          // giữ tham chiếu vì khi nằm trong khung đang gỡ khỏi trang, getElementById không thấy
const edHomeMarker = document.createComment("edit-panel");
edPanelEl.before(edHomeMarker);

function wfMountEditor() {
  ed.inFlow = true;
  wfEditSlot.appendChild(edPanelEl);
  edPanelEl.style.display = "block";
  document.body.classList.add("editor-mode");
  document.body.classList.add("editor-in-flow");
  if (wf.mount === "swap") renderSwResult(sw.last); else renderWfResult();
  initEditTab();
  wfEditSlot.scrollIntoView({ behavior: "smooth", block: "start" });
}
function wfUnmountEditor() {
  ed.inFlow = false;
  wf.mount = null;
  edHomeMarker.after(edPanelEl);
  document.body.classList.remove("editor-in-flow");
}

// Bản xuất từ video của quy trình thì gắn lại vào kết quả quy trình
function wfOnEdited(st) {
  const mine = wf.sourceId && ed.source === "upload" && ed.upload && ed.upload.id === wf.sourceId && /\.mp4$/i.test(st.name || "");
  if (!mine) return;
  wf.edited = { id: st.id, name: st.name, offset: ed.start || 0 };   // offset: số giây đầu đã cắt bỏ, để khớp tiếng/phụ đề khi xem trước
  if (wf.mount === "swap") renderSwResult(sw.last); else renderWfResult();
}

// Quy trình đang hiển thị trỏ tới tác vụ đã xoá thì dọn khung kết quả (gọi từ settings.js)
/* ----- Duyệt phụ đề gốc trước khi dịch (tuỳ chọn): sửa lỗi nhận dạng rồi mới lồng tiếng ----- */
const wfr = { cues: [], hist: cueHistory(), resolve: null, reject: null };

function wfrSnapshot() { wfr.hist.push(wfr.cues); $("wfr-undo").disabled = false; }
function wfrSet(cues) { wfr.cues = cues; wfrRender(); }

function wfrSeek(t) {
  const v = $("wf-pv-video");
  if (!v || $("wf-preview").hidden) return;
  try { v.currentTime = Math.max(0, t); v.play().catch(() => {}); } catch {}
}

function wfrRender() {
  const list = $("wfr-list");
  list.textContent = "";
  $("wfr-title").textContent = `Duyệt phụ đề gốc (${wfr.cues.length} dòng)`;
  wfr.cues.forEach((c, i) => {
    const row = document.createElement("div");
    row.className = "wfr-row";
    const idx = document.createElement("button");
    idx.type = "button";
    idx.className = "wfr-idx";
    idx.textContent = String(i + 1);
    idx.title = "Xem đoạn này";
    idx.addEventListener("click", () => wfrSeek(c[0]));
    const num = (val, onChange, label) => {
      const el = document.createElement("input");
      el.type = "number";
      el.step = "0.1";
      el.min = "0";
      el.className = "text-input";
      el.value = String(+val.toFixed(2));
      el.setAttribute("aria-label", label);
      el.addEventListener("change", () => onChange(Number(el.value)));
      return el;
    };
    const start = num(c[0], (v) => {
      if (!Number.isFinite(v) || v < 0) return wfrRender();
      wfrSnapshot();
      const end = c[0] + c[1];
      wfr.cues[i] = [v, Math.max(CUE_MIN_DUR, +(end - v).toFixed(3)), c[2]];
      wfrRender();
    }, `Dòng ${i + 1}: bắt đầu`);
    const end = num(c[0] + c[1], (v) => {
      if (!Number.isFinite(v) || v <= c[0]) return wfrRender();
      wfrSnapshot();
      wfr.cues[i] = [c[0], +(v - c[0]).toFixed(3), c[2]];
      wfrRender();
    }, `Dòng ${i + 1}: kết thúc`);
    const text = document.createElement("input");
    text.type = "text";
    text.className = "text-input wfr-text";
    text.value = c[2];
    text.maxLength = 300;
    text.setAttribute("aria-label", `Dòng ${i + 1}: nội dung`);
    text.addEventListener("change", () => {
      wfrSnapshot();
      wfr.cues[i] = [c[0], c[1], text.value];
    });
    const acts = document.createElement("div");
    acts.className = "wfr-acts";
    const mk = (label, title, fn) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn secondary small";
      b.textContent = label;
      b.title = title;
      b.addEventListener("click", fn);
      return b;
    };
    acts.append(
      mk("Tách", "Tách dòng tại vị trí con trỏ trong ô chữ", () => {
        const at = text.selectionStart;
        const out = at > 0 && at < text.value.length ? cueSplit(wfr.cues.map((x, k) => (k === i ? [x[0], x[1], text.value] : x)), i, at) : null;
        if (!out) return toast("Đặt con trỏ vào giữa dòng chữ rồi bấm Tách");
        wfrSnapshot();
        wfrSet(out);
      }),
      mk("Gộp", "Gộp với dòng kế tiếp", () => {
        const out = cueMerge(wfr.cues, i);
        if (!out) return toast("Đây là dòng cuối");
        wfrSnapshot();
        wfrSet(out);
      }),
      mk("Xoá", "Xoá dòng này", () => {
        wfrSnapshot();
        wfrSet(wfr.cues.filter((_, k) => k !== i));
      }),
    );
    row.append(idx, start, end, text, acts);
    list.appendChild(row);
  });
}

// Hiện khung duyệt; trả về Promise với các dòng đã sửa (người dùng bấm tiếp tục) hoặc lỗi "Đã huỷ"
function wfrAsk(cues, lang, title) {
  wfr.cues = cues.map((c) => [Number(c[0]) || 0, Math.max(CUE_MIN_DUR, Number(c[1]) || CUE_MIN_DUR), String(c[2] || "")]);
  wfr.hist = cueHistory();
  $("wfr-undo").disabled = true;
  $("wfr-panel").hidden = false;
  wfrRender();
  if (title) toast(`Duyệt phụ đề: ${title.slice(0, 60)}${lang ? " (" + langLabel(lang) + ")" : ""}`);
  $("wfr-panel").scrollIntoView({ block: "nearest" });
  return new Promise((resolve, reject) => { wfr.resolve = resolve; wfr.reject = reject; });
}

function wfrClose() {
  $("wfr-panel").hidden = true;
  wfr.resolve = wfr.reject = null;
}
function wfrCancel() {
  if (wfr.reject) {
    wf.cancelled = true;      // người dùng huỷ: dừng cả hàng đợi, không báo là lỗi
    wfr.reject(new Error("Đã huỷ"));
  }
  wfrClose();
}

$("wfr-continue").addEventListener("click", () => {
  if (!wfr.resolve) return;
  const cues = wfr.cues
    .map((c) => [c[0], c[1], c[2].replace(/\s+/g, " ").trim()])
    .filter((c) => c[2])
    .sort((a, b) => a[0] - b[0]);
  if (!cues.length) return toast("Chưa có dòng phụ đề nào, hãy thêm nội dung hoặc huỷ");
  const done = wfr.resolve;
  wfrClose();
  done(cues);
});
$("wfr-cancel").addEventListener("click", wfrCancel);
$("wfr-undo").addEventListener("click", () => {
  const prev = wfr.hist.pop();
  if (prev) wfrSet(prev);
  $("wfr-undo").disabled = wfr.hist.size === 0;
});
$("wfr-replace").addEventListener("click", () => {
  const find = $("wfr-find").value;
  if (!find) return toast("Nhập chữ cần tìm");
  const r = cueReplaceAll(wfr.cues, find, $("wfr-repl").value);
  if (!r.count) return toast("Không có dòng nào chứa chữ này");
  wfrSnapshot();
  wfrSet(r.cues);
  toast(`Đã thay ở ${r.count} dòng`);
});
$("wfr-shift-btn").addEventListener("click", () => {
  const d = Number($("wfr-shift").value);
  if (!Number.isFinite(d) || d === 0) return toast("Nhập số giây cần dời (âm là sớm hơn)");
  wfrSnapshot();
  wfrSet(cueShift(wfr.cues, d));
});
$("wfr-norm").addEventListener("click", () => {
  wfrSnapshot();
  wfrSet(cueNormalize(wfr.cues));
});
$("wf-review").addEventListener("change", () => { settings.review = $("wf-review").checked; saveSettings(); });

/* ----- Nhạc nền và trộn âm lượng (tuỳ chọn khác của quy trình 1) ----- */
function wfSyncBed() {
  $("wf-music-vol").value = Math.round(settings.musicVol * 100);
  $("wf-music-vol-l").textContent = `${Math.round(settings.musicVol * 100)}%`;
  $("wf-orig-vol").value = Math.round(settings.origVol * 100);
  $("wf-orig-vol-l").textContent = settings.origVol > 0 ? `${Math.round(settings.origVol * 100)}%` : "tắt";
  $("wf-duck").checked = settings.duck;
  $("wf-duck").disabled = settings.origVol <= 0;
  $("wf-music-name").textContent = wf.music ? wf.music.name : "Chưa chọn";
  $("wf-music-clear").hidden = !wf.music;
  $("wf-music-vol").disabled = !wf.music;
}
$("wf-music-vol").addEventListener("input", () => { settings.musicVol = Number($("wf-music-vol").value) / 100; saveSettings(); wfSyncBed(); });
$("wf-orig-vol").addEventListener("input", () => { settings.origVol = Number($("wf-orig-vol").value) / 100; saveSettings(); wfSyncBed(); });
$("wf-duck").addEventListener("change", () => { settings.duck = $("wf-duck").checked; saveSettings(); });
$("wf-music-clear").addEventListener("click", () => { wf.music = null; wfSyncBed(); });
$("wf-music-file").addEventListener("change", async () => {
  const input = $("wf-music-file");
  const file = input.files && input.files[0];
  input.value = "";
  if (!file) return;
  try {
    const up = await uploadEditFile(file);   // dùng chung với trình chỉnh sửa; mã tải lên sống 6 giờ
    if (!up.has_audio) throw new Error("File này không có âm thanh.");
    wf.music = { id: up.id, name: file.name };
  } catch (e) {
    wf.music = null;
    toast(e.message);
  }
  wfSyncBed();
});

/* ----- Video trong Kho: mọi video của Kho kèm dấu quy trình (server ghi vào chỉ mục Kho), tick để chạy lần lượt ----- */
// items: mục từ GET /api/library (có `flow`: null = chưa xử lý, hoặc {status: running|paused|done|error, job_id, error});
// selected: mã mục đã tick, giữ thứ tự tick (cũng là thứ tự chạy); run: mã -> ghi chú tạm trong phiên này (đang chạy / lỗi trước khi tạo tác vụ)
const wfq = { items: [], selected: new Set(), filter: "all", sig: "", timer: null, run: new Map() };

const WFQ_LABELS = { none: "Chưa xử lý", running: "Đang chạy", paused: "Tạm dừng", done: "Đã xong", error: "Lỗi" };
// Nhóm lọc: "đang trong quy trình" gồm cả video tạm dừng (chạy tiếp được)
const WFQ_FILTERS = [
  ["all", "Tất cả", null],
  ["none", "Chưa xử lý", ["none"]],
  ["active", "Đang xử lý", ["running", "paused"]],
  ["done", "Đã xong", ["done"]],
  ["error", "Lỗi", ["error"]],
];
const wfqState = (i) => (i.flow && i.flow.status) || "none";
const wfqById = (id) => wfq.items.find((i) => i.id === id);
// Video chờ chạy: đã tick, còn file và không đang chạy ở tác vụ khác (theo thứ tự tick)
const wfqPending = () => [...wfq.selected].map(wfqById).filter((i) => i && wfqState(i) !== "running");

function wfqSave() {   // nhớ phần đã tick để tải lại trang không mất (cũng là đường nhận từ tab Kho)
  try {
    if (wfq.selected.size) sessionStorage.setItem(FLOW_QUEUE_KEY, JSON.stringify([...wfq.selected]));
    else sessionStorage.removeItem(FLOW_QUEUE_KEY);
  } catch {}
}

// Nhãn nút chạy: ô link để trống và có video đã tick thì nút chạy cả hàng đợi, ô link có nội dung thì chạy link
function wfSyncRunLabel() {
  const n = wfqPending().length;
  const hasUrl = !!$("wf-url").value.trim();
  const queueMode = n > 0 && !hasUrl;
  $("wf-url").required = n === 0;
  $("wf-run").querySelector("span").textContent = queueMode ? `Chạy hàng đợi (${n})` : "Chạy quy trình";
  $("wf-bar-note").textContent = queueMode ? `Sẽ chạy ${n} video đã chọn trong Kho, lần lượt từng video với các tuỳ chọn ở bên phải.`
    : hasUrl ? `Sẽ chạy link đã dán${n ? ` (${n} video đã chọn trong Kho không chạy; xoá link để chạy hàng đợi)` : ""}.`
    : "Chọn video trong Kho hoặc dán một link để bắt đầu.";
}
$("wf-url").addEventListener("input", wfSyncRunLabel);

function wfqVisible() {
  const group = WFQ_FILTERS.find((f) => f[0] === wfq.filter);
  const q = $("wfq-q").value.trim().toLowerCase();
  return wfq.items.filter((i) =>
    (!group[2] || group[2].includes(wfqState(i))) &&
    (!q || `${i.title || ""} ${i.channel || ""} ${i.platform || ""}`.toLowerCase().includes(q)));
}

function wfqRenderFilters() {
  const box = $("wfq-state");
  box.textContent = "";
  for (const [key, label, states] of WFQ_FILTERS) {
    const n = states ? wfq.items.filter((i) => states.includes(wfqState(i))).length : wfq.items.length;
    const lab = document.createElement("label");
    const inp = document.createElement("input");
    inp.type = "radio";
    inp.name = "wfq-state";
    inp.value = key;
    inp.checked = wfq.filter === key;
    inp.addEventListener("change", () => { wfq.filter = key; wfqRender(); });
    const span = document.createElement("span");
    span.textContent = `${label} (${n})`;
    lab.append(inp, span);
    box.appendChild(lab);
  }
}

function wfqRow(i) {
  const st = wfqState(i);
  const local = wfq.run.get(i.id);
  const row = document.createElement("div");
  row.className = "dd-row wfq-row";
  const tick = document.createElement("input");
  tick.type = "checkbox";
  tick.checked = wfq.selected.has(i.id);
  tick.disabled = st === "running" || wf.busy;
  tick.setAttribute("aria-label", "Chọn video này để chạy quy trình");
  tick.addEventListener("change", () => {
    if (tick.checked) wfq.selected.add(i.id); else wfq.selected.delete(i.id);
    wfqSave();
    wfSyncRunLabel();
  });
  row.appendChild(tick);
  if (i.has_thumb) {
    const img = document.createElement("img");
    img.className = "wfq-thumb";
    img.alt = "";
    img.loading = "lazy";
    img.src = `/api/library/${encodeURIComponent(i.id)}/thumb`;
    row.appendChild(img);
  }
  const text = document.createElement("div");
  text.className = "dd-text";
  const name = document.createElement("span");
  name.className = "dd-name";
  name.textContent = i.title || "(Không có tiêu đề)";
  const meta = document.createElement("small");
  const extra = local ? local.note : st === "error" && i.flow.error ? i.flow.error : "";
  const by = i.flow && i.flow.by ? `Quy trình theo lịch: ${i.flow.by}` : "";
  meta.textContent = [i.platform, i.channel, i.duration ? formatDuration(i.duration) : "", i.split ? "hình + tiếng riêng" : "", by, extra].filter(Boolean).join(" · ");
  text.append(name, meta);
  row.appendChild(text);

  const shown = local && local.state === "run" ? "running" : st;
  row.appendChild(stateBadge(shown, WFQ_LABELS[shown]));

  const jobId = i.flow && i.flow.job_id;
  if (jobId && !wf.busy) {
    const open = document.createElement("button");
    open.type = "button";
    open.className = "btn secondary small";
    open.append(iconEl(st === "done" ? "ui-eye" : st === "running" ? "ui-refresh" : "ui-play"), document.createTextNode(st === "done" ? "Xem kết quả" : st === "running" ? "Theo dõi" : "Mở"));
    open.addEventListener("click", async () => { await wfOpenJob(jobId); $("wf-result").scrollIntoView({ behavior: "smooth", block: "start" }); });
    row.appendChild(open);
  }
  if (st !== "none" && st !== "running" && !wf.busy) {
    const reset = document.createElement("button");
    reset.type = "button";
    reset.className = "btn secondary small";
    reset.append(iconEl("ui-refresh"), document.createTextNode("Đặt lại"));
    reset.title = "Đánh dấu video này là chưa xử lý (không xoá kết quả đã tạo)";
    reset.addEventListener("click", async () => {
      reset.disabled = true;
      try {
        const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/flow`, { method: "DELETE" });
        if (!res.ok) throw new Error((await jsonOrEmpty(res)).detail || "Không đặt lại được");
        wfq.run.delete(i.id);
        await wfqLoad();
      } catch (e) {
        toast(e.message);
        reset.disabled = false;
      }
    });
    row.appendChild(reset);
  }
  return row;
}

function wfqRender() {
  $("wf-queue").hidden = !wfq.items.length;
  $("wfq-count").textContent = String(wfq.items.length);
  wfqRenderFilters();
  const list = $("wfq-list");
  list.textContent = "";
  const items = wfqVisible();
  for (const i of items) list.appendChild(wfqRow(i));
  if (!items.length && wfq.items.length) {
    const none = document.createElement("div");
    none.className = "hint";
    none.textContent = "Không có video nào khớp bộ lọc.";
    list.appendChild(none);
  }
  $("wfq-pick").disabled = $("wfq-clear").disabled = wf.busy;
  wfSyncRunLabel();
}

// Đọc lại Kho (dấu quy trình do server giữ). Còn video đang chạy thì tự đọc lại sau vài giây để dấu luôn mới.
async function wfqLoad() {
  clearTimeout(wfq.timer);
  let d;
  try {
    const res = await fetch("/api/library");
    d = await jsonOrEmpty(res);
    if (!res.ok) return;
  } catch { return; }
  wfq.items = (d.items || []).filter((i) => !i.missing && !i.product);   // thành phẩm của quy trình không phải nguồn
  const lost = [...wfq.selected].filter((id) => !wfqById(id));
  for (const id of lost) wfq.selected.delete(id);
  wfqSave();
  wfqRender();
  if (lost.length) $("wfq-note").textContent = `${lost.length} video không còn trong Kho nên đã bỏ khỏi hàng đợi.`;
  if (wfq.items.some((i) => wfqState(i) === "running")) wfq.timer = setTimeout(wfqLoad, 4000);
}

// Chi tiết một mục (có mô tả, danh sách Kho không gửi) ngay trước khi chạy; null nếu mục đã mất
async function wfqDetail(id) {
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(id)}`);
    const d = await jsonOrEmpty(res);
    return res.ok && !d.missing ? d : null;
  } catch { return null; }
}

// Chạy lần lượt từng video đã tick với cùng một bộ tuỳ chọn đang chọn ở form (ngôn ngữ, giọng, xuất video...).
// Huỷ hoặc tạm dừng thì dừng cả hàng đợi, các video còn lại vẫn được tick để chạy tiếp sau.
async function wfRunQueue() {
  if (wf.busy) return;
  if (![...$("wf-langs").querySelectorAll("input:checked")].length) return setWfError("Hãy chọn ít nhất một ngôn ngữ.");
  const todo = wfqPending();
  if (!todo.length) return;
  let ok = 0, n = 0, stopped = false;
  for (const q of todo) {
    n++;
    wfq.run.set(q.id, { state: "run", note: `Đang chạy (${n}/${todo.length})` });
    wfqRender();
    $("wfq-note").textContent = `Hàng đợi: đang xử lý video ${n}/${todo.length}...`;
    const detail = await wfqDetail(q.id);
    const r = detail ? await wfRunOne({ lib: detail, quiet: true }) : { ok: false, error: "Video không còn trong Kho" };
    const paused = !!r && r.error === "Đã tạm dừng";
    wfq.run.delete(q.id);
    if (r && r.ok) {
      wfq.selected.delete(q.id);
      ok++;
    } else if (!(r && r.error === "Đã huỷ")) {   // huỷ thì không ghi lỗi, video vẫn được tick
      wfq.run.set(q.id, { state: "error", note: (r && r.error) || "Không chạy được" });
    }
    wfqSave();
    await wfqLoad();                              // dấu quy trình mới nhất từ server
    if (wf.cancelled || paused) { stopped = true; break; }   // huỷ/tạm dừng: dừng cả hàng đợi
  }
  $("wfq-note").textContent = stopped
    ? `Đã dừng hàng đợi: xong ${ok}/${todo.length} video, các video còn lại giữ nguyên để chạy tiếp.`
    : `Hàng đợi xong: ${ok}/${todo.length} video${ok < todo.length ? ", còn lỗi ở các video có ghi chú, bấm chạy lại để thử lại" : ""}. Xem kết quả từng video ở nút bên cạnh hoặc trong Lịch sử quy trình.`;
}

$("wfq-pick").addEventListener("click", () => {
  if (wf.busy) return;
  for (const i of wfqVisible()) if (wfqState(i) !== "running") wfq.selected.add(i.id);
  wfqSave();
  wfqRender();
});
$("wfq-clear").addEventListener("click", () => {
  if (wf.busy) return;
  wfq.selected.clear();
  wfqSave();
  wfqRender();
  $("wfq-note").textContent = "";
});
$("wfq-q").addEventListener("input", wfqRender);

/* ----- Quy trình theo lịch: lưu các tuỳ chọn của form thành quy trình chạy theo lịch (backend/services/workflows.py) ----- */
// Ảnh chụp các lựa chọn hiện tại: form Quy trình 1 + phần liên quan trong Cài đặt (giọng, tốc độ, kiểu phụ đề...)
function wfAutoOptions() {
  const render = $("wf-render").checked;
  return {
    langs: [...$("wf-langs").querySelectorAll("input:checked")].map((i) => i.value),
    gender: document.querySelector('input[name="wf-gender"]:checked').value,
    voices: Object.keys(settings.voices).length ? { ...settings.voices } : null,
    rate: settings.rate,
    render,
    export_srt: $("wf-srt").checked,
    burn_subs: render && $("wf-burn").checked,
    srt_facebook: settings.fbSrt,
    sub_style: subStyleBody(),
    genre: settings.genre || null,
    style_note: settings.styleNote || null,
    orig_volume: settings.origVol,
    duck: settings.duck,
    vi_keep: $("wf-vi-keep").checked,
    vi_default: $("wf-vi-default").value || null,
    src_lang: $("wf-src-lang").value || null,
    hard_subs: $("wf-hardsub").checked,
    hard_sub_lang: $("wf-hardsub").checked ? $("wf-hardsub-lang").value || null : null,
    cover: wfCoverBody(),
  };
}

async function wfAutoLoad() {
  let d;
  try {
    const res = await fetch("/api/workflows");
    d = await jsonOrEmpty(res);
    if (!res.ok) return;                         // Kho tắt hoặc chưa chạy local: không hiện khung
  } catch { return; }
  $("wf-auto").hidden = false;
  const sel = $("wf-auto-target");
  const cur = sel.value;
  sel.textContent = "";
  const none = document.createElement("option");
  none.value = "";
  none.textContent = "Tạo quy trình mới";
  sel.appendChild(none);
  for (const w of d.workflows) {
    const o = document.createElement("option");
    o.value = w.id;
    o.textContent = `Cập nhật tuỳ chọn: ${w.name}`;
    sel.appendChild(o);
  }
  sel.value = d.workflows.some((w) => w.id === cur) ? cur : "";
  $("wf-auto-name").hidden = !!sel.value;
}
$("wf-auto-target").addEventListener("change", () => { $("wf-auto-name").hidden = !!$("wf-auto-target").value; });

$("wf-auto-save").addEventListener("click", async () => {
  const options = wfAutoOptions();
  const id = $("wf-auto-target").value;
  const name = $("wf-auto-name").value.trim();
  if (!options.langs.length) return toast("Hãy chọn ít nhất một ngôn ngữ.");
  if (!id && !name) return toast("Hãy đặt tên cho quy trình mới.");
  const btn = $("wf-auto-save");
  btn.disabled = true;
  try {
    const res = await fetch(id ? `/api/workflows/${encodeURIComponent(id)}` : "/api/workflows", {
      method: id ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(id ? { options } : { name, options }),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được quy trình");
    $("wf-auto-name").value = "";
    $("wf-auto-note").textContent = id
      ? "Đã cập nhật tuỳ chọn. Nguồn video và lịch chạy đặt ở tab Lịch."
      : "Đã tạo quy trình. Vào tab Lịch để chọn nguồn video, đặt lịch và bật tự chạy.";
    await wfAutoLoad();
  } catch (e) {
    $("wf-auto-note").textContent = e.message;
  } finally {
    btn.disabled = false;
  }
});

function resetWorkflowView() {
  if (!wf.busy) {
    if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
    wf.result = wf.edited = wf.sourceId = wf.info = null;
    $("wf-result").textContent = "";
    $("wf-steps").hidden = true;
  }
}

// Bản xuất của trình chỉnh sửa nhúng được gắn lại vào kết quả quy trình
ed.onEdited = wfOnEdited;
ed.isCovered = (st) => !!(ed.inFlow && wf.edited && wf.edited.id === st.id);

initFlowTab();
wfAutoLoad();
try { for (const id of JSON.parse(sessionStorage.getItem(FLOW_QUEUE_KEY) || "[]").slice(0, 50)) wfq.selected.add(String(id)); } catch {}
wfqLoad();
