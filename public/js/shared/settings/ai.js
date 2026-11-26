// Cài đặt: tóm tắt AI dịch. Quản lý key và chọn model ở trang riêng ai.html (server giữ API key, không bao giờ trả lại giá trị).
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
  fetch("/api/translate/status").then((r) => r.json()).then((d) => {
    showAiWarning(d.warning);
    if (typeof aioRender === "function") aioRender(d);   // chuỗi ưu tiên ở trang ai.html
  }).catch(() => {});
}

function aiSummary(d) {
  if (d.env) return "Đang dùng biến môi trường TRANSLATE_API_KEY (ưu tiên hơn key lưu ở đây).";
  const act = (d.keys || []).find((k) => k.active);
  if (act && d.enabled === false) return `Đã tắt dịch bằng key (${act.label}); key vẫn được giữ. Bật lại ở trang AI dịch.`;
  if (act) return `Đang dịch bằng AI: ${act.label} · ${act.model || "chưa chọn model"}.`;
  if ((d.keys || []).length) return "Có key đã lưu nhưng chưa chọn key đang dùng.";
  return "Chưa có key: dịch bằng các AI đang bật trong chuỗi ở trang AI dịch (Claude, ChatGPT, DeepSeek...).";
}

async function aiLoad() {
  const note = $("ai-note");
  if (!note) return;
  try {
    note.textContent = aiSummary(await aiRequest("GET", "/api/translate/keys"));
  } catch {
    note.textContent = "Không đọc được cấu hình AI.";
  }
}
