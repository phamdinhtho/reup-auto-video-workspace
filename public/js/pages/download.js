/* Trang Tải video: ô nhập link, lịch sử gần đây, lấy thông tin và kết quả. */

const HISTORY_KEY = "video-tool-history";
const HISTORY_MAX = 8;

function showError(msg) {
  const el = $("error");
  el.textContent = msg;
  el.style.display = msg ? "block" : "none";
}

/* ----- Lịch sử (localStorage, có thể không dùng được) ----- */
function loadHistory() {
  try { return JSON.parse(localStorage.getItem(HISTORY_KEY)) || []; } catch { return []; }
}
function saveHistory(list) {
  try { localStorage.setItem(HISTORY_KEY, JSON.stringify(list)); } catch {}
}
function addHistory(entry) {
  const list = loadHistory().filter((h) => h.url !== entry.url);
  list.unshift(entry);
  saveHistory(list.slice(0, HISTORY_MAX));
  renderHistory();
}
function renderHistory() {
  const list = loadHistory();
  const ul = $("history");
  ul.textContent = "";
  $("history-card").style.display = list.length ? "block" : "none";
  for (const h of list) {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    const badge = document.createElement("span");
    badge.className = "badge";
    setBadge(badge, h.platform);
    const title = document.createElement("span");
    title.className = "h-title";
    title.textContent = h.title || h.url;
    b.append(badge, title);
    b.addEventListener("click", () => {
      $("url").value = h.url;
      syncInput();
      analyze();
    });
    li.appendChild(b);
    ul.appendChild(li);
  }
}

/* ----- Ô nhập ----- */
function syncInput() {
  const v = $("url").value.trim();
  $("clear").style.display = v ? "block" : "none";
  const p = v ? detectPlatform(v) : null;
  const det = $("detected");
  det.textContent = "";
  if (v && p) {
    det.append("Nhận diện: ");
    const tag = document.createElement("span");
    tag.className = "badge";
    setBadge(tag, p);
    det.appendChild(tag);
  } else if (v) {
    det.textContent = "Link chưa được hỗ trợ";
  }
  setTheme(p);
}
$("url").addEventListener("input", syncInput);
$("clear").addEventListener("click", () => {
  $("url").value = "";
  syncInput();
  showError("");
  $("result").style.display = "none";
  $("url").focus();
});
$("paste").addEventListener("click", async () => {
  try {
    const text = await navigator.clipboard.readText();
    if (!text) return toast("Clipboard trống");
    $("url").value = text.trim();
    syncInput();
    analyze();
  } catch {
    toast("Không đọc được clipboard, hãy dán thủ công");
    $("url").focus();
  }
});

/* ----- Phân tích ----- */
function setBusy(busy) {
  $("btn").disabled = busy;
  setBtnText($("btn"), busy ? "Đang lấy thông tin..." : "Lấy thông tin");
  $("loading").style.display = busy ? "block" : "none";
}

let downloadUrl = "";   // link của kết quả đang hiện (dùng cho nút "Lưu vào kho")

async function analyze() {
  const url = $("url").value.trim();
  showError("");
  $("result").style.display = "none";
  if (!url) return;
  if (!detectPlatform(url)) {
    return showError("Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili");
  }

  if (detectPlatform(url) === "Kuaishou") {
    return showError("Kuaishou (快手) sắp được hỗ trợ, hiện chưa lấy được thông tin link này.");
  }

  setBusy(true);
  const prog = mainProgress.start(`Đang lấy thông tin video trên ${detectPlatform(url)}...`);
  try {
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok) throw new Error(data.detail || "Có lỗi xảy ra, vui lòng thử lại");
    prog.set("Đang tạo tên file...", 85);
    downloadUrl = url;
    const named = render(data);
    named.finally(() => prog.end());
    addHistory({ url, title: data.title || "", platform: data.platform });
  } catch (e) {
    prog.fail();
    showError(e.message);
  } finally {
    setBusy(false);
  }
}


function render(data) {
  lastAnalysis = data;
  resetDubBox();
  $("to-dub").style.display = data.proxy_url || (data.split && data.split.video.proxy_url) ? "" : "none";
  const token = String(Date.now() + Math.random());
  $("title").dataset.token = token;
  setLibraryButton(null);
  $("to-library").disabled = false;
  $("to-library").style.display = "";                              // lưu được cả video tách hình/tiếng (Kho tự xử lý) hoặc bằng link tải xuống
  $("dl-lib").hidden = true;
  const checkedUrl = downloadUrl;
  libraryCheck([checkedUrl]).then((found) => {
    if (!found[checkedUrl] || $("title").dataset.token !== token) return;
    setLibraryButton(found[checkedUrl]);
    $("cap").textContent = [$("cap").textContent, "Video này đã có trong kho."].filter(Boolean).join(" ");
    $("cap").style.display = "block";
  });
  setBadge($("platform"), data.platform);
  setTheme(data.platform);
  $("ext").textContent = (data.ext || "mp4").toUpperCase();
  $("title").textContent = data.title || "(Không có tiêu đề)";
  resetResultTitle(data.title);
  const fnEl = $("fname-text");
  fnEl.textContent = "Đang tạo tên file...";
  $("fname-copy").disabled = true;
  const named = makeFileName(data.title).then((slug) => {
    if ($("title").dataset.token !== token) return;   // đã lấy thông tin link khác
    const name = `${slug}.${data.ext || "mp4"}`;
    fnEl.textContent = name;
    if (!split) $("download").setAttribute("download", name);
    // Link đi qua server: thêm tên file để trình duyệt lưu đúng tên
    const withName = (proxy, suffix = "") => `${proxy}&name=${encodeURIComponent(slug + suffix)}`;
    if (data.proxy_url) $("download").href = withName(data.proxy_url);
    if (split && split.video.proxy_url) $("dl-video").href = withName(split.video.proxy_url, "_hinh");
    if (split && split.audio.proxy_url) $("dl-audio").href = withName(split.audio.proxy_url, "_tieng");
    $("tracks").querySelectorAll("a[data-proxy]").forEach((a) => {
      a.href = withName(a.dataset.proxy, "_" + a.dataset.lang);
    });
    $("fname-copy").disabled = false;
  });
  const sc = $("save-channel");
  sc.style.display = data.channel_url ? "" : "none";
  sc.dataset.url = data.channel_url || "";
  sc.dataset.name = data.channel || "";
  sc.textContent = "☆";
  sc.disabled = false;
  $("duration").textContent = formatDuration(data.duration);
  $("duration").style.display = data.duration ? "block" : "none";

  const thumb = $("thumb");
  $("no-thumb").style.display = data.thumbnail ? "none" : "flex";
  thumb.style.display = data.thumbnail ? "block" : "none";
  thumb.onerror = () => { thumb.style.display = "none"; $("no-thumb").style.display = "flex"; };
  // Video dọc (TikTok, Shorts): khung xem trước cao theo tỉ lệ 9:16 thay vì thu nhỏ giữa khung ngang
  thumb.onload = () => thumb.parentElement.classList.toggle("portrait", thumb.naturalHeight > thumb.naturalWidth);
  thumb.src = data.thumbnail || "";

  $("maxh").textContent = qualityLabel(data.max_height, data.max_fps) || "Không rõ";
  $("dlh").textContent = qualityLabel(data.download_height, data.download_fps) || "Tự động";

  const notes = [];
  if (data.fps_over) notes.push(`Không có bản nào từ ${data.fps_limit} fps trở xuống nên lấy bản ${data.download_fps} fps.`);
  if (data.capped) notes.push("Video gốc cao hơn 1080p, đã giới hạn tối đa 1080p.");
  if (data.max_height && data.download_height && data.download_height < Math.min(data.max_height, 1080)) {
    notes.push(`Chỉ có bản ${data.download_height}p gộp sẵn hình và tiếng. Các bản cao hơn tách riêng nên không tải trực tiếp được.`);
  }
  $("cap").textContent = notes.join(" ");
  $("cap").style.display = notes.length ? "block" : "none";

  const split = !data.direct_url && data.split;
  $("split-box").style.display = split ? "block" : "none";
  $("download").style.display = split ? "none" : "";
  if (split) {
    $("dl-video").href = data.split.video.proxy_url || data.split.video.url;
    $("dl-video").textContent = `Tải hình (${data.split.video.height}p, không tiếng)`;
    $("dl-audio").href = data.split.audio.proxy_url || data.split.audio.url;
    $("dl-audio").textContent = "Tải tiếng";
    $("split-cmd").textContent =
      `ffmpeg -i video.${data.split.video.ext} -i audio.${data.split.audio.ext} -c copy ghep.mp4`;
  } else {
    $("download").href = data.proxy_url || data.direct_url;
    // Có proxy: tải thẳng về máy trong cùng tab; không thì mở link CDN ở tab mới
    if (data.proxy_url) $("download").removeAttribute("target");
    else $("download").target = "_blank";
  }
  const tracks = data.audio_tracks || [];
  $("tracks-box").style.display = tracks.length ? "block" : "none";
  $("tracks").textContent = "";
  for (const t of tracks) {
    const a = document.createElement("a");
    a.className = "btn secondary small";
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    if (t.proxy_url) {
      a.href = t.proxy_url;
      a.dataset.proxy = t.proxy_url;
      a.dataset.lang = t.lang.replace(/[^A-Za-z0-9-]/g, "");
      a.removeAttribute("target");
    } else if (/^https:\/\//.test(t.url)) {
      a.href = t.url;
    }
    const lang = langName(t.lang);
    a.textContent = `Tiếng ${lang.replace(/^tiếng /, "")}${t.default ? " (gốc)" : ""} · ${t.ext}${t.abr ? ` ${t.abr}k` : ""}`;
    $("tracks").appendChild(a);
  }
  $("copy").dataset.url = data.direct_url;
  $("result").style.display = "grid";
  return named;   // để nơi gọi biết khi nào tên file đã xong
}

// Kho: lưu file video thật vào thư mục trên máy chạy ClipNest (đã có thì chuyển tới kho, không tải lại)
let libraryId = null;
function setLibraryButton(id) {
  libraryId = id;
  $("to-library").querySelector("span").textContent = id ? "Xem trong kho" : "Lưu vào kho";
}
// Bấm "Lưu vào kho": mở khối dán link tải xuống (bấm lần nữa để đóng); đã có trong kho thì chuyển tới kho
$("to-library").addEventListener("click", () => {
  if (libraryId) {
    location.href = "library.html?open=" + encodeURIComponent(libraryId);
    return;
  }
  const box = $("dl-lib");
  if (!box.hidden) { box.hidden = true; return; }
  const d = lastAnalysis || {};
  bindLibraryLinkPanel(
    { link: $("dl-link"), save: $("dl-link-save"), auto: $("dl-link-auto"), snap: $("dl-snap"), note: $("dl-lib-note") },
    {
      url: downloadUrl, key: d.platform, have: false,
      meta: () => ({
        title: d.title || "", channel: d.channel || "", channel_url: d.channel_url || "",
        description: d.description || "", duration: d.duration || null,
      }),
      onSaved: (item) => setLibraryButton(item.id),
    },
  );
  box.hidden = false;
  $("dl-link").focus();
});

$("fname-copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("fname-text").textContent);
    toast("Đã sao chép tên file");
  } catch {
    toast("Không sao chép được");
  }
});

$("save-channel").addEventListener("click", (e) => {
  const b = e.currentTarget;
  saveChannel(b.dataset.url, b.dataset.name, null, b);
});

let resultTitle = { original: "", vi: undefined, showing: "original" };

function resetResultTitle(title) {
  resultTitle = { original: title || "", vi: undefined, showing: "original" };
  setBtnText($("translate-title"), "Dịch sang tiếng Việt");
  $("translate-title").disabled = false;
}

$("translate-title").addEventListener("click", async () => {
  if (resultTitle.showing === "vi") {
    $("title").textContent = resultTitle.original;
    resultTitle.showing = "original";
    setBtnText($("translate-title"), "Dịch sang tiếng Việt");
    return;
  }
  if (resultTitle.vi === undefined) {
    $("translate-title").disabled = true;
    try {
      const [t] = await translateTexts([resultTitle.original]);
      resultTitle.vi = t && !t.error ? t.text : null;
    } catch {
      resultTitle.vi = null;
    }
    $("translate-title").disabled = false;
  }
  if (!resultTitle.vi) return toast("Không dịch được tiêu đề");
  $("title").textContent = resultTitle.vi;
  resultTitle.showing = "vi";
  setBtnText($("translate-title"), "Xem bản gốc");
});

$("form").addEventListener("submit", (e) => { e.preventDefault(); analyze(); });

$("copy").addEventListener("click", async () => {
  const url = $("copy").dataset.url;
  if (!url) return;
  try {
    await navigator.clipboard.writeText(url);
    toast("Đã sao chép link tải");
  } catch {
    toast("Không sao chép được");
  }
});

$("clear-history").addEventListener("click", () => {
  saveHistory([]);
  renderHistory();
});



// Nút "Chỉnh sửa": chuyển kết quả lấy thông tin sang trang Chỉnh sửa
$("to-edit").addEventListener("click", () => {
  try { sessionStorage.setItem(EDIT_HANDOFF_KEY, JSON.stringify({ ...lastAnalysis, _savedAt: Date.now() })); } catch {}
  location.href = "edit.html";
});

renderHistory();
syncInput();

// Mở từ khung chi tiết ở Khám phá / Kênh đã lưu: ?url=<link video> thì tự lấy thông tin
const startUrl = new URLSearchParams(location.search).get("url");
if (startUrl) {
  history.replaceState(null, "", location.pathname);
  $("url").value = startUrl;
  syncInput();
  analyze();
}
