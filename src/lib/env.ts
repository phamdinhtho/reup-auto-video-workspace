// Biến build-time do vite.config.ts đặt (define).
declare const __AUTOREUP_URL__: string;
declare const __CHI_DOC__: boolean;

/** Địa chỉ gốc của AutoReup (backend + giao diện cũ public/). */
export const AUTOREUP_URL: string = __AUTOREUP_URL__;

/** Đang chạy ở chế độ chỉ đọc (AUTOREUP_READONLY=1): proxy chặn mọi thao tác ghi. */
export const CHI_DOC: boolean = __CHI_DOC__;

/** Link tới một trang của giao diện cũ (ví dụ "schedule.html?wf=..."), luôn ghép với địa chỉ AutoReup gốc. */
export function legacy(href: string | null | undefined): string {
  if (!href) return AUTOREUP_URL;
  if (/^https?:\/\//i.test(href)) return href;
  return `${AUTOREUP_URL}/${href.replace(/^\/+/, "")}`;
}
