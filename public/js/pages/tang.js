/* Trang Điều phối quy trình (thiết kế lại 20/11/2026, người dùng: "1 quy trình lớn gồm 3 quy trình nhỏ là lấy video vào kho, xử lý video và đăng
   thành phẩm; màn hình hiện tại nếu 1 quy trình lỗi không biết được"):
   - BẢNG QUY TRÌNH LỚN (tiền tố `dp`, GET /api/tang/dieu-phoi, backend/tang/services/dieu_phoi.py): mỗi quy trình ba khâu, mỗi khâu Lỗi / Đang chờ /
     Nghỉ / Tốt kèm lý do và cách sửa; server tính trạng thái, trang chỉ vẽ. Dải tổng bấm để lọc.
   - QUẢN LÝ VIỆC LỊCH theo tầng (tiền tố `tg`, GET/POST/PUT/DELETE /api/tang): như trước, thu gọn bên dưới; hộp thoại thêm / sửa mở được từ mọi khâu
     (`tgOpenDialog(việc, tầng, điền sẵn)`).
   Chữ từ server luôn qua textContent (tgEl). */

const TG = {
  tiers: [],            // /api/tang
  tier: "luu_tru",      // tầng đang xem ở phần quản lý
  dlgTier: "luu_tru",   // tầng của hộp thoại thêm / sửa đang mở
  edit: null,           // việc đang sửa (null = thêm mới)
  refs: { kenh: [], quy_trinh: [], noi_dang: [] },
  history: [],
  dp: null,             // /api/tang/dieu-phoi
  loc: "",              // lọc bảng quy trình: "" | loi | cho | tot
  mo: new Set(),        // quy trình đang mở phần "việc lịch của 3 khâu" (giữ qua các lần làm mới)
  moHang: new Set(),    // hàng của bảng dây chuyền đang mở thẻ chi tiết (giữ qua các lần làm mới)
  dangTai: false,
  taiLai: false,
};

const TG_KIND_LABEL = { quet_kenh: "Quét kênh đã bật", crawl_mot_kenh: "Lấy video một kênh", don_hoan_thanh: "Dọn video Hoàn thành", chay_quy_trinh: "Chạy quy trình", dang_thanh_pham: "Đăng thành phẩm", quet_noi_dung: "Quét tab Nội dung" };
const TG_PLATFORM = { facebook: "Facebook", youtube: "YouTube", tiktok: "TikTok" };
const TG_TANG_TEN = { luu_tru: "Lưu trữ", xu_ly: "Xử lý video", studio: "Studio" };
// Trạng thái quy trình / khâu (server) -> trạng thái huy hiệu dùng chung (stateBadge) và chữ
const DP_STATE = { loi: ["error", "Lỗi"], cho: ["paused", "Đang chờ"], nghi: ["none", "Nghỉ"], tot: ["done", "Tốt"] };

function tgEl(tag, props, ...kids) {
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

async function tgApi(method, url, body) {
  const res = await fetch("/api/tang" + url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const d = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = d.detail;
    throw new Error(typeof detail === "string" ? detail : Array.isArray(detail) ? "Dữ liệu nhập chưa hợp lệ." : "Yêu cầu không thành công");
  }
  return d;
}

const tgTier = (id) => TG.tiers.find((t) => t.tang === id);

function tgTime(sec) {
  if (!sec) return "";
  const d = new Date(sec * 1000);
  const p = (n) => String(n).padStart(2, "0");
  const homNay = new Date().toDateString() === d.toDateString();
  return `${p(d.getHours())}:${p(d.getMinutes())}${homNay ? "" : ` ${p(d.getDate())}/${p(d.getMonth() + 1)}`}`;
}

function tgSchedText(v) {
  const khung = v.khung_bat ? ` · chỉ ${v.khung_tu}–${v.khung_den}` : "";        // khung giờ tự chạy (21/11/2026)
  if (v.che_do === "hang_ngay") return `Hằng ngày lúc ${v.luc}${khung}`;
  const g = Number(v.moi_gio);
  return (g < 1 ? `Mỗi ${Math.round(g * 60)} phút` : `Mỗi ${g % 1 ? g.toFixed(1).replace(".", ",") : g} giờ`) + khung;
}

// Khung giờ tự chạy (21/11/2026, người dùng: "đăng thành phẩm, thêm trong khung giờ", "chia nút cho dễ chọn khỏi set thủ công, ví dụ ban ngày từ 6h đến 21 giờ"):
// hàng nút `tg-khung` = các khung hay dùng (giá trị "HH:MM-HH:MM"), "Cả ngày" (không giới hạn) và "Tự chọn giờ" (hiện hai ô Từ / Đến).
// Việc MỚI chọn sẵn khung gợi ý của tầng (người dùng: "Lấy video vào Kho cả ngày", "Xử lý video ban đêm", "Đăng thành phẩm ban ngày")
const TG_KHUNG_GOI_Y = { luu_tru: "ca_ngay", xu_ly: "22:00-06:00", studio: "06:00-21:00" };

function tgKhungDat(v, tang) {
  const giaTri = !v ? TG_KHUNG_GOI_Y[tang] || "ca_ngay" : !v.khung_bat ? "ca_ngay" : `${v.khung_tu}-${v.khung_den}`;
  const nut = document.querySelector(`input[name="tg-khung"][value="${giaTri}"]`);
  (nut || document.querySelector('input[name="tg-khung"][value="tu_chon"]')).checked = true;
  document.getElementById("tg-f-khung-tu").value = v && v.khung_bat ? v.khung_tu : "06:00";
  document.getElementById("tg-f-khung-den").value = v && v.khung_bat ? v.khung_den : "21:00";
  tgKhungSync();
}

function tgKhungSync() {
  document.getElementById("tg-f-khung-gio").hidden = document.querySelector('input[name="tg-khung"]:checked').value !== "tu_chon";
}

function tgKhungDoc() {
  const giaTri = document.querySelector('input[name="tg-khung"]:checked').value;
  if (giaTri === "ca_ngay") return { khung_bat: false };
  if (giaTri === "tu_chon") {
    return { khung_bat: true, khung_tu: document.getElementById("tg-f-khung-tu").value || "06:00", khung_den: document.getElementById("tg-f-khung-den").value || "21:00" };
  }
  const [tu, den] = giaTri.split("-");
  return { khung_bat: true, khung_tu: tu, khung_den: den };
}

// ---------------------------------------------------------------- ý nghĩa thật của lần chạy cuối
// "Xong" mà không làm được gì (lấy video lưu 0, đăng không xếp được video nào) không phải là tốt: ghi rõ chuyện đã xảy ra.
function tgParse(raw) {
  if (raw && typeof raw === "object") return raw;
  try { const o = JSON.parse(raw); return o && typeof o === "object" ? o : null; } catch { return null; }
}

function tgKetQua(loai, l) {
  if (!l) return { state: "none", text: "Chưa chạy", msg: "" };
  if (l.trang_thai === "loi") return { state: "error", text: "Lỗi", msg: l.loi || "" };
  if (l.trang_thai === "chay") return { state: "running", text: "Đang chạy", msg: "" };
  const o = tgParse(l.ket_qua);
  if (!o) return { state: "done", text: "Xong", msg: tgBrief(l.ket_qua) };
  if (o.trang_thai === "van_chay") return { state: "running", text: "Vẫn đang chạy", msg: o.ghi_chu || "" };
  if (o.trang_thai === "van_cho") return { state: "none", text: "Vẫn trong hàng đợi", msg: o.ghi_chu || "" };
  if (o.trang_thai === "du_video") return { state: "done", text: "Đủ video, không lấy", msg: o.ghi_chu || "" };
  if (loai === "don_hoan_thanh" && "don" in o) {
    const gb = (Number(o.giai_phong) || 0) / 1e9;
    const conLai = [o.chua_du_ngay ? `${o.chua_du_ngay} video chưa đủ ${o.so_ngay} ngày` : "", o.khong_ro_ngay ? `${o.khong_ro_ngay} video không rõ ngày Hoàn thành` : ""].filter(Boolean).join(" · ");
    return o.don ? { state: "done", text: `Dọn ${o.don} video`, msg: [`giải phóng ${gb.toFixed(1).replace(".", ",")} GB`, conLai].filter(Boolean).join(" · ") }
      : { state: "none", text: "Chưa có gì để dọn", msg: conLai };
  }
  // Lần chạy trước 14/11/2026: việc chạy quy trình trả ngay khi vừa bắt đầu (chưa chờ xong) nên kết quả lưu là một lần chạy "running" cũ
  if (o.status === "running") return { state: "none", text: "Đã bắt đầu", msg: "Kết quả của lần đó xem ở trang Quy trình" };
  if (loai === "crawl_mot_kenh" || loai === "quet_kenh" || "luu" in o) {
    // `bo_sung` (việc lấy video một kênh bật "tự lấy thêm video cũ"): {can, luu, het, loi}
    const bs = o.bo_sung && typeof o.bo_sung === "object" ? o.bo_sung : null;
    const cu = bs ? bs.luu || 0 : 0;
    const ghiBs = bs ? (bs.loi ? `lấy thêm video cũ lỗi: ${bs.loi}` : cu ? `lấy thêm ${cu} video cũ` : bs.het ? "đã quét hết kênh, không còn video cũ để lấy thêm" : "") : "";
    if (o.loi) return { state: "error", text: `Lỗi ${o.loi} video`, msg: [`lưu ${o.luu || 0}, bỏ qua ${o.bo_qua || 0}`, ghiBs].filter(Boolean).join(" · ") };
    if (o.luu || cu) return { state: "done", text: `Lưu ${(o.luu || 0) + cu} video`, msg: [o.luu ? `${o.luu} video mới` : "", ghiBs].filter(Boolean).join(" · ") };
    return { state: "none", text: "Không có video mới", msg: ghiBs || (o.bo_qua ? `${o.bo_qua} video mới nhất đều đã có trong Kho` : "") };
  }
  if ("xep" in o) {
    if (o.loi && o.loi.length) return { state: "error", text: "Lỗi đăng", msg: String(o.loi[0]) };
    if (o.xep) return { state: "done", text: `Xếp đăng ${o.xep} video`, msg: o.chua_du ? `${o.chua_du} thành phẩm chưa đủ điều kiện` : "" };
    if (o.chua_du) return { state: "paused", text: "Chưa đủ điều kiện", msg: `${o.chua_du} thành phẩm chưa xử lý đủ các bước` };
    return { state: "none", text: "Không có gì để đăng", msg: o.bo_qua ? `${o.bo_qua} thành phẩm đã đăng hoặc đang đăng` : "Không có thành phẩm chờ đăng" };
  }
  if ("ok" in o && "failed" in o) {
    if (o.failed) return { state: "error", text: `Lỗi ${o.failed} video`, msg: o.ok ? `xong ${o.ok} video` : "" };
    return o.ok ? { state: "done", text: `Xong ${o.ok} video`, msg: "" } : { state: "none", text: "Không có video", msg: "" };
  }
  return { state: "done", text: "Xong", msg: tgBrief(l.ket_qua) };
}

function tgBrief(raw) {
  if (!raw) return "";
  const o = tgParse(raw);
  if (o) {
    if ("ke_hoach" in o) {
      const parts = [["ke_hoach", "kế hoạch"], ["viet_bai", "viết bài"], ["anh", "ảnh"], ["dang", "đăng bài"], ["trang_moi", "Page mới"]].filter(([k]) => o[k]).map(([k, t]) => `${t} ${o[k]}`);
      return parts.length ? `Đã xếp: ${parts.join(", ")}` : "Không có việc nào tới hạn";
    }
    return Object.entries(o).filter(([, x]) => typeof x !== "object").slice(0, 4).map(([k, x]) => `${k}: ${x}`).join(" · ");
  }
  return String(raw).slice(0, 140);
}

// Huy hiệu lần chạy cuối + giờ + một dòng giải thích
function tgRunCell(loai, l) {
  const k = tgKetQua(loai, l);
  if (!l) return tgEl("span", { class: "tg-muted" }, "Chưa chạy");
  return [tgEl("span", { class: "tg-last" }, stateBadge(k.state, k.text), tgEl("span", { class: "tg-muted" }, tgTime(l.bat_dau))),
    k.msg ? tgEl("span", { class: k.state === "error" ? "tg-err" : "tg-note", title: k.msg }, k.msg) : null];
}

// ---------------------------------------------------------------- bảng quy trình lớn
function dpRender() {
  const d = TG.dp;
  const sum = document.getElementById("dp-sum");
  const list = document.getElementById("dp-list");
  sum.textContent = "";
  list.textContent = "";
  if (!d) {
    list.append(tgEl("p", { class: "dp-empty" }, "Đang đọc trạng thái các quy trình..."));
    return;
  }
  const ds = d.quy_trinh || [];
  for (const [k, nhan] of [["", "Tất cả"], ["loi", "Lỗi"], ["cho", "Đang chờ"], ["tot", "Tốt"]]) {
    const n = k ? (d.dem || {})[k] || 0 : ds.length;
    sum.append(tgEl("button", {
      type: "button", class: "dp-pill", dataset: { state: k || "all", n: String(n) }, "aria-pressed": String(TG.loc === k),
      onclick: () => { TG.loc = TG.loc === k ? "" : k; dpRender(); },
    }, tgEl("b", null, String(n)), tgEl("span", null, nhan)));
  }
  const hien = ds.filter((q) => !TG.loc || q.trang_thai === TG.loc);
  if (!ds.length) {
    list.append(tgEl("div", { class: "dp-empty" }, tgEl("b", null, "Chưa có quy trình nào"),
      tgEl("span", null, "Tạo quy trình ở trang "), tgEl("a", { href: "schedule.html" }, "Quy trình"), tgEl("span", null, ", rồi quay lại đây để nối việc lấy video và việc đăng cho nó.")));
  } else if (!hien.length) {
    list.append(tgEl("p", { class: "dp-empty" }, `Không có quy trình nào ở trạng thái «${DP_STATE[TG.loc][1]}».`));
  }
  if (hien.length) list.append(dpBoard(hien));

  const le = d.viec_le || [];
  document.getElementById("dp-le").hidden = !le.length;
  const leBox = document.getElementById("dp-le-list");
  leBox.textContent = "";
  for (const v of le) leBox.append(dpJobRow(v));
}

// ---------------------------------------------------------------- bảng dây chuyền (26/11/2026)
// Người dùng: "tôi muốn giao diện chuyên nghiệp kiểu quản lý 1 quy trình sản xuất". 7 quy trình dạng thẻ từng cao ~3.100px; nay mỗi quy trình là MỘT HÀNG,
// ba khâu là ba cột (số liệu chờ / xong / lỗi của khâu, trạng thái và lần chạy kế tiếp), đọc được cả dây chuyền trong một màn hình. Bấm hàng thì mở ngay bên
// dưới đúng thẻ chi tiết cũ (`dpCard`: lý do, nút sửa nhanh, việc lịch của 3 khâu), nên không mất chức năng nào. Hàng đang mở nhớ ở `TG.moHang`.
const DP_COT = [["lay_video", "Lấy video vào Kho"], ["xu_ly", "Xử lý video"], ["dang", "Đăng thành phẩm"]];

function dpBoard(ds) {
  const bang = tgEl("div", { class: "dp-board", role: "table", "aria-label": "Dây chuyền các quy trình" },
    tgEl("div", { class: "dp-b-head", role: "row" },
      tgEl("span", { role: "columnheader" }, "Quy trình"),
      DP_COT.map(([, ten], i) => tgEl("span", { role: "columnheader" }, tgEl("i", { class: "dp-st-n", "aria-hidden": "true" }, String(i + 1)), ten)),
      tgEl("span", { role: "columnheader", class: "dp-b-x" }, tgEl("span", { class: "sr-only" }, "Mở chi tiết"))));
  for (const q of ds) {
    bang.append(dpBoardRow(q));
    if (TG.moHang.has(q.id)) bang.append(tgEl("div", { class: "dp-b-detail", role: "row" }, dpCard(q)));
  }
  return bang;
}

function dpBoardRow(q) {
  const [st, nhan] = DP_STATE[q.trang_thai] || DP_STATE.cho;
  const mo = TG.moHang.has(q.id);
  const tu = q.tu_dong || { du: false, thieu: [] };
  const lat = () => { if (TG.moHang.has(q.id)) TG.moHang.delete(q.id); else TG.moHang.add(q.id); dpRender(); };
  const hang = tgEl("div", { class: "dp-b-row", role: "row", tabindex: "0", dataset: { state: q.trang_thai }, "aria-expanded": String(mo),
    onclick: (e) => { if (!e.target.closest("a, button")) lat(); },
    onkeydown: (e) => { if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); lat(); } } },
    // lý do gốc của quy trình là lý do của một khâu (đã hiện ở ô khâu đó): chỉ để ở tooltip của tên, không lặp thành dòng
    tgEl("div", { class: "dp-b-name", role: "cell" },
      tgEl("div", { class: "dp-b-title" }, stateBadge(st, nhan, "dp-badge"), tgEl("b", { title: q.ly_do ? `${q.ten}\n${q.ly_do}` : q.ten }, q.ten),
        q.dang_chay ? tgEl("span", { class: "tg-live" }, tgEl("i"), "Đang chạy") : null),
      tgEl("span", { class: "dp-auto", dataset: { du: tu.du ? "1" : "0" }, title: tu.du ? "Cả ba khâu đều có lịch đang bật" : `Khâu chưa có lịch tự chạy: ${tu.thieu.join(", ")}` },
        tu.du ? "Tự động đủ 3 khâu" : `Chưa tự động: ${tu.thieu.length} khâu`)),
    DP_COT.map(([ma]) => dpBoardCell(q.khau.find((k) => k.ma === ma))),
    tgEl("span", { class: "dp-b-x", role: "cell", "aria-hidden": "true" }, mo ? "▴" : "▾"));
  hang.title = mo ? "Bấm để thu gọn" : "Bấm để xem lý do, cách sửa và việc lịch của 3 khâu";
  return hang;
}

// Một ô khâu: dòng số liệu chính (theo `so` của server), dòng phụ = lý do đầu tiên khi khâu không tốt, không thì lần chạy kế tiếp
function dpBoardCell(k) {
  if (!k) return tgEl("div", { class: "dp-b-cell", role: "cell", dataset: { state: "nghi" } }, tgEl("span", { class: "tg-muted" }, "–"));
  const [st, nhan] = DP_STATE[k.trang_thai] || DP_STATE.cho;
  const so = k.so || {};
  const n = (x) => Number(x) || 0;
  const phan = k.ma === "lay_video" ? [`Kho chờ ${n(so.con_cho)}`, so.luu_gan ? `vừa lưu ${n(so.luu_gan)}` : ""]
    : k.ma === "xu_ly" ? [`${n(so.cho)} chờ`, `${n(so.xong)} xong`, so.loi ? `${n(so.loi)} lỗi` : ""]
      : [`${n(so.cho_dang)} chờ đăng`, so.loi_dang ? `${n(so.loi_dang)} lỗi` : "", so.chua_du ? `${n(so.chua_du)} chưa đủ bước` : ""];
  const chinh = phan.filter(Boolean).join(" · ") || k.tom_tat || "";
  const viecBat = (k.viec || []).filter((v) => v.bat && v.lan_toi);
  const keTiep = viecBat.length ? Math.min(...viecBat.map((v) => Number(v.lan_toi))) : 0;
  const dangChay = so.dang_chay || (k.viec || []).some((v) => v.dang_chay || (v.lan_cuoi && v.lan_cuoi.trang_thai === "chay"));
  const phu = k.trang_thai !== "tot" && k.ly_do.length ? k.ly_do[0]
    : dangChay ? "Đang chạy" : keTiep ? `Chạy kế tiếp ${tgTime(keTiep)}` : (k.viec || []).length ? "Lịch đang tắt" : "Chưa có việc lịch";
  return tgEl("div", { class: "dp-b-cell", role: "cell", dataset: { state: k.trang_thai } },
    tgEl("div", { class: "dp-b-cell-h" }, stateBadge(st, nhan), tgEl("b", { title: k.tom_tat || chinh }, chinh)),
    tgEl("span", { class: k.trang_thai === "loi" ? "dp-b-sub tg-err" : "dp-b-sub", title: phu }, phu));
}

function dpCard(q) {
  const [st, nhan] = DP_STATE[q.trang_thai] || DP_STATE.cho;
  const mo = TG.mo.has(q.id);
  const tu = q.tu_dong || { du: false, thieu: [] };
  const nut = tgEl("button", {
    type: "button", class: "btn secondary small dp-more", "aria-expanded": String(mo),
    onclick: () => { if (TG.mo.has(q.id)) TG.mo.delete(q.id); else TG.mo.add(q.id); dpRender(); },
  }, iconEl("ui-list"), mo ? "Thu gọn việc lịch" : "Việc lịch của 3 khâu");
  return tgEl("article", { class: "dp-card", dataset: { state: q.trang_thai } },
    tgEl("header", { class: "dp-head" },
      tgEl("div", { class: "dp-title" },
        stateBadge(st, nhan, "dp-badge"),
        tgEl("h3", { title: q.ten }, q.ten),
        q.dang_chay ? tgEl("span", { class: "tg-live" }, tgEl("i"), "Đang chạy") : null,
        tgEl("span", { class: "dp-auto", dataset: { du: tu.du ? "1" : "0" },
          title: tu.du ? "Cả ba khâu đều có lịch đang bật" : `Khâu chưa có lịch tự chạy: ${tu.thieu.join(", ")}` },
        tu.du ? "Tự động đủ 3 khâu" : `Chưa tự động: ${tu.thieu.join(", ")}`)),
      tgEl("p", { class: "dp-why" }, q.ly_do),
      tgEl("p", { class: "dp-src tg-muted" }, `Nguồn: ${(q.nguon || []).join(", ") || "cả Kho"}`)),
    tgEl("ol", { class: "dp-stages" }, q.khau.map((k, i) => dpStage(k, i))),
    tgEl("div", { class: "dp-foot" }, nut),
    mo ? dpDetail(q) : null);
}

function dpStage(k, i) {
  const [st, nhan] = DP_STATE[k.trang_thai] || DP_STATE.cho;
  return tgEl("li", { class: "dp-stage", dataset: { state: k.trang_thai } },
    tgEl("div", { class: "dp-st-head" },
      tgEl("span", { class: "dp-st-n", "aria-hidden": "true" }, String(i + 1)),
      tgEl("b", null, k.ten),
      stateBadge(st, nhan)),
    tgEl("p", { class: "dp-st-sum" }, k.tom_tat),
    k.ly_do.length ? tgEl("ul", { class: "dp-st-why" }, k.ly_do.slice(0, 3).map((r) => tgEl("li", { title: r }, r))) : null,
    k.hanh_dong.length ? tgEl("div", { class: "dp-st-acts" }, dpActions(k.hanh_dong)) : null);
}

// Hành động gợi ý của server: mở trang liên quan (chỉ nhận trang nội bộ dạng "ten.html...") hoặc mở hộp thoại tạo việc đã điền sẵn
function dpActions(ds) {
  const da = new Set();
  const ra = [];
  for (const h of ds) {
    const khoa = h.kieu + (h.href || h.nhan);
    if (da.has(khoa) || ra.length >= 3) continue;
    da.add(khoa);
    if (h.kieu === "lien_ket" && /^[a-z-]+\.html([?#].*)?$/.test(h.href || "")) {
      ra.push(tgEl("a", { class: "btn secondary small", href: h.href }, h.nhan));
    } else if (h.kieu === "tao_viec" && TG_TANG_TEN[h.tang]) {
      ra.push(tgEl("button", { type: "button", class: "btn small", onclick: () => tgOpenDialog(null, h.tang, { loai: h.loai, ten: h.ten, tham_so: h.tham_so || {} }) },
        iconEl("ui-plus"), h.nhan));
    } else if (h.kieu === "sua_viec" && TG_TANG_TEN[h.tang]) {      // mở hộp thoại sửa đúng việc đó (ví dụ để bật "tự lấy thêm video cũ")
      ra.push(tgEl("button", { type: "button", class: "btn small", onclick: () => {
        const v = (tgTier(h.tang) || { viec: [] }).viec.find((x) => x.id === h.id);
        if (v) tgOpenDialog(v, h.tang); else toast("Việc này không còn, hãy tải lại trang");
      } }, iconEl("ui-edit"), h.nhan));
    }
  }
  return ra;
}

function dpDetail(q) {
  return tgEl("div", { class: "dp-detail" }, q.khau.map((k, i) => tgEl("section", { class: "dp-d-st" },
    tgEl("h4", null, `${i + 1} · ${k.ten}`),
    k.viec.length ? tgEl("div", { class: "dp-jobs" }, k.viec.map((v) => (v.loai === "lich_quy_trinh" ? dpWfRow(v) : dpJobRow(v))))
      : tgEl("p", { class: "tg-muted" }, "Chưa có việc lịch nào cho khâu này."))));
}

// Một việc lịch dạng gọn (trong một khâu, hoặc ở mục "không thuộc quy trình nào"): công tắc, tên, lịch, lần chạy cuối, Chạy, Sửa
function dpJobRow(v) {
  const tang = v.tang || TG.tier;
  const p = tgJobParts(tang, v);
  return tgEl("div", { class: "dp-job", dataset: { on: v.bat ? "1" : "0" } },
    tgEl("label", { class: "tg-switch" }, p.sw, tgEl("i")),
    tgEl("div", { class: "dp-job-t" }, tgEl("b", { title: v.ten }, v.ten),
      tgEl("span", { class: "tg-muted" }, `${TG_TANG_TEN[tang] || tang} · ${TG_KIND_LABEL[v.loai] || v.loai} · ${tgSchedText(v)}${v.bat && v.lan_toi ? ` · kế tiếp ${tgTime(v.lan_toi)}` : v.bat ? "" : " · đang tắt"}`)),
    tgEl("div", { class: "tg-cell" }, tgRunCell(v.loai, v.lan_cuoi)),
    tgEl("div", { class: "tg-acts" }, p.chay, p.sua));
}

// Lịch riêng của quy trình (khâu Xử lý): bật / tắt và sửa ở trang Quy trình; ở đây chỉ chạy ngay
function dpWfRow(v) {
  const che = v.mode === "daily" && v.at ? `Hằng ngày lúc ${v.at}` : v.mode === "after_crawl" ? "Sau mỗi lần lấy video xong" : v.every_hours ? `Mỗi ${v.every_hours} giờ` : "Theo lịch của quy trình";
  const chay = tgEl("button", { class: "btn secondary small", type: "button", title: "Chạy quy trình ngay một lần", onclick: async (ev) => {
    ev.currentTarget.disabled = true;
    try {
      const res = await fetch(`/api/workflows/${encodeURIComponent(v.id)}/run`, { method: "POST" });
      const d = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chạy được quy trình");
      toast(d.status === "queued" ? `Đang có quy trình khác chạy: đã thêm vào hàng đợi (vị trí ${d.vi_tri})` : "Đã bắt đầu chạy quy trình");
    } catch (e) { toast(e.message); }
    setTimeout(tgLoad, 1500);
  } }, iconEl("ui-play"), "Chạy");
  const sua = tgEl("a", { class: "btn secondary small", href: `schedule.html?wf=${encodeURIComponent(v.ten)}`, title: "Bật / tắt lịch và sửa quy trình ở trang Quy trình" }, iconEl("ui-edit"), "Mở quy trình");
  return tgEl("div", { class: "dp-job", dataset: { on: v.bat ? "1" : "0" } },
    tgEl("span", { class: "dp-wf-on", dataset: { on: v.bat ? "1" : "0" } }, v.bat ? "Bật" : "Tắt"),
    tgEl("div", { class: "dp-job-t" }, tgEl("b", null, "Lịch tự chạy của quy trình"),
      tgEl("span", { class: "tg-muted" }, `${che}${v.bat && v.lan_toi ? ` · kế tiếp ${tgTime(v.lan_toi)}` : v.bat ? "" : " · đang tắt"}${v.dang_chay ? " · đang chạy" : ""}`)),
    tgEl("div", { class: "tg-cell" }, tgRunCell("lich_quy_trinh", v.lan_cuoi)),
    tgEl("div", { class: "tg-acts" }, chay, sua));
}

// ---------------------------------------------------------------- quản lý việc lịch theo tầng
function tgRenderTiers() {
  const box = document.getElementById("tg-tiers");
  box.textContent = "";
  for (const t of TG.tiers) {
    const bat = t.viec.filter((v) => v.bat).length;
    const r = tgEl("input", { type: "radio", name: "tg-tier", value: t.tang });
    r.checked = t.tang === TG.tier;
    r.addEventListener("change", () => tgSelect(t.tang));
    box.append(tgEl("label", null, r, tgEl("span", null, `${t.stt} · ${t.ten} (${bat}/${t.viec.length} bật)`)));
  }
}

function tgRenderPanel() {
  const t = tgTier(TG.tier);
  if (!t) return;
  const bat = t.viec.filter((v) => v.bat).length;
  document.getElementById("tg-eyebrow").textContent = `Tầng ${t.stt} · ${t.ten}`;
  document.getElementById("tg-title").textContent = "Việc lịch";
  document.getElementById("tg-sub").textContent = t.viec.length
    ? `${t.viec.length} việc, ${bat} đang bật. Bật hoặc tắt từng việc bằng công tắc; "Chạy" chạy ngay một lần.`
    : t.tom_tat + ".";

  const box = document.getElementById("tg-jobs");
  box.textContent = "";
  const empty = document.getElementById("tg-empty");
  empty.hidden = t.viec.length > 0;
  empty.textContent = "";
  if (!t.viec.length) {
    empty.append(tgEl("b", null, "Tầng này chưa có việc lịch"),
      tgEl("span", null, "Bấm \"Thêm việc\" để tạo. Việc mới luôn ở trạng thái tắt cho tới khi bạn bật."));
  }
  if (t.viec.length) {
    const th = (txt) => tgEl("span", { role: "columnheader" }, txt);
    box.append(tgEl("div", { class: "tg-row tg-row-h", role: "row" },
      th("Việc"), th("Lịch"), th("Kế tiếp"), th("Lần chạy cuối"), tgEl("span", { role: "columnheader" }, tgEl("span", { class: "tg-sr" }, "Thao tác"))));
  }
  for (const v of t.viec) box.append(tgJobRow(t.tang, v));

  document.getElementById("tg-h-sub").textContent = `Tầng ${t.ten}`;
  const hist = document.getElementById("tg-history");
  hist.textContent = "";
  const ls = (TG.history || []).slice(0, 12);
  hist.style.setProperty("--tg-h-rows", String(Math.max(1, Math.ceil(ls.length / 2)))); // số hàng khi lịch sử chia hai cột (CSS)
  if (!ls.length) hist.append(tgEl("p", { class: "tg-h-empty" }, "Tầng này chưa có lần chạy nào."));
  const loaiCua = new Map(t.viec.map((v) => [v.id, v.loai]));
  for (const l of ls) {
    const k = tgKetQua(loaiCua.get(l.viec_id), l);
    hist.append(tgEl("div", { class: "tg-hrow", dataset: { state: k.state } },
      stateBadge(k.state, k.text),
      tgEl("div", { class: "tg-hmain" },
        tgEl("b", { title: l.ten }, l.ten),
        tgEl("span", { class: "tg-hmsg", title: k.msg || null }, `${l.kieu === "tay" ? "Chạy tay" : "Tự động"}${k.msg ? ` · ${k.msg}` : ""}`)),
      tgEl("time", { class: "tg-htime" }, tgTime(l.bat_dau))));
  }
}

// Công tắc, nút Chạy / Sửa / Xoá của một việc (dùng chung cho bảng theo tầng và hàng gọn trong từng khâu)
function tgJobParts(tang, v) {
  const sw = tgEl("input", { type: "checkbox", role: "switch", "aria-label": `Bật hoặc tắt «${v.ten}»` });
  sw.checked = v.bat;
  sw.addEventListener("change", async () => {
    if (sw.checked && v.loai === "dang_thanh_pham" && !(await confirmDialog(
      `Việc «${v.ten}» ĐĂNG CÔNG KHAI thành phẩm lên các nơi đăng đã chọn theo lịch. Bật lịch cho việc này?`,
      { title: "Bật đăng công khai theo lịch", ok: "Bật lịch", danger: true }))) { sw.checked = false; return; }
    try { await tgApi("PUT", `/${tang}/viec/${v.id}`, { bat: sw.checked }); toast(sw.checked ? "Đã bật lịch" : "Đã tắt lịch"); }
    catch (e) { toast(e.message); }
    await tgLoad();
  });
  // Tầng đang bận thì bấm Chạy là XẾP HÀNG (server trả `cho` = vị trí); việc đang chờ thì nút thành "Bỏ chờ"
  const chay = v.cho
    ? tgEl("button", { class: "btn secondary small", type: "button", title: "Việc đang chờ tầng rảnh để chạy. Bấm để bỏ khỏi hàng đợi", onclick: async (ev) => {
      ev.currentTarget.disabled = true;
      try { await tgApi("DELETE", `/${tang}/viec/${v.id}/cho`); toast("Đã bỏ khỏi hàng đợi"); }
      catch (e) { toast(e.message); }
      await tgLoad();
    } }, iconEl("ui-x"), `Bỏ chờ (thứ ${v.cho})`)
    : tgEl("button", { class: "btn secondary small", type: "button", title: "Chạy ngay một lần (tầng đang bận thì xếp hàng chờ)", onclick: async (ev) => {
      ev.currentTarget.disabled = true;
      try {
        const d = await tgApi("POST", `/${tang}/viec/${v.id}/chay`);
        toast(d.cho ? `Tầng đang chạy việc khác: đã xếp hàng (thứ ${d.cho})` : "Đã bắt đầu chạy");
      } catch (e) { toast(e.message); }
      setTimeout(tgLoad, 800);
    } }, iconEl("ui-play"), "Chạy");
  const sua = tgEl("button", { class: "btn secondary small icon-btn", type: "button", title: "Sửa", "aria-label": `Sửa «${v.ten}»`, onclick: () => tgOpenDialog(v, tang) }, iconEl("ui-edit"));
  const xoa = tgEl("button", { class: "btn secondary small icon-btn tg-del", type: "button", title: "Xoá", "aria-label": `Xoá «${v.ten}»`, onclick: async () => {
    if (!(await confirmDialog(`Xoá việc «${v.ten}» và lịch sử chạy của nó?`, { title: "Xoá việc lịch", ok: "Xoá", danger: true }))) return;
    try { await tgApi("DELETE", `/${tang}/viec/${v.id}`); } catch (e) { toast(e.message); }
    await tgLoad();
  } }, iconEl("ui-trash"));
  return { sw, chay, sua, xoa };
}

function tgJobRow(tang, v) {
  const p = tgJobParts(tang, v);
  const kind = TG_KIND_LABEL[v.loai] || v.loai;
  return tgEl("div", { class: "tg-row", role: "row", dataset: { on: v.bat ? "1" : "0" } },
    tgEl("div", { class: "tg-job", role: "cell" },
      tgEl("label", { class: "tg-switch" }, p.sw, tgEl("i")),
      tgEl("div", null, tgEl("b", { title: v.ten }, v.ten), kind !== v.ten ? tgEl("span", { class: "tg-kind" }, kind) : null)),
    tgEl("span", { class: "tg-cell", role: "cell", "data-l": "Lịch" }, tgSchedText(v)),
    tgEl("span", { class: "tg-cell", role: "cell", "data-l": "Kế tiếp" }, v.bat && v.lan_toi ? tgTime(v.lan_toi) : tgEl("span", { class: "tg-muted" }, "Đang tắt")),
    tgEl("span", { class: "tg-cell", role: "cell", "data-l": "Lần chạy cuối" }, tgRunCell(v.loai, v.lan_cuoi)),
    tgEl("div", { class: "tg-acts", role: "cell" }, p.chay, p.sua, p.xoa));
}

// ---------------------------------------------------------------- hộp thoại thêm / sửa
function tgParamsUI(loai, tham) {
  const box = document.getElementById("tg-f-tham-so");
  box.textContent = "";
  const sel = (id, label, items, val, empty) => {
    const s = tgEl("select", { id });
    if (!items.length) s.append(tgEl("option", { value: "" }, empty));
    for (const [v, t] of items) s.append(tgEl("option", { value: v }, t));
    if (val) s.value = val;
    return tgEl("label", { class: "e-field" }, label, s);
  };
  if (loai === "crawl_mot_kenh") {
    const boSung = tgEl("input", { id: "tg-p-bo-sung", type: "checkbox", checked: !!tham.tu_bo_sung });
    // "Không lấy khi kênh còn đủ video" (21/11/2026, người dùng: "thêm công tắc mặc định bật, nếu video trong kho của kênh hiện tại còn 2 video thì không cần lấy
    // thêm"): dùng chung số ngưỡng với "Tự lấy thêm"; thiếu khoá (việc cũ) cũng là bật, như server (tang_luu_tru._kiem_tra_crawl)
    const boQua = tgEl("input", { id: "tg-p-bo-qua", type: "checkbox", checked: tham.bo_qua_khi_du !== false });
    const nguong = tgEl("label", { class: "e-field" }, "Số video CHƯA XỬ LÝ cần có sẵn của kênh trong Kho",
      tgEl("input", { id: "tg-p-nguong", class: "text-input", type: "number", min: "1", max: "20", value: tham.nguong || 2 }));
    const dongBo = () => { nguong.hidden = !boSung.checked && !boQua.checked; };
    boSung.addEventListener("change", dongBo);
    boQua.addEventListener("change", dongBo);
    box.append(sel("tg-p-kenh", "Kênh", TG.refs.kenh.map((p) => [p.id, `${p.name || p.id} · ${p.platform}`]), tham.profile_id, "Chưa có kênh đã lưu"),
      tgEl("label", { class: "e-field" }, "Số video mới nhất xem mỗi lần", tgEl("input", { id: "tg-p-limit", class: "text-input", type: "number", min: "1", max: "200", value: tham.limit || 20 })),
      tgEl("label", { class: "check" }, boQua, " Không lấy khi kênh còn đủ video chưa xử lý trong Kho"),
      tgEl("label", { class: "check" }, boSung, " Tự lấy thêm video CŨ khi kênh sắp hết video để xử lý"),
      nguong,
      tgEl("p", { class: "hint" }, "Còn đủ số video trên thì lần chạy bỏ qua, không lấy gì (đỡ tốn ổ đĩa). Lấy video mới xong mà Kho còn ít hơn số trên thì đi tiếp xuống các video cũ hơn (từ chỗ lần trước dừng) và lưu thêm cho đủ, để khâu Xử lý không bị cạn video. Bilibili đi được hết kênh (cùng cách đọc danh sách với trang Kênh đã lưu), có nghỉ giữa các video."));
    dongBo();
  } else if (loai === "don_hoan_thanh") {
    // Tự dọn video Hoàn thành (21/11/2026): cùng thao tác với nút "Dọn dẹp Hoàn thành" của Kho, server: tang_luu_tru._don_hoan_thanh
    box.append(tgEl("div", { class: "notice-warn tg-public", role: "note" }, "Việc này XOÁ file KHÔNG hoàn tác: thành phẩm và mọi file của video gốc (video, tiếng, phụ đề, bản dịch...). Giữ lại link, tên, kênh và ảnh bìa gốc để lần lấy video sau KHÔNG tải lại video đó. Bài đã đăng trên nền tảng không bị xoá."),
      tgEl("label", { class: "e-field" }, "Dọn video đã Hoàn thành từ (ngày) trở lên",
        tgEl("input", { id: "tg-p-ngay", class: "text-input", type: "number", min: "1", max: "365", value: tham.so_ngay || 7 })),
      tgEl("p", { class: "hint" }, "Tính từ lúc cả video gốc và mọi thành phẩm của nó đều Hoàn thành (đăng đủ nơi). Video không ghi lúc Hoàn thành thì không tự dọn (dọn tay ở tab Hoàn thành của Kho)."));
  } else if (loai === "chay_quy_trinh") {
    // Giữ tồn thành phẩm (21/11/2026, người dùng: "Xử lý video ban đêm hoặc luôn đảm bảo trong kho có video thành phẩm"): ngoài khung giờ vẫn chạy khi thành phẩm
    // chờ đăng của quy trình còn ít hơn số này (0 = chỉ chạy trong khung giờ); server: tang_xu_ly._ngoai_khung
    box.append(sel("tg-p-qt", "Quy trình", TG.refs.quy_trinh.map((w) => [w.id, w.name]), tham.workflow_id, "Chưa có quy trình"),
      tgEl("label", { class: "e-field" }, "Ngoài khung giờ vẫn xử lý khi thành phẩm chờ đăng ít hơn (0 = chỉ chạy trong khung giờ)",
        tgEl("input", { id: "tg-p-giu", class: "text-input", type: "number", min: "0", max: "20", value: tham.giu_thanh_pham ?? (TG.edit ? 0 : 2) })),
      tgEl("p", { class: "hint" }, "Quy trình chỉ xử lý video đã có trong Kho rồi lưu thành phẩm; lấy video về Kho là việc của tầng Lưu trữ, đăng là việc của tầng Studio. "
        + "Ví dụ khung Ban đêm và số 2: đêm nào cũng xử lý, ban ngày chỉ xử lý thêm khi còn dưới 2 thành phẩm chờ đăng (kiểm lại mỗi 30 phút)."));
  } else if (loai === "dang_thanh_pham") {
    const chon = new Set(tham.dich_ids || []);
    box.append(tgEl("div", { class: "notice-warn tg-public", role: "note" }, "Việc này ĐĂNG CÔNG KHAI. Chỉ đăng lên các nơi bạn chọn dưới đây, mỗi lần tối đa số video bên dưới, và bỏ qua thành phẩm có lần đăng trước bị lỗi."),
      sel("tg-p-qt-loc", "Chỉ thành phẩm của quy trình", [["", "Mọi quy trình"], ...TG.refs.quy_trinh.map((w) => [w.name, w.name])], tham.quy_trinh || "", "Mọi quy trình"),
      tgEl("div", { class: "fgroup" }, tgEl("span", { class: "flabel" }, "Nơi đăng"),
        TG.refs.noi_dang.length ? TG.refs.noi_dang.map((d) => {
          const cb = tgEl("input", { type: "checkbox", value: d.id, class: "tg-p-dich" });
          cb.checked = chon.has(d.id);
          return tgEl("label", { class: "check tg-dich" }, cb, dangLogo(d, 26), tgEl("span", null, `${d.ten} · ${TG_PLATFORM[d.nen_tang] || d.nen_tang}`));
        }) : tgEl("p", { class: "hint" }, tgEl("span", null, "Chưa có nơi đăng. Thêm ở trang "), tgEl("a", { href: "noi-dang.html" }, "Nơi đăng"), ".")),
      tgEl("label", { class: "e-field" }, "Số video tối đa mỗi lần (1–10)", tgEl("input", { id: "tg-p-limit", class: "text-input", type: "number", min: "1", max: "10", value: tham.limit || 2 })),
      tgEl("label", { class: "check" }, tgEl("input", { id: "tg-p-ai", type: "checkbox", checked: !!tham.nhan_ai }), " Gắn nhãn nội dung do AI tạo"));
  }
}

function tgCollectParams(loai) {
  const v = (id) => (document.getElementById(id) || {}).value;
  if (loai === "crawl_mot_kenh") {
    const boSung = document.getElementById("tg-p-bo-sung").checked;
    return { profile_id: v("tg-p-kenh"), limit: Number(v("tg-p-limit")), tu_bo_sung: boSung, nguong: Number(v("tg-p-nguong")) || 2,
             bo_qua_khi_du: document.getElementById("tg-p-bo-qua").checked };
  }
  if (loai === "don_hoan_thanh") return { so_ngay: Math.max(1, Math.min(365, Number(v("tg-p-ngay")) || 7)) };
  if (loai === "chay_quy_trinh") return { workflow_id: v("tg-p-qt"), giu_thanh_pham: Math.max(0, Math.min(20, Number(v("tg-p-giu")) || 0)) };
  if (loai === "dang_thanh_pham") {
    return { dich_ids: [...document.querySelectorAll(".tg-p-dich:checked")].map((c) => c.value), limit: Number(v("tg-p-limit")), nhan_ai: document.getElementById("tg-p-ai").checked, quy_trinh: v("tg-p-qt-loc") || "" };
  }
  return {};
}

function tgSyncWhen() {
  const hn = document.querySelector('input[name="tg-che-do"]:checked').value === "hang_ngay";
  document.getElementById("tg-f-gio-l").hidden = hn;
  document.getElementById("tg-f-luc-l").hidden = !hn;
}

// v: việc đang sửa (null = thêm mới); tang: tầng của việc; dien: điền sẵn khi thêm mới từ gợi ý của một khâu {loai, ten, tham_so}
async function tgOpenDialog(v, tang = TG.tier, dien = null) {
  TG.dlgTier = tang;
  const t = tgTier(tang);
  if (!t) return;
  TG.edit = v || null;
  document.getElementById("tg-dlg-title").textContent = v ? "Sửa việc" : "Thêm việc";
  document.getElementById("tg-dlg-sub").textContent = `Tầng ${t.stt} · ${t.ten}`;
  const loai = document.getElementById("tg-f-loai");
  loai.textContent = "";
  for (const k of t.loai_viec) loai.append(tgEl("option", { value: k.loai }, TG_KIND_LABEL[k.loai] || k.loai));
  loai.disabled = !!v;
  loai.value = v ? v.loai : dien && t.loai_viec.some((k) => k.loai === dien.loai) ? dien.loai : t.loai_viec[0].loai;
  document.getElementById("tg-f-ten").value = v ? v.ten : dien ? dien.ten || "" : "";
  document.querySelector(`input[name="tg-che-do"][value="${v ? v.che_do : "khoang"}"]`).checked = true;
  document.getElementById("tg-f-gio").value = v ? v.moi_gio : 6;
  document.getElementById("tg-f-luc").value = v ? v.luc : "08:00";
  document.getElementById("tg-f-bat").checked = v ? v.bat : false;          // việc mới luôn tắt cho tới khi người dùng tự bật
  tgKhungDat(v, tang);
  document.getElementById("tg-dlg-error").hidden = true;
  await tgLoadRefs();
  tgOnKind(v ? v.tham_so : dien ? dien.tham_so : {});
  tgSyncWhen();
  document.getElementById("tg-dlg").showModal();
}

function tgOnKind(tham) {
  const t = tgTier(TG.dlgTier);
  const loai = document.getElementById("tg-f-loai").value;
  const k = t.loai_viec.find((x) => x.loai === loai);
  document.getElementById("tg-f-mota").textContent = k ? k.mo_ta : "";
  tgParamsUI(loai, tham || {});
}

async function tgLoadRefs() {
  const get = async (u, k) => { try { const r = await fetch(u); return r.ok ? (await r.json())[k] || [] : []; } catch { return []; } };
  [TG.refs.kenh, TG.refs.quy_trinh, TG.refs.noi_dang] = await Promise.all([get("/api/profiles", "profiles"), get("/api/workflows", "workflows"), get("/api/dang", "dich")]);
}

async function tgSave(ev) {
  ev.preventDefault();
  const err = document.getElementById("tg-dlg-error");
  const loai = document.getElementById("tg-f-loai").value;
  const body = {
    ten: document.getElementById("tg-f-ten").value.trim(),
    bat: document.getElementById("tg-f-bat").checked,
    che_do: document.querySelector('input[name="tg-che-do"]:checked').value,
    moi_gio: Number(document.getElementById("tg-f-gio").value) || 6,
    luc: document.getElementById("tg-f-luc").value || "08:00",
    tham_so: tgCollectParams(loai),
    ...tgKhungDoc(),
  };
  if (body.bat && loai === "don_hoan_thanh" && !(await confirmDialog(
    `Việc này tự XOÁ file của video đã Hoàn thành từ ${body.tham_so.so_ngay} ngày trở lên (không hoàn tác; vẫn giữ link để không tải lại). Lưu và bật lịch?`,
    { title: "Bật tự dọn video Hoàn thành", ok: "Lưu và bật", danger: true }))) return;
  if (body.bat && loai === "dang_thanh_pham" && !(await confirmDialog(
    "Việc này ĐĂNG CÔNG KHAI thành phẩm theo lịch. Lưu và bật lịch ngay?",
    { title: "Bật đăng công khai theo lịch", ok: "Lưu và bật", danger: true }))) return;
  const btn = document.getElementById("tg-dlg-save");
  btn.disabled = true;
  try {
    if (TG.edit) await tgApi("PUT", `/${TG.dlgTier}/viec/${TG.edit.id}`, body);
    else await tgApi("POST", `/${TG.dlgTier}/viec`, { loai, ...body });
    document.getElementById("tg-dlg").close();
    toast("Đã lưu việc");
    await tgLoad();
  } catch (e) {
    err.textContent = e.message;
    err.hidden = false;
  } finally {
    btn.disabled = false;
  }
}

// ---------------------------------------------------------------- tải và khởi động
async function tgSelect(id) {
  TG.tier = id;
  history.replaceState(null, "", "#" + id);
  await tgLoad();
}

async function tgLoad() {
  if (TG.dangTai) { TG.taiLai = true; return; }   // đang tải dở (vd. vừa bật/tắt một việc): tải thêm một lần ngay sau lần này để không hiện dữ liệu cũ
  TG.dangTai = true;
  const err = document.getElementById("tg-error");
  try {
    const [tiers, dp, hist] = await Promise.all([
      tgApi("GET", ""),
      tgApi("GET", "/dieu-phoi").catch((e) => ({ loi: e.message })),
      tgApi("GET", `/${TG.tier}/lich-su?gioi_han=12`).catch(() => []),
    ]);
    TG.tiers = tiers;
    TG.history = hist;
    if (dp && dp.loi) {
      err.textContent = `Không đọc được trạng thái các quy trình: ${dp.loi}`;
      err.hidden = false;
    } else {
      TG.dp = dp;
      err.hidden = true;
    }
  } catch (e) {
    err.textContent = `Không tải được dữ liệu các tầng: ${e.message}`;
    err.hidden = false;
    return;
  } finally {
    TG.dangTai = false;
    if (TG.taiLai) { TG.taiLai = false; setTimeout(tgLoad, 0); }
  }
  dpRender();
  tgRenderTiers();
  tgRenderPanel();
}

document.getElementById("tg-new").addEventListener("click", () => tgOpenDialog(null, TG.tier));
document.getElementById("tg-form").addEventListener("submit", tgSave);
document.getElementById("tg-f-loai").addEventListener("change", () => tgOnKind({}));
document.getElementById("tg-f-che-do").addEventListener("change", tgSyncWhen);
document.getElementById("tg-f-khung").addEventListener("change", tgKhungSync);
for (const id of ["tg-dlg-close", "tg-dlg-cancel"]) document.getElementById(id).addEventListener("click", () => document.getElementById("tg-dlg").close());

// tang.html#luu_tru|xu_ly|studio (tiêu đề nhóm ở thanh bên): mở thẳng phần quản lý việc lịch của tầng đó
const _tgHash = (location.hash || "").slice(1);
if (["luu_tru", "xu_ly", "studio"].includes(_tgHash)) {
  TG.tier = _tgHash;
  document.getElementById("tg-manage").open = true;
}
dpRender();
tgLoad().then(() => { if (document.getElementById("tg-manage").open && _tgHash) document.getElementById("tg-manage").scrollIntoView({ block: "start" }); });
// Không làm mới khi đang mở bất kỳ hộp thoại nào (sửa việc, hộp xác nhận) để khỏi dựng lại bảng dưới tay người dùng.
setInterval(() => { if (!document.hidden && !document.querySelector("dialog[open]")) tgLoad(); }, 10000);
