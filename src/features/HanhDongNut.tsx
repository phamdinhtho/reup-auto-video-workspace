// Nút cho một "hành động gợi ý" của server: mở trang liên quan, tạo việc (mở sẵn hộp thoại), sửa việc.
import { Link } from "react-router";
import { ArrowUpRight, Plus, Wrench } from "lucide-react";
import type { HanhDong } from "@/api/types";
import { chuyenLienKet } from "@/lib/lien-ket";

const CLS =
  "inline-flex h-7 items-center gap-1 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium whitespace-nowrap text-fg transition-colors hover:border-line-strong hover:bg-surface-3";

export function HanhDongNut({ h, onTao, onSua }: { h: HanhDong; onTao: (h: Extract<HanhDong, { kieu: "tao_viec" }>) => void; onSua: (h: Extract<HanhDong, { kieu: "sua_viec" }>) => void }) {
  if (h.kieu === "tao_viec")
    return (
      <button type="button" className={CLS + " border-accent/30 bg-accent-soft text-accent-fg hover:border-accent/60"} onClick={() => onTao(h)}>
        <Plus className="size-3.5" /> {h.nhan}
      </button>
    );
  if (h.kieu === "sua_viec")
    return (
      <button type="button" className={CLS} onClick={() => onSua(h)}>
        <Wrench className="size-3.5" /> {h.nhan}
      </button>
    );
  const l = chuyenLienKet(h.href);
  if (l.to)
    return (
      <Link to={l.to} className={CLS}>
        {h.nhan} <ArrowUpRight className="size-3.5 text-subtle" />
      </Link>
    );
  return (
    <a href={l.href} target="_blank" rel="noreferrer" className={CLS}>
      {h.nhan} <ArrowUpRight className="size-3.5 text-subtle" />
    </a>
  );
}
