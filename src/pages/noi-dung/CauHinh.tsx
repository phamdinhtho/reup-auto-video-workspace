// Các tab cấu hình của trang Nội dung: Page, Prompt, Kết nối & lịch, Nhật ký.
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Import, Pencil, Plus, RotateCcw, Sparkles, Trash2, X } from "lucide-react";
import { del, enc, get, post, put } from "@/lib/api";
import { ngayGio } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge, Button, Card, CardHeader, Dot, Empty, Field, SkeletonRows, Switch, Tag } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { TheAiWeb } from "@/pages/QuanLyAi";
import { LOAI_VIEC, ND, TT_BAI, useTongQuanNd, type LanChayNd, type Trang } from "./chung";

function useLam() {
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
      for (const k of ["nd-trang", "nd-tong-quan", "nd-bai", "nd-prompt", "nd-lan-chay"]) qc.invalidateQueries({ queryKey: [k] });
    }
  };
}

// ---------------------------------------------------------------- Page
type FormTrang = Pick<Trang, "ten" | "chu_de" | "doi_tuong" | "giong_van" | "nen_tang" | "so_ngay" | "so_bai_ngay" | "khung_gio" | "gio_lap_ke_hoach" | "viet_truoc_phut" | "ghi_chu" | "kieu_bai" | "nhan_vat" | "phu_de_do" | "phong_cach">;
const TRONG: FormTrang = { ten: "", chu_de: "", doi_tuong: "", giong_van: "", nen_tang: "facebook", so_ngay: 3, so_bai_ngay: 6, khung_gio: "", gio_lap_ke_hoach: "05:00", viet_truoc_phut: 90, ghi_chu: "", kieu_bai: "dai", nhan_vat: "", phu_de_do: "ai", phong_cach: "" };

function HopTrang({ p, open, onClose }: { p: Trang | null; open: boolean; onClose: () => void }) {
  const lam = useLam();
  const [f, setF] = useState<FormTrang>(TRONG);
  useEffect(() => {
    if (open) setF(p ? { ...TRONG, ...Object.fromEntries(Object.keys(TRONG).map((k) => [k, (p as unknown as Record<string, unknown>)[k] ?? (TRONG as unknown as Record<string, unknown>)[k]])) } as FormTrang : TRONG);
  }, [open, p]);
  const d = (k: keyof FormTrang) => (e: { target: { value: string } }) => setF({ ...f, [k]: typeof TRONG[k] === "number" ? Number(e.target.value) : e.target.value });
  return (
    <Dialog
      open={open}
      onClose={onClose}
      sticky
      size="lg"
      title={p ? `Sửa Page: ${p.ten}` : "Thêm Page"}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Huỷ
          </Button>
          <Button
            variant="primary"
            disabled={!f.ten.trim() || !f.chu_de.trim()}
            onClick={async () => {
              const r = await lam(() => (p ? put(ND(`/trang/${enc(p.id)}`), f) : post(ND("/trang"), f)), p ? "Đã lưu Page" : "Đã thêm Page");
              if (r !== undefined) onClose();
            }}
          >
            Lưu
          </Button>
        </>
      }
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label="Tên Page">
          <input className="o-nhap" value={f.ten} maxLength={80} onChange={d("ten")} />
        </Field>
        <Field label="Nền tảng">
          <select className="o-nhap" value={f.nen_tang} onChange={d("nen_tang")}>
            {["facebook", "youtube", "tiktok", "instagram", "threads", "khac"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </Field>
        <Field label="Chủ đề / lĩnh vực" className="col-span-full">
          <textarea className="o-nhap h-20 py-2" value={f.chu_de} maxLength={1000} onChange={d("chu_de")} />
        </Field>
        <Field label="Đối tượng độc giả">
          <input className="o-nhap" value={f.doi_tuong} maxLength={300} onChange={d("doi_tuong")} />
        </Field>
        <Field label="Giọng văn">
          <input className="o-nhap" value={f.giong_van} maxLength={300} onChange={d("giong_van")} />
        </Field>
        <Field label="Kiểu bài">
          <select className="o-nhap" value={f.kieu_bai} onChange={d("kieu_bai")}>
            <option value="dai">Bài đầy đủ</option>
            <option value="ngan_hai">Ngắn hài hước (ảnh có nhân vật + phụ đề)</option>
          </select>
        </Field>
        <Field label="Số ngày × số bài mỗi ngày">
          <div className="flex gap-2">
            <input type="number" min={1} max={7} className="o-nhap so" value={f.so_ngay} onChange={d("so_ngay")} />
            <input type="number" min={1} max={12} className="o-nhap so" value={f.so_bai_ngay} onChange={d("so_bai_ngay")} />
          </div>
        </Field>
        <Field label="Khung giờ đăng" hint="Ví dụ 07:00,12:00,19:00; trống = chia đều trong ngày">
          <input className="o-nhap so" value={f.khung_gio} onChange={d("khung_gio")} />
        </Field>
        <Field label="Giờ tự lập kế hoạch · viết trước (phút)">
          <div className="flex gap-2">
            <input type="time" className="o-nhap so" value={f.gio_lap_ke_hoach} onChange={d("gio_lap_ke_hoach")} />
            <input type="number" min={0} max={1440} className="o-nhap so" value={f.viet_truoc_phut} onChange={d("viet_truoc_phut")} />
          </div>
        </Field>
        {f.kieu_bai === "ngan_hai" && (
          <>
            <Field label="Nhân vật cố định" className="col-span-full" hint="Mô tả nhân vật gốc để các ảnh đồng nhất (không dùng nhân vật có bản quyền hay người thật)">
              <textarea className="o-nhap h-16 py-2" value={f.nhan_vat} maxLength={600} onChange={d("nhan_vat")} />
            </Field>
            <Field label="Phong cách hài riêng" className="col-span-full">
              <input className="o-nhap" value={f.phong_cach} maxLength={400} onChange={d("phong_cach")} />
            </Field>
            <Field label="Ai vẽ phụ đề trên ảnh">
              <select className="o-nhap" value={f.phu_de_do} onChange={d("phu_de_do")}>
                <option value="ai">AI vẽ luôn (có thể sai dấu)</option>
                <option value="autoreup">AutoReup vẽ (đủ dấu, sửa lại được)</option>
              </select>
            </Field>
          </>
        )}
        <Field label="Ghi chú / gợi ý cho AI" className="col-span-full">
          <textarea className="o-nhap h-16 py-2" value={f.ghi_chu} maxLength={1000} onChange={d("ghi_chu")} />
        </Field>
      </div>
    </Dialog>
  );
}

function HopNhapFacebook({ open, onClose }: { open: boolean; onClose: () => void }) {
  const lam = useLam();
  const q = useQuery({ queryKey: ["nd-nguon-fb"], enabled: open, queryFn: ({ signal }) => get<{ dang_nhap: boolean; chu_thich: string; muc: { id: string; ten: string; co_logo: boolean; trang_id: string }[] }>(ND("/nguon-facebook"), signal) });
  const [chon, setChon] = useState<Record<string, string>>({});
  const [deXuat, setDeXuat] = useState(true);
  useEffect(() => {
    if (q.data) setChon(Object.fromEntries(q.data.muc.filter((m) => !m.trang_id).map((m) => [m.id, ""])));
  }, [q.data]);
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Nhập Page Facebook từ Nơi đăng"
      sub="Chỉ lấy Page Facebook đã lưu ở Nơi đăng và chỉ khi Facebook đã đăng nhập. AI chỉ đề xuất chủ đề từ TÊN Page và gợi ý bạn ghi (không xem được trang thật)."
      footer={
        <>
          <label className="mr-auto flex items-center gap-2 text-[12.5px] text-muted">
            <Switch checked={deXuat} onChange={setDeXuat} label="Nhờ AI đề xuất chủ đề" size="sm" /> Nhờ AI đề xuất chủ đề
          </label>
          <Button variant="ghost" onClick={onClose}>
            Huỷ
          </Button>
          <Button
            variant="primary"
            disabled={!Object.keys(chon).length}
            onClick={async () => {
              const r = await lam(() => post(ND("/nhap-facebook"), { muc: Object.entries(chon).map(([id, goi_y]) => ({ id, goi_y })), de_xuat_ai: deXuat }), "Đã nhập Page");
              if (r !== undefined) onClose();
            }}
          >
            Nhập {Object.keys(chon).length} Page
          </Button>
        </>
      }
    >
      {!q.data ? (
        <SkeletonRows n={3} className="p-0" />
      ) : !q.data.dang_nhap ? (
        <p className="text-[13px] text-warn">Facebook chưa đăng nhập. Đăng nhập ở trang Nơi đăng trước.</p>
      ) : (
        <ul className="space-y-2">
          {q.data.muc.map((m) => (
            <li key={m.id} className={cn("rounded-lg border px-3 py-2.5", m.id in chon ? "border-accent/50 bg-accent-soft/40" : "border-line")}>
              <label className="flex items-center gap-2.5">
                <input
                  type="checkbox"
                  className="accent-[var(--btn)]"
                  disabled={!!m.trang_id}
                  checked={m.id in chon}
                  onChange={(e) => {
                    const c = { ...chon };
                    if (e.target.checked) c[m.id] = "";
                    else delete c[m.id];
                    setChon(c);
                  }}
                />
                {m.co_logo && <img src={`/api/dang/anh/${enc(m.id)}`} alt="" className="size-7 rounded-full" />}
                <span className="text-[13px] font-medium">{m.ten}</span>
                {m.trang_id && <Badge tone="ok">Đã nhập</Badge>}
              </label>
              {m.id in chon && <input className="o-nhap-nho mt-2 w-full" placeholder="Gợi ý cho AI về Page này (tuỳ chọn)" value={chon[m.id]} maxLength={500} onChange={(e) => setChon({ ...chon, [m.id]: e.target.value })} />}
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  );
}

export function TabPage({ trang }: { trang: Trang[] }) {
  const lam = useLam();
  const confirm = useConfirm();
  const [sua, setSua] = useState<Trang | null>(null);
  const [moForm, setMoForm] = useState(false);
  const [moFb, setMoFb] = useState(false);
  const congTac = async (p: Trang, khoa: keyof Trang, on: boolean, nguyHiem?: string) => {
    if (on && nguyHiem && !(await confirm({ title: nguyHiem, body: "Bài sẽ được ĐĂNG CÔNG KHAI tự động lên Page theo giờ dự kiến. Đăng công khai khó thu hồi.", confirm: "Bật", danger: true, typeToConfirm: "ĐĂNG" }))) return;
    lam(() => put(ND(`/trang/${enc(p.id)}`), { [khoa]: on }), on ? "Đã bật" : "Đã tắt");
  };
  return (
    <>
      <div className="mb-4 flex gap-2">
        <Button
          variant="primary"
          icon={<Plus className="size-3.5" />}
          onClick={() => {
            setSua(null);
            setMoForm(true);
          }}
        >
          Thêm Page
        </Button>
        <Button icon={<Import className="size-3.5" />} onClick={() => setMoFb(true)}>
          Nhập Page Facebook
        </Button>
      </div>
      {!trang.length ? (
        <Card>
          <Empty title="Chưa có Page nào" />
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          {trang.map((p) => (
            <Card key={p.id}>
              <div className="flex items-start gap-3 border-b border-line px-4 py-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <b className="text-[14px]">{p.ten}</b>
                    <Tag>{p.nen_tang}</Tag>
                    <Tag>{p.kieu_bai === "ngan_hai" ? "Ngắn hài hước" : "Bài đầy đủ"}</Tag>
                    {p.de_xuat_ai ? <Badge tone="warn">AI đề xuất · cần xem lại</Badge> : null}
                    {p.de_xuat_trang_thai === "cho" || p.de_xuat_trang_thai === "chay" ? <Badge tone="run" dot pulse>AI đang đề xuất</Badge> : null}
                  </div>
                  <p className="mt-1 line-clamp-2 text-[12px] text-muted">{p.chu_de || "Chưa có chủ đề"}</p>
                  <p className="mt-1 text-[11.5px] text-subtle">
                    {p.tong} bài · {p.anh} ảnh · kế hoạch tới {p.ngay_cuoi_ke_hoach ?? "–"} · {Object.entries(p.theo_trang_thai).map(([k, n]) => `${(TT_BAI[k]?.nhan ?? k).toLowerCase()} ${n}`).join(", ")}
                  </p>
                </div>
                <div className="flex gap-1">
                  <Button size="xs" variant="ghost" icon={<Pencil className="size-3" />} onClick={() => (setSua(p), setMoForm(true))}>
                    Sửa
                  </Button>
                  <Button size="xs" variant="ghost" className="hover:text-err" icon={<Trash2 className="size-3" />} onClick={async () => (await confirm({ title: `Xoá Page «${p.ten}»?`, body: "Xoá cả kế hoạch, bài viết, ảnh và prompt riêng của Page. Không hoàn tác được.", confirm: "Xoá Page", danger: true, typeToConfirm: p.ten })) && lam(() => del(ND(`/trang/${enc(p.id)}`)), "Đã xoá Page")} />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-x-4 gap-y-2.5 px-4 py-3 text-[12.5px]">
                {(
                  [
                    ["tu_dong_ke_hoach", `Tự lập kế hoạch (${p.gio_lap_ke_hoach})`],
                    ["tu_dong_viet", `Tự viết bài (trước ${p.viet_truoc_phut} phút)`],
                    ["tao_anh", "Tự tạo ảnh"],
                    ["phien_rieng", "Cuộc trò chuyện riêng của Page"],
                  ] as const
                ).map(([k, nhan]) => (
                  <label key={k} className="flex items-center justify-between gap-2">
                    <span className="text-muted">{nhan}</span>
                    <Switch size="sm" checked={!!p[k]} label={nhan} onChange={(on) => congTac(p, k, on)} />
                  </label>
                ))}
                <label className="flex items-center justify-between gap-2">
                  <span className={cn(p.tu_dang ? "text-err" : "text-muted")}>Tự đăng bài đã duyệt</span>
                  <Switch size="sm" danger checked={!!p.tu_dang} disabled={!p.dich_dang_id || !p.chay_thu_luc} label="Tự đăng" onChange={(on) => congTac(p, "tu_dang", on, `Bật tự đăng cho «${p.ten}»?`)} />
                </label>
                <label className="flex items-center justify-between gap-2">
                  <span className={cn(p.tu_dang_khong_duyet ? "text-err" : "text-muted")}>Đăng cả bài chưa duyệt</span>
                  <Switch size="sm" danger checked={!!p.tu_dang_khong_duyet} disabled={!p.tu_dang} label="Đăng cả bài chưa duyệt" onChange={(on) => congTac(p, "tu_dang_khong_duyet", on, "Đăng cả bài CHƯA DUYỆT?")} />
                </label>
                {(!p.dich_dang_id || !p.chay_thu_luc) && <p className="col-span-2 text-[11.5px] text-subtle">Tự đăng cần Page liên kết Nơi đăng Facebook và đã chạy thử đăng thành công ít nhất một bài.</p>}
              </div>
              <div className="flex flex-wrap items-center gap-1.5 border-t border-line px-4 py-2.5">
                <Button size="xs" icon={<Sparkles className="size-3" />} onClick={async () => (!p.chu_de || (await confirm({ title: "Đề xuất lại chủ đề bằng AI?", body: "Ghi đè chủ đề, đối tượng, giọng văn hiện tại.", confirm: "Đề xuất lại" }))) && lam(() => post(ND(`/trang/${enc(p.id)}/de-xuat`)), "Đã xếp việc đề xuất")}>
                  {p.chu_de ? "Đề xuất lại" : "AI đề xuất chủ đề"}
                </Button>
                {p.de_xuat_ai ? <Button size="xs" onClick={() => lam(() => post(ND(`/trang/${enc(p.id)}/xac-nhan`)), "Đã xác nhận đề xuất")}>Xác nhận đề xuất</Button> : null}
                {p.phien_chat.map((c) => (
                  <span key={c.ai} className="inline-flex items-center gap-1 rounded-md border border-line px-1.5 py-0.5 text-[11.5px] text-muted">
                    <a href={c.url} target="_blank" rel="noreferrer" className="hover:text-accent">
                      {c.ai} · {c.so_luot} lượt
                    </a>
                    <button type="button" title="Mở cuộc mới (bỏ link đã nhớ)" className="hover:text-err" onClick={() => lam(() => del(ND(`/trang/${enc(p.id)}/phien-chat?ai=${enc(c.ai)}`)), "Lần sau sẽ mở cuộc trò chuyện mới")}>
                      <X className="size-3" />
                    </button>
                  </span>
                ))}
              </div>
              {p.de_xuat_loi && <p className="px-4 pb-2.5 text-[12px] text-err">{p.de_xuat_loi}</p>}
            </Card>
          ))}
        </div>
      )}
      <HopTrang p={sua} open={moForm} onClose={() => setMoForm(false)} />
      <HopNhapFacebook open={moFb} onClose={() => setMoFb(false)} />
    </>
  );
}

// ---------------------------------------------------------------- Prompt
const LOAI_PROMPT: { loai: string; ten: string }[] = [
  { loai: "ke_hoach", ten: "Lập kế hoạch (bài đầy đủ)" },
  { loai: "viet_bai", ten: "Viết bài (bài đầy đủ)" },
  { loai: "anh_bai", ten: "Tạo ảnh (bài đầy đủ)" },
  { loai: "ke_hoach_hai", ten: "Lập kế hoạch (ngắn hài hước)" },
  { loai: "viet_bai_hai", ten: "Viết bài (ngắn hài hước)" },
  { loai: "anh_bai_hai", ten: "Tạo ảnh (ngắn hài hước)" },
  { loai: "de_xuat_trang", ten: "Đề xuất chủ đề Page" },
];
export function TabPrompt({ trang }: { trang: Trang[] }) {
  const lam = useLam();
  const confirm = useConfirm();
  const [loai, setLoai] = useState("ke_hoach");
  const [pv, setPv] = useState("");
  const q = useQuery({
    queryKey: ["nd-prompt", loai, pv],
    queryFn: ({ signal }) => get<{ noi_dung: string; mac_dinh: string; tuy_chinh: boolean; chung_tuy_chinh: boolean; bien: Record<string, string>; dinh_dang: string; sua_luc: string }>(ND(`/prompt/${loai}${pv ? `?trang=${enc(pv)}` : ""}`), signal),
  });
  const [chu, setChu] = useState("");
  useEffect(() => {
    if (q.data) setChu(q.data.noi_dung);
  }, [q.data]);
  const d = q.data;
  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
          <select className="o-nhap-nho" value={loai} onChange={(e) => setLoai(e.target.value)}>
            {LOAI_PROMPT.map((l) => (
              <option key={l.loai} value={l.loai}>
                {l.ten}
              </option>
            ))}
          </select>
          <select className="o-nhap-nho" value={pv} disabled={loai === "de_xuat_trang"} onChange={(e) => setPv(e.target.value)}>
            <option value="">Mẫu chung (mọi Page)</option>
            {trang.map((t) => (
              <option key={t.id} value={t.id}>
                Riêng Page: {t.ten}
              </option>
            ))}
          </select>
          {d && <Badge tone={d.tuy_chinh ? "accent" : "idle"}>{d.tuy_chinh ? (pv ? "Page có bản riêng" : "Đã sửa") : pv ? (d.chung_tuy_chinh ? "Đang dùng mẫu chung đã sửa" : "Đang dùng mặc định") : "Mặc định"}</Badge>}
          <div className="ml-auto flex gap-1.5">
            {d?.tuy_chinh && (
              <Button size="sm" variant="ghost" icon={<RotateCcw className="size-3.5" />} onClick={async () => (await confirm({ title: pv ? "Bỏ bản riêng của Page?" : "Về mẫu mặc định?", confirm: "Đồng ý" })) && lam(() => del(ND(`/prompt/${loai}${pv ? `?trang=${enc(pv)}` : ""}`)), "Đã đặt lại")}>
                {pv ? "Bỏ bản riêng" : "Về mặc định"}
              </Button>
            )}
            <Button size="sm" variant="primary" disabled={!d || chu === d.noi_dung} onClick={() => lam(() => put(ND(`/prompt/${loai}${pv ? `?trang=${enc(pv)}` : ""}`), { noi_dung: chu }), "Đã lưu prompt")}>
              Lưu
            </Button>
          </div>
        </div>
        {q.isPending ? <SkeletonRows n={8} /> : <textarea className="block h-[560px] w-full resize-y bg-transparent px-4 py-3 font-mono text-[12.5px] leading-6 text-fg focus:outline-none" value={chu} onChange={(e) => setChu(e.target.value)} spellCheck={false} />}
      </Card>
      <div className="space-y-4">
        <Card>
          <CardHeader title="Biến dùng được" goiY="Viết {{TÊN}} trong prompt, AutoReup thay bằng dữ liệu của Page/bài. Biến lạ bị từ chối khi lưu." />
          <ul className="divide-y divide-line">
            {Object.entries(d?.bien ?? {}).map(([k, v]) => (
              <li key={k} className="px-4 py-1.5 text-[12px]">
                <code className="font-mono text-accent-fg">{`{{${k}}}`}</code> <span className="text-muted">{v}</span>
              </li>
            ))}
          </ul>
        </Card>
        {d?.dinh_dang && (
          <Card>
            <CardHeader title="Định dạng trả lời (cố định)" goiY="Luôn nối vào cuối prompt để đọc được kết quả." />
            <pre className="max-h-64 overflow-auto px-4 py-3 font-mono text-[11.5px] leading-5 whitespace-pre-wrap text-muted">{d.dinh_dang}</pre>
          </Card>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- Kết nối & lịch
export function TabKetNoi() {
  const lam = useLam();
  const tq = useTongQuanNd();
  const l = tq.data?.lich;
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Lịch tự động" goiY="Quét mỗi 30 giây khi AutoReup đang chạy; công tắc theo từng Page ở tab Page." />
        <div className="grid grid-cols-1 gap-3 p-4 md:grid-cols-3">
          <label className="flex items-center justify-between gap-2 rounded-lg border border-line px-3 py-2.5 text-[13px]">
            Tạm dừng mọi việc tự động
            <Switch checked={!!l?.tam_dung} label="Tạm dừng" onChange={(on) => lam(() => put(ND("/cai-dat"), { tam_dung: on }), on ? "Đã tạm dừng lịch" : "Đã chạy lại lịch")} />
          </label>
          <label className="flex items-center justify-between gap-2 rounded-lg border border-line px-3 py-2.5 text-[13px]">
            Tự nhập Page Facebook mới
            <Switch checked={!!l?.tu_nhap_facebook} label="Tự nhập Page Facebook" onChange={(on) => lam(() => put(ND("/cai-dat"), { tu_nhap_facebook: on }))} />
          </label>
          <div className="flex items-center justify-between gap-2 rounded-lg border border-line px-3 py-2.5 text-[12.5px] text-muted">
            <span>
              {l?.bai_tiep_theo ? `Bài kế tiếp: ${l.bai_tiep_theo.ma} · ${l.bai_tiep_theo.ten_trang} · ${ngayGio(l.bai_tiep_theo.gio_du_kien)}` : "Chưa có bài nào tới hạn"}
            </span>
            <Button size="xs" onClick={() => lam(() => post(ND("/lich/quet")), "Đã quét lịch")}>
              Quét ngay
            </Button>
          </div>
        </div>
        <p className="px-4 pb-3 text-[12px] text-subtle">
          AI tạo ảnh: {tq.data ? tq.data.anh.nguon.join(" → ") || "chưa có" : "–"} · Facebook {tq.data?.facebook.dang_nhap ? "đã đăng nhập" : "chưa đăng nhập"} · {l?.trang_tu_dang ?? 0} Page đang tự đăng
        </p>
      </Card>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <TheAiWeb c={{ id: "nd-claude", ten: "Claude (claude.ai)", base: "/api/noi-dung/claude", vaiTro: "Viết nội dung: lập kế hoạch, viết bài, đề xuất Page", test: "/check", congTac: { khoa: "enabled", nhan: "Dùng Claude" } }} />
        <TheAiWeb c={{ id: "nd-chatgpt", ten: "ChatGPT (dự phòng)", base: "/api/noi-dung/chatgpt", vaiTro: "Thay Claude khi Claude hết lượt", test: "/check", congTac: { khoa: "enabled", nhan: "Dùng làm dự phòng" } }} />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- Nhật ký
export function TabNhatKy() {
  const lam = useLam();
  const q = useQuery({ queryKey: ["nd-lan-chay"], queryFn: ({ signal }) => get<LanChayNd[]>(ND("/lan-chay?gioi_han=150"), signal), refetchInterval: 10_000 });
  return (
    <Card>
      <CardHeader title="Nhật ký việc" goiY="Lập kế hoạch, viết bài, tạo ảnh, đề xuất Page, đăng bài" />
      {q.isPending ? (
        <SkeletonRows n={8} />
      ) : !q.data?.length ? (
        <Empty title="Chưa có việc nào" />
      ) : (
        <ul className="divide-y divide-line">
          {q.data.map((v) => (
            <li key={v.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 gap-y-1 px-4 py-2.5 sm:grid-cols-[120px_minmax(0,1fr)_auto]">
              <span className="so text-[12px] text-subtle max-sm:col-span-2">{ngayGio(v.bat_dau)}</span>
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px]">
                  <Dot tone={v.trang_thai === "xong" ? "ok" : v.trang_thai === "loi" ? "err" : v.trang_thai === "chay" ? "run" : "idle"} pulse={v.trang_thai === "chay"} />
                  <b>{LOAI_VIEC[v.loai] ?? v.loai}</b>
                  <span className="text-muted">
                    {v.ten_trang}
                    {v.ma_bai ? ` · ${v.ma_bai}` : ""}
                  </span>
                  <Tag>{v.nguon === "tay" ? "bấm tay" : "lịch"}</Tag>
                </div>
                {v.thong_bao && <p className={cn("mt-0.5 text-[12px]", v.trang_thai === "loi" ? "text-err" : "text-muted")}>{v.thong_bao}</p>}
              </div>
              <div className="flex items-center gap-2">
                <span className="so text-[11.5px] text-subtle">{v.thoi_gian_ms ? `${Math.round(v.thoi_gian_ms / 1000)}s` : ""}</span>
                {v.trang_thai === "cho" && (
                  <Button size="xs" variant="ghost" onClick={() => lam(() => post(ND(`/lan-chay/${enc(v.id)}/huy`)), "Đã huỷ việc")}>
                    Huỷ
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
