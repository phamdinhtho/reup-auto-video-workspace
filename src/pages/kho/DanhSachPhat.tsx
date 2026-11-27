// Kho → Danh sách phát: series nhiều phần (Phần 1, Phần 2...) gom theo kênh nguồn, port pages/library/series.js.
// GET /api/series, đổi tên PATCH /api/series/{id}, xoá DELETE (chỉ xoá danh sách phần, không xoá video), quét Kho POST /api/series/quet.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ListVideo, ScanSearch } from "lucide-react";
import { api, del, enc, get, post } from "@/lib/api";
import { Button, Card, Empty, ErrorBox, SkeletonRows, Tag } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";

interface Phan {
  so_phan: number;
  /** "Phần 3", hoặc "Phần 1 (2/4)" cho mảnh đã chia của video Bilibili nhiều phần (server mới có; bản cũ chỉ có so_phan). */
  nhan?: string;
  /** Số phần để tính phần còn thiếu (mảnh của phần p thì là p). */
  p?: number;
  muc_id: string;
  ten_goc: string;
  ten_moi: string;
  con_trong_kho: boolean;
}
interface Series {
  id: string;
  ten: string;
  ten_goc: string;
  tao_luc: string;
  phan: Phan[];
}
interface KenhSeries {
  kenh: string;
  nen_tang: string;
  ten_kenh: string;
  series: Series[];
}

/** Số phần còn thiếu giữa 1 và phần lớn nhất (có Phần 1, 3, 4 thì thiếu 2): chỉ để nhắc. */
function thieu(phan: Phan[]) {
  const co = new Set(phan.map((p) => p.p ?? p.so_phan));
  const max = Math.max(0, ...co);
  const out: number[] = [];
  for (let n = 1; n < max && out.length < 8; n++) if (!co.has(n)) out.push(n);
  return out;
}

export function useSeries() {
  return useQuery({ queryKey: ["series"], queryFn: ({ signal }) => get<{ kenh: KenhSeries[] }>("/api/series", signal).then((d) => d.kenh ?? []), staleTime: 30_000 });
}

export function DanhSachPhat({ onMo }: { onMo: (id: string) => void }) {
  const sr = useSeries();
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [sua, setSua] = useState<{ id: string; ten: string } | null>(null);
  const [quet, setQuet] = useState("");
  const [dangQuet, setDangQuet] = useState(false);
  const lamMoi = () => qc.invalidateQueries({ queryKey: ["series"] });

  const doiTen = async () => {
    if (!sua) return;
    const ten = sua.ten.trim();
    if (!ten) return toast("Tên series không được để trống.", "err");
    try {
      await api(`/api/series/${enc(sua.id)}`, { method: "PATCH", json: { ten } });
      toast("Đã đổi tên series. Các phần viết sau sẽ dùng tên mới.", "ok");
      setSua(null);
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    lamMoi();
  };
  const xoa = async (s: Series) => {
    const ok = await confirm({
      title: "Xoá series?",
      body: `Xoá series "${s.ten}" (${s.phan.length} phần)? SẼ XOÁ: danh sách phần và tên series trong AutoReup. GIỮ NGUYÊN: các video trong Kho và tên mới đã ghi cho từng video. Phần kế tiếp của truyện này sẽ mở một series mới.`,
      confirm: "Xoá series",
      danger: true,
    });
    if (!ok) return;
    try {
      await del(`/api/series/${enc(s.id)}`);
      toast("Đã xoá series", "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    lamMoi();
  };
  const quetKho = async () => {
    setDangQuet(true);
    setQuet("Đang quét Kho...");
    try {
      const d = await post<{ quet: number; co_so_phan: number; da_ghi: number; series_moi: number; phan_moi: number; chua_viet_ten?: number; loi?: number }>("/api/series/quet");
      setQuet(
        `Đã quét ${d.quet} mục: ${d.co_so_phan} video có số phần, ghi ${d.da_ghi} video (${d.series_moi} series mới, ${d.phan_moi} phần mới)` +
          (d.chua_viet_ten ? `; ${d.chua_viet_ten} video có số phần nhưng chưa viết lại tên (quy trình chạy tới sẽ tự ghi)` : "") +
          (d.loi ? `; ${d.loi} video lỗi` : "") +
          ".",
      );
    } catch (e) {
      setQuet("");
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setDangQuet(false);
    lamMoi();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-[12.5px] text-muted">Series nhiều phần gom theo kênh nguồn. Bấm một phần để mở video đó.</p>
        <Button className="ml-auto" icon={<ScanSearch className="size-3.5" />} loading={dangQuet} onClick={quetKho} title="Duyệt video gốc có số phần trong tên gốc và đã được viết lại tên rồi ghi vào series">
          Quét Kho tìm series
        </Button>
      </div>
      {quet && <p className="text-[12.5px] text-muted">{quet}</p>}
      {sr.isPending ? (
        <SkeletonRows n={4} />
      ) : sr.isError ? (
        <ErrorBox error={sr.error} onRetry={() => sr.refetch()} />
      ) : !sr.data.length ? (
        <Card>
          <Empty icon={<ListVideo className="size-8" />} title="Chưa có series nào">
            Khi quy trình viết lại tên cho video có số phần trong tên gốc (Phần 1, Part 2, Tập 3, 第4集...), series sẽ hiện ở đây.
          </Empty>
        </Card>
      ) : (
        sr.data.map((k) => (
          <Card key={k.kenh}>
            <div className="flex items-center gap-2 border-b border-line px-4 py-3">
              <Tag>{k.nen_tang || "Nguồn"}</Tag>
              <b className="text-[13.5px]">{k.ten_kenh || "(không rõ kênh)"}</b>
              <span className="text-[12px] text-subtle">{k.series.length} series</span>
            </div>
            <ul className="divide-y divide-line">
              {k.series.map((s) => {
                const th = thieu(s.phan);
                return (
                  <li key={s.id} className="flex items-start gap-4 px-4 py-3">
                    <div className="min-w-0 flex-1 space-y-1.5">
                      {sua?.id === s.id ? (
                        <div className="flex gap-2">
                          <input
                            autoFocus
                            className="o-nhap-nho flex-1"
                            maxLength={100}
                            value={sua.ten}
                            onChange={(e) => setSua({ ...sua, ten: e.target.value })}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") doiTen();
                              else if (e.key === "Escape") setSua(null);
                            }}
                            aria-label="Tên series"
                          />
                          <Button size="xs" variant="primary" onClick={doiTen}>
                            Lưu
                          </Button>
                          <Button size="xs" variant="ghost" onClick={() => setSua(null)}>
                            Huỷ
                          </Button>
                        </div>
                      ) : (
                        <b className="block text-[13px]">{s.ten}</b>
                      )}
                      {s.ten_goc && <p className="text-[11.5px] text-subtle">{s.ten_goc.startsWith("chia:") ? "Các phần của một video dài đã chia tự động" : s.ten_goc.startsWith("bili:") ? `Các phần của video Bilibili nhiều phần ${s.ten_goc.slice(5)}` : `Tên gốc: ${s.ten_goc}`}</p>}
                      <div className="flex flex-wrap items-center gap-1">
                        {s.phan.map((p) =>
                          p.con_trong_kho ? (
                            <button
                              key={p.muc_id}
                              type="button"
                              onClick={() => onMo(p.muc_id)}
                              title={p.ten_moi || p.ten_goc}
                              className="h-6 rounded-md border border-line bg-surface-2 px-2 text-[11.5px] font-medium hover:border-accent hover:text-accent"
                            >
                              {p.nhan ?? `Phần ${p.so_phan}`}
                            </button>
                          ) : (
                            <span key={p.muc_id} title="Video này đã bị xoá khỏi Kho" className="h-6 rounded-md border border-dashed border-line px-2 text-[11.5px] leading-6 text-subtle line-through">
                              {p.nhan ?? `Phần ${p.so_phan}`}
                            </span>
                          ),
                        )}
                        {th.length > 0 && <span className="ml-1 text-[11.5px] text-warn">Chưa có: Phần {th.join(", ")}</span>}
                      </div>
                    </div>
                    <div className="flex shrink-0 gap-1.5">
                      <Button size="xs" onClick={() => setSua({ id: s.id, ten: s.ten })} title="Các phần viết SAU dùng tên mới, tên của các phần đã viết giữ nguyên">
                        Đổi tên
                      </Button>
                      <Button size="xs" variant="danger" onClick={() => xoa(s)} title="Xoá danh sách phần (không xoá video trong Kho)">
                        Xoá series
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ul>
          </Card>
        ))
      )}
    </div>
  );
}
