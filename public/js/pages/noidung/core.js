/* Trang Nội dung: trạng thái chung, gọi API, tiện ích DOM. Chữ do AI/người dùng nhập luôn đi qua textContent, không innerHTML. */

const ND = {
  pages: [],          // Page (kèm số liệu)
  pageId: "",         // Page đang xem ở tab Bài viết
  plans: [],          // kế hoạch của Page đang xem
  planId: "",         // "" = mọi kế hoạch
  posts: [],          // bài đã tải (đã lọc theo Page, kế hoạch, ô tìm)
  status: "",         // lọc trạng thái bài
  sel: new Set(),     // mã bài đang chọn
  overview: null,     // /api/noi-dung/tong-quan
  openId: "",         // mã bài đang mở trong hộp thoại
  tab: "bai",
};

const ND_STATUS = {
  chua_viet: ["Chưa viết", "none"], dang_viet: ["Đang viết", "running"], da_viet: ["Đã viết", "paused"],
  da_duyet: ["Đã duyệt", "done"], da_dang: ["Đã đăng", "done"], bo_qua: ["Bỏ qua", "none"], loi: ["Lỗi", "error"],
};
const ND_IMG = {
  chua: ["Chưa có ảnh", "none"], dang_tao: ["Đang tạo ảnh", "running"], xong: ["Có ảnh", "done"], loi: ["Ảnh lỗi", "error"], bo_qua: ["Không dùng ảnh", "none"],
};
const ND_POST = {
  cho: ["Chờ đăng", "paused"], dang: ["Đang đăng", "running"], da_bam: ["Kiểm tra Facebook", "error"], loi: ["Đăng lỗi", "error"],
  da_dang: ["Đã đăng lên Facebook", "done"], chay_thu: ["Đã chạy thử", "none"],
};
const ND_PLATFORM = { facebook: "Facebook", youtube: "YouTube", tiktok: "TikTok", instagram: "Instagram", threads: "Threads", khac: "Khác" };

async function ndApi(method, url, body) {
  const res = await fetch("/api/noi-dung" + url, {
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

/** Dựng phần tử: h("div", {class: "a", onclick: fn, dataset: {x: 1}}, "chữ", node, ...) */
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "text") el.textContent = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

function ndIcon(name, cls) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ico" + (cls ? " " + cls : ""));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `img/icons.svg?v=4#${name}`);
  svg.append(use);
  return svg;
}

function ndBadge(pair) {
  return stateBadge(pair[1], pair[0]);
}

function ndFmtTime(iso) {
  // "2026-11-05T07:00[:00]" -> "07:00 ngày 05/11" (không qua Date để không lệch múi giờ)
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
  return m ? `${m[4]}:${m[5]} ngày ${m[3]}/${m[2]}` : iso || "";
}

function ndFmtDay(ymd) {
  const [y, m, d] = ymd.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  return isNaN(dt) ? ymd : dt.toLocaleDateString("vi-VN", { weekday: "long", day: "2-digit", month: "2-digit" });
}

function ndFmtDur(sec) {
  if (sec < 90) return `${Math.max(1, Math.round(sec))} giây`;
  return `${Math.round(sec / 60)} phút`;
}

function ndToast(msg) { toast(msg); }

function ndShowError(el, msg) {
  el.textContent = msg || "";
  el.hidden = !msg;
}

/** Chạy một thao tác bấm nút: khoá nút, báo lỗi bằng toast, luôn mở khoá lại. */
async function ndBusy(btn, fn) {
  if (btn) btn.disabled = true;
  try {
    return await fn();
  } catch (e) {
    ndToast(e.message || "Có lỗi xảy ra");
  } finally {
    if (btn) btn.disabled = false;
  }
}

const ndCurrentPage = () => ND.pages.find((p) => p.id === ND.pageId) || null;

// ---------------------------------------------------------------- dải trạng thái

function ndChip(state, label, detail, onclick) {
  const el = h("button", { type: "button", class: "nd-chip", onclick: onclick || null, title: detail || "" },
    h("span", { class: "nd-dot", dataset: { state } }), h("span", { class: "nd-chip-l" }, label), detail ? h("span", { class: "nd-chip-d" }, detail) : null);
  if (!onclick) el.disabled = true;
  return el;
}

function ndRenderStrip() {
  const o = ND.overview;
  const box = $("nd-strip");
  box.replaceChildren();
  if (!o) return;
  const c = o.claude;
  let cs = "off", cd = "Chưa đăng nhập";
  if (c.login.state === "waiting") { cs = "run"; cd = "Đang đăng nhập"; }
  else if (c.nghi_giay > 0) { cs = "warn"; cd = `Nghỉ ${ndFmtDur(c.nghi_giay)} (hết lượt)`; }
  else if (c.enabled) { cs = "ok"; cd = "Sẵn sàng"; }
  else if (c.logged_in_at) { cd = "Chưa bật"; }
  box.append(ndChip(cs, "Claude", cd, () => ndSwitchTab("ketnoi")));
  const g = o.chatgpt;
  if (g) {
    let gs = "off", gd = "Chưa đăng nhập";
    if (g.login.state === "waiting") { gs = "run"; gd = "Đang đăng nhập"; }
    else if (g.nghi_giay > 0) { gs = "warn"; gd = `Nghỉ ${ndFmtDur(g.nghi_giay)} (hết lượt)`; }
    else if (g.enabled) { gs = "ok"; gd = c.nghi_giay > 0 || !c.enabled ? "Đang thay Claude" : "Dự phòng sẵn sàng"; }
    else if (g.logged_in_at) gd = "Chưa bật (dự phòng)";
    box.append(ndChip(gs, "ChatGPT", gd, () => ndSwitchTab("ketnoi")));
  }

  const nguon = o.anh.nguon;
  box.append(ndChip(nguon.length ? "ok" : "off", "Ảnh", nguon.length ? nguon.map((n) => (n === "gemini" ? "Gemini" : "Meta AI")).join(" → ") : "Chưa có AI tạo ảnh",
    () => ndSwitchTab("ketnoi")));

  const l = o.lich;
  const nTd = l.trang_tu_dong_ke_hoach + l.trang_tu_dong_viet;
  box.append(ndChip(l.tam_dung ? "warn" : nTd ? "ok" : "off", "Lịch",
    l.tam_dung ? "Đang tạm dừng" : nTd ? `${l.trang_tu_dong_viet} Page tự viết, ${l.trang_tu_dong_ke_hoach} tự lập kế hoạch` + (l.trang_tu_dang ? `, ${l.trang_tu_dang} tự ĐĂNG` : "") : "Chưa bật cho Page nào", () => ndSwitchTab("ketnoi")));

  const fb = o.facebook;
  if (fb && fb.chua_nhap > 0) box.append(ndChip(fb.dang_nhap ? "warn" : "off", "Page Facebook mới", fb.dang_nhap ? `${fb.chua_nhap} chưa nhập` : "chưa đăng nhập Facebook", () => ndOpenFbDialog()));

  box.append(ndChip(o.viec_dang_mo ? "run" : "off", "Việc đang chạy", o.viec_dang_mo ? String(o.viec_dang_mo) : "Không có", () => ndSwitchTab("nhatky")));
}

async function ndLoadOverview() {
  try {
    ND.overview = await ndApi("GET", "/tong-quan");
  } catch {
    ND.overview = null;
  }
  ndRenderStrip();
  if (typeof ndRenderConnect === "function") ndRenderConnect();
  if (typeof ndRenderLog === "function" && ND.tab === "nhatky") ndRenderLog();
}

// ---------------------------------------------------------------- tab

function ndSwitchTab(tab) {
  ND.tab = tab;
  for (const b of document.querySelectorAll(".lib-tabs .lib-tab")) {
    const on = b.dataset.tab === tab;
    b.setAttribute("aria-selected", on ? "true" : "false");
    b.tabIndex = on ? 0 : -1;
  }
  for (const p of document.querySelectorAll(".nd-panel")) p.hidden = p.id !== "ndp-" + tab;
  try { sessionStorage.setItem("nd-tab", tab); } catch { /* không có sessionStorage thì thôi */ }
  if (tab === "trang") ndRenderPages();
  if (tab === "prompt") ndLoadPrompt();
  if (tab === "nhatky") ndRenderLog();
  if (tab === "ketnoi") ndRenderConnect();
}
