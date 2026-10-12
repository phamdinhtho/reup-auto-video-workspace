// Cài đặt: AI dịch (server giữ API key, không bao giờ trả lại giá trị).
/* ----- AI dịch: server giữ API key, không bao giờ trả lại giá trị (xem backend/services/translate.py) ----- */
const AI_SOURCE = { file: "đang dùng key đã lưu ở đây", env: "đang dùng biến môi trường TRANSLATE_API_KEY (ưu tiên hơn key lưu ở đây)" };
let aiCfg = null;

function aiStatusText(d) {
  if (!d.configured) return "Chưa có key: đang dùng Claude CLI hoặc Google Translate.";
  return `Dịch bằng AI: ${AI_SOURCE[d.source] || d.source}.`;
}

function aiSyncProvider() {
  const prov = (aiCfg ? aiCfg.providers : []).find((p) => p.id === $("ai-provider").value);
  $("ai-base-l").hidden = $("ai-provider").value !== "custom";
  $("ai-model").placeholder = prov && prov.model ? `Mặc định: ${prov.model}` : "Tên model";
}

function aiRender(d) {
  aiCfg = d;
  const sel = $("ai-provider");
  if (!sel.options.length) {
    for (const p of d.providers) {
      const o = document.createElement("option");
      o.value = p.id;
      o.textContent = p.label;
      sel.appendChild(o);
    }
  }
  sel.value = d.provider;
  $("ai-model").value = d.model || "";
  $("ai-base").value = d.base || "";
  $("ai-key").value = "";
  $("ai-key").placeholder = d.has_saved_key ? "Đã lưu key (bỏ trống để giữ nguyên)" : "Dán key vào đây";
  $("ai-clear").hidden = !d.has_saved_key;
  $("ai-test").disabled = !d.configured;
  aiSyncProvider();
}

async function aiRequest(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const d = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Yêu cầu không thành công");
  return d;
}

// Banner cảnh báo ở đầu trang phản ánh ngay cấu hình mới
function aiRefreshWarning() {
  fetch("/api/translate/status").then((r) => r.json()).then((d) => showAiWarning(d.warning)).catch(() => {});
}

async function aiLoad() {
  try {
    const d = await aiRequest("GET", "/api/translate/config");
    aiRender(d);
    $("ai-note").textContent = aiStatusText(d);
  } catch {
    $("ai-note").textContent = "Không đọc được cấu hình AI.";
  }
}

async function aiSave() {
  const note = $("ai-note");
  const btn = $("ai-save");
  btn.disabled = true;
  note.textContent = "Đang lưu...";
  try {
    const d = await aiRequest("PUT", "/api/translate/config", {
      provider: $("ai-provider").value,
      api_key: $("ai-key").value.trim() || null,
      model: $("ai-model").value.trim() || null,
      base: $("ai-base").value.trim() || null,
    });
    aiRender(d);
    note.textContent = "Đã lưu. Bấm Dịch thử để kiểm tra key.";
    aiRefreshWarning();
  } catch (e) {
    note.textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

async function aiTest() {
  const note = $("ai-note");
  const btn = $("ai-test");
  btn.disabled = true;
  note.textContent = "Đang dịch thử...";
  try {
    const d = await aiRequest("POST", "/api/translate/config/test");
    note.textContent = `✓ Key dùng được. "Hello, how are you today?" → "${d.sample}"`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = !(aiCfg && aiCfg.configured);
  }
}

async function aiClear() {
  if (!confirm("Xoá API key đã lưu trên máy này?")) return;
  try {
    const d = await aiRequest("DELETE", "/api/translate/config");
    aiRender(d);
    $("ai-note").textContent = "Đã xoá key. " + aiStatusText(d);
    aiRefreshWarning();
  } catch (e) {
    $("ai-note").textContent = e.message;
  }
}

$("ai-provider").addEventListener("change", aiSyncProvider);
$("ai-save").addEventListener("click", aiSave);
$("ai-test").addEventListener("click", aiTest);
$("ai-clear").addEventListener("click", aiClear);

