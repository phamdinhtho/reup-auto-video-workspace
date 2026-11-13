/* Trang AI dịch: DeepSeek qua một cửa sổ trình duyệt đăng nhập sẵn, không cần API key (server giữ phiên đăng nhập trong hồ sơ trình
   duyệt riêng, xem backend/services/ai/chat_web.py). CHỈ còn dùng để đọc chữ trên ảnh (phụ đề cứng) và hiệu đính — 09/11/2026, mọi việc
   dịch/viết nội dung khác đã chuyển sang ChatGPT (xem aichatgpt.js). */

let aiwData = null;
let aiwTimer = null;

function aiwSummary(d) {
  if (!d.browser) return "Không tìm thấy Edge hoặc Chrome trên máy nên chưa dùng được cách này.";
  if (d.login.state === "waiting") return d.login.message;
  if (d.enabled) return `Đang dùng ${d.label} để dịch, viết nội dung và đọc chữ trên ảnh.`;
  if (d.logged_in_at) {
    let when = d.logged_in_at;
    try { when = new Date(d.logged_in_at).toLocaleString("vi-VN"); } catch { /* giữ chuỗi gốc */ }
    return `Đã đăng nhập ${d.label} lúc ${when}. Bấm Kiểm tra rồi Dùng để dịch và viết nội dung.`;
  }
  return `Chưa đăng nhập ${d.label}.`;
}

function aiwRender(d) {
  aiwData = d;
  const waiting = d.login.state === "waiting";
  const loggedIn = !!d.logged_in_at;
  $("aiw-status").textContent = aiwSummary(d);
  $("aiw-status").dataset.state = !d.browser ? "error" : waiting ? "run" : loggedIn ? "done" : "off";
  $("aiw-login").disabled = waiting || !d.browser;
  aiSetBtn($("aiw-login"), loggedIn ? `Đăng nhập lại ${d.label}` : `Đăng nhập ${d.label}`);
  $("aiw-cancel").hidden = !waiting;
  $("aiw-test").disabled = waiting || !loggedIn;
  $("aiw-clean").disabled = waiting || !loggedIn;
  $("aiw-toggle").disabled = waiting || !loggedIn;
  aiSetBtn($("aiw-toggle"), d.enabled ? "Ngừng dùng DeepSeek" : "Dùng để dịch và viết nội dung", d.enabled ? "ui-pause" : "ui-play");
  $("aiw-toggle").classList.toggle("secondary", d.enabled);
  if (d.login.state === "failed" && d.login.message) $("aiw-note").textContent = d.login.message;
  else if (d.last.ok === false && d.last.message) $("aiw-note").textContent = "Lần dùng gần nhất lỗi: " + d.last.message;
  clearTimeout(aiwTimer);
  if (waiting) aiwTimer = setTimeout(aiwLoad, 2000);
}

async function aiwLoad() {
  try {
    aiwRender(await aiRequest("GET", "/api/translate/web"));
  } catch {
    $("aiw-status").textContent = "Không đọc được trạng thái dịch bằng web chat.";
  }
}

async function aiwAct(method, url, body) {
  $("aiw-note").textContent = "";
  try {
    aiwRender(await aiRequest(method, url, body));
    if (typeof aiRefreshWarning === "function") aiRefreshWarning();
  } catch (e) {
    $("aiw-note").textContent = e.message;
  }
}

$("aiw-login").addEventListener("click", () => aiwAct("POST", "/api/translate/web/login"));
$("aiw-cancel").addEventListener("click", () => aiwAct("POST", "/api/translate/web/login/cancel"));
$("aiw-toggle").addEventListener("click", () => aiwAct("PUT", "/api/translate/web", { enabled: !aiwData.enabled }));

$("aiw-test").addEventListener("click", async () => {
  const btn = $("aiw-test");
  const note = $("aiw-note");
  btn.disabled = true;
  note.textContent = "Đang kiểm tra: mở cửa sổ ẩn, xác nhận đăng nhập và thấy ô chat...";
  try {
    const d = await aiRequest("POST", "/api/translate/web/check");
    note.textContent = `✓ Kết nối tốt${d.ms ? ` (${d.ms} ms)` : ""}.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aiwLoad();
  }
});

$("aiw-clean").addEventListener("click", async () => {
  const btn = $("aiw-clean");
  const note = $("aiw-note");
  btn.disabled = true;
  note.textContent = "Đang dọn dẹp các đoạn chat cũ (chừa lại 2 đoạn gần nhất)...";
  try {
    const d = await aiRequest("POST", "/api/translate/web/clean");
    const info = d.results && d.results.deepseek ? d.results.deepseek : d;
    if (info.ok === false) throw new Error(info.error || "Không dọn được đoạn chat cũ.");
    note.textContent = `✓ Đã dọn dẹp ${aiwData ? aiwData.label : 'DeepSeek'}: xoá ${info.deleted || 0} đoạn chat cũ, chừa lại ${info.kept || 2} đoạn gần nhất.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aiwLoad();
  }
});

aiwLoad();
