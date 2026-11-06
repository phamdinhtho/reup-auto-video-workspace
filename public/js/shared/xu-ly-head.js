/* Mục "Xử lý video" (tầng 2): MỘT mục ở thanh bên, ba trang là ba tab của nó (Quy trình = schedule.html, Chạy thủ công = flow.html, Chỉnh sửa video = edit.html).
   Shell nạp file này cho ba trang đó (body[data-tier="xu_ly"]). Chèn tiêu đề mục, dải "Kho → Đang xử lý → Thành phẩm → Studio" với số liệu thật
   (GET /api/tang, thong_ke) và thanh tab lên đầu .wrap; .page-head riêng của từng trang bị CSS ẩn. Chỉ gán số bằng textContent. */
(function () {
  const TABS = [
    ["schedule", "schedule.html", "Quy trình", "Tạo quy trình theo loại và đặt lịch chạy"],
    ["flow", "flow.html", "Chạy thủ công", "Xử lý ngay một video trong Kho"],
    ["edit", "edit.html", "Chỉnh sửa video", "Cắt, phụ đề, logo, khung hình"],
    ["ketqua", "ket-qua.html", "Kết quả video", "Kiểm tra một video đã xử lý đủ các bước chưa và có vào được hàng chờ Studio không"],
  ];
  const wrap = document.querySelector(".content .wrap");
  if (!wrap || document.getElementById("xl-head")) return;
  const page = document.body.dataset.page;
  const cur = TABS.find((t) => t[0] === page);
  if (cur) document.title = `${cur[2]} · Xử lý video · AutoReup`;

  const el = (tag, cls, ...kids) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    for (const k of kids) if (k != null) e.append(k);
    return e;
  };
  const NS = "http://www.w3.org/2000/svg";
  const chevron = () => {
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "ico");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(NS, "use");
    use.setAttribute("href", "img/icons.svg?v=4#ui-chevron");
    svg.append(use);
    return svg;
  };

  // [khoá số liệu, tên, mô tả, link, đây là tầng đang xem]
  const NODES = [
    ["chua_xu_ly", "Kho", "Chưa xử lý", "library.html#source", false],
    ["dang_xu_ly", "Đang xử lý", "Theo loại quy trình", "schedule.html", true],
    ["thanh_pham", "Thành phẩm", "Xong mọi bước", "library.html#product", false],
    ["cho_dang", "Studio", "Chờ đăng", "tang.html#studio", false],
  ];
  const nums = {};
  const strip = el("ol", "xl-strip");
  NODES.forEach(([key, ten, mo_ta, href, here], i) => {
    const n = el("b", null, "–");
    nums[key] = n;
    const a = el("a", "xl-node" + (here ? " here" : ""), el("span", "xl-name", ten), n, el("span", "xl-sub", mo_ta));
    a.href = href;
    if (here) a.setAttribute("aria-label", `${ten}: tầng đang xem`);
    strip.append(el("li", null, a));
    if (i < NODES.length - 1) strip.append(el("li", "xl-arrow", chevron()));
  });
  strip.querySelectorAll(".xl-arrow").forEach((a) => a.setAttribute("aria-hidden", "true"));

  const tabs = el("nav", "xl-tabs");
  tabs.setAttribute("aria-label", "Các mục của Xử lý video");
  for (const [key, href, ten, mo_ta] of TABS) {
    const a = el("a", "xl-tab", ten);
    a.href = href;
    a.title = mo_ta;
    if (key === page) a.setAttribute("aria-current", "page");
    tabs.append(a);
  }

  const head = el("section", "xl-head",
    el("div", "xl-intro",
      el("h1", null, "Xử lý video"),
      (() => {
        const p = el("p", null, "Lấy video chưa xử lý trong Kho và xử lý theo từng loại quy trình (mỗi quy trình có các bước riêng). Xong mọi bước thì video trở thành ");
        p.append(el("b", null, "Thành phẩm"), " để Studio đăng lên các nền tảng.");
        return p;
      })()),
    strip, tabs);
  head.id = "xl-head";
  wrap.prepend(head);

  async function load() {
    try {
      const res = await fetch("/api/tang");
      if (!res.ok) return;
      const t = Object.fromEntries((await res.json()).map((x) => [x.tang, x.thong_ke || {}]));
      const v = { ...t.luu_tru, ...t.xu_ly, ...t.studio };
      for (const [key, n] of Object.entries(nums)) n.textContent = v[key] == null ? "–" : Number(v[key]).toLocaleString("vi-VN");
    } catch {
      /* ngoại tuyến: giữ dấu "–" */
    }
  }
  load();
  setInterval(() => { if (!document.hidden) load(); }, 8000);
})();
