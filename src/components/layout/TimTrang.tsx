// Ô "Tìm trang" (Ctrl K / Ctrl P): gõ vài chữ (không cần dấu) rồi Enter để sang trang. Dùng <dialog> gốc (giữ focus, Esc để đóng).
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { CornerDownLeft, Search } from "lucide-react";
import { cn } from "@/lib/cn";
import { boDau, NAV } from "./dieu-huong";

const TAT_CA = NAV.flatMap((g) => g.muc.map((m) => ({ ...m, nhom: g.buoc ? `${g.buoc} · ${g.ten}` : g.ten })));

export function TimTrang({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [q, setQ] = useState("");
  const [chon, setChon] = useState(0);
  const nav = useNavigate();
  const ds = useMemo(() => {
    const k = boDau(q.trim());
    if (!k) return TAT_CA;
    return TAT_CA.filter((m) => boDau(`${m.nhan} ${m.nhom} ${m.tu ?? ""} ${m.to}`).includes(k));
  }, [q]);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      setQ("");
      setChon(0);
      d.showModal();
    } else if (!open && d.open) d.close();
  }, [open]);
  useEffect(() => setChon(0), [q]);

  const di = (to: string) => {
    onClose();
    nav(to);
  };
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onMouseDown={(e) => e.target === ref.current && onClose()}
      className="m-auto mt-[14vh] w-[min(560px,92vw)] rounded-xl border border-line-strong bg-surface p-0 text-fg"
      aria-label="Tìm trang"
    >
      {open && (
        <div>
          <label className="flex items-center gap-2.5 border-b border-line px-4">
            <Search className="size-4 text-subtle" />
            <input
              autoFocus
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") {
                  e.preventDefault();
                  setChon((i) => Math.min(ds.length - 1, i + 1));
                } else if (e.key === "ArrowUp") {
                  e.preventDefault();
                  setChon((i) => Math.max(0, i - 1));
                } else if (e.key === "Enter" && ds[chon]) {
                  e.preventDefault();
                  di(ds[chon].to);
                }
              }}
              placeholder="Đi tới trang... (gõ không dấu cũng được)"
              className="h-12 flex-1 bg-transparent text-[14px] outline-none placeholder:text-subtle"
            />
          </label>
          <ul className="max-h-[50vh] overflow-y-auto p-1.5" role="listbox">
            {ds.length ? (
              ds.map((m, i) => (
                <li key={m.to} role="option" aria-selected={i === chon}>
                  <button
                    type="button"
                    onMouseMove={() => setChon(i)}
                    onClick={() => di(m.to)}
                    className={cn("flex h-10 w-full items-center gap-3 rounded-lg px-3 text-left text-[13px]", i === chon ? "bg-accent-soft text-fg" : "text-muted")}
                  >
                    <span className={cn("[&>svg]:size-4", i === chon ? "text-accent" : "text-subtle")}>{m.icon}</span>
                    <span className="flex-1 truncate font-medium">{m.nhan}</span>
                    <span className="text-[11.5px] text-subtle">{m.nhom}</span>
                    {i === chon && <CornerDownLeft className="size-3.5 text-accent" />}
                  </button>
                </li>
              ))
            ) : (
              <li className="px-3 py-6 text-center text-[13px] text-subtle">Không có trang nào khớp "{q}"</li>
            )}
          </ul>
          <div className="flex items-center gap-3 border-t border-line px-4 py-2 text-[11.5px] text-subtle">
            <span>
              <kbd className="phim">↑</kbd> <kbd className="phim">↓</kbd> chọn
            </span>
            <span>
              <kbd className="phim">Enter</kbd> mở
            </span>
            <span>
              <kbd className="phim">Esc</kbd> đóng
            </span>
          </div>
        </div>
      )}
    </dialog>
  );
}
