// Trình chỉnh sửa: công cụ sửa phụ đề (thay thế, dời giờ, chuẩn hoá, tách/gộp, thêm/xoá, hoàn tác).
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

