// Hệ thống: từng AI làm việc gì và có sẵn sàng không, máy và công cụ, trình duyệt dùng chung, cơ sở dữ liệu, thông báo, lỗi gần đây.
// Cài đặt AI (dịch, lời gốc, AI web chat, API key, lỗi AI web) tách sang trang Quản lý AI (/ai) 09/12/2026; `?tab=` cũ của các phần đó chuyển sang đó.
// Gọn chữ (29/11/2026, người dùng gửi link trang này sau các đợt "nhiều chữ quá đọc bị lú"): AI là bảng một dòng mỗi AI (giờ đăng nhập ở chú thích; lý do, lỗi,
// đang nghỉ vẫn hiện), AI đang tắt gộp một dòng; máy và công cụ một dòng mỗi mục; câu giải thích nằm sau ⓘ; lỗi gần đây hai dòng.
import { useEffect, useState, type ReactNode } from "react";
import { Bell, Bot, ChevronDown, Database, Globe, HardDriveDownload, ScrollText, ServerCog } from "lucide-react";
import { Link, Navigate, useSearchParams } from "react-router";
import { chuyenLienKet } from "@/lib/lien-ket";
import { useBanTin, useCsdl, useLoiAiTomTat, useNhatKyLoi, useQuanTri, useThongBao, useTrinhDuyet } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import { cn } from "@/lib/cn";
import { dungLuong, gio, ngayGio, rutGon, so, tuongDoi } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Dot, Empty, GoiY, PageHeader, Seg, SkeletonRows, Switch, Tag } from "@/components/ui/core";
import { NHAN_AI, toneAi, toneHeThong } from "@/components/ui/tone";
import { LoiXuLy } from "@/pages/NhatKy";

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
      <span className="inline-flex items-center gap-1 text-fg">
        Bản tin buổi sáng lúc
        <GoiY>Tóm tắt những gì dây chuyền làm được từ bản tin trước; xem ở Trung tâm điều hành, kèm một thông báo Windows nếu đang bật.</GoiY>
      </span>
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
    </div>
  );
}

type TabHt = "tong_quan" | "loi";
/** Tab AI cũ của trang này (29/11 đến 09/12/2026) → tab của trang Quản lý AI. */
const TAB_SANG_AI: Record<string, string> = { thu_tu: "dich", dich: "dich", web: "web", key: "key", loi_goc: "loi_goc", loi_ai: "loi_ai" };

/** Trang Hệ thống: tab Tổng quan (sức khoẻ AI, máy, trình duyệt, CSDL, thông báo, lỗi) và tab Lỗi xử lý (trang "Nhật ký lỗi" cũ, gộp 29/11/2026);
 * `?tab=loi`, không có = Tổng quan. */
export function HeThong() {
  const [sp, setSp] = useSearchParams();
  const tabUrl = sp.get("tab");
  if (tabUrl && TAB_SANG_AI[tabUrl]) return <Navigate to={`/ai?tab=${TAB_SANG_AI[tabUrl]}`} replace />;
  const tab: TabHt = tabUrl === "loi" ? "loi" : "tong_quan";
  const doiTab = (t: TabHt) =>
    setSp(
      (cu) => {
        const s = new URLSearchParams(cu);
        if (t === "tong_quan") s.delete("tab");
        else s.set("tab", t);
        return s;
      },
      { replace: true },
    );
  return (
    <>
      <PageHeader
        title="Hệ thống"
        goiY="Dây chuyền chỉ chạy trơn khi các AI đang dùng đã đăng nhập và máy đủ chỗ. Đỏ = việc cần AI đó sẽ lỗi. Bật / tắt, đăng nhập và thứ tự các AI ở trang Quản lý AI."
        actions={
          <Link to="/kiem-tra" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[13px] font-medium hover:border-line-strong">
            Kiểm tra tính năng
          </Link>
        }
      />
      <Seg className="mb-4" size="md" value={tab} onChange={doiTab} items={[
          { value: "tong_quan" as TabHt, label: "Tổng quan" },
          { value: "loi", label: "Lỗi xử lý" },
        ]}
      />
      {tab === "tong_quan" ? <TongQuanHeThong /> : <LoiXuLy />}
    </>
  );
}

function TongQuanHeThong() {
  const qt = useQuanTri();
  const td = useTrinhDuyet();
  const csdl = useCsdl();
  const loi = useNhatKyLoi();
  const loiAi = useLoiAiTomTat();
  const tb = useThongBao();
  const tt = useThaoTac();
  const ai = qt.data?.ai ?? [];
  const [moTat, setMoTat] = useState(false);
  const aiTat = ai.filter((a) => a.trang_thai === "tat");
  const aiHien = moTat ? ai : ai.filter((a) => a.trang_thai !== "tat");

  return (
    <>
      <div className="space-y-5">
        <Card>
          <CardHeader
            icon={<Bot className="size-4" />}
            title="AI đang dùng"
            goiY="Vai trò theo công tắc thật; «Lần gọi» chỉ tính từ lúc server khởi động"
            actions={
              <div className="flex items-center gap-2">
                {loiAi.data?.moi ? (
                  <Link to="/ai?tab=loi_ai">
                    <Badge tone="warn">{loiAi.data.moi} lỗi AI web chưa xem</Badge>
                  </Link>
                ) : null}
                <Link to="/ai" className="text-[12.5px] font-medium text-accent hover:underline">
                  Quản lý AI
                </Link>
              </div>
            }
          />
          {qt.isPending ? (
            <SkeletonRows n={4} />
          ) : (
            <div>
              {/* màn hẹp (< md): không có hàng tiêu đề, mỗi AI là tên + trạng thái, dưới là việc và lần gọi */}
              <div className="hidden grid-cols-[minmax(170px,1fr)_minmax(0,2.2fr)_150px_110px] gap-3 border-b border-line bg-surface-2 px-4 py-2 md:grid">
                {["AI", "Làm việc gì", "Lần gọi", "Trạng thái"].map((h, i) => (
                  <span key={h} className={cn("nhan-nho", i === 3 && "text-right")}>
                    {h}
                  </span>
                ))}
              </div>
              <ul className="divide-y divide-line">
                {aiHien.map((a) => {
                  const tone = toneAi(a.trang_thai);
                  const dangNhap = `Đăng nhập: ${a.dang_nhap ? (a.dang_nhap_luc === "CLI" ? "qua CLI" : gio(a.dang_nhap_luc)) : "chưa"}`;
                  return (
                    <li key={a.ma} className={cn("px-4 py-2.5", a.trang_thai === "tat" && "opacity-70")}>
                      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5 md:grid-cols-[minmax(170px,1fr)_minmax(0,2.2fr)_150px_110px] md:gap-3">
                        <div className="flex min-w-0 items-center gap-2 max-md:col-start-1 max-md:row-start-1" title={dangNhap}>
                          <Dot tone={tone} />
                          <span className="truncate text-[13px] font-semibold">{a.ten}</span>
                        </div>
                        <div className="flex min-w-0 flex-wrap gap-1 max-md:col-span-2 max-md:pl-4">
                          {a.vai_tro.length ? a.vai_tro.map((v) => <Tag key={v}>{v}</Tag>) : <span className="text-[12px] text-subtle">Không dùng cho việc nào</span>}
                        </div>
                        <span className={cn("text-[12px] max-md:col-span-2 max-md:pl-4", a.lan_cuoi.luc && !a.lan_cuoi.ok ? "text-err" : "text-muted")}>
                          {a.lan_cuoi.luc ? `${tuongDoi(a.lan_cuoi.luc)} · ${a.lan_cuoi.ok ? "tốt" : "lỗi"}` : "chưa gọi"}
                        </span>
                        <div className="flex justify-end max-md:col-start-2 max-md:row-start-1">
                          <Badge tone={tone}>{NHAN_AI[a.trang_thai] ?? a.trang_thai}</Badge>
                        </div>
                      </div>
                      {/* chỉ hiện khi có vấn đề: lý do không sẵn sàng (trừ AI đang tắt, đã nói ở cột Trạng thái), đang nghỉ, lỗi lần gọi gần nhất */}
                      {a.trang_thai !== "san_sang" && a.trang_thai !== "tat" && a.ly_do && (
                        <p className={cn("mt-1 pl-4 text-[12px] leading-5", tone === "err" ? "text-err" : "text-warn")}>{a.ly_do}</p>
                      )}
                      {a.nghi_giay > 0 && <p className="mt-1 pl-4 text-[11.5px] text-warn">Đang nghỉ vì hết lượt thêm {Math.ceil(a.nghi_giay / 60)} phút</p>}
                      {a.lan_cuoi.loi && (
                        <p className="mt-1 truncate pl-4 text-[11.5px] text-err/90" title={a.lan_cuoi.loi}>
                          {a.lan_cuoi.loi}
                        </p>
                      )}
                    </li>
                  );
                })}
              </ul>
              {aiTat.length > 0 && (
                <button
                  type="button"
                  onClick={() => setMoTat(!moTat)}
                  aria-expanded={moTat}
                  className="flex w-full items-center gap-2 border-t border-line px-4 py-2 text-left text-[12px] text-muted hover:bg-surface-2/60 hover:text-fg"
                >
                  <Dot tone="idle" />
                  <span className="min-w-0 flex-1 truncate">
                    {moTat ? "Thu gọn AI đang tắt" : `${aiTat.length} AI đang tắt: ${aiTat.map((a) => a.ten).join(", ")}`}
                  </span>
                  <ChevronDown className={cn("size-3.5 transition-transform", moTat && "rotate-180")} />
                </button>
              )}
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
                  <li key={h.ma} className="flex items-center gap-3 px-4 py-2">
                    <Dot tone={toneHeThong(h.trang_thai)} />
                    <span className="w-44 shrink-0 truncate text-[13px] font-medium" title={h.ten}>
                      {h.ten}
                    </span>
                    <span className={cn("min-w-0 flex-1 truncate text-[12px]", h.trang_thai === "ok" ? "text-muted" : toneHeThong(h.trang_thai) === "err" ? "text-err" : "text-warn")} title={h.chi_tiet}>
                      {h.chi_tiet}
                    </span>
                    {h.href && (
                      <LienKetServer href={h.ma === "loi_ai" ? "log.html?tab=ai" : h.href} className="text-[12px] text-accent hover:underline">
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
                    <Badge tone="idle">{td.data.minimized ? "Thu nhỏ ở taskbar" : td.data.visible ? "Hiện cửa sổ" : "Chạy ẩn"}</Badge>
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
                sub={qt.data?.he_thong.find((h) => h.ma === "csdl")?.chi_tiet ?? (csdl.data ? `${csdl.data.file} · ${dungLuong(csdl.data.bytes)}` : undefined)}
                goiY="Sao lưu tự động mỗi ngày, giữ 7 bản; «Sao lưu ngay» tạo thêm một bản."
                actions={
                  <Button size="sm" icon={<HardDriveDownload className="size-3.5" />} onClick={() => tt.saoLuuCsdl()}>
                    Sao lưu ngay
                  </Button>
                }
              />
            </Card>
            <Card>
              <CardHeader
                icon={<Bell className="size-4" />}
                title="Thông báo của Windows"
                goiY={`Báo ngay trên máy khi «Cần chú ý» có lỗi hoặc cảnh báo mới; bấm vào thông báo để mở giao diện. Xem «Cần chú ý» mỗi ${tb.data ? Math.round(tb.data.nhip / 60) : 2} phút; mục đã báo không báo lại khi còn đó. Thông báo hiện tên nguồn «Windows PowerShell».`}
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
                  ) : null}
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
              <Link to="/he-thong?tab=loi" className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line bg-surface-2 px-2.5 text-[12px] font-medium hover:border-line-strong">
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
                <li key={i} className="grid grid-cols-1 items-start gap-1 px-4 py-2 sm:grid-cols-[150px_minmax(0,1fr)] sm:gap-3">
                  <div className="flex items-center gap-1.5 pt-0.5 text-[11.5px] text-subtle">
                    <span className="so">{ngayGio(e.at)}</span>
                    <Tag>{e.kind}</Tag>
                  </div>
                  <div className="min-w-0">
                    <div className="truncate text-[13px] font-medium" title={e.title}>
                      {e.title}
                      {e.by && <span className="font-normal text-subtle"> · {e.by}</span>}
                    </div>
                    <p className="mt-0.5 truncate text-[12px] text-muted" title={e.detail}>
                      {rutGon(e.detail, 400)}
                    </p>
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
