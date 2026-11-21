/* Trang AI dịch: Grok (grok.com) đọc chữ trên hình, nơi CHÍNH (DeepSeek phụ). Đăng nhập bằng cookie dán vào (qua màn xác minh Cloudflare) hoặc bằng cửa sổ thường; xem backend/ai/services/grok_web.py.
   Cookie chỉ đi một chiều (từ ô dán lên máy chủ): ô được xoá ngay sau khi lưu và máy chủ không bao giờ trả lại giá trị cookie, chỉ số lượng, miền, hạn dùng sớm nhất. Tiền tố `agk`. */

let agkTimer = null;

const agkKhi = (iso) => {
  try { return new Date(iso).toLocaleString("vi-VN"); } catch { return iso; }
};

function agkSummary(d) {
  if (!d.browser) return "Không tìm thấy Edge hoặc Chrome trên máy nên chưa dùng được cách này.";
  if (d.login.state === "waiting") return d.login.message;
  if (d.xac_minh) return "Cloudflare đang đòi xác minh \"bạn là con người\": bấm nút Đăng nhập Grok (cửa sổ riêng), tick ô xác minh trong cửa sổ vừa mở rồi đóng cửa sổ; hoặc nhập lại cookie gồm cf_clearance và sso. Trong lúc chờ, lời gốc và đọc chữ chuyển sang AI kế tiếp.";
  const ck = d.cookies;
  const phan = [];
  if (ck) {
    phan.push(`Đã lưu ${ck.count} cookie (${ck.domains.join(", ")})`);
    if (!ck.has_clearance) phan.push("thiếu cf_clearance nên Cloudflare có thể chặn");
    if (!ck.has_session) phan.push("thiếu cookie sso nên có thể chưa đăng nhập");
    if (ck.earliest_expiry) phan.push(`cookie hết hạn sớm nhất ${agkKhi(ck.earliest_expiry)}`);
  } else {
    phan.push("Chưa có cookie");
  }
  phan.push(d.logged_in_at ? `đã kiểm tra vào được ${d.label} lúc ${agkKhi(d.logged_in_at)}` : "chưa kiểm tra vào được");
  return phan.join("; ") + ".";
}

function agkRender(d) {
  const waiting = d.login.state === "waiting";
  const loggedIn = !!d.logged_in_at;
  $("agk-status").textContent = agkSummary(d);
  $("agk-status").dataset.state = !d.browser || (d.xac_minh && !waiting) ? "error" : waiting ? "run" : loggedIn ? "done" : "off";
  $("agk-login").disabled = waiting || !d.browser;
  $("agk-cancel").hidden = !waiting;
  $("agk-test").disabled = waiting || !(d.cookies || loggedIn);
  $("agk-nghe").disabled = waiting || !(d.cookies || loggedIn);
  $("agk-clean").disabled = waiting || !loggedIn;
  $("agk-clean-files").disabled = waiting || !loggedIn;
  $("agk-del").disabled = waiting || !d.cookies;
  if (d.het_luot_con > 0) {
    const phut = Math.max(1, Math.round(d.het_luot_con / 60));
    $("agk-note").textContent = `Grok đã hết lượt (gói miễn phí), đang nghỉ thêm khoảng ${phut} phút: lời gốc và đọc chữ chuyển sang Qwen nếu đã đăng nhập Qwen. Bấm "Thử lại Grok" nếu bạn đã có lượt.`;
    $("agk-het-luot").hidden = false;
  } else {
    $("agk-het-luot").hidden = true;
    if (d.login.state === "failed" && d.login.message) $("agk-note").textContent = d.login.message;
    else if (d.last.ok === false && d.last.message) $("agk-note").textContent = "Lần gần nhất lỗi: " + d.last.message;
  }
  clearTimeout(agkTimer);
  if (waiting) agkTimer = setTimeout(agkLoad, 2000);
}

$("agk-het-luot").addEventListener("click", () => agkAct("POST", "/api/grok/het-luot/bo"));

async function agkLoad() {
  try {
    agkRender(await aiRequest("GET", "/api/grok"));
  } catch {
    $("agk-status").textContent = "Không đọc được trạng thái Grok.";
  }
}

async function agkAct(method, url, body) {
  $("agk-note").textContent = "";
  try {
    agkRender(await aiRequest(method, url, body));
  } catch (e) {
    $("agk-note").textContent = e.message;
  }
}

$("agk-login").addEventListener("click", () => agkAct("POST", "/api/grok/login"));
$("agk-cancel").addEventListener("click", () => agkAct("POST", "/api/grok/login/cancel"));

$("agk-save").addEventListener("click", async () => {
  const btn = $("agk-save");
  const ta = $("agk-text");
  const note = $("agk-note");
  const text = ta.value;
  if (!text.trim()) { note.textContent = "Hãy dán cookie vào ô trước."; return; }
  btn.disabled = true;
  note.textContent = "Đang lưu cookie...";
  try {
    const d = await aiRequest("POST", "/api/grok/cookies", { text });
    ta.value = "";                                    // cookie không nằm lại trong trang sau khi đã lưu
    const ck = d.cookies;
    note.textContent = `✓ Đã lưu ${ck.count} cookie${d.cookies.dropped ? ` (bỏ ${ck.dropped} cookie không thuộc grok.com)` : ""}. Bấm nút Kiểm tra để xem vào được ${d.status.label} chưa.`;
    agkRender(d.status);
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
  }
});

$("agk-test").addEventListener("click", async () => {
  const btn = $("agk-test");
  const note = $("agk-note");
  btn.disabled = true;
  note.textContent = "Đang kiểm tra: nạp cookie, mở grok.com trong cửa sổ ẩn và tìm ô nhập (không gửi gì), có thể mất tới 1 phút...";
  try {
    const d = await aiRequest("POST", "/api/grok/test");
    note.textContent = `✓ Grok sẵn sàng (${d.ms} ms). Ô chọn file: ${d.files && d.files.length ? (d.files.some((f) => f.multiple) ? "nhận nhiều file" : "một file") : "chưa thấy (hiện sau khi bấm nút đính kèm)"}.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    agkLoad();
  }
});

$("agk-nghe").addEventListener("click", async () => {
  const btn = $("agk-nghe");
  const note = $("agk-note");
  btn.disabled = true;
  note.textContent = "Đang tạo đoạn tiếng nói thử rồi gửi cho Grok nghe (một lượt chat trên grok.com), có thể mất tới vài phút...";
  try {
    const d = await aiRequest("POST", "/api/grok/nghe-thu");
    const dong = d.cau.map((c, i) => `${i + 1}) thật ${c.that}s/${c.nhan_mong_doi}, Grok ${c.grok_giay == null ? "không trả" : `${c.grok_giay}s/${c.grok_nhan}`}${c.giay_cuoi == null || c.giay_cuoi === c.grok_giay ? "" : `, sau khi ghim theo sóng âm ${c.giay_cuoi}s`}`).join("; ");
    const lech = d.lech_trung_binh == null ? "" : d.lech_tho_trung_binh != null && d.so_ghim ? `, lệch giờ trung bình ${d.lech_tho_trung_binh} giây (Grok báo) → ${d.lech_trung_binh} giây (sau khi ghim ${d.so_ghim} mốc theo sóng âm)` : `, lệch giờ trung bình ${d.lech_trung_binh} giây`;
    note.textContent = `${d.ok ? "✓" : "⚠"} Grok nghe xong sau ${d.giay} giây, trả ${d.so_dong}/${d.cau.length} câu${lech}. ${dong}.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    agkLoad();
  }
});

$("agk-clean").addEventListener("click", async () => {
  const ok = await confirmDialog("Xoá các đoạn chat cũ trên grok.com, chừa lại 2 đoạn gần nhất (chat gắn sao được giữ). Mỗi lần đọc chữ trên hình Grok mở một đoạn chat mới nên lịch sử đầy dần. Việc xoá không hoàn tác được.",
    { title: "Xoá đoạn chat cũ của Grok?", ok: "Xoá", cancel: "Thôi", danger: true });
  if (!ok) return;
  const btn = $("agk-clean");
  const note = $("agk-note");
  btn.disabled = true;
  note.textContent = "Đang dọn các đoạn chat cũ của Grok (chừa lại 2 đoạn gần nhất)...";
  try {
    const d = await aiRequest("POST", "/api/grok/clean");
    const info = d.results && d.results.grok ? d.results.grok : d;
    if (info.ok === false) throw new Error(info.error || "Không dọn được đoạn chat cũ.");
    const sao = info.starred ? `, giữ ${info.starred} đoạn gắn sao` : "";
    note.textContent = `✓ Đã dọn Grok: xoá ${info.deleted || 0} đoạn chat cũ, chừa lại 2 đoạn gần nhất${sao}.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
    agkLoad();
  }
});

const AGK_GIU_FILE = 3;                                 // số file mới nhất được chừa lại khi dọn file đã tải lên Grok

$("agk-clean-files").addEventListener("click", async () => {
  const btn = $("agk-clean-files");
  const note = $("agk-note");
  btn.disabled = true;
  note.textContent = "Đang xem tài khoản Grok có bao nhiêu file đã tải lên (chưa xoá gì)...";
  try {
    const thu = await aiRequest("POST", `/api/grok/clean-files?keep=${AGK_GIU_FILE}&dry_run=true`);
    if (!thu.would_delete) {
      note.textContent = `✓ Grok có ${thu.total} file đã tải lên, không có file nào cần dọn (chừa lại ${AGK_GIU_FILE} file mới nhất).`;
      return;
    }
    const ok = await confirmDialog(`Tài khoản Grok đang lưu ${thu.total} file đã tải lên (thường là ảnh và mp3 AutoReup đính vào khi đọc chữ hoặc nghe; nếu bạn tự tải file lên grok.com thì chúng cũng nằm trong số này). Xoá ${thu.would_delete} file cũ, chừa lại ${AGK_GIU_FILE} file mới nhất. Ảnh do Grok tự tạo không bị đụng tới. Việc xoá không hoàn tác được.`,
      { title: "Xoá file đã tải lên Grok?", ok: "Xoá", cancel: "Thôi", danger: true });
    if (!ok) { note.textContent = "Đã huỷ, chưa xoá file nào."; return; }
    note.textContent = `Đang xoá ${thu.would_delete} file cũ trên Grok (chừa lại ${AGK_GIU_FILE} file mới nhất)...`;
    const d = await aiRequest("POST", `/api/grok/clean-files?keep=${AGK_GIU_FILE}`);
    note.textContent = `✓ Đã dọn Grok: xoá ${d.deleted || 0} file đã tải lên, chừa lại ${d.kept ?? AGK_GIU_FILE} file mới nhất.`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    agkLoad();                                           // agkRender bật lại nút theo trạng thái đăng nhập
  }
});

$("agk-del").addEventListener("click", async () => {
  const ok = await confirmDialog("Xoá bản cookie Grok đã lưu trên máy này? Phiên đang có trong trình duyệt chung (nếu có) vẫn giữ nguyên.",
    { title: "Xoá cookie Grok?", ok: "Xoá", cancel: "Thôi", danger: true });
  if (ok) agkAct("DELETE", "/api/grok/cookies");
});

agkLoad();
