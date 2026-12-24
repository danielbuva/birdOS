// SPDX-License-Identifier: GPL-2.0-or-later
// The app's icon from brand/svg: node converter/icon/draw.js (needs Playwright).
const { chromium } = require('playwright');
const { readFileSync } = require('node:fs');
const drawings = { 16: 'icon-16', 32: 'icon-32', 48: 'icon-48', 128: 'app-icon', 256: 'app-icon', 512: 'app-icon' };
(async () => {
  const browser = await chromium.launch();
  for (const [n, name] of Object.entries(drawings)) {
    const page = await browser.newPage({ viewport: { width: +n, height: +n } });
    const svg = readFileSync(`${__dirname}/../../brand/svg/${name}.svg`).toString('base64');
    await page.setContent(`<style>*{margin:0}</style><img width=${n} height=${n} style="display:block" src="data:image/svg+xml;base64,${svg}">`);
    await page.screenshot({ path: `${__dirname}/${n}.png`, omitBackground: true });
  }
  await browser.close();
})();
