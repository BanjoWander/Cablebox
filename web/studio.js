'use strict';
$('#storage').onclick=()=>setTab('settings');
$('#jobs-table').addEventListener('click',e=>{
 const {editjob,exportpath}=e.target.dataset;
 if(exportpath)action(null,async()=>{await navigator.clipboard.writeText(exportpath);toast('Export path copied')});
 if(editjob)action(e.target,()=>studioOpen(state.jobs.find(j=>j.id===editjob)));
});
function clock(ms){
 const t=Math.floor(ms/1000);
 return [Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(n=>String(n).padStart(2,'0')).join(':')+'.'+String(ms%1000).padStart(3,'0')
}
async function studioOpen(job){
 const call=(op,extra={})=>api('/api/studio',{id:job.id,op,...extra});
 const m=await call('info'),end=Math.round(m.duration*1000),step=1000/m.fps;
 const key='cuts13:'+job.id;
 let ranges=JSON.parse(localStorage.getItem(key)||'[]'),a=0,z=end,seq=0,timer,dirty=false;
 let guesses=[],history=[],guards=[],redo=[];
 modal('Cut studio · 1.0 RC1',`<section id="studio">
 <div><b>${esc(job.title)}</b> · ${esc(job.episode)} <small>Archive stays intact · ${clock(end)}</small></div>
 <div class="workbench"><div>
 <div class="screen"><img id="shot" alt="Loading frame"><span id="cursor"></span></div>
 <div class="actions"><button id="scan">Scan for adverts</button><button id="undo">Undo cut</button><button id="redo">Redo</button><button id="reset">Reset</button><button id="clear-marks">Clear marks</button></div>
 <small id="scanstatus">Scan checks caption gaps, logo changes, widescreen inserts and transition cues. Review any previously saved edits before exporting.</small>
 <div id="cutbar"></div>
 <input aria-label="Preview position" id="seek" type="range" min="0" max="${end}" value="0" step="1">
 <div class="actions"><button data-jump="-10">−10 s</button><button data-frame="-1">−1 frame</button><button data-frame="1">+1 frame</button><button data-jump="10">+10 s</button></div>
 <div class="actions"><button id="mark-a"></button><button id="mark-z"></button><button id="keep">+ Keep</button><button id="exclude" class="danger">Cut In–Out</button></div>
 <small>Move the slider, set In and Out, then add each section to keep. Leave the list empty for the full recording.</small>
 <div id="edges"></div>
 <div id="ideas"></div><div id="cuts"></div></div>
 <div class="exportopts">
 <details class="logo-settings"><summary>Channel logo · ${esc(job.channel||'Local')}</summary>
 <p>Pause on a moving scene with the logo clearly visible for 12 seconds. Choose a corner and learn once for this channel.</p>
 <select id="corner" aria-label="Logo corner"><option value="auto">Auto · all corners</option><option value="br">Bottom right</option><option value="bl">Bottom left</option><option value="tr">Top right</option><option value="tl">Top left</option></select>
 <div class="actions"><button id="learn">Learn logo</button><button id="forget">Forget</button></div><small id="logo-result"></small></details>
 <label>File name<input id="exportname" maxlength="180" value="${esc(tmName(job)||[job.title,job.episode,job.subtitle].filter(Boolean).join(' - '))}"></label>
 <label>Output profile<select id="profile"><option value="libx264">H.264 · CPU</option><option value="h264_nvenc">H.264 · NVIDIA</option><option value="hevc_nvenc">H.265 · NVIDIA</option><option value="remux">Rebuild index · full MKV</option></select></label>
 <label>Target size<select id="budget"><option value="0">Constant quality</option><option value="350">Compact · 350 MiB</option><option value="500">Balanced · 500 MiB</option><option value="600" selected>BanjoEncodes · 600 MiB</option><option value="800">High quality · 800 MiB</option><option value="-1">Custom MiB</option></select></label>
 <input id="custom" aria-label="Custom target MiB" hidden type="number" min="1" max="50000" value="600">
 <small id="estimate"></small>
 <label>Subtitles<select id="track">${m.tracks.map(t=>`<option value="${t.index}">${esc(t.label)}</option>`).join('')}<option value="-1">No separate subtitles</option></select></label>
 <label class="bundle"><input type="checkbox" id="bundle"> Library files · NFO, cuts & available SRT</label>
 <div class="actions"><button id="backup">Save edits</button><button id="restore">Load edits</button><input id="cutfile" type="file" accept=".json" hidden></div>
 <small id="space"></small><p id="method"></p><small id="target"></small><b id="total"></b>
 <button class="btn primary" id="make">Export copy</button></div></div></section>`);
 $('#target').textContent=state.settings.exportDir||job.path.replace(/[^/\\]+$/,'Encodes');
 const filename=$('#exportname');
 const savedName=localStorage.getItem(key+':filename');
 if(savedName)filename.value=savedName;
 filename.oninput=()=>localStorage.setItem(key+':filename',filename.value);
 const seek=$('#seek'),mode=$('#profile');
 const corner=$('#corner');
 corner.value=m.corner||'auto';
 $('#logo-result').textContent=m.trained?'Saved channel pattern available.':'Automatic detection until trained.';
 for(const op of ['learn','forget'])$('#'+op).onclick=e=>action(e.target,async()=>{
  if(op==='learn'&&corner.value==='auto')return toast('Choose the logo corner first.',true);
  const r=await call(op,{corner:corner.value,time:pos()/1000});
  $('#logo-result').textContent=r.message+' Run a fresh scan.'
 });
 const pos=()=>Number(seek.value);
 function show(t){
  seek.value=Math.round(t);$('#cursor').textContent=clock(pos());
  const id=++seq;clearTimeout(timer);
  timer=setTimeout(async()=>{
   try{const r=await call('frame',{time:Math.max(0,Math.min(pos(),end-step))/1000});
    if(id===seq&&seek.isConnected){$('#shot').src='data:image/jpeg;base64,'+r.image;$('#shot').alt='Frame unavailable'}
   }catch(e){if(seek.isConnected)toast(e.message,true)}
  },110)
 }
 seek.oninput=()=>show(pos());
 $$('#studio button').forEach(b=>{b.classList.add('btn','small');if(b.dataset.jump||b.dataset.frame)b.onclick=()=>show(pos()+(Number(b.dataset.jump)*1000||Number(b.dataset.frame)*step))});
 const budget=$('#budget'),custom=$('#custom');
 if(end<180000)budget.value='0';
 const mib=()=>mode.value==='remux'?0:budget.value==='-1'?Number(custom.value):Number(budget.value);
 const snapshot=()=>JSON.stringify({ranges,guesses});
 const push=()=>{history.push(snapshot());redo=[]};
 $('#clear-marks').onclick=()=>{clearMarks();draw()};
 $('#backup').onclick=()=>{
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify({version:2,sourceId:job.id,keptSeconds:(ranges.length?ranges:[[0,end]]).map(v=>v.map(t=>t/1000))},null,2)],{type:'application/json'}));
  link.download='Cablebox-'+job.id+'.cuts.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000)
 };
 $('#restore').onclick=()=>$('#cutfile').click();
 $('#cutfile').onchange=e=>action(null,async()=>{
  const f=e.target.files[0];if(!f)return;e.target.value='';
  if(f.size>100000)throw Error('Cut list is too large.');
  const saved=JSON.parse(await f.text());
  if(saved.sourceId!==job.id||!Array.isArray(saved.keptSeconds))throw Error('Choose a cut list from this recording.');
  const loaded=saved.keptSeconds.map(v=>v.map(t=>Math.round(t*1000)));
  if(!loaded.length||loaded.length>32||loaded.some((v,i)=>v.length!==2||!(v[0]>=0&&v[1]<=end&&v[1]-v[0]>=100)||i&&v[0]<loaded[i-1][1]))throw Error('Invalid cut times.');
  push();ranges=loaded;clearMarks();draw()
 });
 let reviewSeq=0;
 async function review(x,y){
  const n=++reviewSeq,box=$('#edges');
  box.innerHTML='';
  for(const [label,t] of [['Before',x-650],['Inside',x+650],['Inside',y-650],['After',y+650]]){
   const at=Math.min(end-step,Math.max(0,t)),b=document.createElement('button');
   b.textContent=label;b.onclick=()=>show(at);box.append(b);
   try{const r=await call('frame',{time:at/1000});if(n!==reviewSeq||!box.isConnected)return;
    const img=document.createElement('img');img.src='data:image/jpeg;base64,'+r.image;img.alt=clock(Math.round(at));b.prepend(img)
   }catch{b.textContent='Unavailable'}
  }
 }
 function clearMarks(){a=0;z=end;dirty=false}
 function cut(x,y){
  if(y-x<100)return toast('Set an In and Out at least 0.1 seconds apart.',true);
  const old=ranges.length?ranges:[[0,end]];
  const next=old.flatMap(([l,r])=>[[l,Math.min(x,r)],[Math.max(y,l),r]]).filter(([l,r])=>r-l>=100);
  if(!next.length||next.length>32)return toast('Keep between 1 and 32 sections.',true);
  if(guards.some(g=>g.start<y&&g.end>x)&&!confirm('This overlaps a protected section. Check both edges. Remove it anyway?'))return;
  push();ranges=next;guesses=guesses.filter(g=>g.end<=x||g.start>=y);clearMarks();draw()
 }
 $('#exclude').onclick=()=>cut(a,z);
 $('#undo').onclick=()=>{if(history.length){redo.push(snapshot());const prior=JSON.parse(history.pop());ranges=prior.ranges;guesses=prior.guesses;clearMarks();draw()}};
 $('#redo').onclick=()=>{if(redo.length){history.push(snapshot());const next=JSON.parse(redo.pop());ranges=next.ranges;guesses=next.guesses;clearMarks();draw()}};
 $('#reset').onclick=()=>{push();ranges=[];clearMarks();draw()};
 $('#scan').onclick=async e=>{
  const btn=e.target;btn.disabled=true;const note=$('#scanstatus');note.textContent='Scanning locally… Keep this editor open.';
  try{const r=await call('scan',{corner:corner.value});if(!btn.isConnected)return;
   guesses=r.breaks;guards=guesses.filter(g=>g.protected);history=[];redo=[];
   note.textContent=[r.trained?'Saved logo':'Auto logo',r.captionSource||'Scan complete',r.captionCount? r.captionCount+' cues':'',r.logoCount?r.logoCount+' possible logo gaps':'',guards.length+' protected',guesses.length?'Amber = review only. Red = possible break. Green = kept.':'No clear breaks found.'].filter(Boolean).join(' · ');
   draw()
  }catch(err){note.textContent=err.message}finally{btn.disabled=false}
 };
 $('#ideas').onclick=e=>{
  const {idx,task}=e.target.dataset,g=guesses[idx];if(!g)return;
  if(task==='review')review(g.start,g.end);
  if(task==='cut'&&!g.protected)cut(g.start,g.end);
  if(task==='dismiss'){push();guesses.splice(+idx,1);draw()}
  if(task==='adjust'){a=g.start;z=g.end;dirty=true;show(a);draw()}
  if(task==='start'||task==='end')show(g[task])
 };
 function draw(){
  const full=mode.value==='remux';
  $('#bundle').disabled=full;$('#redo').disabled=!redo.length;
  $('#space').textContent=[m.freeBytes!=null?(m.freeBytes/1073741824).toFixed(1)+' GiB available':'',m.sourceBytes?(m.sourceBytes/1048576).toFixed(0)+' MiB source':'',mib()&&m.sourceBytes?'Target '+Math.round(100*mib()*1048576/m.sourceBytes)+'% of source':''].filter(Boolean).join(' · ');
  $('#undo').disabled=!history.length;
  $('#exclude').disabled=full;budget.disabled=full;custom.hidden=full||budget.value!=='-1';
  const ms=ranges.length?ranges.reduce((n,[x,y])=>n+y-x,0):end;
  const kb=Math.floor(mib()*8388608*.985/ms)-(m.audio?160:0);
  $('#estimate').textContent=full?'No size target for remux.':!mib()?'Quality-based size':kb<150||kb>100000?'Choose another size for this duration.':('≈ '+kb.toLocaleString()+' kb/s video · '+(mode.value==='libx264'?'CPU two-pass':'NVENC estimate')+(m.audio?' · AAC 160k':''));
  $('#track').disabled=full;$('#keep').disabled=full;
  $('#method').textContent=full?'Copies all tracks. Ignores cuts and rebuilds the index. Keyframe spacing stays unchanged.':'Two-second keyframes · first audio track to AAC if present · timed text follows cuts.';
  $('#mark-a').textContent='In '+clock(a);$('#mark-z').textContent='Out '+clock(z);
  $('#cutbar').innerHTML=ranges.map(([x,y])=>`<i style="left:${100*x/end}%;width:${100*(y-x)/end}%"></i>`).join('');
  if(!ranges.length)$('#cutbar').innerHTML='<i style="left:0;width:100%"></i>';
  $('#cutbar').innerHTML+=guesses.map(g=>`<i class="guess ${g.protected?'guard':''}" style="left:${100*g.start/end}%;width:${100*(g.end-g.start)/end}%"></i>`).join('');
  $('#ideas').innerHTML=guesses.map((g,i)=>`<section class="${g.protected?'guard':''}"><b>${g.protected?'Review only':esc(g.strength)} · ${clock(g.end-g.start)}</b><small>${esc(g.reason||'Check both edges before cutting.')}</small><div class="actions">${[['start',clock(g.start)],['end',clock(g.end)],['review','Preview'],['adjust','Adjust'],['dismiss','Dismiss'],['cut','Cut']].map(([task,label])=>`<button class="btn small ${task==='cut'?'danger':''}" data-idx="${i}" data-task="${task}" ${(full||g.protected)&&task==='cut'?'disabled':''}>${label}</button>`).join('')}</div></section>`).join('');
  $('#cuts').innerHTML=ranges.map(([x,y],i)=>`<div class="actions"><button class="btn small" data-go="${x}">${clock(x)} – ${clock(y)}</button><button class="btn small" data-remove="${i}">Remove</button></div>`).join('');
  $('#total').textContent=(full||!ranges.length?'Full · '+clock(end):'Keep · '+clock(ranges.reduce((n,[x,y])=>n+y-x,0)));
  localStorage.setItem(key,JSON.stringify(ranges));
 }
 $('#cuts').onclick=e=>{let d=e.target.dataset;if(d.remove!==undefined){push();ranges.splice(+d.remove,1);draw()}if(d.go)show(+d.go)};
 $('#mark-a').onclick=()=>{dirty=true;a=pos();draw()};$('#mark-z').onclick=()=>{dirty=true;z=pos();draw()};
 $('#keep').onclick=()=>{
  if(z-a<100||ranges.some(([x,y])=>x<z&&y>a))return toast('Choose at least 0.1 s without overlap.',true);
  push();ranges.push([a,z]);ranges.sort((x,y)=>x[0]-y[0]);dirty=false;a=z;z=end;draw()
 };
 mode.onchange=budget.onchange=custom.oninput=draw;
 $('#make').onclick=e=>action(e.target,async()=>{
  if(mode.value!=='remux'&&dirty)return toast('Apply + Keep or Cut In–Out first.',true);
  if(!custom.hidden&&!custom.value)return toast('Enter your target size.',true);
  if(mode.value!=='remux'&&ranges.length&&guards.some(g=>!ranges.some(([x,y])=>x<=g.start&&y>=g.end))&&!confirm('Your edits exclude part of a protected interval. Export with these cuts?'))return;
  if(guesses.length&&mode.value!=='remux'&&!confirm('Only your manual edits apply. Remaining suggestions do not remove footage. Continue?'))return;
  const r=await call('export',{bundle:$('#bundle').checked&&!$('#bundle').disabled,mib:mib(),name:$('#exportname').value,mode:mode.value,track:+$('#track').value,ranges:(ranges.length?ranges:[[0,end]]).map(pair=>pair.map(t=>t/1000))});
  closeModal();toast(r.message);await refresh()
 });
 draw();show(0)
}
