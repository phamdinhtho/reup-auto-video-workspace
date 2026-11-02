/* Trang Quy trình, quy trình 2: lấy tiếng từ video đã có bản dịch Việt, thay vào video hình mới. */

const swProgress = createProgress($("sw-pbar"));          // thanh ngay trên danh sách bước của quy trình 2

/* ----- Quy trình 2: lấy tiếng từ video đã có bản dịch Việt, thay vào video hình mới (nhiều clip) ----- */
for (const r of document.querySelectorAll('input[name="wf-mode"]')) {
  r.addEventListener("change", () => {
    if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
    const mode = document.querySelector('input[name="wf-mode"]:checked').value;
    $("wf-reup").hidden = mode !== "reup";
    $("wf-swap").hidden = mode !== "swap";
    $("wf-direct").hidden = mode !== "direct";
    $("wf-posts").hidden = mode !== "posts";
  });
}

const sw = { busy: false, cancelled: false, jobIds: [], audioFile: null, clipFiles: [], last: null, music: null };

function swStep(i, state, text, pct = null) {
  const li = $("sw-steps").children[i];
  li.dataset.state = state;
  li.querySelector("small").textContent = text || "";
  stepBar(li, state, pct);
}
// level "warn": thiếu hình/tiếng cần người dùng biết; "info": đã tự cắt/lặp cho vừa
function setSwNotice(level, msg) {
  const el = $("sw-notice");
  el.textContent = msg || "";
  el.className = level === "warn" ? "notice-warn" : "hint";
  el.style.display = msg ? "block" : "none";
}
function setSwError(msg) {
  $("sw-error").textContent = msg;
  $("sw-error").style.display = msg ? "block" : "none";
}

// Link clip hình gõ chung một ô, cách nhau bằng dấu cách (hoặc xuống dòng); file tải lên xếp sau các link
function swClipLinks() {
  return $("sw-clips").value.split(/\s+/).filter(Boolean);
}
function swSyncClips() {
  const list = $("sw-clip-list");
  list.textContent = "";
  sw.clipFiles.forEach((f, i) => {
    const row = document.createElement("div");
    row.className = "sw-row";
    const name = document.createElement("span");
    name.className = "hint sw-clip-name";
    name.textContent = `📎 ${f.name}`;
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn secondary small";
    del.setAttribute("aria-label", `Xoá ${f.name}`);
    del.title = "Xoá clip";
    const ico = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    ico.setAttribute("class", "ico");
    ico.setAttribute("viewBox", "0 0 24 24");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", "img/icons.svg?v=4#ui-x");
    ico.appendChild(use);
    del.appendChild(ico);
    del.addEventListener("click", () => { sw.clipFiles.splice(i, 1); swSyncClips(); });
    row.append(name, del);
    list.appendChild(row);
  });
  const n = swClipLinks().length + sw.clipFiles.length;
  $("sw-clips-count").textContent = n ? `${n} clip` : "";
}
$("sw-clips").addEventListener("input", swSyncClips);
$("sw-clip-files").addEventListener("change", () => {
  const input = $("sw-clip-files");
  sw.clipFiles.push(...input.files);
  input.value = "";                                         // chọn lại cùng file vẫn nhận được
  swSyncClips();
});

/* ----- Nhớ hai ô link (video tiếng Việt, các clip hình) khi bấm chạy để lần sau khỏi nhập lại ----- */
const SW_INPUTS_KEY = "clipnest-swap-inputs";
function swReadSavedInputs() {
  try { return JSON.parse(localStorage.getItem(SW_INPUTS_KEY) || "null") || {}; } catch { return {}; }
}
function swSaveInputs() {
  const prev = swReadSavedInputs();
  const audio = sw.audioFile ? prev.audio || "" : $("sw-audio-url").value.trim();   // nguồn tiếng là file tải lên thì giữ link đã nhớ
  try { localStorage.setItem(SW_INPUTS_KEY, JSON.stringify({ audio, clips: $("sw-clips").value.trim() })); } catch {}
}
function swRestoreInputs() {
  const saved = swReadSavedInputs();
  if (typeof saved.audio === "string" && !$("sw-audio-url").value) $("sw-audio-url").value = saved.audio;
  if (typeof saved.clips === "string" && !$("sw-clips").value) $("sw-clips").value = saved.clips;
  swSyncClips();
}
swRestoreInputs();
/* ----- Nhạc nền (tuỳ chọn, tắt mặc định): công tắc, file tải lên (mã sống 6 giờ) và âm lượng ----- */
function swSyncMusic() {
  $("sw-music-opts").hidden = !$("sw-music-on").checked;
  $("sw-music-name").textContent = sw.music ? sw.music.name : "Chưa chọn";
  $("sw-music-clear").hidden = !sw.music;
  $("sw-music-vol-l").textContent = `${$("sw-music-vol").value}%`;
}
$("sw-music-on").addEventListener("change", swSyncMusic);
$("sw-music-vol").addEventListener("input", swSyncMusic);
$("sw-music-clear").addEventListener("click", () => { sw.music = null; swSyncMusic(); });
$("sw-music-file").addEventListener("change", async () => {
  const input = $("sw-music-file");
  const file = input.files && input.files[0];
  input.value = "";
  if (!file) return;
  try {
    const up = await uploadEditFile(file);
    if (!up.has_audio) throw new Error("File này không có âm thanh.");
    sw.music = { id: up.id, name: file.name };
    setSwError("");
  } catch (e) {
    sw.music = null;
    setSwError(e.message);
  }
  swSyncMusic();
});
swSyncMusic();
$("sw-audio-file").addEventListener("change", () => {
  sw.audioFile = $("sw-audio-file").files[0] || null;
  $("sw-audio-name").textContent = sw.audioFile ? `Đã chọn file: ${sw.audioFile.name}` : "";
  $("sw-audio-url").readOnly = !!sw.audioFile;
  if (sw.audioFile) $("sw-audio-url").value = "";
});

async function swAnalyze(url) {
  if (!detectPlatform(url)) throw new Error(`Link không thuộc nền tảng được hỗ trợ: ${url}`);
  const res = await fetch("/api/analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) });
  const a = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(a.detail || "Không lấy được thông tin link");
  if (!(a.proxy_url || (a.split && a.split.video && a.split.video.proxy_url))) throw new Error("Chỉ chạy được khi dùng trên máy cá nhân (cần tải qua server).");
  return a;
}

/* ----- Bước 1 "Kiểm tra các link video": mỗi nguồn (tiếng, từng clip, file tải lên) một dòng: đang kiểm tra / đạt / lỗi và lý do ----- */
const swShortLink = (u) => { const s = u.replace(/^https?:\/\/(www\.)?/, ""); return s.length > 56 ? s.slice(0, 55) + "…" : s; };
function swChecksBox() {
  const li = $("sw-steps").children[0];
  let box = li.querySelector(".sw-checks");
  if (!box) {
    box = document.createElement("div");
    box.className = "sw-checks";
    li.querySelector("div").insertBefore(box, li.querySelector(".wf-bar"));    // thanh tiến độ của bước chưa có thì thêm cuối
  }
  return box;
}
function swCheckRow(box, role, what) {
  const row = document.createElement("div");
  row.className = "sw-check";
  const mark = document.createElement("span");
  mark.className = "sw-check-mark";
  const who = document.createElement("span");
  who.className = "sw-check-role";
  who.textContent = role;
  const src = document.createElement("span");
  src.className = "sw-check-src";
  src.textContent = what;
  const msg = document.createElement("span");
  msg.className = "sw-check-msg";
  row.append(mark, who, src, msg);
  box.appendChild(row);
  const set = (state, text) => {
    row.dataset.state = state;
    mark.textContent = state === "done" ? "✓" : state === "error" ? "✗" : state === "run" ? "…" : "·";
    msg.textContent = text || "";
  };
  set("pending", "chờ kiểm tra");
  return { set };
}
// Kiểm tra một nguồn; trả { source, title, description, duration, detail } hoặc ném lỗi có lý do cho dòng của nó.
// `found` nhớ kết quả theo link nên link lặp lại chỉ hỏi server một lần.
async function swCheckSource(src, found) {
  if (src.file) {
    const up = await uploadEditFile(src.file);
    if (src.kind === "audio" && !up.has_audio) throw new Error("File không có âm thanh");
    if (src.kind === "clip" && !up.has_video) throw new Error("File không có hình");
    return { source: { kind: "upload", ref: up.id }, title: src.file.name.replace(/\.[^.]+$/, ""), description: "", duration: up.duration || null,
      detail: ["file tải lên", formatDuration(up.duration)].filter(Boolean).join(" · ") };
  }
  let a = found.get(src.url);
  if (!a) { a = await swAnalyze(src.url); found.set(src.url, a); }
  const part = a.split ? (src.kind === "audio" ? a.split.audio : a.split.video) : null;
  if (a.split && !(part && part.proxy_url)) throw new Error(src.kind === "audio" ? "Link không có luồng âm thanh" : "Link không có luồng hình");
  return { source: { kind: "token", ref: part ? part.proxy_url : a.proxy_url }, title: a.title || "", description: a.description || "", duration: a.duration || null,
    detail: [a.title, a.platform, formatDuration(a.duration)].filter(Boolean).join(" · ") };
}

async function swRun(ev) {
  ev.preventDefault();
  if (sw.busy) return;
  setSwError("");
  setSwNotice();
  $("sw-result").textContent = "";
  const audioUrl = $("sw-audio-url").value.trim();
  const links = swClipLinks();
  const clipFiles = [...sw.clipFiles];
  const total = links.length + clipFiles.length;
  if (!sw.audioFile && !audioUrl) return setSwError("Hãy nhập link (hoặc chọn file) video đã có tiếng Việt.");
  if (!total) return setSwError("Hãy dán link hoặc chọn file ít nhất một clip hình.");
  const bad = links.find((u) => !detectPlatform(u));
  if (bad) return setSwError(`Link clip không thuộc nền tảng được hỗ trợ (các link cách nhau bằng dấu cách): ${bad}`);
  const musicOn = $("sw-music-on").checked;
  if (musicOn && !sw.music) return setSwError("Hãy chọn file nhạc nền hoặc tắt nhạc nền.");
  swSaveInputs();                                           // đã hợp lệ: nhớ lại hai ô nhập dù lần chạy này có lỗi giữa chừng
  sw.busy = true;
  sw.cancelled = false;
  sw.jobIds = [];
  sw.last = null;
  wf.edited = wf.sourceId = null;
  if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
  $("sw-run").disabled = true;
  $("sw-cancel").hidden = false;
  $("sw-steps").hidden = false;
  for (let i = 0; i < 3; i++) swStep(i, "pending", "");
  swChecksBox().textContent = "";                           // bỏ danh sách kiểm tra của lần chạy trước
  const prog = swProgress.start("Đang chạy quy trình 2...");
  let step = 0;
  try {
    // 1. Kiểm tra từng link/file một lượt (tiếng rồi các clip theo thứ tự ghép); lỗi thì dừng TRƯỚC khi tách/ghép
    const sources = [
      { kind: "audio", role: "Tiếng Việt", file: sw.audioFile, url: audioUrl },
      ...links.map((url, i) => ({ kind: "clip", role: `Clip ${i + 1}`, url })),
      ...clipFiles.map((file, i) => ({ kind: "clip", role: `Clip ${links.length + i + 1}`, file })),
    ];
    const box = swChecksBox();
    box.textContent = "";
    const rows = sources.map((s) => swCheckRow(box, s.role, s.file ? `📎 ${s.file.name}` : swShortLink(s.url)));
    const found = new Map();
    const checked = [];
    let failed = 0;
    for (let i = 0; i < sources.length; i++) {
      if (sw.cancelled) throw new Error("Đã huỷ");
      const label = `Đang kiểm tra ${i + 1}/${sources.length}...`;
      swStep(0, "run", label);
      prog.set(label);
      rows[i].set("run", "đang kiểm tra...");
      try {
        checked[i] = await swCheckSource(sources[i], found);
        rows[i].set("done", checked[i].detail);
      } catch (e) {
        failed++;
        rows[i].set("error", e.message);
      }
    }
    if (failed) {
      const err = new Error(`${failed}/${sources.length} nguồn không dùng được, xem từng dòng ở bước "Kiểm tra các link video". Sửa hoặc bỏ nguồn lỗi rồi chạy lại.`);
      err.note = `${failed}/${sources.length} nguồn lỗi`;
      throw err;
    }
    const [voice, ...clipInfos] = checked;
    const audioSrc = voice.source;
    const title = voice.title, desc = voice.description, duration = voice.duration;
    const clips = clipInfos.map((c) => c.source);
    const clipSecs = clipInfos.every((c) => c.duration) ? clipInfos.reduce((s, c) => s + c.duration, 0) : null;
    swStep(0, "done", `Tiếng ${formatDuration(duration) || "?"} · ${clips.length} clip hình${clipSecs ? ` (tổng ${formatDuration(clipSecs)})` : ""}`);
    const base = slugify(title) || "video";
    // 2. Tách âm thanh ra mp3
    step = 1;
    swStep(1, "run", "Đang tách âm thanh...");
    const mp3Job = (await swStartJob("/api/edit/jobs", { audio: audioSrc, output: "mp3", name: base, duration })).id;
    sw.jobIds.push(mp3Job);
    const mp3 = await pollJob(mp3Job, { set: (t, p) => { prog.set("Đang tách âm thanh..." + (p != null ? " " + Math.round(p) + "%" : ""), p); swStep(1, "run", stripPct(t), p); } }, () => sw.cancelled);
    swStep(1, "done", mp3.name);
    // 3. Ghép video, thay tiếng
    step = 2;
    swStep(2, "run", "Đang ghép...");
    const body = { clips, audio: audioSrc, fit: document.querySelector('input[name="sw-fit"]:checked').value, name: base };
    if (musicOn) { body.music = { kind: "upload", ref: sw.music.id }; body.music_volume = Number($("sw-music-vol").value) / 100; }
    const vidJob = await swStartJob("/api/edit/compose", body);
    sw.jobIds.push(vidJob.id);
    setSwNotice(vidJob.level, vidJob.message);
    const vid = await pollJob(vidJob.id, { set: (t, p) => { prog.set("Đang ghép video..." + (p != null ? " " + Math.round(p) + "%" : ""), p); swStep(2, "run", stripPct(t), p); } }, () => sw.cancelled);
    swStep(2, "done", vid.name);
    sw.last = { vid, mp3, title, desc, base };
    renderSwResult(sw.last);
    prog.end("Quy trình 2 hoàn tất");
    await swOpenEditor();                      // tự mở chỉnh sửa
  } catch (e) {
    prog.fail();
    swStep(step, "error", e.note || "");
    setSwError(e.message);
  } finally {
    sw.busy = false;
    sw.jobIds = [];
    $("sw-run").disabled = false;
    $("sw-cancel").hidden = true;
  }
}
async function swStartJob(path, body) {
  const res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const job = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không tạo được tác vụ");
  return job;
}
$("sw-form").addEventListener("submit", swRun);
$("sw-cancel").addEventListener("click", () => {
  sw.cancelled = true;
  for (const id of sw.jobIds) fetch(`/api/edit/jobs/${id}`, { method: "DELETE" }).catch(() => {});
});

// Đưa video đã ghép vào trình chỉnh sửa nhúng (chèn logo...)
async function swOpenEditor() {
  setSwError("");
  try {
    const res = await fetch(`/api/edit/jobs/${sw.last.vid.id}/as-source`, { method: "POST" });
    const up = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof up.detail === "string" ? up.detail : "Không mở được trình chỉnh sửa");
    wf.sourceId = up.id;
    wf.edited = null;
    wf.mount = "swap";
    await loadEditStatus();
    if (!dub.status) await loadDubStatus();
    useUploadSource(up, `/api/edit/jobs/${sw.last.vid.id}/file`, sw.last.base, false);
    wfMountEditor();
  } catch (e) {
    setSwError(e.message);
  }
}

function renderSwResult({ vid, mp3, title, desc, base }) {
  const box = $("sw-result");
  if (wf.preview) wf.preview.stop();
  wf.preview = null;
  box.textContent = "";
  const editedHere = wf.edited && wf.mount === "swap";
  const vidUrl = `/api/edit/jobs/${vid.id}/file`;
  const finalUrl = editedHere ? `/api/edit/jobs/${wf.edited.id}/file` : vidUrl;
  // 1. Xem trước bản cuối cùng
  const pv = wfSection("Xem trước");
  wf.preview = wfPreviewCard({ videoUrl: finalUrl, offset: 0, langs: [], nativeLabel: "Theo video" });
  pv.appendChild(wf.preview.el);
  box.appendChild(pv);
  // 2. Tải xuống: bản cuối cùng là nút chính, bản chưa chỉnh sửa gom vào "Bản khác"
  const dl = wfSection("Tải xuống");
  const others = [{ href: `/api/edit/jobs/${mp3.id}/file`, label: "Âm thanh đã tách (mp3)", name: mp3.name, primary: true }];
  if (editedHere) others.push({ href: vidUrl, label: "Video thay tiếng (chưa chỉnh sửa)", name: vid.name });
  dl.appendChild(wfDownloadTop({ main: { href: finalUrl, name: editedHere ? wf.edited.name : vid.name, label: editedHere ? "Tải video đã chỉnh sửa" : "Tải video đã thay tiếng" }, others }));
  box.appendChild(dl);
  // 3. Chỉnh sửa
  const ec = wfSection(editedHere ? "Chỉnh sửa lại" : "Chỉnh sửa");
  const hint = document.createElement("div");
  hint.className = "hint";
  if (ed.inFlow && wf.mount === "swap") {
    hint.textContent = "Chỉnh sửa ngay bên dưới rồi bấm Xuất. Bản đã chỉnh sửa sẽ thành bản chính ở mục Xem trước và Tải xuống.";
    ec.append(hint, wfEditSlot);
  } else {
    hint.textContent = "Mở trình chỉnh sửa ngay tại đây để xoá chữ/logo gốc, chèn logo, cắt đoạn, thêm phụ đề... rồi xuất.";
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn";
    b.textContent = editedHere ? "Chỉnh sửa lại" : "Chỉnh sửa, xoá chữ/logo...";
    b.addEventListener("click", swOpenEditor);
    ec.append(hint, b);
  }
  box.appendChild(ec);
  const meta = wfSection("Tên và mô tả để đăng");
  if (title) meta.appendChild(wfCopyBlock("Tên", title));
  meta.appendChild(wfCopyBlock("Tên file", base));
  if (desc) meta.appendChild(wfCopyBlock("Mô tả", desc, true));
  box.appendChild(meta);
}
