// Bộ kiểm tra giao diện ClipNest trên Chrome thật (Chrome DevTools Protocol, không cần cài thêm gói nào, cần Node 22+).
//
//   node check.mjs --base http://127.0.0.1:8000 [--out kq.json] [--golden golden.json] [--update-golden]
//   node check.mjs --compare mong_doi.json thuc_te.json
//   node check.mjs --find-chrome
//
// Mỗi trang: nạp trang, ghi lỗi (exception, console.error, HTTP >= 400, request hỏng), tên toàn cục, danh sách id,
// số phần tử. Rồi chạy các kịch bản tương tác (scenarios.mjs). Các endpoint phụ thuộc máy (ffmpeg, giọng đọc, Claude
// CLI, Studio) được chặn và trả dữ liệu cố định trong fixtures.json để kết quả không đổi giữa các máy.
// Thoát: 0 = đạt, 1 = lệch/lỗi, 3 = không tìm thấy Chrome.

import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PAGES = ["index", "flow", "download", "discover", "saved", "edit", "library", "schedule", "ai", "log"];
const SETTLE_MS = 2500;                         // chờ các fetch /api/* và render xong sau khi nạp trang
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const t0 = Date.now();
const log = (...a) => { if (process.env.BROWSER_TEST_VERBOSE) console.error(`[${Math.round((Date.now() - t0) / 1000)}s]`, ...a); };   // BROWSER_TEST_VERBOSE=1: in tiến độ để biết kẹt ở đâu

function argValue(name) {
  const i = process.argv.indexOf(name);
  return i >= 0 ? process.argv[i + 1] : undefined;
}
const has = (name) => process.argv.includes(name);

// ------------------------------------------------------------------ tìm Chrome
function findChrome() {
  const env = process.env.CHROME_PATH;
  if (env && fs.existsSync(env)) return env;
  const c = [];
  if (process.platform === "win32") {
    for (const base of [process.env.PROGRAMFILES, process.env["PROGRAMFILES(X86)"], process.env.LOCALAPPDATA].filter(Boolean)) {
      c.push(path.join(base, "Google", "Chrome", "Application", "chrome.exe"));
      c.push(path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"));
    }
  } else if (process.platform === "darwin") {
    c.push("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge");
  } else {
    for (const n of ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"]) {
      for (const dir of (process.env.PATH || "").split(path.delimiter)) c.push(path.join(dir, n));
    }
  }
  return c.find((p) => fs.existsSync(p));
}

// ------------------------------------------------------------------ so sánh hai kết quả
function short(v) {
  const s = JSON.stringify(v);
  return s && s.length > 140 ? s.slice(0, 140) + "…" : s;
}

function diffValues(a, b, p, out) {
  if (JSON.stringify(a) === JSON.stringify(b)) return;
  const isStrArr = (x) => Array.isArray(x) && x.every((i) => typeof i === "string");
  if (isStrArr(a) && isStrArr(b)) {
    const sa = new Set(a), sb = new Set(b);
    const gone = a.filter((x) => !sb.has(x)), added = b.filter((x) => !sa.has(x));
    out.push(`${p}: ${gone.length ? `mất [${gone.slice(0, 12)}${gone.length > 12 ? ", …" : ""}]` : ""}${added.length ? ` thêm [${added.slice(0, 12)}${added.length > 12 ? ", …" : ""}]` : ""}${!gone.length && !added.length ? "khác thứ tự" : ""}`);
  } else if (a && b && typeof a === "object" && typeof b === "object" && !Array.isArray(a) && !Array.isArray(b)) {
    for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) diffValues(a[k], b[k], `${p}.${k}`, out);
  } else {
    out.push(`${p}: ${short(a)} -> ${short(b)}`);
  }
}

function compare(expected, actual) {
  const out = [];
  diffValues(expected.pages, actual.pages, "trang", out);
  diffValues(expected.scenarios, actual.scenarios, "kịch bản", out);
  return out;
}

function listErrors(result) {
  const errs = [];
  for (const [name, p] of Object.entries(result.pages)) {
    for (const k of ["exceptions", "console", "log", "http", "failed"]) for (const e of p[k]) errs.push(`trang ${name} (${k}): ${e}`);
  }
  for (const [name, sc] of Object.entries(result.scenarios)) {
    for (const [step, r] of Object.entries(sc)) {
      for (const e of r.errors) errs.push(`kịch bản ${name}/${step}: ${e}`);
      if (r.value && typeof r.value === "object" && r.value.THROWN) errs.push(`kịch bản ${name}/${step}: ${r.value.THROWN}`);
    }
  }
  return errs;
}

// ------------------------------------------------------------------ lệnh phụ
if (has("--find-chrome")) {
  const c = findChrome();
  if (!c) { console.error("Không tìm thấy Chrome/Edge. Đặt biến môi trường CHROME_PATH."); process.exit(3); }
  console.log(c);
  process.exit(0);
}

if (has("--compare")) {
  const i = process.argv.indexOf("--compare");
  const [e, a] = [process.argv[i + 1], process.argv[i + 2]].map((f) => JSON.parse(fs.readFileSync(f, "utf8")));
  const diffs = compare(e, a);
  console.log(diffs.length ? diffs.map((d) => "  " + d).join("\n") : "  y hệt");
  const errs = listErrors(a);
  if (errs.length) console.log("Lỗi ở bản thực tế:\n" + errs.map((x) => "  " + x).join("\n"));
  process.exit(diffs.length || errs.length ? 1 : 0);
}

// ------------------------------------------------------------------ chạy trên Chrome
const base = argValue("--base");
if (!base) { console.error("Thiếu --base <địa chỉ server>"); process.exit(2); }
const chromePath = findChrome();
if (!chromePath) { console.error("Không tìm thấy Chrome/Edge. Đặt biến môi trường CHROME_PATH."); process.exit(3); }

const scenarios = (await import(pathToFileURL(path.join(HERE, "scenarios.mjs")).href)).default;
const fixtures = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures.json"), "utf8"));

const userDir = fs.mkdtempSync(path.join(os.tmpdir(), "clipnest-cdp-"));
const flags = ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${userDir}`, "--no-first-run",
  "--no-default-browser-check", "--disable-gpu", "--disable-extensions", "--window-size=1400,1000",
  "--lang=vi-VN"];                              // ngày giờ, số hiển thị theo locale: cố định để kết quả không đổi giữa các máy
if (process.getuid && process.getuid() === 0) flags.push("--no-sandbox");
const chrome = spawn(chromePath, [...flags, "about:blank"], { stdio: "ignore" });
const exited = new Promise((r) => chrome.once("exit", r));
let finished = false;
// Dừng Chrome, đợi nó thoát hẳn (Windows giữ khoá file profile) rồi mới xoá thư mục profile tạm
async function shutdown(code) {
  if (finished) return;
  finished = true;
  try { chrome.kill(); } catch {}
  await Promise.race([exited, sleep(5000)]);
  try { fs.rmSync(userDir, { recursive: true, force: true, maxRetries: 20, retryDelay: 200 }); } catch {}
  process.exit(code);
}
for (const ev of ["uncaughtException", "unhandledRejection"]) process.on(ev, (e) => { console.error(e); shutdown(1); });
const TIMEOUT_S = Number(process.env.BROWSER_TEST_TIMEOUT) || 240;     // máy chậm (i3 đời cũ) cần hơn 240 giây: đặt BROWSER_TEST_TIMEOUT=900
const watchdog = setTimeout(() => { console.error(`Quá thời gian chờ (${TIMEOUT_S} giây)`); shutdown(1); }, TIMEOUT_S * 1000);

async function devtoolsPort() {
  const file = path.join(userDir, "DevToolsActivePort");
  for (let i = 0; i < 120; i++) {
    try { return Number(fs.readFileSync(file, "utf8").split("\n")[0]); } catch {}
    await sleep(250);
  }
  throw new Error("Chrome không mở cổng DevTools");
}
const port = await devtoolsPort();
let wsUrl;
for (let i = 0; i < 60 && !wsUrl; i++) {
  try { wsUrl = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === "page")?.webSocketDebuggerUrl; } catch {}
  if (!wsUrl) await sleep(250);
}
if (!wsUrl) throw new Error("Không lấy được tab của Chrome");

const sock = new WebSocket(wsUrl);
await new Promise((r) => (sock.onopen = r));
let nextId = 1;
const pending = new Map();
const handlers = [];
sock.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } else if (m.method) handlers.forEach((h) => h(m));
};
const send = (method, params = {}) => new Promise((res) => { const id = nextId++; pending.set(id, res); sock.send(JSON.stringify({ id, method, params })); });
for (const d of ["Page", "Runtime", "Log", "Network"]) await send(`${d}.enable`);
await send("Fetch.enable", { patterns: [{ urlPattern: "*/api/*", requestStage: "Request" }] });

let cur = null;          // bộ thu của lần nạp/kịch bản đang chạy
handlers.push((m) => {
  const p = m.params;
  if (m.method === "Fetch.requestPaused") {
    const u = new URL(p.request.url);
    const fx = p.request.method === "GET" ? fixtures[u.pathname] : undefined;
    if (cur) cur.api.add(`${p.request.method} ${u.pathname}`);
    if (fx !== undefined) {
      send("Fetch.fulfillRequest", {
        requestId: p.requestId, responseCode: 200,
        responseHeaders: [{ name: "Content-Type", value: "application/json; charset=utf-8" }],
        body: Buffer.from(JSON.stringify(fx), "utf8").toString("base64"),
      });
    } else {
      send("Fetch.continueRequest", { requestId: p.requestId });
    }
    return;
  }
  if (!cur) return;
  if (m.method === "Runtime.exceptionThrown") {
    const e = p.exceptionDetails;
    cur.exceptions.push((e.exception?.description || e.text || "").split("\n")[0].slice(0, 250));
  } else if (m.method === "Runtime.consoleAPICalled" && p.type === "error") {
    cur.console.push(p.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 250));
  } else if (m.method === "Log.entryAdded" && p.entry.level === "error" && !String(p.entry.url || p.entry.text).includes("favicon.ico")) {
    cur.log.push(`${p.entry.text} ${p.entry.url || ""}`.slice(0, 250));
  } else if (m.method === "Network.responseReceived" && p.response.status >= 400 && !p.response.url.includes("favicon.ico")) {
    cur.http.push(`${p.response.status} ${p.response.url.replace(base, "")}`);
  } else if (m.method === "Network.loadingFailed" && !p.canceled && p.type !== "Other") {
    cur.failed.push(`${p.errorText} (${p.type})`);
  }
});

const evalJs = async (expression) => {
  const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) {
    return { THROWN: (r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text || "").split("\n")[0].slice(0, 250) };
  }
  return r.result?.result?.value;
};

async function navigate(url) {
  await send("Storage.clearDataForOrigin", { origin: new URL(base).origin, storageTypes: "all" });   // localStorage không rò giữa các trang
  await new Promise((resolve) => {
    const h = (m) => { if (m.method === "Page.loadEventFired") { handlers.splice(handlers.indexOf(h), 1); resolve(); } };
    handlers.push(h);
    send("Page.navigate", { url });
  });
}

const fresh = () => ({ exceptions: [], console: [], log: [], http: [], failed: [], api: new Set() });

await navigate("about:blank");
const builtin = new Set(await evalJs("Object.getOwnPropertyNames(window)"));

const result = { version: 1, pages: {}, scenarios: {} };

for (const name of PAGES) {
  cur = fresh();
  log("trang", name);
  await navigate(`${base}/${name}.html`);
  await sleep(SETTLE_MS);
  const lex = await send("Runtime.globalLexicalScopeNames");
  const winNames = (await evalJs("Object.getOwnPropertyNames(window)")).filter((n) => !builtin.has(n));
  const dom = await evalJs(`(() => ({
    ids: [...document.querySelectorAll('[id]')].map((e) => e.id).sort(),
    elements: document.querySelectorAll('*:not(script)').length,
    buttons: document.querySelectorAll('button').length,
    title: document.title,
  }))()`);
  result.pages[name] = {
    exceptions: cur.exceptions, console: cur.console, log: cur.log, http: cur.http, failed: cur.failed,
    api: [...cur.api].sort(), globals: [...winNames, ...(lex.result?.names || [])].sort(), ...dom,
  };
}

// BROWSER_TEST_ONLY=library,flow: chỉ chạy các nhóm kịch bản này (gỡ lỗi một nhóm khi nhóm khác kẹt); kết quả thiếu nên không dùng để cập nhật golden
const only = (process.env.BROWSER_TEST_ONLY || "").split(",").map((s) => s.trim()).filter(Boolean);
if (only.length && has("--update-golden")) { console.error("Không dùng --update-golden cùng BROWSER_TEST_ONLY (golden sẽ thiếu kịch bản)."); shutdown(2); await sleep(60000); }
for (const [name, sc] of Object.entries(scenarios)) {
  if (only.length && !only.includes(name)) continue;
  cur = fresh();
  await navigate(`${base}/${sc.page}.html`);
  await sleep(SETTLE_MS);
  const steps = {};
  for (const [step, js] of sc.steps) {
    cur = fresh();
    log("kịch bản", name, step);
    const value = await evalJs(js);
    await sleep(300);
    steps[step] = { value, errors: [...cur.exceptions, ...cur.console, ...cur.log, ...cur.http] };
  }
  result.scenarios[name] = steps;
}
cur = null;
clearTimeout(watchdog);

const outFile = argValue("--out");
if (outFile) fs.writeFileSync(outFile, JSON.stringify(result, null, 2) + "\n");

const goldenFile = argValue("--golden");
let code = 0;
const errs = listErrors(result);
const nSteps = Object.values(result.scenarios).reduce((n, s) => n + Object.keys(s).length, 0);
console.log(`${Object.keys(result.pages).length} trang, ${Object.keys(result.scenarios).length} kịch bản (${nSteps} bước)`);
if (errs.length) { console.log("Lỗi trong trang:\n" + errs.map((x) => "  " + x).join("\n")); code = 1; }

if (goldenFile && has("--update-golden")) {
  if (errs.length) { console.log("Không cập nhật golden khi còn lỗi."); }
  else { fs.writeFileSync(goldenFile, JSON.stringify(result, null, 2) + "\n"); console.log(`Đã ghi ${goldenFile}`); }
} else if (goldenFile) {
  const golden = JSON.parse(fs.readFileSync(goldenFile, "utf8"));
  const diffs = compare(golden, result);
  if (diffs.length) { console.log("Khác với golden:\n" + diffs.map((d) => "  " + d).join("\n")); code = 1; }
  else console.log("Khớp golden.");
}

try { sock.close(); } catch {}
await shutdown(code);
