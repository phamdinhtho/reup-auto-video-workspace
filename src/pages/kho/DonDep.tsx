// Kho → Dọn dẹp: bốn việc lấy lại dung lượng ổ đĩa. Việc 1 và 2 port pages/library/cleanup.js và features/data-files.js.
// 1. Dọn file gốc của video đã xử lý xong và có thành phẩm (GET/POST /api/library/cleanup): xoá file video/tiếng gốc, GIỮ hồ sơ
//    để quét kênh sau không tải lại; thành phẩm không bị đụng.
// 2. File AutoReup tự tạo (GET /api/data/usage, DELETE /api/data/items/{nhóm}/{mã}, DELETE /api/data/generated[?everything=true]):
//    tác vụ lồng tiếng / chỉnh sửa, file tải lên, file tạm, mô hình nhận dạng giọng nói, logo. KHÔNG đụng tới Kho video.
//    Xoá mô hình nhận dạng giọng nói phải gõ đúng tên (tải lại rất nặng và cần mạng).
// 3. File sót trong Kho (GET /api/library/file-sot, POST /api/library/file-sot/xoa, 14/12/2026): file không video nào dùng. Có thể là
//    thành phẩm CHƯA ĐĂNG nên KHÔNG có nút "Chọn tất cả": người dùng xem tên rồi chọn từng file.
// 4. Video đã loại bỏ (GET/POST /api/library/cleanup-excluded, 14/12/2026): tác vụ lồng tiếng còn lại của chúng. Người dùng đã nói không cần
//    nên có "Chọn tất cả"; hồ sơ link giữ nguyên. Không có gì để dọn thì ẩn cả thẻ.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, FileQuestion, HardDrive, PackageOpen, Trash2 } from "lucide-react";
import { del, enc, get, post } from "@/lib/api";
import { dungLuong, ngayGio, so } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Empty, ErrorBox, SkeletonRows, Switch } from "@/components/ui/core";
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

function DonFileGoc() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [chuaDang, setChuaDang] = useState(false);
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [ban, setBan] = useState(false);
  const q = useQuery({
    queryKey: ["kho-don", chuaDang],
    queryFn: ({ signal }) => get<{ items: GoiYDon[] }>(`/api/library/cleanup?unposted=${chuaDang}`, signal).then((d) => d.items ?? []),
  });
  const ds = q.data ?? [];
  const daChon = ds.filter((c) => chon.has(c.id));
  const tong = ds.reduce((n, c) => n + c.size, 0);
  const don = async () => {
    if (!daChon.length) return;
    const chua = daChon.filter((c) => !c.posted).length;
    const ok = await confirm({
      title: "Dọn file gốc?",
      body:
        `Dọn file gốc của ${daChon.length} video, lấy lại khoảng ${dungLuong(daChon.reduce((n, c) => n + c.size, 0))}? ` +
        (chua ? `Trong đó ${chua} video có thành phẩm CHƯA đăng. ` : "") +
        "Thành phẩm không bị đụng tới. Hồ sơ video vẫn giữ nên quét kênh sau không tải lại; muốn xử lý lại video nào thì phải xoá mục đó rồi lưu lại từ link. Không khôi phục được file gốc.",
      confirm: "Dọn file gốc",
      danger: true,
    });
    if (!ok) return;
    setBan(true);
    try {
      const d = await post<{ archived: number; freed: number; skipped: unknown[] }>("/api/library/cleanup", { item_ids: daChon.map((c) => c.id), unposted: chuaDang });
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
        title="Dọn file gốc của video đã xử lý xong"
        sub={q.data ? (ds.length ? `${ds.length} video gốc có thể dọn, lấy lại tối đa ${dungLuong(tong)}.` : "Không có video gốc nào cần dọn.") : "Video gốc đã có thành phẩm: xoá file gốc, giữ hồ sơ để quét kênh không tải lại."}
        actions={
          <label className="flex items-center gap-2 text-[12px] text-muted">
            <Switch
              size="sm"
              label="Gồm cả thành phẩm chưa đăng"
              checked={chuaDang}
              onChange={(v) => {
                setChuaDang(v);
                setChon(new Set());
              }}
            />
            Gồm cả thành phẩm chưa đăng
          </label>
        }
      />
      {q.isPending ? (
        <SkeletonRows n={4} className="p-4" />
      ) : q.isError ? (
        <ErrorBox className="m-4" error={q.error} onRetry={() => q.refetch()} />
      ) : !ds.length ? (
        <Empty title={chuaDang ? "Không có video nào đủ điều kiện dọn" : "Chưa có video đã đăng xong để dọn"}>{!chuaDang && "Bật \"Gồm cả thành phẩm chưa đăng\" để xem video có thành phẩm nhưng chưa đăng."}</Empty>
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
                  {!c.posted && <Badge tone="warn">chưa đăng</Badge>}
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
            body: tatCa ? "Xoá TOÀN BỘ dữ liệu (file đã tạo, logo)? Không khôi phục được." : `Xoá toàn bộ file đã tạo (${dungLuong(u.jobs + u.uploads + u.tmp)}: mp3, phụ đề, video lồng tiếng, file tải lên, file tạm)? Tác vụ đang chạy được bỏ qua. Không khôi phục được.`,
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
        title="File sót trong Kho"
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
      {q.isPending ? (
        <SkeletonRows n={4} className="p-4" />
      ) : q.isError ? (
        <ErrorBox className="m-4" error={q.error} onRetry={() => q.refetch()} />
      ) : !ds.length ? (
        <Empty title="Không có file sót">Mọi file trong Kho đều có video dùng.</Empty>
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

function VideoLoaiBo() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const [chon, setChon] = useState<Set<string>>(new Set());
  const [ban, setBan] = useState(false);
  const q = useQuery({ queryKey: ["kho-don-loai-bo"], queryFn: ({ signal }) => get<{ items: DonLoaiBo[]; bytes: number }>("/api/library/cleanup-excluded", signal) });
  const ds = q.data?.items ?? [];
  const daChon = ds.filter((v) => chon.has(v.id));
  const tong = (x: DonLoaiBo[]) => dungLuong(x.reduce((n, v) => n + v.size, 0));
  const don = async () => {
    const ok = await confirm({
      title: `Dọn ${daChon.length} video đã loại bỏ?`,
      body: `Xoá tác vụ lồng tiếng còn lại (bản đã dựng, giọng đọc, phụ đề), lấy lại khoảng ${tong(daChon)}. Link vẫn giữ nên quét kênh không tải lại. Không khôi phục được.`,
      confirm: "Dọn",
      danger: true,
    });
    if (!ok) return;
    setBan(true);
    try {
      const r = await post<{ cleaned: number; jobs: number; freed: number }>("/api/library/cleanup-excluded", { item_ids: daChon.map((v) => v.id) });
      toast(`Đã xoá ${r.jobs} tác vụ của ${r.cleaned} video, lấy lại ${dungLuong(r.freed)}`, "ok");
      setChon(new Set());
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setBan(false);
    for (const k of ["kho-don-loai-bo", "du-lieu-tao", "quan-tri"]) qc.invalidateQueries({ queryKey: [k] });
  };
  if (!q.isError && !ds.length) return null;
  return (
    <Card>
      <CardHeader
        icon={<Ban className="size-4" />}
        title="Video đã loại bỏ"
        goiY="Loại bỏ xoá file trong Kho ngay, còn tác vụ lồng tiếng của video thì sang đây để dọn."
        sub={q.data && `${so(ds.length)} video còn tác vụ · ${dungLuong(q.data.bytes)}`}
      />
      {q.isError ? (
        <ErrorBox className="m-4" error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <>
          <div className="flex items-center gap-2 border-b border-line px-4 py-2 text-[12.5px]">
            <Button size="xs" variant="ghost" onClick={() => setChon(daChon.length === ds.length ? new Set() : new Set(ds.map((v) => v.id)))}>
              {daChon.length === ds.length ? "Bỏ chọn tất cả" : "Chọn tất cả"}
            </Button>
            {daChon.length > 0 && (
              <span className="text-muted">
                Đã chọn {daChon.length}: {tong(daChon)}
              </span>
            )}
            <Button size="xs" variant="danger" className="ml-auto" loading={ban} disabled={!daChon.length} onClick={don}>
              Dọn
            </Button>
          </div>
          <ul className="max-h-[420px] divide-y divide-line overflow-y-auto">
            {ds.map((v) => (
              <li key={v.id}>
                <label className="flex cursor-pointer items-center gap-3 px-4 py-2 text-[12.5px] hover:bg-surface-2/60">
                  <input
                    type="checkbox"
                    className="accent-[var(--btn)]"
                    checked={chon.has(v.id)}
                    onChange={(e) => {
                      const x = new Set(chon);
                      if (e.target.checked) x.add(v.id);
                      else x.delete(v.id);
                      setChon(x);
                    }}
                  />
                  <span className="min-w-0 flex-1" title={v.title}>
                    <span className="block truncate font-medium">{v.title || "(Không có tiêu đề)"}</span>
                    <span className="block truncate text-[11.5px] text-subtle">
                      {[v.platform, v.channel, v.at ? `loại bỏ ${ngayGio(v.at)}` : "", `${v.jobs.length} tác vụ ${[...new Set(v.jobs.map((j) => TT_VIEC[j.status] || j.status))].join(", ")}`]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </span>
                  <b className="so w-20 text-right">{dungLuong(v.size)}</b>
                </label>
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}

export function DonDep() {
  return (
    <div className="grid grid-cols-1 gap-5 2xl:grid-cols-2">
      <VideoLoaiBo />
      <FileSot />
      <DonFileGoc />
      <FileDaTao />
    </div>
  );
}
