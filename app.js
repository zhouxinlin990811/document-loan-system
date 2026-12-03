let session; let refreshing=false; let refreshPending=false;
const $=id=>document.getElementById(id);
new MutationObserver(()=>{
 const rows=Array.from($('rows').children);
 $('record-count').textContent=String(rows.length).padStart(2,'0');
 $('sync-status').textContent='更新済み · '+new Intl.DateTimeFormat('ja-JP',{timeZone:'Asia/Tokyo',hour:'2-digit',minute:'2-digit'}).format(new Date());
 for(const row of rows){
  const cells=row.children;
  const badge=document.createElement('span'); badge.className='badge '+(cells[2].textContent==='返却済み'?'text-bg-secondary':'text-bg-primary');badge.textContent=cells[2].textContent;cells[2].replaceChildren(badge);
  for(const index of [3,4]){const original=cells[index].textContent;const split=original.lastIndexOf(' / ');if(split<0)continue;const time=document.createElement('span');time.className='d-block';time.textContent=original.slice(0,split);const person=document.createElement('span');person.className='d-block small text-body-secondary';person.textContent=original.slice(split+3);cells[index].replaceChildren(time,person);}
 }
}).observe($('rows'),{childList:true});
async function api(url,options={}){const response=await fetch(url,options);if(response.redirected || response.status===401){location.href='/login';throw Error('もう一度ログインしてください');}const data=await response.json();if(!response.ok)throw Error(data.message||'処理できませんでした。更新して再度お試しください');return data;}
function message(text,error=false){$('message').textContent=text;$('message').className='small mb-0 mt-2 '+(error?'text-danger':'text-success');}
function date(value){return value?new Intl.DateTimeFormat('ja-JP',{timeZone:'Asia/Tokyo',dateStyle:'short',timeStyle:'medium'}).format(new Date(value)):'—';}
async function refresh(){if(refreshing){refreshPending=true;return;}refreshing=true;try{const rows=await api('/api/loans?'+new URLSearchParams({student:$('student').value.trim(),active:$('scope').value}));$('rows').replaceChildren();for(const row of rows){const tr=document.createElement('tr');for(const value of [row.studentId,row.documentType==='PASSPORT'?'パスポート':'在留カード',row.returnedAt?'返却済み':'貸出中',date(row.borrowedAt)+' / '+row.borrowedBy,row.returnedAt?date(row.returnedAt)+' / '+row.returnedBy:'—']){const td=document.createElement('td');td.textContent=value;tr.append(td);}$('rows').append(tr);}$('empty').hidden=rows.length!==0;}catch(error){message(error.message,true);}finally{refreshing=false;if(refreshPending){refreshPending=false;refresh();}}}
$('entry').addEventListener('submit',async event=>{event.preventDefault();if(!session)return;$('submit').disabled=true;try{const result=await api('/api/commands',{method:'POST',headers:{'Content-Type':'application/json',[session.header]:session.token},body:JSON.stringify({command:$('command').value})});message(result.message);$('command').value='';await refresh();}catch(error){message(error.message,true);}finally{$('submit').disabled=false;$('command').focus();}});
$('refresh').onclick=refresh;$('scope').onchange=refresh;$('student').onkeydown=event=>{if(event.key==='Enter')refresh();};
$('logout').onclick=async()=>{if(session){await fetch('/logout',{method:'POST',headers:{[session.header]:session.token}});location.href='/login';}};
(async()=>{try{session=await api('/api/session');$('operator').textContent=session.operator;await refresh();setInterval(refresh,15000);}catch(error){message(error.message,true);}})();


