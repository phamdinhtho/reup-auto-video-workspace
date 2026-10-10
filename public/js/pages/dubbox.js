/* Trang Tải video: khung "Lồng tiếng" theo từng ngôn ngữ ở kết quả lấy thông tin. */

async function initDubBox() {
  const s = dub.status || (await loadDubStatus());
  if (!dub.built && s.languages.length) {
    dub.built = true;
    for (const [n, l] of s.languages.entries()) {
      const lab = document.createElement("label");
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.value = l.code;
      cb.autocomplete = "off";
      cb.addEventListener("change", () => {
        if ($("dub-langs").querySelectorAll("input:checked").length > 6) { cb.checked = false; toast("Tối đa 6 ngôn ngữ"); }
      });
      cb.checked = settings.langs.includes(l.code);
      lab.append(cb, document.createTextNode(`${n + 1} · ${l.name}`));
      $("dub-langs").appendChild(lab);
    }
  }
  const notes = [];
  if (!s.enabled) notes.push("Lồng tiếng chỉ dùng khi chạy trên máy cá nhân và đã cài ffmpeg.");
  else if (!s.tts) notes.push("Chưa cài giọng đọc: chạy pip install -r requirements-local.txt rồi khởi động lại server.");
  if (s.enabled && !sttReady(s)) {
    if (!s.whisper && !s.stt_api) notes.push("Video không có phụ đề cần bộ nhận dạng giọng nói: chạy brew install whisper-cpp (hoặc cấu hình TRANSCRIBE_API_KEY).");
    else notes.push("Đã có whisper.cpp nhưng chưa có mô hình nhận dạng.");
  }
  applySettings();
  $("dub-notes").textContent = notes.join(" ");
  $("dub-model").style.display = s.enabled && s.whisper && !s.model && !s.stt_api ? "" : "none";
  $("dub-form").style.display = s.enabled && s.tts ? "" : "none";
}

$("to-dub").addEventListener("click", async () => {
  const open = $("dub-box").style.display !== "block";
  $("dub-box").style.display = open ? "block" : "none";
  if (open) await initDubBox();
});

$("dub-model").addEventListener("click", async () => {
  const prog = mainProgress.start("Đang tải mô hình nhận dạng giọng nói...");
  $("dub-model").disabled = true;
  try {
    const res = await fetch("/api/stt/model", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: "small" }) });
    const job = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không bắt đầu tải được mô hình");
    await pollJob(job.id, prog, () => false);
    prog.end("Đã tải mô hình");
    await loadDubStatus();
    await initDubBox();
  } catch (e) {
    prog.fail();
    toast(e.message);
  }
  $("dub-model").disabled = false;
});

function renderDubResult(st) {
  const box = $("dub-result");
  box.textContent = "";
  const out = document.createElement("div");
  out.className = "dub-out";
  const info = document.createElement("div");
  info.className = "hint";
  info.textContent = `Đã tạo mp3 cho ${st.result.langs.map((l) => l.name).join(", ")} (${st.result.lines} dòng, ngôn ngữ gốc: ${st.result.src_lang ? langName(st.result.src_lang) : "không rõ"}). File giữ trong 3 giờ.`;
  out.appendChild(info);
  const link = (key, label, cls) => {
    const f = (st.files || []).find((x) => x.key === key);
    if (!f) return null;
    const a = document.createElement("a");
    a.className = cls;
    a.href = `/api/dub/jobs/${st.id}/files/${encodeURIComponent(key)}`;
    a.setAttribute("download", f.name);
    a.textContent = label;
    return a;
  };
  const top = document.createElement("div");
  top.className = "result-actions";
  for (const [key, label] of [["zip", "Tải tất cả (.zip gồm mp3 và phụ đề)"], ["video", "Tải video nhiều bản tiếng (mp4)"]]) {
    const a = link(key, label, "dl");
    if (a) top.appendChild(a);
  }
  out.appendChild(top);
  for (const l of st.result.langs) {
    const row = document.createElement("div");
    row.className = "row";
    const b = document.createElement("b");
    b.textContent = l.name;
    row.appendChild(b);
    for (const [key, label] of [[`audio-${l.code}`, "Tải mp3"], [`srt-${l.code}`, "Phụ đề .srt"]]) {
      const a = link(key, label, key.startsWith("audio-") ? "btn small" : "btn secondary small");
      if (a) row.appendChild(a);
    }
    out.appendChild(row);
  }
  box.appendChild(out);
}

async function startDub() {
  const a = lastAnalysis;
  const setErr = (m) => { $("dub-error").textContent = m; $("dub-error").style.display = m ? "block" : "none"; };
  setErr("");
  $("dub-result").textContent = "";
  const langs = [...$("dub-langs").querySelectorAll("input:checked")].map((i) => i.value);
  if (!a || !(a.proxy_url || (a.split && a.split.video.proxy_url))) return setErr("Chưa có video để lồng tiếng. Hãy lấy thông tin một link trước (chỉ chạy được khi dùng trên máy cá nhân).");
  if (!langs.length) return setErr("Hãy chọn ít nhất một ngôn ngữ.");
  const prog = mainProgress.start("Đang chuẩn bị lồng tiếng...");
  dub.busy = true;
  dub.cancelled = false;
  $("dub-run").disabled = true;
  $("dub-cancel").style.display = "";
  try {
    // Lời gốc: phụ đề YouTube nếu có; không thì để server nhận dạng giọng nói
    let cues = null, srcLang = null;
    if ($("dub-src").value === "auto" && a.platform === "YouTube") {
      prog.set("Đang tìm phụ đề của video...");
      try {
        const res = await fetch("/api/subtitles?" + new URLSearchParams({ url: $("url").value.trim() }));
        const data = await jsonOrEmpty(res);
        if (res.ok && data.source && data.source.cues.length) { cues = data.source.cues; srcLang = data.source.lang; }
      } catch {}
    }
    if (!cues && !sttReady(dub.status)) throw new Error("Video không có phụ đề và máy chưa có bộ nhận dạng giọng nói (xem ghi chú phía trên).");
    const body = {
      ...analysisSources(a),
      cues,
      src_lang: srcLang,
      langs: viFirst(langs, isCnPlatform(a.platform)),
      gender: $("dub-gender").value,
      voices: settings.voices,
      rate: settings.rate,
      keep_original: !isCnPlatform(a.platform),
      make_zip: $("dub-zip").checked,
      srt_facebook: settings.fbSrt,
      mux_video: $("dub-mux").checked,
      render: $("dub-render").checked,
      burn_subs: $("dub-render").checked && $("dub-burn").checked,
      sub_style: subStyleBody(),
      genre: settings.genre || null,
      style_note: settings.styleNote || null,
      duration: a.duration || null,
      name: ($("fname-text").textContent || "").replace(/\.[a-z0-9]+$/i, "") || "video",
    };
    prog.set("Đang bắt đầu...");
    const res = await fetch("/api/dub/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const job = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không tạo được tác vụ lồng tiếng");
    dub.jobId = job.id;
    const st = await pollJob(job.id, prog, () => dub.cancelled);
    renderDubResult(st);
    prog.end("Lồng tiếng xong");
  } catch (e) {
    prog.fail();
    setErr(e.message);
  } finally {
    dub.busy = false;
    dub.jobId = null;
    $("dub-run").disabled = false;
    $("dub-cancel").style.display = "none";
  }
}
$("dub-run").addEventListener("click", startDub);
$("dub-cancel").addEventListener("click", () => {
  dub.cancelled = true;
  if (dub.jobId) fetch(`/api/edit/jobs/${dub.jobId}`, { method: "DELETE" }).catch(() => {});
});
// Mỗi lần có kết quả phân tích mới thì đóng hộp lồng tiếng cũ
function resetDubBox() {
  $("dub-box").style.display = "none";
  $("dub-result").textContent = "";
  $("dub-error").style.display = "none";
}
