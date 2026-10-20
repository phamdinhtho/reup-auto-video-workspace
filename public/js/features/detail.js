/* Khung chi tiết video (hộp thoại #detail) và trình phát nhúng. */

const dialogProgress = createProgress($("dt-pbar"));   // thanh tiến trình trong khung chi tiết (phụ đề)

const detail = $("detail");
detail.addEventListener("click", (e) => { if (e.target === detail) detail.close(); });   // bấm ra ngoài
$("dt-close").addEventListener("click", () => detail.close());

// Trình phát nhúng chính thức của nền tảng; id được kiểm tra chặt trước khi ghép vào URL
function embedUrl(key, v, start = 0) {
  const id = String(v.id || "");
  if (key === "youtube" && /^[\w-]{11}$/.test(id)) {
    return `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0&start=${Math.max(0, Math.floor(start))}`;
  }
  if (key === "bilibili" && /^BV[0-9A-Za-z]+$/.test(id)) {
    return `https://player.bilibili.com/player.html?bvid=${id}&autoplay=1&high_quality=1`;
  }
  if (key === "tiktok" && /^\d+$/.test(id)) return `https://www.tiktok.com/embed/v2/${id}`;
  return null;
}

const qualityCache = new Map();   // link video -> dòng độ phân giải/fps đã kiểm tra thành công
let detailCtx = null;   // { v, key, embed } của video đang mở trong khung chi tiết

// Phát (hoặc phát lại từ giây start) bằng trình phát nhúng của video đang mở
function startPlayer(start) {
  if (!detailCtx || !detailCtx.embed) return;
  const { v, key } = detailCtx;
  stopPlayer();
  const frame = document.createElement("iframe");
  frame.src = embedUrl(key, v, start);
  frame.title = "Trình phát video";
  frame.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
  frame.referrerPolicy = "strict-origin-when-cross-origin";   // YouTube cần referrer hợp lệ
  frame.setAttribute("sandbox", "allow-scripts allow-same-origin allow-presentation allow-popups");
  $("dt-media").appendChild(frame);
  $("dt-media").classList.add("playing");
  if (key === "tiktok") $("dt-media").classList.add("portrait");   // video dọc
  $("dt-media").scrollIntoView({ block: "nearest" });
}

function stopPlayer() {
  const media = $("dt-media");
  media.querySelector("iframe")?.remove();
  media.classList.remove("playing", "portrait");
}
detail.addEventListener("close", stopPlayer);


// Khối "Lưu vào kho": dán link tải xuống (mp4) → server tải đúng file đó và lưu vào Kho (bindLibraryLinkPanel ở shared/api.js)
function setupSavePanel(v, key, row) {
  bindLibraryLinkPanel(
    { link: $("dt-link"), save: $("dt-link-save"), auto: $("dt-link-auto"), snap: $("dt-snap"), note: $("dt-lib-note") },
    {
      url: v.url, key, have: !!row.libId,
      meta: () => ({
        title: v.title || "", channel: v.channel || "", channel_url: v.channel_url || "",
        description: v.description || "", duration: v.duration || null,
      }),
      onSaved: (item) => markInLibrary(row, item.id),
    },
  );
}

function openDetail(v, platformKey, view, opts = {}) {
  stopPlayer();
  const key = PLATFORM_KEYS.includes(platformKey) ? platformKey : "";
  if (key) detail.dataset.platform = key;
  else delete detail.dataset.platform;

  const thumb = $("dt-thumb");
  thumb.style.display = v.thumbnail ? "block" : "none";
  thumb.onerror = () => { thumb.style.display = "none"; };
  thumb.src = v.thumbnail || "";
  $("dt-duration").textContent = formatDuration(v.duration);
  $("dt-duration").style.display = v.duration ? "block" : "none";

  const translated = view.check && view.check.checked && v.titleVi;
  $("dt-title").textContent = translated ? v.titleVi : v.title || "(Không có tiêu đề)";
  $("dt-orig").textContent = translated ? "Bản gốc: " + v.title : "";
  if (key) setBadge($("dt-platform"), PLATFORM_LABELS[key]);
  else $("dt-platform").textContent = "";
  $("dt-platform").style.display = key ? "" : "none";
  $("dt-meta").textContent = [v.channel, formatViews(v.view_count), v.extra].filter(Boolean).join(" · ");
  $("dt-url").textContent = v.url || "";

  const embed = embedUrl(key, v);
  detailCtx = { v, key, embed };
  $("dt-play").style.display = embed ? "" : "none";
  $("dt-play").onclick = () => startPlayer(0);
  resetSubs(v, key);

  // Danh sách chỉ có tiêu đề/thời lượng, không có độ phân giải: tự hỏi server khi mở khung (một lần phân tích cho một video).
  // Kết quả thành công được nhớ theo link nên mở lại cùng video không phân tích lại (Bilibili hay chặn khi gọi dồn dập);
  // nút bên cạnh để kiểm tra lại.
  const qBtn = $("dt-quality"), qOut = $("dt-q");
  qOut.textContent = "";
  const hasUrl = /^https?:\/\//.test(v.url || "");
  qBtn.disabled = !hasUrl;
  qBtn.title = "Kiểm tra lại độ phân giải và fps";
  const runQuality = async (force) => {
    if (!hasUrl) return;
    if (!force && qualityCache.has(v.url)) { qOut.textContent = qualityCache.get(v.url); return; }
    qBtn.disabled = true;
    qOut.textContent = "Đang kiểm tra...";
    let text, ok = false;
    try {
      const res = await fetch("/api/quality", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: v.url }),
      });
      const d = await res.json().catch(() => ({}));
      ok = res.ok;
      text = res.ok ? qualityText(d) : d.detail || "Không kiểm tra được.";
    } catch {
      text = "Không kiểm tra được (mất kết nối tới máy chủ).";
    }
    if (ok) qualityCache.set(v.url, text);
    if (detailCtx && detailCtx.v === v) { qOut.textContent = text; qBtn.disabled = false; }   // khung đã mở video khác thì bỏ kết quả cũ
  };
  qBtn.onclick = () => runQuality(true);

  $("dt-analyze").onclick = () => {
    detail.close();
    location.href = "download.html?url=" + encodeURIComponent(v.url);   // trang Tải video tự lấy thông tin
  };
  const open = $("dt-open");
  if (/^https?:\/\//.test(v.url || "")) open.href = v.url;
  else open.removeAttribute("href");
  $("dt-copy").onclick = async () => {
    try { await navigator.clipboard.writeText(v.url); toast("Đã sao chép link video"); }
    catch { toast("Không sao chép được"); }
  };
  const save = $("dt-save");
  save.style.display = view.saveButtons && v.channel_url ? "" : "none";
  save.textContent = "☆";
  save.disabled = false;
  save.onclick = () => saveChannel(v.channel_url, v.channel, v.channel_avatar, save);

  const libRow = view.library && v.url ? view.rows.find((r) => r.item === v) : null;
  $("dt-lib").hidden = !libRow;
  if (libRow) setupSavePanel(v, key, libRow);

  detail.showModal();
  runQuality(false);
  if (opts.focusLink && libRow && !libRow.libId) $("dt-link").focus();
}
