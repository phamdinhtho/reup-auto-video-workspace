// Khung ứng dụng: thanh bên theo dòng chảy dữ liệu + thanh trạng thái dây chuyền chung cho MỌI trang.
// Thanh bên luôn tối (nền navy của logo, data-theme="dark" riêng), thu gọn được còn icon (nhớ ở localStorage), Ctrl K để tìm trang.
// Màn hẹp (< 1024px, điện thoại / máy tính bảng; 07/12/2026 người dùng: "cần responsive toàn bộ giao diện"): thanh bên thành ngăn trượt mở bằng nút ☰,
// thanh trên hai hàng (nút ☰ + chip trạng thái, rồi các trạm dây chuyền cuộn ngang).
import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { AlertTriangle, ArrowRight, Bot, Menu, Moon, PanelLeftClose, PanelLeftOpen, RefreshCcw, Search, ShieldAlert, Sun, WifiOff, X } from "lucide-react";
import { useChuY, useCookie, useDieuPhoi, useHoatDong, useKetQua, useLoiAiTomTat, useQuanTri, useTang } from "@/api/queries";
import { AUTOREUP_URL, CHI_DOC } from "@/lib/env";
import { docLuu, ghiLuu } from "@/lib/clipboard";
import { cn } from "@/lib/cn";
import { so } from "@/lib/format";
import { Dot, Xoay } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";
import { ManHinhProvider, NutManHinh } from "@/features/ManHinhChrome";
import { NAV, type MucNav } from "./dieu-huong";
import { KhungTrang } from "./KhungTrang";
import { TimTrang } from "./TimTrang";

type Dem = { n: number; tone: "err" | "warn" | "run" } | null;

/** Màn đủ rộng để thanh bên nằm cố định (cùng mốc `lg` của Tailwind); hẹp hơn thì thanh bên là ngăn trượt. */
const MAN_RONG = "(min-width: 1024px)";
function useManRong() {
  const [rong, setRong] = useState(() => window.matchMedia(MAN_RONG).matches);
  useEffect(() => {
    const mq = window.matchMedia(MAN_RONG);
    const doi = () => setRong(mq.matches);
    mq.addEventListener("change", doi);
    return () => mq.removeEventListener("change", doi);
  }, []);
  return rong;
}

function useTheme() {
  const [theme, setTheme] = useState<"dark" | "light">(() => (document.documentElement.dataset.theme === "light" ? "light" : "dark"));
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    ghiLuu("autoreup-web-theme", theme);
  }, [theme]);
  return [theme, () => setTheme((t) => (t === "dark" ? "light" : "dark"))] as const;
}

// err: chữ màu chính trên nền đỏ (chữ đỏ trên nền đỏ nhạt chỉ đạt 3,7:1 khi mục đang chọn, kiem-giao-dien 28/11/2026)
const MAU_DEM = { err: "bg-err/35 text-fg", warn: "bg-warn/20 text-warn", run: "bg-run/20 text-run" } as const;
const CHAM_DEM = { err: "bg-err", warn: "bg-warn", run: "bg-run" } as const;

function NavItem({ m, dem, gon }: { m: MucNav; dem: Dem; gon: boolean }) {
  return (
    <NavLink
      to={m.to}
      end={m.to === "/"}
      title={gon ? m.nhan + (dem?.n ? ` (${dem.n})` : "") : undefined}
      className={({ isActive }) =>
        cn(
          "group relative flex h-8 items-center rounded-md text-[13px] transition-colors",
          gon ? "justify-center" : "gap-2.5 px-2.5",
          isActive
            ? "bg-nav-active font-medium text-fg before:absolute before:top-1.5 before:bottom-1.5 before:-left-3 before:w-[3px] before:rounded-r-full before:bg-accent"
            : "text-muted hover:bg-nav-hover hover:text-fg",
        )
      }
    >
      {({ isActive }) => (
        <>
          <span className={cn("relative [&>svg]:size-[17px]", isActive ? "text-accent" : "text-subtle group-hover:text-muted")}>
            {m.icon}
            {gon && dem && dem.n > 0 && <span className={cn("absolute -top-1 -right-1.5 size-2 rounded-full ring-2 ring-[var(--nav-bg)]", CHAM_DEM[dem.tone])} />}
          </span>
          {!gon && <span className="min-w-0 flex-1 truncate">{m.nhan}</span>}
          {!gon && dem && dem.n > 0 && (
            <span className={cn("so inline-flex h-[18px] min-w-[20px] items-center justify-center rounded-full px-1.5 text-[10.5px] font-semibold", MAU_DEM[dem.tone])}>{dem.n}</span>
          )}
        </>
      )}
    </NavLink>
  );
}

function NutDuoi({ label, onClick, href, children }: { label: string; onClick?: () => void; href?: string; children: ReactNode }) {
  const cls = "inline-flex size-8 items-center justify-center rounded-md text-subtle transition-colors hover:bg-nav-hover hover:text-fg";
  return href ? (
    <a href={href} target="_blank" rel="noreferrer" title={label} aria-label={label} className={cls}>
      {children}
    </a>
  ) : (
    <button type="button" onClick={onClick} title={label} aria-label={label} className={cls}>
      {children}
    </button>
  );
}

function Sidebar({ onTim, mo, onDong, manRong }: { onTim: () => void; mo: boolean; onDong: () => void; manRong: boolean }) {
  const dp = useDieuPhoi();
  const kq = useKetQua();
  const tang = useTang();
  const [theme, doiTheme] = useTheme();
  const [gonLuu, setGon] = useState(() => docLuu("autoreup-web-nav-gon", false));
  useEffect(() => ghiLuu("autoreup-web-nav-gon", gonLuu), [gonLuu]);
  const gon = gonLuu && manRong;   // ngăn trượt của màn hẹp luôn hiện đủ chữ
  const loiDp = dp.data?.dem.loi ?? 0;
  const choDp = dp.data?.dem.cho ?? 0;
  const loiKq = kq.data?.filter((x) => x.nhom === "loi").length ?? 0;
  const loiAi = useLoiAiTomTat().data?.moi ?? 0;
  // cookie để tải video đã / sắp hết hạn: tải video cần đăng nhập của nền tảng đó sẽ lỗi
  const cookie = useCookie().data?.platforms.filter((p) => p.file) ?? [];
  const cookieHet = cookie.filter((p) => p.expired).length;
  const cookieSapHet = cookie.filter((p) => !p.expired && p.expiring_soon).length;
  const dem: Record<string, Dem> = {
    "/day-chuyen": loiDp ? { n: loiDp, tone: "err" } : choDp ? { n: choDp, tone: "warn" } : null,
    "/ket-qua": loiKq ? { n: loiKq, tone: "err" } : null,
    "/ai": loiAi ? { n: loiAi, tone: "warn" } : null,
    "/cai-dat": cookieHet ? { n: cookieHet, tone: "err" } : cookieSapHet ? { n: cookieSapHet, tone: "warn" } : null,
  };
  // số liệu từng trạm ngay trên tiêu đề nhóm: nhìn thanh bên là biết dây chuyền đang dồn ở đâu
  const tk = (t: string) => tang.data?.find((x) => x.tang === t)?.thong_ke;
  const tram: Record<string, { n?: number; nhan: string; tone: Tone } | undefined> = {
    nguon: { n: tk("luu_tru")?.chua_xu_ly, nhan: "video chờ xử lý", tone: tk("luu_tru")?.chua_xu_ly ? "ok" : "warn" },
    "xu-ly": { n: tk("xu_ly")?.dang_xu_ly, nhan: "video đang xử lý", tone: tk("xu_ly")?.dang_xu_ly ? "run" : "idle" },
    dang: { n: tk("studio")?.cho_dang, nhan: "thành phẩm chờ đăng", tone: tk("studio")?.cho_dang ? "ok" : "idle" },
  };
  const matKetNoi = tang.isError && !tang.data;
  const cong = new URL(AUTOREUP_URL).port || "80";

  return (
    <aside
      data-theme="dark"
      aria-label="Thanh điều hướng"
      className={cn(
        "flex h-dvh shrink-0 flex-col border-r border-nav-line bg-nav text-fg",
        // màn hẹp: ngăn trượt từ trái, ẩn hẳn (invisible: không bấm / Tab tới được) khi đóng
        "max-lg:fixed max-lg:inset-y-0 max-lg:left-0 max-lg:z-50 max-lg:w-[280px] max-lg:max-w-[85vw] max-lg:transition-[transform,visibility] max-lg:duration-200",
        mo ? "max-lg:translate-x-0" : "max-lg:invisible max-lg:-translate-x-full",
        "lg:sticky lg:top-0 lg:transition-[width] lg:duration-200",
        gon ? "lg:w-[64px]" : "lg:w-[256px]",
      )}
    >
      <div className={cn("flex h-14 shrink-0 items-center gap-2.5 border-b border-nav-line", gon ? "justify-center" : "px-3.5")}>
        <img src="/logo.png" alt="AutoReup" className="size-8 shrink-0 rounded-lg" />
        {!gon && (
          <>
            <div className="min-w-0 flex-1 leading-tight">
              <div className="text-[15px] font-semibold tracking-tight">
                Auto<span className="text-accent">Reup</span>
              </div>
              <div className="truncate text-[11px] text-subtle">Dây chuyền reup tự động</div>
            </div>
            <span
              className={cn("inline-flex h-5 items-center gap-1.5 rounded-full border px-1.5 text-[10.5px] font-medium", matKetNoi ? "border-err/40 text-err" : "border-nav-line text-muted")}
              title={matKetNoi ? `Không kết nối được AutoReup (${AUTOREUP_URL})` : `Đã kết nối AutoReup (${AUTOREUP_URL})`}
            >
              <Dot tone={matKetNoi ? "err" : "ok"} className="size-1.5" />:{cong}
            </span>
            {!manRong && (
              <NutDuoi label="Đóng menu" onClick={onDong}>
                <X className="size-4" />
              </NutDuoi>
            )}
          </>
        )}
      </div>

      <div className="shrink-0 px-3 pt-3">
        <button
          type="button"
          onClick={onTim}
          title="Tìm trang (Ctrl K)"
          aria-label="Tìm trang"
          className={cn(
            "flex h-8 w-full items-center gap-2 rounded-md border border-nav-line bg-nav-hover text-[12.5px] text-subtle transition-colors hover:border-line-strong hover:text-muted",
            gon ? "justify-center" : "px-2.5",
          )}
        >
          <Search className="size-3.5" />
          {!gon && (
            <>
              <span className="flex-1 text-left">Tìm trang...</span>
              <kbd className="phim">Ctrl K</kbd>
            </>
          )}
        </button>
      </div>

      <nav
        className="flex-1 overflow-x-hidden overflow-y-auto px-3 pt-2 pb-4"
        aria-label="Điều hướng chính"
        // ngăn trượt: bấm một mục (kể cả trang đang mở) thì đóng ngăn
        onClick={(e) => !manRong && (e.target as HTMLElement).closest("a") && onDong()}
      >
        {NAV.map((g, gi) => {
          const t = tram[g.ma];
          return (
            <div key={g.ma} className={gi > 0 ? "mt-4" : "mt-2"}>
              {gon ? (
                gi > 0 && <div className="mx-1.5 mb-3 h-px bg-nav-line" />
              ) : (
                <div className="mb-1 flex h-6 items-center gap-2 px-2.5">
                  {g.buoc && <span className="so inline-flex size-[18px] items-center justify-center rounded-[5px] bg-accent/15 text-[10.5px] font-bold text-accent">{g.buoc}</span>}
                  <span className="text-[11px] font-semibold tracking-[0.08em] text-subtle uppercase">{g.ten}</span>
                  {t && t.n != null && (
                    <span className="ml-auto inline-flex items-center gap-1.5 text-[11px] text-muted" title={`${so(t.n)} ${t.nhan}`}>
                      <Dot tone={t.tone} pulse={t.tone === "run"} className="size-1.5" />
                      <span className="so font-semibold">{so(t.n)}</span>
                    </span>
                  )}
                </div>
              )}
              <div className="space-y-px">
                {g.muc.map((m) => (
                  <NavItem key={m.to} m={m} dem={dem[m.to] ?? null} gon={gon} />
                ))}
              </div>
              {g.ma === "dang" && !gon && (
                <div className="mt-2 flex items-center gap-2 rounded-md border border-dashed border-nav-line px-2.5 py-1.5 text-[11px] leading-4 text-subtle">
                  <RefreshCcw className="size-3.5 shrink-0 text-accent" />
                  Hoàn thành → dọn kho → lấy video mới
                </div>
              )}
            </div>
          );
        })}
      </nav>

      <div className={cn("flex shrink-0 items-center gap-0.5 border-t border-nav-line p-2", gon && "flex-col")}>
        <NutDuoi label={theme === "dark" ? "Chuyển giao diện sáng" : "Chuyển giao diện tối"} onClick={doiTheme}>
          {theme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />}
        </NutDuoi>
        {!gon && <span className="flex-1" />}
        {manRong && (
          <NutDuoi label={gon ? "Mở rộng thanh bên" : "Thu gọn thanh bên"} onClick={() => setGon(!gonLuu)}>
            {gon ? <PanelLeftOpen className="size-4" /> : <PanelLeftClose className="size-4" />}
          </NutDuoi>
        )}
      </div>
    </aside>
  );
}

/** Một trạm trên thanh dây chuyền chung. */
function Tram({ nhan, n, tone, to }: { nhan: string; n: number | undefined; tone: "ok" | "warn" | "err" | "idle" | "run"; to: string }) {
  return (
    <NavLink to={to} className="group flex shrink-0 items-center gap-1.5 rounded-md px-1.5 py-1 whitespace-nowrap transition-colors hover:bg-surface-2 lg:gap-2 lg:px-2">
      {tone === "run" ? <Xoay nho /> : <Dot tone={tone} />}
      <span className="text-[12px] text-muted group-hover:text-fg">{nhan}</span>
      <span className="so text-[13px] font-semibold text-fg">{n == null ? "–" : so(n)}</span>
    </NavLink>
  );
}

function Topbar({ onMenu }: { onMenu: () => void }) {
  const tang = useTang();
  const hd = useHoatDong();
  const chuY = useChuY();
  const qt = useQuanTri();
  const tk = (t: string) => tang.data?.find((x) => x.tang === t)?.thong_ke ?? undefined;
  const lt = tk("luu_tru");
  const xl = tk("xu_ly");
  const st = tk("studio");
  // Xử lý video: lần chạy quy trình HOẶC video có dấu đang xử lý (tác vụ lồng tiếng chạy tiếp bằng tay không có lần chạy quy trình nào,
  // còn `jobs` của /api/activity chỉ là việc tải vào Kho), lấy số lớn hơn để một video của quy trình không bị đếm hai lần.
  const dangChay =
    Math.max(hd.data?.runs.filter((r) => r.status === "running").length ?? 0, xl?.dang_xu_ly ?? 0) +
    (hd.data?.jobs.length ?? 0) +
    (hd.data?.crawls.filter((c) => c.status === "running" || c.status === "listing").length ?? 0) +
    (tang.data?.filter((t) => t.dang_chay).length ?? 0);
  const canChuY = chuY.data?.entries.filter((e) => e.level !== "info").length ?? 0;   // mục "info": dây chuyền sẽ tự làm tiếp, không cần người
  const ai = qt.data?.ai.filter((a) => a.bat) ?? [];
  const aiOk = ai.filter((a) => a.trang_thai === "san_sang").length;
  const aiLoi = ai.some((a) => a.trang_thai === "loi");
  const matKetNoi = tang.isError && !tang.data;

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-bg/95 backdrop-blur-sm">
      {matKetNoi && (
        <div className="flex items-center gap-2 border-b border-err/30 bg-err/10 px-3 py-2 text-[12.5px] text-err lg:px-6">
          <WifiOff className="size-4 shrink-0" />
          Không kết nối được AutoReup ({AUTOREUP_URL}). Hãy chạy <b>run-windows.bat</b> trong thư mục autoreup rồi tải lại trang.
        </div>
      )}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 px-3 pt-2 pb-1.5 lg:h-14 lg:flex-nowrap lg:gap-3 lg:px-6 lg:py-0">
        <button
          type="button"
          onClick={onMenu}
          aria-label="Mở menu"
          title="Menu"
          className="inline-flex size-9 shrink-0 items-center justify-center rounded-md border border-line text-muted transition-colors hover:text-fg lg:hidden"
        >
          <Menu className="size-[18px]" />
        </button>
        <img src="/logo.png" alt="AutoReup" className="size-7 shrink-0 rounded-md lg:hidden" />
        {/* màn hẹp: các trạm xuống hàng riêng, cuộn ngang */}
        <div className="order-last -mx-1 flex w-full min-w-0 items-center gap-0.5 overflow-x-auto lg:order-none lg:mx-0 lg:w-auto" aria-label="Trạng thái dây chuyền">
          <Tram nhan="Chờ xử lý" n={lt?.chua_xu_ly} tone={lt?.chua_xu_ly ? "ok" : "warn"} to="/kho" />
          <ArrowRight className="size-3.5 shrink-0 text-subtle" />
          <Tram nhan="Đang xử lý" n={xl?.dang_xu_ly} tone={xl?.dang_xu_ly ? "run" : "idle"} to="/ket-qua?nhom=dang_xu_ly" />
          {(xl?.tam_dung ?? 0) > 0 && <Tram nhan="Tạm dừng" n={xl?.tam_dung} tone="warn" to="/ket-qua?nhom=tam_dung" />}
          <ArrowRight className="size-3.5 shrink-0 text-subtle" />
          <Tram nhan="Chờ đăng" n={st?.cho_dang} tone={(xl?.loi ?? 0) > 0 ? "err" : st?.cho_dang ? "ok" : "idle"} to="/dang" />
          <ArrowRight className="size-3.5 shrink-0 text-subtle" />
          <Tram nhan="Hoàn thành" n={st?.hoan_thanh} tone="idle" to="/kho" />
          <RefreshCcw className="ml-1 size-3.5 shrink-0 text-subtle" aria-label="Dọn kho rồi lấy video mới: vòng khép kín" />
        </div>
        <div className="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2">
          {CHI_DOC && (
            <span className="inline-flex h-7 items-center gap-1.5 rounded-md border border-warn/30 bg-warn/10 px-2 text-[12px] font-medium text-warn" title="Chế độ chỉ đọc: mọi thao tác ghi bị chặn (AUTOREUP_READONLY=1, hoặc cổng điện thoại khi chưa đặt PHONE_WRITE=1)">
              <ShieldAlert className="size-3.5" /> Chỉ đọc
            </span>
          )}
          <NutManHinh />
          <NavLink to="/" className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line px-2 text-[12px] text-muted hover:text-fg" title="Việc nền đang chạy">
            <Dot tone={dangChay ? "run" : "idle"} pulse={!!dangChay} />
            <span className="so font-semibold text-fg">{dangChay}</span>
            <span className="max-sm:hidden">đang chạy</span>
          </NavLink>
          <NavLink
            to="/#chu-y"
            title="Cần chú ý"
            className={cn(
              "inline-flex h-7 items-center gap-1.5 rounded-md border px-2 text-[12px]",
              canChuY ? "border-warn/30 bg-warn/10 text-warn" : "border-line text-muted hover:text-fg",
            )}
          >
            <AlertTriangle className="size-3.5 sm:hidden" />
            <span className="so font-semibold">{canChuY}</span>
            <span className="max-sm:hidden">cần chú ý</span>
          </NavLink>
          <NavLink
            to="/he-thong"
            className={cn("inline-flex h-7 items-center gap-1.5 rounded-md border px-2 text-[12px]", aiLoi ? "border-err/30 bg-err/10 text-err" : "border-line text-muted hover:text-fg")}
          >
            <Bot className="size-3.5" />
            AI <span className="so font-semibold">{ai.length ? `${aiOk}/${ai.length}` : "–"}</span>
          </NavLink>
        </div>
      </div>
    </header>
  );
}

export function AppShell() {
  const loc = useLocation();
  const [tim, setTim] = useState(false);
  const manRong = useManRong();
  const [menu, setMenu] = useState(false);   // ngăn điều hướng của màn hẹp
  useEffect(() => {
    if (manRong) setMenu(false);
  }, [manRong]);
  // ngăn đang mở: Esc để đóng, khoá cuộn trang phía sau
  useEffect(() => {
    if (!menu) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false);
    window.addEventListener("keydown", onKey);
    document.documentElement.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.documentElement.style.overflow = "";
    };
  }, [menu]);
  // Ctrl K (Cmd K) mở ô tìm trang ở mọi nơi
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setTim(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => {
    if (loc.hash) {
      const el = document.getElementById(loc.hash.slice(1));
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "start" });
        return;
      }
    }
    window.scrollTo({ top: 0 });
  }, [loc.pathname, loc.hash]);
  return (
    <ManHinhProvider>
    <div className="flex min-h-dvh">
      <Sidebar
        onTim={() => {
          setMenu(false);
          setTim(true);
        }}
        mo={menu}
        onDong={() => setMenu(false)}
        manRong={manRong}
      />
      {menu && <div aria-hidden className="fixed inset-0 z-40 bg-black/55 lg:hidden" onClick={() => setMenu(false)} />}
      <TimTrang open={tim} onClose={() => setTim(false)} />
      <div className="min-w-0 flex-1">
        <Topbar onMenu={() => setMenu(true)} />
        <main className="mx-auto w-full max-w-[1560px] px-3 pt-4 pb-16 sm:px-4 lg:px-6 lg:pt-6">
          <KhungTrang khoa={loc.pathname}>
            <Outlet />
          </KhungTrang>
        </main>
      </div>
    </div>
    </ManHinhProvider>
  );
}
