// Thành phần giao diện cơ bản: nút, nhãn, thẻ, công tắc, ô chọn phân đoạn, trạng thái trống / đang tải / lỗi.
import { forwardRef, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { AlertTriangle, Info, Loader2, RefreshCw } from "lucide-react";
import { cn } from "@/lib/cn";
import { TONE_BAR, TONE_DOT, TONE_SOFT, TONE_TEXT, type Tone } from "./tone";

// ---------------------------------------------------------------- Button
type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "subtle";
type ButtonSize = "xs" | "sm" | "md";
const BTN_VARIANT: Record<ButtonVariant, string> = {
  primary: "bg-btn text-white hover:bg-btn-hover border border-transparent",
  secondary: "bg-surface-2 text-fg border border-line hover:border-line-strong hover:bg-surface-3",
  ghost: "text-muted hover:text-fg hover:bg-surface-2 border border-transparent",
  subtle: "bg-accent-soft text-accent-fg border border-accent/25 hover:border-accent/50",
  danger: "bg-transparent text-err border border-err/40 hover:bg-err/10",
};
const BTN_SIZE: Record<ButtonSize, string> = {
  xs: "h-7 px-2 text-[12px] gap-1 rounded-md",
  sm: "h-8 px-2.5 text-[12.5px] gap-1.5 rounded-md",
  md: "h-9 px-3.5 text-[13px] gap-2 rounded-lg",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  icon?: ReactNode;
}
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "sm", loading, icon, className, children, disabled, type = "button", ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      className={cn(
        "inline-flex shrink-0 items-center justify-center font-medium whitespace-nowrap transition-colors disabled:opacity-50",
        BTN_VARIANT[variant],
        BTN_SIZE[size],
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 className="size-3.5 animate-spin" /> : icon}
      {children}
    </button>
  );
});

export function IconButton({ label, className, children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={cn("inline-flex size-8 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-2 hover:text-fg", className)}
      {...rest}
    >
      {children}
    </button>
  );
}

/** Link mở trang khác (giao diện cũ) trong tab mới, cùng dáng IconButton. */
export function IconLink({ label, href, children, className }: { label: string; href: string; children: ReactNode; className?: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      aria-label={label}
      title={label}
      className={cn("inline-flex size-8 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-2 hover:text-fg", className)}
    >
      {children}
    </a>
  );
}

/** Link dạng nút phụ, mở trong tab mới. */
export function LinkButton({ href, children, icon, className }: { href: string; children: ReactNode; icon?: ReactNode; className?: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className={cn(
        "inline-flex h-7 shrink-0 items-center gap-1 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium whitespace-nowrap text-fg transition-colors hover:border-line-strong hover:bg-surface-3",
        className,
      )}
    >
      {icon}
      {children}
    </a>
  );
}

// ---------------------------------------------------------------- Badge / Dot
export function Dot({ tone = "idle", pulse, className }: { tone?: Tone; pulse?: boolean; className?: string }) {
  return <span aria-hidden className={cn("inline-block size-2 shrink-0 rounded-full", TONE_DOT[tone], pulse && "nhip", className)} />;
}

/** Vòng xoay "đang chạy" (dùng thay chấm trạng thái ở chỗ cần nổi bật; tắt chuyển động khi người dùng chọn giảm chuyển động). */
export function Xoay({ nho, className }: { nho?: boolean; className?: string }) {
  return <Loader2 aria-hidden className={cn("shrink-0 animate-spin text-run motion-reduce:animate-none", nho ? "size-3" : "size-3.5", className)} />;
}

export function Badge({ tone = "idle", children, className, dot, pulse, spin, title }: { tone?: Tone; children: ReactNode; className?: string; dot?: boolean; pulse?: boolean; spin?: boolean; title?: string }) {
  return (
    <span title={title} className={cn("inline-flex h-[22px] shrink-0 items-center gap-1.5 rounded-full border px-2 text-[11.5px] font-medium whitespace-nowrap", TONE_SOFT[tone], className)}>
      {spin ? <Xoay nho /> : dot && <Dot tone={tone} pulse={pulse} className="size-1.5" />}
      {children}
    </span>
  );
}

export function Tag({ children, className, title }: { children: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cn("inline-flex h-5 max-w-full min-w-0 items-center rounded border border-line bg-surface-2 px-1.5 text-[11px] text-muted whitespace-nowrap", className)}>
      <span className="truncate">{children}</span>
    </span>
  );
}

// ---------------------------------------------------------------- Card
export function Card({ className, children, as: As = "section" }: { className?: string; children: ReactNode; as?: "section" | "div" | "article" }) {
  return <As className={cn("rounded-xl border border-line bg-surface", className)}>{children}</As>;
}

/** Câu giải thích nằm sau biểu tượng ⓘ cạnh tiêu đề (29/11/2026, người dùng: "mấy câu này nên để vào icon ... ai muốn xem thì xem tránh tốn diện tích, sửa cho
 * các page khác luôn"): rê chuột / Tab tới thì hiện, bấm thì ghim, bấm ra ngoài hoặc Esc để đóng. Chỉ cho câu MÔ TẢ cố định; số liệu (`sub`) và cảnh báo vẫn hiện. */
export function GoiY({ children, nhan = "Giải thích", className }: { children: ReactNode; nhan?: string; className?: string }) {
  const [mo, setMo] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!mo) return;
    const ngoai = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setMo(false);
    };
    const phim = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMo(false);
    };
    document.addEventListener("mousedown", ngoai);
    document.addEventListener("keydown", phim);
    return () => {
      document.removeEventListener("mousedown", ngoai);
      document.removeEventListener("keydown", phim);
    };
  }, [mo]);
  return (
    <span ref={ref} className={cn("group/goiy relative inline-flex align-middle", className)}>
      <button
        type="button"
        aria-label={nhan}
        aria-expanded={mo}
        onClick={(e) => {
          e.stopPropagation();
          setMo(!mo);
        }}
        className={cn("inline-flex size-5 items-center justify-center rounded-full text-subtle hover:bg-surface-2 hover:text-fg", mo && "bg-surface-2 text-fg")}
      >
        <Info className="size-3.5" />
      </button>
      <span
        role="tooltip"
        className={cn(
          "absolute top-full left-0 z-40 mt-1.5 w-max max-w-[min(440px,80vw)] rounded-lg border border-line-strong bg-surface-3 px-3 py-2 text-left text-[12.5px] leading-5 font-normal tracking-normal whitespace-normal text-fg",
          mo ? "block" : "hidden group-hover/goiy:block group-focus-within/goiy:block",
        )}
      >
        {children}
      </span>
    </span>
  );
}

export function CardHeader({ title, sub, goiY, icon, actions, className }: { title: ReactNode; sub?: ReactNode; goiY?: ReactNode; icon?: ReactNode; actions?: ReactNode; className?: string }) {
  return (
    <header className={cn("flex items-start gap-3 border-b border-line px-4 py-3 max-sm:flex-wrap max-sm:gap-y-2", className)}>
      {icon && <span className="mt-0.5 text-muted">{icon}</span>}
      <div className="min-w-0 flex-1 max-sm:basis-auto">
        <h2 className="flex items-center gap-1 text-[13.5px] font-semibold leading-5 text-fg">
          <span className="min-w-0">{title}</span>
          {goiY && <GoiY>{goiY}</GoiY>}
        </h2>
        {sub && <p className="mt-0.5 text-[12px] leading-4 text-muted">{sub}</p>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-1.5 max-sm:max-w-full max-sm:flex-wrap">{actions}</div>}
    </header>
  );
}

// ---------------------------------------------------------------- Switch
export function Switch({
  checked,
  onChange,
  disabled,
  label,
  danger,
  size = "md",
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  disabled?: boolean;
  label: string;
  danger?: boolean;
  size?: "sm" | "md";
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={(e) => {
        e.stopPropagation();
        onChange(!checked);
      }}
      className={cn(
        "relative inline-flex shrink-0 items-center rounded-full border transition-colors disabled:opacity-50",
        size === "md" ? "h-5 w-9" : "h-4 w-7",
        checked ? (danger ? "border-err/60 bg-err/80" : "border-btn bg-btn") : "border-line-strong bg-surface-3",
      )}
    >
      <span
        className={cn(
          "inline-block rounded-full bg-white transition-transform",
          size === "md" ? "size-3.5" : "size-2.5",
          checked ? (size === "md" ? "translate-x-[18px]" : "translate-x-[14px]") : "translate-x-[2px]",
        )}
      />
    </button>
  );
}

// ---------------------------------------------------------------- Segmented
export function Seg<T extends string>({
  value,
  onChange,
  items,
  className,
  size = "sm",
}: {
  value: T;
  onChange: (v: T) => void;
  items: { value: T; label: ReactNode; count?: number; tone?: Tone }[];
  className?: string;
  size?: "sm" | "md";
}) {
  return (
    <div role="tablist" className={cn("inline-flex max-w-full items-center gap-0.5 overflow-x-auto rounded-lg border border-line bg-surface-2 p-0.5", className)}>
      {items.map((it) => {
        const on = it.value === value;
        return (
          <button
            key={it.value}
            role="tab"
            aria-selected={on}
            type="button"
            onClick={() => onChange(it.value)}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-md font-medium whitespace-nowrap transition-colors",
              size === "sm" ? "h-7 px-2.5 text-[12.5px]" : "h-8 px-3 text-[13px]",
              on ? "bg-surface text-fg ring-1 ring-line-strong" : "text-muted hover:text-fg",
            )}
          >
            {it.tone && <Dot tone={it.tone} className="size-1.5" />}
            {it.label}
            {it.count != null && <span className={cn("so text-[11px]", on ? "text-muted" : "text-subtle")}>{it.count}</span>}
          </button>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------- Meter (thanh tỉ lệ)
export function Meter({ value, tone = "accent", className, label }: { value: number; tone?: Tone; className?: string; label?: string }) {
  const v = Math.max(0, Math.min(1, Number.isFinite(value) ? value : 0));
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-surface-3", className)} role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(v * 100)} aria-label={label}>
      <div className={cn("h-full rounded-full transition-[width] duration-500", TONE_BAR[tone])} style={{ width: `${v * 100}%` }} />
    </div>
  );
}

// ---------------------------------------------------------------- Trạng thái trống / tải / lỗi
export function Empty({ icon, title, children, className }: { icon?: ReactNode; title: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-2 px-6 py-10 text-center", className)}>
      {icon && <div className="text-subtle">{icon}</div>}
      <p className="text-[13px] font-medium text-fg">{title}</p>
      {children && <div className="max-w-md text-[12.5px] text-muted">{children}</div>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("nhip rounded-md bg-surface-3/70", className)} />;
}

export function SkeletonRows({ n = 4, className }: { n?: number; className?: string }) {
  return (
    <div className={cn("space-y-2 p-4", className)}>
      {Array.from({ length: n }, (_, i) => (
        <Skeleton key={i} className="h-9 w-full" />
      ))}
    </div>
  );
}

export function ErrorBox({ error, onRetry, className }: { error: unknown; onRetry?: () => void; className?: string }) {
  const msg = error instanceof Error ? error.message : String(error ?? "Lỗi không rõ");
  return (
    <div className={cn("flex items-start gap-3 rounded-lg border border-err/30 bg-err/8 px-3.5 py-3 text-[12.5px]", className)}>
      <AlertTriangle className="mt-0.5 size-4 shrink-0 text-err" />
      <p className="min-w-0 flex-1 text-fg">{msg}</p>
      {onRetry && (
        <Button size="xs" variant="ghost" icon={<RefreshCw className="size-3.5" />} onClick={onRetry}>
          Thử lại
        </Button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- Field (nhãn + ô)
export function Field({ label, hint, children, className }: { label: ReactNode; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <label className={cn("block space-y-1.5", className)}>
      <span className="block text-[12px] font-medium text-muted">{label}</span>
      {children}
      {hint && <span className="block text-[11.5px] leading-4 text-subtle">{hint}</span>}
    </label>
  );
}

export function ToneText({ tone, children, className }: { tone: Tone; children: ReactNode; className?: string }) {
  return <span className={cn(TONE_TEXT[tone], className)}>{children}</span>;
}

/** Thanh tiêu đề của một trang: tiêu đề, mô tả, thao tác. */
export function PageHeader({ title, sub, goiY, actions, children }: { title: ReactNode; sub?: ReactNode; goiY?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end gap-x-6 gap-y-3">
      <div className="min-w-0 flex-1">
        <h1 className="flex items-center gap-1.5 text-[20px] font-semibold tracking-tight text-fg">
          <span className="min-w-0">{title}</span>
          {goiY && <GoiY nhan="Giải thích trang này">{goiY}</GoiY>}
        </h1>
        {sub && <p className="mt-1 max-w-3xl text-[13px] text-muted">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      {children}
    </div>
  );
}
