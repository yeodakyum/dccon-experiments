'use strict';
const $ = id => document.getElementById(id);
const has = (object,key) => Object.prototype.hasOwnProperty.call(object,key);
const state = {session:null,name:localStorage.getItem('dccon-evaluator')||'me',scope:'main',current:null,skipped:new Set(),history:[],visited:[],busy:false,generation:0,loaded:new Set(),prefilled:new Set(),selected:new Set(),board:null};
function error(message=''){$('error').textContent=message;$('error').hidden=!message;}
async function api(path,data){
  const response=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json','X-Eval-Token':state.session.token},body:JSON.stringify({evaluator:state.name,...data})}:{});
  const result=await response.json();if(!response.ok)throw new Error(result.error||'Could not save. Please try again.');return result;
}
function params(){return new URLSearchParams({evaluator:state.name}).toString();}
function tasks(){return state.session.tasks.filter(task=>task.scopes.includes(state.scope));}
function complete(task){return task.candidates.every(candidate=>has(state.session.ratings,candidate.key));}
function progress(){
  const pool=tasks(),keys=new Set(pool.flatMap(task=>task.candidates.map(candidate=>candidate.key)));
  const rated=[...keys].filter(key=>has(state.session.ratings,key)).length,done=pool.filter(complete).length;
  $('progress-label').textContent=`${rated} / ${keys.size} unique stickers rated · ${done} / ${pool.length} sets complete`;
  $('progress').max=keys.size;$('progress').value=rated;
}
async function loadSession(){
  state.busy=true;error();
  try{
    state.session=await api('/api/session?'+params());state.history=[];state.visited=[];state.skipped.clear();
    localStorage.setItem('dccon-evaluator',state.name);$('evaluator').value=state.name;
    $('export-json').href='/api/export.json?'+params();$('export-csv').href='/api/export.csv?'+params();
    for(const option of $('scope').options){const count=state.session.tasks.filter(task=>task.scopes.includes(option.value)).length;option.textContent=option.textContent.replace(/\d+ sets/,`${count} sets`);}
    state.busy=false;showTask();
  }catch(e){state.busy=false;error(e.message);}
}
function refreshControls(){
  $('scope').disabled=$('switch-profile').disabled=state.busy;
  $('undo').disabled=$('finished-undo').disabled=state.busy||!state.history.length;
  $('previous').disabled=$('finished-previous').disabled=state.busy||state.visited.length<(state.current?2:1);
  $('skip').disabled=state.busy;
  const ready=state.current&&complete(state.current);
  $('next').disabled=state.busy||!ready||state.loaded.size!==5;
  if(!state.current)return;
  const rated=state.current.candidates.filter(candidate=>has(state.session.ratings,candidate.key)).length;
  const reused=state.current.candidates.filter(candidate=>state.prefilled.has(candidate.key)&&has(state.session.ratings,candidate.key)).length;
  $('card-status').textContent=`${rated} of 5 rated${reused?` · ${reused} remembered from earlier selections`:''}${ready?' · Ready for the next set.':''}`;
  document.querySelectorAll('.sticker-card').forEach((card,index)=>{
    const candidate=state.current.candidates[index],rating=state.session.ratings[candidate.key];
    card.dataset.rating=rating?.label||'';
    card.querySelectorAll('.rating-button').forEach(button=>{button.disabled=state.busy||!state.loaded.has(index);button.setAttribute('aria-pressed',String(button.dataset.label===rating?.label));});
    card.querySelector('.rating-status').textContent=rating?(state.prefilled.has(candidate.key)?'Remembered · ':'Saved · ')+rating.label:'Not rated';
    card.querySelector('.feedback').hidden=rating?.label!=='bad';
    card.querySelector('textarea').disabled=state.busy;
    card.querySelector('.clear-rating').disabled=state.busy||!rating;
  });
}
function showTask(preferred,remember=true){
  if(!state.session)return;
  const pool=tasks(),remaining=pool.filter(task=>!complete(task));
  let task=preferred?pool.find(task=>task.id===preferred):remaining.find(task=>!state.skipped.has(task.id));
  if(!task&&remaining.length){state.skipped.clear();task=remaining[0];}
  state.current=task||null;state.loaded.clear();
  if(task&&remember&&state.visited[state.visited.length-1]!==task.id)state.visited.push(task.id);
  $('finished').hidden=!!task;$('task-area').hidden=!task;progress();
  if(!task){refreshControls();return;}
  state.prefilled=new Set(task.candidates.filter(candidate=>has(state.session.ratings,candidate.key)).map(candidate=>candidate.key));
  $('request').textContent=task.query.req;$('response').textContent=task.query.res;
  const queries=[...new Set(pool.map(item=>item.query.id))];$('chat-number').textContent=`Chat ${queries.indexOf(task.query.id)+1} of ${queries.length}`;
  $('stickers').replaceChildren();$('image-status').textContent='Loading original stickers…';
  const generation=++state.generation;
  task.candidates.forEach((candidate,index)=>{
    const card=document.createElement('article');card.className='sticker-card';
    const imageButton=document.createElement('button');imageButton.className='sticker';imageButton.setAttribute('aria-label',`Enlarge sticker ${index+1}`);
    const number=document.createElement('span');number.textContent=index+1;
    const image=document.createElement('img');image.alt=`Candidate sticker ${index+1}`;
    image.onload=()=>{if(generation!==state.generation)return;state.loaded.add(index);if(state.loaded.size===5)$('image-status').textContent='Choices save immediately. The same chat and image will reuse your rating everywhere.';refreshControls();};
    image.onerror=()=>{if(generation===state.generation)$('image-status').textContent='An image could not load. Reload before rating it.';};
    image.src=candidate.image;imageButton.append(number,image);imageButton.onclick=()=>{$('large-image').src=candidate.image;$('image-dialog').showModal();};
    const buttons=document.createElement('div');buttons.className='rating-buttons';buttons.setAttribute('role','group');buttons.setAttribute('aria-label',`Rate sticker ${index+1}`);
    for(const label of ['good','neutral','bad']){
      const button=document.createElement('button');button.className=`rating-button ${label}`;button.dataset.label=label;button.textContent=label[0].toUpperCase()+label.slice(1);button.setAttribute('aria-label',`Sticker ${index+1}: ${label}`);
      button.onclick=()=>{const old=state.session.ratings[candidate.key];saveRating(candidate.key,label,old?.label===label?old.note:'');};buttons.append(button);
    }
    const status=document.createElement('p');status.className='rating-status';status.setAttribute('aria-live','polite');
    const feedback=document.createElement('label');feedback.className='feedback';feedback.textContent='Negative feedback (optional)';
    const note=document.createElement('textarea');note.maxLength=1000;note.rows=2;note.placeholder='Why is it bad?';note.setAttribute('aria-label',`Negative feedback for sticker ${index+1}`);note.value=state.session.ratings[candidate.key]?.note||'';
    note.onchange=()=>{const rating=state.session.ratings[candidate.key];if(rating?.label==='bad'&&note.value.trim()!==rating.note)saveRating(candidate.key,'bad',note.value);};feedback.append(note);
    const clear=document.createElement('button');clear.className='clear-rating';clear.textContent='Clear';clear.setAttribute('aria-label',`Clear rating for sticker ${index+1}`);clear.onclick=()=>saveRating(candidate.key,null,'');
    card.append(imageButton,buttons,status,feedback,clear);$('stickers').append(card);
  });refreshControls();
  if(state.visited.length>1)$('task-area').scrollIntoView({block:'start'});
}
async function saveRating(pair,label,note='',track=true){
  if(state.busy)return;state.busy=true;refreshControls();$('saved').textContent='Saving…';
  const previous=state.session.ratings[pair]?{...state.session.ratings[pair]}:null;
  try{
    await api('/api/rate',{pair,label,note});
    if(track)state.history.push({pair,previous,task:state.current?.id});
    if(label===null)delete state.session.ratings[pair];else state.session.ratings[pair]={label,note:note.trim()};
    document.querySelectorAll('.sticker-card').forEach((card,index)=>{if(state.current?.candidates[index].key===pair)card.querySelector('textarea').value=label==='bad'?note.trim():'';});
    $('saved').textContent='Saved locally';error();progress();return true;
  }catch(e){$('saved').textContent='Not saved';error(e.message);return false;}
  finally{state.busy=false;refreshControls();}
}
async function undo(){
  if(state.busy||!state.history.length)return;const last=state.history[state.history.length-1];
  if(await saveRating(last.pair,last.previous?.label||null,last.previous?.note||'',false)){state.history.pop();showTask(last.task);}
}
function previous(){if(state.busy||!state.visited.length)return;if(state.current){if(state.visited.length<2)return;state.visited.pop();}showTask(state.visited[state.visited.length-1],false);}
function next(){if(!state.busy&&state.current&&complete(state.current)&&state.loaded.size===5)showTask();}
function skip(){if(!state.busy&&state.current){state.skipped.add(state.current.id);showTask();}}
async function showResults(){if(state.busy)return;$('evaluate').hidden=true;$('results').hidden=false;$('eval-tab').classList.remove('active');$('results-tab').classList.add('active');await renderBoard();}
function showEvaluation(){if(state.busy)return;$('evaluate').hidden=false;$('results').hidden=true;$('results-tab').classList.remove('active');$('eval-tab').classList.add('active');showTask();}
function selectionStatus(){
  $('save-shortlist').disabled=!state.board?.complete||state.selected.size!==3;
  $('selection-status').textContent=state.board?.complete?`${state.selected.size} of 3 selected${state.board.tie_at_cutoff?' · Resolve the tied scores.':''}`:'Rate all five stickers in every chat for all nine models before selecting three.';
}
async function renderBoard(){
  try{
    const board=await api('/api/leaderboard?'+params()+'&condition='+$('condition').value);state.board=board;state.selected=new Set(board.selected.length?board.selected:board.suggested);
    $('board-notice').textContent=!board.complete?'Provisional scores use rated stickers only. Good = +1, Neutral = 0, Bad = −1. Finish all nine models in this condition to select three. Overlapping stickers use the same saved feedback.':board.tie_at_cutoff?'Evaluation complete. Scores are tied at the top-three boundary. Keep higher-scoring models and choose among the ties.':'Evaluation complete. The three highest mean scores are preselected. Save your shortlist to include it in the JSON export.';
    $('leaderboard').replaceChildren();
    for(const row of board.rows){
      const tr=document.createElement('tr');if(row.baseline)tr.className='baseline';const pick=document.createElement('td');
      if(!row.baseline){const input=document.createElement('input');input.type='checkbox';input.setAttribute('aria-label','Select '+row.model);input.checked=state.selected.has(row.model);input.disabled=!board.complete;input.onchange=()=>{if(input.checked)state.selected.add(row.model);else state.selected.delete(row.model);selectionStatus();};pick.append(input);}
      const model=document.createElement('td');model.textContent=row.model;
      if(row.baseline){const tag=document.createElement('span');tag.className='tag';tag.textContent='baseline · reply only';model.append(tag);}
      const score=document.createElement('td');score.textContent=row.score===null?'—':`${row.score>0?'+':''}${row.score.toFixed(2)}`;
      const counts=document.createElement('td');counts.textContent=`${row.good} / ${row.neutral} / ${row.bad}`;
      const done=document.createElement('td');done.textContent=`${row.chats_complete} / ${row.chats_total} · ${row.judged}/${row.total} stickers`;
      tr.append(pick,model,score,counts,done);$('leaderboard').append(tr);
    }selectionStatus();error();
  }catch(e){error(e.message);}
}
async function saveShortlist(){
  if(state.busy)return;state.busy=true;$('save-shortlist').disabled=true;let saved=false;
  try{await api('/api/shortlist',{condition:$('condition').value,models:[...state.selected]});saved=true;error();}catch(e){error(e.message);}
  finally{state.busy=false;selectionStatus();if(saved)$('selection-status').textContent='Top three saved. Export JSON to use the shortlist and sticker feedback in your next experiment.';}
}
$('next').onclick=next;$('skip').onclick=skip;$('undo').onclick=$('finished-undo').onclick=undo;$('previous').onclick=$('finished-previous').onclick=previous;
$('scope').onchange=()=>{if(state.busy)return;state.scope=$('scope').value;state.skipped.clear();state.visited=[];showTask();};
$('results-tab').onclick=$('finished-results').onclick=showResults;$('eval-tab').onclick=$('resume').onclick=showEvaluation;
$('condition').onchange=renderBoard;$('save-shortlist').onclick=saveShortlist;
$('switch-profile').onclick=async()=>{if(state.busy)return;const name=$('evaluator').value.trim();if(!name){error('Enter an evaluator name.');return;}state.name=name;await loadSession();if(!$('results').hidden)await renderBoard();};
$('evaluator').onkeydown=event=>{if(event.key==='Enter')$('switch-profile').click();};
$('close-dialog').onclick=()=>$('image-dialog').close();$('image-dialog').onclick=event=>{if(event.target===$('image-dialog'))$('image-dialog').close();};
document.addEventListener('keydown',event=>{
  if(event.repeat||event.ctrlKey||event.metaKey||event.altKey||['INPUT','SELECT','TEXTAREA','BUTTON','A'].includes(document.activeElement.tagName)||$('image-dialog').open||$('evaluate').hidden)return;
  if(event.key==='Enter'){event.preventDefault();next();}if(event.key.toLowerCase()==='s'){event.preventDefault();skip();}
});
loadSession();
