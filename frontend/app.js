import {renderProfile} from './profile.js';

import {showAuthScreen} from './auth-screen.js';

import {api,connection,identify,loadSessions,statusLabel,userLabel} from './connection.js';

import {sessionFromApi} from './api.js';

const $=s=>document.querySelector(s);const escape=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

let activeFileSession=null;let sessions=[],dashboard=null,page='overview',stream,recorder,recording=[],timer,elapsed=0,paused=false,videoUrl,file;

function toast(message){$('#toast').textContent=message;$('#toast').style.display='block';clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('#toast').style.display='none',4000);}

function table(list){return `<table class="sessions-table"><thead><tr><th>SESSION</th><th>DURATION</th><th>SCORE</th><th>STATUS</th><th></th></tr></thead><tbody>${list.map(s=>`<tr><td><div class="session-name"><span class="thumb">▷</span><div><strong>${escape(s.name)}</strong><small>${escape(s.date)} · ${escape(s.type)}</small></div></div></td><td>${escape(s.duration||'—')}</td><td class="score">${s.score??'—'} <small>${s.score?'/ 100':''}</small></td><td><span class="badge ${s.status==='Awaiting backend'?'pending':''}">${escape(s.status)}</span></td><td><button class="text-button" data-session="${escape(s.id)}" aria-label="View ${escape(s.name)}">View</button></td></tr>`).join('')}</tbody></table>`;}

function heading(title,sub,actions=true){return `<div class="heading"><div><span class="eyebrow">YOUR PERFORMANCE STUDIO</span><h1>${title}</h1><p>${sub}</p></div>${actions?'<div class="actions"><button class="outline" data-go="live">◉ &nbsp; Start live session</button><button class="primary" data-upload>＋ &nbsp; Upload video</button></div>':''}</div>`;}

function insights(){return '<h2>Personal performance insights</h2><p class="notice">'+escape(dashboard?.insights_message||connection.error||'Waiting for the backend.')+'</p>';}

function overview(){return heading('Your performance studio.','Your account data and analysis responses come from Django.')+'<section class="card panel"><p class="notice">'+escape(connection.error||'Loading backend data…')+'</p></section>';}

function live(){return heading('Your court. In real time.','Connect your camera to record a practice or hybrid analysis session.',false)+`<div class="live-layout"><section><div class="camera-stage"><div class="camera-placeholder" id="camera-placeholder"><span>◎</span><h2>Ready when you are.</h2><p>Position the camera so the full court is visible.</p><button class="primary" id="connect-camera">Connect camera</button></div><video id="camera" autoplay muted playsinline hidden></video></div><div class="camera-controls"><select id="camera-device" class="select" aria-label="Camera device"><option value="">Default camera</option></select><select id="resolution" class="select" aria-label="Camera resolution"><option value="720">720p</option><option value="1080">1080p</option></select><button class="outline" id="switch-camera">Switch camera</button><button class="primary" id="start-live">Start session</button><button class="outline" id="pause-live" disabled>Pause</button><button class="outline" id="stop-live" disabled>Stop & save</button></div><label class="field" style="flex-direction:row;align-items:center"><input type="checkbox" id="record-consent" style="width:auto"> I consent to recording and uploading this session to my account when I stop.</label><p id="camera-status" class="notice" role="status">Camera disconnected. Live measurements require a connected analysis service.</p></section><section class="card panel"><h2>Session monitor</h2><div class="live-metric"><span>Duration</span><strong id="live-time">00:00</strong></div><div class="live-metric"><span>Camera capture</span><strong id="capture-info">—</strong></div><div class="live-metric"><span>Movement speed</span><strong>Unavailable</strong></div><div class="live-metric"><span>Jump height</span><strong>Unavailable</strong></div><div class="live-metric"><span>Shuttle speed</span><strong>Unavailable</strong></div><p class="notice">No synthetic measurements are generated. A trained model, adequate capture quality, and calibration are needed for analysis.</p></section></div>`;}

function renderLocal(){

  if(page!=='live'&&stream)cleanupCamera();

  $('#page-label').textContent=({overview:'Overview',sessions:'My sessions',live:'Live analysis',insights:'Performance insights',reports:'Reports',profile:'Profile'})[page];

  document.querySelectorAll('nav button[data-page]').forEach(b=>b.classList.toggle('active',b.dataset.page===page));

  const problem=connection.error?'<p class="notice error" role="alert">'+escape(connection.error)+'</p>':'';

  if(page==='overview')$('#content').innerHTML=overview();

  else if(page==='sessions')$('#content').innerHTML=heading('Every session tells a story.','Recordings and status from your backend.')+problem+'<div class="toolbar"><input class="search" id="session-search" placeholder="Search sessions…" aria-label="Search sessions"><select class="select" id="session-filter" aria-label="Session status"><option value="all">All statuses</option></select></div><section class="card panel" id="session-results">'+table(sessions)+'</section>';

  else if(page==='live')$('#content').innerHTML=live();

  else if(page==='insights')$('#content').innerHTML=heading('Understand your measurements.','Calculations are performed by the backend.',false)+'<div class="grid"><section class="card panel">'+insights()+'</section><section class="card panel"><h2>Measurement explorer</h2><p class="muted">Manually entered observations; not automatic video results.</p><label class="field">Airborne duration (seconds)<input type="number" id="flight-time" value="0.55" step="0.01" min="0.001" max="2"></label><label class="field">Shuttlecock mass (grams)<input type="number" id="mass" value="5" step="0.1" min="0.001" max="100"></label><label class="field">Observed speed (m/s)<input type="number" id="speed" value="50" step="1" min="0" max="1000"></label><button class="primary" id="calculate-backend">Calculate</button><p id="jump-result" role="status"></p><p id="energy-result"></p><p id="calculation-note" class="notice">Submit inputs to get a backend estimate.</p></section></div>';

  else if(page==='reports')$('#content').innerHTML=heading('Your session reports.','Reports are generated and downloaded from Django.',false)+problem+'<section class="card">'+(sessions.length?sessions.map(item=>'<div class="report-row"><div><h3>'+escape(item.name)+'</h3><p>'+escape(item.display_metrics?.reliability||'No backend result available.')+'</p></div><button class="outline" data-export="'+escape(item.id)+'">Download CSV</button></div>').join(''):'<p class="empty">'+(connection.sessionsLoaded?'No saved sessions.':'Session data is unavailable.')+'</p>')+'</section>';

  bind();

}

function bind(){

  document.querySelectorAll('[data-upload]').forEach(b=>b.onclick=openUpload);

  document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>go(b.dataset.go));

  document.querySelectorAll('[data-session]').forEach(b=>b.onclick=()=>detail(b.dataset.session));

  document.querySelectorAll('[data-export]').forEach(b=>b.onclick=()=>exportSession(b.dataset.export));

  if($('#session-search')){$('#session-search').oninput=filterSessions;$('#session-filter').onchange=filterSessions;}

  if($('#calculate-backend'))$('#calculate-backend').onclick=calculate;

  if(page==='live'){$('#connect-camera').onclick=()=>connectCamera();$('#switch-camera').onclick=()=>connectCamera(true);$('#camera-device').onchange=()=>connectCamera();$('#resolution').onchange=()=>connectCamera();$('#start-live').onclick=startLive;$('#pause-live').onclick=pauseLive;$('#stop-live').onclick=stopLive;$('#camera-status').textContent=dashboard?.live_message||connection.error||'Backend capabilities are unavailable.';}

}

function go(next){if(timer||(recorder&&recorder.state!=='inactive')){toast('Stop and save your recording before leaving this page.');return;}page=next;render();window.scrollTo(0,0);}function filterSessions(){const q=$('#session-search').value.toLowerCase(),f=$('#session-filter').value;$('#session-results').innerHTML=table(sessions.filter(s=>s.name.toLowerCase().includes(q)&&(f==='all'||s.status===f)));document.querySelectorAll('[data-session]').forEach(b=>b.onclick=()=>detail(b.dataset.session));}

function localCalibrate(s){if(!file||!videoUrl||activeFileSession!==s.id){toast('Select the original video again using Upload video.');return;}$('#detail-content').innerHTML=`<h2>Calibrate your court</h2><p class="muted">Click the four court corners in order: near left, near right, far right, far left.</p><div class="calibration"><canvas id="court-canvas"></canvas></div><p id="point-count">0 / 4 corners selected</p><button class="outline" id="reset-corners">Reset corners</button><button class="primary" id="save-corners" disabled>Save reference points</button><p class="notice">Reference points require validation by the analysis backend. Keep the camera fixed. Select only ground-plane court corners.</p>`;const canvas=$('#court-canvas'),ctx=canvas.getContext('2d'),v=document.createElement('video');v.src=videoUrl;let points=[];function draw(){ctx.drawImage(v,0,0,canvas.width,canvas.height);ctx.strokeStyle='#d3f28c';ctx.lineWidth=3;if(points.length){ctx.beginPath();points.forEach((p,i)=>{i?ctx.lineTo(p.x,p.y):ctx.moveTo(p.x,p.y);});if(points.length===4)ctx.closePath();ctx.stroke();}points.forEach((p,i)=>{ctx.fillStyle='#d3f28c';ctx.beginPath();ctx.arc(p.x,p.y,7,0,Math.PI*2);ctx.fill();ctx.fillStyle='#163e31';ctx.fillText(i+1,p.x-3,p.y+3);});$('#point-count').textContent=`${points.length} / 4 corners selected`;$('#save-corners').disabled=points.length!==4;}v.onloadeddata=()=>{canvas.width=v.videoWidth;canvas.height=v.videoHeight;draw();};canvas.onclick=e=>{if(points.length===4)return;const r=canvas.getBoundingClientRect();points.push({x:(e.clientX-r.left)/r.width*canvas.width,y:(e.clientY-r.top)/r.height*canvas.height});draw();};$('#reset-corners').onclick=()=>{points=[];draw();};$('#save-corners').onclick=async()=>{const calibration={points:points.map(p=>[p.x,p.y])};try{await api.update(s.id,{calibration});await refreshRemote();toast('Court reference points saved.');$('#detail-dialog').close();}catch(error){toast(error.message);}};}

function download(data,name,type){const url=URL.createObjectURL(data instanceof Blob?data:new Blob([data],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),3000);}

function openUpload(){$('#upload-dialog').showModal();}document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close());$('#side-upload').onclick=openUpload;document.querySelectorAll('nav button[data-page]').forEach(b=>b.onclick=()=>go(b.dataset.page));$('#help').onclick=()=>{$('#detail-content').innerHTML='<h2>Analysis status</h2><p>'+escape(connection.error||dashboard?.analysis_message||'No backend response available.')+'</p>';$('#detail-dialog').showModal();};$('#profile').onclick=openAccount;

async function selectFile(f){if(!f)return;if(!/\.(mp4|mov|avi|webm)$/i.test(f.name)||f.size>500*1024*1024){toast('Choose MP4, MOV, AVI or WebM up to 500 MB.');return;}activeFileSession=null;file=f;if(videoUrl)URL.revokeObjectURL(videoUrl);videoUrl=URL.createObjectURL(f);$('#upload-preview').src=videoUrl;$('#upload-preview').hidden=false;$('#session-name').value=f.name.replace(/\.[^.]+$/,'');$('#file-info').textContent=`${f.name} · ${(f.size/1024/1024).toFixed(1)} MB`;$('#upload-preview').onloadedmetadata=()=>{$('#file-info').textContent+=` · ${$('#upload-preview').videoWidth} × ${$('#upload-preview').videoHeight} · ${Math.round($('#upload-preview').duration)} sec`;};}$('#video-file').onchange=e=>selectFile(e.target.files[0]);$('#drop-zone').ondragover=e=>e.preventDefault();$('#drop-zone').ondrop=e=>{e.preventDefault();selectFile(e.dataTransfer.files[0]);};

async function connectCamera(switchFacing=false){if(timer)return toast('Stop the active session before changing cameras.');if(!navigator.mediaDevices?.getUserMedia)return toast('Camera capture needs localhost or HTTPS and a supported browser.');cleanupCamera();try{connectCamera.rear=switchFacing?!connectCamera.rear:connectCamera.rear;const height=Number($('#resolution').value),device=$('#camera-device').value;stream=await navigator.mediaDevices.getUserMedia({video:{height:{ideal:height},...(device&&!switchFacing?{deviceId:{exact:device}}:{facingMode:connectCamera.rear?'environment':'user'})},audio:false});$('#camera').srcObject=stream;$('#camera').hidden=false;$('#camera-placeholder').hidden=true;const settings=stream.getVideoTracks()[0].getSettings();$('#capture-info').textContent=`${settings.width} × ${settings.height}`;$('#camera-status').textContent=`Camera connected · ${Math.round(settings.frameRate||0)} FPS capture target. Camera values are device telemetry; analysis responses come from the backend.`;const devices=await navigator.mediaDevices.enumerateDevices();$('#camera-device').innerHTML=devices.filter(d=>d.kind==='videoinput').map(d=>`<option value="${escape(d.deviceId)}" ${d.deviceId===settings.deviceId?'selected':''}>${escape(d.label||'Camera')}</option>`).join('');stream.getVideoTracks()[0].onended=()=>{$('#camera-status').textContent='Camera disconnected. Reconnect to continue.';if(timer)stopLive();};}catch(e){$('#camera-status').textContent=`Camera unavailable: ${e.name==='NotAllowedError'?'Permission denied. Allow camera access in browser settings.':e.message}`;}}

function cleanupCamera(){if(timer){clearInterval(timer);timer=null;}if(stream){stream.getTracks().forEach(t=>t.stop());stream=null;}}function startLive(){if(!stream)return toast('Connect a camera first.');if(timer)return;elapsed=0;paused=false;recording=[];if($('#record-consent').checked){if(!window.MediaRecorder)return toast('Recording is unavailable in this browser.');recorder=new MediaRecorder(stream);recorder.ondataavailable=e=>{if(e.data.size)recording.push(e.data);};recorder.onstop=()=>saveLiveRecording();recorder.start(1000);}timer=setInterval(()=>{if(!paused){elapsed++;$('#live-time').textContent=`${String(Math.floor(elapsed/60)).padStart(2,'0')}:${String(elapsed%60).padStart(2,'0')}`;}},1000);$('#start-live').disabled=true;$('#pause-live').disabled=false;$('#stop-live').disabled=false;$('#camera-status').textContent='Session started · capture only. No validated analytics available.';}function pauseLive(){paused=!paused;if(recorder?.state==='recording'&&paused)recorder.pause();else if(recorder?.state==='paused'&&!paused)recorder.resume();$('#pause-live').textContent=paused?'Resume':'Pause';}function stopLive(){

  clearInterval(timer);timer=null;const captured=recorder&&recorder.state!=='inactive';

  if(captured){$('#camera-status').textContent='Uploading recording to the backend…';$('#start-live').disabled=true;recorder.stop();}else{$('#camera-status').textContent='Camera capture stopped. No recording was requested and no session was saved.';$('#start-live').disabled=false;}

  $('#pause-live').disabled=true;$('#stop-live').disabled=true;

}

async function saveLiveRecording(){

  const type=recorder.mimeType,blob=new Blob(recording,{type});recording=[];const extension=type.includes('mp4')?'mp4':'webm';

  try{const form=new FormData();form.append('name','Live practice recording');form.append('recording',blob,'practice.'+extension);form.append('court','doubles');form.append('player_id','1');const row=await api.create(form);await refreshRemote(false);$('#camera-status').textContent='Backend saved recording · '+row.status;toast('Recording saved by the backend.');}

  catch(error){$('#camera-status').textContent=error.message+' No saved session is being reported.';download(blob,'unsaved-practice.'+extension,type);toast('Upload failed. A local backup was downloaded.');}

  finally{if($('#start-live'))$('#start-live').disabled=false;}

}

async function calculate(){

  const button=$('#calculate-backend');button.disabled=true;$('#jump-result').textContent='Waiting for backend…';$('#energy-result').textContent='';$('#calculation-note').textContent='Waiting for the backend response.';

  try{const result=await api.calculate({flight_seconds:$('#flight-time').value,mass_g:$('#mass').value,speed_mps:$('#speed').value});if(page!=='insights')return;$('#jump-result').textContent='Estimated jump height: '+result.jump_height_cm.toFixed(1)+' cm';$('#energy-result').textContent='Shuttlecock kinetic energy: '+result.energy_j.toFixed(2)+' J';$('#calculation-note').textContent=result.assumption+'. '+result.reliability;}

  catch(error){if($('#jump-result')){$('#jump-result').textContent=error.message;$('#calculation-note').textContent='No calculation result is available.';}}

  finally{button.disabled=false;}

}

window.addEventListener('beforeunload',cleanupCamera);render();initializeConnection();



function render(){

  if(!connection.user){showAuthScreen({connection,onAuthenticate:authenticateEntry,onRetry:retryEntry});return;}

  document.body.classList.remove('signed-out');

  renderLocal();

  $('.demo-label').textContent=statusLabel();

  $('.demo-label').title=connection.error||'Django API connection';

  $('.demo-label').onclick=openAccount;

  $('.demo-label').style.cursor='pointer';

  const profile=$('#profile');

  profile.innerHTML=`<b>${escape(userLabel().slice(0,2).toUpperCase())}</b><span>${escape(connection.user?userLabel():'Sign in')}<small>${escape(connection.user?.role||'Connect your account')}</small></span><span>⚙</span>`;

  $('.avatar').textContent=userLabel().slice(0,2).toUpperCase();

  $('.avatar').onclick=openAccount;

  if(page==='profile'){

    $('#page-label').textContent='Profile';

    renderProfile({user:connection.user,onSave:saveProfile,onLogout:logoutProfile});return;

  }

  if(connection.user&&page==='overview'){

    const completed=dashboard?.completed;

    $('#content').innerHTML=heading(`Welcome back, ${escape(userLabel())}.`,'Your recordings and job status are loaded from Django.')+`<div class="metrics"><div class="card metric">Saved recordings<div class="metric-value">${dashboard?.recordings??'—'}</div></div><div class="card metric">Completed jobs<div class="metric-value">${completed??'—'}</div></div><div class="card metric">Active jobs<div class="metric-value">${dashboard?.active??'—'}</div></div><div class="card metric">Measurements<div class="metric-value" style="font-size:20px">${(dashboard?.measurements_available||dashboard?.movement_estimates_available)?'Review session':'Unavailable'}</div></div></div><section class="card panel"><div class="panel-title"><h2>Your latest sessions</h2><button class="text-button" data-go="sessions">View all sessions</button></div>${sessions.length?table(sessions.slice(0,5)):'<p class="empty">'+(connection.sessionsLoaded?'No saved recordings. Upload your first video.':'Session data is unavailable.')+'</p>'}</section><p class="notice">${escape(connection.error||dashboard?.analysis_message||'Waiting for backend data.')} </p>`;

    bind();

  }

  if(page==='sessions'){

    const select=$('#session-filter');

    if(connection.user){select.innerHTML='<option value="all">All statuses</option>'+['uploaded','queued','processing','completed','failed','cancelled'].map(s=>`<option value="${s}">${s}</option>`).join('');}

    if(!sessions.length)$('#session-results').innerHTML='<p class="empty">No sessions yet. Upload a recording to begin.</p>';

    const toolbar=$('.toolbar');const refresh=document.createElement('button');refresh.className='outline';refresh.textContent='Refresh';refresh.onclick=()=>refreshRemote().catch(e=>toast(e.message));toolbar.append(refresh);

  }

}



async function initializeConnection(){

  try{await identify();if(connection.user)await refreshRemote(false);}

  catch{}finally{render();}

  setInterval(async()=>{

    if(!connection.user||document.hidden||!sessions.some(s=>s.remote&&['queued','processing'].includes(s.status)))return;

    try{await refreshRemote(!$('#detail-dialog').open&&!$('#upload-dialog').open&&page!=='live'&&page!=='profile');if(activeRemoteId&&$('#detail-dialog').open)updateJobStatus();}catch{}

  },4000);

}

async function refreshRemote(redraw=true){

  if(!connection.user)throw Error('Sign in to load your sessions.');

  try{const [rows,summary]=await Promise.all([loadSessions(),api.dashboard()]);sessions=rows;dashboard=summary;connection.sessionsLoaded=true;connection.available=true;connection.error='';}catch(error){sessions=[];dashboard=null;connection.sessionsLoaded=false;connection.available=false;connection.error=error.message;if(error.status===401)connection.user=null;if(redraw&&page!=='live'&&page!=='profile')render();throw error;}

  if(redraw&&page!=='live')render();return sessions;

}

function openAccount(){if(!connection.user){render();return;}go('profile');}

async function saveProfile(values){

  const result=await api.updateProfile(values);connection.user=result.user;render();toast('Profile updated.');

}

async function logoutProfile(){

  await api.logout();cleanupCamera();connection.user=null;connection.sessionsLoaded=false;sessions=[];dashboard=null;activeRemoteId=null;page='overview';

  file=null;activeFileSession=null;if(videoUrl){URL.revokeObjectURL(videoUrl);videoUrl=null;}

  $('#upload-form').reset();$('#upload-preview').removeAttribute('src');$('#upload-preview').hidden=true;$('#file-info').textContent='';

  document.querySelectorAll('dialog[open]').forEach(dialog=>dialog.close());

  $('#entry-form').reset();$('#entry-form').elements.password.type='password';$('#entry-show-password').textContent='Show';

  render();window.scrollTo(0,0);toast('Logged out.');

}



let activeRemoteId=null;

async function detail(id){

  const session=sessions.find(s=>s.id===id);if(!session)return;

  if(!session.remote)return;

  activeRemoteId=id;

  $('#detail-content').innerHTML=`<span class="eyebrow">SAVED RECORDING</span><h2 style="margin-top:10px">${escape(session.name)}</h2><p class="muted">${escape(session.date)}</p><p id="job-status" class="notice" role="status"></p><section id="pose-results"></section><video id="remote-video" controls hidden></video><div class="toolbar" style="flex-wrap:wrap"><button class="outline" id="load-recording">Load recording</button><button class="outline" id="calibrate">Calibrate court</button><button class="primary" id="process-job">${session.status==='failed'?'Retry analysis':'Start analysis'}</button><button class="outline" id="cancel-job">Cancel job</button></div><div class="toolbar"><button class="outline" id="detail-export">CSV report</button><button class="outline" id="pdf-export">PDF report</button><button class="outline" id="delete-session">Delete recording</button></div><p class="notice">Pose analysis works without court calibration. Use a clear full-body video of one person. Results are estimates.</p>`;

  if(!$('#detail-dialog').open)$('#detail-dialog').showModal();updateJobStatus();

  $('#load-recording').onclick=async()=>{try{const blob=await api.video(id);if(videoUrl)URL.revokeObjectURL(videoUrl);videoUrl=URL.createObjectURL(blob);activeFileSession=id;$('#remote-video').src=videoUrl;$('#remote-video').hidden=false;file=blob;}catch(e){toast(e.message);}};

  $('#calibrate').onclick=()=>calibrate(session);

  $('#process-job').onclick=()=>runJobAction(id,'process');$('#cancel-job').onclick=()=>runJobAction(id,'cancel');

  $('#detail-export').onclick=()=>exportSession(id);$('#pdf-export').onclick=()=>exportSession(id,'pdf');

  $('#delete-session').onclick=async()=>{try{await api.remove(id);activeRemoteId=null;$('#detail-dialog').close();await refreshRemote();toast('Recording deleted from backend storage.');}catch(e){toast(e.message);}};

}

function updateJobStatus(){const s=sessions.find(s=>s.id===activeRemoteId);if(!s||!$('#job-status'))return;$('#job-status').textContent=`${s.status} · ${s.progress||0}%${s.error?' · '+s.error:''}`;const r=s.results;if($('#pose-results'))$('#pose-results').innerHTML=r?.model?'<h3>'+escape(r.model)+'</h3><p>'+escape(r.message||'')+'</p><p>Pose detected: '+escape(String(r.pose_detection_percent))+'% of '+escape(String(r.sampled_frames))+' sampled frames</p>'+(r.movement?.available?'<div class="movement-summary"><div><small>Distance tracked</small><strong>'+escape(String(r.movement.distance_m))+' m</strong></div><div><small>Average speed</small><strong>'+escape(String(r.movement.average_speed_mps))+' m/s</strong></div><div><small>Peak window speed</small><strong>'+escape(String(r.movement.peak_speed_mps))+' m/s</strong></div></div><p class="notice">'+escape(r.movement.reliability)+' · '+escape(String(r.movement.tracked_seconds))+' seconds tracked. '+escape(r.movement.method)+'</p>':'<p class="notice">'+escape(r.movement?.reason||'Movement analysis unavailable.')+'</p>')+'<p class="notice">Shuttle speed: '+escape(r.shuttle_speed?.reason||'Unavailable')+'</p>'+Object.entries(r.joint_angles||{}).map(([key,v])=>'<p>'+escape(key.replaceAll('_',' '))+': '+escape(String(v.mean_degrees))+'° average ('+escape(String(v.min_degrees))+'–'+escape(String(v.max_degrees))+'°)</p>').join('')+'<p class="notice">'+escape(r.limitations||'')+'</p>':'';$('#process-job').disabled=['queued','processing','completed'].includes(s.status);$('#cancel-job').disabled=!['queued','processing'].includes(s.status);$('#calibrate').disabled=['queued','processing'].includes(s.status);}

async function runJobAction(id,name){try{await api.action(id,name);await refreshRemote(false);updateJobStatus();toast(name==='process'?'Analysis queued.':'Job cancelled.');}catch(e){toast(e.message);try{await refreshRemote(false);updateJobStatus();}catch{}}}

async function calibrate(session){

  if(session.remote&&activeFileSession!==session.id){try{const blob=await api.video(session.id);if(videoUrl)URL.revokeObjectURL(videoUrl);videoUrl=URL.createObjectURL(blob);file=blob;activeFileSession=session.id;}catch(e){return toast(e.message);}}

  activeRemoteId=null;localCalibrate(session);

}

async function exportSession(id,format='csv'){const session=sessions.find(s=>s.id===id);if(!session?.remote)return;try{download(await api.report(id,format),`shuttlesense-session.${format}`,format==='pdf'?'application/pdf':'text/csv');}catch(e){toast(e.message);}}



$('#upload-form').onsubmit=async e=>{

  e.preventDefault();if(!file)return toast('Choose a valid recording first.');

  if(!connection.user){toast('Sign in before uploading to the backend.');$('#upload-dialog').close();return openAccount();}

  const button=$('#prepare-button');button.disabled=true;button.textContent='Uploading…';

  try{const form=new FormData();form.append('name',$('#session-name').value.trim());form.append('recording',file,file.name||'practice.webm');form.append('court',$('#court-type').selectedIndex?'singles':'doubles');form.append('player_id',$('#player-id').value);const session=sessionFromApi(await api.create(form));activeFileSession=session.id;await refreshRemote(false);$('#upload-dialog').close();go('sessions');toast('Video uploaded. Open the session and select Start analysis. Court calibration is optional.');}

  catch(error){toast(error.message);}finally{button.disabled=false;button.textContent='Upload recording';}

};



async function authenticateEntry(username,password,register){

  await identify();

  const data=await (register?api.register(username,password):api.login(username,password));

  connection.user=data.user;sessions=[];page='overview';

  try{await refreshRemote(false);}catch(error){toast(error.message);}

  render();

}

async function retryEntry(){try{await identify();if(connection.user){sessions=[];await refreshRemote(false);}}catch{}render();}
