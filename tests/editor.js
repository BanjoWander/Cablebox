// Run with node tests/editor.js from the release folder.
const assert=require('node:assert/strict'),fs=require('fs'),vm=require('vm');
const els={},$=id=>els[id]??={value:'0',isConnected:true,addEventListener(){}};
let output;
const saved=new Map();const mock={$, $$:()=>[],modal(){ $('#budget').value='600';$('#profile').value='libx264'},localStorage:{getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v)},state:{settings:{}},api:async(_,x)=>{
 if(x.op==='info')return {duration:1500,fps:60,audio:true,tracks:[]};
 if(x.op==='scan')return {breaks:[{start:500000,end:680000,strength:'Possible'}]};
 if(x.op==='export'){output=x;return {message:'ok'}}
},esc:String,tmName:()=>'',setTimeout(){},clearTimeout(){},toast(){},action:(_,fn)=>fn(),refresh(){},closeModal(){}};
vm.runInNewContext(fs.readFileSync('web/studio.js','utf8'),mock);
(async()=>{
 await mock.studioOpen({title:'Example',id:'1',path:'x.mkv'});
 $('#exportname').value='Custom.mkv';$('#exportname').oninput();$('#exportname').value='';
 await mock.studioOpen({title:'Example',id:'1',path:'x.mkv'});
 assert.equal($('#exportname').value,'Custom.mkv');
 await $('#scan').onclick({target:$('#scan')});
 const cut=()=>$('#ideas').onclick({target:{dataset:{idx:'0',task:'cut'}}});
 cut();assert.match($('#total').textContent,/00:22:00/);
 $('#undo').onclick();assert.match($('#total').textContent,/00:25:00/);
 cut();await $('#make').onclick({target:$('#make')});
 assert.equal(output.mib,600);assert.equal(JSON.stringify(output.ranges),'[[0,500],[680,1500]]');
 mock.api=async()=>({breaks:[{start:90000,end:120000,protected:true,reason:'Theme'}]});
 await $('#scan').onclick({target:$('#scan')});
 assert.match($('#ideas').innerHTML,/data-task=.cut. disabled/);cut();assert.match($('#total').textContent,/00:22:00/);
 console.log('Editor checks passed')
})()
