/* Trang AI dịch: Annamax (annamax.ai) dịch THAY DeepSeek khi bật công tắc. Không cần đăng nhập hay trình duyệt, chỉ có công tắc
   và email tài khoản (tuỳ chọn). Server giữ cấu hình ở data/annamax.json, xem backend/services/ai/annamax.py. */

let aianData = null;

function aianSummary(d) {
  const who = d.email ? `tài khoản ${d.email}` : "ẩn danh";
  const meta = d.meta ? " Tên và mô tả video cũng do Annamax viết (lỗi thì rơi về DeepSeek)." : "";
  if (d.enabled) return `Đang dịch bằng Annamax (${who}), thay DeepSeek cho việc dịch.${meta}`;
  return "Công tắc dịch đang tắt: việc dịch dùng DeepSeek (nếu đã bật) hoặc các trình dịch bên dưới. Bật công tắc để Annamax dịch thay." + meta;
}

function aianRender(d) {
  aianData = d;
  $("aian-status").textContent = aianSummary(d);
  $("aian-status").dataset.state = d.enabled || d.meta ? "done" : "off";
  $("aian-meta").checked = !!d.meta;
  $("aian-toggle").disabled = false;
  aiSetBtn($("aian-toggle"), d.enabled ? "Ngừng dùng Annamax để dịch" : "Dùng để dịch thay DeepSeek", d.enabled ? "ui-pause" : "ui-play");
  $("aian-toggle").classList.toggle("secondary", d.enabled);
  if (document.activeElement !== $("aian-email")) $("aian-email").value = d.email || "";
  if (document.activeElement !== $("aian-words")) $("aian-words").value = d.max_words || "";
  if (d.last && d.last.ok === false && d.last.message) $("aian-note").textContent = "Lượt dịch gần nhất lỗi: " + d.last.message;
}

async function aianLoad() {
  try {
    aianRender(await aiRequest("GET", "/api/translate/annamax"));
  } catch {
    $("aian-status").textContent = "Không đọc được trạng thái Annamax.";
  }
}

async function aianAct(body) {
  $("aian-note").textContent = "";
  try {
    aianRender(await aiRequest("PUT", "/api/translate/annamax", body));
    aiRefreshWarning();    // dựng lại chuỗi ưu tiên ở đầu trang
    return true;
  } catch (e) {
    $("aian-note").textContent = e.message;
    return false;
  }
}

$("aian-toggle").addEventListener("click", () => aianAct({ enabled: !aianData.enabled }));

// Công tắc riêng cho tên và mô tả video; lỗi thì trả ô về như cũ
$("aian-meta").addEventListener("change", async (e) => {
  const box = e.target;
  box.disabled = true;
  if (!(await aianAct({ meta: box.checked }))) box.checked = !box.checked;
  box.disabled = false;
});

async function aianSaveEmail() {
  const email = $("aian-email").value.trim();
  if (await aianAct({ email })) $("aian-note").textContent = email ? "✓ Đã lưu email." : "✓ Đã xoá email: dùng ẩn danh.";
}
$("aian-save").addEventListener("click", aianSaveEmail);
$("aian-email").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); aianSaveEmail(); } });

async function aianSaveWords() {
  const n = parseInt($("aian-words").value, 10);
  if (!Number.isFinite(n)) { $("aian-note").textContent = "Nhập số từ hợp lệ."; return; }
  if (await aianAct({ max_words: n })) $("aian-note").textContent = `✓ Mỗi tin tối đa ${n} từ.`;
}
$("aian-words-save").addEventListener("click", aianSaveWords);
$("aian-words").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); aianSaveWords(); } });

$("aian-test").addEventListener("click", async () => {
  const btn = $("aian-test");
  const note = $("aian-note");
  btn.disabled = true;
  note.textContent = "Đang dịch thử một câu bằng Annamax...";
  try {
    const d = await aiRequest("POST", "/api/translate/annamax/test");
    note.textContent = `✓ ${d.model} dịch được (${d.ms} ms). "Hello, how are you today?" → "${d.sample}"`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    aianLoad();
  }
});

aianLoad();
