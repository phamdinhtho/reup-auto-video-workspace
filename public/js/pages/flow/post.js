// Tab Quy trình 1: hai bước sau khi dựng video, chỉnh sửa tự động và đăng lên nền tảng bằng trình duyệt thật. Form chỉ chụp lựa chọn
// (wfPostOptions) rồi gửi cùng `options` của POST /api/library/{id}/process; server làm hết: chỉnh sửa nằm trong tác vụ lồng tiếng
// (DubJob.auto_edit), còn lưu thành phẩm và đăng do `quy_trinh._after_manual` làm khi tác vụ xong. Ở đây chỉ hiện tiến độ: bước
// "Chỉnh sửa tự động" theo chữ tiến độ của tác vụ, bước "Đăng lên nền tảng" theo công đoạn `publish` của video (GET /stages) và các
// việc đăng đang chạy (GET /api/dang). Mặc định TẮT cả hai và không nhớ lựa chọn đăng qua các lần mở trang: đăng công khai khó thu hồi.
const wfPost = { dich: [], nenTang: {}, seq: 0, edit: false };
const WF_POST_OFF = "Không bật: tick mục \"Chỉnh sửa và đăng\" ở form trước khi chạy";
const WF_POST_NAMES = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
const WF_POST_POLL_MS = 3000;
const WF_POST_MAX_MS = 30 * 60 * 1000;     // đăng chạy nền, mỗi lần một video và vài phút mỗi nơi: quá hạn này thì thôi theo dõi (việc vẫn chạy)

function wfPostChosen() {
  return [...$("wf-dang-list").querySelectorAll("input:checked")].map((i) => i.value);
}

function wfPostNames(ids) {
  return ids.map((id) => {
    const x = wfPost.dich.find((d) => d.id === id);
    return x ? `${x.ten} (${WF_POST_NAMES[x.nen_tang] || x.nen_tang})` : id;
  });
}

// Bật/tắt ô con và dòng tóm tắt; cả hai bước cần dựng lại video nên khoá khi tắt "Xuất video có tiếng lồng"
function wfPostSync() {
  const render = $("wf-render").checked;
  for (const id of ["wf-edit", "wf-dang"]) $(id).disabled = !render;
  const edit = render && $("wf-edit").checked;
  const dang = render && $("wf-dang").checked;
  $("wf-edit-sub").hidden = !edit;
  $("wf-dang-sub").hidden = !dang;
  const parts = [];
  if (edit) parts.push(`chỉnh sửa ${$("wf-edit-format").selectedOptions[0].textContent.split(" (")[0].toLowerCase()}`);
  if (dang) parts.push(wfPostChosen().length ? `đăng ${wfPostChosen().length} nơi` : "chưa chọn nơi đăng");
  $("wf-acc-post-s").textContent = !render ? "cần xuất video" : parts.join(" · ") || "tắt";
}

function wfPostRenderList(d) {
  const box = $("wf-dang-list");
  const keep = new Set(wfPostChosen());
  box.textContent = "";
  wfPost.dich = (d && d.dich) || [];
  wfPost.nenTang = (d && d.nen_tang) || {};
  for (const x of wfPost.dich) {
    const logged = !!(wfPost.nenTang[x.nen_tang] || {}).dang_nhap_luc;
    const label = document.createElement("label");
    label.className = "check";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.value = x.id;
    input.disabled = !logged;
    input.checked = logged && keep.has(x.id);
    input.autocomplete = "off";
    // Mỗi nền tảng chỉ một nơi đăng cho mỗi video (server từ chối nếu chọn hai): chọn nơi này thì bỏ chọn nơi khác cùng nền tảng
    input.addEventListener("change", () => {
      if (input.checked) for (const y of box.querySelectorAll("input")) if (y !== input && wfPost.dich.find((z) => z.id === y.value).nen_tang === x.nen_tang) y.checked = false;
      wfPostSync();
    });
    const t = document.createElement("span");
    t.textContent = `${x.ten} (${WF_POST_NAMES[x.nen_tang] || x.nen_tang})${logged ? "" : " · chưa đăng nhập"}`;
    label.append(input, t);
    box.appendChild(label);
  }
  const note = $("wf-dang-note");
  const missing = [...new Set(wfPost.dich.filter((x) => !(wfPost.nenTang[x.nen_tang] || {}).dang_nhap_luc).map((x) => WF_POST_NAMES[x.nen_tang]))];
  note.textContent = !d ? "Không hỏi được danh sách nơi đăng."
    : !wfPost.dich.length ? "Chưa lưu nơi đăng nào: vào trang Lịch, mục \"Nơi đăng\" để lưu kênh và đăng nhập."
    : missing.length ? `Chưa đăng nhập ${missing.join(", ")}: đăng nhập ở trang Lịch, mục "Nơi đăng". Video được đăng CÔNG KHAI ngay sau khi dựng xong, mỗi lần một video.`
    : "Video được đăng CÔNG KHAI ngay sau khi dựng xong (việc đăng chạy nền, mỗi lần một video). Sẽ hỏi xác nhận trước khi chạy.";
  wfPostSync();
}

async function wfPostLoad() {
  try {
    const res = await fetch("/api/dang");
    const d = await jsonOrEmpty(res);
    wfPostRenderList(res.ok ? d : null);
  } catch { wfPostRenderList(null); }
}

// Phần `options` thêm vào lần chạy tay. Chỉ có khoá khi bước đó được bật: không bật thì server chạy như trước (không lưu thành phẩm, không đăng)
function wfPostOptions() {
  const out = {};
  if (!$("wf-render").checked) return out;
  if ($("wf-edit").checked) {
    const num = (id) => Math.min(600, Math.max(0, Number($(id).value) || 0));
    out.auto_edit = { trim_start: num("wf-edit-trim-start"), trim_end: num("wf-edit-trim-end"), format: $("wf-edit-format").value, fit: $("wf-edit-fit").value };
  }
  const dich = $("wf-dang").checked ? wfPostChosen() : [];
  if (dich.length) { out.save_product = true; out.dang = { dich }; }
  return out;
}

// Trước khi chạy: bật đăng mà chưa chọn nơi nào thì dừng; có nơi đăng thì xác nhận vì đăng công khai khó thu hồi. Trả true nếu được chạy.
async function wfPostConfirm(videos) {
  if (!$("wf-render").checked || !$("wf-dang").checked) return true;
  const dich = wfPostChosen();
  if (!dich.length) { setWfError("Đã bật đăng lên nền tảng nhưng chưa chọn nơi đăng nào."); return false; }
  const msg = `${videos > 1 ? `${videos} video` : "Video"} sẽ được đăng CÔNG KHAI lên: ${wfPostNames(dich).join(", ")}, ngay sau khi dựng xong. Đăng công khai khó thu hồi, hãy chắc rằng đúng video và đúng nơi đăng.`;
  return confirmDialog(msg, { title: "Đăng công khai?", ok: "Chạy và đăng", cancel: "Không đăng lúc này", danger: true });
}

// Đầu mỗi lần chạy một video: hai bước luôn hiện để quan sát; không bật thì ghi rõ "Không bật" (và dải tiến độ của tác vụ lồng tiếng
// bỏ qua bước chỉnh sửa, xem wfDubProgress). Đặt lại về chờ và bỏ theo dõi video trước
function wfPostPrepare(post) {
  wfPost.seq++;
  wfPost.edit = !!post.auto_edit;
  wfStep(WF_STEP.EDIT, "pending", post.auto_edit ? "Sẽ chỉnh sửa tự động sau khi dựng xong" : WF_POST_OFF);
  wfStep(WF_STEP.PUBLISH, "pending", post.dang ? `Sẽ đăng lên ${wfPostNames(post.dang.dich).join(", ")} sau khi dựng xong` : WF_POST_OFF);
}

// Tác vụ lồng tiếng đã xong. Chỉnh sửa tự động nằm trong tác vụ nên biết kết quả ngay; đăng thì theo dõi tiếp ở nền
function wfPostAfterDub(libId, post, st) {
  if (post.auto_edit) {
    const err = st.result && st.result.edit_error;
    wfStep(WF_STEP.EDIT, err ? "error" : "done", err || "Đã chỉnh sửa tự động (khung hình, điểm cắt)");
  }
  if (post.dang) {
    wfStep(WF_STEP.PUBLISH, "run", "Đang lưu thành phẩm vào Kho và xếp hàng đăng...");
    wfPostWatch(libId, wfPost.seq, Date.now());
  }
}

async function wfPostFetch(url) {
  try {
    const res = await fetch(url);
    const d = await jsonOrEmpty(res);
    return res.ok ? d : null;
  } catch { return null; }
}

// Theo dõi công đoạn `publish` của video và các việc đăng của thành phẩm của nó, tới khi xong, lỗi, hoặc có lần chạy mới
async function wfPostWatch(libId, seq, t0) {
  while (seq === wfPost.seq && Date.now() - t0 < WF_POST_MAX_MS) {
    await new Promise((r) => setTimeout(r, WF_POST_POLL_MS));
    if (seq !== wfPost.seq) return;
    const [stages, dang] = await Promise.all([wfPostFetch(`/api/library/${encodeURIComponent(libId)}/stages`), wfPostFetch("/api/dang")]);
    wfq.focus = libId;
    wfPipe.sig = "";
    wfPipelineRefresh();
    wfqLoad();                                              // thành phẩm vừa lưu hiện ở danh sách Kho
    if (seq !== wfPost.seq) return;
    const pub = ((stages && stages.stages) || []).find((s) => s.key === "publish");
    const fresh = pub && pub.at && Date.parse(pub.at) >= t0 - 5000;   // dấu của lần chạy này, không phải của lần trước
    const products = new Set((wfq.products.get(libId) || []).map((p) => p.id));
    const lines = ((dang && dang.viec) || []).filter((v) => products.has(v.ma_muc)).map((v) =>
      `${v.ten}: ${v.trang_thai === "error" ? `lỗi, ${v.loi || ""}` : v.link ? `đã đăng ${v.link}` : v.buoc}`);
    if (fresh && pub.state === "done") return wfStep(WF_STEP.PUBLISH, "done", `${lines.join(" · ") || "Đã đăng"} · Đã chuyển sang Hoàn thành`);   // server đánh dấu khi mọi nơi đã chọn đăng xong
    if (fresh && pub.state === "failed") return wfStep(WF_STEP.PUBLISH, "error", pub.error || lines.join(" · ") || "Đăng lỗi");
    wfStep(WF_STEP.PUBLISH, "run", lines.join(" · ") || (fresh ? "Đang đăng..." : "Đang lưu thành phẩm vào Kho và xếp hàng đăng..."));
  }
  if (seq === wfPost.seq) wfStep(WF_STEP.PUBLISH, "pending", "Chưa thấy kết quả sau 30 phút. Việc đăng vẫn chạy nền: xem ở trang Lịch (mục Nơi đăng) hoặc nhãn trên thành phẩm ở tab Kho.");
}

$("wf-form").addEventListener("change", wfPostSync);
$("wf-form").addEventListener("input", wfPostSync);
wfPostSync();
wfPostLoad();
