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

// Thông số của video gốc (ngôn ngữ nói, phụ đề in trên hình): đặt ở đây thì quy trình dùng luôn, không hỏi hay phân tích lại
async function lpSaveParams(i, patch, sels) {
  for (const s of sels) s.disabled = true;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/params`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được");
    Object.assign(i, d);                                   // giữ bản trong bộ nhớ khớp với server
    toast("✓ Đã lưu thông số của video");
    loadLibrary();
  } catch (e) {
    toast(e.message);
  }
  for (const s of sels) s.disabled = false;
}

function lpFillLangSelect(sel, firstLabel) {
  sel.textContent = "";
  const base = document.createElement("option");
  base.value = "";
  base.textContent = firstLabel;
  sel.appendChild(base);
  for (const [code, name] of Object.entries(SRC_LANG_NAMES)) {
    const o = document.createElement("option");
    o.value = code;
    o.textContent = "Tiếng " + name;
    sel.appendChild(o);
  }
}

function lpFillSrcLang(i) {
  const product = isProduct(i);
  $("lp-lang-wrap").hidden = product;
  $("lp-hs-wrap").hidden = product;
  if (product) return;
  const sel = $("lp-src-lang");
  lpFillLangSelect(sel, "Theo nền tảng" + (PLATFORM_LANG_HINT[i.platform] ? ` (${PLATFORM_LANG_HINT[i.platform]})` : " (tự nhận diện)"));
  sel.value = i.src_lang_by === "set" ? i.src_lang : "";
  sel.onchange = () => lpSaveParams(i, { src_lang: sel.value || null }, [sel]);

  const box = $("lp-hardsub"), lang = $("lp-hs-lang"), pos = $("lp-hs-pos");
  lpFillLangSelect(lang, "Phụ đề giống tiếng nói");
  box.checked = !!i.hard_subs;
  lang.value = i.hard_sub_lang || "";
  pos.value = i.hard_sub_pos || "auto";
  $("lp-hs-sub").hidden = !box.checked;
  box.onchange = () => { $("lp-hs-sub").hidden = !box.checked; lpSaveParams(i, { hard_subs: box.checked }, [box, lang, pos]); };
  lang.onchange = () => lpSaveParams(i, { hard_sub_lang: lang.value || null }, [lang]);
  pos.onchange = () => lpSaveParams(i, { hard_sub_pos: pos.value }, [pos]);
}
const PLATFORM_LANG_HINT = { Douyin: "Trung", Bilibili: "Trung", YouTube: "Việt", Facebook: "Việt" };

function openPlayer(i) {
  if (i.archived) return toast("Đã dọn file gốc của video này. Cần xem hoặc xử lý lại thì xoá mục này rồi lưu lại từ link");
  if (i.missing) return toast("File không còn trong thư mục kho, hãy xoá mục này và lưu lại");
  lp.item = i;
  $("lp-title").textContent = i.title || "(Không có tiêu đề)";
  setBadge($("lp-platform"), i.platform);
  $("lp-meta").textContent = [i.channel, itemMeta(i)].filter(Boolean).join(" · ");
  lpFillSrcLang(i);
  $("lp-download").href = itemDownloadHref(i);
  $("lp-download").setAttribute("download", "");
  const open = $("lp-open");
  if (/^https?:\/\//.test(i.url || "")) open.href = i.url;
  else open.removeAttribute("href");
  if (i.platform) player.dataset.platform = i.platform.toLowerCase();
  else delete player.dataset.platform;
  setCompare(false);
  const src = lpSourceOf(i);
  $("lp-compare-btn").hidden = !src;
  // "Mở quy trình": sang trang Quy trình, mở đúng quy trình đã làm ra video này (thành phẩm: `product`; video gốc đã xử lý: `flow.by`) kèm bảng "Kênh đăng"
  // cho biết kênh nào lỗi hoặc cần đăng lại (pages/workflows/dang-loi.js, wlMoTheoUrl)
  const tenQuyTrinh = (typeof i.product === "string" && i.product.trim()) || (i.flow && i.flow.by) || "";
  const wf = $("lp-workflow");
  wf.hidden = !tenQuyTrinh;
  if (tenQuyTrinh) {
    wf.href = `schedule.html?wf=${encodeURIComponent(tenQuyTrinh)}`;
    wf.title = `Mở quy trình "${tenQuyTrinh}" ở trang Quy trình`;
  }
  const kqLink = $("lp-ketqua");                        // trang Kết quả video: các bước đã xử lý đủ chưa, có vào được hàng chờ Studio không
  kqLink.hidden = !(i.product || (i.flow && i.flow.status));
  kqLink.href = `ket-qua.html?id=${encodeURIComponent(i.id)}`;
  lpVideo.src = `/api/library/${i.id}/file`;
  if (!player.open) player.showModal();            // đang mở (chuyển video bằng Trước/Sau) thì chỉ đổi nguồn
  lpVideo.play().catch(() => {});
  loadStages(i);
  kdRenderPanel(i);
  kdTaiNoiDang().then(() => { if (lp.item && lp.item.id === i.id) kdRenderPanel(lib.items.find((x) => x.id === i.id) || i); });    // có tên kênh/page thì vẽ lại bảng
  updateNav();
}

function closePlayer() {
  lpVideo.pause();
  lpVideo.removeAttribute("src");
  lpVideo.load();
  setCompare(false);
  lp.item = null;
  if (player.open) player.close();
}
$("lp-close").addEventListener("click", closePlayer);
player.addEventListener("close", () => { lpVideo.pause(); lpVideo.removeAttribute("src"); setCompare(false); lp.item = null; });

/* ----- So sánh thành phẩm với video gốc: hai video cùng phát/tạm dừng/tua; mặc định tắt tiếng bản gốc ----- */
const lpSrcVideo = $("lp-src-video");
webSafeVideo(lpSrcVideo);
const LP_DRIFT = 0.5;                              // giây lệch tối đa giữa hai video trước khi kéo về cùng chỗ

// Video gốc của một thành phẩm nếu còn file trong Kho (thành phẩm của quy trình có source_id)
function lpSourceOf(i) {
  if (!i || !i.source_id) return null;
  const s = lib.items.find((x) => x.id === i.source_id);
  return s && !s.missing ? s : null;
}

function setCompare(on) {
  const box = $("lp-compare");
  box.hidden = !on;
  $("lp-compare-btn").setAttribute("aria-pressed", String(on));
  $("lp-compare-btn").textContent = on ? "Ẩn video gốc" : "So sánh với video gốc";
  $("lp-src-sound").checked = false;
  lpVideo.muted = false;
  lpSrcVideo.muted = true;
  if (on && lp.item) {
    const s = lpSourceOf(lp.item);
    if (!s) return setCompare(false);
    lpSrcVideo.src = `/api/library/${s.id}/file`;
    lpSrcVideo.currentTime = lpVideo.currentTime || 0;
    if (!lpVideo.paused) lpSrcVideo.play().catch(() => {});
  } else {
    lpSrcVideo.pause();
    lpSrcVideo.removeAttribute("src");
    lpSrcVideo.load();
  }
}
$("lp-compare-btn").addEventListener("click", () => setCompare($("lp-compare").hidden));
$("lp-src-sound").addEventListener("change", () => {
  const src = $("lp-src-sound").checked;
  lpSrcVideo.muted = !src;
  lpVideo.muted = src;
});
const lpComparing = () => !$("lp-compare").hidden;
lpVideo.addEventListener("play", () => { if (lpComparing()) { lpSrcVideo.currentTime = lpVideo.currentTime; lpSrcVideo.play().catch(() => {}); } });
lpVideo.addEventListener("pause", () => { if (lpComparing()) lpSrcVideo.pause(); });
lpVideo.addEventListener("seeked", () => { if (lpComparing()) lpSrcVideo.currentTime = lpVideo.currentTime; });
lpVideo.addEventListener("ratechange", () => { if (lpComparing()) lpSrcVideo.playbackRate = lpVideo.playbackRate; });
lpVideo.addEventListener("timeupdate", () => {
  if (lpComparing() && !lpVideo.paused && Math.abs(lpSrcVideo.currentTime - lpVideo.currentTime) > LP_DRIFT) lpSrcVideo.currentTime = lpVideo.currentTime;
});

/* ----- Duyệt nhanh: Trước / Sau theo danh sách đang hiện (phím [ và ]) ----- */
function lpPlayable() { return visibleItems().filter((x) => !x.missing && !x.archived); }
function updateNav() {
  const list = lpPlayable();
  const at = lp.item ? list.findIndex((x) => x.id === lp.item.id) : -1;
  $("lp-prev").disabled = at <= 0;
  $("lp-next").disabled = at < 0 || at >= list.length - 1;
  $("lp-pos").textContent = at >= 0 ? `${at + 1}/${list.length}` : "";
}
function stepPlayer(d) {
  const list = lpPlayable();
  const at = lp.item ? list.findIndex((x) => x.id === lp.item.id) : -1;
  const next = list[at + d];
  if (at >= 0 && next) openPlayer(next);
}
$("lp-prev").addEventListener("click", () => stepPlayer(-1));
$("lp-next").addEventListener("click", () => stepPlayer(1));
player.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
  if (e.key === "[") { e.preventDefault(); stepPlayer(-1); } else if (e.key === "]") { e.preventDefault(); stepPlayer(1); }
});
$("lp-delete").addEventListener("click", () => { if (lp.item) deleteItem(lp.item); });

