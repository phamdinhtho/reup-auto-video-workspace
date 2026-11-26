import { Route, Routes } from "react-router";
import { AppShell } from "@/components/layout/AppShell";
import { TongQuan } from "@/pages/TongQuan";
import { DayChuyen } from "@/pages/DayChuyen";
import { ViecLichTrang } from "@/pages/ViecLich";
import { KetQua } from "@/pages/KetQua";
import { Kho } from "@/pages/Kho";
import { Dang } from "@/pages/Dang";
import { HeThong } from "@/pages/HeThong";
import { KhongThay } from "@/pages/KhongThay";
import { NhatKy } from "@/pages/NhatKy";
import { KiemTra } from "@/pages/KiemTra";
import { Reels } from "@/pages/Reels";

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<TongQuan />} />
        <Route path="day-chuyen" element={<DayChuyen />} />
        <Route path="lich" element={<ViecLichTrang />} />
        <Route path="ket-qua" element={<KetQua />} />
        <Route path="kho" element={<Kho />} />
        <Route path="dang" element={<Dang />} />
        <Route path="he-thong" element={<HeThong />} />
        <Route path="reels" element={<Reels />} />
        <Route path="kiem-tra" element={<KiemTra />} />
        <Route path="nhat-ky" element={<NhatKy />} />
        <Route path="*" element={<KhongThay />} />
      </Route>
    </Routes>
  );
}
