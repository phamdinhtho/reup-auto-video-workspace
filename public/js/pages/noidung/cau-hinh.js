/* Các tab cấu hình: Page, Prompt, Kết nối (Claude, AI tạo ảnh, lịch) và Nhật ký chạy. */

// ---------------------------------------------------------------- Page

function ndRenderPages() {
  const box = $("nd-pages");
  box.replaceChildren();
  if (!ND.pages.length) {
    box.append(h("p", { class: "hint" }, "Chưa có Page nào. Bấm Thêm Page."));
    return;
  }
  for (const p of ND.pages) {
    const st = p.theo_trang_thai || {};
    // opts.xacNhan: hỏi trước khi BẬT (việc nguy hiểm); opts.khoa: lý do đang khoá công tắc (hiện ở tooltip)
    const toggle = (field, label, opts = {}) => h("label", { class: "check nd-tg" + (opts.nguyHiem ? " nd-tg-danger" : ""), title: opts.khoa || "" },
      h("input", { type: "checkbox", checked: p[field] ? "" : null, disabled: opts.khoa ? "" : null, autocomplete: "off",
        onchange: (e) => ndBusy(e.target, async () => {
          const bat = e.target.checked;
          try {
            if (bat && opts.xacNhan && !(await confirmDialog(opts.xacNhan, { title: label, ok: "Bật", danger: !!opts.nguyHiem }))) return;
            await ndApi("PUT", "/trang/" + p.id, { [field]: bat });
          } finally {
            await ndLoadPages();                                  // lỗi hoặc bỏ qua thì trả công tắc về đúng trạng thái trên máy chủ
            await ndLoadOverview();
          }
        }) }), label);
    box.append(h("article", { class: "nd-page-card", dataset: { archived: p.luu_tru ? "1" : "0" } },
      h("div", { class: "nd-pc-head" },
        h("h3", {}, p.ten),
        h("span", { class: "flow-badge", dataset: { state: "none" } }, ND_PLATFORM[p.nen_tang] || p.nen_tang),
        p.kieu_bai === "ngan_hai" ? h("span", { class: "flow-badge", dataset: { state: "running" }, title: "Bài ngắn, ảnh có nhân vật và phụ đề" }, "Ngắn hài hước") : null,
        p.dich_dang_id ? h("span", { class: "flow-badge", dataset: { state: "none" }, title: "Page này lấy từ trang Nơi đăng" }, "Từ Nơi đăng") : null,
        p.luu_tru ? h("span", { class: "flow-badge", dataset: { state: "paused" } }, "Đã lưu trữ") : null),
      ndProposalLine(p),
      h("p", { class: "nd-pc-topic" }, p.chu_de || "(chưa có chủ đề)"),
      h("div", { class: "nd-pc-stats" },
        h("span", {}, h("b", {}, String(p.tong)), " bài"),
        h("span", {}, h("b", {}, String((st.da_viet || 0) + (st.da_duyet || 0) + (st.da_dang || 0))), " đã viết"),
        h("span", {}, h("b", {}, String(p.anh)), " có ảnh"),
        h("span", {}, h("b", {}, String(st.da_dang || 0)), " đã đăng"),
        p.ngay_cuoi_ke_hoach ? h("span", {}, "Kế hoạch tới ", h("b", {}, p.ngay_cuoi_ke_hoach)) : null),
      h("div", { class: "nd-pc-toggles" },
        toggle("tu_dong_ke_hoach", "Tự lập kế hoạch"), toggle("tu_dong_viet", "Tự viết bài"), toggle("tao_anh", "Tự tạo ảnh")),
      ndChatLine(p),
      p.dich_dang_id ? h("div", { class: "nd-pc-post" },
        h("div", { class: "nd-pc-post-h" }, "Đăng lên Facebook", h("span", { class: "hint" }, p.chay_thu_luc ? ` · đã chạy thử lúc ${ndFmtTime(p.chay_thu_luc)}` : " · chưa chạy thử")),
        h("div", { class: "nd-pc-toggles" },
          toggle("tu_dang", "Tự đăng bài đã duyệt đúng giờ", {
            khoa: p.chay_thu_luc || p.tu_dang ? "" : "Cần chạy thử đăng ít nhất một bài của Page này trước (nút Chạy thử đăng ở khung bài).",
            xacNhan: `Bật TỰ ĐĂNG cho Page "${p.ten}"?\nĐúng giờ dự kiến, AutoReup sẽ ĐĂNG CÔNG KHAI các bài ĐÃ DUYỆT lên Page này (trễ không quá 6 giờ, mỗi lần một bài). Không thu hồi được.\nBài chưa duyệt sẽ không được đăng.` }),
          toggle("tu_dang_khong_duyet", "Cả bài CHƯA duyệt", {
            nguyHiem: true,
            khoa: p.tu_dang ? "" : "Chỉ bật được khi Tự đăng đang bật.",
            xacNhan: `Bật đăng cả bài CHƯA DUYỆT cho Page "${p.ten}"?\nAI viết có thể sai số liệu hoặc giọng văn; bài sẽ lên công khai đúng giờ MÀ KHÔNG AI ĐỌC LẠI.\nChỉ nên bật khi bạn tin tưởng chất lượng bài của Page này.` })),
        // Lý do khoá hiện thẳng trên thẻ (công tắc bị khoá không nhận chuột nên tooltip khó thấy)
        !p.chay_thu_luc && !p.tu_dang ? h("p", { class: "hint nd-pc-lock" }, ndIcon("ui-info"),
          "Hai công tắc đang khoá vì Page này chưa chạy thử đăng. Cách mở: bấm Mở bài viết, mở một bài ĐÃ VIẾT và có ảnh, bấm Chạy thử đăng (chỉ điền bài rồi dừng trước nút Đăng, không đăng gì), rồi quay lại đây.")
          : !p.tu_dang ? h("p", { class: "hint nd-pc-lock" }, ndIcon("ui-info"), "\"Cả bài CHƯA duyệt\" chỉ bật được khi \"Tự đăng bài đã duyệt\" đang bật.") : null) : null,
      h("div", { class: "nd-pc-act" },
        h("button", { class: "btn small", type: "button", onclick: () => { ND.pageId = p.id; ND.planId = ""; $("nd-page").value = p.id; ndSwitchTab("bai"); ndLoadPlans().then(ndLoadPosts); } }, "Mở bài viết"),
        ndProposalButtons(p),
        h("button", { class: "btn small secondary", type: "button", onclick: () => ndEditPage(p) }, ndIcon("ui-edit"), "Sửa"),
        h("button", { class: "btn small secondary", type: "button",
          onclick: (e) => ndBusy(e.currentTarget, async () => { await ndApi("PUT", "/trang/" + p.id, { luu_tru: !p.luu_tru }); await ndReloadAll(); }) }, p.luu_tru ? "Bỏ lưu trữ" : "Lưu trữ"),
        h("button", { class: "btn small secondary", type: "button", onclick: () => ndDeletePage(p) }, ndIcon("ui-trash"), "Xoá"))));
  }
}

const ND_TEN_AI_CHAT = { claude: "Claude", chatgpt: "ChatGPT", gemini: "Gemini" };

/** Nhóm cuộc trò chuyện RIÊNG của Page với từng AI: link mở lại, số lượt đã dùng, nút bỏ để lượt sau mở cuộc mới. */
function ndChatLine(p) {
  if (!p.phien_rieng) return h("div", { class: "nd-pc-chat hint" }, ndIcon("ui-info"), "Đang tắt cuộc trò chuyện riêng: mỗi lần gọi AI sẽ mở một cuộc mới.");
  const ds = p.phien_chat || [];
  if (!ds.length) return h("div", { class: "nd-pc-chat hint" }, ndIcon("ui-info"), "Cuộc trò chuyện riêng: chưa có, sẽ tạo ở lần gọi AI đầu tiên rồi dùng lại cho các lần sau.");
  return h("div", { class: "nd-pc-chat" }, ndIcon("ui-info"), h("span", { class: "hint" }, "Cuộc trò chuyện riêng:"),
    ...ds.map((x) => (x.url.startsWith("https://")
      ? h("a", { class: "nd-chat-link", href: x.url, target: "_blank", rel: "noopener", title: `Mở cuộc trò chuyện ${ND_TEN_AI_CHAT[x.ai] || x.ai} (dùng lần cuối ${ndFmtTime(x.dung_luc)})` }, `${ND_TEN_AI_CHAT[x.ai] || x.ai} · ${x.so_luot} lượt`)
      : h("span", {}, `${ND_TEN_AI_CHAT[x.ai] || x.ai} · ${x.so_luot} lượt`))),
    h("button", { class: "btn small secondary", type: "button", title: "Lần gọi AI sau sẽ mở cuộc trò chuyện mới. Cuộc cũ vẫn còn trên trang của AI.",
      onclick: (e) => ndBusy(e.currentTarget, async () => {
        if (!(await confirmDialog(`Bỏ các cuộc trò chuyện riêng của Page "${p.ten}"?\nLần gọi AI sau sẽ mở cuộc mới và AI không còn nhớ ngữ cảnh cũ. Cuộc cũ vẫn còn trên trang của AI.`, { title: "Mở cuộc trò chuyện mới", ok: "Bỏ và mở cuộc mới" }))) return;
        await ndApi("DELETE", `/trang/${p.id}/phien-chat`);
        await ndLoadPages();
        ndRenderPages();
        ndToast("Lần gọi AI sau sẽ mở cuộc trò chuyện mới");
      }) }, "Mở cuộc mới"));
}

/** Dòng trạng thái đề xuất của AI trên thẻ Page: đang chạy, lỗi, cần xem lại, hoặc chưa có chủ đề. */
function ndProposalLine(p) {
  const st = p.de_xuat_trang_thai;
  if (st === "cho" || st === "dang") return h("div", { class: "nd-pc-flag", dataset: { state: "running" } }, ndIcon("ui-refresh"), st === "cho" ? "Đang chờ AI đề xuất chủ đề..." : "AI đang đề xuất chủ đề...");
  if (st === "loi") return h("div", { class: "nd-pc-flag", dataset: { state: "error" } }, ndIcon("ui-alert"), `Đề xuất của AI lỗi: ${p.de_xuat_loi || "không rõ lý do"}`);
  if (p.de_xuat_ai) return h("div", { class: "nd-pc-flag", dataset: { state: "paused" } }, ndIcon("ui-info"), "AI đề xuất từ tên Page, chưa xem trang thật: hãy đọc lại, sửa nếu cần rồi bấm Xác nhận.");
  if (!p.chu_de) return h("div", { class: "nd-pc-flag", dataset: { state: "paused" } }, ndIcon("ui-info"), "Chưa có chủ đề: bấm Đề xuất bằng AI hoặc Sửa để nhập.");
  return null;
}

function ndProposalButtons(p) {
  const busy = p.de_xuat_trang_thai === "cho" || p.de_xuat_trang_thai === "dang";
  const out = [];
  if (p.de_xuat_ai && !busy) {
    out.push(h("button", { class: "btn small", type: "button", onclick: (e) => ndBusy(e.currentTarget, async () => { await ndApi("POST", `/trang/${p.id}/xac-nhan`); await ndLoadPages(); ndToast("Đã xác nhận"); }) }, ndIcon("ui-check"), "Xác nhận"));
  }
  if (!busy) {
    out.push(h("button", { class: "btn small secondary", type: "button",
      onclick: (e) => ndBusy(e.currentTarget, async () => {
        if (p.chu_de && !(await confirmDialog("Nhờ AI đề xuất lại?\nChủ đề, đối tượng và giọng văn hiện tại của Page sẽ bị ghi đè.", { title: "Đề xuất lại", ok: "Đề xuất lại" }))) return;
        await ndApi("POST", `/trang/${p.id}/de-xuat`);
        ndToast("Đã xếp hàng nhờ AI đề xuất");
        await Promise.all([ndLoadOverview(), ndLoadPages()]);
      }) }, ndIcon("ui-wand"), p.chu_de ? "Đề xuất lại" : "Đề xuất bằng AI"));
  }
  return out;
}

async function ndDeletePage(p) {
  if (!(await confirmDialog(`Xoá Page "${p.ten}"?\nToàn bộ kế hoạch, bài viết, phiên bản và ảnh của Page này sẽ bị xoá và không khôi phục được.\nMuốn giữ lại thì chọn Lưu trữ.`, { title: "Xoá Page", ok: "Xoá hẳn", danger: true }))) return;
  await ndBusy(null, async () => {
    await ndApi("DELETE", "/trang/" + p.id);
    if (ND.pageId === p.id) { ND.pageId = ""; ND.planId = ""; }
    await ndReloadAll();
    await ndLoadOverview();
    ndToast("Đã xoá Page");
  });
}

let ndEditingId = null;
let ndEditingPage = null;
function ndEditPage(p) {
  ndEditingId = p ? p.id : null;
  $("ndg-title").textContent = p ? `Sửa Page: ${p.ten}` : "Thêm Page";
  $("ndg-ten").value = p ? p.ten : "";
  $("ndg-chu-de").value = p ? p.chu_de : "";
  $("ndg-doi-tuong").value = p ? p.doi_tuong : "";
  $("ndg-giong-van").value = p ? p.giong_van : "";
  $("ndg-nen-tang").value = p ? p.nen_tang : "facebook";
  $("ndg-so-ngay").value = p ? p.so_ngay : 3;
  $("ndg-so-bai").value = p ? p.so_bai_ngay : 6;
  $("ndg-khung-gio").value = p ? p.khung_gio : "";
  $("ndg-tu-dong-kh").checked = !!(p && p.tu_dong_ke_hoach);
  $("ndg-gio-lap").value = p ? p.gio_lap_ke_hoach : "05:00";
  $("ndg-tu-dong-viet").checked = !!(p && p.tu_dong_viet);
  $("ndg-viet-truoc").value = p ? p.viet_truoc_phut : 90;
  $("ndg-tao-anh").checked = p ? !!p.tao_anh : true;
  $("ndg-phien-rieng").checked = p ? !!p.phien_rieng : true;
  $("ndg-ghi-chu").value = p ? p.ghi_chu : "";
  $("ndg-kieu-bai").value = p ? p.kieu_bai : "dai";
  $("ndg-nhan-vat").value = p ? p.nhan_vat : "";
  $("ndg-phu-de-do").value = p ? p.phu_de_do : "ai";
  $("ndg-phong-cach").value = p ? p.phong_cach : "";
  ndEditingPage = p;
  ndAnhMauHienThi();
  ndNganHienThi();
  ndShowError($("ndg-error"), "");
  $("nd-trang").showModal();
}

/** Ảnh mẫu nhân vật của Page đang sửa: xem trước, nút chọn / xoá. Page mới chưa có mã nên chưa tải ảnh lên được. */
function ndAnhMauHienThi() {
  const p = ndEditingPage;
  const prev = $("ndg-am-prev");
  prev.replaceChildren();
  $("ndg-am-chon").disabled = !p;
  $("ndg-am-xoa").hidden = !(p && p.anh_mau);
  $("ndg-am-note").textContent = p ? "JPG, PNG hoặc WEBP, tối đa 8 MB. Tải lên là lưu ngay." : "Hãy lưu Page trước, rồi bấm Sửa để thêm ảnh mẫu.";
  if (p && p.anh_mau) prev.append(h("img", { alt: "Ảnh mẫu nhân vật", src: `/api/noi-dung/trang/${p.id}/anh-mau?v=${encodeURIComponent(p.anh_mau)}` }));
  else prev.append(h("span", { class: "hint" }, "Chưa có ảnh"));
}
$("ndg-am-chon").addEventListener("click", () => $("ndg-am-file").click());
$("ndg-am-file").addEventListener("change", (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f || !ndEditingPage) return;
  ndBusy($("ndg-am-chon"), async () => {
    ndShowError($("ndg-error"), "");
    const res = await fetch(`/api/noi-dung/trang/${ndEditingPage.id}/anh-mau`, { method: "POST", body: f });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) { ndShowError($("ndg-error"), typeof d.detail === "string" ? d.detail : "Không tải được ảnh mẫu."); return; }
    ndEditingPage = d;
    ndAnhMauHienThi();
    ndToast("Đã lưu ảnh mẫu");
    ndLoadPages().then(ndRenderPages);
  });
});
$("ndg-am-xoa").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  if (!ndEditingPage) return;
  ndEditingPage = await ndApi("DELETE", `/trang/${ndEditingPage.id}/anh-mau`);
  ndAnhMauHienThi();
  ndToast("Đã xoá ảnh mẫu");
  ndLoadPages().then(ndRenderPages);
}));

/** Ô nhân vật, phong cách, ảnh mẫu và chế độ vẽ phụ đề chỉ hiện khi chọn kiểu Ngắn hài hước. */
function ndNganHienThi() { $("ndg-ngan").hidden = $("ndg-kieu-bai").value !== "ngan_hai"; }
$("ndg-kieu-bai").addEventListener("change", ndNganHienThi);
$("nd-add-page").addEventListener("click", () => ndEditPage(null));
$("ndg-close").addEventListener("click", () => $("nd-trang").close());
$("ndg-cancel").addEventListener("click", () => $("nd-trang").close());
$("nd-show-archived").addEventListener("change", () => ndLoadPages().then(ndRenderPages));
$("ndg-form").addEventListener("submit", (e) => {
  e.preventDefault();
  ndBusy($("ndg-save"), async () => {
    const body = {
      ten: $("ndg-ten").value, chu_de: $("ndg-chu-de").value, doi_tuong: $("ndg-doi-tuong").value, giong_van: $("ndg-giong-van").value,
      nen_tang: $("ndg-nen-tang").value, so_ngay: Number($("ndg-so-ngay").value) || 3, so_bai_ngay: Number($("ndg-so-bai").value) || 6,
      khung_gio: $("ndg-khung-gio").value.trim() || null, tu_dong_ke_hoach: $("ndg-tu-dong-kh").checked, gio_lap_ke_hoach: $("ndg-gio-lap").value || "05:00",
      tu_dong_viet: $("ndg-tu-dong-viet").checked, viet_truoc_phut: Number($("ndg-viet-truoc").value) || 0, tao_anh: $("ndg-tao-anh").checked, phien_rieng: $("ndg-phien-rieng").checked, ghi_chu: $("ndg-ghi-chu").value,
      kieu_bai: $("ndg-kieu-bai").value, nhan_vat: $("ndg-nhan-vat").value, phu_de_do: $("ndg-phu-de-do").value, phong_cach: $("ndg-phong-cach").value,
    };
    if (body.khung_gio === null) delete body.khung_gio;
    try {
      const saved = ndEditingId ? await ndApi("PUT", "/trang/" + ndEditingId, body) : await ndApi("POST", "/trang", body);
      if (!ndEditingId) { ND.pageId = saved.id; ND.planId = ""; }
    } catch (err) {
      ndShowError($("ndg-error"), err.message);
      return;
    }
    $("nd-trang").close();
    await ndReloadAll();
    await ndLoadOverview();
    ndToast(ndEditingId ? "Đã lưu Page" : "Đã thêm Page");
  });
});

// ---------------------------------------------------------------- Nhập Page Facebook từ Nơi đăng

let ndFbData = null;

async function ndOpenFbDialog() {
  ndShowError($("ndf-error"), "");
  $("ndf-result").textContent = "";
  await ndBusy(null, async () => {
    ndFbData = await ndApi("GET", "/nguon-facebook");
    ndRenderFbList();
    $("nd-fb").showModal();
  });
}

function ndRenderFbList() {
  const d = ndFbData;
  const list = $("ndf-list");
  list.replaceChildren();
  const warn = $("ndf-warn");
  warn.textContent = d.chu_thich || "";
  if (!d.muc.length) {
    list.append(h("p", { class: "hint" }, "Chưa có Page Facebook nào ở trang Nơi đăng. Thêm Page ở trang Nơi đăng (loại Page, không phải tài khoản cá nhân)."));
  }
  for (const m of d.muc) {
    const linked = !!m.trang_id;
    list.append(h("div", { class: "nd-fb-row", dataset: { linked: linked ? "1" : "0" } },
      h("input", { type: "checkbox", class: "nd-fb-pick", dataset: { id: m.id }, "aria-label": `Chọn ${m.ten}`, checked: !linked && d.dang_nhap ? "" : null, disabled: linked || !d.dang_nhap ? "" : null, autocomplete: "off" }),
      m.co_logo ? h("img", { class: "nd-fb-logo", src: `/api/dang/anh/${m.id}`, alt: "", loading: "lazy" }) : h("span", { class: "nd-fb-logo nd-fb-nologo" }, ndIcon("ui-bookmark")),
      h("div", { class: "nd-fb-name" }, h("b", {}, m.ten), linked ? h("span", { class: "flow-badge", dataset: { state: "done" } }, "Đã có trong Nội dung") : null),
      linked ? null : h("input", { type: "text", class: "text-input nd-fb-hint", maxlength: "500", placeholder: "Gợi ý cho AI (tuỳ chọn)", "aria-label": `Gợi ý cho AI về ${m.ten}`, dataset: { id: m.id }, autocomplete: "off" })));
  }
  ndFbUpdateRun();
}

/** Nút Nhập: bật khi Facebook đã đăng nhập và có Page được chọn; nhãn ghi số Page. */
function ndFbUpdateRun() {
  const n = ndFbChosen().length;
  $("ndf-run").disabled = !(ndFbData && ndFbData.dang_nhap) || !n;
  $("ndf-run").querySelector("span").textContent = n ? `Nhập ${n} Page` : "Nhập";
}

const ndFbChosen = () => [...document.querySelectorAll(".nd-fb-pick:checked:not(:disabled)")].map((c) => c.dataset.id);

$("nd-import-fb").addEventListener("click", ndOpenFbDialog);
$("nd-fb-open").addEventListener("click", ndOpenFbDialog);
$("ndf-close").addEventListener("click", () => $("nd-fb").close());
$("ndf-cancel").addEventListener("click", () => $("nd-fb").close());
$("ndf-list").addEventListener("change", ndFbUpdateRun);
$("ndf-all").addEventListener("click", () => { for (const c of document.querySelectorAll(".nd-fb-pick:not(:disabled)")) c.checked = true; ndFbUpdateRun(); });
$("ndf-none").addEventListener("click", () => { for (const c of document.querySelectorAll(".nd-fb-pick")) c.checked = false; ndFbUpdateRun(); });
$("ndf-run").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  ndShowError($("ndf-error"), "");
  const hints = Object.fromEntries([...document.querySelectorAll(".nd-fb-hint")].map((i) => [i.dataset.id, i.value]));
  const muc = ndFbChosen().map((id) => ({ id, goi_y: hints[id] || "" }));
  let r;
  try {
    r = await ndApi("POST", "/nhap-facebook", { muc, de_xuat_ai: $("ndf-ai").checked });
  } catch (err) {
    ndShowError($("ndf-error"), err.message);
    return;
  }
  const parts = [`Đã nhập ${r.da_tao.length} Page.`];
  if (r.de_xuat) parts.push(`Đã xếp hàng nhờ AI đề xuất chủ đề cho ${r.de_xuat} Page (mỗi Page khoảng 1 phút).`);
  if (r.de_xuat_ghi_chu) parts.push(r.de_xuat_ghi_chu);
  if (r.bo_qua.length) parts.push(`Bỏ qua ${r.bo_qua.length} Page: ${r.bo_qua[0].loi}`);
  $("ndf-result").textContent = parts.join(" ");
  if (r.da_tao.length) { ND.pageId = r.da_tao[0].id; ND.planId = ""; }
  await ndReloadAll();
  await ndLoadOverview();
  ndFbData = await ndApi("GET", "/nguon-facebook");
  ndRenderFbList();
  if (ND.tab === "trang") ndRenderPages();
}));

// ---------------------------------------------------------------- Prompt

let ndPromptKind = "ke_hoach";
let ndPromptData = null;

/** Mã Page đang chọn để sửa bản riêng ("" = mẫu chung). Prompt đề xuất Page luôn là mẫu chung. */
const ndPromptTrang = () => (ndPromptKind === "de_xuat_trang" ? "" : $("nd-prompt-trang").value);
const ndPromptQuery = () => (ndPromptTrang() ? "?trang=" + encodeURIComponent(ndPromptTrang()) : "");

/** Danh sách Page trong ô chọn, giữ nguyên lựa chọn hiện tại (Page bị xoá thì quay về mẫu chung). */
function ndPromptPages() {
  const sel = $("nd-prompt-trang");
  const cur = sel.value;
  sel.replaceChildren(h("option", { value: "" }, "Mọi Page (mẫu chung)"),
    ...ND.pages.map((p) => h("option", { value: p.id }, p.ten + (p.kieu_bai === "ngan_hai" ? " (ngắn hài hước)" : ""))));
  sel.value = ND.pages.some((p) => p.id === cur) ? cur : "";
}

/** Đánh dấu • ở loại prompt mà Page đang chọn đã có bản riêng. */
async function ndPromptDanhDau() {
  let co = [];
  if ($("nd-prompt-trang").value) {
    try { co = (await ndApi("GET", `/trang/${$("nd-prompt-trang").value}/prompt-rieng`)).loai; } catch { co = []; }
  }
  for (const r of document.querySelectorAll('input[name="nd-pl"]')) r.closest("label").classList.toggle("has-own", co.includes(r.value));
}

async function ndLoadPrompt() {
  ndPromptPages();
  await ndBusy(null, async () => {
    const rieng = !!ndPromptTrang();
    $("nd-prompt-trang").disabled = ndPromptKind === "de_xuat_trang";
    ndPromptData = await ndApi("GET", "/prompt/" + ndPromptKind + ndPromptQuery());
    const d = ndPromptData;
    $("nd-prompt-text").value = d.noi_dung;
    $("nd-prompt-fmt").textContent = d.dinh_dang;
    const m = $("nd-prompt-meta");
    if (rieng) {
      m.dataset.state = d.tuy_chinh ? "run" : "done";
      m.textContent = d.tuy_chinh ? `Page này đang dùng bản RIÊNG của nó (lần ${d.phien_ban}, ${ndFmtTime(d.sua_luc)}).`
        : `Page này chưa có bản riêng: đang dùng ${d.chung_tuy_chinh ? "mẫu chung bạn đã sửa" : "prompt mặc định"}. Bấm Lưu để tạo bản riêng cho Page.`;
    } else {
      m.dataset.state = d.tuy_chinh ? "run" : "done";
      m.textContent = d.tuy_chinh ? `Đang dùng bản bạn đã sửa (lần ${d.phien_ban}, ${ndFmtTime(d.sua_luc)}).` : "Đang dùng prompt mặc định.";
      if (ndPromptKind === "de_xuat_trang" && $("nd-prompt-trang").value) m.textContent += " Prompt đề xuất Page luôn là mẫu chung.";
    }
    $("nd-prompt-save").lastChild.textContent = rieng ? "Lưu bản riêng cho Page" : "Lưu prompt";
    $("nd-prompt-reset").textContent = rieng ? "Bỏ bản riêng (dùng mẫu chung)" : "Đặt lại mặc định";
    $("nd-prompt-reset").disabled = !d.tuy_chinh;
    $("nd-vars").replaceChildren(...Object.entries(d.bien).map(([k, mo]) =>
      h("button", { type: "button", class: "nd-var", title: mo, onclick: () => ndInsertVar(k) }, "{{" + k + "}}")));
    $("nd-prompt-note").textContent = "";
  });
  ndPromptDanhDau();
}

function ndInsertVar(name) {
  const ta = $("nd-prompt-text");
  const s = ta.selectionStart ?? ta.value.length, e = ta.selectionEnd ?? s;
  ta.setRangeText("{{" + name + "}}", s, e, "end");
  ta.focus();
}

for (const r of document.querySelectorAll('input[name="nd-pl"]')) {
  r.addEventListener("change", () => { ndPromptKind = r.value; ndLoadPrompt(); });
}
$("nd-prompt-trang").addEventListener("change", ndLoadPrompt);
$("nd-prompt-save").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  try {
    ndPromptData = await ndApi("PUT", "/prompt/" + ndPromptKind + ndPromptQuery(), { noi_dung: $("nd-prompt-text").value });
    ndToast(ndPromptTrang() ? "Đã lưu bản riêng cho Page" : "Đã lưu prompt");
    ndLoadPrompt();
  } catch (err) {
    $("nd-prompt-note").textContent = err.message;
  }
}));
$("nd-prompt-reset").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  const rieng = !!ndPromptTrang();
  const ok = await confirmDialog(rieng ? "Bỏ bản riêng của Page này?\nPage sẽ quay về dùng mẫu chung. Bản riêng sẽ mất."
    : "Đặt lại prompt này về bản mặc định?\nBản bạn đã sửa sẽ mất.", { title: rieng ? "Bỏ bản riêng" : "Đặt lại prompt", ok: rieng ? "Bỏ bản riêng" : "Đặt lại" });
  if (!ok) return;
  await ndApi("DELETE", "/prompt/" + ndPromptKind + ndPromptQuery());
  ndToast(rieng ? "Đã bỏ bản riêng" : "Đã đặt lại");
  ndLoadPrompt();
}));

// ---------------------------------------------------------------- Kết nối và lịch

function ndRenderConnect() {
  const o = ND.overview;
  if (!o || $("ndp-ketnoi").hidden) return;
  const c = o.claude, login = c.login;
  const waiting = login.state === "waiting", logged = !!c.logged_in_at;
  const st = $("nd-cl-status");
  let text;
  if (!c.browser) text = "Không tìm thấy Edge hoặc Chrome trên máy nên chưa dùng được.";
  else if (waiting) text = login.message;
  else if (c.xac_minh) text = "Cloudflare đang đòi xác minh \"bạn là con người\": bấm Đăng nhập lại, tick ô xác minh trong cửa sổ vừa mở rồi đóng cửa sổ.";
  else if (c.nghi_giay > 0) text = `Claude báo hết lượt nhắn: nghỉ ${ndFmtDur(c.nghi_giay)} rồi tự thử lại.`;
  else if (c.enabled) text = "Đang dùng Claude để lập kế hoạch và viết bài.";
  else if (logged) text = `Đã đăng nhập lúc ${ndFmtTime(c.logged_in_at)}. Bấm Kiểm tra rồi Dùng để viết nội dung.`;
  else text = "Chưa đăng nhập Claude.";
  st.textContent = text;
  st.dataset.state = !c.browser ? "error" : waiting ? "run" : c.xac_minh || c.nghi_giay > 0 ? "error" : c.enabled ? "done" : "off";
  $("nd-cl-login").disabled = waiting || !c.browser;
  $("nd-cl-login").textContent = logged ? "Đăng nhập lại" : "Đăng nhập";
  $("nd-cl-cancel").hidden = !waiting;
  $("nd-cl-check").disabled = waiting || !logged;
  const tg = $("nd-cl-toggle");
  tg.disabled = waiting || !logged;
  tg.textContent = c.enabled ? "Ngừng dùng" : "Dùng để viết nội dung";
  tg.classList.toggle("secondary", c.enabled);
  const note = $("nd-cl-note");
  if (login.state === "failed" && login.message) note.textContent = login.message;
  else if (c.last && c.last.ok === false && c.last.message) note.textContent = "Lần dùng gần nhất lỗi: " + c.last.message;
  else if (!waiting && !note.dataset.keep) note.textContent = "";

  ndRenderChatGPT(o.chatgpt, o.claude);

  const img = $("nd-img-status");
  const n = o.anh.nguon;
  img.dataset.state = n.length ? "done" : "error";
  img.textContent = n.length
    ? "Thứ tự thử: " + n.map((x, i) => `${i + 1}. ${x === "gemini" ? "Gemini (chính)" : "Meta AI (phụ)"}`).join("; ") + "."
    : "Chưa có AI nào tạo được ảnh: đăng nhập và bật Gemini, hoặc đăng nhập Meta AI, ở trang AI dịch.";

  const f = o.facebook, fs = $("nd-fb-status");
  const auto = $("nd-fb-auto");
  auto.checked = !!o.lich.tu_nhap_facebook;
  fs.dataset.state = !f ? "error" : !f.dang_nhap ? "off" : f.chua_nhap ? "run" : "done";
  fs.textContent = !f ? "Không đọc được danh sách Nơi đăng." : !f.dang_nhap ? "Facebook chưa đăng nhập ở trang Nơi đăng nên chưa nhập được."
    : f.tong ? `Facebook đã đăng nhập: ${f.tong} Page ở Nơi đăng, ${f.chua_nhap} chưa nhập vào Nội dung.` : "Facebook đã đăng nhập nhưng chưa lưu Page nào ở Nơi đăng.";

  const l = o.lich, ss = $("nd-sched-status");
  ss.dataset.state = l.tam_dung ? "error" : (l.trang_tu_dong_ke_hoach + l.trang_tu_dong_viet) ? "done" : "off";
  const nb = l.bai_tiep_theo;
  ss.textContent = l.tam_dung ? "Lịch đang tạm dừng: không có việc nào tự chạy (vẫn bấm tay được)."
    : `${l.trang_tu_dong_ke_hoach} Page tự lập kế hoạch, ${l.trang_tu_dong_viet} Page tự viết bài.` + (nb ? ` Bài tự viết kế tiếp: ${nb.ma} của ${nb.ten}, đăng dự kiến ${ndFmtTime(nb.gio_du_kien)}.` : "");
  const pb = $("nd-sched-pause");
  pb.textContent = l.tam_dung ? "Tiếp tục lịch" : "Tạm dừng lịch";
  pb.classList.toggle("secondary", !l.tam_dung);
  if (waiting) setTimeout(ndLoadOverview, 2000);
}

function ndRenderChatGPT(g, c) {
  if (!g) return;
  const waiting = g.login.state === "waiting", logged = !!g.logged_in_at;
  const st = $("nd-gp-status");
  let text;
  if (!g.browser) text = "Không tìm thấy Edge hoặc Chrome trên máy nên chưa dùng được.";
  else if (waiting) text = g.login.message;
  else if (g.xac_minh) text = "Cloudflare đang đòi xác minh \"bạn là con người\": bấm Đăng nhập lại, tick ô xác minh trong cửa sổ vừa mở rồi đóng cửa sổ.";
  else if (g.nghi_giay > 0) text = `ChatGPT báo hết lượt nhắn: nghỉ ${ndFmtDur(g.nghi_giay)}.`;
  else if (g.enabled) text = c.nghi_giay > 0 || !c.enabled ? "Đang viết thay Claude." : "Đã bật dự phòng: sẽ dùng khi Claude hết lượt.";
  else if (logged) text = `Đã đăng nhập lúc ${ndFmtTime(g.logged_in_at)}. Bấm Kiểm tra rồi Dùng làm dự phòng.`;
  else text = "Chưa đăng nhập ChatGPT.";
  st.textContent = text;
  st.dataset.state = !g.browser ? "error" : waiting ? "run" : g.xac_minh || g.nghi_giay > 0 ? "error" : g.enabled ? "done" : "off";
  $("nd-gp-login").disabled = waiting || !g.browser;
  $("nd-gp-login").textContent = logged ? "Đăng nhập lại" : "Đăng nhập";
  $("nd-gp-cancel").hidden = !waiting;
  $("nd-gp-check").disabled = waiting || !logged;
  const tg = $("nd-gp-toggle");
  tg.disabled = waiting || !logged;
  tg.textContent = g.enabled ? "Ngừng dùng" : "Dùng làm dự phòng";
  tg.classList.toggle("secondary", g.enabled);
  const note = $("nd-gp-note");
  if (g.login.state === "failed" && g.login.message) note.textContent = g.login.message;
  else if (g.last && g.last.ok === false && g.last.message) note.textContent = "Lần dùng gần nhất lỗi: " + g.last.message;
  else if (!waiting && !note.dataset.keep) note.textContent = "";
}

async function ndGptAct(btn, method, url, body) {
  await ndBusy(btn, async () => {
    await ndApi(method, url, body);
    await ndLoadOverview();
  });
}
$("nd-gp-login").addEventListener("click", (e) => ndGptAct(e.currentTarget, "POST", "/chatgpt/login"));
$("nd-gp-cancel").addEventListener("click", (e) => ndGptAct(e.currentTarget, "POST", "/chatgpt/login/cancel"));
$("nd-gp-toggle").addEventListener("click", (e) => ndGptAct(e.currentTarget, "PUT", "/chatgpt", { enabled: !(ND.overview && ND.overview.chatgpt.enabled) }));
$("nd-gp-check").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  const note = $("nd-gp-note");
  note.dataset.keep = "1";
  note.textContent = "Đang kiểm tra: mở cửa sổ ẩn và vào chatgpt.com, có thể mất vài chục giây...";
  try {
    const r = await ndApi("POST", "/chatgpt/check");
    note.textContent = `✓ Đã đăng nhập và thấy ô chat của ChatGPT (${r.ms} ms).`;
  } catch (err) {
    note.textContent = "✗ " + err.message;
  }
  await ndLoadOverview();
}));

async function ndClaudeAct(btn, method, url, body) {
  await ndBusy(btn, async () => {
    await ndApi(method, url, body);
    await ndLoadOverview();
  });
}
$("nd-cl-login").addEventListener("click", (e) => ndClaudeAct(e.currentTarget, "POST", "/claude/login"));
$("nd-cl-cancel").addEventListener("click", (e) => ndClaudeAct(e.currentTarget, "POST", "/claude/login/cancel"));
$("nd-cl-toggle").addEventListener("click", (e) => ndClaudeAct(e.currentTarget, "PUT", "/claude", { enabled: !(ND.overview && ND.overview.claude.enabled) }));
$("nd-cl-check").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  const note = $("nd-cl-note");
  note.dataset.keep = "1";                       // giữ kết quả kiểm tra, không để lần làm mới của tab xoá mất
  note.textContent = "Đang kiểm tra: mở cửa sổ ẩn và vào claude.ai, có thể mất vài chục giây...";
  try {
    const r = await ndApi("POST", "/claude/check");
    note.textContent = `✓ Thấy ô chat của Claude (${r.ms} ms).`;
  } catch (err) {
    note.textContent = "✗ " + err.message;
  }
  await ndLoadOverview();
}));
$("nd-fb-auto").addEventListener("change", (e) => ndBusy(e.target, async () => {
  await ndApi("PUT", "/cai-dat", { tu_nhap_facebook: e.target.checked });
  ndToast(e.target.checked ? "Đã bật tự nhập Page Facebook mới" : "Đã tắt tự nhập Page Facebook");
  await ndLoadOverview();
}));
$("nd-sched-pause").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  await ndApi("PUT", "/cai-dat", { tam_dung: !(ND.overview && ND.overview.lich.tam_dung) });
  await ndLoadOverview();
}));
$("nd-sched-scan").addEventListener("click", (e) => ndBusy(e.currentTarget, async () => {
  const r = await ndApi("POST", "/lich/quet");
  $("nd-sched-note").textContent = `Quét xong: xếp ${r.ke_hoach} kế hoạch, ${r.viet_bai} bài viết, ${r.anh} ảnh.`;
  await Promise.all([ndLoadOverview(), ndLoadPosts()]);
}));

// ---------------------------------------------------------------- Nhật ký

const ND_RUN_TYPE = { dang_bai: "Đăng bài", de_xuat_trang: "Đề xuất Page", ke_hoach: "Lập kế hoạch", viet_bai: "Viết bài", anh_bai: "Tạo ảnh" };
const ND_RUN_STATE = { cho: ["Đang chờ", "paused"], chay: ["Đang chạy", "running"], xong: ["Xong", "done"], loi: ["Lỗi", "error"], huy: ["Đã huỷ", "none"] };

function ndRenderLog() {
  const box = $("nd-log");
  const rows = (ND.overview && ND.overview.lan_chay) || [];
  box.replaceChildren();
  if (!rows.length) {
    box.append(h("p", { class: "hint" }, "Chưa có lần chạy nào."));
    return;
  }
  const table = h("table", { class: "nd-table" },
    h("thead", {}, h("tr", {}, ["Lúc", "Việc", "Page / bài", "Nguồn", "Kết quả", "Thời gian", ""].map((t) => h("th", {}, t)))),
    h("tbody", {}, rows.map((r) => h("tr", {},
      h("td", {}, ndFmtTime(r.bat_dau)),
      h("td", {}, ND_RUN_TYPE[r.loai] || r.loai),
      h("td", {}, [r.ten_trang || "", r.ma_bai ? " · " + r.ma_bai : ""].join("")),
      h("td", {}, r.nguon === "lich" ? "Lịch" : "Bấm tay"),
      h("td", { class: "nd-log-msg" }, ndBadge(ND_RUN_STATE[r.trang_thai] || [r.trang_thai, "none"]), r.thong_bao ? h("span", { class: "hint", title: r.thong_bao }, " " + r.thong_bao) : null),
      h("td", {}, r.thoi_gian_ms ? ndFmtDur(r.thoi_gian_ms / 1000) : ""),
      h("td", {}, r.trang_thai === "cho" ? h("button", { class: "btn small secondary", type: "button",
        onclick: (e) => ndBusy(e.currentTarget, async () => { await ndApi("POST", `/lan-chay/${r.id}/huy`); await Promise.all([ndLoadOverview(), ndLoadPosts()]); }) }, "Huỷ") : null)))));
  box.append(h("div", { class: "nd-table-wrap" }, table));
}
$("nd-log-refresh").addEventListener("click", () => ndLoadOverview());
