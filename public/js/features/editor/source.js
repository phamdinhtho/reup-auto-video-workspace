// Trình chỉnh sửa: chọn nguồn (kết quả phân tích, phụ đề, file tải lên, Kho) và đường tiếng.
/* --- Nguồn --- */
function setSourceInfo(text) {
  $("ed-source-info").textContent = text || "";
}

function populateAudioChoices(a) {
  const sel = $("e-audio");
  sel.textContent = "";
  const tracks = a ? (a.audio_tracks || []).filter((t) => t.proxy_url) : [];
  $("e-audio-wrap").style.display = tracks.length ? "flex" : "none";
  ed.altAudio = "";
  if (!tracks.length) return;
  const o = document.createElement("option");
  o.value = "";
  o.textContent = "Tiếng gốc của video";
  sel.appendChild(o);
  for (const t of tracks) {
    const op = document.createElement("option");
    op.value = t.proxy_url;
    op.textContent = `Tiếng ${langName(t.lang).replace(/^tiếng /, "")}${t.default ? " (gốc)" : ""}`;
    sel.appendChild(op);
  }
}

function applyAudioChoice() {
  const a = lastAnalysis;
  ed.altAudio = $("e-audio").value;
  if (ed.source !== "analysis" || !a) return;
  const wasPlaying = !pv.paused;
  edPause();
  if (a.split) {
    pa.src = ed.altAudio || a.split.audio.proxy_url;
  } else if (ed.altAudio) {
    pa.src = ed.altAudio;
  } else {
    pa.removeAttribute("src");
    pa.load();
  }
  syncMute();
  renderRange();
  if (wasPlaying) edTogglePlay();
}
$("e-audio").addEventListener("change", applyAudioChoice);

function afterSourceChange(duration) {
  ed.duration = duration || 0;
  ed.start = 0;
  ed.end = ed.duration;
  ed.t = 0;
  $("pv-wrap").classList.toggle("has-media", hasMedia());
  renderTimeline();
  refreshEditForm();
}

function useAnalysisSource() {
  const a = lastAnalysis;
  setEditError("");
  if (!a || !(a.proxy_url || (a.split && a.split.video.proxy_url))) {
    $("pv-empty").textContent = "Chưa có video nào. Hãy lấy thông tin một link ở tab \"Tải video\" rồi bấm nút ✂ ở phần kết quả.";
    return;
  }
  resetMedia();
  ed.source = "analysis";
  ed.upload = null;
  $("pv-empty").textContent = "";
  pv.src = a.split ? a.split.video.proxy_url : a.proxy_url;
  populateAudioChoices(a);
  if (a.split) pa.src = a.split.audio.proxy_url;
  syncMute();
  setSourceInfo(a.title || "Video vừa lấy thông tin");
  if (!$("e-name").value) $("e-name").value = slugify(a.title || "") || "video";
  afterSourceChange(a.duration || 0);
}
$("ed-src-analysis").addEventListener("click", useAnalysisSource);

function useSubsSource() {
  resetMedia();
  ed.source = "subs";
  ed.upload = null;
  populateAudioChoices(null);
  $("pv-empty").textContent = "Chế độ chỉ phụ đề: lấy phụ đề ở khung bên phải rồi chỉnh và xuất file .srt.";
  setSourceInfo("");
  if ($("e-sub-src").value === "none") $("e-sub-src").value = "file";
  afterSourceChange(ed.cues.length ? Math.max(...ed.cues.map((c) => c[0] + c[1])) : 0);
}
$("ed-src-subs").addEventListener("click", useSubsSource);

async function uploadEditFile(file) {
  const prog = mainProgress.start(`Đang tải "${file.name}" lên...`);
  try {
    const res = await fetch(`/api/edit/upload?name=${encodeURIComponent(file.name)}`, { method: "POST", body: file });
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không tải được file lên");
    prog.end("Đã tải lên");
    return data;
  } catch (e) {
    prog.fail();
    throw e;
  }
}

// Dùng một file đã có ở server (tải lên hoặc kết quả quy trình) làm nguồn; url dùng để xem trước
function useUploadSource(up, url, nameBase, isObjectUrl) {
  resetMedia();
  ed.source = "upload";
  ed.upload = up;
  populateAudioChoices(null);
  if (isObjectUrl) ed.objUrl = url;
  pv.src = url;
  $("pv-empty").textContent = up.has_video ? "" : "Tệp chỉ có âm thanh";
  setSourceInfo(`${up.name} · ${up.duration ? formatDuration(Math.floor(up.duration)) : "?"}`);
  if (nameBase) $("e-name").value = nameBase;
  if (!up.has_video) $("e-output").value = "mp3";
  afterSourceChange(up.duration || 0);
}

$("e-file").addEventListener("change", async () => {
  const file = $("e-file").files[0];
  setEditError("");
  if (!file) return;
  try {
    const up = await uploadEditFile(file);
    useUploadSource(up, URL.createObjectURL(file), $("e-name").value ? "" : slugify(file.name.replace(/\.[^.]+$/, "")) || "video", true);
  } catch (e) {
    setEditError(e.message);
  }
  $("e-file").value = "";
});

