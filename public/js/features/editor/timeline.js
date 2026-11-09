// Trình chỉnh sửa: thước thời gian, vùng cắt, phụ đề trên timeline, kéo thả và phím tắt.
function updateOverlay() {
  $("pv-time").textContent = `${edTime(ed.t)} / ${edTime(ed.duration)}`;
  const cue = ed.cues.find(([s, d]) => ed.t >= s && ed.t < s + d);
  $("pv-sub").textContent = cue ? cue[2] : "";
  if (typeof edSyncSubPreview === "function") edSyncSubPreview();     // phụ đề cứng: kiểu in lên hình / chữ mẫu khi chưa có dòng
  // Vùng che chỉ hiện đậm khi con trỏ nằm trong đoạn áp dụng của nó; vùng theo vật thể thì khung đi theo vật thể (regionBoxAt) và tắt khi hết dấu vết
  [...$("pv-regions").children].forEach((el, i) => {
    const r = ed.regions[i];
    if (!r) return;
    let off = ed.t < r.start || (r.end != null && ed.t >= r.end);
    if (r.track && r.track.length) {
      const b = off ? null : regionBoxAt(r, ed.t);
      if (b) {
        el.style.setProperty("--rx", b.x);
        el.style.setProperty("--ry", b.y);
        el.style.setProperty("--rw", b.w);
        el.style.setProperty("--rh", b.h);
      } else {
        off = true;
      }
    }
    el.classList.toggle("off", off);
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
  const info = ed.source === "analysis" ? (lastAnalysis?.title || "Video") : ed.source === "library" ? (ed.libItem?.title || "Video trong Kho") : ed.upload ? ed.upload.name : "Phụ đề";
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

