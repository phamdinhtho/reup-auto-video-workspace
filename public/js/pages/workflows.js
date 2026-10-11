/* Trang Lịch, phần "Quy trình theo lịch": nhiều quy trình, mỗi cái có nguồn video và lịch riêng (backend/services/workflows.py).
   Tuỳ chọn xử lý (ngôn ngữ, giọng...) được lưu từ tab Quy trình; ở đây xem, đặt nguồn, lịch, chạy ngay, huỷ, xoá. */

const wa = { list: [], ready: null, kho: [], timer: null, editing: new Set(), open: new Set(), voices: null, profiles: null };

const WA_STATUS = { queued: "đang chờ", preparing: "đang chuẩn bị", running: "đang lồng tiếng", done: "xong", error: "lỗi", paused: "tạm dừng", cancelled: "đã huỷ", skipped: "bỏ qua" };
const WA_MODES = { daily: "Hằng ngày vào giờ", interval: "Cứ sau một khoảng", after_crawl: "Sau khi \"Chỉ lấy video về Kho\" chạy xong" };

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

// Kênh đã lưu (tab Kênh đã lưu) để chọn nguồn crawl; chỉ nền tảng lấy được danh sách video
async function waLoadProfiles() {
  if (wa.profiles) return wa.profiles;
  try {
    const res = await fetch("/api/profiles");
    const d = await jsonOrEmpty(res);
    wa.profiles = res.ok ? (d.profiles || []).filter((p) => ["YouTube", "TikTok", "Bilibili"].includes(p.platform)) : [];
  } catch { wa.profiles = []; }
  return wa.profiles;
}

// Studio (xưởng đăng Facebook/YouTube) có đang chạy không và có những page reup nào; không chạy thì chỉ giữ lựa chọn đã lưu
async function waLoadStudio() {
  try {
    const res = await fetch("/api/studio");
    const d = await jsonOrEmpty(res);
    return res.ok ? d : { reachable: false, pages: [], error: d.detail || "Không hỏi được Studio" };
  } catch { return { reachable: false, pages: [], error: "Không hỏi được Studio" }; }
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
  const t = s.mode === "after_crawl" ? "Sau khi \"Chỉ lấy video\" chạy xong" : s.mode === "daily" ? `Hằng ngày lúc ${s.at}` : `Mỗi ${s.every_hours} giờ`;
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
  if (run.stage) {
    const sg = document.createElement("div");
    sg.className = "hint";
    sg.textContent = run.stage;
    box.appendChild(sg);
  }
  for (const c of run.crawl || []) {
    const row = document.createElement("div");
    row.className = "sc-item";
    const logo = logoEl(c.platform);
    if (logo) row.appendChild(logo);
    const nm = document.createElement("b");
    nm.textContent = `Lấy video: ${c.name}`;
    const st2 = document.createElement("span");
    st2.className = "sc-st";
    st2.textContent = `${WA_STATUS[c.status] || c.status} · lưu ${c.saved}, bỏ qua ${c.skipped}${c.failed ? `, lỗi ${c.failed}` : ""}`;
    row.append(nm, st2);
    if (c.error) {
      const e = document.createElement("div");
      e.className = "sc-sub hint";
      e.textContent = c.error;
      row.appendChild(e);
    }
    box.appendChild(row);
  }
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
  const shown = running ? run.items : run.items.filter((i) => i.status !== "done" || i.product_id || i.note);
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
    const sub = i.status === "error" ? i.error : i.status === "preparing" || i.status === "running" ? i.stage
      : i.status === "done" && i.product_id ? `Đã lưu thành phẩm vào Kho.${i.note ? " " + i.note : ""}` : i.note || "";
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
  const SEC_ICONS = { "Cách xử lý": "ui-sliders", "Thông tin chung": "ui-gear", "Lấy video từ kênh": "ui-download", "Giọng đọc": "ui-mic",
                      "Video gốc": "ui-film", "Video xuất ra": "ui-play", "Chỉnh sửa tự động": "ui-scissors", "Thành phẩm": "ui-package",
                      "Phụ đề .srt": "ui-captions", "Gửi sang Studio": "ui-upload", "Dịch": "ui-globe", "Tiếng gốc": "ui-volume", "Nguồn video và lịch": "ui-calendar" };
  if (SEC_ICONS[title]) t.appendChild(iconEl(SEC_ICONS[title], "sec-ico"));
  t.appendChild(document.createTextNode(title));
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

  /* ===== 0. Cách xử lý: dịch/lồng tiếng/dựng lại video, hay giữ video gốc và chỉ lưu thành phẩm ===== */
  const modeBox = document.createElement("div");
  modeBox.className = "seg wfa-mode";
  const modeInputs = {};
  for (const [v, label] of [["dub", "Dịch, lồng tiếng và dựng lại video"], ["original", "Giữ video gốc, không render lại"]]) {
    const lab = document.createElement("label");
    const inp = document.createElement("input");
    inp.type = "radio";
    inp.name = `wa-mode-${w.id}`;
    inp.value = v;
    inp.checked = (o.mode || "dub") === v;
    const sp = document.createElement("span");
    sp.textContent = label;
    lab.append(inp, sp);
    modeBox.appendChild(lab);
    modeInputs[v] = inp;
  }
  const isOrig = () => modeInputs.original.checked;
  const modeHint = document.createElement("div");
  modeHint.className = "hint";
  const secMode = add(waSection("Cách xử lý", true, () => (isOrig() ? "Giữ video gốc, lưu thành phẩm" : "Dịch, lồng tiếng, dựng lại video")));
  secMode.body.append(modeBox, modeHint);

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
  const langsField = waField("Ngôn ngữ lồng tiếng", langsBox);
  secGeneral.body.append(waField("Tên quy trình", name), langsField);

  /* ===== 1b. Lấy video mới từ kênh đã lưu (crawl) trước khi xử lý ===== */
  const crawlCfg = w.crawl || { profiles: [], limit: 20 };
  const crawlOn = waToggle("Tự lấy video mới từ kênh đã lưu trước mỗi lần chạy", (crawlCfg.profiles || []).length > 0);
  const crawlPicks = new Set((crawlCfg.profiles || []).map((p) => p.id));
  const crawlBox = document.createElement("div");
  crawlBox.className = "wfa-src";
  const knownIds = new Set((wa.profiles || []).map((p) => p.id));
  for (const p of [...(wa.profiles || []), ...(crawlCfg.profiles || []).filter((p) => !knownIds.has(p.id)).map((p) => ({ id: p.id, name: `${p.name} (đã xoá)`, platform: p.platform }))]) {
    const lab = document.createElement("label");
    lab.className = "check";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = crawlPicks.has(p.id);
    cb.autocomplete = "off";
    cb.addEventListener("change", () => { if (cb.checked) crawlPicks.add(p.id); else crawlPicks.delete(p.id); });
    const t = document.createElement("span");
    t.textContent = `${p.platform} · ${p.name}`;
    lab.append(cb, t);
    crawlBox.appendChild(lab);
  }
  if (!crawlBox.children.length) {
    const e = document.createElement("span");
    e.className = "hint";
    e.textContent = "Chưa có kênh nào: lưu kênh ở tab Kênh đã lưu (YouTube, TikTok hoặc Bilibili).";
    crawlBox.appendChild(e);
  }
  const crawlLimit = document.createElement("select");
  crawlLimit.autocomplete = "off";
  for (const n of [10, 20, 30, 50]) {
    const op = document.createElement("option");
    op.value = String(n);
    op.textContent = `${n} video mới nhất mỗi kênh`;
    crawlLimit.appendChild(op);
  }
  crawlLimit.value = String([10, 20, 30, 50].includes(crawlCfg.limit) ? crawlCfg.limit : 20);
  const crawlHint = document.createElement("div");
  crawlHint.className = "hint";
  crawlHint.textContent = "Mỗi lần chạy: lấy video mới của các kênh này về Kho (bỏ qua video đã có), rồi xử lý các video của những kênh này chưa xử lý thành công. Chỉ video của các kênh đã chọn mới được xử lý (cùng với nguồn tick ở mục Nguồn).";
  const crawlSub = waGate(crawlOn, waField("Kênh đã lưu", crawlBox), waField("Số video kiểm tra mỗi kênh", crawlLimit), crawlHint);
  const secCrawl = add(waSection("Lấy video từ kênh", false, () => (crawlOn.input.checked ? `${crawlPicks.size} kênh · ${crawlLimit.value} video mới nhất` : "Không (dùng video có sẵn trong Kho)")));
  secCrawl.body.append(crawlOn.el, crawlSub);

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

  /* ===== 3c. Chỉnh sửa tự động sau khi dựng video: cắt, logo, watermark, che vùng cố định ===== */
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
  const logoPos = optSelect([{ code: "tl", name: "Trên trái" }, { code: "tr", name: "Trên phải" }, { code: "bl", name: "Dưới trái" }, { code: "br", name: "Dưới phải" }], (ae.logo || {}).position || "br");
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
  const WM_POS = { bl: [0.04, 0.95, "Dưới trái"], bc: [0.5, 0.95, "Dưới giữa"], br: [0.96, 0.95, "Dưới phải"], tl: [0.04, 0.05, "Trên trái"], tc: [0.5, 0.05, "Trên giữa"], tr: [0.96, 0.05, "Trên phải"] };
  const wmNear = Object.entries(WM_POS).map(([k, [x, y]]) => [k, Math.abs(x - wm.x) + Math.abs(y - wm.y)]).sort((a, b) => a[1] - b[1])[0][0];
  const wmPos = optSelect(Object.entries(WM_POS).map(([k, v]) => ({ code: k, name: v[2] })), wmNear);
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
      const mode = optSelect([{ code: "blur", name: "Làm mờ" }, { code: "box", name: "Hộp đen" }, { code: "delogo", name: "Xoá logo" }], r.mode || "blur");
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

  const editSub = waGate(autoOn, trimOn.el, trimSub, logoOn.el, logoSub, wmOn.el, wmSub, regOn.el, regSub);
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
    const parts = [trimOn.input.checked ? "cắt đầu/cuối" : "", logoOn.input.checked ? "logo" : "", wmOn.input.checked ? "watermark" : "",
                   regOn.input.checked ? `che ${regs.length} vùng` : ""].filter(Boolean);
    return parts.length ? parts.join(", ") : "Bật nhưng chưa chọn gì";
  }));
  secEdit.body.append(autoOn.el, editNote, editSub);
  box.insertBefore(secEdit.el, secVideo.el.nextSibling);

  /* ===== 3d. Thành phẩm ===== */
  const saveProd = waToggle("Lưu video thành phẩm vào Kho (ClipNest / Thành phẩm)", o.save_product !== false);
  const prodHint = document.createElement("div");
  prodHint.className = "hint";
  const syncProd = () => {
    prodHint.textContent = (isOrig() || render.input.checked)
      ? "Lưu bản cuối cùng (đã chỉnh sửa tự động nếu bật) thành mục mới trong Kho, nhóm ClipNest, kèm ảnh xem trước. Thành phẩm không bị quy trình nào lấy xử lý lại."
      : "Cần bật \"Dựng lại video có tiếng lồng\" ở mục Video xuất ra thì mới có video để lưu.";
  };
  render.input.addEventListener("change", syncProd);
  syncProd();
  const secProd = add(waSection("Thành phẩm", false, () => (saveProd.input.checked ? "Lưu vào Kho" : "Không lưu vào Kho")));
  secProd.body.append(saveProd.el, prodHint);

  /* ===== 3e. Gửi sang Studio ===== */
  const stu = o.studio || null;
  const stuOn = waToggle("Gửi thành phẩm sang Studio để duyệt và đăng", !!stu);
  const stuPage = document.createElement("select");
  stuPage.className = "text-input";
  const stuFb = waToggle("Facebook Reels", stu ? stu.targets.includes("facebook") : true);
  const stuYt = waToggle("YouTube", stu ? stu.targets.includes("youtube") : true);
  const stuHint = document.createElement("div");
  stuHint.className = "hint";
  const stuConn = document.createElement("div");   // nền tảng nào của nơi đăng đã kết nối
  stuConn.className = "hint";
  let stuPages = [];
  const veKetNoi = () => {
    const p = stuPages.find((x) => x.slug === stuPage.value);
    const thieu = p ? [p.facebook ? "" : "Facebook", p.youtube ? "" : "YouTube"].filter(Boolean) : [];
    stuConn.textContent = !p ? "" : thieu.length
      ? `Nơi đăng này chưa kết nối ${thieu.join(" và ")}: kết nối ở Studio (trang Kết nối) trước khi gửi, nếu không video sẽ chờ ở đó.`
      : "Nơi đăng này đã kết nối cả Facebook và YouTube.";
  };
  const fillStudio = (d) => {
    stuPages = d.pages || [];
    const keep = stuPage.value || (stu && stu.page) || d.page || "";
    stuPage.textContent = "";
    const slugs = (d.pages || []).map((p) => p.slug);
    if (keep && !slugs.includes(keep)) {   // đã lưu từ trước mà Studio hiện không liệt kê: giữ nguyên để không mất lựa chọn
      const op = document.createElement("option");
      op.value = keep;
      op.textContent = `${keep} (Studio không liệt kê)`;
      stuPage.appendChild(op);
    }
    for (const p of d.pages || []) {
      const op = document.createElement("option");
      op.value = p.slug;
      op.textContent = p.name || p.slug;
      stuPage.appendChild(op);
    }
    if (keep) stuPage.value = keep;
    veKetNoi();
    stuHint.textContent = d.reachable
      ? ((d.pages || []).length ? "Video vào hộp thư của page này ở Studio; bạn duyệt và đăng ở đó. Chỉ page bật chế độ reup (page.json: che_do) mới hiện ở đây."
                                : "Studio chưa có page nào bật chế độ reup. Tạo không gian mới với che_do = reup rồi mở lại.")
      : `Không kết nối được Studio${d.error ? ": " + d.error : ""}. Mở Studio (bash core/dashboard/start.sh) rồi tải lại trang; thành phẩm vẫn được lưu, gửi sau bằng nút ở tab Kho.`;
  };
  fillStudio({ reachable: true, pages: [] });
  stuHint.textContent = "Đang hỏi Studio...";
  waLoadStudio().then(fillStudio);
  stuPage.addEventListener("change", veKetNoi);
  const stuSub = waGate(stuOn, waField("Page đích", stuPage), stuFb.el, stuYt.el, stuConn, stuHint);
  const stuTargets = () => [stuFb.input.checked ? "facebook" : "", stuYt.input.checked ? "youtube" : ""].filter(Boolean);
  const secStu = add(waSection("Gửi sang Studio", false, () => {
    if (!stuOn.input.checked) return "Không";
    if (!saveProd.input.checked) return "Cần lưu thành phẩm vào Kho";
    return `${stuPage.value || "chưa chọn page"} · ${stuTargets().map((t) => (t === "facebook" ? "Facebook" : "YouTube")).join(" + ") || "chưa chọn nơi đăng"}`;
  }));
  secStu.body.append(stuOn.el, stuSub);
  saveProd.input.addEventListener("change", () => secStu.refresh());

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

  const dubOnly = [secVoice, secSrcVideo, secVideo, secSrt, secTr, secOrig];
  const syncProcMode = () => {
    const orig = isOrig();
    for (const sec of dubOnly) sec.el.hidden = orig;
    langsField.hidden = orig;
    modeHint.textContent = orig
      ? "Không dịch, không lồng tiếng, không dựng lại video: video gốc được lưu làm thành phẩm vào Kho (có thể chèn logo, watermark, cắt hoặc che vùng ở mục Chỉnh sửa tự động), coi như chỉ tải video gốc về."
      : "Dịch tên và mô tả, lồng tiếng các ngôn ngữ đã chọn, dựng lại video rồi (tuỳ chọn) chỉnh sửa tự động và lưu thành phẩm.";
    syncEdit();
    syncProd();
    for (const sec of sections) sec.refresh();
  };
  for (const inp of Object.values(modeInputs)) inp.addEventListener("change", syncProcMode);
  syncProcMode();

  const acts = document.createElement("div");
  acts.className = "wfa-row";
  const save = document.createElement("button");
  save.type = "button";
  save.className = "btn small";
  save.append(iconEl("ui-save"), document.createTextNode("Lưu"));
  save.addEventListener("click", async () => {
    const nm = name.value.trim();
    if (!nm) return toast("Tên quy trình không được để trống");
    let chosen = chosenLangs();
    if (isOrig() && !chosen.length) chosen = (o.langs && o.langs.length ? o.langs : ["vi"]);   // giữ video gốc: không dùng ngôn ngữ
    if (!chosen.length) return toast("Hãy chọn ít nhất một ngôn ngữ");
    if (stuOn.input.checked) {
      if (!saveProd.input.checked) return toast("Gửi sang Studio cần bật lưu video thành phẩm vào Kho");
      if (!stuPage.value) return toast("Hãy chọn page đích ở mục Gửi sang Studio");
      if (!stuTargets().length) return toast("Hãy chọn Facebook hoặc YouTube ở mục Gửi sang Studio");
    }
    const voiceOut = useVoices.input.checked ? Object.fromEntries(Object.entries(voices).filter(([k]) => chosen.includes(k))) : {};
    const options = {
      ...o,
      langs: chosen,
      gender: genderInputs.Male.checked ? "Male" : "Female",
      rate: Number(rate.input.value),
      voices: Object.keys(voiceOut).length ? voiceOut : null,
      mode: isOrig() ? "original" : "dub",
      render: render.input.checked,
      burn_subs: render.input.checked && burn.input.checked,
      sub_style: {
        font: fontSel.value, size: Number(size.input.value), color: cText.value.toUpperCase(), outline_color: cOutline.value.toUpperCase(),
        outline: Number(outline.input.value), box: hasBox.input.checked, box_color: cBox.value.toUpperCase(),
        box_opacity: Number(boxOp.input.value) / 100, bold: bold.input.checked, position: posSel.value, margin: Number(margin.input.value),
      },
      save_product: saveProd.input.checked,
      studio: stuOn.input.checked && saveProd.input.checked ? { page: stuPage.value, targets: stuTargets() } : null,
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
      auto_edit: (() => {
        if (!autoOn.input.checked || !(isOrig() || render.input.checked)) return null;
        const out = { trim_start: 0, trim_end: 0, logo: null, watermark: null, regions: [] };
        if (trimOn.input.checked) { out.trim_start = Math.max(0, Number(trimStart.value) || 0); out.trim_end = Math.max(0, Number(trimEnd.value) || 0); }
        if (logoOn.input.checked) out.logo = { position: logoPos.value, size: Number(logoSize.input.value), opacity: Number(logoOp.input.value) / 100 };
        if (wmOn.input.checked && wmText.value.trim()) {
          const [px, py] = WM_POS[wmPos.value];
          out.watermark = { text: wmText.value.trim(), font: wmFont.value, color: wmColor.value.toUpperCase(), outline_color: wm.outline_color, outline: wm.outline,
                            bold: wm.bold, x: px, y: py, size: Number(wmSize.input.value), opacity: Number(wmOp.input.value) / 100 };
        }
        if (regOn.input.checked) out.regions = regs.filter((r) => r.w > 0 && r.h > 0).map((r) => ({ x: r.x, y: r.y, w: r.w, h: r.h, mode: r.mode || "blur" }));
        const any = out.trim_start || out.trim_end || out.logo || out.watermark || out.regions.length;
        return any ? out : null;
      })(),
      cover: hasHard.input.checked && cover.input.checked && render.input.checked
        ? { mode: coverMode.value, position: coverPos.value, height: Number(coverH.input.value) / 100 } : null,
    };
    const ok = await waSave(w.id, {
      name: nm, options, sources: [...picks], limit: Number(limit.value),
      crawl: { profiles: crawlOn.input.checked ? [...crawlPicks] : [], limit: Number(crawlLimit.value) },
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
  del.append(iconEl("ui-trash"), document.createTextNode("Xoá quy trình này"));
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

function waFieldRow(k, node) {
  const f = document.createElement("div");
  f.className = "wfa-src-info";
  const a = document.createElement("span");
  a.className = "wfa-k";
  a.textContent = k;
  f.append(a, node);
  return f;
}

function waBtn(text, cls, fn, icon) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = `btn small ${cls}`.trim();
  if (icon) b.appendChild(iconEl(icon));
  b.appendChild(document.createTextNode(text));
  b.addEventListener("click", (ev) => { ev.stopPropagation(); fn(ev); });
  return b;
}

// Phần mở rộng của một dòng: chuỗi các bước, tuỳ chọn, video sẽ chạy, lần chạy, khung sửa
function waBody(w) {
  const body = document.createElement("div");
  body.className = "wfa";
  const o = w.options || {};
  const st = w.stats || { total: 0, pending: 0, fresh: 0, retry: 0, done: 0, active: 0, failed: 0 };
  const cr = (w.crawl && w.crawl.profiles) || [];

  /* Chuỗi bước của quy trình, đúng thứ tự chạy */
  const flow = document.createElement("ol");
  flow.className = "wfa-steps";
  const editParts = o.auto_edit
    ? [o.auto_edit.trim_start || o.auto_edit.trim_end ? "cắt đầu/cuối" : "", o.auto_edit.logo ? "logo" : "", o.auto_edit.watermark ? "watermark" : "",
       (o.auto_edit.regions || []).length ? `che ${o.auto_edit.regions.length} vùng` : ""].filter(Boolean)
    : [];
  const langs = o.langs || [];
  const label = (l) => (typeof langLabel === "function" ? langLabel(l) : l);
  const orig = o.mode === "original";
  const studioStep = o.studio && o.save_product !== false
    ? [["Gửi sang Studio", `${o.studio.page} · ${o.studio.targets.map((t) => (t === "facebook" ? "Facebook" : "YouTube")).join(" + ")} · chờ bạn duyệt rồi đăng`]] : [];
  const steps = orig ? [
    ["Lấy video", cr.length ? `${cr.map((p) => p.name).join(", ")} · ${w.crawl.limit} video mới nhất mỗi kênh` : "Dùng video có sẵn trong Kho"],
    ["Chọn video", `${w.sources.length || cr.length ? "Theo nguồn đã chọn" : "Cả Kho"} · chưa xử lý thành công · tối đa ${w.limit} video mỗi lần`],
    ["Giữ video gốc", "Không dịch, không lồng tiếng, không render lại"],
    ["Chỉnh sửa tự động", o.auto_edit ? (editParts.join(", ") || "bật") : "Không"],
    ["Lưu thành phẩm", o.save_product !== false ? "Video gốc vào Kho (ClipNest / Thành phẩm)" : "Chỉ đánh dấu đã tải, không lưu bản sao"],
    ...studioStep,
  ] : [
    ["Lấy video", cr.length ? `${cr.map((p) => p.name).join(", ")} · ${w.crawl.limit} video mới nhất mỗi kênh` : "Dùng video có sẵn trong Kho"],
    ["Chọn video", `${w.sources.length || cr.length ? "Theo nguồn đã chọn" : "Cả Kho"} · chưa xử lý thành công · tối đa ${w.limit} video mỗi lần`],
    ["Dịch và lồng tiếng", `${langs.length} ngôn ngữ (${langs.slice(0, 4).map((l) => l.toUpperCase()).join(", ")}${langs.length > 4 ? `, +${langs.length - 4}` : ""}) · ${o.gender === "Male" ? "giọng nam" : "giọng nữ"}${o.rate ? ` · tốc độ ${o.rate > 0 ? "+" : ""}${o.rate}%` : ""}${o.src_lang ? ` · video gốc: ${label(o.src_lang)}` : ""}`],
    ["Dựng video", o.render ? [o.hard_subs ? (o.cover ? "che phụ đề gốc" : "giữ phụ đề gốc") : "", o.burn_subs ? "in phụ đề mới" : "", "xuất mp4"].filter(Boolean).join(" · ") : "Không dựng video (chỉ mp3 + phụ đề)"],
    ["Chỉnh sửa tự động", o.render && o.auto_edit ? (editParts.join(", ") || "bật") : "Không"],
    ["Lưu thành phẩm", o.render && o.save_product !== false ? "Vào Kho (ClipNest / Thành phẩm)" : "Không lưu vào Kho"],
    ...studioStep,
  ];
  const STEP_ICONS = { "Lấy video": "ui-download", "Chọn video": "ui-filter", "Dịch và lồng tiếng": "ui-globe", "Dựng video": "ui-film",
                       "Chỉnh sửa tự động": "ui-scissors", "Lưu thành phẩm": "ui-package", "Giữ video gốc": "ui-archive", "Gửi sang Studio": "ui-upload" };
  for (const [t, d] of steps) {
    const li = document.createElement("li");
    const b = document.createElement("b");
    b.append(iconEl(STEP_ICONS[t] || "ui-check", "step-ico"), document.createTextNode(t));
    const sm = document.createElement("span");
    sm.textContent = d;
    li.append(b, sm);
    flow.appendChild(li);
  }
  body.appendChild(flow);

  if (w.schedule.enabled && w.schedule.mode === "after_crawl") {
    const warn = document.createElement("div");
    warn.className = "wfa-warnline";
    warn.textContent = "Quy trình này chạy sau khi \"Chỉ lấy video về Kho\" (mục cuối trang) lấy xong. Đổi sang lịch riêng ở Chỉnh sửa → Nguồn video và lịch nếu muốn nó tự lấy video.";
    body.appendChild(warn);
  }

  const stats = document.createElement("div");
  stats.className = "wfa-stats";
  const stat = (n, text, tone) => {
    const t = document.createElement("div");
    t.className = "wfa-stat";
    if (tone) t.dataset.tone = tone;
    const v = document.createElement("b");
    v.textContent = String(n);
    const l = document.createElement("span");
    l.textContent = text;
    t.append(v, l);
    return t;
  };
  stats.append(stat(st.pending, st.retry ? `chờ xử lý (${st.retry} lỗi thử lại)` : "chờ xử lý", st.pending ? "todo" : ""),
               stat(st.done, "đã xong", st.done ? "ok" : ""), stat(st.active, "đang xử lý"), stat(st.failed, "lỗi quá số lần", st.failed ? "err" : ""));
  body.appendChild(stats);

  body.appendChild(waDetails(
    `Video sẽ xử lý ở lần chạy tới (${(w.next || []).length}${st.pending > (w.next || []).length ? ` trên ${st.pending}` : ""})`,
    (w.next || []).map((n) => ({
      text: n.title || "(Không có tiêu đề)",
      sub: [n.platform, n.channel, n.duration ? formatDuration(n.duration) : "", n.retry && n.error ? n.error : ""].filter(Boolean).join(" · "),
      badge: n.retry ? `Lỗi · thử lại ${n.attempts}/${w.max_attempts || 3}` : "Chưa xử lý", state: n.retry ? "error" : "none",
    })),
    "Không có video nào chờ xử lý khớp nguồn này. Chỉ lấy video đã có file trong Kho và chưa xử lý thành công (chưa chạy, hoặc lỗi thì thử lại tối đa " + (w.max_attempts || 3) + " lần).",
  ));
  body.appendChild(waDetails(
    `Kênh trong Kho khớp nguồn (${(w.channels || []).length})`,
    (w.channels || []).map((c) => ({ text: `${c.platform} / ${c.channel}`, sub: `${c.total} video · ${c.done} đã xong · ${c.pending} chờ xử lý` })),
    "Chưa có video nào trong Kho khớp nguồn này.",
  ));
  body.appendChild(waDetails(
    `Lịch sử chạy (${(w.history || []).length})`,
    (w.history || []).map((h) => ({
      text: `${timeLabel(h.started_at)} · ${h.trigger === "auto" ? "tự động" : "thủ công"}`,
      sub: `${WA_STATUS[h.status] || h.status} · xong ${h.ok}${h.failed ? `, lỗi ${h.failed}` : ""}${h.skipped ? `, bỏ qua ${h.skipped}` : ""}${(h.crawl || []).length ? ` · lấy video từ ${h.crawl.length} kênh` : ""}`,
    })),
    "Chưa có lần chạy nào.",
  ));

  const run = waRunBlock(w);
  if (run) body.appendChild(run);
  if (wa.editing.has(w.id)) body.appendChild(waEditPanel(w));
  return body;
}

function waCell(row, label, node, cls) {
  const td = document.createElement("td");
  td.dataset.label = label;
  if (cls) td.className = cls;
  if (typeof node === "string") td.textContent = node; else if (node) td.appendChild(node);
  row.appendChild(td);
  return td;
}

// Một quy trình = một dòng bảng; bấm dòng để mở chi tiết ngay bên dưới
function waRow(w) {
  const running = !!w.run && w.run.status === "running";
  const st = w.stats || {};
  const cr = (w.crawl && w.crawl.profiles) || [];
  const open = wa.open.has(w.id) || wa.editing.has(w.id);
  const tr = document.createElement("tr");
  tr.className = "wa-row" + (open ? " is-open" : "");
  tr.tabIndex = 0;
  tr.setAttribute("aria-expanded", String(open));
  const toggle = () => { if (wa.open.has(w.id)) { wa.open.delete(w.id); wa.editing.delete(w.id); } else wa.open.add(w.id); waRender(); };
  tr.addEventListener("click", toggle);
  tr.addEventListener("keydown", (e) => { if (e.target === tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggle(); } });

  const o = w.options || {};
  const nameBox = document.createElement("div");
  const nm = document.createElement("b");
  nm.textContent = w.name;
  const sum = document.createElement("small");
  sum.textContent = o.mode === "original"
    ? `Giữ video gốc${o.auto_edit ? " + chỉnh sửa" : ""}${o.save_product !== false ? " · lưu Kho" : ""}`
    : `${(o.langs || []).length} ngôn ngữ · ${o.render ? (o.auto_edit ? "xuất + chỉnh sửa" : "xuất video") : "chỉ mp3"}${o.render && o.save_product !== false ? " · lưu Kho" : ""}`;
  nameBox.append(nm, sum);
  waCell(tr, "Quy trình", nameBox, "wa-name");

  const src = cr.length ? `Lấy từ: ${cr.map((p) => p.name).join(", ")}` : w.sources.length ? w.sources.map((x) => x.replace("/", " / ")).join(", ") : "Cả Kho";
  waCell(tr, "Nguồn", src, "wa-src");
  waCell(tr, "Lịch", waScheduleText(w), "wa-sched");

  const counts = document.createElement("div");
  counts.className = "wa-counts";
  for (const [n, t, tone] of [[st.pending || 0, "chờ", "todo"], [st.done || 0, "xong", "ok"], [(st.failed || 0) + 0, "lỗi", "err"]]) {
    const c = document.createElement("span");
    c.dataset.tone = n ? tone : "";
    c.textContent = `${n} ${t}`;
    counts.appendChild(c);
  }
  waCell(tr, "Video", counts, "wa-counts-td");

  const state = document.createElement("div");
  state.className = "wa-state";
  const last = !running && w.history && w.history[0];
  if (running) {
    const items = (w.run && w.run.items) || [];
    const settled = items.filter((i) => ["done", "error", "paused", "cancelled", "skipped"].includes(i.status)).length;
    state.appendChild(stateBadge("running", w.run.stage ? "Đang lấy video" : `Đang chạy ${settled}/${items.length}`));
  } else if (last) {
    const t = document.createElement("small");
    t.textContent = `${timeLabel(last.started_at)}: ${WA_STATUS[last.status] || last.status}, xong ${last.ok}${last.failed ? `, lỗi ${last.failed}` : ""}`;
    state.appendChild(t);
  } else {
    const t = document.createElement("small");
    t.textContent = "Chưa chạy";
    state.appendChild(t);
  }
  waCell(tr, "Trạng thái", state, "wa-status");

  const auto = document.createElement("label");
  auto.className = "check";
  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.checked = !!w.schedule.enabled;
  cb.autocomplete = "off";
  cb.setAttribute("aria-label", `Tự chạy: ${w.name}`);
  cb.addEventListener("click", (e) => e.stopPropagation());
  cb.addEventListener("change", () => waSave(w.id, { schedule: { enabled: cb.checked, mode: w.schedule.mode, every_hours: w.schedule.every_hours, at: w.schedule.at } }));
  auto.addEventListener("click", (e) => e.stopPropagation());
  auto.appendChild(cb);
  waCell(tr, "Tự chạy", auto, "wa-auto");

  const acts = document.createElement("div");
  acts.className = "wa-acts";
  if (running) {
    acts.appendChild(waBtn("Huỷ", "secondary", async () => {
      try { await fetch(`/api/workflows/${encodeURIComponent(w.id)}/run`, { method: "DELETE" }); } catch {}
      waLoad();
    }, "ui-x"));
  } else {
    acts.appendChild(waBtn("Chạy ngay", "", () => waRun(w), "ui-play"));
  }
  acts.appendChild(waBtn(wa.editing.has(w.id) ? "Đóng" : "Chỉnh sửa", "secondary", () => {
    if (wa.editing.has(w.id)) wa.editing.delete(w.id); else { wa.editing.add(w.id); wa.open.add(w.id); }
    waRender();
  }, wa.editing.has(w.id) ? "ui-x" : "ui-edit"));
  waCell(tr, "", acts, "wa-actions");
  return tr;
}

function waRender() {
  const box = $("wa-list");
  box.textContent = "";
  $("wa-empty").style.display = wa.list.length ? "none" : "block";
  const r = wa.ready;
  const warn = $("wa-warn");
  const onlyOriginal = wa.list.length > 0 && wa.list.every((w) => (w.options || {}).mode === "original");
  warn.textContent = onlyOriginal ? "" : r && !(r.editor && r.tts)
    ? "Quy trình cần ffmpeg và edge-tts (xem tab Quy trình), máy chưa đủ nên chưa chạy được."
    : r && !r.stt
      ? "Chưa có bộ nhận dạng giọng nói: chỉ video YouTube có phụ đề chạy được, các video còn lại sẽ báo lỗi."
      : "";
  warn.style.display = warn.textContent ? "block" : "none";
  if (!wa.list.length) return;
  const table = document.createElement("table");
  table.className = "wa-table";
  const head = document.createElement("thead");
  const hr = document.createElement("tr");
  for (const h of ["Quy trình", "Nguồn", "Lịch", "Video", "Trạng thái", "Tự chạy", ""]) {
    const th = document.createElement("th");
    th.textContent = h;
    hr.appendChild(th);
  }
  head.appendChild(hr);
  const tbody = document.createElement("tbody");
  for (const w of wa.list) {
    tbody.appendChild(waRow(w));
    if (wa.open.has(w.id) || wa.editing.has(w.id)) {
      const tr = document.createElement("tr");
      tr.className = "wa-detail";
      const td = document.createElement("td");
      td.colSpan = 7;
      td.appendChild(waBody(w));
      tr.appendChild(td);
      tbody.appendChild(tr);
    }
  }
  table.append(head, tbody);
  const wrap = document.createElement("div");
  wrap.className = "wa-tablewrap";
  wrap.appendChild(table);
  box.appendChild(wrap);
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
  wa.open.delete(w.id);
  wa.editing.delete(w.id);
  if (!confirm(`Xoá quy trình "${w.name}"? Video đã xử lý và kết quả đã tạo vẫn được giữ.`)) return;
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(w.id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error((await jsonOrEmpty(res)).detail || "Không xoá được");
  } catch (e) {
    toast(typeof e.message === "string" ? e.message : "Không xoá được");
  }
  waLoad();
}

// Quy trình mới: tuỳ chọn mặc định lấy từ Cài đặt (ngôn ngữ, giọng, tốc độ, kiểu phụ đề...), sau đó mở khung Chỉnh sửa để tinh chỉnh
function waDefaultOptions() {
  const langs = [...new Set(["vi", ...(settings.langs || [])])];
  return {
    langs, gender: settings.gender, voices: Object.keys(settings.voices).length ? { ...settings.voices } : null, rate: settings.rate,
    render: settings.render, export_srt: settings.srt, burn_subs: settings.render && settings.burn, srt_facebook: settings.fbSrt,
    sub_style: subStyleBody(), genre: settings.genre || null, style_note: settings.styleNote || null,
    orig_volume: settings.origVol, duck: settings.duck, vi_keep: true, save_product: true, mode: "dub",
  };
}

$("wa-new").addEventListener("click", async () => {
  const name = (prompt("Tên quy trình mới:", "Quy trình " + (wa.list.length + 1)) || "").trim();
  if (!name) return;
  try {
    const res = await fetch("/api/workflows", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, options: waDefaultOptions(), sources: [], limit: 5, schedule: { mode: "daily", at: "08:00", every_hours: 6 } }),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không tạo được quy trình");
    wa.list = d.workflows;
    wa.ready = d.ready;
    const created = d.workflows[d.workflows.length - 1];
    wa.open.add(created.id);
    wa.editing.add(created.id);
    waRender();
  } catch (e) {
    toast(e.message);
  }
});

(async () => {
  await Promise.all([waLoadKho(), waLoadProfiles(), typeof loadDubStatus === "function" ? loadDubStatus() : null, typeof loadGenres === "function" ? loadGenres() : null,
    typeof loadEditStatus === "function" ? loadEditStatus() : null]);
  waLoad();
})();
