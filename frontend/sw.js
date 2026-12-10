const CACHE='shuttle-sense-public-v1';
const OFFLINE='/offline.html';
const PUBLIC_FILES=[OFFLINE,'/icons/icon-192.png','/icons/icon-512.png','/icons/maskable-512.png'];
self.addEventListener('install',event=>{event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(PUBLIC_FILES)));});
self.addEventListener('activate',event=>{event.waitUntil((async()=>{for(const name of await caches.keys()){if(name.startsWith('shuttle-sense-public-')&&name!==CACHE)await caches.delete(name);}await self.clients.claim();})());});
self.addEventListener('message',event=>{if(event.data?.type==='ACTIVATE_UPDATE')self.skipWaiting();});
self.addEventListener('fetch',event=>{
  const request=event.request,url=new URL(request.url);
  if(request.method!=='GET'||url.origin!==self.location.origin)return;
  // Never intercept accounts, private recordings, API responses or admin pages.
  if(request.mode==='navigate'&&url.pathname==='/'){
    event.respondWith(fetch(request).catch(()=>caches.match(OFFLINE)));return;
  }
  if(PUBLIC_FILES.includes(url.pathname)&&!url.search){event.respondWith(caches.match(request).then(cached=>cached||fetch(request)));}
});
