// Quy trình theo lịch, khung chỉnh sửa: các mục cơ bản (cách xử lý, thông tin chung, lấy video từ kênh, nguồn và lịch).
// Mỗi hàm dựng một mục, nhận ctx { w, o, box, add } và trả về các ô mà mục khác hoặc nút Lưu cần đọc.

// Ô chọn số video: các mức gợi ý cộng với giá trị đang lưu nếu nó không nằm trong đó. Quy trình tạo từ tab Quy trình 3 lưu số bất kỳ từ 1 đến 50 (mặc định 3);
// trước đây giá trị lạ bị hiện thành mức mặc định rồi bị GHI ĐÈ khi bấm Lưu. `fallback` dùng khi chưa có giá trị hợp lệ.
function waSoVideoOptions(select, levels, current, fallback, text) {
  const hopLe = Number.isInteger(current) && current >= 1 && current <= 50;
  for (const n of [...new Set([...levels, ...(hopLe ? [current] : [])])].sort((a, b) => a - b)) {
    const op = document.createElement("option");
    op.value = String(n);
    op.textContent = text(n);
    select.appendChild(op);
  }
  select.value = String(hopLe ? current : fallback);
}

// Mục 0. Cách xử lý: dịch/lồng tiếng/dựng lại video, hay giữ video gốc
function waEditMode(ctx) {
  const { w, o, add } = ctx;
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
  return { inputs: modeInputs, isOrig, hint: modeHint, sec: secMode };
}

// Mục 1. Thông tin chung: tên + ngôn ngữ
function waEditGeneral(ctx) {
  const { w, o, add } = ctx;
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
  return { name, langs, langInputs, chosenLangs, langsField, sec: secGeneral };
}

// Mục 1b. Lấy video mới từ kênh đã lưu (crawl) trước khi xử lý
function waEditCrawl(ctx) {
  const { w, add } = ctx;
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
  waSoVideoOptions(crawlLimit, [1, 3, 5, 10, 20, 30, 50], crawlCfg.limit, 20, (n) => `${n} video mới nhất mỗi kênh`);
  const crawlHint = document.createElement("div");
  crawlHint.className = "hint";
  crawlHint.textContent = "Mỗi lần chạy: lấy video mới của các kênh này về Kho (bỏ qua video đã có), rồi xử lý các video của những kênh này chưa xử lý thành công. Chỉ video của các kênh đã chọn mới được xử lý (cùng với nguồn tick ở mục Nguồn).";
  const crawlSub = waGate(crawlOn, waField("Kênh đã lưu", crawlBox), waField("Số video kiểm tra mỗi kênh", crawlLimit), crawlHint);
  const secCrawl = add(waSection("Lấy video từ kênh", false, () => (crawlOn.input.checked ? `${crawlPicks.size} kênh · ${crawlLimit.value} video mới nhất` : "Không (dùng video có sẵn trong Kho)")));
  secCrawl.body.append(crawlOn.el, crawlSub);
  return { on: crawlOn, picks: crawlPicks, limit: crawlLimit, sec: secCrawl };
}

// Mục 7. Nguồn video và lịch
function waEditSchedule(ctx) {
  const { w, add } = ctx;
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
  waSoVideoOptions(limit, [1, 3, 5, 10, 20, 50], w.limit, 5, (n) => `${n} video mỗi lần`);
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
  for (const n of [1, 2, 3, 4, 6, 12, 24, 48]) {
    const op = document.createElement("option");
    op.value = String(n);
    op.textContent = `mỗi ${n} giờ`;
    hours.appendChild(op);
  }
  hours.value = String([1, 2, 3, 4, 6, 12, 24, 48].includes(w.schedule.every_hours) ? w.schedule.every_hours : 6);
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
  // Khung giờ chạy tự động (chỉ giới hạn lần tự chạy theo lịch, "Chạy ngay" không bị chặn); có thể qua nửa đêm
  const winOn = waToggle("Chỉ tự chạy trong khung giờ (ví dụ ban đêm để máy rảnh lúc làm việc)", !!w.schedule.window_on);
  const winFrom = document.createElement("input");
  winFrom.className = "text-input";
  winFrom.type = "time";
  winFrom.value = w.schedule.window_from || "22:00";
  winFrom.setAttribute("aria-label", "Khung giờ bắt đầu");
  const winTo = document.createElement("input");
  winTo.className = "text-input";
  winTo.type = "time";
  winTo.value = w.schedule.window_to || "06:00";
  winTo.setAttribute("aria-label", "Khung giờ kết thúc");
  const winRow = document.createElement("div");
  winRow.className = "wfa-row";
  const winHint = document.createElement("div");
  winHint.className = "hint";
  winHint.textContent = "Chỉ áp cho lần tự chạy theo lịch (kể cả \"Sau khi lấy video\"): đến hạn ngoài khung giờ thì chờ khung mở. Hết khung giờ giữa chừng thì không nhận video mới (video đang dở vẫn chạy xong), phần còn lại chờ lần tới. Bấm \"Chạy ngay\" thì chạy bất kể giờ.";
  winRow.append(document.createTextNode("Từ"), winFrom, document.createTextNode("đến"), winTo);
  const winGate = waGate(winOn, winRow, winHint);
  const secSrc = add(waSection("Nguồn video và lịch", false, () =>
    `${picks.size ? `${picks.size} nguồn` : "Cả Kho"} · ${limit.value} video/lần · ${WA_MODES[mode.value]}${winOn.input.checked ? ` · ${winFrom.value}–${winTo.value}` : ""}`));
  secSrc.body.append(waField("Nguồn video trong Kho (không chọn gì = cả Kho)", srcBox), waField("Số video và lịch chạy", row), winOn.el, winGate);
  return { picks, limit, mode, hours, at, winOn, winFrom, winTo, sec: secSrc };
}

