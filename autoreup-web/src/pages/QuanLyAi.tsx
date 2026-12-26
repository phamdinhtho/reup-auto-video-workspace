// Quản lý AI (/ai, tách khỏi "AI & hệ thống" 09/12/2026, người dùng: "tách ra menu quản lý AI riêng", "dịch và điều phối thì dùng Claude CLI"):
// (1) Dịch & điều phối: Claude Code CLI làm mọi việc chữ (dịch, tên / mô tả / hashtag, rút gọn dòng, cảm xúc giọng, kiểm ảnh bìa); AI dịch dự phòng mặc định tắt;
// (2) Lấy lời gốc: phụ đề in trên hình thì máy tự đọc tại chỗ, không có thì AI nghe âm thanh Meta AI → Grok → Qwen (mỗi AI một công tắc);
// (3) AI web chat: đăng nhập (mở cửa sổ trình duyệt thật trên máy), kiểm tra, dọn chat cũ; (4) API key dịch (không bao giờ hiện lại key); (5) lỗi AI web.
import { useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, AudioLines, Bot, ChevronDown, KeyRound, LifeBuoy, LogIn, Mic, Plus, RefreshCw, ScanText, Sparkles, Trash2, X } from "lucide-react";
import { del, enc, get, post, put } from "@/lib/api";
import { ngayGio, tuongDoi } from "@/lib/format";
import { cn } from "@/lib/cn";
import { useClaudeCli, useCoManHinh, useLoiAiTomTat, useNguonLoiGoc, useTrangThaiDich } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { MatXichDich, NguonLoiGoc } from "@/api/types";
import { Badge, Button, Card, CardHeader, Dot, ErrorBox, Field, PageHeader, Seg, SkeletonRows, Switch, Tag } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";
import type { Tone } from "@/components/ui/tone";
import { useManHinhKhiDangNhap } from "@/features/ManHinhChrome";
import { LoiAiWeb } from "@/pages/NhatKy";

// ---------------------------------------------------------------- 1. Dịch & điều phối
const URL_THU = (id: string) => ({ claude: "/api/translate/claude/test", chatgpt: "/api/translate/chatgpt/test" })[id] ?? `/api/translate/web-khac/${enc(id)}/test`;
const KHOA_DICH = ["dich-trang-thai", "claude-cli", "quan-tri"];
const VIEC_CLAUDE = ["Dịch phụ đề", "Tên, mô tả, hashtag", "Rút gọn dòng cho khớp giọng", "Cảm xúc giọng đọc"];

type KetQuaThu = { ok: boolean; text: string } | "dang";
/** "Dịch thử" (một lượt dịch mẫu, không ghi gì ngoài dấu lần gọi gần nhất của AI đó): kết quả hiện ngay dưới AI, không qua toast. */
function useDichThu() {
  const qc = useQueryClient();
  const [thu, setThu] = useState<Record<string, KetQuaThu>>({});
  const chayThu = async (id: string) => {
    setThu((o) => ({ ...o, [id]: "dang" }));
    try {
      const d = await post<{ sample?: string; ms?: number }>(URL_THU(id));
      const giay = d.ms ? ` (${(d.ms / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} giây)` : "";
      setThu((o) => ({ ...o, [id]: { ok: true, text: `✓ ${d.sample || "Dịch được"}${giay}` } }));
    } catch (e) {
      setThu((o) => ({ ...o, [id]: { ok: false, text: `✗ ${e instanceof Error ? e.message : String(e)}` } }));
    }
    for (const k of KHOA_DICH) qc.invalidateQueries({ queryKey: [k] });
  };
  return [thu, chayThu] as const;
}

function DongThu({ t }: { t?: KetQuaThu }) {
  if (!t || t === "dang") return null;
  return <p className={cn("mt-1 text-[12px]", t.ok ? "text-ok" : "text-err")}>{t.text}</p>;
}

function DichDieuPhoi() {
  const st = useTrangThaiDich();
  const cl = useClaudeCli();
  const trongDocker = useCoManHinh();
  const tt = useThaoTac();
  const [thu, chayThu] = useDichThu();
  const [moDuPhong, setMoDuPhong] = useState(false);
  const chain = st.data?.chain ?? [];
  const mClaude = chain.find((c) => c.id === "claude");
  const duPhong = chain.filter((c) => c.id !== "claude");
  // "đang bật" = công tắc bật mà tắt được hoặc đang dùng được (API key chưa có key: công tắc bật nhưng khoá, không dịch được gì, không tính)
  const duPhongBat = duPhong.filter((c) => c.switch.on && (c.switch.can || c.state !== "off"));
  const duPhongDung = duPhong.filter((c) => c.state !== "off");
  const d = cl.data;
  const nghiPhut = (giay?: number) => Math.ceil((giay ?? 0) / 60);

  let trangThai: { tone: Tone; nhan: string } = { tone: "ok", nhan: "Đang dùng" };
  if (d) {
    if (!d.cli) trangThai = { tone: "err", nhan: "Không thấy CLI" };
    else if (!d.enabled) trangThai = { tone: "idle", nhan: "Đang tắt" };
    else if ((d.nghi_con ?? 0) > 0) trangThai = { tone: "warn", nhan: "Tự nghỉ vì hạn mức" };
    else if ((d.tam_nghi_con ?? 0) > 0) trangThai = { tone: "warn", nhan: "Tạm nghỉ sau lỗi" };
    else if (d.last?.ok === false) trangThai = { tone: "err", nhan: "Lần gọi gần nhất lỗi" };
  }
  const hanMuc = Object.entries(d?.han_muc?.cua_so ?? {});

  return (
    <div className="space-y-4">
      {st.data?.warning && <ErrorBox error={`Dịch bằng AI không hoạt động: ${st.data.warning}`} />}
      <Card>
        <CardHeader
          icon={<Bot className="size-4" />}
          title="Claude Code CLI"
          sub={d ? `Model ${d.model}${hanMuc.length ? " · " + hanMuc.map(([k, v]) => `${k === "five_hour" ? "5 giờ" : k === "seven_day" ? "tuần" : k} ${Math.round(v.ti_le * 100)}%`).join(", ") : ""}` : undefined}
          goiY="Claude làm mọi việc chữ của dây chuyền: dịch phụ đề, viết tên / mô tả / hashtag, rút gọn dòng cho khớp giọng đọc, cảm xúc giọng đọc và kiểm ảnh bìa. Dùng hạn mức gói Claude (không tính tiền API); đăng nhập bằng lệnh /login của Claude Code trên máy chạy AutoReup. Claude lỗi hay đang nghỉ vì hạn mức thì bước dịch báo lỗi và chờ, trừ khi bật AI dự phòng bên dưới."
          actions={
            d && mClaude ? (
              <div className="flex items-center gap-2">
                <Button size="xs" loading={thu.claude === "dang"} disabled={!mClaude.test} onClick={() => chayThu("claude")}>
                  Dịch thử
                </Button>
                <Switch
                  checked={d.enabled}
                  disabled={!mClaude.switch.can}
                  label={d.enabled ? "Tắt Claude CLI" : "Bật Claude CLI"}
                  onChange={(on) =>
                    tt.batTatAiDich(
                      { id: "claude", ten: "Claude CLI" },
                      on,
                      on
                        ? undefined
                        : {
                            title: "Tắt Claude CLI?",
                            body: duPhongDung.length
                              ? `Dịch sẽ chuyển sang AI dự phòng đang bật (${duPhongDung.map((c) => c.ten).join(", ")}); viết tên / mô tả, cảm xúc giọng, kiểm ảnh bìa không còn Claude.`
                              : "Không còn AI nào dịch: mọi bước dịch, viết tên / mô tả của dây chuyền sẽ báo lỗi cho tới khi bật lại.",
                          },
                    )
                  }
                />
              </div>
            ) : null
          }
        />
        {cl.isPending ? (
          <SkeletonRows n={3} />
        ) : !d ? (
          <ErrorBox error={cl.error} className="m-4" />
        ) : (
          <>
            <div className="space-y-1.5 px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={trangThai.tone} dot>
                  {trangThai.nhan}
                </Badge>
                <span className="text-[12px] text-muted">
                  Lần gọi gần nhất: {d.last?.at ? `${tuongDoi(d.last.at)} · ${d.last.ok ? "tốt" : "lỗi"}` : "chưa có (từ lúc server chạy)"}
                </span>
              </div>
              {d.cli ? (
                <p className="truncate text-[11.5px] text-subtle" title={d.cli}>
                  CLI: {d.cli}
                </p>
              ) : (
                <p className="text-[12px] text-err">Không thấy Claude Code CLI trên máy chạy AutoReup: cài Claude Code (bản cài riêng ở ~/.local/bin được tìm trước bản kèm VS Code).</p>
              )}
              {trongDocker && d.cli && !d.last?.ok && (
                <p className="text-[12px] text-muted">
                  Đăng nhập (một lần): mở PowerShell ở thư mục dự án, chạy <code className="rounded bg-surface-3 px-1.5 py-0.5 font-mono text-[11.5px] text-fg">docker compose exec api claude auth login</code>, làm theo hướng dẫn, rồi bật công tắc và bấm «Dịch thử».
                </p>
              )}
              {(d.nghi_con ?? 0) > 0 && (
                <p className="text-[12px] text-warn">
                  Đang tự nghỉ thêm {nghiPhut(d.nghi_con)} phút{d.nghi_ly_do ? `: ${d.nghi_ly_do}` : ""}. Trong lúc đó dịch {duPhongDung.length ? "đi AI dự phòng đang bật" : "báo lỗi và chờ"}.
                </p>
              )}
              {(d.tam_nghi_con ?? 0) > 0 && (
                <p className="text-[12px] text-warn">
                  Tạm nghỉ thêm {nghiPhut(d.tam_nghi_con)} phút sau lỗi{d.tam_nghi_loi ? `: ${d.tam_nghi_loi}` : ""}.
                </p>
              )}
              {d.last?.ok === false && d.last.message && (
                <div className="rounded-md bg-err/8 px-2.5 py-1.5 text-[12px] text-err">
                  <p>{d.last.message}</p>
                  {d.last.at && <p className="mt-0.5 text-[11.5px]">Lỗi của lần gọi lúc {ngayGio(d.last.at)}; sửa xong bấm «Dịch thử» để kiểm lại và xoá lỗi này.</p>}
                </div>
              )}
              <DongThu t={thu.claude} />
              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                <span className="text-[12px] text-subtle">Claude làm:</span>
                {VIEC_CLAUDE.map((v) => (
                  <Tag key={v}>{v}</Tag>
                ))}
                {d.kiem_anh_bia && <Tag>Kiểm ảnh bìa</Tag>}
              </div>
            </div>
            <div className="grid grid-cols-1 gap-4 border-t border-line p-4 md:grid-cols-3">
              <Field label="Model">
                <select className="o-nhap" value={d.model} onChange={(e) => tt.caiDatClaude({ model: e.target.value }, `Đã đổi model Claude sang ${e.target.value}`)}>
                  {["opus", "sonnet", "haiku"].map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
              </Field>
              <Field label="Tự nghỉ khi hạn mức đã dùng tới (%)">
                <select className="o-nhap" value={d.nguong} onChange={(e) => tt.caiDatClaude({ nguong: Number(e.target.value) }, `Claude tự nghỉ khi hạn mức tới ${e.target.value}%`)}>
                  {[50, 60, 70, 80, 85, 90, 95].map((n) => (
                    <option key={n} value={n}>
                      {n}%
                    </option>
                  ))}
                </select>
              </Field>
              <div className="space-y-1 text-[12px] text-muted">
                <div className="font-medium">Hạn mức gói đã dùng</div>
                {hanMuc.length ? (
                  hanMuc.map(([k, v]) => (
                    <div key={k}>
                      {k === "five_hour" ? "5 giờ" : k === "seven_day" ? "Tuần" : k}: <b className="so text-fg">{Math.round(v.ti_le * 100)}%</b> · đặt lại {ngayGio(v.reset)}
                    </div>
                  ))
                ) : (
                  <div>Chưa đo (đo sau lần gọi Claude đầu tiên).</div>
                )}
              </div>
            </div>
            <div className="flex items-start justify-between gap-4 border-t border-line px-4 py-3">
              <div className="min-w-0">
                <div className="text-[13px] font-medium">Claude kiểm ảnh bìa</div>
                <p className="text-[12px] text-subtle" title="Claude lỗi hay hết hạn mức thì ảnh đi tiếp không kiểm, không chặn dây chuyền.">
                  Xem ảnh bìa AI vừa tạo (chữ Trung sót, sai dấu, chữ bị cắt, logo...), chưa đạt thì AI vẽ lại một lần. Vẫn chưa đạt: quy trình báo lỗi để làm lại sau, nút ở Kho giữ ảnh kèm lỗi.
                </p>
                {d.kiem_anh_bia && !d.enabled && <p className="mt-0.5 text-[12px] text-warn">Chỉ chạy khi Claude CLI đang bật.</p>}
              </div>
              <Switch
                checked={!!d.kiem_anh_bia}
                label={d.kiem_anh_bia ? "Tắt Claude kiểm ảnh bìa" : "Bật Claude kiểm ảnh bìa"}
                onChange={(on) => tt.caiDatClaude({ kiem_anh_bia: on }, on ? "Đã bật Claude kiểm ảnh bìa" : "Đã tắt Claude kiểm ảnh bìa")}
              />
            </div>
          </>
        )}
      </Card>

      <Card>
        <CardHeader
          icon={<LifeBuoy className="size-4" />}
          title="AI dịch dự phòng"
          sub={st.data ? (duPhongBat.length ? `${duPhongBat.length} đang bật` : "Tắt hết: dịch chỉ dùng Claude CLI") : undefined}
          goiY="Chỉ dùng khi Claude lỗi hay đang nghỉ vì hạn mức, lần lượt theo thứ tự bên dưới. Mặc định tắt hết (09/12/2026): dịch và điều phối chỉ dùng Claude CLI. Bật một AI ở đây nếu cần dây chuyền dịch tiếp lúc Claude không chạy. Tắt Meta AI / Grok / Qwen ở đây chỉ tắt phần dịch, vẫn nghe lời gốc được."
          actions={
            duPhongBat.some((c) => c.switch.can) ? (
              <Button size="sm" onClick={() => tt.tatHetDuPhongDich(duPhongBat.filter((c) => c.switch.can).map((c) => ({ id: c.id, ten: c.ten })))}>
                Tắt hết dự phòng
              </Button>
            ) : null
          }
        />
        {st.isPending ? (
          <SkeletonRows n={2} />
        ) : (
          <>
            {duPhongBat.length > 0 && (
              <p className="border-b border-line bg-warn/8 px-4 py-2 text-[12px] text-warn">
                Đang bật {duPhongBat.map((c) => c.ten).join(", ")}: Claude lỗi thì việc dịch chuyển sang {duPhongBat.length > 1 ? "các AI này" : "AI này"}, không chỉ dùng Claude CLI.
              </p>
            )}
            <button
              type="button"
              onClick={() => setMoDuPhong(!moDuPhong)}
              aria-expanded={moDuPhong}
              className="flex w-full items-center gap-2 px-4 py-2 text-left text-[12px] text-muted hover:bg-surface-2/60 hover:text-fg"
            >
              <span className="min-w-0 flex-1 truncate">{moDuPhong ? "Thu gọn" : `Xem ${duPhong.length} AI dự phòng: ${duPhong.map((c) => c.ten).join(" → ")}`}</span>
              <ChevronDown className={cn("size-3.5 transition-transform", moDuPhong && "rotate-180")} />
            </button>
            {moDuPhong && (
              <ol className="divide-y divide-line border-t border-line">
                {duPhong.map((c, i) => (
                  <DongDuPhong key={c.id} c={c} i={i} t={thu[c.id]} onThu={() => chayThu(c.id)} />
                ))}
              </ol>
            )}
          </>
        )}
      </Card>
    </div>
  );
}

function DongDuPhong({ c, i, t, onThu }: { c: MatXichDich; i: number; t?: KetQuaThu; onThu: () => void }) {
  const tt = useThaoTac();
  const tone: Tone = c.state === "active" ? "ok" : c.state === "ready" ? "warn" : c.switch.on ? "err" : "idle";
  return (
    <li className="grid grid-cols-[28px_minmax(0,1fr)_auto] items-start gap-3 px-4 py-3">
      <span className="so flex size-6 items-center justify-center rounded-full bg-surface-3 text-[12px] font-semibold text-muted">{i + 1}</span>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[13.5px] font-semibold">{c.ten}</span>
          <Badge tone={tone}>{c.state === "active" ? "Đang dịch thay Claude" : c.state === "ready" ? "Dự phòng đang bật" : c.switch.on ? "Bật nhưng chưa dùng được" : "Tắt"}</Badge>
        </div>
        <p className="text-[12px] text-subtle">{c.label}</p>
        {c.id === "chatgpt" && <p className="text-[12px] text-subtle">Công tắc này bật / tắt mọi việc chữ của ChatGPT (dịch, viết tên / mô tả dự phòng).</p>}
        {c.id === "webchat" && <p className="text-[12px] text-subtle">Công tắc này bật / tắt cả DeepSeek (dịch, cảm xúc giọng, hiệu đính chữ trên hình).</p>}
        {c.note && <p className="mt-0.5 text-[12px] text-muted">{c.note}</p>}
        {c.error && <p className="mt-0.5 text-[12px] text-err">Lỗi gần nhất: {c.error}</p>}
        <DongThu t={t} />
      </div>
      <div className="flex items-center gap-2">
        {c.test && (
          <Button size="xs" loading={t === "dang"} onClick={onThu}>
            Dịch thử
          </Button>
        )}
        <Switch
          checked={c.switch.on}
          disabled={!c.switch.can}
          label={c.switch.on ? `Tắt dịch bằng ${c.ten}` : `Bật dịch dự phòng bằng ${c.ten}`}
          onChange={(on) => tt.batTatAiDich({ id: c.id, ten: c.id === "api" ? "dịch bằng API key" : `dịch dự phòng bằng ${c.ten}` }, on)}
        />
      </div>
    </li>
  );
}

// ---------------------------------------------------------------- 2. AI web chat
interface TrangThaiWeb {
  label: string;
  enabled?: boolean;
  van_ban?: boolean;
  logged_in_at?: string;
  browser?: boolean;
  login: { state: string; message: string };
  last: { ok: boolean | null; message: string; at: number };
  nghi_giay?: number;
  het_luot_con?: number;
  xac_minh?: boolean;
  cookies_at?: string;
  tai_len_hong_con?: number;
  tai_len_hong_loi?: string;
}
export interface CauHinhWeb {
  id: string;
  ten: string;
  base: string;
  vaiTro: string;
  test: string;
  clean?: string;
  /** khoá của công tắc trong trạng thái + nhãn; PUT base {enabled} */
  congTac?: { khoa: "enabled" | "van_ban"; nhan: string };
}
// thứ tự: ba AI nghe lời gốc (Meta AI → Grok → Qwen), AI ảnh bìa, rồi hai AI chữ chỉ còn là dự phòng của Claude CLI (09/12/2026)
const AI_WEB: CauHinhWeb[] = [
  { id: "meta", ten: "Meta AI", base: "/api/meta", vaiTro: "Nghe lời gốc (đứng đầu), ảnh bìa dự phòng", test: "/test", clean: "/clean" },
  { id: "grok", ten: "Grok", base: "/api/grok", vaiTro: "Nghe lời gốc khi Meta AI không cho ra lời", test: "/test", clean: "/clean" },
  { id: "qwen", ten: "Qwen", base: "/api/qwen", vaiTro: "Nghe lời gốc khi Meta AI và Grok không cho ra lời", test: "/test" },
  { id: "gemini", ten: "Gemini", base: "/api/thumbnail/gemini", vaiTro: "Tạo ảnh bìa mới (chính)", test: "/test", clean: "/clean", congTac: { khoa: "enabled", nhan: "Dùng tạo ảnh bìa" } },
  { id: "chatgpt", ten: "ChatGPT", base: "/api/translate/chatgpt", vaiTro: "Viết bài tab Nội dung (dự phòng Claude web); việc chữ của video chỉ khi bật công tắc", test: "/test", clean: "/clean", congTac: { khoa: "van_ban", nhan: "Việc chữ của video" } },
  { id: "deepseek", ten: "DeepSeek", base: "/api/translate/web", vaiTro: "Dự phòng: cảm xúc giọng đọc, hiệu đính chữ trên hình (khi bật)", test: "/check", clean: "/clean", congTac: { khoa: "enabled", nhan: "Dùng DeepSeek" } },
];

export function TheAiWeb({ c }: { c: CauHinhWeb }) {
  const qc = useQueryClient();
  const confirm = useConfirm();
  const q = useQuery({
    queryKey: ["ai-web", c.id],
    queryFn: ({ signal }) => get<TrangThaiWeb>(c.base, signal),
    refetchInterval: (s) => (s.state.data?.login?.state === "waiting" ? 2_000 : 30_000),
  });
  const [ban, setBan] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [cookie, setCookie] = useState("");
  const d = q.data;
  const cho = d?.login?.state === "waiting";
  useManHinhKhiDangNhap(d && (cho ? c.ten : null));
  const lam = async (ten: string, fn: () => Promise<unknown>, ok: (r: any) => string) => {
    setBan(ten);
    setNote(null);
    try {
      const r = await fn();
      setNote({ ok: true, text: ok(r) });
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : String(e) });
    }
    setBan("");
    qc.invalidateQueries({ queryKey: ["ai-web", c.id] });
    qc.invalidateQueries({ queryKey: ["dich-trang-thai"] });
    qc.invalidateQueries({ queryKey: ["quan-tri"] });
  };
  const tone: Tone = !d ? "idle" : d.xac_minh ? "err" : !d.logged_in_at ? "warn" : d.last?.ok === false ? "warn" : "ok";
  return (
    <Card className="flex flex-col">
      <div className="flex items-start gap-3 border-b border-line px-4 py-3">
        <Dot tone={tone} className="mt-1.5" />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="text-[14px] font-semibold">{c.ten}</span>
            {d && <Badge tone={d.logged_in_at ? "ok" : "warn"}>{d.logged_in_at ? "Đã đăng nhập" : "Chưa đăng nhập"}</Badge>}
            {d?.xac_minh && <Badge tone="err">Đòi xác minh Cloudflare</Badge>}
          </div>
          <p className="text-[12px] text-subtle">{c.vaiTro}</p>
        </div>
        {c.congTac && d && (
          <label className="flex items-center gap-2 text-[12px] text-muted">
            {c.congTac.nhan}
            <Switch
              checked={!!d[c.congTac.khoa]}
              label={c.congTac.nhan}
              onChange={(on) => lam("bat", () => put(c.base, { enabled: on }), () => (on ? "Đã bật" : "Đã tắt"))}
            />
          </label>
        )}
      </div>
      <div className="flex-1 space-y-1.5 px-4 py-3 text-[12px] text-muted">
        {q.isPending ? (
          <SkeletonRows n={2} className="p-0" />
        ) : d ? (
          <>
            <div>Đăng nhập: {d.logged_in_at ? ngayGio(d.logged_in_at) : "chưa"}{d.cookies_at ? ` · cookie ${ngayGio(d.cookies_at)}` : ""}</div>
            <div>
              Lần dùng gần nhất: {d.last?.at ? `${tuongDoi(d.last.at)} · ${d.last.ok ? "tốt" : "lỗi"}` : "chưa có (từ lúc server chạy)"}
            </div>
            {d.xac_minh && !cho && (
              <p className="rounded-md bg-err/8 px-2.5 py-1.5 text-err">
                Cách xử lý: bấm «Đăng nhập lại», tick ô xác minh trong cửa sổ vừa mở rồi đóng cửa sổ đó (mỗi lần một AI). AutoReup tự kiểm tra lại.
              </p>
            )}
            {d.last?.ok === false && d.last.message && !d.xac_minh && <p className="line-clamp-3 text-err/90">{d.last.message}</p>}
            {(d.nghi_giay ?? 0) > 0 && <p className="text-warn">Đang nghỉ vì hết lượt, còn {Math.ceil(d.nghi_giay! / 60)} phút.</p>}
            {(d.het_luot_con ?? 0) > 0 && <p className="text-warn">Đang nghỉ vì hết lượt, còn {Math.ceil(d.het_luot_con! / 60)} phút.</p>}
            {(d.tai_len_hong_con ?? 0) > 0 && <p className="text-warn">Tạm bỏ qua vì tải file lên lỗi: {d.tai_len_hong_loi}</p>}
            {cho && <p className="text-run">Đang chờ bạn đăng nhập trong cửa sổ trình duyệt vừa mở (dùng tài khoản phụ), xong thì đóng cửa sổ đó.{d.login.message ? ` ${d.login.message}` : ""}</p>}
            {!cho && d.login?.state === "error" && d.login.message && <p className="text-err">{d.login.message}</p>}
          </>
        ) : (
          <ErrorBox error={q.error} />
        )}
        {note && <p className={cn("rounded-md px-2.5 py-1.5", note.ok ? "bg-ok/8 text-ok" : "bg-err/8 text-err")}>{note.text}</p>}
        {c.id === "grok" && (
          <details className="pt-1">
            <summary className="cursor-pointer hover:text-fg">Đăng nhập bằng cookie (khi cửa sổ đăng nhập bị Cloudflare chặn)</summary>
            <textarea className="o-nhap mt-1.5 h-20 py-2 font-mono text-[11px]" placeholder="Dán cookie grok.com (gồm sso và cf_clearance)" value={cookie} onChange={(e) => setCookie(e.target.value)} />
            <Button size="xs" className="mt-1.5" disabled={!cookie.trim()} loading={ban === "cookie"} onClick={() => lam("cookie", () => post("/api/grok/cookies", { text: cookie }), () => (setCookie(""), "Đã lưu cookie"))}>
              Lưu cookie
            </Button>
          </details>
        )}
      </div>
      <div className="flex flex-wrap gap-1.5 border-t border-line px-4 py-2.5">
        {cho ? (
          <Button size="xs" variant="danger" icon={<X className="size-3" />} loading={ban === "huy"} onClick={() => lam("huy", () => post(`${c.base}/login/cancel`), () => "Đã huỷ đăng nhập")}>
            Huỷ đăng nhập
          </Button>
        ) : (
          <Button size="xs" variant={d?.logged_in_at && !d.xac_minh ? "secondary" : "primary"} icon={<LogIn className="size-3" />} loading={ban === "login"} onClick={() => lam("login", () => post(`${c.base}/login`), () => "Đã mở cửa sổ đăng nhập trên máy chạy AutoReup")}>
            {d?.logged_in_at ? "Đăng nhập lại" : "Đăng nhập"}
          </Button>
        )}
        <Button size="xs" icon={<RefreshCw className="size-3" />} loading={ban === "test"} onClick={() => lam("test", () => post(`${c.base}${c.test}`), (r) => `✓ Kết nối tốt${r?.ms ? ` (${r.ms} ms)` : ""}`)}>
          Kiểm tra
        </Button>
        {c.id === "grok" && (
          <>
            <Button size="xs" icon={<Mic className="size-3" />} loading={ban === "nghe"} onClick={() => lam("nghe", () => post("/api/grok/nghe-thu"), (r) => `${r?.ok ? "✓" : "⚠"} Grok nghe xong sau ${r?.giay} giây, trả ${r?.so_dong}/${r?.cau?.length ?? "?"} câu${r?.lech_trung_binh != null ? `, lệch giờ trung bình ${r.lech_trung_binh} giây` : ""}.`)}>
              Thử nghe
            </Button>
            {(d?.het_luot_con ?? 0) > 0 && (
              <Button size="xs" loading={ban === "bo"} onClick={() => lam("bo", () => post("/api/grok/het-luot/bo"), () => "Đã bỏ trạng thái hết lượt")}>
                Bỏ hết lượt
              </Button>
            )}
          </>
        )}
        {c.id === "qwen" && (d?.tai_len_hong_con ?? 0) > 0 && (
          <Button size="xs" loading={ban === "bo"} onClick={() => lam("bo", () => post("/api/qwen/tai-len/bo"), () => "Đã thử lại tải lên")}>
            Thử lại tải lên
          </Button>
        )}
        {c.clean && (
          <Button
            size="xs"
            variant="ghost"
            icon={<Trash2 className="size-3" />}
            loading={ban === "clean"}
            onClick={async () => {
              if (!(await confirm({ title: `Xoá đoạn chat cũ của ${c.ten}?`, body: "Chừa lại 2 đoạn chat gần nhất (chat gắn sao được giữ). Không hoàn tác được.", confirm: "Xoá", danger: true }))) return;
              lam("clean", () => post(`${c.base}${c.clean}`), (r) => {
                const info = r?.results ? (Object.values(r.results)[0] as any) : r;
                if (info?.ok === false) throw new Error(info.error || "Không dọn được");
                return `✓ Đã xoá ${info?.deleted ?? 0} đoạn chat cũ${info?.note ? ` (${info.note})` : ""}`;
              });
            }}
          >
            Dọn chat cũ
          </Button>
        )}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------- 3. API key
interface KhoaApi {
  id: string;
  label: string;
  provider: string;
  base: string;
  model: string | null;
  key_hint?: string;
  active?: boolean;
}
function ApiKey() {
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const q = useQuery({
    queryKey: ["api-keys"],
    queryFn: ({ signal }) => get<{ providers: { id: string; label: string; base: string; model: string }[]; keys: KhoaApi[]; active: string | null; enabled: boolean; env: boolean }>("/api/translate/keys", signal),
  });
  const [them, setThem] = useState(false);
  const [f, setF] = useState({ provider: "gemini", label: "", api_key: "", base: "", model: "" });
  const [models, setModels] = useState<string[]>([]);
  const [ban, setBan] = useState("");
  const [note, setNote] = useState("");
  const prov = q.data?.providers.find((p) => p.id === f.provider);
  const base = f.base || prov?.base || "";
  const lam = async (ten: string, fn: () => Promise<unknown>, ok?: string) => {
    setBan(ten);
    try {
      await fn();
      if (ok) toast(ok, "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setBan("");
    qc.invalidateQueries({ queryKey: ["api-keys"] });
    qc.invalidateQueries({ queryKey: ["dich-trang-thai"] });
  };
  return (
    <Card>
      <CardHeader
        icon={<KeyRound className="size-4" />}
        title="API key dịch"
        goiY="AI tương thích OpenAI (Gemini AI Studio, OpenAI, máy chủ khác). Đứng cuối thứ tự dịch. Key lưu ở máy chạy AutoReup và không bao giờ hiện lại."
        actions={
          <Button size="sm" variant="primary" icon={<Plus className="size-3.5" />} onClick={() => setThem((x) => !x)}>
            Thêm key
          </Button>
        }
      />
      {them && (
        <form
          className="grid grid-cols-1 gap-3 border-b border-line bg-surface-2/40 p-4 md:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            lam(
              "luu",
              async () => {
                await post("/api/translate/keys", { provider: f.provider, api_key: f.api_key, base, model: f.model || null, label: f.label || null });
                setF({ provider: f.provider, label: "", api_key: "", base: "", model: "" });
                setThem(false);
              },
              "Đã lưu key. Bấm Dịch thử để kiểm tra.",
            );
          }}
        >
          <Field label="Nhà cung cấp">
            <select className="o-nhap" value={f.provider} onChange={(e) => setF({ ...f, provider: e.target.value, base: "", model: "" })}>
              {q.data?.providers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Tên gợi nhớ (tuỳ chọn)">
            <input className="o-nhap" value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} />
          </Field>
          <Field label="API key">
            <input className="o-nhap" type="password" autoComplete="off" value={f.api_key} onChange={(e) => setF({ ...f, api_key: e.target.value })} />
          </Field>
          <Field label="Địa chỉ (base URL)">
            <input className="o-nhap" value={base} onChange={(e) => setF({ ...f, base: e.target.value })} placeholder="https://.../v1" />
          </Field>
          <Field label="Model" className="md:col-span-2">
            <div className="flex gap-2">
              <select className="o-nhap" value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })}>
                <option value="">{prov?.model ? `Mặc định: ${prov.model}` : "Chọn model sau khi lấy danh sách"}</option>
                {models.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
              <Button
                size="md"
                loading={ban === "models"}
                disabled={!f.api_key || !base}
                onClick={() =>
                  lam("models", async () => {
                    const r = await post<{ models: string[] }>("/api/translate/models", { provider: f.provider, api_key: f.api_key, base });
                    setModels(r.models ?? []);
                    setNote(`${r.models?.length ?? 0} model`);
                  })
                }
              >
                Lấy danh sách model
              </Button>
            </div>
            {note && <span className="text-[11.5px] text-subtle">{note}</span>}
          </Field>
          <div className="flex justify-end gap-2 md:col-span-2">
            <Button variant="ghost" onClick={() => setThem(false)}>
              Huỷ
            </Button>
            <Button type="submit" variant="primary" disabled={!f.api_key || !base} loading={ban === "luu"}>
              Lưu key
            </Button>
          </div>
        </form>
      )}
      {q.isPending ? (
        <SkeletonRows n={2} />
      ) : !q.data?.keys.length ? (
        <p className="px-4 py-4 text-[12.5px] text-muted">Chưa có key nào{q.data?.env ? " (đang dùng key từ biến môi trường TRANSLATE_API_KEY)" : ""}.</p>
      ) : (
        <ul className="divide-y divide-line">
          {q.data.keys.map((k) => {
            const dangDung = q.data!.active === k.id;
            return (
              <li key={k.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-[13px] font-medium">{k.label || k.provider}</span>
                    {dangDung && <Badge tone="ok">Đang dùng</Badge>}
                    <Tag>{k.model || "model mặc định"}</Tag>
                  </div>
                  <div className="truncate text-[11.5px] text-subtle">
                    {k.base} {k.key_hint ? `· ${k.key_hint}` : ""}
                  </div>
                </div>
                {!dangDung && (
                  <Button size="xs" loading={ban === `dung-${k.id}`} onClick={() => lam(`dung-${k.id}`, () => post(`/api/translate/keys/${enc(k.id)}/activate`), "Đã chọn key này")}>
                    Dùng key này
                  </Button>
                )}
                <Button size="xs" loading={ban === `thu-${k.id}`} onClick={() => lam(`thu-${k.id}`, async () => toast(`✓ ${((await post<{ text?: string }>(`/api/translate/keys/${enc(k.id)}/test`)).text) ?? "Dịch được"}`, "ok"))}>
                  Dịch thử
                </Button>
                <Button
                  size="xs"
                  variant="ghost"
                  className="hover:text-err"
                  icon={<Trash2 className="size-3" />}
                  onClick={async () => {
                    if (await confirm({ title: `Xoá key «${k.label || k.provider}»?`, confirm: "Xoá", danger: true })) lam(`xoa-${k.id}`, () => del(`/api/translate/keys/${enc(k.id)}`), "Đã xoá key");
                  }}
                >
                  Xoá
                </Button>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- 4. Lấy lời gốc
type KhoaNghe = "meta_nghe" | "grok_nghe" | "qwen_nghe";
const AI_NGHE: { khoa: KhoaNghe; dn: keyof NguonLoiGoc; ten: string; mo: string }[] = [
  { khoa: "meta_nghe", dn: "meta_dang_nhap", ten: "Meta AI", mo: "Nghe bản nhẹ của video (hình đen + giọng), nhận cả video dài hơn 1 giờ." },
  { khoa: "grok_nghe", dn: "grok_dang_nhap", ten: "Grok", mo: "Nghe khi Meta AI lỗi hay không cho ra lời; trả kèm cảm xúc từng câu." },
  { khoa: "qwen_nghe", dn: "qwen_dang_nhap", ten: "Qwen", mo: "Nghe khi cả Meta AI và Grok không cho ra lời." },
];
const NGUON_KHAC: { khoa: "ocr_ai" | "deepseek_cuoi"; ten: string; mo: string }[] = [
  { khoa: "ocr_ai", ten: "AI web đọc chữ trên hình", mo: "Đọc phụ đề cứng bằng AI web chat (chậm, tốn lượt). Bật thì chạy TRƯỚC ①, thay cho máy đọc." },
  { khoa: "deepseek_cuoi", ten: "DeepSeek đọc chữ trên hình (ngoại lệ cuối)", mo: "Khi mọi cách nghe đều lỗi mà video có phụ đề cứng. Cần DeepSeek đang bật." },
];

function SoBuoc({ n }: { n: number }) {
  return <span className="so flex size-6 shrink-0 items-center justify-center rounded-full bg-btn text-[12px] font-semibold text-white">{n}</span>;
}

/** Lời gốc (09/12/2026, người dùng: "nếu có phụ đề trên hình thì dùng tại máy, còn lại lấy lời gốc bằng nghe âm thanh thì Meta AI -> Grok -> Qwen có on off"). */
function LayLoiGoc() {
  const q = useNguonLoiGoc();
  const tt = useThaoTac();
  const d = q.data;
  if (q.isPending)
    return (
      <Card>
        <SkeletonRows n={5} />
      </Card>
    );
  if (!d) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const mayDoc = d.moc_phu_de && d.moc_ocr;
  const nghe = AI_NGHE.map((a) => ({ ...a, bat: !!d[a.khoa], dangNhap: !!d[a.dn] }));
  const ngheDuoc = nghe.filter((a) => a.bat && a.dangNhap);
  const khacBat = NGUON_KHAC.filter((n) => d[n.khoa]);
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader
          icon={<Mic className="size-4" />}
          title="Lấy lời gốc"
          sub={`${mayDoc ? "Phụ đề trên hình: máy đọc" : "Máy đọc phụ đề: tắt"} · nghe: ${ngheDuoc.map((a) => a.ten).join(" → ") || "không AI nào"}`}
          goiY="Lời gốc là lời thoại của video gốc, đầu vào của bước dịch. Video đã có lời gốc lưu sẵn hoặc có phụ đề YouTube thì dùng luôn; không có thì đi ① (có phụ đề in trên hình) hoặc ② (không có)."
        />
        <section className="flex items-start gap-3 border-b border-line px-4 py-3">
          <SoBuoc n={1} />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <ScanText className="size-4 text-muted" />
              <span className="text-[13.5px] font-semibold">Có phụ đề in trên hình → máy tự đọc</span>
              <Badge tone={mayDoc ? "ok" : d.moc_phu_de ? "warn" : "idle"}>{mayDoc ? "Đang dùng · tại máy" : d.moc_phu_de ? "Meta AI điền chữ" : "Tắt"}</Badge>
            </div>
            <p className="mt-0.5 text-[12px] text-subtle">
              Máy tìm mốc từng câu phụ đề cứng (chính xác tới 0,1 giây) rồi tự đọc chữ ngay trên máy chạy AutoReup: không tốn lượt AI. Video không có phụ đề trên hình thì sang ②.
            </p>
            {d.moc_phu_de && !d.moc_ocr && <p className="mt-0.5 text-[12px] text-warn">Đang để Meta AI điền chữ theo mốc (thường lệch mốc) thay vì máy đọc: bật công tắc để máy tự đọc.</p>}
            {!d.moc_phu_de && <p className="mt-0.5 text-[12px] text-muted">Đang tắt: video có phụ đề trên hình cũng đi nghe âm thanh ở ②.</p>}
            {d.moc_phu_de && d.chuan_hoa_claude !== undefined && (
              <div className="mt-2.5 flex items-start gap-3 rounded-md border border-line bg-surface-2 px-3 py-2">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Sparkles className="size-3.5 text-muted" />
                    <span className="text-[12.5px] font-semibold">Claude chuẩn hoá lời gốc sau khi máy đọc</span>
                    <Badge tone={!d.chuan_hoa_claude ? "idle" : d.claude_san_sang === false ? "warn" : "ok"}>
                      {!d.chuan_hoa_claude ? "Tắt" : d.claude_san_sang === false ? "Claude chưa sẵn sàng" : "Đang dùng"}
                    </Badge>
                  </div>
                  <p className="mt-0.5 text-[12px] text-muted">
                    Máy luôn bỏ chữ watermark lẫn vào phụ đề. Bật thêm thì Claude sửa chữ máy đọc sai và gộp câu bị đọc thành hai dòng, để lồng tiếng không đọc lặp. Chữ máy đọc nguyên bản vẫn được giữ.
                  </p>
                  {d.chuan_hoa_claude && d.claude_san_sang === false && (
                    <p className="mt-0.5 text-[12px] text-warn">
                      Claude Code CLI đang tắt hoặc đang nghỉ nên bước này bị bỏ qua: bật ở tab <Link to="/ai" className="underline">Dịch &amp; điều phối</Link>.
                    </p>
                  )}
                </div>
                <Switch
                  size="sm"
                  checked={!!d.chuan_hoa_claude}
                  label="Claude chuẩn hoá lời gốc sau khi máy đọc"
                  onChange={(on) => tt.caiDatLoiGoc({ chuan_hoa_claude: on }, on ? "Đã bật: Claude chuẩn hoá lời gốc đọc từ hình" : "Đã tắt Claude chuẩn hoá lời gốc")}
                />
              </div>
            )}
          </div>
          <Switch
            checked={mayDoc}
            label="Máy tự đọc phụ đề in trên hình"
            onChange={(on) => tt.caiDatLoiGoc(on ? { moc_phu_de: true, moc_ocr: true } : { moc_phu_de: false }, on ? "Đã bật: máy tự đọc phụ đề trên hình" : "Đã tắt máy đọc phụ đề trên hình")}
          />
        </section>
        <section className="px-4 pt-3">
          <div className="flex items-start gap-3">
            <SoBuoc n={2} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <AudioLines className="size-4 text-muted" />
                <span className="text-[13.5px] font-semibold">Không có phụ đề trên hình → AI nghe âm thanh</span>
              </div>
              <p className="mt-0.5 text-[12px] text-subtle">AI trước lỗi, hết lượt hay không cho ra lời thì AI sau nghe. Đăng nhập các AI này ở tab AI web chat.</p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                {nghe.map((a, i) => (
                  <span key={a.khoa} className="flex items-center gap-1.5">
                    <Badge tone={a.bat && a.dangNhap ? "ok" : a.bat ? "warn" : "idle"} className={cn(!a.bat && "line-through opacity-60")}>
                      {a.ten}
                    </Badge>
                    {i < nghe.length - 1 && <ArrowRight className="size-3 text-subtle" />}
                  </span>
                ))}
              </div>
              {!nghe.some((a) => a.bat) && <p className="mt-1.5 text-[12px] text-err">Cả ba đang tắt: video không có phụ đề trên hình sẽ không lấy được lời gốc bằng AI.</p>}
            </div>
          </div>
        </section>
        <ol className="mt-2 divide-y divide-line border-t border-line">
          {nghe.map((a, i) => (
            <li key={a.khoa} className="flex items-start gap-3 px-4 py-3 sm:pl-[52px]">
              <span className="so w-4 shrink-0 pt-0.5 text-[12px] font-semibold text-muted">{i + 1}.</span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[13px] font-semibold">{a.ten}</span>
                  {a.dangNhap ? (
                    <Badge tone="ok">Đã đăng nhập</Badge>
                  ) : (
                    <Link to="/ai?tab=web" className="text-[12px] font-medium text-warn hover:underline">
                      Chưa đăng nhập: mở AI web chat
                    </Link>
                  )}
                </div>
                <p className="text-[12px] text-subtle">{a.mo}</p>
                {a.bat && !a.dangNhap && <p className="text-[12px] text-warn">Đang bật nhưng {a.ten} chưa đăng nhập: bước này đang bị bỏ qua.</p>}
              </div>
              <Switch
                checked={a.bat}
                label={a.bat ? `Tắt ${a.ten} nghe lời gốc` : `Bật ${a.ten} nghe lời gốc`}
                onChange={(on) => tt.caiDatLoiGoc({ [a.khoa]: on }, on ? `Đã bật ${a.ten} nghe lời gốc` : `Đã tắt ${a.ten} nghe lời gốc`)}
              />
            </li>
          ))}
        </ol>
      </Card>

      <Card>
        <CardHeader
          title="Cách khác"
          sub={khacBat.length ? `${khacBat.length} đang bật` : "Đang tắt"}
          goiY="Hai cách cũ dùng AI web đọc chữ trên hình: chậm và tốn lượt. Đã có ① máy đọc tại chỗ nên để tắt."
        />
        {khacBat.length > 0 && (
          <p className="border-b border-line bg-warn/8 px-4 py-2 text-[12px] text-warn">
            Đang bật {khacBat.map((n) => n.ten).join(", ")}: phụ đề trên hình có thể được đọc bằng AI web thay vì máy.
          </p>
        )}
        <ul className="divide-y divide-line">
          {NGUON_KHAC.map((n) => (
            <li key={n.khoa} className="flex items-start gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-medium">{n.ten}</div>
                <p className="text-[12px] text-subtle">{n.mo}</p>
                {n.khoa === "deepseek_cuoi" && d.deepseek_cuoi && !d.deepseek_bat && <p className="text-[12px] text-warn">Đang bật nhưng DeepSeek đang tắt: chưa có tác dụng.</p>}
              </div>
              <Switch checked={!!d[n.khoa]} label={n.ten} onChange={(on) => tt.caiDatLoiGoc({ [n.khoa]: on }, `${on ? "Đã bật" : "Đã tắt"} ${n.ten}`)} />
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------- trang
export type TabAi = "dich" | "loi_goc" | "web" | "key" | "loi_ai";
const CAC_TAB: { value: TabAi; label: string }[] = [
  { value: "dich", label: "Dịch & điều phối" },
  { value: "loi_goc", label: "Lấy lời gốc" },
  { value: "web", label: "AI web chat" },
  { value: "key", label: "API key" },
  { value: "loi_ai", label: "Lỗi AI web" },
];
const laTabAi = (x: string | null): x is TabAi => CAC_TAB.some((t) => t.value === x);
/** Tab cũ (trang "AI dịch", rồi các tab AI của "AI & hệ thống" trước 09/12/2026) → tab mới. */
export const TAB_AI_CU: Record<string, TabAi> = { thu_tu: "dich" };

/** Quản lý AI: `?tab=` = dich (mặc định, không ghi) | loi_goc | web | key | loi_ai; `thu_tu` cũ chuyển sang dich. */
export function QuanLyAi() {
  const [sp, setSp] = useSearchParams();
  const loiAiMoi = useLoiAiTomTat().data?.moi ?? 0;
  const tabUrl = sp.get("tab");
  if (tabUrl && TAB_AI_CU[tabUrl]) return <Navigate to={`/ai?tab=${TAB_AI_CU[tabUrl]}`} replace />;
  const tab: TabAi = laTabAi(tabUrl) ? tabUrl : "dich";
  const doiTab = (t: TabAi) =>
    setSp(
      (cu) => {
        const s = new URLSearchParams(cu);
        if (t === "dich") s.delete("tab");
        else s.set("tab", t);
        return s;
      },
      { replace: true },
    );
  return (
    <>
      <PageHeader
        title="Quản lý AI"
        goiY="Dịch và điều phối (tên, mô tả, cảm xúc giọng, kiểm ảnh bìa) dùng Claude Code CLI; lời gốc lấy bằng máy đọc phụ đề trên hình hoặc AI web nghe âm thanh; AI web chat chạy trong trình duyệt thật trên máy, đăng nhập một lần bằng tài khoản phụ. Tình trạng từng AI xem ở trang Hệ thống."
        actions={
          <Link to="/he-thong" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 text-[13px] font-medium hover:border-line-strong">
            Tình trạng các AI
          </Link>
        }
      />
      <Seg
        className="mb-4"
        size="md"
        value={tab}
        onChange={doiTab}
        items={CAC_TAB.map((t) => (t.value === "loi_ai" ? { ...t, count: loiAiMoi || undefined, tone: loiAiMoi ? ("warn" as const) : undefined } : t))}
      />
      {tab === "dich" ? (
        <DichDieuPhoi />
      ) : tab === "loi_goc" ? (
        <LayLoiGoc />
      ) : tab === "web" ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 2xl:grid-cols-3">
          {AI_WEB.map((c) => (
            <TheAiWeb key={c.id} c={c} />
          ))}
        </div>
      ) : tab === "key" ? (
        <ApiKey />
      ) : (
        <LoiAiWeb />
      )}
    </>
  );
}
