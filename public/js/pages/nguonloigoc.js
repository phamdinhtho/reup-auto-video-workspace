/* Trang AI dịch, tab "Lấy lời từ video": công tắc các nguồn lấy lời gốc dùng AI (backend/phu_de/services/nguon_loi_goc.py). Tiền tố `nlg`.
   - Meta AI nghe bản nhẹ (hình đen + giọng): MẶC ĐỊNH BẬT, ĐỨNG ĐẦU các nguồn nghe (cần Meta AI đã đăng nhập), nhận cả video dài hơn 1 giờ.
   - Grok nghe âm thanh để lấy lời gốc và cảm xúc: MẶC ĐỊNH BẬT (cần Grok đã đăng nhập, nếu chưa thì công tắc vẫn lưu nhưng nguồn này được bỏ qua).
   - Qwen nghe âm thanh khi Meta AI và Grok không dùng được: MẶC ĐỊNH BẬT, công tắc RIÊNG với Grok (14/11/2026: tắt cả hai để chỉ chạy thử Meta AI).
   - Đọc chữ in trên hình bằng AI (OCR phụ đề cứng): MẶC ĐỊNH TẮT.
   - DeepSeek đọc chữ in trên hình như ngoại lệ cuối khi mọi nguồn nghe đều lỗi: MẶC ĐỊNH BẬT (cần DeepSeek đã bật và video có phụ đề cứng).
   - Lời theo mốc phụ đề in trên hình (16/11/2026): MẶC ĐỊNH BẬT; máy cắt mốc từng câu rồi OCR tại máy (`moc_ocr`, mặc định bật từ 20/11/2026) hoặc Meta AI điền chữ theo mốc. */

const NLG_CONG_TAC = ["nlg-moc", "nlg-moc-ocr", "nlg-meta", "nlg-grok", "nlg-qwen", "nlg-ocr", "nlg-ds"];

function nlgRender(d) {
  $("nlg-moc").checked = !!d.moc_phu_de;
  $("nlg-moc-ocr").checked = !!d.moc_ocr;
  $("nlg-moc-hint").textContent = !d.moc_phu_de ? "Đang tắt: video có phụ đề in trên hình cũng lấy lời bằng các nguồn nghe bên dưới."
    : "Đang bật. Mốc giờ lấy từ chính phụ đề trên hình (chính xác 0,1 giây). Video không có phụ đề cứng thì bỏ qua bước này.";
  $("nlg-moc-ocr-hint").textContent = d.moc_ocr ? "Đang bật (mặc định): máy tự đọc chữ của mọi câu, không cần AI (video 1 giờ mất chừng 1 đến 2 phút đọc chữ, sau bước cắt mốc)."
    : d.meta_nghe && d.meta_dang_nhap ? "Đang tắt: Meta AI điền chữ cho từng mốc; câu Meta ghi \"(không xác định)\", bỏ sót, hoặc cả lô Meta điền lệch mốc thì máy tự đọc chữ. Các lần chạy thật, Meta điền lệch mốc gần hết nên chậm hơn bật OCR."
    : "Đang tắt, nhưng Meta AI " + (d.meta_nghe ? "CHƯA đăng nhập" : "đang tắt") + " nên máy sẽ tự đọc chữ (OCR) cho mọi câu.";
  $("nlg-meta").checked = !!d.meta_nghe;
  $("nlg-grok").checked = !!d.grok_nghe;
  $("nlg-qwen").checked = !!d.qwen_nghe;
  $("nlg-ocr").checked = !!d.ocr_ai;
  $("nlg-ds").checked = !!d.deepseek_cuoi;
  for (const id of NLG_CONG_TAC) $(id).disabled = false;
  // Nguồn nghe kế tiếp sau Meta AI, theo công tắc đang bật.
  const sau = [d.grok_nghe && "Grok", d.qwen_nghe && "Qwen"].filter(Boolean);
  const sauText = sau.length ? sau.join(", rồi ") : "";
  $("nlg-meta-hint").textContent = !d.meta_nghe ? (sau.length ? "Đang tắt: lời gốc nghe bằng " + sauText + "." : "Đang tắt, và Grok, Qwen cũng tắt: không còn nguồn nghe bằng AI nào.")
    : d.meta_dang_nhap ? "Đang bật. Meta AI nghe trước (bản nhẹ, không giới hạn thời lượng)" + (sau.length ? "; lỗi hoặc không phản hồi thì chuyển sang " + sauText + "." : ". Grok và Qwen đang tắt nên lỗi của Meta AI sẽ hiện thẳng (chế độ chạy thử Meta AI).")
    : "Công tắc đang bật nhưng Meta AI CHƯA đăng nhập nên nguồn này đang bị bỏ qua: đăng nhập Meta AI ở khối bên dưới.";
  $("nlg-ds-hint").textContent = !d.deepseek_cuoi ? "Đang tắt: mọi nguồn nghe lỗi thì báo lỗi, không nhờ DeepSeek."
    : d.deepseek_bat ? "Đang bật. Nếu mọi nguồn nghe đều lỗi và video có phụ đề in trên hình thì DeepSeek đọc chữ đó (DeepSeek không nghe được âm thanh)."
    : "Công tắc đang bật nhưng DeepSeek CHƯA bật nên ngoại lệ này chưa có tác dụng: bật DeepSeek ở khối bên dưới.";
  const hint = $("nlg-grok-hint");
  if (d.grok_nghe && !d.grok_dang_nhap) hint.textContent = "Công tắc đang bật nhưng Grok CHƯA đăng nhập nên nguồn này đang bị bỏ qua: đăng nhập ở khối Grok bên dưới.";
  else if (d.grok_nghe) hint.textContent = "Đang bật. Video chỉ bị chia đoạn khi file âm thanh lớn hơn 150 MB.";
  else hint.textContent = "Đang tắt: Grok không được hỏi.";
  const hq = $("nlg-qwen-hint");
  if (d.qwen_nghe && !d.qwen_dang_nhap) hq.textContent = "Công tắc đang bật nhưng Qwen CHƯA đăng nhập nên nguồn này đang bị bỏ qua: đăng nhập ở khối Qwen bên dưới.";
  else if (d.qwen_nghe) hq.textContent = "Đang bật. Qwen chỉ nghe khi Meta AI và Grok không cho ra lời.";
  else if (!d.grok_nghe && d.meta_nghe) hq.textContent = "Đang tắt, và Grok cũng tắt: chỉ còn Meta AI nghe (chế độ chạy thử Meta AI).";
  else hq.textContent = "Đang tắt: Qwen không được hỏi.";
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

$("nlg-moc").addEventListener("change", () => nlgLuu("moc_phu_de", $("nlg-moc")));
$("nlg-moc-ocr").addEventListener("change", () => nlgLuu("moc_ocr", $("nlg-moc-ocr")));
$("nlg-meta").addEventListener("change", () => nlgLuu("meta_nghe", $("nlg-meta")));
$("nlg-grok").addEventListener("change", () => nlgLuu("grok_nghe", $("nlg-grok")));
$("nlg-qwen").addEventListener("change", () => nlgLuu("qwen_nghe", $("nlg-qwen")));
$("nlg-ocr").addEventListener("change", () => nlgLuu("ocr_ai", $("nlg-ocr")));
$("nlg-ds").addEventListener("change", () => nlgLuu("deepseek_cuoi", $("nlg-ds")));

nlgLoad();
