// Quy trình theo lịch, khung chỉnh sửa: các mục về hình (video xuất ra, video gốc, chỉnh sửa tự động).

// Vị trí watermark: mã -> [x, y, nhãn]; dùng khi dựng ô chọn và khi gom tuỳ chọn lúc Lưu
const WA_WM_POS = { bl: [0.04, 0.95, "Dưới trái"], bc: [0.5, 0.95, "Dưới giữa"], br: [0.96, 0.95, "Dưới phải"], tl: [0.04, 0.05, "Trên trái"], tc: [0.5, 0.05, "Trên giữa"], tr: [0.96, 0.05, "Trên phải"] };

// Ô chọn dùng chung của các mục (list: [{ code, name }]); giá trị không có trong danh sách thì chọn mục đầu
function waOptSelect(list, value) {
  const sel = document.createElement("select");
  sel.autocomplete = "off";
  for (const l of list) {
    const op = document.createElement("option");
    op.value = l.code;
    op.textContent = l.name;
    sel.appendChild(op);
  }
  sel.value = list.some((l) => l.code === value) ? value : "";
  return sel;
}

// Mục 3. Video xuất ra: có dựng lại video không, có in phụ đề lên hình không
function waEditVideo(ctx) {
  const { o, add } = ctx;
  const render = waToggle("Dựng lại video có tiếng lồng (xuất mp4)", o.render !== false);
  const burn = waToggle("In phụ đề lên hình (phụ đề cứng)", o.burn_subs);
  const cutOutro = waToggle("Cắt đoạn kết của Bilibili (thẻ kênh nền đen ở cuối video)", o.cut_outro !== false);
  const ss = { font: "Arial", size: 5.5, color: "#FFFFFF", outline_color: "#000000", outline: 2, box: false, box_color: "#000000", box_opacity: 0.6, bold: true, position: "bottom", margin: 6, ...(o.sub_style || {}) };
  const fontSel = document.createElement("select");
  fontSel.autocomplete = "off";
  for (const f of (edStatus && edStatus.burn_fonts && edStatus.burn_fonts.length ? edStatus.burn_fonts : SUB_FONTS)) {
    const op = document.createElement("option");
    op.value = f;
    op.textContent = f;
    fontSel.appendChild(op);
  }
  fontSel.value = ss.font;
  const colorIn = (v, label) => {
    const c = document.createElement("input");
    c.type = "color";
    c.value = /^#[0-9a-fA-F]{6}$/.test(v) ? v : "#FFFFFF";
    c.setAttribute("aria-label", label);
    return c;
  };
  const cText = colorIn(ss.color, "Màu chữ"), cOutline = colorIn(ss.outline_color, "Màu viền chữ"), cBox = colorIn(ss.box_color, "Màu nền hộp");
  const size = waRange(3, 10, 0.5, Math.min(10, Math.max(3, ss.size)), (v) => `${v}% cạnh ngắn`);
  const outline = waRange(0, 6, 0.5, ss.outline, (v) => String(v));
  const boxOp = waRange(10, 100, 5, Math.round(ss.box_opacity * 100), (v) => `${v}%`);
  const margin = waRange(0, 30, 1, Math.min(30, ss.margin), (v) => `${v}%`);
  const bold = waToggle("Chữ đậm", ss.bold);
  const hasBox = waToggle("Nền hộp phía sau chữ", ss.box);
  const posSel = document.createElement("select");
  posSel.autocomplete = "off";
  for (const [v, l] of [["bottom", "Phía dưới"], ["middle", "Giữa"], ["top", "Phía trên"]]) {
    const op = document.createElement("option");
    op.value = v;
    op.textContent = l;
    posSel.appendChild(op);
  }
  posSel.value = ss.position;
  const colors = document.createElement("div");
  colors.className = "wfa-row";
  for (const [lab, inp] of [["Chữ", cText], ["Viền", cOutline], ["Nền", cBox]]) {
    const l = document.createElement("label");
    l.append(lab + " ", inp);
    colors.appendChild(l);
  }
  const boxSub = waGate(hasBox, waField("Màu nền hộp", cBox), waField("Độ đậm nền hộp", boxOp.el));
  colors.removeChild(colors.lastChild);          // màu nền hộp chỉ hỏi khi bật nền hộp
  const styleBox = document.createElement("div");
  styleBox.className = "wfa-stylebody";
  styleBox.append(waField("Font", fontSel), waField("Màu chữ và viền", colors), waField("Cỡ chữ", size.el), waField("Độ dày viền", outline.el),
                  bold.el, hasBox.el, boxSub, waField("Vị trí", posSel), waField("Cách mép", margin.el));
  const burnSub = waGate(burn, styleBox);
  const renderSub = waGate(render, burn.el, burnSub, cutOutro.el);
  const secVideo = add(waSection("Video xuất ra", false, () =>
    !render.input.checked ? "Chỉ mp3 + phụ đề" : burn.input.checked ? "Xuất video + phụ đề cứng" : "Xuất video"));
  secVideo.body.append(render.el, renderSub);
  const burnLine = document.createElement("div");
  burnLine.className = "hint";
  burnLine.textContent = "Tắt thì chỉ xuất file âm thanh (mp3) và phụ đề, không dựng lại video: dùng khi video gốc đã chuẩn.";
  burnLine.hidden = render.input.checked;
  render.input.addEventListener("change", () => { burnLine.hidden = render.input.checked; });
  secVideo.body.appendChild(burnLine);
  return { render, burn, cutOutro, fontSel, cText, cOutline, cBox, size, outline, boxOp, margin, bold, hasBox, posSel, sec: secVideo };
}

// Mục 3b. Video gốc: ngôn ngữ nói, phụ đề in sẵn trên hình, có che và in phụ đề mới không
function waEditOrigVideo(ctx) {
  const { o, box, add } = ctx;
  const { langs } = ctx.general;
  const { render, burn, sec: secVideo } = ctx.video;
  const langOptions = [{ code: "", name: "Theo nền tảng" }, ...langs.map((l) => ({ code: l.code, name: l.name })), { code: "yue", name: "Tiếng Quảng Đông" }];
  const srcLangSel = waOptSelect(langOptions, o.src_lang || "");
  const hasHard = waToggle("Video gốc đã có phụ đề in trên hình", o.hard_subs);
  const hardLangSel = waOptSelect([{ code: "", name: "Giống tiếng nói" }, ...langOptions.slice(1)], o.hard_sub_lang || "");
  // Quy trình mới dùng dải che mặc định (làm mờ, cao 8%, mép trên ở 67%); quy trình đã lưu giữ đúng giá trị của nó (không có `top` thì theo vị trí mẫu)
  const cv = o.cover ? { mode: "box", position: "bottom", height: 0.16, top: null, auto: true, ...o.cover } : { mode: "blur", position: "bottom", height: 0.08, top: 0.67, auto: true };
  const cover = waToggle("Che phụ đề gốc trước khi dựng video", !!o.cover);
  const coverMode = waOptSelect([{ code: "box", name: "Hộp đen" }, { code: "blur", name: "Làm mờ" }], cv.mode);
  coverMode.value = cv.mode;
  const coverPos = waOptSelect([{ code: "bottom", name: "Phía dưới" }, { code: "middle", name: "Giữa" }, { code: "top", name: "Phía trên" }], cv.position);
  coverPos.value = cv.position;
  const coverH = waRange(8, 40, 1, Math.round(cv.height * 100), (v) => `${v}%`);
  // Tự dò vị trí phụ đề từng lúc (khuyên dùng); dải cố định chỉ hiện khi tắt tự dò (cũng là dải dùng khi không dò được chữ)
  const coverAuto = waToggle("Tự dò vị trí phụ đề từng lúc (khuyên dùng)", cv.auto !== false);
  const coverFixed = document.createElement("div");
  coverFixed.className = "wfa-sub";
  coverFixed.append(waField("Vị trí phụ đề gốc", coverPos), waField("Chiều cao dải che", coverH.el));
  const syncFixed = () => { coverFixed.hidden = coverAuto.input.checked; };
  coverAuto.input.addEventListener("change", syncFixed);
  syncFixed();
  const coverSub = waGate(cover, coverAuto.el, waField("Cách che", coverMode), coverFixed);
  const burn2 = waToggle("In phụ đề tiếng Việt mới lên (ghi đè chỗ đã che)", burn.input.checked);
  burn2.input.addEventListener("change", () => { burn.input.checked = burn2.input.checked; burn.input.dispatchEvent(new Event("change")); });
  burn.input.addEventListener("change", () => { burn2.input.checked = burn.input.checked; syncHard(); });
  const hardNote = document.createElement("div");
  hardNote.className = "hint";
  const syncHard = () => {
    const r = render.input.checked, c = r && hasHard.input.checked && cover.input.checked;
    cover.input.disabled = !r;
    burn2.input.disabled = !r;
    hardNote.textContent = !r ? "Che và in phụ đề cần bật \"Dựng lại video có tiếng lồng\" ở mục Video xuất ra."
      : c && !burn2.input.checked ? "Đang che phụ đề gốc nhưng không in phụ đề mới: video sẽ có một dải đen/mờ không có chữ."
      : !c && burn2.input.checked ? "Phụ đề mới sẽ in đè lên phụ đề cũ, nhìn dễ rối. Nên bật che phụ đề gốc."
      : "";
  };
  render.input.addEventListener("change", syncHard);
  for (const el of [hasHard.input, cover.input, burn2.input]) el.addEventListener("change", syncHard);
  // Bật "Video gốc đã có phụ đề in trên hình" thì che phụ đề gốc và in phụ đề mới bật theo (tắt từng cái vẫn được); bỏ tick lại thì
  // trả về như cũ những cái do việc bật tự đặt mà bạn chưa đụng tới. Cờ chỉ đặt SAU khi phát sự kiện vì chính sự kiện đó xoá cờ.
  const auto = { cover: false, burn: false };
  hasHard.input.addEventListener("change", () => {
    const on = hasHard.input.checked;
    for (const [key, t] of [["cover", cover.input], ["burn", burn2.input]]) {
      if ((on && !t.checked && !t.disabled) || (!on && auto[key])) {
        t.checked = on;
        t.dispatchEvent(new Event("change"));
        auto[key] = on;
      }
    }
  });
  cover.input.addEventListener("change", () => { auto.cover = false; });
  burn2.input.addEventListener("change", () => { auto.burn = false; });
  syncHard();
  const hardSub = waGate(hasHard, waField("Phụ đề trên hình là tiếng gì", hardLangSel), cover.el, coverSub, burn2.el, hardNote);
  const secSrcVideo = add(waSection("Video gốc", false, () =>
    [srcLangSel.value ? (langOptions.find((l) => l.code === srcLangSel.value) || {}).name : "Tự nhận diện ngôn ngữ",
     hasHard.input.checked ? (cover.input.checked && render.input.checked ? "có phụ đề cứng, sẽ che" : "có phụ đề cứng, giữ nguyên") : "không có phụ đề cứng"].join(" · ")));
  secSrcVideo.body.append(waField("Ngôn ngữ nói của video gốc", srcLangSel), hasHard.el, hardSub);
  box.insertBefore(secSrcVideo.el, secVideo.el);
  return { srcLangSel, hasHard, hardLangSel, cover, coverAuto, coverMode, coverPos, coverH, coverTop: cv.top, coverTopPos: cv.position, sec: secSrcVideo };
}

// Mục 3c. Chỉnh sửa tự động sau khi dựng video: cắt, logo, watermark, che vùng cố định
function waEditAutoEdit(ctx) {
  const { o, box, add } = ctx;
  const { isOrig } = ctx.mode;
  const { render, sec: secVideo } = ctx.video;
  const ae = o.auto_edit || {};
  const autoOn = waToggle("Tự chỉnh sửa video sau khi dựng", !!o.auto_edit);
  const trimOn = waToggle("Cắt bỏ đầu và cuối video", (ae.trim_start || 0) > 0 || (ae.trim_end || 0) > 0);
  const numField = (value, label) => {
    const i = document.createElement("input");
    i.className = "text-input";
    i.type = "number";
    i.min = "0";
    i.max = "600";
    i.step = "0.5";
    i.value = String(value || 0);
    i.setAttribute("aria-label", label);
    return i;
  };
  const trimStart = numField(ae.trim_start, "Số giây cắt ở đầu"), trimEnd = numField(ae.trim_end, "Số giây cắt ở cuối");
  const trimSub = waGate(trimOn, waField("Cắt bỏ ở đầu (giây)", trimStart), waField("Cắt bỏ ở cuối (giây)", trimEnd));

  const logoOn = waToggle("Chèn logo mặc định", !!ae.logo);
  const logoPos = waOptSelect([{ code: "tl", name: "Trên trái" }, { code: "tr", name: "Trên phải" }, { code: "bl", name: "Dưới trái" }, { code: "br", name: "Dưới phải" }], (ae.logo || {}).position || "br");
  logoPos.value = (ae.logo || {}).position || "br";
  const logoSize = waRange(5, 40, 1, Math.round((ae.logo || {}).size || 15), (v) => `${v}% chiều rộng`);
  const logoOp = waRange(20, 100, 5, Math.round(((ae.logo || {}).opacity || 1) * 100), (v) => `${v}%`);
  const logoNote = document.createElement("div");
  logoNote.className = "hint";
  logoNote.textContent = "Dùng logo đã lưu ở tab Chỉnh sửa (đang kiểm tra...).";
  fetch("/api/edit/logo").then((r) => r.json()).then((d) => {
    logoNote.textContent = d.exists ? "Dùng logo đã lưu ở tab Chỉnh sửa." : "Chưa có logo đã lưu: vào tab Chỉnh sửa, tải logo lên để dùng ở đây.";
  }).catch(() => {});
  const logoSub = waGate(logoOn, logoNote, waField("Vị trí", logoPos), waField("Kích thước", logoSize.el), waField("Độ đậm", logoOp.el));

  const wmOn = waToggle("Chèn chữ watermark", !!ae.watermark);
  const wm = { text: "", font: "Arial", color: "#FFFFFF", outline_color: "#000000", outline: 2, bold: true, x: 0.04, y: 0.95, size: 25, opacity: 0.8, ...(ae.watermark || {}) };
  const wmText = document.createElement("input");
  wmText.className = "text-input";
  wmText.type = "text";
  wmText.maxLength = 80;
  wmText.value = wm.text;
  wmText.placeholder = "Ví dụ: @tenkenh";
  wmText.setAttribute("aria-label", "Nội dung watermark");
  wmText.autocomplete = "off";
  const wmFont = document.createElement("select");
  wmFont.autocomplete = "off";
  for (const f of (edStatus && edStatus.burn_fonts && edStatus.burn_fonts.length ? edStatus.burn_fonts : SUB_FONTS)) {
    const op = document.createElement("option");
    op.value = f;
    op.textContent = f;
    wmFont.appendChild(op);
  }
  wmFont.value = wm.font;
  const wmColor = document.createElement("input");
  wmColor.type = "color";
  wmColor.value = /^#[0-9a-fA-F]{6}$/.test(wm.color) ? wm.color : "#FFFFFF";
  wmColor.setAttribute("aria-label", "Màu chữ watermark");
  const wmNear = Object.entries(WA_WM_POS).map(([k, [x, y]]) => [k, Math.abs(x - wm.x) + Math.abs(y - wm.y)]).sort((a, b) => a[1] - b[1])[0][0];
  const wmPos = waOptSelect(Object.entries(WA_WM_POS).map(([k, v]) => ({ code: k, name: v[2] })), wmNear);
  wmPos.value = wmNear;
  const wmSize = waRange(5, 60, 1, Math.round(wm.size), (v) => `${v}% chiều rộng`);
  const wmOp = waRange(20, 100, 5, Math.round(wm.opacity * 100), (v) => `${v}%`);
  const wmSub = waGate(wmOn, waField("Nội dung", wmText), waField("Font", wmFont), waField("Màu chữ", wmColor), waField("Vị trí", wmPos),
                       waField("Kích thước", wmSize.el), waField("Độ đậm", wmOp.el));

  const regOn = waToggle("Che các vùng cố định (logo hoặc chữ gốc)", (ae.regions || []).length > 0);
  const regs = (ae.regions || []).map((r) => ({ ...r }));
  const regBox = document.createElement("div");
  regBox.className = "wfa-regions";
  const renderRegs = () => {
    regBox.textContent = "";
    regs.forEach((r, idx) => {
      const row = document.createElement("div");
      row.className = "wfa-row";
      const mk = (key, label) => {
        const i = document.createElement("input");
        i.className = "text-input";
        i.type = "number";
        i.min = "0";
        i.max = "100";
        i.step = "1";
        i.value = String(Math.round((r[key] || 0) * 100));
        i.setAttribute("aria-label", label);
        i.title = label;
        i.addEventListener("change", () => { r[key] = Math.min(1, Math.max(0, Number(i.value) / 100)); });
        return i;
      };
      const mode = waOptSelect([{ code: "blur", name: "Làm mờ" }, { code: "box", name: "Hộp đen" }, { code: "delogo", name: "Xoá logo" }], r.mode || "blur");
      mode.value = r.mode || "blur";
      mode.addEventListener("change", () => { r.mode = mode.value; });
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn secondary small";
      del.textContent = "Bỏ";
      del.addEventListener("click", () => { regs.splice(idx, 1); renderRegs(); });
      row.append(mk("x", "Cách trái (%)"), mk("y", "Cách trên (%)"), mk("w", "Rộng (%)"), mk("h", "Cao (%)"), mode, del);
      regBox.appendChild(row);
    });
    const add = document.createElement("button");
    add.type = "button";
    add.className = "btn secondary small";
    add.textContent = "+ Thêm vùng";
    add.disabled = regs.length >= 6;
    add.addEventListener("click", () => { regs.push({ x: 0.02, y: 0.02, w: 0.2, h: 0.1, mode: "blur" }); renderRegs(); });
    const hintR = document.createElement("div");
    hintR.className = "hint";
    hintR.textContent = "Mỗi vùng gồm 4 số (% khung hình): cách trái, cách trên, rộng, cao. Tối đa 6 vùng, che suốt video.";
    regBox.append(hintR, add);
  };
  renderRegs();
  const regSub = waGate(regOn, regBox);

  // Khung hình xuất: Reels/Shorts cần dọc 9:16, video Bilibili/YouTube thường ngang 16:9
  const fmtSel = waOptSelect([{ code: "original", name: "Giữ nguyên khung hình gốc" }, { code: "reels", name: "Dọc 9:16 (Facebook Reels, YouTube Shorts)" },
                              { code: "youtube", name: "Ngang 16:9 (YouTube)" }, { code: "square", name: "Vuông 1:1" }], ae.format || "original");
  fmtSel.value = ae.format || "original";
  const fitSel = waOptSelect([{ code: "blur", name: "Giữ đủ hình, nền làm mờ" }, { code: "crop", name: "Cắt giữa, lấp đầy khung" }, { code: "pad", name: "Viền đen" }],
                             ae.fit || "blur");
  fitSel.value = ae.fit || "blur";
  const fitField = waField("Khi khác tỉ lệ video gốc", fitSel);
  const syncFit = () => { fitField.hidden = fmtSel.value === "original"; };
  fmtSel.addEventListener("change", syncFit);
  syncFit();

  const editSub = waGate(autoOn, waField("Khung hình xuất", fmtSel), fitField, trimOn.el, trimSub, logoOn.el, logoSub, wmOn.el, wmSub, regOn.el, regSub);
  const editNote = document.createElement("div");
  editNote.className = "hint";
  const syncEdit = () => {
    autoOn.input.disabled = !(isOrig() || render.input.checked);
    editNote.textContent = (isOrig() || render.input.checked) ? "" : "Cần bật \"Dựng lại video có tiếng lồng\" ở mục Video xuất ra.";
  };
  render.input.addEventListener("change", syncEdit);
  syncEdit();
  const secEdit = add(waSection("Chỉnh sửa tự động", false, () => {
    if (!autoOn.input.checked || !(isOrig() || render.input.checked)) return "Tắt";
    const parts = [fmtSel.value !== "original" ? `khung ${WA_FRAME_NAMES[fmtSel.value]}` : "", trimOn.input.checked ? "cắt đầu/cuối" : "",
                   logoOn.input.checked ? "logo" : "", wmOn.input.checked ? "watermark" : "", regOn.input.checked ? `che ${regs.length} vùng` : ""].filter(Boolean);
    return parts.length ? parts.join(", ") : "Bật nhưng chưa chọn gì";
  }));
  secEdit.body.append(autoOn.el, editNote, editSub);
  box.insertBefore(secEdit.el, secVideo.el.nextSibling);
  return { autoOn, fmtSel, fitSel, trimOn, trimStart, trimEnd, logoOn, logoPos, logoSize, logoOp, wmOn, wm, wmText, wmFont, wmColor, wmPos, wmSize, wmOp, regOn, regs, syncEdit, sec: secEdit };
}

