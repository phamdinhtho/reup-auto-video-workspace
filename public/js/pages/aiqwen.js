/* Trang AI dịch: Qwen (chat.qwen.ai) thay Grok khi Grok báo hết lượt. Server giữ phiên đăng nhập trong hồ sơ trình duyệt riêng, xem backend/ai/services/qwen_web.py. */

let aiqData = null;
let aiqTimer = null;

function aiqSummary(d) {
  if (!d.browser) return "Không tìm thấy Edge hoặc Chrome trên máy nên chưa dùng được cách này.";
  if (d.login.state === "waiting") return d.login.message;
  if (d.het_luot_con > 0) {
    const phut = Math.max(1, Math.round(d.het_luot_con / 60));
    return `${d.label} đã hết lượt, đang nghỉ thêm khoảng ${phut} phút.`;
  }
  if (d.tai_len_hong_con > 0) {    // lần tải file lên gần nhất bị Qwen từ chối ("Upload failed"): nghe âm thanh và đọc chữ bỏ qua Qwen một lúc, dịch chữ vẫn dùng
    const phut = Math.max(1, Math.round(d.tai_len_hong_con / 60));
    return `${d.label} vừa từ chối file tải lên (“${d.tai_len_hong_loi || "Upload failed"}”), đang nghỉ gửi file thêm khoảng ${phut} phút. Dịch chữ bằng ${d.label} vẫn dùng được.`;
  }
  if (d.logged_in_at) {
    let when = d.logged_in_at;
    try { when = new Date(d.logged_in_at).toLocaleString("vi-VN"); } catch { /* giữ chuỗi gốc */ }
    return `Đã đăng nhập ${d.label} lúc ${when}. Sẽ nghe âm thanh và đọc chữ thay Grok khi Grok hết lượt.`;
  }
  return `Chưa đăng nhập ${d.label}: khi Grok hết lượt thì quy trình không có nơi thay.`;
}

function aiqRender(d) {
  aiqData = d;
  const waiting = d.login.state === "waiting";
  const loggedIn = !!d.logged_in_at;
  $("aiq-status").textContent = aiqSummary(d);
  $("aiq-status").dataset.state = !d.browser ? "error" : waiting ? "run" : (d.het_luot_con > 0 || d.tai_len_hong_con > 0) ? "error" : loggedIn ? "done" : "off";
  $("aiq-tai-len").hidden = !(d.tai_len_hong_con > 0);
  $("aiq-login").disabled = waiting || !d.browser;
  aiSetBtn($("aiq-login"), loggedIn ? `Đăng nhập lại ${d.label}` : `Đăng nhập ${d.label}`);
  $("aiq-cancel").hidden = !waiting;
  $("aiq-test").disabled = waiting || !loggedIn;
  if (d.login.state === "failed" && d.login.message) $("aiq-note").textContent = d.login.message;
  else if (d.last.ok === false && d.last.message) $("aiq-note").textContent = "Lần gần nhất lỗi: " + d.last.message;
  clearTimeout(aiqTimer);
  if (waiting) aiqTimer = setTimeout(aiqLoad, 2000);
}

async function aiqLoad() {
  try {
    aiqRender(await aiRequest("GET", "/api/qwen"));
  } catch {
    $("aiq-status").textContent = "Không đọc được trạng thái Qwen.";
  }
}

async function aiqAct(method, url, body) {
  $("aiq-note").textContent = "";
  try {
    aiqRender(await aiRequest(method, url, body));
  } catch (e) {
    $("aiq-note").textContent = e.message;
  }
}

$("aiq-login").addEventListener("click", () => aiqAct("POST", "/api/qwen/login"));
$("aiq-cancel").addEventListener("click", () => aiqAct("POST", "/api/qwen/login/cancel"));
$("aiq-tai-len").addEventListener("click", () => aiqAct("POST", "/api/qwen/tai-len/bo"));

$("aiq-test").addEventListener("click", async () => {
  const btn = $("aiq-test");
  const note = $("aiq-note");
  btn.disabled = true;
  note.textContent = "Đang kiểm tra: mở cửa sổ ẩn và tìm ô nhập Qwen (không gửi gì), có thể mất tới 1 phút...";
  try {
    const d = await aiRequest("POST", "/api/qwen/test");
    const accepts = (d.files || []).map((f) => f.accept || "mọi loại").join("; ");
    note.textContent = `✓ Qwen sẵn sàng (${d.ms} ms). Ô chọn file: ${d.files && d.files.length ? accepts : "không thấy"}.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aiqLoad();
  }
});

aiqLoad();
