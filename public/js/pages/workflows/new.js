// Quy trình theo lịch: hộp thoại "Tạo quy trình", bước 1 chọn loại quy trình, bước 2 đặt tên (thay cho prompt() hỏi mỗi tên).
// Loại quy trình quyết định tuỳ chọn mặc định (waKindOptions); chọn kênh nguồn, nơi đăng và lịch vẫn làm ở khung Chỉnh sửa sau khi tạo.
const WA_KINDS = [
  { kind: "dub", title: "Dịch & lồng tiếng", prefix: "Quy trình",
    desc: "Lấy video từ kênh, dịch tên và mô tả, lồng tiếng, dựng lại video rồi lưu thành phẩm (đăng tuỳ chọn)." },
  { kind: "original", title: "Reup nguyên bản", prefix: "Reup nguyên bản",
    desc: "Lấy video mới của kênh, tải về rồi đăng thẳng lên nền tảng khác. Không dịch, không lồng tiếng, không dựng lại video; tên và mô tả được viết lại." },
];

// Tuỳ chọn mặc định của quy trình mới theo loại. Reup nguyên bản: giữ video gốc, lưu thành phẩm (để đăng được), viết lại tên/mô tả và tạo ảnh bìa mới (làm tại máy, AI tắt);
// nơi đăng, chỉnh sửa tự động... chọn ở khung Chỉnh sửa
function waKindOptions(kind) {
  const o = waDefaultOptions();
  return kind === "original" ? { ...o, mode: "original", langs: ["vi"], save_product: true, rewrite_meta: true, new_cover: true, cover_ai: false } : o;
}

// Hộp thoại chọn 1 video từ Kho để chạy ngay với quy trình w.
// Trả mã mục Kho (string) hoặc null khi huỷ.
function waPickFromKho(w) {
  return new Promise((resolve) => {
    const dlg = document.createElement("dialog");
    dlg.className = "confirm-dlg wa-pick-dlg";
    dlg.setAttribute("aria-labelledby", "wa-pick-t");
    const inner = document.createElement("div");
    inner.className = "dlg-inner cf-inner";

    const h = document.createElement("h3");
    h.id = "wa-pick-t";
    h.textContent = "Chọn video từ Kho";
    inner.appendChild(h);

    const hint = document.createElement("div");
    hint.className = "cf-text";
    hint.textContent = "Chọn 1 video chưa xử lý để chạy ngay với quy trình này (bỏ qua giới hạn số video mỗi lần). Video phải khớp nguồn của quy trình.";
    inner.appendChild(hint);

    // Ô lọc
    const search = document.createElement("input");
    search.type = "search";
    search.className = "text-input wa-pick-search";
    search.placeholder = "Lọc theo tên, kênh, nền tảng…";
    search.autocomplete = "off";
    inner.appendChild(search);

    // Kho đầy đủ: lọc video chưa xử lý thành công, còn file (không missing), không phải thành phẩm
    const allItems = (wa.kho || []).filter((i) => {
      if (i.missing) return false;
      if ((i.product || {}).source_id) return false;        // thành phẩm
      const fl = (i.flow || {}).status;
      if (fl === "done" || fl === "running" || fl === "paused") return false;
      // Lỗi đã quá số lần thử (mặc định 3): hiển thị vẫn được; backend sẽ kiểm lại
      return true;
    });

    const list = document.createElement("div");
    list.className = "wa-pick-list";
    inner.appendChild(list);

    let selectedId = null;
    const renderList = (q) => {
      list.textContent = "";
      const lq = (q || "").toLowerCase();
      const items = allItems.filter((i) => {
        if (!lq) return true;
        return (i.title || "").toLowerCase().includes(lq)
          || (i.channel || "").toLowerCase().includes(lq)
          || (i.platform || "").toLowerCase().includes(lq);
      });
      if (!items.length) {
        const none = document.createElement("div");
        none.className = "hint wa-pick-none";
        none.textContent = lq ? "Không tìm thấy video khớp." : "Không có video nào chờ xử lý trong Kho.";
        list.appendChild(none);
        return;
      }
      for (const i of items) {
        const row = document.createElement("button");
        row.type = "button";
        row.className = "wa-pick-row" + (i.id === selectedId ? " is-selected" : "");
        row.dataset.id = i.id;
        const info = document.createElement("span");
        info.className = "wa-pick-info";
        const title = document.createElement("b");
        title.textContent = i.title || "(Không có tiêu đề)";
        const sub = document.createElement("small");
        sub.textContent = [i.platform, i.channel, i.duration ? formatDuration(i.duration) : ""].filter(Boolean).join(" · ");
        info.append(title, sub);
        const badge = (i.flow || {}).status === "error"
          ? (() => { const s = document.createElement("span"); s.className = "flow-badge"; s.dataset.state = "error"; s.textContent = "Lỗi"; return s; })()
          : null;
        row.append(info);
        if (badge) row.appendChild(badge);
        row.addEventListener("click", () => {
          selectedId = i.id;
          for (const r of list.querySelectorAll(".wa-pick-row")) r.classList.remove("is-selected");
          row.classList.add("is-selected");
          ok.disabled = false;
        });
        list.appendChild(row);
      }
    };
    renderList("");
    search.addEventListener("input", () => { selectedId = null; ok.disabled = true; renderList(search.value); });

    const acts = document.createElement("div");
    acts.className = "set-actions cf-actions";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "btn secondary";
    cancel.textContent = "Huỷ";
    const ok = document.createElement("button");
    ok.type = "button";
    ok.className = "btn";
    ok.textContent = "Chạy video này";
    ok.disabled = true;
    acts.append(cancel, ok);
    inner.appendChild(acts);
    dlg.appendChild(inner);

    let result = null;
    ok.addEventListener("click", () => { if (selectedId) { result = selectedId; dlg.close(); } });
    cancel.addEventListener("click", () => dlg.close());
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
    dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
    document.body.appendChild(dlg);
    dlg.showModal();
    search.focus();
  });
}

// Trả { kind, name } hoặc null khi huỷ
function waPickKind() {
  return new Promise((resolve) => {
    const dlg = document.createElement("dialog");
    dlg.className = "confirm-dlg wa-new-dlg";
    dlg.setAttribute("aria-labelledby", "wa-new-t");
    const inner = document.createElement("div");
    inner.className = "dlg-inner cf-inner";
    const h = document.createElement("h3");
    h.id = "wa-new-t";
    h.textContent = "Tạo quy trình mới";
    inner.appendChild(h);

    const step = (n, text) => {
      const p = document.createElement("div");
      p.className = "wa-new-step";
      const b = document.createElement("b");
      b.textContent = n;
      p.append(b, document.createTextNode(text));
      return p;
    };
    const kinds = document.createElement("div");
    kinds.className = "wa-kinds";
    kinds.setAttribute("role", "radiogroup");
    kinds.setAttribute("aria-label", "Loại quy trình");
    const inputs = {};
    for (const k of WA_KINDS) {
      const lab = document.createElement("label");
      const inp = document.createElement("input");
      inp.type = "radio";
      inp.name = "wa-new-kind";
      inp.value = k.kind;
      inp.checked = k.kind === WA_KINDS[0].kind;
      const sp = document.createElement("span");
      const t = document.createElement("b");
      t.textContent = k.title;
      const d = document.createElement("small");
      d.textContent = k.desc;
      sp.append(t, d);
      lab.append(inp, sp);
      kinds.appendChild(lab);
      inputs[k.kind] = inp;
    }
    const name = document.createElement("input");
    name.className = "text-input";
    name.type = "text";
    name.maxLength = 60;
    name.autocomplete = "off";
    name.setAttribute("aria-label", "Tên quy trình mới");
    const chosen = () => WA_KINDS.find((k) => inputs[k.kind].checked) || WA_KINDS[0];
    // Tên gợi ý theo loại (đánh số tiếp theo số quy trình đang có); người dùng đã gõ tên riêng thì không ghi đè
    let suggested = "";
    const suggest = () => {
      const next = `${chosen().prefix} ${wa.list.length + 1}`;
      if (!name.value || name.value === suggested) name.value = next;
      suggested = next;
    };
    for (const inp of Object.values(inputs)) inp.addEventListener("change", suggest);
    suggest();

    const note = document.createElement("div");
    note.className = "hint";
    note.textContent = "Sau khi tạo, chọn kênh nguồn, nơi đăng và lịch chạy ở khung Chỉnh sửa.";
    const acts = document.createElement("div");
    acts.className = "set-actions cf-actions";
    const no = document.createElement("button");
    no.type = "button";
    no.className = "btn secondary";
    no.textContent = "Huỷ";
    const yes = document.createElement("button");
    yes.type = "button";
    yes.className = "btn";
    yes.textContent = "Tạo quy trình";
    acts.append(no, yes);
    inner.append(step("1", "Chọn quy trình"), kinds, step("2", "Đặt tên"), name, note, acts);
    dlg.appendChild(inner);

    let result = null;
    const submit = () => {
      const nm = name.value.trim();
      if (!nm) { name.focus(); return; }
      result = { kind: chosen().kind, name: nm };
      dlg.close();
    };
    yes.addEventListener("click", submit);
    name.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } });
    no.addEventListener("click", () => dlg.close());
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });     // bấm ra ngoài hộp = huỷ
    dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });           // Esc cũng về đây với result = null
    document.body.appendChild(dlg);
    dlg.showModal();
    inputs[WA_KINDS[0].kind].focus();
  });
}
