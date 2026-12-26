// Khung sửa một quy trình theo lịch: mọi tuỳ chọn của WorkflowOptions chia theo mục; mục "Nâng cao" sửa thẳng JSON để không thiếu trường nào
// (vùng che vẽ tay và khung cắt kéo thả trên khung demo, features/KhungDemo.tsx). Lưu = PUT /api/workflows/{id} với nguyên options đã gộp.
import { useEffect, useMemo, useRef, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { enc, get, put } from "@/lib/api";
import { cn } from "@/lib/cn";
import { thoiLuong } from "@/lib/format";
import { Badge, Button, Field, Seg, Switch } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useToast } from "@/components/ui/feedback";
import { KhungDemo } from "@/features/KhungDemo";
import { giongMacDinh, NutNgheThu, nhomTheoKieu, tenGiong, useDungKhiRoi, vungGiong, type GioiTinh } from "@/features/giong/NgheThu";
import { useGiongDoc, useKenh, useNgonNguLongTieng } from "@/api/queries";
import { AnhKenh, traKenh } from "@/features/AnhKenh";
import { AUTO_EDIT_MAC_DINH, SUB_STYLE_MAC_DINH, binhLuanBat, type Options, type QuyTrinh, type Vi } from "./kieu";

const FONT = ["Arial", "Arial Black", "Verdana", "Tahoma", "Georgia", "Times New Roman", "Trebuchet MS"];
const GOC: { v: Vi; nhan: string }[] = [
  { v: "tl", nhan: "Trái trên" },
  { v: "tr", nhan: "Phải trên" },
  { v: "bl", nhan: "Trái dưới" },
  { v: "br", nhan: "Phải dưới" },
];

function Muc({ ten, tom, children, mo: moMacDinh = false }: { ten: string; tom?: string; children: ReactNode; mo?: boolean }) {
  const [mo, setMo] = useState(moMacDinh);
  return (
    <section className="rounded-lg border border-line">
      <button type="button" onClick={() => setMo((x) => !x)} className="flex w-full items-center gap-2 px-4 py-3 text-left">
        <ChevronRight className={cn("size-4 text-subtle transition-transform", mo && "rotate-90")} />
        <span className="text-[13.5px] font-semibold">{ten}</span>
        {tom && <span className="ml-2 truncate text-[12px] text-subtle">{tom}</span>}
      </button>
      {mo && <div className="grid grid-cols-1 gap-x-4 gap-y-3 border-t border-line px-4 py-4 sm:grid-cols-2">{children}</div>}
    </section>
  );
}
function CongTac({ nhan, goiY, on, set, full = true, danger }: { nhan: string; goiY?: string; on: boolean; set: (v: boolean) => void; full?: boolean; danger?: boolean }) {
  return (
    <label className={cn("flex items-start justify-between gap-3 rounded-md bg-surface-2/60 px-3 py-2", full && "col-span-full")}>
      <span>
        <span className="block text-[13px]">{nhan}</span>
        {goiY && <span className="block text-[11.5px] leading-4 text-subtle">{goiY}</span>}
      </span>
      <Switch checked={on} onChange={set} label={nhan} danger={danger} />
    </label>
  );
}
const XUONG_DONG = String.fromCharCode(10);
const So = ({ v, set, min, max, step = 1, className }: { v: number; set: (n: number) => void; min?: number; max?: number; step?: number; className?: string }) => (
  <input type="number" className={cn("o-nhap so", className)} value={Number.isFinite(v) ? v : ""} min={min} max={max} step={step} onChange={(e) => set(Number(e.target.value))} />
);

/** Nhập khoảng thời gian dài bằng hai ô giờ + phút; giá trị vẫn là tổng số PHÚT như API nhận.
 *  Đang gõ thì giữ nguyên chữ trong ô; rời khỏi cả cụm mới quy đổi (90 phút thành 1 giờ 30 phút) và kéo về khoảng min–max. */
function GioPhut({ nhan, v, set, min, max }: { nhan: string; v: number; set: (n: number) => void; min: number; max: number }) {
  const [go, setGo] = useState<{ g: string; p: string } | null>(null);
  const tong = Number.isFinite(v) ? Math.max(0, Math.round(v)) : 0;
  const o = go ?? { g: String(Math.floor(tong / 60)), p: String(tong % 60) };
  const doi = (moi: { g: string; p: string }) => {
    setGo(moi);
    set(Math.round(Math.max(0, Number(moi.g) || 0) * 60 + Math.max(0, Number(moi.p) || 0)));
  };
  return (
    <div
      role="group"
      aria-label={nhan}
      className="space-y-1.5"
      title={`Từ ${thoiLuong(min * 60)} đến ${max / 60} giờ`}
      onBlur={(e) => {
        if (!go || e.currentTarget.contains(e.relatedTarget)) return;
        setGo(null);
        set(Math.min(max, Math.max(min, tong)));
      }}
    >
      <span className="block text-[12px] font-medium text-muted">{nhan}</span>
      <div className="flex items-center gap-2 text-[13px] text-muted">
        <input type="number" className="o-nhap so min-w-0 flex-1" aria-label={`${nhan}: số giờ`} value={o.g} min={0} max={max / 60} onChange={(e) => doi({ ...o, g: e.target.value })} />
        giờ
        <input type="number" className="o-nhap so min-w-0 flex-1" aria-label={`${nhan}: số phút`} value={o.p} min={0} onChange={(e) => doi({ ...o, p: e.target.value })} />
        phút
      </div>
    </div>
  );
}

function NoiDungSua({ w, onClose }: { w: QuyTrinh; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [ten, setTen] = useState(w.name);
  const [limit, setLimit] = useState(w.limit);
  const [sources, setSources] = useState<string[]>(w.sources);
  const [o, setO] = useState<Options>(() => structuredClone(w.options));
  const [jsonLoi, setJsonLoi] = useState("");
  const [dangLuu, setDangLuu] = useState(false);
  const set = <K extends keyof Options>(k: K, v: Options[K]) => setO((x) => ({ ...x, [k]: v }));
  const nhom = useQuery({ queryKey: ["kho-nhom"], queryFn: ({ signal }) => get<{ groups: { platform: string; channel: string; n: number }[] }>("/api/library?tab=source&limit=1", signal), staleTime: 60_000 });
  const cacNguon = useMemo(() => {
    const s = new Set<string>();
    for (const g of nhom.data?.groups ?? []) {
      s.add(g.platform);
      s.add(`${g.platform}/${g.channel}`);
    }
    for (const x of sources) s.add(x);
    return [...s].sort();
  }, [nhom.data, sources]);
  const dsKenh = useKenh();
  const kenhCua = useMemo(() => traKenh(dsKenh.data), [dsKenh.data]);

  const luu = async () => {
    setDangLuu(true);
    try {
      await put(`/api/workflows/${enc(w.id)}`, { name: ten.trim(), options: { ...o, dang: null }, sources, limit });
      toast(`Đã lưu «${ten}»`, "ok");
      qc.invalidateQueries({ queryKey: ["quy-trinh"] });
      qc.invalidateQueries({ queryKey: ["dieu-phoi"] });
      onClose();
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setDangLuu(false);
  };

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-end gap-3">
        <Field label="Tên quy trình">
          <input className="o-nhap" value={ten} maxLength={60} onChange={(e) => setTen(e.target.value)} />
        </Field>
        <Seg
          size="md"
          value={o.mode}
          onChange={(v) => set("mode", v)}
          items={[
            { value: "dub", label: "Dịch & lồng tiếng" },
            { value: "original", label: "Giữ video gốc" },
          ]}
        />
      </div>

      <Muc ten="Nguồn video" tom={`${sources.length ? sources.join(", ") : "cả Kho"} · ${limit} video/lần`} mo>
        <Field label="Nguồn (video gốc trong Kho)" className="col-span-full" hint="Không chọn gì = mọi video chưa xử lý trong Kho">
          <div className="flex max-h-40 flex-wrap gap-1.5 overflow-y-auto rounded-md border border-line p-2">
            {cacNguon.map((s) => {
              const on = sources.includes(s);
              // "Nền tảng/Tên kênh" (tên kênh có thể chứa "/": chỉ tách ở dấu đầu tiên); nguồn chỉ có nền tảng thì không có logo
              const cat = s.indexOf("/");
              const tenK = cat < 0 ? "" : s.slice(cat + 1);
              const k = cat < 0 ? undefined : kenhCua(s.slice(0, cat), tenK);
              return (
                <button
                  key={s}
                  type="button"
                  title={k?.name_vi ? `${s} (${k.name_vi})` : undefined}
                  onClick={() => setSources(on ? sources.filter((x) => x !== s) : [...sources, s])}
                  className={cn("inline-flex items-center gap-1.5 rounded-full border py-0.5 pr-2.5 text-[12px]", cat < 0 ? "pl-2.5 font-semibold" : "pl-0.5", on ? "border-accent/60 bg-accent-soft text-accent-fg" : "border-line text-muted hover:text-fg")}
                >
                  {cat >= 0 && <AnhKenh anh={k?.avatar} ten={tenK} size={18} />}
                  {s}
                </button>
              );
            })}
          </div>
        </Field>
        <Field label="Số video mỗi lần chạy">
          <So v={limit} set={setLimit} min={1} max={50} />
        </Field>
        <p className="self-end pb-1.5 text-[12px] text-muted">
          Lịch tự chạy (giờ chạy, khung giờ, số thành phẩm cần giữ) đặt ở cột «Lịch tự chạy» của danh sách quy trình: đó là việc lịch «Chạy quy trình» của tầng Xử lý.
        </p>
        <CongTac nhan="Tự chia video dài thành nhiều phần" goiY="Video dài hơn ngưỡng được chia đều theo chỗ lặng rồi xử lý từng phần" on={o.split_over_min != null} set={(v) => set("split_over_min", v ? 110 : null)} />
        {o.split_over_min != null && (
          <>
            <GioPhut nhan="Chia khi dài hơn" v={o.split_over_min} set={(n) => set("split_over_min", n)} min={10} max={3000} />
            <GioPhut nhan="Mỗi phần khoảng" v={o.split_part_min} set={(n) => set("split_part_min", n)} min={10} max={600} />
            <CongTac nhan="Giữ file video gốc sau khi chia" goiY="Tắt (mặc định): xoá file gốc, giữ link để quét kênh không tải lại" on={o.split_keep_original} set={(v) => set("split_keep_original", v)} />
          </>
        )}
      </Muc>

      <FormTuyChon o={o} setO={setO} onJsonLoi={setJsonLoi} wfId={w.id} />

      <div className="sticky -bottom-4 -mx-4 -mb-4 flex items-center justify-end gap-2 border-t border-line bg-surface px-4 py-3 sm:-mx-5 sm:px-5">
        {jsonLoi && <Badge tone="err" className="mr-auto">JSON lỗi: chưa lưu được</Badge>}
        <Button variant="ghost" onClick={onClose}>
          Huỷ
        </Button>
        <Button variant="primary" loading={dangLuu} disabled={!ten.trim() || !!jsonLoi || !o.langs?.length} onClick={luu}>
          Lưu quy trình
        </Button>
      </div>
    </div>
  );
}


/** Mọi tuỳ chọn xử lý của một quy trình (WorkflowOptions), dùng chung cho Sửa quy trình và Chạy thủ công kiểu tuỳ chọn riêng. */
export function FormTuyChon({
  o,
  setO,
  onJsonLoi,
  wfId,
  anhNen,
}: {
  o: Options;
  setO: Dispatch<SetStateAction<Options>>;
  onJsonLoi?: (loi: string) => void;
  /** mã quy trình (khung demo dùng ảnh nền mẫu riêng của nó) */
  wfId?: string;
  anhNen?: { src: string; tiLe?: number } | null;
}) {
  const set = <K extends keyof Options>(k: K, v: Options[K]) => setO((x) => ({ ...x, [k]: v }));
  const ae = o.auto_edit;
  const setAe = (p: Partial<NonNullable<Options["auto_edit"]>>) => setO((x) => ({ ...x, auto_edit: { ...(x.auto_edit ?? AUTO_EDIT_MAC_DINH), ...p } }));
  const ss = o.sub_style ?? SUB_STYLE_MAC_DINH;
  const setSs = (p: Partial<typeof ss>) => set("sub_style", { ...ss, ...p });
  const goc = o.mode === "original";
  const [json, setJson] = useState("");
  const [jsonLoi, datJsonLoi] = useState("");
  const setJsonLoi = (loi: string) => {
    datJsonLoi(loi);
    onJsonLoi?.(loi);
  };
  // ô JSON đồng bộ theo form, trừ khi chính ô JSON vừa đổi (không định dạng lại làm nhảy con trỏ khi đang gõ)
  const tuJson = useRef(false);
  useEffect(() => {
    if (tuJson.current) {
      tuJson.current = false;
      return;
    }
    setJson(JSON.stringify(o, null, 2));
  }, [o]);

  const dub = useNgonNguLongTieng();
  const giong = useGiongDoc();
  useDungKhiRoi();
  // giọng máy chủ sẽ đọc cho một giới tính (cùng luật với quy_trinh._build_request): trùng giới tính đã chọn mà không có voices_by thì `voices`, không thì voices_by
  const giongCho = (gioi: GioiTinh, l: string) => (gioi === o.gender && !o.voices_by ? o.voices?.[l] : o.voices_by?.[gioi]?.[l]) || "";
  const theLoai = useQuery({ queryKey: ["dich-trang-thai"], queryFn: ({ signal }) => get<{ genres: { code: string; label: string }[] }>("/api/translate/status", signal), staleTime: 60_000 });
  const logos = useQuery({ queryKey: ["logo-lib"], queryFn: ({ signal }) => get<{ logos: { id: string; ten: string }[] }>("/api/edit/logos", signal), staleTime: 60_000 });
  const ngonNgu = dub.data?.languages ?? [{ code: "vi", name: "Tiếng Việt" }];

  return (
    <>
        {!goc && (
          <Muc ten="Âm thanh và dịch" tom={`${o.langs.join(", ")} · ${o.auto_gender ? "giọng theo người nói" : o.gender === "Male" ? "giọng nam" : "giọng nữ"}`}>
            <Field label="Ngôn ngữ lồng tiếng" className="col-span-full">
              <div className="flex flex-wrap gap-1.5">
                {ngonNgu.map((l) => {
                  const on = o.langs.includes(l.code);
                  return (
                    <button key={l.code} type="button" onClick={() => set("langs", on ? (o.langs.length > 1 ? o.langs.filter((x) => x !== l.code) : o.langs) : [...o.langs, l.code])} className={cn("rounded-full border px-2.5 py-0.5 text-[12px]", on ? "border-accent/60 bg-accent-soft text-accent-fg" : "border-line text-muted hover:text-fg")}>
                      {l.name}
                    </button>
                  );
                })}
              </div>
            </Field>
            <Field label="Ngôn ngữ nói của video gốc">
              <select className="o-nhap" value={o.src_lang ?? ""} onChange={(e) => set("src_lang", e.target.value || null)}>
                <option value="">Tự nhận diện</option>
                {[["zh", "Tiếng Trung"], ["en", "Tiếng Anh"], ["ja", "Tiếng Nhật"], ["ko", "Tiếng Hàn"], ["vi", "Tiếng Việt"], ...ngonNgu.map((l) => [l.code, l.name])]
                  .filter((x, i, a) => a.findIndex((y) => y[0] === x[0]) === i)
                  .map(([c, n]) => (
                    <option key={c} value={c}>
                      {n}
                    </option>
                  ))}
              </select>
            </Field>
            <Field label="Thể loại (giúp AI dịch đúng giọng)">
              <select className="o-nhap" value={o.genre ?? ""} onChange={(e) => set("genre", e.target.value || null)}>
                <option value="">Chung</option>
                {(theLoai.data?.genres ?? []).map((g) => (
                  <option key={g.code} value={g.code}>
                    {g.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Ghi chú cho AI dịch" className="col-span-full">
              <input className="o-nhap" value={o.style_note ?? ""} maxLength={300} onChange={(e) => set("style_note", e.target.value || null)} placeholder="Ví dụ: xưng hô anh/em, giữ tên nhân vật tiếng Hán Việt" />
            </Field>
            <CongTac nhan="Tự nhận giọng nam/nữ theo người nói" on={o.auto_gender} set={(v) => set("auto_gender", v)} full={false} />
            {o.auto_gender ? (
              <CongTac nhan="Mỗi câu đọc bằng giọng đúng người nói" on={o.multi_voice} set={(v) => set("multi_voice", v)} full={false} />
            ) : (
              <Field label="Giọng đọc">
                <Seg
                  value={o.gender}
                  onChange={(v) => set("gender", v)}
                  items={[
                    { value: "Female", label: "Nữ" },
                    { value: "Male", label: "Nam" },
                  ]}
                />
              </Field>
            )}
            {!o.auto_gender &&
              o.langs.map((l) => {
                const tenNn = ngonNgu.find((x) => x.code === l)?.name ?? l;
                const ds = (giong.data?.[l] ?? []).filter((g) => g.gender === o.gender);
                const md = giongMacDinh(giong.data?.[l], o.gender);
                const chon = o.voices?.[l] ?? "";
                return (
                  <Field key={l} label={`Giọng ${tenNn}`}>
                    <div className="flex gap-1.5">
                      <select className="o-nhap min-w-0 flex-1" value={chon} onChange={(e) => set("voices", { ...(o.voices ?? {}), [l]: e.target.value } as Record<string, string>)}>
                        <option value="">{md ? `Mặc định · ${tenGiong(md)}` : "Mặc định của máy chủ"}</option>
                        {nhomTheoKieu(ds).map(({ nhom, ds: nhomDs }) => (
                          <optgroup key={nhom} label={`${nhom} (${nhomDs.length})`}>
                            {nhomDs.map((g) => (
                              <option key={g.name} value={g.name}>
                                {tenGiong(g)} · {vungGiong(g)}
                              </option>
                            ))}
                          </optgroup>
                        ))}
                      </select>
                      <NutNgheThu khoa={`qt:${l}:${o.gender}`} mau={{ lang: l, voice: chon, gender: o.gender, rate: o.rate }} nhan={`giọng ${o.gender === "Male" ? "nam" : "nữ"} ${tenNn}`} />
                    </div>
                  </Field>
                );
              })}
            {o.auto_gender &&
              o.langs.map((l) => {
                const tenNn = ngonNgu.find((x) => x.code === l)?.name ?? l;
                return (
                  <Field key={l} label={`Giọng ${tenNn} (theo người nói)`}>
                    <div className="flex flex-wrap items-center gap-3">
                      {(["Female", "Male"] as const).map((gioi) => {
                        const ten = giongCho(gioi, l);
                        const g = (giong.data?.[l] ?? []).find((x) => x.name === ten) ?? (ten ? null : giongMacDinh(giong.data?.[l], gioi));
                        return (
                          <span key={gioi} className="inline-flex min-w-0 items-center gap-1.5 text-[12.5px]">
                            <NutNgheThu size="sm" khoa={`qt:${l}:${gioi}`} mau={{ lang: l, voice: ten, gender: gioi, rate: o.rate }} nhan={`giọng ${gioi === "Male" ? "nam" : "nữ"} ${tenNn}`} />
                            <span className="text-muted">{gioi === "Male" ? "Nam" : "Nữ"}:</span>
                            <span className="truncate">{g ? tenGiong(g) : ten || "mặc định"}</span>
                          </span>
                        );
                      })}
                    </div>
                  </Field>
                );
              })}
            <Field label={`Tốc độ đọc (${o.rate > 0 ? "+" : ""}${o.rate}%)`}>
              <input type="range" min={-50} max={50} step={5} value={o.rate} onChange={(e) => set("rate", Number(e.target.value))} className="w-full accent-[var(--btn)]" />
            </Field>
            <Field label={`Âm lượng tiếng gốc (${Math.round(o.orig_volume * 100)}%)`}>
              <input type="range" min={0} max={1} step={0.05} value={o.orig_volume} onChange={(e) => set("orig_volume", Number(e.target.value))} className="w-full accent-[var(--btn)]" />
            </Field>
            <CongTac nhan="Tự hạ tiếng gốc khi có giọng đọc" on={o.duck} set={(v) => set("duck", v)} full={false} />
            <CongTac nhan="Video gốc tiếng Việt: giữ tiếng gốc làm mặc định" on={o.vi_keep} set={(v) => set("vi_keep", v)} full={false} />
          </Muc>
        )}
  
        <Muc ten="Video và phụ đề" tom={[o.render ? "dựng video" : "không dựng", o.burn_subs ? "in phụ đề" : "", o.hard_subs ? "có phụ đề cứng gốc" : "", o.sub_credit ? `vietsub: ${o.sub_credit}` : ""].filter(Boolean).join(" · ")}>
          {!goc && <CongTac nhan="Dựng video lồng tiếng" on={o.render} set={(v) => set("render", v)} full={false} />}
          {!goc && <CongTac nhan="In phụ đề lên hình" on={o.burn_subs} set={(v) => set("burn_subs", v)} full={false} />}
          {!goc && <CongTac nhan="Xuất file phụ đề .srt" on={o.export_srt} set={(v) => set("export_srt", v)} full={false} />}
          {!goc && <CongTac nhan="Tên file .srt kiểu Facebook" on={o.srt_facebook} set={(v) => set("srt_facebook", v)} full={false} />}
          <CongTac nhan="Cắt đoạn kết thẻ kênh (Bilibili)" on={o.cut_outro} set={(v) => set("cut_outro", v)} full={false} />
          {!goc && (
            <Field label="Người vietsub (ghi công)" hint="Chèn câu «Phim được thuyết minh bởi ...» vào khoảng lặng, giọng đọc đọc luôn">
              <input className="o-nhap" value={o.sub_credit ?? ""} maxLength={60} onChange={(e) => set("sub_credit", e.target.value || null)} />
            </Field>
          )}
          <CongTac nhan="Video gốc đã có phụ đề in trên hình" on={o.hard_subs} set={(v) => set("hard_subs", v)} />
          {o.hard_subs && (
            <>
              <Field label="Ngôn ngữ phụ đề gốc">
                <input className="o-nhap" value={o.hard_sub_lang ?? ""} placeholder="Giống tiếng nói" onChange={(e) => set("hard_sub_lang", e.target.value || null)} />
              </Field>
              <CongTac nhan="Che phụ đề gốc" on={!!o.cover} set={(v) => set("cover", v ? { mode: "blur", position: "bottom", height: 0.16, auto: true } : null)} full={false} />
              {o.cover && (
                <>
                  <Field label="Cách che">
                    <select className="o-nhap" value={o.cover.mode} onChange={(e) => set("cover", { ...o.cover!, mode: e.target.value as "box" | "blur" })}>
                      <option value="blur">Xoá (delogo)</option>
                      <option value="box">Hộp đen</option>
                    </select>
                  </Field>
                  <CongTac nhan="Tự dò vị trí phụ đề từng lúc" on={o.cover.auto} set={(v) => set("cover", { ...o.cover!, auto: v })} full={false} />
                  <Field label="Vị trí dải che (khi không dò được)">
                    <select className="o-nhap" value={o.cover.position} onChange={(e) => set("cover", { ...o.cover!, position: e.target.value as "bottom" })}>
                      <option value="bottom">Dưới</option>
                      <option value="middle">Giữa</option>
                      <option value="top">Trên</option>
                    </select>
                  </Field>
                  <Field label={`Cao dải che (${Math.round(o.cover.height * 100)}%)`}>
                    <input type="range" min={0.05} max={0.5} step={0.01} value={o.cover.height} onChange={(e) => set("cover", { ...o.cover!, height: Number(e.target.value) })} className="w-full accent-[var(--btn)]" />
                  </Field>
                </>
              )}
            </>
          )}
          {!goc && o.burn_subs && (
            <>
              <div className="col-span-full nhan-nho pt-1">Kiểu phụ đề in trên hình</div>
              <Field label="Font">
                <select className="o-nhap" value={ss.font} onChange={(e) => setSs({ font: e.target.value })}>
                  {FONT.map((f) => (
                    <option key={f}>{f}</option>
                  ))}
                </select>
              </Field>
              <Field label="Cỡ chữ (% cạnh ngắn)">
                <So v={ss.size} set={(n) => setSs({ size: n })} min={2} max={12} step={0.5} />
              </Field>
              <Field label="Màu chữ · viền">
                <div className="flex gap-2">
                  <input type="color" className="h-9 w-14 rounded border border-line bg-surface-2" value={ss.color} onChange={(e) => setSs({ color: e.target.value.toUpperCase() })} />
                  <input type="color" className="h-9 w-14 rounded border border-line bg-surface-2" value={ss.outline_color} onChange={(e) => setSs({ outline_color: e.target.value.toUpperCase() })} />
                  <So v={ss.outline} set={(n) => setSs({ outline: n })} min={0} max={6} step={0.5} className="w-20" />
                </div>
              </Field>
              <Field label="Vị trí · cách mép (%)">
                <div className="flex gap-2">
                  <select className="o-nhap" value={ss.position} onChange={(e) => setSs({ position: e.target.value as "bottom" })}>
                    <option value="bottom">Dưới</option>
                    <option value="middle">Giữa</option>
                    <option value="top">Trên</option>
                  </select>
                  <So v={ss.margin} set={(n) => setSs({ margin: n })} min={0} max={40} className="w-20" />
                </div>
              </Field>
              <CongTac nhan="Chữ đậm" on={ss.bold} set={(v) => setSs({ bold: v })} full={false} />
              <CongTac nhan="Nền hộp sau chữ" on={ss.box} set={(v) => setSs({ box: v })} full={false} />
              {/* cùng khung xem trước với Chỉnh sửa tự động (ảnh nền mẫu, vùng che, khung cắt), chỉ mở công cụ Phụ đề: kéo dòng mẫu để đặt vị trí */}
              <KhungDemo ae={ae ?? AUTO_EDIT_MAC_DINH} setAe={setAe} wfId={wfId} anhNen={anhNen} phuDe={{ ss, setSs, ghiCong: o.sub_credit }} chiPhuDe />
            </>
          )}
        </Muc>
  
        <Muc ten="Chỉnh sửa tự động" tom={ae ? [ae.trim_start || ae.trim_end ? "cắt đầu/cuối" : "", ae.logo ? "logo" : "", ae.watermark ? "watermark" : "", ae.regions?.length ? `${ae.regions.length} vùng che` : "", ae.cover_corners ? "che góc" : "", ae.cover_texts?.length ? "che chữ" : "", ae.format !== "original" ? ae.format : ""].filter(Boolean).join(" · ") || "bật" : "tắt"}>
          <CongTac nhan="Bật chỉnh sửa tự động sau khi dựng" on={!!ae} set={(v) => set("auto_edit", v ? { ...AUTO_EDIT_MAC_DINH } : null)} />
          {ae && (
            <>
              <Field label="Cắt bỏ đầu (giây)">
                <So v={ae.trim_start} set={(n) => setAe({ trim_start: n })} min={0} max={600} />
              </Field>
              <Field label="Cắt bỏ cuối (giây)">
                <So v={ae.trim_end} set={(n) => setAe({ trim_end: n })} min={0} max={600} />
              </Field>
              <Field label="Khung hình xuất">
                <select className="o-nhap" value={ae.format} onChange={(e) => setAe({ format: e.target.value as "original" })}>
                  <option value="original">Giữ nguyên</option>
                  <option value="reels">Dọc 9:16 (Reels / Shorts)</option>
                  <option value="youtube">Ngang 16:9</option>
                  <option value="square">Vuông 1:1</option>
                </select>
              </Field>
              {ae.format !== "original" && (
                <Field label="Cách lấp khung">
                  <select className="o-nhap" value={ae.fit} onChange={(e) => setAe({ fit: e.target.value as "blur" })}>
                    <option value="blur">Nền mờ</option>
                    <option value="crop">Cắt cho đầy</option>
                    <option value="pad">Viền đen</option>
                  </select>
                </Field>
              )}
              <CongTac nhan="Chèn logo" on={!!ae.logo} set={(v) => setAe({ logo: v ? { position: "br", size: 15, opacity: 1 } : null })} />
              {ae.logo && (
                <>
                  <Field label="Logo">
                    <select className="o-nhap" value={ae.logo.file ?? ""} onChange={(e) => setAe({ logo: { ...ae.logo!, file: e.target.value || undefined } })}>
                      <option value="">Logo mặc định (tab Chỉnh sửa)</option>
                      {(logos.data?.logos ?? []).map((l) => (
                        <option key={l.id} value={l.id}>
                          {l.ten}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Góc">
                    <select className="o-nhap" value={ae.logo.position} onChange={(e) => setAe({ logo: { ...ae.logo!, position: e.target.value as Vi } })}>
                      {GOC.map((g) => (
                        <option key={g.v} value={g.v}>
                          {g.nhan}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Cỡ (% chiều rộng)">
                    <So v={ae.logo.size} set={(n) => setAe({ logo: { ...ae.logo!, size: n } })} min={3} max={60} />
                  </Field>
                  <Field label={`Độ đậm (${Math.round(ae.logo.opacity * 100)}%)`}>
                    <input type="range" min={0.1} max={1} step={0.05} value={ae.logo.opacity} onChange={(e) => setAe({ logo: { ...ae.logo!, opacity: Number(e.target.value) } })} className="w-full accent-[var(--btn)]" />
                  </Field>
                </>
              )}
              <CongTac nhan="Chèn chữ watermark" on={!!ae.watermark} set={(v) => setAe({ watermark: v ? { text: "AutoReup", font: "Arial", color: "#FFFFFF", outline_color: "#000000", outline: 2, bold: true, x: 0.04, y: 0.95, size: 25, opacity: 0.8, move_every_min: null } : null })} />
              {ae.watermark && (
                <>
                  <Field label="Nội dung">
                    <input className="o-nhap" value={ae.watermark.text} maxLength={80} onChange={(e) => setAe({ watermark: { ...ae.watermark!, text: e.target.value } })} />
                  </Field>
                  <Field label="Cỡ (% chiều rộng) · độ đậm">
                    <div className="flex gap-2">
                      <So v={ae.watermark.size} set={(n) => setAe({ watermark: { ...ae.watermark!, size: n } })} min={3} max={80} />
                      <So v={ae.watermark.opacity} set={(n) => setAe({ watermark: { ...ae.watermark!, opacity: n } })} min={0.1} max={1} step={0.05} />
                    </div>
                  </Field>
                  <Field label="Vị trí ngang · dọc (0–1)">
                    <div className="flex gap-2">
                      <So v={ae.watermark.x} set={(n) => setAe({ watermark: { ...ae.watermark!, x: n } })} min={0} max={1} step={0.01} />
                      <So v={ae.watermark.y} set={(n) => setAe({ watermark: { ...ae.watermark!, y: n } })} min={0} max={1} step={0.01} />
                    </div>
                  </Field>
                  <Field label="Dời chỗ mỗi (phút, 0 = đứng yên)">
                    <input type="number" className="o-nhap so" min={0} max={60} value={ae.watermark.move_every_min ?? ""} placeholder="Mặc định" onChange={(e) => setAe({ watermark: { ...ae.watermark!, move_every_min: e.target.value === "" ? null : Number(e.target.value) } })} />
                  </Field>
                </>
              )}
              <CongTac nhan="Che mọi chữ ở các góc chỉ định" goiY="Tự dò chữ (tên kênh, logo chữ) ở góc rồi che đúng chỗ có chữ" on={!!ae.cover_corners} set={(v) => setAe({ cover_corners: v ? { corners: ["tl", "tr"], w: 0.35, h: 0.15, mode: "blur" } : null })} />
              {ae.cover_corners && (
                <>
                  <Field label="Các góc" className="col-span-full">
                    <div className="flex flex-wrap gap-1.5">
                      {GOC.map((g) => {
                        const on = ae.cover_corners!.corners.includes(g.v);
                        return (
                          <button key={g.v} type="button" onClick={() => { const c = on ? ae.cover_corners!.corners.filter((x) => x !== g.v) : [...ae.cover_corners!.corners, g.v]; if (c.length) setAe({ cover_corners: { ...ae.cover_corners!, corners: c } }); }} className={cn("rounded-full border px-2.5 py-0.5 text-[12px]", on ? "border-accent/60 bg-accent-soft text-accent-fg" : "border-line text-muted")}>
                            {g.nhan}
                          </button>
                        );
                      })}
                    </div>
                  </Field>
                  <Field label="Ô dò: rộng · cao (tỉ lệ)">
                    <div className="flex gap-2">
                      <So v={ae.cover_corners.w} set={(n) => setAe({ cover_corners: { ...ae.cover_corners!, w: n } })} min={0.1} max={0.6} step={0.01} />
                      <So v={ae.cover_corners.h} set={(n) => setAe({ cover_corners: { ...ae.cover_corners!, h: n } })} min={0.05} max={0.4} step={0.01} />
                    </div>
                  </Field>
                  <Field label="Cách che">
                    <select className="o-nhap" value={ae.cover_corners.mode} onChange={(e) => setAe({ cover_corners: { ...ae.cover_corners!, mode: e.target.value as "blur" } })}>
                      <option value="blur">Xoá</option>
                      <option value="box">Hộp đen</option>
                    </select>
                  </Field>
                </>
              )}
              <Field label="Che chữ theo nội dung (mỗi dòng một chữ, tối đa 3)" className="col-span-full" hint="Tự dò chữ này trên hình (OCR) rồi xoá; chữ đè thay thế chỉnh ở mục Nâng cao">
                <textarea
                  className="o-nhap h-16 py-2"
                  value={(ae.cover_texts ?? []).map((t) => t.text).join("\n")}
                  onChange={(e) => {
                    const dong = e.target.value.split("\n").slice(0, 3);
                    setAe({ cover_texts: dong.map((t, i) => ({ ...(ae.cover_texts?.[i] ?? { mode: "blur" as const }), text: t })).filter((t) => t.text.trim().length >= 2 || e.target.value.endsWith("\n")) });
                  }}
                />
              </Field>
              <KhungDemo ae={ae} setAe={setAe} wfId={wfId} anhNen={anhNen} phuDe={!goc && o.burn_subs ? { ss, setSs, ghiCong: o.sub_credit } : undefined} />
            </>
          )}
        </Muc>
  
        <Muc ten="Thành phẩm" tom={[o.save_product ? "lưu vào Kho" : "không lưu", o.rewrite_meta && goc ? "viết lại tên" : "", o.ten_phim && (!goc || o.rewrite_meta) ? "tên phim riêng" : "", o.hashtags ? "hashtag" : "không hashtag", o.shorts ? `bản Shorts ${o.shorts_giay ?? 50} giây` : "", o.fb_ngan ? `Facebook ${o.fb_ngan_phut ?? 15} phút đầu` : "", binhLuanBat(o) ? "bình luận link YouTube" : ""].filter(Boolean).join(" · ")}>
          <CongTac nhan="Lưu thành phẩm vào Kho" goiY="Cần để tầng Studio đăng được" on={o.save_product} set={(v) => set("save_product", v)} />
          {goc && o.save_product && <CongTac nhan="Viết lại tên và mô tả bằng AI" on={o.rewrite_meta} set={(v) => set("rewrite_meta", v)} />}
          {o.save_product && (!goc || o.rewrite_meta) && (
            <CongTac
              nhan="Đặt tên phim riêng"
              goiY="Dành cho review phim: AI nghĩ một tên phim ngắn, tên video thành «Tên Phim | tình tiết ngắn (Phần 1/3)». Tắt thì tên là một câu tình tiết như cũ. Áp dụng cho video xử lý từ lúc bật; bộ đã có phần được đặt tên thì giữ tên cũ"
              on={!!o.ten_phim}
              set={(v) => set("ten_phim", v)}
            />
          )}
          {o.save_product && (!goc || o.rewrite_meta) && <CongTac nhan="Gợi ý hashtag bằng AI và gắn vào bài đăng" on={o.hashtags} set={(v) => set("hashtags", v)} />}
          {/* Ảnh bìa chuyển hẳn sang tầng Studio (11/12/2026, người dùng: "cần chuyển luôn phần ảnh bìa sang studio luôn quản lý chung"): kiểu ảnh bìa chọn ở
              việc «Đăng thành phẩm», việc «Chuẩn bị ảnh bìa» tạo ảnh AI trước giờ đăng. Quy trình chỉ dựng video (các khoá new_cover / cover_style / thumb_vi cũ server bỏ qua). */}
          {o.save_product && (
            <p className="col-span-full text-[11.5px] leading-4 text-subtle">
              Ảnh bìa không còn làm ở quy trình: chọn kiểu ảnh bìa (AI vẽ lại, ghép nhân vật, nguyên ảnh gốc...) ở việc «Đăng thành phẩm» của tab Studio.
            </p>
          )}
          {o.save_product && (
            <CongTac
              nhan="Cắt thêm bản Shorts để đăng YouTube"
              goiY="Đoạn ồn nhất của thành phẩm dài, khung dọc 9:16. Chỉ đăng lên nơi đăng YouTube, sau khi video dài đã lên, và gắn «Video có liên quan» về video dài khi kênh cho phép"
              on={!!o.shorts}
              set={(v) => set("shorts", v)}
            />
          )}
          {o.save_product && (
            <CongTac
              nhan="Facebook chỉ đăng bản rút gọn"
              goiY="Cắt N phút đầu (kết thúc ở chỗ lặng gần mốc) để đăng Facebook; video dài chỉ lên YouTube"
              on={!!o.fb_ngan}
              set={(v) => set("fb_ngan", v)}
            />
          )}
          {o.save_product && o.fb_ngan && (
            <Field label="Số phút đầu đăng Facebook (1–120)">
              <So v={o.fb_ngan_phut ?? 15} min={1} max={120} set={(n) => set("fb_ngan_phut", Math.max(1, Math.min(120, Math.round(n) || 15)))} />
            </Field>
          )}
          {o.save_product && (
            <CongTac
              nhan="Bình luận link YouTube dưới bài Facebook"
              goiY="Bài lên Page Facebook trong lúc bật: chờ N phút rồi bình luận link YouTube dưới tên Page (bản rút gọn → link video dài, video đầy đủ → link của chính nó). Không bình luận bài đã lên trước đó"
              on={binhLuanBat(o)}
              set={(v) => set("fb_binh_luan_bat", v)}
            />
          )}
          {o.save_product && binhLuanBat(o) && (
            <>
              <Field label="Chờ bao nhiêu phút rồi mới bình luận (5–180)">
                <So v={o.fb_binh_luan_cho ?? 15} min={5} max={180} set={(n) => set("fb_binh_luan_cho", Math.max(5, Math.min(180, Math.round(n) || 15)))} />
              </Field>
              <Field label="Mẫu bình luận (mỗi dòng một mẫu, xoay vòng giữa các bài; phải có {link})" className="col-span-full">
                <textarea
                  className="o-nhap h-20 w-full"
                  value={(o.fb_binh_luan ?? []).join(XUONG_DONG)}
                  onChange={(e) => set("fb_binh_luan", e.target.value.split(XUONG_DONG).slice(0, 5))}
                  placeholder="Xem full ở YouTube nè các đồng đạo: {link}"
                />
              </Field>
            </>
          )}
          {o.save_product && o.shorts && (
            <Field label="Độ dài bản Shorts (giây, 15–60)">
              <So v={o.shorts_giay ?? 50} min={15} max={60} set={(n) => set("shorts_giay", Math.max(15, Math.min(60, Math.round(n) || 50)))} />
            </Field>
          )}
          <p className="col-span-full text-[11.5px] text-subtle">Quy trình chỉ xử lý video; việc đăng là của tầng Studio (Dây chuyền khép kín → Khép kín, hoặc Việc lịch → Studio).</p>
        </Muc>
  
        <Muc ten="Nâng cao: toàn bộ tuỳ chọn (JSON)" tom="sửa trực tiếp mọi trường, kể cả giọng riêng từng giới, vùng che, chữ đè">
          <textarea
            className="col-span-full h-80 w-full rounded-md border border-line bg-surface-2 p-3 font-mono text-[11.5px] leading-5 focus:border-accent focus:outline-none"
            value={json}
            spellCheck={false}
            onChange={(e) => {
              setJson(e.target.value);
              try {
                const moi = JSON.parse(e.target.value);
                tuJson.current = true;
                setO(moi);
                setJsonLoi("");
              } catch (er) {
                setJsonLoi((er as Error).message);
              }
            }}
          />
          {jsonLoi && <p className="col-span-full text-[12px] text-err">JSON chưa hợp lệ: {jsonLoi}</p>}
        </Muc>
  
      </>
  );
}

export function SuaQuyTrinh({ w, onClose }: { w: QuyTrinh | null; onClose: () => void }) {
  return (
    <Dialog open={!!w} onClose={onClose} side size="xl" sticky title={w ? `Sửa quy trình: ${w.name}` : ""} sub="Thay đổi áp dụng cho các lần chạy sau; video đã xử lý chỉ làm lại những bước có tuỳ chọn đổi.">
      {w && <NoiDungSua key={w.id} w={w} onClose={onClose} />}
    </Dialog>
  );
}
