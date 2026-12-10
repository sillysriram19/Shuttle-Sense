const install=document.querySelector('#install-app');
const update=document.querySelector('#update-app');
const status=document.querySelector('#network-status');
let promptEvent,registration;
const standalone=()=>window.matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
function sync(){install.hidden=standalone();status.hidden=navigator.onLine;status.textContent='You are offline. Login, uploads and analysis need a connection.';}
window.addEventListener('online',sync);window.addEventListener('offline',sync);
window.matchMedia('(display-mode: standalone)').addEventListener('change',sync);
window.addEventListener('beforeinstallprompt',event=>{event.preventDefault();promptEvent=event;sync();});
window.addEventListener('appinstalled',()=>{promptEvent=null;install.hidden=true;});
install.addEventListener('click',async()=>{
  if(promptEvent){const current=promptEvent;promptEvent=null;await current.prompt();await current.userChoice;return;}
  let dialog=document.querySelector('#install-dialog');
  if(!dialog){dialog=document.createElement('dialog');dialog.id='install-dialog';dialog.innerHTML='<h2>Install Shuttle Sense</h2><p>On Android or desktop, open this website in Chrome or Edge and choose <strong>Install app</strong> from the browser menu when available.</p><p>On iPhone or iPad, open it in Safari, tap <strong>Share</strong>, then <strong>Add to Home Screen</strong>.</p><p class="notice">Phone installation needs the hosted HTTPS website. This computer’s localhost address works only on this computer.</p><button class="primary" id="close-install">Got it</button>';document.body.append(dialog);dialog.querySelector('button').onclick=()=>dialog.close();}
  dialog.showModal();
});
function offerUpdate(){if(registration?.waiting)update.hidden=false;}
update.addEventListener('click',()=>{
  // Activation does not reload the page, so ongoing uploads and recordings continue.
  registration?.waiting?.postMessage({type:'ACTIVATE_UPDATE'});
  update.hidden=true;update.textContent='Update ready on next launch';
  const notice=document.querySelector('#toast');notice.textContent='App updated. Reopen Shuttle Sense after finishing your session.';notice.style.display='block';setTimeout(()=>notice.style.display='none',6000);
});
if('serviceWorker' in navigator){
  navigator.serviceWorker.register('/sw.js',{scope:'/',updateViaCache:'none'}).then(value=>{registration=value;offerUpdate();value.addEventListener('updatefound',()=>{const worker=value.installing;worker?.addEventListener('statechange',()=>{if(worker.state==='installed'&&navigator.serviceWorker.controller)offerUpdate();});});}).catch(()=>{install.title='Installation is unavailable. Use HTTPS or localhost and try again.';});
}
sync();
