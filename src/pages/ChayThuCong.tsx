// Chạy thủ công: (1) xử lý NGAY các video chọn từ Kho, hoặc bằng một quy trình có sẵn (POST /api/workflows/{id}/run {item_ids}: cùng logic
// với chạy theo lịch, máy bận thì xếp hàng), hoặc bằng TUỲ CHỌN RIÊNG từng lần (chay-thu-cong/TuyChonRieng.tsx: duyệt phụ đề tay, nhạc nền);
// (2) Ghép tiếng vào video khác (chay-thu-cong/GhepTieng.tsx); (3) Reup bài đăng ảnh + chữ của kênh YouTube lên Facebook (POST /api/bai-dang/chay).
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, RotateCcw, Search, Send } from "lucide-react";
import { del, enc, get, post } from "@/lib/api";
import { dongHo, gio, so } from "@/lib/format";
import { cn } from "@/lib/cn";
import type { MucKho } from "@/api/types";
import { useDang, useKenh } from "@/api/queries";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, Field, PageHeader, Seg, SkeletonRows, Switch, Tag } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { useQuyTrinh } from "./quy-trinh/kieu";
import { KhoiChay } from "./quy-trinh/QuyTrinh";
import { TuyChonRieng } from "./chay-thu-cong/TuyChonRieng";
import { GhepTieng } from "./chay-thu-cong/GhepTieng";

// ---------------------------------------------------------------- 1. Xử lý video đã chọn
const TT_FLOW: Record<string, { nhan: string; tone: "idle" | "run" | "warn" | "ok" | "err" }> = {
  todo: { nhan: "Chưa xử lý", tone: "idle" },
  active: { nhan: "Đang xử lý", tone: "run" },
  done: { nhan: "Đã xử lý", tone: "ok" },
  error: { nhan: "Lỗi", tone: "err" },
};

function XuLyVideo() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [sp, setSp] = useSearchParams();
  const qt = useQuyTrinh();
  const [trangThai, setTrangThai] = useState("todo");
  const [tim, setTim] = useState("");
  // ?ids=a,b,c: chọn sẵn video từ thanh chọn nhiều của Kho
  const [chon, setChon] = useState<string[]>(() => (sp.get("ids") ?? "").split(",").filter(Boolean).slice(0, 50));
  const wfId = sp.get("wf") ?? qt.data?.workflows[0]?.id ?? "";
  const kieu = sp.get("kieu") === "rieng" ? "rieng" : "co-san";
  const w = qt.data?.workflows.find((x) => x.id === wfId);
  const kho = useQuery({
    queryKey: ["kho-chay-tay", trangThai, tim],
    queryFn: ({ signal }) => get<{ items: MucKho[]; total: number }>(`/api/library?${new URLSearchParams({ tab: "source", status: trangThai, q: tim, limit: "200" })}`, signal),
    refetchInterval: 15_000,
  });
  const ds = (kho.data?.items ?? []).filter((m) => !m.missing && !m.split_into?.length);
  const chay = w?.run?.status === "running";

  const batDau = async () => {
    if (!w || !chon.length) return;
    try {
      const r = await post<{ status?: string; vi_tri?: number }>(`/api/workflows/${enc(w.id)}/run`, { item_ids: chon });
      toast(r?.status === "queued" ? `Máy đang chạy quy trình khác: đã xếp hàng (vị trí ${r.vi_tri ?? "?"})` : `Đã bắt đầu xử lý ${chon.length} video bằng «${w.name}»`, "ok");
      setChon([]);
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["quy-trinh"] });
    qc.invalidateQueries({ queryKey: ["kho-chay-tay"] });
  };

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
      <Card>
        <CardHeader title="① Chọn video trong Kho" goiY="Chọn theo thứ tự muốn chạy (tối đa 50). Video đã xử lý hoặc lỗi: đặt lại dấu để chạy lại." />
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
          <Seg value={trangThai} onChange={(v) => (setTrangThai(v), setChon([]))} items={Object.entries(TT_FLOW).map(([k, v]) => ({ value: k, label: v.nhan, tone: v.tone }))} />
          <label className="relative ml-auto">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" />
            <input className="o-nhap-nho w-56 pl-8" placeholder="Tìm tiêu đề..." value={tim} onChange={(e) => setTim(e.target.value)} />
          </label>
        </div>
        {kho.isPending ? (
          <SkeletonRows n={6} />
        ) : !ds.length ? (
          <Empty title="Không có video nào ở trạng thái này" />
        ) : (
          <ul className="max-h-[620px] divide-y divide-line overflow-y-auto">
            {ds.map((m) => {
              const thu = chon.indexOf(m.id);
              return (
                <li key={m.id} className={cn("grid grid-cols-[28px_88px_minmax(0,1fr)_auto] items-center gap-3 px-4 py-2", thu >= 0 && "bg-accent-soft/30")}>
                  <label className="flex size-6 items-center justify-center">
                    {thu >= 0 ? (
                      <button type="button" className="so flex size-5 items-center justify-center rounded-full bg-btn text-[11px] font-semibold text-white" onClick={() => setChon(chon.filter((x) => x !== m.id))} title="Bỏ chọn">
                        {thu + 1}
                      </button>
                    ) : (
                      <input type="checkbox" className="accent-[var(--btn)]" disabled={chon.length >= 50 || m.flow?.status === "running"} onChange={() => setChon([...chon, m.id])} aria-label={`Chọn ${m.title}`} />
                    )}
                  </label>
                  <div className="aspect-video overflow-hidden rounded bg-[#0a0a0b]">{m.has_thumb && <img src={`/api/library/${enc(m.id)}/thumb`} alt="" loading="lazy" className="size-full object-contain" />}</div>
                  <div className="min-w-0">
                    <div className="truncate text-[12.5px] font-medium" title={m.title}>
                      {m.title}
                    </div>
                    <div className="truncate text-[11.5px] text-subtle">
                      {m.platform} · {m.channel} · {dongHo(m.duration)}
                      {m.flow?.by ? ` · ${m.flow.by}` : ""}
                    </div>
                    {m.flow?.error && <div className="truncate text-[11.5px] text-err">{m.flow.error}</div>}
                  </div>
                  {(m.flow?.status === "done" || m.flow?.status === "error" || m.flow?.status === "paused") && (
                    <Button
                      size="xs"
                      variant="ghost"
                      icon={<RotateCcw className="size-3" />}
                      title="Đặt lại về chưa xử lý (lời gốc vẫn giữ)"
                      onClick={async () => {
                        if (!(await confirm({ title: "Đặt lại video về chưa xử lý?", body: "Video sẽ được quy trình nhặt lại. Lời gốc đã lấy được giữ nguyên; muốn làm lại từ một bước cụ thể thì dùng trang Kết quả video.", confirm: "Đặt lại" }))) return;
                        try {
                          await del(`/api/library/${enc(m.id)}/flow`);
                          toast("Đã đặt lại", "ok");
                        } catch (e) {
                          toast(e instanceof Error ? e.message : String(e), "err");
                        }
                        qc.invalidateQueries({ queryKey: ["kho-chay-tay"] });
                      }}
                    >
                      Đặt lại
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Card>
      <div className="space-y-5">
        <Seg
          size="md"
          value={kieu}
          onChange={(v) => {
            const x = new URLSearchParams(sp);
            if (v === "rieng") x.set("kieu", "rieng");
            else x.delete("kieu");
            setSp(x, { replace: true });
          }}
          items={[
            { value: "co-san", label: "Theo quy trình có sẵn" },
            { value: "rieng", label: "Tuỳ chọn riêng (duyệt phụ đề, nhạc nền)" },
          ]}
        />
        {kieu === "rieng" ? (
          <TuyChonRieng ids={chon} ds={ds} onXong={() => setChon([])} />
        ) : (
          <>
        <Card>
          <CardHeader title="② Chọn quy trình và chạy" goiY="Dùng đúng bộ tuỳ chọn của quy trình (sửa ở Cấu hình quy trình)." />
          <div className="space-y-3 p-4">
            <select className="o-nhap" value={wfId} onChange={(e) => { const x = new URLSearchParams(sp); x.set("wf", e.target.value); setSp(x, { replace: true }); }}>
              {(qt.data?.workflows ?? []).map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name} ({x.options.mode === "original" ? "giữ video gốc" : `dịch → ${x.options.langs.join(", ")}`})
                </option>
              ))}
            </select>
            {w && (
              <div className="flex flex-wrap gap-1.5 text-[12px]">
                <Tag>{w.options.render ? "dựng video" : "không dựng"}</Tag>
                {w.options.burn_subs && <Tag>in phụ đề</Tag>}
                {w.options.auto_edit && <Tag>chỉnh sửa tự động</Tag>}
                {w.options.new_cover && <Tag>ảnh bìa mới</Tag>}
                {w.options.save_product && <Tag>lưu thành phẩm</Tag>}
              </div>
            )}
            <Button variant="primary" size="md" className="w-full" icon={<Play className="size-4" />} disabled={!w || !chon.length} onClick={batDau}>
              {chon.length ? `Xử lý ${chon.length} video${w ? ` bằng «${w.name}»` : ""}` : "Chọn video ở bên trái"}
            </Button>
            {chay && <p className="text-[12px] text-run">Quy trình này đang chạy; lần mới sẽ xếp hàng sau lần hiện tại.</p>}
          </div>
        </Card>
        {w?.run && (
          <Card>
            <CardHeader title={chay ? "Đang chạy" : "Lần chạy gần nhất"} sub={`${gio(w.run.started_at)} · ${w.run.trigger === "auto" ? "theo lịch" : "bấm tay"}${w.run.stage ? ` · ${w.run.stage}` : ""}`} actions={<Badge tone={chay ? "run" : w.run.failed ? "err" : "ok"} dot pulse={chay}>{chay ? "Đang chạy" : `Xong ${w.run.ok}${w.run.failed ? ` · lỗi ${w.run.failed}` : ""}`}</Badge>} />
            <div className="p-3">
              {w.run.error && <ErrorBox error={w.run.error} className="mb-2" />}
              <KhoiChay r={w.run} />
            </div>
          </Card>
        )}
          </>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- 2. Reup bài đăng
interface LanBai {
  id: string;
  trang_thai: string;
  buoc?: { ma: string; ten?: string; trang_thai: string; ghi_chu?: string }[];
  bai?: { khoa: string; noi_dung?: string; ket_qua?: string; chon?: boolean; ly_do?: string; dich?: string; ai?: string; anh?: string; so_anh?: number; dang?: string; ghi_chu?: string; loi?: string }[];
  kenh?: { ten?: string };
  dich?: { id: string; ten?: string };
  loi?: string;
}
const TEN_BUOC: Record<string, string> = { lay: "Lấy bài của kênh", chon: "Chọn bài chưa đăng", dich: "Dịch", ai: "AI chỉnh sửa", anh: "Tải ảnh", dang: "Đăng" };

function ReupBaiDang() {
  const toast = useToast();
  const confirm = useConfirm();
  const kenh = useKenh();
  const dang = useDang();
  const tong = useQuery({ queryKey: ["bai-dang"], queryFn: ({ signal }) => get<{ dang_chay: string | null; bai: unknown[] }>("/api/bai-dang", signal) });
  const [lanId, setLanId] = useState<string | null>(null);
  const [f, setF] = useState({ kenh_id: "", dich_id: "", gioi_han: 5, dich_sang_vi: true, ai_chinh_sua: true, chay_thu: true });
  useEffect(() => {
    if (tong.data?.dang_chay && !lanId) setLanId(tong.data.dang_chay);
  }, [tong.data, lanId]);
  const lan = useQuery({
    queryKey: ["bai-dang-lan", lanId],
    enabled: !!lanId,
    queryFn: ({ signal }) => get<LanBai>(`/api/bai-dang/chay/${enc(lanId!)}`, signal),
    refetchInterval: (q) => (q.state.data?.trang_thai === "running" ? 1_500 : false),
  });
  const kenhYt = (kenh.data ?? []).filter((k) => k.platform === "YouTube");
  const noiFb = (dang.data?.dich ?? []).filter((d) => d.nen_tang === "facebook");
  const r = lan.data;
  const dangChay = r?.trang_thai === "running";

  const chay = async () => {
    if (!f.chay_thu && !(await confirm({ title: "Đăng CÔNG KHAI lên Facebook?", body: `Các bài ảnh + chữ chưa đăng của kênh sẽ được đăng lên ${noiFb.find((d) => d.id === f.dich_id)?.ten ?? "nơi đăng đã chọn"}. Đăng công khai khó thu hồi.`, confirm: "Đăng", danger: true, typeToConfirm: "ĐĂNG" }))) return;
    try {
      const d = await post<{ id: string }>("/api/bai-dang/chay", f);
      setLanId(d.id);
      toast(f.chay_thu ? "Đã bắt đầu chạy thử" : "Đã bắt đầu", "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
  };
  const datLai = async (khoa: string, trang_thai: "da_dang" | "chua") => {
    try {
      await post(`/api/bai-dang/${enc(khoa)}/dat-lai`, { dich_id: r?.dich?.id ?? f.dich_id, trang_thai });
      toast(trang_thai === "da_dang" ? "Đã ghi nhận: bài đã lên" : "Đã đặt lại: lần sau đăng lại", "ok");
      lan.refetch();
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
  };

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-[380px_minmax(0,1fr)]">
      <Card className="self-start">
        <CardHeader title="Reup bài đăng" goiY="Bài cộng đồng (ảnh + chữ) của kênh YouTube → Page Facebook. Link và dòng «Nguồn:» luôn bị bỏ; mỗi bài chỉ đăng một lần lên mỗi nơi." />
        <div className="space-y-3 p-4">
          <Field label="Kênh YouTube nguồn (Kênh đã lưu)">
            <select className="o-nhap" value={f.kenh_id} onChange={(e) => setF({ ...f, kenh_id: e.target.value })}>
              <option value="">— Chọn kênh —</option>
              {kenhYt.map((k) => (
                <option key={k.id} value={k.id}>
                  {k.name_vi || k.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Nơi đăng Facebook">
            <select className="o-nhap" value={f.dich_id} onChange={(e) => setF({ ...f, dich_id: e.target.value })}>
              <option value="">— Chọn nơi đăng —</option>
              {noiFb.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.ten}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Số bài mới nhất được quét (1–30)">
            <input type="number" min={1} max={30} className="o-nhap so" value={f.gioi_han} onChange={(e) => setF({ ...f, gioi_han: Math.max(1, Math.min(30, Number(e.target.value))) })} />
          </Field>
          {(
            [
              ["dich_sang_vi", "Dịch sang tiếng Việt"],
              ["ai_chinh_sua", "Nhờ AI viết lại gọn, bỏ tên nguồn"],
            ] as const
          ).map(([k, n]) => (
            <label key={k} className="flex items-center justify-between text-[13px]">
              {n}
              <Switch checked={f[k]} label={n} onChange={(v) => setF({ ...f, [k]: v })} />
            </label>
          ))}
          <label className="flex items-center justify-between text-[13px]">
            <span className={f.chay_thu ? "" : "text-err"}>{f.chay_thu ? "Chạy thử (dừng trước nút Đăng)" : "Đăng thật (công khai)"}</span>
            <Switch checked={!f.chay_thu} danger label="Đăng thật" onChange={(v) => setF({ ...f, chay_thu: !v })} />
          </label>
          <Button variant={f.chay_thu ? "secondary" : "primary"} size="md" className="w-full" icon={<Send className="size-4" />} disabled={!f.kenh_id || !f.dich_id || dangChay} onClick={chay}>
            {f.chay_thu ? "Chạy thử" : "Chạy và đăng"}
          </Button>
        </div>
      </Card>
      <Card>
        <CardHeader title="Tiến trình" actions={r ? <Badge tone={dangChay ? "run" : r.loi ? "err" : "ok"} dot pulse={dangChay}>{dangChay ? "Đang chạy" : "Xong"}</Badge> : null} />
        {!lanId ? (
          <Empty title="Chưa chạy lần nào trong phiên này" />
        ) : !r ? (
          <SkeletonRows n={5} />
        ) : (
          <div className="space-y-4 p-4">
            {r.loi && <ErrorBox error={r.loi} />}
            <ol className="flex flex-wrap gap-2">
              {(r.buoc ?? []).map((b) => (
                <li key={b.ma} className="flex items-center gap-1.5 rounded-md border border-line px-2 py-1 text-[12px]" title={b.ghi_chu}>
                  <Dot tone={b.trang_thai === "done" || b.trang_thai === "skip" ? "ok" : b.trang_thai === "run" ? "run" : b.trang_thai === "error" ? "err" : "idle"} pulse={b.trang_thai === "run"} />
                  {b.ten ?? TEN_BUOC[b.ma] ?? b.ma}
                </li>
              ))}
            </ol>
            <ul className="divide-y divide-line rounded-lg border border-line">
              {(r.bai ?? []).map((b) => (
                <li key={b.khoa} className={cn("px-3 py-2.5 text-[12.5px]", !b.chon && "opacity-60")}>
                  <div className="flex items-start gap-2">
                    <Dot tone={b.dang === "xong" || b.dang === "chay_thu" ? "ok" : b.dang === "loi" || b.dang === "kiem_tra" ? "err" : b.dang === "dang" ? "run" : "idle"} className="mt-1.5" />
                    <p className="line-clamp-3 min-w-0 flex-1 whitespace-pre-wrap">{b.ket_qua || b.noi_dung}</p>
                    {b.so_anh ? <Tag>{b.so_anh} ảnh</Tag> : null}
                  </div>
                  <p className={cn("mt-1 pl-4 text-[11.5px]", b.loi ? "text-err" : "text-subtle")}>{b.loi || b.ghi_chu || b.ly_do || (b.chon ? "Chờ tới lượt" : "Bỏ qua")}</p>
                  {b.dang === "kiem_tra" && !dangChay && (
                    <div className="mt-1.5 flex gap-1.5 pl-4">
                      <Button size="xs" onClick={() => datLai(b.khoa, "da_dang")}>Bài đã lên Facebook</Button>
                      <Button size="xs" variant="ghost" onClick={() => datLai(b.khoa, "chua")}>Chưa lên, cho đăng lại</Button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
            {f.chay_thu && !dangChay && (
              <a href="/api/bai-dang/chay-thu.png" target="_blank" rel="noreferrer" className="text-[12px] text-accent hover:underline">
                Xem ảnh chụp trình soạn bài lúc dừng chạy thử
              </a>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}

export function ChayThuCong() {
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") === "bai" ? "bai" : sp.get("tab") === "ghep" ? "ghep" : "video";
  const qt = useQuyTrinh();
  const dangChay = useMemo(() => (qt.data?.workflows ?? []).filter((w) => w.run?.status === "running").length, [qt.data]);
  return (
    <>
      <PageHeader
        title="Chạy thủ công"
        goiY="Xử lý ngay video bạn chọn (theo quy trình có sẵn hoặc tuỳ chọn riêng), ghép tiếng vào video khác, hoặc reup bài đăng ảnh + chữ. Cùng logic với dây chuyền tự động."
        actions={
          <>
            {dangChay > 0 && <Badge tone="run" dot pulse>{so(dangChay)} quy trình đang chạy</Badge>}
          </>
        }
      />
      <Seg
        className="mb-4"
        size="md"
        value={tab}
        onChange={(v) => setSp(v === "video" ? {} : { tab: v }, { replace: true })}
        items={[
          { value: "video", label: "Xử lý video đã chọn" },
          { value: "ghep", label: "Ghép tiếng vào video khác" },
          { value: "bai", label: "Reup bài đăng" },
        ]}
      />
      {tab === "bai" ? <ReupBaiDang /> : tab === "ghep" ? <GhepTieng /> : <XuLyVideo />}
    </>
  );
}
