// Tab Quy trình: bước kiểm tra kết nối BẮT BUỘC trước khi chạy. ChatGPT, Gemini, Meta AI phải đăng nhập và kiểm tra thành công (tích
// xanh) thì quy trình mới bắt đầu; thiếu một cái thì dừng và nói rõ cái nào, vì sao. DeepSeek (09/11/2026: chỉ còn đọc chữ trên ảnh,
// một tính năng TUỲ VIDEO chứ không phải mọi video đều cần) là TUỲ CHỌN: kiểm tra và hiện trạng thái như các cái khác nhưng lỗi không
// chặn quy trình chạy (`optional: true`). Kiểm tra từng cái một (mỗi cái mở một cửa sổ trình duyệt riêng, máy yếu không nên mở cùng lúc).
const WF_PF_TOOLS = [
  { id: "chatgpt", name: "ChatGPT", use: "dịch, viết tên/mô tả và nội dung", status: "/api/translate/chatgpt", test: "/api/translate/chatgpt/check" },
  { id: "gemini", name: "Gemini", use: "tạo ảnh bìa tiếng Việt", status: "/api/thumbnail/gemini", test: "/api/thumbnail/gemini/test" },
  { id: "meta", name: "Meta AI", use: "lấy lời gốc từ video", status: "/api/meta", test: "/api/meta/test" },
  { id: "deepseek", name: "DeepSeek", use: "đọc chữ trên ảnh (phụ đề cứng)", status: "/api/translate/web", test: "/api/translate/web/check", optional: true },
];
const WF_PF_TIMEOUT_MS = 60000;          // hạn chờ cứng cho mỗi lần kiểm tra
const WF_PF_FRESH_MS = 10 * 60 * 1000;     // vừa kiểm tra xong thì chạy hàng đợi các video kế tiếp không kiểm tra lại

function wfPfRow(tool) {
  return $("wf-preflight").querySelector(`[data-tool="${tool.id}"]`);
}

// Trạng thái hiện bằng màu của biểu tượng; chi tiết nằm ở tooltip, lỗi thì hộp thoại (wfPreflight) nói rõ
function wfPfSet(tool, state, text) {
  const li = wfPfRow(tool);
  li.dataset.state = state;
  li.title = text ? `${tool.name}: ${text}` : tool.name;
  li.setAttribute("aria-label", li.title);
}

async function wfPfCheck(tool) {
  wfPfSet(tool, "run", "Đang kiểm tra kết nối...");
  let st;
  try {
    const res = await fetch(tool.status);
    st = await res.json();
    if (!res.ok) throw new Error();
  } catch {
    throw new Error("Không đọc được trạng thái");
  }
  if (!st.browser) throw new Error("Không tìm thấy Edge hoặc Chrome trên máy");
  if (!st.logged_in_at) throw new Error("Chưa đăng nhập, vào trang AI dịch để đăng nhập");
  // Phiên trình duyệt cũ có thể đã đứt (server tự đóng nó khi lỗi), nên lần đầu hỏng thì thử lại một lần trước khi báo lỗi
  let last = "Kiểm tra kết nối thất bại";
  for (let attempt = 0; attempt < 2; attempt++) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), WF_PF_TIMEOUT_MS);
    let res;
    try {
      res = await fetch(tool.test, { method: "POST", signal: ctl.signal });
    } catch {
      throw new Error(`Không phản hồi sau ${WF_PF_TIMEOUT_MS / 1000} giây`);
    } finally {
      clearTimeout(timer);
    }
    const d = await jsonOrEmpty(res);
    if (res.ok && d.ok !== false) return d;
    last = typeof d.detail === "string" ? d.detail : last;
    if (attempt === 0) wfPfSet(tool, "run", "Thử lại lần 2...");
  }
  throw new Error(last);
}

// Trả về khi mọi công cụ BẮT BUỘC đều xanh (công cụ `optional` chỉ hiện trạng thái, không chặn); ném Error (có cờ preflight) nếu có
// cái bắt buộc lỗi hoặc người dùng huỷ
async function wfPreflight(isCancelled) {
  const box = $("wf-preflight");
  if (wf.pfAt && Date.now() - wf.pfAt < WF_PF_FRESH_MS) return;
  box.hidden = false;
  for (const t of WF_PF_TOOLS) wfPfSet(t, "pending", t.use);
  const failed = [];
  for (const t of WF_PF_TOOLS) {
    if (isCancelled()) throw Object.assign(new Error("Đã huỷ"), { preflight: true });
    try {
      const d = await wfPfCheck(t);
      wfPfSet(t, "done", `Kết nối tốt${d.ms ? ` · ${d.ms} ms` : ""} · ${t.use}`);
    } catch (e) {
      wfPfSet(t, "error", t.optional ? `${e.message} (tuỳ chọn, không chặn chạy)` : e.message);
      if (!t.optional) failed.push(`${t.name} (${e.message})`);
    }
  }
  if (failed.length) {
    wf.pfAt = 0;
    const goAi = await confirmDialog(failed.join("\n"), { title: "Chưa kết nối đủ công cụ AI", ok: "Mở trang AI dịch", cancel: "Đóng", danger: true });
    if (goAi) window.location.href = "ai.html";
    throw Object.assign(new Error(`Chưa kết nối đủ công cụ AI: ${failed.join("; ")}. Sửa ở trang AI dịch rồi chạy lại.`), { preflight: true });
  }
  wf.pfAt = Date.now();
}
