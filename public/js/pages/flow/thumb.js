// Tab Quy trình 1: bước cuối "Ảnh bìa tiếng Việt" sau khi lồng tiếng xong. Thay chữ Trung lớn trên ảnh bìa của video gốc
// bằng tiếng Việt (cùng API với nút "Ảnh bìa Việt" ở trang Kho: POST /api/library/{id}/thumb/localize), xem ảnh gốc cạnh bản mới.
const WF_THUMB_STEP = 5;     // vị trí trong #wf-steps: 0 Tải về, 1 Lời gốc, 2 Dịch, 3 Lồng tiếng, 4 Hoàn thành, 5 Ảnh bìa

// Dải công đoạn trên đầu trang đọc lại trạng thái công đoạn "Ảnh bìa" của video đang theo dõi
function wfThumbRefreshStrip() {
  wfPipe.sig = "";
  wfPipelineRefresh();
}

function wfThumbSection(id) {
  const sec = wfSection("Ảnh bìa tiếng Việt");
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
  const dl = document.createElement("a");
  dl.className = "btn secondary small";
  dl.textContent = "Tải ảnh bìa";
  dl.hidden = true;
  acts.append(make, dl);
  sec.append(hint, pics, note, acts);

  const enc = encodeURIComponent(id);
  let item = null, busy = false, count = null;

  const figure = (caption, src) => {
    const f = document.createElement("figure");
    const img = document.createElement("img");
    img.alt = caption;
    img.loading = "lazy";
    img.src = src;
    const c = document.createElement("figcaption");
    c.textContent = caption;
    f.append(img, c);
    return f;
  };
  function paint() {
    const hasCover = !!(item && item.has_thumb);
    const has = !!(item && item.has_thumb_vi);
    pics.textContent = "";
    if (hasCover) pics.appendChild(figure("Ảnh gốc", `/api/library/${enc}/thumb`));
    if (has) pics.appendChild(figure("Ảnh tiếng Việt", `/api/library/${enc}/thumb?lang=vi&t=${Date.now()}`));
    pics.hidden = !pics.childElementCount;
    make.disabled = busy || !hasCover;
    setBtnText(make, busy ? "Đang đọc và thay chữ..." : has ? "Làm lại ảnh bìa" : "Tạo ảnh bìa tiếng Việt");
    dl.hidden = !has;
    if (has) {
      dl.href = `/api/library/${enc}/thumb?lang=vi`;
      dl.setAttribute("download", `${slugify((wf.info && wf.info.title) || "") || "anh-bia"}-vi.jpg`);
    }
    if (busy) return;
    if (!item) wfStep(WF_THUMB_STEP, "pending", "");
    else if (!hasCover) wfStep(WF_THUMB_STEP, "pending", "Video gốc không có ảnh bìa");
    else if (has) wfStep(WF_THUMB_STEP, "done", count != null ? `Đã thay ${count} cụm chữ` : "Đã có ảnh bìa tiếng Việt");
    else wfStep(WF_THUMB_STEP, "pending", "Chưa tạo, bấm nút ở khung Ảnh bìa tiếng Việt");
  }

  make.addEventListener("click", async () => {
    if (busy || !item) return;
    busy = true;
    note.textContent = "Đang đọc chữ trên ảnh, dịch và vẽ lại (khoảng 10 đến 20 giây)...";
    wfStep(WF_THUMB_STEP, "run", "Đang đọc chữ trên ảnh, dịch và vẽ lại...");
    paint();
    try {
      const res = await fetch(`/api/library/${enc}/thumb/localize`, { method: "POST" });
      const d = await jsonOrEmpty(res);
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không tạo được ảnh bìa tiếng Việt");
      item.has_thumb_vi = true;
      count = (d.phrases || []).length;
      note.textContent = `Đã thay ${count} cụm chữ` +
        (d.skipped ? `, giữ nguyên ${d.skipped} cụm chữ cách điệu hoặc trên nền phức tạp` : "") + ". Xem lại rồi tải về.";
      busy = false;
      paint();
      wfThumbRefreshStrip();
    } catch (e) {
      busy = false;
      note.textContent = e.message;
      paint();
      wfStep(WF_THUMB_STEP, "error", e.message);
    }
  });

  paint();
  libraryDetail(id).then((d) => {
    item = d;
    if (!d) note.textContent = "Không đọc được video trong Kho nên chưa làm được ảnh bìa.";
    paint();
  });
  return sec;
}
