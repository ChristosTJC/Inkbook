'use strict';
const $=id=>document.getElementById(id), {el,svgTag}=Book;
const icons={plus:'M12 5v14M5 12h14',search:'M20 20l-5-5 M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0',pen:'M4 20l4-1 12-12-3-3L5 16z M14 7l3 3',book:'M3 4c4-1 6 0 9 2 3-2 5-3 9-2v15c-4-1-6 0-9 2-3-2-5-3-9-2z M12 6v14',download:'M12 3v12m-4-4 4 4 4-4 M4 16v4h16v-4',down:'m6 9 6 6 6-6',left:'m15 5-7 7 7 7',right:'m9 5 7 7-7 7',grid:'M3 3h18v18H3z M3 9h18M3 15h18M9 3v18M15 3v18',close:'m5 5 14 14 M19 5 5 19',menu:'M3 6h18M3 12h18M3 18h18',image:'M3 3h18v18H3z M3 17l6-6 4 4 3-3 5 6 M15 8h.01',arrow:'m4 20 15-15 M9 5h10v10',undo:'M4 5v7h7 M5 11c9-10 18-1 13 7'};
for(const n of document.querySelectorAll('[data-icon]')){const s=svgTag('svg',{viewBox:'0 0 24 24',class:'icon-svg','aria-hidden':'true'});s.append(svgTag('path',{d:icons[n.dataset.icon]}));n.prepend(s);}
let notes=[],current=null,pages=[],page=0,block=null,editor=null,versionOfCatalog=null;
let drawQueue=Promise.resolve(),loadToken=0,searchToken=0,toastTimer,searchTimer;
const short=b=>(b.label||b.caption||(b.text||'').replace(/[#*$]/g,'').trim()||'图片').slice(0,32);
const pathText=n=>[n.course,n.chapter,n.title].join(' / ');
function toast(s){$('toast').hidden=false;$('toast').textContent=s;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,4500);}
async function api(name,args={},file=false){
  const r=await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json','X-Inkbook':'1'},body:JSON.stringify(args)});
  if(!r.ok){
    let msg;try{msg=(await r.json()).error;}catch{}
    if(msg==='未知操作 '+name) msg='笔记服务版本较旧。请用新版 Start.cmd 或 python notebook.py open 重新打开，在新页面继续。';
    const e=new Error(msg||r.statusText);e.status=r.status;throw e;
  }
  return file?r.blob():r.json();
}
function click(id,fn){$(id).addEventListener('click',e=>{e.preventDefault();Promise.resolve().then(fn).catch(err=>toast(err.message));});}
function sizePage(){
  const s=pages[page];if(!s||s.hidden)return;
  const scale=Math.min(1,$('stage').clientWidth/s.offsetWidth);
  $('pages').style.transform='scale('+scale+')';$('pages').style.transformOrigin='top left';$('stage').style.height=s.offsetHeight*scale+'px';
}
new ResizeObserver(sizePage).observe($('stage'));
let notebooks=[], activeBook=null, shelfStamp=null, exporting=false, refreshPending=false;
const mobileView=matchMedia('(max-width:620px)');
const bookUrl=id=>'?book='+encodeURIComponent(id);
const noteUrl=(id,anchor)=>'?note='+encodeURIComponent(id)+(anchor?'#'+encodeURIComponent(anchor):'');
let returnReviewFocus=null;
const courseReview=createCourseReview({
  request:api,noteLink:noteUrl,bookLink:bookUrl,follow:url=>navigate(url).catch(navigationError),
  leave:()=>{
    const params=new URLSearchParams(location.search);
    returnReviewFocus=params.get('review');
    if(history.state?.reviewOpened) history.back();
    else { history.replaceState(null,'',location.pathname);route().catch(navigationError); }
  }
});
function startCourseReview(book){
  if(!book)return;
  history.pushState({reviewOpened:true},'','?review='+encodeURIComponent(book.id));
  route().catch(navigationError);
}
click('startReview',()=>startCourseReview(activeBook));
const placeKey=id=>'inkbook-reading-'+id;
const pageKey=id=>'inkbook-page-'+id;
function lastPlace(book){
  try{return JSON.parse(localStorage.getItem(placeKey(book.id)))||{};}catch{return {};}
}
function readingPage(noteId){
  const entry=history.state?.inkbook;
  if(entry?.note===noteId&&Number.isInteger(entry.page))return entry.page;
  if(current?.id===noteId)return page;
  try{
    const stored=localStorage.getItem(pageKey(noteId));
    if(stored!==null&&Number.isInteger(Number(stored)))return Number(stored);
  }catch{}
  const legacy=lastPlace(activeBook);
  return legacy.note===noteId&&Number.isInteger(legacy.page)?legacy.page:0;
}
function rememberPlace(){
  if(!current||!activeBook||!pages.length)return;
  const spot={book:activeBook.id,note:current.id,page};
  try{
    localStorage.setItem(placeKey(activeBook.id),JSON.stringify(spot));
    localStorage.setItem(pageKey(current.id),String(page));
  }catch{}
  const query=new URLSearchParams(location.search),note=query.get('note'),book=query.get('book')||query.get('notebook');
  if(note?note!==current.id:book!==activeBook.id&&book!==activeBook.course)return;
  const old=history.state?.inkbook;
  if(old?.note!==spot.note||old.book!==spot.book||old.page!==spot.page){
    history.replaceState({...history.state,inkbook:spot},'');
  }
}
function replaceUrl(url){
  if(new URL(url,location.href).href!==location.href)history.replaceState(history.state,'',url);
}
function flip(i,top=false){
  page=Math.max(0,Math.min(pages.length-1,i));
  pages.forEach((sheet,j)=>sheet.hidden=j!==page);
  $('pageNo').textContent=pages.length?(page+1)+' / '+pages.length:'—';
  $('prev').disabled=page===0;$('next').disabled=page>=pages.length-1;
  if(top){
    block=null;$('pages').querySelector('.focused')?.classList.remove('focused');
    if(location.hash)replaceUrl(location.pathname+location.search);
    window.scrollTo(0,0);
  }
  sizePage();rememberPlace();
}
function focusBlock(id,unit=null){
  const u=unit||document.getElementById(id);
  if(!u||!u.matches('.unit')||!$('pages').contains(u))return;
  $('pages').querySelector('.focused')?.classList.remove('focused');
  block=id;u.classList.add('focused');flip(pages.indexOf(u.closest('.sheet')));
}
function setDrawer(open){
  const shown=open&&mobileView.matches;
  $('shelf').classList.toggle('open',shown);$('drawerBackdrop').hidden=!shown;
  $('menu').setAttribute('aria-expanded',String(shown));
  if(shown)$('closeShelf').focus();
}
mobileView.addEventListener('change',()=>setDrawer(false));
function setExportOptions(){
  const total=notebooks.reduce((sum,b)=>sum+b.count,0);
  $('export').disabled=exporting||!total;
  $('exportCourse').textContent=activeBook?'《'+activeBook.course+'》PDF（'+activeBook.count+' 篇）':'本笔记本 PDF';
  $('exportCourse').disabled=!activeBook?.count;
  $('exportVault').textContent='全部科目 PDF（'+total+' 篇）';$('exportVault').disabled=!total;
  for(const mode of ['note','png'])$('exportMenu').querySelector('[data-export="'+mode+'"]').disabled=!current;
}
async function syncBooks(job){
  const result=await api('notebooks');
  if(job!==loadToken)return;
  const stamp=JSON.stringify(result);notebooks=result;
  if(activeBook)activeBook=notebooks.find(b=>b.id===activeBook.id)||activeBook;
  if(stamp!==shelfStamp){shelfStamp=stamp;drawShelf();}
  setExportOptions();
}
function navLink(link,fromShelf=false){
  link.addEventListener('click',e=>{
    if(e.button!==0||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
    e.preventDefault();navigate(link.href,fromShelf).catch(navigationError);
  });
}
function drawShelf(){
  const grid=$('bookGrid');
  const cards=notebooks.map(book=>{
    const a=el('a','book-card');a.href=bookUrl(book.id);a.dataset.book=book.id;a.title=book.course;
    const color=Array.from(book.id).reduce((h,c)=>(h*31+c.codePointAt(0))>>>0,0)%7;
    a.dataset.color=String(color);
    const cover=el('div','book-cover');
    const label=el('div','cover-label');
    label.append(el('span','cover-title',book.course));
    cover.append(label,el('span','cover-elastic'));
    const stats=el('span','book-card-stats',book.chapters.length+' 章 · '+book.count+' 篇笔记');
    a.append(cover,stats);navLink(a,true);
    const tile=el('div','book-tile'),review=el('button','shelf-review','自测');
    review.type='button';review.dataset.book=book.id;review.setAttribute('aria-label','自测 · '+book.course);
    review.onclick=()=>startCourseReview(book);tile.append(a,review);return tile;
  });
  grid.replaceChildren(...cards);
  $('libraryCount').textContent=notebooks.length+' 本笔记本 · '+notebooks.reduce((sum,b)=>sum+b.count,0)+' 篇笔记';
  $('shelfEmpty').hidden=!!notebooks.length;
}
function clearReader(){
  current=null;block=null;pages=[];page=0;notes=[];versionOfCatalog=null;++searchToken;
  clearTimeout(searchTimer);$('search').value='';$('tree').replaceChildren();$('count').textContent='';
  $('pages').replaceChildren();$('stage').style.height='';$('stage').hidden=true;$('deskTools').hidden=true;$('pager').hidden=true;
  $('pageNo').textContent='—';$('prev').disabled=true;$('next').disabled=true;
  $('moveNote').hidden=true;$('empty').hidden=true;
  for(const key of ['edit','paper','handwriting','linkTool'])$(key).disabled=true;
  $('exportMenu').hidden=true;$('export').setAttribute('aria-expanded','false');
}
function showShelf(){
  setDrawer(false);clearReader();activeBook=null;
  $('workbench').hidden=true;$('libraryView').hidden=false;document.title='我的书架 · 页间';
}
async function tree(){
  const book=activeBook;if(!book)return;
  const seq=++searchToken,q=$('search').value.trim();
  const rows=q?await api('search',{query:q,notebook:book.id,limit:50}):notes;
  if(seq!==searchToken||activeBook?.id!==book.id)return;
  const root=$('tree'),closed=new Set([...root.querySelectorAll('details:not([open])')].map(d=>d.dataset.chapter));
  root.replaceChildren();$('count').textContent=rows.length+' 篇';
  const groups=new Map();
  for(const n of rows){if(!groups.has(n.chapter))groups.set(n.chapter,[]);groups.get(n.chapter).push(n);}
  for(const [chapter,items] of groups){
    const d=el('details');d.open=!!q||!closed.has(chapter);d.dataset.chapter=chapter;
    const summary=el('summary','',chapter);summary.append(el('span','chapter-count',String(items.length)));d.append(summary);
    for(const n of items){
      const match=q?n.matches?.[0]:null;
      const row=el('a','topic');row.href=noteUrl(n.id,match?.block);row.dataset.id=n.id;row.title=pathText(n);
      row.setAttribute('aria-label',n.title);
      const words=el('span','topic-words',n.title);
      if(match?.excerpt)words.append(el('small','search-excerpt',match.excerpt));
      row.append(words);
      if(n.id===current?.id){row.classList.add('selected');row.setAttribute('aria-current','page');}
      navLink(row);d.append(row);
    }
    root.append(d);
  }
  if(!rows.length)root.append(el('p','tree-empty',q?'本科目没有找到相关笔记':'还没有章节'));
}
async function catalog(job=loadToken){
  const book=activeBook;if(!book)return;
  const next=await api('catalog',{notebook:book.id});
  if(job!==loadToken||book.id!==activeBook?.id)return;
  const stamp=JSON.stringify(next);
  notes=next;if(stamp!==versionOfCatalog){versionOfCatalog=stamp;await tree();}
}
async function prepareBook(book,job){
  if(job!==loadToken)return;
  if(activeBook?.id!==book.id){clearReader();setDrawer(false);}
  activeBook=book;$('libraryView').hidden=true;$('workbench').hidden=false;
  $('bookHeading').textContent=book.course;
  if(!current){$('crumb').textContent=book.course;document.title=book.course+' · 页间';}
  setExportOptions();await catalog(job);
  if(job===loadToken)await loadTextbooks(book,job);
}

async function loadTextbooks(book,job){
  const holder=$('textSources'), box=$('courseTexts');
  box.hidden=true;holder.replaceChildren();
  const data=await api('textbooks',{course:book.id});
  if(job!==loadToken||activeBook?.id!==book.id)return;
  for(const source of data.books){
    const row=el('div','textbook-entry');
    const name=el('a','',[source.title,source.edition,source.grade].filter(Boolean).join(' · '));
    name.href=source.url;name.target='_blank';name.rel='noopener';
    const index=el('a','','章节索引');index.href='/textbooks/'+source.book_id+'/index.html';
    index.target='_blank';index.rel='noopener';row.append(name,index);holder.append(row);
  }
  box.hidden=!data.books.length;
}
function markCurrent(id){
  document.querySelectorAll('.topic').forEach(b=>{
    b.classList.toggle('selected',b.dataset.id===id);
    if(b.dataset.id===id)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');
  });
}
async function renderNote(n,anchor,job){
  drawQueue=drawQueue.catch(()=>{}).then(async()=>{
    if(job!==loadToken||!activeBook)return;
    const previous=readingPage(n.id);
    current=n;block=null;$('empty').hidden=true;$('stage').hidden=false;$('deskTools').hidden=false;$('pager').hidden=false;
    $('edit').disabled=false;$('paper').disabled=false;$('handwriting').disabled=false;$('moveNote').hidden=false;
    $('paper').value=n.paper;$('handwriting').value=n.handwriting||'handwritten';$('linkTool').disabled=n.blocks.length<2;
    $('crumb').textContent=n.course+' / '+n.chapter;document.title=n.title+' · 页间';setExportOptions();
    const nextPages=await Book.paginate($('pages'),[n]);if(job!==loadToken)return;
    pages=nextPages;flip(previous);if(anchor)focusBlock(anchor);
    markCurrent(n.id);window.inkReady=true;
  });
  return drawQueue;
}
async function locateNote(id,anchor,job){
  const n=await api('read',{note_id:id});if(job!==loadToken)return;
  const book=notebooks.find(b=>b.id===n.notebook_id||b.course===n.course);
  if(!book)throw new Error('找不到这篇笔记所属的笔记本');
  if(activeBook?.id!==book.id)await prepareBook(book,job);
  if(job===loadToken)await renderNote(n,anchor,job);
}
async function openNote(id,anchor=null){
  const job=++loadToken;await locateNote(id,anchor,job);
  if(job===loadToken)replaceUrl(noteUrl(id,anchor));
}
async function enterBook(book,job,anchor=null){
  await prepareBook(book,job);if(job!==loadToken)return;
  if(!notes.length){
    clearReader();await tree();$('empty').hidden=false;$('crumb').textContent=book.course;
    document.title=book.course+' · 页间';setExportOptions();window.inkReady=true;return;
  }
  const place=lastPlace(book),entry=history.state?.inkbook;
  let legacy=null;try{legacy=localStorage.getItem('inkbook-last');}catch{}
  const historyNote=entry?.book===book.id?notes.find(n=>n.id===entry.note):null;
  const last=historyNote||notes.find(n=>n.id===place.note)||notes.find(n=>n.id===legacy)||
    [...notes].sort((a,b)=>b.updated.localeCompare(a.updated))[0];
  await locateNote(last.id,anchor,job);
}
async function route(fromShelf=false){
  const job=++loadToken;window.inkReady=false;delete window.inkError;setDrawer(false);
  const params=new URLSearchParams(location.search),id=params.get('note'),bookId=params.get('book')||params.get('notebook');
  const reviewId=params.get('review');
  if(!reviewId)courseReview.close();
  if(reviewId||(!id&&!bookId))showShelf();
  await syncBooks(job);if(job!==loadToken)return;
  if(reviewId){
    const book=notebooks.find(b=>b.id===reviewId||b.course===reviewId);
    if(!book)throw new Error('找不到这门自测课程');
    document.title=book.course+' · 自测';await courseReview.open(book);
  }
  else if(id)await locateNote(id,decodeURIComponent(location.hash.slice(1)),job);
  else if(bookId){
    const book=notebooks.find(b=>b.id===bookId||b.course===bookId);
    if(!book)throw new Error('找不到指定的科目笔记本');
    await enterBook(book,job,decodeURIComponent(location.hash.slice(1)));
    if(fromShelf&&book.count&&job===loadToken)setDrawer(true);
  }
  if(job===loadToken){
    window.inkReady=true;
    if(returnReviewFocus&&!reviewId){
      const focus=activeBook?$('startReview'):[...document.querySelectorAll('.shelf-review')].find(b=>b.dataset.book===returnReviewFocus);
      focus?.focus();returnReviewFocus=null;
    }
  }
}
async function navigate(url,fromShelf=false){
  if(new URL(url,location.href).href!==location.href)history.pushState(null,'',url);
  window.scrollTo(0,0);await route(fromShelf);
}
function navigationError(err){courseReview.close();showShelf();window.inkError=err.message;window.inkReady=true;toast(err.message);}
async function refresh(){
  if(refreshPending||!window.inkReady||document.querySelector('dialog[open]')||document.hidden)return;
  refreshPending=true;const job=loadToken;
  try{
    await syncBooks(job);if(job!==loadToken||!activeBook)return;
    if(!notebooks.some(b=>b.id===activeBook.id)){
      if(!new URLSearchParams(location.search).has('note'))replaceUrl(location.pathname);
      await route();return;
    }
    const last=current;await catalog(job);if(job!==loadToken)return;
    if(last&&current?.id===last.id){
      const n=await api('read',{note_id:last.id});if(job!==loadToken)return;
      if(n.course!==activeBook.course){await route();return;}
      if(n.version!==current.version)await renderNote(n,block,job);
    }else if(!current&&notes.length)await enterBook(activeBook,job);
  }finally{refreshPending=false;}
}
click('prev',()=>flip(page-1,true));click('next',()=>flip(page+1,true));
click('menu',()=>setDrawer(true));click('closeShelf',()=>{setDrawer(false);$('menu').focus();});click('drawerBackdrop',()=>setDrawer(false));
navLink($('backToBooks'));navLink($('topBooks'));
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('drawerBackdrop').hidden&&!document.querySelector('dialog[open]')){setDrawer(false);$('menu').focus();}});
$('search').oninput=()=>{++searchToken;clearTimeout(searchTimer);searchTimer=setTimeout(()=>tree().catch(e=>toast(e.message)),150);};
function newNote(){
  if(!activeBook)return;
  $('createForm').reset();$('course').value=activeBook.course;$('course').readOnly=true;$('chapter').value=current?.chapter||'';
  $('chapterList').replaceChildren(...activeBook.chapters.map(ch=>new Option(ch.name,ch.name)));
  $('createDialog').showModal();($('chapter').value?$('topic'):$('chapter')).focus();
}
click('new',newNote);click('emptyNew',newNote);
click('newBook',()=>{
  $('bookForm').reset();$('bookError').hidden=true;$('bookDialog').showModal();$('bookName').focus();
});
document.querySelectorAll('.dismiss').forEach(b=>b.onclick=e=>{e.preventDefault();b.closest('dialog').close();});
$('bookForm').onsubmit=async e=>{
  e.preventDefault();const submit=e.submitter||e.currentTarget.querySelector('[type=submit]');submit.disabled=true;
  try{
    const aliases=$('bookAliases').value.split(/[、，,；;]/).map(s=>s.trim()).filter(Boolean);
    const book=await api('new_notebook',{course:$('bookName').value.trim(),aliases});
    $('bookDialog').close();await navigate(bookUrl(book.id));
    toast(book.status==='already_exists'?'已打开已有笔记本':'已创建《'+book.course+'》');
  }catch(err){$('bookError').textContent=err.message;$('bookError').hidden=false;}finally{submit.disabled=false;}
};
$('createForm').onsubmit=async e=>{
  e.preventDefault();if(!activeBook)return;const submit=e.submitter||e.currentTarget.querySelector('[type=submit]');submit.disabled=true;
  try{
    const text=$('firstText').value,r=await api('create',{notebook:activeBook.id,course:activeBook.course,chapter:$('chapter').value,title:$('topic').value,blocks:text.trim()?[{text}]:[]});
    if(r.status==='already_exists'){toast('相同位置已有这篇笔记，可打开后补写。');return;}
    $('createDialog').close();await catalog();await navigate(noteUrl(r.note_id));toast('已创建笔记');
  }catch(err){toast(err.message);}finally{submit.disabled=false;}
};
let moveSource=null;
function moveChapterOptions(){
  const target=notebooks.find(b=>b.id===$('moveBook').value);
  $('moveChapterList').replaceChildren(...(target?.chapters||[]).map(c=>new Option(c.name,c.name)));
}
click('moveNote',async()=>{
  if(!current)return;
  const listed=current,job=loadToken;
  const fresh=await api('read',{note_id:listed.id});await syncBooks(job);
  if(job!==loadToken||current?.id!==listed.id)return;
  moveSource=fresh;
  $('moveNotePath').textContent=pathText(moveSource);$('moveNoteError').hidden=true;
  $('moveBook').replaceChildren(...notebooks.map(b=>new Option(b.course,b.id)));
  $('moveBook').value=moveSource.notebook_id||activeBook.id;$('moveChapter').value=moveSource.chapter;moveChapterOptions();
  $('moveNoteDialog').showModal();$('moveBook').focus();
});
$('moveBook').onchange=moveChapterOptions;
$('moveNoteForm').onsubmit=async e=>{
  e.preventDefault();const submit=e.submitter||e.currentTarget.querySelector('[type=submit]');submit.disabled=true;
  try{
    const n=moveSource,r=await api('move_note',{note_id:n.id,version:n.version,notebook:$('moveBook').value,chapter:$('moveChapter').value});
    $('moveNoteDialog').close();await navigate(noteUrl(n.id));await catalog();
    toast(r.status==='already_present'?'这篇笔记已在此处':'已移到《'+current.course+' / '+current.chapter+'》');
  }catch(err){$('moveNoteError').textContent=err.message;$('moveNoteError').hidden=false;}finally{submit.disabled=false;}
};
function updateReviewFields(){
  const excluded=$('reviewExcluded').checked;
  $('reviewPrompt').disabled=excluded;
  $('reviewPromptHint').hidden=excluded||!!$('reviewPrompt').value.trim();
}
$('reviewPrompt').oninput=updateReviewFields;
$('reviewExcluded').onchange=updateReviewFields;
function showEditor(n,id=null,kind='markdown',asset=null,after=null){
  const i=n.blocks.findIndex(b=>b.id===id),b=n.blocks[i];
  editor={n,id:b?.id||null,kind:b?.kind||kind,asset:b?.asset||asset,strokes:structuredClone(b?.strokes||[]),tool:'pen',active:null};
  const pos=b?(n.blocks[i-1]?.id||''):(after??n.blocks.at(-1)?.id??'');
  $('blockSelect').replaceChildren(...n.blocks.map((k,j)=>new Option((j+1)+' · '+short(k),k.id)));
  if(!b)$('blockSelect').add(new Option('新增'+(kind==='image'?'图片':'文字'),'new'));$('blockSelect').value=b?.id||'new';
  $('after').replaceChildren(new Option('小节开头',''),...n.blocks.filter(k=>k.id!==b?.id).map(k=>new Option(short(k),k.id)));$('after').value=pos;
  $('editPath').textContent=pathText(n);$('editAlert').hidden=true;$('label').value=b?.label||'';$('source').value=b?.text||'';$('isAside').checked=editor.kind==='aside';$('isAside').disabled=!!b;
  $('reviewPrompt').value=b?.review_question||'';
  $('reviewExcluded').checked=!!b?.review_excluded;updateReviewFields();
  const image=editor.kind==='image';$('textFields').hidden=image;$('imageFields').hidden=!image;$('move').hidden=!b;$('remove').hidden=!b;
  $('caption').value=b?.caption||'';$('width').value=b?.width||88;$('widthValue').textContent=$('width').value+'%';$('align').value=b?.align||'center';
  if(image){$('editImg').src='/assets/'+editor.asset;$('editImg').decode().then(paint).catch(e=>toast(e.message));}
  if(!$('editDialog').open)$('editDialog').showModal();
}
click('edit',()=>{if(current)showEditor(current,block||current.blocks[0]?.id);});
$('pages').onclick=e=>{
  const jump=e.target.closest('.margin-link');
  if(jump){e.preventDefault();focusBlock(jump.dataset.jump);history.replaceState(null,'','/?note='+current.id+'#'+jump.dataset.jump);return;}
  const u=e.target.closest('.unit');if(u)focusBlock(u.dataset.block,u);
};
$('pages').ondblclick=e=>{const u=e.target.closest('.unit');if(u)showEditor(current,u.dataset.block);};
$('blockSelect').onchange=()=>{if($('blockSelect').value!=='new')showEditor(editor.n,$('blockSelect').value);};
click('addText',()=>showEditor(editor.n,null,'markdown',null,editor.id??$('after').value));click('addImage',()=>$('file').click());
async function addFile(f){
  if(!f||!current)return;if(f.size>20*1024*1024)throw new Error('单张图片上限为 20 MiB');
  const n=$('editDialog').open?editor.n:current,after=$('editDialog').open?(editor.id??$('after').value):(block??n.blocks.at(-1)?.id??'');
  const bytes=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=reject;r.readAsDataURL(f);});
  const result=await api('image',{base64_data:bytes});showEditor(n,null,'image',result.asset,after);
}
$('file').onchange=()=>{addFile($('file').files[0]).catch(e=>toast(e.message));$('file').value='';};
document.addEventListener('paste',e=>{const it=[...(e.clipboardData?.items||[])].find(x=>x.kind==='file'&&x.type.startsWith('image/'));if(it&&current&&(!document.querySelector('dialog[open]')||$('editDialog').open)){e.preventDefault();addFile(it.getAsFile()).catch(err=>toast(err.message));}});
$('width').oninput=()=>$('widthValue').textContent=$('width').value+'%';
function paint(){const im=$('editImg');if(editor?.kind!=='image'||!im.naturalWidth)return;Book.paint($('drawing'),editor.active?[...editor.strokes,editor.active]:editor.strokes,im.naturalWidth,im.naturalHeight);$('pen').classList.toggle('active',editor.tool==='pen');$('arrow').classList.toggle('active',editor.tool==='arrow');$('undo').disabled=!editor.strokes.length;}
click('pen',()=>{editor.tool='pen';paint();});click('arrow',()=>{editor.tool='arrow';paint();});click('undo',()=>{editor.strokes.pop();paint();});
function point(e){const r=$('drawing').getBoundingClientRect();return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height].map(v=>Math.round(Math.min(1,Math.max(0,v))*100000)/100000);}
$('drawing').onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();$('drawing').setPointerCapture(e.pointerId);editor.active={tool:editor.tool,color:$('ink').value,weight:.004,points:[point(e)]};paint();};
$('drawing').onpointermove=e=>{if(!editor?.active)return;const s=editor.active;if(s.tool==='arrow')s.points[1]=point(e);else if(s.points.length<5000)s.points.push(point(e));paint();};
function endStroke(){if(editor?.active){editor.strokes.push(editor.active);editor.active=null;paint();}}
$('drawing').onpointerup=endStroke;$('drawing').onpointercancel=endStroke;
function editError(e){$('editAlert').textContent=e.message+(e.status===409?' 编辑框已保留本次输入，可复制后重新打开。':'');$('editAlert').hidden=false;}
async function saved(r){$('editDialog').close();await catalog();await openNote(r.note_id,new URL(r.url).hash.slice(1)||null);toast(r.status==='already_present'?'这段已经记过了':'已保存到《'+current.title+'》');}
click('save',async()=>{try{
  const n=editor.n,isImage=editor.kind==='image',label=$('label').value;
  const fields=isImage?{label,caption:$('caption').value,width:+$('width').value,align:$('align').value,strokes:editor.strokes}:{label,text:$('source').value};
  const original=n.blocks.find(b=>b.id===editor.id);
  const prompt=$('reviewPrompt').value.trim(),excluded=$('reviewExcluded').checked;
  if(prompt!==(original?.review_question||''))fields.review_question=prompt;
  if(excluded!==!!original?.review_excluded)fields.review_excluded=excluded;
  const r=editor.id?await api('edit',{note_id:n.id,version:n.version,block_id:editor.id,changes:fields}):
    await api('insert',{note_id:n.id,version:n.version,after:$('after').value||null,blocks:[{...fields,kind:isImage?'image':$('isAside').checked?'aside':'markdown',...(isImage?{asset:editor.asset}:{})}]});
  await saved(r);
}catch(e){editError(e);}});
click('move',async()=>{try{await saved(await api('arrange',{note_id:editor.n.id,version:editor.n.version,block_id:editor.id,after:$('after').value||null}));}catch(e){editError(e);}});
click('remove',async()=>{if(confirm('删除这个内容块？')){try{await saved(await api('arrange',{note_id:editor.n.id,version:editor.n.version,block_id:editor.id,remove:true}));}catch(e){editError(e);}}});
const openLettering=makeLetteringDialog(api,async name=>{
  if(current && !$('workbench').hidden)await openNote(current.id,block);
  toast(name?'已保存并应用「'+name+'」':'字迹设置已保存');
});
click('libraryLettering',openLettering);
for(const field of ['paper','handwriting']){
  $(field).onchange=async()=>{
    const n=current;
    if(field==='handwriting' && $(field).value==='settings'){
      $(field).value=n.handwriting||'handwritten';
      try{await openLettering();}catch(e){toast(e.message);}
      return;
    }
    try{await api('paper',{note_id:n.id,version:n.version,[field]:$(field).value});await openNote(n.id,block);}
    catch(e){toast(e.message);await openNote(n.id,block);}
  };
}
let linkNote=null;
function fillLinkForm(){
  const n=linkNote, selected=n.arrows.find(a=>a.id===$('linkChoice').value);
  const from=selected?.source || block || n.blocks[0].id;
  const next=n.blocks.findIndex(b=>b.id===from)+1;
  $('linkFrom').value=from;
  $('linkTo').value=selected?.target || n.blocks[next % n.blocks.length].id;
  $('linkSide').value=selected?.side||'right';$('linkLabel').value=selected?.label||'';
  $('linkRemove').hidden=!selected;$('linkError').hidden=true;
}
click('linkTool',()=>{
  if(!current||current.blocks.length<2)return;
  linkNote=current;
  const names=new Map(linkNote.blocks.map((b,i)=>[b.id,(i+1)+' · '+short(b)]));
  for(const field of ['linkFrom','linkTo']) $(field).replaceChildren(...[...names].map(([id,name])=>new Option(name,id)));
  const options=linkNote.arrows.map(a=>new Option((a.label?a.label+' · ':'')+names.get(a.source)+' → '+names.get(a.target),a.id));
  $('linkChoice').replaceChildren(new Option('新增箭头',''),...options);
  fillLinkForm();$('linkDialog').showModal();
});
$('linkChoice').onchange=fillLinkForm;
async function writeLink(remove=false){
  const n=linkNote;
  try{
    const result=await api('arrow',{note_id:n.id,version:n.version,source:$('linkFrom').value,target:$('linkTo').value,
      label:$('linkLabel').value,side:$('linkSide').value,arrow_id:$('linkChoice').value||null,remove});
    $('linkDialog').close();await openNote(n.id,new URL(result.url).hash.slice(1));
    toast(remove?'已删除长箭头':result.status==='already_present'?'这两个位置已有箭头':'已保存长箭头');
  }catch(error){$('linkError').textContent=error.message;$('linkError').hidden=false;}
}
$('linkForm').onsubmit=e=>{e.preventDefault();if($('linkFrom').value===$('linkTo').value){
  $('linkError').textContent='起点和终点需要选两个不同的内容块。';$('linkError').hidden=false;return;
}writeLink();};
click('linkRemove',()=>writeLink(true));
click('export',()=>{$('exportMenu').hidden=!$('exportMenu').hidden;$('export').setAttribute('aria-expanded',String(!$('exportMenu').hidden));});
document.addEventListener('click',e=>{if(!e.target.closest('.drop-wrap')){$('exportMenu').hidden=true;$('export').setAttribute('aria-expanded','false');}});
$('exportMenu').onclick=async e=>{
  const mode=e.target.dataset.export;if(!mode||e.target.disabled)return;
  const n=current,book=activeBook,fmt=mode==='png'?'png':'pdf',num=page+1;
  const args={format:fmt};let filename;
  if(mode==='book')filename='页间-全部科目';
  else if(mode==='course'){if(!book?.count)return;args.notebook=book.id;filename=book.course+'-笔记本';}
  else{if(!n)return;args.note_id=n.id;args.version=n.version;args.page=num;filename=n.title+(mode==='png'?'-第'+num+'页':'');}
  $('exportMenu').hidden=true;$('export').setAttribute('aria-expanded','false');
  exporting=true;setExportOptions();toast('正在排版导出…');
  try{
    const bytes=await api('export',args,true),a=el('a'),url=URL.createObjectURL(bytes);
    a.href=url;a.download=filename.replace(/[<>:"/\\|?*]/g,'-')+'.'+fmt;a.click();
    setTimeout(()=>URL.revokeObjectURL(url),60000);toast('已导出 '+filename+'.'+fmt);
  }catch(err){toast(err.message);}finally{exporting=false;setExportOptions();}
};
window.addEventListener('popstate',()=>route().catch(navigationError));
window.addEventListener('hashchange',()=>{if(current&&location.hash)focusBlock(decodeURIComponent(location.hash.slice(1)));});
route().catch(navigationError);
setInterval(()=>refresh().catch(()=>{}),7000);
window.addEventListener('focus',()=>refresh().catch(()=>{}));
