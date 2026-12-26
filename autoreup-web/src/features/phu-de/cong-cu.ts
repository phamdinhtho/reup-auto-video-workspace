// Công cụ sửa danh sách dòng phụ đề, port autoreup/public/js/features/cue-tools.js: hàm thuần trên mảng cue
// [bắt đầu (giây), độ dài (giây), chữ]; không đụng DOM.
export type Cue = [number, number, string];

export const CUE_NGAN_NHAT = 0.2;
export const chepCue = (cues: Cue[]): Cue[] => cues.map((c) => [c[0], c[1], c[2]]);
const tron = (n: number) => +n.toFixed(3);

/** Thay chữ trong mọi dòng (không phân biệt hoa thường mặc định); trả số dòng bị đổi. */
export function thayTatCa(cues: Cue[], tim: string, thay: string, dungHoa = false): { cues: Cue[]; dem: number } {
  if (!tim) return { cues: chepCue(cues), dem: 0 };
  const re = new RegExp(tim.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), dungHoa ? "g" : "gi");
  let dem = 0;
  const out = cues.map((c): Cue => {
    const t = c[2].replace(re, () => thay);
    if (t !== c[2]) dem++;
    return [c[0], c[1], t];
  });
  return { cues: out, dem };
}

/** Dời mốc thời gian mọi dòng; dòng nào sẽ bắt đầu trước 0 thì kẹp về 0. */
export const doiGio = (cues: Cue[], delta: number): Cue[] => cues.map((c) => [Math.max(0, tron(c[0] + delta)), c[1], c[2]]);

/** Tách dòng i tại ký tự `at`, chia độ dài theo tỉ lệ số ký tự; null nếu vị trí không hợp lệ. */
export function tachDong(cues: Cue[], i: number, at: number): Cue[] | null {
  const c = cues[i];
  if (!c) return null;
  const trai = c[2].slice(0, at).trim();
  const phai = c[2].slice(at).trim();
  if (!trai || !phai) return null;
  const tong = trai.length + phai.length;
  const d1 = Math.max(CUE_NGAN_NHAT, tron((c[1] * trai.length) / tong));
  const d2 = Math.max(CUE_NGAN_NHAT, tron(c[1] - d1));
  const out = chepCue(cues);
  out.splice(i, 1, [c[0], d1, trai], [tron(c[0] + d1), d2, phai]);
  return out;
}

/** Gộp dòng i với dòng kế tiếp; null nếu không có dòng sau. */
export function gopDong(cues: Cue[], i: number): Cue[] | null {
  const a = cues[i];
  const b = cues[i + 1];
  if (!a || !b) return null;
  const het = Math.max(a[0] + a[1], b[0] + b[1]);
  const out = chepCue(cues);
  out.splice(i, 2, [a[0], tron(het - a[0]), `${a[2]} ${b[2]}`.replace(/\s+/g, " ").trim()]);
  return out;
}

/** Chuẩn hoá nhẹ: bỏ khoảng trắng thừa, bỏ dấu cách trước dấu câu, viết hoa chữ đầu dòng. */
export const chuanHoa = (cues: Cue[]): Cue[] =>
  cues.map((c) => {
    const t = c[2]
      .replace(/\s+/g, " ")
      .trim()
      .replace(/\s+([,.!?;:…])/g, "$1");
    return [c[0], c[1], t.charAt(0).toLocaleUpperCase() + t.slice(1)];
  });

/** "1:02.5" từ số giây. */
export const gioPhuDe = (s: number) => {
  const m = Math.floor(s / 60);
  const g = s - m * 60;
  return `${m}:${g < 10 ? "0" : ""}${g.toFixed(1)}`;
};
