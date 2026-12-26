// Cài đặt (30/11/2026, người dùng: "còn thiếu menu setting"). Giao diện cũ có hộp Cài đặt (nút bánh răng) ở mọi trang. Khi chuyển sang React, phần nào đã có
// chỗ ở trang khác thì giữ ở đó (AI, thông báo, sao lưu CSDL; giọng đọc / phụ đề / đầu ra nay là tuỳ chọn của từng quy trình). Ba phần CHƯA có chỗ nào được
// dựng ở đây: cookie đăng nhập để TẢI video (yt-dlp), tải Bilibili qua snapwc.com, sao lưu / khôi phục cấu hình. Cuối trang là lối tắt tới các cài đặt khác.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { ArchiveRestore, Bell, Bot, Cookie, Download, ExternalLink, FileUp, HardDriveDownload, KeyRound, Languages, LogIn, Mic, Minimize2, PenLine, RefreshCw, Send, Settings2, Trash2, Volume2, Workflow, X } from "lucide-react";
import { get } from "@/lib/api";
import { useCookie, useDangNhapCookie, useGiongDoc, useNgonNguLongTieng, useSnapwc, useTrinhDuyet } from "@/api/queries";
import { useThaoTac } from "@/api/thao-tac";
import type { CookieNenTang } from "@/api/types";
import { useToast } from "@/components/ui/feedback";
import { Badge, Button, Card, CardHeader, Dot, ErrorBox, GoiY, LinkButton, PageHeader, Seg, SkeletonRows, Switch, Xoay } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";
import { docVanBanNgheThu, ghiVanBanNgheThu, nhomTheoKieu, NutNgheThu, tenGiong, useDungKhiRoi, VAN_BAN_TOI_DA, vungGiong, type GioiTinh } from "@/features/giong/NgheThu";
import { useManHinhKhiDangNhap } from "@/features/ManHinhChrome";
import { SNAPWC } from "@/features/video/kho-luu";
import { docLuu, ghiLuu } from "@/lib/clipboard";
import { cn } from "@/lib/cn";
import { so, tuongDoi } from "@/lib/format";

const NGUON_COOKIE: Record<string, string> = { file: "file đã nhập", env: "biến môi trường", browser: "đọc từ trình duyệt" };
const ngayVN = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString("vi-VN") : "");

/** Hạn của cookie đăng nhập (chỉ cookie trong file mới biết hạn). */
function hanCookie(p: CookieNenTang): { tone: Tone; nhan: string } | null {
  if (!p.file || !p.expires_at) return null;
  const d = ngayVN(p.expires_at);
  if (p.expired) return { tone: "err", nhan: `Hết hạn ${d}` };
  if (p.expiring_soon) return { tone: "warn", nhan: `Sắp hết hạn ${d}` };
  return { tone: "ok", nhan: `Còn hạn tới ${d}` };
}

export function CaiDat() {
  return (
    <>
      <PageHeader
        title="Cài đặt"
        goiY="Cài đặt chung của AutoReup trên máy này. Cài đặt AI, thông báo, nơi đăng và tuỳ chọn của từng quy trình nằm ở trang riêng: xem lối tắt cuối trang."
      />
      <div className="space-y-5">
        <CuaSoTrinhDuyet />
        <CookieTaiVideo />
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
          <TaiQuaSnapwc />
          <SaoLuuCauHinh />
        </div>
        <NgheThuGiong />
        <LoiTat />
      </div>
    </>
  );
}

// ---------------------------------------------------------------- Cửa sổ trình duyệt (14/12/2026)
function CuaSoTrinhDuyet() {
  const s = useTrinhDuyet();
  const { batTatThuNho } = useThaoTac();
  const d = s.data;
  const canhBao = !d
    ? null
    : d.minimized === undefined
      ? "Server AutoReup chưa nạp bản có công tắc này: đợi máy rảnh để server tự nạp, hoặc khởi động lại."
      : d.minimized_locked
        ? "Đang do biến môi trường quyết định (TRINH_DUYET_THU_NHO hoặc WEBCHAT_SHOW) nên không đổi được ở đây."
        : !d.enabled
          ? "Chỉ có tác dụng khi bật trình duyệt dùng chung (đang tắt)."
          : null;
  return (
    <Card>
      <CardHeader
        icon={<Minimize2 className="size-4" />}
        title="Thu nhỏ cửa sổ trình duyệt"
        sub={d ? (d.minimized ? "Đang bật: cửa sổ nằm ở taskbar, bấm vào khi muốn xem" : d.visible ? "Đang tắt: cửa sổ hiện lên màn hình" : "Đang tắt: cửa sổ chạy ẩn ngoài màn hình") : undefined}
        goiY="Áp dụng cho cửa sổ AI web và cửa sổ đăng bài của trình duyệt dùng chung; vẫn dùng chung một hồ sơ nên không phải đăng nhập lại. Đổi công tắc thì các cửa sổ đang mở đổi theo, việc đang chạy không bị cắt. Cửa sổ đăng nhập vẫn hiện lên vì cần bạn thao tác."
        actions={d ? <Switch checked={!!d.minimized} disabled={!!canhBao} label="Thu nhỏ cửa sổ trình duyệt xuống taskbar" onChange={(v) => batTatThuNho(v)} /> : null}
      />
      {s.isPending ? (
        <SkeletonRows n={1} />
      ) : s.isError ? (
        <ErrorBox error={s.error} onRetry={() => s.refetch()} className="m-4" />
      ) : (
        canhBao && <p className="px-4 py-3 text-[12px] text-warn">{canhBao}</p>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- Cookie để tải video
// bảng 4 cột từ xl; hẹp hơn (điện thoại, máy tính bảng) mỗi nền tảng: tên + hạn trên một hàng, mô tả và nút thao tác xuống dưới
const COT_COOKIE = "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5 xl:grid-cols-[110px_minmax(0,1fr)_170px_280px] xl:gap-3";

function CookieTaiVideo() {
  const ck = useCookie();
  const dn = useDangNhapCookie();
  const { lamMoi, nhapCookie, xoaCookie, dangNhapCookie, huyDangNhapCookie, lamMoiCookie } = useThaoTac();
  const toast = useToast();
  const tep = useRef<HTMLInputElement>(null);
  const [dangLamMoi, setDangLamMoi] = useState<string | null>(null);
  const d = dn.data;
  const cho = d?.state === "waiting";
  const hoTro = d?.supported ?? [];
  useManHinhKhiDangNhap(d && (cho ? d.platform || "nền tảng" : null));

  // cửa sổ đăng nhập vừa xong (hay thất bại): đọc lại số cookie và hạn
  const trangThaiTruoc = useRef(d?.state);
  useEffect(() => {
    if (trangThaiTruoc.current === "waiting" && d?.state && d.state !== "waiting") lamMoi("cookie", "chu-y");
    trangThaiTruoc.current = d?.state;
  }, [d?.state, lamMoi]);

  const chonTep = async (f: File | undefined) => {
    if (!f) return;
    if (f.size > 2_000_000) {
      toast("File quá lớn (tối đa 2 MB), có thể không phải cookies.txt", "err");
      return;
    }
    nhapCookie(await f.text());
  };
  const lamMoiMot = async (nenTang: string) => {
    setDangLamMoi(nenTang);
    await lamMoiCookie(nenTang);
    setDangLamMoi(null);
  };

  const ds = ck.data?.platforms ?? [];
  const coCookie = ds.filter((p) => p.source).length;
  const hetHan = ds.filter((p) => p.file && p.expired).length;
  const sapHet = ds.filter((p) => p.file && !p.expired && p.expiring_soon).length;
  // thông báo của lần đăng nhập gần đây (đang chờ, hoặc xong / lỗi trong 30 phút qua)
  const hienThongBao = !!d && d.state !== "idle" && (cho || Date.now() / 1000 - d.started_at < 30 * 60);

  return (
    <Card>
      <CardHeader
        icon={<Cookie className="size-4" />}
        title="Đăng nhập để tải video (cookie)"
        sub={ck.data ? [`${coCookie}/${ds.length} nền tảng có cookie`, hetHan ? `${hetHan} đã hết hạn` : null, sapHet ? `${sapHet} sắp hết hạn` : null].filter(Boolean).join(" · ") : undefined}
        goiY={
          <>
            Dùng khi tải và phân tích video: YouTube (lúc bị đòi «xác minh không phải bot»), Douyin, video cần đăng nhập. Chỉ dùng <b>tài khoản phụ</b>; cookie chỉ nằm trên
            máy này, giao diện không bao giờ thấy giá trị. «Đăng nhập» mở một cửa sổ trình duyệt riêng của AutoReup để bạn đăng nhập rồi tự lấy cookie; cookie lấy cách này
            được tự làm mới khi sắp hết hạn, cookie nhập bằng file thì không. Đăng nhập để ĐĂNG bài nằm ở trang Đăng & nơi đăng.
          </>
        }
        actions={
          <>
            <Button size="sm" icon={<FileUp className="size-3.5" />} onClick={() => tep.current?.click()} title="Chọn MỘT file cookies.txt (định dạng Netscape); AutoReup tự tách theo nền tảng">
              Nhập file cookies.txt
            </Button>
            <input
              ref={tep}
              type="file"
              accept=".txt,text/plain"
              hidden
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";   // chọn lại đúng file đó vẫn kích hoạt được
                chonTep(f);
              }}
            />
          </>
        }
      />
      {ck.isPending ? (
        <SkeletonRows n={5} />
      ) : ck.isError ? (
        <ErrorBox error={ck.error} onRetry={() => ck.refetch()} className="m-4" />
      ) : (
        <>
          <div className={cn(COT_COOKIE, "hidden border-b border-line bg-surface-2 px-4 py-2 xl:grid")}>
            {["Nền tảng", "Cookie", "Hạn đăng nhập", ""].map((h, i) => (
              <span key={i} className="nhan-nho">
                {h}
              </span>
            ))}
          </div>
          <ul className="divide-y divide-line">
            {ds.map((p) => {
              const han = hanCookie(p);
              const duocDangNhap = hoTro.includes(p.platform);
              const dangDoiNenTangNay = cho && d?.platform === p.platform;
              const moTa = p.source
                ? [p.file && p.count != null ? `${so(p.count)} cookie` : null, NGUON_COOKIE[p.source] ?? p.source, p.source === "file" && p.updated_at ? `cập nhật ${ngayVN(p.updated_at)}` : null]
                    .filter(Boolean)
                    .join(" · ")
                : "Chưa có";
              return (
                <li key={p.platform} className={cn(COT_COOKIE, "px-4 py-2.5")}>
                  <span className="flex min-w-0 items-center gap-2 max-xl:col-start-1 max-xl:row-start-1">
                    <Dot tone={!p.source ? "idle" : (han?.tone ?? "ok")} />
                    <span className="truncate text-[13px] font-semibold">{p.platform}</span>
                  </span>
                  <span className={cn("truncate text-[12px] max-xl:col-span-2", p.source ? "text-muted" : "text-subtle")} title={moTa}>
                    {moTa}
                    {!duocDangNhap && <span className="text-subtle"> · chỉ nhập bằng file</span>}
                  </span>
                  <span className="max-xl:col-start-2 max-xl:row-start-1">{han ? <Badge tone={han.tone}>{han.nhan}</Badge> : <span className="text-[12px] text-subtle">{p.file ? "Không ghi hạn" : "–"}</span>}</span>
                  <div className="flex flex-wrap items-center justify-end gap-1.5 max-xl:col-span-2 max-xl:justify-start">
                    {duocDangNhap && p.file && (
                      <Button
                        size="xs"
                        icon={<RefreshCw className="size-3.5" />}
                        loading={dangLamMoi === p.platform}
                        disabled={cho || (!!dangLamMoi && dangLamMoi !== p.platform)}
                        title="Mở trình duyệt ẩn bằng phiên đã đăng nhập để gia hạn cookie, không cần thao tác (cỡ 10 giây)"
                        onClick={() => lamMoiMot(p.platform)}
                      >
                        Làm mới
                      </Button>
                    )}
                    {duocDangNhap && (
                      <Button
                        size="xs"
                        variant={p.file ? "secondary" : "subtle"}
                        icon={dangDoiNenTangNay ? <Xoay nho /> : <LogIn className="size-3.5" />}
                        disabled={cho}
                        title={`Mở cửa sổ trình duyệt riêng của AutoReup để đăng nhập ${p.platform} (nên dùng tài khoản phụ); cookie được lấy và lưu tự động`}
                        onClick={() => dangNhapCookie(p.platform)}
                      >
                        {p.file ? "Đăng nhập lại" : "Đăng nhập"}
                      </Button>
                    )}
                    {p.file && (
                      <Button size="xs" variant="ghost" icon={<Trash2 className="size-3.5" />} aria-label={`Xoá cookie ${p.platform}`} title={`Xoá cookie ${p.platform}`} onClick={() => xoaCookie(p.platform)}>
                        Xoá
                      </Button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
          {ck.data?.browser && (
            <p className="border-t border-line px-4 py-2 text-[12px] text-muted">
              Server còn đọc cookie từ trình duyệt «{ck.data.browser}» (biến môi trường COOKIES_FROM_BROWSER) cho nền tảng chưa có file.
            </p>
          )}
        </>
      )}
      {hienThongBao && d && (
        <div className={cn("flex items-center gap-2.5 border-t border-line px-4 py-2.5 text-[12.5px]", d.state === "failed" ? "text-err" : d.state === "done" ? "text-ok" : "text-fg")} role="status">
          {cho ? <Xoay nho /> : <Dot tone={d.state === "failed" ? "err" : "ok"} />}
          <span className="min-w-0 flex-1">{d.message || (cho ? `Đang chờ đăng nhập ${d.platform ?? ""}...` : "")}</span>
          {cho && (
            <Button size="xs" icon={<X className="size-3.5" />} onClick={() => huyDangNhapCookie()}>
              Huỷ đăng nhập
            </Button>
          )}
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- snapwc.com
const TEN_SNAPWC: Record<string, string> = { bilibili: "Bilibili", youtube: "YouTube", facebook: "Facebook", tiktok: "TikTok" };

function TaiQuaSnapwc() {
  const s = useSnapwc();
  const { batTatSnapwc } = useThaoTac();
  const d = s.data;
  const canhBao = d
    ? [
        !d.env_enabled && "Đang tắt bằng biến môi trường SNAPWC=0 khi khởi động server.",
        d.env_enabled && !d.browser && "Không tìm thấy Edge hoặc Chrome trên máy nên không dùng được.",
        d.cooldown_seconds > 0 && `Tạm nghỉ ${Math.ceil(d.cooldown_seconds / 60)} phút vì dịch vụ vừa lỗi liên tiếp.`,
      ].filter((x): x is string => !!x)
    : [];
  return (
    <Card>
      <CardHeader
        icon={<Download className="size-4" />}
        title="Tải Bilibili qua snapwc.com"
        sub={d ? (d.enabled && d.env_enabled ? `Đang ưu tiên${d.last_ok_at ? ` · tải được gần nhất ${tuongDoi(d.last_ok_at)}` : ""}` : "Đang tắt: chỉ tải trực tiếp từ Bilibili") : undefined}
        goiY="Bilibili hay ghìm hoặc cắt luồng tải trực tiếp. Khi bật, AutoReup mở snapwc.com trong một cửa sổ trình duyệt riêng để lấy MỘT file mp4 gộp sẵn hình và tiếng; bản 1080 tải trực tiếp vẫn được thử trước nếu có. Link video được gửi cho dịch vụ này. Lỗi hoặc gặp captcha thì tự quay về tải trực tiếp."
        actions={d ? <Switch checked={d.enabled && d.env_enabled} disabled={!d.env_enabled || !d.browser} label="Ưu tiên tải Bilibili qua snapwc.com" onChange={(v) => batTatSnapwc(v)} /> : null}
      />
      {s.isPending ? (
        <SkeletonRows n={2} />
      ) : s.isError ? (
        <ErrorBox error={s.error} onRetry={() => s.refetch()} className="m-4" />
      ) : (
        <div className="space-y-2 px-4 py-3">
          {canhBao.map((c) => (
            <p key={c} className="text-[12px] text-warn">
              {c}
            </p>
          ))}
          {d?.last_error && (
            <p className="truncate text-[12px] text-err" title={d.last_error}>
              Lỗi gần nhất: {d.last_error}
            </p>
          )}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[12px] text-muted">Lấy link tải tay (dán ở Tải video):</span>
            {Object.entries(SNAPWC).map(([k, v]) => (
              <LinkButton key={k} href={`https://snapwc.com/vi/${v}`} icon={<ExternalLink className="size-3" />}>
                {TEN_SNAPWC[k] ?? k}
              </LinkButton>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- Sao lưu cấu hình
function ngayHomNay() {
  const n = new Date();
  return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, "0")}-${String(n.getDate()).padStart(2, "0")}`;
}

function SaoLuuCauHinh() {
  const { khoiPhucCauHinh } = useThaoTac();
  const toast = useToast();
  const tep = useRef<HTMLInputElement>(null);
  const [dangTao, setDangTao] = useState(false);
  const [dangKhoiPhuc, setDangKhoiPhuc] = useState(false);

  /** Tải bản sao lưu về máy (chỉ đọc ở server). */
  const taiBanSao = async () => {
    setDangTao(true);
    try {
      const d = await get<Record<string, unknown>>("/api/backup");
      const url = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `autoreup-backup-${ngayHomNay()}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
      const dem = (k: string) => (Array.isArray(d[k]) ? (d[k] as unknown[]).length : 0);
      toast(`Đã tạo bản sao lưu: ${dem("profiles")} kênh, ${dem("workflows")} quy trình`, "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    } finally {
      setDangTao(false);
    }
  };

  const chonTep = async (f: File | undefined) => {
    if (!f) return;
    if (f.size > 2 * 1024 * 1024) {
      toast("File quá lớn, không phải file sao lưu của AutoReup", "err");
      return;
    }
    let bundle: unknown;
    try {
      bundle = JSON.parse(await f.text());
    } catch {
      toast("File không đọc được: không phải JSON", "err");
      return;
    }
    if (!bundle || typeof bundle !== "object" || (bundle as { app?: unknown }).app !== "AutoReup") {
      toast("Đây không phải file sao lưu của AutoReup", "err");
      return;
    }
    setDangKhoiPhuc(true);
    try {
      await khoiPhucCauHinh(bundle as Record<string, unknown>);
    } finally {
      setDangKhoiPhuc(false);
    }
  };

  return (
    <Card>
      <CardHeader
        icon={<HardDriveDownload className="size-4" />}
        title="Sao lưu cấu hình"
        goiY="Một file JSON gồm kênh đã lưu, quy trình (không có lịch sử chạy), lịch lấy video cũ và cấu hình gửi Studio, để chuyển sang máy khác hay quay lại bản trước. Không có cookie, khoá API, video, việc lịch, nơi đăng và Nội dung. Cơ sở dữ liệu chính còn được sao lưu tự động mỗi ngày (xem Hệ thống)."
      />
      <div className="flex flex-wrap items-center gap-2 px-4 py-3">
        <Button icon={<Download className="size-3.5" />} loading={dangTao} onClick={taiBanSao}>
          Tải bản sao lưu
        </Button>
        <Button icon={<ArchiveRestore className="size-3.5" />} loading={dangKhoiPhuc} onClick={() => tep.current?.click()}>
          Khôi phục từ file
        </Button>
        <input
          ref={tep}
          type="file"
          accept=".json,application/json"
          hidden
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            chonTep(f);
          }}
        />
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------- Nghe thử giọng lồng tiếng (30/11/2026)
type LocGioi = "tat_ca" | GioiTinh;
const KHOA_NGON_NGU = "autoreup-web-nghe-thu-ngon-ngu";

/** Mọi giọng AutoReup đọc được, theo ngôn ngữ và phong cách, mỗi giọng một nút loa. Chỉ để NGHE: giọng của từng quy trình chọn ở hộp Sửa quy trình. */
function NgheThuGiong() {
  useDungKhiRoi();
  const giong = useGiongDoc();
  const nn = useNgonNguLongTieng();
  const ngonNgu = nn.data?.languages ?? [{ code: "vi", name: "Tiếng Việt" }];
  const [lang, datLang] = useState(() => docLuu(KHOA_NGON_NGU, "vi"));
  const [gioi, setGioi] = useState<LocGioi>("tat_ca");
  const [tocDo, setTocDo] = useState(0);
  const [vanBan, datVanBan] = useState(docVanBanNgheThu);
  const setLang = (v: string) => {
    datLang(v);
    ghiLuu(KHOA_NGON_NGU, v);
  };
  const setVanBan = (v: string) => {
    datVanBan(v);
    ghiVanBanNgheThu(v);
  };
  const tatCa = giong.data?.[lang] ?? [];
  const ds = tatCa.filter((g) => gioi === "tat_ca" || g.gender === gioi);
  const tenNn = ngonNgu.find((x) => x.code === lang)?.name ?? lang;

  return (
    <Card>
      <CardHeader
        icon={<Volume2 className="size-4" />}
        title="Nghe thử giọng lồng tiếng"
        sub={giong.data ? `${so(tatCa.length)} giọng ${tenNn}` : undefined}
        goiY="Nghe mọi giọng AutoReup đọc được. Giọng dùng khi lồng tiếng chọn riêng cho từng quy trình (hộp Sửa quy trình ở Việc lịch › Xử lý video, cũng có nút loa); «Mặc định» là giọng máy chủ dùng khi quy trình không chọn riêng. Giọng VieNeu chạy trên máy, giọng Microsoft (edge-tts) cần mạng. Lần nghe đầu của giọng VieNeu có thể mất vài giây."
      />
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
        <select className="o-nhap-nho w-52" aria-label="Ngôn ngữ" value={lang} onChange={(e) => setLang(e.target.value)}>
          {ngonNgu.map((l) => (
            <option key={l.code} value={l.code}>
              {l.name}
            </option>
          ))}
        </select>
        <Seg<LocGioi>
          value={gioi}
          onChange={setGioi}
          items={[
            { value: "tat_ca", label: "Tất cả" },
            { value: "Female", label: "Nữ" },
            { value: "Male", label: "Nam" },
          ]}
        />
        <label className="flex items-center gap-2 text-[12.5px] text-muted">
          Tốc độ <span className="so w-10 text-fg">{tocDo > 0 ? "+" : ""}{tocDo}%</span>
          <input type="range" min={-50} max={50} step={5} value={tocDo} onChange={(e) => setTocDo(Number(e.target.value))} className="w-36 accent-[var(--btn)]" aria-label="Tốc độ đọc" />
        </label>
      </div>
      <div className="border-b border-line px-4 py-3">
        <div className="mb-1.5 flex items-center gap-2">
          <label htmlFor="van-ban-nghe-thu" className="text-[12.5px] font-medium text-fg">
            Văn bản nghe thử
          </label>
          <GoiY>
            Để trống thì loa đọc một câu mẫu của ngôn ngữ. Có chữ thì loa đọc chữ này, mỗi dòng đọc riêng như lúc lồng tiếng (số thứ tự và mốc thời gian .srt tự bỏ, chỉ đọc khoảng
            1200 ký tự đầu). Dùng cho mọi nút loa, kể cả ở hộp Sửa quy trình; chỉ nhớ trên trình duyệt này.
          </GoiY>
          {vanBan && (
            <Button size="xs" variant="ghost" className="ml-auto" onClick={() => setVanBan("")}>
              Xoá chữ
            </Button>
          )}
        </div>
        <textarea
          id="van-ban-nghe-thu"
          className="o-nhap h-auto min-h-[64px] resize-y py-2 leading-5"
          rows={3}
          maxLength={VAN_BAN_TOI_DA}
          spellCheck={false}
          value={vanBan}
          onChange={(e) => setVanBan(e.target.value)}
          placeholder="Dán vài dòng lời thoại để nghe giọng đọc đúng nội dung của bạn"
        />
      </div>
      {giong.isPending ? (
        <SkeletonRows n={4} />
      ) : giong.isError ? (
        <ErrorBox error={giong.error} onRetry={() => giong.refetch()} className="m-4" />
      ) : !ds.length ? (
        <p className="px-4 py-6 text-center text-[12.5px] text-muted">Không có giọng {gioi === "Female" ? "nữ " : gioi === "Male" ? "nam " : ""}nào cho {tenNn}.</p>
      ) : (
        <div className="space-y-4 px-4 py-3">
          {nhomTheoKieu(ds).map(({ nhom, ds: nhomDs }) => (
            <section key={nhom}>
              <h3 className="nhan-nho mb-2">
                {nhom} · {nhomDs.length}
              </h3>
              <ul className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
                {nhomDs.map((g) => {
                  const gt = g.gender === "Male" ? "Male" : "Female";
                  return (
                    <li key={g.name} className="flex items-center gap-2.5 rounded-lg border border-line bg-surface-2 px-2.5 py-2">
                      <NutNgheThu khoa={`cd:${lang}:${g.name}`} mau={{ lang, voice: g.name, gender: gt, rate: tocDo }} nhan={tenGiong(g)} />
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-1.5">
                          <span className="truncate text-[13px] font-medium" title={g.name}>
                            {tenGiong(g)}
                          </span>
                          {g.default && <Badge tone="accent">Mặc định</Badge>}
                        </span>
                        <span className="block truncate text-[12px] text-muted">
                          {gt === "Male" ? "Nam" : "Nữ"} · {vungGiong(g)}
                        </span>
                      </span>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- Lối tắt
const LOI_TAT: { to: string; nhan: string; phu: string; icon: ReactNode }[] = [
  { to: "/ai", nhan: "Dịch & điều phối", phu: "Claude CLI: dịch, tên / mô tả, cảm xúc giọng, kiểm ảnh bìa", icon: <Languages /> },
  { to: "/ai?tab=loi_goc", nhan: "Lấy lời gốc", phu: "Máy đọc phụ đề trên hình; AI nghe Meta AI → Grok → Qwen", icon: <Mic /> },
  { to: "/ai?tab=web", nhan: "AI web chat", phu: "Đăng nhập các AI chạy trong trình duyệt", icon: <Bot /> },
  { to: "/ai?tab=key", nhan: "API key", phu: "Key AI dịch qua API (dự phòng)", icon: <KeyRound /> },
  { to: "/he-thong", nhan: "Thông báo và sao lưu CSDL", phu: "Thông báo Windows, bản tin sáng", icon: <Bell /> },
  { to: "/dang", nhan: "Nơi đăng", phu: "Kênh / Page đăng bài, đăng nhập để đăng", icon: <Send /> },
  { to: "/lich?tang=xu_ly", nhan: "Quy trình", phu: "Giọng đọc, phụ đề, đầu ra", icon: <Workflow /> },
  { to: "/noi-dung?tab=ket_noi", nhan: "Nội dung", phu: "AI viết bài, AI ảnh, lịch tự động", icon: <PenLine /> },
];

function LoiTat() {
  return (
    <Card>
      <CardHeader icon={<Settings2 className="size-4" />} title="Cài đặt ở trang khác" />
      <div className="grid grid-cols-1 gap-2 p-3 sm:grid-cols-2 xl:grid-cols-4">
        {LOI_TAT.map((l) => (
          <Link key={l.to} to={l.to} className="group flex items-start gap-2.5 rounded-lg border border-line bg-surface-2 px-3 py-2.5 transition-colors hover:border-line-strong hover:bg-surface-3">
            <span className="mt-0.5 text-subtle group-hover:text-accent [&>svg]:size-4">{l.icon}</span>
            <span className="min-w-0">
              <span className="block text-[13px] font-medium text-fg">{l.nhan}</span>
              <span className="block truncate text-[12px] text-muted" title={l.phu}>
                {l.phu}
              </span>
            </span>
          </Link>
        ))}
      </div>
    </Card>
  );
}
