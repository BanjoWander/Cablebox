'use strict';
function tmStatus(){
 if(state?.tmdbReady && !$("#tm-brand"))$("#tm-settings").insertAdjacentHTML("beforeend",'<img id="tm-brand" alt="TMDB" width="100" referrerpolicy="no-referrer" src="https://www.themoviedb.org/assets/2/v4/logos/v2/blue_short-8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c.svg">');
 $('#tm-status').textContent=state?.tmdbReady?'Connected · Select a programme or recording to match it.':'Disconnected · Your XMLTV guide works independently.';
}
const tmApi=(op,data={})=>api('/api/tmdb',{op,...data});
for(const [id,op] of [['connect','connect'],['remove','disconnect']]){
 $('#tm-'+id).onclick=e=>action(e.target,async()=>{
  const token=$('#tm-key').value;$('#tm-key').value='';
  const r=await tmApi(op,op==='connect'?{token}:{});
  await refresh();tmStatus();toast(r.message)
 })
}
function tmPic(path,still=false){
 return /^\/[a-zA-Z0-9_-]+\.(jpg|png|webp)$/.test(path)?`<img loading="lazy" referrerpolicy="no-referrer" alt="" class="${still?'tm-still':'tm-cover'}" src="https://image.tmdb.org/t/p/w300${path}">`:''
}
function tmName(j){
 const m=state.metadata?.[j.programmeId||j.id];if(!m)return '';
 const eps=m.episodes;
 return [m.show.name,eps.map(e=>e.code).join('-')||j.episode,eps.map(e=>e.name).join('; ')||j.subtitle].filter(Boolean).join(' - ')
}
function tmCard(p,job=false){
 const m=state.metadata?.[p.programmeId||p.id];
 return `<div class="tm-card">${m?`<strong>${esc(m.show.name)}</strong>${m.episodes.map(e=>'<small>'+esc(e.code+' · '+e.name)+'</small>').join('')}`:''}<button class="btn small" data-tm="${esc(p.id)}" data-kind="${job?'job':'guide'}">${m?'View match':'Match on TMDB'}</button></div>`
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-tm]');if(!b)return;
 const item=(b.dataset.kind==='job'?state.jobs:programmes).find(p=>p.id===b.dataset.tm);
 if(item)openTm(item)
});
function openTm(p){
 const pid=p.programmeId||p.id,old=state.metadata?.[pid];
 let show=old?.show,chosen=[...(old?.episodes||[])],serial=0;
 const num=String(p.episode||'').match(/S0*(\d+)\s*E0*(\d+)/i);
 modal('Show & episode details',`<section id="tm"><div class="tm-source"><b>TV guide · ${esc(p.title)}</b><br>${esc([p.episode,p.subtitle,p.desc].filter(Boolean).join(' · ').slice(0,320))}</div>
 ${state.tmdbReady?`<form id="tm-form" class="actions"><input aria-label="Series title" value="${esc(show?.name||p.title)}" required><select aria-label="Metadata language"><option>en-US</option><option>nl-NL</option></select><button class="btn primary">Search</button></form>`:'<button class="btn" id="tm-setup">Connect TMDB in Settings</button>'}
 <div id="tm-show"></div><div id="tm-picked"></div><div id="tm-results"></div>
 <small>Compare with the guide before saving. One broadcast can contain several TMDB episodes. Select each in broadcast order.</small>
 <div class="actions"><button id="tm-save" class="btn primary">Save match</button><button class="btn" id="tm-clear">Remove match</button></div>
 <small>This product uses the TMDB API but is not endorsed or certified by TMDB.</small></section>`);
 const box=$('#tm-results'),picked=$('#tm-picked'),head=$('#tm-show'),form=$('#tm-form');
 const lang=()=>form.querySelector('select').value;
 function display(){
  head.innerHTML=show?`<div class="tm-row">${tmPic(show.poster_path)}<div><b>${esc(show.name)}</b><small>${esc([show.first_air_date,show.status,...(show.genres||[]).map(g=>g.name)].filter(Boolean).join(' · '))}</small>${esc(show.overview)}</div></div>`:'';
  picked.innerHTML=chosen.map((ep,i)=>`<div class="tm-row">${tmPic(ep.still_path,true)}<div><b>${esc(ep.code+' · '+ep.name)}</b><small>${esc([ep.air_date,ep.runtime?ep.runtime+' min':''].filter(Boolean).join(' · '))}</small>${esc(ep.overview)}<div class="actions">${i?'<button class="btn small" data-up="'+i+'">Move earlier</button>':''}<button class="btn small" data-drop="${i}">Remove</button></div></div></div>`).join('');
  $('#tm-save').disabled=!show;$('#tm-clear').hidden=!old;
  $('#tm-save').textContent=chosen.length?'Save '+chosen.length+' segment'+(chosen.length===1?'':'s')+' together':'Save show only';
  box.querySelectorAll('[data-ep]').forEach(x=>x.disabled=chosen.some(ep=>String(ep.id)===x.dataset.ep))
 }
 picked.onclick=e=>{
  const d=e.target.dataset;
  if(d.drop!==undefined)chosen.splice(+d.drop,1);
  if(d.up){const i=+d.up;[chosen[i],chosen[i-1]]=[chosen[i-1],chosen[i]]}
  display()
 };
 for(const id of ['save','clear'])$('#tm-'+id).onclick=e=>action(e.target,async()=>{
  const r=await tmApi('save',{pid,match:id==='save'?{show,episodes:chosen}:null});
  closeModal();await refresh();if(tab==='guide')renderDetail();toast(r.message)
 });
 display();
 if(!form){$('#tm-setup').onclick=()=>{closeModal();setTab('settings')};return}
 async function load(op,data,fn){
  const n=++serial;box.textContent='Looking up TMDB…';
  try{const r=await tmApi(op,{...data,lang:lang()});if(n===serial&&box.isConnected){box.innerHTML='';fn(r)}}
  catch(e){if(n===serial)box.textContent=e.message}
 }
 function choose(series){
  load('show',{series},s=>{
   if(String(show?.id)!==String(s.id))chosen=[];
   show=s;display();
   const seasons=s.seasons||[];
   if(!seasons.length){box.textContent='No seasons available.';return}
   function season(k){
    load('season',{series,season:k},r=>{
     box.innerHTML='<div class="actions"><select aria-label="Season">'+seasons.map(a=>'<option value="'+Number(a.season_number)+'">'+esc(a.name)+'</option>').join('')+'</select><input placeholder="Filter episodes" type="search"></div><div class="tm-list"></div>';
     const sel=box.querySelector('select'),input=box.querySelector('input'),list=box.querySelector('.tm-list');
     sel.value=k;sel.onchange=()=>season(+sel.value);
     function draw(){
      list.innerHTML='';
      for(const ep of r.episodes){
       ep.code='S'+String(ep.season_number).padStart(2,'0')+'E'+String(ep.episode_number).padStart(2,'0');
       if(!(ep.code+' '+ep.name+' '+ep.overview).toLowerCase().includes(input.value.toLowerCase()))continue;
       const b=document.createElement('button');b.className='tm-row';b.dataset.ep=ep.id;
       const hint=num&&+num[1]===+k&&+num[2]===ep.episode_number;
       b.innerHTML=tmPic(ep.still_path,true)+'<div><b>'+esc(ep.code+' · '+ep.name)+'</b><small>'+esc([hint?'Guide number':null,ep.air_date,ep.runtime?ep.runtime+' min':''].filter(Boolean).join(' · '))+'</small>'+esc((ep.overview||'').slice(0,155))+'</div>';
       b.onclick=()=>{if(chosen.length>=12)return toast('Up to 12 segments.',true);chosen.push(ep);display()};
       list.append(b)
      }
      if(!list.children.length)list.textContent='No matching episodes.';
      display()
     }
     input.oninput=draw;draw()
    })
   }
   season((seasons.find(a=>num&&a.season_number===+num[1])||seasons.find(a=>a.season_number===1)||seasons[0]).season_number)
  })
 }
 form.onsubmit=e=>{
  e.preventDefault();load('search',{q:form.querySelector('input').value},r=>{
   if(!r.results.length)box.textContent='No series found. Try the original title.';
   for(const s of r.results){
    const b=document.createElement('button');b.className='tm-row';
    b.innerHTML=tmPic(s.poster_path)+'<div><b>'+esc(s.name)+'</b><small>'+esc(s.first_air_date)+'</small>'+esc((s.overview||'').slice(0,220))+'</div>';
    b.onclick=()=>choose(s.id);box.append(b)
   }
  })
 };
 form.querySelector('select').onchange=()=>show?choose(show.id):form.requestSubmit();
 if(show)choose(show.id);else form.requestSubmit()
}
