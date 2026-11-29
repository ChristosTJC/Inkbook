/* The editor and both exports use these exact pages. All distances here are CSS pixels. */
const Book = (() => {
  const md = window.markdownit({html:false, linkify:false, breaks:true, typographer:false});
  const el = (tag, cls, txt) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt !== undefined) n.textContent = txt;
    return n;
  };
  const safeImage = /^\/assets\/[0-9a-f]{64}\.(png|jpg|gif|webp|svg)$/;
  const oldImage = md.renderer.rules.image;
  md.renderer.rules.image = (tokens,i,...rest) => safeImage.test(tokens[i].attrGet('src') || '')
    ? oldImage(tokens,i,...rest) : md.utils.escapeHtml(tokens[i].content || '图片');
  const sourceLink = /^(?:https?:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?)?(\/textbooks\/tb-[0-9a-f]{24}\/)(book\.(?:pdf|epub)|page-[1-9]\d{0,4}\.pdf)(#page=[1-9]\d*)?$/;
  md.renderer.rules.link_open = (tokens,i,options,env,renderer) => {
    const token=tokens[i], match=sourceLink.exec(token.attrGet('href')||'');
    if(match){
      let filename=match[2];
      if(filename==='book.epub'){
        // Older citations stored the EPUB position in their label, even though the URL opened the cover.
        let label='';
        for(let j=i+1;j<tokens.length&&tokens[j].type!=='link_close';j++)label+=tokens[j].content;
        const position=/^教材依据[\s\S]*EPUB 排版位置 ([1-9]\d{0,4})$/.exec(label);
        if(position)filename='page-'+position[1]+'.pdf';
      }
      const route=match[1]+filename, fragment=match[3]||'';
      const files=window.inkTextbookFiles;
      if(files && !files[route]){
        token.attrs=token.attrs.filter(([name])=>name!=='href');
        token.attrSet('aria-disabled','true');token.attrSet('title','当前笔记库里没有这本教材的原文件');
      }else{
        if(files) token.attrSet('href',files[route]+fragment);
        else if(window.inkBookOrigin || location.protocol!=='file:')
          token.attrSet('href',(window.inkBookOrigin||'')+route+fragment);
        token.attrSet('target','_blank');token.attrSet('rel','noopener');
      }
    }
    return renderer.renderToken(tokens,i,options);
  };
  function math(source, display) {
    return katex.renderToString(source.trim(), {displayMode:display, throwOnError:false, trust:false,
      strict:'ignore', output:'htmlAndMathml', maxExpand:1000, maxSize:40});
  }
  function endDelimiter(s, marker, from) {
    let at = s.indexOf(marker,from);
    while (at > 0 && s[at-1] === '\\' && s[at-2] !== '\\') at=s.indexOf(marker,at+marker.length);
    return at;
  }
  md.inline.ruler.before('escape','tex_inline',(st,silent) => {
    const s=st.src, p=st.pos;
    const pair=[['$$','$$'],['\\[','\\]'],['\\(','\\)'],['$','$']].find(([start])=>s.startsWith(start,p));
    if (!pair) return false;
    const [start,end]=pair, at=endDelimiter(s,end,p+start.length);
    if (at<=p+start.length) return false;
    if (!silent) {
      const t=st.push('ink_math','',0);
      t.content=s.slice(p+start.length,at);
      t.meta={display:start==='$$' || start==='\\['};
    }
    st.pos=at+end.length;
    return true;
  });
  md.block.ruler.before('fence','tex_block',(st,startLine,endLine,silent)=>{
    const first=st.src.slice(st.bMarks[startLine]+st.tShift[startLine],st.eMarks[startLine]).trim();
    const opener=first.startsWith('$$')?'$$':first.startsWith('\\[')?'\\[':null;
    if (!opener) return false;
    const closer=opener==='$$'?'$$':'\\]';
    let source=first.slice(2), line=startLine;
    while (!source.trimEnd().endsWith(closer) && line+1<endLine) {
      line++;
      source+='\n'+st.src.slice(st.bMarks[line],st.eMarks[line]);
    }
    if (!source.trimEnd().endsWith(closer)) return false;
    const inner=source.trimEnd().slice(0,-2);
    if (inner.includes(closer)) return false;
    if (silent) return true;
    const t=st.push('ink_display','',0);
    t.block=true; t.content=inner; t.map=[startLine,line+1]; st.line=line+1;
    return true;
  },{alt:['paragraph','reference','blockquote','list']});
  md.renderer.rules.ink_math=(ts,i)=>math(ts[i].content,ts[i].meta.display);
  md.renderer.rules.ink_display=(ts,i)=>'<div class="equation">'+math(ts[i].content,true)+'</div>\n';
  const ns='http://www.w3.org/2000/svg';
  function svgTag(tag, attrs) {
    const n=document.createElementNS(ns,tag);
    for (const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
    return n;
  }
  function paint(overlay,strokes,w,h) {
    overlay.setAttribute('viewBox','0 0 '+w+' '+h);
    overlay.replaceChildren();
    for (const s of strokes || []) {
      const pts=s.points.map(([x,y])=>[x*w,y*h]), a=pts[0], z=pts.at(-1);
      const width=(s.weight || .004)*Math.max(w,h);
      const attrs={fill:'none',stroke:s.color,'stroke-width':width,'stroke-linecap':'round','stroke-linejoin':'round'};
      if (s.tool==='arrow' && pts.length>1) {
        const theta=Math.atan2(z[1]-a[1], z[0]-a[0]), tip=Math.max(3*width,.024*w);
        const head=sign=>[z[0]-tip*Math.cos(theta+sign*.52),z[1]-tip*Math.sin(theta+sign*.52)];
        overlay.append(svgTag('path',{...attrs,d:'M '+a+' L '+z+' M '+head(1)+' L '+z+' L '+head(-1)}));
      } else if (pts.length===1) {
        overlay.append(svgTag('circle',{cx:a[0],cy:a[1],r:width/2,fill:s.color}));
      } else {
        overlay.append(svgTag('polyline',{...attrs,points:pts.map(p=>p.join(',')).join(' ')}));
      }
    }
  }
  async function figure(b) {
    const f=el('figure','figure'), box=el('div','image-surface'), img=el('img');
    const caption=el('figcaption');
    if(b.caption){
      caption.innerHTML=md.renderInline(b.caption);
      for(const nested of caption.querySelectorAll('img'))nested.replaceWith(nested.alt);
    }
    img.alt=b.label || caption.textContent || '笔记插图'; img.src=(window.inkAssetBase || '/assets/')+b.asset;
    await img.decode();
    const w=img.naturalWidth,h=img.naturalHeight;
    box.style.width=(b.width||88)+'%';
    box.style.maxWidth=(470*w/h)+'px';
    box.style.marginLeft=b.align==='left'?'0':'auto';
    box.style.marginRight=b.align==='right'?'0':'auto';
    const overlay=svgTag('svg',{class:'ink-overlay','aria-hidden':'true'});
    paint(overlay,b.strokes,w,h);
    box.append(img,overlay); f.append(box);
    if (b.caption) f.append(caption);
    return f;
  }
  function inkText(root, key) {
    let state = 17;
    for (const c of key) state = (Math.imul(state,31) + c.codePointAt(0)) >>> 0;
    const walker = document.createTreeWalker(root,NodeFilter.SHOW_TEXT), texts = [];
    while (walker.nextNode()) {
      if (!walker.currentNode.parentElement.closest('.katex,math,svg,code,pre,table')) texts.push(walker.currentNode);
    }
    for (const node of texts) {
      const frag = document.createDocumentFragment();
      let start = 0;
      for (const hit of node.data.matchAll(/[\u3400-\u9fff]/gu)) {
        state = (Math.imul(state,1664525) + 1013904223) >>> 0;
        if (state % 8 !== 0) continue;
        frag.append(node.data.slice(start,hit.index));
        const s = el('span','pen-mark',hit[0]);
        s.style.setProperty('--slant',(((state>>>8)%29-14)/10)+'deg');
        s.style.setProperty('--lift',(((state>>>16)%13-6)/10)+'px');
        frag.append(s);
        start = hit.index + hit[0].length;
      }
      if (start) { frag.append(node.data.slice(start)); node.replaceWith(frag); }
    }
  }
  async function blockUnits(b,handwritten) {
    let children;
    if (b.kind==='image') children=[await figure(b)];
    else {
      const temp=el('div');
      temp.innerHTML=md.render(b.text||'');
      // Restrict photo glyphs to ordinary Latin variables and digits. KaTeX still
      // positions fractions, scripts, root signs, operators and stretchy delimiters.
      if (handwritten) for (const cell of temp.querySelectorAll('.katex-html .mord')) {
        if (cell.childElementCount || !/^[a-zA-Z0-9]+$/.test(cell.textContent)) continue;
        if (cell.className === 'mord') cell.classList.add('ink-upright');
        if (cell.className === 'mord mathnormal') cell.classList.add('ink-italic');
      }
      if (handwritten) inkText(temp,b.key || b.id);
      children=[...temp.children];
      for (const img of temp.querySelectorAll('img')) {
        if (window.inkAssetBase && safeImage.test(img.getAttribute('src') || '')) {
          img.src=window.inkAssetBase+img.getAttribute('src').slice(8);
        }
        await img.decode();
      }
    }
    const units=children.map((node,i)=>{
      const u=el('div','unit'+(b.kind==='aside'?' aside':''));
      u.dataset.block=b.id;
      if (b.label && i===0) u.append(el('div','block-label',b.label));
      u.append(node);
      return u;
    });
    return units;
  }
  function leaf(n,i) {
    const sheet=el('article','sheet '+n.paper+(n.handwriting==='neat'?' neat':' handwritten')+(i?' continuation':''));
    sheet.dataset.note=n.id;
    const top=el('header','paper-meta');
    top.append(el('span','',n.course+'   /   '+n.chapter),el('span','folio-mark',i?'续页':'学习手记'));
    const title=el(i?'h2':'h1','paper-title',n.title);
    const flow=el('div','page-flow');
    const foot=el('footer','paper-foot');
    foot.append(el('span','','页 间'),el('span','page-ordinal'));
    sheet.append(top,title,flow,foot);
    return sheet;
  }
  function snap(u) {
    u.style.paddingBottom='0';
    const width=u.clientWidth;
    for (const k of u.querySelectorAll('.katex-display > .katex')) {
      k.style.fontSize='';
      const inner=k.querySelector('.katex-html');
      if (inner && inner.offsetWidth>width-12) k.style.fontSize=((width-12)/inner.offsetWidth)+'em';
    }
    const height=u.offsetHeight;
    u.style.paddingBottom=((28-height%28)%28)+'px';
  }
  function fits(flow) {
    const last=flow.lastElementChild;
    return !last || last.offsetTop+last.offsetHeight <= flow.clientHeight+1;
  }
  // Keep inline mathematics and images atomic. Range clones preserve Markdown emphasis and links.
  function boundaries(root) {
    const result=[];
    function visit(node) {
      if (node.nodeType===3) {
        let at=0;
        for (const char of node.data) { at+=char.length; result.push([node,at]); }
      } else if (node.nodeType===1) {
        if (node.matches('.katex,.katex-display,img,br,svg')) {
          result.push([node.parentNode,[...node.parentNode.childNodes].indexOf(node)+1]);
        } else for (const child of node.childNodes) visit(child);
      }
    }
    visit(root);
    return result;
  }
  function half(unit,elem,point,first) {
    const clone=unit.cloneNode(false), outer=elem.cloneNode(false);
    const range=document.createRange();
    range.selectNodeContents(elem);
    if (first) range.setEnd(...point); else range.setStart(...point);
    outer.append(range.cloneContents());
    if (first && unit.firstElementChild?.classList.contains('block-label')) clone.append(unit.firstElementChild.cloneNode(true));
    clone.append(outer);
    return clone;
  }
  function splitText(flow,u) {
    const e=u.lastElementChild;
    if (!e.matches('p,pre,blockquote,ul,ol,h1,h2,h3,h4,div') || e.matches('.equation,.block-label')) return null;
    const points=boundaries(e);
    let lo=0, hi=points.length-2, best=-1;
    while(lo<=hi){
      const mid=Math.floor((lo+hi)/2), part=half(u,e,points[mid],true);
      flow.append(part); snap(part);
      const ok=fits(flow); part.remove();
      if(ok){best=mid;lo=mid+1;}else hi=mid-1;
    }
    if(best<0) return null;
    return [half(u,e,points[best],true),half(u,e,points[best],false)];
  }
  function splitRows(flow,u) {
    const table=u.lastElementChild;
    if(table.tagName!=='TABLE' || !table.tBodies.length) return null;
    const count=table.tBodies[0].rows.length;
    const subset=(start,end,first)=>{
      const part=u.cloneNode(true), copy=part.querySelector('tbody');
      [...copy.rows].forEach((r,i)=>{if(i<start||i>=end) r.remove();});
      if(!first) part.querySelector('.block-label')?.remove();
      return part;
    };
    let best=0;
    for(let i=1;i<count;i++){
      const part=subset(0,i,true);flow.append(part);snap(part);
      const ok=fits(flow);part.remove();if(!ok)break;best=i;
    }
    return best?[subset(0,best,true),subset(best,count,false)]:null;
  }
  function marginArrows(sheets, arrows) {
    const anchors=new Map();
    const pages=sheets.map((sheet,page)=>{
      const rect=sheet.getBoundingClientRect(), w=sheet.offsetWidth, h=sheet.offsetHeight;
      const flow=sheet.querySelector('.page-flow'), fr=flow.getBoundingClientRect();
      const sx=w/rect.width, sy=h/rect.height;
      for(const u of flow.children) {
        const id=u.dataset.block, content=u.lastElementChild;
        if(!id) continue;
        // An equation is a more precise endpoint than the first line of a formula block.
        const priority=content.matches('.equation')?2:content.matches('figure')?1:0;
        if(anchors.has(id) && anchors.get(id).priority>=priority) continue;
        const box=content.getBoundingClientRect();
        const offset=priority ? box.height*sy/2 : Math.min(15,box.height*sy/2);
        anchors.set(id,{page,priority,node:u,y:(box.top-rect.top)*sy+offset});
      }
      return {sheet,w,h,left:(fr.left-rect.left)*sx,right:(fr.right-rect.left)*sx,
              segments:[],occupied:{left:[[],[],[]],right:[[],[],[]]}};
    });
    for(const [id,anchor] of anchors) anchor.node.id=id;
    function stub(p,y,sign){
      const end=Math.min(p.h-66, Math.max(106,y+sign*82));
      return Math.abs(end-y)>=42 ? end : y-sign*66;
    }
    arrows.forEach((arrow,index)=>{
      const a=anchors.get(arrow.source), b=anchors.get(arrow.target);
      if(!a||!b) return;
      const add=(page,start,end,jump,peer,tag)=>pages[page].segments.push(
        {arrow,index,start,end,jump,peer,tag});
      if(a.page===b.page) add(a.page,a.y,b.y,arrow.target,b.page,'');
      else {
        const dir=b.page>a.page?1:-1;
        add(a.page,a.y,stub(pages[a.page],a.y,dir),arrow.target,b.page,'至');
        add(b.page,stub(pages[b.page],b.y,-dir),b.y,arrow.source,a.page,'自');
      }
    });
    for(const p of pages){
      if(!p.segments.length) continue;
      const overlay=svgTag('svg',{class:'margin-ink',viewBox:'0 0 '+p.w+' '+p.h,'aria-label':'页边索引'});
      p.sheet.append(overlay);
      for(const {arrow,index,start,end,jump,peer,tag} of p.segments){
        const side=arrow.side==='left'?'left':'right', sign=side==='left'?-1:1;
        const lo=Math.min(start,end)-7,hi=Math.max(start,end)+7;
        const lanes=p.occupied[side];
        const loads=lanes.map(spans=>spans.reduce((v,[a,b])=>v+Math.max(0,Math.min(hi,b)-Math.max(lo,a)),0));
        const lane=loads.indexOf(Math.min(...loads));lanes[lane].push([lo,hi]);
        const edge=p[side]+4*sign, rail=edge+(15+lane*6)*sign, dy=end-start;
        const bend=Math.sign(dy)*Math.min(12,Math.abs(dy)/3);
        const a=svgTag('a',{href:'#'+jump,class:'margin-link','data-jump':jump,'data-ref':arrow.id,
                            'data-peer-page':peer+1,'aria-label':(arrow.label||'段落索引')+'，转到本篇第 '+(peer+1)+' 页'});
        const title=svgTag('title',{});title.textContent=a.getAttribute('aria-label');a.append(title);
        const d='M '+edge+' '+start+' Q '+rail+' '+(start-1.4)+' '+rail+' '+(start+bend)
          +' C '+(rail+sign*1.9)+' '+(start+dy*.37)+' '+(rail-sign*1.2)+' '+(start+dy*.67)+' '+rail+' '+(end-bend)
          +' Q '+rail+' '+(end+.7)+' '+edge+' '+end;
        a.append(svgTag('path',{class:'margin-stroke',d}),
                 svgTag('path',{class:'margin-hit',d}),
                 svgTag('circle',{class:'margin-dot',cx:edge,cy:start,r:1.7}),
                 svgTag('path',{class:'margin-tip',d:'M '+(edge+7*sign)+' '+(end-3.8)+' L '+edge+' '+end+' L '+(edge+6*sign)+' '+(end+3.1)}));
        const label=arrow.label||'';
        if(tag) {
          const y=tag==='至'?end:start;
          const t=svgTag('text',{class:'margin-page',x:edge+sign*11,y:y+(y>p.h-91?-8:15),'text-anchor':'middle'});
          t.textContent=tag+' P'+(peer+1);a.append(t);
        }
        if(label && Math.abs(dy)>35){
          const chars=Array.from(label);
          const available=Math.max(1,Math.floor((Math.abs(dy)-14)/13));
          const shown=chars.length<=available?chars:available>=2?[...chars.slice(0,available-1),'…']:['↗'];
          const x=rail+sign*9,y=(start+end)/2-(shown.length-1)*6.5+4;
          const t=svgTag('text',{class:'margin-label','text-anchor':'middle'});
          shown.forEach((ch,j)=>{const glyph=svgTag('tspan',{x,y:y+j*13});glyph.textContent=ch;t.append(glyph);});
          a.append(t);
        }
        overlay.append(a);
      }
    }
  }
  async function paginate(container,notes) {
    container.replaceChildren();
    const sheets=[];
    for(const n of notes) {
      const local=[];
      const next=()=>{
        const s=leaf(n,local.length);
        container.append(s);sheets.push(s);local.push(s);
        return s.querySelector('.page-flow');
      };
      let flow=next();
      const handwritten=n.handwriting!=='neat';
      const units=(await Promise.all(n.blocks.map(b=>blockUnits(b,handwritten)))).flat();
      // Load the actual handwriting and equation faces before measuring heights.
      const sample=el('div','measure-sample'+(handwritten?' handwritten':' neat')); sample.append(...units.map(u=>u.cloneNode(true)));
      container.append(sample); sample.getBoundingClientRect();
      await document.fonts.ready; sample.remove();
      for(const initial of units) {
        let u=initial;
        for(;;) {
          flow.append(u);snap(u);
          if(fits(flow)) break;
          u.remove();
          const heightLeft=flow.clientHeight-(flow.lastElementChild ? flow.lastElementChild.offsetTop+flow.lastElementChild.offsetHeight:0);
          const parts=(heightLeft>=84 || !flow.children.length) && (splitRows(flow,u)||splitText(flow,u));
          if(parts) {
            flow.append(parts[0]);snap(parts[0]);flow=next();u=parts[1];continue;
          }
          if(!flow.children.length) {
            // Oversized indivisible content (e.g. a very tall matrix or a single table row).
            flow.append(u);snap(u);
            const scale=Math.min(flow.clientHeight/u.offsetHeight, flow.clientWidth/Math.max(1,u.scrollWidth));
            u.style.zoom=String(Math.min(1,scale)*.99);
            break;
          }
          const prior=flow.lastElementChild;
          const carry=flow.children.length>1 && prior.lastElementChild.matches('h1,h2,h3,h4');
          if(carry) prior.remove();
          flow=next();
          if(carry){flow.append(prior);snap(prior);}
        }
      }
      local.forEach((s,i)=>s.querySelector('.page-ordinal').textContent=String(i+1).padStart(2,'0')+' / '+String(local.length).padStart(2,'0'));
      marginArrows(local,n.arrows || []);
    }
    return sheets;
  }
  function loadLettering(url) {
    return new Promise((resolve,reject)=>{
      const old=document.getElementById('inkbook-lettering'), link=document.createElement('link');
      link.rel='stylesheet';link.href=url;
      link.onload=()=>{old?.remove();link.id='inkbook-lettering';resolve();};
      link.onerror=()=>{link.remove();reject(new Error('无法载入笔记字号与个人字迹'));};
      document.head.append(link);
    });
  }
  return {el,svgTag,paint,paginate,blockUnits,loadLettering,inline:source=>md.renderInline(source)};
})();
