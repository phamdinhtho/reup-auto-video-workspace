// Hộp thoại tạo / sửa một việc lịch của một tầng. Tham số theo loại việc (kênh, quy trình, nơi đăng) chọn từ danh sách đã lưu,
// không nhận link hay đường dẫn tuỳ ý. Việc ĐĂNG CÔNG KHAI: công tắc bật mặc định TẮT, bật thì phải gõ xác nhận (useThaoTac).
import { useEffect, useMemo, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { useDang, useDieuPhoi, useKenh, useTang } from "@/api/queries";
import { useThaoTac, type ViecMoi } from "@/api/thao-tac";
import { KHUNG_GOI_Y, KHUNG_NHANH, LOAI_CONG_KHAI, NHAN_LOAI, NHAN_TANG } from "@/api/viec";
import type { Tang, ViecLich } from "@/api/types";
import { cn } from "@/lib/cn";
import { Button, Field, Seg, Switch } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";

export interface MauViec {
  loai: string;
  ten?: string;
  tham_so?: Record<string, unknown>;
  bat?: boolean;
}

interface Props {
  open: boolean;
  onClose: () => void;
  tang: Tang;
  viec?: ViecLich | null;
  mau?: MauViec | null;
}

const NEN_TANG_TEN: Record<string, string> = { youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };

function Toggle({ label, hint, checked, onChange, danger }: { label: string; hint?: string; checked: boolean; onChange: (v: boolean) => void; danger?: boolean }) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-line bg-surface-2 px-3 py-2.5">
      <div className="min-w-0 flex-1">
        <div className="text-[13px] text-fg">{label}</div>
        {hint && <div className="mt-0.5 text-[11.5px] leading-4 text-subtle">{hint}</div>}
      </div>
      <Switch checked={checked} onChange={onChange} label={label} danger={danger} />
    </div>
  );
}

function BieuMau({ tang, viec, mau, onClose }: Omit<Props, "open">) {
  const tt = useThaoTac();
  const tangDs = useTang();
  const kenh = useKenh();
  const dp = useDieuPhoi();
  const dang = useDang();
  const loaiCo = tangDs.data?.find((t) => t.tang === tang)?.loai_viec ?? [];
  const goiY = KHUNG_GOI_Y[tang];

  const [loai, setLoai] = useState<string>(viec?.loai ?? mau?.loai ?? loaiCo[0]?.loai ?? "");
  const [ten, setTen] = useState<string>(viec?.ten ?? mau?.ten ?? "");
  const [bat, setBat] = useState<boolean>(viec?.bat ?? mau?.bat ?? false);
  const [cheDo, setCheDo] = useState<"khoang" | "hang_ngay">(viec?.che_do ?? (loai === "don_hoan_thanh" ? "hang_ngay" : "khoang"));
  const [moiGio, setMoiGio] = useState<string>(String(viec?.moi_gio ?? (tang === "studio" ? 4 : tang === "xu_ly" ? 2 : 3)));
  const [luc, setLuc] = useState<string>(viec?.luc ?? (loai === "don_hoan_thanh" ? "03:00" : "08:00"));
  const [khungBat, setKhungBat] = useState<boolean>(viec ? viec.khung_bat : goiY.bat);
  const [khungTu, setKhungTu] = useState<string>(viec?.khung_bat ? viec.khung_tu : goiY.tu);
  const [khungDen, setKhungDen] = useState<string>(viec?.khung_bat ? viec.khung_den : goiY.den);
  const mauTs = loaiCo.find((l) => l.loai === loai)?.tham_so_mau ?? {};
  const [ts, setTs] = useState<Record<string, unknown>>(() => {
    const goc = { ...(viec?.tham_so ?? mau?.tham_so ?? {}) };
    return goc;
  });
  const [dangLuu, setDangLuu] = useState(false);
  useEffect(() => {
    if (!loai && loaiCo.length) setLoai(loaiCo[0].loai);
  }, [loai, loaiCo]);
  const congKhai = LOAI_CONG_KHAI.has(loai);
  const dat = (k: string, v: unknown) => setTs((o) => ({ ...o, [k]: v }));
  const lay = <T,>(k: string, mac: T): T => (k in ts ? (ts[k] as T) : k in mauTs && !String(mauTs[k]).startsWith("<") ? (mauTs[k] as T) : mac);

  const khungId = !khungBat ? "ca_ngay" : KHUNG_NHANH.find((k) => k.bat && k.tu === khungTu && k.den === khungDen)?.id ?? "tu_chon";
  const quyTrinh = dp.data?.quy_trinh ?? [];
  const noiDang = dang.data?.dich ?? [];

  const loiNhap = useMemo(() => {
    if (!loai) return "Chọn loại việc";
    if (!ten.trim()) return "Nhập tên việc";
    if (loai === "crawl_mot_kenh" && !lay("profile_id", "")) return "Chọn kênh nguồn";
    if (loai === "chay_quy_trinh" && !lay("workflow_id", "")) return "Chọn quy trình";
    if (cheDo === "khoang" && !(Number(moiGio) >= 0.05)) return "Khoảng chạy phải từ 0,05 giờ";
    return "";
  }, [loai, ten, ts, mauTs, cheDo, moiGio]); // eslint-disable-line react-hooks/exhaustive-deps

  const thamSoGui = (): Record<string, unknown> => {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(mauTs)) if (!(typeof v === "string" && v.startsWith("<"))) out[k] = v;
    Object.assign(out, ts);
    for (const k of Object.keys(out)) if (typeof out[k] === "string" && (out[k] as string).startsWith("<")) delete out[k];
    if (loai === "dang_thanh_pham" && !Array.isArray(out.dich_ids)) out.dich_ids = [];
    return out;
  };

  const luu = async () => {
    if (loiNhap) return;
    const body: ViecMoi = {
      loai,
      ten: ten.trim(),
      bat,
      che_do: cheDo,
      moi_gio: Number(moiGio) || 1,
      luc,
      tham_so: thamSoGui(),
      khung_bat: khungBat,
      khung_tu: khungTu,
      khung_den: khungDen,
    };
    setDangLuu(true);
    const r = viec ? await tt.suaViec(viec, body) : await tt.taoViec(tang, body);
    setDangLuu(false);
    if (r !== undefined) onClose();
  };

  const dichIds = lay<string[]>("dich_ids", []);
  const chonNoi = (id: string, on: boolean) => {
    const n = noiDang.find((d) => d.id === id);
    // mỗi nền tảng một nơi đăng: chọn nơi mới thì bỏ nơi cũ cùng nền tảng
    const khac = dichIds.filter((x) => x !== id && noiDang.find((d) => d.id === x)?.nen_tang !== n?.nen_tang);
    dat("dich_ids", on ? [...khac, id] : dichIds.filter((x) => x !== id));
  };

  return (
    <>
      <div className="space-y-5">
        {!viec && (
          <Field label="Loại việc">
            <select className="o-nhap" value={loai} onChange={(e) => setLoai(e.target.value)} disabled={!!mau}>
              {loaiCo.map((l) => (
                <option key={l.loai} value={l.loai}>
                  {NHAN_LOAI[l.loai] ?? l.loai} — {l.mo_ta}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Tên việc">
          <input className="o-nhap" value={ten} maxLength={80} onChange={(e) => setTen(e.target.value)} placeholder={NHAN_LOAI[loai] ?? "Tên việc"} />
        </Field>

        {congKhai && (
          <div className="flex gap-2.5 rounded-lg border border-err/30 bg-err/8 px-3 py-2.5 text-[12.5px] leading-5">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-err" />
            <div>
              Việc này <b className="text-err">ĐĂNG CÔNG KHAI</b> thành phẩm lên nơi đăng đã chọn, mỗi lần tối đa {String(lay("limit", 1))} video. Để tắt cho tới khi đã chạy thử ở trang Reels
              và chắc chắn đúng kênh.
            </div>
          </div>
        )}

        {/* ---------------- tham số theo loại ---------------- */}
        {loai === "crawl_mot_kenh" && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Kênh nguồn (Kênh đã lưu)" className="col-span-2">
              <select className="o-nhap" value={lay("profile_id", "")} onChange={(e) => dat("profile_id", e.target.value)}>
                <option value="">— Chọn kênh —</option>
                {(kenh.data ?? []).map((k) => (
                  <option key={k.id} value={k.id}>
                    {k.platform} · {k.name_vi ? `${k.name_vi} (${k.name})` : k.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Tối đa video mỗi lần">
              <input type="number" min={1} max={50} className="o-nhap so" value={String(lay("limit", 2))} onChange={(e) => dat("limit", Number(e.target.value))} />
            </Field>
            <Field label="Ngưỡng video chờ xử lý" hint="Kho còn ít hơn số này thì lấy thêm">
              <input type="number" min={0} max={50} className="o-nhap so" value={String(lay("nguong", 2))} onChange={(e) => dat("nguong", Number(e.target.value))} />
            </Field>
            <div className="col-span-2 space-y-2">
              <Toggle label="Bỏ qua khi Kho còn đủ video" hint="Kênh còn từ ngưỡng video chưa xử lý trở lên thì lần chạy không lấy gì" checked={lay("bo_qua_khi_du", true)} onChange={(v) => dat("bo_qua_khi_du", v)} />
              <Toggle label="Tự lấy thêm video cũ" hint="Kênh không có video mới thì lấy tiếp video cũ hơn để Kho luôn có video chờ" checked={lay("tu_bo_sung", false)} onChange={(v) => dat("tu_bo_sung", v)} />
            </div>
          </div>
        )}
        {loai === "don_hoan_thanh" && (
          <Field label="Dọn video đã Hoàn thành sau (ngày)" hint="Xoá file, GIỮ link để lần lấy video sau không tải lại">
            <input type="number" min={1} max={365} className="o-nhap so w-40" value={String(lay("so_ngay", 7))} onChange={(e) => dat("so_ngay", Number(e.target.value))} />
          </Field>
        )}
        {loai === "chay_quy_trinh" && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Quy trình xử lý" className="col-span-2">
              <select className="o-nhap" value={lay("workflow_id", "")} onChange={(e) => dat("workflow_id", e.target.value)}>
                <option value="">— Chọn quy trình —</option>
                {quyTrinh.map((q) => (
                  <option key={q.id} value={q.id}>
                    {q.ten}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Giữ tồn thành phẩm chờ đăng" hint="Ít hơn số này thì xử lý luôn, kể cả ngoài khung giờ" className="col-span-2">
              <input type="number" min={0} max={20} className="o-nhap so w-40" value={String(lay("giu_thanh_pham", 2))} onChange={(e) => dat("giu_thanh_pham", Number(e.target.value))} />
            </Field>
          </div>
        )}
        {loai === "dang_thanh_pham" && (
          <div className="space-y-3">
            <Field label="Nơi đăng (mỗi nền tảng một nơi)">
              <div className="grid grid-cols-2 gap-1.5">
                {noiDang.map((d) => {
                  const on = dichIds.includes(d.id);
                  return (
                    <label
                      key={d.id}
                      className={cn("flex cursor-pointer items-center gap-2 rounded-md border px-2.5 py-2 text-[12.5px]", on ? "border-accent/50 bg-accent-soft" : "border-line bg-surface-2 hover:border-line-strong")}
                    >
                      <input type="checkbox" className="accent-[var(--btn)]" checked={on} onChange={(e) => chonNoi(d.id, e.target.checked)} />
                      <span className="text-subtle">{NEN_TANG_TEN[d.nen_tang] ?? d.nen_tang}</span>
                      <span className="truncate text-fg">{d.ten}</span>
                    </label>
                  );
                })}
                {!noiDang.length && <p className="col-span-2 text-[12px] text-subtle">Chưa có nơi đăng nào. Thêm ở trang Nơi đăng (giao diện cũ).</p>}
              </div>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Chỉ đăng thành phẩm của quy trình">
                <select className="o-nhap" value={lay("quy_trinh", "")} onChange={(e) => dat("quy_trinh", e.target.value)}>
                  <option value="">Mọi quy trình</option>
                  {quyTrinh.map((q) => (
                    <option key={q.id} value={q.ten}>
                      {q.ten}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Tối đa video mỗi lần (1–10)">
                <input type="number" min={1} max={10} className="o-nhap so" value={String(lay("limit", 1))} onChange={(e) => dat("limit", Math.max(1, Math.min(10, Number(e.target.value))))} />
              </Field>
            </div>
            <Toggle label="Gắn nhãn «nội dung do AI tạo»" hint="Không bật được nhãn thì việc đăng báo lỗi, không đăng thiếu nhãn" checked={lay("nhan_ai", false)} onChange={(v) => dat("nhan_ai", v)} />
          </div>
        )}

        {/* ---------------- lịch chạy ---------------- */}
        <div className="space-y-3 rounded-lg border border-line p-3.5">
          <div className="flex items-center gap-3">
            <span className="text-[12px] font-medium text-muted">Lịch chạy</span>
            <Seg
              value={cheDo}
              onChange={setCheDo}
              items={[
                { value: "khoang", label: "Theo khoảng" },
                { value: "hang_ngay", label: "Hằng ngày" },
              ]}
            />
            {cheDo === "khoang" ? (
              <label className="flex items-center gap-2 text-[12.5px] text-muted">
                Mỗi
                <input type="number" step={0.1} min={0.05} max={720} className="o-nhap-nho so w-20" value={moiGio} onChange={(e) => setMoiGio(e.target.value)} />
                giờ
              </label>
            ) : (
              <label className="flex items-center gap-2 text-[12.5px] text-muted">
                Lúc
                <input type="time" className="o-nhap-nho so" value={luc} onChange={(e) => setLuc(e.target.value)} />
              </label>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-[12px] font-medium text-muted">Khung giờ tự chạy</span>
            <Seg
              value={khungId}
              onChange={(id) => {
                if (id === "tu_chon") {
                  setKhungBat(true);
                  return;
                }
                const k = KHUNG_NHANH.find((x) => x.id === id)!;
                setKhungBat(k.bat);
                setKhungTu(k.tu);
                setKhungDen(k.den);
              }}
              items={[...KHUNG_NHANH.map((k) => ({ value: k.id as string, label: k.nhan })), { value: "tu_chon", label: "Tự chọn" }]}
            />
            {khungId === "tu_chon" && (
              <span className="flex items-center gap-1.5 text-[12.5px] text-muted">
                <input type="time" className="o-nhap-nho so" value={khungTu} onChange={(e) => setKhungTu(e.target.value)} />–
                <input type="time" className="o-nhap-nho so" value={khungDen} onChange={(e) => setKhungDen(e.target.value)} />
              </span>
            )}
          </div>
          <p className="text-[11.5px] text-subtle">Đến hạn ngoài khung giờ thì dời tới lúc khung mở. Bấm «Chạy» luôn chạy ngay.</p>
        </div>

        <Toggle
          label={bat ? "Đang BẬT: tự chạy theo lịch" : "Đang TẮT: chỉ chạy khi bấm tay"}
          hint={congKhai ? "Bật việc đăng phải gõ xác nhận" : "Việc mới mặc định tắt; bật khi đã kiểm tra tham số"}
          checked={bat}
          onChange={setBat}
          danger={congKhai}
        />
      </div>
      <div className="sticky -bottom-4 -mx-5 mt-5 -mb-4 flex items-center justify-end gap-2 border-t border-line bg-surface px-5 py-3">
        {loiNhap && <span className="mr-auto text-[12px] text-warn">{loiNhap}</span>}
        <Button variant="ghost" onClick={onClose}>
          Huỷ
        </Button>
        <Button variant="primary" loading={dangLuu} disabled={!!loiNhap} onClick={luu}>
          {viec ? "Lưu thay đổi" : "Tạo việc"}
        </Button>
      </div>
    </>
  );
}

export function HopThoaiViec(p: Props) {
  return (
    <Dialog
      open={p.open}
      onClose={p.onClose}
      sticky
      size="md"
      title={p.viec ? `Sửa việc: ${p.viec.ten}` : `Thêm việc lịch · Tầng ${NHAN_TANG[p.tang]}`}
      sub={p.viec ? `${NHAN_LOAI[p.viec.loai] ?? p.viec.loai} · tầng ${NHAN_TANG[p.tang]}` : "Việc lịch chạy tự động theo khoảng hoặc hằng ngày, trong khung giờ đã chọn."}
    >
      <BieuMau key={`${p.viec?.id ?? "moi"}-${p.mau?.loai ?? ""}`} tang={p.tang} viec={p.viec} mau={p.mau} onClose={p.onClose} />
    </Dialog>
  );
}
