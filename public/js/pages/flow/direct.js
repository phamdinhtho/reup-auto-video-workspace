// Tab Quy trình 3: reup nguyên bản từ một kênh YouTube (không dịch, không lồng tiếng, không dựng lại video; chỉ tên và mô tả có thể được viết lại).
// Form chỉ chụp lựa chọn rồi lưu thành MỘT quy trình theo lịch kiểu giữ video gốc (`mode: "original"`, backend/services/tu_dong_hoa/quy_trinh.py)
// và chạy ngay bằng POST /api/workflows/{id}/run; server làm hết (lấy video mới, bỏ video đã xử lý, viết lại tên/mô tả, ghép hình/tiếng, lưu thành
// phẩm, xếp hàng đăng). Ở đây chỉ hiện tiến độ, cùng kiểu khung "Tiến trình" của quy trình 1: mỗi bước là một ô, chi tiết từng video hoặc từng nơi
// đăng nằm trong ô. Dữ liệu lấy từ GET /api/activity (lần chạy) và GET /api/dang (việc đăng). Nơi đăng KHÔNG được nhớ qua các lần mở trang và luôn
// hỏi xác nhận trước khi chạy: đăng công khai khó thu hồi.
const wd = { busy: false, wfId: null, profiles: [], dich: [], nenTang: {}, chosen: [], rewrite: true, cover: true, coverAi: false, limit: 0 };
const WD_PREFIX = "Reup trực tiếp · ";                 // tên quy trình = tiền tố + tên kênh: mỗi kênh một quy trình, chạy lại thì cập nhật chứ không tạo thêm
const WD_INPUTS_KEY = "clipnest-direct-inputs";
const WD_POLL_MS = 2000;
const WD_DANG_MAX_MS = 2 * 60 * 60 * 1000;             // việc đăng chạy nền, mỗi lần một video và vài phút mỗi nơi: quá hạn này thì thôi theo dõi (việc vẫn chạy)
const WD_STEPS = 7;                                    // lấy video, chọn video, viết lại tên/mô tả, lưu thành phẩm, lấy ảnh bìa gốc, làm mới ảnh bìa, đăng
const WD_FINAL = ["error", "cancelled", "skipped"];    // trạng thái cuối của video mà không đi tiếp được tới bước sau
const wdProgress = createProgress($("wd-pbar"));

const wdSleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function wdFetch(url, method = "GET", body) {
  const res = await fetch(url, body === undefined ? { method } : { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await jsonOrEmpty(res);
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không thực hiện được yêu cầu");
  return d;
}

function wdStep(i, state, text, pct = null) {
  const li = $("wd-steps").children[i];
  li.dataset.state = state;
  li.querySelector("small").textContent = text || "";
  stepBar(li, state, pct);
}

// Khung chi tiết nằm ngay dưới dòng mô tả của ô bước i (các dòng dùng chung kiểu `.sw-check` với bước kiểm tra link của quy trình 2)
function wdBox(i) {
  const li = $("wd-steps").children[i];
  let box = li.querySelector(".sw-checks");
  if (!box) {
    box = document.createElement("div");
    box.className = "sw-checks";
    li.querySelector("small").after(box);
  }
  return box;
}

// Điền các dòng chi tiết của bước i: { state: done | error | run | pending, who, src, msg, imgs?: [{ src, label }] } (imgs: ảnh nhỏ xếp dưới dòng)
function wdRows(i, rows) {
  const box = wdBox(i);
  box.textContent = "";
  for (const r of rows) {
    const row = document.createElement("div");
    row.className = "sw-check";
    row.dataset.state = r.state;
    const mark = document.createElement("span");
    mark.className = "sw-check-mark";
    mark.textContent = r.state === "done" ? "✓" : r.state === "error" ? "✗" : r.state === "run" ? "…" : "·";
    const who = document.createElement("span");
    who.className = "sw-check-role";
    who.textContent = r.who;
    const src = document.createElement("span");
    src.className = "sw-check-src";
    src.textContent = r.src || "";
    const msg = document.createElement("span");
    msg.className = "sw-check-msg";
    msg.textContent = r.msg || "";
    row.append(mark, who, src, msg);
    if (r.imgs && r.imgs.length) {
      const pics = document.createElement("div");
      pics.className = "wd-pics";
      for (const p of r.imgs) {
        const fig = document.createElement("figure");
        const img = document.createElement("img");
        img.src = p.src;
        img.alt = p.label;
        img.loading = "lazy";
        img.referrerPolicy = "no-referrer";
        const cap = document.createElement("figcaption");
        cap.textContent = p.label;
        fig.append(img, cap);
        pics.appendChild(fig);
      }
      row.appendChild(pics);
    }
    box.appendChild(row);
  }
}

function wdSetError(msg) {
  $("wd-error").textContent = msg;
  $("wd-error").style.display = msg ? "block" : "none";
}

/* ----- Nhớ kênh, số video và các lựa chọn viết lại tên/mô tả, ảnh bìa lần trước (nơi đăng thì không nhớ) ----- */
function wdSaveInputs() {
  try { localStorage.setItem(WD_INPUTS_KEY, JSON.stringify({ channel: $("wd-channel").value, limit: $("wd-limit").value, meta: $("wd-meta").checked, cover: $("wd-cover").checked, coverAi: $("wd-cover-ai").checked })); } catch { /* không có localStorage thì thôi */ }
}
function wdReadInputs() {
  try { return JSON.parse(localStorage.getItem(WD_INPUTS_KEY) || "null") || {}; } catch { return {}; }
}
{
  const saved = wdReadInputs();
  const limit = Number(saved.limit);
  if (Number.isInteger(limit) && limit >= 1 && limit <= 50) $("wd-limit").value = String(limit);
  if (typeof saved.meta === "boolean") $("wd-meta").checked = saved.meta;
  if (typeof saved.cover === "boolean") $("wd-cover").checked = saved.cover;
  if (typeof saved.coverAi === "boolean") $("wd-cover-ai").checked = saved.coverAi;
}

// Công tắc AI chỉ có nghĩa khi tạo ảnh bìa mới; dòng dưới nó cho biết Gemini (trang AI dịch) đã sẵn sàng chưa. Gemini chưa sẵn sàng vẫn bật được:
// server dùng ảnh làm tại máy và ghi chú ở ô "Tạo ảnh bìa mới", nên ảnh bìa mới luôn có
const wdGemini = { enabled: false, loggedIn: false, known: false };
function wdSyncCover() {
  const ai = $("wd-cover-ai");
  ai.disabled = !$("wd-cover").checked;
  $("wd-cover-ai-note").textContent = !ai.checked || ai.disabled ? ""
    : !wdGemini.known ? "Không hỏi được trạng thái Gemini."
    : wdGemini.enabled ? "Gemini đã sẵn sàng."
    : wdGemini.loggedIn ? "Gemini chưa bật: bật ở trang AI dịch, không thì ảnh sẽ làm tại máy."
    : "Chưa đăng nhập Gemini: đăng nhập và bật ở trang AI dịch, không thì ảnh sẽ làm tại máy.";
}
async function wdLoadGemini() {
  try {
    const g = await wdFetch("/api/thumbnail/gemini");
    Object.assign(wdGemini, { enabled: !!g.enabled, loggedIn: !!g.logged_in_at, known: true });
  } catch { wdGemini.known = false; }
  wdSyncCover();
}

/* ----- Kênh YouTube đã lưu ----- */
const wdIsYoutube = (p) => String((p && p.platform) || "").toLowerCase() === "youtube";

async function wdLoadChannels(select) {
  const sel = $("wd-channel");
  const want = select || sel.value || wdReadInputs().channel || "";
  let list = [];
  try { list = (await wdFetch("/api/profiles")).profiles.filter(wdIsYoutube); } catch { /* không hỏi được thì chỉ còn ô dán link */ }
  wd.profiles = list;
  sel.textContent = "";
  const none = document.createElement("option");
  none.value = "";
  none.textContent = list.length ? "Chọn kênh YouTube đã lưu" : "Chưa lưu kênh YouTube nào: dán link kênh ở ô bên dưới";
  sel.appendChild(none);
  for (const p of list) {
    const o = document.createElement("option");
    o.value = p.id;
    o.textContent = p.name_vi || p.name || p.url;
    sel.appendChild(o);
  }
  sel.value = list.some((p) => p.id === want) ? want : "";
}

// Kênh dùng cho lần chạy: kênh đã chọn, hoặc link vừa dán (kiểm tra, rồi lưu vào Kênh đã lưu nếu chưa có)
async function wdChannel() {
  const link = $("wd-url").value.trim();
  if (!link) {
    const p = wd.profiles.find((x) => x.id === $("wd-channel").value);
    if (!p) throw new Error("Hãy chọn một kênh YouTube đã lưu hoặc dán link kênh.");
    return p;
  }
  const found = await wdFetch("/api/profiles/resolve", "POST", { url: link });
  if (!wdIsYoutube(found)) throw new Error("Quy trình này chỉ lấy video từ kênh YouTube.");
  if (found.kind !== "channel") throw new Error("Đây là link video. Hãy dán link kênh YouTube (dạng youtube.com/@tênkênh).");
  const p = found.saved || await wdFetch("/api/profiles", "POST", { url: found.url });
  $("wd-url").value = "";
  await wdLoadChannels(p.id);
  return p;
}

/* ----- Nơi đăng (cùng danh sách với mục "Chỉnh sửa và đăng" của quy trình 1) ----- */
const wdChosen = () => [...$("wd-dang-list").querySelectorAll("input:checked")].map((i) => i.value);
const wdLabel = (d) => `${d.ten} (${WF_POST_NAMES[d.nen_tang] || d.nen_tang})`;

// Ghi chú ở thanh chạy: sẽ lấy bao nhiêu video và đăng mấy nơi
function wdSyncBar() {
  const k = wdChosen().length;
  const limit = Number($("wd-limit").value) || 0;
  $("wd-bar-note").textContent = !k ? "Chọn ít nhất một nơi đăng để chạy."
    : `Lấy tối đa ${limit} video mới nhất rồi đăng nguyên bản lên ${k} nơi${$("wd-meta").checked ? ", tên và mô tả được viết lại" : ""}${$("wd-cover").checked ? `, ảnh bìa mới${$("wd-cover-ai").checked ? " (AI làm mới)" : ""}` : ""}.`;
}

function wdRenderDang(d) {
  const box = $("wd-dang-list");
  const keep = new Set(wdChosen());
  box.textContent = "";
  wd.dich = (d && d.dich) || [];
  wd.nenTang = (d && d.nen_tang) || {};
  for (const x of wd.dich) {
    const logged = !!(wd.nenTang[x.nen_tang] || {}).dang_nhap_luc;
    const label = document.createElement("label");
    label.className = "check";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.value = x.id;
    input.disabled = !logged;
    input.checked = logged && keep.has(x.id);
    input.autocomplete = "off";
    // Mỗi nền tảng chỉ một nơi đăng cho mỗi video (server từ chối nếu chọn hai): chọn nơi này thì bỏ chọn nơi khác cùng nền tảng
    input.addEventListener("change", () => {
      if (input.checked) for (const y of box.querySelectorAll("input")) if (y !== input && wd.dich.find((z) => z.id === y.value).nen_tang === x.nen_tang) y.checked = false;
    });
    const t = document.createElement("span");
    t.textContent = `${wdLabel(x)}${logged ? "" : " · chưa đăng nhập"}`;
    label.append(input, t);
    box.appendChild(label);
  }
  const missing = [...new Set(wd.dich.filter((x) => !(wd.nenTang[x.nen_tang] || {}).dang_nhap_luc).map((x) => WF_POST_NAMES[x.nen_tang]))];
  $("wd-dang-note").textContent = !d ? "Không hỏi được danh sách nơi đăng."
    : !wd.dich.length ? "Chưa lưu nơi đăng nào: vào trang Lịch, mục \"Nơi đăng\" để lưu kênh và đăng nhập."
    : missing.length ? `Chưa đăng nhập ${missing.join(", ")}: đăng nhập ở trang Lịch, mục "Nơi đăng". Video được đăng CÔNG KHAI ngay sau khi tải về, mỗi lần một video.`
    : "Video được đăng CÔNG KHAI ngay sau khi tải về (việc đăng chạy nền, mỗi lần một video). Sẽ hỏi xác nhận trước khi chạy.";
  wdSyncBar();
}

async function wdLoadDang() {
  try { wdRenderDang(await wdFetch("/api/dang")); } catch { wdRenderDang(null); }
}

const wdRefresh = () => Promise.all([wdLoadChannels(), wdLoadDang(), wdLoadGemini()]);

/* ----- Lưu thành quy trình giữ video gốc rồi chạy ----- */
// Quy trình cùng tên thì cập nhật (nơi đăng, số video, viết lại tên/mô tả), chưa có thì tạo; trả mã quy trình. Tắt hết phần xử lý video (chỉnh sửa tự
// động, Studio, ảnh bìa) một cách tường minh: cập nhật quy trình cũ mà thiếu các khoá này thì server giữ bản cũ (nếu người dùng đã thêm ở tab Lịch).
async function wdEnsureWorkflow(profile, limit, dich, nhanAi, rewrite, cover, coverAi) {
  const name = (WD_PREFIX + (profile.name || "YouTube")).slice(0, 60);
  // `new_cover` tạo ảnh bìa mới cạnh thành phẩm (`cover_ai`: Gemini làm mới ảnh bìa gốc cho khác ảnh gốc); `dang.anh_bia` bảo bộ đăng đặt ảnh đó làm ảnh bìa (YouTube, TikTok, Facebook Page tự đặt được)
  const options = { mode: "original", langs: ["vi"], save_product: true, auto_edit: null, studio: null, thumb_vi: false, rewrite_meta: rewrite, new_cover: cover,
                    cover_ai: cover && coverAi, dang: { dich, nhan_ai: nhanAi, anh_bia: cover } };
  const body = { options, sources: [], limit, crawl: { profiles: [profile.id], limit } };
  const cur = (await wdFetch("/api/workflows")).workflows.find((w) => w.name === name);
  if (cur) {
    await wdFetch(`/api/workflows/${encodeURIComponent(cur.id)}`, "PUT", body);
    return { id: cur.id, name };
  }
  const d = await wdFetch("/api/workflows", "POST", { name, ...body });
  return { id: d.workflows.find((w) => w.name === name).id, name };
}

/* ----- Tiến trình: mỗi bước một ô, chi tiết trong ô ----- */
const wdTitle = (st) => st.title || st.id;
const wdWho = (i) => `Video ${i + 1}`;

// Bước 3 (lưu video gốc): trạng thái của từng video. Có `product_id` là thành phẩm đã nằm trong Kho (các bước sau như ảnh bìa, đăng mới chạy tiếp)
function wdSaveRow(st, i) {
  const base = { who: wdWho(i), src: wdTitle(st) };
  if (st.status === "done") return { ...base, state: "done", msg: "Đã lưu thành phẩm" };
  if (st.status === "error") return { ...base, state: "error", msg: st.error || "Lỗi" };
  if (st.status === "cancelled") return { ...base, state: "error", msg: "Đã huỷ" };
  if (st.status === "skipped") return { ...base, state: "done", msg: st.stage || "Bỏ qua: video này đã được xử lý ở nơi khác" };
  if (st.product_id) return { ...base, state: "done", msg: "Đã lưu thành phẩm" };
  if (st.status === "running" || st.status === "preparing") return st.meta === "running" ? { ...base, state: "pending", msg: "Chờ viết lại tên và mô tả" } : { ...base, state: "run", msg: st.stage || "Đang lưu video gốc..." };
  return { ...base, state: "pending", msg: "Chờ tới lượt" };
}

// Bước 4 (lấy ảnh bìa gốc của video gốc): server ghi `cover_goc` (done | skip) và `cover_goc_note` (lý do không dùng được) khi bật ảnh bìa mới. Ảnh bìa gốc là nền để
// AI làm mới; không dùng được (video chưa có ảnh bìa, ảnh ngang của video dọc) thì AI làm từ khung hình của video
function wdCoverGocRow(st, i) {
  const base = { who: wdWho(i), src: wdTitle(st) };
  if (st.cover_goc === "done") return { ...base, state: "done", msg: "Đã lấy ảnh bìa gốc của video gốc", imgs: [{ src: `/api/library/${encodeURIComponent(st.id)}/thumb`, label: "Ảnh bìa gốc" }] };
  if (st.cover_goc === "skip") return { ...base, state: "done", msg: `Không dùng được ảnh bìa gốc (${st.cover_goc_note || "không rõ lý do"}): làm từ khung hình của video` };
  return { ...base, state: "pending", msg: WD_FINAL.includes(st.status) ? "Bỏ qua" : "Chờ lưu xong thành phẩm" };
}

// Bước 5 (làm mới ảnh bìa): server ghi `cover` (running | done | error), `cover_info`, `cover_error`. Xong thì hiện ảnh bìa cũ cạnh ảnh mới để thấy rõ khác nhau
function wdCoverRow(st, i) {
  const base = { who: wdWho(i), src: wdTitle(st) };
  if (st.cover === "done") {
    return { ...base, state: "done", msg: `Ảnh mới: ${st.cover_info}${st.cover_note ? ` · ${st.cover_note}` : ""}`,
             imgs: [{ src: `/api/library/${encodeURIComponent(st.id)}/thumb`, label: "Ảnh bìa gốc" },
                    { src: `/api/library/${encodeURIComponent(st.product_id)}/thumb?lang=vi`, label: "Ảnh bìa mới" }] };
  }
  if (st.cover === "error") return { ...base, state: "error", msg: `${st.cover_error || "Không tạo được ảnh bìa mới"}. Bài dùng ảnh bìa mặc định của nền tảng.` };
  if (st.cover === "running") return { ...base, state: "run", msg: "Đang tạo ảnh bìa mới..." };
  return { ...base, state: "pending", msg: WD_FINAL.includes(st.status) ? "Bỏ qua" : "Chờ lưu xong thành phẩm" };
}

// Bước 2 (viết lại tên và mô tả): server ghi `meta` (running | done | same | error) và `meta_title` vào từng video
function wdMetaRow(st, i) {
  const base = { who: wdWho(i), src: wdTitle(st) };
  if (st.meta === "done") return { ...base, state: "done", msg: `Tên mới: «${st.meta_title}»` };
  if (st.meta === "same") return { ...base, state: "done", msg: "Giữ nguyên: AI chưa bật hoặc tên và mô tả đã là tiếng Việt" };
  if (st.meta === "error") return { ...base, state: "error", msg: `${st.meta_error || "Không viết lại được"}. Giữ tên và mô tả gốc.` };
  if (st.meta === "running") return { ...base, state: "run", msg: "Đang viết lại..." };
  return { ...base, state: "pending", msg: WD_FINAL.includes(st.status) ? "Bỏ qua" : "Chờ tới lượt" };
}

// Bước 5 (đăng): mỗi video một dòng cho từng nơi đăng đã chọn, lấy từ việc đăng mới nhất của nền tảng đó. `open` = còn đang chờ hoặc đang chạy
function wdPostRows(st, i, viec) {
  const base = { who: wdWho(i), dest: false };
  if (st.status === "error" || st.status === "cancelled") return [{ ...base, state: "error", src: "", msg: "Không đăng: video chưa lưu được", open: false }];
  if (!st.product_id) return [st.status === "skipped"
    ? { ...base, state: "done", src: "", msg: "Bỏ qua: video đã được xử lý ở nơi khác", open: false }
    : { ...base, state: "pending", src: "", msg: "Đăng sau khi lưu xong", open: true }];
  if (st.dang === "error") return [{ ...base, state: "error", src: "", msg: st.note || "Không xếp hàng đăng được", open: false }];
  return wd.chosen.map((d) => {
    const row = { ...base, dest: true, src: wdLabel(d) };
    let v = null;
    for (const x of viec) if (x.ma_muc === st.product_id && x.nen_tang === d.nen_tang && !x.chay_thu) v = x;
    if (!v) return st.dang === "skipped" ? { ...row, state: "done", msg: "Đã đăng từ trước", open: false } : { ...row, state: "pending", msg: "Chờ tới lượt đăng", open: true };
    if (v.trang_thai === "error") return { ...row, state: "error", msg: `Lỗi: ${v.loi || v.buoc}`, open: false };
    if (v.trang_thai === "done") return { ...row, state: "done", msg: v.link ? `Đã đăng ${v.link}` : v.buoc, open: false };
    return { ...row, state: v.trang_thai === "running" ? "run" : "pending", msg: v.buoc || "Chờ tới lượt", open: true };
  });
}

// Vẽ sáu bước từ một lần chạy của server. Trả { finished, bad, label }: finished = không còn video nào đang lưu hay chờ đăng.
function wdPaint(run, viec) {
  const items = run.items || [];
  const n = items.length;
  const crawl = (run.crawl || [])[0];
  const running = run.status === "running";
  const past = n > 0 || !running;                          // bước lấy video mới đã qua
  const idle = !past || !n;                                // chưa tới bước chọn video, hoặc không có video nào
  const pct = (done, all) => (all ? Math.min(100, (done / all) * 100) : null);
  // 0. Lấy video mới từ kênh
  const crawlBad = crawl && (crawl.status === "error" || crawl.status === "cancelled");
  if (!past) wdStep(0, "run", run.stage || "Đang lấy video mới từ kênh...", crawl ? pct(crawl.saved + crawl.skipped + crawl.failed, wd.limit) : null);
  else if (crawlBad) wdStep(0, "error", `${crawl.error || (crawl.status === "cancelled" ? "Đã huỷ" : "Không lấy được video mới từ kênh")}${n ? ". Vẫn xử lý video đã có trong Kho." : ""}`);
  else wdStep(0, "done", crawl ? `Lưu mới ${crawl.saved} · bỏ qua ${crawl.skipped} (đã có trong Kho hoặc chỉ dành cho hội viên trả phí)${crawl.failed ? ` · lỗi ${crawl.failed}` : ""}` : "");
  wdRows(0, crawl ? [{ state: !past ? "run" : crawlBad ? "error" : "done", who: "Kênh", src: crawl.name || "", msg: crawl.error || "" }] : []);
  // 1. Chọn video chưa đăng
  wdStep(1, past ? "done" : "pending", past ? (n ? `${n} video chưa đăng` : "Không có video nào cần đăng (video của kênh đã có trong Kho hoặc đã đăng rồi)") : "");
  wdRows(1, items.map((st, i) => ({ state: "done", who: wdWho(i), src: wdTitle(st), msg: "" })));
  // 2. Viết lại tên và mô tả
  const metaDone = items.filter((s) => s.meta === "done" || s.meta === "same").length;
  const metaSame = items.filter((s) => s.meta === "same").length;
  const metaBad = items.filter((s) => s.meta === "error").length;
  const metaOpen = items.filter((s) => s.meta === "running" || (!s.meta && !WD_FINAL.includes(s.status))).length;
  if (!wd.rewrite) wdStep(2, past ? "done" : "pending", past ? "Không bật: giữ tên và mô tả gốc" : "");
  else if (idle) wdStep(2, past ? "done" : "pending", past ? "Không có gì để viết lại" : "");
  else if (metaOpen) wdStep(2, "run", `Đã viết lại ${metaDone}/${n}`, pct(metaDone + metaBad, n));
  else wdStep(2, metaBad ? "error" : "done", `Đã viết lại ${metaDone - metaSame}/${n}${metaSame ? ` · giữ nguyên ${metaSame}` : ""}${metaBad ? ` · lỗi ${metaBad} (giữ tên gốc)` : ""}`);
  wdRows(2, wd.rewrite ? items.map(wdMetaRow) : []);
  // 3. Lưu video gốc làm thành phẩm
  const saved = items.filter((s) => s.status !== "error" && s.status !== "cancelled" && (s.product_id || s.status === "skipped")).length;
  const lostSave = items.filter((s) => s.status === "error" || s.status === "cancelled").length;
  const saving = items.find((s) => s.status === "running" && s.meta !== "running" && s.stage);
  if (idle) wdStep(3, past ? "done" : "pending", past ? "Không có gì để lưu" : "");
  else if (saved + lostSave < n) wdStep(3, "run", `Đã lưu ${saved}/${n}${saving ? ` · ${saving.stage}` : ""}`, pct(saved + lostSave, n));
  else wdStep(3, lostSave ? "error" : "done", lostSave ? `${lostSave}/${n} video không lưu được, xem từng dòng bên dưới` : `Đã lưu ${saved} video`);
  wdRows(3, items.map(wdSaveRow));
  // 4. Lấy ảnh bìa gốc của video gốc
  const gocDone = items.filter((s) => s.cover_goc === "done").length;
  const gocSkip = items.filter((s) => s.cover_goc === "skip").length;
  const gocOpen = items.filter((s) => !s.cover_goc && !WD_FINAL.includes(s.status)).length;
  if (!wd.cover) wdStep(4, past ? "done" : "pending", past ? "Không bật: dùng ảnh bìa gốc của video" : "");
  else if (idle) wdStep(4, past ? "done" : "pending", past ? "Không có gì để lấy" : "");
  else if (gocOpen) wdStep(4, "run", `Đã lấy ${gocDone + gocSkip}/${n}`, pct(gocDone + gocSkip, n));
  else wdStep(4, "done", `Đã lấy ${gocDone}/${n}${gocSkip ? ` · ${gocSkip} video không có ảnh bìa gốc dùng được (AI làm từ khung hình)` : ""}`);
  wdRows(4, wd.cover ? items.map(wdCoverGocRow) : []);
  // 5. Làm mới ảnh bìa (khác ảnh gốc, in tên)
  const coverDone = items.filter((s) => s.cover === "done").length;
  const coverBad = items.filter((s) => s.cover === "error").length;
  const coverOpen = items.filter((s) => s.cover === "running" || (!s.cover && !WD_FINAL.includes(s.status))).length;
  if (!wd.cover) wdStep(5, past ? "done" : "pending", past ? "Không bật: dùng ảnh bìa gốc của video" : "");
  else if (idle) wdStep(5, past ? "done" : "pending", past ? "Không có gì để tạo" : "");
  else if (coverOpen) wdStep(5, "run", `Đã tạo ${coverDone}/${n}`, pct(coverDone + coverBad, n));
  else wdStep(5, coverBad ? "error" : "done", `Đã tạo ${coverDone}/${n}${coverBad ? ` · lỗi ${coverBad} (dùng ảnh bìa mặc định)` : ""}`);
  wdRows(5, wd.cover ? items.map(wdCoverRow) : []);
  // 6. Đăng lên nền tảng
  const perItem = items.map((st, i) => wdPostRows(st, i, viec));
  const post = perItem.flat();
  const badVideos = items.filter((st, i) => st.status === "error" || st.status === "cancelled" || perItem[i].some((r) => r.state === "error")).length;
  const total = n * wd.chosen.length;
  const postDone = post.filter((r) => r.dest && r.state === "done").length;
  const postBad = post.filter((r) => r.state === "error").length;
  const postOpen = post.some((r) => r.open);
  if (idle) wdStep(6, past ? "done" : "pending", past ? "Không có gì để đăng" : "");
  else if (postOpen) wdStep(6, "run", `Đã đăng ${postDone}/${total}${postBad ? ` · lỗi ${postBad}` : ""}`, pct(postDone + postBad, total));
  else wdStep(6, postBad ? "error" : "done", postBad ? `${postDone}/${total} đã đăng, ${postBad} lỗi: xem từng dòng bên dưới` : `Đã đăng ${postDone}/${total}`);
  wdRows(6, post);
  const label = !past ? (run.stage || "Đang lấy video mới...") : metaOpen && wd.rewrite ? "Đang viết lại tên và mô tả..." : saved + lostSave < n ? "Đang lưu video gốc..."
    : coverOpen && wd.cover ? "Đang tạo ảnh bìa mới..." : postOpen ? "Đang đăng..." : "Hoàn tất";
  return { finished: !running && !postOpen, bad: badVideos, label };
}

// Thăm dò lần chạy của server tới khi xong; lần chạy bị huỷ thì thôi theo dõi (việc đăng đã xếp hàng vẫn chạy nền)
async function wdWatch(wfId, runId, prog) {
  let fails = 0, missing = 0, run = null, doneAt = 0;
  for (;;) {
    await wdSleep(WD_POLL_MS);
    let viec = [];
    try {
      const [act, dang] = await Promise.all([wdFetch("/api/activity"), wdFetch("/api/dang")]);
      run = (act.runs || []).find((r) => r.workflow_id === wfId && r.id === runId) || run;
      viec = dang.viec || [];
      fails = 0;
    } catch (e) {
      if (++fails >= 5) throw e;
      continue;
    }
    if (!run) {
      if (++missing >= 5) throw new Error("Không thấy lần chạy của quy trình này.");
      continue;
    }
    const live = wdPaint(run, viec);
    prog.set(live.label);
    if (run.error) wdSetError(run.error);
    if (run.status === "cancelled") return { run, bad: live.bad, cancelled: true };
    if (live.finished) return { run, bad: live.bad };
    if (run.status !== "running") {
      doneAt = doneAt || Date.now();
      if (Date.now() - doneAt > WD_DANG_MAX_MS) return { run, bad: live.bad, timeout: true };
    }
  }
}

function wdNote(text, name) {
  const box = $("wd-note");
  box.textContent = text ? `${text} ` : "";
  if (!name) return;
  box.append(`Quy trình «${name}» đã lưu ở `);
  const sch = document.createElement("a");
  sch.href = "schedule.html";
  sch.textContent = "tab Lịch";
  box.append(sch, " (bật Tự chạy ở đó nếu muốn lấy và đăng theo giờ); thành phẩm và trạng thái đăng xem ở ");
  const kho = document.createElement("a");
  kho.href = "library.html";
  kho.textContent = "tab Kho";
  box.append(kho, ".");
}

async function wdRun(ev) {
  ev.preventDefault();
  if (wd.busy) return;
  wdSetError("");
  $("wd-note").textContent = "";
  const limit = Number($("wd-limit").value);
  if (!Number.isInteger(limit) || limit < 1 || limit > 50) return wdSetError("Số video mỗi lần chạy phải là số nguyên từ 1 đến 50.");
  const dich = wdChosen();
  if (!dich.length) return wdSetError("Hãy chọn ít nhất một nơi đăng.");
  const link = $("wd-url").value.trim();
  if (!link && !$("wd-channel").value) return wdSetError("Hãy chọn một kênh YouTube đã lưu hoặc dán link kênh.");
  const label = link || $("wd-channel").selectedOptions[0].textContent;
  const rewrite = $("wd-meta").checked;
  const cover = $("wd-cover").checked;
  const coverAi = cover && $("wd-cover-ai").checked;
  const chosen = dich.map((id) => wd.dich.find((d) => d.id === id)).filter(Boolean);
  const doi = [rewrite && "tên và mô tả được AI viết lại", cover && `ảnh bìa được thay bằng ảnh mới${coverAi ? " (Gemini làm mới ảnh bìa gốc)" : ""}`].filter(Boolean);   // phần duy nhất khác bản gốc
  const msg = `Tối đa ${limit} video mới nhất của kênh YouTube «${label}» sẽ được tải về và đăng CÔNG KHAI lên: ${chosen.map(wdLabel).join(", ")}. ${doi.length ? `Video giữ nguyên bản, chỉ khác: ${doi.join("; ")}.` : "Video giữ nguyên bản."} Video đã có trong Kho, đã đăng rồi hoặc chỉ dành cho hội viên trả phí của kênh thì bỏ qua.\nĐăng công khai khó thu hồi, hãy chắc rằng đúng kênh nguồn và đúng nơi đăng.`;
  if (!(await confirmDialog(msg, { title: "Đăng công khai?", ok: "Lấy video và đăng", cancel: "Không đăng lúc này", danger: true }))) return;
  wd.busy = true;
  wd.wfId = null;
  Object.assign(wd, { chosen, rewrite, cover, coverAi, limit });
  $("wd-run").disabled = true;
  $("wd-steps").hidden = false;
  for (let i = 0; i < WD_STEPS; i++) { wdStep(i, "pending", ""); wdRows(i, []); }
  const prog = wdProgress.start("Đang chạy quy trình 3...");
  let flow = null;
  try {
    wdStep(0, "run", "Đang kiểm tra kênh...");
    const profile = await wdChannel();
    wdSaveInputs();                                            // kênh và số video hợp lệ: nhớ lại dù lần chạy này có lỗi giữa chừng
    flow = await wdEnsureWorkflow(profile, limit, dich, $("wd-ai").checked, rewrite, cover, coverAi);
    wd.wfId = flow.id;
    const run = await wdFetch(`/api/workflows/${encodeURIComponent(flow.id)}/run`, "POST");
    $("wd-cancel").hidden = false;
    wdStep(0, "run", "Đang lấy video mới từ kênh...");
    const end = await wdWatch(flow.id, run.id, prog);
    if (end.cancelled) {
      prog.fail();
      wdNote("Đã huỷ lần chạy. Việc đăng đã xếp hàng vẫn chạy nền: dừng ở tab Kho (nút Huỷ việc chờ) nếu không muốn đăng.", flow.name);
    } else if (end.timeout) {
      prog.end("Việc đăng vẫn chạy nền");
      wdNote("Chưa thấy việc đăng xong sau 2 giờ. Việc đăng vẫn chạy nền: xem trạng thái ở tab Kho.", flow.name);
    } else if (end.run.status === "error") {
      prog.fail();                                             // lý do đã hiện ở ô lỗi (run.error)
      wdNote("Lần chạy bị lỗi giữa chừng.", flow.name);
    } else if (end.bad) {
      prog.fail();
      wdNote(`${end.bad} video lỗi, xem từng dòng ở trên; đăng lại từng nơi ở tab Kho.`, flow.name);
    } else {
      prog.end("Quy trình 3 hoàn tất");
      wdNote("Xong.", flow.name);
    }
  } catch (e) {
    prog.fail();
    const cur = [...$("wd-steps").children].findIndex((li) => li.dataset.state === "run");
    wdStep(cur < 0 ? 0 : cur, "error", "");
    wdSetError(e.message);
    if (flow) wdNote("", flow.name);
  } finally {
    wd.busy = false;
    $("wd-run").disabled = false;
    $("wd-cancel").hidden = true;
  }
}

$("wd-form").addEventListener("submit", wdRun);
$("wd-form").addEventListener("change", () => { wdSyncCover(); wdSyncBar(); });
$("wd-form").addEventListener("input", wdSyncBar);
$("wd-cancel").addEventListener("click", async () => {
  if (!wd.wfId) return;
  try { await wdFetch(`/api/workflows/${encodeURIComponent(wd.wfId)}/run`, "DELETE"); } catch (e) { wdSetError(e.message); }
});
// Mở chế độ này thì đọc lại kênh và nơi đăng (người dùng có thể vừa lưu kênh hoặc đăng nhập ở trang khác)
for (const r of document.querySelectorAll('input[name="wf-mode"]')) {
  r.addEventListener("change", () => { if (r.checked && r.value === "direct" && !wd.busy) wdRefresh(); });
}
wdSyncCover();
wdSyncBar();
