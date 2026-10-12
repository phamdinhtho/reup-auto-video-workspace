// Trình chỉnh sửa: che vùng cố định (renderRegions, addRegion, dragRegion).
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

