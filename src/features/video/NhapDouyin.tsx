// Khám phá Douyin qua dấu trang, port pages/douyin-import.js: Douyin đòi captcha với trình duyệt do chương trình điều khiển nên AutoReup
// không tự tìm được. Người dùng tìm trong Edge thường của mình, bấm dấu trang "Lấy từ Douyin" để chép danh sách video vào bộ nhớ tạm,
// rồi dán ở đây. Không có yêu cầu nào từ Douyin tới AutoReup (không vướng CORS / CSP); dữ liệu dán vào là dữ liệu KHÔNG tin cậy:
// `docDouyin` kiểm từng trường, link video luôn tự dựng từ mã số, ảnh chỉ nhận https trên host ảnh của Douyin, chữ chỉ hiện qua React.
import { useEffect, useRef, useState } from "react";
import { Bookmark, ClipboardPaste, Copy } from "lucide-react";
import { Button } from "@/components/ui/core";
import { useToast } from "@/components/ui/feedback";
import type { VideoThe } from "./kho-luu";

const TOI_DA = 200;
const HOST_ANH = ["douyinpic.com", "byteimg.com", "douyinstatic.com"];

// Mã chạy TRONG trang Douyin (đóng gói thành dấu trang): chuỗi cố định (không lấy Function.toString vì bản build bị rút gọn / đổi tên),
// không dùng biến ngoài, mọi câu lệnh kết thúc bằng dấu chấm phẩy để gộp một dòng. Tên lớp CSS của Douyin bị mã hoá và đổi liên tục
// nên đọc theo nội dung chữ của từng thẻ: [Hợp tập] thời lượng, lượt thích, tiêu đề, @kênh, thời điểm đăng. Giống hệt douyinGrab của bản cũ.
const MA_LAY = `function () {
  var num = function (s) { var n = parseFloat(String(s).replace(/,/g, "")); if (isNaN(n)) return null; return Math.round(n * (/[万wW]$/.test(s) ? 1e4 : /亿$/.test(s) ? 1e8 : 1)); };
  var secs = function (s) { return s.split(":").reduce(function (t, p) { return t * 60 + Number(p); }, 0); };
  var items = [];
  var seen = {};
  var lis = document.querySelectorAll("li");
  for (var i = 0; i < lis.length; i++) {
    var a = lis[i].querySelector('a[href*="/video/"]');
    var m = a && (a.getAttribute("href") || "").match(/\\/video\\/(\\d+)/);
    if (!m || seen[m[1]]) continue;
    seen[m[1]] = 1;
    var lines = (lis[i].innerText || "").split("\\n").map(function (s) { return s.trim(); }).filter(Boolean);
    var last = lines[lines.length - 1] || "";
    var age = lines.length > 3 && last.charAt(0) !== "@" && last.length < 14 && /(前|天|\\d-\\d)/.test(last) ? lines.pop() : "";
    var dur = "";
    var likes = "";
    var channel = "";
    var title = "";
    lines.forEach(function (s) {
      if (!dur && /^\\d{1,2}(:\\d{2}){1,2}$/.test(s)) dur = s;
      else if (dur && !likes && /^[\\d.,]+[万亿wW]?$/.test(s)) likes = s;
      else if (!channel && s.charAt(0) === "@") channel = s.slice(1);
      else if (!title && s !== "合集" && s.length > 1) title = s;
    });
    var img = lis[i].querySelector("img");
    items.push({ id: m[1], title: title, channel: channel, duration: dur ? secs(dur) : null, like_count: likes ? num(likes) : null, age: age, thumbnail: img ? img.src : "" });
  }
  var q = "";
  try { q = decodeURIComponent((location.pathname.match(/\\/search\\/([^/]+)/) || [])[1] || ""); } catch (e) {}
  var text = JSON.stringify({ autoreup: "douyin", v: 1, q: q, items: items });
  var say = function (msg, bad) {
    var d = document.createElement("div");
    d.textContent = msg;
    d.style.cssText = "position:fixed;z-index:2147483647;top:16px;left:50%;transform:translateX(-50%);padding:12px 18px;border-radius:8px;font:14px sans-serif;color:#fff;background:" + (bad ? "#c0392b" : "#1f8a4c");
    document.body.appendChild(d);
    setTimeout(function () { d.remove(); }, 6000);
  };
  if (!items.length) { say("AutoReup: không thấy video nào. Hãy mở trang kết quả tìm kiếm Douyin (tab Video) rồi bấm lại.", true); return text; }
  var ok = "AutoReup: đã sao chép " + items.length + " video. Quay lại AutoReup và bấm Dán.";
  var fallback = function () {
    var t = document.createElement("textarea");
    t.value = text;
    t.style.cssText = "position:fixed;z-index:2147483647;top:70px;left:50%;transform:translateX(-50%);width:420px;height:80px";
    document.body.appendChild(t);
    t.select();
    var done = false;
    try { done = document.execCommand("copy"); } catch (e) {}
    if (done) { t.remove(); say(ok); } else { say("AutoReup: bấm Ctrl+C trong ô vừa hiện để sao chép " + items.length + " video.", true); t.onblur = function () { t.remove(); }; }
  };
  try { navigator.clipboard.writeText(text).then(function () { say(ok); }, fallback); } catch (e) { fallback(); }
  return text;
}`;

/** Mã dấu trang: gộp về một dòng, bọc void để trang Douyin không bị điều hướng. */
export const dauTrangDouyin = () => "javascript:" + encodeURIComponent("void((" + MA_LAY.replace(/\s*\n\s*/g, " ") + ")());");

const anhHopLe = (url: unknown) => {
  try {
    const u = new URL(String(url));
    return u.protocol === "https:" && HOST_ANH.some((h) => u.hostname === h || u.hostname.endsWith("." + h));
  } catch {
    return false;
  }
};
const demGon = (n: number) =>
  n >= 1e8 ? `${(n / 1e8).toFixed(1).replace(/\.0$/, "")} trăm triệu` : n >= 1e6 ? `${(n / 1e6).toFixed(1).replace(/\.0$/, "")} triệu` : n >= 1e3 ? `${(n / 1e3).toFixed(1).replace(/\.0$/, "")}K` : String(n);

/** Kiểm văn bản dán vào, đổi sang dạng thẻ video của Khám phá. Ném Error (tiếng Việt) khi không đúng. */
export function docDouyin(text: string): { q: string; items: VideoThe[] } {
  let data: { autoreup?: string; q?: unknown; items?: unknown[] } | null = null;
  try {
    data = JSON.parse(String(text || "").trim());
  } catch {
    data = null;
  }
  if (!data || data.autoreup !== "douyin" || !Array.isArray(data.items)) throw new Error('Nội dung dán vào không phải danh sách từ dấu trang "Lấy từ Douyin".');
  const chu = (v: unknown, max: number) => (typeof v === "string" ? v.slice(0, max) : "");
  const so = (v: unknown, max: number) => (typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= max ? Math.round(v) : null);
  const items: VideoThe[] = [];
  const da = new Set<string>();
  for (const raw of data.items.slice(0, TOI_DA)) {
    const r = (raw ?? {}) as Record<string, unknown>;
    const id = typeof r.id === "string" && /^\d{6,25}$/.test(r.id) ? r.id : null;
    if (!id || da.has(id)) continue;
    da.add(id);
    const thich = so(r.like_count, 1e12);
    items.push({
      id,
      title: chu(r.title, 300),
      channel: chu(r.channel, 100),
      duration: so(r.duration, 86400),
      thumbnail: anhHopLe(r.thumbnail) ? String(r.thumbnail) : "",
      url: `https://www.douyin.com/video/${id}`,
      extra: [thich == null ? "" : `${demGon(thich)} thích`, chu(r.age, 20)].filter(Boolean).join(" · "),
    });
  }
  if (!items.length) throw new Error("Danh sách trống: hãy mở trang kết quả tìm kiếm Douyin (tab Video) rồi bấm dấu trang.");
  return { q: chu(data.q, 100), items };
}

export function NhapDouyin({ onNhan }: { onNhan: (q: string, items: VideoThe[]) => void }) {
  const toast = useToast();
  const nut = useRef<HTMLAnchorElement>(null);
  const o = useRef<HTMLTextAreaElement>(null);
  const [ghiChu, setGhiChu] = useState("");
  // React 19 chặn href "javascript:" trong JSX: gắn thẳng vào DOM (mã do chính ứng dụng dựng, không lấy từ dữ liệu ngoài)
  useEffect(() => {
    nut.current?.setAttribute("href", dauTrangDouyin());
  }, []);
  const nhan = (text: string) => {
    try {
      const d = docDouyin(text);
      onNhan(d.q, d.items);
      setGhiChu(`Đã nhận ${d.items.length} video từ Douyin${d.q ? ` (từ khoá: ${d.q})` : ""}.`);
      if (o.current) o.current.value = "";
    } catch (e) {
      setGhiChu(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <div className="space-y-2.5 rounded-lg border border-dashed border-line p-3.5 text-[12.5px]">
      <p className="text-muted">
        Douyin chặn trình duyệt do chương trình điều khiển, nên lấy video bằng dấu trang: <b className="text-fg">1.</b> kéo nút bên dưới lên thanh dấu trang (Ctrl+Shift+B để hiện thanh),{" "}
        <b className="text-fg">2.</b> tìm trên Douyin (đã mở ở tab mới) và bấm dấu trang khi đang ở trang kết quả, <b className="text-fg">3.</b> quay lại đây bấm Dán.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <a
          ref={nut}
          draggable
          onClick={(e) => {
            e.preventDefault();
            toast("Kéo nút này lên thanh dấu trang, rồi bấm nó khi đang ở trang tìm kiếm Douyin.", "info");
          }}
          className="inline-flex h-8 cursor-grab items-center gap-1.5 rounded-lg border border-accent/50 bg-accent-soft px-3 font-medium text-accent-fg"
          title="Kéo lên thanh dấu trang"
        >
          <Bookmark className="size-3.5" /> Lấy từ Douyin
        </a>
        <Button
          icon={<Copy className="size-3.5" />}
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(dauTrangDouyin());
              setGhiChu("Đã sao chép mã. Tạo một dấu trang mới, dán mã này vào ô địa chỉ (URL) của nó.");
            } catch {
              setGhiChu('Trình duyệt không cho sao chép tự động; hãy kéo nút "Lấy từ Douyin" lên thanh dấu trang.');
            }
          }}
        >
          Sao chép mã dấu trang
        </Button>
        <Button
          variant="primary"
          icon={<ClipboardPaste className="size-3.5" />}
          onClick={async () => {
            try {
              nhan(await navigator.clipboard.readText());
            } catch {
              setGhiChu("Trình duyệt chưa cho đọc bộ nhớ tạm: hãy dán (Ctrl+V) vào ô bên cạnh.");
              o.current?.focus();
            }
          }}
        >
          Dán danh sách
        </Button>
        <textarea
          ref={o}
          rows={1}
          className="o-nhap-nho h-8 min-w-0 flex-1 resize-none py-1.5"
          placeholder="...hoặc dán (Ctrl+V) vào đây"
          onPaste={(e) => {
            e.preventDefault();
            nhan(e.clipboardData.getData("text") || "");
          }}
        />
      </div>
      {ghiChu && <p className="text-muted">{ghiChu}</p>}
    </div>
  );
}
