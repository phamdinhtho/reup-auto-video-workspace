// Bảng route. Mỗi trang là một chunk riêng (React.lazy, 27/11/2026): trước đó cả app là MỘT file JS ~830 KB, mở trang nào cũng phải tải
// và phân tích hết 17 trang. Khung (thanh bên, thanh trên) nằm ở AppShell và hiện ngay; trang đang tải thì AppShell hiện khung chờ
// (Suspense quanh <Outlet />). Trang đầu hiện xong thì `taiSanCacTrang` tải sẵn các trang còn lại lúc trình duyệt rảnh, nên chuyển trang vẫn tức thì.
import { lazy, useEffect, type ComponentType } from "react";
import { Route, Routes } from "react-router";
import { AppShell } from "@/components/layout/AppShell";

type NapTrang = () => Promise<ComponentType>;

/** Một trang tải muộn từ module có export tên `ten` (các trang export theo tên, không có default). */
function trang<M extends Record<string, unknown>>(nap: () => Promise<M>, ten: keyof M): { nap: NapTrang; C: ComponentType } {
  const napTrang: NapTrang = () => nap().then((m) => m[ten] as ComponentType);
  return { nap: napTrang, C: lazy(() => napTrang().then((C) => ({ default: C }))) };
}

const TRANG = {
  TongQuan: trang(() => import("@/pages/TongQuan"), "TongQuan"),
  DayChuyen: trang(() => import("@/pages/DayChuyen"), "DayChuyen"),
  ViecLich: trang(() => import("@/pages/ViecLich"), "ViecLichTrang"),
  KetQua: trang(() => import("@/pages/KetQua"), "KetQua"),
  Kho: trang(() => import("@/pages/Kho"), "Kho"),
  Dang: trang(() => import("@/pages/Dang"), "Dang"),
  HeThong: trang(() => import("@/pages/HeThong"), "HeThong"),
  TaiVideo: trang(() => import("@/pages/TaiVideo"), "TaiVideo"),
  KhamPha: trang(() => import("@/pages/KhamPha"), "KhamPha"),
  KenhDaLuu: trang(() => import("@/pages/KenhDaLuu"), "KenhDaLuu"),
  QuanLyAi: trang(() => import("@/pages/QuanLyAi"), "QuanLyAi"),
  NoiDung: trang(() => import("@/pages/noi-dung/NoiDung"), "NoiDung"),
  QuyTrinh: trang(() => import("@/pages/quy-trinh/QuyTrinh"), "QuyTrinh"),
  ChayThuCong: trang(() => import("@/pages/ChayThuCong"), "ChayThuCong"),
  ChinhSua: trang(() => import("@/pages/ChinhSua"), "ChinhSua"),
  Reels: trang(() => import("@/pages/Reels"), "Reels"),
  KiemTra: trang(() => import("@/pages/KiemTra"), "KiemTra"),
  NhatKy: trang(() => import("@/pages/NhatKy"), "NhatKy"),
  CaiDat: trang(() => import("@/pages/CaiDat"), "CaiDat"),
  KhongThay: trang(() => import("@/pages/KhongThay"), "KhongThay"),
};

let daTaiSan = false;
/** Tải sẵn mọi trang khi trình duyệt rảnh (gọi một lần sau khi trang đầu hiện). Lỗi tải sẵn bỏ qua: lúc mở trang đó sẽ tải lại và báo lỗi nếu còn hỏng. */
function taiSanCacTrang() {
  if (daTaiSan) return;
  daTaiSan = true;
  const chay = () => {
    for (const t of Object.values(TRANG)) t.nap().catch(() => {});
  };
  if ("requestIdleCallback" in window) window.requestIdleCallback(chay, { timeout: 4000 });
  else setTimeout(chay, 1500);
}

export function App() {
  useEffect(taiSanCacTrang, []);
  const T = Object.fromEntries(Object.entries(TRANG).map(([k, v]) => [k, v.C])) as Record<keyof typeof TRANG, ComponentType>;
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<T.TongQuan />} />
        <Route path="day-chuyen" element={<T.DayChuyen />} />
        <Route path="lich" element={<T.ViecLich />} />
        <Route path="ket-qua" element={<T.KetQua />} />
        <Route path="kho" element={<T.Kho />} />
        <Route path="dang" element={<T.Dang />} />
        <Route path="he-thong" element={<T.HeThong />} />
        <Route path="tai-video" element={<T.TaiVideo />} />
        <Route path="kham-pha" element={<T.KhamPha />} />
        <Route path="kenh" element={<T.KenhDaLuu />} />
        <Route path="ai" element={<T.QuanLyAi />} />
        <Route path="noi-dung" element={<T.NoiDung />} />
        <Route path="quy-trinh" element={<T.QuyTrinh />} />
        <Route path="chay-thu-cong" element={<T.ChayThuCong />} />
        <Route path="chinh-sua" element={<T.ChinhSua />} />
        <Route path="reels" element={<T.Reels />} />
        <Route path="kiem-tra" element={<T.KiemTra />} />
        <Route path="nhat-ky" element={<T.NhatKy />} />
        <Route path="cai-dat" element={<T.CaiDat />} />
        <Route path="*" element={<T.KhongThay />} />
      </Route>
    </Routes>
  );
}
