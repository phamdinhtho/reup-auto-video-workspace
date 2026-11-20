// Trình chỉnh sửa: che vùng cố định và vùng theo vật thể (renderRegions, addRegion, dragRegion, trackRegion).
/* --- Che chữ gốc --- */
// "blur" giữ tên cũ trong dữ liệu nhưng từ 20/11/2026 xoá bằng delogo (vùng rộng làm mịn thêm), không còn làm mờ
const REGION_MODES = { blur: "Xoá chữ", box: "Che đen", delogo: "Xoá logo", inpaint: "Tái tạo (inpaint)" };
const REGION_MAX = 6;
const REGION_TRACK_MARGIN = 0.06;     // khớp LE_THEO_DOI ở backend/dung_video/services/che_vung_dong.py: vùng theo vật thể được nới mỗi cạnh chừng này khi xuất
const REGION_TRACK_GRACE = 0.07;      // khớp DT_PHAN_CUNG ở che_vung_dong.py: còn hiệu lực chừng này giây sau điểm theo dõi cuối

// Vị trí {x, y, w, h} (0..1) của vùng tại giây `t` của video nguồn, đúng như khi xuất; null nếu vùng theo vật thể đã hết dấu vết. Vùng không theo vật thể: khung cố định.
function regionBoxAt(r, t) {
  const k = r.track;
  if (!k || !k.length) return { x: r.x, y: r.y, w: r.w, h: r.h };
  if (t < k[0][0] - 1e-6 || t > k[k.length - 1][0] + REGION_TRACK_GRACE) return null;
  let lo = 0, hi = k.length - 1;
  while (hi - lo > 1) {   // tìm đoạn [lo, hi] chứa t (điểm theo dõi đã sắp theo thời gian)
    const mid = (lo + hi) >> 1;
    if (k[mid][0] <= t) lo = mid; else hi = mid;
  }
  const a = k[lo], b = k[hi];
  const f = b[0] > a[0] ? Math.min(1, Math.max(0, (t - a[0]) / (b[0] - a[0]))) : 0;
  const mix = (n) => a[n] + (b[n] - a[n]) * f;
  const w = mix(3), h = mix(4);
  return { x: mix(1) - w * REGION_TRACK_MARGIN, y: mix(2) - h * REGION_TRACK_MARGIN, w: w * (1 + 2 * REGION_TRACK_MARGIN), h: h * (1 + 2 * REGION_TRACK_MARGIN) };
}

// Nguồn video gửi cho server (cùng cách xuất video chọn nguồn); null khi chưa chọn
function edVideoRef() {
  const a = lastAnalysis;
  if (ed.source === "analysis" && a) {
    const ref = a.split ? a.split.video.proxy_url : a.proxy_url;
    return ref ? { kind: "token", ref } : null;
  }
  if (ed.source === "upload" && ed.upload) return { kind: "upload", ref: ed.upload.id };
  if (ed.source === "library" && ed.libItem) return { kind: "library", ref: ed.libItem.id };
  return null;
}

function renderRegions() {
  const layer = $("pv-regions");
  layer.textContent = "";
  const list = $("e-reg-list");
  list.textContent = "";
  ed.regions.forEach((r, i) => {
    const box = document.createElement("div");
    const tracked = !!(r.track && r.track.length);
    box.className = `pv-region m-${r.mode}${tracked ? " tracked" : ""}`;
    box.style.setProperty("--rx", r.x);
    box.style.setProperty("--ry", r.y);
    box.style.setProperty("--rw", r.w);
    box.style.setProperty("--rh", r.h);
    const tag = document.createElement("span");
    tag.className = "pv-region-tag";
    tag.textContent = String(i + 1);
    box.appendChild(tag);
    if (!tracked) {   // vùng đã gắn với vật thể thì khung do bộ theo dõi quyết định: không kéo tay (muốn kéo thì "Bỏ theo dõi")
      box.addEventListener("pointerdown", (e) => dragRegion(e, r, "move"));
      const handle = document.createElement("i");
      handle.className = "pv-handle";
      handle.addEventListener("pointerdown", (e) => dragRegion(e, r, "size"));
      box.appendChild(handle);
    }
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
    list.appendChild(trackRow(r));
  });
  if ($("e-reg-note").dataset.keep) {
    delete $("e-reg-note").dataset.keep;   // lời nhắn do thao tác theo dõi vừa đặt (setRegNote): giữ qua đúng lần dựng lại này
  } else {
    $("e-reg-note").textContent = ed.regions.some((r) => r.mode === "inpaint")
      ? "Tái tạo (inpaint) dựng lại vùng từ nền xung quanh, xử lý từng khung hình nên xuất lâu hơn; hợp với vùng nhỏ trên nền đơn giản."
      : ed.regions.some((r) => r.mode === "delogo")
        ? "Chế độ Xoá logo hợp với logo nhỏ ở góc; chữ lớn hoặc dài nên dùng Xoá chữ (làm mịn thêm phần lấp) hoặc che đen."
        : "";
  }
  for (const id of ["e-reg-auto", "e-reg-sub", "e-reg-logo", "e-reg-obj"]) $(id).disabled = ed.regions.length >= REGION_MAX;
  edSyncSaveRow();
  updateOverlay();
}

/* --- Lưu vùng theo vật thể cho từng video trong Kho (param riêng, dùng cho chỉnh sửa tự động của quy trình) --- */
const edTracked = () => ed.regions.filter((r) => r.track && r.track.length);
const edRegionKey = (r) => JSON.stringify([r.track[0], r.track[r.track.length - 1], r.mode]);   // nhận ra cùng một vùng khi nạp lại từ nhiều nguồn (lần xuất trước và bản đã lưu)

function edSyncSaveRow() {
  const lib = ed.source === "library" && ed.libItem;
  $("e-reg-saverow").hidden = !lib;
  $("e-reg-save").disabled = !edTracked().length || !!ed.savingTrack;
  $("e-reg-unsave").hidden = !(lib && ed.savedTrack > 0);
  $("e-reg-unsave").disabled = !!ed.savingTrack;
  $("e-reg-saved").textContent = lib && ed.savedTrack > 0
    ? `Video này đang lưu ${ed.savedTrack} vùng theo vật thể: chỉnh sửa tự động của quy trình (bật mục "Chỉnh sửa tự động") sẽ che chúng khi chạy video này.`
    : "";
}

async function edSaveTrackRegions(regions) {
  if (ed.source !== "library" || !ed.libItem || ed.savingTrack) return;
  ed.savingTrack = true;
  edSyncSaveRow();
  const item = ed.libItem;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(item.id)}/track-regions`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ regions: regions.map((r) => ({ x: r.x, y: r.y, w: r.w, h: r.h, mode: r.mode, start: r.start || 0, end: r.end, track: r.track })) }),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được vùng che");
    ed.savedTrack = d.count || 0;
    item.track_regions = ed.savedTrack;
    setRegNote(ed.savedTrack ? `Đã lưu ${ed.savedTrack} vùng cho video này.` : "Đã xoá các vùng đã lưu của video này.");
  } catch (e) {
    setEditError(e.message);
  } finally {
    ed.savingTrack = false;
    if (ed.libItem === item) renderRegions();
  }
}

$("e-reg-save").addEventListener("click", () => {
  setEditError("");
  const r = edTracked();
  if (r.length) edSaveTrackRegions(r);
});
$("e-reg-unsave").addEventListener("click", async () => {
  setEditError("");
  const ok = await confirmDialog("Xoá các vùng che theo vật thể đã lưu cho video này?\nVùng đang hiện trong trình chỉnh sửa vẫn còn cho tới khi bạn bỏ chúng.", { title: "Xoá vùng đã lưu?", ok: "Xoá" });
  if (ok) edSaveTrackRegions([]);
});

// Mở video từ Kho: nạp các vùng đã lưu (bỏ vùng trùng với vùng đã khôi phục từ lần xuất trước)
async function edLoadSavedTrack(item) {
  ed.savedTrack = 0;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(item.id)}/track-regions`);
    const d = await jsonOrEmpty(res);
    if (!res.ok || ed.libItem !== item) return;
    const saved = (d.regions || []).filter((r) => Array.isArray(r.track) && r.track.length);
    ed.savedTrack = saved.length;
    const co = new Set(edTracked().map(edRegionKey));
    let them = 0;
    for (const r of saved) {
      if (ed.regions.length >= REGION_MAX || co.has(edRegionKey(r))) continue;
      ed.regions.push({ x: r.x, y: r.y, w: r.w, h: r.h, mode: r.mode || "blur", label: "đã lưu", start: r.start || 0, end: r.end ?? null, track: r.track });
      them++;
    }
    if (them) setRegNote(`Đã nạp ${them} vùng theo vật thể đã lưu cho video này.`);
  } catch { /* chỉ là tiện ích: không nạp được thì thôi */ }
  renderRegions();
}

function setRegNote(text) {
  $("e-reg-note").textContent = text;
  $("e-reg-note").dataset.keep = "1";   // renderRegions ngay sau đó không được xoá lời nhắn này
}

// Dòng điều khiển theo vật thể của một vùng: chưa theo dõi thì nút Theo dõi; đã theo dõi thì khoảng đã bám, các mốc để kiểm tra và nút Bỏ theo dõi
function trackRow(r) {
  const row = document.createElement("div");
  row.className = "e-reg e-reg-track";
  const btn = (text, title, fn) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn secondary small";
    b.textContent = text;
    b.title = title;
    b.addEventListener("click", () => fn(b));
    return b;
  };
  if (!(r.track && r.track.length)) {
    const running = ed.trackJob && ed.trackJob.region === r;
    row.append(btn(running ? "Huỷ theo dõi" : "Theo dõi vật thể từ đây", running
      ? "Dừng việc đang theo dõi"
      : "Bám theo vật thể đang nằm trong khung này từ lúc đang xem tới khi nó mất, ra khỏi khung hình hoặc video đổi cảnh; vùng che sẽ đi theo nó",
      (b) => (running ? cancelTrack() : trackRegion(r, b))));
    return row;
  }
  const k = r.track;
  const info = document.createElement("span");
  info.className = "hint";
  const bo = r.trackInfo && r.trackInfo.tracker === "mil" ? " · bộ theo dõi dự phòng, kém chính xác" : "";
  info.textContent = `Bám theo vật thể: ${edTime(k[0][0])} đến ${edTime(k[k.length - 1][0])}${bo}`;
  row.appendChild(info);
  const cap = document.createElement("span");
  cap.className = "hint";
  cap.textContent = "Kiểm tra:";
  row.appendChild(cap);
  const t0 = k[0][0], t1 = k[k.length - 1][0];
  for (const [label, f] of [["đầu", 0], ["25%", 0.25], ["50%", 0.5], ["75%", 0.75], ["cuối", 1]]) {
    row.appendChild(btn(label, `Tua tới ${edTime(t0 + (t1 - t0) * f)} để xem khung che có bám đúng vật thể`, () => edSeek(t0 + (t1 - t0) * f)));
  }
  row.appendChild(btn("Bỏ theo dõi", "Trở về vùng cố định ở vị trí ban đầu (kéo tay lại được)", () => {
    r.track = null;
    r.trackInfo = null;
    renderRegions();
  }));
  return row;
}

function cancelTrack() {
  if (!ed.trackJob) return;
  fetch(`/api/edit/jobs/${ed.trackJob.id}`, { method: "DELETE" }).catch(() => {});
}

// Theo dõi vật thể đang nằm trong khung `r` (đã kéo cho khít) từ lúc đang xem; kết quả là các điểm [giây, x, y, w, h] gắn vào vùng
async function trackRegion(r) {
  setEditError("");
  const video = edVideoRef();
  if (!video) return setEditError("Hãy chọn nguồn video trước.");
  if (ed.trackJob) return;
  const t = Math.round(ed.t * 100) / 100;
  if (ed.duration && t >= ed.duration - 0.4) return setEditError("Đang ở cuối video, không còn gì để theo dõi. Hãy tua về lúc vật thể xuất hiện rồi bấm lại.");
  const body = { video, t, x: r.x, y: r.y, w: r.w, h: r.h };
  if (r.end != null && r.end > t + 0.3) body.until = r.end;       // đã đặt điểm dừng thì theo dõi tới đó
  const prog = mainProgress.start("Đang theo dõi vật thể...");
  ed.trackJob = { id: null, region: r };
  renderRegions();
  try {
    const res = await fetch("/api/edit/track", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    let job = {};
    try { job = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không bắt đầu được việc theo dõi");
    ed.trackJob.id = job.id;
    for (;;) {
      await new Promise((ok) => setTimeout(ok, 500));
      const st = await (await fetch(`/api/edit/jobs/${job.id}`)).json();
      if (st.status === "error") throw new Error(st.error === "Đã huỷ" ? "Đã huỷ theo dõi" : st.error || "Theo dõi lỗi");
      if (st.status === "done") {
        applyTrack(r, st.result);
        prog.end("Theo dõi xong");
        return;
      }
      const pct = st.status === "running" && st.percent > 0 ? st.percent : null;
      prog.set(st.status === "queued" ? "Đang chờ đến lượt..." : `Đang theo dõi vật thể... ${pct != null ? Math.round(pct) + "%" : ""}`, pct);
    }
  } catch (e) {
    prog.fail();
    setEditError(e.message);
  } finally {
    ed.trackJob = null;
    if (ed.regions.includes(r)) renderRegions();
  }
}

function applyTrack(r, res) {
  const k = res.keyframes;
  r.track = k;
  r.trackInfo = { tracker: res.tracker, stopped: res.stopped, weak: res.weak };
  r.start = res.start;
  r.end = Math.round((res.end + 0.1) * 100) / 100;
  [, r.x, r.y, r.w, r.h] = k[0];
  const loi = res.warnings || [];
  setRegNote(loi.length ? loi.join(" ") : `Đã bám theo vật thể tới ${edTime(res.end)}. Dùng các nút "Kiểm tra" hoặc tua video để xem khung che có bám đúng vật thể, chỗ nào lệch thì bỏ theo dõi và khoanh lại.`);
  edSeek(res.start);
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
// Vật thể bất kỳ: thêm một khung ở giữa hình, bắt đầu từ lúc đang xem; người dùng kéo cho khít vật thể rồi bấm "Theo dõi vật thể từ đây"
$("e-reg-obj").addEventListener("click", () => {
  if (!edVideoRef()) return setEditError("Hãy chọn nguồn video trước.");
  if (ed.regions.length >= REGION_MAX) return;
  setEditError("");
  const t = Math.round(ed.t * 10) / 10;
  ed.regions.push({ x: 0.38, y: 0.38, w: 0.24, h: 0.24, mode: "blur", label: "vật thể", start: t, end: null });
  setRegNote("Tua video tới lúc vật thể hiện rõ, kéo khung cho vừa khít vật thể (kéo núm vuông ở góc dưới phải để đổi cỡ), rồi bấm \"Theo dõi vật thể từ đây\". Máy bám theo vật thể từ lúc đang xem về sau.");
  renderRegions();
});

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

