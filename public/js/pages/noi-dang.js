/* Trang Nơi đăng (tầng Studio): bảng nơi đăng và đăng nhập do dang.js dựng vào #dang-body; file này thêm bảng "Thành phẩm cần xử lý": kênh (nơi đăng) nào có
   video lỗi hoặc cần đăng lại, và video nào. Trạng thái từng nơi tính bằng `kdStates` (shared/dang-trang-thai.js), đúng cách trang Kho hiểu, nên hai trang không
   bao giờ nói khác nhau. Đăng lại / "Đã lên rồi" làm ở trang Kho (nút Mở của từng video) vì ở đó có hộp xác nhận và việc theo dõi tiến độ.
   Chữ từ server luôn gán bằng textContent. */

const nd2 = { items: null, timer: null };
const ND2_NHAN = { error: "Lỗi", check: "Cần kiểm tra", stuck: "Có thể treo", missing: "Chưa đăng" };

async function nd2LoadItems() {
  try {
    const res = await fetch("/api/library");
    const d = await jsonOrEmpty(res);
    nd2.items = res.ok ? (d.items || []).filter((i) => !i.missing) : [];
  } catch { nd2.items = []; }
}

// Gom theo nơi đăng cho MỌI thành phẩm đã đăng/đăng thử bằng trình duyệt: [{ id, nen_tang, ten, da_xoa, tong, on, live, van_de: [{ item, s }] }], nơi nhiều vấn đề đứng trước.
// "Vấn đề" = nơi cần người dùng xử lý (`kdCanXuLy`) hoặc việc đăng có thể đang treo. Video đã Hoàn thành không tính.
function nd2TinhKenh(items, dsDich, viec, now = Date.now() / 1000) {
  const kenh = new Map();
  const lay = (id, nt) => {
    if (!kenh.has(id)) {
      const d = dsDich.find((x) => x.id === id);
      kenh.set(id, { id, nen_tang: nt, ten: d ? d.ten : (id.startsWith("?") ? "Nơi đăng chưa rõ" : "Nơi đăng đã xoá"), da_xoa: !d && !id.startsWith("?"), tong: 0, on: 0, live: 0, van_de: [] });
    }
    return kenh.get(id);
  };
  for (const d of dsDich) lay(d.id, d.nen_tang);
  for (const i of items) {
    if (!i.product || i.completed || !kdQuaTrinhDuyet(i)) continue;
    for (const s of kdStates(i, viec, now, dsDich)) {
      const k = lay(kdNoiDinh(i, s.nt, dsDich) || `?${s.nt}`, s.nt);
      k.tong++;
      if (s.live) k.live++;
      if (kdCanXuLy(s) || s.state === "stuck") k.van_de.push({ item: i, s }); else k.on++;
    }
  }
  const thuTu = { error: 0, check: 1, stuck: 2, missing: 3 };
  for (const k of kenh.values()) k.van_de.sort((a, b) => (thuTu[a.s.state] ?? 9) - (thuTu[b.s.state] ?? 9));
  return [...kenh.values()].sort((a, b) => b.van_de.length - a.van_de.length);
}

function nd2El(tag, cls, ...kids) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  for (const k of kids) if (k != null) e.append(k);
  return e;
}

function nd2Render() {
  const box = $("nd2-van-de");
  box.textContent = "";
  if (!dang.data || nd2.items == null) { box.append(nd2El("div", "hint", "Đang tải...")); return; }
  const ds = nd2TinhKenh(nd2.items, dang.data.dich || [], dang.data.viec || []);
  const n = ds.reduce((s, k) => s + k.van_de.length, 0);
  box.append(nd2El("div", "hint", n ? `${n} video cần xử lý. Bấm Mở trong Kho rồi bấm Đăng lại ở dòng kênh đó (hoặc Đã lên rồi nếu bạn thấy video đã có trên kênh).`
    : "Không có thành phẩm nào lỗi hoặc cần đăng lại."));
  if (!ds.length) { box.append(nd2El("div", "hint", "Chưa lưu nơi đăng nào.")); return; }
  const panel = nd2El("div", "wl-panel");
  const ngoi = [];
  for (const k of ds) {
    const kh = nd2El("div", "wl-kenh");
    kh.dataset.coVanDe = k.van_de.length ? "1" : "0";
    const dau = nd2El("div", "wl-kenh-dau", nd2El("b", null, `${KD_TEN[k.nen_tang] || k.nen_tang} · ${k.ten}`),
      stateBadge(k.van_de.length ? "error" : k.da_xoa ? "paused" : "done",
        k.van_de.length ? `${k.van_de.length} cần xử lý` : k.da_xoa ? "đã xoá" : k.tong ? "ổn" : "chưa đăng video nào"),
      nd2El("small", null, k.tong ? `${k.on}/${k.tong} video ổn${k.live ? ` · ${k.live} đang đăng` : ""}` : ""));
    kh.append(dau);
    for (const { item, s } of k.van_de) {
      const sub = nd2El("small", null, (s.detail || "").slice(0, 240));
      sub.title = s.detail || "";
      const mo = nd2El("a", "btn secondary small", "Mở trong Kho");
      mo.href = `library.html?open=${encodeURIComponent(item.id)}`;
      mo.target = "_blank";
      mo.rel = "noopener noreferrer";
      mo.title = "Mở video ở trang Kho để đăng lại hoặc ghi nhận đã lên";
      kh.append(nd2El("div", "wfa-li wl-video", nd2El("div", "wfa-li-t", nd2El("span", null, item.title || "(Không có tiêu đề)"), sub),
        stateBadge(KD_BADGE[s.state], ND2_NHAN[s.state] || s.state), mo));
    }
    if (k.van_de.length) panel.append(kh); else ngoi.push(kh);
  }
  // Nơi đăng không có vấn đề gì chỉ là nhiễu (9 dòng "ổn" lặp lại): gập vào một dòng, kênh có vấn đề luôn nằm trên cùng
  if (ngoi.length) panel.append(nd2El("details", "kq-why-wrap is-ok", nd2El("summary", null, `${ngoi.length} nơi đăng ổn, không cần xử lý`), ...ngoi));
  box.append(panel);
}

async function nd2Refresh() {
  await Promise.all([nd2LoadItems(), typeof dangLoad === "function" ? dangLoad() : null]);
  nd2Render();
  clearTimeout(nd2.timer);
  // còn việc đang đăng thì tự làm mới để thấy kết quả; hết việc thì thôi
  if ((dang.data && dang.data.viec || []).some((v) => kdDangChay(v))) nd2.timer = setTimeout(nd2Refresh, 5000);
}

nd2Refresh();
