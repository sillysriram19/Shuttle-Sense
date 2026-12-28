import {renderProfile} from './profile.js';

import {showAuthScreen} from './auth-screen.js';

import {api,connection,identify,loadSessions,userLabel} from './connection.js';

import {sessionFromApi} from './api.js';

const $=s=>document.querySelector(s);const escape=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

let activeFileSession=null;let sessions=[],goals=[],dashboard=null,page='overview',stream,recorder,recording=[],timer,elapsed=0,paused=false,videoUrl,file;

function toast(message){
  const openDialog=document.querySelector('dialog[open]');
  if(openDialog){
    let bar=openDialog.querySelector('.dialog-toast');
    if(!bar){bar=document.createElement('p');bar.className='dialog-toast notice';bar.setAttribute('role','status');openDialog.prepend(bar);}
    bar.textContent=message;bar.hidden=false;
    clearTimeout(toast.dialogTimer);toast.dialogTimer=setTimeout(()=>{if(bar)bar.hidden=true;},4500);
  }
  $('#toast').textContent=message;$('#toast').style.display='block';clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('#toast').style.display='none',4000);
}

function table(list){return `<table class="sessions-table"><thead><tr><th>VIDEO</th><th>LENGTH</th><th>JUMP</th><th>SCORE</th><th>STATUS</th><th></th></tr></thead><tbody>${list.map(s=>{const jumpIn=s.jump_in??(s.jump!=null?Math.round(s.jump/2.54*10)/10:null);const jumpFt=jumpIn!=null?(Number(jumpIn)/12).toFixed(2):null;const niceStatus={uploaded:'Ready to check',queued:'Waiting…',processing:`Checking (${s.progress||0}%)`,completed:'Done',failed:'Failed',cancelled:'Stopped'}[s.status]||s.status;return `<tr><td><div class="session-name"><span class="thumb">▷</span><div><strong>${escape(s.name)}</strong><small>${escape(s.date)}</small></div></div></td><td>${escape(s.duration||'—')}</td><td>${jumpFt!=null?`${escape(jumpFt)} ft`:'—'}</td><td class="score">${s.score??'—'} <small>${s.score?'/ 100':''}</small></td><td><span class="badge ${s.status==='completed'?'':'pending'}">${escape(niceStatus)}</span></td><td><button class="text-button" data-session="${escape(s.id)}" aria-label="Open ${escape(s.name)}">Open</button></td></tr>`;}).join('')}</tbody></table>`;}

function heading(title,sub,actions=true){return `<div class="heading"><div><span class="eyebrow">SHUTTLE SENSE</span><h1>${title}</h1><p>${sub}</p></div>${actions?'<div class="actions"><button class="outline" data-go="live">◉ &nbsp; Live</button><button class="primary" data-upload>＋ &nbsp; Upload video</button></div>':''}</div>`;}

function playReminderSound(){
  const AudioCtx=window.AudioContext||window.webkitAudioContext;
  if(!AudioCtx)return;
  try{
    const ctx=playReminderSound.ctx||(playReminderSound.ctx=new AudioCtx());
    if(ctx.state==='suspended')ctx.resume().catch(()=>{});
    const now=ctx.currentTime;
    [880,1174.66].forEach((freq,i)=>{
      const osc=ctx.createOscillator(),gain=ctx.createGain();
      osc.type='sine';osc.frequency.setValueAtTime(freq,now+i*0.14);
      gain.gain.setValueAtTime(0.001,now+i*0.14);
      gain.gain.exponentialRampToValueAtTime(0.18,now+i*0.14+0.02);
      gain.gain.exponentialRampToValueAtTime(0.001,now+i*0.14+0.28);
      osc.connect(gain);gain.connect(ctx.destination);
      osc.start(now+i*0.14);osc.stop(now+i*0.14+0.3);
    });
  }catch{}
}

function showBrowserNotification(title,body){
  if(!('Notification' in window)||Notification.permission!=='granted')return;
  if(navigator.serviceWorker?.controller){
    navigator.serviceWorker.ready.then(reg=>reg.showNotification(title,{body,icon:'/icons/icon-192.png',silent:false})).catch(()=>{try{new Notification(title,{body,icon:'/icons/icon-192.png',silent:false});}catch{}});
    return;
  }
  try{new Notification(title,{body,icon:'/icons/icon-192.png',silent:false});}catch{}
}

function isRemindedToday(goal){
  const today=new Date().toLocaleDateString('en-CA');
  return Boolean(goal.reminded_today||goal.last_reminded_date===today);
}

function notifyReminder(goal,isTest=false){
  const body=`${goal.title}${goal.note?' — '+goal.note:''}`;
  playReminderSound();
  toast(`Reminder: ${body}`);
  showBrowserNotification('Shuttle Sense Reminder',body);
  if(!isTest){
    const today=new Date().toLocaleDateString('en-CA');
    goal.last_reminded_date=today;goal.reminded_today=true;
    api.updateGoal(goal.id,{last_reminded_date:today}).then(()=>{if(page==='goals')renderLocal();}).catch(()=>{});
  }
}

async function checkDueReminders(){
  if(!connection.user||!goals.length)return;
  const now=new Date();
  const hhmm=`${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')}`;
  const due=goals.filter(g=>g.is_active&&!isRemindedToday(g)&&(g.reminder_time||'').slice(0,5)<=hhmm);
  if(!due.length)return;
  for(const g of due)notifyReminder(g,false);
  if(due.length>1)toast(`Reminders: ${due.map(g=>g.title).join(' · ')}`);
}

function goalsView(){
  const perm='Notification' in window?Notification.permission:'unsupported';
  const permNote=perm==='granted'?'Alerts are turned on.':perm==='denied'?'Browser alerts are turned off in browser settings. You will still see alerts inside the app.':'Turn on alerts so you get reminded even in another tab.';
  const categories=dashboard?.reminder_categories||[];
  const categoryOptions=categories.length?categories.map(c=>`<option value="${escape(c.value)}">${escape(c.label)}</option>`).join(''):'<option value="">Unavailable right now</option>';
  const firstCat=categories[0]||{default_title:'',default_note:''};
  const cards=goals.length?goals.map(g=>{const doneToday=isRemindedToday(g);return `<article class="goal-card"><div class="goal-top"><div><strong>${escape(g.title)}</strong><div class="muted" style="font-size:11px">Every day at ${escape((g.reminder_time||'').slice(0,5))}</div>${g.note?`<div style="font-size:12px;margin-top:4px">${escape(g.note)}</div>`:''}</div><span class="badge ${g.is_active&&doneToday?'':g.is_active?'':'pending'}">${!g.is_active?'Paused':doneToday?'Sent today':'On'}</span></div><div class="goal-actions"><button type="button" class="outline" data-goal-toggle="${escape(String(g.id))}">${g.is_active?'Pause':'Turn on'}</button><button type="button" class="outline" data-goal-test="${escape(String(g.id))}">Test alert</button><button type="button" class="text-button" data-goal-delete="${escape(String(g.id))}">Delete</button></div></article>`;}).join(''):'<p class="empty">No reminders yet. Add one on the right.</p>';
  return heading('Practice reminders','Set a daily alert for running, steps, or court practice.',false)+`<div class="grid"><section class="card panel"><div class="panel-title"><h2>Your reminders</h2>${perm!=='granted'&&perm!=='unsupported'?'<button type="button" class="outline" id="enable-notifications">Turn on alerts</button>':''}</div><p class="notice">${escape(permNote)}</p><div class="goal-list">${cards}</div></section><section class="card panel"><h2>Add a reminder</h2><form id="goal-form"><label class="field">Type<select id="goal-category" required ${categories.length?'':'disabled'}>${categoryOptions}</select></label><label class="field">Title<input id="goal-title" maxlength="100" required placeholder="Reminder title" value="${escape(firstCat.default_title)}"></label><label class="field">Time<input id="goal-time" type="time" value="08:00" required></label><label class="field">Note (optional)<input id="goal-note" maxlength="120" placeholder="Optional note" value="${escape(firstCat.default_note)}"></label><button class="primary full" id="goal-submit" ${categories.length?'':'disabled'}>Save reminder</button></form></section></div>`;
}

function overview(){return heading('Home','Upload a badminton video to check your score, jump height, and speed.')+'<section class="card panel"><p class="notice">'+escape(connection.error||'Loading…')+'</p></section>';}

function dashboardOverview(){
  const firstName=connection.user?.first_name?.trim()||userLabel();
  const remindedToday=dashboard?.daily_goals?.reminded_today??0;
  const counts=[
    ['▤','All videos',dashboard?.recordings,'Uploaded','sessions'],
    ['✓','Checked',dashboard?.completed,'Results ready','sessions'],
    ['◉','Checking now',dashboard?.active,'In progress','sessions'],
    ['✳','Reminders',dashboard?.daily_goals?.active,`${remindedToday} sent today`,'goals'],
  ];
  const cards=counts.map(([icon,label,value,foot,target],index)=>`<article class="dash-stat card" data-go="${target}" role="button" tabindex="0" style="--order:${index}"><span class="dash-stat-icon" aria-hidden="true">${icon}</span><span class="dash-stat-label">${label}</span><strong>${escape(value??'—')}</strong><span class="dash-stat-foot">${escape(foot)}</span></article>`).join('');
  const sessionContent=sessions.length?table(sessions.slice(0,5)):`<div class="dash-empty"><span aria-hidden="true">◌</span><h3>No videos yet.</h3><p>${escape(connection.sessionsLoaded?'Upload a practice video to get started.':'Videos are unavailable right now.')}</p><button class="primary" data-upload>Upload video <span aria-hidden="true">↗</span></button></div>`;
  const latestDone=sessions.find(s=>s.status==='completed'&&s.score!=null);
  const status=connection.error||(latestDone?`Your last video "${latestDone.name}" scored ${latestDone.score} / 100. Open it in My videos to see jump height, bends, and speed.`:'Upload a video, click Check video, and see your score, jump height, and speed.');
  return `<div class="dash-overview">${heading(`Hi, ${escape(firstName)}.`,'Upload a badminton video to see your score, jump height, and speed.')}
    <section class="dash-hero" aria-label="How it works"><div class="dash-hero-copy"><span class="eyebrow">3 EASY STEPS</span><h2>1. Upload a video.<br><em>2. Click Check. 3. Improve.</em></h2><p>Film yourself on court, upload the clip, and get simple numbers for jumps, knees, and speed.</p><div class="dash-hero-actions"><button class="primary" data-upload>Upload video <span aria-hidden="true">↗</span></button><button class="dash-hero-link" data-go="sessions">Go to My videos <span aria-hidden="true">→</span></button></div></div><div class="dash-hero-visual" aria-hidden="true"><div class="dash-court"><span></span></div><div class="dash-orbit"></div><div class="dash-ball"></div></div><span class="dash-hero-caption">UPLOAD · CHECK · IMPROVE</span></section>
    <div class="dash-section-label"><div><span class="eyebrow">SUMMARY</span><h2>Your numbers</h2></div><span>TODAY</span></div><div class="dash-stats">${cards}</div>
    <div class="dash-grid"><section class="card panel dash-sessions"><div class="panel-title"><div><span class="eyebrow">RECENT</span><h2>Latest videos</h2></div><button class="text-button" data-go="sessions">See all <span aria-hidden="true">↗</span></button></div>${sessionContent}</section><aside class="card panel dash-analysis"><span class="dash-analysis-symbol" aria-hidden="true">✧</span><span class="eyebrow">LATEST RESULT</span><h2>How you did</h2><p>${escape(status)}</p><div class="actions"><button class="outline" data-go="sessions">My videos <span aria-hidden="true">→</span></button><button class="outline" data-go="goals">Reminders</button></div></aside></div></div>`;
}

function live(){
  return heading('Live','Turn on your camera for live court lines, player stick tracking, and recording.',false)
    +`<div class="live-layout"><section><div class="camera-stage"><div class="camera-placeholder" id="camera-placeholder"><span>◎</span><h2>Camera is off</h2><p>Put your device steady so we can see your whole body on court.</p><button class="primary" id="connect-camera">Turn on camera</button></div><div class="live-stage" id="live-stage" hidden><div class="live-frame"><video id="camera" aria-label="Live camera preview" autoplay muted playsinline></video><canvas id="live-overlay" class="live-overlay" role="img" aria-label="Live player stick and court overlay"></canvas></div><button type="button" class="fs-exit" data-exit-fs>✕ Exit full screen</button></div></div><div class="camera-controls"><select id="camera-device" class="select" aria-label="Camera device"><option value="">Default camera</option></select><select id="resolution" class="select" aria-label="Video quality"><option value="720">720p</option><option value="1080">1080p</option></select><select id="live-court" class="select" aria-label="Court size"><option value="doubles">Doubles court</option><option value="singles">Singles court</option></select><button class="outline" id="switch-camera">Flip</button><button class="outline" id="live-auto-court" disabled>Find court</button><button class="outline" id="live-reset-court" disabled>Reset</button><button class="outline" id="live-fullscreen" disabled>⛶ Full screen</button></div><div class="live-chip-row"><span class="muted">Stick:</span><button type="button" class="nudge-btn active" data-stick-mode="detail">Full</button><button type="button" class="nudge-btn" data-stick-mode="clean">Simple</button><button type="button" class="nudge-btn" data-stick-mode="off">Off</button><button type="button" class="nudge-btn" data-live-target-toggle>Pick 1 player</button></div><div class="camera-controls"><button class="primary" id="start-live">Start recording</button><button class="outline" id="pause-live" disabled>Pause</button><button class="outline" id="stop-live" disabled>Stop &amp; save</button></div><label class="field" style="flex-direction:row;align-items:center"><input type="checkbox" id="record-consent" style="width:auto"> Save this video to my account when I stop</label><p id="camera-status" class="notice" role="status">Click Turn on camera to start.</p></section><section class="card panel"><h2>Live info</h2><div class="live-metric"><span>Time</span><strong id="live-time">00:00</strong></div><div class="live-metric"><span>Video size</span><strong id="capture-info">—</strong></div><div class="live-metric"><span>Court</span><strong id="live-court-status">Waiting…</strong></div><div class="live-metric"><span>Knee bend</span><strong id="live-knee-info">—</strong></div><div class="live-metric"><span>Live speed</span><strong id="live-speed-info">—</strong></div><p class="notice">The court lines adjust automatically if the camera moves. In Doubles, both players are tracked unless you tap <strong>Pick 1 player</strong>.</p></section></div>`;
}

function renderLocal(){

  if(page!=='live'&&stream)cleanupCamera();

  $('#page-label').textContent=({overview:'Home',sessions:'My videos',goals:'Reminders',live:'Live',reports:'Downloads',profile:'Profile'})[page];

  document.querySelectorAll('nav button[data-page]').forEach(b=>b.classList.toggle('active',b.dataset.page===page));

  const problem=connection.error?'<p class="notice error" role="alert">'+escape(connection.error)+'</p>':'';

  if(page==='overview')$('#content').innerHTML=overview();

  else if(page==='sessions')$('#content').innerHTML=heading('My videos','Click Open on any video to mark the court or see your results.')+problem+'<div class="toolbar"><input class="search" id="session-search" placeholder="Find a video…" aria-label="Find a video"><select class="select" id="session-filter" aria-label="Video status"><option value="all">All videos</option></select></div><section class="card panel" id="session-results">'+table(sessions)+'</section>';

  else if(page==='goals')$('#content').innerHTML=goalsView();

  else if(page==='live')$('#content').innerHTML=live();

  else if(page==='reports'){const dlItems=getDownloadedItems();$('#content').innerHTML=heading('Downloads','Only files you have downloaded appear here.',false)+problem+'<section class="card">'+(dlItems.length?dlItems.map(item=>'<div class="report-row"><div><h3>'+escape(item.name)+'</h3><p>'+escape(item.format.toUpperCase()+' · Downloaded '+(item.at||''))+'</p></div><div class="actions">'+(item.format==='video'?'<button class="outline" data-export-video="'+escape(item.id)+'">Download again</button>':item.format==='pdf'?'<button class="outline" data-export-pdf="'+escape(item.id)+'">Download PDF</button>':'<button class="outline" data-export="'+escape(item.id)+'">Download CSV</button>')+'</div></div>').join(''):'<p class="empty">No downloaded files yet. Download a tracked video, CSV, or PDF from any video in My videos.</p>')+'</section>';}

  bind();

}

function bind(){

  document.querySelectorAll('[data-upload]').forEach(b=>b.onclick=openUpload);

  document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>go(b.dataset.go));

  document.querySelectorAll('[data-session]').forEach(b=>b.onclick=()=>detail(b.dataset.session));

  document.querySelectorAll('[data-export-video]').forEach(b=>b.onclick=()=>exportSession(b.dataset.exportVideo,'video',b));

  document.querySelectorAll('[data-export]').forEach(b=>b.onclick=()=>exportSession(b.dataset.export));

  document.querySelectorAll('[data-export-pdf]').forEach(b=>b.onclick=()=>exportSession(b.dataset.exportPdf,'pdf'));

  if($('#session-search')){$('#session-search').oninput=filterSessions;$('#session-filter').onchange=filterSessions;}

  if($('#enable-notifications'))$('#enable-notifications').onclick=async()=>{try{await Notification.requestPermission();renderLocal();toast('Notification preference updated.');}catch{}};

  if($('#goal-category'))$('#goal-category').onchange=()=>{const match=(dashboard?.reminder_categories||[]).find(c=>c.value===$('#goal-category').value);if(match){$('#goal-title').value=match.default_title||'';$('#goal-note').value=match.default_note||'';}};

  if($('#goal-form'))$('#goal-form').onsubmit=async e=>{e.preventDefault();const btn=$('#goal-submit');btn.disabled=true;try{await api.createGoal({category:$('#goal-category').value,title:$('#goal-title').value.trim(),reminder_time:$('#goal-time').value,note:$('#goal-note').value.trim()});await refreshRemote();toast('Daily reminder saved.');checkDueReminders();}catch(err){toast(err.message);}finally{if(btn)btn.disabled=false;}};

  document.querySelectorAll('[data-goal-toggle]').forEach(b=>b.onclick=async()=>{const id=b.dataset.goalToggle,g=goals.find(item=>String(item.id)===id);if(!g)return;b.disabled=true;try{await api.updateGoal(id,{is_active:!g.is_active});await refreshRemote();toast(g.is_active?'Reminder paused.':'Reminder enabled.');}catch(err){toast(err.message);b.disabled=false;}});

  document.querySelectorAll('[data-goal-test]').forEach(b=>b.onclick=()=>{const g=goals.find(item=>String(item.id)===b.dataset.goalTest);if(g)notifyReminder(g,true);});

  document.querySelectorAll('[data-goal-delete]').forEach(b=>b.onclick=async()=>{const id=b.dataset.goalDelete;b.disabled=true;try{await api.deleteGoal(id);await refreshRemote();toast('Reminder deleted.');}catch(err){toast(err.message);b.disabled=false;}});

  if(page==='live'){
    $('#connect-camera').onclick=()=>connectCamera();
    $('#switch-camera').onclick=()=>connectCamera(true);
    $('#camera-device').onchange=()=>connectCamera();
    $('#resolution').onchange=()=>connectCamera();
    $('#live-court').onchange=()=>{
      liveState.court=$('#live-court').value||'doubles';
      if(liveState.court==='singles'){liveState.target={mode:'both'};liveState.pickTarget=false;liveState.players={};}
      syncLiveTargetBtn();
      updateLiveCourtStatus();
    };
    $('#live-auto-court').onclick=()=>{liveState.autoFollow=true;runLiveAutoCourt(true);};
    $('#live-reset-court').onclick=()=>{liveState.points=[];liveState.autoTried=true;liveState.autoFollow=false;updateLiveCourtStatus();};
    $('#live-fullscreen').onclick=()=>toggleStageFullscreen($('#live-stage'),$('#camera'));
    document.querySelectorAll('[data-stick-mode]').forEach(b=>b.onclick=()=>{
      liveState.stickMode=b.dataset.stickMode;
      document.querySelectorAll('[data-stick-mode]').forEach(btn=>btn.classList.toggle('active',btn===b));
      if(liveState.stickMode==='off'){liveState.trail=[];liveState.smoothKp=null;liveState.players={};}
    });
    const syncLiveTargetBtn=()=>{
      const btn=$('[data-live-target-toggle]');
      if(!btn)return;
      const isDoubles=(liveState.court||'doubles')==='doubles';
      btn.hidden=!isDoubles;
      if(!isDoubles){liveState.target={mode:'both'};liveState.pickTarget=false;}
      const locked=liveState.target?.mode==='single';
      btn.classList.toggle('active',locked||liveState.pickTarget);
      btn.textContent=liveState.pickTarget?'Tap player on video…':(locked?'1 player locked · Show all':'Pick 1 player');
    };
    if($('[data-live-target-toggle]'))$('[data-live-target-toggle]').onclick=()=>{
      if(liveState.target?.mode==='single'||liveState.pickTarget){
        liveState.target={mode:'both'};liveState.pickTarget=false;liveState.players={};liveState.trail=[];liveState.smoothKp=null;
        toast('Showing both players.');
      }else{
        liveState.pickTarget=true;
        toast('Tap on the player you want to follow.');
      }
      syncLiveTargetBtn();
    };
    syncLiveTargetBtn();
    $('#start-live').onclick=startLive;$('#pause-live').onclick=pauseLive;$('#stop-live').onclick=stopLive;
    $('#camera-status').textContent=dashboard?.live_message||connection.error||'Camera is ready.';
  }

}

function go(next){if(timer||(recorder&&recorder.state!=='inactive')){toast('Stop and save your recording before leaving this page.');return;}if(connection.user&&!connection.user.profile_complete&&next!=='profile'){toast('Complete your personal and contact details first.');page='profile';render();return;}page=next;render();window.scrollTo(0,0);}function filterSessions(){const q=$('#session-search').value.toLowerCase(),f=$('#session-filter').value;$('#session-results').innerHTML=table(sessions.filter(s=>s.name.toLowerCase().includes(q)&&(f==='all'||s.status===f)));document.querySelectorAll('[data-session]').forEach(b=>b.onclick=()=>detail(b.dataset.session));}

const CORNER_LABELS=['Bottom left','Bottom right','Top right','Top left'];
function isConvexQuad(pts){if(!Array.isArray(pts)||pts.length!==4)return false;const crosses=[];let area=0;for(let i=0;i<4;i++){const a=pts[i],b=pts[(i+1)%4],c=pts[(i+2)%4];crosses.push((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]));area+=a[0]*b[1]-b[0]*a[1];}return Math.abs(area)/2>=100&&(crosses.every(v=>v>0)||crosses.every(v=>v<0));}

function canvasPointFromEvent(canvas,e){
  const r=canvas.getBoundingClientRect();
  return [
    Math.round(Math.max(0,Math.min(canvas.width-1,(e.clientX-r.left)/r.width*canvas.width))*10)/10,
    Math.round(Math.max(0,Math.min(canvas.height-1,(e.clientY-r.top)/r.height*canvas.height))*10)/10,
  ];
}

function solveHomography(src,dst){
  const A=[];
  for(let i=0;i<4;i++){
    const [x,y]=src[i],[u,v]=dst[i];
    A.push([x,y,1,0,0,0,-u*x,-u*y,u]);
    A.push([0,0,0,x,y,1,-v*x,-v*y,v]);
  }
  for(let col=0;col<8;col++){
    let piv=col;
    for(let row=col+1;row<8;row++)if(Math.abs(A[row][col])>Math.abs(A[piv][col]))piv=row;
    if(Math.abs(A[piv][col])<1e-9)return null;
    [A[col],A[piv]]=[A[piv],A[col]];
    const div=A[col][col];
    for(let c=col;c<9;c++)A[col][c]/=div;
    for(let row=0;row<8;row++){
      if(row===col)continue;
      const f=A[row][col];
      for(let c=col;c<9;c++)A[row][c]-=f*A[col][c];
    }
  }
  const h=A.map(r=>r[8]);h.push(1);
  return h;
}

function projectHomography(H,x,y){
  const w=H[6]*x+H[7]*y+H[8];
  if(Math.abs(w)<1e-9)return null;
  return [(H[0]*x+H[1]*y+H[2])/w,(H[3]*x+H[4]*y+H[5])/w];
}

function drawCourtGrid(ctx,width,points,court){
  if(!isConvexQuad(points))return;
  const w=court==='singles'?5.18:6.10;
  const H=solveHomography([[0,0],[w,0],[w,13.4],[0,13.4]],points);
  if(!H)return;
  const segments=[
    [0,4.72,w,4.72,false],
    [0,8.68,w,8.68,false],
    [0,0.76,w,0.76,false],
    [0,12.64,w,12.64,false],
    [w/2,0,w/2,4.72,false],
    [w/2,8.68,w/2,13.4,false],
    [0,6.70,w,6.70,true],
  ];
  if(court!=='singles'){
    segments.push([0.46,0,0.46,13.4,false],[w-0.46,0,w-0.46,13.4,false]);
  }
  ctx.save();
  ctx.lineWidth=Math.max(1.5,width/620);
  for(const [x1,y1,x2,y2,isNet] of segments){
    const p1=projectHomography(H,x1,y1),p2=projectHomography(H,x2,y2);
    if(!p1||!p2)continue;
    ctx.strokeStyle=isNet?'rgba(102,232,255,0.95)':'rgba(102,232,255,0.68)';
    ctx.setLineDash(isNet?[Math.max(6,width/120),Math.max(4,width/180)]:[]);
    ctx.beginPath();ctx.moveTo(p1[0],p1[1]);ctx.lineTo(p2[0],p2[1]);ctx.stroke();
  }
  ctx.restore();
}

function drawCornerOverlay(ctx,width,height,points,selectedIdx=-1,court='doubles',showGrid=true){
  if(showGrid)drawCourtGrid(ctx,width,points,court);
  ctx.save();
  ctx.strokeStyle='#fe6d73';ctx.lineWidth=Math.max(2,width/420);
  if(points.length){
    ctx.beginPath();
    points.forEach((p,i)=>{i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]);});
    if(points.length===4)ctx.closePath();
    ctx.stroke();
  }
  const r=Math.max(9,Math.round(width/110));
  const gap=Math.max(2.5,r*0.28);
  const arm=r*1.35;
  const fontPx=Math.max(11,Math.round(r*1.15));
  ctx.font=`700 ${fontPx}px sans-serif`;
  ctx.textAlign='center';ctx.textBaseline='middle';
  points.forEach(([px,py],i)=>{
    const active=i===selectedIdx;
    const color=active?'#ffcb77':'#fe6d73';
    const inFrame=px>=0&&px<width&&py>=0&&py<height;
    const br=Math.max(10,r*0.95);
    if(inFrame){
      ctx.strokeStyle='rgba(10,25,19,0.9)';ctx.lineWidth=Math.max(3,width/360);
      ctx.beginPath();ctx.arc(px,py,r,0,Math.PI*2);ctx.stroke();
      ctx.strokeStyle=color;ctx.lineWidth=Math.max(1.6,width/560);
      ctx.beginPath();ctx.arc(px,py,r,0,Math.PI*2);ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(px-arm,py);ctx.lineTo(px-gap,py);
      ctx.moveTo(px+gap,py);ctx.lineTo(px+arm,py);
      ctx.moveTo(px,py-arm);ctx.lineTo(px,py-gap);
      ctx.moveTo(px,py+gap);ctx.lineTo(px,py+arm);
      ctx.stroke();
    }
    const bx=Math.max(br+6,Math.min(width-br-6,px+(inFrame?(px>width*0.86?-r*1.7:r*1.7):0)));
    const by=Math.max(br+6,Math.min(height-br-6,py+(inFrame?(py<height*0.14?r*1.7:-r*1.7):0)));
    ctx.fillStyle=color;ctx.beginPath();ctx.arc(bx,by,br,0,Math.PI*2);ctx.fill();
    ctx.fillStyle='#241821';ctx.fillText(inFrame?String(i+1):`${i+1}↓`,bx,by+0.5);
  });
  ctx.restore();
}

function drawMagnifierLoupe(ctx,video,width,height,cursor,label,zoom=5){
  if(!cursor||!video?.videoWidth||!video?.videoHeight)return;
  const size=Math.max(124,Math.round(Math.min(width,height)*0.25));
  const margin=Math.max(12,Math.round(width*0.02));
  const srcSize=size/zoom;
  const lx=cursor[0]<width*0.5?width-size-margin:margin;
  const ly=margin;
  const cx=lx+size/2,cy=ly+size/2,rad=size/2;
  ctx.save();
  ctx.beginPath();ctx.arc(cx,cy,rad,0,Math.PI*2);ctx.clip();
  ctx.fillStyle='#241821';ctx.fillRect(lx,ly,size,size);
  const sx=cursor[0]-srcSize/2,sy=cursor[1]-srcSize/2;
  const csx=Math.max(0,sx),csy=Math.max(0,sy);
  const cex=Math.min(video.videoWidth,sx+srcSize),cey=Math.min(video.videoHeight,sy+srcSize);
  if(cex>csx&&cey>csy){
    ctx.imageSmoothingEnabled=false;
    ctx.drawImage(video,csx,csy,cex-csx,cey-csy,lx+(csx-sx)*zoom,ly+(csy-sy)*zoom,(cex-csx)*zoom,(cey-csy)*zoom);
  }
  ctx.strokeStyle='rgba(211,242,140,0.94)';ctx.lineWidth=Math.max(1.2,width/800);
  const cGap=Math.max(5,size*0.05);
  ctx.beginPath();
  ctx.moveTo(lx,cy);ctx.lineTo(cx-cGap,cy);ctx.moveTo(cx+cGap,cy);ctx.lineTo(lx+size,cy);
  ctx.moveTo(cx,ly);ctx.lineTo(cx,cy-cGap);ctx.moveTo(cx,cy+cGap);ctx.lineTo(cx,ly+size);
  ctx.stroke();
  ctx.beginPath();ctx.arc(cx,cy,cGap,0,Math.PI*2);ctx.stroke();
  ctx.restore();
  ctx.save();
  ctx.strokeStyle='#ffcb77';ctx.lineWidth=Math.max(2.5,width/420);
  ctx.beginPath();ctx.arc(cx,cy,rad,0,Math.PI*2);ctx.stroke();
  const text=`${label}`;
  const fPx=Math.max(11,Math.round(width/75));
  ctx.font=`600 ${fPx}px sans-serif`;
  const tw=ctx.measureText(text).width+16,th=fPx+10;
  const tx=Math.max(6,Math.min(width-tw-6,cx-tw/2)),ty=ly+size+6;
  ctx.fillStyle='rgba(13,37,30,0.92)';
  if(ctx.roundRect){ctx.beginPath();ctx.roundRect(tx,ty,tw,th,6);ctx.fill();}else{ctx.fillRect(tx,ty,tw,th);}
  ctx.fillStyle='#f5eef1';ctx.textAlign='center';ctx.textBaseline='middle';
  ctx.fillText(text,tx+tw/2,ty+th/2+0.5);
  ctx.restore();
}

function calibrationStatus(points,width,height,court){
  const stepPrompts=['Tap bottom left corner','Tap bottom right corner','Tap top right corner','Tap top left corner'];
  if(points.length<4)return {tone:'muted',text:`Corner ${points.length+1} of 4: ${stepPrompts[points.length]}`};
  if(!isConvexQuad(points))return {tone:'warn',text:'Lines cross — tap Reset and mark corners in order.'};
  if(!width||!height)return {tone:'good',text:'All 4 corners marked!'};
  const nearPx=Math.hypot(points[1][0]-points[0][0],points[1][1]-points[0][1]);
  const farPx=Math.hypot(points[2][0]-points[3][0],points[2][1]-points[3][1]);
  const area=Math.abs(points.reduce((acc,p,i)=>{const n=points[(i+1)%4];return acc+p[0]*n[1]-n[0]*p[1];},0))/2;
  const areaPct=area/(width*height)*100;
  if(nearPx<farPx*0.88)return {tone:'warn',text:'Check corner order — mark bottom two corners first, then top two.'};
  if(areaPct<4)return {tone:'warn',text:'Box looks too small — mark the outside corners of the court.'};
  return {tone:'good',text:'Ready! Check that the blue lines match the court.'};
}

function snapPointToFrame(video,pt){
  if(!video?.videoWidth||!video?.videoHeight)return {pt,snapped:false};
  const r=10,w=r*2+1,cx=Math.round(pt[0]),cy=Math.round(pt[1]);
  const c=snapPointToFrame.c||(snapPointToFrame.c=document.createElement('canvas'));
  c.width=w;c.height=w;
  const x0=Math.max(0,Math.min(video.videoWidth-w,cx-r));
  const y0=Math.max(0,Math.min(video.videoHeight-w,cy-r));
  const ctx=c.getContext('2d',{willReadFrequently:true});
  ctx.drawImage(video,x0,y0,w,w,0,0,w,w);
  const data=ctx.getImageData(0,0,w,w).data;
  const lum=new Float32Array(w*w);
  let mean=0;
  for(let i=0;i<w*w;i++){
    const v=0.299*data[i*4]+0.587*data[i*4+1]+0.114*data[i*4+2];
    lum[i]=v;mean+=v;
  }
  mean/=w*w;
  const score=new Float32Array(w*w);
  let bestIdx=-1,bestScore=0;
  const relX=pt[0]-x0,relY=pt[1]-y0;
  for(let y=2;y<w-2;y++){
    for(let x=2;x<w-2;x++){
      if(Math.hypot(x-relX,y-relY)>8.5)continue;
      const idx=y*w+x;
      const bright=lum[idx]-mean;
      if(bright<10)continue;
      const gx=lum[idx+1]-lum[idx-1];
      const gy=lum[idx+w]-lum[idx-w];
      const gxx=lum[idx+2]-2*lum[idx]+lum[idx-2];
      const gyy=lum[idx+2*w]-2*lum[idx]+lum[idx-2*w];
      const cornerness=Math.min(Math.abs(gx),Math.abs(gy))+0.35*Math.max(0,-gxx-gyy);
      const s=bright*(1+cornerness*0.04);
      score[idx]=s;
      if(s>bestScore){bestScore=s;bestIdx=idx;}
    }
  }
  if(bestIdx<0||bestScore<45)return {pt,snapped:false};
  const bx=bestIdx%w,by=Math.floor(bestIdx/w);
  const sub=(a,b,d)=>{const denom=2*(a-2*b+d);return Math.abs(denom)>1e-4?Math.max(-0.5,Math.min(0.5,(a-d)/denom)):0;};
  const sx=bx+sub(score[bestIdx-1],score[bestIdx],score[bestIdx+1]);
  const sy=by+sub(score[bestIdx-w],score[bestIdx],score[bestIdx+w]);
  return {
    pt:[Math.round(Math.max(0,Math.min(video.videoWidth-1,x0+sx))*10)/10,Math.round(Math.max(0,Math.min(video.videoHeight-1,y0+sy))*10)/10],
    snapped:true,
  };
}

function findLastCalibration(excludeId,targetW,targetH){
  const match=sessions.find(item=>String(item.id)!==String(excludeId)&&Array.isArray(item.calibration?.points)&&item.calibration.points.length===4);
  if(!match)return null;
  const srcW=Number(match.metadata?.width)||targetW||1;
  const srcH=Number(match.metadata?.height)||targetH||1;
  const sx=targetW?targetW/srcW:1,sy=targetH?targetH/srcH:1;
  return match.calibration.points.map(p=>[Math.round(Number(p[0])*sx*10)/10,Math.round(Number(p[1])*sy*10)/10]);
}

async function captureFrameBlob(video){
  const c=document.createElement('canvas');
  c.width=video.videoWidth;c.height=video.videoHeight;
  c.getContext('2d').drawImage(video,0,0,c.width,c.height);
  return new Promise(resolve=>c.toBlob(resolve,'image/jpeg',0.92));
}

async function seekVideoTo(video,time){
  if(!Number.isFinite(time)||Math.abs(video.currentTime-time)<0.05)return;
  await new Promise(resolve=>{
    let done=false;
    const finish=()=>{if(done)return;done=true;video.removeEventListener('seeked',finish);resolve();};
    video.addEventListener('seeked',finish,{once:true});
    video.currentTime=time;
    setTimeout(finish,700);
  });
}

async function autoDetectCorners(video,court,button,applyPoints){
  if(!video?.videoWidth||!video?.videoHeight)return toast('Load a video first.');
  if(button.dataset.busy==='1')return;
  button.dataset.busy='1';
  button.disabled=true;button.textContent='Looking…';
  try{
    const blob=await captureFrameBlob(video);
    if(!blob)throw new Error('Could not capture frame.');
    const form=new FormData();
    form.append('frame',blob,'frame.jpg');
    form.append('court',court||'doubles');
    const res=await api.detectCourt(form);
    if(res?.available&&Array.isArray(res.points)&&res.points.length===4){
      applyPoints(res.points);
      toast('Found the court! Check that the blue lines match.');
    }else{
      toast(res?.reason||'Could not find the court here — tap the 4 corners yourself.');
    }
  }catch(err){
    toast(err.message||'Could not find the court automatically.');
  }finally{
    button.dataset.busy='0';
    button.textContent='Auto-detect';
    button.disabled=!video?.videoWidth;
  }
}

async function refineCornersWithBackend(video,points,court,button,applyPoints){
  if(!video?.videoWidth||!video?.videoHeight||!isConvexQuad(points))return toast('Mark 4 corners first.');
  if(button.dataset.busy==='1')return;
  button.dataset.busy='1';
  button.disabled=true;button.textContent='Lining up…';
  try{
    const blob=await captureFrameBlob(video);
    if(!blob)throw new Error('Could not capture frame.');
    const form=new FormData();
    form.append('frame',blob,'frame.jpg');
    form.append('points',JSON.stringify(points));
    form.append('court',court||'doubles');
    const res=await api.refineCourt(form);
    if(res?.available&&Array.isArray(res.points)&&res.points.length===4){
      applyPoints(res.points);
      toast('Lined up corners to the court!');
    }else{
      toast(res?.reason||'Could not line up corners here — try dragging them.');
    }
  }catch(err){
    toast(err.message||'Could not line up corners.');
  }finally{
    button.dataset.busy='0';
    button.textContent='Snap to lines';
    button.disabled=!video?.videoWidth;
  }
}

function attachPointCalibrator({canvas,video,nudgeEl,stripEl,getCourt,getPoints,setPoints,redraw,onConfirm}){
  let selectedIdx=-1,dragIdx=-1,hoverPt=null,nudgeLoupe=false,step=0.5,zoom=6,showGrid=true,snapOn=true,snapMsg='';
  function hitTest(pt){
    const r=canvas.getBoundingClientRect();
    const tol=(14/Math.max(1,r.width))*canvas.width;
    const pts=getPoints();
    let best=-1,bestDist=tol;
    pts.forEach((p,i)=>{const d=Math.hypot(p[0]-pt[0],p[1]-pt[1]);if(d<=bestDist){best=i;bestDist=d;}});
    return best;
  }
  function nudge(dx,dy){
    const pts=getPoints();
    if(selectedIdx<0||selectedIdx>=pts.length||!canvas.width)return;
    const next=pts.map(p=>[...p]);
    next[selectedIdx]=[
      Math.round(Math.max(0,Math.min(canvas.width-1,next[selectedIdx][0]+dx))*10)/10,
      Math.round(Math.max(0,Math.min(canvas.height-1,next[selectedIdx][1]+dy))*10)/10,
    ];
    nudgeLoupe=true;
    setPoints(next);renderNudge();redraw();
  }
  function renderNudge(){
    if(!nudgeEl)return;
    const pts=getPoints();
    nudgeEl.hidden=!pts.length;
    if(!pts.length){nudgeEl.innerHTML='';return;}
    if(selectedIdx>=pts.length)selectedIdx=pts.length-1;
    if(selectedIdx<0&&pts.length)selectedIdx=0;
    const sel=selectedIdx>=0?pts[selectedIdx]:null;
    const pills=[0,1,2,3].map(i=>`<button type="button" class="nudge-btn ${i===selectedIdx?'active':''}" data-pick="${i}" ${i>=pts.length?'disabled':''}>${i+1}</button>`).join('');
    const arrows=`<button type="button" class="nudge-btn" data-dx="-1" data-dy="0" ${!sel?'disabled':''} aria-label="Move left">◀</button><button type="button" class="nudge-btn" data-dx="0" data-dy="-1" ${!sel?'disabled':''} aria-label="Move up">▲</button><button type="button" class="nudge-btn" data-dx="0" data-dy="1" ${!sel?'disabled':''} aria-label="Move down">▼</button><button type="button" class="nudge-btn" data-dx="1" data-dy="0" ${!sel?'disabled':''} aria-label="Move right">▶</button><button type="button" class="nudge-btn" data-step>${step===0.5?'Small move':'Big move'}</button>`;
    const readout=sel?`${CORNER_LABELS[selectedIdx]}${snapMsg?' · lined up':''}`:'';
    nudgeEl.innerHTML=`<div class="nudge-group"><span>Adjust:</span>${pills}</div><div class="nudge-group">${arrows}</div><span class="nudge-coords">${escape(readout)}</span>`;
    nudgeEl.querySelectorAll('[data-pick]').forEach(b=>b.onclick=()=>{selectedIdx=Number(b.dataset.pick);nudgeLoupe=true;snapMsg='';renderNudge();redraw();});
    nudgeEl.querySelectorAll('[data-dx]').forEach(b=>b.onclick=()=>{snapMsg='';nudge(Number(b.dataset.dx)*step,Number(b.dataset.dy)*step);});
    const stepBtn=nudgeEl.querySelector('[data-step]');
    if(stepBtn)stepBtn.onclick=()=>{step=step===0.5?2:0.5;renderNudge();};
  }
  canvas.onpointerdown=e=>{
    if(!canvas.width)return;
    const rawPt=canvasPointFromEvent(canvas,e);
    hoverPt=rawPt;nudgeLoupe=false;snapMsg='';
    const hit=hitTest(rawPt);
    const pts=getPoints();
    if(hit>=0){
      dragIdx=hit;selectedIdx=hit;
    }else if(pts.length<4){
      const res=snapOn?snapPointToFrame(video,rawPt):{pt:rawPt,snapped:false};
      if(res.snapped)snapMsg=' · snapped';
      const next=[...pts,res.pt];
      setPoints(next);
      dragIdx=next.length-1;selectedIdx=dragIdx;
    }else{
      return;
    }
    canvas.focus({preventScroll:true});
    canvas.setPointerCapture?.(e.pointerId);
    canvas.style.cursor='grabbing';
    renderNudge();redraw();
  };
  canvas.onpointermove=e=>{
    if(!canvas.width)return;
    const pt=canvasPointFromEvent(canvas,e);
    hoverPt=pt;nudgeLoupe=false;
    if(dragIdx>=0){
      snapMsg='';
      const next=getPoints().map((p,i)=>i===dragIdx?pt:[...p]);
      setPoints(next);
      renderNudge();
    }else{
      canvas.style.cursor=hitTest(pt)>=0?'grab':'crosshair';
    }
    redraw();
  };
  const endDrag=e=>{
    if(dragIdx>=0){
      if(snapOn){
        const pts=getPoints();
        const res=snapPointToFrame(video,pts[dragIdx]);
        if(res.snapped){
          setPoints(pts.map((p,i)=>i===dragIdx?res.pt:p));
          snapMsg=' · snapped';
        }
      }
      dragIdx=-1;
      canvas.releasePointerCapture?.(e.pointerId);
      canvas.style.cursor=hoverPt&&hitTest(hoverPt)>=0?'grab':'crosshair';
      renderNudge();redraw();
    }
  };
  canvas.onpointerup=endDrag;
  canvas.onpointercancel=endDrag;
  canvas.onpointerleave=()=>{if(dragIdx<0){hoverPt=null;nudgeLoupe=false;redraw();}};
  canvas.onkeydown=e=>{
    const mult=e.shiftKey?5:step;
    if(e.key==='ArrowLeft'){e.preventDefault();snapMsg='';nudge(-mult,0);}
    else if(e.key==='ArrowRight'){e.preventDefault();snapMsg='';nudge(mult,0);}
    else if(e.key==='ArrowUp'){e.preventDefault();snapMsg='';nudge(0,-mult);}
    else if(e.key==='ArrowDown'){e.preventDefault();snapMsg='';nudge(0,mult);}
    else if(['1','2','3','4'].includes(e.key)){const idx=Number(e.key)-1;if(idx<getPoints().length){e.preventDefault();selectedIdx=idx;nudgeLoupe=true;snapMsg='';renderNudge();redraw();}}
    else if(e.key.toLowerCase()==='s'){e.preventDefault();snapOn=!snapOn;snapMsg='';renderNudge();}
    else if(e.key.toLowerCase()==='g'){e.preventDefault();showGrid=!showGrid;renderNudge();redraw();}
    else if(e.key.toLowerCase()==='z'){e.preventDefault();zoom=zoom===5?8:5;renderNudge();redraw();}
    else if(e.key==='Enter'&&onConfirm){e.preventDefault();onConfirm();}
    else if((e.key==='Backspace'||e.key==='Delete')&&getPoints().length){
      e.preventDefault();snapMsg='';
      const next=getPoints().slice(0,-1);
      setPoints(next);selectedIdx=next.length-1;renderNudge();redraw();
    }
  };
  function renderStrip(){
    if(!stripEl)return;
    const pts=getPoints();
    if(!pts.length||!video?.videoWidth||!video?.videoHeight){stripEl.innerHTML='';return;}
    stripEl.innerHTML=[0,1,2,3].map(i=>{
      const p=pts[i];
      const off=p&&(p[0]<0||p[0]>=video.videoWidth||p[1]<0||p[1]>=video.videoHeight);
      return `<button type="button" class="corner-thumb ${i===selectedIdx?'active':''}" data-strip="${i}" ${!p?'disabled':''}><canvas width="64" height="64" data-strip-canvas="${i}"></canvas><strong>${escape(CORNER_LABELS[i])}</strong><small>${!p?'Not set':off?'Off screen':'Marked'}</small></button>`;
    }).join('');
    stripEl.querySelectorAll('[data-strip]').forEach(b=>b.onclick=()=>{selectedIdx=Number(b.dataset.strip);nudgeLoupe=true;renderNudge();redraw();});
    stripEl.querySelectorAll('[data-strip-canvas]').forEach(c=>{
      const p=pts[Number(c.dataset.stripCanvas)];
      if(!p)return;
      const tCtx=c.getContext('2d'),size=64,srcSize=size/zoom;
      tCtx.fillStyle='#241821';tCtx.fillRect(0,0,size,size);
      const sx=p[0]-srcSize/2,sy=p[1]-srcSize/2;
      const csx=Math.max(0,sx),csy=Math.max(0,sy),cex=Math.min(video.videoWidth,sx+srcSize),cey=Math.min(video.videoHeight,sy+srcSize);
      if(cex>csx&&cey>csy){
        tCtx.imageSmoothingEnabled=false;
        tCtx.drawImage(video,csx,csy,cex-csx,cey-csy,(csx-sx)*zoom,(csy-sy)*zoom,(cex-csx)*zoom,(cey-csy)*zoom);
      }
      tCtx.strokeStyle='rgba(102,232,255,0.92)';tCtx.lineWidth=1;
      tCtx.beginPath();tCtx.moveTo(0,32);tCtx.lineTo(27,32);tCtx.moveTo(37,32);tCtx.lineTo(64,32);tCtx.moveTo(32,0);tCtx.lineTo(32,27);tCtx.moveTo(32,37);tCtx.lineTo(32,64);tCtx.stroke();
    });
  }
  return {
    drawExtras(ctx){
      const pts=getPoints();
      drawCornerOverlay(ctx,canvas.width,canvas.height,pts,selectedIdx,getCourt(),showGrid);
      const loupePt=hoverPt?(dragIdx>=0?pts[dragIdx]:hoverPt):(nudgeLoupe&&selectedIdx>=0&&pts[selectedIdx]?pts[selectedIdx]:null);
      if(loupePt){
        const idx=(dragIdx>=0||!hoverPt)?selectedIdx:Math.min(3,pts.length);
        const label=(dragIdx>=0||!hoverPt)?`${CORNER_LABELS[idx]}`:(pts.length<4?CORNER_LABELS[pts.length]:'Zoom view');
        drawMagnifierLoupe(ctx,video,canvas.width,canvas.height,loupePt,label,zoom);
      }
      if(dragIdx<0)renderStrip();
    },
    sync(){renderNudge();renderStrip();},
    resetSelection(){selectedIdx=-1;dragIdx=-1;nudgeLoupe=false;renderNudge();renderStrip();},
  };
}

function localCalibrate(s){
  if(!file||!videoUrl||activeFileSession!==s.id){toast('Select the original video again using Upload video.');return;}
  $('#detail-dialog').classList.add('calibrating');
  const detailContainer=$('#detail-content');
  const courts=dashboard?.court_types?.length?dashboard.court_types:[{value:'singles',label:'Singles · 5.18 × 13.40 m'},{value:'doubles',label:'Doubles · 6.10 × 13.40 m'}];
  const courtOptions=courts.map(c=>`<option value="${escape(c.value)}" ${c.value===(s.court||'doubles')?'selected':''}>${escape(c.label)}</option>`).join('');
  detailContainer.innerHTML=`<h2>Mark court</h2><p class="muted">Click <strong>Auto-detect</strong>, or tap the 4 court corners: bottom left, bottom right, top right, top left.</p><label class="field">Court size<select id="calibrate-court">${courtOptions}</select></label><div id="detail-cal-stage" class="calibration"><div class="cal-frame"><video id="court-video" aria-label="Video frame for court marking" muted playsinline preload="auto"></video><canvas id="court-canvas" class="overlay" role="img" aria-label="Court corner calibration canvas" tabindex="0"></canvas></div><button type="button" class="fs-exit" data-exit-fs>✕ Exit full screen</button></div><div class="calibration-seek"><label for="court-seek">Video frame</label><input id="court-seek" type="range" min="0" max="0" step="0.1" value="0" disabled><span id="court-seek-time" class="muted">0.0s</span></div><div class="toolbar" style="margin:10px 0"><span id="point-count" class="muted">Corner 1 of 4: Tap bottom left corner</span><button class="outline" id="auto-detect-corners" disabled>Auto-detect</button><button class="outline" id="refine-corners" hidden>Snap to lines</button><button class="outline" id="copy-last-cal" hidden>Use last</button><button class="outline" id="undo-corner" disabled>Undo</button><button class="outline" id="reset-corners">Reset</button><button class="outline" id="detail-cal-fs" disabled>⛶ Full screen</button><button class="primary" id="save-corners" disabled>Save court</button></div><div id="detail-nudge-bar" class="nudge-bar" hidden></div><div id="detail-corner-strip" class="corner-strip"></div><p class="notice">Check that the blue lines match the painted court lines. Click <strong>Snap to lines</strong> if any corner looks slightly off.</p>`;
  const canvas=$('#court-canvas'),ctx=canvas.getContext('2d'),v=$('#court-video'),seek=$('#court-seek'),seekTime=$('#court-seek-time');
  v.src=videoUrl;
  let points=Array.isArray(s.calibration?.points)&&s.calibration.points.length===4?s.calibration.points.map(p=>[Number(p[0]),Number(p[1])]):[];
  let cal;
  function draw(){
    if(canvas.width&&canvas.height){
      ctx.clearRect(0,0,canvas.width,canvas.height);
      cal.drawExtras(ctx);
    }
    const valid=points.length===4&&isConvexQuad(points);
    const status=calibrationStatus(points,canvas.width,canvas.height,$('#calibrate-court')?.value||'doubles');
    $('#point-count').textContent=status.text;
    $('#point-count').className=status.tone==='warn'?'error':status.tone==='good'?'cal-good':'muted';
    if($('#auto-detect-corners'))$('#auto-detect-corners').disabled=!v.videoWidth||$('#auto-detect-corners').dataset.busy==='1';
    if($('#detail-cal-fs'))$('#detail-cal-fs').disabled=!v.videoWidth;
    if($('#refine-corners')){const rb=$('#refine-corners');rb.hidden=!valid||!v.videoWidth;rb.disabled=rb.dataset.busy==='1';}
    if($('#copy-last-cal'))$('#copy-last-cal').hidden=!v.videoWidth||!findLastCalibration(s.id,v.videoWidth,v.videoHeight);
    $('#undo-corner').disabled=!points.length;
    $('#save-corners').disabled=!valid;
  }
  const saveFn=async()=>{
    if(points.length!==4||!isConvexQuad(points))return;
    const calibration={points:points.map(p=>[p[0],p[1]]),...(s.calibration?.target?{target:s.calibration.target}:{})};
    try{await api.update(s.id,{court:$('#calibrate-court').value,calibration});await refreshRemote(false);toast('Court saved! Click Check video to see speed and distance.');detail(s.id);}
    catch(error){toast(error.message);}
  };
  cal=attachPointCalibrator({
    canvas,video:v,nudgeEl:$('#detail-nudge-bar'),stripEl:$('#detail-corner-strip'),
    getCourt:()=>$('#calibrate-court')?.value||'doubles',
    getPoints:()=>points,setPoints:next=>{points=next;},redraw:draw,onConfirm:saveFn,
  });
  cal.sync();
  v.onloadedmetadata=()=>{
    canvas.width=v.videoWidth||1280;canvas.height=v.videoHeight||720;
    if($('#detail-cal-stage'))$('#detail-cal-stage').style.setProperty('--ar',String(canvas.width/canvas.height));
    const dur=Number.isFinite(v.duration)?v.duration:0;
    seek.max=dur.toFixed(1);seek.disabled=dur<=0;
    const initial=Math.min(0.5,dur/2);
    if(initial>0)v.currentTime=initial;
    seek.value=initial.toFixed(1);seekTime.textContent=`${initial.toFixed(1)}s`;
    draw();
  };
  v.onloadeddata=()=>draw();
  v.oncanplay=()=>draw();
  v.onseeked=()=>draw();
  seek.oninput=()=>{const t=Number(seek.value);v.currentTime=t;seekTime.textContent=`${t.toFixed(1)}s`;};
  $('#calibrate-court').onchange=()=>draw();
  $('#auto-detect-corners').onclick=()=>autoDetectCorners(v,$('#calibrate-court').value,$('#auto-detect-corners'),pts=>{points=pts;cal.sync();draw();});
  $('#refine-corners').onclick=()=>refineCornersWithBackend(v,points,$('#calibrate-court').value,$('#refine-corners'),pts=>{points=pts;cal.sync();draw();});
  $('#copy-last-cal').onclick=()=>{const copied=findLastCalibration(s.id,v.videoWidth,v.videoHeight);if(!copied)return toast('No other video has a saved court yet.');points=copied;cal.sync();draw();toast('Copied court from your last video.');};
  $('#undo-corner').onclick=()=>{if(!points.length)return;points.pop();cal.sync();draw();};
  $('#reset-corners').onclick=()=>{points=[];cal.resetSelection();draw();};
  $('#detail-cal-fs').onclick=()=>toggleStageFullscreen($('#detail-cal-stage'),v);
  $('#save-corners').onclick=saveFn;
}

function toggleStageFullscreen(stage,videoEl){
  if(!stage)return;
  if(document.fullscreenElement===stage){document.exitFullscreen?.();return;}
  const vw=videoEl?.videoWidth||videoEl?.width||1280;
  const vh=videoEl?.videoHeight||videoEl?.height||720;
  if(vw&&vh)stage.style.setProperty('--ar',String(vw/vh));
  stage.requestFullscreen?.().catch(()=>{});
}
document.addEventListener('click',e=>{if(e.target?.closest?.('[data-exit-fs]'))document.exitFullscreen?.();});
document.addEventListener('fullscreenchange',()=>{
  const fs=document.fullscreenElement;
  if(fs&&fs.tagName==='VIDEO'){
    const wrap=fs.closest('.live-stage,.calibration');
    if(wrap)document.exitFullscreen?.().then(()=>toggleStageFullscreen(wrap,fs)).catch(()=>{});
  }
});

function downloadsStorageKey(){return `shuttlesense.downloads.${connection.user?.id||'anon'}`;}
function getDownloadedItems(){try{const raw=localStorage.getItem(downloadsStorageKey());const list=raw?JSON.parse(raw):[];return Array.isArray(list)?list:[];}catch{return[];}}
function recordDownload(id,format){const s=sessions.find(x=>String(x.id)===String(id));const name=s?.name||`Session ${id}`;const at=new Date().toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});const next=[{id:String(id),name,format,at},...getDownloadedItems().filter(x=>!(String(x.id)===String(id)&&x.format===format))].slice(0,50);try{localStorage.setItem(downloadsStorageKey(),JSON.stringify(next));}catch{}if(currentPage==='reports')renderLocal();}
function download(data,name,type){const url=URL.createObjectURL(data instanceof Blob?data:new Blob([data],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),3000);}

function openUpload(){if(connection.user&&!connection.user.profile_complete){toast('Complete your personal and contact details first.');go('profile');return;}const courts=dashboard?.court_types||[];$('#court-type').innerHTML=courts.length?courts.map(c=>`<option value="${escape(c.value)}">${escape(c.label)}</option>`).join(''):'<option value="">Unavailable right now</option>';if(($('#court-type')?.value||'doubles')==='singles'){uploadTarget={mode:'both'};uploadPlayer.setPickMode(false);}syncUploadTargetBtn();$('#upload-dialog').classList.toggle('calibrating',Boolean($('#upload-calibration-details')?.open));drawUploadCalibration();$('#upload-dialog').showModal();}document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>{uploadPlayer.stop();detailPlayer?.stop();const d=b.closest('dialog');d.classList.remove('calibrating');d.close();});$('#side-upload').onclick=openUpload;document.querySelectorAll('nav button[data-page]').forEach(b=>b.onclick=()=>go(b.dataset.page));$('#profile').onclick=openAccount;
{
  const navButtons=[...document.querySelectorAll('.sidebar nav button[data-page]')];
  const sidebarNav=document.querySelector('.sidebar nav');
  sidebarNav?.addEventListener('keydown',e=>{
    const idx=navButtons.indexOf(document.activeElement);
    if(idx<0)return;
    let next=-1;
    if(e.key==='ArrowDown')next=(idx+1)%navButtons.length;
    else if(e.key==='ArrowUp')next=(idx-1+navButtons.length)%navButtons.length;
    else if(e.key==='Home')next=0;
    else if(e.key==='End')next=navButtons.length-1;
    if(next>=0){e.preventDefault();navButtons[next].focus();}
  });
  document.addEventListener('keydown',e=>{
    if(e.altKey&&!e.ctrlKey&&!e.metaKey&&/^[1-5]$/.test(e.key)&&connection.user){
      const btn=navButtons[Number(e.key)-1];
      if(btn){e.preventDefault();go(btn.dataset.page);}
    }
  });
  document.querySelector('.skip-link')?.addEventListener('click',e=>{
    e.preventDefault();
    const target=document.body.classList.contains('landing-open')?document.querySelector('#home'):document.body.classList.contains('signed-out')?document.querySelector('#entry-form input'):document.querySelector('#content');
    target?.setAttribute('tabindex','-1');
    target?.focus();
  });
}

function clearUploadVideo() {
  const preview = $('#upload-preview');
  preview.pause();
  preview.onloadedmetadata = preview.onloadeddata = preview.onerror = null;
  preview.oncanplay = preview.onseeked = null;
  preview.removeAttribute('src');
  preview.load();
  if (videoUrl) URL.revokeObjectURL(videoUrl);
  videoUrl = null;
  file = null;
  activeFileSession = null;
  $('#video-file').value = '';
  $('#session-name').value = '';
  $('#file-info').textContent = '';
  $('#upload-preview-wrap').hidden = true;
  $('#upload-stick-controls').hidden = true;
  $('#remove-upload-video').hidden = true;
  uploadTarget = {mode:'both'};
  syncUploadTargetBtn();
  uploadPlayer.stop();
  resetUploadCalibration(true);
}

function selectFile(selected) {
  if (!selected || $('#prepare-button').disabled) return;
  if (!/\.(mp4|mov|avi|webm)$/i.test(selected.name) || selected.size > 500 * 1024 * 1024) {
    toast('Choose MP4, MOV, AVI or WebM up to 500 MB.');
    return;
  }
  clearUploadVideo();
  file = selected;
  const source = URL.createObjectURL(selected);
  videoUrl = source;
  const preview = $('#upload-preview');
  const info = $('#file-info');
  const label = `${selected.name} · ${(selected.size / 1024 / 1024).toFixed(1)} MB`;
  $('#session-name').value = selected.name.replace(/\.[^.]+$/, '');
  $('#remove-upload-video').hidden = false;
  info.textContent = label + ' · Loading preview…';
  preview.onloadedmetadata = () => {
    if (videoUrl !== source) return;
    const duration = Number.isFinite(preview.duration) ? preview.duration : 0;
    const seek = $('#upload-seek');
    seek.max = String(duration);
    seek.disabled = duration <= 0;
    info.textContent = label + ` · ${preview.videoWidth} × ${preview.videoHeight} · ${Math.round(duration)} sec`;
    drawUploadCalibration();
  };
  preview.onloadeddata = () => {
    if (videoUrl !== source) return;
    $('#upload-preview-wrap').hidden = false;
    $('#upload-stick-controls').hidden = false;
    drawUploadCalibration();
    uploadPlayer.redraw();
  };
  preview.onerror = () => {
    if (videoUrl !== source) return;
    $('#upload-preview-wrap').hidden = true;
    $('#upload-stick-controls').hidden = true;
    info.textContent = label + ' · This browser could not play the preview. You can still upload the video for analysis.';
    drawUploadCalibration();
  };
  preview.onseeked = () => drawUploadCalibration();
  uploadPlayer.resetLive();
  preview.preload = 'auto';
  preview.src = source;
  preview.load();
}

$('#remove-upload-video').onclick = () => {
  if (!$('#prepare-button').disabled) clearUploadVideo();
};
$('#drop-zone').onclick = () => $('#video-file').click();
$('#video-file').onchange = event => selectFile(event.target.files[0]);
$('#drop-zone').ondragover = event => event.preventDefault();
$('#drop-zone').ondrop = event => {
  event.preventDefault();
  selectFile(event.dataTransfer.files[0]);
};

let uploadPoints=[];
const uploadCal=attachPointCalibrator({
  canvas:$('#upload-calibration-canvas'),video:$('#upload-preview'),nudgeEl:$('#upload-nudge-bar'),stripEl:$('#upload-corner-strip'),
  getCourt:()=>$('#court-type')?.value||'doubles',
  getPoints:()=>uploadPoints,setPoints:next=>{uploadPoints=next;},redraw:drawUploadCalibration,
});
uploadCal.sync();
function readUploadCorners(){const valid=uploadPoints.length===4;return {any:uploadPoints.length>0,valid,points:valid?uploadPoints:[]};}
function drawUploadCalibration(){const canvas=$('#upload-calibration-canvas'),preview=$('#upload-preview'),placeholder=$('#upload-calibration-placeholder');if(!canvas||!preview)return;const countEl=$('#upload-point-count'),undoEl=$('#upload-undo-corner'),detectEl=$('#upload-auto-detect'),refineEl=$('#upload-refine-corners'),copyEl=$('#upload-copy-last');const court=$('#court-type')?.value||'doubles';const status=calibrationStatus(uploadPoints,preview.videoWidth,preview.videoHeight,court);if(countEl){countEl.textContent=status.text;countEl.className=status.tone==='warn'?'error':status.tone==='good'?'cal-good':'muted';}if(undoEl)undoEl.disabled=!uploadPoints.length;const ready=Boolean(preview.videoWidth&&preview.videoHeight);if(detectEl)detectEl.disabled=!ready||detectEl.dataset.busy==='1';if($('#upload-cal-fs'))$('#upload-cal-fs').disabled=!ready;if(ready&&$('#upload-preview-wrap'))$('#upload-preview-wrap').style.setProperty('--ar',String(preview.videoWidth/preview.videoHeight));if(ready&&$('#upload-cal-stage'))$('#upload-cal-stage').style.setProperty('--ar',String(preview.videoWidth/preview.videoHeight));if(refineEl){refineEl.hidden=!ready||!isConvexQuad(uploadPoints);refineEl.disabled=refineEl.dataset.busy==='1';}if(copyEl)copyEl.hidden=!ready||!findLastCalibration(null,preview.videoWidth,preview.videoHeight);if(placeholder)placeholder.hidden=ready;if(!ready){canvas.hidden=true;return;}canvas.hidden=false;canvas.width=preview.videoWidth;canvas.height=preview.videoHeight;const ctx=canvas.getContext('2d');ctx.drawImage(preview,0,0,canvas.width,canvas.height);uploadCal.drawExtras(ctx);}
function resetUploadCalibration(clearSeek=false){uploadPoints=[];uploadCal.resetSelection();if(clearSeek){if($('#upload-calibration-details'))$('#upload-calibration-details').open=false;if($('#upload-dialog'))$('#upload-dialog').classList.remove('calibrating');if($('#upload-seek')){$('#upload-seek').value='0';$('#upload-seek').max='0';$('#upload-seek').disabled=true;}if($('#upload-seek-time'))$('#upload-seek-time').textContent='0.0s';}drawUploadCalibration();}
if($('#upload-seek'))$('#upload-seek').oninput=()=>{const preview=$('#upload-preview'),t=Number($('#upload-seek').value);if(preview?.src)preview.currentTime=t;if($('#upload-seek-time'))$('#upload-seek-time').textContent=`${t.toFixed(1)}s`;};
if($('#court-type'))$('#court-type').onchange=()=>{if(($('#court-type').value||'doubles')==='singles'){uploadTarget={mode:'both'};uploadPlayer.setPickMode(false);}syncUploadTargetBtn();drawUploadCalibration();};
if($('#upload-auto-detect'))$('#upload-auto-detect').onclick=()=>autoDetectCorners($('#upload-preview'),$('#court-type')?.value||'doubles',$('#upload-auto-detect'),pts=>{uploadPoints=pts;uploadCal.sync();drawUploadCalibration();});
if($('#upload-refine-corners'))$('#upload-refine-corners').onclick=()=>refineCornersWithBackend($('#upload-preview'),uploadPoints,$('#court-type')?.value||'doubles',$('#upload-refine-corners'),pts=>{uploadPoints=pts;uploadCal.sync();drawUploadCalibration();});
if($('#upload-copy-last'))$('#upload-copy-last').onclick=()=>{const preview=$('#upload-preview');const copied=findLastCalibration(null,preview?.videoWidth,preview?.videoHeight);if(!copied)return toast('No other video has a saved court yet.');uploadPoints=copied;uploadCal.sync();drawUploadCalibration();toast('Copied court from your last video.');};
if($('#upload-undo-corner'))$('#upload-undo-corner').onclick=()=>{if(!uploadPoints.length)return;uploadPoints.pop();uploadCal.sync();drawUploadCalibration();};
$('#upload-reset-corners').onclick=()=>resetUploadCalibration(false);
$('#upload-calibration-details').ontoggle=()=>{const open=$('#upload-calibration-details').open;$('#upload-dialog').classList.toggle('calibrating',open);if(open)drawUploadCalibration();};

const liveState={
  running:false,rafId:0,abort:null,court:'doubles',points:[],stickMode:'detail',
  target:{mode:'both'},pickTarget:false,autoFollow:true,players:{},
  targetKp:null,smoothKp:null,trail:[],shuttleTrail:[],angles:{},footSamples:[],speedKmh:0,
  autoTried:false,autoBusy:false,dragIdx:-1,hasImage:false,blankSince:0,
};

function updateLiveCourtStatus(){
  const el=$('#live-court-status');
  if(!el)return;
  el.textContent=liveState.points.length===4?'Court ready':liveState.points.length?`${liveState.points.length}/4 corners`:'Waiting…';
  if($('#live-reset-court'))$('#live-reset-court').disabled=!liveState.points.length;
}

function captureVideoSample(video,maxWidth=0,quality=0.78){
  const vw=video?.videoWidth||0,vh=video?.videoHeight||0;
  if(!vw||!vh)return Promise.resolve({blob:null,hasScene:false});
  const w=maxWidth&&vw>maxWidth?maxWidth:vw;
  const h=Math.max(1,Math.round(vh*(w/vw)));
  const c=captureVideoSample.c||(captureVideoSample.c=document.createElement('canvas'));
  c.width=w;c.height=h;
  const ctx=c.getContext('2d',{willReadFrequently:true});
  ctx.drawImage(video,0,0,w,h);
  const px=ctx.getImageData(0,0,w,h).data;
  let sum=0,sumSq=0,n=0;
  for(let i=0;i<px.length;i+=96){
    const lum=0.299*px[i]+0.587*px[i+1]+0.114*px[i+2];
    sum+=lum;sumSq+=lum*lum;n++;
  }
  const mean=n?sum/n:0;
  const variance=n?sumSq/n-mean*mean:0;
  const hasScene=mean>14&&variance>45;
  return new Promise(resolve=>c.toBlob(blob=>resolve({blob,hasScene}),'image/jpeg',quality));
}

function catmullRom(p0,p1,p2,p3,t){
  const t2=t*t,t3=t2*t;
  return 0.5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t2+(-p0+3*p1-3*p2+p3)*t3);
}

function dampKeypoints(cur,target,dtSec){
  if(!target)return null;
  if(!cur)return JSON.parse(JSON.stringify(target));
  const alpha=1-Math.exp(-32*Math.min(0.08,Math.max(0.004,dtSec)));
  const out={};
  for(const k of Object.keys(target)){
    const t=target[k],c=cur[k];
    if(c&&t[2]>=0.12&&c[2]>=0.12){
      out[k]=[c[0]+(t[0]-c[0])*alpha,c[1]+(t[1]-c[1])*alpha,t[2]];
    }else{
      out[k]=[...t];
    }
  }
  return out;
}

function predictSlotTarget(slot,nowMs){
  const cur=slot?.targetKp;
  if(!cur||!slot.prevKp||!slot.respDtMs||!slot.lastRespMs)return cur;
  const elapsedMs=Math.min(50,Math.max(0,nowMs-slot.lastRespMs));
  const lead=0.55*(elapsedMs/Math.max(25,slot.respDtMs));
  if(lead<=0.02)return cur;
  const out={};
  for(const k of Object.keys(cur)){
    const t=cur[k],p=slot.prevKp[k];
    if(p&&t[2]>=0.15&&p[2]>=0.15){
      const dx=t[0]-p[0],dy=t[1]-p[1];
      if(Math.hypot(dx,dy)<=0.12){
        out[k]=[Math.max(0,Math.min(1,t[0]+dx*lead)),Math.max(0,Math.min(1,t[1]+dy*lead)),t[2]];
        continue;
      }
    }
    out[k]=t;
  }
  return out;
}

async function runLiveAutoCourt(manual=false){
  const v=$('#camera'),btn=$('#live-auto-court');
  if(!v?.videoWidth||liveState.autoBusy)return;
  liveState.autoBusy=true;
  if(btn){btn.disabled=true;btn.textContent='Looking…';}
  try{
    const {blob,hasScene}=await captureVideoSample(v,960);
    if(!blob||(!hasScene&&!manual)){
      if(manual)toast('Wait until camera shows the court clearly.');
      return;
    }
    const form=new FormData();
    form.append('frame',blob,'live-court.jpg');
    form.append('court',liveState.court||'doubles');
    const res=await api.detectCourt(form);
    if(res?.available&&Array.isArray(res.points)&&res.points.length===4){
      liveState.points=res.points.map(([x,y])=>[Math.round(x*(v.videoWidth/Math.min(v.videoWidth,960))*10)/10,Math.round(y*(v.videoHeight/Math.max(1,Math.round(v.videoHeight*(Math.min(v.videoWidth,960)/v.videoWidth))))*10)/10]);
      liveState.autoTried=true;
      updateLiveCourtStatus();
      if(manual)toast('Found the court! Blue lines are live.');
    }else if(manual){
      toast(res?.reason||'Could not see all 4 corners — tap the corners on the video.');
    }
  }catch(err){
    if(manual)toast(err.message||'Could not find the court automatically.');
  }finally{
    liveState.autoBusy=false;
    if(btn){btn.textContent='Find court';btn.disabled=!v?.videoWidth;}
  }
}

const STICK_BONES=[['27','25'],['25','23'],['28','26'],['26','24'],['23','24'],['11','12'],['23','11'],['24','12'],['11','13'],['13','15'],['12','14'],['14','16'],['15','17'],['15','19'],['15','21'],['16','18'],['16','20'],['16','22'],['27','29'],['29','31'],['31','27'],['28','30'],['30','32'],['32','28']];
const STICK_JOINTS=['0', ...Array.from({length:22},(_,i)=>String(i+11))];
const PLAYER_PALETTE={
  1:{stroke:'#fe6d73',joint:'#ffcb77',trail:'rgba(211,242,140,0.72)'},
  2:{stroke:'#ffcb77',joint:'#fe6d73',trail:'rgba(102,232,255,0.72)'},
};

function drawSingleStick(ctx,w,h,{id=1,kp,trail,speedKmh=null,locked=false},detail){
  if(!kp)return;
  const pal=PLAYER_PALETTE[id]||PLAYER_PALETTE[1];
  const pt=jid=>kp[jid]&&kp[jid][2]>=0.12?[kp[jid][0]*w,kp[jid][1]*h]:null;
  if(detail&&Array.isArray(trail)&&trail.length>1){
    ctx.save();
    ctx.strokeStyle=pal.trail;
    ctx.lineWidth=Math.max(3,w/240);
    ctx.lineCap='round';ctx.lineJoin='round';
    ctx.shadowColor=pal.trail;ctx.shadowBlur=6;
    ctx.beginPath();
    ctx.moveTo(trail[0][0]*w,trail[0][1]*h);
    for(let i=1;i<trail.length-1;i++){
      const xc=((trail[i][0]+trail[i+1][0])*0.5)*w;
      const yc=((trail[i][1]+trail[i+1][1])*0.5)*h;
      ctx.quadraticCurveTo(trail[i][0]*w,trail[i][1]*h,xc,yc);
    }
    const lastPt=trail[trail.length-1];
    ctx.lineTo(lastPt[0]*w,lastPt[1]*h);
    ctx.stroke();
    ctx.restore();
  }
  const lAnk=pt('27'),rAnk=pt('28');
  if(lAnk&&rAnk){
    ctx.fillStyle='rgba(0,0,0,0.32)';
    ctx.beginPath();
    ctx.ellipse((lAnk[0]+rAnk[0])/2,(lAnk[1]+rAnk[1])/2+4,Math.max(12,w/45),Math.max(4,w/140),0,0,Math.PI*2);
    ctx.fill();
  }
  ctx.save();
  ctx.lineCap='round';ctx.lineJoin='round';
  ctx.strokeStyle='rgba(13,37,30,0.85)';
  ctx.lineWidth=Math.max(5,w/140);
  for(const [aId,bId] of STICK_BONES){
    const a=pt(aId),b=pt(bId);
    if(!a||!b)continue;
    ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.stroke();
  }
  ctx.strokeStyle=pal.stroke;
  ctx.lineWidth=Math.max(2.6,w/260);
  for(const [aId,bId] of STICK_BONES){
    const a=pt(aId),b=pt(bId);
    if(!a||!b)continue;
    ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.stroke();
  }
  const rawHead=pt('0'),lSh=pt('11'),rSh=pt('12');
  const neck=lSh&&rSh?[(lSh[0]+rSh[0])/2,(lSh[1]+rSh[1])/2]:null;
  const noseVis=kp?.['0']?.[2]??1.0;
  // Stabilize back-view occluded head horizontally above shoulders
  const head=rawHead&&neck&&noseVis<0.72?[rawHead[0]*0.35+neck[0]*0.65,rawHead[1]]:rawHead;
  if(head&&neck){
    ctx.strokeStyle=pal.stroke;
    ctx.beginPath();ctx.moveTo(neck[0],neck[1]);ctx.lineTo(head[0],head[1]);ctx.stroke();
  }
  for(const jid of STICK_JOINTS){
    const j=jid==='0'?head:pt(jid);
    if(!j)continue;
    const isHead=jid==='0';
    ctx.fillStyle=isHead?pal.stroke:pal.joint;
    ctx.beginPath();
    ctx.arc(j[0],j[1],isHead?Math.max(8,w/100):Math.max(3.5,w/230),0,Math.PI*2);
    ctx.fill();
    if(isHead){ctx.strokeStyle='#241821';ctx.lineWidth=2;ctx.stroke();}
  }
  if(detail){
    ctx.strokeStyle='rgba(255,203,119,0.75)';ctx.lineWidth=Math.max(1.8,w/420);
    for(const [aId,bId,cId] of [['11','13','15'],['12','14','16'],['23','25','27'],['24','26','28']]){
      const pa=pt(aId),pb=pt(bId),pc=pt(cId);
      if(!pa||!pb||!pc)continue;
      const ang1=Math.atan2(pa[1]-pb[1],pa[0]-pb[0]),ang2=Math.atan2(pc[1]-pb[1],pc[0]-pb[0]);
      let diff=ang2-ang1;
      while(diff>Math.PI)diff-=Math.PI*2;
      while(diff<-Math.PI)diff+=Math.PI*2;
      ctx.beginPath();ctx.arc(pb[0],pb[1],Math.max(10,w/85),ang1,ang1+diff,diff<0);ctx.stroke();
    }
  }
  if(locked&&head){
    ctx.strokeStyle='#ffcb77';
    ctx.lineWidth=2;
    ctx.beginPath();
    ctx.arc(head[0],head[1],Math.max(13,w/68),0,Math.PI*2);
    ctx.stroke();
  }
  if(detail&&head&&Number.isFinite(speedKmh)){
    const tag=`${speedKmh.toFixed(1)} km/h`;
    const fPx=Math.max(12,Math.round(w/54));
    ctx.font=`600 ${fPx}px sans-serif`;
    const tw=ctx.measureText(tag).width+16,th=fPx+10;
    const tx=Math.max(8,Math.min(w-tw-8,head[0]+14));
    const ty=Math.max(38,head[1]-th);
    ctx.fillStyle='rgba(13,37,30,0.88)';
    if(ctx.roundRect){ctx.beginPath();ctx.roundRect(tx,ty,tw,th,6);ctx.fill();}else{ctx.fillRect(tx,ty,tw,th);}
    ctx.fillStyle=pal.stroke;ctx.textAlign='left';ctx.textBaseline='middle';
    ctx.fillText(tag,tx+8,ty+th/2+0.5);
  }
  ctx.restore();
}

function drawTrackedOverlay(ctx,w,h,{kp,trail,players=[],shuttleTrail=[],activeHit=null,detail=true,kneeDeg=null,speedKmh=null,points=[],court='doubles',dragIdx=-1,hudText='',target=null}){
  if(Array.isArray(points)&&points.length){
    drawCornerOverlay(ctx,w,h,points,dragIdx,court,true);
  }
  const lockedSingle=target?.mode==='single';
  const list=Array.isArray(players)&&players.length?players:(kp?[{id:1,kp,trail,speedKmh}]:[]);
  for(const p of list){
    drawSingleStick(ctx,w,h,{...p,locked:lockedSingle&&p.id===1},detail);
  }
  if(lockedSingle&&Number.isFinite(target.x)&&Number.isFinite(target.y)&&!list.length){
    const tx=target.x*w,ty=target.y*h,r=Math.max(14,w/55);
    ctx.save();
    ctx.strokeStyle='#ffcb77';ctx.lineWidth=2;
    ctx.beginPath();ctx.arc(tx,ty,r,0,Math.PI*2);ctx.stroke();
    ctx.beginPath();ctx.moveTo(tx-r-5,ty);ctx.lineTo(tx+r+5,ty);ctx.moveTo(tx,ty-r-5);ctx.lineTo(tx,ty+r+5);ctx.stroke();
    ctx.restore();
  }
  if(hudText){
    ctx.save();
    const fPx=Math.max(12,Math.round(w/56));
    ctx.font=`600 ${fPx}px sans-serif`;
    const tw=ctx.measureText(hudText).width+18,th=fPx+12;
    ctx.fillStyle='rgba(13,37,30,0.86)';
    if(ctx.roundRect){ctx.beginPath();ctx.roundRect(12,12,tw,th,6);ctx.fill();}else{ctx.fillRect(12,12,tw,th);}
    ctx.fillStyle='#ffcb77';ctx.textAlign='left';ctx.textBaseline='middle';
    ctx.fillText(hudText,21,12+th/2+0.5);
    ctx.restore();
  }
}

function interpolatePoseDict(prevS,cur,nxt,next2S,alpha){
  const kp={};
  const pkp=prevS?.kp||{},ckp=cur?.kp||{},nkp=nxt?.kp||{},n2kp=next2S?.kp||{};
  for(const k of Object.keys(ckp)){
    const cv=ckp[k],nv=nkp[k];
    if(nv&&cv[2]>=0.12&&nv[2]>=0.12){
      const pv=pkp[k],n2v=n2kp[k];
      const p0x=pv&&pv[2]>=0.12?pv[0]:cv[0],p0y=pv&&pv[2]>=0.12?pv[1]:cv[1];
      const p3x=n2v&&n2v[2]>=0.12?n2v[0]:nv[0],p3y=n2v&&n2v[2]>=0.12?n2v[1]:nv[1];
      kp[k]=[Math.max(0,Math.min(1,catmullRom(p0x,cv[0],nv[0],p3x,alpha))),Math.max(0,Math.min(1,catmullRom(p0y,cv[1],nv[1],p3y,alpha))),Math.min(cv[2],nv[2])];
    }else{
      kp[k]=cv;
    }
  }
  const knee=cur.knee!=null&&nxt?.knee!=null?cur.knee+(nxt.knee-cur.knee)*alpha:(alpha<0.5||nxt?.knee==null?cur.knee:nxt.knee);
  const spd=cur.speed_kmh!=null&&nxt?.speed_kmh!=null?cur.speed_kmh+(nxt.speed_kmh-cur.speed_kmh)*alpha:(alpha<0.5||nxt?.speed_kmh==null?cur.speed_kmh:nxt.speed_kmh);
  return {id:cur.id??1,kp,knee,speed_kmh:spd};
}

function interpolateTrackAtTime(track,tSec){
  if(!Array.isArray(track)||!track.length)return null;
  let lo=0,hi=track.length-1;
  while(lo<hi){
    const mid=(lo+hi+1)>>1;
    if(track[mid].t<=tSec)lo=mid;else hi=mid-1;
  }
  const cur=track[lo],nxt=lo+1<track.length?track[lo+1]:null;
  if(Math.abs(cur.t-tSec)>0.45&&(!nxt||Math.abs(nxt.t-tSec)>0.45))return null;
  let sample=cur,interpPlayers=cur.players||null,courtPts=cur.court_pts||null;
  if(nxt&&cur.t<=tSec&&tSec<=nxt.t&&(nxt.t-cur.t)>0&&(nxt.t-cur.t)<=0.55){
    const alpha=(tSec-cur.t)/(nxt.t-cur.t);
    const prevS=lo>0&&(cur.t-track[lo-1].t)<=0.55?track[lo-1]:cur;
    const next2S=lo+2<track.length&&(track[lo+2].t-nxt.t)<=0.55?track[lo+2]:nxt;
    sample=interpolatePoseDict(prevS,cur,nxt,next2S,alpha);
    if(Array.isArray(cur.court_pts)&&cur.court_pts.length===4&&Array.isArray(nxt.court_pts)&&nxt.court_pts.length===4){
      courtPts=cur.court_pts.map((cp,i)=>[cp[0]+(nxt.court_pts[i][0]-cp[0])*alpha,cp[1]+(nxt.court_pts[i][1]-cp[1])*alpha]);
    }
    if(Array.isArray(cur.players)&&cur.players.length){
      const byP=new Map((prevS.players||[]).map(p=>[p.id,p]));
      const byN=new Map((nxt.players||[]).map(p=>[p.id,p]));
      const byN2=new Map((next2S.players||[]).map(p=>[p.id,p]));
      interpPlayers=cur.players.map(pc=>{
        const pn=byN.get(pc.id);
        return pn?interpolatePoseDict(byP.get(pc.id)||pc,pc,pn,byN2.get(pc.id)||pn,alpha):pc;
      });
    }
  }
  const collectTrail=(pid=null)=>{
    const tr=[];
    let prevPt=null,prevT=tSec;
    for(let i=lo;i>=0&&tSec-track[i].t<=1.8;i--){
      if(prevT-track[i].t>0.55)break;
      const entry=pid==null?track[i]:(track[i].players||[]).find(p=>p.id===pid);
      const kp=entry?.kp;
      const lA=kp?.['27'],rA=kp?.['28'];
      let pt=null;
      if(lA&&rA&&lA[2]>=0.15&&rA[2]>=0.15)pt=[(lA[0]+rA[0])/2,(lA[1]+rA[1])/2];
      else if(lA&&lA[2]>=0.25)pt=[lA[0],lA[1]];
      else if(rA&&rA[2]>=0.25)pt=[rA[0],rA[1]];
      if(!pt||pt[0]<=0.015||pt[0]>=0.985||pt[1]<=0.02||pt[1]>=0.985)continue;
      if(prevPt&&Math.hypot(pt[0]-prevPt[0],pt[1]-prevPt[1])>0.09)break;
      tr.push(pt);
      prevPt=pt;
      prevT=track[i].t;
    }
    tr.reverse();
    if(tr.length>=3){
      return tr.map((p,idx)=>idx===0||idx===tr.length-1?p:[
        tr[idx-1][0]*0.25+p[0]*0.5+tr[idx+1][0]*0.25,
        tr[idx-1][1]*0.25+p[1]*0.5+tr[idx+1][1]*0.25,
      ]);
    }
    return tr;
  };
  const players=Array.isArray(interpPlayers)&&interpPlayers.length
    ?interpPlayers.map(p=>({id:p.id,kp:p.kp,kneeDeg:p.knee,speedKmh:p.speed_kmh,trail:collectTrail(p.id)}))
    :[];
  const trail=players.length?players[0].trail:collectTrail(null);
  const shuttleTrail=[];
  let prevS=null,prevST=tSec;
  for(let i=lo;i>=0&&tSec-track[i].t<=0.85;i--){
    if(prevST-track[i].t>0.4)break;
    const sh=track[i].shuttle;
    if(!Array.isArray(sh)||sh.length<2)continue;
    if(prevS&&Math.hypot(sh[0]-prevS[0],sh[1]-prevS[1])>0.26)break;
    shuttleTrail.push([sh[0],sh[1]]);
    prevS=sh;
    prevST=track[i].t;
  }
  shuttleTrail.reverse();
  if(sample?.shuttle&&(!shuttleTrail.length||Math.hypot(sample.shuttle[0]-shuttleTrail[shuttleTrail.length-1][0],sample.shuttle[1]-shuttleTrail[shuttleTrail.length-1][1])<=0.26)){
    shuttleTrail.push([sample.shuttle[0],sample.shuttle[1]]);
  }
  return {kp:sample.kp,kneeDeg:sample.knee,speedKmh:sample.speed_kmh,trail,players,shuttleTrail,courtPts};
}

function pushSmoothTrailPoint(trail,rawX,rawY){
  const last=trail.length?trail[trail.length-1]:null;
  if(last&&Math.hypot(rawX-last[0],rawY-last[1])>0.14)trail.length=0;
  const prev=trail.length?trail[trail.length-1]:null;
  const pt=prev?[prev[0]*0.45+rawX*0.55,prev[1]*0.45+rawY*0.55]:[rawX,rawY];
  trail.push(pt);
  if(trail.length>30)trail.shift();
}

function updateArcSpeedKmh(samples,nowT,footM,prevKmh=0){
  if(!Array.isArray(footM)||!footM.every(Number.isFinite)){samples.length=0;return null;}
  const last=samples.length?samples[samples.length-1]:null;
  if(last&&(nowT<=last[0]||nowT-last[0]>0.3)){samples.length=0;return updateArcSpeedKmh(samples,nowT,footM,0);}
  const fx=last?last[1]*0.45+footM[0]*0.55:footM[0];
  const fy=last?last[2]*0.45+footM[1]*0.55:footM[1];
  samples.push([nowT,fx,fy]);
  while(samples.length&&nowT-samples[0][0]>0.50)samples.shift();
  if(samples.length<2)return null;
  const first=samples[0],cur=samples[samples.length-1];
  const dt=cur[0]-first[0];
  if(dt<0.30)return null;
  // Net displacement speed eliminates step-by-step landmark jitter inflation.
  const netDist=Math.hypot(cur[1]-first[1],cur[2]-first[2]);
  const rawKmh=(netDist/dt)*3.6;
  if(rawKmh>34){samples.length=0;return null;}
  const instKmh=(netDist<0.14||rawKmh<1.2)?0:rawKmh;
  return prevKmh*0.50+instKmh*0.50;
}

function attachTrackedVideoPlayer({video,canvas,getTrack,getPoints,getCourt,getMode,getTarget,onPickTarget,getAutoFollow,onCourtAdjust}){
  if(!video||!canvas)return {redraw(){},stop(){},resetLive(){},setPickMode(){}};
  const st={raf:0,busy:false,abort:null,players:{},shuttleTrail:[],lastT:-1,lastDrawMs:0,missCount:0,pickMode:false,lockPos:null,lockKey:''};
  function draw(nowMs=performance.now()){
    const w=video.videoWidth||0,h=video.videoHeight||0;
    if(!w||!h)return;
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;video.closest('.live-stage')?.style.setProperty('--ar',String(w/h));}
    const ctx=canvas.getContext('2d');
    ctx.clearRect(0,0,w,h);
    const mode=getMode();
    if(mode==='off')return;
    const track=getTrack?.();
    const pts=getPoints?.()||[];
    const court=getCourt?.()||'doubles';
    const target=getTarget?.()||{mode:'both'};
    if(Array.isArray(track)&&track.length){
      const tCur=video.currentTime||0;
      const interp=interpolateTrackAtTime(track,tCur);
      const hitEvents=sessions.find(s=>s.id===activeRemoteId)?.results?.strokes?.events||[];
      const activeHit=hitEvents.find(ev=>Math.abs(ev.t-tCur)<=0.28)||null;
      drawTrackedOverlay(ctx,w,h,{
        kp:interp?.kp||null,trail:interp?.trail||[],players:interp?.players||[],shuttleTrail:interp?.shuttleTrail||[],activeHit,detail:mode==='detail',
        kneeDeg:interp?.kneeDeg,speedKmh:interp?.speedKmh,points:interp?.courtPts||pts,court,target,
        hudText:mode==='detail'?'STICK + TRAIL · ANGLES':'CLEAN STICK',
      });
      return;
    }
    const dtSec=st.lastDrawMs?Math.min(0.06,(nowMs-st.lastDrawMs)/1000):0.016;
    st.lastDrawMs=nowMs;
    const renderPlayers=[];
    for(const p of Object.values(st.players)){
      if(!p.targetKp)continue;
      if(video.paused){
        p.smoothKp=JSON.parse(JSON.stringify(p.targetKp));
      }else{
        p.smoothKp=dampKeypoints(p.smoothKp,predictSlotTarget(p,nowMs),dtSec);
      }
      renderPlayers.push({id:p.id,kp:p.smoothKp,trail:p.trail,kneeDeg:p.kneeDeg,speedKmh:p.speedKmh});
    }
    drawTrackedOverlay(ctx,w,h,{
      players:renderPlayers,shuttleTrail:st.shuttleTrail,detail:mode==='detail',points:pts,court,target,
      hudText:st.pickMode?'TAP PLAYER TO LOCK':'',
    });
  }
  async function probeOneFrame(){
    if(st.busy||getMode()==='off')return;
    const track=getTrack?.();
    if(Array.isArray(track)&&track.length)return;
    if(!video.videoWidth||video.readyState<2)return;
    st.busy=true;
    try{
      const maxW=384;
      const {blob,hasScene}=await captureVideoSample(video,maxW,0.70);
      if(!blob||!hasScene)return;
      const form=new FormData();
      form.append('frame',blob,'frame.jpg');
      const court=getCourt?.()||'doubles';
      form.append('court',court);
      const pts=getPoints?.()||[];
      const scale=video.videoWidth?Math.min(1,maxW/video.videoWidth):1;
      if(pts.length===4&&video.videoWidth){
        form.append('points',JSON.stringify(pts.map(([x,y])=>[Math.round(x*scale*10)/10,Math.round(y*scale*10)/10])));
      }
      if(getAutoFollow?.()){
        form.append('auto_court','1');
      }
      const target=getTarget?.()||{mode:'both'};
      const tKey=target.mode==='single'?`${target.x},${target.y}`:'both';
      if(tKey!==st.lockKey){st.lockKey=tKey;st.lockPos=target.mode==='single'?{x:target.x,y:target.y,area:null,missed:0}:null;}
      if(target.mode==='single'){
        form.append('target',JSON.stringify({mode:'single',x:st.lockPos?.x??target.x,y:st.lockPos?.y??target.y,area:st.lockPos?.area??null,missed:st.lockPos?.missed??0}));
      }else if(court==='doubles'){
        form.append('target',JSON.stringify({mode:'both',slots:[st.players[1]?.center||null,st.players[2]?.center||null]}));
      }
      st.abort=new AbortController();
      const res=await api.detectPose(form,st.abort.signal);
      if(getAutoFollow?.()&&Array.isArray(res?.court_points)&&res.court_points.length===4&&scale>0){
        const invScale=1/scale;
        onCourtAdjust?.(res.court_points.map(([x,y])=>[Math.round(x*invScale*10)/10,Math.round(y*invScale*10)/10]));
      }
      if(res?.shuttle&&Array.isArray(res.shuttle)){
        const lastSh=st.shuttleTrail.length?st.shuttleTrail[st.shuttleTrail.length-1]:null;
        if(lastSh&&Math.hypot(res.shuttle[0]-lastSh[0],res.shuttle[1]-lastSh[1])>0.26)st.shuttleTrail.length=0;
        st.shuttleTrail.push([res.shuttle[0],res.shuttle[1]]);
        if(st.shuttleTrail.length>14)st.shuttleTrail.shift();
      }else if(st.shuttleTrail.length){
        st.shuttleTrail.shift();
      }
      const list=Array.isArray(res?.players)&&res.players.length?res.players:(res?.detected&&res.keypoints?[{id:1,keypoints:res.keypoints,angles:res.angles,foot_m:res.foot_m}]:[]);
      if(res?.detected&&list.length){
        st.missCount=0;
        const seenIds=new Set();
        const vidT=video.currentTime||0;
        const respMs=performance.now();
        if(Math.abs(vidT-st.lastT)>2.0){for(const p of Object.values(st.players)){p.trail=[];p.footSamples=[];}}
        st.lastT=vidT;
        for(const item of list){
          const pid=item.id??1;
          seenIds.add(pid);
          const slot=st.players[pid]||(st.players[pid]={id:pid,targetKp:null,prevKp:null,smoothKp:null,trail:[],kneeDeg:null,speedKmh:null,footSamples:[],center:null,lastRespMs:0,respDtMs:50});
          slot.prevKp=slot.targetKp;
          slot.respDtMs=slot.lastRespMs?Math.min(180,Math.max(25,respMs-slot.lastRespMs)):50;
          slot.lastRespMs=respMs;
          slot.targetKp=item.keypoints;
          if(item.center){
            slot.center=item.center;
            if(target.mode==='single'&&pid===1)st.lockPos={x:item.center[0],y:item.center[1],area:item.area??st.lockPos?.area??null,missed:0};
          }
          if(video.paused)slot.smoothKp=JSON.parse(JSON.stringify(item.keypoints));
          const kVals=[item.angles?.left_knee,item.angles?.right_knee].filter(Number.isFinite);
          slot.kneeDeg=kVals.length?Math.round(Math.min(...kVals)):null;
          const lA=item.keypoints['27'],rA=item.keypoints['28'];
          if(lA&&rA&&lA[2]>=0.15&&rA[2]>=0.15)pushSmoothTrailPoint(slot.trail,(lA[0]+rA[0])/2,(lA[1]+rA[1])/2);
          slot.speedKmh=updateArcSpeedKmh(slot.footSamples,vidT,item.foot_m,slot.speedKmh||0);
        }
        for(const pidStr of Object.keys(st.players)){
          if(!seenIds.has(Number(pidStr)))delete st.players[pidStr];
        }
      }else{
        st.missCount++;
        if(res?.locked&&st.lockPos)st.lockPos.missed=(st.lockPos.missed||0)+1;
        if(res?.locked||st.missCount>=10){st.players={};}
      }
      draw();
    }catch{}
    finally{st.busy=false;}
  }
  canvas.onclick=e=>{
    if(!st.pickMode)return;
    const r=canvas.getBoundingClientRect();
    if(!r.width||!r.height)return;
    const x=Math.max(0,Math.min(1,(e.clientX-r.left)/r.width));
    const y=Math.max(0,Math.min(1,(e.clientY-r.top)/r.height));
    st.pickMode=false;
    canvas.classList.add('pass-through');
    canvas.style.cursor='';
    onPickTarget?.({mode:'single',x:Math.round(x*10000)/10000,y:Math.round(y*10000)/10000});
  };
  function tick(nowMs){
    draw(nowMs);
    if(!video.paused&&!video.ended){
      probeOneFrame();
      st.raf=requestAnimationFrame(tick);
    }else{st.raf=0;}
  }
  video.addEventListener('play',()=>{if(!st.raf)st.raf=requestAnimationFrame(tick);});
  video.addEventListener('pause',()=>{probeOneFrame();draw();});
  video.addEventListener('seeked',()=>{for(const p of Object.values(st.players)){p.trail=[];p.footSamples=[];p.smoothKp=null;}probeOneFrame();draw();});
  video.addEventListener('loadeddata',()=>{draw();probeOneFrame();});
  return {
    redraw:draw,
    setPickMode(active){
      st.pickMode=Boolean(active);
      canvas.classList.toggle('pass-through',!st.pickMode);
      canvas.style.cursor=st.pickMode?'crosshair':'';
      draw();
    },
    resetLive(){st.players={};st.lockPos=null;st.lockKey='';draw();},
    stop(){st.pickMode=false;canvas.classList.add('pass-through');canvas.style.cursor='';if(st.raf){cancelAnimationFrame(st.raf);st.raf=0;}try{st.abort?.abort();}catch{}},
  };
}

let uploadStickMode='detail',uploadTarget={mode:'both'};
const syncUploadTargetBtn=()=>{
  const btn=$('[data-upload-target-toggle]');
  if(!btn)return;
  const isDoubles=($('#court-type')?.value||'doubles')==='doubles';
  btn.hidden=!isDoubles;
  if(!isDoubles){uploadTarget={mode:'both'};}
  const locked=uploadTarget?.mode==='single';
  btn.classList.toggle('active',locked);
  btn.textContent=locked?'1 player locked · Show all':'Pick 1 player';
};
const uploadPlayer=attachTrackedVideoPlayer({
  video:$('#upload-preview'),
  canvas:$('#upload-preview-overlay'),
  getTrack:()=>null,
  getPoints:()=>uploadPoints,
  getCourt:()=>$('#court-type')?.value||'doubles',
  getMode:()=>uploadStickMode,
  getTarget:()=>uploadTarget,
  getAutoFollow:()=>true,
  onCourtAdjust:next=>{uploadPoints=next;uploadCal.sync();drawUploadCalibration();},
  onPickTarget:next=>{
    uploadTarget=next;
    uploadPlayer.resetLive();
    syncUploadTargetBtn();
    toast('Locked onto chosen player.');
    uploadPlayer.redraw();
  },
});
document.querySelectorAll('[data-upload-stick]').forEach(b=>b.onclick=()=>{
  uploadStickMode=b.dataset.uploadStick;
  document.querySelectorAll('[data-upload-stick]').forEach(btn=>btn.classList.toggle('active',btn===b));
  uploadPlayer.redraw();
});
if($('[data-upload-target-toggle]'))$('[data-upload-target-toggle]').onclick=()=>{
  if(uploadTarget?.mode==='single'){
    uploadTarget={mode:'both'};uploadPlayer.setPickMode(false);uploadPlayer.resetLive();
    toast('Showing all players.');
  }else{
    uploadPlayer.setPickMode(true);
    toast('Tap the player on video to follow.');
  }
  syncUploadTargetBtn();
};
document.querySelectorAll('[data-upload-fs]').forEach(b=>b.onclick=()=>toggleStageFullscreen($('#upload-preview-wrap'),$('#upload-preview')));
if($('#upload-cal-fs'))$('#upload-cal-fs').onclick=()=>toggleStageFullscreen($('#upload-cal-stage'),$('#upload-preview'));

function drawLiveOverlayFrame(nowMs=performance.now()){
  const canvas=$('#live-overlay'),v=$('#camera');
  if(!canvas||!v||!liveState.running)return;
  const w=v.videoWidth||0,h=v.videoHeight||0;
  if(!w||!h)return;
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  const ctx=canvas.getContext('2d');
  ctx.clearRect(0,0,w,h);

  const dtSec=liveState.lastDrawMs?Math.min(0.08,(nowMs-liveState.lastDrawMs)/1000):0.016;
  liveState.lastDrawMs=nowMs;
  const renderPlayers=[];
  if(liveState.stickMode!=='off'){
    for(const p of Object.values(liveState.players)){
      if(!p.targetKp)continue;
      p.smoothKp=dampKeypoints(p.smoothKp,predictSlotTarget(p,nowMs),dtSec);
      renderPlayers.push({id:p.id,kp:p.smoothKp,trail:p.trail,kneeDeg:p.kneeDeg,speedKmh:liveState.points.length===4?p.speedKmh:null});
    }
  }
  const hudText=liveState.pickTarget?'TAP PLAYER TO LOCK':'';
  drawTrackedOverlay(ctx,w,h,{
    players:renderPlayers,
    shuttleTrail:liveState.stickMode!=='off'?liveState.shuttleTrail:[],
    detail:liveState.stickMode==='detail',
    points:liveState.points,
    court:liveState.court,
    dragIdx:liveState.dragIdx,
    target:liveState.target,
    hudText,
  });
}

function attachLiveOverlayEvents(){
  const canvas=$('#live-overlay');
  if(!canvas||canvas.dataset.wired==='1')return;
  canvas.dataset.wired='1';
  const hit=pt=>{
    const r=canvas.getBoundingClientRect();
    const tol=Math.max(16,canvas.width/Math.max(1,r.width)*18);
    let best=-1,bestD=tol;
    liveState.points.forEach(([x,y],i)=>{const d=Math.hypot(x-pt[0],y-pt[1]);if(d<bestD){bestD=d;best=i;}});
    return best;
  };
  canvas.onpointerdown=e=>{
    if(!canvas.width)return;
    const pt=canvasPointFromEvent(canvas,e);
    if(liveState.pickTarget){
      const r=canvas.getBoundingClientRect();
      const nx=Math.max(0,Math.min(1,(e.clientX-r.left)/Math.max(1,r.width)));
      const ny=Math.max(0,Math.min(1,(e.clientY-r.top)/Math.max(1,r.height)));
      liveState.target={mode:'single',x:Math.round(nx*10000)/10000,y:Math.round(ny*10000)/10000};
      liveState.pickTarget=false;
      liveState.players={};
      const btn=$('[data-live-target-toggle]');
      if(btn){btn.classList.add('active');btn.textContent='1 player locked · Show all';}
      toast('Locked onto selected player!');
      return;
    }
    const idx=hit(pt);
    if(idx>=0){liveState.dragIdx=idx;}
    else if(liveState.points.length<4){liveState.points.push(pt);liveState.dragIdx=liveState.points.length-1;updateLiveCourtStatus();}
    else return;
    canvas.setPointerCapture?.(e.pointerId);
  };
  canvas.onpointermove=e=>{
    if(liveState.dragIdx>=0){liveState.points[liveState.dragIdx]=canvasPointFromEvent(canvas,e);}
  };
  const stopDrag=e=>{if(liveState.dragIdx>=0){liveState.dragIdx=-1;canvas.releasePointerCapture?.(e.pointerId);}};
  canvas.onpointerup=stopDrag;canvas.onpointercancel=stopDrag;
}

async function pollLiveTracking(){
  while(liveState.running){
    const v=$('#camera');
    if(!v||!stream){await new Promise(r=>setTimeout(r,150));continue;}
    if(!v.videoWidth||v.readyState<2){await new Promise(r=>setTimeout(r,150));continue;}
    const t0=performance.now();
    try{
      const maxW=384;
      const {blob,hasScene}=await captureVideoSample(v,maxW,0.70);
      if(!hasScene){
        if(!liveState.blankSince)liveState.blankSince=Date.now();
        else if(Date.now()-liveState.blankSince>3500&&$('#camera-status')&&!timer){
          $('#camera-status').textContent='Camera is buffering frames — try picking another camera in the dropdown above, or unlock your phone.';
        }
        await new Promise(r=>setTimeout(r,200));
        continue;
      }
      liveState.blankSince=0;
      if(!liveState.autoTried&&liveState.points.length===0&&!liveState.autoBusy){
        liveState.autoTried=true;
        runLiveAutoCourt(false);
      }
      if((liveState.stickMode!=='off'||liveState.autoFollow)&&blob){
        const form=new FormData();
        form.append('frame',blob,'live.jpg');
        form.append('court',liveState.court||'doubles');
        const scale=v.videoWidth?Math.min(1,maxW/v.videoWidth):1;
        if(liveState.points.length===4&&v.videoWidth){
          form.append('points',JSON.stringify(liveState.points.map(([x,y])=>[Math.round(x*scale*10)/10,Math.round(y*scale*10)/10])));
        }
        if(liveState.autoFollow&&liveState.dragIdx<0){
          form.append('auto_court','1');
        }
        if(liveState.target?.mode==='single'){
          form.append('target',JSON.stringify(liveState.target));
        }else if(liveState.court==='doubles'){
          form.append('target',JSON.stringify({mode:'both',slots:[liveState.players[1]?.center||null,liveState.players[2]?.center||null]}));
        }
        liveState.abort=new AbortController();
        const res=await api.detectPose(form,liveState.abort.signal);
        if(!liveState.running)break;
        if(liveState.autoFollow&&liveState.dragIdx<0&&Array.isArray(res?.court_points)&&res.court_points.length===4&&scale>0){
          const invScale=1/scale;
          liveState.points=res.court_points.map(([x,y])=>[Math.round(x*invScale*10)/10,Math.round(y*invScale*10)/10]);
          updateLiveCourtStatus();
        }
        if(res?.shuttle&&Array.isArray(res.shuttle)){
          const lastSh=liveState.shuttleTrail.length?liveState.shuttleTrail[liveState.shuttleTrail.length-1]:null;
          if(lastSh&&Math.hypot(res.shuttle[0]-lastSh[0],res.shuttle[1]-lastSh[1])>0.26)liveState.shuttleTrail.length=0;
          liveState.shuttleTrail.push([res.shuttle[0],res.shuttle[1]]);
          if(liveState.shuttleTrail.length>14)liveState.shuttleTrail.shift();
        }else if(liveState.shuttleTrail.length){
          liveState.shuttleTrail.shift();
        }
        const list=Array.isArray(res?.players)&&res.players.length?res.players:(res?.detected&&res.keypoints?[{id:1,keypoints:res.keypoints,angles:res.angles,foot_m:res.foot_m}]:[]);
        if(res?.detected&&list.length){
          liveState.missCount=0;
          const seenIds=new Set();
          const nowT=Date.now()/1000;
          const respMs=performance.now();
          for(const item of list){
            const pid=item.id??1;
            seenIds.add(pid);
            const slot=liveState.players[pid]||(liveState.players[pid]={id:pid,targetKp:null,prevKp:null,smoothKp:null,trail:[],kneeDeg:null,speedKmh:0,footSamples:[],center:null,lastRespMs:0,respDtMs:50});
            slot.prevKp=slot.targetKp;
            slot.respDtMs=slot.lastRespMs?Math.min(180,Math.max(25,respMs-slot.lastRespMs)):50;
            slot.lastRespMs=respMs;
            slot.targetKp=item.keypoints;
            if(item.center){
              slot.center=item.center;
              if(liveState.target?.mode==='single'&&pid===1)liveState.target={mode:'single',x:item.center[0],y:item.center[1],area:item.area??liveState.target.area??null,missed:0};
            }
            const kVals=[item.angles?.left_knee,item.angles?.right_knee].filter(Number.isFinite);
            slot.kneeDeg=kVals.length?Math.round(Math.min(...kVals)):null;
            const lA=item.keypoints['27'],rA=item.keypoints['28'];
            if(lA&&rA&&lA[2]>=0.15&&rA[2]>=0.15)pushSmoothTrailPoint(slot.trail,(lA[0]+rA[0])/2,(lA[1]+rA[1])/2);
            slot.speedKmh=updateArcSpeedKmh(slot.footSamples,nowT,item.foot_m,slot.speedKmh||0);
          }
          for(const pidStr of Object.keys(liveState.players)){
            if(!seenIds.has(Number(pidStr)))delete liveState.players[pidStr];
          }
          const p1=liveState.players[1]||Object.values(liveState.players)[0];
          if($('#live-knee-info'))$('#live-knee-info').textContent=p1?.kneeDeg!=null?`${p1.kneeDeg}°`:'—';
          if($('#live-speed-info'))$('#live-speed-info').textContent=liveState.points.length===4?`${Number.isFinite(p1?.speedKmh)?p1.speedKmh.toFixed(1)+' km/h':'—'}`:'Mark court';
        }else{
          liveState.missCount=(liveState.missCount||0)+1;
          if(liveState.missCount>=(res?.locked?4:10)){
            liveState.players={};
            if($('#live-knee-info'))$('#live-knee-info').textContent='—';
            if($('#live-speed-info'))$('#live-speed-info').textContent='—';
          }
        }
      }
    }catch{}
    const elapsedMs=performance.now()-t0;
    await new Promise(r=>setTimeout(r,Math.max(20,80-elapsedMs)));
  }
}

function startLiveLoops(){
  if(liveState.running)return;
  liveState.running=true;
  liveState.autoTried=false;
  liveState.blankSince=0;
  attachLiveOverlayEvents();
  const step=(nowMs)=>{
    if(!liveState.running)return;
    drawLiveOverlayFrame(nowMs);
    liveState.rafId=requestAnimationFrame(step);
  };
  liveState.rafId=requestAnimationFrame(step);
  pollLiveTracking();
}

function stopLiveLoops(){
  liveState.running=false;
  if(liveState.rafId){cancelAnimationFrame(liveState.rafId);liveState.rafId=0;}
  try{liveState.abort?.abort();}catch{}
  liveState.abort=null;
  liveState.players={};liveState.targetKp=null;liveState.smoothKp=null;liveState.trail=[];liveState.footSamples=[];liveState.speedKmh=0;
}

async function connectCamera(switchFacing=false){if(timer)return toast('Stop the active session before changing cameras.');if(!navigator.mediaDevices?.getUserMedia)return toast('Camera capture needs localhost or HTTPS and a supported browser.');cleanupCamera();try{connectCamera.rear=switchFacing?!connectCamera.rear:connectCamera.rear;const height=Number($('#resolution').value);let device=$('#camera-device').value;if(!device&&!switchFacing&&navigator.mediaDevices.enumerateDevices){const pre=await navigator.mediaDevices.enumerateDevices().catch(()=>[]);const cams=pre.filter(d=>d.kind==='videoinput');const real=cams.find(d=>d.label&&!/virtual|phone link/i.test(d.label));if(real)device=real.deviceId;}stream=await navigator.mediaDevices.getUserMedia({video:{height:{ideal:height},frameRate:{ideal:30},...(device&&!switchFacing?{deviceId:{exact:device}}:{facingMode:connectCamera.rear?'environment':'user'})},audio:false});const cam=$('#camera');cam.srcObject=stream;await cam.play().catch(()=>{});if($('#live-stage'))$('#live-stage').hidden=false;$('#camera-placeholder').hidden=true;const settings=stream.getVideoTracks()[0].getSettings();$('#capture-info').textContent=`${settings.width||'—'} × ${settings.height||'—'}`;$('#camera-status').textContent='Camera is on! Detecting court & tracking player…';if($('#live-auto-court'))$('#live-auto-court').disabled=false;if($('#live-fullscreen'))$('#live-fullscreen').disabled=false;if(settings.width&&settings.height&&$('#live-stage'))$('#live-stage').style.setProperty('--ar',String(settings.width/settings.height));updateLiveCourtStatus();startLiveLoops();const devices=await navigator.mediaDevices.enumerateDevices();$('#camera-device').innerHTML=devices.filter(d=>d.kind==='videoinput').map(d=>`<option value="${escape(d.deviceId)}" ${d.deviceId===settings.deviceId?'selected':''}>${escape(d.label||'Camera')}</option>`).join('');stream.getVideoTracks()[0].onended=()=>{$('#camera-status').textContent='Camera disconnected. Reconnect to continue.';stopLiveLoops();if(timer)stopLive();};}catch(e){$('#camera-status').textContent=`Camera unavailable: ${e.name==='NotAllowedError'?'Permission denied. Allow camera access in browser settings.':e.message}`;}}

function cleanupCamera(){stopLiveLoops();if(timer){clearInterval(timer);timer=null;}if(stream){stream.getTracks().forEach(t=>t.stop());stream=null;}}function startLive(){if(!stream)return toast('Connect a camera first.');if(timer)return;elapsed=0;paused=false;recording=[];if($('#record-consent').checked){if(!window.MediaRecorder)return toast('Recording is unavailable in this browser.');recorder=new MediaRecorder(stream);recorder.ondataavailable=e=>{if(e.data.size)recording.push(e.data);};recorder.onstop=()=>saveLiveRecording();recorder.start(1000);}timer=setInterval(()=>{if(!paused){elapsed++;$('#live-time').textContent=`${String(Math.floor(elapsed/60)).padStart(2,'0')}:${String(elapsed%60).padStart(2,'0')}`;}},1000);$('#start-live').disabled=true;$('#pause-live').disabled=false;$('#stop-live').disabled=false;$('#camera-status').textContent='Recording… Click Stop & save when you finish.';}function pauseLive(){paused=!paused;if(recorder?.state==='recording'&&paused)recorder.pause();else if(recorder?.state==='paused'&&!paused)recorder.resume();$('#pause-live').textContent=paused?'Resume':'Pause';}function stopLive(){

  clearInterval(timer);timer=null;const captured=recorder&&recorder.state!=='inactive';

  if(captured){$('#camera-status').textContent='Saving your video…';$('#start-live').disabled=true;recorder.stop();}else{$('#camera-status').textContent='Camera stopped. No video was saved.';$('#start-live').disabled=false;}

  $('#pause-live').disabled=true;$('#stop-live').disabled=true;

}

async function saveLiveRecording(){

  const type=recorder.mimeType,blob=new Blob(recording,{type});recording=[];const extension=type.includes('mp4')?'mp4':'webm';

  try{const form=new FormData();form.append('name','Live practice recording');form.append('recording',blob,'practice.'+extension);form.append('court',liveState.court||'doubles');form.append('player_id','1');const liveCal={...(liveState.points.length===4?{points:liveState.points}:{}),...(liveState.target?.mode==='single'?{target:liveState.target}:{})};if(Object.keys(liveCal).length)form.append('calibration',JSON.stringify(liveCal));await api.create(form);await refreshRemote(false);$('#camera-status').textContent='Video saved! Open My videos to check it.';toast('Video saved!');}

  catch(error){$('#camera-status').textContent=error.message+' No saved session is being reported.';download(blob,'unsaved-practice.'+extension,type);toast('Upload failed. A local backup was downloaded.');}

  finally{if($('#start-live'))$('#start-live').disabled=false;}

}

window.addEventListener('beforeunload',cleanupCamera);render();initializeConnection();



function render(){

  if(!connection.user){showAuthScreen({connection,onAuthenticate:authenticateEntry});return;}

  document.body.classList.remove('signed-out');

  if(!connection.user.profile_complete)page='profile';

  renderLocal();

  const profile=$('#profile');

  if(profile){
    profile.innerHTML=`<b>${escape(userLabel().slice(0,2).toUpperCase())}</b><span>${escape(connection.user?userLabel():'Sign in')}<small>${escape(connection.user?.role||'Connect your account')}</small></span><span aria-hidden="true">⚙</span>`;
    profile.classList.toggle('active',page==='profile');
  }

  if(page==='profile'){

    $('#page-label').textContent='Profile';

    renderProfile({user:connection.user,onSave:saveProfile,onLogout:logoutProfile});return;

  }

  if(connection.user&&page==='overview'){

    $('#content').innerHTML=dashboardOverview();

    bind();

  }

  if(page==='sessions'){

    const select=$('#session-filter');

    const niceLabels={uploaded:'Ready to check',queued:'Waiting',processing:'Checking',completed:'Done',failed:'Failed',cancelled:'Stopped'};
    if(connection.user){const statuses=dashboard?.session_statuses||[];select.innerHTML='<option value="all">All videos</option>'+statuses.map(s=>`<option value="${escape(s)}">${escape(niceLabels[s]||s)}</option>`).join('');}

    if(!sessions.length)$('#session-results').innerHTML='<p class="empty">No videos yet. Click Upload video to begin.</p>';

    const toolbar=$('.toolbar');const refresh=document.createElement('button');refresh.className='outline';refresh.textContent='Refresh';refresh.onclick=()=>refreshRemote().catch(e=>toast(e.message));toolbar.append(refresh);

  }

}



async function initializeConnection(){

  try{await identify();if(connection.user){await refreshRemote(false);checkDueReminders();}}

  catch{}finally{render();}

  setInterval(checkDueReminders,30000);

  let pollingJobs=false;
  setInterval(async()=>{
    if(pollingJobs||!connection.user||document.hidden||!sessions.some(s=>s.remote&&['queued','processing'].includes(s.status)))return;
    pollingJobs=true;
    const user=connection.user;
    const previous=sessions;
    try {
      const [rows,summary]=await Promise.all([loadSessions(),api.dashboard()]);
      if(connection.user!==user||sessions!==previous)return;
      sessions=rows;
      dashboard=summary;
      updateVisibleJobProgress(previous);
    }catch{}finally{pollingJobs=false;}

  },1200);

}

function updateVisibleJobProgress(previous){
  const before=new Map(previous.map(session=>[session.id,session]));
  const after=new Map(sessions.map(session=>[session.id,session]));
  const updates=new Map();
  for(const button of document.querySelectorAll('#content .sessions-table [data-session]')){
    const old=before.get(button.dataset.session);
    const current=after.get(button.dataset.session);
    if(!old||!current||(old.status===current.status&&old.progress===current.progress))continue;
    if(!updates.has(current.id)){
      const template=document.createElement('template');
      template.innerHTML=table([current]);
      updates.set(current.id,template.content.querySelector('tbody tr'));
    }
    const row=button.closest('tr');
    const updated=updates.get(current.id);
    for(let index=1;index<=4;index++){
      if(row.cells[index].innerHTML!==updated.cells[index].innerHTML){
        row.cells[index].innerHTML=updated.cells[index].innerHTML;
      }
    }
  }
  const counts=[dashboard?.recordings,dashboard?.completed,dashboard?.active];
  document.querySelectorAll('.dash-stats .dash-stat strong').forEach((node,index)=>{
    if(index<counts.length&&node.textContent!==String(counts[index]??'—'))node.textContent=counts[index]??'—';
  });
  if(activeRemoteId&&$('#detail-dialog').open)updateJobStatus();
}

async function refreshRemote(redraw=true){

  if(!connection.user)throw Error('Sign in to load your sessions.');

  try{const [rows,summary,goalRows]=await Promise.all([loadSessions(),api.dashboard(),api.goals()]);sessions=rows;dashboard=summary;goals=goalRows;connection.sessionsLoaded=true;connection.available=true;connection.error='';}catch(error){sessions=[];goals=[];dashboard=null;connection.sessionsLoaded=false;connection.available=false;connection.error=error.message;if(error.status===401)connection.user=null;if(redraw&&page!=='live'&&page!=='profile')render();throw error;}

  if(redraw&&page!=='live')render();return sessions;

}

function openAccount(){if(!connection.user){render();return;}go('profile');}

async function saveProfile(values){

  const wasIncomplete=!connection.user?.profile_complete;

  const result=await api.updateProfile(values);connection.user=result.user;

  if(wasIncomplete&&connection.user?.profile_complete){page='overview';render();toast(result.detail);return;}

  render();toast(result.detail);

}

async function logoutProfile(){

  await api.logout();cleanupCamera();connection.user=null;connection.sessionsLoaded=false;sessions=[];goals=[];dashboard=null;activeRemoteId=null;page='overview';

  file=null;activeFileSession=null;if(videoUrl){URL.revokeObjectURL(videoUrl);videoUrl=null;}

  $('#upload-form').reset();$('#upload-preview').removeAttribute('src');if($('#upload-preview-wrap'))$('#upload-preview-wrap').hidden=true;if($('#upload-stick-controls'))$('#upload-stick-controls').hidden=true;uploadPlayer.stop();$('#file-info').textContent='';resetUploadCalibration(true);

  document.querySelectorAll('dialog[open]').forEach(dialog=>dialog.close());

  $('#entry-form').reset();$('#entry-form').elements.password.type='password';$('#entry-show-password').textContent='Show';

  render();window.scrollTo(0,0);toast('Logged out.');

}



let activeRemoteId=null,detailPlayer=null,detailStickMode='detail';

async function detail(id){

  detailPlayer?.stop();
  $('#detail-dialog').classList.remove('calibrating');
  const session=sessions.find(s=>s.id===id);if(!session)return;

  if(!session.remote)return;

  activeRemoteId=id;

  const calText=session.calibration?.points?.length===4?'Court marked':'Court not marked';



  const feedbackHtml=(session.feedback||[]).length?session.feedback.map(fb=>`<div class="feedback-item"><small>${escape(fb.author||'Player')} · ${escape((fb.created_at||'').slice(0,10))}</small>${escape(fb.text)}</div>`).join(''):'<p class="muted" style="font-size:12px">No notes yet.</p>';

  const isDoubles=(session.court||'doubles')==='doubles';
  const isSingleLock=isDoubles&&session.calibration?.target?.mode==='single';
  let detailDynamicPts=null;
  const hasSavedPoints=session.calibration?.points?.length===4;
  $('#detail-content').innerHTML=`<span class="eyebrow">VIDEO</span><h2 style="margin-top:10px">${escape(session.name)}</h2><p class="muted">${escape(session.date)} · ${escape(session.court||'doubles')} · ${escape(calText)}${isSingleLock?' · 1 player locked':''}</p><p id="job-status" class="notice" role="status"></p><section id="pose-results"></section><div id="remote-video-wrap" class="live-stage" style="margin-top:10px" hidden><div class="live-frame"><video id="remote-video" aria-label="Recorded match video playback" controls></video><canvas id="remote-video-overlay" class="live-overlay pass-through" role="img" aria-label="Player stick and court overlay on video playback"></canvas></div><button type="button" class="fs-exit" data-exit-fs>✕ Exit full screen</button></div><div id="detail-stick-controls" class="live-chip-row" hidden><span class="muted">Stick:</span><button type="button" class="nudge-btn active" data-detail-stick="detail">Full</button><button type="button" class="nudge-btn" data-detail-stick="clean">Simple</button><button type="button" class="nudge-btn" data-detail-stick="off">Off</button>${isDoubles?`<button type="button" class="nudge-btn ${isSingleLock?'active':''}" data-detail-target-toggle>${isSingleLock?'1 player locked · Show all':'Pick 1 player'}</button>`:''}<button type="button" class="nudge-btn" data-detail-fs>⛶ Full screen</button></div><div class="toolbar" style="flex-wrap:wrap"><button class="outline" id="load-recording">Watch video</button><button class="outline" id="calibrate">Mark court</button><button class="primary" id="process-job">${session.status==='failed'?'Try again':'Check video'}</button><button class="outline" id="cancel-job" hidden>Stop</button></div><div class="toolbar"><button class="outline" id="video-export">Download video</button><button class="outline" id="detail-export">CSV</button><button class="outline" id="pdf-export">PDF</button><button class="outline" id="delete-session">Delete</button></div><section><h3>Notes</h3><div class="feedback-list">${feedbackHtml}</div><form id="feedback-form"><input id="feedback-input" maxlength="5000" placeholder="Write a note about this video…" required><button class="outline" id="feedback-submit">Save note</button></form></section><p class="notice">Steps: 1. Watch video &nbsp;·&nbsp; 2. Mark court (if needed) &nbsp;·&nbsp; 3. Click Check video.</p>`;

  if(!$('#detail-dialog').open)$('#detail-dialog').showModal();updateJobStatus();

  detailStickMode='detail';
  detailPlayer=attachTrackedVideoPlayer({
    video:$('#remote-video'),
    canvas:$('#remote-video-overlay'),
    getTrack:()=>sessions.find(s=>s.id===id)?.results?.track||null,
    getPoints:()=>detailDynamicPts||(sessions.find(s=>s.id===id)?.calibration?.points||[]),
    getCourt:()=>sessions.find(s=>s.id===id)?.court||'doubles',
    getMode:()=>detailStickMode,
    getTarget:()=>isDoubles?(sessions.find(s=>s.id===id)?.calibration?.target||{mode:'both'}):{mode:'both'},
    getAutoFollow:()=>!hasSavedPoints,
    onCourtAdjust:next=>{detailDynamicPts=next;},
    onPickTarget:async next=>{
      const curS=sessions.find(s=>s.id===id);
      const nextCal={...(curS?.calibration?.points?{points:curS.calibration.points}:{}),target:next};
      try{
        await api.update(id,{calibration:nextCal});
        await refreshRemote(false);
        updateJobStatus();
        detailPlayer.resetLive();
        const tb=$('[data-detail-target-toggle]');
        if(tb){tb.classList.add('active');tb.textContent='1 player locked · Show all';}
        toast('Locked! Click Check video whenever you are ready.');
      }catch(err){toast(err.message);}
    },
  });
  document.querySelectorAll('[data-detail-stick]').forEach(b=>b.onclick=()=>{
    detailStickMode=b.dataset.detailStick;
    document.querySelectorAll('[data-detail-stick]').forEach(btn=>btn.classList.toggle('active',btn===b));
    detailPlayer.redraw();
  });
  if($('[data-detail-target-toggle]'))$('[data-detail-target-toggle]').onclick=async()=>{
    const curS=sessions.find(s=>s.id===id);
    if(curS?.calibration?.target?.mode==='single'){
      detailPlayer.setPickMode(false);
      const nextCal={...(curS.calibration.points?{points:curS.calibration.points}:{}),target:{mode:'both'}};
      try{
        await api.update(id,{calibration:nextCal});
        await refreshRemote(false);
        updateJobStatus();
        detailPlayer.resetLive();
        const tb=$('[data-detail-target-toggle]');
        if(tb){tb.classList.remove('active');tb.textContent='Pick 1 player';}
        toast('Unlocked — tracking all players.');
      }catch(err){toast(err.message);}
    }else{
      if($('#remote-video-wrap')?.hidden){await $('#load-recording')?.onclick?.();}
      detailPlayer.setPickMode(true);
      const tb=$('[data-detail-target-toggle]');
      if(tb){tb.classList.add('active');tb.textContent='Tap player on video…';}
      toast('Tap on the player you want to follow.');
    }
  };
  document.querySelectorAll('[data-detail-fs]').forEach(b=>b.onclick=()=>toggleStageFullscreen($('#remote-video-wrap'),$('#remote-video')));

  $('#feedback-form').onsubmit=async e=>{e.preventDefault();const input=$('#feedback-input'),btn=$('#feedback-submit'),text=input.value.trim();if(!text)return;btn.disabled=true;try{await api.feedback(id,text);await refreshRemote(false);detail(id);toast('Session note saved.');}catch(err){toast(err.message);}finally{btn.disabled=false;}};

  $('#load-recording').onclick=async()=>{try{const blob=await api.video(id);if(videoUrl)URL.revokeObjectURL(videoUrl);videoUrl=URL.createObjectURL(blob);activeFileSession=id;$('#remote-video').src=videoUrl;$('#remote-video-wrap').hidden=false;$('#detail-stick-controls').hidden=false;file=blob;detailPlayer.resetLive();}catch(e){toast(e.message);}};

  $('#calibrate').onclick=()=>calibrate(session);

  $('#process-job').onclick=()=>runJobAction(id,'process');$('#cancel-job').onclick=()=>runJobAction(id,'cancel');

  $('#video-export').onclick=()=>exportSession(id,'video',$('#video-export'));
  $('#detail-export').onclick=()=>exportSession(id);$('#pdf-export').onclick=()=>exportSession(id,'pdf');

  $('#delete-session').onclick=async()=>{try{await api.remove(id);activeRemoteId=null;detailPlayer?.stop();$('#detail-dialog').close();await refreshRemote();toast('Video deleted.');}catch(e){toast(e.message);}};

}

function updateJobStatus(){
  const s=sessions.find(s=>s.id===activeRemoteId);if(!s||!$('#job-status'))return;
  const statusText={uploaded:'Click Check video to get your score, jump height, and tips.',queued:'Waiting to start…',processing:`Checking your video… ${s.progress||0}%`,completed:'Done! Here are your results.',failed:`Could not check this video: ${s.error||'Please try again.'}`,cancelled:'Stopped.'}[s.status]||`${s.status} · ${s.progress||0}%`;
  if($('#job-status').textContent!==statusText)$('#job-status').textContent=statusText;
  const r=s.results;
  const resultPanel=$('#pose-results');
  const busy=['queued','processing'].includes(s.status);
  const resultState=busy?'busy':s.status;
  if(resultPanel&&busy&&resultPanel.dataset.jobState){
    resultPanel.dataset.jobState='busy';
  }else if(resultPanel&&resultPanel.dataset.jobState!==resultState){
    resultPanel.dataset.jobState=resultState;
    if(!r||(r.pose_detection_percent===undefined&&!r.model)){$('#pose-results').innerHTML='';}
    else{
      const pct=Number(r.pose_detection_percent)||0;
      const clarity=pct>=80?'Very clear!':pct>=50?'Mostly clear.':'Hard to see — try brighter lighting or a full-body view.';
      const scoreVal=s.score;
      const scoreHtml=scoreVal!==null&&scoreVal!==undefined?`<div class="notice" style="display:flex;justify-content:space-between;align-items:center;margin:10px 0"><span><strong>Practice assessment:</strong> ${escape(s.display_metrics?.assessment||'')}</span><strong style="font-size:20px;color:#9b3250">${escape(String(scoreVal))} / 100</strong></div>`:(s.display_metrics?.score_reason?`<p class="notice"><strong>Practice assessment unavailable.</strong> ${escape(s.display_metrics.score_reason)}</p>`:'');
      const m=r.movement;
      let moveHtml='<p class="notice">Want to see how far and how fast you ran? Click <strong>Mark court</strong> and check again.</p>';
      if(m?.available){
        const avgKmh=(m.average_speed_kmh??(m.average_speed_mps*3.6)).toFixed(1);
        const peakKmh=m.peak_speed_mps==null?'Unavailable':(m.peak_speed_mps*3.6).toFixed(1)+' km/h';
        const lengths=(m.distance_m/13.4).toFixed(1);
        let coverageHtml='';
        if(m.zones&&Array.isArray(m.heatmap)){
          const flat=m.heatmap.flat(),maxCell=Math.max(1,...flat);
          const cw=m.court==='singles'?5.18:6.10,ch=13.40,cols=6,rows=12;
          const cells=m.heatmap.map((row,ry)=>row.map((cnt,cx)=>{
            if(!cnt)return '';
            const alpha=(0.18+0.74*(cnt/maxCell)).toFixed(2);
            return `<rect x="${(cx*(cw/cols)).toFixed(2)}" y="${(((rows-1-ry)*(ch/rows))).toFixed(2)}" width="${(cw/cols).toFixed(2)}" height="${(ch/rows).toFixed(2)}" fill="rgba(211,242,140,${alpha})"/>`;
          }).join('')).join('');
          const innerLines=m.court==='singles'?'':`<line x1="0.46" y1="0" x2="0.46" y2="13.4"/><line x1="${(cw-0.46).toFixed(2)}" y1="0" x2="${(cw-0.46).toFixed(2)}" y2="13.4"/>`;
          const svg=`<svg class="coverage-court" viewBox="-0.25 -0.25 ${(cw+0.5).toFixed(2)} ${(ch+0.5).toFixed(2)}" role="img" aria-label="Where you stood on court"><rect x="0" y="0" width="${cw}" height="13.4" fill="#4d1b39"/>${cells}<g fill="none" stroke="rgba(238,245,239,0.75)" stroke-width="0.09"><rect x="0" y="0" width="${cw}" height="13.4"/>${innerLines}<line x1="0" y1="4.72" x2="${cw}" y2="4.72"/><line x1="0" y1="8.68" x2="${cw}" y2="8.68"/><line x1="0" y1="0.76" x2="${cw}" y2="0.76"/><line x1="0" y1="12.64" x2="${cw}" y2="12.64"/><line x1="${(cw/2).toFixed(2)}" y1="0" x2="${(cw/2).toFixed(2)}" y2="4.72"/><line x1="${(cw/2).toFixed(2)}" y1="8.68" x2="${(cw/2).toFixed(2)}" y2="13.4"/><line x1="0" y1="6.70" x2="${cw}" y2="6.70" stroke="#ffcb77" stroke-dasharray="0.24 0.18"/></g></svg>`;
          const zoneRows=[['Near net',m.zones.front_pct],['Middle',m.zones.mid_pct],['Back',m.zones.back_pct],['Left / Mid / Right',null,`${m.zones.left_pct}% · ${m.zones.center_pct}% · ${m.zones.right_pct}%`]];
          const bars=zoneRows.map(([lbl,pctVal,txt])=>pctVal!=null?`<div class="zone-row"><span>${lbl}</span><div class="zone-track"><span style="width:${pctVal}%"></span></div><strong>${pctVal}%</strong></div>`:`<div class="zone-row"><span>${lbl}</span><strong style="grid-column:2 / -1">${txt}</strong></div>`).join('');
          coverageHtml=`<div class="coverage-card">${svg}<div class="zone-bars"><strong>Where you stood on court</strong>${bars}</div></div>`;
        }
        const p95Kmh=m.p95_speed_kmh!=null?Number(m.p95_speed_kmh).toFixed(1):(m.p95_speed_mps!=null?(m.p95_speed_mps*3.6).toFixed(1):null);
        const trackedNote=m.tracked_percent==null?'':`<p class="muted">Ground tracking covered ${escape(m.tracked_percent)}% of the video. Distance covers that time only.</p>`;
        moveHtml=`<div class="movement-summary"><div><small>Tracked distance</small><strong>${escape(String(m.distance_m))} m</strong><small style="margin:6px 0 0">~${escape(lengths)} court lengths</small></div><div><small>Average speed</small><strong>${escape(avgKmh)} km/h</strong></div><div><small>Sustained peak speed</small><strong>${escape(peakKmh)}</strong>${p95Kmh!=null?`<small style="margin:6px 0 0">~${escape(p95Kmh)} km/h · 95th percentile</small>`:''}</div></div>${trackedNote}${coverageHtml}`;
      }else if(s.calibration?.points?.length===4&&m?.reason){
        moveHtml='<p class="notice">We could not see your feet clearly enough to measure running distance. Try filming from higher up.</p>';
      }
      const j=r.jump;
      const jumpFt=j?.available&&j.peak_jump_in!=null?(Number(j.peak_jump_in)/12).toFixed(2):null;
      const jumpHtml=j?.available?`<div class="notice" style="display:flex;justify-content:space-between;align-items:center;margin:10px 0"><span><strong>Highest jump:</strong> Found ${escape(String(j.jumps_detected))} jump(s).</span><strong style="font-size:18px;color:#9b3250">${escape(String(jumpFt??'—'))} ft</strong></div>`:`<p class="notice">${escape(j?.reason||'No jump found in this video.')}</p>`;
      const st=r.strokes;
      const strokeHtml=st?.available?`<div class="notice" style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin:10px 0"><span><strong>Total hits:</strong> ${escape(String(st.count))} · <strong>Avg power:</strong> ${escape(String(st.avg_power))} / 100</span><strong style="font-size:18px;color:#9b3250">Peak ${escape(String(st.peak_power))} / 100</strong></div>`:'';
      $('#pose-results').innerHTML=`<h3>Results</h3>${scoreHtml}<p><strong>Player detected in</strong> ${escape(String(pct))}% — ${escape(clarity)}</p>${moveHtml}${jumpHtml}${strokeHtml}<p class="notice">These are helpful estimates from your video.</p>`;
    }
  }
  $('#process-job').disabled=busy;
  $('#process-job').textContent=s.status==='completed'?'Reanalyze video':s.status==='failed'?'Try again':'Check video';
  $('#cancel-job').hidden=!busy;$('#cancel-job').disabled=!busy;
  $('#calibrate').disabled=busy;
}

async function runJobAction(id,name){try{await api.action(id,name);await refreshRemote(false);updateJobStatus();toast(name==='process'?'Analysis queued.':'Job cancelled.');}catch(e){toast(e.message);try{await refreshRemote(false);updateJobStatus();}catch{}}}

async function calibrate(session){

  if(session.remote&&activeFileSession!==session.id){try{const blob=await api.video(session.id);if(videoUrl)URL.revokeObjectURL(videoUrl);videoUrl=URL.createObjectURL(blob);file=blob;activeFileSession=session.id;}catch(e){return toast(e.message);}}

  activeRemoteId=null;localCalibrate(session);

}

async function exportSession(id,format='csv',btn=null){
  const session=sessions.find(s=>s.id===id);
  if(!session?.remote)return;
  if(btn?.dataset.busy==='1')return;
  if(btn){btn.dataset.busy='1';btn.disabled=true;if(format==='video')btn.textContent='Preparing video…';}
  try{
    if(format==='video'){
      toast('Preparing stick + trail video…');
      let prep=await api.prepareTrackedVideo(id);
      const started=Date.now();
      while(!prep?.ready){
        if(btn)btn.textContent=prep?.progress?`Preparing… ${prep.progress}%`:'Preparing video…';
        if(Date.now()-started>300000)throw new Error('Video took too long to prepare.');
        await new Promise(r=>setTimeout(r,1500));
        prep=await api.trackedVideoStatus(id);
      }
      const url=`/api/sessions/${encodeURIComponent(id)}/tracked-video/`;
      const frame=document.createElement('iframe');
      frame.hidden=true;frame.src=url;
      document.body.append(frame);
      setTimeout(()=>frame.remove(),15000);
      recordDownload(id,'video');
      toast('Downloading video with stick & trail!');
    }else{
      download(await api.report(id,format),`shuttlesense-session.${format}`,format==='pdf'?'application/pdf':'text/csv');
      recordDownload(id,format);
    }
  }catch(e){toast(e.message);}
  finally{
    if(btn){btn.dataset.busy='0';btn.disabled=false;if(format==='video')btn.textContent='Download video';}
  }
}



$('#upload-form').onsubmit=async e=>{

  e.preventDefault();if(!file)return toast('Choose a valid recording first.');

  if(!connection.user){toast('Please sign in first.');$('#upload-dialog').close();return openAccount();}

  const cal=readUploadCorners();

  if(cal.any&&(!cal.valid||!isConvexQuad(cal.points)))return toast('Finish marking all 4 court corners or tap Reset.');

  const button=$('#prepare-button');button.disabled=true;button.textContent='Uploading…';

  try{const form=new FormData();form.append('name',$('#session-name').value.trim());form.append('recording',file,file.name||'practice.webm');form.append('court',$('#court-type').value||'doubles');form.append('player_id',$('#player-id').value);const upCal={...(cal.valid?{points:cal.points}:{}),...(uploadTarget?.mode==='single'?{target:uploadTarget}:{})};if(Object.keys(upCal).length)form.append('calibration',JSON.stringify(upCal));const session=sessionFromApi(await api.create(form));activeFileSession=session.id;$('#upload-form').reset();uploadTarget={mode:'both'};syncUploadTargetBtn();$('#upload-preview').removeAttribute('src');if($('#upload-preview-wrap'))$('#upload-preview-wrap').hidden=true;if($('#upload-stick-controls'))$('#upload-stick-controls').hidden=true;uploadPlayer.stop();$('#file-info').textContent='';resetUploadCalibration(true);await refreshRemote(false);$('#upload-dialog').close();go('sessions');toast('Uploaded! Open the video and click Check video.');}

  catch(error){toast(error.message);}finally{button.disabled=false;button.textContent='Upload video';}

};



async function authenticateEntry(username,password,register){

  await identify();

  const data=await (register?api.register(username,password):api.login(username,password));

  connection.user=data.user;sessions=[];page='overview';

  try{await refreshRemote(false);checkDueReminders();}catch(error){toast(error.message);}

  render();

}

