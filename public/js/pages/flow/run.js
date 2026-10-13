// Tab Quy trình 1: kiểm tra trùng và chạy từng video (wfRun, wfRunOne), tạm dừng và tiếp tục.
// Giao diện chỉ điều phối và hiện tiến độ. Mọi quyết định (lời gốc từ đâu, ngôn ngữ nói, bỏ tiếng gốc hay không, danh sách
// ngôn ngữ đích, dịch tên/mô tả) do server làm bằng đúng các hàm của quy trình theo lịch (backend/services/workflows.py):
//   POST /api/library/{id}/transcript → tác vụ lấy lời gốc (bản đã lưu, phụ đề YouTube, nhận dạng giọng nói)
//   POST /api/library/{id}/process    → quyết định + tạo tác vụ lồng tiếng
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
           duration: q.duration || null, thumbnail: q.has_thumb ? `/api/library/${encodeURIComponent(q.id)}/thumb` : "", proxy_url: "", split: null };
}

// Lưu một link vào Kho (đã có thì dùng mục có sẵn) để xử lý như mọi mục Kho. Trả chi tiết mục (kèm mô tả).
async function wfSaveToLibrary(url, prog) {
  const res = await fetch("/api/library", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được link vào Kho");
  let id = d.item && d.item.id;
  if (d.status !== "exists") {
    wf.saveJobId = d.job_id;
    try {
      for (;;) {
        await new Promise((r) => setTimeout(r, 800));
        if (wf.cancelled) throw new Error("Đã huỷ");
        const st = await jsonOrEmpty(await fetch(`/api/library/jobs/${encodeURIComponent(d.job_id)}`));
        if (!st.status) throw new Error("Tác vụ lưu video vào Kho đã bị xoá");
        if (st.status === "error") throw new Error(st.error || "Không lưu được video vào Kho");
        if (st.status === "cancelled") throw new Error("Đã huỷ");
        if (st.status === "done") { id = st.item && st.item.id; break; }
        prog.set(`Đang lưu video vào Kho${st.percent ? " " + Math.round(st.percent) + "%" : ""}`, st.percent || null);
      }
    } finally {
      wf.saveJobId = null;
    }
  }
  const detail = id ? await wfqDetail(id) : null;
  if (!detail) throw new Error("Không đọc được video vừa lưu trong Kho");
  return detail;
}

const WF_CUES_BY = { saved: "bản đã lưu", subtitles: "phụ đề có sẵn", asr: "nhận dạng giọng nói" };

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
    // 1. Nguồn: mục trong Kho (link thì lưu vào Kho trước, rồi xử lý như mọi mục Kho)
    wfStep(0, "run", src.lib ? "Đang đọc video trong Kho..." : "Đang lưu video vào Kho...");
    const item = src.lib || await wfSaveToLibrary(url, prog);
    const a = wfLibraryAnalysis(item);
    wfShowPreview(a);
    wfStep(0, "done", `${a.platform} · ${a.title || "(không có tiêu đề)"}`);
    // 2. Lời gốc và ngôn ngữ nói: server lấy (bản đã lưu → phụ đề YouTube → nhận dạng giọng nói), tiến độ qua tác vụ
    step = 1;
    wfStep(1, "run", "Đang lấy lời gốc và nghe ngôn ngữ...");
    prog.set("Đang lấy lời gốc của video...");
    const tr = await fetch(`/api/library/${encodeURIComponent(item.id)}/transcript`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ src_lang: $("wf-src-lang").value || null }),
    });
    const tj = await jsonOrEmpty(tr);
    if (!tr.ok) throw new Error(typeof tj.detail === "string" ? tj.detail : "Không bắt đầu được việc lấy lời gốc");
    wf.sttJobId = tj.id;
    const td = await pollJob(tj.id, { set: (t, p) => { prog.set(t, p); wfStep(1, "run", stripPct(t), p); } }, () => wf.cancelled);
    wf.sttJobId = null;
    let cues = td.result.cues;
    const cuesLang = (td.result.lang || "").split("-")[0] || null;
    wfStep(1, "done", `${cuesLang ? langLabel(cuesLang) : "Chưa rõ ngôn ngữ"} · lời gốc từ ${WF_CUES_BY[td.result.by] || td.result.by}`);
    if ($("wf-review").checked) {
      // Duyệt phụ đề gốc: chờ người dùng sửa xong mới dịch và lồng tiếng
      step = 3;
      wfStep(3, "run", "Chờ bạn duyệt phụ đề gốc...");
      prog.set("Chờ bạn duyệt phụ đề gốc...");
      cues = await wfrAsk(cues, cuesLang, a.title);
    }
    // 3. Server quyết định ngôn ngữ nguồn, tiếng gốc, danh sách ngôn ngữ đích, dịch tên và mô tả rồi tạo tác vụ lồng tiếng
    step = 2;
    wfStep(2, "run", "Đang dịch...");
    prog.set("Đang dịch tên và mô tả...");
    const pr = await fetch(`/api/library/${encodeURIComponent(item.id)}/process`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        options: wfAutoOptions(), cues, cues_lang: cuesLang, cues_by: td.result.by,
        music: wf.music ? { kind: "upload", ref: wf.music.id } : null, music_volume: settings.musicVol,
      }),
    });
    const pj = await jsonOrEmpty(pr);
    if (!pr.ok) throw new Error(typeof pj.detail === "string" ? pj.detail : "Không tạo được tác vụ lồng tiếng");
    wf.info = pj.info;
    const det = wf.info.det;
    const isVi = !!wf.info.isVi;
    wfStep(1, "done", det ? `${langLabel(det.lang)} · theo ${det.by}${det.p ? `, tin cậy ${Math.round(det.p * 100)}%` : ""}${isVi ? ($("wf-vi-keep").checked ? " · video tiếng Việt: dùng luôn tiếng gốc làm tiếng mặc định" : " · video tiếng Việt: dùng tiếng lồng khác làm mặc định") : ""}` : "Không xác định được ngôn ngữ");
    wfStep(2, "done", wf.info.base);
    // 4. Lồng tiếng: tác vụ đã chạy ở server, theo dõi tiến độ
    step = 3;
    wf.jobId = pj.id;
    try { localStorage.setItem(WF_JOB_KEY, JSON.stringify({ id: pj.id })); } catch {}
    if (wf.info.dropOrig) wfStep(3, "run", "Video tiếng Trung: sẽ bỏ tiếng gốc, thay bằng tiếng Việt...");
    else wfStep(3, "run", "Đang bắt đầu...");
    await Promise.all(dups.map((d) => fetch(`/api/dub/jobs/${d.id}`, { method: "DELETE" }).catch(() => {})));
    wfLoadHistory();
    $("wf-pause").hidden = false;
    const st = await pollJob(pj.id, { set: (t, p) => { prog.set(t, p); wfStep(3, "run", stripPct(t), p); } }, () => wf.cancelled);
    wfStep(3, "done", `${st.result.langs.length} ngôn ngữ, ${st.result.lines} dòng`);
    wf.result = st;
    renderWfResult();
    prog.end("Quy trình hoàn tất");
    if (!src.quiet && (st.files || []).some((f) => f.key === "video")) await wfOpenEditor();   // tự mở chỉnh sửa
    return { ok: true, jobId: pj.id };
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
    wf.jobId = wf.sttJobId = wf.saveJobId = null;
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
