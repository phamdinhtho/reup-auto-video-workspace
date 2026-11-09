// Chuyển một video vào quy trình theo lịch (GET/POST/DELETE /api/library/{id}/workflow). Dùng cho video tải lẻ mà nguồn của quy trình
// ("Nền tảng" hoặc "Nền tảng/Kênh") không lấy được. Video đã có quy trình thì máy chủ trả 409 kèm lời cảnh báo, chỉ chuyển khi người dùng đồng ý (force).

// Video gốc còn file, chưa loại bỏ, không đang xử lý. Máy chủ kiểm lại từng điều kiện.
function canAssignWorkflow(i) {
  return !isProduct(i) && !i.excluded && !i.missing && flowState(i) !== "running";
}

// Mô tả ngắn quy trình hiện có của video (cùng ý với lời cảnh báo của máy chủ, chỉ để hiện trước khi chọn).
function wfHienCoText(cur) {
  if (!cur) return "";
  const ten = cur.name ? `«${cur.name}»` : "";
  if (cur.reason === "assigned") return `Đã gán vào quy trình ${ten}.`;
  if (cur.reason === "flow") return ten ? `Đã được quy trình ${ten} xử lý.` : "Đã được xử lý bằng tay ở tab Quy trình.";
  return `Nằm trong nguồn của quy trình ${ten}, quy trình này sẽ tự lấy video.`;
}

// Hộp chọn quy trình. Trả Promise<{id} | {unassign: true} | null> (null = huỷ).
function pickWorkflowDialog(i, info) {
  return new Promise((resolve) => {
    const dlg = document.createElement("dialog");
    dlg.className = "confirm-dlg";
    dlg.setAttribute("aria-labelledby", "wfpick-t");
    const inner = document.createElement("div");
    inner.className = "dlg-inner cf-inner";
    const h = document.createElement("h3");
    h.id = "wfpick-t";
    h.textContent = "Chuyển vào quy trình";
    inner.appendChild(h);
    const addText = (text) => {
      const p = document.createElement("p");
      p.className = "cf-text";
      p.textContent = text;
      inner.appendChild(p);
    };
    addText(`Video: "${i.title || "(Không có tiêu đề)"}"`);
    addText("Quy trình được chọn sẽ lấy video này ở lần chạy tới, dù kênh của nó không nằm trong nguồn nào. Các quy trình khác không lấy nó nữa.");
    if (info.current) addText(`Hiện tại: ${wfHienCoText(info.current)}`);
    const lab = document.createElement("label");
    lab.className = "cf-field";
    lab.textContent = "Quy trình ";
    const sel = document.createElement("select");
    sel.setAttribute("aria-label", "Quy trình");
    for (const w of info.workflows) {
      const o = document.createElement("option");
      o.value = w.id;
      o.textContent = (w.name || "(Chưa đặt tên)") + (w.mode === "original" ? " · giữ video gốc" : "") + (info.current && info.current.id === w.id ? " (hiện tại)" : "");
      sel.appendChild(o);
    }
    const hienTai = info.current && info.current.id && info.workflows.some((w) => w.id === info.current.id);
    if (hienTai) sel.value = info.current.id;
    lab.appendChild(sel);
    inner.appendChild(lab);

    const acts = document.createElement("div");
    acts.className = "set-actions cf-actions";
    const no = document.createElement("button");
    no.type = "button";
    no.className = "btn secondary";
    no.textContent = "Huỷ";
    acts.appendChild(no);
    let result = null;
    if (info.current && info.current.reason === "assigned") {   // đã gán tay thì cho gỡ để video trở lại chọn theo nguồn
      const un = document.createElement("button");
      un.type = "button";
      un.className = "btn secondary";
      un.textContent = "Gỡ khỏi quy trình";
      un.title = "Video trở lại được chọn theo nguồn của các quy trình";
      un.addEventListener("click", () => { result = { unassign: true }; dlg.close(); });
      acts.appendChild(un);
    }
    const yes = document.createElement("button");
    yes.type = "button";
    yes.className = "btn";
    yes.textContent = "Chuyển vào quy trình";
    yes.addEventListener("click", () => { result = { id: sel.value }; dlg.close(); });
    acts.appendChild(yes);
    inner.appendChild(acts);
    dlg.appendChild(inner);
    no.addEventListener("click", () => dlg.close());
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });   // bấm ra ngoài hộp = huỷ
    dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
    document.body.appendChild(dlg);
    dlg.showModal();
    sel.focus();
  });
}

async function postAssignWorkflow(i, wfId, force) {
  const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/workflow`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ workflow_id: wfId, force }),
  });
  const d = await jsonOrEmpty(res);
  if (res.status === 409 && d.conflict && !force) {   // video đã có quy trình: cảnh báo, chỉ chuyển khi người dùng đồng ý
    const ten = d.workflow && d.workflow.name ? `«${d.workflow.name}»` : "quy trình này";
    const ok = await confirmDialog(`${d.detail}\nVẫn chuyển video vào ${ten}?`, { title: "Video đã có quy trình", ok: "Vẫn chuyển", danger: true });
    if (!ok) return;
    return postAssignWorkflow(i, wfId, true);
  }
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chuyển được video vào quy trình");
  const ten = d.workflow && d.workflow.name ? `«${d.workflow.name}»` : "quy trình";
  toast(d.changed ? `✓ Đã chuyển video vào quy trình ${ten}; quy trình sẽ lấy nó ở lần chạy tới` : (d.message || `Video đã thuộc quy trình ${ten}`));
}

async function assignWorkflow(i) {
  let info;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/workflow`);
    info = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof info.detail === "string" ? info.detail : "Không đọc được danh sách quy trình");
  } catch (e) {
    toast(e.message);
    return;
  }
  if (!(info.workflows || []).length) {
    toast("Chưa có quy trình nào. Tạo quy trình ở trang Quy trình (tab Quy trình theo lịch) trước.");
    return;
  }
  const chon = await pickWorkflowDialog(i, info);
  if (!chon) return;
  try {
    if (chon.unassign) {
      const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/workflow`, { method: "DELETE" });
      const d = await jsonOrEmpty(res);
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không gỡ được");
      toast("✓ Đã gỡ video khỏi quy trình; video được chọn theo nguồn của các quy trình như trước");
    } else {
      await postAssignWorkflow(i, chon.id, false);
    }
  } catch (e) {
    toast(e.message);
  }
  await loadLibrary();
}
