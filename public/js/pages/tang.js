/* Trang Điều phối 3 tầng: dải ba tầng (số liệu thật từ Kho), việc lịch riêng của từng tầng (GET/POST/PUT/DELETE /api/tang). Chữ từ server luôn qua textContent. */

const TG = {
  tiers: [],            // /api/tang
  tier: "luu_tru",      // tầng đang xem
  edit: null,           // việc đang sửa (null = thêm mới)
  refs: { kenh: [], quy_trinh: [], noi_dang: [] },
};

const TG_KIND_LABEL = { quet_kenh: "Quét kênh đã bật", crawl_mot_kenh: "Lấy video một kênh", chay_quy_trinh: "Chạy quy trình", dang_thanh_pham: "Đăng thành phẩm", quet_noi_dung: "Quét tab Nội dung" };
const TG_PLATFORM = { facebook: "Facebook", youtube: "YouTube", tiktok: "TikTok" };
const TG_STATS = {
  luu_tru: [["video_goc", "Video gốc trong Kho"], ["chua_xu_ly", "Chưa xử lý"]],
  xu_ly: [["dang_xu_ly", "Đang xử lý"], ["da_xong", "Đã dựng xong"]],
  studio: [["cho_dang", "Thành phẩm chờ đăng"], ["hoan_thanh", "Hoàn thành"]],
};

function tgEl(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

async function tgApi(method, url, body) {
  const res = await fetch("/api/tang" + url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const d = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = d.detail;
    throw new Error(typeof detail === "string" ? detail : Array.isArray(detail) ? "Dữ liệu nhập chưa hợp lệ." : "Yêu cầu không thành công");
  }
  return d;
}

const tgTier = (id) => TG.tiers.find((t) => t.tang === id);
const tgNum = (n) => (n == null ? "–" : Number(n).toLocaleString("vi-VN"));

function tgTime(sec) {
  if (!sec) return "";
  const d = new Date(sec * 1000);
  const p = (n) => String(n).padStart(2, "0");
  const homNay = new Date().toDateString() === d.toDateString();
  return `${p(d.getHours())}:${p(d.getMinutes())}${homNay ? "" : ` ${p(d.getDate())}/${p(d.getMonth() + 1)}`}`;
}

function tgSchedText(v) {
  if (v.che_do === "hang_ngay") return `Hằng ngày lúc ${v.luc}`;
  const g = Number(v.moi_gio);
  return g < 1 ? `Mỗi ${Math.round(g * 60)} phút` : `Mỗi ${g % 1 ? g.toFixed(1).replace(".", ",") : g} giờ`;
}

function tgRunBadge(l) {
  if (!l) return tgEl("span", { class: "tg-muted" }, "Chưa chạy");
  const [state, text] = l.trang_thai === "loi" ? ["error", "Lỗi"] : l.trang_thai === "chay" ? ["running", "Đang chạy"] : ["done", "Xong"];
  return tgEl("span", { class: "tg-last" }, stateBadge(state, text), tgEl("span", { class: "tg-muted" }, tgTime(l.bat_dau)));
}

// ---------------------------------------------------------------- dải ba tầng
// Mỗi thẻ có bốn phần (đầu, vào/ra, số liệu, chân); CSS xếp chúng bằng subgrid nên phần cùng loại của ba thẻ luôn thẳng hàng.
function tgRenderFlow() {
  const box = document.getElementById("tg-flow");
  box.textContent = "";
  TG.tiers.forEach((t, i) => {
    const bat = t.viec.filter((v) => v.bat);
    const ke = bat.map((v) => v.lan_toi).filter(Boolean).sort((a, b) => a - b)[0];
    const stats = TG_STATS[t.tang].map(([k, nhan]) =>
      tgEl("div", { class: "tg-stat" }, tgEl("b", null, tgNum(t.thong_ke && t.thong_ke[k])), tgEl("span", null, nhan)));
    const card = tgEl("button", {
      class: "tg-tier", type: "button", dataset: { tier: t.tang }, "aria-pressed": String(t.tang === TG.tier),
      title: `Xem việc lịch của tầng ${t.ten}`,
      onclick: () => tgSelect(t.tang),
    },
      tgEl("div", { class: "tg-tier-head" },
        tgEl("span", { class: "tg-n", "aria-hidden": "true" }, String(t.stt)),
        tgEl("div", { class: "tg-tier-t" }, tgEl("b", null, t.ten), tgEl("span", null, t.tom_tat)),
        t.dang_chay ? tgEl("span", { class: "tg-live" }, tgEl("i"), "Đang chạy") : null),
      tgEl("dl", { class: "tg-io" },
        tgEl("div", null, tgEl("dt", null, "Vào"), tgEl("dd", null, t.vao)),
        tgEl("div", null, tgEl("dt", null, "Ra"), tgEl("dd", null, t.ra))),
      tgEl("div", { class: "tg-stats" }, stats),
      tgEl("div", { class: "tg-tier-foot" },
        tgEl("span", { class: "tg-on", dataset: { on: bat.length ? "1" : "0" } }, tgEl("i", { "aria-hidden": "true" }), `${bat.length}/${t.viec.length} việc đang bật`),
        tgEl("span", { class: "tg-next" }, iconEl("ui-clock"), ke ? `Kế tiếp ${tgTime(ke)}` : "Chưa hẹn giờ")));
    box.append(tgEl("li", { class: "tg-step" }, card));
    if (i < TG.tiers.length - 1) {
      box.append(tgEl("li", { class: "tg-link", "aria-hidden": "true" },
        tgEl("span", { class: "tg-link-c" }, iconEl("ui-chevron", "tg-link-ico")), tgEl("span", { class: "tg-link-t" }, "Qua Kho")));
    }
  });
}

// ---------------------------------------------------------------- danh sách việc của tầng đang xem
function tgRenderPanel() {
  const t = tgTier(TG.tier);
  const bat = t.viec.filter((v) => v.bat).length;
  document.getElementById("tg-eyebrow").textContent = `Tầng ${t.stt} · ${t.ten}`;
  document.getElementById("tg-title").textContent = "Việc lịch";
  document.getElementById("tg-sub").textContent = t.viec.length
    ? `${t.viec.length} việc, ${bat} đang bật. Bật hoặc tắt từng việc bằng công tắc; "Chạy" chạy ngay một lần.`
    : t.tom_tat + ".";

  const box = document.getElementById("tg-jobs");
  box.textContent = "";
  const empty = document.getElementById("tg-empty");
  empty.hidden = t.viec.length > 0;
  empty.textContent = "";
  if (!t.viec.length) {
    empty.append(tgEl("b", null, "Tầng này chưa có việc lịch"),
      tgEl("span", null, "Bấm \"Thêm việc\" để tạo. Việc mới luôn ở trạng thái tắt cho tới khi bạn bật."));
  }
  if (t.viec.length) {
    const th = (txt) => tgEl("span", { role: "columnheader" }, txt);
    box.append(tgEl("div", { class: "tg-row tg-row-h", role: "row" },
      th("Việc"), th("Lịch"), th("Kế tiếp"), th("Lần chạy cuối"), tgEl("span", { role: "columnheader" }, tgEl("span", { class: "tg-sr" }, "Thao tác"))));
  }
  for (const v of t.viec) box.append(tgJobRow(t, v));

  document.getElementById("tg-h-sub").textContent = `Tầng ${t.ten}`;
  const hist = document.getElementById("tg-history");
  hist.textContent = "";
  const ls = (TG.history || []).slice(0, 12);
  hist.style.setProperty("--tg-h-rows", String(Math.max(1, Math.ceil(ls.length / 2)))); // số hàng khi lịch sử chia hai cột (CSS)
  if (!ls.length) hist.append(tgEl("p", { class: "tg-h-empty" }, "Tầng này chưa có lần chạy nào."));
  for (const l of ls) {
    const [state, text] = l.trang_thai === "loi" ? ["error", "Lỗi"] : l.trang_thai === "chay" ? ["running", "Đang chạy"] : ["done", "Xong"];
    const msg = l.loi || tgBrief(l.ket_qua);
    hist.append(tgEl("div", { class: "tg-hrow", dataset: { state } },
      stateBadge(state, text),
      tgEl("div", { class: "tg-hmain" },
        tgEl("b", { title: l.ten }, l.ten),
        tgEl("span", { class: "tg-hmsg", title: msg || null }, `${l.kieu === "tay" ? "Chạy tay" : "Tự động"}${msg ? ` · ${msg}` : ""}`)),
      tgEl("time", { class: "tg-htime" }, tgTime(l.bat_dau))));
  }
}

function tgBrief(raw) {
  if (!raw) return "";
  try {
    const o = JSON.parse(raw);
    if (o && typeof o === "object") {
      if (o.status === "running") return "Đã bắt đầu, xem tiến độ ở trang của việc đó";
      if ("xep" in o) return `Đã xếp ${o.xep} video, bỏ qua ${o.bo_qua}${o.loi && o.loi.length ? `, lỗi ${o.loi.length}` : ""}`;
      if ("ke_hoach" in o) {
        const parts = [["ke_hoach", "kế hoạch"], ["viet_bai", "viết bài"], ["anh", "ảnh"], ["dang", "đăng bài"], ["trang_moi", "Page mới"]].filter(([k]) => o[k]).map(([k, t]) => `${t} ${o[k]}`);
        return parts.length ? `Đã xếp: ${parts.join(", ")}` : "Không có việc nào tới hạn";
      }
      return Object.entries(o).filter(([, x]) => typeof x !== "object").slice(0, 4).map(([k, x]) => `${k}: ${x}`).join(" · ");
    }
  } catch { /* không phải JSON */ }
  return String(raw).slice(0, 140);
}

function tgJobRow(t, v) {
  const sw = tgEl("input", { type: "checkbox", role: "switch", "aria-label": `Bật hoặc tắt «${v.ten}»` });
  sw.checked = v.bat;
  sw.addEventListener("change", async () => {
    if (sw.checked && v.loai === "dang_thanh_pham" && !(await confirmDialog(
      `Việc «${v.ten}» ĐĂNG CÔNG KHAI thành phẩm lên các nơi đăng đã chọn theo lịch. Bật lịch cho việc này?`,
      { title: "Bật đăng công khai theo lịch", ok: "Bật lịch", danger: true }))) { sw.checked = false; return; }
    try { await tgApi("PUT", `/${t.tang}/viec/${v.id}`, { bat: sw.checked }); toast(sw.checked ? "Đã bật lịch" : "Đã tắt lịch"); }
    catch (e) { toast(e.message); }
    await tgLoad();
  });
  const chay = tgEl("button", { class: "btn secondary small", type: "button", title: "Chạy ngay một lần", onclick: async (ev) => {
    ev.currentTarget.disabled = true;
    try { await tgApi("POST", `/${t.tang}/viec/${v.id}/chay`); toast("Đã bắt đầu chạy"); }
    catch (e) { toast(e.message); }
    setTimeout(tgLoad, 800);
  } }, iconEl("ui-play"), "Chạy");
  const sua = tgEl("button", { class: "btn secondary small icon-btn", type: "button", title: "Sửa", "aria-label": "Sửa", onclick: () => tgOpenDialog(v) }, iconEl("ui-edit"));
  const xoa = tgEl("button", { class: "btn secondary small icon-btn tg-del", type: "button", title: "Xoá", "aria-label": "Xoá", onclick: async () => {
    if (!(await confirmDialog(`Xoá việc «${v.ten}» và lịch sử chạy của nó?`, { title: "Xoá việc lịch", ok: "Xoá", danger: true }))) return;
    try { await tgApi("DELETE", `/${t.tang}/viec/${v.id}`); } catch (e) { toast(e.message); }
    await tgLoad();
  } }, iconEl("ui-trash"));
  const last = v.lan_cuoi;
  const kind = TG_KIND_LABEL[v.loai] || v.loai;
  return tgEl("div", { class: "tg-row", role: "row", dataset: { on: v.bat ? "1" : "0" } },
    tgEl("div", { class: "tg-job", role: "cell" },
      tgEl("label", { class: "tg-switch" }, sw, tgEl("i")),
      tgEl("div", null, tgEl("b", { title: v.ten }, v.ten), kind !== v.ten ? tgEl("span", { class: "tg-kind" }, kind) : null)),
    tgEl("span", { class: "tg-cell", role: "cell", "data-l": "Lịch" }, tgSchedText(v)),
    tgEl("span", { class: "tg-cell", role: "cell", "data-l": "Kế tiếp" }, v.bat && v.lan_toi ? tgTime(v.lan_toi) : tgEl("span", { class: "tg-muted" }, "Đang tắt")),
    tgEl("span", { class: "tg-cell", role: "cell", "data-l": "Lần chạy cuối" }, tgRunBadge(last), last && last.loi ? tgEl("span", { class: "tg-err", title: last.loi }, last.loi) : null),
    tgEl("div", { class: "tg-acts", role: "cell" }, chay, sua, xoa));
}

// ---------------------------------------------------------------- hộp thoại thêm / sửa
function tgParamsUI(loai, tham) {
  const box = document.getElementById("tg-f-tham-so");
  box.textContent = "";
  const sel = (id, label, items, val, empty) => {
    const s = tgEl("select", { id });
    if (!items.length) s.append(tgEl("option", { value: "" }, empty));
    for (const [v, t] of items) s.append(tgEl("option", { value: v }, t));
    if (val) s.value = val;
    return tgEl("label", { class: "e-field" }, label, s);
  };
  if (loai === "crawl_mot_kenh") {
    box.append(sel("tg-p-kenh", "Kênh", TG.refs.kenh.map((p) => [p.id, `${p.name || p.id} · ${p.platform}`]), tham.profile_id, "Chưa có kênh đã lưu"),
      tgEl("label", { class: "e-field" }, "Số video mỗi lần", tgEl("input", { id: "tg-p-limit", class: "text-input", type: "number", min: "1", max: "200", value: tham.limit || 20 })));
  } else if (loai === "chay_quy_trinh") {
    box.append(sel("tg-p-qt", "Quy trình", TG.refs.quy_trinh.map((w) => [w.id, w.name]), tham.workflow_id, "Chưa có quy trình"),
      tgEl("p", { class: "hint" }, "Quy trình chỉ xử lý video đã có trong Kho rồi lưu thành phẩm; lấy video về Kho là việc của tầng Lưu trữ, đăng là việc của tầng Studio."));
  } else if (loai === "dang_thanh_pham") {
    const chon = new Set(tham.dich_ids || []);
    box.append(tgEl("div", { class: "notice-warn tg-public", role: "note" }, "Việc này ĐĂNG CÔNG KHAI. Chỉ đăng lên các nơi bạn chọn dưới đây, mỗi lần tối đa số video bên dưới, và bỏ qua thành phẩm có lần đăng trước bị lỗi."),
      sel("tg-p-qt-loc", "Chỉ thành phẩm của quy trình", [["", "Mọi quy trình"], ...TG.refs.quy_trinh.map((w) => [w.name, w.name])], tham.quy_trinh || "", "Mọi quy trình"),
      tgEl("div", { class: "fgroup" }, tgEl("span", { class: "flabel" }, "Nơi đăng"),
        TG.refs.noi_dang.length ? TG.refs.noi_dang.map((d) => {
          const cb = tgEl("input", { type: "checkbox", value: d.id, class: "tg-p-dich" });
          cb.checked = chon.has(d.id);
          return tgEl("label", { class: "check tg-dich" }, cb, dangLogo(d, 26), tgEl("span", null, `${d.ten} · ${TG_PLATFORM[d.nen_tang] || d.nen_tang}`));
        }) : tgEl("p", { class: "hint" }, tgEl("span", null, "Chưa có nơi đăng. Thêm ở trang "), tgEl("a", { href: "noi-dang.html" }, "Nơi đăng"), ".")),
      tgEl("label", { class: "e-field" }, "Số video tối đa mỗi lần (1–10)", tgEl("input", { id: "tg-p-limit", class: "text-input", type: "number", min: "1", max: "10", value: tham.limit || 2 })),
      tgEl("label", { class: "check" }, tgEl("input", { id: "tg-p-ai", type: "checkbox", checked: !!tham.nhan_ai }), " Gắn nhãn nội dung do AI tạo"));
  }
}

function tgCollectParams(loai) {
  const v = (id) => (document.getElementById(id) || {}).value;
  if (loai === "crawl_mot_kenh") return { profile_id: v("tg-p-kenh"), limit: Number(v("tg-p-limit")) };
  if (loai === "chay_quy_trinh") return { workflow_id: v("tg-p-qt") };
  if (loai === "dang_thanh_pham") {
    return { dich_ids: [...document.querySelectorAll(".tg-p-dich:checked")].map((c) => c.value), limit: Number(v("tg-p-limit")), nhan_ai: document.getElementById("tg-p-ai").checked, quy_trinh: v("tg-p-qt-loc") || "" };
  }
  return {};
}

function tgSyncWhen() {
  const hn = document.querySelector('input[name="tg-che-do"]:checked').value === "hang_ngay";
  document.getElementById("tg-f-gio-l").hidden = hn;
  document.getElementById("tg-f-luc-l").hidden = !hn;
}

async function tgOpenDialog(v) {
  const t = tgTier(TG.tier);
  TG.edit = v || null;
  document.getElementById("tg-dlg-title").textContent = v ? "Sửa việc" : "Thêm việc";
  document.getElementById("tg-dlg-sub").textContent = `Tầng ${t.stt} · ${t.ten}`;
  const loai = document.getElementById("tg-f-loai");
  loai.textContent = "";
  for (const k of t.loai_viec) loai.append(tgEl("option", { value: k.loai }, TG_KIND_LABEL[k.loai] || k.loai));
  loai.disabled = !!v;
  loai.value = v ? v.loai : t.loai_viec[0].loai;
  document.getElementById("tg-f-ten").value = v ? v.ten : "";
  document.querySelector(`input[name="tg-che-do"][value="${v ? v.che_do : "khoang"}"]`).checked = true;
  document.getElementById("tg-f-gio").value = v ? v.moi_gio : 6;
  document.getElementById("tg-f-luc").value = v ? v.luc : "08:00";
  document.getElementById("tg-f-bat").checked = v ? v.bat : false;
  document.getElementById("tg-dlg-error").hidden = true;
  await tgLoadRefs();
  tgOnKind(v ? v.tham_so : {});
  tgSyncWhen();
  document.getElementById("tg-dlg").showModal();
}

function tgOnKind(tham) {
  const t = tgTier(TG.tier);
  const loai = document.getElementById("tg-f-loai").value;
  const k = t.loai_viec.find((x) => x.loai === loai);
  document.getElementById("tg-f-mota").textContent = k ? k.mo_ta : "";
  tgParamsUI(loai, tham || {});
}

async function tgLoadRefs() {
  const get = async (u, k) => { try { const r = await fetch(u); return r.ok ? (await r.json())[k] || [] : []; } catch { return []; } };
  [TG.refs.kenh, TG.refs.quy_trinh, TG.refs.noi_dang] = await Promise.all([get("/api/profiles", "profiles"), get("/api/workflows", "workflows"), get("/api/dang", "dich")]);
}

async function tgSave(ev) {
  ev.preventDefault();
  const t = tgTier(TG.tier);
  const err = document.getElementById("tg-dlg-error");
  const loai = document.getElementById("tg-f-loai").value;
  const body = {
    ten: document.getElementById("tg-f-ten").value.trim(),
    bat: document.getElementById("tg-f-bat").checked,
    che_do: document.querySelector('input[name="tg-che-do"]:checked').value,
    moi_gio: Number(document.getElementById("tg-f-gio").value) || 6,
    luc: document.getElementById("tg-f-luc").value || "08:00",
    tham_so: tgCollectParams(loai),
  };
  if (body.bat && loai === "dang_thanh_pham" && !(await confirmDialog(
    "Việc này ĐĂNG CÔNG KHAI thành phẩm theo lịch. Lưu và bật lịch ngay?",
    { title: "Bật đăng công khai theo lịch", ok: "Lưu và bật", danger: true }))) return;
  const btn = document.getElementById("tg-dlg-save");
  btn.disabled = true;
  try {
    if (TG.edit) await tgApi("PUT", `/${t.tang}/viec/${TG.edit.id}`, body);
    else await tgApi("POST", `/${t.tang}/viec`, { loai, ...body });
    document.getElementById("tg-dlg").close();
    toast("Đã lưu việc");
    await tgLoad();
  } catch (e) {
    err.textContent = e.message;
    err.hidden = false;
  } finally {
    btn.disabled = false;
  }
}

// ---------------------------------------------------------------- tải và khởi động
async function tgSelect(id) {
  TG.tier = id;
  history.replaceState(null, "", "#" + id);
  await tgLoad();
}

async function tgLoad() {
  const err = document.getElementById("tg-error");
  try {
    TG.tiers = await tgApi("GET", "");
    err.hidden = true;
  } catch (e) {
    err.textContent = `Không tải được dữ liệu các tầng: ${e.message}`;
    err.hidden = false;
    return;
  }
  try { TG.history = await tgApi("GET", `/${TG.tier}/lich-su?gioi_han=12`); } catch { TG.history = []; }
  tgRenderFlow();
  tgRenderPanel();
}

document.getElementById("tg-new").addEventListener("click", () => tgOpenDialog(null));
document.getElementById("tg-form").addEventListener("submit", tgSave);
document.getElementById("tg-f-loai").addEventListener("change", () => tgOnKind({}));
document.getElementById("tg-f-che-do").addEventListener("change", tgSyncWhen);
for (const id of ["tg-dlg-close", "tg-dlg-cancel"]) document.getElementById(id).addEventListener("click", () => document.getElementById("tg-dlg").close());

const _tgHash = (location.hash || "").slice(1);
if (["luu_tru", "xu_ly", "studio"].includes(_tgHash)) TG.tier = _tgHash;
tgLoad();
// Không làm mới khi đang mở bất kỳ hộp thoại nào (sửa việc, hộp xác nhận) để khỏi dựng lại bảng dưới tay người dùng.
setInterval(() => { if (!document.hidden && !document.querySelector("dialog[open]")) tgLoad(); }, 5000);
