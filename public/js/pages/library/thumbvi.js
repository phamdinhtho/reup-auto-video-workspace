// Trang Kho: ảnh bìa tiếng Việt. Thay chữ Trung lớn trên ảnh bìa bằng tiếng Việt (backend/services/ai/chu_anh_bia.py);
// bản mới lưu cạnh ảnh gốc, không ghi đè. Cụm chữ cách điệu trên nền phức tạp được giữ nguyên và báo số lượng.
const lt = { item: null, busy: false };
const ltDlg = $("lib-thumb");

function ltRender() {
  const i = lt.item;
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
  setBtnText($("lt-make"), has ? "Làm lại" : "Tạo ảnh bìa tiếng Việt");
}

function openThumbVi(i) {
  lt.item = i;
  $("lt-note").textContent = "";
  $("lt-list").textContent = "";
  $("lt-title").textContent = i.title || "Ảnh bìa tiếng Việt";
  ltRender();
  ltDlg.showModal();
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
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/thumb/localize`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không tạo được ảnh bìa tiếng Việt");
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
    $("lt-note").textContent = e.message;
  } finally {
    lt.busy = false;
    btn.disabled = false;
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

$("lt-make").addEventListener("click", ltMake);
$("lt-delete").addEventListener("click", ltDelete);
$("lt-close").addEventListener("click", () => ltDlg.close());
ltDlg.addEventListener("close", () => { lt.item = null; });
