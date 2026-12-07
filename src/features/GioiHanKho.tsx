// Giới hạn tồn Kho để đỡ tốn ổ cứng (GET/PUT /api/tang/gioi-han-kho, autoreup/backend/tang/services/gioi_han_kho.py):
// - tầng Lưu trữ: (các) quy trình của một kênh đã có từ N video chưa xử lý thì việc lấy video của kênh đó không lấy thêm, mỗi lần chỉ lấy cho đủ N.
//   Từ 28/11/2026 đếm THEO TỪNG QUY TRÌNH (`chua_xu_ly_theo` = "quy_trinh"; trước đó cả Kho cộng lại làm quy trình hết video không lấy được gì);
// - tầng Xử lý: một quy trình đã có từ N thành phẩm chờ đăng thì lần chạy TỰ ĐỘNG của chính nó không xử lý video mới (chạy tay, video làm lại không bị chặn).
//   Từ 27/11/2026 đếm THEO TỪNG QUY TRÌNH (`cho_dang_theo` = "quy_trinh"); server cũ đếm cả Kho thì vẫn hiện như trước.
// 0 = tắt.
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { HardDrive } from "lucide-react";
import { get, put } from "@/lib/api";
import { so } from "@/lib/format";
import { Badge, Button, Card, GoiY } from "@/components/ui/core";
import { useToast } from "@/components/ui/feedback";

interface GioiHan {
  chua_xu_ly: number;
  cho_dang: number;
  dang_chua_xu_ly: number;
  dang_cho_dang: number;
  toi_da: number;
  cho_dang_theo?: "quy_trinh";
  cho_dang_theo_quy_trinh?: { id: string; ten: string; so: number }[];
  chua_xu_ly_theo?: "quy_trinh";
  chua_xu_ly_theo_quy_trinh?: { id: string; ten: string; so: number }[];
  chua_xu_ly_ngoai_quy_trinh?: number;
}

const NOI_DUNG = {
  luu_tru: {
    khoa: "chua_xu_ly" as const,
    dang: "dang_chua_xu_ly" as const,
    ten: "video chưa xử lý",
    giai_thich: "Cả Kho (mọi kênh cộng lại) đã có từ số này video chưa xử lý thì các việc lấy video không lấy thêm; mỗi lần chỉ lấy cho đủ số này. Áp dụng cùng ngưỡng riêng của từng kênh.",
    giai_thich_qt:
      "Quy trình đã có từ số này video chưa xử lý thì việc lấy video của các kênh nguồn của nó không lấy thêm (mỗi lần chỉ lấy cho đủ); quy trình khác vẫn lấy. Kênh không thuộc quy trình nào tính theo video của chính kênh. Áp dụng cùng ngưỡng riêng của từng kênh.",
    du: "Đã đủ: việc lấy video của các kênh nguồn của quy trình này tạm không lấy thêm",
  },
  xu_ly: {
    khoa: "cho_dang" as const,
    dang: "dang_cho_dang" as const,
    ten: "thành phẩm chờ đăng",
    giai_thich: "Cả Kho (mọi quy trình cộng lại) đã có từ số này thành phẩm chờ đăng thì lần chạy TỰ ĐỘNG không xử lý video mới (việc lịch và lịch riêng của quy trình); chạy tay ở Chạy thủ công không bị chặn.",
    giai_thich_qt:
      "Mỗi quy trình đã có từ số này thành phẩm chờ đăng (đủ điều kiện) thì lần chạy TỰ ĐỘNG của chính nó không xử lý video mới; quy trình khác vẫn chạy. Chạy tay và video làm lại không bị chặn.",
    du: "Đã đủ: lần chạy tự động của quy trình này tạm không xử lý video mới",
  },
};

export function GioiHanKho({ tang }: { tang: "luu_tru" | "xu_ly" }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["gioi-han-kho"], queryFn: ({ signal }) => get<GioiHan>("/api/tang/gioi-han-kho", signal), refetchInterval: 30_000 });
  const nd = NOI_DUNG[tang];
  const [o, setO] = useState("");
  const [ban, setBan] = useState(false);
  const hien = q.data?.[nd.khoa];
  useEffect(() => {
    if (hien != null) setO(String(hien));
  }, [hien, tang]);
  if (!q.data) return null;
  const n = q.data[nd.khoa];
  const dang = q.data[nd.dang];
  const theoQt =
    tang === "xu_ly"
      ? q.data.cho_dang_theo === "quy_trinh"
        ? (q.data.cho_dang_theo_quy_trinh ?? [])
        : null
      : q.data.chua_xu_ly_theo === "quy_trinh"
        ? (q.data.chua_xu_ly_theo_quy_trinh ?? [])
        : null;
  const ngoai = tang === "luu_tru" ? (q.data.chua_xu_ly_ngoai_quy_trinh ?? 0) : 0;
  const doi = o.trim() !== "" && Number(o) !== n;
  const luu = async () => {
    const v = Math.round(Number(o));
    if (!Number.isFinite(v) || v < 0 || v > q.data!.toi_da) return toast(`Nhập từ 0 (tắt) đến ${q.data!.toi_da}`, "err");
    setBan(true);
    try {
      await put("/api/tang/gioi-han-kho", { [nd.khoa]: v });
      toast(v ? `Đã đặt giới hạn ${v} ${nd.ten} cho ${theoQt ? "mỗi quy trình" : "cả Kho"}` : "Đã tắt giới hạn", "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setBan(false);
    qc.invalidateQueries({ queryKey: ["gioi-han-kho"] });
  };
  return (
    <Card className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
      <HardDrive className="size-4 text-subtle max-sm:hidden" />
      <div className="min-w-0 flex-1 max-sm:basis-full">
        <div className="flex flex-wrap items-center gap-2 text-[13px]">
          <b className="inline-flex items-center gap-1">
            Giới hạn để đỡ tốn ổ cứng
            <GoiY>{theoQt && "giai_thich_qt" in nd ? nd.giai_thich_qt : nd.giai_thich}</GoiY>
          </b>
          {theoQt ? (
            <>
              <Badge tone={n > 0 ? "ok" : "idle"}>{n > 0 ? `mỗi quy trình tối đa ${n} ${nd.ten}` : `tắt`}</Badge>
              {theoQt
                .filter((x) => x.so > 0 || n > 0)
                .map((x) => (
                  <Badge key={x.id} tone={n > 0 && x.so >= n ? "warn" : "idle"} title={n > 0 && x.so >= n ? nd.du : undefined}>
                    {x.ten}: {so(x.so)}
                    {n > 0 ? `/${n}` : ""}
                  </Badge>
                ))}
              {ngoai > 0 && (
                <Badge tone="idle" title="Video gốc chưa xử lý mà không quy trình nào lấy làm nguồn: không bị tự xử lý, không chặn việc lấy video của quy trình nào">
                  {so(ngoai)} video không thuộc quy trình nào
                </Badge>
              )}
            </>
          ) : n > 0 ? (
            <Badge tone={dang >= n ? "warn" : "ok"}>
              cả Kho đang có {so(dang)}/{n} {nd.ten}
              {dang >= n ? " · đã đủ, tạm dừng" : ""}
            </Badge>
          ) : (
            <Badge tone="idle">
              tắt · cả Kho đang có {so(dang)} {nd.ten}
            </Badge>
          )}
        </div>
      </div>
      <label className="flex items-center gap-2 text-[12.5px] text-muted">
        Tối đa
        <input type="number" min={0} max={q.data.toi_da} className="o-nhap-nho so w-16" value={o} onChange={(e) => setO(e.target.value)} aria-label={`Tối đa ${nd.ten}${theoQt ? " của mỗi quy trình" : " của cả Kho"}`} />
        <span>(0 = tắt)</span>
      </label>
      <Button size="xs" variant="primary" disabled={!doi} loading={ban} onClick={luu}>
        Lưu
      </Button>
    </Card>
  );
}
