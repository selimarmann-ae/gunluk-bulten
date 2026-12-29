// Deneme araçlarının ortak kısmı: repo klasörünü yerel adreste yayınlar, Chrome'u açar. Gerekenler: Node, Playwright, Chrome
import http from "node:http"; import fs from "node:fs"; import path from "node:path"; import { fileURLToPath, pathToFileURL } from "node:url";
export const KLASOR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const { chromium } = (await import("playwright").catch(() => import(pathToFileURL("/opt/npm-tools/node_modules/playwright/index.js")))).default;
export const tarayici = () => chromium.launch({ executablePath: process.env.CHROME || "/usr/bin/google-chrome", args: ["--no-sandbox"] });
const TUR = { ".html": "text/html", ".json": "application/json", ".js": "text/javascript", ".woff2": "font/woff2", ".png": "image/png", ".webmanifest": "application/manifest+json" };
export const sunucu = () => new Promise(tamam => {
  const s = http.createServer((i, y) => {
    const ad = decodeURIComponent(i.url.split("?")[0]), yol = path.join(KLASOR, ad === "/" ? "index.html" : ad);
    if (!yol.startsWith(KLASOR) || !fs.existsSync(yol)) { y.writeHead(404); return y.end(); }
    y.writeHead(200, { "content-type": (TUR[path.extname(yol)] || "text/plain") + "; charset=utf-8" }); y.end(fs.readFileSync(yol));
  }).listen(0, "127.0.0.1", () => tamam({ adres: `http://127.0.0.1:${s.address().port}/index.html`, kapat: () => s.close() }));
});
