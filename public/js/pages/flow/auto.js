// Tab Quy trình 1: lưu form thành quy trình theo lịch (wfAutoOptions, wfAutoLoad) và đặt lại giao diện.
/* ----- Quy trình theo lịch: lưu các tuỳ chọn của form thành quy trình chạy theo lịch (backend/services/tu_dong_hoa/quy_trinh.py) ----- */
// Ảnh chụp các lựa chọn hiện tại: form Quy trình 1 + phần liên quan trong Cài đặt (giọng, tốc độ, kiểu phụ đề...)
function wfAutoOptions() {
  const render = $("wf-render").checked;
  const gender = document.querySelector('input[name="wf-gender"]:checked').value;
  const auto = $("wf-auto-gender").checked;
  return {
    langs: [...$("wf-langs").querySelectorAll("input:checked")].map((i) => i.value),
    gender,
    auto_gender: auto,
    multi_voice: auto && $("wf-multi-voice").checked,
    cut_outro: render && $("wf-cut-outro").checked,
    voices: settingsVoices(gender),
    voices_by: auto ? { Female: settingsVoices("Female"), Male: settingsVoices("Male") } : null,   // server chọn theo giới tính nghe được
    rate: settings.rate,
    emotion: settings.emotion,
    render,
    export_srt: $("wf-srt").checked,
    burn_subs: render && $("wf-burn").checked,
    srt_facebook: settings.fbSrt,
    sub_style: subStyleBody(),
    genre: settings.genre || null,
    style_note: settings.styleNote || null,
    orig_volume: settings.origVol,
    duck: settings.duck,
    vi_keep: $("wf-vi-keep").checked,
    vi_default: $("wf-vi-default").value || null,
    src_lang: $("wf-src-lang").value || null,
    hard_subs: $("wf-hardsub").checked,
    hard_sub_lang: $("wf-hardsub").checked ? $("wf-hardsub-lang").value || null : null,
    cover: wfCoverBody(),
  };
}

async function wfAutoLoad() {
  let d;
  try {
    const res = await fetch("/api/workflows");
    d = await jsonOrEmpty(res);
    if (!res.ok) return;                         // Kho tắt hoặc chưa chạy local: không hiện khung
  } catch { return; }
  $("wf-auto").hidden = false;
  const sel = $("wf-auto-target");
  const cur = sel.value;
  sel.textContent = "";
  const none = document.createElement("option");
  none.value = "";
  none.textContent = "Tạo quy trình mới";
  sel.appendChild(none);
  for (const w of d.workflows) {
    const o = document.createElement("option");
    o.value = w.id;
    o.textContent = `Cập nhật tuỳ chọn: ${w.name}`;
    sel.appendChild(o);
  }
  sel.value = d.workflows.some((w) => w.id === cur) ? cur : "";
  $("wf-auto-name").hidden = !!sel.value;
}
$("wf-auto-target").addEventListener("change", () => { $("wf-auto-name").hidden = !!$("wf-auto-target").value; });

$("wf-auto-save").addEventListener("click", async () => {
  const options = wfAutoOptions();
  const id = $("wf-auto-target").value;
  const name = $("wf-auto-name").value.trim();
  if (!options.langs.length) return toast("Hãy chọn ít nhất một ngôn ngữ.");
  if (!id && !name) return toast("Hãy đặt tên cho quy trình mới.");
  const btn = $("wf-auto-save");
  btn.disabled = true;
  try {
    const res = await fetch(id ? `/api/workflows/${encodeURIComponent(id)}` : "/api/workflows", {
      method: id ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(id ? { options } : { name, options }),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được quy trình");
    $("wf-auto-name").value = "";
    $("wf-auto-note").textContent = id
      ? "Đã cập nhật tuỳ chọn. Nguồn video và lịch chạy đặt ở tab Lịch."
      : "Đã tạo quy trình. Vào tab Lịch để chọn nguồn video, đặt lịch và bật tự chạy.";
    await wfAutoLoad();
  } catch (e) {
    $("wf-auto-note").textContent = e.message;
  } finally {
    btn.disabled = false;
  }
});

function resetWorkflowView() {
  if (!wf.busy) {
    if (ed.inFlow) { wfUnmountEditor(); edPanelEl.style.display = "none"; document.body.classList.remove("editor-mode"); }
    wf.result = wf.edited = wf.sourceId = wf.info = null;
    $("wf-result").textContent = "";
    $("wf-steps").hidden = true;
  }
}

