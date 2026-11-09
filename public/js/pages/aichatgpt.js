/* Trang AI dịch: ChatGPT viết tên và mô tả video THAY DeepSeek, qua cửa sổ trình duyệt đăng nhập sẵn (cùng phiên với tab Nội dung,
   server: backend/services/ai/chatgpt_web.py). Công tắc ở đây (`video_meta`) độc lập với "Dùng làm dự phòng" của tab Nội dung. */

let aicData = null;
let aicTimer = null;

function aicSummary(d) {
  if (!d.browser) return "Không tìm thấy Edge hoặc Chrome trên máy nên chưa dùng được cách này.";
  if (d.login.state === "waiting") return d.login.message;
  if (d.nghi_giay > 0) return `ChatGPT đang nghỉ vì hết lượt (còn khoảng ${Math.ceil(d.nghi_giay / 60)} phút).`;
  if (d.video_meta) return "Đang dùng ChatGPT viết tên và mô tả video, thay DeepSeek (lỗi thì rơi về DeepSeek).";
  if (d.logged_in_at) {
    let when = d.logged_in_at;
    try { when = new Date(d.logged_in_at).toLocaleString("vi-VN"); } catch { /* giữ chuỗi gốc */ }
    return `Đã đăng nhập ChatGPT lúc ${when}. Bấm Kiểm tra rồi Dùng để viết tên và mô tả.`;
  }
  return "Chưa đăng nhập ChatGPT.";
}

function aicRender(d) {
  aicData = d;
  const waiting = d.login.state === "waiting";
  const loggedIn = !!d.logged_in_at;
  $("aic-status").textContent = aicSummary(d);
  $("aic-status").dataset.state = !d.browser ? "error" : waiting ? "run" : d.video_meta ? "done" : loggedIn ? "off" : "off";
  $("aic-login").disabled = waiting || !d.browser;
  aiSetBtn($("aic-login"), loggedIn ? "Đăng nhập lại ChatGPT" : "Đăng nhập ChatGPT");
  $("aic-cancel").hidden = !waiting;
  $("aic-test").disabled = waiting || !loggedIn;
  $("aic-toggle").disabled = waiting || !loggedIn;
  aiSetBtn($("aic-toggle"), d.video_meta ? "Ngừng dùng để viết tên và mô tả video" : "Dùng để viết tên và mô tả video", d.video_meta ? "ui-pause" : "ui-play");
  $("aic-toggle").classList.toggle("secondary", d.video_meta);
  if (d.login.state === "failed" && d.login.message) $("aic-note").textContent = d.login.message;
  else if (d.last.ok === false && d.last.message) $("aic-note").textContent = "Lần gần nhất lỗi: " + d.last.message;
  clearTimeout(aicTimer);
  if (waiting) aicTimer = setTimeout(aicLoad, 2000);
}

async function aicLoad() {
  try {
    aicRender(await aiRequest("GET", "/api/translate/chatgpt"));
  } catch {
    $("aic-status").textContent = "Không đọc được trạng thái ChatGPT.";
  }
}

async function aicAct(method, url, body) {
  $("aic-note").textContent = "";
  try {
    aicRender(await aiRequest(method, url, body));
  } catch (e) {
    $("aic-note").textContent = e.message;
  }
}

$("aic-login").addEventListener("click", () => aicAct("POST", "/api/translate/chatgpt/login"));
$("aic-cancel").addEventListener("click", () => aicAct("POST", "/api/translate/chatgpt/login/cancel"));
$("aic-toggle").addEventListener("click", () => aicAct("PUT", "/api/translate/chatgpt", { enabled: !aicData.video_meta }));

$("aic-test").addEventListener("click", async () => {
  const btn = $("aic-test");
  const note = $("aic-note");
  btn.disabled = true;
  note.textContent = "Đang kiểm tra: mở cửa sổ ẩn, có thể mất tới nửa phút...";
  try {
    const d = await aiRequest("POST", "/api/translate/chatgpt/test");
    note.textContent = `✓ Kết nối tốt${d.ms ? ` (${d.ms} ms)` : ""}.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aicLoad();
  }
});

aicLoad();
