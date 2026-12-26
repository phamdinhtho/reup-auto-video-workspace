// Vỏ của trang đang mở trong AppShell: khung chờ khi chunk của trang còn đang tải (các trang tải muộn, xem App.tsx) và bộ bắt lỗi để một trang hỏng
// (lỗi khi vẽ, hoặc không tải được chunk vì giao diện vừa build lại / mất kết nối) chỉ làm hỏng vùng nội dung, thanh bên và thanh trên vẫn dùng được.
import { Component, Suspense, type ReactNode } from "react";
import { Card, ErrorBox, Skeleton, SkeletonRows } from "@/components/ui/core";

/** Lỗi tải chunk của trang (Vite / trình duyệt báo bằng tiếng Anh, khác nhau theo trình duyệt). */
const LOI_TAI_CHUNK = /dynamically imported module|Importing a module script failed|error loading dynamically|Failed to fetch/i;

function loiTiengViet(loi: unknown): Error {
  const msg = loi instanceof Error ? loi.message : String(loi ?? "");
  if (LOI_TAI_CHUNK.test(msg)) return new Error("Không tải được trang này: giao diện vừa được cập nhật hoặc mất kết nối tới máy chủ giao diện. Bấm Thử lại để tải lại.");
  return new Error(`Trang gặp lỗi khi hiển thị: ${msg || "lỗi không rõ"}. Bấm Thử lại để tải lại trang.`);
}

class BatLoiTrang extends Component<{ khoa: string; children: ReactNode }, { loi: Error | null }> {
  state: { loi: Error | null } = { loi: null };

  static getDerivedStateFromError(loi: unknown) {
    return { loi: loiTiengViet(loi) };
  }

  componentDidUpdate(truoc: { khoa: string }) {
    if (truoc.khoa !== this.props.khoa && this.state.loi) this.setState({ loi: null });   // sang trang khác thì thử vẽ lại
  }

  render() {
    if (this.state.loi) return <ErrorBox error={this.state.loi} onRetry={() => window.location.reload()} />;
    return this.props.children;
  }
}

function ChoTrang() {
  return (
    <div aria-busy="true" aria-label="Đang tải trang">
      <Skeleton className="mb-2 h-7 w-64" />
      <Skeleton className="mb-5 h-4 w-96" />
      <Card>
        <SkeletonRows n={6} />
      </Card>
    </div>
  );
}

export function KhungTrang({ khoa, children }: { khoa: string; children: ReactNode }) {
  return (
    <BatLoiTrang khoa={khoa}>
      <Suspense fallback={<ChoTrang />}>{children}</Suspense>
    </BatLoiTrang>
  );
}
