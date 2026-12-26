/** Sao chép chữ; trang http (không phải nguồn an toàn) hoặc bị chặn clipboard thì dùng textarea ẩn + execCommand. Trả false nếu không chép được. */
export async function saoChep(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.cssText = "position:fixed;left:-9999px;top:0";
    document.body.appendChild(ta);
    ta.select();
    try {
      return document.execCommand("copy");
    } catch {
      return false;
    } finally {
      ta.remove();
    }
  }
}

/** Đọc / ghi localStorage an toàn (chế độ riêng tư, bị chặn). */
export function docLuu<T>(khoa: string, macDinh: T): T {
  try {
    const s = localStorage.getItem(khoa);
    return s == null ? macDinh : (JSON.parse(s) as T);
  } catch {
    return macDinh;
  }
}
export function ghiLuu(khoa: string, v: unknown) {
  try {
    localStorage.setItem(khoa, JSON.stringify(v));
  } catch {
    /* bỏ qua */
  }
}
