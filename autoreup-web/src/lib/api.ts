// Gọi API AutoReup (cùng gốc qua proxy của Vite: /api → AUTOREUP_API).
// Lỗi của FastAPI có dạng {"detail": "..."} hoặc {"detail": [{msg, loc}]} (lỗi kiểm tra dữ liệu): đổi thành một câu tiếng Việt đọc được.

export class ApiError extends Error {
  status: number;
  /** thân phản hồi lỗi đã đọc JSON (vd 409 kèm `conflict`), null nếu không có */
  body: unknown;
  constructor(status: number, message: string, body: unknown = null) {
    super(message);
    this.status = status;
    this.body = body;
    this.name = "ApiError";
  }
}

export function loiTuPhanHoi(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((d: { msg?: string; loc?: unknown[] }) => {
        const o = Array.isArray(d.loc) ? d.loc.filter((x) => x !== "body").join(".") : "";
        return o ? `${o}: ${d.msg ?? "không hợp lệ"}` : d.msg ?? "không hợp lệ";
      })
      .join("; ");
  }
  if (status === 0) return "Không kết nối được AutoReup. Kiểm tra server ở cổng 8000 đã chạy chưa.";
  if (status === 404) return "Không tìm thấy (404).";
  if (status >= 500) return `AutoReup báo lỗi máy chủ (${status}).`;
  return `Yêu cầu thất bại (${status}).`;
}

type Tuy = Omit<RequestInit, "body"> & { json?: unknown; body?: BodyInit | null };

export async function api<T = unknown>(path: string, init: Tuy = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  let res: Response;
  try {
    res = await fetch(path, {
      ...rest,
      headers: json !== undefined ? { "Content-Type": "application/json", ...(headers || {}) } : headers,
      body: json !== undefined ? JSON.stringify(json) : rest.body,
    });
  } catch {
    throw new ApiError(0, loiTuPhanHoi(0, null));
  }
  const text = await res.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
    }
  }
  if (!res.ok) throw new ApiError(res.status, loiTuPhanHoi(res.status, body), body);
  return body as T;
}

export const get = <T,>(path: string, signal?: AbortSignal) => api<T>(path, { signal });
export const post = <T,>(path: string, json?: unknown) => api<T>(path, { method: "POST", json: json ?? {} });
export const put = <T,>(path: string, json: unknown) => api<T>(path, { method: "PUT", json });
export const del = <T,>(path: string) => api<T>(path, { method: "DELETE" });

export const enc = encodeURIComponent;

/** Chuỗi JSON trong cột kết quả của việc lịch (ket_qua) → đối tượng, hỏng thì null. */
export function docJson<T = Record<string, unknown>>(raw: unknown): T | null {
  if (raw && typeof raw === "object") return raw as T;
  if (typeof raw !== "string" || !raw.trim().startsWith("{")) return null;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}
