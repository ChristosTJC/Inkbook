'use strict';

function createCourseReview({request, noteLink, bookLink, follow, leave}) {
  const ui = id => document.getElementById(id);
  const dialog = ui('reviewDialog');
  const filters = ['pending','again','known'];
  const key = card => card.note_id + '/' + card.block_id;
  const storageKey = book => 'inkbook-review-round-' + book.id;
  let session;

  function readRound(book) {
    try { return JSON.parse(sessionStorage.getItem(storageKey(book))) || {}; }
    catch { return {}; }
  }
  function remember(s, finished=false) {
    try {
      if (finished) sessionStorage.removeItem(storageKey(s.book));
      else sessionStorage.setItem(storageKey(s.book), JSON.stringify({
        filter:s.filter, seen:Object.fromEntries(s.seen), current:s.card ? key(s.card) : ''
      }));
    } catch {}
  }
  function active(s) { return session===s && dialog.open; }
  function busy(s, value) {
    s.busy=value;
    for (const id of ['reviewFilter','revealReview','reviewAgain','reviewKnown','reviewRetry','reviewRestart']) {
      ui(id).disabled=value;
    }
    dialog.setAttribute('aria-busy',String(value));
  }
  function clearAnswer() {
    ui('reviewAnswer').hidden=true;
    ui('reviewAnswerBody').replaceChildren();
    ui('reviewAnswerPath').textContent='';
    ui('reviewSource').removeAttribute('href');
    ui('reviewRating').hidden=true;
    ui('revealReview').textContent='查看笔记解释';
    ui('revealReview').setAttribute('aria-expanded','false');
  }
  function showError(error) {
    ui('reviewError').textContent=error.message;
    ui('reviewFailure').hidden=false;
  }
  function belongs(card, filter) {
    return filter==='pending' ? card.state!=='known' : card.state===filter;
  }
  function next(s, preferred='') {
    clearAnswer();
    ui('reviewFailure').hidden=true;
    const remaining=s.cards.filter(c=>belongs(c,s.filter) && s.seen.get(key(c))!==c.revision)
      .sort((a,b)=>Number(b.state==='again')-Number(a.state==='again'));
    s.card=remaining.find(c=>key(c)===preferred) || remaining[0];
    const seen=s.seen.size;
    ui('reviewCard').hidden=!s.card;
    ui('reviewEnd').hidden=!!s.card;
    ui('reviewLoading').hidden=true;
    ui('reviewBar').hidden=!s.cards.length;
    ui('reviewFilter').value=s.filter;
    if (s.card) {
      ui('reviewQuestion').innerHTML=Book.inline(s.card.question);
      ui('reviewProgress').textContent='第 '+(seen+1)+' / '+(seen+remaining.length)+' 题';
      ui('revealReview').hidden=false;
      remember(s);
      ui('reviewQuestion').focus();
    } else {
      ui('reviewQuestion').replaceChildren();
      ui('reviewProgress').textContent=seen?'本轮已练 '+seen+' 题':'';
      const again=s.cards.filter(c=>c.state==='again').length;
      const noCards=!s.cards.length;
      ui('reviewEndTitle').textContent=noCards?'这门课还没有自测题':seen?'本轮已完成':
        s.filter==='known'?'暂无已掌握的题':s.filter==='again'?'暂无标为「还要再练」的题':'这门课的题都已掌握';
      ui('reviewEndHint').textContent=noCards?'在原笔记的「编辑原文」中，为一段解释填写自测问题。':
        again ? '还有 '+again+' 题标为「还要再练」。' : '可以更换练习范围，重温其他问题。';
      ui('reviewOpenBook').href=bookLink(s.book.id);ui('reviewOpenBook').hidden=!noCards;
      const canRepeat=seen && (again || s.filter==='known');
      ui('reviewRestart').hidden=!canRepeat;
      ui('reviewRestart').textContent=again?'再练薄弱题':'再练一次';
      remember(s,true);
      ui('reviewEndTitle').focus();
    }
  }
  async function load(s, retryCard=null) {
    const saved=readRound(s.book);
    s.filter=filters.includes(saved.filter)?saved.filter:'pending';
    busy(s,true);clearAnswer();
    ui('reviewFailure').hidden=true;ui('reviewCard').hidden=true;
    ui('reviewBar').hidden=true;ui('reviewEnd').hidden=true;ui('reviewLoading').hidden=false;
    ui('reviewQuestion').replaceChildren();ui('reviewProgress').textContent='';
    try {
      const deck=await request('review_deck',{notebook:s.book.id});
      if (!active(s)) return;
      s.cards=deck.cards;
      const updated=retryCard && s.cards.find(c=>key(c)===key(retryCard));
      if (updated && updated.revision!==retryCard.revision && !belongs(updated,s.filter)) {
        s.filter=updated.state==='known'?'known':'pending';
      }
      s.seen=new Map(s.cards.filter(c=>saved.seen?.[key(c)]===c.revision).map(c=>[key(c),c.revision]));
      next(s,updated ? key(updated) : saved.current);
    } catch (error) {
      if (active(s)) { ui('reviewLoading').hidden=true;showError(error); }
    } finally { if (active(s)) busy(s,false); }
  }
  async function open(book) {
    const s={book, filter:'pending', cards:[], seen:new Map(), card:null, busy:false};
    session=s;
    ui('reviewTitle').textContent=book.course+' · 自测';
    if (!dialog.open) dialog.showModal();
    await load(s);
  }
  function close() {
    session=null;
    if (dialog.open) dialog.close();
    clearAnswer();
  }
  async function reveal() {
    const s=session;
    if (!s || s.busy || !s.card) return;
    const card=s.card;
    busy(s,true);ui('reviewFailure').hidden=true;
    ui('revealReview').textContent='正在读取原文…';
    try {
      const answer=await request('review_answer',{notebook:s.book.id,note_id:card.note_id,block_id:card.block_id});
      if (!active(s)) return;
      if (answer.revision!==card.revision) throw new Error('这段笔记刚刚改过。请重新读取题目后再作答。');
      const block={...answer.block};
      if (typeof answer.answer_text==='string') {
        if (block.kind==='image') block.caption=answer.answer_text;
        else block.text=answer.answer_text;
      }
      if (typeof answer.answer_label==='string') block.label=answer.answer_label;
      else if (block.label===card.question) delete block.label;
      const units=await Book.blockUnits(block,false);
      if (!active(s)) return;
      ui('reviewAnswerPath').textContent=[card.chapter,card.title].filter(Boolean).join(' / ');
      ui('reviewAnswerBody').replaceChildren(...units);
      ui('reviewSource').href=noteLink(card.note_id,card.block_id);
      ui('reviewAnswer').hidden=false;
      ui('revealReview').setAttribute('aria-expanded','true');
      ui('revealReview').hidden=true;ui('reviewRating').hidden=false;
      ui('reviewAnswerPath').focus();
    } catch (error) {
      if (active(s)) { ui('revealReview').textContent='查看笔记解释';showError(error); }
    } finally { if (active(s)) busy(s,false); }
  }
  async function mark(state) {
    const s=session;
    if (!s || s.busy || !s.card || ui('reviewAnswer').hidden) return;
    const card=s.card;
    busy(s,true);ui('reviewFailure').hidden=true;
    try {
      await request('review_mark',{
        notebook:s.book.id,note_id:card.note_id,block_id:card.block_id,revision:card.revision,state
      });
      if (!active(s)) return;
      card.state=state;s.seen.set(key(card),card.revision);
      next(s);
    } catch (error) { if (active(s)) showError(error); }
    finally { if (active(s)) busy(s,false); }
  }
  function changeFilter(value) {
    const s=session;
    if (!s || s.busy) return;
    s.filter=value;s.seen.clear();next(s);
  }
  ui('revealReview').onclick=reveal;
  ui('reviewAgain').onclick=()=>mark('again');
  ui('reviewKnown').onclick=()=>mark('known');
  ui('reviewFilter').onchange=e=>changeFilter(e.target.value);
  ui('reviewRestart').onclick=()=>changeFilter(session.cards.some(c=>c.state==='again')?'again':'known');
  ui('reviewRetry').onclick=()=>{ if (session && !session.busy) load(session,session.card); };
  ui('closeReview').onclick=leave;
  dialog.addEventListener('cancel',e=>{ e.preventDefault();leave(); });
  for (const id of ['reviewSource','reviewOpenBook']) {
    ui(id).addEventListener('click',e=>{
      if (e.button!==0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();if (!session?.busy) follow(e.currentTarget.href);
    });
  }
  return {open,close};
}
