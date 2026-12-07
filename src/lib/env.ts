// Biến build-time do vite.config.ts đặt (define).
declare const __AUTOREUP_URL__: string;
declare const __CHI_DOC__: boolean;
declare const __CONG_DT_CHI_DOC__: string;

/** Địa chỉ API của AutoReup (chỉ để hiện trạng thái kết nối; mọi lời gọi vẫn qua proxy /api). */
export const AUTOREUP_URL: string = __AUTOREUP_URL__;

/** Cổng điện thoại chỉ đọc của `npm run dev` (vite.config.ts, `cuaDienThoai`), "" nếu không có. `typeof` để bản dev server cũ chưa đặt biến này không lỗi. */
const CONG_DT_CHI_DOC: string = typeof __CONG_DT_CHI_DOC__ === "string" ? __CONG_DT_CHI_DOC__ : "";

/** Đang chạy ở chế độ chỉ đọc: AUTOREUP_READONLY=1, hoặc đang mở qua cổng điện thoại chỉ đọc (cả hai đều chặn mọi thao tác ghi ở proxy). */
export const CHI_DOC: boolean = __CHI_DOC__ || (CONG_DT_CHI_DOC !== "" && location.port === CONG_DT_CHI_DOC);
