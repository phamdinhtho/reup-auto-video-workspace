// Trang Kho: tải file về, xoá mục và trình phát xem ngay trong trình duyệt.
function itemDownloadHref(i, audio) {
  const track = audio ? "&track=audio" : "";
  return `/api/library/${i.id}/file?download=1${track}&name=${encodeURIComponent(slugify(i.title || "") || "video")}`;
}

function downloadItem(i, audio) {
  const a = document.createElement("a");
  a.href = itemDownloadHref(i, audio);
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function deleteItem(i) {
  const what = i.size ? `File (${fmtBytes(i.size)}${i.split ? ", gồm cả file hình và file tiếng" : ""})` : "File";
  if (!(await confirmDialog(`Xoá "${i.title || "video"}" khỏi Kho?\n${what} trong thư mục Kho sẽ bị xoá, không khôi phục được.`, { title: "Xoá video khỏi Kho?", ok: "Xoá video", danger: true }))) return;
  try {
    const res = await fetch(`/api/library/${i.id}`, { method: "DELETE" });
    if (!res.ok) throw new Error();
    toast("✓ Đã xoá khỏi kho");
    if (lp.item && lp.item.id === i.id) closePlayer();
  } catch {
    toast("Không xoá được, thử lại sau");
  }
  loadLibrary();
}

/* ----- Xem ngay trong trình duyệt ----- */
const lp = { item: null };
const player = $("lib-player");
const lpVideo = $("lp-video");
webSafeVideo(lpVideo);

function openPlayer(i) {
  if (i.archived) return toast("Đã dọn file gốc của video này. Cần xem hoặc xử lý lại thì xoá mục này rồi lưu lại từ link");
  if (i.missing) return toast("File không còn trong thư mục kho, hãy xoá mục này và lưu lại");
  lp.item = i;
  $("lp-title").textContent = i.title || "(Không có tiêu đề)";
  setBadge($("lp-platform"), i.platform);
  $("lp-meta").textContent = [i.channel, itemMeta(i)].filter(Boolean).join(" · ");
  $("lp-download").href = itemDownloadHref(i);
  $("lp-download").setAttribute("download", "");
  const open = $("lp-open");
  if (/^https?:\/\//.test(i.url || "")) open.href = i.url;
  else open.removeAttribute("href");
  if (i.platform) player.dataset.platform = i.platform.toLowerCase();
  else delete player.dataset.platform;
  lpVideo.src = `/api/library/${i.id}/file`;
  player.showModal();
  lpVideo.play().catch(() => {});
  loadStages(i);
}

function closePlayer() {
  lpVideo.pause();
  lpVideo.removeAttribute("src");
  lpVideo.load();
  lp.item = null;
  if (player.open) player.close();
}
$("lp-close").addEventListener("click", closePlayer);
player.addEventListener("close", () => { lpVideo.pause(); lpVideo.removeAttribute("src"); lp.item = null; });
$("lp-delete").addEventListener("click", () => { if (lp.item) deleteItem(lp.item); });

