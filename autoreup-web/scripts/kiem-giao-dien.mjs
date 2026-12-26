// Kiểm giao diện tự động trên dữ liệu THẬT mà không ghi gì: `npm run kiem-giao-dien` (build trước, rồi chạy file này).
// Mở mọi trang (lấy từ các <Route path> của src/App.tsx) ở giao diện sáng và tối bằng Edge/Chrome ẩn qua DevTools, rồi báo:
//   - lỗi JS (ngoại lệ, console.error) và trang tràn ngang;
//   - chữ có độ tương phản dưới ngưỡng WCAG 2 (4,5:1; chữ lớn 3:1). Màu quy về sRGB qua canvas nên đúng cả màu oklch của Tailwind 4,
//     nền tính chồng lớp theo độ trong suốt; bỏ qua chữ trên ảnh, thành phần bị khoá và phần tử aria-hidden (trang trí).
// Sau các trang còn mở các HỘP THOẠI chính (chi tiết video ở Kho, sửa quy trình, tạo việc lịch, chi tiết ở Kết quả video; mã lấy qua API GET) và chỉ đo
// phần bên trong hộp; hộp không mở được cũng là lỗi (giao diện đã đổi, cần sửa danh sách `cacHopThoai`). Mở hộp thoại không ghi gì.
// Có lỗi thì thoát mã 1. Báo cáo và ảnh chụp (khung 1440x900) ở .kiem-giao-dien/.
//
// AN TOÀN: tự bật `vite preview` với AUTOREUP_READONLY=1 (proxy trả 403 cho mọi yêu cầu ghi) và TỪ CHỐI chạy nếu một POST thử không bị chặn;
// trong trình duyệt còn chặn thêm mọi /api không phải GET. App thật có thể tự ĐĂNG CÔNG KHAI nên công cụ này không bao giờ được ghi.
// Biến môi trường: BASE (dùng server có sẵn thay vì tự bật; vẫn phải chỉ đọc), PORT (mặc định 5174), WAIT (ms chờ mỗi trang, mặc định 6000),
// THEME (light | dark | cả hai), TRANG ("/kho /ket-qua" chỉ kiểm vài trang; khi đó bỏ hộp thoại trừ khi HOP=1), HOP=0 (bỏ hộp thoại), EDGE (đường dẫn trình duyệt),
// LUU (JSON các khoá localStorage đặt trước khi mở trang, để kiểm trạng thái công tắc đang bật, ví dụ '{"autoreup-web-kho-hien-da-don":true}'),
// RONG / CAO (khung nhìn, mặc định 1440x900; RONG < 768 thì giả lập điện thoại, ví dụ RONG=390 như iPhone, 07/12/2026), FULL=1 (chụp cả trang thay vì một màn).
// Trang tràn ngang thì báo kèm các phần tử thò ra ngoài khung (phần tử ngoài cùng, không tính phần nằm trong khung tự cuộn ngang).
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";

const GOC = new URL("..", import.meta.url);
const RA = join(GOC.pathname.replace(/^\/([A-Za-z]:)/, "$1"), ".kiem-giao-dien");
const PORT = Number(process.env.PORT || 5174);
const WAIT = Number(process.env.WAIT || 6000);
const THEMES = process.env.THEME ? [process.env.THEME] : ["light", "dark"];
const RONG = Number(process.env.RONG || 1440);
const CAO = Number(process.env.CAO || (RONG < 768 ? 844 : 900));
const DUOI_ANH = RONG === 1440 ? "" : `-${RONG}`;   // ảnh chụp ở bề rộng khác mặc định có hậu tố, không đè ảnh 1440
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function cacTrang() {
  if (process.env.TRANG) return process.env.TRANG.split(/\s+/).filter(Boolean);
  const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
  const ds = ["/"];
  for (const m of app.matchAll(/<Route\s+path="([^"*]+)"/g)) ds.push("/" + m[1]);
  return ds;
}

function timTrinhDuyet() {
  const ung = [process.env.EDGE, "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Google/Chrome/Application/chrome.exe", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/microsoft-edge", "/usr/bin/google-chrome"].filter(Boolean);
  const p = ung.find((x) => existsSync(x));
  if (!p) throw new Error("Không tìm thấy Edge/Chrome; đặt biến EDGE=<đường dẫn trình duyệt>.");
  return p;
}

async function choUrl(url, lan = 80) {
  for (let i = 0; i < lan; i++) {
    try {
      const r = await fetch(url);
      if (r.ok) return r;
    } catch {}
    await sleep(250);
  }
  throw new Error("Không mở được " + url);
}

// ---------------------------------------------------------------- server chỉ đọc
let preview = null;
const BASE = process.env.BASE || `http://127.0.0.1:${PORT}`;
if (!process.env.BASE) {
  preview = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--port", String(PORT), "--strictPort"], {
    cwd: new URL("..", import.meta.url), env: { ...process.env, AUTOREUP_READONLY: "1", NO_OPEN: "1", WEB_PORT: String(PORT) }, stdio: "ignore",
  });
}
let ketThuc = () => {};
try {
  await choUrl(BASE + "/");
  // Phép thử vô hại: POST vào đường dẫn KHÔNG có ở AutoReup. Proxy chỉ đọc chặn mọi /api không phải GET (403); lọt tới backend thật thì chỉ là 404, không ghi gì.
  const thu = await fetch(BASE + "/api/__kiem-chi-doc__", { method: "POST" });
  if (thu.status !== 403) throw new Error(`DỪNG: ${BASE} không ở chế độ chỉ đọc (POST thử trả ${thu.status}, cần 403). Không kiểm trên server có thể ghi.`);
} catch (e) {
  console.error(e.message);
  preview?.kill();
  process.exit(2);
}

// ---------------------------------------------------------------- trình duyệt ẩn
const cong = 9300 + Math.floor(Math.random() * 500);
const hoSo = join(tmpdir(), "kiem-giao-dien-" + cong);
const tdd = spawn(timTrinhDuyet(), ["--headless=new", `--remote-debugging-port=${cong}`, `--user-data-dir=${hoSo}`, "--no-first-run", "--disable-extensions",
  "--window-size=1440,900", "about:blank"], { stdio: "ignore" });
ketThuc = async () => {
  tdd.kill();
  preview?.kill();
  await sleep(400);
  try { rmSync(hoSo, { recursive: true, force: true }); } catch {}
};
await choUrl(`http://127.0.0.1:${cong}/json/version`);
const trangTd = (await (await fetch(`http://127.0.0.1:${cong}/json/list`)).json()).find((t) => t.type === "page");
const ws = new WebSocket(trangTd.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let ma = 0;
const cho = new Map();
const loiJs = [];
function gui(method, params = {}) {
  const i = ++ma;
  ws.send(JSON.stringify({ id: i, method, params }));
  return new Promise((r) => {
    cho.set(i, r);
    setTimeout(() => cho.has(i) && (cho.delete(i), r({ timeout: method })), 60000);
  });
}
ws.addEventListener("message", (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && cho.has(m.id)) { cho.get(m.id)(m); cho.delete(m.id); return; }
  const p = m.params || {};
  if (m.method === "Fetch.requestPaused") {
    if (!["GET", "HEAD"].includes(p.request.method) && p.request.url.includes("/api/"))
      gui("Fetch.fulfillRequest", { requestId: p.requestId, responseCode: 403, responseHeaders: [{ name: "Content-Type", value: "application/json" }], body: Buffer.from('{"detail":"chặn"}').toString("base64") });
    else gui("Fetch.continueRequest", { requestId: p.requestId });
  }
  if (m.method === "Runtime.exceptionThrown") loiJs.push("Ngoại lệ: " + (p.exceptionDetails?.exception?.description || p.exceptionDetails?.text || "").slice(0, 300));
  if (m.method === "Runtime.consoleAPICalled" && p.type === "error") loiJs.push("console.error: " + p.args.map((a) => a.value ?? a.description).join(" ").slice(0, 300));
});
await gui("Page.enable");
await gui("Runtime.enable");
await gui("Fetch.enable", { patterns: [{ urlPattern: "*/api/*", requestStage: "Request" }] });
await gui("Emulation.setDeviceMetricsOverride", { width: RONG, height: CAO, deviceScaleFactor: 1, mobile: RONG < 768 });
if (RONG < 768) await gui("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });

/** Ảnh chụp một màn, hoặc cả trang khi FULL=1 (trang rất dài như /kho có thể làm lệnh chụp treo, xem MEMORY.md). */
async function chup() {
  if (process.env.FULL !== "1") return gui("Page.captureScreenshot", { format: "png" });
  const cao = (await gui("Runtime.evaluate", { expression: "Math.min(document.documentElement.scrollHeight, 8000)", returnByValue: true })).result?.result?.value || CAO;
  return gui("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: 0, y: 0, width: RONG, height: cao, scale: 1 } });
}

// Chạy trong trang: chữ dưới ngưỡng tương phản (chỉ trong phần tử `goc` nếu có, ví dụ "dialog[open]") + tràn ngang
const DO_HAM = `((goc) => {
  const cv = document.createElement("canvas"); cv.width = cv.height = 1;
  const cx = cv.getContext("2d", { willReadFrequently: true });
  const nho = new Map();
  const rgba = (c) => { if (nho.has(c)) return nho.get(c); cx.clearRect(0, 0, 1, 1); cx.fillStyle = "#000"; cx.fillStyle = c; cx.fillRect(0, 0, 1, 1);
    const d = cx.getImageData(0, 0, 1, 1).data; const v = [d[0], d[1], d[2], d[3] / 255]; nho.set(c, v); return v; };
  const tron = (t, d) => { const a = t[3]; return [t[0]*a + d[0]*(1-a), t[1]*a + d[1]*(1-a), t[2]*a + d[2]*(1-a), 1]; };
  const lum = (c) => { const f = (x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }; return 0.2126*f(c[0]) + 0.7152*f(c[1]) + 0.0722*f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  function nen(el) {
    const lop = [];
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.backgroundImage && cs.backgroundImage !== "none" && !cs.backgroundImage.startsWith("linear-gradient")) return null;
      const c = rgba(cs.backgroundColor);
      if (c[3] > 0) { lop.push(c); if (c[3] >= 0.999) break; }
    }
    let kq = [255, 255, 255, 1];
    if (!lop.length || lop[lop.length - 1][3] < 0.999) kq = rgba(getComputedStyle(document.body).backgroundColor);
    for (let i = lop.length - 1; i >= 0; i--) kq = tron(lop[i], kq);
    return kq;
  }
  const root = goc ? document.querySelector(goc) : document.body;
  if (!root) return { khongThay: true, thap: [], tranNgang: false };
  const thap = [];
  const da = new Set();
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let t = w.nextNode(); t; t = w.nextNode()) {
    const s = t.textContent.trim(); if (!s) continue;
    const el = t.parentElement; if (!el || da.has(el)) continue; da.add(el);
    if (el.closest("svg,script,style,[aria-hidden=true],video,option,input,textarea")) continue;
    const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1 || r.bottom < 0 || r.top > 2700) continue;
    const cs = getComputedStyle(el); if (cs.visibility === "hidden") continue;
    let op = 1; for (let e = el; e; e = e.parentElement) op *= parseFloat(getComputedStyle(e).opacity);
    if (op < 0.9 || el.closest("[disabled],[aria-disabled=true]")) continue;
    const bg = nen(el); if (!bg) continue;
    const fg = tron(rgba(cs.color), bg);
    const cr = ratio(fg, bg);
    const px = parseFloat(cs.fontSize), lon = px >= 24 || (parseInt(cs.fontWeight) >= 700 && px >= 18.66);
    if (cr < (lon ? 3 : 4.5)) thap.push({ cr: Math.round(cr * 100) / 100, mau: fg.slice(0, 3).map(Math.round).join(",") + " trên " + bg.slice(0, 3).map(Math.round).join(","),
      chu: s.slice(0, 50), lop: (el.className + "").slice(0, 90) });
  }
  const sc = document.scrollingElement;
  const tranNgang = sc.scrollWidth > sc.clientWidth + 1;
  // phần tử thò ra ngoài khung nhìn: chỉ phần tử "lá" (không con nào thò), bỏ phần nằm trong khung tự cuộn / cắt ngang (overflow-x khác visible)
  // và phần tử fixed; gộp theo thẻ + lớp để một hàng bảng không chiếm hết danh sách
  const thoRa = [];
  if (tranNgang) {
    const W = sc.clientWidth;
    const trongKhungCuon = (el) => { for (let e = el.parentElement; e && e !== document.body; e = e.parentElement) { if (getComputedStyle(e).overflowX !== "visible") return true; } return false; };
    const bi = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.right > W + 1 && getComputedStyle(el).position !== "fixed" && !trongKhungCuon(el); };
    const daGap = new Set();
    for (const el of document.body.querySelectorAll("*")) {
      if (thoRa.length >= 10) break;
      if (!bi(el) || [...el.children].some(bi)) continue;
      const khoa = el.tagName + "." + el.className;
      if (daGap.has(khoa)) continue;
      daGap.add(khoa);
      const r = el.getBoundingClientRect();
      const cha = el.parentElement;
      thoRa.push({ the: el.tagName.toLowerCase(), rong: Math.round(r.width), phai: Math.round(r.right), lop: (el.className + "").slice(0, 100),
        cha: cha ? (cha.tagName.toLowerCase() + "." + (cha.className + "").slice(0, 80)) : "", chu: (el.textContent || "").trim().slice(0, 40) });
    }
  }
  // hộp thoại: thân hộp (khung cuộn dọc) bị nội dung rộng hơn đẩy ra thanh cuộn ngang
  const khungTran = goc ? [root, ...root.querySelectorAll(".overflow-y-auto")].find((e) => e.scrollWidth > e.clientWidth + 1) : null;
  const tranHop = !!khungTran;
  // phần tử "lá" vượt mép phải của khung bị tràn (bỏ phần nằm trong khung cuộn ngang riêng bên trong nó)
  const thoRaHop = [];
  if (khungTran) {
    const P = khungTran.getBoundingClientRect().left + khungTran.clientWidth;
    const trongCuonCon = (el) => { for (let e = el.parentElement; e && e !== khungTran; e = e.parentElement) { if (getComputedStyle(e).overflowX !== "visible") return true; } return false; };
    const bi = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.right > P + 1 && !trongCuonCon(el); };
    const daGap = new Set();
    for (const el of khungTran.querySelectorAll("*")) {
      if (thoRaHop.length >= 8) break;
      if (!bi(el) || [...el.children].some(bi)) continue;
      const khoa = el.tagName + "." + el.className;
      if (daGap.has(khoa)) continue;
      daGap.add(khoa);
      const r = el.getBoundingClientRect();
      const cha = el.parentElement;
      thoRaHop.push({ the: el.tagName.toLowerCase(), rong: Math.round(r.width), vuot: Math.round(r.right - P), lop: (el.className + "").slice(0, 100),
        cha: cha ? (cha.tagName.toLowerCase() + "." + (cha.className + "").slice(0, 80)) : "", chu: (el.textContent || "").trim().slice(0, 40) });
    }
  }
  return { thap, tranNgang, thoRa, tranHop, thoRaHop };
})`;
const DO = (goc = null) => `${DO_HAM}(${JSON.stringify(goc)})`;

/** Hộp thoại cần kiểm, mã video / quy trình lấy từ dữ liệu thật qua GET. Bấm nút (`js`) chỉ để MỞ hộp, không bấm nút ghi nào. */
async function cacHopThoai() {
  if ((process.env.TRANG && process.env.HOP !== "1") || process.env.HOP === "0") return [];
  const doc = async (duong) => {
    try {
      return await (await fetch(BASE + duong)).json();
    } catch {
      return null;
    }
  };
  const ds = [];
  const kho = await doc("/api/library");
  const video = (kho?.items || []).find((m) => !m.product && !m.missing && !m.archived && !m.excluded);
  if (video) ds.push({ ma: "kho-chi-tiet", ten: "Kho: chi tiết video", duong: `/kho?mo=${encodeURIComponent(video.id)}`, goc: "dialog[open]" });
  // Hộp «Tên phim» (13/12/2026): bấm chỉ MỞ hộp; nút chỉ có khi một quy trình bật «Đặt tên phim riêng»
  if ((await doc("/api/ten-phim"))?.quy_trinh?.length)
    ds.push({ ma: "kho-ten-phim", ten: "Kho: tên phim", duong: "/kho", goc: "dialog[open]",
      js: `(() => { const b = document.querySelector("main button[title^='Đặt tên phim cho video gốc']"); b && b.click(); return !!b; })()` });
  // Hộp "Thêm link" (28/11/2026): thành phẩm đã đăng YouTube / TikTok mà chưa có link; bấm chỉ MỞ hộp, đo hộp con (dialog mở thứ hai)
  const ht = await doc("/api/library?tab=completed&limit=300");
  const chuaLink = (ht?.items || []).find((m) => m.product && Object.entries(m.publish?.dang || {}).some(([nt, d]) => (nt === "youtube" || nt === "tiktok") && !d?.link));
  if (chuaLink)
    ds.push({ ma: "kho-them-link", ten: "Kho: thêm link bài đã đăng", duong: `/kho?mo=${encodeURIComponent(chuaLink.id)}`, goc: "dialog[open] ~ dialog[open]",
      js: `(() => { const b = [...document.querySelectorAll("dialog[open] button")].find((x) => x.textContent.trim() === "Thêm link"); b && b.click(); return !!b; })()` });
  const cacQt = (await doc("/api/workflows"))?.workflows || [];
  const qt = cacQt[0];
  // mục "Thành phẩm": ảnh bìa đã chuyển sang việc đăng của tầng Studio (11/12/2026), mục này chỉ còn câu chỉ sang đó (cần bật lưu thành phẩm)
  const qtBia = cacQt.find((w) => w.options?.save_product) || qt;
  if (qtBia)
    ds.push({ ma: "quy-trinh-thanh-pham", ten: "Quy trình: thành phẩm", duong: `/lich?tang=xu_ly&sua=${encodeURIComponent(qtBia.id)}`, goc: "dialog[open]",
      js: `(() => { const b = [...document.querySelectorAll("dialog[open] section > button")].find((x) => x.textContent.trim().startsWith("Thành phẩm")); b && b.click(); return !!b; })()` });
  // danh sách quy trình nằm ở tab Xử lý video của Việc lịch (29/11/2026); cột Lịch tự chạy mở hộp tạo / sửa việc lịch của quy trình
  if (qt) {
    ds.push({ ma: "quy-trinh-sua", ten: "Quy trình: sửa", duong: `/lich?tang=xu_ly&sua=${encodeURIComponent(qt.id)}`, goc: "dialog[open]" });
    // mục "Âm thanh và dịch" của hộp sửa (ô chọn giọng + nút nghe thử, 30/11/2026): bấm chỉ MỞ mục, không đổi tuỳ chọn nào
    ds.push({ ma: "quy-trinh-giong", ten: "Quy trình: giọng đọc", duong: `/lich?tang=xu_ly&sua=${encodeURIComponent(qt.id)}`, goc: "dialog[open]",
      js: `(() => { const b = [...document.querySelectorAll("dialog[open] section > button")].find((x) => x.textContent.trim().startsWith("Âm thanh và dịch")); b && b.click(); return !!b; })()` });
    ds.push({ ma: "quy-trinh-lich", ten: "Quy trình: lịch tự chạy", duong: "/lich?tang=xu_ly", goc: "dialog[open]",
      js: `(() => { const b = document.querySelector("main button[title^='Sửa việc lịch'], main button[title^='Đặt lịch tự chạy']"); b && b.click(); return !!b; })()` });
  }
  ds.push({ ma: "lich-tao-viec", ten: "Việc lịch: tạo việc", duong: "/lich", goc: "dialog[open]",
    js: `(() => { const b = [...document.querySelectorAll("main button")].find((x) => x.textContent.trim().startsWith("Thêm việc")); b && b.click(); return !!b; })()` });
  // tầng Studio: hộp tạo việc ĐĂNG THÀNH PHẨM (nơi đăng, nhãn AI, kiểu ảnh bìa; 11/12/2026); bấm chỉ MỞ hộp, không tạo việc
  ds.push({ ma: "lich-tao-viec-dang", ten: "Việc lịch: tạo việc đăng", duong: "/lich?tang=studio", goc: "dialog[open]",
    js: `(() => { const b = [...document.querySelectorAll("main button")].find((x) => x.textContent.trim().startsWith("Thêm việc")); b && b.click(); return !!b; })()` });
  // cùng hộp đó với YouTube chọn Riêng tư (12/12/2026): bấm chỉ đổi lựa chọn trong hộp, không lưu
  ds.push({ ma: "lich-dang-rieng-tu", ten: "Việc lịch: đăng YouTube Riêng tư", duong: "/lich?tang=studio", goc: "dialog[open]",
    js: `(async () => { const nut = (g, t) => [...document.querySelectorAll(g)].find((x) => x.textContent.trim().startsWith(t));
      const b = nut("main button", "Thêm việc"); if (!b) return false; b.click(); await new Promise((r) => setTimeout(r, 1200));
      const o = [...document.querySelectorAll("dialog[open] label")].find((x) => x.closest("div.grid")?.parentElement?.textContent.startsWith("YouTube")); o && o.click();
      await new Promise((r) => setTimeout(r, 200)); const c = nut("dialog[open] button", "Riêng tư"); c && c.click(); return !!c; })()` });
  // hàng chờ của một việc đăng thành phẩm (kiểu ảnh bìa của việc, trạng thái "Chờ ảnh bìa"; 11/12/2026): `?hang=` chỉ MỞ khung hàng chờ, chỉ đọc
  const vDang = ((await doc("/api/tang")) || []).flatMap((t) => t.viec || []).find((v) => v.loai === "dang_thanh_pham");
  if (vDang) ds.push({ ma: "lich-hang-cho-dang", ten: "Việc lịch: hàng chờ đăng", duong: `/lich?tang=studio&hang=${encodeURIComponent(vDang.id)}`, goc: "main" });
  // hộp đăng một thành phẩm ở Kho (11/12/2026): nút "Chạy thử đăng" chỉ MỞ hộp (chạy thử còn phải bấm nút trong hộp; proxy chỉ đọc cũng chặn lệnh gửi)
  const tp = (kho?.items || []).find((m) => m.product && !m.missing && !m.archived && !m.excluded && !m.split && !m.completed);
  if (tp)
    ds.push({ ma: "kho-dang", ten: "Kho: đăng một thành phẩm", duong: `/kho?tab=product&mo=${encodeURIComponent(tp.id)}`, goc: "dialog[open] ~ dialog[open]",
      js: `(() => { const b = [...document.querySelectorAll("dialog[open] button")].find((x) => x.textContent.trim() === "Chạy thử đăng"); b && b.click(); return !!b; })()` });
  // Cài đặt (30/11/2026): hộp xác nhận xoá cookie; bấm "Xoá" chỉ MỞ hộp hỏi, không bấm xác nhận (proxy chỉ đọc cũng chặn lệnh xoá)
  const ck = await doc("/api/cookies");
  if ((ck?.platforms || []).some((p) => p.file))
    ds.push({ ma: "cai-dat-xoa-cookie", ten: "Cài đặt: xác nhận xoá cookie", duong: "/cai-dat", goc: "dialog[open]",
      js: `(() => { const b = document.querySelector("main button[aria-label^='Xoá cookie']"); b && b.click(); return !!b; })()` });
  const kq = (await doc("/api/tang/ket-qua")) || [];
  if (Array.isArray(kq) && kq[0]) ds.push({ ma: "ket-qua-chi-tiet", ten: "Kết quả video: chi tiết", duong: `/ket-qua?id=${encodeURIComponent(kq[0].ma)}`, goc: "main" });
  return ds;
}

mkdirSync(RA, { recursive: true });
const HOP_THOAI = await cacHopThoai();
const baoCao = [];
let loi = 0;
await gui("Page.navigate", { url: BASE + "/khong-co" });
await sleep(1500);
for (const theme of THEMES) {
  await gui("Runtime.evaluate", { expression: `localStorage.setItem("autoreup-web-theme", ${JSON.stringify(theme)})` });
  for (const [k, v] of Object.entries(JSON.parse(process.env.LUU || "{}"))) {
    await gui("Runtime.evaluate", { expression: `localStorage.setItem(${JSON.stringify(k)}, ${JSON.stringify(JSON.stringify(v))})` });
  }
  for (const duong of cacTrang()) {
    loiJs.length = 0;
    await gui("Page.navigate", { url: BASE + duong });
    await sleep(WAIT);
    const kq = (await gui("Runtime.evaluate", { expression: DO(), returnByValue: true })).result?.result?.value || { thap: [], tranNgang: false };
    const anh = await chup();
    const ten = `${duong === "/" ? "tong-quan" : duong.slice(1).replace(/[/?=&#]/g, "_")}-${theme}${DUOI_ANH}.png`;
    if (anh.result) writeFileSync(join(RA, ten), Buffer.from(anh.result.data, "base64"));
    const dong = { trang: duong, theme, anh: ten, loiJs: [...new Set(loiJs)], tranNgang: kq.tranNgang, thoRa: kq.thoRa || [], tuongPhanThap: kq.thap };
    const hong = dong.loiJs.length + Number(dong.tranNgang) + dong.tuongPhanThap.length;
    loi += hong;
    baoCao.push(dong);
    console.log(`${hong ? "✗" : "✓"} ${theme.padEnd(5)} ${duong.padEnd(16)}` + (hong ? ` lỗi JS ${dong.loiJs.length} · tràn ngang ${dong.tranNgang ? "có" : "không"} · chữ mờ ${dong.tuongPhanThap.length}` : ""));
    for (const x of dong.loiJs.slice(0, 3)) console.log("    " + x);
    for (const x of dong.tuongPhanThap.slice(0, 3)) console.log(`    ${x.cr}:1  ${x.mau}  "${x.chu}"  .${x.lop}`);
    for (const x of dong.thoRa.slice(0, 6)) console.log(`    thò ra: <${x.the}> rộng ${x.rong} tới ${x.phai}px  .${x.lop}  (cha ${x.cha})  "${x.chu}"`);
  }
  for (const h of HOP_THOAI) {
    loiJs.length = 0;
    await gui("Page.navigate", { url: BASE + h.duong });
    await sleep(WAIT);
    if (h.js) {
      await gui("Runtime.evaluate", { expression: h.js, returnByValue: true, awaitPromise: true });
      await sleep(2500);
    }
    const kq = (await gui("Runtime.evaluate", { expression: DO(h.goc), returnByValue: true })).result?.result?.value || { khongThay: true, thap: [] };
    const anh = await chup();
    const ten = `hop-${h.ma}-${theme}${DUOI_ANH}.png`;
    if (anh.result) writeFileSync(join(RA, ten), Buffer.from(anh.result.data, "base64"));
    const dong = { hopThoai: h.ten, trang: h.duong, theme, anh: ten, loiJs: [...new Set(loiJs)], khongMo: !!kq.khongThay, tranHop: !!kq.tranHop, thoRaHop: kq.thoRaHop || [], tuongPhanThap: kq.thap || [] };
    const hong = dong.loiJs.length + Number(dong.khongMo) + Number(dong.tranHop) + dong.tuongPhanThap.length;
    loi += hong;
    baoCao.push(dong);
    console.log(`${hong ? "✗" : "✓"} ${theme.padEnd(5)} [hộp] ${h.ten}` + (dong.khongMo ? " · KHÔNG mở được (giao diện đã đổi?)" : "") + (dong.tranHop ? " · thân hộp tràn ngang" : "")
      + (dong.loiJs.length || dong.tuongPhanThap.length ? ` · lỗi JS ${dong.loiJs.length} · chữ mờ ${dong.tuongPhanThap.length}` : ""));
    for (const x of dong.loiJs.slice(0, 3)) console.log("    " + x);
    for (const x of dong.thoRaHop.slice(0, 4)) console.log(`    thò ra ${x.vuot}px: <${x.the}> rộng ${x.rong}  .${x.lop}  (trong ${x.cha})  "${x.chu}"`);
    for (const x of dong.tuongPhanThap.slice(0, 3)) console.log(`    ${x.cr}:1  ${x.mau}  "${x.chu}"  .${x.lop}`);
  }
}
writeFileSync(join(RA, "bao-cao.json"), JSON.stringify(baoCao, null, 1));
console.log(loi ? `\n${loi} lỗi. Chi tiết và ảnh chụp: .kiem-giao-dien/` : "\nKhông có lỗi. Ảnh chụp: .kiem-giao-dien/");
ws.close();
await ketThuc();
process.exit(loi ? 1 : 0);
