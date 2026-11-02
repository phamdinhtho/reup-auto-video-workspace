// Tab Quy trình 4: reup BÀI ĐĂNG (ảnh + chữ) của một kênh YouTube lên Facebook (backend/services/tu_dong_hoa/bai_dang.py, API /api/bai-dang).
// Form chỉ chụp lựa chọn rồi gọi POST /api/bai-dang/chay; server làm hết (lấy bài đăng, chọn bài chưa đăng, dịch, tải ảnh, đăng bằng trình duyệt thật)
// và ở đây chỉ hiện tiến độ, cùng kiểu khung "Tiến trình" của quy trình 3: mỗi bước là một ô, chi tiết từng bài nằm trong ô. Dữ liệu lấy từ
// GET /api/bai-dang/chay/{id}. Nơi đăng KHÔNG được nhớ qua các lần mở trang và đăng thật luôn hỏi xác nhận: đăng công khai khó thu hồi.
// Chữ của bài là dữ liệu không tin cậy (từ YouTube): chỉ gán bằng textContent.
const wp = { busy: false, runId: null, profiles: [], dich: [], nenTang: {}, run: null };
const WP_INPUTS_KEY = "clipnest-posts-inputs";
const WP_POLL_MS = 1500;
const WP_EXCERPT = 90;                                  // số ký tự chữ của bài hiện trong dòng chi tiết
const wpProgress = createProgress($("wp-pbar"));

const wpSleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function wpFetch(url, method = "GET", body) {
  const res = await fetch(url, body === undefined ? { method } : { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không thực hiện được yêu cầu");
  return d;
}

function wpStep(i, state, text, pct = null) {
  const li = $("wp-steps").children[i];
  li.dataset.state = state;
  li.querySelector("small").textContent = text || "";
  stepBar(li, state, pct);
}

// Khung chi tiết nằm ngay dưới dòng mô tả của ô bước i (các dòng dùng chung kiểu `.sw-check` với quy trình 2 và 3)
function wpBox(i) {
  const li = $("wp-steps").children[i];
  let box = li.querySelector(".sw-checks");
  if (!box) {
    box = document.createElement("div");
    box.className = "sw-checks";
    li.querySelector("small").after(box);
  }
  return box;
}

// Điền các dòng chi tiết của bước i: { state: done | error | run | pending, who, src, msg, actions?: [{ label, fn }] }
function wpRows(i, rows) {
  const box = wpBox(i);
  box.textContent = "";
  for (const r of rows) {
    const row = document.createElement("div");
    row.className = "sw-check";
    row.dataset.state = r.state;
    const mark = document.createElement("span");
    mark.className = "sw-check-mark";
    mark.textContent = r.state === "done" ? "✓" : r.state === "error" ? "✗" : r.state === "run" ? "…" : "·";
    const who = document.createElement("span");
    who.className = "sw-check-role";
    who.textContent = r.who;
    const src = document.createElement("span");
    src.className = "sw-check-src";
    src.textContent = r.src || "";
    const msg = document.createElement("span");
    msg.className = "sw-check-msg";
    msg.textContent = r.msg || "";
    row.append(mark, who, src, msg);
    for (const a of r.actions || []) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn small secondary";
      btn.textContent = a.label;
      btn.addEventListener("click", async () => {
        for (const b of row.querySelectorAll("button")) b.disabled = true;
        try {
          msg.textContent = await a.fn();
          row.dataset.state = "done";                  // đã xử lý xong: bỏ dấu ✗, các nút giữ khoá để khỏi bấm lại
          mark.textContent = "✓";
        } catch (e) { msg.textContent = e.message; for (const b of row.querySelectorAll("button")) b.disabled = false; }
      });
      row.appendChild(btn);
    }
    box.appendChild(row);
  }
}

function wpSetError(msg) {
  $("wp-error").textContent = msg;
  $("wp-error").style.display = msg ? "block" : "none";
}

/* ----- Nhớ kênh, số bài và các lựa chọn nội dung lần trước (nơi đăng và chạy thử thì không nhớ) ----- */
function wpSaveInputs() {
  try { localStorage.setItem(WP_INPUTS_KEY, JSON.stringify({ channel: $("wp-channel").value, limit: $("wp-limit").value, dich: $("wp-dich").checked, ai: $("wp-ai").checked })); } catch { /* không có localStorage thì thôi */ }
}
function wpReadInputs() {
  try { return JSON.parse(localStorage.getItem(WP_INPUTS_KEY) || "null") || {}; } catch { return {}; }
}
{
  const saved = wpReadInputs();
  const limit = Number(saved.limit);
  if (Number.isInteger(limit) && limit >= 1 && limit <= 30) $("wp-limit").value = String(limit);
  if (typeof saved.dich === "boolean") $("wp-dich").checked = saved.dich;
  if (typeof saved.ai === "boolean") $("wp-ai").checked = saved.ai;
}

/* ----- Kênh YouTube đã lưu ----- */
const wpIsYoutube = (p) => String((p && p.platform) || "").toLowerCase() === "youtube";

async function wpLoadChannels(select) {
  const sel = $("wp-channel");
  const want = select || sel.value || wpReadInputs().channel || "";
  let list = [];
  try { list = (await wpFetch("/api/profiles")).profiles.filter(wpIsYoutube); } catch { /* không hỏi được thì chỉ còn ô dán link */ }
  wp.profiles = list;
  sel.textContent = "";
  const none = document.createElement("option");
  none.value = "";
  none.textContent = list.length ? "Chọn kênh YouTube đã lưu" : "Chưa lưu kênh YouTube nào: dán link kênh ở ô bên dưới";
  sel.appendChild(none);
  for (const p of list) {
    const o = document.createElement("option");
    o.value = p.id;
    o.textContent = p.name_vi || p.name || p.url;
    sel.appendChild(o);
  }
  sel.value = list.some((p) => p.id === want) ? want : "";
}

// Kênh dùng cho lần chạy: kênh đã chọn, hoặc link vừa dán (kiểm tra, rồi lưu vào Kênh đã lưu nếu chưa có)
async function wpChannel() {
  const link = $("wp-url").value.trim();
  if (!link) {
    const p = wp.profiles.find((x) => x.id === $("wp-channel").value);
    if (!p) throw new Error("Hãy chọn một kênh YouTube đã lưu hoặc dán link kênh.");
    return p;
  }
  const found = await wpFetch("/api/profiles/resolve", "POST", { url: link });
  if (!wpIsYoutube(found)) throw new Error("Quy trình này chỉ lấy bài đăng từ kênh YouTube.");
  if (found.kind !== "channel") throw new Error("Đây là link video. Hãy dán link kênh YouTube (dạng youtube.com/@tênkênh).");
  const p = found.saved || await wpFetch("/api/profiles", "POST", { url: found.url });
  $("wp-url").value = "";
  await wpLoadChannels(p.id);
  return p;
}

/* ----- Nơi đăng: chỉ các nơi đăng Facebook đã lưu (page hoặc tài khoản cá nhân), chọn đúng MỘT ----- */
const wpChosen = () => { const i = $("wp-dang-list").querySelector("input:checked"); return i ? i.value : ""; };
const wpLabel = (d) => `${d.ten} (${d.loai === "page" ? "Page" : "tài khoản cá nhân"})`;

function wpSyncBar() {
  const limit = Number($("wp-limit").value) || 0;
  const d = wp.dich.find((x) => x.id === wpChosen());
  const thu = $("wp-thu").checked;
  $("wp-bar-note").textContent = !d ? "Chọn một nơi đăng Facebook để chạy."
    : `Quét ${limit} bài đăng mới nhất rồi ${thu ? "chạy thử (không đăng) tới" : "đăng các bài ảnh chưa đăng lên"} ${wpLabel(d)}${$("wp-dich").checked ? ", chữ được dịch sang tiếng Việt" : ""}${$("wp-ai").checked ? ", AI chỉnh sửa chữ" : ""}; chỉ đăng chữ, không link, không nguồn.`;
  $("wp-run").querySelector("span").textContent = thu ? "Chạy thử" : "Chạy quy trình";
}

function wpRenderDang(d) {
  const box = $("wp-dang-list");
  const keep = wpChosen();
  box.textContent = "";
  wp.dich = ((d && d.dich) || []).filter((x) => x.nen_tang === "facebook");
  wp.nenTang = (d && d.nen_tang) || {};
  const logged = !!(wp.nenTang.facebook || {}).dang_nhap_luc;
  for (const x of wp.dich) {
    const label = document.createElement("label");
    label.className = "check";
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "wp-dang";
    input.value = x.id;
    input.disabled = !logged;
    input.checked = logged && keep === x.id;
    input.autocomplete = "off";
    const t = document.createElement("span");
    t.textContent = `${wpLabel(x)}${logged ? "" : " · chưa đăng nhập"}`;
    label.append(input, t);
    box.appendChild(label);
  }
  $("wp-dang-note").textContent = !d ? "Không hỏi được danh sách nơi đăng."
    : !wp.dich.length ? "Chưa lưu nơi đăng Facebook nào: vào trang Lịch, mục \"Nơi đăng\" để lưu page hoặc tài khoản cá nhân và đăng nhập."
    : !logged ? "Chưa đăng nhập Facebook: đăng nhập ở trang Lịch, mục \"Nơi đăng\"."
    : "Bài được đăng CÔNG KHAI, mỗi lần một bài, bằng cửa sổ trình duyệt của AutoReup. Sẽ hỏi xác nhận trước khi chạy thật.";
  wpSyncBar();
}

async function wpLoadDang() {
  try { wpRenderDang(await wpFetch("/api/dang")); } catch { wpRenderDang(null); }
}

const wpRefresh = () => Promise.all([wpLoadChannels(), wpLoadDang()]);

/* ----- Tiến trình: mỗi bước một ô, chi tiết từng bài trong ô ----- */
const wpWho = (i) => `Bài ${i + 1}`;
function wpSrc(b) {
  const t = String(b.noi_dung || "").replace(/\s+/g, " ").trim();
  const chu = t ? (t.length > WP_EXCERPT ? t.slice(0, WP_EXCERPT) + "…" : t) : "(chỉ có ảnh)";
  return `${chu} · ${b.so_anh} ảnh${b.thoi_gian ? ` · ${b.thoi_gian}` : ""}`;
}

// Bước 1 (chọn bài): bài được chọn hiện dấu ✓, bài bị bỏ qua hiện dấu chấm kèm lý do
function wpChonRow(b, i) {
  const base = { who: wpWho(i), src: wpSrc(b) };
  if (b.chon) return { ...base, state: "done", msg: "Sẽ đăng" };
  return { ...base, state: "pending", msg: b.ly_do || "Chờ chọn" };
}

// Bước 2 (dịch)
function wpDichRow(b, i, stepState) {
  const base = { who: wpWho(i), src: wpSrc(b) };
  if (b.dich === "xong") return { ...base, state: "done", msg: "Đã dịch sang tiếng Việt" };
  if (b.dich === "giu") return { ...base, state: "done", msg: "Giữ nguyên (đã là tiếng Việt hoặc không có chữ)" };
  if (b.dich === "loi") return { ...base, state: "error", msg: "Không dịch được, đăng bằng chữ gốc" };
  return { ...base, state: stepState === "run" ? "run" : "pending", msg: stepState === "skip" ? "Không dịch: đăng đúng chữ gốc" : "Chờ tới lượt" };
}

// Bước 3 (AI chỉnh sửa): hiện luôn đoạn chữ cuối cùng sẽ đăng (`ket_qua`, đã bỏ link và nguồn) để thấy AI đã sửa ra sao
const wpKetQua = (b) => (b.ket_qua ? `Chữ sẽ đăng: «${b.ket_qua}»` : "Không còn chữ nào: chỉ đăng ảnh.");
function wpAiRow(b, i, stepState) {
  const base = { who: wpWho(i), src: wpSrc(b) };
  if (b.ai === "xong") return { ...base, state: "done", msg: `AI đã chỉnh sửa. ${wpKetQua(b)}` };
  if (b.ai === "giu") return { ...base, state: "done", msg: `Giữ nguyên (không nhờ AI, bài rỗng hoặc AI trả bản bất thường), đã bỏ link và nguồn. ${wpKetQua(b)}` };
  if (b.ai === "loi") return { ...base, state: "error", msg: `AI không chạy được: đăng chữ đã lọc link và nguồn bằng mã. ${wpKetQua(b)}` };
  return { ...base, state: stepState === "run" ? "run" : "pending", msg: stepState === "skip" ? "Không bật AI: đăng chữ đã lọc link và nguồn bằng mã" : "Chờ tới lượt" };
}

// Bước 4 (ảnh)
function wpAnhRow(b, i, stepState) {
  const base = { who: wpWho(i), src: wpSrc(b) };
  if (b.anh === "xong") return { ...base, state: "done", msg: `Đã tải ${b.so_anh} ảnh` };
  if (b.anh === "loi") return { ...base, state: "error", msg: b.loi || "Không tải được ảnh" };
  return { ...base, state: stepState === "run" ? "run" : "pending", msg: "Chờ tới lượt" };
}

// Bước 5 (đăng). Bài `kiem_tra` = đã bấm Đăng nhưng chưa rõ đã lên: chờ người dùng xem Facebook rồi chọn (chỉ hiện nút khi lần chạy đã xong)
function wpDangRow(b, i, run) {
  const base = { who: wpWho(i), src: wpSrc(b) };
  if (b.dang === "xong") return { ...base, state: "done", msg: "Đã đăng" };
  if (b.dang === "chay_thu") return { ...base, state: "done", msg: b.ghi_chu || "Chạy thử xong, chưa đăng" };
  if (b.dang === "dang") return { ...base, state: "run", msg: b.ghi_chu || "Đang đăng..." };
  if (b.dang === "loi") return { ...base, state: "error", msg: `${b.loi || "Lỗi khi đăng"}. Chạy lại sẽ thử đăng lại bài này.` };
  if (b.dang === "kiem_tra") {
    const dat = (trang_thai, ok) => async () => {
      await wpFetch(`/api/bai-dang/${encodeURIComponent(b.khoa)}/dat-lai`, "POST", { dich_id: run.dich.id, trang_thai });
      return ok;
    };
    return { ...base, state: "error", msg: b.loi || "Chưa rõ bài đã lên chưa: kiểm tra Facebook.",
             actions: run.trang_thai === "running" ? [] : [{ label: "Bài đã lên Facebook", fn: dat("da_dang", "Đã ghi nhận: bài đã lên, sẽ không đăng lại.") },
                                                          { label: "Chưa lên, cho đăng lại", fn: dat("chua", "Đã đặt lại: lần chạy sau sẽ đăng lại bài này.") }] };
  }
  if (b.chon) return { ...base, state: "pending", msg: b.ly_do || "Chờ tới lượt đăng" };
  return { ...base, state: "pending", msg: b.ly_do || "Bỏ qua" };
}

// Vẽ năm bước từ một lần chạy của server. Trả { running, bad, label }
function wpPaint(run) {
  const stepDefs = run.buoc || [];
  stepDefs.forEach((b, i) => wpStep(i, b.trang_thai === "skip" ? "done" : b.trang_thai, b.ghi_chu));
  const st = (ma) => (stepDefs.find((b) => b.ma === ma) || {}).trang_thai;
  const bai = run.bai || [];
  const chon = bai.filter((b) => b.chon);
  wpRows(0, run.kenh ? [{ state: st("lay") === "error" ? "error" : st("lay") === "done" ? "done" : "run", who: "Kênh", src: run.kenh.ten || "", msg: "" }] : []);
  wpRows(1, bai.map(wpChonRow));
  wpRows(2, chon.map((b) => wpDichRow(b, bai.indexOf(b), st("dich"))));
  wpRows(3, chon.map((b) => wpAiRow(b, bai.indexOf(b), st("ai"))));
  wpRows(4, chon.map((b) => wpAnhRow(b, bai.indexOf(b), st("anh"))));
  wpRows(5, chon.map((b) => wpDangRow(b, bai.indexOf(b), run)));
  const bad = bai.filter((b) => b.dang === "loi" || b.dang === "kiem_tra" || b.anh === "loi" || b.ai === "loi").length;
  const cur = stepDefs.find((b) => b.trang_thai === "run");
  return { running: run.trang_thai === "running", bad, label: cur ? `${cur.ten}...` : run.trang_thai === "running" ? "Đang chạy..." : "Hoàn tất" };
}

// Thăm dò lần chạy của server tới khi xong
async function wpWatch(runId, prog) {
  let fails = 0, run = null;
  for (;;) {
    await wpSleep(WP_POLL_MS);
    try {
      run = await wpFetch(`/api/bai-dang/chay/${encodeURIComponent(runId)}`);
      fails = 0;
    } catch (e) {
      if (++fails >= 5) throw e;
      continue;
    }
    wp.run = run;
    const live = wpPaint(run);
    prog.set(live.label);
    if (run.loi && run.trang_thai !== "cancelled") wpSetError(run.loi);
    if (!live.running) return { run, bad: live.bad };
  }
}

function wpNote(text) {
  const box = $("wp-note");
  box.textContent = text ? `${text} ` : "";
}

function wpFinish(end, prog) {
  const r = end.run;
  if (r.trang_thai === "cancelled") { prog.fail(); wpNote("Đã huỷ lần chạy. Bài đang đăng dở có thể chưa lên: kiểm tra trên Facebook."); }
  else if (r.trang_thai === "error") { prog.fail(); wpNote("Lần chạy bị lỗi, lý do ở trên."); }
  else if (end.bad) { prog.fail(); wpNote(`${end.bad} bài lỗi hoặc cần kiểm tra, xem từng dòng ở bước Đăng. Bài chưa bấm Đăng sẽ tự được thử lại ở lần chạy sau.`); }
  else { prog.end(r.chay_thu ? "Chạy thử xong" : "Quy trình 4 hoàn tất"); wpNote(r.chay_thu ? "Chạy thử xong: chưa có bài nào được đăng." : "Xong."); }
}

async function wpRun(ev) {
  ev.preventDefault();
  if (wp.busy) return;
  wpSetError("");
  $("wp-note").textContent = "";
  const limit = Number($("wp-limit").value);
  if (!Number.isInteger(limit) || limit < 1 || limit > 30) return wpSetError("Số bài mỗi lần chạy phải là số nguyên từ 1 đến 30.");
  const dichId = wpChosen();
  const dich = wp.dich.find((d) => d.id === dichId);
  if (!dich) return wpSetError("Hãy chọn một nơi đăng Facebook.");
  const link = $("wp-url").value.trim();
  if (!link && !$("wp-channel").value) return wpSetError("Hãy chọn một kênh YouTube đã lưu hoặc dán link kênh.");
  const label = link || $("wp-channel").selectedOptions[0].textContent;
  const thu = $("wp-thu").checked;
  if (!thu) {
    const msg = `Tối đa ${limit} bài đăng mới nhất của kênh YouTube «${label}» sẽ được đăng CÔNG KHAI lên ${wpLabel(dich)}: chỉ các bài có ảnh và chưa đăng lên nơi này.${$("wp-dich").checked ? " Chữ của bài được dịch sang tiếng Việt." : ""}${$("wp-ai").checked ? " AI chỉnh sửa lại chữ." : ""} Bài chỉ đăng chữ (kèm ảnh): mọi link và dòng nguồn bị bỏ.\nĐăng công khai khó thu hồi, hãy chắc rằng đúng kênh nguồn và đúng nơi đăng. Bấm «Chạy thử» trước nếu muốn xem nó làm gì mà chưa đăng.`;
    if (!(await confirmDialog(msg, { title: "Đăng công khai?", ok: "Lấy bài và đăng", cancel: "Không đăng lúc này", danger: true }))) return;
  }
  wp.busy = true;
  wp.runId = null;
  wp.run = null;
  $("wp-run").disabled = true;
  $("wp-steps").hidden = false;
  for (let i = 0; i < $("wp-steps").children.length; i++) { wpStep(i, "pending", ""); wpRows(i, []); }
  const prog = wpProgress.start(thu ? "Đang chạy thử quy trình 4..." : "Đang chạy quy trình 4...");
  try {
    wpStep(0, "run", "Đang kiểm tra kênh...");
    const profile = await wpChannel();
    wpSaveInputs();                                            // kênh và số bài hợp lệ: nhớ lại dù lần chạy này có lỗi giữa chừng
    const run = await wpFetch("/api/bai-dang/chay", "POST", { kenh_id: profile.id, dich_id: dichId, gioi_han: limit, dich_sang_vi: $("wp-dich").checked, ai_chinh_sua: $("wp-ai").checked, chay_thu: thu });
    wp.runId = run.id;
    $("wp-cancel").hidden = false;
    wpFinish(await wpWatch(run.id, prog), prog);
  } catch (e) {
    prog.fail();
    const cur = [...$("wp-steps").children].findIndex((li) => li.dataset.state === "run");
    wpStep(cur < 0 ? 0 : cur, "error", "");
    wpSetError(e.message);
  } finally {
    wp.busy = false;
    $("wp-run").disabled = false;
    $("wp-cancel").hidden = true;
  }
}

// Mở lại trang khi server vẫn đang chạy một lần (đóng tab rồi mở lại): nối vào theo dõi tiếp thay vì để người dùng tưởng chưa có gì chạy
async function wpResume() {
  if (wp.busy) return;
  let d;
  try { d = await wpFetch("/api/bai-dang"); } catch { return; }
  const id = d.dang_chay;
  if (!id) return;
  wp.busy = true;
  wp.runId = id;
  $("wp-run").disabled = true;
  $("wp-cancel").hidden = false;
  $("wp-steps").hidden = false;
  const prog = wpProgress.start("Đang chạy quy trình 4...");
  try { wpFinish(await wpWatch(id, prog), prog); } catch (e) { prog.fail(); wpSetError(e.message); } finally {
    wp.busy = false;
    $("wp-run").disabled = false;
    $("wp-cancel").hidden = true;
  }
}

$("wp-form").addEventListener("submit", wpRun);
$("wp-form").addEventListener("change", wpSyncBar);
$("wp-form").addEventListener("input", wpSyncBar);
$("wp-cancel").addEventListener("click", async () => {
  if (!wp.runId) return;
  try { await wpFetch(`/api/bai-dang/chay/${encodeURIComponent(wp.runId)}`, "DELETE"); } catch (e) { wpSetError(e.message); }
});
// Mở chế độ này thì đọc lại kênh và nơi đăng (người dùng có thể vừa lưu kênh hoặc đăng nhập ở trang khác), và nối vào lần chạy đang dở nếu có
for (const r of document.querySelectorAll('input[name="wf-mode"]')) {
  r.addEventListener("change", () => { if (r.checked && r.value === "posts" && !wp.busy) { wpRefresh(); wpResume(); } });
}
wpSyncBar();
