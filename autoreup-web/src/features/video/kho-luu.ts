// Lưu link trang video vào Kho (server tự phân tích và tải, hoặc tải đúng link tải xuống người dùng dán) và hỏi link nào đã có trong Kho.
import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, enc, get, post } from "@/lib/api";
import type { MucKho } from "@/api/types";

export interface VideoThe {
  id: string;
  title: string;
  thumbnail?: string | null;
  duration?: number | null;
  view_count?: number | null;
  published?: number | null;
  channel?: string | null;
  channel_url?: string | null;
  url: string;
  members_only?: boolean;
  /** chữ phụ (Douyin qua dấu trang: "1,2 triệu thích · 3 ngày trước") */
  extra?: string;
}

export interface ThemLuu {
  download_url?: string;
  title?: string;
  channel?: string;
  channel_url?: string;
  description?: string;
  duration?: number;
}

interface TacVuLuu {
  status: string;
  percent?: number;
  error?: string;
  /** việc đang làm, server ghi ("Đang đổi sang mp4"...) */
  note?: string | null;
  item?: MucKho;
}

/** Lưu một link vào Kho rồi theo dõi tới khi xong; `onBuoc` nhận {status, percent}. Đã có thì trả mục có sẵn. */
export async function luuVaoKho(url: string, onBuoc?: (st: TacVuLuu) => void, them?: ThemLuu): Promise<MucKho | undefined> {
  const d = await post<{ status: string; job_id?: string; item?: MucKho }>("/api/library", { url, ...(them || {}) });
  if (d.status === "exists") return d.item;
  return choLuuXong(d.job_id!, onBuoc);
}

/** Theo dõi một tác vụ lưu vào Kho tới khi xong; lỗi / huỷ thì ném Error. */
export async function choLuuXong(jobId: string, onBuoc?: (st: TacVuLuu) => void): Promise<MucKho | undefined> {
  for (;;) {
    await new Promise((r) => setTimeout(r, 1000));
    const st = await get<TacVuLuu>(`/api/library/jobs/${enc(jobId)}`);
    onBuoc?.(st);
    if (st.status === "done") return st.item;
    if (st.status === "error") throw new Error(st.error || "Không lưu được vào Kho");
    if (st.status === "cancelled") throw new Error("Đã huỷ lưu vào Kho");
  }
}

/** {link: mã mục Kho} cho các link đã có file trong Kho. Server nhận tối đa 100 link mỗi lần nên chia lô; lô lỗi coi như chưa có. */
export async function timTrongKho(urls: string[]): Promise<Record<string, string>> {
  const found: Record<string, string> = {};
  for (let i = 0; i < urls.length; i += 100) {
    try {
      Object.assign(found, (await post<{ found: Record<string, string> }>("/api/library/check", { urls: urls.slice(i, i + 100) })).found || {});
    } catch {
      /* chế độ chỉ đọc hoặc Kho tắt: coi như chưa có */
    }
  }
  return found;
}

/** Hook: nhớ link nào đã có trong Kho cho một danh sách link (tự hỏi lại khi danh sách đổi). */
export function useTrongKho(urls: string[]) {
  const [found, setFound] = useState<Record<string, string>>({});
  const khoa = urls.join("\n");
  useEffect(() => {
    let huy = false;
    if (!urls.length) return;
    timTrongKho(urls).then((f) => !huy && setFound((o) => ({ ...o, ...f })));
    return () => {
      huy = true;
    };
  }, [khoa]); // eslint-disable-line react-hooks/exhaustive-deps
  const danhDau = useCallback((url: string, id: string) => setFound((o) => ({ ...o, [url]: id })), []);
  return { found, danhDau };
}

/** Hook: trạng thái lưu từng link (đang gửi / % / lỗi), dùng cho nút "Lưu vào kho" trên thẻ video. */
export function useLuuKho(onXong?: (url: string, item: MucKho | undefined) => void) {
  const [dang, setDang] = useState<Record<string, { pct: number | null; loi?: string }>>({});
  const qc = useQueryClient();
  const xong = useRef(onXong);
  xong.current = onXong;
  const luu = useCallback(
    async (url: string, them?: ThemLuu) => {
      setDang((o) => ({ ...o, [url]: { pct: null } }));
      try {
        const item = await luuVaoKho(url, (st) => setDang((o) => ({ ...o, [url]: { pct: st.status === "downloading" ? Math.round(st.percent || 0) : null } })), them);
        setDang((o) => {
          const n = { ...o };
          delete n[url];
          return n;
        });
        qc.invalidateQueries({ queryKey: ["kho"] });
        xong.current?.(url, item);
        return item;
      } catch (e) {
        setDang((o) => ({ ...o, [url]: { pct: null, loi: e instanceof ApiError || e instanceof Error ? e.message : String(e) } }));
        return undefined;
      }
    },
    [qc],
  );
  return { dang, luu };
}

export const khoaNenTang = (p: string | null | undefined) => String(p || "").toLowerCase();

/** Link nhúng trình phát chính thức của nền tảng (giống embedUrl của giao diện cũ); null nếu không nhúng được. */
export function linkNhung(nenTang: string, v: Pick<VideoThe, "id">): string | null {
  const id = String(v.id || "");
  const k = khoaNenTang(nenTang);
  if (k === "youtube" && /^[\w-]{11}$/.test(id)) return `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0`;
  if (k === "bilibili" && /^BV[0-9A-Za-z]+$/.test(id)) return `https://player.bilibili.com/player.html?bvid=${id}&autoplay=1&high_quality=1`;
  if (k === "tiktok" && /^\d+$/.test(id)) return `https://www.tiktok.com/embed/v2/${id}`;
  return null;
}

/** Trang snapwc.com để lấy link tải xuống thủ công theo nền tảng. */
export const SNAPWC: Record<string, string> = { bilibili: "bilibili", youtube: "youtube-v2", facebook: "facebook", tiktok: "tiktok" };
