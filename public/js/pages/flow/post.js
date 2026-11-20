// Tab Quy trình 1: bước sau khi dựng video, chỉnh sửa tự động. Form chỉ chụp lựa chọn (wfPostOptions) rồi gửi cùng `options` của
// POST /api/library/{id}/process; server làm hết: chỉnh sửa nằm trong tác vụ lồng tiếng (DubJob.auto_edit). Ở đây chỉ hiện tiến độ của bước
// "Chỉnh sửa tự động" theo chữ tiến độ của tác vụ. Mặc định TẮT.
// ĐĂNG KHÔNG CÒN Ở ĐÂY (06/11/2026): quy trình chỉ xử lý video; thành phẩm nằm trong Kho rồi tầng Studio mới đăng (trang Điều phối, việc "Đăng thành phẩm").
const wfPost = { seq: 0, edit: false };
const WF_POST_OFF = "Không bật: tick mục \"Chỉnh sửa tự động\" ở form trước khi chạy";

// Vùng che cố định (AutoEdit.regions): mỗi vùng {x, y, w, h, mode} theo tỉ lệ 0..1 của khung hình video gốc, che suốt video.
// Nhập bằng % cho dễ đọc. Ô của từng dòng không đặt id (các tính năng quét ô theo id của form, ví dụ preset, không cần biết chúng).
const WF_REGION_MAX = 6;
const WF_REGION_MODES = [["blur", "Xoá chữ"], ["box", "Hộp đen"], ["delogo", "Xoá logo"]];   // "blur": xoá bằng delogo từ 20/11/2026
const WF_REGION_FIELDS = [["x", "Trái"], ["y", "Trên"], ["w", "Rộng"], ["h", "Cao"]];
const wfRegions = [];

const wfPct = (v) => Math.round(v * 1000) / 10;   // 0,123 -> 12,3

// Đưa vùng về trong khung: không âm, không tràn mép, đủ lớn để ffmpeg xử lý được
function wfRegionClamp(r) {
  const c = (v, lo, hi) => Math.min(hi, Math.max(lo, Number.isFinite(v) ? v : lo));
  r.x = c(r.x, 0, 0.99);
  r.y = c(r.y, 0, 0.99);
  r.w = c(r.w, 0.01, 1 - r.x);
  r.h = c(r.h, 0.01, 1 - r.y);
  if (!WF_REGION_MODES.some(([m]) => m === r.mode)) r.mode = "blur";
  return r;
}

function wfRegionRow(r, idx) {
  const row = document.createElement("div");
  row.className = "wf-reg-row";
  const name = document.createElement("b");
  name.textContent = `Vùng ${idx + 1}`;
  row.appendChild(name);
  for (const [key, label] of WF_REGION_FIELDS) {
    const lab = document.createElement("label");
    lab.className = "wf-reg-f";
    lab.append(label + " ");
    const inp = document.createElement("input");
    inp.type = "number";
    inp.className = "text-input";
    inp.min = "0";
    inp.max = "100";
    inp.step = "0.5";
    inp.value = String(wfPct(r[key]));
    inp.setAttribute("aria-label", `${label} của vùng ${idx + 1} (% khung hình)`);
    inp.autocomplete = "off";
    inp.addEventListener("change", () => {
      r[key] = (Number(inp.value) || 0) / 100;
      wfRegionClamp(r);
      inp.value = String(wfPct(r[key]));                 // hiện lại giá trị đã chỉnh cho vừa khung
      for (const other of row.querySelectorAll("input")) other.value = String(wfPct(r[other.dataset.k]));
    });
    inp.dataset.k = key;
    lab.appendChild(inp);
    row.appendChild(lab);
  }
  const mode = document.createElement("select");
  mode.setAttribute("aria-label", `Cách che vùng ${idx + 1}`);
  mode.autocomplete = "off";
  for (const [m, text] of WF_REGION_MODES) mode.appendChild(new Option(text, m));
  mode.value = r.mode;
  mode.addEventListener("change", () => { r.mode = mode.value; });
  const del = document.createElement("button");
  del.type = "button";
  del.className = "btn secondary small";
  del.textContent = "Bỏ";
  del.title = `Bỏ vùng ${idx + 1}`;
  del.addEventListener("click", () => {
    wfRegions.splice(idx, 1);
    wfRegionsPaint();
  });
  row.append(mode, del);
  return row;
}

function wfRegionsPaint() {
  const list = $("wf-edit-reg-list");
  list.textContent = "";
  wfRegions.forEach((r, idx) => list.appendChild(wfRegionRow(r, idx)));
  $("wf-edit-reg-add").disabled = wfRegions.length >= WF_REGION_MAX;
  wfPostSync();
}

$("wf-edit-reg-add").addEventListener("click", () => {
  if (wfRegions.length >= WF_REGION_MAX) return;
  // Vùng mẫu ở góc trên phải (chỗ logo hay nằm), người dùng chỉnh lại theo video của mình
  wfRegions.push(wfRegionClamp({ x: 0.72, y: 0.03, w: 0.26, h: 0.1, mode: "delogo" }));
  wfRegionsPaint();
});

// Vừa tick ô che mà chưa có vùng nào: tạo sẵn một vùng để có gì mà chỉnh (bỏ hết vùng khi đang tick thì để trống, không tự thêm lại)
$("wf-edit-reg").addEventListener("change", () => {
  if ($("wf-edit-reg").checked && !wfRegions.length) $("wf-edit-reg-add").click();
});

// Các vùng gửi đi: chỉ khi ô che được tick
function wfPostRegions() {
  if (!$("wf-edit-reg").checked) return [];
  return wfRegions.map((r) => wfRegionClamp({ ...r })).map((r) => ({ x: r.x, y: r.y, w: r.w, h: r.h, mode: r.mode }));
}

// Cắt khung hình (AutoEdit.crop): vùng GIỮ LẠI theo % khung hình gốc; null khi ô không được tick. Đưa về trong khung, tối thiểu 20% mỗi chiều
function wfPostCrop() {
  if (!$("wf-edit-crop").checked) return null;
  const v = (id, lo, hi) => Math.min(hi, Math.max(lo, (Number($(id).value) || 0) / 100));
  const w = v("wf-edit-crop-w", 0.2, 1), h = v("wf-edit-crop-h", 0.2, 1);
  const x = v("wf-edit-crop-x", 0, 1 - w), y = v("wf-edit-crop-y", 0, 1 - h);
  return { x, y, w, h, scale: $("wf-edit-crop-scale").checked };
}

// Bật/tắt ô con và dòng tóm tắt; bước cần dựng lại video nên khoá khi tắt "Xuất video có tiếng lồng"
function wfPostSync() {
  const render = $("wf-render").checked;
  $("wf-edit").disabled = !render;
  const edit = render && $("wf-edit").checked;
  $("wf-edit-sub").hidden = !edit;
  const reg = $("wf-edit-reg").checked;
  $("wf-edit-reg-sub").hidden = !reg;
  const crop = $("wf-edit-crop").checked;
  $("wf-edit-crop-sub").hidden = !crop;
  const nReg = reg ? wfRegions.length : 0;
  $("wf-acc-post-s").textContent = !render ? "cần xuất video"
    : edit ? `chỉnh sửa ${$("wf-edit-format").selectedOptions[0].textContent.split(" (")[0].toLowerCase()}${crop ? ", cắt khung hình" : ""}${nReg ? `, che ${nReg} vùng` : ""}` : "tắt";
}

// Phần `options` thêm vào lần chạy tay. Chỉ có khoá khi bước đó được bật: không bật thì server chạy như trước
function wfPostOptions() {
  const out = {};
  if (!$("wf-render").checked) return out;
  if ($("wf-edit").checked) {
    const num = (id) => Math.min(600, Math.max(0, Number($(id).value) || 0));
    out.auto_edit = { trim_start: num("wf-edit-trim-start"), trim_end: num("wf-edit-trim-end"), format: $("wf-edit-format").value, fit: $("wf-edit-fit").value, regions: wfPostRegions() };
    const crop = wfPostCrop();
    if (crop) out.auto_edit.crop = crop;
  }
  return out;
}

// Không còn gì cần xác nhận trước khi chạy (đăng công khai đã chuyển sang tầng Studio); giữ hàm để chỗ gọi không phải đổi
async function wfPostConfirm() {
  return true;
}

// Đầu mỗi lần chạy một video: bước hiện để quan sát; không bật thì ghi rõ "Không bật" (và dải tiến độ của tác vụ lồng tiếng bỏ qua bước chỉnh sửa,
// xem wfDubProgress). Bước đăng không còn ở quy trình nên luôn ẩn.
function wfPostPrepare(post) {
  wfPost.seq++;
  wfPost.edit = !!post.auto_edit;
  wfStep(WF_STEP.EDIT, "pending", post.auto_edit ? "Sẽ chỉnh sửa tự động sau khi dựng xong" : WF_POST_OFF);
}

// Tác vụ lồng tiếng đã xong. Chỉnh sửa tự động nằm trong tác vụ nên biết kết quả ngay
function wfPostAfterDub(libId, post, st) {
  if (post.auto_edit) {
    const err = st.result && st.result.edit_error;
    const n = (post.auto_edit.regions || []).length;
    wfStep(WF_STEP.EDIT, err ? "error" : "done", err || `Đã chỉnh sửa tự động (khung hình, điểm cắt${post.auto_edit.crop ? ", cắt khung hình" : ""}${n ? `, che ${n} vùng` : ""})`);
  }
}

$("wf-form").addEventListener("change", wfPostSync);
$("wf-form").addEventListener("input", wfPostSync);
wfPostSync();
