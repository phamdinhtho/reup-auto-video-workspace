// Quy trình theo lịch: khung chỉnh sửa một quy trình (waEditPanel). Ghép các mục dựng ở edit-basic/audio/video/publish.js,
// nối các ô phụ thuộc nhau giữa các mục (syncProcMode) và gom tuỳ chọn khi bấm Lưu.
function waEditPanel(w) {
  const o = w.options || {};
  const box = document.createElement("div");
  box.className = "wfa-edit";
  const sections = [];
  const add = (sec) => { sections.push(sec); box.appendChild(sec.el); return sec; };
  const ctx = { w, o, box, add };

  // Thứ tự gọi là thứ tự các mục trong khung (mục Video gốc và Chỉnh sửa tự động tự chèn vào quanh mục Video xuất ra).
  // Mục sau đọc ô của mục trước qua ctx.
  const procMode = ctx.mode = waEditMode(ctx);
  const general = ctx.general = waEditGeneral(ctx);
  const crawl = waEditCrawl(ctx);
  const voice = ctx.voice = waEditVoice(ctx);
  const video = ctx.video = waEditVideo(ctx);
  const origVideo = waEditOrigVideo(ctx);
  const autoEdit = waEditAutoEdit(ctx);
  const product = ctx.product = waEditProduct(ctx);
  const srtSec = waEditSrt(ctx);
  const trans = waEditTranslate(ctx);
  const audio = waEditAudio(ctx);
  const sched = waEditSchedule(ctx);

  const { isOrig, inputs: modeInputs, hint: modeHint } = procMode;
  const { name, chosenLangs, langsField } = general;
  const { picks: crawlPicks } = crawl;
  const { genderInputs, autoGender, multiVoice, rate, voices, useVoices, sec: secVoice } = voice;
  const { render, burn, credit, cutOutro, fontSel, cText, cOutline, cBox, size, outline, boxOp, margin, bold, hasBox, posSel, sec: secVideo } = video;
  const { srcLangSel, hasHard, hardLangSel, cover, coverAuto, coverMode, coverPos, coverH, coverTop, coverTopPos, sec: secSrcVideo } = origVideo;
  const { autoOn, fmtSel, fitSel, trimOn, trimStart, trimEnd, cropOn, crops, cropScale, logoOn, logoPos, logoSize, logoOp, wmOn, wmText, wmFont, wmColor, wmPos, wmSize, wmOp, wmMove, wmEvery, regOn, regs, ctOn, cts, cgOn, cgCorners, cgW, cgH, cgMode, logoSel, syncEdit } = autoEdit;
  const { wm } = autoEdit;
  const { saveProd, thumbVi, rewriteMeta, hashtagOpt, newCover, coverStyle, syncProd } = product;
  const { srt, fb, sec: secSrt } = srtSec;
  const { hasStyle, genre, note, sec: secTr } = trans;
  const { keepOrig, orig, duck, viKeep, viDefault, sec: secOrig } = audio;
  const { picks, limit, mode, hours, at, winOn, winFrom, winTo, chiaOn, chiaNguong, chiaPhan, chiaGiu } = sched;

  const hint = document.createElement("div");
  hint.className = "hint";
  hint.textContent = "Nhạc nền và bước duyệt phụ đề không dùng được ở quy trình theo lịch (nhạc là file tải lên hết hạn, duyệt cần người ngồi duyệt).";
  box.appendChild(hint);

  const dubOnly = [secVoice, secSrcVideo, secVideo, secSrt, secTr, secOrig];
  const syncProcMode = () => {
    const orig = isOrig();
    for (const sec of dubOnly) sec.el.hidden = orig;
    langsField.hidden = orig;
    modeHint.textContent = orig
      ? "Không dịch, không lồng tiếng, không dựng lại video: video gốc được lưu làm thành phẩm vào Kho (có thể chèn logo, watermark, cắt hoặc che vùng ở mục Chỉnh sửa tự động), coi như chỉ tải video gốc về."
      : "Dịch tên và mô tả, lồng tiếng các ngôn ngữ đã chọn, dựng lại video rồi (tuỳ chọn) chỉnh sửa tự động và lưu thành phẩm.";
    syncEdit();
    syncProd();
    for (const sec of sections) sec.refresh();
  };
  for (const inp of Object.values(modeInputs)) inp.addEventListener("change", syncProcMode);
  syncProcMode();

  const acts = document.createElement("div");
  acts.className = "wfa-row";
  const save = document.createElement("button");
  save.type = "button";
  save.className = "btn small";
  save.append(iconEl("ui-save"), document.createTextNode("Lưu"));
  save.addEventListener("click", async () => {
    const nm = name.value.trim();
    if (!nm) return toast("Tên quy trình không được để trống");
    let chosen = chosenLangs();
    if (isOrig() && !chosen.length) chosen = (o.langs && o.langs.length ? o.langs : ["vi"]);   // giữ video gốc: không dùng ngôn ngữ
    if (!chosen.length) return toast("Hãy chọn ít nhất một ngôn ngữ");
    const voiceOut = useVoices.input.checked ? Object.fromEntries(Object.entries(voices).filter(([k]) => chosen.includes(k))) : {};
    const options = {
      ...o,
      langs: chosen,
      gender: genderInputs.Male.checked ? "Male" : "Female",
      auto_gender: autoGender.input.checked,
      multi_voice: autoGender.input.checked && multiVoice.input.checked,
      rate: Number(rate.input.value),
      voices: Object.keys(voiceOut).length ? voiceOut : null,
      mode: isOrig() ? "original" : "dub",
      render: render.input.checked,
      cut_outro: render.input.checked && cutOutro.input.checked,
      burn_subs: render.input.checked && burn.input.checked,
      split_over_min: chiaOn.input.checked ? Math.max(10, Math.min(3000, Number(chiaNguong.value) || 110)) : null,       // tự chia video dài thành nhiều phần (null = không chia)
      split_part_min: Math.max(10, Math.min(600, Number(chiaPhan.value) || 80)),
      split_keep_original: chiaGiu.input.checked,
      sub_credit: render.input.checked ? (credit.value.trim() || null) : null,       // ghi công người vietsub ở đầu phụ đề tiếng Việt (server làm sạch tên)
      sub_style: {
        font: fontSel.value, size: Number(size.input.value), color: cText.value.toUpperCase(), outline_color: cOutline.value.toUpperCase(),
        outline: Number(outline.input.value), box: hasBox.input.checked, box_color: cBox.value.toUpperCase(),
        box_opacity: Number(boxOp.input.value) / 100, bold: bold.input.checked, position: posSel.value, margin: Number(margin.input.value),
      },
      save_product: saveProd.input.checked,
      thumb_vi: saveProd.input.checked && thumbVi.input.checked,
      rewrite_meta: isOrig() && saveProd.input.checked && rewriteMeta.input.checked,
      hashtags: hashtagOpt.input.checked,                     // hashtag tuỳ chọn (mặc định bật); tắt thì thành phẩm đăng không kèm hashtag
      new_cover: saveProd.input.checked && newCover.input.checked,
      cover_style: saveProd.input.checked && newCover.input.checked && coverStyle.input.checked ? "nhan_vat" : null,   // ghép nhân vật cắt từ video (null = AI làm mới ảnh bìa gốc như cũ)
      cover_ai: false,                                        // không còn công tắc: ảnh bìa mới luôn do AI tạo (server bỏ qua trường này)
      dang: null,                                             // đăng là việc của tầng Studio (trang Điều phối), không còn là tuỳ chọn của quy trình
      export_srt: srt.input.checked,
      srt_facebook: srt.input.checked && fb.input.checked,
      genre: hasStyle.input.checked ? genre.value || null : null,
      style_note: hasStyle.input.checked ? note.value.trim() || null : null,
      orig_volume: keepOrig.input.checked ? Number(orig.input.value) / 100 : 0,
      duck: duck.input.checked,
      vi_keep: viKeep.input.checked,
      vi_default: viKeep.input.checked ? null : viDefault.value || null,
      src_lang: srcLangSel.value || null,
      hard_subs: hasHard.input.checked,
      hard_sub_lang: hasHard.input.checked ? hardLangSel.value || null : null,
      auto_edit: (() => {
        if (!autoOn.input.checked || !(isOrig() || render.input.checked)) return null;
        const out = { trim_start: 0, trim_end: 0, logo: null, watermark: null, regions: [] };
        if (trimOn.input.checked) { out.trim_start = Math.max(0, Number(trimStart.value) || 0); out.trim_end = Math.max(0, Number(trimEnd.value) || 0); }
        if (logoOn.input.checked) out.logo = { position: logoPos.value, size: Number(logoSize.input.value), opacity: Number(logoOp.input.value) / 100, ...(logoSel.value ? { file: logoSel.value } : {}) };
        if (wmOn.input.checked && wmText.value.trim()) {
          const [px, py] = WA_WM_POS[wmPos.value];
          out.watermark = { text: wmText.value.trim(), font: wmFont.value, color: wmColor.value.toUpperCase(), outline_color: wm.outline_color, outline: wm.outline,
                            bold: wm.bold, x: px, y: py, size: Number(wmSize.input.value), opacity: Number(wmOp.input.value) / 100,
                            move_every_min: wmMove.input.checked ? Number(wmEvery.input.value) : 0 };       // 0 = đứng yên; thiếu trường thì server dùng mặc định 5 phút
        }
        if (regOn.input.checked) out.regions = regs.filter((r) => r.w > 0 && r.h > 0).map((r) => ({ x: r.x, y: r.y, w: r.w, h: r.h, mode: r.mode || "blur", ...(r.replace && r.mode !== "delogo" ? { replace: r.replace } : {}) }));
        if (ctOn.input.checked) {                                // không gửi khi tắt hoặc để trống: quy trình cũ giữ nguyên chữ ký công đoạn
          const cs = cts.filter((x) => x.text.trim().length >= 2).map((x) => ({ text: x.text.trim(), mode: x.mode || "blur", ...(x.replace ? { replace: x.replace } : {}) }));
          if (cs.length) out.cover_texts = cs;
        }
        if (cgOn.input.checked) {                                // không gửi khi tắt hoặc chưa chọn góc nào: quy trình cũ giữ nguyên chữ ký công đoạn
          const goc = ["tl", "tr", "bl", "br"].filter((k) => cgCorners[k].input.checked);
          if (goc.length) out.cover_corners = { corners: goc, w: Number(cgW.input.value) / 100, h: Number(cgH.input.value) / 100, mode: cgMode.value };
        }
        if (fmtSel.value !== "original") { out.format = fmtSel.value; out.fit = fitSel.value; }     // không gửi khi giữ khung gốc
        if (cropOn.input.checked && crops[0]) {                  // không gửi khi tắt: quy trình cũ giữ nguyên chữ ký công đoạn
          const c = crops[0], r4 = (v) => Math.round(v * 10000) / 10000;
          const w = Math.min(1, Math.max(0.2, r4(c.w))), h = Math.min(1, Math.max(0.2, r4(c.h)));
          out.crop = { x: Math.min(r4(c.x), 1 - w), y: Math.min(r4(c.y), 1 - h), w, h, scale: cropScale.input.checked };
        }
        const any = out.trim_start || out.trim_end || out.logo || out.watermark || out.regions.length || out.format || out.crop || out.cover_texts || out.cover_corners;
        return any ? out : null;
      })(),
      cover: hasHard.input.checked && cover.input.checked && render.input.checked
        ? {
          mode: coverMode.value, position: coverPos.value, height: Number(coverH.input.value) / 100, auto: coverAuto.input.checked,
          // vị trí đã canh tay (`top`, kể cả mặc định của quy trình mới) được giữ khi bạn không đổi vị trí mẫu; chỗ này không có video để canh lại
          top: coverTop != null && coverTopPos === coverPos.value ? coverTop : null,
        } : null,
    };
    const ok = await waSave(w.id, {
      name: nm, options, sources: [...picks], limit: Number(limit.value),
      crawl: { profiles: [...crawlPicks], limit: (w.crawl && w.crawl.limit) || 20 },      // chỉ còn là NGUỒN (kênh đã lưu); lấy video về Kho là việc của tầng Lưu trữ
      schedule: { mode: mode.value, every_hours: Number(hours.value), at: at.value || "08:00", enabled: w.schedule.enabled,
                  window_on: winOn.input.checked, window_from: winFrom.value || "22:00", window_to: winTo.value || "06:00" },
    });
    if (ok) { wa.editing.delete(w.id); waRender(); }
  });
  const cancel = document.createElement("button");
  cancel.type = "button";
  cancel.className = "btn secondary small";
  cancel.textContent = "Đóng";
  cancel.addEventListener("click", () => { wa.editing.delete(w.id); waRender(); });
  const del = document.createElement("button");
  del.type = "button";
  del.className = "linkbtn wfa-del";
  del.append(iconEl("ui-trash"), document.createTextNode("Xoá quy trình này"));
  del.disabled = !!(w.run && w.run.status === "running");
  del.addEventListener("click", () => waDelete(w));
  acts.append(save, cancel, del);
  box.appendChild(acts);

  // Thanh đầu khung: tiêu đề, mở/thu gọn hết các mục và nút Lưu thứ hai (nút Lưu chính nằm cuối khung, sau cả chục mục)
  const head = document.createElement("div");
  head.className = "wfa-edit-head";
  const ttl = document.createElement("div");
  ttl.className = "wfa-edit-title";
  const ttlB = document.createElement("b");
  ttlB.textContent = "Chỉnh sửa quy trình";
  const ttlS = document.createElement("small");
  ttlS.textContent = "Bấm tiêu đề mỗi mục để mở; dòng bên phải tóm tắt giá trị đang chọn.";
  ttl.append(ttlB, ttlS);
  const tools = document.createElement("div");
  tools.className = "wfa-edit-tools";
  const setAll = (open) => { for (const d of box.querySelectorAll("details.wfa-sec")) if (!d.hidden) d.open = open; };
  const toolBtn = (text, icon, cls, fn) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `btn small ${cls}`.trim();
    const t = document.createElement("span");
    t.className = "btn-t";
    t.textContent = text;
    b.append(iconEl(icon), t);
    b.addEventListener("click", fn);
    return b;
  };
  tools.append(toolBtn("Mở hết", "ui-list", "secondary", () => setAll(true)), toolBtn("Thu gọn", "ui-chevron", "secondary", () => setAll(false)),
               toolBtn("Lưu", "ui-save", "", () => save.click()));
  head.append(ttl, tools);
  box.insertBefore(head, box.firstChild);
  return box;
}
