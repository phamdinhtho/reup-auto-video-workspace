// Dải "Chuẩn bị trước" ở cuối khối Hàng đợi xử lý (14/12/2026, người dùng: "cần 1 lớp điều phối ... tránh thời gian máy rảnh thì lớp này sẽ bóc video ra
// xử lý 1 công đoạn cũng được"): lúc máy rảnh, AutoReup làm sẵn lời gốc, dịch, đọc giọng cho các phim kế tiếp. Server quyết hết
// (`GET /api/tang/xu_ly/chuan-bi`), ở đây chỉ hiện đang làm gì / vì sao không làm và công tắc.
import { Link } from "react-router";
import { enc } from "@/lib/api";
import { useChuanBiTruoc } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { PhimChuanBi } from "@/api/types";
import { Badge, GoiY, Switch, Xoay } from "@/components/ui/core";

function NhanMuc({ p }: { p: PhimChuanBi }) {
  if (p.muc === "doc") return <Badge tone="ok" title="Đã có lời gốc, bản dịch và giọng đọc: tới lượt chỉ còn ghép tiếng và dựng video">Đã đọc giọng</Badge>;
  if (p.muc === "mang") return <Badge tone="idle" title="Đã có lời gốc và bản dịch, chờ máy rảnh để đọc giọng">Đã dịch</Badge>;
  if (p.loi) return <Badge tone="warn" title={p.loi}>Lỗi lần {p.so_loi}</Badge>;
  return <Badge tone="idle">Chưa làm</Badge>;
}

export function ChuanBiTruoc() {
  const { data: d } = useChuanBiTruoc();
  const { batTatChuanBi } = useThaoTac();
  if (!d) return null; // server cũ chưa có, hoặc chưa tải xong: khối Hàng đợi vẫn dùng được bình thường
  const v = d.dang;
  return (
    <section className="border-t border-line px-4 py-3.5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="nhan-nho flex items-center gap-1.5">
          Chuẩn bị trước
          <GoiY>
            Lúc máy rảnh, AutoReup làm sẵn lời gốc, bản dịch và giọng đọc cho {d.so_phim} phim kế tiếp, để tới lượt chỉ còn dựng video. Phim đang xử lý luôn được ưu tiên: có việc là
            phần chuẩn bị dừng ngay và giữ lại phần đã làm. Đổi giọng hay cách dịch sau đó thì phần liên quan phải làm lại.
          </GoiY>
        </h3>
        <Switch size="sm" checked={d.bat} onChange={(b) => batTatChuanBi(b)} label={d.bat ? "Tắt chuẩn bị trước" : "Bật chuẩn bị trước"} />
      </div>
      {v ? (
        <p className="mt-1.5 flex min-w-0 items-center gap-2 text-[12px] text-run">
          <Xoay />
          <span className="min-w-0 truncate" title={`${v.title}: ${v.stage ?? ""}`}>
            {v.dang_dung ? "Đang nhường máy" : v.stage || "Đang bắt đầu"}
            {v.percent != null && !v.dang_dung ? ` · ${Math.round(v.percent)}%` : ""}
          </span>
        </p>
      ) : d.ly_do ? (
        <p className="mt-1.5 text-[12px] text-muted">{d.ly_do}</p>
      ) : null}
      {d.bat && d.phim.length > 0 && (
        <ul className="mt-1.5">
          {d.phim.map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-3 py-1">
              <Link to={`/ket-qua?id=${enc(p.id)}`} className="min-w-0 truncate text-[12.5px] hover:text-accent" title={p.title}>
                {p.title || "Video chưa có tên"}
              </Link>
              {v?.id === p.id ? <Badge tone="run" spin>Đang làm</Badge> : <NhanMuc p={p} />}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
