/* Trang AI dịch: thứ tự ưu tiên các trình dịch, cái nào đang được dùng và công tắc bật/tắt của từng cái
   (dữ liệu do server dựng trong backend/services/translate.py: translator_chain, trả kèm GET /api/translate/status). */

const AIO_STATE = {
  active: { text: "Đang dùng", badge: "done" },
  ready: { text: "Sẵn sàng", badge: "running" },
  off: { text: "Tắt", badge: "" },
};

// Công tắc của từng trình dịch: id mục -> {url, tên hiển thị trong thông báo}
const AIO_SWITCH_URL = { webchat: "/api/translate/web", api: "/api/translate/api" };

function aioRow(c, index) {
  const row = document.createElement("div");
  row.className = "aik-row";

  const head = document.createElement("div");
  head.className = "aik-head";
  const name = document.createElement("span");
  name.className = "aik-name";
  name.textContent = `${index + 1}. ${c.label}`;
  const st = AIO_STATE[c.state] || AIO_STATE.off;
  const badge = document.createElement("span");
  badge.className = "flow-badge";
  if (st.badge) badge.dataset.state = st.badge;
  badge.textContent = st.text;
  head.append(name, badge);
  row.appendChild(head);

  if (c.switch && AIO_SWITCH_URL[c.id]) {
    const label = document.createElement("label");
    label.className = "check";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.autocomplete = "off";
    box.checked = !!c.switch.on;
    box.disabled = !c.switch.can;
    box.setAttribute("aria-label", `Bật/tắt: ${c.label}`);
    box.addEventListener("change", () => aioToggle(c.id, box));
    label.append(box, c.switch.on ? "Bật" : "Tắt");
    row.appendChild(label);
  }

  const note = [c.note, c.error ? "Lỗi gần nhất: " + c.error : ""].filter(Boolean).join(" ");
  if (note) {
    const hint = document.createElement("div");
    hint.className = "hint";
    hint.textContent = note;
    row.appendChild(hint);
  }
  return row;
}

// Dựng lại từ dữ liệu /api/translate/status (aiRefreshWarning gọi hàm này sau mỗi thay đổi)
function aioRender(d) {
  if (!d || !Array.isArray(d.chain)) return;
  const cur = d.chain.find((c) => c.id === d.current);
  $("aio-current").textContent = cur ? `Đang ưu tiên: ${cur.label}` : "";
  const list = $("aio-list");
  list.textContent = "";
  d.chain.forEach((c, i) => list.appendChild(aioRow(c, i)));
}

async function aioToggle(id, box) {
  box.disabled = true;
  $("aio-note").textContent = "";
  try {
    await aiRequest("PUT", AIO_SWITCH_URL[id], { enabled: box.checked });
    if (typeof aiwLoad === "function") aiwLoad();    // khối DeepSeek bên dưới có công tắc riêng
    if (typeof aikReload === "function") aikReload();   // dòng tóm tắt của danh sách key
  } catch (e) {
    box.checked = !box.checked;
    $("aio-note").textContent = e.message;
  } finally {
    aiRefreshWarning();   // dựng lại cả chuỗi từ server
  }
}

aiRefreshWarning();
