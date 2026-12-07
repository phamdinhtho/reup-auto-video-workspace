// Cấu hình Vite của autoreup-web.
// Giao diện chạy ở cổng riêng (mặc định 5173) và gọi API AutoReup qua proxy cùng gốc (/api → AUTOREUP_API),
// nên backend không cần bật CORS và không phải sửa gì ở autoreup/.
import { createServer, request, type ServerResponse } from "node:http";
import { connect, type AddressInfo } from "node:net";
import { networkInterfaces } from "node:os";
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

function tra403(res: ServerResponse, detail: string) {
  res.statusCode = 403;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.end(JSON.stringify({ detail }));
}

/** IPv4 của máy trong mạng Tailscale, null nếu chưa bật. Chỉ nhận card mạng tên có "Tailscale" VÀ địa chỉ thuộc dải 100.64.0.0/10 của Tailscale,
 *  để không bao giờ mở cổng ra card mạng thường (Wi-Fi, LAN, hay địa chỉ dùng chung của nhà mạng cũng nằm trong dải 100.64/10). */
function ipTailscale(): string | null {
  for (const [ten, cac] of Object.entries(networkInterfaces())) {
    if (!/tailscale/i.test(ten)) continue;
    for (const d of cac ?? []) {
      const [a, b] = d.address.split(".").map(Number);
      if (d.family === "IPv4" && !d.internal && a === 100 && b >= 64 && b <= 127) return d.address;
    }
  }
  return null;
}

/** Cổng cho điện thoại (07/12/2026): `npm run dev` mở thêm một cổng CHỈ trên IP Tailscale của máy (thiết bị trong mạng Tailscale của người dùng
 *  vào được, Wi-Fi / LAN thì không) và chuyển tiếp nguyên yêu cầu, cả WebSocket HMR, sang dev server ở 127.0.0.1. Mặc định CHỈ ĐỌC như
 *  AUTOREUP_READONLY (app thật có thể tự ĐĂNG CÔNG KHAI, lỡ tay trên điện thoại khó thu hồi); PHONE_WRITE=1 để cho thao tác ghi, PHONE=0 để tắt. */
function cuaDienThoai(o: { ip: string | null; cong: number; chiDoc: boolean }): Plugin {
  return {
    name: "autoreup-dien-thoai",
    apply: "serve",
    configureServer(server) {
      const goc = server.httpServer;
      if (!goc) return;
      const log = server.config.logger;
      goc.once("listening", () => {
        if (!o.ip) {
          log.info("  ➜  Điện thoại: chưa thấy Tailscale trên máy (bật Tailscale rồi chạy lại npm run dev).");
          return;
        }
        const dich = goc.address() as AddressInfo;
        const hostDich = `${dich.address}:${dich.port}`;     // đổi Host về địa chỉ gốc để bộ kiểm Host của Vite nhận cả tên MagicDNS (*.ts.net)
        const cua = createServer((req, res) => {
          if (o.chiDoc && laGhi(req.url, req.method)) {
            tra403(res, "Điện thoại đang ở chế độ chỉ đọc: không gửi thao tác ghi (chạy npm run dev với PHONE_WRITE=1 để cho thao tác).");
            return;
          }
          const di = request({ host: dich.address, port: dich.port, method: req.method, path: req.url, headers: { ...req.headers, host: hostDich } }, (r) => {
            res.writeHead(r.statusCode ?? 502, r.headers);
            r.pipe(res);
          });
          di.on("error", () => {
            if (!res.headersSent) res.statusCode = 502;
            res.end();
          });
          req.pipe(di);
        });
        cua.on("upgrade", (req, socket, head: Buffer) => {
          const s = connect(dich.port, dich.address, () => {
            const dong: string[] = [];
            for (let i = 0; i < req.rawHeaders.length; i += 2)
              dong.push(`${req.rawHeaders[i]}: ${req.rawHeaders[i].toLowerCase() === "host" ? hostDich : req.rawHeaders[i + 1]}`);
            s.write(`${req.method} ${req.url} HTTP/1.1\r\n${dong.join("\r\n")}\r\n\r\n`);
            if (head.length) s.write(head);
            s.pipe(socket).pipe(s);
          });
          const huy = () => {
            s.destroy();
            socket.destroy();
          };
          s.on("error", huy);
          socket.on("error", huy);
        });
        cua.on("error", (e: NodeJS.ErrnoException) => log.warn(`  ➜  Điện thoại: không mở được http://${o.ip}:${o.cong}/ (${e.code ?? e.message}).`));
        cua.listen(o.cong, o.ip, () =>
          log.info(`  ➜  Điện thoại (Tailscale): http://${o.ip}:${o.cong}/${o.chiDoc ? "  (chỉ đọc; PHONE_WRITE=1 để cho thao tác)" : ""}`),
        );
        goc.once("close", () => {
          cua.close();
          cua.closeAllConnections();
        });
      });
    },
  };
}

export default defineConfig(({ mode, command, isPreview }) => {
  const env = { ...loadEnv(mode, process.cwd(), ""), ...process.env };
  const api = (env.AUTOREUP_API || "http://127.0.0.1:8000").replace(/\/+$/, "");
  const port = Number(env.WEB_PORT || 5173);
  const chiDoc = env.AUTOREUP_READONLY === "1";
  const proxy = {
    "/api": { target: api, changeOrigin: false, ws: false },
  };
  // Cổng cho điện thoại qua Tailscale (chỉ `npm run dev`, không áp cho build / preview)
  const dienThoai = command === "serve" && !isPreview && env.PHONE !== "0";
  const congDt = Number(env.PHONE_PORT || 5180);
  const dtChiDoc = env.PHONE_WRITE !== "1";
  return {
    plugins: [
      cheDoChiDoc(chiDoc),
      ...(dienThoai ? [cuaDienThoai({ ip: ipTailscale(), cong: congDt, chiDoc: dtChiDoc })] : []),
      react(),
      tailwindcss(),
    ],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    define: {
      // Địa chỉ API của AutoReup: chỉ để hiện trạng thái kết nối (giao diện cũ public/ đã gỡ 26/11/2026).
      __AUTOREUP_URL__: JSON.stringify(api),
      __CHI_DOC__: JSON.stringify(chiDoc),
      // Cổng điện thoại chỉ đọc (chuỗi rỗng = không có): mở qua cổng này thì giao diện hiện nhãn "Chỉ đọc" (src/lib/env.ts)
      __CONG_DT_CHI_DOC__: JSON.stringify(dienThoai && dtChiDoc ? String(congDt) : ""),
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
