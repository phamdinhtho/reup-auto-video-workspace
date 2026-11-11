// Quản lý thư viện Logo trong Kho: xem lưới ảnh tròn, tải lên logo mới (tự động cắt tròn), xem quy trình đang dùng và xoá.

let _libLogos = [];

function _esc(s) {
  if (s == null) return "";
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

async function libLogoCount() {
  try {
    const r = await fetch("/api/edit/logos");
    if (!r.ok) return;
    const d = await r.json();
    _libLogos = d.logos || [];
    const el = $("lib-count-logo");
    if (el) el.textContent = String(_libLogos.length);
  } catch {}
}

async function libLogoLoad() {
  const note = $("lib-logo-note");
  const grid = $("lib-logo-grid");
  if (!grid) return;

  grid.innerHTML = '<div class="hint">Đang tải danh sách logo...</div>';
  if (note) note.textContent = "";

  try {
    const r = await fetch("/api/edit/logos");
    if (!r.ok) throw new Error("Không tải được danh sách logo");
    const d = await r.json();
    _libLogos = d.logos || [];
    const el = $("lib-count-logo");
    if (el) el.textContent = String(_libLogos.length);
    renderLogoGrid(_libLogos);
  } catch (err) {
    grid.innerHTML = `<div class="error">${_esc(err.message || "Lỗi khi tải logo")}</div>`;
  }
}

function renderLogoGrid(logos) {
  const grid = $("lib-logo-grid");
  if (!grid) return;
  grid.innerHTML = "";

  if (!logos || !logos.length) {
    grid.innerHTML = `
      <div class="lib-logo-empty">
        <svg class="ico" viewBox="0 0 24 24" aria-hidden="true" style="width:44px;height:44px;opacity:0.4;margin-bottom:8px;">
          <use href="img/icons.svg?v=4#ui-image"/>
        </svg>
        <div style="font-size:15px;font-weight:600;margin-bottom:4px;">Chưa có logo nào trong thư viện</div>
        <div class="hint" style="max-width:420px;margin-bottom:12px;">Tải logo thương hiệu của bạn lên để tự động cắt tròn và dùng cho các quy trình dựng video.</div>
        <label class="btn small lib-logo-upload-btn">
          <svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-plus"/></svg> Tải logo đầu tiên
          <input type="file" accept="image/png,image/jpeg,image/webp" hidden onchange="libLogoUpload(this.files[0])">
        </label>
      </div>`;
    return;
  }

  for (const l of logos) {
    const card = document.createElement("div");
    card.className = "lib-logo-card";

    const dungBoi = l.dung_boi || [];
    const dangDung = dungBoi.length > 0;

    let timeStr = "";
    if (l.luc) {
      try {
        const d = new Date(l.luc);
        timeStr = `${d.getDate().toString().padStart(2, "0")}/${(d.getMonth() + 1).toString().padStart(2, "0")}/${d.getFullYear()} ${d.getHours().toString().padStart(2, "0")}:${d.getMinutes().toString().padStart(2, "0")}`;
      } catch {
        timeStr = l.luc;
      }
    }

    card.innerHTML = `
      <div class="lib-logo-thumb-wrap">
        <img class="lib-logo-img" src="/api/edit/logos/${l.id}/file" alt="${_esc(l.ten)}" loading="lazy">
      </div>
      <div class="lib-logo-info">
        <div class="lib-logo-name" title="${_esc(l.ten)}">${_esc(l.ten)}</div>
        <div class="lib-logo-meta">
          <span>${l.rong}×${l.cao} px</span>
          ${timeStr ? `<span>• ${timeStr}</span>` : ""}
        </div>
        <div class="lib-logo-badge-wrap">
          ${dangDung
            ? `<span class="lib-logo-badge is-used" title="Đang được quy trình: ${_esc(dungBoi.join(", "))} sử dụng">Đang dùng: <b>${_esc(dungBoi.join(", "))}</b></span>`
            : '<span class="lib-logo-badge is-idle">Chưa gắn quy trình</span>'
          }
        </div>
      </div>
      <div class="lib-logo-actions">
        <a class="btn secondary small" href="/api/edit/logos/${l.id}/file" target="_blank" rel="noopener noreferrer" title="Mở xem ảnh tròn kích thước gốc">
          <svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-eye"/></svg> Xem
        </a>
        <button class="btn secondary small lib-logo-del-btn" type="button" title="${dangDung ? 'Không thể xoá logo đang được quy trình sử dụng' : 'Xoá logo khỏi thư viện'}">
          <svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><use href="img/icons.svg?v=4#ui-trash"/></svg> Xoá
        </button>
      </div>
    `;

    const delBtn = card.querySelector(".lib-logo-del-btn");
    if (delBtn) {
      delBtn.addEventListener("click", () => libLogoDelete(l));
    }

    grid.appendChild(card);
  }
}

async function libLogoUpload(file) {
  if (!file) return;
  if (file.size > 10 * 1024 * 1024) {
    alert("Logo quá lớn (tối đa 10 MB).");
    return;
  }

  const note = $("lib-logo-note");
  if (note) note.textContent = `Đang tải và cắt tròn logo «${file.name}»...`;

  try {
    const r = await fetch(`/api/edit/logos?name=${encodeURIComponent(file.name)}`, {
      method: "POST",
      headers: { "Content-Type": file.type || "application/octet-stream" },
      body: file,
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      throw new Error(d.detail || "Không tải được logo");
    }
    if (note) note.textContent = `Đã tải lên và bo tròn logo «${d.ten || file.name}».`;
    await libLogoLoad();
  } catch (err) {
    if (note) note.textContent = `Lỗi: ${err.message || "Không tải được logo"}`;
    alert(err.message || "Không tải được logo");
  } finally {
    const inp = $("lib-logo-file");
    if (inp) inp.value = "";
  }
}

async function libLogoDelete(logo) {
  if (!logo) return;
  if (logo.dung_boi && logo.dung_boi.length > 0) {
    alert(`Không thể xoá logo «${logo.ten}» vì đang được dùng bởi quy trình: ${logo.dung_boi.join(", ")}.\nHãy đổi logo của quy trình đó trước khi xoá.`);
    return;
  }

  if (!confirm(`Bạn có chắc muốn xoá logo «${logo.ten}» khỏi thư viện?`)) {
    return;
  }

  const note = $("lib-logo-note");
  if (note) note.textContent = `Đang xoá logo «${logo.ten}»...`;

  try {
    const r = await fetch(`/api/edit/logos/${logo.id}`, { method: "DELETE" });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      throw new Error(d.detail || "Không xoá được logo");
    }
    if (note) note.textContent = `Đã xoá logo «${logo.ten}».`;
    await libLogoLoad();
  } catch (err) {
    if (note) note.textContent = `Lỗi: ${err.message || "Không xoá được logo"}`;
    alert(err.message || "Không xoá được logo");
  }
}

// Bắt sự kiện tải file từ input header
const libLogoInput = $("lib-logo-file");
if (libLogoInput) {
  libLogoInput.addEventListener("change", (e) => {
    if (e.target.files && e.target.files[0]) {
      libLogoUpload(e.target.files[0]);
    }
  });
}
