/* Trang AI dịch: chuyển tab (Dịch văn bản | Ảnh bìa | Lấy lời từ video) và mở/đóng form thêm key.
   Tab nhớ ở localStorage khoá clipnest-ai-tab; #cover, #lab, #translate trên URL mở thẳng tab đó. */

const AIT_TABS = ["translate", "cover", "lab"];

// Nút chỉ có biểu tượng: tên nút nằm ở tooltip và aria-label; `icon` (tuỳ chọn) đổi biểu tượng
function aiSetBtn(btn, label, icon) {
  btn.title = label;
  btn.setAttribute("aria-label", label);
  if (icon) {
    const use = btn.querySelector("use");
    if (use) use.setAttribute("href", `img/icons.svg?v=4#${icon}`);
  }
}

// Nút (i) mở/đóng khối giải thích `box` (ẩn mặc định); `warn` tô đỏ khi có lỗi cần chú ý
function aiTipBtn(box, warn) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "tip" + (warn ? " tip-warn" : "");
  b.setAttribute("aria-label", "Chi tiết");
  b.setAttribute("aria-expanded", "false");
  b.title = box.textContent.trim();
  b.appendChild(iconEl("ui-info"));
  b.addEventListener("click", () => {
    box.hidden = !box.hidden;
    b.setAttribute("aria-expanded", String(!box.hidden));
  });
  return b;
}

// Các nút (i) có sẵn trong HTML: data-tip-for = id của khối giải thích đi kèm
function aitInitTips() {
  document.querySelectorAll("[data-tip-for]").forEach((b) => {
    const box = $(b.dataset.tipFor);
    if (!box) return;
    b.title = box.textContent.trim().slice(0, 240);
    b.addEventListener("click", () => {
      box.hidden = !box.hidden;
      b.setAttribute("aria-expanded", String(!box.hidden));
    });
  });
}

function aitSelect(name, focus) {
  if (!AIT_TABS.includes(name)) name = "translate";
  document.querySelectorAll(".ai-tabs .lib-tab").forEach((b) => {
    const on = b.dataset.tab === name;
    b.setAttribute("aria-selected", on ? "true" : "false");
    b.tabIndex = on ? 0 : -1;
    if (on && focus) b.focus();
  });
  AIT_TABS.forEach((t) => { $("aip-" + t).hidden = t !== name; });
  try { localStorage.setItem("clipnest-ai-tab", name); } catch { /* không có localStorage thì thôi */ }
}

function aitInit() {
  aitInitTips();
  const tabs = [...document.querySelectorAll(".ai-tabs .lib-tab")];
  tabs.forEach((b) => b.addEventListener("click", () => aitSelect(b.dataset.tab)));
  // Mũi tên trái/phải chuyển tab (đúng mẫu role="tablist")
  $("ait-translate").parentElement.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const i = tabs.findIndex((b) => b.getAttribute("aria-selected") === "true");
    const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
    aitSelect(next.dataset.tab, true);
    e.preventDefault();
  });

  let start = location.hash.slice(1);
  if (!AIT_TABS.includes(start)) {
    try { start = localStorage.getItem("clipnest-ai-tab"); } catch { start = ""; }
  }
  aitSelect(start);

  const toggle = $("aik-add-toggle");
  toggle.addEventListener("click", () => {
    const box = $("aik-add-box");
    box.hidden = !box.hidden;
    toggle.setAttribute("aria-expanded", String(!box.hidden));
    if (!box.hidden) $("aik-key").focus();
  });
}

aitInit();
