(async()=>{
  const cfg=JSON.parse(document.getElementById('note-data').textContent);
  window.inkAssetBase=new URL(cfg.assetBase,location.href).href;
  window.inkTextbookFiles=cfg.textbookFiles;
  await Book.paginate(document.getElementById('pages'),cfg.notes);
  function locate(){
    document.querySelector('.located')?.classList.remove('located');
    const unit=document.getElementById(location.hash.slice(1));
    if(unit?.matches('.unit')){unit.classList.add('located');unit.scrollIntoView({block:'center'});}
  }
  locate();
  window.addEventListener('hashchange',locate);
  window.inkReady=true;
})().catch(e=>{document.getElementById('reader-bar').append(e.message);});
