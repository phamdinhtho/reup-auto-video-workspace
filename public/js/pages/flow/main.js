// Tab Quy trình 1: nối trình chỉnh sửa và khởi tạo trang. Phải nạp SAU các file khác trong thư mục này.
// Bản xuất của trình chỉnh sửa nhúng được gắn lại vào kết quả quy trình
ed.onEdited = wfOnEdited;
ed.isCovered = (st) => !!(ed.inFlow && wf.edited && wf.edited.id === st.id);
ed.markItem = () => (ed.inFlow && wf.sourceId && ed.upload && ed.upload.id === wf.sourceId && wf.info && wf.info.libId) || null;   // chỉ khi đang chỉnh đúng video của quy trình

initFlowTab();
wfAutoLoad();
try { for (const id of JSON.parse(sessionStorage.getItem(FLOW_QUEUE_KEY) || "[]").slice(0, 50)) wfq.selected.add(String(id)); } catch {}
wfqLoad();

// Lấy lời bằng Meta AI: mặc định bật khi đã đăng nhập Meta AI (trang AI dịch). Bạn tắt/bật tay thì nhớ lựa chọn đó (clipnest-wf-meta).
(async function wfMetaDefault() {
  const box = $("wf-meta");
  if (!box) return;
  let stored = null;
  try { stored = localStorage.getItem("clipnest-wf-meta"); } catch { /* không có localStorage thì theo mặc định */ }
  box.addEventListener("change", () => { try { localStorage.setItem("clipnest-wf-meta", box.checked ? "1" : "0"); } catch { /* bỏ qua */ } });
  if (stored === "0") return;
  if (stored === "1") { box.checked = true; return; }
  try {
    const res = await fetch("/api/meta");
    const d = await res.json();
    if (res.ok && d.browser && d.logged_in_at) box.checked = true;
  } catch { /* Meta AI chưa dùng được: giữ tắt */ }
})();
