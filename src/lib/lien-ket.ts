// Link do server gợi ý (trỏ tới trang của giao diện cũ) → trang React tương ứng nếu đã có, không thì mở giao diện cũ.
import { legacy } from "./env";

export function chuyenLienKet(href: string | null | undefined): { to?: string; href?: string } {
  if (!href) return {};
  const u = new URL(href, "http://x/");
  const trang = u.pathname.replace(/^\//, "");
  if (trang === "ket-qua.html") {
    const id = u.searchParams.get("id");
    if (id) return { to: `/ket-qua?id=${encodeURIComponent(id)}` };
    if (u.hash === "#loi") return { to: "/ket-qua?nhom=loi" };
    return { to: "/ket-qua" };
  }
  if (trang === "tang.html") return { to: "/day-chuyen" };
  if (trang === "" || trang === "index.html") return { to: "/" };
  if (trang === "noi-dang.html") return { to: "/dang" };
  if (trang === "schedule.html") return { to: "/quy-trinh" };
  if (trang === "saved.html") return { to: "/kenh" };
  if (trang === "log.html") return { to: "/nhat-ky" };
  if (trang === "health.html") return { to: "/kiem-tra" };
  if (trang === "ai.html") return { to: "/ai" };
  if (trang === "reels.html") return { to: "/reels" };
  if (trang === "noi-dung.html") return { to: "/noi-dung" };
  if (trang === "flow.html") return { to: "/chay-thu-cong" };
  if (trang === "download.html") return { to: "/tai-video" };
  if (trang === "discover.html") return { to: "/kham-pha" };
  if (trang === "edit.html") return { to: u.searchParams.get("lib") ? `/chinh-sua?lib=${encodeURIComponent(u.searchParams.get("lib")!)}` : "/chinh-sua" };
  if (trang === "library.html") {
    const mo = u.searchParams.get("open") || u.searchParams.get("id");
    return { to: mo ? `/kho?mo=${encodeURIComponent(mo)}` : "/kho" };
  }
  return { href: legacy(href) };
}
