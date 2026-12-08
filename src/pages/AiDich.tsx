// AI dịch: (1) thứ tự dịch (GET /api/translate/status `chain`: Claude CLI → ChatGPT → DeepSeek → Meta → Grok → Qwen → API key), bật/tắt, dịch thử;
// (2) các AI web chat: đăng nhập (mở cửa sổ trình duyệt thật trên máy), kiểm tra, dọn chat cũ, công tắc riêng;
// (3) API key dịch (không bao giờ hiện lại key); (4) nguồn lấy lời gốc từ video (Meta AI / Grok / Qwen nghe, OCR...).
import { useState } from "react";
import { Navigate, useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Bot, KeyRound, LogIn, Mic, Plus, RefreshCw, Sparkles, Trash2, X } from "lucide-react";
import { del, enc, get, post, put } from "@/lib/api";
import { ngayGio, tuongDoi } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge, Button, Card, CardHeader, Dot, ErrorBox, Field, SkeletonRows, Switch, Tag } from "@/components/ui/core";
import { useConfirm, useToast } from "@/components/ui/feedback";
import type { Tone } from "@/components/ui/tone";

// ---------------------------------------------------------------- 1. Thứ tự dịch
interface MatXich {
  id: string;
  label: string;
  ten: string;
  state: "active" | "ready" | "off";
  note?: string;
  error?: string;
  switch: { on: boolean; can: boolean };
  test: boolean;
}
const URL_CONG_TAC = (id: string) =>
  ({ claude: "/api/translate/claude", chatgpt: "/api/translate/chatgpt", webchat: "/api/translate/web", api: "/api/translate/api" })[id] ?? `/api/translate/web-khac/${enc(id)}`;
const URL_THU = (id: string) => ({ claude: "/api/translate/claude/test", chatgpt: "/api/translate/chatgpt/test" })[id] ?? `/api/translate/web-khac/${enc(id)}/test`;

function ThuTuDich() {
  const qc = useQueryClient();
  const toast = useToast();
  const st = useQuery({ queryKey: ["dich-trang-thai"], queryFn: ({ signal }) => get<{ chain: MatXich[]; current_name: string; warning: string | null }>("/api/translate/status", signal), refetchInterval: 15_000 });
  const claude = useQuery({ queryKey: ["claude-cli"], queryFn: ({ signal }) => get<{ enabled: boolean; model: string; nguong: number; kiem_anh_bia?: boolean; cli: string | null; han_muc?: { cua_so?: Record<string, { ti_le: number; reset: number }> } }>("/api/translate/claude", signal) });
  const [thu, setThu] = useState<Record<string, { ok: boolean; text: string } | "dang">>({});
  const chain = st.data?.chain ?? [];
  const dungDuoc = chain.filter((c) => c.state !== "off").length;
  const lamMoi = () => {
    qc.invalidateQueries({ queryKey: ["dich-trang-thai"] });
    qc.invalidateQueries({ queryKey: ["claude-cli"] });
    qc.invalidateQueries({ queryKey: ["quan-tri"] });
  };
  return (
    <div className="space-y-4">
      {st.data?.warning && <ErrorBox error={`Dịch bằng AI không hoạt động: ${st.data.warning}`} />}
      <Card>
        <CardHeader
          icon={<Sparkles className="size-4" />}
          title="Thứ tự dịch"
          sub={`${dungDuoc}/${chain.length} AI dùng được · đang dùng ${st.data?.current_name ?? "–"}`}
          goiY="Mỗi lượt dịch dùng AI đầu tiên sẵn sàng; lỗi thì chuyển sang AI kế tiếp."
        />
        <div className="flex flex-wrap items-center gap-1.5 border-b border-line px-4 py-3">
          {chain.map((c, i) => (
            <span key={c.id} className="flex items-center gap-1.5">
              <Badge tone={c.state === "active" ? "ok" : c.state === "ready" ? "accent" : "idle"} className={cn(c.state === "off" && "line-through opacity-60")}>
                {c.ten}
              </Badge>
              {i < chain.length - 1 && <ArrowRight className="size-3 text-subtle" />}
            </span>
          ))}
        </div>
        {st.isPending ? (
          <SkeletonRows n={6} />
        ) : (
          <ol className="divide-y divide-line">
            {chain.map((c, i) => {
              const t = thu[c.id];
              return (
                <li key={c.id} className="grid grid-cols-[28px_minmax(0,1fr)_auto] items-start gap-3 px-4 py-3">
                  <span className={cn("so flex size-6 items-center justify-center rounded-full text-[12px] font-semibold", c.state === "active" ? "bg-btn text-white" : "bg-surface-3 text-muted")}>{i + 1}</span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[13.5px] font-semibold">{c.ten}</span>
                      <Badge tone={c.state === "active" ? "ok" : c.state === "ready" ? "accent" : c.switch.on ? "warn" : "idle"}>
                        {c.state === "active" ? "Đang dùng" : c.state === "ready" ? "Dự phòng" : c.switch.on ? "Chưa dùng được" : "Tắt"}
                      </Badge>
                    </div>
                    <p className="text-[12px] text-subtle">{c.label}</p>
                    {c.note && <p className="mt-0.5 text-[12px] text-muted">{c.note}</p>}
                    {c.error && <p className="mt-0.5 text-[12px] text-err">Lỗi gần nhất: {c.error}</p>}
                    {t && t !== "dang" && <p className={cn("mt-0.5 text-[12px]", t.ok ? "text-ok" : "text-err")}>{t.text}</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    {c.test && (
                      <Button
                        size="xs"
                        loading={t === "dang"}
                        onClick={async () => {
                          setThu((o) => ({ ...o, [c.id]: "dang" }));
                          try {
                            const d = await post<{ text?: string; translations?: { text: string }[]; ms?: number; giay?: number }>(URL_THU(c.id));
                            const ra = d.text ?? d.translations?.map((x) => x.text).join(" · ") ?? "";
                            setThu((o) => ({ ...o, [c.id]: { ok: true, text: `✓ ${ra || "Dịch được"}${d.giay ? ` (${d.giay} giây)` : d.ms ? ` (${d.ms} ms)` : ""}` } }));
                          } catch (e) {
                            setThu((o) => ({ ...o, [c.id]: { ok: false, text: `✗ ${e instanceof Error ? e.message : String(e)}` } }));
                          }
                          lamMoi();
                        }}
                      >
                        Dịch thử
                      </Button>
                    )}
                    <Switch
                      checked={c.switch.on}
                      disabled={!c.switch.can}
                      label={c.switch.on ? `Tắt ${c.ten}` : `Bật ${c.ten}`}
                      onChange={async (on) => {
                        try {
                          await put(URL_CONG_TAC(c.id), { enabled: on });
                          toast(`${on ? "Đã bật" : "Đã tắt"} ${c.ten}`, "ok");
                        } catch (e) {
                          toast(e instanceof Error ? e.message : String(e), "err");
                        }
                        lamMoi();
                      }}
                    />
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </Card>
      {claude.data && (
        <Card>
          <CardHeader icon={<Bot className="size-4" />} title="Claude qua Claude Code CLI" goiY="Dùng hạn mức gói Claude (không tính tiền API). Hết hạn mức tới ngưỡng thì tự nghỉ tới giờ reset và chuyển AI kế." />
          <div className="grid grid-cols-1 gap-4 p-4 md:grid-cols-3">
            <Field label="Model">
              <select
                className="o-nhap"
                value={claude.data.model}
                onChange={async (e) => {
                  try {
                    await put("/api/translate/claude", { enabled: claude.data!.enabled, model: e.target.value, nguong: claude.data!.nguong });
                    toast("Đã đổi model", "ok");
                  } catch (er) {
                    toast(er instanceof Error ? er.message : String(er), "err");
                  }
                  lamMoi();
                }}
              >
                {["opus", "sonnet", "haiku"].map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </Field>
            <Field label="Tự nghỉ khi hạn mức đã dùng tới (%)">
              <select
                className="o-nhap"
                value={claude.data.nguong}
                onChange={async (e) => {
                  try {
                    await put("/api/translate/claude", { enabled: claude.data!.enabled, model: claude.data!.model, nguong: Number(e.target.value) });
                  } catch (er) {
                    toast(er instanceof Error ? er.message : String(er), "err");
                  }
                  lamMoi();
                }}
              >
                {[50, 60, 70, 80, 85, 90, 95].map((n) => (
                  <option key={n} value={n}>
                    {n}%
                  </option>
                ))}
              </select>
            </Field>
            <div className="space-y-1 text-[12px] text-muted">
              <div className="font-medium">Hạn mức đã dùng</div>
              {Object.entries(claude.data.han_muc?.cua_so ?? {}).map(([k, v]) => (
                <div key={k}>
                  {k === "five_hour" ? "5 giờ" : k === "seven_day" ? "Tuần" : k}: <b className="so text-fg">{Math.round(v.ti_le * 100)}%</b> · reset {ngayGio(v.reset)}
                </div>
              ))}
              {!claude.data.cli && <div className="text-err">Không thấy Claude Code CLI trên máy.</div>}
            </div>
          </div>
          <div className="flex items-start justify-between gap-4 border-t border-line px-4 py-3">
            <div className="min-w-0">
              <div className="text-[13px] font-medium">Claude kiểm ảnh bìa</div>
              <p className="text-[12px] text-subtle" title="Claude lỗi hay hết hạn mức thì ảnh đi tiếp không kiểm, không chặn dây chuyền.">
                Xem ảnh bìa AI vừa tạo (chữ Trung sót, sai dấu, chữ bị cắt, logo...), chưa đạt thì AI vẽ lại một lần. Vẫn chưa đạt: quy trình báo lỗi để làm lại sau, nút ở Kho giữ ảnh kèm lỗi.
              </p>
              {claude.data.kiem_anh_bia && !claude.data.enabled && <p className="mt-0.5 text-[12px] text-warn">Chỉ chạy khi Claude đang bật (công tắc ở Thứ tự dịch).</p>}
            </div>
            <Switch
              checked={!!claude.data.kiem_anh_bia}
              label={claude.data.kiem_anh_bia ? "Tắt Claude kiểm ảnh bìa" : "Bật Claude kiểm ảnh bìa"}
              onChange={async (on) => {
                try {
                  await put("/api/translate/claude", { kiem_anh_bia: on });
                  toast(on ? "Đã bật Claude kiểm ảnh bìa" : "Đã tắt Claude kiểm ảnh bìa", "ok");
                } catch (er) {
                  toast(er instanceof Error ? er.message : String(er), "err");
                }
                lamMoi();
              }}
            />
          </div>
        </Card>
      )}
    </div>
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
const AI_WEB: CauHinhWeb[] = [
  { id: "deepseek", ten: "DeepSeek", base: "/api/translate/web", vaiTro: "Cảm xúc giọng đọc, hiệu đính chữ trên hình, dịch dự phòng", test: "/check", clean: "/clean", congTac: { khoa: "enabled", nhan: "Dùng DeepSeek" } },
  { id: "chatgpt", ten: "ChatGPT", base: "/api/translate/chatgpt", vaiTro: "Dịch dự phòng, viết tên / mô tả / hashtag, viết nội dung (dự phòng Claude)", test: "/test", clean: "/clean", congTac: { khoa: "van_ban", nhan: "Viết tên và mô tả video" } },
  { id: "gemini", ten: "Gemini", base: "/api/thumbnail/gemini", vaiTro: "Tạo ảnh bìa mới (chính)", test: "/test", clean: "/clean", congTac: { khoa: "enabled", nhan: "Dùng tạo ảnh bìa" } },
  { id: "meta", ten: "Meta AI", base: "/api/meta", vaiTro: "Nghe lời gốc (chính), ảnh bìa dự phòng, dịch dự phòng", test: "/test", clean: "/clean" },
  { id: "grok", ten: "Grok", base: "/api/grok", vaiTro: "Nghe lời gốc, đọc chữ trên hình, dịch dự phòng", test: "/test", clean: "/clean" },
  { id: "qwen", ten: "Qwen", base: "/api/qwen", vaiTro: "Nghe lời gốc khi Grok hết lượt, dịch dự phòng", test: "/test" },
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
            {d.last?.ok === false && d.last.message && <p className="line-clamp-3 text-err/90">{d.last.message}</p>}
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
          <Button size="xs" variant={d?.logged_in_at ? "secondary" : "primary"} icon={<LogIn className="size-3" />} loading={ban === "login"} onClick={() => lam("login", () => post(`${c.base}/login`), () => "Đã mở cửa sổ đăng nhập trên máy chạy AutoReup")}>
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

// ---------------------------------------------------------------- 4. Nguồn lời gốc
const NGUON: { khoa: string; ten: string; mo: string }[] = [
  { khoa: "moc_phu_de", ten: "Lời theo mốc phụ đề in trên hình", mo: "Máy cắt mốc từng câu phụ đề cứng (chính xác 0,1 giây). Video không có phụ đề cứng thì bỏ qua." },
  { khoa: "moc_ocr", ten: "Máy tự đọc chữ theo mốc (OCR)", mo: "Bật: máy đọc chữ mọi câu, không cần AI. Tắt: Meta AI điền chữ theo mốc (thường lệch mốc)." },
  { khoa: "meta_nghe", ten: "Meta AI nghe (đứng đầu)", mo: "Nghe bản nhẹ (hình đen + giọng), nhận cả video dài hơn 1 giờ. Cần Meta AI đã đăng nhập." },
  { khoa: "grok_nghe", ten: "Grok nghe âm thanh", mo: "Lấy lời gốc và cảm xúc khi Meta AI lỗi. Cần Grok đã đăng nhập." },
  { khoa: "qwen_nghe", ten: "Qwen nghe âm thanh", mo: "Khi Meta AI và Grok không cho ra lời." },
  { khoa: "ocr_ai", ten: "Đọc chữ trên hình bằng AI", mo: "Đọc phụ đề cứng bằng AI web (chậm, tốn lượt)." },
  { khoa: "deepseek_cuoi", ten: "DeepSeek đọc chữ trên hình (ngoại lệ cuối)", mo: "Khi mọi nguồn nghe đều lỗi và video có phụ đề cứng." },
];
function NguonLoiGoc() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["loi-goc-nguon"], queryFn: ({ signal }) => get<Record<string, boolean>>("/api/loi-goc/nguon", signal) });
  const d = q.data;
  const canhBao = (k: string): string | null => {
    if (!d?.[k]) return null;
    if (k === "meta_nghe" && !d.meta_dang_nhap) return "Đang bật nhưng Meta AI CHƯA đăng nhập: nguồn này đang bị bỏ qua.";
    if (k === "grok_nghe" && !d.grok_dang_nhap) return "Đang bật nhưng Grok CHƯA đăng nhập: nguồn này đang bị bỏ qua.";
    if (k === "qwen_nghe" && !d.qwen_dang_nhap) return "Đang bật nhưng Qwen CHƯA đăng nhập: nguồn này đang bị bỏ qua.";
    if (k === "deepseek_cuoi" && !d.deepseek_bat) return "Đang bật nhưng DeepSeek CHƯA bật: ngoại lệ này chưa có tác dụng.";
    return null;
  };
  return (
    <Card>
      <CardHeader icon={<Mic className="size-4" />} title="Lấy lời gốc từ video" goiY="Thứ tự: mốc phụ đề in trên hình → Meta AI nghe → Grok → Qwen → nhận dạng giọng nói → DeepSeek (ngoại lệ cuối). Nguồn lỗi thì chuyển nguồn sau." />
      {q.isPending ? (
        <SkeletonRows n={5} />
      ) : (
        <ul className="divide-y divide-line">
          {NGUON.map((n) => (
            <li key={n.khoa} className="flex items-start gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-medium">{n.ten}</div>
                <p className="text-[12px] text-subtle">{n.mo}</p>
                {canhBao(n.khoa) && <p className="text-[12px] text-warn">{canhBao(n.khoa)}</p>}
              </div>
              <Switch
                checked={!!d?.[n.khoa]}
                label={n.ten}
                onChange={async (on) => {
                  try {
                    await put("/api/loi-goc/nguon", { [n.khoa]: on });
                  } catch (e) {
                    toast(e instanceof Error ? e.message : String(e), "err");
                  }
                  qc.invalidateQueries({ queryKey: ["loi-goc-nguon"] });
                }}
              />
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- trang
export type TabAi = "thu_tu" | "web" | "key" | "loi_goc";
export const CAC_TAB_AI: { value: TabAi; label: string }[] = [
  { value: "thu_tu", label: "Thứ tự dịch" },
  { value: "web", label: "AI web chat" },
  { value: "key", label: "API key" },
  { value: "loi_goc", label: "Lấy lời từ video" },
];
export const laTabAi = (x: string | null): x is TabAi => CAC_TAB_AI.some((t) => t.value === x);

/** Nội dung từng tab cài đặt AI, nhúng vào trang AI & hệ thống (29/11/2026, người dùng: "gộp /ai vào quản lý chung luôn"). */
export function NoiDungAi({ tab }: { tab: TabAi }) {
  if (tab === "web")
    return (
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 2xl:grid-cols-3">
        {AI_WEB.map((c) => (
          <TheAiWeb key={c.id} c={c} />
        ))}
      </div>
    );
  if (tab === "key") return <ApiKey />;
  if (tab === "loi_goc") return <NguonLoiGoc />;
  return <ThuTuDich />;
}

/** /ai (trang "AI dịch" cũ, link cũ và link server `ai.html`): chuyển sang đúng tab của trang AI & hệ thống. */
export function AiDich() {
  const [sp] = useSearchParams();
  const tab = sp.get("tab");
  return <Navigate to={`/he-thong?tab=${laTabAi(tab) ? tab : "thu_tu"}`} replace />;
}
