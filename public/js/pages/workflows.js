/* Trang Lịch, phần "Quy trình theo lịch": nhiều quy trình, mỗi cái có nguồn video và lịch riêng (backend/services/workflows.py).
   Tuỳ chọn xử lý (ngôn ngữ, giọng...) được lưu từ tab Quy trình; ở đây xem, đặt nguồn, lịch, chạy ngay, huỷ, xoá. */

const wa = { list: [], ready: null, kho: [], timer: null, editing: new Set(), voices: null };

const WA_STATUS = { queued: "đang chờ", preparing: "đang chuẩn bị", running: "đang lồng tiếng", done: "xong", error: "lỗi", paused: "tạm dừng", cancelled: "đã huỷ", skipped: "bỏ qua" };
const WA_MODES = { after_crawl: "Sau khi tab Lịch lấy video xong", interval: "Cứ sau một khoảng", daily: "Hằng ngày vào giờ" };

async function waLoad() {
  let d;
  try {
    const res = await fetch("/api/workflows");
    d = await jsonOrEmpty(res);
    if (!res.ok) return;
  } catch { return; }
  wa.list = d.workflows;
  wa.ready = d.ready;
  waRender();
  clearTimeout(wa.timer);
  if (wa.list.some((w) => w.run && w.run.status === "running")) wa.timer = setTimeout(waLoad, 2000);
}

// Danh sách nền tảng và kênh trong Kho (cùng cách gọi tên với tab Kho) để chọn nguồn
async function waLoadKho() {
  try {
    const res = await fetch("/api/library");
    const d = await jsonOrEmpty(res);
    wa.kho = res.ok ? (d.items || []).filter((i) => !i.missing) : [];
  } catch { wa.kho = []; }
}

// Danh sách giọng đọc theo ngôn ngữ (edge-tts, cần mạng); lỗi thì chỉ cho giữ giọng đang đặt hoặc để tự chọn
async function waLoadVoices() {
  if (wa.voices) return wa.voices;
  try {
    const res = await fetch("/api/dub/voices");
    wa.voices = res.ok ? await res.json() : {};
  } catch { wa.voices = {}; }
  return wa.voices;
}

function waSourceOptions(selected) {
  const plats = new Map(), chans = new Map();
  for (const i of wa.kho) {
    const p = i.platform || "Khác", c = `${p}/${i.channel || "Không rõ kênh"}`;
    plats.set(p, (plats.get(p) || 0) + 1);
    chans.set(c, (chans.get(c) || 0) + 1);
  }
  for (const s of selected) if (!plats.has(s) && !chans.has(s)) (s.includes("/") ? chans : plats).set(s, 0);   // nguồn đã chọn nhưng Kho không còn
  const byName = (a, b) => a[0].localeCompare(b[0], "vi", { sensitivity: "base" });
  return [...[...plats].sort(byName).map(([k, n]) => ({ key: k, label: `Tất cả ${k}`, n })),
          ...[...chans].sort(byName).map(([k, n]) => ({ key: k, label: k.replace("/", " / "), n }))];
}

function waScheduleText(w) {
  const s = w.schedule;
  if (!s.enabled) return "Chỉ chạy tay";
  const t = s.mode === "after_crawl" ? "Sau khi lấy video xong" : s.mode === "daily" ? `Hằng ngày lúc ${s.at}` : `Mỗi ${s.every_hours} giờ`;
  return s.next_run ? `${t} · lần tới ${timeLabel(s.next_run)}` : t;
}

function waRunBlock(w) {
  const run = w.run || (w.history && w.history[0]) || null;
  if (!run) return null;
  const box = document.createElement("div");
  box.className = "wfa-run";
  const running = run.status === "running";
  const head = document.createElement("div");
  head.className = "wfa-meta";
  const when = timeLabel(run.started_at);
  const how = run.trigger === "auto" ? "tự động" : "thủ công";
  const counts = [`xong ${run.ok}`, run.failed ? `lỗi ${run.failed}` : "", run.skipped ? `bỏ qua ${run.skipped}` : ""].filter(Boolean).join(", ");
  head.textContent = running ? `Đang chạy (${how}, bắt đầu ${when})` : `Lần chạy gần nhất (${how}, ${when}): ${WA_STATUS[run.status] || run.status} · ${counts}`;
  box.appendChild(head);
  if (running && run.items.length) {
    const settled = run.items.filter((i) => ["done", "error", "paused", "cancelled", "skipped"].includes(i.status)).length;
    const track = document.createElement("div");
    track.className = "wfa-progress";
    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", String(run.items.length));
    track.setAttribute("aria-valuenow", String(settled));
    const fill = document.createElement("i");
    fill.style.width = `${Math.round((settled / run.items.length) * 100)}%`;
    track.appendChild(fill);
    box.appendChild(track);
  }
  const shown = running ? run.items : run.items.filter((i) => i.status !== "done");   // lần đã xong chỉ liệt kê video lỗi/bỏ qua
  for (const i of shown) {
    const row = document.createElement("div");
    row.className = "sc-item";
    const logo = logoEl(i.platform);
    if (logo) row.appendChild(logo);
    const name = document.createElement("b");
    name.textContent = i.title || "(Không có tiêu đề)";
    const st = document.createElement("span");
    st.className = "sc-st";
    const pct = i.status === "running" && i.percent ? ` ${Math.round(i.percent)}%` : "";
    st.textContent = `${WA_STATUS[i.status] || i.status}${pct}`;
    row.append(name, st);
    const sub = i.status === "error" ? i.error : i.status === "preparing" || i.status === "running" ? i.stage : "";
    if (sub) {
      const s = document.createElement("div");
      s.className = "sc-sub hint";
      s.textContent = sub;
      row.appendChild(s);
    }
    box.appendChild(row);
  }
  if (run.error) {
    const e = document.createElement("div");
    e.className = "error";
    e.style.display = "block";
    e.textContent = run.error;
    box.appendChild(e);
  }
  return box;
}

function waToggle(label, checked) {
  const lab = document.createElement("label");
  lab.className = "check";
  const input = document.createElement("input");
  input.type = "checkbox";
  input.checked = !!checked;
  input.autocomplete = "off";
  const t = document.createElement("span");
  t.textContent = label;
  lab.append(input, t);
  return { el: lab, input };
}

function waField(label, control) {
  const f = document.createElement("div");
  f.className = "fgroup";
  const l = document.createElement("span");
  l.className = "flabel";
  l.textContent = label;
  f.append(l, control);
  return f;
}

function waRange(min, max, step, value, fmt) {
  const wrap = document.createElement("div");
  wrap.className = "wfa-row";
  const input = document.createElement("input");
  input.type = "range";
  input.min = String(min);
  input.max = String(max);
  input.step = String(step);
  input.value = String(value);
  input.autocomplete = "off";
  const out = document.createElement("b");
  const sync = () => { out.textContent = fmt(Number(input.value)); };
  input.addEventListener("input", sync);
  sync();
  wrap.append(input, out);
  return { el: wrap, input };
}

// Mục gập có dòng tóm tắt trạng thái hiện tại (cập nhật mỗi khi đổi một ô trong mục)
function waSection(title, open, summaryFn) {
  const d = document.createElement("details");
  d.className = "wfa-sec";
  d.open = !!open;
  const sum = document.createElement("summary");
  const t = document.createElement("span");
  t.className = "wfa-sec-t";
  t.textContent = title;
  const st = document.createElement("span");
  st.className = "wfa-sec-sum";
  sum.append(t, st);
  const body = document.createElement("div");
  body.className = "wfa-sec-body";
  d.append(sum, body);
  const refresh = () => { st.textContent = summaryFn ? summaryFn() : ""; };
  body.addEventListener("input", refresh);
  body.addEventListener("change", refresh);
  return { el: d, body, refresh };
}

// Phần chỉ hiện khi công tắc bật (hỏi thêm chi tiết)
function waGate(toggle, ...nodes) {
  const sub = document.createElement("div");
  sub.className = "wfa-sub";
  sub.append(...nodes);
  const sync = () => { sub.hidden = !toggle.input.checked; };
  toggle.input.addEventListener("change", sync);
  sync();
  return sub;
}

function waEditPanel(w) {
  const o = w.options || {};
  const box = document.createElement("div");
  box.className = "wfa-edit";
  const sections = [];
  const add = (sec) => { sections.push(sec); box.appendChild(sec.el); return sec; };

  /* ===== 1. Thông tin chung: tên + ngôn ngữ ===== */
  const name = document.createElement("input");
  name.className = "text-input";
  name.type = "text";
  name.maxLength = 60;
  name.value = w.name;
  name.setAttribute("aria-label", "Tên quy trình");
  name.autocomplete = "off";

  const langsBox = document.createElement("div");
  langsBox.className = "seg";
  const langs = (dub.status && dub.status.languages) || (o.langs || []).map((code) => ({ code, name: code }));
  const langInputs = [];
  for (const l of langs) {
    const lab = document.createElement("label");
    const inp = document.createElement("input");
    inp.type = "checkbox";
    inp.value = l.code;
    inp.checked = (o.langs || []).includes(l.code);
    inp.autocomplete = "off";
    const sp = document.createElement("span");
    sp.textContent = `${LANG_FLAGS[l.code] || ""} ${l.name}`.trim();
    lab.append(inp, sp);
    langsBox.appendChild(lab);
    langInputs.push(inp);
  }
  const chosenLangs = () => langInputs.filter((i) => i.checked).map((i) => i.value);
  const secGeneral = add(waSection("Thông tin chung", true, () => `${chosenLangs().length} ngôn ngữ`));
  secGeneral.body.append(waField("Tên quy trình", name), waField("Ngôn ngữ lồng tiếng", langsBox));

  /* ===== 2. Giọng đọc ===== */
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

  const voices = { ...(o.voices || {}) };
  const useVoices = waToggle("Chọn giọng riêng cho từng ngôn ngữ", Object.keys(voices).length > 0);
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
        op.textContent = `${v.name} (${v.gender === "Female" ? "nữ" : "nam"})`;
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
  const secVoice = add(waSection("Giọng đọc", false, () =>
    [genderInputs.Male.checked ? "Nam" : "Nữ", `${Number(rate.input.value) > 0 ? "+" : ""}${rate.input.value}%`, useVoices.input.checked ? "giọng riêng từng ngôn ngữ" : ""].filter(Boolean).join(" · ")));
  secVoice.body.append(waField("Giọng mặc định", genderBox), waField("Tốc độ đọc", rate.el), useVoices.el, voicesSub);

  /* ===== 3. Video xuất ra: có dựng lại video không, có in phụ đề lên hình không ===== */
  const render = waToggle("Dựng lại video có tiếng lồng (xuất mp4)", o.render !== false);
  const burn = waToggle("In phụ đề lên hình (phụ đề cứng)", o.burn_subs);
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
  const renderSub = waGate(render, burn.el, burnSub);
  const secVideo = add(waSection("Video xuất ra", false, () =>
    !render.input.checked ? "Chỉ mp3 + phụ đề" : burn.input.checked ? "Xuất video + phụ đề cứng" : "Xuất video"));
  secVideo.body.append(render.el, renderSub);
  const burnLine = document.createElement("div");
  burnLine.className = "hint";
  burnLine.textContent = "Tắt thì chỉ xuất file âm thanh (mp3) và phụ đề, không dựng lại video: dùng khi video gốc đã chuẩn.";
  burnLine.hidden = render.input.checked;
  render.input.addEventListener("change", () => { burnLine.hidden = render.input.checked; });
  secVideo.body.appendChild(burnLine);

  /* ===== 3b. Video gốc: ngôn ngữ nói, phụ đề in sẵn trên hình, có che và in phụ đề mới không ===== */
  const langOptions = [{ code: "", name: "Tự nhận diện" }, ...langs.map((l) => ({ code: l.code, name: l.name })), { code: "yue", name: "Tiếng Quảng Đông" }];
  const optSelect = (list, value) => {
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
  };
  const srcLangSel = optSelect(langOptions, o.src_lang || "");
  const hasHard = waToggle("Video gốc đã có phụ đề in trên hình", o.hard_subs);
  const hardLangSel = optSelect([{ code: "", name: "Giống tiếng nói" }, ...langOptions.slice(1)], o.hard_sub_lang || "");
  const cv = { mode: "box", position: "bottom", height: 0.16, ...(o.cover || {}) };
  const cover = waToggle("Che phụ đề gốc trước khi dựng video", !!o.cover);
  const coverMode = optSelect([{ code: "box", name: "Hộp đen" }, { code: "blur", name: "Làm mờ" }], cv.mode);
  coverMode.value = cv.mode;
  const coverPos = optSelect([{ code: "bottom", name: "Phía dưới" }, { code: "middle", name: "Giữa" }, { code: "top", name: "Phía trên" }], cv.position);
  coverPos.value = cv.position;
  const coverH = waRange(8, 40, 1, Math.round(cv.height * 100), (v) => `${v}%`);
  const coverSub = waGate(cover, waField("Cách che", coverMode), waField("Vị trí phụ đề gốc", coverPos), waField("Chiều cao dải che", coverH.el));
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
  syncHard();
  const hardSub = waGate(hasHard, waField("Phụ đề trên hình là tiếng gì", hardLangSel), cover.el, coverSub, burn2.el, hardNote);
  const secSrcVideo = add(waSection("Video gốc", false, () =>
    [srcLangSel.value ? (langOptions.find((l) => l.code === srcLangSel.value) || {}).name : "Tự nhận diện ngôn ngữ",
     hasHard.input.checked ? (cover.input.checked && render.input.checked ? "có phụ đề cứng, sẽ che" : "có phụ đề cứng, giữ nguyên") : "không có phụ đề cứng"].join(" · ")));
  secSrcVideo.body.append(waField("Ngôn ngữ nói của video gốc", srcLangSel), hasHard.el, hardSub);
  box.insertBefore(secSrcVideo.el, secVideo.el);

  /* ===== 4. Phụ đề .srt ===== */
  const srt = waToggle("Xuất file phụ đề .srt cho từng ngôn ngữ", o.export_srt !== false);
  const fb = waToggle("Đặt tên theo chuẩn Facebook (vi_VN)", o.srt_facebook);
  const srtSub = waGate(srt, fb.el);
  const secSrt = add(waSection("Phụ đề .srt", false, () => (!srt.input.checked ? "Không xuất" : fb.input.checked ? "Xuất, tên kiểu Facebook" : "Xuất")));
  secSrt.body.append(srt.el, srtSub);

  /* ===== 5. Dịch ===== */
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

  /* ===== 6. Tiếng gốc ===== */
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

  /* ===== 7. Nguồn video và lịch ===== */
  const srcBox = document.createElement("div");
  srcBox.className = "wfa-src";
  const picks = new Set(w.sources);
  const opts = waSourceOptions(w.sources);
  if (!opts.length) {
    const e = document.createElement("span");
    e.className = "hint";
    e.textContent = "Kho còn trống.";
    srcBox.appendChild(e);
  }
  for (const op of opts) {
    const lab = document.createElement("label");
    lab.className = "check";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = picks.has(op.key);
    cb.autocomplete = "off";
    cb.addEventListener("change", () => { if (cb.checked) picks.add(op.key); else picks.delete(op.key); });
    const t = document.createElement("span");
    t.textContent = `${op.label} (${op.n})`;
    lab.append(cb, t);
    srcBox.appendChild(lab);
  }
  const limit = document.createElement("select");
  limit.autocomplete = "off";
  limit.setAttribute("aria-label", "Số video mỗi lần");
  for (const n of [1, 3, 5, 10, 20, 50]) {
    const op = document.createElement("option");
    op.value = String(n);
    op.textContent = `${n} video mỗi lần`;
    limit.appendChild(op);
  }
  limit.value = String([1, 3, 5, 10, 20, 50].includes(w.limit) ? w.limit : 5);
  const mode = document.createElement("select");
  mode.autocomplete = "off";
  mode.setAttribute("aria-label", "Kiểu lịch");
  for (const [k, v] of Object.entries(WA_MODES)) {
    const op = document.createElement("option");
    op.value = k;
    op.textContent = v;
    mode.appendChild(op);
  }
  mode.value = w.schedule.mode;
  const hours = document.createElement("select");
  hours.autocomplete = "off";
  hours.setAttribute("aria-label", "Số giờ");
  for (const n of [1, 2, 3, 6, 12, 24, 48]) {
    const op = document.createElement("option");
    op.value = String(n);
    op.textContent = `mỗi ${n} giờ`;
    hours.appendChild(op);
  }
  hours.value = String([1, 2, 3, 6, 12, 24, 48].includes(w.schedule.every_hours) ? w.schedule.every_hours : 6);
  const at = document.createElement("input");
  at.className = "text-input";
  at.type = "time";
  at.value = w.schedule.at || "08:00";
  at.setAttribute("aria-label", "Giờ chạy");
  const syncMode = () => { hours.hidden = mode.value !== "interval"; at.hidden = mode.value !== "daily"; };
  mode.addEventListener("change", syncMode);
  syncMode();
  const row = document.createElement("div");
  row.className = "wfa-row";
  row.append(limit, mode, hours, at);
  const secSrc = add(waSection("Nguồn video và lịch", false, () =>
    `${picks.size ? `${picks.size} nguồn` : "Cả Kho"} · ${limit.value} video/lần · ${WA_MODES[mode.value]}`));
  secSrc.body.append(waField("Nguồn video trong Kho (không chọn gì = cả Kho)", srcBox), waField("Số video và lịch chạy", row));

  const hint = document.createElement("div");
  hint.className = "hint";
  hint.textContent = "Nhạc nền và bước duyệt phụ đề không dùng được ở quy trình theo lịch (nhạc là file tải lên hết hạn, duyệt cần người ngồi duyệt).";
  box.appendChild(hint);

  for (const sec of sections) sec.refresh();

  const acts = document.createElement("div");
  acts.className = "wfa-row";
  const save = document.createElement("button");
  save.type = "button";
  save.className = "btn small";
  save.textContent = "Lưu";
  save.addEventListener("click", async () => {
    const nm = name.value.trim();
    if (!nm) return toast("Tên quy trình không được để trống");
    const chosen = chosenLangs();
    if (!chosen.length) return toast("Hãy chọn ít nhất một ngôn ngữ");
    const voiceOut = useVoices.input.checked ? Object.fromEntries(Object.entries(voices).filter(([k]) => chosen.includes(k))) : {};
    const options = {
      ...o,
      langs: chosen,
      gender: genderInputs.Male.checked ? "Male" : "Female",
      rate: Number(rate.input.value),
      voices: Object.keys(voiceOut).length ? voiceOut : null,
      render: render.input.checked,
      burn_subs: render.input.checked && burn.input.checked,
      sub_style: {
        font: fontSel.value, size: Number(size.input.value), color: cText.value.toUpperCase(), outline_color: cOutline.value.toUpperCase(),
        outline: Number(outline.input.value), box: hasBox.input.checked, box_color: cBox.value.toUpperCase(),
        box_opacity: Number(boxOp.input.value) / 100, bold: bold.input.checked, position: posSel.value, margin: Number(margin.input.value),
      },
      export_srt: srt.input.checked,
      srt_facebook: srt.input.checked && fb.input.checked,
      genre: hasStyle.input.checked ? genre.value || null : null,
      style_note: hasStyle.input.checked ? note.value.trim() || null : null,
      orig_volume: keepOrig.input.checked ? Number(orig.input.value) / 100 : 0,
      duck: duck.input.checked,
      vi_keep: viKeep.input.checked,
      vi_default: viKeep.input.checked ? null : viDefault.value || null,
      src_lang: srcLangSel.value || null,
      hard_subs: hasHard.input.checked,
      hard_sub_lang: hasHard.input.checked ? hardLangSel.value || null : null,
      cover: hasHard.input.checked && cover.input.checked && render.input.checked
        ? { mode: coverMode.value, position: coverPos.value, height: Number(coverH.input.value) / 100 } : null,
    };
    const ok = await waSave(w.id, {
      name: nm, options, sources: [...picks], limit: Number(limit.value),
      schedule: { mode: mode.value, every_hours: Number(hours.value), at: at.value || "08:00", enabled: w.schedule.enabled },
    });
    if (ok) { wa.editing.delete(w.id); waRender(); }
  });
  const cancel = document.createElement("button");
  cancel.type = "button";
  cancel.className = "btn secondary small";
  cancel.textContent = "Đóng";
  cancel.addEventListener("click", () => { wa.editing.delete(w.id); waRender(); });
  const del = document.createElement("button");
  del.type = "button";
  del.className = "linkbtn wfa-del";
  del.textContent = "Xoá quy trình này";
  del.disabled = !!(w.run && w.run.status === "running");
  del.addEventListener("click", () => waDelete(w));
  acts.append(save, cancel, del);
  box.appendChild(acts);
  return box;
}

function waChip(text, title) {
  const c = document.createElement("span");
  c.className = "wfa-chip";
  c.textContent = text;
  if (title) c.title = title;
  return c;
}

// Mục gập: tiêu đề + danh sách dòng { text, sub, badge }
function waDetails(title, rows, emptyText) {
  const d = document.createElement("details");
  d.className = "wfa-more";
  const sum = document.createElement("summary");
  sum.textContent = title;
  d.appendChild(sum);
  const list = document.createElement("div");
  list.className = "wfa-list";
  if (!rows.length) {
    const e = document.createElement("div");
    e.className = "hint";
    e.textContent = emptyText;
    list.appendChild(e);
  }
  for (const r of rows) {
    const row = document.createElement("div");
    row.className = "wfa-li";
    const t = document.createElement("div");
    t.className = "wfa-li-t";
    const n = document.createElement("span");
    n.textContent = r.text;
    t.appendChild(n);
    if (r.sub) {
      const sm = document.createElement("small");
      sm.textContent = r.sub;
      t.appendChild(sm);
    }
    row.appendChild(t);
    if (r.badge) {
      const bd = document.createElement("span");
      bd.className = "flow-badge";
      bd.dataset.state = r.state || "none";
      bd.textContent = r.badge;
      row.appendChild(bd);
    }
    list.appendChild(row);
  }
  d.appendChild(list);
  return d;
}

function waStat(n, label, tone) {
  const t = document.createElement("div");
  t.className = "wfa-stat";
  if (tone) t.dataset.tone = tone;
  const v = document.createElement("b");
  v.textContent = String(n);
  const l = document.createElement("span");
  l.textContent = label;
  t.append(v, l);
  return t;
}

function waCard(w) {
  const card = document.createElement("div");
  card.className = "wfa";
  const running = !!w.run && w.run.status === "running";
  const o = w.options || {};
  const st = w.stats || { total: 0, pending: 0, fresh: 0, retry: 0, done: 0, active: 0, failed: 0 };

  /* Đầu thẻ: tên, trạng thái đang chạy, công tắc Tự chạy */
  const head = document.createElement("div");
  head.className = "wfa-head";
  const name = document.createElement("b");
  name.textContent = w.name;
  head.appendChild(name);
  if (running) {
    const pill = document.createElement("span");
    pill.className = "flow-badge";
    pill.dataset.state = "running";
    pill.textContent = "Đang chạy";
    head.appendChild(pill);
  }
  const auto = document.createElement("label");
  auto.className = "check";
  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.checked = !!w.schedule.enabled;
  cb.autocomplete = "off";
  cb.addEventListener("change", () => waSave(w.id, { schedule: { enabled: cb.checked, mode: w.schedule.mode, every_hours: w.schedule.every_hours, at: w.schedule.at } }));
  const t = document.createElement("span");
  t.textContent = "Tự chạy";
  auto.append(cb, t);
  head.appendChild(auto);
  card.appendChild(head);

  /* Tuỳ chọn xử lý: tối đa 4 ngôn ngữ, phần còn lại gộp thành "+N" (rê chuột để xem) */
  const chips = document.createElement("div");
  chips.className = "wfa-chips";
  const langs = o.langs || [];
  const label = (l) => (typeof langLabel === "function" ? langLabel(l) : l);
  for (const l of langs.slice(0, 4)) chips.appendChild(waChip(`${LANG_FLAGS[l] || "🌐"} ${l.toUpperCase()}`, label(l)));
  if (langs.length > 4) chips.appendChild(waChip(`+${langs.length - 4}`, langs.slice(4).map(label).join(", ")));
  chips.appendChild(waChip(o.gender === "Male" ? "Giọng nam" : "Giọng nữ"));
  if (o.rate) chips.appendChild(waChip(`Tốc độ ${o.rate > 0 ? "+" : ""}${o.rate}%`));
  if (o.src_lang) chips.appendChild(waChip(`Video gốc: ${label(o.src_lang)}`));
  if (o.hard_subs) chips.appendChild(waChip(o.cover ? "Che phụ đề gốc" : "Có phụ đề cứng, giữ nguyên"));
  chips.appendChild(waChip(o.render ? (o.burn_subs ? "Xuất video + phụ đề cứng" : "Xuất video") : "Chỉ mp3 + phụ đề"));
  if (o.genre) chips.appendChild(waChip(`Thể loại: ${o.genre}`));
  card.appendChild(chips);

  /* Nguồn: từng nền tảng/kênh đã chọn kèm số video trong Kho và số còn chờ */
  const srcList = document.createElement("div");
  srcList.className = "wfa-chips";
  if (!w.sources.length) srcList.appendChild(waChip(`Cả Kho · ${st.total} video`));
  for (const si of w.source_info || []) {
    srcList.appendChild(waChip(`${si.key.replace("/", " / ")} · ${si.total === 0 ? "không có video trong Kho" : `${si.total} video`}`));
  }
  card.appendChild(waFieldRow("Nguồn", srcList));

  /* Số liệu */
  const stats = document.createElement("div");
  stats.className = "wfa-stats";
  stats.append(waStat(st.pending, st.retry ? `chờ xử lý (${st.retry} lỗi thử lại)` : "chờ xử lý", st.pending ? "todo" : ""),
               waStat(st.done, "đã xong", st.done ? "ok" : ""), waStat(st.active, "đang xử lý"), waStat(st.failed, "lỗi quá số lần", st.failed ? "err" : ""));
  card.appendChild(stats);

  const sched = document.createElement("div");
  sched.className = "wfa-meta";
  sched.textContent = `Lịch: ${waScheduleText(w)} · tối đa ${w.limit} video mỗi lần`;
  card.appendChild(sched);
  // Kiểu "sau khi lấy video xong" chỉ chạy khi bước 1 chạy: cảnh báo nếu bước 1 không tự chạy
  const crawlAuto = typeof sc !== "undefined" && sc.state ? sc.state.auto.enabled : null;
  if (w.schedule.enabled && w.schedule.mode === "after_crawl" && crawlAuto === false) {
    const warn = document.createElement("div");
    warn.className = "wfa-warnline";
    warn.textContent = "Bước 1 đang không tự chạy, nên quy trình này chỉ chạy sau khi bạn bấm \"Chạy ngay\" ở bước 1 (hoặc đổi sang lịch riêng).";
    card.appendChild(warn);
  }

  card.appendChild(waDetails(
    `Video sẽ xử lý ở lần chạy tới (${(w.next || []).length}${st.pending > (w.next || []).length ? ` trên ${st.pending}` : ""})`,
    (w.next || []).map((n) => ({
      text: n.title || "(Không có tiêu đề)",
      sub: [n.platform, n.channel, n.duration ? formatDuration(n.duration) : "", n.retry && n.error ? n.error : ""].filter(Boolean).join(" · "),
      badge: n.retry ? `Lỗi · thử lại ${n.attempts}/${w.max_attempts || 3}` : "Chưa xử lý", state: n.retry ? "error" : "none",
    })),
    "Không có video nào chờ xử lý khớp nguồn này. Chỉ lấy video đã có file trong Kho và chưa xử lý thành công (chưa chạy, hoặc lỗi thì thử lại tối đa " + (w.max_attempts || 3) + " lần).",
  ));
  card.appendChild(waDetails(
    `Kênh trong Kho khớp nguồn (${(w.channels || []).length})`,
    (w.channels || []).map((c) => ({ text: `${c.platform} / ${c.channel}`, sub: `${c.total} video · ${c.done} đã xong · ${c.pending} chờ xử lý` })),
    "Chưa có video nào trong Kho khớp nguồn này.",
  ));

  const run = waRunBlock(w);
  if (run) card.appendChild(run);

  const btn = (text, cls, fn) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `btn small ${cls}`.trim();
    b.textContent = text;
    b.addEventListener("click", fn);
    return b;
  };
  const acts = document.createElement("div");
  acts.className = "wfa-acts";
  if (running) {
    acts.appendChild(btn("Huỷ", "secondary", async () => {
      try { await fetch(`/api/workflows/${encodeURIComponent(w.id)}/run`, { method: "DELETE" }); } catch {}
      waLoad();
    }));
  } else {
    acts.appendChild(btn("Chạy ngay", "", () => waRun(w)));
  }
  acts.appendChild(btn(wa.editing.has(w.id) ? "Đóng chỉnh sửa" : "Chỉnh sửa", "secondary", () => {
    if (wa.editing.has(w.id)) wa.editing.delete(w.id); else wa.editing.add(w.id);
    waRender();
  }));
  card.appendChild(acts);

  if (wa.editing.has(w.id)) card.appendChild(waEditPanel(w));
  return card;
}

function waFieldRow(k, node) {
  const f = document.createElement("div");
  f.className = "wfa-src-info";
  const a = document.createElement("span");
  a.className = "wfa-k";
  a.textContent = k;
  f.append(a, node);
  return f;
}

function waRender() {
  const box = $("wa-list");
  box.textContent = "";
  $("wa-empty").style.display = wa.list.length ? "none" : "block";
  const r = wa.ready;
  const warn = $("wa-warn");
  warn.textContent = r && !(r.editor && r.tts)
    ? "Quy trình theo lịch cần ffmpeg và edge-tts (xem tab Quy trình), máy chưa đủ nên chưa chạy được."
    : r && !r.stt
      ? "Chưa có bộ nhận dạng giọng nói: chỉ video YouTube có phụ đề chạy được, các video còn lại sẽ báo lỗi."
      : "";
  warn.style.display = warn.textContent ? "block" : "none";
  for (const w of wa.list) box.appendChild(waCard(w));
}

async function waSave(id, patch) {
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được quy trình");
    wa.list = d.workflows;
    wa.ready = d.ready;
    waRender();
    return true;
  } catch (e) {
    toast(e.message);
    waLoad();
    return false;
  }
}

async function waRun(w) {
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(w.id)}/run`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chạy được");
    toast("Đã bắt đầu chạy quy trình");
  } catch (e) {
    toast(e.message);
  }
  waLoad();
}

async function waDelete(w) {
  if (!confirm(`Xoá quy trình "${w.name}"? Video đã xử lý và kết quả đã tạo vẫn được giữ.`)) return;
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(w.id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error((await jsonOrEmpty(res)).detail || "Không xoá được");
  } catch (e) {
    toast(typeof e.message === "string" ? e.message : "Không xoá được");
  }
  waLoad();
}

(async () => {
  await Promise.all([waLoadKho(), typeof loadDubStatus === "function" ? loadDubStatus() : null, typeof loadGenres === "function" ? loadGenres() : null,
    typeof loadEditStatus === "function" ? loadEditStatus() : null]);
  waLoad();
})();
