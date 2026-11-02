// Trang Lịch: nút "Kênh đăng" ở mỗi quy trình mở bảng cho biết KÊNH nào (YouTube, Facebook page...) có video lỗi hoặc cần đăng lại, và video nào.
// Dữ liệu: thành phẩm trong Kho thuộc quy trình (`i.product` = tên quy trình, `wa.kho`) + nơi đăng đã lưu và việc đăng (`dang.data`, dang.js). Trạng thái từng
// nơi tính bằng `kdStates` (shared/dang-trang-thai.js), đúng cách trang Kho hiểu, nên hai trang không bao giờ nói khác nhau. Đăng lại / "Đã lên rồi" làm ở trang
// Kho (nút Mở của từng video) vì ở đó có hộp xác nhận và việc theo dõi tiến độ.

// Gom theo kênh (nơi đăng) của quy trình `w`: [{ id, nen_tang, ten, da_xoa, tong, on, live, van_de: [{ item, s }] }], kênh nhiều vấn đề đứng trước.
// "Vấn đề" = nơi cần người dùng xử lý (`kdCanXuLy`: lỗi, chưa đăng mà không còn việc nào chạy, cần kiểm tra) hoặc việc đăng có thể đang treo. Video đã Hoàn thành
// (người dùng đã chốt không đăng nữa) không tính. Kênh của mỗi video theo `kdNoiDinh` (nơi đã định / đã dùng), không có thì theo nơi đăng của quy trình cho nền tảng đó.
function wlTinhKenh(w, items, dsDich, viec, now = Date.now() / 1000) {
  const dichIds = ((w.options || {}).dang || {}).dich || [];
  const theoNen = {};
  const kenh = new Map();
  const lay = (id, nt) => {
    if (!kenh.has(id)) {
      const d = dsDich.find((x) => x.id === id);
      kenh.set(id, { id, nen_tang: nt, ten: d ? d.ten : (id.startsWith("?") ? "Nơi đăng chưa rõ" : "Nơi đăng đã xoá"), da_xoa: !d && !id.startsWith("?"), tong: 0, on: 0, live: 0, van_de: [] });
    }
    return kenh.get(id);
  };
  for (const id of dichIds) {
    const d = dsDich.find((x) => x.id === id);
    if (d) { theoNen[d.nen_tang] = id; lay(id, d.nen_tang); }
  }
  for (const i of items) {
    if (i.product !== w.name || i.completed || !kdQuaTrinhDuyet(i)) continue;
    for (const s of kdStates(i, viec, now, dsDich)) {
      const k = lay(kdNoiDinh(i, s.nt, dsDich) || theoNen[s.nt] || `?${s.nt}`, s.nt);
      k.tong++;
      if (s.live) k.live++;
      if (kdCanXuLy(s) || s.state === "stuck") k.van_de.push({ item: i, s }); else k.on++;
    }
  }
  const thuTu = { error: 0, check: 1, stuck: 2, missing: 3 };
  for (const k of kenh.values()) k.van_de.sort((a, b) => (thuTu[a.s.state] ?? 9) - (thuTu[b.s.state] ?? 9));
  return [...kenh.values()].sort((a, b) => b.van_de.length - a.van_de.length);
}

const wlSoVanDe = (ds) => ds.reduce((n, k) => n + k.van_de.length, 0);
const wlCoDang = (w) => !!(((w.options || {}).dang || {}).dich || []).length;
// Tính từ dữ liệu đang có trên trang; chưa tải xong nơi đăng thì chưa kết luận gì (trả null)
const wlKenh = (w) => (dang.data ? wlTinhKenh(w, wa.kho, dang.data.dich || [], dang.data.viec || []) : null);

const WL_NHAN = { error: "Lỗi", check: "Cần kiểm tra", stuck: "Có thể treo", missing: "Chưa đăng" };

// Bảng của một quy trình: mỗi kênh một khối, kênh có vấn đề liệt kê từng video kèm nút Mở trong Kho
function wlPanel(w) {
  const box = document.createElement("div");
  box.className = "wl-panel";
  const head = document.createElement("div");
  head.className = "wl-dau";
  const ds = wlKenh(w);
  if (!ds) {
    head.textContent = "Đang tải thông tin nơi đăng...";
    box.appendChild(head);
    return box;
  }
  const n = wlSoVanDe(ds);
  const tieuDe = document.createElement("b");
  tieuDe.textContent = "Kênh đăng";
  const tong = document.createElement("span");
  tong.className = "hint";
  tong.textContent = n ? `${n} video cần xử lý` : "Không có kênh nào lỗi hoặc cần đăng lại";
  head.append(tieuDe, tong);
  box.appendChild(head);
  if (n) {
    const goiY = document.createElement("div");
    goiY.className = "hint";
    goiY.textContent = "Bấm Mở trong Kho rồi bấm Đăng lại ở dòng kênh đó (hoặc Đã lên rồi nếu bạn thấy video đã có trên kênh).";
    box.appendChild(goiY);
  }
  if (!ds.length) {
    const e = document.createElement("div");
    e.className = "hint";
    e.textContent = "Quy trình này chưa có nơi đăng nào còn tồn tại: chọn nơi đăng ở Chỉnh sửa → Đăng bằng trình duyệt.";
    box.appendChild(e);
  }
  for (const k of ds) {
    const kh = document.createElement("div");
    kh.className = "wl-kenh";
    kh.dataset.coVanDe = k.van_de.length ? "1" : "0";
    const dau = document.createElement("div");
    dau.className = "wl-kenh-dau";
    const ten = document.createElement("b");
    ten.textContent = `${KD_TEN[k.nen_tang] || k.nen_tang} · ${k.ten}`;
    const bd = stateBadge(k.van_de.length ? "error" : k.da_xoa ? "paused" : "done",
      k.van_de.length ? `${k.van_de.length} cần xử lý` : k.da_xoa ? "đã xoá" : k.tong ? "ổn" : "chưa đăng video nào");
    const dem = document.createElement("small");
    dem.textContent = k.tong ? `${k.on}/${k.tong} video ổn${k.live ? ` · ${k.live} đang đăng` : ""}` : "";
    dau.append(ten, bd, dem);
    kh.appendChild(dau);
    for (const { item, s } of k.van_de) {
      const row = document.createElement("div");
      row.className = "wfa-li wl-video";
      const t = document.createElement("div");
      t.className = "wfa-li-t";
      const name = document.createElement("span");
      name.textContent = item.title || "(Không có tiêu đề)";
      const sub = document.createElement("small");
      sub.textContent = (s.detail || "").slice(0, 240);
      sub.title = s.detail || "";
      t.append(name, sub);
      const mo = document.createElement("a");
      mo.className = "btn secondary small";
      mo.href = `library.html?open=${encodeURIComponent(item.id)}`;
      mo.target = "_blank";
      mo.rel = "noopener noreferrer";
      mo.textContent = "Mở trong Kho";
      mo.title = "Mở video ở trang Kho để đăng lại hoặc ghi nhận đã lên";
      row.append(t, stateBadge(KD_BADGE[s.state], WL_NHAN[s.state] || s.state), mo);
      kh.appendChild(row);
    }
    box.appendChild(kh);
  }
  return box;
}

// Nút "Kênh đăng" ở cột thao tác của quy trình (null nếu quy trình không đăng bằng trình duyệt). Số đỏ = số video cần xử lý.
function wlNut(w) {
  if (!wlCoDang(w)) return null;
  const ds = wlKenh(w);
  const n = ds ? wlSoVanDe(ds) : 0;
  const mo = wa.dangOpen.has(w.id);
  const b = waBtn("Kênh đăng", "secondary", () => wlBam(w), "ui-upload");
  b.classList.add("wl-nut");
  b.setAttribute("aria-pressed", String(mo));
  b.title = n ? `${n} video cần xử lý: bấm để xem kênh nào lỗi hoặc cần đăng lại` : "Xem kênh nào lỗi hoặc cần đăng lại";
  if (n) {
    const dem = document.createElement("span");
    dem.className = "wl-dem";
    dem.textContent = String(n);
    b.appendChild(dem);
  }
  return b;
}

async function wlBam(w) {
  if (wa.dangOpen.has(w.id)) {
    wa.dangOpen.delete(w.id);
    waRender();
    return;
  }
  wa.dangOpen.add(w.id);
  wa.open.add(w.id);
  waRender();                                                       // hiện ngay bằng dữ liệu đang có
  await Promise.all([waLoadKho(), dangLoad()]);                     // rồi làm mới bằng dữ liệu mới nhất của Kho và việc đăng
  waRender();
  wlHenGio();
}

// Từ nút "Mở quy trình" ở hộp xem video của trang Kho: schedule.html?wf=<tên quy trình> mở đúng quy trình, kèm bảng "Kênh đăng" nếu nó có nơi đăng,
// rồi cuộn tới đó. Tham số bị xoá khỏi địa chỉ để tải lại trang không mở lại. Không thấy quy trình (đã đổi tên hoặc xoá) thì báo.
async function wlMoTheoUrl() {
  let ten = "";
  try { ten = new URLSearchParams(location.search).get("wf") || ""; } catch { /* trình duyệt không đọc được địa chỉ: bỏ qua */ }
  if (!ten) return;
  try { history.replaceState(null, "", location.pathname); } catch { /* không đổi được địa chỉ thì thôi */ }
  const w = wa.list.find((x) => x.name === ten);
  if (!w) { toast(`Không thấy quy trình "${ten}" (đã đổi tên hoặc đã bị xoá).`); return; }
  wa.open.add(w.id);
  if (wlCoDang(w)) wa.dangOpen.add(w.id);
  waRender();
  if (wlCoDang(w)) {
    await Promise.all([waLoadKho(), dangLoad()]);                   // dữ liệu Kho và việc đăng mới nhất rồi mới kết luận kênh nào lỗi
    waRender();
    wlHenGio();
  }
  const dong = document.querySelector(`.wa-row[data-id="${w.id}"]`);
  if (dong) dong.scrollIntoView({ block: "start" });
}

// Còn việc đang đăng ở quy trình đang mở bảng thì tự làm mới 5 giây một lần để thấy kết quả; hết việc thì thôi
function wlHenGio() {
  clearTimeout(wa.dangTimer);
  const can = wa.list.some((w) => wa.dangOpen.has(w.id) && (wlKenh(w) || []).some((k) => k.live));
  if (!can) return;
  wa.dangTimer = setTimeout(async () => {
    await Promise.all([waLoadKho(), dangLoad()]);
    waRender();
    wlHenGio();
  }, 5000);
}
