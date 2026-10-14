/* Khung chi tiết video (<dialog id="detail">) dùng ở trang Khám phá và Kênh đã lưu; thêm vào cuối <body>. */
document.body.insertAdjacentHTML("beforeend", `
<dialog id="detail" aria-labelledby="dt-title">
  <div class="dlg-inner">
    <button id="dt-close" class="dlg-close" type="button" aria-label="Đóng">&times;</button>
    <div id="dt-media" class="thumb-box">
      <img id="dt-thumb" alt="" referrerpolicy="no-referrer">
      <span id="dt-duration" class="dlg-dur"></span>
      <button id="dt-play" class="play-btn" type="button" aria-label="Phát video">&#9654;</button>
    </div>
    <div id="dt-pbar" class="pbar" role="progressbar" aria-label="Tiến trình xử lý" aria-busy="true" hidden>
        <div class="pbar-track"><div class="pbar-fill"></div></div>
        <div class="pbar-label hint" aria-live="polite"></div>
      </div>
    <h3 id="dt-title"></h3>
    <div id="dt-orig" class="hint"></div>
    <div class="meta">
      <span id="dt-platform" class="badge"></span>
      <span id="dt-meta" class="hint"></span>
    </div>
    <div id="dt-url" class="dlg-url"></div>
    <div class="dlg-quality">
      <button id="dt-quality" class="btn secondary small" type="button">Độ phân giải &amp; fps</button>
      <span id="dt-q" class="hint" aria-live="polite"></span>
    </div>
    <div id="dt-subs" class="subs">
      <button id="dt-subs-btn" class="btn secondary small" type="button">Phụ đề &amp; bản dịch</button>
      <div id="dt-subs-box">
        <div class="subs-head">
          <div class="subs-tabs" role="group" aria-label="Ngôn ngữ phụ đề">
            <button id="st-vi" class="topic" type="button" aria-pressed="true">Tiếng Việt</button>
            <button id="st-src" class="topic" type="button" aria-pressed="false">Bản gốc</button>
          </div>
          <div class="subs-tools">
            <button id="st-srt" class="btn secondary small" type="button">Tải .srt</button>
            <button id="st-copy" class="btn secondary small" type="button" aria-label="Sao chép phụ đề" title="Sao chép phụ đề"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-copy"/></svg></button>
          </div>
        </div>
        <div id="st-info" class="hint"></div>
        <div id="st-list" class="cues"></div>
      </div>
    </div>
    <div id="dt-lib" class="dlg-lib" hidden>
      <h4>Lưu vào kho</h4>
      <div class="hint">Dán <b>link tải xuống</b> (mp4) của video này: AutoReup tải đúng file đó rồi lưu vào Kho, không tự phân tích video. Sau đó quy trình chạy như bình thường.</div>
      <div class="dlg-lib-row">
        <input id="dt-link" type="url" placeholder="https://… (link tải xuống mp4)" aria-label="Link tải xuống" autocomplete="off" spellcheck="false">
        <button id="dt-link-save" class="btn" type="button">Lưu bằng link này</button>
      </div>
      <div class="dlg-lib-row">
        <a id="dt-snap" class="btn secondary small" target="_blank" rel="noopener noreferrer" hidden>Lấy link tải ở snapwc.com</a>
        <button id="dt-link-auto" class="btn secondary small" type="button">Tự động, không cần link</button>
      </div>
      <div id="dt-lib-note" class="hint" aria-live="polite"></div>
    </div>
    <div class="result-actions">
      <button id="dt-analyze" class="btn" type="button">Lấy thông tin &amp; tải</button>
      <a id="dt-open" class="btn secondary" target="_blank" rel="noopener noreferrer">Mở trên nền tảng</a>
      <button id="dt-copy" class="btn secondary" type="button" aria-label="Sao chép link" title="Sao chép link"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-link"/></svg></button>
      <button id="dt-save" class="btn secondary" type="button" aria-label="Lưu kênh" title="Lưu kênh">☆</button>
    </div>
  </div>
</dialog>`);
