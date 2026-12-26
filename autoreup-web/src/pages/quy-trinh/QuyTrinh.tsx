// Danh sách quy trình (tầng Xử lý), nằm trong tab "Xử lý video" của trang Việc lịch (29/11/2026, người dùng: "chuyển auto run job ở quy trình vào bên
// màn hình này luôn cho đồng bộ", "chuyển luôn cấu hình quy trình qua luôn"; trước đó là trang riêng "Cấu hình quy trình" ở /quy-trinh, nay chỉ còn chuyển
// tiếp). Mỗi quy trình: lịch tự chạy = việc lịch «Chạy quy trình» của chính nó (cột Lịch đọc / bật / sửa việc đó; lịch riêng của quy trình không còn chạy),
// chạy ngay / tạm dừng / huỷ, lần chạy hiện tại với từng bước của từng video, hàng chờ xử lý (HangChoQt), lịch sử chạy; tạo theo loại, sửa (SuaQuyTrinh), xoá.
import { useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Pause, Pencil, Play, Plus, Square, Trash2, Workflow } from "lucide-react";
import { del, enc, post } from "@/lib/api";
import { useTang } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import { keTiep, moTaLich, NHAN_CHE_DO, tenViec } from "@/api/viec";
import type { ViecLich } from "@/api/types";
import { gio, ngayGio, rutGon, thoiLuong } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorBox, Field, Seg, SkeletonRows, Switch, Tag } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useConfirm, useToast } from "@/components/ui/feedback";
import { toneBuoc, NHAN_BUOC } from "@/components/ui/tone";
import { HopThoaiViec, type MauViec } from "@/features/HopThoaiViec";
import { binhLuanBat, tuyChonMoi, useQuyTrinh, type LanChayQt, type Options, type QuyTrinh as Qt } from "./kieu";
import { SuaQuyTrinh } from "./SuaQuyTrinh";
import { HangChoQt } from "./HangChoQt";

export function KhoiChay({ r }: { r: LanChayQt }) {
  const [mo, setMo] = useState<string | null>(null);
  return (
    <ul className="divide-y divide-line rounded-lg border border-line">
      {r.items.map((it) => {
        const tone = toneBuoc(it.status === "error" ? "failed" : it.status);
        const xong = (it.steps ?? []).filter((s) => s.status === "done").length;
        return (
          <li key={it.id} className="px-3 py-2">
            <button type="button" className="flex w-full items-center gap-2 text-left" onClick={() => setMo(mo === it.id ? null : it.id)}>
              <Dot tone={tone} pulse={it.status === "running"} />
              <span className="min-w-0 flex-1 truncate text-[12.5px]">{it.title}</span>
              {it.stage && it.status === "running" && <span className="max-w-[40%] truncate text-[11.5px] text-run">{it.stage}</span>}
              <Badge tone={tone}>{NHAN_BUOC[it.status === "error" ? "failed" : it.status] ?? it.status}</Badge>
              {(it.steps?.length ?? 0) > 0 && <span className="so text-[11px] text-subtle">{xong}/{it.steps!.length}</span>}
              <ChevronDown className={cn("size-3.5 text-subtle transition-transform", mo === it.id && "rotate-180")} />
            </button>
            {it.error && <p className="mt-1 pl-4 text-[11.5px] text-err">{it.error}</p>}
            {mo === it.id && (
              <ul className="mt-2 space-y-1 border-t border-line pt-2 pl-4">
                {(it.steps ?? []).map((s) => (
                  <li key={s.key} className="text-[12px]">
                    <div className="flex items-center gap-2">
                      <Dot tone={toneBuoc(s.status)} pulse={s.status === "running"} className="size-1.5" />
                      <span>{s.name}</span>
                      {s.status === "running" && s.percent != null && <span className="so text-run">{Math.round(s.percent)}%</span>}
                      <span className="so ml-auto text-subtle">{s.seconds ? thoiLuong(s.seconds, true) : ""}</span>
                    </div>
                    {s.detail && <p className="pl-3.5 text-[11.5px] text-subtle">{s.detail}</p>}
                  </li>
                ))}
                <li>
                  <Link to={`/ket-qua?id=${it.id}`} className="text-[12px] text-accent hover:underline">
                    Xem kết quả từng bước của video này
                  </Link>
                </li>
              </ul>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** Ô số lưu khi rời ô hoặc Enter (không lưu theo từng phím: mỗi lần lưu là một PUT cả tuỳ chọn). */
function SoLuu({ v, min, max, onLuu, nhan }: { v: number; min: number; max: number; onLuu: (n: number) => void; nhan: string }) {
  const [s, setS] = useState(String(v));
  const [cu, setCu] = useState(v);
  if (cu !== v) {
    setCu(v);
    setS(String(v));
  }
  const xong = () => {
    const n = Math.max(min, Math.min(max, Math.round(Number(s)) || v));
    setS(String(n));
    if (n !== v) onLuu(n);
  };
  return (
    <input
      className="o-nhap-nho so w-16 text-center"
      inputMode="numeric"
      aria-label={nhan}
      value={s}
      onChange={(e) => setS(e.target.value.replace(/[^\d]/g, "").slice(0, 3))}
      onBlur={xong}
      onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
    />
  );
}

/** Công tắc đăng hay đổi, ngay trên dòng quy trình mở rộng (29/11/2026, người dùng: "có thể thiết kế đưa ra bên ngoài luôn cho dễ thấy, mỗi lần tìm và thao tác
 * phải vào edit quy trình (phiền)"): bản Shorts, Facebook chỉ đăng bản rút gọn, bình luận link YouTube (công tắc riêng từ cùng ngày). Đổi là lưu ngay, cùng các
 * khoá với mục "Thành phẩm" của hộp Sửa. Bật bình luận (công khai dưới tên Page) phải xác nhận. */
function TuyChonDang({ w }: { w: Qt }) {
  const tt = useThaoTac();
  const confirm = useConfirm();
  const o = w.options;
  const [moMau, setMoMau] = useState(false);
  const [mau, setMau] = useState("");
  const luu = (patch: Partial<Options>, ok: string) => tt.suaTuyChonQuyTrinh(w.id, { ...o, ...patch }, ok);
  const bl = binhLuanBat(o);
  if (!o.save_product) return <p className="text-[12px] text-subtle">Quy trình không lưu thành phẩm vào Kho nên không có tuỳ chọn đăng (bật ở «Sửa» → Thành phẩm).</p>;
  const o3 = "flex min-w-0 flex-col gap-1.5 px-3 py-2.5";
  const hang = "flex items-center gap-2.5";
  const phu = "flex flex-wrap items-center gap-1.5 pl-12 text-[12px] text-muted";
  return (
    <div className="rounded-lg border border-line">
      <div className="nhan-nho px-3 pt-2.5">Đăng thành phẩm</div>
      <div className="grid grid-cols-1 md:grid-cols-3">
        <div className={o3}>
          <div className={hang}>
            <Switch checked={!!o.shorts} label="Cắt thêm bản Shorts cho YouTube" onChange={(v) => luu({ shorts: v }, v ? "Đã bật bản Shorts" : "Đã tắt bản Shorts")} />
            <span className="text-[12.5px] font-medium">Bản Shorts cho YouTube</span>
          </div>
          {o.shorts && (
            <span className={phu}>
              Dài <SoLuu v={o.shorts_giay ?? 50} min={15} max={60} nhan="Độ dài bản Shorts (giây)" onLuu={(n) => luu({ shorts_giay: n }, `Bản Shorts dài ${n} giây`)} /> giây
            </span>
          )}
        </div>
        <div className={o3}>
          <div className={hang}>
            <Switch checked={!!o.fb_ngan} label="Facebook chỉ đăng bản rút gọn" onChange={(v) => luu({ fb_ngan: v }, v ? "Facebook chỉ đăng bản rút gọn" : "Facebook đăng video đầy đủ")} />
            <span className="text-[12.5px] font-medium">Facebook chỉ đăng bản rút gọn</span>
          </div>
          {o.fb_ngan && (
            <span className={phu}>
              <SoLuu v={o.fb_ngan_phut ?? 15} min={1} max={120} nhan="Số phút đầu đăng Facebook" onLuu={(n) => luu({ fb_ngan_phut: n }, `Facebook đăng ${n} phút đầu`)} /> phút đầu
            </span>
          )}
        </div>
        <div className={o3}>
          <div className={hang}>
            <Switch
              checked={bl}
              label="Bình luận link YouTube dưới bài Facebook"
              onChange={async (v) => {
                if (
                  v &&
                  !(await confirm({
                    title: `Bật bình luận link YouTube cho «${w.name}»?`,
                    body: "Bài Facebook (Page) lên TỪ GIỜ được bình luận link YouTube công khai dưới tên Page, sau số phút chờ. Bài đã lên trước đó không bị bình luận.",
                    confirm: "Bật bình luận",
                  }))
                )
                  return;
                luu({ fb_binh_luan_bat: v }, v ? "Đã bật bình luận link YouTube" : "Đã tắt bình luận link YouTube");
              }}
            />
            <span className="text-[12.5px] font-medium">Bình luận link YouTube dưới bài Facebook</span>
          </div>
          {bl && (
            <span className={phu}>
              Chờ <SoLuu v={o.fb_binh_luan_cho ?? 15} min={5} max={180} nhan="Số phút chờ rồi mới bình luận" onLuu={(n) => luu({ fb_binh_luan_cho: n }, `Chờ ${n} phút rồi bình luận`)} /> phút ·
              <button
                type="button"
                className="text-accent hover:underline"
                onClick={() => {
                  setMau((o.fb_binh_luan ?? []).join("\n"));
                  setMoMau((x) => !x);
                }}
              >
                Mẫu bình luận ({(o.fb_binh_luan ?? []).length})
              </button>
            </span>
          )}
        </div>
      </div>
      {bl && moMau && (
        <div className="space-y-2 border-t border-line px-3 py-2.5">
          <textarea
            className="o-nhap h-20 w-full py-2 text-[12.5px]"
            value={mau}
            onChange={(e) => setMau(e.target.value)}
            placeholder="Xem full ở YouTube nè các đồng đạo: {link}"
            aria-label="Mẫu bình luận"
          />
          <div className="flex items-center gap-2">
            <span className="mr-auto text-[11.5px] text-subtle">Mỗi dòng một mẫu (tối đa 5), xoay vòng giữa các bài; mỗi mẫu phải có {"{link}"}.</span>
            <Button size="xs" variant="ghost" onClick={() => setMoMau(false)}>
              Huỷ
            </Button>
            <Button
              size="xs"
              variant="primary"
              onClick={async () => {
                const ds = mau
                  .split(/\r?\n/)
                  .map((x) => x.trim())
                  .filter(Boolean)
                  .slice(0, 5);
                if (await luu({ fb_binh_luan: ds }, "Đã lưu mẫu bình luận")) setMoMau(false);
              }}
            >
              Lưu mẫu
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

/** Cột Lịch: việc «Chạy quy trình» của quy trình (`viec`, đã lọc theo mã). Công tắc bật / tắt chính việc đó; chưa có việc thì bật = mở hộp tạo việc. */
function OLich({ w, viec, onLich }: { w: Qt; viec: ViecLich[]; onLich: (v: ViecLich | null) => void }) {
  const tt = useThaoTac();
  const bat = viec.filter((v) => v.bat);
  const chinh = bat[0] ?? viec[0];
  return (
    <div className="flex min-w-0 items-center gap-2.5" onClick={(e) => e.stopPropagation()}>
      <Switch
        checked={bat.length > 0}
        label={bat.length ? `Tắt lịch tự chạy của «${w.name}»` : `Bật lịch tự chạy của «${w.name}»`}
        onChange={(on) => {
          if (!on) bat.forEach((v) => tt.batTatViec(v, false));
          else if (chinh) tt.batTatViec(chinh, true);
          else onLich(null);
        }}
      />
      <button type="button" className="min-w-0 text-left text-[12px] hover:text-fg" onClick={() => onLich(chinh ?? null)} title={chinh ? `Sửa việc lịch «${chinh.ten}»` : "Đặt lịch tự chạy (tạo việc lịch «Chạy quy trình»)"}>
        {chinh ? (
          <>
            <div className="truncate text-muted">{moTaLich(chinh)}</div>
            <div className={chinh.den_han || chinh.cho_may ? "truncate text-run" : "truncate text-subtle"}>
              {chinh.cho_may ? "Đang chờ máy rảnh" : keTiep(chinh)}
              {viec.length > 1 ? ` · ${viec.length} việc lịch` : ""}
            </div>
          </>
        ) : (
          <>
            <div className="text-muted">Chưa có lịch tự chạy</div>
            <div className="text-accent">Đặt lịch</div>
          </>
        )}
      </button>
    </div>
  );
}

function HangQt({ w, mo, onMo, onSua, viec, onLich }: { w: Qt; mo: boolean; onMo: () => void; onSua: () => void; viec: ViecLich[]; onLich: (v: ViecLich | null) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const tang = useTang();
  const chay = w.run?.status === "running";
  const lam = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      toast(ok, "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    for (const k of ["quy-trinh", "dieu-phoi", "tang"]) qc.invalidateQueries({ queryKey: [k] });   // "tang": cả khối Hàng đợi xử lý
  };
  const lanCuoi = w.history.find((h) => h.status !== "running");
  // Việc lịch của 3 tầng đang trỏ tới quy trình này (chạy quy trình theo mã, đăng thành phẩm theo tên): xoá quy trình thì chúng không chạy được nữa
  const lienQuan = (tang.data ?? []).flatMap((t) => t.viec).filter((v) => v.tham_so?.workflow_id === w.id || v.tham_so?.quy_trinh === w.name);
  const xoa = async () => {
    const ok = await confirm({
      title: `Xoá quy trình «${w.name}»?`,
      body: (
        <>
          <p>Xoá hẳn cấu hình của quy trình, không khôi phục được. Video và thành phẩm trong Kho giữ nguyên; video đã gán vào quy trình này sẽ được chọn lại theo nguồn của các quy trình khác.</p>
          {w.cho && <p>Lần chạy đang chờ trong hàng đợi của quy trình này sẽ bị bỏ.</p>}
          {lienQuan.length > 0 && (
            <p className="text-warn">
              {lienQuan.length} việc lịch đang dùng quy trình này (kể cả lịch tự chạy của nó) sẽ không chạy được nữa: {lienQuan.map((v) => `«${v.ten}»`).join(", ")}. Xoá hoặc sửa chúng ở danh sách việc bên dưới.
            </p>
          )}
        </>
      ),
      confirm: "Xoá quy trình",
      danger: true,
    });
    if (ok) lam(() => del(`/api/workflows/${enc(w.id)}`), `Đã xoá quy trình «${w.name}»`);
  };
  return (
    <Card className={cn(mo && "border-line-strong")}>
      {/* bảng 5 cột từ xl; hẹp hơn (điện thoại, máy tính bảng): tên cả hàng, lịch | số video, lần chạy, rồi nút thao tác */}
      <div
        className="grid cursor-pointer grid-cols-2 items-center gap-x-3 gap-y-2 px-4 py-3 hover:bg-surface-2/50 xl:grid-cols-[minmax(240px,1.4fr)_minmax(0,1fr)_minmax(0,0.9fr)_150px_300px] xl:gap-4"
        onClick={onMo}
      >
        <div className="col-span-2 min-w-0 xl:col-span-1">
          <div className="flex items-center gap-2">
            <Dot tone={chay ? "run" : w.cho ? "idle" : w.stats.failed ? "err" : "ok"} pulse={chay} />
            <span className="truncate text-[13.5px] font-semibold">{w.name}</span>
            <Tag>{w.options.mode === "original" ? "Giữ video gốc" : `Dịch → ${w.options.langs.join(", ")}`}</Tag>
          </div>
          <p className="truncate pl-4 text-[11.5px] text-subtle" title={w.sources.join(", ")}>
            Nguồn: {w.sources.length ? w.sources.join(", ") : "cả Kho"} · {w.limit} video/lần
          </p>
          {w.options.save_product && (w.options.shorts || w.options.fb_ngan || binhLuanBat(w.options)) && (
            <p className="truncate pl-4 text-[11.5px] text-muted" title="Tuỳ chọn đăng: bấm dòng để bật / tắt nhanh">
              {[w.options.shorts ? "Shorts" : "", w.options.fb_ngan ? `Facebook ${w.options.fb_ngan_phut ?? 15} phút đầu` : "", binhLuanBat(w.options) ? "bình luận link YouTube" : ""]
                .filter(Boolean)
                .join(" · ")}
            </p>
          )}
        </div>
        <div className="min-w-0">
          <OLich w={w} viec={viec} onLich={onLich} />
        </div>
        <div className="flex flex-wrap gap-x-3 text-[12px] text-muted">
          <span><b className="so text-fg">{w.stats.pending}</b> chờ</span>
          <span><b className="so text-fg">{w.stats.done}</b> xong</span>
          {/* `active` của server gộp đang chạy + tạm dừng + dựng xong chờ lưu thành phẩm: tách ra cho khỏi trông như "đang làm" khi máy rảnh */}
          {(w.stats.running ?? (w.stats.paused == null ? w.stats.active - w.stats.finishing : 0)) > 0 && (
            <span><b className="so text-run">{w.stats.running ?? w.stats.active - w.stats.finishing}</b> đang chạy</span>
          )}
          {w.stats.paused ? <span><b className="so text-warn">{w.stats.paused}</b> tạm dừng</span> : null}
          {w.stats.finishing ? (
            <span title="Đã dựng xong nhưng chưa lưu được thành phẩm vào Kho; lần chạy tới sẽ lưu trước khi làm video mới">
              <b className="so text-accent">{w.stats.finishing}</b> chờ lưu thành phẩm
            </span>
          ) : null}
          {w.stats.failed ? <span><b className="so text-err">{w.stats.failed}</b> lỗi</span> : null}
        </div>
        <div className="text-[12px] max-xl:col-span-2">
          {chay && w.tam_dung ? (
            <Badge tone="warn" dot pulse>Đang tạm dừng...</Badge>
          ) : chay ? (
            <Badge tone="run" dot pulse>Đang chạy {w.run!.items.filter((i) => i.status === "done").length}/{w.run!.items.length}</Badge>
          ) : w.tam_dung ? (
            <Badge tone="warn" dot title="Lịch tự chạy (việc lịch tầng Xử lý) không chạy quy trình này cho tới khi bấm Chạy tiếp">
              Tạm dừng từ {gio(w.tam_dung.luc)}
            </Badge>
          ) : w.cho ? (
            <Badge tone="idle">Trong hàng đợi</Badge>
          ) : lanCuoi ? (
            <span className={cn(lanCuoi.status === "error" || lanCuoi.failed ? "text-err" : "text-muted")}>
              {gio(lanCuoi.started_at)} · xong {lanCuoi.ok}{lanCuoi.failed ? ` · lỗi ${lanCuoi.failed}` : ""}
            </span>
          ) : (
            <span className="text-subtle">Chưa chạy</span>
          )}
        </div>
        {/* cột thao tác rộng cố định (không `auto`) để hàng tiêu đề và các hàng chia cột giống nhau */}
        <div className="flex flex-wrap items-center justify-end gap-1 max-xl:col-span-2 max-xl:justify-start" onClick={(e) => e.stopPropagation()}>
          {chay && (
            <Button
              size="xs"
              variant="subtle"
              icon={<Pause className="size-3" />}
              disabled={!!w.tam_dung}
              title="Tạm dừng video đang lồng tiếng (giữ phần đã làm), không nhận video mới và dừng lịch tự chạy cho tới khi bấm Chạy tiếp"
              onClick={() => lam(() => post(`/api/workflows/${enc(w.id)}/pause`), "Đã tạm dừng: video đang làm dừng ở bước hiện tại, phần đã làm được giữ lại")}
            >
              {w.tam_dung ? "Đang dừng..." : "Tạm dừng"}
            </Button>
          )}
          {chay || w.cho ? (
            <Button size="xs" variant="danger" icon={<Square className="size-3" />} onClick={async () => (await confirm({ title: `Huỷ lần chạy của «${w.name}»?`, body: "Video đang làm dở dừng ở bước hiện tại; phần đã làm được giữ lại để lần sau làm tiếp.", confirm: "Huỷ", danger: true })) && lam(() => del(`/api/workflows/${enc(w.id)}/run`), "Đã gửi lệnh huỷ")}>
              {w.run?.cancel && !w.tam_dung ? "Đang huỷ..." : "Huỷ"}
            </Button>
          ) : w.tam_dung ? (
            <Button
              size="xs"
              variant="primary"
              icon={<Play className="size-3" />}
              title="Chạy tiếp video đang dở bằng chính tác vụ cũ (giữ phần đã dịch, đã đọc giọng); lịch tự chạy hoạt động lại"
              onClick={() => lam(() => post(`/api/workflows/${enc(w.id)}/resume`), "Đã chạy tiếp (máy bận thì vào hàng đợi)")}
            >
              Chạy tiếp
            </Button>
          ) : (
            <Button size="xs" icon={<Play className="size-3" />} onClick={() => lam(() => post(`/api/workflows/${enc(w.id)}/run`, {}), "Đã bắt đầu chạy (máy bận thì vào hàng đợi)")}>
              Chạy
            </Button>
          )}
          <Button size="xs" variant="ghost" icon={<Pencil className="size-3" />} onClick={onSua}>
            Sửa
          </Button>
          <Button
            size="xs"
            variant="ghost"
            className="hover:bg-err/10 hover:text-err"
            icon={<Trash2 className="size-3" />}
            disabled={chay}
            title={chay ? "Quy trình đang chạy: bấm Huỷ trước khi xoá" : "Xoá quy trình"}
            onClick={xoa}
          >
            Xoá
          </Button>
        </div>
      </div>
      {mo && (
        <div className="border-t border-line px-4 pt-4">
          <TuyChonDang w={w} />
        </div>
      )}
      {mo && (
        <div className="grid grid-cols-1 gap-4 px-4 py-4 xl:grid-cols-2">
          <div className="space-y-3">
            {w.run && (
              <div>
                <div className="mb-1.5 flex items-center gap-2">
                  <span className="nhan-nho">Lần chạy {chay ? "hiện tại" : "gần nhất"}</span>
                  <span className="text-[11.5px] text-subtle">{ngayGio(w.run.started_at)} · {w.run.trigger === "auto" ? "theo lịch" : "bấm tay"}</span>
                </div>
                {w.run.stage && <p className="mb-1.5 text-[12px] text-run">{w.run.stage}</p>}
                {w.run.error && <ErrorBox error={w.run.error} className="mb-1.5" />}
                <KhoiChay r={w.run} />
              </div>
            )}
            <HangChoQt w={w} />
            <div className="flex flex-wrap gap-1.5">
              {w.source_info.map((s) => (
                <Tag key={s.key}>
                  {s.key}: {s.pending}/{s.total} chờ
                </Tag>
              ))}
            </div>
          </div>
          <div className="space-y-3">
            <div className="nhan-nho">Lịch sử chạy</div>
            {w.history.length ? (
              <ul className="divide-y divide-line rounded-lg border border-line">
                {w.history.slice(0, 10).map((h) => (
                  <li key={h.id} className="px-3 py-2 text-[12.5px]">
                    <div className="flex items-center gap-2">
                      <Dot tone={h.status === "running" ? "run" : h.status === "error" || h.failed ? "err" : "ok"} pulse={h.status === "running"} />
                      <span className="so">{ngayGio(h.started_at)}</span>
                      <Tag>{h.trigger === "auto" ? "lịch" : "tay"}</Tag>
                      <span className="text-muted">
                        xong {h.ok}{h.failed ? ` · lỗi ${h.failed}` : ""} / {h.items.length} video
                      </span>
                      <span className="so ml-auto text-subtle">{h.finished_at ? thoiLuong(h.finished_at - h.started_at, true) : ""}</span>
                    </div>
                    {h.error && <p className="mt-0.5 pl-4 text-[11.5px] text-err">{rutGon(h.error, 200)}</p>}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[12px] text-subtle">Chưa có lần chạy nào.</p>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}

function HopTao({ open, onClose, onTao }: { open: boolean; onClose: () => void; onTao: (id: string) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [loai, setLoai] = useState<"dub" | "original">("dub");
  const [ten, setTen] = useState("");
  const [dang, setDang] = useState(false);
  return (
    <Dialog
      open={open}
      onClose={onClose}
      size="sm"
      title="Tạo quy trình"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Huỷ
          </Button>
          <Button
            variant="primary"
            loading={dang}
            disabled={!ten.trim()}
            onClick={async () => {
              setDang(true);
              try {
                const w = await post<{ id: string }>("/api/workflows", { name: ten.trim(), options: tuyChonMoi(loai), sources: [], limit: 2, schedule: { enabled: false, mode: "interval", every_hours: 6 } });
                toast("Đã tạo quy trình; muốn tự chạy thì bật công tắc ở cột Lịch", "ok");
                qc.invalidateQueries({ queryKey: ["quy-trinh"] });
                setTen("");
                onClose();
                onTao(w.id);
              } catch (e) {
                toast(e instanceof Error ? e.message : String(e), "err");
              }
              setDang(false);
            }}
          >
            Tạo và sửa tiếp
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Loại">
          <Seg
            size="md"
            value={loai}
            onChange={setLoai}
            items={[
              { value: "dub", label: "Dịch & lồng tiếng" },
              { value: "original", label: "Reup nguyên bản" },
            ]}
          />
        </Field>
        <p className="text-[12px] text-muted">{loai === "dub" ? "Lấy lời gốc, dịch, lồng tiếng Việt, dựng video có phụ đề, lưu thành phẩm." : "Giữ video gốc, viết lại tên/mô tả bằng AI, lưu thành phẩm (ảnh bìa chọn ở việc đăng của tab Studio)."}</p>
        <Field label="Tên quy trình">
          <input className="o-nhap" autoFocus value={ten} maxLength={60} onChange={(e) => setTen(e.target.value)} placeholder={loai === "dub" ? "Ví dụ: Lồng tiếng phim ngắn" : "Ví dụ: Reup nguyên bản phim AI"} />
        </Field>
      </div>
    </Dialog>
  );
}

/** Danh sách quy trình trong tab "Xử lý video" của trang Việc lịch. Tham số URL (giữ nguyên `tang` của trang): `sua=<mã>` hoặc `ten=<tên>` mở hộp sửa
 * (Kho chỉ biết tên quy trình đã làm ra video: flow.by / product), `mo=<mã hoặc tên>` mở sẵn hàng của một quy trình (hàng chờ, lịch sử). */
export function DanhSachQuyTrinh() {
  const q = useQuyTrinh();
  const tangQ = useTang();
  const [sp, setSp] = useSearchParams();
  const [mo, setMo] = useState<string | null>(() => sp.get("mo"));
  const [tao, setTao] = useState(false);
  const [hopLich, setHopLich] = useState<{ viec?: ViecLich | null; mau?: MauViec } | null>(null);
  const ds = q.data?.workflows ?? [];
  const sua = ds.find((w) => w.id === sp.get("sua")) ?? (sp.get("ten") ? ds.find((w) => w.name === sp.get("ten")) : null) ?? null;
  const datSua = (id: string | null) =>
    setSp(
      (cu) => {
        const s = new URLSearchParams(cu);
        s.delete("ten");
        if (id) s.set("sua", id);
        else s.delete("sua");
        return s;
      },
      { replace: true },
    );
  // lịch tự chạy của từng quy trình = việc «Chạy quy trình» của tầng Xử lý trỏ tới nó
  const viecXuLy = (tangQ.data?.find((t) => t.tang === "xu_ly")?.viec ?? []).map((v) => ({ ...v, tang: "xu_ly" as const }));
  const viecCua = (w: Qt) => viecXuLy.filter((v) => v.loai === "chay_quy_trinh" && v.tham_so?.workflow_id === w.id);
  const datLich = (w: Qt, v: ViecLich | null) =>
    setHopLich(v ? { viec: v } : { mau: { loai: "chay_quy_trinh", ten: tenViec(w.name, NHAN_CHE_DO[w.options.mode] ?? ""), bat: true, tham_so: { workflow_id: w.id, giu_thanh_pham: 0 } } });
  const moHang = (w: Qt) => mo === w.id || mo === w.name;
  return (
    <Card className="mb-5">
      <CardHeader
        icon={<Workflow className="size-4" />}
        title="Quy trình"
        goiY="Mỗi quy trình xử lý video chưa xử lý trong Kho theo bộ tuỳ chọn riêng và lưu thành phẩm; lịch tự chạy là việc lịch «Chạy quy trình» của nó. Máy chạy một quy trình một lúc, còn lại xếp hàng."
        actions={
          <Button variant="secondary" size="sm" icon={<Plus className="size-3.5" />} onClick={() => setTao(true)}>
            Tạo quy trình
          </Button>
        }
      />
      <div className="p-4">
        {q.data && (!q.data.ready.editor || !q.data.ready.tts) && <ErrorBox className="mb-4" error={`Máy chưa sẵn sàng xử lý: ${!q.data.ready.editor ? "chưa có ffmpeg" : ""}${!q.data.ready.tts ? " chưa cài giọng đọc edge-tts" : ""}`} />}
        {q.isPending ? (
          <SkeletonRows n={5} />
        ) : q.isError && !q.data ? (
          <ErrorBox error={q.error} onRetry={() => q.refetch()} />
        ) : !ds.length ? (
          <Empty title="Chưa có quy trình nào">Bấm «Tạo quy trình» để bắt đầu.</Empty>
        ) : (
          <div className="space-y-3">
            <div className="hidden grid-cols-[minmax(240px,1.4fr)_minmax(0,1fr)_minmax(0,0.9fr)_150px_300px] gap-4 px-4 xl:grid">
              {["Quy trình", "Lịch tự chạy", "Video", "Lần chạy", ""].map((h) => (
                <span key={h} className="nhan-nho">
                  {h}
                </span>
              ))}
            </div>
            {ds.map((w) => (
              <HangQt
                key={w.id}
                w={w}
                mo={moHang(w)}
                onMo={() => setMo(moHang(w) ? null : w.id)}
                onSua={() => datSua(w.id)}
                viec={viecCua(w)}
                onLich={(v) => datLich(w, v)}
              />
            ))}
          </div>
        )}
      </div>
      <HopTao open={tao} onClose={() => setTao(false)} onTao={(id) => datSua(id)} />
      <SuaQuyTrinh w={sua} onClose={() => datSua(null)} />
      <HopThoaiViec open={!!hopLich} onClose={() => setHopLich(null)} tang="xu_ly" viec={hopLich?.viec} mau={hopLich?.mau} />
    </Card>
  );
}

/** /quy-trinh (trang "Cấu hình quy trình" cũ, link cũ và link do server gợi ý `schedule.html?wf=`): chuyển sang tab Xử lý video của Việc lịch. */
export function QuyTrinh() {
  const [sp] = useSearchParams();
  const s = new URLSearchParams({ tang: "xu_ly" });
  for (const k of ["sua", "ten", "mo"]) {
    const v = sp.get(k);
    if (v) s.set(k, v);
  }
  if (sp.get("wf") && !s.get("mo")) s.set("mo", sp.get("wf")!);
  return <Navigate to={`/lich?${s}`} replace />;
}
