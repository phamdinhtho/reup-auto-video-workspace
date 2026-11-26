// Cấu hình Vite của autoreup-web.
// Giao diện chạy ở cổng riêng (mặc định 5173) và gọi API AutoReup qua proxy cùng gốc (/api → AUTOREUP_API),
// nên backend không cần bật CORS và không phải sửa gì ở autoreup/.
import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

/** Chế độ CHỈ ĐỌC (AUTOREUP_READONLY=1): chặn mọi yêu cầu /api không phải GET ngay tại proxy.
 *  Dùng khi chụp / kiểm giao diện trên dữ liệu THẬT: app thật có thể tự đăng công khai, nên kiểm thử không được ghi gì. */
function cheDoChiDoc(bat: boolean): Plugin {
  return {
    name: "autoreup-chi-doc",
    configureServer(server) {
      if (!bat) return;
      server.middlewares.use((req, res, next) => {
        if (req.url?.startsWith("/api/") && req.method && !["GET", "HEAD", "OPTIONS"].includes(req.method)) {
          res.statusCode = 403;
          res.setHeader("Content-Type", "application/json; charset=utf-8");
          res.end(JSON.stringify({ detail: "Đang chạy autoreup-web ở chế độ chỉ đọc (AUTOREUP_READONLY=1): không gửi thao tác ghi." }));
          return;
        }
        next();
      });
    },
    configurePreviewServer(server) {
      if (!bat) return;
      server.middlewares.use((req, res, next) => {
        if (req.url?.startsWith("/api/") && req.method && !["GET", "HEAD", "OPTIONS"].includes(req.method)) {
          res.statusCode = 403;
          res.setHeader("Content-Type", "application/json; charset=utf-8");
          res.end(JSON.stringify({ detail: "Chế độ chỉ đọc: không gửi thao tác ghi." }));
          return;
        }
        next();
      });
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), ""), ...process.env };
  const api = (env.AUTOREUP_API || "http://127.0.0.1:8000").replace(/\/+$/, "");
  const port = Number(env.WEB_PORT || 5173);
  const chiDoc = env.AUTOREUP_READONLY === "1";
  const proxy = {
    "/api": { target: api, changeOrigin: false, ws: false },
  };
  return {
    plugins: [cheDoChiDoc(chiDoc), react(), tailwindcss()],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    define: {
      // Địa chỉ AutoReup gốc: mở các trang công cụ cũ (public/*.html) chưa chuyển sang React.
      __AUTOREUP_URL__: JSON.stringify(env.AUTOREUP_PUBLIC_URL || api),
      __CHI_DOC__: JSON.stringify(chiDoc),
    },
    server: { host: "127.0.0.1", port, strictPort: true, proxy },
    preview: { host: "127.0.0.1", port, strictPort: true, proxy },
    build: { target: "es2022", sourcemap: false, chunkSizeWarningLimit: 900 },
  };
});
