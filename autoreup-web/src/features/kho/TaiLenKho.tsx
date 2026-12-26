// Tab "Từ máy tính" của trang Tải video (26/12/2026, người dùng: "có thể thêm upload trong máy được không"): kéo thả hoặc chọn nhiều file video,
// lưu lần lượt vào Kho thành video gốc như video lưu từ link. Hàng tải và phần gửi nằm ở tai-len.ts.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { Archive, FileVideo, FolderOpen, RotateCcw, Trash2, Upload, X } from "lucide-react";
import { khoa, useQuyTrinhNhe } from "@/api/queries";
import { CHI_DOC } from "@/lib/env";
import { cn } from "@/lib/cn";
import { dungLuong, phanTram } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Field, Meter } from "@/components/ui/core";
import type { Tone } from "@/components/ui/tone";
import { donHangTaiLen, DUOI_VIDEO, huyTaiLen, themTaiLen, thuLaiTaiLen, useHangTaiLen, type MucTaiLen } from "./tai-len";

const NHAN: Record<MucTaiLen["tt"], { nhan: string; tone: Tone }> = {
  cho: { nhan: "Chờ", tone: "idle" },
  gui: { nhan: "Đang gửi", tone: "run" },
  xu_ly: { nhan: "Đang lưu", tone: "run" },
  xong: { nhan: "Đã vào Kho", tone: "ok" },
  da_co: { nhan: "Đã có sẵn", tone: "warn" },
  loi: { nhan: "Lỗi", tone: "err" },
  huy: { nhan: "Đã huỷ", tone: "idle" },
};

function Dong({ m }: { m: MucTaiLen }) {
  const s = NHAN[m.tt];
  const chay = m.tt === "gui" || m.tt === "xu_ly";
  return (
    <li className="flex items-start gap-2.5 px-4 py-2.5">
      <div className="mt-0.5 w-[92px] shrink-0">
        <Badge tone={s.tone} dot={!chay} spin={chay}>
          {s.nhan}
        </Badge>
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-fg" title={m.file.name}>
            {m.file.name}
          </span>
          <span className="so shrink-0 text-[11.5px] text-subtle">{dungLuong(m.file.size)}</span>
        </div>
        {m.tt === "gui" && (
          <div className="mt-1.5 flex items-center gap-2 text-[11.5px] text-run">
            <Meter value={m.phan} tone="run" label={`Đã gửi ${m.file.name}`} />
            <span className="so w-9 shrink-0 text-right">{phanTram(m.phan)}</span>
          </div>
        )}
        {m.ghiChu && <p className="mt-1 text-[12px] leading-5 text-muted">{m.ghiChu}</p>}
        {m.loi && <p className="mt-1 text-[12px] leading-5 text-err">{m.loi}</p>}
      </div>
      <div className="flex shrink-0 items-center gap-1">
        {m.item && (
          <Link to={`/kho?mo=${encodeURIComponent(m.item)}`} className="inline-flex h-7 items-center gap-1 rounded-md border border-line bg-surface-2 px-2 text-[12px] font-medium hover:border-line-strong">
            <Archive className="size-3.5" /> Mở ở Kho
          </Link>
        )}
        {(m.tt === "loi" || m.tt === "huy") && (
          <Button size="xs" variant="ghost" icon={<RotateCcw className="size-3" />} onClick={() => thuLaiTaiLen(m)}>
            Thử lại
          </Button>
        )}
        {(m.tt === "cho" || chay) && (
          <Button size="xs" variant="ghost" icon={<X className="size-3" />} onClick={() => huyTaiLen(m)}>
            Huỷ
          </Button>
        )}
      </div>
    </li>
  );
}

export function TaiLenKho() {
  const qc = useQueryClient();
  const hang = useHangTaiLen();
  const dsQt = useQuyTrinhNhe();
  const chon = useRef<HTMLInputElement>(null);
  const [qt, setQt] = useState("");
  const [keo, setKeo] = useState(false);
  useEffect(() => {
    if (qt && dsQt.data && !dsQt.data.some((w) => w.id === qt)) setQt("");
  }, [qt, dsQt.data]);
  const them = (fs: FileList | null) => {
    if (fs?.length && !CHI_DOC)
      themTaiLen([...fs], qt, () => {
        for (const k of [["kho"], ["kho-link"], khoa.luuGanDay, ["hoat-dong"]]) qc.invalidateQueries({ queryKey: k });
      });
  };
  const xong = hang.filter((m) => !["cho", "gui", "xu_ly"].includes(m.tt)).length;

  return (
    <>
      <div
        className={cn("flex flex-col items-center gap-2 rounded-lg border border-dashed px-4 py-8 text-center transition-colors", keo ? "border-accent bg-accent/8" : "border-line-strong bg-surface-2")}
        onDragOver={(e) => {
          e.preventDefault();
          setKeo(true);
        }}
        onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && setKeo(false)}
        onDrop={(e) => {
          e.preventDefault();
          setKeo(false);
          them(e.dataTransfer.files);
        }}
      >
        <Upload className="size-7 text-subtle" />
        <p className="text-[13.5px] font-medium">Kéo thả video vào đây</p>
        <Button variant="primary" size="md" icon={<FolderOpen className="size-4" />} disabled={CHI_DOC} onClick={() => chon.current?.click()}>
          Chọn file từ máy
        </Button>
        <p className="text-[12px] text-subtle">{DUOI_VIDEO.map((d) => d.slice(1)).join(", ")} · tối đa 20 GB mỗi file · chọn được nhiều file</p>
        {CHI_DOC && <p className="text-[12px] text-warn">Đang ở chế độ chỉ đọc nên không tải lên được.</p>}
        <input
          ref={chon}
          type="file"
          multiple
          hidden
          accept={["video/*", ...DUOI_VIDEO].join(",")}
          aria-label="Chọn file video"
          onChange={(e) => {
            them(e.target.files);
            e.target.value = ""; // chọn lại đúng file đó vẫn nhận
          }}
        />
      </div>
      <Field
        className="mt-3"
        label="Quy trình xử lý (chọn trước khi thêm file)"
        hint={qt ? "Video thêm từ giờ chỉ do quy trình này xử lý." : "Không gán: chỉ quy trình có nguồn «Máy tính» hoặc nhận mọi nguồn mới tự lấy video. Gán sau được ở Kho."}
      >
        <select className="o-nhap" value={qt} onChange={(e) => setQt(e.target.value)}>
          <option value="">Theo nguồn của quy trình (không gán)</option>
          {(dsQt.data ?? []).map((w) => (
            <option key={w.id} value={w.id}>
              {w.name || w.id} · {w.mode === "original" ? "giữ video gốc" : "dịch & lồng tiếng"}
            </option>
          ))}
        </select>
      </Field>
      {hang.length > 0 && (
        <Card as="div" className="mt-4">
          <CardHeader
            icon={<FileVideo className="size-4" />}
            title="File đã chọn"
            sub={`${xong}/${hang.length} file đã xong`}
            actions={
              xong > 0 && (
                <Button size="xs" variant="ghost" icon={<Trash2 className="size-3.5" />} onClick={donHangTaiLen}>
                  Ẩn file đã xong
                </Button>
              )
            }
          />
          <ul className="max-h-[420px] divide-y divide-line overflow-y-auto">
            {hang.map((m) => (
              <Dong key={m.ma} m={m} />
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
