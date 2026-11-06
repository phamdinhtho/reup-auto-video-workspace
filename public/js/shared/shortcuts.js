/* Phím tắt toàn trang (shell.js nạp file này): "g" rồi một phím để chuyển trang (kiểu Gmail/GitHub), "n" nhảy tới ô dán link,
   "?" mở bảng phím tắt. Không chạy khi đang gõ trong ô nhập, đang mở hộp thoại hoặc có phím Ctrl/Alt/Meta. Ctrl+K và "/" (ô tìm)
   do shell.js xử lý. */
(function () {
  const GO = [
    ["o", "index.html", "Tổng quan"], ["t", "download.html", "Tải video"], ["d", "discover.html", "Khám phá"], ["s", "saved.html", "Kênh đã lưu"],
    ["q", "flow.html", "Chạy thủ công"], ["e", "edit.html", "Chỉnh sửa video"], ["k", "library.html", "Kho"], ["l", "schedule.html", "Quy trình"], ["a", "ai.html", "AI dịch"], ["j", "log.html", "Nhật ký lỗi"], ["h", "health.html", "Kiểm tra tính năng"],
  ];
  const LINK_INPUTS = ["ov-url", "url", "lib-urls", "p-url"];      // ô dán link của từng trang, theo thứ tự thử
  const CHORD_MS = 1200;                                                       // thời gian chờ phím thứ hai sau "g"

  let pendingG = 0;
  let help = null;

  const typing = (t) => !!t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName || "") || t.isContentEditable);

  function focusLinkInput() {
    for (const id of LINK_INPUTS) {
      const el = document.getElementById(id);
      if (el && el.offsetParent !== null) { el.focus(); el.select && el.select(); return true; }
    }
    return false;
  }

  function showHelp() {
    if (help && help.open) return;
    help = document.createElement("dialog");
    help.className = "confirm-dlg kb-dlg";
    help.setAttribute("aria-labelledby", "kb-title");
    const inner = document.createElement("div");
    inner.className = "dlg-inner cf-inner";
    const h = document.createElement("h3");
    h.id = "kb-title";
    h.textContent = "Phím tắt";
    inner.appendChild(h);
    const rows = [["Ctrl + K  hoặc  /", "Tìm video trong Kho"], ["n", "Nhảy tới ô dán link"], ["?", "Mở bảng này"], ["Esc", "Đóng hộp thoại"],
                  ...GO.map(([k, , label]) => [`g rồi ${k}`, `Mở ${label}`])];
    const dl = document.createElement("dl");
    dl.className = "kb-list";
    for (const [k, v] of rows) {
      const dt = document.createElement("dt");
      const kbd = document.createElement("kbd");
      kbd.textContent = k;
      dt.appendChild(kbd);
      const dd = document.createElement("dd");
      dd.textContent = v;
      dl.append(dt, dd);
    }
    inner.appendChild(dl);
    const acts = document.createElement("div");
    acts.className = "set-actions cf-actions";
    const close = document.createElement("button");
    close.type = "button";
    close.className = "btn secondary";
    close.textContent = "Đóng";
    close.addEventListener("click", () => help.close());
    acts.appendChild(close);
    inner.appendChild(acts);
    help.appendChild(inner);
    help.addEventListener("click", (e) => { if (e.target === help) help.close(); });
    help.addEventListener("close", () => { help.remove(); help = null; });
    document.body.appendChild(help);
    help.showModal();
    close.focus();
  }

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    if (typing(e.target) || document.querySelector("dialog[open]")) return;      // đang gõ hoặc đang có hộp thoại: để yên
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (pendingG && Date.now() - pendingG < CHORD_MS) {
      pendingG = 0;
      const hit = GO.find(([k]) => k === key);
      if (hit) {
        e.preventDefault();
        if (!location.pathname.endsWith("/" + hit[1]) && !(hit[1] === "index.html" && location.pathname.endsWith("/"))) location.href = hit[1];
        return;
      }
    }
    pendingG = 0;
    if (key === "g") { pendingG = Date.now(); return; }
    if (key === "n") { if (focusLinkInput()) e.preventDefault(); else location.href = "download.html?focus=1"; return; }
    if (key === "?") { e.preventDefault(); showHelp(); }
  });

  // Mở bằng nút ? ở thanh trên
  const btn = document.getElementById("kb-btn");
  if (btn) btn.addEventListener("click", showHelp);

  // Trang Tải video mở từ phím "n" ở trang khác: focus ngay ô dán link
  if (new URLSearchParams(location.search).get("focus") === "1") focusLinkInput();
})();
