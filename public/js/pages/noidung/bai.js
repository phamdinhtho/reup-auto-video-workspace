/* Tab Bài viết: chọn Page / kế hoạch, danh sách theo ngày, chọn nhiều, lập kế hoạch, hộp thoại chi tiết một bài. */

// ---------------------------------------------------------------- tải dữ liệu

async function ndLoadPages(keepSelection = true) {
  ND.pages = await ndApi("GET", "/trang" + ($("nd-show-archived").checked ? "?ca_luu_tru=true" : ""));
  let saved = "";
  try { saved = localStorage.getItem("nd-page") || ""; } catch { /* bỏ qua */ }
  const live = ND.pages.filter((p) => !p.luu_tru);
  const want = keepSelection && ND.pageId ? ND.pageId : saved;
  ND.pageId = live.some((p) => p.id === want) ? want : (live[0] ? live[0].id : "");
  const sel = $("nd-page");
  sel.replaceChildren(...live.map((p) => h("option", { value: p.id }, `${p.ten} · ${ND_PLATFORM[p.nen_tang] || p.nen_tang}`)));
  if (!live.length) sel.append(h("option", { value: "" }, "Chưa có Page"));
  sel.value = ND.pageId;
  if (document.getElementById("ndp-trang") && !$("ndp-trang").hidden) ndRenderPages();
}

async function ndLoadPlans() {
  const sel = $("nd-plan");
  if (!ND.pageId) {
    ND.plans = [];
    sel.replaceChildren(h("option", { value: "" }, "Tất cả kế hoạch"));
    return;
  }
  ND.plans = await ndApi("GET", "/ke-hoach?trang_id=" + encodeURIComponent(ND.pageId));
  if (ND.planId && !ND.plans.some((k) => k.id === ND.planId)) ND.planId = "";
  sel.replaceChildren(h("option", { value: "" }, `Tất cả kế hoạch (${ND.plans.length})`),
    ...ND.plans.map((k) => h("option", { value: k.id }, `${k.bat_dau} · ${k.tong} bài${k.trang_thai === "dang_lap" ? " · đang lập" : k.trang_thai === "loi" ? " · lỗi" : ""}`)));
  sel.value = ND.planId;
  ndRenderPlanNote();
}

function ndRenderPlanNote() {
  const note = $("nd-plan-note");
  const k = ND.plans.find((x) => x.id === ND.planId) || (!ND.planId ? ND.plans.find((x) => x.trang_thai === "dang_lap") || ND.plans.find((x) => x.trang_thai === "loi") : null);
  note.replaceChildren();
  if (!k) return;
  if (k.trang_thai === "dang_lap") note.append(`Đang lập kế hoạch ${k.bat_dau} bằng Claude (thường 1 đến 3 phút)...`);
  else if (k.trang_thai === "loi") note.append(h("span", { class: "nd-err-t" }, `Kế hoạch ${k.bat_dau} lập lỗi: ${k.loi}`), " ",
    h("button", { class: "btn small secondary", type: "button", onclick: () => ndDeletePlan(k) }, "Xoá kế hoạch lỗi"));
  else if (k.canh_bao) note.append(`Lưu ý: ${k.canh_bao}.`);
}

async function ndLoadPosts() {
  if (!ND.pageId) {
    ND.posts = [];
    ndRenderList();
    return;
  }
  const qs = new URLSearchParams({ trang_id: ND.pageId, gioi_han: "500" });
  if (ND.planId) qs.set("ke_hoach_id", ND.planId);
  const q = $("nd-q").value.trim();
  if (q) qs.set("q", q);
  ND.posts = (await ndApi("GET", "/bai?" + qs)).bai;
  for (const id of [...ND.sel]) if (!ND.posts.some((b) => b.id === id)) ND.sel.delete(id);
  ndRenderList();
}

async function ndReloadAll() {
  await ndLoadPages();
  await ndLoadPlans();
  await ndLoadPosts();
}

// ---------------------------------------------------------------- danh sách

function ndMatchesFilter(b) {
  if (!ND.status) return true;
  if (ND.status === "anh_loi") return b.anh_trang_thai === "loi";
  if (ND.status === "anh_thieu") return b.noi_dung && b.anh_trang_thai === "chua";
  return b.trang_thai === ND.status;
}

function ndRenderSummary() {
  const box = $("nd-summary");
  box.replaceChildren();
  const posts = ND.posts;
  if (!posts.length) return;
  const n = (f) => posts.filter(f).length;
  const written = n((b) => ["da_viet", "da_duyet", "da_dang"].includes(b.trang_thai));
  const withImg = n((b) => b.anh_trang_thai === "xong");
  const chips = [["", "Tất cả", posts.length]];
  for (const k of ["chua_viet", "dang_viet", "da_viet", "da_duyet", "da_dang", "loi", "bo_qua"]) {
    const c = n((b) => b.trang_thai === k);
    if (c) chips.push([k, ND_STATUS[k][0], c]);
  }
  const noImg = n((b) => b.noi_dung && b.anh_trang_thai === "chua");
  if (noImg) chips.push(["anh_thieu", "Thiếu ảnh", noImg]);
  const imgErr = n((b) => b.anh_trang_thai === "loi");
  if (imgErr) chips.push(["anh_loi", "Ảnh lỗi", imgErr]);
  for (const [key, label, c] of chips) {
    box.append(h("button", { type: "button", class: "nd-sum", "aria-pressed": ND.status === key ? "true" : "false",
      onclick: () => { ND.status = key; ndRenderList(); } }, label, h("b", {}, String(c))));
  }
  box.append(h("span", { class: "nd-progress" }, `Đã viết ${written}/${posts.length} · Có ảnh ${withImg}/${posts.length}`));
  box.append(h("label", { class: "check nd-inline" },
    h("input", { type: "checkbox", autocomplete: "off", onchange: (e) => ndSelectAll(e.target.checked) }), "Chọn tất cả đang hiện"));
}

function ndSelectAll(on) {
  for (const b of ND.posts.filter(ndMatchesFilter)) on ? ND.sel.add(b.id) : ND.sel.delete(b.id);
  ndRenderList();
}

function ndThumb(b) {
  const frame = h("div", { class: "nd-thumb", dataset: { state: b.anh_trang_thai } });
  if (b.anh_id) frame.append(h("img", { src: `/api/noi-dung/anh/${b.anh_id}`, alt: "", loading: "lazy" }));
  else frame.append(ndIcon(b.anh_trang_thai === "dang_tao" ? "ui-refresh" : "ui-image"));
  return frame;
}

function ndRow(b) {
  const title = b.tieu_de || b.tieu_de_du_kien || b.chu_de;
  const open = () => ndOpenBai(b.id);
  return h("div", { class: "nd-row", dataset: { status: b.trang_thai }, tabindex: "0", role: "button", "aria-label": `Mở bài ${b.ma}: ${title}`,
      onclick: (e) => { if (!e.target.closest("input, button, a")) open(); },
      onkeydown: (e) => { if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) { e.preventDefault(); open(); } } },
    h("input", { type: "checkbox", class: "nd-pick", "aria-label": `Chọn bài ${b.ma}`, checked: ND.sel.has(b.id) || null, autocomplete: "off",
      onchange: (e) => { e.target.checked ? ND.sel.add(b.id) : ND.sel.delete(b.id); ndRenderBulk(); } }),
    ndThumb(b),
    h("div", { class: "nd-code" }, h("b", {}, b.ma), h("span", {}, b.gio_du_kien.slice(11))),
    h("div", { class: "nd-main" },
      h("div", { class: "nd-title" }, title),
      h("div", { class: "nd-sub" }, b.tieu_de ? b.chu_de : (b.goc_trien_khai || b.dang_bai || ""))),
    h("div", { class: "nd-badges" }, ndBadge(ND_STATUS[b.trang_thai] || [b.trang_thai, "none"]), ndBadge(ND_IMG[b.anh_trang_thai] || [b.anh_trang_thai, "none"]),
      ["cho", "dang", "da_bam", "loi"].includes(b.dang_trang_thai) ? ndBadge(ND_POST[b.dang_trang_thai]) : null),
    h("div", { class: "nd-row-act" }, ndRowAction(b)),
    b.loi && ["loi", "chua_viet"].includes(b.trang_thai) ? h("div", { class: "nd-row-err", title: b.loi }, b.loi) : null);
}

function ndRowAction(b) {
  const busy = b.trang_thai === "dang_viet" || b.anh_trang_thai === "dang_tao";
  if (busy) return h("span", { class: "hint" }, "Đang chạy...");
  if (b.trang_thai === "chua_viet" || b.trang_thai === "loi") {
    return h("button", { type: "button", class: "btn small", onclick: (e) => ndBusy(e.currentTarget, () => ndWrite(b.id)) }, ndIcon("ui-play"), "Viết");
  }
  if (b.noi_dung && ["chua", "loi"].includes(b.anh_trang_thai)) {
    return h("button", { type: "button", class: "btn small secondary", onclick: (e) => ndBusy(e.currentTarget, () => ndMakeImage(b.id)) }, ndIcon("ui-image"), "Tạo ảnh");
  }
  return null;
}

function ndRenderBulk() {
  const n = ND.sel.size;
  $("nd-bulk").hidden = !n;
  $("nd-bulk-n").textContent = `Đã chọn ${n} bài`;
}

function ndRenderList() {
  ndRenderSummary();
  const list = $("nd-list");
  const empty = $("nd-empty");
  list.replaceChildren();
  empty.hidden = true;
  if (!ND.pageId) {
    empty.hidden = false;
    empty.replaceChildren(h("p", {}, "Chưa có Page nào. Thêm Page với chủ đề của bạn để bắt đầu."),
      h("button", { class: "btn", type: "button", onclick: () => ndEditPage(null) }, ndIcon("ui-plus"), "Thêm Page"));
    ndRenderBulk();
    return;
  }
  if (!ND.posts.length) {
    empty.hidden = false;
    const q = $("nd-q").value.trim();
    empty.replaceChildren(h("p", {}, q ? "Không có bài nào khớp từ khoá." : "Page này chưa có kế hoạch bài viết."),
      q ? null : h("button", { class: "btn", type: "button", onclick: () => ndOpenPlanDialog() }, ndIcon("ui-calendar"), "Lập kế hoạch 3 ngày"));
    ndRenderBulk();
    return;
  }
  const shown = ND.posts.filter(ndMatchesFilter);
  let day = "", box = null;
  for (const b of shown) {
    const d = b.gio_du_kien.slice(0, 10);
    if (d !== day) {
      day = d;
      box = h("div", { class: "nd-day" }, h("h3", {}, ndFmtDay(d), h("span", { class: "hint" }, `Ngày ${b.ngay} của kế hoạch ${b.ke_hoach_bat_dau}`)));
      list.append(box);
    }
    box.append(ndRow(b));
  }
  if (!shown.length) list.append(h("p", { class: "hint" }, "Không có bài nào ở trạng thái này."));
  ndRenderBulk();
}

// ---------------------------------------------------------------- thao tác trên bài

async function ndWrite(id) {
  const r = await ndApi("POST", `/bai/${id}/viet`);
  ndToast(r.trang_thai === "cho" ? "Đã xếp hàng viết bài" : "Đang viết bài");
  await ndAfterAction();
}

async function ndMakeImage(id) {
  await ndApi("POST", `/bai/${id}/anh`);
  ndToast("Đã xếp hàng tạo ảnh");
  await ndAfterAction();
}

async function ndAfterAction() {
  await Promise.all([ndLoadOverview(), ndLoadPosts()]);
  if (ND.openId) await ndRefreshOpen();
}

async function ndBulk(kind, btn) {
  const ids = [...ND.sel];
  if (!ids.length) return;
  await ndBusy(btn, async () => {
    const r = await ndApi("POST", kind === "write" ? "/bai/viet-nhieu" : "/bai/anh-nhieu", { ids });
    const skipped = r.bo_qua.length;
    ndToast(`Đã xếp hàng ${r.xep_hang.length} bài${skipped ? `, bỏ qua ${skipped} bài (${r.bo_qua[0].loi})` : ""}`);
    ND.sel.clear();
    await ndAfterAction();
  });
}

async function ndDeletePlan(k) {
  if (!(await confirmDialog(`Xoá kế hoạch ${k.bat_dau}?\nMọi bài, phiên bản và ảnh của kế hoạch này sẽ bị xoá.`, { title: "Xoá kế hoạch", ok: "Xoá", danger: true }))) return;
  await ndBusy(null, async () => {
    await ndApi("DELETE", "/ke-hoach/" + k.id);
    ND.planId = "";
    await ndReloadAll();
  });
}

// ---------------------------------------------------------------- lập kế hoạch

async function ndOpenPlanDialog() {
  const p = ndCurrentPage();
  if (!p) { ndToast("Hãy thêm Page trước."); return; }
  const full = await ndApi("GET", "/trang/" + p.id);
  $("ndk-title").textContent = `Lập kế hoạch cho ${p.ten}`;
  $("ndk-desc").textContent = `Claude sẽ lên chủ đề cho ${full.so_ngay} ngày, mỗi ngày ${full.so_bai_ngay} bài (tổng ${full.so_ngay * full.so_bai_ngay} bài), tránh lặp các chủ đề đã dùng. Giờ đăng dự kiến lấy từ khung giờ của Page: ${full.khung_gio.split(",").join(", ")}.`;
  $("ndk-ngay").value = full.goi_y_bat_dau;
  ndShowError($("ndk-error"), "");
  $("nd-kh").showModal();
}

$("ndk-close").addEventListener("click", () => $("nd-kh").close());
$("ndk-run").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  ndShowError($("ndk-error"), "");
  try {
    await ndApi("POST", `/trang/${ND.pageId}/ke-hoach`, { bat_dau: $("ndk-ngay").value || null });
  } catch (err) {
    ndShowError($("ndk-error"), err.message);
    return;
  }
  $("nd-kh").close();
  ndToast("Đã xếp hàng lập kế hoạch");
  ND.planId = "";
  await ndLoadOverview();
  await ndLoadPlans();
  await ndLoadPosts();
}));
$("ndk-preview").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  ndShowPrompt("Prompt lập kế hoạch", [(await ndApi("GET", `/trang/${ND.pageId}/prompt-xem-truoc`)).prompt]);
}));

function ndShowPrompt(title, parts) {
  $("ndx-title").textContent = title;
  $("ndx-pre").textContent = parts.join("\n\n──────────────── (prompt kế tiếp) ────────────────\n\n");
  $("nd-xem").showModal();
}
$("ndx-close").addEventListener("click", () => $("nd-xem").close());
$("ndx-copy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("ndx-pre").textContent); ndToast("Đã sao chép prompt"); } catch { ndToast("Trình duyệt không cho sao chép"); }
});

// ---------------------------------------------------------------- hộp thoại một bài

const ndb = { dirty: false, data: null, versionShown: 0 };

const NDB_FIELDS = ["ndb-phu-de", "ndb-canh", "ndb-chu-de", "ndb-goc", "ndb-dang", "ndb-gio", "ndb-muc-tieu", "ndb-tieu-de", "ndb-noi-dung", "ndb-hashtags", "ndb-ghi-chu"];
for (const id of NDB_FIELDS) $(id).addEventListener("input", () => { ndb.dirty = true; ndbCount(); });

function ndbCount() {
  const n = $("ndb-noi-dung").value.length;
  $("ndb-count").textContent = n ? `· ${n} ký tự` : "";
}

async function ndOpenBai(id) {
  ND.openId = id;
  ndb.dirty = false;
  ndShowError($("ndb-error"), "");
  const b = await ndApi("GET", "/bai/" + id).catch((e) => { ndToast(e.message); return null; });
  if (!b) return;
  ndbFill(b, false);
  if (!$("nd-bai").open) $("nd-bai").showModal();
}

async function ndRefreshOpen() {
  if (!ND.openId || !$("nd-bai").open) return;
  try {
    ndbFill(await ndApi("GET", "/bai/" + ND.openId), ndb.dirty);
  } catch { /* bài vừa bị xoá hoặc mất kết nối: giữ nguyên */ }
}

function ndbFill(b, keepEdits) {
  ndb.data = b;
  $("ndb-title").textContent = `${b.ma} · ${b.chu_de}`;
  $("ndb-sub").textContent = `${b.ten_trang} · ${ND_PLATFORM[b.nen_tang] || b.nen_tang} · đăng dự kiến ${ndFmtTime(b.gio_du_kien)}` +
    (b.ai_viet ? ` · viết bởi ${b.ai_viet === "chatgpt" ? "ChatGPT (Claude hết lượt)" : "Claude"}` : "");
  if (!keepEdits) {
    $("ndb-chu-de").value = b.chu_de;
    $("ndb-goc").value = b.goc_trien_khai;
    $("ndb-dang").value = b.dang_bai;
    $("ndb-gio").value = b.gio_du_kien;
    $("ndb-muc-tieu").value = b.muc_tieu;
    $("ndb-tieu-de").value = b.tieu_de;
    $("ndb-noi-dung").value = b.noi_dung;
    $("ndb-hashtags").value = b.hashtags;
    $("ndb-phu-de").value = b.phu_de || "";
    $("ndb-canh").value = b.canh_anh || "";
    $("ndb-ghi-chu").value = b.ghi_chu;
    ndb.dirty = false;
  }
  ndbCount();
  $("ndb-plan").open = !b.noi_dung;

  const badges = $("ndb-badges");
  badges.replaceChildren(ndBadge(ND_STATUS[b.trang_thai] || [b.trang_thai, "none"]), ndBadge(ND_IMG[b.anh_trang_thai] || [b.anh_trang_thai, "none"]));
  const err = b.trang_thai === "loi" || (b.loi && b.trang_thai === "chua_viet") || (b.loi && b.trang_thai === "da_viet") ? b.loi : "";
  ndShowError($("ndb-error"), err ? `Lần viết gần nhất lỗi: ${err}` : "");

  // Phiên bản
  const vs = $("ndb-versions");
  $("ndb-versions-wrap").hidden = b.phien_ban.length < 2;
  vs.replaceChildren(h("option", { value: "" }, "Phiên bản hiện tại"),
    ...b.phien_ban.map((p) => h("option", { value: String(p.so) }, `Bản ${p.so} · ${p.nguon === "ai" ? "Claude" : "sửa tay"} · ${ndFmtTime(p.tao_luc)}`)));

  // Nút
  const writing = b.trang_thai === "dang_viet", imaging = b.anh_trang_thai === "dang_tao";
  const wb = $("ndb-write");
  wb.disabled = writing;
  wb.querySelector("span").textContent = writing ? "Đang viết..." : b.noi_dung ? "Viết lại" : "Viết bài";
  $("ndb-approve").querySelector("span").textContent = b.trang_thai === "da_duyet" ? "Bỏ duyệt" : "Duyệt";
  $("ndb-approve").disabled = writing || !b.noi_dung;
  $("ndb-posted").textContent = b.trang_thai === "da_dang" ? "Bỏ đánh dấu đã đăng" : "Đã đăng";
  $("ndb-posted").disabled = writing || !b.noi_dung;
  $("ndb-skip").textContent = b.trang_thai === "bo_qua" ? "Dùng lại bài" : "Bỏ qua bài";
  $("ndb-skip").disabled = writing;
  $("ndb-copy").disabled = !b.noi_dung;
  const chat = $("ndb-chat");
  chat.hidden = !((b.chat_url || "").startsWith("https://claude.ai/chat/") || (b.chat_url || "").startsWith("https://chatgpt.com/c/"));
  if (!chat.hidden) { chat.href = b.chat_url; chat.textContent = `Mở cuộc trò chuyện ${b.ai_viet === "chatgpt" ? "ChatGPT" : "Claude"}`; }

  ndbImage(b, imaging);
  ndbNgan(b, imaging);
  ndbDang(b);
}

/** Phần riêng của kiểu NGẮN HÀI HƯỚC: ô phụ đề + cảnh vẽ ảnh, nút Vẽ lại phụ đề (chỉ khi ảnh đang chọn còn bản gốc không chữ). */
function ndbNgan(b, imaging) {
  const ngan = b.kieu_bai === "ngan_hai";
  $("ndb-ngan").hidden = !ngan;
  if (!ngan) return;
  const cur = (b.anh || []).find((a) => a.chon);
  const tuVe = !!(cur && cur.co_goc);
  $("ndb-ve-pd").hidden = !tuVe;
  $("ndb-ve-pd").disabled = imaging;
  $("ndb-ngan-note").textContent = tuVe
    ? "Phụ đề do AutoReup vẽ: sửa câu phụ đề rồi bấm Vẽ lại phụ đề (nhanh, không dùng AI)."
    : cur ? "Phụ đề do AI vẽ trên ảnh: sửa câu phụ đề không đổi ảnh đã tạo, hãy bấm Tạo ảnh khác. Nếu AI hay vẽ sai dấu, đổi Page sang \"AutoReup vẽ phụ đề\"."
      : "Phụ đề sẽ nằm trên ảnh. Nhân vật lấy theo mô tả cố định của Page.";
}

/** Khối "Đăng lên Facebook" của hộp thoại: trạng thái, lý do chưa đăng được, các nút. Đăng thật chỉ bật khi bài ĐÃ DUYỆT. */
function ndbDang(b) {
  const dst = b.dang_trang_thai || "";
  const linked = !!b.dich_dang_id;
  const busy = dst === "cho" || dst === "dang";
  const khoa = dst === "da_bam" || dst === "da_dang";
  const coAnh = !!b.anh_id && b.anh_trang_thai === "xong";
  $("ndb-dang-badge").replaceChildren(dst && ND_POST[dst] ? ndBadge(ND_POST[dst]) : "");
  let note = "";
  if (!linked) note = "Page này chưa liên kết với Nơi đăng Facebook: nhập Page Facebook ở tab Page để đăng.";
  else if (dst === "da_bam") note = (b.dang_loi || "Đã bấm Đăng nhưng chưa rõ bài đã lên chưa.") + " Hãy mở Facebook kiểm tra rồi xác nhận bên dưới. AutoReup sẽ KHÔNG tự đăng lại.";
  else if (dst === "loi") note = "Lần đăng gần nhất lỗi (chắc chắn chưa có bài): " + b.dang_loi;
  else if (busy || dst === "chay_thu") note = b.dang_buoc || "";
  else if (dst === "da_dang") note = b.dang_buoc && b.dang_buoc !== "Đã đăng" ? b.dang_buoc : `Đã đăng lúc ${ndFmtTime(b.dang_luc)}.`;
  else if (!coAnh) note = "Bài cần có ảnh để đăng (bộ đăng cần ít nhất một ảnh).";
  else if (b.trang_thai !== "da_duyet") note = "Chỉ đăng bài ĐÃ DUYỆT: hãy đọc lại rồi bấm Duyệt. Chạy thử thì không cần duyệt.";
  else note = "Sẵn sàng. Nên Chạy thử trước để xem trình soạn bài của Facebook trông thế nào.";
  $("ndb-dang-note").textContent = note;
  const duoc = linked && !busy && !khoa && !!b.noi_dung && coAnh;
  $("ndb-dry").disabled = !(duoc && ["da_viet", "da_duyet"].includes(b.trang_thai));
  $("ndb-post").disabled = !(duoc && b.trang_thai === "da_duyet");
  $("ndb-dang-ok").hidden = $("ndb-dang-chua").hidden = dst !== "da_bam";
  $("ndb-dry").hidden = $("ndb-post").hidden = dst === "da_bam" || dst === "da_dang";
  const img = $("ndb-dry-img");
  img.hidden = !b.chay_thu_luc;
  if (b.chay_thu_luc) img.href = `/api/noi-dung/bai/${b.id}/chay-thu.png?t=${encodeURIComponent(b.chay_thu_luc)}`;
}

function ndbImage(b, imaging) {
  const cur = b.anh.find((a) => a.chon) || null;
  const frame = $("ndb-img");
  frame.replaceChildren();
  frame.dataset.state = imaging ? "dang_tao" : b.anh_trang_thai;
  if (cur) frame.append(h("img", { src: `/api/noi-dung/anh/${cur.id}`, alt: `Ảnh minh hoạ bài ${b.ma}` }));
  else frame.append(ndIcon(imaging ? "ui-refresh" : "ui-image"), h("span", {}, imaging ? "Đang tạo ảnh..." : b.anh_trang_thai === "bo_qua" ? "Bài này không dùng ảnh" : "Chưa có ảnh"));
  const th = $("ndb-img-thumbs");
  th.replaceChildren(...(b.anh.length > 1 ? b.anh.map((a) => h("button", { type: "button", class: "nd-th", "aria-pressed": a.chon ? "true" : "false", title: `Ảnh ${a.so} · ${a.nguon === "gemini" ? "Gemini" : "Meta AI"}`,
    onclick: () => ndBusy(null, async () => { ndbFill(await ndApi("PUT", `/bai/${b.id}/anh-chinh`, { anh_id: a.id }), ndb.dirty); ndLoadPosts(); }) },
    h("img", { src: `/api/noi-dung/anh/${a.id}`, alt: `Ảnh ${a.so}`, loading: "lazy" }))) : []));
  $("ndb-img-note").textContent = b.anh_loi && ["loi", "chua", "xong"].includes(b.anh_trang_thai) ? `Lần tạo ảnh gần nhất lỗi: ${b.anh_loi}`
    : cur ? `Ảnh ${cur.so} · ${cur.nguon === "gemini" ? "Gemini" : "Meta AI (Gemini không tạo được)"} · ${ndFmtTime(cur.tao_luc)}` : "";
  const mk = $("ndb-make-img");
  mk.disabled = imaging || !b.noi_dung || b.trang_thai === "dang_viet";
  mk.querySelector("span").textContent = imaging ? "Đang tạo ảnh..." : cur ? "Tạo ảnh khác" : "Tạo ảnh";
  const dl = $("ndb-dl-img");
  dl.hidden = !cur;
  if (cur) { dl.href = `/api/noi-dung/anh/${cur.id}`; dl.download = `${b.ma}-${b.id.slice(0, 6)}.jpg`; }
  $("ndb-del-img").hidden = !cur;
  const skip = $("ndb-skip-img");
  skip.textContent = b.anh_trang_thai === "bo_qua" ? "Dùng ảnh cho bài này" : "Không dùng ảnh";
  skip.disabled = imaging;
}

$("ndb-versions").addEventListener("change", (e) => {
  const so = Number(e.target.value);
  const p = ndb.data && ndb.data.phien_ban.find((x) => x.so === so);
  if (!p) return;
  $("ndb-tieu-de").value = p.tieu_de;
  $("ndb-noi-dung").value = p.noi_dung;
  $("ndb-hashtags").value = p.hashtags;
  ndb.dirty = true;
  ndbCount();
  ndToast(`Đang xem bản ${so}. Bấm Lưu chỉnh sửa để dùng bản này.`);
});

function ndbPayload() {
  return {
    chu_de: $("ndb-chu-de").value, goc_trien_khai: $("ndb-goc").value, dang_bai: $("ndb-dang").value, muc_tieu: $("ndb-muc-tieu").value,
    gio_du_kien: $("ndb-gio").value || undefined, ghi_chu: $("ndb-ghi-chu").value, tieu_de: $("ndb-tieu-de").value,
    noi_dung: $("ndb-noi-dung").value, hashtags: $("ndb-hashtags").value,
    phu_de: $("ndb-phu-de").value, canh_anh: $("ndb-canh").value,
  };
}

async function ndbSave(quiet) {
  const b = await ndApi("PUT", "/bai/" + ND.openId, ndbPayload());
  ndb.dirty = false;
  ndbFill(b, false);
  if (!quiet) ndToast("Đã lưu");
  ndLoadPosts();
  return b;
}

$("ndb-close").addEventListener("click", () => $("nd-bai").close());
$("nd-bai").addEventListener("close", () => { ND.openId = ""; });
$("ndb-save").addEventListener("click", (e) => ndBusy(e.currentTarget, () => ndbSave(false)));
$("ndb-write").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  const b = ndb.data;
  if (b.noi_dung && !(await confirmDialog("Viết lại bài này bằng Claude?\nBản hiện tại vẫn được giữ trong danh sách phiên bản.", { title: "Viết lại", ok: "Viết lại" }))) return;
  if (ndb.dirty) await ndbSave(true);
  await ndWrite(ND.openId);
}));
$("ndb-copy").addEventListener("click", async () => {
  const text = $("ndb-noi-dung").value;
  try { await navigator.clipboard.writeText(text); ndToast("Đã sao chép bài viết"); } catch { ndToast("Trình duyệt không cho sao chép"); }
});

async function ndbSetStatus(btn, status) {
  await ndBusy(btn, async () => {
    if (ndb.dirty) await ndbSave(true);
    ndbFill(await ndApi("POST", `/bai/${ND.openId}/trang-thai`, { trang_thai: status }), false);
    ndLoadPosts();
  });
}
$("ndb-approve").addEventListener("click", (e) => ndbSetStatus(e.currentTarget, ndb.data.trang_thai === "da_duyet" ? "da_viet" : "da_duyet"));
$("ndb-posted").addEventListener("click", (e) => ndbSetStatus(e.currentTarget, ndb.data.trang_thai === "da_dang" ? "da_duyet" : "da_dang"));
$("ndb-skip").addEventListener("click", (e) => ndbSetStatus(e.currentTarget, ndb.data.trang_thai === "bo_qua" ? (ndb.data.noi_dung ? "da_viet" : "chua_viet") : "bo_qua"));

$("ndb-make-img").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  if (ndb.dirty) await ndbSave(true);
  await ndMakeImage(ND.openId);
}));
$("ndb-skip-img").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  ndbFill(await ndApi("PUT", `/bai/${ND.openId}/bo-qua-anh`, { bo: ndb.data.anh_trang_thai !== "bo_qua" }), ndb.dirty);
  ndLoadPosts();
}));
$("ndb-del-img").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  const cur = ndb.data.anh.find((a) => a.chon);
  if (!cur || !(await confirmDialog("Xoá ảnh này?", { title: "Xoá ảnh", ok: "Xoá", danger: true }))) return;
  ndbFill(await ndApi("DELETE", `/bai/${ND.openId}/anh/${cur.id}`), ndb.dirty);
  ndLoadPosts();
}));
$("ndb-dry").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  if (ndb.dirty) await ndbSave(true);
  await ndApi("POST", `/bai/${ND.openId}/dang`, { chay_thu: true });
  ndToast("Đã xếp hàng chạy thử đăng (chỉ dừng trước nút Đăng, không đăng gì)");
  await ndAfterAction();
}));
$("ndb-post").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  const b = ndb.data;
  if (!(await confirmDialog(`Đăng CÔNG KHAI bài ${b.ma} lên Page "${b.ten_trang}"?\nBài hiện ngay với mọi người. AutoReup không thu hồi được: muốn gỡ bạn phải tự xoá trên Facebook.\nChỉ đăng khi bạn đã đọc kỹ chữ và ảnh.`,
    { title: "Đăng lên Facebook", ok: "Đăng công khai", danger: true }))) return;
  if (ndb.dirty) await ndbSave(true);
  await ndApi("POST", `/bai/${ND.openId}/dang`, { chay_thu: false });
  ndToast("Đã xếp hàng đăng bài");
  await ndAfterAction();
}));
for (const [id, daLen] of [["ndb-dang-ok", true], ["ndb-dang-chua", false]]) {
  $(id).addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
    if (!daLen && !(await confirmDialog("Xác nhận bài CHƯA lên Facebook và cho phép đăng lại?\nNếu bài thực ra đã lên, đăng lại sẽ tạo bài trùng.", { title: "Chưa lên", ok: "Cho đăng lại", danger: true }))) return;
    ndbFill(await ndApi("POST", `/bai/${ND.openId}/dang/xac-nhan`, { da_len: daLen }), ndb.dirty);
    ndLoadPosts();
  }));
}
$("ndb-ve-pd").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  if (ndb.dirty) await ndbSave(true);
  ndbFill(await ndApi("POST", `/bai/${ND.openId}/phu-de`), ndb.dirty);
  ndToast("Đã vẽ lại phụ đề");
  ndLoadPosts();
}));
$("ndb-prompt").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  const parts = [(await ndApi("GET", `/bai/${ND.openId}/prompt-xem-truoc?loai=viet_bai`)).prompt];
  if (ndb.data.noi_dung) parts.push((await ndApi("GET", `/bai/${ND.openId}/prompt-xem-truoc?loai=anh_bai`)).prompt);
  ndShowPrompt(ndb.data.noi_dung ? "Prompt viết bài và prompt tạo ảnh" : "Prompt viết bài", parts);
}));

// ---------------------------------------------------------------- bộ lọc và thanh công cụ

$("nd-page").addEventListener("change", async (e) => {
  ND.pageId = e.target.value;
  ND.planId = "";
  ND.status = "";
  ND.sel.clear();
  try { localStorage.setItem("nd-page", ND.pageId); } catch { /* bỏ qua */ }
  await ndLoadPlans();
  await ndLoadPosts();
});
$("nd-plan").addEventListener("change", async (e) => { ND.planId = e.target.value; ND.sel.clear(); ndRenderPlanNote(); await ndLoadPosts(); });
let ndQTimer = null;
$("nd-q").addEventListener("input", () => { clearTimeout(ndQTimer); ndQTimer = setTimeout(() => ndLoadPosts().catch(() => {}), 250); });
$("nd-new-plan").addEventListener("click", (e) => ndBusy(e.currentTarget, ndOpenPlanDialog));
$("nd-export").addEventListener("click", () => {
  const k = ND.plans.find((x) => x.id === ND.planId) || ND.plans.find((x) => x.trang_thai === "xong");
  if (!k) { ndToast("Chưa có kế hoạch để xuất."); return; }
  location.href = `/api/noi-dung/ke-hoach/${k.id}/xuat?dinh_dang=csv`;
});
$("nd-bulk-write").addEventListener("click", (e) => ndBulk("write", e.currentTarget));
$("nd-bulk-image").addEventListener("click", (e) => ndBulk("image", e.currentTarget));
$("nd-bulk-clear").addEventListener("click", () => { ND.sel.clear(); ndRenderList(); });
