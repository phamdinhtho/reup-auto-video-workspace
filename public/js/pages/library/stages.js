// Trang Kho: các bước của quy trình chuẩn của một video (GET /api/library/{id}/stages), hiện trong hộp xem video, kèm
// nút "Chạy lại từ bước này" (POST /api/library/{id}/stages/{key}/rerun). Công đoạn nào cũng do backend định nghĩa
// (dung_video/services/quy_trinh_chuan.py): thêm công đoạn mới ở đó là tự hiện ở đây, không phải sửa file này.
const STAGE_BADGE = {
  done: ["done", "Đã xong"], stale: ["paused", "Cần làm lại"], pending: ["none", "Chưa chạy"],
  running: ["running", "Đang chạy"], failed: ["error", "Lỗi"],
};

async function loadStages(i) {
  const box = $("lp-stages");
  const list = $("lp-stages-list");
  list.textContent = "";
  $("lp-stages-note").textContent = "";
  box.hidden = true;
  if (isProduct(i)) return;
  let d;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/stages`);
    d = await jsonOrEmpty(res);
    if (!res.ok) return;
  } catch {
    return;
  }
  if (!lp.item || lp.item.id !== i.id) return;                      // đã đóng hoặc mở video khác trong lúc chờ
  const rows = (d.stages || []).filter((s) => s.state !== "off");   // chỉ hiện bước áp dụng với cấu hình của quy trình
  const touched = rows.some((s) => s.key !== "download" && s.state !== "pending");
  if (!d.workflow && !touched) return;                              // chưa quy trình nào xử lý video này: không có gì để hiện
  $("lp-stages-note").textContent = d.workflow_name
    ? `Theo quy trình «${d.workflow_name}». Chạy lại từ một bước sẽ xoá kết quả của bước đó và các bước phía sau, rồi quy trình tự xử lý lại ở lần chạy tới.`
    : "";
  const running = !!(i.flow && i.flow.status === "running");
  for (const s of rows) {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.className = "ls-name";
    name.textContent = s.label;
    const [state, text] = STAGE_BADGE[s.state] || STAGE_BADGE.pending;
    li.append(name, stateBadge(state, text));
    if (s.key !== "download" && (s.state === "done" || s.state === "stale")) {         // xem kết quả đã lưu của bước, không chạy gì
      const v = document.createElement("button");
      v.type = "button";
      v.className = "btn secondary small";
      v.textContent = "Xem";
      v.title = "Xem kết quả đã lưu của bước này (không chạy lại)";
      v.addEventListener("click", () => viewStage(i, s));
      li.appendChild(v);
    }
    if (s.key !== "download" && !s.manual && !running) {            // dấu làm tay (đã gửi Studio) không có gì để "chạy lại"
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn secondary small";
      b.textContent = "Chạy lại từ bước này";
      b.addEventListener("click", () => rerunStage(i, s));
      li.appendChild(b);
    }
    if (s.error) {
      const e = document.createElement("div");
      e.className = "ls-err";
      e.textContent = s.error;
      li.appendChild(e);
    }
    list.appendChild(li);
  }
  box.hidden = !rows.length;
}

async function rerunStage(i, s) {
  if (!(await confirmDialog(`Kết quả đã lưu của bước "${s.label}" và các bước phía sau sẽ bị xoá; video được xử lý lại ở lần chạy tới của quy trình.`, { title: "Chạy lại từ bước này?", ok: "Chạy lại", danger: true }))) return;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/stages/${encodeURIComponent(s.key)}/rerun`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(d.detail || "Không đặt lại được");
    toast("✓ Đã đặt video về trước bước này, chờ quy trình chạy tới");
  } catch (e) {
    toast(e.message || "Không đặt lại được");
  }
  await loadLibrary();                                              // dấu "chưa xử lý" của mục đổi theo
  const fresh = lib.items.find((x) => x.id === i.id);
  if (fresh && lp.item && lp.item.id === i.id) { lp.item = fresh; loadStages(fresh); }
}

// ---------------------------------------------------------------- Xem kết quả đã lưu của một bước
// Dữ liệu từ GET /api/library/{id}/stages/{key}/result (dung_video/services/xem_ket_qua_buoc.py): { kind, ... } với kind là
// cues | translation | audio | video | image | info | empty. Mọi chữ lấy từ server đều gán bằng textContent.
function svTime(sec) {
  const t = Math.max(0, Math.round(Number(sec) || 0));
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

function svEl(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}

function svCues(d) {
  const box = svEl("div");
  box.appendChild(svEl("p", "cf-text", `${d.cues.length} dòng${d.lang_name ? " · " + d.lang_name : ""}${d.by ? " · lấy bằng " + d.by : ""}`));
  const list = svEl("div", "sv-list");
  d.cues.forEach((c) => {
    const row = svEl("div", "sv-row");
    row.append(svEl("span", "sv-time", svTime(c[0])), svEl("span", "sv-text", c[2]));
    list.appendChild(row);
  });
  box.appendChild(list);
  return box;
}

function svTranslation(d) {
  const box = svEl("div");
  const pick = svEl("select", "text-input");
  pick.setAttribute("aria-label", "Ngôn ngữ của bản dịch");
  d.langs.forEach((l, n) => {
    const o = document.createElement("option");
    o.value = String(n);
    o.textContent = `${l.name} (${l.texts.length} dòng)`;
    pick.appendChild(o);
  });
  const list = svEl("div", "sv-list");
  const note = svEl("p", "cf-text sv-note");      // bản dịch chưa đủ sạch để dùng lại: server nói rõ vì sao (xem xem_ket_qua_buoc._translate)
  const draw = () => {
    list.textContent = "";
    const l = d.langs[Number(pick.value)];
    note.textContent = l.note || "";
    note.hidden = !l.note;
    l.texts.forEach((t, k) => {
      const src = d.source[k];
      const row = svEl("div", "sv-row sv-two");
      row.append(svEl("span", "sv-time", src ? svTime(src[0]) : String(k + 1)), svEl("span", "sv-src", src ? src[2] : ""), svEl("span", "sv-text", t));
      list.appendChild(row);
    });
  };
  pick.addEventListener("change", draw);
  box.append(pick, note, list);
  draw();
  return box;
}

function svAudio(d) {
  const box = svEl("div", "sv-tracks");
  d.tracks.forEach((t) => {
    const row = svEl("div", "sv-track");
    const audio = document.createElement("audio");
    audio.controls = true;
    audio.preload = "none";
    audio.src = t.url;
    row.append(svEl("b", "", t.name), audio);
    box.appendChild(row);
    if (t.note) box.appendChild(svEl("p", "cf-text sv-note", t.note));
  });
  return box;
}

function svVideo(d) {
  const box = svEl("div");
  const video = document.createElement("video");
  video.controls = true;
  video.preload = "metadata";
  video.className = "sv-video";
  video.src = d.url;
  webSafeVideo(video);
  box.append(svEl("p", "cf-text", d.title || ""), video);
  return box;
}

function svInfo(d) {
  const table = svEl("div", "sv-info");
  d.rows.forEach(([k, v]) => {
    const row = svEl("div", "sv-row");
    row.append(svEl("b", "sv-key", k), svEl("span", "sv-text", v));
    table.appendChild(row);
  });
  return table;
}

function svImage(d) {
  const img = document.createElement("img");
  img.className = "sv-image";
  img.alt = "";
  img.src = d.url;
  return img;
}

const SV_RENDER = { cues: svCues, translation: svTranslation, audio: svAudio, video: svVideo, info: svInfo, image: svImage };

function showStageResult(title, d) {
  const dlg = document.createElement("dialog");
  dlg.className = "confirm-dlg stage-view";
  const inner = svEl("div", "dlg-inner cf-inner");
  inner.appendChild(svEl("h3", "", title));
  const render = SV_RENDER[d.kind];
  inner.appendChild(render ? render(d) : svEl("p", "cf-text", d.message || "Bước này chưa có gì để xem."));
  const acts = svEl("div", "set-actions cf-actions");
  const close = svEl("button", "btn secondary", "Đóng");
  close.type = "button";
  close.addEventListener("click", () => dlg.close());
  acts.appendChild(close);
  inner.appendChild(acts);
  dlg.appendChild(inner);
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener("close", () => dlg.remove());      // gỡ cả trình phát để dừng tiếng/hình
  document.body.appendChild(dlg);
  dlg.showModal();
}

async function viewStage(i, s) {
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/stages/${encodeURIComponent(s.key)}/result`);
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không xem được kết quả");
    showStageResult(s.label, d);
  } catch (e) {
    toast(e.message || "Không xem được kết quả");
  }
}
