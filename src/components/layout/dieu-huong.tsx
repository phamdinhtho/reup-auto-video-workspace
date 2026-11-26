// Cấu hình menu điều hướng: MỘT danh sách cho thanh bên và ô "Tìm trang" (Ctrl K).
// Thứ tự theo dòng chảy dữ liệu: điều hành → ① nguồn video → ② xử lý → ③ đăng → hệ thống.
import type { ReactNode } from "react";
import {
  Archive,
  Bot,
  CalendarClock,
  Clapperboard,
  Compass,
  Download,
  Languages,
  LayoutDashboard,
  ListChecks,
  PenLine,
  PlayCircle,
  Scissors,
  ScrollText,
  Send,
  SlidersHorizontal,
  Star,
  Stethoscope,
  Workflow,
} from "lucide-react";

export interface MucNav {
  to: string;
  nhan: string;
  icon: ReactNode;
  /** chữ phụ cho ô tìm trang (từ khoá đồng nghĩa) */
  tu?: string;
}
export interface NhomNav {
  ma: "dieu-hanh" | "nguon" | "xu-ly" | "dang" | "he-thong";
  ten: string;
  /** trạm của dây chuyền (1, 2, 3); không có = nhóm điều hành / hệ thống */
  buoc?: number;
  muc: MucNav[];
}

export const NAV: NhomNav[] = [
  {
    ma: "dieu-hanh",
    ten: "Điều hành",
    muc: [
      { to: "/", nhan: "Trung tâm điều hành", icon: <LayoutDashboard />, tu: "tong quan dashboard" },
      { to: "/day-chuyen", nhan: "Dây chuyền khép kín", icon: <Workflow />, tu: "dieu phoi khep kin" },
      { to: "/lich", nhan: "Việc lịch", icon: <CalendarClock />, tu: "lich hen gio" },
    ],
  },
  {
    ma: "nguon",
    ten: "Nguồn video",
    buoc: 1,
    muc: [
      { to: "/tai-video", nhan: "Tải video", icon: <Download />, tu: "download link" },
      { to: "/kham-pha", nhan: "Khám phá", icon: <Compass />, tu: "tim kiem discover" },
      { to: "/kenh", nhan: "Kênh đã lưu", icon: <Star />, tu: "profile kenh" },
      { to: "/kho", nhan: "Kho video", icon: <Archive />, tu: "library thanh pham danh sach phat link don dep" },
    ],
  },
  {
    ma: "xu-ly",
    ten: "Xử lý",
    buoc: 2,
    muc: [
      { to: "/ket-qua", nhan: "Kết quả video", icon: <ListChecks />, tu: "buoc loi" },
      { to: "/quy-trinh", nhan: "Cấu hình quy trình", icon: <SlidersHorizontal />, tu: "workflow" },
      { to: "/chay-thu-cong", nhan: "Chạy thủ công", icon: <PlayCircle />, tu: "flow long tieng dich" },
      { to: "/chinh-sua", nhan: "Chỉnh sửa video", icon: <Scissors />, tu: "editor cat che logo" },
    ],
  },
  {
    ma: "dang",
    ten: "Đăng",
    buoc: 3,
    muc: [
      { to: "/dang", nhan: "Đăng & nơi đăng", icon: <Send />, tu: "noi dang dang nhap" },
      { to: "/reels", nhan: "Reels · đăng tay", icon: <Clapperboard />, tu: "tiktok youtube facebook" },
      { to: "/noi-dung", nhan: "Nội dung", icon: <PenLine />, tu: "bai viet page" },
    ],
  },
  {
    ma: "he-thong",
    ten: "Hệ thống",
    muc: [
      { to: "/he-thong", nhan: "AI & hệ thống", icon: <Bot />, tu: "may trinh duyet csdl" },
      { to: "/ai", nhan: "AI dịch", icon: <Languages />, tu: "translate key" },
      { to: "/kiem-tra", nhan: "Kiểm tra tính năng", icon: <Stethoscope />, tu: "health" },
      { to: "/nhat-ky", nhan: "Nhật ký lỗi", icon: <ScrollText />, tu: "log loi" },
    ],
  },
];

/** Bỏ dấu, chữ thường: so khớp "kho" với "Kho", "dang" với "Đăng". */
export const boDau = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase();
