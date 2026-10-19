// Cài đặt: cookie từng nền tảng (nhập file cookies.txt, xoá). Giá trị cookie không bao giờ về trình duyệt.
/* ----- Cookie đăng nhập: nhập một file cookies.txt, server tách theo nền tảng (xem backend/services/tai_ve/cookie_nen_tang.py) ----- */
const COOKIE_SOURCE = { file: "đang dùng file đã nhập", env: "đang dùng biến môi trường", browser: "đang đọc từ trình duyệt" };

let loginSupported = [];      // nền tảng có thể đăng nhập bằng cửa sổ riêng (server báo)
let loginWaiting = false;

function renderCookies(d) {
  const list = $("ck-list");
  list.textContent = "";
  for (const p of d.platforms || []) {
    const row = document.createElement("div");
    row.className = "dd-row";
    const name = document.createElement("b");
    name.textContent = p.platform;
    const state = document.createElement("span");
    state.className = "dd-text";
    if (p.source) {
      const when = p.updated_at ? ` · cập nhật ${new Date(p.updated_at).toLocaleDateString("vi-VN")}` : "";
      const n = p.file && p.count != null ? `${p.count} cookie · ` : "";
      state.textContent = `${n}${COOKIE_SOURCE[p.source] || p.source}${p.source === "file" ? when : ""}`;
    } else {
      state.textContent = "chưa có";
    }
    if (p.file && p.expires_at) {
      const when = new Date(p.expires_at).toLocaleDateString("vi-VN");
      const tag = document.createElement("span");
      tag.className = "ck-exp" + (p.expired ? " bad" : p.expiring_soon ? " warn" : "");
      tag.textContent = p.expired ? `đã hết hạn ${when}` : p.expiring_soon ? `sắp hết hạn ${when}` : `đăng nhập tới ${when}`;
      state.append(" · ", tag);
    }
    row.append(name, state);
    if (loginSupported.includes(p.platform) && p.file) {
      const rf = document.createElement("button");
      rf.type = "button";
      rf.className = "btn secondary small ck-refresh";
      rf.textContent = "Làm mới";
      rf.title = "Mở trình duyệt ẩn bằng phiên đã đăng nhập để gia hạn cookie (không cần thao tác)";
      rf.disabled = loginWaiting;
      rf.addEventListener("click", () => refreshLogin(p.platform, rf));
      row.appendChild(rf);
    }
    if (loginSupported.includes(p.platform)) {
      const login = document.createElement("button");
      login.type = "button";
      login.className = "btn small ck-login";
      login.textContent = p.file ? "Đăng nhập lại" : "Đăng nhập";
      login.title = `Mở một cửa sổ trình duyệt riêng của AutoReup để bạn đăng nhập ${p.platform}; cookie được lấy và lưu tự động`;
      login.disabled = loginWaiting;
      login.addEventListener("click", () => startLogin(p.platform));
      row.appendChild(login);
    }
    if (p.file) {
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn secondary small";
      del.textContent = "Xoá";
      del.addEventListener("click", () => deleteCookies(p.platform));
      row.appendChild(del);
    }
    list.appendChild(row);
  }
}

/* ----- Tải Bilibili qua snapwc.com: công tắc + trạng thái ----- */
function renderSnapwc(s) {
  const box = $("sw-snap");
  if (!box) return;
  box.checked = !!s.enabled;
  box.disabled = !s.env_enabled || !s.browser;
  const bits = [];
  if (!s.env_enabled) bits.push("Đang tắt bằng biến môi trường SNAPWC=0.");
  else if (!s.browser) bits.push("Không tìm thấy Edge hoặc Chrome trên máy.");
  if (s.cooldown_seconds > 0) bits.push(`Tạm nghỉ ${Math.ceil(s.cooldown_seconds / 60)} phút vì dịch vụ vừa lỗi liên tiếp.`);
  if (s.last_error) bits.push("Lỗi gần nhất: " + s.last_error);
  $("sw-snap-note").textContent = bits.join(" ");
}

async function loadSnapwc() {
  if (!$("sw-snap")) return;
  try {
    const res = await fetch("/api/snapwc");
    if (!res.ok) throw new Error();
    renderSnapwc(await res.json());
  } catch {
    $("sw-snap-note").textContent = "";
  }
}

$("sw-snap")?.addEventListener("change", async (e) => {
  const on = e.target.checked;
  try {
    const res = await fetch("/api/snapwc", {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled: on }),
    });
    if (!res.ok) throw new Error();
    renderSnapwc(await res.json());
  } catch {
    e.target.checked = !on;
    $("sw-snap-note").textContent = "Không đổi được cài đặt.";
  }
});

async function loadCookies() {
  loadSnapwc();
  try {
    const [res, lg] = await Promise.all([fetch("/api/cookies"), fetch("/api/cookies/login").catch(() => null)]);
    if (!res.ok) throw new Error();
    if (lg && lg.ok) {
      const s = await lg.json().catch(() => ({}));
      loginSupported = s.supported || [];
      loginWaiting = s.state === "waiting";
      if (loginWaiting) pollLogin();
    }
    renderCookies(await res.json());
  } catch {
    $("ck-note").textContent = "Không đọc được trạng thái cookie.";
  }
}

async function deleteCookies(platform) {
  if (!(await confirmDialog(`Xoá cookie ${platform} đã nhập?\nVideo cần đăng nhập của nền tảng này sẽ không tải được cho tới khi nhập lại.`, { title: "Xoá cookie?", ok: "Xoá cookie", danger: true }))) return;
  try {
    const res = await fetch(`/api/cookies/${encodeURIComponent(platform)}`, { method: "DELETE" });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không xoá được cookie");
    renderCookies(d);
    $("ck-note").textContent = `Đã xoá cookie ${platform}.`;
  } catch (e) {
    $("ck-note").textContent = e.message;
  }
}

/* ----- Đăng nhập bằng cửa sổ riêng: server mở Edge/Chrome, lấy cookie qua DevTools khi đăng nhập xong ----- */
let loginTimer = null;

function renderLogin(s) {
  loginSupported = s.supported || loginSupported;
  loginWaiting = s.state === "waiting";
  for (const btn of document.querySelectorAll("#ck-list .ck-login")) btn.disabled = loginWaiting;
  $("ck-login-cancel").hidden = !loginWaiting;
  $("ck-login-note").textContent = s.state === "idle" ? "" : s.message || "";
}

async function pollLogin() {
  clearTimeout(loginTimer);
  let s;
  try {
    const res = await fetch("/api/cookies/login");
    s = await res.json();
    if (!res.ok) throw new Error();
  } catch {
    $("ck-login-note").textContent = "Mất kết nối với máy chủ.";
    loginWaiting = false;
    return;
  }
  renderLogin(s);
  if (s.state === "waiting") {
    loginTimer = setTimeout(pollLogin, 2000);
  } else if (s.state === "done") {
    loadCookies();   // hiện số cookie vừa lưu
  }
}

async function refreshLogin(platform, btn) {
  btn.disabled = true;
  $("ck-login-note").textContent = `Đang làm mới cookie ${platform} (cỡ 10 giây)...`;
  try {
    const res = await fetch(`/api/cookies/refresh/${encodeURIComponent(platform)}`, { method: "POST" });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không làm mới được");
    $("ck-login-note").textContent = d.message || "";
    loadCookies();
  } catch (e) {
    $("ck-login-note").textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

async function startLogin(platform) {
  $("ck-login-note").textContent = "Đang mở cửa sổ đăng nhập...";
  try {
    const res = await fetch(`/api/cookies/login/${encodeURIComponent(platform)}`, { method: "POST" });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không mở được cửa sổ đăng nhập");
    renderLogin(d);
    pollLogin();
  } catch (e) {
    $("ck-login-note").textContent = e.message;
  }
}

$("ck-login-cancel").addEventListener("click", async () => {
  try { await fetch("/api/cookies/login", { method: "DELETE" }); } catch {}
  pollLogin();
});

$("ck-file").addEventListener("change", async () => {
  const input = $("ck-file");
  const file = input.files && input.files[0];
  input.value = "";   // chọn lại cùng file vẫn kích hoạt được
  if (!file) return;
  const note = $("ck-note");
  if (file.size > 2_000_000) { note.textContent = "File quá lớn (tối đa 2 MB)."; return; }
  note.textContent = "Đang nhập cookie...";
  try {
    const text = await file.text();
    const res = await fetch("/api/cookies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không nhập được cookie");
    const bits = Object.entries(d.imported || {}).map(([p, n]) => `${p} (${n})`);
    note.textContent = `Đã nhập cookie: ${bits.join(", ")}.` + (d.ignored ? ` Bỏ qua ${d.ignored} cookie của trang khác.` : "");
    renderCookies(d);
  } catch (e) {
    note.textContent = e.message;
  }
});

