// Tab Quy trình 1: gắn trình chỉnh sửa vào khung kết quả (wfMountEditor) và bước duyệt phụ đề gốc (wfr*).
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
  wfPipe.sig = "";                                   // server vừa ghi dấu "Đã chỉnh sửa (thủ công)": đọc lại dải công đoạn
  wfPipelineRefresh();
  // offset: số giây đầu đã cắt bỏ, để khớp tiếng/phụ đề khi xem trước; size: [rộng, cao] của bản xuất
  wf.edited = { id: st.id, name: st.name, offset: ed.start || 0, size: st.video ? [st.video.width, st.video.height] : null };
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

