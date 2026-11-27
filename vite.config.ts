// Cấu hình Vite của autoreup-web.
// Giao diện chạy ở cổng riêng (mặc định 5173) và gọi API AutoReup qua proxy cùng gốc (/api → AUTOREUP_API),
// nên backend không cần bật CORS và không phải sửa gì ở autoreup/.
import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

/** POST chỉ đọc (không ghi dữ liệu, không đăng gì): vẫn cho qua ở chế độ chỉ đọc để kiểm giao diện được đầy đủ. */
const POST_CHI_DOC = ["/api/library/check", "/api/analyze", "/api/quality", "/api/profiles/resolve"];
const laGhi = (url: string | undefined, method: string | undefined) =>
  !!url?.startsWith("/api/") && !!method && !["GET", "HEAD", "OPTIONS"].includes(method) && !(method === "POST" && POST_CHI_DOC.includes(url.split("?")[0]));

/** Chế độ CHỈ ĐỌC (AUTOREUP_READONLY=1): chặn mọi yêu cầu /api không phải GET ngay tại proxy.
 *  Dùng khi chụp / kiểm giao diện trên dữ liệu THẬT: app thật có thể tự đăng công khai, nên kiểm thử không được ghi gì. */
function cheDoChiDoc(bat: boolean): Plugin {
  return {
    name: "autoreup-chi-doc",
    configureServer(server) {
      if (!bat) return;
      server.middlewares.use((req, res, next) => {
        if (laGhi(req.url, req.method)) {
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
        if (laGhi(req.url, req.method)) {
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
      // Địa chỉ API của AutoReup: chỉ để hiện trạng thái kết nối (giao diện cũ public/ đã gỡ 26/11/2026).
      __AUTOREUP_URL__: JSON.stringify(api),
      __CHI_DOC__: JSON.stringify(chiDoc),
    },
    // npm run dev tự mở trình duyệt ở trang giao diện; NO_OPEN=1 để không mở (chạy thử tự động, server chỉ đọc)
    server: { host: "127.0.0.1", port, strictPort: true, proxy, open: !env.NO_OPEN },
    preview: { host: "127.0.0.1", port, strictPort: true, proxy },
    build: {
      target: "es2022",
      sourcemap: false,
      chunkSizeWarningLimit: 300,
      rollupOptions: {
        output: {
          // Thư viện tách khỏi code của app (27/11/2026): sửa giao diện rồi build lại thì trình duyệt vẫn dùng bản thư viện đã nhớ.
          // Các trang tự thành chunk riêng nhờ React.lazy ở App.tsx.
          manualChunks(id) {
            if (!id.includes("node_modules")) return undefined;
            if (/[\\/]node_modules[\\/](react|react-dom|scheduler|react-router)[\\/]/.test(id)) return "react";
            if (id.includes("@tanstack")) return "query";
            if (id.includes("lucide-react")) return "icons";
            return "vendor";
          },
        },
      },
    },
  };
});
