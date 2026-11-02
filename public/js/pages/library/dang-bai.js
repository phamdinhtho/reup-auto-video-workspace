// Trang Kho: đã đăng đủ các nền tảng chưa, nơi nào lỗi hoặc còn thiếu, và nút đăng lại từng nền tảng (đăng bằng trình duyệt,
// backend/services/tu_dong_hoa/dang_trinh_duyet.py). Dữ liệu lấy từ hai nơi: `publish` của mục Kho (targets = nơi cần đăng, dang = nơi
// đã có, error = lỗi gần nhất kèm tên nền tảng) và GET /api/dang (`viec`: các việc đang xếp hàng/chạy/lỗi, chỉ nằm trong bộ nhớ server).
// `kdStates` chỉ tính, không đụng DOM, để kiểm tra riêng được.
const KD_TEN = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
const KD_TREO_PHUT = 20;    // việc đang chạy quá ngần này phút thì báo "có thể đang treo" (bộ đăng tự bỏ cuộc sau tối đa 60 phút)
const KD_MOI_GIAY = 20;     // vừa xếp hàng mà việc chưa kịp hiện trong danh sách thì chưa coi là "không có việc nào chạy"
const KD_BADGE = { done: "done", running: "running", stuck: "paused", error: "error", missing: "paused", check: "paused" };   // khớp .flow-badge[data-state]
// việc đăng của server (lần hỏi gần nhất), còn việc đang xếp hàng/chạy không, và mã các video vừa bấm "Đăng lại" ở nơi ĐÃ đăng (video đã đăng đủ
// thì `kdSync` không tự hỏi server, nên phải nhớ để còn thấy tiến độ việc đăng lại)
const kd = { viec: [], live: false, theoDoi: new Set() };

const kdQuaTrinhDuyet = (i) => !!(i && i.publish && i.publish.via === "browser");
const kdDangChay = (v) => v.trang_thai === "queued" || v.trang_thai === "running";
const kdCanXuLy = (s) => s.state === "error" || s.state === "missing" || s.state === "check";   // nơi người dùng phải đăng lại hoặc xác nhận tay
// Phút kể từ lúc việc bắt đầu; server chưa báo thời điểm bắt đầu riêng nên tạm tính từ lúc xếp hàng (`luc`)
const kdPhut = (v, now) => Math.max(0, Math.floor((now - (v.bat_dau || v.luc || now)) / 60));
const kdTreo = (v, now) => v.trang_thai === "running" && kdPhut(v, now) >= KD_TREO_PHUT;

// Mã nơi đăng ĐÃ ĐỊNH của video ở một nền tảng (null = chưa biết). Thứ tự tin cậy: `muc_tieu` (server ghi lúc xếp hàng, theo quy trình hoặc lần đăng tay),
// `dang_do[nt].dich` (nơi lần đăng gần nhất đã dùng; video đăng từ trước khi có `muc_tieu` chỉ có cái này), `page` (chỉ khi nó đúng là nơi của nền tảng
// này, vì server chỉ ghi nơi của MỘT nền tảng ở đó). KHÔNG bao giờ đoán theo thứ tự danh sách Nơi đăng: "Đăng lại" từng chọn nơi YouTube đầu danh sách
// và đăng nhầm lên kênh khác với kênh quy trình đã đặt. `dsDich` = danh sách nơi đăng đã lưu (`GET /api/dang`.dich).
function kdNoiDinh(i, nt, dsDich = []) {
  if (!kdQuaTrinhDuyet(i)) return null;
  const p = i.publish;
  const theoPage = (dsDich.find((x) => x.id === p.page) || {}).nen_tang === nt ? p.page : null;
  return (p.muc_tieu || {})[nt] || ((p.dang_do || {})[nt] || {}).dich || theoPage || null;
}

// Trạng thái từng nơi cần đăng của một thành phẩm: [{ nt, ten, state, chip, detail, link, live, viecId, viecTT }].
// state: done (đã có bài) | running (đang xếp hàng/đăng) | stuck (đang chạy quá lâu) | check (đã bấm Đăng rồi mới lỗi/mất: chưa chắc bài đã lên)
//        | error (lỗi, chắc chắn chưa có bài) | missing (chưa đăng, không có việc nào chạy). `viecId`/`viecTT`: việc đang chờ/chạy, cho nút Dừng.
function kdStates(i, viec = kd.viec, now = Date.now() / 1000) {
  if (!kdQuaTrinhDuyet(i)) return [];
  const p = i.publish;
  const da = p.dang || {};
  const targets = [...new Set([...(p.targets || []), ...Object.keys(da)])];
  const moi = p.status === "sent" && now - Date.parse(p.sent_at) / 1000 < KD_MOI_GIAY;
  return targets.map((nt) => {
    const ten = KD_TEN[nt] || nt;
    const out = (state, chip, detail, more) => ({ nt, ten, state, chip: chip ? `${ten} · ${chip}` : ten, detail, link: "", live: false, viecId: "", viecTT: "", loiLai: "", ...more });
    const mine = viec.filter((v) => v.ma_muc === i.id && v.nen_tang === nt);
    const v = mine[mine.length - 1];
    const dangChay = !!(v && kdDangChay(v));
    const tienTo = `${ten}: `;
    if (nt in da && !dangChay) {
      const link = (da[nt] && da[nt].link) || "";
      // Nơi đã có bài: lần "Đăng lại" gần nhất (nút ở nơi đã đăng) lỗi thì hiện kèm, bài cũ vẫn còn nguyên
      const loiLai = p.error && p.error.startsWith(tienTo) ? p.error.slice(tienTo.length) : (v && v.trang_thai === "error" ? v.loi || "" : "");
      return out("done", "", link || `Đã đăng lên ${ten} (không đọc được link bài).`, { link, loiLai });
    }
    if (dangChay) {
      const live = { live: true, viecId: v.id, viecTT: v.trang_thai, link: (da[nt] && da[nt].link) || "" };   // link: bài cũ của lần đăng lại (nếu có)
      if (kdTreo(v, now)) {
        return out("stuck", "có thể treo", `Đã chạy ${kdPhut(v, now)} phút, đang ở bước "${v.buoc || "?"}". Có thể đang treo: bấm Dừng việc này để đóng trình duyệt bị kẹt (bộ đăng cũng tự dừng sau tối đa vài chục phút).`, live);
      }
      return out("running", v.trang_thai === "queued" ? "chờ tới lượt" : (nt in da ? "đang đăng lại" : "đang đăng"), v.buoc || "", live);
    }
    const bam = !!(((p.dang_do || {})[nt]) || {}).da_bam;       // bộ đăng đã bấm nút Đăng cuối: từ đó bài có thể đã lên dù báo lỗi
    const loi =p.error && p.error.startsWith(tienTo) ? p.error.slice(tienTo.length) : (v && v.trang_thai === "error" ? v.loi : "");
    if (loi) return bam ? out("check", "cần kiểm tra", loi) : out("error", "lỗi", loi);
    if (moi) return out("running", "chờ tới lượt", "Vừa xếp hàng đăng.", { live: true });
    const bo = p.status === "sent" || p.status === "partial";    // dấu còn "đang đăng" mà không có việc nào chạy: việc đã mất (vd. AutoReup khởi động lại)
    if (bam) return out("check", "cần kiểm tra", `AutoReup đã bấm Đăng lên ${ten} nhưng chưa xác nhận được bài đã lên (việc bị dừng giữa chừng).`);
    return out("missing", "chưa đăng", bo ? `Chưa đăng lên ${ten} và không thấy việc nào đang chạy (AutoReup có thể đã khởi động lại giữa chừng).` : `Chưa đăng lên ${ten}.`);
  });
}

// Hỏi danh sách việc đăng của server khi Kho có thành phẩm đăng bằng trình duyệt chưa đủ; trả true nếu còn việc đang chạy (để thăm dò tiếp)
async function kdSync() {
  const can = lib.items.some((i) => kdQuaTrinhDuyet(i) && ((!isCompleted(i) && i.publish.status !== "published") || kd.theoDoi.has(i.id)));
  if (!can) { kd.viec = []; kd.live = false; return false; }
  let hoi = false;
  try {
    const res = await fetch("/api/dang");
    const d = await jsonOrEmpty(res);
    if (res.ok) { kd.viec = d.viec || []; hoi = true; }
  } catch { /* server bận: giữ danh sách lần trước */ }
  if (hoi) for (const id of [...kd.theoDoi]) if (!kd.viec.some((v) => v.ma_muc === id && kdDangChay(v))) kd.theoDoi.delete(id);   // việc đăng lại đã xong: thôi theo dõi
  kd.live = lib.items.some((i) => kdStates(i).some((s) => s.live));
  return kd.live;
}

// Một chuỗi ngắn đổi khi trạng thái đăng của mục đổi, để `lib.sig` dựng lại thẻ
function kdSig(i) {
  const p = i.publish;
  if (!p) return "";
  return `|${p.status}${Object.keys(p.dang || {}).join("+")}${p.error || ""}${kdStates(i).map((s) => s.state[0]).join("")}`;
}

// Hàng huy hiệu trên thẻ: mỗi nơi cần đăng một huy hiệu ("YouTube", "Facebook · lỗi"...), lý do ở tooltip và ở hộp xem video
function kdChips(i) {
  const box = document.createElement("div");
  box.className = "pub-chips";
  for (const s of kdStates(i)) {
    const c = stateBadge(KD_BADGE[s.state], s.chip);
    c.title = s.detail;
    box.appendChild(c);
  }
  return box;
}

// Mục "Đăng lên nền tảng" trong hộp xem video: từng nơi, lý do lỗi hiện rõ và nút Đăng lại / Đã lên rồi cho nơi chưa đăng được
function kdRenderPanel(i) {
  const box = $("lp-dang");
  const list = $("lp-dang-list");
  list.textContent = "";
  $("lp-dang-note").textContent = "";
  const states = kdStates(i);
  box.hidden = !states.length;
  if (!states.length) return;
  $("lp-dang-sum").textContent = `Đã đăng ${states.filter((s) => s.state === "done").length}/${states.length} nơi`;
  for (const s of states) {
    const li = document.createElement("li");
    li.dataset.state = s.state;
    const detail = document.createElement("span");
    detail.className = "ld-detail";
    if (s.state === "done" && /^https:\/\//.test(s.link)) {
      const a = document.createElement("a");
      a.href = s.link;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = "Mở bài đã đăng";
      detail.appendChild(a);
    } else {
      detail.textContent = s.detail || "";
    }
    li.append(stateBadge(KD_BADGE[s.state], s.chip), detail);
    if (s.state === "done" && s.loiLai) {                       // lần "Đăng lại" gần nhất lỗi: bài cũ vẫn còn, nói rõ để người dùng không tưởng đã đăng lại được
      const loi = document.createElement("span");
      loi.className = "ld-loi";
      loi.textContent = `Lần đăng lại gần nhất lỗi: ${s.loiLai}`;
      detail.appendChild(document.createElement("br"));
      detail.appendChild(loi);
    }
    if (s.live && s.viecId) {                                   // việc đang chờ/chạy (kể cả bị kẹt): xử lý tay bằng cách dừng hoặc huỷ
      const stop = document.createElement("button");
      stop.type = "button";
      stop.className = s.state === "stuck" ? "btn small" : "btn secondary small";
      stop.textContent = s.viecTT === "queued" ? "Huỷ việc chờ" : "Dừng việc này";
      stop.title = s.viecTT === "queued" ? `Gỡ việc đăng lên ${s.ten} khỏi hàng chờ` : `Đóng trình duyệt đang đăng lên ${s.ten} để hàng đợi chạy tiếp`;
      stop.addEventListener("click", () => kdDung(s));
      li.appendChild(stop);
    }
    if (kdCanXuLy(s)) {
      const again = document.createElement("button");
      again.type = "button";
      again.className = "btn small";
      again.textContent = "Đăng lại";
      again.title = `Mở trình duyệt, tải video lên và đăng công khai lên ${s.ten} (các nơi đã đăng không bị đăng lại)`;
      again.addEventListener("click", () => dangTrinhDuyet(i, false, s.nt));
      const had = document.createElement("button");
      had.type = "button";
      had.className = "btn secondary small";
      had.textContent = "Đã lên rồi";
      had.title = `Video đã có trên ${s.ten}: ghi nhận để AutoReup không đăng lại`;
      had.addEventListener("click", () => kdDaLen(i, s));
      li.append(again, had);
    }
    if (s.state === "done") {                                   // đã có bài vẫn đăng lại được (đăng nhầm kênh, bài bị xoá...): tạo THÊM một bài, không đè bài cũ
      const lai = document.createElement("button");
      lai.type = "button";
      lai.className = "btn secondary small";
      lai.textContent = "Đăng lại";
      lai.title = `Đăng THÊM một bài nữa lên ${s.ten} (chọn nơi đăng). Bài đã đăng KHÔNG bị xoá: nếu đăng nhầm kênh, bạn tự xoá bài cũ trên ${s.ten}.`;
      lai.addEventListener("click", () => dangTrinhDuyet(i, false, s.nt, true));
      li.appendChild(lai);
    }
    list.appendChild(li);
  }
  const note = $("lp-dang-note");
  if (states.some((s) => s.state === "stuck")) {
    note.textContent = "Có việc đăng chạy quá lâu. Bấm \"Dừng việc này\" để đóng trình duyệt bị kẹt, rồi đăng lại (đăng lại khi việc cũ còn chạy dễ bị đăng trùng).";
  } else if (states.some((s) => s.state === "check")) {
    note.textContent = "AutoReup đã bấm Đăng nhưng chưa xác nhận được bài đã lên: kiểm tra trên nền tảng trước. Lên rồi thì bấm \"Đã lên rồi\", chưa thì bấm \"Đăng lại\".";
  } else if (states.some(kdCanXuLy)) {
    note.textContent = "Lần đăng này chưa bấm Đăng nên chưa có bài: bấm \"Đăng lại\" được. Nếu bạn biết bài đã lên nền tảng rồi thì bấm \"Đã lên rồi\".";
  }
}

// Xử lý tay việc đăng bị kẹt (POST /api/dang/viec/{id}/dung): việc đang chạy thì đóng trình duyệt của nó (hàng đợi chạy tiếp, việc báo lỗi),
// việc còn chờ tới lượt thì gỡ khỏi hàng. Đã bấm Đăng thì bài có thể đã lên: dấu chuyển sang "cần kiểm tra".
async function kdDung(s) {
  const chay = s.viecTT !== "queued";
  if (!(await confirmDialog(chay
    ? `Đóng trình duyệt đang đăng lên ${s.ten}? Việc đăng sẽ báo lỗi và hàng đợi chạy tiếp. Nếu AutoReup đã bấm Đăng rồi thì bài có thể đã lên ${s.ten}: sau đó hãy kiểm tra trước khi đăng lại.`
    : `Huỷ việc đăng lên ${s.ten} đang chờ tới lượt?`, { title: chay ? "Dừng việc đăng?" : "Huỷ việc chờ?", ok: chay ? "Dừng việc này" : "Huỷ việc", danger: chay }))) return;
  try {
    const res = await fetch(`/api/dang/viec/${encodeURIComponent(s.viecId)}/dung`, { method: "POST" });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không dừng được");
    toast(chay ? "✓ Đã đóng trình duyệt, việc đăng sẽ báo lỗi trong giây lát" : "✓ Đã huỷ việc chờ");
  } catch (e) {
    toast(e.message || "Không dừng được");
  }
  loadLibrary();
}

// Ghi nhận thủ công video đã lên một nền tảng dù bộ đăng báo lỗi (POST /api/library/{id}/dang/da-dang): để lần sau không đăng trùng
async function kdDaLen(i, s) {
  if (!(await confirmDialog(`Ghi nhận video này ĐÃ đăng lên ${s.ten}? AutoReup sẽ không đăng lên ${s.ten} nữa. Chỉ bấm khi bạn đã thấy video trên ${s.ten}.`, { title: "Đã lên rồi?", ok: "Đã lên rồi" }))) return;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(i.id)}/dang/da-dang`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ nen_tang: s.nt }),
    });
    const d = await jsonOrEmpty(res);
    if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Không ghi nhận được");
    toast(`✓ Đã ghi nhận video đã lên ${s.ten}`);
  } catch (e) {
    toast(e.message || "Không ghi nhận được");
  }
  loadLibrary();
}
