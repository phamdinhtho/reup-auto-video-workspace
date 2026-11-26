// Vùng che của trình Chỉnh sửa và theo dõi vật thể, port features/editor/regions.js:
// mỗi vùng có đoạn áp dụng [start, end) (giây của video nguồn, end null = tới hết) và có thể bám theo một vật thể:
// POST /api/edit/track {video, t, x, y, w, h, until?} → tác vụ trả `keyframes` [[giây, x, y, w, h], ...] (toạ độ 0..1).
// Có `track` thì x/y/w/h chỉ là khung ban đầu; server chỉ che trong khoảng thời gian của dấu vết (EditRegion ở backend).
import { enc, get, post } from "@/lib/api";

export interface VungSua {
  x: number;
  y: number;
  w: number;
  h: number;
  mode: "blur" | "box" | "delogo";
  start: number;
  end: number | null;
  track?: number[][];
  trackInfo?: { tracker?: string; stopped?: string; weak?: boolean };
  label?: string;
}
export type NguonVideo = { kind: "library" | "upload"; ref: string };

/** Khung của vùng tại thời điểm t: nội suy giữa hai điểm dấu vết; null nếu vùng không có tác dụng lúc đó. */
export function khungLuc(v: VungSua, t: number): { x: number; y: number; w: number; h: number } | null {
  if (t < (v.start || 0) - 0.05 || (v.end != null && t > v.end)) return null;
  const k = v.track;
  if (!k?.length) return v;
  if (t < k[0][0] - 0.05 || t > k[k.length - 1][0] + 0.15) return null;
  let i = 0;
  while (i < k.length - 1 && k[i + 1][0] <= t) i++;
  const a = k[i];
  const b = k[Math.min(i + 1, k.length - 1)];
  const r = b[0] > a[0] ? Math.min(1, Math.max(0, (t - a[0]) / (b[0] - a[0]))) : 0;
  const n = (j: number) => a[j] + (b[j] - a[j]) * r;
  return { x: n(1), y: n(2), w: n(3), h: n(4) };
}

interface KetQuaTheoDoi {
  keyframes: number[][];
  tracker?: string;
  stopped?: string;
  weak?: boolean;
  start: number;
  end: number;
  warnings?: string[];
}

/** Theo dõi vật thể bắt đầu từ khung của vùng ở giây t; trả vùng đã gắn dấu vết + lời nhắc. `onJob` để nút Huỷ gọi DELETE. */
export async function theoDoiVatThe(
  video: NguonVideo,
  v: VungSua,
  t: number,
  onTienDo: (chu: string, pct: number | null) => void,
  onJob: (id: string) => void,
): Promise<{ vung: VungSua; ghiChu: string }> {
  const body: Record<string, unknown> = { video, t: Math.round(t * 100) / 100, x: v.x, y: v.y, w: v.w, h: v.h };
  if (v.end != null && v.end > t + 0.3) body.until = v.end;
  const job = await post<{ id: string }>("/api/edit/track", body);
  onJob(job.id);
  for (;;) {
    await new Promise((r) => setTimeout(r, 600));
    const st = await get<{ status: string; percent?: number; error?: string | null; result?: KetQuaTheoDoi }>(`/api/edit/jobs/${enc(job.id)}`);
    if (st.status === "error") throw new Error(st.error === "Đã huỷ" ? "Đã huỷ theo dõi" : st.error || "Theo dõi lỗi");
    if (st.status === "done" && st.result) {
      const res = st.result;
      const k = res.keyframes;
      const [, x, y, w, h] = k[0];
      return {
        vung: { ...v, track: k, trackInfo: { tracker: res.tracker, stopped: res.stopped, weak: res.weak }, start: res.start, end: Math.round((res.end + 0.1) * 100) / 100, x, y, w, h },
        ghiChu: res.warnings?.length ? res.warnings.join(" ") : `Đã bám theo vật thể tới giây ${res.end.toFixed(1)}. Tua video để xem khung che có bám đúng; chỗ nào lệch thì bỏ theo dõi và khoanh lại.`,
      };
    }
    onTienDo(st.status === "queued" ? "Đang chờ đến lượt..." : "Đang theo dõi vật thể...", st.status === "running" && (st.percent ?? 0) > 0 ? st.percent! : null);
  }
}

/** Gói vùng cho thân yêu cầu /api/edit/jobs (EditRegion). */
export const vungGui = (ds: VungSua[]) =>
  ds.map((r) => ({ x: +r.x.toFixed(4), y: +r.y.toFixed(4), w: +r.w.toFixed(4), h: +r.h.toFixed(4), mode: r.mode, start: r.start || 0, end: r.end, ...(r.track?.length ? { track: r.track } : {}) }));
