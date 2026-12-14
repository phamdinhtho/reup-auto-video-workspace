// Kho → Dọn dẹp, làm lại 14/12/2026 (người dùng: "tôi cần tính năng dễ sử dụng"): MỘT danh sách, MỘT nút. Từ trên xuống:
// 1. `DonMotLan`: thứ dọn được mà không mất gì chưa đăng, chọn sẵn hết: video đã đăng đủ (trước là tab «Chờ dọn»), tác vụ còn lại của video đã loại bỏ,
//    file gốc của video đã đăng. Nguồn và số trên tab đều từ `useCanDon`.
// 2. `FileSot`: file không video nào dùng (GET /api/library/file-sot). Có thể là thành phẩm CHƯA ĐĂNG nên KHÔNG chọn sẵn, KHÔNG có "Chọn tất cả"; trống thì ẩn.
// 3. "Nâng cao" (đóng sẵn): file gốc của video CHƯA đăng, và file AutoReup tự tạo (/api/data/*). Nút xoá hàng loạt ở đây xoá cả bản dựng chưa đăng nên đừng đưa ra ngoài.
//    Xoá mô hình nhận dạng giọng nói phải gõ đúng tên (tải lại rất nặng và cần mạng).
import { useState } from "react";
import { Link } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, CircleCheck, FileQuestion, HardDrive, PackageOpen, Trash2 } from "lucide-react";
import { useTang } from "@/api/queries";
import type { TrangKho } from "@/api/types";
import { del, enc, get, post } from "@/lib/api";
import { cn } from "@/lib/cn";
import { dungLuong, gio, ngayGio, so } from "@/lib/format";
import { Badge, Button, Card, CardHeader, ErrorBox, SkeletonRows } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";

interface GoiYDon {
  id: string;
  title: string;
  platform: string;
  channel: string;
  size: number;
  added_at: string;
  reason: string;
  posted: boolean;
  products: number;
}
interface MucDuLieu {
  group: "job" | "upload" | "tmp" | "model" | "logo" | string;
  id: string;
  label: string;
  kind?: string;
  status?: string;
  created?: number;
  size: number;
}
interface DungLuongDuLieu {
  jobs: number;
  uploads: number;
  tmp: number;
  models: number;
  logo: number;
  job_count: number;
  running: number;
  entries: MucDuLieu[];
}
interface DonLoaiBo {
  id: string;
  title: string;
  channel: string;
  platform: string;
  at?: string | null;
  size: number;
  jobs: { id: string; status: string; size: number }[];
}
interface FileSotTep {
  tep: string;
  bytes: number;
  giai_phong: number;
  sua_luc: number;
  cho_xoa: boolean;
  video: { id: string; title: string; ly_do: string } | null;
}
interface FileSotKq {
  tep: FileSotTep[];
  bytes: number;
  giai_phong: number;
  cho_xoa: number;
}
const NHOM: [string, string][] = [
  ["job", "Tác vụ (mp3, phụ đề, video lồng tiếng / chỉnh sửa)"],
  ["upload", "File tải lên"],
  ["tmp", "File tạm"],
  ["model", "Mô hình nhận dạng giọng nói"],
  ["logo", "Logo"],
];
const TT_VIEC: Record<string, string> = { queued: "đang chờ", running: "đang chạy", done: "xong", error: "lỗi", paused: "tạm dừng" };
const HAU_QUA_MO_HINH = (size: number) =>
  `Video không có phụ đề sẽ KHÔNG lồng tiếng được (kể cả quy trình theo lịch). Không nhận diện được ngôn ngữ, không tạo được phụ đề từ giọng nói. Muốn dùng lại phải tải về ~${dungLuong(size)} và cần mạng. Không khôi phục được.`;

/** File gốc của video có thành phẩm nhưng CHƯA đăng: chỉ ở «Nâng cao» vì xoá rồi thì muốn làm lại phải tải lại. Đã đăng thì nằm ở `DonMotLan`. */
function DonFileGoc() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [ban, setBan] = useState(false);
  const q = useQuery({
    queryKey: ["kho-don", "chua-dang"],
    queryFn: ({ signal }) => get<{ items: GoiYDon[] }>("/api/library/cleanup?unposted=true", signal).then((d) => (d.items ?? []).filter((c) => !c.posted)),
  });
  const ds = q.data ?? [];
  const daChon = ds.filter((c) => chon.has(c.id));
  const tong = ds.reduce((n, c) => n + c.size, 0);
  const don = async () => {
    if (!daChon.length) return;
    const ok = await confirm({
      title: "Dọn file gốc?",
      body:
        `Dọn file gốc của ${daChon.length} video, lấy lại khoảng ${dungLuong(daChon.reduce((n, c) => n + c.size, 0))}? ` +
        "Các video này CHƯA đăng. " +
        "Thành phẩm không bị đụng tới. Hồ sơ video vẫn giữ nên quét kênh sau không tải lại; muốn xử lý lại video nào thì phải xoá mục đó rồi lưu lại từ link. Không khôi phục được file gốc.",
      confirm: "Dọn file gốc",
      danger: true,
    });
    if (!ok) return;
    setBan(true);
    try {
      const d = await post<{ archived: number; freed: number; skipped: unknown[] }>("/api/library/cleanup", { item_ids: daChon.map((c) => c.id), unposted: true });
      toast(`Đã dọn ${d.archived} video, lấy lại ${dungLuong(d.freed)}${d.skipped?.length ? ` (${d.skipped.length} video không còn đủ điều kiện nên giữ nguyên)` : ""}`, "ok");
      setChon(new Set());
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setBan(false);
    for (const k of ["kho-don", "kho", "quan-tri"]) qc.invalidateQueries({ queryKey: [k] });
  };
  return (
    <Card>
      <CardHeader
        icon={<PackageOpen className="size-4" />}
        title="File gốc của video chưa đăng"
        sub={ds.length ? `${so(ds.length)} video · ${dungLuong(tong)}` : undefined}
        goiY="Video đã có thành phẩm nhưng chưa đăng. Dọn thì chỉ xoá file tải về, thành phẩm vẫn còn."
      />
      {q.isPending ? (
        <SkeletonRows n={4} className="p-4" />
      ) : q.isError ? (
        <ErrorBox className="m-4" error={q.error} onRetry={() => q.refetch()} />
      ) : !ds.length ? (
        <p className="px-4 py-3 text-[12.5px] text-subtle">Không có.</p>
      ) : (
        <>
          <div className="flex items-center gap-2 border-b border-line px-4 py-2 text-[12.5px]">
            <Button size="xs" variant="ghost" onClick={() => setChon(daChon.length === ds.length ? new Set() : new Set(ds.map((c) => c.id)))}>
              {daChon.length === ds.length ? "Bỏ chọn tất cả" : "Chọn tất cả"}
            </Button>
            {daChon.length > 0 && <span className="text-muted">Đã chọn {daChon.length}: {dungLuong(daChon.reduce((n, c) => n + c.size, 0))}</span>}
            <Button size="xs" variant="danger" className="ml-auto" loading={ban} disabled={!daChon.length} onClick={don}>
              Dọn file gốc
            </Button>
          </div>
          <ul className="max-h-[420px] divide-y divide-line overflow-y-auto">
            {ds.map((c) => (
              <li key={c.id}>
                <label className="flex cursor-pointer items-center gap-3 px-4 py-2 text-[12.5px] hover:bg-surface-2/60">
                  <input
                    type="checkbox"
                    className="accent-[var(--btn)]"
                    checked={chon.has(c.id)}
                    onChange={(e) => {
                      const x = new Set(chon);
                      if (e.target.checked) x.add(c.id);
                      else x.delete(c.id);
                      setChon(x);
                    }}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{c.title || "(Không có tiêu đề)"}</span>
                    <span className="block truncate text-[11.5px] text-subtle">
                      {c.platform}
                      {c.channel ? ` · ${c.channel}` : ""} · {c.reason}
                    </span>
                  </span>
                  <b className="so w-20 text-right">{dungLuong(c.size)}</b>
                </label>
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}

function FileDaTao() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [moRong, setMoRong] = useState<Record<string, boolean>>({});
  const [ban, setBan] = useState("");
  // duyệt cả thư mục dữ liệu mất vài giây: chỉ hỏi khi mở khu Dọn dẹp, không tự làm mới
  const q = useQuery({ queryKey: ["du-lieu-tao"], queryFn: ({ signal }) => get<DungLuongDuLieu>("/api/data/usage", signal), staleTime: 60_000 });
  const u = q.data;
  const lamMoi = () => qc.invalidateQueries({ queryKey: ["du-lieu-tao"] });

  const xoaMuc = async (e: MucDuLieu) => {
    const ok =
      e.group === "model"
        ? await confirm({ title: `Xoá mô hình nhận dạng giọng nói (${dungLuong(e.size)})?`, body: HAU_QUA_MO_HINH(e.size), confirm: "Xoá mô hình", danger: true, typeToConfirm: e.label || e.id })
        : await confirm({ title: "Xoá dữ liệu?", body: `Xoá "${e.label || e.id}" (${dungLuong(e.size)})? Không khôi phục được.`, confirm: e.status === "queued" || e.status === "running" ? "Dừng & xoá" : "Xoá", danger: true });
    if (!ok) return;
    setBan(`${e.group}/${e.id}`);
    try {
      await del(`/api/data/items/${enc(e.group)}/${enc(e.id)}`);
      toast("Đã xoá", "ok");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Không xoá được, thử lại sau", "err");
    }
    setBan("");
    lamMoi();
  };
  const xoaHet = async (tatCa: boolean) => {
    if (!u) return;
    const moHinh = u.entries.filter((x) => x.group === "model");
    const ok =
      tatCa && u.models
        ? await confirm({
            title: "Xoá TOÀN BỘ dữ liệu, gồm cả mô hình nhận dạng giọng nói?",
            body: `Xoá file đã tạo, mô hình nhận dạng giọng nói (${dungLuong(u.models)}) và logo. ${HAU_QUA_MO_HINH(u.models)}`,
            confirm: "Xoá tất cả",
            danger: true,
            typeToConfirm: moHinh.length === 1 ? moHinh[0].label || moHinh[0].id : "XOÁ TẤT CẢ",
          })
        : await confirm({
            title: "Xoá dữ liệu?",
            body: tatCa ? "Xoá TOÀN BỘ dữ liệu (file đã tạo, logo)? Không khôi phục được." : `Xoá toàn bộ file đã tạo (${dungLuong(u.jobs + u.uploads + u.tmp)}: mp3, phụ đề, video lồng tiếng, file tải lên, file tạm), kể cả bản dựng của video CHƯA đăng? Tác vụ đang chạy được bỏ qua. Không khôi phục được.`,
            confirm: "Xoá",
            danger: true,
          });
    if (!ok) return;
    setBan(tatCa ? "het" : "tao");
    try {
      const d = await del<{ skipped?: number }>(`/api/data/generated${tatCa ? "?everything=true" : ""}`);
      toast(d?.skipped ? `Đã xoá. Bỏ qua ${d.skipped} tác vụ đang chạy (hãy huỷ rồi xoá lại)` : "Đã xoá", "ok");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Không xoá được, thử lại sau", "err");
    }
    setBan("");
    lamMoi();
  };

  return (
    <Card>
      <CardHeader
        icon={<HardDrive className="size-4" />}
        title="File AutoReup tự tạo"
        goiY="Tác vụ lồng tiếng / chỉnh sửa, file tải lên, file tạm, mô hình giọng nói, logo. Không đụng tới Kho video."
        actions={
          u && (
            <div className="flex gap-1.5">
              <Button size="xs" variant="danger" loading={ban === "tao"} disabled={!u.entries.some((e) => ["job", "upload", "tmp"].includes(e.group))} onClick={() => xoaHet(false)}>
                Xoá file đã tạo
              </Button>
              <Button size="xs" variant="danger" loading={ban === "het"} disabled={!u.entries.length} onClick={() => xoaHet(true)}>
                Xoá tất cả
              </Button>
            </div>
          )
        }
      />
      {q.isPending ? (
        <SkeletonRows n={5} className="p-4" />
      ) : q.isError || !u ? (
        <ErrorBox className="m-4" error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <div className="space-y-4 p-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[
              ["Tác vụ", u.jobs, `${so(u.job_count)} tác vụ${u.running ? ` · ${u.running} đang chạy` : ""}`],
              ["File tải lên + tạm", u.uploads + u.tmp, ""],
              ["Mô hình giọng nói", u.models, "cần để nhận dạng giọng nói"],
              ["Logo", u.logo, ""],
            ].map(([t, b, ghi]) => (
              <div key={String(t)} className="rounded-lg border border-line bg-surface-2 px-3 py-2.5">
                <div className="text-[11.5px] text-subtle">{t}</div>
                <div className="so text-[18px] font-semibold">{dungLuong(b as number)}</div>
                {ghi && <div className="text-[11px] text-subtle">{ghi}</div>}
              </div>
            ))}
          </div>
          {NHOM.map(([g, ten]) => {
            const ds = u.entries.filter((e) => e.group === g).sort((a, b) => b.size - a.size);
            if (!ds.length) return null;
            const hien = moRong[g] ? ds : ds.slice(0, 12);
            return (
              <div key={g}>
                <div className="mb-1 flex items-center gap-2">
                  <h4 className="nhan-nho">{ten}</h4>
                  <span className="text-[11.5px] text-subtle">
                    {ds.length} mục · {dungLuong(ds.reduce((n, e) => n + e.size, 0))}
                  </span>
                </div>
                {g === "model" && <p className="mb-1 text-[11.5px] text-warn">Cần để nhận dạng giọng nói (video không có phụ đề, nhận diện ngôn ngữ, quy trình theo lịch). Xoá thì phải tải lại và cần mạng.</p>}
                <ul className="divide-y divide-line rounded-lg border border-line">
                  {hien.map((e) => (
                    <li key={e.id} className="flex items-center gap-3 px-3 py-1.5 text-[12.5px]">
                      <span className="min-w-0 flex-1">
                        <span className="block truncate">{e.label || "(không tên)"}</span>
                        <span className="block text-[11px] text-subtle">{[e.kind, e.status && (TT_VIEC[e.status] || e.status), e.created ? ngayGio(e.created) : ""].filter(Boolean).join(" · ")}</span>
                      </span>
                      <b className="so w-20 text-right">{dungLuong(e.size)}</b>
                      <Button size="xs" variant="ghost" icon={<Trash2 className="size-3.5" />} loading={ban === `${e.group}/${e.id}`} onClick={() => xoaMuc(e)}>
                        {e.status === "queued" || e.status === "running" ? "Dừng & xoá" : g === "model" ? "Xoá mô hình" : "Xoá"}
                      </Button>
                    </li>
                  ))}
                </ul>
                {ds.length > 12 && (
                  <Button size="xs" variant="ghost" className="mt-1" onClick={() => setMoRong({ ...moRong, [g]: !moRong[g] })}>
                    {moRong[g] ? "Thu gọn" : `Xem cả ${ds.length} mục`}
                  </Button>
                )}
              </div>
            );
          })}
          {!u.entries.length && <p className="text-[12.5px] text-subtle">Chưa có dữ liệu nào.</p>}
        </div>
      )}
    </Card>
  );
}

function FileSot() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [ban, setBan] = useState(false);
  // duyệt cả thư mục Kho: chỉ hỏi khi mở khu Dọn dẹp, không tự làm mới
  const q = useQuery({ queryKey: ["kho-file-sot"], queryFn: ({ signal }) => get<FileSotKq>("/api/library/file-sot", signal), staleTime: 60_000 });
  const ds = q.data?.tep ?? [];
  const daChon = ds.filter((t) => chon.has(t.tep));
  if (!q.isError && !ds.length) return null;
  const xoa = async () => {
    const ok = await confirm({
      title: `Xoá ${daChon.length} file sót?`,
      body: (
        <>
          <p>
            Lấy lại khoảng {dungLuong(daChon.reduce((n, t) => n + t.giai_phong, 0))}. Không khôi phục được. Các file này có thể là thành phẩm CHƯA ĐĂNG: chỉ xoá file bạn chắc đã
            đăng hoặc không cần nữa.
          </p>
          <ul className="mt-2 max-h-48 list-disc space-y-0.5 overflow-y-auto pl-4 text-[12px] text-muted">
            {daChon.map((t) => (
              <li key={t.tep} className="break-words">
                {t.tep}
              </li>
            ))}
          </ul>
        </>
      ),
      confirm: "Xoá file",
      danger: true,
    });
    if (!ok) return;
    setBan(true);
    try {
      const r = await post<{ xoa: number; giai_phong: number; bo_qua: { tep: string; ly_do: string }[] }>("/api/library/file-sot/xoa", { tep: daChon.map((t) => t.tep) });
      toast(`Đã xoá ${r.xoa} file, lấy lại ${dungLuong(r.giai_phong)}`, "ok");
      if (r.bo_qua.length) toast(`${r.bo_qua.length} file chưa xoá. ${r.bo_qua[0].ly_do}`, "err");
      setChon(new Set());
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setBan(false);
    for (const k of ["kho-file-sot", "quan-tri"]) qc.invalidateQueries({ queryKey: [k] });
  };
  return (
    <Card>
      <CardHeader
        icon={<FileQuestion className="size-4" />}
        title="File lạ, cần bạn xem"
        goiY="File hình / tiếng nằm trong thư mục Kho mà không video nào dùng, thường do lúc dọn file đang được chương trình khác mở. AutoReup không tự xoá vì có thể là thành phẩm chưa đăng."
        sub={q.data && `${so(ds.length)} file · ${dungLuong(q.data.bytes)}${q.data.cho_xoa ? ` · ${so(q.data.cho_xoa)} file đang chờ tự xoá lại` : ""}`}
        actions={
          ds.length > 0 && (
            <Button size="xs" variant="danger" loading={ban} disabled={!daChon.length} onClick={xoa}>
              Xoá {daChon.length ? `${daChon.length} file đã chọn` : "file đã chọn"}
            </Button>
          )
        }
      />
      {q.isError ? (
        <ErrorBox className="m-4" error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <ul className="max-h-[420px] divide-y divide-line overflow-y-auto">
          {ds.map((t) => (
            <li key={t.tep}>
              <label className="flex cursor-pointer items-center gap-3 px-4 py-2 text-[12.5px] hover:bg-surface-2/60">
                <input
                  type="checkbox"
                  className="accent-[var(--btn)]"
                  checked={chon.has(t.tep)}
                  onChange={(e) => {
                    const x = new Set(chon);
                    if (e.target.checked) x.add(t.tep);
                    else x.delete(t.tep);
                    setChon(x);
                  }}
                />
                <span className="min-w-0 flex-1" title={t.tep}>
                  <span className="block truncate font-medium">{t.tep.split("/").pop()}</span>
                  <span className="block truncate text-[11.5px] text-subtle">
                    {t.tep.split("/").slice(0, -1).join(" / ")} · {ngayGio(t.sua_luc)}
                    {t.video ? ` · Kho ghi: ${t.video.ly_do || "đã dọn"}` : ""}
                    {t.giai_phong ? "" : " · còn bản khác, xoá chưa lấy lại chỗ"}
                  </span>
                </span>
                {t.cho_xoa && <Badge tone="idle">chờ tự xoá</Badge>}
                <b className="so w-20 text-right">{dungLuong(t.bytes)}</b>
              </label>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

interface MucDon {
  id: string;
  ten: string;
  phu: string;
  size: number;
}
type MaNhom = "du" | "loai" | "goc";
interface NhomDon {
  ma: MaNhom;
  ten: string;
  moTa: string;
  ds: MucDon[];
}

/** Thứ dọn được mà không mất gì chưa đăng, theo ba nhóm. Cũng là nguồn của số trên tab Dọn dẹp. */
export function useCanDon() {
  const moi = { refetchInterval: 60_000 };
  // «đã đăng đủ» do SERVER quyết (tab=cho_don: lần kiểm gần nhất thấy mọi thành phẩm có bài); cleanup-completed cho dung lượng của cả cụm
  const duQ = useQuery({ queryKey: ["kho-ht-cum", "cho_don"], queryFn: ({ signal }) => get<TrangKho>("/api/library?tab=cho_don&limit=300", signal), ...moi });
  const cumQ = useQuery({
    queryKey: ["kho-don-hoan-thanh"],
    queryFn: ({ signal }) => get<{ count: number; products: number; bytes: number; items: { id: string; title: string; size: number; products: number }[] }>("/api/library/cleanup-completed", signal),
    ...moi,
  });
  const loaiQ = useQuery({ queryKey: ["kho-don-loai-bo"], queryFn: ({ signal }) => get<{ items: DonLoaiBo[]; bytes: number }>("/api/library/cleanup-excluded", signal), ...moi });
  const gocQ = useQuery({ queryKey: ["kho-don", "da-dang"], queryFn: ({ signal }) => get<{ items: GoiYDon[] }>("/api/library/cleanup?unposted=false", signal), ...moi });
  const maDu = new Set((duQ.data?.items ?? []).map((m) => (m.product && m.source_id ? m.source_id : m.id)));
  const nhom: NhomDon[] = [
    {
      ma: "du",
      ten: "Video đã đăng đủ",
      moTa: "Đã thấy bài trên mọi nền tảng. Xoá file video, giữ link.",
      ds: (cumQ.data?.items ?? []).filter((c) => maDu.has(c.id)).map((c) => ({ id: c.id, ten: c.title, phu: `${so(c.products)} thành phẩm`, size: c.size })),
    },
    {
      ma: "loai",
      ten: "Video đã loại bỏ",
      moTa: "Xoá phần lồng tiếng còn lại, giữ link.",
      ds: (loaiQ.data?.items ?? []).map((v) => ({ id: v.id, ten: v.title, phu: [v.platform, v.channel].filter(Boolean).join(" · "), size: v.size })),
    },
    {
      ma: "goc",
      ten: "File gốc của video đã đăng",
      moTa: "Chỉ xoá file tải về, thành phẩm vẫn còn.",
      ds: (gocQ.data?.items ?? []).filter((c) => !maDu.has(c.id)).map((c) => ({ id: c.id, ten: c.title, phu: [c.platform, c.channel].filter(Boolean).join(" · "), size: c.size })),
    },
  ];
  const ds = [duQ, cumQ, loaiQ, gocQ];
  return { nhom, so: nhom.reduce((n, x) => n + x.ds.length, 0), dangDoc: ds.some((q) => q.isPending), loi: ds.find((q) => q.isError), docLai: () => ds.forEach((q) => q.refetch()) };
}

const tongDon = (ds: MucDon[]) => ds.reduce((n, m) => n + (m.size || 0), 0);

/** Câu trạng thái của việc lịch tự dọn: người dùng cần biết có phải tự bấm không. */
function TuDon() {
  const tang = useTang();
  const viec = (tang.data?.find((x) => x.tang === "luu_tru")?.viec ?? []).filter((v) => v.loai === "don_hoan_thanh" && v.bat);
  if (!tang.data) return null;
  if (!viec.length)
    return (
      <>
        Tự động dọn đang tắt.{" "}
        <Link to="/lich?tang=luu_tru" className="underline hover:text-fg">
          Bật ở Việc lịch
        </Link>
      </>
    );
  const ngay = Math.min(...viec.map((v) => Number(v.tham_so.so_ngay ?? 1)));
  const toi = viec.reduce<number | null>((n, v) => (v.lan_toi != null && (n == null || v.lan_toi < n) ? v.lan_toi : n), null);
  return <>Video đã đăng đủ được tự dọn sau {so(ngay)} ngày{toi ? `, lần tới ${gio(toi)}` : ""}.</>;
}

function DonMotLan() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const { nhom, dangDoc, loi, docLai } = useCanDon();
  const [bo, setBo] = useState<Set<string>>(new Set());       // mục người dùng BỎ chọn ("nhóm/mã"): mặc định chọn hết
  const [mo, setMo] = useState<MaNhom | null>(null);
  const [ban, setBan] = useState(false);
  const chonCua = (n: NhomDon) => n.ds.filter((m) => !bo.has(`${n.ma}/${m.id}`));
  const co = nhom.filter((n) => n.ds.length);
  const chon = co.map((n) => ({ ...n, ds: chonCua(n) })).filter((n) => n.ds.length);
  const soChon = chon.reduce((n, x) => n + x.ds.length, 0);
  const byte = chon.reduce((n, x) => n + tongDon(x.ds), 0);
  const dat = (khoa: string[], on: boolean) => {
    const x = new Set(bo);
    for (const k of khoa) if (on) x.delete(k); else x.add(k);
    setBo(x);
  };
  const don = async () => {
    const ok = await confirm({
      title: `Dọn ${dungLuong(byte)}?`,
      body: (
        <>
          <ul className="list-disc space-y-0.5 pl-4">
            {chon.map((n) => (
              <li key={n.ma}>
                {n.ten}: {so(n.ds.length)} video. {n.moTa}
              </li>
            ))}
          </ul>
          <p className="mt-2">Không khôi phục được.</p>
        </>
      ),
      confirm: "Dọn",
      danger: true,
    });
    if (!ok) return;
    setBan(true);
    let freed = 0;
    const giu: string[] = [];
    for (const n of chon) {
      try {
        for (let i = 0; i < n.ds.length; i += 400) {
          const item_ids = n.ds.slice(i, i + 400).map((m) => m.id);
          if (n.ma === "du") {
            const r = await post<{ freed: number; chua_dang_du?: { title: string; ly_do: string }[] }>("/api/library/cleanup-completed", { item_ids });
            freed += r.freed || 0;
            giu.push(...(r.chua_dang_du ?? []).map((x) => `${x.title}: ${x.ly_do}`));
          } else if (n.ma === "loai") freed += (await post<{ freed: number }>("/api/library/cleanup-excluded", { item_ids })).freed || 0;
          else freed += (await post<{ freed: number }>("/api/library/cleanup", { item_ids, unposted: false })).freed || 0;
        }
      } catch (e) {
        giu.push(`${n.ten}: ${e instanceof Error ? e.message : String(e)}`);      // nhóm này lỗi thì vẫn dọn nhóm sau
      }
    }
    toast(`Đã dọn, lấy lại ${dungLuong(freed)}`, "ok");
    if (giu.length) toast(`Chưa dọn được ${giu.length} mục. ${giu[0]}`, "err");
    setBan(false);
    setBo(new Set());
    for (const k of ["kho", "kho-ht-cum", "kho-don-hoan-thanh", "kho-don-loai-bo", "kho-don", "du-lieu-tao", "tang", "ket-qua", "quan-tri", "gioi-han-kho"]) qc.invalidateQueries({ queryKey: [k] });
  };
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-3 px-4 py-4">
        {!dangDoc && !loi && !co.length && <CircleCheck className="size-6 text-ok" />}
        <div className="min-w-0 flex-1 basis-48">
          <h3 className="text-[16px] font-semibold">{dangDoc ? "Đang xem có gì dọn được..." : co.length ? `Dọn được ${dungLuong(co.reduce((n, x) => n + tongDon(x.ds), 0))}` : loi ? "Chưa đọc được hết" : "Không có gì cần dọn"}</h3>
          <p className="text-[12px] text-subtle">
            <TuDon />
          </p>
        </div>
        {co.length > 0 && (
          <Button variant="danger" size="md" icon={<Trash2 className="size-4" />} loading={ban} disabled={!soChon} onClick={don}>
            {soChon ? `Dọn ${dungLuong(byte)}` : "Chưa chọn gì"}
          </Button>
        )}
      </div>
      {loi && <ErrorBox className="mx-4 mb-4" error={loi.error} onRetry={docLai} />}
      {co.length > 0 && (
        <ul className="divide-y divide-line border-t border-line">
          {co.map((n) => {
            const daChon = chonCua(n);
            const khoa = n.ds.map((m) => `${n.ma}/${m.id}`);
            const dangMo = mo === n.ma;
            return (
              <li key={n.ma}>
                <div className="flex items-center gap-3 px-4 py-3">
                  <input
                    type="checkbox"
                    className="size-4 accent-[var(--btn)]"
                    aria-label={`Chọn ${n.ten}`}
                    checked={daChon.length === n.ds.length}
                    ref={(e) => {
                      if (e) e.indeterminate = daChon.length > 0 && daChon.length < n.ds.length;
                    }}
                    onChange={(e) => dat(khoa, e.target.checked)}
                  />
                  <button type="button" className="flex min-w-0 flex-1 items-center gap-3 text-left" aria-expanded={dangMo} onClick={() => setMo(dangMo ? null : n.ma)}>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13.5px] font-medium">
                        {n.ten} <span className="font-normal text-subtle">({daChon.length < n.ds.length ? `${so(daChon.length)}/` : ""}{so(n.ds.length)})</span>
                      </span>
                      <span className="block text-[12px] text-subtle">{n.moTa}</span>
                    </span>
                    <b className="so shrink-0 text-right">{dungLuong(tongDon(n.ds))}</b>
                    <ChevronRight className={cn("size-4 shrink-0 text-subtle transition-transform", dangMo && "rotate-90")} />
                  </button>
                </div>
                {dangMo && (
                  <ul className="max-h-[420px] divide-y divide-line overflow-y-auto border-t border-line bg-surface-2/40">
                    {n.ds.map((m) => (
                      <li key={m.id}>
                        <label className="flex cursor-pointer items-center gap-3 py-2 pr-4 pl-11 text-[12.5px] hover:bg-surface-2">
                          <input type="checkbox" className="accent-[var(--btn)]" checked={!bo.has(`${n.ma}/${m.id}`)} onChange={(e) => dat([`${n.ma}/${m.id}`], e.target.checked)} />
                          <span className="min-w-0 flex-1" title={m.ten}>
                            <span className="block truncate">{m.ten || "(Không có tiêu đề)"}</span>
                            {m.phu && <span className="block truncate text-[11.5px] text-subtle">{m.phu}</span>}
                          </span>
                          <b className="so shrink-0 text-right">{dungLuong(m.size)}</b>
                        </label>
                      </li>
                    ))}
                    {n.ma === "du" && (
                      <li className="py-2 pr-4 pl-11 text-[12px]">
                        <Link to="/kho?tab=cho_don" className="text-muted underline hover:text-fg">
                          Xem video và bài đã đăng
                        </Link>
                      </li>
                    )}
                  </ul>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export function DonDep() {
  const [nangCao, setNangCao] = useState(false);
  return (
    <div className="max-w-4xl space-y-4">
      <DonMotLan />
      <FileSot />
      <div>
        <button type="button" className="flex items-center gap-1.5 py-1 text-[12.5px] text-muted hover:text-fg" aria-expanded={nangCao} onClick={() => setNangCao(!nangCao)}>
          <ChevronRight className={cn("size-4 transition-transform", nangCao && "rotate-90")} />
          Nâng cao: file của video chưa đăng, tác vụ, mô hình giọng nói
        </button>
        {nangCao && (
          <div className="mt-2 space-y-4">
            <DonFileGoc />
            <FileDaTao />
          </div>
        )}
      </div>
    </div>
  );
}
