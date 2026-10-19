// Tab Quy trình 1: khung kết quả (thẻ xem trước, tải file, renderWfResult) và mở trình chỉnh sửa.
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
  webSafeVideo(video);                                     // hình HEVC/AV1 mà trình duyệt không giải mã: chuyển sang bản H.264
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
  const gd = wf.info.gender;                              // giọng người nói do server nghe được (chỉ có khi bật tự nhận dạng)
  if (gd) {
    const who = { Female: "nữ", Male: "nam" };
    const n = document.createElement("div");
    n.className = gd.detected ? "hint" : "wfa-warnline";
    n.textContent = gd.detected
      ? `Giọng người nói trong video gốc: ${who[gd.detected]} (cao độ ~${Math.round(gd.f0)} Hz) → đọc bằng giọng ${who[gd.used]}.`
      : `Không đoán chắc được giọng nam/nữ của video gốc${gd.f0 ? ` (cao độ ~${Math.round(gd.f0)} Hz, sát ngưỡng)` : ""}: dùng giọng ${who[gd.used]} bạn đã chọn.`;
    box.appendChild(n);
  }
  // Trình dịch THẬT SỰ đã dùng cho từng ngôn ngữ (server ghi vào result.translate; khác với "đang chọn" nếu AI lỗi rồi rơi về Google)
  const trs = (st.result && st.result.translate) || [];
  if (trs.length) {
    const bys = [...new Set(trs.map((x) => x.by))];
    const n = document.createElement("div");
    n.className = trs.some((x) => x.fallback) ? "wfa-warnline" : "hint";
    n.textContent = "Dịch bằng: " + (bys.length === 1 ? bys[0] : trs.map((x) => `${x.name.replace(/^Tiếng /, "")}: ${x.by}`).join(" · "));
    box.appendChild(n);
  }
  if (typeof wfRenderTranslator === "function") wfRenderTranslator();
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

  // 4. Ảnh bìa tiếng Việt (bước cuối của quy trình chuẩn, tự làm bằng nút; video nào cũng đi qua Kho nên có libId)
  if (st.id && wf.info.libId) box.appendChild(wfThumbSection(wf.info.libId));

  // 5. Tên và mô tả tiếng Việt để sao chép
  const meta = wfSection("Tên và mô tả để đăng");
  const vt = wf.info.titleVi || wf.info.title || "";
  meta.appendChild(wfCopyBlock(`Tên tiếng Việt (${vt.length}/100 ký tự)`, vt));
  if (wf.info.titleVi && wf.info.titleVi !== wf.info.title) meta.appendChild(wfCopyBlock("Tên gốc", wf.info.title));
  meta.appendChild(wfCopyBlock("Tên file", wf.info.base));
  if (wf.info.descVi) meta.appendChild(wfCopyBlock("Mô tả tiếng Việt", wf.info.descVi, true));
  box.appendChild(meta);
}

// Đưa video lồng tiếng sang tab Chỉnh sửa
// Nạp sẵn phụ đề của ngôn ngữ lồng đầu tiên vào trình chỉnh sửa nhúng: chọn "Phụ đề cứng" là in được ngay, khỏi phải tìm file .srt.
// Lỗi thì bỏ qua (người dùng vẫn tự lấy phụ đề được).
async function wfLoadResultCues() {
  try {
    const first = ((wf.result && wf.result.result && wf.result.result.langs) || [])[0];
    const files = Object.fromEntries(((wf.result && wf.result.files) || []).map((f) => [f.key, f.name]));
    if (!first || !files[`srt-${first.code}`]) return;
    const text = await (await fetch(`/api/dub/jobs/${wf.result.id}/files/${encodeURIComponent(`srt-${first.code}`)}`)).text();
    const cues = parseSubtitleFile(text);
    if (!cues.length) return;
    ed.cues = cues.map((c) => [c[0], c[1], c[2]]);
    ed.cueLang = first.code;
    ed.sel = -1;
    $("e-sub-src").value = "file";
    renderCues();
    updateOverlay();
    $("e-sub-info").textContent = `Đã nạp sẵn ${ed.cues.length} dòng phụ đề ${first.name || first.code} của quy trình. Chọn "Phụ đề cứng" để in lên hình.`;
  } catch { /* không nạp được thì thôi */ }
}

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
    await wfLoadResultCues();
  } catch (e) {
    setWfError(e.message);
  }
}

