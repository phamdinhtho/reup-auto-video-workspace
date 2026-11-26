// Tab "Link đã lưu" của Kho (26/11/2026, người dùng: "chưa có 1 nơi quản lý các link (video đã lưu) với chức năng xóa nhưng giữ lại link"), tiền tố `lk`:
// mọi video gốc đã lưu (kể cả đã xoá file), lọc Còn file / Đã xoá file / Loại bỏ, tìm, chọn nhiều, "Xoá file, giữ link" (GET /api/library/links,
// POST /api/library/links/xoa-file; server tự kiểm từng mã). Chữ từ server chỉ qua textContent; link chỉ đặt vào href khi là http(s).

const lk = { ds: [], dem: null, loc: "tat_ca", q: "", chon: new Set(), hien: 100, ban: false };
const LK_LOC = [["tat_ca", "Tất cả"], ["con_file", "Còn file"], ["da_xoa", "Đã xoá file"], ["loai_bo", "Loại bỏ"]];
const LK_XU_LY = { none: "Chưa xử lý", running: "Đang xử lý", paused: "Tạm dừng", done: "Đã xử lý", error: "Lỗi xử lý" };

function lkEl(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function lkGB(b) {
  const n = Number(b) || 0;
  if (n >= 1e9) return `${(n / 1e9).toFixed(1).replace(".", ",")} GB`;
  if (n >= 1e6) return `${Math.round(n / 1e6)} MB`;
  return n ? `${Math.max(1, Math.round(n / 1e3))} KB` : "0";
}

function lkNgay(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s || ""));
  return m ? `${m[3]}/${m[2]}/${m[1]}` : "";
}

const lkLink = (u) => (/^https?:\/\//.test(u || "") ? u : "");

function lkHop(d) {
  if (lk.loc === "con_file" && !d.co_file) return false;
  if (lk.loc === "da_xoa" && (d.co_file || d.loai_bo)) return false;
  if (lk.loc === "loai_bo" && !d.loai_bo) return false;
  if (!lk.q) return true;
  return [d.tieu_de, d.tieu_de_vi, d.kenh, d.url, d.nen_tang].some((x) => String(x || "").toLowerCase().includes(lk.q));
}

// `chiDem`: lúc mở trang chỉ cần số trên tab, không vẽ bảng
async function libLinksLoad(chiDem = false) {
  if (lk.ban) return;
  lk.ban = true;
  try {
    const res = await fetch("/api/library/links");
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không đọc được danh sách link");
    lk.ds = d.links || [];
    lk.dem = d.dem || null;
    const con = new Set(lk.ds.filter((x) => !x.khong_xoa).map((x) => x.id));
    for (const id of [...lk.chon]) if (!con.has(id)) lk.chon.delete(id);      // video vừa xoá file / đang xử lý thì bỏ khỏi lựa chọn
    const el = $("lib-count-links");
    if (el) el.textContent = String(lk.ds.length);
    if (!chiDem || lib.tab === "links") lkRender();
  } catch (e) {
    if (!chiDem) { $("lk-list").textContent = ""; $("lk-list").append(lkEl("p", "hint", e.message)); }
  } finally {
    lk.ban = false;
  }
}

function lkRender() {
  const dem = lk.dem || { tong: 0, con_file: 0, da_xoa_file: 0, loai_bo: 0, dung_luong: 0 };
  const sum = $("lk-sum");
  sum.textContent = "";
  for (const [so, nhan, cls] of [[dem.tong, "link đã lưu", ""], [dem.con_file, `còn file · ${lkGB(dem.dung_luong)}`, "is-file"], [dem.da_xoa_file, "đã xoá file", ""], [dem.loai_bo, "loại bỏ", ""]]) {
    const o = lkEl("div", "lk-kpi " + cls);
    o.append(lkEl("b", null, String(so || 0)), lkEl("span", null, nhan));
    sum.append(o);
  }

  const loc = $("lk-loc");
  if (!loc.childElementCount) {
    for (const [ma, nhan] of LK_LOC) {
      const lab = lkEl("label");
      const r = document.createElement("input");
      r.type = "radio";
      r.name = "lk-loc";
      r.value = ma;
      r.addEventListener("change", () => { lk.loc = ma; lk.hien = 100; lkRender(); });
      lab.append(r, lkEl("span", null, nhan));
      loc.append(lab);
    }
  }
  const dang = loc.querySelector(`input[value="${lk.loc}"]`);
  if (dang) dang.checked = true;

  const hien = lk.ds.filter(lkHop);
  const list = $("lk-list");
  list.textContent = "";
  if (!hien.length) {
    list.append(lkEl("p", "lk-empty", lk.ds.length ? "Không có link nào khớp bộ lọc." : "Kho chưa có video nào lưu từ link."));
  } else {
    const chonDuoc = hien.filter((d) => !d.khong_xoa);
    const head = lkEl("div", "lk-row lk-row-h");
    head.setAttribute("role", "row");
    const tatCa = document.createElement("input");
    tatCa.type = "checkbox";
    tatCa.setAttribute("aria-label", "Chọn tất cả video còn file đang hiện");
    tatCa.checked = chonDuoc.length > 0 && chonDuoc.every((d) => lk.chon.has(d.id));
    tatCa.indeterminate = !tatCa.checked && chonDuoc.some((d) => lk.chon.has(d.id));
    tatCa.disabled = !chonDuoc.length;
    tatCa.addEventListener("change", () => { for (const d of chonDuoc) { if (tatCa.checked) lk.chon.add(d.id); else lk.chon.delete(d.id); } lkRender(); });
    head.append(tatCa, ...["Video", "Link", "File", "Xử lý", ""].map((t) => { const c = lkEl("span", null, t); c.setAttribute("role", "columnheader"); return c; }));
    list.append(head);
    for (const d of hien.slice(0, lk.hien)) list.append(lkRow(d));
  }
  const more = $("lk-more");
  more.hidden = hien.length <= lk.hien;
  more.textContent = `Xem thêm (còn ${Math.max(0, hien.length - lk.hien)} link)`;
  lkBar();
}

function lkRow(d) {
  const row = lkEl("div", "lk-row");
  row.setAttribute("role", "row");
  row.dataset.state = d.co_file ? "file" : d.loai_bo ? "loai_bo" : "da_xoa";
  const chon = document.createElement("input");
  chon.type = "checkbox";
  chon.checked = lk.chon.has(d.id);
  chon.disabled = !!d.khong_xoa;
  chon.title = d.khong_xoa || "Chọn để xoá file, giữ link";
  chon.setAttribute("aria-label", `Chọn ${d.tieu_de_vi || d.tieu_de}`);
  chon.addEventListener("change", () => { if (chon.checked) lk.chon.add(d.id); else lk.chon.delete(d.id); lkRender(); });

  const ten = lkEl("div", "lk-name");
  const t = lkEl("b", null, d.tieu_de_vi || d.tieu_de || "(không có tên)");
  t.title = d.tieu_de_vi && d.tieu_de !== d.tieu_de_vi ? `Tên gốc: ${d.tieu_de}` : d.tieu_de;
  ten.append(t, lkEl("small", null, [d.phan, d.da_chia ? `đã chia ${d.da_chia} phần` : "", d.nen_tang, d.kenh, d.luu_luc ? `lưu ${lkNgay(d.luu_luc)}` : ""].filter(Boolean).join(" · ")));

  const link = lkEl("div", "lk-link");
  const url = lkLink(d.url);
  if (url) {
    const a = lkEl("a", null, url.replace(/^https?:\/\/(www\.)?/, ""));
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.title = url;
    const chep = lkEl("button", "btn secondary icon-btn lk-copy");
    chep.type = "button";
    chep.append(iconEl("ui-copy"));
    chep.title = "Sao chép link";
    chep.setAttribute("aria-label", "Sao chép link");
    chep.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(url); toast("Đã sao chép link"); } catch { toast("Không sao chép được (trình duyệt chặn)"); }
    });
    link.append(a, chep);
  } else {
    link.append(lkEl("span", "hint", "Không có link"));
  }

  const file = lkEl("div", "lk-file");
  if (d.co_file) file.append(stateBadge("done", "Còn file"), lkEl("small", null, lkGB(d.dung_luong)));
  else if (d.loai_bo) file.append(stateBadge("none", "Loại bỏ"), lkEl("small", null, d.da_xoa && d.da_xoa.luc ? lkNgay(d.da_xoa.luc) : ""));
  else file.append(stateBadge("none", "Đã xoá file"), lkEl("small", null, [d.da_xoa && d.da_xoa.ly_do, d.da_xoa && lkNgay(d.da_xoa.luc)].filter(Boolean).join(" · ")));

  const xl = lkEl("div", "lk-xl");
  const trangThai = d.xu_ly === "running" ? "running" : d.xu_ly === "error" ? "error" : d.xu_ly === "done" ? "done" : d.xu_ly === "paused" ? "paused" : "none";
  xl.append(stateBadge(trangThai, LK_XU_LY[d.xu_ly] || d.xu_ly));
  if (d.thanh_pham) xl.append(lkEl("small", null, `${d.thanh_pham} thành phẩm`));          // append(null) sẽ thành chữ "null"

  const tac = lkEl("div", "lk-act");
  if (d.co_file) {
    const xoa = lkEl("button", "btn secondary small", "Xoá file");
    xoa.type = "button";
    xoa.disabled = !!d.khong_xoa;
    xoa.title = d.khong_xoa || "Xoá file video, giữ link (không tải lại ở lần quét sau)";
    xoa.addEventListener("click", () => lkXoa([d.id]));
    tac.append(xoa);
  }
  for (const [o, vai] of [[ten, "cell"], [link, "cell"], [file, "cell"], [xl, "cell"], [tac, "cell"]]) o.setAttribute("role", vai);
  row.append(chon, ten, link, file, xl, tac);
  return row;
}

function lkBar() {
  const ds = lk.ds.filter((d) => lk.chon.has(d.id));
  $("lk-bar").hidden = !ds.length;
  $("lk-bar-t").textContent = `Đã chọn ${ds.length} video · ${lkGB(ds.reduce((n, d) => n + (d.dung_luong || 0), 0))}`;
}

async function lkXoa(ids) {
  const ds = lk.ds.filter((d) => ids.includes(d.id));
  if (!ds.length) return;
  const chuaXuLy = ds.filter((d) => d.xu_ly !== "done").length;
  const ok = await confirmDialog(
    `Xoá file của ${ds.length} video (lấy lại khoảng ${lkGB(ds.reduce((n, d) => n + (d.dung_luong || 0), 0))})? Link, lời gốc, bản dịch, các bước đã làm và thành phẩm `
    + "được GIỮ: lần quét kênh hay lưu link sau sẽ bỏ qua các video này, không tải lại. File video đã xoá thì không khôi phục tại chỗ được."
    + (chuaXuLy ? ` Có ${chuaXuLy} video chưa xử lý xong: không còn file thì quy trình sẽ không xử lý chúng nữa.` : ""),
    { title: "Xoá file, giữ link?", ok: `Xoá file ${ds.length} video`, cancel: "Thôi", danger: true });
  if (!ok) return;
  try {
    const res = await fetch("/api/library/links/xoa-file", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ item_ids: ds.map((d) => d.id) }) });
    const r = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof r.detail === "string" ? r.detail : "Không xoá được file");
    for (const d of ds) lk.chon.delete(d.id);
    toast(`Đã xoá file ${r.xoa} video, lấy lại ${lkGB(r.giai_phong)}` + ((r.bo_qua || []).length ? `; bỏ qua ${r.bo_qua.length}: ${r.bo_qua[0].ly_do}` : ""));
  } catch (e) { toast(e.message); }
  await libLinksLoad();
  if (typeof loadLibrary === "function") loadLibrary();          // số trên các tab và dung lượng Kho
}

(function lkInit() {
  const q = $("lk-q");
  if (!q) return;
  let hen = null;
  q.addEventListener("input", () => { clearTimeout(hen); hen = setTimeout(() => { lk.q = q.value.trim().toLowerCase(); lk.hien = 100; lkRender(); }, 150); });
  $("lk-more").addEventListener("click", () => { lk.hien += 200; lkRender(); });
  $("lk-bo").addEventListener("click", () => { lk.chon.clear(); lkRender(); });
  $("lk-xoa").addEventListener("click", () => lkXoa([...lk.chon]));
})();
