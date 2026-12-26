// Màn hình của Chrome khi AutoReup chạy trong Docker (26/12/2026, người dùng: "nhúng màn hình Chrome vào giao diện AutoReup luôn").
// Chrome nằm trong container nên cửa sổ đăng nhập không hiện trên máy; hộp này nhúng noVNC (cùng địa chỉ, /man-hinh/, xem docker/nginx.conf ở gốc repo).
// Chỉ có khi server báo `screen` ở GET /api/browser. Chạy thẳng trên Windows thì mọi thứ ở đây không hiện và không làm gì.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ClipboardPaste, MonitorSmartphone } from "lucide-react";
import { useCoManHinh } from "@/api/queries";
import { CHI_DOC } from "@/lib/env";
import { Button } from "@/components/ui/core";
import { Dialog } from "@/components/ui/Dialog";
import { useToast } from "@/components/ui/feedback";

const DIA_CHI = "/man-hinh/vnc.html#autoconnect=1&resize=scale&reconnect=1&reconnect_delay=2000&path=man-hinh/websockify";

interface ManHinh {
  co: boolean;
  /** `ten`: đang đăng nhập nền tảng nào; bỏ trống = chỉ xem. */
  mo: (ten?: string) => void;
  dong: () => void;
}
const Ngu = createContext<ManHinh>({ co: false, mo: () => {}, dong: () => {} });
export const useManHinh = () => useContext(Ngu);

export function ManHinhProvider({ children }: { children: ReactNode }) {
  const co = useCoManHinh() && !CHI_DOC;
  const [hop, setHop] = useState<{ ten?: string } | null>(null);
  const mo = useCallback((ten?: string) => co && setHop({ ten }), [co]);
  const dong = useCallback(() => setHop(null), []);
  const gt = useMemo(() => ({ co, mo, dong }), [co, mo, dong]);
  return (
    <Ngu.Provider value={gt}>
      {children}
      {co && <HopManHinh open={!!hop} ten={hop?.ten} onClose={dong} />}
    </Ngu.Provider>
  );
}

/** Tự mở màn hình khi một lượt đăng nhập bắt đầu, tự đóng khi xong. `ten`: nền tảng đang chờ đăng nhập, null = không có, undefined = chưa tải xong
 *  (lượt đã chờ sẵn từ trước khi mở trang thì không tự bật hộp lên). */
export function useManHinhKhiDangNhap(ten: string | null | undefined) {
  const { mo, dong } = useManHinh();
  const truoc = useRef<string | null | undefined>(undefined);
  useEffect(() => {
    if (ten && truoc.current === null) mo(ten);
    else if (ten === null && truoc.current) dong();
    truoc.current = ten;
  }, [ten, mo, dong]);
}

function HopManHinh({ open, ten, onClose }: { open: boolean; ten?: string; onClose: () => void }) {
  const khung = useRef<HTMLIFrameElement>(null);
  const toast = useToast();
  // noVNC không tự lấy clipboard của máy: chép vào ô clipboard của nó, nó gửi sang Chrome
  const dan = async () => {
    try {
      const chu = await navigator.clipboard.readText();
      const cua = khung.current?.contentWindow as (Window & typeof globalThis) | null | undefined;
      const o = cua?.document.getElementById("noVNC_clipboard_text") as HTMLTextAreaElement | null | undefined;
      if (!cua || !o) throw new Error("Màn hình Chrome chưa sẵn sàng, thử lại sau vài giây");
      if (!chu) throw new Error("Clipboard đang trống");
      o.value = chu;
      o.dispatchEvent(new cua.Event("change"));
      toast("Đã chép sang Chrome: bấm vào ô cần nhập rồi nhấn Ctrl + V", "ok");
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      sticky
      size="full"
      title={ten ? `Đăng nhập ${ten}` : "Màn hình Chrome"}
      sub={ten ? "Đăng nhập xong thì đóng cửa sổ Chrome bên dưới (dấu ✕ của nó), hộp này tự đóng. Nên dùng tài khoản phụ." : "Chrome mà AutoReup đang dùng. Đừng đóng cửa sổ khi có việc đang chạy."}
      footer={
        <>
          <Button size="sm" icon={<ClipboardPaste className="size-3.5" />} title="Chép chữ đang có trong clipboard của máy này sang Chrome" onClick={dan}>
            Chép clipboard sang Chrome
          </Button>
          <Button size="sm" onClick={onClose}>
            Ẩn màn hình
          </Button>
        </>
      }
    >
      <iframe ref={khung} src={DIA_CHI} title="Màn hình Chrome" allow="clipboard-read; clipboard-write" className="block h-[calc(88dvh-190px)] min-h-[260px] w-full rounded-lg border border-line bg-surface-3" />
    </Dialog>
  );
}

/** Nút ở thanh trên: xem Chrome đang làm gì bất cứ lúc nào. */
export function NutManHinh() {
  const { co, mo } = useManHinh();
  if (!co) return null;
  return (
    <button
      type="button"
      onClick={() => mo()}
      title="Xem màn hình Chrome trong Docker"
      className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line px-2 text-[12px] text-muted hover:text-fg"
    >
      <MonitorSmartphone className="size-3.5" />
      <span className="max-sm:hidden">Chrome</span>
    </button>
  );
}
