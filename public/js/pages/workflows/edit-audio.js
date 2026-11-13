// Quy trình theo lịch, khung chỉnh sửa: các mục về tiếng và chữ (giọng đọc, phụ đề .srt, dịch, tiếng gốc).

// Tên hiển thị của một giọng trong danh sách `/api/dub/voices`: VieNeu đã có nhãn ("Adam bựa (VieNeu)"), giọng edge-tts chỉ có mã
// (vi-VN-NamMinhNeural) nên lấy phần tên và ghi nguồn. `v` có thể chỉ là {name} khi giọng đã lưu không còn trong danh sách.
function waVoiceText(v) {
  if (!v || !v.name) return "";
  if (v.label) return v.label;
  if (v.name.startsWith("vieneu:")) return `${v.name.slice(7)} (VieNeu)`;
  return `${v.name.split("-").pop().replace(/Neural$/, "")} (Edge)`;
}

// Mục 2. Giọng đọc
function waEditVoice(ctx) {
  const { w, o, add } = ctx;
  const { chosenLangs } = ctx.general;
  const genderBox = document.createElement("div");
  genderBox.className = "seg";
  const gname = `wa-gender-${w.id}`;
  const genderInputs = {};
  for (const [v, label] of [["Female", "Nữ"], ["Male", "Nam"]]) {
    const lab = document.createElement("label");
    const inp = document.createElement("input");
    inp.type = "radio";
    inp.name = gname;
    inp.value = v;
    inp.checked = (o.gender || "Female") === v;
    const sp = document.createElement("span");
    sp.textContent = label;
    lab.append(inp, sp);
    genderBox.appendChild(lab);
    genderInputs[v] = inp;
  }
  const rate = waRange(-30, 30, 5, o.rate || 0, (v) => `${v > 0 ? "+" : ""}${v}%`);
  const autoGender = waToggle("Tự nhận dạng giọng nam/nữ của người nói trong video gốc", !!o.auto_gender);
  const multiVoice = waToggle("Mỗi người nói một giọng (nam/nữ theo từng dòng)", o.multi_voice !== false);
  const autoHint = document.createElement("div");
  autoHint.className = "hint";
  autoHint.textContent = "Nghe cao độ giọng nói gốc để chọn giọng đọc cùng giới; giọng mặc định ở trên chỉ dùng khi không đoán chắc được. Giọng riêng từng ngôn ngữ bị tắt (lấy giọng mặc định của giới tính nghe được).";

  const voices = { ...(o.voices || {}) };
  const useVoices = waToggle("Chọn giọng riêng cho từng ngôn ngữ", Object.keys(voices).length > 0 && !o.auto_gender);
  const voiceBox = document.createElement("div");
  voiceBox.className = "wfa-voices";
  const renderVoices = () => {
    voiceBox.textContent = "";
    if (!wa.voices) {
      const n = document.createElement("div");
      n.className = "hint";
      n.textContent = "Đang tải danh sách giọng...";
      voiceBox.appendChild(n);
      return;
    }
    for (const code of chosenLangs()) {
      const row = document.createElement("label");
      row.className = "wfa-row";
      const lab = document.createElement("span");
      lab.className = "wfa-voice-l";
      lab.textContent = typeof langLabel === "function" ? langLabel(code) : code;
      const sel = document.createElement("select");
      sel.autocomplete = "off";
      const auto = document.createElement("option");
      auto.value = "";
      auto.textContent = "Tự chọn theo giọng nam/nữ";
      sel.appendChild(auto);
      const list = wa.voices[code] || [];
      const cur = voices[code];
      if (cur && !list.some((v) => v.name === cur)) {          // chưa tải được danh sách: vẫn giữ giọng đang đặt
        const op = document.createElement("option");
        op.value = cur;
        op.textContent = cur;
        sel.appendChild(op);
      }
      for (const v of list) {
        const op = document.createElement("option");
        op.value = v.name;
        op.textContent = `${v.label || v.name} (${v.gender === "Female" ? "nữ" : "nam"})`;
        sel.appendChild(op);
      }
      sel.value = cur || "";
      sel.addEventListener("change", () => { if (sel.value) voices[code] = sel.value; else delete voices[code]; });
      row.append(lab, sel);
      voiceBox.appendChild(row);
    }
  };
  const voicesSub = waGate(useVoices, voiceBox);
  useVoices.input.addEventListener("change", () => { if (useVoices.input.checked) { renderVoices(); waLoadVoices().then(renderVoices); } });
  if (useVoices.input.checked) { renderVoices(); waLoadVoices().then(renderVoices); }
  // Tự nhận dạng thì giọng riêng (chọn cho một giới tính) không còn đúng: tắt và khoá công tắc đó
  const syncAuto = () => {
    if (autoGender.input.checked) { useVoices.input.checked = false; useVoices.input.dispatchEvent(new Event("change")); }
    useVoices.input.disabled = autoGender.input.checked;
    multiVoice.input.disabled = !autoGender.input.checked;       // tách giọng theo người nói cần tự nhận dạng giọng
  };
  autoGender.input.addEventListener("change", syncAuto);
  syncAuto();
  // Nút Nữ/Nam chỉ chọn GIỚI TÍNH; giọng cụ thể mặc định do server chọn (VieNeu cho tiếng Việt khi có, không thì giọng edge-tts đầu tiên của giới đó).
  // Ngay dưới nút có ô chọn giọng cho từng ngôn ngữ (chỉ liệt kê giọng của giới đang chọn; "Mặc định: <tên>" = để server chọn) nên người dùng thấy "Nam" là ai
  // và đổi được. Ô này dùng chung `voices` với mục "Chọn giọng riêng cho từng ngôn ngữ" ở dưới: chọn một giọng thì tự bật công tắc đó (không bật thì không được lưu).
  // Tự nhận dạng: giọng phụ thuộc người nói nên chỉ ghi tên giọng của cả hai giới, không chọn ở đây.
  const voiceNow = document.createElement("div");
  voiceNow.className = "wfa-voices";
  let dangChon = false;                                          // đang xử lý thay đổi từ chính ô chọn giọng: không dựng lại ô (mất tiêu điểm bàn phím)
  const voiceFor = (code, gender) => {
    const list = (wa.voices && wa.voices[code]) || [];
    // tự nhận dạng: giọng của từng giới lấy từ `voices_by` đã lưu (đổi ở Cài đặt khi tạo quy trình), không có thì mặc định của server
    const own = autoGender.input.checked ? ((o.voices_by || {})[gender] || {})[code] : useVoices.input.checked ? voices[code] : "";
    return waVoiceText(own ? list.find((x) => x.name === own) || { name: own } : list.find((x) => x.default && x.gender === gender));
  };
  // Giữ công tắc "Chọn giọng riêng" khớp với `voices` sau khi ô chọn ở "Giọng mặc định" đổi nó: có giọng riêng mà công tắc tắt thì bật (không bật thì không được lưu),
  // hết giọng riêng (chọn lại "Mặc định") thì tắt (bật mà không chọn gì thì tóm tắt ghi sai); công tắc đang bật thì vẽ lại danh sách giọng riêng cho khớp.
  const dongBoGiongRieng = () => {
    const co = Object.keys(voices).length > 0;
    if (co !== useVoices.input.checked) { useVoices.input.checked = co; useVoices.input.dispatchEvent(new Event("change", { bubbles: true })); }   // handler của công tắc tự vẽ lại danh sách
    else if (co) renderVoices();
  };
  const renderVoiceNow = () => {
    if (dangChon) return;
    voiceNow.textContent = "";
    const line = (text) => { const d = document.createElement("div"); d.className = "hint"; d.textContent = text; voiceNow.appendChild(d); };
    if (!wa.voices) return line("Đang tải tên giọng...");
    const gender = genderInputs.Male.checked ? "Male" : "Female";
    const gioiVi = gender === "Male" ? "nam" : "nữ";
    for (const code of chosenLangs()) {
      const lab = typeof langLabel === "function" ? langLabel(code) : code;
      const list = wa.voices[code] || [];
      if (autoGender.input.checked) {
        const one = (g) => voiceFor(code, g) || (list.length ? "chưa có giọng" : "không lấy được danh sách giọng");
        line(`${lab} · Nữ: ${one("Female")} · Nam: ${one("Male")}`);
        continue;
      }
      const row = document.createElement("label");
      row.className = "wfa-row";
      const l = document.createElement("span");
      l.className = "wfa-voice-l";
      l.textContent = lab;
      const sel = document.createElement("select");
      sel.autocomplete = "off";
      sel.setAttribute("aria-label", `Giọng ${gioiVi} cho ${lab}`);
      const mac = list.find((x) => x.default && x.gender === gender);
      const auto = document.createElement("option");
      auto.value = "";
      auto.textContent = mac ? `Mặc định: ${waVoiceText(mac)}` : list.length ? "Mặc định (chưa có giọng)" : "Mặc định (không lấy được danh sách giọng)";
      sel.appendChild(auto);
      const cur = useVoices.input.checked ? voices[code] : "";
      const cac = list.filter((x) => x.gender === gender);
      if (cur && !cac.some((x) => x.name === cur)) cac.push(list.find((x) => x.name === cur) || { name: cur });   // giọng đã lưu không thuộc giới này hoặc chưa có trong danh sách: vẫn hiện để không mất
      for (const v of cac) {
        const op = document.createElement("option");
        op.value = v.name;
        op.textContent = waVoiceText(v);
        sel.appendChild(op);
      }
      sel.value = cur || "";
      sel.addEventListener("change", () => {
        if (sel.value) voices[code] = sel.value; else delete voices[code];
        dangChon = true;
        try { dongBoGiongRieng(); } finally { dangChon = false; }
      });
      row.append(l, sel);
      voiceNow.appendChild(row);
    }
  };
  const genderWrap = document.createElement("div");
  genderWrap.append(genderBox, voiceNow);
  const secVoice = add(waSection("Giọng đọc", false, () => {
    const picks = chosenLangs(), male = genderInputs.Male.checked;
    // tóm tắt khi mục đang gập: một ngôn ngữ thì ghi luôn tên giọng ("Nam · Adam bựa (VieNeu) · 0%")
    const name = !autoGender.input.checked && picks.length === 1 ? voiceFor(picks[0], male ? "Male" : "Female") : "";
    const who = autoGender.input.checked ? "Theo người nói" : male ? "Nam" : "Nữ";
    return [name ? `${who} · ${name}` : who, `${Number(rate.input.value) > 0 ? "+" : ""}${rate.input.value}%`, useVoices.input.checked ? "giọng riêng từng ngôn ngữ" : ""].filter(Boolean).join(" · ");
  }));
  secVoice.body.append(autoGender.el, autoHint, multiVoice.el, waField("Giọng mặc định", genderWrap, true), waField("Tốc độ đọc", rate.el, true), useVoices.el, voicesSub);
  // Đổi giới tính thì giọng riêng đã chọn cho giới kia không còn đúng: bỏ những giọng khác giới (giọng chưa biết giới vì danh sách chưa tải thì giữ)
  genderBox.addEventListener("change", () => {
    const g = genderInputs.Male.checked ? "Male" : "Female";
    let bo = false;
    for (const code of Object.keys(voices)) {
      const v = ((wa.voices && wa.voices[code]) || []).find((x) => x.name === voices[code]);
      if (v && v.gender !== g) { delete voices[code]; bo = true; }
    }
    if (bo) dongBoGiongRieng();
  });
  // change nổi bọt từ nút Nữ/Nam, công tắc và ô chọn giọng riêng (các ô đó đã tự cập nhật `voices` trước khi sự kiện lên tới đây); bỏ qua change của chính ô chọn
  // giọng ở trên để khỏi dựng lại nó giữa lúc đang chọn. Ngôn ngữ nằm ở mục khác nên nghe riêng.
  secVoice.body.addEventListener("change", (e) => { if (!voiceNow.contains(e.target)) renderVoiceNow(); });
  for (const i of ctx.general.langInputs) i.addEventListener("change", () => { renderVoiceNow(); secVoice.refresh(); });
  renderVoiceNow();
  waLoadVoices().then(() => { renderVoiceNow(); secVoice.refresh(); });      // danh sách giọng tải một lần cho cả trang (cần mạng); tải xong thì điền tên giọng
  return { genderInputs, autoGender, multiVoice, rate, voices, useVoices, renderVoices, sec: secVoice };
}

// Mục 4. Phụ đề .srt
function waEditSrt(ctx) {
  const { o, add } = ctx;
  const srt = waToggle("Xuất file phụ đề .srt cho từng ngôn ngữ", o.export_srt !== false);
  const fb = waToggle("Đặt tên theo chuẩn Facebook (vi_VN)", o.srt_facebook);
  const srtSub = waGate(srt, fb.el);
  const secSrt = add(waSection("Phụ đề .srt", false, () => (!srt.input.checked ? "Không xuất" : fb.input.checked ? "Xuất, tên kiểu Facebook" : "Xuất")));
  secSrt.body.append(srt.el, srtSub);
  return { srt, fb, sec: secSrt };
}

// Mục 5. Dịch
function waEditTranslate(ctx) {
  const { o, add } = ctx;
  const hasStyle = waToggle("Dịch theo thể loại hoặc ghi chú riêng", !!(o.genre || o.style_note));
  const genre = document.createElement("select");
  genre.autocomplete = "off";
  const none = document.createElement("option");
  none.value = "";
  none.textContent = "Chung (không chọn thể loại)";
  genre.appendChild(none);
  for (const g of typeof genreList !== "undefined" && genreList ? genreList : []) {
    const op = document.createElement("option");
    op.value = g.code;
    op.textContent = g.label;
    genre.appendChild(op);
  }
  genre.value = o.genre || "";
  const note = document.createElement("input");
  note.className = "text-input";
  note.type = "text";
  note.maxLength = 300;
  note.value = o.style_note || "";
  note.placeholder = "Ghi chú cách dịch (xưng hô, tên nhân vật giữ nguyên...)";
  note.setAttribute("aria-label", "Ghi chú cách dịch");
  note.autocomplete = "off";
  const styleSub = waGate(hasStyle, waField("Thể loại", genre), waField("Ghi chú cách dịch", note));
  const secTr = add(waSection("Dịch", false, () => (hasStyle.input.checked ? (genre.selectedOptions[0].textContent || "") + (note.value.trim() ? " + ghi chú" : "") : "Dịch chung")));
  secTr.body.append(hasStyle.el, styleSub);
  return { hasStyle, genre, note, sec: secTr };
}

// Mục 6. Tiếng gốc
function waEditAudio(ctx) {
  const { o, add } = ctx;
  const { langs, langInputs, chosenLangs } = ctx.general;
  const { useVoices, renderVoices } = ctx.voice;
  const keepOrig = waToggle("Giữ tiếng gốc nhỏ phía sau giọng lồng", (o.orig_volume || 0) > 0);
  const orig = waRange(5, 60, 5, Math.max(5, Math.round((o.orig_volume || 0.2) * 100)), (v) => `${v}%`);
  const duck = waToggle("Tự hạ tiếng gốc khi có giọng đọc", o.duck !== false);
  const origSub = waGate(keepOrig, waField("Âm lượng tiếng gốc", orig.el), duck.el);
  const viKeep = waToggle("Video gốc tiếng Việt: giữ tiếng gốc làm tiếng mặc định", o.vi_keep !== false);
  const viDefault = document.createElement("select");
  viDefault.autocomplete = "off";
  viDefault.setAttribute("aria-label", "Tiếng lồng mặc định");
  const syncViDefault = () => {
    const keep = viDefault.value || o.vi_default || "";
    viDefault.textContent = "";
    const auto = document.createElement("option");
    auto.value = "";
    auto.textContent = "Tự chọn (ngôn ngữ đầu tiên không phải tiếng Việt)";
    viDefault.appendChild(auto);
    for (const code of chosenLangs()) {
      if (code === "vi") continue;
      const op = document.createElement("option");
      op.value = code;
      op.textContent = (langs.find((l) => l.code === code) || {}).name || code;
      viDefault.appendChild(op);
    }
    viDefault.value = [...viDefault.options].some((op) => op.value === keep) ? keep : "";
  };
  const viSub = document.createElement("div");
  viSub.className = "wfa-sub";
  viSub.appendChild(waField("Tiếng lồng làm mặc định", viDefault));
  const syncVi = () => { viSub.hidden = viKeep.input.checked; };
  viKeep.input.addEventListener("change", syncVi);
  syncVi();
  for (const i of langInputs) i.addEventListener("change", () => { syncViDefault(); if (useVoices.input.checked) renderVoices(); });
  syncViDefault();
  const secOrig = add(waSection("Tiếng gốc", false, () =>
    [keepOrig.input.checked ? `Giữ nhỏ ${orig.input.value}%${duck.input.checked ? ", tự hạ" : ""}` : "Bỏ tiếng gốc", viKeep.input.checked ? "" : "video tiếng Việt dùng tiếng lồng"].filter(Boolean).join(" · ")));
  secOrig.body.append(keepOrig.el, origSub, viKeep.el, viSub);
  return { keepOrig, orig, duck, viKeep, viDefault, sec: secOrig };
}

