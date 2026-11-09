/* Khung trình chỉnh sửa (#edit-panel): chèn thay cho <div id="edit-panel-slot"> trong trang.
   Trang Quy trình nhúng khung này vào kết quả quy trình (xem wfMountEditor); trang Chỉnh sửa hiện nó trực tiếp. */
(function () {
  const slot = document.getElementById("edit-panel-slot");
  if (!slot) return;
  slot.outerHTML = `
<div id="edit-panel">
  <div id="e-off" class="error">Chỉnh sửa video chỉ dùng khi chạy trên máy cá nhân và đã cài ffmpeg.</div>
  <div id="e-form">
    <div class="ed-toolbar">
      <span class="ed-lab">Nguồn</span>
      <button id="ed-src-analysis" class="btn secondary small" type="button"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-link"/></svg>Video vừa lấy thông tin</button>
      <label class="btn secondary small ed-file"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-upload"/></svg>Tải file lên<input id="e-file" type="file" accept="video/*,audio/*,.mkv,.m4a,.aac,.flac"></label>
      <button id="ed-src-library" class="btn secondary small ed-page-only" type="button"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-archive"/></svg>Chọn từ Kho</button>
      <button id="ed-src-subs" class="btn secondary small" type="button"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-captions"/></svg>Chỉ phụ đề</button>
      <span id="ed-source-info" class="hint"></span>
    </div>
    <div id="ed-edited" class="ed-edited ed-page-only" hidden>
      <span id="ed-edited-text"></span>
      <a id="ed-edited-product" class="btn secondary small" hidden>Xem bản đã lưu trong Kho</a>
      <button id="ed-edited-reset" class="btn secondary small" type="button" title="Bỏ thông số của lần chỉnh sửa trước và dấu đã chỉnh sửa">Bỏ thông số cũ</button>
    </div>

    <div class="ed-main">
      <div class="ed-stage">
        <div id="pv-wrap" class="pv-wrap">
          <video id="pv-video" playsinline preload="metadata"></video>
          <img id="pv-logo" class="pv-logo" alt="" draggable="false">
          <img id="pv-wm" class="pv-logo" alt="" draggable="false">
          <div id="pv-regions" class="pv-regions"></div>
          <div id="pv-sub" class="pv-sub"></div>
          <div id="pv-empty" class="pv-empty">Chọn nguồn để bắt đầu</div>
        </div>
        <audio id="pv-audio" preload="auto"></audio>
        <div class="pv-controls">
          <button id="pv-play" class="btn small" type="button" aria-label="Phát / tạm dừng (phím cách)">▶</button>
          <button id="pv-mute" class="btn secondary small" type="button" aria-pressed="false" title="Tắt/bật tiếng (phím M)">🔊</button>
          <span id="pv-time" class="pv-time">0:00.0 / 0:00.0</span>
          <span class="spacer"></span>
          <button id="ed-in" class="btn secondary small" type="button" title="Lấy vị trí hiện tại làm điểm đầu (phím I)"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 4v16M8 12h10"/></svg>Điểm đầu</button>
          <button id="ed-out" class="btn secondary small" type="button" title="Lấy vị trí hiện tại làm điểm cuối (phím O)">Điểm cuối<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M16 4v16M16 12H6"/></svg></button>
        </div>
      </div>

      <div class="ed-side">
        <details class="ed-sec" name="ed-acc" open>
          <summary><span class="ed-sec-ico"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-scissors"/></svg></span><span class="ed-sec-t"><b>Đoạn cắt &amp; âm thanh</b><small>Chọn đoạn video, giữ hoặc bỏ tiếng</small></span></summary>
          <div class="ed-range">Từ <b id="e-start-l">0:00.0</b> đến <b id="e-end-l">0:00.0</b> · dài <b id="e-len">0:00.0</b></div>
          <label id="e-audio-wrap" class="e-field">Âm thanh của video
            <select id="e-audio" autocomplete="off"></select>
          </label>
          <label class="check"><input id="e-mute" type="checkbox" autocomplete="off"> Bỏ âm thanh (xuất video không có tiếng)</label>
          <label class="check"><input id="e-precise" type="checkbox" autocomplete="off"> Cắt chính xác từng khung hình (chậm hơn)</label>
        </details>

        <details id="ed-platform" class="ed-sec" name="ed-acc">
          <summary><span class="ed-sec-ico"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-film"/></svg></span><span class="ed-sec-t"><b>Khung hình &amp; nền tảng</b><small>Xuất cho YouTube, Reels hoặc giữ nguyên</small></span></summary>
          <label id="e-fit-wrap" class="e-field">Khi khác tỉ lệ với video gốc
            <select id="e-fit" autocomplete="off">
              <option value="blur">Giữ đủ hình trên nền mờ</option>
              <option value="crop">Cắt giữa, lấp đầy khung</option>
              <option value="pad">Viền đen</option>
            </select>
          </label>
          <div class="e-field">Giới hạn độ dài (tính từ điểm đầu)
            <div class="e-qlen" role="group" aria-label="Giới hạn độ dài">
              <button class="btn secondary small" type="button" data-len="30">30 giây</button>
              <button class="btn secondary small" type="button" data-len="60">60 giây</button>
              <button class="btn secondary small" type="button" data-len="90">90 giây</button>
              <button class="btn secondary small" type="button" data-len="0">Cả video</button>
            </div>
          </div>
          <label id="e-split-wrap" class="e-field">Chia thành nhiều phần (đăng nhiều tập)
            <select id="e-split" autocomplete="off">
              <option value="">Không chia</option>
              <option value="30">Mỗi phần tối đa 30 giây</option>
              <option value="60">Mỗi phần tối đa 60 giây</option>
              <option value="90">Mỗi phần tối đa 90 giây (Reels)</option>
              <option value="180">Mỗi phần tối đa 3 phút</option>
            </select>
          </label>
          <div id="e-format-note" class="hint"></div>
        </details>

        <details class="ed-sec" name="ed-acc">
          <summary><span class="ed-sec-ico"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-eraser"/></svg></span><span class="ed-sec-t"><b>Xoá chữ &amp; logo gốc</b><small>Làm mờ hoặc che phụ đề, logo có sẵn</small></span></summary>
          <div class="hint">Làm mờ hoặc che phụ đề, logo có sẵn trong hình. Kéo khung trên video để đặt vùng, kéo góc để đổi cỡ. Mặc định áp dụng cả clip; đặt "Từ / Đến" để mỗi đoạn che một chỗ khác nhau.</div>
          <div class="e-reg-add">
            <button id="e-reg-auto" class="btn small" type="button" title="Xem vài khung hình mẫu để đoán vị trí phụ đề cứng và logo"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-wand"/></svg>Tự nhận diện</button>
            <button id="e-reg-sub" class="btn secondary small" type="button"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-plus"/></svg>Vùng phụ đề</button>
            <button id="e-reg-logo" class="btn secondary small" type="button"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-plus"/></svg>Vùng logo</button>
            <button id="e-reg-obj" class="btn secondary small" type="button" title="Khoanh một vật thể bất kỳ rồi để máy bám theo và che theo nó"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-plus"/></svg>Vật thể (theo dõi)</button>
          </div>
          <div id="e-reg-list"></div>
          <div id="e-reg-saverow" class="e-reg-add" hidden>
            <button id="e-reg-save" class="btn secondary small" type="button" title="Lưu các vùng đã theo dõi vật thể làm thông số riêng của video này trong Kho: chỉnh sửa tự động của quy trình (chạy tay hay theo lịch) sẽ che chúng khi chạy đúng video này">Lưu vùng theo vật thể cho video này</button>
            <button id="e-reg-unsave" class="btn secondary small" type="button" hidden title="Xoá các vùng theo vật thể đã lưu cho video này">Xoá vùng đã lưu</button>
          </div>
          <div id="e-reg-saved" class="hint"></div>
          <div id="e-reg-note" class="hint"></div>
        </details>

        <details class="ed-sec" name="ed-acc">
          <summary><span class="ed-sec-ico"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-captions"/></svg></span><span class="ed-sec-t"><b>Phụ đề</b><small>Lấy, sửa và thêm phụ đề vào video</small></span></summary>
          <label class="e-field">Nguồn phụ đề
            <select id="e-sub-src" autocomplete="off">
              <option value="none">Không dùng phụ đề</option>
              <option value="vi">Tiếng Việt (có sẵn hoặc dịch máy)</option>
              <option value="src">Bản gốc của video</option>
              <option value="stt">Nhận dạng giọng nói (tự động)</option>
              <option value="file">File của tôi (.srt / .vtt)</option>
            </select>
          </label>
          <input id="e-sub-file" type="file" accept=".srt,.vtt,text/vtt,application/x-subrip">
          <button id="e-sub-load" class="btn small" type="button"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-captions"/></svg>Lấy phụ đề</button>
          <div id="e-sub-info" class="hint"></div>
          <div id="e-ct" hidden>
            <div class="e-ct-row">
              <input id="e-ct-find" class="text-input" type="text" placeholder="Tìm" aria-label="Tìm chữ trong phụ đề" autocomplete="off">
              <input id="e-ct-repl" class="text-input" type="text" placeholder="Thay bằng" aria-label="Thay bằng" autocomplete="off">
              <button id="e-ct-replace" class="btn secondary small" type="button"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-refresh"/></svg>Thay tất cả</button>
            </div>
            <div class="e-ct-row">
              <input id="e-ct-shift" class="text-input" type="number" step="0.1" value="0" aria-label="Dời mốc thời gian (giây)" title="Dời mốc của mọi dòng (giây, âm là sớm hơn)">
              <button id="e-ct-shift-btn" class="btn secondary small" type="button">Dời mốc cả bản</button>
              <button id="e-ct-norm" class="btn secondary small" type="button" title="Bỏ khoảng trắng thừa, viết hoa chữ đầu dòng"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-wand"/></svg>Chuẩn hoá</button>
              <button id="e-ct-undo" class="btn secondary small" type="button" disabled>Hoàn tác</button>
            </div>
          </div>
          <div id="e-cue-editor">
            <label class="e-field">Chữ của dòng đang chọn
              <textarea id="e-cue-text" rows="2" maxlength="300"></textarea>
            </label>
            <div class="e-pair">
              <label class="e-field">Bắt đầu (giây) <input id="e-cue-start" class="text-input" type="number" min="0" step="0.1"></label>
              <label class="e-field">Dài (giây) <input id="e-cue-dur" class="text-input" type="number" min="0.2" step="0.1"></label>
            </div>
            <button id="e-cue-split" class="btn secondary small" type="button" title="Tách dòng tại vị trí con trỏ trong ô chữ"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-scissors"/></svg>Tách</button>
            <button id="e-cue-merge" class="btn secondary small" type="button" title="Gộp với dòng kế tiếp"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-link"/></svg>Gộp với dòng sau</button>
            <button id="e-cue-del" class="btn secondary small" type="button" aria-label="Xoá dòng này" title="Xoá dòng này"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-trash"/></svg></button>
          </div>
          <button id="e-cue-add" class="btn secondary small" type="button" aria-label="Thêm dòng tại vị trí đang xem" title="Thêm dòng tại vị trí đang xem"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-plus"/></svg></button>
          <div class="e-radios" role="radiogroup" aria-label="Cách dùng phụ đề">
            <label><input type="radio" name="e-submode" value="soft" checked autocomplete="off"> Phụ đề mềm, bật/tắt khi xem</label>
            <label><input type="radio" name="e-submode" value="burn" autocomplete="off"> Phụ đề cứng, in lên hình (không tắt được)</label>
            <label><input type="radio" name="e-submode" value="file" autocomplete="off"> Xuất file .srt riêng</label>
          </div>
          <div id="e-burn-note" class="hint"></div>
          <div id="e-burn-pos" class="ed-burnpos" hidden>
            <div class="wf-head"><span class="flabel" id="e-subpos-l">Vị trí phụ đề trên hình</span>
              <div class="seg" role="radiogroup" aria-labelledby="e-subpos-l">
                <label><input type="radio" name="e-subpos" value="top" autocomplete="off"><span>Trên</span></label>
                <label><input type="radio" name="e-subpos" value="middle" autocomplete="off"><span>Giữa</span></label>
                <label><input type="radio" name="e-subpos" value="bottom" autocomplete="off"><span>Dưới</span></label>
              </div>
            </div>
            <label class="e-field">Cách mép <b id="e-subm-l">6%</b>
              <input id="e-subm" type="range" min="0" max="30" step="1" autocomplete="off">
            </label>
            <div class="hint">Xem trước ngay trên khung video. Dùng chung kiểu phụ đề cứng của Cài đặt, nên các lần xuất khác cũng theo vị trí này.</div>
          </div>
        </details>

        <details class="ed-sec" name="ed-acc">
          <summary><span class="ed-sec-ico"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-image"/></svg></span><span class="ed-sec-t"><b>Logo của bạn</b><small>Chèn logo, kéo để đặt vị trí</small></span></summary>
          <div id="e-logo-saved" class="hint" hidden>Đang dùng logo đã lưu (tự thêm vào mọi video). Tải ảnh khác để thay.</div>
          <input id="e-logo-file" type="file" accept="image/png,image/jpeg,image/webp" aria-label="Tải logo (lưu làm mặc định)">
          <div class="hint">Tải một lần, logo được lưu và lần sau tự dùng lại.</div>
          <div id="e-logo-opts">
            <div class="hint">Kéo logo trên khung xem trước để đặt vị trí.</div>
            <label class="e-field">Kích thước <b id="e-logo-size-l">15%</b>
              <input id="e-logo-size" type="range" min="5" max="40" step="1" value="15" autocomplete="off">
            </label>
            <label class="e-field">Độ đậm <b id="e-logo-op-l">100%</b>
              <input id="e-logo-op" type="range" min="10" max="100" step="5" value="100" autocomplete="off">
            </label>
            <button id="e-logo-clear" class="btn secondary small" type="button" aria-label="Bỏ logo khỏi video này" title="Bỏ logo khỏi video này"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-x"/></svg></button>
            <button id="e-logo-forget" class="btn secondary small" type="button" aria-label="Xoá logo đã lưu" title="Xoá logo đã lưu" hidden><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-trash"/></svg></button>
          </div>
        </details>

        <details class="ed-sec" name="ed-acc">
          <summary><span class="ed-sec-ico"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-captions"/></svg></span><span class="ed-sec-t"><b>Chữ watermark</b><small>Tên kênh hoặc dòng chữ in lên video</small></span></summary>
          <label class="e-field">Nội dung
            <input id="e-wm-text" class="text-input" type="text" maxlength="80" placeholder="Ví dụ: @tên_kênh" autocomplete="off">
          </label>
          <div id="e-wm-opts" hidden>
            <div class="hint">Kéo chữ trên khung xem trước để đặt vị trí. Chỉ áp dụng khi xuất mp4.</div>
            <label class="e-field">Font
              <select id="e-wm-font" autocomplete="off"></select>
            </label>
            <div class="e-pair">
              <label class="e-field">Màu chữ <input id="e-wm-color" type="color" value="#ffffff" autocomplete="off"></label>
              <label class="e-field">Màu viền <input id="e-wm-outline" type="color" value="#000000" autocomplete="off"></label>
            </div>
            <label class="check"><input id="e-wm-bold" type="checkbox" checked autocomplete="off"> Chữ đậm</label>
            <label class="e-field">Kích thước <b id="e-wm-size-l">25%</b>
              <input id="e-wm-size" type="range" min="8" max="70" step="1" value="25" autocomplete="off">
            </label>
            <label class="e-field">Độ đậm <b id="e-wm-op-l">80%</b>
              <input id="e-wm-op" type="range" min="10" max="100" step="5" value="80" autocomplete="off">
            </label>
          </div>
        </details>
      </div>
    </div>

    <div id="tl" class="tl" aria-label="Timeline">
      <div class="tl-row"><div class="tl-label"></div><div id="tl-ruler" class="tl-lane tl-ruler"></div></div>
      <div class="tl-row"><div class="tl-label">Video</div><div id="tl-video" class="tl-lane"></div></div>
      <div class="tl-row"><div class="tl-label">Âm thanh</div><div id="tl-audio" class="tl-lane"></div></div>
      <div class="tl-row"><div class="tl-label">Phụ đề</div><div id="tl-subs" class="tl-lane"></div></div>
      <div class="tl-overlay"><div id="tl-playhead" class="tl-playhead"></div></div>
    </div>

    <div class="ed-dock">
      <div class="ed-export">
        <label class="e-field">Xuất ra
          <select id="e-output" autocomplete="off">
            <option value="mp4">Video mp4</option>
            <option value="mp3">Chỉ âm thanh mp3</option>
            <option value="m4a">Chỉ âm thanh m4a</option>
          </select>
        </label>
        <label class="e-field">Xuất theo dạng xem
          <select id="e-format" autocomplete="off">
            <option value="original">Giữ nguyên khung hình</option>
            <option value="youtube">YouTube · ngang 16:9 (1920×1080)</option>
            <option value="reels">Facebook Reels · YouTube Shorts · dọc 9:16 (1080×1920)</option>
            <option value="square">Vuông 1:1 (1080×1080)</option>
          </select>
          <span id="e-out-res" class="hint"></span>
        </label>
        <label class="e-field grow">Tên file (không cần đuôi)
          <input id="e-name" class="text-input" type="text" maxlength="150" autocomplete="off">
        </label>
        <button id="e-run" class="btn lg" type="button"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-download"/></svg>Xuất</button>
        <button id="e-cancel" class="btn secondary" type="button" aria-label="Huỷ" title="Huỷ"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-x"/></svg></button>
      </div>
      <label id="e-save-lib-wrap" class="check ed-page-only" hidden><input id="e-save-lib" type="checkbox" checked autocomplete="off"> Lưu bản xuất vào Kho (thành phẩm "Chỉnh sửa", thay bản lần trước)</label>
      <div id="e-pbar" class="pbar" role="progressbar" aria-label="Tiến trình xuất" aria-busy="true" hidden>
        <div class="pbar-track"><div class="pbar-fill"></div></div>
        <div class="pbar-label hint" aria-live="polite"></div>
      </div>
    </div>
    <div id="e-error" class="error" role="alert"></div>
    <dialog id="ed-lib-dlg" class="ed-lib-dlg ed-page-only" aria-labelledby="ed-lib-title">
      <div class="dlg-inner">
        <button id="ed-lib-close" class="dlg-close" type="button" aria-label="Đóng">&times;</button>
        <h3 id="ed-lib-title">Chọn video từ Kho</h3>
        <input id="ed-lib-q" class="text-input" type="search" placeholder="Tìm theo tiêu đề hoặc kênh" aria-label="Tìm video trong Kho" autocomplete="off">
        <div id="ed-lib-list" class="ed-lib-list"></div>
        <div id="ed-lib-note" class="hint" aria-live="polite"></div>
      </div>
    </dialog>
    <div id="e-result" class="e-sec">
      <h4>Hoàn tất</h4>
      <div class="result-actions">
        <a id="e-dl" class="dl">Tải kết quả</a>
        <a id="e-dl-srt" class="dl">Tải file phụ đề .srt</a>
      </div>
      <div id="e-parts" class="e-parts" hidden></div>
      <div id="e-result-info" class="hint"></div>
    </div>
  </div>
</div>`;
})();
