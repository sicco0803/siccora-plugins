/* Bilder eines Designs: die echte Launcher-Oberflaeche mit Beispieldaten (wie im Online-Design-Tool), ohne Netz.
   node render_design.mjs <auftrag.json> <ordner>    auftrag = {info: {id, name, base, light, extras}, css}
   -> preview.jpg (Startseite, fuer den Katalog), games.jpg, settings.jpg; Kontrastwerte als JSON auf der Ausgabe.
   Die Oberflaeche liegt im Katalog-Repo unter checker/ui, sonst wird ../launcher-cms/designer/preview genommen.
   Alles, was nicht aus diesem Ordner kommt, wird abgelehnt. Braucht das Paket playwright (PLAYWRIGHT_DIR = sein Ordner). */
import { createRequire } from 'node:module';
import { existsSync, readFileSync, realpathSync, statSync } from 'node:fs';
import { dirname, extname, join, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(join(process.env.PLAYWRIGHT_DIR || process.cwd(), 'x.js'))('playwright');
const ui = realpathSync([join(here, 'ui'), join(here, '..', '..', 'launcher-cms', 'designer', 'preview')].find((p) => existsSync(join(p, 'preview.js'))));
const HOST = 'design.invalid', TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.woff2': 'font/woff2' };
const { info, css } = JSON.parse(readFileSync(process.argv[2], 'utf8')), out = process.argv[3];

const browser = await chromium.launch(process.env.SICCORA_BROWSER ? { channel: process.env.SICCORA_BROWSER } : {});
const page = await browser.newPage({ viewport: { width: 1360, height: 820 }, deviceScaleFactor: 0.75, reducedMotion: 'reduce' });
const refused = new Set();
await page.route('**/*', (route) => {
  const u = new URL(route.request().url());
  if (u.protocol === 'data:' || u.protocol === 'blob:') return route.continue();
  const path = join(ui, decodeURIComponent(u.pathname));
  if (u.hostname !== HOST || !existsSync(path) || !realpathSync(path).startsWith(ui + sep) || !statSync(path).isFile()) { refused.add(u.hostname + (u.hostname === HOST ? u.pathname : '')); return route.abort(); }
  return route.fulfill({ body: readFileSync(path), contentType: TYPES[extname(path)] || 'application/octet-stream' });
});
await page.goto(`http://${HOST}/index.html`, { timeout: 30000 });
await page.waitForFunction(() => window.SiccoraPreview && window.SiccoraPreview.ready);
await page.evaluate(async ([i, c]) => {
  await SiccoraPreview.ready;
  SiccoraPreview.parts([], () => {});
  SiccoraPreview.edit(false);
  SiccoraPreview.apply(i, c);
  await document.fonts.ready;
}, [info, css]);
for (const [view, name] of [['home', 'preview'], ['games', 'games'], ['settings', 'settings']]) {
  await page.evaluate((v) => SiccoraPreview.show(v), view);
  await page.waitForTimeout(1500);
  await page.screenshot({ path: join(out, `${name}.jpg`), type: 'jpeg', quality: 86 });
}
const contrast = await page.evaluate(() => {
  const c = document.createElement('canvas').getContext('2d', { willReadFrequently: true }), root = getComputedStyle(document.documentElement);
  const lum = (name) => {
    c.fillStyle = '#808080'; c.fillStyle = root.getPropertyValue(name).trim(); c.fillRect(0, 0, 1, 1);
    const [r, g, b] = [...c.getImageData(0, 0, 1, 1).data].map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * r + .7152 * g + .0722 * b;
  };
  const k = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return Math.round((x + .05) / (y + .05) * 10) / 10; };
  return { 'text on cards': k('--ink', '--surface'), 'second text': k('--muted', '--bg'), 'button labels': k('--on-brand', '--brand') };
});
await browser.close();
console.log(JSON.stringify({ contrast, refused: [...refused] }));
