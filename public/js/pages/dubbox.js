/* Trang Tải video: khung "Lồng tiếng" theo từng ngôn ngữ ở kết quả lấy thông tin.
   Chỉ điều phối và hiện kết quả: lưu link vào Kho rồi chạy bằng đúng quy trình chuẩn của server (shared/api.js:
   librarySaveLink → libraryTranscript → libraryProcess), cùng đường với tab Quy trình và quy trình theo lịch. */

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
  info.textContent = `Đã tạo mp3 cho ${st.result.langs.map((l) => l.name).join(", ")} (${st.result.lines} dòng, ngôn ngữ gốc: ${st.result.src_lang ? langName(st.result.src_lang) : "không rõ"}). File giữ trong 7 ngày, xem lại ở tab Quy trình.`;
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
  const setErr = (m) => { $("dub-error").textContent = m; $("dub-error").style.display = m ? "block" : "none"; };
  setErr("");
  $("dub-result").textContent = "";
  const url = $("url").value.trim();
  const langs = [...$("dub-langs").querySelectorAll("input:checked")].map((i) => i.value);
  if (!url || !detectPlatform(url)) return setErr("Chưa có video để lồng tiếng. Hãy lấy thông tin một link trước.");
  if (!langs.length) return setErr("Hãy chọn ít nhất một ngôn ngữ.");
  const prog = mainProgress.start("Đang chuẩn bị lồng tiếng...");
  dub.busy = true;
  dub.cancelled = false;
  let saveJob = null, sttJob = null;
  dub.cancelHook = () => {                       // nút Huỷ: dừng bước đang chạy (lưu vào Kho / lấy lời gốc / lồng tiếng)
    if (saveJob) fetch(`/api/library/jobs/${saveJob}`, { method: "DELETE" }).catch(() => {});
    if (sttJob) fetch(`/api/edit/jobs/${sttJob}`, { method: "DELETE" }).catch(() => {});
  };
  $("dub-run").disabled = true;
  $("dub-cancel").style.display = "";
  try {
    // 1. Nguồn: link được lưu vào Kho (đã có thì dùng luôn), rồi xử lý như mọi mục Kho
    const item = await librarySaveLink(url, { prog, isCancelled: () => dub.cancelled, onJob: (id) => { saveJob = id; } });
    // 2. Lời gốc: server lấy (bản đã lưu, phụ đề YouTube, hoặc nhận dạng giọng nói tuỳ ô "Lời gốc lấy từ")
    prog.set("Đang lấy lời lồng tiếng của video...");
    const tr = await libraryTranscript(item.id, { asr: $("dub-src").value === "stt" }, {
      prog, isCancelled: () => dub.cancelled, onJob: (id) => { sttJob = id; },
    });
    // 3. Server quyết định ngôn ngữ nguồn, tiếng gốc, ngôn ngữ đích, dịch tên/mô tả rồi tạo tác vụ lồng tiếng
    prog.set("Đang bắt đầu...");
    const render = $("dub-render").checked;
    const sourceLang = (tr.lang || "").split("-")[0] || null;
    const pj = await libraryProcess(item.id, {
      options: {
        langs, gender: $("dub-gender").value, voices: Object.keys(settings.voices).length ? { ...settings.voices } : null,
        rate: settings.rate, render, export_srt: true, burn_subs: render && $("dub-burn").checked, srt_facebook: settings.fbSrt,
        sub_style: subStyleBody(), genre: settings.genre || null, style_note: settings.styleNote || null,
        orig_volume: settings.origVol, duck: settings.duck,
      },
      cues: tr.cues, cues_lang: sourceLang, cues_by: tr.by,
      make_zip: $("dub-zip").checked, mux_video: $("dub-mux").checked,
    });
    dub.jobId = pj.id;
    const st = await pollJob(pj.id, prog, () => dub.cancelled);
    renderDubResult(st);
    prog.end("Lồng tiếng xong");
  } catch (e) {
    prog.fail();
    setErr(e.message);
  } finally {
    dub.busy = false;
    dub.jobId = null;
    dub.cancelHook = null;
    $("dub-run").disabled = false;
    $("dub-cancel").style.display = "none";
  }
}
$("dub-run").addEventListener("click", startDub);
$("dub-cancel").addEventListener("click", () => {
  dub.cancelled = true;
  if (dub.cancelHook) dub.cancelHook();
  if (dub.jobId) fetch(`/api/edit/jobs/${dub.jobId}`, { method: "DELETE" }).catch(() => {});
});
// Mỗi lần có kết quả phân tích mới thì đóng hộp lồng tiếng cũ
function resetDubBox() {
  $("dub-box").style.display = "none";
  $("dub-result").textContent = "";
  $("dub-error").style.display = "none";
}
