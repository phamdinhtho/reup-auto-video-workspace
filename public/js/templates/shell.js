/* Khung dùng chung của mọi trang: thanh bên, hộp thoại Cài đặt / Dữ liệu trên máy, thông báo nhanh.
   Chèn ngay tại vị trí thẻ <script> này (đầu .app); trang chọn mục đang mở qua <body data-page="..."> */
(function () {
  // Ba tầng theo đúng chiều dữ liệu chảy: ① Lưu trữ → ② Xử lý video → ③ Studio. Tầng sau chỉ đọc kết quả tầng trước qua Kho.
  // Mỗi tầng là một nhóm có số thứ tự; tiêu đề nhóm bấm vào trang Điều phối của tầng đó (việc lịch riêng). Mục có `tier` nằm trên đường nối của nhóm.
  const GROUPS = [
    [null, [
      ["overview", "index.html", "Tổng quan", "ui-grid"],
      ["tang", "tang.html", "Điều phối 3 tầng", "ui-sliders"],
    ]],
    [{ n: 1, id: "luu_tru", t: "Lưu trữ", s: "Video về Kho" }, [
      ["download", "download.html", "Tải video", "ui-download"],
      ["discover", "discover.html", "Khám phá", "ui-compass"],
      ["saved", "saved.html", "Kênh đã lưu", "ui-bookmark"],
      ["library", "library.html", "Kho", "ui-archive"],
    ]],
    // Tầng 2 chỉ có MỘT mục: ba trang Quy trình (schedule), Chạy thủ công (flow) và Chỉnh sửa (edit) là ba tab của cùng một mục (js/shared/xu-ly-head.js)
    [{ n: 2, id: "xu_ly", t: "Xử lý video", s: "Dựng thành phẩm" }, [
      ["schedule", "schedule.html", "Quy trình", "ui-flow", ["flow", "edit", "ketqua"]],
    ]],
    [{ n: 3, id: "studio", t: "Studio", s: "Đăng bài" }, [
      ["noidung", "noi-dung.html", "Nội dung", "ui-edit"],
      ["reels", "reels.html", "Reels", "ui-film"],
      ["noidang", "noi-dang.html", "Nơi đăng", "ui-upload"],
    ]],
    ["Hệ thống", [
      ["ai", "ai.html", "AI dịch", "ui-wand"],
      ["log", "log.html", "Nhật ký lỗi", "ui-alert"],
      ["health", "health.html", "Kiểm tra tính năng", "ui-check"],
    ]],
  ];
  const page = document.body.dataset.page;
  const isOn = ([key, , , , alias]) => key === page || (alias || []).includes(page);
  const link = (tier) => (item) => {
    const [, href, label, icon] = item;
    return `<a class="tab" href="${href}" title="${label}"${tier ? ` data-tier="${tier}"` : ""}${isOn(item) ? ' aria-current="page"' : ""}><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#${icon}"/></svg><span class="tab-t">${label}</span></a>`;
  };
  const heading = (g, items) => {
    if (!g) return "";
    if (typeof g === "string") return `<div class="tab-group">${g}</div>`;
    const on = items.some(isOn);
    return `<a class="tab-group tier${on ? " is-on" : ""}" href="tang.html#${g.id}" data-tier-id="${g.id}" title="Điều phối tầng ${g.n}: ${g.t}"><span class="tier-n" aria-hidden="true">${g.n}</span><span class="tier-t"><b>${g.t}</b><small>${g.s}</small></span><span class="tier-c" hidden></span></a>`;
  };
  for (const [g, items] of GROUPS) if (g && typeof g === "object" && items.some(isOn)) document.body.dataset.tier = g.id;
  const tabs = GROUPS.map(([g, items]) =>
    heading(g, items) + items.map(link(g && typeof g === "object" ? g.id : "")).join("\n        ")
  ).join("\n        ");

  const sidebar = `
    <aside class="sidebar">
      <a class="brand" href="index.html" aria-label="AutoReup, về trang chủ">
        <span class="brand-mark" aria-hidden="true"><img src="img/logo.png?v=1" alt="" width="34" height="34"></span>
        <span class="brand-text"><span class="brand-name">AutoReup</span><span class="brand-sub">Reup video tự động</span></span>
      </a>
      <nav class="tabs" aria-label="Chức năng">
        ${tabs}
      </nav>
      <a class="side-card" href="library.html" title="Mở Kho" aria-label="Dung lượng Kho">
        <span class="side-card-h">Dung lượng Kho</span>
        <span id="side-storage" class="side-card-n">–</span>
        <span id="side-storage-sub" class="side-card-s"></span>
      </a>
    </aside>`;

  // Thanh trên: tìm trong Kho, trạng thái máy chủ cục bộ, tải lại / cài đặt / giao diện sáng-tối (giữ nguyên id cũ)
  const topbar = `
    <header class="topbar">
      <form id="top-search" class="top-search" role="search" action="library.html" method="get">
        <svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-search"/></svg>
        <input id="top-q" name="q" type="search" placeholder="Tìm video trong Kho theo tiêu đề hoặc kênh..." aria-label="Tìm video trong Kho" autocomplete="off">
        <kbd aria-hidden="true">Ctrl + K</kbd>
      </form>
      <div class="top-actions">
        <span id="top-status" class="top-status" data-state="wait" title="Máy chủ AutoReup chạy trên máy này"><span class="top-dot"></span><span id="top-status-t">Máy chủ cục bộ</span></span>
        <span id="top-fb" class="top-status" data-state="wait" hidden title="Đồng bộ Firebase"><span class="top-dot"></span><span id="top-fb-t">Firebase</span></span>
        <button id="ai-err-btn" class="theme-btn ai-err-btn" type="button" hidden aria-label="Lỗi AI web chat" title="Lỗi AI web chat"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-alert"/></svg><span class="ai-err-n" hidden>0</span></button>
        <button id="kb-btn" class="theme-btn kb-btn" type="button" aria-label="Phím tắt" title="Phím tắt (?)">?</button>
        <button id="reload-btn" class="theme-btn" type="button" aria-label="Tải lại trang" title="Tải lại trang"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.6-5.9"/><path d="M20 4v5h-5"/></svg></button>
        <button id="settings-btn" class="theme-btn" type="button" aria-label="Cài đặt" title="Cài đặt"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-gear"/></svg></button>
        <button id="theme-btn" class="theme-btn" type="button" aria-label="Đổi giao diện sáng/tối" title="Đổi giao diện sáng/tối">
          <svg class="i-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>
          <svg class="i-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
        </button>
      </div>
    </header>`;

  const dialogs = `
<dialog id="settings" aria-labelledby="st-title">
  <div class="dlg-inner">
    <button id="set-close" class="dlg-close" type="button" aria-label="Đóng">&times;</button>
    <h3 id="st-title">Cài đặt</h3>
    <div class="set-head">
      <div class="hint">Tự lưu trong trình duyệt này, áp dụng cho mọi trang.</div>
      <button id="set-reset" class="btn secondary small" type="button">Đặt lại mặc định</button>
    </div>

    <details id="set-acc-voice" class="wf-acc set-acc" name="set-acc" open>
      <summary><span class="wf-acc-t">Giọng đọc</span><span id="set-acc-voice-s" class="wf-acc-s"></span></summary>
      <div class="set-body">
        <div class="fgroup"><span class="flabel" id="set-gender-l">Giọng mặc định</span>
          <div id="set-gender" class="seg" role="radiogroup" aria-labelledby="set-gender-l">
            <label><input type="radio" name="set-gender" value="Female"><span>Giọng nữ</span></label>
            <label><input type="radio" name="set-gender" value="Male"><span>Giọng nam</span></label>
            <label><input type="radio" name="set-gender" value="Auto"><span>Tự nhận dạng</span></label>
          </div>
          <div class="hint">Tự nhận dạng: nghe người nói trong video gốc để chọn nữ hay nam; không chắc thì dùng nữ/nam gần nhất bạn chọn.</div>
        </div>
        <label class="e-field">Tốc độ đọc <b id="set-rate-l">0%</b>
          <input id="set-rate" type="range" min="-30" max="30" step="5" value="0" autocomplete="off">
        </label>
        <div class="hint">Giọng đọc luôn có biểu cảm: mỗi dòng lời thoại được gắn nhãn cảm xúc (vui, buồn, giận, ngạc nhiên, thì thầm...) và giọng chỉnh tốc độ, cao độ, âm lượng theo nhãn. Nhãn do DeepSeek gắn, mất thêm vài lượt hỏi mỗi video (bản đã gắn được lưu cạnh video); DeepSeek chưa bật thì đoán theo dấu câu. Hiệu ứng nhẹ.</div>
        <div class="fgroup"><span class="flabel">Giọng cho từng ngôn ngữ</span>
          <div class="hint">Để "Mặc định" thì dùng giọng ghi tên trong ô. Bấm loa để nghe thử.</div>
        </div>
        <div class="fgroup"><label class="flabel" for="set-sample">Văn bản nghe thử</label>
          <textarea id="set-sample" class="text-input" rows="4" maxlength="6000" spellcheck="false" autocomplete="off" placeholder="Dán vài dòng lời thoại để nghe giọng đọc đúng nội dung của bạn"></textarea>
          <div class="hint">Để trống thì loa đọc một câu mẫu. Có chữ thì loa đọc chữ này (mỗi dòng đọc riêng như lúc lồng tiếng); số thứ tự dòng và mốc thời gian .srt tự bỏ, chỉ đọc khoảng 1200 ký tự đầu. Văn bản chỉ nhớ trên trình duyệt này.</div>
        </div>
        <div id="set-voices" class="set-voices"></div>
        <button id="set-voices-more" class="btn secondary small" type="button" aria-expanded="false" hidden></button>
        <div id="set-voices-note" class="hint"></div>
      </div>
    </details>

    <details id="set-acc-out" class="wf-acc set-acc" name="set-acc">
      <summary><span class="wf-acc-t">Đầu ra mặc định</span><span id="set-acc-out-s" class="wf-acc-s"></span></summary>
      <div class="set-body">
        <div class="fgroup"><span class="flabel" id="set-langs-l">Ngôn ngữ lồng tiếng và phụ đề</span>
          <div id="set-langs" class="seg" role="group" aria-labelledby="set-langs-l"></div>
        </div>
        <label class="check"><input id="set-render" type="checkbox" autocomplete="off"> Xuất video có tiếng lồng</label>
        <label class="check"><input id="set-srt" type="checkbox" autocomplete="off"> Xuất file phụ đề .srt cho từng ngôn ngữ</label>
        <label class="check"><input id="set-fbsrt" type="checkbox" autocomplete="off"> Đặt tên .srt theo chuẩn Facebook (ten.vi_VN.srt)</label>
        <details class="ai-more"><summary>Vì sao cần tên kiểu Facebook</summary>
          <p class="hint">Facebook chỉ nhận phụ đề khi tên file có dạng <b>tên.ngôn ngữ_QUỐC GIA.srt</b>, ngôn ngữ viết thường, quốc gia viết hoa. Một số mã (ví dụ tiếng Ả Rập, Bồ Đào Nha) nên thử upload để chắc chắn.</p>
        </details>
        <label class="check"><input id="set-burn" type="checkbox" autocomplete="off"> Phụ đề cứng, in lên hình (cần ffmpeg có libass)</label>
      </div>
    </details>

    <details id="set-acc-tr" class="wf-acc set-acc" name="set-acc">
      <summary><span class="wf-acc-t">Dịch</span><span id="set-acc-tr-s" class="wf-acc-s"></span></summary>
      <div class="set-body">
        <label class="e-field">Thể loại nội dung
          <select id="set-genre" autocomplete="off"></select>
        </label>
        <label class="e-field">Ghi chú riêng cho kênh (tuỳ chọn)
          <textarea id="set-note" rows="2" maxlength="300" placeholder="Ví dụ: xưng hô &quot;mình&quot; và &quot;các bạn&quot;, giữ nguyên tên nhân vật" autocomplete="off"></textarea>
        </label>
        <div class="hint">Thể loại và ghi chú chỉ có tác dụng khi dịch bằng AI, Google Translate bỏ qua. Key và model quản lý ở trang <a href="ai.html">AI dịch</a>.</div>
        <div id="ai-note" class="hint" aria-live="polite"></div>
      </div>
    </details>

    <details id="set-acc-sub" class="wf-acc set-acc" name="set-acc">
      <summary><span class="wf-acc-t">Kiểu phụ đề cứng</span><span id="set-acc-sub-s" class="wf-acc-s"></span></summary>
      <div class="set-body">
        <div id="ss-preview" class="ss-preview" aria-hidden="true"><span id="ss-sample">Xin chào các bạn, phụ đề mẫu</span></div>
        <div class="ss-grid">
          <label class="e-field">Font
            <select id="ss-font" autocomplete="off"></select>
          </label>
          <label class="e-field">Cỡ chữ <b id="ss-size-l"></b>
            <input id="ss-size" type="range" min="3" max="10" step="0.5" autocomplete="off">
          </label>
          <label class="e-field">Màu chữ
            <input id="ss-color" type="color" autocomplete="off">
          </label>
          <label class="e-field">Màu viền
            <input id="ss-outline-color" type="color" autocomplete="off">
          </label>
          <label class="e-field">Độ dày viền <b id="ss-outline-l"></b>
            <input id="ss-outline" type="range" min="0" max="6" step="0.5" autocomplete="off">
          </label>
          <label class="e-field">Khoảng cách mép <b id="ss-margin-l"></b>
            <input id="ss-margin" type="range" min="0" max="30" step="1" autocomplete="off">
          </label>
        </div>
        <div class="fgroup"><span class="flabel" id="ss-pos-l">Vị trí</span>
          <div id="ss-pos" class="seg" role="radiogroup" aria-labelledby="ss-pos-l">
            <label><input type="radio" name="ss-pos" value="top"><span>Trên</span></label>
            <label><input type="radio" name="ss-pos" value="middle"><span>Giữa</span></label>
            <label><input type="radio" name="ss-pos" value="bottom"><span>Dưới</span></label>
          </div>
        </div>
        <label class="check"><input id="ss-bold" type="checkbox" autocomplete="off"> Chữ đậm</label>
        <label class="check"><input id="ss-box" type="checkbox" autocomplete="off"> Nền hộp phía sau chữ</label>
        <div id="ss-box-opts" class="ss-grid">
          <label class="e-field">Màu nền
            <input id="ss-box-color" type="color" autocomplete="off">
          </label>
          <label class="e-field">Độ đậm nền <b id="ss-box-opacity-l"></b>
            <input id="ss-box-opacity" type="range" min="0.1" max="1" step="0.05" autocomplete="off">
          </label>
        </div>
        <div id="ss-note" class="hint"></div>
      </div>
    </details>

    <details id="set-acc-acct" class="wf-acc set-acc" name="set-acc">
      <summary><span class="wf-acc-t">Đăng nhập và tải video</span><span class="wf-acc-s">Cookie, snapwc.com</span></summary>
      <div class="set-body">
        <div class="fgroup"><span class="flabel">Cookie đăng nhập</span>
          <div class="hint">Cần cho YouTube ("xác minh không phải bot") và Douyin. Chỉ dùng <b>tài khoản phụ</b>; cookie chỉ nằm trên máy này.</div>
        </div>
        <details class="ai-more"><summary>Cách lấy cookie</summary>
          <p class="hint">Chọn <b>một</b> file cookies.txt (định dạng Netscape, xuất bằng tiện ích như Get cookies.txt LOCALLY), AutoReup tự tách theo nền tảng và không gửi đi đâu. Với Bilibili, Douyin, TikTok có thể bấm <b>Đăng nhập</b> ở từng hàng bên dưới: AutoReup mở một cửa sổ trình duyệt riêng để bạn đăng nhập rồi tự lấy cookie.</p>
        </details>
        <div class="set-actions">
          <label class="btn secondary small" for="ck-file">Chọn file cookies.txt</label>
          <input id="ck-file" type="file" accept=".txt,text/plain" hidden>
          <button id="ck-login-cancel" class="btn secondary small" type="button" hidden>Huỷ đăng nhập</button>
        </div>
        <div id="ck-note" class="hint" aria-live="polite"></div>
        <div id="ck-login-note" class="hint" aria-live="polite"></div>
        <div id="ck-list" class="dd-list"></div>

        <div class="fgroup set-sub"><span class="flabel">Tải Bilibili qua snapwc.com</span>
          <label class="check"><input id="sw-snap" type="checkbox"> Ưu tiên tải Bilibili qua snapwc.com</label>
          <div id="sw-snap-note" class="hint" aria-live="polite"></div>
        </div>
        <details class="ai-more"><summary>snapwc.com làm gì</summary>
          <p class="hint">Bilibili hay ghìm hoặc cắt luồng tải trực tiếp. Khi bật, AutoReup dùng dịch vụ ngoài snapwc.com (qua một cửa sổ trình duyệt riêng) để lấy một file mp4 gộp sẵn hình và tiếng; bản 1080 trực tiếp vẫn được thử trước nếu có. Link video được gửi cho dịch vụ này. Lỗi hoặc gặp captcha thì tự quay về tải trực tiếp.</p>
        </details>
        <div class="lib-quick">
          <span class="hint">Mở nhanh:</span>
          <a class="btn secondary small" href="https://snapwc.com/vi/bilibili" target="_blank" rel="noopener noreferrer">Bilibili</a>
          <a class="btn secondary small" href="https://snapwc.com/vi/youtube-v2" target="_blank" rel="noopener noreferrer">YouTube</a>
          <a class="btn secondary small" href="https://snapwc.com/vi/facebook" target="_blank" rel="noopener noreferrer">Facebook</a>
        </div>
      </div>
    </details>

    <details id="set-acc-sys" class="wf-acc set-acc" name="set-acc">
      <summary><span class="wf-acc-t">Hệ thống</span><span class="wf-acc-s">Thông báo, sao lưu, dữ liệu</span></summary>
      <div class="set-body">
        <label class="check"><input id="set-notify" type="checkbox" autocomplete="off"> Báo khi quy trình hoặc lưu kênh xong / lỗi</label>
        <div id="set-notify-note" class="hint"></div>
        <div class="fgroup set-sub"><span class="flabel">Sao lưu cấu hình</span>
          <div class="hint">Kênh đã lưu, quy trình, lịch, cấu hình Studio và cài đặt này vào một file. Không gồm cookie, khoá API, video.</div>
        </div>
        <div class="set-actions">
          <button id="bk-export" class="btn secondary small" type="button">Tải bản sao lưu</button>
          <label class="btn secondary small sw-file">Khôi phục từ file<input id="bk-file" type="file" accept=".json,application/json" hidden></label>
        </div>
        <div id="bk-note" class="hint" aria-live="polite"></div>
        <div class="hint">Dung lượng, xoá file lồng tiếng/chỉnh sửa, mô hình giọng nói và logo nằm ở tab <a href="library.html">Kho</a>.</div>
      </div>
    </details>
  </div>
</dialog>


<div id="toast" role="status" popover="manual"></div>`;

  // Đồng bộ chèn (các script sau gắn listener vào #theme-btn, #settings-btn ngay lúc nạp)
  document.currentScript.insertAdjacentHTML("beforebegin", sidebar + topbar);
  document.body.insertAdjacentHTML("beforeend", dialogs);

  // Màn hẹp: thanh tab đáy cuộn ngang (13 mục không nhét vừa một hàng), nên đưa mục đang mở vào GIỮA thanh; trình duyệt không tự làm việc này.
  // Tính bằng scrollLeft của chính thanh tab (không dùng scrollIntoView: nó có thể kéo cả trang). Chạy lại khi xoay màn hình hoặc đổi cỡ cửa sổ.
  const canGiuaTab = () => {
    const bar = document.querySelector(".sidebar .tabs");
    const on = bar && bar.querySelector('.tab[aria-current="page"]');
    if (!bar || !on || bar.scrollWidth <= bar.clientWidth) return;
    bar.scrollLeft = Math.max(0, on.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2);
  };
  requestAnimationFrame(canGiuaTab);
  window.addEventListener("resize", canGiuaTab);

  // Khung "Tác vụ nền" nổi ở góc phải dưới (js/shared/activity.js)
  document.addEventListener("DOMContentLoaded", () => {
    // backup.js: nút sao lưu/khôi phục trong Cài đặt; shortcuts.js: phím tắt toàn trang
    const nap = ["js/shared/activity.js", "js/shared/backup.js", "js/shared/shortcuts.js", "js/shared/loi-ai-web.js"];
    if (document.body.dataset.tier === "xu_ly") nap.push("js/shared/xu-ly-head.js");   // tiêu đề, dải Kho → Đang xử lý → Thành phẩm → Studio và ba tab
    for (const src of nap) {
      const s = document.createElement("script");
      s.src = src;
      document.body.appendChild(s);
    }
  });

  // Firebase: chỉ khi server đã bật đồng bộ (data/firebase.json) mới hiện chip và nạp module lắng nghe thời gian thực
  document.addEventListener("DOMContentLoaded", async () => {
    try {
      const res = await fetch("/api/firebase");
      if (!res.ok) return;
      const d = await res.json();
      if (!d.enabled) return;
      window.arFirebase = { root: d.root, may: d.may };
      document.getElementById("top-fb").hidden = false;
      const s = document.createElement("script");
      s.type = "module";
      s.src = "js/shared/firebase-live.js";
      document.body.appendChild(s);
    } catch {
      /* không có /api/firebase (bản cũ) hoặc ngoại tuyến: bỏ qua */
    }
  });

  // Số việc lịch đang bật của mỗi tầng ở tiêu đề nhóm; tầng đang chạy việc thì có chấm. Lỗi thì bỏ qua, thanh bên vẫn dùng được
  document.addEventListener("DOMContentLoaded", async () => {
    try {
      const res = await fetch("/api/tang");
      if (!res.ok) return;
      for (const t of await res.json()) {
        const c = document.querySelector(`.tier[data-tier-id="${t.tang}"] .tier-c`);
        if (!c) continue;
        const bat = t.viec.filter((v) => v.bat).length;
        c.hidden = !bat && !t.dang_chay;
        c.textContent = t.dang_chay ? "Đang chạy" : `${bat} lịch`;
        c.dataset.busy = t.dang_chay ? "1" : "0";
        c.title = `${bat}/${t.viec.length} việc lịch của tầng đang bật`;
      }
    } catch {
      /* bản cũ chưa có /api/tang hoặc ngoại tuyến: bỏ qua */
    }
  });

  // Ctrl+K (hoặc "/") nhảy tới ô tìm; trên trang Kho thì tìm ngay tại chỗ
  document.addEventListener("keydown", (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((e.target.tagName || "")) || e.target.isContentEditable;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" || (e.key === "/" && !typing)) {
      e.preventDefault();
      const q = document.getElementById("top-q");
      if (q) q.focus();
    }
  });

  // Hàng tab của trang (Kho, AI dịch, Nội dung) cuộn ngang ở màn hẹp: khi còn tab nằm ngoài mép phải thì đánh dấu `can-scroll-end` để CSS làm mờ mép phải,
  // báo cho người dùng biết còn tab chưa thấy (trước đây các tab xuống hàng nên luôn nhìn thấy hết). Hết chỗ cuộn thì bỏ dấu để tab cuối không bị mờ.
  document.addEventListener("DOMContentLoaded", () => {
    for (const el of document.querySelectorAll(".lib-tabs")) {
      const capNhat = () => el.classList.toggle("can-scroll-end", el.scrollWidth - el.clientWidth > 4 && el.scrollLeft + el.clientWidth < el.scrollWidth - 4);
      el.addEventListener("scroll", capNhat, { passive: true });
      window.addEventListener("resize", capNhat);
      new MutationObserver(capNhat).observe(el, { childList: true, subtree: true, characterData: true });   // số đếm trên tab đổi làm tab rộng ra
      capNhat();
    }
  });

  // Trạng thái máy chủ và dung lượng Kho (đọc nhẹ, lỗi thì chỉ báo "ngoại tuyến", không làm hỏng trang)
  document.addEventListener("DOMContentLoaded", async () => {
    const st = document.getElementById("top-status");
    const stT = document.getElementById("top-status-t");
    try {
      // Endpoint tóm tắt (số video + dung lượng): không kéo cả danh sách Kho ở mỗi lần đổi trang
      const res = await fetch("/api/library/summary");
      st.dataset.state = res.ok || res.status === 503 ? "ok" : "off";
      stT.textContent = res.ok || res.status === 503 ? "Máy chủ cục bộ" : "Máy chủ lỗi";
      if (!res.ok) return;
      const d = await res.json();
      const b = d.bytes || 0;
      document.getElementById("side-storage").textContent = b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : b >= 1e6 ? Math.round(b / 1e6) + " MB" : Math.max(b ? 1 : 0, Math.round(b / 1e3)) + " KB";
      document.getElementById("side-storage-sub").textContent = (d.count || 0) + " video trong Kho";
    } catch {
      st.dataset.state = "off";
      stT.textContent = "Ngoại tuyến";
    }
  });
})();
