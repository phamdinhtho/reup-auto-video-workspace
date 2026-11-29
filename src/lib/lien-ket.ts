// Link do server gợi ý (dạng trang của giao diện cũ, vd "ket-qua.html?id=") → route React tương ứng.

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
  if (trang === "schedule.html") {
    // trang "Cấu hình quy trình" cũ đã vào tab Xử lý video của Việc lịch (29/11/2026); `?wf=<tên>` mở sẵn quy trình đó
    const wf = u.searchParams.get("wf");
    return { to: wf ? `/lich?tang=xu_ly&mo=${encodeURIComponent(wf)}` : "/lich?tang=xu_ly" };
  }
  if (trang === "saved.html") return { to: "/kenh" };
  // trang "Nhật ký lỗi" đã gộp vào AI & hệ thống (29/11/2026): `?tab=ai` / `#ai` là lỗi AI web
  if (trang === "log.html") return { to: `/he-thong?tab=${u.searchParams.get("tab") === "ai" || u.hash === "#ai" ? "loi_ai" : "loi"}` };
  if (trang === "health.html") return { to: "/kiem-tra" };
  if (trang === "ai.html") return { to: "/he-thong?tab=thu_tu" };   // trang "AI dịch" đã gộp vào AI & hệ thống (29/11/2026)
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
  // link ngoài (trang nền tảng) giữ nguyên; trang cũ khác không còn (giao diện public/ đã gỡ 26/11/2026): về Trung tâm điều hành
  if (/^https?:\/\//i.test(href)) return { href };
  return { to: "/" };
}
