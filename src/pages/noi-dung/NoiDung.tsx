// Trang Nội dung (tầng Studio): kế hoạch bài đăng cho từng Page, viết bằng Claude (dự phòng ChatGPT), ảnh minh hoạ bằng Gemini (dự phòng Meta AI),
// đăng lên Page Facebook với nhiều lớp chặn. Năm tab: Bài viết, Page, Prompt, Kết nối & lịch, Nhật ký.
import { useEffect, type ReactNode } from "react";
import { useSearchParams } from "react-router";
import { legacy } from "@/lib/env";
import { Badge, Card, Empty, PageHeader, Seg, SkeletonRows } from "@/components/ui/core";
import { BaiViet } from "./BaiViet";
import { TabKetNoi, TabNhatKy, TabPage, TabPrompt } from "./CauHinh";
import { useTongQuanNd, useTrangNd } from "./chung";

type Tab = "bai" | "page" | "prompt" | "ket_noi" | "nhat_ky";

export function NoiDung() {
  const [sp, setSp] = useSearchParams();
  const tab = (["bai", "page", "prompt", "ket_noi", "nhat_ky"].includes(sp.get("tab") ?? "") ? sp.get("tab") : "bai") as Tab;
  const trangQ = useTrangNd();
  const tq = useTongQuanNd();
  const trang = trangQ.data ?? [];
  const trangId = sp.get("page") ?? trang[0]?.id ?? "";
  const dat = (k: string, v: string | null) => {
    const s = new URLSearchParams(sp);
    if (v) s.set(k, v);
    else s.delete(k);
    setSp(s, { replace: true });
  };
  useEffect(() => {
    if (!sp.get("page") && trang[0]) dat("page", trang[0].id);
  }, [trang.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const noi: Record<Tab, ReactNode> = {
    bai: trang.length ? (
      <BaiViet trang={trang} trangId={trangId} setTrangId={(id) => dat("page", id)} />
    ) : (
      <Card>
        <Empty title="Chưa có Page nào">Thêm Page ở tab Page (hoặc nhập Page Facebook đã lưu ở Nơi đăng).</Empty>
      </Card>
    ),
    page: <TabPage trang={trang} />,
    prompt: <TabPrompt trang={trang} />,
    ket_noi: <TabKetNoi />,
    nhat_ky: <TabNhatKy />,
  };
  return (
    <>
      <PageHeader
        title="Nội dung"
        sub="Kế hoạch bài đăng cho từng Page: AI lập danh sách chủ đề, viết bài, tạo ảnh minh hoạ; bạn duyệt rồi đăng (hoặc bật tự đăng sau khi đã chạy thử)."
        actions={
          <>
            {tq.data?.lich.tam_dung && <Badge tone="warn">Lịch đang tạm dừng</Badge>}
            {(tq.data?.viec_dang_mo ?? 0) > 0 && (
              <Badge tone="run" dot pulse>
                {tq.data!.viec_dang_mo} việc đang chạy
              </Badge>
            )}
            {(tq.data?.facebook.chua_nhap ?? 0) > 0 && <Badge tone="accent">{tq.data!.facebook.chua_nhap} Page Facebook chưa nhập</Badge>}
            <a href={legacy("noi-dung.html")} target="_blank" rel="noreferrer" className="text-[12px] text-subtle hover:text-muted">
              Bản cũ
            </a>
          </>
        }
      />
      <Seg
        className="mb-4"
        size="md"
        value={tab}
        onChange={(v) => dat("tab", v === "bai" ? null : v)}
        items={[
          { value: "bai", label: "Bài viết" },
          { value: "page", label: "Page", count: trang.length },
          { value: "prompt", label: "Prompt" },
          { value: "ket_noi", label: "Kết nối & lịch" },
          { value: "nhat_ky", label: "Nhật ký" },
        ]}
      />
      {trangQ.isPending ? (
        <Card>
          <SkeletonRows n={6} />
        </Card>
      ) : (
        noi[tab]
      )}
    </>
  );
}
