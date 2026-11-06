// Trạng thái ĐĂNG BẰNG TRÌNH DUYỆT của một thành phẩm, dùng chung cho trang Kho (pages/library/dang-bai.js: huy hiệu, hộp xem video, nút Đăng lại)
// và trang Nơi đăng (pages/noi-dang.js: bảng "Thành phẩm cần xử lý" cho biết kênh nào lỗi hoặc cần đăng lại). Chỉ có hằng số và hàm TÍNH, không đụng DOM,
// để hai trang luôn hiểu giống nhau và kiểm tra riêng được (backend/services/tu_dong_hoa/dang_trinh_duyet.py).
// Dữ liệu lấy từ hai nơi: `publish` của mục Kho (targets = nơi cần đăng, dang = nơi đã có, error = lỗi gần nhất kèm tên nền tảng) và GET /api/dang
// (`viec`: các việc đang xếp hàng/chạy/lỗi, chỉ nằm trong bộ nhớ server).
const KD_TEN = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
const KD_TREO_PHUT = 20;    // việc đang chạy quá ngần này phút thì báo "có thể đang treo" (bộ đăng tự bỏ cuộc sau tối đa 60 phút)
const KD_MOI_GIAY = 20;     // vừa xếp hàng mà việc chưa kịp hiện trong danh sách thì chưa coi là "không có việc nào chạy"
const KD_BADGE = { done: "done", running: "running", stuck: "paused", error: "error", missing: "paused", check: "paused" };   // khớp .flow-badge[data-state]
// việc đăng của server (lần hỏi gần nhất), còn việc đang xếp hàng/chạy không, và mã các video vừa bấm "Đăng lại" ở nơi ĐÃ đăng (video đã đăng đủ
// thì `kdSync` không tự hỏi server, nên phải nhớ để còn thấy tiến độ việc đăng lại)
// `dich`: danh sách nơi đăng đã lưu (GET /api/dang) để biết TÊN kênh của mỗi bài; `kenhBai[link]`: tên kênh thật của bài YouTube cũ do YouTube trả (xem kdKenhBai).
const kd = { viec: [], dich: [], live: false, theoDoi: new Set(), kenhBai: {} };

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
// Mỗi nơi còn có `kenhId` (mã nơi đăng đã định, "" nếu chưa ghi: bài đăng trước 02/11/2026) và `kenh` (TÊN kênh/page trong `dsDich`, "" nếu không biết).
function kdStates(i, viec = kd.viec, now = Date.now() / 1000, dsDich = kd.dich) {
  if (!kdQuaTrinhDuyet(i)) return [];
  const p = i.publish;
  const da = p.dang || {};
  const targets = [...new Set([...(p.targets || []), ...Object.keys(da)])];
  const moi = p.status === "sent" && now - Date.parse(p.sent_at) / 1000 < KD_MOI_GIAY;
  const tinh = (nt) => {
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
    const loi = p.error && p.error.startsWith(tienTo) ? p.error.slice(tienTo.length) : (v && v.trang_thai === "error" ? v.loi : "");
    if (loi) return bam ? out("check", "cần kiểm tra", loi) : out("error", "lỗi", loi);
    if (moi) return out("running", "chờ tới lượt", "Vừa xếp hàng đăng.", { live: true });
    const bo = p.status === "sent" || p.status === "partial";    // dấu còn "đang đăng" mà không có việc nào chạy: việc đã mất (vd. AutoReup khởi động lại)
    if (bam) return out("check", "cần kiểm tra", `AutoReup đã bấm Đăng lên ${ten} nhưng chưa xác nhận được bài đã lên (việc bị dừng giữa chừng).`);
    return out("missing", "chưa đăng", bo ? `Chưa đăng lên ${ten} và không thấy việc nào đang chạy (AutoReup có thể đã khởi động lại giữa chừng).` : `Chưa đăng lên ${ten}.`);
  };
  return targets.map((nt) => {
    const kenhId = kdNoiDinh(i, nt, dsDich) || "";
    const d = dsDich.find((x) => x.id === kenhId);
    return { ...tinh(nt), kenhId, kenh: d ? d.ten : "" };
  });
}

// Avatar của một nơi đăng (ảnh chụp lúc lấy thông tin, GET /api/dang/anh/{mã}); chưa có thì hiện chữ cái đầu của tên. `x` = một phần tử của GET /api/dang `dich`.
function dangLogo(x, size = 28) {
  const box = document.createElement("span");
  box.className = "dang-logo";
  box.style.width = box.style.height = `${size}px`;
  if (x.anh_luc) {
    const img = document.createElement("img");
    img.src = `/api/dang/anh/${x.id}?v=${x.anh_luc}`;
    img.alt = "";
    img.width = img.height = size;
    box.appendChild(img);
  } else {
    box.textContent = (x.ten || "?").trim().charAt(0).toUpperCase();
  }
  return box;
}
