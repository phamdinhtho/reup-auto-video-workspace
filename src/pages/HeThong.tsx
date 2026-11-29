// AI & hệ thống: từng AI làm việc gì và có sẵn sàng không, máy và công cụ, trình duyệt dùng chung, cơ sở dữ liệu, lỗi gần đây.
import { useEffect, useState, type ReactNode } from "react";
import { Bell, Bot, Database, Globe, HardDriveDownload, ScrollText, ServerCog } from "lucide-react";
import { Link } from "react-router";
import { chuyenLienKet } from "@/lib/lien-ket";
import { useBanTin, useCsdl, useLoiAiTomTat, useNhatKyLoi, useQuanTri, useThongBao, useTrinhDuyet } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import { cn } from "@/lib/cn";
import { dungLuong, gio, ngayGio, rutGon, so, tuongDoi } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, PageHeader, SkeletonRows, Switch, Tag } from "@/components/ui/core";
import { NHAN_AI, toneAi, toneHeThong } from "@/components/ui/tone";

/** Link do server gợi ý (href kiểu "ai.html#..."): có trang React thì chuyển sang, không thì mở giao diện cũ. */
function LienKetServer({ href, className, children }: { href: string; className?: string; children: ReactNode }) {
  const l = chuyenLienKet(href);
  return l.to ? (
    <Link to={l.to} className={className}>
      {children}
    </Link>
  ) : (
    <a href={l.href} target="_blank" rel="noreferrer" className={className}>
      {children}
    </a>
  );
}

/** Bản tin buổi sáng: bật / tắt và giờ tạo (lưu khi rời ô giờ hoặc bấm Enter). Bản tin hiện ở Tổng quan. */
function CaiDatBanTin() {
  const bt = useBanTin();
  const tt = useThaoTac();
  const [gioNhap, setGioNhap] = useState("");
  useEffect(() => {
    if (bt.data) setGioNhap(bt.data.gio);
  }, [bt.data?.gio]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!bt.data) return null;
  const luuGio = () => {
    if (/^([01]\d|2[0-3]):[0-5]\d$/.test(gioNhap) && gioNhap !== bt.data.gio) tt.caiDatBanTin({ gio: gioNhap });
  };
  return (
    <div className="flex flex-wrap items-center gap-2 border-t border-line pt-2.5">
      <span className="text-fg">Bản tin buổi sáng lúc</span>
      <input
        type="time"
        aria-label="Giờ tạo bản tin buổi sáng"
        className="o-nhap-nho w-28"
        value={gioNhap}
        onChange={(e) => setGioNhap(e.target.value)}
        onBlur={luuGio}
        onKeyDown={(e) => e.key === "Enter" && luuGio()}
      />
      <Switch checked={bt.data.bat} label="Bật bản tin buổi sáng" size="sm" onChange={(v) => tt.caiDatBanTin({ bat: v })} />
      <span className="basis-full text-[11.5px]">Tóm tắt những gì dây chuyền làm được từ bản tin trước; xem ở Tổng quan, kèm một thông báo Windows nếu đang bật.</span>
    </div>
  );
}

export function HeThong() {
  const qt = useQuanTri();
  const td = useTrinhDuyet();
  const csdl = useCsdl();
  const loi = useNhatKyLoi();
  const loiAi = useLoiAiTomTat();
  const tb = useThongBao();
  const tt = useThaoTac();
  const ai = qt.data?.ai ?? [];

  return (
    <>
      <PageHeader
        title="AI & hệ thống"
        goiY="Dây chuyền chỉ chạy trơn khi các AI đang dùng đã đăng nhập và máy đủ chỗ. Đỏ = việc cần AI đó sẽ lỗi."
        actions={
          <>
            <Link to="/ai" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[13px] font-medium hover:border-line-strong">
              Cài đặt AI
            </Link>
            <Link to="/kiem-tra" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[13px] font-medium hover:border-line-strong">
              Kiểm tra tính năng
            </Link>
          </>
        }
      />
      <div className="space-y-5">
        <Card>
          <CardHeader icon={<Bot className="size-4" />} title="AI đang dùng" goiY="Vai trò theo công tắc thật; «Lần gọi» chỉ tính từ lúc server khởi động" actions={loiAi.data?.moi ? <Badge tone="warn">{loiAi.data.moi} lỗi AI web chưa xem</Badge> : null} />
          {qt.isPending ? (
            <SkeletonRows n={4} />
          ) : (
            <div className="grid grid-cols-1 gap-px bg-line md:grid-cols-2 2xl:grid-cols-3">
              {ai.map((a) => {
                const tone = toneAi(a.trang_thai);
                return (
                  <div key={a.ma} className={cn("bg-surface p-4", !a.bat && "opacity-70")}>
                    <div className="flex items-center gap-2">
                      <Dot tone={tone} />
                      <span className="text-[13.5px] font-semibold">{a.ten}</span>
                      <Badge tone={tone} className="ml-auto">
                        {NHAN_AI[a.trang_thai] ?? a.trang_thai}
                      </Badge>
                    </div>
                    {a.trang_thai !== "san_sang" && <p className={cn("mt-1.5 text-[12px] leading-5", tone === "err" ? "text-err" : "text-muted")}>{a.ly_do}</p>}
                    <div className="mt-2 flex flex-wrap gap-1">
                      {a.vai_tro.length ? a.vai_tro.map((v) => <Tag key={v}>{v}</Tag>) : <span className="text-[12px] text-subtle">Không dùng cho việc nào</span>}
                    </div>
                    <div className="mt-2.5 grid grid-cols-2 gap-2 text-[11.5px] text-subtle">
                      <span>Đăng nhập: {a.dang_nhap ? (a.dang_nhap_luc === "CLI" ? "qua CLI" : gio(a.dang_nhap_luc)) : "chưa"}</span>
                      <span className="text-right">
                        Lần gọi: {a.lan_cuoi.luc ? `${tuongDoi(a.lan_cuoi.luc)} · ${a.lan_cuoi.ok ? "tốt" : "lỗi"}` : "chưa có"}
                      </span>
                    </div>
                    {a.nghi_giay > 0 && <p className="mt-1.5 text-[11.5px] text-warn">Đang nghỉ vì hết lượt thêm {Math.ceil(a.nghi_giay / 60)} phút</p>}
                    {a.lan_cuoi.loi && <p className="mt-1.5 line-clamp-2 text-[11.5px] text-err/90">{a.lan_cuoi.loi}</p>}
                  </div>
                );
              })}
            </div>
          )}
        </Card>

        <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
          <Card>
            <CardHeader icon={<ServerCog className="size-4" />} title="Máy và công cụ" />
            {qt.isPending ? (
              <SkeletonRows n={6} />
            ) : (
              <ul className="divide-y divide-line">
                {(qt.data?.he_thong ?? []).map((h) => (
                  <li key={h.ma} className="flex items-start gap-3 px-4 py-2.5">
                    <Dot tone={toneHeThong(h.trang_thai)} className="mt-1.5" />
                    <div className="min-w-0 flex-1">
                      <div className="text-[13px] font-medium">{h.ten}</div>
                      <div className="text-[12px] text-muted">{h.chi_tiet}</div>
                    </div>
                    {h.href && (
                      <LienKetServer href={h.href} className="text-[12px] text-accent hover:underline">
                        Mở
                      </LienKetServer>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <div className="space-y-5">
            <Card>
              <CardHeader icon={<Globe className="size-4" />} title="Trình duyệt dùng chung" goiY="Một Edge / Chrome cho mọi AI web và việc đăng; mỗi tính năng là một cửa sổ" />
              {td.data ? (
                <div className="space-y-3 px-4 py-3">
                  <div className="flex flex-wrap gap-1.5">
                    <Badge tone={td.data.running ? "ok" : "idle"} dot>
                      {td.data.running ? "Đang chạy" : "Chưa mở"}
                    </Badge>
                    <Badge tone="idle">{td.data.enabled ? "Dùng chung: bật" : "Dùng chung: tắt"}</Badge>
                    <Badge tone="idle">{td.data.visible ? "Hiện cửa sổ" : "Chạy ẩn"}</Badge>
                    {td.data.login_window && <Badge tone="warn">Đang mở cửa sổ đăng nhập</Badge>}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {td.data.windows.map((w, i) => (
                      <Tag key={i}>
                        {w.owner === "autoreup" ? "AutoReup" : "Bạn"} · {w.host || "trống"}
                      </Tag>
                    ))}
                  </div>
                </div>
              ) : (
                <SkeletonRows n={2} />
              )}
            </Card>
            <Card>
              <CardHeader
                icon={<Database className="size-4" />}
                title="Cơ sở dữ liệu"
                sub={csdl.data ? `${csdl.data.file} · ${dungLuong(csdl.data.bytes)}` : undefined}
                actions={
                  <Button size="sm" icon={<HardDriveDownload className="size-3.5" />} onClick={() => tt.saoLuuCsdl()}>
                    Sao lưu ngay
                  </Button>
                }
              />
              <p className="px-4 py-3 text-[12px] text-muted">
                {qt.data?.he_thong.find((h) => h.ma === "csdl")?.chi_tiet ?? "Sao lưu tự động mỗi ngày, giữ 7 bản."}
              </p>
            </Card>
            <Card>
              <CardHeader
                icon={<Bell className="size-4" />}
                title="Thông báo của Windows"
                goiY="Báo ngay trên máy khi «Cần chú ý» có lỗi hoặc cảnh báo mới; bấm vào thông báo để mở giao diện"
                actions={
                  tb.data ? (
                    <Switch
                      checked={tb.data.bat && !tb.data.tat_bang_bien}
                      disabled={tb.data.tat_bang_bien || !tb.data.ho_tro}
                      label="Bật thông báo của Windows"
                      onChange={(v) => tt.batTatThongBao(v)}
                    />
                  ) : null
                }
              />
              {tb.data ? (
                <div className="space-y-2 px-4 py-3 text-[12px] text-muted">
                  {!tb.data.ho_tro ? (
                    <p>Máy chạy AutoReup không phải Windows nên không có thông báo.</p>
                  ) : tb.data.tat_bang_bien ? (
                    <p>Đang tắt bằng biến môi trường THONG_BAO_WINDOWS=0 khi khởi động server.</p>
                  ) : (
                    <p>
                      Xem «Cần chú ý» mỗi {Math.round(tb.data.nhip / 60)} phút; mục đã báo không báo lại khi còn đó. Thông báo hiện tên nguồn «Windows PowerShell».
                    </p>
                  )}
                  {tb.data.lan_cuoi && (
                    <p className={cn(!tb.data.lan_cuoi.ok && "text-err")}>
                      Lần báo gần nhất {tuongDoi(tb.data.lan_cuoi.luc)}: {tb.data.lan_cuoi.tieu_de}
                      {!tb.data.lan_cuoi.ok && tb.data.lan_cuoi.loi ? ` (không hiện được: ${tb.data.lan_cuoi.loi})` : ""}
                    </p>
                  )}
                  <Button size="sm" icon={<Bell className="size-3.5" />} disabled={!tb.data.ho_tro} onClick={() => tt.guiThongBaoThu()}>
                    Gửi thông báo thử
                  </Button>
                  <CaiDatBanTin />
                </div>
              ) : tb.isError ? (
                <p className="px-4 py-3 text-[12px] text-muted">Server chưa có tính năng này (cần khởi động lại AutoReup bản mới).</p>
              ) : (
                <SkeletonRows n={2} />
              )}
            </Card>
          </div>
        </div>

        <Card>
          <CardHeader
            icon={<ScrollText className="size-4" />}
            title="Lỗi gần đây"
            goiY="Nhật ký lỗi của quy trình, tải video, đăng bài"
            actions={
              <Link to="/nhat-ky" className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2.5 text-[12px] font-medium hover:border-line-strong">
                Nhật ký đầy đủ
              </Link>
            }
          />
          {loi.isPending ? (
            <SkeletonRows n={4} />
          ) : !loi.data?.length ? (
            <Empty title="Không có lỗi nào được ghi" />
          ) : (
            <ul className="divide-y divide-line">
              {loi.data.slice(0, 12).map((e, i) => (
                <li key={i} className="grid grid-cols-[120px_minmax(0,1fr)] gap-3 px-4 py-2.5">
                  <div className="text-[11.5px] text-subtle">
                    <div className="so">{ngayGio(e.at)}</div>
                    <Tag className="mt-1">{e.kind}</Tag>
                  </div>
                  <div className="min-w-0">
                    <div className="truncate text-[13px] font-medium" title={e.title}>
                      {e.title}
                    </div>
                    <p className="mt-0.5 line-clamp-2 text-[12px] leading-5 text-muted" title={e.detail}>
                      {rutGon(e.detail, 400)}
                    </p>
                    {e.by && <p className="text-[11.5px] text-subtle">{e.by}</p>}
                  </div>
                </li>
              ))}
            </ul>
          )}
          {loi.data && loi.data.length > 12 && <p className="border-t border-line px-4 py-2 text-[12px] text-subtle">Và {so(loi.data.length - 12)} lỗi cũ hơn</p>}
        </Card>
      </div>
    </>
  );
}
