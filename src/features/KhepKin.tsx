// "Khép kín dây chuyền": từ chẩn đoán của server (/api/tang/dieu-phoi) dựng danh sách việc cần làm để một quy trình lớn
// tự chạy đủ vòng Lấy video → Xử lý → Đăng → Dọn kho, rồi làm một lượt sau khi người dùng duyệt.
// Quy tắc an toàn: việc ĐĂNG CÔNG KHAI tạo ra mặc định TẮT, bật thì phải gõ xác nhận; việc khác mặc định bật (người dùng bỏ tick được).
import { useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, CircleDashed, Download, Cog, Send, Archive } from "lucide-react";
import { useDang, useQuanTri, useTang } from "@/api/queries";
import { enc, post, put } from "@/lib/api";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { KHUNG_GOI_Y } from "@/api/viec";
import { laLichQuyTrinh, type QuyTrinhLon, type Tang, type ViecLich } from "@/api/types";
import { cn } from "@/lib/cn";
import { Badge, Button, Switch } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";

type Kieu = "tao" | "bat" | "sua";
interface DeXuat {
  id: string;
  khau: 0 | 1 | 2 | 3;
  kieu: Kieu;
  nhan: string;
  giaiThich: string;
  tang: Tang;
  congKhai?: boolean;
  /** kiểu "tao": thân yêu cầu tạo việc; "bat"/"sua": việc đang có */
  body?: { loai: string; ten: string; tham_so: Record<string, unknown>; che_do: "khoang" | "hang_ngay"; moi_gio: number; luc: string };
  viec?: ViecLich;
  sua?: Record<string, unknown>;
  macDinhBat: boolean;
}

const ICON_KHAU = [<Download key="1" />, <Cog key="2" />, <Send key="3" />, <Archive key="4" />];
const TEN_KHAU = ["Lấy video vào Kho", "Xử lý video", "Đăng thành phẩm", "Dọn kho"];
const NEN_TANG_TEN: Record<string, string> = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };

function dungDeXuat(q: QuyTrinhLon, viecLuuTru: ViecLich[]): DeXuat[] {
  const ra: DeXuat[] = [];
  const [k1, k2, k3] = q.khau;
  // ① Lấy video
  for (const h of k1?.hanh_dong ?? []) {
    if (h.kieu === "tao_viec")
      ra.push({
        id: `tao-${h.loai}-${JSON.stringify(h.tham_so)}`,
        khau: 0,
        kieu: "tao",
        tang: h.tang,
        nhan: h.nhan,
        giaiThich: "Tự lấy video mới của kênh nguồn về Kho, chỉ lấy khi Kho sắp hết video chờ; hết video mới thì lấy thêm video cũ.",
        body: { loai: h.loai, ten: h.ten, tham_so: h.tham_so, che_do: "khoang", moi_gio: 3, luc: "08:00" },
        macDinhBat: true,
      });
    if (h.kieu === "sua_viec") {
      const v = k1.viec.find((x) => x.id === h.id) as ViecLich | undefined;
      if (v) ra.push({ id: `sua-${v.id}`, khau: 0, kieu: "sua", tang: h.tang, nhan: `${h.nhan}: «${v.ten}»`, giaiThich: "Kênh hết video mới: lấy tiếp video cũ hơn để Kho không cạn.", viec: v, sua: { tham_so: { ...v.tham_so, tu_bo_sung: true } }, macDinhBat: true });
    }
  }
  for (const v of k1?.viec ?? []) {
    if (!laLichQuyTrinh(v) && !v.bat && (v.loai === "crawl_mot_kenh" || v.loai === "quet_kenh"))
      ra.push({ id: `bat-${v.id}`, khau: 0, kieu: "bat", tang: v.tang, nhan: `Bật «${v.ten}»`, giaiThich: "Việc lấy video của kênh nguồn đang tắt.", viec: v, macDinhBat: true });
  }
  // ② Xử lý
  if (k2 && !k2.tu_dong) {
    const tat = k2.viec.find((v) => !laLichQuyTrinh(v) && v.loai === "chay_quy_trinh" && !v.bat) as ViecLich | undefined;
    if (tat) ra.push({ id: `bat-${tat.id}`, khau: 1, kieu: "bat", tang: "xu_ly", nhan: `Bật «${tat.ten}»`, giaiThich: "Việc chạy quy trình đang tắt nên video trong Kho không tự được xử lý.", viec: tat, macDinhBat: true });
    else
      ra.push({
        id: `tao-xuly-${q.id}`,
        khau: 1,
        kieu: "tao",
        tang: "xu_ly",
        nhan: `Tạo việc chạy quy trình «${q.ten}»`,
        giaiThich: "Xử lý video chưa xử lý mỗi 2 giờ trong khung ban đêm 22h–6h; ít hơn 2 thành phẩm chờ đăng thì xử lý luôn cả ngoài khung.",
        body: { loai: "chay_quy_trinh", ten: `Xử lý: ${q.ten}`.slice(0, 80), tham_so: { workflow_id: q.id, giu_thanh_pham: 2 }, che_do: "khoang", moi_gio: 2, luc: "08:00" },
        macDinhBat: true,
      });
  }
  // ③ Đăng
  for (const h of k3?.hanh_dong ?? []) {
    if (h.kieu === "tao_viec")
      ra.push({
        id: `tao-dang-${q.id}`,
        khau: 2,
        kieu: "tao",
        tang: "studio",
        congKhai: true,
        nhan: "Tạo việc đăng thành phẩm",
        giaiThich: "Đăng CÔNG KHAI 1 thành phẩm mỗi lần lên nơi đăng đã chọn, ban ngày 6h–21h. Tạo ở trạng thái TẮT cho tới khi bạn chắc chắn.",
        body: { loai: h.loai, ten: h.ten, tham_so: { ...h.tham_so }, che_do: "khoang", moi_gio: 4, luc: "08:00" },
        macDinhBat: false,
      });
  }
  for (const v of k3?.viec ?? []) {
    if (!laLichQuyTrinh(v) && v.loai === "dang_thanh_pham" && !v.bat)
      ra.push({ id: `bat-${v.id}`, khau: 2, kieu: "bat", tang: "studio", congKhai: true, nhan: `Bật «${v.ten}»`, giaiThich: "Việc đăng đang tắt: thành phẩm chờ đăng sẽ không tự lên.", viec: v, macDinhBat: false });
  }
  // ④ Dọn kho (chung cho mọi quy trình)
  const don = viecLuuTru.filter((v) => v.loai === "don_hoan_thanh");
  if (!don.some((v) => v.bat)) {
    if (don[0]) ra.push({ id: `bat-${don[0].id}`, khau: 3, kieu: "bat", tang: "luu_tru", nhan: `Bật «${don[0].ten}»`, giaiThich: "Không tự dọn thì ổ đĩa đầy dần và vòng dừng ở trạm 1.", viec: don[0], macDinhBat: true });
    else
      ra.push({
        id: "tao-don",
        khau: 3,
        kieu: "tao",
        tang: "luu_tru",
        nhan: "Tạo việc dọn video Hoàn thành sau 7 ngày",
        giaiThich: "Mỗi ngày 03:00 xoá file của video đã đăng đủ từ 7 ngày trước, GIỮ link để không tải lại. Giải phóng ổ đĩa cho video mới.",
        body: { loai: "don_hoan_thanh", ten: "Dọn video Hoàn thành sau 7 ngày", tham_so: { so_ngay: 7 }, che_do: "hang_ngay", moi_gio: 24, luc: "03:00" },
        macDinhBat: true,
      });
  }
  return ra;
}

function NoiDung({ q, onClose }: { q: QuyTrinhLon; onClose: () => void }) {
  const tang = useTang();
  const dang = useDang();
  const qt = useQuanTri();
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const viecLuuTru = tang.data?.find((t) => t.tang === "luu_tru")?.viec ?? [];
  const dx = useMemo(() => dungDeXuat(q, viecLuuTru), [q, viecLuuTru]);
  const [chon, setChon] = useState<Record<string, boolean>>(() => Object.fromEntries(dx.map((d) => [d.id, true])));
  const [bat, setBat] = useState<Record<string, boolean>>(() => Object.fromEntries(dx.map((d) => [d.id, d.macDinhBat])));
  const [noi, setNoi] = useState<string[]>([]);
  const [dangLam, setDangLam] = useState(false);
  const noiDang = dang.data?.dich ?? [];
  const oDia = qt.data?.he_thong.find((h) => h.ma === "o_dia");
  const coDang = dx.some((d) => d.kieu === "tao" && d.congKhai && chon[d.id]);

  const lam = async () => {
    const viec = dx.filter((d) => chon[d.id]);
    if (!viec.length) return;
    const batCongKhai = viec.filter((d) => d.congKhai && bat[d.id]);
    if (batCongKhai.length) {
      const ok = await confirm({
        title: "Bật việc ĐĂNG CÔNG KHAI?",
        body: "Thành phẩm của quy trình này sẽ tự đăng công khai theo lịch. Bài đã lên rất khó thu hồi. Chỉ bật khi đã chạy thử ở trang Reels và chắc chắn đúng kênh.",
        confirm: "Bật đăng tự động",
        danger: true,
        typeToConfirm: "ĐĂNG",
      });
      if (!ok) return;
    }
    setDangLam(true);
    let ok = 0;
    const loi: string[] = [];
    for (const d of viec) {
      try {
        if (d.kieu === "tao" && d.body) {
          const g = KHUNG_GOI_Y[d.tang];
          const tham_so = d.congKhai ? { ...d.body.tham_so, dich_ids: noi } : d.body.tham_so;
          await post(`/api/tang/${d.tang}/viec`, { ...d.body, tham_so, bat: !!bat[d.id], khung_bat: g.bat, khung_tu: g.tu, khung_den: g.den });
        } else if (d.kieu === "bat" && d.viec) {
          await put(`/api/tang/${d.tang}/viec/${enc(d.viec.id)}`, { bat: true });
        } else if (d.kieu === "sua" && d.viec && d.sua) {
          await put(`/api/tang/${d.tang}/viec/${enc(d.viec.id)}`, d.sua);
        }
        ok++;
      } catch (e) {
        loi.push(`${d.nhan}: ${e instanceof Error ? e.message : String(e)}`);
      }
    }
    setDangLam(false);
    for (const k of ["tang", "dieu-phoi", "chu-y"]) qc.invalidateQueries({ queryKey: [k] });
    if (loi.length) toast(`Xong ${ok}/${viec.length} việc. Lỗi: ${loi.join(" · ")}`, "err");
    else toast(`Đã khép kín «${q.ten}»: ${ok} việc đã tạo / bật`, "ok");
    if (!loi.length) onClose();
  };

  if (!dx.length)
    return (
      <div className="flex items-start gap-3 rounded-lg border border-ok/30 bg-ok/8 p-4 text-[13px]">
        <CheckCircle2 className="mt-0.5 size-5 text-ok" />
        <div>
          <div className="font-medium text-fg">Không còn việc lịch nào thiếu</div>
          <p className="mt-1 text-muted">
            Ba khâu của quy trình và việc dọn kho đều đã có việc lịch. Nếu dây chuyền vẫn báo «Đang chờ», lý do nằm ở dữ liệu (kênh hết video, thành phẩm chưa đủ điều kiện...), xem chi tiết từng khâu.
          </p>
        </div>
      </div>
    );

  return (
    <div className="space-y-4">
      {oDia && oDia.trang_thai !== "ok" && (
        <div className="flex items-start gap-2.5 rounded-lg border border-warn/30 bg-warn/8 px-3 py-2.5 text-[12.5px]">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warn" />
          <span>
            {oDia.ten}: <b>{oDia.chi_tiet}</b>. Bật lấy video tự động khi ổ gần đầy có thể làm tải video lỗi; nên bật cả việc dọn kho.
          </span>
        </div>
      )}
      {[0, 1, 2, 3].map((k) => {
        const ds = dx.filter((d) => d.khau === k);
        const khau = q.khau[k];
        return (
          <section key={k} className="rounded-lg border border-line">
            <header className="flex items-center gap-2.5 border-b border-line px-3.5 py-2.5">
              <span className="text-muted [&>svg]:size-4">{ICON_KHAU[k]}</span>
              <span className="text-[13px] font-semibold">{TEN_KHAU[k]}</span>
              {k < 3 && khau && (
                <Badge tone={khau.tu_dong ? "ok" : "warn"} dot className="ml-auto">
                  {khau.tu_dong ? "Đã tự động" : "Chưa tự động"}
                </Badge>
              )}
            </header>
            {!ds.length ? (
              <div className="flex items-center gap-2 px-3.5 py-3 text-[12.5px] text-muted">
                <CircleDashed className="size-4 text-ok" /> Không cần thêm gì
              </div>
            ) : (
              <ul className="divide-y divide-line">
                {ds.map((d) => (
                  <li key={d.id} className={cn("px-3.5 py-3", !chon[d.id] && "opacity-60")}>
                    <div className="flex items-start gap-3">
                      <input type="checkbox" className="mt-1 accent-[var(--btn)]" checked={!!chon[d.id]} onChange={(e) => setChon((o) => ({ ...o, [d.id]: e.target.checked }))} aria-label={d.nhan} />
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2 text-[13px] font-medium text-fg">
                          {d.nhan}
                          {d.congKhai && <Badge tone="err">Công khai</Badge>}
                        </div>
                        <p className="mt-0.5 text-[12px] leading-5 text-muted">{d.giaiThich}</p>
                        {d.kieu === "tao" && d.congKhai && chon[d.id] && (
                          <div className="mt-2.5 space-y-1.5">
                            <div className="text-[12px] font-medium text-muted">Nơi đăng (mỗi nền tảng một nơi)</div>
                            <div className="grid grid-cols-2 gap-1.5">
                              {noiDang.map((n) => {
                                const on = noi.includes(n.id);
                                return (
                                  <label key={n.id} className={cn("flex cursor-pointer items-center gap-2 rounded-md border px-2.5 py-1.5 text-[12px]", on ? "border-accent/50 bg-accent-soft" : "border-line bg-surface-2")}>
                                    <input
                                      type="checkbox"
                                      className="accent-[var(--btn)]"
                                      checked={on}
                                      onChange={(e) =>
                                        setNoi((l) => {
                                          const khac = l.filter((x) => x !== n.id && noiDang.find((z) => z.id === x)?.nen_tang !== n.nen_tang);
                                          return e.target.checked ? [...khac, n.id] : l.filter((x) => x !== n.id);
                                        })
                                      }
                                    />
                                    <span className="text-subtle">{NEN_TANG_TEN[n.nen_tang] ?? n.nen_tang}</span>
                                    <span className="truncate">{n.ten}</span>
                                  </label>
                                );
                              })}
                            </div>
                            {!noi.length && <p className="text-[11.5px] text-warn">Chưa chọn nơi đăng: việc vẫn được tạo nhưng không đăng được gì cho tới khi bạn chọn.</p>}
                          </div>
                        )}
                      </div>
                      {d.kieu === "tao" && (
                        <label className="flex shrink-0 items-center gap-2 text-[12px] text-muted">
                          Bật ngay
                          <Switch size="sm" checked={!!bat[d.id]} onChange={(v) => setBat((o) => ({ ...o, [d.id]: v }))} label="Bật ngay sau khi tạo" danger={d.congKhai} disabled={!chon[d.id]} />
                        </label>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
      <div className="sticky -bottom-4 -mx-5 -mb-4 flex items-center gap-2 border-t border-line bg-surface px-5 py-3">
        <span className="mr-auto text-[12px] text-muted">
          {dx.filter((d) => chon[d.id]).length}/{dx.length} việc sẽ được làm{coDang && !noi.length ? " · việc đăng chưa có nơi đăng" : ""}
        </span>
        <Button variant="ghost" onClick={onClose}>
          Để sau
        </Button>
        <Button variant="primary" loading={dangLam} disabled={!dx.some((d) => chon[d.id])} onClick={lam}>
          Khép kín dây chuyền
        </Button>
      </div>
    </div>
  );
}

export function HopThoaiKhepKin({ q, onClose }: { q: QuyTrinhLon | null; onClose: () => void }) {
  return (
    <Dialog open={!!q} onClose={onClose} sticky size="lg" title={q ? `Khép kín dây chuyền: ${q.ten}` : ""} sub="Các việc lịch còn thiếu để quy trình tự chạy đủ vòng. Bỏ tick việc bạn không muốn làm.">
      {q && <NoiDung key={q.id} q={q} onClose={onClose} />}
    </Dialog>
  );
}
