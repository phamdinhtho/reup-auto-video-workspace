// Hộp thoại và ngăn kéo bên phải, dựng trên <dialog> gốc của trình duyệt (tự giữ focus, Esc để đóng).
import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/cn";
import { IconButton } from "./core";

interface Props {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  sub?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  size?: "sm" | "md" | "lg" | "xl" | "full";
  /** Ngăn kéo bám mép phải, cao hết màn hình. */
  side?: boolean;
  /** Không đóng khi bấm ra ngoài (biểu mẫu đang sửa dở). */
  sticky?: boolean;
}

const W = { sm: "w-[min(440px,94vw)]", md: "w-[min(600px,94vw)]", lg: "w-[min(820px,96vw)]", xl: "w-[min(1080px,96vw)]", full: "w-[min(1600px,97vw)] max-w-none" };

export function Dialog({ open, onClose, title, sub, children, footer, size = "md", side, sticky }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    else if (!open && d.open) d.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onMouseDown={(e) => {
        if (!sticky && e.target === ref.current) onClose();
      }}
      className={cn(
        "border-line bg-surface p-0 text-fg",
        side
          ? "fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-dvh max-w-none rounded-none border-l"
          : "m-auto max-h-[88dvh] rounded-xl border",
        side ? (size === "xl" ? "w-[min(1080px,100vw)]" : "w-[min(780px,100vw)]") : W[size],
      )}
    >
      {open && (
        <div className={cn("flex flex-col", side ? "h-full" : "max-h-[calc(88dvh-2px)]")}>
          <header className="flex items-start gap-3 border-b border-line px-4 py-3.5 sm:px-5 sm:py-4">
            <div className="min-w-0 flex-1">
              <h2 className="text-[15px] font-semibold leading-6">{title}</h2>
              {sub && <div className="mt-0.5 text-[12.5px] text-muted">{sub}</div>}
            </div>
            <IconButton label="Đóng" onClick={onClose} className="-mr-1.5 -mt-0.5">
              <X className="size-4" />
            </IconButton>
          </header>
          <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-5">{children}</div>
          {footer && <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-4 py-3 sm:px-5">{footer}</footer>}
        </div>
      )}
    </dialog>
  );
}
