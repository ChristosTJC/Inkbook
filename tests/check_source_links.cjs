'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {fileURLToPath}=require('node:url');

module.exports=async function checkLinks(page,spec) {
  const web=await page.locator('.unit a').evaluateAll(anchors=>anchors.map(a=>a.href));
  const expected=spec.targets.map(route=>new URL(route,page.url()).href);
  assert.deepEqual(web,expected);
  const caption=page.locator('figcaption a');
  assert.equal(await caption.getAttribute('target'),'_blank');
  const source=await caption.getAttribute('href');
  const request=page.context().waitForEvent('request',r=>r.url().split('#')[0]===new URL(source,page.url()).href.split('#')[0]);
  await caption.click();
  await request;
  const bytes=await page.evaluate(async href=>{
    const response=await fetch(href,{headers:{Range:'bytes=0-4'}});
    return [response.status,await response.text()];
  },spec.epubPage);
  assert.deepEqual(bytes,[206,'%PDF-']);

  await page.goto(spec.snapshot);
  await page.waitForFunction(()=>window.inkReady);
  const offline=await page.locator('.unit a').evaluateAll(anchors=>anchors.map(a=>[a.href,a.getAttribute('href')]));
  assert.deepEqual(offline.map(a=>a[0]),spec.offlineTargets);
  for(const [href,raw] of offline){
    if(href.startsWith('file:')){
      assert(!raw.startsWith('file:') && !raw.startsWith('/'));
      assert(fs.statSync(fileURLToPath(href)).isFile());
    }
  }
  assert.equal(await page.locator('.unit figcaption a').count(),1);
  assert.equal(await page.locator('.katex-error').count(),0);
  return {web_links:web.length,offline_links:offline.length,caption_click:true,epub_page_range:bytes[0]};
};
