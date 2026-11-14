/* Trang Kênh đã lưu: danh sách kênh và video mới nhất của từng kênh. */

/* ----- Kênh đã lưu ----- */
let profiles = [];
let savedItems = [];
let savedProfile = null;     // kênh đang mở trong tab "Kênh đã lưu"
let savedHasMore = false;    // server báo còn video để "Xem thêm"
const SAVED_PAGE = 18;       // số video mỗi lần tải (backend tối đa PROFILE_VIDEOS_MAX)
let currentProfilePlatform = "";   // nền tảng của kênh đang mở trong tab "Kênh đã lưu"

// "Xem thêm" không giới hạn: server trả `next_offset` là CON TRỎ vào danh sách của kênh (không phải số video đã có), gửi lại
// nguyên giá trị đó. Sắp xếp và lọc năm do server làm trên cả kênh, nên đổi một trong hai là lấy lại từ đầu.
let savedNext = 0;           // con trỏ cho lần "Xem thêm" kế tiếp
let savedTotal = null;       // tổng số video của kênh nếu nền tảng cho biết (Bilibili)
let savedServerSort = true;  // server đã xếp đúng cách đang chọn; false (TikTok) thì tự xếp các video đã tải
let savedCanYear = false;    // nền tảng cho biết ngày đăng nên lọc theo năm được
let savedStaleAt = null;     // Bilibili đang chặn: danh sách là bản nhớ lúc này (epoch giây)
let savedMembers = 0;        // số video chỉ dành cho hội viên trả phí của kênh mà server đã bỏ qua (không hiện, không lưu được)
let savedLoading = false;
let savedSeq = 0;            // số thứ tự lượt lấy danh sách; chỉ lượt mới nhất được ghi kết quả
const SORT_KEY = "autoreup-saved-sort";
const YEAR_ROUNDS = 6;       // lọc năm: số yêu cầu liên tiếp tối đa cho MỘT lần lấy (mỗi yêu cầu server quét ~120 video)
const YEAR_FROM = 2009;      // năm xa nhất trong ô chọn năm

function setSavedError(msg) {
  const el = $("p-error");
  el.textContent = msg;
  el.style.display = msg ? "block" : "none";
}

async function loadProfiles() {
  setSavedError("");
  try {
    const res = await fetch("/api/profiles");
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không tải được danh sách kênh");
    profiles = data.profiles || [];
    renderProfiles();
    fillProfileAliases();
    fillMissingAvatars();
    loadProfileStats();
    autoOpenProfile();
  } catch (e) {
    setSavedError(e.message);
  }
}

// Thống kê từng kênh (GET /api/profiles/stats, chỉ đọc dữ liệu cục bộ): dòng mô tả dưới tên kênh và nút "Lấy mới".
// Có kênh đang lưu video thì hỏi lại sau vài giây để số liệu chạy theo.
let profileStats = {};
let profileStatsTimer = null;
const PROFILE_QUICK_LIMIT = 20;    // số video mới nhất mỗi lần bấm "Lấy mới" ở danh sách

async function loadProfileStats() {
  clearTimeout(profileStatsTimer);
  try {
    const res = await fetch("/api/profiles/stats");
    const d = await jsonOrEmpty(res);
    if (res.ok) {
      profileStats = d.stats || {};
      renderProfiles();
      if (Object.values(profileStats).some((s) => s.crawling)) profileStatsTimer = setTimeout(loadProfileStats, 4000);
    }
  } catch {}      // thiếu thống kê thì danh sách vẫn dùng được như cũ
}

// Tên kênh không phải chữ Latinh (Trung, Nhật, Hàn, Nga...) thì dịch sang tiếng Việt và hiện trong ngoặc cạnh tên gốc.
// Bản dịch nhớ ở localStorage theo tên kênh ("" = đã thử, không cần alias) nên chỉ dịch một lần cho mỗi tên.
const ALIAS_KEY = "autoreup-profile-alias";
const NON_LATIN_RE = /[Ͱ-᷿⺀-￯]/;
let profileAlias = {};
try { profileAlias = JSON.parse(localStorage.getItem(ALIAS_KEY)) || {}; } catch {}

const aliasOf = (p) => profileAlias[p.name] || "";

async function fillProfileAliases() {
  const names = [...new Set(profiles.map((p) => p.name).filter((n) => n && NON_LATIN_RE.test(n) && profileAlias[n] === undefined))];
  if (!names.length) return;
  try {
    const out = await translateTexts(names);
    names.forEach((n, i) => {
      const t = out[i];
      // Đã là tiếng Việt hoặc dịch lỗi: không có alias (lỗi thì thử lại lần mở trang sau)
      if (!t || t.error) return;
      profileAlias[n] = (t.src || "").slice(0, 2) !== "vi" && t.text && t.text !== n ? t.text : "";
    });
    try { localStorage.setItem(ALIAS_KEY, JSON.stringify(profileAlias)); } catch {}
    renderProfiles();
  } catch {}      // không dịch được thì vẫn hiện tên gốc như cũ
}

const statsTime = (sec) => new Date(sec * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });

// Một dòng tóm tắt kênh: "12 video trong Kho (3 chưa xử lý) · đã quét 30 video · lấy lần cuối 10:20 14/10/26 · có trong Lịch"
function profileMeta(s) {
  if (!s) return "";
  const bits = [];
  if (s.in_library) {
    const extra = [s.unprocessed ? `${s.unprocessed} chưa xử lý` : "", s.errors ? `${s.errors} lỗi` : ""].filter(Boolean).join(", ");
    bits.push(`${s.in_library} video trong Kho${extra ? ` (${extra})` : ""}`);
  } else {
    bits.push("Chưa có video nào trong Kho");
  }
  if (s.crawled_to) bits.push(`đã quét ${s.crawled_to} video${s.crawl_complete ? " (hết kênh)" : ""}`);
  if (s.crawled_at) bits.push(`lấy lần cuối ${statsTime(s.crawled_at)}`);
  if (s.listable) bits.push(s.scheduled ? "có trong Lịch" : "không có trong Lịch");
  else bits.push("chưa lấy được danh sách video của nền tảng này");
  return bits.join(" · ");
}

async function quickCrawl(p, btn) {
  const ok = await confirmDialog(`Lưu ${PROFILE_QUICK_LIMIT} video mới nhất của "${p.name}" vào Kho?\nVideo đã có trong Kho sẽ được bỏ qua. Việc này chạy nền, có thể mất vài phút; theo dõi ở khung "Tác vụ nền" góc phải dưới.`,
    { title: "Lấy video mới?", ok: "Lấy video mới" });
  if (!ok) return;
  btn.disabled = true;
  try {
    const res = await fetch("/api/library/crawl", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_id: p.id, limit: PROFILE_QUICK_LIMIT, offset: 0 }),
    });
    const c = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof c.detail === "string" ? c.detail : "Không bắt đầu được");
    toast(`Đang lấy video mới của ${p.name}`);
  } catch (e) {
    toast(e.message);
  }
  loadProfileStats();
}

// Kênh lưu từ trước hoặc lưu khi nền tảng chưa cho lấy ảnh thì chưa có avatar: nhờ server bổ sung, lần lượt từng kênh
// (server có giãn cách và lớp bảo vệ 412), mỗi kênh chỉ thử một lần mỗi lần mở trang.
const avatarTried = new Set();
let avatarBusy = false;
async function fillMissingAvatars() {
  if (avatarBusy) return;
  avatarBusy = true;
  try {
    for (const p of [...profiles]) {
      if (p.avatar || avatarTried.has(p.id) || !["Bilibili", "YouTube", "TikTok"].includes(p.platform)) continue;
      avatarTried.add(p.id);
      try {
        const res = await fetch(`/api/profiles/${encodeURIComponent(p.id)}/refresh`, { method: "POST" });
        if (!res.ok) continue;
        const fresh = await res.json();
        if (fresh && fresh.avatar) {
          const i = profiles.findIndex((q) => q.id === p.id);
          if (i >= 0) {
            profiles[i] = fresh;
            renderProfiles();
          }
        }
      } catch {}
    }
  } finally {
    avatarBusy = false;
  }
}

const PROFILE_ORDER_KEY = "video-tool-profile-order";
let profileOrder = "platform";
try {
  const saved = localStorage.getItem(PROFILE_ORDER_KEY);
  if (["platform", "new", "name"].includes(saved)) profileOrder = saved;
} catch {}
$("p-order").value = profileOrder;
let profileFilter = "";   // "" = tất cả, hoặc khoá nền tảng (youtube, tiktok, ...)

$("p-order").addEventListener("change", () => {
  profileOrder = $("p-order").value;
  try { localStorage.setItem(PROFILE_ORDER_KEY, profileOrder); } catch {}
  renderProfiles();
});

const platformRank = (p) => {
  const i = PLATFORM_KEYS.indexOf((p.platform || "").toLowerCase());
  return i === -1 ? PLATFORM_KEYS.length : i;
};
const byName = (a, b) => (a.name || "").localeCompare(b.name || "", "vi", { sensitivity: "base" });

function sortProfiles(list) {
  const out = [...list];
  if (profileOrder === "name") return out.sort(byName);
  if (profileOrder === "new") {
    // File lưu kênh theo thứ tự thêm vào; đảo trước để kênh lưu sau xếp trước khi cùng một giây
    return out.reverse().sort((a, b) => (b.added_at || "").localeCompare(a.added_at || ""));
  }
  return out.sort((a, b) => platformRank(a) - platformRank(b) || byName(a, b));
}

function renderProfileFilter() {
  const box = $("p-filter");
  box.textContent = "";
  const counts = {};
  for (const p of profiles) {
    const k = (p.platform || "").toLowerCase();
    counts[k] = (counts[k] || 0) + 1;
  }
  if (profileFilter && !counts[profileFilter]) profileFilter = "";   // nền tảng đã hết kênh
  const entries = [["", "Tất cả", profiles.length]];
  for (const k of PLATFORM_KEYS) if (counts[k]) entries.push([k, null, counts[k]]);
  for (const [key, label, n] of entries) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "topic";
    b.setAttribute("aria-pressed", String(profileFilter === key));
    if (key) {
      b.dataset.platform = key;
      const logo = logoEl(key);
      if (logo) b.appendChild(logo);
      b.append(`${PLATFORM_LABELS[key]} (${n})`);
    } else {
      b.textContent = `${label} (${n})`;
    }
    b.addEventListener("click", () => {
      profileFilter = profileFilter === key ? "" : key;
      renderProfiles();
    });
    box.appendChild(b);
  }
}


function buildProfileRow(p, showBadge) {
  const row = document.createElement("div");
  row.className = "prow";
  row.dataset.platform = (p.platform || "").toLowerCase();

  const av = document.createElement("div");
  av.className = "avatar";
  const letter = () => { av.textContent = (p.name || "?").trim().charAt(0).toUpperCase(); };
  if (p.avatar && /^https:\/\//.test(p.avatar)) {
    const img = document.createElement("img");
    img.alt = "";
    img.referrerPolicy = "no-referrer";
    img.addEventListener("error", () => { img.remove(); letter(); });
    img.src = p.avatar;
    av.appendChild(img);
  } else {
    letter();
  }

  const info = document.createElement("div");
  info.className = "pinfo";
  const name = document.createElement("div");
  name.className = "pname";
  name.textContent = p.name || p.url;
  const alias = aliasOf(p);
  if (alias) {
    const a = document.createElement("span");
    a.className = "palias";
    a.textContent = ` (${alias})`;
    name.appendChild(a);
  }
  info.appendChild(name);
  if (showBadge) {
    const badge = document.createElement("span");
    badge.className = "badge";
    setBadge(badge, p.platform);
    info.appendChild(badge);
  }
  const stats = profileStats[p.id];
  const metaText = profileMeta(stats);
  if (metaText) {
    const meta = document.createElement("div");
    meta.className = "pmeta hint";
    meta.textContent = metaText;
    info.appendChild(meta);
  }

  const btns = document.createElement("div");
  btns.className = "pbtns";
  const view = document.createElement("button");
  view.type = "button";
  view.className = "btn small";
  view.textContent = "Xem video";
  view.addEventListener("click", () => openProfile(p));
  const fresh = document.createElement("button");
  fresh.type = "button";
  fresh.className = "btn secondary small";
  fresh.textContent = stats && stats.crawling ? "Đang lấy..." : "Lấy mới";
  fresh.disabled = !stats || !stats.listable || stats.crawling;
  fresh.title = !stats ? "" : !stats.listable ? "Nền tảng này chưa lấy được danh sách video của kênh" : stats.crawling ? "Đang lưu video của kênh này vào Kho"
    : `Lưu ${PROFILE_QUICK_LIMIT} video mới nhất của kênh vào Kho`;
  fresh.addEventListener("click", () => quickCrawl(p, fresh));
  const open = document.createElement("a");
  open.className = "btn secondary small";
  open.textContent = "Mở kênh";
  if (/^https?:\/\//.test(p.url)) open.href = p.url;
  open.target = "_blank";
  open.rel = "noopener noreferrer";
  const del = document.createElement("button");
  del.type = "button";
  del.className = "btn secondary small";
  del.textContent = "Xoá";
  del.addEventListener("click", () => deleteProfile(p));
  btns.append(view, fresh, open, del);

  row.append(av, info, btns);
  return row;
}

function renderProfiles() {
  const list = $("p-list");
  list.textContent = "";
  $("p-none").style.display = profiles.length ? "none" : "block";
  $("p-toolbar").style.display = profiles.length ? "flex" : "none";
  renderProfileFilter();

  const shown = sortProfiles(
    profiles.filter((p) => !profileFilter || (p.platform || "").toLowerCase() === profileFilter)
  );
  const grouped = profileOrder === "platform";
  let lastKey = null;
  for (const p of shown) {
    const key = (p.platform || "").toLowerCase();
    if (grouped && key !== lastKey) {
      lastKey = key;
      const head = document.createElement("div");
      head.className = "pgroup";
      head.dataset.platform = key;
      const logo = logoEl(key);
      if (logo) head.appendChild(logo);
      head.append(PLATFORM_LABELS[key] || p.platform || "Khác");
      const count = document.createElement("span");
      count.className = "count";
      count.textContent = shown.filter((q) => (q.platform || "").toLowerCase() === key).length + " kênh";
      head.appendChild(count);
      list.appendChild(head);
    }
    list.appendChild(buildProfileRow(p, !grouped));
  }
}

const selectedYear = () => Number($("p-year").value) || 0;

function renderSaved() {
  // Server đã xếp trên cả kênh thì giữ nguyên thứ tự; chỉ khi nền tảng không xếp được mới tự xếp các video đã tải
  const items = !savedServerSort && $("p-sort").value === "popular"
    ? [...savedItems].sort((a, b) => (b.view_count || 0) - (a.view_count || 0))
    : savedItems;
  renderGrid(savedView, items);   // Kênh đã lưu (YouTube, TikTok) giữ nguyên tiêu đề gốc, không dịch
  const year = selectedYear();
  savedView.empty.textContent = year ? `Chưa thấy video năm ${year}${savedHasMore ? " trong phần đã quét. Bấm Xem thêm để quét tiếp." : "."}` : "Kênh chưa có video nào.";
  if (savedLoading) savedView.empty.style.display = "none";   // đang lấy: chưa nên báo "không có"
  $("p-more-wrap").style.display = savedHasMore ? "block" : "none";
  updateSavedNote();
}

// Dòng ghi chú dưới tiêu đề: đang hiện bao nhiêu video, cách xếp không làm được, bản nhớ cũ của Bilibili
function updateSavedNote() {
  const bits = [];
  const year = selectedYear();
  if (savedItems.length) bits.push(`Đang hiện ${savedItems.length}${savedTotal && !year ? "/" + savedTotal : ""} video${year ? " năm " + year : ""}`);
  if (savedMembers) bits.push(`đã bỏ qua ${savedMembers} video chỉ dành cho hội viên trả phí của kênh`);
  if (!savedServerSort && $("p-sort").value === "popular") bits.push("nền tảng này không xếp theo lượt xem cả kênh được, chỉ xếp các video đã tải");
  if (savedStaleAt) {
    bits.push(`Bilibili đang tạm chặn truy cập nên đây là danh sách đã lưu lúc ${new Date(savedStaleAt * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" })}. Sẽ tự cập nhật khi Bilibili cho phép lại`);
  }
  const text = bits.join(" · ");
  savedView.note.textContent = text ? text.charAt(0).toUpperCase() + text.slice(1) + "." : "";
}

// Ô sắp xếp và ô chọn năm theo nền tảng của kênh: "Nhiều lượt lưu" chỉ có ở Bilibili; lọc năm cần nền tảng cho biết ngày đăng
function syncSavedControls(p) {
  const bili = p.platform === "Bilibili";
  const opt = $("p-sort").querySelector('option[value="saved"]');
  opt.hidden = opt.disabled = !bili;
  if ($("p-sort").value === "saved" && !bili) $("p-sort").value = "new";
  const year = $("p-year");
  year.disabled = !savedCanYear;
  year.title = savedCanYear ? "" : `${p.platform} không cho biết ngày đăng của video ở danh sách kênh nên chưa lọc theo năm được`;
}

function fillYearOptions() {
  const sel = $("p-year");
  for (let y = new Date().getFullYear(); y >= YEAR_FROM; y--) {
    const o = document.createElement("option");
    o.value = String(y);
    o.textContent = `Năm ${y}`;
    sel.appendChild(o);
  }
}

try {
  const saved = localStorage.getItem(SORT_KEY);
  if (["new", "popular", "saved"].includes(saved)) $("p-sort").value = saved;
} catch {}
fillYearOptions();

$("p-sort").addEventListener("change", () => {
  try { localStorage.setItem(SORT_KEY, $("p-sort").value); } catch {}
  if (savedProfile) loadVideos(savedProfile, true);
});
$("p-year").addEventListener("change", () => { if (savedProfile) loadVideos(savedProfile, true); });

// Vào trang là tự lấy danh sách video của một kênh, không cần bấm: kênh mở lần trước (nhớ trong trình duyệt) hoặc kênh đầu
// danh sách. Không tự mở khung chi tiết. Chỉ một lần mỗi lần tải trang.
const LAST_PROFILE_KEY = "autoreup-saved-last-profile";
let autoOpened = false;

function autoOpenProfile() {
  if (autoOpened || !profiles.length) return;
  autoOpened = true;
  let lastId = null;
  try { lastId = localStorage.getItem(LAST_PROFILE_KEY); } catch {}
  openProfile(profiles.find((x) => x.id === lastId) || sortProfiles(profiles)[0]);
}

async function openProfile(p) {
  try { localStorage.setItem(LAST_PROFILE_KEY, p.id); } catch {}
  setSavedError("");
  currentProfilePlatform = p.platform;
  setTheme(p.platform);
  $("p-videos").style.display = "block";
  $("p-title").textContent = "Video của " + (p.name || "kênh") + (aliasOf(p) ? ` (${aliasOf(p)})` : "");
  savedView.grid.textContent = "";
  savedView.empty.style.display = "none";
  savedView.note.textContent = "";
  savedItems = [];
  savedProfile = p;
  savedView.selectedUrls.clear();
  $("p-select-note").textContent = "";
  resumeCrawl(p);
  $("p-year").value = "0";           // năm chỉ có nghĩa trong một kênh; cách xếp thì giữ giữa các kênh
  savedCanYear = false;              // chờ lô đầu cho biết nền tảng có ngày đăng không
  syncSavedControls(p);
  await loadVideos(p, true, true);
}

async function fetchProfileVideos(p, cursor) {
  const q = new URLSearchParams({ limit: SAVED_PAGE, offset: cursor, sort: $("p-sort").value });
  if (selectedYear()) q.set("year", selectedYear());
  const res = await fetch(`/api/profiles/${encodeURIComponent(p.id)}/videos?${q}`);
  let data = {};
  try { data = await res.json(); } catch {}
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Có lỗi xảy ra, vui lòng thử lại");
  return data;
}

// Lấy một lô video của kênh. reset = bắt đầu lại từ đầu (mở kênh, đổi cách xếp hoặc năm), không thì lấy tiếp từ `savedNext`
// ("Xem thêm", nối vào lưới, bỏ video trùng id). Đang lọc năm mà chưa đủ một lô thì gọi tiếp (mỗi yêu cầu server chỉ quét một
// đoạn của kênh) tới khi đủ, hết video hoặc hết YEAR_ROUNDS lượt; lô nào có thì hiện ngay.
async function loadVideos(p, reset, opening = false) {
  const seq = ++savedSeq;
  const stale = () => savedProfile !== p || seq !== savedSeq;   // đã mở kênh khác hoặc đổi cách xếp/năm trong lúc chờ
  const btn = $("p-more");
  if (reset) {
    savedItems = [];
    savedNext = 0;
    savedHasMore = false;
    savedTotal = null;
    savedStaleAt = null;
    savedMembers = 0;
  }
  savedLoading = true;
  btn.disabled = true;
  setBtnText(btn, "Đang tải...");
  const prog = reset ? mainProgress.start(selectedYear() ? `Đang tìm video năm ${selectedYear()}...` : "Đang tải video của kênh...") : null;
  if (reset) renderSaved();
  let added = 0;
  try {
    for (let round = 0; round < (selectedYear() ? YEAR_ROUNDS : 1); round++) {
      const data = await fetchProfileVideos(p, savedNext);
      if (stale()) return prog && prog.end();
      const have = new Set(savedItems.map((v) => v.id));
      const fresh = (data.items || []).filter((v) => !have.has(v.id));
      savedItems = savedItems.concat(fresh);
      added += fresh.length;
      savedMembers += data.skipped_members || 0;
      savedNext = Number.isInteger(data.next_offset) ? data.next_offset : savedItems.length;
      savedHasMore = !!data.has_more;
      savedTotal = data.total;
      savedServerSort = data.server_sort !== false;
      savedStaleAt = data.stale_at;
      savedCanYear = !!data.can_year;
      syncSavedControls(p);
      if (prog && selectedYear()) prog.set(`Đang tìm video năm ${selectedYear()}... đã thấy ${savedItems.length}`);
      if (!selectedYear() || !savedHasMore || added >= SAVED_PAGE) break;
      renderSaved();                 // chưa đủ một lô: hiện phần đã có rồi quét tiếp
    }
    savedLoading = false;
    renderSaved();
    if (prog) prog.end();
    if (!reset && !added && !savedHasMore) toast("Không còn video nào nữa");
  } catch (e) {
    if (stale()) return prog && prog.end();
    if (prog) prog.fail();
    if (opening) {                   // mở kênh mà không lấy được danh sách: giấu khung video, báo lỗi như trước
      savedView.note.textContent = "";
      $("p-videos").style.display = "none";
      currentProfilePlatform = "";
      setTheme("");
      setSavedError(e.message);
    } else {
      toast(e.message);
    }
  } finally {
    if (!stale()) {
      savedLoading = false;
      btn.disabled = false;
      setBtnText(btn, "Xem thêm");
    }
  }
}

// Nút "Xem thêm": lô kế tiếp của kênh đang mở, không giới hạn (tới khi hết video)
$("p-more").addEventListener("click", () => { if (savedProfile) loadVideos(savedProfile, false); });

async function deleteProfile(p) {
  if (!(await confirmDialog(`Xoá kênh "${p.name}" khỏi danh sách?\nVideo của kênh đã lưu trong Kho không bị ảnh hưởng.`, { title: "Xoá kênh?", ok: "Xoá kênh", danger: true }))) return;
  try {
    const res = await fetch(`/api/profiles/${encodeURIComponent(p.id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error("Không xoá được kênh");
    $("p-videos").style.display = "none";
    currentProfilePlatform = "";
    setTheme("");
    loadProfiles();
  } catch (e) {
    setSavedError(e.message);
  }
}

/* ----- Tìm kênh từ link video ----- */
function hideFound() {
  const box = $("p-found");
  box.hidden = true;
  box.textContent = "";
}

// found = trả lời của POST /api/profiles/resolve (kind "video"): hiện kênh tìm được và cho lưu / mở
function showFound(found) {
  const box = $("p-found");
  box.textContent = "";
  const head = document.createElement("div");
  head.className = "pf-head";
  const logo = logoEl(found.platform);
  if (logo) head.appendChild(logo);
  const info = document.createElement("div");
  info.className = "pf-info";
  const name = document.createElement("b");
  name.textContent = found.name || found.url;
  const sub = document.createElement("span");
  sub.className = "hint";
  sub.textContent = "Kênh đăng video" + (found.video && found.video.title ? ": " + found.video.title : "");
  const link = document.createElement("a");
  link.href = found.url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = found.url;
  info.append(name, sub, link);
  head.appendChild(info);

  const act = document.createElement("div");
  act.className = "pf-act";
  if (found.saved) {
    act.appendChild(stateBadge("done", "Đã lưu"));
    const open = iconButton("ui-eye", "Mở kênh", "btn small");
    open.addEventListener("click", () => {
      hideFound();
      $("p-url").value = "";
      openProfile(found.saved);
    });
    act.appendChild(open);
  } else {
    const save = iconButton("ui-bookmark", "Lưu kênh này", "btn small");
    save.addEventListener("click", async () => {
      save.disabled = true;
      setSavedError("");
      try {
        const res = await fetch("/api/profiles", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: found.url, name: found.name || null }),
        });
        let data = {};
        try { data = await res.json(); } catch {}
        if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không lưu được kênh");
        toast(`Đã lưu kênh ${data.name}`);
        hideFound();
        $("p-url").value = "";
        await loadProfiles();
      } catch (err) {
        setSavedError(err.message);
        save.disabled = false;
      }
    });
    act.appendChild(save);
  }
  const close = iconButton("ui-x", "Đóng", "btn secondary small");
  close.addEventListener("click", hideFound);
  act.appendChild(close);
  box.append(head, act);
  box.hidden = false;
}

$("p-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  setSavedError("");
  hideFound();
  const url = $("p-url").value.trim();
  if (!url) return;
  $("p-add").disabled = true;
  setBtnText($("p-add"), "Đang tìm kênh...");
  try {
    // Link kênh thì đi tiếp lưu ngay; link video thì tìm kênh của video rồi hỏi lại trước khi lưu
    const rr = await fetch("/api/profiles/resolve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    let found = {};
    try { found = await rr.json(); } catch {}
    if (!rr.ok) throw new Error(typeof found.detail === "string" ? found.detail : "Không tìm được kênh từ link này");
    if (found.kind === "video") {
      showFound(found);
      return;
    }
    setBtnText($("p-add"), "Đang lưu...");
    const res = await fetch("/api/profiles", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không lưu được kênh");
    $("p-url").value = "";
    toast(`Đã lưu kênh ${data.name}`);
    loadProfiles();
  } catch (err) {
    setSavedError(err.message);
  } finally {
    $("p-add").disabled = false;
    setBtnText($("p-add"), "Lưu kênh");
  }
});

/* ----- Crawl: lưu hàng loạt video của kênh vào kho ----- */
let crawlTimer = null;
let crawlId = null;

function crawlSummary(c) {
  const bits = [`đã lưu ${c.saved}`];
  if (c.skipped) bits.push(`bỏ qua ${c.skipped} (đã có trong kho hoặc chỉ dành cho hội viên trả phí)`);
  if (c.failed) bits.push(`lỗi ${c.failed}`);
  return bits.join(", ");
}

// Nút "Lấy thêm": kênh nhớ đã quét đến video thứ mấy (crawled_to, lưu cùng kênh), bấm để lấy tiếp các video cũ hơn
function updateCrawlMore() {
  const btn = $("p-crawl-more");
  const p = savedProfile;
  const n = Number($("p-crawl-n").value);
  const show = !!p && p.crawled_to > 0 && !p.crawl_complete;
  btn.hidden = !show;
  if (show) setBtnText(btn, `Lấy thêm ${n} video cũ hơn (từ video ${p.crawled_to + 1})`);
  if (p && p.crawl_complete && !$("p-crawl-note").textContent) {
    $("p-crawl-note").textContent = `Đã quét hết video của kênh (${p.crawled_to} video). Bấm "Lưu kênh vào kho" để lấy video mới đăng.`;
  }
}
$("p-crawl-n").addEventListener("change", updateCrawlMore);

async function refreshSavedProfile() {
  try {
    const d = await jsonOrEmpty(await fetch("/api/profiles"));
    const fresh = (d.profiles || []).find((x) => savedProfile && x.id === savedProfile.id);
    if (fresh) Object.assign(savedProfile, fresh);
  } catch {}
  updateCrawlMore();
  loadProfileStats();                                // số video trong Kho và lần lấy cuối của danh sách kênh
}

// Dòng thời gian kết quả từng video của lần lưu kênh (mới nhất ở trên): ✓ đã lưu, ⏭ đã có trong Kho, ✗ lỗi kèm lý do
function renderCrawlLog(c) {
  const ol = $("p-crawl-log");
  const rows = c.log || [];
  ol.textContent = "";
  ol.hidden = !rows.length;
  const ICON = { saved: "ui-check", skipped: "ui-archive", failed: "ui-alert" };
  const LABEL = { saved: "Đã lưu", skipped: "Đã có trong Kho", failed: "Lỗi" };
  for (const r of [...rows].reverse().slice(0, 60)) {
    const li = document.createElement("li");
    li.dataset.state = r.status;
    li.appendChild(iconEl(ICON[r.status] || "ui-clock"));
    const t = document.createElement("span");
    t.className = "cl-t";
    t.textContent = r.title || "(không có tiêu đề)";
    const s = document.createElement("small");
    // video bỏ qua kèm lý do (chỉ dành cho hội viên trả phí) thì nêu lý do, không ghi nhầm là "đã có trong Kho"
    s.textContent = r.error && r.status !== "saved" ? `${r.status === "failed" ? LABEL.failed : "Bỏ qua"}: ${r.error}` : LABEL[r.status] || r.status;
    const tm = document.createElement("time");
    tm.textContent = r.at ? new Date(r.at * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";
    li.append(t, s, tm);
    ol.appendChild(li);
  }
}

function renderCrawl(c) {
  renderCrawlLog(c);
  const note = $("p-crawl-note");
  const running = c.status === "listing" || c.status === "running";
  $("p-crawl").disabled = running;
  $("p-crawl-more").disabled = running;
  $("p-crawl-n").disabled = running;
  note.textContent = "";
  if (c.status === "listing") {
    note.textContent = "Đang lấy danh sách video của kênh...";
  } else if (running) {
    note.append(`Đang lưu ${c.done}/${c.total}: ${crawlSummary(c)}. `);
    const cancel = document.createElement("a");
    cancel.href = "#";
    cancel.textContent = "Huỷ";
    cancel.addEventListener("click", async (e) => {
      e.preventDefault();
      try { await fetch(`/api/library/crawls/${c.id}`, { method: "DELETE" }); } catch {}
    });
    note.appendChild(cancel);
    const bg = document.createElement("div");
    bg.textContent = "Việc này chạy nền trên máy chủ: bạn có thể sang trang khác, xem lại ở Tổng quan hoặc Kho.";
    note.appendChild(bg);
    if (c.current) {
      const cur = document.createElement("div");
      cur.textContent = "Đang xử lý: " + c.current;
      note.appendChild(cur);
    }
  } else if (c.status === "done") {
    note.textContent = `Xong video ${c.offset + 1}–${c.offset + c.total}: ${crawlSummary(c)}. Xem ở tab Kho.`;
  } else if (c.status === "cancelled") {
    note.textContent = `Đã huỷ (đến video ${c.offset + c.done}): ${crawlSummary(c)}.`;
  } else {
    note.textContent = (c.error || "Không lưu được kênh vào kho.") + ` (${crawlSummary(c)})`;
  }
}

async function pollCrawl() {
  clearTimeout(crawlTimer);
  if (!crawlId) return;
  let c;
  try {
    const res = await fetch(`/api/library/crawls/${crawlId}`);
    c = await jsonOrEmpty(res);
    if (!res.ok) throw new Error();
  } catch {
    $("p-crawl-note").textContent = "Mất kết nối với tác vụ lưu kênh.";
    $("p-crawl").disabled = $("p-crawl-more").disabled = $("p-crawl-n").disabled = false;
    return;
  }
  renderCrawl(c);
  markLibraryRows(savedView);                      // video vừa lưu hiện nhãn "Trong kho" ngay
  if (c.status === "listing" || c.status === "running") {
    crawlTimer = setTimeout(pollCrawl, 1500);
  } else {
    if (c.status === "done") toast(`✓ Đã lưu kênh vào kho: ${crawlSummary(c)}`);
    await refreshSavedProfile();                   // cập nhật "đã quét đến video thứ mấy" cho nút Lấy thêm
  }
}

async function startCrawl(offset) {
  if (!savedProfile) return;
  const n = Number($("p-crawl-n").value);
  const what = offset ? `${n} video cũ hơn (từ video ${offset + 1})` : `${n} video mới nhất`;
  if (!(await confirmDialog(`Lưu ${what} của "${savedProfile.name}" vào kho?\nVideo đã có trong kho sẽ được bỏ qua. Việc này chạy nền, có thể mất vài phút.`, { title: "Lưu vào Kho?", ok: "Lưu vào Kho" }))) return;
  $("p-crawl").disabled = $("p-crawl-more").disabled = true;
  try {
    const res = await fetch("/api/library/crawl", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_id: savedProfile.id, limit: n, offset }),
    });
    const c = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof c.detail === "string" ? c.detail : "Không bắt đầu được");
    crawlId = c.id;
    renderCrawl(c);
    pollCrawl();
  } catch (e) {
    toast(e.message);
    $("p-crawl").disabled = $("p-crawl-more").disabled = false;
  }
}
$("p-crawl").addEventListener("click", () => startCrawl(0));
$("p-crawl-more").addEventListener("click", () => startCrawl((savedProfile && savedProfile.crawled_to) || 0));

// Mở lại kênh đang được crawl (hoặc vừa xong) thì nối lại thanh trạng thái
async function resumeCrawl(profile) {
  crawlId = null;
  clearTimeout(crawlTimer);
  $("p-crawl-note").textContent = "";
  $("p-crawl").disabled = $("p-crawl-more").disabled = $("p-crawl-n").disabled = false;
  updateCrawlMore();
  try {
    const res = await fetch("/api/library/crawls");
    const d = await jsonOrEmpty(res);
    const c = (d.crawls || []).find((x) => x.profile_id === profile.id && (x.status === "listing" || x.status === "running"));
    if (c && savedProfile === profile) {
      crawlId = c.id;
      renderCrawl(c);
      pollCrawl();
    }
  } catch {}
}

const savedView = createView("p-grid", null, "p-note", "p-empty", false, () => currentProfilePlatform.toLowerCase());
savedView.quickDownload = true;   // nút "Tải nhanh" (về trình duyệt) trên từng video
savedView.library = true;         // nút "Lưu vào kho" (file thật trên máy chạy ClipNest)
savedView.selectable = true;      // ô chọn nhiều video rồi "Lưu đã chọn vào kho"
savedView.hideChannel = true;     // cả lưới là một kênh: thẻ không lặp tên kênh, nhường chỗ cho lượt xem và ngày đăng

/* ----- Chọn nhiều video của kênh rồi lưu vào kho (POST /api/library/batch) ----- */
let selectBusy = false;
const SELECT_CHUNK = 50;   // khớp BATCH_MAX ở backend/kho_video/services/kho.py

function selectedRows() { return savedView.rows.filter((r) => r.check && r.check.checked); }

function updateSelectBar() {
  const rows = savedView.rows.filter((r) => r.check);
  $("p-select-bar").hidden = !rows.length;
  const n = selectedRows().length;
  $("p-select-count").textContent = n ? `Đã chọn ${n} video` : "Chọn video để lưu vào kho";
  $("p-select-all").disabled = selectBusy || !rows.some((r) => !r.check.disabled && !r.check.checked);
  $("p-select-none").disabled = selectBusy || !n;
  $("p-select-save").disabled = selectBusy || !n;
}
savedView.onSelect = updateSelectBar;

function setAllSelected(on) {
  for (const r of savedView.rows) {
    if (!r.check || r.check.disabled) continue;
    r.check.checked = on;
    if (on) savedView.selectedUrls.add(r.item.url);
    else savedView.selectedUrls.delete(r.item.url);
  }
  updateSelectBar();
}
$("p-select-all").addEventListener("click", () => setAllSelected(true));
$("p-select-none").addEventListener("click", () => setAllSelected(false));

const rowByUrl = (url) => savedView.rows.find((r) => r.item.url === url);

// Nút "Lưu vào kho" trên thẻ: đang gửi/đang lưu thì khoá và hiện chữ trạng thái; xong thì markInLibrary lo, lỗi thì trả lại
function setRowBusy(row, text) {
  if (!row || !row.libBtn || row.libId) return;
  row.libBtn.disabled = true;
  row.libBtn.setAttribute("aria-busy", "true");
  row.libBtn.querySelector("span").textContent = text;
}
function resetRowBtn(row) {
  if (!row || !row.libBtn || row.libId) return;
  row.libBtn.disabled = false;
  row.libBtn.removeAttribute("aria-busy");
  row.libBtn.querySelector("span").textContent = "Lưu vào kho";
}

// Theo dõi các tác vụ đã nhận: video nào lưu xong thì gắn "✓ Trong kho" ngay trên lưới;
// thanh tiến trình chính chạy theo số video đã xong (cộng phần trăm của video đang tải)
async function watchSelectJobs(p, started, prog) {
  const pending = new Map(started.map((s) => [s.job_id, s.url]));
  let done = 0, failed = 0;
  const total = pending.size;
  const note = $("p-select-note");
  while (pending.size && savedProfile === p) {
    await new Promise((r) => setTimeout(r, 2000));
    let running = 0;   // phần trăm của video đang tải (0..100)
    for (const [id, url] of [...pending]) {
      let st;
      try {
        const res = await fetch(`/api/library/jobs/${id}`);
        st = await jsonOrEmpty(res);
        if (!res.ok) st = { status: "error" };
      } catch { continue; }
      const row = rowByUrl(url);
      if (st.status === "done") {
        if (row && st.item) markInLibrary(row, st.item.id);
        pending.delete(id);
        done++;
      } else if (st.status === "error" || st.status === "cancelled") {
        resetRowBtn(row);
        pending.delete(id);
        failed++;
      } else if (st.status === "downloading") {
        running = Math.max(running, st.percent || 0);
        setRowBusy(row, `Đang lưu ${st.percent || 0}%`);
      } else {
        setRowBusy(row, st.status === "queued" ? "Đang chờ..." : "Đang lấy thông tin...");
      }
    }
    note.textContent = `Đã lưu ${done}/${total}` + (failed ? ` · lỗi ${failed}` : "") + (pending.size ? " · đang lưu lần lượt..." : "");
    prog.set(`Đang lưu vào kho: ${done + failed}/${total} video`, Math.round(((done + failed + running / 100) / total) * 100));
  }
  if (savedProfile === p && failed === total) prog.fail();
  else prog.end();
}

$("p-select-save").addEventListener("click", async () => {
  const p = savedProfile;
  const rows = selectedRows();
  if (!p || !rows.length || selectBusy) return;
  const urls = rows.map((r) => r.item.url);
  const note = $("p-select-note");
  const btn = $("p-select-save");
  const idleLabel = "Lưu đã chọn vào kho";
  selectBusy = true;
  updateSelectBar();
  btn.setAttribute("aria-busy", "true");
  setBtnText(btn, "Đang gửi...");
  rows.forEach((r) => setRowBusy(r, "Đang gửi..."));
  const prog = mainProgress.start(`Đang gửi ${urls.length} video vào kho...`);
  note.textContent = "Đang gửi...";
  const started = [];
  let have = 0, bad = 0;
  const endBusy = () => {
    selectBusy = false;
    btn.removeAttribute("aria-busy");
    setBtnText(btn, idleLabel);
  };
  try {
    for (let i = 0; i < urls.length; i += SELECT_CHUNK) {
      const res = await fetch("/api/library/batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ urls: urls.slice(i, i + SELECT_CHUNK) }),
      });
      const d = await jsonOrEmpty(res);
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không gửi được danh sách video");
      for (const r of d.results || []) {
        if (r.status === "started") started.push(r);
        else if (r.status === "exists") {
          have++;
          const row = rowByUrl(r.url);
          if (row && r.item_id) markInLibrary(row, r.item_id);
        } else bad++;
      }
    }
  } catch (e) {
    prog.fail();
    rows.forEach(resetRowBtn);
    note.textContent = e.message;
    endBusy();
    updateSelectBar();
    return;
  }
  const startedUrls = new Set(started.map((s) => s.url));
  for (const r of rows) {   // bỏ chọn các video đã gửi đi
    savedView.selectedUrls.delete(r.item.url);
    if (r.check && !r.check.disabled) r.check.checked = false;
    if (startedUrls.has(r.item.url)) setRowBusy(r, "Đang chờ...");
    else resetRowBtn(r);   // đã có trong kho (markInLibrary lo) hoặc link lỗi: trả lại nút
  }
  endBusy();
  updateSelectBar();
  note.textContent = `${started.length} video đang lưu · ${have} đã có` + (bad ? ` · ${bad} lỗi` : "") + ".";
  if (started.length) watchSelectJobs(p, started, prog);
  else prog.end();
});

loadProfiles();
