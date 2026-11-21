// Quy trình theo lịch: các mảnh giao diện nhỏ dùng chung (công tắc, ô nhập, thanh trượt, mục gập) và khối tiến độ chạy.

// Giờ dạng ngắn (ví dụ "06/11/2026 10:30"); trước đây nằm ở schedule.js, file đó nay chỉ còn khung lấy video ở trang Kênh đã lưu
function timeLabel(sec) {
  return new Date(sec * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
}

// Tên ngắn của khung hình xuất (AutoEdit.format) dùng ở tóm tắt mục và danh sách quy trình
const WA_FRAME_NAMES = { reels: "dọc 9:16", youtube: "ngang 16:9", square: "vuông 1:1" };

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
  const win = s.window_on ? ` · chỉ chạy ${s.window_from}–${s.window_to}${s.in_window ? "" : " (đang ngoài khung giờ)"}` : "";
  return (s.next_run ? `${t} · lần tới ${timeLabel(s.next_run)}` : t) + win;
}

// Các bước của tác vụ (job.steps): mỗi bước một dòng, bước chạy song song cùng hiện "Đang chạy" một lúc; bước xong ghi số giây để thấy bước nào tốn thời gian
const WA_BUOC_TEXT = { pending: "Chờ", running: "Đang chạy", done: "Xong", error: "Lỗi", skip: "Bỏ qua" };

// `khoa`: nhớ người dùng đã mở/đóng mục "Chi tiết N bước" qua các lần tự làm mới bảng (giuMo, shared/core.js)
function waStepsEl(steps, open, khoa) {
  const list = document.createElement("ul");
  list.className = "wfa-bsteps";
  const now = Date.now() / 1000;
  for (const b of steps) {
    const li = document.createElement("li");
    li.dataset.state = b.status;
    const nm = document.createElement("span");
    nm.className = "bs-name";
    nm.textContent = b.name || b.key;
    const meta = document.createElement("span");
    meta.className = "bs-meta";
    const pct = b.status === "running" && b.percent != null ? ` ${b.percent}%` : "";
    const sec = b.seconds != null ? ` · ${b.seconds}s` : b.status === "running" && b.started ? ` · ${Math.max(0, Math.round(now - b.started))}s` : "";
    meta.textContent = `${WA_BUOC_TEXT[b.status] || b.status}${pct}${sec}`;
    li.append(nm, meta);
    if (b.detail) {
      const d = document.createElement("div");
      d.className = "bs-detail hint";
      d.textContent = b.detail;
      li.appendChild(d);
    }
    list.appendChild(li);
  }
  if (open) return list;
  const det = document.createElement("details");
  det.className = "wfa-bsteps-wrap";
  const sum = document.createElement("summary");
  sum.textContent = `Chi tiết ${steps.length} bước`;
  det.append(sum, list);
  if (khoa) giuMo(det, khoa);
  return det;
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
  if (run.note) {
    const nt = document.createElement("div");
    nt.className = "hint";
    nt.textContent = run.note;
    box.appendChild(nt);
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
    if (i.steps && i.steps.length) row.appendChild(waStepsEl(i.steps, i.status === "running", `${w.id}:buoc:${i.id || i.title}`));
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

// `half`: ô nhỏ (chọn, số, thanh trượt) chỉ chiếm nửa hàng, hai ô liền nhau xếp thành hai cột; mặc định ô chiếm trọn hàng (xem .wfa-sub trong CSS)
function waField(label, control, half) {
  const f = document.createElement("div");
  f.className = "fgroup" + (half ? " is-half" : "");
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
                      "Phụ đề .srt": "ui-captions", "Đăng bằng trình duyệt": "ui-zap", "Dịch": "ui-globe", "Tiếng gốc": "ui-volume", "Nguồn video và lịch": "ui-calendar" };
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

