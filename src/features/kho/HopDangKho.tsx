// Đăng MỘT thành phẩm bằng trình duyệt (POST /api/library/{id}/dang), port `dangTrinhDuyet` của giao diện cũ (pages/library/studio.js):
// - chỉ nơi đăng của nền tảng đã đăng nhập; bỏ nền tảng đã có bài (trừ "Đăng lại" ở nơi đã có bài = force) và nền tảng đang có việc đăng chạy;
// - mỗi nền tảng chọn MỘT nơi, mặc định là nơi đã định cho video (`noiDinh`: muc_tieu → dang_do.dich → page), KHÔNG đoán theo thứ tự danh sách
//   (bản cũ từng đăng nhầm kênh YouTube vì vậy); không có nơi đã định thì để người dùng tự chọn, chọn nơi khác nơi đã định thì cảnh báo;
// - đăng thật phải gõ ĐĂNG; chạy thử dừng trước nút đăng cuối, không đăng và không ghi dấu;
// - "Dùng nguyên ảnh bìa gốc" (`anh_bia_goc`, 11/12/2026) đặt ảnh bìa của video nguồn thay ảnh bìa AI của thành phẩm; mỗi lần mở hộp về tắt;
// - YouTube chọn Công khai / Riêng tư (`yt_hien_thi`, 12/12/2026), chọn sẵn chế độ đã dùng cho video này; Facebook / TikTok luôn công khai.
import { useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import { enc, post } from "@/lib/api";
import { useDang } from "@/api/queries";
import type { HienThiYt, MucKho, NoiDang } from "@/api/types";
import { hienThiYt } from "@/api/viec";
import { ChonHienThiYt, GhiChuRiengTu } from "@/features/HienThiYt";
import { noiDinh, quaTrinhDuyet, TEN_NEN_TANG, viecDangChay } from "@/api/dang-trang-thai";
import { Button, ErrorBox, SkeletonRows } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useToast } from "@/components/ui/feedback";

export interface YeuCauDang {
  m: MucKho;
  chayThu?: boolean;
  /** chỉ đăng (lại) lên nền tảng này */
  chiNenTang?: string | null;
  /** nút "Đăng lại" ở nơi ĐÃ có bài: đăng THÊM một bài (force), bài cũ không bị xoá */
  dangLai?: boolean;
}

const NEN_TANG = ["youtube", "facebook", "tiktok"];
const tenNoi = (x: NoiDang) => `${x.ten} · ${x.nen_tang === "youtube" ? "YouTube" : x.nen_tang === "tiktok" ? "TikTok" : x.loai === "ca_nhan" ? "Facebook cá nhân" : "Facebook page"}`;

export function HopDangKho({ yc, onClose }: { yc: YeuCauDang | null; onClose: () => void }) {
  const dang = useDang();
  const qc = useQueryClient();
  const toast = useToast();
  const [chon, setChon] = useState<Record<string, string>>({});
  const [go, setGo] = useState("");
  const [ban, setBan] = useState(false);
  const [anhBiaGoc, setAnhBiaGoc] = useState(false);
  const [ytHienThi, setYtHienThi] = useState<HienThiYt>("cong_khai");
  const m = yc?.m;
  const chayThu = !!yc?.chayThu;
  const dangLai = !!yc?.dangLai;

  const tinh = useMemo(() => {
    const d = dang.data;
    if (!d || !m) return null;
    const web = quaTrinhDuyet(m);
    const daDang = !chayThu && web && !dangLai ? Object.keys(m.publish?.dang || {}) : [];
    const dangChay = chayThu ? [] : d.viec.filter((v) => v.ma_muc === m.id && viecDangChay(v)).map((v) => v.nen_tang);
    const dn = (nt: string) => !!d.nen_tang[nt]?.dang_nhap_luc;
    const nhom = NEN_TANG.filter((nt) => !yc?.chiNenTang || nt === yc.chiNenTang)
      .map((nt) => ({
        nt,
        dinh: noiDinh(m, nt, d.dich),
        ds: d.dich.filter((x) => x.nen_tang === nt),
        dangNhap: dn(nt),
        daDang: daDang.includes(nt),
        dangChay: dangChay.includes(nt),
      }))
      .filter((g) => g.ds.length || g.nt === yc?.chiNenTang);
    return { nhom, dich: d.dich, lai: !chayThu && web && !dangLai && !!(yc?.chiNenTang || m.publish?.error) };
  }, [dang.data, m, chayThu, dangLai, yc?.chiNenTang]);

  // mở hộp: chọn sẵn nơi đã định (nếu nó đăng được), không thì để trống
  useEffect(() => {
    if (!yc || !tinh) return;
    const c: Record<string, string> = {};
    for (const g of tinh.nhom) if (g.dinh && g.dangNhap && !g.daDang && !g.dangChay && g.ds.some((x) => x.id === g.dinh)) c[g.nt] = g.dinh;
    setChon(c);
    setGo("");
    setAnhBiaGoc(false);
    setYtHienThi(hienThiYt(yc.m.publish));
    // chỉ đặt lại khi mở hộp cho một yêu cầu mới, không đặt lại mỗi lần /api/dang làm mới
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [yc, !!tinh]);

  if (!yc || !m) return null;
  const ids = Object.values(chon).filter(Boolean);
  const ytRieng = !!chon.youtube && ytHienThi === "rieng_tu";
  const chiRieng = ytRieng && ids.length === 1;                 // mọi nơi đang chọn đều Riêng tư
  const canGo = !chayThu && go.trim().toUpperCase() !== "ĐĂNG";

  const gui = async () => {
    if (!ids.length) return;
    setBan(true);
    try {
      const out = await post<{ viec?: unknown[] }>(`/api/library/${enc(m.id)}/dang`, { dich: ids, force: dangLai && !chayThu, chay_thu: chayThu, anh_bia_goc: anhBiaGoc, ...(chon.youtube ? { yt_hien_thi: ytHienThi } : {}) });
      const n = out?.viec?.length ?? 0;
      toast(
        n
          ? chayThu
            ? "Đã xếp hàng chạy thử, trình duyệt sẽ tự mở (kết quả ở trang Đăng)"
            : dangLai
              ? "Đã xếp hàng đăng lại, trình duyệt sẽ tự mở"
              : "Đã xếp hàng đăng, trình duyệt sẽ tự mở"
          : "Video này đã đăng lên nơi đó rồi",
        n ? "ok" : "info",
      );
      onClose();
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setBan(false);
    qc.invalidateQueries({ queryKey: ["kho"] });
    qc.invalidateQueries({ queryKey: ["kho-muc"] });
    qc.invalidateQueries({ queryKey: ["dang"] });
  };

  const tieuDe = chayThu ? "Chạy thử đăng bằng trình duyệt" : dangLai ? "Đăng lại (video đã đăng rồi)" : tinh?.lai ? "Đăng lại bằng trình duyệt" : "Đăng bằng trình duyệt";
  return (
    <Dialog
      open
      onClose={onClose}
      size="md"
      sticky
      title={tieuDe}
      sub={m.title}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Huỷ
          </Button>
          <Button variant={chayThu ? "primary" : "danger"} disabled={!ids.length || canGo} loading={ban} onClick={gui}>
            {chayThu ? `Chạy thử ${ids.length || ""} nơi` : dangLai ? "Đăng thêm một bài" : chiRieng ? "Đăng Riêng tư lên YouTube" : `Đăng công khai ${ids.length - (ytRieng ? 1 : 0) || ""} nơi${ytRieng ? " + YouTube Riêng tư" : ""}`}
          </Button>
        </>
      }
    >
      {dang.isPending ? (
        <SkeletonRows n={3} />
      ) : dang.isError ? (
        <ErrorBox error={dang.error} onRetry={() => dang.refetch()} />
      ) : (
        <div className="space-y-4 text-[13px]">
          <p className="text-muted">
            {chayThu
              ? "AutoReup mở trình duyệt, tải video lên và DỪNG trước nút đăng cuối, KHÔNG đăng. YouTube giữ một bản nháp, xoá được ở YouTube Studio."
              : chiRieng
                ? "AutoReup mở trình duyệt, tải video lên YouTube và đăng ở chế độ RIÊNG TƯ."
                : "AutoReup mở trình duyệt, tải video lên và đăng CÔNG KHAI ngay. Bài công khai khó thu hồi: chỉ chọn đúng nơi bạn muốn."}
          </p>
          {tinh?.nhom.length ? (
            tinh.nhom.map((g) => {
              const ten = TEN_NEN_TANG[g.nt] || g.nt;
              const chan = !g.dangNhap ? "chưa đăng nhập (vào trang Đăng để đăng nhập)" : g.daDang ? "đã có bài, nơi đã đăng không bị đăng lại" : g.dangChay ? "đang có việc đăng chạy, chờ xong rồi hãy đăng lại" : "";
              const dangChon = chon[g.nt] ?? "";
              const tenDinh = g.dinh ? tinh.dich.find((x) => x.id === g.dinh)?.ten : null;
              const linkCu = dangLai ? m.publish?.dang?.[g.nt]?.link || "" : "";
              return (
                <fieldset key={g.nt} className="rounded-lg border border-line p-3">
                  <legend className="px-1 text-[12.5px] font-semibold">{ten}</legend>
                  {chan ? (
                    <p className="text-[12.5px] text-subtle">Không đăng được: {chan}.</p>
                  ) : (
                    <div className="space-y-1.5">
                      <label className="flex items-center gap-2 text-muted">
                        <input type="radio" className="accent-[var(--btn)]" checked={!dangChon} onChange={() => setChon({ ...chon, [g.nt]: "" })} />
                        Không đăng lên {ten}
                      </label>
                      {g.ds.map((x) => (
                        <label key={x.id} className="flex items-center gap-2">
                          <input type="radio" className="accent-[var(--btn)]" checked={dangChon === x.id} onChange={() => setChon({ ...chon, [g.nt]: x.id })} />
                          <span className="min-w-0 truncate">{tenNoi(x)}</span>
                          {g.dinh === x.id && <span className="rounded bg-ok/15 px-1.5 text-[11px] text-ok">nơi đã định</span>}
                        </label>
                      ))}
                      {g.nt === "youtube" && dangChon && (
                        <div className="space-y-1.5 pt-1">
                          <div className="flex flex-wrap items-center gap-2 text-[12.5px] text-muted">
                            Chế độ hiển thị <ChonHienThiYt value={ytHienThi} onChange={setYtHienThi} />
                          </div>
                          {ytHienThi === "rieng_tu" && <GhiChuRiengTu />}
                        </div>
                      )}
                      {dangChon && g.dinh && dangChon !== g.dinh && (
                        <p className="flex gap-1.5 text-[12px] text-warn">
                          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
                          KHÔNG phải nơi đã định cho video này ({tenDinh ? `"${tenDinh}"` : "nơi đã định không còn ở trang Đăng"}): đăng nhầm kênh thì bài công khai khó thu hồi.
                        </p>
                      )}
                      {dangChon && !g.dinh && <p className="text-[12px] text-subtle">Video chưa có nơi đã định trên {ten}: kiểm tra kỹ kênh trước khi đăng.</p>}
                      {dangChon && linkCu && (
                        <p className="flex gap-1.5 text-[12px] text-warn">
                          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
                          Video ĐÃ đăng lên {ten} ({linkCu}). Đăng lại tạo THÊM một bài; bài cũ KHÔNG bị xoá (đăng nhầm kênh thì tự xoá bài cũ trên {ten}).
                        </p>
                      )}
                    </div>
                  )}
                </fieldset>
              );
            })
          ) : (
            <p className="text-subtle">Chưa có nơi đăng nào{yc.chiNenTang ? ` trên ${TEN_NEN_TANG[yc.chiNenTang]}` : ""}: thêm và đăng nhập ở trang Đăng.</p>
          )}
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-0.5 accent-[var(--btn)]" checked={anhBiaGoc} onChange={(e) => setAnhBiaGoc(e.target.checked)} />
            <span>
              Dùng nguyên ảnh bìa gốc của video
              <span className="block text-[12px] text-subtle">Đặt đúng ảnh bìa của video nguồn (không qua AI), thay cho ảnh bìa AI của thành phẩm.</span>
            </span>
          </label>
          {tinh?.lai && (
            <p className="rounded-lg border border-warn/40 bg-warn/10 p-2.5 text-[12.5px] text-warn">
              Nếu lần trước báo lỗi SAU khi đã bấm Đăng thì video có thể đã lên: kiểm tra trên nền tảng trước. Lên rồi thì bấm "Đã lên rồi" ở mục Đăng lên nền tảng thay vì đăng lại.
            </p>
          )}
          {!chayThu && (
            <label className="block space-y-1.5">
              <span className="block text-[12px] text-muted">
                Gõ <b className="text-fg">ĐĂNG</b> để xác nhận {chiRieng ? "đăng lên YouTube" : "đăng công khai"}
              </span>
              <input className="o-nhap" value={go} onChange={(e) => setGo(e.target.value)} />
            </label>
          )}
        </div>
      )}
    </Dialog>
  );
}
