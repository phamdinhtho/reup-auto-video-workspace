/* Trang AI dịch: thứ tự ưu tiên các trình dịch, cái nào đang được dùng và công tắc bật/tắt của từng cái
   (dữ liệu do server dựng trong backend/services/ai/dich.py: translator_chain, trả kèm GET /api/translate/status). */

const AIO_STATE = {
  active: { text: "Đang dùng", badge: "done" },
  ready: { text: "Sẵn sàng", badge: "running" },
  off: { text: "Tắt", badge: "" },
};

// Công tắc của từng trình dịch: id mục -> {url, tên hiển thị trong thông báo}
const AIO_SWITCH_URL = { annamax: "/api/translate/annamax", chatgpt: "/api/translate/chatgpt", api: "/api/translate/api" };

function aioRow(c, index) {
  const row = document.createElement("div");
  row.className = "ai-step";
  const st = AIO_STATE[c.state] || AIO_STATE.off;
  row.dataset.state = c.state in AIO_STATE ? c.state : "off";

  const num = document.createElement("span");
  num.className = "ai-step-n";
  num.textContent = String(index + 1);
  const body = document.createElement("div");
  body.className = "ai-step-body";
  const name = document.createElement("b");
  name.className = "ai-step-name";
  name.textContent = c.label;
  const badge = document.createElement("span");
  badge.className = "flow-badge";
  if (st.badge) badge.dataset.state = st.badge;
  badge.textContent = st.text;
  body.append(name, badge);
  row.append(num, body);

  const side = document.createElement("div");
  side.className = "ai-step-side";
  const note = [c.note, c.error ? "Lỗi gần nhất: " + c.error : ""].filter(Boolean).join(" ");
  if (note) {
    const box = document.createElement("div");
    box.className = "ai-tipbox ai-step-tip";
    box.hidden = true;
    const p = document.createElement("p");
    p.className = "hint";
    p.textContent = note;
    box.appendChild(p);
    side.appendChild(aiTipBtn(box, !!c.error));
    row.appendChild(box);
  }
  if (c.switch && AIO_SWITCH_URL[c.id]) {
    const label = document.createElement("label");
    label.className = "check ai-sw";
    label.title = c.switch.on ? "Đang bật, bấm để tắt" : "Đang tắt, bấm để bật";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.autocomplete = "off";
    box.checked = !!c.switch.on;
    box.disabled = !c.switch.can;
    box.setAttribute("aria-label", `Bật/tắt: ${c.label}`);
    box.addEventListener("change", () => aioToggle(c.id, box));
    label.appendChild(box);
    side.appendChild(label);
  }
  row.insertBefore(side, row.querySelector(".ai-step-tip"));
  return row;
}

// Dựng lại từ dữ liệu /api/translate/status (aiRefreshWarning gọi hàm này sau mỗi thay đổi)
function aioRender(d) {
  if (!d || !Array.isArray(d.chain)) return;
  const cur = d.chain.find((c) => c.id === d.current);
  $("aio-current").textContent = cur ? `Ưu tiên: ${cur.label}` : "";
  const list = $("aio-list");
  list.textContent = "";
  d.chain.forEach((c, i) => list.appendChild(aioRow(c, i)));
}

async function aioToggle(id, box) {
  box.disabled = true;
  $("aio-note").textContent = "";
  try {
    await aiRequest("PUT", AIO_SWITCH_URL[id], { enabled: box.checked });
    if (typeof aicLoad === "function") aicLoad();    // khối ChatGPT bên dưới có công tắc riêng
    if (typeof aianLoad === "function") aianLoad();  // khối Annamax bên dưới có công tắc riêng
    if (typeof aikReload === "function") aikReload();   // dòng tóm tắt của danh sách key
  } catch (e) {
    box.checked = !box.checked;
    $("aio-note").textContent = e.message;
  } finally {
    aiRefreshWarning();   // dựng lại cả chuỗi từ server
  }
}

aiRefreshWarning();
