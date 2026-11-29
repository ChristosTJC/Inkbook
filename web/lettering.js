'use strict';

function makeLetteringDialog(request, applied) {
  const get=id=>document.getElementById(id);
  const dialog=get('letteringDialog'), form=get('letteringForm'), image=get('letteringPhotoView');
  const stage=get('letteringCropStage'), marker=get('letteringRect'), save=get('letteringSave');
  const styles=get('letteringProfiles'), nameInput=get('letteringName');
  let original, photoUrl=null, start=null, box=null;
  let selected, draftId;
  let sourceChanges={};
  const crops=new Map();

  function error(message) {
    const node=get('letteringError');
    node.textContent=message;node.hidden=!message;
    if (message && dialog.open) node.scrollIntoView({block:'nearest'});
  }
  const sourceButtons={samples:get('letteringSamplesAction'),font:get('letteringFontAction')};
  function showSources() {
    get('letteringFont').disabled=!!sourceChanges.font;
    get('letteringPhoto').disabled=!!sourceChanges.samples;
    const status=[];
    for (const [key,button] of Object.entries(sourceButtons)) {
      const active=!!selected?.[key];
      const source=active?selected:selected?.removed_sources?.[key];
      button.hidden=!source;
      if (!source) continue;
      const chars=Array.from(source.characters||'');
      const label=key==='font'?'字体「'+source.font_name+'」':' '+chars.length+' 个采字';
      const action=active?'移除':'恢复';
      const pending=!!sourceChanges[key];
      button.textContent=(pending?'取消':'')+action+label;
      button.disabled=key==='font'?!!get('letteringFont').files.length:!!(crops.size || photoUrl);
      if (pending) status.push('保存后'+action+label);
      else if (!active) status.push('已移除'+label);
      else if (key==='samples') status.push('已保存 '+chars.length+' 个字形　'+chars.join(' '));
      else status.push('已导入'+label);
    }
    get('letteringStatus').textContent=status.join('。');
    get('letteringStatus').hidden=!status.length;
  }
  for (const [key,button] of Object.entries(sourceButtons)) {
    button.onclick=()=>{
      if (!original.can_remove_sources) {
        error('请重新运行新版 Start.cmd，再在新页面管理已导入的字迹。');return;
      }
      if (sourceChanges[key]) delete sourceChanges[key];
      else if (selected[key]) sourceChanges[key]={remove:selected[key]};
      else sourceChanges[key]={restore:selected.removed_sources[key][key]};
      showSources();error('');
    };
  }
  function showProfile(id) {
    selected=original.profiles.find(item=>item.id===id);
    if (!selected) draftId=crypto.randomUUID();
    styles.value=selected?.id||'';
    nameInput.value=selected?.name||'';
    sourceChanges={};showSources();
  }
  styles.onchange=()=>{
    if (crops.size || photoUrl || get('letteringFont').files.length ||
        Object.keys(sourceChanges).length || nameInput.value.trim()!==(selected?.name||'')) {
      styles.value=selected?.id||'';
      error('当前字迹有待保存的修改。请先保存，或关闭面板放弃修改。');
      return;
    }
    showProfile(styles.value);error('');
    if (!selected) nameInput.focus();
  };
  function clearSelection() {
    start=null;box=null;marker.hidden=true;
  }
  function showCrops() {
    const list=get('letteringPending');
    list.replaceChildren();
    for (const [char,data] of crops) {
      const button=document.createElement('button'), preview=document.createElement('img');
      button.type='button';button.className='plain';button.setAttribute('aria-label','移除待保存的「'+char+'」');
      preview.src='data:image/png;base64,'+data;preview.alt='';
      button.append(preview, char+' ×');button.onclick=()=>{crops.delete(char);showCrops();};
      list.append(button);
    }
    showSources();
  }
  function releasePhoto() {
    if (photoUrl) URL.revokeObjectURL(photoUrl);
    photoUrl=null;image.removeAttribute('src');get('letteringCropArea').hidden=true;clearSelection();
  }
  dialog.addEventListener('close',()=>{releasePhoto();crops.clear();});
  dialog.addEventListener('cancel',event=>{if(save.disabled)event.preventDefault();});
  get('letteringClose').onclick=()=>dialog.close();
  get('letteringSize').oninput=()=>{get('letteringPercent').value=get('letteringSize').value+'%';};
  get('letteringPhoto').onchange=async event=>{
    releasePhoto();showSources();error('');
    const file=event.target.files[0];
    if (!file) return;
    try {
      photoUrl=URL.createObjectURL(file);showSources();image.src=photoUrl;
      await image.decode();
      get('letteringCropArea').hidden=false;
    } catch {error('无法打开照片，请选择 PNG、JPEG 或 WebP 图片。');}
  };
  function point(event) {
    const rect=image.getBoundingClientRect();
    return [Math.min(1,Math.max(0,(event.clientX-rect.left)/rect.width)),
            Math.min(1,Math.max(0,(event.clientY-rect.top)/rect.height))];
  }
  function select(end) {
    const left=Math.min(start[0],end[0]), top=Math.min(start[1],end[1]);
    const width=Math.abs(start[0]-end[0]), height=Math.abs(start[1]-end[1]);
    box=[left*image.naturalWidth,top*image.naturalHeight,width*image.naturalWidth,height*image.naturalHeight];
    Object.assign(marker.style,{left:left*100+'%',top:top*100+'%',width:width*100+'%',height:height*100+'%'});
    marker.hidden=false;
  }
  stage.onpointerdown=event=>{
    if(event.button!==0 || !image.naturalWidth)return;
    start=point(event);select(start);stage.setPointerCapture(event.pointerId);
  };
  stage.onpointermove=event=>{if(start)select(point(event));};
  stage.onpointerup=event=>{if(start){select(point(event));start=null;get('letteringChar').focus();}};
  stage.onpointercancel=clearSelection;

  get('letteringAdd').onclick=()=>{
    const char=get('letteringChar').value.trim();
    if([...char].length!==1 || !box || box[2]<5 || box[3]<5) {
      error('先框选一个完整的字，再输入这一个字。');return;
    }
    if(!crops.has(char) && crops.size>=96){error('请先保存这一批字形。');return;}
    const tile=document.createElement('canvas'), ratio=Math.min(1,220/Math.max(box[2],box[3]));
    tile.width=Math.max(1,Math.round(box[2]*ratio));tile.height=Math.max(1,Math.round(box[3]*ratio));
    tile.getContext('2d').drawImage(image,...box,0,0,tile.width,tile.height);
    crops.set(char,tile.toDataURL('image/png').split(',')[1]);
    get('letteringChar').value='';get('personalEnabled').checked=true;
    clearSelection();showCrops();error('');
  };
  get('letteringChar').onkeydown=e=>{
    if(e.key==='Enter' && !e.isComposing){e.preventDefault();get('letteringAdd').click();}
  };
  get('letteringFont').onchange=()=>{
    if(get('letteringFont').files.length)get('personalEnabled').checked=true;
    showSources();
  };
  form.onsubmit=async event=>{
    event.preventDefault();
    if(save.disabled)return;
    const file=get('letteringFont').files[0];
    if(file && file.size>20*1024*1024){error('字体超过 20 MiB。');return;}
    if(box || get('letteringChar').value.trim()){error('先点「添加这个字」，再保存。');return;}
    if(photoUrl && !crops.size && !file){error('照片已选好。请框选一个字，输入对应文字，再点「添加这个字」。');return;}
    const name=nameInput.value.trim();
    if(selected && !name){error('请填写字迹名称。');return;}
    const hasNewContent=!!(crops.size || file);
    if(!selected && !hasNewContent && (name || original.active_profile)){
      error('请先添加一个字形或导入字体文件，再保存这套字迹。');return;
    }
    save.disabled=true;form.inert=true;error('');
    try {
      const scale=Number(get('letteringSize').value), enabled=get('personalEnabled').checked;
      const args={};
      if(scale!==original.scale)args.scale=scale;
      if(enabled!==original.enabled)args.enabled=enabled;
      if(Object.keys(sourceChanges).length)args.source_changes=sourceChanges;
      if(selected && (selected.id!==original.active_profile || hasNewContent || name!==selected.name || args.source_changes)){
        args.profile_id=selected.id;
        if(name!==selected.name)args.profile_name=name;
      }else if(!selected && hasNewContent){
        args.new_profile=true;args.profile_id=draftId;
        if(name)args.profile_name=name;
      }
      if(crops.size)args.crops=Object.fromEntries(crops);
      if(file)args.font_data=await new Promise((resolve,reject)=>{
        const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);
        reader.onerror=()=>reject(new Error('无法读取字体文件'));reader.readAsDataURL(file);
      });
      if(Object.keys(args).length){
        const saved=await request('lettering',args);
        await Book.loadLettering('/lettering.css?v='+Date.now());
        const active=saved.profiles.find(item=>item.id===saved.active_profile);
        await applied(active?.font||active?.samples?active.name:undefined);
      }
      dialog.close();
    } catch(e){error(e.message);} finally{form.inert=false;save.disabled=false;}
  };
  return async function open() {
    original=await request('lettering');
    if(!Array.isArray(original.profiles))throw new Error('字迹列表需要新版笔记服务。请重新运行新版 Start.cmd，在新打开的页面继续。');
    form.reset();releasePhoto();crops.clear();showCrops();error('');
    styles.replaceChildren(...original.profiles.map(item=>new Option(item.name+(item.font||item.samples?'':'（已移除）'),item.id)),
      new Option(original.profiles.length?'＋ 新建字迹':'新建字迹（还没有已保存的字迹）',''));
    showProfile(original.active_profile);
    get('letteringSize').value=original.scale;get('letteringPercent').value=original.scale+'%';
    get('personalEnabled').checked=original.enabled;
    get('photoLettering').open=false;get('fontLettering').open=false;dialog.showModal();
  };
}
