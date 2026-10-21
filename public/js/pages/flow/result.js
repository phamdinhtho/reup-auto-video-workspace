// Tab Quy trình 1: khung kết quả (thẻ xem trước, tải file, renderWfResult) và mở trình chỉnh sửa.
// Hàng "nhãn + nội dung + nút sao chép"; `count` là chữ phụ cạnh nhãn (ví dụ số ký tự)
function wfCopyBlock(label, text, multiline, count) {
  const box = document.createElement("div");
  box.className = "wf-copy";
  const head = document.createElement("div");
  head.className = "wf-copy-head";
  const l = document.createElement("span");
  l.className = "flabel";
  l.textContent = label;
  if (count) {
    const c = document.createElement("span");
    c.className = "wf-copy-count";
    c.textContent = count;
    l.appendChild(c);
  }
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

function wfSection(title, icon) {
  const sec = document.createElement("section");
  sec.className = "wf-sec";
  const h = document.createElement("h4");
  if (icon) h.appendChild(iconEl(icon));
  h.appendChild(document.createTextNode(title));
  sec.appendChild(h);
  return sec;
}

function wfLink(href, text, name, icon) {
  const a = document.createElement("a");
  a.className = "btn secondary small";
  a.href = href;
  if (icon) a.appendChild(iconEl(icon));
  a.appendChild(document.createTextNode(text));
  if (name) a.setAttribute("download", name);
  return a;
}

// Ô thông tin ở đầu khung kết quả: biểu tượng + nhãn + giá trị (+ chú thích nhỏ); tone "warn" khi cần người dùng để ý
function wfFact(icon, label, value, sub, tone) {
  const el = document.createElement("div");
  el.className = "wf-fact";
  if (tone) el.dataset.tone = tone;
  const body = document.createElement("div");
  const k = document.createElement("span");
  k.className = "wf-fact-k";
  k.textContent = label;
  const v = document.createElement("span");
  v.className = "wf-fact-v";
  v.textContent = value;
  body.append(k, v);
  if (sub) {
    const s = document.createElement("small");
    s.textContent = sub;
    body.appendChild(s);
  }
  el.append(iconEl(icon), body);
  return el;
}

// Một dòng trong danh sách file tải: biểu tượng + tên (+ chú thích) + các nút bên phải
function wfFileRow(icon, title, sub, actions) {
  const row = document.createElement("div");
  row.className = "wf-file";
  const ico = document.createElement("span");
  ico.className = "wf-file-ico";
  ico.appendChild(iconEl(icon));
  const main = document.createElement("div");
  main.className = "wf-file-main";
  const b = document.createElement("b");
  b.textContent = title;
  main.appendChild(b);
  if (sub) {
    const s = document.createElement("small");
    s.textContent = sub;
    main.appendChild(s);
  }
  const acts = document.createElement("div");
  acts.className = "wf-file-acts";
  acts.append(...actions);
  row.append(ico, main, acts);
  return row;
}

// Đầu khung kết quả: tiêu đề + huy hiệu "Hoàn tất" và các ô thông tin (ngôn ngữ, tiếng gốc, giọng người nói, trình dịch)
function wfResultHead() {
  const det = wf.info.det;
  const head = document.createElement("header");
  head.className = "wf-res-head";
  const top = document.createElement("div");
  top.className = "wf-res-top";
  const ico = document.createElement("span");
  ico.className = "wf-res-ico";
  ico.appendChild(iconEl("ui-check"));
  const ttl = document.createElement("div");
  ttl.className = "wf-res-title";
  const h = document.createElement("h3");
  h.textContent = "Kết quả";
  const sub = document.createElement("p");
  sub.textContent = wf.info.titleVi || wf.info.title || "";
  sub.title = sub.textContent;
  ttl.append(h, sub);
  top.append(ico, ttl, stateBadge("done", "Hoàn tất"));
  head.appendChild(top);

  const facts = document.createElement("div");
  facts.className = "wf-facts";
  facts.appendChild(det
    ? wfFact("ui-globe", "Ngôn ngữ video", langLabel(det.lang), `Nhận diện theo ${det.by}`)
    : wfFact("ui-globe", "Ngôn ngữ video", "Chưa xác định được", "", "warn"));
  if (wf.info.isVi) {
    facts.appendChild(wf.info.defLang
      ? wfFact("ui-volume", "Tiếng mặc định", `Tiếng lồng ${langLabel(wf.info.defLang)}`, "Video đã là tiếng Việt, tiếng gốc xếp sau")
      : wfFact("ui-volume", "Tiếng mặc định", "Giữ tiếng gốc", "Video đã là tiếng Việt"));
  } else if (wf.info.dropOrig) {
    facts.appendChild(wfFact("ui-volume", "Tiếng gốc", "Đã bỏ", "Video tiếng Trung, chỉ còn tiếng Việt"));
  }
  const gd = wf.info.gender;                              // giọng người nói do server nghe được (chỉ có khi bật tự nhận dạng)
  if (gd) {
    const who = { Female: "nữ", Male: "nam" };
    const icon = gd.used === "Male" ? "ui-male" : "ui-female";
    facts.appendChild(gd.detected
      ? wfFact(icon, "Giọng người nói", `${who[gd.detected][0].toUpperCase()}${who[gd.detected].slice(1)} · ~${Math.round(gd.f0)} Hz`, `Đọc bằng giọng ${who[gd.used]}`)
      : wfFact(icon, "Giọng người nói", "Chưa đoán chắc được", `${gd.f0 ? `~${Math.round(gd.f0)} Hz, sát ngưỡng. ` : ""}Dùng giọng ${who[gd.used]} bạn đã chọn`, "warn"));
  }
  // Trình dịch THẬT SỰ đã dùng cho từng ngôn ngữ (server ghi vào result.translate; khác với "đang chọn" nếu AI lỗi rồi rơi về Google)
  const trs = (wf.result && wf.result.result && wf.result.result.translate) || [];
  if (trs.length) {
    const bys = [...new Set(trs.map((x) => x.by))];
    const fb = trs.some((x) => x.fallback);
    facts.appendChild(wfFact("ui-wand", "Dịch bằng", bys.length === 1 ? bys[0] : "Nhiều trình dịch",
      bys.length === 1 ? (fb ? "AI lỗi, đã dùng trình dịch dự phòng" : "") : trs.map((x) => `${x.name.replace(/^Tiếng /, "")}: ${x.by}`).join(" · "),
      fb ? "warn" : ""));
  }
  head.appendChild(facts);
  return head;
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
  const head = wfResultHead();
  box.appendChild(head);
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
    head.appendChild(w);
  }
  // Thân khung kết quả: cột trái là xem trước (dính khi cuộn), cột phải là các thẻ Tải xuống, Chỉnh sửa, Ảnh bìa, Tên và mô tả
  const body = document.createElement("div");
  body.className = "wf-res-body";
  const side = document.createElement("div");
  side.className = "wf-res-col";
  box.appendChild(body);
  const langs = (st.result.langs || []).map((l) => ({
    code: l.code, name: l.name,
    audioUrl: files[`audio-${l.code}`] ? url(`audio-${l.code}`) : "",
    srtUrl: files[`srt-${l.code}`] ? url(`srt-${l.code}`) : "",
  }));

  // 1. Xem trước (bản video cuối cùng nếu có, không thì chỉ nghe)
  if (st.id && (finalVideo || langs.some((l) => l.audioUrl))) {
    const sec = wfSection("Xem trước", "ui-eye");
    sec.classList.add("wf-sec-pv");
    wf.preview = wfPreviewCard({ videoUrl: finalVideo ? finalVideo.href : "", offset: wf.edited ? wf.edited.offset || 0 : 0, langs, nativeLabel: wf.edited ? "Theo video đã chỉnh sửa" : "Theo video" });
    sec.appendChild(wf.preview.el);
    body.appendChild(sec);
  }
  body.appendChild(side);

  // 2. Tải xuống: bản cuối cùng là nút chính, các file lẻ xếp thành danh sách bên dưới
  const dl = st.id ? wfSection("Tải xuống", "ui-download") : document.createElement("div");
  const rows = [];
  if (finalVideo || files.zip) {
    const main = finalVideo ? { ...finalVideo, label: wf.edited ? "Tải video đã chỉnh sửa" : "Tải video lồng tiếng" } : { href: url("zip"), name: files.zip, label: "Tải tất cả (zip: mp3 + phụ đề)" };
    const top = document.createElement("div");
    top.className = "result-actions wf-dl-main";
    const a = wfLink(main.href, main.label, main.name, "ui-download");
    a.className = "dl";
    top.appendChild(a);
    dl.appendChild(top);
    // Độ phân giải của đúng video đang được tải (bản chỉnh sửa tay > bản chỉnh sửa tự động > bản lồng tiếng)
    const made = [(st.result.qc || {}).width, (st.result.qc || {}).height];
    const src = wf.edited ? made : [(st.result.source || {}).width, (st.result.source || {}).height];
    const outSize = wf.edited ? wf.edited.size : made;
    if (finalVideo && outSize && outSize[0] && outSize[1]) {
      const line = document.createElement("div");
      line.className = "hint";
      const b = document.createElement("b");
      b.textContent = resolutionLabel(outSize[0], outSize[1]);
      line.append("Độ phân giải: ", b, resolutionNote(outSize, src));
      dl.appendChild(line);
    }
    if (finalVideo && (wf.edited || files["video-edited"]) && files.video) rows.push(wfFileRow("ui-film", "Video lồng tiếng", "Bản chưa chỉnh sửa", [wfLink(url("video"), "Tải", files.video, "ui-download")]));
    if (finalVideo && files.zip) rows.push(wfFileRow("ui-package", "Tất cả file", "mp3 và phụ đề nén thành một file .zip", [wfLink(url("zip"), "Tải zip", files.zip, "ui-download")]));
  }
  for (const l of langs) {
    const acts = [];
    if (wf.preview && (l.audioUrl || l.srtUrl)) {
      const pv = document.createElement("button");
      pv.type = "button";
      pv.className = "btn secondary small";
      pv.append(iconEl("ui-play"), document.createTextNode(finalVideo ? "Xem trước" : "Nghe thử"));
      pv.title = finalVideo ? "Xem video với tiếng và phụ đề của ngôn ngữ này" : "Nghe thử bản lồng tiếng này";
      pv.addEventListener("click", () => wf.preview.preview(l.code));
      acts.push(pv);
    }
    if (l.audioUrl) acts.push(wfLink(l.audioUrl, "mp3", files[`audio-${l.code}`]));
    if (l.srtUrl) acts.push(wfLink(l.srtUrl, ".srt", files[`srt-${l.code}`]));
    rows.push(wfFileRow("ui-globe", l.name, [l.audioUrl && "giọng đọc", l.srtUrl && "phụ đề"].filter(Boolean).join(" và "), acts));
  }
  if (rows.length) {
    const list = document.createElement("div");
    list.className = "wf-files";
    list.append(...rows);
    dl.appendChild(list);
  }
  if (st.id) {
    const foot = document.createElement("div");
    foot.className = "wf-sec-foot";
    const clean = document.createElement("button");
    clean.type = "button";
    clean.className = "btn secondary small wf-danger";
    clean.append(iconEl("ui-trash"), document.createTextNode("Xoá file đã tạo"));
    clean.title = "Xoá tác vụ và toàn bộ file mp3, phụ đề, video của quy trình này khỏi máy";
    clean.addEventListener("click", () => wfPurge(st.id));
    foot.appendChild(clean);
    dl.appendChild(foot);
    side.appendChild(dl);
  }

  // 3. Chỉnh sửa (chèn logo, xoá chữ gốc...)
  if (st.id && files.video) {
    const sec = wfSection(wf.edited ? "Chỉnh sửa lại" : "Chỉnh sửa", "ui-edit");
    const hint = document.createElement("div");
    hint.className = "hint";
    hint.textContent = "Mở trình chỉnh sửa ngay tại đây để xoá chữ/logo gốc, chèn logo, cắt đoạn, sửa phụ đề... rồi xuất.";
    if (ed.inFlow) {
      hint.textContent = "Chỉnh sửa ngay bên dưới rồi bấm Xuất. Bản đã chỉnh sửa sẽ thành bản chính ở mục Xem trước và Tải xuống.";
      sec.append(hint, wfEditSlot);
    } else {
      const cta = document.createElement("div");
      cta.className = "wf-cta";
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn";
      b.append(iconEl("ui-edit"), document.createTextNode(wf.edited ? "Chỉnh sửa lại" : "Chỉnh sửa, xoá chữ/logo..."));
      b.addEventListener("click", wfOpenEditor);
      cta.append(hint, b);
      sec.appendChild(cta);
    }
    side.appendChild(sec);
  }

  // 4. Ảnh bìa tiếng Việt (bước cuối của quy trình chuẩn, tự làm bằng nút; video nào cũng đi qua Kho nên có libId)
  if (st.id && wf.info.libId) side.appendChild(wfThumbSection(wf.info.libId));

  // 5. Tên và mô tả tiếng Việt để sao chép
  const meta = wfSection("Tên và mô tả để đăng", "ui-clipboard");
  const vt = wf.info.titleVi || wf.info.title || "";
  const vtBlock = wfCopyBlock("Tên tiếng Việt", vt, false, `${vt.length}/100 ký tự`);
  if (vt.length > 100) vtBlock.querySelector(".wf-copy-count").classList.add("over");
  meta.appendChild(vtBlock);
  if (wf.info.titleVi && wf.info.titleVi !== wf.info.title) meta.appendChild(wfCopyBlock("Tên gốc", wf.info.title));
  meta.appendChild(wfCopyBlock("Tên file", wf.info.base));
  if (wf.info.descVi) meta.appendChild(wfCopyBlock("Mô tả tiếng Việt", wf.info.descVi, true));
  side.appendChild(meta);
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

