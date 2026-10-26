// Trang Lịch: "Nơi đăng" để đăng thành phẩm bằng trình duyệt thật (backend/services/tu_dong_hoa/dang_trinh_duyet.py).
// Lưu kênh YouTube (link YouTube Studio), đăng nhập một lần bằng cửa sổ riêng, xem các việc đăng đang chạy.
// Quy trình chọn nơi đăng ở mục "Đăng bằng trình duyệt" của khung Sửa (waEditDang trong edit-publish.js).

const dang = { data: null, timer: null, ready: ["youtube", "facebook", "tiktok"] };     // `ready`: nền tảng đã có bộ đăng, khớp SAN_SANG ở backend
const DANG_NAMES = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };

async function dangLoad() {
  try {
    const res = await fetch("/api/dang");
    const d = await jsonOrEmpty(res);
    if (!res.ok) return null;
    dang.data = d;
  } catch { return null; }
  dangRender();
  clearTimeout(dang.timer);
  const busy = Object.values(dang.data.nen_tang).some((p) => p.dang_nhap.state === "waiting") || dang.data.viec.some((v) => ["queued", "running"].includes(v.trang_thai));
  if (busy) dang.timer = setTimeout(dangLoad, 2000);
  return dang.data;
}

async function dangCall(url, method, body) {
  const res = await fetch(url, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không thực hiện được");
  return d;
}

// Logo của nơi đăng (ảnh chụp lúc lấy thông tin); chưa có thì hiện chữ cái đầu của tên
function dangLogo(x, size = 28) {
  const box = document.createElement("span");
  box.className = "dang-logo";
  box.style.width = box.style.height = `${size}px`;
  if (x.anh_luc) {
    const img = document.createElement("img");
    img.src = `/api/dang/anh/${x.id}?v=${x.anh_luc}`;
    img.alt = "";
    img.width = img.height = size;
    box.appendChild(img);
  } else {
    box.textContent = (x.ten || "?").trim().charAt(0).toUpperCase();
  }
  return box;
}

const DANG_HINT = {
  youtube: "Chưa lưu kênh nào. Mở YouTube Studio, sao chép địa chỉ trang của kênh (https://studio.youtube.com/channel/UC...) rồi lưu ở ô bên dưới.",
  facebook: "Chưa lưu nơi đăng nào. Page: mở Meta Business Suite, chọn page rồi sao chép địa chỉ (có asset_id). Tài khoản cá nhân: không cần link.",
  tiktok: "Chưa lưu tài khoản nào. Dán link trang cá nhân (https://www.tiktok.com/@ten_tai_khoan). Video đăng lên tài khoản TikTok đang đăng nhập ở trên.",
};

// Dòng đăng nhập của một nền tảng (đầu mỗi nhóm)
function dangLoginRow(key, p) {
  const row = document.createElement("div");
  row.className = "wfa-row dang-login";
  const name = document.createElement("b");
  name.textContent = DANG_NAMES[key];
  const st = document.createElement("span");
  st.className = "hint";
  const dn = p.dang_nhap;
  st.textContent = dn.state === "waiting" || dn.state === "failed" ? dn.message
    : p.dang_nhap_luc ? `Đã đăng nhập (${p.dang_nhap_luc.replace("T", " ")})` : "Chưa đăng nhập";
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "btn secondary small";
  btn.textContent = dn.state === "waiting" ? "Huỷ" : p.dang_nhap_luc ? "Đăng nhập lại" : "Đăng nhập";
  btn.addEventListener("click", async () => {
    try {
      await dangCall(`/api/dang/dang-nhap/${key}${dn.state === "waiting" ? "/huy" : ""}`, "POST");
    } catch (e) { toast(e.message); }
    dangLoad();
  });
  row.append(name, st, btn);
  return row;
}

// Dòng một nơi đăng: logo, tên (kèm tên kênh thật nếu khác), loại/link, nút lấy tên và logo, xoá
function dangDichRow(x) {
  const row = document.createElement("div");
  row.className = "wfa-row dang-dich";
  const label = document.createElement("span");
  label.className = "dang-label";
  label.appendChild(dangLogo(x));
  const nm = document.createElement("b");
  nm.textContent = x.ten;
  const sub = document.createElement("span");
  sub.className = "hint";
  const loai = x.loai === "ca_nhan" ? "tài khoản cá nhân" : x.loai === "page" ? "page" : x.nen_tang === "tiktok" ? "tài khoản" : "kênh";
  sub.textContent = `${x.ten_kenh && x.ten_kenh !== x.ten ? " (" + x.ten_kenh + ")" : ""} · ${loai}${x.loai === "ca_nhan" ? "" : " · " + x.url}`;
  label.append(nm, sub);
  const info = document.createElement("button");
  info.type = "button";
  info.className = "btn secondary small";
  info.textContent = x.anh_luc ? "Làm mới tên và logo" : "Lấy tên và logo";
  info.title = "Mở trình duyệt đã đăng nhập, đọc tên kênh/page và chụp logo (vài giây)";
  info.addEventListener("click", async () => {
    info.disabled = true;
    info.textContent = "Đang lấy...";
    try { await dangCall(`/api/dang/dich/${x.id}/thong-tin`, "POST"); toast("✓ Đã lấy tên và logo"); } catch (e) { toast(e.message); }
    dangLoad();
  });
  const del = document.createElement("button");
  del.type = "button";
  del.className = "btn secondary small";
  del.textContent = "Xoá";
  del.addEventListener("click", async () => {
    if (!(await confirmDialog(`Xoá nơi đăng "${x.ten}"? Các quy trình đang chọn nơi này sẽ không đăng được nữa.`, { title: "Xoá nơi đăng", ok: "Xoá", danger: true }))) return;
    try { await dangCall(`/api/dang/dich/${x.id}`, "DELETE"); } catch (e) { toast(e.message); }
    dangLoad();
  });
  row.append(label, info, del);
  return row;
}

function dangRender() {
  const root = $("dang-body");
  if (!root || !dang.data) return;
  const d = dang.data;
  root.textContent = "";
  if (!d.trinh_duyet) {
    const warn = document.createElement("div");
    warn.className = "error";
    warn.textContent = "Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).";
    root.appendChild(warn);
  }
  // Gom theo nền tảng: mỗi nhóm có dòng đăng nhập rồi tới các nơi đăng của nền tảng đó (Facebook: tài khoản cá nhân trước, rồi các page)
  for (const key of dang.ready) {
    const group = document.createElement("section");
    group.className = "dang-nt";
    group.appendChild(dangLoginRow(key, d.nen_tang[key]));
    const list = document.createElement("div");
    list.className = "dang-list";
    const mine = d.dich.filter((x) => x.nen_tang === key).sort((a, b) => (a.loai === "ca_nhan" ? 0 : 1) - (b.loai === "ca_nhan" ? 0 : 1));
    if (!mine.length) {
      const none = document.createElement("div");
      none.className = "hint";
      none.textContent = DANG_HINT[key];
      list.appendChild(none);
    }
    for (const x of mine) list.appendChild(dangDichRow(x));
    group.appendChild(list);
    root.appendChild(group);
  }

  const form = document.createElement("form");
  form.className = "wfa-row dang-form";
  const kind = document.createElement("select");
  kind.setAttribute("aria-label", "Loại nơi đăng");
  for (const [v, t] of [["youtube", "YouTube (kênh)"], ["facebook:page", "Facebook page"], ["facebook:ca_nhan", "Facebook cá nhân"], ["tiktok", "TikTok (tài khoản)"]]) {
    const op = document.createElement("option");
    op.value = v;
    op.textContent = t;
    kind.appendChild(op);
  }
  const url = document.createElement("input");
  url.className = "text-input";
  url.type = "url";
  url.autocomplete = "off";
  const syncKind = () => {
    const k = kind.value;
    url.hidden = k === "facebook:ca_nhan";
    url.required = !url.hidden;
    url.placeholder = k === "youtube" ? "https://studio.youtube.com/channel/UC..." : k === "tiktok" ? "https://www.tiktok.com/@ten_tai_khoan" : "https://business.facebook.com/latest/...?asset_id=123456789";
    url.setAttribute("aria-label", k === "youtube" ? "Link kênh YouTube Studio" : k === "tiktok" ? "Link trang cá nhân TikTok" : "Link page trong Meta Business Suite");
  };
  kind.addEventListener("change", syncKind);
  syncKind();
  const ten = document.createElement("input");
  ten.className = "text-input";
  ten.type = "text";
  ten.maxLength = 60;
  ten.placeholder = "Tên gợi nhớ (ví dụ: Kênh chính)";
  ten.setAttribute("aria-label", "Tên nơi đăng");
  ten.autocomplete = "off";
  const add = document.createElement("button");
  add.type = "submit";
  add.className = "btn small";
  add.textContent = "Lưu kênh";
  form.append(kind, url, ten, add);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    add.disabled = true;
    try {
      const [nenTang, loai] = kind.value.split(":");
      await dangCall("/api/dang/dich", "POST", { nen_tang: nenTang, loai: loai || null, ten: ten.value.trim(), url: url.hidden ? "" : url.value.trim() });
      toast("✓ Đã lưu nơi đăng");
    } catch (err) { toast(err.message); }
    add.disabled = false;
    dangLoad();
  });
  root.appendChild(form);

  if (d.viec.length) {
    const h = document.createElement("div");
    h.className = "flabel";
    h.textContent = "Việc đăng gần đây";
    root.appendChild(h);
    for (const v of d.viec.slice().reverse()) {
      const row = document.createElement("div");
      row.className = "hint dang-viec";
      row.dataset.state = v.trang_thai;
      row.textContent = `${v.ten} · ${v.ma_muc} · ${v.trang_thai === "error" ? v.loi : v.buoc}${v.link ? " · " + v.link : ""}`;
      root.appendChild(row);
    }
  }
}

if ($("dang-body")) {
  $("dang-noi").addEventListener("toggle", () => { if ($("dang-noi").open) dangLoad(); });
  // Có tên các nơi đăng rồi thì dựng lại bảng quy trình (dòng tóm tắt "Đăng bằng trình duyệt" cần tên)
  dangLoad().then((d) => { if (d && typeof waRender === "function" && wa.list.length) waRender(); });
}
