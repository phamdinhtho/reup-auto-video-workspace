// Trình chỉnh sửa: watermark chữ (wm*, kéo thả trên khung xem).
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
    o.textContent = subFontText(f);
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

