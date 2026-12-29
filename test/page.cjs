const { chromium } = require('playwright');
const { pathToFileURL } = require('node:url');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({channel: 'chromium', executablePath: process.env.CHROME_PATH || chromium.executablePath()});
  try {
    for (const width of [1300,390]) {
      const page = await browser.newPage({viewport:{width,height:900}});
      await page.goto(pathToFileURL(require('node:path').resolve('docs/packages.html')).href);
      for (const lang of ['fa','en']) {
        await page.locator('a[href="#'+lang+'"]').click();
        assert(page.url().endsWith('#'+lang));
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth && document.images[0].naturalWidth > 0));
        const section = page.locator('#'+lang);
        assert.equal(await section.evaluate(el=>getComputedStyle(el).direction),lang==='fa'?'rtl':'ltr');
        await section.screenshot({path:process.env.TMPDIR+'/arx-os-'+width+lang+'.png'});
      }
    }
  } finally { await browser.close(); }
})().catch(err=>{console.error(err.message.slice(0,250)); process.exitCode=1});
