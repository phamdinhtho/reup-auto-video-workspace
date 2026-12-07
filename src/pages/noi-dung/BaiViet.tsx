// Tab Bài viết của trang Nội dung: danh sách bài theo ngày của một Page, lập kế hoạch, viết / tạo ảnh hàng loạt,
// hộp thoại một bài (sửa chữ, ảnh, phiên bản, trạng thái, đăng Facebook có nhiều lớp chặn).
import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, CheckCircle2, ExternalLink, Image as ImageIcon, PenLine, RotateCcw, Search, Send, Trash2 } from "lucide-react";
import { del, enc, get, post, put } from "@/lib/api";
import { gio, ngayGio } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge, Button, Card, Empty, ErrorBox, Field, Seg, SkeletonRows, Tag } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { ND, TT_ANH, TT_BAI, TT_DANG, type Bai, type Trang } from "./chung";

function useLamNd() {
  const qc = useQueryClient();
  const toast = useToast();
  return async <T,>(fn: () => Promise<T>, ok?: string): Promise<T | undefined> => {
    try {
      const r = await fn();
      if (ok) toast(ok, "ok");
      return r;
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
      return undefined;
    } finally {
      for (const k of ["nd-bai", "nd-trang", "nd-tong-quan", "nd-bai-1"]) qc.invalidateQueries({ queryKey: [k] });
    }
  };
}

function ChiTietBai({ id, onClose }: { id: string | null; onClose: () => void }) {
  const lam = useLamNd();
  const confirm = useConfirm();
  const q = useQuery({
    queryKey: ["nd-bai-1", id],
    enabled: !!id,
    queryFn: ({ signal }) => get<Bai>(ND(`/bai/${enc(id!)}`), signal),
    refetchInterval: (s) => (["dang_viet"].includes(s.state.data?.trang_thai ?? "") || s.state.data?.anh_trang_thai === "dang_tao" || s.state.data?.dang_trang_thai === "dang" ? 3_000 : false),
  });
  const b = q.data;
  const [sua, setSua] = useState<{ tieu_de: string; noi_dung: string; hashtags: string; phu_de: string; canh_anh: string } | null>(null);
  const [anhXem, setAnhXem] = useState<number | null>(null);
  useEffect(() => {
    if (b) {
      setSua({ tieu_de: b.tieu_de || "", noi_dung: b.noi_dung || "", hashtags: b.hashtags || "", phu_de: b.phu_de || "", canh_anh: b.canh_anh || "" });
      setAnhXem(b.anh_id ?? b.anh?.[0]?.id ?? null);
    }
  }, [b?.id, b?.viet_luc]); // eslint-disable-line react-hooks/exhaustive-deps
  const doi = !!b && !!sua && (sua.tieu_de !== (b.tieu_de || "") || sua.noi_dung !== (b.noi_dung || "") || sua.hashtags !== (b.hashtags || "") || sua.phu_de !== (b.phu_de || "") || sua.canh_anh !== (b.canh_anh || ""));
  const hai = b?.kieu_bai === "ngan_hai";
  const tt = b ? TT_BAI[b.trang_thai] ?? { nhan: b.trang_thai, tone: "idle" as const } : null;
  const dg = b?.dang_trang_thai ? TT_DANG[b.dang_trang_thai] : null;

  return (
    <Dialog open={!!id} onClose={onClose} side size="xl" sticky={doi} title={b ? `${b.ma} · ${b.tieu_de || b.tieu_de_du_kien || b.chu_de}` : "Bài viết"} sub={b ? `${b.ten_trang} · dự kiến ${ngayGio(b.gio_du_kien)}${b.ai_viet ? ` · viết bởi ${b.ai_viet}` : ""}` : ""}>
      {q.isPending || !b || !sua ? (
        <SkeletonRows n={6} className="p-0" />
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-1.5">
              {tt && <Badge tone={tt.tone} dot pulse={b.trang_thai === "dang_viet"}>{tt.nhan}</Badge>}
              <Badge tone={TT_ANH[b.anh_trang_thai]?.tone ?? "idle"}>{TT_ANH[b.anh_trang_thai]?.nhan ?? b.anh_trang_thai}</Badge>
              {dg && <Badge tone={dg.tone}>{dg.nhan}</Badge>}
              {b.chat_url && (
                <a href={b.chat_url} target="_blank" rel="noreferrer" className="text-[12px] text-muted hover:text-accent">
                  Cuộc trò chuyện <ExternalLink className="inline size-3" />
                </a>
              )}
            </div>
            {b.loi && <ErrorBox error={b.loi} />}
            <div className="rounded-lg border border-line bg-surface-2/50 p-3 text-[12.5px]">
              <div className="nhan-nho mb-1">Kế hoạch</div>
              <div className="font-medium">{b.chu_de}</div>
              {b.goc_trien_khai && <p className="mt-1 text-muted">{b.goc_trien_khai}</p>}
              <div className="mt-1.5 flex flex-wrap gap-1">
                {b.dang_bai && <Tag>{b.dang_bai}</Tag>}
                {b.muc_tieu && <Tag title={b.muc_tieu}>Mục tiêu: {b.muc_tieu.slice(0, 60)}</Tag>}
              </div>
            </div>
            <Field label="Tiêu đề">
              <input className="o-nhap" value={sua.tieu_de} maxLength={300} onChange={(e) => setSua({ ...sua, tieu_de: e.target.value })} />
            </Field>
            <Field label="Nội dung">
              <textarea className="o-nhap h-[300px] py-2 leading-6" value={sua.noi_dung} maxLength={20000} onChange={(e) => setSua({ ...sua, noi_dung: e.target.value })} />
            </Field>
            <Field label="Hashtag">
              <input className="o-nhap" value={sua.hashtags} maxLength={300} onChange={(e) => setSua({ ...sua, hashtags: e.target.value })} />
            </Field>
            {hai && (
              <>
                <Field label="Phụ đề trên ảnh (≤ 140 ký tự)">
                  <input className="o-nhap" value={sua.phu_de} maxLength={200} onChange={(e) => setSua({ ...sua, phu_de: e.target.value })} />
                </Field>
                <Field label="Cảnh để vẽ ảnh">
                  <textarea className="o-nhap h-20 py-2" value={sua.canh_anh} maxLength={800} onChange={(e) => setSua({ ...sua, canh_anh: e.target.value })} />
                </Field>
              </>
            )}
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" disabled={!doi} onClick={() => lam(() => put(ND(`/bai/${enc(b.id)}`), sua), "Đã lưu bài")}>
                Lưu chữ
              </Button>
              <Button
                icon={<PenLine className="size-3.5" />}
                disabled={b.trang_thai === "dang_viet"}
                onClick={async () => {
                  if (b.noi_dung && !(await confirm({ title: "Viết lại bài bằng AI?", body: "Bản hiện tại được giữ trong Phiên bản (khôi phục được). Bài đã duyệt sẽ về trạng thái Đã viết.", confirm: "Viết lại" }))) return;
                  lam(() => post(ND(`/bai/${enc(b.id)}/viet`)), "Đã xếp việc viết bài");
                }}
              >
                {b.noi_dung ? "Viết lại bằng AI" : "Viết bằng AI"}
              </Button>
              {b.trang_thai === "da_viet" && (
                <Button icon={<CheckCircle2 className="size-3.5" />} onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/trang-thai`), { trang_thai: "da_duyet" }), "Đã duyệt bài")}>
                  Duyệt
                </Button>
              )}
              {b.trang_thai === "da_duyet" && <Button onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/trang-thai`), { trang_thai: "da_viet" }), "Đã bỏ duyệt")}>Bỏ duyệt</Button>}
              {b.trang_thai !== "da_dang" && b.trang_thai !== "bo_qua" && <Button variant="ghost" onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/trang-thai`), { trang_thai: "bo_qua" }), "Đã bỏ qua bài")}>Bỏ qua</Button>}
              {b.trang_thai !== "da_dang" && b.noi_dung && <Button variant="ghost" onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/trang-thai`), { trang_thai: "da_dang" }), "Đã đánh dấu đã đăng (tay)")}>Đánh dấu đã đăng</Button>}
            </div>
            {(b.phien_ban?.length ?? 0) > 1 && (
              <details className="rounded-lg border border-line px-3 py-2">
                <summary className="cursor-pointer text-[12.5px] text-muted">{b.phien_ban!.length} phiên bản</summary>
                <ul className="mt-2 space-y-1.5">
                  {b.phien_ban!.map((v) => (
                    <li key={v.id} className="flex items-center gap-2 text-[12px]">
                      <Tag>#{v.so}</Tag>
                      <span className="min-w-0 flex-1 truncate">{v.tieu_de}</span>
                      <span className="text-subtle">{ngayGio(v.tao_luc)}</span>
                      <Button size="xs" variant="ghost" icon={<RotateCcw className="size-3" />} onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/khoi-phuc/${v.so}`)), `Đã khôi phục phiên bản ${v.so}`)}>
                        Khôi phục
                      </Button>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>

          <div className="space-y-4">
            <Card className="overflow-hidden">
              <div className="aspect-square bg-black">
                {anhXem ? <img src={ND(`/anh/${anhXem}`)} alt="" className="size-full object-contain" /> : <div className="flex size-full items-center justify-center text-subtle"><ImageIcon className="size-8" /></div>}
              </div>
              {(b.anh?.length ?? 0) > 0 && (
                <div className="flex flex-wrap gap-1.5 p-2.5">
                  {b.anh!.map((a) => (
                    <button key={a.id} type="button" onClick={() => setAnhXem(a.id)} className={cn("relative size-14 overflow-hidden rounded-md border-2", anhXem === a.id ? "border-accent" : "border-transparent")}>
                      <img src={ND(`/anh/${a.id}`)} alt="" className="size-full object-cover" />
                      {a.chon ? <span className="absolute right-0.5 bottom-0.5 rounded bg-ok px-1 text-[9px] font-semibold text-white">chính</span> : null}
                    </button>
                  ))}
                </div>
              )}
              <div className="flex flex-wrap gap-1.5 border-t border-line p-2.5">
                <Button size="xs" icon={<ImageIcon className="size-3" />} disabled={b.anh_trang_thai === "dang_tao"} onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/anh`)), "Đã xếp việc tạo ảnh")}>
                  {b.anh?.length ? "Tạo ảnh khác" : "Tạo ảnh"}
                </Button>
                {anhXem && anhXem !== b.anh_id && <Button size="xs" onClick={() => lam(() => put(ND(`/bai/${enc(b.id)}/anh-chinh`), { anh_id: anhXem }), "Đã chọn ảnh chính")}>Dùng ảnh này</Button>}
                {hai && b.trang_phu_de_do === "autoreup" && <Button size="xs" onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/phu-de`)), "Đã vẽ lại phụ đề")}>Vẽ lại phụ đề</Button>}
                {anhXem && (
                  <Button size="xs" variant="ghost" className="hover:text-err" icon={<Trash2 className="size-3" />} onClick={async () => (await confirm({ title: "Xoá ảnh này?", confirm: "Xoá", danger: true })) && lam(() => del(ND(`/bai/${enc(b.id)}/anh/${anhXem}`)), "Đã xoá ảnh")}>
                    Xoá ảnh
                  </Button>
                )}
                <Button size="xs" variant="ghost" onClick={() => lam(() => put(ND(`/bai/${enc(b.id)}/bo-qua-anh`), { bo: b.anh_trang_thai !== "bo_qua" }))}>
                  {b.anh_trang_thai === "bo_qua" ? "Cần ảnh" : "Không cần ảnh"}
                </Button>
              </div>
              {b.anh_loi && <p className="px-3 pb-2.5 text-[12px] text-err">{b.anh_loi}</p>}
            </Card>

            <Card className="p-3.5">
              <div className="mb-2 flex items-center gap-2">
                <Send className="size-4 text-muted" />
                <b className="text-[13px]">Đăng lên Facebook</b>
                {dg && <Badge tone={dg.tone}>{dg.nhan}</Badge>}
              </div>
              {!b.dich_dang_id ? (
                <p className="text-[12px] text-muted">Page này chưa liên kết Nơi đăng Facebook (tab Page → Nhập Page Facebook).</p>
              ) : (
                <div className="space-y-2 text-[12px]">
                  {b.dang_buoc && <p className="text-muted">{b.dang_buoc}</p>}
                  {b.dang_loi && <p className="text-err">{b.dang_loi}</p>}
                  {b.dang_trang_thai === "da_bam" ? (
                    <div className="space-y-1.5">
                      <p className="text-warn">AutoReup đã bấm Đăng nhưng chưa chắc bài đã lên. Kiểm tra trên Facebook rồi xác nhận:</p>
                      <div className="flex gap-1.5">
                        <Button size="xs" onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/dang/xac-nhan`), { da_len: true }), "Đã ghi nhận bài đã lên")}>Bài đã lên</Button>
                        <Button size="xs" variant="ghost" onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/dang/xac-nhan`), { da_len: false }), "Đã ghi nhận chưa lên")}>Chưa lên, cho đăng lại</Button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      <Button size="xs" disabled={!b.noi_dung || b.dang_trang_thai === "dang"} onClick={() => lam(() => post(ND(`/bai/${enc(b.id)}/dang`), { chay_thu: true }), "Đã xếp chạy thử (dừng trước nút Đăng)")}>
                        Chạy thử đăng
                      </Button>
                      <Button
                        size="xs"
                        variant="danger"
                        disabled={b.trang_thai !== "da_duyet" || b.dang_trang_thai === "dang"}
                        title={b.trang_thai !== "da_duyet" ? "Chỉ đăng thật bài đã duyệt" : ""}
                        onClick={async () => {
                          if (!(await confirm({ title: "Đăng CÔNG KHAI lên Facebook?", body: `Bài «${b.tieu_de}» sẽ lên Page ${b.ten_trang}. Đăng công khai khó thu hồi.`, confirm: "Đăng", danger: true, typeToConfirm: "ĐĂNG" }))) return;
                          lam(() => post(ND(`/bai/${enc(b.id)}/dang`), { chay_thu: false }), "Đã xếp đăng bài");
                        }}
                      >
                        Đăng lên Facebook
                      </Button>
                    </div>
                  )}
                  {b.chay_thu_luc && (
                    <a href={ND(`/bai/${enc(b.id)}/chay-thu.png?t=${encodeURIComponent(b.chay_thu_luc)}`)} target="_blank" rel="noreferrer" className="text-accent hover:underline">
                      Xem ảnh chụp lần chạy thử ({ngayGio(b.chay_thu_luc)})
                    </a>
                  )}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </Dialog>
  );
}

export function BaiViet({ trang, trangId, setTrangId }: { trang: Trang[]; trangId: string; setTrangId: (id: string) => void }) {
  const lam = useLamNd();
  const confirm = useConfirm();
  const [loc, setLoc] = useState("tat_ca");
  const [tim, setTim] = useState("");
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [mo, setMo] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["nd-bai", trangId],
    enabled: !!trangId,
    queryFn: ({ signal }) => get<{ tong: number; bai: Bai[] }>(ND(`/bai?${new URLSearchParams({ trang_id: trangId, gioi_han: "500" })}`), signal),
    refetchInterval: (s) => ((s.state.data?.bai ?? []).some((b) => b.trang_thai === "dang_viet" || b.anh_trang_thai === "dang_tao" || b.dang_trang_thai === "dang") ? 3_000 : 20_000),
  });
  const p = trang.find((t) => t.id === trangId);
  const ds = q.data?.bai ?? [];
  const dem = (k: string) => ds.filter((b) => b.trang_thai === k).length;
  const loc_ = useMemo(
    () => ds.filter((b) => (loc === "tat_ca" || b.trang_thai === loc) && (!tim || `${b.ma} ${b.chu_de} ${b.tieu_de}`.toLowerCase().includes(tim.toLowerCase()))),
    [ds, loc, tim],
  );
  const theoNgay = useMemo(() => {
    const m = new Map<string, Bai[]>();
    for (const b of loc_) {
      const k = b.gio_du_kien?.slice(0, 10) || `Ngày ${b.ngay}`;
      m.set(k, [...(m.get(k) ?? []), b]);
    }
    return [...m.entries()];
  }, [loc_]);

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <select className="o-nhap-nho max-w-[260px]" value={trangId} onChange={(e) => setTrangId(e.target.value)} aria-label="Page">
          {trang.map((t) => (
            <option key={t.id} value={t.id}>
              {t.ten} ({t.tong} bài)
            </option>
          ))}
        </select>
        <Seg
          value={loc}
          onChange={setLoc}
          items={[{ value: "tat_ca", label: "Tất cả", count: ds.length }, ...Object.entries(TT_BAI).map(([k, v]) => ({ value: k, label: v.nhan, count: dem(k), tone: v.tone }))].filter((x) => x.value === "tat_ca" || x.count)}
        />
        <label className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" />
          <input className="o-nhap-nho w-56 pl-8" placeholder="Tìm chủ đề, mã bài..." value={tim} onChange={(e) => setTim(e.target.value)} />
        </label>
        <Button
          size="sm"
          variant="primary"
          className="ml-auto"
          icon={<CalendarPlus className="size-3.5" />}
          disabled={!p || !p.chu_de}
          onClick={async () => {
            if (!p) return;
            if (!(await confirm({ title: `Lập kế hoạch mới cho «${p.ten}»?`, body: `${p.so_ngay} ngày × ${p.so_bai_ngay} bài, bắt đầu ngay sau kế hoạch cuối${p.ngay_cuoi_ke_hoach ? ` (${p.ngay_cuoi_ke_hoach})` : ""}. AI (Claude, dự phòng ChatGPT) viết danh sách chủ đề.`, confirm: "Lập kế hoạch" }))) return;
            lam(() => post(ND(`/trang/${enc(p.id)}/ke-hoach`), {}), "Đã xếp việc lập kế hoạch");
          }}
        >
          Lập kế hoạch
        </Button>
      </div>
      {chon.size > 0 && (
        <div className="sticky top-[60px] z-10 mb-3 flex items-center gap-2 rounded-lg border border-accent/40 bg-surface px-3 py-2">
          <span className="text-[12.5px]">Đã chọn {chon.size} bài</span>
          <Button size="xs" icon={<PenLine className="size-3" />} onClick={() => lam(() => post(ND("/bai/viet-nhieu"), { ids: [...chon] }), "Đã xếp việc viết các bài đã chọn").then(() => setChon(new Set()))}>
            Viết bằng AI
          </Button>
          <Button size="xs" icon={<ImageIcon className="size-3" />} onClick={() => lam(() => post(ND("/bai/anh-nhieu"), { ids: [...chon] }), "Đã xếp việc tạo ảnh").then(() => setChon(new Set()))}>
            Tạo ảnh
          </Button>
          <Button size="xs" variant="ghost" className="ml-auto" onClick={() => setChon(new Set())}>
            Bỏ chọn
          </Button>
        </div>
      )}
      {q.isPending ? (
        <Card>
          <SkeletonRows n={8} />
        </Card>
      ) : q.isError ? (
        <ErrorBox error={q.error} onRetry={() => q.refetch()} />
      ) : !ds.length ? (
        <Card>
          <Empty icon={<CalendarPlus className="size-8" />} title="Page này chưa có bài nào">
            Bấm «Lập kế hoạch» để AI lên danh sách chủ đề cho {p?.so_ngay ?? 3} ngày tới.
          </Empty>
        </Card>
      ) : (
        <div className="space-y-4">
          {theoNgay.map(([ngay, bs]) => (
            <Card key={ngay}>
              <div className="flex items-center gap-2 border-b border-line px-4 py-2">
                <input
                  type="checkbox"
                  className="accent-[var(--btn)]"
                  checked={bs.every((b) => chon.has(b.id))}
                  onChange={(e) => {
                    const s = new Set(chon);
                    for (const b of bs) if (e.target.checked) s.add(b.id);
                    else s.delete(b.id);
                    setChon(s);
                  }}
                  aria-label={`Chọn cả ngày ${ngay}`}
                />
                <b className="text-[13px]">{ngay}</b>
                <span className="text-[12px] text-subtle">{bs.length} bài</span>
              </div>
              <ul className="divide-y divide-line">
                {bs.map((b) => {
                  const tt = TT_BAI[b.trang_thai] ?? { nhan: b.trang_thai, tone: "idle" as const };
                  const dg = b.dang_trang_thai ? TT_DANG[b.dang_trang_thai] : null;
                  return (
                    <li key={b.id} className={cn(
                        // màn hẹp: huy hiệu xuống hàng dưới tiêu đề (ô chọn, mã, ảnh chiếm cả hai hàng), không thì tiêu đề bị ép mất hẳn
                        "grid grid-cols-[20px_52px_44px_minmax(0,1fr)] items-center gap-x-2.5 gap-y-1 px-3 py-2.5 hover:bg-surface-2 md:grid-cols-[24px_64px_56px_minmax(0,1fr)_auto] md:gap-3 md:px-4", chon.has(b.id) && "bg-accent-soft/30")}>
                      <input
                        type="checkbox"
                        className="accent-[var(--btn)] max-md:row-span-2"
                        checked={chon.has(b.id)}
                        onChange={(e) => {
                          const s = new Set(chon);
                          if (e.target.checked) s.add(b.id);
                          else s.delete(b.id);
                          setChon(s);
                        }}
                        aria-label={`Chọn ${b.ma}`}
                      />
                      <div className="text-[12px] max-md:row-span-2">
                        <div className="so font-semibold">{b.ma}</div>
                        <div className="so text-subtle">{gio(b.gio_du_kien)}</div>
                      </div>
                      <div className="size-11 overflow-hidden rounded-md bg-surface-3 max-md:row-span-2 md:size-12">{b.anh_id ? <img src={ND(`/anh/${b.anh_id}`)} alt="" loading="lazy" className="size-full object-cover" /> : null}</div>
                      <button type="button" className="min-w-0 text-left" onClick={() => setMo(b.id)}>
                        <div className="truncate text-[13px] font-medium hover:text-accent-fg">{b.tieu_de || b.tieu_de_du_kien || b.chu_de}</div>
                        <div className="truncate text-[11.5px] text-subtle">{b.chu_de}</div>
                      </button>
                      <div className="flex flex-wrap justify-end gap-1 max-md:col-start-4 max-md:justify-start">
                        <Badge tone={tt.tone} dot pulse={b.trang_thai === "dang_viet"}>{tt.nhan}</Badge>
                        {b.anh_trang_thai !== "xong" && b.anh_trang_thai !== "chua" && <Badge tone={TT_ANH[b.anh_trang_thai]?.tone ?? "idle"}>{TT_ANH[b.anh_trang_thai]?.nhan}</Badge>}
                        {dg && <Badge tone={dg.tone}>{dg.nhan}</Badge>}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </Card>
          ))}
        </div>
      )}
      <ChiTietBai id={mo} onClose={() => setMo(null)} />
    </>
  );
}
