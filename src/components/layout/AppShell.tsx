// Khung ứng dụng: thanh bên theo dòng chảy dữ liệu + thanh trạng thái dây chuyền chung cho MỌI trang.
import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import {
  Archive,
  ArrowRight,
  Bot,
  CalendarClock,
  Clapperboard,
  Compass,
  Download,
  ExternalLink,
  Languages,
  LayoutDashboard,
  ListChecks,
  Moon,
  PenLine,
  PlayCircle,
  RefreshCcw,
  Scissors,
  ScrollText,
  Send,
  ShieldAlert,
  SlidersHorizontal,
  Star,
  Stethoscope,
  Sun,
  Workflow,
  WifiOff,
} from "lucide-react";
import { useChuY, useDieuPhoi, useHoatDong, useKetQua, useLoiAiTomTat, useQuanTri, useTang } from "@/api/queries";
import { AUTOREUP_URL, CHI_DOC, legacy } from "@/lib/env";
import { cn } from "@/lib/cn";
import { so } from "@/lib/format";
import { Dot } from "@/components/ui/core";

interface MucNav {
  /** Trang React; không có thì `cu` là trang của giao diện cũ (mở tab mới) cho tới khi chuyển xong. */
  to?: string;
  cu?: string;
  nhan: string;
  icon: ReactNode;
  dem?: { n: number; tone: "err" | "warn" | "run" } | null;
}

function useTheme() {
  const [theme, setTheme] = useState<"dark" | "light">(() => (document.documentElement.dataset.theme === "light" ? "light" : "dark"));
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("autoreup-web-theme", theme);
    } catch {
      /* chế độ riêng tư: bỏ qua */
    }
  }, [theme]);
  return [theme, () => setTheme((t) => (t === "dark" ? "light" : "dark"))] as const;
}

function NavItem({ m }: { m: MucNav }) {
  if (!m.to)
    return (
      <a
        href={legacy(m.cu)}
        target="_blank"
        rel="noreferrer"
        title="Chưa chuyển sang giao diện mới: mở trang của giao diện cũ"
        className="group flex h-8 items-center gap-2.5 rounded-md px-2.5 text-[13px] text-muted transition-colors hover:bg-surface-2 hover:text-fg"
      >
        <span className="text-subtle group-hover:text-muted [&>svg]:size-4">{m.icon}</span>
        <span className="min-w-0 flex-1 truncate">{m.nhan}</span>
        <ExternalLink className="size-3 text-subtle" />
      </a>
    );
  return (
    <NavLink
      to={m.to}
      end={m.to === "/"}
      className={({ isActive }) =>
        cn(
          "group flex h-8 items-center gap-2.5 rounded-md px-2.5 text-[13px] transition-colors",
          isActive ? "bg-surface-3 font-medium text-fg" : "text-muted hover:bg-surface-2 hover:text-fg",
        )
      }
    >
      {({ isActive }) => (
        <>
          <span className={cn("[&>svg]:size-4", isActive ? "text-accent" : "text-subtle group-hover:text-muted")}>{m.icon}</span>
          <span className="min-w-0 flex-1 truncate">{m.nhan}</span>
          {m.dem && m.dem.n > 0 && (
            <span
              className={cn(
                "so inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full px-1 text-[10.5px] font-semibold",
                m.dem.tone === "err" ? "bg-err/15 text-err" : m.dem.tone === "warn" ? "bg-warn/15 text-warn" : "bg-run/15 text-run",
              )}
            >
              {m.dem.n}
            </span>
          )}
        </>
      )}
    </NavLink>
  );
}

function Sidebar() {
  const dp = useDieuPhoi();
  const kq = useKetQua();
  const [theme, doiTheme] = useTheme();
  const loiDp = dp.data?.dem.loi ?? 0;
  const choDp = dp.data?.dem.cho ?? 0;
  const loiKq = kq.data?.filter((x) => x.nhom === "loi").length ?? 0;
  const loiAi = useLoiAiTomTat().data?.moi ?? 0;

  // Thứ tự theo dòng chảy dữ liệu: điều hành → ① nguồn video → ② xử lý → ③ đăng → hệ thống.
  const nhom: { ten: string; muc: MucNav[] }[] = [
    {
      ten: "Điều hành",
      muc: [
        { to: "/", nhan: "Trung tâm điều hành", icon: <LayoutDashboard /> },
        { to: "/day-chuyen", nhan: "Dây chuyền khép kín", icon: <Workflow />, dem: loiDp ? { n: loiDp, tone: "err" } : choDp ? { n: choDp, tone: "warn" } : null },
        { to: "/lich", nhan: "Việc lịch", icon: <CalendarClock /> },
      ],
    },
    {
      ten: "1 · Nguồn video",
      muc: [
        { cu: "download.html", nhan: "Tải video", icon: <Download /> },
        { cu: "discover.html", nhan: "Khám phá", icon: <Compass /> },
        { cu: "saved.html", nhan: "Kênh đã lưu", icon: <Star /> },
        { to: "/kho", nhan: "Kho video", icon: <Archive /> },
      ],
    },
    {
      ten: "2 · Xử lý",
      muc: [
        { to: "/ket-qua", nhan: "Kết quả video", icon: <ListChecks />, dem: loiKq ? { n: loiKq, tone: "err" } : null },
        { cu: "schedule.html", nhan: "Cấu hình quy trình", icon: <SlidersHorizontal /> },
        { cu: "flow.html", nhan: "Chạy thủ công", icon: <PlayCircle /> },
        { cu: "edit.html", nhan: "Chỉnh sửa video", icon: <Scissors /> },
      ],
    },
    {
      ten: "3 · Đăng",
      muc: [
        { to: "/dang", nhan: "Đăng & nơi đăng", icon: <Send /> },
        { to: "/reels", nhan: "Reels · đăng tay", icon: <Clapperboard /> },
        { cu: "noi-dung.html", nhan: "Nội dung", icon: <PenLine /> },
      ],
    },
    {
      ten: "Hệ thống",
      muc: [
        { to: "/he-thong", nhan: "AI & hệ thống", icon: <Bot /> },
        { cu: "ai.html", nhan: "AI dịch", icon: <Languages /> },
        { to: "/kiem-tra", nhan: "Kiểm tra tính năng", icon: <Stethoscope /> },
        { to: "/nhat-ky", nhan: "Nhật ký lỗi", icon: <ScrollText />, dem: loiAi ? { n: loiAi, tone: "warn" } : null },
      ],
    },
  ];

  return (
    <aside className="sticky top-0 flex h-dvh w-[248px] shrink-0 flex-col border-r border-line bg-surface">
      <div className="flex h-14 items-center gap-2.5 border-b border-line px-4">
        <img src="/logo.png" alt="" className="size-7 rounded-md" />
        <div className="min-w-0 leading-tight">
          <div className="text-[14px] font-semibold tracking-tight">AutoReup</div>
          <div className="text-[11px] text-subtle">Dây chuyền reup tự động</div>
        </div>
      </div>
      <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4">
        {nhom.map((g) => (
          <div key={g.ten}>
            <div className="nhan-nho mb-1.5 px-2.5">{g.ten}</div>
            <div className="space-y-0.5">
              {g.muc.map((m) => (
                <NavItem key={m.to ?? m.cu} m={m} />
              ))}
            </div>
          </div>
        ))}
      </nav>
      <div className="flex items-center gap-2 border-t border-line px-3 py-2.5">
        <button
          type="button"
          onClick={doiTheme}
          className="inline-flex h-8 items-center gap-2 rounded-md px-2 text-[12px] text-muted hover:bg-surface-2 hover:text-fg"
          aria-label="Đổi giao diện sáng / tối"
        >
          {theme === "dark" ? <Sun className="size-3.5" /> : <Moon className="size-3.5" />}
          {theme === "dark" ? "Giao diện sáng" : "Giao diện tối"}
        </button>
        <a href={AUTOREUP_URL} target="_blank" rel="noreferrer" className="ml-auto text-[11px] text-subtle hover:text-muted" title="Mở giao diện cũ của AutoReup">
          :{new URL(AUTOREUP_URL).port || "80"}
        </a>
      </div>
    </aside>
  );
}

/** Một trạm trên thanh dây chuyền chung. */
function Tram({ nhan, n, tone, to }: { nhan: string; n: number | undefined; tone: "ok" | "warn" | "err" | "idle" | "run"; to: string }) {
  return (
    <NavLink to={to} className="group flex items-center gap-2 rounded-md px-2 py-1 transition-colors hover:bg-surface-2">
      <Dot tone={tone} pulse={tone === "run"} />
      <span className="text-[12px] text-muted group-hover:text-fg">{nhan}</span>
      <span className="so text-[13px] font-semibold text-fg">{n == null ? "–" : so(n)}</span>
    </NavLink>
  );
}

function Topbar() {
  const tang = useTang();
  const hd = useHoatDong();
  const chuY = useChuY();
  const qt = useQuanTri();
  const tk = (t: string) => tang.data?.find((x) => x.tang === t)?.thong_ke ?? undefined;
  const lt = tk("luu_tru");
  const xl = tk("xu_ly");
  const st = tk("studio");
  const dangChay =
    (hd.data?.runs.filter((r) => r.status === "running").length ?? 0) +
    (hd.data?.jobs.length ?? 0) +
    (hd.data?.crawls.filter((c) => c.status === "running" || c.status === "listing").length ?? 0) +
    (tang.data?.filter((t) => t.dang_chay).length ?? 0);
  const canChuY = chuY.data?.entries.length ?? 0;
  const ai = qt.data?.ai.filter((a) => a.bat) ?? [];
  const aiOk = ai.filter((a) => a.trang_thai === "san_sang").length;
  const aiLoi = ai.some((a) => a.trang_thai === "loi");
  const matKetNoi = tang.isError && !tang.data;

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-bg/95 backdrop-blur-sm">
      {matKetNoi && (
        <div className="flex items-center gap-2 border-b border-err/30 bg-err/10 px-6 py-2 text-[12.5px] text-err">
          <WifiOff className="size-4" />
          Không kết nối được AutoReup ({AUTOREUP_URL}). Hãy chạy <b>run-windows.bat</b> trong thư mục autoreup rồi tải lại trang.
        </div>
      )}
      <div className="flex h-14 items-center gap-3 px-6">
        <div className="flex min-w-0 items-center gap-0.5 overflow-x-auto" aria-label="Trạng thái dây chuyền">
          <Tram nhan="Chờ xử lý" n={lt?.chua_xu_ly} tone={lt?.chua_xu_ly ? "ok" : "warn"} to="/kho" />
          <ArrowRight className="size-3.5 shrink-0 text-subtle" />
          <Tram nhan="Đang xử lý" n={xl?.dang_xu_ly} tone={xl?.dang_xu_ly ? "run" : "idle"} to="/ket-qua" />
          <ArrowRight className="size-3.5 shrink-0 text-subtle" />
          <Tram nhan="Chờ đăng" n={st?.cho_dang} tone={(xl?.loi ?? 0) > 0 ? "err" : st?.cho_dang ? "ok" : "idle"} to="/dang" />
          <ArrowRight className="size-3.5 shrink-0 text-subtle" />
          <Tram nhan="Hoàn thành" n={st?.hoan_thanh} tone="idle" to="/kho" />
          <RefreshCcw className="ml-1 size-3.5 shrink-0 text-subtle" aria-label="Dọn kho rồi lấy video mới: vòng khép kín" />
        </div>
        <div className="ml-auto flex shrink-0 items-center gap-2">
          {CHI_DOC && (
            <span className="inline-flex h-7 items-center gap-1.5 rounded-md border border-warn/30 bg-warn/10 px-2 text-[12px] font-medium text-warn" title="AUTOREUP_READONLY=1: proxy chặn mọi thao tác ghi">
              <ShieldAlert className="size-3.5" /> Chỉ đọc
            </span>
          )}
          <NavLink to="/" className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line px-2 text-[12px] text-muted hover:text-fg" title="Việc nền đang chạy">
            <Dot tone={dangChay ? "run" : "idle"} pulse={!!dangChay} />
            <span className="so font-semibold text-fg">{dangChay}</span> đang chạy
          </NavLink>
          <NavLink
            to="/#chu-y"
            className={cn(
              "inline-flex h-7 items-center gap-1.5 rounded-md border px-2 text-[12px]",
              canChuY ? "border-warn/30 bg-warn/10 text-warn" : "border-line text-muted hover:text-fg",
            )}
          >
            <span className="so font-semibold">{canChuY}</span> cần chú ý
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
    <div className="flex min-h-dvh">
      <Sidebar />
      <div className="min-w-0 flex-1">
        <Topbar />
        <main className="mx-auto w-full max-w-[1560px] px-6 pt-6 pb-16">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
