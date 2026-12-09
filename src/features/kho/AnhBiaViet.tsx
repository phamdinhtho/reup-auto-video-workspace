// Ảnh bìa tiếng Việt của một mục Kho, port pages/library/thumbvi.js:
// - "Tạo ảnh bìa mới bằng AI" (POST thumb/new, Gemini rồi Meta AI): làm mới ảnh bìa gốc cho khác ảnh gốc + chữ mới; kiểu "nhan_vat" cắt nhân vật từ video rồi ghép;
//   bật "Claude kiểm ảnh bìa" (Quản lý AI › Dịch & điều phối) thì Claude xem ảnh vừa tạo, chưa đạt thì AI vẽ lại một lần; nút bấm tay vẫn GIỮ ảnh chưa đạt và báo lỗi Claude thấy
//   (`kiem`, `kiem_mo_ta`; quy trình thì chặn). Nút "Thay chữ Trung bằng tiếng Việt" (thumb/localize, đọc chữ tại máy) đã gỡ 09/12/2026: ảnh bìa luôn do AI làm;
// - Gemini còn lượt chưa lấy được ảnh (thumb_pending): nút "Kiểm tra kết quả" (POST thumb/check) mở lại cuộc trò chuyện để lấy ảnh;
// bản Việt lưu cạnh ảnh gốc (không ghi đè), xoá được (DELETE thumb/vi).
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, ImageOff, Trash2 } from "lucide-react";
import { del, enc, get, post } from "@/lib/api";
import { slugify } from "@/lib/format";
import type { MucKho } from "@/api/types";
import { Button } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";

interface KiemAnhBia {
  trang_thai: "dat" | "chua_dat" | "bo_qua";
  loi: string[];
  ly_do: string;
}
interface KetQuaMoi {
  nguon?: string;
  nen?: string;
  ai?: boolean;
  giay?: number;
  so_nhan_vat?: number;
  khac?: number;
  note?: string;
  kiem?: KiemAnhBia | null;
  kiem_mo_ta?: string;
}
const TONE_KIEM = { dat: "text-ok", chua_dat: "text-warn", bo_qua: "text-muted" } as const;

// `note` của server đã chứa câu kiểm khi chưa đạt / chưa kiểm được: bỏ ra để không lặp với dòng kết quả kiểm riêng.
function boCauKiem(note: string, cau?: string) {
  if (!cau) return note;
  return note
    .split("; ")
    .filter((p) => p !== cau)
    .join("; ");
}

export function AnhBiaViet({ m, onClose }: { m: MucKho | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [dang, setDang] = useState<"" | "moi" | "nhan_vat">("");
  const [kiemTra, setKiemTra] = useState(false);
  const [cho, setCho] = useState(false);
  const [ghiChu, setGhiChu] = useState("");
  const [kiem, setKiem] = useState<{ trang_thai: KiemAnhBia["trang_thai"]; cau: string } | null>(null);
  const [coViet, setCoViet] = useState(false);
  const [phienBan, setPhienBan] = useState(0);
  const id = m?.id ?? "";
  // danh sách Kho không mang cờ thumb_pending, chỉ chi tiết của mục có
  const ct = useQuery({ queryKey: ["kho-muc", id], enabled: !!id, queryFn: ({ signal }) => get<MucKho>(`/api/library/${enc(id)}`, signal) });

  useEffect(() => {
    setDang("");
    setGhiChu("");
    setKiem(null);
    setCoViet(!!m?.has_thumb_vi);
    setCho(false);
    setPhienBan(Date.now());
  }, [m]);
  useEffect(() => {
    if (ct.data) setCho(!!ct.data.thumb_pending);
  }, [ct.data]);

  if (!m) return null;
  const lamMoi = () => {
    qc.invalidateQueries({ queryKey: ["kho"] });
    qc.invalidateQueries({ queryKey: ["kho-muc", id] });
  };
  const coAnh = () => {
    setCoViet(true);
    setPhienBan(Date.now());
    lamMoi();
  };

  const taoMoi = async (kieu?: "nhan_vat") => {
    setDang(kieu ?? "moi");
    setKiem(null);
    setGhiChu(kieu ? "Đang tìm và cắt nhân vật từ video (khoảng 20 giây), rồi nhờ AI hài hoà ảnh (khoảng 20 đến 60 giây)..." : "Đang nhờ AI làm mới ảnh bìa gốc (khoảng 20 đến 60 giây)...");
    try {
      const d = await post<KetQuaMoi>(`/api/library/${enc(id)}/thumb/new`, kieu ? { kieu } : {});
      const ten = d.nguon === "meta" ? "Meta AI" : "Gemini";
      const cach =
        d.nen === "ghep"
          ? `${ten} đã hài hoà ảnh ghép ${d.so_nhan_vat} nhân vật cắt từ video`
          : d.ai
            ? `${ten} đã làm mới từ ${d.nen === "anh_goc" ? "ảnh bìa gốc" : "khung hình của video"}`
            : `khung hình ở giây ${d.giay}`;
      const note = boCauKiem(d.note ?? "", d.kiem_mo_ta);
      setGhiChu(`Đã tạo ảnh bìa mới: ${cach}${typeof d.khac === "number" ? `, khác ảnh gốc ${Math.round(d.khac * 100)}%` : ""}.${note ? ` Lưu ý: ${note}.` : ""} Xem lại rồi tải về.`);
      setKiem(d.kiem && d.kiem_mo_ta ? { trang_thai: d.kiem.trang_thai, cau: d.kiem_mo_ta } : null);
      coAnh();
    } catch (e) {
      setGhiChu(e instanceof Error ? e.message : String(e));
    }
    setDang("");
  };

  const kiemTraKetQua = async () => {
    setKiemTra(true);
    setGhiChu("Đang mở lại cuộc trò chuyện Gemini để lấy ảnh (khoảng 10 đến 40 giây)...");
    try {
      const d = await post<{ found?: boolean; note?: string }>(`/api/library/${enc(id)}/thumb/check`);
      if (d.found) {
        setCho(false);
        setGhiChu("Đã lấy được ảnh Gemini tạo. Xem lại rồi tải về.");
        coAnh();
      } else {
        setCho(true);
        setGhiChu(d.note || "Gemini chưa có ảnh, kiểm tra lại sau ít phút.");
      }
    } catch (e) {
      setGhiChu(e instanceof Error ? e.message : String(e));
    }
    setKiemTra(false);
  };

  const xoaViet = async () => {
    try {
      await del(`/api/library/${enc(id)}/thumb/vi`);
      setCoViet(false);
      setKiem(null);
      setGhiChu("Đã xoá bản tiếng Việt (ảnh gốc vẫn còn).");
      lamMoi();
    } catch {
      setGhiChu("Không xoá được, thử lại sau.");
    }
  };

  const ban = !!dang || kiemTra;
  return (
    <Dialog open onClose={onClose} size="xl" title="Ảnh bìa tiếng Việt" sub={m.title}>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <figure className="space-y-1.5">
          <figcaption className="nhan-nho">Ảnh bìa gốc</figcaption>
          <img src={`/api/library/${enc(id)}/thumb`} alt="Ảnh bìa gốc" className="aspect-video w-full rounded-lg border border-line bg-[#0a0a0b] object-contain" />
        </figure>
        <figure className="space-y-1.5">
          <figcaption className="nhan-nho">Bản tiếng Việt / ảnh bìa mới</figcaption>
          {coViet ? (
            <img src={`/api/library/${enc(id)}/thumb?lang=vi&t=${phienBan}`} alt="Ảnh bìa tiếng Việt" className="aspect-video w-full rounded-lg border border-line bg-[#0a0a0b] object-contain" />
          ) : (
            <div className="flex aspect-video w-full flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-line text-[12.5px] text-subtle">
              <ImageOff className="size-6" /> Chưa có bản tiếng Việt
            </div>
          )}
        </figure>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button variant="primary" loading={dang === "moi"} disabled={ban} onClick={() => taoMoi()} title="AI (Gemini, dự phòng Meta AI) làm mới ảnh bìa gốc cho khác ảnh gốc và viết lại chữ trên ảnh">
          Tạo ảnh bìa mới bằng AI
        </Button>
        <Button loading={dang === "nhan_vat"} disabled={ban} onClick={() => taoMoi("nhan_vat")} title="Tự cắt nhân vật từ video rồi ghép, AI chỉ hài hoà và vẽ chữ (không vẽ lại mặt)">
          Ghép nhân vật từ video + AI
        </Button>
        {cho && (
          <Button variant="subtle" loading={kiemTra} disabled={kiemTra} onClick={kiemTraKetQua} title="Gemini còn lượt chưa lấy được ảnh: mở lại cuộc trò chuyện để lấy">
            Kiểm tra kết quả
          </Button>
        )}
        {coViet && (
          <>
            <a
              href={`/api/library/${enc(id)}/thumb?lang=vi`}
              download={`${slugify(m.title || "") || "anh-bia"}-vi.jpg`}
              className="ml-auto inline-flex h-8 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[12.5px] font-medium hover:border-line-strong"
            >
              <Download className="size-3.5" /> Tải về
            </a>
            <Button variant="danger" icon={<Trash2 className="size-3.5" />} disabled={ban} onClick={xoaViet}>
              Xoá bản Việt
            </Button>
          </>
        )}
      </div>
      {ghiChu && <p className="mt-3 text-[12.5px] text-muted">{ghiChu}</p>}
      {kiem && (
        <p className={`mt-1 text-[12.5px] ${TONE_KIEM[kiem.trang_thai]}`}>
          {kiem.cau}
          {kiem.trang_thai === "chua_dat" && ". Ảnh vẫn được giữ để bạn tự xem: chưa ưng thì bấm tạo lại."}
        </p>
      )}
    </Dialog>
  );
}
