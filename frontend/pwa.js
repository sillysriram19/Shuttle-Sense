const update=document.querySelector('#update-app');
const status=document.querySelector('#network-status');
let registration;
function sync(){status.hidden=navigator.onLine;status.textContent='You are offline. Login, uploads and analysis need a connection.';}
window.addEventListener('online',sync);window.addEventListener('offline',sync);
function offerUpdate(){if(registration?.waiting)update.hidden=false;}
update.addEventListener('click',()=>{
  // Activation does not reload the page, so ongoing uploads and recordings continue.
  registration?.waiting?.postMessage({type:'ACTIVATE_UPDATE'});
  update.hidden=true;update.textContent='Update ready on next launch';
  const notice=document.querySelector('#toast');notice.textContent='App updated. Reopen Shuttle Sense after finishing your session.';notice.style.display='block';setTimeout(()=>notice.style.display='none',6000);
});
if('serviceWorker' in navigator){
  navigator.serviceWorker.register('/sw.js',{scope:'/',updateViaCache:'none'}).then(value=>{registration=value;offerUpdate();value.addEventListener('updatefound',()=>{const worker=value.installing;worker?.addEventListener('statechange',()=>{if(worker.state==='installed'&&navigator.serviceWorker.controller)offerUpdate();});});}).catch(()=>{});
}
sync();
