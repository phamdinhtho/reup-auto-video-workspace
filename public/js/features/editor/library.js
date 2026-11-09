// Trình chỉnh sửa: lấy video từ Kho, khung hình xuất theo nền tảng (YouTube / Reels), dấu "đã chỉnh sửa" và
// khôi phục thông số của lần xuất trước. Chỉ dùng ở trang Chỉnh sửa (các phần tử có lớp .ed-page-only bị ẩn ở trang Quy trình).

const ED_FORMAT_NAMES = {
  original: "giữ nguyên khung hình", youtube: "YouTube 16:9", reels: "Reels / Shorts 9:16", square: "vuông 1:1",
};
const ED_FORMAT_SIZES = { youtube: "1920×1080", reels: "1080×1920", square: "1080×1080" };
const edLibUrl = (id, extra = "") => `/api/library/${encodeURIComponent(id)}/file${extra}`;

// Kích thước THẬT của video nguồn [rộng, cao]. Khung xem trước (`pv`) có thể là bản H.264 540p do server dựng cho
// video HEVC/AV1 nên chỉ dùng làm phương án cuối.
function edSourceSize() {
  const o = ed.source === "library" ? ed.libItem : ed.upload;
  if (o && o.width && o.height) return [o.width, o.height];
  return pv.videoWidth && pv.videoHeight ? [pv.videoWidth, pv.videoHeight] : null;
}

/* ----- Khung hình xuất ----- */
function edSyncFormatUi() {
  const fmt = $("e-format").value;
  const mp4 = $("e-output").value === "mp4" && ed.source !== "subs";
  $("ed-platform").classList.toggle("disabled", !mp4);
  $("e-format").disabled = !mp4;
  $("e-fit-wrap").style.display = fmt === "original" ? "none" : "";
  $("e-split").disabled = !mp4;
  const len = Math.max(0, ed.end - ed.start);
  const split = Number($("e-split").value) || 0;
  const notes = [];
  if (!mp4) notes.push("Khung hình và chia phần chỉ áp dụng khi xuất video mp4.");
  else if (split) {
    const n = Math.max(1, Math.ceil((len - 0.05) / split));
    notes.push(n > 1 ? `Đoạn ${Math.round(len)} giây sẽ chia thành ${n} phần (tối đa ${split} giây mỗi phần), kết quả là file zip.` : `Đoạn ngắn hơn ${split} giây nên chỉ ra một phần.`);
    notes.push("Chia phần cần phụ đề cứng hoặc không phụ đề (phụ đề mềm và file .srt riêng không chia theo phần).");
  }
  if (mp4 && fmt !== "original") {
    notes.push(`Xuất ${ED_FORMAT_SIZES[fmt]} (${ED_FORMAT_NAMES[fmt]}).`);
    if (fmt === "reels" && len > 90) notes.push(`Đoạn đang chọn dài ${Math.round(len)} giây, Reels thường nên ngắn hơn 90 giây: bấm "90 giây" để cắt.`);
    notes.push("Phụ đề cứng, logo và chữ watermark được vẽ trên khung đã đổi.");
  }
  $("e-format-note").textContent = notes.join(" ");
  // Độ phân giải sẽ xuất ra (luôn hiện cạnh ô khung hình)
  let res = "";
  const src = edSourceSize();
  if ($("e-output").value !== "mp4") res = "Chỉ âm thanh, không có hình";
  else if (fmt !== "original") {
    const [fw, fh] = ED_FORMAT_SIZES[fmt].split("×").map(Number);
    res = `Xuất ra ${resolutionLabel(fw, fh)}` + resolutionNote([fw, fh], src);
  } else if (src) res = `Xuất ra ${resolutionLabel(src[0], src[1])} (giữ nguyên video gốc)`;
  else res = "Độ phân giải = video gốc";
  $("e-out-res").textContent = res;
  const lib = ed.source === "library";
  $("e-save-lib-wrap").hidden = !lib;
  if (typeof edSyncSaveRow === "function") edSyncSaveRow();      // regions.js nạp sau file này; đổi nguồn thì ẩn/hiện nút lưu vùng theo vật thể
}
$("e-format").addEventListener("change", edSyncFormatUi);
$("e-fit").addEventListener("change", edSyncFormatUi);
$("e-split").addEventListener("change", edSyncFormatUi);
$("e-output").addEventListener("change", edSyncFormatUi);
pv.addEventListener("loadedmetadata", edSyncFormatUi);
edSyncFormatUi();

for (const b of document.querySelectorAll(".e-qlen button")) {
  b.addEventListener("click", () => {
    if (!ed.duration) return;
    const n = Number(b.dataset.len);
    ed.end = n > 0 ? Math.min(ed.duration, ed.start + n) : ed.duration;
    if (ed.t > ed.end) edSeek(ed.end);
    renderRange();
    edSyncFormatUi();
  });
}

/* ----- Dấu "đã chỉnh sửa" ----- */
function edShowEdited(edit) {
  const box = $("ed-edited");
  if (!edit) { box.hidden = true; return; }
  const when = edit.at ? new Date(edit.at).toLocaleString("vi-VN") : "";
  const fmt = ED_FORMAT_NAMES[edit.format] || edit.format || "";
  $("ed-edited-text").textContent =
    `✓ Đã chỉnh sửa${when ? " lúc " + when : ""}${edit.count > 1 ? ` (${edit.count} lần xuất)` : ""} · ${fmt}. Đang hiện lại thông số của lần xuất gần nhất.`;
  const a = $("ed-edited-product");
  a.hidden = !edit.product_id;
  if (edit.product_id) a.href = `library.html?open=${encodeURIComponent(edit.product_id)}`;
  box.hidden = false;
}

async function edFetchEdit(id) {
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(id)}/edit`);
    if (!res.ok) return null;
    return (await res.json()).edit || null;
  } catch { return null; }
}

/* ----- Khôi phục thông số lần xuất trước ----- */
function edApplyParams(p) {
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  ed.start = clamp(Number(p.start) || 0, 0, Math.max(0, ed.duration - 0.2));
  ed.end = p.end != null ? clamp(Number(p.end), ed.start + 0.2, ed.duration || Number(p.end)) : ed.duration;
  setMute(!!p.mute);
  $("e-precise").checked = !!p.precise;
  if (p.output && [...$("e-output").options].some((o) => o.value === p.output)) $("e-output").value = p.output;
  if (p.name) $("e-name").value = p.name;
  $("e-format").value = ["original", "youtube", "reels", "square"].includes(p.format) ? p.format : "original";
  $("e-fit").value = ["blur", "crop", "pad"].includes(p.fit) ? p.fit : "blur";
  $("e-split").value = [...$("e-split").options].some((o) => o.value === String(p.split_seconds || "")) ? String(p.split_seconds || "") : "";

  ed.regions = (p.regions || []).map((r) => ({ x: r.x, y: r.y, w: r.w, h: r.h, mode: r.mode || "blur", start: r.start || 0, end: r.end ?? null,
                                               track: Array.isArray(r.track) && r.track.length ? r.track : null }));
  renderRegions();

  const s = p.subtitles;
  ed.cues = s && Array.isArray(s.cues) ? s.cues.map((c) => [c[0], c[1], c[2]]) : [];
  ed.cueLang = (s && s.lang) || "vi";
  ed.fileCues = ed.cues.length ? ed.cues : null;
  $("e-sub-src").value = ed.cues.length ? "file" : "none";
  const mode = s && ["soft", "burn", "file"].includes(s.mode) ? s.mode : "soft";
  const radio = document.querySelector(`input[name="e-submode"][value="${mode}"]`);
  if (radio && !radio.disabled) radio.checked = true;
  if (typeof edSyncBurnPos === "function") edSyncBurnPos();
  ed.sel = -1;

  const wmk = p.watermark;
  $("e-wm-text").value = wmk ? wmk.text || "" : "";
  if (wmk) {
    if (wmk.font && [...$("e-wm-font").options].some((o) => o.value === wmk.font)) $("e-wm-font").value = wmk.font;
    if (/^#[0-9a-fA-F]{6}$/.test(wmk.color)) $("e-wm-color").value = wmk.color;
    if (/^#[0-9a-fA-F]{6}$/.test(wmk.outline_color)) $("e-wm-outline").value = wmk.outline_color;
    $("e-wm-bold").checked = wmk.bold !== false;
    if (Number.isFinite(wmk.size)) { $("e-wm-size").value = wmk.size; $("e-wm-size-l").textContent = wmk.size + "%"; }
    if (Number.isFinite(wmk.opacity)) { $("e-wm-op").value = Math.round(wmk.opacity * 100); $("e-wm-op-l").textContent = Math.round(wmk.opacity * 100) + "%"; }
    if (Number.isFinite(wmk.x)) wm.fx = clamp(wmk.x, 0, 1);
    if (Number.isFinite(wmk.y)) wm.fy = clamp(wmk.y, 0, 1);
  }
  wmRefresh();

  // Logo: mã tải lên của lần trước đã hết hạn, nên dùng logo đã lưu (nếu có) và đặt lại vị trí, cỡ, độ đậm
  const lg = p.logo;
  if (lg) {
    ed.logoOff = false;
    useSavedLogo().then(() => {
      if (!ed.logo) return;
      if (Number.isFinite(lg.x)) ed.logo.fx = clamp(lg.x, 0, 1);
      if (Number.isFinite(lg.y)) ed.logo.fy = clamp(lg.y, 0, 1);
      if (Number.isFinite(lg.size)) { $("e-logo-size").value = lg.size; $("e-logo-size-l").textContent = lg.size + "%"; }
      if (Number.isFinite(lg.opacity)) { $("e-logo-op").value = Math.round(lg.opacity * 100); $("e-logo-op-l").textContent = Math.round(lg.opacity * 100) + "%"; }
      applyLogoStyle();
    }).catch(() => {});
  } else {
    ed.logo = null;
    ed.logoOff = true;
    $("pv-logo").removeAttribute("src");
    applyLogoStyle();
  }

  renderTimeline();
  refreshEditForm();
  edSyncFormatUi();
}

/* ----- Nguồn từ Kho ----- */
async function useLibrarySource(item, opts = {}) {
  if (!item || item.missing) return setEditError("Video này không còn file trong Kho.");
  setEditError("");
  resetMedia();
  ed.source = "library";
  ed.upload = null;
  ed.libItem = item;
  populateAudioChoices(null);
  $("pv-empty").textContent = "";
  pv.src = edLibUrl(item.id);
  if (item.split) pa.src = edLibUrl(item.id, "?track=audio");   // Bilibili lưu tách riêng hình và tiếng
  syncMute();
  setSourceInfo(`${item.title || "Video trong Kho"} · từ Kho`);
  $("e-name").value = slugify(item.title || "") || "video";
  afterSourceChange(item.duration || 0);
  $("e-output").value = "mp4";
  $("e-format").value = "original";
  $("e-fit").value = "blur";
  $("e-split").value = "";
  $("e-save-lib").checked = true;
  edShowEdited(null);
  if (opts.restore !== false) {
    const edit = await edFetchEdit(item.id);
    if (edit && edit.params && ed.libItem === item) {
      edApplyParams(edit.params);
      edShowEdited(edit);
    }
  }
  await edLoadSavedTrack(item);        // vùng che theo vật thể đã lưu riêng cho video này (regions.js)
  edSyncFormatUi();
}

// Một số file Kho không ghi thời lượng: lấy từ trình phát khi đã nạp xong
pv.addEventListener("loadedmetadata", () => {
  if (ed.source === "library" && !ed.duration && pv.duration && isFinite(pv.duration)) {
    const keep = { start: ed.start, mute: ed.mute };
    afterSourceChange(pv.duration);
    ed.start = Math.min(keep.start, ed.duration);
    renderRange();
    edSyncFormatUi();
  }
});

async function edOpenLibraryById(id) {
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(id)}`);
    const item = await res.json();
    if (!res.ok) throw new Error(typeof item.detail === "string" ? item.detail : "Không tìm thấy video trong Kho");
    await useLibrarySource(item);
  } catch (e) {
    setEditError(e.message);
  }
}

$("ed-edited-reset").addEventListener("click", async () => {
  const item = ed.libItem;
  if (!item) return;
  if (!(await confirmDialog("Bỏ dấu đã chỉnh sửa và thông số của lần xuất trước? Bản đã lưu vào Kho (nếu có) vẫn giữ nguyên.", { title: "Bỏ dấu đã chỉnh sửa?", ok: "Bỏ dấu" }))) return;
  try { await fetch(`/api/library/${encodeURIComponent(item.id)}/edit`, { method: "DELETE" }); } catch {}
  ed.logo = null;
  ed.logoOff = false;
  await useLibrarySource(item, { restore: false });
  autoLoadLogo();
  toast("Đã bỏ thông số cũ");
});

/* ----- Hộp chọn video từ Kho ----- */
const edLib = { items: [], loaded: false };
const edLibDlg = $("ed-lib-dlg");

function edLibRender() {
  const q = $("ed-lib-q").value.trim().toLowerCase();
  const list = $("ed-lib-list");
  list.textContent = "";
  const shown = edLib.items.filter((i) => !q || `${i.title || ""} ${i.channel || ""}`.toLowerCase().includes(q)).slice(0, 80);
  $("ed-lib-note").textContent = shown.length ? "" : (edLib.items.length ? "Không có video khớp." : "Kho chưa có video nào.");
  for (const i of shown) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "ed-lib-row";
    const img = document.createElement("img");
    img.alt = "";
    img.loading = "lazy";
    if (i.has_thumb) img.src = `/api/library/${encodeURIComponent(i.id)}/thumb`;
    const t = document.createElement("div");
    t.className = "ed-lib-t";
    const title = document.createElement("div");
    title.className = "vt";
    title.textContent = i.title || "(Không có tiêu đề)";
    const meta = document.createElement("div");
    meta.className = "vm";
    meta.textContent = [i.platform, i.channel, i.duration ? formatDuration(i.duration) : "", i.edited ? "✓ đã chỉnh sửa" : ""].filter(Boolean).join(" · ");
    t.append(title, meta);
    row.append(img, t);
    row.addEventListener("click", () => { edLibDlg.close(); useLibrarySource(i); });
    list.appendChild(row);
  }
}

async function edOpenPicker() {
  edLibDlg.showModal();
  $("ed-lib-note").textContent = "Đang tải danh sách...";
  try {
    const res = await fetch("/api/library");
    const d = await res.json();
    edLib.items = (d.items || []).filter((i) => !i.missing);
  } catch {
    edLib.items = [];
    $("ed-lib-note").textContent = "Không đọc được Kho.";
    return;
  }
  edLibRender();
  $("ed-lib-q").focus();
}
$("ed-src-library").addEventListener("click", edOpenPicker);
$("ed-lib-q").addEventListener("input", edLibRender);
$("ed-lib-close").addEventListener("click", () => edLibDlg.close());
