/* Khung dùng chung của mọi trang: thanh bên, hộp thoại Cài đặt / Dữ liệu trên máy, thông báo nhanh.
   Chèn ngay tại vị trí thẻ <script> này (đầu .app); trang chọn mục đang mở qua <body data-page="..."> */
(function () {
  const PAGES = [
    ["flow", "index.html", "Quy trình", "ui-flow"],
    ["download", "download.html", "Tải video", "ui-download"],
    ["discover", "discover.html", "Khám phá", "ui-compass"],
    ["saved", "saved.html", "Kênh đã lưu", "ui-bookmark"],
    ["edit", "edit.html", "Chỉnh sửa", "ui-scissors"],
    ["library", "library.html", "Kho", "ui-archive"],
  ];
  const page = document.body.dataset.page;
  const tabs = PAGES.map(([key, href, label, icon]) =>
    `<a class="tab" href="${href}" title="${label}"${key === page ? ' aria-current="page"' : ""}><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=3#${icon}"/></svg><span class="tab-t">${label}</span></a>`
  ).join("\n        ");

  const sidebar = `
    <aside class="sidebar">
      <a class="brand" href="index.html" aria-label="ClipNest, về trang chủ">
        <span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 24 24"><use href="img/icons.svg?v=3#ui-play"/></svg></span>
        <span class="brand-name">ClipNest</span>
      </a>
      <nav class="tabs" aria-label="Chức năng">
        ${tabs}
      </nav>
      <div class="side-foot">
        <button id="reload-btn" class="theme-btn" type="button" aria-label="Tải lại trang" title="Tải lại trang"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.6-5.9"/><path d="M20 4v5h-5"/></svg></button>
        <button id="settings-btn" class="theme-btn" type="button" aria-label="Cài đặt" title="Cài đặt"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=3#ui-gear"/></svg></button>
        <button id="theme-btn" class="theme-btn" type="button" aria-label="Đổi giao diện sáng/tối" title="Đổi giao diện sáng/tối">
          <svg class="i-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>
          <svg class="i-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
        </button>
      </div>
    </aside>`;

  const dialogs = `
<dialog id="settings" aria-labelledby="st-title">
  <div class="dlg-inner">
    <button id="set-close" class="dlg-close" type="button" aria-label="Đóng">&times;</button>
    <h3 id="st-title">Cài đặt</h3>
    <div class="set-head">
      <div class="hint">Lưu ngay trong trình duyệt này và áp dụng cho toàn bộ trang.</div>
      <button id="set-reset" class="btn secondary small" type="button">Đặt lại mặc định</button>
    </div>

    <section class="set-sec">
      <h4>Giọng đọc</h4>
      <div class="fgroup"><span class="flabel" id="set-gender-l">Giọng mặc định</span>
        <div id="set-gender" class="seg" role="radiogroup" aria-labelledby="set-gender-l">
          <label><input type="radio" name="set-gender" value="Female"><span>Giọng nữ</span></label>
          <label><input type="radio" name="set-gender" value="Male"><span>Giọng nam</span></label>
        </div>
      </div>
      <label class="e-field">Tốc độ đọc <b id="set-rate-l">0%</b>
        <input id="set-rate" type="range" min="-30" max="30" step="5" value="0" autocomplete="off">
      </label>
      <div class="hint">Chọn giọng riêng cho từng ngôn ngữ (bỏ trống thì tự chọn theo giọng nữ/nam), bấm loa để nghe thử câu mẫu.</div>
      <div id="set-voices" class="set-voices"></div>
      <button id="set-voices-more" class="btn secondary small" type="button" aria-expanded="false" hidden></button>
      <div id="set-voices-note" class="hint"></div>
    </section>

    <section class="set-sec">
      <h4>Mặc định cho toàn trang</h4>
      <div class="fgroup"><span class="flabel" id="set-langs-l">Ngôn ngữ lồng tiếng và phụ đề</span>
        <div id="set-langs" class="seg" role="group" aria-labelledby="set-langs-l"></div>
      </div>
      <label class="check"><input id="set-render" type="checkbox" autocomplete="off"> Xuất video có tiếng lồng</label>
      <label class="check"><input id="set-srt" type="checkbox" autocomplete="off"> Xuất file phụ đề .srt cho từng ngôn ngữ</label>
      <label class="check"><input id="set-fbsrt" type="checkbox" autocomplete="off"> Đặt tên file .srt theo chuẩn Facebook (ten.vi_VN.srt, ten.en_US.srt...)</label>
      <div class="hint">Facebook chỉ nhận phụ đề khi tên file có dạng <b>tên.ngôn ngữ_QUỐC GIA.srt</b>, ngôn ngữ viết thường, quốc gia viết hoa. Một số mã (ví dụ tiếng Ả Rập, Bồ Đào Nha) nên thử upload để chắc chắn.</div>
      <label class="check"><input id="set-burn" type="checkbox" autocomplete="off"> Phụ đề cứng, in lên hình (cần ffmpeg có libass)</label>
    </section>

    <section class="set-sec" id="set-data-sec">
      <h4>Dữ liệu trên máy</h4>
      <div id="set-data-info" class="hint"></div>
      <div class="hint">Xoá file mp3, phụ đề, video lồng tiếng và file tải lên do ứng dụng tạo ra. Không xoá mô hình nhận dạng giọng nói, logo, kênh đã lưu, kho và cài đặt.</div>
      <div class="set-actions">
        <button id="set-manage" class="btn secondary small" type="button">Quản lý dữ liệu…</button>
        <button id="set-clear" class="btn secondary small" type="button"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=3#ui-trash"/></svg>Xoá file đã tạo</button>
      </div>
    </section>
  </div>
</dialog>

<dialog id="data-dlg" aria-labelledby="dd-h">
  <div class="dlg-inner">
    <button id="dd-close" class="dlg-close" type="button" aria-label="Đóng">&times;</button>
    <h3 id="dd-h">Dữ liệu trên máy</h3>
    <div id="dd-summary" class="hint"></div>
    <div id="dd-list" class="dd-list"></div>
    <div class="set-actions">
      <button id="dd-clear" class="btn secondary small" type="button">Xoá file đã tạo</button>
      <button id="dd-clear-all" class="btn secondary small" type="button">Xoá tất cả (cả mô hình, logo)</button>
    </div>
    <div class="hint">Không bao giờ xoá kênh đã lưu, kho và cài đặt.</div>
  </div>
</dialog>

<div id="toast" role="status" popover="manual"></div>`;

  document.currentScript.insertAdjacentHTML("beforebegin", sidebar);
  document.body.insertAdjacentHTML("beforeend", dialogs);
})();
