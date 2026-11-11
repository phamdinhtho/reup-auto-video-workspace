/* Trang Kết quả video (dùng chung cho mọi quy trình): bên trái danh sách video gốc đã/đang xử lý kèm tiến độ các bước và nhóm (Sẵn sàng / Thiếu bước / Lỗi /
   Đang xử lý / Đã đăng); bên phải chi tiết một video: từng công đoạn của quy trình chuẩn (xong / lỗi / cần làm lại / chưa làm / đang chạy) kèm thời điểm, lỗi, nút
   Xem kết quả và Làm lại từ bước này, rồi các thành phẩm và việc chúng có ĐƯỢC vào hàng chờ Studio không (cổng ở backend/services/tang/san_sang.py).
   Dữ liệu: GET /api/tang/ket-qua và /api/tang/ket-qua/{mã}. Xem kết quả bước dùng `viewStage` của Kho (pages/library/stages.js). Chữ từ server gán bằng textContent. */

const KQ_NHOM = [["tat_ca", "Tất cả"], ["san_sang", "Sẵn sàng"], ["thieu", "Thiếu bước"], ["chua_co_tp", "Chưa có thành phẩm"], ["loi", "Lỗi"], ["dang_xu_ly", "Đang xử lý"], ["da_dang", "Đã đăng"]];
const KQ_NHOM_BADGE = { san_sang: ["done", "Sẵn sàng"], da_dang: ["done", "Đã đăng"], dang_xu_ly: ["running", "Đang xử lý"], loi: ["error", "Lỗi"], thieu: ["paused", "Thiếu bước"], chua_co_tp: ["none", "Chưa có thành phẩm"] };
const KQ_BUOC_BADGE = { done: ["done", "Xong"], running: ["running", "Đang chạy"], failed: ["error", "Lỗi"], stale: ["paused", "Cần làm lại"], pending: ["none", "Chưa làm"] };
const kq = { ds: [], loc: "tat_ca", tim: "", chon: new URLSearchParams(location.search).get("id") || "", ct: null, timer: null };

const kqEl = (tag, cls, ...kids) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  for (const k of kids) if (k != null && k !== false) e.append(k);
  return e;
};

const kqGio = (iso) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
  return m ? `${m[4]}:${m[5]} ${m[3]}/${m[2]}` : "";
};

async function kqApi(url, method = "GET", body) {
  const res = await fetch(url, body === undefined ? { method } : { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Yêu cầu không thành công");
  return d;
}

// ---------------------------------------------------------------- danh sách
function kqRenderFilters() {
  const box = document.getElementById("kq-filters");
  box.textContent = "";
  const dem = Object.fromEntries(KQ_NHOM.map(([k]) => [k, 0]));
  for (const r of kq.ds) { dem.tat_ca++; dem[r.nhom]++; }
  for (const [k, ten] of KQ_NHOM) {
    const b = kqEl("button", "kq-pill", ten, kqEl("span", null, String(dem[k])));
    b.type = "button";
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", String(k === kq.loc));
    b.addEventListener("click", () => { kq.loc = k; kqRenderList(); kqRenderFilters(); });
    box.append(b);
  }
}

function kqRenderList() {
  const q = kq.tim.trim().toLowerCase();
  const ds = kq.ds.filter((r) => (kq.loc === "tat_ca" || r.nhom === kq.loc) && (!q || `${r.tieu_de} ${r.kenh} ${r.quy_trinh || ""}`.toLowerCase().includes(q)));
  const ul = document.getElementById("kq-list");
  ul.textContent = "";
  for (const r of ds) {
    const [st, chu] = KQ_NHOM_BADGE[r.nhom] || ["none", r.nhom];
    const bar = kqEl("span", "kq-mini", kqEl("i"));
    bar.firstChild.style.width = r.tong ? `${Math.round((r.xong / r.tong) * 100)}%` : "0%";
    bar.dataset.state = r.nhom;
    const a = kqEl("button", "kq-row", kqEl("b", null, r.tieu_de || "(Không có tiêu đề)"),
      kqEl("small", null, [r.nen_tang, r.quy_trinh || "chưa rõ quy trình"].filter(Boolean).join(" · ")),
      kqEl("span", "kq-row-f", bar, kqEl("span", "kq-num", `${r.xong}/${r.tong}`), stateBadge(st, chu)));
    a.type = "button";
    a.setAttribute("aria-current", String(r.ma === kq.chon));
    a.addEventListener("click", () => kqMo(r.ma));
    ul.append(kqEl("li", null, a));
  }
  const trong = document.getElementById("kq-list-empty");
  trong.hidden = ds.length > 0;
  trong.textContent = ds.length ? "" : kq.ds.length ? "Không có video nào khớp." : "Chưa có video nào được xử lý.";
}

// ---------------------------------------------------------------- chi tiết
function kqBuoc(d, b, idx) {
  const [st, chu] = KQ_BUOC_BADGE[b.state] || ["none", b.state];
  const acts = kqEl("div", "kq-acts");
  if (b.state === "done" || b.state === "failed") {
    const xem = kqEl("button", "btn secondary small", "Xem kết quả");
    xem.type = "button";
    xem.addEventListener("click", () => viewStage({ id: d.ma }, b));
    acts.append(xem);
  }
  if (b.state !== "running" && b.key !== "download") {
    const lai = kqEl("button", "btn secondary small", "Làm lại từ bước này");
    lai.type = "button";
    lai.disabled = d.flow === "running";
    lai.title = d.flow === "running" ? "Video đang trong quy trình" : "Xoá kết quả của bước này và các bước sau để quy trình chạy lại";
    lai.addEventListener("click", () => kqLamLai(d, b));
    acts.append(lai);
  }
  return kqEl("li", "kq-step", kqEl("span", "kq-n", String(idx)), kqEl("div", "kq-step-main", kqEl("b", null, b.label),
    kqEl("small", null, b.at ? `${kqGio(b.at)}${b.manual ? " · làm tay" : ""}` : ""), b.error ? kqEl("div", "kq-err", b.error) : null),
    stateBadge(st, chu), acts, kqBuocCon(b));
}

// Chi tiết từng bước con của một bước (server lưu cùng bản ghi bước nên còn sau khi tác vụ lồng tiếng hết hạn): gập vào `<details>`, tự mở khi có
// bước lỗi để thấy ngay chỗ hỏng. Dùng lại lớp `.wfa-bsteps` của trang Quy trình (CSS toàn cục). Chữ từ server chỉ gán bằng textContent.
const KQ_BUOC_CON = { pending: "Chờ", running: "Đang chạy", done: "Xong", error: "Lỗi", skip: "Bỏ qua" };

function kqBuocCon(b) {
  const ds = Array.isArray(b.steps) ? b.steps : [];
  if (!ds.length) return null;
  const ul = kqEl("ul", "wfa-bsteps");
  for (const s of ds) {
    const li = kqEl("li");
    li.dataset.state = s.status;
    const giay = typeof s.seconds === "number" ? ` · ${s.seconds}s` : "";
    li.append(kqEl("span", "bs-name", s.name), kqEl("span", "bs-meta", `${KQ_BUOC_CON[s.status] || s.status}${giay}`));
    if (s.detail) li.append(kqEl("div", "bs-detail hint", s.detail));
    ul.append(li);
  }
  const det = kqEl("details", "wfa-bsteps-wrap", kqEl("summary", null, `Chi tiết ${ds.length} bước`), ul);
  det.open = ds.some((s) => s.status === "error");
  return det;
}

async function kqLamLai(d, b) {
  const ok = await confirmDialog(`Làm lại từ bước «${b.label}»? Kết quả của bước này và các bước sau sẽ bị xoá; thành phẩm hiện có giữ nguyên cho tới khi quy trình chạy xong lần mới.`,
    { title: "Làm lại từ bước này?", ok: "Làm lại", cancel: "Thôi" });
  if (!ok) return;
  try {
    await kqApi(`/api/library/${encodeURIComponent(d.ma)}/stages/${encodeURIComponent(b.key)}/rerun`, "POST");
    toast("Đã đặt video về chưa xử lý: quy trình (chạy tay hoặc theo lịch) sẽ làm lại từ bước này");
    await kqTai(true);
  } catch (e) { toast(e.message); }
}

async function kqDuyet(tp, bat) {
  const ok = await confirmDialog(bat
    ? "Duyệt thủ công cho thành phẩm này vào hàng chờ Studio dù chưa đủ các bước? Hệ thống ghi lại dấu duyệt này. Chỉ nên dùng cho video cũ chưa có bản ghi các bước."
    : "Bỏ dấu duyệt thủ công? Thành phẩm sẽ phải đủ các bước mới vào được hàng chờ Studio.", { title: bat ? "Duyệt thủ công?" : "Bỏ duyệt thủ công?", ok: bat ? "Duyệt" : "Bỏ duyệt", cancel: "Thôi", danger: bat });
  if (!ok) return;
  try {
    await kqApi(`/api/tang/ket-qua/${encodeURIComponent(tp.id)}/duyet`, "PUT", { bat, ghi_chu: "Duyệt thủ công từ trang Kết quả video" });
    await kqTai(true);
  } catch (e) { toast(e.message); }
}

function kqThanhPham(d, tp) {
  const [st, chu] = tp.da_hoan_thanh ? ["done", "Đã đăng xong"] : tp.san_sang ? ["done", tp.duyet_tay ? "Vào được hàng chờ (duyệt tay)" : "Vào được hàng chờ Studio"] : ["error", "Chưa vào được hàng chờ"];
  const mo = kqEl("a", "btn secondary small", "Mở trong Kho");
  mo.href = `library.html?open=${encodeURIComponent(tp.id)}`;
  mo.target = "_blank";
  mo.rel = "noopener noreferrer";
  const reels = kqEl("a", "btn secondary small", "Đăng ở Reels");
  reels.href = "reels.html";
  const duyet = kqEl("button", "btn secondary small", tp.duyet_tay ? "Bỏ duyệt thủ công" : "Duyệt thủ công");
  duyet.type = "button";
  duyet.disabled = tp.mat_file;
  duyet.addEventListener("click", () => kqDuyet(tp, !tp.duyet_tay));
  const lyDo = tp.san_sang || tp.da_hoan_thanh ? null : kqEl("ul", "kq-why", ...tp.ly_do.map((l) => kqEl("li", null, l)));
  return kqEl("div", "kq-sp", kqEl("div", "kq-sp-h", kqEl("b", null, tp.tieu_de || "(Thành phẩm)"), stateBadge(st, chu)),
    tp.duyet_tay ? kqEl("small", "kq-muted", `Duyệt thủ công lúc ${kqGio(tp.duyet_tay.at)}${tp.duyet_tay.ghi_chu ? ` · ${tp.duyet_tay.ghi_chu}` : ""}`) : null, lyDo,
    kqEl("div", "kq-acts", mo, tp.san_sang && !tp.da_hoan_thanh ? reels : null, tp.da_hoan_thanh ? null : duyet));
}

function kqRenderDetail() {
  const box = document.getElementById("kq-detail");
  const d = kq.ct;
  box.textContent = "";
  if (!d) { box.append(kqEl("div", "kq-empty", "Chọn một video ở bên trái để xem các bước xử lý và kết quả của nó.")); return; }
  const dung = d.buoc.filter((b) => b.state !== "off" && b.key !== "publish");
  const khong = d.buoc.filter((b) => b.state === "off" || b.key === "publish");
  const sanSang = d.thanh_pham.filter((t) => t.san_sang && !t.da_hoan_thanh).length;
  const xongHet = d.biet_quy_trinh && !d.ly_do.length;
  const [kt, kchu] = sanSang ? ["done", `Đủ điều kiện: ${sanSang} thành phẩm vào được hàng chờ Studio`]
    : d.thanh_pham.length && d.thanh_pham.every((t) => t.da_hoan_thanh) ? ["done", "Đã đăng xong mọi thành phẩm"]
    : xongHet ? ["paused", "Đã xong các bước nhưng chưa có thành phẩm trong Kho"] : ["error", "Chưa đủ điều kiện vào hàng chờ Studio"];
  box.append(kqEl("div", "kq-head", kqEl("h2", null, d.tieu_de || "(Không có tiêu đề)"),
    kqEl("small", null, [d.nen_tang, d.kenh, d.quy_trinh ? `Quy trình «${d.quy_trinh}»` : "Chưa rõ quy trình", d.thoi_luong ? `${Math.round(d.thoi_luong)} giây` : ""].filter(Boolean).join(" · "))));
  const banner = kqEl("div", "kq-verdict", stateBadge(kt, kchu), kqEl("span", "kq-num", `${d.xong}/${d.tong} bước xong${d.loi ? ` · ${d.loi} lỗi` : ""}${d.thieu ? ` · ${d.thieu} chưa xong` : ""}`));
  banner.dataset.state = kt;
  box.append(banner);
  if (!sanSang && d.ly_do.length) box.append(kqEl("ul", "kq-why", ...d.ly_do.map((l) => kqEl("li", null, l))));
  box.append(kqEl("h3", "kq-h3", "Các bước xử lý"), kqEl("ol", "kq-steps", ...dung.map((b, i) => kqBuoc(d, b, i + 1))));
  if (khong.length) box.append(kqEl("p", "kq-muted", `Không dùng với quy trình này: ${khong.map((b) => b.label).join(", ")}.`));
  box.append(kqEl("h3", "kq-h3", `Thành phẩm (${d.thanh_pham.length})`));
  if (!d.thanh_pham.length) box.append(kqEl("div", "kq-empty", "Chưa có thành phẩm nào của video này trong Kho."));
  for (const tp of d.thanh_pham) box.append(kqThanhPham(d, tp));
}

async function kqMo(ma) {
  kq.chon = ma;
  history.replaceState(null, "", `ket-qua.html?id=${encodeURIComponent(ma)}`);
  kqRenderList();
  await kqTai(false);
}

async function kqTai(lamMoiDs) {
  if (kq.chon) {
    try { kq.ct = await kqApi(`/api/tang/ket-qua/${encodeURIComponent(kq.chon)}`); }
    catch (e) { kq.ct = null; toast(e.message); }
    if (kq.ct) kq.chon = kq.ct.ma;                         // mở từ mã thành phẩm thì chuyển sang mã video gốc
  } else kq.ct = null;
  kqRenderDetail();
  if (lamMoiDs) await kqTaiDs();
}

async function kqTaiDs() {
  try { kq.ds = await kqApi("/api/tang/ket-qua"); } catch { kq.ds = []; }
  kqRenderFilters();
  kqRenderList();
}

document.getElementById("kq-q").addEventListener("input", (e) => { kq.tim = e.target.value; kqRenderList(); });
(async () => {
  await kqTaiDs();
  await kqTai(false);
  kqRenderList();
  // video đang xử lý thì tự làm mới để thấy tiến độ; không thì thôi
  setInterval(() => { if (!document.hidden && (kq.ds.some((r) => r.nhom === "dang_xu_ly") || (kq.ct && kq.ct.flow === "running"))) kqTai(true); }, 6000);
})();
