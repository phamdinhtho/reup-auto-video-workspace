// Trang Kho: ảnh bìa tiếng Việt. Thay chữ Trung lớn trên ảnh bìa bằng tiếng Việt (backend/services/ai/chu_anh_bia.py);
// bản mới lưu cạnh ảnh gốc, không ghi đè. Cụm chữ cách điệu trên nền phức tạp được giữ nguyên và báo số lượng.
// pending: Gemini còn lượt chưa lấy được ảnh; hang: đang chờ quá lâu (hiện nút Kiểm tra kết quả để dừng chờ và lấy ảnh)
const lt = { item: null, busy: false, checking: false, pending: false, hang: false };
const ltDlg = $("lib-thumb");

function ltRender() {
  const i = lt.item;
  $("lt-check").hidden = !(lt.pending || (lt.busy && lt.hang));
  $("lt-check").disabled = lt.checking;
  $("lt-make").disabled = lt.busy || lt.checking;
  $("lt-new").disabled = lt.busy || lt.checking;
  $("lt-new-nv").disabled = lt.busy || lt.checking;
  setBtnText($("lt-check"), lt.checking ? "Đang kiểm tra..." : "Kiểm tra kết quả");
  $("lt-orig").src = `/api/library/${i.id}/thumb`;
  const has = !!i.has_thumb_vi;
  const vi = $("lt-vi");
  vi.hidden = !has;
  $("lt-empty").hidden = has;
  if (has) vi.src = `/api/library/${i.id}/thumb?lang=vi&t=${Date.now()}`;
  else vi.removeAttribute("src");
  const dl = $("lt-download");
  dl.hidden = !has;
  if (has) {
    dl.href = `/api/library/${i.id}/thumb?lang=vi`;
    dl.setAttribute("download", `${slugify(i.title || "") || "anh-bia"}-vi.jpg`);
  }
  $("lt-delete").hidden = !has;
  setBtnText($("lt-make"), has ? "Làm lại bản tiếng Việt" : "Tạo ảnh bìa tiếng Việt");
}

function openThumbVi(i) {
  lt.item = i;
  lt.pending = lt.hang = false;
  $("lt-note").textContent = "";
  $("lt-list").textContent = "";
  $("lt-title").textContent = i.title || "Ảnh bìa tiếng Việt";
  ltRender();
  ltDlg.showModal();
  // danh sách Kho không mang cờ này, chỉ chi tiết của mục có
  libraryDetail(i.id).then((d) => {
    if (lt.item === i && d) {
      lt.pending = !!d.thumb_pending;
      ltRender();
    }
  });
}

async function ltMake() {
  const i = lt.item;
  if (!i || lt.busy) return;
  const btn = $("lt-make");
  lt.busy = true;
  btn.disabled = true;
  setBtnText(btn, "Đang đọc và thay chữ...");
  $("lt-note").textContent = "Đang tạo ảnh bìa tiếng Việt (đọc chữ tại máy khoảng 10 đến 20 giây, nhờ Gemini khoảng 20 đến 60 giây)...";
  $("lt-list").textContent = "";
  lt.hang = false;
  const hangTimer = setTimeout(() => { lt.hang = true; ltRender(); }, 20000);   // chờ quá 20 giây thì hiện nút Kiểm tra kết quả
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/thumb/localize`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không tạo được ảnh bìa tiếng Việt");
    lt.pending = false;
    i.has_thumb_vi = true;
    for (const p of d.phrases || []) {
      const li = document.createElement("li");
      li.textContent = `${p.zh} → ${p.vi}`;
      $("lt-list").appendChild(li);
    }
    $("lt-note").textContent = d.engine === "gemini"
      ? "Gemini đã tạo ảnh bìa tiếng Việt. Xem lại rồi tải về."
      : `Đã thay ${(d.phrases || []).length} cụm chữ` +
        (d.skipped ? `, giữ nguyên ${d.skipped} cụm chữ cách điệu hoặc trên nền phức tạp` : "") +
        ". Xem lại rồi tải về.";
    loadLibrary();
  } catch (e) {
    lt.pending = true;
    if (!lt.checking) $("lt-note").textContent = e.message;   // đang kiểm tra kết quả thì lượt này chỉ bị dừng chờ, nút Kiểm tra sẽ báo
  } finally {
    clearTimeout(hangTimer);
    lt.busy = lt.hang = false;
    btn.disabled = false;
    ltRender();
  }
}

// Ảnh bìa MỚI: luôn do AI (Gemini, dự phòng Meta AI) làm mới ảnh bìa gốc cho khác ảnh gốc và viết lại chữ trên ảnh. Cùng bước với quy trình giữ video gốc.
// kieu = "nhan_vat": tự cắt nhân vật từ video rồi ghép, AI chỉ hài hoà và vẽ chữ (không vẽ lại mặt); không có thì AI làm mới ảnh bìa gốc
async function ltNew(kieu) {
  const i = lt.item;
  if (!i || lt.busy) return;
  const btn = $(kieu ? "lt-new-nv" : "lt-new");
  lt.busy = true;
  ltRender();
  setBtnText(btn, "Đang tạo ảnh bìa mới...");
  $("lt-list").textContent = "";
  $("lt-note").textContent = kieu ? "Đang tìm và cắt nhân vật từ video (khoảng 20 giây), rồi nhờ AI hài hoà ảnh (khoảng 20 đến 60 giây)..." : "Đang nhờ AI làm mới ảnh bìa gốc (khoảng 20 đến 60 giây)...";
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/thumb/new`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(kieu ? { kieu } : {}),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không tạo được ảnh bìa mới");
    i.has_thumb_vi = true;
    const ten = d.nguon === "meta" ? "Meta AI" : "Gemini";
    $("lt-note").textContent = `Đã tạo ảnh bìa mới: ${d.nen === "ghep" ? `${ten} đã hài hoà ảnh ghép ${d.so_nhan_vat} nhân vật cắt từ video` : d.ai ? `${ten} đã làm mới từ ${d.nen === "anh_goc" ? "ảnh bìa gốc" : "khung hình của video"}` : `khung hình ở giây ${d.giay}`}` +
      (typeof d.khac === "number" ? `, khác ảnh gốc ${Math.round(d.khac * 100)}%` : "") + "." + (d.note ? ` Lưu ý: ${d.note}.` : "") + " Xem lại rồi tải về.";
    loadLibrary();
  } catch (e) {
    $("lt-note").textContent = e.message;
  } finally {
    lt.busy = false;
    setBtnText(btn, kieu ? "Ghép nhân vật từ video + AI" : "Tạo ảnh bìa mới bằng AI (khác ảnh gốc + chữ mới)");
    ltRender();
  }
}

async function ltCheck() {
  const i = lt.item;
  if (!i || lt.checking) return;
  lt.checking = true;
  $("lt-note").textContent = "Đang mở lại cuộc trò chuyện Gemini để lấy ảnh (khoảng 10 đến 40 giây)...";
  ltRender();
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/thumb/check`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không kiểm tra được kết quả");
    if (d.found) {
      lt.pending = false;
      i.has_thumb_vi = true;
      $("lt-note").textContent = "Đã lấy được ảnh Gemini tạo. Xem lại rồi tải về.";
      loadLibrary();
    } else {
      lt.pending = true;
      $("lt-note").textContent = d.note || "Gemini chưa có ảnh, kiểm tra lại sau ít phút.";
    }
  } catch (e) {
    $("lt-note").textContent = e.message;
  } finally {
    lt.checking = false;
    ltRender();
  }
}

async function ltDelete() {
  const i = lt.item;
  if (!i || lt.busy) return;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/thumb/vi`, { method: "DELETE" });
    if (!res.ok) throw new Error();
    i.has_thumb_vi = false;
    $("lt-list").textContent = "";
    $("lt-note").textContent = "Đã xoá bản tiếng Việt (ảnh gốc vẫn còn).";
    ltRender();
    loadLibrary();
  } catch {
    $("lt-note").textContent = "Không xoá được, thử lại sau.";
  }
}

$("lt-new").addEventListener("click", () => ltNew());
$("lt-new-nv").addEventListener("click", () => ltNew("nhan_vat"));
$("lt-make").addEventListener("click", ltMake);
$("lt-check").addEventListener("click", ltCheck);
$("lt-delete").addEventListener("click", ltDelete);
$("lt-close").addEventListener("click", () => ltDlg.close());
ltDlg.addEventListener("close", () => { lt.item = null; });
