/* Trang AI dịch: ChatGPT làm MỌI việc văn bản thay DeepSeek (dịch lời thoại, viết tên/mô tả, hashtag, rút gọn dòng, đoán ngôn ngữ,
   chỉnh bài đăng) — 09/11/2026, theo yêu cầu người dùng: DeepSeek chỉ còn trích xuất/hiệu đính sub gốc (xem aiweb.js). Qua cửa sổ trình
   duyệt đăng nhập sẵn, cùng phiên với ChatGPT ở tab Nội dung (server: backend/ai/services/chatgpt_web.py). Công tắc ở đây (`van_ban`)
   độc lập với "Dùng làm dự phòng" của tab Nội dung: bật một cái không tự bật cái kia. Cũng xuất hiện ở chuỗi "Đang dịch bằng" đầu trang
   (aioRow trong aiorder.js) vì ChatGPT giờ là một trình dịch trong chuỗi đó. */

let aicData = null;
let aicTimer = null;

function aicSummary(d) {
  if (!d.browser) return "Không tìm thấy Edge hoặc Chrome trên máy nên chưa dùng được cách này.";
  if (d.login.state === "waiting") return d.login.message;
  if (d.xac_minh) return "Cloudflare đang đòi xác minh \"bạn là con người\": bấm nút Đăng nhập lại ChatGPT (biểu tượng liên kết bên phải), tick ô xác minh trong cửa sổ vừa mở rồi đóng cửa sổ. Trong lúc chờ, việc dịch chuyển sang AI kế tiếp.";
  if (d.nghi_giay > 0) return `ChatGPT đang nghỉ vì hết lượt (còn khoảng ${Math.ceil(d.nghi_giay / 60)} phút).`;
  if (d.van_ban) return "Đang dùng ChatGPT để dịch và viết nội dung (đứng sau Claude trong chuỗi AI dịch; lượt nào lỗi thì AI kế tiếp làm).";
  if (d.logged_in_at) {
    let when = d.logged_in_at;
    try { when = new Date(d.logged_in_at).toLocaleString("vi-VN"); } catch { /* giữ chuỗi gốc */ }
    return `Đã đăng nhập ChatGPT lúc ${when}. Bấm Kiểm tra rồi Dùng để dịch và viết nội dung.`;
  }
  return "Chưa đăng nhập ChatGPT.";
}

function aicRender(d) {
  aicData = d;
  const waiting = d.login.state === "waiting";
  const loggedIn = !!d.logged_in_at;
  $("aic-status").textContent = aicSummary(d);
  $("aic-status").dataset.state = !d.browser || (d.xac_minh && !waiting) ? "error" : waiting ? "run" : d.van_ban ? "done" : "off";
  $("aic-login").disabled = waiting || !d.browser;
  aiSetBtn($("aic-login"), loggedIn ? "Đăng nhập lại ChatGPT" : "Đăng nhập ChatGPT");
  $("aic-cancel").hidden = !waiting;
  $("aic-test").disabled = waiting || !loggedIn;
  $("aic-clean").disabled = waiting || !loggedIn;
  $("aic-toggle").disabled = waiting || !loggedIn;
  aiSetBtn($("aic-toggle"), d.van_ban ? "Ngừng dùng để dịch và viết nội dung" : "Dùng để dịch và viết nội dung", d.van_ban ? "ui-pause" : "ui-play");
  $("aic-toggle").classList.toggle("secondary", d.van_ban);
  if (d.login.state === "failed" && d.login.message) $("aic-note").textContent = d.login.message;
  else if (d.last.ok === false && d.last.message) $("aic-note").textContent = "Lần dùng gần nhất lỗi: " + d.last.message;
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
    aiRefreshWarning();   // công tắc này nằm trong chuỗi "Đang dịch bằng": dựng lại cả chuỗi
  } catch (e) {
    $("aic-note").textContent = e.message;
  }
}

$("aic-login").addEventListener("click", () => aicAct("POST", "/api/translate/chatgpt/login"));
$("aic-cancel").addEventListener("click", () => aicAct("POST", "/api/translate/chatgpt/login/cancel"));
$("aic-toggle").addEventListener("click", () => aicAct("PUT", "/api/translate/chatgpt", { enabled: !aicData.van_ban }));

$("aic-test").addEventListener("click", async () => {
  const btn = $("aic-test");
  const note = $("aic-note");
  btn.disabled = true;
  note.textContent = "Đang kiểm tra: mở cửa sổ ẩn và dịch thử một câu, có thể mất tới 1 phút...";
  try {
    const d = await aiRequest("POST", "/api/translate/chatgpt/test");
    note.textContent = `✓ ${d.model} dịch được (${d.ms} ms). "Hello, how are you today?" → "${d.sample}"`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aicLoad();
  }
});

$("aic-clean").addEventListener("click", async () => {
  const btn = $("aic-clean");
  const note = $("aic-note");
  btn.disabled = true;
  note.textContent = "Đang dọn các đoạn chat cũ của ChatGPT (chừa lại 2 đoạn gần nhất)...";
  try {
    const d = await aiRequest("POST", "/api/translate/chatgpt/clean");
    const info = d.results && d.results.chatgpt ? d.results.chatgpt : d;
    if (info.ok === false) throw new Error(info.error || "Không dọn được đoạn chat cũ.");
    const giu = info.protected ? `, giữ thêm ${info.protected} đoạn đang dùng (dịch / Page)` : "";
    note.textContent = `✓ Đã dọn ChatGPT: xoá ${info.deleted || 0} đoạn chat cũ, chừa lại 2 đoạn gần nhất${giu}.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aicLoad();
  }
});

aicLoad();
