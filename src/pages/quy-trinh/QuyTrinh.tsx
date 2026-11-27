// Cấu hình quy trình (tầng Xử lý): danh sách quy trình theo lịch (GET /api/workflows), bật lịch, chạy ngay / huỷ, lần chạy hiện tại
// với từng bước của từng video, video sẽ chạy lần tới, lịch sử chạy; tạo quy trình theo loại, sửa (SuaQuyTrinh), xoá.
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Pause, Pencil, Play, Plus, Square, Trash2 } from "lucide-react";
import { del, enc, post, put } from "@/lib/api";
import { useTang } from "@/api/queries";
import { dongHo, gio, ngayGio, rutGon, thoiLuong } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge, Button, Card, Dot, Empty, ErrorBox, Field, PageHeader, Seg, SkeletonRows, Switch, Tag } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { toneBuoc, NHAN_BUOC } from "@/components/ui/tone";
import { moTaLichQt, tuyChonMoi, useQuyTrinh, type LanChayQt, type QuyTrinh as Qt } from "./kieu";
import { SuaQuyTrinh } from "./SuaQuyTrinh";

export function KhoiChay({ r }: { r: LanChayQt }) {
  const [mo, setMo] = useState<string | null>(null);
  return (
    <ul className="divide-y divide-line rounded-lg border border-line">
      {r.items.map((it) => {
        const tone = toneBuoc(it.status === "error" ? "failed" : it.status);
        const xong = (it.steps ?? []).filter((s) => s.status === "done").length;
        return (
          <li key={it.id} className="px-3 py-2">
            <button type="button" className="flex w-full items-center gap-2 text-left" onClick={() => setMo(mo === it.id ? null : it.id)}>
              <Dot tone={tone} pulse={it.status === "running"} />
              <span className="min-w-0 flex-1 truncate text-[12.5px]">{it.title}</span>
              {it.stage && it.status === "running" && <span className="max-w-[40%] truncate text-[11.5px] text-run">{it.stage}</span>}
              <Badge tone={tone}>{NHAN_BUOC[it.status === "error" ? "failed" : it.status] ?? it.status}</Badge>
              {(it.steps?.length ?? 0) > 0 && <span className="so text-[11px] text-subtle">{xong}/{it.steps!.length}</span>}
              <ChevronDown className={cn("size-3.5 text-subtle transition-transform", mo === it.id && "rotate-180")} />
            </button>
            {it.error && <p className="mt-1 pl-4 text-[11.5px] text-err">{it.error}</p>}
            {mo === it.id && (
              <ul className="mt-2 space-y-1 border-t border-line pt-2 pl-4">
                {(it.steps ?? []).map((s) => (
                  <li key={s.key} className="text-[12px]">
                    <div className="flex items-center gap-2">
                      <Dot tone={toneBuoc(s.status)} pulse={s.status === "running"} className="size-1.5" />
                      <span>{s.name}</span>
                      {s.status === "running" && s.percent != null && <span className="so text-run">{Math.round(s.percent)}%</span>}
                      <span className="so ml-auto text-subtle">{s.seconds ? thoiLuong(s.seconds, true) : ""}</span>
                    </div>
                    {s.detail && <p className="pl-3.5 text-[11.5px] text-subtle">{s.detail}</p>}
                  </li>
                ))}
                <li>
                  <Link to={`/ket-qua?id=${it.id}`} className="text-[12px] text-accent hover:underline">
                    Xem kết quả từng bước của video này
                  </Link>
                </li>
              </ul>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function HangQt({ w, mo, onMo, onSua }: { w: Qt; mo: boolean; onMo: () => void; onSua: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const tang = useTang();
  const chay = w.run?.status === "running";
  const lam = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      toast(ok, "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["quy-trinh"] });
    qc.invalidateQueries({ queryKey: ["dieu-phoi"] });
  };
  const lanCuoi = w.history.find((h) => h.status !== "running");
  // Việc lịch của 3 tầng đang trỏ tới quy trình này (chạy quy trình theo mã, đăng thành phẩm theo tên): xoá quy trình thì chúng không chạy được nữa
  const lienQuan = (tang.data ?? []).flatMap((t) => t.viec).filter((v) => v.tham_so?.workflow_id === w.id || v.tham_so?.quy_trinh === w.name);
  const xoa = async () => {
    const ok = await confirm({
      title: `Xoá quy trình «${w.name}»?`,
      body: (
        <>
          <p>Xoá hẳn cấu hình và lịch tự chạy của quy trình, không khôi phục được. Video và thành phẩm trong Kho giữ nguyên; video đã gán vào quy trình này sẽ được chọn lại theo nguồn của các quy trình khác.</p>
          {w.cho && <p>Lần chạy đang chờ trong hàng đợi của quy trình này sẽ bị bỏ.</p>}
          {lienQuan.length > 0 && (
            <p className="text-warn">
              {lienQuan.length} việc lịch đang dùng quy trình này sẽ không chạy được nữa: {lienQuan.map((v) => `«${v.ten}»`).join(", ")}. Xoá hoặc sửa chúng ở trang Việc lịch.
            </p>
          )}
        </>
      ),
      confirm: "Xoá quy trình",
      danger: true,
    });
    if (ok) lam(() => del(`/api/workflows/${enc(w.id)}`), `Đã xoá quy trình «${w.name}»`);
  };
  return (
    <Card className={cn(mo && "border-line-strong")}>
      <div className="grid cursor-pointer grid-cols-[minmax(240px,1.4fr)_minmax(0,1fr)_minmax(0,0.9fr)_150px_300px] items-center gap-4 px-4 py-3 hover:bg-surface-2/50" onClick={onMo}>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Dot tone={chay ? "run" : w.cho ? "idle" : w.stats.failed ? "err" : "ok"} pulse={chay} />
            <span className="truncate text-[13.5px] font-semibold">{w.name}</span>
            <Tag>{w.options.mode === "original" ? "Giữ video gốc" : `Dịch → ${w.options.langs.join(", ")}`}</Tag>
          </div>
          <p className="truncate pl-4 text-[11.5px] text-subtle" title={w.sources.join(", ")}>
            Nguồn: {w.sources.length ? w.sources.join(", ") : "cả Kho"} · {w.limit} video/lần
          </p>
        </div>
        <div className="min-w-0 text-[12px]">
          <div className="text-muted">{moTaLichQt(w.schedule)}</div>
          <div className="text-subtle">{w.schedule.enabled ? (w.schedule.next_run ? `Kế tiếp ${gio(w.schedule.next_run)}` : "Chờ lịch") : "Lịch đang tắt"}</div>
        </div>
        <div className="flex flex-wrap gap-x-3 text-[12px] text-muted">
          <span><b className="so text-fg">{w.stats.pending}</b> chờ</span>
          <span><b className="so text-fg">{w.stats.done}</b> xong</span>
          {/* `active` của server gộp đang chạy + tạm dừng + dựng xong chờ lưu thành phẩm: tách ra cho khỏi trông như "đang làm" khi máy rảnh */}
          {(w.stats.running ?? (w.stats.paused == null ? w.stats.active - w.stats.finishing : 0)) > 0 && (
            <span><b className="so text-run">{w.stats.running ?? w.stats.active - w.stats.finishing}</b> đang chạy</span>
          )}
          {w.stats.paused ? <span><b className="so text-warn">{w.stats.paused}</b> tạm dừng</span> : null}
          {w.stats.finishing ? (
            <span title="Đã dựng xong nhưng chưa lưu được thành phẩm vào Kho; lần chạy tới sẽ lưu trước khi làm video mới">
              <b className="so text-accent">{w.stats.finishing}</b> chờ lưu thành phẩm
            </span>
          ) : null}
          {w.stats.failed ? <span><b className="so text-err">{w.stats.failed}</b> lỗi</span> : null}
        </div>
        <div className="text-[12px]">
          {chay && w.tam_dung ? (
            <Badge tone="warn" dot pulse>Đang tạm dừng...</Badge>
          ) : chay ? (
            <Badge tone="run" dot pulse>Đang chạy {w.run!.items.filter((i) => i.status === "done").length}/{w.run!.items.length}</Badge>
          ) : w.tam_dung ? (
            <Badge tone="warn" dot title="Lịch tự chạy và việc lịch tầng Xử lý không chạy quy trình này cho tới khi bấm Chạy tiếp">
              Tạm dừng từ {gio(w.tam_dung.luc)}
            </Badge>
          ) : w.cho ? (
            <Badge tone="idle">Trong hàng đợi</Badge>
          ) : lanCuoi ? (
            <span className={cn(lanCuoi.status === "error" || lanCuoi.failed ? "text-err" : "text-muted")}>
              {gio(lanCuoi.started_at)} · xong {lanCuoi.ok}{lanCuoi.failed ? ` · lỗi ${lanCuoi.failed}` : ""}
            </span>
          ) : (
            <span className="text-subtle">Chưa chạy</span>
          )}
        </div>
        {/* cột thao tác rộng cố định (không `auto`) để hàng tiêu đề và các hàng chia cột giống nhau */}
        <div className="flex items-center justify-end gap-1" onClick={(e) => e.stopPropagation()}>
          <Switch checked={!!w.schedule.enabled} label={w.schedule.enabled ? "Tắt lịch tự chạy" : "Bật lịch tự chạy"} onChange={(on) => lam(() => put(`/api/workflows/${enc(w.id)}`, { schedule: { ...w.schedule, enabled: on } }), on ? "Đã bật lịch tự chạy" : "Đã tắt lịch tự chạy")} />
          {chay && (
            <Button
              size="xs"
              variant="subtle"
              icon={<Pause className="size-3" />}
              disabled={!!w.tam_dung}
              title="Tạm dừng video đang lồng tiếng (giữ phần đã làm), không nhận video mới và dừng lịch tự chạy cho tới khi bấm Chạy tiếp"
              onClick={() => lam(() => post(`/api/workflows/${enc(w.id)}/pause`), "Đã tạm dừng: video đang làm dừng ở bước hiện tại, phần đã làm được giữ lại")}
            >
              {w.tam_dung ? "Đang dừng..." : "Tạm dừng"}
            </Button>
          )}
          {chay || w.cho ? (
            <Button size="xs" variant="danger" icon={<Square className="size-3" />} onClick={async () => (await confirm({ title: `Huỷ lần chạy của «${w.name}»?`, body: "Video đang làm dở dừng ở bước hiện tại; phần đã làm được giữ lại để lần sau làm tiếp.", confirm: "Huỷ", danger: true })) && lam(() => del(`/api/workflows/${enc(w.id)}/run`), "Đã gửi lệnh huỷ")}>
              {w.run?.cancel && !w.tam_dung ? "Đang huỷ..." : "Huỷ"}
            </Button>
          ) : w.tam_dung ? (
            <Button
              size="xs"
              variant="primary"
              icon={<Play className="size-3" />}
              title="Chạy tiếp video đang dở bằng chính tác vụ cũ (giữ phần đã dịch, đã đọc giọng) và bật lại lịch tự chạy"
              onClick={() => lam(() => post(`/api/workflows/${enc(w.id)}/resume`), "Đã chạy tiếp (máy bận thì vào hàng đợi)")}
            >
              Chạy tiếp
            </Button>
          ) : (
            <Button size="xs" icon={<Play className="size-3" />} onClick={() => lam(() => post(`/api/workflows/${enc(w.id)}/run`, {}), "Đã bắt đầu chạy (máy bận thì vào hàng đợi)")}>
              Chạy
            </Button>
          )}
          <Button size="xs" variant="ghost" icon={<Pencil className="size-3" />} onClick={onSua}>
            Sửa
          </Button>
          <Button
            size="xs"
            variant="ghost"
            className="hover:bg-err/10 hover:text-err"
            icon={<Trash2 className="size-3" />}
            disabled={chay}
            title={chay ? "Quy trình đang chạy: bấm Huỷ trước khi xoá" : "Xoá quy trình"}
            onClick={xoa}
          >
            Xoá
          </Button>
        </div>
      </div>
      {mo && (
        <div className="grid grid-cols-1 gap-4 border-t border-line px-4 py-4 xl:grid-cols-2">
          <div className="space-y-3">
            {w.run && (
              <div>
                <div className="mb-1.5 flex items-center gap-2">
                  <span className="nhan-nho">Lần chạy {chay ? "hiện tại" : "gần nhất"}</span>
                  <span className="text-[11.5px] text-subtle">{ngayGio(w.run.started_at)} · {w.run.trigger === "auto" ? "theo lịch" : "bấm tay"}</span>
                </div>
                {w.run.stage && <p className="mb-1.5 text-[12px] text-run">{w.run.stage}</p>}
                {w.run.error && <ErrorBox error={w.run.error} className="mb-1.5" />}
                <KhoiChay r={w.run} />
              </div>
            )}
            <div>
              <div className="nhan-nho mb-1.5">Video sẽ chạy lần tới ({w.next.length})</div>
              {w.next.length ? (
                <ul className="divide-y divide-line rounded-lg border border-line">
                  {w.next.map((v) => (
                    <li key={v.id} className="flex items-center gap-2 px-3 py-1.5 text-[12.5px]">
                      <span className="min-w-0 flex-1 truncate">{v.title}</span>
                      {v.retry && <Badge tone="warn">thử lại {v.attempts}/{w.max_attempts}</Badge>}
                      <span className="so text-[11.5px] text-subtle">{dongHo(v.duration)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[12px] text-subtle">Không có video chờ trong nguồn đã chọn.</p>
              )}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {w.source_info.map((s) => (
                <Tag key={s.key}>
                  {s.key}: {s.pending}/{s.total} chờ
                </Tag>
              ))}
            </div>
          </div>
          <div className="space-y-3">
            <div className="nhan-nho">Lịch sử chạy</div>
            {w.history.length ? (
              <ul className="divide-y divide-line rounded-lg border border-line">
                {w.history.slice(0, 10).map((h) => (
                  <li key={h.id} className="px-3 py-2 text-[12.5px]">
                    <div className="flex items-center gap-2">
                      <Dot tone={h.status === "running" ? "run" : h.status === "error" || h.failed ? "err" : "ok"} pulse={h.status === "running"} />
                      <span className="so">{ngayGio(h.started_at)}</span>
                      <Tag>{h.trigger === "auto" ? "lịch" : "tay"}</Tag>
                      <span className="text-muted">
                        xong {h.ok}{h.failed ? ` · lỗi ${h.failed}` : ""} / {h.items.length} video
                      </span>
                      <span className="so ml-auto text-subtle">{h.finished_at ? thoiLuong(h.finished_at - h.started_at, true) : ""}</span>
                    </div>
                    {h.error && <p className="mt-0.5 pl-4 text-[11.5px] text-err">{rutGon(h.error, 200)}</p>}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[12px] text-subtle">Chưa có lần chạy nào.</p>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}

function HopTao({ open, onClose, onTao }: { open: boolean; onClose: () => void; onTao: (id: string) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [loai, setLoai] = useState<"dub" | "original">("dub");
  const [ten, setTen] = useState("");
  const [dang, setDang] = useState(false);
  return (
    <Dialog
      open={open}
      onClose={onClose}
      size="sm"
      title="Tạo quy trình"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Huỷ
          </Button>
          <Button
            variant="primary"
            loading={dang}
            disabled={!ten.trim()}
            onClick={async () => {
              setDang(true);
              try {
                const w = await post<{ id: string }>("/api/workflows", { name: ten.trim(), options: tuyChonMoi(loai), sources: [], limit: 2, schedule: { enabled: false, mode: "interval", every_hours: 6 } });
                toast("Đã tạo quy trình (lịch đang tắt)", "ok");
                qc.invalidateQueries({ queryKey: ["quy-trinh"] });
                setTen("");
                onClose();
                onTao(w.id);
              } catch (e) {
                toast(e instanceof Error ? e.message : String(e), "err");
              }
              setDang(false);
            }}
          >
            Tạo và sửa tiếp
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Loại">
          <Seg
            size="md"
            value={loai}
            onChange={setLoai}
            items={[
              { value: "dub", label: "Dịch & lồng tiếng" },
              { value: "original", label: "Reup nguyên bản" },
            ]}
          />
        </Field>
        <p className="text-[12px] text-muted">{loai === "dub" ? "Lấy lời gốc, dịch, lồng tiếng Việt, dựng video có phụ đề, lưu thành phẩm." : "Giữ video gốc, viết lại tên/mô tả bằng AI, tạo ảnh bìa mới, lưu thành phẩm."}</p>
        <Field label="Tên quy trình">
          <input className="o-nhap" autoFocus value={ten} maxLength={60} onChange={(e) => setTen(e.target.value)} placeholder={loai === "dub" ? "Ví dụ: Lồng tiếng phim ngắn" : "Ví dụ: Reup nguyên bản phim AI"} />
        </Field>
      </div>
    </Dialog>
  );
}

export function QuyTrinh() {
  const q = useQuyTrinh();
  const [sp, setSp] = useSearchParams();
  const [mo, setMo] = useState<string | null>(null);
  const [tao, setTao] = useState(false);
  const ds = q.data?.workflows ?? [];
  // ?sua=<mã> hoặc ?ten=<tên quy trình> (Kho chỉ biết tên quy trình đã làm ra video: flow.by / product)
  const sua = ds.find((w) => w.id === sp.get("sua")) ?? (sp.get("ten") ? ds.find((w) => w.name === sp.get("ten")) : null) ?? null;
  const datSua = (id: string | null) => setSp(id ? { sua: id } : {}, { replace: true });
  return (
    <>
      <PageHeader
        title="Cấu hình quy trình"
        sub="Mỗi quy trình xử lý video chưa xử lý trong Kho theo bộ tuỳ chọn riêng (dịch, lồng tiếng, dựng, chỉnh sửa tự động, ảnh bìa) và lưu thành phẩm. Máy chạy một quy trình một lúc, còn lại xếp hàng."
        actions={
          <>
            <Button variant="primary" size="md" icon={<Plus className="size-3.5" />} onClick={() => setTao(true)}>
              Tạo quy trình
            </Button>
          </>
        }
      />
      {q.data && (!q.data.ready.editor || !q.data.ready.tts) && <ErrorBox className="mb-4" error={`Máy chưa sẵn sàng xử lý: ${!q.data.ready.editor ? "chưa có ffmpeg" : ""}${!q.data.ready.tts ? " chưa cài giọng đọc edge-tts" : ""}`} />}
      {q.isPending ? (
        <Card>
          <SkeletonRows n={6} />
        </Card>
      ) : q.isError && !q.data ? (
        <ErrorBox error={q.error} onRetry={() => q.refetch()} />
      ) : !ds.length ? (
        <Card>
          <Empty title="Chưa có quy trình nào">Bấm «Tạo quy trình» để bắt đầu.</Empty>
        </Card>
      ) : (
        <div className="space-y-3">
          <div className="grid grid-cols-[minmax(240px,1.4fr)_minmax(0,1fr)_minmax(0,0.9fr)_150px_300px] gap-4 px-4">
            {["Quy trình", "Lịch", "Video", "Lần chạy", ""].map((h) => (
              <span key={h} className="nhan-nho">
                {h}
              </span>
            ))}
          </div>
          {ds.map((w) => (
            <HangQt key={w.id} w={w} mo={mo === w.id} onMo={() => setMo(mo === w.id ? null : w.id)} onSua={() => datSua(w.id)} />
          ))}
        </div>
      )}
      <HopTao open={tao} onClose={() => setTao(false)} onTao={(id) => datSua(id)} />
      <SuaQuyTrinh w={sua} onClose={() => datSua(null)} />
    </>
  );
}
