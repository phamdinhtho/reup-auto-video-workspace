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
  if (trang === "library.html" && !u.searchParams.get("open") && !u.hash) return { to: "/kho" };
  return { href: legacy(href) };
}
