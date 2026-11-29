// Đăng & nơi đăng: đăng nhập từng nền tảng, các nơi đăng đã lưu, hàng đợi đăng bằng trình duyệt và việc đăng tự động của tầng Studio.
import { useState } from "react";
import { Link } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { CircleStop, ExternalLink, LogIn, MessageSquare, Plus, RefreshCw, Send, ShieldAlert, Trash2, UploadCloud } from "lucide-react";
import { del, enc, post } from "@/lib/api";
import { useBinhLuanFb, useDang, useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { NoiDang, ViecDang, ViecLich } from "@/api/types";
import { cn } from "@/lib/cn";
import { ngayGio, so, tuongDoi } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, IconButton, LinkButton, PageHeader, SkeletonRows, Switch } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";
import type { Tone } from "@/components/ui/tone";
import { DongViec } from "@/features/DongViec";
import { HopThoaiViec } from "@/features/HopThoaiViec";

const NT: Record<string, string> = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };
const TT: Record<string, { nhan: string; tone: Tone }> = {
  queued: { nhan: "Chờ lượt", tone: "idle" },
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

/** Kết quả ảnh bìa của lần đăng gần nhất lên nơi này (28/11/2026): kênh YouTube chưa xác minh số điện thoại thì không cho đặt ảnh bìa riêng. */
function AnhBiaGanNhat({ n }: { n: NoiDang }) {
  const ab = n.anh_bia;
  if (!ab) return null;
  const ngan = n.nen_tang === "youtube" && ab.giay != null && ab.giay <= 180;
  const [chu, tone] =
    ab.kq === "da_dat"
      ? ["Ảnh bìa riêng: đã đặt", "text-subtle"]
      : ab.kq === "khong_cho"
        ? ngan
          ? ["Ảnh bìa: video ngắn (Shorts) không đặt ảnh bìa riêng được", "text-subtle"]
          : [n.nen_tang === "youtube" ? "Ảnh bìa: YouTube không cho đặt (kênh chưa xác minh số điện thoại?)" : "Ảnh bìa: không đặt được", "text-warn"]
        : ab.kq === "chua_thay"
          ? ["Ảnh bìa: đã đặt nhưng chưa thấy nhận", "text-warn"]
          : ab.kq === "khong_co"
            ? ["Ảnh bìa: thành phẩm không có ảnh bìa riêng", "text-subtle"]
            : ["Ảnh bìa: nơi này chưa tự đặt được", "text-subtle"];
  return (
    <div className={cn("truncate text-[11.5px]", tone)} title={`Lần đăng gần nhất ${ngayGio(ab.luc)}`}>
      {chu} · {tuongDoi(ab.luc)}
    </div>
  );
}

const TT_BL: Record<string, { nhan: string; tone: Tone }> = {
  cho: { nhan: "Chờ", tone: "idle" },
  da_bam: { nhan: "Cần xác nhận", tone: "warn" },
  xong: { nhan: "Đã bình luận", tone: "ok" },
  loi: { nhan: "Không được", tone: "err" },
  bo_qua: { nhan: "Bỏ qua", tone: "idle" },
};

/** Bình luận link YouTube vào bài Facebook (Page) (28/11/2026): luồng nền 5 phút một lần. Từ 29/11/2026 là công tắc riêng của quy trình («Bình luận link YouTube dưới
 * bài Facebook»), cho mọi bài Facebook lên trong lúc bật: bản rút gọn → link video dài, video đầy đủ → link của chính nó. */
function BinhLuanFbThe() {
  const q = useBinhLuanFb();
  const tt = useThaoTac();
  const d = q.data;
  if (q.isError) return null;
  return (
    <Card>
      <CardHeader
        icon={<MessageSquare className="size-4" />}
        title="Bình luận link YouTube trên Facebook"
        sub={d ? (d.bat ? `Bài Facebook (Page) của quy trình bật «Bình luận link YouTube» được bình luận dưới tên Page, ${Math.round(d.nhip / 60)} phút quét một lần` : "Luồng nền đang tắt (BINH_LUAN_FB=0)") : undefined}
        actions={
          d ? (
            <Button size="xs" variant="subtle" loading={d.dang_chay} onClick={() => tt.binhLuanFbChay()} title="Quét ngay các bài đã tới hạn">
              {d.dang_chay ? "Đang chạy..." : "Chạy ngay"}
            </Button>
          ) : null
        }
      />
      {d?.lech_tu_cach && (
        <div className="space-y-1.5 border-b border-line bg-err/10 px-4 py-2.5 text-[12px]">
          <div className="font-medium text-err">
            Phiên Facebook có thể vẫn ở tư cách «{d.lech_tu_cach.dang}»: đang chặn đăng lên tài khoản cá nhân «{d.lech_tu_cach.can}».
          </div>
          <div className="flex gap-2">
            <Button size="xs" variant="primary" onClick={() => tt.tuCachFbChuyenVe()}>
              Tự chuyển về
            </Button>
            <Button size="xs" variant="subtle" onClick={() => tt.tuCachFbDaSua()}>
              Tôi đã chuyển về
            </Button>
          </div>
        </div>
      )}
      {q.isPending ? (
        <SkeletonRows n={2} />
      ) : !d?.bai.length ? (
        <Empty title="Chưa có bài nào">Bật "Facebook chỉ đăng bản rút gọn, bình luận link YouTube" trong quy trình; bài sẽ hiện ở đây khi bản rút gọn đã lên Facebook.</Empty>
      ) : (
        <ul className="divide-y divide-line">
          {d.bai.slice(0, 12).map((b) => {
            const s = TT_BL[b.trang_thai] ?? { nhan: b.trang_thai, tone: "idle" as Tone };
            return (
              <li key={b.ma} className="grid grid-cols-[110px_minmax(0,1fr)_auto] items-start gap-3 px-4 py-2.5">
                <Badge tone={s.tone} dot>
                  {s.nhan}
                </Badge>
                <div className="min-w-0">
                  <div className="truncate text-[13px] font-medium" title={b.tieu_de}>
                    {b.tieu_de || b.ma}
                  </div>
                  <p className={cn("truncate text-[11.5px]", b.loi && b.trang_thai !== "xong" ? "text-warn" : "text-subtle")} title={b.loi ?? b.noi_dung}>
                    {b.trang_thai === "xong" ? (b.da_co ? "Đã có bình luận từ trước" : b.noi_dung) : (b.loi ?? "Chờ tới hạn")}
                    {b.lan_thu ? ` · ${b.lan_thu} lần thử` : ""}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="so text-[11.5px] text-subtle" title={ngayGio(b.xong_luc ?? b.lan_cuoi ?? b.thay_luc)}>
                    {tuongDoi(b.xong_luc ?? b.lan_cuoi ?? b.thay_luc)}
                  </span>
                  {b.trang_thai === "da_bam" && (
                    <>
                      <Button size="xs" variant="subtle" onClick={() => tt.binhLuanFbDatLai(b.ma, true)} title="Đã xem trên Facebook: bình luận đã có">
                        Đã có
                      </Button>
                      <Button size="xs" variant="subtle" onClick={() => tt.binhLuanFbDatLai(b.ma, false)} title="Chưa có bình luận: thử lại ở lượt tới">
                        Chưa có
                      </Button>
                    </>
                  )}
                  {b.trang_thai === "loi" && (
                    <Button size="xs" variant="subtle" onClick={() => tt.binhLuanFbDatLai(b.ma, false)}>
                      Thử lại
                    </Button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

function DongViecDang({ v }: { v: ViecDang }) {
  const tt = useThaoTac();
  const s = TT[v.trang_thai] ?? { nhan: v.trang_thai, tone: "idle" as Tone };
  const dangChay = v.trang_thai === "running" || v.trang_thai === "queued";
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

function ThemNoiDang({ onXong }: { onXong: () => void }) {
  const toast = useToast();
  const [f, setF] = useState<{ nen_tang: "youtube" | "facebook" | "tiktok"; loai: "page" | "ca_nhan"; url: string; ten: string }>({ nen_tang: "youtube", loai: "page", url: "", ten: "" });
  const [dang, setDang] = useState(false);
  const canLink = !(f.nen_tang === "facebook" && f.loai === "ca_nhan");
  const goiY = f.nen_tang === "youtube" ? "https://studio.youtube.com/channel/UC..." : f.nen_tang === "tiktok" ? "https://www.tiktok.com/@ten-kenh" : "Link Meta Business Suite có asset_id=...";
  return (
    <form
      className="space-y-2 border-t border-line px-4 py-3"
      onSubmit={async (e) => {
        e.preventDefault();
        setDang(true);
        try {
          await post("/api/dang/dich", { nen_tang: f.nen_tang, ten: f.ten.trim(), url: canLink ? f.url.trim() : "", loai: f.nen_tang === "facebook" ? f.loai : null });
          toast("Đã lưu nơi đăng", "ok");
          setF({ ...f, url: "", ten: "" });
          onXong();
        } catch (er) {
          toast(er instanceof Error ? er.message : String(er), "err");
        }
        setDang(false);
      }}
    >
      <div className="nhan-nho">Thêm nơi đăng</div>
      <div className="flex gap-2">
        <select className="o-nhap-nho" value={f.nen_tang} onChange={(e) => setF({ ...f, nen_tang: e.target.value as typeof f.nen_tang })}>
          <option value="youtube">YouTube</option>
          <option value="facebook">Facebook</option>
          <option value="tiktok">TikTok</option>
        </select>
        {f.nen_tang === "facebook" && (
          <select className="o-nhap-nho" value={f.loai} onChange={(e) => setF({ ...f, loai: e.target.value as typeof f.loai })}>
            <option value="page">Page</option>
            <option value="ca_nhan">Tài khoản cá nhân</option>
          </select>
        )}
        <input className="o-nhap-nho min-w-0 flex-1" placeholder="Tên gợi nhớ (tuỳ chọn)" value={f.ten} maxLength={80} onChange={(e) => setF({ ...f, ten: e.target.value })} />
      </div>
      {canLink && <input className="o-nhap-nho w-full" placeholder={goiY} value={f.url} maxLength={400} onChange={(e) => setF({ ...f, url: e.target.value })} />}
      <div className="flex items-center gap-2">
        <span className="text-[11.5px] text-subtle">Video đăng lên tài khoản đang đăng nhập của nền tảng đó.</span>
        <Button type="submit" size="xs" variant="primary" className="ml-auto" icon={<Plus className="size-3" />} loading={dang} disabled={canLink && !f.url.trim().toLowerCase().startsWith("https://")}>
          Lưu nơi đăng
        </Button>
      </div>
    </form>
  );
}

export function Dang() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const lam = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      toast(ok, "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    qc.invalidateQueries({ queryKey: ["dang"] });
  };
  const dang = useDang();
  const tang = useTang();
  const tt = useThaoTac();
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
            <Link to="/reels" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[13px] font-medium hover:border-line-strong">
              <UploadCloud className="size-3.5" /> Đăng tay (Reels)
            </Link>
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
              <p className="mt-2 text-[12px] text-muted">{ok ? `Đăng nhập lúc ${ngayGio(n.dang_nhap_luc)}` : "Cần đăng nhập trước khi bật việc đăng."}</p>
              {n.dang_nhap?.message && <p className="mt-1 text-[11.5px] text-subtle">{n.dang_nhap.message}</p>}
              <div className="mt-2 flex items-center gap-2">
                <span className="text-[12px] text-subtle">{so((d?.dich ?? []).filter((x) => x.nen_tang === k).length)} nơi đăng</span>
                {n.dang_nhap?.state === "waiting" ? (
                  <Button size="xs" variant="danger" className="ml-auto" onClick={() => lam(() => post(`/api/dang/dang-nhap/${k}/huy`), "Đã huỷ đăng nhập")}>
                    Huỷ đăng nhập
                  </Button>
                ) : (
                  <Button size="xs" className="ml-auto" icon={<LogIn className="size-3" />} onClick={() => lam(() => post(`/api/dang/dang-nhap/${k}`), "Đã mở cửa sổ đăng nhập trên máy chạy AutoReup (dùng tài khoản phụ)")}>
                    {ok ? "Đăng nhập lại" : "Đăng nhập"}
                  </Button>
                )}
              </div>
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
          <BinhLuanFbThe />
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
                          <AnhBiaGanNhat n={n} />
                        </div>
                        {n.nen_tang === "youtube" && (
                          <label className="flex shrink-0 items-center gap-1.5 text-[11.5px] text-muted" title={'Bộ đăng chọn "Có, video này dành cho trẻ em" cho kênh này'}>
                            Trẻ em
                            <Switch size="sm" checked={!!n.tre_em} label={`Video của «${n.ten}» dành cho trẻ em`} onChange={(v) => tt.suaNoiDang(n.id, n.ten, { tre_em: v })} />
                          </label>
                        )}
                        <IconButton label="Lấy lại tên và logo" onClick={() => lam(() => post(`/api/dang/dich/${enc(n.id)}/thong-tin`), "Đang lấy tên và logo (mở trình duyệt ẩn)")}>
                          <RefreshCw className="size-3.5" />
                        </IconButton>
                        <IconButton
                          label="Xoá nơi đăng"
                          className="hover:text-err"
                          onClick={async () => (await confirm({ title: `Xoá nơi đăng «${n.ten}»?`, body: "Việc đăng tự động đang chọn nơi này sẽ không đăng được lên đây nữa. Bài đã đăng không bị ảnh hưởng.", confirm: "Xoá", danger: true })) && lam(() => del(`/api/dang/dich/${enc(n.id)}`), "Đã xoá nơi đăng")}
                        >
                          <Trash2 className="size-3.5" />
                        </IconButton>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
          <ThemNoiDang onXong={() => qc.invalidateQueries({ queryKey: ["dang"] })} />
        </Card>
      </div>
      <HopThoaiViec open={!!hop} onClose={() => setHop(null)} tang="studio" viec={hop?.viec} />
    </>
  );
}
