// Quy trình theo lịch, khung chỉnh sửa: các mục sau khi dựng xong (lưu thành phẩm vào Kho). Đăng không còn ở quy trình: tầng Studio lấy thành phẩm trong Kho để đăng.

// Mục 3d. Thành phẩm
function waEditProduct(ctx) {
  const { o, add } = ctx;
  const { isOrig } = ctx.mode;
  const { render } = ctx.video;
  const saveProd = waToggle("Lưu video thành phẩm vào Kho (AutoReup / Thành phẩm)", o.save_product !== false);
  const prodHint = document.createElement("div");
  prodHint.className = "hint";
  // Viết lại tên và mô tả (chỉ chế độ giữ video gốc; chế độ dịch luôn tự viết lại): quy_trinh._rewrite_meta, cùng bộ viết và bộ nhớ đệm với bước dịch tên/mô tả
  const rewriteMeta = waToggle("Viết lại tên và mô tả bằng AI trước khi lưu thành phẩm để đăng", !!o.rewrite_meta);
  const rewriteHint = document.createElement("div");
  rewriteHint.className = "hint";
  rewriteHint.textContent = "Dùng DeepSeek nếu đã bật ở trang AI dịch (không thì dịch thường sang tiếng Việt), gợi ý kèm hashtag nếu bật mục Hashtag bên dưới. Viết lỗi thì giữ tên và mô tả gốc. Chỉ đổi chữ, video vẫn là bản gốc.";
  // Hashtag tuỳ chọn (người dùng 21/11/2026: "chuyển hashtag thành optional trong quy trình"): options.hashtags, mặc định bật như trước.
  // Tắt thì quy trình không nhờ AI gợi ý bù hashtag và thành phẩm đăng không kèm hashtag. Không vào chữ ký công đoạn: đổi không làm chạy lại bước nào
  const hashtagOpt = waToggle("Gợi ý hashtag bằng AI và gắn vào bài đăng", o.hashtags !== false);
  const hashtagHint = document.createElement("div");
  hashtagHint.className = "hint";
  hashtagHint.textContent = "Tắt thì bài đăng chỉ có tên và mô tả, quy trình bớt một lượt hỏi AI mỗi video (khi AI viết tên không trả kèm hashtag). Áp dụng cho thành phẩm lưu sau khi lưu quy trình; thành phẩm đã có giữ nguyên hashtag đã lưu.";
  const hashtagBox = document.createElement("div");
  hashtagBox.className = "wfa-sub";
  hashtagBox.append(hashtagOpt.el, hashtagHint);
  // Ảnh bìa MỚI (chỉ chế độ giữ video gốc): luôn do AI (một prompt chuẩn): bước LÀM MỚI THUMBNAIL (Gemini, dự phòng Meta AI, làm mới ảnh bìa gốc cho khác ảnh gốc, viết lại chữ trên ảnh, bỏ logo, tên kênh), không có đường làm tại máy.
  // Bộ đăng đặt ảnh này làm ảnh bìa (options.dang.anh_bia = new_cover): YouTube, TikTok, Facebook Page; Facebook cá nhân chưa tự đặt được
  const newCover = waToggle("Làm ảnh bìa mới bằng AI Gemini, dự phòng Meta AI (lấy ảnh bìa gốc, làm mới cho khác ảnh gốc, viết lại chữ) và đặt làm ảnh bìa khi đăng (YouTube, TikTok, Facebook Page)", !!o.new_cover);
  const coverHint = document.createElement("div");
  coverHint.className = "hint";
  coverHint.textContent = "Hai bước: lấy ảnh bìa gốc của video gốc, rồi nhờ AI làm mới chính ảnh bìa gốc bằng MỘT prompt chuẩn: đổi khung cắt, góc nhìn, màu sắc, hậu cảnh để thumbnail khác ảnh gốc nhưng cùng chủ đề, viết lại mọi chữ trên ảnh bằng tiếng Việt với câu chữ khác bản gốc (ảnh không có chữ thì không thêm chữ), và bỏ logo, tên kênh (khoảng 1 phút mỗi video). AI chính là Gemini; Gemini hết hạn mức hoặc lỗi thì tự chuyển sang Meta AI (nếu đã đăng nhập). Không có đường làm ảnh tại máy: không AI nào dùng được thì ảnh bìa mới không tạo được và bài dùng ảnh bìa mặc định của nền tảng. Tự đặt làm ảnh bìa khi đăng lên YouTube, TikTok và Facebook Page; Facebook cá nhân chưa tự đặt được nên bài dùng ảnh bìa mặc định của nền tảng. Không tạo hay không đặt được ảnh thì bài vẫn được đăng. Ảnh bìa ra đúng khổ khung hình của video sẽ đăng: khung gốc, hoặc khung đã cắt / đổi ở Chỉnh sửa tự động (ví dụ Reels 9:16); AI tự dựng ảnh theo khổ đó, không cắt ảnh. Ở chế độ dịch và lồng tiếng, ảnh này dùng tên tiếng Việt mới của video và THAY luôn ảnh bìa tiếng Việt bên dưới (chỉ tạo một lần).";
  // Kiểu ghép nhân vật (cover_style = "nhan_vat"): chỉ có nghĩa khi ảnh bìa mới bật. Máy cắt 2 đến 3 nhân vật khác nhau từ video, AI chỉ hài hoà và vẽ chữ (không vẽ lại mặt)
  const coverStyle = waToggle("Ghép nhân vật cắt từ video (giữ nguyên mặt và trang phục) thay vì để AI vẽ lại cả nhân vật", o.cover_style === "nhan_vat");
  const styleHint = document.createElement("div");
  styleHint.className = "hint";
  styleHint.textContent = "Máy tự tìm 2 đến 3 nhân vật khác nhau, rõ mặt, nhìn gần chính diện trong video, cắt khỏi nền và xếp cạnh nhau (khoảng 20 giây mỗi video), rồi nhờ AI sửa mép cắt, hài hoà ánh sáng, dựng nền điện ảnh và vẽ chữ nhưng giữ nguyên nhân vật. "
    + "Cần ba mô hình nhỏ ở thư mục Tools\tach-nhan-vat (cách tải ở docs/cai-dat.md). Video không có người rõ mặt (hoạt hình ít chi tiết, cảnh xa) thì ảnh bìa mới báo lỗi, không tự đổi sang kiểu AI vẽ lại.";
  // Hai nhóm tách riêng: viết lại tên/mô tả chỉ có ở chế độ giữ video gốc (chế độ dịch luôn tự viết lại), còn ảnh bìa mới (kể cả kiểu ghép nhân vật) có ở CẢ HAI chế độ (11/11/2026)
  const rewriteBox = document.createElement("div");
  rewriteBox.className = "wfa-sub";
  rewriteBox.append(rewriteMeta.el, rewriteHint);
  const coverBox = document.createElement("div");
  coverBox.className = "wfa-sub";
  coverBox.append(newCover.el, coverHint, waGate(newCover, coverStyle.el, styleHint));
  const syncProd = () => {
    prodHint.textContent = (isOrig() || render.input.checked)
      ? "Lưu bản cuối cùng (đã chỉnh sửa tự động nếu bật) thành mục mới trong Kho, nhóm AutoReup, kèm ảnh xem trước. Thành phẩm không bị quy trình nào lấy xử lý lại."
      : "Cần bật \"Dựng lại video có tiếng lồng\" ở mục Video xuất ra thì mới có video để lưu.";
    rewriteBox.hidden = !(isOrig() && saveProd.input.checked);
    hashtagBox.hidden = !(saveProd.input.checked && (!isOrig() || rewriteMeta.input.checked));   // hashtag do bước viết tên/mô tả gợi ý: chế độ dịch luôn có, giữ video gốc cần bật viết lại
    coverBox.hidden = !(saveProd.input.checked && (isOrig() || render.input.checked));      // dịch/lồng tiếng chỉ có thành phẩm (và ảnh bìa cho nó) khi dựng lại video
  };
  render.input.addEventListener("change", syncProd);
  saveProd.input.addEventListener("change", syncProd);
  rewriteMeta.input.addEventListener("change", syncProd);
  syncProd();
  // Ảnh bìa tiếng Việt: OCR chữ Trung trên ảnh bìa video gốc, dịch, vẽ lại; bộ đăng đặt làm ảnh bìa (YouTube, TikTok, Facebook Page)
  const thumbVi = waToggle("Tạo ảnh bìa tiếng Việt từ ảnh bìa video gốc", !!o.thumb_vi);
  const thumbHint = document.createElement("div");
  thumbHint.className = "hint";
  thumbHint.textContent = "Mặc định đọc chữ Trung lớn trên ảnh bìa (OCR tại máy, khoảng 15 giây mỗi video) rồi dịch và vẽ lại bằng tiếng Việt; chữ cách điệu trên nền phức tạp giữ nguyên. "
    + "Nếu Gemini đang bật ở trang AI dịch thì Gemini tạo ảnh thay OCR (khoảng 1 phút mỗi video, tốn hạn mức tạo ảnh của tài khoản, lỗi thì báo lỗi chứ không quay về OCR). "
    + "Ảnh nằm cạnh thành phẩm; tầng Studio đặt nó làm ảnh bìa khi đăng (YouTube, TikTok, Facebook Page). Ảnh bìa không có chữ để thay thì giữ ảnh gốc.";
  const secProd = add(waSection("Thành phẩm", false, () => {
    if (!saveProd.input.checked) return "Không lưu vào Kho";
    return ["Lưu vào Kho", isOrig() && rewriteMeta.input.checked ? "viết lại tên/mô tả" : "",
            !hashtagBox.hidden && !hashtagOpt.input.checked ? "không hashtag" : "",
            newCover.input.checked ? (coverStyle.input.checked ? "ảnh bìa mới (ghép nhân vật + AI)" : "ảnh bìa mới (AI)") : "",
            thumbVi.input.checked ? "ảnh bìa tiếng Việt" : ""].filter(Boolean).join(" · ");
  }));
  secProd.body.append(saveProd.el, prodHint, rewriteBox, hashtagBox, coverBox, waGate(saveProd, thumbVi.el, thumbHint));
  thumbVi.input.addEventListener("change", () => secProd.refresh());
  coverStyle.input.addEventListener("change", () => secProd.refresh());
  hashtagOpt.input.addEventListener("change", () => secProd.refresh());
  return { saveProd, thumbVi, rewriteMeta, hashtagOpt, newCover, coverStyle, syncProd, sec: secProd };
}
