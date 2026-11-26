// Biến build-time do vite.config.ts đặt (define).
declare const __AUTOREUP_URL__: string;
declare const __CHI_DOC__: boolean;

/** Địa chỉ API của AutoReup (chỉ để hiện trạng thái kết nối; mọi lời gọi vẫn qua proxy /api). */
export const AUTOREUP_URL: string = __AUTOREUP_URL__;

/** Đang chạy ở chế độ chỉ đọc (AUTOREUP_READONLY=1): proxy chặn mọi thao tác ghi. */
export const CHI_DOC: boolean = __CHI_DOC__;
