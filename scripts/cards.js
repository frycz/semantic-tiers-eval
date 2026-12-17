// Render the "same question, four tiers" cards from results/results.json into results/cards/, as 1080x1350 PNGs, in
// a light and a dark theme: card<n>.png and card<n>-dark.png.
//
//   NODE_PATH=$(npm root -g) node scripts/cards.js
//
// Needs Playwright installed globally with npm, with its Chromium. Each quote is checked against the tier file it
// comes from, so a card cannot quote documentation the agent did not have.

const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "..");
const results = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "results.json"), "utf8"));
const OUT = path.join(ROOT, "results", "cards");
const TIER_NAMES = ["Schema", "+ Dictionary", "+ Definitions", "+ Team knowledge"];
const FILES = ["t0_schema.sql", "t1_dictionary.yaml", "t2_metrics.yaml", "t3_knowledge.md"];

const EXAMPLES = [
  {
    id: "q01",
    takeaway: "The dictionary describes staff and cancelled orders. Only the definitions say to leave them out.",
    tier: 2,
    quote: "A valid order is a shipped order placed by a shopper.",
  },
  {
    id: "q05",
    takeaway: "Google reports cost in micros. The schema does not say so, the dictionary does.",
    tier: 1,
    quote: "Google Ads (src_cd 1 and 2) reports in micros, millionths of a currency unit",
  },
  {
    id: "t01",
    takeaway: "The official figure leaves out the days of a pixel outage. No table records that rule.",
    tier: 3,
    quote: "Incident days are left out of official channel figures.",
  },
];

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function fmt(value, gold) {
  const decimals = Number.isInteger(gold) || Number.isInteger(value) ? 0 : 2;
  return Number(value).toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

function mode(runs) {
  const counts = new Map();
  for (const r of runs) counts.set(r.value, (counts.get(r.value) || 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1])[0];
}

const THEMES = {
  light: { surface: "#ffffff", text: "#191919", "text-2": "#666666", rule: "#efefef", muted: "#9c9c9c",
           ok: "#006c10", no: "#b42d2e", "fix-bg": "#f4f8fd", accent: "#257de0", "fix-label": "#1757ac" },
  dark: { surface: "#191919", text: "#efefef", "text-2": "#9c9c9c", rule: "#2e2e2e", muted: "#7a7a7a",
          ok: "#0aac23", no: "#eb6263", "fix-bg": "#16243a", accent: "#338ced", "fix-label": "#84b9f3" },
};
const themeCss = (t) => `:root { ${Object.entries(THEMES[t]).map(([k, v]) => `--${k}: ${v};`).join(" ")} }`;

const CSS = `
  * { box-sizing: border-box; margin: 0; }
  body { width: 1080px; height: 1350px; background: var(--surface); color: var(--text);
         font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }
  .card { width: 1080px; height: 1350px; padding: 96px 88px 80px; display: flex; flex-direction: column; }
  .kicker { font-size: 26px; color: var(--text-2); letter-spacing: 0.02em; }
  h1 { font-size: 58px; line-height: 1.15; font-weight: 700; margin-top: 24px; }
  .rows { margin-top: 48px; display: flex; flex-direction: column; gap: 6px; }
  .row { display: grid; grid-template-columns: 280px 1fr 120px; align-items: center; padding: 20px 0;
         border-bottom: 2px solid var(--rule); }
  .tier { font-size: 26px; color: var(--text-2); line-height: 1.3; }
  .tier b { display: block; color: var(--text); font-weight: 600; }
  .value { font-size: 52px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .value.long { font-size: 40px; }
  .value.wrong { color: var(--muted); text-decoration: line-through; text-decoration-thickness: 4px; font-weight: 500; }
  .note { font-size: 22px; color: var(--text-2); margin-top: 6px; }
  .verdict { font-size: 26px; font-weight: 600; text-align: right; }
  .verdict.ok { color: var(--ok); }
  .verdict.no { color: var(--no); }
  .fix { margin-top: 48px; background: var(--fix-bg); border-left: 8px solid var(--accent); padding: 32px 36px; }
  .fix .label { font-size: 22px; color: var(--fix-label); font-weight: 600; letter-spacing: 0.02em; }
  .fix code { display: block; font-family: "SF Mono", Menlo, monospace; font-size: 28px; line-height: 1.45; margin-top: 14px; }
  .takeaway { font-size: 30px; line-height: 1.4; margin-top: 40px; }
  .big { font-size: 150px; font-weight: 700; line-height: 1; letter-spacing: -0.02em; }
  .stat { margin-top: 56px; }
  .stat .label { font-size: 28px; color: var(--text-2); margin-top: 12px; line-height: 1.35; }
  .arrow { color: var(--muted); font-weight: 400; }
  .foot { margin-top: auto; font-size: 22px; color: var(--text-2); line-height: 1.5; }
`;

let THEME = "light";
const page = (body) => `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${themeCss(THEME)}${CSS}</style></head><body><div class="card">${body}</div></body></html>`;

function exampleCard(ex, n, total) {
  const q = results.questions.find((x) => x.id === ex.id);
  if (!q) throw new Error(`no question ${ex.id} in results.json`);
  const layer = fs.readFileSync(path.join(ROOT, "data", "layer", FILES[ex.tier]), "utf8");
  if (!layer.includes(ex.quote)) throw new Error(`the quote for ${ex.id} is not in ${FILES[ex.tier]}`);
  const rows = ["0", "1", "2", "3"].map((t) => {
    const runs = q.tiers[t].runs.filter((r) => r.end === "submitted");
    const [value, count] = mode(runs);
    const correct = runs.filter((r) => r.result === "correct").length;
    const right = runs.find((r) => r.value === value).result === "correct";
    const note = count < runs.length ? `<div class="note">in ${count} of ${runs.length} runs</div>` : "";
    return `<div class="row">
      <div class="tier"><b>Tier ${t}</b>${TIER_NAMES[t]}</div>
      <div><div class="value ${right ? "" : "wrong"} ${fmt(value, q.gold).length > 12 ? "long" : ""}">${fmt(value, q.gold)}</div>${note}</div>
      <div class="verdict ${correct ? "ok" : "no"}">${correct ? "✓" : "✗"} ${correct}/${q.tiers[t].graded}</div>
    </div>`;
  }).join("");
  return page(`
    <div class="kicker">${n} / ${total} · Same question, four tiers of documentation</div>
    <h1>“${esc(q.question)}”</h1>
    <div class="rows">${rows}</div>
    <div class="fix">
      <div class="label">WHAT FIXED IT · TIER ${ex.tier}, ${TIER_NAMES[ex.tier].replace("+ ", "").toUpperCase()}</div>
      <code>${esc(ex.quote)}</code>
    </div>
    <div class="takeaway">${esc(ex.takeaway)}</div>`);
}

function pct(x) { return `${Math.round(x * 100)}%`; }

function titleCard(total) {
  const t = results.tiers;
  return page(`
    <div class="kicker">1 / ${total}</div>
    <h1>An AI agent answers business questions with SQL. Only its documentation changes.</h1>
    <div class="stat"><div class="big">${pct(t["0"].accuracy)} <span class="arrow">→</span> ${pct(t["3"].accuracy)}</div>
      <div class="label">correct answers to questions with a number answer, from the schema alone to the full semantic layer</div></div>
    <div class="stat"><div class="big" style="font-size:110px">$${t["0"].cost_per_correct_usd.toFixed(3)} <span class="arrow">→</span> $${t["3"].cost_per_correct_usd.toFixed(3)}</div>
      <div class="label">per correct answer</div></div>
    <div class="foot">Same agent, same model (${esc(results.setup.models.join(", "))}), same synthetic retail warehouse.<br>
      ${results.setup.runs} runs: every question 3 times at each of 4 tiers.</div>`);
}

function closingCard(n, total) {
  const t = results.tiers, r = results.rubric_tiers;
  const below = ["0", "1", "2"].map((k) => r[k].correct);
  const lines = [
    ["Schema only", `${pct(t["0"].accuracy)} correct. Most wrong answers are confident numbers.`],
    ["+ Dictionary", `${pct(t["1"].accuracy)}. Knowing what a column holds is not knowing how the business counts.`],
    ["+ Definitions", `${pct(t["2"].accuracy)}. The largest step by far.`],
    ["+ Team knowledge", `${pct(t["3"].accuracy)}, and the only tier that gets reporting rules right.`],
  ].map(([a, b]) => `<div class="row" style="grid-template-columns: 300px 1fr"><div class="tier"><b>${a}</b></div><div style="font-size:30px;line-height:1.4">${esc(b)}</div></div>`).join("");
  return page(`
    <div class="kicker">${n} / ${total}</div>
    <h1>What each tier of documentation gives the agent</h1>
    <div class="rows">${lines}</div>
    <div class="takeaway" style="margin-top:56px">On questions that need an explanation, only team knowledge makes a clear difference:
      ${Math.min(...below)} to ${Math.max(...below)} of ${r["3"].graded} runs correct without it, ${r["3"].correct} with it.</div>
    <div class="foot">Synthetic warehouse, one model, 3 runs per question and tier. Answers graded against an answer key computed from reference SQL.</div>`);
}

(async () => {
  const total = EXAMPLES.length + 2;
  fs.mkdirSync(OUT, { recursive: true });
  // Playwright's own Chromium when it is downloaded, else the installed Google Chrome.
  const browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
  const tab = await browser.newPage({ viewport: { width: 1080, height: 1350 } });
  for (const theme of Object.keys(THEMES)) {
    THEME = theme;
    const cards = [titleCard(total), ...EXAMPLES.map((ex, i) => exampleCard(ex, i + 2, total)), closingCard(total, total)];
    for (const [i, html] of cards.entries()) {
      await tab.setContent(html);
      const overflow = await tab.evaluate(() => document.body.scrollHeight > 1350);
      const file = path.join(OUT, `card${i + 1}${theme === "light" ? "" : `-${theme}`}.png`);
      await tab.screenshot({ path: file, clip: { x: 0, y: 0, width: 1080, height: 1350 } });
      console.log(`${file}${overflow ? "  (content overflows the card)" : ""}`);
    }
  }
  await browser.close();
})();
