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
  if(!r.ok){let msg;try{msg=(await r.json()).error;}catch{}const e=new Error(msg||r.statusText);e.status=r.status;throw e;}
  return file?r.blob():r.json();
}
function click(id,fn){$(id).addEventListener('click',e=>{e.preventDefault();Promise.resolve().then(fn).catch(err=>toast(err.message));});}
function sizePage(){
  const s=pages[page];if(!s||s.hidden)return;
  const scale=Math.min(1,$('stage').clientWidth/s.offsetWidth);
  $('pages').style.transform='scale('+scale+')';$('pages').style.transformOrigin='top left';$('stage').style.height=s.offsetHeight*scale+'px';
}
new ResizeObserver(sizePage).observe($('stage'));
function flip(i,top=false){
  page=Math.max(0,Math.min(pages.length-1,i));pages.forEach((s,j)=>s.hidden=j!==page);
  $('pageNo').textContent=pages.length?(page+1)+' / '+pages.length:'—';$('prev').disabled=page===0;$('next').disabled=page>=pages.length-1;sizePage();
  if(top)window.scrollTo(0,0);
}
function focusBlock(id,unit=null){
  const old=$('pages').querySelector('.focused');if(old)old.classList.remove('focused');
  const u=unit || document.getElementById(id);if(!u || !u.matches('.unit'))return;
  block=id;u.classList.add('focused');flip(pages.indexOf(u.closest('.sheet')));
}
async function openNote(id,anchor=null){
  const job=++loadToken,n=await api('read',{note_id:id});
  drawQueue=drawQueue.catch(()=>{}).then(async()=>{
    if(job!==loadToken)return;
    const previous=current?.id===n.id?page:0;current=n;block=null;
    $('empty').hidden=true;$('stage').hidden=false;for(const key of ['edit','export','paper'])$(key).disabled=false;
    $('paper').value=n.paper;$('handwriting').disabled=false;$('handwriting').value=n.handwriting||'handwritten';
    $('linkTool').disabled=n.blocks.length<2;
    $('crumb').textContent=n.course+' / '+n.chapter;document.title=n.title+' · 页间';
    pages=await Book.paginate($('pages'),[n]);if(job!==loadToken)return;
    flip(previous);if(anchor)focusBlock(anchor);
    history.replaceState(null,'','/?note='+n.id+(anchor?'#'+anchor:''));localStorage.setItem('inkbook-last',id);
    document.querySelectorAll('.topic').forEach(b=>b.classList.toggle('selected',b.dataset.id===id));window.inkReady=true;
  });return drawQueue;
}
async function tree(){
  const seq=++searchToken,q=$('search').value.trim(),rows=q?await api('search',{query:q,limit:50}):notes;
  if(seq!==searchToken)return;
  const root=$('tree'),closed=new Set([...root.querySelectorAll('details:not([open])')].map(d=>d.dataset.course));
  root.replaceChildren();$('count').textContent=rows.length+' 篇';
  const groups=new Map();
  for(const n of rows){if(!groups.has(n.course))groups.set(n.course,new Map());const c=groups.get(n.course);if(!c.has(n.chapter))c.set(n.chapter,[]);c.get(n.chapter).push(n);}
  for(const [course,chs] of groups){
    const d=el('details');d.open=!!q||!closed.has(course);d.dataset.course=course;d.append(el('summary','',course));
    for(const [ch,items] of chs){d.append(el('div','chapter-name',ch));for(const n of items){
      const b=el('button','topic'+(n.id===current?.id?' selected':''),n.title);b.dataset.id=n.id;b.title=pathText(n);
      b.onclick=()=>{openNote(n.id).catch(e=>toast(e.message));$('shelf').classList.remove('open');};d.append(b);}}
    root.append(d);}
  if(q&&!rows.length)root.append(el('p','chapter-name','没有找到相关笔记'));
}
async function catalog(){const next=await api('catalog'), stamp=JSON.stringify(next);notes=next;if(stamp!==versionOfCatalog){versionOfCatalog=stamp;await tree();}}
async function refresh(){if(document.querySelector('dialog[open]')||document.hidden)return;await catalog();if(current){const n=await api('read',{note_id:current.id});if(n.version!==current.version)await openNote(n.id,block);}else if(notes.length)await openNote(notes[0].id);}
click('prev',()=>flip(page-1,true));click('next',()=>flip(page+1,true));click('menu',()=>$('shelf').classList.add('open'));click('closeShelf',()=>$('shelf').classList.remove('open'));
$('search').oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>tree().catch(e=>toast(e.message)),150);};
function newNote(){
  $('createForm').reset();$('course').value=current?.course||'';$('chapter').value=current?.chapter||'';
  for(const [field,key] of [['courseList','course'],['chapterList','chapter']])$(field).replaceChildren(...[...new Set(notes.map(n=>n[key]))].map(t=>new Option(t,t)));
  $('createDialog').showModal();$('topic').focus();
}
click('new',newNote);click('emptyNew',newNote);
document.querySelectorAll('.dismiss').forEach(b=>b.onclick=e=>{e.preventDefault();b.closest('dialog').close();});
$('createForm').onsubmit=async e=>{e.preventDefault();try{
  const text=$('firstText').value,r=await api('create',{course:$('course').value,chapter:$('chapter').value,title:$('topic').value,blocks:text.trim()?[{text}]:[]});
  if(r.status==='already_exists'){toast('相同位置已有这篇笔记，可打开后补写。');return;}
  $('createDialog').close();await catalog();await openNote(r.note_id);toast('已创建笔记');
}catch(err){toast(err.message);}};
function showEditor(n,id=null,kind='markdown',asset=null,after=null){
  const i=n.blocks.findIndex(b=>b.id===id),b=n.blocks[i];
  editor={n,id:b?.id||null,kind:b?.kind||kind,asset:b?.asset||asset,strokes:structuredClone(b?.strokes||[]),tool:'pen',active:null};
  const pos=b?(n.blocks[i-1]?.id||''):(after??n.blocks.at(-1)?.id??'');
  $('blockSelect').replaceChildren(...n.blocks.map((k,j)=>new Option((j+1)+' · '+short(k),k.id)));
  if(!b)$('blockSelect').add(new Option('新增'+(kind==='image'?'图片':'文字'),'new'));$('blockSelect').value=b?.id||'new';
  $('after').replaceChildren(new Option('小节开头',''),...n.blocks.filter(k=>k.id!==b?.id).map(k=>new Option(short(k),k.id)));$('after').value=pos;
  $('editPath').textContent=pathText(n);$('editAlert').hidden=true;$('label').value=b?.label||'';$('source').value=b?.text||'';$('isAside').checked=editor.kind==='aside';$('isAside').disabled=!!b;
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
document.addEventListener('paste',e=>{const it=[...(e.clipboardData?.items||[])].find(x=>x.kind==='file'&&x.type.startsWith('image/'));if(it&&!$('createDialog').open){e.preventDefault();addFile(it.getAsFile()).catch(err=>toast(err.message));}});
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
  const r=editor.id?await api('edit',{note_id:n.id,version:n.version,block_id:editor.id,changes:fields}):
    await api('insert',{note_id:n.id,version:n.version,after:$('after').value||null,blocks:[{...fields,kind:isImage?'image':$('isAside').checked?'aside':'markdown',...(isImage?{asset:editor.asset}:{})}]});
  await saved(r);
}catch(e){editError(e);}});
click('move',async()=>{try{await saved(await api('arrange',{note_id:editor.n.id,version:editor.n.version,block_id:editor.id,after:$('after').value||null}));}catch(e){editError(e);}});
click('remove',async()=>{if(confirm('删除这个内容块？')){try{await saved(await api('arrange',{note_id:editor.n.id,version:editor.n.version,block_id:editor.id,remove:true}));}catch(e){editError(e);}}});
for(const field of ['paper','handwriting']){
  $(field).onchange=async()=>{
    const n=current;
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
  const mode=e.target.dataset.export;if(!mode)return;$('exportMenu').hidden=true;$('export').disabled=true;toast('正在排版导出…');
  try{const n=current,fmt=mode==='png'?'png':'pdf',num=page+1;const bytes=await api('export',{note_id:mode==='book'?null:n.id,version:mode==='book'?null:n.version,format:fmt,page:num},true);
    const a=el('a'),url=URL.createObjectURL(bytes);a.href=url;a.download=(mode==='book'?'页间-整本':n.title+(mode==='png'?'-第'+num+'页':''))+'.'+fmt;a.click();setTimeout(()=>URL.revokeObjectURL(url),60000);toast('已导出 '+fmt.toUpperCase());
  }catch(err){toast(err.message);}finally{$('export').disabled=false;}
};
(async()=>{await catalog();const id=new URLSearchParams(location.search).get('note')||localStorage.getItem('inkbook-last');const n=notes.find(v=>v.id===id)||[...notes].sort((a,b)=>b.updated.localeCompare(a.updated))[0];
  if(n)await openNote(n.id,location.hash.slice(1)||null);else{$('empty').hidden=false;$('stage').hidden=true;for(const key of ['edit','export','paper'])$(key).disabled=true;}
  setInterval(()=>refresh().catch(()=>{}),7000);window.addEventListener('focus',()=>refresh().catch(()=>{}));window.addEventListener('hashchange',()=>focusBlock(location.hash.slice(1)));
})().catch(e=>{window.inkError=e.message;toast(e.message);});
