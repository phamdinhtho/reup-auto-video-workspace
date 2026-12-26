// Kiểm tra tính năng: lấy danh sách kiểm tra (GET /api/health/checks) rồi chạy từng cái (POST /api/health/run/{id}), song song 4 cái,
// mỗi cái hết hạn sau 2 phút. Chỉ đọc ở phía AutoReup (không đăng, không tải vào Kho). Kết quả lần trước nhớ để báo cái nào mới hỏng.
import { useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ClipboardCopy, FlaskConical, Play } from "lucide-react";
import { get } from "@/lib/api";
import { docLuu, ghiLuu, saoChep } from "@/lib/clipboard";
import { ngayGio } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge, Button, Card, CardHeader, Dot, ErrorBox, Meter, PageHeader, SkeletonRows, Switch } from "@/components/ui/core";
import { useToast } from "@/components/ui/feedback";
import type { Tone } from "@/components/ui/tone";

interface Kt {
  id: string;
  group: string;
  name: string;
  deep: boolean;
  platform: string | null;
}
type St = "idle" | "queued" | "running" | "ok" | "warn" | "fail" | "skip";
interface Kq {
  status: St;
  detail?: string;
  hint?: string;
  ms?: number;
}
const ST: Record<St, { nhan: string; tone: Tone }> = {
  idle: { nhan: "Chưa chạy", tone: "idle" },
  queued: { nhan: "Đang chờ", tone: "idle" },
  running: { nhan: "Đang thử", tone: "run" },
  ok: { nhan: "Ổn", tone: "ok" },
  warn: { nhan: "Cần chú ý", tone: "warn" },
  fail: { nhan: "Lỗi", tone: "err" },
  skip: { nhan: "Bỏ qua", tone: "idle" },
};
const XAU: St[] = ["warn", "fail"];
const K_LAST = "clipnest-health-last";
const K_MAU = "clipnest-health-samples";

export function KiemTra() {
  const toast = useToast();
  const q = useQuery({ queryKey: ["health-checks"], queryFn: ({ signal }) => get<{ groups: { id: string; label: string }[]; checks: Kt[] }>("/api/health/checks", signal), staleTime: Infinity });
  const [kq, setKq] = useState<Record<string, Kq>>({});
  const [chay, setChay] = useState(false);
  const [sau, setSau] = useState(false);
  const [chiXau, setChiXau] = useState(false);
  const [mau, setMau] = useState<Record<string, string>>(() => docLuu(K_MAU, {}));
  const [soSanh, setSoSanh] = useState<{ xau: string[]; on: string[]; luc: number } | null>(null);
  const luc = useRef(0);
  const checks = q.data?.checks ?? [];
  const lanTruoc = useMemo(() => docLuu<{ at: number; status: Record<string, St> } | null>(K_LAST, null), [chay]); // eslint-disable-line react-hooks/exhaustive-deps

  const goi = async (c: Kt): Promise<Kq> => {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 120_000);
    try {
      const res = await fetch(`/api/health/run/${encodeURIComponent(c.id)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sau: c.deep && sau, url: (c.platform && mau[c.platform]) || "" }),
        signal: ctl.signal,
      });
      const d = await res.json().catch(() => ({}));
      if (!res.ok) return { status: "fail", detail: typeof d.detail === "string" ? d.detail : `Máy chủ trả mã ${res.status}` };
      return d as Kq;
    } catch (e) {
      return { status: "fail", detail: (e as Error).name === "AbortError" ? "Quá 2 phút không có kết quả: kiểm tra này bị treo." : "Không gọi được AutoReup (đã tắt hoặc đang khởi động lại?)." };
    } finally {
      clearTimeout(t);
    }
  };

  const chayHet = async () => {
    if (chay || !checks.length) return;
    setChay(true);
    setSoSanh(null);
    luc.current = Date.now();
    const truoc = docLuu<{ at: number; status: Record<string, St> } | null>(K_LAST, null);
    const ra: Record<string, Kq> = Object.fromEntries(checks.map((c) => [c.id, { status: "queued" as St }]));
    setKq({ ...ra });
    const hang = [...checks];
    const tho = async () => {
      for (let c = hang.shift(); c; c = hang.shift()) {
        ra[c.id] = { status: "running" };
        setKq({ ...ra });
        ra[c.id] = await goi(c);
        setKq({ ...ra });
      }
    };
    await Promise.all(Array.from({ length: Math.min(4, checks.length) }, tho));
    const now = Object.fromEntries(checks.map((c) => [c.id, ra[c.id]?.status ?? "idle"])) as Record<string, St>;
    if (truoc?.status)
      setSoSanh({
        xau: Object.keys(now).filter((id) => XAU.includes(now[id]) && truoc.status[id] && !XAU.includes(truoc.status[id])),
        on: Object.keys(now).filter((id) => !XAU.includes(now[id]) && XAU.includes(truoc.status[id])),
        luc: truoc.at,
      });
    ghiLuu(K_LAST, { at: luc.current, status: now });
    setChay(false);
  };

  const dem = { ok: 0, warn: 0, fail: 0, skip: 0 };
  for (const c of checks) {
    const s = kq[c.id]?.status;
    if (s && s in dem) dem[s as keyof typeof dem]++;
  }
  const xong = dem.ok + dem.warn + dem.fail + dem.skip;
  const ten = (id: string) => checks.find((c) => c.id === id)?.name ?? id;

  const baoCao = () => {
    const mark: Partial<Record<St, string>> = { ok: "ỔN", warn: "CẦN CHÚ Ý", fail: "LỖI", skip: "BỎ QUA" };
    const l = [`Kiểm tra tính năng AutoReup, ${ngayGio(luc.current / 1000)}`];
    for (const g of q.data?.groups ?? []) {
      const it = checks.filter((c) => c.group === g.id && mark[kq[c.id]?.status ?? "idle"]);
      if (!it.length) continue;
      l.push("", `## ${g.label}`);
      for (const c of it) {
        const r = kq[c.id];
        l.push(`- [${mark[r.status]}] ${c.name}: ${r.detail ?? ""}${r.hint && XAU.includes(r.status) ? ` (Cách xử lý: ${r.hint})` : ""}`);
      }
    }
    return l.join("\n");
  };

  return (
    <>
      <PageHeader
        title="Kiểm tra tính năng"
        goiY="Một nút chạy thử mọi tính năng (ffmpeg, yt-dlp, phân tích video từng nền tảng, AI, giọng đọc, Kho...) và báo cái nào lỗi kèm cách xử lý. Không đăng, không tải gì vào Kho."
        actions={
          <>
            <label className="flex items-center gap-2 text-[12.5px] text-muted" title="Mở cửa sổ trình duyệt thật để kiểm AI web (chậm hơn)">
              <Switch checked={sau} onChange={setSau} label="Kiểm tra sâu" size="sm" /> Kiểm tra sâu
            </label>
            <Button size="md" icon={<ClipboardCopy className="size-3.5" />} disabled={!xong || chay} onClick={async () => toast((await saoChep(baoCao())) ? "Đã sao chép báo cáo" : "Trình duyệt chặn sao chép", "ok")}>
              Sao chép báo cáo
            </Button>
            <Button size="md" variant="primary" icon={<Play className="size-3.5" />} loading={chay} disabled={!checks.length} onClick={chayHet}>
              Chạy kiểm tra
            </Button>
          </>
        }
      />
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-4">
          <Card className="p-4">
            <div className="flex flex-wrap items-center gap-3">
              {(["ok", "warn", "fail", "skip"] as const).map((s) => (
                <span key={s} className="flex items-center gap-1.5 text-[13px]">
                  <Dot tone={ST[s].tone} /> {ST[s].nhan}: <b className="so">{dem[s]}</b>
                </span>
              ))}
              <span className="ml-auto text-[12px] text-subtle">
                {chay ? `Đã xong ${xong}/${checks.length}` : lanTruoc?.at ? `Lần chạy trước: ${ngayGio(lanTruoc.at / 1000)}` : "Chưa chạy lần nào"}
              </span>
              <label className="flex items-center gap-2 text-[12.5px] text-muted">
                <Switch checked={chiXau} onChange={setChiXau} label="Chỉ hiện mục chưa ổn" size="sm" /> Chỉ mục chưa ổn
              </label>
            </div>
            {chay && <Meter value={checks.length ? xong / checks.length : 0} className="mt-3" />}
            {soSanh && (
              <p className={cn("mt-3 rounded-md px-3 py-2 text-[12.5px]", soSanh.xau.length ? "bg-err/8 text-err" : "bg-ok/8 text-ok")}>
                So với lần trước ({ngayGio(soSanh.luc / 1000)}): {soSanh.xau.length ? `mới chưa ổn: ${soSanh.xau.map(ten).join(", ")}. ` : ""}
                {soSanh.on.length ? `đã ổn lại: ${soSanh.on.map(ten).join(", ")}.` : ""}
                {!soSanh.xau.length && !soSanh.on.length ? "không có thay đổi." : ""}
              </p>
            )}
          </Card>
          {q.isPending ? (
            <Card>
              <SkeletonRows n={8} />
            </Card>
          ) : q.isError ? (
            <ErrorBox error={q.error} onRetry={() => q.refetch()} />
          ) : (
            (q.data?.groups ?? []).map((g) => {
              const it = checks.filter((c) => c.group === g.id && (!chiXau || XAU.includes(kq[c.id]?.status ?? "idle")));
              if (!it.length) return null;
              const xau = it.filter((c) => XAU.includes(kq[c.id]?.status ?? "idle")).length;
              return (
                <Card key={g.id}>
                  <CardHeader title={g.label} actions={xau ? <Badge tone="err">{xau} mục chưa ổn</Badge> : xong ? <Badge tone="ok">Ổn</Badge> : null} />
                  <ul className="divide-y divide-line">
                    {it.map((c) => {
                      const r = kq[c.id] ?? { status: "idle" as St };
                      const s = ST[r.status] ?? ST.idle;
                      return (
                        <li key={c.id} className={cn("grid grid-cols-[110px_minmax(0,1fr)_60px] gap-3 px-4 py-2.5", r.status === "fail" && "bg-err/5", r.status === "warn" && "bg-warn/5")}>
                          <Badge tone={s.tone} dot pulse={r.status === "running"}>
                            {s.nhan}
                          </Badge>
                          <div className="min-w-0">
                            <div className="text-[13px] font-medium">
                              {c.name} {c.deep && <span className="text-[11px] font-normal text-subtle">· có kiểm tra sâu</span>}
                            </div>
                            {r.detail && <p className="mt-0.5 text-[12px] leading-5 text-muted">{r.detail}</p>}
                            {r.hint && XAU.includes(r.status) && <p className="mt-0.5 text-[12px] leading-5 text-warn">Cách xử lý: {r.hint}</p>}
                          </div>
                          <span className="so text-right text-[11.5px] text-subtle">{r.ms ? (r.ms >= 1000 ? `${(r.ms / 1000).toFixed(1)}s` : `${r.ms}ms`) : ""}</span>
                        </li>
                      );
                    })}
                  </ul>
                </Card>
              );
            })
          )}
        </div>
        <Card className="self-start">
          <CardHeader icon={<FlaskConical className="size-4" />} title="Video mẫu" goiY="Link video dùng để thử phân tích từng nền tảng. Để trống: dùng video trong Kho hoặc mẫu có sẵn." />
          <div className="space-y-2.5 p-4">
            {checks
              .filter((c) => c.platform)
              .map((c) => (
                <label key={c.id} className="block space-y-1">
                  <span className="text-[12px] text-muted">{c.platform}</span>
                  <input
                    type="url"
                    className="o-nhap-nho w-full"
                    placeholder={`Link video ${c.platform}`}
                    value={mau[c.platform!] ?? ""}
                    onChange={(e) => {
                      const m = { ...mau };
                      if (e.target.value.trim()) m[c.platform!] = e.target.value.trim();
                      else delete m[c.platform!];
                      setMau(m);
                      ghiLuu(K_MAU, m);
                    }}
                  />
                </label>
              ))}
          </div>
        </Card>
      </div>
    </>
  );
}
