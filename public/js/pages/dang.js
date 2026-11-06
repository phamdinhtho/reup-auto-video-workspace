// Trang Nơi đăng (tầng Studio, noi-dang.html): "Nơi đăng" để đăng thành phẩm bằng trình duyệt thật (backend/services/tu_dong_hoa/dang_trinh_duyet.py).
// Lưu kênh YouTube (link YouTube Studio), đăng nhập một lần bằng cửa sổ riêng, xem các việc đăng đang chạy.
// Việc đăng theo lịch chọn nơi đăng ở trang Điều phối (việc "Đăng thành phẩm", tang.js); quy trình xử lý video không còn đăng.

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

// Dòng đăng nhập của một nền tảng (đầu mỗi nhóm): tên, huy hiệu trạng thái, nút đăng nhập nằm bên phải
function dangLoginRow(key, p) {
  const row = document.createElement("div");
  row.className = "wfa-row dang-login";
  const name = document.createElement("b");
  name.textContent = DANG_NAMES[key];
  const dn = p.dang_nhap;
  const waiting = dn.state === "waiting";
  const failed = dn.state === "failed";
  const badge = stateBadge(waiting ? "running" : failed ? "error" : p.dang_nhap_luc ? "done" : "none",
    waiting ? "Đang chờ đăng nhập" : failed ? "Đăng nhập lỗi" : p.dang_nhap_luc ? "Đã đăng nhập" : "Chưa đăng nhập");
  if (p.dang_nhap_luc) badge.title = `Đăng nhập lúc ${p.dang_nhap_luc.replace("T", " ")}`;
  const when = document.createElement("span");
  when.className = "hint dang-msg";
  const m = /^\d{4}-(\d{2})-(\d{2})[T ](\d{2}:\d{2})/.exec(p.dang_nhap_luc || "");
  when.textContent = waiting || failed ? dn.message : m ? `${m[2]}/${m[1]} ${m[3]}` : "";
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "btn secondary small dang-login-btn";
  const label = document.createElement("span");
  label.className = "btn-t";
  label.textContent = waiting ? "Huỷ" : p.dang_nhap_luc ? "Đăng nhập lại" : "Đăng nhập";
  btn.append(iconEl(waiting ? "ui-x" : p.dang_nhap_luc ? "ui-refresh" : "ui-link"), label);
  btn.addEventListener("click", async () => {
    try {
      await dangCall(`/api/dang/dang-nhap/${key}${waiting ? "/huy" : ""}`, "POST");
    } catch (e) { toast(e.message); }
    dangLoad();
  });
  row.append(name, badge, when, btn);
  return row;
}

// Dòng một nơi đăng: logo, tên và một dòng phụ (loại · link rút gọn, đầy đủ ở tooltip), hai nút biểu tượng ở bên phải
function dangDichRow(x) {
  const row = document.createElement("div");
  row.className = "wfa-row dang-dich";
  const label = document.createElement("span");
  label.className = "dang-label";
  const text = document.createElement("span");
  text.className = "dang-text";
  const nm = document.createElement("b");
  nm.className = "dang-ten";
  nm.textContent = x.ten;
  const loai = x.loai === "ca_nhan" ? "Tài khoản cá nhân" : x.loai === "page" ? "Page" : x.nen_tang === "tiktok" ? "Tài khoản" : "Kênh";
  const thang = x.loai === "ca_nhan" ? "" : x.url.replace(/^https?:\/\/(www\.)?/, "");
  const sub = document.createElement("span");
  sub.className = "hint dang-meta";
  sub.textContent = [loai, x.ten_kenh && x.ten_kenh !== x.ten ? x.ten_kenh : "", thang].filter(Boolean).join(" · ");
  sub.title = [x.ten_kenh && x.ten_kenh !== x.ten ? `Tên thật: ${x.ten_kenh}` : "", x.url].filter(Boolean).join("\n");
  text.append(nm, sub);
  label.append(dangLogo(x, 32), text);

  // Nút chỉ có biểu tượng (tên ở tooltip và aria-label), cùng kiểu với các nút phụ khác của trang
  const iconBtn = (icon, tip, extra) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `btn secondary small icon-btn ${extra || ""}`.trim();
    b.title = tip;
    b.setAttribute("aria-label", tip);
    b.appendChild(iconEl(icon));
    return b;
  };
  const info = iconBtn("ui-refresh", x.anh_luc ? "Làm mới tên và logo (mở trình duyệt đã đăng nhập, mất vài giây)" : "Lấy tên và logo (mở trình duyệt đã đăng nhập, mất vài giây)");
  info.addEventListener("click", async () => {
    info.disabled = true;
    info.setAttribute("aria-busy", "true");
    try { await dangCall(`/api/dang/dich/${x.id}/thong-tin`, "POST"); toast("✓ Đã lấy tên và logo"); } catch (e) { toast(e.message); }
    dangLoad();
  });
  const del = iconBtn("ui-trash", `Xoá nơi đăng "${x.ten}"`, "dang-xoa");
  del.addEventListener("click", async () => {
    if (!(await confirmDialog(`Xoá nơi đăng "${x.ten}"? Các quy trình đang chọn nơi này sẽ không đăng được nữa.`, { title: "Xoá nơi đăng", ok: "Xoá", danger: true }))) return;
    try { await dangCall(`/api/dang/dich/${x.id}`, "DELETE"); } catch (e) { toast(e.message); }
    dangLoad();
  });
  const act = document.createElement("span");
  act.className = "dang-act";
  act.append(info, del);
  row.append(label, act);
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
  const addLabel = document.createElement("span");
  addLabel.className = "btn-t";
  addLabel.textContent = "Thêm nơi đăng";
  add.append(iconEl("ui-plus"), addLabel);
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
