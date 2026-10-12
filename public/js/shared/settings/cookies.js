// Cài đặt: cookie từng nền tảng (nhập file cookies.txt, xoá). Giá trị cookie không bao giờ về trình duyệt.
/* ----- Cookie đăng nhập: nhập một file cookies.txt, server tách theo nền tảng (xem backend/services/cookies.py) ----- */
const COOKIE_SOURCE = { file: "đang dùng file đã nhập", env: "đang dùng biến môi trường", browser: "đang đọc từ trình duyệt" };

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
    row.append(name, state);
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

async function loadCookies() {
  try {
    const res = await fetch("/api/cookies");
    if (!res.ok) throw new Error();
    renderCookies(await res.json());
  } catch {
    $("ck-note").textContent = "Không đọc được trạng thái cookie.";
  }
}

async function deleteCookies(platform) {
  if (!confirm(`Xoá cookie ${platform} đã nhập?`)) return;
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

