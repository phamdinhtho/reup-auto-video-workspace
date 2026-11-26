/* Trang Tổng quan dạng QUẢN TRỊ (thiết kế lại 20/11/2026, người dùng: "chuyển index về giao diện quản trị và điều phối, xem được công đoạn nào hiệu
   quả và không hiệu quả, trạng thái AI có sẵn sàng hay không, các trạng thái khác của phần mềm"). Tiền tố `qt`. Chỉ đọc và vẽ:
   - GET /api/quan-tri (he_thong/services/quan_tri.py): trạng thái AI, hệ thống, hiệu quả từng công đoạn, sản lượng;
   - GET /api/tang/dieu-phoi: quy trình lớn (Lỗi / Đang chờ / Tốt); GET /api/attention: việc cần người để mắt; GET /api/activity: việc đang chạy;
   - GET /api/edit/status, /api/dub/status (một lần): công cụ dựng, giọng đọc, nhận dạng giọng.
   Chữ từ server luôn qua textContent (qtEl). */

const QT = { ngay: 7, data: null, dp: null, chuY: null, act: null, cong_cu: null, dangTai: false };
const QT_NHIP = 20000;      // làm mới mỗi 20 giây khi tab đang mở

const QT_AI = { san_sang: ["done", "Sẵn sàng"], canh_bao: ["paused", "Có lỗi chưa xem"], nghi: ["paused", "Hết lượt"], loi: ["error", "Lỗi"], tat: ["none", "Tắt"] };
const QT_HT = { ok: ["done", "Ổn"], canh_bao: ["paused", "Cần xem"], loi: ["error", "Lỗi"], tat: ["none", "Tắt"] };
const QT_DP = { loi: ["error", "Lỗi"], cho: ["paused", "Đang chờ"], nghi: ["none", "Nghỉ"], tot: ["done", "Tốt"] };

function qtEl(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

// Liên kết chỉ tới trang nội bộ ("ten.html..."): server gửi đường dẫn, không bao giờ để lọt địa chỉ lạ vào href
const qtHref = (h) => (/^[a-z-]+\.html([?#].*)?$/.test(h || "") ? h : null);

async function qtGet(url) {
  const res = await fetch(url);
  const d = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : `Lỗi ${res.status}`);
  return d;
}

function qtGiay(s) {
  if (s == null) return "–";
  s = Math.round(s);
  if (s < 60) return `${s} giây`;
  if (s < 3600) return `${Math.floor(s / 60)} phút${s % 60 ? ` ${s % 60} giây` : ""}`;
  return `${Math.floor(s / 3600)} giờ${Math.round((s % 3600) / 60) ? ` ${Math.round((s % 3600) / 60)} phút` : ""}`;
}

function qtGio(sec) {
  if (!sec) return "";
  const d = new Date(sec * 1000);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}${new Date().toDateString() === d.toDateString() ? "" : ` ${p(d.getDate())}/${p(d.getMonth() + 1)}`}`;
}

// Một hàng trạng thái: huy hiệu | tên + dòng phụ | (liên kết)
function qtRow(state, nhan, ten, phu, href, extra) {
  const h = qtHref(href);
  const t = h ? qtEl("a", { href: h, class: "qt-row-t" }, ten) : qtEl("b", { class: "qt-row-t" }, ten);
  return qtEl("div", { class: "qt-row", dataset: { state } },
    stateBadge(state, nhan),
    qtEl("div", { class: "qt-row-main" }, t, phu ? qtEl("span", { class: "qt-row-sub", title: phu }, phu) : null, extra || null));
}

function qtEmpty(text) { return qtEl("p", { class: "qt-empty" }, text); }

// ---------------------------------------------------------------- hàng KPI
function qtKpi() {
  const box = document.getElementById("qt-kpi");
  box.textContent = "";
  const o = (state, so, nhan, phu, href) => {
    const h = qtHref(href);
    return qtEl(h ? "a" : "div", { class: "qt-k", dataset: { state }, href: h },
      qtEl("b", null, so), qtEl("span", { class: "qt-k-t" }, nhan), phu ? qtEl("span", { class: "qt-k-s" }, phu) : null);
  };
  const dem = (QT.dp && QT.dp.dem) || null;
  box.append(dem
    ? o(dem.loi ? "error" : dem.cho ? "paused" : "done", String(dem.loi + dem.cho), "Quy trình cần xử lý", `${dem.loi} lỗi · ${dem.cho} đang chờ · ${dem.tot} tốt`, "tang.html")
    : o("none", "–", "Quy trình", "Chưa đọc được", "tang.html"));
  const cy = (QT.chuY && QT.chuY.entries) || [];
  const cyLoi = cy.filter((e) => e.level === "error").length;
  box.append(o(cyLoi ? "error" : cy.length ? "paused" : "done", String(cy.length), "Việc cần chú ý", cy.length ? `${cyLoi} lỗi · ${cy.length - cyLoi} cảnh báo` : "Không có gì cần làm"));
  const ai = ((QT.data && QT.data.ai) || []).filter((a) => a.bat);
  const aiOk = ai.filter((a) => a.trang_thai === "san_sang").length;
  const aiLoi = ai.filter((a) => a.trang_thai === "loi").length;
  box.append(o(aiLoi ? "error" : aiOk < ai.length ? "paused" : "done", `${aiOk}/${ai.length}`, "AI đang dùng sẵn sàng",
    aiLoi ? `${aiLoi} AI lỗi hoặc chưa đăng nhập` : aiOk < ai.length ? "Có AI đang hết lượt hoặc có lỗi chưa xem" : "Mọi AI đang dùng đều ổn"));
  const a = QT.act || {};
  const chay = (a.runs || []).filter((r) => r.status === "running").length + (a.crawls || []).filter((c) => ["listing", "running"].includes(c.status)).length + (a.jobs || []).length;
  box.append(o(chay ? "running" : "none", String(chay), "Việc đang chạy", chay ? "Xem chi tiết ở mục Đang chạy" : "Không có việc nào đang chạy"));
  const od = ((QT.data && QT.data.he_thong) || []).find((m) => m.ma === "o_dia");
  box.append(od ? o(QT_HT[od.trang_thai] ? QT_HT[od.trang_thai][0] : "none", od.chi_tiet.replace(/^Còn trống /, ""), "Ổ đĩa chứa Kho còn trống", "", od.href)
    : o("none", "–", "Ổ đĩa", "Chưa đọc được"));
}

// ---------------------------------------------------------------- quy trình lớn
function qtQuyTrinh() {
  const box = document.getElementById("qt-quy-trinh");
  box.textContent = "";
  const ds = (QT.dp && QT.dp.quy_trinh) || [];
  if (!QT.dp) return box.append(qtEmpty("Chưa đọc được trạng thái các quy trình."));
  if (!ds.length) return box.append(qtEmpty("Chưa có quy trình nào. Tạo ở trang Quy trình."));
  for (const q of ds) {
    const [st, nhan] = QT_DP[q.trang_thai] || QT_DP.cho;
    const khau = qtEl("span", { class: "qt-khau", "aria-label": "Ba khâu" }, q.khau.map((k) => {
      const [s, n] = QT_DP[k.trang_thai] || QT_DP.cho;
      return qtEl("i", { dataset: { state: s }, title: `${k.ten}: ${n}${k.ly_do[0] ? ` · ${k.ly_do[0]}` : ""}` });
    }));
    box.append(qtRow(st, nhan, q.ten, q.ly_do, "tang.html", khau));
  }
}

// ---------------------------------------------------------------- hiệu quả công đoạn
function qtCongDoan() {
  const sl = (QT.data && QT.data.san_luong) || {};
  const tiles = document.getElementById("qt-san-luong");
  tiles.textContent = "";
  const t = (so, nhan, state) => qtEl("div", { class: "qt-tile", dataset: { state: state || "none" } }, qtEl("b", null, so), qtEl("span", null, nhan));
  tiles.append(t(sl.lay_ve ?? "–", "Video lấy về"), t(sl.xu_ly_xong ?? "–", "Xử lý xong", "done"), t(sl.loi ?? "–", "Đang lỗi", sl.loi ? "error" : "none"),
    t(sl.thanh_pham ?? "–", "Thành phẩm"), t(sl.da_dang ?? "–", "Đã đăng xong", "done"), t(sl.giay_moi_video != null ? qtGiay(sl.giay_moi_video) : "–", "Làm việc / 1 video"));

  const box = document.getElementById("qt-cong-doan");
  box.textContent = "";
  const cd = (QT.data && QT.data.cong_doan && QT.data.cong_doan.cong_doan) || [];
  if (!cd.length) {
    box.append(qtEmpty(`Chưa có công đoạn nào chạy xong trong ${QT.ngay} ngày qua.`));
    return;
  }
  const th = (x) => qtEl("span", { role: "columnheader" }, x);
  box.append(qtEl("div", { class: "qt-cd-row qt-cd-h", role: "row" }, th("Công đoạn"), th("Lần chạy"), th("Lỗi"), th("TB mỗi lần"), th("Tổng thời gian")));
  for (const g of cd) {
    const tags = [g.cham_nhat ? qtEl("span", { class: "qt-tag", dataset: { kind: "cham" } }, "Chậm nhất") : null,
      g.hay_loi_nhat ? qtEl("span", { class: "qt-tag", dataset: { kind: "loi" } }, "Hay lỗi nhất") : null];
    const loi = qtEl("span", { role: "cell", class: "qt-cd-loi", dataset: { co: g.loi ? "1" : "0" },
      title: g.loi_gan ? `Lỗi gần nhất (${qtGio(g.loi_gan.luc)}, ${g.loi_gan.video}): ${g.loi_gan.loi}` : null },
    g.loi ? `${g.loi} (${Math.round(g.ti_le_loi * 100)}%)` : "0");
    const bar = qtEl("span", { class: "qt-bar" }, qtEl("i", { style: `width:${Math.max(2, Math.round(g.ty_trong * 100))}%` }));
    box.append(qtEl("div", { class: "qt-cd-row", role: "row", dataset: { cham: g.cham_nhat ? "1" : "0", loi: g.hay_loi_nhat ? "1" : "0" } },
      qtEl("span", { role: "cell", class: "qt-cd-ten" }, qtEl("b", { title: g.ten }, g.ten), ...tags),
      qtEl("span", { role: "cell" }, String(g.lan)),
      loi,
      qtEl("span", { role: "cell" }, g.tb != null ? qtGiay(g.tb) : "–"),
      qtEl("span", { role: "cell", class: "qt-cd-tong" }, bar, qtEl("span", null, `${qtGiay(g.tong)} · ${Math.round(g.ty_trong * 100)}%`))));
  }
}

// ---------------------------------------------------------------- cần chú ý, AI, hệ thống, đang chạy
function qtChuY() {
  const box = document.getElementById("qt-chu-y");
  box.textContent = "";
  const ds = (QT.chuY && QT.chuY.entries) || [];
  document.getElementById("qt-cy-n").textContent = ds.length ? `${ds.length} việc` : "";
  if (!QT.chuY) return box.append(qtEmpty("Chưa đọc được danh sách cần chú ý."));
  if (!ds.length) return box.append(qtEmpty("Không có việc nào cần bạn để mắt."));
  // Lệnh kèm theo của server (26/11/2026): "lam_lai_buoc" = làm lại một bước làm TẠI CHỖ được (ảnh bìa) cho cả nhóm thành phẩm kẹt cùng nguyên nhân.
  // Mỗi video gọi đúng API của nút "Làm lại" ở trang Kết quả video; lần chạy tới của quy trình làm lại bước đó, không dựng lại video.
  const lamLai = async (lenh, nut) => {
    const n = lenh.nguon.length;
    const ok = await confirmDialog(`Làm lại bước «${lenh.nhan_buoc}» cho ${n} video? Kết quả cũ của bước này bị bỏ; lần chạy tới của quy trình làm lại bước này tại chỗ `
      + "(không dựng lại video, các bước khác giữ nguyên). Nên làm sau khi đã sửa nguyên nhân (ví dụ đăng nhập lại AI).", { title: "Làm lại bước này?", ok: "Làm lại", cancel: "Thôi" });
    if (!ok) return;
    nut.disabled = true;
    let xong = 0;
    const loi = [];
    for (const ma of lenh.nguon) {
      try {
        const res = await fetch(`/api/library/${encodeURIComponent(ma)}/stages/${encodeURIComponent(lenh.buoc)}/rerun`, { method: "POST" });
        const d = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : `Lỗi ${res.status}`);
        xong += 1;
      } catch (err) { loi.push(err.message); }
    }
    toast(`Đã đặt làm lại ${xong}/${n} video: lần chạy tới của quy trình sẽ làm bước «${lenh.nhan_buoc}»` + (loi.length ? `. Lỗi: ${loi[0]}` : ""));
    qtLoad();
  };
  for (const e of ds.slice(0, 10)) {
    const lenh = e.do && e.do.kieu === "lam_lai_buoc" && Array.isArray(e.do.nguon) && e.do.nguon.length ? e.do : null;
    const nut = lenh ? qtEl("button", { type: "button", class: "btn small qt-cy-act" }, iconEl("ui-refresh"), lenh.nhan || "Làm lại") : null;
    if (nut) nut.addEventListener("click", () => lamLai(lenh, nut));
    box.append(qtRow(e.level === "error" ? "error" : "paused", e.level === "error" ? "Lỗi" : "Cảnh báo", e.title, e.detail, e.href, nut));
  }
  if (ds.length > 10) box.append(qtEmpty(`... và ${ds.length - 10} việc khác.`));
}

function qtAi() {
  const box = document.getElementById("qt-ai");
  box.textContent = "";
  const ds = (QT.data && QT.data.ai) || [];
  if (!ds.length) return box.append(qtEmpty(QT.data && QT.data.loi && QT.data.loi.ai ? `Không đọc được: ${QT.data.loi.ai}` : "Chưa đọc được trạng thái AI."));
  const thu = { loi: 0, nghi: 1, canh_bao: 2, san_sang: 3, tat: 4 };
  for (const a of [...ds].sort((x, y) => (thu[x.trang_thai] ?? 9) - (thu[y.trang_thai] ?? 9))) {
    const [st, nhan] = QT_AI[a.trang_thai] || QT_AI.tat;
    const vt = a.vai_tro.length ? a.vai_tro.join(", ") : "Chưa dùng cho việc nào";
    const lc = a.lan_cuoi && a.lan_cuoi.luc ? ` · gọi gần nhất ${qtGio(a.lan_cuoi.luc)} ${a.lan_cuoi.ok ? "thành công" : "lỗi"}` : "";
    const phu = a.trang_thai === "san_sang" ? `${vt}${lc}`
      : a.trang_thai === "tat" ? (a.vai_tro.length ? `Đang tắt · dùng được cho: ${vt}` : "Đang tắt") : `${a.ly_do} · ${vt}`;
    box.append(qtRow(st, nhan, a.ten, phu, a.href));
  }
}

function qtHeThong() {
  const box = document.getElementById("qt-he-thong");
  box.textContent = "";
  const ds = [...((QT.data && QT.data.he_thong) || [])];
  const cc = QT.cong_cu || {};
  if (cc.edit) {
    const e = cc.edit;
    ds.unshift({ ten: "Dựng video (ffmpeg)", trang_thai: e.enabled ? (e.burn ? "ok" : "canh_bao") : "loi",
      chi_tiet: e.enabled ? (e.burn ? `In phụ đề bằng ${e.burn_engine === "overlay" ? "Pillow" : "libass"}${(e.burn_fonts_thieu_dau || []).length ? `; font thiếu dấu tiếng Việt: ${e.burn_fonts_thieu_dau.join(", ")}` : ""}` : "Không in được phụ đề lên hình")
        : "Chưa cài ffmpeg hoặc đang tắt (EDITOR=0): không dựng, không lồng tiếng được" });
  }
  if (cc.dub) {
    const d = cc.dub;
    ds.splice(1, 0,
      { ten: "Giọng đọc", trang_thai: d.tts || d.vieneu ? "ok" : "loi", chi_tiet: [d.tts ? "edge-tts" : "", d.vieneu ? "VieNeu (tiếng Việt)" : ""].filter(Boolean).join(", ") || "Chưa có giọng đọc nào" },
      { ten: "Nhận dạng giọng nói (whisper)", trang_thai: d.whisper || d.stt_api ? "ok" : "tat",
        chi_tiet: d.whisper ? `whisper.cpp, mô hình ${d.model_name}${d.model ? "" : " (chưa tải)"}` : d.stt_api ? "API nhận dạng giọng" : "Chưa cài: chỉ dùng khi các AI nghe lời gốc đều không được" });
  }
  if (!ds.length) return box.append(qtEmpty("Chưa đọc được trạng thái hệ thống."));
  for (const m of ds) {
    const [st, nhan] = QT_HT[m.trang_thai] || QT_HT.tat;
    box.append(qtRow(st, nhan, m.ten, m.chi_tiet, m.href));
  }
}

function qtDangChay() {
  const box = document.getElementById("qt-dang-chay");
  box.textContent = "";
  const a = QT.act;
  if (!a) return box.append(qtEmpty("Chưa đọc được việc đang chạy."));
  for (const r of (a.runs || []).filter((x) => x.status === "running")) {
    const it = (r.items || []).find((i) => i.status && i.status !== "done" && i.status !== "error") || (r.items || [])[0];
    box.append(qtRow("running", "Đang chạy", `Quy trình: ${r.name || ""}`, it ? `${it.title || ""}${it.stage ? ` · ${it.stage}` : ""}` : "", "schedule.html"));
  }
  for (const c of (a.crawls || []).filter((x) => ["listing", "running"].includes(x.status))) {
    box.append(qtRow("running", "Đang chạy", `Lấy video: ${c.name || ""}`, c.status === "listing" ? "Đang lấy danh sách..." : `${c.done}/${c.total} · lưu ${c.saved}, bỏ qua ${c.skipped}, lỗi ${c.failed}`, "saved.html"));
  }
  for (const j of a.jobs || []) box.append(qtRow("running", "Đang lưu", j.title || j.url || "Video", j.status === "downloading" ? `Đang tải ${j.percent || 0}%` : j.status || "", "library.html"));
  if (!box.childElementCount) box.append(qtEmpty("Không có việc nào đang chạy."));
}

// ---------------------------------------------------------------- tải
async function qtLoad() {
  if (QT.dangTai) return;
  QT.dangTai = true;
  const err = document.getElementById("qt-error");
  try {
    const lay = (u) => qtGet(u).catch((e) => ({ __loi: e.message }));
    const [data, dp, chuY, act] = await Promise.all([lay(`/api/quan-tri?so_ngay=${QT.ngay}`), lay("/api/tang/dieu-phoi"), lay("/api/attention"), lay("/api/activity")]);
    const loi = [[data, "số liệu quản trị"], [dp, "quy trình"], [chuY, "cần chú ý"], [act, "việc đang chạy"]].filter(([d]) => d.__loi).map(([d, t]) => `${t} (${d.__loi})`);
    QT.data = data.__loi ? QT.data : data;
    QT.dp = dp.__loi ? QT.dp : dp;
    QT.chuY = chuY.__loi ? QT.chuY : chuY;
    QT.act = act.__loi ? QT.act : act;
    err.hidden = !loi.length;
    err.textContent = loi.length ? `Không đọc được: ${loi.join("; ")}` : "";
    if (!QT.cong_cu) {
      const [edit, dub] = await Promise.all([qtGet("/api/edit/status").catch(() => null), qtGet("/api/dub/status").catch(() => null)]);
      QT.cong_cu = { edit, dub };
    }
  } finally {
    QT.dangTai = false;
  }
  qtKpi();
  qtQuyTrinh();
  qtCongDoan();
  qtChuY();
  qtAi();
  qtHeThong();
  qtDangChay();
  document.getElementById("qt-luc").textContent = `Cập nhật ${qtGio(Date.now() / 1000)}`;
}

document.getElementById("qt-tai-lai").addEventListener("click", qtLoad);
document.getElementById("qt-ngay").addEventListener("change", (e) => { QT.ngay = Number(e.target.value) || 7; qtLoad(); });
qtLoad();
setInterval(() => { if (!document.hidden && !document.querySelector("dialog[open]")) qtLoad(); }, QT_NHIP);
