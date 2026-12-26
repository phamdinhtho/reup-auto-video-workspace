// Xem kết quả ĐÃ LƯU của một công đoạn (GET /api/library/{mã}/stages/{khoá}/result, backend `xem_ket_qua_buoc`): lời gốc, bản dịch, bản tiếng,
// video đã dựng, ảnh bìa, bảng thông tin. Chỉ đọc, không chạy lại gì. Chữ từ server (lời thoại, bản dịch) chỉ hiện qua React (không dangerouslySetInnerHTML).
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { enc, get } from "@/lib/api";
import { dongHo, so } from "@/lib/format";
import { Dialog } from "@/components/ui/Dialog";
import { Button, Empty, ErrorBox, SkeletonRows } from "@/components/ui/core";

type Dong = [number, number, string];
type KetQua =
  | { kind: "empty"; message: string }
  | { kind: "cues"; lang?: string; lang_name?: string; by?: string; cues: Dong[] }
  | { kind: "translation"; source: Dong[]; langs: { code: string; name: string; texts: string[]; by?: string }[] }
  | { kind: "audio"; tracks: { code: string; name: string; url: string; note?: string }[] }
  | { kind: "video"; title?: string; url: string }
  | { kind: "image"; url: string }
  | { kind: "info"; rows: [string, string][] };

const MOI_LAN = 200; // số dòng hiện mỗi lần (video dài có vài nghìn dòng lời thoại)

function BangLoi({ dong, cotDich }: { dong: Dong[]; cotDich: { ten: string; chu: string[] }[] }) {
  const [hien, setHien] = useState(MOI_LAN);
  return (
    <div>
      <div className="max-h-[60vh] overflow-auto rounded-lg border border-line">
        <table className="w-full text-left text-[12.5px]">
          <thead className="sticky top-0 bg-surface-2 text-[11.5px] text-muted">
            <tr>
              <th className="w-16 px-2.5 py-1.5 font-medium">Mốc</th>
              <th className="px-2.5 py-1.5 font-medium">Lời gốc</th>
              {cotDich.map((c) => (
                <th key={c.ten} className="px-2.5 py-1.5 font-medium">
                  {c.ten}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {dong.slice(0, hien).map((d, i) => (
              <tr key={i} className="align-top">
                <td className="so px-2.5 py-1.5 text-subtle">{dongHo(d[0])}</td>
                <td className="px-2.5 py-1.5 text-muted">{d[2]}</td>
                {cotDich.map((c) => (
                  <td key={c.ten} className="px-2.5 py-1.5 text-fg">
                    {c.chu[i] ?? ""}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {dong.length > hien && (
        <div className="mt-2 flex items-center gap-2 text-[12px] text-muted">
          Đang hiện {so(hien)}/{so(dong.length)} dòng
          <Button size="xs" onClick={() => setHien((n) => n + MOI_LAN)}>
            Hiện thêm {MOI_LAN}
          </Button>
          <Button size="xs" variant="ghost" onClick={() => setHien(dong.length)}>
            Hiện hết
          </Button>
        </div>
      )}
    </div>
  );
}

function NoiDung({ kq }: { kq: KetQua }) {
  switch (kq.kind) {
    case "empty":
      return <Empty title="Chưa có kết quả">{kq.message}</Empty>;
    case "cues":
      return (
        <div className="space-y-2">
          <p className="text-[12.5px] text-muted">
            {so(kq.cues.length)} dòng{kq.lang_name ? ` · ${kq.lang_name}` : ""}
            {kq.by ? ` · nguồn: ${kq.by}` : ""}
          </p>
          <BangLoi dong={kq.cues} cotDich={[]} />
        </div>
      );
    case "translation":
      return (
        <div className="space-y-2">
          <p className="text-[12.5px] text-muted">
            {so(kq.source.length)} dòng · {kq.langs.map((l) => `${l.name}${l.by ? ` (dịch bằng ${l.by})` : ""}`).join(", ") || "chưa có bản dịch"}
          </p>
          <BangLoi dong={kq.source} cotDich={kq.langs.map((l) => ({ ten: l.name, chu: l.texts }))} />
        </div>
      );
    case "audio":
      return (
        <ul className="space-y-3">
          {kq.tracks.map((t) => (
            <li key={t.url} className="space-y-1.5">
              <div className="text-[13px] font-medium text-fg">{t.name}</div>
              <audio controls preload="none" src={t.url} className="w-full" />
              {t.note && <p className="text-[11.5px] text-subtle">{t.note}</p>}
            </li>
          ))}
        </ul>
      );
    case "video":
      return (
        <div className="space-y-2">
          {kq.title && <div className="text-[13px] font-medium text-fg">{kq.title}</div>}
          <video controls preload="metadata" src={kq.url} className="max-h-[65vh] w-full rounded-lg bg-black" />
        </div>
      );
    case "image":
      return <img src={kq.url} alt="Ảnh bìa" className="max-h-[65vh] rounded-lg border border-line" />;
    case "info":
      return (
        <table className="w-full text-[12.5px]">
          <tbody className="divide-y divide-line">
            {kq.rows.map(([k, v], i) => (
              <tr key={i} className="align-top">
                <td className="w-48 py-1.5 pr-3 text-muted">{k}</td>
                <td className="py-1.5 whitespace-pre-wrap text-fg">{v}</td>
              </tr>
            ))}
          </tbody>
        </table>
      );
    default:
      return <Empty title="Không hiện được kết quả này" />;
  }
}

/** Hộp xem kết quả của công đoạn `buoc` (khoá công đoạn) của video Kho `ma`; `buoc` null thì đóng. */
export function HopKetQuaBuoc({ ma, buoc, onClose }: { ma: string; buoc: { key: string; label: string } | null; onClose: () => void }) {
  const q = useQuery({
    queryKey: ["ket-qua-buoc", ma, buoc?.key],
    enabled: !!buoc,
    queryFn: ({ signal }) => get<KetQua>(`/api/library/${enc(ma)}/stages/${enc(buoc!.key)}/result`, signal),
    staleTime: 30_000,
  });
  return (
    <Dialog open={!!buoc} onClose={onClose} size="xl" title={buoc ? `Kết quả: ${buoc.label}` : ""} sub="Kết quả đã lưu của bước này, xem mà không phải chạy lại.">
      {q.isPending ? <SkeletonRows n={6} /> : q.isError ? <ErrorBox error={q.error} onRetry={() => q.refetch()} /> : q.data ? <NoiDung kq={q.data} /> : null}
    </Dialog>
  );
}
