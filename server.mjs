import http from 'node:http';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
const root=path.resolve('frontend');
http.createServer(async(req,res)=>{
  if(req.url.startsWith('/api/')){
    const upstream=http.request({hostname:'127.0.0.1',port:8000,path:req.url,method:req.method,headers:{...req.headers,host:'127.0.0.1:8000'}},response=>{res.writeHead(response.statusCode,response.headers);response.pipe(res);});
    upstream.on('error',()=>{if(!res.headersSent){res.writeHead(503,{'Content-Type':'application/json'});res.end(JSON.stringify({detail:'Django backend is unavailable. Start it on 127.0.0.1:8000.'}));}else res.destroy();});
    req.on('aborted',()=>upstream.destroy());req.pipe(upstream);return;
  }
  try {const file=path.resolve(root,'.'+decodeURIComponent(new URL(req.url,'http://localhost').pathname));if(!file.startsWith(root+path.sep)&&file!==root)throw Error();const target=file===root?path.join(root,'index.html'):file;const data=await readFile(target);if(target.endsWith('sw.js')||target.endsWith('manifest.webmanifest'))res.setHeader('Cache-Control','no-cache');res.setHeader('Content-Type',({'.html':'text/html','.css':'text/css','.js':'text/javascript','.webmanifest':'application/manifest+json','.png':'image/png','.svg':'image/svg+xml'})[path.extname(target)]||'application/octet-stream');res.end(data);}catch{res.writeHead(404);res.end('Not found');}
}).listen(5173,'127.0.0.1',()=>console.log('Shuttle Sense: http://127.0.0.1:5173'));
