/* Service worker: speeds up repeat visits and lets the app open without a connection.
   Fonts, crests and icons: served from the cache, refreshed in the background.
   Page and data files: network first (so new versions and results of the updater show at once), cache only if the network is slow or offline.
   YouTube and every other site are never touched. */
const V='sfh-v1';
const STATIC=/\/(fonts|logos|brand)\//;
self.addEventListener('install',e=>{self.skipWaiting()});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(n=>n!==V).map(n=>caches.delete(n)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{
 const r=e.request,u=new URL(r.url);
 if(r.method!=='GET'||u.origin!==location.origin)return;
 if(STATIC.test(u.pathname)){
  e.respondWith(caches.open(V).then(async c=>{const hit=await c.match(r);const net=fetch(r).then(x=>{if(x.ok)c.put(r,x.clone());return x}).catch(()=>hit);return hit||net}));
  return}
 if(/\.(html|json)$/.test(u.pathname)||u.pathname.endsWith('/')){
  e.respondWith(caches.open(V).then(async c=>{
   const hit=await c.match(r,{ignoreSearch:true});
   const net=fetch(r).then(x=>{if(x.ok)c.put(r,x.clone());return x});
   if(!hit)return net;
   return Promise.race([net,new Promise(res=>setTimeout(()=>res(hit),4000))]).catch(()=>hit)}))}
});
