/* Trang AI dịch: nhiều API key, chọn key đang dùng, model lấy tự động từ nhà cung cấp
   (server giữ key, không bao giờ trả lại giá trị: xem backend/ai/services/dich.py). */

let aikData = null;
const aikModels = new Map();   // id key -> { models, error }: danh sách model đã tải trong phiên này

function aikOption(value, text) {
  const o = document.createElement("option");
  o.value = value;
  o.textContent = text || value;
  return o;
}

// Đổ danh sách model vào ô chọn; model đang lưu mà không còn trong danh sách vẫn giữ để người dùng thấy
function aikFillModels(sel, models, current) {
  sel.textContent = "";
  for (const m of models) sel.appendChild(aikOption(m));
  if (current && !models.includes(current)) sel.insertBefore(aikOption(current, `${current} (không còn trong danh sách)`), sel.firstChild);
  sel.value = current || (models[0] || "");
}

async function aikLoadModels(k, sel, note, force) {
  const cached = aikModels.get(k.id);
  if (cached && !force) {
    aikFillModels(sel, cached.models, k.model);
    note.textContent = cached.error;
    return;
  }
  sel.disabled = true;
  note.textContent = "Đang lấy danh sách model...";
  try {
    const d = await aiRequest("GET", `/api/translate/keys/${encodeURIComponent(k.id)}/models`);
    aikModels.set(k.id, { models: d.models, error: "" });
    aikFillModels(sel, d.models, k.model);
    note.textContent = `${d.models.length} model dùng được để dịch.`;
  } catch (e) {
    aikModels.set(k.id, { models: [], error: e.message });
    aikFillModels(sel, [], k.model);
    note.textContent = e.message;
  } finally {
    sel.disabled = false;
  }
}

// Kiểm tra kết nối: dịch thử một câu bằng đúng model, địa chỉ và key đang nhập (chưa cần lưu)
async function aikCheck(body, note, btn) {
  btn.disabled = true;
  note.textContent = "Đang kiểm tra kết nối...";
  try {
    const d = await aiRequest("POST", "/api/translate/test", body);
    note.textContent = `✓ Kết nối được model ${d.model} (${d.ms} ms). "Hello, how are you today?" → "${d.sample}"`;
  } catch (e) {
    note.textContent = "✗ " + e.message;
  } finally {
    btn.disabled = false;
  }
}

// Nút chỉ có biểu tượng: tên nút ở tooltip và aria-label
function aikBtn(text, cls, icon) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "btn small icon-btn " + (cls || "secondary");
  b.title = text;
  b.setAttribute("aria-label", text);
  b.appendChild(iconEl(icon));
  return b;
}

function aikRow(k) {
  const row = document.createElement("div");
  row.className = "aik-row";

  const head = document.createElement("div");
  head.className = "aik-head";
  const name = document.createElement("span");
  name.className = "aik-name";
  name.textContent = k.label;
  const prov = document.createElement("span");
  prov.className = "hint";
  prov.textContent = k.provider_label;
  head.append(name, prov);
  if (k.active) {
    const badge = document.createElement("span");
    badge.className = "flow-badge";
    badge.dataset.state = "done";
    badge.textContent = "Đang dùng";
    head.appendChild(badge);
  }

  const modelBox = document.createElement("div");
  modelBox.className = "aik-keywrap";
  const sel = document.createElement("select");
  sel.setAttribute("aria-label", `Model của ${k.label}`);
  sel.autocomplete = "off";
  sel.appendChild(aikOption(k.model || "", k.model || "(chưa chọn model)"));
  const reload = aikBtn("Tải lại danh sách model", "", "ui-refresh");
  modelBox.append(sel, reload);

  const note = document.createElement("div");
  note.className = "hint";
  note.setAttribute("aria-live", "polite");

  const actions = document.createElement("div");
  actions.className = "ai-acts";
  if (!k.active) {
    const use = aikBtn("Dùng key này", "", "ui-check");
    use.addEventListener("click", () => aikAct("POST", `/api/translate/keys/${encodeURIComponent(k.id)}/activate`, note, "Đã chọn key này để dịch."));
    actions.appendChild(use);
  }
  const test = aikBtn("Kiểm tra kết nối", "", "ui-zap");
  test.addEventListener("click", () =>
    aikCheck({ provider: k.provider, base: k.base, model: sel.value || k.model, key_id: k.id }, note, test));
  const del = aikBtn("Xoá key", "", "ui-trash");
  del.addEventListener("click", async () => {
    if (!(await confirmDialog(`Xoá key "${k.label}" khỏi máy này?`, { title: "Xoá key AI?", ok: "Xoá key", danger: true }))) return;
    aikModels.delete(k.id);
    aikAct("DELETE", `/api/translate/keys/${encodeURIComponent(k.id)}`, note, "");
  });
  const edit = aikBtn("Sửa key", "", "ui-edit");
  let panel = null;
  edit.addEventListener("click", () => {
    if (panel) {
      panel.remove();
      panel = null;
      return;
    }
    panel = aikEditPanel(k, () => { if (panel) panel.remove(); panel = null; });
    row.insertBefore(panel, note);
  });
  actions.append(test, edit, del);

  sel.addEventListener("change", async () => {
    const model = sel.value;
    if (!model || model === k.model) return;
    sel.disabled = true;
    try {
      aikData = await aiRequest("PATCH", `/api/translate/keys/${encodeURIComponent(k.id)}`, { model });
      k.model = model;
      note.textContent = `Đã đổi model sang ${model}. Bấm Dịch thử để kiểm tra.`;
      aiRefreshWarning();
      aikStatus();
    } catch (e) {
      note.textContent = e.message;
    } finally {
      sel.disabled = false;
    }
  });
  reload.addEventListener("click", () => aikLoadModels(k, sel, note, true));

  head.appendChild(actions);                 // thao tác nằm cùng hàng với tên key
  const label = document.createElement("label");
  label.className = "e-field";
  label.append("Model", modelBox);
  row.append(head, label, note);
  aikLoadModels(k, sel, note, false);
  return row;
}

// Khung sửa một key: tên, địa chỉ API, key mới (để trống = giữ key cũ) và model tải động qua đúng địa chỉ đang nhập
function aikEditPanel(k, close) {
  const form = document.createElement("form");
  form.className = "aik-edit aik-grid";
  form.autocomplete = "off";
  const input = (type, value, ph) => {
    const i = document.createElement("input");
    i.className = "text-input";
    i.type = type;
    i.value = value || "";
    i.placeholder = ph || "";
    i.autocomplete = "off";
    i.spellcheck = false;
    return i;
  };
  const field = (text, el, wide) => {
    const l = document.createElement("label");
    l.className = "e-field" + (wide ? " aik-wide" : "");
    l.append(text, el);
    return l;
  };
  const label = input("text", k.label);
  label.maxLength = 40;
  const base = input("text", k.base, "https://.../v1");
  const key = input("password", "", "Để trống nếu giữ key đã lưu");
  const sel = document.createElement("select");
  sel.autocomplete = "off";
  sel.appendChild(aikOption(k.model || "", k.model || "(chưa chọn model)"));
  const load = aikBtn("Lấy danh sách model", "", "ui-refresh");
  const modelBox = document.createElement("span");
  modelBox.className = "aik-keywrap";
  modelBox.append(sel, load);
  const note = document.createElement("div");
  note.className = "hint aik-wide";
  note.setAttribute("aria-live", "polite");
  const save = document.createElement("button");
  save.type = "submit";
  save.className = "btn small";
  save.append(iconEl("ui-save"), "Lưu thay đổi");
  const check = aikBtn("Kiểm tra kết nối", "", "ui-zap");
  const cancel = aikBtn("Đóng khung sửa", "", "ui-x");
  const actions = document.createElement("div");
  actions.className = "aik-actions aik-wide";
  actions.append(save, check, cancel);
  form.append(field("Tên", label), field("API key mới", key), field("Địa chỉ API", base, true), field("Model", modelBox, true), actions, note);

  load.addEventListener("click", async () => {
    load.disabled = true;
    note.textContent = "Đang lấy danh sách model...";
    try {
      const d = await aiRequest("POST", "/api/translate/models", {
        provider: k.provider, api_key: key.value.trim() || null, base: base.value.trim() || null, key_id: k.id,
      });
      aikFillModels(sel, d.models, sel.value || k.model);
      note.textContent = `Có ${d.models.length} model để dịch.`;
    } catch (e) {
      note.textContent = e.message;
    } finally {
      load.disabled = false;
    }
  });
  check.addEventListener("click", () => aikCheck({
    provider: k.provider, api_key: key.value.trim() || null, base: base.value.trim() || null,
    model: sel.value || null, key_id: k.id,
  }, note, check));
  cancel.addEventListener("click", close);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    save.disabled = true;
    note.textContent = "Đang lưu...";
    try {
      aikData = await aiRequest("PATCH", `/api/translate/keys/${encodeURIComponent(k.id)}`, {
        label: label.value.trim() || null, base: base.value.trim() || null,
        api_key: key.value.trim() || null, model: sel.value || null,
      });
      aikModels.delete(k.id);   // địa chỉ hoặc key có thể đã đổi: tải lại danh sách model
      aikRender();
      aiRefreshWarning();
    } catch (err) {
      note.textContent = err.message;
      save.disabled = false;
    }
  });
  return form;
}

async function aikAct(method, url, note, okText) {
  try {
    aikData = await aiRequest(method, url);
    aikRender();
    aiRefreshWarning();
    if (okText) $("aik-status").textContent = okText;
  } catch (e) {
    note.textContent = e.message;
  }
}

function aikStatus() {
  $("aik-status").textContent = aiSummary(aikData);
}

function aikRender() {
  const d = aikData;
  $("aik-list").textContent = "";
  for (const k of d.keys) $("aik-list").appendChild(aikRow(k));
  $("aik-empty").hidden = d.keys.length > 0;
  $("aik-env").hidden = !d.env;
  aikStatus();
}

/* ----- Form thêm key ----- */
// Chọn nhà cung cấp thì điền sẵn địa chỉ gợi ý (sửa được); danh sách model tải lại qua địa chỉ này
function aikSyncProvider() {
  const p = aikData.providers.find((x) => x.id === $("aik-provider").value);
  $("aik-base").value = p ? p.base : "";
  $("aik-model-text").hidden = true;
  $("aik-model").hidden = false;
  $("aik-model").textContent = "";
  $("aik-model").disabled = true;
}

function aikModelValue() {
  return $("aik-model-text").hidden ? $("aik-model").value : $("aik-model-text").value.trim();
}

function aikFormBody() {
  return {
    provider: $("aik-provider").value,
    api_key: $("aik-key").value.trim() || null,
    base: $("aik-base").value.trim() || null,
  };
}

$("aik-provider").addEventListener("change", aikSyncProvider);

$("aik-eye").addEventListener("click", () => {
  const show = $("aik-key").type === "password";
  $("aik-key").type = show ? "text" : "password";
  aiSetBtn($("aik-eye"), show ? "Ẩn key" : "Hiện key");
  $("aik-eye").setAttribute("aria-pressed", String(show));
});

$("aik-load").addEventListener("click", async () => {
  const note = $("aik-note");
  const btn = $("aik-load");
  btn.disabled = true;
  note.textContent = "Đang lấy danh sách model...";
  try {
    const d = await aiRequest("POST", "/api/translate/models", aikFormBody());
    $("aik-model-text").hidden = true;
    aikFillModels($("aik-model"), d.models, d.default || "");
    $("aik-model").disabled = false;
    note.textContent = `Key dùng được. Có ${d.models.length} model để dịch, chọn một model rồi bấm Lưu key.`;
  } catch (e) {
    note.textContent = e.message;
    if ($("aik-provider").value === "custom") {   // nhà cung cấp tự chọn có thể không có danh sách: cho nhập tay
      $("aik-model").hidden = true;
      $("aik-model-text").hidden = false;
    }
  } finally {
    btn.disabled = false;
  }
});

$("aik-check").addEventListener("click", () =>
  aikCheck({ ...aikFormBody(), model: aikModelValue() || null }, $("aik-note"), $("aik-check")));

$("aik-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const note = $("aik-note");
  const btn = $("aik-save");
  btn.disabled = true;
  note.textContent = "Đang lưu...";
  try {
    aikData = await aiRequest("POST", "/api/translate/keys", {
      ...aikFormBody(),
      model: aikModelValue() || null,
      label: $("aik-label").value.trim() || null,
    });
    $("aik-key").value = "";
    $("aik-label").value = "";
    aikSyncProvider();
    aikRender();
    aiRefreshWarning();
    note.textContent = "Đã lưu. Bấm Dịch thử ở key vừa thêm để kiểm tra.";
  } catch (err) {
    note.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
});

// Đọc lại danh sách key sau khi công tắc ở khối "Thứ tự ưu tiên" đổi (aiorder.js)
async function aikReload() {
  try {
    aikData = await aiRequest("GET", "/api/translate/keys");
    aikRender();
  } catch { /* giữ bản đang hiện */ }
}

(async function aikInit() {
  try {
    aikData = await aiRequest("GET", "/api/translate/keys");
  } catch {
    $("aik-status").textContent = "Không đọc được cấu hình AI.";
    return;
  }
  const sel = $("aik-provider");
  for (const p of aikData.providers) sel.appendChild(aikOption(p.id, p.label));
  sel.value = "gemini";
  aikSyncProvider();
  aikRender();
})();
