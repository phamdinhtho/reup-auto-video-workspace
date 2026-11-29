// Khám phá: tìm video theo chủ đề, khu vực, nền tảng (GET /api/discover, URL tìm kiếm do server tự dựng). Chỉ YouTube (Việt Nam)
// và Bilibili (Trung Quốc) tìm được từ máy chủ; Douyin mở trang tìm kiếm của Douyin ở tab mới rồi nhập danh sách bằng dấu trang
// (features/video/NhapDouyin.tsx). Bấm video mở khung chi tiết.
import { useState } from "react";
import { Compass, Languages, Search } from "lucide-react";
import { ApiError, get, post } from "@/lib/api";
import { Button, Card, Empty, ErrorBox, PageHeader, Seg, Skeleton } from "@/components/ui/core";
import { useToast } from "@/components/ui/feedback";
import { useLuuKho, useTrongKho, type VideoThe } from "@/features/video/kho-luu";
import { ChiTietVideo, LuoiVideo } from "@/features/video/LuoiVideo";
import { NhapDouyin } from "@/features/video/NhapDouyin";

type KhuVuc = "vn" | "cn";
const NEN_TANG: Record<KhuVuc, { value: string; label: string; duoc: boolean }[]> = {
  vn: [
    { value: "youtube", label: "YouTube", duoc: true },
    { value: "tiktok", label: "TikTok (chưa hỗ trợ)", duoc: false },
  ],
  cn: [
    { value: "bilibili", label: "Bilibili", duoc: true },
    { value: "douyin", label: "Douyin (qua dấu trang)", duoc: true },
  ],
};
const CHU_DE: Record<KhuVuc, string[]> = {
  vn: ["Âm nhạc", "Game", "Tin tức", "Hài hước", "Ẩm thực", "Du lịch", "Công nghệ", "Thể thao", "Review phim", "Phim ngắn AI"],
  cn: ["音乐", "游戏", "新闻", "搞笑", "美食", "旅行", "科技", "体育", "AI短剧", "AI漫剧", "AI电影", "红果短剧"],
};
const NGHIA: Record<string, string> = {
  音乐: "Âm nhạc", 游戏: "Game", 新闻: "Tin tức", 搞笑: "Hài hước", 美食: "Ẩm thực", 旅行: "Du lịch", 科技: "Công nghệ", 体育: "Thể thao",
  AI短剧: "AI phim ngắn", AI漫剧: "AI phim truyện tranh", AI电影: "AI phim điện ảnh", 红果短剧: "Hongguo (phim ngắn)",
};
const LO = 12;

export function KhamPha() {
  const toast = useToast();
  const [q, setQ] = useState("");
  const [kv, setKv] = useState<KhuVuc>("vn");
  const [nt, setNt] = useState("youtube");
  const [sort, setSort] = useState("popular");
  const [period, setPeriod] = useState("week");
  const [lang, setLang] = useState("auto");
  const [items, setItems] = useState<VideoThe[]>([]);
  const [conNua, setConNua] = useState(false);
  const [thamSo, setThamSo] = useState<Record<string, string> | null>(null);
  const [dang, setDang] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [ghiChu, setGhiChu] = useState("");
  const [mo, setMo] = useState<VideoThe | null>(null);
  const [dich, setDich] = useState<Record<string, string>>({});
  const [dangDich, setDangDich] = useState(false);
  const { found, danhDau } = useTrongKho(items.map((i) => i.url));
  const { dang: dangLuu, luu } = useLuuKho((url, item) => item && danhDau(url, item.id));

  const tim = async (chuDe = q, them = false) => {
    const tu = chuDe.trim();
    if (!tu) return;
    setLoi(null);
    if (nt === "douyin") {
      window.open(`https://www.douyin.com/search/${encodeURIComponent(tu)}?type=video`, "_blank", "noopener");
      setGhiChu("Đã mở Douyin ở tab mới. Bấm dấu trang «Lấy từ Douyin» ở trang kết quả, rồi quay lại đây bấm Dán danh sách.");
      return;
    }
    const p = them && thamSo ? thamSo : { q: tu, region: kv, platform: nt, sort, period, query_lang: lang };
    setDang(true);
    try {
      const d = await get<{ items: VideoThe[]; has_more?: boolean; query?: string }>(`/api/discover?${new URLSearchParams({ ...p, limit: String(LO), offset: String(them ? items.length : 0) })}`);
      const moi = them ? [...items, ...d.items.filter((x) => !items.some((y) => y.id === x.id))] : d.items;
      setItems(moi);
      setThamSo(p);
      setConNua(!!d.has_more);
      setGhiChu(d.query && d.query !== tu ? `Đã tìm bằng từ khoá: ${d.query}` : "");
      if (!them) setDich({});
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : String(e));
    } finally {
      setDang(false);
    }
  };

  const dichTieuDe = async () => {
    setDangDich(true);
    try {
      const chua = items.filter((i) => !dich[i.url]);
      const out: Record<string, string> = { ...dich };
      for (let i = 0; i < chua.length; i += 30) {
        const lo = chua.slice(i, i + 30);
        const r = await post<{ translations: { text: string; error?: boolean }[]; warning?: string }>("/api/translate", { texts: lo.map((x) => x.title), target: "vi" });
        lo.forEach((x, j) => {
          const t = r.translations?.[j];
          if (t && !t.error && t.text) out[x.url] = t.text;
        });
        if (r.warning) toast(`Dịch bằng AI không hoạt động: ${r.warning}`, "warn");
        setDich({ ...out });
      }
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "err");
    }
    setDangDich(false);
  };

  return (
    <>
      <PageHeader
        title="Khám phá"
        goiY="Tìm video theo chủ đề trên YouTube (Việt Nam) hoặc Bilibili (Trung Quốc), xem trước, rồi lưu vào Kho để dây chuyền xử lý."
      />
      <Card className="mb-5 space-y-3.5 p-4">
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            tim();
          }}
        >
          <label className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" />
            <input className="o-nhap h-11 pl-9 text-[14px]" value={q} maxLength={100} onChange={(e) => setQ(e.target.value)} placeholder="Nhập chủ đề, ví dụ: review phim, phim ngắn AI..." />
          </label>
          <Button type="submit" variant="primary" size="md" className="h-11 px-5" loading={dang} icon={<Compass className="size-4" />}>
            Tìm
          </Button>
        </form>
        <div className="flex flex-wrap gap-1.5">
          {CHU_DE[kv].map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => {
                setQ(c);
                tim(c);
              }}
              className="inline-flex items-center gap-1 rounded-full border border-line bg-surface-2 px-3 py-1 text-[12.5px] hover:border-accent/50 hover:text-accent-fg"
            >
              {c}
              {NGHIA[c] && <span className="text-[11px] text-subtle">· {NGHIA[c]}</span>}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2.5">
          <span className="flex items-center gap-2 text-[12px] text-muted">
            Khu vực
            <Seg
              value={kv}
              onChange={(v) => {
                setKv(v);
                setNt(NEN_TANG[v][0].value);
                setLang("auto");
              }}
              items={[
                { value: "vn", label: "Việt Nam" },
                { value: "cn", label: "Trung Quốc" },
              ]}
            />
          </span>
          <span className="flex items-center gap-2 text-[12px] text-muted">
            Nền tảng
            <Seg value={nt} onChange={setNt} items={NEN_TANG[kv].filter((x) => x.duoc).map((x) => ({ value: x.value, label: x.label }))} />
          </span>
          <span className="flex items-center gap-2 text-[12px] text-muted">
            Sắp xếp
            <Seg
              value={sort}
              onChange={setSort}
              items={[
                { value: "popular", label: "Phổ biến" },
                { value: "new", label: "Mới nhất" },
                { value: "relevance", label: "Liên quan" },
              ]}
            />
          </span>
          <span className="flex items-center gap-2 text-[12px] text-muted">
            Thời gian
            <select className="o-nhap-nho" value={period} onChange={(e) => setPeriod(e.target.value)}>
              <option value="any">Mọi lúc</option>
              <option value="today">Hôm nay</option>
              <option value="week">Tuần này</option>
              <option value="month">Tháng này</option>
              <option value="year">Năm nay</option>
            </select>
          </span>
          <span className="flex items-center gap-2 text-[12px] text-muted">
            Dịch từ khoá
            <select className="o-nhap-nho" value={lang} onChange={(e) => setLang(e.target.value)}>
              <option value="auto">Tự động (Việt → Trung ở khu vực Trung Quốc)</option>
              <option value="none">Không dịch</option>
              <option value="en">Tiếng Anh</option>
              <option value="zh-CN">Tiếng Trung</option>
              <option value="ja">Tiếng Nhật</option>
              <option value="ko">Tiếng Hàn</option>
            </select>
          </span>
        </div>
      </Card>

      {nt === "douyin" && (
        <div className="mb-5">
          <NhapDouyin
            onNhan={(tu, ds) => {
              if (!q.trim() && tu) setQ(tu);
              setLoi(null);
              setGhiChu("");
              setItems(ds);
              setConNua(false);
              setThamSo({ platform: "douyin", q: tu });
              setDich({});
            }}
          />
        </div>
      )}
      {loi && <ErrorBox error={loi} className="mb-4" />}
      {ghiChu && <p className="mb-3 text-[12.5px] text-muted">{ghiChu}</p>}
      {items.length > 0 && (
        <div className="mb-3 flex items-center gap-2">
          <span className="text-[12.5px] text-muted">{items.length} video</span>
          <Button size="sm" className="ml-auto" icon={<Languages className="size-3.5" />} loading={dangDich} onClick={dichTieuDe}>
            Dịch tiêu đề sang tiếng Việt
          </Button>
        </div>
      )}
      {dang && !items.length ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5">
          {Array.from({ length: 10 }, (_, i) => (
            <Skeleton key={i} className="aspect-[4/5]" />
          ))}
        </div>
      ) : items.length ? (
        <>
          <LuoiVideo items={items} nenTang={thamSo?.platform ?? nt} trongKho={found} dangLuu={dangLuu} onLuu={(v) => luu(v.url)} onMo={setMo} tieuDeDich={dich} />
          {conNua && (
            <div className="mt-5 text-center">
              <Button onClick={() => tim(q, true)} loading={dang}>
                Xem thêm
              </Button>
            </div>
          )}
        </>
      ) : (
        !loi && (
          <Card>
            <Empty icon={<Compass className="size-8" />} title="Nhập chủ đề hoặc bấm một gợi ý để bắt đầu" />
          </Card>
        )
      )}
      <ChiTietVideo v={mo} nenTang={thamSo?.platform ?? nt} onClose={() => setMo(null)} trongKho={found} dangLuu={dangLuu} onLuu={(v) => luu(v.url)} />
    </>
  );
}
