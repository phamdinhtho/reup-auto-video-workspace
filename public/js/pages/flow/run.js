// Tab Quy trình 1: kiểm tra trùng và chạy từng video (wfRun, wfRunOne), tạm dừng và tiếp tục.
// Giao diện chỉ điều phối và hiện tiến độ. Mọi quyết định (lời gốc từ đâu, ngôn ngữ nói, bỏ tiếng gốc hay không, danh sách
// ngôn ngữ đích, dịch tên/mô tả) do server làm bằng đúng các hàm của quy trình theo lịch (backend/services/tu_dong_hoa/quy_trinh.py):
//   POST /api/library/{id}/transcript → tác vụ lấy lời gốc (bản đã lưu, phụ đề YouTube, nhận dạng giọng nói); video có phụ đề
//                                       in trên hình thì đi POST /api/library/{id}/ocr (DeepSeek đọc chữ trên hình) thay thế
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
  if (!wfTypedUrl() && wfqPending().length) return wfRunQueue();
  return wfRunOne({ url: $("wf-url").value.trim() });
}

// Giống một lần phân tích link nhưng nguồn là mục trong Kho: không gọi nền tảng, đọc file trong thư mục kho
function wfLibraryAnalysis(q) {
  return { libItem: q, platform: q.platform || "", title: q.title || "", description: q.description || "",
           duration: q.duration || null, thumbnail: q.has_thumb ? `/api/library/${encodeURIComponent(q.id)}/thumb` : "", proxy_url: "", split: null };
}

// Lấy lời gốc bằng AI (server: bản đã lưu, phụ đề có sẵn, Meta AI nghe video; whisper tại máy đã tắt). Không có đường lui sang
// nhận dạng tại máy, nên chỉ có hạn chờ: không có tiến triển nào quá WF_META_STALL_MS (cửa sổ Meta treo, mất kết nối) thì dừng
// tác vụ và báo lỗi rõ ràng để chạy lại; kết quả Meta AI đã lưu thì lần chạy lại dùng ngay.
const WF_META_STALL_MS = 240000;
async function wfTranscribeWatched(item, hooks) {
  let stalled = false, last = Date.now(), lastKey = "";
  const watched = {
    ...hooks,
    set: (t, p) => { const k = `${t}|${p}`; if (k !== lastKey) { lastKey = k; last = Date.now(); } hooks.set(t, p); },
  };
  const dog = setInterval(() => {
    if (!wf.sttJobId || Date.now() - last < WF_META_STALL_MS) return;
    stalled = true;
    fetch(`/api/edit/jobs/${wf.sttJobId}`, { method: "DELETE" }).catch(() => {});   // dừng tác vụ đang treo
  }, 5000);
  try {
    return await libraryTranscript(item.id, { srcLang: $("wf-src-lang").value || null }, watched);
  } catch (e) {
    if (stalled && !wf.cancelled) throw new Error(`Meta AI không phản hồi sau ${WF_META_STALL_MS / 60000} phút. Bấm chạy lại để thử tiếp (phần đã xong được giữ).`);
    throw e;
  } finally {
    clearInterval(dog);
  }
}

const WF_CUES_BY = { saved: "bản đã lưu", subtitles: "phụ đề có sẵn", asr: "nhận dạng giọng nói", ocr: "chữ in trên hình", meta: "Meta AI nghe video" };

// Đọc chữ trên hình thay cho nghe giọng: tick "có phụ đề in trên hình" ở form HOẶC video có thông số đó trong Kho (cùng cách
// server `effective_options` gộp hai nguồn) thì lời gốc lấy từ chữ đó (qua DeepSeek)
const wfUseOcr = (item) => $("wf-hardsub").checked || !!(item && item.hard_subs);
// Ngôn ngữ nói gửi cho Meta AI: ngôn ngữ nói đã chọn, hoặc tiếng Trung với nền tảng Trung Quốc, còn lại để Meta tự nhận
function wfMetaLang(platform) {
  const picked = $("wf-src-lang").value;
  if (picked) return picked.split("-")[0];
  return ["Douyin", "Bilibili", "Kuaishou"].includes(platform) ? "zh" : null;
}
// Ngôn ngữ chữ trên hình: người dùng chọn ở form, hoặc đặt riêng cho video, hoặc ngôn ngữ nói đã chọn, hoặc tiếng Trung với các
// nền tảng Trung Quốc; còn lại để AI tự nhận
function wfOcrLang(platform, item) {
  const picked = $("wf-hardsub-lang").value || (item && item.hard_sub_lang) || $("wf-src-lang").value;
  if (picked) return picked.split("-")[0];
  return ["Douyin", "Bilibili", "Kuaishou"].includes(platform) ? "zh" : null;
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
    if (!(await confirmDialog(`Link này đã có quy trình lúc ${fmtTime(d.created)} (${state}, ${d.langs} ngôn ngữ${more}).\nChạy lại sẽ xoá bản cũ để đỡ tốn dung lượng. Chọn "Không chạy" để mở bản cũ trong Lịch sử (chạy tiếp được nếu đang tạm dừng).`,
      { title: "Link này đã có quy trình", ok: "Chạy lại và xoá bản cũ", cancel: "Không chạy" }))) return;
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
  for (let i = 0; i < $("wf-steps").children.length; i++) wfStep(i, "pending", "");
  wf.dubStep = WF_STEP.TRANSLATE;
  const prog = wfProgress.start("Đang chạy quy trình...");
  let step = 0;
  try {
    await wfPreflight(() => wf.cancelled);     // bắt buộc: DeepSeek, Gemini, Meta AI đều kết nối được rồi mới chạy
    // 1. Nguồn: mục trong Kho (link thì lưu vào Kho trước, rồi xử lý như mọi mục Kho)
    wfStep(0, "run", src.lib ? "Đang đọc video trong Kho..." : "Đang lưu video vào Kho...");
    const item = src.lib || await librarySaveLink(url, { prog, isCancelled: () => wf.cancelled, onJob: (id) => { wf.saveJobId = id; } });
    wfq.focus = item.id;                 // dải công đoạn theo dõi video này cả khi đã xong
    wfqLoad();                           // đọc Kho ngay và đọc lại mỗi 4 giây trong lúc chạy để dải công đoạn chạy theo
    const a = wfLibraryAnalysis(item);
    wfShowPreview(a);
    wfStep(0, "done", `${a.platform} · ${a.title || "(không có tiêu đề)"}`);
    // 2. Lời gốc và ngôn ngữ nói: server lấy (bản đã lưu → phụ đề YouTube → nhận dạng giọng nói), tiến độ qua tác vụ
    step = 1;
    const useOcr = wfUseOcr(item);
    $("wf-steps").children[WF_STEP.REVIEW].hidden = !($("wf-review").checked || useOcr);   // bước duyệt chỉ hiện khi bật
    wfStep(1, "run", useOcr ? "Đang đọc chữ in trên hình..." : "Đang lấy lời gốc (phụ đề có sẵn hoặc Meta AI nghe video)...");
    prog.set(useOcr ? "Đang đọc chữ in trên hình bằng DeepSeek..." : "Đang lấy lời gốc của video...");
    const hooks = {
      set: (t, p) => { prog.set(t, p); wfStep(1, "run", stripPct(t), p); },
      isCancelled: () => wf.cancelled, onJob: (id) => { wf.sttJobId = id; },
    };
    const td = useOcr
      ? await libraryOcr(item.id, { position: (item.hard_subs && item.hard_sub_pos) || $("wf-ocr-pos").value, lang: wfOcrLang(a.platform, item) }, hooks)
      : await wfTranscribeWatched(item, hooks);
    let cues = td.cues;
    const cuesLang = (td.lang || "").split("-")[0] || null;
    wfStep(1, "done", `${cuesLang ? langLabel(cuesLang) : "Chưa rõ ngôn ngữ"} · lời gốc từ ${WF_CUES_BY[td.by] || td.by}${td.failed ? ` · ${td.failed} lần đọc lỗi nên một đoạn bị thiếu, hãy kiểm tra ở bước duyệt` : ""}`);
    if ($("wf-review").checked || useOcr) {      // chữ đọc từ hình có thể sai: luôn dừng cho người dùng duyệt
      // Duyệt phụ đề gốc: chờ người dùng sửa xong mới dịch và lồng tiếng
      step = WF_STEP.REVIEW;
      wfStep(WF_STEP.REVIEW, "run", "Chờ bạn duyệt phụ đề gốc...");
      prog.set("Chờ bạn duyệt phụ đề gốc...");
      cues = await wfrAsk(cues, cuesLang, a.title);
      wfStep(WF_STEP.REVIEW, "done", "Đã duyệt");
    }
    // 3. Server quyết định ngôn ngữ nguồn, tiếng gốc, danh sách ngôn ngữ đích, dịch tên và mô tả rồi tạo tác vụ lồng tiếng
    step = WF_STEP.META;
    // Lời gốc đã cho biết ngôn ngữ nói thì bước này xong ngay (server chỉ xác nhận lại bên dưới); chỉ chạy khi chưa rõ
    if (cuesLang) wfStep(WF_STEP.LANG, "done", `${langLabel(cuesLang)} · theo lời gốc`);
    else wfStep(WF_STEP.LANG, "run", "Chưa rõ ngôn ngữ, đang xác định...");
    wfStep(WF_STEP.META, "run", "Đang dịch tên và mô tả...");
    prog.set("Đang dịch tên và mô tả...");
    const pj = await libraryProcess(item.id, {
      options: wfAutoOptions(), cues, cues_lang: cuesLang, cues_by: td.by,
      music: wf.music ? { kind: "upload", ref: wf.music.id } : null, music_volume: settings.musicVol,
    });
    wf.info = pj.info;
    const det = wf.info.det;
    const isVi = !!wf.info.isVi;
    wfStep(WF_STEP.LANG, "done", det ? `${langLabel(det.lang)} · theo ${det.by}${det.p ? `, tin cậy ${Math.round(det.p * 100)}%` : ""}${isVi ? ($("wf-vi-keep").checked ? " · video tiếng Việt: dùng luôn tiếng gốc làm tiếng mặc định" : " · video tiếng Việt: dùng tiếng lồng khác làm mặc định") : ""}` : "Không xác định được ngôn ngữ");
    wfStep(WF_STEP.META, "done", wf.info.base + (wf.info.metaCached ? " · dùng bản dịch đã lưu" : ""));
    // 4. Lồng tiếng: tác vụ đã chạy ở server, theo dõi tiến độ
    step = WF_STEP.TRANSLATE;
    wf.dubStep = WF_STEP.TRANSLATE;
    wf.jobId = pj.id;
    try { localStorage.setItem(WF_JOB_KEY, JSON.stringify({ id: pj.id })); } catch {}
    if (wf.info.dropOrig) wfStep(WF_STEP.TRANSLATE, "run", "Video tiếng Trung: sẽ bỏ tiếng gốc, thay bằng tiếng Việt...");
    else wfStep(WF_STEP.TRANSLATE, "run", "Đang bắt đầu...");
    await Promise.all(dups.map((d) => fetch(`/api/dub/jobs/${d.id}`, { method: "DELETE" }).catch(() => {})));
    wfLoadHistory();
    $("wf-pause").hidden = false;
    const st = await pollJob(pj.id, { set: (t, p) => { prog.set(t, p); wfDubProgress(t, p); } }, () => wf.cancelled);
    wfDubDone(`${st.result.langs.length} ngôn ngữ, ${st.result.lines} dòng`);
    wfStep(WF_STEP.DONE, "done", "Đã lồng tiếng xong, tải về hoặc làm ảnh bìa ở bước kế tiếp");
    wf.result = st;
    renderWfResult();
    prog.end("Quy trình hoàn tất");
    if (!src.quiet && window.autoreupNotify) autoreupNotify("✅ Quy trình xong", (wf.info && wf.info.base) || "", false);   // hàng đợi báo một lần ở cuối
    if (!src.quiet && (st.files || []).some((f) => f.key === "video")) await wfOpenEditor();   // tự mở chỉnh sửa
    return { ok: true, jobId: pj.id };
  } catch (e) {
    prog.fail();
    if (!src.quiet && window.autoreupNotify && e.message !== "Đã huỷ" && e.message !== "Đã tạm dừng") autoreupNotify("❌ Quy trình lỗi", e.message, true);
    const jid = wf.jobId;
    if (step >= WF_STEP.TRANSLATE && jid) {
      wfEndNote(jid, e.message, await wfShowPartial(jid));
    } else {
      if (!e.preflight) {     // lỗi kiểm tra kết nối đã hiện ở từng công cụ, không tính là lỗi của bước nào
        const lis = [...$("wf-steps").children];
        lis.forEach((li, i) => { if (i !== step && li.dataset.state === "run") wfStep(i, "pending", ""); });   // không để bước khác quay mãi
        wfStep(step, "error", e.message);   // lý do hiện ngay dưới tên bước lỗi
      }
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
  const at = wf.dubStep || WF_STEP.TRANSLATE;          // bước con của lồng tiếng đang dở
  if (paused || cancelled) wfStep(at, "pending", msg); else wfStep(at, "error", msg);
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
  wfStep(wf.dubStep || WF_STEP.TRANSLATE, "run", libId ? "Đang đọc lại video trong Kho..." : "Đang lấy thông tin lại link...");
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
    wfStep(wf.dubStep || WF_STEP.TRANSLATE, "pending", "Đã tạm dừng");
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
