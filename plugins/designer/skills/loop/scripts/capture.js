// Capture an HTML file with Playwright's Chromium at 2x, on a transparent background, and print the PNG's path.
//
// Usage: node capture.js <page.html> <out.png> [selector]
//   With a selector, the PNG is that element; without one, the whole page, in an 800 px wide viewport at least 600 high.
//   The page's own background shows; leave html and body without one for a transparent PNG.
// Exit 3 when Playwright or its Chromium is not installed (the setup puts both in %LOCALAPPDATA%\designer-tools).
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const MISSING_TOOL = 3;

function missing(what) {
  // The installer in charge of this PC, by the rule of render.py's installer().
  const moved = fs.existsSync(path.join(os.homedir(), ".claude", "claude-setup.json"));
  const installer = moved ? "install.py" : "install.ps1";
  console.error(`missing tool: ${what} (${installer} installs Playwright with Chromium in %LOCALAPPDATA%\\designer-tools)`);
  process.exit(MISSING_TOOL);
}

const [page, out, selector] = process.argv.slice(2);
if (!page || !out) {
  console.error("Usage: node capture.js <page.html> <out.png> [selector]");
  process.exit(2);
}

let chromium;
try {
  ({ chromium } = require(path.join(process.env.LOCALAPPDATA || "", "designer-tools", "node_modules", "playwright")));
} catch {
  missing("Playwright");
}
if (!fs.existsSync(chromium.executablePath())) missing("Playwright's Chromium");

(async () => {
  const browser = await chromium.launch();
  try {
    const tab = await browser.newPage({ viewport: { width: 800, height: 600 }, deviceScaleFactor: 2 });
    await tab.goto(pathToFileURL(path.resolve(page)).href);
    const shot = { path: out, omitBackground: true };
    await (selector ? tab.locator(selector).screenshot(shot) : tab.screenshot({ ...shot, fullPage: true }));
  } finally {
    await browser.close();
  }
  console.log(out);
})().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
