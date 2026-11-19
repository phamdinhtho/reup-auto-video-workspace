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

// Thành phẩm có lời xác nhận riêng: nói rõ video gốc giữ nguyên và bài đã đăng trên nền tảng KHÔNG bị xoá theo
const DEL_DA_GUI = "Bài đã gửi hoặc đăng lên nền tảng (nếu có) không bị xoá theo, chỉ mất bản trong Kho.";

async function deleteItem(i) {
  const sp = isProduct(i);
  const what = i.size ? `File (${fmtBytes(i.size)}${i.split ? ", gồm cả file hình và file tiếng" : ""})` : "File";
  const hoi = sp
    ? `Xoá thành phẩm "${i.title || "video"}" khỏi Kho?\n${what} và ảnh bìa của thành phẩm sẽ bị xoá, không khôi phục được. Video gốc giữ nguyên.${i.publish ? `\n${DEL_DA_GUI}` : ""}`
    : `Xoá "${i.title || "video"}" khỏi Kho?\n${what} trong thư mục Kho sẽ bị xoá, không khôi phục được.`;
  if (!(await confirmDialog(hoi, { title: sp ? "Xoá thành phẩm?" : "Xoá video khỏi Kho?", ok: sp ? "Xoá thành phẩm" : "Xoá video", danger: true }))) return;
  try {
    const res = await fetch(`/api/library/${i.id}`, { method: "DELETE" });
    if (!res.ok) {
      const d = await jsonOrEmpty(res);
      throw new Error(typeof d.detail === "string" ? d.detail : "");
    }
    toast(sp ? "✓ Đã xoá thành phẩm" : "✓ Đã xoá khỏi kho");
    lib.selected.delete(i.id);
    if (lp.item && lp.item.id === i.id) closePlayer();
  } catch (e) {
    toast(e.message || "Không xoá được, thử lại sau");
  }
  updateSelectBar();
  loadLibrary();
}

// Chia video dài thành các phần ~80 phút (POST /api/library/{id}/split-long): hỏi kế hoạch trước, xác nhận rồi cắt (chép luồng, vài chục giây tới vài phút tuỳ độ dài); file gốc được giữ
async function chiaVideoDai(i) {
  let kh;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/split-long?over_min=10&part_min=80`);
    kh = await res.json();
    if (!res.ok) throw new Error(typeof kh.detail === "string" ? kh.detail : "");
  } catch (e) {
    return toast(e.message || "Không xem được kế hoạch chia");
  }
  if (kh.phan < 2) return toast("Video chưa đủ dài để chia thành các phần ~80 phút");
  const ok = await confirmDialog(`Chia "${i.title || "video"}" (${formatDuration(kh.thoi_luong)}) thành ${kh.phan} phần, mỗi phần khoảng ${Math.round(kh.moi_phan_phut)} phút?\n`
    + "Cắt bằng chép luồng (không mã hoá lại), mỗi phần là một video gốc riêng trong Kho để xử lý và gửi Studio từng phần. Sau khi chia xong, file video gốc được gỡ để đỡ tốn dung lượng nhưng link vẫn giữ (quét kênh không tải lại).",
    { title: "Chia video dài?", ok: `Chia ${kh.phan} phần` });
  if (!ok) return;
  toast("Đang chia video, video dài có thể mất vài phút...");
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/split-long`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ over_min: 10, part_min: 80, keep_original: false }) });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chia được");
    toast(`✓ Đã chia thành ${d.phan.length} phần`);
  } catch (e) {
    toast(e.message || "Không chia được video");
  }
  loadLibrary();
}

// Xoá nhiều thành phẩm đã chọn (thanh chọn nhiều). Chỉ nhận thành phẩm: video gốc dùng "Loại bỏ" (giữ link để lịch không lưu lại). Xoá lần lượt từng cái; cái nào bị chặn (đang đăng) thì báo riêng.
async function deleteProducts(ids) {
  const ds = ids.map(libItem).filter((x) => x && isProduct(x));     // có thể chọn qua nhiều trang (lib.known)
  if (!ds.length) return;
  const tong = ds.reduce((s, x) => s + (x.size || 0), 0);
  const ten = ds.slice(0, 5).map((x) => `• ${x.title || "video"}`).join("\n") + (ds.length > 5 ? `\n• ...và ${ds.length - 5} thành phẩm khác` : "");
  const hoi = `Xoá ${ds.length} thành phẩm khỏi Kho?\n${ten}\nFile (${fmtBytes(tong)}) và ảnh bìa của chúng sẽ bị xoá, không khôi phục được. Video gốc giữ nguyên.${ds.some((x) => x.publish) ? `\n${DEL_DA_GUI}` : ""}`;
  if (!(await confirmDialog(hoi, { title: "Xoá thành phẩm?", ok: `Xoá ${ds.length} thành phẩm`, danger: true }))) return;
  let xong = 0;
  const loi = [];
  for (const x of ds) {
    try {
      const res = await fetch(`/api/library/${x.id}`, { method: "DELETE" });
      if (!res.ok) {
        const d = await jsonOrEmpty(res);
        throw new Error(typeof d.detail === "string" ? d.detail : "không xoá được");
      }
      xong++;
      lib.selected.delete(x.id);
      if (lp.item && lp.item.id === x.id) closePlayer();
    } catch (e) {
      loi.push(`${x.title || "video"}: ${e.message}`);
    }
  }
  toast(loi.length ? `Đã xoá ${xong}/${ds.length} thành phẩm. Không xoá được: ${loi[0]}${loi.length > 1 ? ` (và ${loi.length - 1} cái khác)` : ""}` : `✓ Đã xoá ${xong} thành phẩm`);
  updateSelectBar();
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
  if (i.source) return i.source.missing ? null : { id: i.source_id };    // server gửi kèm thành phẩm: video gốc có thể không nằm trong trang đang tải
  const s = libItem(i.source_id);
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

