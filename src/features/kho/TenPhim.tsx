// Hộp «Tên phim» ở Kho → Video gốc (13/12/2026, người dùng: "làm tiêu đề phim ở /kho luôn ... đồng bộ với danh sách phát ... thêm nút ở /kho để làm luôn các video gốc trong kho
// (chưa đăng), nếu video nào đăng rồi thì nói tôi để tôi sửa danh sách phát ở youtube"). Chỉ phim của quy trình bật «Đặt tên phim riêng»; video lưu mới thì server tự đặt.
// Phim đã đăng: máy chỉ đề xuất, người dùng tự sửa tên danh sách phát trên YouTube rồi bấm xác nhận để AutoReup theo tên mới (bộ đăng tìm danh sách phát theo đúng tên).
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Copy, Pencil, RefreshCw, Sparkles, Square } from "lucide-react";
import { useTenPhim } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { LuotTenPhim, PhimKho, SuaYoutube } from "@/api/types";
import { Badge, Button, ErrorBox, GoiY, Meter, SkeletonRows, Xoay } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useToast } from "@/components/ui/feedback";
import { saoChep } from "@/lib/clipboard";
import { so } from "@/lib/format";

const TOI_DA = 100; // khớp kho.TIEU_DE_TOI_DA

/** Nút ở thanh lọc của tab Video gốc; ẩn khi không quy trình nào bật «Đặt tên phim riêng». */
export function NutTenPhim({ onMo }: { onMo: (id: string) => void }) {
  const [mo, setMo] = useState(false);
  const tp = useTenPhim();
  const tt = useThaoTac();
  const d = tp.data;
  // lượt vừa xong: thẻ video và tab Danh sách phát lấy tên mới
  const chay = !!d?.luot?.dang_chay;
  const truoc = useRef(chay);
  useEffect(() => {
    if (truoc.current && !chay) tt.lamMoi("kho", "series");
    truoc.current = chay;
  }, [chay, tt]);
  if (!d?.quy_trinh.length) return null;
  return (
    <>
      <Button size="md" icon={chay ? <Xoay nho /> : <Sparkles className="size-3.5" />} onClick={() => setMo(true)} title="Đặt tên phim cho video gốc, đồng bộ với danh sách phát">
        {chay ? `Đang đặt tên ${d.luot!.xong}/${d.luot!.tong}` : "Tên phim"}
        {!chay && d.chua_co.length > 0 && <span className="so text-muted">{so(d.chua_co.length)} chưa có</span>}
      </Button>
      <HopTenPhim open={mo} onClose={() => setMo(false)} onMo={onMo} />
    </>
  );
}

function tomTat(l: LuotTenPhim) {
  const ra = [
    l.da_dat && `đặt tên ${so(l.da_dat)} phim`,
    l.de_xuat && `đề xuất tên cho ${so(l.de_xuat)} danh sách phát đã có trên YouTube`,
    l.khong_ro && `${so(l.khong_ro)} phim chưa đặt được vì tên gốc không nói phim kể gì`,
    l.loi && `${so(l.loi)} phim lỗi${l.loi_cuoi ? ` (${l.loi_cuoi})` : ""}`,
  ].filter(Boolean);
  return `Lượt vừa rồi: ${ra.join(", ") || "không có phim nào đổi"}.`;
}

function HopTenPhim({ open, onClose, onMo }: { open: boolean; onClose: () => void; onMo: (id: string) => void }) {
  const tp = useTenPhim();
  const tt = useThaoTac();
  const d = tp.data;
  const luot = d?.luot;
  const chay = !!luot?.dang_chay;
  const deXuat = d?.sua_youtube.filter((x) => x.de_xuat == null).length ?? 0;
  const canLam = (d?.chua_co.length ?? 0) + deXuat;
  const moVideo = (id: string) => {
    onClose();
    onMo(id);
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      size="lg"
      title="Tên phim"
      sub={d && `${so(d.chua_co.length)} phim chưa có tên · ${so(d.da_co.length)} phim đã có tên, chưa đăng · ${so(d.sua_youtube.length)} danh sách phát YouTube cần sửa`}
      footer={
        <>
          {d && !d.ai ? (
            <span className="mr-auto text-[12px] text-warn">Chưa AI nào sẵn sàng (trang AI dịch)</span>
          ) : (
            !chay && deXuat > 0 && <span className="mr-auto text-[12px] text-subtle">Gồm {so(deXuat)} tên đề xuất cho phim đã đăng</span>
          )}
          <Button variant="ghost" onClick={onClose}>
            Đóng
          </Button>
          {chay ? (
            <Button icon={<Square className="size-3.5" />} onClick={() => tt.dungDatTenPhim()} title="Dừng sau phim đang hỏi AI, tên đã đặt vẫn giữ">
              Dừng
            </Button>
          ) : (
            <Button variant="primary" icon={<Sparkles className="size-3.5" />} disabled={!d?.ai || !canLam} onClick={() => tt.datTenPhim()}>
              {canLam ? `Đặt tên ${so(canLam)} phim` : "Không còn phim cần đặt tên"}
            </Button>
          )}
        </>
      }
    >
      {tp.isPending ? (
        <SkeletonRows n={5} />
      ) : !d ? (
        <ErrorBox error={tp.error} onRetry={() => tp.refetch()} />
      ) : (
        <div className="space-y-5">
          <p className="text-[12.5px] text-muted">
            Áp dụng cho quy trình bật «Đặt tên phim riêng»: {d.quy_trinh.map((w) => w.ten).join(", ")}{" "}
            <GoiY>AI đặt tên từ tiêu đề gốc, mỗi phim một lần. Mọi phần của phim, danh sách phát và thành phẩm dùng chung tên đó. Video lưu mới vào Kho được đặt tên tự động.</GoiY>
          </p>
          {luot && (
            <div className="space-y-1.5 text-[12.5px] text-muted" role="status">
              {chay ? (
                <>
                  <div className="truncate">
                    Đã xong {so(luot.xong)}/{so(luot.tong)} phim{d.dang && `, đang hỏi AI: ${d.dang}`}
                  </div>
                  <Meter value={luot.xong / Math.max(1, luot.tong)} label="Tiến độ đặt tên phim" />
                </>
              ) : (
                <p>
                  {tomTat(luot)} {luot.dung && <span className="text-warn">{luot.dung}</span>}
                </p>
              )}
            </div>
          )}
          {d.chua_co.length > 0 && (
            <Khoi ten="Chưa có tên" n={d.chua_co.length} goiY="Tên gốc không nói phim kể gì thì AI để trống: bước xử lý video sẽ đặt, lúc đó có lời thoại. Bạn cũng có thể tự nhập tên.">
              {d.chua_co.map((p) => (
                <DongPhim key={p.khoa} p={p} chay={chay} onMo={moVideo} />
              ))}
            </Khoi>
          )}
          {d.sua_youtube.length > 0 && (
            <Khoi ten="Đã đăng: cần bạn sửa danh sách phát trên YouTube" n={d.sua_youtube.length} goiY="AutoReup không tự đổi tên phim đã đăng. Sửa tên danh sách phát trên YouTube trước, rồi bấm «Đã sửa trên YouTube»: các phần đăng sau tìm danh sách phát theo đúng tên này.">
              {d.sua_youtube.map((x) => (
                <DongYoutube key={x.chuoi_id} x={x} onMo={moVideo} />
              ))}
            </Khoi>
          )}
          {d.da_co.length > 0 && (
            <Khoi ten="Đã có tên, chưa đăng" n={d.da_co.length}>
              {d.da_co.map((p) => (
                <DongPhim key={p.khoa} p={p} chay={chay} onMo={moVideo} />
              ))}
            </Khoi>
          )}
          {!d.sua_youtube.length && !d.chua_co.length && !d.da_co.length && <p className="text-[12.5px] text-muted">Kho chưa có video gốc nào của các quy trình này.</p>}
        </div>
      )}
    </Dialog>
  );
}

function Khoi({ ten, n, goiY, children }: { ten: string; n: number; goiY?: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-1.5 flex items-center gap-1.5 text-[13px] font-semibold">
        {ten} <span className="so text-[12px] font-normal text-subtle">{so(n)}</span>
        {goiY && <GoiY>{goiY}</GoiY>}
      </h3>
      <ul className="divide-y divide-line rounded-lg border border-line">{children}</ul>
    </section>
  );
}

/** Ô nhập tên tại dòng: Enter lưu, Esc huỷ (không đóng cả hộp). */
function ONhapTen({ dau, nhan, onLuu, onHuy }: { dau: string; nhan: string; onLuu: (ten: string) => Promise<unknown>; onHuy: () => void }) {
  const [ten, setTen] = useState(dau);
  const [ban, setBan] = useState(false);
  const luu = async () => {
    if (!ten.trim()) return;
    setBan(true);
    const r = await onLuu(ten.trim());
    setBan(false);
    if (r !== undefined) onHuy();
  };
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <input
        autoFocus
        className="o-nhap-nho min-w-0 flex-1 basis-60"
        maxLength={TOI_DA}
        value={ten}
        onChange={(e) => setTen(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") luu();
          else if (e.key === "Escape") {
            e.preventDefault();
            e.stopPropagation();
            onHuy();
          }
        }}
        aria-label={nhan}
      />
      <Button size="xs" variant="primary" loading={ban} disabled={!ten.trim()} onClick={luu}>
        Lưu
      </Button>
      <Button size="xs" variant="ghost" onClick={onHuy}>
        Huỷ
      </Button>
    </div>
  );
}

const TenGoc = ({ ten, id, onMo }: { ten: string; id: string; onMo: (id: string) => void }) => (
  <button type="button" onClick={() => onMo(id)} title={`${ten}\nBấm để mở video`} className="block w-full truncate text-left text-[11.5px] text-subtle hover:text-fg">
    {ten}
  </button>
);

function DongPhim({ p, chay, onMo }: { p: PhimKho; chay: boolean; onMo: (id: string) => void }) {
  const tt = useThaoTac();
  const [sua, setSua] = useState(false);
  return (
    <li className="flex flex-wrap items-start gap-x-3 gap-y-1.5 px-3 py-2">
      <div className="min-w-0 flex-1 basis-60 space-y-0.5">
        {sua ? (
          <ONhapTen dau={p.ten ?? ""} nhan="Tên phim" onLuu={(ten) => tt.suaTenPhim(p.khoa, ten)} onHuy={() => setSua(false)} />
        ) : (
          p.ten && <div className="text-[12.5px] font-medium">{p.ten}</div>
        )}
        <TenGoc ten={p.ten_goc} id={p.id} onMo={onMo} />
      </div>
      {!sua && (
        <div className="flex shrink-0 items-center gap-1.5">
          {p.so_phan > 1 && <span className="text-[11.5px] text-subtle">{so(p.so_phan)} phần</span>}
          {p.dang_xu_ly ? (
            <Badge tone="run" title="Đợi xử lý xong mới sửa được tên">
              Đang xử lý
            </Badge>
          ) : (
            <>
              {p.ten && (
                <Button size="xs" variant="ghost" icon={<RefreshCw className="size-3" />} disabled={chay} onClick={() => tt.datTenPhim([p.khoa])} title="Nhờ AI đặt một tên khác hẳn tên này">
                  Đặt lại
                </Button>
              )}
              <Button size="xs" icon={<Pencil className="size-3" />} onClick={() => setSua(true)}>
                {p.ten ? "Sửa" : "Tự nhập"}
              </Button>
            </>
          )}
        </div>
      )}
    </li>
  );
}

function DongYoutube({ x, onMo }: { x: SuaYoutube; onMo: (id: string) => void }) {
  const tt = useThaoTac();
  const toast = useToast();
  const [xacNhan, setXacNhan] = useState(false);
  const chep = async () => {
    const duoc = await saoChep(x.de_xuat!);
    toast(duoc ? "Đã sao chép tên mới" : "Không sao chép được, hãy bôi đen rồi chép tay", duoc ? "ok" : "err");
  };
  return (
    <li className="space-y-1.5 px-3 py-2.5">
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2.5 gap-y-0.5 text-[12.5px]">
        <dt className="text-subtle">Đang có</dt>
        <dd>
          {x.ten_youtube}
          {x.noi.filter(Boolean).length > 0 && <span className="text-subtle"> · kênh {x.noi.filter(Boolean).join(", ")}</span>}
        </dd>
        <dt className="text-subtle">Đổi thành</dt>
        <dd className={x.de_xuat ? "font-medium" : "text-muted"}>{x.de_xuat ?? "Chưa có, bấm «Đặt tên» bên dưới để AI đề xuất"}</dd>
      </dl>
      <TenGoc ten={x.ten_goc} id={x.id} onMo={onMo} />
      {xacNhan ? (
        <div className="space-y-1">
          <p className="text-[11.5px] text-muted">Nhập đúng tên danh sách phát đang hiện trên YouTube:</p>
          <ONhapTen dau={x.de_xuat ?? ""} nhan="Tên danh sách phát trên YouTube" onLuu={(ten) => tt.xacNhanTenYoutube(x.chuoi_id, ten)} onHuy={() => setXacNhan(false)} />
        </div>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {x.de_xuat && (
            <Button size="xs" icon={<Copy className="size-3" />} onClick={chep}>
              Sao chép tên mới
            </Button>
          )}
          <Button size="xs" onClick={() => setXacNhan(true)}>
            Đã sửa trên YouTube
          </Button>
          <Button size="xs" variant="ghost" onClick={() => tt.xacNhanTenYoutube(x.chuoi_id, null)} title="Không đổi danh sách phát này, AutoReup không đề xuất nữa">
            Giữ tên cũ
          </Button>
        </div>
      )}
    </li>
  );
}
