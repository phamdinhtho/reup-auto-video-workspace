/* Công cụ sửa danh sách dòng phụ đề: hàm thuần trên mảng cue [bắt đầu (giây), độ dài (giây), chữ].
   Dùng ở khung duyệt phụ đề của tab Quy trình; không đụng DOM nên kiểm thử được riêng. */

const CUE_MIN_DUR = 0.2;
const cueClone = (cues) => cues.map((c) => [c[0], c[1], c[2]]);

// Thay chữ trong mọi dòng (không phân biệt hoa thường mặc định); trả { cues, count } với count là số dòng bị đổi
function cueReplaceAll(cues, find, repl, matchCase = false) {
  if (!find) return { cues: cueClone(cues), count: 0 };
  const re = new RegExp(find.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), matchCase ? "g" : "gi");
  let count = 0;
  const out = cues.map((c) => {
    const t = c[2].replace(re, () => repl);
    if (t !== c[2]) count++;
    return [c[0], c[1], t];
  });
  return { cues: out, count };
}

// Dời mốc thời gian của mọi dòng; không cho âm (dòng nào sẽ bắt đầu trước 0 thì kẹp về 0)
function cueShift(cues, delta) {
  return cues.map((c) => [Math.max(0, +(c[0] + delta).toFixed(3)), c[1], c[2]]);
}

// Tách dòng i tại vị trí ký tự `at`, chia độ dài theo tỉ lệ số ký tự; trả mảng mới, hoặc null nếu vị trí không hợp lệ
function cueSplit(cues, i, at) {
  const c = cues[i];
  if (!c) return null;
  const left = c[2].slice(0, at).trim();
  const right = c[2].slice(at).trim();
  if (!left || !right) return null;
  const total = left.length + right.length;
  const d1 = Math.max(CUE_MIN_DUR, +(c[1] * left.length / total).toFixed(3));
  const d2 = Math.max(CUE_MIN_DUR, +(c[1] - d1).toFixed(3));
  const out = cueClone(cues);
  out.splice(i, 1, [c[0], d1, left], [+(c[0] + d1).toFixed(3), d2, right]);
  return out;
}

// Gộp dòng i với dòng kế tiếp: từ đầu dòng i đến hết dòng i+1, chữ nối bằng dấu cách; null nếu không có dòng sau
function cueMerge(cues, i) {
  const a = cues[i], b = cues[i + 1];
  if (!a || !b) return null;
  const end = Math.max(a[0] + a[1], b[0] + b[1]);
  const out = cueClone(cues);
  out.splice(i, 2, [a[0], +(end - a[0]).toFixed(3), `${a[2]} ${b[2]}`.replace(/\s+/g, " ").trim()]);
  return out;
}

// Chuẩn hoá nhẹ: bỏ khoảng trắng thừa, bỏ dấu cách trước dấu câu, viết hoa chữ đầu dòng
function cueNormalize(cues) {
  return cues.map((c) => {
    let t = c[2].replace(/\s+/g, " ").trim().replace(/\s+([,.!?;:…])/g, "$1");
    t = t.charAt(0).toLocaleUpperCase() + t.slice(1);
    return [c[0], c[1], t];
  });
}

// Lịch sử hoàn tác (giữ tối đa `max` trạng thái)
function cueHistory(max = 50) {
  const stack = [];
  return {
    push(cues) { stack.push(cueClone(cues)); if (stack.length > max) stack.shift(); },
    pop() { return stack.pop() || null; },
    peek() { return stack.length ? stack[stack.length - 1] : null; },
    get size() { return stack.length; },
  };
}
