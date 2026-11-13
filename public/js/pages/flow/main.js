// Tab Quy trình 1: nối trình chỉnh sửa và khởi tạo trang. Phải nạp SAU các file khác trong thư mục này.
// Bản xuất của trình chỉnh sửa nhúng được gắn lại vào kết quả quy trình
ed.onEdited = wfOnEdited;
ed.isCovered = (st) => !!(ed.inFlow && wf.edited && wf.edited.id === st.id);
ed.markItem = () => (ed.inFlow && wf.sourceId && ed.upload && ed.upload.id === wf.sourceId && wf.info && wf.info.libId) || null;   // chỉ khi đang chỉnh đúng video của quy trình

initFlowTab();
wfAutoLoad();
try { for (const id of JSON.parse(sessionStorage.getItem(FLOW_QUEUE_KEY) || "[]").slice(0, 50)) wfq.selected.add(String(id)); } catch {}
wfqLoad();
