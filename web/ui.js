'use strict';
const $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const keys=['main_algorithm','boundary','specification','readability'],labels=['主要演算法','邊界處理','題目規格','可讀性'];
let state,names,chosen,displayed,poll,answering=false,timer;
function notice(msg){
 const modal=document.querySelector('dialog[open]');
 if(modal){
  let err=modal.querySelector('.error');
  if(!err){err=document.createElement('p');err.className='error';modal.append(err)}
  err.textContent=msg;err.scrollIntoView({block:'nearest'});return;
 }
 clearTimeout(timer);$('notice').textContent=msg;$('notice').hidden=false;
 timer=setTimeout(()=>$('notice').hidden=true,4800);
}
async function api(path,body){
 const res=await fetch('/api/'+path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 const data=await res.json();
 if(!res.ok)throw Error(data.error||'服務連線中斷');return data;
}
window.addEventListener('unhandledrejection',e=>{e.preventDefault();notice(e.reason.message)});
const option=(name,value)=>new Option(name,value);
const tag=r=>'<span class="tag '+esc(r.status)+'">'+esc(names[r.status])+'</span>';
function openBox(id){const box=$(id);box.querySelector('.error')?.remove();box.showModal()}
async function start(id){
 const data=await api('tasks');
 names=data.statuses;
 $('model').textContent='Ollama  ·  '+data.model+'  /  本題查詢';
 $('course').replaceChildren(...data.tasks.map(t=>option(t.title+(t.language==='en'?' · EN':''),t.id)));
 if(id&&data.tasks.some(t=>t.id===id))$('course').value=id;
 await switchTask();
}
async function switchTask(){
 chosen=null;displayed=null;$('filter').value='all';$('details').textContent='讀取中…';
 $('question').value='';$('messages').replaceChildren();
 await load(true);
}
async function load(redraw=false){
 clearTimeout(poll);
 const id=$('course').value;
 if(!id)return;
 const next=await api('state?id='+encodeURIComponent(id));
 if(id!==$('course').value)return;
 state=next;
 $('csv').href='/api/csv?id='+id;$('json').href='/api/export?id='+id;
 const s=state.summary;
 $('metrics').innerHTML=[['作業份數',s.count,'份'],['平均功能分',s.mean??'—','/ '+state.task.per_case*10],['待教師處理',s.waiting.length,'份'],['已確認',s.confirmed,'/ '+s.count]].map(([k,v,u])=>'<div><small>'+k+'</small><b>'+v+'<small>'+u+'</small></b></div>').join('');
 $('progress').hidden=!s.busy;$('progress').textContent='尚有 '+s.busy+' 份排隊或批改中，完成後會自動顯示結果。';
 if(redraw)renderChat();
 await roster();
 if(s.busy)poll=setTimeout(()=>load(),1800);
}
function renderChat(){
 const area=$('messages');
 area.innerHTML=state.chat.map(m=>'<div class="reply mine">'+esc(m.question)+'</div><div class="reply"><small>'+esc(m.label)+(m.model_ok?' · 已查詢紀錄':' · 模型回覆不完整，依紀錄回答')+'</small>'+esc(m.answer)+(m.suggestion?'<p><b>模型建議</b>　'+esc(m.suggestion)+'</p>':'')+'<div>'+m.links.map(n=>'<button class="link" data-name="'+esc(n)+'">'+esc(n)+'</button>').join('')+'</div></div>').join('')||'<div class="reply">想先看哪個問題？我可以查出最多人答錯的測試，也能接著討論某份作業該怎麼改。</div>';
 if(answering)area.insertAdjacentHTML('beforeend','<small>正在查詢批改紀錄…</small>');
 area.scrollTop=area.scrollHeight;
}
async function roster(){
 const f=$('filter').value;
 const rows=state.rows.filter(r=>f==='all'||(f==='confirmed'?r.status==='confirmed':state.summary[f].includes(r.name)));
 if(!rows.some(r=>r.id===chosen))chosen=rows[0]?.id;
 $('roster').innerHTML=rows.map(r=>'<button data-id="'+esc(r.id)+'" class="'+(chosen===r.id?'active':'')+'"><span class="row between"><strong>'+esc(r.name)+'</strong>'+tag(r)+'</span><span class="row between"><small>通過 '+(r.passes??'—')+' / 10</small><b>'+(r.total??'—')+'</b></span></button>').join('')||'<p class="empty">沒有符合的作業。</p>';
 if(!chosen){$('details').innerHTML='<h2>尚無作業</h2><p>請切換篩選條件，或按「匯入程式」加入學生檔案。</p>';displayed=null;return}
 const row=rows.find(r=>r.id===chosen),mark=chosen+row.status+(row.history?.length||0);
 if(displayed===mark)return;
 const key=chosen;const data=await api('item?id='+key);
 if(key!==chosen)return;
 displayed=mark;detail(data);
}
function detail({item:r,report:d,history=[],hint}){
 const head='<div class="row between"><div class="row"><h2>'+esc(r.name)+'</h2>'+tag(r)+'</div><strong class="big">'+(r.total??'—')+' <small>/ 100</small></strong></div>';
 if(!d){$('details').innerHTML=head+'<p class="empty">正在等待執行結果，這份作業將自動更新。</p>';return}
 const res=d.result,prev=history.at(-1),parts=keys.map(k=>res.dimensions?.[k]),max=keys.map(k=>state.task.limits[k]),flags=res.flags||[];
 const scores=parts.map((v,i)=>'<tr><td>'+labels[i]+'</td><td>'+(v?.points??'—')+'/'+max[i]+'</td><td>'+esc(v?.evidence||'—')+'</td><td>'+esc(v?.reason||'等待教師補評')+'</td></tr>').join('');
 const tests=d.test_results.map(t=>'<tr class="'+(t.status==='pass'?'':'bad')+'"><td>'+esc(t.case_id)+'</td><td>'+esc(JSON.stringify(t.stdin))+'</td><td>'+esc(JSON.stringify(t.expected_stdout))+'</td><td>'+esc(t.actual_stdout===undefined?t.status+' '+t.detail:JSON.stringify(t.actual_stdout))+'</td></tr>').join('');
 $('details').innerHTML=head+'<small>功能分 '+(r.points??'—')+' / '+state.task.per_case*10+'　原始'+esc(names[res.status])+' '+(res.total??'—')+'</small>'+
 (res.reason?'<p>'+esc(res.reason)+'</p>':'')+
 (r.attempt&&['needs_review','partial','pending'].includes(r.status)?'<button id="retry">重新批改</button>':'')+
 (hint?'<div class="hint"><b>核對提示</b>　'+esc(hint)+'</div>':'')+
 (flags.length?'<div class="flag"><b>待核對的證據</b>'+flags.map(f=>'<p>'+esc(labels[keys.indexOf(f.criterion)])+' · '+esc(f.evidence)+'　'+esc(f.reason)+'</p><small>'+esc(f.detail)+'</small>').join('')+'</div>':'')+
 '<h3>原始分項與引用</h3><div class="scroll"><table class="scores"><tr><th>分項</th><th>得分</th><th>證據</th><th>模型理由</th></tr>'+scores+'</table></div><p>'+esc(res.feedback)+'</p>'+
 '<details id="tests"><summary>測試紀錄　'+esc(r.failed?.join('、'))+'</summary><div class="scroll"><table><tr><th>案例</th><th>輸入</th><th>預期</th><th>實際或例外</th></tr>'+tests+'</table></div></details>'+
 '<details><summary>學生程式與 Agent 決策</summary><pre>'+esc(d.source.split('\n').map((v,i)=>'L'+(i+1)+'  '+v).join('\n'))+'</pre><pre>'+esc(d.trace.filter(x=>['decision','review_decision'].includes(x.event)).map(x=>(x.action||x.decision.action)+'  '+(x.reason||x.decision.reason)).join('\n'))+'</pre></details>'+
 (r.valid?'<form id="edit"><h3>教師覆核</h3><div class="row weights">'+max.map((limit,i)=>'<label>'+labels[i]+' / '+limit+'<input required type="number" min="0" max="'+limit+'" value="'+(prev?.points[i]??parts[i]?.points??'')+'"></label>').join('')+'</div><label>學生回饋<textarea required id="comment" maxlength="3000">'+esc(prev?.comment??res.feedback)+'</textarea></label><label>覆核理由<input required id="why" maxlength="500" placeholder="說明確認或調整的依據"></label><button class="primary">確認並儲存</button></form>':'')+
 history.map(h=>'<div class="hint">'+esc(new Date(h.date).toLocaleString())+'　'+h.total+' 分　'+h.points.join(' / ')+'<br>'+esc(h.why)+'<br>'+esc(h.comment)+'</div>').join('');
 if($('retry'))$('retry').onclick=async()=>{await api('retry',{id:r.id});await load()};
 if($('edit'))$('edit').onsubmit=async e=>{
  e.preventDefault();
  const points=[...e.target.querySelectorAll('input[type=number]')].map(el=>el.valueAsNumber);
  const total=await api('confirm',{id:r.id,revision:history.length,run:r.run,points,comment:$('comment').value,why:$('why').value});
  notice('已儲存 '+r.name+' 的覆核結果，共 '+total+' 分。');await load();
 };
}
$('roster').onclick=e=>{const b=e.target.closest('button');if(b){chosen=b.dataset.id;roster()}};
$('messages').onclick=e=>{if(e.target.dataset.name){$('filter').value='all';chosen=state.rows.find(r=>r.name===e.target.dataset.name)?.id;roster();$('details').scrollIntoView({block:'nearest'})}};
$('course').onchange=switchTask;$('filter').onchange=roster;
$('reset').onclick=async()=>{await api('reset',{id:state.task.id});await load(true)};
$('question').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('ask').requestSubmit()}};
document.querySelectorAll('[data-prompt]').forEach(b=>b.onclick=()=>{$('question').value=b.dataset.prompt;$('ask').requestSubmit()});
$('ask').onsubmit=async e=>{
 e.preventDefault();if(answering)return;
 const id=state.task.id,question=$('question').value.trim();if(!question)return;
 answering=true;$('question').value='';$('ask').querySelector('button').disabled=true;$('reset').disabled=true;
 renderChat();
 const pending=document.createElement('div');pending.className="reply mine";pending.textContent=question;
 $('messages').lastElementChild.before(pending);$('messages').scrollTop=$('messages').scrollHeight;
 try{await api('chat',{id,question,thread:state.thread})}
 finally{answering=false;$('ask').querySelector('button').disabled=false;$('reset').disabled=false;if(state.task.id===id)await load(true)}
};
$('spec').onclick=()=>{
 const t=state.task;
 $('info').innerHTML='<pre>'+esc(t.assignment)+'</pre>'+t.rubric.map(r=>'<p><b>'+esc(r.criterion)+' · '+r.points+'</b>　'+esc(r.guidance)+'</p>').join('')+'<details><summary>教師測試</summary><pre>'+esc([...t.official,...t.probes].map(c=>c.case_id+'　'+JSON.stringify(c.stdin)+' → '+JSON.stringify(c.expected_stdout)).join('\n'))+'</pre></details>'+(t.reference?'<details><summary>參考解</summary><pre>'+esc(t.reference)+'</pre></details>':'');
 openBox('instructions');
};
$('upload').onclick=()=>{$('destination').textContent='加入「'+state.task.title+'」';$('filesForm').reset();openBox('import')};
$('filesForm').onsubmit=async e=>{
 e.preventDefault();const files=[];
 try{
 for(const f of $('files').files){
  if(f.size>16384)throw Error(f.name+' 超過 16 KiB');
  const source=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());
  files.push({name:f.name,source});
 }
 const ids=await api('upload',{id:state.task.id,files});
 $('import').close();chosen=ids[0];$('filter').value='all';await load();notice('已加入 '+ids.length+' 份作業。');
 }catch(err){notice(err.message)}
};
document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close());
$('template').onchange=()=>{const custom=$('template').value==='custom';$('extra').disabled=$('extra').hidden=!custom;$('language').disabled=custom;if(custom)$('language').value='zh-Hant'};
$('weights').innerHTML=['功能',...labels].map((k,i)=>'<label>'+k+'<input type="number" required min="1" max="90" value="'+[60,15,10,10,5][i]+'"></label>').join('');
function addCase(){
 const i=$('cases').children.length+1;
 $('cases').insertAdjacentHTML('beforeend','<div class="case"><b>'+(i<=10?'T'+String(i).padStart(2,'0'):'D0'+(i-10))+'</b><textarea placeholder="輸入"></textarea><textarea placeholder="預期輸出"></textarea>'+(i<=10?'<label><input type="checkbox"> 邊界</label>':'<span>補測</span>')+'</div>');
 $('probe').hidden=i>=13;
}
$('probe').onclick=addCase;
$('new').onclick=()=>{
 $('taskForm').reset();$('template').onchange();$('cases').replaceChildren();for(let i=0;i<10;i++)addCase();openBox('create');
};
$('taskForm').onsubmit=async e=>{
 e.preventDefault();
 const body={title:$('title').value,task:$('template').value,language:$('language').value};
 if(body.task==='custom'){
  Object.assign(body,{assignment:$('brief').value,reference:$('reference').value,guidance:$('guide').value,
    weights:[...$('weights').querySelectorAll('input')].map(i=>i.valueAsNumber),
    cases:[...$('cases').children].map(r=>({stdin:r.children[1].value,expected_stdout:r.children[2].value,edge:!!r.querySelector('input')?.checked}))});
 }
 $('createSubmit').disabled=true;
 try{const id=await api('tasks',body);$('create').close();await start(id)}
 catch(err){notice(err.message)}
 finally{$('createSubmit').disabled=false}
};
start();
