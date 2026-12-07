// Kho → Link đã lưu: mọi video gốc đã lưu (kể cả đã xoá file), lọc Còn file / Đã xoá file / Loại bỏ, tìm, chọn nhiều,
// "Xoá file, giữ link" (GET /api/library/links, POST /api/library/links/xoa-file; máy chủ tự kiểm từng mã), port pages/library/links.js.
import { useDeferredValue, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Link2, Search } from "lucide-react";
import { get, post } from "@/lib/api";
import { saoChep } from "@/lib/clipboard";
import { dungLuong, so } from "@/lib/format";
import { Badge, Button, Card, Empty, ErrorBox, IconButton, Seg, SkeletonRows } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";
import type { Tone } from "@/components/ui/tone";

interface DongLink {
  id: string;
  tieu_de: string;
  tieu_de_vi: string;
  nen_tang: string;
  kenh: string;
  url: string;
  luu_luc: string;
  co_file: boolean;
  dung_luong: number;
  da_xoa: { luc?: string; ly_do?: string } | null;
  loai_bo: boolean;
  xu_ly: string;
  thanh_pham: number;
  /** lý do không xoá được file (đang xử lý...), rỗng = xoá được */
  khong_xoa: string;
  phan: string;
  da_chia: number;
}
type Loc = "tat_ca" | "con_file" | "da_xoa" | "loai_bo";
const XU_LY: Record<string, { nhan: string; tone: Tone }> = {
  none: { nhan: "Chưa xử lý", tone: "idle" },
  running: { nhan: "Đang xử lý", tone: "run" },
  paused: { nhan: "Tạm dừng", tone: "warn" },
  done: { nhan: "Đã xử lý", tone: "ok" },
  error: { nhan: "Lỗi xử lý", tone: "err" },
};
const ngay = (s?: string) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s || ""));
  return m ? `${m[3]}/${m[2]}/${m[1]}` : "";
};
const BUOC = 100;

export function LinkDaLuu() {
  const q = useQuery({ queryKey: ["kho-link"], queryFn: ({ signal }) => get<{ links: DongLink[] }>("/api/library/links", signal).then((d) => d.links ?? []), refetchInterval: 60_000 });
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [loc, setLoc] = useState<Loc>("tat_ca");
  const [tim, setTim] = useState("");
  const k = useDeferredValue(tim.trim().toLowerCase());
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [hien, setHien] = useState(BUOC);
  const ds = q.data ?? [];
  const dem = useMemo(
    () => ({
      tat_ca: ds.length,
      con_file: ds.filter((d) => d.co_file).length,
      da_xoa: ds.filter((d) => !d.co_file && !d.loai_bo).length,
      loai_bo: ds.filter((d) => d.loai_bo).length,
      bytes: ds.reduce((n, d) => n + (d.co_file ? d.dung_luong || 0 : 0), 0),
    }),
    [ds],
  );
  const loc2 = ds.filter((d) => {
    if (loc === "con_file" && !d.co_file) return false;
    if (loc === "da_xoa" && (d.co_file || d.loai_bo)) return false;
    if (loc === "loai_bo" && !d.loai_bo) return false;
    return !k || [d.tieu_de, d.tieu_de_vi, d.kenh, d.url, d.nen_tang].some((x) => String(x || "").toLowerCase().includes(k));
  });
  const chonDuoc = loc2.filter((d) => d.co_file && !d.khong_xoa);
  const daChon = ds.filter((d) => chon.has(d.id));

  const xoaFile = async (ids: string[]) => {
    const x = ds.filter((d) => ids.includes(d.id));
    if (!x.length) return;
    const chua = x.filter((d) => d.xu_ly !== "done").length;
    const ok = await confirm({
      title: "Xoá file, giữ link?",
      body:
        `Xoá file của ${x.length} video (lấy lại khoảng ${dungLuong(x.reduce((n, d) => n + (d.dung_luong || 0), 0))})? Link, lời gốc, bản dịch, các bước đã làm và thành phẩm được GIỮ: lần quét kênh hay lưu link sau sẽ bỏ qua các video này, không tải lại. File video đã xoá không khôi phục tại chỗ được.` +
        (chua ? ` Có ${chua} video chưa xử lý xong: không còn file thì quy trình sẽ không xử lý chúng nữa.` : ""),
      confirm: `Xoá file ${x.length} video`,
      cancel: "Thôi",
      danger: true,
    });
    if (!ok) return;
    try {
      const r = await post<{ xoa: number; giai_phong: number; bo_qua?: { ly_do: string }[] }>("/api/library/links/xoa-file", { item_ids: x.map((d) => d.id) });
      setChon(new Set());
      toast(`Đã xoá file ${r.xoa} video, lấy lại ${dungLuong(r.giai_phong)}${r.bo_qua?.length ? `; bỏ qua ${r.bo_qua.length}: ${r.bo_qua[0].ly_do}` : ""}`, "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["kho-link"] });
    qc.invalidateQueries({ queryKey: ["kho"] });
  };

  if (q.isPending) return <SkeletonRows n={6} />;
  if (q.isError) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          [dem.tat_ca, "link đã lưu"],
          [dem.con_file, `còn file · ${dungLuong(dem.bytes)}`],
          [dem.da_xoa, "đã xoá file, giữ link"],
          [dem.loai_bo, "loại bỏ"],
        ].map(([n, nhan]) => (
          <Card key={String(nhan)} className="px-4 py-3">
            <div className="so text-[20px] font-semibold">{so(n as number)}</div>
            <div className="text-[12px] text-subtle">{nhan}</div>
          </Card>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Seg
          value={loc}
          onChange={(v) => {
            setLoc(v);
            setHien(BUOC);
          }}
          items={[
            { value: "tat_ca", label: "Tất cả", count: dem.tat_ca },
            { value: "con_file", label: "Còn file", count: dem.con_file },
            { value: "da_xoa", label: "Đã xoá file", count: dem.da_xoa },
            { value: "loai_bo", label: "Loại bỏ", count: dem.loai_bo },
          ]}
        />
        <label className="relative ml-auto">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" />
          <input className="o-nhap-nho w-72 pl-8" placeholder="Tìm tên, kênh, link..." value={tim} onChange={(e) => setTim(e.target.value)} />
        </label>
      </div>
      {daChon.length > 0 && (
        <div className="sticky top-[60px] z-20 flex items-center gap-2 rounded-lg border border-accent/40 bg-surface px-3 py-2 text-[12.5px]">
          Đã chọn {daChon.length} video · {dungLuong(daChon.reduce((n, d) => n + (d.dung_luong || 0), 0))}
          <Button size="xs" variant="danger" className="ml-auto" onClick={() => xoaFile([...chon])}>
            Xoá file, giữ link
          </Button>
          <Button size="xs" variant="ghost" onClick={() => setChon(new Set())}>
            Bỏ chọn
          </Button>
        </div>
      )}
      <Card className="overflow-hidden">
        {!loc2.length ? (
          <Empty icon={<Link2 className="size-8" />} title={ds.length ? "Không có link nào khớp bộ lọc" : "Kho chưa có video nào lưu từ link"} />
        ) : (
          <table className="w-full table-fixed text-[12.5px]">
            <thead>
              <tr className="border-b border-line text-left text-[11px] tracking-[0.04em] text-subtle uppercase">
                <th className="w-9 px-3 py-2">
                  <input
                    type="checkbox"
                    className="accent-[var(--btn)]"
                    aria-label="Chọn tất cả video còn file đang hiện"
                    disabled={!chonDuoc.length}
                    checked={chonDuoc.length > 0 && chonDuoc.every((d) => chon.has(d.id))}
                    onChange={(e) => {
                      const x = new Set(chon);
                      for (const d of chonDuoc) if (e.target.checked) x.add(d.id);
                      else x.delete(d.id);
                      setChon(x);
                    }}
                  />
                </th>
                <th className="px-2 py-2 font-semibold">Video</th>
                <th className="w-[28%] px-2 py-2 font-semibold">Link</th>
                <th className="w-[150px] px-2 py-2 font-semibold">File</th>
                <th className="w-[150px] px-2 py-2 font-semibold">Xử lý</th>
                <th className="w-[92px] px-2 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {loc2.slice(0, hien).map((d) => {
                const xl = XU_LY[d.xu_ly] ?? { nhan: d.xu_ly, tone: "idle" as Tone };
                const url = /^https?:\/\//.test(d.url || "") ? d.url : "";
                return (
                  <tr key={d.id} className="align-top hover:bg-surface-2/60">
                    <td className="px-3 py-2.5">
                      <input
                        type="checkbox"
                        className="accent-[var(--btn)]"
                        checked={chon.has(d.id)}
                        disabled={!d.co_file || !!d.khong_xoa}
                        title={d.khong_xoa || "Chọn để xoá file, giữ link"}
                        onChange={(e) => {
                          const x = new Set(chon);
                          if (e.target.checked) x.add(d.id);
                          else x.delete(d.id);
                          setChon(x);
                        }}
                        aria-label={`Chọn ${d.tieu_de_vi || d.tieu_de}`}
                      />
                    </td>
                    <td className="px-2 py-2.5">
                      <div className="truncate font-medium" title={d.tieu_de_vi && d.tieu_de !== d.tieu_de_vi ? `Tên gốc: ${d.tieu_de}` : d.tieu_de}>
                        {d.tieu_de_vi || d.tieu_de || "(không có tên)"}
                      </div>
                      <div className="truncate text-[11.5px] text-subtle">
                        {[d.phan, d.da_chia ? `đã chia ${d.da_chia} phần` : "", d.nen_tang, d.kenh, d.luu_luc ? `lưu ${ngay(d.luu_luc)}` : ""].filter(Boolean).join(" · ")}
                      </div>
                    </td>
                    <td className="px-2 py-2.5">
                      {url ? (
                        <div className="flex items-center gap-1">
                          <a href={url} target="_blank" rel="noreferrer" title={url} className="min-w-0 flex-1 truncate text-accent hover:underline">
                            {url.replace(/^https?:\/\/(www\.)?/, "")}
                          </a>
                          <IconButton label="Sao chép link" onClick={async () => toast((await saoChep(url)) ? "Đã sao chép link" : "Không sao chép được (trình duyệt chặn)", "info")}>
                            <Copy className="size-3.5" />
                          </IconButton>
                        </div>
                      ) : (
                        <span className="text-subtle">Không có link</span>
                      )}
                    </td>
                    <td className="px-2 py-2.5">
                      {d.co_file ? <Badge tone="ok">Còn file</Badge> : <Badge tone="idle">{d.loai_bo ? "Loại bỏ" : "Đã xoá file"}</Badge>}
                      <div className="mt-0.5 truncate text-[11.5px] text-subtle">{d.co_file ? dungLuong(d.dung_luong) : [d.da_xoa?.ly_do, ngay(d.da_xoa?.luc)].filter(Boolean).join(" · ")}</div>
                    </td>
                    <td className="px-2 py-2.5">
                      <Badge tone={xl.tone}>{xl.nhan}</Badge>
                      {d.thanh_pham > 0 && <div className="mt-0.5 text-[11.5px] text-subtle">{d.thanh_pham} thành phẩm</div>}
                    </td>
                    <td className="px-2 py-2.5 text-right">
                      {d.co_file && (
                        <Button size="xs" disabled={!!d.khong_xoa} title={d.khong_xoa || "Xoá file video, giữ link (không tải lại ở lần quét sau)"} onClick={() => xoaFile([d.id])}>
                          Xoá file
                        </Button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>
      {loc2.length > hien && (
        <div className="text-center">
          <Button onClick={() => setHien((n) => n + 200)}>Xem thêm (còn {so(loc2.length - hien)} link)</Button>
        </div>
      )}
    </div>
  );
}
