// Trình chỉnh sửa: đồng bộ form, khởi tạo tab, chạy tác vụ chỉnh sửa (runEdit) và hiện kết quả.
/* --- Form chung --- */
function refreshEditForm() {
  const a = lastAnalysis;
  const yt = ed.source === "analysis" && a && a.platform === "YouTube";
  const canStt = (ed.source === "analysis" || ed.source === "upload" || ed.source === "library") && sttReady(dub.status);
  for (const o of $("e-sub-src").options) {
    if (o.value === "vi" || o.value === "src") o.disabled = !yt;
    if (o.value === "stt") o.disabled = !canStt;
  }
  if (!yt && ["vi", "src"].includes($("e-sub-src").value)) $("e-sub-src").value = ed.source === "subs" ? "file" : "none";
  if (!canStt && $("e-sub-src").value === "stt") $("e-sub-src").value = ed.source === "subs" ? "file" : "none";
  const choice = $("e-sub-src").value;
  $("e-sub-file").style.display = choice === "file" ? "block" : "none";
  $("e-sub-load").style.display = choice === "none" ? "none" : "";
  const audioOnly = $("e-output").value !== "mp4" || ed.source === "subs";
  for (const r of document.querySelectorAll('input[name="e-submode"]')) {
    r.disabled = r.value !== "file" && (audioOnly || (r.value === "burn" && !(edStatus && edStatus.burn)));
  }
  if (document.querySelector('input[name="e-submode"]:checked')?.disabled) {
    document.querySelector('input[name="e-submode"][value="file"]').checked = true;
  }
  $("e-burn-note").textContent = edStatus && !edStatus.burn && ed.cues.length
    ? "Phụ đề cứng cần ffmpeg có libass; ffmpeg trên máy bạn chưa có nên chỉ dùng phụ đề mềm hoặc xuất file .srt riêng."
    : "";
  if (typeof edSyncBurnPos === "function") edSyncBurnPos();                 // chế độ phụ đề có thể vừa bị khoá/đổi ở trên
  $("e-output").parentElement.style.display = ed.source === "subs" ? "none" : "";
  $("e-precise").parentElement.style.display = ed.source === "subs" ? "none" : "";
  if (typeof edSyncFormatUi === "function") edSyncFormatUi();
}
for (const id of ["e-output", "e-sub-src"]) $(id).addEventListener("change", refreshEditForm);

async function initEditTab() {
  await loadEditStatus();
  if (!dub.status) await loadDubStatus();
  $("e-off").style.display = edStatus.enabled ? "none" : "block";
  $("e-form").style.display = edStatus.enabled ? "" : "none";
  if (!edStatus.enabled) return;
  if (!ed.source) {
    if (lastAnalysis) useAnalysisSource();
    else $("pv-empty").textContent = "Chọn nguồn ở phía trên: video vừa lấy thông tin, tải file lên, hoặc chỉ phụ đề.";
  }
  renderTimeline();
  refreshEditForm();
  autoLoadLogo();
}

/* --- Xuất --- */
function setEditBusy(busy) {
  ed.busy = busy;
  $("e-run").disabled = busy;
  $("e-cancel").style.display = busy ? "" : "none";
}

async function runEdit() {
  setEditError("");
  $("e-result").style.display = "none";
  const a = lastAnalysis;
  const subsOnly = ed.source === "subs";
  if (!ed.source) return setEditError("Hãy chọn nguồn trước.");
  edPause();
  const prog = exportProgress.start("Đang chuẩn bị...");
  $("e-pbar").scrollIntoView({ block: "nearest", behavior: "smooth" });
  setEditBusy(true);
  ed.cancelled = false;
  try {
    const body = {
      name: $("e-name").value.trim() || "video",
      start: ed.start,
      end: ed.end >= ed.duration - 0.05 ? null : ed.end,
      duration: ed.duration || null,
      output: subsOnly ? "srt" : $("e-output").value,
      precise: $("e-precise").checked,
      mute: ed.mute,
    };
    if (ed.mute && body.output !== "mp4" && !subsOnly) throw new Error("Đang bỏ âm thanh nên không thể xuất mp3/m4a. Hãy bật lại âm thanh hoặc xuất mp4.");
    if (ed.source === "analysis") {
      if (a.split) {
        body.video = { kind: "token", ref: a.split.video.proxy_url };
        body.audio = { kind: "token", ref: ed.altAudio || a.split.audio.proxy_url };
      } else {
        body.video = { kind: "token", ref: a.proxy_url };
        if (ed.altAudio) body.audio = { kind: "token", ref: ed.altAudio };
      }
    } else if (ed.source === "upload") {
      body.video = { kind: "upload", ref: ed.upload.id };
      const markItem = ed.markItem && ed.markItem();
      if (markItem) body.mark_item = markItem;
    } else if (ed.source === "library") {
      body.video = { kind: "library", ref: ed.libItem.id };
      if (ed.libItem.split) body.audio = { kind: "library", ref: ed.libItem.id, track: "audio" };   // hình và tiếng lưu riêng
      body.save_to_library = $("e-save-lib").checked;
    }
    if (!subsOnly) {   // khung hình xuất theo nền tảng (chỉ có ở trang Chỉnh sửa, ở Quy trình giữ nguyên)
      body.format = $("e-format").value;
      body.fit = $("e-fit").value;
      const split = Number($("e-split").value) || 0;
      if (split && body.output === "mp4") {
        const mode = ed.cues.length ? eSubMode() : "";
        if (mode === "soft" || mode === "file") {
          throw new Error("Chia thành nhiều phần chỉ dùng với phụ đề cứng (in lên hình) hoặc không phụ đề. Hãy đổi cách dùng phụ đề hoặc bỏ chia phần.");
        }
        body.split_seconds = split;
      }
    }
    if (ed.cues.length) {
      body.subtitles = { mode: subsOnly ? "file" : eSubMode(), lang: ed.cueLang, facebook_name: settings.fbSrt, cues: ed.cues };
      if (body.subtitles.mode === "burn") body.subtitles.style = subStyleBody();
    }
    else if ($("e-sub-src").value !== "none" || subsOnly) throw new Error("Chưa có phụ đề: hãy bấm \"Lấy phụ đề\" trước.");
    else if (!subsOnly && body.output === "mp4" && eSubMode() === "burn") {   // chọn in phụ đề mà chưa có dòng nào: báo rõ, không xuất im lặng bản không có phụ đề
      throw new Error("Chưa có phụ đề để in lên hình: chọn nguồn phụ đề rồi bấm \"Lấy phụ đề\" (hoặc chọn file .srt) trước khi xuất.");
    }
    if (ed.logo && body.output === "mp4" && !subsOnly) {
      if (ed.logo.saved) ed.logo.id = await registerSavedLogo();
      body.logo = {
        source: { kind: "upload", ref: ed.logo.id },
        x: ed.logo.fx,
        y: ed.logo.fy,
        size: Number($("e-logo-size").value),
        opacity: Number($("e-logo-op").value) / 100,
      };
    }
    const wmf = wmFields();
    if (wmf.text && body.output === "mp4" && !subsOnly) {
      body.watermark = { ...wmf, x: wm.fx, y: wm.fy, size: Number($("e-wm-size").value), opacity: Number($("e-wm-op").value) / 100 };
    }
    if (ed.regions.length && body.output === "mp4" && !subsOnly) {
      body.regions = ed.regions.map((r) => ({ x: +r.x.toFixed(4), y: +r.y.toFixed(4), w: +r.w.toFixed(4), h: +r.h.toFixed(4), mode: r.mode, start: r.start || 0, end: r.end,
                                              ...(r.track && r.track.length ? { track: r.track } : {}) }));
    }
    prog.set("Đang xử lý bằng ffmpeg...");
    const res = await fetch("/api/edit/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    let job = {};
    try { job = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof job.detail === "string" ? job.detail : "Không tạo được tác vụ");
    ed.jobId = job.id;

    for (;;) {
      await new Promise((r) => setTimeout(r, 700));
      const st = await (await fetch(`/api/edit/jobs/${job.id}`)).json();
      if (st.status === "error") throw new Error(ed.cancelled ? "Đã huỷ" : st.error || "Xử lý lỗi");
      if (st.status === "done") {
        showEditResult(st);
        prog.end("Xử lý xong");
        return;
      }
      const pct = st.status === "running" && st.percent > 0 ? st.percent : null;
      prog.set(st.status === "queued" ? "Đang chờ đến lượt..." : `Đang xử lý bằng ffmpeg... ${pct != null ? Math.round(pct) + "%" : ""}`, pct);
    }
  } catch (e) {
    prog.fail();
    setEditError(e.message);
  } finally {
    setEditBusy(false);
    ed.jobId = null;
  }
}
$("e-run").addEventListener("click", runEdit);
$("e-cancel").addEventListener("click", () => {
  ed.cancelled = true;
  if (ed.jobId) fetch(`/api/edit/jobs/${ed.jobId}`, { method: "DELETE" }).catch(() => {});
});

function showEditResult(st) {
  $("e-result").style.display = "block";
  if (ed.onEdited) ed.onEdited(st);
  // Đang chỉnh sửa trong trang Quy trình và bản xuất đã hiện ở Xem trước/Tải xuống thì không lặp lại khung "Hoàn tất"
  $("e-result").classList.toggle("covered", !!(ed.isCovered && ed.isCovered(st)));
  const dl = $("e-dl");
  dl.href = `/api/edit/jobs/${st.id}/file`;
  dl.textContent = st.parts && st.parts.length ? `Tải tất cả ${st.parts.length} phần (${st.name})` : `Tải ${st.name}`;
  dl.setAttribute("download", st.name);
  const srt = $("e-dl-srt");
  srt.style.display = st.srt_name ? "" : "none";
  if (st.srt_name) {
    srt.href = `/api/edit/jobs/${st.id}/subtitles`;
    srt.textContent = `Tải ${st.srt_name}`;
    srt.setAttribute("download", st.srt_name);
  }
  const vid = st.video && st.video.width && st.video.height ? [st.video.width, st.video.height] : null;
  const res = vid ? `Độ phân giải ${resolutionLabel(vid[0], vid[1])}.${resolutionNote(vid, edSourceSize())} ` : "";
  const size = res + (st.size ? `Dung lượng ${(st.size / 1048576).toFixed(st.size > 10485760 ? 0 : 1)} MB. File được giữ trong 1 giờ.` : "");
  $("e-result-info").textContent = size;
  // Xuất chia phần: file chính là zip, kèm danh sách từng phần để tải riêng (đăng từng tập)
  const parts = $("e-parts");
  parts.textContent = "";
  parts.hidden = !(st.parts && st.parts.length);
  for (const x of st.parts || []) {
    const a = document.createElement("a");
    a.className = "dl";
    a.href = `/api/edit/jobs/${encodeURIComponent(st.id)}/part/${x.n}`;
    a.setAttribute("download", x.name);
    a.textContent = `Phần ${x.n} · ${edTime(x.start)} đến ${edTime(x.end)} · ${(x.size / 1048576).toFixed(1)} MB`;
    parts.appendChild(a);
  }
  // Xuất từ Kho: server đã đánh dấu "đã chỉnh sửa" và lưu thông số; hiện lại dấu mới ngay
  if (ed.source === "library" && ed.libItem && st.marked) {
    $("e-result-info").textContent = `${size} Đã đánh dấu video này là đã chỉnh sửa trong Kho và lưu thông số.`.trim();
    edFetchEdit(ed.libItem.id).then((edit) => edShowEdited(edit));
  } else if (ed.source === "library" && st.note) {
    $("e-result-info").textContent = `${size} ${st.note}`.trim();
  }
}
