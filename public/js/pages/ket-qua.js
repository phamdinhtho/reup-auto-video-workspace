/* Trang Kết quả video (dùng chung cho mọi quy trình): bên trái danh sách video gốc đã/đang xử lý kèm tiến độ các bước và nhóm (Sẵn sàng / Thiếu bước / Lỗi /
   Đang xử lý / Đã đăng); bên phải chi tiết một video: từng công đoạn của quy trình chuẩn (xong / lỗi / cần làm lại / chưa làm / đang chạy) kèm thời điểm, lỗi, nút
   Xem kết quả và Làm lại từ bước này, rồi các thành phẩm và việc chúng có ĐƯỢC vào hàng chờ Studio không (cổng ở backend/tang/services/san_sang.py).
   Dữ liệu: GET /api/tang/ket-qua và /api/tang/ket-qua/{mã}. Xem kết quả bước dùng `viewStage` của Kho (pages/library/stages.js). Chữ từ server gán bằng textContent. */

const KQ_NHOM = [["tat_ca", "Tất cả"], ["san_sang", "Sẵn sàng"], ["thieu", "Thiếu bước"], ["chua_co_tp", "Chưa có thành phẩm"], ["loi", "Lỗi"], ["dang_xu_ly", "Đang xử lý"], ["da_dang", "Đã đăng"]];
const KQ_NHOM_BADGE = { san_sang: ["done", "Sẵn sàng"], da_dang: ["done", "Đã đăng"], dang_xu_ly: ["running", "Đang xử lý"], loi: ["error", "Lỗi"], thieu: ["paused", "Thiếu bước"], chua_co_tp: ["none", "Chưa có thành phẩm"] };
const KQ_BUOC_BADGE = { done: ["done", "Xong"], running: ["running", "Đang chạy"], failed: ["error", "Lỗi"], stale: ["paused", "Cần làm lại"], pending: ["none", "Chưa làm"] };
// Trạng thái bước → `data-state` của `.wf-steps li` (run = đang quay, stale = vàng, còn lại như Chạy thủ công)
const KQ_BUOC_STATE = { done: "done", running: "run", failed: "error", stale: "stale", pending: "pending" };
// Bước đã từng chạy nên có thời gian để so sánh (bước "Cần làm lại" giữ thời gian của lần chạy trước)
const KQ_BUOC_TINH_GIO = new Set(["done", "failed", "stale"]);
const kq = { ds: [], loc: "tat_ca", tim: "", chon: new URLSearchParams(location.search).get("id") || "", ct: null, timer: null, mo: new Map() };   // mo: "mã video:mã bước" → người dùng đã mở (true) hay đóng (false) khối chi tiết

const kqEl = (tag, cls, ...kids) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  for (const k of kids) if (k != null && k !== false) e.append(k);
  return e;
};

const kqGio = (iso) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
  return m ? `${m[4]}:${m[5]} ${m[3]}/${m[2]}` : "";
};

async function kqApi(url, method = "GET", body) {
  const res = await fetch(url, body === undefined ? { method } : { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Yêu cầu không thành công");
  return d;
}

// ---------------------------------------------------------------- danh sách
function kqRenderFilters() {
  const box = document.getElementById("kq-filters");
  box.textContent = "";
  const dem = Object.fromEntries(KQ_NHOM.map(([k]) => [k, 0]));
  for (const r of kq.ds) { dem.tat_ca++; dem[r.nhom]++; }
  for (const [k, ten] of KQ_NHOM) {
    const b = kqEl("button", "kq-pill", ten, kqEl("span", null, String(dem[k])));
    b.type = "button";
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", String(k === kq.loc));
    b.addEventListener("click", () => { kq.loc = k; kqRenderList(); kqRenderFilters(); });
    box.append(b);
  }
}

function kqRenderList() {
  const q = kq.tim.trim().toLowerCase();
  const ds = kq.ds.filter((r) => (kq.loc === "tat_ca" || r.nhom === kq.loc) && (!q || `${r.tieu_de} ${r.kenh} ${r.quy_trinh || ""}`.toLowerCase().includes(q)));
  const ul = document.getElementById("kq-list");
  const top = ul.scrollTop;                                         // danh sách tự làm mới 9 giây một lần: giữ chỗ đang xem
  ul.textContent = "";
  for (const r of ds) {
    const [st, chu] = KQ_NHOM_BADGE[r.nhom] || ["none", r.nhom];
    const bar = kqEl("span", "kq-mini", kqEl("i"));
    const rTong = r.nhom_tong ?? r.tong;                              // đếm theo NHÓM step như khung Tiến trình (một số step được gộp khi hiển thị)
    const rXong = r.nhom_xong ?? r.xong;
    bar.firstChild.style.width = rTong ? `${Math.round((rXong / rTong) * 100)}%` : "0%";
    bar.dataset.state = r.nhom;
    const a = kqEl("button", "kq-row", kqEl("b", null, r.tieu_de || "(Không có tiêu đề)"),
      kqEl("small", null, [r.nen_tang, r.quy_trinh || "chưa rõ quy trình"].filter(Boolean).join(" · ")),
      kqEl("span", "kq-row-f", bar, kqEl("span", "kq-num", `${rXong}/${rTong}`), stateBadge(st, chu)));
    a.type = "button";
    a.dataset.nhom = r.nhom;                                          // CSS vẽ thanh trạng thái bên trái hàng theo nhóm
    a.setAttribute("aria-current", String(r.ma === kq.chon));
    a.addEventListener("click", () => kqMo(r.ma));
    ul.append(kqEl("li", null, a));
  }
  ul.scrollTop = top;
  const trong = document.getElementById("kq-list-empty");
  trong.hidden = ds.length > 0;
  trong.textContent = ds.length ? "" : kq.ds.length ? "Không có video nào khớp." : "Chưa có video nào được xử lý.";
}

// ---------------------------------------------------------------- chi tiết
// Thời gian của một bước hoặc cả quy trình: dưới nửa giây hiện "<1s" để không ra "0s"
const kqGiay = (s) => (typeof s !== "number" ? "" : s < 0.5 ? "<1s" : fmtSecs(Math.round(s)));

// Lý do bước "Cần làm lại": server báo do tuỳ chọn của quy trình đã đổi sau lần chạy, hay do bước đứng trước cần làm lại
const kqLyDoCu = (b) => (b.stale_why === "buoc_truoc" && b.stale_by
  ? `Cần làm lại vì bước «${b.stale_by}» phía trước cần làm lại`
  : "Cần làm lại: tuỳ chọn của quy trình đã đổi sau lần chạy này");

// Thời gian LÀM VIỆC thật của bước: `work` (không tính lúc bước nằm chờ trong khi bước khác chạy, ví dụ dò chữ chạy sớm rồi đợi dựng xong mới đến ffmpeg).
// `seconds` là khoảng từ lúc bước con đầu bắt đầu tới lúc bước con cuối xong nên có thể gồm cả lúc chờ; bản ghi cũ chưa có `work` thì server đã tự suy.
const kqGiayLam = (b) => (typeof b.work === "number" ? b.work : b.seconds);
// Phần của bước thật sự nằm trên ĐƯỜNG GĂNG (làm rút ngắn thời gian thật khi tối ưu nó): thời gian làm việc trừ phần chạy chồng với bước khác (phần đó được che bởi
// bước kia). Dùng để chọn nhãn "Chậm nhất"; bản ghi cũ chưa có `overlap` thì coi như không chồng.
const kqTrenDuongGang = (b) => kqGiayLam(b) - (typeof b.overlap === "number" ? b.overlap : 0);

// Một bước trong khung Tiến trình, cùng kiểu thẻ với Tiến trình của Chạy thủ công (`.wf-steps li`: chấm trạng thái, tên, dòng phụ, thanh, thời gian).
// `ctx` = { tong: tổng giây LÀM VIỆC của các bước xong/lỗi, cham: mã bước làm việc lâu nhất }.
function kqBuoc(d, b, idx, ctx) {
  const li = kqEl("li");
  li.dataset.state = KQ_BUOC_STATE[b.state] || "pending";
  const main = kqEl("div");
  const ten = kqEl("b", null, idx ? `${idx}. ${b.label}` : b.label);          // bước độc lập không đánh số (không nằm trong chuỗi nối tiếp)
  if (ctx.cham === b.key) {
    li.classList.add("kq-slow");
    const nhan = kqEl("span", "kq-tag-slow", "Chậm nhất");
    nhan.title = "Bước chiếm nhiều thời gian nhất trên đường chạy thật (đã trừ phần chạy chồng với bước khác): tối ưu bước này rút ngắn được thời gian nhiều nhất.";
    ten.append(nhan);
  }
  // Đang chạy: dòng phụ là chữ tiến độ thật của tác vụ ("Tiếng Việt: đang dịch nháp 120/334 dòng; ...")
  const phu = b.state === "stale" ? kqLyDoCu(b) : b.state === "running" && b.tien_do ? b.tien_do
    : [KQ_BUOC_BADGE[b.state] ? KQ_BUOC_BADGE[b.state][1] : b.state, b.at ? kqGio(b.at) : "", b.manual ? "làm tay" : ""].filter(Boolean).join(" · ");
  const small = kqEl("small", null, phu);
  small.title = phu;
  main.append(ten, small);
  if (Array.isArray(b.can) && b.can.length) main.append(kqEl("small", "kq-can", `Cần: ${b.can.join(", ")}`));
  const giay = kqGiayLam(b);
  const conGio = typeof giay === "number";
  const thanh = (pct, nhan) => {
    const bar = kqEl("div", "wf-bar", kqEl("div"));
    bar.firstChild.style.width = `${Math.max(2, Math.min(100, pct))}%`;
    bar.setAttribute("role", "progressbar");
    bar.setAttribute("aria-valuemin", "0");
    bar.setAttribute("aria-valuemax", "100");
    bar.setAttribute("aria-valuenow", String(Math.round(pct)));
    bar.setAttribute("aria-label", nhan);
    return bar;
  };
  if (b.state === "running") {
    const pct = typeof b.phan_tram === "number" ? b.phan_tram : null;      // phần trăm của chính bước đang chạy; không có thì chỉ hiện thời gian
    if (pct != null) main.append(thanh(pct, `${b.label}: đang chạy ${Math.round(pct)}%`));
    main.append(kqEl("div", "wf-time hint", [conGio ? `Đã chạy ${kqGiay(giay)}` : "Đang chạy", pct != null ? `${Math.round(pct)}%` : ""].filter(Boolean).join(" · ")));
  } else if (conGio && KQ_BUOC_TINH_GIO.has(b.state)) {
    const pct = ctx.tong > 0 ? (giay / ctx.tong) * 100 : 0;
    // Phần làm việc trùng với bước khác (chạy song song) chỉ nói khi đáng kể: nó không kéo dài thời gian thật
    const chong = typeof b.overlap === "number" && b.overlap >= 5 ? ` · ${kqGiay(b.overlap)} chạy chồng với bước khác` : "";
    const gio = kqEl("div", "wf-time hint", `${b.state === "stale" ? "Lần chạy trước mất" : "Mất"} ${kqGiay(giay)} · ${Math.round(pct)}% tổng${chong}`);
    gio.title = "Thời gian làm việc của bước này (không tính lúc nó nằm chờ trong khi bước khác chạy). Phần trăm so với tổng thời gian làm việc của các bước.";
    main.append(thanh(pct, `${b.label}: ${Math.round(pct)}% tổng thời gian làm việc`), gio);
  }
  if (b.error) main.append(kqEl("div", "kq-err", b.error));
  const acts = kqEl("div", "kq-acts");
  // Step đã gộp: mỗi công đoạn thành viên có nút "Xem kết quả" riêng (kèm tên ngắn), "Làm lại" bắt đầu từ công đoạn đầu tiên có thể làm lại của nhóm
  const tv = Array.isArray(b.thanh_vien) && b.thanh_vien.length ? b.thanh_vien : [b];
  for (const m of tv) {
    if (m.state !== "done" && m.state !== "failed") continue;
    const xem = kqEl("button", "btn secondary small", tv.length > 1 ? `Xem: ${m.label.split(" (")[0]}` : "Xem kết quả");
    xem.type = "button";
    xem.addEventListener("click", () => viewStage({ id: d.ma }, m));
    acts.append(xem);
  }
  // Mỗi bước ĐỘC LẬP trong thẻ có nút "Làm lại" riêng (server tính `lam_lai`: bước không phụ thuộc bước nào khác của thẻ, ví dụ ảnh bìa không cần thành phẩm);
  // server cũ chưa có `lam_lai` thì một nút từ bước đầu như trước
  const dsLai = Array.isArray(b.lam_lai) ? b.lam_lai
    : [tv.find((m) => m.key !== "download")].filter(Boolean).map((m) => ({ key: m.key, label: m.label, keo_theo: true }));
  if (b.state !== "running") {
    for (const l of dsLai) {
      const ten = l.label.split(" (")[0];
      const chu = tv.length > 1 || dsLai.length > 1 ? (l.keo_theo ? `Làm lại từ «${ten}»` : `Làm lại «${ten}»`)
        : l.keo_theo === false ? "Làm lại bước này" : "Làm lại từ bước này";     // không kéo theo bước nào (bước độc lập, Lưu thành phẩm): không có "từ"
      const lai = kqEl("button", "btn secondary small", chu);
      lai.type = "button";
      lai.disabled = d.flow === "running";
      lai.title = d.flow === "running" ? "Video đang trong quy trình"
        : l.keo_theo ? "Xoá kết quả của bước này và các bước phụ thuộc nó để quy trình chạy lại" : "Chỉ làm lại bước này, các bước khác giữ nguyên";
      lai.addEventListener("click", () => kqLamLai(d, l));
      acts.append(lai);
    }
  }
  if (acts.childNodes.length) main.append(acts);
  const con = kqBuocCon(b, d.ma);
  if (con) main.append(con);
  li.append(kqEl("span", "wf-dot"), main);
  return li;
}

// Chi tiết của một bước, tối đa 3 cấp giống cây tiến trình của Chạy thủ công: bước (thẻ) → bước con (ngôn ngữ, dò chữ, dựng video...) → giai đoạn nhỏ
// (đang dịch nháp, đọc giọng, ghép vào mốc...), mỗi cấp kèm thời gian. Server lưu cùng bản ghi bước nên còn sau khi tác vụ lồng tiếng hết hạn; video đang chạy
// thì tới trực tiếp. Gập vào `<details>`: tự mở khi có bước đang chạy hoặc lỗi, và nhớ lựa chọn mở/đóng của người dùng qua các lần tự làm mới (`kq.mo`).
// Chữ từ server chỉ gán bằng textContent.
const KQ_BUOC_CON = { pending: "Chờ", running: "Đang chạy", done: "Xong", error: "Lỗi", skip: "Bỏ qua" };
const KQ_CHAM = { running: "run", done: "done", error: "error", pending: "pending", skip: "pending" };   // trạng thái → `data-state` của chấm trong cây

// Dòng giai đoạn nhỏ (cấp 3): chấm trạng thái, chữ, thời gian đã chạy giai đoạn đó
function kqGiaiDoan(p) {
  const row = kqEl("div", "wf-sub-phase");
  row.dataset.state = KQ_CHAM[p.status] || "pending";
  const t = kqEl("span", "wf-sub-t", p.text);
  if (typeof p.seconds === "number" && p.seconds >= 0.5) t.append(kqEl("span", "kq-gio", kqGiay(p.seconds)));
  row.append(kqEl("span", "wf-sub-dot"), t);
  return row;
}

// Bước con (cấp 2) kèm các giai đoạn nhỏ của nó (cấp 3)
function kqBuocConDong(s) {
  const nhom = kqEl("div", "wf-sub-lang");
  nhom.dataset.state = KQ_CHAM[s.status] || "pending";
  const meta = [KQ_BUOC_CON[s.status] || s.status, typeof s.percent === "number" ? `${s.percent}%` : "", kqGiay(s.seconds)].filter(Boolean).join(" · ");
  nhom.append(kqEl("div", "wf-sub-head", kqEl("span", "wf-sub-dot"), kqEl("b", null, s.name), kqEl("span", "kq-gio", meta)));
  const gd = Array.isArray(s.phases) ? s.phases : [];
  const trong = kqEl("div", "wf-subs wf-subs-in");
  for (const p of gd) trong.append(kqGiaiDoan(p));
  // Chữ chi tiết của bước mà không phải là một giai đoạn (ví dụ kết quả kiểm tra thành phẩm, "Dùng bản đã dựng trước đó"): hiện thành một dòng
  if (s.detail && !gd.some((p) => p.text === s.detail || s.detail.endsWith(p.text))) trong.append(kqGiaiDoan({ text: s.detail, status: s.status === "running" ? "running" : s.status }));
  if (trong.childNodes.length) nhom.append(trong);
  return nhom;
}

function kqBuocCon(b, ma) {
  const ds = Array.isArray(b.steps) ? b.steps : [];
  if (!ds.length) return null;
  const cay = kqEl("div", "wf-subs");
  for (const s of ds) cay.append(kqBuocConDong(s));
  const det = kqEl("details", "wfa-bsteps-wrap", kqEl("summary", null, `Chi tiết ${ds.length} bước`), cay);
  const khoa = `${ma}:${b.key}`;
  const mac_dinh = b.state === "running" || ds.some((s) => s.status === "error" || s.status === "running");
  const mo = kq.mo.has(khoa) ? kq.mo.get(khoa) : mac_dinh;
  if (mo) { det._tuDong = true; det.open = true; }              // mở bằng mã thì sự kiện toggle đầu tiên không tính là người dùng bấm
  det.addEventListener("toggle", () => {
    if (det._tuDong) { det._tuDong = false; return; }
    kq.mo.set(khoa, det.open);
  });
  return det;
}

async function kqLamLai(d, b) {
  // Riêng bước Lời gốc: xoá cả chữ đã đọc từ hình (bản thô lẫn bản đã hiệu đính) nên phải đọc lại từ đầu; các bước sau thì lời gốc được giữ lại
  const them = b.key === "transcript" ? " Cả lời gốc đã lưu (kể cả chữ đọc thô từ hình) cũng bị xoá nên sẽ phải lấy lại từ đầu, có thể mất cả chục phút; muốn giữ lời gốc thì làm lại từ bước Dịch." : "";
  const anhBia = b.key === "cover" || b.key === "newcover";
  const loi = b.keo_theo === false
    ? `Làm lại bước «${b.label}»? Chỉ kết quả của bước này bị bỏ, các bước khác giữ nguyên.` + (anhBia ? " Thành phẩm chưa đăng được làm lại ảnh bìa tại chỗ, không dựng lại video." : "")
    : `Làm lại từ bước «${b.label}»? Kết quả của bước này và các bước phụ thuộc nó sẽ bị xoá (bước không phụ thuộc như ảnh bìa được giữ); thành phẩm hiện có giữ nguyên cho tới khi quy trình chạy xong lần mới.${them}`;
  const ok = await confirmDialog(loi, { title: b.keo_theo === false ? "Làm lại bước này?" : "Làm lại từ bước này?", ok: "Làm lại", cancel: "Thôi" });
  if (!ok) return;
  try {
    const r = await kqApi(`/api/library/${encodeURIComponent(d.ma)}/stages/${encodeURIComponent(b.key)}/rerun`, "POST");
    toast(r.tai_cho ? "Đã bỏ kết quả cũ: lần chạy tới, quy trình làm lại bước này tại chỗ (không dựng lại video)"
      : "Đã đặt video về chưa xử lý: quy trình (chạy tay hoặc theo lịch) sẽ làm lại từ bước này");
    await kqTai(true);
  } catch (e) { toast(e.message); }
}

async function kqDuyet(tp, bat) {
  const ok = await confirmDialog(bat
    ? "Duyệt thủ công cho thành phẩm này vào hàng chờ Studio dù chưa đủ các bước? Hệ thống ghi lại dấu duyệt này. Chỉ nên dùng cho video cũ chưa có bản ghi các bước."
    : "Bỏ dấu duyệt thủ công? Thành phẩm sẽ phải đủ các bước mới vào được hàng chờ Studio.", { title: bat ? "Duyệt thủ công?" : "Bỏ duyệt thủ công?", ok: bat ? "Duyệt" : "Bỏ duyệt", cancel: "Thôi", danger: bat });
  if (!ok) return;
  try {
    await kqApi(`/api/tang/ket-qua/${encodeURIComponent(tp.id)}/duyet`, "PUT", { bat, ghi_chu: "Duyệt thủ công từ trang Kết quả video" });
    await kqTai(true);
  } catch (e) { toast(e.message); }
}

function kqThanhPham(d, tp) {
  const [st, chu] = tp.da_hoan_thanh ? ["done", "Đã đăng xong"] : tp.san_sang ? ["done", tp.duyet_tay ? "Vào được hàng chờ (duyệt tay)" : "Vào được hàng chờ Studio"] : ["error", "Chưa vào được hàng chờ"];
  const mo = kqEl("a", "btn secondary small", "Mở trong Kho");
  mo.href = `library.html?open=${encodeURIComponent(tp.id)}`;
  mo.target = "_blank";
  mo.rel = "noopener noreferrer";
  const reels = kqEl("a", "btn secondary small", "Đăng ở Reels");
  reels.href = "reels.html";
  const duyet = kqEl("button", "btn secondary small", tp.duyet_tay ? "Bỏ duyệt thủ công" : "Duyệt thủ công");
  duyet.type = "button";
  duyet.disabled = tp.mat_file;
  duyet.addEventListener("click", () => kqDuyet(tp, !tp.duyet_tay));
  // Lý do chưa vào được hàng chờ thường trùng với danh sách ở đầu trang: nhiều hơn 2 thì gập lại
  const dsLyDo = tp.san_sang || tp.da_hoan_thanh ? null : kqEl("ul", "kq-why", ...tp.ly_do.map((l) => kqEl("li", null, l)));
  const lyDo = dsLyDo && tp.ly_do.length > 2 ? giuMo(kqEl("details", "kq-why-wrap", kqEl("summary", null, `Vì sao chưa vào được hàng chờ (${tp.ly_do.length} lý do)`), dsLyDo), `${tp.id}:ly_do`) : dsLyDo;
  return kqEl("div", "kq-sp", kqEl("div", "kq-sp-h", kqEl("b", null, tp.tieu_de || "(Thành phẩm)"), stateBadge(st, chu)),
    tp.duyet_tay ? kqEl("small", "kq-muted", `Duyệt thủ công lúc ${kqGio(tp.duyet_tay.at)}${tp.duyet_tay.ghi_chu ? ` · ${tp.duyet_tay.ghi_chu}` : ""}`) : null, lyDo,
    kqEl("div", "kq-acts", mo, tp.san_sang && !tp.da_hoan_thanh ? reels : null, tp.da_hoan_thanh ? null : duyet));
}

function kqRenderDetail() {
  const box = document.getElementById("kq-detail");
  const d = kq.ct;
  box.textContent = "";
  if (!d) { box.append(kqEl("div", "kq-empty", "Chọn một video ở bên trái để xem các bước xử lý và kết quả của nó.")); return; }
  // Khung Tiến trình hiện các step đã GỘP (server: `nhom`, xem san_sang.gop_hien_thi); mỗi nhóm giữ `thanh_vien` là các công đoạn gốc. Server cũ không có `nhom` thì hiện từng công đoạn.
  const dung = Array.isArray(d.nhom) ? d.nhom : d.buoc.filter((b) => b.state !== "off" && b.key !== "publish");
  const khong = d.buoc.filter((b) => b.state === "off" || b.key === "publish");
  const sanSang = d.thanh_pham.filter((t) => t.san_sang && !t.da_hoan_thanh).length;
  const xongHet = d.biet_quy_trinh && !d.ly_do.length;
  const [kt, kchu] = sanSang ? ["done", `Đủ điều kiện: ${sanSang} thành phẩm vào được hàng chờ Studio`]
    : d.thanh_pham.length && d.thanh_pham.every((t) => t.da_hoan_thanh) ? ["done", "Đã đăng xong mọi thành phẩm"]
    : xongHet ? ["paused", "Đã xong các bước nhưng chưa có thành phẩm trong Kho"] : ["error", "Chưa đủ điều kiện vào hàng chờ Studio"];
  box.append(kqEl("div", "kq-head", kqEl("h2", null, d.tieu_de || "(Không có tiêu đề)"),
    kqEl("small", null, [d.nen_tang, d.kenh, d.quy_trinh ? `Quy trình «${d.quy_trinh}»` : "Chưa rõ quy trình", d.thoi_luong ? `${Math.round(d.thoi_luong)} giây` : ""].filter(Boolean).join(" · "))));
  const banner = kqEl("div", "kq-verdict", stateBadge(kt, kchu), kqEl("span", "kq-num", `${d.nhom_xong ?? d.xong}/${d.nhom_tong ?? d.tong} bước xong${(d.nhom_loi ?? d.loi) ? ` · ${d.nhom_loi ?? d.loi} lỗi` : ""}${(d.nhom_thieu ?? d.thieu) ? ` · ${d.nhom_thieu ?? d.thieu} chưa xong` : ""}`));
  banner.dataset.state = kt;
  box.append(banner);
  if (!sanSang && d.ly_do.length) {
    const ds = kqEl("ul", "kq-why", ...d.ly_do.map((l) => kqEl("li", null, l)));
    // Nhiều lý do (thường là một chuỗi "cần làm lại" kéo theo nhau) thì gập lại, chỉ hiện số lượng, khỏi chiếm chỗ của khung Tiến trình
    if (d.ly_do.length > 2) box.append(giuMo(kqEl("details", "kq-why-wrap", kqEl("summary", null, `Vì sao chưa đủ điều kiện (${d.ly_do.length} lý do)`), ds), `${d.ma}:ly_do`));
    else box.append(ds);
  }
  // Khung Tiến trình: cùng kiểu với Tiến trình của Chạy thủ công, thêm thời gian từng bước (thanh = phần trăm trên tổng) và tổng thời gian
  // Phần trăm và nhãn "Chậm nhất" theo thời gian LÀM VIỆC của từng bước (`kqGiayLam`), không theo khoảng từ lúc bước bắt đầu tới lúc xong (có thể gồm lúc chờ)
  const coGio = dung.filter((b) => KQ_BUOC_TINH_GIO.has(b.state) && typeof kqGiayLam(b) === "number");
  const ctx = { tong: coGio.reduce((a, b) => a + kqGiayLam(b), 0), cham: coGio.length > 1 ? coGio.reduce((m, b) => (kqTrenDuongGang(b) > kqTrenDuongGang(m) ? b : m)).key : null };
  const tongGio = kqEl("span", "kq-prog-sum", typeof d.tong_giay === "number" ? `Tổng thời gian: ${kqGiay(d.tong_giay)}` : "Chưa có số liệu thời gian");
  // Các bước cộng lại nhiều hơn thời gian thật khi có bước chạy chồng nhau (dò chữ chạy cùng lúc với đọc giọng): nói rõ để khỏi tưởng sai số
  if (typeof d.tong_giay === "number" && ctx.tong - d.tong_giay >= 60) tongGio.append(kqEl("small", null, ` · các bước cộng lại ${kqGiay(ctx.tong)} vì có bước chạy chồng nhau`));
  tongGio.title = "Cộng thời gian các bước đã chạy (kể cả bước đang chờ làm lại: là thời gian của lần chạy trước); phần chạy chồng nhau, ví dụ dò chữ cùng lúc với đọc giọng, chỉ tính một lần. Video xử lý trước ngày có tính năng này chỉ có tổng thời gian các bước con, nên có thể chênh một chút.";
  // Hai đoạn (16/11/2026, người dùng chọn hai cột cạnh nhau): trái là chuỗi bước NỐI TIẾP (bước sau cần bước trước, đánh số), phải là bước ĐỘC LẬP (server: `doan`)
  // chạy song song, làm lại không kéo theo bước khác. Màn hẹp xếp dọc. Hai danh sách là con trực tiếp của `.wf-prog` vì luật khung gắn theo id (`#kq-steps`, `#kq-steps-dl`).
  const noiTiep = dung.filter((b) => b.doan !== "doc_lap"), docLap = dung.filter((b) => b.doan === "doc_lap");
  const ol = kqEl("ol", "wf-steps", ...noiTiep.map((b, i) => kqBuoc(d, b, i + 1, ctx)));
  ol.id = "kq-steps";
  const prog = kqEl("section", "wf-prog kq-2doan", kqEl("div", "wf-prog-head", kqEl("h3", "wf-prog-t", "Tiến trình"), tongGio));
  if (docLap.length) {
    const olDl = kqEl("ol", "wf-steps", ...docLap.map((b) => kqBuoc(d, b, 0, ctx)));
    olDl.id = "kq-steps-dl";
    prog.classList.add("co-doc-lap");
    prog.append(kqEl("p", "kq-doan-t kq-doan-noi", kqEl("b", null, "Các bước nối tiếp nhau"), kqEl("small", null, "Bước sau cần bước trước; làm lại một bước kéo theo các bước sau nó")), ol,
      kqEl("p", "kq-doan-t kq-doan-dl", kqEl("b", null, "Các bước độc lập"), kqEl("small", null, "Chạy song song với chuỗi bên cạnh; làm lại không ảnh hưởng bước khác")), olDl);
  } else {
    prog.append(ol);
  }
  box.append(prog);
  if (khong.length) box.append(kqEl("p", "kq-muted", `Không dùng với quy trình này: ${khong.map((b) => b.label).join(", ")}.`));
  box.append(kqEl("h3", "kq-h3", `Thành phẩm (${d.thanh_pham.length})`));
  if (!d.thanh_pham.length) box.append(kqEl("div", "kq-empty", "Chưa có thành phẩm nào của video này trong Kho."));
  for (const tp of d.thanh_pham) box.append(kqThanhPham(d, tp));
}

async function kqMo(ma) {
  kq.chon = ma;
  history.replaceState(null, "", `ket-qua.html?id=${encodeURIComponent(ma)}`);
  kqRenderList();
  await kqTai(false);
}

// `tuDong`: lần tự làm mới theo nhịp (không phải người dùng vừa bấm): người dùng đang thao tác trong khung thì hoãn dựng lại (veKhiRanh, shared/core.js)
async function kqTai(lamMoiDs, tuDong = false) {
  if (kq.chon) {
    try { kq.ct = await kqApi(`/api/tang/ket-qua/${encodeURIComponent(kq.chon)}`); }
    catch (e) { kq.ct = null; if (!tuDong) toast(e.message); }
    if (kq.ct) kq.chon = kq.ct.ma;                         // mở từ mã thành phẩm thì chuyển sang mã video gốc
  } else kq.ct = null;
  if (tuDong) veKhiRanh(document.getElementById("kq-detail"), kqRenderDetail); else kqRenderDetail();
  if (lamMoiDs) await kqTaiDs(tuDong);
}

async function kqTaiDs(tuDong = false) {
  try { kq.ds = await kqApi("/api/tang/ket-qua"); } catch { kq.ds = []; }
  if (!tuDong) { kqRenderFilters(); kqRenderList(); return; }
  veKhiRanh(document.getElementById("kq-filters"), kqRenderFilters);
  veKhiRanh(document.getElementById("kq-list"), kqRenderList);
}

document.getElementById("kq-q").addEventListener("input", (e) => { kq.tim = e.target.value; kqRenderList(); });
(async () => {
  // Danh sách và video đang mở tải SONG SONG: chi tiết một video trả về nhanh hơn danh sách cả trăm video nhiều, đừng bắt nó chờ.
  // Dựng lại danh sách sau cùng vì mở từ mã thành phẩm thì `kqTai` đổi `kq.chon` sang mã video gốc (dòng đang chọn phải theo).
  await Promise.all([kqTaiDs(), kqTai(false)]);
  kqRenderList();
  // Video đang xử lý thì tự làm mới để thấy tiến độ thật: video đang mở cập nhật 3 giây một lần (danh sách bên trái chỉ 9 giây một lần cho nhẹ);
  // không có video nào đang chạy thì thôi
  let nhip = 0;
  setInterval(() => {
    if (document.hidden || kq.ban) return;                        // lần trước chưa xong (máy chủ chậm) thì chờ, không dồn yêu cầu
    const dangMo = kq.ct && kq.ct.flow === "running";
    if (!dangMo && !kq.ds.some((r) => r.nhom === "dang_xu_ly")) return;
    nhip++;
    if (!dangMo && nhip % 2) return;
    kq.ban = true;
    kqTai(dangMo ? nhip % 3 === 0 : true, true).finally(() => { kq.ban = false; });
  }, 3000);
})();
