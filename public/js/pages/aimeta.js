/* Trang AI dịch: Meta AI qua một cửa sổ trình duyệt đăng nhập sẵn (đã nối vào tab Quy trình để lấy lời gốc). Server giữ phiên đăng nhập
   trong hồ sơ trình duyệt riêng, xem backend/services/ai/meta_web.py. */

let aimData = null;
let aimTimer = null;

function aimSummary(d) {
  if (!d.browser) return "Không tìm thấy Edge hoặc Chrome trên máy nên chưa dùng được cách này.";
  if (d.login.state === "waiting") return d.login.message;
  if (d.logged_in_at) {
    let when = d.logged_in_at;
    try { when = new Date(d.logged_in_at).toLocaleString("vi-VN"); } catch { /* giữ chuỗi gốc */ }
    return `Đã đăng nhập ${d.label} lúc ${when}. Bấm Kiểm tra để xem trang có nhận file video không.`;
  }
  return `Chưa đăng nhập ${d.label}.`;
}

function aimRender(d) {
  aimData = d;
  const waiting = d.login.state === "waiting";
  const loggedIn = !!d.logged_in_at;
  $("aim-status").textContent = aimSummary(d);
  $("aim-status").dataset.state = !d.browser ? "error" : waiting ? "run" : loggedIn ? "done" : "off";
  $("aim-login").disabled = waiting || !d.browser;
  aiSetBtn($("aim-login"), loggedIn ? `Đăng nhập lại ${d.label}` : `Đăng nhập ${d.label}`);
  $("aim-cancel").hidden = !waiting;
  $("aim-test").disabled = waiting || !loggedIn;
  $("aim-clean").disabled = waiting || !loggedIn;
  if (d.login.state === "failed" && d.login.message) $("aim-note").textContent = d.login.message;
  else if (d.last.ok === false && d.last.message) $("aim-note").textContent = "Lần gần nhất lỗi: " + d.last.message;
  clearTimeout(aimTimer);
  if (waiting) aimTimer = setTimeout(aimLoad, 2000);
}

async function aimLoad() {
  try {
    aimRender(await aiRequest("GET", "/api/meta"));
  } catch {
    $("aim-status").textContent = "Không đọc được trạng thái Meta AI.";
  }
}

async function aimAct(method, url, body) {
  $("aim-note").textContent = "";
  try {
    aimRender(await aiRequest(method, url, body));
  } catch (e) {
    $("aim-note").textContent = e.message;
  }
}

$("aim-login").addEventListener("click", () => aimAct("POST", "/api/meta/login"));
$("aim-cancel").addEventListener("click", () => aimAct("POST", "/api/meta/login/cancel"));

$("aim-test").addEventListener("click", async () => {
  const btn = $("aim-test");
  const note = $("aim-note");
  btn.disabled = true;
  note.textContent = "Đang kiểm tra: mở cửa sổ ẩn và tìm ô nhập Meta AI (không gửi gì), có thể mất tới 1 phút...";
  try {
    const d = await aiRequest("POST", "/api/meta/test");
    const accepts = (d.files || []).map((f) => f.accept || "mọi loại").join("; ");
    note.textContent = `✓ Meta AI sẵn sàng (${d.ms} ms). Ô chọn file: ${d.files && d.files.length ? accepts : (d.attach ? "có nút đính kèm, chưa thấy ô chọn file" : "không thấy")}.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aimLoad();
  }
});

$("aim-clean").addEventListener("click", async () => {
  const btn = $("aim-clean");
  const note = $("aim-note");
  btn.disabled = true;
  note.textContent = "Đang dọn dẹp các đoạn chat cũ (chừa lại 2 đoạn gần nhất)...";
  try {
    const d = await aiRequest("POST", "/api/meta/clean");
    const info = d.results && d.results.meta ? d.results.meta : d;
    if (info.ok === false) throw new Error(info.error || "Không dọn được đoạn chat cũ.");
    note.textContent = `✓ Đã dọn dẹp Meta AI: xoá ${info.deleted || 0} đoạn chat cũ, chừa lại ${info.kept || 2} đoạn gần nhất.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aimLoad();
  }
});

aimLoad();
