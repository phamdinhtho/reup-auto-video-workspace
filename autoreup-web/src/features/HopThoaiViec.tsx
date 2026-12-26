// Hộp thoại tạo / sửa một việc lịch của một tầng. Tham số theo loại việc (kênh, quy trình, nơi đăng) chọn từ danh sách đã lưu,
// không nhận link hay đường dẫn tuỳ ý. Việc ĐĂNG CÔNG KHAI: công tắc bật mặc định TẮT, bật thì phải gõ xác nhận (useThaoTac).
import { useEffect, useMemo, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { useDang, useDieuPhoi, useKenh, useTang } from "@/api/queries";
import { useThaoTac, type ViecMoi } from "@/api/thao-tac";
import { chiTietNoiDang, HE_THONG, hienThiYt, KHUNG_GOI_Y, KIEU_ANH_BIA, KIEU_ANH_BIA_AI, kieuAnhBia, LOAI_CONG_KHAI, LOAI_HE_THONG, NHAN_CHE_DO, NHAN_LOAI, NHAN_TANG, tenViec } from "@/api/viec";
import { LichChay } from "@/features/LichChay";
import type { KieuAnhBia, NoiDang, Tang, ViecLich } from "@/api/types";
import { AnhNoiDang } from "@/features/AnhNoiDang";
import { ChonHienThiYt, GhiChuRiengTu } from "@/features/HienThiYt";
import { cn } from "@/lib/cn";
import { Button, Field, Switch } from "@/components/ui/core";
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
const THU_TU_NEN_TANG = ["youtube", "facebook", "tiktok"];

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
  // Kiểm đăng nhập AI web: chạy trước giờ xử lý đêm (mặc định 20:30, không giới hạn khung giờ), để còn kịp đăng nhập lại
  useEffect(() => {
    if (viec || loai !== "kiem_phien_ai") return;
    setCheDo("hang_ngay");
    setLuc("20:30");
    setKhungBat(false);
  }, [loai, viec]);
  // Chuẩn bị ảnh bìa: chạy dày (mỗi 30 phút) và cả ngày để ảnh có trước giờ đăng; mỗi lượt chỉ vài ảnh (mỗi ảnh nhờ AI ~1 phút)
  useEffect(() => {
    if (viec || loai !== "chuan_bi_anh_bia") return;
    setCheDo("khoang");
    setMoiGio("0.5");
    setKhungBat(false);
  }, [loai, viec]);
  const congKhai = LOAI_CONG_KHAI.has(loai);
  const dat = (k: string, v: unknown) => setTs((o) => ({ ...o, [k]: v }));
  const lay = <T,>(k: string, mac: T): T => (k in ts ? (ts[k] as T) : k in mauTs && !String(mauTs[k]).startsWith("<") ? (mauTs[k] as T) : mac);

  const quyTrinh = dp.data?.quy_trinh ?? [];
  const noiDang = dang.data?.dich ?? [];
  const nhomNoi = useMemo(() => {
    const thu = (nt: string) => (THU_TU_NEN_TANG.includes(nt) ? THU_TU_NEN_TANG.indexOf(nt) : THU_TU_NEN_TANG.length);
    const m = new Map<string, NoiDang[]>();
    for (const d of [...noiDang].sort((a, b) => thu(a.nen_tang) - thu(b.nen_tang) || a.nen_tang.localeCompare(b.nen_tang) || a.ten.localeCompare(b.ten, "vi")))
      m.set(d.nen_tang, [...(m.get(d.nen_tang) ?? []), d]);
    return [...m.entries()];
  }, [noiDang]);

  // Để trống tên thì dùng tên gợi ý theo đúng thứ vừa chọn: 27/11/2026 bấm thử thấy ô tên chỉ có chữ mờ "Lấy video một kênh" trông như đã có tên,
  // mà nút "Tạo việc" vẫn khoá vì "Nhập tên việc". Quy ước tên (29/11/2026, `tenViec`): "<quy trình> · <chi tiết>", việc chung "Hệ thống · <việc>".
  const tenGoiY = (() => {
    const nhan = NHAN_LOAI[loai] ?? "";
    if (LOAI_HE_THONG.has(loai)) return tenViec(HE_THONG, loai === "don_hoan_thanh" ? `Dọn video Hoàn thành sau ${lay("so_ngay", 1)} ngày` : nhan);
    if (loai === "crawl_mot_kenh") {
      const k = (kenh.data ?? []).find((x) => x.id === lay("profile_id", ""));
      if (!k) return nhan;
      const q = quyTrinh.find((x) => x.kenh.includes(`${k.platform}/${k.name}`));     // dây chuyền dùng kênh này làm nguồn
      return tenViec(q?.ten, `${k.platform} ${k.name_vi || k.name}`);
    }
    if (loai === "chay_quy_trinh") {
      const w = quyTrinh.find((x) => x.id === lay("workflow_id", ""));
      return w ? tenViec(w.ten, NHAN_CHE_DO[w.mode ?? ""] ?? "") : nhan;
    }
    if (loai === "dang_thanh_pham") {
      const noi = noiDang.filter((d) => lay<string[]>("dich_ids", []).includes(d.id));
      return tenViec(lay("quy_trinh", ""), noi.length ? chiTietNoiDang(noi) : "") || nhan;
    }
    return nhan;
  })();
  const tenDung = ten.trim() || tenGoiY;

  const loiNhap = useMemo(() => {
    if (!loai) return "Chọn loại việc";
    if (!tenDung) return "Nhập tên việc";
    if (loai === "crawl_mot_kenh" && !lay("profile_id", "")) return "Chọn kênh nguồn";
    if (loai === "chay_quy_trinh" && !lay("workflow_id", "")) return "Chọn quy trình";
    if (cheDo === "khoang" && !(Number(moiGio) >= 0.05)) return "Khoảng chạy phải từ 0,05 giờ";
    return "";
  }, [loai, tenDung, ts, mauTs, cheDo, moiGio]); // eslint-disable-line react-hooks/exhaustive-deps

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
      ten: tenDung,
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

  // Kiểu ảnh bìa của việc đăng (11/12/2026): việc cũ chỉ có `anh_bia_goc` đọc thành "goc"; chọn kiểu thì bỏ khoá cũ
  const kieuBia = kieuAnhBia({ ...mauTs, ...ts });
  const chonKieuBia = (k: KieuAnhBia) =>
    setTs((o) => {
      const { anh_bia_goc: _bo, ...con } = o;
      return { ...con, anh_bia: k };
    });
  const viecStudio = tangDs.data?.find((t) => t.tang === "studio")?.viec ?? [];
  const viecChuanBi = viecStudio.filter((v) => v.loai === "chuan_bi_anh_bia");
  const thieuChuanBi = loai === "dang_thanh_pham" && KIEU_ANH_BIA_AI.has(kieuBia) && !viecChuanBi.some((v) => v.bat);
  const coLoaiChuanBi = !!tangDs.data?.find((t) => t.tang === "studio")?.loai_viec.some((l) => l.loai === "chuan_bi_anh_bia");
  const [dangTaoChuanBi, setDangTaoChuanBi] = useState(false);
  const taoChuanBi = async () => {
    setDangTaoChuanBi(true);
    const tat = viecChuanBi[0];
    if (tat) await tt.batTatViec(tat, true);
    else
      await tt.taoViec("studio", {
        loai: "chuan_bi_anh_bia",
        ten: tenViec(HE_THONG, NHAN_LOAI.chuan_bi_anh_bia),
        bat: true,
        che_do: "khoang",
        moi_gio: 0.5,
        luc: "08:00",
        tham_so: { so_toi_da: 3 },
        khung_bat: false,
        khung_tu: "06:00",
        khung_den: "21:00",
      });
    setDangTaoChuanBi(false);
  };

  const dichIds = lay<string[]>("dich_ids", []);
  // Chế độ hiển thị trên YouTube (12/12/2026): chỉ YouTube chọn được, Facebook / TikTok luôn công khai
  const ytHienThi = hienThiYt({ yt_hien_thi: lay("yt_hien_thi", "cong_khai") });
  const ntChon = [...new Set(noiDang.filter((d) => dichIds.includes(d.id)).map((d) => d.nen_tang))];
  const ytRieng = loai === "dang_thanh_pham" && ytHienThi === "rieng_tu" && ntChon.includes("youtube");
  const ntCongKhai = ntChon.filter((nt) => nt !== "youtube").map((nt) => NEN_TANG_TEN[nt] ?? nt);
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
          <input className="o-nhap" value={ten} maxLength={80} onChange={(e) => setTen(e.target.value)} placeholder={tenGoiY || "Tên việc"} />
        </Field>

        {congKhai && ytRieng && !ntCongKhai.length && (
          <div className="flex gap-2.5 rounded-lg border border-warn/30 bg-warn/8 px-3 py-2.5 text-[12.5px] leading-5">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warn" />
            <div>
              Việc này tự đăng thành phẩm lên YouTube ở chế độ <b className="text-fg">Riêng tư</b>, mỗi lần tối đa {String(lay("limit", 1))} video. Chạy thử ở trang Reels trước để chắc chắn đúng kênh.
            </div>
          </div>
        )}
        {congKhai && !(ytRieng && !ntCongKhai.length) && (
          <div className="flex gap-2.5 rounded-lg border border-err/30 bg-err/8 px-3 py-2.5 text-[12.5px] leading-5">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-err" />
            <div>
              Việc này <b className="text-err">ĐĂNG CÔNG KHAI</b> thành phẩm lên {ytRieng ? `${ntCongKhai.join(", ")} (riêng YouTube: Riêng tư)` : "nơi đăng đã chọn"}, mỗi lần tối đa {String(lay("limit", 1))} video. Để tắt cho tới khi đã chạy thử ở trang Reels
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
          <Field
            label="Dọn video đã Hoàn thành sau (ngày)"
            hint="Xoá file, GIỮ link để lần lấy video sau không tải lại. Trước khi dọn luôn mở YouTube / TikTok / Facebook xem bài đã lên đủ chưa; chưa đủ thì giữ lại và cảnh báo."
          >
            <input type="number" min={1} max={365} className="o-nhap so w-40" value={String(lay("so_ngay", 1))} onChange={(e) => dat("so_ngay", Number(e.target.value))} />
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
              {/* gom theo nền tảng (YouTube → Facebook → TikTok), trong nhóm theo tên, kèm ảnh đại diện (29/11/2026, người dùng: "sort theo nền tảng và hiển thị
                  thêm avatar hình như đã có lưu") */}
              <div className="space-y-2.5">
                {nhomNoi.map(([nt, ds]) => (
                  <div key={nt}>
                    <div className="mb-1 flex min-h-8 flex-wrap items-center gap-x-2 gap-y-1 text-[11.5px] font-medium text-muted">
                      <span className="mr-auto">{NEN_TANG_TEN[nt] ?? nt}</span>
                      {nt === "youtube" ? <ChonHienThiYt value={ytHienThi} onChange={(v) => dat("yt_hien_thi", v)} /> : <span className="font-normal text-subtle">Luôn công khai</span>}
                    </div>
                    {nt === "youtube" && ytHienThi === "rieng_tu" && <GhiChuRiengTu className="mb-1.5 text-[11.5px] leading-4 text-muted" />}
                    <div className="grid grid-cols-2 gap-1.5">
                      {ds.map((d) => {
                        const on = dichIds.includes(d.id);
                        return (
                          <label
                            key={d.id}
                            title={d.ten_kenh && d.ten_kenh !== d.ten ? `${d.ten} (${d.ten_kenh})` : d.ten}
                            className={cn("flex cursor-pointer items-center gap-2 rounded-md border px-2.5 py-1.5 text-[12.5px]", on ? "border-accent/50 bg-accent-soft" : "border-line bg-surface-2 hover:border-line-strong")}
                          >
                            <input type="checkbox" className="accent-[var(--btn)]" checked={on} onChange={(e) => chonNoi(d.id, e.target.checked)} />
                            <AnhNoiDang id={d.id} ten={d.ten} anhLuc={d.anh_luc} className="size-6" />
                            <span className="truncate text-fg">{d.ten}</span>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                ))}
                {!noiDang.length && <p className="text-[12px] text-subtle">Chưa có nơi đăng nào. Thêm ở trang Đăng &amp; nơi đăng.</p>}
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
            {/* Ảnh bìa (11/12/2026, người dùng: "cần chuyển luôn phần ảnh bìa sang studio luôn quản lý chung"): mọi lựa chọn ở đây, quy trình chỉ dựng video */}
            <Field label="Ảnh bìa khi đăng" hint="Bản Shorts không đặt ảnh bìa (YouTube không cho); bản rút gọn cho Facebook dùng ảnh của video dài.">
              <div role="radiogroup" aria-label="Ảnh bìa khi đăng" className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                {KIEU_ANH_BIA.map((k) => {
                  const on = kieuBia === k.kieu;
                  return (
                    <label
                      key={k.kieu}
                      className={cn("flex cursor-pointer items-start gap-2 rounded-md border px-2.5 py-2", on ? "border-accent/50 bg-accent-soft" : "border-line bg-surface-2 hover:border-line-strong")}
                    >
                      <input type="radio" name="kieu-anh-bia" className="mt-0.5 accent-[var(--btn)]" checked={on} onChange={() => chonKieuBia(k.kieu)} />
                      <span className="min-w-0">
                        <span className="block text-[12.5px] font-medium text-fg">{k.nhan}</span>
                        <span className={cn("block text-[11.5px] leading-4", on ? "text-muted" : "text-subtle")}>{k.mo_ta}</span>
                      </span>
                    </label>
                  );
                })}
              </div>
            </Field>
            {KIEU_ANH_BIA_AI.has(kieuBia) && (
              <p className="text-[11.5px] leading-4 text-subtle">
                Thành phẩm chưa có ảnh thì lần chạy bỏ qua nó (đăng thành phẩm khác, không tính vào giới hạn) tới khi ảnh xong. Ảnh tạo tay ở Kho cũng được dùng.
              </p>
            )}
            {thieuChuanBi && (
              <div className="flex flex-wrap items-center gap-2.5 rounded-lg border border-warn/30 bg-warn/8 px-3 py-2.5 text-[12.5px] leading-5">
                <AlertTriangle className="size-4 shrink-0 text-warn" />
                <span className="min-w-0 flex-1">
                  {viecChuanBi.length ? "Việc «Chuẩn bị ảnh bìa» đang tắt" : "Chưa có việc «Chuẩn bị ảnh bìa»"}: thành phẩm sẽ đợi ảnh mãi mà không được đăng.
                </span>
                {coLoaiChuanBi && (
                  <Button size="sm" loading={dangTaoChuanBi} onClick={taoChuanBi}>
                    {viecChuanBi.length ? "Bật việc đó" : "Tạo việc (mỗi 30 phút)"}
                  </Button>
                )}
              </div>
            )}
          </div>
        )}
        {loai === "chuan_bi_anh_bia" && (
          <Field
            label="Số ảnh mỗi lần (1–10)"
            hint="Tạo ảnh bìa AI cho thành phẩm sắp đăng của các việc đăng chọn kiểu AI (đầu hàng chờ, gấp đôi số video mỗi lần đăng). Mỗi ảnh nhờ AI khoảng 1 phút; ảnh đã tạo trước đó thì dùng lại, không gọi AI."
          >
            <input type="number" min={1} max={10} className="o-nhap so w-40" value={String(lay("so_toi_da", 3))} onChange={(e) => dat("so_toi_da", Math.max(1, Math.min(10, Number(e.target.value))))} />
          </Field>
        )}

        {/* ---------------- lịch chạy ---------------- */}
        <div className="space-y-3 rounded-lg border border-line p-3.5">
          <LichChay
            v={{ che_do: cheDo, moi_gio: moiGio, luc, khung_bat: khungBat, khung_tu: khungTu, khung_den: khungDen }}
            onChange={(x) => {
              setCheDo(x.che_do);
              setMoiGio(x.moi_gio);
              setLuc(x.luc);
              setKhungBat(x.khung_bat);
              setKhungTu(x.khung_tu);
              setKhungDen(x.khung_den);
            }}
          />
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
      <div className="sticky -bottom-4 -mx-4 mt-5 -mb-4 flex items-center justify-end gap-2 border-t border-line bg-surface px-4 py-3 sm:-mx-5 sm:px-5">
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
