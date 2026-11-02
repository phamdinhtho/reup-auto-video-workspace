// Trang Kho: đã đăng đủ các nền tảng chưa, nơi nào lỗi hoặc còn thiếu, và nút đăng lại từng nền tảng (đăng bằng trình duyệt,
// backend/services/tu_dong_hoa/dang_trinh_duyet.py). Phần TÍNH trạng thái (kdStates, kdNoiDinh...) nằm ở shared/dang-trang-thai.js để trang Lịch
// dùng chung; ở đây chỉ còn phần hỏi server và vẽ giao diện của trang Kho.

// Danh sách nơi đăng đã lưu (tên kênh/page) cho hộp xem video: hỏi GET /api/dang, tối đa 30 giây một lần
let kdDichLuc = 0;
async function kdTaiNoiDang() {
  if (kd.dich.length && Date.now() - kdDichLuc < 30000) return;
  try {
    const res = await fetch("/api/dang");
    const d = await jsonOrEmpty(res);
    if (res.ok) { kd.dich = d.dich || []; kdDichLuc = Date.now(); }
  } catch { /* server bận: giữ danh sách lần trước */ }
}

// Tên kênh THẬT của bài YouTube cũ (đăng trước khi AutoReup ghi nơi đăng, nên chỉ có link): hỏi server, server hỏi YouTube (oEmbed). Kết quả nhớ ở
// `kd.kenhBai[link]`: chuỗi = tên kênh, "" = không biết (bài riêng tư, đã xoá, mất mạng), null = đang hỏi.
async function kdKenhBai(link) {
  if (link in kd.kenhBai) return kd.kenhBai[link];
  kd.kenhBai[link] = null;
  try {
    const res = await fetch(`/api/dang/kenh-bai?link=${encodeURIComponent(link)}`);
    const d = await jsonOrEmpty(res);
    kd.kenhBai[link] = res.ok ? String(d.ten || "") : "";
  } catch { kd.kenhBai[link] = ""; }
  return kd.kenhBai[link];
}

// Link bài YouTube có mã video 11 ký tự đọc được (cùng quy tắc `ma_video_youtube` của server): link khác thì khỏi hỏi (server sẽ trả 400)
const kdLinkBaiYoutube = (link) => /^https:\/\/(?:youtu\.be\/|(?:www\.|m\.)?youtube\.com\/(?:watch\?(?:[^#]*&)?v=|shorts\/|live\/|embed\/)|studio\.youtube\.com\/video\/)[A-Za-z0-9_-]{11}(?![A-Za-z0-9_-])/.test(link || "");

// Tên kênh/page mà một nơi đăng đã/sẽ lên, hiện cạnh huy hiệu nền tảng ("YouTube  Cậu Vàng Review"). `lamLai`: vẽ lại bảng khi hỏi YouTube xong.
function kdTenKenh(s, lamLai) {
  const el = document.createElement("span");
  el.className = "ld-kenh";
  const mo = (chu, tip) => { el.textContent = chu; el.title = tip || ""; el.classList.add("is-mo"); return el; };
  if (s.kenh) {
    el.textContent = s.kenh;
    el.title = `Kênh/page của ${s.ten} mà video này đã định đăng lên`;
    return el;
  }
  if (s.kenhId) return kd.dich.length ? mo("nơi đăng đã bị xoá khỏi danh sách", "Mục Nơi đăng ở trang Lịch không còn kênh này") : mo("…");
  if (s.nt === "youtube" && s.state === "done" && kdLinkBaiYoutube(s.link)) {              // bài cũ chưa ghi kênh: hỏi YouTube từ link bài
    const ten = kd.kenhBai[s.link];
    if (typeof ten === "string" && ten) { el.textContent = ten; el.title = "Kênh thật của bài này, do YouTube trả lời"; return el; }
    if (ten === undefined || ten === null) {
      if (ten === undefined) kdKenhBai(s.link).then(lamLai);
      return mo("đang hỏi YouTube xem bài này ở kênh nào...");
    }
  }
  return mo("chưa ghi kênh", "Bài đăng trước khi AutoReup ghi lại kênh nên không biết đã lên kênh nào" + (s.link ? ": bấm Mở bài đã đăng để xem" : ""));
}

// Hỏi danh sách việc đăng của server khi Kho có thành phẩm đăng bằng trình duyệt chưa đủ; trả true nếu còn việc đang chạy (để thăm dò tiếp)
async function kdSync() {
  const can = lib.items.some((i) => kdQuaTrinhDuyet(i) && ((!isCompleted(i) && i.publish.status !== "published") || kd.theoDoi.has(i.id)));
  if (!can) { kd.viec = []; kd.live = false; return false; }
  let hoi = false;
  try {
    const res = await fetch("/api/dang");
    const d = await jsonOrEmpty(res);
    if (res.ok) { kd.viec = d.viec || []; kd.dich = d.dich || kd.dich; kdDichLuc = Date.now(); hoi = true; }
  } catch { /* server bận: giữ danh sách lần trước */ }
  if (hoi) for (const id of [...kd.theoDoi]) if (!kd.viec.some((v) => v.ma_muc === id && kdDangChay(v))) kd.theoDoi.delete(id);   // việc đăng lại đã xong: thôi theo dõi
  kd.live = lib.items.some((i) => kdStates(i).some((s) => s.live));
  return kd.live;
}

// Một chuỗi ngắn đổi khi trạng thái đăng của mục đổi, để `lib.sig` dựng lại thẻ
function kdSig(i) {
  const p = i.publish;
  if (!p) return "";
  return `|${p.status}${Object.keys(p.dang || {}).join("+")}${p.error || ""}${kdStates(i).map((s) => s.state[0]).join("")}`;
}

// Hàng huy hiệu trên thẻ: mỗi nơi cần đăng một huy hiệu ("YouTube", "Facebook · lỗi"...), lý do ở tooltip và ở hộp xem video
function kdChips(i) {
  const box = document.createElement("div");
  box.className = "pub-chips";
  for (const s of kdStates(i)) {
    const c = stateBadge(KD_BADGE[s.state], s.chip);
    c.title = s.kenh ? `${s.kenh}: ${s.detail}` : s.detail;          // tooltip nói rõ kênh/page nào
    box.appendChild(c);
  }
  return box;
}

// Mục "Đăng lên nền tảng" trong hộp xem video: từng nơi, lý do lỗi hiện rõ và nút Đăng lại / Đã lên rồi cho nơi chưa đăng được
function kdRenderPanel(i) {
  const box = $("lp-dang");
  const list = $("lp-dang-list");
  list.textContent = "";
  $("lp-dang-note").textContent = "";
  const states = kdStates(i);
  box.hidden = !states.length;
  if (!states.length) return;
  $("lp-dang-sum").textContent = `Đã đăng ${states.filter((s) => s.state === "done").length}/${states.length} nơi`;
  for (const s of states) {
    const li = document.createElement("li");
    li.dataset.state = s.state;
    const detail = document.createElement("span");
    detail.className = "ld-detail";
    if (s.state === "done" && /^https:\/\//.test(s.link)) {
      const a = document.createElement("a");
      a.href = s.link;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = "Mở bài đã đăng";
      detail.appendChild(a);
    } else {
      detail.textContent = s.detail || "";
    }
    const lamLai = () => { if (lp.item && lp.item.id === i.id) kdRenderPanel(lib.items.find((x) => x.id === i.id) || i); };
    li.append(stateBadge(KD_BADGE[s.state], s.chip), kdTenKenh(s, lamLai), detail);       // nền tảng nào và KÊNH nào, rồi tới link/lý do
    if (s.state === "done" && s.loiLai) {                       // lần "Đăng lại" gần nhất lỗi: bài cũ vẫn còn, nói rõ để người dùng không tưởng đã đăng lại được
      const loi = document.createElement("span");
      loi.className = "ld-loi";
      loi.textContent = `Lần đăng lại gần nhất lỗi: ${s.loiLai}`;
      detail.appendChild(document.createElement("br"));
      detail.appendChild(loi);
    }
    if (s.live && s.viecId) {                                   // việc đang chờ/chạy (kể cả bị kẹt): xử lý tay bằng cách dừng hoặc huỷ
      const stop = document.createElement("button");
      stop.type = "button";
      stop.className = s.state === "stuck" ? "btn small" : "btn secondary small";
      stop.textContent = s.viecTT === "queued" ? "Huỷ việc chờ" : "Dừng việc này";
      stop.title = s.viecTT === "queued" ? `Gỡ việc đăng lên ${s.ten} khỏi hàng chờ` : `Đóng trình duyệt đang đăng lên ${s.ten} để hàng đợi chạy tiếp`;
      stop.addEventListener("click", () => kdDung(s));
      li.appendChild(stop);
    }
    if (kdCanXuLy(s)) {
      const again = document.createElement("button");
      again.type = "button";
      again.className = "btn small";
      again.textContent = "Đăng lại";
      again.title = `Mở trình duyệt, tải video lên và đăng công khai lên ${s.ten} (các nơi đã đăng không bị đăng lại)`;
      again.addEventListener("click", () => dangTrinhDuyet(i, false, s.nt));
      const had = document.createElement("button");
      had.type = "button";
      had.className = "btn secondary small";
      had.textContent = "Đã lên rồi";
      had.title = `Video đã có trên ${s.ten}: ghi nhận để AutoReup không đăng lại`;
      had.addEventListener("click", () => kdDaLen(i, s));
      li.append(again, had);
    }
    if (s.state === "done") {                                   // đã có bài vẫn đăng lại được (đăng nhầm kênh, bài bị xoá...): tạo THÊM một bài, không đè bài cũ
      const lai = document.createElement("button");
      lai.type = "button";
      lai.className = "btn secondary small";
      lai.textContent = "Đăng lại";
      lai.title = `Đăng THÊM một bài nữa lên ${s.ten} (chọn nơi đăng). Bài đã đăng KHÔNG bị xoá: nếu đăng nhầm kênh, bạn tự xoá bài cũ trên ${s.ten}.`;
      lai.addEventListener("click", () => dangTrinhDuyet(i, false, s.nt, true));
      li.appendChild(lai);
    }
    list.appendChild(li);
  }
  const note = $("lp-dang-note");
  if (states.some((s) => s.state === "stuck")) {
    note.textContent = "Có việc đăng chạy quá lâu. Bấm \"Dừng việc này\" để đóng trình duyệt bị kẹt, rồi đăng lại (đăng lại khi việc cũ còn chạy dễ bị đăng trùng).";
  } else if (states.some((s) => s.state === "check")) {
    note.textContent = "AutoReup đã bấm Đăng nhưng chưa xác nhận được bài đã lên: kiểm tra trên nền tảng trước. Lên rồi thì bấm \"Đã lên rồi\", chưa thì bấm \"Đăng lại\".";
  } else if (states.some(kdCanXuLy)) {
    note.textContent = "Lần đăng này chưa bấm Đăng nên chưa có bài: bấm \"Đăng lại\" được. Nếu bạn biết bài đã lên nền tảng rồi thì bấm \"Đã lên rồi\".";
  }
}

// Xử lý tay việc đăng bị kẹt (POST /api/dang/viec/{id}/dung): việc đang chạy thì đóng trình duyệt của nó (hàng đợi chạy tiếp, việc báo lỗi),
// việc còn chờ tới lượt thì gỡ khỏi hàng. Đã bấm Đăng thì bài có thể đã lên: dấu chuyển sang "cần kiểm tra".
async function kdDung(s) {
  const chay = s.viecTT !== "queued";
  if (!(await confirmDialog(chay
    ? `Đóng trình duyệt đang đăng lên ${s.ten}? Việc đăng sẽ báo lỗi và hàng đợi chạy tiếp. Nếu AutoReup đã bấm Đăng rồi thì bài có thể đã lên ${s.ten}: sau đó hãy kiểm tra trước khi đăng lại.`
    : `Huỷ việc đăng lên ${s.ten} đang chờ tới lượt?`, { title: chay ? "Dừng việc đăng?" : "Huỷ việc chờ?", ok: chay ? "Dừng việc này" : "Huỷ việc", danger: chay }))) return;
  try {
    const res = await fetch(`/api/dang/viec/${encodeURIComponent(s.viecId)}/dung`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không dừng được");
    toast(chay ? "✓ Đã đóng trình duyệt, việc đăng sẽ báo lỗi trong giây lát" : "✓ Đã huỷ việc chờ");
  } catch (e) {
    toast(e.message || "Không dừng được");
  }
  loadLibrary();
}

// Ghi nhận thủ công video đã lên một nền tảng dù bộ đăng báo lỗi (POST /api/library/{id}/dang/da-dang): để lần sau không đăng trùng
async function kdDaLen(i, s) {
  if (!(await confirmDialog(`Ghi nhận video này ĐÃ đăng lên ${s.ten}? AutoReup sẽ không đăng lên ${s.ten} nữa. Chỉ bấm khi bạn đã thấy video trên ${s.ten}.`, { title: "Đã lên rồi?", ok: "Đã lên rồi" }))) return;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/dang/da-dang`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ nen_tang: s.nt }),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không ghi nhận được");
    toast(`✓ Đã ghi nhận video đã lên ${s.ten}`);
  } catch (e) {
    toast(e.message || "Không ghi nhận được");
  }
  loadLibrary();
}
