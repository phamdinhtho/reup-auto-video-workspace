// Kịch bản tương tác cho check.mjs. Mỗi kịch bản: mở một trang rồi chạy lần lượt các bước JS trong trang.
// Giá trị trả về của bước phải xác định (không phụ thuộc thời gian/mạng) vì được so với golden.json.
// Không đo "sau mỗi lần bấm" khi các công tắc kích hoạt nạp dữ liệu bất đồng bộ: chỉ đo trạng thái cuối của bước.

const HELPERS = `
const h = (s) => { let x = 5381; for (let i = 0; i < s.length; i++) x = ((x << 5) + x + s.charCodeAt(i)) | 0; return x; };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const vis = (root) => [...root.querySelectorAll('*')].filter((n) => n.offsetParent !== null).length;
const formState = (root) => h([...root.querySelectorAll('input,select,textarea')].map((i) =>
  (i.id || i.name) + ':' + (i.type === 'checkbox' || i.type === 'radio' ? i.checked : i.value) + ':' + i.disabled + ':' + i.hidden).join('|'));
const exists = (n) => { try { return typeof eval(n) === 'function'; } catch { return false; } };
`;
const run = (body) => `(async () => { ${HELPERS} ${body} })()`;

// ---- Trang Lịch: khung chỉnh sửa quy trình theo lịch (pages/workflows/)
const schedulePanel = `(() => {
  const e = document.querySelector('.wfa-edit');
  if (!e) return { found: false };
  const st = [...e.querySelectorAll('input,select')].map((i) => i.type + ':' + (i.type === 'checkbox' || i.type === 'radio' ? i.checked : i.value) + ':' + i.disabled).join('|');
  const h = (s) => { let x = 5381; for (let i = 0; i < s.length; i++) x = ((x << 5) + x + s.charCodeAt(i)) | 0; return x; };
  return { found: true, nodes: e.querySelectorAll('*').length, html: h(e.outerHTML), state: h(st),
           visible: [...e.querySelectorAll('*')].filter((n) => n.offsetParent !== null).length,
           controls: e.querySelectorAll('input,select,button,textarea').length };
})()`;

const schedule = {
  page: "schedule",
  steps: [
    ["list", `wa.list.map((w) => w.name + ':' + (w.sources || []).join(','))`],
    ["open-edit", run(`const id = wa.list[0].id; wa.editing.add(id); wa.open.add(id); waRender(); await wait(800); return ${schedulePanel};`)],
    ["toggle-each-checkbox", run(`const e = document.querySelector('.wfa-edit'); let n = 0;
        for (const c of [...e.querySelectorAll('input[type=checkbox]')]) { c.click(); n++; await wait(30); }
        return { n };`)],
    ["after-toggle", `${schedulePanel}`],
    ["radios-and-selects", run(`const e = document.querySelector('.wfa-edit'); let n = 0;
        for (const r of [...e.querySelectorAll('input[type=radio]')]) { r.click(); n++; await wait(30); }
        for (const s of [...e.querySelectorAll('select')]) { if (s.options.length > 1) { s.selectedIndex = s.options.length - 1; s.dispatchEvent(new Event('change', { bubbles: true })); n++; } }
        await wait(200); return n;`)],
    ["after-inputs", `${schedulePanel}`],
    ["render-again", run(`waRender(); await wait(400); return document.querySelectorAll('.wfa-edit').length;`)],
    ["default-options", `JSON.stringify(waDefaultOptions()).length`],
    ["source-options", `(() => { const s = waSourceOptions([]); return s && s.length !== undefined ? s.length : typeof s; })()`],
  ],
};

// ---- Trang Lịch: dữ liệu mà nút "Lưu" của khung chỉnh sửa gửi đi (waSave) ở nhiều trạng thái form khác nhau, cùng các
// thông báo kiểm tra hợp lệ. Đây là đầu ra thật của waEditPanel; chặn waSave/toast để không ghi gì lên server.
const SAVE = `
if (!window.__hooked) {
  window.__hooked = true; window.__saved = []; window.__toasts = [];
  window.waSave = async (id, patch) => { window.__saved.push(JSON.parse(JSON.stringify(patch))); return false; };
  window.toast = (m) => { window.__toasts.push(String(m)); };
}
const P = () => document.querySelector('.wfa-edit');
const tgl = (text) => {
  const all = [...P().querySelectorAll('label.check')];
  return (all.find((l) => l.textContent.trim() === text) || all.find((l) => l.textContent.includes(text))).querySelector('input');
};
const set = (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); };
const flip = async (el) => { el.click(); await wait(20); };
const ensure = async (text, want) => { const i = tgl(text); if (i.checked !== want && !i.disabled) await flip(i); };
const langBoxes = () => [...P().querySelectorAll('input[type=checkbox]')].filter((i) => i.value !== 'on' && /^[a-z]{2,3}$/.test(i.value));
const nameInput = () => P().querySelector('input[aria-label="Tên quy trình"]');
const doSave = async () => {
  [...P().querySelectorAll('button')].find((b) => b.textContent.trim() === 'Lưu').click();
  await wait(100);
  return { saved: window.__saved.splice(0), toasts: window.__toasts.splice(0) };
};
`;
const saveRun = (body) => run(`${SAVE} ${body}`);

const scheduleSave = {
  page: "schedule",
  steps: [
    ["open-and-save", saveRun(`const id = wa.list[0].id; wa.editing.add(id); wa.open.add(id); waRender(); await wait(500); return await doSave();`)],
    ["empty-name", saveRun(`set(nameInput(), ''); const r = await doSave(); set(nameInput(), 'Quy trình A'); return r;`)],
    ["no-language", saveRun(`const on = langBoxes().filter((i) => i.checked); for (const i of on) await flip(i);
        const r = await doSave(); for (const i of on) await flip(i); return { r, back: langBoxes().filter((i) => i.checked).map((i) => i.value) };`)],
    ["toggle-everything", saveRun(`const lang = new Set(langBoxes());
        for (const c of [...P().querySelectorAll('input[type=checkbox]')]) { if (!lang.has(c) && !c.disabled) await flip(c); }
        return await doSave();`)],
    ["selects-and-text", saveRun(`for (const s of [...P().querySelectorAll('select')]) { if (s.options.length > 1) set(s, s.options[s.options.length - 1].value); }
        set(nameInput(), 'Tên quy trình mới');
        for (const t of [...P().querySelectorAll('input.text-input[type=text]')]) { if (t !== nameInput()) set(t, 'abc'); }
        for (const n of [...P().querySelectorAll('input[type=number]')]) set(n, '7');
        for (const c of [...P().querySelectorAll('input[type=color]')]) set(c, '#336699');
        return await doSave();`)],
    ["original-mode", saveRun(`P().querySelector('.wfa-mode input[value=original]').click(); await wait(50); const r = await doSave();
        P().querySelector('.wfa-mode input[value=dub]').click(); await wait(50); return r;`)],
    ["regions", saveRun(`await ensure('Dựng lại video có tiếng lồng', true); await ensure('Tự chỉnh sửa video sau khi dựng', true);
        await ensure('Che các vùng cố định', true);
        // Từ 11/11/2026 vùng che được VẼ bằng cách kéo chuột trên khung demo (waAutoEditStage), không còn nút "Thêm vùng": giả lập hai lần kéo
        const stage = P().querySelector('.wfa-regions .wfa-rg-stage'); stage.scrollIntoView(); await wait(20);
        const ve = async (x0, y0, x1, y1) => {
          const b = stage.getBoundingClientRect();
          const at = (x, y) => ({ clientX: b.left + b.width * x, clientY: b.top + b.height * y, button: 0, pointerId: 1, bubbles: true });
          stage.dispatchEvent(new PointerEvent('pointerdown', at(x0, y0))); stage.dispatchEvent(new PointerEvent('pointermove', at(x1, y1)));
          stage.dispatchEvent(new PointerEvent('pointerup', at(x1, y1))); await wait(20);
        };
        await ve(0.1, 0.1, 0.4, 0.3); await ve(0.5, 0.6, 0.9, 0.8);
        return { rows: stage.querySelectorAll('.wfa-rg[data-kind=region]').length, ...(await doSave()) };`)],
    ["without-product", saveRun(`await ensure('Lưu video thành phẩm vào Kho', false); return await doSave();`)],
  ],
};

// ---- Trang Lịch: tự làm mới bảng (thăm dò 2 giây khi có quy trình đang chạy) mà không phá thao tác của người dùng (21/11/2026: veKhiRanh, giuMo ở
// shared/core.js; waKhungSua). Lần thăm dò đi qua waVeKhiRanh(). Trước đây bảng dựng lại ngay: xoá chữ đang sửa dở trong khung Chỉnh sửa, đóng các mục
// gập, nhấn trúng lúc dựng lại thì mất cú bấm. `__cu` đánh dấu bảng hiện tại để biết lần làm mới đã dựng lại hay còn hoãn.
const REFRESH = `
const P = () => document.querySelector('.wfa-edit');
const nameInput = () => P().querySelector('input[aria-label="Tên quy trình"]');
const danhDau = () => { document.querySelector('#wa-list .wa-table').__cu = true; };
const conCu = () => !!(document.querySelector('#wa-list .wa-table') || {}).__cu;
const tim = (t) => [...document.querySelectorAll('#wa-list details.wfa-more')].find((d) => d.querySelector('summary').textContent.startsWith(t));
`;
const refreshRun = (body) => run(`${REFRESH} ${body}`);

const scheduleRefresh = {
  page: "schedule",
  steps: [
    ["typing-defers-and-keeps-text", refreshRun(`const id = wa.list[0].id; wa.editing.add(id); wa.open.add(id); waRender(); await wait(500);
        const panel = P(), inp = nameInput(); inp.focus(); inp.value = 'Đang sửa dở'; inp.dispatchEvent(new Event('input', { bubbles: true }));
        danhDau(); waVeKhiRanh(); await wait(50);
        const luc_go = { hoan: conCu(), focus: document.activeElement === inp };
        // Chrome không giao diện: trang không có focus của hệ thống nên blur() không phát focusout; lưới an toàn kiểm lại mỗi giây (_henKiemLai) mới dựng
        inp.blur(); await wait(1300);
        return { luc_go, sau_khi_roi_o: { da_dung_lai: !conCu(), cung_khung: P() === panel, chu: nameInput().value, con_cho: _veCho.size } };`)],
    ["details-stay-open", refreshRun(`tim('Lịch sử chạy').querySelector('summary').click(); await wait(50);
        waVeKhiRanh(); await wait(50);
        return { lich_su: tim('Lịch sử chạy').open, kenh: tim('Kênh trong Kho').open };`)],
    ["pointer-defers", refreshRun(`document.querySelector('#wa-list .wa-row').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerId: 1 }));
        danhDau(); waVeKhiRanh(); await wait(50); const luc_nhan = conCu();
        document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 })); await wait(50);
        return { luc_nhan_con_bang_cu: luc_nhan, sau_khi_nha_con_bang_cu: conCu() };`)],
    ["close-rebuilds-from-saved", refreshRun(`const id = wa.list[0].id; wa.editing.delete(id); waRender(); wa.editing.add(id); waRender(); await wait(300);
        return { chu: nameInput().value, ten_da_luu: wa.list[0].name };`)],
  ],
};

// ---- Trang Kết quả video: lần tự làm mới (kqTai(..., true) mỗi 3 giây khi video đang chạy, kqTaiDs(true) cho danh sách) hoãn khi người dùng đang nhấn
// trong khung, và mục gập "Vì sao chưa đủ điều kiện" không tự đóng (21/11/2026). Chi tiết giả gán thẳng vào kq.ct vì dữ liệu mẫu không có video nhiều lý do.
const KQ_GIA = `{ ma: 'gia1', tieu_de: 'Video thử', nen_tang: 'YouTube', kenh: 'Kênh', quy_trinh: 'Quy trình A', buoc: [], nhom: [], thanh_pham: [],
  biet_quy_trinh: true, ly_do: ['Thiếu bước A', 'Thiếu bước B', 'Thiếu bước C'], xong: 0, tong: 0 }`;
const ketQuaRefresh = {
  page: "ket-qua",
  steps: [
    ["why-stays-open", run(`kq.ct = ${KQ_GIA}; kqRenderDetail();
        document.querySelector('#kq-detail .kq-why-wrap summary').click(); await wait(50);
        kq.ct = ${KQ_GIA}; kqRenderDetail(); await wait(50);
        return { mo: document.querySelector('#kq-detail .kq-why-wrap').open };`)],
    ["detail-pointer-defers", run(`kq.ct = ${KQ_GIA}; kq.chon = ''; kqRenderDetail(); const cu = document.querySelector('#kq-detail h2');
        cu.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerId: 1 }));
        await kqTai(false, true); const luc_nhan = { con_cu: cu.isConnected };
        document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 })); await wait(50);
        return { luc_nhan, sau_khi_nha: { con_cu: cu.isConnected, trong: document.querySelector('#kq-detail .kq-empty') !== null } };`)],
    ["list-pointer-defers", run(`await kqTaiDs(); const ul = document.getElementById('kq-list'); const cu = ul.firstElementChild;
        if (!cu) return { hang: 0 };
        cu.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerId: 1 }));
        await kqTaiDs(true); const luc_nhan = cu.isConnected;
        document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 })); await wait(50);
        return { hang: ul.children.length, luc_nhan_con_hang_cu: luc_nhan, sau_khi_nha_con_hang_cu: cu.isConnected };`)],
  ],
};

// ---- Chạy thủ công: lần đọc lại Kho (wfqLoad, 4 giây khi có video đang chạy) hoãn dựng danh sách khi đang nhấn trong danh sách; gõ trong ô tìm (ngoài
// phần bị dựng lại) thì không chặn (21/11/2026)
const flowRefresh = {
  page: "flow",
  steps: [
    ["queue-pointer-defers", run(`for (let i = 0; i < 40 && !$('wfq-list').firstElementChild; i++) await wait(50);
        const cu = $('wfq-list').firstElementChild;
        cu.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerId: 1 }));
        await wfqLoad(); const luc_nhan = cu.isConnected;
        document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 })); await wait(50);
        return { luc_nhan_con_hang_cu: luc_nhan, sau_khi_nha_con_hang_cu: cu.isConnected };`)],
    ["search-box-does-not-block", run(`const q = $('wfq-q'); q.focus(); const cu = $('wfq-list').firstElementChild;
        await wfqLoad(); const r = { da_dung_lai: !cu.isConnected }; q.blur(); return r;`)],
  ],
};

// ---- Trang Quy trình: hàng đợi Kho, bộ lọc, tìm kiếm, form, đọc tuỳ chọn (pages/flow/)
const flow = {
  page: "flow",
  steps: [
    ["queue-loaded", run(`return { items: wfq.items.length, count: $('wfq-count').textContent, rows: document.querySelectorAll('#wfq-list .wfq-row').length, hidden: $('wf-queue').hidden };`)],
    ["filters", run(`const out = {}; for (const r of [...document.querySelectorAll('#wfq-state input')]) { r.click(); await wait(20); out[r.value] = document.querySelectorAll('#wfq-list .wfq-row').length; } return out;`)],
    ["pick-all", run(`document.querySelector('#wfq-state input[value=all]').click(); await wait(20); $('wfq-pick').click(); await wait(50);
        return { selected: wfq.selected.size, label: $('wf-run').querySelector('span').textContent, note: $('wf-bar-note').textContent, pending: wfqPending().length };`)],
    // Dòng ước tính thời gian (pages/flow/estimate.js): hỏi server sau ~300 ms khi đổi lựa chọn; bỏ chọn thì ẩn
    ["estimate", run(`await wait(900); const withQueue = $('wf-bar-est').textContent;
        const lang = document.querySelector('#wf-langs input'); lang.click(); await wait(900); const afterLang = $('wf-bar-est').textContent; lang.click(); await wait(100);
        return { withQueue, afterLang };`)],
    // Mẫu cấu hình (pages/flow/presets.js): lưu, đổi form, áp lại, xoá hai bước; khôi phục Cài đặt cũ để không ảnh hưởng bước sau
    ["presets", run(`const orig = JSON.parse(JSON.stringify(settings)); localStorage.removeItem('autoreup-presets'); wfPresetRender('');
        const radio = (g) => document.querySelector('input[name=wf-gender][value=' + g + ']');
        const langs = () => [...document.querySelectorAll('#wf-langs input:checked')].map((i) => i.value).join(',');
        const out = { empty: [...$('wf-preset').options].map((o) => o.value) };
        $('wf-none').click(); document.querySelector('#wf-langs input[value=en]').click(); radio('Female').click(); $('wf-srt').checked = false;
        $('wf-preset-save').click(); out.nameBoxOpen = !$('wf-preset-new').hidden;
        $('wf-preset-name').value = ''; $('wf-preset-ok').click(); out.noName = $('wf-preset-note').textContent;
        $('wf-preset-name').value = 'Mẫu A'; $('wf-preset-ok').click();
        out.saved = { opts: [...$('wf-preset').options].map((o) => o.value), sel: $('wf-preset').value, note: $('wf-preset-note').textContent, boxHidden: $('wf-preset-new').hidden, del: !$('wf-preset-del').hidden };
        $('wf-all').click(); radio('Male').click(); $('wf-srt').checked = true;
        out.changed = { langs: langs(), gender: document.querySelector('input[name=wf-gender]:checked').value, srt: $('wf-srt').checked };
        $('wf-preset').value = 'Mẫu A'; $('wf-preset').dispatchEvent(new Event('change', { bubbles: true }));
        out.applied = { langs: langs(), gender: document.querySelector('input[name=wf-gender]:checked').value, srt: $('wf-srt').checked, setGender: settings.gender, note: $('wf-preset-note').textContent };
        $('wf-preset-del').click(); out.armed = $('wf-preset-del').textContent;
        $('wf-preset-del').click(); out.afterDelete = { opts: [...$('wf-preset').options].map((o) => o.value), stored: localStorage.getItem('autoreup-presets'), note: $('wf-preset-note').textContent };
        Object.assign(settings, cleanSettings(orig)); storeSettings(); applySettings(); wfSyncRunLabel(); await wait(400);
        out.restored = { langs: langs(), gender: settings.gender };
        return out;`)],
    // Hộp thoại xác nhận của app (confirmDialog trong shared/core.js): đồng ý, huỷ, bấm ra ngoài; nút nguy hiểm không được focus sẵn
    ["confirm-dialog", run(`const out = {}; const dlg = () => document.querySelector('dialog.confirm-dlg');
        let p = confirmDialog('Dòng 1\\nDòng 2', { title: 'Tiêu đề', ok: 'Xoá nó', danger: true });
        const d = dlg(); out.open = d.open; out.title = d.querySelector('h3').textContent; out.lines = d.querySelectorAll('.cf-text').length;
        out.focus = document.activeElement.textContent; out.danger = d.querySelector('.cf-danger').textContent;
        d.querySelector('.cf-danger').click(); out.yes = await p; out.removed = !dlg();
        p = confirmDialog('x', { ok: 'Có' }); out.focusSafe = document.activeElement.textContent; dlg().querySelector('.btn.secondary').click(); out.cancel = await p;
        p = confirmDialog('x'); dlg().dispatchEvent(new MouseEvent('click', { bubbles: true })); out.outside = await p; out.left = document.querySelectorAll('dialog.confirm-dlg').length;
        return out;`)],
    // Vùng che cố định của "Chỉnh sửa tự động" (pages/flow/post.js): tick, thêm / chỉnh / bỏ vùng, trần 6, payload của wfPostOptions(); trả form về như cũ
    ["auto-edit-regions", run(`const out = {}; const q = $; const rows = () => document.querySelectorAll('#wf-edit-reg-list .wf-reg-row').length;
        const fire = (el) => el.dispatchEvent(new Event('change', { bubbles: true }));
        out.start = { regTickable: !!q('wf-edit-reg'), editOff: wfPostOptions().auto_edit === undefined, regSubHidden: q('wf-edit-reg-sub').hidden };
        q('wf-edit').click();
        out.regOffPayload = wfPostOptions().auto_edit.regions;
        q('wf-edit-reg').click();
        out.ticked = { subHidden: q('wf-edit-reg-sub').hidden, rows: rows(), summary: q('wf-acc-post-s').textContent, payload: wfPostOptions().auto_edit.regions };
        const inp = document.querySelectorAll('#wf-edit-reg-list .wf-reg-row input');
        inp[0].value = '95'; fire(inp[0]); inp[2].value = '50'; fire(inp[2]);
        out.clamped = { payload: wfPostOptions().auto_edit.regions[0], shown: [...inp].map((i) => i.value) };
        const mode = document.querySelector('#wf-edit-reg-list .wf-reg-row select'); mode.value = 'box'; fire(mode);
        out.mode = wfPostOptions().auto_edit.regions[0].mode;
        for (let i = 0; i < 8; i++) q('wf-edit-reg-add').click();
        out.max = { rows: rows(), addDisabled: q('wf-edit-reg-add').disabled, payload: wfPostOptions().auto_edit.regions.length, summary: q('wf-acc-post-s').textContent };
        while (document.querySelector('#wf-edit-reg-list .wf-reg-row button')) document.querySelector('#wf-edit-reg-list .wf-reg-row button').click();
        out.empty = { rows: rows(), addDisabled: q('wf-edit-reg-add').disabled, payload: wfPostOptions().auto_edit.regions };
        q('wf-edit-reg-add').click(); q('wf-edit-reg').click();
        out.unticked = { subHidden: q('wf-edit-reg-sub').hidden, payload: wfPostOptions().auto_edit.regions, kept: wfRegions.length };
        q('wf-render').click(); out.noRender = { opts: wfPostOptions(), editDisabled: q('wf-edit').disabled }; q('wf-render').click();
        wfRegions.splice(0); wfRegionsPaint(); q('wf-edit').click(); await wait(30);
        out.restored = { edit: q('wf-edit').checked, reg: q('wf-edit-reg').checked, summary: q('wf-acc-post-s').textContent };
        return out;`)],
    ["search", run(`const q = $('wfq-q'); q.value = 'phở'; q.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        const a = document.querySelectorAll('#wfq-list .wfq-row').length; q.value = 'zzzz-khong-co'; q.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        const b = document.querySelectorAll('#wfq-list .wfq-row').length; const hint = !!document.querySelector('#wfq-list .hint');
        q.value = ''; q.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        return { a, b, hint, back: document.querySelectorAll('#wfq-list .wfq-row').length };`)],
    ["clear", run(`$('wfq-clear').click(); await wait(30); return { selected: wfq.selected.size, label: $('wf-run').querySelector('span').textContent, est: $('wf-bar-est').textContent };`)],
    // Param riêng của từng video (queue.js: wfqParamsBar): thanh chỉ hiện ở dòng đã tick; đổi giọng thì server lưu vào mục Kho và dòng ghi "param riêng"
    ["video-params", run(`const row = () => [...document.querySelectorAll('#wfq-list .wfq-row')].find((r) => { const c = r.querySelector('input[type=checkbox]'); return c && !c.disabled; });
        const id = () => wfq.items.find((i) => i.title === row().querySelector('.dd-name').textContent).id;
        const out = { barBeforeTick: !!document.querySelector('#wfq-list .wfq-params') };
        row().querySelector('input[type=checkbox]').click(); await wait(30);
        const sel = row().querySelector('.wfq-params select'); out.barAfterTick = !!sel; out.genderOptions = [...sel.options].map((o) => o.value);
        sel.value = 'Male'; sel.dispatchEvent(new Event('change', { bubbles: true })); await wait(400);
        const mid = id(); out.saved = wfqById(mid).gender; out.meta = row().querySelector('small').textContent.includes('param riêng (giọng: Nam)');
        out.note = $('wf-bar-note').textContent;
        out.stillTicked = wfq.selected.has(mid) && row().querySelector('.wfq-params select').value === 'Male';
        const back = row().querySelector('.wfq-params select'); back.value = ''; back.dispatchEvent(new Event('change', { bubbles: true })); await wait(400);
        out.cleared = wfqById(mid).gender; out.metaCleared = !row().querySelector('small').textContent.includes('param riêng');
        row().querySelector('input[type=checkbox]').click(); await wait(30);
        out.barAfterUntick = !!document.querySelector('#wfq-list .wfq-params');
        return out;`)],
    // Nguồn duy nhất là video trong Kho (không còn ô dán link): chưa chọn thì nút và ghi chú nhắc chọn trong Kho, chọn rồi thì chạy hàng đợi
    ["run-label-without-link-box", run(`const label = () => $('wf-run').querySelector('span').textContent;
        wfq.selected.clear(); wfSyncRunLabel(); const none = { label: label(), note: $('wf-bar-note').textContent, hasUrlBox: !!$('wf-url') };
        const tick = [...document.querySelectorAll('#wfq-list .wfq-row input[type=checkbox]')].find((c) => !c.disabled);
        tick.click(); await wait(30);
        const one = { label: label(), note: $('wf-bar-note').textContent.slice(0, 40) };
        $('wfq-clear').click(); await wait(30);
        return { none, one, selected: wfq.selected.size };`)],
    ["form-before", run(`const f = $('wf-form'); return { state: formState(f), visible: vis(f) };`)],
    ["toggle-checkboxes", run(`const f = $('wf-form'); let n = 0;
        for (const c of [...f.querySelectorAll('input[type=checkbox]')]) { if (c.disabled || c.id === 'wf-review') continue; c.click(); n++; await wait(20); }
        return n;`)],
    ["form-after-toggle", run(`const f = $('wf-form'); return { state: formState(f), visible: vis(f) };`)],
    ["radios-selects", run(`const f = $('wf-form'); let n = 0;
        for (const r of [...f.querySelectorAll('input[type=radio]')]) { if (r.disabled) continue; r.click(); n++; await wait(15); }
        for (const s of [...f.querySelectorAll('select')]) { if (s.options.length > 1) { s.selectedIndex = s.options.length - 1; s.dispatchEvent(new Event('change', { bubbles: true })); n++; await wait(15); } }
        return n;`)],
    ["form-after-inputs", run(`const f = $('wf-form'); return { state: formState(f), visible: vis(f) };`)],
    ["auto-options", run(`const o = wfAutoOptions(); return { keys: Object.keys(o).sort(), hash: h(JSON.stringify(o)) };`)],
    // Giọng đọc theo ngôn ngữ đã chọn (pages/flow/voices.js): hiện tên giọng mặc định, chọn giọng khác thì lưu theo giới tính và gửi đi
    ["voice-pickers", run(`const sel = () => document.querySelector('#wf-voices select'); const J = (x) => JSON.parse(JSON.stringify(x));
        const out = { shown: !$('wf-voices').hidden, rows: document.querySelectorAll('#wf-voices .set-voice').length, more: $('wf-voices-more').textContent.trim(),
          gender: document.querySelector('input[name=wf-gender]:checked').value, aria: sel().getAttribute('aria-label'), auto: sel().options[0].textContent, n: sel().options.length };
        sel().value = sel().options[sel().options.length - 1].value; sel().dispatchEvent(new Event('change', { bubbles: true })); await wait(30);
        out.picked = J(settings.voiceBy); out.sent = wfAutoOptions().voices;
        sel().value = ''; sel().dispatchEvent(new Event('change', { bubbles: true })); await wait(30);
        out.cleared = J(settings.voiceBy); out.sentAfter = wfAutoOptions().voices;
        document.querySelector('input[name=wf-gender]:not(:checked)').click(); await wait(30);
        out.otherAria = sel().getAttribute('aria-label'); return out;`)],
    // Giao diện tối giản: nhãn/nút chỉ có biểu tượng (tên ở tooltip và aria-label), giải thích dài thu thành (i) bấm để mở
    ["icon-ui", run(`const q = (id) => $(id);
        const hint = q('wf-auto-gender-hint'), box = q('wf-auto-gender');
        const tip = box.closest('label').querySelector('.tip');
        const was = box.checked; const before = hint.hidden; tip.click(); const opened = !hint.hidden; const stillChecked = box.checked === was; tip.click();
        return { tips: document.querySelectorAll('#wf-form .tip').length, before, opened, closed: hint.hidden, stillChecked,
          gender: [...document.querySelectorAll('input[name=wf-gender]')].map((i) => i.closest('label').title + ':' + !!i.parentElement.querySelector('svg')),
          langsEdit: q('wf-langs-edit').getAttribute('aria-label'), presetSave: q('wf-preset-save').getAttribute('aria-label'),
          genreLabelText: q('wf-genre').closest('.wf-head').querySelector('.flabel .vh').textContent, translatorIsLink: q('wf-translator').tagName,
          langsSum: q('wf-langs-sum').textContent };`)],
    ["functions", run(`const names = ['wfRunOne','wfRunQueue','wfRun','renderWfResult','wfMountEditor','wfUnmountEditor','wfOnEdited','wfrRender','wfrAsk',
        'wfSyncBed','wfRenderVoices','wfAutoOptions','wfAutoLoad','resetWorkflowView','wfLoadHistory','wfOpenJob','wfFollow','initFlowTab','wfqLoad','wfqRender','fmtTime','stepBar'];
        const out = {}; for (const n of names) out[n] = exists(n); return out;`)],
    ["editor-hooks", run(`return { onEdited: typeof ed.onEdited, isCovered: typeof ed.isCovered, inFlow: ed.inFlow, panel: !!document.getElementById('edit-panel') };`)],
    ["reset-view", run(`resetWorkflowView(); await wait(50); return { busy: wf.busy };`)],
  ],
};

// ---- Trang Chỉnh sửa: form, logo, watermark, vùng che, công cụ phụ đề (features/editor/)
const edit = {
  page: "edit",
  steps: [
    ["functions", run(`const names = ['setEditError','edPause','edSeek','edTogglePlay','renderRuler','renderRange','renderCues','renderTimeline','setSourceInfo',
        'populateAudioChoices','useAnalysisSource','useSubsSource','uploadEditFile','useUploadSource','selectCue','renderCueEditor','cueChanged','parseSubtitleFile',
        'fetchEditCues','applyLogoStyle','loadLogoPrefs','saveLogoPrefs','useSavedLogo','autoLoadLogo','wmFields','wmApplyStyle','wmRefresh','wmInit','renderRegions',
        'addRegion','dragRegion','refreshEditForm','initEditTab','setEditBusy','runEdit','showEditResult','edCueSnap','edCueApply'];
        const out = {}; for (const n of names) out[n] = exists(n); return out;`)],
    ["state-shape", run(`return { keys: Object.keys(ed).sort(), wm: Object.keys(wm).sort() };`)],
    ["form-before", run(`const p = $('edit-panel'); return { state: formState(p), visible: vis(p) };`)],
    ["toggle-checkboxes", run(`const p = $('edit-panel'); let n = 0;
        for (const c of [...p.querySelectorAll('input[type=checkbox]')]) { if (c.disabled) continue; c.click(); n++; await wait(15); }
        return n;`)],
    ["form-after-toggle", run(`const p = $('edit-panel'); return { state: formState(p), visible: vis(p) };`)],
    ["regions", run(`const before = ed.regions ? ed.regions.length : -1; $('e-reg-sub').click(); await wait(30); $('e-reg-logo').click(); await wait(30);
        return { before, after: ed.regions ? ed.regions.length : -1, boxes: document.querySelectorAll('#e-reg-list > *, #pv-regions > *').length };`)],
    // Vùng che theo vật thể (features/editor/regions.js): vị trí nội suy theo thời gian (regionBoxAt), hiển thị dòng điều khiển, khoá kéo tay, khung xem trước đi theo vật thể. Không cần video; trả ed.regions về như cũ.
    ["region-track", run(`const out = {}; const saved = ed.regions; ed.regions = [];
        const k = [[1, 0.1, 0.2, 0.2, 0.2], [3, 0.5, 0.6, 0.2, 0.2]];
        const at = (t) => regionBoxAt({ track: k, x: 0, y: 0, w: 0, h: 0 }, t);
        const mid = at(2);
        out.mid = { cx: +(mid.x + mid.w / 2).toFixed(4), cy: +(mid.y + mid.h / 2).toFixed(4), w: +mid.w.toFixed(4) };
        out.before = at(0.5); out.after = at(3.5); out.grace = at(3.05) !== null; out.static = regionBoxAt({ x: 0.1, y: 0.2, w: 0.3, h: 0.4 }, 99);
        ed.regions = [{ x: 0.1, y: 0.2, w: 0.2, h: 0.2, mode: 'blur', start: 1, end: 3.2, track: k, trackInfo: { tracker: 'vit' } }, { x: 0.3, y: 0.3, w: 0.2, h: 0.2, mode: 'inpaint', start: 0, end: null }];
        renderRegions();
        const boxes = [...document.querySelectorAll('#pv-regions .pv-region')];
        out.render = { tracked: boxes.map((b) => b.classList.contains('tracked')), handles: boxes.map((b) => !!b.querySelector('.pv-handle')), inpaint: boxes.map((b) => b.classList.contains('m-inpaint')),
                       rows: [...document.querySelectorAll('#e-reg-list .e-reg-track')].map((r) => [...r.querySelectorAll('button')].map((b) => b.textContent)),
                       modes: [...document.querySelectorAll('#e-reg-list select')].map((s) => [...s.options].map((o) => o.value).join(',')).slice(0, 1) };
        ed.t = 2; updateOverlay();
        const el = boxes[0]; out.overlay = { rx: +(+el.style.getPropertyValue('--rx')).toFixed(4), off: el.classList.contains('off') };
        ed.t = 5; updateOverlay(); out.overlayOut = el.classList.contains('off');
        ed.regions = saved; renderRegions(); ed.t = 0; updateOverlay();
        return out;`)],
    // Lưu vùng theo vật thể cho video Kho (regions.js: edSyncSaveRow, edRegionKey): hàng nút chỉ hiện với nguồn Kho, nút lưu cần ít nhất một vùng đã theo dõi, nút xoá chỉ hiện khi đã có bản lưu. Trả trạng thái về như cũ.
    ["region-save-row", run(`const out = {}; const keep = { source: ed.source, libItem: ed.libItem, regions: ed.regions, savedTrack: ed.savedTrack };
        const k = [[1, 0.1, 0.2, 0.2, 0.2], [3, 0.5, 0.6, 0.2, 0.2]];
        const row = () => ({ hidden: $('e-reg-saverow').hidden, saveDisabled: $('e-reg-save').disabled, unsaveHidden: $('e-reg-unsave').hidden, info: $('e-reg-saved').textContent.length > 0 });
        ed.source = 'upload'; ed.libItem = null; ed.regions = []; ed.savedTrack = 0; renderRegions(); out.upload = row();
        ed.source = 'library'; ed.libItem = { id: 'x' }; renderRegions(); out.libraryNoRegion = row();
        ed.regions = [{ x: 0.1, y: 0.2, w: 0.2, h: 0.2, mode: 'blur', start: 1, end: 3, track: k }, { x: 0.3, y: 0.3, w: 0.2, h: 0.2, mode: 'box', start: 0, end: null }];
        renderRegions(); out.libraryTracked = row();
        ed.savedTrack = 2; renderRegions(); out.saved = row();
        out.key = [edRegionKey(ed.regions[0]) === edRegionKey({ ...ed.regions[0], x: 0.9 }), edRegionKey(ed.regions[0]) === edRegionKey({ ...ed.regions[0], mode: 'box' })];
        out.tracked = edTracked().length;
        Object.assign(ed, keep); renderRegions(); out.restored = row();
        return out;`)],
    ["watermark", run(`const t = $('e-wm-text'); t.value = 'ClipNest'; t.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        const s = $('e-wm-size'); s.value = '30'; s.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        return { label: $('e-wm-size-l') && $('e-wm-size-l').textContent };`)],
    ["logo-style", run(`const s = $('e-logo-size'); s.value = '25'; s.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        return { size: $('e-logo-size-l') && $('e-logo-size-l').textContent };`)],
    ["cue-tools", run(`const out = {}; for (const id of ['e-ct-undo', 'e-ct-norm', 'e-cue-add', 'e-cue-del', 'e-cue-split', 'e-cue-merge']) {
        try { $(id).click(); out[id] = 'ok'; } catch (e) { out[id] = 'THROW ' + e.message; } await wait(15); }
        out.cues = (ed.cues || []).length; return out;`)],
    ["subtitle-parse", run(`return JSON.stringify(parseSubtitleFile('1\\n00:00:01,000 --> 00:00:02,500\\nXin chào\\n\\n2\\n00:00:03,000 --> 00:00:04,000\\nTạm biệt\\n', 'a.srt'));`)],
    // Phụ đề cứng: chỉnh vị trí ngay trong trình chỉnh sửa (features/editor/subtitles.js: edSyncBurnPos, edSyncSubPreview).
    // Dùng chung settings.subStyle với hộp Cài đặt, nên cuối bước trả về mặc định để không ảnh hưởng kịch bản sau.
    ["burn-position", run(`const stored = () => JSON.parse(localStorage.getItem('clipnest-settings')).subStyle;
        const burn = document.querySelector('input[name=e-submode][value=burn]'); const out = { shownBefore: !$('e-burn-pos').hidden };
        burn.disabled = false; burn.checked = true; burn.dispatchEvent(new Event('change', { bubbles: true })); await wait(30);
        out.shown = !$('e-burn-pos').hidden; out.sample = $('pv-sub').textContent; out.cls = $('pv-sub').className;
        document.querySelector('input[name=e-subpos][value=top]').click(); await wait(30);
        const m = $('e-subm'); m.value = '12'; m.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        out.changed = { position: settings.subStyle.position, margin: settings.subStyle.margin, label: $('e-subm-l').textContent, stored: [stored().position, stored().margin],
          radio: document.querySelector('input[name=e-subpos]:checked').value };
        document.querySelector('input[name=e-subpos][value=bottom]').click(); await wait(20); m.value = '6'; m.dispatchEvent(new Event('input', { bubbles: true })); await wait(20);
        out.restored = [settings.subStyle.position, settings.subStyle.margin];
        const soft = document.querySelector('input[name=e-submode][value=soft]'); soft.disabled = false; soft.click(); await wait(30);
        out.soft = { hidden: $('e-burn-pos').hidden, cls: $('pv-sub').className, text: $('pv-sub').textContent };
        return out;`)],
    ["selects", run(`const p = $('edit-panel'); let n = 0;
        for (const s of [...p.querySelectorAll('select')]) { if (s.options.length > 1) { s.selectedIndex = s.options.length - 1; s.dispatchEvent(new Event('change', { bubbles: true })); n++; await wait(15); } }
        return { n, state: formState(p), visible: vis(p) };`)],
    ["refresh-form", run(`refreshEditForm(); await wait(50); return { state: formState($('edit-panel')) };`)],
  ],
};

// ---- Quy trình 2 (pages/swap.js): công tắc nhạc nền, kiểm tra hợp lệ và body gửi tới /api/edit/compose.
// fetch trong trang được thay bằng bản giả (phân tích, tải lên, tác vụ); tác vụ ghép cuối cùng báo lỗi để không phải dựng media.
const SWSTUB = `
if (!window.__swStub) {
  window.__swStub = true; window.__calls = [];
  const real = window.fetch.bind(window);
  const json = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json' } });
  window.fetch = async (url, opts = {}) => {
    const u = String(url), m = (opts.method || 'GET').toUpperCase();
    let body = null;
    try { body = typeof opts.body === 'string' ? JSON.parse(opts.body) : null; } catch {}
    if (u === '/api/analyze') {
      window.__calls.push({ m, u, body });
      if (body && String(body.url).includes('loi')) return json({ detail: 'Video không tồn tại' }, 422);
      return json({ title: 'Bản Việt', description: '', duration: 5, platform: 'YouTube', proxy_url: '/api/download?t=tok' });
    }
    if (u.startsWith('/api/edit/upload')) {
      window.__calls.push({ m, u: '/api/edit/upload' });
      return json({ id: 'up1', duration: 5, has_audio: !u.includes('pic.mp4'), has_video: u.includes('pic.mp4') });
    }
    if (u === '/api/edit/jobs' && m === 'POST') { window.__calls.push({ m, u, body }); return json({ id: 'job_mp3' }); }
    if (u === '/api/edit/compose') { window.__calls.push({ m, u, body }); return json({ id: 'job_vid', level: null, message: '' }); }
    if (u === '/api/edit/jobs/job_mp3') return json({ status: 'done', percent: 100, id: 'job_mp3', name: 'x.mp3' });
    if (u === '/api/edit/jobs/job_vid') return json({ status: 'error', error: 'dừng ở đây (kịch bản kiểm tra)' });
    return real(url, opts);
  };
}`;
const SWH = `
${SWSTUB}
const calls = () => window.__calls.splice(0);
const idle = async () => { for (let i = 0; i < 80 && sw.busy; i++) await wait(100); };
const fillSources = () => { $('sw-audio-url').value = 'https://youtu.be/abc'; $('sw-clips').value = 'https://youtu.be/clip'; sw.clipFiles = []; swSyncClips(); };
const setMusic = (on, vol) => { const c = $('sw-music-on'); if (c.checked !== on) c.click(); if (vol) { $('sw-music-vol').value = String(vol); $('sw-music-vol').dispatchEvent(new Event('input', { bubbles: true })); } };
const compose = (cs) => (cs.find((c) => c.u === '/api/edit/compose') || {}).body;
`;
const swRun = (body) => run(`${SWH} ${body}`);

const flowSwap = {
  page: "flow",
  steps: [
    ["switch-to-swap", swRun(`document.querySelector('input[name="wf-mode"][value="swap"]').click(); await wait(100);
        return { reupHidden: $('wf-reup').hidden, swapHidden: $('wf-swap').hidden, clips: $('sw-clips').value, count: $('sw-clips-count').textContent };`)],
    ["music-default", swRun(`return { on: $('sw-music-on').checked, optsHidden: $('sw-music-opts').hidden, name: $('sw-music-name').textContent,
        clearHidden: $('sw-music-clear').hidden, vol: $('sw-music-vol').value, label: $('sw-music-vol-l').textContent, music: sw.music };`)],
    ["toggle-and-volume", swRun(`const out = {};
        $('sw-music-on').click(); await wait(20); out.on = { checked: $('sw-music-on').checked, optsHidden: $('sw-music-opts').hidden };
        $('sw-music-vol').value = '60'; $('sw-music-vol').dispatchEvent(new Event('input', { bubbles: true })); out.label = $('sw-music-vol-l').textContent;
        $('sw-music-on').click(); await wait(20); out.off = { checked: $('sw-music-on').checked, optsHidden: $('sw-music-opts').hidden };
        return out;`)],
    ["clear-music", swRun(`sw.music = { id: 'x', name: 'bg.mp3' }; swSyncMusic(); const a = { name: $('sw-music-name').textContent, clearHidden: $('sw-music-clear').hidden };
        $('sw-music-clear').click(); await wait(20);
        return { a, b: { music: sw.music, name: $('sw-music-name').textContent, clearHidden: $('sw-music-clear').hidden } };`)],
    ["validate-sources", swRun(`$('sw-audio-url').value = ''; $('sw-run').click(); await wait(100); await idle();
        return { error: $('sw-error').textContent, calls: calls().length, busy: sw.busy };`)],
    ["validate-music-without-file", swRun(`fillSources(); setMusic(true); sw.music = null; swSyncMusic();
        $('sw-run').click(); await wait(100); await idle();
        const r = { error: $('sw-error').textContent, calls: calls().length, busy: sw.busy }; setMusic(false); return r;`)],
    ["compose-without-music", swRun(`fillSources(); setMusic(false); sw.music = null;
        $('sw-run').click(); await wait(300); await idle();
        const cs = calls(); return { sequence: cs.map((c) => c.u), compose: compose(cs), error: $('sw-error').textContent };`)],
    ["compose-links-by-space", swRun(`fillSources(); setMusic(false); sw.music = null;
        $('sw-clips').value = '  https://youtu.be/a   https://youtu.be/b\\nhttps://youtu.be/c ';
        const dt = new DataTransfer(); dt.items.add(new File(['x'], 'pic.mp4', { type: 'video/mp4' })); $('sw-clip-files').files = dt.files;
        $('sw-clip-files').dispatchEvent(new Event('change', { bubbles: true }));
        const count = $('sw-clips-count').textContent, listed = $('sw-clip-list').children.length;
        $('sw-run').click(); await wait(400); await idle();
        const cs = calls(); return { count, listed, analyzed: cs.filter((c) => c.u === '/api/analyze').length, clips: (compose(cs) || {}).clips, error: $('sw-error').textContent };`)],
    ["reject-unsupported-clip-link", swRun(`fillSources(); sw.clipFiles = []; $('sw-clips').value = 'https://youtu.be/a link-sai'; swSyncClips();
        $('sw-run').click(); await wait(100); await idle();
        const r = { error: $('sw-error').textContent, calls: calls().length }; $('sw-clips').value = ''; swSyncClips(); return r;`)],
    ["check-step-lists-every-link", swRun(`fillSources(); setMusic(false); sw.music = null;
        $('sw-clips').value = 'https://youtu.be/a https://youtu.be/b'; swSyncClips();
        $('sw-run').click(); await wait(400); await idle();
        const rows = [...document.querySelectorAll('#sw-steps .sw-check')].map((r) => [r.dataset.state, r.querySelector('.sw-check-role').textContent, r.querySelector('.sw-check-msg').textContent]);
        const cs = calls(); return { rows, step0: $('sw-steps').children[0].dataset.state, summary: $('sw-steps').children[0].querySelector('small').textContent, analyzed: cs.filter((c) => c.u === '/api/analyze').length };`)],
    ["check-step-reports-bad-link-and-stops", swRun(`fillSources(); setMusic(false); sw.music = null;
        $('sw-clips').value = 'https://youtu.be/a https://youtu.be/loi https://youtu.be/b'; swSyncClips();
        $('sw-run').click(); await wait(400); await idle();
        const rows = [...document.querySelectorAll('#sw-steps .sw-check')].map((r) => [r.dataset.state, r.querySelector('.sw-check-role').textContent, r.querySelector('.sw-check-msg').textContent]);
        const cs = calls(); return { rows, step0: $('sw-steps').children[0].dataset.state, note: $('sw-steps').children[0].querySelector('small').textContent,
          error: $('sw-error').textContent, laterCalls: cs.filter((c) => c.u === '/api/edit/jobs' || c.u === '/api/edit/compose').length };`)],
    ["remember-inputs", swRun(`localStorage.removeItem('clipnest-swap-inputs');
        $('sw-audio-url').value = 'https://youtu.be/abc'; $('sw-clips').value = 'https://youtu.be/a https://youtu.be/b'; sw.clipFiles = []; swSyncClips();
        $('sw-run').click(); await wait(300); await idle(); calls();
        const saved = JSON.parse(localStorage.getItem('clipnest-swap-inputs'));
        $('sw-audio-url').value = ''; $('sw-clips').value = ''; swRestoreInputs();
        const restored = { audio: $('sw-audio-url').value, clips: $('sw-clips').value, count: $('sw-clips-count').textContent };
        $('sw-audio-url').value = 'https://youtu.be/giu'; $('sw-clips').value = ''; swRestoreInputs();
        return { saved, restored, keepsTyped: { audio: $('sw-audio-url').value, clips: $('sw-clips').value } };`)],
    ["invalid-run-does-not-save", swRun(`localStorage.removeItem('clipnest-swap-inputs');
        $('sw-audio-url').value = 'https://youtu.be/abc'; $('sw-clips').value = ''; sw.clipFiles = []; swSyncClips();
        $('sw-run').click(); await wait(100); await idle();
        return { stored: localStorage.getItem('clipnest-swap-inputs'), error: $('sw-error').textContent };`)],
    ["compose-with-music", swRun(`fillSources(); sw.music = { id: 'up_music', name: 'bg.mp3' }; setMusic(true, 60);
        $('sw-run').click(); await wait(300); await idle();
        const cs = calls(); return { sequence: cs.map((c) => c.u), compose: compose(cs), error: $('sw-error').textContent };`)],
    ["upload-music", swRun(`setMusic(true); sw.music = null; swSyncMusic();
        const dt = new DataTransfer(); dt.items.add(new File(['x'], 'nhac.mp3', { type: 'audio/mpeg' })); $('sw-music-file').files = dt.files;
        $('sw-music-file').dispatchEvent(new Event('change', { bubbles: true })); await wait(300);
        return { music: sw.music, name: $('sw-music-name').textContent, clearHidden: $('sw-music-clear').hidden, calls: calls().map((c) => c.u) };`)],
    ["upload-file-without-audio", swRun(`sw.music = null; swSyncMusic();
        const dt = new DataTransfer(); dt.items.add(new File(['x'], 'pic.mp4', { type: 'video/mp4' })); $('sw-music-file').files = dt.files;
        $('sw-music-file').dispatchEvent(new Event('change', { bubbles: true })); await wait(300);
        return { music: sw.music, error: $('sw-error').textContent };`)],
    ["functions", swRun(`const out = {}; for (const n of ['swSyncMusic','swRun','swClipLinks','swSyncClips','swSaveInputs','swRestoreInputs','swAnalyze','swStartJob','renderSwResult']) out[n] = exists(n); return out;`)],
  ],
};

// ---- Trang Quy trình 1 (pages/flow/run.js): luồng chạy tay chỉ điều phối, mọi quyết định do server làm. fetch trong trang
// được thay bằng bản giả cho 4 endpoint của luồng; ghi lại thứ tự gọi, nội dung gửi đi và trạng thái các bước.
const RUNSTUB = `
if (!window.__runStub) {
  window.__runStub = true; window.__calls = []; window.__processError = null; window.__review = null;
  const real = window.fetch.bind(window);
  const json = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json' } });
  const INFO = { det: { lang: 'zh', by: 'âm thanh' }, dropOrig: true, isVi: false, platform: 'YouTube', title: 'T', titleVi: 'Tv', descOrig: '', descVi: '',
    base: 'tv-base', url: '', libId: 'it01', libSplit: false, defLang: null, hardSubs: false, hardSubLang: null, coverSubs: false };
  window.fetch = async (url, opts = {}) => {
    const u = String(url), m = (opts.method || 'GET').toUpperCase();
    let body = null;
    try { body = typeof opts.body === 'string' ? JSON.parse(opts.body) : null; } catch {}
    const rec = () => window.__calls.push({ m, u, body });
    if (u === '/api/library' && m === 'POST') { rec(); return json({ status: 'exists', item: { id: 'it01' } }); }
    if (/^\\/api\\/library\\/[^/]+\\/transcript$/.test(u) && m === 'POST') { rec(); return json({ id: 'tj1' }); }
    if (u.endsWith('/ocr') && m === 'POST') { rec(); return json({ id: 'oj1' }); }
    if (u === '/api/edit/jobs/oj1') return json({ status: 'done', id: 'oj1', result: { lang: 'zh', cues: [[1, 2, '大家好'], [3, 3, '今天教你做红烧肉']], by: 'ocr' } });
    if (u === '/api/edit/jobs/tj1') return json({ status: 'done', id: 'tj1', result: { lang: 'zh', cues: [[0, 2, '你好'], [2.5, 2, '再见']], by: 'asr' } });
    if (/^\\/api\\/library\\/[^/]+\\/process$/.test(u) && m === 'POST') {
      rec();
      if (window.__processError) return json({ detail: window.__processError }, 409);
      return json({ id: 'dj1', info: { ...INFO, libId: u.split('/')[3] } });
    }
    if (u === '/api/edit/jobs/dj1') return json({ status: 'done', id: 'dj1', name: 'tv-base', files: [], files_public: [], meta: INFO,
      result: { langs: [{ code: 'vi', name: 'Tiếng Việt' }], lines: 2, src_lang: 'zh', has_video: false } });
    // Bước kiểm tra kết nối AI bắt buộc trước khi chạy (pages/flow/preflight.js, từ 16/10/2026): server thử nghiệm không đăng nhập AI nào nên
    // nó báo lỗi rồi mở hộp thoại chờ người bấm, kịch bản treo tới hết giờ. Trả "đã đăng nhập, kết nối tốt"; không ghi vào danh sách lời gọi.
    const pf = typeof WF_PF_TOOLS !== 'undefined' ? WF_PF_TOOLS : [];
    if (m === 'GET' && pf.some((t) => t.status === u)) return json({ browser: 'edge', logged_in_at: '2026-10-01T00:00:00' });
    if (m === 'POST' && pf.some((t) => t.test === u)) return json({ ok: true, ms: 5 });
    return real(url, opts);
  };
  window.wfrAsk = async (cues, lang, title) => { window.__review = { cues, lang, title }; return cues.map((c) => [c[0], c[1], c[2] + '!']); };
}`;
const RUNH = `
${RUNSTUB}
const calls = () => window.__calls.splice(0);
const stepStates = () => [...document.querySelectorAll('#wf-steps li')].map((li) => li.dataset.state + ':' + li.querySelector('small').textContent);
const item = async (id) => (await (await fetch('/api/library/' + id)).json());
const slim = (cs) => cs.map((c) => c.m + ' ' + c.u.replace(/it0\\d/, 'ITEM'));
`;
const runRun = (body) => run(`${RUNH} ${body}`);

const flowRun = {
  page: "flow",
  steps: [
    ["library-item", runRun(`const r = await wfRunOne({ lib: await item('it01'), quiet: true }); const cs = calls();
        const proc = cs.find((c) => c.u.endsWith('/process')).body, tr = cs.find((c) => c.u.endsWith('/transcript')).body;
        return { r, sequence: slim(cs), transcript: tr, process: { cues: proc.cues, cues_lang: proc.cues_lang, cues_by: proc.cues_by, music: proc.music,
          optionKeys: Object.keys(proc.options).sort(), langs: proc.options.langs, render: proc.options.render },
          steps: stepStates(), info: wf.info && wf.info.base, busy: wf.busy, error: $('wf-error').textContent };`)],
    ["review-edits-are-sent", runRun(`$('wf-review').checked = true;
        const r = await wfRunOne({ lib: await item('it01'), quiet: true }); const cs = calls(); $('wf-review').checked = false;
        return { r, asked: window.__review, sent: cs.find((c) => c.u.endsWith('/process')).body.cues, steps: stepStates() };`)],
    ["forced-language-is-the-hint", runRun(`const sel = $('wf-src-lang'); const opt = [...sel.options].find((o) => o.value === 'ja'); if (opt) sel.value = 'ja';
        await wfRunOne({ lib: await item('it01'), quiet: true }); const cs = calls(); sel.value = '';
        return { hint: cs.find((c) => c.u.endsWith('/transcript')).body, optionSrcLang: cs.find((c) => c.u.endsWith('/process')).body.options.src_lang };`)],
    // Tick "có phụ đề in trên hình": vẫn đi /transcript (server tự đọc chữ trên hình, tự dự phòng), gửi kèm vị trí chữ, KHÔNG dừng
    // chờ người duyệt (kể cả khi không tick duyệt) và không còn gọi riêng /ocr
    ["hard-subs-use-transcript-without-review", runRun(`$('wf-hardsub').checked = true; wfSyncHardSub();
        const sub = !$('wf-ocr-sub').hidden; $('wf-ocr-pos').value = 'middle'; window.__review = null;
        const r = await wfRunOne({ lib: await item('it01'), quiet: true }); const cs = calls();
        const tr = cs.find((c) => c.u.endsWith('/transcript'));
        const out = { r, subShown: sub, sequence: slim(cs), transcriptBody: tr && tr.body, noOcrCall: !cs.some((c) => c.u.endsWith('/ocr')),
          askedForReview: !!window.__review, steps: stepStates(), accSummary: $('wf-acc-src-s').textContent };
        $('wf-hardsub').checked = false; wfSyncHardSub(); $('wf-ocr-pos').value = 'bottom';
        return out;`)],
    ["server-refusal-is-shown", runRun(`window.__processError = 'Video đang trong quy trình, hãy chờ xong hoặc huỷ trước.';
        const r = await wfRunOne({ lib: await item('it01'), quiet: true }); calls(); window.__processError = null;
        return { r, steps: stepStates(), error: $('wf-error').textContent, busy: wf.busy, jobId: wf.jobId };`)],
    ["functions", runRun(`const out = {}; for (const n of ['wfRunOne','wfLibraryAnalysis','wfResume','wfEndNote','wfShowPartial','librarySaveLink','libraryTranscript','libraryProcess']) out[n] = exists(n);
        for (const n of ['wfTranslate','wfTranslateMeta','splitForTranslate','guessLangFromText','wfqDetail']) out[n] = exists(n); return out;`)],
  ],
};

// ---- Trang Tải video, khung Lồng tiếng (pages/dubbox.js): cùng đường với tab Quy trình (lưu link vào Kho → lấy lời gốc →
// chạy), chỉ khác tuỳ chọn gửi lên. fetch được thay bằng bản giả như ở kịch bản flowRun.
const downloadDub = {
  page: "download",
  steps: [
    ["build-form", runRun(`await initDubBox(); const langs = [...$('dub-langs').querySelectorAll('input')];
        for (const c of langs) c.checked = c.value === 'vi' || c.value === 'en';
        return { langs: langs.length, formShown: $('dub-form').style.display !== 'none', src: [...$('dub-src').options].map((o) => o.value) };`)],
    ["run-through-the-library", runRun(`$('url').value = 'https://youtu.be/k1'; $('dub-gender').value = 'Male';
        $('dub-zip').checked = true; $('dub-mux').checked = true; $('dub-render').checked = true; $('dub-burn').checked = false;
        $('dub-run').click(); for (let i = 0; i < 80 && dub.busy; i++) await wait(100);
        const cs = calls(); const proc = cs.find((c) => c.u.endsWith('/process')).body, tr = cs.find((c) => c.u.endsWith('/transcript')).body;
        return { sequence: slim(cs), transcript: tr, cues: proc.cues, cues_lang: proc.cues_lang, cues_by: proc.cues_by,
          langs: proc.options.langs, gender: proc.options.gender, render: proc.options.render, burn: proc.options.burn_subs,
          zip: proc.make_zip, mux: proc.mux_video, result: $('dub-result').textContent.slice(0, 60), error: $('dub-error').textContent, busy: dub.busy };`)],
    ["always-recognize-speech", runRun(`$('url').value = 'https://youtu.be/k1'; $('dub-src').value = 'stt'; $('dub-zip').checked = false; $('dub-mux').checked = false;
        $('dub-run').click(); for (let i = 0; i < 80 && dub.busy; i++) await wait(100);
        const cs = calls(); $('dub-src').value = 'auto';
        return { transcript: cs.find((c) => c.u.endsWith('/transcript')).body, zip: cs.find((c) => c.u.endsWith('/process')).body.make_zip,
          mux: cs.find((c) => c.u.endsWith('/process')).body.mux_video };`)],
    ["server-refusal-is-shown", runRun(`window.__processError = 'Video đang trong quy trình, hãy chờ xong hoặc huỷ trước.';
        $('url').value = 'https://youtu.be/k1'; $('dub-run').click(); for (let i = 0; i < 80 && dub.busy; i++) await wait(100);
        calls(); window.__processError = null;
        return { error: $('dub-error').textContent, result: $('dub-result').textContent, busy: dub.busy, runDisabled: $('dub-run').disabled };`)],
    ["validation", runRun(`$('url').value = ''; $('dub-run').click(); await wait(50); const a = $('dub-error').textContent;
        $('url').value = 'https://youtu.be/k1'; for (const c of $('dub-langs').querySelectorAll('input')) c.checked = false;
        $('dub-run').click(); await wait(50); const b = $('dub-error').textContent;
        return { noUrl: a, noLang: b, calls: calls().length };`)],
    ["functions", runRun(`const out = {}; for (const n of ['initDubBox','startDub','renderDubResult','resetDubBox','librarySaveLink','libraryTranscript','libraryProcess','libraryDetail']) out[n] = exists(n);
        for (const n of ['viFirst','isCnPlatform']) out[n] = exists(n); return out;`)],
  ],
};

// ---- Trang Kho (pages/library.js): tab, bộ lọc, tìm kiếm, chọn nhiều, trình phát, link tải, dán link
const LIBH = `
const all = (sel) => [...document.querySelectorAll(sel)];
const cards = () => all('#lib-grid .vcard').length;
const fire = (el, v, ev = 'change') => { el.value = v; el.dispatchEvent(new Event(ev, { bubbles: true })); };
const tabBtn = (t) => all('.lib-tab').find((b) => b.dataset.tab === t);
const ready = async (ms = 20) => { await wait(ms); await lib.busy; await wait(20); };   // Kho phân trang: bộ lọc đọc lại từ server, ô tìm chờ 250 ms
`;
const libRun = (body) => run(`${LIBH} ${body}`);

const library = {
  page: "library",
  steps: [
    ["loaded", libRun(`return { locale: navigator.language, items: lib.items.length, tab: lib.tab, src: $('lib-count-source').textContent, prod: $('lib-count-product').textContent,
        cards: cards(), summary: $('lib-summary').textContent, stats: all('#lib-stats .lib-chip').map((t) => t.textContent),
        platforms: [...$('lib-platform').options].map((o) => o.value), channels: [...$('lib-channel').options].map((o) => o.value),
        empty: $('lib-empty').style.display, folderShown: $('lib-folder').textContent.length > 0 };`)],
    ["tabs", libRun(`const out = {};
        for (const b of all('.lib-tab')) { b.click(); await ready(100);
          out[b.dataset.tab] = { cards: cards(), selected: b.getAttribute('aria-selected'), filesHidden: $('lib-files').hidden,
            statusShown: $('lib-status').style.display !== 'none', note: $('lib-tab-note').textContent.slice(0, 30), summary: $('lib-summary').textContent }; }
        tabBtn('source').click(); await ready(100); out.back = cards(); return out;`)],
    ["filters", libRun(`const out = {};
        fire($('lib-platform'), 'YouTube'); await ready(); out.youtube = { cards: cards(), channels: [...$('lib-channel').options].map((o) => o.value) };
        fire($('lib-channel'), 'Kênh Ẩm Thực'); await ready(); out.channel = cards();
        fire($('lib-platform'), ''); await ready(); out.platformReset = { cards: cards(), channel: $('lib-channel').value };
        for (const s of ['todo', 'active', 'done', 'error', '']) { fire($('lib-status'), s); await ready(); out['status:' + s] = cards(); }
        fire($('lib-q'), 'phở', 'input'); await ready(300); out.search = cards();
        fire($('lib-q'), 'zzzz-khong-co', 'input'); await ready(300); out.none = { cards: cards(), empty: $('lib-empty').textContent };
        fire($('lib-q'), '', 'input'); await ready(300); out.back = cards(); return out;`)],
    ["selection", libRun(`const boxes = all('#lib-grid .vsel'); const out = { boxes: boxes.length };
        const bar = () => ({ n: lib.selected.size, text: $('lib-select-count').textContent, join: $('lib-join').disabled, split: $('lib-split').disabled,
          process: $('lib-process').disabled, none: $('lib-select-none').disabled, hidden: $('lib-select-bar').hidden });
        out.start = bar(); boxes[0].click(); await wait(20); out.one = bar(); boxes[1].click(); await wait(20); out.two = bar();
        $('lib-select-none').click(); await wait(20); out.cleared = bar(); $('lib-select-all').click(); await ready(); out.all = bar();
        $('lib-select-none').click(); await wait(20); out.end = bar(); return out;`)],
    ["studio-bar", libRun(`return { syncHidden: $('lib-studio-sync').hidden, pickHidden: $('lib-studio-pick').hidden, pages: [...$('lib-studio-page').options].map((o) => o.value) };`)],
    ["player", libRun(`const item = lib.items.find((i) => !i.missing && i.platform === 'YouTube'); const out = {};
        openPlayer(item); await wait(150);
        out.open = { open: player.open, title: $('lp-title').textContent, meta: $('lp-meta').textContent, dl: $('lp-download').getAttribute('href'),
          link: $('lp-open').getAttribute('href'), src: lpVideo.getAttribute('src'), platform: player.dataset.platform };
        closePlayer(); await wait(100); out.closed = { open: player.open, src: lpVideo.getAttribute('src'), item: lp.item };
        const missing = { ...item, missing: true }; openPlayer(missing); await wait(50); out.missingOpens = player.open; return out;`)],
    ["stages", libRun(`const out = {};
        const read = () => ({ hidden: $('lp-stages').hidden, note: $('lp-stages-note').textContent.slice(0, 40),
          rows: all('#lp-stages-list li').map((li) => li.querySelector('.ls-name').textContent + ':' + li.querySelector('.flow-badge').dataset.state + ':' + li.querySelectorAll('button').length) });
        // it06 có dấu "đang chạy" nhưng server tự gỡ khi khởi động (tác vụ không còn), nên giả lập bằng bản sao của it02
        const base = (id) => libGetItem(id);
        const cases = { it02: await base('it02'), it01: await base('it01'), it05: await base('it05'),
          running: { ...(await base('it02')), flow: { status: 'running', by: 'Quy trình A', langs: [] } } };
        for (const [name, item] of Object.entries(cases)) {
          openPlayer(item); await wait(500); out[name] = read(); closePlayer(); await wait(50);
        }
        return out;`)],
    ["studio-retry-note", libRun(`const base = { status: 'error', error: 'Studio trả mã 500', page: 'pagethu', targets: ['facebook'], dang: {} };
        const at = Date.UTC(2026, 9, 12, 3, 5) / 1000;
        const note = (p) => studioRetryNote({ ...base, ...p });
        const badge = studioBadge({ publish: { ...base, attempts: 3 } });
        return { fresh: note({}), retrying: note({ attempts: 1, retry_at: at }).replace(/\\d{2}:\\d{2}/, 'HH:MM'), spent: note({ attempts: 3 }),
          notError: studioRetryNote({ status: 'sent' }), badgeTitle: badge.title, badgeText: badge.textContent.trim() };`)],
    // Đăng bằng trình duyệt: trạng thái từng nơi cần đăng, huy hiệu trên thẻ, menu ⋯ và bảng trong hộp xem video (pages/library/dang-bai.js)
    ["dang-bai", libRun(`const out = {}; const base = lib.items.find((i) => !i.missing && i.platform === 'YouTube'); const nowS = Date.now() / 1000;
        const mk = (publish) => ({ ...base, id: 'dbx01', product: { source_id: null }, completed: false, split: false,
          publish: { via: 'browser', status: 'partial', page: 'p1', targets: ['youtube', 'facebook'], dang: { youtube: { link: 'https://youtu.be/abc' } }, error: null, sent_at: '2026-10-28T03:00:00', attempts: 0, ...publish } });
        const fb = (o) => ({ id: 'v1', ma_muc: 'dbx01', nen_tang: 'facebook', trang_thai: 'running', buoc: 'Đang chuyển bước...', luc: nowS - 45 * 60, ...o });
        const read = (item, viec) => { kd.viec = viec; return kdStates(item).map((s) => s.nt + ':' + s.state + ':' + s.chip); };
        out.stuck = read(mk({}), [fb({})]);
        out.running = read(mk({}), [fb({ luc: nowS - 120 })]);
        out.orphan = read(mk({}), []);
        out.error = read(mk({ status: 'error', error: 'Facebook: Hết thời gian chờ' }), []);
        out.check = read(mk({ status: 'error', error: 'Facebook: Đã bấm Đăng', dang_do: { facebook: { da_bam: true, thu: 1 } } }), []);
        out.done = read(mk({ status: 'published', dang: { youtube: { link: '' }, facebook: { link: '' } } }), []);
        const cardOf = (item) => { const c = buildCard(item); return { chips: [...c.querySelectorAll('.pub-chips .flow-badge')].map((b) => b.textContent.trim()),
          menu: [...c.querySelectorAll('.vmenu-item')].map((b) => b.textContent.trim()).filter((t) => /Đăng/.test(t)) }; };
        kd.viec = []; out.card = cardOf(mk({})); out.cardDone = cardOf(mk({ status: 'published', dang: { youtube: { link: '' }, facebook: { link: '' } } }));
        kdRenderPanel(mk({ status: 'error', error: 'Facebook: Hết thời gian chờ' }));
        out.panel = { hidden: $('lp-dang').hidden, sum: $('lp-dang-sum').textContent, note: $('lp-dang-note').textContent.slice(0, 30),
          rows: all('#lp-dang-list li').map((li) => li.dataset.state + ':' + li.querySelector('.ld-detail').textContent.slice(0, 30) + ':' + [...li.querySelectorAll('button')].map((b) => b.textContent).join('/')) };
        const rowsOf = () => all('#lp-dang-list li').map((li) => li.dataset.state + ':' + [...li.querySelectorAll('button')].map((b) => b.textContent).join('/'));
        kd.viec = [fb({})]; kdRenderPanel(mk({})); out.panelStuck = { rows: rowsOf(), note: $('lp-dang-note').textContent.slice(0, 30) };
        kd.viec = [fb({ luc: nowS - 60, trang_thai: 'queued' })]; kdRenderPanel(mk({})); out.panelQueued = rowsOf();
        kd.viec = []; kdRenderPanel(mk({ status: 'error', error: 'Facebook: Đã bấm Đăng', dang_do: { facebook: { da_bam: true, thu: 1 } } })); out.panelCheck = { rows: rowsOf(), note: $('lp-dang-note').textContent.slice(0, 30) };
        kdRenderPanel({ ...base, publish: null }); out.panelNone = $('lp-dang').hidden;
        kd.viec = []; return out;`)],
    ["download-links", libRun(`const split = await libGetItem('it04'); const one = await libGetItem('it06');
        return { video: itemDownloadHref(one), audio: itemDownloadHref(split, true), splitMeta: itemMeta(split), meta: itemMeta(one) };`)],
    ["add-links", libRun(`const out = {};
        out.parsed = parseLinks('  https://a.com/x  junk\\nhttp://b.org/y https://a.com/x ftp://z\\n');
        $('lib-add-toggle').click(); await wait(30); out.open = { open: $('lib-add').open, aria: $('lib-add-toggle').getAttribute('aria-expanded') };
        $('lib-urls').value = ''; $('lib-add-btn').click(); await wait(50); out.empty = $('lib-add-note').textContent;
        $('lib-urls').value = 'chi co chu khong co link'; $('lib-add-btn').click(); await wait(50); out.junk = $('lib-add-note').textContent;
        $('lib-add-toggle').click(); await wait(30); out.closed = { open: $('lib-add').open, aria: $('lib-add-toggle').getAttribute('aria-expanded') };
        out.row = addResultRow({ url: 'https://x.y/z', status: 'exists', title: 'Có sẵn' }).textContent;
        out.rowErr = addResultRow({ url: 'https://x.y/z', status: 'error', error: 'Lỗi thử' }).textContent; return out;`)],
    ["functions", libRun(`const names = ['loadLibrary','fillSelect','renderFilters','visibleItems','renderStats','setTab','renderJobs','itemMeta','summaryOf','groupDetails',
        'renderLibrary','buildCard','studioBadge','sendToStudio','loadStudioPick','itemDownloadHref','downloadItem','deleteItem','openPlayer','closePlayer',
        'updateSelectBar','setLibSelected','mediaToolPost','clearLibSelection','parseLinks','addResultRow','addLinks','loadStages','rerunStage'];
        const out = {}; for (const n of names) out[n] = exists(n); return out;`)],
    // Hộp xem video: so sánh thành phẩm với video gốc, Trước/Sau (pages/library/player.js)
    ["player-compare", libRun(`const out = {}; await setTab('product'); await wait(100);
        const prod = lib.items.find((i) => i.source_id && !i.missing); out.hasProduct = !!prod; if (!prod) return out;
        openPlayer(prod); await wait(300);
        out.start = { btn: !$('lp-compare-btn').hidden, compareHidden: $('lp-compare').hidden, pressed: $('lp-compare-btn').getAttribute('aria-pressed') };
        $('lp-compare-btn').click(); await wait(100);
        out.on = { shown: !$('lp-compare').hidden, src: lpSrcVideo.getAttribute('src'), muted: lpSrcVideo.muted, label: $('lp-compare-btn').textContent };
        $('lp-src-sound').click(); out.sound = { srcMuted: lpSrcVideo.muted, mainMuted: lpVideo.muted };
        $('lp-compare-btn').click(); out.off = { hidden: $('lp-compare').hidden, src: lpSrcVideo.getAttribute('src'), mainMuted: lpVideo.muted };
        out.nav = { pos: $('lp-pos').textContent, prev: $('lp-prev').disabled, next: $('lp-next').disabled };
        stepPlayer(1); await wait(100); out.afterNext = lp.item && lp.item.id === prod.id ? 'same' : 'moved';
        closePlayer(); await setTab('source'); await wait(100);
        const plain = lib.items.find((i) => !i.source_id && !i.missing); openPlayer(plain); await wait(200);
        out.plain = { btnHidden: $('lp-compare-btn').hidden, nav: $('lp-pos').textContent }; closePlayer();
        return out;`)],
    // Gợi ý dọn video gốc (pages/library/cleanup.js). Để cuối vì bước dọn thật đổi dữ liệu Kho mẫu.
    ["cleanup", libRun(`const out = {}; const rows = () => all('#lib-clean-list .lib-clean-row').map((r) => r.textContent.split(/ +/).join(' ').trim());
        tabBtn('files').click(); await wait(400);
        out.default = { sum: $('lib-clean-sum').textContent, rows: rows(), go: $('lib-clean-go').disabled, all: $('lib-clean-all').disabled };
        const box = $('lib-clean-unposted'); box.click(); await wait(400);
        out.unposted = { sum: $('lib-clean-sum').textContent, rows: rows(), go: $('lib-clean-go').disabled, all: $('lib-clean-all').textContent };
        $('lib-clean-all').click(); out.picked = { sum: $('lib-clean-sum').textContent, go: $('lib-clean-go').disabled, all: $('lib-clean-all').textContent };
        const before = await libGetItem('it02', true);
        $('lib-clean-go').click(); await wait(200);
        const dlg = document.querySelector('dialog.confirm-dlg');
        out.confirm = dlg ? { title: dlg.querySelector('h3').textContent, danger: !!dlg.querySelector('.cf-danger'), text: dlg.querySelector('.dlg-inner').textContent.includes('CHƯA đăng') } : null;
        dlg.querySelector('.btn.secondary').click(); await wait(100);
        out.afterCancel = { archived: (await libGetItem('it02', true)).archived, rows: rows().length };
        $('lib-clean-go').click(); await wait(200); document.querySelector('dialog.confirm-dlg .cf-danger').click(); await wait(900);
        const after = await libGetItem('it02', true);
        out.done = { archived: after.archived, missing: after.missing, rows: rows().length, sum: $('lib-clean-sum').textContent, sizeBefore: before.size > 0, sizeAfter: after.size };
        return out;`)],
  ],
};

// ---- Hộp Cài đặt (shared/settings.js, nạp ở mọi trang; thử trên trang Tải video)
const SETH = `
const all = (sel) => [...document.querySelectorAll(sel)];
const fire = (el, v, ev = 'input') => { el.value = v; el.dispatchEvent(new Event(ev, { bubbles: true })); };
const stored = () => { try { return JSON.parse(localStorage.getItem(SETTINGS_KEY)); } catch { return 'ERR'; } };
const dlg = () => $('settings');
`;
const setRun = (body) => run(`${SETH} ${body}`);

const settingsDialog = {
  page: "download",
  steps: [
    ["defaults", setRun(`return { settings: JSON.parse(JSON.stringify(settings)), hash: h(JSON.stringify(settings)), stored: stored() };`)],
    ["open", setRun(`await openSettings(); await wait(400);
        return { open: dlg().open, state: formState(dlg()), langs: all('#set-langs label').map((l) => l.textContent.trim()),
          voicesHidden: $('set-voices').hidden, voiceNote: $('set-voices-note').textContent, voiceRows: all('#set-voices select').length,
          cookies: all('#ck-list > *').map((e) => e.textContent.trim().slice(0, 60)), ckNote: $('ck-note').textContent,
          ai: { note: $('ai-note').textContent.slice(0, 60), link: !!document.querySelector('#settings a[href="ai.html"]') },
          genres: all('#set-genre option').map((o) => o.value), preview: !!document.querySelector('#ss-preview, .ss-preview') };`)],
    ["gender-rate", setRun(`all('input[name="set-gender"]').find((r) => r.value === 'Male').click(); await wait(20);
        fire($('set-rate'), '20'); await wait(20);
        return { gender: settings.gender, rate: settings.rate, label: $('set-rate-l').textContent, stored: stored().gender };`)],
    ["checkboxes", setRun(`const out = {};
        for (const id of ['set-render', 'set-srt', 'set-fbsrt', 'set-burn']) { const el = $(id); if (!el.disabled) el.click(); await wait(20); out[id] = el.checked; }
        out.settings = { render: settings.render, srt: settings.srt, fbSrt: settings.fbSrt, burn: settings.burn }; return out;`)],
    ["languages", setRun(`const cbs = all('#set-langs input'); const out = { total: cbs.length };
        cbs[2].click(); await wait(20); cbs[3].click(); await wait(20); out.picked = settings.langs.slice();
        for (const c of cbs.filter((c) => c.checked)) { c.click(); await wait(10); }   // gỡ hết: phải giữ lại ít nhất một
        out.afterAll = settings.langs.slice(); return out;`)],
    ["voices", setRun(`const out = {}; const sels = all('#set-voices select'); out.n = sels.length;
        if (sels.length) { const s = sels[0]; fire(s, s.options[s.options.length - 1].value, 'change'); await wait(30); out.voiceBy = JSON.parse(JSON.stringify(settings.voiceBy)); }
        $('set-voices-more').click(); await wait(30); out.fold = { open: voicesOpen, text: $('set-voices-more').textContent.trim() };
        $('set-voices-more').click(); await wait(30); out.fold2 = voicesOpen; return out;`)],
    ["sub-style", setRun(`fire($('ss-size'), '7'); fire($('ss-outline'), '3'); fire($('ss-margin'), '10'); fire($('ss-color'), '#112233'); fire($('ss-outline-color'), '#445566');
        $('ss-bold').click(); $('ss-box').click(); await wait(30); fire($('ss-box-color'), '#778899'); fire($('ss-box-opacity'), '0.4');
        all('input[name="ss-pos"]').find((r) => r.value === 'top').click(); await wait(30);
        const s = $('ss-font'); fire(s, s.options[s.options.length - 1].value, 'change'); await wait(30);
        return { sub: JSON.parse(JSON.stringify(settings.subStyle)), body: subStyleBody(), boxOpts: $('ss-box-opts').hidden, sizeLabel: $('ss-size-l').textContent, stored: stored().subStyle };`)],
    ["genre-note", setRun(`const g = $('set-genre'); const out = { options: g.options.length };
        if (g.options.length > 1) { fire(g, g.options[1].value, 'change'); await wait(20); }
        fire($('set-note'), 'Giữ nguyên tên nhân vật', 'input'); await wait(20);
        out.settings = { genre: settings.genre, styleNote: settings.styleNote }; return out;`)],
    ["settings-saved", setRun(`return { stored: stored(), same: JSON.stringify(stored()) === JSON.stringify(settings), hash: h(JSON.stringify(settings)) };`)],
    ["reload-from-storage", setRun(`const fresh = loadSettings(); return { same: JSON.stringify(fresh) === JSON.stringify(settings), langs: fresh.langs, gender: fresh.gender };`)],
    ["reset", setRun(`$('set-reset').click(); await wait(100);
        return { settings: JSON.parse(JSON.stringify(settings)), hash: h(JSON.stringify(settings)), form: formState(dlg()) };`)],
    ["close", setRun(`$('set-close').click(); await wait(50); return { open: dlg().open };`)],
    ["functions", setRun(`const names = ['loadSettings','saveSettings','applySettings','voiceLabel','stopSample','playSample','buildSettingsVoices','updateVoicesFold',
        'buildSettingsLangs','subStyleBody','renderSubPreview','syncSubStyleForm','bindSubStyleForm','loadGenres','syncGenreSelects','syncSettingsForm','openSettings',
        'aiSummary','aiRequest','aiRefreshWarning','aiLoad','renderCookies','loadCookies','deleteCookies','clampNum'];
        const out = {}; for (const n of names) out[n] = exists(n); return out;`)],
    // Sao lưu cấu hình (shared/backup.js): xuất ra file (chặn tải thật), file sai thì báo ngay mà không gọi máy chủ
    ["backup", setRun(`const out = {}; let blob = null; const realURL = URL.createObjectURL, realClick = HTMLAnchorElement.prototype.click;
        URL.createObjectURL = (b) => { blob = b; return 'blob:test'; };
        HTMLAnchorElement.prototype.click = function () { out.download = this.download.replace(/[0-9]{4}-[0-9]{2}-[0-9]{2}/, 'YYYY-MM-DD'); };
        $('bk-export').click(); await wait(700);
        URL.createObjectURL = realURL; HTMLAnchorElement.prototype.click = realClick;
        const d = blob ? JSON.parse(await blob.text()) : null;
        out.bundle = d ? { app: d.app, version: d.version, keys: Object.keys(d).sort(), profiles: d.profiles.length, workflows: d.workflows.length, hasSettings: !!(d.browser && d.browser.settings) } : null;
        out.note = $('bk-note').textContent;
        const bad = new File(['{"app":"Khac"}'], 'x.json', { type: 'application/json' }); const dt = new DataTransfer(); dt.items.add(bad);
        $('bk-file').files = dt.files; $('bk-file').dispatchEvent(new Event('change', { bubbles: true })); await wait(300);
        out.badNote = $('bk-note').textContent;
        return out;`)],
    // Phím tắt (shared/shortcuts.js): n nhảy tới ô link, ? mở bảng, không làm gì khi đang gõ; chuyển trang (g + phím) không thử vì làm tải lại trang
    ["shortcuts", setRun(`const out = {}; const press = (key, target) => (target || document.body).dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
        if (dlg().open) dlg().close();
        document.activeElement.blur(); press('n'); out.nFocus = document.activeElement.id;
        document.activeElement.blur(); const q = $('top-q'); q.focus(); press('?', q); out.helpWhileTyping = !!document.querySelector('dialog.kb-dlg');
        q.blur(); press('?'); await wait(50); const kb = document.querySelector('dialog.kb-dlg');
        out.help = kb ? { open: kb.open, rows: kb.querySelectorAll('dt').length, first: kb.querySelector('dt').textContent, title: kb.querySelector('h3').textContent } : null;
        press('n'); out.nInsideDialog = document.activeElement.id;
        kb.querySelector('button').click(); await wait(50); out.closed = !document.querySelector('dialog.kb-dlg');
        press('g'); press('z'); out.stillHere = location.pathname.split('/').pop();
        $('kb-btn').click(); await wait(50); out.btn = !!document.querySelector('dialog.kb-dlg'); document.querySelector('dialog.kb-dlg button').click(); await wait(50);
        return out;`)],
  ],
};

// ---- Khung "Tác vụ nền" nổi (js/shared/activity.js): thay phản hồi của /api/activity bằng dữ liệu cố định
const ACT_T = 1790000000;
const ACT_CRAWL = {
  id: "c1", name: "小贝饿了", platform: "Bilibili", status: "running", total: 20, done: 3, saved: 1, skipped: 1, failed: 1,
  current: "Video đang xử lý", error: null, created: ACT_T, finished_at: null,
  log: [{ title: "Video A", status: "saved", error: null, at: ACT_T + 1 }, { title: "Video B", status: "skipped", error: null, at: ACT_T + 2 },
        { title: "Video C", status: "failed", error: "491011 bytes read", at: ACT_T + 3 }],
};
const ACT_STUB = `
if (!window.__actStubbed) {
  const real = window.fetch;
  window.fetch = (u, ...r) => String(u).includes('/api/activity')
    ? Promise.resolve(new Response(JSON.stringify(window.__actNow), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    : real(u, ...r);
  window.__actStubbed = true;
}
const setAct = async (d) => { window.__actNow = d; window.dispatchEvent(new Event('autoreup:activity')); await wait(150); };
const box = () => document.getElementById('ar-activity');
const text = (sel) => [...box().querySelectorAll(sel)].map((n) => n.textContent.trim());
`;
const actRun = (body) => run(ACT_STUB + body);
const actCrawl = (over) => JSON.stringify({ ...ACT_CRAWL, ...over });
const activity = {
  page: "library",
  steps: [
    ["hidden-when-idle", actRun(`await setAct({ crawls: [], jobs: [], runs: [], now: ${ACT_T} });
      return { exists: !!box(), hidden: box().hidden };`)],
    ["running", actRun(`await setAct({ crawls: [${actCrawl({})}], jobs: [], runs: [], now: ${ACT_T + 5} });
      return { hidden: box().hidden, head: text('.act-head-t'), cards: box().querySelectorAll('.act-card').length, title: text('.act-title'),
               chip: text('.act-chip'), sum: text('.act-sum'), cur: text('.act-cur'), logRows: text('.act-log li .act-log-t'),
               logStates: [...box().querySelectorAll('.act-log li')].map((l) => l.dataset.state), actions: text('.act-link'),
               bar: box().querySelector('.act-bar > div').style.width };`)],
    ["collapse-and-expand", actRun(`const toggle = () => box().querySelector('.act-head button[aria-expanded]');
      toggle().click(); await wait(50);
      const collapsed = { body: !!box().querySelector('.act-body'), cls: box().classList.contains('collapsed') };
      toggle().click(); await wait(50);
      return { collapsed, expanded: { body: !!box().querySelector('.act-body'), cls: box().classList.contains('collapsed') },
               stored: localStorage.getItem('autoreup-activity-collapsed') };`)],
    // 26/11/2026: không còn việc chạy thì khung thu gọn một dòng (bấm ▲ mới thấy thẻ); lần lưu kênh "không có gì mới" không hiện; trùng kênh giữ lần mới nhất
    ["finished-then-dismiss", actRun(`const done = ${actCrawl({ status: "done", done: 20, saved: 17, skipped: 1, failed: 2, current: null, finished_at: ACT_T + 60 })};
      await setAct({ crawls: [done], jobs: [], runs: [], now: ${ACT_T + 70} });
      const collapsed = { cls: box().classList.contains('collapsed'), cards: box().querySelectorAll('.act-card').length };
      box().querySelector('.act-head .act-ico').click(); await wait(50);
      const shown = { hidden: box().hidden, head: text('.act-head-t'), chip: text('.act-chip'), actions: text('.act-link') };
      [...box().querySelectorAll('.act-link')].find((b) => b.textContent === 'Ẩn').click(); await wait(50);
      return { collapsed, shown, afterDismiss: box().hidden };`)],
    ["quiet-crawls-are-hidden-and-deduped", actRun(`const yen = ${actCrawl({ id: "c-yen", status: "done", done: 2, total: 2, saved: 0, skipped: 2, failed: 0, current: null, finished_at: ACT_T + 60 })};
      await setAct({ crawls: [yen], jobs: [], runs: [], now: ${ACT_T + 70} });
      const quiet = box().hidden;
      const cu = ${actCrawl({ id: "c-cu", status: "done", saved: 3, failed: 0, current: null, finished_at: ACT_T + 10 })};
      const moi = ${actCrawl({ id: "c-moi", status: "done", saved: 5, failed: 0, current: null, finished_at: ACT_T + 50 })};
      await setAct({ crawls: [cu, moi, yen], jobs: [], runs: [], now: ${ACT_T + 70} });
      if (box().classList.contains('collapsed')) { box().querySelector('.act-head .act-ico').click(); await wait(50); }
      return { quiet, cards: box().querySelectorAll('.act-card').length, head: text('.act-head-t') };`)],
    ["old-results-are-not-shown", actRun(`const old = ${actCrawl({ id: "c-old", status: "done", finished_at: ACT_T - 5000 })};
      await setAct({ crawls: [old], jobs: [], runs: [], now: ${ACT_T} });
      return { hidden: box().hidden };`)],
    ["many-jobs-are-folded", actRun(`const jobs = Array.from({ length: 7 }, (_, i) => ({ id: 'j' + i, status: 'downloading', percent: 10 * i, url: 'u' + i, platform: 'Bilibili', title: 'V' + i }));
      await setAct({ crawls: [], jobs, runs: [], now: ${ACT_T} });
      return { cards: box().querySelectorAll('.act-card').length, more: text('.act-more'), head: text('.act-head-t') };`)],
  ],
};


// ---- Trang Nhật ký lỗi (pages/log.js): gom lỗi, lọc theo loại, tìm chữ, sao chép chẩn đoán
const logPage = {
  page: "log",
  steps: [
    ["loaded", run(`await wait(500); return { events: logState.events.map((e) => e.kind + ':' + e.title + ':' + e.detail), rows: document.querySelectorAll('#log-list .log-row').length,
        kinds: [...$('log-kind').options].map((o) => o.value + '|' + o.textContent), note: $('log-note').textContent, emptyHidden: $('log-empty').hidden,
        link: document.querySelector('#log-list a.log-title') ? document.querySelector('#log-list a.log-title').getAttribute('href') : null,
        diagHead: logState.diagnostics.split(String.fromCharCode(10))[0] };`)],
    ["filter-search", run(`const out = {}; const rows = () => document.querySelectorAll('#log-list .log-row').length;
        $('log-kind').value = 'studio'; $('log-kind').dispatchEvent(new Event('change', { bubbles: true })); out.studio = { rows: rows(), note: $('log-note').textContent };
        $('log-kind').value = ''; $('log-kind').dispatchEvent(new Event('change', { bubbles: true }));
        const q = $('log-q'); q.value = 'khong-co-tu-nay'; q.dispatchEvent(new Event('input', { bubbles: true })); out.none = { rows: rows(), empty: !$('log-empty').hidden };
        q.value = 'lỗi thử'; q.dispatchEvent(new Event('input', { bubbles: true })); out.match = rows();
        return out;`)],
    ["copy", run(`let copied = ''; const real = navigator.clipboard && navigator.clipboard.writeText;
        Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (t) => { copied = t; } }, configurable: true });
        $('log-copy').click(); await wait(100);
        return { copied: copied.split(String.fromCharCode(10))[0], hasErrors: copied.includes('lỗi gần nhất'), noPath: !copied.includes(':' + String.fromCharCode(92)), toast: document.getElementById('toast').textContent };`)],
  ],
};
// ---- Trang Quy trình 1 (pages/flow/queue.js): bấm một bước ở dải công đoạn để chạy lại từ bước đó. Dải bấm được chỉ ở các bước
// mà nút Chạy tự làm; bấm thì hỏi xác nhận, POST .../stages/{key}/rerun (server xoá bước đó và các bước phụ thuộc) rồi chạy ngay.
// fetch, confirmDialog, toast, wfRunOne được thay bằng bản giả để ghi lại thứ tự gọi.
const RERUNH = `
if (!window.__rerunStub) {
  window.__rerunStub = true; window.__log = []; window.__rerunStatus = 200;
  const real = window.fetch.bind(window);
  window.fetch = async (url, opts = {}) => {
    const u = String(url), m = (opts.method || 'GET').toUpperCase();
    if (/\\/stages\\/[a-z]+\\/rerun$/.test(u) && m === 'POST') {
      window.__log.push(m + ' ' + u);
      return new Response(JSON.stringify(window.__rerunStatus === 200 ? { ok: true } : { detail: 'Video đang trong quy trình' }), { status: window.__rerunStatus, headers: { 'Content-Type': 'application/json' } });
    }
    return real(url, opts);
  };
  window.confirmDialog = async (msg) => { window.__log.push('confirm: ' + msg); return window.__confirm !== false; };
  window.toast = (m) => { window.__log.push('toast: ' + m); };
  window.wfRunOne = async (src) => { window.__log.push('run ' + src.lib.id + ' quiet=' + src.quiet); return { ok: true }; };
}
const STAGES = [
  { key: 'download', label: 'Tải về Kho', state: 'done', needs: [] },
  { key: 'transcript', label: 'Lời gốc', state: 'done', needs: ['download'] },
  { key: 'translate', label: 'Dịch', state: 'done', needs: ['transcript'] },
  { key: 'voice', label: 'Lồng tiếng', state: 'done', needs: ['translate'] },
  { key: 'render', label: 'Dựng video', state: 'done', needs: ['voice'] },
  { key: 'edit', label: 'Chỉnh sửa', state: 'off', needs: ['render', 'download'] },
  { key: 'cover', label: 'Ảnh bìa', state: 'pending', needs: ['download'] },
  { key: 'publish', label: 'Gửi Studio', state: 'pending', needs: ['render', 'edit', 'cover'] },
];
const log = () => window.__log.splice(0);
const keys = (list) => list.map((s) => s.key);
`;
const rerunRun = (body) => run(`${RERUNH} ${body}`);

const flowRerun = {
  page: "flow",
  steps: [
    ["after-follows-dependencies", rerunRun(`return { fromTranscript: keys(pipeAfter(STAGES, 'transcript')), fromRender: keys(pipeAfter(STAGES, 'render')),
        fromCover: keys(pipeAfter(STAGES, 'cover')), fromDownload: keys(pipeAfter(STAGES, 'download')), none: pipeAfter(null, 'x').length };`)],
    ["strip-only-clickable-when-asked", rerunRun(`const plain = document.createElement('ol'); renderPipelineStrip(plain, STAGES);
        const ol = document.createElement('ol'); const picked = [];
        renderPipelineStrip(ol, STAGES, { pick: (s) => picked.push(s.key), canPick: (s) => WF_RERUN_KEYS.includes(s.key) });
        const acts = [...ol.children].map((li) => li.classList.contains('pipe-step-act') ? li.getAttribute('role') + ':' + li.tabIndex : '-');
        ol.children[2].click(); ol.children[3].dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        ol.children[0].click();
        return { plain: plain.querySelectorAll('.pipe-step-act').length, acts, picked, title: ol.children[2].title };`)],
    ["rerun-confirms-resets-then-runs", rerunRun(`wfPipe.stages = STAGES; const item = { id: 'it01', title: 'Video A' };
        await wfRerunFrom(item, STAGES[2]); return log();`)],
    ["rerun-cancelled-at-confirm", rerunRun(`wfPipe.stages = STAGES; window.__confirm = false;
        await wfRerunFrom({ id: 'it01', title: 'Video A' }, STAGES[3]); window.__confirm = true; return log();`)],
    ["rerun-refused-by-server", rerunRun(`wfPipe.stages = STAGES; window.__rerunStatus = 409;
        await wfRerunFrom({ id: 'it01', title: 'Video A' }, STAGES[3]); window.__rerunStatus = 200; return log();`)],
    ["rerun-refused-while-busy", rerunRun(`wfPipe.stages = STAGES; wf.busy = true;
        await wfRerunFrom({ id: 'it01', title: 'Video A' }, STAGES[3]); wf.busy = false; return log();`)],
    ["progress-step-icons", rerunRun(`wfPipe.stages = STAGES; wfq.items = [{ id: 'it01', title: 'Video A', flow: null }]; wfq.focus = 'it01'; $('wf-steps').hidden = false;
        const shown = () => [...$('wf-steps').children].map((li) => { const b = li.querySelector('.wf-rerun'); return b ? (b.hidden ? 'hidden' : 'shown') : '-'; }).join(',');
        wfSyncStepRerun(); const idle = shown();
        wf.busy = true; wfSyncStepRerun(); const busy = shown(); wf.busy = false;
        wfq.focus = ''; wfSyncStepRerun(); const noVideo = shown();
        wfq.focus = 'it01'; wfSyncStepRerun();
        $('wf-steps').children[WF_STEP.VOICE].querySelector('.wf-rerun').click(); await wait(300);
        return { idle, busy, noVideo, title: $('wf-steps').children[WF_STEP.VOICE].querySelector('.wf-rerun').title, log: log() };`)],
    ["pick-another-video-resets-view", rerunRun(`wfq.items = [{ id: 'it01', title: 'A', flow: null }, { id: 'it02', title: 'B', flow: null }]; wfq.selected.clear();
        wfq.focus = 'it01'; wf.info = { libId: 'it01' }; wf.result = { id: 'j' }; $('wf-steps').hidden = false; $('wf-result').textContent = 'ket qua cu';
        wfq.selected.add('it01'); wfqSave(); const same = { steps: $('wf-steps').hidden, result: $('wf-result').textContent, info: !!wf.info };
        wfq.selected.add('it02'); wfqSave();
        return { same, other: { steps: $('wf-steps').hidden, result: $('wf-result').textContent, info: wf.info, res: wf.result, focus: wfq.focus } };`)],
    ["rerun-refused-for-running-item", rerunRun(`wfPipe.stages = STAGES;
        await wfRerunFrom({ id: 'it01', title: 'Video A', flow: { status: 'running' } }, STAGES[3]); return log();`)],
  ],
};
export default { schedule, scheduleSave, scheduleRefresh, ketQuaRefresh, flowRefresh, flow, flowRun, flowRerun, downloadDub, flowSwap, edit, library, settingsDialog, activity, logPage };
