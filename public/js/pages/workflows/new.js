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
