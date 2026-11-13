/* Trang AI dịch, tab "Lấy lời từ video": công tắc các nguồn lấy lời gốc dùng AI (backend/services/phu_de/nguon_loi_goc.py). Tiền tố `nlg`.
   - Grok nghe âm thanh để lấy lời gốc và cảm xúc: MẶC ĐỊNH BẬT (cần Grok đã đăng nhập, nếu chưa thì công tắc vẫn lưu nhưng nguồn này được bỏ qua).
   - Đọc chữ in trên hình bằng AI (OCR phụ đề cứng): MẶC ĐỊNH TẮT. */

function nlgRender(d) {
  $("nlg-grok").checked = !!d.grok_nghe;
  $("nlg-ocr").checked = !!d.ocr_ai;
  $("nlg-grok").disabled = false;
  $("nlg-ocr").disabled = false;
  const hint = $("nlg-grok-hint");
  if (d.grok_nghe && !d.grok_dang_nhap) hint.textContent = "Công tắc đang bật nhưng Grok CHƯA đăng nhập nên nguồn này đang bị bỏ qua: đăng nhập ở khối Grok bên dưới.";
  else if (d.grok_nghe) hint.textContent = "Đang bật. Video dài được chia đoạn khoảng 10 phút gửi lần lượt, mỗi đoạn là một đoạn chat mới trên grok.com.";
  else hint.textContent = "Đang tắt: lời gốc lấy từ các nguồn sau (nhận dạng giọng nói tại máy, Meta AI).";
}

async function nlgLoad() {
  try {
    nlgRender(await aiRequest("GET", "/api/loi-goc/nguon"));
  } catch {
    $("nlg-note").textContent = "Không đọc được cấu hình nguồn lấy lời gốc.";
  }
}

async function nlgLuu(khoa, checkbox) {
  const note = $("nlg-note");
  note.textContent = "";
  checkbox.disabled = true;
  try {
    nlgRender(await aiRequest("PUT", "/api/loi-goc/nguon", { [khoa]: checkbox.checked }));
    note.textContent = "✓ Đã lưu.";
  } catch (e) {
    note.textContent = "✗ " + e.message;
    checkbox.checked = !checkbox.checked;                      // lưu không được thì trả công tắc về như cũ
    checkbox.disabled = false;
  }
}

$("nlg-grok").addEventListener("change", () => nlgLuu("grok_nghe", $("nlg-grok")));
$("nlg-ocr").addEventListener("change", () => nlgLuu("ocr_ai", $("nlg-ocr")));

nlgLoad();
