// Ô chọn lịch chạy của một việc lịch: theo khoảng (mỗi N giờ) hoặc hằng ngày, cộng khung giờ tự chạy.
// Dùng chung cho hộp tạo / sửa việc lịch (HopThoaiViec) và trình Khép kín dây chuyền (chỉnh lịch trước khi tạo).
import { useState } from "react";
import { KHUNG_NHANH } from "@/api/viec";
import { Seg } from "@/components/ui/core";

export interface GiaTriLich {
  che_do: "khoang" | "hang_ngay";
  /** giữ dạng chuỗi để người dùng gõ dở (ví dụ "0,") không bị ép số */
  moi_gio: string;
  luc: string;
  khung_bat: boolean;
  khung_tu: string;
  khung_den: string;
}

const khungCoSan = (v: GiaTriLich) => (!v.khung_bat ? "ca_ngay" : KHUNG_NHANH.find((k) => k.bat && k.tu === v.khung_tu && k.den === v.khung_den)?.id);

/** Lỗi nhập của lịch, rỗng = hợp lệ. */
export function loiLich(v: GiaTriLich): string {
  return v.che_do === "khoang" && !(Number(v.moi_gio) >= 0.05) ? "Khoảng chạy phải từ 0,05 giờ" : "";
}

export function LichChay({ v, onChange }: { v: GiaTriLich; onChange: (v: GiaTriLich) => void }) {
  const dat = (x: Partial<GiaTriLich>) => onChange({ ...v, ...x });
  // "Tự chọn" phải mở ô giờ ngay cả khi giờ đang trùng một khung có sẵn (trước đây bấm "Tự chọn" lúc đang ở "Ban đêm" thì không thấy gì đổi)
  const [tuChon, setTuChon] = useState(!khungCoSan(v));
  const khungId = tuChon ? "tu_chon" : (khungCoSan(v) ?? "tu_chon");
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-[12px] font-medium text-muted">Lịch chạy</span>
        <Seg
          value={v.che_do}
          onChange={(che_do) => dat({ che_do })}
          items={[
            { value: "khoang", label: "Theo khoảng" },
            { value: "hang_ngay", label: "Hằng ngày" },
          ]}
        />
        {v.che_do === "khoang" ? (
          <label className="flex items-center gap-2 text-[12.5px] text-muted">
            Mỗi
            <input type="number" step={0.1} min={0.05} max={720} className="o-nhap-nho so w-20" value={v.moi_gio} onChange={(e) => dat({ moi_gio: e.target.value })} />
            giờ
          </label>
        ) : (
          <label className="flex items-center gap-2 text-[12.5px] text-muted">
            Lúc
            <input type="time" className="o-nhap-nho so" value={v.luc} onChange={(e) => dat({ luc: e.target.value })} />
          </label>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-[12px] font-medium text-muted">Khung giờ tự chạy</span>
        <Seg
          value={khungId}
          onChange={(id) => {
            if (id === "tu_chon") {
              setTuChon(true);
              dat({ khung_bat: true });
              return;
            }
            const k = KHUNG_NHANH.find((x) => x.id === id)!;
            setTuChon(false);
            dat({ khung_bat: k.bat, khung_tu: k.tu, khung_den: k.den });
          }}
          items={[...KHUNG_NHANH.map((k) => ({ value: k.id as string, label: k.nhan })), { value: "tu_chon", label: "Tự chọn" }]}
        />
        {khungId === "tu_chon" && (
          <span className="flex items-center gap-1.5 text-[12.5px] text-muted">
            <input type="time" className="o-nhap-nho so" value={v.khung_tu} onChange={(e) => dat({ khung_tu: e.target.value })} />–
            <input type="time" className="o-nhap-nho so" value={v.khung_den} onChange={(e) => dat({ khung_den: e.target.value })} />
          </span>
        )}
      </div>
      {loiLich(v) && <p className="text-[11.5px] text-err">{loiLich(v)}</p>}
    </div>
  );
}
