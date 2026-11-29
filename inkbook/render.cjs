const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

async function render() {
  const cfg = JSON.parse(fs.readFileSync(0, 'utf8'));
  const {chromium} = require(process.argv[2]);
  const browser = await chromium.launch({executablePath:cfg.browser || undefined, headless:true});
  try {
    const page = await browser.newPage({viewport:{width:1100,height:1300},deviceScaleFactor:2});
    await page.addInitScript(({docs, assets, title, scope, format, bookOrigin, lettering})=>{
      window.inkSnapshot = docs;
      window.inkAssetBase = assets;
      window.inkBookOrigin = bookOrigin;
      window.inkLettering = lettering;
      window.inkPrint = {title, scope, format};
    }, {docs:cfg.docs,assets:cfg.assets,title:cfg.title,scope:cfg.scope,format:cfg.format,bookOrigin:cfg.bookOrigin,lettering:cfg.lettering});
    await page.goto(pathToFileURL(path.resolve(__dirname, '../web/print.html')).href);
    await page.waitForFunction(()=>window.inkReady || window.inkError, null, {timeout:90000});
    const error = await page.evaluate(()=>window.inkError);
    if (error) throw new Error(error);
    if (cfg.format === 'pdf') {
      return await page.pdf({printBackground:true,preferCSSPageSize:true,displayHeaderFooter:false,
                             tagged:true,outline:true});
    }
    const sheets = page.locator('.sheet');
    if (!Number.isInteger(cfg.page) || cfg.page < 1 || cfg.page > await sheets.count()) {
      throw new Error('页码超出范围');
    }
    return await sheets.nth(cfg.page - 1).screenshot({type:'png',animations:'disabled'});
  } finally {
    await browser.close();
  }
}

render().then(bytes=>process.stdout.write(bytes)).catch(error=>{
  console.error(error.message);
  process.exitCode = 1;
});
