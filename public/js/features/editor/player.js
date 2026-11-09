/* Trình dựng video (ffmpeg chạy trên máy): dùng ở trang Chỉnh sửa và nhúng trong trang Quy trình. */

const exportProgress = createProgress($("e-pbar"));      // thanh ngay dưới nút Xuất của trình chỉnh sửa

/* ----- Trình dựng video (ffmpeg chạy trên máy) ----- */
const ed = {
  onEdited: null,        // hàm (st): trang Quy trình đăng ký để gắn bản xuất vào kết quả quy trình
  isCovered: null,       // hàm (st): true khi bản xuất đã hiện ở kết quả quy trình (ẩn khung "Hoàn tất")
  markItem: null,        // hàm () => mã mục Kho mà file đang chỉnh được tạo ra từ đó (trang Quy trình đăng ký), để đánh dấu bước Chỉnh sửa
  source: null,          // "analysis" | "upload" | "subs"
  duration: 0,
  start: 0,
  end: 0,
  t: 0,                  // vị trí con trỏ (giây)
  upload: null,          // { id, name, duration, has_video, has_audio }
  objUrl: null,
  cues: [],              // các dòng phụ đề đang sửa: [bắt đầu, độ dài, chữ]
  cueLang: "vi",
  sel: -1,               // dòng phụ đề đang chọn
  fileCues: null,        // phụ đề đọc từ file của người dùng
  logo: null,            // { id, fx, fy }
  regions: [],           // vùng che chữ gốc: { x, y, w, h, mode, start, end, track? }, toạ độ 0..1 trên khung hình, thời gian theo video nguồn; track = [[giây, x, y, w, h]] khi bám theo vật thể
  trackJob: null,        // việc theo dõi vật thể đang chạy: { id, region } (regions.js)
  savedTrack: 0,         // số vùng theo vật thể đã lưu cho video Kho đang mở (param riêng của video, regions.js)
  savingTrack: false,
  altAudio: "",          // mã nguồn tiếng lồng đang chọn
  mute: false,           // tắt tiếng: áp dụng cho cả xem trước và file xuất
  busy: false,
  jobId: null,
  cancelled: false,
};
const pv = $("pv-video");
const pa = $("pv-audio");
webSafeVideo(pv);   // hình HEVC/AV1 mà trình duyệt không giải mã: chuyển sang bản H.264 do server dựng
const clampN = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const eSubMode = () => document.querySelector('input[name="e-submode"]:checked')?.value || "soft";
const hasMedia = () => !!pv.getAttribute("src");
const useAudioEl = () => !!pa.getAttribute("src");
const edTime = (s) => `${formatDuration(Math.floor(Math.max(0, s)))}.${Math.floor((Math.max(0, s) % 1) * 10)}`;
const pctOf = (t) => (ed.duration ? clampN((t / ed.duration) * 100, 0, 100) : 0);

function setEditError(msg) {
  $("e-error").textContent = msg;
  $("e-error").style.display = msg ? "block" : "none";
}

/* --- Xem trước --- */
// Tiếng đi qua #pv-audio khi tách luồng/chọn tiếng lồng; hình luôn tắt tiếng trong trường hợp đó
function syncMute() {
  pv.muted = ed.mute || useAudioEl();
  pa.muted = ed.mute;
  $("pv-mute").textContent = ed.mute ? "🔇" : "🔊";
  $("pv-mute").setAttribute("aria-pressed", String(ed.mute));
  $("e-mute").checked = ed.mute;
}

function setMute(on) {
  ed.mute = on;
  syncMute();
  if (ed.duration) renderRange();
}
$("pv-mute").addEventListener("click", () => setMute(!ed.mute));
$("e-mute").addEventListener("change", () => setMute($("e-mute").checked));

function edPause() {
  pv.pause();
  pa.pause();
  $("pv-play").textContent = "▶";
}

function resetMedia() {
  edPause();
  for (const m of [pv, pa]) {
    m.removeAttribute("src");
    m.load();
  }
  if (ed.objUrl) { URL.revokeObjectURL(ed.objUrl); ed.objUrl = null; }
  ed.libItem = null;                       // nguồn từ Kho (library.js); nguồn khác thì không còn dấu "đã chỉnh sửa" của nó
  ed.savedTrack = 0;
  if (ed.regions.some((r) => r.track)) {   // vùng theo vật thể chỉ đúng với video đã theo dõi: đổi nguồn thì bỏ, khỏi lỡ lưu hay xuất nhầm sang video khác
    ed.regions = ed.regions.filter((r) => !r.track);
    if (typeof renderRegions === "function") renderRegions();
  }
  $("ed-edited").hidden = true;
  syncMute();
  $("pv-wrap").classList.remove("has-media");
  $("pv-wrap").style.aspectRatio = "";
}

function edSeek(t) {
  ed.t = clampN(t, 0, ed.duration || 0);
  if (hasMedia()) pv.currentTime = ed.t;
  if (useAudioEl()) pa.currentTime = ed.t;
  renderPlayhead();
  updateOverlay();
}

function edTick() {
  if (pv.paused) return;
  if (!pv.paused) {
    ed.t = pv.currentTime;
    if (ed.t >= ed.end - 0.03) {
      edPause();
      edSeek(ed.start);
      return;
    }
    if (useAudioEl() && Math.abs(pa.currentTime - ed.t) > 0.3) pa.currentTime = ed.t;   // giữ tiếng khớp hình
    renderPlayhead();
    updateOverlay();
    requestAnimationFrame(edTick);
  }
}

function edTogglePlay() {
  if (!hasMedia() || !ed.duration) return;
  if (!pv.paused) return edPause();
  if (ed.t < ed.start || ed.t >= ed.end - 0.05) edSeek(ed.start);
  syncMute();
  pv.play().catch(() => toast("Trình duyệt không phát được video này"));
  if (useAudioEl()) { pa.currentTime = pv.currentTime; pa.play().catch(() => {}); }
  $("pv-play").textContent = "⏸";
  requestAnimationFrame(edTick);
}
$("pv-play").addEventListener("click", edTogglePlay);
pv.addEventListener("ended", () => { edPause(); edSeek(ed.start); });
pv.addEventListener("click", edTogglePlay);

pv.addEventListener("loadedmetadata", () => {
  if (pv.videoWidth) $("pv-wrap").style.aspectRatio = `${pv.videoWidth} / ${pv.videoHeight}`;
  if (!ed.duration && isFinite(pv.duration)) {
    ed.duration = pv.duration;
    ed.start = 0;
    ed.end = ed.duration;
    renderTimeline();
  }
  $("pv-wrap").classList.add("has-media");
});
pv.addEventListener("error", () => { if (hasMedia()) setEditError("Không xem trước được video này (vẫn có thể cắt và xuất bình thường)."); });

