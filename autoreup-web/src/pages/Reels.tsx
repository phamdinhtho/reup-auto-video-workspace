// Reels: đăng tay các thành phẩm ĐÃ CHỌN lên TikTok / Facebook / YouTube (POST /api/tang/studio/dang: xếp hàng, đăng đủ mọi nơi thì tự Hoàn thành).
// Nơi đăng KHÔNG nhớ qua các lần mở trang; đăng thật luôn hỏi xác nhận và bắt gõ ĐĂNG. Chỉ thành phẩm đủ điều kiện (cổng Studio) mới chọn được.
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Film, Send } from "lucide-react";
import { useDang, useKetQua } from "@/api/queries";
import { canXuLy, TEN_NEN_TANG, TONE_DANG, trangThaiDang, viecDangChay } from "@/api/dang-trang-thai";
import type { HienThiYt, MucKho } from "@/api/types";
import { get, post } from "@/lib/api";
import { dongHo, so } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge, Button, Card, CardHeader, Empty, PageHeader, Seg, SkeletonRows, Switch } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { ChonHienThiYt, GhiChuRiengTu } from "@/features/HienThiYt";
import type { Tone } from "@/components/ui/tone";

const NT = ["tiktok", "facebook", "youtube"];
type Nhom = "cho" | "chua_du" | "dang" | "loi" | "xong";
const NHOM: { value: Nhom; label: string; tone: Tone }[] = [
  { value: "cho", label: "Chờ đăng", tone: "ok" },
  { value: "chua_du", label: "Chưa đủ điều kiện", tone: "warn" },
  { value: "dang", label: "Đang đăng", tone: "run" },
  { value: "loi", label: "Cần xử lý", tone: "err" },
  { value: "xong", label: "Đã đăng", tone: "idle" },
];

export function Reels() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const dang = useDang();
  const kq = useKetQua();
  const kho = useQuery({
    queryKey: ["kho-ca"],
    queryFn: async ({ signal }) => (await get<{ items: MucKho[] }>("/api/library", signal)).items.filter((i) => i.product && !i.missing && !i.excluded && !i.split),
    refetchInterval: () => ((dang.data?.viec ?? []).some(viecDangChay) ? 5_000 : 30_000),
  });
  const [loc, setLoc] = useState<Nhom>("cho");
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [dest, setDest] = useState<Record<string, string>>({});
  const [nhanAi, setNhanAi] = useState(false);
  const [anhBiaGoc, setAnhBiaGoc] = useState(false);
  const [ytHienThi, setYtHienThi] = useState<HienThiYt>("cong_khai");      // như nơi đăng: không nhớ qua lần mở trang
  const [thu, setThu] = useState(false);
  const [ban, setBan] = useState(false);
  const [ketQua, setKetQua] = useState<{ ok: boolean; text: string; loi: string[] } | null>(null);

  const cong = useMemo(() => {
    const m = new Map<string, { san_sang: boolean; ma: string }>();
    for (const r of kq.data ?? []) for (const t of r.thanh_pham) m.set(t.id, { san_sang: t.san_sang, ma: r.ma });
    return m;
  }, [kq.data]);
  const viec = dang.data?.viec ?? [];
  const dich = dang.data?.dich ?? [];
  const nhomCua = (i: MucKho): Nhom => {
    if (i.completed) return "xong";
    const st = trangThaiDang(i, viec, dich);
    if (st.some((s) => s.live)) return "dang";
    if (st.some((s) => canXuLy(s) || s.state === "stuck")) return "loi";
    return cong.get(i.id)?.san_sang ? "cho" : "chua_du";
  };
  const items = kho.data ?? [];
  const dem = Object.fromEntries(NHOM.map((n) => [n.value, 0])) as Record<Nhom, number>;
  for (const i of items) dem[nhomCua(i)]++;
  const ds = items
    .filter((i) => nhomCua(i) === loc)
    .sort((a, b) => String(b.added_at || "").localeCompare(String(a.added_at || "")))
    .slice(0, 150);
  const dichChon = NT.map((nt) => dest[nt]).filter(Boolean);
  const chonDuoc = (i: MucKho) => !i.completed && nhomCua(i) !== "chua_du";
  const tatCa = ds.filter(chonDuoc);
  const daChonHet = tatCa.length > 0 && tatCa.every((i) => chon.has(i.id));

  const dangBai = async () => {
    const ma = [...chon];
    if (!ma.length || !dichChon.length || ban) return;
    const noi = dichChon.map((id) => {
      const d = dich.find((x) => x.id === id);
      return { ten: `${d?.ten ?? id} (${TEN_NEN_TANG[d?.nen_tang ?? ""] ?? d?.nen_tang ?? ""})`, rieng: d?.nen_tang === "youtube" && ytHienThi === "rieng_tu" };
    });
    const congKhai = noi.filter((n) => !n.rieng).map((n) => n.ten);
    const rieng = noi.filter((n) => n.rieng).map((n) => n.ten);
    if (!thu) {
      const ok = await confirm({
        title: congKhai.length ? "Đăng công khai?" : "Đăng Riêng tư lên YouTube?",
        body: [
          `${ma.length > 1 ? `${ma.length} video` : "Video"} sẽ được đăng`,
          [congKhai.length ? `CÔNG KHAI lên: ${congKhai.join(", ")}` : "", rieng.length ? `RIÊNG TƯ (chỉ chủ kênh xem được) lên: ${rieng.join(", ")}` : ""].filter(Boolean).join("; "),
        ].join(" ") + (congKhai.length ? ". Đăng công khai khó thu hồi, hãy chắc chắn." : "."),
        confirm: "Đăng",
        danger: true,
        typeToConfirm: "ĐĂNG",
      });
      if (!ok) return;
    }
    setBan(true);
    try {
      const d = await post<{ xep: number; bo_qua: number; loi?: { ma: string; loi: string }[] }>("/api/tang/studio/dang", { ma_muc: ma, dich_ids: dichChon, nhan_ai: nhanAi, chay_thu: thu, anh_bia_goc: anhBiaGoc, yt_hien_thi: ytHienThi });
      setKetQua({
        ok: true,
        text: `${thu ? "Đã xếp hàng chạy thử" : "Đã xếp hàng đăng"} ${d.xep} video${d.bo_qua ? ` · bỏ qua ${d.bo_qua} (đã đăng đủ các nơi hoặc đang có việc)` : ""}`,
        loi: (d.loi ?? []).map((l) => `${items.find((i) => i.id === l.ma)?.title ?? l.ma}: ${l.loi}`),
      });
      setChon(new Set());
      toast(thu ? "Đã xếp hàng chạy thử" : "Đã xếp hàng đăng", "ok");
    } catch (e) {
      setKetQua({ ok: false, text: e instanceof Error ? e.message : String(e), loi: [] });
    } finally {
      setBan(false);
      for (const k of ["dang", "kho-ca", "ket-qua"]) qc.invalidateQueries({ queryKey: [k] });
    }
  };

  return (
    <>
      <PageHeader
        title="Reels · đăng tay"
        goiY="Chọn nơi đăng, chọn thành phẩm, bấm Đăng. Chỉ thành phẩm của video đã xử lý ĐỦ các bước mới chọn được. Đăng đủ mọi nơi thì video tự sang Hoàn thành."
      />
      <Card className="mb-5">
        <CardHeader title="① Nơi đăng" goiY="Mỗi nền tảng chọn một nơi; không nhớ qua lần mở trang để tránh đăng nhầm kênh." />
        <div className="grid grid-cols-1 gap-3 p-4 md:grid-cols-3">
          {NT.map((nt) => {
            const ds_ = dich.filter((d) => d.nen_tang === nt);
            const logged = !!dang.data?.nen_tang?.[nt]?.dang_nhap_luc;
            const id = ds_.some((d) => d.id === dest[nt]) ? dest[nt] : "";
            return (
              <div key={nt} className={cn("rounded-lg border p-3", id ? "border-accent/50 bg-accent-soft/40" : "border-line bg-surface-2/50")}>
                <div className="mb-2 flex items-center gap-2">
                  <b className="text-[13.5px]">{TEN_NEN_TANG[nt]}</b>
                  <Badge tone={logged ? "ok" : "warn"} className="ml-auto">
                    {logged ? "Đã đăng nhập" : "Chưa đăng nhập"}
                  </Badge>
                </div>
                <div className="flex items-center gap-2">
                  {id && <img src={`/api/dang/anh/${encodeURIComponent(id)}`} alt="" className="size-8 rounded-full border border-line object-cover" onError={(e) => (e.currentTarget.style.visibility = "hidden")} />}
                  <select className="o-nhap" disabled={!logged || !ds_.length} value={id} onChange={(e) => setDest((o) => ({ ...o, [nt]: e.target.value }))} aria-label={`Nơi đăng ${TEN_NEN_TANG[nt]}`}>
                    <option value="">Không đăng lên {TEN_NEN_TANG[nt]}</option>
                    {ds_.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.ten}
                      </option>
                    ))}
                  </select>
                </div>
                {nt === "youtube" && id && (
                  <div className="mt-2 space-y-1.5">
                    <div className="flex items-center justify-between gap-2 text-[12px] text-muted">
                      Chế độ hiển thị <ChonHienThiYt value={ytHienThi} onChange={setYtHienThi} />
                    </div>
                    {ytHienThi === "rieng_tu" && <GhiChuRiengTu />}
                  </div>
                )}
                {(!logged || !ds_.length) && (
                  <Link to="/dang" className="mt-1.5 inline-block text-[11.5px] text-accent hover:underline">
                    {!logged ? "Chưa đăng nhập" : "Chưa lưu nơi đăng"}: mở trang Đăng
                  </Link>
                )}
              </div>
            );
          })}
        </div>
      </Card>

      <Card>
        <CardHeader
          title="② Chọn thành phẩm"
          actions={
            <Seg
              value={loc}
              onChange={(v) => {
                setLoc(v);
                setChon(new Set());
              }}
              items={NHOM.map((n) => ({ ...n, count: dem[n.value] }))}
            />
          }
        />
        <div className="flex items-center gap-3 border-b border-line px-4 py-2">
          <label className="flex items-center gap-2 text-[12.5px] text-muted">
            <input
              type="checkbox"
              className="accent-[var(--btn)]"
              disabled={!tatCa.length || loc === "xong"}
              checked={daChonHet}
              onChange={(e) => setChon(e.target.checked ? new Set([...chon, ...tatCa.map((i) => i.id)]) : new Set([...chon].filter((x) => !tatCa.some((i) => i.id === x))))}
            />
            Chọn tất cả ({tatCa.length})
          </label>
          <span className="text-[12px] text-subtle">Đã chọn {chon.size}</span>
        </div>
        {kho.isPending ? (
          <SkeletonRows n={6} />
        ) : !ds.length ? (
          <Empty icon={<Film className="size-8" />} title={{ cho: "Chưa có thành phẩm nào chờ đăng", chua_du: "Không có thành phẩm nào thiếu bước", dang: "Không có video nào đang đăng", loi: "Không có thành phẩm nào cần xử lý", xong: "Chưa có video nào đăng xong" }[loc]} />
        ) : (
          <ul className="divide-y divide-line">
            {ds.map((i) => {
              const st = trangThaiDang(i, viec, dich);
              const chuaDu = nhomCua(i) === "chua_du";
              return (
                <li key={i.id} className={cn("grid grid-cols-[28px_96px_minmax(0,1fr)_auto] items-center gap-3 px-4 py-2.5", chon.has(i.id) && "bg-accent-soft/30")}>
                  <input
                    type="checkbox"
                    className="accent-[var(--btn)]"
                    aria-label={`Chọn ${i.title}`}
                    disabled={!chonDuoc(i)}
                    checked={chon.has(i.id)}
                    onChange={(e) => {
                      const s = new Set(chon);
                      if (e.target.checked) s.add(i.id);
                      else s.delete(i.id);
                      setChon(s);
                    }}
                  />
                  <div className="aspect-video overflow-hidden rounded-md bg-[#0a0a0b]">
                    <img src={`/api/library/${encodeURIComponent(i.id)}/thumb`} alt="" loading="lazy" className="size-full object-contain" onError={(e) => (e.currentTarget.style.visibility = "hidden")} />
                  </div>
                  <div className="min-w-0">
                    <div className="truncate text-[13px] font-medium" title={i.title}>
                      {i.title || "(Không có tiêu đề)"}
                    </div>
                    <div className="text-[11.5px] text-subtle">{[i.product, dongHo(i.duration)].filter(Boolean).join(" · ")}</div>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {st.map((s) => (
                        <Badge key={s.nt} tone={TONE_DANG[s.state]} dot pulse={s.live} title={`${s.kenh ? `${s.kenh}: ` : ""}${s.detail}`}>
                          {s.state === "done" ? `${s.ten} · đã đăng${s.riengTu ? " (Riêng tư)" : ""}` : s.chip}
                        </Badge>
                      ))}
                      {!st.length && <span className="text-[11.5px] text-subtle">Chưa đăng</span>}
                      {chuaDu && (
                        <Link to={`/ket-qua?id=${encodeURIComponent(cong.get(i.id)?.ma ?? i.id)}`} className="text-[11.5px] text-warn hover:underline">
                          Chưa đủ các bước xử lý: kiểm tra
                        </Link>
                      )}
                    </div>
                  </div>
                  <Link to={`/kho?mo=${encodeURIComponent(i.id)}`} className="inline-flex h-7 items-center gap-1 rounded-md border border-line px-2 text-[12px] text-muted hover:text-fg" title="Mở ở Kho: đăng lại, ghi nhận đã lên, xem chi tiết">
                    <Archive className="size-3" /> Kho
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
        <div className="sticky bottom-0 flex flex-wrap items-center gap-4 border-t border-line bg-surface px-4 py-3">
          <label className="flex items-center gap-2 text-[12.5px] text-muted">
            <Switch checked={nhanAi} onChange={setNhanAi} label="Gắn nhãn nội dung do AI tạo" size="sm" /> Gắn nhãn «nội dung do AI tạo»
          </label>
          <label className="flex items-center gap-2 text-[12.5px] text-muted" title="Đặt đúng ảnh bìa của video nguồn (không qua AI), thay cho ảnh bìa AI của thành phẩm">
            <Switch checked={anhBiaGoc} onChange={setAnhBiaGoc} label="Dùng nguyên ảnh bìa gốc" size="sm" /> Dùng nguyên ảnh bìa gốc
          </label>
          <label className="flex items-center gap-2 text-[12.5px] text-muted">
            <Switch checked={thu} onChange={setThu} label="Chạy thử" size="sm" /> Chạy thử (tới nút Đăng rồi dừng)
          </label>
          <span className="ml-auto text-[12px] text-subtle">{!chon.size ? "Chọn ít nhất một video." : !dichChon.length ? "Chọn ít nhất một nơi đăng ở bước ①." : ""}</span>
          <Button variant={thu ? "secondary" : "primary"} size="md" icon={<Send className="size-3.5" />} loading={ban} disabled={!chon.size || !dichChon.length} onClick={dangBai}>
            {chon.size && dichChon.length ? `${thu ? "Chạy thử" : "Đăng"} ${chon.size} video lên ${dichChon.length} nơi` : thu ? "Chạy thử" : "Đăng"}
          </Button>
        </div>
        {ketQua && (
          <div className={cn("border-t border-line px-4 py-3 text-[12.5px]", ketQua.ok ? "text-fg" : "text-err")}>
            <b>{ketQua.text}</b>
            {ketQua.loi.map((l, i) => (
              <p key={i} className="text-err">
                {l}
              </p>
            ))}
          </div>
        )}
      </Card>
      <p className="mt-3 text-[11.5px] text-subtle">Đang hiện tối đa 150 video mỗi nhóm · tổng {so(items.length)} thành phẩm.</p>
    </>
  );
}
