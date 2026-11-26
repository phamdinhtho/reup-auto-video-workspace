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
import { TaiVideo } from "@/pages/TaiVideo";
import { KhamPha } from "@/pages/KhamPha";
import { KenhDaLuu } from "@/pages/KenhDaLuu";
import { AiDich } from "@/pages/AiDich";
import { NoiDung } from "@/pages/noi-dung/NoiDung";
import { QuyTrinh } from "@/pages/quy-trinh/QuyTrinh";
import { ChayThuCong } from "@/pages/ChayThuCong";
import { ChinhSua } from "@/pages/ChinhSua";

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
        <Route path="tai-video" element={<TaiVideo />} />
        <Route path="kham-pha" element={<KhamPha />} />
        <Route path="kenh" element={<KenhDaLuu />} />
        <Route path="ai" element={<AiDich />} />
        <Route path="noi-dung" element={<NoiDung />} />
        <Route path="quy-trinh" element={<QuyTrinh />} />
        <Route path="chay-thu-cong" element={<ChayThuCong />} />
        <Route path="chinh-sua" element={<ChinhSua />} />
        <Route path="reels" element={<Reels />} />
        <Route path="kiem-tra" element={<KiemTra />} />
        <Route path="nhat-ky" element={<NhatKy />} />
        <Route path="*" element={<KhongThay />} />
      </Route>
    </Routes>
  );
}
