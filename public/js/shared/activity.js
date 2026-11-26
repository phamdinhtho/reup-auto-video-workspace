/* Khung "Tác vụ nền" nổi ở góc phải dưới, có ở mọi trang (shell.js nạp file này): hiện việc đang chạy nền trên máy chủ
   (lưu kênh vào Kho, lưu video, quy trình theo lịch) và kết quả từng video (xong, bỏ qua, lỗi). Thu gọn được, huỷ được,
   ẩn được từng việc. Dữ liệu lấy từ GET /api/activity (nhẹ); chữ từ máy chủ luôn gán bằng textContent. */
(function () {
  const POLL_ACTIVE = 1500;     // ms khi có việc đang chạy
  const POLL_IDLE = 8000;       // ms khi rảnh
  const POLL_HIDDEN = 15000;    // ms khi tab ẩn
  const KEEP_FINISHED = 15 * 60;   // giây giữ kết quả đã xong trước khi tự bỏ
  const LOG_SHOWN = 6;
  const RUN_ITEMS_SHOWN = 6;
  const JOBS_SHOWN = 4;
  const COLLAPSE_KEY = "autoreup-activity-collapsed";
  const DISMISS_KEY = "autoreup-activity-dismissed";

  const ICON = { saved: "ui-check", skipped: "ui-archive", failed: "ui-alert", done: "ui-check", error: "ui-alert", running: "ui-refresh", queued: "ui-clock" };
  const ACTIVE_CRAWL = ["listing", "running"];
  const ACTIVE_RUN = ["running", "preparing", "queued", "paused"];

  let root = null;
  let data = { crawls: [], jobs: [], runs: [], now: 0 };
  let collapsed = false;
  let moRongKhiXong = false;   // người dùng bấm ▲ để xem kết quả đã xong (mặc định thu gọn khi không có việc đang chạy)
  let timer = null;
  let lastSig = "";            // chữ ký dữ liệu lần dựng gần nhất (xem refresh)
  const dismissed = new Set();
  const wasActive = new Set();   // mã việc đã thấy đang chạy: khi xong thì báo một lần

  // ---- thông báo khi xong/lỗi: đổi tiêu đề tab và (nếu người dùng bật ở Cài đặt) thông báo của trình duyệt
  const NOTIFY_KEY = "autoreup-notify";
  const baseTitle = document.title;
  let notifyOn = false;
  let unseen = null;             // việc xong lúc tab đang ẩn: { n, bad }; xoá khi người dùng quay lại tab
  let activeCount = 0;

  try { notifyOn = localStorage.getItem(NOTIFY_KEY) === "1"; } catch {}

  function updateTitle() {
    let prefix = "";
    if (unseen) prefix = unseen.bad ? `❌ ${unseen.bad} lỗi · ` : "✅ Xong · ";
    else if (activeCount) prefix = `⏳ ${activeCount} việc · `;
    document.title = prefix + baseTitle;
  }

  const canNotify = () => notifyOn && "Notification" in window && Notification.permission === "granted";

  // Một việc vừa xong (bad = có lỗi). Chỉ làm ồn khi người dùng đang ở tab/cửa sổ khác; ở tại tab thì đã có toast.
  function notifyDone(title, body, bad) {
    if (!document.hidden) return;
    unseen = { n: (unseen ? unseen.n : 0) + 1, bad: (unseen ? unseen.bad : 0) + (bad ? 1 : 0) };
    updateTitle();
    if (!canNotify()) return;
    try {
      const n = new Notification(title, { body: body || "", tag: "autoreup-done", icon: "img/logo.png" });
      n.onclick = () => { window.focus(); n.close(); };
    } catch {}
  }
  window.autoreupNotify = notifyDone;     // trang Quy trình gọi khi chạy tay xong

  document.addEventListener("visibilitychange", () => { if (!document.hidden && unseen) { unseen = null; updateTitle(); } });

  // Ô bật/tắt trong hộp Cài đặt (có ở mọi trang): bật thì xin quyền ngay trong lần bấm (trình duyệt chỉ cho xin khi có thao tác)
  function bindNotifySetting() {
    const box = document.getElementById("set-notify");
    const note = document.getElementById("set-notify-note");
    if (!box) return;
    const sync = () => {
      const supported = "Notification" in window;
      box.disabled = !supported;
      box.checked = supported && notifyOn && Notification.permission === "granted";
      if (!note) return;
      note.textContent = !supported ? "Trình duyệt này không hỗ trợ thông báo."
        : Notification.permission === "denied" ? "Trình duyệt đang chặn thông báo của trang này: mở biểu tượng ổ khoá cạnh địa chỉ để cho phép."
        : "Chỉ báo khi bạn đang ở tab khác. Tiêu đề tab luôn hiện ⏳ (đang chạy), ✅ (xong), ❌ (có lỗi).";
    };
    box.addEventListener("change", async () => {
      notifyOn = box.checked;
      if (notifyOn && Notification.permission === "default") {
        try { await Notification.requestPermission(); } catch {}
      }
      if (Notification.permission !== "granted") notifyOn = false;
      try { localStorage.setItem(NOTIFY_KEY, notifyOn ? "1" : "0"); } catch {}
      sync();
    });
    document.getElementById("settings-btn")?.addEventListener("click", sync);
    sync();
  }

  try { collapsed = localStorage.getItem(COLLAPSE_KEY) === "1"; } catch {}
  try { for (const id of JSON.parse(sessionStorage.getItem(DISMISS_KEY) || "[]")) dismissed.add(id); } catch {}

  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  };
  const icon = (name, cls) => {
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "ico" + (cls ? " " + cls : ""));
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(NS, "use");
    use.setAttribute("href", `img/icons.svg?v=4#${name}`);
    svg.appendChild(use);
    return svg;
  };
  const mbText = (n) => (n >= 1e9 ? (n / 1e9).toFixed(2) + " GB" : n >= 1e5 ? (n / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1e3)) + " KB");
  const etaText = (sec) => (sec >= 3600 ? `${Math.floor(sec / 3600)} giờ ${Math.round((sec % 3600) / 60)} phút` : sec >= 90 ? `${Math.round(sec / 60)} phút` : `${Math.max(1, Math.round(sec))} giây`);
  const clock = (sec) => (sec ? new Date(sec * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "");
  const saveDismissed = () => { try { sessionStorage.setItem(DISMISS_KEY, JSON.stringify([...dismissed].slice(-100))); } catch {} };

  function build() {
    root = el("aside", "act");
    root.id = "ar-activity";
    root.hidden = true;
    root.setAttribute("aria-label", "Tác vụ nền");
    document.body.appendChild(root);
  }

  // Lần lưu kênh đã xong mà không có gì mới (0 video lưu, 0 lỗi): thường là việc lịch tự chạy định kỳ. Không hiện thẻ, không báo (26/11/2026:
  // việc lịch "Lấy video: Lãnh địa phim Hoa" chạy mỗi 6 phút làm khung này lúc nào cũng mở với 4 thẻ "0 đã lưu" giống hệt, che nút "Chạy ngay").
  const yenLang = (c) => c.status === "done" && !c.saved && !c.failed;

  // ---- gom việc: đang chạy + vừa xong (chưa ẩn, có kết quả đáng xem) -> danh sách thẻ; nhiều lần xong của cùng một kênh chỉ giữ lần mới nhất
  function tasks() {
    const now = data.now || Date.now() / 1000;
    const out = [];
    const daCo = new Set();
    const crawls = [...(data.crawls || [])].sort((a, b) => (b.finished_at || b.created || 0) - (a.finished_at || a.created || 0));
    for (const c of crawls) {
      const key = "c:" + c.id;
      const active = ACTIVE_CRAWL.includes(c.status);
      if (!active && (dismissed.has(key) || !c.finished_at || now - c.finished_at > KEEP_FINISHED || yenLang(c) || daCo.has(c.name))) continue;
      if (!active) daCo.add(c.name);
      out.push({ kind: "crawl", key, active, c, sort: active ? 1e12 : c.finished_at || 0 });
    }
    for (const r of data.runs || []) {
      const key = "r:" + r.id;
      const active = ACTIVE_RUN.includes(r.status);
      if (!active && (dismissed.has(key) || !r.finished_at || now - r.finished_at > KEEP_FINISHED)) continue;
      out.push({ kind: "run", key, active, r, sort: active ? 1e12 : r.finished_at || 0 });
    }
    for (const j of data.jobs || []) {
      out.push({ kind: "job", key: "j:" + j.id, active: true, j, sort: 1e12 });
    }
    out.sort((a, b) => b.sort - a.sort);
    return out;
  }

  function announceFinished(list) {
    for (const t of list) {
      if (t.active) { wasActive.add(t.key); continue; }
      if (!wasActive.has(t.key)) continue;
      wasActive.delete(t.key);
      let msg = "", bad = false, head = "";
      if (t.kind === "crawl") {
        head = `Lưu kênh ${t.c.name || ""}`;
        msg = `xong ${t.c.saved} video, bỏ qua ${t.c.skipped}, lỗi ${t.c.failed}`;
        bad = t.c.status === "error" || t.c.failed > 0;
      } else if (t.kind === "run") {
        head = `Quy trình ${t.r.name}`;
        msg = `xong ${t.r.ok || 0}, lỗi ${t.r.failed || 0}`;
        bad = !!t.r.failed || !!t.r.error;
      } else continue;
      if (typeof toast === "function") toast(`${head}: ${msg}`);
      notifyDone(`${bad ? "❌" : "✅"} ${head}`, msg, bad);
    }
  }

  // ---- thẻ từng loại
  function bar(pct, state) {
    const b = el("div", "act-bar");
    b.setAttribute("role", "progressbar");
    b.setAttribute("aria-valuemin", "0");
    b.setAttribute("aria-valuemax", "100");
    b.setAttribute("aria-valuenow", String(Math.round(pct)));
    const f = el("div");
    f.style.width = Math.max(0, Math.min(100, pct)) + "%";
    if (state) b.dataset.state = state;
    b.appendChild(f);
    return b;
  }

  function head(title, chipText, chipState) {
    const h = el("div", "act-card-h");
    h.appendChild(el("b", "act-title", title));
    const chip = el("span", "act-chip", chipText);
    chip.dataset.state = chipState;
    h.appendChild(chip);
    return h;
  }

  function actions(...btns) {
    const row = el("div", "act-actions");
    for (const [label, fn] of btns) {
      const b = el("button", "act-link", label);
      b.type = "button";
      b.addEventListener("click", fn);
      row.appendChild(b);
    }
    return row;
  }

  function crawlCard(t) {
    const c = t.c;
    const card = el("section", "act-card");
    const state = t.active ? "running" : c.status === "done" ? "done" : c.status === "cancelled" ? "cancelled" : "error";
    const chip = t.active ? (c.status === "listing" ? "Đang lấy danh sách" : `${c.done}/${c.total}`) : { done: "Xong", cancelled: "Đã huỷ" }[c.status] || "Lỗi";
    card.appendChild(head(`Lưu kênh ${c.name || ""}`, chip, state));
    if (c.total) card.appendChild(bar((c.done / c.total) * 100, state));
    const sum = el("div", "act-sum");
    sum.append(`✓ ${c.saved} đã lưu`, ` · ⏭ ${c.skipped} bỏ qua`, ` · ✗ ${c.failed} lỗi`);
    card.appendChild(sum);
    if (t.active && c.current) card.appendChild(el("div", "act-cur", "Đang xử lý: " + c.current));
    if (!t.active && c.error) card.appendChild(el("div", "act-err", c.error));
    const log = (c.log || []).slice(-LOG_SHOWN).reverse();
    if (log.length) {
      const ol = el("ol", "act-log");
      for (const r of log) {
        const li = el("li");
        li.dataset.state = r.status;
        li.appendChild(icon(ICON[r.status] || "ui-clock"));
        const txt = el("span", "act-log-t", r.title || "(không có tiêu đề)");
        txt.title = r.error ? `${r.title || ""}\n${r.error}` : r.title || "";
        li.appendChild(txt);
        const st = el("small", "", r.status === "failed" ? "Lỗi" : r.status === "skipped" ? (r.error ? "Bỏ qua" : "Đã có") : "Xong");
        if (r.error) st.title = r.error;
        li.appendChild(st);
        li.appendChild(el("time", "", clock(r.at)));
        ol.appendChild(li);
      }
      card.appendChild(ol);
    }
    if (t.active) {
      card.appendChild(actions(["Huỷ", async () => { try { await fetch(`/api/library/crawls/${encodeURIComponent(c.id)}`, { method: "DELETE" }); } catch {} refresh(); }]));
    } else {
      card.appendChild(actions(["Ẩn", () => dismiss(t.key)]));
    }
    return card;
  }

  function jobCard(t) {
    const j = t.j;
    const card = el("section", "act-card");
    const label = { queued: "Đang chờ", analyzing: "Đang lấy thông tin", downloading: "Đang tải", processing: "Đang xử lý" }[j.status] || j.status;
    card.appendChild(head(`Lưu video: ${j.title || j.url || ""}`, j.status === "downloading" ? `${j.percent || 0}%` : label, "running"));
    card.appendChild(bar(j.percent || 0, "running"));
    // Số liệu của luồng đang tải: đã tải / tổng, tốc độ, thời gian còn lại (video có thể gồm luồng hình rồi luồng tiếng)
    if (j.status === "downloading" && j.total_bytes) {
      const left = j.speed > 0 ? (j.total_bytes - (j.downloaded || 0)) / j.speed : 0;
      const parts = [`${mbText(j.downloaded || 0)} / ${mbText(j.total_bytes)}`, j.speed > 0 ? `${mbText(j.speed)}/s` : "đang chờ dữ liệu"];
      if (left > 0) parts.push(`còn ~${etaText(left)}`);
      if (j.stream) parts.unshift(`Luồng ${j.stream}`);
      card.appendChild(el("div", "act-speed", parts.join(" · ")));
    }
    if (j.note) card.appendChild(el("div", "act-cur", j.note));
    const log = (j.log || []).slice(-LOG_SHOWN).reverse();
    if (log.length) {
      const ol = el("ol", "act-log act-job-log");
      for (const r of log) {
        const li = el("li");
        li.dataset.state = /không|ngắt|hết hạn|chậm|đứng yên/i.test(r.text) ? "failed" : "running";
        li.appendChild(icon(li.dataset.state === "failed" ? "ui-alert" : "ui-refresh"));
        const txt = el("span", "act-log-t", r.text);
        txt.title = r.text;
        li.appendChild(txt);
        li.appendChild(el("time", "", clock(r.at)));
        ol.appendChild(li);
      }
      card.appendChild(ol);
    }
    return card;
  }

  function runCard(t) {
    const r = t.r;
    const card = el("section", "act-card");
    const state = t.active ? "running" : r.status === "done" ? "done" : r.status === "cancelled" ? "cancelled" : r.failed ? "error" : "done";
    const chip = t.active ? (r.status === "paused" ? "Tạm dừng" : "Đang chạy") : r.failed ? `Lỗi ${r.failed}` : "Xong";
    card.appendChild(head(`Quy trình ${r.name}`, chip, state));
    const items = r.items || [];
    const finished = items.filter((i) => ["done", "error", "skipped", "cancelled", "paused"].includes(i.status)).length;
    if (r.total) card.appendChild(bar((finished / r.total) * 100, state));
    if (r.stage) card.appendChild(el("div", "act-cur", r.stage));
    const sum = el("div", "act-sum");
    sum.append(`✓ ${r.ok || 0} xong`, ` · ⏭ ${r.skipped || 0} bỏ qua`, ` · ✗ ${r.failed || 0} lỗi`);
    card.appendChild(sum);
    const shown = items.filter((i) => i.status !== "queued").slice(-RUN_ITEMS_SHOWN).reverse();
    if (shown.length) {
      const ol = el("ol", "act-log");
      for (const i of shown) {
        const li = el("li");
        const s = i.status === "error" ? "failed" : i.status === "done" ? "saved" : i.status === "skipped" ? "skipped" : "running";
        li.dataset.state = s;
        li.appendChild(icon(ICON[s] || "ui-refresh"));
        const txt = el("span", "act-log-t", i.title || "(không có tiêu đề)");
        txt.title = i.title || "";
        li.appendChild(txt);
        li.appendChild(el("small", "", i.stage || { done: "Xong", error: "Lỗi", skipped: "Bỏ qua" }[i.status] || "Đang chạy"));
        if (i.id) {                                            // mở trang Kết quả video của đúng video này (`?id=` = mã mục Kho): tiến trình trực tiếp, thời gian từng bước, lỗi
          const open = el("a", "act-open");                    // và nút làm lại; có ngay cả lúc đang nhận dạng giọng, chưa có tác vụ lồng tiếng
          open.href = `ket-qua.html?id=${encodeURIComponent(i.id)}`;
          open.title = "Xem kết quả";
          open.setAttribute("aria-label", `Xem kết quả ${i.title || "video"}`);
          open.appendChild(icon("ui-eye"));
          li.appendChild(open);
        }
        ol.appendChild(li);
      }
      card.appendChild(ol);
    }
    if (r.note) card.appendChild(el("div", "act-cur", r.note));
    if (r.error) card.appendChild(el("div", "act-err", r.error));
    if (t.active) {
      // Mở đúng video đang xử lý ở tab Quy trình: `lib` (mã mục Kho, luôn có) để chọn và cuộn tới dòng của nó, thêm `job` khi đã có
      // tác vụ lồng tiếng (còn trước đó là lúc nhận dạng giọng/dịch tên, chưa có tác vụ). Không có video nào đang chạy thì mở trang trơn.
      const now = items.filter((i) => !["queued", "done", "error", "skipped", "cancelled", "paused"].includes(i.status)).pop();
      const q = now ? new URLSearchParams({ lib: now.id, ...(now.job_id ? { job: now.job_id } : {}) }).toString() : "";
      const flowHref = q ? `flow.html?${q}` : "flow.html";
      card.appendChild(actions(
        ["Xem ở trang Quy trình", () => { location.href = flowHref; }],
        ["Mở Xử lý video", () => { location.href = "schedule.html"; }],
      ));
    } else {
      card.appendChild(actions(["Ẩn", () => dismiss(t.key)]));
    }
    return card;
  }

  function dismiss(key) {
    dismissed.add(key);
    saveDismissed();
    render();
  }

  // ---- khung
  function render() {
    if (!root) return;
    const list = tasks();
    announceFinished(list);
    activeCount = list.filter((t) => t.active).length;
    updateTitle();
    root.hidden = !list.length;
    if (!list.length) { root.textContent = ""; return; }
    const active = list.filter((t) => t.active);
    // Không còn việc nào chạy: mặc định chỉ một dòng tóm tắt (không che nội dung trang), bấm ▲ mới mở; đang có việc chạy thì theo lựa chọn đã nhớ
    const thuGon = active.length ? collapsed : !moRongKhiXong;
    root.classList.toggle("collapsed", thuGon);
    root.textContent = "";

    const hd = el("div", "act-head");
    const lead = icon(active.length ? "ui-refresh" : "ui-check", active.length ? "act-spin" : "");
    hd.appendChild(lead);
    let title;
    if (active.length) {
      const done = active.reduce((n, t) => n + (t.kind === "crawl" ? t.c.done : 0), 0);
      const total = active.reduce((n, t) => n + (t.kind === "crawl" ? t.c.total : 0), 0);
      title = `Đang chạy ${active.length} việc` + (total ? ` · ${done}/${total} video` : "");
    } else {
      const ok = list.reduce((n, t) => n + (t.kind === "crawl" ? t.c.saved : t.kind === "run" ? t.r.ok || 0 : 0), 0);
      const bad = list.reduce((n, t) => n + (t.kind === "crawl" ? t.c.failed : t.kind === "run" ? t.r.failed || 0 : 0), 0);
      title = `Đã xong ${list.length} việc${ok ? ` · ✓ ${ok} video` : ""}${bad ? ` · ✗ ${bad} lỗi` : ""}`;
    }
    hd.appendChild(el("b", "act-head-t", title));
    const toggle = el("button", "act-ico", thuGon ? "▲" : "▼");
    toggle.type = "button";
    toggle.title = thuGon ? "Mở rộng" : "Thu gọn";
    toggle.setAttribute("aria-label", toggle.title);
    toggle.setAttribute("aria-expanded", String(!thuGon));
    toggle.addEventListener("click", () => {
      if (!active.length) { moRongKhiXong = !moRongKhiXong; render(); return; }      // chỉ trong lần mở trang này
      collapsed = !collapsed;
      try { localStorage.setItem(COLLAPSE_KEY, collapsed ? "1" : "0"); } catch {}
      render();
    });
    hd.appendChild(toggle);
    if (!active.length) {
      const close = el("button", "act-ico", "✕");
      close.type = "button";
      close.title = "Ẩn tất cả";
      close.setAttribute("aria-label", "Ẩn tất cả kết quả");
      close.addEventListener("click", () => { for (const t of list) dismissed.add(t.key); saveDismissed(); render(); });
      hd.appendChild(close);
    }
    root.appendChild(hd);

    if (!thuGon) {
      const body = el("div", "act-body");
      let jobs = 0;
      for (const t of list) {
        if (t.kind === "job") {
          jobs += 1;
          if (jobs > JOBS_SHOWN) continue;     // nhiều video lưu cùng lúc: chỉ hiện vài thẻ, còn lại gộp một dòng
        }
        body.appendChild(t.kind === "crawl" ? crawlCard(t) : t.kind === "run" ? runCard(t) : jobCard(t));
      }
      if (jobs > JOBS_SHOWN) body.appendChild(el("div", "act-more", `và ${jobs - JOBS_SHOWN} video khác đang lưu...`));
      root.appendChild(body);
    }
  }

  // ---- thăm dò
  async function refresh() {
    clearTimeout(timer);
    let delay = document.hidden ? POLL_HIDDEN : POLL_IDLE;
    try {
      const res = await fetch("/api/activity", { cache: "no-store" });
      if (res.ok) {
        data = await res.json();
        // Chỉ dựng lại khung khi dữ liệu đổi (bỏ `now`, thêm mốc 30 giây để thẻ đã xong vẫn tự biến mất): nhiều dòng log tới
        // trong một lượt thăm dò chỉ gây MỘT lần dựng, và lúc rảnh không dựng lại gì.
        const sig = JSON.stringify({ ...data, now: Math.floor((data.now || 0) / 30) });
        if (sig !== lastSig) { lastSig = sig; render(); }
        if (!document.hidden && tasks().some((t) => t.active)) delay = POLL_ACTIVE;
      }
    } catch {}
    timer = setTimeout(refresh, delay);
  }

  // Trang vừa bắt đầu một việc nền (lưu kênh, lưu video, chạy quy trình...): làm mới ngay để khung hiện liền
  const nativeFetch = window.fetch;
  window.fetch = function (input, init) {
    const p = nativeFetch.apply(this, arguments);
    try {
      const url = typeof input === "string" ? input : (input && input.url) || "";
      const method = String((init && init.method) || (input && input.method) || "GET").toUpperCase();
      if (method !== "GET" && /\/api\/(library|workflows|cookies)/.test(url) && !url.includes("/api/activity")) {
        p.then(() => setTimeout(refresh, 300), () => {});
      }
    } catch {}
    return p;
  };

  function start() {
    build();
    bindNotifySetting();
    refresh();
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
    window.addEventListener("autoreup:activity", refresh);   // các trang báo vừa bắt đầu việc nền để khung hiện ngay
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
