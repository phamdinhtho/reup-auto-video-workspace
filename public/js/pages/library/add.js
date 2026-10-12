// Trang Kho: dán nhiều link để lưu vào Kho (parseLinks, addLinks) và các nút chuyển tab, mở/đóng khung thêm link.
/* ----- Dán nhiều link: lưu lần lượt vào kho (POST /api/library/batch) ----- */
const BATCH_MAX = 50;   // khớp BATCH_MAX ở backend/services/library.py

function parseLinks(text) {
  const out = [];
  for (const part of text.split(/\s+/)) {
    if (/^https?:\/\//i.test(part) && !out.includes(part)) out.push(part);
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
    s.textContent = r.status === "exists" ? "Đã có trong kho" : "Đã đưa vào hàng đợi";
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
    box.value = [...bad, ...all.slice(BATCH_MAX)].join("\n");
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
  if (d.open) { setTab(lib.tab === "files" ? "source" : lib.tab); $("lib-urls").focus(); }
});
