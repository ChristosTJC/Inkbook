'use strict';
const assert = require('node:assert/strict');

module.exports = async function review(page, spec) {
  const requests = [];
  page.on('request', r=>requests.push(new URL(r.url()).pathname));
  const el = id=>page.locator('#'+id);
  const open = course=>page.getByRole('button',{name:'自测 · '+course}).click();
  const question = text=>page.waitForFunction(expected=>{
    const card=document.getElementById('reviewCard');
    return !card.hidden && document.getElementById('reviewQuestion').textContent.includes(expected);
  },text);
  const reveal = ()=>el('revealReview').click();

  await open('模拟电路');
  await question('为什么输出取在电容两端');
  assert(requests.includes('/api/review_deck'));
  assert(!requests.includes('/api/read') && !requests.includes('/api/review_answer'));
  assert(!(await page.locator('body').innerText()).includes('频率升高时电容分压减小'));
  assert.equal(await el('reviewAnswerBody').textContent(),'');
  await reveal();
  await el('reviewAnswerBody').locator('.katex').waitFor();
  assert((await el('reviewAnswerBody').innerText()).includes('电容分到的电压'));
  await el('reviewSource').click();
  await page.locator('.focused:visible').waitFor();
  assert.equal(new URL(page.url()).hash,'#'+spec.block);
  assert.equal(await page.locator('.focused:visible').getAttribute('data-block'),spec.block);
  await page.goBack();
  await question('为什么输出取在电容两端');
  assert.equal(await el('reviewAnswerBody').textContent(),'');
  await reveal();await el('reviewAgain').click();
  await question('怎样判断一阶 RC');
  await el('closeReview').click();

  await open('概率论');
  await question('积分域的边界');
  await reveal();await el('reviewKnown').click();
  await page.getByText('本轮已完成').waitFor();
  await el('closeReview').click();
  await open('模拟电路');
  await question('怎样判断一阶 RC');
  assert.equal(await el('reviewProgress').innerText(),'第 2 / 2 题');
  await page.reload();
  await question('怎样判断一阶 RC');
  await reveal();await el('reviewKnown').click();
  await page.getByText('本轮已完成').waitFor();
  await el('reviewFilter').selectOption('again');
  await question('为什么输出取在电容两端');
  await el('reviewFilter').selectOption('known');
  await question('怎样判断一阶 RC');
  return {answers_requested_before_reveal:0, formula_rendered:true, source_block_preserved:true,
    resume_after_switch_and_reload:true, course_ratings_persisted:true};
};
