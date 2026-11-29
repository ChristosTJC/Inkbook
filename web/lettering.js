'use strict';

function makeLetteringDialog(request, applied) {
  const get=id=>document.getElementById(id);
  const dialog=get('letteringDialog'), form=get('letteringForm'), image=get('letteringPhotoView');
  const stage=get('letteringCropStage'), marker=get('letteringRect'), save=get('letteringSave');
  let original, photoUrl=null, start=null, box=null;
  const crops=new Map();

  function error(message) {
    const node=get('letteringError');
    node.textContent=message;node.hidden=!message;
  }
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
  }
  function releasePhoto() {
    if (photoUrl) URL.revokeObjectURL(photoUrl);
    photoUrl=null;image.removeAttribute('src');get('letteringCropArea').hidden=true;clearSelection();
  }
  dialog.addEventListener('close',()=>{releasePhoto();crops.clear();});
  get('letteringClose').onclick=()=>dialog.close();
  get('letteringSize').oninput=()=>{get('letteringPercent').value=get('letteringSize').value+'%';};
  get('letteringPhoto').onchange=async event=>{
    releasePhoto();error('');
    const file=event.target.files[0];
    if (!file) return;
    try {
      photoUrl=URL.createObjectURL(file);image.src=photoUrl;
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
  get('letteringFont').onchange=()=>{if(get('letteringFont').files.length)get('personalEnabled').checked=true;};
  form.onsubmit=async event=>{
    event.preventDefault();
    if(save.disabled)return;
    const file=get('letteringFont').files[0];
    if(file && file.size>20*1024*1024){error('字体超过 20 MiB。');return;}
    if(box || get('letteringChar').value.trim()){error('先点「添加这个字」，再保存。');return;}
    save.disabled=true;error('');
    try {
      const scale=Number(get('letteringSize').value), enabled=get('personalEnabled').checked;
      const args={};
      if(scale!==original.scale)args.scale=scale;
      if(enabled!==original.enabled)args.enabled=enabled;
      if(crops.size)args.crops=Object.fromEntries(crops);
      if(file)args.font_data=await new Promise((resolve,reject)=>{
        const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);
        reader.onerror=()=>reject(new Error('无法读取字体文件'));reader.readAsDataURL(file);
      });
      if(Object.keys(args).length){
        await request('lettering',args);
        await Book.loadLettering('/lettering.css?v='+Date.now());
        await applied();
      }
      dialog.close();
    } catch(e){error(e.message);} finally{save.disabled=false;}
  };
  return async function open() {
    original=await request('lettering');form.reset();releasePhoto();crops.clear();showCrops();error('');
    get('letteringSize').value=original.scale;get('letteringPercent').value=original.scale+'%';
    get('personalEnabled').checked=original.enabled;
    const count=[...original.characters].length;
    get('letteringStatus').textContent=[
      count?'已采 '+count+' 个字形。':'',
      original.font_name?'已导入 '+original.font_name+'。':'',
      '照片中已采的字优先使用你的笔迹，其余字沿用笔记字体。'
    ].join('');
    get('photoLettering').open=false;get('fontLettering').open=false;dialog.showModal();
  };
}
