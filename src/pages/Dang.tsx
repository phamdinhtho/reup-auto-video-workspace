// Đăng & nơi đăng: đăng nhập từng nền tảng, các nơi đăng đã lưu, hàng đợi đăng bằng trình duyệt và việc đăng tự động của tầng Studio.
import { useState } from "react";
import { CircleStop, ExternalLink, Send, ShieldAlert, UploadCloud } from "lucide-react";
import { useDang, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { NoiDang, ViecDang, ViecLich } from "@/api/types";
import { cn } from "@/lib/cn";
import { legacy } from "@/lib/env";
import { gio, ngayGio, so, tuongDoi } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, LinkButton, PageHeader, SkeletonRows } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";
import { DongViec } from "@/features/DongViec";
import { HopThoaiViec } from "@/features/HopThoaiViec";

const NT: Record<string, string> = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
const TT: Record<string, { nhan: string; tone: Tone }> = {
  cho: { nhan: "Chờ lượt", tone: "idle" },
  chay: { nhan: "Đang đăng", tone: "run" },
  running: { nhan: "Đang đăng", tone: "run" },
  done: { nhan: "Đã đăng", tone: "ok" },
  error: { nhan: "Lỗi", tone: "err" },
  huy: { nhan: "Đã huỷ", tone: "idle" },
};

function AnhNoi({ id, ten }: { id: string; ten: string }) {
  const [loi, setLoi] = useState(false);
  if (loi) return <span className="flex size-8 items-center justify-center rounded-full bg-surface-3 text-[12px] font-semibold text-muted">{ten.slice(0, 1).toUpperCase()}</span>;
  return <img src={`/api/dang/anh/${encodeURIComponent(id)}`} alt="" className="size-8 rounded-full border border-line object-cover" onError={() => setLoi(true)} />;
}

function DongViecDang({ v }: { v: ViecDang }) {
  const tt = useThaoTac();
  const s = TT[v.trang_thai] ?? { nhan: v.trang_thai, tone: "idle" as Tone };
  const dangChay = v.trang_thai === "chay" || v.trang_thai === "running" || v.trang_thai === "cho";
  return (
    <li className="grid grid-cols-[110px_minmax(0,1fr)_auto] items-start gap-3 px-4 py-2.5">
      <div>
        <Badge tone={s.tone} dot pulse={s.tone === "run"}>
          {s.nhan}
        </Badge>
        {v.chay_thu && <div className="mt-1 text-[11px] text-subtle">chạy thử</div>}
      </div>
      <div className="min-w-0">
        <div className="flex items-center gap-2 text-[13px]">
          <span className="text-subtle">{NT[v.nen_tang] ?? v.nen_tang}</span>
          <span className="truncate font-medium">{v.ten}</span>
        </div>
        <p className={cn("truncate text-[11.5px]", v.loi ? "text-err" : "text-subtle")} title={v.loi ?? v.buoc}>
          {v.loi ?? v.buoc}
        </p>
        {v.da_bam && v.trang_thai === "error" && <p className="text-[11.5px] text-warn">Đã bấm Đăng: bài có thể đã lên, kiểm tra trên nền tảng trước khi đăng lại.</p>}
      </div>
      <div className="flex items-center gap-1.5">
        <span className="so text-[11.5px] text-subtle" title={ngayGio(v.cap_nhat ?? v.luc)}>
          {tuongDoi(v.cap_nhat ?? v.luc)}
        </span>
        {v.link && (
          <LinkButton href={v.link} icon={<ExternalLink className="size-3" />}>
            Xem bài
          </LinkButton>
        )}
        {dangChay && (
          <Button size="xs" variant="danger" icon={<CircleStop className="size-3.5" />} onClick={() => tt.dungViecDang(v.id, v.ten)}>
            Dừng
          </Button>
        )}
      </div>
    </li>
  );
}

export function Dang() {
  const dang = useDang();
  const tang = useTang();
  const [hop, setHop] = useState<{ viec?: ViecLich | null } | null>(null);
  const d = dang.data;
  const studio = tang.data?.find((t) => t.tang === "studio");
  const viecDang = (studio?.viec ?? []).filter((v) => v.loai === "dang_thanh_pham");
  const viec = [...(d?.viec ?? [])].sort((a, b) => (b.cap_nhat ?? b.luc) - (a.cap_nhat ?? a.luc));
  const nhomNoi = Object.entries(
    (d?.dich ?? []).reduce<Record<string, NoiDang[]>>((acc, n) => {
      (acc[n.nen_tang] ||= []).push(n);
      return acc;
    }, {}),
  );

  return (
    <>
      <PageHeader
        title="Đăng & nơi đăng"
        sub="Khâu cuối của dây chuyền. Đăng công khai khó thu hồi: việc đăng tự động chỉ chạy với nơi đăng bạn đã chọn, mỗi lần tối đa vài video."
        actions={
          <>
            <LinkButton href={legacy("reels.html")} icon={<UploadCloud className="size-3.5" />} className="h-9 px-3 text-[13px]">
              Đăng tay (Reels)
            </LinkButton>
            <LinkButton href={legacy("noi-dang.html")} icon={<ExternalLink className="size-3.5" />} className="h-9 px-3 text-[13px]">
              Quản lý nơi đăng
            </LinkButton>
          </>
        }
      />
      <div className="mb-5 grid grid-cols-1 gap-3 md:grid-cols-3">
        {Object.entries(d?.nen_tang ?? {}).map(([k, n]) => {
          const ok = !!n.dang_nhap_luc;
          const dang = n.dang_nhap?.state && n.dang_nhap.state !== "idle";
          return (
            <Card key={k} className="p-4">
              <div className="flex items-center gap-2">
                <Dot tone={dang ? "run" : ok ? "ok" : "err"} pulse={!!dang} />
                <span className="text-[14px] font-semibold">{n.ten}</span>
                <Badge tone={ok ? "ok" : "err"} className="ml-auto">
                  {ok ? "Đã đăng nhập" : "Chưa đăng nhập"}
                </Badge>
              </div>
              <p className="mt-2 text-[12px] text-muted">{ok ? `Đăng nhập lúc ${ngayGio(n.dang_nhap_luc)}` : "Đăng nhập ở trang Nơi đăng trước khi bật việc đăng."}</p>
              {n.dang_nhap?.message && <p className="mt-1 text-[11.5px] text-subtle">{n.dang_nhap.message}</p>}
              <p className="mt-2 text-[12px] text-subtle">{so((d?.dich ?? []).filter((x) => x.nen_tang === k).length)} nơi đăng</p>
            </Card>
          );
        })}
      </div>
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(340px,1fr)]">
        <div className="min-w-0 space-y-5">
          <Card>
            <CardHeader
              icon={<ShieldAlert className="size-4" />}
              title="Việc đăng tự động (tầng Studio)"
              sub={`Thành phẩm chờ đăng: ${so(studio?.thong_ke?.cho_dang)} · đã Hoàn thành: ${so(studio?.thong_ke?.hoan_thanh)}`}
            />
            {tang.isPending ? (
              <SkeletonRows n={3} />
            ) : !viecDang.length ? (
              <Empty title="Chưa có việc đăng tự động nào">Tạo ở trang Dây chuyền (nút Khép kín) hoặc Việc lịch → Studio.</Empty>
            ) : (
              <div className="divide-y divide-line">
                {viecDang.map((v) => (
                  <DongViec key={v.id} v={v} onSua={(x) => setHop({ viec: x })} />
                ))}
              </div>
            )}
          </Card>
          <Card>
            <CardHeader icon={<Send className="size-4" />} title="Hàng đợi đăng bằng trình duyệt" sub="Mỗi lần một video, lần lượt TikTok → YouTube → Facebook" actions={<Badge tone="idle">{viec.length} việc</Badge>} />
            {dang.isPending ? (
              <SkeletonRows n={4} />
            ) : !viec.length ? (
              <Empty title="Chưa có việc đăng nào từ lúc server khởi động" />
            ) : (
              <ul className="divide-y divide-line">
                {viec.map((v) => (
                  <DongViecDang key={v.id} v={v} />
                ))}
              </ul>
            )}
          </Card>
        </div>
        <Card>
          <CardHeader title="Nơi đăng đã lưu" sub={d?.trinh_duyet ? "Đăng qua trình duyệt thật (hồ sơ riêng)" : "Chưa có trình duyệt Edge / Chrome"} />
          {dang.isPending ? (
            <SkeletonRows n={5} />
          ) : (
            <div className="divide-y divide-line">
              {nhomNoi.map(([nt, ds]) => (
                <div key={nt} className="px-4 py-3">
                  <div className="nhan-nho mb-2">{NT[nt] ?? nt}</div>
                  <ul className="space-y-2">
                    {ds.map((n) => (
                      <li key={n.id} className="flex items-center gap-2.5">
                        <AnhNoi id={n.id} ten={n.ten} />
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-[13px] font-medium">{n.ten}</div>
                          {n.ten_kenh && n.ten_kenh !== n.ten && <div className="truncate text-[11.5px] text-subtle">{n.ten_kenh}</div>}
                        </div>
                        {n.anh_luc ? <span className="text-[11px] text-subtle">{gio(n.anh_luc)}</span> : null}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
      <HopThoaiViec open={!!hop} onClose={() => setHop(null)} tang="studio" viec={hop?.viec} />
    </>
  );
}
