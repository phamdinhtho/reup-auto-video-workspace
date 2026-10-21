// Tab Quy trình 1: bước cuối "Ảnh bìa tiếng Việt" sau khi lồng tiếng xong. Thay chữ Trung lớn trên ảnh bìa của video gốc
// bằng tiếng Việt (cùng API với nút "Ảnh bìa Việt" ở trang Kho: POST /api/library/{id}/thumb/localize), xem ảnh gốc cạnh bản mới.
const WF_THUMB_STEP = 10;     // vị trí trong #wf-steps: 0 Tải về, 1 Lời gốc, 2 Dịch, 3 Lồng tiếng, 4 Hoàn thành, 5 Ảnh bìa

// Dải công đoạn trên đầu trang đọc lại trạng thái công đoạn "Ảnh bìa" của video đang theo dõi
function wfThumbRefreshStrip() {
  wfPipe.sig = "";
  wfPipelineRefresh();
}

function wfThumbSection(id) {
  const sec = wfSection("Ảnh bìa tiếng Việt", "ui-image");
  const hint = document.createElement("div");
  hint.className = "hint";
  hint.textContent = "Bước tiếp theo sau khi lồng tiếng: đọc chữ Trung lớn trên ảnh bìa của video gốc, dịch và vẽ lại bằng tiếng Việt (khoảng 10 đến 20 giây). Ảnh gốc được giữ nguyên.";
  const pics = document.createElement("div");
  pics.className = "wf-thumbs";
  pics.hidden = true;
  const note = document.createElement("div");
  note.className = "hint";
  note.setAttribute("aria-live", "polite");
  const acts = document.createElement("div");
  acts.className = "result-actions";
  const make = document.createElement("button");
  make.type = "button";
  make.className = "btn";
  // Gemini có lúc treo hoặc ra ảnh muộn hơn thời gian app chờ: nút này mở lại cuộc trò chuyện đó và lấy ảnh nếu đã có
  const check = document.createElement("button");
  check.type = "button";
  check.className = "btn secondary";
  check.hidden = true;
  check.title = "Mở lại cuộc trò chuyện Gemini và lấy ảnh nếu đã tạo xong (dùng khi bị treo hoặc báo lỗi)";
  acts.append(make, check);
  sec.append(hint, pics, note, acts);

  const enc = encodeURIComponent(id);
  let item = null, busy = false, count = null;
  let pending = false, checking = false, hang = false;   // pending: Gemini còn lượt chưa lấy được ảnh; hang: đã chờ lâu
  const baseName = () => slugify((wf.info && wf.info.title) || "") || "anh-bia";

  // Tải ảnh về máy: đuôi file lấy theo loại ảnh server trả, không đoán
  async function downloadImage(src, name, btn) {
    btn.disabled = true;
    try {
      const res = await fetch(src);
      if (!res.ok) throw new Error();
      const blob = await res.blob();
      const ext = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp" }[blob.type] || "jpg";
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${name}.${ext}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    } catch {
      toast("Không tải được ảnh, thử lại sau");
    } finally {
      btn.disabled = false;
    }
  }
  // Sao chép ảnh vào clipboard: clipboard chỉ nhận PNG nên ảnh JPEG/WebP được đổi sang PNG bằng canvas.
  // Truyền Promise vào ClipboardItem để vẫn tính là thao tác của người dùng khi ảnh còn đang tải/đổi.
  async function copyImage(src, btn) {
    btn.disabled = true;
    try {
      const png = (async () => {
        const blob = await (await fetch(src)).blob();
        if (blob.type === "image/png") return blob;
        const bmp = await createImageBitmap(blob);
        const cv = document.createElement("canvas");
        cv.width = bmp.width;
        cv.height = bmp.height;
        cv.getContext("2d").drawImage(bmp, 0, 0);
        return new Promise((ok, no) => cv.toBlob((b) => (b ? ok(b) : no(new Error("png"))), "image/png"));
      })();
      await navigator.clipboard.write([new ClipboardItem({ "image/png": png })]);
      toast("Đã sao chép ảnh");
    } catch {
      toast("Không sao chép được ảnh, hãy dùng nút Tải xuống");
    } finally {
      btn.disabled = false;
    }
  }

  const figure = (caption, src, fileName, kind) => {
    const f = document.createElement("figure");
    f.dataset.kind = kind;
    const img = document.createElement("img");
    img.alt = caption;
    img.loading = "lazy";
    img.src = src;
    const c = document.createElement("figcaption");
    c.textContent = caption;
    const bar = document.createElement("div");
    bar.className = "result-actions wf-thumb-acts";
    const dl = document.createElement("button");
    dl.type = "button";
    dl.className = "btn secondary small";
    dl.append(iconEl("ui-download"), document.createTextNode("Tải xuống"));
    dl.addEventListener("click", () => downloadImage(src, fileName, dl));
    const cp = document.createElement("button");
    cp.type = "button";
    cp.className = "btn secondary small icon-btn";
    cp.title = "Sao chép ảnh";
    cp.setAttribute("aria-label", "Sao chép ảnh");
    cp.appendChild(iconEl("ui-copy"));
    cp.addEventListener("click", () => copyImage(src, cp));
    bar.append(dl, cp);
    f.append(c, img, bar);
    return f;
  };
  function paint() {
    const hasCover = !!(item && item.has_thumb);
    const has = !!(item && item.has_thumb_vi);
    pics.textContent = "";
    if (hasCover) pics.appendChild(figure("Ảnh gốc", `/api/library/${enc}/thumb`, `${baseName()}-goc`, "orig"));
    if (has) pics.appendChild(figure("Ảnh tiếng Việt", `/api/library/${enc}/thumb?lang=vi&t=${Date.now()}`, `${baseName()}-vi`, "vi"));
    pics.hidden = !pics.childElementCount;
    make.disabled = busy || checking || !hasCover;
    make.className = has ? "btn secondary" : "btn";           // đã có ảnh thì nút làm lại chỉ là phụ
    setBtnText(make, busy ? "Đang đọc và thay chữ..." : has ? "Làm lại ảnh bìa" : "Tạo ảnh bìa tiếng Việt");
    check.hidden = !(pending || (busy && hang));
    check.disabled = checking;
    setBtnText(check, checking ? "Đang kiểm tra..." : "Kiểm tra kết quả");
    if (busy) return;
    if (!item) wfStep(WF_THUMB_STEP, "pending", "");
    else if (!hasCover) wfStep(WF_THUMB_STEP, "pending", "Video gốc không có ảnh bìa");
    else if (has) wfStep(WF_THUMB_STEP, "done", count != null ? `Đã thay ${count} cụm chữ` : "Đã có ảnh bìa tiếng Việt");
    else wfStep(WF_THUMB_STEP, "pending", "Chưa tạo, bấm nút ở khung Ảnh bìa tiếng Việt");
  }

  make.addEventListener("click", async () => {
    if (busy || !item) return;
    busy = true;
    note.textContent = "Đang tạo ảnh bìa tiếng Việt (đọc chữ tại máy khoảng 10 đến 20 giây, nhờ Gemini khoảng 20 đến 60 giây)...";
    wfStep(WF_THUMB_STEP, "run", "Đang đọc chữ trên ảnh, dịch và vẽ lại...");
    hang = false;
    const hangTimer = setTimeout(() => { hang = true; paint(); }, 20000);   // chờ quá 20 giây thì hiện nút Kiểm tra kết quả
    paint();
    try {
      const res = await fetch(`/api/library/${enc}/thumb/localize`, { method: "POST" });
      const d = await jsonOrEmpty(res);
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không tạo được ảnh bìa tiếng Việt");
      clearTimeout(hangTimer);
      hang = pending = false;
      item.has_thumb_vi = true;
      if (d.engine === "gemini") {      // Gemini tự vẽ lại cả ảnh, không có danh sách cụm chữ
        count = null;
        note.textContent = "Gemini đã tạo ảnh bìa tiếng Việt. Xem lại rồi tải về.";
      } else {
        count = (d.phrases || []).length;
        note.textContent = `Đã thay ${count} cụm chữ` +
          (d.skipped ? `, giữ nguyên ${d.skipped} cụm chữ cách điệu hoặc trên nền phức tạp` : "") + ". Xem lại rồi tải về.";
      }
      busy = false;
      paint();
      wfThumbRefreshStrip();
    } catch (e) {
      clearTimeout(hangTimer);
      busy = hang = false;
      pending = true;
      if (checking) return paint();      // lượt này bị dừng chờ để kiểm tra kết quả: nút Kiểm tra sẽ báo kết quả
      note.textContent = e.message;
      paint();
      wfStep(WF_THUMB_STEP, "error", e.message);
    }
  });

  check.addEventListener("click", async () => {
    if (checking || !item) return;
    checking = true;
    note.textContent = "Đang mở lại cuộc trò chuyện Gemini để lấy ảnh (khoảng 10 đến 40 giây)...";
    if (!busy) wfStep(WF_THUMB_STEP, "run", "Đang kiểm tra kết quả Gemini...");
    paint();
    let found = false;
    try {
      const res = await fetch(`/api/library/${enc}/thumb/check`, { method: "POST" });
      const d = await jsonOrEmpty(res);
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không kiểm tra được kết quả");
      found = !!d.found;
      if (found) {
        item.has_thumb_vi = true;
        count = null;
        pending = false;
        note.textContent = "Đã lấy được ảnh Gemini tạo. Xem lại rồi tải về.";
      } else {
        pending = true;
        note.textContent = d.note || "Gemini chưa có ảnh, kiểm tra lại sau ít phút.";
      }
    } catch (e) {
      note.textContent = e.message;
    } finally {
      checking = false;
      paint();
      if (found) wfThumbRefreshStrip();
    }
  });

  paint();
  libraryDetail(id).then((d) => {
    item = d;
    pending = !!(d && d.thumb_pending);
    if (!d) note.textContent = "Không đọc được video trong Kho nên chưa làm được ảnh bìa.";
    paint();
  });
  return sec;
}
