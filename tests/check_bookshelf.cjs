'use strict';
const assert = require('node:assert/strict');
const path = require('node:path');

module.exports = async function bookshelf(page,spec) {
  const at = selector => page.locator(selector);
  const click = selector => at(selector).click();
  const cards = at('#bookGrid .book-card');
  const waitForReader = (selector,text) => page.waitForFunction(([key,value])=>
    window.inkReady && document.querySelector(key)?.textContent.includes(value),[selector,text]);
  const waitForNote = id => page.waitForFunction(key=>
    window.inkReady && document.querySelector('.sheet')?.dataset.note===key,id);

  async function openBook(course) {
    await cards.filter({has:at('.cover-title').filter({hasText:course})}).click();
    await waitForReader('#bookHeading',course);
  }
  async function openDrawer() {
    if (!await at('#shelf').isVisible()) await click('#menu');
    await at('#shelf:visible').waitFor();
  }
  async function closeDrawer() {
    if (await at('#drawerBackdrop').isVisible()) await click('#closeShelf');
  }
  async function returnToShelf() {
    await closeDrawer();
    await click(await at('#topBooks').isVisible()?'#topBooks':'#backToBooks');
    await at('#libraryView:visible').waitFor();
    await waitForReader('#libraryTitle','我的书架');
  }
  async function openNote(id) {
    await openDrawer();
    await at('#tree .topic[data-id="'+id+'"]').click();
    await waitForNote(id);
  }
  async function searchDensity(expected) {
    await openDrawer();
    await at('#search').fill('密度');
    await page.waitForFunction(()=>document.querySelector('.search-excerpt') &&
      document.getElementById('count')?.textContent==='1 篇');
    const found = await at('#tree .topic').evaluateAll(rows=>rows.map(row=>row.dataset.id));
    assert.deepEqual(found,[expected]);
  }
  async function exportPdf(mode,filename,label) {
    await click('#export');
    const item = at('#exportMenu [data-export="'+mode+'"]');
    assert((await item.textContent()).includes(label));
    const pending = page.waitForEvent('download',{timeout:120000});
    await item.click();
    await (await pending).saveAs(path.join(spec.out,filename));
    await page.waitForFunction(()=>!document.getElementById('export').disabled);
  }

  assert.equal(await cards.count(),2);
  assert.deepEqual(await page.evaluate(()=>[innerWidth,document.documentElement.scrollWidth]),[390,390]);
  await click('#newBook');
  await at('#bookName').fill('复变函数');
  await at('#bookAliases').fill('复变');
  await click('#bookForm button[type=submit]');
  await at('#empty:visible').waitFor();
  await waitForReader('#bookHeading','复变函数');
  await returnToShelf();
  assert.match(await cards.filter({hasText:'复变函数'}).textContent(),/0 章.*0 篇/);
  await openBook('复变函数');
  await click('#emptyNew');
  assert.equal(await at('#course').inputValue(),'复变函数');
  await at('#chapter').fill('复积分');
  await at('#topic').fill('留数');
  await at('#firstText').fill('COMPLEXNOTETAG · 判断孤立奇点。');
  await click('#createForm button[type=submit]');
  await waitForReader('.sheet .paper-title','留数');

  await returnToShelf();
  await openBook('大学物理');
  await openDrawer();
  assert.equal(await at('#tree details').count(),2);
  await searchDensity(spec.note);
  await openNote(spec.note);
  await click('#next');
  const resume = await at('#pageNo').textContent();
  assert.match(resume,/^2 /);
  await page.reload();
  await waitForReader('#pageNo',resume);
  await openNote(spec.energy);
  await page.goBack();
  await waitForNote(spec.note);
  assert.equal(await at('#pageNo').textContent(),resume,'同科临时查阅另一篇后，后退应回到之前读的页');
  await returnToShelf();
  await openBook('概率论');
  await searchDensity(spec.probability);
  await openNote(spec.probability);
  await returnToShelf();
  await openBook('大学物理');
  await closeDrawer();
  assert.equal(await at('#pageNo').textContent(),resume);

  const direct = new URL('/?note='+spec.note+'#'+spec.block,page.url()).href;
  await page.goto(direct);
  await waitForReader('#bookHeading','大学物理');
  assert.notEqual(await at('#pageNo').textContent(),resume);
  assert.equal(await at('.focused:visible').getAttribute('data-block'),spec.block);
  await returnToShelf();
  await page.goBack();
  await waitForReader('#bookHeading','大学物理');
  assert.equal(await at('.focused:visible').getAttribute('data-block'),spec.block);

  await page.setViewportSize({width:1280,height:900});
  await exportPdf('course','physics.pdf','大学物理');
  await exportPdf('book','all.pdf','全部科目');
  await openNote(spec.energy);
  const oldUrl = page.url();
  await click('#moveNote');
  await at('#moveBook').selectOption({label:'概率论'});
  await at('#moveChapter').fill('订正章节');
  await click('#moveNoteForm button[type=submit]');
  await waitForReader('#crumb','订正章节');
  assert.match(await at('.sheet:visible .page-flow').textContent(),/ENERGYNOTETAG/);
  await page.goto(oldUrl);
  await waitForReader('#bookHeading','概率论');
  await returnToShelf();
  assert.match(await cards.filter({hasText:'大学物理'}).textContent(),/1 篇/);
  assert.match(await cards.filter({hasText:'概率论'}).textContent(),/2 篇/);
  return {mobile_width:390,desktop_width:1280,courses:3,resumed_page:resume,move_link_preserved:true};
};
