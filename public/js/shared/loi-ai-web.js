/* Biểu tượng "Lỗi AI web chat" ở thanh trên (có ở mọi trang, shell.js nạp file này) + hộp xem chi tiết.
   Các AI web chat (DeepSeek, ChatGPT, Claude, Gemini, Grok, Qwen, Meta AI) được điều khiển qua trang web thật nên AI đổi giao diện là hay lỗi.
   Máy chủ ghi mỗi lỗi vào bảng SQLite `loi_ai_web` (services/ai/loi_ai_web.py). Ở đây: hỏi GET /api/ai-errors/summary (nhẹ) định kỳ,
   có lỗi MỚI thì hiện biểu tượng kèm số; bấm vào để xem chi tiết, sao chép gửi cho Claude sửa, rồi "Đã sửa" hoặc "Xoá".
   Chữ từ máy chủ luôn gán bằng textContent. */
(function () {
  const btn = document.getElementById("ai-err-btn");
  if (!btn) return;
  const badge = btn.querySelector(".ai-err-n");
  const POLL_VISIBLE = 6000;     // ms khi tab đang xem: biểu tượng hiện gần như ngay khi có lỗi
  const POLL_HIDDEN = 30000;
  const NGUON = { deepseek: "DeepSeek", chatgpt: "ChatGPT", claude: "Claude", gemini: "Gemini", grok: "Grok", qwen: "Qwen", meta: "Meta AI" };
  const LOAI = { giao_dien: "nghi giao diện đổi", tra_loi: "câu trả lời", khac: "khác" };

  let dlg = null;
  let loc = "moi";               // bộ lọc đang chọn: moi | da_sua | tat_ca
  let timer = null;
  let sig = "";

  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  };
  const gio = (s) => (s ? new Date(s * 1000).toLocaleString("vi-VN", { hour12: false, day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "");
  const hienToast = (m) => { try { if (typeof toast === "function") toast(m); } catch { /* trang không có toast */ } };

  async function goi(url, opts) {
    const res = await fetch(url, opts);
    if (!res.ok) throw new Error(res.status === 404 ? "Lỗi này không còn" : "Máy chủ báo lỗi " + res.status);
    return res.json();
  }

  function veBadge(tt) {
    const n = (tt && tt.moi) || 0;
    btn.hidden = n === 0 && !(dlg && dlg.open);
    badge.textContent = n > 99 ? "99+" : String(n);
    badge.hidden = n === 0;
    const ten = Object.keys((tt && tt.theo_nguon) || {}).map((k) => NGUON[k] || k).join(", ");
    btn.title = n ? `${n} lỗi AI web chat chưa sửa (${ten}): bấm để xem chi tiết` : "Lỗi AI web chat";
    btn.setAttribute("aria-label", btn.title);
  }

  async function lamMoi() {
    try {
      const tt = await goi("/api/ai-errors/summary");
      const s = JSON.stringify(tt);
      veBadge(tt);
      if (s !== sig) {
        sig = s;
        if (dlg && dlg.open) dungDanhSach();      // có lỗi mới / đã đổi thì danh sách đang mở cũng cập nhật
      }
    } catch { /* ngoại tuyến hoặc bản cũ chưa có route: giữ nguyên */ }
  }

  function hen() {
    clearTimeout(timer);
    timer = setTimeout(async () => { await lamMoi(); hen(); }, document.hidden ? POLL_HIDDEN : POLL_VISIBLE);
  }

  async function chep(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = el("textarea");
      ta.value = text;
      ta.style.cssText = "position:fixed;left:-9999px";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); } finally { ta.remove(); }
    }
    hienToast("Đã sao chép, dán cho Claude để sửa");
  }

  function vanBanMot(e) {
    return [`Lỗi AI web chat #${e.id} [${NGUON[e.nguon] || e.nguon}] ${e.thao_tac} · ${LOAI[e.loai] || e.loai} · ${e.so_lan} lần, gần nhất ${gio(e.lan_cuoi)}`,
            e.thong_bao, e.chi_tiet].join("\n");
  }

  function dung() {
    dlg = el("dialog", "ai-err-dlg");
    dlg.id = "ai-err-dlg";
    dlg.setAttribute("aria-labelledby", "ai-err-t");
    const inner = el("div", "dlg-inner");
    const dong = el("button", "dlg-close", "×");
    dong.type = "button";
    dong.setAttribute("aria-label", "Đóng");
    dong.addEventListener("click", () => dlg.close());
    const tieuDe = el("h3", null, "Lỗi AI web chat");
    tieuDe.id = "ai-err-t";
    const goiY = el("div", "hint", "AI đổi giao diện thì thao tác tự động dễ lỗi. Bấm \"Sao chép lỗi mới\", dán cho Claude sửa, rồi đánh dấu \"Đã sửa\" (lỗi lại sẽ tự mở lại) hoặc xoá.");
    const thanh = el("div", "ai-err-tools");
    const locBox = el("div", "seg ai-err-filter");
    locBox.setAttribute("role", "radiogroup");
    for (const [v, t] of [["moi", "Chưa sửa"], ["da_sua", "Đã sửa"], ["tat_ca", "Tất cả"]]) {
      const lb = el("label");
      const ip = el("input");
      ip.type = "radio"; ip.name = "ai-err-loc"; ip.value = v; ip.checked = v === loc;
      ip.addEventListener("change", () => { loc = v; dungDanhSach(); });
      lb.append(ip, el("span", null, t));
      locBox.appendChild(lb);
    }
    const nutChep = el("button", "btn small", "Sao chép lỗi mới");
    nutChep.type = "button"; nutChep.id = "ai-err-copy";
    const nutHet = el("button", "btn secondary small", "Đánh dấu tất cả đã sửa");
    nutHet.type = "button"; nutHet.id = "ai-err-all";
    const nutXoa = el("button", "btn secondary small", "Xoá các lỗi đã sửa");
    nutXoa.type = "button"; nutXoa.id = "ai-err-clear";
    thanh.append(locBox, nutChep, nutHet, nutXoa);
    const ds = el("div", "ai-err-list");
    ds.id = "ai-err-list";
    inner.append(dong, tieuDe, goiY, thanh, ds);
    dlg.appendChild(inner);
    document.body.appendChild(dlg);

    nutChep.addEventListener("click", async () => {
      try { const d = await goi("/api/ai-errors?status=moi"); await chep(d.text); } catch (e) { hienToast(e.message); }
    });
    nutHet.addEventListener("click", () => hanhDong(() => goi("/api/ai-errors/fixed-all", { method: "POST" })));
    nutXoa.addEventListener("click", () => hanhDong(() => goi("/api/ai-errors?scope=fixed", { method: "DELETE" })));
    dlg.addEventListener("click", (ev) => { if (ev.target === dlg) dlg.close(); });
    dlg.addEventListener("close", () => lamMoi());
  }

  async function hanhDong(fn) {
    try { veBadge(await fn()); await dungDanhSach(); } catch (e) { hienToast(e.message); }
  }

  function dungMuc(e) {
    const it = el("article", "ai-err-item");
    it.dataset.state = e.trang_thai;
    const dau = el("div", "ai-err-head");
    dau.append(el("span", "ai-err-src", NGUON[e.nguon] || e.nguon), el("span", "ai-err-op", e.thao_tac),
               el("span", "ai-err-kind", LOAI[e.loai] || e.loai));
    if (e.so_lan > 1) dau.appendChild(el("span", "ai-err-times", e.so_lan + " lần"));
    dau.appendChild(el("span", "ai-err-when", e.trang_thai === "da_sua" ? "đã sửa " + gio(e.da_sua_luc) : gio(e.lan_cuoi)));
    const tb = el("div", "ai-err-msg", e.thong_bao);
    const ct = el("details", "ai-err-detail");
    ct.append(el("summary", null, "Chi tiết"), el("pre", null, e.chi_tiet));
    const nut = el("div", "ai-err-acts");
    const b1 = el("button", "btn secondary small", "Sao chép");
    const b2 = el("button", "btn secondary small", e.trang_thai === "da_sua" ? "Mở lại" : "Đã sửa");
    const b3 = el("button", "btn secondary small", "Xoá");
    for (const b of [b1, b2, b3]) b.type = "button";
    b1.addEventListener("click", () => chep(vanBanMot(e)));
    b2.addEventListener("click", () => hanhDong(() => goi(`/api/ai-errors/${e.id}/fixed?fixed=${e.trang_thai === "da_sua" ? "false" : "true"}`, { method: "POST" })));
    b3.addEventListener("click", () => hanhDong(() => goi(`/api/ai-errors/${e.id}`, { method: "DELETE" })));
    nut.append(b1, b2, b3);
    it.append(dau, tb, ct, nut);
    return it;
  }

  async function dungDanhSach() {
    const ds = document.getElementById("ai-err-list");
    let d;
    try {
      d = await goi("/api/ai-errors" + (loc === "tat_ca" ? "" : "?status=" + loc));
    } catch (e) {
      ds.replaceChildren(el("div", "hint", e.message));
      return;
    }
    dlg.querySelector("#ai-err-copy").disabled = d.new === 0;
    dlg.querySelector("#ai-err-all").disabled = d.new === 0;
    ds.replaceChildren(...(d.errors.length ? d.errors.map(dungMuc) : [el("div", "hint ai-err-empty", loc === "moi" ? "Không có lỗi nào chưa sửa." : "Không có lỗi nào.")]));
  }

  btn.addEventListener("click", async () => {
    if (!dlg) dung();
    dlg.showModal();
    await dungDanhSach();
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { lamMoi(); hen(); } });
  window.arLoiAi = { lamMoi };       // trang nào vừa gọi AI xong có thể gọi để biểu tượng cập nhật ngay
  lamMoi();
  hen();
})();
