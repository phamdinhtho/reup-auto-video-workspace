/* Khám phá Douyin qua dấu trang: Douyin đòi captcha với trình duyệt do chương trình điều khiển nên AutoReup không tự tìm
   được. Người dùng tìm trong Edge thường của mình (đã đăng nhập), bấm dấu trang "Lấy từ Douyin" để sao chép danh sách
   video vào bộ nhớ tạm, rồi dán vào trang Khám phá. Không có yêu cầu nào từ Douyin tới máy chủ AutoReup, nên không vướng
   CORS hay CSP; dữ liệu dán vào là dữ liệu không tin cậy (kiểm tra ở douyinParse, chỉ gán bằng textContent). */

const DOUYIN_MAX_ITEMS = 200;
const DOUYIN_IMG_HOSTS = ["douyinpic.com", "byteimg.com", "douyinstatic.com"];

// Chạy trong trang Douyin (được đóng gói thành dấu trang): không dùng biến ngoài, không chú thích, câu lệnh nào cũng
// kết thúc bằng dấu chấm phẩy để gộp thành một dòng. Tên lớp CSS của Douyin bị mã hoá và đổi liên tục nên đọc theo
// nội dung chữ của từng thẻ: [Hợp tập] thời lượng, lượt thích, tiêu đề, @kênh, thời điểm đăng.
function douyinGrab() {
  var num = function (s) {
    var n = parseFloat(String(s).replace(/,/g, ""));
    if (isNaN(n)) return null;
    return Math.round(n * (/[万wW]$/.test(s) ? 1e4 : /亿$/.test(s) ? 1e8 : 1));
  };
  var secs = function (s) {
    return s.split(":").reduce(function (t, p) { return t * 60 + Number(p); }, 0);
  };
  var items = [];
  var seen = {};
  var lis = document.querySelectorAll("li");
  for (var i = 0; i < lis.length; i++) {
    var a = lis[i].querySelector('a[href*="/video/"]');
    var m = a && (a.getAttribute("href") || "").match(/\/video\/(\d+)/);
    if (!m || seen[m[1]]) continue;
    seen[m[1]] = 1;
    var lines = (lis[i].innerText || "").split("\n").map(function (s) { return s.trim(); }).filter(Boolean);
    var last = lines[lines.length - 1] || "";
    var age = lines.length > 3 && last.charAt(0) !== "@" && last.length < 14 && /(前|天|\d-\d)/.test(last) ? lines.pop() : "";
    var dur = "";
    var likes = "";
    var channel = "";
    var title = "";
    lines.forEach(function (s) {
      if (!dur && /^\d{1,2}(:\d{2}){1,2}$/.test(s)) dur = s;
      else if (dur && !likes && /^[\d.,]+[万亿wW]?$/.test(s)) likes = s;
      else if (!channel && s.charAt(0) === "@") channel = s.slice(1);
      else if (!title && s !== "合集" && s.length > 1) title = s;
    });
    var img = lis[i].querySelector("img");
    items.push({
      id: m[1],
      title: title,
      channel: channel,
      duration: dur ? secs(dur) : null,
      like_count: likes ? num(likes) : null,
      age: age,
      thumbnail: img ? img.src : "",
    });
  }
  var q = "";
  try { q = decodeURIComponent((location.pathname.match(/\/search\/([^/]+)/) || [])[1] || ""); } catch (e) {}
  var text = JSON.stringify({ autoreup: "douyin", v: 1, q: q, items: items });
  var say = function (msg, bad) {
    var d = document.createElement("div");
    d.textContent = msg;
    d.style.cssText = "position:fixed;z-index:2147483647;top:16px;left:50%;transform:translateX(-50%);padding:12px 18px;" +
      "border-radius:8px;font:14px sans-serif;color:#fff;box-shadow:0 4px 16px rgba(0,0,0,.4);background:" + (bad ? "#c0392b" : "#1f8a4c");
    document.body.appendChild(d);
    setTimeout(function () { d.remove(); }, 6000);
  };
  if (!items.length) {
    say("AutoReup: không thấy video nào. Hãy mở trang kết quả tìm kiếm Douyin (tab Video) rồi bấm lại.", true);
    return text;
  }
  var ok = "AutoReup: đã sao chép " + items.length + " video. Quay lại AutoReup và bấm Dán.";
  var fallback = function () {
    var t = document.createElement("textarea");
    t.value = text;
    t.style.cssText = "position:fixed;z-index:2147483647;top:70px;left:50%;transform:translateX(-50%);width:420px;height:80px";
    document.body.appendChild(t);
    t.select();
    var done = false;
    try { done = document.execCommand("copy"); } catch (e) {}
    if (done) { t.remove(); say(ok); }
    else { say("AutoReup: bấm Ctrl+C trong ô vừa hiện để sao chép " + items.length + " video.", true); t.onblur = function () { t.remove(); }; }
  };
  try { navigator.clipboard.writeText(text).then(function () { say(ok); }, fallback); } catch (e) { fallback(); }
  return text;
}

// Mã dấu trang: gộp về một dòng (mọi câu lệnh trong douyinGrab đều kết thúc rõ ràng) và bọc void để trang không bị điều hướng.
function douyinBookmarklet() {
  const body = douyinGrab.toString().replace(/\s*\n\s*/g, " ");
  return "javascript:" + encodeURIComponent("void((" + body + ")());");
}

function douyinImageOk(url) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" && DOUYIN_IMG_HOSTS.some((h) => u.hostname === h || u.hostname.endsWith("." + h));
  } catch { return false; }
}

// Kiểm tra văn bản dán vào, đổi sang cùng dạng với `items` của /api/discover. Link video luôn do ta tự dựng từ mã số,
// không lấy link người dán đưa. Trả { q, items } hoặc ném Error có thông báo tiếng Việt.
function douyinParse(text) {
  let data;
  try { data = JSON.parse(String(text || "").trim()); } catch { data = null; }
  if (!data || data.autoreup !== "douyin" || !Array.isArray(data.items)) {
    throw new Error("Nội dung dán vào không phải danh sách từ dấu trang \"Lấy từ Douyin\".");
  }
  const str = (v, max) => (typeof v === "string" ? v.slice(0, max) : "");
  const int = (v, max) => (Number.isFinite(v) && v >= 0 && v <= max ? Math.round(v) : null);
  const items = [];
  const seen = new Set();
  for (const r of data.items.slice(0, DOUYIN_MAX_ITEMS)) {
    const id = r && typeof r.id === "string" && /^\d{6,25}$/.test(r.id) ? r.id : null;
    if (!id || seen.has(id)) continue;
    seen.add(id);
    const age = str(r.age, 20);
    const likes = int(r.like_count, 1e12);
    items.push({
      id,
      title: str(r.title, 300),
      channel: str(r.channel, 100),
      duration: int(r.duration, 86400),
      thumbnail: douyinImageOk(r.thumbnail) ? r.thumbnail : "",
      url: "https://www.douyin.com/video/" + id,
      extra: [likes == null ? "" : formatCount(likes) + " thích", age].filter(Boolean).join(" · "),
    });
  }
  if (!items.length) throw new Error("Danh sách trống: hãy mở trang kết quả tìm kiếm Douyin (tab Video) rồi bấm dấu trang.");
  return { q: str(data.q, 100), items };
}

function formatCount(n) {
  if (n >= 1e8) return (n / 1e8).toFixed(1).replace(/\.0$/, "") + " trăm triệu";
  if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + " triệu";
  if (n >= 1e3) return (n / 1e3).toFixed(1).replace(/\.0$/, "") + "K";
  return String(n);
}

function douyinShowPanel() {
  $("d-douyin").hidden = $("d-platform").value !== "douyin";
}

function douyinImport(text) {
  const note = $("d-dy-note");
  let parsed;
  try { parsed = douyinParse(text); } catch (e) { note.textContent = e.message; return; }
  if (!$("d-q").value.trim() && parsed.q) $("d-q").value = parsed.q;
  showDiscoverError("");
  $("d-empty").style.display = "none";
  discoverState = { params: { platform: "douyin", q: parsed.q }, items: parsed.items, offset: parsed.items.length, hasMore: false };
  renderGrid(discoverView, parsed.items);
  renderDiscoverMore();
  translateView(discoverView);
  $("d-dy-text").value = "";
  note.textContent = `Đã nhận ${parsed.items.length} video từ Douyin${parsed.q ? ` (từ khoá: ${parsed.q})` : ""}.`;
}

// Nút dấu trang: thả lên thanh dấu trang của trình duyệt. Bấm thẳng ở đây chỉ nhắc cách dùng (chạy trên trang AutoReup sẽ vô ích).
const dyBookmark = $("d-dy-bm");
dyBookmark.setAttribute("href", douyinBookmarklet());
dyBookmark.addEventListener("click", (e) => {
  e.preventDefault();
  toast("Kéo nút này lên thanh dấu trang (Ctrl+Shift+B để hiện thanh), rồi bấm nó khi đang ở trang tìm kiếm Douyin.");
});

$("d-dy-copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(douyinBookmarklet());
    $("d-dy-note").textContent = "Đã sao chép mã. Tạo một dấu trang mới, dán mã này vào ô địa chỉ (URL) của nó.";
  } catch {
    $("d-dy-note").textContent = "Trình duyệt không cho sao chép tự động; hãy kéo nút \"Lấy từ Douyin\" lên thanh dấu trang.";
  }
});

$("d-dy-paste").addEventListener("click", async () => {
  try {
    douyinImport(await navigator.clipboard.readText());
  } catch {
    $("d-dy-note").textContent = "Trình duyệt chưa cho đọc bộ nhớ tạm: hãy dán (Ctrl+V) vào ô bên dưới.";
    $("d-dy-text").focus();
  }
});
$("d-dy-text").addEventListener("paste", (e) => {
  const text = (e.clipboardData && e.clipboardData.getData("text")) || "";
  e.preventDefault();
  douyinImport(text);
});

douyinShowPanel();
