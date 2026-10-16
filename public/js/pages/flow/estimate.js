// Ước tính thời gian trước khi chạy hàng đợi (POST /api/library/estimate): server học từ các lần chạy thật trên máy này.
const wfEst = { timer: null, seq: 0 };
const WF_EST_DELAY = 300;   // ms: gom nhiều lần tick/đổi ngôn ngữ liên tiếp thành một lần hỏi

// 135 phút -> "2 giờ 15 phút"; dưới 1 phút -> "dưới 1 phút"
function wfEstText(sec) {
  const min = Math.round(sec / 60);
  if (min < 1) return "dưới 1 phút";
  const h = Math.floor(min / 60), m = min % 60;
  return h ? `${h} giờ${m ? ` ${m} phút` : ""}` : `${m} phút`;
}

// ids rỗng: không có hàng đợi để ước tính, ẩn dòng ước tính
function wfEstimate(ids) {
  clearTimeout(wfEst.timer);
  const box = $("wf-bar-est");
  const seq = ++wfEst.seq;
  if (!ids.length) { box.textContent = ""; return; }
  wfEst.timer = setTimeout(async () => {
    const langs = Math.max(1, [...$("wf-langs").querySelectorAll("input:checked")].length);
    try {
      const res = await fetch("/api/library/estimate", { method: "POST", headers: { "Content-Type": "application/json" },
                                                         body: JSON.stringify({ item_ids: ids, langs }) });
      const d = await jsonOrEmpty(res);
      if (seq !== wfEst.seq) return;                 // đã đổi lựa chọn trong lúc chờ
      if (!res.ok || !d.items || !d.items.length) { box.textContent = ""; return; }
      const asr = d.asr ? `, nhận dạng giọng nói ~${wfEstText(d.asr)}` : "";
      const basis = d.learned ? `theo ${d.samples.job} lần chạy trước trên máy này` : "ước tính ban đầu, chính xác hơn sau vài lần chạy";
      box.textContent = `Ước tính ≈ ${wfEstText(d.total)} cho ${d.items.length} video × ${langs} ngôn ngữ${asr} (${basis}).`;
    } catch {
      if (seq === wfEst.seq) box.textContent = "";
    }
  }, WF_EST_DELAY);
}

$("wf-langs").addEventListener("change", () => wfSyncRunLabel());
