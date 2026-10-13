// Trình chỉnh sửa: đọc file phụ đề (parseSubtitleFile) và lấy lời từ nhận dạng giọng nói (fetchEditCues).
function parseSubtitleFile(text) {
  const cues = [];
  const toSec = (h, m, s, ms) => Number(h || 0) * 3600 + Number(m) * 60 + Number(s) + Number(ms.padEnd(3, "0")) / 1000;
  const re = /(?:(\d+):)?(\d+):(\d+)[.,](\d{1,3})\s*-->\s*(?:(\d+):)?(\d+):(\d+)[.,](\d{1,3})/;
  for (const block of text.replace(/\r/g, "").split(/\n{2,}/)) {
    const lines = block.split("\n");
    const i = lines.findIndex((l) => re.test(l));
    if (i === -1) continue;
    const m = lines[i].match(re);
    const start = toSec(m[1], m[2], m[3], m[4]);
    const end = toSec(m[5], m[6], m[7], m[8]);
    const body = lines.slice(i + 1).join(" ").replace(/<[^>]+>/g, "").trim();
    if (body && end > start) cues.push([start, end - start, body]);
  }
  return cues;
}

$("e-sub-file").addEventListener("change", async () => {
  const file = $("e-sub-file").files[0];
  ed.fileCues = null;
  if (!file) return;
  const cues = parseSubtitleFile(await file.text());
  if (!cues.length) { $("e-sub-info").textContent = "Không đọc được dòng phụ đề nào trong file này."; return; }
  ed.fileCues = cues;
  $("e-sub-info").textContent = `Đọc được ${cues.length} dòng phụ đề. Bấm "Lấy phụ đề".`;
  if (!$("e-name").value) $("e-name").value = slugify(file.name.replace(/\.[^.]+$/, "")) || "phu_de";
});

// Lấy các dòng phụ đề theo nguồn đã chọn (tải/dịch khi cần)
async function fetchEditCues(choice, prog) {
  if (choice === "stt") {
    const src = ed.source === "analysis" ? analysisSources(lastAnalysis)
      : ed.source === "library" ? (ed.libItem.split ? { audio: { kind: "library", ref: ed.libItem.id, track: "audio" } } : { video: { kind: "library", ref: ed.libItem.id } })
      : { video: { kind: "upload", ref: ed.upload.id } };
    prog.set("Đang nhận dạng giọng nói...");
    const res = await fetch("/api/stt/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(src) });
    const job = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không bắt đầu được nhận dạng giọng nói");
    const st = await pollJob(job.id, prog, () => false);
    return { cues: st.result.cues, lang: st.result.lang || "und" };
  }
  if (choice === "file") {
    if (!ed.fileCues) throw new Error("Hãy chọn file phụ đề (.srt hoặc .vtt).");
    return { cues: ed.fileCues, lang: "vi" };
  }
  const pageUrl = $("url").value.trim();
  const key = "analysis:" + pageUrl;
  let data = subsCache.get(key);
  if (!data) {
    prog.set("Đang lấy phụ đề...");
    const res = await fetch("/api/subtitles?" + new URLSearchParams({ url: pageUrl }));
    let body = {};
    try { body = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Không lấy được phụ đề");
    data = body;
    subsCache.set(key, data);
  }
  if (!data.source || !data.source.cues.length) throw new Error("Video này không có phụ đề.");
  if (choice === "src") return { cues: data.source.cues, lang: data.source.lang };
  if ((data.source.lang || "").split("-")[0] === "vi") return { cues: data.source.cues, lang: "vi" };
  if (data.vi) return { cues: data.vi.cues, lang: "vi" };
  if (!data.viMachine) {
    const cues = data.source.cues.slice(0, SUB_TRANSLATE_MAX);
    const out = [];
    for (let i = 0; i < cues.length; i += 30) {
      prog.set(`Đang dịch phụ đề: ${i}/${cues.length} dòng`, (i / cues.length) * 100);
      const batch = cues.slice(i, i + 30);
      const tr = await translateTexts(batch.map((c) => c[2]));
      batch.forEach((c, j) => out.push([c[0], c[1], tr[j] && !tr[j].error && tr[j].text ? tr[j].text : c[2]]));
    }
    data.viMachine = { lang: "vi", kind: "machine", cues: out, truncated: data.source.cues.length > SUB_TRANSLATE_MAX };
  }
  return { cues: data.viMachine.cues, lang: "vi" };
}

$("e-sub-load").addEventListener("click", async () => {
  const choice = $("e-sub-src").value;
  setEditError("");
  if (choice === "none") {
    ed.cues = [];
    ed.sel = -1;
    renderCues();
    updateOverlay();
    return;
  }
  const prog = mainProgress.start("Đang lấy phụ đề...");
  try {
    const got = await fetchEditCues(choice, prog);
    ed.cues = got.cues.map((c) => [c[0], c[1], c[2]]);   // bản sao để sửa mà không đổi bản gốc đã lưu
    while (edCueHist.pop()) { /* bản mới: bỏ lịch sử hoàn tác của bản cũ */ }
    $("e-ct-undo").disabled = true;
    ed.cueLang = got.lang;
    ed.sel = -1;
    if (ed.source === "subs" && !ed.duration) afterSourceChange(Math.max(...ed.cues.map((c) => c[0] + c[1])));
    else renderCues();
    updateOverlay();
    $("e-sub-info").textContent = `Đã nạp ${ed.cues.length} dòng. Bấm vào khối vàng trên timeline để sửa.`;
    prog.end("Đã lấy phụ đề");
  } catch (e) {
    prog.fail();
    setEditError(e.message);
  }
});

