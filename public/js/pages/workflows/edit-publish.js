// Quy trình theo lịch, khung chỉnh sửa: các mục sau khi dựng xong (lưu thành phẩm vào Kho, gửi sang Studio).

// Mục 3d. Thành phẩm
function waEditProduct(ctx) {
  const { o, add } = ctx;
  const { isOrig } = ctx.mode;
  const { render } = ctx.video;
  const saveProd = waToggle("Lưu video thành phẩm vào Kho (AutoReup / Thành phẩm)", o.save_product !== false);
  const prodHint = document.createElement("div");
  prodHint.className = "hint";
  const syncProd = () => {
    prodHint.textContent = (isOrig() || render.input.checked)
      ? "Lưu bản cuối cùng (đã chỉnh sửa tự động nếu bật) thành mục mới trong Kho, nhóm AutoReup, kèm ảnh xem trước. Thành phẩm không bị quy trình nào lấy xử lý lại."
      : "Cần bật \"Dựng lại video có tiếng lồng\" ở mục Video xuất ra thì mới có video để lưu.";
  };
  render.input.addEventListener("change", syncProd);
  syncProd();
  // Ảnh bìa tiếng Việt: OCR chữ Trung trên ảnh bìa video gốc, dịch, vẽ lại; gửi kèm sang Studio (YouTube đặt làm ảnh bìa)
  const thumbVi = waToggle("Tạo ảnh bìa tiếng Việt từ ảnh bìa video gốc", !!o.thumb_vi);
  const thumbHint = document.createElement("div");
  thumbHint.className = "hint";
  thumbHint.textContent = "Đọc chữ Trung lớn trên ảnh bìa (OCR tại máy) rồi dịch và vẽ lại bằng tiếng Việt; chữ cách điệu trên nền phức tạp giữ nguyên. Gửi kèm sang Studio nếu bật Gửi sang Studio. Thêm khoảng 15 giây mỗi video.";
  const secProd = add(waSection("Thành phẩm", false, () => {
    if (!saveProd.input.checked) return "Không lưu vào Kho";
    return thumbVi.input.checked ? "Lưu vào Kho · ảnh bìa tiếng Việt" : "Lưu vào Kho";
  }));
  secProd.body.append(saveProd.el, prodHint, waGate(saveProd, thumbVi.el, thumbHint));
  thumbVi.input.addEventListener("change", () => secProd.refresh());
  return { saveProd, thumbVi, syncProd, sec: secProd };
}

// Mục 3f. Đăng bằng trình duyệt: AutoReup tự mở trình duyệt, vào kênh đã lưu (trang Lịch, mục "Nơi đăng"), upload và đăng công khai
function waEditDang(ctx) {
  const { o, add } = ctx;
  const { saveProd } = ctx.product;
  const cur = new Set((o.dang && o.dang.dich) || []);
  const on = waToggle("Tự đăng thành phẩm lên kênh đã lưu bằng trình duyệt", cur.size > 0);
  // Nhãn "nội dung do AI tạo": TikTok (công tắc Nội dung do AI tạo), YouTube (mục Sử dụng AI → Có), Facebook tài khoản cá nhân (Thêm nhãn AI);
  // Facebook Page qua Business Suite không có công tắc nên đăng không kèm nhãn. Không bật được nhãn thì không đăng (tránh đăng thiếu nhãn).
  const ai = waToggle("Khai báo video là nội dung do AI tạo (gắn nhãn của nền tảng khi đăng)", !!(o.dang && o.dang.nhan_ai));
  const aiHint = document.createElement("div");
  aiHint.className = "hint";
  aiHint.textContent = "Gắn nhãn cho TikTok (\"Nội dung do AI tạo\"), YouTube (\"Sử dụng AI\" → Có) và Facebook tài khoản cá nhân (\"Thêm nhãn AI\"). Facebook Page đăng qua Meta Business Suite không có công tắc này nên bài đăng lên Page KHÔNG kèm nhãn. Không bật được nhãn thì video không được đăng (báo lỗi) để khỏi đăng thiếu nhãn.";
  const list = document.createElement("div");
  list.className = "wfa-regions";
  const note = document.createElement("div");
  note.className = "hint";
  const picks = new Map();            // mã nơi đăng -> ô chọn
  const chosen = () => [...picks].filter(([, i]) => i.checked).map(([id]) => id);
  const sec = add(waSection("Đăng bằng trình duyệt", false, () => {
    if (!on.input.checked) return "Không";
    if (!saveProd.input.checked) return "Cần lưu thành phẩm vào Kho";
    const n = chosen().length;
    return n ? `Đăng công khai lên ${n} nơi${ai.input.checked ? " · gắn nhãn AI" : ""}` : "chưa chọn nơi đăng";
  }));
  const fill = (d) => {
    list.textContent = "";
    picks.clear();
    const dich = ((d && d.dich) || []).filter((x) => dang.ready.includes(x.nen_tang));
    for (const x of dich) {
      const t = waToggle(`${x.ten} (${DANG_NAMES[x.nen_tang] || x.nen_tang})`, cur.has(x.id));
      t.el.prepend(dangLogo(x, 22));
      // Mỗi nền tảng chỉ một nơi đăng cho mỗi video: chọn nơi này thì bỏ chọn nơi khác cùng nền tảng
      t.input.addEventListener("change", () => {
        if (t.input.checked) for (const y of dich) if (y.id !== x.id && y.nen_tang === x.nen_tang) picks.get(y.id).checked = false;
        sec.refresh();
      });
      picks.set(x.id, t.input);
      list.appendChild(t.el);
    }
    const thieu = (cur.size && [...cur].filter((id) => !dich.some((x) => x.id === id))) || [];
    const chuaDn = d ? dang.ready.filter((k) => dich.some((x) => x.nen_tang === k) && !(d.nen_tang[k] || {}).dang_nhap_luc).map((k) => DANG_NAMES[k]) : [];
    note.textContent = !d ? "Không hỏi được danh sách nơi đăng."
      : !dich.length ? "Chưa lưu nơi đăng nào: mở mục \"Nơi đăng (đăng bằng trình duyệt)\" ở cuối trang Lịch để lưu kênh và đăng nhập."
      : chuaDn.length ? `Chưa đăng nhập ${chuaDn.join(", ")}: đăng nhập ở mục "Nơi đăng" ở cuối trang Lịch, nếu không việc đăng sẽ báo lỗi.`
      : thieu.length ? "Có nơi đăng đã chọn trước đó nay đã bị xoá." : "Đã đăng nhập. Video được đăng CÔNG KHAI ngay sau khi quy trình lưu thành phẩm; việc đăng chạy nền, mỗi lần một video.";
    sec.refresh();
  };
  fill(dang.data);
  dangLoad().then(fill);
  saveProd.input.addEventListener("change", () => sec.refresh());
  on.input.addEventListener("change", () => sec.refresh());
  ai.input.addEventListener("change", () => sec.refresh());
  sec.body.append(on.el, waGate(on, list, note, ai.el, aiHint));
  const out = () => (on.input.checked && saveProd.input.checked ? chosen() : []);
  return { dangOn: on, dangPicks: out, dangAi: ai, sec };
}

// Mục 3e. Gửi sang Studio
function waEditStudio(ctx) {
  const { o, add } = ctx;
  const { saveProd } = ctx.product;
  const stu = o.studio || null;
  const stuOn = waToggle("Gửi thành phẩm sang Studio để duyệt và đăng", !!stu);
  const stuPage = document.createElement("select");
  stuPage.className = "text-input";
  const stuFb = waToggle("Facebook Reels", stu ? stu.targets.includes("facebook") : true);
  const stuYt = waToggle("YouTube", stu ? stu.targets.includes("youtube") : true);
  const stuHint = document.createElement("div");
  stuHint.className = "hint";
  const stuConn = document.createElement("div");   // nền tảng nào của nơi đăng đã kết nối
  stuConn.className = "hint";
  let stuPages = [];
  const veKetNoi = () => {
    const p = stuPages.find((x) => x.slug === stuPage.value);
    const thieu = p ? [p.facebook ? "" : "Facebook", p.youtube ? "" : "YouTube"].filter(Boolean) : [];
    stuConn.textContent = !p ? "" : thieu.length
      ? `Nơi đăng này chưa kết nối ${thieu.join(" và ")}: kết nối ở Studio (trang Kết nối) trước khi gửi, nếu không video sẽ chờ ở đó.`
      : "Nơi đăng này đã kết nối cả Facebook và YouTube.";
  };
  const fillStudio = (d) => {
    stuPages = d.pages || [];
    const keep = stuPage.value || (stu && stu.page) || d.page || "";
    stuPage.textContent = "";
    const slugs = (d.pages || []).map((p) => p.slug);
    if (keep && !slugs.includes(keep)) {   // đã lưu từ trước mà Studio hiện không liệt kê: giữ nguyên để không mất lựa chọn
      const op = document.createElement("option");
      op.value = keep;
      op.textContent = `${keep} (Studio không liệt kê)`;
      stuPage.appendChild(op);
    }
    for (const p of d.pages || []) {
      const op = document.createElement("option");
      op.value = p.slug;
      op.textContent = p.name || p.slug;
      stuPage.appendChild(op);
    }
    if (keep) stuPage.value = keep;
    veKetNoi();
    stuHint.textContent = d.reachable
      ? ((d.pages || []).length ? "Video vào hộp thư của page này ở Studio; bạn duyệt và đăng ở đó. Chỉ page bật chế độ reup (page.json: che_do) mới hiện ở đây."
                                : "Studio chưa có page nào bật chế độ reup. Tạo không gian mới với che_do = reup rồi mở lại.")
      : `Không kết nối được Studio${d.error ? ": " + d.error : ""}. Mở Studio (bash core/dashboard/start.sh) rồi tải lại trang; thành phẩm vẫn được lưu, gửi sau bằng nút ở tab Kho.`;
  };
  fillStudio({ reachable: true, pages: [] });
  stuHint.textContent = "Đang hỏi Studio...";
  waLoadStudio().then(fillStudio);
  stuPage.addEventListener("change", veKetNoi);
  const stuSub = waGate(stuOn, waField("Page đích", stuPage), stuFb.el, stuYt.el, stuConn, stuHint);
  const stuTargets = () => [stuFb.input.checked ? "facebook" : "", stuYt.input.checked ? "youtube" : ""].filter(Boolean);
  const secStu = add(waSection("Gửi sang Studio", false, () => {
    if (!stuOn.input.checked) return "Không";
    if (!saveProd.input.checked) return "Cần lưu thành phẩm vào Kho";
    return `${stuPage.value || "chưa chọn page"} · ${stuTargets().map((t) => (t === "facebook" ? "Facebook" : "YouTube")).join(" + ") || "chưa chọn nơi đăng"}`;
  }));
  secStu.body.append(stuOn.el, stuSub);
  saveProd.input.addEventListener("change", () => secStu.refresh());
  return { stuOn, stuPage, stuTargets, sec: secStu };
}

