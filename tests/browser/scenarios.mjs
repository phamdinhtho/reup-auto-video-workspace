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

// ---- Trang Quy trình: hàng đợi Kho, bộ lọc, tìm kiếm, form, đọc tuỳ chọn (pages/flow/)
const flow = {
  page: "flow",
  steps: [
    ["queue-loaded", run(`return { items: wfq.items.length, count: $('wfq-count').textContent, rows: document.querySelectorAll('#wfq-list .wfq-row').length, hidden: $('wf-queue').hidden };`)],
    ["filters", run(`const out = {}; for (const r of [...document.querySelectorAll('#wfq-state input')]) { r.click(); await wait(20); out[r.value] = document.querySelectorAll('#wfq-list .wfq-row').length; } return out;`)],
    ["pick-all", run(`document.querySelector('#wfq-state input[value=all]').click(); await wait(20); $('wfq-pick').click(); await wait(50);
        return { selected: wfq.selected.size, label: $('wf-run').querySelector('span').textContent, note: $('wf-bar-note').textContent, pending: wfqPending().length };`)],
    ["search", run(`const q = $('wfq-q'); q.value = 'phở'; q.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        const a = document.querySelectorAll('#wfq-list .wfq-row').length; q.value = 'zzzz-khong-co'; q.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        const b = document.querySelectorAll('#wfq-list .wfq-row').length; const hint = !!document.querySelector('#wfq-list .hint');
        q.value = ''; q.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        return { a, b, hint, back: document.querySelectorAll('#wfq-list .wfq-row').length };`)],
    ["clear", run(`$('wfq-clear').click(); await wait(30); return { selected: wfq.selected.size, label: $('wf-run').querySelector('span').textContent };`)],
    ["url-label", run(`const u = $('wf-url'); u.value = 'https://youtu.be/abc'; u.dispatchEvent(new Event('input', { bubbles: true })); await wait(20);
        const t = $('wf-bar-note').textContent; u.value = ''; u.dispatchEvent(new Event('input', { bubbles: true })); return t;`)],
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
    ["functions", run(`const names = ['wfAnalyze','wfRunOne','wfRunQueue','wfRun','renderWfResult','wfMountEditor','wfUnmountEditor','wfOnEdited','wfrRender','wfrAsk',
        'wfSyncBed','wfAutoOptions','wfAutoLoad','resetWorkflowView','wfLoadHistory','wfOpenJob','wfFollow','wfTranslate','initFlowTab','wfqLoad','wfqRender','fmtTime','stepBar'];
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
    ["watermark", run(`const t = $('e-wm-text'); t.value = 'ClipNest'; t.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        const s = $('e-wm-size'); s.value = '30'; s.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        return { label: $('e-wm-size-l') && $('e-wm-size-l').textContent };`)],
    ["logo-style", run(`const s = $('e-logo-size'); s.value = '25'; s.dispatchEvent(new Event('input', { bubbles: true })); await wait(30);
        return { size: $('e-logo-size-l') && $('e-logo-size-l').textContent };`)],
    ["cue-tools", run(`const out = {}; for (const id of ['e-ct-undo', 'e-ct-norm', 'e-cue-add', 'e-cue-del', 'e-cue-split', 'e-cue-merge']) {
        try { $(id).click(); out[id] = 'ok'; } catch (e) { out[id] = 'THROW ' + e.message; } await wait(15); }
        out.cues = (ed.cues || []).length; return out;`)],
    ["subtitle-parse", run(`return JSON.stringify(parseSubtitleFile('1\\n00:00:01,000 --> 00:00:02,500\\nXin chào\\n\\n2\\n00:00:03,000 --> 00:00:04,000\\nTạm biệt\\n', 'a.srt'));`)],
    ["selects", run(`const p = $('edit-panel'); let n = 0;
        for (const s of [...p.querySelectorAll('select')]) { if (s.options.length > 1) { s.selectedIndex = s.options.length - 1; s.dispatchEvent(new Event('change', { bubbles: true })); n++; await wait(15); } }
        return { n, state: formState(p), visible: vis(p) };`)],
    ["refresh-form", run(`refreshEditForm(); await wait(50); return { state: formState($('edit-panel')) };`)],
  ],
};

export default { schedule, flow, edit };
