/* Trang AI dịch, tab "Lấy lời từ video": công tắc các nguồn lấy lời gốc dùng AI (backend/services/phu_de/nguon_loi_goc.py). Tiền tố `nlg`.
   - Meta AI nghe bản nhẹ (hình đen + giọng): MẶC ĐỊNH BẬT, ĐỨNG ĐẦU các nguồn nghe (cần Meta AI đã đăng nhập).
   - Grok nghe âm thanh để lấy lời gốc và cảm xúc (rồi Qwen khi Grok không dùng được): MẶC ĐỊNH BẬT (cần Grok đã đăng nhập, nếu chưa thì công tắc vẫn lưu nhưng nguồn này được bỏ qua).
   - Đọc chữ in trên hình bằng AI (OCR phụ đề cứng): MẶC ĐỊNH TẮT.
   - DeepSeek đọc chữ in trên hình như ngoại lệ cuối khi mọi nguồn nghe đều lỗi: MẶC ĐỊNH BẬT (cần DeepSeek đã bật và video có phụ đề cứng). */

function nlgRender(d) {
  $("nlg-meta").checked = !!d.meta_nghe;
  $("nlg-grok").checked = !!d.grok_nghe;
  $("nlg-ocr").checked = !!d.ocr_ai;
  $("nlg-ds").checked = !!d.deepseek_cuoi;
  for (const id of ["nlg-meta", "nlg-grok", "nlg-ocr", "nlg-ds"]) $(id).disabled = false;
  $("nlg-meta-hint").textContent = !d.meta_nghe ? "Đang tắt: lời gốc nghe bằng Grok, rồi Qwen."
    : d.meta_dang_nhap ? "Đang bật. Meta AI nghe trước (bản nhẹ, video không quá 1 giờ); lỗi hoặc không phản hồi thì chuyển sang Grok, rồi Qwen."
    : "Công tắc đang bật nhưng Meta AI CHƯA đăng nhập nên nguồn này đang bị bỏ qua: đăng nhập Meta AI ở khối bên dưới.";
  $("nlg-ds-hint").textContent = !d.deepseek_cuoi ? "Đang tắt: mọi nguồn nghe lỗi thì báo lỗi, không nhờ DeepSeek."
    : d.deepseek_bat ? "Đang bật. Nếu Meta AI, Grok, Qwen đều lỗi và video có phụ đề in trên hình thì DeepSeek đọc chữ đó (DeepSeek không nghe được âm thanh)."
    : "Công tắc đang bật nhưng DeepSeek CHƯA bật nên ngoại lệ này chưa có tác dụng: bật DeepSeek ở khối bên dưới.";
  const hint = $("nlg-grok-hint");
  if (d.grok_nghe && !d.grok_dang_nhap) hint.textContent = "Công tắc đang bật nhưng Grok CHƯA đăng nhập nên nguồn này đang bị bỏ qua: đăng nhập ở khối Grok bên dưới.";
  else if (d.grok_nghe) hint.textContent = "Đang bật. Video dài được chia đoạn khoảng 10 phút gửi lần lượt, mỗi đoạn là một đoạn chat mới trên grok.com.";
  else hint.textContent = "Đang tắt: lời gốc lấy từ Meta AI (nếu bật), nhận dạng giọng nói tại máy hoặc chữ in trên hình.";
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

$("nlg-meta").addEventListener("change", () => nlgLuu("meta_nghe", $("nlg-meta")));
$("nlg-grok").addEventListener("change", () => nlgLuu("grok_nghe", $("nlg-grok")));
$("nlg-ocr").addEventListener("change", () => nlgLuu("ocr_ai", $("nlg-ocr")));
$("nlg-ds").addEventListener("change", () => nlgLuu("deepseek_cuoi", $("nlg-ds")));

nlgLoad();
