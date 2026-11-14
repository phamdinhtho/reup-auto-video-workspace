/* Trang Reels (tầng Studio): đăng video Thành phẩm lên TikTok, Facebook và YouTube. Dữ liệu: GET /api/library (thành phẩm) và GET /api/dang (nơi đăng, đăng nhập,
   việc đang chạy, nạp bằng dangLoad của dang.js). Trạng thái từng nền tảng tính bằng `kdStates` (shared/dang-trang-thai.js) đúng cách trang Kho hiểu.
   Đăng bằng POST /api/tang/studio/dang (xếp hàng, đăng đủ mọi nơi thì tự Hoàn thành). Nơi đăng KHÔNG được nhớ qua các lần mở trang và luôn hỏi xác nhận
   trước khi đăng thật: đăng công khai khó thu hồi. Chữ từ server luôn gán bằng textContent. */

const RL_NT = ["tiktok", "facebook", "youtube"];
const RL_LOC = [["cho", "Chờ đăng"], ["chua_du", "Chưa đủ điều kiện"], ["dang", "Đang đăng"], ["loi", "Cần xử lý"], ["xong", "Đã đăng"]];
const RL_TOI_DA = 150;                                       // số dòng hiện tối đa mỗi lần (tab Đã đăng có thể rất dài)
const rl = { items: [], loc: "cho", chon: new Set(), dest: {}, busy: false, timer: null, cong: new Map() };   // cong: mã thành phẩm -> { san_sang, ma (video gốc) }

const rlEl = (tag, cls, ...kids) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  for (const k of kids) if (k != null) e.append(k);
  return e;
};

// Cổng vào hàng chờ Studio (backend/tang/services/san_sang.py): thành phẩm chỉ chọn đăng được khi video gốc đã xử lý ĐỦ các bước
async function rlLoadCong() {
  rl.cong = new Map();
  try {
    const res = await fetch("/api/tang/ket-qua");
    const d = await jsonOrEmpty(res);
    for (const r of res.ok ? d : []) for (const t of r.thanh_pham || []) rl.cong.set(t.id, { san_sang: t.san_sang, ma: r.ma });
  } catch { /* không hỏi được cổng: mọi thành phẩm coi là chưa đủ điều kiện, backend vẫn chặn */ }
}

async function rlLoadItems() {
  try {
    const res = await fetch("/api/library");
    const d = await jsonOrEmpty(res);
    rl.items = res.ok ? (d.items || []).filter((i) => i.product && !i.missing && !i.excluded && !i.split) : [];
  } catch { rl.items = []; }
}

// Nhóm của một thành phẩm: xong (đã Hoàn thành) | dang (có nơi đang đăng) | loi (có nơi lỗi/cần kiểm tra/treo) | cho (còn lại)
function rlNhom(i) {
  if (i.completed) return "xong";
  const st = rlTrangThai(i);
  if (st.some((s) => s.live)) return "dang";
  if (st.some((s) => kdCanXuLy(s) || s.state === "stuck")) return "loi";
  return (rl.cong.get(i.id) || {}).san_sang ? "cho" : "chua_du";
}

const rlTrangThai = (i) => kdStates(i, (dang.data && dang.data.viec) || [], Date.now() / 1000, (dang.data && dang.data.dich) || []);

function rlDich() {
  return RL_NT.map((nt) => rl.dest[nt]).filter(Boolean);
}

// ---------------------------------------------------------------- nơi đăng (mỗi nền tảng một nơi)
function rlRenderDest() {
  const box = $("rl-dest");
  box.textContent = "";
  if (!dang.data) { box.append(rlEl("div", "hint", "Đang tải nơi đăng...")); return; }
  for (const nt of RL_NT) {
    const dich = (dang.data.dich || []).filter((d) => d.nen_tang === nt);
    const logged = !!((dang.data.nen_tang || {})[nt] || {}).dang_nhap_luc;
    const sel = rlEl("select");
    sel.setAttribute("aria-label", `Nơi đăng ${KD_TEN[nt]}`);
    sel.autocomplete = "off";
    sel.disabled = !logged || !dich.length;
    sel.append(new Option("Không đăng lên " + KD_TEN[nt], ""));
    for (const d of dich) sel.append(new Option(d.ten, d.id));
    sel.value = dich.some((d) => d.id === rl.dest[nt]) ? rl.dest[nt] : "";
    rl.dest[nt] = sel.value;
    const logo = rlEl("span", "rl-logo");
    const capNhatLogo = () => {
      logo.textContent = "";
      const d = dich.find((x) => x.id === sel.value);
      if (d) logo.append(dangLogo(d, 32));
    };
    capNhatLogo();
    sel.addEventListener("change", () => { rl.dest[nt] = sel.value; capNhatLogo(); rlSync(); });
    const note = !logged ? "Chưa đăng nhập" : !dich.length ? "Chưa lưu nơi đăng" : "";
    box.append(rlEl("div", "rl-plat", rlEl("div", "rl-plat-h", rlEl("b", null, KD_TEN[nt]),
      stateBadge(logged ? "done" : "paused", logged ? "Đã đăng nhập" : "Chưa đăng nhập")), rlEl("div", "rl-pick", logo, sel),
      note ? (() => { const a = rlEl("a", "hint", note + ": mở trang Nơi đăng"); a.href = "noi-dang.html"; return a; })() : null));
  }
}

// ---------------------------------------------------------------- danh sách video
function rlRenderFilters() {
  const box = $("rl-filters");
  box.textContent = "";
  const dem = { cho: 0, chua_du: 0, dang: 0, loi: 0, xong: 0 };
  for (const i of rl.items) dem[rlNhom(i)]++;
  for (const [k, ten] of RL_LOC) {
    const b = rlEl("button", "rl-pill", ten, rlEl("span", null, String(dem[k])));
    b.type = "button";
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", String(k === rl.loc));
    b.addEventListener("click", () => { rl.loc = k; rl.chon.clear(); rlRender(); });
    box.append(b);
  }
}

function rlHang(i) {
  const cb = rlEl("input");
  cb.type = "checkbox";
  cb.autocomplete = "off";
  cb.checked = rl.chon.has(i.id);
  const chuaDu = rlNhom(i) === "chua_du";
  cb.disabled = i.completed || chuaDu;
  cb.setAttribute("aria-label", `Chọn «${i.title || "video"}»`);
  cb.addEventListener("change", () => { if (cb.checked) rl.chon.add(i.id); else rl.chon.delete(i.id); rlSync(); });
  const thumb = rlEl("img", "rl-thumb");
  thumb.loading = "lazy";
  thumb.alt = "";
  thumb.src = `/api/library/${encodeURIComponent(i.id)}/thumb`;
  thumb.addEventListener("error", () => { thumb.style.visibility = "hidden"; });
  const badges = rlEl("div", "rl-badges");
  const st = rlTrangThai(i);
  for (const s of st) badges.append(stateBadge(KD_BADGE[s.state], s.state === "done" ? `${KD_TEN[s.nt] || s.nt} · đã đăng` : s.chip));
  if (!st.length) badges.append(rlEl("span", "rl-muted", "Chưa đăng"));
  if (chuaDu) {
    const kt = rlEl("a", null, "Chưa đủ các bước xử lý: kiểm tra");
    kt.href = `ket-qua.html?id=${encodeURIComponent((rl.cong.get(i.id) || {}).ma || i.id)}`;
    badges.append(stateBadge("error", "Chưa đủ điều kiện"), kt);
  }
  const phut = i.duration ? `${Math.floor(i.duration / 60)}:${String(Math.round(i.duration % 60)).padStart(2, "0")}` : "";
  const mo = rlEl("a", "btn secondary small", "Mở trong Kho");
  mo.href = `library.html?open=${encodeURIComponent(i.id)}`;
  mo.target = "_blank";
  mo.rel = "noopener noreferrer";
  mo.title = "Mở video ở trang Kho: đăng lại, ghi nhận đã lên, xem chi tiết";
  const hang = rlEl("li", "rl-row", rlEl("label", "rl-sel", cb), thumb,
    rlEl("div", "rl-main", rlEl("b", null, i.title || "(Không có tiêu đề)"), rlEl("small", null, [typeof i.product === "string" ? i.product : "", phut].filter(Boolean).join(" · ")), badges), mo);
  return hang;
}

function rlRenderList() {
  const ds = rl.items.filter((i) => rlNhom(i) === rl.loc).sort((a, b) => String(b.added_at || "").localeCompare(String(a.added_at || ""))).slice(0, RL_TOI_DA);
  const list = $("rl-list");
  list.textContent = "";
  for (const i of ds) list.append(rlHang(i));
  const trong = $("rl-empty");
  trong.hidden = ds.length > 0;
  trong.textContent = ds.length ? "" : ({
    cho: "Chưa có thành phẩm nào chờ đăng. Chỉ thành phẩm của video đã xử lý ĐỦ các bước mới hiện ở đây.",
    chua_du: "Không có thành phẩm nào đang thiếu bước xử lý.",
    dang: "Không có video nào đang đăng.", loi: "Không có thành phẩm nào lỗi hoặc cần đăng lại.", xong: "Chưa có video nào đăng xong.",
  })[rl.loc];
  $("rl-all").disabled = rl.loc === "xong" || !ds.length;
  rl.hienTai = ds;
}

function rlSync() {
  const n = rl.chon.size, k = rlDich().length;
  const thu = $("rl-thu").checked;
  $("rl-post").disabled = rl.busy || !n || !k;
  $("rl-post-t").textContent = n && k ? `${thu ? "Chạy thử" : "Đăng"} ${n} video lên ${k} nơi` : thu ? "Chạy thử" : "Đăng";
  $("rl-note").textContent = !n ? "Chọn ít nhất một video." : !k ? "Chọn ít nhất một nơi đăng ở bước 1." : "";
  $("rl-all").checked = !!(rl.hienTai && rl.hienTai.length) && rl.hienTai.every((i) => rl.chon.has(i.id));
}

function rlRender() {
  rlRenderDest();
  rlRenderFilters();
  rlRenderList();
  rlSync();
}

// ---------------------------------------------------------------- đăng
async function rlDang() {
  const dich = rlDich();
  const thu = $("rl-thu").checked;
  const ma = [...rl.chon];
  if (!ma.length || !dich.length || rl.busy) return;
  const ten = dich.map((id) => { const d = ((dang.data && dang.data.dich) || []).find((x) => x.id === id) || {}; return `${d.ten || id} (${KD_TEN[d.nen_tang] || d.nen_tang || ""})`; });
  if (!thu) {
    const ok = await confirmDialog(`${ma.length > 1 ? `${ma.length} video` : "Video"} sẽ được đăng CÔNG KHAI lên: ${ten.join(", ")}. Đăng công khai khó thu hồi, hãy chắc chắn.`,
      { title: "Đăng công khai?", ok: "Đăng", cancel: "Không đăng lúc này", danger: true });
    if (!ok) return;
  }
  rl.busy = true;
  rlSync();
  const kq = $("rl-result");
  try {
    const res = await fetch("/api/tang/studio/dang", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ma_muc: ma, dich_ids: dich, nhan_ai: $("rl-ai").checked, chay_thu: thu }) });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không xếp hàng đăng được");
    kq.hidden = false;
    kq.textContent = "";
    kq.append(rlEl("b", null, `${thu ? "Đã xếp hàng chạy thử" : "Đã xếp hàng đăng"} ${d.xep} video`), d.bo_qua ? ` · bỏ qua ${d.bo_qua} (đã đăng đủ các nơi hoặc đang có việc)` : "");
    for (const l of d.loi || []) {
      const t = (rl.items.find((i) => i.id === l.ma) || {}).title || l.ma;
      kq.append(rlEl("div", "error", `${t}: ${l.loi}`));
    }
    rl.chon.clear();
  } catch (e) {
    kq.hidden = false;
    kq.textContent = e.message;
    kq.className = "rl-result error";
  } finally {
    rl.busy = false;
    await rlRefresh();
  }
}

async function rlRefresh() {
  await Promise.all([rlLoadItems(), rlLoadCong(), dangLoad()]);
  rlRender();
  clearTimeout(rl.timer);
  // còn việc đang đăng thì tự làm mới để thấy kết quả; hết việc thì thôi
  if (((dang.data && dang.data.viec) || []).some((v) => kdDangChay(v))) rl.timer = setTimeout(rlRefresh, 5000);
}

$("rl-all").addEventListener("change", () => {
  for (const i of rl.hienTai || []) if ($("rl-all").checked) rl.chon.add(i.id); else rl.chon.delete(i.id);
  rlRenderList();
  rlSync();
});
$("rl-thu").addEventListener("change", rlSync);
$("rl-post").addEventListener("click", rlDang);
rlRefresh();
