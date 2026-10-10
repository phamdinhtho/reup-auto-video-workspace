/* Phụ đề và bản dịch tiếng Việt (YouTube) trong khung chi tiết video. */

let subsState = null;          // { v, data, tab }
const timeLabel = (sec) => formatDuration(Math.floor(sec));

function resetSubs(v, key) {
  subsState = null;
  $("dt-subs").style.display = key === "youtube" && v.url ? "" : "none";
  $("dt-subs-box").style.display = "none";
  $("st-list").textContent = "";
  const btn = $("dt-subs-btn");
  btn.style.display = "";
  btn.disabled = false;
  btn.textContent = "Phụ đề & bản dịch";
}

// Nội dung của từng tab: "src" = bản gốc, "vi" = tiếng Việt (có sẵn, hoặc dịch máy)
function subsTrack(tab) {
  const { data } = subsState;
  const srcIsVi = (data.source.lang || "").split("-")[0] === "vi";
  if (tab === "src") return { ...data.source, label: null };
  if (srcIsVi) return data.source;
  return data.vi || data.viMachine || null;
}

function renderSubs() {
  const { data, tab } = subsState;
  $("st-vi").setAttribute("aria-pressed", String(tab === "vi"));
  $("st-src").setAttribute("aria-pressed", String(tab === "src"));
  $("st-src").textContent = `Bản gốc (${langName(data.source.lang)})`;

  const track = subsTrack(tab);
  const list = $("st-list");
  list.textContent = "";
  $("st-srt").disabled = $("st-copy").disabled = !track;

  if (!track) {
    $("st-info").textContent = "Video chưa có phụ đề tiếng Việt.";
    const wrap = document.createElement("div");
    wrap.className = "cues-empty";
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn small";
    b.textContent = "Dịch sang tiếng Việt";
    b.addEventListener("click", translateSubs);
    wrap.appendChild(b);
    list.appendChild(wrap);
    return;
  }

  let info;
  if (tab === "src") {
    info = `Phụ đề ${langName(track.lang)}, ${track.kind === "manual" ? "do người đăng tải" : "tự động nhận dạng"}`;
  } else if (track.kind === "machine") {
    info = "Tiếng Việt dịch máy, có thể chưa chính xác" + (track.truncated ? ` (chỉ dịch ${track.cues.length} dòng đầu)` : "");
  } else {
    info = "Phụ đề tiếng Việt do người đăng tải";
  }
  $("st-info").textContent = `${info} · ${track.cues.length} dòng · bấm vào dòng để phát từ đó`;

  for (const [start, , text] of track.cues) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "cue";
    const t = document.createElement("span");
    t.className = "t";
    t.textContent = timeLabel(start);
    const x = document.createElement("span");
    x.textContent = text;
    row.append(t, x);
    row.addEventListener("click", () => startPlayer(start));
    list.appendChild(row);
  }
}

async function loadSubs() {
  const v = detailCtx && detailCtx.v;
  if (!v) return;
  const btn = $("dt-subs-btn");
  btn.disabled = true;
  btn.textContent = "Đang lấy phụ đề...";
  const prog = dialogProgress.start("Đang lấy phụ đề...");
  try {
    let data = subsCache.get(v.id);
    if (!data) {
      const res = await fetch("/api/subtitles?" + new URLSearchParams({ url: v.url }));
      let body = {};
      try { body = await res.json(); } catch {}
      if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Không lấy được phụ đề");
      data = body;
      subsCache.set(v.id, data);
    }
    if (detailCtx.v !== v) return prog.fail();   // đã chuyển sang video khác
    if (!data.source || !data.source.cues.length) {
      btn.textContent = "Video này không có phụ đề";
      return prog.fail();
    }
    subsState = { v, data, tab: "vi" };
    btn.style.display = "none";
    $("dt-subs-box").style.display = "block";
    renderSubs();
    prog.end();
  } catch (e) {
    prog.fail();
    btn.disabled = false;
    btn.textContent = "Phụ đề & bản dịch";
    toast(e.message);
  }
}
$("dt-subs-btn").addEventListener("click", loadSubs);

async function translateSubs() {
  const state = subsState;
  if (!state) return;
  const cues = state.data.source.cues.slice(0, SUB_TRANSLATE_MAX);
  const out = [];
  const info = $("st-info");
  const prog = dialogProgress.start("Đang dịch phụ đề sang tiếng Việt...");
  try {
    for (let i = 0; i < cues.length; i += 30) {
      info.textContent = `Đang dịch ${Math.min(i + 30, cues.length)}/${cues.length} dòng...`;
      prog.set(`Đang dịch phụ đề: ${i}/${cues.length} dòng`, (i / cues.length) * 100);
      const batch = cues.slice(i, i + 30);
      const tr = await translateTexts(batch.map((c) => c[2]));
      batch.forEach((c, j) => {
        const t = tr[j];
        out.push([c[0], c[1], t && !t.error && t.text ? t.text : c[2]]);   // dịch lỗi thì giữ nguyên bản gốc
      });
    }
  } catch {
    prog.fail();
    toast("Không dịch được phụ đề");
    if (subsState === state) renderSubs();
    return;
  }
  prog.end("Dịch xong");
  state.data.viMachine = {
    lang: "vi", kind: "machine", cues: out,
    truncated: state.data.source.cues.length > SUB_TRANSLATE_MAX,
  };
  if (subsState === state) renderSubs();
}

function switchSubsTab(tab) {
  if (!subsState) return;
  subsState.tab = tab;
  renderSubs();
}
$("st-vi").addEventListener("click", () => switchSubsTab("vi"));
$("st-src").addEventListener("click", () => switchSubsTab("src"));

const srtTime = (sec) => {
  const ms = Math.round(sec * 1000);
  const p = (n, w = 2) => String(n).padStart(w, "0");
  return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)},${p(ms % 1000, 3)}`;
};

$("st-srt").addEventListener("click", () => {
  if (!subsState) return;
  const track = subsTrack(subsState.tab);
  if (!track) return;
  const text = track.cues
    .map(([s, d, t], i) => `${i + 1}\n${srtTime(s)} --> ${srtTime(s + Math.max(d, 1))}\n${t}\n`)
    .join("\n");
  const name = (subsState.data.title || subsState.v.title || "phu-de")
    .replace(/[^\p{L}\p{N}]+/gu, "_").slice(0, 60);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "application/x-subrip;charset=utf-8" }));
  a.download = `${name}.${subsState.tab === "vi" ? "vi" : track.lang}.srt`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});

$("st-copy").addEventListener("click", async () => {
  if (!subsState) return;
  const track = subsTrack(subsState.tab);
  if (!track) return;
  try {
    await navigator.clipboard.writeText(track.cues.map((c) => c[2]).join("\n"));
    toast("Đã sao chép phụ đề");
  } catch {
    toast("Không sao chép được");
  }
});
