/* Trình dựng video (ffmpeg chạy trên máy): dùng ở trang Chỉnh sửa và nhúng trong trang Quy trình. */

const exportProgress = createProgress($("e-pbar"));      // thanh ngay dưới nút Xuất của trình chỉnh sửa

/* ----- Trình dựng video (ffmpeg chạy trên máy) ----- */
const ed = {
  onEdited: null,        // hàm (st): trang Quy trình đăng ký để gắn bản xuất vào kết quả quy trình
  isCovered: null,       // hàm (st): true khi bản xuất đã hiện ở kết quả quy trình (ẩn khung "Hoàn tất")
  source: null,          // "analysis" | "upload" | "subs"
  duration: 0,
  start: 0,
  end: 0,
  t: 0,                  // vị trí con trỏ (giây)
  upload: null,          // { id, name, duration, has_video, has_audio }
  objUrl: null,
  cues: [],              // các dòng phụ đề đang sửa: [bắt đầu, độ dài, chữ]
  cueLang: "vi",
  sel: -1,               // dòng phụ đề đang chọn
  fileCues: null,        // phụ đề đọc từ file của người dùng
  logo: null,            // { id, fx, fy }
  regions: [],           // vùng che chữ gốc: { x, y, w, h, mode, start, end }, toạ độ 0..1 trên khung hình, thời gian theo video nguồn
  altAudio: "",          // mã nguồn tiếng lồng đang chọn
  mute: false,           // tắt tiếng: áp dụng cho cả xem trước và file xuất
  busy: false,
  jobId: null,
  cancelled: false,
};
const pv = $("pv-video");
const pa = $("pv-audio");
const clampN = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const eSubMode = () => document.querySelector('input[name="e-submode"]:checked')?.value || "soft";
const hasMedia = () => !!pv.getAttribute("src");
const useAudioEl = () => !!pa.getAttribute("src");
const edTime = (s) => `${formatDuration(Math.floor(Math.max(0, s)))}.${Math.floor((Math.max(0, s) % 1) * 10)}`;
const pctOf = (t) => (ed.duration ? clampN((t / ed.duration) * 100, 0, 100) : 0);

function setEditError(msg) {
  $("e-error").textContent = msg;
  $("e-error").style.display = msg ? "block" : "none";
}

/* --- Xem trước --- */
// Tiếng đi qua #pv-audio khi tách luồng/chọn tiếng lồng; hình luôn tắt tiếng trong trường hợp đó
function syncMute() {
  pv.muted = ed.mute || useAudioEl();
  pa.muted = ed.mute;
  $("pv-mute").textContent = ed.mute ? "🔇" : "🔊";
  $("pv-mute").setAttribute("aria-pressed", String(ed.mute));
  $("e-mute").checked = ed.mute;
}

function setMute(on) {
  ed.mute = on;
  syncMute();
  if (ed.duration) renderRange();
}
$("pv-mute").addEventListener("click", () => setMute(!ed.mute));
$("e-mute").addEventListener("change", () => setMute($("e-mute").checked));

function edPause() {
  pv.pause();
  pa.pause();
  $("pv-play").textContent = "▶";
}

function resetMedia() {
  edPause();
  for (const m of [pv, pa]) {
    m.removeAttribute("src");
    m.load();
  }
  if (ed.objUrl) { URL.revokeObjectURL(ed.objUrl); ed.objUrl = null; }
  syncMute();
  $("pv-wrap").classList.remove("has-media");
  $("pv-wrap").style.aspectRatio = "";
}

function edSeek(t) {
  ed.t = clampN(t, 0, ed.duration || 0);
  if (hasMedia()) pv.currentTime = ed.t;
  if (useAudioEl()) pa.currentTime = ed.t;
  renderPlayhead();
  updateOverlay();
}

function edTick() {
  if (pv.paused) return;
  if (!pv.paused) {
    ed.t = pv.currentTime;
    if (ed.t >= ed.end - 0.03) {
      edPause();
      edSeek(ed.start);
      return;
    }
    if (useAudioEl() && Math.abs(pa.currentTime - ed.t) > 0.3) pa.currentTime = ed.t;   // giữ tiếng khớp hình
    renderPlayhead();
    updateOverlay();
    requestAnimationFrame(edTick);
  }
}

function edTogglePlay() {
  if (!hasMedia() || !ed.duration) return;
  if (!pv.paused) return edPause();
  if (ed.t < ed.start || ed.t >= ed.end - 0.05) edSeek(ed.start);
  syncMute();
  pv.play().catch(() => toast("Trình duyệt không phát được video này"));
  if (useAudioEl()) { pa.currentTime = pv.currentTime; pa.play().catch(() => {}); }
  $("pv-play").textContent = "⏸";
  requestAnimationFrame(edTick);
}
$("pv-play").addEventListener("click", edTogglePlay);
pv.addEventListener("ended", () => { edPause(); edSeek(ed.start); });
pv.addEventListener("click", edTogglePlay);

pv.addEventListener("loadedmetadata", () => {
  if (pv.videoWidth) $("pv-wrap").style.aspectRatio = `${pv.videoWidth} / ${pv.videoHeight}`;
  if (!ed.duration && isFinite(pv.duration)) {
    ed.duration = pv.duration;
    ed.start = 0;
    ed.end = ed.duration;
    renderTimeline();
  }
  $("pv-wrap").classList.add("has-media");
});
pv.addEventListener("error", () => { if (hasMedia()) setEditError("Không xem trước được video này (vẫn có thể cắt và xuất bình thường)."); });

function updateOverlay() {
  $("pv-time").textContent = `${edTime(ed.t)} / ${edTime(ed.duration)}`;
  const cue = ed.cues.find(([s, d]) => ed.t >= s && ed.t < s + d);
  $("pv-sub").textContent = cue ? cue[2] : "";
  // Vùng che chỉ hiện đậm khi con trỏ nằm trong đoạn áp dụng của nó
  [...$("pv-regions").children].forEach((el, i) => {
    const r = ed.regions[i];
    el.classList.toggle("off", !!r && (ed.t < r.start || (r.end != null && ed.t >= r.end)));
  });
}

/* --- Timeline --- */
function renderRuler() {
  const ruler = $("tl-ruler");
  ruler.textContent = "";
  if (!ed.duration) return;
  const steps = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600];
  const step = steps.find((s) => ed.duration / s <= 10) || 3600;
  for (let t = 0; t <= ed.duration; t += step) {
    const tick = document.createElement("div");
    tick.className = "tick";
    tick.style.left = pctOf(t) + "%";
    tick.textContent = formatDuration(t);
    ruler.appendChild(tick);
  }
}

function laneTrack(laneId, label, cls) {
  const lane = $(laneId);
  lane.textContent = "";
  if (!ed.duration) return lane;
  const clip = document.createElement("div");
  clip.className = "tl-clip" + (cls ? " " + cls : "");
  clip.textContent = label;
  lane.appendChild(clip);
  const l = document.createElement("div");
  l.className = "tl-dim";
  l.style.cssText = `left:0;width:${pctOf(ed.start)}%`;
  const r = document.createElement("div");
  r.className = "tl-dim";
  r.style.cssText = `left:${pctOf(ed.end)}%;right:0`;
  lane.append(l, r);
  return lane;
}

// Cập nhật vị trí tay nắm/vùng tối/nhãn tại chỗ khi đang kéo (dựng lại DOM sẽ làm mất tay nắm đang kéo)
function updateRangeLive() {
  for (const id of ["tl-video", "tl-audio"]) {
    const dims = $(id).querySelectorAll(".tl-dim");
    if (dims.length === 2) {
      dims[0].style.width = pctOf(ed.start) + "%";
      dims[1].style.left = pctOf(ed.end) + "%";
    }
  }
  const handles = $("tl-video").querySelectorAll(".tl-handle");
  if (handles.length === 2) {
    handles[0].style.left = pctOf(ed.start) + "%";
    handles[1].style.left = pctOf(ed.end) + "%";
  }
  $("e-start-l").textContent = edTime(ed.start);
  $("e-end-l").textContent = edTime(ed.end);
  $("e-len").textContent = edTime(ed.end - ed.start);
}

function renderRange() {
  const info = ed.source === "analysis" ? (lastAnalysis?.title || "Video") : ed.upload ? ed.upload.name : "Phụ đề";
  const vlane = laneTrack("tl-video", ed.source === "subs" ? "Không có hình" : info, "");
  if (vlane && ed.duration && ed.source !== "subs") {
    for (const side of ["start", "end"]) {
      const h = document.createElement("div");
      h.className = "tl-handle";
      h.style.left = pctOf(ed[side]) + "%";
      h.addEventListener("pointerdown", (e) => dragTime(e, (t) => {
        if (side === "start") ed.start = clampN(t, 0, ed.end - 0.2);
        else ed.end = clampN(t, ed.start + 0.2, ed.duration);
        edSeek(side === "start" ? ed.start : ed.end);          // con trỏ đi theo tay nắm để thấy đúng khung hình
        updateRangeLive();
      }));
      vlane.appendChild(h);
    }
  }
  laneTrack(
    "tl-audio",
    ed.source === "subs" ? "Không có âm thanh" : ed.mute ? "Đã bỏ âm thanh" : ($("e-audio").selectedOptions[0]?.textContent || "Tiếng gốc"),
    "audio" + (ed.mute ? " muted" : "")
  );
  $("e-start-l").textContent = edTime(ed.start);
  $("e-end-l").textContent = edTime(ed.end);
  $("e-len").textContent = edTime(ed.end - ed.start);
}

/* --- Công cụ sửa cả bản phụ đề (hàm thuần ở features/cue-tools.js) --- */
const edCueHist = cueHistory();

function edCueSnap() {   // lưu trạng thái trước khi sửa để hoàn tác; không lưu trùng liên tiếp
  const cur = JSON.stringify(ed.cues);
  const last = edCueHist.peek();
  if (!last || JSON.stringify(last) !== cur) edCueHist.push(ed.cues);
  $("e-ct-undo").disabled = false;
}

function edCueApply(cues, keepSel = true) {
  ed.cues = cues;
  if (!keepSel || ed.sel >= cues.length) ed.sel = -1;
  renderCues();
  updateOverlay();
}

function renderCues() {
  const lane = $("tl-subs");
  $("e-ct").hidden = !ed.cues.length;
  lane.textContent = "";
  ed.cues.forEach(([s, d, text], i) => {
    const b = document.createElement("div");
    b.className = "cue-block" + (i === ed.sel ? " sel" : "");
    b.style.left = pctOf(s) + "%";
    b.style.width = Math.max(0.3, pctOf(s + d) - pctOf(s)) + "%";
    b.textContent = text;
    b.title = text;
    b.addEventListener("pointerdown", (e) => e.stopPropagation());
    b.addEventListener("click", () => { selectCue(i); edSeek(s); });
    lane.appendChild(b);
  });
  renderCueEditor();
}

function renderPlayhead() {
  $("tl-playhead").style.left = pctOf(ed.t) + "%";
}

function renderTimeline() {
  renderRuler();
  renderRange();
  renderCues();
  renderPlayhead();
  updateOverlay();
}

// Kéo chuột/ngón tay theo trục thời gian; gọi onTime(giây) liên tục
function dragTime(e, onTime) {
  e.preventDefault();
  e.stopPropagation();
  const rect = $("tl-ruler").getBoundingClientRect();
  const at = (x) => clampN((x - rect.left) / rect.width, 0, 1) * ed.duration;
  const el = e.currentTarget;
  try { el.setPointerCapture(e.pointerId); } catch {}
  const move = (ev) => onTime(at(ev.clientX));
  const up = () => {
    el.removeEventListener("pointermove", move);
    el.removeEventListener("pointerup", up);
    el.removeEventListener("pointercancel", up);
  };
  el.addEventListener("pointermove", move);
  el.addEventListener("pointerup", up);
  el.addEventListener("pointercancel", up);
  onTime(at(e.clientX));
}
for (const id of ["tl-ruler", "tl-video", "tl-audio", "tl-subs"]) {
  $(id).addEventListener("pointerdown", (e) => {
    if (ed.duration) dragTime(e, (t) => edSeek(t));
  });
}

function setRangeFromPlayhead(side) {
  if (!ed.duration) return;
  if (side === "start") ed.start = clampN(ed.t, 0, ed.end - 0.2);
  else ed.end = clampN(ed.t, ed.start + 0.2, ed.duration);
  renderRange();
}
$("ed-in").addEventListener("click", () => setRangeFromPlayhead("start"));
$("ed-out").addEventListener("click", () => setRangeFromPlayhead("end"));

document.addEventListener("keydown", (e) => {
  if ($("edit-panel").style.display !== "block" || (e.target instanceof Element && e.target.closest("input, textarea, select"))) return;
  if (e.code === "Space") { e.preventDefault(); edTogglePlay(); }
  else if (e.key === "m" || e.key === "M") setMute(!ed.mute);
  else if (e.key === "i" || e.key === "I") setRangeFromPlayhead("start");
  else if (e.key === "o" || e.key === "O") setRangeFromPlayhead("end");
  else if (e.key === "ArrowLeft") edSeek(ed.t - (e.shiftKey ? 5 : 0.5));
  else if (e.key === "ArrowRight") edSeek(ed.t + (e.shiftKey ? 5 : 0.5));
});

/* --- Nguồn --- */
function setSourceInfo(text) {
  $("ed-source-info").textContent = text || "";
}

function populateAudioChoices(a) {
  const sel = $("e-audio");
  sel.textContent = "";
  const tracks = a ? (a.audio_tracks || []).filter((t) => t.proxy_url) : [];
  $("e-audio-wrap").style.display = tracks.length ? "flex" : "none";
  ed.altAudio = "";
  if (!tracks.length) return;
  const o = document.createElement("option");
  o.value = "";
  o.textContent = "Tiếng gốc của video";
  sel.appendChild(o);
  for (const t of tracks) {
    const op = document.createElement("option");
    op.value = t.proxy_url;
    op.textContent = `Tiếng ${langName(t.lang).replace(/^tiếng /, "")}${t.default ? " (gốc)" : ""}`;
    sel.appendChild(op);
  }
}

function applyAudioChoice() {
  const a = lastAnalysis;
  ed.altAudio = $("e-audio").value;
  if (ed.source !== "analysis" || !a) return;
  const wasPlaying = !pv.paused;
  edPause();
  if (a.split) {
    pa.src = ed.altAudio || a.split.audio.proxy_url;
  } else if (ed.altAudio) {
    pa.src = ed.altAudio;
  } else {
    pa.removeAttribute("src");
    pa.load();
  }
  syncMute();
  renderRange();
  if (wasPlaying) edTogglePlay();
}
$("e-audio").addEventListener("change", applyAudioChoice);

function afterSourceChange(duration) {
  ed.duration = duration || 0;
  ed.start = 0;
  ed.end = ed.duration;
  ed.t = 0;
  $("pv-wrap").classList.toggle("has-media", hasMedia());
  renderTimeline();
  refreshEditForm();
}

function useAnalysisSource() {
  const a = lastAnalysis;
  setEditError("");
  if (!a || !(a.proxy_url || (a.split && a.split.video.proxy_url))) {
    $("pv-empty").textContent = "Chưa có video nào. Hãy lấy thông tin một link ở tab \"Tải video\" rồi bấm nút ✂ ở phần kết quả.";
    return;
  }
  resetMedia();
  ed.source = "analysis";
  ed.upload = null;
  $("pv-empty").textContent = "";
  pv.src = a.split ? a.split.video.proxy_url : a.proxy_url;
  populateAudioChoices(a);
  if (a.split) pa.src = a.split.audio.proxy_url;
  syncMute();
  setSourceInfo(a.title || "Video vừa lấy thông tin");
  if (!$("e-name").value) $("e-name").value = slugify(a.title || "") || "video";
  afterSourceChange(a.duration || 0);
}
$("ed-src-analysis").addEventListener("click", useAnalysisSource);

function useSubsSource() {
  resetMedia();
  ed.source = "subs";
  ed.upload = null;
  populateAudioChoices(null);
  $("pv-empty").textContent = "Chế độ chỉ phụ đề: lấy phụ đề ở khung bên phải rồi chỉnh và xuất file .srt.";
  setSourceInfo("");
  if ($("e-sub-src").value === "none") $("e-sub-src").value = "file";
  afterSourceChange(ed.cues.length ? Math.max(...ed.cues.map((c) => c[0] + c[1])) : 0);
}
$("ed-src-subs").addEventListener("click", useSubsSource);

async function uploadEditFile(file) {
  const prog = mainProgress.start(`Đang tải "${file.name}" lên...`);
  try {
    const res = await fetch(`/api/edit/upload?name=${encodeURIComponent(file.name)}`, { method: "POST", body: file });
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không tải được file lên");
    prog.end("Đã tải lên");
    return data;
  } catch (e) {
    prog.fail();
    throw e;
  }
}

// Dùng một file đã có ở server (tải lên hoặc kết quả quy trình) làm nguồn; url dùng để xem trước
function useUploadSource(up, url, nameBase, isObjectUrl) {
  resetMedia();
  ed.source = "upload";
  ed.upload = up;
  populateAudioChoices(null);
  if (isObjectUrl) ed.objUrl = url;
  pv.src = url;
  $("pv-empty").textContent = up.has_video ? "" : "Tệp chỉ có âm thanh";
  setSourceInfo(`${up.name} · ${up.duration ? formatDuration(Math.floor(up.duration)) : "?"}`);
  if (nameBase) $("e-name").value = nameBase;
  if (!up.has_video) $("e-output").value = "mp3";
  afterSourceChange(up.duration || 0);
}

$("e-file").addEventListener("change", async () => {
  const file = $("e-file").files[0];
  setEditError("");
  if (!file) return;
  try {
    const up = await uploadEditFile(file);
    useUploadSource(up, URL.createObjectURL(file), $("e-name").value ? "" : slugify(file.name.replace(/\.[^.]+$/, "")) || "video", true);
  } catch (e) {
    setEditError(e.message);
  }
  $("e-file").value = "";
});

/* --- Phụ đề --- */
$("e-ct-replace").addEventListener("click", () => {
  const find = $("e-ct-find").value;
  if (!find) return setEditError("Nhập chữ cần tìm.");
  const r = cueReplaceAll(ed.cues, find, $("e-ct-repl").value);
  if (!r.count) return toast("Không có dòng nào chứa chữ này");
  edCueSnap();
  edCueApply(r.cues);
  toast(`Đã thay ở ${r.count} dòng`);
});
$("e-ct-shift-btn").addEventListener("click", () => {
  const d = Number($("e-ct-shift").value);
  if (!Number.isFinite(d) || d === 0) return toast("Nhập số giây cần dời (âm là sớm hơn)");
  edCueSnap();
  edCueApply(cueShift(ed.cues, d));
});
$("e-ct-norm").addEventListener("click", () => { edCueSnap(); edCueApply(cueNormalize(ed.cues)); });
$("e-ct-undo").addEventListener("click", () => {
  const prev = edCueHist.pop();
  if (prev) edCueApply(prev);
  $("e-ct-undo").disabled = edCueHist.size === 0;
});
$("e-cue-split").addEventListener("click", () => {
  if (ed.sel < 0) return;
  const text = $("e-cue-text");
  const at = text.selectionStart;
  const cues = ed.cues.map((c, k) => (k === ed.sel ? [c[0], c[1], text.value] : c));   // kể cả chữ đang gõ dở
  const out = at > 0 && at < text.value.length ? cueSplit(cues, ed.sel, at) : null;
  if (!out) return toast("Đặt con trỏ vào giữa dòng chữ rồi bấm Tách");
  edCueSnap();
  edCueApply(out);
});
$("e-cue-merge").addEventListener("click", () => {
  if (ed.sel < 0) return;
  const out = cueMerge(ed.cues, ed.sel);
  if (!out) return toast("Đây là dòng cuối");
  edCueSnap();
  edCueApply(out);
});
for (const id of ["e-cue-text", "e-cue-start", "e-cue-dur"]) $(id).addEventListener("focus", edCueSnap);   // một lần sửa = một bước hoàn tác

function selectCue(i) {
  ed.sel = i;
  renderCues();
}

function renderCueEditor() {
  const cue = ed.cues[ed.sel];
  $("e-cue-editor").style.display = cue ? "block" : "none";
  if (!cue) return;
  $("e-cue-text").value = cue[2];
  $("e-cue-start").value = cue[0].toFixed(1);
  $("e-cue-dur").value = cue[1].toFixed(1);
}

function cueChanged(rerender) {
  const cue = ed.cues[ed.sel];
  if (!cue) return;
  cue[2] = $("e-cue-text").value;
  cue[0] = Math.max(0, Number($("e-cue-start").value) || 0);
  cue[1] = Math.max(0.2, Number($("e-cue-dur").value) || 0.2);
  if (rerender) {
    const cur = cue;
    ed.cues.sort((a, b) => a[0] - b[0]);
    ed.sel = ed.cues.indexOf(cur);
    renderCues();
  } else {
    // chỉ cập nhật chữ trên khối đang chọn để không mất vị trí con trỏ trong ô nhập
    const block = $("tl-subs").children[ed.sel];
    if (block) { block.textContent = cue[2]; block.title = cue[2]; }
  }
  updateOverlay();
}
$("e-cue-text").addEventListener("input", () => cueChanged(false));
$("e-cue-start").addEventListener("change", () => cueChanged(true));
$("e-cue-dur").addEventListener("change", () => cueChanged(true));
$("e-cue-del").addEventListener("click", () => {
  if (ed.sel < 0) return;
  edCueSnap();
  ed.cues.splice(ed.sel, 1);
  ed.sel = -1;
  renderCues();
  updateOverlay();
});
$("e-cue-add").addEventListener("click", () => {
  if (!ed.duration) return setEditError("Hãy chọn nguồn trước khi thêm phụ đề.");
  edCueSnap();
  ed.cues.push([ed.t, Math.min(2, Math.max(0.5, ed.duration - ed.t)), "Phụ đề mới"]);
  ed.cues.sort((a, b) => a[0] - b[0]);
  ed.sel = ed.cues.findIndex((c) => c[2] === "Phụ đề mới" && c[0] === ed.t);
  renderCues();
  updateOverlay();
});

function parseSubtitleFile(text) {
  const cues = [];
  const toSec = (h, m, s, ms) => Number(h || 0) * 3600 + Number(m) * 60 + Number(s) + Number(ms.padEnd(3, "0")) / 1000;
  const re = /(?:(\d+):)?(\d+):(\d+)[.,](\d{1,3})\s*-->\s*(?:(\d+):)?(\d+):(\d+)[.,](\d{1,3})/;
  for (const block of text.replace(/\r/g, "").split(/\n{2,}/)) {
    const lines = block.split("\n");
    const i = lines.findIndex((l) => re.test(l));
    if (i === -1) continue;
    const m = lines[i].match(re);
    const start = toSec(m[1], m[2], m[3], m[4]);
    const end = toSec(m[5], m[6], m[7], m[8]);
    const body = lines.slice(i + 1).join(" ").replace(/<[^>]+>/g, "").trim();
    if (body && end > start) cues.push([start, end - start, body]);
  }
  return cues;
}

$("e-sub-file").addEventListener("change", async () => {
  const file = $("e-sub-file").files[0];
  ed.fileCues = null;
  if (!file) return;
  const cues = parseSubtitleFile(await file.text());
  if (!cues.length) { $("e-sub-info").textContent = "Không đọc được dòng phụ đề nào trong file này."; return; }
  ed.fileCues = cues;
  $("e-sub-info").textContent = `Đọc được ${cues.length} dòng phụ đề. Bấm "Lấy phụ đề".`;
  if (!$("e-name").value) $("e-name").value = slugify(file.name.replace(/\.[^.]+$/, "")) || "phu_de";
});

// Lấy các dòng phụ đề theo nguồn đã chọn (tải/dịch khi cần)
async function fetchEditCues(choice, prog) {
  if (choice === "stt") {
    const src = ed.source === "analysis" ? analysisSources(lastAnalysis) : { video: { kind: "upload", ref: ed.upload.id } };
    prog.set("Đang nhận dạng giọng nói...");
    const res = await fetch("/api/stt/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(src) });
    const job = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không bắt đầu được nhận dạng giọng nói");
    const st = await pollJob(job.id, prog, () => false);
    return { cues: st.result.cues, lang: st.result.lang || "und" };
  }
  if (choice === "file") {
    if (!ed.fileCues) throw new Error("Hãy chọn file phụ đề (.srt hoặc .vtt).");
    return { cues: ed.fileCues, lang: "vi" };
  }
  const pageUrl = $("url").value.trim();
  const key = "analysis:" + pageUrl;
  let data = subsCache.get(key);
  if (!data) {
    prog.set("Đang lấy phụ đề...");
    const res = await fetch("/api/subtitles?" + new URLSearchParams({ url: pageUrl }));
    let body = {};
    try { body = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Không lấy được phụ đề");
    data = body;
    subsCache.set(key, data);
  }
  if (!data.source || !data.source.cues.length) throw new Error("Video này không có phụ đề.");
  if (choice === "src") return { cues: data.source.cues, lang: data.source.lang };
  if ((data.source.lang || "").split("-")[0] === "vi") return { cues: data.source.cues, lang: "vi" };
  if (data.vi) return { cues: data.vi.cues, lang: "vi" };
  if (!data.viMachine) {
    const cues = data.source.cues.slice(0, SUB_TRANSLATE_MAX);
    const out = [];
    for (let i = 0; i < cues.length; i += 30) {
      prog.set(`Đang dịch phụ đề: ${i}/${cues.length} dòng`, (i / cues.length) * 100);
      const batch = cues.slice(i, i + 30);
      const tr = await translateTexts(batch.map((c) => c[2]));
      batch.forEach((c, j) => out.push([c[0], c[1], tr[j] && !tr[j].error && tr[j].text ? tr[j].text : c[2]]));
    }
    data.viMachine = { lang: "vi", kind: "machine", cues: out, truncated: data.source.cues.length > SUB_TRANSLATE_MAX };
  }
  return { cues: data.viMachine.cues, lang: "vi" };
}

$("e-sub-load").addEventListener("click", async () => {
  const choice = $("e-sub-src").value;
  setEditError("");
  if (choice === "none") {
    ed.cues = [];
    ed.sel = -1;
    renderCues();
    updateOverlay();
    return;
  }
  const prog = mainProgress.start("Đang lấy phụ đề...");
  try {
    const got = await fetchEditCues(choice, prog);
    ed.cues = got.cues.map((c) => [c[0], c[1], c[2]]);   // bản sao để sửa mà không đổi bản gốc đã lưu
    while (edCueHist.pop()) { /* bản mới: bỏ lịch sử hoàn tác của bản cũ */ }
    $("e-ct-undo").disabled = true;
    ed.cueLang = got.lang;
    ed.sel = -1;
    if (ed.source === "subs" && !ed.duration) afterSourceChange(Math.max(...ed.cues.map((c) => c[0] + c[1])));
    else renderCues();
    updateOverlay();
    $("e-sub-info").textContent = `Đã nạp ${ed.cues.length} dòng. Bấm vào khối vàng trên timeline để sửa.`;
    prog.end("Đã lấy phụ đề");
  } catch (e) {
    prog.fail();
    setEditError(e.message);
  }
});

/* --- Logo --- */
function applyLogoStyle() {
  const el = $("pv-logo");
  if (!ed.logo) { el.style.display = "none"; return; }
  el.style.display = "block";
  el.style.setProperty("--fx", ed.logo.fx);
  el.style.setProperty("--fy", ed.logo.fy);
  el.style.setProperty("--lsize", $("e-logo-size").value);
  el.style.setProperty("--lop", Number($("e-logo-op").value) / 100);
  $("e-logo-opts").style.display = "block";
}

// Logo mặc định lưu ở server (data/logo); vị trí, cỡ, độ đậm nhớ ở localStorage
const LOGO_PREFS_KEY = "clipnest-logo";
function loadLogoPrefs() {
  try { return JSON.parse(localStorage.getItem(LOGO_PREFS_KEY)) || {}; } catch { return {}; }
}
function saveLogoPrefs() {
  if (!ed.logo) return;
  try {
    localStorage.setItem(LOGO_PREFS_KEY, JSON.stringify({
      fx: ed.logo.fx, fy: ed.logo.fy, size: Number($("e-logo-size").value), op: Number($("e-logo-op").value),
    }));
  } catch {}
}

// Đăng ký logo đã lưu làm nguồn cho tác vụ (mã tải lên hết hạn sau vài giờ nên đăng ký lại khi cần)
async function registerSavedLogo() {
  const res = await fetch("/api/edit/logo/use", { method: "POST" });
  const data = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không dùng được logo đã lưu");
  return data.id;
}

function showSavedLogo(on) {
  $("e-logo-saved").hidden = !on;
  $("e-logo-forget").hidden = !on;
}

async function useSavedLogo() {
  const prefs = loadLogoPrefs();
  const id = await registerSavedLogo();
  ed.logo = { id, saved: true, fx: prefs.fx ?? 0.95, fy: prefs.fy ?? 0.06 };
  if (prefs.size) { $("e-logo-size").value = prefs.size; $("e-logo-size-l").textContent = prefs.size + "%"; }
  if (prefs.op) { $("e-logo-op").value = prefs.op; $("e-logo-op-l").textContent = prefs.op + "%"; }
  $("pv-logo").src = `/api/edit/logo/file?t=${Date.now()}`;
  showSavedLogo(true);
  applyLogoStyle();
}

// Vào tab Chỉnh sửa: có logo đã lưu mà video này chưa có logo (và chưa bị bỏ) thì tự thêm
async function autoLoadLogo() {
  try {
    const st = await (await fetch("/api/edit/logo")).json();
    showSavedLogo(!!st.exists);
    if (st.exists && !ed.logo && !ed.logoOff) await useSavedLogo();
  } catch {}
}

$("e-logo-file").addEventListener("change", async () => {
  const file = $("e-logo-file").files[0];
  setEditError("");
  if (!file) return;
  try {
    const res = await fetch(`/api/edit/logo?name=${encodeURIComponent(file.name)}`, { method: "POST", body: file });
    const data = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không lưu được logo");
    ed.logoOff = false;
    ed.logo = null;
    await useSavedLogo();
    saveLogoPrefs();
    toast("Đã lưu logo, lần sau sẽ tự dùng lại");
  } catch (e) {
    setEditError(e.message);
  }
  $("e-logo-file").value = "";
});
$("e-logo-clear").addEventListener("click", () => {
  ed.logo = null;
  ed.logoOff = true;                 // video này không dùng logo; logo đã lưu vẫn còn
  $("pv-logo").removeAttribute("src");
  $("e-logo-opts").style.display = "none";
  applyLogoStyle();
});
$("e-logo-forget").addEventListener("click", async () => {
  try { await fetch("/api/edit/logo", { method: "DELETE" }); } catch {}
  ed.logo = null;
  ed.logoOff = false;
  $("pv-logo").removeAttribute("src");
  $("e-logo-opts").style.display = "none";
  showSavedLogo(false);
  applyLogoStyle();
  toast("Đã xoá logo đã lưu");
});
$("e-logo-size").addEventListener("input", () => { $("e-logo-size-l").textContent = $("e-logo-size").value + "%"; applyLogoStyle(); saveLogoPrefs(); });
$("e-logo-op").addEventListener("input", () => { $("e-logo-op-l").textContent = $("e-logo-op").value + "%"; applyLogoStyle(); saveLogoPrefs(); });

// Kéo logo trên khung xem trước: vị trí lưu dạng tỉ lệ 0..1 trên phần còn trống, khớp với ffmpeg
$("pv-logo").addEventListener("pointerdown", (e) => {
  if (!ed.logo) return;
  e.preventDefault();
  const el = e.currentTarget;
  try { el.setPointerCapture(e.pointerId); } catch {}
  const wrap = $("pv-wrap").getBoundingClientRect();
  const move = (ev) => {
    const lw = el.offsetWidth, lh = el.offsetHeight;
    ed.logo.fx = clampN((ev.clientX - wrap.left - lw / 2) / Math.max(1, wrap.width - lw), 0, 1);
    ed.logo.fy = clampN((ev.clientY - wrap.top - lh / 2) / Math.max(1, wrap.height - lh), 0, 1);
    applyLogoStyle();
  };
  const up = () => { el.removeEventListener("pointermove", move); el.removeEventListener("pointerup", up); saveLogoPrefs(); };
  el.addEventListener("pointermove", move);
  el.addEventListener("pointerup", up);
});

/* --- Watermark chữ: server vẽ chữ thành ảnh (cùng bản vẽ khi xuất), xem trước bằng ảnh đó và kéo thả như logo --- */
const WM_PREFS_KEY = "clipnest-wm";
const wm = { fx: 0.04, fy: 0.95, url: null, timer: null, seq: 0 };

function wmFields() {
  return {
    text: $("e-wm-text").value.trim().slice(0, 80),
    font: $("e-wm-font").value || "Arial",
    color: $("e-wm-color").value,
    outline_color: $("e-wm-outline").value,
    outline: 2,
    bold: $("e-wm-bold").checked,
  };
}

function wmSavePrefs() {
  try {
    localStorage.setItem(WM_PREFS_KEY, JSON.stringify({ ...wmFields(), fx: wm.fx, fy: wm.fy, size: Number($("e-wm-size").value), op: Number($("e-wm-op").value) }));
  } catch {}
}

function wmApplyStyle() {
  const el = $("pv-wm");
  const has = !!$("e-wm-text").value.trim() && !!wm.url;
  $("e-wm-opts").hidden = !$("e-wm-text").value.trim();
  el.style.display = has ? "block" : "none";
  if (!has) return;
  el.style.setProperty("--fx", wm.fx);
  el.style.setProperty("--fy", wm.fy);
  el.style.setProperty("--lsize", $("e-wm-size").value);
  el.style.setProperty("--lop", Number($("e-wm-op").value) / 100);
}

function wmRefresh() {
  clearTimeout(wm.timer);
  wmApplyStyle();
  wm.timer = setTimeout(async () => {
    const f = wmFields();
    if (!f.text) { wm.url = null; $("pv-wm").removeAttribute("src"); return wmApplyStyle(); }
    const seq = ++wm.seq;
    try {
      const res = await fetch("/api/edit/watermark/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(f) });
      if (!res.ok) throw new Error();
      const url = URL.createObjectURL(await res.blob());
      if (seq !== wm.seq) return URL.revokeObjectURL(url);   // đã có bản mới hơn
      if (wm.url) URL.revokeObjectURL(wm.url);
      wm.url = url;
      $("pv-wm").src = url;
    } catch {
      wm.url = null;
      $("pv-wm").removeAttribute("src");
    }
    wmApplyStyle();
  }, 250);
}

function wmInit() {
  const sel = $("e-wm-font");
  for (const f of ((edStatus && edStatus.burn_fonts && edStatus.burn_fonts.length) ? edStatus.burn_fonts : SUB_FONTS)) {
    const o = document.createElement("option");
    o.value = f;
    o.textContent = f;
    sel.appendChild(o);
  }
  let p = {};
  try { p = JSON.parse(localStorage.getItem(WM_PREFS_KEY)) || {}; } catch {}
  if (typeof p.text === "string") $("e-wm-text").value = p.text.slice(0, 80);
  if (SUB_FONTS.includes(p.font)) sel.value = p.font;
  if (/^#[0-9a-fA-F]{6}$/.test(p.color)) $("e-wm-color").value = p.color;
  if (/^#[0-9a-fA-F]{6}$/.test(p.outline_color)) $("e-wm-outline").value = p.outline_color;
  if (typeof p.bold === "boolean") $("e-wm-bold").checked = p.bold;
  if (Number.isFinite(p.size)) $("e-wm-size").value = clampN(p.size, 8, 70);
  if (Number.isFinite(p.op)) $("e-wm-op").value = clampN(p.op, 10, 100);
  if (Number.isFinite(p.fx)) wm.fx = clampN(p.fx, 0, 1);
  if (Number.isFinite(p.fy)) wm.fy = clampN(p.fy, 0, 1);
  $("e-wm-size-l").textContent = $("e-wm-size").value + "%";
  $("e-wm-op-l").textContent = $("e-wm-op").value + "%";
  wmRefresh();
}

for (const id of ["e-wm-text", "e-wm-font", "e-wm-color", "e-wm-outline", "e-wm-bold"]) {
  $(id).addEventListener("input", () => { wmSavePrefs(); wmRefresh(); });
}
$("e-wm-size").addEventListener("input", () => { $("e-wm-size-l").textContent = $("e-wm-size").value + "%"; wmSavePrefs(); wmApplyStyle(); });
$("e-wm-op").addEventListener("input", () => { $("e-wm-op-l").textContent = $("e-wm-op").value + "%"; wmSavePrefs(); wmApplyStyle(); });
$("pv-wm").addEventListener("pointerdown", (e) => {
  e.preventDefault();
  const el = e.currentTarget;
  try { el.setPointerCapture(e.pointerId); } catch {}
  const wrap = $("pv-wrap").getBoundingClientRect();
  const move = (ev) => {
    const lw = el.offsetWidth, lh = el.offsetHeight;
    wm.fx = clampN((ev.clientX - wrap.left - lw / 2) / Math.max(1, wrap.width - lw), 0, 1);
    wm.fy = clampN((ev.clientY - wrap.top - lh / 2) / Math.max(1, wrap.height - lh), 0, 1);
    wmApplyStyle();
  };
  const up = () => { el.removeEventListener("pointermove", move); el.removeEventListener("pointerup", up); wmSavePrefs(); };
  el.addEventListener("pointermove", move);
  el.addEventListener("pointerup", up);
});
wmInit();

/* --- Che chữ gốc --- */
const REGION_MODES = { blur: "Làm mờ", box: "Che đen", delogo: "Xoá logo" };
const REGION_MAX = 6;

function renderRegions() {
  const layer = $("pv-regions");
  layer.textContent = "";
  const list = $("e-reg-list");
  list.textContent = "";
  ed.regions.forEach((r, i) => {
    const box = document.createElement("div");
    box.className = `pv-region m-${r.mode}`;
    box.style.setProperty("--rx", r.x);
    box.style.setProperty("--ry", r.y);
    box.style.setProperty("--rw", r.w);
    box.style.setProperty("--rh", r.h);
    box.addEventListener("pointerdown", (e) => dragRegion(e, r, "move"));
    const tag = document.createElement("span");
    tag.className = "pv-region-tag";
    tag.textContent = String(i + 1);
    const handle = document.createElement("i");
    handle.className = "pv-handle";
    handle.addEventListener("pointerdown", (e) => dragRegion(e, r, "size"));
    box.append(tag, handle);
    layer.appendChild(box);

    const row = document.createElement("div");
    row.className = "e-reg";
    const lab = document.createElement("b");
    lab.textContent = r.label ? `Vùng ${i + 1} · ${r.label}` : `Vùng ${i + 1}`;
    const sel = document.createElement("select");
    sel.setAttribute("aria-label", `Cách che vùng ${i + 1}`);
    for (const [v, t] of Object.entries(REGION_MODES)) {
      const o = document.createElement("option");
      o.value = v;
      o.textContent = t;
      sel.appendChild(o);
    }
    sel.value = r.mode;
    sel.addEventListener("change", () => { r.mode = sel.value; renderRegions(); });
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn secondary small";
    del.title = `Bỏ vùng ${i + 1}`;
    del.setAttribute("aria-label", del.title);
    const NS = "http://www.w3.org/2000/svg";
    const ico = document.createElementNS(NS, "svg");
    ico.setAttribute("class", "ico");
    ico.setAttribute("viewBox", "0 0 24 24");
    ico.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(NS, "use");
    use.setAttribute("href", "img/icons.svg?v=4#ui-x");
    ico.appendChild(use);
    del.appendChild(ico);
    del.addEventListener("click", () => { ed.regions.splice(i, 1); renderRegions(); });
    row.append(lab, sel, del);
    list.appendChild(row);

    // Đoạn áp dụng (giây của video nguồn); để trống "đến" = đến hết
    const span = document.createElement("div");
    span.className = "e-reg e-reg-time";
    const mk = (key, label, ph) => {
      const wrapL = document.createElement("label");
      wrapL.textContent = label;
      const inp = document.createElement("input");
      inp.type = "number";
      inp.className = "text-input";
      inp.min = "0";
      inp.step = "0.1";
      inp.placeholder = ph;
      inp.value = r[key] == null || (key === "start" && !r.start) ? "" : r[key];
      inp.addEventListener("input", () => {
        r[key] = inp.value === "" ? (key === "start" ? 0 : null) : Math.max(0, Number(inp.value));
        updateOverlay();
      });
      const here = document.createElement("button");
      here.type = "button";
      here.className = "btn secondary small";
      here.textContent = "Tại đây";
      here.title = "Lấy vị trí đang xem";
      here.addEventListener("click", () => {
        r[key] = Math.round(ed.t * 10) / 10;
        inp.value = r[key];
        updateOverlay();
      });
      wrapL.append(inp, here);
      return wrapL;
    };
    span.append(mk("start", "Từ (giây)", "đầu"), mk("end", "Đến (giây)", "hết"));
    list.appendChild(span);
  });
  $("e-reg-note").textContent = ed.regions.some((r) => r.mode === "delogo")
    ? "Chế độ Xoá logo hợp với logo nhỏ ở góc; chữ lớn hoặc dài nên dùng làm mờ hoặc che đen."
    : "";
  for (const id of ["e-reg-auto", "e-reg-sub", "e-reg-logo"]) $(id).disabled = ed.regions.length >= REGION_MAX;
  updateOverlay();
}

// Đoán vùng chữ/logo từ khung hình mẫu; chỉ là gợi ý, người dùng kéo chỉnh lại
$("e-reg-auto").addEventListener("click", async () => {
  setEditError("");
  const a = lastAnalysis;
  let video = null;
  if (ed.source === "analysis" && a) video = { kind: "token", ref: a.split ? a.split.video.proxy_url : a.proxy_url };
  else if (ed.source === "upload" && ed.upload) video = { kind: "upload", ref: ed.upload.id };
  if (!video || !video.ref) return setEditError("Hãy chọn nguồn video trước.");
  const btn = $("e-reg-auto");
  btn.disabled = true;
  const prog = mainProgress.start("Đang nhận diện chữ và logo...");
  try {
    const res = await fetch("/api/edit/detect-regions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ video }) });
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không đọc được video");
    const found = (data.regions || []).slice(0, REGION_MAX - ed.regions.length);
    for (const r of found) ed.regions.push({ x: r.x, y: r.y, w: r.w, h: r.h, mode: r.mode, label: r.label, start: 0, end: null });
    renderRegions();
    $("e-reg-note").textContent = found.length
      ? `Đã thêm ${found.length} vùng gợi ý. Đây chỉ là đoán từ khung hình mẫu, hãy kéo chỉnh cho khớp rồi xem trước.`
      : "Không thấy phụ đề cứng hay logo rõ ràng. Bạn có thể thêm vùng thủ công.";
    prog.end("Nhận diện xong");
  } catch (e) {
    prog.fail();
    setEditError(e.message);
  } finally {
    btn.disabled = ed.regions.length >= REGION_MAX;
  }
});

function addRegion(preset) {
  if (ed.regions.length >= REGION_MAX) return;
  ed.regions.push(preset);
  renderRegions();
}
$("e-reg-sub").addEventListener("click", () => addRegion({ x: 0.05, y: 0.78, w: 0.9, h: 0.15, mode: "blur", start: 0, end: null }));
$("e-reg-logo").addEventListener("click", () => addRegion({ x: 0.78, y: 0.04, w: 0.18, h: 0.1, mode: "delogo", start: 0, end: null }));

// Kéo khung để dời, kéo góc dưới phải để đổi cỡ; toạ độ là tỉ lệ trên khung xem trước
function dragRegion(e, r, how) {
  e.preventDefault();
  e.stopPropagation();
  const el = e.currentTarget.closest(".pv-region") || e.currentTarget;
  const target = e.currentTarget;
  try { target.setPointerCapture(e.pointerId); } catch {}
  const wrap = $("pv-wrap").getBoundingClientRect();
  const x0 = e.clientX, y0 = e.clientY, r0 = { ...r };
  const MIN = 0.03;
  const move = (ev) => {
    const dx = (ev.clientX - x0) / Math.max(1, wrap.width);
    const dy = (ev.clientY - y0) / Math.max(1, wrap.height);
    if (how === "move") {
      r.x = clampN(r0.x + dx, 0, 1 - r.w);
      r.y = clampN(r0.y + dy, 0, 1 - r.h);
    } else {
      r.w = clampN(r0.w + dx, MIN, 1 - r.x);
      r.h = clampN(r0.h + dy, MIN, 1 - r.y);
    }
    el.style.setProperty("--rx", r.x);
    el.style.setProperty("--ry", r.y);
    el.style.setProperty("--rw", r.w);
    el.style.setProperty("--rh", r.h);
  };
  const up = () => { target.removeEventListener("pointermove", move); target.removeEventListener("pointerup", up); };
  target.addEventListener("pointermove", move);
  target.addEventListener("pointerup", up);
}

/* --- Form chung --- */
function refreshEditForm() {
  const a = lastAnalysis;
  const yt = ed.source === "analysis" && a && a.platform === "YouTube";
  const canStt = (ed.source === "analysis" || ed.source === "upload") && sttReady(dub.status);
  for (const o of $("e-sub-src").options) {
    if (o.value === "vi" || o.value === "src") o.disabled = !yt;
    if (o.value === "stt") o.disabled = !canStt;
  }
  if (!yt && ["vi", "src"].includes($("e-sub-src").value)) $("e-sub-src").value = ed.source === "subs" ? "file" : "none";
  if (!canStt && $("e-sub-src").value === "stt") $("e-sub-src").value = ed.source === "subs" ? "file" : "none";
  const choice = $("e-sub-src").value;
  $("e-sub-file").style.display = choice === "file" ? "block" : "none";
  $("e-sub-load").style.display = choice === "none" ? "none" : "";
  const audioOnly = $("e-output").value !== "mp4" || ed.source === "subs";
  for (const r of document.querySelectorAll('input[name="e-submode"]')) {
    r.disabled = r.value !== "file" && (audioOnly || (r.value === "burn" && !(edStatus && edStatus.burn)));
  }
  if (document.querySelector('input[name="e-submode"]:checked')?.disabled) {
    document.querySelector('input[name="e-submode"][value="file"]').checked = true;
  }
  $("e-burn-note").textContent = edStatus && !edStatus.burn && ed.cues.length
    ? "Phụ đề cứng cần ffmpeg có libass; ffmpeg trên máy bạn chưa có nên chỉ dùng phụ đề mềm hoặc xuất file .srt riêng."
    : "";
  $("e-output").parentElement.style.display = ed.source === "subs" ? "none" : "";
  $("e-precise").parentElement.style.display = ed.source === "subs" ? "none" : "";
}
for (const id of ["e-output", "e-sub-src"]) $(id).addEventListener("change", refreshEditForm);

async function initEditTab() {
  await loadEditStatus();
  if (!dub.status) await loadDubStatus();
  $("e-off").style.display = edStatus.enabled ? "none" : "block";
  $("e-form").style.display = edStatus.enabled ? "" : "none";
  if (!edStatus.enabled) return;
  if (!ed.source) {
    if (lastAnalysis) useAnalysisSource();
    else $("pv-empty").textContent = "Chọn nguồn ở phía trên: video vừa lấy thông tin, tải file lên, hoặc chỉ phụ đề.";
  }
  renderTimeline();
  refreshEditForm();
  autoLoadLogo();
}

/* --- Xuất --- */
function setEditBusy(busy) {
  ed.busy = busy;
  $("e-run").disabled = busy;
  $("e-cancel").style.display = busy ? "" : "none";
}

async function runEdit() {
  setEditError("");
  $("e-result").style.display = "none";
  const a = lastAnalysis;
  const subsOnly = ed.source === "subs";
  if (!ed.source) return setEditError("Hãy chọn nguồn trước.");
  edPause();
  const prog = exportProgress.start("Đang chuẩn bị...");
  $("e-pbar").scrollIntoView({ block: "nearest", behavior: "smooth" });
  setEditBusy(true);
  ed.cancelled = false;
  try {
    const body = {
      name: $("e-name").value.trim() || "video",
      start: ed.start,
      end: ed.end >= ed.duration - 0.05 ? null : ed.end,
      duration: ed.duration || null,
      output: subsOnly ? "srt" : $("e-output").value,
      precise: $("e-precise").checked,
      mute: ed.mute,
    };
    if (ed.mute && body.output !== "mp4" && !subsOnly) throw new Error("Đang bỏ âm thanh nên không thể xuất mp3/m4a. Hãy bật lại âm thanh hoặc xuất mp4.");
    if (ed.source === "analysis") {
      if (a.split) {
        body.video = { kind: "token", ref: a.split.video.proxy_url };
        body.audio = { kind: "token", ref: ed.altAudio || a.split.audio.proxy_url };
      } else {
        body.video = { kind: "token", ref: a.proxy_url };
        if (ed.altAudio) body.audio = { kind: "token", ref: ed.altAudio };
      }
    } else if (ed.source === "upload") {
      body.video = { kind: "upload", ref: ed.upload.id };
    }
    if (ed.cues.length) {
      body.subtitles = { mode: subsOnly ? "file" : eSubMode(), lang: ed.cueLang, facebook_name: settings.fbSrt, cues: ed.cues };
      if (body.subtitles.mode === "burn") body.subtitles.style = subStyleBody();
    }
    else if ($("e-sub-src").value !== "none" || subsOnly) throw new Error("Chưa có phụ đề: hãy bấm \"Lấy phụ đề\" trước.");
    if (ed.logo && body.output === "mp4" && !subsOnly) {
      if (ed.logo.saved) ed.logo.id = await registerSavedLogo();
      body.logo = {
        source: { kind: "upload", ref: ed.logo.id },
        x: ed.logo.fx,
        y: ed.logo.fy,
        size: Number($("e-logo-size").value),
        opacity: Number($("e-logo-op").value) / 100,
      };
    }
    const wmf = wmFields();
    if (wmf.text && body.output === "mp4" && !subsOnly) {
      body.watermark = { ...wmf, x: wm.fx, y: wm.fy, size: Number($("e-wm-size").value), opacity: Number($("e-wm-op").value) / 100 };
    }
    if (ed.regions.length && body.output === "mp4" && !subsOnly) {
      body.regions = ed.regions.map((r) => ({ x: +r.x.toFixed(4), y: +r.y.toFixed(4), w: +r.w.toFixed(4), h: +r.h.toFixed(4), mode: r.mode, start: r.start || 0, end: r.end }));
    }
    prog.set("Đang xử lý bằng ffmpeg...");
    const res = await fetch("/api/edit/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    let job = {};
    try { job = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không tạo được tác vụ");
    ed.jobId = job.id;

    for (;;) {
      await new Promise((r) => setTimeout(r, 700));
      const st = await (await fetch(`/api/edit/jobs/${job.id}`)).json();
      if (st.status === "error") throw new Error(ed.cancelled ? "Đã huỷ" : st.error || "Xử lý lỗi");
      if (st.status === "done") {
        showEditResult(st);
        prog.end("Xử lý xong");
        return;
      }
      const pct = st.status === "running" && st.percent > 0 ? st.percent : null;
      prog.set(st.status === "queued" ? "Đang chờ đến lượt..." : `Đang xử lý bằng ffmpeg... ${pct != null ? Math.round(pct) + "%" : ""}`, pct);
    }
  } catch (e) {
    prog.fail();
    setEditError(e.message);
  } finally {
    setEditBusy(false);
    ed.jobId = null;
  }
}
$("e-run").addEventListener("click", runEdit);
$("e-cancel").addEventListener("click", () => {
  ed.cancelled = true;
  if (ed.jobId) fetch(`/api/edit/jobs/${ed.jobId}`, { method: "DELETE" }).catch(() => {});
});

function showEditResult(st) {
  $("e-result").style.display = "block";
  if (ed.onEdited) ed.onEdited(st);
  // Đang chỉnh sửa trong trang Quy trình và bản xuất đã hiện ở Xem trước/Tải xuống thì không lặp lại khung "Hoàn tất"
  $("e-result").classList.toggle("covered", !!(ed.isCovered && ed.isCovered(st)));
  const dl = $("e-dl");
  dl.href = `/api/edit/jobs/${st.id}/file`;
  dl.textContent = `Tải ${st.name}`;
  dl.setAttribute("download", st.name);
  const srt = $("e-dl-srt");
  srt.style.display = st.srt_name ? "" : "none";
  if (st.srt_name) {
    srt.href = `/api/edit/jobs/${st.id}/subtitles`;
    srt.textContent = `Tải ${st.srt_name}`;
    srt.setAttribute("download", st.srt_name);
  }
  $("e-result-info").textContent = st.size ? `Dung lượng ${(st.size / 1048576).toFixed(st.size > 10485760 ? 0 : 1)} MB. File được giữ trong 1 giờ.` : "";
}
