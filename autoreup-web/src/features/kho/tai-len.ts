// Hàng tải video từ máy lên Kho (POST /api/library/tai-len, thân yêu cầu là nguyên file). Hàng nằm ở module, không ở component: đổi tab hay sang trang
// khác thì file vẫn tải tiếp, quay lại vẫn thấy. Gửi lần lượt từng file; dùng XMLHttpRequest vì fetch không báo được tiến độ gửi.
import { useSyncExternalStore } from "react";
import { ApiError, del, enc, loiTuPhanHoi } from "@/lib/api";
import type { MucKho } from "@/api/types";
import { choLuuXong } from "@/features/video/kho-luu";

/** Khớp DUOI_NHAN và CO_TOI_DA ở autoreup/backend/kho_video/services/tai_len_kho.py (server kiểm lại). */
export const DUOI_VIDEO = [".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".flv", ".ts", ".wmv"];
const CO_TOI_DA = 20 * 1024 ** 3;

export interface MucTaiLen {
  ma: number;
  file: File;
  quyTrinh: string;
  tt: "cho" | "gui" | "xu_ly" | "xong" | "da_co" | "loi" | "huy";
  /** phần đã gửi, 0 → 1 */
  phan: number;
  ghiChu?: string;
  loi?: string;
  /** mã mục Kho (xong / đã có) */
  item?: string;
}

let hang: MucTaiLen[] = [];
let dem = 0;
let dangChay = false;
let lamMoi: () => void = () => {};
const nghe = new Set<() => void>();
/** cách dừng file đang chạy (ngắt gửi, hoặc báo server bỏ tác vụ) */
let dung: (() => void) | null = null;

const dat = (moi: MucTaiLen[]) => {
  hang = moi;
  nghe.forEach((f) => f());
};
const sua = (ma: number, v: Partial<MucTaiLen>) => dat(hang.map((m) => (m.ma === ma ? { ...m, ...v } : m)));
const conChay = (m: MucTaiLen) => m.tt === "cho" || m.tt === "gui" || m.tt === "xu_ly";

export const useHangTaiLen = () =>
  useSyncExternalStore(
    (f) => {
      nghe.add(f);
      return () => nghe.delete(f);
    },
    () => hang,
  );

function loiTruocKhiGui(f: File): string | undefined {
  const i = f.name.lastIndexOf(".");
  if (i < 0 || !DUOI_VIDEO.includes(f.name.slice(i).toLowerCase())) return `Không phải file video được hỗ trợ (${DUOI_VIDEO.map((d) => d.slice(1)).join(", ")}).`;
  if (!f.size) return "File rỗng.";
  if (f.size > CO_TOI_DA) return "File quá lớn (tối đa 20 GB).";
}

class DaHuy extends Error {}

function gui(m: MucTaiLen): Promise<{ status: string; job_id?: string; item?: MucKho }> {
  return new Promise((ok, hong) => {
    const x = new XMLHttpRequest();
    x.open("POST", `/api/library/tai-len?name=${enc(m.file.name)}${m.quyTrinh ? `&workflow_id=${enc(m.quyTrinh)}` : ""}`);
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.upload.onprogress = (e) => e.lengthComputable && sua(m.ma, { phan: e.loaded / e.total });
    x.onabort = () => hong(new DaHuy());
    x.onerror = () => hong(new ApiError(0, "Mất kết nối khi đang gửi file. Kiểm tra AutoReup còn chạy không rồi thử lại."));
    x.onload = () => {
      let b: unknown = null;
      try {
        b = JSON.parse(x.responseText);
      } catch {
        /* lỗi không phải JSON (proxy): dùng câu theo mã trạng thái */
      }
      if (x.status >= 200 && x.status < 300 && b) ok(b as { status: string });
      else hong(new ApiError(x.status, loiTuPhanHoi(x.status, b), b));
    };
    dung = () => x.abort();
    x.send(m.file);
  });
}

const canhBaoDong = (e: BeforeUnloadEvent) => e.preventDefault();

async function chay() {
  if (dangChay) return;
  dangChay = true;
  window.addEventListener("beforeunload", canhBaoDong);
  for (let m = hang.find((x) => x.tt === "cho"); m; m = hang.find((x) => x.tt === "cho")) {
    const { ma } = m;
    let huy = false;
    try {
      sua(ma, { tt: "gui", phan: 0, loi: undefined, ghiChu: undefined });
      const r = await gui(m);
      if (r.status === "exists") {
        const da = r.item;
        sua(ma, {
          tt: "da_co",
          item: da?.id,
          ghiChu: da?.excluded
            ? "Bạn đã loại bỏ video này. Muốn lưu lại: Khôi phục nó ở Kho → Loại bỏ rồi tải lên lần nữa."
            : da?.archived
              ? "Video này đã từng lưu và đã dọn file. Muốn lưu lại: xoá mục cũ trong Kho rồi tải lên lần nữa."
              : undefined,
        });
      } else {
        sua(ma, { tt: "xu_ly", phan: 1 });
        dung = () => {
          huy = true;
          del(`/api/library/jobs/${enc(r.job_id!)}`).catch(() => {});
        };
        lamMoi();
        const item = await choLuuXong(r.job_id!, (st) => sua(ma, { ghiChu: st.note ?? undefined }));
        sua(ma, { tt: "xong", item: item?.id, ghiChu: undefined });
      }
    } catch (e) {
      if (huy || e instanceof DaHuy) sua(ma, { tt: "huy", ghiChu: undefined });
      else sua(ma, { tt: "loi", ghiChu: undefined, loi: e instanceof Error ? e.message : String(e) });
    }
    dung = null;
    lamMoi();
  }
  window.removeEventListener("beforeunload", canhBaoDong);
  dangChay = false;
}

/** Xếp thêm file vào hàng. File đang chờ / đang gửi rồi thì bỏ qua. `sauMoiFile`: làm mới các truy vấn của Kho. */
export function themTaiLen(files: File[], quyTrinh: string, sauMoiFile: () => void) {
  lamMoi = sauMoiFile;
  const trung = (f: File) => hang.some((m) => conChay(m) && m.file.name === f.name && m.file.size === f.size && m.file.lastModified === f.lastModified);
  const moi = files
    .filter((f) => !trung(f))
    .map((file): MucTaiLen => {
      const loi = loiTruocKhiGui(file);
      return { ma: ++dem, file, quyTrinh, tt: loi ? "loi" : "cho", phan: 0, loi };
    });
  dat([...hang, ...moi]);
  void chay();
}

export function huyTaiLen(m: MucTaiLen) {
  if (m.tt === "cho") sua(m.ma, { tt: "huy" });
  else if (conChay(m)) dung?.();
}

export function thuLaiTaiLen(m: MucTaiLen) {
  const loi = loiTruocKhiGui(m.file);
  sua(m.ma, loi ? { tt: "loi", loi } : { tt: "cho", loi: undefined, phan: 0 });
  void chay();
}

export const donHangTaiLen = () => dat(hang.filter(conChay));
