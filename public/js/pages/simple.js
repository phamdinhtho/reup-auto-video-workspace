/* Chế độ gọn cho trang Quy trình và Chỉnh sửa: mặc định chỉ hiện tuỳ chọn cơ bản, phần còn lại ở nút "Tuỳ chọn nâng cao"
   (nhớ ở localStorage khoá clipnest-adv); thêm dòng hướng dẫn 3 bước. CSS ẩn/hiện nằm cuối styles.css (body.adv-off). */
(function () {
  const page = document.body.dataset.page;
  let on = false;
  try { on = localStorage.getItem("clipnest-adv") === "1"; } catch { /* không có localStorage thì mặc định gọn */ }
  document.body.classList.toggle("adv-off", !on);

  function howTo(text) {
    const p = document.createElement("p");
    p.className = "how-to";
    p.textContent = text;
    return p;
  }
  function advButton(host) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn secondary small adv-toggle";
    const sync = () => {
      const off = document.body.classList.contains("adv-off");
      b.textContent = off ? "Hiện tuỳ chọn nâng cao" : "Ẩn tuỳ chọn nâng cao";
      b.setAttribute("aria-pressed", String(!off));
    };
    b.addEventListener("click", () => {
      const off = document.body.classList.toggle("adv-off");
      try { localStorage.setItem("clipnest-adv", off ? "0" : "1"); } catch { /* bỏ qua */ }
      sync();
    });
    sync();
    host.appendChild(b);
  }

  if (page === "flow") {
    const work = document.querySelector(".wf-work");
    if (work) work.before(howTo("Cách dùng: ① Dán link hoặc chọn video ở bên trái → ② Chọn ngôn ngữ và giọng đọc ở bên phải → ③ Bấm \"Chạy quy trình\" ở dưới."));
    const opts = document.querySelector(".wf-opts");
    if (opts) advButton(opts);
  } else if (page === "edit") {
    const form = document.getElementById("e-form");
    if (form) form.prepend(howTo("Cách dùng: ① Chọn video ở các nút \"Nguồn\" → ② Chọn đoạn cắt và chỉnh bên phải → ③ Bấm \"Xuất\" ở dưới."));
    const side = document.querySelector(".ed-side");
    if (side) advButton(side);
  }
})();
