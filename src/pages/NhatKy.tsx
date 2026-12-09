// Nhật ký lỗi, nay là tab "Lỗi xử lý" của trang Hệ thống và tab "Lỗi AI web" của Quản lý AI (09/12/2026); ban đầu là hai tab của trang AI & hệ thống (gộp 29/11/2026, người dùng gửi link /nhat-ky ngay sau "gộp /ai vào quản lý chung luôn"):
// (1) `LoiXuLy`: lỗi xử lý gom từ Kho, quy trình, lịch, lưu kênh, Studio (GET /api/errors) kèm khối chẩn đoán để sao chép;
// (2) `LoiAiWeb`: lỗi AI web chat (DeepSeek, ChatGPT, Claude, Gemini, Grok, Qwen, Meta AI): sao chép gửi Claude sửa, đánh dấu đã sửa, xoá.
// Mỗi lỗi xử lý hai dòng (giờ + loại cùng một hàng, nguồn nối sau tiêu đề, lý do 2 dòng), bấm lý do để xem đủ.
import { useDeferredValue, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, CheckCheck, ClipboardCopy, RefreshCw, ScrollText, Search, Trash2 } from "lucide-react";
import { del, get, post } from "@/lib/api";
import { saoChep } from "@/lib/clipboard";
import { ngayGio, so } from "@/lib/format";
import { chuyenLienKet } from "@/lib/lien-ket";
import type { SuKienLoi } from "@/api/types";
import { Badge, Button, Card, CardHeader, Empty, ErrorBox, Seg, SkeletonRows, Tag } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { Link, Navigate, useSearchParams } from "react-router";
import { cn } from "@/lib/cn";

interface NhatKyPh {
  events: SuKienLoi[];
  kinds: Record<string, string>;
  diagnostics: string;
}
interface LoiAi {
  id: number;
  nguon: string;
  thao_tac: string;
  loai: string;
  thong_bao: string;
  chi_tiet: string;
  trang_thai: "moi" | "da_sua";
  so_lan: number;
  lan_cuoi: number;
  da_sua_luc?: number | null;
}
const NGUON: Record<string, string> = { deepseek: "DeepSeek", chatgpt: "ChatGPT", claude: "Claude", gemini: "Gemini", grok: "Grok", qwen: "Qwen", meta: "Meta AI" };
const LOAI: Record<string, string> = { giao_dien: "nghi giao diện đổi", tra_loi: "câu trả lời", khac: "khác" };

export function LoiXuLy() {
  const toast = useToast();
  const [moRong, setMoRong] = useState<number | null>(null);
  const q = useQuery({ queryKey: ["nhat-ky"], queryFn: ({ signal }) => get<NhatKyPh>("/api/errors", signal), refetchInterval: 30_000 });
  const [loai, setLoai] = useState("");
  const [tim, setTim] = useState("");
  const t = useDeferredValue(tim.trim().toLowerCase());
  const d = q.data;
  const ds = useMemo(
    () => (d?.events ?? []).filter((e) => (!loai || e.kind === loai) && (!t || `${e.title} ${e.detail} ${e.by ?? ""}`.toLowerCase().includes(t))),
    [d, loai, t],
  );
  return (
    <Card>
      <CardHeader
        icon={<ScrollText className="size-4" />}
        title="Lỗi xử lý"
        goiY="Video xử lý lỗi, gửi Studio lỗi, quy trình theo lịch, lấy video theo lịch và lưu kênh; mới nhất trước"
        actions={
          <>
            <Button size="sm" icon={<RefreshCw className="size-3.5" />} onClick={() => q.refetch()} loading={q.isFetching}>
              Làm mới
            </Button>
            <Button
              size="sm"
              variant="primary"
              icon={<ClipboardCopy className="size-3.5" />}
              disabled={!d?.diagnostics}
              onClick={async () => toast((await saoChep(d!.diagnostics)) ? "Đã sao chép chẩn đoán" : "Trình duyệt chặn sao chép", "ok")}
            >
              Sao chép chẩn đoán
            </Button>
          </>
        }
      />
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
        <select className="o-nhap-nho" value={loai} onChange={(e) => setLoai(e.target.value)} aria-label="Lọc theo loại">
          <option value="">Tất cả loại ({so(d?.events.length ?? 0)})</option>
          {Object.entries(d?.kinds ?? {}).map(([k, ten]) => (
            <option key={k} value={k}>
              {ten} ({d!.events.filter((e) => e.kind === k).length})
            </option>
          ))}
        </select>
        <label className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" />
          <input className="o-nhap-nho w-80 pl-8" placeholder="Tìm trong tiêu đề hoặc lý do..." value={tim} onChange={(e) => setTim(e.target.value)} />
        </label>
        <span className="ml-auto text-[12px] text-subtle">{d ? `${ds.length}/${d.events.length} lỗi` : ""}</span>
      </div>
      {q.isPending ? (
        <SkeletonRows n={6} />
      ) : q.isError && !d ? (
        <div className="p-4">
          <ErrorBox error={q.error} onRetry={() => q.refetch()} />
        </div>
      ) : !ds.length ? (
        <Empty title="Không có lỗi nào khớp">Nhật ký lấy từ dữ liệu đã lưu của Kho, quy trình và lịch, nên chỉ có lỗi còn trong lịch sử.</Empty>
      ) : (
        <ul className="divide-y divide-line">
          {ds.map((e, i) => {
            const l = chuyenLienKet(e.href);
            return (
              <li key={i} className="grid grid-cols-1 items-start gap-1 px-4 py-2 sm:grid-cols-[170px_minmax(0,1fr)] sm:gap-3">
                <div className="flex items-center gap-1.5 pt-0.5 text-[11.5px] text-subtle">
                  <span className="so">{ngayGio(e.at)}</span>
                  <Tag>{d!.kinds[e.kind] ?? e.kind}</Tag>
                </div>
                <div className="min-w-0">
                  <div className="truncate" title={e.title}>
                    {l.to ? (
                      <Link to={l.to} className="text-[13px] font-medium text-fg hover:text-accent-fg">
                        {e.title || "(không có tiêu đề)"}
                      </Link>
                    ) : l.href ? (
                      <a href={l.href} target="_blank" rel="noreferrer" className="text-[13px] font-medium text-fg hover:text-accent-fg">
                        {e.title || "(không có tiêu đề)"}
                      </a>
                    ) : (
                      <span className="text-[13px] font-medium">{e.title || "(không có tiêu đề)"}</span>
                    )}
                    {e.by && <span className="text-[12px] text-subtle"> · {e.by}</span>}
                  </div>
                  {/* lý do dài (vài lỗi AI nối nhau) chỉ 2 dòng, bấm để xem đủ */}
                  <p
                    className={cn("mt-0.5 cursor-pointer text-[12px] leading-5 text-muted hover:text-fg", moRong === i ? "whitespace-pre-wrap" : "line-clamp-2")}
                    title={moRong === i ? "Bấm để thu gọn" : "Bấm để xem đủ"}
                    onClick={() => setMoRong(moRong === i ? null : i)}
                  >
                    {e.detail}
                  </p>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export function LoiAiWeb() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [loc, setLoc] = useState<"moi" | "da_sua" | "tat_ca">("moi");
  const q = useQuery({
    queryKey: ["loi-ai-ds", loc],
    queryFn: ({ signal }) => get<{ errors: LoiAi[]; new: number; text: string }>("/api/ai-errors" + (loc === "tat_ca" ? "" : `?status=${loc}`), signal),
    refetchInterval: 15_000,
  });
  const lam = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      toast(ok, "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["loi-ai-ds"] });
    qc.invalidateQueries({ queryKey: ["loi-ai"] });
  };
  const chep = async (text: string) => toast((await saoChep(text)) ? "Đã sao chép, dán cho Claude để sửa" : "Trình duyệt chặn sao chép", "ok");
  const ds = q.data?.errors ?? [];
  return (
    <Card>
      <CardHeader
        icon={<Bot className="size-4" />}
        title="Lỗi AI web chat"
        goiY="AI đổi giao diện thì thao tác tự động dễ lỗi. Sao chép, dán cho Claude sửa, rồi đánh dấu Đã sửa (lỗi lại sẽ tự mở lại)."
        actions={
          <>
            <Button
              size="sm"
              variant="primary"
              icon={<ClipboardCopy className="size-3.5" />}
              disabled={!q.data?.new}
              onClick={async () => {
                try {
                  const d = await get<{ text: string }>("/api/ai-errors?status=moi");
                  await chep(d.text);
                } catch (e) {
                  toast(e instanceof Error ? e.message : String(e), "err");
                }
              }}
            >
              Sao chép lỗi mới
            </Button>
            <Button size="sm" icon={<CheckCheck className="size-3.5" />} disabled={!q.data?.new} onClick={() => lam(() => post("/api/ai-errors/fixed-all"), "Đã đánh dấu tất cả đã sửa")}>
              Tất cả đã sửa
            </Button>
            <Button
              size="sm"
              variant="ghost"
              icon={<Trash2 className="size-3.5" />}
              onClick={async () => {
                if (await confirm({ title: "Xoá các lỗi đã sửa?", body: "Chỉ xoá các dòng đã đánh dấu Đã sửa.", confirm: "Xoá" })) lam(() => del("/api/ai-errors?scope=fixed"), "Đã xoá các lỗi đã sửa");
              }}
            >
              Xoá lỗi đã sửa
            </Button>
          </>
        }
      />
      <div className="border-b border-line px-4 py-2.5">
        <Seg
          value={loc}
          onChange={setLoc}
          items={[
            { value: "moi", label: "Chưa sửa", count: q.data && loc === "moi" ? q.data.errors.length : undefined, tone: "warn" },
            { value: "da_sua", label: "Đã sửa", tone: "ok" },
            { value: "tat_ca", label: "Tất cả" },
          ]}
        />
      </div>
      {q.isPending ? (
        <SkeletonRows n={4} />
      ) : !ds.length ? (
        <Empty title={loc === "moi" ? "Không có lỗi AI web nào chưa sửa" : "Không có lỗi nào"} />
      ) : (
        <ul className="divide-y divide-line">
          {ds.map((e) => (
            <li key={e.id} className="px-4 py-3">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge tone={e.trang_thai === "moi" ? "warn" : "ok"}>{NGUON[e.nguon] ?? e.nguon}</Badge>
                <Tag>{e.thao_tac}</Tag>
                <Tag>{LOAI[e.loai] ?? e.loai}</Tag>
                {e.so_lan > 1 && <Tag>{e.so_lan} lần</Tag>}
                <span className="text-[11.5px] text-subtle">#{e.id} · {e.trang_thai === "da_sua" ? `đã sửa ${ngayGio(e.da_sua_luc)}` : ngayGio(e.lan_cuoi)}</span>
                <div className="ml-auto flex gap-1">
                  <Button size="xs" variant="ghost" icon={<ClipboardCopy className="size-3" />} onClick={() => chep([`Lỗi AI web chat #${e.id} [${NGUON[e.nguon] ?? e.nguon}] ${e.thao_tac} · ${LOAI[e.loai] ?? e.loai} · ${e.so_lan} lần`, e.thong_bao, e.chi_tiet].join("\n"))}>
                    Sao chép
                  </Button>
                  <Button size="xs" onClick={() => lam(() => post(`/api/ai-errors/${e.id}/fixed?fixed=${e.trang_thai === "da_sua" ? "false" : "true"}`), e.trang_thai === "da_sua" ? "Đã mở lại" : "Đã đánh dấu đã sửa")}>
                    {e.trang_thai === "da_sua" ? "Mở lại" : "Đã sửa"}
                  </Button>
                  <Button size="xs" variant="ghost" className="hover:text-err" onClick={() => lam(() => del(`/api/ai-errors/${e.id}`), "Đã xoá")}>
                    Xoá
                  </Button>
                </div>
              </div>
              <p className="mt-2 text-[12.5px] leading-5 text-fg">{e.thong_bao}</p>
              <details className="mt-1.5">
                <summary className="cursor-pointer text-[12px] text-muted hover:text-fg">Chi tiết</summary>
                <pre className="mt-1.5 overflow-x-auto rounded-md bg-surface-2 p-2.5 font-mono text-[11.5px] leading-5 whitespace-pre-wrap text-muted">{e.chi_tiet}</pre>
              </details>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** /nhat-ky (trang "Nhật ký lỗi" cũ, link server `log.html`): lỗi xử lý ở Hệ thống (gộp 29/11/2026), lỗi AI web ở Quản lý AI (09/12/2026). */
export function NhatKy() {
  const [sp] = useSearchParams();
  return <Navigate to={sp.get("tab") === "ai" ? "/ai?tab=loi_ai" : "/he-thong?tab=loi"} replace />;
}
