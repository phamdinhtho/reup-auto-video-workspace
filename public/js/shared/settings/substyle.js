// Cài đặt: kiểu phụ đề cứng (xem trước, đồng bộ form, nối các ô).
// Kiểu phụ đề cứng gửi lên server (SubStyle ở backend/schemas.py)
function subStyleBody() {
  const s = settings.subStyle;
  return { font: s.font, size: s.size, color: s.color, outline_color: s.outlineColor, outline: s.outline, box: s.box,
           box_color: s.boxColor, box_opacity: s.boxOpacity, bold: s.bold, position: s.position, margin: s.margin };
}

// Khung xem trước: cùng công thức với bản vẽ ở server (cỡ chữ theo % cạnh ngắn của khung hình)
function renderSubPreview() {
  const s = settings.subStyle, box = $("ss-preview"), t = $("ss-sample");
  const px = box.clientHeight * s.size / 100;
  const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)).join(",");
  t.style.fontFamily = `"${s.font}", sans-serif`;
  t.style.fontSize = `${px}px`;
  t.style.fontWeight = s.bold ? "700" : "400";
  t.style.color = s.color;
  const stroke = px * s.outline * 0.04;
  t.style.webkitTextStroke = stroke ? `${stroke * 2}px ${s.outlineColor}` : "0";
  t.style.paintOrder = "stroke fill";
  t.style.background = s.box ? `rgba(${rgb(s.boxColor)},${s.boxOpacity})` : "none";
  t.style.padding = s.box ? `${px * 0.2}px ${px * 0.35}px` : "0";
  t.style.borderRadius = s.box ? `${px * 0.25}px` : "0";
  t.classList.toggle("has-box", s.box);
  const m = box.clientHeight * s.margin / 100;
  t.style.top = s.position === "top" ? `${m}px` : s.position === "middle" ? "50%" : "auto";
  t.style.bottom = s.position === "bottom" ? `${m}px` : "auto";
  t.style.transform = s.position === "middle" ? (s.box ? "translate(-50%, -50%)" : "translateY(-50%)") : (s.box ? "translateX(-50%)" : "none");
}

function syncSubStyleForm() {
  const s = settings.subStyle;
  const fonts = (edStatus && edStatus.burn_fonts && edStatus.burn_fonts.length) ? edStatus.burn_fonts : SUB_FONTS;
  const sel = $("ss-font");
  sel.textContent = "";
  for (const f of fonts) {
    const o = document.createElement("option");
    o.value = f;
    o.textContent = subFontText(f);
    sel.appendChild(o);
  }
  sel.value = fonts.includes(s.font) ? s.font : fonts[0];
  $("ss-size").value = s.size;
  $("ss-size-l").textContent = `${s.size}%`;
  $("ss-color").value = s.color;
  $("ss-outline-color").value = s.outlineColor;
  $("ss-outline").value = s.outline;
  $("ss-outline-l").textContent = String(s.outline);
  $("ss-margin").value = s.margin;
  $("ss-margin-l").textContent = `${s.margin}%`;
  for (const r of document.querySelectorAll('input[name="ss-pos"]')) r.checked = r.value === s.position;
  $("ss-bold").checked = s.bold;
  $("ss-box").checked = s.box;
  $("ss-box-color").value = s.boxColor;
  $("ss-box-opacity").value = s.boxOpacity;
  $("ss-box-opacity-l").textContent = `${Math.round(s.boxOpacity * 100)}%`;
  $("ss-box-opts").hidden = !s.box;
  const burnOk = !!(edStatus && edStatus.burn);
  $("ss-note").textContent = !burnOk ? "Máy chưa đốt được phụ đề cứng (thiếu Pillow và libass của ffmpeg), kiểu chữ chưa có tác dụng."
    : edStatus.burn_engine === "libass" ? "Đang dùng libass của ffmpeg: chỉ áp dụng kiểu mặc định. Cài Pillow (pip install -r requirements-local.txt) để chỉnh kiểu chữ."
    : "Chữ Ả Rập và Hindi có thể không nối nét khi in lên hình.";
  renderSubPreview();
}

function bindSubStyleForm() {
  const upd = (key, fn) => $(key).addEventListener("input", () => { fn(); saveSettings(); syncSubStyleForm(); });
  const s = () => settings.subStyle;
  $("ss-font").addEventListener("change", () => { s().font = $("ss-font").value; saveSettings(); renderSubPreview(); });
  upd("ss-size", () => { s().size = Number($("ss-size").value); });
  upd("ss-color", () => { s().color = $("ss-color").value; });
  upd("ss-outline-color", () => { s().outlineColor = $("ss-outline-color").value; });
  upd("ss-outline", () => { s().outline = Number($("ss-outline").value); });
  upd("ss-margin", () => { s().margin = Number($("ss-margin").value); });
  upd("ss-box-color", () => { s().boxColor = $("ss-box-color").value; });
  upd("ss-box-opacity", () => { s().boxOpacity = Number($("ss-box-opacity").value); });
  $("ss-bold").addEventListener("change", () => { s().bold = $("ss-bold").checked; saveSettings(); renderSubPreview(); });
  $("ss-box").addEventListener("change", () => { s().box = $("ss-box").checked; saveSettings(); syncSubStyleForm(); });
  for (const r of document.querySelectorAll('input[name="ss-pos"]')) {
    r.addEventListener("change", () => { s().position = r.value; saveSettings(); renderSubPreview(); });
  }
}
bindSubStyleForm();

