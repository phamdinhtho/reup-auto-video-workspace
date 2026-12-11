// Dán nhiều link để lưu vào Kho (POST /api/library/batch, tối đa 50 link mỗi lần), port pages/library/add.js.
// Link cách nhau bằng dòng mới hoặc dấu cách; riêng link tải trực tiếp của CDN Bilibili được kèm tiêu đề sau link trên cùng dòng
// ("<link> <tiêu đề>", máy chủ nhận qua allowlist chặt). Link lỗi giữ lại trong ô để sửa, link đã nhận thì xoá khỏi ô.
// Ô "Quy trình xử lý" (29/11/2026, người dùng: "chỗ này thêm chọn Quy trình"): video lưu MỚI được gán vào quy trình đã chọn (`workflow_id`, như "Chuyển
// vào quy trình" ở thẻ video); để trống = quy trình nào có nguồn khớp kênh sẽ tự lấy. Nhớ lựa chọn lần trước ở localStorage.
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { post } from "@/lib/api";
import { useQuyTrinhNhe } from "@/api/queries";
import { Button, Field } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { Badge } from "@/components/ui/core";

const TOI_DA = 50; // khớp BATCH_MAX ở backend/kho_video/services/kho.py
const KHOA_QT = "autoreup-web-them-link-quy-trinh";
const LINK_CDN = /^https:\/\/[^/\s]*(?:bilivideo\.(?:com|cn)|akamaized\.net)\//i;

function tachLink(text: string): string[] {
  const out: string[] = [];
  const da = new Set<string>();
  const them = (dong: string, url: string) => {
    if (!da.has(url)) {
      da.add(url);
      out.push(dong);
    }
  };
  for (const raw of text.split(/\r?\n/)) {
    const tu = raw.trim().split(/\s+/).filter(Boolean);
    const urls = tu.filter((t) => /^https?:\/\//i.test(t));
    if (!urls.length) continue;
    if (urls.length === 1 && tu[0] === urls[0] && LINK_CDN.test(urls[0])) them(tu.join(" "), urls[0]);
    else for (const u of urls) them(u, u);
  }
  return out;
}

interface KetQua {
  url: string;
  title?: string;
  status: "started" | "exists" | "error" | string;
  error?: string;
  excluded?: boolean;
  /** phần Bilibili máy đã bỏ vì trùng nội dung với phần đã có (dán link có ?p=N để lấy) */
  trung_noi_dung?: boolean;
}

export function ThemLink({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [o, setO] = useState("");
  const [ban, setBan] = useState(false);
  const [ghiChu, setGhiChu] = useState("");
  const [kq, setKq] = useState<KetQua[]>([]);
  const dsQt = useQuyTrinhNhe(open);
  const [qt, setQt] = useState(() => localStorage.getItem(KHOA_QT) ?? "");
  // quy trình đã nhớ mà không còn (đã xoá) thì về "theo nguồn"
  useEffect(() => {
    if (qt && dsQt.data && !dsQt.data.some((w) => w.id === qt)) setQt("");
  }, [qt, dsQt.data]);
  const chonQt = (id: string) => {
    setQt(id);
    if (id) localStorage.setItem(KHOA_QT, id);
    else localStorage.removeItem(KHOA_QT);
  };
  const tenQt = dsQt.data?.find((w) => w.id === qt)?.name;
  const gui = async () => {
    const tatCa = tachLink(o);
    setKq([]);
    if (!tatCa.length) return setGhiChu("Chưa có link nào (link phải bắt đầu bằng http:// hoặc https://).");
    const ds = tatCa.slice(0, TOI_DA);
    setBan(true);
    setGhiChu("Đang gửi...");
    try {
      const d = await post<{ results?: KetQua[] }>("/api/library/batch", { urls: ds, ...(qt ? { workflow_id: qt } : {}) });
      const r = d.results ?? [];
      setKq(r);
      const n = (s: string) => r.filter((x) => x.status === s).length;
      const bits = [`${n("started")} đang lưu${qt && n("started") && tenQt ? ` vào quy trình «${tenQt}»` : ""}`, `${n("exists")} đã có`];
      if (n("error")) bits.push(`${n("error")} lỗi`);
      if (tatCa.length > TOI_DA) bits.push(`còn ${tatCa.length - TOI_DA} link vượt quá ${TOI_DA} (gửi lượt sau)`);
      setGhiChu(
        bits.join(" · ") +
          (n("started") ? ". Video được lưu lần lượt; xem ở tab Video gốc khi xong." : ".") +
          (qt && n("exists") ? " Video đã có trong Kho giữ quy trình cũ; muốn đổi thì dùng «Chuyển vào quy trình» ở thẻ video." : ""),
      );
      const loi = new Set(r.filter((x) => x.status === "error").map((x) => x.url));
      setO([...ds.filter((dong) => loi.has(dong.split(/\s+/)[0])), ...tatCa.slice(TOI_DA)].join("\n"));
      qc.invalidateQueries({ queryKey: ["kho"] });
    } catch (e) {
      setGhiChu(e instanceof Error ? e.message : String(e));
    }
    setBan(false);
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      size="lg"
      sticky={!!o.trim()}
      title="Thêm video vào Kho bằng link"
      sub="Link trang video YouTube, TikTok, Facebook, Douyin, Bilibili. Mỗi lần tối đa 50 link; link đã có hoặc đã loại bỏ thì bỏ qua."
      footer={
        <>
          <span className="mr-auto text-[12px] text-subtle">{tachLink(o).length} link</span>
          <Button variant="ghost" onClick={onClose}>
            Đóng
          </Button>
          <Button variant="primary" loading={ban} disabled={!o.trim()} onClick={gui}>
            Lưu vào Kho
          </Button>
        </>
      }
    >
      <textarea
        className="o-nhap h-44 resize-y py-2 font-mono text-[12px]"
        value={o}
        onChange={(e) => setO(e.target.value)}
        placeholder={"https://www.bilibili.com/video/BV...\nhttps://www.youtube.com/watch?v=...\nhttps://upos-...bilivideo.com/upgcxcode/....mp4 Tiêu đề video (link tải trực tiếp kèm tiêu đề)"}
        spellCheck={false}
      />
      <p className="mt-1.5 text-[12px] text-subtle">
        Bilibili nhiều phần: link thường lấy mọi phần (bỏ phần trùng nội dung với video đã có); link có <code className="font-mono">?p=N</code> chỉ lấy đúng phần đó.
      </p>
      <Field
        className="mt-3"
        label="Quy trình xử lý"
        hint={qt ? "Video lưu mới chỉ do quy trình này xử lý (bất kể kênh có trong nguồn của nó không)." : "Quy trình nào có nguồn khớp kênh của video sẽ tự lấy video."}
      >
        <select className="o-nhap" value={qt} onChange={(e) => chonQt(e.target.value)} disabled={ban} aria-label="Quy trình xử lý video lưu mới">
          <option value="">Theo nguồn của quy trình (không gán)</option>
          {(dsQt.data ?? []).map((w) => (
            <option key={w.id} value={w.id}>
              {w.name || w.id} · {w.mode === "original" ? "giữ video gốc" : "dịch & lồng tiếng"}
            </option>
          ))}
        </select>
      </Field>
      {ghiChu && <p className="mt-2 text-[12.5px] text-muted">{ghiChu}</p>}
      {kq.length > 0 && (
        <ul className="mt-2 divide-y divide-line rounded-lg border border-line">
          {kq.map((r) => (
            <li key={r.url} className="flex items-center gap-3 px-3 py-2 text-[12.5px]">
              <span className="min-w-0 flex-1 truncate" title={r.url}>
                {r.title || r.url}
              </span>
              {r.status === "error" ? (
                <span className="max-w-[50%] truncate text-err" title={r.error}>
                  {r.error || "Lỗi"}
                </span>
              ) : r.status === "exists" ? (
                r.trung_noi_dung ? (
                  <Badge tone="warn" title="Phần này trùng nội dung với phần đã có trong Kho (video đăng lại). Muốn lấy: dán link của nó có ?p=N">
                    Trùng nội dung, không lưu
                  </Badge>
                ) : (
                  <Badge tone={r.excluded ? "warn" : "idle"}>{r.excluded ? "Đã loại bỏ, không lưu lại" : "Đã có trong Kho"}</Badge>
                )
              ) : (
                <Badge tone="run" dot>
                  Đã vào hàng lưu
                </Badge>
              )}
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  );
}
