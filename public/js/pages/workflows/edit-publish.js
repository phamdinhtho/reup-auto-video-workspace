// Quy trình theo lịch, khung chỉnh sửa: các mục sau khi dựng xong (lưu thành phẩm vào Kho, gửi sang Studio).

// Mục 3d. Thành phẩm
function waEditProduct(ctx) {
  const { o, add } = ctx;
  const { isOrig } = ctx.mode;
  const { render } = ctx.video;
  const saveProd = waToggle("Lưu video thành phẩm vào Kho (AutoReup / Thành phẩm)", o.save_product !== false);
  const prodHint = document.createElement("div");
  prodHint.className = "hint";
  // Viết lại tên và mô tả (chỉ chế độ giữ video gốc; chế độ dịch luôn tự viết lại): quy_trinh._rewrite_meta, cùng bộ viết và bộ nhớ đệm với bước dịch tên/mô tả
  const rewriteMeta = waToggle("Viết lại tên và mô tả bằng AI trước khi lưu thành phẩm để đăng", !!o.rewrite_meta);
  const rewriteHint = document.createElement("div");
  rewriteHint.className = "hint";
  rewriteHint.textContent = "Dùng DeepSeek nếu đã bật ở trang AI dịch (không thì dịch thường sang tiếng Việt) và gợi ý kèm hashtag. Viết lỗi thì giữ tên và mô tả gốc. Chỉ đổi chữ, video vẫn là bản gốc.";
  // Ảnh bìa MỚI (chỉ chế độ giữ video gốc): luôn do AI (một prompt chuẩn): bước LÀM MỚI THUMBNAIL (Gemini, dự phòng Meta AI, làm mới ảnh bìa gốc cho khác ảnh gốc, viết lại chữ trên ảnh, bỏ logo, tên kênh), không có đường làm tại máy.
  // Bộ đăng đặt ảnh này làm ảnh bìa (options.dang.anh_bia = new_cover): YouTube, TikTok, Facebook Page; Facebook cá nhân chưa tự đặt được
  const newCover = waToggle("Làm ảnh bìa mới bằng AI Gemini, dự phòng Meta AI (lấy ảnh bìa gốc, làm mới cho khác ảnh gốc, viết lại chữ) và đặt làm ảnh bìa khi đăng (YouTube, TikTok, Facebook Page)", !!o.new_cover);
  const coverHint = document.createElement("div");
  coverHint.className = "hint";
  coverHint.textContent = "Hai bước: lấy ảnh bìa gốc của video gốc, rồi nhờ AI làm mới chính ảnh bìa gốc bằng MỘT prompt chuẩn: đổi khung cắt, góc nhìn, màu sắc, hậu cảnh để thumbnail khác ảnh gốc nhưng cùng chủ đề, viết lại mọi chữ trên ảnh bằng tiếng Việt với câu chữ khác bản gốc (ảnh không có chữ thì không thêm chữ), và bỏ logo, tên kênh (khoảng 1 phút mỗi video). AI chính là Gemini; Gemini hết hạn mức hoặc lỗi thì tự chuyển sang Meta AI (nếu đã đăng nhập). Không có đường làm ảnh tại máy: không AI nào dùng được thì ảnh bìa mới không tạo được và bài dùng ảnh bìa mặc định của nền tảng. Tự đặt làm ảnh bìa khi đăng lên YouTube, TikTok và Facebook Page; Facebook cá nhân chưa tự đặt được nên bài dùng ảnh bìa mặc định của nền tảng. Không tạo hay không đặt được ảnh thì bài vẫn được đăng.";
  const rewriteBox = document.createElement("div");
  rewriteBox.className = "wfa-sub";
  rewriteBox.append(rewriteMeta.el, rewriteHint, newCover.el, coverHint);
  const syncProd = () => {
    prodHint.textContent = (isOrig() || render.input.checked)
      ? "Lưu bản cuối cùng (đã chỉnh sửa tự động nếu bật) thành mục mới trong Kho, nhóm AutoReup, kèm ảnh xem trước. Thành phẩm không bị quy trình nào lấy xử lý lại."
      : "Cần bật \"Dựng lại video có tiếng lồng\" ở mục Video xuất ra thì mới có video để lưu.";
    rewriteBox.hidden = !(isOrig() && saveProd.input.checked);
  };
  render.input.addEventListener("change", syncProd);
  saveProd.input.addEventListener("change", syncProd);
  syncProd();
  // Ảnh bìa tiếng Việt: OCR chữ Trung trên ảnh bìa video gốc, dịch, vẽ lại; gửi kèm sang Studio (YouTube đặt làm ảnh bìa)
  const thumbVi = waToggle("Tạo ảnh bìa tiếng Việt từ ảnh bìa video gốc", !!o.thumb_vi);
  const thumbHint = document.createElement("div");
  thumbHint.className = "hint";
  thumbHint.textContent = "Mặc định đọc chữ Trung lớn trên ảnh bìa (OCR tại máy, khoảng 15 giây mỗi video) rồi dịch và vẽ lại bằng tiếng Việt; chữ cách điệu trên nền phức tạp giữ nguyên. "
    + "Nếu Gemini đang bật ở trang AI dịch thì Gemini tạo ảnh thay OCR (khoảng 1 phút mỗi video, tốn hạn mức tạo ảnh của tài khoản, lỗi thì báo lỗi chứ không quay về OCR). "
    + "Ảnh được gửi kèm sang Studio nếu bật Gửi sang Studio, và đặt làm ảnh bìa khi đăng bằng trình duyệt (YouTube, TikTok, Facebook Page). Ảnh bìa không có chữ để thay thì giữ ảnh gốc.";
  const secProd = add(waSection("Thành phẩm", false, () => {
    if (!saveProd.input.checked) return "Không lưu vào Kho";
    return ["Lưu vào Kho", isOrig() && rewriteMeta.input.checked ? "viết lại tên/mô tả" : "",
            isOrig() && newCover.input.checked ? "ảnh bìa mới (AI)" : "",
            thumbVi.input.checked ? "ảnh bìa tiếng Việt" : ""].filter(Boolean).join(" · ");
  }));
  secProd.body.append(saveProd.el, prodHint, rewriteBox, waGate(saveProd, thumbVi.el, thumbHint));
  thumbVi.input.addEventListener("change", () => secProd.refresh());
  return { saveProd, thumbVi, rewriteMeta, newCover, syncProd, sec: secProd };
}

// Mục 3f. Đăng bằng trình duyệt: AutoReup tự mở trình duyệt, vào kênh đã lưu (trang Lịch, mục "Nơi đăng"), upload và đăng công khai
function waEditDang(ctx) {
  const { o, add } = ctx;
  const { saveProd } = ctx.product;
  const cur = new Set((o.dang && o.dang.dich) || []);
  const on = waToggle("Tự đăng thành phẩm lên kênh đã lưu bằng trình duyệt", cur.size > 0);
  // Nhãn "nội dung do AI tạo": TikTok (công tắc Nội dung do AI tạo), YouTube (mục Sử dụng AI → Có), Facebook tài khoản cá nhân (Thêm nhãn AI);
  // Facebook Page qua Business Suite không có công tắc nên đăng không kèm nhãn. Không bật được nhãn thì không đăng (tránh đăng thiếu nhãn).
  const ai = waToggle("Khai báo là nội dung do AI tạo (gắn nhãn của nền tảng khi đăng)", !!(o.dang && o.dang.nhan_ai));
  const aiBox = document.createElement("div");
  aiBox.className = "dang-ai";
  const aiMore = document.createElement("details");
  aiMore.className = "ai-more";
  const aiSum = document.createElement("summary");
  aiSum.textContent = "Nền tảng nào gắn được nhãn?";
  const aiList = document.createElement("ul");
  aiList.className = "dang-ai-list";
  for (const t of ["TikTok: công tắc \"Nội dung do AI tạo\"", "YouTube: mục \"Sử dụng AI\" → Có", "Facebook tài khoản cá nhân: \"Thêm nhãn AI\"",
                   "Facebook Page (Meta Business Suite): không có công tắc nên bài KHÔNG kèm nhãn",
                   "Không bật được nhãn thì video không được đăng (báo lỗi) để khỏi đăng thiếu nhãn"]) {
    const li = document.createElement("li");
    li.textContent = t;
    aiList.appendChild(li);
  }
  aiMore.append(aiSum, aiList);
  aiBox.append(ai.el, aiMore);
  const list = document.createElement("div");           // các nhóm theo nền tảng
  list.className = "dang-pick";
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
    // Gom theo nền tảng (tài khoản cá nhân Facebook lên trước): mỗi nhóm có huy hiệu đăng nhập, mỗi nơi đăng là một dòng có logo, tên và loại
    for (const key of dang.ready) {
      const mine = dich.filter((x) => x.nen_tang === key).sort((a, b) => (a.loai === "ca_nhan" ? 0 : 1) - (b.loai === "ca_nhan" ? 0 : 1));
      if (!mine.length) continue;
      const grp = document.createElement("section");
      grp.className = "dang-pick-nt";
      const head = document.createElement("div");
      head.className = "dang-pick-head";
      const nm = document.createElement("b");
      nm.textContent = DANG_NAMES[key];
      const dn = d && d.nen_tang[key] && d.nen_tang[key].dang_nhap_luc;
      const badge = stateBadge(dn ? "done" : "error", dn ? "Đã đăng nhập" : "Chưa đăng nhập");
      if (dn) badge.title = `Đăng nhập lúc ${dn.replace("T", " ")}`;
      head.append(nm, badge);
      if (mine.length > 1) {
        const one = document.createElement("span");
        one.className = "hint";
        one.textContent = "Mỗi video chỉ đăng 1 nơi";
        head.appendChild(one);
      }
      grp.appendChild(head);
      for (const x of mine) {
        const t = waToggle("", cur.has(x.id));
        t.el.classList.add("dang-pick-row");
        const text = document.createElement("span");
        text.className = "dang-pick-text";
        const nameEl = document.createElement("b");
        nameEl.textContent = x.ten;
        const kind = document.createElement("small");
        kind.textContent = x.loai === "ca_nhan" ? "Tài khoản cá nhân" : x.loai === "page" ? "Page" : key === "tiktok" ? "Tài khoản" : "Kênh";
        text.append(nameEl, kind);
        t.el.replaceChildren(t.input, dangLogo(x, 28), text);
        t.el.title = x.loai === "ca_nhan" ? x.ten : x.url;
        // Mỗi nền tảng chỉ một nơi đăng cho mỗi video: chọn nơi này thì bỏ chọn nơi khác cùng nền tảng
        t.input.addEventListener("change", () => {
          if (t.input.checked) for (const y of dich) if (y.id !== x.id && y.nen_tang === x.nen_tang) picks.get(y.id).checked = false;
          sec.refresh();
        });
        picks.set(x.id, t.input);
        grp.appendChild(t.el);
      }
      list.appendChild(grp);
    }
    const thieu = (cur.size && [...cur].filter((id) => !dich.some((x) => x.id === id))) || [];
    const chuaDn = d ? dang.ready.filter((k) => dich.some((x) => x.nen_tang === k) && !(d.nen_tang[k] || {}).dang_nhap_luc).map((k) => DANG_NAMES[k]) : [];
    note.textContent = !d ? "Không hỏi được danh sách nơi đăng."
      : !dich.length ? "Chưa lưu nơi đăng nào: mở mục \"Nơi đăng (đăng bằng trình duyệt)\" ở cuối trang Lịch để lưu kênh và đăng nhập."
      : chuaDn.length ? `Chưa đăng nhập ${chuaDn.join(", ")}: đăng nhập ở mục "Nơi đăng" ở cuối trang Lịch, nếu không việc đăng sẽ báo lỗi.`
      : thieu.length ? "Có nơi đăng đã chọn trước đó nay đã bị xoá." : "Video được đăng CÔNG KHAI ngay sau khi quy trình lưu thành phẩm; việc đăng chạy nền, mỗi lần một video.";
    sec.refresh();
  };
  fill(dang.data);
  dangLoad().then(fill);
  saveProd.input.addEventListener("change", () => sec.refresh());
  on.input.addEventListener("change", () => sec.refresh());
  ai.input.addEventListener("change", () => sec.refresh());
  sec.body.append(on.el, waGate(on, aiBox, list, note));      // công tắc nhãn AI đứng TRÊN danh sách nơi đăng (danh sách dài làm nó bị sót khi nằm dưới)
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

