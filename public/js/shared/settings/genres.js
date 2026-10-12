// Cài đặt: thể loại dịch lấy từ backend, dùng chung cho hộp Cài đặt và form Quy trình.
// Thể loại dịch: danh sách lấy từ backend (GET /api/translate/status), dùng chung cho hộp Cài đặt và form Quy trình
let genreList = null;
async function loadGenres() {
  if (genreList) return genreList;
  try {
    const d = await (await fetch("/api/translate/status")).json();
    genreList = Array.isArray(d.genres) ? d.genres : [];
  } catch { genreList = []; }
  return genreList;
}

async function syncGenreSelects() {
  const list = await loadGenres();
  for (const id of ["set-genre", "wf-genre"]) {
    const sel = $(id);
    if (!sel) continue;
    sel.textContent = "";
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "Chung (không chọn thể loại)";
    sel.appendChild(none);
    for (const g of list) {
      const o = document.createElement("option");
      o.value = g.code;
      o.textContent = g.label;
      sel.appendChild(o);
    }
    sel.value = list.some((g) => g.code === settings.genre) ? settings.genre : "";
  }
  if ($("set-note")) $("set-note").value = settings.styleNote;
}
for (const id of ["set-genre", "wf-genre"]) {
  if ($(id)) $(id).addEventListener("change", () => { settings.genre = $(id).value; saveSettings(); syncGenreSelects(); });
}
if ($("set-note")) $("set-note").addEventListener("input", () => { settings.styleNote = $("set-note").value.slice(0, 300); saveSettings(); });

