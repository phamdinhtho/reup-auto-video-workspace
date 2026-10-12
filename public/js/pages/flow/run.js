// Tab Quy trình 1: dịch tên/mô tả, kiểm tra trùng và chạy từng video (wfRun, wfRunOne), tạm dừng và tiếp tục.
// Chia dòng dài thành các đoạn ≤ max ký tự (bộ dịch cắt ở 300 ký tự)
function splitForTranslate(line, max = 280) {
  if (line.length <= max) return [line];
  const out = [];
  let cur = "";
  for (const part of line.split(/(?<=[.!?。！？])\s+/)) {
    if (cur && (cur + " " + part).length > max) { out.push(cur); cur = part; }
    else cur = cur ? cur + " " + part : part;
    while (cur.length > max) { out.push(cur.slice(0, max)); cur = cur.slice(max); }
  }
  if (cur) out.push(cur);
  return out;
}

async function wfTranslate(pieces) {
  const out = [];
  for (let i = 0; i < pieces.length; i += 30) {
    const batch = pieces.slice(i, i + 30);
    let tr = [];
    try { tr = await translateTexts(batch); } catch {}
    out.push(...batch.map((b, k) => (tr[k] && tr[k].text) || b));
  }
  return out;
}

// Dịch tên và mô tả (giữ nguyên xuống dòng); lỗi dịch thì giữ nguyên văn
async function wfTranslateMeta(title, description) {
  const lines = (description || "").split("\n");
  const pieces = [title || ""];
  const map = [];                       // vị trí các đoạn của từng dòng
  for (const ln of lines) {
    const parts = ln.trim() ? splitForTranslate(ln.trim()) : [];
    map.push([pieces.length, parts.length]);
    pieces.push(...parts);
    if (pieces.length > 220) break;     // mô tả quá dài thì dịch phần đầu
  }
  const tr = await wfTranslate(pieces);
  const desc = map.map(([at, n]) => tr.slice(at, at + n).join(" ")).join("\n").trim();
  return { title: tr[0], description: desc };
}

// Mỗi link chỉ giữ một quy trình: so khớp link đã bỏ phần #, www., tham số theo dõi và dấu / cuối
function wfNormUrl(u) {
  try {
    const x = new URL(u);
    for (const k of [...x.searchParams.keys()]) if (/^(utm_|fbclid$|igshid$|si$|mibextid$)/i.test(k)) x.searchParams.delete(k);
    const path = x.pathname.replace(/\/+$/, "");
    return `${x.hostname.replace(/^www\./i, "").toLowerCase()}${path}${x.search}`;
  } catch { return u; }
}
async function wfFindDuplicates(url) {
  try {
    const res = await fetch("/api/dub/jobs");
    if (!res.ok) return [];
    const key = wfNormUrl(url);
    return (await res.json()).items.filter((it) => it.url && wfNormUrl(it.url) === key);
  } catch { return []; }
}

// Bấm "Chạy": ô link có nội dung thì chạy link đó; để trống mà có hàng đợi từ Kho thì chạy cả hàng đợi
async function wfRun(ev) {
  ev.preventDefault();
  if (wf.busy) return;
  const url = $("wf-url").value.trim();
  if (!url && wfqPending().length) return wfRunQueue();
  return wfRunOne({ url });
}

// Giống một lần phân tích link nhưng nguồn là mục trong Kho: không gọi nền tảng, đọc file trong thư mục kho
function wfLibraryAnalysis(q) {
  return { libItem: q, platform: q.platform || "", title: q.title || "", description: q.description || "",
           duration: q.duration || null, thumbnail: `/api/library/${encodeURIComponent(q.id)}/thumb`, proxy_url: "", split: null };
}

// src: { url } (chạy theo link) hoặc { lib: mục trong hàng đợi, quiet: true } (không tự mở trình chỉnh sửa).
// Trả { ok, jobId, error }; các lỗi kiểm tra đầu vào chỉ hiện ở ô lỗi và trả undefined.
async function wfRunOne(src) {
  if (wf.busy) return { ok: false, error: "Đang có quy trình chạy" };
  const url = src.lib ? src.lib.url || "" : src.url;
  const langs = [...$("wf-langs").querySelectorAll("input:checked")].map((i) => i.value);
  // Link đã có quy trình: hỏi thay thế (bản cũ chỉ bị xoá sau khi bản mới bắt đầu chạy được)
  const dups = !src.lib && url && detectPlatform(url) && langs.length ? await wfFindDuplicates(url) : [];
  if (dups.some((d) => d.status === "running" || d.status === "queued")) return toast("Link này đang có quy trình chạy, hãy chờ hoặc huỷ trước");
  if (dups.length) {
    const d = dups[0];
    const state = d.status === "done" ? "đã xong" : d.status === "paused" ? "đang tạm dừng, chạy tiếp được" : d.error === "Đã huỷ" ? "đã huỷ" : "bị lỗi";
    const more = dups.length > 1 ? `, còn ${dups.length - 1} bản khác nữa` : "";
    if (!confirm(`Link này đã có quy trình lúc ${fmtTime(d.created)} (${state}, ${d.langs} ngôn ngữ${more}).\n\nOK: chạy lại và xoá bản cũ để đỡ tốn dung lượng.\nHuỷ: không chạy (mở bản cũ trong Lịch sử, có thể chạy tiếp nếu đang tạm dừng).`)) return;
  }
  setWfError("");
  $("wf-result").textContent = "";
  wf.result = wf.edited = wf.sourceId = wf.info = null;
  if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
  if (!src.lib && !url) return;
  if (!src.lib && !detectPlatform(url)) return setWfError("Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili");
  if (!langs.length) return setWfError("Hãy chọn ít nhất một ngôn ngữ.");
  wf.busy = true;
  wf.cancelled = false;
  wfqRender();    // khoá ô tick và nút trong danh sách Kho khi đang chạy
  $("wf-run").disabled = true;
  $("wf-cancel").hidden = false;
  $("wf-steps").hidden = false;
  for (let i = 0; i < 4; i++) wfStep(i, "pending", "");
  const prog = wfProgress.start("Đang chạy quy trình...");
  let step = 0;
  try {
    // 1. Phân tích
    wfStep(0, "run", "Đang lấy thông tin...");
    const a = src.lib ? wfLibraryAnalysis(src.lib) : await wfAnalyze(url);
    if (!(a.libItem || a.proxy_url || (a.split && a.split.video.proxy_url))) throw new Error("Quy trình chỉ chạy được khi dùng trên máy cá nhân (cần tải qua server).");
    wfShowPreview(a);
    wfStep(0, "done", `${a.platform} · ${a.title || "(không có tiêu đề)"}`);
    // 2. Phát hiện ngôn ngữ: nghe âm thanh; không có bộ nhận dạng thì theo phụ đề, rồi đoán theo tiêu đề/mô tả
    step = 1;
    wfStep(1, "run", "Đang tìm phụ đề và nghe âm thanh...");
    prog.set("Đang phát hiện ngôn ngữ của video...");
    let cues = null, srcLang = null;
    if (a.platform === "YouTube" && url) {
      try {
        const r = await fetch("/api/subtitles?" + new URLSearchParams({ url }));
        const d = await jsonOrEmpty(r);
        if (r.ok && d.source && d.source.cues.length) { cues = d.source.cues; srcLang = d.source.lang; }
      } catch {}
    }
    let det = null;
    const forcedLang = $("wf-src-lang").value;
    if (forcedLang) {
      det = { lang: forcedLang, by: "bạn chọn" };
    } else if (sttReady(dub.status)) {
      try {
        const r = await fetch("/api/stt/detect", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(analysisSources(a)) });
        const d = await jsonOrEmpty(r);
        if (r.ok && d.lang) det = { lang: d.lang.split("-")[0], by: "âm thanh", p: d.p };
      } catch {}
    }
    if (!det && srcLang) det = { lang: srcLang.split("-")[0], by: "phụ đề" };
    if (!det) {
      const g = guessLangFromText(`${a.title || ""} ${a.description || ""}`);
      if (g) det = { lang: g, by: "tiêu đề/mô tả (chỉ là ước đoán)" };
    }
    const known = det ? det.lang : null;
    const isVi = known === "vi";
    // Video tiếng Trung (hoặc không rõ nhưng đến từ nền tảng Trung Quốc): bỏ tiếng gốc, thay bằng tiếng Việt
    const dropOrig = known ? ["zh", "yue"].includes(known) : isCnPlatform(a.platform);
    wfStep(1, "done", det ? `${langLabel(det.lang)} · theo ${det.by}${det.p ? `, tin cậy ${Math.round(det.p * 100)}%` : ""}${isVi ? ($("wf-vi-keep").checked ? " · video tiếng Việt: dùng luôn tiếng gốc làm tiếng mặc định" : " · video tiếng Việt: dùng tiếng lồng khác làm mặc định") : ""}` : "Không xác định được ngôn ngữ");
    // 3. Tên và mô tả tiếng Việt, tên file (video đã là tiếng Việt thì giữ nguyên)
    step = 2;
    wfStep(2, "run", "Đang dịch...");
    prog.set("Đang dịch tên và mô tả...");
    const meta = isVi ? { title: a.title || "", description: a.description || "" } : await wfTranslateMeta(a.title, a.description);
    const base = slugify(meta.title) || slugify(a.title || "") || "video";
    wf.info = { det, dropOrig, isVi, platform: a.platform, title: a.title || "", titleVi: meta.title, descOrig: a.description || "", descVi: meta.description, base, url,
                hardSubs: $("wf-hardsub").checked, hardSubLang: $("wf-hardsub").checked ? $("wf-hardsub-lang").value || null : null, coverSubs: !!wfCoverBody() };
    if (a.libItem) Object.assign(wf.info, { libId: a.libItem.id, libSplit: !!a.libItem.split });   // để chạy tiếp từ Kho
    wfStep(2, "done", base);
    // 4. Lời gốc → dịch → lồng tiếng
    step = 3;
    // Video đã là tiếng Việt mà vẫn chọn "vi": server không lồng mà xuất luôn mp3 + phụ đề của tiếng gốc
    const targets = isVi ? [...langs] : viFirst(langs, dropOrig);
    // Video tiếng Việt: mặc định giữ tiếng gốc; bỏ tick thì một ngôn ngữ lồng làm tiếng mặc định
    let defLang = null;
    if (isVi && !$("wf-vi-keep").checked) {
      defLang = $("wf-vi-default").value || targets.find((l) => l !== "vi") || null;
      if (defLang && !targets.includes(defLang)) targets.unshift(defLang);
    }
    wf.info.defLang = defLang;
    if (!cues && !sttReady(dub.status)) throw new Error("Video không có phụ đề và máy chưa có bộ nhận dạng giọng nói (xem docs/tinh-nang.md, mục Lồng tiếng).");
    if ($("wf-review").checked) {
      // Duyệt phụ đề gốc: nếu chưa có thì nhận dạng giọng nói trước, rồi chờ người dùng sửa xong mới dịch và lồng tiếng
      if (!cues) {
        wfStep(3, "run", "Đang nhận dạng giọng nói để duyệt...");
        prog.set("Đang nhận dạng giọng nói...");
        const sr = await fetch("/api/stt/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(analysisSources(a)) });
        const sj = await jsonOrEmpty(sr);
        if (!sr.ok) throw new Error(typeof sj.detail === "string" ? sj.detail : "Không bắt đầu được nhận dạng giọng nói");
        wf.sttJobId = sj.id;
        const sd = await pollJob(sj.id, { set: (t, p) => { prog.set(t, p); wfStep(3, "run", stripPct(t), p); } }, () => wf.cancelled);
        wf.sttJobId = null;
        cues = sd.result.cues;
        srcLang = (sd.result.lang || "").split("-")[0] || srcLang;
        if (!cues.length) throw new Error("Không nhận dạng được lời nào trong video này.");
      }
      wfStep(3, "run", "Chờ bạn duyệt phụ đề gốc...");
      prog.set("Chờ bạn duyệt phụ đề gốc...");
      cues = await wfrAsk(cues, srcLang || known, a.title);
    }
    const render = $("wf-render").checked;
    if (dropOrig) wfStep(3, "run", "Video tiếng Trung: sẽ bỏ tiếng gốc, thay bằng tiếng Việt...");
    const body = {
      ...analysisSources(a),
      cues,
      src_lang: srcLang || known,
      langs: targets,
      gender: document.querySelector('input[name="wf-gender"]:checked').value,
      voices: settings.voices,
      rate: settings.rate,
      keep_original: !dropOrig,
      make_zip: true,
      srt_facebook: settings.fbSrt,
      render,
      default_lang: defLang,
      export_srt: $("wf-srt").checked,
      burn_subs: render && $("wf-burn").checked,
      cover_subs: wfCoverBody(),
      sub_style: subStyleBody(),
      genre: settings.genre || null,
      style_note: settings.styleNote || null,
      music: wf.music ? { kind: "upload", ref: wf.music.id } : null,
      music_volume: settings.musicVol,
      orig_volume: settings.origVol,
      duck: settings.duck,
      duration: a.duration || null,
      name: base,
      meta: wf.info,
    };
    wfStep(3, "run", "Đang bắt đầu...");
    const jr = await fetch("/api/dub/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const job = await jsonOrEmpty(jr);
    if (!jr.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không tạo được tác vụ lồng tiếng");
    wf.jobId = job.id;
    try { localStorage.setItem(WF_JOB_KEY, JSON.stringify({ id: job.id })); } catch {}
    await Promise.all(dups.map((d) => fetch(`/api/dub/jobs/${d.id}`, { method: "DELETE" }).catch(() => {})));
    wfLoadHistory();
    $("wf-pause").hidden = false;
    const st = await pollJob(job.id, { set: (t, p) => { prog.set(t, p); wfStep(3, "run", stripPct(t), p); } }, () => wf.cancelled);
    wfStep(3, "done", `${st.result.langs.length} ngôn ngữ, ${st.result.lines} dòng`);
    wf.result = st;
    renderWfResult();
    prog.end("Quy trình hoàn tất");
    if (!src.quiet && (st.files || []).some((f) => f.key === "video")) await wfOpenEditor();   // tự mở chỉnh sửa
    return { ok: true, jobId: job.id };
  } catch (e) {
    prog.fail();
    const jid = wf.jobId;
    if (step === 3 && jid) {
      wfEndNote(jid, e.message, await wfShowPartial(jid));
    } else {
      wfStep(step, "error", "");
      setWfError(e.message);
    }
    return { ok: false, error: e.message, jobId: jid };
  } finally {
    wf.busy = false;
    wf.jobId = wf.sttJobId = null;
    wfrClose();
    wfLoadHistory();
    wfqLoad();      // dấu quy trình của video trong Kho vừa đổi ở server
    $("wf-run").disabled = false;
    $("wf-cancel").hidden = true;
    wfPauseReset();
  }
}
// Tác vụ lồng tiếng lưu ở server (data/edit/jobs): mở lại trang vẫn thấy tiến độ và các ngôn ngữ đã xong
// Huỷ hoặc tạm dừng không phải lỗi: hiện trung tính (không tô đỏ). js là trạng thái tác vụ từ server (có can_resume)
function wfEndNote(id, msg, js) {
  const paused = msg === "Đã tạm dừng", cancelled = msg === "Đã huỷ";
  if (paused || cancelled) wfStep(3, "pending", msg); else wfStep(3, "error", "");
  setWfError(paused || cancelled ? "" : msg);
  const hasLangs = !!(wf.result && wf.result.result && wf.result.result.langs.length);
  const canResume = !!(js && js.can_resume);
  if (!canResume && !(cancelled && !hasLangs)) return;
  const box = document.createElement("div");
  box.className = "wf-empty";
  const t = document.createElement("span");
  t.className = "hint";
  t.textContent = canResume
    ? (hasLangs ? "Đã giữ các ngôn ngữ đã xong. Có thể chạy tiếp phần còn lại, kể cả hôm khác." : "Đã giữ lời gốc. Có thể chạy tiếp, không cần nhận dạng giọng nói lại.")
    : "Quy trình đã dừng, chưa có ngôn ngữ nào hoàn tất.";
  const acts = document.createElement("div");
  acts.className = "wf-empty-acts";
  if (canResume) {
    const go = document.createElement("button");
    go.type = "button";
    go.className = "btn small";
    go.textContent = "Chạy tiếp";
    go.addEventListener("click", () => wfResume(id, go));
    acts.appendChild(go);
  }
  const del = document.createElement("button");
  del.type = "button";
  del.className = "btn secondary small";
  del.textContent = "Xoá quy trình này";
  del.addEventListener("click", () => wfPurge(id));
  acts.appendChild(del);
  box.append(t, acts);
  $("wf-result").appendChild(box);
}
function wfPauseReset() {
  $("wf-pause").hidden = true;
  $("wf-pause").disabled = false;
  $("wf-pause").querySelector("span").textContent = "Tạm dừng";
}
$("wf-pause").addEventListener("click", () => {
  if (!wf.jobId) return;
  $("wf-pause").disabled = true;
  $("wf-pause").querySelector("span").textContent = "Đang dừng...";
  fetch(`/api/dub/jobs/${wf.jobId}/pause`, { method: "POST" }).catch(() => {});
});
// Chạy tiếp tác vụ đã dừng: phân tích lại link để lấy nguồn video mới (link tải cũ đã hết hạn)
async function wfResume(id, btn) {
  if (wf.busy) return;
  const url = (wf.info && wf.info.url) || $("wf-url").value.trim();
  const libId = wf.info && wf.info.libId;
  if (!url && !libId) return toast("Quy trình cũ không lưu link, hãy dán lại link rồi chạy lại");
  btn.disabled = true;
  setWfError("");
  wfStep(3, "run", libId ? "Đang đọc lại video trong Kho..." : "Đang lấy thông tin lại link...");
  try {
    let sources;
    if (libId) {
      sources = librarySources({ id: libId, split: !!wf.info.libSplit });   // file trong Kho không hết hạn như link tải
    } else {
      wfAnalysis = null;
      const a = await wfAnalyze(url);
      if (!(a.proxy_url || (a.split && a.split.video.proxy_url))) throw new Error("Chỉ chạy được khi dùng trên máy cá nhân (cần tải qua server).");
      sources = analysisSources(a);
    }
    const res = await fetch(`/api/dub/jobs/${id}/resume`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(sources) });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chạy tiếp được");
  } catch (e) {
    btn.disabled = false;
    wfStep(3, "pending", "Đã tạm dừng");
    return setWfError(e.message);
  }
  $("wf-result").textContent = "";
  wf.result = null;
  await wfFollow(id);
}
async function wfShowPartial(id) {
  try {
    const res = await fetch(`/api/edit/jobs/${id}`);
    if (!res.ok) return;
    const st = await res.json();
    if (!st.result || !st.result.langs.length || !wf.info) return st;
    wf.result = st;
    renderWfResult();
    return st;
  } catch { return null; }
}
