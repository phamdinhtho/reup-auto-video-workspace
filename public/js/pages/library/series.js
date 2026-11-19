// Tab "Danh sách phát" của Kho: series nhiều phần (Phần 1, Phần 2...) gom theo kênh nguồn. Dữ liệu GET /api/series (đổi tên: PATCH, xoá: DELETE),
// xem backend/kho_video/services/chuoi_phan.py. Chữ từ server (tên video, tên kênh) chỉ gán bằng textContent.

const ser = { kenh: [], loaded: false, busy: false, editing: null, draft: "" };

function serEl(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

// Số phần còn thiếu giữa 1 và phần lớn nhất đã có (ví dụ có Phần 1, 3, 4 thì thiếu 2); chỉ để nhắc, không chặn gì.
function serThieu(phan) {
  const co = new Set(phan.map((p) => p.so_phan));
  const max = Math.max(0, ...co);
  const thieu = [];
  for (let n = 1; n < max && thieu.length < 8; n++) if (!co.has(n)) thieu.push(n);
  return thieu;
}

async function libSeriesLoad() {
  if (ser.busy) return;
  ser.busy = true;
  try {
    const res = await fetch("/api/series");
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không đọc được danh sách phát");
    ser.kenh = Array.isArray(d.kenh) ? d.kenh : [];
    ser.loaded = true;
  } catch (e) {
    ser.kenh = [];
    if (lib.srcView === "series") $("lib-series-list").replaceChildren(serEl("div", "error", e.message));
    ser.busy = false;
    return;
  }
  ser.busy = false;
  serRender();
}

function serRender() {
  const tong = ser.kenh.reduce((s, k) => s + k.series.length, 0);
  $("lib-count-series").textContent = String(tong);
  const goc = $("lib-series-list");
  if (!ser.kenh.length) {
    goc.replaceChildren(serEl("div", "ser-empty", "Chưa có series nào. Khi quy trình viết lại tên cho video có số phần trong tên gốc (Phần 1, Part 2, Tập 3, 第4集...), series sẽ hiện ở đây."));
    return;
  }
  goc.replaceChildren(...ser.kenh.map(serKenh));
}

function serKenh(k) {
  const box = serEl("details", "ser-kenh");
  box.open = true;
  const head = serEl("summary", "ser-kenh-h");
  head.append(serEl("span", "badge", k.nen_tang || "Nguồn"), serEl("b", "", k.ten_kenh || "(không rõ kênh)"),
    serEl("span", "hint", `${k.series.length} series`));
  box.append(head, ...k.series.map(serChuoi));
  return box;
}

function serChuoi(s) {
  const row = serEl("div", "ser-row");
  const main = serEl("div", "ser-main");
  if (ser.editing === s.id) {
    const inp = serEl("input", "text-input ser-input");
    inp.type = "text";
    inp.maxLength = 100;
    inp.value = ser.draft;
    inp.setAttribute("aria-label", "Tên series");
    inp.autocomplete = "off";
    inp.addEventListener("input", () => { ser.draft = inp.value; });
    inp.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") serRename(s);
      else if (ev.key === "Escape") { ser.editing = null; serRender(); }
    });
    const luu = serEl("button", "btn small", "Lưu");
    luu.type = "button";
    luu.addEventListener("click", () => serRename(s));
    const huy = serEl("button", "btn secondary small", "Huỷ");
    huy.type = "button";
    huy.addEventListener("click", () => { ser.editing = null; serRender(); });
    const edit = serEl("div", "ser-edit");
    edit.append(inp, luu, huy);
    main.append(edit);
    setTimeout(() => inp.focus(), 0);
  } else {
    main.append(serEl("b", "ser-ten", s.ten));
  }
  if (s.ten_goc) main.append(serEl("small", "hint", s.ten_goc.startsWith("chia:") ? "Các phần của một video dài đã chia tự động" : `Tên gốc: ${s.ten_goc}`));

  const chips = serEl("div", "ser-parts");
  for (const p of s.phan) {
    const tip = p.ten_moi || p.ten_goc || "";
    if (p.con_trong_kho) {
      const a = serEl("button", "ser-part", `Phần ${p.so_phan}`);
      a.type = "button";
      a.title = tip;
      a.addEventListener("click", async () => {
        const it = await libGetItem(p.muc_id);         // danh sách phát không tải lưới video: hỏi theo mã
        if (it) openPlayer(it);
        else toast("Không tìm thấy video này trong Kho.");
      });
      chips.append(a);
    } else {
      const g = serEl("span", "ser-part is-gone", `Phần ${p.so_phan}`);
      g.title = "Video này đã bị xoá khỏi Kho";
      chips.append(g);
    }
  }
  const thieu = serThieu(s.phan);
  if (thieu.length) chips.append(serEl("small", "hint ser-thieu", `Chưa có: Phần ${thieu.join(", ")}`));
  main.append(chips);

  const acts = serEl("div", "ser-acts");
  const sua = serEl("button", "btn secondary small", "Đổi tên");
  sua.type = "button";
  sua.title = "Đổi tên series: các phần viết SAU dùng tên mới, tên của các phần đã viết giữ nguyên";
  sua.addEventListener("click", () => { ser.editing = s.id; ser.draft = s.ten; serRender(); });
  const xoa = serEl("button", "btn secondary small", "Xoá series");
  xoa.type = "button";
  xoa.title = "Xoá danh sách phần của series này (không xoá video trong Kho)";
  xoa.addEventListener("click", () => serDelete(s));
  acts.append(sua, xoa);
  row.append(main, acts);
  return row;
}

async function serRename(s) {
  const ten = ser.draft.trim();
  if (!ten) return toast("Tên series không được để trống.");
  try {
    const res = await fetch(`/api/series/${encodeURIComponent(s.id)}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ten }) });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không đổi được tên");
    toast("✓ Đã đổi tên series. Các phần viết sau sẽ dùng tên mới.");
    ser.editing = null;
  } catch (e) {
    toast(e.message);
    return;
  }
  await libSeriesLoad();
}

async function serDelete(s) {
  const ok = await confirmDialog(
    `Xoá series "${s.ten}" (${s.phan.length} phần)?\n`
    + "SẼ XOÁ: danh sách phần và tên series này trong AutoReup.\n"
    + "GIỮ NGUYÊN: các video trong Kho và tên mới đã ghi cho từng video.\n"
    + "Phần kế tiếp của truyện này sẽ mở một series mới.",
    { title: "Xoá series?", ok: "Xoá series", danger: true });
  if (!ok) return;
  try {
    const res = await fetch(`/api/series/${encodeURIComponent(s.id)}`, { method: "DELETE" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không xoá được series");
    toast("✓ Đã xoá series");
  } catch (e) {
    toast(e.message);
    return;
  }
  await libSeriesLoad();
}

// Quét Kho: server duyệt video gốc có số phần trong tên gốc và đã được viết lại tên rồi ghi vào series (POST /api/series/quet).
async function serQuet() {
  const nut = $("lib-series-scan"), ghiChu = $("lib-series-scan-note");
  nut.disabled = true;
  ghiChu.textContent = "Đang quét Kho...";
  try {
    const res = await fetch("/api/series/quet", { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không quét được Kho");
    const cho = d.chua_viet_ten ? `; ${d.chua_viet_ten} video có số phần nhưng chưa viết lại tên (quy trình chạy tới sẽ tự ghi)` : "";
    ghiChu.textContent = `Đã quét ${d.quet} mục: ${d.co_so_phan} video có số phần, ghi ${d.da_ghi} video (${d.series_moi} series mới, ${d.phan_moi} phần mới)${cho}${d.loi ? `; ${d.loi} video lỗi` : ""}.`;
    toast(`✓ Quét xong: thêm ${d.phan_moi} phần, ${d.series_moi} series mới`);
  } catch (e) {
    ghiChu.textContent = "";
    toast(e.message);
  }
  nut.disabled = false;
  await libSeriesLoad();
}
$("lib-series-scan").addEventListener("click", serQuet);

libSeriesLoad();      // lấy số series để hiện trên tab ngay khi mở trang
