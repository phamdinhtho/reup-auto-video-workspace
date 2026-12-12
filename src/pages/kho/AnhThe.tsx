// Ảnh bìa trên thẻ của trang Kho (mọi tab): bấm mở hộp xem video, góc dưới phải là độ dài, góc trên trái là nhãn tuỳ tab.
import { useState, type ReactNode } from "react";
import { Film } from "lucide-react";
import { enc } from "@/lib/api";
import { dongHo } from "@/lib/format";
import type { MucKho } from "@/api/types";

export function AnhThe({ m, onMo, dai = m.duration, trai }: { m: MucKho; onMo: () => void; dai?: number | null; trai?: ReactNode }) {
  const [loi, setLoi] = useState(false);
  return (
    // overflow-hidden: không có thì ảnh dọc 9:16 (bản Shorts) đẩy khung aspect-video cao ra (min-height tự động của aspect-ratio)
    <button type="button" onClick={onMo} className="relative block aspect-video overflow-hidden bg-[#0a0a0b]" aria-label={`Mở ${m.title}`}>
      {m.has_thumb && !loi ? (
        <img src={`/api/library/${enc(m.id)}/thumb${m.has_thumb_vi ? "?lang=vi" : ""}`} alt="" loading="lazy" onError={() => setLoi(true)} className="size-full object-contain" />
      ) : (
        <div className="flex size-full items-center justify-center text-subtle">
          <Film className="size-7" />
        </div>
      )}
      {dai ? <span className="so absolute right-1.5 bottom-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[11px] font-medium text-white">{dongHo(dai)}</span> : null}
      {trai}
    </button>
  );
}

export function NhanAnh({ do: mauDo, title, children }: { do?: boolean; title?: string; children: ReactNode }) {
  return (
    <span className={mauDo ? "absolute top-1.5 left-1.5 rounded bg-err px-1.5 py-0.5 text-[10.5px] font-semibold text-white" : "absolute top-1.5 left-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[10.5px] font-semibold text-white"} title={title}>
      {children}
    </span>
  );
}
