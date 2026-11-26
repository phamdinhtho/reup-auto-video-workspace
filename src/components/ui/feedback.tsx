// Thông báo nổi (toast) và hộp xác nhận dạng Promise, thay cho window.alert/confirm (chặn cả trang).
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { cn } from "@/lib/cn";
import { Button } from "./core";
import { Dialog } from "./Dialog";

// ---------------------------------------------------------------- Toast
type ToastKind = "ok" | "err" | "info" | "warn";
interface ToastItem {
  id: number;
  kind: ToastKind;
  text: string;
}
const ToastCtx = createContext<(text: string, kind?: ToastKind) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

const ICON: Record<ToastKind, ReactNode> = {
  ok: <CheckCircle2 className="size-4 text-ok" />,
  err: <XCircle className="size-4 text-err" />,
  warn: <AlertTriangle className="size-4 text-warn" />,
  info: <Info className="size-4 text-accent" />,
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const seq = useRef(0);
  const bo = useCallback((id: number) => setItems((l) => l.filter((t) => t.id !== id)), []);
  const show = useCallback(
    (text: string, kind: ToastKind = "info") => {
      const id = ++seq.current;
      setItems((l) => [...l.slice(-3), { id, kind, text }]);
      window.setTimeout(() => bo(id), kind === "err" ? 9000 : 4500);
    },
    [bo],
  );
  // Khung toast là một popover (lớp trên cùng của trình duyệt): hiện lại mỗi lần có toast mới để nằm TRÊN cả hộp thoại <dialog> đang mở.
  const khung = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = khung.current as (HTMLDivElement & { showPopover?: () => void; hidePopover?: () => void }) | null;
    if (!el?.showPopover) return;
    try {
      if (el.matches(":popover-open")) el.hidePopover?.();
      if (items.length) el.showPopover();
    } catch {
      /* trình duyệt cũ không có popover: vẫn hiện bằng position fixed */
    }
  }, [items]);
  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div
        ref={khung}
        popover="manual"
        aria-live="polite"
        className="pointer-events-none fixed inset-auto right-4 bottom-4 z-[100] m-0 flex w-[min(420px,92vw)] flex-col gap-2 overflow-visible border-0 bg-transparent p-0"
      >
        {items.map((t) => (
          <div key={t.id} className="pointer-events-auto flex items-start gap-2.5 rounded-lg border border-line-strong bg-surface-2 px-3.5 py-3 text-[13px]">
            <span className="mt-0.5">{ICON[t.kind]}</span>
            <p className="min-w-0 flex-1 leading-5">{t.text}</p>
            <button type="button" onClick={() => bo(t.id)} className="text-subtle hover:text-fg" aria-label="Đóng thông báo">
              <X className="size-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

// ---------------------------------------------------------------- Confirm
export interface ConfirmOpts {
  title: string;
  body?: ReactNode;
  confirm?: string;
  cancel?: string;
  /** Thao tác nguy hiểm / công khai: nút đỏ, và (tuỳ chọn) bắt gõ lại một chữ để xác nhận. */
  danger?: boolean;
  typeToConfirm?: string;
}
const ConfirmCtx = createContext<(o: ConfirmOpts) => Promise<boolean>>(async () => false);
export const useConfirm = () => useContext(ConfirmCtx);

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<(ConfirmOpts & { resolve: (v: boolean) => void }) | null>(null);
  const [typed, setTyped] = useState("");
  const ask = useCallback(
    (o: ConfirmOpts) =>
      new Promise<boolean>((resolve) => {
        setTyped("");
        setState({ ...o, resolve });
      }),
    [],
  );
  const done = (v: boolean) => {
    state?.resolve(v);
    setState(null);
  };
  const blocked = !!state?.typeToConfirm && typed.trim().toLowerCase() !== state.typeToConfirm.toLowerCase();
  return (
    <ConfirmCtx.Provider value={ask}>
      {children}
      <Dialog
        open={!!state}
        onClose={() => done(false)}
        size="sm"
        title={
          <span className="flex items-center gap-2">
            {state?.danger && <AlertTriangle className="size-4 text-err" />}
            {state?.title}
          </span>
        }
        footer={
          <>
            <Button variant="ghost" onClick={() => done(false)}>
              {state?.cancel ?? "Huỷ"}
            </Button>
            <Button variant={state?.danger ? "danger" : "primary"} disabled={blocked} onClick={() => done(true)} className={cn(state?.danger && "bg-err/10")}>
              {state?.confirm ?? "Đồng ý"}
            </Button>
          </>
        }
      >
        <div className="space-y-3 text-[13px] leading-5 text-muted">
          {state?.body}
          {state?.typeToConfirm && (
            <label className="block space-y-1.5">
              <span className="block text-[12px]">
                Gõ <b className="text-fg">{state.typeToConfirm}</b> để xác nhận
              </span>
              <input autoFocus className="o-nhap" value={typed} onChange={(e) => setTyped(e.target.value)} />
            </label>
          )}
        </div>
      </Dialog>
    </ConfirmCtx.Provider>
  );
}
