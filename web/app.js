'use strict';
const $=q=>document.querySelector(q), $$=q=>[...document.querySelectorAll(q)];
const favorites=new Set(JSON.parse(localStorage.getItem('cablebox-stars')||'[]'));let onlyStars=false;
const token=$('meta[name=cablebox-token]').content;
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(t,opts={hour:'2-digit',minute:'2-digit',hour12:false})=>new Date(t*1000).toLocaleString([],opts);
const dateStr=t=>{let d=new Date(t*1000);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`};
const now=()=>Math.floor(Date.now()/1000), floorHalf=t=>Math.floor(t/1800)*1800, span=10800;
const bytes=n=>!n?'—':n>=1073741824?`${(n/1073741824).toFixed(2)} GB`:n>=1048576?`${(n/1048576).toFixed(1)} MB`:`${Math.round(n/1024)} KB`;
let state=null, programmes=[], start=floorHalf(now()), selected=null, tab='guide', busy=false, stateKey='', guideSeq=0, toastTimer;
const watch=new Set(JSON.parse(localStorage.getItem('cablebox-watch')||'[]'));
function rememberShow(name){
 if(watch.has(name))watch.delete(name);else watch.add(name);
 localStorage.setItem('cablebox-watch',JSON.stringify([...watch]))
}
function repeatStatus(p,c){
 const j=jobFor(c,p)||state.jobs.find(j=>j.title===p.title&&j.status==='Completed'&&(p.episode||p.subtitle)&&j.episode===p.episode&&j.subtitle===p.subtitle);
 return j?j.status:''
}
const activeStatus=['Recording','Starting','Stopping'];
async function api(path,body,raw=false){
  const opt={}; if(body!==undefined){opt.method='POST';opt.headers={'X-Cablebox-Token':token,'Content-Type':raw?'application/octet-stream':'application/json'};opt.body=raw?body:JSON.stringify(body)}
  const r=await fetch(path,opt), d=await r.json();if(!r.ok||d.error)throw new Error(d.error??`Request failed (${r.status})`);return d;
}
function toast(msg,error=false){const el=$('#toast');($('#modal').open?$('#modal'):document.body).append(el);el.textContent=msg;el.classList.toggle('error',error);el.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.classList.remove('show'),4600)}
async function action(btn,fn){if(btn)btn.disabled=true;try{return await fn()}catch(e){toast(e.message,true)}finally{if(btn)btn.disabled=false}}
function nameInitial(s){return String(s).split(/\s+/).slice(0,2).map(x=>x[0]??'').join('').toUpperCase()}
function jobFor(c,p){return state?.jobs.find(j=>j.channelId===c.id&&j.programmeId===p.id&&!['Cancelled','Failed','Missed','Interrupted','Partial'].includes(j.status))}
function pill(text,cls=''){return `<span class="pill ${cls}">${esc(text)}</span>`}
function statusPill(s){return pill(s,s==='Completed'?'good':activeStatus.includes(s)?'live':s==='Scheduled'?'warn':['Failed','Missed','Interrupted','Cancelled','Partial'].includes(s)?'bad':'')}
function lookup(cid){return state?.channels.find(c=>c.id===cid)}
function guideLabel(c){return state.guideChannels.find(g=>g.id===c.guideId)?.name??(c.demo?'Sample guide':'No guide mapped')}
function probeLabel(p){if(!p)return 'Not inspected';let f=p.fieldOrder;return `${p.width||'?'}×${p.height||'?'} ${f==='progressive'?'p':['tt','bb','tb','bt'].includes(f)?'i':''} · ${p.codec??'?'}`}
function setTab(next){tab=next;$$('.nav').forEach(n=>n.classList.toggle('active',n.dataset.tab===tab));$$('.view').forEach(v=>v.classList.toggle('active',v.id===`${tab}-view`));$('#crumb').textContent={guide:'TV guide',channels:'Channels',recordings:'Recordings',settings:'Settings'}[tab];if(tab==='channels')renderChannels();if(tab==='recordings')renderJobs();if(tab==='settings')renderSettings();if(tab==='guide')renderGuide()}
async function refresh(force=false){
  try{
    state=await api('/api/state');$('#setup').textContent=state.ffmpegAvailable&&state.ffprobeAvailable?'Setup & help':'Setup · tools missing';$('#guide-age').textContent=state.guideUpdated?'Updated '+new Date(state.guideUpdated*1000).toLocaleString():'';$('#connection-light').className='statuslight ok';$('#connection-text').textContent='Engine online';
    const banner=$('#demo-banner');banner.classList.toggle('hidden',!state.demo&&!!state.guideUpdated);
    if(state.demo){banner.querySelector('strong').textContent='Explore the demo guide';banner.querySelector('#banner-message').textContent='Sample titles are fictional. Add your own authorized M3U playlist and XMLTV guide to schedule real recordings.';$('#demo-import').textContent='Add a source →';$('#demo-import').onclick=()=>openImport()}
    else if(!state.guideUpdated){banner.querySelector('strong').textContent=state.epgSuggestion?'Programme guide URL detected':'Your channels are ready';banner.querySelector('#banner-message').textContent=state.epgSuggestion?'Import the XMLTV guide advertised in your playlist to populate the schedule.':'Import an XMLTV guide to see episode schedules and automatically match channels.';$('#demo-import').textContent='Import TV guide →';$('#demo-import').onclick=()=>openImport('epg')}
    $('#channel-count').textContent=state.channels.length;$('#job-count').textContent=state.jobs.filter(j=>activeStatus.includes(j.status)||j.status==='Scheduled').length;
    $('#stat-channels').textContent=state.channels.length;$('#stat-matched').textContent=state.channels.filter(c=>c.guideId).length;$('#stat-recording').textContent=state.jobs.filter(j=>activeStatus.includes(j.status)).length;
    const key=JSON.stringify([state.channels.map(c=>[c.id,c.name,c.guideId,c.group,c.match]),state.guideUpdated,state.demo]);
    if(force||key!==stateKey){stateKey=key;fillGroups();await loadGuide();if(tab==='channels')renderChannels()}
    else if(tab==='guide')updateJobIndicators();
    if(tab==='recordings')renderJobs();
    if(tab==='channels'&&force)renderChannels();
    if(tab==='settings')renderToolStatus();
  }catch(e){$('#connection-light').className='statuslight bad';$('#connection-text').textContent='Engine offline';if(!state)toast('Unable to connect to the local recorder.',true)}
}
function fillGroups(){const el=$('#group-filter'),v=el.value;const groups=[...new Set(state.channels.map(c=>c.group))].sort();el.innerHTML='<option value="">All groups</option>'+groups.map(g=>`<option value="${esc(g)}">${esc(g)}</option>`).join('');el.value=groups.includes(v)?v:''}
async function loadGuide(){const seq=++guideSeq;try{const d=await api(`/api/guide?start=${start}&end=${start+span}`);if(seq!==guideSeq)return;programmes=d.programmes;renderGuide();if(selected){const c=lookup(selected.cid),p=programmes.find(p=>p.id===selected.pid);if(!c||!p){selected=null;renderDetail()}else renderDetail()}}catch(e){toast(e.message,true)}}
function renderGuide(){if(!state)return;$('#date-picker').value=dateStr(start);$('#window-label').textContent=`${fmt(start)} – ${fmt(start+span)}`;
  let ticks='';for(let i=0;i<6;i++)ticks+=`<div class="tick" style="left:${i*100/6}%">${esc(fmt(start+i*1800))}</div>`;
  const query=$('#guide-search').value.trim().toLowerCase(),group=$('#group-filter').value;
  const visible=state.channels.filter(c=>!onlyStars||favorites.has(c.id)).filter(c=>!group||c.group===group).filter(c=>!query||c.name.toLowerCase().includes(query)||programmes.some(p=>p.channel===c.guideId&&`${p.title} ${p.subtitle} ${p.episode}`.toLowerCase().includes(query)));
  const nowpos=(now()-start)/span*100;
  let rows='';for(const [i,c] of visible.entries()){
    let ps=programmes.filter(p=>p.channel===c.guideId);if(query&&!c.name.toLowerCase().includes(query))ps=ps.filter(p=>`${p.title} ${p.subtitle} ${p.episode}`.toLowerCase().includes(query));
    let cells='';for(const p of ps){const l=Math.max(0,(p.start-start)/span*100), r=Math.min(100,(p.end-start)/span*100);if(r<=l)continue;
      const live=p.start<=now()&&p.end>now(),sel=selected?.cid===c.id&&selected?.pid===p.id,j=jobFor(c,p);
      cells+=`<button class="program${live?' live':''}${sel?' selected':''}${j&&['Scheduled',...activeStatus].includes(j.status)?' scheduled':''}" style="left:calc(${l}% + 2px);width:calc(${r-l}% - 4px)" data-cid="${esc(c.id)}" data-pid="${esc(p.id)}" title="${esc(p.title)} (${esc(fmt(p.start))}–${esc(fmt(p.end))})"><b>${esc(p.title)}</b><small>${esc(p.episode||p.subtitle||p.category||'Programme')}</small><div class="program-time">${esc(fmt(p.start))}–${esc(fmt(p.end))}</div></button>`;
    }
    if(!cells)cells=`<div class="empty-track">${!c.guideId?'No XMLTV match — click channel to map':'No schedule data in this window'}</div>`;
    rows+=`<div class="channel-row"><div class="channel-label" role="button" tabindex="0" data-channel="${esc(c.id)}" title="Channel settings"><span class="channel-symbol c${i%4}">${esc(nameInitial(c.name))}</span><div><strong>${esc(c.name)}</strong><small>${esc(c.demo?'Demo channel':c.match)}</small></div></div><div class="track">${cells}${nowpos>=0&&nowpos<=100?`<i class="live-line" style="left:${nowpos}%"></i>`:''}</div></div>`;
  }
  $('#guide-grid').innerHTML=`<div class="guide-header"><div class="channel-head">CHANNEL</div><div class="tickline">${ticks}</div></div>${rows||'<div class="no-data">No channels match your search.</div>'}`;
  $('#guide-footer-text').textContent=`${visible.length} channels · ${state.demo?'Sample data':'XMLTV'}`;
}
function updateJobIndicators(){if(!state)return;$$('.program').forEach(el=>{const c=lookup(el.dataset.cid),p=programmes.find(p=>p.id===el.dataset.pid);if(c&&p){const j=jobFor(c,p);el.classList.toggle('scheduled',!!j&&['Scheduled',...activeStatus].includes(j.status));el.classList.toggle('live',p.start<=now()&&p.end>now())}});const pos=(now()-start)/span*100;$$('.live-line').forEach(el=>{el.style.left=`${pos}%`;el.classList.toggle('hidden',pos<0||pos>100)})}
function recordFields(){return `<label>Capture mode<select name="mode"><option value="copy">Original stream (no re-encode)</option><option value="nvenc">H.264 NVIDIA NVENC</option></select></label><label>Output container<select name="container"><option value="mkv">Matroska (.mkv)</option><option value="ts">MPEG transport stream (.ts)</option></select></label><label class="check"><input type="checkbox" name="keepSubs" checked> Preserve embedded subtitles and WebVTT</label><label>Broadcast captions<select name="cc"><option value="Auto">Auto · CC1 first</option><option value="Off">Off</option>${['CC1','CC2','CC3','CC4','708-1','708-2','708-3','708-4','708-5','708-6'].map(x=>'<option>'+x+'</option>').join('')}</select></label><p class="hint">Original stream mode saves English SRT and adds it to MKV when timing checks pass. ${state.ccAvailable?'CCExtractor available.':'FFmpeg fallback detects field 1. Install CCExtractor for precise service selection.'}</p>`}
function recordValues(form){return {cc:form.elements.mode?.value==="nvenc"?"Off":form.elements.cc?.value??"Off",mode:form.elements.mode?.value??'copy',container:form.elements.container?.value??'mkv',keepSubs:form.elements.keepSubs?.checked??true}}
function renderDetail(){const el=$('#detail');if(!selected||!state){el.innerHTML='<div class="empty-detail"><div class="round-icon">▦</div><h3>Select a programme</h3><p>See episode details, subtitle information and recording options here.</p></div>';return}
  const c=lookup(selected.cid),p=programmes.find(p=>p.id===selected.pid);if(!c||!p){selected=null;renderDetail();return}
  const ended=p.end<=now(),live=p.start<=now()&&!ended,j=jobFor(c,p),demo=c.demo;
  el.innerHTML=`<div class="detail-top">${pill(c.name)}${demo?pill('Demo','warn'):ended?pill('Ended'):live?pill('On now','live'):pill('Upcoming','good')}</div><h2>${esc(p.title)}</h2><div class="sub-title">${esc([p.episode,p.subtitle].filter(Boolean).join(' · ')||p.category||'Programme')}</div><button id="follow" class="btn small">${watch.has(p.title)?'♥ Following · remove':'♡ Follow show'}</button>${tmCard(p)}<div class="detail-info"><div><small>Broadcast</small><b>${esc(fmt(p.start))}–${esc(fmt(p.end))}</b></div><div><small>Duration</small><b>${Math.round((p.end-p.start)/60)} min</b></div><div><small>Guide subtitles</small><b>${p.subtitles?'Listed in guide':'Not listed'}</b></div><div><small>Picture format</small><b>${c.probe?esc(probeLabel(c.probe)):'Not inspected'}</b></div></div><p class="description">${esc(p.desc||'No programme description provided.')}</p><form class="detail-form" id="episode-form">${demo?'<p class="hint">Generate a short synthetic sample with a subtitle track. This does not capture an actual channel.</p>':recordFields()}<button type="submit" class="btn primary" ${!demo&&(ended||j)?'disabled':''}>${demo?'Generate 10s demo clip':j?esc(j.status):ended?'Broadcast ended':live?'● Record from now':'＋ Schedule recording'}</button><p class="hint">${demo?'FFmpeg and FFprobe are required for the sample.':ended?'A live feed cannot retrieve past programmes.':live?'Only the remaining broadcast can be captured.':'Recording starts at airtime (including your configured padding). Keep the app running.'}${!demo?' Compatible embedded tracks and separate HLS WebVTT captions are requested. Choose MKV for selectable text subtitles.':''}</p></form>`;
  $('#follow').onclick=e=>{rememberShow(p.title);e.target.textContent=watch.has(p.title)?'♥ Following · remove':'♡ Follow show'};
  $('#episode-form').onsubmit=e=>{e.preventDefault();action(e.submitter,async()=>{const r=await api('/api/record',demo?{demo:true,keepSubs:true}:{channelId:c.id,programmeId:p.id,...recordValues(e.target)});toast(r.message);await refresh();renderDetail();setTab('recordings')})};
}
function renderChannels(){if(!state)return;$('#channel-table-note').textContent=state.demo?'Demo channels — add a source to replace them':`${state.channels.length} channels · ${state.channels.filter(c=>c.guideId).length} matched`;
  $('#channel-table').innerHTML=state.channels.map(c=>`<tr><td><button class="btn small" data-act="star" data-id="${esc(c.id)}">${favorites.has(c.id)?"★":"☆"} Favorite</button><strong>${esc(c.name)}</strong><small>${esc(c.source)}</small></td><td>${esc(c.group)}</td><td>${pill(c.match,c.guideId?'good':'warn')}<small>${esc(guideLabel(c))}</small></td><td>${esc(probeLabel(c.probe))}${c.probe?`<small>${c.probe.audio.length} audio · ${c.probe.subtitles.length} subtitle tracks</small>`:''}</td><td><div class="actions">${c.demo?'<span class="muted">Sample</span>':`<button class="btn small" data-act="edit" data-id="${esc(c.id)}">Edit / map</button><button class="btn small" data-act="probe" data-id="${esc(c.id)}">Inspect</button><button class="btn small" data-act="manual" data-id="${esc(c.id)}">Record</button>`}</div></td></tr>`).join('');
}
function renderJobs(){if(!state)return;let jobs=state.jobs;
  const counts=[['Scheduled',jobs.filter(j=>j.status==='Scheduled').length],['Recording',jobs.filter(j=>activeStatus.includes(j.status)).length],['Completed',jobs.filter(j=>j.status==='Completed').length],['Other',jobs.filter(j=>!['Scheduled',...activeStatus,'Completed'].includes(j.status)).length]];
  $('#jobs-summary').innerHTML=counts.map(([t,v])=>`<div class="stat"><span>${t}</span><b>${v}</b></div>`).join('');
  const filter=$('#library-state').value,words=$('#library-query').value.toLowerCase().split(/\s+/);
  jobs=jobs.filter(j=>(!filter||(filter==='Exported'?j.exportPath:filter==='Needs attention'?['Partial','Failed','Missed','Interrupted'].includes(j.status)||j.exportStatus==='Failed':j.status===filter))&&words.every(w=>[j.title,j.channel,j.subtitle,j.episode,tmName(j)].join(' ').toLowerCase().includes(w)));
  $('#library-total').textContent=jobs.length+' shown · '+bytes(jobs.reduce((t,j)=>t+(j.bytes||0),0))+' in captures';
  $('#jobs-table').innerHTML=jobs.length?jobs.map(j=>{const progress=Math.min(100,Math.max(0,(j.seconds||0)/Math.max(1,j.scheduledEnd-j.scheduledStart)*100));const subs=j.actualProbe?.subtitles;
    return `<tr><td><strong>${esc(j.title)}</strong>${tmCard(j,true)}<small>${esc([j.channel,j.episode,j.subtitle].filter(Boolean).join(' · '))}</small><small title="${esc(j.message)}">${esc(j.message)}</small></td><td>${esc(fmt(j.scheduledStart,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}))}<small>${j.demo?'Synthetic sample':esc(j.mode==='copy'?'Original copy':'H.264 NVENC')}</small></td><td>${statusPill(j.status)}${j.exportStatus==='Exporting'?`<small>${Number(j.exportProgress)||0}% exported</small><progress max="100" value="${Number(j.exportProgress)||0}"></progress><button class="btn small danger" data-cancelcopy="${esc(j.id)}">Stop export</button>`:''}${j.exportStatus?'<small>'+esc(j.exportStatus)+' · '+esc(j.exportMessage)+'</small>':''}${j.exportPath?'<button class="btn small" data-exportpath="'+esc(j.exportPath)+'">Copy export path</button>':''}</td><td>${esc(bytes(j.bytes))}${activeStatus.includes(j.status)?`<div class="progress"><i style="width:${progress}%"></i></div><small>${Math.round(j.seconds||0)}s recorded</small>`:''}</td><td>${subs?`${subs.length} track${subs.length===1?'':'s'}${subs.length?`<small>${esc(subs.map(s=>`${s.language} (${s.codec})`).join(', '))}</small>`:''}`:j.keepSubs?'Requested':'Disabled'}</td><td><div class="actions">${['Scheduled',...activeStatus].includes(j.status)?`<button class="btn small danger" data-stop="${esc(j.id)}">${j.status==='Scheduled'?'Cancel':'Stop'}</button>`:''}${j.path&&j.bytes>0&&!activeStatus.includes(j.status)&&j.status!=='Finalizing'?`${j.status==='Completed'?'<button class="btn small primary" data-editjob="'+esc(j.id)+'">Trim & export</button>':''}<a class="btn small" href="/api/file?id=${encodeURIComponent(j.id)}">Save file</a><button class="btn small" data-copy="${esc(j.id)}">Copy path</button><button class="btn small" data-info="${esc(j.id)}">Details</button>${j.exportHistory?.length?'<button class="btn small" data-versions="'+esc(j.id)+'">Exports ('+j.exportHistory.length+')</button>':''}`:''}</div></td></tr>`}).join(''):'<tr><td colspan="6"><div class="no-data">No recordings match. Check filters or choose a show in the guide.</div></td></tr>';
}
function renderToolStatus(){if(state)$('#tool-status').innerHTML=pill(state.ccAvailable?'CCExtractor found':'FFmpeg CC fallback',state.ccAvailable?'good':'warn')+' '+pill(state.ffmpegAvailable?'FFmpeg found':'FFmpeg not found',state.ffmpegAvailable?'good':'bad')+' '+pill(state.ffprobeAvailable?'FFprobe found':'FFprobe not found',state.ffprobeAvailable?'good':'bad')}
function renderSettings(){tmStatus();if(!state)return;const form=$('#settings-form');Object.entries(state.settings).forEach(([k,v])=>{if(form.elements[k])form.elements[k].value=v});renderToolStatus()}
function modal(title,html){$('#modal-title').textContent=title;$('#modal-content').innerHTML=html;if(!$('#modal').open)$('#modal').showModal()}
$('#modal').addEventListener('close',()=>document.body.append($('#toast')));
function closeModal(){if($('#modal').open)$('#modal').close()}
function openImport(kind='playlist'){
  const tabs=`<div class="import-tabs">${[['playlist','Channel playlist'],['epg','XMLTV guide'],['single','Single channel']].map(([key,title])=>`<button class="btn ${kind===key?'active':''}" data-import-tab="${key}">${title}</button>`).join('')}</div>`;
  const note='<div class="modal-warning">Use a source you have permission to access and record. Cablebox does not include IPTV providers or bypass restricted streams.</div>';
  if(kind==='single')modal('Add source',tabs+note+`<form class="modal-form" id="single-form"><label>Channel name<input name="name" placeholder="My TV channel" required></label><label>Stream URL<input name="url" type="text" inputmode="url" placeholder="https://…/index.m3u8" required></label><div class="two-col"><label>XMLTV / TVG ID (optional)<input name="tvg" placeholder="channel.id"></label><label>Group<input name="group" placeholder="Cartoons"></label></div><button class="btn primary" type="submit">Add channel</button></form>`);
  else modal('Add source',tabs+note+`<form class="modal-form" id="import-form"><label>${kind==='playlist'?'M3U playlist':'XMLTV guide'} URL<input name="url" type="url" placeholder="https://…"></label><div class="or-separator">or choose a file</div><label>Local file<input name="file" type="file" accept="${kind==='playlist'?'.m3u,.m3u8,.txt,.xlsx':'.xml,.gz,.xmltv'}"></label><small>${kind==='playlist'?'Channel names, groups and TVG IDs are read from M3U playlists. Cablebox inventory XLSX files are also supported. For one HLS stream, use Single channel.':'XMLTV channel IDs are matched automatically. Import an updated guide whenever its schedule changes.'}</small><button class="btn primary" type="submit">Import ${kind==='playlist'?'playlist':'guide'}</button></form>`);
  $$('[data-import-tab]').forEach(x=>x.onclick=()=>openImport(x.dataset.importTab));
  if(kind==='epg'){
    const form=$('#import-form');
    form.insertAdjacentHTML('afterbegin','<label>Only load these XMLTV IDs or names<input name="filter" placeholder="Leave blank for the whole guide"></label><button type="button" class="btn small" id="nick-only">Use my channel IDs</button><small>Separate multiple IDs with commas. Importing replaces the current guide.</small>');
    form.elements.filter.value=state?.guideFilter||'';
    $('#nick-only').onclick=()=>{const ids=[...new Set(state.channels.map(c=>c.tvg||c.guideId).filter(Boolean))];if(!ids.length||state.demo)return toast("No channel IDs yet. Enter names or IDs manually.",true);form.elements.filter.value=ids.join(", ")};
  }
  if(kind==='epg'&&state?.epgSuggestion)$('#import-form input[name=url]').value=state.epgSuggestion;
  if(kind==='single')$('#single-form').onsubmit=e=>{e.preventDefault();action(e.submitter,async()=>{const r=await api('/api/channel/add',Object.fromEntries(new FormData(e.target)));toast(r.message);closeModal();await refresh(true)})};
  else $('#import-form').onsubmit=e=>{e.preventDefault();action(e.submitter,async()=>{const f=e.target.elements.file.files[0],url=e.target.elements.url.value.trim();if(!f&&!url)throw new Error('Choose a file or enter a URL.');const filter=e.target.elements.filter?.value||'';const btn=e.submitter;const label=btn.textContent;btn.textContent='Importing…';try{const r=f?await api(`/api/${kind}/file?filter=${encodeURIComponent(filter)}`,f,true):await api(`/api/${kind}/url`,{url,filter});closeModal();toast(r.message)}finally{btn.textContent=label}await refresh(true)})};
}
function channelEdit(c){if(c.demo){openImport();return}const options=state.guideChannels.map(g=>`<option value="${esc(g.id)}">${esc(g.name)} (${esc(g.id)})</option>`).join('');
  modal('Edit channel',`<form class="modal-form" id="edit-form"><label>Channel name<input name="name" value="${esc(c.name)}" required></label><label>XMLTV mapping<select name="mapping"><option value="__auto__">Auto-match TVG ID or name</option><option value="">Do not map</option>${options}</select></label><small>Detected: ${esc(guideLabel(c))} · ${esc(c.match)}. Import an XMLTV guide first if no choices appear.</small><button class="btn primary" type="submit">Save channel</button><button type="button" class="btn danger" id="remove-channel" style="width:100%;margin-top:10px">Remove channel</button></form>`);
  const f=$('#edit-form');f.elements.mapping.value=c.mapping===null||c.mapping===undefined?'__auto__':c.mapping;f.onsubmit=e=>{e.preventDefault();action(e.submitter,async()=>{let m=f.elements.mapping.value;const r=await api('/api/channel/update',{id:c.id,name:f.elements.name.value,mapping:m==='__auto__'?null:m});toast(r.message);closeModal();await refresh(true)})};$('#remove-channel').onclick=e=>action(e.target,async()=>{if(!confirm(`Remove ${c.name}? Existing scheduled jobs will remain.`))return;const r=await api('/api/channel/remove',{id:c.id});closeModal();toast(r.message);await refresh(true)})
}
function manual(c){modal('Manual recording',`<form class="modal-form" id="manual-form"><div class="modal-warning">Record ${esc(c.name)} from now. The recording ends automatically when the chosen duration expires.</div><label>Title<input name="title" value="${esc(c.name+' recording')}" required></label><label>Duration (minutes)<input type="number" name="minutes" min="1" max="360" value="30" required></label>${recordFields()}<button type="submit" class="btn primary">● Start recording</button></form>`);$('#manual-form').onsubmit=e=>{e.preventDefault();action(e.submitter,async()=>{const f=e.target;const r=await api('/api/record',{channelId:c.id,title:f.elements.title.value,minutes:Number(f.elements.minutes.value),...recordValues(f)});toast(r.message);closeModal();await refresh();setTab('recordings')})}}
$('#nav').addEventListener('click',e=>{const b=e.target.closest('[data-tab]');if(b)setTab(b.dataset.tab)});
$('#open-import').onclick=()=>openImport();$('#demo-import').onclick=()=>openImport();$('#channels-import').onclick=()=>openImport();$('#modal-close').onclick=closeModal;
// Explicit close only. Dragging a selection outside a field can end on the backdrop.
$('#setup').onclick=()=>{
 if(!state)return toast('Waiting for the local server',true);
 const ready=state.ffmpegAvailable&&state.ffprobeAvailable;
 const steps=[
 [false,'Recording storage','Check write access and available space before scheduling.','Check folder',null],
 [ready,'Recording tools',ready?'FFmpeg and FFprobe found. Try a short recording.':'Install FFmpeg and FFprobe. Set their full paths in Settings or put them in the tools folder and restart.','Settings',()=>setTab('settings')],
 [state.jobs.some(j=>j.demo&&j.status==='Completed'),'Test without a provider','Create ten seconds of colour bars with a test tone and subtitles.','Demo clip',()=>{setTab('recordings');$('#demo-record').click()}],
 [!state.demo,'Channels','Import a trusted M3U playlist or add one authorized channel. No channels are bundled.','Add source',()=>openImport()],
 [!state.demo&&state.channels.some(c=>c.guideId),'Programme guide','Optional. Import XMLTV, then click unmatched channels to link them.','Import guide',()=>openImport('epg')],
 [false,'Record and edit','Keep the computer awake and the server running. Select a show to schedule it. Open Trim & export on a finished recording to save a separate copy.','Recordings',()=>setTab('recordings')]];
 modal('Welcome to Cablebox', '<div class="onboard">'+steps.map(([ok,title,body,label],i)=>'<section><div><strong>'+(ok?'✓ ':i+1+'. ')+title+'</strong><p>'+body+'</p></div><button class="btn small" id="step'+i+'" '+(i===2&&!ready?'disabled':'')+'>'+label+'</button></section>').join('')+'<p>Local workspace · '+esc(Intl.DateTimeFormat().resolvedOptions().timeZone)+'<br>Keep the data folder private. It can contain provider credentials.</p></div>');
 steps.forEach((row,i)=>$('#step'+i).onclick=()=>{closeModal();row[4]()});
 const check=$('#step0');
 check.onclick=()=>action(check,async()=>{
  const result=await api('/api/readiness',{});
  const section=check.closest('section');
  section.querySelector('p').textContent=result.message;
  section.querySelector('strong').textContent=(result.ok?'✓ ':'⚠ ')+'Recording storage';
 })
};
$('#guide-grid').addEventListener('click',e=>{const p=e.target.closest('.program');if(p){selected={cid:p.dataset.cid,pid:p.dataset.pid};renderGuide();renderDetail();return}const c=e.target.closest('[data-channel]');if(c)channelEdit(lookup(c.dataset.channel))});
$('#guide-grid').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){const c=e.target.closest('[data-channel]');if(c){e.preventDefault();channelEdit(lookup(c.dataset.channel))}}});
$('#prev-window').onclick=()=>{start-=span;loadGuide()};$('#next-window').onclick=()=>{start+=span;loadGuide()};$('#now-btn').onclick=()=>{start=floorHalf(now());loadGuide()};$('#date-picker').onchange=e=>{if(!e.target.value)return;const d=new Date(start*1000);const [y,m,day]=e.target.value.split('-').map(Number);d.setFullYear(y,m-1,day);start=floorHalf(d.getTime()/1000);loadGuide()};$('#guide-search').oninput=renderGuide;$('#group-filter').onchange=renderGuide;
$('#channel-table').onclick=e=>{const b=e.target.closest('[data-act]');if(!b)return;const c=lookup(b.dataset.id);if(b.dataset.act==='star'){favorites.has(c.id)?favorites.delete(c.id):favorites.add(c.id);localStorage.setItem('cablebox-stars',JSON.stringify([...favorites]));renderChannels();renderGuide();return}if(b.dataset.act==='edit')channelEdit(c);if(b.dataset.act==='manual')manual(c);if(b.dataset.act==='probe')action(b,async()=>{b.textContent='Inspecting…';try{const r=await api('/api/channel/probe',{id:c.id});toast(r.message);await refresh(true);showInfo(r.probe)}finally{b.textContent='Inspect'}})};
$('#jobs-table').onclick=e=>{if(e.target.dataset.info){const j=state.jobs.find(x=>x.id===e.target.dataset.info);showInfo(j.actualProbe,j.message);return}const b=e.target.closest('[data-stop],[data-copy]');if(!b)return;action(b,async()=>{if(b.dataset.stop){const r=await api('/api/stop',{id:b.dataset.stop});toast(r.message);await refresh()}else{const j=state.jobs.find(j=>j.id===b.dataset.copy);if(navigator.clipboard)await navigator.clipboard.writeText(j.path);else prompt('Recording path',j.path);toast('Recording path copied.')}})};
$('#demo-record').onclick=e=>action(e.target,async()=>{const r=await api('/api/record',{demo:true,keepSubs:true});toast(r.message);await refresh()});
$('#settings-form').onsubmit=e=>{e.preventDefault();action(e.submitter,async()=>{const r=await api('/api/settings',Object.fromEntries(new FormData(e.target)));toast(r.message);await refresh();renderSettings()})};
setInterval(()=>{$('#clock').textContent=fmt(now());if(!busy){busy=true;refresh().finally(()=>busy=false)}},2500);
$('#clock').textContent=fmt(now());refresh(true);
function showInfo(p,note=''){
 const tracks=items=>items?.map(x=>esc(x.language)+' / '+esc(x.codec)).join(', ')||'None detected';
 const rates=(p?.fps||'').split('/').map(Number);
 const fields=p?[['Video',probeLabel(p)],['Scan order',p.fieldOrder],['Broadcast captions',p.ccScan||'See recording details'],['Frame rate',rates[1]?(rates[0]/rates[1]).toFixed(3)+' fps':'Unknown'],['Overall bitrate',Number(p.bitrate)?(p.bitrate/1e6).toFixed(2)+' Mbps':'Unknown']]:[];
 modal('Media details','<div class="detail-info">'+fields.map(([l,v])=>'<div><small>'+esc(l)+'</small><b>'+esc(v)+'</b></div>').join('')+'</div><p>Audio · '+tracks(p?.audio)+'</p><p>Subtitles · '+tracks(p?.subtitles)+'</p><p class="muted">'+esc(note||'Separate HLS captions may only appear after recording.')+'</p>')
}
$('#stars').onclick=()=>{onlyStars=!onlyStars;$('#stars').classList.toggle('picked',onlyStars);renderGuide();if(onlyStars&&!favorites.size)toast('Add favorites in Channels first.')};
$('#refresh-guide').onclick=e=>{if(!state?.epgSuggestion)return openImport('epg');action(e.target,async()=>{const r=await api('/api/epg/url',{url:state.epgSuggestion,filter:state.guideFilter||''});toast(r.message);await refresh(true)})};
$('#library-query').oninput=renderJobs;
$('#library-state').onchange=renderJobs;
$('#jobs-table').addEventListener('click',e=>{
 if(e.target.dataset.cancelcopy){
  const id=e.target.dataset.cancelcopy;
  if(confirm('Stop this export? The archive and earlier exports stay intact.'))action(e.target,async()=>toast((await api('/api/studio',{id,op:'cancel'})).message));
  return
 }
 const id=e.target.dataset.versions;if(!id)return;
 const list=state.jobs.find(j=>j.id===id).exportHistory.slice().reverse();
 modal('Export history',list.map((v,i)=>`<div class="versionitem"><b>${esc(v.mode)} · ${bytes(v.size)} · ${v.extras} sidecars</b><p>${esc(v.path)}</p><button class="btn small" data-version="${i}">Copy path</button></div>`).join(''));
 $$('[data-version]').forEach(b=>b.onclick=()=>action(b,async()=>{await navigator.clipboard.writeText(list[+b.dataset.version].path);toast('Path copied')}));
});
$('#watchlist').onclick=()=>finder(false,true);
function finder(live=false,following=false){
 if(!state)return;
 modal(following?'My shows':live?'On now':'Search shows & episodes','<form class="searchrow" id="find-form"><input type="search" placeholder="Show, channel, description or S01E02"><button class="btn primary">Search</button></form><div id="matches" class="muted">Search across the imported guide. Choose an airing to see recording options.</div>');
 const f=$('#find-form');
 if(following){
  const chips=document.createElement('div');chips.className='actions watchchips';f.after(chips);
  for(const name of watch){
   const b=document.createElement('button');b.textContent=name+' ×';b.className='btn small';
   b.onclick=()=>{rememberShow(name);b.remove();f.requestSubmit();if(selected)renderDetail()};chips.append(b)
  }
 }
 f.querySelector('input').focus();
 f.onsubmit=e=>{e.preventDefault();action(e.submitter,async()=>{
 if(following&&!watch.size){$('#matches').textContent='Select a programme in the TV guide and click Follow show. Upcoming airings will appear here.';return}
 const followed=following?[...watch].map(n=>'show='+encodeURIComponent(n)+'&').join(''):'';
 const data=await api('/api/find?'+followed+(live?'live=1&':'')+'q='+encodeURIComponent(f.querySelector('input').value));
 const hits=data.programmes.flatMap(p=>state.channels.filter(c=>c.guideId===p.channel).map(c=>({p,c}))).sort((a,b)=>a.p.start-b.p.start);
 const list=$('#matches');list.textContent=hits.length?'Showing '+hits.length+' matched airings':'No matching airings. Check your guide mapping.';
 for(const {p,c} of hits){const b=document.createElement('button');b.className='result';b.innerHTML='<b>'+esc([repeatStatus(p,c),p.title,p.episode,p.subtitle].filter(Boolean).join(' · '))+'</b><small>'+esc(c.name)+' · '+esc(new Date(p.start*1000).toLocaleString())+' – '+esc(fmt(p.end))+(p.subtitles?' · CC listed':'')+'</small><small>'+esc([p.category,p.desc].filter(Boolean).join(' · ').slice(0,250))+'</small>';
 b.onclick=async()=>{closeModal();onlyStars=false;$('#stars').classList.remove('picked');$('#guide-search').value='';$('#group-filter').value='';start=floorHalf(p.start);selected={cid:c.id,pid:p.id};setTab('guide');await loadGuide();$('#detail').scrollIntoView({block:'nearest'})};list.append(b)}
 })}
 if(live||following)f.requestSubmit()
}
$('#finder').onclick=()=>finder();
$('#on-now').onclick=()=>finder(true);
document.addEventListener('keydown',e=>{if(!e.ctrlKey&&!e.metaKey&&!e.altKey&&!$('#modal').open&&!e.target.matches('input,select,textarea')&&e.key.toLowerCase()==='f'){e.preventDefault();finder()}});

document.addEventListener('change',e=>{
 if(e.target.name!=='mode')return;
 const cc=e.target.form?.elements.cc;if(!cc)return;
 cc.disabled=e.target.value==='nvenc';
 if(cc.disabled){cc.dataset.previous=cc.value;cc.value='Off';toast('Broadcast CC extraction needs Original stream mode.')}
 else cc.value=cc.dataset.previous||'Auto';
});
