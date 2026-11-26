// Phụ đề của trình Chỉnh sửa, port features/editor/subtitles.js + cues.js:
// lấy phụ đề từ phụ đề có sẵn của video (GET /api/subtitles?url=, bản gốc hoặc tiếng Việt: có sẵn, không thì dịch bằng AI qua POST /api/translate),
// nhận dạng giọng nói (POST /api/stt/jobs → tác vụ), hoặc file .srt / .vtt của bạn; sửa bằng hộp sửa phụ đề; dùng kiểu mềm (bật / tắt khi xem),
// cứng (in lên hình, kiểu chữ chỉnh được) hoặc xuất file .srt riêng. Chữ phụ đề chỉ đi vào file .srt ở server, giao diện hiện bằng React.
import { useRef, useState } from "react";
import { FileText, PencilLine } from "lucide-react";
import { enc, get, post } from "@/lib/api";
import { Button, Field, Seg } from "@/components/ui/core";
import { useToast } from "@/components/ui/feedback";
import { useDuyetPhuDe } from "@/features/phu-de/DuyetPhuDe";
import type { Cue } from "@/features/phu-de/cong-cu";
import type { SubStyle } from "@/pages/quy-trinh/kieu";

export type CachPhuDe = "soft" | "burn" | "file";
export interface PhuDe {
  cues: Cue[];
  lang: string;
  mode: CachPhuDe;
  style: SubStyle;
}
type NguonPhuDe = "src" | "vi" | "stt" | "file";
const DICH_TOI_DA = 1500; // giống SUB_TRANSLATE_MAX của bản cũ: dịch tối đa chừng này dòng

/** Đọc file .srt / .vtt thành cue [bắt đầu, độ dài, chữ] (giống parseSubtitleFile của bản cũ). */
export function docFilePhuDe(text: string): Cue[] {
  const cues: Cue[] = [];
  const giay = (h: string | undefined, m: string, s: string, ms: string) => Number(h || 0) * 3600 + Number(m) * 60 + Number(s) + Number(ms.padEnd(3, "0")) / 1000;
  const re = /(?:(\d+):)?(\d+):(\d+)[.,](\d{1,3})\s*-->\s*(?:(\d+):)?(\d+):(\d+)[.,](\d{1,3})/;
  for (const khoi of text.replace(/\r/g, "").split(/\n{2,}/)) {
    const dong = khoi.split("\n");
    const i = dong.findIndex((l) => re.test(l));
    if (i === -1) continue;
    const m = dong[i].match(re)!;
    const bd = giay(m[1], m[2], m[3], m[4]);
    const kt = giay(m[5], m[6], m[7], m[8]);
    const chu = dong
      .slice(i + 1)
      .join(" ")
      .replace(/<[^>]+>/g, "")
      .trim();
    if (chu && kt > bd) cues.push([bd, kt - bd, chu]);
  }
  return cues;
}

interface Props {
  pd: PhuDe;
  setPd: (p: PhuDe) => void;
  /** nguồn video để nhận dạng giọng nói */
  video: Record<string, unknown> | null;
  /** link trang video (mục Kho có `url`): cần để lấy phụ đề có sẵn của nền tảng */
  trang?: string;
  xem: string;
  ten: string;
}

export function PhuDeChinhSua({ pd, setPd, video, trang, xem, ten }: Props) {
  const toast = useToast();
  const sua = useDuyetPhuDe();
  const [nguon, setNguon] = useState<NguonPhuDe>(trang ? "vi" : "stt");
  const [dang, setDang] = useState("");
  const tep = useRef<HTMLInputElement>(null);
  const set = (p: Partial<PhuDe>) => setPd({ ...pd, ...p });
  const ss = pd.style;

  const layPhuDe = async () => {
    setDang("Đang lấy phụ đề...");
    try {
      if (nguon === "stt") {
        if (!video) throw new Error("Hãy chọn nguồn video trước.");
        const job = await post<{ id: string }>("/api/stt/jobs", video);
        for (;;) {
          await new Promise((r) => setTimeout(r, 900));
          const st = await get<{ status: string; percent?: number; stage?: string; error?: string; result?: { cues: Cue[]; lang?: string } }>(`/api/edit/jobs/${enc(job.id)}`);
          if (st.status === "error") throw new Error(st.error || "Nhận dạng giọng nói lỗi");
          if (st.status === "done") {
            set({ cues: st.result?.cues ?? [], lang: st.result?.lang || "und" });
            toast(`Đã nhận dạng ${st.result?.cues.length ?? 0} dòng`, "ok");
            break;
          }
          setDang(`${st.stage || "Đang nhận dạng giọng nói..."}${st.percent ? ` ${Math.round(st.percent)}%` : ""}`);
        }
      } else {
        if (!trang) throw new Error("Nguồn này không có link trang video để lấy phụ đề có sẵn.");
        const d = await get<{ source?: { lang: string; cues: Cue[] }; vi?: { cues: Cue[] } }>(`/api/subtitles?${new URLSearchParams({ url: trang })}`);
        if (!d.source?.cues.length) throw new Error("Video này không có phụ đề.");
        if (nguon === "src" || (d.source.lang || "").split("-")[0] === "vi") set({ cues: d.source.cues, lang: nguon === "src" ? d.source.lang : "vi" });
        else if (d.vi?.cues.length) set({ cues: d.vi.cues, lang: "vi" });
        else {
          const goc = d.source.cues.slice(0, DICH_TOI_DA);
          const out: Cue[] = [];
          for (let i = 0; i < goc.length; i += 30) {
            setDang(`Đang dịch phụ đề: ${i}/${goc.length} dòng`);
            const lo = goc.slice(i, i + 30);
            const r = await post<{ translations: { text: string; error?: boolean }[] }>("/api/translate", { texts: lo.map((c) => c[2]), target: "vi" });
            lo.forEach((c, j) => {
              const t = r.translations?.[j];
              out.push([c[0], c[1], t && !t.error && t.text ? t.text : c[2]]);
            });
          }
          set({ cues: out, lang: "vi" });
          if (d.source.cues.length > DICH_TOI_DA) toast(`Chỉ dịch ${DICH_TOI_DA} dòng đầu`, "warn");
        }
      }
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setDang("");
  };

  return (
    <div className="space-y-3 text-[13px]">
      <div className="flex items-center gap-2">
        <FileText className="size-4 text-subtle" />
        <b>Phụ đề</b>
        <span className="ml-auto text-[12px] text-subtle">{pd.cues.length ? `${pd.cues.length} dòng · ${pd.lang}` : "chưa có"}</span>
      </div>
      <div className="flex gap-1.5">
        <select className="o-nhap-nho min-w-0 flex-1" value={nguon} onChange={(e) => setNguon(e.target.value as NguonPhuDe)} aria-label="Nguồn phụ đề">
          {trang && <option value="vi">Tiếng Việt (có sẵn, không thì dịch bằng AI)</option>}
          {trang && <option value="src">Phụ đề gốc của video</option>}
          <option value="stt">Nhận dạng giọng nói</option>
          <option value="file">File của tôi (.srt / .vtt)</option>
        </select>
        {nguon === "file" ? (
          <>
            <input
              ref={tep}
              type="file"
              accept=".srt,.vtt,text/vtt"
              hidden
              onChange={async (e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (!f) return;
                const cues = docFilePhuDe(await f.text());
                if (!cues.length) return toast("Không đọc được dòng phụ đề nào trong file này.", "err");
                set({ cues, lang: "vi" });
                toast(`Đã nạp ${cues.length} dòng từ ${f.name}`, "ok");
              }}
            />
            <Button size="xs" onClick={() => tep.current?.click()}>
              Chọn file
            </Button>
          </>
        ) : (
          <Button size="xs" loading={!!dang} onClick={layPhuDe}>
            Lấy phụ đề
          </Button>
        )}
      </div>
      {dang && <p className="text-[12px] text-run">{dang}</p>}
      {pd.cues.length > 0 && (
        <>
          <div className="flex gap-1.5">
            <Button
              size="xs"
              icon={<PencilLine className="size-3.5" />}
              onClick={async () => {
                try {
                  const c = await sua.mo(pd.cues, { tieuDe: ten, ngonNgu: pd.lang, video: xem, nutXong: "Xong", nutHuy: "Bỏ thay đổi" });
                  set({ cues: c });
                } catch {
                  /* bỏ thay đổi */
                }
              }}
            >
              Sửa phụ đề
            </Button>
            <Button size="xs" variant="ghost" onClick={() => set({ cues: [] })}>
              Bỏ phụ đề
            </Button>
          </div>
          <Field label="Cách dùng">
            <Seg
              value={pd.mode}
              onChange={(v) => set({ mode: v })}
              items={[
                { value: "soft", label: "Mềm (bật / tắt khi xem)" },
                { value: "burn", label: "Cứng (in lên hình)" },
                { value: "file", label: "File .srt riêng" },
              ]}
            />
          </Field>
          {pd.mode === "burn" && (
            <div className="grid grid-cols-2 gap-2">
              <Field label={`Cỡ chữ (${ss.size}% chiều cao)`}>
                <input type="range" min={2} max={12} step={0.5} value={ss.size} onChange={(e) => set({ style: { ...ss, size: Number(e.target.value) } })} className="w-full accent-[var(--btn)]" />
              </Field>
              <Field label="Vị trí">
                <select className="o-nhap-nho w-full" value={ss.position} onChange={(e) => set({ style: { ...ss, position: e.target.value as SubStyle["position"] } })}>
                  <option value="bottom">Dưới</option>
                  <option value="middle">Giữa</option>
                  <option value="top">Trên</option>
                </select>
              </Field>
              <Field label="Màu chữ / viền">
                <div className="flex gap-1.5">
                  <input type="color" className="h-8 w-10 rounded border border-line bg-transparent" value={ss.color} onChange={(e) => set({ style: { ...ss, color: e.target.value.toUpperCase() } })} aria-label="Màu chữ" />
                  <input type="color" className="h-8 w-10 rounded border border-line bg-transparent" value={ss.outline_color} onChange={(e) => set({ style: { ...ss, outline_color: e.target.value.toUpperCase() } })} aria-label="Màu viền" />
                  <label className="flex items-center gap-1 text-[12px]">
                    <input type="checkbox" className="accent-[var(--btn)]" checked={ss.bold} onChange={(e) => set({ style: { ...ss, bold: e.target.checked } })} /> Đậm
                  </label>
                </div>
              </Field>
              <Field label="Nền chữ">
                <label className="flex h-8 items-center gap-1.5 text-[12px]">
                  <input type="checkbox" className="accent-[var(--btn)]" checked={ss.box} onChange={(e) => set({ style: { ...ss, box: e.target.checked } })} /> Hộp nền sau chữ
                </label>
              </Field>
            </div>
          )}
        </>
      )}
      {sua.hop}
    </div>
  );
}
