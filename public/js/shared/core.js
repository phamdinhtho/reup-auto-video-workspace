/* Tiện ích dùng chung cho mọi trang: DOM, nền tảng, thông báo, thanh tiến trình, giao diện sáng/tối. */

const $ = (id) => document.getElementById(id);

// Khoá lưu tạm giữa các trang
const WF_JOB_KEY = "clipnest-wf-job"; // tác vụ quy trình đang theo dõi (flow.js, settings.js)
const FLOW_QUEUE_KEY = "clipnest-flow-queue"; // mã các mục trong Kho chuyển sang trang Quy trình để xử lý hàng loạt (sessionStorage)
const EDIT_HANDOFF_KEY = "clipnest-edit-source"; // kết quả lấy thông tin chuyển từ trang Tải video sang Chỉnh sửa (sessionStorage)

let lastAnalysis = null; // kết quả lấy thông tin gần nhất (trang Tải video), nạp lại ở trang Chỉnh sửa

const PLATFORMS = {
  YouTube: ["youtube.com", "youtu.be"],
  TikTok: ["tiktok.com"],
  Facebook: ["facebook.com", "fb.watch", "fb.com"],
  Douyin: ["douyin.com", "iesdouyin.com"],
  Bilibili: ["bilibili.com", "b23.tv"],
  Kuaishou: ["kuaishou.com", "chenzhongtech.com", "gifshow.com"],
};

function detectPlatform(value) {
  let u;
  try {
    u = new URL(value);
  } catch {
    return null;
  }
  if (!["http:", "https:"].includes(u.protocol)) return null;
  const host = u.hostname.toLowerCase();
  for (const [name, domains] of Object.entries(PLATFORMS)) {
    if (domains.some((d) => host === d || host.endsWith("." + d))) return name;
  }
  return null;
}

function formatDuration(sec) {
  if (!sec && sec !== 0) return "";
  sec = Math.round(sec);
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

// "1080p · 60 fps"; bỏ phần nào không rõ (cả hai không rõ thì rỗng)
function qualityLabel(height, fps) {
  return [height ? height + "p" : "", fps ? fps + " fps" : ""]
    .filter(Boolean)
    .join(" · ");
}

// "1080×1920 · 1080p Full HD" (rộng, cao là kích thước thật của file). "p" tính theo cạnh ngắn nên video dọc 1080×1920 vẫn là 1080p
function resolutionLabel(w, h) {
  if (!w || !h) return "";
  const s = Math.min(w, h);
  const tier = s >= 2160 ? "4K" : s >= 1440 ? "2K" : s >= 1080 ? "Full HD" : s >= 720 ? "HD" : "";
  return `${w}×${h} · ${s}p${tier ? " " + tier : ""}`;
}

// Ghi chú khi thành phẩm khác video gốc về độ phân giải: `out` và `src` là [rộng, cao] (một trong hai không rõ thì rỗng)
function resolutionNote(out, src) {
  if (!out || !src || !out[0] || !out[1] || !src[0] || !src[1]) return "";
  const o = Math.min(out[0], out[1]), s = Math.min(src[0], src[1]);
  if (o > s * 1.05) return ` Video gốc chỉ ${s}p nên hình được phóng lên, không rõ hơn.`;
  if (o < s * 0.95) return ` Thấp hơn video gốc (${s}p).`;
  return "";
}

// Dòng mô tả kết quả /api/analyze hoặc /api/quality: bản cao nhất của video, bản sẽ tải và ghi chú khi vượt mức fps đã đặt
function qualityText(d) {
  const top = qualityLabel(d.max_height, d.max_fps);
  const got = qualityLabel(d.download_height, d.download_fps);
  const bits = [];
  if (top) bits.push(`Cao nhất ${top}`);
  if (got) bits.push(`sẽ tải ${got}`);
  if (d.fps_over)
    bits.push(
      `vượt mức tối đa ${d.fps_limit} fps đã đặt (không có bản thấp hơn)`,
    );
  return bits.join(" · ") || "Không rõ độ phân giải";
}

let toastTimer;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  // Popover nằm ở lớp trên cùng nên vẫn thấy khi đang mở hộp thoại (showModal)
  try {
    if (!t.matches(":popover-open")) t.showPopover();
  } catch {}
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    t.classList.remove("show");
    setTimeout(() => {
      try {
        if (!t.classList.contains("show")) t.hidePopover();
      } catch {}
    }, 300);
  }, 2000);
}

// Hộp thoại xác nhận của app (thay confirm() của trình duyệt: cùng giao diện, không chặn luồng). Trả Promise<boolean>.
// message: chữ thường (xuống dòng bằng \n); danger: nút đồng ý tô đỏ và con trỏ nằm sẵn ở nút huỷ để lỡ bấm Enter không xoá nhầm.
function confirmDialog(
  message,
  { title = "Xác nhận", ok = "Đồng ý", cancel = "Huỷ", danger = false } = {},
) {
  return new Promise((resolve) => {
    const dlg = document.createElement("dialog");
    dlg.className = "confirm-dlg";
    dlg.setAttribute("aria-labelledby", "confirm-dlg-t");
    const inner = document.createElement("div");
    inner.className = "dlg-inner cf-inner";
    if (danger) inner.dataset.danger = "1";
    const h = document.createElement("h3");
    h.id = "confirm-dlg-t";
    h.textContent = title;
    inner.appendChild(h);
    for (const line of String(message).split("\n").filter(Boolean)) {
      const p = document.createElement("p");
      p.className = "cf-text";
      p.textContent = line;
      inner.appendChild(p);
    }
    const acts = document.createElement("div");
    acts.className = "set-actions cf-actions";
    const no = document.createElement("button");
    no.type = "button";
    no.className = "btn secondary";
    no.textContent = cancel;
    const yes = document.createElement("button");
    yes.type = "button";
    yes.className = "btn" + (danger ? " cf-danger" : "");
    yes.textContent = ok;
    acts.append(no, yes);
    inner.appendChild(acts);
    dlg.appendChild(inner);
    let result = false;
    yes.addEventListener("click", () => {
      result = true;
      dlg.close();
    });
    no.addEventListener("click", () => dlg.close());
    dlg.addEventListener("click", (e) => {
      if (e.target === dlg) dlg.close();
    }); // bấm ra ngoài hộp = huỷ
    dlg.addEventListener("close", () => {
      dlg.remove();
      resolve(result);
    }); // Esc cũng về đây với result = false
    document.body.appendChild(dlg);
    dlg.showModal();
    (danger ? no : yes).focus();
  });
}

// ---- Tự làm mới mà không phá thao tác của người dùng (21/11/2026, người dùng: "cứ gọi API render liên tục, giao diện rất phiền không thao tác được")
// Nhiều trang tự làm mới vài giây một lần bằng cách xoá trắng rồi dựng lại cả khung. Dựng lại ĐÚNG lúc người dùng đang nhấn chuột thì mất cú bấm (nhấn ở
// nút cũ, nhả ở nút mới), đang gõ thì con trỏ văng khỏi ô, ô chọn đang mở tự đóng, chữ đang bôi đen mất vùng chọn.
// `veKhiRanh(khung, ve)`: người dùng đang thao tác TRONG khung thì hoãn lần dựng tới lúc thôi (nhả chuột, rời ô, bỏ bôi đen); hoãn nhiều lần vẫn chỉ dựng
// một lần, và `ve` đọc dữ liệu mới nhất lúc chạy. `khung` là phần tử (hoặc mảng phần tử) mà `ve` XOÁ RỒI DỰNG LẠI: ô tìm nằm ngoài nó thì gõ trong ô tìm
// không chặn việc cập nhật. Chỉ dùng cho lần TỰ làm mới; dựng lại vì chính người dùng vừa bấm thì gọi thẳng hàm dựng.
const _veCho = new Map();       // hàm dựng đang chờ -> khung của nó
let _dangNhanTai = null;        // phần tử đang bị nhấn chuột (null khi đã nhả)

// Ô nhận bàn phím: đang ở trong đó mà dựng lại thì mất con trỏ / đóng ô chọn. Ô tick, nút, thanh trượt thì không tính (kéo thanh trượt đã là đang nhấn chuột).
function _laOGo(el) {
  if (!(el instanceof Element)) return false;
  if (el.isContentEditable || el.tagName === "TEXTAREA" || el.tagName === "SELECT") return true;
  return el.tagName === "INPUT" && !["checkbox", "radio", "button", "submit", "reset", "image", "range"].includes(el.type);
}

function dangThaoTac(khung) {
  if (Array.isArray(khung)) return khung.some(dangThaoTac);
  if (!khung || !khung.isConnected) return false;
  if (_dangNhanTai && khung.contains(_dangNhanTai)) return true;
  const a = document.activeElement;
  if (a && khung.contains(a) && _laOGo(a)) return true;
  try {
    const s = getSelection();
    if (s && !s.isCollapsed && s.anchorNode && khung.contains(s.anchorNode)) return true;
  } catch {}
  return false;
}

function veKhiRanh(khung, ve) {
  if (dangThaoTac(khung)) { _veCho.set(ve, khung); _henKiemLai(); return false; }
  _veCho.delete(ve);
  ve();
  return true;
}

// Lưới an toàn: sự kiện bên dưới có lúc không tới (trang không có focus của hệ thống thì rời ô không phát focusout, đã gặp ở Chrome không giao diện), nên
// còn lần dựng đang chờ thì cứ mỗi giây kiểm lại; hết chờ thì tắt. Không có nó, lần dựng cuối (việc vừa chạy xong, không còn lần thăm dò nào) có thể kẹt mãi.
let _henKiem = null;
function _henKiemLai() {
  if (_henKiem) return;
  _henKiem = setInterval(() => {
    _veNeuRanh();
    if (!_veCho.size) { clearInterval(_henKiem); _henKiem = null; }
  }, 1000);
}

function _veNeuRanh() {
  for (const [ve, khung] of [..._veCho]) {
    if (dangThaoTac(khung)) continue;
    _veCho.delete(ve);
    try { ve(); } catch (e) { console.error(e); }
  }
}
// setTimeout: dựng SAU sự kiện click của chính lần nhả chuột này (click chạy ngay sau pointerup trong cùng một lượt)
const _nhaChuot = () => { if (!_dangNhanTai) return; _dangNhanTai = null; if (_veCho.size) setTimeout(_veNeuRanh, 0); };
document.addEventListener("pointerdown", (e) => { _dangNhanTai = e.target; }, true);
document.addEventListener("pointerup", _nhaChuot, true);
document.addEventListener("pointercancel", _nhaChuot, true);
window.addEventListener("blur", _nhaChuot);                       // nhả chuột ngoài cửa sổ thì không có pointerup
document.addEventListener("focusout", () => { if (_veCho.size) setTimeout(_veNeuRanh, 0); }, true);
document.addEventListener("selectionchange", () => { if (_veCho.size) setTimeout(_veNeuRanh, 0); });

// Mục gập (<details>) trong khung tự làm mới: nhớ người dùng đã mở hay đóng theo một khoá ỔN ĐỊNH (không theo chữ tiêu đề vì chữ có số đếm đổi liên tục),
// để lần dựng sau không tự đóng mục người dùng vừa mở. Chưa từng bấm thì theo `macDinh` (được đổi theo dữ liệu, ví dụ tự mở khi có bước lỗi).
const _moDaChon = new Map();
function giuMo(det, khoa, macDinh = false) {
  det.open = _moDaChon.has(khoa) ? _moDaChon.get(khoa) : !!macDinh;
  let theoMa = det.open;                     // giá trị do mã đặt: sự kiện toggle sinh ra từ chính lần đặt này không phải người dùng bấm
  det.addEventListener("toggle", () => {
    if (det.open === theoMa) return;
    theoMa = det.open;
    _moDaChon.set(khoa, det.open);
  });
  return det;
}

// Hình đen mà vẫn có tiếng nghĩa là trình duyệt không giải mã được luồng hình (HEVC/AV1 của Bilibili...). Lúc đó chuyển
// sang bản H.264 do server dựng khi cần (thêm web=1, xem backend/kho_video/services/ban_xem_h264.py). Chỉ áp cho link /api của server.
function webSafeVideo(video) {
  video.addEventListener("loadedmetadata", () => {
    const src = video.currentSrc || "";
    if (
      video.videoWidth > 0 ||
      !src ||
      src.startsWith("blob:") ||
      /[?&]web=1(&|$)/.test(src)
    )
      return;
    let u;
    try {
      u = new URL(src, location.href);
    } catch {
      return;
    }
    if (u.origin !== location.origin || !u.pathname.startsWith("/api/")) return;
    u.searchParams.set("web", "1");
    toast(
      "Trình duyệt chưa phát được định dạng hình của video này, đang tạo bản xem thử tương thích (có thể mất vài chục giây)...",
    );
    const t = video.currentTime;
    const playing = !video.paused;
    video.src = u.pathname + u.search;
    video.addEventListener(
      "loadedmetadata",
      () => {
        try {
          video.currentTime = t;
        } catch {}
        if (playing) video.play().catch(() => {});
      },
      { once: true },
    );
    video.load();
  });
}

// Nhóm thành phẩm của Kho: tên mới "AutoReup"; "ClipNest" là tên cũ (server tự chuyển khi khởi động, vẫn nhận để an toàn)
const PRODUCT_PLATFORMS = ["AutoReup", "ClipNest"];
const PLATFORM_KEYS = [
  "youtube",
  "tiktok",
  "facebook",
  "douyin",
  "bilibili",
  "kuaishou",
];

// Biểu tượng nền tảng lấy từ icons.svg; tên lạ thì không có biểu tượng
function logoEl(platform) {
  const key = (platform || "").toLowerCase();
  if (!PLATFORM_KEYS.includes(key)) return null;
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "logo");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(NS, "use");
  use.setAttribute("href", `img/icons.svg?v=4#${key}`);
  svg.appendChild(use);
  return svg;
}

// Gán tên nền tảng kèm biểu tượng và màu cho một badge
function setBadge(el, platform) {
  el.textContent = "";
  const logo = logoEl(platform);
  if (logo) el.appendChild(logo);
  el.appendChild(document.createTextNode(platform || ""));
  el.dataset.platform = (platform || "").toLowerCase();
}

// Đổi tông màu của khung chính theo nền tảng (youtube, tiktok, ...); rỗng = màu mặc định
function setTheme(platform) {
  const key = (platform || "").toLowerCase();
  if (key) $("main-card").dataset.platform = key;
  else delete $("main-card").dataset.platform;
}

const PLATFORM_LABELS = {
  youtube: "YouTube",
  tiktok: "TikTok",
  facebook: "Facebook",
  douyin: "Douyin",
  bilibili: "Bilibili",
  kuaishou: "Kuaishou",
};

// Phụ đề dùng chung giữa khung chi tiết video và trình chỉnh sửa
const subsCache = new Map(); // id video → dữ liệu phụ đề (kèm bản dịch máy nếu đã dịch)
const SUB_TRANSLATE_MAX = 300; // số dòng dịch tối đa mỗi video
const LANG_NAMES = {
  en: "tiếng Anh",
  vi: "tiếng Việt",
  zh: "tiếng Trung",
  ja: "tiếng Nhật",
  ko: "tiếng Hàn",
  fr: "tiếng Pháp",
  de: "tiếng Đức",
  es: "tiếng Tây Ban Nha",
  ru: "tiếng Nga",
  th: "tiếng Thái",
  id: "tiếng Indonesia",
  it: "tiếng Ý",
  tr: "tiếng Thổ Nhĩ Kỳ",
  ar: "tiếng Ả Rập",
  hi: "tiếng Hindi",
};
const langName = (code) =>
  LANG_NAMES[(code || "").split("-")[0]] || code || "không rõ";

// "[TRUYỆN AUDIO FULL] TÔI BỊ SA THẢI" → "truyen_audio_full_toi_bi_sa_thai" (bỏ dấu, chữ thường, gạch dưới)
function slugify(text, max = 120) {
  return (text || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, max)
    .replace(/_+$/g, "");
}

// Tên file từ tiêu đề; tiêu đề không phải tiếng Việt thì dịch sang tiếng Việt trước
async function makeFileName(title) {
  let vi = title || "";
  try {
    const [t] = await translateTexts([vi]);
    if (t && !t.error && t.text && (t.src || "").slice(0, 2) !== "vi")
      vi = t.text;
  } catch {}
  return slugify(vi) || "video";
}

// Thanh tiến trình: có phần trăm thì chạy theo phần trăm, chưa biết thì chạy liên tục kèm số giây đã chờ.
// Chỉ lần start() mới nhất được điều khiển thanh; các lần cũ bị bỏ qua.
const fmtSecs = (s) =>
  s < 60
    ? `${s}s`
    : `${Math.floor(s / 60)}p${String(s % 60).padStart(2, "0")}s`;
function createProgress(bar) {
  const fill = bar.querySelector(".pbar-fill");
  const label = bar.querySelector(".pbar-label");
  let current = 0;
  let timer = null;
  return {
    start(text) {
      const h = {
        id: ++current,
        label: text,
        t0: Date.now(),
        pct: null,
        tp: 0,
        p0: 0,
      };
      const paint = () => {
        const s = Math.floor((Date.now() - h.t0) / 1000);
        let extra = s >= 2 ? `${fmtSecs(s)}` : "";
        const sp = (Date.now() - h.tp) / 1000; // thời gian kể từ khi bắt đầu có phần trăm
        if (h.tp && h.pct - h.p0 >= 3 && h.pct < 100 && sp >= 4)
          extra += `, còn khoảng ${fmtSecs(Math.max(1, Math.round((sp * (100 - h.pct)) / (h.pct - h.p0))))}`;
        label.textContent = h.label + (extra ? ` (${extra})` : "");
      };
      clearInterval(timer);
      bar.hidden = false;
      bar.setAttribute("aria-busy", "true");
      fill.classList.add("indeterminate");
      fill.style.width = "";
      paint();
      timer = setInterval(paint, 500);
      const live = () => h.id === current;
      return {
        set(t, pct = null) {
          if (!live()) return;
          h.label = t;
          if (pct == null) h.tp = 0;
          else if (!h.tp || pct < h.pct) {
            h.tp = Date.now();
            h.p0 = pct;
          } // bắt đầu (hoặc làm lại) đo tốc độ
          h.pct = pct;
          if (pct == null) {
            fill.classList.add("indeterminate");
            fill.style.width = "";
          } else {
            fill.classList.remove("indeterminate");
            fill.style.width = Math.max(0, Math.min(100, pct)) + "%";
          }
          paint();
        },
        end(text = "Hoàn tất") {
          if (!live()) return;
          clearInterval(timer);
          bar.setAttribute("aria-busy", "false");
          fill.classList.remove("indeterminate");
          fill.style.width = "100%";
          const total = Math.round((Date.now() - h.t0) / 1000);
          label.textContent = total >= 2 ? `${text} (${fmtSecs(total)})` : text;
          setTimeout(() => {
            if (live()) bar.hidden = true;
          }, 700);
        },
        fail() {
          // lỗi: ẩn ngay, thông báo lỗi do nơi gọi hiển thị
          if (!live()) return;
          clearInterval(timer);
          bar.hidden = true;
        },
      };
    },
  };
}
const mainProgress = createProgress($("pbar"));

// Nút đổi giao diện sáng/tối ở thanh bên
$("theme-btn").addEventListener("click", () => {
  const root = document.documentElement;
  const dark = root.dataset.theme
    ? root.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  try {
    localStorage.setItem("clipnest-theme", root.dataset.theme);
  } catch {}
});

// Nút có biểu tượng (symbol ui-* trong img/icons.svg) và chữ nằm trong <span> để đổi nhãn
function iconButton(icon, text, className) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = className;
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "ico");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(NS, "use");
  use.setAttribute("href", `img/icons.svg?v=4#${icon}`);
  svg.appendChild(use);
  const span = document.createElement("span");
  span.textContent = text;
  b.append(svg, span);
  return b;
}

// Đổi chữ của nút mà giữ biểu tượng: chữ nằm trong <span class="btn-t"> (tự bọc nếu nút mới chỉ có chữ)
function setBtnText(btn, text) {
  let span = btn.querySelector(":scope > .btn-t");
  if (!span) {
    for (const n of [...btn.childNodes]) if (n.nodeType === 3) n.remove();
    span = document.createElement("span");
    span.className = "btn-t";
    btn.appendChild(span);
  }
  span.textContent = text;
}

// Biểu tượng nhỏ (nét viền) từ sprite img/icons.svg; trả về phần tử <svg> để chèn đầu nhãn, nút
function iconEl(icon, cls) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "ico" + (cls ? " " + cls : ""));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(NS, "use");
  use.setAttribute("href", `img/icons.svg?v=4#${icon}`);
  svg.appendChild(use);
  return svg;
}

// Huy hiệu trạng thái có biểu tượng: state là none | running | paused | done | error (khớp .flow-badge[data-state])
const STATE_ICONS = {
  none: "ui-clock",
  running: "ui-refresh",
  paused: "ui-pause-circle",
  done: "ui-check",
  error: "ui-alert",
};
function stateBadge(state, text, cls) {
  const b = document.createElement("span");
  b.className = "flow-badge" + (cls ? " " + cls : "");
  b.dataset.state = state;
  b.append(
    iconEl(STATE_ICONS[state] || "ui-clock", "badge-ico"),
    document.createTextNode(text),
  );
  return b;
}

// Dung lượng dễ đọc (KB/MB/GB)
const fmtBytes = (n) =>
  n <= 0
    ? "0 KB"
    : n >= 1e9
      ? (n / 1e9).toFixed(1) + " GB"
      : n >= 1e6
        ? Math.round(n / 1e6) + " MB"
        : Math.max(1, Math.round(n / 1e3)) + " KB";
