// Trang Kho: gửi thành phẩm sang Studio (nhãn trạng thái, nút gửi tay, chọn page, đồng bộ).
// Huy hiệu "đã gửi sang Studio": chờ duyệt (vàng), đăng một phần, đã đăng đủ, lỗi
const STUDIO_AUTO_MAX = 3;   // khớp AUTO_MAX_RETRIES ở backend/services/tu_dong_hoa/gui_studio.py

// Ghi chú về việc tự gửi lại một mục lỗi (backend tự thử lại, tối đa STUDIO_AUTO_MAX lần, giãn dần)
function studioRetryNote(p) {
  if (p.status !== "error") return "";
  const n = p.attempts || 0;
  if (n >= STUDIO_AUTO_MAX) return `Đã tự gửi lại ${n}/${STUDIO_AUTO_MAX} lần và dừng. Bấm "Cập nhật trạng thái Studio" để thử lại.`;
  if (p.retry_at) {
    const at = new Date(p.retry_at * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
    return `Đã tự gửi lại ${n}/${STUDIO_AUTO_MAX} lần, sẽ thử tiếp lúc ${at}.`;
  }
  return "Sẽ tự gửi lại khi Studio chạy.";
}

function studioBadge(i) {
  const p = i.publish;
  if (!p) return null;
  if (p.via === "browser") {                          // đăng bằng trình duyệt: mỗi nơi cần đăng một huy hiệu (đã đăng / lỗi / đang đăng / chưa đăng), xem dang-bai.js
    const chips = kdChips(i);
    if (chips.childElementCount) return chips;
  }
  const names = { facebook: "Facebook", youtube: "YouTube", tiktok: "TikTok" };
  const done = Object.keys(p.dang || {}).map((k) => names[k] || k);
  const web = p.via === "browser";                    // đăng bằng trình duyệt (dang_trinh_duyet.py): không qua Studio
  const [state, text] = {
    sent: web ? ["running", "Đang đăng bằng trình duyệt"] : ["paused", "Chờ duyệt ở Studio"],
    partial: ["running", `Đã đăng ${done.join(", ")}`],
    published: ["done", `Đã đăng ${done.join(", ")}`],
    error: ["error", web ? "Đăng bằng trình duyệt lỗi" : "Gửi Studio lỗi"],
  }[p.status] || ["none", "Studio"];
  const b = stateBadge(state, text, "lib-flow");
  const info = p.error || [p.page && `Page: ${p.page}`, ...Object.entries(p.dang || {}).map(([k, v]) => `${names[k] || k}: ${(v && v.link) || ""}`)].filter(Boolean).join("\n");
  const note = web ? "" : studioRetryNote(p);
  b.title = note ? `${info}\n${note}` : info;
  return b;
}

async function sendToStudio(i) {
  try {
    const res = await fetch(`/api/library/${i.id}/studio`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(d.detail || "Không gửi được");
    toast("✓ Đã gửi sang Studio, chờ bạn duyệt ở đó");
  } catch (e) {
    toast(e.message || "Không gửi được sang Studio");
  }
  loadLibrary();
}

// Đăng thành phẩm bằng trình duyệt (POST /api/library/{id}/dang): hỏi từng nơi đăng đã lưu và đã đăng nhập (mỗi nền tảng một nơi)
// vì đăng công khai khó thu hồi. Việc đăng chạy nền ở server, trạng thái hiện ở huy hiệu của thẻ.
// `chiNenTang`: chỉ đăng (lại) lên nền tảng này. Không đưa vào hộp hỏi nơi đã có bài (server cũng bỏ qua) và nơi đang có việc đăng chạy
// (server chưa chống việc đang xếp hàng, xếp thêm là đăng trùng).
// `dangLai` (nút "Đăng lại" ở nơi ĐÃ có bài): cho đăng THÊM một bài lên nền tảng đó dù đã có bài (gửi `force`), vì bài cũ có thể đăng nhầm kênh hoặc
// đã bị xoá. Hộp xác nhận nói rõ bài cũ KHÔNG bị xoá; người dùng tự xoá bài cũ trên nền tảng.
async function dangTrinhDuyet(i, chayThu = false, chiNenTang = null, dangLai = false) {
  try {
    const res = await fetch("/api/dang");
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(d.detail || "Không hỏi được danh sách nơi đăng");
    const dn = (k) => (d.nen_tang[k] || {}).dang_nhap_luc;
    const web = kdQuaTrinhDuyet(i);
    const daDang = !chayThu && web && !dangLai ? Object.keys(i.publish.dang || {}) : [];
    const dangChay = chayThu ? [] : (d.viec || []).filter((v) => v.ma_muc === i.id && kdDangChay(v)).map((v) => v.nen_tang);
    const dich = d.dich.filter((x) => ["youtube", "facebook", "tiktok"].includes(x.nen_tang) && dn(x.nen_tang) && (!chiNenTang || x.nen_tang === chiNenTang)
      && !daDang.includes(x.nen_tang) && !dangChay.includes(x.nen_tang));
    // Nơi đã định cho video này (quy trình đặt hoặc lần đăng trước đã dùng) đứng đầu từng nền tảng, nên được hỏi trước; nơi khác vẫn hỏi được
    // (bấm Huỷ để sang nơi kế) nhưng hộp xác nhận cảnh báo rõ. Không còn mặc định "nơi đầu danh sách" (đã đăng nhầm kênh YouTube vì vậy).
    const dinh = {};
    for (const nt of ["youtube", "facebook", "tiktok"]) dinh[nt] = kdNoiDinh(i, nt, d.dich);
    dich.sort((a, b) => (dinh[b.nen_tang] === b.id) - (dinh[a.nen_tang] === a.id));
    if (!dich.length) {
      const ten = KD_TEN[chiNenTang] || "nơi đó";
      toast(dangChay.length && (!chiNenTang || dangChay.includes(chiNenTang)) ? `${chiNenTang ? ten : "Video này"} đang được đăng, chờ việc đó xong hoặc hết hạn rồi hãy đăng lại.`
        : chiNenTang ? `Chưa có nơi đăng ${ten} nào đã đăng nhập: vào trang Lịch, mục Nơi đăng để lưu kênh và đăng nhập.`
        : daDang.length ? "Video này đã đăng lên mọi nơi đã đăng nhập."
        : "Chưa có nơi đăng nào đã đăng nhập: vào trang Lịch, mục Nơi đăng (đăng bằng trình duyệt) để lưu kênh và đăng nhập.");
      return;
    }
    const chon = [];
    for (const x of dich) {
      if (chon.some((y) => y.nen_tang === x.nen_tang)) continue;
      const noi = `"${x.ten}" (${x.nen_tang === "youtube" ? "YouTube" : x.nen_tang === "tiktok" ? "TikTok" : x.loai === "ca_nhan" ? "Facebook cá nhân" : "Facebook page"})`;
      const lai = !chayThu && web && !dangLai && !!(chiNenTang || i.publish.error);   // đăng lại sau một lần lỗi: nhắc kiểm tra trước, video có thể đã lên
      const linkCu = dangLai ? (((i.publish.dang || {})[x.nen_tang] || {}).link || "") : "";
      const noiLai = !dangLai ? "" : `\n⚠ Video này ĐÃ đăng lên ${KD_TEN[x.nen_tang] || ""} rồi${linkCu ? ` (${linkCu})` : ""}. Đăng lại sẽ tạo THÊM một bài công khai nữa; bài cũ KHÔNG bị xoá (nếu đăng nhầm kênh, bạn tự xoá bài cũ trên ${KD_TEN[x.nen_tang] || "nền tảng"}).`;
      const conLai = dich.slice(dich.indexOf(x) + 1).filter((y) => y.nen_tang === x.nen_tang).length;
      const goiY = conLai ? `\n(Còn ${conLai} nơi ${KD_TEN[x.nen_tang] || ""} khác: bấm Huỷ để xem nơi kế tiếp.)` : "";
      const dinhId = dinh[x.nen_tang];
      const tenDinh = dinhId ? (d.dich.find((y) => y.id === dinhId) || {}).ten : null;
      const noiDinh = !dinhId ? "" : dinhId === x.id ? "\nĐúng nơi đã định cho video này."
        : `\n⚠ KHÔNG phải nơi đã định cho video này (${tenDinh ? `"${tenDinh}"` : "nơi đã định không còn trong mục Nơi đăng"}): đăng nhầm kênh thì bài công khai khó thu hồi. Bấm Huỷ nếu không chắc.`;
      const ok = await confirmDialog(chayThu
        ? `Chạy thử: AutoReup sẽ mở trình duyệt, tải video lên ${noi} và dừng trước nút đăng cuối, KHÔNG đăng. (YouTube giữ một bản nháp của video, xoá được ở YouTube Studio.)
Video: ${i.title || i.id}${noiDinh}${goiY}`
        : `AutoReup sẽ mở trình duyệt, tải video lên và đăng CÔNG KHAI ngay lên ${noi}.
Video: ${i.title || i.id}${noiDinh}${noiLai}${lai ? `
Nếu lần trước báo lỗi sau khi đã bấm Đăng thì video có thể đã lên ${KD_TEN[x.nen_tang] || ""}: hãy kiểm tra trên nền tảng trước. Lên rồi thì bấm Huỷ, mở video (bấm vào thẻ) và bấm "Đã lên rồi" thay vì đăng lại.` : ""}${goiY}`,
        { title: chayThu ? "Chạy thử đăng bằng trình duyệt" : dangLai ? "Đăng lại (video đã đăng rồi)" : lai ? "Đăng lại bằng trình duyệt" : "Đăng bằng trình duyệt",
          ok: chayThu ? "Chạy thử" : dangLai ? "Đăng thêm một bài" : "Đăng công khai", danger: !chayThu });
      if (ok) chon.push(x);
    }
    if (!chon.length) return;
    const r = await fetch(`/api/library/${encodeURIComponent(i.id)}/dang`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dich: chon.map((x) => x.id), force: !!dangLai && !chayThu, chay_thu: chayThu }) });
    const out = await jsonOrEmpty(r);
    if (!r.ok) throw new Error(typeof out.detail === "string" ? out.detail : "Không xếp hàng được");
    if (dangLai && (out.viec || []).length) kd.theoDoi.add(i.id);                // video đã đăng đủ thì Kho không tự hỏi việc đăng: nhớ để còn thấy tiến độ
    toast((out.viec || []).length ? (chayThu ? "✓ Đã xếp hàng chạy thử, trình duyệt sẽ tự mở (kết quả ở trang Lịch, mục Nơi đăng)" : dangLai ? "✓ Đã xếp hàng đăng lại, trình duyệt sẽ tự mở" : "✓ Đã xếp hàng đăng, trình duyệt sẽ tự mở") : "Video này đã đăng lên nơi đó rồi");
  } catch (e) {
    toast(e.message || "Không đăng được");
  }
  loadLibrary();
}

// Chuyển đổi trạng thái Hoàn thành / Thành phẩm cho một thành phẩm (POST /api/library/{id}/complete hoặc /uncomplete)
async function toggleCompleted(i, complete) {
  try {
    const endpoint = complete ? "complete" : "uncomplete";
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/${endpoint}`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(d.detail || (complete ? "Không đánh dấu được hoàn thành" : "Không chuyển lại được thành phẩm"));
    toast(complete ? "✓ Đã chuyển sang Hoàn thành" : "✓ Đã chuyển lại khỏi Hoàn thành");
    // Cập nhật ngay trong bộ nhớ để không cần tải lại toàn bộ
    const item = lib.items.find((x) => x.id === i.id);
    if (item) { item.completed = complete; item.completed_at = complete ? new Date().toISOString().slice(0, 19) : null; }
    completedReset();
    lib.sig = "";  // buộc dựng lại danh sách
    renderFilters();
    renderLibrary();
    renderStats();
    if (typeof libCompletedLoad === "function") libCompletedLoad();
  } catch (e) {
    toast(e.message);
  }
}

// Page mặc định cho nút "Gửi sang Studio" (quy trình đã đặt page riêng thì ưu tiên theo quy trình đó)
async function loadStudioPick() {
  try {
    const res = await fetch("/api/studio");
    const d = await jsonOrEmpty(res);
    if (!res.ok || !d.reachable || !(d.pages || []).length) return;
    const sel = $("lib-studio-page");
    sel.textContent = "";
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "(chưa chọn)";
    sel.appendChild(none);
    for (const p of d.pages) {
      const op = document.createElement("option");
      op.value = p.slug;
      op.textContent = p.name || p.slug;
      sel.appendChild(op);
    }
    sel.value = d.page || "";
    $("lib-studio-pick").hidden = false;
  } catch { /* Studio chưa chạy: không hiện ô chọn */ }
}
$("lib-studio-page").addEventListener("change", async (e) => {
  try {
    const res = await fetch("/api/studio", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ page: e.target.value }) });
    if (!res.ok) throw new Error();
    toast(e.target.value ? "✓ Đã chọn page Studio" : "Đã bỏ chọn page Studio");
  } catch { toast("Không lưu được page Studio"); }
});
loadStudioPick();

$("lib-studio-sync").addEventListener("click", async () => {
  const btn = $("lib-studio-sync");
  btn.disabled = true;
  try {
    const res = await fetch("/api/studio/sync", { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(d.detail || "Không cập nhật được");
    toast(d.errors && d.errors.length ? `Studio: ${d.errors[0]}` : `✓ Đã cập nhật ${d.updated} video${d.retried ? `, gửi lại ${d.retried}` : ""}`);
  } catch (e) {
    toast(e.message || "Không cập nhật được");
  }
  btn.disabled = false;
  loadLibrary();
});

