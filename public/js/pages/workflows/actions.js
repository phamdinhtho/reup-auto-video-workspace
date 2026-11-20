// Quy trình theo lịch: lưu, chạy, xoá và tuỳ chọn mặc định cho quy trình mới.
async function waSave(id, patch) {
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không lưu được quy trình");
    wa.list = d.workflows;
    wa.ready = d.ready;
    waRender();
    return true;
  } catch (e) {
    toast(e.message);
    waLoad();
    return false;
  }
}

// itemIds (tuỳ chọn): chỉ chạy đúng các video Kho đã chọn; không truyền = quy trình tự chọn theo nguồn và giới hạn như cũ
async function waRun(w, itemIds) {
  try {
    const chon = Array.isArray(itemIds) && itemIds.length;
    const res = await fetch(`/api/workflows/${encodeURIComponent(w.id)}/run`, chon
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ item_ids: itemIds }) }
      : { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không chạy được");
    // Máy đang chạy quy trình khác: server xếp lần này vào hàng đợi (status "queued", vi_tri) thay vì báo lỗi như trước
    if (d.status === "queued") toast(`Đang có quy trình khác chạy: đã thêm vào hàng đợi (thứ ${d.vi_tri}), tự chạy khi tới lượt`);
    else toast(chon ? `Đã bắt đầu chạy ${itemIds.length} video đã chọn` : "Đã bắt đầu chạy quy trình");
  } catch (e) {
    toast(e.message);
  }
  waLoad();
}

// Huỷ lần chạy: nút đổi ngay thành "Đang huỷ..." vì server chỉ dừng được khi bước đang làm nhận cờ huỷ (có thể vài giây); lỗi thì báo, không nuốt im lặng.
// boCho: quy trình chỉ đang chờ trong hàng đợi, cùng lệnh DELETE bỏ nó khỏi hàng (không có bước nào phải chờ dừng)
async function waHuy(w, boCho) {
  if (!boCho) {
    wa.huy.add(w.id);
    waRender();
  }
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(w.id)}/run`, { method: "DELETE" });
    if (res.ok && boCho) toast("Đã bỏ quy trình khỏi hàng đợi");
    if (!res.ok) {
      wa.huy.delete(w.id);
      if (res.status === 404) toast(boCho ? "Quy trình không còn trong hàng đợi (có thể đã bắt đầu chạy)" : "Quy trình đã dừng trước khi lệnh huỷ tới");
      else {
        const d = await jsonOrEmpty(res);
        toast(typeof d.detail === "string" ? d.detail : "Không huỷ được, hãy thử lại");
      }
    }
  } catch {
    wa.huy.delete(w.id);
    toast("Không kết nối được máy chủ, chưa huỷ được");
  }
  waLoad();
}

async function waDelete(w) {
  wa.open.delete(w.id);
  wa.editing.delete(w.id);
  if (!(await confirmDialog(`Xoá quy trình "${w.name}"? Video đã xử lý và kết quả đã tạo vẫn được giữ.`, { title: "Xoá quy trình?", ok: "Xoá quy trình", danger: true }))) return;
  try {
    const res = await fetch(`/api/workflows/${encodeURIComponent(w.id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error((await jsonOrEmpty(res)).detail || "Không xoá được");
  } catch (e) {
    toast(typeof e.message === "string" ? e.message : "Không xoá được");
  }
  waLoad();
}

// Quy trình mới: tuỳ chọn mặc định lấy từ Cài đặt (ngôn ngữ, giọng, tốc độ, kiểu phụ đề...), sau đó mở khung Chỉnh sửa để tinh chỉnh
function waDefaultOptions() {
  const langs = [...new Set(["vi", ...(settings.langs || [])])];
  return {
    langs, gender: settings.gender, auto_gender: settings.autoGender, multi_voice: settings.multiVoice, cut_outro: settings.cutOutro, voices: settings.autoGender ? null : settingsVoices(settings.gender),
    voices_by: settings.autoGender ? { Female: settingsVoices("Female"), Male: settingsVoices("Male") } : null, rate: settings.rate,
    render: settings.render, export_srt: settings.srt, burn_subs: settings.render && settings.burn, srt_facebook: settings.fbSrt,
    sub_style: subStyleBody(), genre: settings.genre || null, style_note: settings.styleNote || null,
    orig_volume: settings.origVol, duck: settings.duck, vi_keep: true, save_product: true, mode: "dub",
  };
}

