/* Trang Khám phá: tìm video theo chủ đề, khu vực và nền tảng. */

const REGION_PLATFORMS = {
  vn: [["youtube", "YouTube", true], ["tiktok", "TikTok (chưa hỗ trợ)", false]],
  cn: [["bilibili", "Bilibili", true], ["douyin", "Douyin (chưa hỗ trợ)", false]],
};
const TOPICS = {
  vn: ["Âm nhạc", "Game", "Tin tức", "Hài hước", "Ẩm thực", "Du lịch", "Công nghệ", "Thể thao"],
  cn: ["音乐", "游戏", "新闻", "搞笑", "美食", "旅行", "科技", "体育"],
};
// Nghĩa tiếng Việt của các từ khoá tiếng Trung gợi ý, hiện dưới chữ Trung để biết đang tìm gì
const VI = {
  "音乐": "Âm nhạc", "游戏": "Game", "新闻": "Tin tức", "搞笑": "Hài hước", "美食": "Ẩm thực",
  "旅行": "Du lịch", "科技": "Công nghệ", "体育": "Thể thao",
  "抖音": "Douyin", "快手": "Kuaishou", "红果短剧": "Hongguo (phim ngắn)",
  "AI短剧": "AI phim ngắn", "AI电影": "AI phim điện ảnh", "AI动画": "AI hoạt hình",
  "AI漫剧": "AI phim truyện tranh", "AI特效": "AI kỹ xảo", "热门AI视频": "Video AI đang hot",
  "AI变身": "AI biến hình", "红果短剧 AI": "Hongguo AI", "AI短剧 全集": "AI phim ngắn trọn bộ",
  "AI短剧 完整版": "AI phim ngắn bản đầy đủ", "AI漫剧 全集": "AI truyện tranh trọn bộ",
  "AI真人短剧": "AI phim ngắn người thật",
};
// Nút chủ đề: chữ chính, kèm dòng nghĩa tiếng Việt nhỏ bên dưới nếu có
function topicButton(text) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "topic";
  b.append(document.createTextNode(text));
  if (VI[text]) {
    const sub = document.createElement("small");
    sub.className = "sub";
    sub.textContent = VI[text];
    b.classList.add("has-sub");
    b.appendChild(sub);
  }
  return b;
}


function radioGroup(el) {
  Object.defineProperty(el, "value", {
    get() { const c = el.querySelector("input:checked"); return c ? c.value : ""; },
    set(v) { for (const i of el.querySelectorAll("input")) i.checked = i.value === v; },
  });
}
for (const id of ["d-region", "d-platform", "d-sort", "d-period", "d-lang"]) radioGroup($(id));

function fillPlatforms() {
  const box = $("d-platform");
  box.textContent = "";
  REGION_PLATFORMS[$("d-region").value].forEach(([value, label], i) => {
    const lab = document.createElement("label");
    const r = document.createElement("input");
    r.type = "radio";
    r.name = "d-platform";
    r.value = value;
    r.checked = i === 0;
    r.autocomplete = "off";
    const sp = document.createElement("span");
    const logo = logoEl(value);
    if (logo) sp.appendChild(logo);
    sp.appendChild(document.createTextNode(label));
    lab.append(r, sp);
    box.appendChild(lab);
  });
}
function syncDiscoverTheme() {
  setTheme($("d-platform").value);
}
$("d-region").addEventListener("change", () => { fillPlatforms(); syncDiscoverTheme(); });
$("d-platform").addEventListener("change", syncDiscoverTheme);
fillPlatforms();

function fillTopics() {
  $("d-topics").textContent = "";
  for (const t of TOPICS[$("d-region").value]) {
    const b = topicButton(t);
    b.addEventListener("click", () => { $("d-q").value = t; discover(); });
    $("d-topics").appendChild(b);
  }
}
$("d-region").addEventListener("change", fillTopics);
fillTopics();

// Nhóm gợi ý "đang thịnh hành": Douyin/Kuaishou/Hongguo chưa lấy được danh sách nên từ khoá được tìm trên Bilibili
const SUGGEST_GROUPS = {
  douyin: { label: "抖音", open: (q) => "https://www.douyin.com/search/" + encodeURIComponent(q),
    words: ["AI短剧", "AI电影", "AI动画", "AI漫剧", "AI特效", "热门AI视频"] },
  kuaishou: { label: "快手", open: (q) => "https://www.kuaishou.com/search/video?searchKey=" + encodeURIComponent(q),
    words: ["AI短剧", "AI电影", "AI变身", "AI特效", "热门AI视频"] },
  hongguo: { label: "红果短剧", open: null,
    words: ["红果短剧 AI", "AI短剧 全集", "AI短剧 完整版", "AI漫剧 全集", "AI真人短剧"] },
};
let suggestGroup = null;

function renderSuggest() {
  const box = $("d-suggest");
  box.textContent = "";
  const g = SUGGEST_GROUPS[suggestGroup];
  $("d-suggest-note").textContent = g
    ? `Gợi ý tìm kiếm ${g.label} đang thịnh hành. ${g.label} chưa lấy được danh sách video nên kết quả hiển thị từ Bilibili.`
    : "";
  for (const b of $("d-groups").children) b.setAttribute("aria-pressed", String(b.dataset.key === suggestGroup));
  if (!g) return;
  for (const w of g.words) {
    const b = topicButton(w);
    b.addEventListener("click", () => {
      $("d-region").value = "cn";
      fillPlatforms();
      fillTopics();
      $("d-platform").value = "bilibili";
      syncDiscoverTheme();
      $("d-q").value = w;
      discover();
    });
    box.appendChild(b);
  }
  if (g.open) {
    const q = document.createElement("a");
    q.className = "topic";
    q.target = "_blank";
    q.rel = "noopener noreferrer";
    q.textContent = `Mở ${g.label} ↗`;
    q.href = g.open(g.words[0]);
    box.appendChild(q);
  }
}
for (const [key, g] of Object.entries(SUGGEST_GROUPS)) {
  const b = topicButton(g.label);
  b.dataset.key = key;
  b.setAttribute("aria-pressed", "false");
  b.addEventListener("click", () => { suggestGroup = suggestGroup === key ? null : key; renderSuggest(); });
  $("d-groups").appendChild(b);
}


function showDiscoverError(msg) {
  const el = $("d-error");
  el.textContent = msg;
  el.style.display = msg ? "block" : "none";
}


const discoverView = createView("d-grid", "d-translate", "d-note", "d-empty", true, () => $("d-platform").value);
discoverView.check.addEventListener("change", () => translateView(discoverView));

let queryViSeq = 0;
async function showQueryVi(q) {
  const el = $("d-q-vi");
  const seq = ++queryViSeq;
  el.textContent = "";
  if (!/[\u4e00-\u9fff]/.test(q)) return;
  let vi = VI[q];
  if (!vi) {
    try { vi = ((await translateTexts([q]))[0] || {}).text; } catch {}
  }
  if (vi && seq === queryViSeq) el.textContent = `Đang tìm: ${vi}`;
}

async function discover() {
  const q = $("d-q").value.trim();
  showDiscoverError("");
  $("d-note").textContent = "";
  showQueryVi(q);
  if (!q) return;
  const params = new URLSearchParams({
    q,
    region: $("d-region").value,
    platform: $("d-platform").value,
    sort: $("d-sort").value,
    period: $("d-period").value,
    query_lang: $("d-lang").value,
  });
  $("d-btn").disabled = true;
  $("d-btn").setAttribute("aria-busy", "true");
  $("d-empty").style.display = "none";
  const prog = mainProgress.start("Đang tìm video...");
  try {
    const res = await fetch("/api/discover?" + params);
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok) {
      const detail = Array.isArray(data.detail) ? "Tham số không hợp lệ" : data.detail;
      throw new Error(detail || "Có lỗi xảy ra, vui lòng thử lại");
    }
    renderGrid(discoverView, data.items || []);
    $("d-note").textContent =
      data.search_query && data.search_query !== data.query
        ? `Đã dịch từ khoá "${data.query}" → tìm với: ${data.search_query}`
        : "";
    prog.set("Đang dịch tiêu đề...");
    translateView(discoverView).finally(() => prog.end());
  } catch (e) {
    prog.fail();
    $("d-grid").textContent = "";
    showDiscoverError(e.message);
  } finally {
    $("d-btn").disabled = false;
    $("d-btn").removeAttribute("aria-busy");
  }
}
$("d-form").addEventListener("submit", (e) => { e.preventDefault(); discover(); });


// Đồng bộ lại các ô phụ thuộc khu vực khi trang được khôi phục từ bộ nhớ đệm trình duyệt
window.addEventListener("pageshow", (e) => {
  if (!e.persisted) return;
  fillPlatforms();
  fillTopics();
  syncDiscoverTheme();
});

setTheme($("d-platform").value);
