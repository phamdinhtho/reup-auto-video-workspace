// Trang Kho: dán nhiều link để lưu vào Kho (parseLinks, addLinks) và các nút chuyển tab, mở/đóng khung thêm link.
/* ----- Dán nhiều link: lưu lần lượt vào kho (POST /api/library/batch) ----- */
const BATCH_MAX = 50;   // khớp BATCH_MAX ở backend/services/kho_video/kho.py

// Dán nhiều link, cách nhau bằng dòng mới hoặc dấu cách. Riêng link tải trực tiếp của CDN Bilibili có thể kèm tiêu đề sau link
// trên cùng một dòng ("<link> <tiêu đề>"): link đó không mang thông tin video. Trả danh sách mục gửi lên server (đã bỏ trùng theo link).
const CDN_LINK = /^https:\/\/[^/\s]*(?:bilivideo\.(?:com|cn)|akamaized\.net)\//i;

function parseLinks(text) {
  const out = [], seen = new Set();
  const add = (entry, url) => { if (!seen.has(url)) { seen.add(url); out.push(entry); } };
  for (const raw of text.split(/\r?\n/)) {
    const tokens = raw.trim().split(/\s+/).filter(Boolean);
    const urls = tokens.filter((t) => /^https?:\/\//i.test(t));
    if (!urls.length) continue;
    if (urls.length === 1 && tokens[0] === urls[0] && CDN_LINK.test(urls[0])) add(tokens.join(" "), urls[0]);   // link CDN + tiêu đề
    else for (const u of urls) add(u, u);
  }
  return out;
}

function addResultRow(r) {
  const row = document.createElement("div");
  row.className = "lib-job";
  const t = document.createElement("span");
  t.className = "lj-title";
  t.textContent = r.title || r.url;
  t.title = r.url;
  const s = document.createElement("span");
  s.className = "lj-state";
  if (r.status === "error") {
    s.textContent = r.error || "Lỗi";
    s.classList.add("lib-missing");
  } else {
    s.textContent = r.status === "exists" ? (r.excluded ? "Đã bị loại bỏ (không lưu lại; Khôi phục ở tab Loại bỏ nếu muốn)" : "Đã có trong kho") : "Đã đưa vào hàng đợi";
  }
  row.append(t, s);
  return row;
}

async function addLinks() {
  const box = $("lib-urls");
  const note = $("lib-add-note");
  const list = $("lib-add-result");
  const all = parseLinks(box.value);
  list.textContent = "";
  if (!all.length) {
    note.textContent = "Chưa có link nào (link phải bắt đầu bằng http:// hoặc https://).";
    return;
  }
  const links = all.slice(0, BATCH_MAX);
  $("lib-add-btn").disabled = true;
  note.textContent = "Đang gửi...";
  try {
    const res = await fetch("/api/library/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ urls: links }),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không gửi được danh sách link");
    const results = d.results || [];
    for (const r of results) list.appendChild(addResultRow(r));
    const n = (s) => results.filter((r) => r.status === s).length;
    const bits = [`${n("started")} đang lưu`, `${n("exists")} đã có`];
    if (n("error")) bits.push(`${n("error")} lỗi`);
    if (all.length > BATCH_MAX) bits.push(`bỏ ${all.length - BATCH_MAX} link vượt quá ${BATCH_MAX}`);
    note.textContent = bits.join(" · ") + (n("started") ? ". Các video được lưu lần lượt, theo dõi ở danh sách phía dưới." : ".");
    // Giữ lại các link lỗi để sửa; link đã nhận thì xoá khỏi ô
    const bad = new Set(results.filter((r) => r.status === "error").map((r) => r.url));
    const keep = links.filter((line) => bad.has(line.split(/\s+/)[0]));
    box.value = [...keep, ...all.slice(BATCH_MAX)].join("\n");
    loadLibrary();
  } catch (e) {
    note.textContent = e.message;
  } finally {
    $("lib-add-btn").disabled = false;
  }
}
$("lib-add-btn").addEventListener("click", addLinks);

for (const b of document.querySelectorAll(".lib-tab")) b.addEventListener("click", () => setTab(b.dataset.tab));
$("lib-add-toggle").addEventListener("click", () => {
  const d = $("lib-add");
  d.open = !d.open;
  $("lib-add-toggle").setAttribute("aria-expanded", String(d.open));
  if (d.open) {
    if (isPanelView()) lib.srcView = "videos";           // đang ở Dọn dẹp hoặc Danh sách phát: quay về lưới video để thấy video vừa lưu
    setTab(lib.tab === "files" ? "source" : lib.tab);
    $("lib-urls").focus();
  }
});
