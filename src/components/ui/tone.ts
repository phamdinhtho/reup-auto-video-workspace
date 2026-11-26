// Năm sắc thái trạng thái dùng chung toàn app. Tên lớp viết đầy đủ để Tailwind quét được.
export type Tone = "ok" | "run" | "warn" | "err" | "idle" | "accent";

export const TONE_TEXT: Record<Tone, string> = {
  ok: "text-ok",
  run: "text-run",
  warn: "text-warn",
  err: "text-err",
  idle: "text-idle",
  accent: "text-accent",
};
export const TONE_DOT: Record<Tone, string> = {
  ok: "bg-ok",
  run: "bg-run",
  warn: "bg-warn",
  err: "bg-err",
  idle: "bg-idle",
  accent: "bg-accent",
};
export const TONE_SOFT: Record<Tone, string> = {
  ok: "bg-ok/12 text-ok border-ok/25",
  run: "bg-run/12 text-run border-run/25",
  warn: "bg-warn/12 text-warn border-warn/25",
  err: "bg-err/12 text-err border-err/25",
  idle: "bg-idle/10 text-muted border-line",
  accent: "bg-accent-soft text-accent-fg border-accent/25",
};
export const TONE_BAR: Record<Tone, string> = {
  ok: "bg-ok",
  run: "bg-run",
  warn: "bg-warn",
  err: "bg-err",
  idle: "bg-idle/60",
  accent: "bg-accent",
};
export const TONE_BORDER_L: Record<Tone, string> = {
  ok: "border-l-ok",
  run: "border-l-run",
  warn: "border-l-warn",
  err: "border-l-err",
  idle: "border-l-line-strong",
  accent: "border-l-accent",
};

/** Trạng thái khâu / quy trình của server → sắc thái. */
export function toneKhau(t: string | null | undefined): Tone {
  switch (t) {
    case "loi":
      return "err";
    case "cho":
      return "warn";
    case "tot":
      return "ok";
    case "nghi":
      return "idle";
    default:
      return "idle";
  }
}

export const NHAN_KHAU: Record<string, string> = { loi: "Lỗi", cho: "Đang chờ", tot: "Tốt", nghi: "Nghỉ" };

/** Trạng thái AI (quan_tri) → sắc thái. */
export function toneAi(t: string): Tone {
  return t === "san_sang" ? "ok" : t === "loi" ? "err" : t === "canh_bao" ? "warn" : t === "nghi" ? "warn" : "idle";
}
export const NHAN_AI: Record<string, string> = { san_sang: "Sẵn sàng", canh_bao: "Cảnh báo", nghi: "Đang nghỉ", loi: "Lỗi", tat: "Tắt" };

export function toneHeThong(t: string): Tone {
  return t === "ok" ? "ok" : t === "loi" ? "err" : t === "canh_bao" ? "warn" : "idle";
}

/** Trạng thái một bước xử lý (quy trình chuẩn) → sắc thái + nhãn. */
export function toneBuoc(state: string): Tone {
  switch (state) {
    case "done":
    case "success":
      return "ok";
    case "running":
      return "run";
    case "failed":
    case "error":
      return "err";
    case "stale":
    case "paused":
      return "warn";
    default:
      return "idle";
  }
}
export const NHAN_BUOC: Record<string, string> = {
  done: "Xong",
  success: "Xong",
  running: "Đang chạy",
  failed: "Lỗi",
  error: "Lỗi",
  stale: "Cần làm lại",
  pending: "Chờ",
  skip: "Bỏ qua",
  paused: "Tạm dừng",
};
