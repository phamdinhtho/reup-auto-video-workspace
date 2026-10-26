/* Trang AI dịch: Gemini web tạo ảnh bìa tiếng Việt qua một cửa sổ trình duyệt đăng nhập sẵn, không cần API key
   (server giữ phiên đăng nhập trong hồ sơ trình duyệt riêng, xem backend/services/ai/gemini_web.py). */

let aigData = null;
let aigTimer = null;

function aigSummary(d) {
  if (!d.browser) return "Không tìm thấy Edge hoặc Chrome trên máy nên chưa dùng được cách này.";
  if (d.login.state === "waiting") return d.login.message;
  if (d.enabled) return `Đang tạo ảnh bìa tiếng Việt bằng ${d.label} (trang web).`;
  if (d.logged_in_at) {
    let when = d.logged_in_at;
    try { when = new Date(d.logged_in_at).toLocaleString("vi-VN"); } catch { /* giữ chuỗi gốc */ }
    return `Đã đăng nhập ${d.label} lúc ${when}. Bấm Kiểm tra rồi Dùng để tạo ảnh bìa.`;
  }
  return `Chưa đăng nhập ${d.label}.`;
}

function aigRender(d) {
  aigData = d;
  const waiting = d.login.state === "waiting";
  const loggedIn = !!d.logged_in_at;
  $("aig-status").textContent = aigSummary(d);
  $("aig-status").dataset.state = !d.browser ? "error" : waiting ? "run" : loggedIn ? "done" : "off";
  $("aig-login").disabled = waiting || !d.browser;
  aiSetBtn($("aig-login"), loggedIn ? `Đăng nhập lại ${d.label}` : `Đăng nhập ${d.label}`);
  $("aig-cancel").hidden = !waiting;
  $("aig-test").disabled = waiting || !loggedIn;
  $("aig-clean").disabled = waiting || !loggedIn;
  $("aig-toggle").disabled = waiting || !loggedIn;
  aiSetBtn($("aig-toggle"), d.enabled ? "Ngừng dùng Gemini" : "Dùng để tạo ảnh bìa", d.enabled ? "ui-pause" : "ui-play");
  $("aig-toggle").classList.toggle("secondary", d.enabled);
  if (d.login.state === "failed" && d.login.message) $("aig-note").textContent = d.login.message;
  else if (d.last.ok === false && d.last.message) $("aig-note").textContent = "Lần gần nhất lỗi: " + d.last.message;
  clearTimeout(aigTimer);
  if (waiting) aigTimer = setTimeout(aigLoad, 2000);
}

async function aigLoad() {
  try {
    aigRender(await aiRequest("GET", "/api/thumbnail/gemini"));
  } catch {
    $("aig-status").textContent = "Không đọc được trạng thái Gemini.";
  }
}

async function aigAct(method, url, body) {
  $("aig-note").textContent = "";
  try {
    aigRender(await aiRequest(method, url, body));
  } catch (e) {
    $("aig-note").textContent = e.message;
  }
}

$("aig-login").addEventListener("click", () => aigAct("POST", "/api/thumbnail/gemini/login"));
$("aig-cancel").addEventListener("click", () => aigAct("POST", "/api/thumbnail/gemini/login/cancel"));
$("aig-toggle").addEventListener("click", () => aigAct("PUT", "/api/thumbnail/gemini", { enabled: !aigData.enabled }));

$("aig-test").addEventListener("click", async () => {
  const btn = $("aig-test");
  const note = $("aig-note");
  btn.disabled = true;
  note.textContent = "Đang kiểm tra: mở cửa sổ ẩn và tìm ô chat Gemini (không gửi gì), có thể mất tới 1 phút...";
  try {
    const d = await aiRequest("POST", "/api/thumbnail/gemini/test");
    note.textContent = `✓ Gemini sẵn sàng: đã đăng nhập và thấy ô chat (${d.ms} ms).`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aigLoad();
  }
});

$("aig-clean").addEventListener("click", async () => {
  const btn = $("aig-clean");
  const note = $("aig-note");
  btn.disabled = true;
  note.textContent = "Đang dọn dẹp các đoạn chat cũ (chừa lại 2 đoạn gần nhất)...";
  try {
    const d = await aiRequest("POST", "/api/thumbnail/gemini/clean");
    const info = d.results && d.results.gemini ? d.results.gemini : d;
    if (info.ok === false) throw new Error(info.error || "Không dọn được đoạn chat cũ.");
    note.textContent = `✓ Đã dọn dẹp Gemini: xoá ${info.deleted || 0} đoạn chat cũ, chừa lại ${info.kept || 2} đoạn gần nhất.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aigLoad();
  }
});

aigLoad();
