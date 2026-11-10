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
    op.textContent = subFontText(f);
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
  const boxSub = waGate(hasBox, waField("Màu nền hộp", cBox, true), waField("Độ đậm nền hộp", boxOp.el, true));
  colors.removeChild(colors.lastChild);          // màu nền hộp chỉ hỏi khi bật nền hộp
  const styleBox = document.createElement("div");
  styleBox.className = "wfa-stylebody";
  styleBox.append(waField("Font", fontSel, true), waField("Màu chữ và viền", colors, true), waField("Cỡ chữ", size.el, true), waField("Độ dày viền", outline.el, true),
                  bold.el, hasBox.el, boxSub, waField("Vị trí", posSel, true), waField("Cách mép", margin.el, true));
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
  coverFixed.append(waField("Vị trí phụ đề gốc", coverPos, true), waField("Chiều cao dải che", coverH.el, true));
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

// Khung demo để vẽ các vùng che cố định bằng kéo thả (thay cho ô nhập % khung hình). `regs` được sửa tại chỗ: mỗi phần tử {x, y, w, h, mode}
// theo tỉ lệ 0..1 của khung hình gốc. Kéo trên nền để vẽ vùng mới, kéo vùng để dời, kéo núm góc dưới phải để đổi cỡ.
// Mỗi lần đổi bắn sự kiện `change` nổi lên `box` để dòng tóm tắt của mục cập nhật.
const WA_REGION_MAX = 6, WA_REGION_MIN = 0.02;
// Cắt khung hình: khung giữ lại mặc định (bỏ một viền mỏng quanh hình) và cỡ tối thiểu mỗi chiều (khớp EditCrop ở server)
const WA_CROP_DEFAULT = { x: 0.04, y: 0.04, w: 0.92, h: 0.92 }, WA_CROP_MIN = 0.2;
const WA_REGION_ASPECTS = [["Dọc 9:16", 9 / 16], ["Ngang 16:9", 16 / 9], ["Vuông 1:1", 1]];

// `opts.crop`: chế độ cắt khung hình (AutoEdit.crop): đúng MỘT khung là vùng GIỮ LẠI, phần ngoài tô tối; kéo trên nền thì vẽ lại khung đó.
function waRegionEditor(regs, opts = {}) {
  const isCrop = !!opts.crop;
  const max = isCrop ? 1 : WA_REGION_MAX;
  const box = document.createElement("div");
  box.className = "wfa-regions";
  const sample = (wa.kho || []).find((i) => i.has_thumb);          // ảnh bìa của một video trong Kho làm nền cho dễ canh
  let aspect = sample && sample.width && sample.height ? sample.width / sample.height : 9 / 16;
  let selected = regs.length ? 0 : -1;

  const bar = document.createElement("div");
  bar.className = "wfa-rg-bar";
  const aspectBtns = WA_REGION_ASPECTS.map(([label, ratio]) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn secondary small";
    b.textContent = label;
    b.addEventListener("click", () => { aspect = ratio; paint(); });
    return [b, ratio];
  });
  const barLabel = document.createElement("span");
  barLabel.className = "hint";
  barLabel.textContent = "Tỉ lệ khung demo:";
  bar.append(barLabel, ...aspectBtns.map(([b]) => b));

  const stage = document.createElement("div");
  stage.className = "wfa-rg-stage";
  stage.setAttribute("role", "application");
  stage.setAttribute("aria-label", isCrop ? "Khung demo để kéo thả vùng giữ lại khi cắt khung hình" : "Khung demo để kéo thả vùng che");
  if (sample) {
    const img = document.createElement("img");
    img.className = "wfa-rg-img";
    img.alt = "";
    img.draggable = false;
    img.referrerPolicy = "no-referrer";
    img.src = `/api/library/${sample.id}/thumb`;
    stage.appendChild(img);
  } else {
    const ph = document.createElement("span");
    ph.className = "wfa-rg-ph";
    ph.textContent = "Khung demo (chưa có video trong Kho để lấy ảnh mẫu)";
    stage.appendChild(ph);
  }

  const detail = document.createElement("div");
  detail.className = "wfa-row wfa-rg-detail";
  const hint = document.createElement("div");
  hint.className = "hint";
  hint.textContent = isCrop
    ? "Khung sáng là phần GIỮ LẠI, phần tối bên ngoài bị cắt bỏ (logo góc, chữ ở viền...). Kéo trên nền để vẽ lại khung, kéo khung để dời, kéo núm vuông ở góc dưới phải để đổi cỡ."
    : `Kéo trên khung để vẽ vùng cần che. Kéo vùng để dời, kéo núm vuông ở góc dưới phải để đổi cỡ. Tối đa ${WA_REGION_MAX} vùng, che suốt video.`;
  box.append(bar, stage, detail, hint);

  const notify = () => box.dispatchEvent(new Event("change", { bubbles: true }));
  const clamp01 = (v) => Math.min(1, Math.max(0, v));

  function paintDetail() {
    detail.textContent = "";
    const r = regs[selected];
    if (isCrop) {
      const info = document.createElement("span");
      info.className = "hint";
      info.textContent = r ? `Giữ lại ${Math.round(r.w * 100)}% chiều rộng × ${Math.round(r.h * 100)}% chiều cao (cách trái ${Math.round(r.x * 100)}%, cách trên ${Math.round(r.y * 100)}%)` : "Chưa có khung giữ lại.";
      const reset = document.createElement("button");
      reset.type = "button";
      reset.className = "btn secondary small";
      reset.textContent = "Đặt lại";
      reset.addEventListener("click", () => { regs.splice(0, regs.length, { ...WA_CROP_DEFAULT }); selected = 0; paint(); notify(); });
      detail.append(info, reset);
      return;
    }
    if (!r) {
      const none = document.createElement("span");
      none.className = "hint";
      none.textContent = regs.length ? "Bấm vào một vùng để chọn." : "Chưa có vùng nào.";
      detail.appendChild(none);
      return;
    }
    const name = document.createElement("b");
    name.textContent = `Vùng ${selected + 1}`;
    const mode = waOptSelect([{ code: "blur", name: "Làm mờ" }, { code: "box", name: "Hộp đen" }, { code: "delogo", name: "Xoá logo" }], r.mode || "blur");
    mode.value = r.mode || "blur";
    mode.setAttribute("aria-label", "Cách che vùng đang chọn");
    mode.addEventListener("change", () => { r.mode = mode.value; notify(); });
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn secondary small";
    del.textContent = "Bỏ vùng này";
    del.addEventListener("click", () => { regs.splice(selected, 1); selected = Math.min(selected, regs.length - 1); paint(); notify(); });
    detail.append(name, mode, del);
  }

  function paintRegions() {
    for (const el of stage.querySelectorAll(".wfa-rg")) el.remove();
    regs.forEach((r, idx) => {
      const el = document.createElement("div");
      el.className = "wfa-rg" + (isCrop ? " is-crop" : idx === selected ? " is-sel" : "");
      el.dataset.idx = String(idx);
      el.dataset.mode = isCrop ? "crop" : r.mode || "blur";
      el.style.left = `${r.x * 100}%`;
      el.style.top = `${r.y * 100}%`;
      el.style.width = `${r.w * 100}%`;
      el.style.height = `${r.h * 100}%`;
      const tag = document.createElement("span");
      tag.className = "wfa-rg-n";
      tag.textContent = isCrop ? "Giữ lại" : String(idx + 1);
      const grip = document.createElement("span");
      grip.className = "wfa-rg-grip";
      grip.dataset.grip = "1";
      el.append(tag, grip);
      stage.appendChild(el);
    });
  }

  function paint() {
    stage.style.aspectRatio = String(aspect);
    for (const [b, ratio] of aspectBtns) b.setAttribute("aria-pressed", Math.abs(ratio - aspect) < 0.01 ? "true" : "false");
    paintRegions();
    paintDetail();
  }

  // Kéo thả bằng pointer events: một thao tác tại một thời điểm (`drag`), toạ độ quy về tỉ lệ 0..1 của khung
  let drag = null;
  const point = (e) => {
    const b = stage.getBoundingClientRect();
    return [clamp01((e.clientX - b.left) / b.width), clamp01((e.clientY - b.top) / b.height)];
  };
  stage.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    const [px, py] = point(e);
    const regEl = e.target.closest ? e.target.closest(".wfa-rg") : null;
    if (regEl) {
      const idx = Number(regEl.dataset.idx), r = regs[idx];
      selected = idx;
      drag = { kind: e.target.dataset && e.target.dataset.grip ? "resize" : "move", r, px, py, x: r.x, y: r.y, w: r.w, h: r.h };
    } else if (regs.length < max || isCrop) {
      const r = { x: px, y: py, w: 0, h: 0, mode: "blur" };
      const prev = isCrop ? regs.splice(0, regs.length) : [];         // cắt khung: vẽ lại thay khung cũ (bấm nhầm thì trả lại khung cũ)
      regs.push(r);
      selected = regs.length - 1;
      drag = { kind: "draw", r, px, py, prev };
    } else {
      toast(`Tối đa ${WA_REGION_MAX} vùng. Bỏ bớt một vùng rồi vẽ tiếp.`);
      return;
    }
    try { stage.setPointerCapture(e.pointerId); } catch { /* trình duyệt không hỗ trợ: kéo ra ngoài khung có thể mất sự kiện */ }
    e.preventDefault();
    paint();
  });
  stage.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const [px, py] = point(e), r = drag.r;
    if (drag.kind === "draw") {
      r.x = Math.min(drag.px, px);
      r.y = Math.min(drag.py, py);
      r.w = Math.abs(px - drag.px);
      r.h = Math.abs(py - drag.py);
    } else if (drag.kind === "move") {
      r.x = Math.min(1 - r.w, Math.max(0, drag.x + px - drag.px));
      r.y = Math.min(1 - r.h, Math.max(0, drag.y + py - drag.py));
    } else {
      r.w = Math.min(1 - r.x, Math.max(WA_REGION_MIN, drag.w + px - drag.px));
      r.h = Math.min(1 - r.y, Math.max(WA_REGION_MIN, drag.h + py - drag.py));
    }
    paintRegions();
  });
  const finish = () => {
    if (!drag) return;
    const r = drag.r, drew = drag.kind === "draw", prev = drag.prev || [];
    drag = null;
    const minSize = isCrop ? WA_CROP_MIN : WA_REGION_MIN;
    if (drew && (r.w < WA_REGION_MIN || r.h < WA_REGION_MIN)) {          // chỉ bấm chứ không kéo: bỏ vùng rỗng
      regs.splice(regs.indexOf(r), 1);
      regs.push(...prev);
      selected = Math.min(Math.max(selected, 0), regs.length - 1);
    } else if (isCrop) {                                                  // khung giữ lại tối thiểu 20% mỗi chiều (server từ chối nhỏ hơn)
      r.w = Math.min(1 - r.x, Math.max(minSize, r.w));
      r.h = Math.min(1 - r.y, Math.max(minSize, r.h));
      r.x = Math.min(r.x, 1 - r.w);
      r.y = Math.min(r.y, 1 - r.h);
    }
    paint();
    notify();
  };
  stage.addEventListener("pointerup", finish);
  stage.addEventListener("pointercancel", finish);

  paint();
  return box;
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
  const trimSub = waGate(trimOn, waField("Cắt bỏ ở đầu (giây)", trimStart, true), waField("Cắt bỏ ở cuối (giây)", trimEnd, true));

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
  const logoSub = waGate(logoOn, logoNote, waField("Vị trí", logoPos, true), waField("Kích thước", logoSize.el, true), waField("Độ đậm", logoOp.el, true));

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
    op.textContent = subFontText(f);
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
  const wmSub = waGate(wmOn, waField("Nội dung", wmText), waField("Font", wmFont, true), waField("Màu chữ", wmColor, true), waField("Vị trí", wmPos, true),
                       waField("Kích thước", wmSize.el, true), waField("Độ đậm", wmOp.el, true));

  const regOn = waToggle("Che các vùng cố định (logo hoặc chữ gốc)", (ae.regions || []).length > 0);
  const regs = (ae.regions || []).map((r) => ({ ...r }));
  const regSub = waGate(regOn, waRegionEditor(regs));

  // Cắt khung hình (crop): giữ một vùng, bỏ phần ngoài (logo góc, chữ ở viền); chạy sau che vùng, trước đổi khung hình xuất
  const cropOn = waToggle("Cắt khung hình (chỉ giữ một vùng, bỏ viền và logo ở góc)", !!ae.crop);
  const crops = ae.crop ? [{ x: ae.crop.x, y: ae.crop.y, w: ae.crop.w, h: ae.crop.h }] : [{ ...WA_CROP_DEFAULT }];
  const cropScale = waToggle("Phóng phần giữ lại về cỡ khung gốc (giữ độ phân giải, ví dụ vẫn 1080p)", !ae.crop || ae.crop.scale !== false);
  const cropScaleNote = document.createElement("div");
  cropScaleNote.className = "hint";
  cropScaleNote.textContent = "Cắt khung hình luôn mã hoá lại video. Khi chọn khung hình xuất khác \"Giữ nguyên\", phần giữ lại được đưa vào khung đó nên ô phóng không còn tác dụng.";
  const cropSub = waGate(cropOn, waRegionEditor(crops, { crop: true }), cropScale.el, cropScaleNote);

  // Khung hình xuất: Reels/Shorts cần dọc 9:16, video Bilibili/YouTube thường ngang 16:9
  const fmtSel = waOptSelect([{ code: "original", name: "Giữ nguyên khung hình gốc" }, { code: "reels", name: "Dọc 9:16 (Facebook Reels, YouTube Shorts)" },
                              { code: "youtube", name: "Ngang 16:9 (YouTube)" }, { code: "square", name: "Vuông 1:1" }], ae.format || "original");
  fmtSel.value = ae.format || "original";
  const fitSel = waOptSelect([{ code: "blur", name: "Giữ đủ hình, nền làm mờ" }, { code: "crop", name: "Cắt giữa, lấp đầy khung" }, { code: "pad", name: "Viền đen" }],
                             ae.fit || "blur");
  fitSel.value = ae.fit || "blur";
  const fitField = waField("Khi khác tỉ lệ video gốc", fitSel, true);
  const syncFit = () => { fitField.hidden = fmtSel.value === "original"; };
  fmtSel.addEventListener("change", syncFit);
  syncFit();

  const regNote = document.createElement("div");
  regNote.className = "hint";
  regNote.textContent = "Video nào đã lưu vùng che theo vật thể (tab Chỉnh sửa, nút \"Lưu vùng theo vật thể cho video này\") thì các vùng đó được che thêm khi quy trình chạy video ấy, tối đa 6 vùng cả hai loại.";
  const editSub = waGate(autoOn, waField("Khung hình xuất", fmtSel, true), fitField, trimOn.el, trimSub, cropOn.el, cropSub, logoOn.el, logoSub, wmOn.el, wmSub, regOn.el, regSub, regNote);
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
                   cropOn.input.checked ? "cắt khung hình" : "", logoOn.input.checked ? "logo" : "", wmOn.input.checked ? "watermark" : "", regOn.input.checked ? `che ${regs.length} vùng` : ""].filter(Boolean);
    return parts.length ? parts.join(", ") : "Bật nhưng chưa chọn gì";
  }));
  secEdit.body.append(autoOn.el, editNote, editSub);
  box.insertBefore(secEdit.el, secVideo.el.nextSibling);
  return { autoOn, fmtSel, fitSel, trimOn, trimStart, trimEnd, cropOn, crops, cropScale, logoOn, logoPos, logoSize, logoOp, wmOn, wm, wmText, wmFont, wmColor, wmPos, wmSize, wmOp, regOn, regs, syncEdit, sec: secEdit };
}

