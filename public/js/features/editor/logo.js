// Trình chỉnh sửa: logo (kiểu, ghi nhớ, tải lên, kéo thả trên khung xem).
/* --- Logo --- */
function applyLogoStyle() {
  const el = $("pv-logo");
  if (!ed.logo) { el.style.display = "none"; return; }
  el.style.display = "block";
  el.style.setProperty("--fx", ed.logo.fx);
  el.style.setProperty("--fy", ed.logo.fy);
  el.style.setProperty("--lsize", $("e-logo-size").value);
  el.style.setProperty("--lop", Number($("e-logo-op").value) / 100);
  $("e-logo-opts").style.display = "block";
}

// Logo mặc định lưu ở server (data/logo); vị trí, cỡ, độ đậm nhớ ở localStorage
const LOGO_PREFS_KEY = "clipnest-logo";
function loadLogoPrefs() {
  try { return JSON.parse(localStorage.getItem(LOGO_PREFS_KEY)) || {}; } catch { return {}; }
}
function saveLogoPrefs() {
  if (!ed.logo) return;
  try {
    localStorage.setItem(LOGO_PREFS_KEY, JSON.stringify({
      fx: ed.logo.fx, fy: ed.logo.fy, size: Number($("e-logo-size").value), op: Number($("e-logo-op").value),
    }));
  } catch {}
}

// Đăng ký logo đã lưu làm nguồn cho tác vụ (mã tải lên hết hạn sau vài giờ nên đăng ký lại khi cần)
async function registerSavedLogo() {
  const res = await fetch("/api/edit/logo/use", { method: "POST" });
  const data = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không dùng được logo đã lưu");
  return data.id;
}

function showSavedLogo(on) {
  $("e-logo-saved").hidden = !on;
  $("e-logo-forget").hidden = !on;
}

async function useSavedLogo() {
  const prefs = loadLogoPrefs();
  const id = await registerSavedLogo();
  ed.logo = { id, saved: true, fx: prefs.fx ?? 0.95, fy: prefs.fy ?? 0.06 };
  if (prefs.size) { $("e-logo-size").value = prefs.size; $("e-logo-size-l").textContent = prefs.size + "%"; }
  if (prefs.op) { $("e-logo-op").value = prefs.op; $("e-logo-op-l").textContent = prefs.op + "%"; }
  $("pv-logo").src = `/api/edit/logo/file?t=${Date.now()}`;
  showSavedLogo(true);
  applyLogoStyle();
}

// Vào tab Chỉnh sửa: có logo đã lưu mà video này chưa có logo (và chưa bị bỏ) thì tự thêm
async function autoLoadLogo() {
  try {
    const st = await (await fetch("/api/edit/logo")).json();
    showSavedLogo(!!st.exists);
    if (st.exists && !ed.logo && !ed.logoOff) await useSavedLogo();
  } catch {}
}

$("e-logo-file").addEventListener("change", async () => {
  const file = $("e-logo-file").files[0];
  setEditError("");
  if (!file) return;
  try {
    const res = await fetch(`/api/edit/logo?name=${encodeURIComponent(file.name)}`, { method: "POST", body: file });
    const data = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không lưu được logo");
    ed.logoOff = false;
    ed.logo = null;
    await useSavedLogo();
    saveLogoPrefs();
    toast("Đã lưu logo, lần sau sẽ tự dùng lại");
  } catch (e) {
    setEditError(e.message);
  }
  $("e-logo-file").value = "";
});
$("e-logo-clear").addEventListener("click", () => {
  ed.logo = null;
  ed.logoOff = true;                 // video này không dùng logo; logo đã lưu vẫn còn
  $("pv-logo").removeAttribute("src");
  $("e-logo-opts").style.display = "none";
  applyLogoStyle();
});
$("e-logo-forget").addEventListener("click", async () => {
  try { await fetch("/api/edit/logo", { method: "DELETE" }); } catch {}
  ed.logo = null;
  ed.logoOff = false;
  $("pv-logo").removeAttribute("src");
  $("e-logo-opts").style.display = "none";
  showSavedLogo(false);
  applyLogoStyle();
  toast("Đã xoá logo đã lưu");
});
$("e-logo-size").addEventListener("input", () => { $("e-logo-size-l").textContent = $("e-logo-size").value + "%"; applyLogoStyle(); saveLogoPrefs(); });
$("e-logo-op").addEventListener("input", () => { $("e-logo-op-l").textContent = $("e-logo-op").value + "%"; applyLogoStyle(); saveLogoPrefs(); });

// Kéo logo trên khung xem trước: vị trí lưu dạng tỉ lệ 0..1 trên phần còn trống, khớp với ffmpeg
$("pv-logo").addEventListener("pointerdown", (e) => {
  if (!ed.logo) return;
  e.preventDefault();
  const el = e.currentTarget;
  try { el.setPointerCapture(e.pointerId); } catch {}
  const wrap = $("pv-wrap").getBoundingClientRect();
  const move = (ev) => {
    const lw = el.offsetWidth, lh = el.offsetHeight;
    ed.logo.fx = clampN((ev.clientX - wrap.left - lw / 2) / Math.max(1, wrap.width - lw), 0, 1);
    ed.logo.fy = clampN((ev.clientY - wrap.top - lh / 2) / Math.max(1, wrap.height - lh), 0, 1);
    applyLogoStyle();
  };
  const up = () => { el.removeEventListener("pointermove", move); el.removeEventListener("pointerup", up); saveLogoPrefs(); };
  el.addEventListener("pointermove", move);
  el.addEventListener("pointerup", up);
});

