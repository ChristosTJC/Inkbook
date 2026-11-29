'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const spec = JSON.parse(fs.readFileSync(0, 'utf8'));
const origin = 'http://127.0.0.1:8765';
const {chromium} = require(process.argv[2]);

// Exercise Chromium and the application's actual HTTP handler through pipes on a restricted test host.
async function connect(context) {
  const child = spawn(spec.python, ['-X','utf8','-u',path.join(__dirname,'browser_bridge.py'),spec.vault],
                      {stdio:['pipe','pipe','inherit'],windowsHide:true});
  const requests = new Map();
  let serial = 0;
  createInterface({input:child.stdout}).on('line', line => {
    const response = JSON.parse(line);
    const wait = requests.get(response.id);
    if (!wait) return;
    requests.delete(response.id);
    if (response.error) wait.reject(new Error(response.error));
    else wait.resolve(response);
  });
  child.on('exit', code => {for (const wait of requests.values()) wait.reject(new Error('HTTP handler exited '+code));});
  await context.route(origin+'/**', async route => {
    const req = route.request(), url = new URL(req.url()), id = ++serial;
    const message = {id,method:req.method(),path:url.pathname+url.search,headers:await req.allHeaders(),
                     body:req.postDataBuffer()?.toString('base64') || ''};
    const response = new Promise((resolve,reject)=>requests.set(id,{resolve,reject}));
    child.stdin.write(JSON.stringify(message)+'\n');
    try {
      const data = await response;
      await route.fulfill({status:data.status,headers:data.headers,body:Buffer.from(data.body,'base64')});
    } catch (err) {
      if (!context.pages().length) return;
      console.error(err.message); await route.abort().catch(()=>{});
    }
  });
  return ()=>child.stdin.end();
}

async function ready(page) {
  await page.waitForFunction(()=>window.inkReady || window.inkError,null,{timeout:45000});
  const error=await page.evaluate(()=>window.inkError);
  if(error) throw new Error(error);
}
async function pagination(page) {
  const sheets=page.locator('.sheet'), count=await sheets.count();
  assert(count>3);
  const actual=await page.locator('.unit[data-block="'+spec.block+'"] p').allTextContents();
  assert.equal(actual.join(''),spec.paragraph);
  assert.equal(await page.locator('tbody tr').count(),75);
  assert.equal(await page.locator('.katex-error').count(),0);
  assert(await page.locator('.katex .mtable').count()>0);
  assert(await page.locator('.katex .sqrt').count()>0);
  for(let i=0;i<count;i++) {
    if(i) await page.locator('#next').click();
    assert(await page.locator('.sheet:visible .page-flow').evaluate(e=>!e.lastElementChild || e.lastElementChild.offsetTop+e.lastElementChild.offsetHeight<=e.clientHeight+1));
    assert(await page.locator('.sheet:visible').evaluate(sheet=>{
      const title=sheet.querySelector('.paper-title'), flow=sheet.querySelector('.page-flow');
      return title.getBoundingClientRect().bottom<=flow.getBoundingClientRect().top &&
        (sheet.classList.contains('continuation') || title.offsetHeight>parseFloat(getComputedStyle(title).lineHeight)*1.5);
    }));
  }
  return {pages:count,table_rows:75,paragraph_preserved:true,matrix_integral_vector:true,title_clear:true};
}
async function arrowTest(page){
  const source=spec.block,target=spec.target;
  const ref=page.locator('.margin-link');
  const sheetOf=async id=>page.evaluate(id=>[...document.querySelectorAll('.sheet')].indexOf(document.getElementById(id).closest('.sheet'))+1,id);
  await page.locator('.sheet.handwritten:visible').waitFor();
  assert(await page.locator('.sheet .pen-mark').count()>0);
  assert.equal(await page.locator('.katex .pen-mark').count(),0);
  assert(await page.evaluate(()=>[...document.fonts].some(f=>f.status==='loaded' && f.family==='Long Cang')));
  await page.locator('#linkTool').click();
  await page.locator('#linkFrom').selectOption(source);await page.locator('#linkTo').selectOption(target);
  await page.locator('#linkSide').selectOption('left');await page.locator('#linkLabel').fill('补充');
  await page.locator('#linkForm button[type=submit]').click();
  await ref.waitFor();assert.equal(await ref.count(),1);
  const id=await ref.getAttribute('data-ref'),pathBefore=await ref.locator('.margin-stroke').getAttribute('d');
  await page.reload();await ready(page);
  assert.equal(await ref.getAttribute('data-ref'),id);
  assert.equal(await ref.locator('.margin-stroke').getAttribute('d'),pathBefore);
  await page.locator('#handwriting').selectOption('neat');await page.locator('.sheet.neat:visible').waitFor();
  assert.equal(await page.locator('.sheet .pen-mark').count(),0);
  await page.locator('#handwriting').selectOption('handwritten');await ref.waitFor();
  await page.locator('.sheet.handwritten:visible').waitFor();
  // Write an intervening paragraph through the same HTTP API the editor and MCP use.
  const updated=await page.evaluate(async({note,source})=>{
    const post=async(name,args)=>(await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json','X-Inkbook':'1'},body:JSON.stringify(args)})).json();
    const n=await post('read',{note_id:note});
    return post('insert',{note_id:note,version:n.version,after:source,blocks:[{key:'intervening',
      text:'正弦稳态下每一步都用相同的电压参考方向。'.repeat(95)}]});
  },{note:spec.note,source});
  assert.equal(updated.status,'saved');
  await page.reload();await ready(page);
  const first=await sheetOf(source),last=await sheetOf(target);assert(last>first);
  assert.equal(await ref.count(),2);
  const outward=page.locator('.margin-link[data-jump="'+target+'"]');
  assert.equal(await outward.getAttribute('data-peer-page'),String(last));
  assert.equal(await outward.locator('.margin-page').textContent(),'至 P'+last);
  const back=page.locator('.margin-link[data-jump="'+source+'"]');
  assert.equal(await back.locator('.margin-page').textContent(),'自 P'+first);
  await outward.locator('.margin-page').click();
  assert((await page.locator('#pageNo').textContent()).startsWith(last+' /'));
  await back.locator('.margin-page').click();
  assert((await page.locator('#pageNo').textContent()).startsWith(first+' /'));
  await page.locator('#linkTool').click();await page.locator('#linkChoice').selectOption(id);
  await page.locator('#linkLabel').fill('看这里');await page.locator('#linkForm button[type=submit]').click();
  await page.waitForFunction(()=>document.querySelector('.margin-link title')?.textContent.includes('看这里'));
  await page.locator('#linkTool').click();await page.locator('#linkChoice').selectOption(id);
  await page.locator('#linkRemove').click();await ref.first().waitFor({state:'detached'});
  return {handwriting_switch:true,same_page_arrow:true,cross_page_indices:[first,last],
          bidirectional_navigation:true,edit_remove:true};
}
async function previewTest(page) {
  const src=path.join(root,'examples/scope-waveform.png');
  await page.locator('#edit').click();
  await page.locator('#blockSelect').selectOption(spec.block);
  await page.locator('#editImg').evaluate(im=>im.decode());
  await page.locator('#arrow').click();
  await page.locator('#drawing').scrollIntoViewIfNeeded();
  const {x,y,width:w,height:h}=await page.locator('#drawing').boundingBox();
  await page.mouse.move(x+.79*w,y+.23*h);await page.mouse.down();
  await page.mouse.move(x+.72*w,y+.49*h,{steps:8});await page.mouse.up();
  await page.locator('#width').evaluate(el=>{el.value='82';el.dispatchEvent(new Event('input',{bubbles:true}));});
  await page.locator('#save').click();
  await page.locator('#editDialog').waitFor({state:'hidden'});
  await page.reload();await ready(page);
  const surface=page.locator('.unit[data-block="'+spec.block+'"] .image-surface');
  assert.equal(await surface.locator('.ink-overlay path').count(),1);
  const sizes=await surface.evaluate(e=>{
    const i=e.querySelector('img').getBoundingClientRect(),s=e.querySelector('svg').getBoundingClientRect();
    return [i.width-s.width,i.height-s.height,i.x-s.x,i.y-s.y];
  });
  assert(sizes.every(d=>Math.abs(d)<1));
  const ink=await surface.locator('svg').innerHTML();
  await page.locator('#paper').selectOption('grid');await page.locator('.sheet.grid:visible').waitFor();
  await page.locator('#paper').selectOption('ruled');await page.locator('.sheet.ruled:visible').waitFor();
  assert.equal(await surface.locator('svg').innerHTML(),ink);
  await page.setViewportSize({width:480,height:840});
  await page.waitForTimeout(100);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.setViewportSize({width:1210,height:920});

  // Paste an image file as supplied by a browser clipboard. The existing figure stays intact.
  await page.evaluate(encoded=>{
    const arr=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0)),dt=new DataTransfer();
    dt.items.add(new File([arr],'clipboard.png',{type:'image/png'}));
    document.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,clipboardData:dt}));
  },fs.readFileSync(src,'base64'));
  await page.locator('#editDialog[open] #imageFields:visible').waitFor();
  assert.equal(await page.locator('#blockSelect').inputValue(),'new');
  await page.keyboard.press('Escape');
  await page.locator('#file').setInputFiles(src);
  await page.locator('#editDialog[open] #imageFields:visible').waitFor();await page.keyboard.press('Escape');
  assert.equal(await page.locator('.sheet:visible').count(),1);
  assert.equal(await page.locator('.katex-error').count(),0);
  const pageCount=await page.locator('.sheet').count();
  const fonts=await page.evaluate(()=>[...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family));
  assert(fonts.some(n=>/Long Cang/i.test(n)));
  assert(fonts.some(n=>/KaTeX/i.test(n)));
  while(await page.locator('#prev').isEnabled()) await page.locator('#prev').click();
  if(spec.uiShot) await page.screenshot({path:spec.uiShot,fullPage:false});
  for(const [mode,file] of [['note','RC-lowpass.pdf'],['book','Study-notebook.pdf'],['png','RC-lowpass-page.png']]) {
    await page.locator('#export').click();
    const waiting=page.waitForEvent('download',{timeout:120000});
    await page.locator('[data-export="'+mode+'"]').click();
    const download=await waiting;await download.saveAs(path.join(spec.out,file));
    assert(fs.statSync(path.join(spec.out,file)).size>1000);
  }
  return {preview_pages_lowpass:pageCount,ink_image_bounds_error_px:sizes,ink_retained_after_reload_grid_resize:true,
          clipboard_and_local_image:true,mobile_width:480,handwriting_and_math_fonts_loaded:true,
          exports:['RC-lowpass.pdf','Study-notebook.pdf','RC-lowpass-page.png']};
}
async function main() {
  const browser=await chromium.launch({executablePath:spec.browser||undefined,headless:true});
  const context=await browser.newContext({viewport:spec.viewport || {width:1210,height:920},acceptDownloads:true});
  const closeBridge=await connect(context);
  try {
    const page=await context.newPage(), errors=[];
    page.on('pageerror',err=>{errors.push(String(err));console.error(err.message);});
    page.on('console',msg=>{if(msg.type()==='error') console.error(msg.text());});
    page.on('response',res=>{if(res.status()>=400) console.error(res.status(),new URL(res.url()).pathname);});
    const fromShelf=['bookshelf','review'].includes(spec.mode);
    await page.goto(fromShelf ? origin+'/' : origin+'/?note='+spec.note+'#'+spec.block);
    await ready(page);
    const tests={pagination,arrows:arrowTest,visual:previewTest,bookshelf:require('./check_bookshelf.cjs'),
      sourceLinks:require('./check_source_links.cjs'),review:require('./check_review.cjs'),lettering:require('./check_lettering.cjs')};
    const results=await tests[spec.mode](page,spec);
    assert.deepEqual(errors,[]);
    return {...results,browser_errors:errors};
  } finally {
    await context.close();closeBridge();await browser.close();
  }
}
main().then(data=>process.stdout.write(JSON.stringify(data))).catch(err=>{console.error(err.stack);process.exitCode=1;});
