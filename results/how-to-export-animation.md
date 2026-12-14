# How to export the animation to WebP

The animated diagram has one source and one export.

- Source: `results/animation/index.html`, an SVG animated with GSAP. Open it in a browser to see it play.
- Export: `results/charts/tiers-animation.webp`, one loop of the animation as a lossless animated WebP. `README.md` and `results/summary.md` show it.

After any change to the source, regenerate the export with the steps below, then open the WebP in a browser and check it.

## Requirements

- Node.js 18 or newer.
- Playwright with Chromium. Install it in a scratch folder outside the repo, so the repo gets no `package.json` or `node_modules`: `npm init -y && npm install playwright && npx playwright install chromium`.
- `img2webp` from libwebp: `brew install webp` on macOS.
- Network access while exporting. The page loads GSAP from cdnjs and the Inter font from Google Fonts.

## Steps

1. In the scratch folder, save the script below as `export-animation.mjs`.
2. Run it from the scratch folder, with the source page and the output file as arguments:

```sh
node export-animation.mjs /path/to/semantic-tiers-eval/results/animation/index.html /path/to/semantic-tiers-eval/results/charts/tiers-animation.webp
```

3. The script prints the number of frames and the loop length. The current loop is about 700 frames and 28 seconds at 25 frames per second, 1002 by 547 pixels, about 1.2 MB.
4. Open the WebP in a browser, let it play through every tier, and check that the text is sharp and nothing is left behind where elements fade out.

## The script

```js
// Usage: node export-animation.mjs <path to animation index.html> <output .webp>
import { chromium } from 'playwright';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [src, out] = process.argv.slice(2).map(p => resolve(p));
if (!src || !out) { console.error('usage: node export-animation.mjs <index.html> <out.webp>'); process.exit(1); }

const FPS = 25;
const frames = mkdtempSync(join(tmpdir(), 'anim-frames-'));
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1064, height: 700 } });
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
await page.goto(pathToFileURL(src).href, { waitUntil: 'networkidle' });
await page.evaluate(() => document.fonts.ready);

// GSAP times itself from the real clock, so stop it and step its global timeline by hand.
await page.evaluate(() => { const g = gsap.globalTimeline; g.pause(); g.time(0); });

const box = await page.$('.wrap');
let prev = 1, n = 0, fading = false;
for (let i = 0; i < FPS * 120; i++) {
  const op = await page.evaluate(() => +getComputedStyle(document.querySelector('#svg')).opacity);
  if (fading && prev < 0.2 && op > 0.9) break; // the loop has faded out and restarted
  if (op < 0.9) fading = true;
  prev = op;
  await box.screenshot({ path: join(frames, String(n++).padStart(4, '0') + '.png') });
  await page.evaluate(f => { const g = gsap.globalTimeline; g.time(g.time() + 1 / f); }, FPS);
}
await browser.close();
if (errors.length) { console.error('page errors:', errors); process.exit(1); }
if (!fading) { console.error('no loop end found within 120 s'); process.exit(1); }

const files = readdirSync(frames).sort().map(f => join(frames, f));
execFileSync('img2webp', ['-loop', '0', '-lossless', '-m', '6', '-d', String(1000 / FPS), ...files, '-o', out], { stdio: 'inherit' });
rmSync(frames, { recursive: true });
console.log(`${n} frames, ${(n / FPS).toFixed(1)} s, written to ${out}`);
```

## What the script relies on in the source

The script finds these in `index.html`. If any of them is renamed or removed, update the script too.

- `.wrap` is the element that is captured: the rounded panel around the diagram.
- `#svg` is the diagram. At the end of each loop it fades to opacity 0, then the next loop starts at opacity 1. The script uses that jump to stop after exactly one loop.
- `gsap` is a global. Every animation runs on GSAP's global timeline, with no `setTimeout`, `setInterval` or CSS transitions.

## Pitfalls already met

- Do not record the page in real time, and do not fake the clock with Playwright's `page.clock`. GSAP reads the real clock, so screenshots that take longer than one frame make the animation run faster than the frames, and the result plays about three times too fast. Stepping `gsap.globalTimeline` by hand gives exact timing.
- Keep the encoding lossless. Lossy WebP (`-lossy`, even at quality 92) leaves faint red ghosts where the wrong answer and the "✗ wrong" badge fade out, because each frame stores only the changed region and the errors add up. Lossless costs about 1.2 MB against 0.8 MB for lossy.
- `ffmpeg` from Homebrew may lack the `libwebp_anim` encoder, so use `img2webp`.
- A GIF is not a good substitute: 256 colours band the dark gradients and fades, and the file is larger.
- Pages with `prefers-reduced-motion: reduce` step through the tiers without movement. Playwright does not set it by default, so the export shows the full motion.
