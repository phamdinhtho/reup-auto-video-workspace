/* Trang AI dịch: khối "Đang dịch bằng" = CHUỖI AI dịch theo thứ tự dự phòng (20/11/2026). Người dùng: "làm thêm dịch ChatGPT -> DeepSeek -> Meta AI -> Grok -> Qwen
   theo thứ tự nếu AI lỗi", rồi "sửa lại giao diện theo kiểu dễ quản lý hơn": ba thẻ ngang cũ không chứa nổi 6 trình, nên mỗi trình là MỘT DÒNG theo đúng thứ tự thử,
   có đường nối giữa các số thứ tự (lượt dịch lỗi thì trình ở dòng dưới làm). Mỗi dòng: số thứ tự, tên, trạng thái (Đang dùng / Dự phòng / Tắt), ghi chú và lỗi gần nhất
   LUÔN HIỆN (không giấu sau nút), kết quả dịch thử, nút Dịch thử (ChatGPT, Meta AI, Grok, Qwen) và công tắc. Đầu khối có dải tóm tắt thứ tự (`#aio-flow`: trình đang
   dùng tô nổi, trình tắt gạch mờ). Dữ liệu do server dựng (backend/ai/services/dich.py: translator_chain, trả kèm GET /api/translate/status); chữ từ server chỉ qua textContent.
   26/11/2026: Claude (Claude Code CLI, hạn mức gói Max) đứng ĐẦU chuỗi; ghi chú của dòng Claude luôn hiện mức hạn mức đã dùng hoặc lý do đang nghỉ / tạm bỏ qua. */

const AIO_STATE = {
  active: { text: "Đang dùng", badge: "done" },
  ready: { text: "Dự phòng", badge: "running" },
  off: { text: "Tắt", badge: "" },
  cho: { text: "Chưa dùng được", badge: "paused" },    // công tắc BẬT nhưng chưa đăng nhập / đang nghỉ vì hết lượt / chưa có key: lý do ở dòng ghi chú
};

function aioTrangThai(c) {
  if (c.state in AIO_STATE && c.state !== "off") return c.state;
  return c.switch && c.switch.on ? "cho" : "off";
}
const AIO_WEB_KHAC = ["meta", "grok", "qwen"];
const aioThu = {};      // id trình -> {ok, text}: kết quả dịch thử gần nhất (giữ qua các lần dựng lại khối)

function aioSwitchUrl(id) {
  if (AIO_WEB_KHAC.includes(id)) return `/api/translate/web-khac/${id}`;
  return { claude: "/api/translate/claude", chatgpt: "/api/translate/chatgpt", webchat: "/api/translate/web", api: "/api/translate/api" }[id] || "";
}

// Nút Dịch thử: Claude (Claude Code CLI, 26/11/2026) khi có CLI và đang bật, Meta AI / Grok / Qwen khi đã đăng nhập (server báo `test`), ChatGPT khi đã đăng nhập.
// DeepSeek và API key có nút kiểm tra riêng ở khối bên dưới.
function aioTestUrl(c) {
  if (c.id === "claude") return c.test ? "/api/translate/claude/test" : "";
  if (AIO_WEB_KHAC.includes(c.id)) return c.test ? `/api/translate/web-khac/${c.id}/test` : "";
  if (c.id === "chatgpt") return c.switch && c.switch.can ? "/api/translate/chatgpt/test" : "";
  return "";
}

function aioEl(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function aioRow(c, index) {
  const row = aioEl("li", "aio-row");
  row.dataset.state = aioTrangThai(c);
  const st = AIO_STATE[row.dataset.state];
  row.appendChild(aioEl("span", "aio-n", String(index + 1)));

  const body = aioEl("div", "aio-body");
  const top = aioEl("div", "aio-top");
  top.appendChild(aioEl("b", "aio-name", c.label));
  const badge = aioEl("span", "flow-badge", st.text);
  if (st.badge) badge.dataset.state = st.badge;
  top.appendChild(badge);
  body.appendChild(top);
  if (c.note) body.appendChild(aioEl("p", "aio-line", c.note));
  if (c.error) body.appendChild(aioEl("p", "aio-line aio-err", "Lỗi gần nhất: " + c.error));
  const thu = aioThu[c.id];
  if (thu) body.appendChild(aioEl("p", "aio-line " + (thu.ok ? "aio-ok" : "aio-err"), thu.text));
  row.appendChild(body);

  const side = aioEl("div", "aio-side");
  const testUrl = aioTestUrl(c);
  if (testUrl) {
    const b = aioEl("button", "btn small secondary aio-test");
    b.type = "button";
    b.append(iconEl("ui-zap"), aioEl("span", "btn-t", "Dịch thử"));
    b.title = `Dịch thử một câu bằng ${c.ten || c.label} (gửi một tin thật)`;
    b.addEventListener("click", () => aioTest(c, b, testUrl));
    side.appendChild(b);
  }
  if (c.switch && aioSwitchUrl(c.id)) {
    const label = aioEl("label", "check ai-sw");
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
  row.appendChild(side);
  return row;
}

// Dải tóm tắt thứ tự: "ChatGPT → DeepSeek → Meta AI → ..." (trình đang dùng tô nổi, dự phòng rõ, tắt gạch mờ)
function aioFlow(chain) {
  const wrap = $("aio-flow");
  if (!wrap) return;
  wrap.textContent = "";
  chain.forEach((c, i) => {
    if (i) wrap.appendChild(aioEl("span", "aio-arrow", "→"));
    const chip = aioEl("span", "aio-chip", c.ten || c.label);
    chip.dataset.state = aioTrangThai(c);
    chip.title = AIO_STATE[chip.dataset.state].text;
    wrap.appendChild(chip);
  });
}

// Dựng lại từ dữ liệu /api/translate/status (aiRefreshWarning gọi hàm này sau mỗi thay đổi)
function aioRender(d) {
  if (!d || !Array.isArray(d.chain)) return;
  const cur = d.chain.find((c) => c.id === d.current);
  const dung = d.chain.filter((c) => c.state !== "off").length;
  $("aio-current").textContent = cur ? `${dung}/${d.chain.length} AI dùng được · đang dùng ${cur.ten || cur.label}` : "Chưa có AI dịch nào dùng được";
  aioFlow(d.chain);
  const list = $("aio-list");
  list.textContent = "";
  d.chain.forEach((c, i) => list.appendChild(aioRow(c, i)));
}

async function aioToggle(id, box) {
  box.disabled = true;
  $("aio-note").textContent = "";
  try {
    await aiRequest("PUT", aioSwitchUrl(id), { enabled: box.checked });
    if (typeof aicLoad === "function") aicLoad();    // khối ChatGPT bên dưới có công tắc riêng
    if (typeof aiwLoad === "function") aiwLoad();    // khối DeepSeek bên dưới có công tắc riêng
    if (typeof aikReload === "function") aikReload();   // dòng tóm tắt của danh sách key
  } catch (e) {
    box.checked = !box.checked;
    $("aio-note").textContent = e.message;
  } finally {
    aiRefreshWarning();   // dựng lại cả chuỗi từ server
  }
}

async function aioTest(c, b, url) {
  b.disabled = true;
  setBtnText(b, "Đang dịch thử...");
  try {
    const d = await aiRequest("POST", url);
    aioThu[c.id] = { ok: true, text: `✓ Dịch thử: "${d.sample || ""}" (${((d.ms || 0) / 1000).toFixed(1)} giây)` };
  } catch (e) {
    aioThu[c.id] = { ok: false, text: "✗ Dịch thử lỗi: " + e.message };
  } finally {
    aiRefreshWarning();   // dựng lại cả chuỗi: kết quả dịch thử và lỗi gần nhất của trình này
  }
}

aiRefreshWarning();
